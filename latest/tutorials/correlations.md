# Correlated inputs

Real uncertain inputs rarely move independently. In this tutorial you will declare a target **Spearman rank correlation** matrix between distribution nodes and inspect how closely the simulation achieved it.

## Build a correlated model

```
from skrisk import Model, Normal

model = Model(seed=42, nsim=5_000)

model.add_distribution(
    "demand",
    Normal(mu=100.0, sigma=10.0),
    description="Units demanded",
)
model.add_distribution(
    "cost",
    Normal(mu=20.0, sigma=5.0),
    description="Unit cost",
)
model.add_input("price", 10.0)

model.set_correlations(
    ["demand", "cost"],
    [[1.0, -0.35], [-0.35, 1.0]],
)

model.add_output_formula("profit", "price * demand - cost")
result = model.run()
```

The matrix is interpreted as target **Spearman rank correlations**. For continuous marginals, scikit-risk samples correlated latent normal scores with a Gaussian copula and transforms them through each marginal inverse CDF. For discrete or non-invertible marginals it uses an Iman-Conover-style rank adjustment that preserves the sampled marginal values.

## Inspect achieved correlations

```
diagnostics = result.correlation_diagnostics
group = diagnostics["groups"][0]
print(group["nodes"])
print("sampler:", group["method"])
print("target:", group["target"])
print("achieved:", group["achieved"])
print("max absolute error:", group["max_abs_error"])
```

Finite samples fluctuate around the target; discrete ties and very skewed marginals can attenuate achieved rank correlations even when the joint construction is correct. Marginals remain exact.

You can also inspect any array pair with the public helper:

```
from skrisk import spearman_correlation_matrix

matrix = spearman_correlation_matrix(
    {"demand": result["demand"], "cost": result["cost"]}
)
print(matrix)
```

## Rules and practical advice

- Each node may participate in at most one correlation group; multiple disjoint groups are supported.
- Matrices must be square, finite, symmetric, unit-diagonal and positive semidefinite. `Model.validate()` rejects invalid matrices before sampling.
- Correlations are unconditional: partial correlations and overlapping groups are not supported.
- Correlated groups use dedicated deterministic RNG streams, so results are reproducible and invariant to `chunk_size` and unrelated node ordering.
- Standard Sobol variance decomposition assumes independent factors; the Sobol API records a warning when correlations are declared. Complement global sensitivity with the joint model interpretation.

See [Correlated inputs guide](<https://qu4nt.github.io/scikit-risk/dev/guides/correlated-inputs.html>) and [Theory: correlations and copulas](<https://qu4nt.github.io/scikit-risk/dev/theory/copulas-correlation.html>) for the formulas and validation details.

## Next steps

- [Sensitivity analysis](<https://qu4nt.github.io/scikit-risk/dev/tutorials/sensitivity.html>): explore local and global drivers.
- [Scenarios and sweeps](<https://qu4nt.github.io/scikit-risk/dev/tutorials/scenarios.html>): compare alternative assumptions.
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>): `Model.set_correlations`, `skrisk.correlations`, `CorrelationGroupSampler`.
