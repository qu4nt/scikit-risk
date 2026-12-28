# scikit-risk

**scikit-risk** is an open-source Python library for Monte Carlo probabilistic
modeling, simulation and risk analysis, designed for academic research and
consulting workflows.

!!! warning "Pre-alpha"

    scikit-risk is in pre-alpha (`0.1.0`). The public API and model format are
    still evolving. See the [roadmap](https://github.com/qu4nt/scikit-risk/blob/main/.github/plan/README.md)
    and [architecture decisions](adr/README.md) for the planned direction.

## Start here

- [Tutorials](tutorials/index.md) — guided, runnable lessons, including the
  progressive [Riverbend Coffee course](tutorials/coffee-cart/index.md),
  focused topic tutorials and the tutorial authoring/verification guides.
- [How-to guides](how-to/index.md) — task recipes for fitting distributions,
  rendering reports, launching the local UI workbench, building reproducibility
  packages and migrating from `RiskProject`.
- [Theory and methods](theory/index.md) — formulas, assumptions, limitations
  and references for Monte Carlo, RNG streams, copulas, VaR/CVaR, Sobol and
  convergence diagnostics.
- [API Reference](api.md) — complete Python API rendered from source
  docstrings with `mkdocstrings`.
- [Local UI workbench](how-to/ui.md) — optional local-first NiceGUI shell
  (`uv sync --extra ui`, `uv run skrisk ui`) with localhost-only binding,
  workspace-confined paths and a UI-independent service layer.
- [Examples gallery](examples.md) — runnable reference models with published
  Quarto HTML/PDF reference reports, an academic manuscript example, previews,
  source bundles, citations and interpretation notes.
- [Contributing to the documentation](contributing.md) — local
  `uv run zensical serve` workflow, Diátaxis structure, offline/LLM search and
  versioned Pages deployment.

## Core documentation

- [Public API and versioning](guides/public-api.md) — stable top-level import
  surface, typing/docstring guarantees, convenience helpers and the
  semantic-versioning/deprecation policy.
- [Command-line interface](guides/cli.md) — `skrisk` commands (`init`,
  `validate`, `run`, `list-distributions`, `sensitivity`, `fit`, `scenarios`,
  `report`, `export`, `schema`, `replay`, `ui`, `mcp`), Rich progress/tables, stable
  exit codes, JSON/CSV automation, shared service layer and consulting/academic
  workflows.
- [MCP server for AI clients](guides/mcp.md) — `skrisk mcp`, which lets an AI
  client write, validate, run and compare models in a local workspace.
- [Migrating from RiskProject](guides/migrating-from-riskproject.md) — legacy
  compatibility shim, behavior differences/removals and a complete Miller
  bidding before/after walkthrough.
- [Guides: row-wise operations and ragged values](guides/rowwise-operations.md)
  — when and how to use per-observation callables and deterministic row RNGs.
- [Guides: portable model files and JSON Schema](guides/model-files.md) —
  versioned YAML model format, generated JSON Schema, safe loading, reference
  model files and migration hooks.
- [Guides: data import and result export](guides/data-import-export.md) —
  CSV/XLSX loading with validation, column mapping, missing-value policies,
  manifest-compatible data hashes, and tidy CSV/Parquet result bundle
  exports.
- [Guides: reproducibility packages](guides/reproducibility.md) —
  deterministic run manifests, replay verification and one-command academic
  reproducibility archives (`skrisk export`) with model YAML, environment/uv
  lock export, input data hashes/copies, result tables, Quarto source/report,
  citation metadata, README reproduction commands and checksummed package
  manifests.
- [Guides: report bundles and Quarto reports](guides/reporting.md) —
  versioned report data contract from models/results/manifests, packaged
  Quarto templates, consulting/technical/academic section presets, executive-ready
  content with placeholders, logo/colors/typography/contact/footer branding,
  headless HTML/PDF/DOCX rendering with Typst or optional LaTeX,
  CLI/bundle rendering and bibliography/provenance documentation.
- [Guides: correlated inputs](guides/correlated-inputs.md) — target Spearman
  correlation matrices, Gaussian copula and Iman-Conover sampling, and
  achieved-correlation diagnostics.
- [Guides: local sensitivity and tornado data](guides/sensitivity-analysis.md)
  — Spearman/Pearson associations, standardized regression coefficients,
  variance contributions, conditional measures and tornado-ready tables.
- [Guides: summary statistics and convergence](guides/summary-statistics.md)
  — structured summaries, Monte Carlo uncertainty, batch means/bootstrap
  confidence intervals and convergence diagnostics.
- [Guides: risk metrics](guides/risk-metrics.md) — VaR, CVaR/expected
  shortfall, exceedance/target probabilities, CDF/percentile queries and
  stoplight threshold tables.
- [Guides: sampling and global sensitivity](guides/sampling-and-global-sensitivity.md)
  — Latin Hypercube and randomized Sobol/Halton sampling, variance reduction,
  sampling manifests, and Saltelli/Jansen global Sobol indices with
  bootstrap uncertainty and convergence diagnostics.
- [Guides: result visualization](guides/visualization.md) — headless
  histogram/density, CDF, exceedance, box/violin, discrete pie/bar, scatter
  and tornado charts with themes, per-node configs, chart specs and explicit
  output paths.
- [Guides: scenarios and sweeps](guides/scenarios.md) — named scenario
  overrides, weights, deterministic scenario comparison tables, CDF/stoplight
  and dominance views, parameter sweeps and Miller bid-sweep workflow.
- [Guides: backtesting and calibration](guides/calibration.md) — simulated vs
  observed summary/quantile comparisons, PIT and calibration checks,
  KS/Anderson-Darling/discrete tests, CRPS/log score, warnings and
  interpretation limits.
- [Guides: parallel and chunked execution](guides/parallel-execution.md) —
  process-based chunk workers, deterministic streams, progress/cancellation,
  BLAS thread limits, platform behavior and performance/memory benchmarks.
- [Architecture decisions](adr/README.md) — ADRs covering architecture, RNG,
  model format, API policy, documentation/reporting, development tooling and
  the local-first NiceGUI UI architecture.
- [Español](es/index.md) — documentación para usuarios en español.
- [Contributing](https://github.com/qu4nt/scikit-risk/blob/main/CONTRIBUTING.md)
  — development workflow, tests, linting and documentation commands.

## Quickstart

Install with [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer:

```bash
uv add scikit-risk
```

A minimal model with the v2 `Model` API:

```python
from skrisk import Model

model = Model(seed=42, nsim=10_000)
model.add_input("bid", 10_500)
model.add_distribution(
    "cost",
    "triangular",
    {"left": 9_000, "mode": 10_000, "right": 15_000},
)
model.add_output_formula("profit", "bid - cost")

result = model.run()
profit = result["profit"]
print(f"Expected profit: {profit.mean():,.2f}")
print(f"Probability of profit: {(profit > 0).mean():.1%}")
```

The legacy `RiskProject` graph API remains available as a deprecated
compatibility shim until no earlier than `v1.0.0`; every construction emits a
`DeprecationWarning`. New models and examples use the declarative `Model` API;
see the [RiskProject migration guide](guides/migrating-from-riskproject.md).
See the runnable reference examples in the [examples gallery](examples.md),
including
[Miller bidding](https://github.com/qu4nt/scikit-risk/blob/main/examples/miller_rowwise.py),
[camera warranty](https://github.com/qu4nt/scikit-risk/blob/main/examples/camera_warranty.py),
[Investing for Retirement](https://github.com/qu4nt/scikit-risk/blob/main/examples/retirement_planning.py),
[Selling Condos at Blackstone Development](https://github.com/qu4nt/scikit-risk/blob/main/examples/selling_condos.py)
and
[March Madness](https://github.com/qu4nt/scikit-risk/blob/main/examples/march_madness.py).

## Local documentation preview

```bash
uv sync --locked --group docs
uv run zensical serve
uv run zensical build --strict
```

The generated site is written to `site/` and automatically deployed to GitHub
Pages from `main` and `v*` release tags. See
[Contributing to the documentation](contributing.md) for details.
