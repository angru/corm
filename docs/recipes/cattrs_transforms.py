from cattrs import Converter

from corm import Storage
from docs.examples.document_transforms import (
    Member,
    check_transforms,
    export_member,
    load_member,
)

converter = Converter()
converter.register_structure_hook(Member, lambda data, _: load_member(data, Storage()))
converter.register_unstructure_hook(Member, export_member)

if __name__ == "__main__":
    check_transforms(
        lambda data: converter.structure(data, Member), converter.unstructure
    )

    first = converter.structure(
        {"memberId": 7, "profile": {"name": "Amina", "internal_note": "First load"}},
        Member,
    )
    second = converter.structure(
        {"memberId": 7, "profile": {"name": "Sam", "internal_note": "Second load"}},
        Member,
    )

    assert first is not second
    assert first.storage is not second.storage
    assert first.storage.get(Member.id, 7) is first
    assert second.storage.get(Member.id, 7) is second
    assert converter.unstructure(first) == {"id": 7, "profile": {"name": "Amina"}}
    assert converter.unstructure(second) == {"id": 7, "profile": {"name": "Sam"}}
