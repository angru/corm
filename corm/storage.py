import functools
import typing as t
from collections import defaultdict
from collections.abc import Hashable, Iterable

from corm.entity import Entity
from corm.exceptions import DuplicateKeyError, RelationError
from corm.fields import Field


class EntityRef(t.NamedTuple):
    field: object
    key: Hashable


_RelationTarget = Entity | EntityRef
_TargetT = t.TypeVar("_TargetT", bound=_RelationTarget)
_EntityT = t.TypeVar("_EntityT", bound=Entity)


class _RelationBucket(dict[Hashable, _RelationTarget]):
    revision = 0


_EMPTY_BUCKET = _RelationBucket()
_RelationBuckets = defaultdict[tuple[type[object], Hashable], _RelationBucket]


def _relation_endpoint(target: _RelationTarget) -> str:
    if isinstance(target, EntityRef):
        return f"{target.field!r}={target.key!r}"
    return type(target).__name__


def _relation_base_types(
    entity_type: type[Entity | EntityRef],
) -> t.Iterator[type[Entity]]:
    for base in entity_type.__mro__[1:]:
        if issubclass(base, Entity):
            yield base


class _UnhashableRelation:
    # Preserve equality-based membership for entities without a hash.
    def __init__(self, target: Entity | EntityRef):
        self.target = target

    def __hash__(self):
        return hash(type(self.target))

    def __eq__(self, other):
        if not isinstance(other, _UnhashableRelation):
            return NotImplemented
        return type(self.target) is type(other.target) and (
            self.target is other.target or self.target == other.target
        )


def _relation_key(target: _RelationTarget) -> Hashable:
    # Base-class buckets can contain equal targets of different concrete types.
    key = (type(target), target)
    try:
        hash(key)
    except TypeError:
        return _UnhashableRelation(target)
    # hash(key) succeeded above; type checkers cannot infer that from the union.
    return t.cast(Hashable, key)


def _relation_source_key(source: _RelationTarget) -> Hashable:
    if isinstance(source, EntityRef):
        return source
    try:
        hash(source)
    except TypeError:
        return _UnhashableRelation(source)
    return source


class Storage:
    def __init__(self) -> None:
        self._entities: dict[EntityRef, Entity] = {}
        self._key_additions = 0
        self._key_moves = 0
        self._relation_revision = 0
        self._relations: defaultdict[Hashable, _RelationBuckets] = defaultdict(
            functools.partial(defaultdict, _RelationBucket)
        )

    def _check_primary_key(
        self, field: Field, value: Hashable, entity: Entity | None = None
    ) -> EntityRef:
        key = EntityRef(field, value)
        current = self._entities.get(key)
        if current is not None and current is not entity:
            raise DuplicateKeyError(f"{field}={value} already in storage")
        return key

    def rekey(
        self, root: Entity, target: Entity, field: object, new_key: Hashable
    ) -> None:
        """Rewrite a key and its references within a loaded document."""
        from corm._rekey import rekey

        rekey(self, root, target, field, new_key)

    def add(self, entity: Entity) -> None:
        keys = [
            self._check_primary_key(field, getattr(entity, field.name))
            for field in entity.__pk_fields__ or ()
        ]
        for key in keys:
            self._index_entity(key, entity)

    def _index_entity(self, key: EntityRef, entity: Entity) -> None:
        self._key_additions += 1
        pending = self._relations.pop(key, None)
        if pending:
            source_key = _relation_source_key(entity)
            current = self._relations.get(source_key)
            if current is None:
                self._relations[source_key] = pending
            else:
                self._relation_revision += 1
                for relation, matches in pending.items():
                    bucket = current[relation]
                    for target_key, target in matches.items():
                        bucket.setdefault(target_key, target)
                    bucket.revision = self._relation_revision
        self._entities[key] = entity

    def _set_primary_key(self, entity: Entity, field: Field, value: Hashable) -> None:
        origin = t.cast(str, field.origin)
        moves = []
        for key_field in entity.__pk_fields__ or ():
            if key_field.origin != origin:
                continue
            old_key = EntityRef(key_field, getattr(entity, key_field.name))
            if self._entities.get(old_key) is not entity:
                continue
            new_key = self._check_primary_key(key_field, value, entity=entity)
            if old_key != new_key:
                moves.append((old_key, new_key))

        entity._data[origin] = value
        for old_key, new_key in moves:
            self._key_moves += 1
            del self._entities[old_key]
            self._index_entity(new_key, entity)

    def get(self, field: object, entity_key: Hashable) -> Entity | None:
        # An annotated primary key looks like its value type on the class.
        return self._entities.get(EntityRef(field, entity_key))

    def iter_entities(self, entity_type: type[_EntityT]) -> t.Iterator[_EntityT]:
        """Iterate over indexed instances of a type, including subclasses.

        Each object is yielded once by identity. Iteration scans the live
        primary-key index in unspecified order; index-changing writes must not
        overlap its consumption.
        """
        seen: set[int] = set()
        for entity in self._entities.values():
            if isinstance(entity, entity_type) and id(entity) not in seen:
                seen.add(id(entity))
                yield entity

    def get_entities(self, entity_type: type[_EntityT]) -> list[_EntityT]:
        """Return a snapshot of indexed instances, including subclasses."""
        return list(self.iter_entities(entity_type))

    def _key_relation_source(self, field: object, key: Hashable) -> Entity | EntityRef:
        entity = self.get(field, key)
        if entity is None:
            return EntityRef(field, key)
        return entity

    def make_key_relation(
        self,
        field_from: object,
        key_from: Hashable,
        relation_type: Hashable,
        to: Entity,
    ) -> None:
        source = self._key_relation_source(field_from, key_from)
        self.make_relation(from_=source, to_=to, relation_type=relation_type)

    def make_relation(
        self,
        from_: Entity | EntityRef,
        to_: Entity | EntityRef,
        relation_type: Hashable,
    ) -> None:
        # TODO: probably weakref will be better
        relations = self._relations[_relation_source_key(from_)]
        target_type = type(to_)
        matches = relations[target_type, relation_type]
        key = _relation_key(to_)

        if key in matches:
            raise RelationError(
                f"Relation type {relation_type!r} already exists between "
                f"{_relation_endpoint(from_)} and {_relation_endpoint(to_)}"
            )

        # Recreated buckets must not reuse a revision held by a list snapshot.
        self._relation_revision += 1
        matches[key] = to_
        matches.revision = self._relation_revision
        for base in _relation_base_types(target_type):
            bucket = relations[base, relation_type]
            bucket[key] = to_
            bucket.revision = self._relation_revision

    def _get_relation_bucket(
        self,
        entity: Entity | EntityRef | None,
        related_entity_type: type[object],
        relation_type: Hashable,
    ) -> _RelationBucket:
        relations = (
            self._relations.get(_relation_source_key(entity))
            if entity is not None
            else None
        )
        if relations is None:
            return _EMPTY_BUCKET
        return relations.get((related_entity_type, relation_type), _EMPTY_BUCKET)

    def _reorder_relations(
        self,
        entity: Entity | EntityRef,
        relation_type: Hashable,
        ordered_targets: Iterable[_RelationTarget],
    ) -> None:
        relations = self._relations[_relation_source_key(entity)]
        self._relation_revision += 1
        for target in ordered_targets:
            key = _relation_key(target)
            target_type = type(target)
            for entity_type in (target_type, *_relation_base_types(target_type)):
                bucket = relations[entity_type, relation_type]
                bucket[key] = bucket.pop(key)
                bucket.revision = self._relation_revision

    def get_related_entities(
        self,
        entity: Entity | EntityRef,
        related_entity_type: type[_TargetT],
        relation_type: Hashable,
    ) -> list[_TargetT]:
        matches = self._get_relation_bucket(entity, related_entity_type, relation_type)
        # Storage indexes targets by their concrete type and all Entity bases.
        return t.cast("list[_TargetT]", list(matches.values()))

    def get_one_related_entity(
        self,
        entity: Entity | EntityRef,
        related_entity_type: type[_TargetT],
        relation_type: Hashable,
    ) -> _TargetT | None:
        matches = self._get_relation_bucket(entity, related_entity_type, relation_type)
        return t.cast("_TargetT | None", next(iter(matches.values()), None))

    def remove_relation(
        self,
        from_: Entity | EntityRef,
        to_: Entity | EntityRef,
        relation_type: Hashable,
    ) -> None:
        target_type = type(to_)
        source_key = _relation_source_key(from_)
        relations = self._relations.get(source_key)
        matches = (
            relations.get((target_type, relation_type), _EMPTY_BUCKET)
            if relations
            else _EMPTY_BUCKET
        )
        key = _relation_key(to_)
        if relations is None or key not in matches:
            raise RelationError(
                f"Relation type {relation_type!r} does not exist between "
                f"{_relation_endpoint(from_)} and {_relation_endpoint(to_)}"
            )

        self._relation_revision += 1
        for entity_type in (target_type, *_relation_base_types(target_type)):
            bucket_key = (entity_type, relation_type)
            bucket = relations[bucket_key]
            del bucket[key]
            bucket.revision = self._relation_revision
            if not bucket:
                del relations[bucket_key]
        if not relations:
            del self._relations[source_key]

    def remove_relations(
        self,
        entity: Entity | EntityRef,
        related_entity_type: type[_RelationTarget],
        relation_type: Hashable,
    ) -> None:
        matches = self.get_related_entities(entity, related_entity_type, relation_type)
        for related in matches:
            self.remove_relation(entity, related, relation_type)
