# Changelog

All notable changes to corm are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

## 0.2.1

### Changed

- Assigning or replacing the targets of an unpaired `KeyNested` field now raises
  `RelationError` for an entity from another `Storage` or of the wrong type, as
  `append()` already did. Code that relied on the silent key copy must load the
  target into the same storage.
- Moving an entity into its own branch of a paired `Nested` tree now raises
  `RelationError`.

### Fixed

- Keep reverse relations in step when a key is written directly to the field
  that is the `origin` of a paired `KeyNested`.
- Prevent cycles that silently dropped a branch from the exported document.
- Do not turn falsy entities into `None` in `KeyNested` writes, and keep
  `append()` of a base entity working after a subclass is declared.
- Release empty relation entries after the last link is removed.
- Preserve `null` when loading an unpaired nested list.

## 0.2.0

### Added

- Add `Storage.get_entities()` to return a new list of entities of the requested
  type from the primary-key index, including subclasses. The list contains
  each object once by identity, in unspecified order. Later additions leave
  the list's membership unchanged, and edits to the listed objects remain visible.
- Add a `Storage` entity snapshot method.

### Changed

- The base `Entity` uses slots. Direct subclasses can declare `__slots__ = ()`
  to omit the instance `__dict__` while retaining support for weak references.
- Appending to a `KeyNested` list no longer copies the key list a second time.

### Fixed

- Resolve zero-length `KeyNested` targets and relation sources that are
  unhashable.
- Update every primary key that shares an origin.
- Support postponed `Union[X, None]` relation annotations.
- Fix self-extension of nested lists and allow the first assignment to a nested
  list without loading it.
- Keep field access working on falsy entities.
- Keep `ClassVar` as a class attribute, preserve an inherited primary key and
  field priority under multiple inheritance, and isolate default values between
  instances.
- Fix short entity name lookup with aliases.
- Preserve values when export keys are swapped, skip excluded fields before
  resolving export values, and preserve reverse relations when preparing keys
  fails.
- Fix reassignment of nested fields with custom origins and drop deferred
  back-references when a `KeyNested` list is replaced.

## 0.1.0

The library API and behavior from 0.0.7 carry forward into 0.1.0. The
release audit verified the following public contracts:

- Paired relationships via `back_populates` and continued support for
  deprecated `back_relation` declarations.
- Document-scoped `Storage.rekey()` with conflict checks before writes.
- Typed `Storage.iter_entities()` with subclass inclusion, identity
  deduplication and unspecified iteration order.
- Persistent `append()` on unpaired `KeyNested` lists, preserving existing
  records and unresolved references.

## 0.0.7

### Added

- Add `Storage.iter_entities` to enumerate indexed entities by type.
  ([#5](https://github.com/angru/corm/issues/5))

## 0.0.6

### Added

- Add document-scoped `Storage.rekey` to rewrite a primary key and its loaded
  document references. ([#9](https://github.com/angru/corm/issues/9))

### Fixed

- Persist appends to unpaired `KeyNested` lists while preserving existing raw
  records and unresolved references. ([#75](https://github.com/angru/corm/issues/75))

## 0.0.5

### Added

- Omit top-level output keys with `entity.dict(exclude=["id"])`.
  ([#7](https://github.com/angru/corm/issues/7))
- Add runnable recipes for request-scoped storage, copying and renumbering a
  document, and transforming input and output with FastAPI or cattrs.

### Changed

- Allocate paired-list revision counters on the first edit. On CPython 3.14.5,
  retained Python allocations fell by 13.9% in the read benchmark and 2.2% in
  the benchmark that removes and restores each link.
  ([#65](https://github.com/angru/corm/pull/65))

## 0.0.4

### Added

- Pair a `Nested` or `KeyNested` field with a reverse `Relationship` using
  `back_populates`. Editing either side updates both fields.
  ([#33](https://github.com/angru/corm/pull/33))
- Infer the related entity type and whether it is a list from annotations.
  ([#32](https://github.com/angru/corm/pull/32))
- Ship a `py.typed` marker and expose a `CormError` hierarchy for library errors.
  ([#34](https://github.com/angru/corm/pull/34))
- Automate PyPI publishing and GitHub Releases from version tags.
  ([#29](https://github.com/angru/corm/pull/29))
- Add runnable documentation examples and benchmarks for document setup and
  traversal. ([#35](https://github.com/angru/corm/pull/35),
  [#36](https://github.com/angru/corm/pull/36))

### Changed

- Require Python 3.11 or newer and test on Python 3.11 through 3.15. Use uv,
  Ruff, and pre-commit for development.
  ([#28](https://github.com/angru/corm/pull/28))
- Expose `AccessMode` as a combinable `IntFlag`.
  ([#34](https://github.com/angru/corm/pull/34))
- Update paired list relationships incrementally on append and remove.
  Repeated `owner.targets.append(item)` calls can reuse unretained list views
  on GIL-enabled CPython. Previously retained views and dictionary exports
  keep their contents. ([#42](https://github.com/angru/corm/pull/42))

### Deprecated

- Use `back_populates` for new reverse links. The `back_relation` argument
  remains available and emits a deprecation warning.
  ([#33](https://github.com/angru/corm/pull/33))

### Removed

- Remove the unused `corm.hooks` module.
  ([#27](https://github.com/angru/corm/pull/27))

### Fixed

- Preserve nested entity data when exporting dictionaries. Fix field inference
  and relationship reassignment, and reject duplicate keys before loading
  relationships for the duplicate entity.
  ([#27](https://github.com/angru/corm/pull/27))
- Resolve relationships to instances of subclasses of the declared type.
  ([#30](https://github.com/angru/corm/pull/30))
- Keep primary-key lookup in sync with key changes and keep relation reads
  from changing the index. Index relation membership while preserving order.
  ([#31](https://github.com/angru/corm/pull/31))
- Preserve raw input keys that share a name with a `Relationship` field
  when exporting an entity with `dict()`. ([#40](https://github.com/angru/corm/pull/40))
- Allow a redefined owner class to take over its `back_populates` pair.
  Instances of the previous class are stale after the handoff.
  ([#41](https://github.com/angru/corm/pull/41))
