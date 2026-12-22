from functools import cached_property
from typing import ClassVar

import pytest

from corm import (
    AccessMode,
    Entity,
    EntityNotFoundError,
    Field,
    KeyNested,
    Nested,
    Relationship,
    Storage,
)


def test_access_mode_values():
    assert {mode.name: mode.value for mode in AccessMode.__members__.values()} == {
        "GET": 1,
        "SET": 2,
        "LOAD": 4,
        "DUMP": 8,
        "GET_LOAD": 5,
        "GET_DUMP": 9,
        "SET_LOAD": 6,
        "GET_LOAD_DUMP": 13,
        "SET_LOAD_DUMP": 14,
        "GET_SET_LOAD": 7,
        "ALL": 15,
    }


def test_get_set_mode_skips_loading_and_dumping():
    mode = AccessMode.GET | AccessMode.SET
    assert isinstance(mode, AccessMode)

    class User(Entity):
        note: str | None = Field(
            mode=mode, default="default", origin="raw_note", destination="saved_note"
        )

    user = User({"unrelated": True}, Storage())
    assert User.note.mode is mode
    assert user.note is None
    user.note = "temporary"
    assert user.note == "temporary"
    assert user.dict() == {"unrelated": True}


def test_base_entity():
    class User(Entity):
        id: int
        name: str = Field(default="Bob")
        description: str = "some text"

    storage = Storage()
    john = User(
        data={
            "id": 1,
            "name": "John",
            "address": "First st. 1",
        },
        storage=storage,
    )

    assert john.id == 1
    assert john.name == "John"
    assert john.description == "some text"

    john.name = "Not John"

    assert john.dict(strip_none=True) == {
        "id": 1,
        "name": "Not John",
        "description": "some text",
        "address": "First st. 1",
    }

    with pytest.raises(ValueError):
        User(
            data={"name": "Bob"},
            storage=storage,
        )


def test_class_var_stays_on_the_class():
    class Member(Entity):
        kind: ClassVar[str] = "member"
        name: str

    data = {"name": "Amina"}
    member = Member(data, Storage())

    assert Member.kind == member.kind == "member"
    assert data == member.dict() == {"name": "Amina"}


def test_cached_property_is_not_a_field():
    class Item(Entity):
        value: int
        _calls = 0

        @cached_property
        def doubled(self) -> int:
            self._calls += 1
            return self.value * 2

    item = Item({"value": 3}, Storage())

    assert item._calls == 0
    assert item.doubled == 6
    assert item.doubled == 6
    assert item._calls == 1
    assert "doubled" not in Item.__fields__
    assert item.dict() == {"value": 3}


def test_origin_destination_setting():
    class Data(Entity):
        attr1 = Field(origin="_attr1", destination="attr1_")
        attr2 = Field(origin="_attr2")
        attr3 = Field(destination="attr3_")

    storage = Storage()
    data = Data(
        data={
            "_attr1": 1,
            "_attr2": 2,
            "attr3": 3,
        },
        storage=storage,
    )

    assert data.attr1 == 1
    assert data.attr2 == 2
    assert data.attr3 == 3
    assert data.dict() == {
        "attr1_": 1,
        "_attr2": 2,
        "attr3_": 3,
    }


def test_export_with_swapped_destination_keys():
    class Data(Entity):
        a = Field(destination="b")
        b = Field(destination="a")

    raw_data = {"a": 1, "b": 2}
    data = Data(raw_data, Storage())

    assert data.dict() == {"b": 1, "a": 2}
    assert raw_data == {"a": 1, "b": 2}


def test_exclude_uses_top_level_output_keys():
    class Child(Entity):
        id: int

    class Parent(Entity):
        pk: int = Field(pk=True, origin="raw_id", destination="id")
        children: list[Child] = Nested()
        parents: list["Parent"] = Relationship()
        optional: str | None = None

    storage = Storage()
    parent = Parent(
        {"raw_id": 7, "children": [{"id": 1}], "extra": 9, "parents": "raw"},
        storage,
    )
    original = parent.dict()
    assert parent.dict(exclude=["raw_id", "pk", "missing"]) == original
    assert parent.dict(True, exclude=("id", "extra", "parents")) == {
        "children": [{"id": 1}]
    }
    assert parent.dict(exclude="children") == {
        "id": 7,
        "optional": None,
        "extra": 9,
        "parents": "raw",
    }
    assert parent.dict() == original
    assert storage.get(Parent.pk, 7) is parent


def test_exclude_skips_unresolved_key_nested_field():
    class Address(Entity):
        id: int = Field(pk=True)

    class User(Entity):
        name: str
        address: Address = KeyNested(
            Address.id,
            mode=AccessMode.GET_LOAD_DUMP,
            origin="address_id",
            destination="saved_address",
            required=True,
        )

    user = User({"name": "Amina", "address_id": 1, "extra": 9}, Storage())

    assert user.dict(exclude="saved_address") == {"name": "Amina", "extra": 9}
    with pytest.raises(EntityNotFoundError):
        user.dict()


def test_default_values():
    class Data(Entity):
        in_place = 1
        in_place_callable = list
        in_field = Field(default=2)
        in_field_callable = Field(default=list)

    data = Data(data={}, storage=Storage())

    assert data.in_place == 1
    assert data.in_place_callable is list  # NOTICE: expected behaviour
    assert data.in_field == 2
    assert data.in_field_callable == []
    assert Data({}, data.storage).in_field_callable is not data.in_field_callable


def test_mutable_defaults_are_isolated_between_instances():
    class Data(Entity):
        items = [{"name": "original"}]  # noqa: RUF012
        options = Field(default={"labels": ["original"]})

    storage = Storage()
    first = Data({}, storage)
    second = Data({}, storage)

    first.items[0]["name"] = "changed"
    first.options["labels"].append("changed")

    assert second.items == [{"name": "original"}]
    assert second.options == {"labels": ["original"]}

    raw_items = [{"name": "provided"}]
    raw_options = {"labels": ["provided"]}
    provided = Data({"items": raw_items, "options": raw_options}, storage)

    assert provided.items is raw_items
    assert provided.options is raw_options


def test_set_defaults_are_isolated_between_instances():
    class Data(Entity):
        labels = Field(default={"original"})

    storage = Storage()
    first = Data({}, storage)
    second = Data({}, storage)

    first.labels.add("changed")

    assert first.labels == {"original", "changed"}
    assert second.labels == {"original"}

    raw_labels = {"provided"}
    provided = Data({"labels": raw_labels}, storage)

    assert provided.labels is raw_labels


def test_diamond_inheritance_uses_the_overridden_field():
    class Base(Entity):
        value = "base"

    class Left(Base):
        pass

    class Right(Base):
        value = Field(pk=True, default="right")

    class Derived(Left, Right):
        pass

    storage = Storage()
    derived = Derived({}, storage)

    assert derived.value == "right"
    assert storage.get(Right.value, "right") is derived


def test_same_pk():
    class User(Entity):
        id: int = Field(pk=True)

    storage = Storage()
    User({"id": 1}, storage)

    with pytest.raises(ValueError):
        User({"id": 1}, storage)


def test_multiple_primary_keys():
    class User(Entity):
        id: int = Field(pk=True)
        guid: str = Field(pk=True)
        name: str

    storage = Storage()
    user = User({"id": 1, "guid": "1234", "name": "john"}, storage)

    assert storage.get(User.id, 1) == user
    assert storage.get(User.guid, "1234") == user
    assert storage.get(User.name, "john") is None


def test_change_field_value():
    class User(Entity):
        id: int = Field(pk=True, mode=AccessMode.GET_LOAD_DUMP)
        guid: str = Field(pk=True)
        name: str = Field(mode=AccessMode.GET_LOAD_DUMP)
        description: str

    storage = Storage()
    user = User(
        {
            "id": 1,
            "guid": "1234",
            "name": "john",
            "description": "",
        },
        storage,
    )

    with pytest.raises(ValueError):
        user.id = 2

    with pytest.raises(ValueError):
        user.name = "Bob"

    user.guid = "4321"
    user.description = "cool guy"

    assert user.dict() == {
        "id": 1,
        "guid": "4321",
        "name": "john",
        "description": "cool guy",
    }
