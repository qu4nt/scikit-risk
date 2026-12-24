# ADR 0004: Public API, versioning and deprecation policy

## Status

Accepted — 2026-12-19.

Open questions / maintainer confirmations (resolved in P3-04):

- Confirmed: remove the legacy `RiskProject` shim no earlier than `v1.0.0`,
  finalized in the 1.0 readiness review. It emits `DeprecationWarning` with
  replacement and migration-guide pointer on construction and deprecated
  legacy methods.
- Confirmed: load the current model format and at least the previous format
  with explicit migrations; remove support only after the documented window.
- Confirmed: public names are re-exported from top-level `skrisk` and listed
  in a sorted, unique `__all__`; public callables carry PEP 484/604 annotations
  and NumPy-style docstrings; `py.typed` is shipped. Implementation-only
  modules/leading-underscore names are private and dynamic `__getattr__`
  export/proxy APIs are not part of the public contract.
- Confirmed: supported Python window is 3.11–3.15, matching package metadata
  and CI (ADR-0005/ADR-0006).

## Context

scikit-risk is currently pre-alpha (`0.1.0`) with a legacy `RiskProject` API
that is being replaced by the v2 `Model`/engine architecture. External users
will depend on Python APIs, model files, report bundles and CLI behavior for
research and consulting deliverables. We need predictable compatibility rules
and a migration path from the legacy API.

## Decision

1. **Semantic Versioning 2.0.0:** public releases use `MAJOR.MINOR.PATCH`.
   - After 1.0: MAJOR may break public contracts; MINOR adds backward-compatible
     functionality; PATCH fixes bugs without breaking contracts.
   - Before 1.0: minor releases may include breaking changes, but must still
     document them, prefer deprecation warnings where feasible, and provide
     migration notes in the changelog/docs.
2. **Definition of public API:** names re-exported from the top-level `skrisk`
   package or documented as public in the reference docs (with `__all__` and
   NumPy-style docstrings). Modules/objects with leading underscores are
   private and may change freely. Versioned public contracts also include the
   model YAML format version and RNG scheme version (see ADR-0002/0003).
3. **`Model` is the primary API; legacy compatibility:**
   - `v0.3.0` introduces the v2 `Model` and engine while keeping `RiskProject`
     functional (bug fixes only, no new features).
   - `v0.5.0` provides a documented compatibility shim/adapter and emits
     `DeprecationWarning` for legacy usage, with a migration guide and tests.
   - Removal of `RiskProject` is targeted for `v1.0.0` or later, confirmed in
     the 1.0 readiness review; until then warning messages name the replacement
     and removal target.
4. **Deprecation process:** for public APIs, emit a `DeprecationWarning` with
   `stacklevel` pointing to the caller, document the replacement and removal
   release in the changelog and docs, and keep the deprecated API working for
   at least one minor release before 1.0 and at least two minor releases after
   1.0 (security/correctness emergencies may shorten this with explicit notes).
5. **Breaking changes:** require an issue/ADR if architectural, a migration
   guide, changelog entry under `Changed`/`Removed`, and CI tests demonstrating
   the new contract. Never break public API in a patch release.
6. **Serialization and schema changes:** model format and RNG scheme changes are
   versioned independently of package version; loaders reject unsupported
   future versions clearly and provide explicit migration/core support for
   documented older versions. Report bundles/manifests record versions for
   replay.
7. **Experimental surface:** work in progress may be added as clearly marked
   experimental/internal modules before promotion; promotion to public API
   requires documentation and API tests.

## Consequences

Positive:

- Users can plan upgrades and rely on documented compatibility guarantees.
- Gives maintainers a clear process for retiring `RiskProject` while preserving
  reproducibility for existing models.
- Links Python API, file formats and RNG contracts into one governance policy.

Negative / trade-offs:

- Keeping legacy compatibility shims and migrations requires maintenance effort.
- Strict deprecation windows slow some cleanup; public API tests/docs need
  upkeep.

## Alternatives considered

- **No formal policy until 1.0:** fast for a prototype but risks breaking
  academic/consulting users and inconsistent API changes.
- **Immediate removal of `RiskProject`:** reduces maintenance but breaks the
  only documented API and examples before a mature replacement/migration path
  exists.
- **Calendar versioning without compatibility rules:** does not communicate
  breaking-change expectations to library users.

## References

- Roadmap plan items P0-06, P3-04, P6-08.
- `.github/plan/issues/P3-04.md`.
- Keep a Changelog format in `CHANGELOG.md`; ADR-0001/0002/0003.
