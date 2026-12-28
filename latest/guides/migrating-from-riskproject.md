# Migrating from RiskProject to Model

`RiskProject` is a deprecated compatibility shim. It remains available for existing code, but every construction emits a `DeprecationWarning` naming the replacement and the removal target. For a runnable before/after exercise with warning capture, behavior checks and checkpoint assertions, work through the [RiskProject migration lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/riskproject-migration-lab.html>).

```
RiskProject is deprecated and will be removed no earlier than v1.0.0;
migrate to skrisk.Model. See the migration guide at
https://qu4nt.github.io/scikit-risk/guides/migrating-from-riskproject/.
```

Removal is targeted for **v1.0.0 or later** per [ADR-0004](<https://qu4nt.github.io/scikit-risk/dev/adr/0004-api-and-deprecation-policy.html>). New code should use [`Model`](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>); legacy methods receive bug fixes only.

## Behavior differences and removals

| Area | Legacy `RiskProject` | v2 `Model` |
| --- | --- | --- |
| Model definition | `networkx.DiGraph` subclass; mutable node dictionaries; arbitrary graph edges | Declarative immutable node specifications; validated dependency DAG; node names must be valid identifiers |
| Random streams | One shared `numpy.random.Generator`; evaluation order affects draws; repeated predecessors can be resampled (known legacy defect) | Deterministic per-node `SeedSequence` streams independent of declaration order and unrelated nodes; chunk/parallel invariant; `rng_scheme_version` recorded |
| Sampling | NumPy generator methods only | `monte_carlo`, `latin_hypercube`, `sobol`, `halton`, explicit sample API; documented sampler config |
| Distributions | `add_random(name, numpy_method, mapping)` | `add_distribution(name, Distribution(...) \| registered name, parameters)` with validation, truncation and distribution moments/CDF/PDF |
| Operations | Subclass methods named as strings; graph methods resolved dynamically | Module-level callables / registered `@skrisk.operation` names / safe AST expressions; row-wise callables may receive injected per-observation `rng` |
| Decisions | `add_decision` stored but unsupported in `eval` | Removed; use safe `where(condition, a, b)` expressions or scenarios |
| Evaluation | Recursive `project.eval(node)` mutates node `value` | Single-pass `result = model.run()`; `result[node]` arrays/scalars; `SimulationResult` |
| Validation | `validate_inputs()` / `validate_goals()` edge checks | `model.validate()` reports cycles, missing dependencies, invalid parameters, correlation matrices, and collects node/path issues |
| Statistics | `generate_stats` / `print_stats` on node dictionaries | `result.summary()`, node summaries/DataFrames, risk metrics, sensitivity, Sobol, calibration |
| Plotting | `generate_histogram` / `generate_piechart` write incrementally named PNGs | `result.histogram()` / `result.pie()` or `skrisk.visualization` functions with explicit `save_path`, themes and chart specs; legacy methods still warn |
| Reporting | `generate_report` (SnakeMD legacy reporter) | Legacy reporter remains deprecated for compatibility; use the versioned report bundle and Quarto reporting API (`skrisk.reporting` / `render_report`) with precomputed results |
| Provenance | None | Canonical model hash, provenance metadata, versioned run manifests, result checksums and replay verification |
| Results | Mutable node attributes, shared RNG state | `SimulationResult` arrays, metadata, run config, provenance, replay verification |

Important behavioral notes:

- **Exact random values change across APIs.** The v2 per-node stream layout is deliberately different from the legacy shared generator. Migrated models keep the same model logic and qualitative behavior, not bit-identical legacy draws for the same seed. Use `Model`/`seed`/`nsim` and record a run manifest for reproducible comparisons.
- **No cycles.** The v2 engine rejects cycles before sampling; break cycles or restructure dependencies.
- **No output dependencies.** Output nodes are terminal; intermediate nodes must be formulas/operations.
- **Safe expressions only.** Legacy Python expressions evaluated by `eval` are replaced by the safe AST expression DSL; register custom callables with `@skrisk.operation` when arbitrary Python logic is needed.
- **Explicit output paths.** New plotting methods write files only when `save_path` is supplied.

## Miller bidding: before and after

The legacy Miller model subclasses `RiskProject` and names subclass methods as operations:

```
import numpy as np
import pandas as pd
from skrisk import RiskProject


class ContractBidding(RiskProject):
    def num_competing_bids(self, num_competitors, prob_competitors):
        return pd.DataFrame(self.binomial(num_competitors, prob_competitors))

    def competing_bids(self, param_competitors, num_competing_bids):
        return num_competing_bids.apply(
            lambda x: (
                self.rng.triangular(**param_competitors, size=x)
                * self.nodes["project_cost"]["parameters"]["mode"]
            ),
            axis=1,
        )

    def win_contract(self, competing_bids, my_bid):
        competitors_best_bid = competing_bids.apply(
            lambda x: x.min() if x.size else np.inf
        )
        return competitors_best_bid > my_bid

    def profit(self, win_contract, my_bid, project_cost, bid_cost):
        return win_contract * (my_bid - project_cost) - bid_cost


project = ContractBidding(seed=42, nsim=50)
project.add_input("num_competitors", 4)
project.add_input("prob_competitors", 0.5)
project.add_input("param_competitors", {"left": 0.9, "mode": 1.3, "right": 1.8})
project.add_random("bid_cost", "triangular", {"left": 300, "mode": 350, "right": 500})
project.add_random(
    "project_cost", "triangular", {"left": 9000, "mode": 10000, "right": 15000}
)
project.add_operation(
    "num_competing_bids", "num_competing_bids", ("num_competitors", "prob_competitors")
)
project.add_operation(
    "competing_bids", "competing_bids", ("param_competitors", "num_competing_bids")
)
project.add_input("my_bid", 10500)
project.add_operation("win_contract", "win_contract", ("competing_bids", "my_bid"))
project.add_goal(
    "profit", "profit", ("win_contract", "my_bid", "project_cost", "bid_cost")
)
profit = project.eval("profit")
```

The migrated v2 model uses distributions, row-wise operations and a safe formula output:

```
import numpy as np
from skrisk import Model


def competing_bids(param_competitors, num_competitors, base_bid, rng):
    """Return one competitor-bid array for a single simulation."""
    size = int(num_competitors)
    if size <= 0:
        return np.array([])
    return rng.triangular(**param_competitors, size=size) * base_bid


def win_contract(competing_bids, my_bid):
    """Return whether Miller's bid beats the best competitor bid."""
    best = competing_bids.min() if competing_bids.size else np.inf
    return best > my_bid


model = Model(seed=42, nsim=2_000, metadata={"name": "miller-rowwise"})
model.add_input("base_bid", 10_000, "Reference project bid")
model.add_input(
    "param_competitors",
    {"left": 0.9, "mode": 1.3, "right": 1.8},
    "Triangular multipliers for competitor bids",
)
model.add_input("my_bid", 10_500, "Miller's bid")
model.add_distribution(
    "num_competitors",
    "binomial",
    {"n": 4, "p": 0.5},
    "Number of competing bids",
)
model.add_distribution(
    "project_cost",
    "triangular",
    {"left": 9_000, "mode": 10_000, "right": 15_000},
    "Cost to complete the project",
)
model.add_distribution(
    "bid_cost",
    "triangular",
    {"left": 300, "mode": 350, "right": 500},
    "Cost to prepare the bid",
)
model.add_operation(
    "competing_bids",
    competing_bids,
    {
        "param_competitors": "param_competitors",
        "num_competitors": "num_competitors",
        "base_bid": "base_bid",
    },
    "Competing bids (ragged per simulation)",
    rowwise=True,
)
model.add_operation(
    "win_contract",
    win_contract,
    ("competing_bids", "my_bid"),
    "Whether Miller wins the contract",
    rowwise=True,
)
model.add_output_formula(
    "profit",
    "win_contract * (my_bid - project_cost) - bid_cost",
    description="Profit for Miller's bid",
)

result = model.run()
profit = result["profit"]
bids = result["competing_bids"]
win = result["win_contract"]
assert profit.shape == (2_000,)
assert bids.dtype == object
assert win.dtype == np.dtype(bool)
assert np.array_equal(
    np.array([len(item) for item in bids]),
    result["num_competitors"],
)
print(f"Expected profit: {profit.mean():,.2f}")
print(result.risk_metrics(nodes=["profit"], confidence_levels=(0.95,), tail="lower"))
```

This is the complete runnable reference in [`examples/miller_rowwise.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/miller_rowwise.py>) and its compact counterpart [`examples/contract_bidding.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/contract_bidding.py>). The equivalent portable YAML model is [`examples/models/miller.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/miller.yaml>), loaded with `load_model` and run with `model.run()` or `model.run_declared_scenarios()`.

`examples/miller_rowwise.py` preserves all legacy Miller functionality:

- a random number of competing bids from `Binomial(4, 0.5)`;
- triangular per-competitor bids ragged per observation;
- triangular project and bid-preparation costs;
- win/loss comparison against the best competitor bid;
- `profit` output array, win probability, lower-tail risk metrics and bid-price scenario sweeps.

For portable model files, register custom callables with `@skrisk.operation` and reference them by name; `miller.yaml` uses the built-in `competing_bids` and `beats_competing_bids` operations.

## Step-by-step migration

1. Replace `class MyModel(RiskProject)` with a builder function or module-level functions. Move operation methods to module-level functions and decorate them with `@skrisk.operation` if they must be referenced from YAML.
2. Replace `add_input` with `Model.add_input` and `add_random` with `Model.add_distribution` (prefer validated `Distribution` objects for new models; legacy string distribution names are accepted for migration).
3. Replace `add_operation` / `add_formula` with the same v2 methods using callable mappings or safe formula expressions; use `rowwise=True` whenever an operation needs per-observation logic or a deterministic `rng` argument.
4. Replace `add_goal` with `add_output` or `add_output_formula`. Outputs are terminal; no node may depend on an output.
5. Replace `project.eval(node)` with:

   ```
   result = model.run(seed=42, nsim=2_000)
   values = result["profit"]
   ```
6. Replace `generate_stats` / `print_stats` with `result.summary()`, `result.risk_metrics()`, `result.sensitivity()`, `result.sobol_indices()` and DataFrame export (`result.summary().to_dataframe()`).
7. Replace plotting calls with `result.histogram()`, `result.plot_cdf()`, `result.box()`, `result.pie()` etc. with an explicit `save_path`.
8. Validate with `model.validate()` and serialize with `dump_model`/`load_model`; emit a run manifest with `result.write_manifest("run.json")` and verify with `skrisk replay run.json`.

### Automated structural adapter

For simple legacy graphs, `RiskProject.to_model()` converts inputs, random nodes, formulas, callable/registered operations and goals into a declarative `Model`:

```
from skrisk import Model, RiskProject


def double(price):
    return price * 2


legacy = RiskProject(seed=7, nsim=100)  # emits DeprecationWarning
legacy.add_input("price", 10.0)
legacy.add_goal("revenue", double, ("price",))
model = legacy.to_model()
result = model.run()
```

Conversion is structural and uses the v2 deterministic RNG scheme, so results differ from legacy `eval()` for stochastic nodes. The adapter raises `ModelValidationError` with migration instructions for legacy subclass operation names, decision nodes and unknown node types; rewrite those manually using the table above. The adapter is a migration aid, not a long-term execution path.

## Validation and behavior checklist

After migration, verify that:

- `model.validate()` has no errors (warnings for unused nodes should be intentional);
- output shapes equal the requested `nsim`, dtypes match expectations (booleans/ints/object ragged arrays) and values are finite where required;
- row-wise ragged outputs expose one item per observation (for Miller, bid array lengths equal `num_competitors`);
- repeated runs with the same seed/`nsim`/sampling are bit-identical;
- `result.write_manifest(...)` plus `skrisk replay ... --strict-environment` verifies in your pinned environment;
- plots and reports write only to explicit output paths.

The public import surface, typing guarantees and deprecation policy are documented in [Public API and versioning](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>).
