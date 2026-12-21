# Correlated inputs

Correlated stochastic nodes can be declared with
`Model.set_correlations(nodes, matrix)`. The matrix describes target
**Spearman rank correlations** between distribution nodes (the same matrix
rows/columns follow the order of `nodes`).

```python
from skrisk import Model

model = Model(seed=42, nsim=5_000)
model.add_distribution("cost", "normal", {"loc": 100.0, "scale": 15.0})
model.add_distribution("duration", "normal", {"loc": 20.0, "scale": 3.0})
model.set_correlations(
    ("cost", "duration"),
    [[1.0, 0.6], [0.6, 1.0]],
)
model.add_output("total", lambda cost, duration: cost + duration, ("cost", "duration"))

result = model.run()
print(result.correlation_diagnostics["groups"][0]["achieved"])
```

## Validation

`Model.validate()` and `Model.run()` reject invalid correlation specifications
before sampling:

- at least two distinct distribution nodes and a square numeric matrix of the
  matching size;
- finite entries between `-1` and `1`, symmetric, with a unit diagonal;
- positive semidefinite (singular matrices such as perfect `±1` correlations
  are valid);
- each node may participate in at most one correlation group (multiple
  disjoint groups are supported).

## Sampling methods

- **Continuous distributions** use a Gaussian copula. Correlated latent normal
  scores are transformed with the normal CDF and each node's marginal inverse
  CDF (quantile function), preserving the marginal distribution while
  reproducing the target rank dependence.
- **Discrete and general distributions** use an Iman-Conover-style rank
  adjustment: independent marginal samples are reordered according to the
  ranks of the correlated latent normal scores. This preserves the sampled
  marginal values exactly, including integer/boolean/categorical dtypes.

The relation `spearman = (6 / pi) * arcsin(latent / 2)` is inverted so the
target matrix refers to Spearman rank correlations rather than latent Pearson
correlations.

## Determinism and chunking

Each correlation group has a dedicated joint RNG stream derived from the model
seed and the ordered group node names (`skrisk.rng.correlation_rng`). Sampling
uses fixed 1024-observation blocks, so results are:

- reproducible for a fixed seed;
- identical across `chunk_size` values and prefix-stable as `nsim` grows;
- independent of unrelated nodes and other correlation groups.

## Assumptions, limitations and diagnostics

- **Spearman vs Pearson:** the matrix targets Spearman rank correlations.
  Pearson correlations of non-normal or discrete marginals generally differ
  from the target matrix even when rank correlations match.
- **Discrete ties:** tied marginal values limit achievable rank correlation and
  can attenuate the achieved Spearman correlation relative to the target,
  especially for binary/low-cardinality variables. Marginals remain exact.
- **Finite samples:** achieved correlations fluctuate around the targets with
  Monte Carlo error; for continuous distributions a sample of a few thousand
  observations typically lands within a few hundredths of the target.
- **No overlapping groups / partial correlations:** each node belongs to one
  group at most; unconditional correlation matrices are supported.

`SimulationResult.correlation_diagnostics` records, for each group, the nodes,
sampling `method` (`gaussian_copula`, `iman_conover` or a mixed label), `target`,
`achieved` Spearman matrices and `max_abs_error`. The same information is stored
in `result.run_config["correlation_diagnostics"]`, and
`skrisk.spearman_correlation_matrix(...)` can compute rank-correlation matrices
from arbitrary sample arrays.
