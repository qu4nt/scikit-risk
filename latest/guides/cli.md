# Command-line interface

The `skrisk` CLI is built with [Typer](<https://typer.tiangolo.com/>) and [Rich](<https://rich.readthedocs.io/>). It is installed by the package's `[project.scripts]` entry point and works as a console command or through `python -m skrisk`:

```
uv run skrisk --help
uv run skrisk --version
uv run skrisk init model.yaml
uv run skrisk validate model.yaml
uv run skrisk graph model.yaml
uv run skrisk graph model.yaml --format svg --output graph.svg --theme brand
uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml
uv run skrisk run model.yaml --output results/run --seed 42 --nsim 2000
uv run skrisk list-distributions
uv run skrisk schema --compact
uv run skrisk sensitivity model.yaml --output results/sensitivity
uv run skrisk fit historical.csv --column value --output results/fit
uv run skrisk scenarios model.yaml --output results/scenarios
uv run skrisk report examples/models/miller.yaml --output results/report --format html,pdf,docx
uv run skrisk export examples/models/miller.yaml --output dist/miller-reproducibility.zip --seed 42 --nsim 2000
uv run skrisk replay results/run/manifest.json
uv run skrisk ui   # after: uv sync --extra ui
```

The analytics commands (`sensitivity`, `fit`, `scenarios`, `report`, `export`) reuse the Python API implementations through `skrisk.services` and support the same consistent flags (`--seed`, `--nsim`, `--sampler`, `--output`, `--json`). For complete recipes, JSON payload examples, exit-code assertions and a runnable checkpoint, see the [CLI cookbook appendix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>).

Every command supports `--json` where meaningful for scripts, CI and consulting pipelines. JSON mode writes strict JSON to stdout and suppresses Rich progress/banners so stdout stays parseable. Human mode uses Rich tables, colour and progress on interactive terminals (progress is written to stderr).

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | Model validation, simulation, replay or filesystem error. Readable diagnostics are printed to stderr in human mode or returned as JSON error payloads with `--json`. |
| `2` | Command-line usage error (missing required arguments/options, invalid integer option values, unknown command). |

The engine remains free of printing: progress is passed into `Model.run` as a callback and all rendering is handled by the CLI layer.

## Commands

### `skrisk graph`

Render a model DAG to the terminal or write export assets without requiring Graphviz:

```
# Friendly Unicode terminal DAG (default)
uv run skrisk graph examples/models/miller.yaml

# Explicit formats and output paths
uv run skrisk graph examples/models/miller.yaml --format mermaid --output graph.mmd
uv run skrisk graph examples/models/miller.yaml --format svg --output graph.svg --theme brand
uv run skrisk graph examples/models/miller.yaml --format png --output graph.png --no-params --compact

# Compare consecutive checkpoints and show exact changes
uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml --json
uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml \
  --format svg --output dag-step-02-diff.svg
```

Options: `MODEL` or `--model PATH`; `--format` `unicode|ascii|mermaid|svg|png` (aliases `text`/`terminal`/`mmd` accepted; default `unicode`, or inferred from the `--output` suffix when `--format` is omitted); `--output/-o PATH` writing an explicit file; `--diff-from PREVIOUS.yaml`; `--title`; `--theme light|dark|brand` (default `light`); `--show-params/--no-params` (default show); `--compact/--expand` (default expand); `--json`.

Text formats stream to stdout when `--output` is omitted; no files are written without an explicit `--output` path. `--format png` requires `--output` (usage exit code `2` when omitted). Output formats:

- `unicode`/`ascii` — friendly DAG view with legend, layers, node summaries, rowwise/output/validation badges and edge list;
- `mermaid` — deterministic Mermaid `flowchart LR` with per-kind shapes/classes;
- `svg` — accessible standalone vector diagram with theme/print styling, escaping, title/desc and legend;
- `png` — Matplotlib raster output matching the same layout/visual language.

`--diff-from` annotates every node and edge as added, removed, changed or unchanged (removed nodes/edges are kept as highlighted ghost elements), adds a diff legend and prints a readable change summary with changed field names and edge label changes. Invalid/missing model files and invalid formats/themes return exit code `1` with actionable validation diagnostics (or `--json` error payloads). `--json` returns `status`, `model`, `diff_from`, `format`, `theme`, `title`, `output`, `written`, node/edge/error/warning/cycle/valid counts, `outputs`, `nodes`, `edges`, `layout`, `diff` and the complete `graph` payload.

### `skrisk init`

Scaffold a valid starter YAML model using the same portable schema and `dump_model` serializer as the Python API:

```
uv run skrisk init model.yaml
uv run skrisk init --output pricing.yaml --name pricing --title "Pricing model"
uv run skrisk init model.yaml --force
uv run skrisk init pricing.yaml --json
```

Options: `PATH` or `--output/-o` (default `model.yaml`), `--name`, `--title`, `--force/-f` and `--json`. Existing files are protected unless `--force` is passed. JSON output contains `path`, `model_hash`, `format_version` and `created`.

### `skrisk validate`

Validate a model file with the same safe YAML loader, JSON Schema and graph validator as `load_model`/`validate_model_file`:

```
uv run skrisk validate examples/models/miller.yaml
uv run skrisk validate broken.yaml --json
```

Exit code is `0` for valid models and `1` for invalid or unreadable models. Invalid-model diagnostics include node names, document paths and issue codes (for example `node 'cost' distributions.cost: ... [invalid_parameter]`). JSON output includes `valid`, `error_count`, `warning_count`, `errors` and `warnings`, with each issue carrying `code`, `message`, `node`, `path` and `severity`.

### `skrisk run`

Load, validate and simulate a model, writing artifacts to an **explicit output directory**:

```
uv run skrisk run examples/models/miller.yaml \
  --output out/miller \
  --seed 42 \
  --nsim 2000 \
  --sampler latin_hypercube \
  --manifest out/miller/manifest.json

uv run skrisk run model.yaml --output out/model --seed 7 --nsim 500 --json
```

Required option: `--output/-o` (alias `--output-dir`).

Common options:

- `MODEL` (or `--model PATH`): YAML model file;
- `--seed`: integer or string seed override (defaults to the model seed);
- `--nsim`: positive simulation count override (defaults to the model `nsim`);
- `--sampler` (alias `--sampling`): `monte_carlo`/`mc`, `latin_hypercube`/`lhs`, `sobol` or `halton`;
- `--manifest PATH`: explicit manifest path (default: `<output>/manifest.json`);
- `--chunk-size`: observations per simulation chunk;
- `--workers`: worker processes for independent chunks (default `1`);
- `--progress/--no-progress`: force or disable the Rich progress bar (auto on interactive terminals; always disabled in JSON mode);
- `--json`: print a machine-readable completion payload and suppress Rich output.

Artifacts written inside the output directory:

| File | Contents |
| --- | --- |
| `manifest.json` (or `--manifest PATH`) | Versioned run manifest with model/schema hash, seed, `nsim`, sampler/chunking/worker settings, input hashes, environment snapshot, command/arguments, timestamps and result checksums. |
| `results.json` | JSON-safe run metadata, output list, per-node/output checksums and the summary statistics table. |
| `summary.csv` | Pandas summary table (`SimulationResult.summary().to_dataframe()`) for output nodes. |
| `samples.csv` | One column per output node and one row per simulation observation; ragged/object outputs are serialized as JSON strings. |

The command uses `skrisk.services.run_model_file`, which delegates to `load_model` and `Model.run`; there is no duplicate simulation or validation logic in the CLI. A completed manifest can be verified immediately with `uv run skrisk replay out/model/manifest.json`.

### `skrisk list-distributions`

List registered distributions with parameter names/required flags/truncation support and descriptions:

```
uv run skrisk list-distributions
uv run skrisk list-distributions --json
```

### `skrisk sensitivity`

Run local sensitivity, tornado data or global Sobol sensitivity analysis on a model output without writing Python:

```
# Local Spearman/Pearson/SRC/variance-contribution sensitivity (default)
uv run skrisk sensitivity model.yaml --output results/sensitivity

# Quantile tornado data
uv run skrisk sensitivity model.yaml --method tornado --nsim 2000

# Global Saltelli/Jansen Sobol indices with a deterministic Sobol design
uv run skrisk sensitivity model.yaml --method sobol --nsim 256 --seed 42 \
  --sampler sobol --output results/sobol

# Machine-readable stdout and explicit CSV export
uv run skrisk sensitivity model.yaml --json
uv run skrisk sensitivity model.yaml --factors demand,cost --csv results/sensitivity.csv
```

Options:

- `MODEL` or `--model PATH`: YAML model file;
- `--method {local,tornado,sobol}` (default `local`; aliases `sensitivity` and `global` are accepted by the service);
- `--output-node` / `--node` / `--target`: node to analyze (defaults to the single model output; required when the model has multiple outputs);
- `--factors`: comma-separated factor node names (defaults to the library selection);
- `--include-intermediate`: include intermediate formula/operation ancestors for local/tornado analysis;
- `--seed`, `--nsim`, `--sampler`/`--sampling`: simulation/design overrides; local/tornado default to the model settings and `nsim`; Sobol defaults to `--nsim 1024` and `--sampler sobol`;
- `--output DIR` (alias `--output-dir`/`-o`): writes `sensitivity.json` and `sensitivity.csv` (with `files` paths recorded in the payload);
- `--csv PATH`: write the table to an explicit CSV path;
- `--json`: print the structured result payload to stdout.

Structured JSON contains `status`, `method`, `output`, `factors`, `results` (factor-keyed metric mapping), `records` (row list), `config`, `warnings`, model identity, and for local runs `r_squared`/`result_checksum`/simulation settings; Sobol runs include `nsim`, `n_evaluations`, `sampling_method`, `scramble`, `mean`, `variance`, `convergence` and `manifest`. CSV tables mirror the corresponding `SensitivityResult`, `TornadoResult` or `SobolResult` DataFrame views.

### `skrisk fit`

Fit and rank candidate distributions from a CSV/TSV, XLSX (with the optional `excel` extra: `uv sync --extra excel`) or JSON sample file:

```
# Fit the API default candidate set to a named CSV column
uv run skrisk fit historical.csv --column value --output results/fit

# Choose candidates and method, emit JSON to stdout
uv run skrisk fit historical.csv --column value --candidates normal,gamma,lognormal \
  --method mle --seed 42 --json

# Headerless single-column CSV, moment estimation, CSV export only
uv run skrisk fit observations.csv --no-header --candidates normal,lognormal \
  --method moments --csv results/fit.csv

# JSON data and fixed Binomial n
uv run skrisk fit counts.json --column claim_count --candidates binomial \
  --fixed-parameters '{"n": 10}' --json
```

Options: `DATA` or `--data/--input PATH`; `--column/-c` (required when the file has multiple columns; a single column or a `value` column is auto-selected); `--candidates/--candidate/--distributions/--distribution` comma-separated names (defaults to `DEFAULT_CANDIDATES`); `--method mle|moments` (default `mle`); `--seed` for deterministic Anderson-Darling Monte Carlo p-values; `--n-mc-samples` (default `199`); `--fixed-parameters` JSON object; `--header/--no-header`; `--delimiter`; `--output DIR` writing `fit.json` and `fit.csv`; `--csv PATH`; `--json`.

Fitted results are sorted by ascending AIC. JSON contains `best`, `results` (list of `FitResult.to_dict()` entries including parameters, standard errors, log-likelihood, AIC/BIC and KS/Anderson-Darling/chi-square goodness-of-fit), `warnings`, input metadata and optional `files`. CSV columns include `distribution`, `method`, `n_observations`, `log_likelihood`, `aic`, `bic`, goodness-of-fit statistics/p-values, parameter/standard-error JSON and warnings.

### `skrisk scenarios`

Run and compare scenarios declared in a portable model file, or supplied in a JSON/YAML scenario file:

```
# Run declared scenarios and export tables + manifest
uv run skrisk scenarios examples/models/miller.yaml --nsim 2000 --seed 42 \
  --output results/scenarios

# Compare explicit scenario definitions
uv run skrisk scenarios model.yaml --scenarios scenarios.yaml --nsim 2000 \
  --json

# Save the comparison table to a custom CSV and manifest path
uv run skrisk scenarios model.yaml --output results/scenarios \
  --manifest results/scenarios/audit-manifest.json \
  --csv results/scenarios/summary.csv
```

Options: `MODEL` or `--model PATH`; `--scenarios PATH` (JSON/YAML scenario definitions; defaults to the model's `scenarios` section); `--seed`, `--nsim`, `--sampler`/`--sampling`; `--chunk-size`, `--workers`; `--output/-o DIR` writing `scenarios.json`, `scenarios.csv` and `manifest.json`; `--manifest PATH` overriding the manifest path; `--csv PATH` overriding the summary CSV; `--json`.

JSON contains `scenario_names`, `scenarios`, `weights`, `normalized_weights`, `outputs`, `config`, `warnings`, `summary` records (`scenario`, `node` and summary statistics), `runs` (seed, `nsim`, sampler, weights, checksums and each run manifest), aggregate `result_checksum`, model identity and optional `files`. The written scenario manifest uses `kind: "skrisk.scenario-manifest"`; its individual entries under `runs` are full run manifests that can be saved and verified with `skrisk replay` (the aggregate manifest itself directs users to replay individual scenario runs).

### `skrisk report`

Render a Quarto report from a model file or a precomputed report bundle in HTML, PDF and DOCX:

```
# Simulate once and render all formats from the same bundle
uv run skrisk report examples/models/miller.yaml \
  --output results/miller-report \
  --format html,pdf,docx \
  --seed 42 --nsim 2000

# Render a precomputed bundle without re-running a simulation
uv run skrisk report \
  --bundle results/miller-report/report.json \
  --output results/miller-html \
  --format html --json

# Custom template, brand file and optional LaTeX PDF engine
uv run skrisk report models/pricing.yaml \
  --output results/pricing-report \
  --format all \
  --template report-brand/template \
  --brand report-brand/brand.yml \
  --pdf-engine typst

# Academic manuscript with CSL bibliography styling
uv run skrisk report examples/models/miller.yaml \
  --output results/miller-manuscript \
  --audience academic --format html,pdf,docx \
  --csl styles/numeric.csl --keep-source

# Opt-in executable academic mode (Jupyter kernel in project uv environment)
uv sync --extra execute
uv run skrisk report examples/models/miller.yaml \
  --output results/miller-manuscript-executable \
  --audience academic --format html --execute
```

Options: `MODEL` or `--model PATH` (simulates once with `--seed`, `--nsim`, `--sampler`/`--sampling`, `--chunk-size`, `--workers`); `--bundle PATH` (render an existing `report.json` without simulation); required `--output/-o DIR` (alias `--output-dir`); `--format`/`--formats` accepting `html`, `pdf`, `docx`, comma-separated values or `all` (default `html`); `--pdf-engine typst|latex|xelatex|lualatex|tectonic|pdflatex` (default `typst`); `--template`/`--template-dir DIR`; `--report-template report|academic`; `--brand`/`--brand-file FILE`; `--csl FILE`; `--execute/--no-execute`; `--sensitivity/--no-sensitivity`; `--figures/--no-figures`; `--model-dag/--no-model-dag`; `--overwrite/--no-overwrite`; `--keep-source`; `--quarto PATH`; `--timeout SECONDS`; `--audience consulting|technical|academic`; `--sections SECTIONS` (comma-separated section IDs or `all`); `--outputs NODES` (comma-separated output nodes for model runs); `--stoplight-thresholds THRESHOLDS` (comma-separated numeric cut points); `--stoplight-tail upper|lower`; and `--json`.

The default `consulting` audience includes the full consulting-grade section set (cover, executive summary, scope/methodology, assumptions, data provenance, distributions, correlations, convergence diagnostics, results summary, risk metrics/stoplight, sensitivity/tornado, scenarios, figures, provenance, appendices and references). `technical` omits the executive summary by default. `academic` selects the scholarly manuscript template (title and abstract, introduction, methods, results, discussion, conclusions, provenance appendices and citeproc bibliography) with cross-referenced tables/figures and CSL/`.bib` citation support. Custom sections can be selected with `--sections`; missing optional tables/metrics (stoplight thresholds, sensitivity, scenarios, figures, external input files) render explicit placeholders. Branding (logo, colors, typography, contact, footer, classification) can be changed via `--brand FILE` and/or a custom template directory via `--template DIR` without editing Python code.

`--execute` is opt-in and only supported by the academic manuscript template; it runs the model through a Jupyter kernel in the active project uv environment (install `ipykernel`/`nbclient`/`nbformat` with `uv sync --extra execute`) and verifies the recorded manifest in the manuscript appendix. Default rendering is always precomputed and never executes model code or simulation chunks. PDF engines: Typst is the lightweight default; LaTeX (`--pdf-engine latex` or an explicit engine) is optional and required for journal LaTeX classes/macros. See the [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html#pdf-engines-typst-vs-latex>) for limitations.

Outputs written inside the explicit directory:

| File | Contents |
| --- | --- |
| `report.html` | Self-contained HTML report with embedded CSS, bibliography and offline figure data URIs. |
| `report.pdf` | PDF rendered through Quarto's Typst engine by default (or LaTeX when selected). |
| `report.docx` | Word report with embedded figures and tables. |
| `report.json` | Versioned report data contract (`manifest.json` copy is alongside), including optional `model_dag` descriptor. |
| `model_dag.svg`, `model_dag.png` | Print-friendly accessible model DAG vector asset and deterministic raster fallback (also under `figures/`). |
| `manifest.json`, `references.bib`, `figures/` | Provenance manifest, bibliography and materialized figure files. |
| `citation-style.csl` | Optional staged CSL style file when `--csl`/`csl=` is supplied. |
| `quarto-source/` | Optional staged project source when `--keep-source` is used (including `model.yaml` in executable mode). |

Quarto is an external binary (minimum version `1.6.0`) and is not installed by `uv`; install it from [https://quarto.org/docs/get-started/](<https://quarto.org/docs/get-started/>) and put it on PATH or use `--quarto`. PDF with the default Typst engine also requires the external `typst` CLI from [https://github.com/typst/typst/releases](<https://github.com/typst/typst/releases>); LaTeX is optional via `--pdf-engine`. Missing tools, too-old Quarto versions, invalid formats/engines, missing templates/brands and invalid output paths return exit code `1` with actionable messages (or `--json` error payloads). `--json` output contains `status`, `model`/`bundle` input, `layout`, `branding`, `output_dir`, `rendered` format → path map, `report_json`, `manifest_path`, `bibliography_path`, `figures`, optional `project_dir`, `quarto_version`, `command`, `commands` and `executable`.

### `skrisk ui`

Launch the optional local-first NiceGUI application shell. Install the UI dependencies first:

```
uv sync --extra ui
uv run skrisk ui
```

The server binds to `127.0.0.1` (port `8080`) by default and opens the default browser tab. Options: `--host HOST`; `--port PORT` (1–65535); `--allow-remote` (explicit opt-in required for non-loopback hosts such as `0.0.0.0`, with a warning because the local app has no authentication); `--workspace DIR` (paths entered in the UI are confined to this directory; default current working directory); `--show/--no-show`; `--reload/--no-reload`; `--native/--no-native` and `--window-size WIDTHxHEIGHT` for an optional native `pywebview` window on a loopback host. Non-loopback binding without `--allow-remote` exits with a usage error. Missing NiceGUI returns exit code `1` with guidance to run `uv sync --extra ui`, and missing `pywebview` in native mode gives install guidance.

The shell provides Home, Model (template gallery/open/validate), Run, Results and Export pages, including cancellable background runs, interactive results dashboards, saved-run reopening and Quarto HTML/PDF/DOCX report export. All model/simulation/summary/report/export operations delegate to the shared application service layer in `skrisk.services` and unsafe paths (traversal, URLs, control characters, paths escaping the workspace or symlinks, unexpected suffixes, oversized models) are rejected with error notifications. See [Launch the local UI workbench](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) and [ADR 0007](<https://qu4nt.github.io/scikit-risk/dev/adr/0007-ui-architecture.html>).

### `skrisk mcp`

Serve a workspace to an AI client over the Model Context Protocol (stdio). Requires the optional `mcp` extra:

```
uv sync --extra mcp
uv run skrisk mcp --workspace .
```

Options: `--workspace PATH` (existing directory confining all model and run paths; default: current directory) and `--max-nsim N` (maximum simulations per tool call; default `100000`). The client normally starts this command itself. See the [MCP server guide](<https://qu4nt.github.io/scikit-risk/dev/guides/mcp.html>) for client setup, tools and limits.

### `skrisk export`

Create a self-contained academic reproducibility package archive (`.zip`, `.tar` or `.tar.gz`) from a model in one command:

```
uv run skrisk export examples/models/miller.yaml \
  --output dist/miller-reproducibility.zip \
  --seed 42 --nsim 2000 --format html,pdf --json

# Fast archive without Quarto, TAR.GZ container, explicit overwrite guard
uv run skrisk export examples/models/miller.yaml \
  --output dist/miller-reproducibility.tar.gz --no-report --archive-format tar.gz
# Existing archives require --overwrite to be replaced.
```

Options: `MODEL` or `--model PATH`; required `--output/-o PATH` (archive path or existing directory receiving `<model-slug>-reproducibility.<ext>`); `--format`/`--formats` accepting report formats (`html`, `pdf`, `docx`, `all`) and/or an archive token (`zip`, `tar`, `tar.gz`); `--archive-format`/ `--bundle-format`; `--report-formats`; `--seed`, `--nsim`, `--sampler`/ `--sampling`, `--chunk-size`, `--workers`; `--report/--no-report`; `--sensitivity/--no-sensitivity`; `--figures/--no-figures`; `--model-dag/--no-model-dag`; `--samples/--no-samples`; `--input-files/--no-input-files`; `--max-input-file-bytes`; repeatable `--input-file PATH`; `--lockfile PATH`; `--template`/`--template-dir`; `--brand`/`--brand-file`; `--pdf-engine`; `--quarto`; `--timeout`; `--audience`; `--sections`; `--outputs`; `--stoplight-thresholds`; `--stoplight-tail`; `--overwrite/--no-overwrite` (default off); and `--json`.

The archive contains `README.md` with exact `uv`/`skrisk` replay, simulation, report and re-export commands plus expected outputs/checksums; `package-manifest.json`; `checksums.sha256`; `model/model.yaml`; `manifest/run-manifest.json`; `environment/environment.json`, `environment/requirements.txt`, `environment/uv-export.txt` and matching `uv.lock` copies; `data/input-data.json` and permitted `data/files/`; `results/{summary.csv,risk_metrics.csv,samples.csv,metadata.json,results.json}`; `report/report.{html,pdf,docx}`, `report/report.json`, `report/manifest.json`, `report/references.bib`, `report/model_dag.svg`, `report/model_dag.png`, `report/figures/` and `report/quarto-source/`; and `CITATION.cff`, `CITATION.bib`, `citations.json`. All member paths are validated against traversal/absolute/duplicate/symlink attacks, secret-looking and oversized input copies are skipped with warnings (hash provenance retained), and archive timestamps/metadata are deterministic from the run manifest. `--json` output includes `status`, `model`, `archive`, `archive_path`, `archive_format`, `output_dir`, `files`, `checksums`, `package_manifest` and `warnings`.

### `skrisk schema`

Print or write the generated model format JSON Schema (same behavior as the Python `model_schema`/`model_schema_json` helpers):

```
uv run skrisk schema
uv run skrisk schema --version 1
uv run skrisk schema --compact
uv run skrisk schema --json
uv run skrisk schema --output build/model-v1.schema.json
```

### `skrisk replay`

Replay a run manifest produced by `skrisk run` (or `SimulationResult.write_manifest`) and verify model/result checksums, with optional strict environment checks:

```
uv run skrisk replay out/model/manifest.json
uv run skrisk replay out/model/manifest.json --model model.yaml
uv run skrisk replay out/model/manifest.json --strict-environment
uv run skrisk replay out/model/manifest.json --json
uv run skrisk replay out/model/manifest.json --no-verify
```

See the [reproducibility guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>) for manifest fields, verification semantics and mismatch diagnostics.

## Shared service layer

The CLI commands delegate work to `skrisk.services` and the public Python API rather than duplicating logic:

- `initialize_model_file` — build a starter `Model` and save it with `dump_model`;
- `validate_model_path` — call `validate_model_file`/schema validation;
- `render_model_graph_file` — load/validate a model (optionally with `diff_from`), build the shared `ModelDAG`/diff payload, render terminal, Mermaid, SVG or PNG output and write only an explicit output path;
- `run_model_file` — call `load_model` and `Model.run`, write result artifacts and the manifest via `result.run_manifest`/`write_run_manifest`;
- `distribution_catalog` — inspect the same distribution registry used by `Model.add_distribution`;
- `run_sensitivity_analysis` — call `sensitivity_analysis`, `tornado_data` or `sobol_indices` after running the model;
- `run_fit` — read sample data and call `fit_distributions`;
- `run_scenario_comparison` — load declared/explicit scenarios and call `run_scenarios`, writing summary tables and the scenario manifest;
- `run_report` — simulate a model once (or load a precomputed report bundle) and render HTML/PDF/DOCX via `skrisk.reporting`, staging Quarto outside the working directory.

This keeps `skrisk run`, `skrisk validate`, analytics/fitting/scenarios, `python -m skrisk` and Python API calls consistent for model files, validation errors, simulation/design settings, exports and manifests. Programmatic users can also call the service functions directly when they want the same artifact layout without Rich output.

## Consulting and academic workflows

Copy-paste workflow for a consulting pricing engagement:

```
# 1. Fit a demand distribution from historical observations
uv run skrisk fit data/demand_history.csv --column units --candidates normal,gamma,lognormal \
  --output results/fit --json > results/fit.json

# 2. Validate and run the pricing model with a recorded manifest
uv run skrisk validate models/pricing.yaml
uv run skrisk run models/pricing.yaml --output results/pricing \
  --seed 42 --nsim 10000 --sampler latin_hypercube

# 3. Compare conservative/base/aggressive scenarios
uv run skrisk scenarios models/pricing.yaml --seed 42 --nsim 10000 \
  --output results/scenarios --json > results/scenarios.json

# 4. Identify value drivers and global factors
uv run skrisk sensitivity models/pricing.yaml --method sobol --nsim 256 --seed 42 \
  --output results/sobol
uv run skrisk sensitivity models/pricing.yaml --method local \
  --output results/local-sensitivity

# 5. Render consulting deliverables in HTML, PDF and DOCX
uv run skrisk report models/pricing.yaml --output results/pricing-report \
  --format html,pdf,docx --seed 42 --nsim 10000 \
  --audience consulting --stoplight-thresholds 0,500

# 6. Export a self-contained reproducibility package (report + provenance + citations)
uv run skrisk export models/pricing.yaml --output dist/pricing-reproducibility.zip \
  --seed 42 --nsim 10000 --format html,pdf --overwrite

# 7. Archive and verify the deterministic run manifest before delivery
uv run skrisk replay results/pricing/manifest.json --strict-environment --json \
  > results/pricing/replay-verification.json
```

For an academic replication package, archive:

1. the portable model YAML (and optional scenario definitions file);
2. `results/fit/fit.json` + `fit.csv` with the input data file and its column;
3. `run/manifest.json`, `results.json`, `summary.csv`, `samples.csv`;
4. `scenarios/scenarios.json`, `scenarios.csv`, `manifest.json` (plus individual `runs` manifests when scenario-level replay verification is required);
5. `sensitivity/sensitivity.json` + `sensitivity.csv` (or Sobol outputs) with the recorded `--seed`, `--nsim` and `--sampler`;
6. the rendered `report.html`, `report.pdf`, `report.docx` and bundle (`report.json`, `manifest.json`, `references.bib`, `figures/`) or `quarto-source/`;
7. the replay verification report and the pinned environment/`uv.lock`.

All structured JSON/CSV outputs use stable sorted JSON keys (strict JSON, no NaN/Infinity) and explicit file paths so scripts and CI can consume them without parsing Rich tables. Errors return exit code `1` (or `2` for usage errors) with readable diagnostics in stderr or a JSON error object containing `status`, `error` and optional node/path `issues`.
