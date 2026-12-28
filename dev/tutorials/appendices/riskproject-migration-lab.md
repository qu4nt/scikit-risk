# Appendix E: RiskProject migration lab

## What you will build

This appendix is a concise, runnable migration lesson for the deprecated legacy `RiskProject` API. You will capture the deprecation warnings emitted by `RiskProject` and its deprecated methods, demonstrate why legacy shared random streams depend on evaluation order, convert a working legacy bidding model with `RiskProject.to_model()`, verify deterministic v2 runs and portable YAML round-trips, and observe the exact `ModelValidationError` messages for unsupported conversions. The companion checkpoint is [`lab-05-riskproject-migration.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-05-riskproject-migration.py>).

The complete behavior table and Miller before/after walkthrough live in the [RiskProject migration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>); the short recipe is in the [migrate from RiskProject how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/migrating-from-riskproject.html>).

## Learning goals

By the end of this lab you will be able to:

- recognize the deprecation warnings for `RiskProject` and its deprecated evaluation/plotting/reporting methods, including the removal target `v1.0.0`;
- explain the practical behavior differences between legacy shared-RNG graph evaluation and v2 deterministic per-node streams;
- convert a simple legacy graph with `RiskProject.to_model()` and verify the converted `Model`;
- write the equivalent v2 model directly and preserve it as portable YAML; and
- identify unsupported legacy constructs (decisions, subclass methods, positional distribution parameters, unknown node types) and migrate them manually.

## Theory in context

`RiskProject` is a `networkx.DiGraph` subclass with mutable node dictionaries. It keeps one shared `numpy.random.Generator` (`project.rng`) and draws random observations from NumPy generator methods. Evaluating a node recursively (`project.eval(node)`) reads predecessors and stores mutable `value` fields; because random nodes draw from the shared generator whenever visited, the draw order depends on evaluation order and repeated traversal can resample predecessors. The legacy API also supports subclass methods as string-named operations, decision nodes that are stored but not evaluated, and a shared plotting/reporting helper.

The v2 [`Model`](<https://qu4nt.github.io/scikit-risk/dev/api.html>) replaces this with immutable node specifications, a validated acyclic dependency graph, deterministic per-node streams derived from the model seed and node name (`RNG_SCHEME_VERSION = "1"`), safe AST expressions, explicit row-wise operations with injected `observation_rng` streams and terminal outputs. A single `model.run()` returns a `SimulationResult` with arrays, metadata, provenance and deterministic result checksums. These differences are specified in the [migration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>), [deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>) and [portable model files](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>).

### Deprecation warnings

Constructing `RiskProject` emits a `DeprecationWarning` with `stacklevel=3` pointing to your call site:

```
RiskProject is deprecated and will be removed no earlier than v1.0.0;
migrate to skrisk.Model. See the migration guide at
https://qu4nt.github.io/scikit-risk/guides/migrating-from-riskproject/.
```

Deprecated methods emit their own warnings naming the v2 replacement:

| Legacy call | Warning names replacement |
| --- | --- |
| `RiskProject(...)` | `skrisk.Model` |
| `project.run()` | `Model.run()` |
| `project.add_decision(...)` | `Model` formula conditionals or scenarios |
| `project.generate_histogram(...)` | `SimulationResult.histogram()` or `skrisk.visualization.plot_histogram()` |
| `project.generate_piechart(...)` | `SimulationResult.pie()` or `skrisk.visualization.plot_pie()` |
| `project.generate_report(...)` | `SimulationResult` tables/charts and the reporting workflow |

Removal is targeted for **v1.0.0 or later** per [ADR-0004](<https://qu4nt.github.io/scikit-risk/dev/adr/0004-api-and-deprecation-policy.html>); legacy methods receive compatibility fixes only. Capture warnings in tests or migration scripts with `warnings.catch_warnings(record=True)` and `warnings.simplefilter("always")`; do not silence them in production code without documenting the migration plan.

### Behavior differences that affect migration

| Area | Legacy `RiskProject` | v2 `Model` |
| --- | --- | --- |
| Model definition | Mutable graph nodes and arbitrary edges; subclass methods named as strings | Immutable node specs; validated DAG and identifier node names |
| Random streams | One shared generator; evaluation order and repeated evaluation affect draws | Deterministic per-node streams independent of declaration order, chunking and unrelated nodes |
| Sampling | NumPy generator methods at `eval` time | Configurable samplers (`monte_carlo`, `latin_hypercube`, `sobol`, `halton`) and deterministic result checksums |
| Distributions | `add_random(name, numpy_method, mapping)` | `add_distribution` with validated registry distributions, truncation and moments |
| Operations | Subclass method names or callables over arrays | Registered operations, safe expressions and row-wise callables with injected `rng` |
| Decisions | `add_decision` stored but unsupported in `eval` and conversion | Removed; use `where(condition, a, b)` expressions or scenarios |
| Evaluation | Recursive `eval(node)` mutates node values and returns arrays | Single `run()` returning `SimulationResult` |
| Plotting/reporting | Incremental PNG helpers and SnakeMD reporter; warnings | `SimulationResult` methods and `skrisk.visualization`/`skrisk.reporting` with explicit outputs |
| Provenance | None | Canonical model hash, run manifests, result checksums and replay verification |

The exact numeric draws change when you migrate: v2 streams are deliberately different from the legacy shared generator. The migrated model keeps the same logic and qualitative distribution, not bit-identical samples for the same seed. Compare means, variability and risk metrics with a tolerance, and use verification tests/manifests for the v2 model.

## Conversion workflow

Follow this workflow for an existing legacy model:

1. **Capture the warning and record the legacy behavior.** Run the legacy model to establish baseline means, tails and node names. Do not rely on exact draw values; show the warning in your migration notes.
2. **Move logic out of subclasses.** Replace `class MyModel(RiskProject)` with module-level functions. Wrap custom operations in `@skrisk.operation` if they must be referenced by name from YAML or converted from legacy strings.
3. **Convert the graph.** Call `legacy.to_model(seed=..., nsim=...,    metadata=...)`. `to_model()` translates input, random, formula, callable/registered operation and goal nodes into a declarative `Model`. It preserves node names and descriptions where possible.
4. **Fix unsupported constructs manually.** Decisions, legacy subclass method names, positional distribution parameter lists and unknown node types raise `ModelValidationError` with an actionable message. Replace decisions with safe `where(...)` formulas or scenarios, register subclass methods as module-level operations, and rewrite random-node parameters as mappings.
5. **Validate and run.** Inspect `model.validate()` for errors/warnings, check output names/shapes and compare summary/risk metrics with the legacy baseline. Use `result.risk_metrics(tail="lower")` for profit-style outputs.
6. **Persist and verify.** Use `dump_model`/`load_model` (or `model.to_yaml()`/`Model.from_yaml`) for portable YAML and `result.write_manifest()` + `skrisk replay` for reproducible verification.
7. **Retire legacy plotting/reporting.** Replace `generate_histogram`/`pie` with explicit `SimulationResult`/visualization calls and legacy `generate_report` with the versioned report bundle (`render_report` or `skrisk report`).

`to_model()` is a migration aid, not a long-term execution path. It is structural: legacy random-node string names are serialized through the registry when you dump the converted model, so verify that the resulting model validates and reproduces your intended logic.

## Before and after exercise

The checkpoint builds a small project-bidding model both ways. Save this as a starting exercise (or run the checkpoint directly):

```
import warnings

import numpy as np

from skrisk import RiskProject

with warnings.catch_warnings(record=True) as caught:
    warnings.simplefilter("always")
    legacy = RiskProject(seed=42, nsim=2_000)
    legacy.add_input("my_bid", 10_500.0, "Miller's bid")
    legacy.add_random(
        "project_cost",
        "triangular",
        {"left": 9_000.0, "mode": 10_000.0, "right": 15_000.0},
    )
    legacy.add_random(
        "bid_cost",
        "triangular",
        {"left": 300.0, "mode": 350.0, "right": 500.0},
    )
    legacy.add_formula("gross_margin", "my_bid - project_cost")
    legacy.add_goal("profit", "subtract", ("gross_margin", "bid_cost"))
    legacy_value = legacy.eval("profit")

assert any("RiskProject is deprecated" in str(item.message) for item in caught)
print(legacy_value.mean())
```

The legacy model prints a deprecation warning, shares one generator across `project_cost` and `bid_cost`, and recomputes/resamples when evaluated again. Repeated `legacy.eval("profit")` calls are not guaranteed to equal each other.

```
from skrisk import Model, Triangular

model = Model(
    seed=42,
    nsim=2_000,
    metadata={
        "title": "Migrated bidding model",
        "provenance": {"migrated_from": "RiskProject.to_model()"},
    },
)
model.add_input("my_bid", 10_500.0, "Miller's bid")
model.add_distribution(
    "project_cost",
    Triangular(left=9_000.0, mode=10_000.0, right=15_000.0),
)
model.add_distribution(
    "bid_cost",
    Triangular(left=300.0, mode=350.0, right=500.0),
)
model.add_formula("gross_margin", "my_bid - project_cost")
model.add_output_formula("profit", "gross_margin - bid_cost")
result = model.run()
assert result["profit"].shape == (2_000,)
print(result["profit"].mean())
```

The v2 model has explicit distribution nodes, a terminal output, per-node deterministic streams and a reproducible `SimulationResult`. Declaration order of nodes does not affect existing node samples.

You can also convert the legacy graph automatically and inspect the result:

```
with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    legacy = RiskProject(seed=42, nsim=2_000)
    legacy.add_input("my_bid", 10_500.0)
    legacy.add_random(
        "project_cost",
        "triangular",
        {"left": 9_000.0, "mode": 10_000.0, "right": 15_000.0},
    )
    legacy.add_random(
        "bid_cost",
        "triangular",
        {"left": 300.0, "mode": 350.0, "right": 500.0},
    )
    legacy.add_formula("gross_margin", "my_bid - project_cost")
    legacy.add_goal("profit", "subtract", ("gross_margin", "bid_cost"))

migrated = legacy.to_model(
    metadata={"title": "Migrated bidding model"},
)
assert migrated.validate().is_valid
migrated_result = migrated.run()
print(migrated_result.risk_metrics(nodes=["profit"], tail="lower"))
```

The legacy and migrated means agree qualitatively for this exercise (both around the same expected margin) while individual draws differ by design. The checkpoint verifies both means stay within a generous tolerance of the analytic mean `10500 - 11333.33 - 383.33 = -1216.67` and of each other, and asserts that the arrays are not identical. It also verifies the converted model's YAML round-trip (same model hash and values within floating-point tolerance), which matters because legacy string distribution names are normalized to registry distributions on load.

## Unsupported conversions and how to fix them

| Legacy construct | `to_model()` behavior | Migration action |
| --- | --- | --- |
| Decision node (`add_decision`) | Raises `ModelValidationError` mentioning "decision node" and suggesting `where(condition, true_value, false_value)` | Replace with a safe conditional formula or separate `Scenario`s; decisions were stored but never evaluated in legacy `eval` |
| Legacy `RiskProject` subclass method used by name | Raises `ModelValidationError` mentioning "subclass method" and `@skrisk.operation` | Move the method to a module-level function, decorate with `@skrisk.operation` or pass the callable directly to `Model.add_operation`/`Model.add_output` |
| Distribution parameters given as a positional list | Raises `ModelValidationError` saying positional parameters must be replaced with a mapping | Use `Model.add_distribution(name, distribution, mapping)` or a validated distribution object |
| Unknown node type (for example custom graph metadata node) | Raises `ModelValidationError` naming `node_type` | Rebuild the node as an input, distribution, formula/operation or output; remove unused legacy metadata nodes |

```
import warnings

from skrisk import ModelValidationError, RiskProject

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    legacy_with_decision = RiskProject(seed=1, nsim=10)
    legacy_with_decision.add_input("x", 2.0)
    legacy_with_decision.add_decision("choose", ("x",), lambda x: x > 0, {})

try:
    legacy_with_decision.to_model()
except ModelValidationError as exc:
    print(exc)  # Cannot convert legacy decision node ... use where(...)
```

For legacy subclass methods, the v2 pattern is:

```
from skrisk import operation


@operation("scale")
def scale(value):
    return value * 3.0
```

Then reference `"scale"` from `Model.add_operation(...)` or `Model.add_output(...)`, or pass the module-level function directly. See the [extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>) for registered operations, deterministic row-wise `rng` and YAML registration caveats.

## Build it in the Workbench

The legacy `RiskProject` is a Python-only compatibility API and has no Workbench path. Migrate the model to `Model`, save it as portable YAML with `dump_model`/`skrisk export` style model files, and open the converted YAML in the Workbench **Model workspace** to inspect the DAG, validate/run it and continue authoring graphically. This is the same hybrid handoff documented in the [parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) for legacy and extension workflows; the [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) explains the Open model and validation steps. If the converted model uses custom operations, register them in the Python process before launching the Workbench, as described in the [extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>).

## Run it and interpret the result

```
uv run python examples/tutorials/appendices/checkpoints/lab-05-riskproject-migration.py
```

Expected tokens:

```
RiskProject warnings captured: 3
Legacy shared RNG order dependence: True
Legacy eval resamples random nodes: True
Model declaration-order independence: True
Structural conversion: True
Migration YAML round-trip: True
Unsupported decision conversion: ModelValidationError
Unsupported subclass conversion: ModelValidationError
Unsupported positional parameters: ModelValidationError
Deprecated add_decision warning: True
Migration lab OK
```

(The checkpoint also prints the legacy and migrated profit means with one decimal for comparison; exact digits depend on the platform's floating-point library and are not asserted.)

The checkpoint asserts:

- construction, `run()` and `generate_histogram()` emit `DeprecationWarning` messages containing the replacement, removal target and migration-guide URL;
- `add_decision()` emits its own deprecation warning;
- two legacy projects with the same seed produce different `project_cost` draws when evaluation order is swapped, and repeated legacy `profit` evaluation resamples random nodes;
- two v2 models with reversed declaration order produce identical arrays;
- `to_model()` converts inputs, random nodes, formulas and a registered operation goal; the converted model validates, runs deterministically and has qualitatively equivalent profit;
- `to_yaml()`/`loads_model()` and `dump_model()`/`load_model()` preserve the model hash; and
- decision nodes, subclass operation names and positional random parameters raise actionable `ModelValidationError`s.

## Checkpoint

Compare your work with [`lab-05-riskproject-migration.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-05-riskproject-migration.py>) and run:

```
uv run python examples/tutorials/appendices/checkpoints/lab-05-riskproject-migration.py
```

The checkpoint captures deprecation warnings, demonstrates legacy shared-RNG and resampling behavior, verifies declaration-order independence for v2, converts the legacy graph with `to_model()`, checks portable YAML round trips and asserts actionable `ModelValidationError`s for decisions, subclass methods and positional distribution parameters. It leaves the current working directory empty and removes all temporary artifacts.

## Common pitfalls

- **Comparing legacy and v2 draws bit for bit.** The RNG stream layout is intentionally different; compare distributions, means, tails and scenario rankings instead.
- **Silencing deprecation warnings permanently.** Capture them in migration tests or scripts, but keep production code moving toward `Model`.
- **Expecting `to_model()` to translate decisions or subclass methods.** Those cases deliberately raise; migrate them manually as shown above.
- **Forgetting that legacy `eval()` mutates and can resample.** Do not call `eval` repeatedly inside comparisons or treat a single traversal as stable; the v2 `result = model.run()` is the stable array container.
- **Relying on legacy `run()`.** `RiskProject.run()` is a deprecated no-op placeholder for compatibility; evaluate nodes explicitly only in legacy code while you migrate.
- **Leaving legacy report/plot calls in place.** They warn and use legacy output conventions; switch to `SimulationResult` methods and the versioned reporting workflow with explicit paths.
- **Assuming a migrated model with custom callables loads anywhere.** Register custom operations/distributions before loading YAML; see the [extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>).

## Exercises and further reading

1. **Capture the full warning trail.** Run the legacy model and capture warnings from construction, `run()`, `generate_histogram()`, `generate_piechart()` and `generate_report()` (skip report generation only if SnakeMD is not installed). Assert each message names its v2 replacement and `v1.0.0`.
2. **Replace a decision with `where`.** Build a legacy `RiskProject` with a decision node, confirm `to_model()` raises, then write the v2 output formula with `where(condition, true_value, false_value)` or two scenarios and verify the expected outputs.
3. **Convert a subclass method.** Recreate the legacy `ContractBidding` example from the [migration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>), convert the subclass method into a module-level `@operation`, and verify that the migrated model runs and serializes to YAML.
4. **Compare qualitative risk.** Compute lower-tail 90%/95% VaR/CVaR for the legacy profit array and the migrated `SimulationResult.risk_metrics(...,    tail="lower")`; confirm they are close and explain why they are not exactly equal.
5. **Rehearse the full verification loop.** For the migrated model, write a manifest with `result.write_manifest(...)`, verify with `skrisk replay    manifest.json --json`, then export a reproducibility package.

Further reading:

- [Migrating from RiskProject reference guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>) and [migration how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/migrating-from-riskproject.html>)
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) (`RiskProject`, `Model`, `skrisk.operations`, `skrisk.expressions`)
- [Deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>), [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>), [convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>) and [portable model files](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>)
- [Extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>), [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>) and [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>)
- [ADR-0004 API and deprecation policy](<https://qu4nt.github.io/scikit-risk/dev/adr/0004-api-and-deprecation-policy.html>) and [flagship chapter 4 row-wise operations](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/04-rowwise-festival.html>)
