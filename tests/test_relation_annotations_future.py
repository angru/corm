from __future__ import annotations

import typing
from types import SimpleNamespace
from typing import ClassVar as Shared
from typing import Union

import pytest

from corm import Entity, Nested, RegistryError, Relationship, Storage, registry


def test_postponed_class_vars_stay_on_the_class():
    class Base(Entity):
        group: Shared[str] = "staff"

    class Member(Base):
        kind: "typing.ClassVar[str]" = "member"  # noqa: UP037
        group: Shared[str]
        name: str

    data = {"name": "Amina"}
    member = Member(data, Storage())

    assert Member.kind == member.kind == "member"
    assert Member.group == member.group == "staff"
    assert data == member.dict() == {"name": "Amina"}


def test_postponed_class_var_with_a_local_alias():
    from typing import ClassVar as LocalClassVar

    class Member(Entity):
        kind: "LocalClassVar[str]" = "member"  # noqa: UP037
        name: str

    data = {"name": "Amina"}
    member = Member(data, Storage())

    assert Member.kind == member.kind == "member"
    assert data == member.dict() == {"name": "Amina"}


def test_postponed_class_var_with_a_parameterized_alias():
    MemberKind = typing.ClassVar[str]

    class Member(Entity):
        kind: MemberKind = "member"
        name: str

    data = {"name": "Amina"}
    member = Member(data, Storage())

    assert Member.kind == member.kind == "member"
    assert data == member.dict() == {"name": "Amina"}


def test_postponed_class_var_from_a_module_alias():
    te = pytest.importorskip("typing_extensions")

    class Member(Entity):
        kind: te.ClassVar[str] = "member"
        name: str

    data = {"name": "Amina"}
    member = Member(data, Storage())

    assert Member.kind == member.kind == "member"
    assert data == member.dict() == {"name": "Amina"}


def test_postponed_class_var_from_a_nested_namespace():
    aliases = SimpleNamespace(types=SimpleNamespace(MemberKind=typing.ClassVar[str]))

    class Member(Entity):
        kind: aliases.types.MemberKind = "member"
        name: str

    data = {"name": "Amina"}
    member = Member(data, Storage())

    assert Member.kind == member.kind == "member"
    assert data == member.dict() == {"name": "Amina"}


def test_infer_from_postponed_annotations():
    class User(Entity):
        addresses: typing.Optional[list[Address]] = Nested()  # noqa: UP045
        manager: "User | None" = Nested(default=None)  # noqa: UP037
        contacts: typing.List["Address"] = Relationship()  # noqa: UP006, UP037
        primary: models.Primary = Relationship()  # noqa: F821

    with pytest.raises(
        RegistryError, match=r"User\.contacts.*Unknown entity 'Address'"
    ):
        User.contacts.entity_type

    class Address(Entity):
        pass

    class Primary(Entity):
        pass

    registry.add(Primary, name="models.Primary")
    user = User({"addresses": [{}]}, Storage())
    user.contacts = user.addresses
    primary = Primary({}, user.storage)
    user.primary = primary

    assert User.addresses.entity_type is Address
    assert User.manager.entity_type is User
    assert user.manager is None
    assert user.contacts == user.addresses
    assert user.primary is primary


def test_load_nested_relations_from_postponed_unions():
    class User(Entity):
        address: Union[Address, None] = Nested()  # noqa: UP007
        addresses: typing.Union[  # noqa: UP007, RUF036
            None, list[Address]
        ] = Nested()

    class Address(Entity):
        city: str

    user = User(
        {"address": {"city": "Nicosia"}, "addresses": [{"city": "Larnaca"}]},
        Storage(),
    )

    assert isinstance(user.address, Address)
    assert user.address.city == "Nicosia"
    (address,) = user.addresses
    assert isinstance(address, Address)
    assert address.city == "Larnaca"
