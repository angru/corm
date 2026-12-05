# Open feature requests

Stages 0–2 of the [roadmap](https://github.com/angru/corm/issues/26) shipped in [Corm 0.0.4](https://pypi.org/project/corm/0.0.4/), including documentation and benchmarks.

The following proposals are candidates for stage 3. Work begins when an external user requests a feature for a concrete use case.

- [Expanded Query API](https://github.com/angru/corm/issues/5)
- [Exclude fields during entity creation](https://github.com/angru/corm/issues/6)

Indexed entities are already available through `Storage.iter_entities()` and
`Storage.get_entities()`. See
[Enumerating indexed entities](usage/storage.md#enumerating-indexed-entities).

For entities with the same class name in different modules, see
[Models with the same name](usage/relationships.md#models-with-the-same-name).
For independent requests or jobs, see
[Storage for concurrent work](usage/storage.md#storage-for-concurrent-work).
To create an independent graph, see
[Copy a document into another store](usage/storage.md#copy-a-document-into-another-store).
