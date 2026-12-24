# Tutorials

These tutorials are guided, runnable introductions to the main scikit-risk workflows. Start with **Your first model**, then follow the topic that matches your task. Every tutorial uses the v2 `Model` API and can be run from a normal Python session or a notebook.

## Before you begin

Install scikit-risk with [uv](<https://docs.astral.sh/uv/>) and Python 3.11 or newer:

```
uv add scikit-risk
```

For local development inside this repository:

```
uv sync --locked --extra plot
uv run python examples/model_quickstart.py
```

## Learning path

| Tutorial | You will learn | Estimated time |
| --- | --- | --- |
| [Your first model](<https://qu4nt.github.io/scikit-risk/dev/tutorials/first-model.html>) | Build a deterministic Monte Carlo model, run it, and read summary, risk and provenance results. | 10 min |
| [Distributions](<https://qu4nt.github.io/scikit-risk/dev/tutorials/distributions.html>) | Choose continuous, discrete, truncated, empirical and binned distributions. | 10 min |
| [Correlated inputs](<https://qu4nt.github.io/scikit-risk/dev/tutorials/correlations.html>) | Declare a target Spearman correlation matrix and inspect achieved diagnostics. | 8 min |
| [Sensitivity analysis](<https://qu4nt.github.io/scikit-risk/dev/tutorials/sensitivity.html>) | Identify local drivers with sensitivity/tornado tables and global Sobol indices. | 12 min |
| [Scenarios and sweeps](<https://qu4nt.github.io/scikit-risk/dev/tutorials/scenarios.html>) | Compare named strategies, weighted mixtures and parameter sweeps. | 12 min |
| [CLI and output](<https://qu4nt.github.io/scikit-risk/dev/tutorials/cli-ui.html>) | Run the full workflow from `skrisk`, use JSON automation and explicit output directories. | 10 min |

## Where to go next

- **How-to guides** answer specific questions such as fitting a distribution, rendering a report, or exporting a reproducibility package.
- **Theory and methods** explains the Monte Carlo, RNG, correlation, risk, sensitivity and convergence formulas with references.
- **Examples gallery** links to the runnable reference models and a downloadable Quarto reference report.
- **API Reference** documents every public class and function from source docstrings.

> [!TIP]
>
> **Diátaxis learning paths**
>
> The documentation is organized by intent: **Tutorials** are guided lessons, **How-to guides** are goal-oriented recipes, **Theory and methods** explain the mathematics, and **API Reference** is the exact interface contract.
