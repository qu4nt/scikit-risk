# Summary statistics and convergence diagnostics

`SimulationResult.summary()` returns a structured `SummaryResult` with
descriptive statistics, Monte Carlo uncertainty and convergence diagnostics for
selected nodes (model outputs by default).

```python
from skrisk import Model

model = Model(seed=42, nsim=5_000)
model.add_distribution("cost", "normal", {"loc": 100.0, "scale": 15.0})
model.add_output_formula("profit", "120.0 - cost")
result = model.run()

summary = result.summary()  # defaults to output nodes
summary = result.summary(
    nodes=["profit"],
    percentiles=(0.05, 0.25, 0.5, 0.75, 0.95),
    confidence_level=0.95,
    method="batch_means",
)
print(summary.to_dataframe())
print(
    summary["profit"].mean,
    summary["profit"].mean_ci_lower,
    summary["profit"].mean_ci_upper,
    summary["profit"].converged,
)
```

`SummaryResult` supports `.to_dataframe()` (also `.to_df()`, `.to_frame()` and
`.dataframe`/`.table`), `.to_dict()`, `.to_json()`, `.to_records()` and
mapping-style node access. `.diagnostics` exposes per-node
`ConvergenceDiagnostics` objects with `running_mean`, `batch_means`,
`effective_sample_size`, `relative_ci_half_width` and `converged`.

## Conventions

- Numeric **finite** values are used for statistics and uncertainty; NaN and
  infinite observations are counted as missing (`valid_count` +
  `missing_count` = `count`).
- `std` is the sample standard deviation (`ddof=1` when at least two valid
  observations exist). `skewness` and `kurtosis` use SciPy's biased moment
  estimators (excess/Fisher kurtosis).
- **Boolean nodes** report `mean` as the proportion of `True` values, preserve
  boolean min/max/median/percentile estimates and set `skewness`/`kurtosis` to
  `None`; confidence intervals for the True proportion stay in `[0, 1]`.
- **Discrete integer nodes** keep integer extrema and report discrete `kind`
  metadata; mean/quantile uncertainty and skewness/kurtosis are still computed
  as moment/order-statistic summaries.
- **Categorical/object nodes** report valid counts and category frequencies;
  numeric statistics are omitted with a warning instead of producing misleading
  values.
- Percentiles may be passed as fractions in `[0, 1]` or percentages in
  `[0, 100]`; column/keys use labels such as `p05`, `p50`, `p95`.

## Uncertainty and convergence

### Batch means (default, deterministic)

Valid observations are split into contiguous batches (automatic batch count
scales with sample size; override with `n_batches=`). Batch means give the
standard error and Student-t confidence interval for the mean. Batch quantiles
give standard errors and confidence intervals for each requested quantile
(including the median). Running means and batch means are stored for
convergence inspection.

Effective sample size (ESS) is estimated from the ratio of the i.i.d. variance
of the mean to the batch-means variance of the mean, capped at `valid_count`.
A run is marked `converged=True` when the mean CI half-width is at most
`convergence_tolerance` (default `0.10`) times the node standard deviation (or
`|mean|` when the standard deviation is zero). Under-sampled runs receive a
diagnostic warning suggesting a larger `nsim` or looser tolerance.

### Deterministic bootstrap

`method="bootstrap"` performs non-parametric resampling with a seed derived
from `seed` and the node name, producing percentile confidence intervals for
means and quantiles. Batch means are still computed for convergence and ESS
diagnostics; repeated summaries with the same `seed` are identical.

### Assumptions and limitations

Batch means and bootstrap intervals treat simulated observations as
exchangeable (i.i.d. or weakly dependent). Row-wise/correlated models and
path-dependent outputs may violate independence; treat intervals as approximate
Monte Carlo diagnostics and use larger `nsim` for stable tail quantiles.
