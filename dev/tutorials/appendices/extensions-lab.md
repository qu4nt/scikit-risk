# Appendix C: Extensions lab

## What you will build

This lab extends scikit-risk with your own Python code: a custom probability distribution registered with `register_distribution`, two vectorized custom operations registered with `@operation` and `register_operation` (backed by `OperationSpec` metadata), and a row-wise operation that draws a ragged array per observation using a deterministic injected `rng`. You will serialize the extended model to portable YAML, prove that loading it requires the same registrations in the current process, and see the exact failure produced when a fresh process has not registered them. The companion checkpoint is [`lab-03-extensions.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-03-extensions.py>).

## Learning goals

By the end of this lab you will be able to:

- implement and register a validated `Distribution` subclass, including parameters, support, truncation and serialization;
- register operations with `@operation` or `register_operation`, inspect their `OperationSpec` metadata, and use custom operations in models and expressions;
- write a row-wise operation that receives a deterministic per-observation `rng` and explain the `observation_rng` stream contract;
- serialize and reload a model that references custom names in Python; and
- explain exactly what YAML does and does not carry, why a fresh CLI/UI process must register custom code first, and what is intentionally deferred to the pre-1.0 plugin ecosystem.

## Theory in context

### Distribution plugins

A built-in or custom distribution is an immutable specification. For a continuous distribution, implement a frozen dataclass subclass of `Distribution` with a unique `kind` string, parameter fields plus optional `lower`/`upper` fields, and three methods:

| Method | Responsibility |
| --- | --- |
| `_validate_parameters()` | Check types, finiteness, domains and cross-field constraints; raise `InvalidParameterError` with a clear message. |
| `_make_scipy_dist()` | Return a frozen SciPy distribution or `None` for custom sampling logic. |
| `_base_support()` | Return the untruncated support `(lower, upper)`. |

Inherited `Distribution` behavior then provides `support()`, truncation validation, conditional `pdf`/`cdf`/`ppf`, truncated or untruncated moments, deterministic `sample(rng, size)` and `to_dict()`/`distribution_from_dict()` serialization. `Distribution` subclasses inherit inverse-CDF sampling for truncated distributions by default. If a custom distribution has no usable quantile function, set `inverse_cdf_sampling = False` on the class to fall back to rejection sampling; both paths must respect the stored truncation bounds. `DiscreteDistribution` subclasses should validate discrete parameters and declare an appropriate `_sample_dtype()`; their base class rejects numeric truncation with `InvalidParameterError`. `Histogram` is a separate continuous piecewise-uniform distribution that also rejects numeric truncation.

`register_distribution(name, cls=None, *, replace=False)` supports both a decorator (`@register_distribution("my_name")`) and a direct call (`register_distribution("my_name", MyDistribution)`). Registration is process-global: duplicate names raise `InvalidParameterError` unless `replace=True`, and the class must be a `Distribution` subclass. The registry key is the portable `type` name stored in YAML; the class's `kind` is used by `to_dict()`.

> [!WARNING]
>
> **Pre-1.0 plugin limits**
>
> Automatic plugin discovery via Python entry points is planned for the v1.0 ecosystem milestone; it is **not** implemented in this release. There is no packaging metadata hook that auto-imports a third-party distribution or operation module. Import your module (or run its registration decorators) before calling `load_model`, `validate_model_file`, `skrisk validate/run`, or launching the Workbench. This is a deliberate pre-1.0 limitation, not a hidden environment setting.

### Operation plugins and `OperationSpec`

Operations are callables registered under a stable string name. Use either the `@operation` decorator in one of its forms, or the direct `register_operation(name, function, *, replace=False, description=None, parameters=None)` call. Both accept optional explicit `parameters` and `description` metadata. If `parameters` is omitted, names are inferred from the callable's signature; explicit metadata controls documentation, mapping hints and expression/UI catalogs.

Every registry entry is an `OperationSpec` with:

- `name` — stable registry name used in serialized models and expressions;
- `function` — the underlying Python callable (also exposed as `__wrapped__`);
- `parameters` — tuple of parameter names for mapping/documentation metadata;
- `description` — human-readable summary;
- `to_dict()`/`to_reference()`/`from_dict()` and the module helpers `operation_to_dict()`/`operation_from_dict()`;
- callable behavior (`spec(*args, **kwargs)` delegates to `function`).

`get_operation(name)` resolves a spec, `operation_name(value)` finds the registered name for a callable/spec/string, and `available_operations()` lists all names. Duplicate names are rejected unless `replace=True`. Registered operations are callable by name from model formulas and expressions (for example `add(2, 3)`), not only through `Model.add_operation()`. Keep custom operation functions at module level and deterministic; lambdas and local closures cannot be serialized by name and are unsuitable for spawn-based worker processes.

### Deterministic `rng` in row-wise callables

Set `rowwise=True` when a custom operation is invoked once per observation. If its signature declares a keyword-capable parameter named `rng` that is not already supplied by the input mapping, the engine constructs a fresh `numpy.random.Generator` for each observation using `observation_rng(model_seed, node_name, absolute_observation_index)`. This means:

- repeated runs with the same seed are identical;
- results are invariant to chunk size and unrelated model nodes;
- increasing `nsim` keeps earlier observations unchanged;
- renaming the node creates a new stream; and
- never call NumPy's global random functions or create an unseeded generator inside the callable.

For a callable named `draw_claim_amounts` used at model node `claims` with model seed `42`, observation 0 must equal `observation_rng(42, "claims", 0).gamma(...)`. The [row-wise operations guide](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>) explains ragged arrays, return value shape rules and performance implications; see also [deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>).

### Serialization and loading caveats

scikit-risk model YAML is **data, not executable Python**. For a custom distribution or operation, the portable document records only stable names and JSON-safe parameters:

```
distributions:
  demand:
    type: gumbel_max
    parameters: {location: 80.0, scale: 12.0}
    truncation: {lower: 40.0, upper: 140.0}
operations:
  claims:
    operation: draw_claim_amounts
    inputs: {count: claim_count, severity_scale: severity_scale}
    rowwise: true
```

The loader validates the document with the JSON Schema (custom `type` and `operation` strings are allowed by the schema) and then resolves each name through the live process registries. Consequently:

| Situation | Result |
| --- | --- |
| Custom distribution/operation registered in this process | `dumps_model` writes names; `loads_model`/`load_model` reconstructs the model and preserves its model hash. |
| Loading/validating that YAML in a fresh process without imports/registrations | Fails with `ModelSchemaError`/validation report issues `unknown_distribution` and `unknown_operation` (CLI exit code `1`). |
| Serializing a model that uses an unregistered Python callable | `dumps_model`/`model_to_dict` raises `SerializationError` telling you to register it with `@operation` so it can be referenced by name in YAML. |
| Registering before loading in the same process | Works even for distribution objects because loading calls `get_distribution()`, which resolves the registered class. |
| Duplicate registration | Raises `InvalidParameterError`; pass `replace=True` only intentionally (it affects the whole process). |
| Launching the Workbench or CLI process | Import/register the extension module before `skrisk run/validate/ui`; the browser cannot edit Python source. |

The model hash is portable because it hashes the canonical model data (names/parameters/expressions), not Python object identities. The **behavior** of custom code is reproducible only when the same registered implementation is present. Package your extension module alongside the model and register it in your entry script or application startup; see [portable model files guide](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>) and [public API and versioning](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>).

## Build it in Python

### 1\. Register a custom distribution

```
import math
from dataclasses import dataclass
from typing import ClassVar

from scipy import stats

from skrisk import Distribution, InvalidParameterError, register_distribution


@register_distribution("gumbel_max")
@dataclass(frozen=True)
class GumbelMax(Distribution):
    """Gumbel maximum distribution with location and scale."""

    kind: ClassVar[str] = "gumbel_max"
    location: float = 0.0
    scale: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        if not math.isfinite(float(self.location)):
            raise InvalidParameterError("gumbel_max: location must be finite.")
        if not math.isfinite(float(self.scale)) or float(self.scale) <= 0.0:
            raise InvalidParameterError("gumbel_max: scale must be > 0.")

    def _make_scipy_dist(self):
        return stats.gumbel_r(loc=float(self.location), scale=float(self.scale))

    def _base_support(self) -> tuple[float, float]:
        return (-math.inf, math.inf)
```

`GumbelMax(10.0, 2.0)` now works through `get_distribution("gumbel_max", {"location": 10.0, "scale": 2.0})`, supports truncation such as `lower=8, upper=15`, round-trips through `to_dict()`/`distribution_from_dict()` and supports moments (`mean()`, `variance()`), PDF/CDF/PPF and deterministic sampling. Re-registering the same name raises `InvalidParameterError`; use `replace=True` explicitly when overriding.

For a custom distribution without a SciPy distribution, implement `sample()` or make `_make_scipy_dist()` return `None`; set `inverse_cdf_sampling = False` if `ppf` is unavailable so truncated sampling uses rejection sampling.

### 2\. Register custom operations and inspect `OperationSpec`

```
import numpy as np

from skrisk import (
    OperationSpec,
    evaluate_expression,
    get_operation,
    operation,
    operation_from_dict,
    operation_name,
    operation_to_dict,
    register_operation,
)


@operation(
    "margin_ratio",
    parameters=("margin", "revenue"),
    description="Vectorized margin divided by revenue with zero-revenue guard.",
)
def margin_ratio(margin, revenue):
    margin_array = np.asarray(margin, dtype=float)
    revenue_array = np.asarray(revenue, dtype=float)
    safe = np.where(revenue_array == 0.0, 1.0, revenue_array)
    result = np.where(revenue_array == 0.0, np.nan, margin_array / safe)
    return float(result) if result.ndim == 0 else result


def weighted_average(values, weights):
    return np.average(values, weights=weights, axis=-1)


register_operation(
    "weighted_average",
    weighted_average,
    parameters=("values", "weights"),
    description="Weighted average along the final axis.",
)

spec = get_operation("margin_ratio")
assert isinstance(spec, OperationSpec)
assert spec.parameters == ("margin", "revenue")
assert spec(25.0, 100.0) == 0.25
assert operation_name(margin_ratio) == "margin_ratio"
assert operation_to_dict(spec) == {"name": "margin_ratio"}
assert operation_from_dict({"name": "margin_ratio"}) is spec
assert operation_from_dict("margin_ratio") is spec
assert (
    evaluate_expression(
        "weighted_average(values, weights)",
        {"values": [10.0, 20.0], "weights": [1.0, 3.0]},
    )
    == 17.5
)
```

### 3\. Add a row-wise callable with deterministic `rng`

```
from skrisk import Model, Poisson, observation_rng


@operation(
    "draw_claim_amounts",
    parameters=("count", "severity_scale"),
    description="Draw one ragged claim array per observation with injected rng.",
)
def draw_claim_amounts(count, severity_scale, rng=None):
    if rng is None:
        raise InvalidParameterError(
            "draw_claim_amounts requires a deterministic rng; use rowwise=True."
        )
    size = int(count)
    if size <= 0:
        return np.array([], dtype=float)
    return rng.gamma(shape=2.0, scale=float(severity_scale), size=size)


@operation("claim_total", parameters=("claims",))
def claim_total(claims):
    values = np.asarray(claims, dtype=float)
    return float(values.sum()) if values.size else 0.0


model = Model(seed=42, nsim=120, metadata={"title": "Extension lab"})
model.add_input("unit_cost", 70.0)
model.add_input("price", 120.0)
model.add_input("severity_scale", 50.0)
model.add_distribution(
    "demand",
    GumbelMax(location=80.0, scale=12.0, lower=40.0, upper=140.0),
)
model.add_distribution("claim_count", Poisson(lam=2.0))
model.add_formula("revenue", "price * demand")
model.add_formula("margin", "revenue - unit_cost * demand")
model.add_operation(
    "margin_ratio",
    "margin_ratio",
    {"margin": "margin", "revenue": "revenue"},
)
model.add_operation(
    "claims",
    "draw_claim_amounts",
    {"count": "claim_count", "severity_scale": "severity_scale"},
    rowwise=True,
)
model.add_operation(
    "total_claims",
    "claim_total",
    {"claims": "claims"},
    rowwise=True,
)
model.add_output_formula("net_profit", "margin - total_claims")
result = model.run(chunk_size=17)
assert result["claims"].dtype == object
assert np.array_equal(
    np.array([len(item) for item in result["claims"]]),
    result["claim_count"],
)
np.testing.assert_allclose(
    result["claims"][0],
    observation_rng(42, "claims", 0).gamma(
        shape=2.0,
        scale=50.0,
        size=int(result["claim_count"][0]),
    ),
)
```

The operation is supplied to the model by its registered name so the same model can be dumped to YAML. `margin_ratio` is vectorized; `draw_claim_amounts` and `claim_total` are row-wise and consume/produce ragged arrays.

### 4\. Test serialization and loading caveats

```
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from skrisk import SerializationError, dumps_model, loads_model

yaml_text = dumps_model(model)
assert "type: gumbel_max" in yaml_text
assert "operation: draw_claim_amounts" in yaml_text
assert "def draw_claim_amounts" not in yaml_text

# Same process: registrations are present, so reload and result are deterministic.
reloaded = loads_model(yaml_text)
assert reloaded.model_hash == model.model_hash
np.testing.assert_array_equal(
    reloaded.run(chunk_size=11)["net_profit"],
    result["net_profit"],
)

# Fresh process: validation reports unknown custom names (exit code 1).
with tempfile.TemporaryDirectory() as raw:
    path = Path(raw) / "custom-model.yaml"
    path.write_text(yaml_text, encoding="utf-8")
    completed = subprocess.run(
        [sys.executable, "-m", "skrisk", "validate", str(path), "--json"],
        cwd=raw,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert {"unknown_distribution", "unknown_operation"} <= {
        issue["code"] for issue in payload["errors"]
    }


# Unregistered callables cannot be serialized at all.
def unregistered_bonus(value):
    return value + 5.0


bad_model = Model(seed=1, nsim=10)
bad_model.add_input("x", 1.0)
bad_model.add_output("bonus", unregistered_bonus, ("x",))
try:
    dumps_model(bad_model)
except SerializationError as exc:
    assert "unregistered Python callable" in str(exc)
    assert "@operation" in str(exc)
```

To make the YAML work in a new process, import the module that defines `GumbelMax` and the operation decorators before validation/loading:

```
# my_extensions.py defines and registers GumbelMax, margin_ratio,
# weighted_average, draw_claim_amounts and claim_total.
import my_extensions  # noqa: F401 - import triggers registration
from skrisk import load_model

model = load_model("custom-model.yaml")
result = model.run()
```

## Build it from YAML and the CLI

The portable YAML fragment above is valid schema-wise without the Python module, but validation/loading resolves custom names from the current process:

```
# Fails until the extension module has been imported/registered:
uv run skrisk validate custom-model.yaml --json

# Run through a wrapper script that imports your extensions first:
uv run python run_extended_model.py
```

A typical wrapper creates/loads the model, calls `dump_model`, then runs `skrisk` programmatically or launches the Workbench with your workspace. For CLI/UI workflows, keep the registration module importable and perform the import before calling the CLI command in the same Python process (for example via a small CLI entry script), or register the extension inside a project startup module. Custom Python code is never embedded in YAML; see [portable model files](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>) and the [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>).

## Build it in the Workbench

The Workbench **Model structure editor** can select any operation that is already registered in the Workbench process from the operation catalog, edit its input mapping and row-wise toggle, and display distribution/operation metadata. It **cannot** define a new Python distribution class or operation function in the browser, and it cannot write Python source into YAML.

This is a deliberate hybrid handoff recorded as `G5` in the [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>): register custom code in Python, save the model YAML and verify its hash, then launch the Workbench after importing the extension module (or open the model in a Python process that registers it before `ApplicationService.open_model_file`). The Workbench can then inspect, validate, preview and run the model while the custom Python remains the source of truth. The [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) documents the launch and reload workflow.

> [!CAUTION]
>
> **Portable model safety**
>
> YAML loading never imports or executes Python named in a file. That is why a fresh process rejects `gumbel_max` and `draw_claim_amounts` with `unknown_distribution`/`unknown_operation` instead of running arbitrary code. Never work around this by loading untrusted YAML after importing unrelated code that registers side effects; review extension modules like any other application dependency.

## Run it and interpret the result

```
uv run python examples/tutorials/appendices/checkpoints/lab-03-extensions.py
```

Expected tokens:

```
Custom distribution registered: gumbel_max
Custom operations registered: margin_ratio, weighted_average
Custom row-wise rng operation: draw_claim_amounts
Rowwise rng matches observation_rng: True
Repeated and chunked runs identical: True
YAML round-trip with registrations: True
Fresh-process YAML validation failed as documented: True
Unregistered callable serialization rejected: True
Plugin discovery: manual in-process registration only (pre-1.0)
Extensions lab OK
```

The checkpoint asserts the distribution parameter/moment/truncation/sample contract, registry duplicate/replace behavior, `OperationSpec` metadata and serialization, expression calls to custom operations, deterministic ragged sampling against `observation_rng`, chunk invariance, same-process YAML reload with identical model hash and results, fresh-process CLI validation failure with the expected issue codes, and rejection of unregistered callable serialization. It writes only inside a temporary directory.

## Checkpoint

Compare your work with [`lab-03-extensions.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-03-extensions.py>) and run:

```
uv run python examples/tutorials/appendices/checkpoints/lab-03-extensions.py
```

The checkpoint verifies custom distribution and operation registration, `OperationSpec` serialization, deterministic row-wise `rng` against `observation_rng`, chunk invariance, same-process YAML round trips, fresh process validation failure (`unknown_distribution`/`unknown_operation`) and `SerializationError` for unregistered callables. All temporary artifacts are removed and the current working directory stays empty.

## Common pitfalls

- **Registering after loading.** `load_model` resolves distribution and operation names immediately; register/import first, then load.
- **Using a local function or lambda in YAML.** Only registered names are serialized; decorate module-level functions with `@operation` and use their name in `Model.add_operation`/`add_output`.
- **Reusing a name accidentally.** Registration is global to the process; duplicate names raise unless `replace=True`, which affects every model in that process.
- **Using global NumPy randomness in a row-wise callable.** Always use the injected `rng` parameter; otherwise repeated runs and chunk sizes diverge.
- **Forgetting `rowwise=True`.** The engine only injects `rng` for row-wise nodes and validation reports a signature mismatch otherwise.
- **Assuming YAML contains code.** YAML carries names and JSON-safe values only; distribute/import the extension module separately and document its version alongside the model.
- **Mutating distribution objects.** Distribution specifications are frozen dataclasses; use `truncated()`/`replace()` or construct a new instance rather than mutating fields.
- **Expecting entry-point discovery.** Pre-1.0 scikit-risk has no automatic plugin loader; explicit registration is required.

## Exercises and further reading

1. **Add a discrete custom distribution.** Implement a frozen `DiscreteDistribution` subclass for a `Bernoulli(p)` (or `PoissonZero`) with `_sample_dtype()` returning `np.int64`, validate `0 <= p <= 1`, and confirm numeric truncation is rejected. Serialize a model using it and register it in a fresh process before loading.
2. **Force rejection sampling.** Subclass your continuous distribution with `inverse_cdf_sampling = False`, truncate it to a narrow interval, sample 1,000 values and confirm bounds and determinism. Compare the runtime and acceptance behavior with the inverse-CDF default.
3. **Override an operation safely.** Register a temporary operation, verify a duplicate registration raises `InvalidParameterError`, then register a new implementation with `replace=True` and update the version metadata in your project notes.
4. **Make a non-serializable callable serializable.** Take a local lambda output from your own model, move it to a module-level function, register it with `@operation`, and confirm `dumps_model` succeeds and a fresh process reports `unknown_operation` until the module is imported.
5. **Test deterministic chunking.** Run the extension checkpoint model with `chunk_size=1`, `7` and `nsim`, and confirm `claims`, `total_claims` and `net_profit` match element by element.

Further reading:

- [Portable model files and JSON Schema](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>) and [row-wise operations](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>)
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) (`skrisk.distributions`, `skrisk.operations`, `skrisk.expressions`, `skrisk.model`)
- [Deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>) and [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>)
- [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>), [distribution zoo](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/distribution-lab.html>) and [expressions and operations lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/expressions-operations-lab.html>)
- [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) and [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>)
- [Public API and versioning](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>)
