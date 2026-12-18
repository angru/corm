import pytest

from corm import AccessMode, Entity, Field, Nested, Relationship, Storage


def test_nested():
    storage = Storage()

    class Address(Entity):
        street: str

    class User(Entity):
        id: int
        name: str = Field(default="Bob")
        address: Address = Nested(entity_type=Address)

    john = User(
        data={
            "id": 1,
            "name": "John",
            "description": "john smith",
            "address": {
                "street": "kirova",
            },
        },
        storage=storage,
    )

    assert john.address.street == "kirova"


def test_optional_nested_list():
    class Child(Entity):
        name: str

    class Parent(Entity):
        children: list[Child] | None = Nested(default=None)

    for data in ({"children": None}, {}):
        parent = Parent(data, Storage())
        assert parent.children is None
        assert parent.dict() == {"children": None}
        assert parent.dict(strip_none=True) == {}

    parent = Parent({"children": []}, Storage())
    assert parent.children == []
    assert parent.dict() == {"children": []}
    assert parent.dict(strip_none=True) == {"children": []}


def test_self_related():
    class Item(Entity):
        id: int = Field(pk=True)
        items: list["Item"] = Nested(
            entity_type="Item",
            many=True,
            back_relation=True,
            default=list,
        )
        parent: "Item" = Relationship(entity_type="Item")

    storage = Storage()
    item1 = Item(
        {
            "id": 1,
            "items": [
                {
                    "id": 2,
                    "items": [
                        {
                            "id": 4,
                        }
                    ],
                },
                {
                    "id": 3,
                },
            ],
        },
        storage,
    )
    item2, item3 = item1.items
    item4 = storage.get(Item.id, 4)

    assert item1.id == 1
    assert item1.parent is None

    assert item2.id == 2
    assert item2.parent == item1
    assert item2.items == [item4]

    assert item3.id == 3
    assert item3.parent == item1
    assert item3.items == []


def test_set_value():
    class Address(Entity):
        street: str

    class User(Entity):
        id: int
        address: Address = Nested(entity_type=Address)

    storage = Storage()
    john = User(
        data={
            "id": 1,
            "name": "John",
            "description": "john smith",
            "address": {
                "street": "kirova",
            },
        },
        storage=storage,
    )

    address = Address(data={"street": "lenina"}, storage=storage)
    john.address = address

    assert john.address is address
    assert john.dict() == {
        "id": 1,
        "name": "John",
        "description": "john smith",
        "address": {
            "street": "lenina",
        },
    }


def test_set_value_many():
    class Address(Entity):
        street: str

    class User(Entity):
        id: int
        addresses: list[Address] = Nested(entity_type=Address, many=True)

    storage = Storage()
    john = User(
        data={
            "id": 1,
            "name": "John",
            "description": "john smith",
            "addresses": [
                {
                    "street": "kirova",
                }
            ],
        },
        storage=storage,
    )

    address = Address(data={"street": "lenina"}, storage=storage)
    john.addresses = [address]

    assert john.addresses == [address]
    assert john.dict() == {
        "id": 1,
        "name": "John",
        "description": "john smith",
        "addresses": [
            {
                "street": "lenina",
            }
        ],
    }


def test_nested_list_extend_itself(monkeypatch):
    class Child(Entity):
        name: str

    class Parent(Entity):
        children: list[Child] = Nested(Child, many=True)

    parent = Parent({"children": [{"name": "first"}, {"name": "second"}]}, Storage())
    children = parent.children
    original = list(children)
    append = children.append
    appended = []

    def bounded_append(child):
        assert len(appended) < len(original), "extend appended too many items"
        appended.append(child)
        append(child)

    monkeypatch.setattr(children, "append", bounded_append)
    children.extend(children)

    assert appended == original
    assert children == original * 2
    assert parent.dict() == {"children": [{"name": "first"}, {"name": "second"}] * 2}


def test_set_value_many_without_load():
    class Child(Entity):
        name: str

    class Parent(Entity):
        children: list[Child] = Nested(
            Child, many=True, mode=AccessMode.GET | AccessMode.SET
        )

    storage = Storage()
    parent = Parent({}, storage)
    child = Child({"name": "first"}, storage)

    parent.children = [child]

    assert parent.children == [child]
    assert "children" not in parent.dict()


def test_set_value_with_back_relationship():
    class Address(Entity):
        street: str
        user: "User" = Relationship(entity_type="User")

    class User(Entity):
        id: int
        address: Address = Nested(
            entity_type=Address,
            back_relation=True,
        )

    storage = Storage()
    john = User(
        data={
            "id": 1,
            "name": "John",
            "description": "john smith",
            "address": {
                "street": "kirova",
            },
        },
        storage=storage,
    )

    old_address = john.address

    assert old_address.user is john

    address = Address(data={"street": "lenina"}, storage=storage)
    john.address = address

    assert old_address.user is None
    assert address.user == john
    assert john.address is address
    assert john.dict() == {
        "id": 1,
        "name": "John",
        "description": "john smith",
        "address": {
            "street": "lenina",
        },
    }


def test_set_value_many_with_back_relationship():
    class Address(Entity):
        street: str
        user: "User" = Relationship(entity_type="User")

    class User(Entity):
        id: int
        addresses: list[Address] = Nested(
            entity_type=Address,
            back_relation=True,
            many=True,
        )

    storage = Storage()
    john = User(
        data={
            "id": 1,
            "name": "John",
            "description": "john smith",
            "addresses": [
                {
                    "street": "kirova 1",
                },
                {
                    "street": "kirova 2",
                },
            ],
        },
        storage=storage,
    )

    old_address1, old_address2 = john.addresses

    address1 = Address(data={"street": "lenina 1"}, storage=storage)
    address2 = Address(data={"street": "lenina 2"}, storage=storage)
    john.addresses = [address1, address2]

    assert old_address1.user is None
    assert old_address2.user is None
    assert address1.user is john
    assert address2.user is john
    assert john.dict() == {
        "id": 1,
        "name": "John",
        "description": "john smith",
        "addresses": [
            {
                "street": "lenina 1",
            },
            {
                "street": "lenina 2",
            },
        ],
    }


@pytest.mark.parametrize("many", [False, True], ids=["single", "list"])
def test_reassign_nested_with_origin_and_back_relationship(many):
    class Address(Entity):
        street: str
        user: "User" = Relationship(entity_type="User")

    class User(Entity):
        address = Nested(
            entity_type=Address, many=many, back_relation=True, origin="address_data"
        )

    storage = Storage()
    old_data = [{"street": "first"}, {"street": "second"}]
    new_data = [{"street": "third"}, {"street": "fourth"}]
    user = User({"address_data": old_data if many else old_data[0]}, storage)
    old_addresses = list(user.address) if many else [user.address]
    new_addresses = [Address(data, storage) for data in new_data[: len(old_addresses)]]

    assert all(address.user is user for address in old_addresses)

    user.address = new_addresses if many else new_addresses[0]

    if many:
        assert user.address == new_addresses
    else:
        assert user.address is new_addresses[0]
    assert all(address.user is None for address in old_addresses)
    assert all(address.user is user for address in new_addresses)
    assert user.dict() == {"address_data": new_data if many else new_data[0]}


def test_change_back_relationship_when_many():
    class Address(Entity):
        street: str
        user: "User" = Relationship(entity_type="User")

    class User(Entity):
        id: int
        addresses: list[Address] = Nested(
            entity_type=Address,
            back_relation=True,
            many=True,
        )

    storage = Storage()
    john = User(
        data={
            "id": 1,
            "name": "John",
            "description": "john smith",
            "addresses": [
                {
                    "street": "kirova 1",
                },
                {
                    "street": "kirova 2",
                },
            ],
        },
        storage=storage,
    )

    old_address1, old_address2 = john.addresses

    john.addresses.remove(old_address1)

    assert old_address1.user is None
    assert old_address2.user is john

    john.addresses.clear()

    assert old_address1.user is None
    assert old_address2.user is None
    assert john.addresses == []

    address1 = Address(data={"street": "lenina 1"}, storage=storage)
    address2 = Address(data={"street": "lenina 2"}, storage=storage)

    john.addresses.append(address1)

    assert address1.user is john
    assert john.addresses == [address1]

    john.addresses.extend([address2])

    assert address2.user is john
    assert john.addresses == [address1, address2]
    assert john.dict() == {
        "id": 1,
        "name": "John",
        "description": "john smith",
        "addresses": [
            {
                "street": "lenina 1",
            },
            {
                "street": "lenina 2",
            },
        ],
    }

    with pytest.raises(ValueError):
        john.addresses = None
