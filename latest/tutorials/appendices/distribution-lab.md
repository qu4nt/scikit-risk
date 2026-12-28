# Appendix A: Distribution zoo lab

## What you will build

In this lab you will exercise every built-in distribution in the scikit-risk registry. You will inspect its parameters and analytic moments, draw deterministic samples, apply truncation where supported, verify serialization round trips and render a headless plot for each family. By the end you will be able to choose a defensible distribution for a modeling problem, explain its parameters and units, and verify that the model uses it correctly.

The companion checkpoint is [`lab-01-distribution-zoo.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py>).

## Learning goals

By the end of this lab you will be able to:

- list all 17 registered distributions and their parameter names, required fields and truncation support;
- state the domain, mean, variance and typical use case for each family;
- construct distributions through classes, registry names and serialized mappings;
- apply finite truncation to continuous distributions and explain why discrete, categorical, empirical and histogram distributions reject numeric truncation;
- draw reproducible samples and plot a distribution with explicit output paths; and
- verify the lab's checkpoint assertions and adapt them to your own data.

## Theory in context

A **probability distribution** maps each possible value of a random variable to a probability (discrete or categorical) or probability density (continuous). For a random variable \\(X\\), the expected value and variance summarize its location and spread:

\\\[\\mathbb{E}\[X\] = \\mu, \\qquad \\operatorname{Var}(X) = \\mathbb{E}\[(X-\\mu)^2\] = \\sigma^2.\\\]

The implementation and moment conventions are shared across all distribution classes: `mean()` returns \\(\\mu\\), `variance()` returns \\(\\sigma^2\\) and `std()` returns \\(\\sigma\\). For continuous distributions, `pdf(x)` is the probability density, `cdf(x)` is \\(F(x)=P(X\\le x)\\) and `ppf(q)` is the quantile function \\(F^{-1}(q)\\). For discrete distributions `pdf` is the probability mass function (also exposed as `pmf`). Categorical distributions use ordered labels for `cdf` and `ppf`; their moments require numeric labels. These conventions are implemented in [`skrisk.distributions`](<https://qu4nt.github.io/scikit-risk/dev/api.html>) and described in the [Monte Carlo theory page](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>).

### Truncation

Truncating a continuous distribution to bounds \\(\[a,b\]\\) conditions it on \\(a \\le X \\le b\\). Its density becomes

\\\[f\_{\[a,b\]}(x) = \\frac{f(x)}{F(b)-F(a)}, \\qquad a \\le x \\le b,\\\]

and its moments are conditional moments on that interval. scikit-risk stores truncation bounds directly on the immutable distribution specification (`lower`, `upper`) or returns a new specification with `truncated(lower=..., upper=...)`. Sampling uses inverse-CDF sampling when available and falls back to rejection sampling for custom distributions that set `inverse_cdf_sampling = False`; impossible or zero-mass intervals raise `InvalidParameterError`.

### Deterministic sampling

A distribution does not own a random stream. `sample(rng, size)` receives a `numpy.random.Generator`; model nodes receive deterministic per-node streams derived from the model seed and node name. This keeps the distribution specification independent of simulation orchestration and makes chapters, chunking and parallel execution reproducible. See [deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>) for the stream design.

## Built-in distribution reference

The registry is defined in `skrisk.distributions` and exposed by `available_distributions()`, `get_distribution()`, `distribution_from_dict()` and the CLI `skrisk list-distributions --json` (see the [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>) and [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>)). The following table covers all 17 registered families.

| Registry key | Class | Parameters (defaults) | Moments | Truncation | Typical use case |
| --- | --- | --- | --- | --- | --- |
| `normal` | `Normal` | `mu=0.0`, `sigma=1.0` | \\(\\mu\\), \\(\\sigma^2\\) | Yes | Symmetric continuous demand, measurement error or noise |
| `uniform` | `Uniform` | `low=0.0`, `high=1.0` | \\((a+b)/2\\), \\((b-a)^2/12\\) | Yes | Bounded quantity with minimum information |
| `triangular` | `Triangular` | `left`, `mode`, `right` | \\((a+b+c)/3\\), \\((a^2+b^2+c^2-ab-ac-bc)/18\\) | Yes | Three-point expert estimate with a clear mode |
| `pert` | `PERT` | `minimum`, `mode`, `maximum`, `shape=4.0` | See scaled Beta formula below; PERT mean \\((m\_{\\min}+4m\_{\\text{mode}}+m\_{\\max})/6\\) at `shape=4` | Yes | Smooth project-cost or schedule estimate |
| `lognormal` | `Lognormal` | `mu=0.0`, `sigma=1.0` for \\(\\log X\\) | \\(e^{\\mu+\\sigma^2/2}\\), \\((e^{\\sigma^2}-1)e^{2\\mu+\\sigma^2}\\) | Yes | Positive right-skewed prices, losses or severity |
| `beta` | `Beta` | `alpha`, `beta` | \\(\\alpha/(\\alpha+\\beta)\\), \\(\\alpha\\beta/\[(\\alpha+\\beta)^2(\\alpha+\\beta+1)\]\\) | Yes | Proportion, probability or rate on \\(\[0,1\]\\) |
| `gamma` | `Gamma` | `shape`, `scale=1.0` | \\(k\\theta\\), \\(k\\theta^2\\) | Yes | Positive waiting times or aggregate losses |
| `weibull` | `Weibull` | `shape`, `scale=1.0` | \\(\\lambda\\Gamma(1+1/k)\\), \\(\\lambda^2\[\\Gamma(1+2/k)-\\Gamma(1+1/k)^2\]\\) | Yes | Lifetime and failure-time reliability |
| `exponential` | `Exponential` | `scale=1.0` | \\(\\theta\\), \\(\\theta^2\\) | Yes | Memoryless inter-arrival or decay time |
| `binomial` | `Binomial` | `n`, `p` | \\(np\\), \\(np(1-p)\\) | No | Number of successes in fixed trials |
| `poisson` | `Poisson` | `lam` | \\(\\lambda\\), \\(\\lambda\\) | No | Event or defect count per period |
| `negative_binomial` | `NegativeBinomial` | `n`, `p` | \\(n(1-p)/p\\), \\(n(1-p)/p^2\\) | No | Over-dispersed count data |
| `geometric` | `Geometric` | `p` | \\(1/p\\), \\((1-p)/p^2\\) | No | Number of trials until first success (support \\(1,2,\\ldots\\)) |
| `discrete` | `DiscreteValues` | `values`, `probabilities=None`, `normalize=False` | \\(\\sum\_i p\_i x\_i\\), \\(\\sum\_i p\_i(x\_i-\\mu)^2\\) | No | Small explicit numeric scenario table |
| `categorical` | `Categorical` | `labels`, `probabilities=None`, `normalize=False` | Requires numeric labels; otherwise unavailable | No | Named category or mode with arbitrary hashable labels |
| `empirical` | `Empirical` | `samples` | Sample mean and population variance with equal observation weights | No | Historical observations without distribution fitting |
| `histogram` | `Histogram` | `bin_edges`, `probabilities=None`, `normalize=False` | Piecewise-uniform bin means and second moments | No | Binned data approximated as piecewise uniform within each bin |

For `PERT`, the scaled Beta parameters are \\(\\alpha = 1 + \\text{shape}\\cdot(\\text{mode}-\\text{minimum})/(\\text{maximum}-\\text{minimum})\\) and \\(\\beta = 1 + \\text{shape}\\cdot(\\text{maximum}-\\text{mode})/(\\text{maximum}-\\text{minimum})\\), and the general mean is \\((\\text{minimum}+\\text{shape}\\cdot\\text{mode}+\\text{maximum})/(\\text{shape}+2)\\).

> [!NOTE]
>
> **Registry names and legacy string names**
>
> The registry uses canonical parameter names such as `normal`'s `mu` and `sigma`, `pert`'s `minimum`/`mode`/`maximum`, and `beta`'s `alpha`/`beta`. For Python authoring, prefer passing a validated distribution object (for example `Normal(mu=100, sigma=15, lower=50)`) or calling `get_distribution("normal", {"mu": 100.0, "sigma": 15.0})` directly. Portable YAML always uses the registry's canonical parameters, as in the example below. `Model.add_distribution(name, "normal", parameters)` string form is a legacy NumPy-generator path for names shared with `SUPPORTED_DISTRIBUTIONS`, so it accepts generator parameter names such as `loc` and `scale` and normalizes them into registry parameters when serialized. Use distribution objects in Python when you want registry validation, truncation and canonical parameters without that legacy spelling; see the [migration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>).

## Build it in Python

### Inspect the registry and construct distributions

```
from skrisk import (
    available_distributions,
    distribution_from_dict,
    get_distribution,
)
from skrisk.services import distribution_catalog

names = available_distributions()
assert len(names) == 17
catalog = {entry["name"]: entry for entry in distribution_catalog()}
assert catalog["pert"]["parameter_names"] == [
    "minimum",
    "mode",
    "maximum",
    "shape",
]
assert catalog["normal"]["supports_truncation"] is True
assert catalog["poisson"]["supports_truncation"] is False

triangular = get_distribution(
    "triangular",
    {"left": 9_000, "mode": 10_000, "right": 15_000},
)
round_tripped = distribution_from_dict(triangular.to_dict())
assert round_tripped == triangular
```

Every distribution class is an immutable dataclass with `parameters`, `support()`, `is_truncated`, `pdf()`, `pmf()`, `cdf()`, `ppf()`, `mean()`, `variance()`, `std()`, `sample(rng, size)`, `truncated()` and `to_dict()`. `get_distribution(name, parameters, lower=..., upper=...)` validates parameters and constructs the registered class; `distribution_from_dict()` reconstructs from the portable `{"type", "parameters", "truncation"}` form.

### Moments, sampling and truncation

```
import numpy as np
from skrisk import Beta, Normal

normal = Normal(mu=100.0, sigma=15.0)
assert normal.mean() == 100.0
assert normal.variance() == 225.0

bounded = normal.truncated(lower=80.0, upper=120.0)
assert bounded.is_truncated
assert bounded.support() == (80.0, 120.0)
assert bounded.cdf(80.0) == 0.0
assert bounded.cdf(120.0) == 1.0
assert 80.0 <= bounded.mean() <= 120.0  # conditional moments are recomputed
assert bounded.variance() < normal.variance()

samples = bounded.sample(np.random.default_rng(42), 2_000)
assert np.all((samples >= 80.0) & (samples <= 120.0))

beta = Beta(alpha=2.0, beta=5.0, lower=0.1, upper=0.8)
assert abs(beta.mean() - 2.0 / 7.0) < 1e-12
assert abs(beta.variance() - 10.0 / (49.0 * 8.0)) < 1e-12
```

Continuous families support `lower`/`upper` bounds; `DiscreteDistribution` subclasses (`Binomial`, `Poisson`, `NegativeBinomial`, `Geometric`, `DiscreteValues`, `Categorical`, `Empirical`) and `Histogram` raise `InvalidParameterError` when numeric truncation is requested. Bounds must be finite and overlap the distribution support with positive probability; equal bounds or intervals with negligible mass fail validation. For a custom distribution you can set `inverse_cdf_sampling = False` to force rejection sampling when `ppf` is unavailable; see the [extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>).

### Plots with explicit output paths

Use the visualization API, a `SimulationResult` method or the checkpoint's headless helper. Every plot writes only when you pass an explicit `save_path`:

```
import tempfile
from pathlib import Path

import numpy as np
from skrisk import Beta, close_figure, plot_histogram, plot_pie

with tempfile.TemporaryDirectory() as raw:
    output = Path(raw)
    beta_samples = Beta(2.0, 5.0).sample(np.random.default_rng(42), 2_000)
    figure = plot_histogram(
        beta_samples,
        name="beta proportion",
        save_path=output / "beta.png",
    )
    close_figure(figure)
    assert (output / "beta.png").is_file()
```

For categorical labels use `plot_pie()` or `plot_bar()`; for continuous and numeric discrete distributions `plot_histogram()`, `plot_density()`, `plot_cdf()` and `plot_exceedance()` are available. See the [visualization guide](<https://qu4nt.github.io/scikit-risk/dev/guides/visualization.html>) and Chapter 12 of the [flagship tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/12-visualization.html>).

## Build it from YAML and the CLI

Inspect the registry from the terminal and read its JSON form in scripts:

```
uv run skrisk list-distributions
uv run skrisk list-distributions --json
uv run skrisk validate examples/models/riverbend_coffee.yaml
```

A portable distribution entry stores its registry type, parameters and optional truncation:

```
format_version: 1
distributions:
  demand:
    type: normal
    parameters:
      mu: 100.0
      sigma: 15.0
    truncation:
      lower: 50.0
      upper: 140.0
    description: Monthly demand, truncated to plausible range
  channel:
    type: discrete
    parameters:
      values: [0.9, 1.0, 1.1]
      probabilities: [0.2, 0.6, 0.2]
outputs:
  revenue:
    expression: demand * channel
```

`Model.add_distribution(name, distribution_object)` and `Model.add_distribution(name, "registry_name", parameters)` both serialize to this portable form (with the legacy-string nuance noted above for names such as `normal`, `lognormal`, `beta` and `weibull`). `skrisk list-distributions --json` prints `count`, `distributions` and each family's `name`, `kind`, `description`, `parameters` (with `name`, `required`, `default`), `parameter_names` and `supports_truncation`.

## Build it in the Workbench

The Workbench **Distribution picker and live preview** is a direct authoring path for every built-in distribution: select the distribution type, edit its parameters and truncation bounds, inspect the validation errors and preview the PDF/PMF and CDF before saving the node. The [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) documents the controls; the [parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) records that distribution authoring and preview are direct while custom Python distributions are a documented hybrid handoff. The appendix lab itself is a Python checkpoint; load `examples/models/riverbend_coffee.yaml` or the YAML written by your own model in the Workbench to inspect the same distribution parameters.

## Run it and interpret the result

Run the checkpoint from the repository root:

```
uv run python examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py
```

Expected assertions and summary lines:

```
Built-in distributions covered: 17/17
Moment checks passed: 17
Deterministic sampling: True
Sample checks passed: 17
Continuous truncation checks passed: 9
Non-truncatable families rejected: 8
Headless plots written: 17
Categorical string-label support: True
Distribution zoo lab OK
```

The checkpoint verifies that:

- `available_distributions()` and `distribution_catalog()` both contain the exact 17 expected families;
- every class round-trips through `get_distribution()` and `distribution_from_dict()`;
- analytic means, variances and standard deviations match each family's closed-form values;
- repeating `sample()` with the same generator seed returns identical arrays, and sample means are within a generous Monte Carlo tolerance;
- all 9 continuous families accept truncation, produce samples within bounds, normalize CDF values at the bounds and lower their variance, while all 8 remaining families reject numeric truncation;
- all 17 families produce a non-empty headless plot; and
- string categorical labels are preserved in sampling and support while asking for moments raises `InvalidParameterError`.

## Checkpoint

Compare your work with [`lab-01-distribution-zoo.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py>) and run:

```
uv run python examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py
```

The checkpoint rewards coverage of all 17 families, analytic moments, deterministic sampling, truncation checks, plot smoke tests and registry serialization round trips. It leaves no files in the current working directory.

## Common pitfalls

- **Confusing scale and rate.** `Exponential(scale=5)` has mean 5; `Poisson(lam=3)` has mean and variance 3; `Gamma(shape=2, scale=3)` has mean
- Check the parameter table and the distribution's units before typing numbers.
- **Forgetting that `Lognormal` and `PERT` are parameterized on convenient scales.** `Lognormal(mu, sigma)` parameterizes \\(\\log X\\), not \\(X\\); `PERT` takes minimum, mode and maximum, not Beta parameters directly.
- **Mixing string-form generator names with registry parameter names.** In Python, `Model.add_distribution("x", "normal", {"loc": 0, "scale": 1})` uses the legacy NumPy generator signature and serializes as registry parameters, while `Normal(mu=0, sigma=1)` (or YAML `type: normal, parameters: {mu: 0,   sigma: 1}`) uses registry parameters. Choose the object form for continuous families to avoid `unexpected keyword argument 'mu'` errors.
- **Trying to truncate a discrete distribution.** Use parameters or a discrete/categorical table instead; numeric truncation raises `InvalidParameterError`.
- **Expecting `Categorical` moments for labels such as `"low"` or `"high"`.** Sampling, PDF/CDF on labels and plots work, but `mean()` and `variance()` require numeric labels.
- **Confusing `Histogram` with an `Empirical` sample.** `Histogram` is piecewise uniform within each bin and requires strictly increasing `bin_edges`; `Empirical` puts equal mass on each observed sample and keeps duplicate observations.
- **Normalizing probabilities silently.** `normalize=True` emits a warning when probabilities do not sum to 1; prefer supplying normalized probabilities or use the warning deliberately.
- **Ignoring dtype expectations.** Count distributions return integer arrays; categorical and empirical distributions preserve label/sample dtypes.

## Exercises and further reading

1. **Truncate a Normal and verify moments.** Construct `Normal(mu=100, sigma=15, lower=80, upper=120)`, sample 10,000 values and compare `samples.mean()` and `samples.var()` with `bounded.mean()` and `bounded.variance()`. Confirm the truncated variance is smaller than 225.
2. **Compare `Empirical` and `Histogram`.** Use the checkpoint's observed sample or a dataset from Chapter 7, construct both families and compare their CDFs at the 10th, 50th and 90th percentiles. Explain why the histogram is smoother and why it cannot carry numeric truncation.
3. **Build a categorical report node.** Create a model with a `Categorical` channel label, plot it with `plot_pie()`, and write down why `mean()` is unavailable. Then map the labels to numeric multipliers with `DiscreteValues` and compare the resulting revenue moments.
4. **Inspect registry metadata.** Run `skrisk list-distributions --json` and use Python to list every family that requires at least one parameter and every family that does not support truncation.

Further reading:

- [Distributions tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/distributions.html>), [fitting how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>) and [calibration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/calibration.html>)
- [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) and [deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>)
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) (`skrisk.distributions`, `skrisk.visualization`, `skrisk.services`)
- [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>) and [expressions and operations lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/expressions-operations-lab.html>)
- [Extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>) and [capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>)
