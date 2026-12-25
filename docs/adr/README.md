# Architecture Decision Records (ADRs)

This directory records the significant architectural and process decisions for
scikit-risk. ADRs capture **why** a decision was made, the alternatives
considered, and the consequences so contributors can work consistently as the
project moves from the legacy prototype to the v2 platform for academic
research and consulting.

## Index

| ADR | Title | Status |
|---|---|---|
| [0001](0001-core-architecture.md) | Core architecture for scikit-risk v2 | Accepted |
| [0002](0002-deterministic-rng.md) | Deterministic per-node random number streams | Accepted |
| [0003](0003-model-format-and-expressions.md) | Versioned model format and safe expressions | Accepted |
| [0004](0004-api-and-deprecation-policy.md) | Public API, versioning and deprecation policy | Accepted |
| [0005](0005-docs-and-reporting-toolchain.md) | Documentation and reporting toolchain | Accepted |
| [0006](0006-development-tooling.md) | Development tooling and CI | Accepted |
| [0007](0007-ui-architecture.md) | Local-first UI architecture (NiceGUI shell and service boundary) | Accepted |
| [0008](0008-dag-canvas-spike.md) | DAG canvas spike outcome (read-only custom Vue preview) | Accepted |

## When is an ADR required?

Write an ADR (or update an existing one) when a change:

- introduces or changes a public API contract, data/model file format, RNG or
  reproducibility guarantee;
- adds or replaces a major dependency or toolchain component (documentation,
  reporting, UI, packaging, CI/release tooling);
- alters the architecture or boundaries between core, analytics, CLI, UI and
  reporting layers;
- makes a decision that will be expensive to reverse or that future
  contributors will need to understand.

Small bug fixes, refactors that preserve behavior and routine documentation
changes do not need an ADR unless they change one of the above.

## Process

1. Open an issue or discussion describing the problem and proposed decision.
2. Copy the format below to `docs/adr/NNNN-short-title.md` using the next
   available number.
3. Set the status to **Proposed** while it is under review and list any open
   questions that need maintainer decisions explicitly under the status.
4. Update the index in this README and link the ADR from related issues/PRs.
5. Once agreed, mark it **Accepted** with the date. If a later decision
   replaces it, mark the old ADR **Superseded by ADR-NNNN** (do not delete it)
   and add the new ADR.

## ADR format

```markdown
# ADR NNNN: Title

## Status

Accepted | Proposed | Superseded by ADR-NNNN | Deprecated — YYYY-MM-DD

Open questions / maintainer confirmations:
- ...

## Context

What problem or forces require a decision?

## Decision

What was decided?

## Consequences

Positive, negative and follow-up consequences.

## Alternatives considered

Other options and why they were not chosen.

## References

Related ADRs, issues, plan entries and external links.
```
