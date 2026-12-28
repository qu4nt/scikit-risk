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
  reference_model.py             # consolidated final Python reference model
  references.bib                 # curated bibliography for report/citation artifacts
  reference-metadata.json        # checksums/expected outputs for committed artifacts
  branding/
    riverbend-brand.yml          # custom report brand (colors, typography, footer)
    logo.png                     # report brand logo (aspect-ratio safe CSS)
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
    step-11-yaml-cli.py / .yaml   # consolidated final model, CLI/schema/data
    step-12-visualization.py      # charts, specs, CSV/Parquet/dashboard exports
    step-13-reporting.py          # report bundle, branding, Quarto rendering
    step-14-reproducibility.py    # manifests, replay and package round-trip
  artifacts/visualization/        # committed chart specs, CSV and dashboard exports
  reports/                        # committed HTML/PDF/DOCX report bundle + source
  reproducibility/                # committed path-safe reproducibility archive
```

Chapters 1-11 Python checkpoints are standalone, validate, run with `seed=42`
and the chapter's documented sampler/`nsim` settings, print a short worked
summary, and never write to the working directory. Every Python checkpoint has
an equivalent portable YAML file generated from the same model definition;
chapters 12-14 reuse the consolidated final YAML from chapter 11 because they
do not change model structure. Chapter 0 is a setup check only and intentionally
has no model YAML checkpoint. Model hashes are portable; compare result
checksums between the Python and YAML checkpoints on your own platform because
vectorized floating-point results can differ in the last bits across operating
systems and math libraries. The final reference model is also published at
`examples/models/riverbend_coffee.yaml` and auto-discovered by the Workbench
template gallery.

## Verify checkpoints

Run the complete local acceptance suite (all checkpoints, YAML parity, DAG
snapshots, CLI examples, report/DAG checks and tutorial docs lint) with one
command from the repository root:

```bash
uv run pytest tests/tutorials
```

Optional extras are exercised when installed and otherwise print explicit skip
guidance: `--extra plot`, `--extra excel`, `--extra parquet`, `--extra execute`,
`--extra report` + Quarto/Typst and `--extra ui`. In CI the matching
`SKRISK_REQUIRE_PLOT`, `SKRISK_REQUIRE_EXCEL`, `SKRISK_REQUIRE_PARQUET`,
`SKRISK_REQUIRE_EXECUTE`, `SKRISK_REQUIRE_QUARTO`, `SKRISK_REQUIRE_TYPST` and
`SKRISK_REQUIRE_UI` gates turn missing optional tools into failures. The
Quarto/Typst report job also runs `tests/tutorials/test_tutorial_reporting.py`,
`scripts/generate_tutorial_dags.py --check` and
`scripts/generate_tutorial_artifacts.py --check`; the Workbench user and
browser flows are tested in `tests/ui/test_ui_tutorial_walkthrough.py` and
`tests/e2e/test_riverbend_tutorial_e2e.py`.

Run the setup check and each model checkpoint individually from the repository
root:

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
uv run python examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-12-visualization.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-13-reporting.py
uv run python examples/tutorials/coffee_cart/checkpoints/step-14-reproducibility.py
```

Optional extras: chapter 11 exercises XLSX loading (`uv sync --extra excel`) and
Parquet export (`uv sync --extra parquet`); chapter 13 renders reports with
Quarto >= 1.6 and Typst (or LaTeX) when available and prints explicit skip
guidance otherwise. Chapter 14 verifies the committed package and exports a
no-report package for deterministic replay; the committed archive includes
HTML/PDF/DOCX reports.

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
uv run python examples/tutorials/coffee_cart/reference_model.py --check
uv run python scripts/generate_tutorial_artifacts.py --check
```

Regenerate the committed report/reproducibility/chart artifacts (requires
Quarto and Typst for PDF; Python artifacts are deterministic) with:

```bash
uv run python scripts/generate_tutorial_artifacts.py --write
```
