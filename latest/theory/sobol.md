# Global Sobol sensitivity

Sobol indices decompose the variance of a scalar output into contributions from individual uncertain inputs and their interactions. scikit-risk estimates first-order (\\(S\_i\\)) and total-effect (\\(S\_{T,i}\\)) indices using the Saltelli matrix design with the Saltelli and Jansen estimators.

## Variance decomposition

For independent inputs \\(X\_1,\\ldots,X\_d\\) and a square-integrable output \\(Y=f(X\_1,\\ldots,X\_d)\\), the Hoeffding–Sobol decomposition writes

\\\[ Y = f\_0 + \\sum\_i f\_i(X\_i) + \\sum\_{i\<j} f\_{ij}(X\_i,X\_j) + \\cdots + f\_{12\\ldots d}(X\_1,\\ldots,X\_d), \\\]

with each term having zero conditional mean. Taking variances gives

\\\[ \\operatorname{Var}(Y) = \\sum\_i V\_i + \\sum\_{i\<j} V\_{ij} + \\cdots + V\_{12\\ldots d}, \\quad V\_i = \\operatorname{Var}(\\mathbb{E}\[Y\\mid X\_i\]). \\\]

The first-order and total-effect indices are

\\\[ S\_i = \\frac{V\_i}{\\operatorname{Var}(Y)}, \\qquad S\_{T,i} = 1 - \\frac{\\operatorname{Var}(\\mathbb{E}\[Y\\mid X\_{\\sim i}\])}{\\operatorname{Var}(Y)}. \\\]

\\(S\_i\\) is the fraction of output variance explained by factor \\(i\\) alone, while \\(S\_{T,i}\\) includes all interactions involving factor \\(i\\). The difference \\(S\_{T,i}-S\_i\\) measures interaction share; \\(S\_{T,i} \\ge S\_i\\) and \\(\\sum\_i S\_i \\le 1 \\le \\sum\_i S\_{T,i}\\) for additive/mixed models.

## Saltelli design and estimators

The implementation generates two independent base matrices \\(A\\) and \\(B\\) of size \\(N \\times d\\), plus \\(d\\) mixed matrices \\(A\_B^{(i)}\\) equal to \\(A\\) with column \\(i\\) replaced by column \\(i\\) of \\(B\\). Evaluating the model gives \\(f\_A\\), \\(f\_B\\) and \\(f\_{A\_B^{(i)}}\\); the output variance is estimated as the population variance of the concatenated evaluations:

\\\[ V = \\operatorname{Var}\\big(\\operatorname{concat}(f\_A, f\_B)\\big). \\\]

The implemented estimators are:

\\\[ S\_i = \\frac{1}{N V}\\sum\_{j=1}^{N} f\_{B,j}\\left(f\_{A\_B^{(i)},j} - f\_{A,j}\\right) \\\]

(Saltelli first-order estimator), and

\\\[ S\_{T,i} = \\frac{1}{2 N V}\\sum\_{j=1}^{N} \\left(f\_{A,j} - f\_{A\_B^{(i)},j}\\right)^2 \\\]

(Jansen total-effect estimator). The total model evaluation budget is \\(N(d+2)\\) for \\(N\\) base rows and \\(d\\) factors.

## Design, uncertainty and convergence

- By default the base design uses a scrambled Sobol sequence in \\(2d\\) dimensions (via `scipy.stats.qmc`), seeded through a dedicated deterministic sampling stream. Halton, LHS or Monte Carlo designs can be selected with `sampling=...`.
- Monte Carlo bootstrap resampling of the \\(N\\) rows yields deterministic standard errors and percentile confidence intervals for both indices (`n_bootstrap=200` by default). Set `n_bootstrap=0` to skip uncertainty.
- Convergence is reported at increasing prefixes of the base sample (default 25%, 50%, 75% and 100% of `nsim`), recording variance, indices and maximum absolute change from the previous checkpoint.
- `Model.sobol_indices` / `skrisk.sobol_indices` return `SobolResult` with tabular/JSON views, rankings and manifest serialization.

## Assumptions and diagnostics

- Indices decompose variance for **independent** uncertain inputs. Correlated inputs violate the variance decomposition; the result records an explicit warning.
- The output must be scalar/finite per simulation and have positive variance; constant outputs raise `InvalidParameterError`.
- By default all distribution ancestors of the selected output are varied. An explicit `factors=[...]` subset holds other distribution ancestors at their median and records a warning; selecting non-ancestors should produce zero effect and is flagged.
- Row-wise nodes with injected stochastic `rng` streams record a warning because their noise is not controlled by the Sobol input design.
- QMC Sobol designs are generated at the next power-of-two length and sliced when \\(N\\) is not a power of two; prefer power-of-two `nsim`.
- Cost is linear in \\(N\\) and \\(d\\): large models need a deliberate balance between numeric precision and evaluation budget.

## References

- Sobol, I. M. (1993). Sensitivity estimates for nonlinear mathematical models. *Mathematical Modelling and Computational Experiments*, 1(4), 407–414.
- Jansen, M. J. W. (1999). Analysis of variance designs for model output. *Computer Physics Communications*, 117(1–2), 35–43.
- Saltelli, A., Ratto, M., Andres, T., Campolongo, F., Cariboni, J., Gatelli, D., Saisana, M., & Tarantola, S. (2008). *Global Sensitivity Analysis: The Primer*. Wiley.
- Saltelli, A., Annoni, P., Azzini, I., Campolongo, F., Ratto, M., & Tarantola, S. (2010). Variance based sensitivity analysis of model output: design and estimator for the total sensitivity index. *Computer Physics Communications*, 181(2), 259–270.
- Joe, S., & Kuo, F. Y. (2008). Constructing Sobol sequences with better two-dimensional projections. *SIAM Journal on Scientific Computing*, 30(5), 2635–2654.
