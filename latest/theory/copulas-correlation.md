# Correlations and copulas

scikit-risk interprets a model correlation matrix as a target **Spearman rank correlation** matrix between stochastic nodes. This page explains the implemented Gaussian-copula and Iman-Conover constructions and their limits.

## Target rank correlations

For two random variables \\(X\\) and \\(Y\\), Spearman's rho is the Pearson correlation of their ranks (or probability-integral transforms):

\\\[ \\rho\_S(X,Y) = \\operatorname{Corr}\\big(F\_X(X), F\_Y(Y)\\big). \\\]

All diagonal entries equal 1, the matrix must be symmetric and positive semidefinite, and \\(|r\_{ij}| \\le 1\\). Entries are validated before sampling. `Model.set_correlations(nodes, matrix)` allows each distribution node in at most one group; disjoint groups are sampled independently.

## Gaussian copula for continuous marginals

For continuous marginals \\(F\_j\\), let \\(\\Phi\\) be the standard normal CDF and \\(\\Phi\_d(\\cdot; R)\\) the \\(d\\)-dimensional normal CDF with correlation matrix \\(R\\). The Gaussian copula is

\\\[ C\_R(u\_1,\\ldots,u\_d) = \\Phi\_d\\big(\\Phi^{-1}(u\_1),\\ldots,\\Phi^{-1}(u\_d); R\\big). \\\]

Given a latent normal vector \\(Z \\sim \\mathcal{N}(0,R)\\) (obtained by factoring \\(R = LL^\\top\\) and multiplying independent standard normals), the correlated marginals are

\\\[ X\_j = F\_j^{-1}\\big(\\Phi(Z\_j)\\big), \\\]

the probability-integral-transform construction. Each marginal remains exactly the declared distribution while the latent dependence induces rank dependence.

## Spearman-to-latent conversion

For bivariate normal latent scores with Pearson correlation \\(\\rho\\), Spearman's rho is

\\\[ \\rho\_S = \\frac{6}{\\pi}\\arcsin\\!\\left(\\frac{\\rho}{2}\\right). \\\]

scikit-risk inverts this elementwise:

\\\[ \\rho\_{ij} = 2\\sin\\!\\left(\\frac{\\pi\\,r\_{ij}}{6}\\right), \\\]

sets the diagonal to 1 and projects to the nearest correlation matrix if the transform produces a negative eigenvalue due to finite precision or an unusual positive-semidefinite target. This transform is implemented in `latent_correlation_from_spearman`.

## Iman-Conover rank adjustment for discrete/general marginals

When a marginal has no continuous inverse CDF (discrete counts, categorical labels, ragged values), the Gaussian-copula inverse transform cannot preserve the sampled dtype/marginal exactly. scikit-risk instead:

1. draws independent marginal samples \\(X\_j\\) using the selected sampler;
2. draws correlated latent normal scores \\(Z\\) with correlation \\(R\\);
3. reorders each \\(X\_j\\) sample so its ranks match the ranks of \\(Z\_j\\).

This Iman-Conover-style procedure preserves the **exact sampled marginal values** (and integer/boolean/categorical dtypes) while targeting the requested rank dependence. The diagnostics label mixed continuous/discrete groups as `gaussian_copula`, `iman_conover` or `gaussian_copula+iman_conover`.

## Diagnostics and caveats

`SimulationResult.correlation_diagnostics` records, per group:

- `nodes`, `method`, `target` and achieved Spearman `achieved` matrices;
- `max_abs_error` and per-group metadata.

Finite samples fluctuate around the target. Discrete ties attenuate achievable rank correlation, and strong non-normal marginals make achieved Pearson correlations differ from Spearman targets even when rank dependence matches. Correlations are unconditional: partial correlations and overlapping groups are not supported. For standard Sobol analysis, declared correlations violate the independent-factor assumption and produce an explicit warning.

## References

- Nelsen, R. B. (2006). *An Introduction to Copulas* (2nd ed.). Springer.
- Joe, H. (2014). *Dependence Modeling with Copulas*. CRC Press.
- Iman, R. L., & Conover, W. J. (1982). A distribution-free approach to inducing rank correlation among input variables. *Communications in Statistics – Simulation and Computation*, 11(3), 311–334.
- Embrechts, P., Lindskog, F., & McNeil, A. (2003). Modelling dependence with copulas and applications to risk management. In *Handbook of Heavy Tailed Distributions in Finance* (pp. 329–384). Elsevier.
- Spearman, C. (1904). The proof and measurement of association between two things. *American Journal of Psychology*, 15(1), 72–101.
