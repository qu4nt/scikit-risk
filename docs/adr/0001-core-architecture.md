# ADR 0001: Core architecture for scikit-risk v2

## Status

Accepted — 2026-12-19.

Open questions / maintainer confirmations:

- Confirm the final module names (`model`, `engine`, `results`/`analytics`,
  `reporting`, `io`, `cli`, `ui`) as they are introduced.
- Confirm whether NetworkX remains an internal graph implementation detail or
  is replaced by a custom DAG representation later.
- Confirm the scope/timing of decision and optimization nodes (scenarios are
  planned for v0.4; stochastic optimization is post-1.0 backlog).

## Context

The legacy `RiskProject` class inherits from `networkx.DiGraph` and combines
model definition, distribution sampling, recursive evaluation, statistics,
plotting and Markdown report generation in one class. Operations and
distributions are looked up dynamically on the class, and evaluation state lives
on graph nodes. This made the prototype quick to build, but it causes:

- incorrect resampling of shared stochastic predecessors in diamond graphs and
  no cycle/validation checks;
- weak reproducibility and unclear ownership of random streams;
- tight coupling between modelling, analysis, presentation and reporting;
- difficulty sharing logic across a Python API, CLI, UI and report renderer.

The project needs a layered architecture that supports reproducible academic
research, consulting deliverables and multiple interfaces without duplicating
domain logic.

## Decision

Split scikit-risk into explicit layers with clear responsibilities:

| Layer | Responsibility |
|---|---|
| Model definition | Declarative `Model` with validated nodes (inputs, distributions, formulas/operations, outputs), correlations, scenarios and metadata. No sampling or I/O side effects. |
| Distributions | Distribution registry/specifications, parameter validation, truncation, empirical distributions, fitting, goodness-of-fit and dependence/copula sampling utilities. |
| Simulation engine | Topological evaluation, vectorized/chunked execution, row-wise callables, deterministic RNG streams, sampling strategies (MC, LHS, QMC) and parallel execution. Returns a `SimulationResult`. |
| Results and analytics | Immutable result container plus summary statistics, uncertainty/convergence diagnostics, risk metrics, sensitivity analysis, scenarios and backtesting. Pure functions/methods that do not render or write output implicitly. |
| Model I/O and reproducibility | Versioned YAML serialization, JSON Schema validation, canonical hashing, run manifests, replay and data import/export. |
| Reporting | Report data contracts, Quarto templates and HTML/PDF/DOCX rendering driven by model + results + manifest artifacts. |
| Interfaces | CLI and local UI call a shared application service layer over the public model/engine/results APIs. Presentation layers contain no simulation or analytics logic. |

Additional architecture constraints:

- `Model` is the primary public API for defining and running simulations.
  Users do not need to subclass a graph class or rely on `getattr` dispatch.
- Evaluation happens once per node in topological order per run/chunk; cycles
  and invalid graphs fail validation before sampling.
- Graph libraries (e.g. NetworkX) may be used internally, but their APIs are
  not part of the public modelling contract.
- The legacy `RiskProject` remains as a compatibility shim only; it receives
  bug fixes but no new modelling features. Its deprecation/removal is governed
  by ADR-0004.
- Reporting and UI depend on public results/model APIs and serialized
  artifacts, never on engine internals. Plotting/reporting must not write files
  unless an explicit output path is provided.

## Consequences

Positive:

- Single source of truth for model semantics; CLI, UI, reports and notebooks
  produce consistent results.
- Correctness and reproducibility can be tested at layer boundaries
  (validation, engine determinism, analytics formulas, report contracts).
- Enables chunked/parallel execution, Quarto reporting and a Python-first UI
  without reimplementing the engine.
- The legacy API can be deprecated cleanly instead of blocking the redesign.

Negative / trade-offs:

- More packages and interfaces than the single-file prototype; requires
  discipline to avoid circular dependencies and logic leaking into UI/reporting.
- Migration work is needed for existing examples and `RiskProject` users.
- Some intermediate APIs will remain experimental until the public API is
  stabilized (see ADR-0004).

## Alternatives considered

- **Continue evolving `RiskProject` in place:** least short-term effort, but
  keeps the correctness, testability and coupling problems and blocks CLI/UI
  reuse.
- **Build separate applications per interface:** would duplicate modelling and
  analytics logic and undermine reproducibility.
- **Adopt a third-party simulation/orchestration framework as the core:** adds
  heavy dependencies and does not provide the required risk-analytics and
  reporting workflows out of the box.

## References

- ADR-0002 (deterministic RNG), ADR-0003 (model format), ADR-0004 (API policy),
  ADR-0005 (docs/reporting), ADR-0006 (tooling).
- Roadmap plan items P1-01, P1-04, P2-01 to P2-08, P3-01, P4-01, P5-01.
- `.github/plan/README.md` and `.github/plan/tooling-decisions.md`.
