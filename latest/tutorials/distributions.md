# Distributions

This tutorial shows how to add continuous, discrete, truncated, empirical and histogram-based uncertain inputs to a `Model`, and how to inspect their parameters and sampled values.

## Supported distributions

The distribution registry is independent of models and can be inspected at runtime:

```
from skrisk import available_distributions, get_distribution

for name in available_distributions():
    print(name)
```

| Family | Classes |
| --- | --- |
| Continuous | `Normal`, `Uniform`, `Triangular`, `PERT`, `Lognormal`, `Beta`, `Gamma`, `Weibull`, `Exponential` |
| Discrete counts/values | `Binomial`, `Poisson`, `NegativeBinomial`, `Geometric`, `DiscreteValues` |
| Categorical/object | `Categorical` |
| Data-driven | `Empirical`, `Histogram` |

To estimate parameters from observed samples, use `fit_distribution` / `fit_distributions` from `skrisk.fit` (or `skrisk fit` on the CLI). See [Fit distributions](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>).

## Add distributions to a model

You can pass a distribution object or a registered distribution name with a parameter mapping:

```
from skrisk import Model, Normal, Triangular, Binomial, DiscreteValues

model = Model(seed=7, nsim=5_000)

# Object form: truncation is part of the distribution definition.
model.add_distribution(
    "demand",
    Normal(mu=100.0, sigma=15.0, lower=0.0),
    description="Weekly demand, truncated at zero",
)

# String form: parameters are passed as a mapping.
model.add_distribution(
    "unit_cost",
    "triangular",
    {"left": 8.0, "mode": 10.0, "right": 13.0},
    description="Unit production cost",
)

model.add_distribution(
    "complaints",
    Binomial(n=12, p=0.08),
    description="Number of complaints per batch",
)

model.add_distribution(
    "channel",
    DiscreteValues(values=[0.95, 1.0, 1.08], probabilities=[0.2, 0.5, 0.3]),
    description="Channel price multiplier",
)

model.add_output_formula("revenue", "demand * unit_cost * channel")
result = model.run()
```

Use `description` and model metadata (`units`, `title`, `assumptions`) so reports and manifests carry human-readable context.

## Truncation

Continuous distributions support finite `lower` and `upper` bounds:

```
from skrisk import Beta, Lognormal, Triangular

bounded_beta = Beta(alpha=2.0, beta=5.0, lower=0.0, upper=1.0)
bounded_lognormal = Lognormal(mu=4.5, sigma=0.4, upper=200.0)
bounded_triangular = Triangular(left=0.0, mode=6.0, right=10.0, lower=1.0)
```

Truncation uses inverse-CDF sampling when available and falls back to rejection sampling when needed. Bounds must be finite and consistent with the distribution support; invalid parameters raise `InvalidParameterError` during validation or at run time.

## Empirical and binned samples

When you have historical observations, use an `Empirical` distribution or a `Histogram` of binned data:

```
import numpy as np
from skrisk import Empirical, Histogram, Model

observed = np.array([12.0, 14.5, 15.0, 16.2, 18.8, 19.1])

model = Model(seed=11, nsim=2_000)
model.add_distribution("claim", Empirical(samples=observed))
model.add_distribution(
    "duration",
    Histogram(bin_edges=[0.0, 2.0, 5.0, 10.0], probabilities=[0.25, 0.5, 0.25]),
)
model.add_output_formula("total", "claim + duration")
print(model.run().summary().to_dataframe())
```

`Empirical` samples uniformly with replacement from the supplied observations and preserves integer/boolean dtypes. `Histogram` is piecewise uniform within each bin and does not support numeric truncation bounds.

## Inspect parameters and samples

```
result = model.run()
print(result["demand"].mean())
print(result.node_metadata["demand"])

# Distribution definitions are serialized in the model YAML:
print(model.to_yaml())
```

The distribution table in a report or `skrisk report` bundle records each node's distribution name, parameters, truncation and description. Missing parameters or invalid values fail validation with the node path and a clear message.

## Next steps

- [Appendix A: Distribution zoo lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/distribution-lab.html>): all 17 built-in distributions with parameters, moments, truncation, plots and use cases.
- [Appendix C: Extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>): register a custom distribution class and inspect YAML registration caveats.
- [Correlated inputs](<https://qu4nt.github.io/scikit-risk/dev/tutorials/correlations.html>): declare a target correlation matrix.
- [Fit distributions](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>): estimate parameters from data.
- [Theory: Monte Carlo](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>): sampling and estimator background.
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>): `skrisk.distributions`, `skrisk.fit`.
