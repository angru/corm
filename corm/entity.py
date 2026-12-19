import ast
import sys
import typing as t
from collections import ChainMap
from collections.abc import Iterable
from functools import cached_property
from inspect import CO_OPTIMIZED, getattr_static

from corm import constants, registry
from corm.fields import (
    Field,
    KeyNested,
    Nested,
    Relationship,
    _annotation_expression,
    _annotation_name,
    _OwningRelationField,
    _RelationField,
)

if t.TYPE_CHECKING:
    from corm.fields import _PairedList
    from corm.storage import Storage

if sys.version_info >= (3, 14):
    import annotationlib

    def _namespace_annotations(attrs):
        annotate = annotationlib.get_annotate_from_class_namespace(attrs)
        if annotate is None:
            return attrs.get("__annotations__") or {}
        return annotationlib.call_annotate_function(
            annotate, annotationlib.Format.FORWARDREF
        )

else:

    def _namespace_annotations(attrs):
        return attrs.get("__annotations__") or {}


def _is_class_var(annotation, names):
    if annotation is t.ClassVar or t.get_origin(annotation) is t.ClassVar:
        return True

    # Inspect the outer name without evaluating forward references.
    expression = _annotation_expression(annotation)
    if isinstance(expression, ast.Subscript):
        expression = expression.value
    name = _annotation_name(expression)
    if name is None:
        return False

    root, *members = name.split(".")
    binding = names.get(root, ...)
    if binding is ...:
        return name in {"ClassVar", "typing.ClassVar"}
    for member in members:
        binding = getattr_static(binding, member, ...)
    return binding is t.ClassVar or t.get_origin(binding) is t.ClassVar


class EntityMeta(type):
    def __new__(mcs, name, bases, attrs: dict[str, t.Any]):
        fields: dict[str, Field] = {}

        for base in bases:
            if issubclass(base, Entity) and base != Entity:
                for field_name, field in base.__fields__.items():
                    previous = fields.get(field_name)
                    owner = field._declaring_owner
                    # A declaration overrides the field from its own ancestor.
                    if (
                        previous is None
                        or previous._declaring_owner in owner.__mro__[1:]
                    ):
                        fields[field_name] = field

        annotations = _namespace_annotations(attrs)

        if bases:
            module_name = attrs.get("__module__")
            module = (
                sys.modules.get(module_name) if isinstance(module_name, str) else None
            )
            module_globals = vars(module) if module is not None else {}
            # A class defined in a function can use aliases from that function.
            caller = sys._getframe(1)
            local_names = (
                caller.f_locals if caller.f_code.co_flags & CO_OPTIMIZED else {}
            )
            names = ChainMap(attrs, local_names, module_globals)
            class_vars = {
                attr_name
                for attr_name, annotation in annotations.items()
                if _is_class_var(annotation, names)
            }
            for attr_name in class_vars:
                fields.pop(attr_name, None)

            for attr_name, attr_value in attrs.items():
                if attr_name in class_vars:
                    continue

                if isinstance(attr_value, Field):
                    fields[attr_name] = attr_value

                    if isinstance(attr_value, _RelationField):
                        attr_value._infer_from_annotation(
                            annotations.get(attr_name, ...), f"{name}.{attr_name}"
                        )

                elif (
                    not attr_name.startswith("_")
                    and not isinstance(
                        attr_value,
                        (property, cached_property, classmethod, staticmethod),
                    )
                    and not callable(attr_value)
                ):
                    fields[attr_name] = Field(default=attr_value)

            # A class can supply its own annotations mapping.
            for attr_name, _ in annotations.items():  # noqa: PERF102
                if (
                    not attr_name.startswith("_")
                    and attr_name not in fields
                    and attr_name not in class_vars
                ):
                    fields[attr_name] = Field()

        attrs["__fields__"] = fields
        attrs["_paired_fields"] = tuple(
            field
            for field in fields.values()
            if isinstance(field, _OwningRelationField)
            and field.back_populates is not None
        )

        pk_fields = [field for field in fields.values() if field.pk]
        attrs["__pk_fields__"] = pk_fields or None

        attrs.update(fields)

        klass = super().__new__(mcs, name, bases, attrs)

        entity_class = t.cast("type[Entity]", klass)
        if entity_class.__pk_fields__:
            pk_names = {field.name for field in entity_class.__pk_fields__}
            entity_class._field_load_groups = (
                tuple(field for name, field in fields.items() if name in pk_names),
                tuple(field for name, field in fields.items() if name not in pk_names),
            )

        registry.add(entity_class)

        return klass


class Entity(metaclass=EntityMeta):
    __slots__ = (
        "__weakref__",
        "_data",
        "_paired_list_revisions",
        "_paired_list_views",
        "storage",
    )

    _data: dict[str, t.Any]
    storage: "Storage"
    __pk_fields__: list[Field] | None = None
    __fields__: dict[str, Field]
    _field_load_groups: tuple[tuple[Field, ...], tuple[Field, ...]]
    _paired_fields: tuple[_OwningRelationField, ...]
    _paired_list_revisions: dict[Field, int] | None
    _paired_list_views: dict[Field, tuple["_PairedList"]] | None

    def __init__(self, data: dict[str, t.Any], storage: "Storage") -> None:
        self._data = data
        self.storage = storage
        self._paired_list_revisions = None
        self._paired_list_views = None

        for paired_field in self._paired_fields:
            paired_field._resolve_pair()

        pk_fields = self.__pk_fields__
        remaining_fields: t.Iterable[Field]
        if pk_fields:
            # Reject duplicate keys before other fields can add entities or relations.
            key_fields, remaining_fields = self._field_load_groups
            self._load_fields(key_fields, data)
            for field in pk_fields:
                storage._check_primary_key(field, getattr(self, field.name))
        else:
            remaining_fields = self.__fields__.values()

        self._load_fields(remaining_fields, data)
        if pk_fields:
            storage.add(self)

    def _load_fields(self, fields: t.Iterable[Field], data: dict[str, t.Any]) -> None:
        for field in fields:
            if field.mode & constants.AccessMode.LOAD:
                value = field.load(data, self)

                if value is not ...:
                    data[t.cast(str, field.origin)] = value

    def dict(
        self, strip_none: bool = False, *, exclude: Iterable[str] = ()
    ) -> dict[str, t.Any]:
        excluded_keys = {exclude} if isinstance(exclude, str) else set(exclude)
        data = self._data.copy()

        # Writable fields without a load or dump representation are transient.
        for field in self.__fields__.values():
            if isinstance(field, Relationship):
                continue  # Relationships live in storage and leave raw data alone.
            if (
                isinstance(field, KeyNested)
                and field.back_populates is not None
                and field.many
                and (items := data.get(t.cast(str, field.origin))) is not None
            ):
                data[t.cast(str, field.origin)] = list(items)
            if field.mode & constants.AccessMode.SET and not field.mode & (
                constants.AccessMode.LOAD | constants.AccessMode.DUMP
            ):
                data.pop(t.cast(str, field.origin), None)

        for field in self.__fields__.values():
            if field.mode & constants.AccessMode.DUMP:
                data.pop(t.cast(str, field.origin), None)

        for name, field in self.__fields__.items():
            if field.mode & constants.AccessMode.DUMP:
                destination = t.cast(str, field.destination)
                if destination in excluded_keys:
                    continue

                value = getattr(self, name)

                if strip_none and value is None:
                    continue

                if isinstance(field, Nested) and value is not None:
                    if field.many:
                        value = [item.dict(strip_none=strip_none) for item in value]
                    else:
                        value = value.dict(strip_none=strip_none)

                data[destination] = value

        for key in excluded_keys:
            data.pop(key, None)
        return data
