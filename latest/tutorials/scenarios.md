# Scenarios and sweeps

Scenario comparison runs the same model under named alternative assumptions and returns side-by-side tables. In this tutorial you will compare bidding strategies, inspect probabilities and run a one-parameter sweep.

## Define a base model

```
from skrisk import Model, Triangular

model = Model(seed=42, nsim=2_000)
model.add_input("bid", 10_500)
model.add_distribution(
    "project_cost",
    Triangular(left=9_000, mode=10_000, right=15_000),
)
model.add_distribution(
    "bid_cost",
    Triangular(left=300, mode=350, right=500),
)
model.add_output_formula("profit", "bid - project_cost - bid_cost")
```

## Compare named scenarios

A scenario can be a mapping with overrides for `inputs`, `distributions`, `settings`, `weight`, `description` and optional `metadata`. The base model is never mutated.

```
comparison = model.run_scenarios(
    {
        "conservative": {
            "inputs": {"bid": 9_500},
            "weight": 1.0,
            "description": "Lower bid with higher win probability",
        },
        "base": {},
        "aggressive": {
            "inputs": {"bid": 11_500},
            "weight": 2.0,
            "description": "High-bid strategy",
        },
        "costlier": {
            "distributions": {"project_cost": {"mode": 11_000}},
            "settings": {"seed": 7, "nsim": 1_500},
        },
    },
    confidence_levels=(0.90, 0.95),
    tail="lower",
    targets={"profit": 0.0},
)

print(comparison.summary_table())
print(comparison.risk_table())
print(comparison.target_probability_table())
print(comparison.weighted_summary_table())
```

When scenarios share a seed, unchanged nodes use common random numbers, so differences come from the overrides rather than unrelated random draws. Weights are normalized and recorded in every comparison table.

## Compare scenarios with stoplights

```
comparison = model.run_scenarios(
    {
        "low": {"inputs": {"bid": 9_500}},
        "base": {},
        "high": {"inputs": {"bid": 11_500}},
    },
    tail="lower",
    stoplight_thresholds={"profit": (0.0, 1_000.0)},
)
print(comparison.stoplight_table())
```

## One-parameter sweeps

`run_scenario_sweep` expands a grid of input values or distribution parameters into scenarios:

```
sweep = model.run_scenario_sweep(
    "bid",
    (9_500, 10_000, 10_500, 11_000, 11_500),
    tail="lower",
    targets={"profit": 0.0},
)
print(sweep.summary_table())
```

The same workflow is available in the [Scenarios guide](<https://qu4nt.github.io/scikit-risk/dev/guides/scenarios.html>) and through the CLI:

```
uv run skrisk scenarios examples/models/miller.yaml \
  --output out/scenarios --seed 42 --nsim 2000
uv run skrisk scenarios examples/models/miller.yaml --json
```

## What is recorded?

`comparison.to_dict()`, `comparison.to_json()` and `comparison.to_manifest()` record scenario definitions, weights, normalized weights and per-scenario run manifests. Each scenario result preserves its own manifest, including overridden settings and applied `scenario` metadata. Replay an individual scenario with `replay_manifest(comparison_manifest["runs"][name])` or use the CLI replay workflow on its saved manifest.

## Next steps

- [Theory: Monte Carlo](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>): common random numbers and variance reduction.
- [Scenarios guide](<https://qu4nt.github.io/scikit-risk/dev/guides/scenarios.html>): dominance, CDF comparisons and weighted mixtures.
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>): `skrisk.scenarios`, `ScenarioComparison`.
