# Migrate from RiskProject

The complete migration reference—including behavior differences, removals and
a full before/after Miller bidding walkthrough—is in
[Migrating from RiskProject (reference guide)](../guides/migrating-from-riskproject.md).
For a hands-on exercise with a runnable checkpoint, see the
[RiskProject migration lab](../tutorials/appendices/riskproject-migration-lab.md).
This how-to summarizes the steps for moving an existing model.

## 1. Identify the legacy pieces

`RiskProject` is the deprecated legacy graph API. Constructing it emits a
`DeprecationWarning`; it remains available as a compatibility shim until no
earlier than `v1.0.0`. New code should use the declarative `Model` API:

- replace `RiskProject(...)` subclassing with `Model(...)` and model methods;
- replace legacy random-stream calls with deterministic distribution nodes and
  formulas/operations;
- replace `generate_report` with the versioned report bundle and Quarto
  renderer;
- record provenance with `result.run_manifest()` / `skrisk export` instead of
  custom logging.

## 2. Rewrite the model

Before (legacy):

```python
from skrisk import RiskProject


class Bidding(RiskProject):
    def profit(self, bid, cost):
        return bid - cost


project = Bidding(seed=42, nsim=2_000)
project.add_input("bid", 10_500)
project.add_random(
    "cost",
    "triangular",
    {"left": 9_000, "mode": 10_000, "right": 15_000},
)
project.add_goal("profit", "profit", ("bid", "cost"))
profit = project.eval("profit")
```

After (v2 `Model`):

```python
from skrisk import Model, Triangular

model = Model(
    seed=42,
    nsim=2_000,
    metadata={"title": "Contract bidding"},
)
model.add_input("bid", 10_500)
model.add_distribution(
    "cost",
    Triangular(left=9_000, mode=10_000, right=15_000),
)
model.add_output_formula("profit", "bid - cost")
result = model.run()
profit = result["profit"]
```

The v2 engine evaluates one dependency pass in topological order and derives
per-node deterministic streams from the seed and node name. Declaration order,
chunk size and unrelated nodes no longer change existing node samples.

## 3. Validate and verify

```bash
uv run skrisk validate model.yaml
uv run skrisk run model.yaml --output out/model --seed 42 --nsim 2000
uv run skrisk replay out/model/manifest.json --strict-environment
```

Use `dump_model` / `load_model` for portable YAML files and
`model.replay(...)` for Python replay verification. See the
[portable model files guide](../guides/model-files.md) and
[reproducibility guide](../guides/reproducibility.md).

## 4. Replace report generation

Legacy `generate_report` (SnakeMD) is kept only for migration compatibility.
Use `render_report` or `skrisk report` with the versioned report contract:

```bash
uv run skrisk report examples/models/miller.yaml \
  --output out/miller-report --format html,pdf --seed 42 --nsim 2000
```

See [Render reports](reports.md) and the
[migration guide](../guides/migrating-from-riskproject.md) for the complete
side-by-side comparison, including random-stream and naming changes.
