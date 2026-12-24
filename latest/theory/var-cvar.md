# VaR and CVaR

Value at Risk (VaR) and Conditional Value at Risk (CVaR, also called expected shortfall) summarize the tail of a simulated loss or profit distribution. scikit-risk reports empirical, sample-based versions of both measures and never sign-flips values; the direction is selected with `tail`.

## Definitions

Let \\(X\\) have distribution function \\(F\\). For confidence level \\(c \\in (0,1)\\):

**Upper tail** (`tail="upper"`): large values are adverse (costs, losses). At confidence \\(c\\) the empirical VaR is the \\(c\\) quantile and CVaR is the average of the upper \\(1-c\\) tail:

\\\[ \\operatorname{VaR}^{\\mathrm{up}}\_c(X) = F^{-1}(c), \\qquad \\operatorname{CVaR}^{\\mathrm{up}}\_c(X) = \\frac{1}{1-c}\\int\_c^1 \\operatorname{VaR}^{\\mathrm{up}}\_u(X)\\,du. \\\]

**Lower tail** (`tail="lower"`): small values are adverse (profits, revenues). The \\(\\mathrm{VaR}\\) is the \\(1-c\\) quantile and CVaR averages the lower \\(1-c\\) tail:

\\\[ \\operatorname{VaR}^{\\mathrm{low}}\_c(X) = F^{-1}(1-c), \\qquad \\operatorname{CVaR}^{\\mathrm{low}}\_c(X) = \\frac{1}{1-c}\\int\_0^{1-c} F^{-1}(u)\\,du. \\\]

Equivalently, for the lower tail with a loss variable \\(L=-X\\), \\(\\operatorname{CVaR}^{\\mathrm{low}}\_c(X) = -\\operatorname{CVaR}^{\\mathrm{up}}\_c(L)\\).

## Empirical implementation

For a finite sample sorted as \\(X\_{(1)} \\le \\cdots \\le X\_{(N)}\\):

- **VaR** uses linear empirical quantiles (`numpy.quantile(..., method="linear")`) at \\(q=c\\) (upper) or \\(q=1-c\\) (lower). Confidence levels may be fractions in \\((0,1)\\) or percentages in \\((0,100)\\).
- **CVaR / expected shortfall** integrates the empirical tail exactly, including a fractional mass of the boundary observation. This handles discrete ties and non-integer tail counts deterministically rather than rounding the number of tail observations.
- **Exceedance** is \\(P(X\>t)\\) by default (`inclusive=True` gives \\(P(X\\ge t)\\)); **target probability** defaults to \\(P(X\\ge t)\\).
- **Stoplight tables** use thresholds \\(t\_1 \< \\cdots \< t\_n\\) and define bands \\(X \\le t\_1\\), \\(t\_1 \< X \\le t\_2\\), …, \\(X \> t\_n\\); boundary values fall into the lower band. Default labels are `Green`, `Yellow`, `Red` for upper tails and `Red`, `Yellow`, `Green` for lower tails.

The same definitions are used by `value_at_risk`, `conditional_value_at_risk`, `expected_shortfall`, `SimulationResult.var/cvar`, `risk_metrics` and `stoplight`.

## Coherence and interpretation

Expected shortfall is coherent (monotone, translation-invariant, positively homogeneous and subadditive) under standard conditions, whereas VaR is not subadditive in general. Both are *distributional* measures: they summarize the simulated output distribution but do not say what caused the tail or how diversification across separate projects behaves unless the joint model is explicitly simulated.

## Limitations

- Empirical tail metrics are deterministic for fixed samples but have high sampling variability in the extreme tail; high confidence levels (for example 99% or 99.9%) require substantially larger `nsim`.
- Empirical CVaR does not extrapolate beyond observed support; it is not a fitted parametric tail model.
- Correlated and path-dependent models require simulating the joint/path outcome directly; risk metrics do not adjust analytically for dependence.
- For profits, lower-tail VaR/CVaR values are often negative. Report them with that sign or analyze a transformed loss variable if positive loss magnitudes are required.

## References

- Jorion, P. (2007). *Value at Risk: The New Benchmark for Managing Financial Risk* (3rd ed.). McGraw-Hill.
- McNeil, A. J., Frey, R., & Embrechts, P. (2015). *Quantitative Risk Management: Concepts, Techniques and Tools* (revised ed.). Princeton University Press.
- Acerbi, C., & Tasche, D. (2002). On the coherence of expected shortfall. *Journal of Banking & Finance*, 26(7), 1487–1503.
- Artzner, P., Delbaen, F., Eber, J.-M., & Heath, D. (1999). Coherent measures of risk. *Mathematical Finance*, 9(3), 203–228.
- Rockafellar, R. T., & Uryasev, S. (2000). Optimization of conditional value-at-risk. *Journal of Risk*, 2(3), 21–42.
- Hyndman, R. J., & Fan, Y. (1996). Sample quantiles in statistical packages. *The American Statistician*, 50(4), 361–365.
