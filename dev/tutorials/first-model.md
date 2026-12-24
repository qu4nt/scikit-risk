# Your first model

In this tutorial you will build a small bidding model, run a deterministic Monte Carlo simulation, inspect the results and produce a reproducible run manifest. No prior scikit-risk experience is required.

## What you will build

A contractor bids a fixed price `10,500`. The project cost is triangular between `9,000`, `10,000` and `15,000`, and preparing the bid costs another triangular amount. Profit is:

```
profit = bid - project_cost - bid_cost
```

## 1\. Create the model

Create a file named `bidding.py`:

```
from skrisk import Model, Triangular

model = Model(
    seed=42,
    nsim=10_000,
    metadata={
        "title": "Contract bidding analysis",
        "description": "Introductory bidding model.",
        "authors": ["Analyst"],
        "assumptions": [
            "Project cost is triangular with left=9000, mode=10000, right=15000.",
            "Bid preparation cost is independent of project cost.",
        ],
        "citations": [
            "Albright, Winston & Zappe (2010). Data Analysis and Decision Making."
        ],
    },
)

model.add_input("bid", 10_500, "Fixed bid price")
model.add_distribution(
    "project_cost",
    Triangular(left=9_000, mode=10_000, right=15_000),
    description="Cost to complete the project",
)
model.add_distribution(
    "bid_cost",
    Triangular(left=300, mode=350, right=500),
    description="Cost to prepare the bid",
)
model.add_output_formula(
    "profit",
    "bid - project_cost - bid_cost",
    description="Profit if the bid wins",
)
```

A `Model` is a directed acyclic graph: inputs and distributions are predecessors, formulas and operations combine them, and outputs are the terminal quantities you want to analyze. `seed` and `nsim` are recorded as part of the reproducibility contract.

## 2\. Run the simulation

Add the simulation and a few summary queries:

```
result = model.run()
profit = result["profit"]

print(f"Expected profit: {profit.mean():,.2f}")
print(f"Median profit:   {float(result.percentile('profit', 0.5)):,.2f}")
print(f"P(profit > 0):   {(profit > 0).mean():.1%}")
```

The result is deterministic for a fixed model, seed and simulation count. `result` stores samples for every node, node metadata, run configuration and provenance. Results are not written to the current working directory.

## 3\. Read the summary and tail risk

`result.summary()` returns batch-means uncertainty and convergence diagnostics by default. `result.risk_metrics()` builds a multi-node VaR/CVaR table; use `tail="lower"` when small profits are the bad outcomes.

```
summary = result.summary(nodes=["profit"])
print(summary.to_dataframe())

risk = result.risk_metrics(
    nodes=["profit"],
    confidence_levels=(0.90, 0.95),
    tail="lower",
)
print(risk.to_dataframe())
print("95% lower-tail VaR:", risk["profit"].var_at(0.95))
print("95% lower-tail CVaR:", risk["profit"].cvar_at(0.95))
```

Check `summary["profit"].converged`: if it is `False`, increase `nsim` or loosen `convergence_tolerance` before relying on tail estimates. See [Convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>) for the definitions.

## 4\. Make the run auditable

```
manifest = result.run_manifest()
print(manifest["model_hash"])
print(manifest["result_checksum"])
print(manifest["environment"]["packages"]["scikit-risk"])

# Persist the manifest explicitly:
result.write_manifest("out/bidding/manifest.json")
```

The manifest records model hash, seed, sampling settings, environment snapshot, input hashes, result checksums and sanitized command metadata. A manifest can be replayed and verified later:

```
uv run skrisk replay out/bidding/manifest.json --strict-environment
```

## 5\. Optional: run the same model from YAML

Portable models can be saved and loaded as YAML:

```
from skrisk import dump_model, load_model

dump_model(model, "bidding.yaml")
loaded = load_model("bidding.yaml")
assert loaded.run().result_checksum == result.result_checksum
```

Or create and run a starter file from the command line:

```
uv run skrisk init out/bidding/model.yaml
uv run skrisk validate out/bidding/model.yaml
uv run skrisk run out/bidding/model.yaml --output out/bidding/run \
  --seed 42 --nsim 10000
```

## Next steps

- [Distributions](<https://qu4nt.github.io/scikit-risk/dev/tutorials/distributions.html>): explore continuous, discrete and empirical distributions.
- [Correlated inputs](<https://qu4nt.github.io/scikit-risk/dev/tutorials/correlations.html>): make cost and demand move together.
- [Sensitivity analysis](<https://qu4nt.github.io/scikit-risk/dev/tutorials/sensitivity.html>): discover which uncertain inputs drive profit.
- [Scenarios and sweeps](<https://qu4nt.github.io/scikit-risk/dev/tutorials/scenarios.html>): compare conservative and aggressive bids.
- [`skrisk report`](<https://qu4nt.github.io/scikit-risk/dev/how-to/reports.html>): turn the result into a branded Quarto report.
