import gc
import weakref

import pytest

from corm import DuplicateKeyError, Entity, Field, Relationship, RelationType, Storage
from corm.storage import EntityRef


def test_add_by_primary_key():
    class User(Entity):
        id: int = Field(pk=True)

    storage = Storage()
    john = User(
        data={"id": 1},
        storage=storage,
    )

    assert storage.get(User.id, 1) == john


def test_add_by_inherited_and_local_primary_keys():
    class User(Entity):
        id: int = Field(pk=True)

    class Member(User):
        username: str = Field(pk=True)

    storage = Storage()
    member = Member({"id": 1, "username": "john"}, storage)

    assert storage.get(User.id, 1) is member
    assert storage.get(Member.username, "john") is member


def test_left_base_primary_key_takes_precedence():
    class Left(Entity):
        id: int = Field(pk=True)

    class Right(Entity):
        id: int = Field()

    class Member(Left, Right):
        pass

    storage = Storage()
    member = Member({"id": 1}, storage)

    assert storage.get(Left.id, 1) is member


def test_overridden_primary_key_is_not_indexed():
    class User(Entity):
        id: int = Field(pk=True)

    class Member(User):
        id: int = Field()

    storage = Storage()
    member = Member({"id": 1}, storage)

    assert member.id == 1
    assert storage.get(User.id, 1) is None
    assert storage.get(Member.id, 1) is None


def test_change_primary_key():
    class User(Entity):
        id: int = Field(pk=True)

    storage = Storage()
    user = User({"id": 1}, storage)
    user.id = 5
    user.id = 5

    assert user.id == 5
    assert storage.get(User.id, 5) is user
    assert storage.get(User.id, 1) is None


def test_primary_key_conflict_leaves_storage_and_data_unchanged():
    class User(Entity):
        id: int = Field(pk=True)

    storage = Storage()
    user = User({"id": 1}, storage)
    other = User({"id": 5}, storage)

    with pytest.raises(ValueError) as insert_error:
        User({"id": 5}, storage)
    with pytest.raises(ValueError) as assignment_error:
        user.id = 5

    assert str(assignment_error.value) == str(insert_error.value)
    assert user.id == 1
    assert other.id == 5
    assert storage.get(User.id, 1) is user
    assert storage.get(User.id, 5) is other


def test_second_primary_key_conflict_during_creation():
    class User(Entity):
        id: int = Field(pk=True)
        username: str = Field(pk=True)

    storage = Storage()
    user = User({"id": 1, "username": "john"}, storage)

    with pytest.raises(DuplicateKeyError):
        User({"id": 2, "username": "john"}, storage)

    assert storage.get(User.id, 2) is None
    assert storage.get(User.id, 1) is user
    assert storage.get(User.username, "john") is user


def test_change_one_of_two_primary_keys():
    class User(Entity):
        id: int = Field(pk=True, origin="user_id")
        username: str = Field(pk=True)

    storage = Storage()
    user = User({"user_id": 1, "username": "john"}, storage)
    user.id = 5

    assert user.dict() == {"user_id": 5, "username": "john"}
    assert storage.get(User.id, 1) is None
    assert storage.get(User.id, 5) is user
    assert storage.get(User.username, "john") is user


@pytest.mark.parametrize("attribute", ["id", "alias"])
def test_change_primary_keys_with_shared_origin(attribute):
    class User(Entity):
        id: int = Field(pk=True, origin="user_id")
        alternate_id: int = Field(pk=True, origin="user_id")
        alias: int = Field(origin="user_id")

    class ExternalUser(User):
        # Reserve a value in the second index only.
        id: int = Field(origin="user_id")

    storage = Storage()
    data = {"user_id": 1}
    user = User(data, storage)
    other = ExternalUser({"user_id": 5}, storage)

    setattr(user, attribute, 2)

    assert user.id == user.alternate_id == user.alias == 2
    for field in (User.id, User.alternate_id):
        assert storage.get(field, 1) is None
        assert storage.get(field, 2) is user

    with pytest.raises(DuplicateKeyError):
        setattr(user, attribute, 5)

    assert data == {"user_id": 2}
    assert storage.get(User.id, 2) is user
    assert storage.get(User.alternate_id, 2) is user
    assert storage.get(User.id, 5) is None
    assert storage.get(User.alternate_id, 5) is other


def test_read_missing_relation_does_not_modify_storage():
    class User(Entity):
        pass

    class Address(Entity):
        street: str
        user = Relationship(entity_type="User")
        users = Relationship(entity_type="User", many=True)

    storage = Storage()
    address = Address({"street": "x"}, storage)
    assert address.user is None
    assert address.users == []
    assert not storage._relations

    user = User({}, storage)
    storage.make_relation(address, user, RelationType.CHILD)
    before = set(storage._relations[address])
    assert address.user is None
    assert address.users == []
    assert set(storage._relations[address]) == before


def test_get_related_entities_returns_a_new_list():
    storage = Storage()
    source = Entity({}, storage)
    target = Entity({}, storage)
    related = RelationType.RELATED
    storage.make_relation(source, target, related)

    result = storage.get_related_entities(source, Entity, related)
    assert result == [target]
    assert result is not storage.get_related_entities(source, Entity, related)
    result.clear()
    assert storage.get_related_entities(source, Entity, related) == [target]


def test_make_relation():
    class User(Entity):
        id: int

    class Address(Entity):
        id: int

    storage = Storage()
    user = User(data={"id": 1}, storage=storage)
    address1 = Address(data={"id": 1}, storage=storage)
    address2 = Address(data={"id": 2}, storage=storage)

    storage.make_relation(
        from_=user,
        to_=address1,
        relation_type=RelationType.RELATED,
    )
    storage.make_relation(
        from_=user,
        to_=address2,
        relation_type=RelationType.CHILD,
    )

    assert (
        storage.get_one_related_entity(
            user,
            Address,
            RelationType.RELATED,
        )
        == address1
    )
    assert storage.get_related_entities(
        user,
        Address,
        RelationType.RELATED,
    ) == [address1]


def test_relations_from_unhashable_source():
    class Source(Entity):
        __hash__ = None

    storage = Storage()
    source = Source({}, storage)
    first = Entity({}, storage)
    second = Entity({}, storage)
    related = RelationType.RELATED

    assert storage.get_related_entities(source, Entity, related) == []
    storage.make_relation(source, first, related)
    storage.make_relation(source, second, related)
    assert storage.get_related_entities(source, Entity, related) == [first, second]
    assert storage.get_one_related_entity(source, Entity, related) is first

    storage._reorder_relations(source, related, [second, first])
    assert storage.get_related_entities(source, Entity, related) == [second, first]

    storage.remove_relation(source, first, related)
    assert storage.get_related_entities(source, Entity, related) == [second]
    storage.remove_relations(source, Entity, related)
    assert storage.get_one_related_entity(source, Entity, related) is None


def test_register_unhashable_source_with_pending_relation():
    class Source(Entity):
        id: int = Field(pk=True)
        __hash__ = None

    storage = Storage()
    target = Entity({}, storage)
    related = RelationType.RELATED
    ref = EntityRef(Source.id, 1)
    storage.make_key_relation(Source.id, 1, related, target)
    assert storage.get_one_related_entity(ref, Entity, related) is target

    source = Source({"id": 1}, storage)

    assert storage.get(Source.id, 1) is source
    assert storage.get_related_entities(source, Entity, related) == [target]
    assert storage.get_related_entities(ref, Entity, related) == []
    storage.remove_relation(source, target, related)
    assert storage.get_related_entities(source, Entity, related) == []


def test_remove_relation():
    class User(Entity):
        id: int

    class Address(Entity):
        id: int

    storage = Storage()
    user = User(data={"id": 1}, storage=storage)
    address1 = Address(data={"id": 1}, storage=storage)
    address2 = Address(data={"id": 2}, storage=storage)
    address3 = Address(data={"id": 3}, storage=storage)

    storage.make_relation(
        from_=user,
        to_=address1,
        relation_type=RelationType.RELATED,
    )
    storage.make_relation(
        from_=user,
        to_=address2,
        relation_type=RelationType.RELATED,
    )
    storage.make_relation(
        from_=user,
        to_=address3,
        relation_type=RelationType.PARENT,
    )

    assert storage.get_related_entities(
        user,
        Address,
        RelationType.RELATED,
    ) == [
        address1,
        address2,
    ]

    storage.remove_relation(user, address1, RelationType.RELATED)

    assert storage.get_related_entities(
        user,
        Address,
        RelationType.RELATED,
    ) == [address2]

    storage.make_relation(user, address1, RelationType.RELATED)
    with pytest.raises(ValueError, match="already exists"):
        storage.make_relation(user, address2, RelationType.RELATED)

    assert storage.get_related_entities(user, Address, RelationType.RELATED) == [
        address2,
        address1,
    ]


def test_remove_relations():
    class User(Entity):
        id: int

    class Address(Entity):
        id: int

    storage = Storage()
    user = User(data={"id": 1}, storage=storage)
    address1 = Address(data={"id": 1}, storage=storage)
    address2 = Address(data={"id": 2}, storage=storage)
    address3 = Address(data={"id": 3}, storage=storage)

    storage.make_relation(
        from_=user,
        to_=address1,
        relation_type=RelationType.RELATED,
    )
    storage.make_relation(
        from_=user,
        to_=address2,
        relation_type=RelationType.RELATED,
    )
    storage.make_relation(
        from_=user,
        to_=address3,
        relation_type=RelationType.PARENT,
    )

    assert storage.get_related_entities(
        user,
        Address,
        RelationType.RELATED,
    ) == [
        address1,
        address2,
    ]

    storage.remove_relations(user, Address, RelationType.RELATED)

    assert (
        storage.get_related_entities(
            user,
            Address,
            RelationType.RELATED,
        )
        == []
    )
    assert storage.get_related_entities(
        user,
        Address,
        RelationType.PARENT,
    ) == [address3]


def test_remove_last_relation_releases_entities():
    class Member(Entity):
        pass

    class Manager(Member):
        pass

    storage = Storage()
    team = Entity({}, storage)
    member = Member({}, storage)
    related = RelationType.RELATED
    storage.make_relation(team, member, related)
    refs = []

    for _ in range(50):
        source = Entity({}, storage)
        target = Manager({}, storage)
        refs.extend((weakref.ref(source), weakref.ref(target)))
        storage.make_relation(source, target, related)
        assert len(storage._relations) == 2
        assert len(storage._relations[source]) == 3

        storage.remove_relation(source, target, related)
        assert len(storage._relations) == 1
        assert source not in storage._relations
        del source, target

    gc.collect()
    assert all(ref() is None for ref in refs)
    assert storage.get_related_entities(team, Member, related) == [member]


def test_remove_subclass_relations_from_all_lookups():
    class Member(Entity):
        pass

    class Manager(Member):
        pass

    class Auditor(Entity):
        pass

    class Director(Manager, Auditor):
        pass

    class Contractor(Member):
        pass

    storage = Storage()
    team = Entity({}, storage)
    member = Member({}, storage)
    director = Director({}, storage)
    manager = Manager({}, storage)
    contractor = Contractor({}, storage)
    other_director = Director({}, storage)
    related = RelationType.RELATED
    for entity in (member, director, manager, contractor, other_director):
        storage.make_relation(team, entity, related)
    storage.make_relation(team, other_director, RelationType.PARENT)

    with pytest.raises(ValueError, match="already exists"):
        storage.make_relation(team, director, related)

    assert storage.get_related_entities(team, Entity, related) == [
        member,
        director,
        manager,
        contractor,
        other_director,
    ]
    assert storage.get_related_entities(team, Manager, related) == [
        director,
        manager,
        other_director,
    ]
    storage.remove_relation(team, director, related)
    assert storage.get_related_entities(team, Member, related) == [
        member,
        manager,
        contractor,
        other_director,
    ]
    assert storage.get_related_entities(team, Manager, related) == [
        manager,
        other_director,
    ]
    assert storage.get_one_related_entity(team, Director, related) is other_director
    assert storage.get_related_entities(team, Auditor, related) == [other_director]

    storage.remove_relations(team, Manager, related)
    assert storage.get_related_entities(team, Member, related) == [member, contractor]
    assert storage.get_related_entities(team, Manager, related) == []
    assert storage.get_related_entities(team, Director, related) == []
    assert storage.get_related_entities(team, Auditor, related) == []
    assert storage.get_related_entities(team, Director, RelationType.PARENT) == [
        other_director,
    ]
    assert {
        entity_type
        for entity_type, relation in storage._relations[team]
        if relation == related
    } == {Member, Contractor, Entity}

    storage.remove_relations(team, Member, related)
    assert storage.get_related_entities(team, Contractor, related) == []
    assert storage.get_related_entities(team, Entity, related) == []
    assert all(
        relation == RelationType.PARENT for _, relation in storage._relations[team]
    )

    storage.remove_relation(team, other_director, RelationType.PARENT)
    assert not storage._relations


@pytest.mark.parametrize("hashable", [False, True])
def test_equal_targets_of_different_classes_are_distinct_relations(hashable):
    class Member(Entity):
        __hash__ = (lambda self: 0) if hashable else None

        def __eq__(self, other):
            return isinstance(other, Member)

    class Manager(Member):
        pass

    storage = Storage()
    team = Entity({}, storage)
    manager = Manager({}, storage)
    member = Member({}, storage)
    related = RelationType.RELATED
    storage.make_relation(team, manager, related)
    storage.make_relation(team, member, related)

    equal_member = Member({}, storage)
    with pytest.raises(ValueError, match="already exists"):
        storage.make_relation(team, equal_member, related)

    storage.remove_relation(team, equal_member, related)
    (remaining,) = storage.get_related_entities(team, Member, related)
    assert remaining is manager
    assert storage.get_one_related_entity(team, Manager, related) is manager


def test_iter_entities_indexes_identity_and_subclasses():
    class Person(Entity):
        def __eq__(self, other):
            return isinstance(other, Person)

        __hash__ = None

    class Member(Person):
        id: int = Field(pk=True)
        alias: int = Field(pk=True)

    class Other(Entity):
        id: int = Field(pk=True)

    storage = Storage()
    first = Member({"id": 1, "alias": 10}, storage)
    second = Member({"id": 2, "alias": 20}, storage)
    Other({"id": 1}, storage)
    Person({}, storage)
    Member({"id": 3, "alias": 30}, Storage())

    assert first == second and first is not second
    assert {id(entity) for entity in storage.iter_entities(Person)} == {
        id(first),
        id(second),
    }
    assert len(list(storage.iter_entities(Member))) == 2
    assert next(storage.iter_entities(Other)).id == 1
    assert list(Storage().iter_entities(Person)) == []

    first.id = 4
    first.alias = 40
    assert {id(entity) for entity in storage.iter_entities(Person)} == {
        id(first),
        id(second),
    }


def test_iter_entities_is_lazy_and_reads_live_index():
    class User(Entity):
        id: int = Field(pk=True)

    storage = Storage()
    iterator = storage.iter_entities(User)
    user = User({"id": 1}, storage)
    assert next(iterator) is user
    with pytest.raises(StopIteration):
        next(iterator)


def test_get_entities_returns_identity_unique_snapshot_including_subclasses():
    class Person(Entity):
        pass

    class Member(Person):
        id: int = Field(pk=True)
        alias: int = Field(pk=True)

    storage = Storage()
    member = Member({"id": 1, "alias": 10}, storage)
    Person({}, storage)

    snapshot = storage.get_entities(Person)
    assert snapshot == [member]
    assert snapshot is not storage.get_entities(Person)

    Member({"id": 2, "alias": 20}, storage)
    assert snapshot == [member]
    assert len(storage.get_entities(Person)) == 2


def test_get_entities_snapshots_reflect_primary_key_change():
    class Member(Entity):
        id: int = Field(pk=True)
        alias: int = Field(pk=True)

    storage = Storage()
    member = Member({"id": 1, "alias": 10}, storage)
    before = storage.get_entities(Member)

    member.id = 2
    after = storage.get_entities(Member)

    assert storage.get(Member.id, 1) is None
    assert storage.get(Member.id, 2) is member
    (before_member,) = before
    (after_member,) = after
    assert before_member is member
    assert after_member is member
    assert before_member.id == 2
    assert after_member.id == 2
