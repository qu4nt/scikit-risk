# Sampling strategies and global Sobol sensitivity

This guide covers variance-reduction sampling for `Model` simulations and
variance-based global sensitivity analysis using first-order and total-effect
Sobol indices.

## Choosing a sampling strategy

The default remains plain Monte Carlo (`"monte_carlo"` / `"mc"`). LHS and
randomized quasi-Monte Carlo are opt-in per model or per run:

```python
from skrisk import Model, Normal, Sampler, Uniform

model = Model(seed=42, nsim=4_096, sampling="latin_hypercube")
model.add_distribution("price", Normal(mu=100.0, sigma=10.0))
model.add_distribution("demand", Uniform(low=200.0, high=800.0))
model.add_output_formula("revenue", "price * demand")

result = model.run()  # uses the model default (LHS)
sobol_result = model.run(sampling="sobol")  # scrambled Sobol QMC
halton_result = model.run(sampling=Sampler("halton", scramble=True))

print(result.run_config["sampling_method"])  # "latin_hypercube"
print(result.run_manifest()["sampling_method"])
```

Canonical method names and common aliases:

| Canonical name | Aliases | Description |
| --- | --- | --- |
| `monte_carlo` | `mc`, `iid`, `random` | Existing per-node deterministic pseudo-random streams (default, unchanged results). |
| `latin_hypercube` | `lhs` | Latin Hypercube Sampling: one jittered draw in each marginal stratum per node, with random stratum permutations. |
| `sobol` | `qmc`, `rqmc`, `scrambled_sobol`, `randomized_sobol` | Scrambled Sobol sequence in the joint stochastic dimension, generated with `scipy.stats.qmc.Sobol`. |
| `halton` | `scrambled_halton`, `randomized_halton` | Scrambled Halton sequence, generated with `scipy.stats.qmc.Halton`. |

`Sampler(method, scramble=True)` is the sampler configuration object.
`get_sampler(...)`, `normalize_sampler(...)`, `normalize_sampling_method(...)`
and `list_sampling_methods()` are available for programmatic configuration.
QMC sampling methods accept `scramble=False` for deterministic unscrambled
sequences; randomization is enabled by default so estimates remain unbiased
across seeds.

### Marginals, dtypes and determinism

LHS and QMC generate uniform draws and transform each margin through its
inverse CDF. All `skrisk.distributions.Distribution` objects (including
truncated, discrete, categorical, empirical and histogram distributions) and
legacy NumPy distribution names used by `Model.add_distribution` are
supported. Discrete/boolean dtypes are preserved.

- Runs are reproducible for a fixed model, seed, method and `nsim`.
- Uniform matrices are generated once for the requested sample and sliced by
  the simulation engine, so results are identical for every `chunk_size`.
- LHS streams are derived independently per stochastic node from the seed,
  method and node name; declaration order and unrelated nodes do not change an
  existing node's draws.
- Scrambled Sobol/Halton coordinates are assigned in lexicographic node-name
  order for declaration-order invariance. Adding or removing stochastic nodes
  changes the joint QMC design (and therefore existing QMC samples), which is
  expected for a joint low-discrepancy sequence.
- Plain Monte Carlo remains prefix-stable (increasing `nsim` preserves earlier
  observations). LHS stratification and QMC sequences depend on the requested
  `nsim`; use a fixed `nsim` for exact reproducibility. Powers of two are
  recommended for Sobol QMC; non-power-of-two requests are generated at the
  next power of two and sliced without emitting SciPy balance warnings.
- Per-observation row-wise `rng` streams are unchanged and remain deterministic
  under every sampling method.

### Correlated inputs

When `Model.set_correlations(...)` is used, correlated groups keep their joint
Gaussian-copula / Iman-Conover construction while using the selected LHS/QMC
method for the underlying uniform and marginal draws. Achieved rank
correlations are still reported in `result.correlation_diagnostics`, and
`run_config["correlation_sampling_method"]` records the strategy. For global
Sobol analysis, declared correlations produce a warning because standard Sobol
variance decomposition assumes independent factors.

### Metadata, manifests and replay

Every result records the canonical strategy in:

- `result.sampling_method` and `result.sampling_config`;
- `result.run_config["sampling_method"]` and `result.run_config["sampling"]`;
- `result.run_manifest()` (a JSON-friendly reproducibility manifest);
- `Model.export_rng_info(...)["sampling_method"]` / `["sampling"]`.

`Model.replay(result)` and `Model.replay(exported_info)` preserve the recorded
sampling strategy, including QMC scrambling options. Versioned run manifests
add checksum verification and environment/input provenance:
`result.write_manifest("run.json")`,
`model.replay("run.json", strict_environment=True)` and
`uv run skrisk replay run.json` reproduce the recorded sampling design and
verify deterministic results. Runs evaluated with explicit distribution
samples cannot be replayed through random sampling. See the
[reproducibility guide](reproducibility.md).

### Variance-reduction benchmark

For the smooth additive benchmark

```python
import math
from skrisk import Model, Uniform

model = Model(seed=7, nsim=512)
for name in ("x1", "x2", "x3"):
    model.add_distribution(name, Uniform(low=0.0, high=1.0))
model.add_output_formula("y", "exp(0.5 * (x1 + x2 + x3))")
```

the exact mean is `2.1840591765`. Over seeds `0..7` with `nsim=512`, the mean
absolute error of the estimated output mean was:

| Method | Mean absolute error | Max absolute error |
| --- | ---: | ---: |
| `monte_carlo` | 0.024343 | 0.056689 |
| `latin_hypercube` | 0.002401 | 0.005824 |
| `sobol` | 0.000047 | 0.000112 |
| `halton` | 0.001229 | 0.002361 |

LHS and QMC therefore deliver an order-of-magnitude or larger accuracy gain on
this smooth integrand at the same sample budget. The test suite includes this
benchmark as a deterministic accuracy-improvement regression test. QMC
advantages are strongest for smooth low-effective-dimension integrands; highly
discontinuous or very high-dimensional outputs may benefit less.

## Global Sobol sensitivity analysis

`Model.sobol_indices(...)` (aliases `sobol`, `global_sensitivity`,
`sobol_sensitivity`) and the module-level `skrisk.sobol_indices(model, ...)`
estimate first-order (`S1`) and total-effect (`ST`) Sobol indices:

```python
result = model.sobol_indices("revenue", nsim=2_048, seed=42)

print(result.to_dataframe())
print(result.ranking("total_effect"))
for factor, row in result.items():
    print(factor, row.first_order, row.total_effect, row.first_order_std_error)
```

### Estimators and sample budget

For a scalar output `Y = f(X_1, ..., X_d)`, the Saltelli design generates two
independent base matrices `A` and `B` of size `N × d` and `d` mixed matrices
`A_B^(i)` equal to `A` with column `i` taken from `B`. With `f_A`, `f_B` and
`f_AB_i` denoting the corresponding model outputs:

- **First-order index (Saltelli):**
  `S_i = (1 / (N V)) * sum_j f_B,j * (f_AB_i,j - f_A,j)`.
- **Total-effect index (Jansen):**
  `S_T,i = (1 / (2 N V)) * sum_j (f_A,j - f_AB_i,j)^2`.
- **Output variance estimate:** `V = Var(concat(f_A, f_B))` (population
  variance), with the output mean estimated from the same two matrices.
- **Interaction share:** `S_T,i - S_i` measures variance involving factor `i`
  and other factors.

The total model evaluation budget is **`N * (d + 2)`**, where `N = nsim` and
`d` is the number of analyzed factors. For example, Ishigami with 3 factors and
`nsim=2048` uses `2048 * 5 = 10240` model evaluations.

By default the base design is a `2d`-dimensional scrambled Sobol sequence from
`scipy.stats.qmc`, seeded from the model seed (or an explicit `seed`) through a
domain-separated sampling stream. Halton, LHS or Monte Carlo designs can be
selected with `sampling=...`. Scrambling is reproducible for a fixed seed and
the selected sampler is recorded in `result.sampling_method`,
`result.sampling_config` and `result.to_manifest()["sampling_method"]`.

### Uncertainty and convergence diagnostics

Monte Carlo bootstrap resampling of the `N` base rows gives deterministic
standard errors and percentile confidence intervals for every `S1` and `ST`
(`n_bootstrap=200` by default, `confidence_level=0.95`). Set `n_bootstrap=0`
to skip uncertainty intervals. The result fields include
`first_order_std_error`, `total_effect_std_error`, `first_order_ci_low/high`
and `total_effect_ci_low/high`.

Convergence is reported at increasing prefixes of the base sample (by default
25%, 50%, 75% and 100% of `nsim`, or at explicit `convergence_points`). Each
`SobolConvergence` record contains the base budget, total evaluations,
variance, indices at that budget and the maximum absolute change from the
previous checkpoint. `result.convergence_dataframe()` returns the checkpoints
in long table form; `result.to_manifest()` includes them as JSON-friendly data.

### Ishigami benchmark

For `f(x) = sin(x1) + 7 sin²(x2) + 0.1 x3⁴ sin(x1)` with independent
`x1, x2, x3 ~ Uniform(-π, π)` and `nsim=2048`, `seed=42`:

| Factor | Estimate `S1` (95% CI) | Reference `S1` | Estimate `ST` (95% CI) | Reference `ST` |
| --- | --- | ---: | --- | ---: |
| `x1` | 0.324 (0.259, 0.381) | 0.314 | 0.560 (0.499, 0.614) | 0.558 |
| `x2` | 0.442 (0.389, 0.503) | 0.442 | 0.442 (0.410, 0.467) | 0.442 |
| `x3` | 0.001 (-0.053, 0.049) | 0.000 | 0.244 (0.226, 0.261) | 0.244 |

The test suite checks these rankings and reference values within documented
tolerances, plus an additive linear benchmark whose indices equal normalized
weighted variance contributions.

### Assumptions, cost and diagnostics

- Sobol indices decompose output variance for **independent** uncertain inputs.
  If the model declares correlated inputs, the indices are conditional on
  ignoring that dependence and a warning is recorded in `result.warnings`.
- The selected output must be scalar (or a 1-D array per simulation) and
  finite/numeric. Constant outputs raise `InvalidParameterError` because indices
  are undefined when variance is zero.
- By default, all distribution ancestors of the output are varied. An explicit
  `factors=[...]` subset holds other distribution ancestors at their
  **median** value and records a warning; the result is then a conditional
  Sobol analysis on that subset. Selected factors that are not output ancestors
  are flagged with a warning and should have zero effect.
- Row-wise nodes with injected stochastic `rng` streams emit a warning because
  their random noise is not controlled by the Sobol input design.
- Cost is linear in both `N` and `d` (`N(d + 2)` evaluations), and bootstrap
  diagnostics cost `O(n_bootstrap * N * d)` additional numerical work. QMC
  Sobol designs are generated at the next power-of-two length and sliced when
  `nsim` is not a power of two.

## References

- Sobol, I. M. (1993). Sensitivity estimates for nonlinear mathematical models.
  *Mathematical Modelling and Computational Experiments*, 1(4), 407–414.
- Jansen, M. J. W. (1999). Analysis of variance designs for model output.
  *Computer Physics Communications*, 117(1–2), 35–43.
- Saltelli, A., Ratto, M., Andres, T., Campolongo, F., Cariboni, J., Gatelli,
  D., Saisana, M., & Tarantola, S. (2008). *Global Sensitivity Analysis: The
  Primer*. Wiley.
- Saltelli, A., Annoni, P., Azzini, I., Campolongo, F., Ratto, M., & Tarantola,
  S. (2010). Variance based sensitivity analysis of model output. Design and
  estimator for the total sensitivity index. *Computer Physics Communications*,
  181(2), 259–270.
- McKay, M. D., Beckman, R. J., & Conover, W. J. (1979). A comparison of three
  methods for selecting values of input variables in the analysis of output
  from a computer code. *Technometrics*, 21(2), 239–245.
- Owen, A. B. (1997). Monte Carlo variance of scrambled net quadrature. *SIAM
  Journal on Numerical Analysis*, 34(5), 1884–1910.
- SciPy developers. *scipy.stats.qmc*: quasi-Monte Carlo submodule reference.
