# Riverbend Coffee flagship tutorial checkpoints

This directory holds the runnable checkpoints and synthetic data for the
Riverbend Coffee flagship tutorial in
[`docs/tutorials/coffee-cart/`](../../../docs/tutorials/coffee-cart/index.md).

## Layout

```text
examples/tutorials/coffee_cart/
  data/
    generate_riverbend_sales.py   # deterministic generator for the CSV
    generate_demand_fixtures.py   # normalized 2024/2025 fitting fixtures
    riverbend_sales.csv           # 626 synthetic open-day sales records
    riverbend_demand_train_2024.csv
    riverbend_demand_holdout_2025.csv
    PROVENANCE.md                 # generation model, schema, seed and checksums
  checkpoints/
    step-00-setup.py              # environment and data-file check (no model)
    step-01-baseline.py / .yaml   # deterministic monthly cart profit
    step-02-distributions.py / .yaml
    step-03-capacity.py / .yaml
    step-04-festival.py / .yaml   # row-wise festival contract
    step-05-correlations.py / .yaml
    step-06-sampling.py / .yaml
    step-07-fitting-calibration.py / .yaml
    step-08-risk.py / .yaml
    step-09-sensitivity.py / .yaml
    step-10-scenarios.py / .yaml
```

Each chapter 1-10 Python checkpoint is standalone, validates, runs with
`seed=42` and the chapter's documented sampler/`nsim` settings, prints a short
worked summary, and never writes to the working directory. Every Python
checkpoint has an equivalent portable YAML file generated from the same model
definition. Chapter 0 is a setup check only and intentionally has no model YAML
checkpoint. Model hashes are portable; compare result checksums between the
Python and YAML checkpoints on your own platform because vectorized
floating-point results can differ in the last bits across operating systems and
math libraries. Chapters 5-10 extend the same 31-node model with correlations,
sampling settings, fitted demand parameters, risk/sensitivity analyses and
declared strategy scenarios.

## Verify checkpoints

Run the setup check and each model checkpoint from the repository root:

```bash
uv run python examples/tutorials/coffee_cart/checkpoints/step-00-setup.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-01-baseline.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-02-distributions.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-03-capacity.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-04-festival.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-05-correlations.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-06-sampling.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-08-risk.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.py
```

Validate and graph any YAML checkpoint with the CLI:

```bash
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml
```

Regenerate or verify the committed DAG assets used by the tutorial pages:

```bash
uv run python scripts/generate_tutorial_dags.py
uv run python scripts/generate_tutorial_dags.py --check
```

The helper writes deterministic SVG, Mermaid and terminal text views plus
`-diff` variants under `docs/assets/tutorials/coffee-cart/`. The Workbench
screenshots `workbench-model-step-01.png` through
`workbench-model-step-04.png` in that directory were captured from the current
NiceGUI Workbench after opening the corresponding checkpoint YAML.

## Synthetic data

The historical sales file is synthetic teaching data, not real business data.
See [`data/PROVENANCE.md`](data/PROVENANCE.md) for the generator command, seed,
generation model, column dictionary, date range and SHA-256 checksum. Verify it
with:

```bash
uv run python examples/tutorials/coffee_cart/data/generate_riverbend_sales.py --check
uv run python examples/tutorials/coffee_cart/data/generate_demand_fixtures.py --check
```
