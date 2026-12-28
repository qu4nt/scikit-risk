# Tutorials

These tutorials are guided, runnable introductions to the main scikit-risk
workflows. Start with the progressive **Riverbend Coffee** course to build one
realistic model from a problem statement through reporting and reproducibility,
or choose a focused topic tutorial when you already know what you need.

Every tutorial uses the v2 `Model` API and can be run from Python, portable
YAML/CLI or the optional local-first Workbench.

## Before you begin

Install scikit-risk with [uv](https://docs.astral.sh/uv/) and Python 3.11 or
newer:

```bash
uv add scikit-risk
```

For local development inside this repository:

```bash
uv sync --locked --extra plot
uv run python examples/model_quickstart.py
```

## Progressive learning paths

| Path | You will learn | Estimated time |
| --- | --- | --- |
| [Flagship: Riverbend Coffee](coffee-cart/index.md) | Build a complete decision model incrementally: problem statement, distributions, safe formulas, row-wise operations, correlations, calibration, risk, sensitivity, scenarios, YAML/CLI, visualization, reports, reproducibility, DAG diagrams and the full local-first Workbench walkthrough. Chapters 0–15 and the appendix labs are available now. | ~6–7 h full; ~3 h core path (chapters 0–8 + reporting) |
| [Appendices and labs](appendices/index.md) | Complete capability labs: all 17 distributions, safe expressions and all 25 operations, custom Python extensions, CLI cookbook and `RiskProject` migration. | ~1.5–2 h for all five |
| [Tutorial authoring guide](authoring-guide.md) | The voice, chapter template, code/checkpoint/DAG/screenshot/equation/callout conventions and checklist used by all tutorials. | Reference (10 min) |
| [Capability matrix](verification/feature-matrix.md) | Draft audit mapping every public Python API, CLI command and Workbench feature to theory, planned tutorial chapters, labels and verification status. | Reference |
| [Workbench parity audit](verification/workbench-parity-audit.md) | What the Workbench can author today, which gaps will be implemented for tutorials and which workflows are documented hybrid bridges. | Reference |

Planned companion capstones reuse the flagship structure for distinct domains:

- **Miller contract bidding** — row-wise competition, scenarios/sweeps and
  consulting reports.
- **Camera warranty and reliability** — lifetime distributions, conditional
  claims, calibration and academic manuscripts.
- **Retirement planning** — historical scenario sampling, compounding and
  lower-tail risk.

## Focused topic tutorials

| Tutorial | You will learn | Estimated time |
| --- | --- | --- |
| [Your first model](first-model.md) | Build a deterministic Monte Carlo model, run it, and read summary, risk and provenance results. | 10 min |
| [Distributions](distributions.md) | Choose continuous, discrete, truncated, empirical and binned distributions. | 10 min |
| [Correlated inputs](correlations.md) | Declare a target Spearman correlation matrix and inspect achieved diagnostics. | 8 min |
| [Sensitivity analysis](sensitivity.md) | Identify local drivers with sensitivity/tornado tables and global Sobol indices. | 12 min |
| [Scenarios and sweeps](scenarios.md) | Compare named strategies, weighted mixtures and parameter sweeps. | 12 min |
| [CLI and output](cli-ui.md) | Run the full workflow from `skrisk`, use JSON automation and explicit output directories. | 10 min |

## Verify tutorials locally

Run the full tutorial acceptance suite (checkpoints, YAML parity, DAG
snapshots, CLI examples, report/DAG checks and docs lint) with one command:

```bash
uv sync --locked --group dev
uv run pytest tests/tutorials
```

Optional extras use explicit gates: install the extra you need
(`--extra plot`, `--extra excel`, `--extra parquet`, `--extra execute`,
`--extra report` or `--extra ui`) and set the matching `SKRISK_REQUIRE_*`
variable when a missing tool should fail instead of skip. CI runs the base,
plot, report, Workbench user, browser E2E and optional-extras paths; see the
[tutorial authoring guide](authoring-guide.md#optional-extras-in-tests-and-ci)
and [documentation contributing guide](../contributing.md) for the full matrix.

## Where to go next

- **How-to guides** answer specific questions such as fitting a distribution,
  rendering a report, or exporting a reproducibility package.
- **Theory and methods** explains the Monte Carlo, RNG, correlation, risk,
  sensitivity and convergence formulas with references.
- **Examples gallery** links to the runnable reference models and a downloadable
  Quarto reference report.
- **API Reference** documents every public class and function from source
  docstrings.
- **Local UI workbench** explains the optional NiceGUI application, its
  screenshots, local-first security notes and how to run the same model
  graphically.

!!! tip "Diátaxis learning paths"

    The documentation is organized by intent: **Tutorials** are guided lessons,
    **How-to guides** are goal-oriented recipes, **Theory and methods** explain
    the mathematics, and **API Reference** is the exact interface contract.
