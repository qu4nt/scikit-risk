# Appendix D: CLI cookbook

## What you will build

This lab is a task-oriented cookbook for the `skrisk` command-line interface. You will initialize and validate models, render and diff DAGs, run simulations with explicit artifact directories, replay manifests, run sensitivity, fitting and scenario comparisons, print JSON Schema, export a reproducible package and render a bounded HTML report when Quarto is available. Every recipe works with `uv run skrisk` or `uv run python -m skrisk`, emits strict JSON with `--json`, uses documented exit codes and writes only to explicit output paths. The companion checkpoint is [`lab-04-cli-cookbook.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-04-cli-cookbook.py>).

## Learning goals

By the end of this lab you will be able to:

- look up and combine every CLI command and its important options;
- interpret exit codes `0`, `1` and `2` and parse structured JSON successes and errors in scripts and CI;
- predict which artifacts each command writes and why an explicit `--output` path is required;
- run reproducible simulations and verify them with `replay`;
- automate sensitivity, fitting, scenarios, schema and package workflows; and
- recognize external-tool requirements (Quarto/Typst and optional extras) and the Python service layer behind the CLI.

## Theory in context

The CLI is a thin presentation layer over the same public services used by Python code: `skrisk.services` functions (for example `run_model_file`, `run_sensitivity_analysis`, `run_fit`, `run_scenario_comparison`, `run_report`, `render_model_graph_file` and `validate_model_path`) own model loading, validation, simulation, analytics, artifacts and output writing, while `skrisk.cli` parses options, selects human Rich or strict JSON output and maps failures to exit codes. Keeping this separation means a CLI run and a Python call produce the same model hash, result checksum, manifests and tables; the [public API guide](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>) lists the shared services and the [Monte Carlo theory page](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) and [deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>) explain why fixed seeds, samplers and chunk settings reproduce results. `replay` verifies the [manifest and result checksum contract](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>), and report/export commands stage external tools such as Quarto in temporary directories so explicit output paths remain the only write boundary.

## Command map and conventions

| Command | Purpose | Key options / aliases | Main artifacts or output |
| --- | --- | --- | --- |
| `ui` | Launch the optional local-first NiceGUI Workbench | `--host`, `--port`, `--allow-remote`, `--workspace`, `--show/--no-show`, `--reload/--no-reload`, `--native/--no-native`, `--window-size` | Local server or native window (requires `ui` extra) |
| `mcp` | Serve a workspace to AI clients over stdio ([guide](<https://qu4nt.github.io/scikit-risk/dev/guides/mcp.html>)) | `--workspace`, `--max-nsim` | MCP protocol on stdin/stdout (requires `mcp` extra) |
| `init` | Scaffold a valid starter model YAML | `PATH` or `--output/-o`, `--name`, `--title`, `--force/--overwrite/-f`, `--json` | Model YAML, refused overwrite unless `--force` |
| `validate` | Validate YAML with the safe loader/schema/model rules | `PATH`, `--json` | Validation report; exit `1` on invalid |
| `graph` | Render or diff the model DAG | `MODEL`/`--model`, `--format`, `--output/-o`, `--diff-from`, `--title`, `--theme`, `--show-params/--no-params`, `--compact/--expand`, `--json` | Terminal/ASCII/Mermaid stdout; explicit SVG/PNG file |
| `list-distributions` | List registered distributions | `--json` | Table or JSON catalog |
| `run` | Load, validate and simulate a model | `MODEL`/`--model`, `--output/-o` (required), `--seed`, `--nsim`, `--sampler/--sampling`, `--manifest`, `--chunk-size`, `--workers`, `--progress/--no-progress`, `--json` | `manifest.json`, `results.json`, `summary.csv`, `samples.csv`, `all_samples.csv` |
| `sensitivity` | Local, tornado or global Sobol sensitivity | `--output-node`/`--node`/`--target`, `--method local\|tornado\|sobol`, `--factors`, `--include-intermediate`, `--seed`, `--nsim`, `--sampler`, `--output`, `--csv`, `--json` | Table, `sensitivity.json`, `sensitivity.csv` |
| `fit` | Fit candidate distributions to sample data | `DATA`/`--data`, `--column`, `--candidates`, `--method mle\|moments`, `--seed`, `--n-mc-samples`, `--fixed-parameters`, `--header/--no-header`, `--delimiter`, `--output`, `--csv`, `--json` | Ranked fit table, `fit.json`, `fit.csv` |
| `scenarios` | Compare declared or external scenarios | `MODEL`/`--model`, `--scenarios`, `--seed`, `--nsim`, `--sampler`, `--chunk-size`, `--workers`, `--output`, `--manifest`, `--csv`, `--json` | `scenarios.json`, `scenarios.csv`, scenario `manifest.json` |
| `compare` | Hidden alias of `scenarios` (kept for automation compatibility) | same options as `scenarios` | Same as `scenarios` |
| `schema` | Print or write the versioned JSON Schema | `--version`, `--output/-o`, `--compact`, `--json` | JSON Schema text/file |
| `replay` | Re-execute a manifest and verify hashes/checksums | `MANIFEST`, `--model`, `--strict-environment`, `--no-verify`, `--json` | Verification report; exit `1` on mismatch |
| `report` | Run a model or load a report bundle and render with Quarto | `MODEL`/`--model` or `--bundle`, `--output/-o` (required), `--format/--formats`, `--template`, `--report-template`, `--brand`, `--csl`, `--execute/--no-execute`, `--audience`, `--sections`, `--outputs`, `--stoplight-*`, `--keep-source`, `--overwrite/--no-overwrite`, `--quarto`, `--timeout`, `--json` | `report.json`, `manifest.json`, `references.bib`, `figures/`, rendered HTML/PDF/DOCX |
| `export` | Export a reproducibility package archive | `MODEL`/`--model`, `--output/-o` (required), `--format/--formats`, `--archive-format`, `--report-format`, `--template`, `--brand`, `--seed`, `--nsim`, `--sampler`, `--chunk-size`, `--workers`, `--report/--no-report`, `--sensitivity/--no-sensitivity`, `--figures/--no-figures`, `--model-dag/--no-model-dag`, `--samples/--no-samples`, `--input-file`, `--input-files/--no-input-files`, `--max-input-file-bytes`, `--lockfile`, `--overwrite`, `--quarto`, `--timeout`, `--json` | `.zip`, `.tar` or `.tar.gz` package plus package manifest/checksums |

Global options include `--help`/`-h` and `--version`. Every command supports `--json` where meaningful; human mode prints Rich tables/progress (progress on stderr), while `--json` writes only strict JSON to stdout for scripting.

### Exit codes and error payloads

| Code | Meaning |
| ---: | --- |
| `0` | Success. |
| `1` | Model validation, simulation, replay, schema or filesystem error. |
| `2` | Usage error: missing/invalid required option, unknown command, conflicting arguments. |

With `--json`, errors are emitted as a JSON object with `status: "error"`, `error` and optional `issues` (each with `code`, `message`, `node`, `path`, `severity`). Missing required outputs (for example `run model.yaml` without `--output`, or `report model.yaml` without `--output`) are usage errors with exit code `2`. Invalid models return exit code `1` from `validate`, with the same node/path diagnostics as `skrisk.services.validate_model_path`.

## Cookbook recipes

### 1\. Inspect commands and distributions

```
uv run skrisk --help
uv run skrisk --version
uv run skrisk list-distributions
uv run skrisk list-distributions --json
```

The JSON catalog contains `status`, `count` and `distributions`; each entry has `name`, `kind`, `description`, `parameters` (`name`, `required`, `default`), `parameter_names` and `supports_truncation`. The [distribution zoo lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/distribution-lab.html>) explains all 17 families.

### 2\. Initialize and validate a model

```
uv run skrisk init out/pricing.yaml --name pricing --title "Pricing model"
uv run skrisk init out/pricing.yaml --force --title "Pricing model v2"
uv run skrisk validate out/pricing.yaml
uv run skrisk validate out/pricing.yaml --json
```

`init` writes a valid starter YAML and refuses to overwrite an existing file unless `--force`/`--overwrite` is passed. The JSON success payload contains `status`, `path`, `model_hash`, `format_version` and `created`. `validate` returns exit code `0` for valid models and `1` for invalid/unreadable models; its JSON output includes `status`, `valid`, `path`, `error_count`, `warning_count`, `errors`, `warnings` and `issues`.

Create a deliberately invalid model to test automation:

```
cat > out/invalid.yaml <<'EOF'
format_version: 1
distributions:
  cost:
    type: normal
    parameters: {mu: 0, sigma: -1}
outputs:
  profit: {expression: cost * 2}
EOF
uv run skrisk validate out/invalid.yaml --json
```

### 3\. Render and diff the model DAG

```
# Friendly Unicode terminal DAG (no files written)
uv run skrisk graph out/pricing.yaml

# Machine-readable metadata/diff payload
uv run skrisk graph out/pricing.yaml --json
uv run skrisk graph out/pricing.yaml --diff-from out/previous.yaml --json

# Explicit file outputs
uv run skrisk graph out/pricing.yaml --format mermaid --output out/dag.mmd
uv run skrisk graph out/pricing.yaml --format svg --output out/dag.svg \
  --theme brand --no-params --compact
uv run skrisk graph out/pricing.yaml --format png --output out/dag.png
```

`--format` accepts `unicode`, `ascii`, `mermaid`, `svg` and `png` (aliases `text`, `terminal`, `mmd` are accepted); if `--format` is omitted, the suffix of `--output` selects the format. Text formats stream to stdout when `--output` is omitted, and no files are written without an explicit `--output`. PNG output requires `--output` (exit code `2` otherwise). `--diff-from` annotates added, removed, changed and unchanged nodes/edges and returns a structured `diff` object with `--json`.

### 4\. Run and inspect artifacts

```
uv run skrisk run out/pricing.yaml \
  --output out/run \
  --seed 42 \
  --nsim 2000 \
  --sampler latin_hypercube \
  --chunk-size 500 \
  --workers 2 \
  --json
```

`--output/-o` (alias `--output-dir`) is mandatory. The command writes `manifest.json` (or `--manifest PATH`), `results.json`, `summary.csv`, `samples.csv` and `all_samples.csv` inside that directory. The JSON completion payload includes `status`, `output_dir`, artifact paths, `seed`, `nsim`, `sampling_method`, `model_hash`, `result_checksum` and output node names. The result checksum matches the Python API for the same seed, `nsim`, sampler and chunk size; see [sampling and chunking](<https://qu4nt.github.io/scikit-risk/dev/guides/parallel-execution.html>) and [reproducibility](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>).

### 5\. Verify a run by replaying its manifest

```
uv run skrisk replay out/run/manifest.json
uv run skrisk replay out/run/manifest.json --json
uv run skrisk replay out/run/manifest.json --strict-environment --json
```

`replay` re-executes the recorded seed, simulation count, sampler and chunking settings, then verifies the model hash and per-node/overall result checksums. With `--json` the success payload includes `verified`, expected/actual model hashes and checksums, node checksum comparisons, environment diagnostics and warnings. A mismatch exits with code `1`. Use `--strict-environment` when Python/platform/package/lockfile differences must also fail the run; the [reproducibility how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reproducibility.html>) explains the manifest contract. Scenario comparison manifests are not single-run manifests: replay an individual scenario manifest or use the scenario manifest for record keeping.

### 6\. Analyze sensitivity

```
# Local Spearman/Pearson/SRC/variance-contribution sensitivity
uv run skrisk sensitivity out/pricing.yaml --method local \
  --output out/sensitivity --seed 42 --nsim 2000 --json

# Quantile tornado data
uv run skrisk sensitivity out/pricing.yaml --method tornado \
  --seed 42 --nsim 2000 --json

# Global Saltelli/Jansen Sobol indices with an explicit Sobol design
uv run skrisk sensitivity out/pricing.yaml --method sobol \
  --nsim 256 --seed 42 --sampler sobol --output out/sobol --json

# Select factors and write an explicit CSV table
uv run skrisk sensitivity out/pricing.yaml --factors demand,cost \
  --include-intermediate --csv out/sensitivity.csv --json
```

`--output` writes `sensitivity.json` and `sensitivity.csv`; `--csv PATH` writes the table to an explicit file; `--output-node` defaults to the single model output. Local/tornado analysis uses the model sampler by default; Sobol uses `sobol` by default. See the [sensitivity tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/sensitivity.html>) and [global Sobol details](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>).

### 7\. Fit distributions to data

```
uv run skrisk fit data/samples.csv --column value \
  --candidates normal,uniform,lognormal --method mle \
  --seed 42 --n-mc-samples 199 --output out/fit --json

uv run skrisk fit data/samples.tsv --delimiter $'\t' --no-header \
  --method moments --csv out/fit.csv
```

`fit` reads CSV, TSV or JSON files, supports column selection, candidate names, `mle`/`moments` estimation, deterministic Anderson-Darling Monte Carlo samples, fixed parameters as a JSON object and optional header/delimiter settings. `--output DIR` writes `fit.json` and `fit.csv`; the JSON payload includes `n_observations`, `column`, `best`, ranked `results` and `warnings`. The [fitting how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>) explains the statistics and [calibration](<https://qu4nt.github.io/scikit-risk/dev/guides/calibration.html>) covers backtesting.

### 8\. Compare scenarios

```
uv run skrisk scenarios out/pricing.yaml \
  --output out/scenarios --seed 42 --nsim 1000 --json

uv run skrisk scenarios out/pricing.yaml \
  --scenarios out/scenarios.yaml --output out/scenarios-external --json

# Kept hidden alias:
uv run compare out/pricing.yaml --json
```

Scenarios come from the model's declared `scenarios` section unless `--scenarios PATH` supplies external JSON/YAML definitions. `--output DIR` writes `scenarios.json`, `scenarios.csv` and a scenario `manifest.json`; `--manifest` and `--csv` accept explicit paths. The payload includes `scenario_names`, `weights`, `normalized_weights`, `scenarios`, `summary`, per-scenario `runs` (each with its result checksum and manifest) and files. Weights are normalized to sum to one. See the [scenarios tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/scenarios.html>) and [scenarios guide](<https://qu4nt.github.io/scikit-risk/dev/guides/scenarios.html>).

### 9\. Inspect the JSON Schema

```
uv run skrisk schema --json > out/schema.json
uv run skrisk schema --compact --output out/schema.json
uv run skrisk schema --version 1 --output out/model-v1.schema.json
```

`schema` prints the generated JSON Schema (or writes it with `--output`); `--json` is accepted for scripting symmetry. `--version` selects a supported model format version. The portable format and migrations are documented in the [portable model files guide](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>).

### 10\. Render a report (bounded by Quarto availability)

```
uv run skrisk report out/pricing.yaml \
  --output out/report --format html --seed 42 --nsim 1000 \
  --audience consulting --json
```

`--output/-o` is required; formats are `html` (default), `pdf`, `docx` or `all` (comma-separated lists are accepted). Reports require the external Quarto CLI (and Typst or a LaTeX engine for PDF); missing tools return actionable errors with exit code `1`. `--template DIR`, `--report-template report|academic`, `--brand FILE`, `--csl FILE`, `--audience`, `--sections`, `--outputs`, `--stoplight-thresholds` and opt-in `--execute` configure the versioned report bundle; default rendering never executes code. The report command stages Quarto in a temporary directory and writes only inside `--output`. The appendix checkpoint tests the report usage guard always and renders an HTML report only when `find_quarto()` finds Quarto; otherwise it prints explicit skip guidance. See [reports how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reports.html>), [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>) and the [reporting chapter](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/13-reporting.html>).

### 11\. Export and verify a reproducibility package

```
# Quarto-free package (useful in CI and containers without Quarto)
uv run skrisk export out/pricing.yaml --output out/package.zip \
  --seed 42 --nsim 1000 --no-report --json

# Full package with an HTML report
uv run skrisk export out/pricing.yaml --output out/package.zip \
  --seed 42 --nsim 1000 --format html --overwrite --json
```

`--output/-o` is required and may be an archive path (`.zip`, `.tar`, `.tar.gz`) or a directory. The package includes `model/model.yaml`, a run manifest, environment snapshot/requirements, input-data hashes/copies, result tables/samples, README/citations and SHA-256 checksums; `--no-report` skips Quarto entirely, `--no-samples`, `--no-sensitivity`, `--no-figures`, `--no-model-dag`, `--no-input-files`, `--max-input-file-bytes`, `--lockfile` and `--input-file` bound the archive contents. The appendix checkpoint runs a Quarto-free export and verifies the archive with `verify_reproducibility_package()` (the CLI equivalent check is the package manifest and `checksums.sha256`). See the [reproducibility how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reproducibility.html>), [reproducibility guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>) and [chapter 14](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/14-reproducibility.html>).

### 12\. Launch the Workbench (optional UI extra)

```
uv sync --extra ui
uv run skrisk ui --workspace .
uv run skrisk ui --native --window-size 1280x800
```

`ui` binds to `127.0.0.1` with no authentication by default; remote binding requires `--allow-remote` and prints a security warning. The [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) documents workspace confinement, accessibility and native-window launch. The CLI cookbook does not launch a server in automated tests; the [parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) and [chapter 15](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/15-workbench-walkthrough.html>) cover the graphical workflow.

### 13\. Script the JSON output

```
import json
import subprocess
import sys

completed = subprocess.run(
    [
        sys.executable,
        "-m",
        "skrisk",
        "run",
        "examples/models/riverbend_coffee.yaml",
        "--output",
        "out/riverbend",
        "--seed",
        "42",
        "--nsim",
        "2000",
        "--json",
    ],
    capture_output=True,
    text=True,
    check=False,
)
if completed.returncode != 0:
    payload = json.loads(completed.stdout)
    raise SystemExit(f"run failed: {payload['error']} (exit {completed.returncode})")
payload = json.loads(completed.stdout)
print(payload["result_checksum"])
```

Use `--json` for machine-readable success/error payloads and check the process exit code (`0`, `1` or `2`). In Python scripts that need the same behavior without Rich output, call the shared service functions in `skrisk.services` documented in the [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) (for example `run_model_file`, `run_sensitivity_analysis`, `run_fit`, `run_scenario_comparison`, `run_report`, `render_model_graph_file`). See the [CLI and output tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/cli-ui.html>) and the user [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>).

## Build it in the Workbench

Most CLI operations have a direct Workbench counterpart: initialize/open and validate YAML, inspect the DAG preview and downloads, run simulations with progress/cancel/workers, reopen saved runs, analyze the dashboard, compare declared scenarios, export a report and create a reproducibility package. Advanced CLI-only features include Sobol/sweeps, schema/migration helpers, strict replay verification, package extraction/verification and advanced report and export flags; the [parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) records each as a hybrid bridge with the exact CLI/Python handoff and expected result. The [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) documents all current controls.

## Run it and interpret the result

```
uv run python examples/tutorials/appendices/checkpoints/lab-04-cli-cookbook.py
```

Expected tokens:

```
CLI list-distributions: 17 built-ins
CLI init/validate/exit-code checks: True
CLI run checksum matches Python: True
CLI replay verified: True
CLI graph Mermaid/SVG/PNG and diff: True
CLI sensitivity artifacts: True
CLI fit ranking artifacts: True
CLI scenarios and compare alias: True
CLI schema JSON match: True
CLI export package verified: True
skrisk report HTML: rendered
CLI cookbook lab OK
```

When Quarto is not installed, the report line is `skrisk report HTML: skipped (Quarto unavailable)` instead; the report usage guard (missing `--output` returning exit code `2`) is always asserted. The checkpoint runs all commands in a temporary workspace, captures their real output streams and exit codes through `skrisk.cli.main`, keeps the current working directory empty, and removes its temporary artifacts.

## Checkpoint

Compare your work with [`lab-04-cli-cookbook.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-04-cli-cookbook.py>) and run:

```
uv run python examples/tutorials/appendices/checkpoints/lab-04-cli-cookbook.py
```

The checkpoint drives the real CLI parser/dispatch through `skrisk.cli.main` in a temporary workspace, asserts JSON payloads and exit codes, compares the CLI run checksum with the Python API, verifies replay, graph exports, sensitivity/fit/scenario artifacts, schema output, a verified export package and a bounded HTML report when Quarto is available. It leaves the current working directory empty and cleans its temporary files. The reproducible simulation and convergence theory behind the artifacts is documented in [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) and [convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>).

## Common pitfalls

- **Omitting explicit output paths.** `run`, `report`, `export`, and every `--output` artifact directory require an explicit path; no command writes results implicitly to the working directory.
- **Treating exit code `2` as a model error.** Missing options/unknown commands are usage errors; fix the command line. Exit code `1` indicates invalid models, failed simulations, replay mismatch or I/O/external-tool failure.
- **Parsing Rich output.** Use `--json` in scripts; human mode prints Rich tables and progress (progress to stderr) that are meant for terminals.
- **Assuming `compare` is documented as a primary command.** It is a hidden alias of `scenarios` retained for compatibility; prefer `scenarios`.
- **Forgetting external tools.** `report` needs Quarto (and Typst/LaTeX for PDF); `export` needs Quarto only when a report is requested. Use `--no-report` for a Quarto-free reproducibility package.
- **Replaying a scenario manifest as a single run.** Scenario manifests store per-scenario manifests under `runs`; replay one of them or the individual run manifest.
- **Using `--strict-environment` casually.** It fails on Python, platform, package or lockfile differences; use it for pinned-environment verification.
- **Assuming CLI `fit` is the same as the Workbench upload wizard.** Both use the shared fitting API, but CLI data formats and Workbench uploads differ; the [parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) explains the boundaries.
- **Expecting the CLI to launch the UI without the extra.** `skrisk ui` requires `uv sync --extra ui` (or the equivalent optional dependency).

## Exercises and further reading

1. **Build a model and verify a manifest end to end.** Use `skrisk init`, edit a YAML model with a truncated distribution and a formula, run `skrisk run ... --json`, then run `skrisk replay ... --json` and confirm `verified` is true.
2. **Diff a DAG change.** Copy a model YAML, add an input and change an output formula, render `skrisk graph new.yaml --diff-from old.yaml --json`, and report the added/changed node and edge lists.
3. **Compare declared and external scenarios.** Add declared scenarios to a model and also write an external scenarios YAML; run both `skrisk scenarios` forms and compare the `summary` records and `normalized_weights`.
4. **Automate fitting and sensitivity.** Run `skrisk fit` with explicit candidates, then `skrisk sensitivity --method local` and `--method sobol` with small `nsim`, parse their JSON payloads and assert that the best fit and ranked sensitivity factors are present.
5. **Export and verify a package.** Export a model with `--no-report`, verify it with `verify_reproducibility_package()`, and list the archive members that document model provenance, environment and checksums.
6. **Test usage errors.** Run `skrisk run model.yaml` without `--output` and an unknown command; confirm both return exit code `2` and print readable errors.

Further reading:

- [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>), [CLI and output tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/cli-ui.html>) and [CLI chapter 11](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/11-yaml-cli.html>)
- [Portable model files](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>), [data import/export](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>) and [model DAG guide](<https://qu4nt.github.io/scikit-risk/dev/guides/model-dag.html>)
- [Reports how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reports.html>), [reports chapter](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/13-reporting.html>) and [reproducibility chapter](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/14-reproducibility.html>)
- [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) and [Workbench walkthrough chapter](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/15-workbench-walkthrough.html>)
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>) (`skrisk.cli`, `skrisk.services`) and [capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>)
- [Extensions lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>) and [RiskProject migration lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/riskproject-migration-lab.html>)
