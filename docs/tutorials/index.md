# Tutorials

These tutorials are guided, runnable introductions to the main scikit-risk
workflows. Start with **Your first model**, then follow the topic that matches
your task. Every tutorial uses the v2 `Model` API and can be run from a normal
Python session or a notebook.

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

## Learning path

| Tutorial | You will learn | Estimated time |
| --- | --- | --- |
| [Your first model](first-model.md) | Build a deterministic Monte Carlo model, run it, and read summary, risk and provenance results. | 10 min |
| [Distributions](distributions.md) | Choose continuous, discrete, truncated, empirical and binned distributions. | 10 min |
| [Correlated inputs](correlations.md) | Declare a target Spearman correlation matrix and inspect achieved diagnostics. | 8 min |
| [Sensitivity analysis](sensitivity.md) | Identify local drivers with sensitivity/tornado tables and global Sobol indices. | 12 min |
| [Scenarios and sweeps](scenarios.md) | Compare named strategies, weighted mixtures and parameter sweeps. | 12 min |
| [CLI and output](cli-ui.md) | Run the full workflow from `skrisk`, use JSON automation and explicit output directories. | 10 min |

## Where to go next

- **How-to guides** answer specific questions such as fitting a distribution,
  rendering a report, or exporting a reproducibility package.
- **Theory and methods** explains the Monte Carlo, RNG, correlation, risk,
  sensitivity and convergence formulas with references.
- **Examples gallery** links to the runnable reference models and a downloadable
  Quarto reference report.
- **API Reference** documents every public class and function from source
  docstrings.

!!! tip "Diátaxis learning paths"

    The documentation is organized by intent: **Tutorials** are guided lessons,
    **How-to guides** are goal-oriented recipes, **Theory and methods** explain
    the mathematics, and **API Reference** is the exact interface contract.
