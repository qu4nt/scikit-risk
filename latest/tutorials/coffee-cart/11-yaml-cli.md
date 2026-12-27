# Chapter 11: YAML, CLI and data formats

The Riverbend Coffee model has grown from arithmetic to a calibrated, correlated decision model. Before anyone can hand it to a colleague, run it from a script or open it in another tool, the model needs a portable contract: a versioned YAML file, a JSON Schema, predictable CLI commands and explicit data-format boundaries. This chapter turns the tutorial's Python and YAML checkpoints into a **consolidated final reference model** and teaches the whole model-as-data workflow.

## What you will build

You will:

- consolidate chapters 1-10 into one final reference model:
- Python definition: [`reference_model.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reference_model.py>);
- gallery YAML: [`examples/models/riverbend_coffee.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/riverbend_coffee.yaml>);
- chapter checkpoint copy: [`step-11-yaml-cli.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml>);
- add final report-ready metadata, citations and report settings without changing the 31-node, 35-edge graph or the simulation result;
- verify YAML/JSON-Schema validation, safe loading, canonical model hashing, dump/load and dict round-trips;
- run the relevant CLI commands and inspect their JSON output and exit codes (`0` success, `1` validation/run/I/O error, `2` usage error); and
- verify CSV input/output and optional Excel/Parquet data paths, including explicit skip messages when optional extras are not installed.

The consolidated model hash is `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7`. Because the model metadata, citations and report settings are part of the canonical portable representation, the hash differs from chapter 10 even though every node, parameter and simulation draw is unchanged. The simulation result checksum remains `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb`.

Treat `reference_model.py`, `examples/models/riverbend_coffee.yaml` and the step checkpoints as complete **reference copies for comparison only**: build the model yourself through chapters 1-10, then compare your work rather than pasting the final file without understanding it.

## Learning goals

By the end of this chapter you will be able to:

- explain the difference between a **model file** (portable, declarative model-as-data), a **run result** (samples and summaries) and a **run manifest** (provenance and checksums);
- describe the versioned YAML/JSON schema sections and why unknown fields are rejected;
- explain canonical model hashing, safe YAML loading and the hash difference between changing a model node and changing metadata/report settings;
- use the public Python schema/load/dump/validate APIs and their CLI equivalents;
- read CLI JSON payloads and distinguish success, model error and usage exit codes; and
- choose CSV, Excel or Parquet paths appropriately and recover from missing optional dependencies.

## Theory in context

### Model-as-data and the versioned contract

A portable scikit-risk model is a YAML mapping with required integer `format_version` (currently `1`). The schema separates simulation semantics from presentation and provenance:

| Section | Purpose | Riverbend example |
| --- | --- | --- |
| `format_version` | Public schema version | `1` |
| `metadata` | Title, authors, description, version, license, assumptions, citations, tags, keywords, units, provenance | Riverbend title, 20 assumptions, 12 citations, units |
| `seed`, `nsim`, `sampling` | Reproducible execution defaults | `42`, `4096`, `latin_hypercube` |
| `inputs` | Deterministic inputs and values | `open_days=26`, `price_per_cup=5.25` |
| `distributions` | Distribution specs, parameters and truncation | fitted Normal demand; truncated Beta spoilage |
| `formulas` | Safe vectorized expressions | `effective_selling_days`, `potential_cups`, `total_profit` |
| `operations` | Registered operations, input mappings and rowwise flags | `competing_bids`, `beats_competing_bids` |
| `outputs` | Terminal output nodes | `lost_sales_cups`, `spoilage_cups`, `is_profitable`, `monthly_profit`, `total_profit` |
| `correlations` | Target Spearman groups | demand / rainy days / spoilage |
| `scenarios` | Declared alternatives and weights | `base`, `second_cart`, low/premium quotes, `rainy_season` |
| `report` | Report preferences, branding and DAG options | consulting sections, HTML/PDF/DOCX, Riverbend branding, DAG enabled |

The schema is intentionally strict. Unknown top-level keys, unknown node fields, invalid distribution parameters, bad formula references and unsafe YAML tags are rejected before any simulation starts. The JSON Schema is generated from the same public model contract and checked in CI at `skrisk/schemas/model-v1.schema.json`.

**Assumptions and limitations of model-as-data.** YAML can express every built-in distribution, registered operation and portable formula. It does **not** serialize arbitrary Python callables or unregistered custom functions. A model with custom callables can still run in Python with a runtime fingerprint, but it is not fully portable YAML; chapters 16 covers registration and migration boundaries. Also, metadata is not a sandbox: never put secrets (API tokens, passwords, private keys) in metadata, seeds or filenames because manifests and reproducibility packages preserve them.

### Safe loading and canonical hashing

Portable YAML loads with a restricted safe loader:

- unsafe Python constructors such as `!!python/object/apply` are rejected;
- only plain YAML/JSON data types are allowed, timestamps remain strings;
- mapping keys must be strings, unique at every level, and recursive aliases are rejected; and
- registered distribution and operation names are resolved without importing or executing code from the file.

The **canonical model hash** is SHA-256 over compact, key-sorted canonical JSON of the entire versioned model (metadata, settings, nodes, correlations, scenarios and report settings). It is stable across YAML key order, blank lines, comments, block/flow style and equivalent numeric forms (`10` vs `10.0`). It changes when metadata, report settings, a node parameter, scenario or correlation changes. That is why the consolidated final model hash differs from chapter 10 even though the simulation values are identical.

The run **result checksum** is a different deterministic contract: it hashes the simulated node arrays and scalars in a defined little-endian/type-tagged format. Changing chunk size or workers does not change the result checksum; changing the model, seed, sampler or `nsim` does. Never treat the model hash as a result checksum or vice versa.

See the [portable model files guide](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>) and the [model schema reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) for the complete field contract.

### CLI automation, JSON and exit codes

The `skrisk` CLI delegates to the shared service layer and uses consistent automation rules:

| Exit code | Meaning | Example |
| ---: | --- | --- |
| `0` | Success | valid `validate`, completed `run`, successful `graph` |
| `1` | Validation, simulation, replay or filesystem error | invalid model YAML, missing file, Quarto failure |
| `2` | Command-line usage error | missing required `--output` for `run` |

In `--json` mode, stdout is strict JSON (no Rich banners or progress) so shell scripts and CI can parse it directly; human-readable errors go to stderr in human mode or as structured error payloads in JSON mode. Commands that write files require an explicit output path/directory and never silently write into the current working directory.

The relevant workflow commands are:

- `skrisk init` — scaffold a starter portable YAML model;
- `skrisk validate` — schema/model/path validation;
- `skrisk schema` — print or write the JSON Schema;
- `skrisk graph` — terminal/Mermaid/SVG/PNG DAG rendering and diffs;
- `skrisk run` — simulate and write `manifest.json`, `results.json`, `summary.csv` and `samples.csv` (plus the compatibility `all_samples.csv` copy in this release);
- `skrisk list-distributions` — registry catalog;
- `skrisk fit`, `skrisk sensitivity`, `skrisk scenarios` — analytics services from chapters 7-10;
- `skrisk report`, `skrisk export`, `skrisk replay` — reporting and reproducibility, covered in chapters 13-14; and
- `skrisk ui` — optional NiceGUI Workbench (`uv sync --extra ui`).

### Data formats and input provenance

CSV loading uses pandas (core dependency). Excel/XLSX requires the optional `excel` extra (`openpyxl`) and Parquet requires `parquet` (`pyarrow`):

```
uv sync --locked --extra excel     # XLSX/XLSM loading
uv sync --locked --extra parquet   # Parquet export/read
```

Missing extras raise actionable `ImportError` messages naming the extra and the `uv add`/`uv sync` command instead of failing with an opaque import traceback. The source sales fixture has 626 rows and raw SHA-256 `8f7b935592842c621306e76976abebb6b223ff21ca2df49922dc72f18ffcc94c`; loading it with `load_csv` also records a canonical data hash and per-column hashes. `load_excel` adds worksheet selection, missing-value policies and the same provenance metadata. Result exports (`export_results`/`export_csv`/ `export_parquet`) write tidy `samples`, `summary`, optional `risk_metrics` and deterministic `metadata.json` files with preserved dtypes where the format supports them.

## Change the model, node by node

The consolidated final model adds **no nodes and no edges**. It keeps the 31-node, 35-edge structure, fitted demand parameters, correlation group, sampling defaults and declared scenarios from chapter 10. What changes is metadata and report configuration:

- enriched metadata: authors, organization, version `1.0.0`, BSD-3-Clause license, created/updated dates, tags/keywords, provenance statement and 12 citations (including textbook, methodology, risk/Sobol and software references);
- `report` settings: `template: report`, `formats: [html, pdf, docx]`, all 17 consulting sections, plots/manifest/DAG enabled, brand DAG theme and Riverbend branding (coffee brown `#6f4e37`, caramel `#c58b4e`, forest `#2f4f3a`, footer and classification);
- final model Python/gallery/checkpoint copies generated from the same `reference_model.py` definition.

The full DAG therefore looks exactly like chapter 10:

![Riverbend Coffee final consolidated 31-node DAG for chapter 11 YAML and CLI workflow](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg>)

*Figure 11.1 — The consolidated final model keeps 31 nodes and 35 edges from chapter 10. It adds report-ready metadata and settings outside the graph, which change the canonical model hash but not simulation values.*

### Diff from chapter 10

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml --compact
```

![Diff-highlighted DAG from chapter 10 to final chapter 11 model showing zero changed nodes and edges](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-11-yaml-cli-diff.svg>)

*Figure 11.2 — The diff reports 31 unchanged nodes and 35 unchanged edges. Metadata and report settings are part of the portable model hash and YAML contract, but they are not DAG nodes or edges.*

Terminal header and diff summary:

```
Model DAG: Riverbend Coffee: second cart and festival contract
31 nodes · 35 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (0): (none)
  Removed nodes (0): (none)
  Changed nodes (0): (none)
  Unchanged nodes (31): ...
  Added edges (0): (none)
  Removed edges (0): (none)
  Changed edges (0): (none)
  Unchanged edges (35): ...
```

The complete diff is [`dag-step-11-yaml-cli-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli-diff.txt>) and the full graph is [`dag-step-11-yaml-cli.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.txt>).

## Build it in Python

### Reference model definition and canonical YAML

The final Python definition lives in [`examples/tutorials/coffee_cart/reference_model.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reference_model.py>). It exposes `build_model()`, `write_reference_yaml()` and `check_reference_yaml()`. Regenerate or verify both YAML copies with:

```
uv run python examples/tutorials/coffee_cart/reference_model.py --write
uv run python examples/tutorials/coffee_cart/reference_model.py --check
```

Expected check output:

```
Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7
Result checksum: ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb
Final reference YAML copies verified
```

The script can also print model identity without writing files:

```
uv run python examples/tutorials/coffee_cart/reference_model.py
```

```
Nodes: 31
Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7
Result checksum: ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb
Expected total profit: 2,060.41
```

### Load, validate and round-trip without losing the contract

```
from skrisk import (
    dump_model,
    dumps_model,
    load_model,
    loads_model,
    model_from_dict,
    model_schema,
    model_schema_json,
    model_to_dict,
    validate_model_dict,
    validate_model_file,
)

path = "examples/models/riverbend_coffee.yaml"
model = load_model(path)
report = validate_model_file(path)
assert report.is_valid and not report.warnings
assert validate_model_dict(model_to_dict(model)).is_valid

# Canonical YAML/dict round-trips preserve the model hash.
text = dumps_model(model)
assert loads_model(text).model_hash == model.model_hash
assert model_from_dict(model_to_dict(model)).model_hash == model.model_hash

# JSON Schema is available as a mapping or strict JSON text.
schema = model_schema()
assert schema["properties"]["metadata"]
assert model_schema_json()
```

`dump_model(model, explicit_path)` writes canonical YAML only to the path you give it. The chapter checkpoint proves that `examples/models/riverbend_coffee.yaml` and the checkpoint copy are byte-identical to `dumps_model(model)`; edit the Python builder or YAML intentionally and regenerate both rather than letting copies drift.

### Load CSV and exercise optional Excel/Parquet paths

```
from skrisk import export_results, load_csv, load_excel, load_data

loaded = load_csv(
    "examples/tutorials/coffee_cart/data/riverbend_sales.csv",
    required_columns=("date", "cups_sold", "weather", "is_weekend"),
)
print(loaded.rows, loaded.file_hash)
print(loaded.column_hash("cups_sold"))

result = model.run(seed=42, nsim=256, sampling="latin_hypercube")
artifacts = export_results(
    result,
    "out/riverbend-exports",
    formats=("csv", "parquet"),  # parquet needs pyarrow
    nodes=["total_profit"],
    include_risk_metrics=True,
    confidence_levels=(0.90, 0.95),
    tail="lower",
)
print(artifacts.files)
```

If `openpyxl` or `pyarrow` is not installed, the corresponding path raises an actionable `ImportError` naming the extra. The checkpoint script checks availability first: it runs the Excel and Parquet round-trips when available and prints an explicit `skipped (install ...)` line otherwise, so base installs remain runnable. See the [data import and export guide](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>) for column mappings, missing-value policies, XLSX sheets and manifest input provenance.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.py
```

Expected output on a machine with the optional `excel` and `parquet` extras installed:

```
Nodes: 31
Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7
Model YAML roundtrip: True
Schema title: scikit-risk model format version 1
CLI validate: exit=0 status=ok
CLI invalid model: exit=1 status=invalid code=schema_validation
CLI usage error: exit=2
CLI run: exit=0 nsim=256 checksum=3e7f0a1fa4910516fd0d9812b4c9f6a6d414ffa9bdc5a2eb693b9f7693a650a1
CLI graph: nodes=31 edges=35
CSV load: 626 rows file_hash=8f7b935592842c621306e76976abebb6b223ff21ca2df49922dc72f18ffcc94c
CSV export: metadata.json, risk_metrics.csv, samples.csv, summary.csv
XLSX load: 626 rows
Parquet export: 4 files
Expected total profit: 2,060.41
```

Without the optional extras, the last two capability lines instead say `XLSX load: skipped (install 'uv sync --extra excel' or 'uv add "scikit-risk[excel]"')` and similarly for Parquet. The complete script is [`step-11-yaml-cli.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.py>).

## Build it from YAML and the CLI

The final YAML's top-level shape is:

```
format_version: 1
metadata:
  name: riverbend-coffee
  title: 'Riverbend Coffee: second cart and festival contract'
  version: 1.0.0
  license: BSD-3-Clause
  assumptions: [...]
  citations: [...]
seed: 42
nsim: 4096
sampling: latin_hypercube
inputs: {...}
distributions: {...}
formulas: {...}
operations: {...}
outputs: {...}
correlations: [...]
scenarios: {...}
report:
  template: report
  formats: [html, pdf, docx]
  include_plots: true
  include_manifest: true
  include_model_dag: true
  model_dag: {enabled: true, theme: brand, show_params: true}
  branding:
    name: Riverbend Coffee
    logo: logo.png
    logo_width: 20%
    colors: {primary: '#6f4e37', secondary: '#c58b4e', accent: '#2f4f3a'}
```

`report` settings are carried in the model contract and used for branding/DAG defaults; chapter 13 passes render formats, sections and stoplight options explicitly to the renderer so a CLI invocation is always unambiguous.

### Validation, schema and JSON automation

```
uv run skrisk validate examples/models/riverbend_coffee.yaml --json
```

```
{
  "error_count": 0,
  "errors": [],
  "issues": [],
  "path": "examples/models/riverbend_coffee.yaml",
  "status": "ok",
  "valid": true,
  "warning_count": 0,
  "warnings": []
}
```

An invalid model returns exit code `1` with structured issues:

```
printf 'format_version: 1\nunknown_key: true\n' > /tmp/invalid.yaml
uv run skrisk validate /tmp/invalid.yaml --json; echo "exit=$?"
```

```
{
  "error_count": 1,
  "errors": [
    {
      "code": "schema_validation",
      "message": "$: Additional properties are not allowed ('unknown_key' was unexpected)",
      "node": null,
      "path": "$",
      "severity": "error"
    }
  ],
  "issues": [
    {
      "code": "schema_validation",
      "message": "$: Additional properties are not allowed ('unknown_key' was unexpected)",
      "node": null,
      "path": "$",
      "severity": "error"
    }
  ],
  "path": "/tmp/invalid.yaml",
  "status": "invalid",
  "valid": false,
  "warning_count": 0,
  "warnings": []
}
```

The command exits `1`. A usage error such as omitting the mandatory output directory from `run` exits `2`:

```
uv run skrisk run examples/models/riverbend_coffee.yaml
```

```
Error: An explicit --output/--output-dir directory is required.
```

Print or export the JSON Schema:

```
uv run skrisk schema --json | python -m json.tool > /dev/null
uv run skrisk schema --output /tmp/riverbend-model-v1.schema.json
```

Scaffold a starter model with `skrisk init /tmp/scratch.yaml`; inspect the distribution registry with `skrisk list-distributions --json`; render the DAG with `skrisk graph examples/models/riverbend_coffee.yaml --format mermaid` or `--json`.

### Run and inspect CLI artifacts

```
uv run skrisk run examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-cli-run --seed 42 --nsim 256 \
  --sampler latin_hypercube --json
```

Summary of the returned payload:

```
{
  "status": "ok",
  "model_hash": "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7",
  "result_checksum": "3e7f0a1fa4910516fd0d9812b4c9f6a6d414ffa9bdc5a2eb693b9f7693a650a1",
  "seed": 42,
  "nsim": 256,
  "sampling_method": "latin_hypercube",
  "outputs": ["lost_sales_cups", "spoilage_cups", "is_profitable", "monthly_profit", "total_profit"],
  "manifest": "/tmp/riverbend-cli-run/manifest.json",
  "results": "/tmp/riverbend-cli-run/results.json",
  "summary": "/tmp/riverbend-cli-run/summary.csv",
  "samples": "/tmp/riverbend-cli-run/samples.csv"
}
```

The output directory also contains `all_samples.csv` in this release. The CLI run checksum matches `model.run(seed=42, nsim=256, sampling="latin_hypercube").result_checksum` exactly. The other analytics commands from earlier chapters remain available on the final model:

```
uv run skrisk graph examples/models/riverbend_coffee.yaml --json
uv run skrisk fit examples/tutorials/coffee_cart/data/riverbend_demand_train_2024.csv \
  --column normalized_cups --candidates normal,weibull,gamma --json
uv run skrisk sensitivity examples/models/riverbend_coffee.yaml \
  --node total_profit --method local --json
uv run skrisk scenarios examples/models/riverbend_coffee.yaml \
  --seed 42 --nsim 4096 --json
uv run skrisk replay /tmp/riverbend-cli-run/manifest.json \
  --model examples/models/riverbend_coffee.yaml --json
```

Pass `--model` whenever the output directory is outside the repository (or otherwise cannot resolve the manifest's relative model path); a manifest exported as a reproducibility package resolves its included `../model/model.yaml` automatically.

The `replay` command is covered in detail in chapter 14; the key automation discipline is the same across all commands: explicit output paths, strict JSON on stdout with `--json`, readable errors and stable exit codes.

## Build it in the Workbench

### Open the final reference model from the template gallery

1. Start the Workbench with `uv sync --extra ui` and `uv run skrisk ui`.
2. On the **Model** page, scroll to **Reference templates**. The gallery is populated from `examples/models/`; the Riverbend Coffee card appears last with category **Flagship tutorial**, key `riverbend_coffee`, tags `tutorial`, `coffee`, `correlations`, `calibration`, `scenarios`, `31    nodes`, `5 output(s)` and `nsim 4096`.
3. You can click **Open project** to save a workspace copy under `projects/riverbend_coffee.yaml`, or **Use template** to load an unsaved draft. For exact comparison, use **Open model** with `examples/models/riverbend_coffee.yaml`.

![Workbench template gallery showing the Riverbend Coffee flagship tutorial card with 31 nodes and five outputs](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-template-gallery-step-11.png>)

*Figure 11.3 — The template gallery auto-discovers `examples/models/riverbend_coffee.yaml`. The Riverbend Coffee card shows the final consolidated model's category, tags, 31 nodes, five outputs and `nsim=4096`.*

### Verify and run the final model

1. In **Model path**, enter `examples/models/riverbend_coffee.yaml` and click **Open model**. The status changes to **Valid model**, and the **DAG preview** shows `31 nodes · 35 edges · 0 error(s) · 0 warning(s)`.
2. The metadata and report settings are preserved in the editor; **Save model** writes a workspace copy, **Export YAML** downloads canonical YAML.
3. On the **Run** page, use the same model path, output directory `runs/final`, seed `42`, simulations `4096`, sampler `Latin Hypercube`, chunk size `256` and click **Run simulation**. The saved run's **Model hash** and **Result checksum** match the Python/CLI values.

![Workbench Model page with final Riverbend Coffee model loaded showing valid 31-node DAG preview and Download DAG actions](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-final-model-step-11.png>)

*Figure 11.4 — The final consolidated YAML opens in the Workbench with a valid 31-node, 35-edge DAG preview and the same model hash as the Python and CLI paths.*

> [!NOTE]
>
> **Workbench path and hybrid boundaries**
>
> The Workbench directly opens, edits, validates, saves and runs the final portable YAML and exposes it in the template gallery. The Model workspace **Model settings** edits default `seed`, `nsim` and `sampling` (`G1`), the metadata editor edits `organization`, `prepared_for` and `units` (`G4`), and the **Scenario editor** creates/edits/deletes declared scenarios (`G2`); the Run page includes **Workers** (`G12`). Remaining capabilities are intentionally hybrid: schema inspection and migration helpers are CLI/Python-only (`G14`); Excel/Parquet data paths are Python/CLI (`G9`); and external input-file/lockfile settings are YAML/CLI (`G15`). Use the CLI or Python commands above for those workflows; never hand-edit the saved YAML's metadata/report sections expecting the Workbench to regenerate Python constants.

## Run it and interpret the result

The final model gives the same simulated distribution as chapters 7-10:

| Metric | Value | Why it matters |
| --- | ---: | --- |
| Nodes / edges | 31 / 35 | Same graph; metadata/report settings are outside the graph |
| Model hash | `1aa852e4...ba7` | Canonical portable identity; changed by metadata/report settings |
| Result checksum (seed 42, LHS, `nsim=4096`) | `ea12d60f...27fb` | Deterministic simulation identity; unchanged from chapter 10 |
| Expected total profit | 2,060.41 USD | Same simulated distribution |
| P(total profit \> 0) | 93.3% | Same risk result |
| CSV export files | `samples.csv`, `summary.csv`, `risk_metrics.csv`, `metadata.json` | Tidy tabular handover |
| XLSX / Parquet capability | Optional extras, checked with explicit skip lines | Core install remains runnable |

### Interpretation checklist

- Confirm `validate` reports `valid: true`, 0 errors, 0 warnings and that the model hash matches both the Python reference and gallery/checkpoint YAML.
- Check JSON CLI runs return exit `0`, invalid model returns exit `1` with structured issues, and missing required flags return exit `2`.
- Keep model hash and result checksum roles distinct; changing metadata or report settings changes the model hash but not the simulation result.
- Inspect `--json` payload keys and files explicitly; do not parse Rich tables in automation.
- Confirm optional extras are either exercised or reported as skipped with the exact install command.
- Treat YAML as untrusted input: validate/safe-load before running and never store secrets in metadata, seeds or filenames.

> [!WARNING]
>
> **Pitfall: editing generated copies or treating hashes as interchangeable**
>
> The gallery YAML, checkpoint YAML and Python builder are one definition in three representations. Hand-editing only one copy creates drift that `reference_model.py --check` and tests will catch. Also remember that a model hash is not a result checksum: two different portable YAML files with the same simulation arithmetic still have different model hashes if their metadata or report settings differ, while their result checksum can be identical. Compare the right identity for the question you are answering.

## Checkpoint

**Python checkpoint**: [`step-11-yaml-cli.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.py>)  
**Portable YAML checkpoint**: [`step-11-yaml-cli.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml>)  
**Final reference definition and gallery copy**: [`reference_model.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reference_model.py>) · [`examples/models/riverbend_coffee.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/riverbend_coffee.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli-diff.txt>)  
**Workbench**: [template gallery](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-template-gallery-step-11.png>) · [final model DAG preview](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-final-model-step-11.png>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 31 / 35 |
| Gallery / checkpoint YAML | byte-identical to Python `dumps_model` |
| Final model hash | `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7` |
| Result checksum (`seed=42`, LHS, `nsim=4096`) | `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |
| CLI validate / invalid / usage | exit `0` / `1` / `2` |
| CLI run (`nsim=256`) checksum | `3e7f0a1fa4910516fd0d9812b4c9f6a6d414ffa9bdc5a2eb693b9f7693a650a1` |
| Source CSV rows / file hash | 626 / `8f7b9355...cc94c` |
| CSV export files | `metadata.json`, `risk_metrics.csv`, `samples.csv`, `summary.csv` |
| Optional extras | XLSX 626 rows and Parquet 4 files when extras installed; explicit skip otherwise |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. Result checksums are recorded on the Linux reference environment; vectorized floating-point results can differ in last bits across operating systems or math libraries. Compare Python and YAML checkpoints and repeated runs on your own platform, and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/reference_model.py --check
uv run python examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.py
uv run skrisk validate examples/models/riverbend_coffee.yaml --json
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml --compact
uv run python scripts/generate_tutorial_dags.py --check
```

## Common pitfalls

Common misinterpretations and recovery:

- **Using the wrong output directory.** `skrisk run`, `report`, `export` and `fit` require explicit outputs; omitting them is a usage error (exit `2`). Point them at `/tmp/...` or a workspace directory and keep the working tree clean.
- **Parsing Rich tables in automation.** Add `--json` and parse stdout as strict JSON; progress and banners are suppressed. Error payloads still use exit code `1`.
- **Editing YAML outside the schema.** Unknown keys, typo'd node fields and unsupported `format_version` values are rejected with path-level issues. Fix the schema issue; do not disable validation.
- **Unsafe YAML.** `!!python/object/...` and duplicate keys are rejected by design. Do not try to make models executable; use registered operations and distributions instead.
- **Confusing metadata hash changes with simulation changes.** Adding a citation changes the canonical model hash; it should not change the result checksum. Check both explicitly.
- **Forgetting optional extras.** XLSX/Parquet errors name the missing extra; install with `uv sync --extra excel` / `uv sync --extra parquet` or use the CSV path. In CI/base environments the checkpoint prints explicit skip lines rather than failing.
- **Comparing cross-platform result checksums as if they were portable.** Floating-point last bits can vary; compare same-platform Python vs YAML and repeated runs, and use model hashes for portable identity.
- **Copying final model YAML into another project with stale metadata.** Regenerate from `reference_model.py` or use `reference_model.py --check` to detect drift.

## Exercises and further reading

1. **Add a scenario in a copy.** Copy `examples/models/riverbend_coffee.yaml` to `/tmp/riverbend-edit.yaml`, add a `festival_low_quote_rainy` scenario combining a 3,800 USD quote with `rainy_days.p=0.32`, validate and run via CLI. Compare its model hash/result checksum with the committed model.
2. **Exercise JSON automation.** Run `skrisk validate --json`, `skrisk run    --json` and `skrisk graph --json` in a shell pipeline; parse `status`, `model_hash`, `result_checksum` and `node_count`. What happens when the model file is missing? Confirm exit code `1`.
3. **Use an Excel workbook.** With `uv sync --extra excel`, write a small workbook from `riverbend_sales.csv`, load it with `load_excel` selecting a worksheet, and fit a demand candidate with `skrisk fit` from the XLSX path. What error do you get before installing the extra?
4. **Inspect schema internals.** Print `model_schema()["$defs"]["report"]`. Which fields can a model carry, and which render options still need to be passed to `render_report`? Explain the boundary.
5. **Check the Workbench template copy.** Open the Riverbend card via **Open project**, save it under `projects/`, and verify its model hash matches `examples/models/riverbend_coffee.yaml` even though the path changed.

Further reading:

- [Portable model files and JSON Schema](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>)
- [Command-line interface guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>)
- [Data import and result export](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>)
- [Fitting how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>)
- [API reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>)
- [Next chapter: Visualization and result exports](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/12-visualization.html>)
