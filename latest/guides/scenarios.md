# Scenarios, sweeps and strategy comparison

`Model.run_scenarios(...)` runs named alternatives from one model on independent model clones, records every override in the scenario result's metadata/manifest, and returns a `ScenarioComparison` with side-by-side tables and optional comparison plots.

```
from skrisk import Model, Scenario

model = Model(seed=42, nsim=5_000)
model.add_input("bid", 10.5)
model.add_distribution(
    "cost",
    "triangular",
    {"left": 9.0, "mode": 10.0, "right": 15.0},
)
model.add_output_formula("profit", "bid - cost")

comparison = model.run_scenarios(
    {
        "conservative": {"inputs": {"bid": 9.5}, "weight": 1.0},
        "base": {},
        "aggressive": {
            "inputs": {"bid": 11.5},
            "weight": 2.0,
            "description": "High-bid strategy",
        },
        "high_cost": {
            "distributions": {"cost": {"mode": 11.0}},
            "settings": {"seed": 7, "nsim": 2_000, "sampling": "lhs"},
        },
    },
    confidence_levels=(0.90, 0.95),
    tail="lower",
    targets={"profit": 0.0},
    stoplight_thresholds={"profit": (0.0, 2.0)},
)

print(comparison.summary_table())
print(comparison.risk_table())
print(comparison.target_probability_table())
print(comparison.stoplight_table())
```

## Scenario definitions and overrides

A scenario can be constructed with `Scenario` or specified as a mapping:

- **`inputs`**: replace values of input nodes.
- **`distributions`** (alias **`parameters`** in mappings): merge partial parameter updates onto a distribution node's existing parameters. For a `Distribution` object spec, the override replaces matching dataclass fields; a full `Distribution` object can also be supplied as the override.
- **`settings`**: override model run settings `seed`, `nsim` and `sampling`.
- **`weight`**: optional non-negative finite scenario weight (default `1.0`).
- **`description`** / **`metadata`**: optional display and custom metadata.

A mapping without reserved keys—or `Scenario(..., overrides={...})`—is accepted as shorthand: input node names, distribution node names with a parameter mapping, `distribution.parameter` paths and settings keys (`seed`, `nsim`, `sampling`) are classified against the model:

```
model.run_scenarios(
    [
        ("base", {}),
        ("higher_bid", {"bid": 11.5, "weight": 2.0}),
        ("costlier", {"cost": {"mode": 11.0}, "nsim": 3_000}),
    ]
)
```

`Scenario` objects support deterministic serialization suitable for future model-file integration:

```
Scenario(
    name="high_cost",
    distributions={"cost": {"mode": 11.0}},
    settings={"seed": 7, "nsim": 2_000},
    weight=1.5,
).to_dict()
Scenario.from_dict(data)
```

Overrides are validated before any scenario is executed: unknown nodes, incorrect node kinds, malformed distribution overrides, invalid distribution parameters, unknown settings, invalid seeds/nsim/sampling, duplicate scenario names, empty scenario collections, negative/non-finite weights and all-zero weights raise `InvalidParameterError`. A scenario with an empty override mapping is valid (a baseline/as-is scenario). The original model is never mutated.

### Determinism and common random numbers

Each scenario runs on a clone of the model. When the seed is shared, the per-node deterministic RNG streams are identical across scenarios (common random numbers), so input or distribution changes are compared on the same underlying random draws. Scenario `settings` overrides (and study-level `seed`/`nsim`/`sampling` defaults) are recorded in the scenario result's `run_config`, metadata and manifest. Repeated runs with the same model and scenario definitions produce identical arrays.

### Weights

Weights can be set per scenario or supplied study-wide to `run_scenarios(..., weights=...)` as a mapping, sequence or scalar. They are recorded raw and normalized to sum to one (`comparison.weights` and `comparison.normalized_weights`) and appear in every comparison table. A zero-weight scenario is still executed and reported but contributes nothing to weighted aggregates and emits a warning. `weighted_summary_table()`, `weighted_mean()`, `weighted_quantile()`, `weighted_cdf()`, `weighted_probability_of_target()` and `weighted_target_probability_table()` treat positive-weight scenarios as a deterministic mixture distribution where each scenario contributes its normalized weight independently of its `nsim`.

## Comparison tables

`ScenarioComparison` maps scenario names to `ScenarioRun` objects (which expose the underlying `.result` `SimulationResult` and forward node access):

| Method | Contents |
| --- | --- |
| `summary_table(nodes=None, ...)` | Side-by-side `SimulationResult.summary()` metrics, percentiles, confidence intervals and convergence fields with scenario, weight and normalized weight columns. |
| `risk_table(nodes=None, ...)` | Side-by-side VaR/CVaR metrics at configured confidence levels and tail direction. |
| `target_probability_table(targets=None, nodes=None, inclusive=True)` | Probability of meeting scalar or per-node target values for each scenario/output. |
| `cdf_table(nodes=None, grid=None, points=100)` | CDF and exceedance curves on a shared grid per output; columns `x`/`value`, `cdf`, `exceedance`. |
| `exceedance_table(...)` / `ccdf_table(...)` | Exceedance-only view of the CDF comparison curves. |
| `stoplight_table(nodes=None, thresholds=None, tail=None, ...)` | Stoplight band probabilities per scenario/output, using scalar/sequence thresholds or a per-node mapping. |
| `dominance_table(node, higher_is_better=True)` | Pairwise first-order (CDF) and second-order (integrated CDF) stochastic dominance evidence with mean differences and gap diagnostics. |
| `weighted_summary_table(...)` | Weighted mixture summary statistics across positive-weight scenarios. |

Tables are pandas DataFrames suitable for CLI, reports and UIs. `comparison.to_dataframe()`/`to_df()` are aliases for `summary_table()`; `comparison.to_dict()`, `to_json()`, `to_records()` and `to_manifest()` provide JSON-friendly serialization including scenario definitions, normalized weights and per-scenario run manifests. `comparison.write_manifest(path)` writes the versioned scenario manifest (each entry under `runs` is a full run manifest with model hash, environment, input hashes and result checksums); replay an individual scenario with `replay_manifest(comparison_manifest["runs"][name])` or `model.replay(comparison_manifest["runs"][name])` to apply the recorded scenario overrides on the base model. Result metadata records the applied scenario under `result.metadata["scenario"]`, `result.run_config["scenario"]` and `result.run_manifest()["scenario"]`. See the [reproducibility guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>) for checksum and replay details.

Dominance convention: with `higher_is_better=True`, scenario A first-order dominates B when `F_A(x) <= F_B(x)` over the pooled support; second-order dominance requires the integrated CDF difference to be non-positive everywhere. Set `higher_is_better=False` to evaluate lower outcomes as better (the input values are sign-flipped for the dominance test; reported means stay in original units).

Headless comparison curves are available with `comparison.plot_cdf(node)` and `comparison.plot_exceedance(node, threshold=...)`; they use the same deterministic theme/config/headless saving conventions as `skrisk.visualization`.

## Scenario sweeps

`Model.run_scenario_sweep(parameter, values, ...)` (aliases `scenario_sweep`, `sweep`) builds one scenario per grid point and delegates to `run_scenarios`:

```
bid_sweep = model.run_scenario_sweep(
    "bid",  # input node name
    (9.5, 10.0, 10.5, 11.0, 11.5),
    weights=(1, 1, 2, 2, 1),
    targets={"profit": 0.0},
    tail="lower",
)
print(bid_sweep.summary_table())
```

Supported sweep targets are input node names, `"distribution.parameter"` paths (for example `"cost.mode"`) or `(node, parameter)` tuples. `base=` supplies common overrides to every grid point; `names=` customizes generated scenario names (default `"parameter=value"`). Empty values, unknown/non-sweepable nodes, mismatched names/weights lengths and duplicate generated names are rejected.

The Miller bidding reference example exposes `run_bid_sweep(...)` built on this API (and `--sweep-bids` prints the comparison table):

```
from examples.miller_rowwise import run_bid_sweep

sweep = run_bid_sweep(seed=42, nsim=2_000)
print(sweep.summary_table())
```

## Assumptions and limitations

- Scenario overrides assume each clone remains a valid DAG; all scenarios are validated before simulation starts.
- Shared seeds produce common random numbers only for nodes whose stream identity and parameters are unchanged; overriding a distribution's parameters changes its marginal transform while preserving its stream identity.
- Scenario weights describe comparison/aggregation weights; they do not alter the underlying per-scenario simulation sample size.
- `ScenarioComparison` tables are deterministic for fixed results; statistical uncertainty of each scenario's summaries inherits the underlying simulation and summary-method assumptions.
