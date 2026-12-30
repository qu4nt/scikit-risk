# scikit-risk

**scikit-risk** is an open-source Python library for Monte Carlo probabilistic modeling, simulation and risk analysis, designed for academic research and consulting workflows.

> [!WARNING]
>
> **Pre-alpha**
>
> scikit-risk is in pre-alpha (`0.1.0`). The public API and model format are still evolving. See the [roadmap](<https://github.com/qu4nt/scikit-risk/blob/main/.github/plan/README.md>) and [architecture decisions](<https://qu4nt.github.io/scikit-risk/dev/adr/index.html>) for the planned direction.

## Start here

- [Tutorials](<https://qu4nt.github.io/scikit-risk/dev/tutorials/index.html>) — guided, runnable lessons, including the progressive [Riverbend Coffee course](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>), focused topic tutorials and the tutorial authoring/verification guides.
- [How-to guides](<https://qu4nt.github.io/scikit-risk/dev/how-to/index.html>) — task recipes for fitting distributions, rendering reports, launching the local UI workbench, building reproducibility packages and migrating from `RiskProject`.
- [Theory and methods](<https://qu4nt.github.io/scikit-risk/dev/theory/index.html>) — formulas, assumptions, limitations and references for Monte Carlo, RNG streams, copulas, VaR/CVaR, Sobol and convergence diagnostics.
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) — complete Python API rendered from source docstrings with `mkdocstrings`.
- [Local UI workbench](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) — optional local-first NiceGUI shell (`uv sync --extra ui`, `uv run skrisk ui`) with localhost-only binding, workspace-confined paths and a UI-independent service layer.
- [Examples gallery](<https://qu4nt.github.io/scikit-risk/dev/examples.html>) — runnable reference models with published Quarto HTML/PDF reference reports, an academic manuscript example, previews, source bundles, citations and interpretation notes.
- [Contributing to the documentation](<https://qu4nt.github.io/scikit-risk/dev/contributing.html>) — local `uv run zensical serve` workflow, Diátaxis structure, offline/LLM search and versioned Pages deployment.

## Core documentation

- [Public API and versioning](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>) — stable top-level import surface, typing/docstring guarantees, convenience helpers and the semantic-versioning/deprecation policy.
- [Command-line interface](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>) — `skrisk` commands (`init`, `validate`, `run`, `list-distributions`, `sensitivity`, `fit`, `scenarios`, `report`, `export`, `schema`, `replay`, `ui`, `mcp`), Rich progress/tables, stable exit codes, JSON/CSV automation, shared service layer and consulting/academic workflows.
- [MCP server for AI clients](<https://qu4nt.github.io/scikit-risk/dev/guides/mcp.html>) — `skrisk mcp`, which lets an AI client write, validate, run and compare models in a local workspace.
- [Migrating from RiskProject](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>) — legacy compatibility shim, behavior differences/removals and a complete Miller bidding before/after walkthrough.
- [Guides: row-wise operations and ragged values](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>) — when and how to use per-observation callables and deterministic row RNGs.
- [Guides: portable model files and JSON Schema](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>) — versioned YAML model format, generated JSON Schema, safe loading, reference model files and migration hooks.
- [Guides: data import and result export](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>) — CSV/XLSX loading with validation, column mapping, missing-value policies, manifest-compatible data hashes, and tidy CSV/Parquet result bundle exports.
- [Guides: reproducibility packages](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>) — deterministic run manifests, replay verification and one-command academic reproducibility archives (`skrisk export`) with model YAML, environment/uv lock export, input data hashes/copies, result tables, Quarto source/report, citation metadata, README reproduction commands and checksummed package manifests.
- [Guides: report bundles and Quarto reports](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>) — versioned report data contract from models/results/manifests, packaged Quarto templates, consulting/technical/academic section presets, executive-ready content with placeholders, logo/colors/typography/contact/footer branding, headless HTML/PDF/DOCX rendering with Typst or optional LaTeX, CLI/bundle rendering and bibliography/provenance documentation.
- [Guides: correlated inputs](<https://qu4nt.github.io/scikit-risk/dev/guides/correlated-inputs.html>) — target Spearman correlation matrices, Gaussian copula and Iman-Conover sampling, and achieved-correlation diagnostics.
- [Guides: local sensitivity and tornado data](<https://qu4nt.github.io/scikit-risk/dev/guides/sensitivity-analysis.html>) — Spearman/Pearson associations, standardized regression coefficients, variance contributions, conditional measures and tornado-ready tables.
- [Guides: summary statistics and convergence](<https://qu4nt.github.io/scikit-risk/dev/guides/summary-statistics.html>) — structured summaries, Monte Carlo uncertainty, batch means/bootstrap confidence intervals and convergence diagnostics.
- [Guides: risk metrics](<https://qu4nt.github.io/scikit-risk/dev/guides/risk-metrics.html>) — VaR, CVaR/expected shortfall, exceedance/target probabilities, CDF/percentile queries and stoplight threshold tables.
- [Guides: sampling and global sensitivity](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>) — Latin Hypercube and randomized Sobol/Halton sampling, variance reduction, sampling manifests, and Saltelli/Jansen global Sobol indices with bootstrap uncertainty and convergence diagnostics.
- [Guides: result visualization](<https://qu4nt.github.io/scikit-risk/dev/guides/visualization.html>) — headless histogram/density, CDF, exceedance, box/violin, discrete pie/bar, scatter and tornado charts with themes, per-node configs, chart specs and explicit output paths.
- [Guides: scenarios and sweeps](<https://qu4nt.github.io/scikit-risk/dev/guides/scenarios.html>) — named scenario overrides, weights, deterministic scenario comparison tables, CDF/stoplight and dominance views, parameter sweeps and Miller bid-sweep workflow.
- [Guides: backtesting and calibration](<https://qu4nt.github.io/scikit-risk/dev/guides/calibration.html>) — simulated vs observed summary/quantile comparisons, PIT and calibration checks, KS/Anderson-Darling/discrete tests, CRPS/log score, warnings and interpretation limits.
- [Guides: parallel and chunked execution](<https://qu4nt.github.io/scikit-risk/dev/guides/parallel-execution.html>) — process-based chunk workers, deterministic streams, progress/cancellation, BLAS thread limits, platform behavior and performance/memory benchmarks.
- [Architecture decisions](<https://qu4nt.github.io/scikit-risk/dev/adr/index.html>) — ADRs covering architecture, RNG, model format, API policy, documentation/reporting, development tooling and the local-first NiceGUI UI architecture.
- [Español](<https://qu4nt.github.io/scikit-risk/dev/es/index.html>) — documentación para usuarios en español.
- [Contributing](<https://github.com/qu4nt/scikit-risk/blob/main/CONTRIBUTING.md>) — development workflow, tests, linting and documentation commands.

## Quickstart

Install with [uv](<https://docs.astral.sh/uv/>) and Python 3.11 or newer:

```
uv add scikit-risk
```

A minimal model with the v2 `Model` API:

```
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

The legacy `RiskProject` graph API remains available as a deprecated compatibility shim until no earlier than `v1.0.0`; every construction emits a `DeprecationWarning`. New models and examples use the declarative `Model` API; see the [RiskProject migration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>). See the runnable reference examples in the [examples gallery](<https://qu4nt.github.io/scikit-risk/dev/examples.html>), including [Miller bidding](<https://github.com/qu4nt/scikit-risk/blob/main/examples/miller_rowwise.py>), [camera warranty](<https://github.com/qu4nt/scikit-risk/blob/main/examples/camera_warranty.py>), [Investing for Retirement](<https://github.com/qu4nt/scikit-risk/blob/main/examples/retirement_planning.py>), [Selling Condos at Blackstone Development](<https://github.com/qu4nt/scikit-risk/blob/main/examples/selling_condos.py>) and [March Madness](<https://github.com/qu4nt/scikit-risk/blob/main/examples/march_madness.py>).

## Local documentation preview

```
uv sync --locked --group docs
uv run zensical serve
uv run zensical build --strict
```

The generated site is written to `site/` and automatically deployed to GitHub Pages from `main` and `v*` release tags. See [Contributing to the documentation](<https://qu4nt.github.io/scikit-risk/dev/contributing.html>) for details.
