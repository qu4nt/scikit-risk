# Convergence diagnostics

A Monte Carlo estimate has statistical uncertainty. scikit-risk reports uncertainty intervals, effective sample size and convergence flags from the stored result samples; it never guesses from run duration or iteration count.

## Batch means

Split the \\(N\\) valid observations \\(Y\_1,\\ldots,Y\_N\\) into \\(m\\) contiguous batches of approximately equal size (by default \\(m \\approx \\sqrt{N}\\), capped to \\(\[2,50\]\\)). Let \\(\\bar Y\_b\\) be the mean of batch \\(b\\). The batch-means standard error of the overall mean is

\\\[ \\operatorname{SE}\_{\\mathrm{BM}} = \\frac{s\_{\\bar Y\_b}}{\\sqrt{m}}, \\qquad s\_{\\bar Y\_b}^2 = \\frac{1}{m-1}\\sum\_{b=1}^{m}(\\bar Y\_b-\\bar Y)^2. \\\]

A Student-\\(t\\) confidence interval uses \\(m-1\\) degrees of freedom:

\\\[ \\bar Y \\pm t\_{1-\\alpha/2,\\,m-1}\\,\\operatorname{SE}\_{\\mathrm{BM}}. \\\]

Batch means are deterministic for fixed samples (no resampling RNG), simple to compute, and approximately account for serial dependence via between-batch variation. They are the default `method="batch_means"` for `SimulationResult.summary()`.

## Relative half-width and convergence rule

Let \\(h = \\frac{1}{2}(\\text{CI upper}-\\text{CI lower})\\) be the mean CI half-width and define the scale

\\\[ s\_0 = \\begin{cases} \\sigma\_Y & \\sigma\_Y \> 0,\\\\ \\max(|\\bar Y|, 10^{-12}) & \\text{otherwise}. \\end{cases} \\\]

The reported relative half-width is

\\\[ r = \\frac{h}{s\_0}. \\\]

A node is marked `converged=True` when

\\\[ N \\ge 2 \\quad\\text{and}\\quad r \\le \\varepsilon, \\\]

where the default tolerance is \\(\\varepsilon = 0.10\\). If \\(r \> \\varepsilon\\), the summary records a warning suggesting a larger `nsim` or a looser `convergence_tolerance`. Interpret the flag as a practical precision screen, not a formal proof of convergence.

## Effective sample size and diagnostics

The batch-means effective sample size is

\\\[ N\_{\\mathrm{eff}} = \\min\\!\\left(N,\\; \\frac{s\_Y^2}{\\operatorname{SE}\_{\\mathrm{BM}}^2}\\right), \\\]

where \\(s\_Y^2\\) is the sample variance of observations. It approaches \\(N\\) for independent samples and shrinks when between-batch variability inflates the standard error. Summaries also expose:

- `batch_means` and `running_mean` sequences;
- `batch_size`, `n_batches`, `n_valid`, `mean_std_error`, `ci_half_width`;
- `split_half_difference = |mean(first half) - mean(second half)|`;
- per-quantile uncertainty via batch quantiles or bootstrap;
- warnings for small samples, missing values, non-finite observations and categorical/object nodes.

## Bootstrap alternative

With `method="bootstrap"`, `SimulationResult.summary()` performs a non-parametric bootstrap with a deterministic seed derived from the summary seed and node name. Percentile intervals are reported for means and requested quantiles, while batch means still supply convergence and ESS diagnostics. Bootstrap intervals assume approximately exchangeable observations and can be more stable for quantiles than simple batch-quantile intervals.

## Interpretation and limitations

- **Means vs tails:** convergence of the mean does not imply convergence of 95% or 99% quantiles/CVaR; inspect quantile intervals and tail diagnostics separately.
- **Dependence:** batch means capture some serial dependence, but strongly path-dependent or correlated outputs may require larger runs and careful batch sizing. Treat intervals as approximate Monte Carlo diagnostics.
- **Boolean/categorical nodes:** boolean summaries report True proportions and omit skewness/kurtosis; categorical/object nodes report counts/frequencies rather than misleading numeric moments.
- **Multiple outputs:** convergence is evaluated per node; a model is not globally "converged" merely because one output passes.
- **Missing/non-finite values:** exclusions are counted in `missing_count`; small valid counts reduce precision and may disable interval estimates.

## References

- Gelman, A., Carlin, J. B., Stern, H. S., Dunson, D. B., Vehtari, A., & Rubin, D. B. (2013). *Bayesian Data Analysis* (3rd ed.). CRC Press.
- Robert, C. P., & Casella, G. (2004). *Monte Carlo Statistical Methods* (2nd ed.). Springer.
- Flegal, J. M., Haran, M., & Jones, G. L. (2008). Markov chain Monte Carlo: can we trust the third significant figure? *Statistical Science*, 23(2), 250–260.
- Geyer, C. J. (1992). Practical Markov chain Monte Carlo. *Statistical Science*, 7(4), 473–483.
- Efron, B., & Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
