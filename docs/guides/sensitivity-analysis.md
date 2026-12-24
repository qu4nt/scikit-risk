# Local sensitivity analysis and tornado data

`SimulationResult` provides deterministic local sensitivity metrics and
tornado-chart-ready data for any numeric output node:

```python
from skrisk import Model

model = Model(seed=42, nsim=5_000)
model.add_distribution("price", "normal", {"loc": 100.0, "scale": 10.0})
model.add_distribution("demand", "normal", {"loc": 500.0, "scale": 80.0})
model.add_output_formula("revenue", "price * demand")

result = model.run()
sensitivity = result.sensitivity("revenue")
print(sensitivity.to_dataframe())
print(sensitivity.ranking("abs_spearman"))

tornado = result.tornado_data("revenue", quantiles=(0.10, 0.90))
print(tornado.to_dataframe())
```

## Factor selection and node roles

By default, candidate factors are the numeric ancestors of the output node
classified from model node metadata:

- `input`: deterministic input node (scalar constants have no variation and are
  skipped with a warning);
- `random`: distribution node;
- `intermediate`: operation/formula node (excluded from default factor analysis
  and listed in `result.intermediate_nodes`).

Pass `include_intermediate=True` or an explicit `factors=[...]` list to analyze
intermediate nodes. `SensitivityResult` and `TornadoResult` expose
`.input_nodes`, `.random_nodes`, `.intermediate_nodes`, `.inputs`,
`.intermediate_rows` and per-row `node_type`, `role` and `is_intermediate`
fields so tables and plotting layers can separate categories.

## Metrics

- **Spearman rank correlation:** rank association using average ranks for ties.
- **Pearson correlation:** linear association.
- **Standardized regression coefficient (SRC):** coefficient `beta_j` from
  ordinary least squares on standardized output and factor samples (listwise
  complete observations):
  `Z_Y = sum_j beta_j Z_Xj + error`.
  Collinear/rank-deficient designs produce a warning.
- **Contribution to variance:** covariance decomposition
  `C_j = SRC_j * corr(X_j, Y)`, which sums to the regression R² when factors
  are independent or registered in the model. `normalized_contribution` divides
  by R² when available. The output-level regression fit is `r_squared`.
- **Conditional expectation measures:** low/high tail conditional mean outputs
  (`E[Y | X <= Q_low]`, `E[Y | X >= Q_high]`) and their signed swing. Quantiles
  default to 10th/90th percentiles and are configurable via `low_quantile` /
  `high_quantile`.
- **Conditional variance contribution / correlation ratio:** empirical
  `eta² = Var(E[Y | bin(X)]) / Var(Y)` using quantile bins (default 5) or
  unique categories for low-cardinality discrete/boolean factors. This captures
  non-monotonic effects that rank/linear measures miss.
- `SensitivityResult.ranking(metric)` sorts factors by any supported metric
  (`abs_spearman`, `spearman`, `src`, `contribution_to_variance`,
  `conditional_variance_contribution`, etc.).

## Tornado data

`result.tornado_data(output, factors=None, quantiles=(0.10, 0.90))` returns
`TornadoResult` rows sorted by absolute swing descending (factor name breaks
ties). Each `TornadoRow` contains:

- `factor`, `output`, `label`, `unit`, `description`, `node_type`, `role`,
  `is_intermediate`, `kind`;
- `low_quantile`, `high_quantile`, `factor_low`, `factor_high` (empirical
  factor quantiles; aliases `low_factor_value` / `high_factor_value`);
- `output_low`, `output_high` (conditional mean output in low/high groups);
- `swing = output_high - output_low`, `absolute_swing`, `baseline` output mean,
  `low_count`, `high_count`, `rank` and `warnings`.

Low/high groups use inclusive thresholds `X <= Q_low` and `X >= Q_high`; if
quantiles coincide for discrete/boolean data the minimum/maximum observed
values are used with a warning. If a factor is constant or has fewer than two
paired observations its swing is `None` and a warning is recorded.

Both results support `.to_dataframe()` (DataFrame proxy attributes such as
explicit `.loc`/`.iloc` and DataFrame accessors included), `.to_dict()`,
`.to_json()`, `.to_records()` and label/unit
metadata resolution (explicit mappings or model metadata `units`/node unit).
Plotting is deliberately outside this API; P2-05 can consume the tabular
fields directly.

## Warnings and degenerate cases

- Boolean and discrete factors emit warnings that rank/linear measures may be
  attenuated by ties or non-monotonic categories.
- Factors with near-zero rank correlation but substantial conditional variance
  contribution emit a non-monotonic/nonlinear warning.
- Constant factors, constant outputs, non-numeric factors, missing/non-finite
  values, insufficient paired observations, scalar inputs and collinear factor
  designs produce explicit `warnings` and `None` metrics instead of silent NaN
  or misleading values.
- Pairwise statistics use valid finite pairs; SRC/regression variance
  contributions use listwise complete observations across numeric factors.

## Assumptions and limitations

These are **local, sample-based** sensitivity measures computed from one fixed
simulation result; they are deterministic for that result and do not require
re-running the model. Correlations describe association, not necessarily
causation; SRCs assume approximately linear relationships and become unstable
under strong collinearity. The conditional variance contribution captures
non-monotonic effects but depends on binning and finite-sample noise. For
correlated inputs, interpret contributions jointly and complement them with
global variance-based methods (Sobol indices) where needed.

## References

- Saltelli, A., Ratto, M., Andres, T., Campolongo, F., Cariboni, J., Gatelli,
  D., Saisana, M., & Tarantola, S. (2008). *Global Sensitivity Analysis: The
  Primer*. Wiley.
- Borgonovo, E., & Plischke, E. (2016). Sensitivity analysis: A review of recent
  advances. *European Journal of Operational Research*, 248(3), 869–887.
- Hamby, D. M. (1994). A review of techniques for parameter sensitivity analysis
  of environmental models. *Environmental Monitoring and Assessment*, 32,
  135–154.
- Helton, J. C., Johnson, J. D., Sallaberry, C. J., & Storlie, C. B. (2006).
  Survey of sampling-based methods for uncertainty and sensitivity analysis.
  *Reliability Engineering & System Safety*, 91(10–11), 1175–1209.
- Spearman, C. (1904). The proof and measurement of association between two
  things. *American Journal of Psychology*, 15(1), 72–101.
- Pearson, K. (1895). Notes on regression and inheritance in the case of two
  parents. *Proceedings of the Royal Society of London*, 58, 240–242.
