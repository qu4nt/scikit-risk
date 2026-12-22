# Backtesting and simulated-vs-observed calibration

`compare_simulated_observed(...)` and
`SimulationResult.compare_observed(node, observed)` compare simulated output
samples against observed data and return a structured `ComparisonResult` with
summary/quantile differences, PIT diagnostics, goodness-of-fit tests, scoring
rules, calibration tables and explicit warnings.

```python
import numpy as np
from skrisk import Model, compare_simulated_observed

model = Model(seed=42, nsim=5_000)
model.add_distribution("demand", "normal", {"loc": 100.0, "scale": 15.0})
model.add_output_formula("revenue", "100.0 * demand")
result = model.run()

observed = np.loadtxt("observed_revenue.csv")  # NumPy array, list or pandas Series
comparison = result.compare_observed(
    "revenue",
    observed,
    quantiles=(0.05, 0.25, 0.5, 0.75, 0.95),
    calibration_levels=(0.05, 0.25, 0.5, 0.75, 0.95),
)
print(comparison.summary_table())
print(comparison.calibration_table())
print(comparison.to_dict()["ks"])
if not comparison.passed:
    print(comparison.warnings)
```

The module-level function `compare_simulated_observed(simulated, observed)`
accepts NumPy arrays, pandas `Series`, one-column `DataFrame`s, lists and
generic one-dimensional numeric iterables; no specific data source is required.
Aliases include `compare_samples`, `compare_to_observed`,
`compare_simulation_to_observed`, `simulated_vs_observed` and `backtest`.
`skrisk.backtesting` re-exports the same API.

## Diagnostics

### Summary and quantile comparison

`comparison.summary_table()` contains `mean`, `std`, `min`, `max`, `median`
and the requested quantiles (`p05`, `p25`, `p50`, `p75`, `p95` by default) with
`simulated`, `observed`, `difference = observed - simulated` and
`relative_difference` columns. `comparison.quantile_table(quantiles=...)`
returns a focused quantile table.

### Probability integral transform (PIT) and calibration

For each observed value `y`, the empirical PIT against the simulated sample is
computed with deterministic mid-ranks:

```text
u(y) = (count(sim < y) + 0.5 * count(sim == y) + 0.5) / (n_sim + 1)
```

`result.pit_values` stores these values (and `result.pit_table(n_bins=...)`
returns their histogram). Under a well-calibrated continuous predictive
distribution, `u` is approximately Uniform(0, 1). The result reports:

- PIT uniformity KS test (`pit_uniformity_ks_statistic`,
  `pit_uniformity_ks_pvalue`, `pit_uniformity_passed`);
- PIT chi-square bin test when at least five observations per bin are expected
  (`pit_chi_square_*`, `pit_chi_square_bins`, `pit_chi_square_dof`);
- PIT Anderson-Darling statistic computed with the same one-sample
  diagnostic helper used by distribution fitting
  (`pit_anderson_darling_statistic`);
- nominal vs empirical calibration curves via
  `result.calibration_table(levels=...)` with columns `nominal`, `expected`,
  `empirical`, `observed`, `difference`, `abs_difference`, `count_le` and
  `n_observed`;
- calibration error summaries (`calibration_max_abs_deviation`,
  `calibration_mean_abs_deviation`, `calibration_rmse`, alias
  `calibration_error`) and a configurable tolerance check
  (`calibration_tolerance=0.15` by default).

### Goodness-of-fit tests

- Two-sample Kolmogorov-Smirnov (`ks_statistic`, `ks_pvalue`, `ks_passed`).
- Two-sample Anderson-Darling (`anderson_darling_statistic`,
  `anderson_darling_pvalue`, `anderson_darling_passed`; aliases `ad_statistic`,
  `ad_pvalue`).
- For discrete/boolean samples, a dedicated discrete chi-square
  goodness-of-fit test (`discrete_chi_square_statistic`,
  `discrete_chi_square_pvalue`, `discrete_chi_square_passed`,
  `discrete_chi_square_bins`, `discrete_chi_square_dof`) is used for the
  overall `passed` decision because continuous PIT/AD approximations are
  unreliable under ties. Continuous PIT tests are still reported for
  inspection with an explicit warning.

`passed` (aliases `calibrated`, `is_calibrated`, `ok`) is true when the
applicable statistical tests do not reject at `alpha` (default `0.05`) and the
calibration curve deviation is within tolerance for continuous data.

### Scoring rules

- **CRPS** (`crps`, alias `mean_crps`): mean empirical continuous ranked
  probability score over the valid observations using the sorted-sample
  formula `mean(|X - y|) - sum((2i - n - 1) X_(i)) / n²`. Lower is better and
  CRPS works for continuous, discrete and boolean samples.
- **Log score** (`log_score`, alias `mean_log_score`): mean log predictive
  density from a Gaussian KDE fitted to continuous simulated samples
  (`log_score_method="gaussian_kde"`). Higher (less negative) is better. For
  discrete/boolean samples or degenerate simulated samples it is unavailable
  (`None`) and an explicit warning is added. Very low out-of-support densities
  are floored at the smallest positive float and warned about.

### Serialization, tables and plots

`ComparisonResult.to_dict()` / `to_json()` / `to_manifest()` return
deterministic JSON-friendly diagnostics including summary records, tests,
PIT values/tables, calibration curves, scores, warnings and metadata.
`to_dataframe(table="summary"|"quantiles"|"pit"|"calibration")` returns a
pandas table suitable for reports.

Headless plot methods use the shared visualization theme/config and write files
only when `save_path` is supplied:

```python
comparison.plot_pit(save_path="plots/pit.png")
comparison.plot_calibration()
comparison.plot_cdf_comparison()
```

## Edge cases and warnings

- **Non-finite observations:** NaN/infinite values are excluded with valid/
  missing counts and a warning; if no finite values remain an
  `InvalidParameterError` is raised.
- **Small samples:** fewer than 10 observations in either sample adds a
  warning; PIT chi-square is skipped when fewer than 5 observations per bin
  are expected.
- **Ties/discrete/boolean data:** mid-rank PIT values are discrete; ties are
  reported (`ties_present=True`) with warnings about approximate continuous
  tests, and boolean observations are treated as 0/1.
- **Out-of-support observations:** observed values below `min(simulated)` or
  above `max(simulated)` are counted in `out_of_support_count` with a warning;
  PIT values remain deterministic near 0/1.
- **Constant simulated samples:** a warning is emitted; Anderson-Darling may
  be unavailable and is reported as `None`.
- Invalid inputs (empty, multidimensional, non-numeric or multi-column
  DataFrames) raise `InvalidParameterError` with clear messages.

## Interpretation and limitations

- **Finite samples:** KS, Anderson-Darling and PIT tests lose power in small
  observed samples, and p-values depend on simulated sample size. Synthetic
  well-calibrated cases typically pass while shifted/scaled distributions fail
  with small p-values, larger summary/quantile deviations, calibration error,
  and worse CRPS/log score.
- **Dependence:** both samples are treated as exchangeable i.i.d. draws.
  Temporal autocorrelation, cross-series dependence or regime changes can
  invalidate p-values and calibration curves; consider thinning, block
  bootstrap or scenario conditioning first.
- **Discrete/boolean data:** use the discrete goodness-of-fit diagnostic and
  CRPS; continuous PIT/log-score approximations are not appropriate and are
  flagged.
- **Empirical support:** out-of-support observations cannot be represented by
  the simulated sample; they are explicitly flagged rather than silently
  interpolated.
- **Post-hoc calibration warning:** if simulation parameters were tuned to fit
  the same observed data, the resulting calibration tests are optimistic and
  should be validated on held-out observations.
- **CRPS/log score interpretation:** scores are relative measures for model
  comparison, not hypothesis tests; log score in particular depends on the KDE
  bandwidth choice.

## References

- Gneiting, T., & Raftery, A. E. (2007). Strictly proper scoring rules,
  prediction, and estimation. *Journal of the American Statistical
  Association*, 102(477), 359–378.
- Diebold, F. X., Gunther, T. A., & Tay, A. S. (1998). Evaluating density
  forecasts with applications to financial risk management. *International
  Economic Review*, 39(4), 863–883.
- Anderson, T. W., & Darling, D. A. (1952). Asymptotic theory of certain
  goodness-of-fit criteria based on stochastic processes. *Annals of
  Mathematical Statistics*, 23(2), 193–212.
- Scholz, F. W., & Stephens, M. A. (1987). K-sample Anderson-Darling tests.
  *Journal of the American Statistical Association*, 82(399), 918–924.
- Azzalini, A., & Bowman, A. W. (1990). A look at some data on the Old Faithful
  geyser. *Applied Statistics*, 39(3), 357–365.
