# Sensitivity analysis

Sensitivity analysis tells you which uncertain inputs drive an output. In this tutorial you will compute local association measures and tornado swings from a precomputed result, then run global variance-based Sobol analysis.

## Build and run the model

```
from skrisk import Model, Normal

model = Model(seed=42, nsim=5_000)
model.add_distribution("price", Normal(mu=100.0, sigma=10.0))
model.add_distribution("demand", Normal(mu=500.0, sigma=80.0))
model.add_distribution("cost", Normal(mu=40_000.0, sigma=5_000.0))
model.add_output_formula("revenue", "price * demand - cost")
result = model.run()
```

## Local sensitivity and tornado data

Local sensitivity uses only the already stored samples; it does **not** re-run the simulation:

```
local = result.sensitivity("revenue")
print(local.to_dataframe())
print(local.ranking("abs_spearman"))

tornado = result.tornado_data("revenue", quantiles=(0.10, 0.90))
print(tornado.to_dataframe())
```

The local table includes Spearman and Pearson correlations, standardized regression coefficients (SRC), contribution to variance, conditional expectation swings and conditional variance contributions. Tornado rows contain low/high quantile output means and their signed swing, sorted by absolute swing.

Use these measures together:

- **Spearman** captures monotone but nonlinear association.
- **SRC / variance contribution** assumes an approximately linear regression relationship and can be unstable under collinearity.
- **Conditional variance contribution** captures non-monotonic effects but depends on binning and finite-sample noise.
- Factor tables include `input`, `random` and `intermediate` roles; formula intermediates are excluded unless you request `include_intermediate=True`.

## Global variance-based sensitivity (Sobol)

Sobol indices decompose output variance for independent uncertain factors. Use `Model.sobol_indices` for first-order (`S1`) and total-effect (`ST`) indices:

```
sobol = model.sobol_indices("revenue", nsim=1_024, seed=42)
print(sobol.to_dataframe())
print(sobol.ranking("total_effect"))
for factor, index in sobol.items():
    print(
        factor,
        "S1 =",
        index.first_order,
        "ST =",
        index.total_effect,
        "interaction =",
        index.total_effect - index.first_order,
    )
```

`ST - S1` measures variance shared with other factors (interactions). The total output evaluation budget is `nsim * (d + 2)` for `d` factors, so Sobol analysis is more expensive than a single simulation. `SobolResult` includes bootstrap uncertainty and convergence checkpoints. See [Theory: Sobol sensitivity](<https://qu4nt.github.io/scikit-risk/dev/theory/sobol.html>) for the estimators and [Sampling and Sobol guide](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>) for design details, warnings and benchmarks.

> [!NOTE]
>
> **Correlated inputs**
>
> Sobol's variance decomposition assumes independent factors. If the model declares correlations, the result records a warning; interpret indices as conditional on ignoring those correlations and complement them with the joint model analysis.

## Next steps

- [Scenarios and sweeps](<https://qu4nt.github.io/scikit-risk/dev/tutorials/scenarios.html>): compare named alternatives.
- [Local sensitivity guide](<https://qu4nt.github.io/scikit-risk/dev/guides/sensitivity-analysis.html>): full metric definitions and warnings.
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>): `skrisk.sensitivity`, `skrisk.sobol`, `SensitivityResult`/`SobolResult`.
