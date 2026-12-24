# Risk metrics: VaR, CVaR, exceedance and stoplights

`SimulationResult` exposes tail-risk and threshold probability queries as
first-class analytics methods, plus tabular `RiskMetricsResult` and
`StoplightResult` objects for CLI, reports and UI consumers.

```python
from skrisk import Model

model = Model(seed=42, nsim=20_000)
model.add_distribution("cost", "normal", {"loc": 100.0, "scale": 10.0})
model.add_output_formula("profit", "120.0 - cost")
result = model.run()

# Upper/lower-tail metrics (values are not sign-flipped):
var_95_upper = result.var("profit", confidence_level=0.95, tail="upper")
cvar_95_upper = result.cvar("profit", confidence_level=0.95, tail="upper")
var_95_lower = result.var("profit", confidence_level=0.95, tail="lower")
cvar_95_lower = result.expected_shortfall("profit", 0.95, tail="lower")

# Threshold, CDF and target queries:
p_loss = result.exceedance_probability("profit", threshold=0.0)  # P(X > 0)
p_target = result.probability_of_target("profit", target=20.0)  # P(X >= 20)
p_profit = result.probability_of_profit("profit")  # P(X > 0)
cdf_zero = result.cdf("profit", 0.0)  # P(X <= 0)
p95 = result.percentile("profit", 0.95)  # 95th quantile

# Multi-node, multi-confidence table:
metrics = result.risk_metrics(
    nodes=["profit"],
    confidence_levels=(0.95, 0.99),
    tail="lower",
    labels={"profit": "Net profit"},
    units={"profit": "USD"},
)
print(metrics.to_dataframe())
print(metrics.to_json())

# Stoplight probability bands using ascending cut points (0, 20):
stoplight = result.stoplight("profit", (0.0, 20.0), tail="lower")
print(stoplight.to_dataframe())
```

## Sign and direction conventions

Values are **never sign-flipped**. Choose `tail` explicitly:

- **`tail="upper"` (default):** bad outcomes are large values, as for a loss or
  cost distribution. At confidence level `c`, VaR is the empirical `c` quantile
  and CVaR is the average of the upper `1 - c` tail. Exceedance is `P(X > t)`.
- **`tail="lower"`:** bad outcomes are small values, as for a profit
  distribution. At confidence level `c`, VaR is the empirical `1 - c` quantile
  and CVaR is the average of the lower `1 - c` tail. For a profit node these
  values are often negative; to report positive loss magnitudes, analyze the
  negated loss/profit node or transform the output accordingly.
- Tail aliases `right`/`high` map to `upper` and `left`/`low` map to `lower`.

## Definitions

- **Empirical VaR:** `Q(q)` with linear interpolation (`numpy.quantile`) where
  `q = c` for the upper tail and `q = 1 - c` for the lower tail. Confidence
  levels are accepted as fractions in `(0, 1)` or percentages in `(0, 100)`.
- **Empirical CVaR / expected shortfall:** integrated tail quantile
  `ES_c = (1 / (1 - c)) * ∫_c^1 VaR_u du` (upper tail), with the symmetric
  lower-tail integral. For ordered samples, this includes full tail
  observations plus a fractional mass of the boundary observation so discrete
  ties and exact tail probabilities are treated deterministically.
- **Exceedance probability:** `P(X > t)` by default, strictly greater.
  `inclusive=True` gives `P(X >= t)`.
- **Target probability:** `probability_of_target(node, target)` defaults to
  `P(X >= target)` (meeting the target includes equality); pass
  `inclusive=False` for strict `>`.
- **Probability of profit:** `probability_of_profit(node, threshold=0.0)`
  defaults to `P(X > 0)` (strictly positive profit); pass `inclusive=True` for
  `P(X >= threshold)`.
- **CDF/percentile queries:** `result.cdf(node, x)` returns empirical
  `P(X <= x)`; `result.percentile(node, q)` (aliases `quantile`/`ppf`) returns
  linear empirical quantiles and accepts fractions or percentages.
- Query arguments can be scalars or one-dimensional sequences (returning numpy
  arrays). NaN/infinite node observations are excluded from the valid sample;
  the denominator of all probabilities is the valid count.

## Stoplight threshold tables

`result.stoplight(nodes, thresholds, tail="upper", labels=None, units=None)`
takes strictly increasing numeric cut points `t1 < ... < tn` and builds bands:

- `X <= t1`
- `t1 < X <= t2`
- ...
- `X > tn`

Equality falls into the lower band (the right edge of each finite interval is
inclusive). For two thresholds, default band labels are `Green`, `Yellow`,
`Red` for `tail="upper"`, and reversed `Red`, `Yellow`, `Green` for
`tail="lower"`. Pass a label sequence matching the band count to customize
bands, or a mapping to customize node display labels. Each band row contains
`node`, `label`, `unit`, `description`, `lower`/`upper` thresholds,
`probability`, `percentage`, `count` and `valid_count`; probabilities sum to
one over valid observations.

## Structured results and metadata

`RiskMetricsResult` (`result.risk_metrics(...)`) exposes per-node
`NodeRiskMetrics` with `label`, `unit`, `description`, `node_type`, `kind`,
`tail`, `confidence_levels`, `mean`, `std`, `var`, `cvar` and `warnings`.
Labels and units can be supplied via mappings or fall back to model metadata
(`metadata["units"]`, node metadata `unit`/`units`). Both `RiskMetricsResult`
and `StoplightResult` provide `.to_dataframe()`, `.to_dict()`,
`.to_json()`, `.to_records()` and explicit DataFrame accessors (`.loc`,
`.iloc`, `.columns`, `.index`, `.shape`, `.dtypes`, `.head()`, `.tail()`);
all payloads are JSON-serializable and deterministic for fixed simulation
results.

## Miller bidding example

The `examples/miller_rowwise.py` example prints lower-tail risk metrics for
Miller's profit distribution; the same workflow is exercised in
`tests/integration/test_examples.py`. For a profit node, using
`tail="lower"` at 95% gives the 5th percentile of profit as VaR and the mean
of the worst 5% as expected shortfall.

## Assumptions and limitations

- Empirical tail estimates are deterministic for fixed simulated samples, but
  their statistical precision depends on `nsim`; tail quantiles near 99% need
  substantially larger samples.
- CVaR and stoplight probabilities are descriptive of the simulated sample;
  they do not extrapolate beyond observed support and are not parametric fits.
- Discrete ties are handled deterministically by the fractional boundary
  definition above; stoplight boundary values go into the lower band.
- For correlated or path-dependent models, risk metrics describe the joint
  simulated output; they do not adjust for dependence analytically.

## References

- Jorion, P. (2007). *Value at Risk: The New Benchmark for Managing Financial
  Risk* (3rd ed.). McGraw-Hill.
- McNeil, A. J., Frey, R., & Embrechts, P. (2015). *Quantitative Risk
  Management: Concepts, Techniques and Tools* (revised ed.). Princeton
  University Press.
- Acerbi, C., & Tasche, D. (2002). On the coherence of expected shortfall.
  *Journal of Banking & Finance*, 26(7), 1487–1503.
- Artzner, P., Delbaen, F., Eber, J.-M., & Heath, D. (1999). Coherent measures
  of risk. *Mathematical Finance*, 9(3), 203–228.
- Hyndman, R. J., & Fan, Y. (1996). Sample quantiles in statistical packages.
  *The American Statistician*, 50(4), 361–365.
