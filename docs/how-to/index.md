# How-to guides

How-to guides are goal-oriented recipes for specific tasks. They assume some
familiarity with the [tutorials](../tutorials/index.md) and focus on the exact
API, CLI commands and failure modes you need.

## Main workflows

| Goal | Guide |
| --- | --- |
| Fit a probability distribution to observed data | [Fit distributions](fitting.md) |
| Build and customize a Quarto report | [Render reports](reports.md) |
| Launch the local NiceGUI workbench and inspect models/results | [Launch the local UI workbench](ui.md) |
| Archive a run and verify deterministic replay | [Build reproducibility packages](reproducibility.md) |
| Move a legacy model to the v2 API | [Migrate from RiskProject](migrating-from-riskproject.md) |

## Detailed guides

The longer reference-style guides cover individual subsystems in depth:

- [Local UI workbench (NiceGUI)](ui.md)
- [Portable model files and JSON Schema](../guides/model-files.md)
- [Data import and result export](../guides/data-import-export.md)
- [Correlated inputs](../guides/correlated-inputs.md)
- [Local sensitivity and tornado data](../guides/sensitivity-analysis.md)
- [Sampling and global Sobol sensitivity](../guides/sampling-and-global-sensitivity.md)
- [Scenarios, sweeps and strategy comparison](../guides/scenarios.md)
- [Summary statistics and convergence](../guides/summary-statistics.md)
- [Risk metrics: VaR, CVaR and stoplights](../guides/risk-metrics.md)
- [Visualization](../guides/visualization.md)
- [Calibration and backtesting](../guides/calibration.md)
- [Row-wise operations](../guides/rowwise-operations.md)
- [Parallel and chunked execution](../guides/parallel-execution.md)
- [Command-line interface](../guides/cli.md)
- [Public API and versioning](../guides/public-api.md)

## Choosing an approach

- For a new model, start with [Your first model](../tutorials/first-model.md).
- For stochastic assumptions, see [Distributions](../tutorials/distributions.md)
  and [Fit distributions](fitting.md).
- For exploratory analysis, use [Sensitivity analysis](../tutorials/sensitivity.md)
  and [Scenarios and sweeps](../tutorials/scenarios.md).
- For delivery, use [Render reports](reports.md) and
  [Build reproducibility packages](reproducibility.md).
