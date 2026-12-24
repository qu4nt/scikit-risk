# Monte Carlo simulation

A scikit-risk model defines a deterministic function

\\\[ Y = f(X\_1, \\ldots, X\_d) \\\]

where the random inputs have declared marginal distributions (and optionally a target correlation structure). The simulation engine evaluates \\(f\\) over \\(N\\) joint observations \\(X^{(i)}\\) and stores the resulting samples \\(Y\_1, \\ldots, Y\_N\\).

## The Monte Carlo estimator

The basic estimator of the mean \\(\\mu = \\mathbb{E}\[Y\]\\) is

\\\[ \\hat{\\mu}\_N = \\frac{1}{N}\\sum\_{i=1}^{N} Y\_i. \\\]

Under independent, identically distributed (or weakly dependent) finite-variance samples, \\(\\mathbb{E}\[\\hat{\\mu}\_N\] = \\mu\\) and

\\\[ \\operatorname{Var}(\\hat{\\mu}\_N) = \\frac{\\sigma^2}{N}, \\qquad \\operatorname{SE}(\\hat{\\mu}\_N) = \\frac{\\sigma}{\\sqrt{N}}, \\\]

so the root-mean-square error decreases as \\(O(N^{-1/2})\\). The sample standard deviation \\(s\\) (with Bessel's correction) estimates \\(\\sigma\\), and an approximate confidence interval is

\\\[ \\hat{\\mu}\_N \\pm t\_{1-\\alpha/2,\\,m-1}\\,\\frac{s}{\\sqrt{N}}, \\\]

or a batch-means interval when serial dependence is a concern (see [Convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>)).

## Probabilities, quantiles and expectations

For a threshold \\(t\\), the exceedance probability estimator is

\\\[ \\hat{P}(Y \> t) = \\frac{1}{N}\\sum\_{i=1}^{N}\\mathbf{1}\\{Y\_i \> t\\}, \\qquad \\operatorname{SE} = \\sqrt{\\frac{\\hat p(1-\\hat p)}{N}}, \\\]

with inclusive/exclusive variants matching the API (`inclusive=True` for \\(\\ge\\)). Empirical quantiles use linear interpolation of the sorted sample. Expectations of nonlinear functions \\(g(Y)\\) are estimated by the sample mean of \\(g(Y\_i)\\).

## Sampling designs

The model's `sampler`/`sampling` setting controls how uniform variates are generated before inverse-CDF transformation to marginal distributions:

| Method | Idea | Main properties |
| --- | --- | --- |
| `monte_carlo` | Independent pseudo-random draws from per-node streams | Unbiased, prefix-stable, simplest variance estimate. |
| `latin_hypercube` | One jittered draw per marginal stratum | Variance reduction for smooth additive effects, deterministic per seed. |
| `sobol` | Scrambled Sobol low-discrepancy sequence | Quasi-Monte Carlo \\(O((\\log N)^d/N)\\)-type convergence for smooth integrands; best at power-of-two \\(N\\). |
| `halton` | Scrambled Halton sequence | Low-discrepancy alternative; also randomized for unbiased seeds. |

Uniform matrices are generated once for the requested \\(N\\) and sliced by the simulation engine, so results are invariant to `chunk_size`. LHS streams are derived independently per node; QMC coordinates are assigned in lexicographic node-name order.

## Common random numbers

When comparing scenarios, shared seeds and deterministic per-node streams give **common random numbers**: unchanged nodes see identical draws across scenarios, reducing the variance of differences between alternatives. This does not make the scenarios independent; it is a deliberate paired-comparison design.

## Variance reduction in practice

For the smooth additive benchmark in [Sampling and global sensitivity](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>), LHS and scrambled Sobol reduce mean absolute error by orders of magnitude at the same sample budget. QMC advantages are strongest for smooth, low-effective- dimension integrands and can be much smaller for discontinuous or high-dimensional outputs.

## Assumptions and limitations

- Input distributions must be correctly specified and must match the decision problem being studied; Monte Carlo cannot repair model misspecification.
- Tail probabilities and high quantiles require substantially larger \\(N\\) than means because the effective number of tail observations is small.
- Correlated inputs preserve marginals and target rank dependence approximately; see [Correlations and copulas](<https://qu4nt.github.io/scikit-risk/dev/theory/copulas-correlation.html>).
- Batch-means intervals assume approximate stationarity/exchangeability; path-dependent or strongly serial outputs need larger runs and careful interpretation.
- Monte Carlo error is statistical, not a bound on model error.

## References

- Metropolis, N., & Ulam, S. (1949). The Monte Carlo method. *Journal of the American Statistical Association*, 44(247), 335–341.
- Hammersley, J. M., & Handscomb, D. C. (1964). *Monte Carlo Methods*. Methuen.
- Rubinstein, R. Y., & Kroese, D. P. (2016). *Simulation and the Monte Carlo Method* (3rd ed.). Wiley.
- Glasserman, P. (2004). *Monte Carlo Methods in Financial Engineering*. Springer.
- Lemieux, C. (2009). *Monte Carlo and Quasi-Monte Carlo Sampling*. Springer.
