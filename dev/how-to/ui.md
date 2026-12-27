# Launch the local UI workbench

`skrisk ui` starts a local-first [NiceGUI](<https://nicegui.io/>) application shell for opening and validating models; editing metadata, model settings, nodes, distributions, formulas, operations, correlations and declared scenarios; running cancellable simulations with live progress and optional parallel workers; exploring interactive results dashboards (convergence, distributions, risk/stoplight, sensitivity/tornado and scenario comparison); reopening saved runs; and exporting reproducibility packages or dashboard CSV/PNG artifacts. The UI is an optional extra and delegates all model, simulation, analytics, chart, persistence and export work to the shared application service layer in `skrisk.services`. For a complete click-by-click tour of every page, control, error state, accessibility check and security boundary using the Riverbend Coffee model, see [Chapter 15: Full Workbench walkthrough](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/15-workbench-walkthrough.html>).

## Install and launch

Install the optional UI dependencies into the project environment:

```
uv sync --extra ui
```

Launch the app with the default localhost-only binding:

```
uv run skrisk ui
```

The shell starts at `http://127.0.0.1:8080` and opens the default browser tab. Stop it cleanly with `Ctrl+C`. If NiceGUI is not installed, `skrisk ui` exits with guidance to run `uv sync --extra ui` (or install `scikit-risk[ui]`).

Useful options:

| Option | Purpose |
| --- | --- |
| `--host HOST` | Bind address; defaults to `127.0.0.1` (localhost only). |
| `--port PORT` | TCP port (default `8080`, range `1`–`65535`). |
| `--allow-remote` | Explicit opt-in required for non-loopback bind addresses such as `0.0.0.0` or a LAN IP. |
| `--workspace DIR` | Workspace directory confining model and output paths (default: current working directory). |
| `--show/--no-show` | Open the browser tab automatically (default on). |
| `--reload/--no-reload` | Enable NiceGUI auto-reload for UI development (default off). |
| `--native/--no-native` | Open the UI in an optional native desktop window; requires `pywebview` and a loopback host. |
| `--window-size WIDTHxHEIGHT` | Native window size in pixels (for example `1280x800`); implies `--native`. |

The local app has **no authentication**. Non-loopback hosts are refused unless `--allow-remote` is supplied explicitly, and a warning is printed when remote binding is enabled. Only expose it on trusted networks and never on a public interface:

```
# Refused: remote host without explicit opt-in
uv run skrisk ui --host 0.0.0.0

# Explicit opt-in (prints a warning; use only on a trusted network)
uv run skrisk ui --host 0.0.0.0 --allow-remote --port 9123

# Headless launch for automation or testing
uv run skrisk ui --host 127.0.0.1 --port 9123 --no-show
```

## Optional native-window launch

NiceGUI supports an optional native desktop window through `pywebview`. It is not installed by the base or UI extras; add it explicitly when a native window is useful (for example on a kiosk or workstation without a browser tab):

```
uv add pywebview
uv run skrisk ui --native --window-size 1280x800
```

Native mode still starts the local server on `127.0.0.1` and requires a loopback host; it simply opens that local URL in a desktop window and closes the server when the window exits. All workspace confinement, local-first security rules and service-layer behavior are identical to browser mode. If `pywebview` is not installed, launching with `--native` reports actionable install guidance instead of failing with an opaque import error. The Python API also accepts `launch_ui(native=True, window_size=(1280, 800))`.

## Pages and workflow

- **Home** — workspace summary, current model/latest run status and workflow shortcuts.
- **Model workspace** — browse recent YAML models in the workspace, browse the reference **template gallery** and open a model as a new workspace project, create a draft from the starter or reference templates, open a workspace-relative or uploaded YAML model, edit metadata/settings and build/edit the model DAG and declared scenarios through forms. The metadata editor covers title, description, authors, assumptions, citations, organization, prepared-for and node units while preserving nodes, settings, scenarios and any other metadata keys on save. The compact **Model settings** section edits default seed, simulations (`nsim`) and sampler with validation; the Run page prefills from those saved defaults. The **Model structure editor** adds, renames, configures and removes input, distribution, formula, registered-operation and output nodes, including formula validation, variable picking, dependency configuration, distribution parameter previews, cycle/invalid-edge feedback, undo/redo and a read-only auto-layout DAG preview. The **Scenario editor** lists, creates, edits, renames and deletes named declared scenarios with descriptions, non-negative weights and JSON/YAML input, distribution and settings override mappings; saves validate against the model and participate in undo/redo. The **Fitting wizard** fits uploaded CSV/TSV/XLSX sample data and creates distribution nodes; the **Correlation matrix editor** edits validated Spearman correlation groups with a heatmap preview. Use **Validate model** to refresh the node/path-level validation panel, **Save model** to write the YAML file explicitly, **Duplicate model** to copy it to another workspace path, **Export YAML** to download it in the browser, or **Discard changes** to revert edits. Creating, opening, importing and export-download actions do not write model files; only explicit Save and Duplicate actions write inside the workspace. Unsaved changes are marked in the editor and guarded by a confirmation dialog before replacing the current draft or leaving the workspace page.
- **Run** — choose model path, workspace-relative output directory, seed, simulation count, sampler (`monte_carlo`, `latin_hypercube`, `sobol` or `halton`), optional output subset, chunk size and optional parallel **Workers** (positive integer; prefilled from the opened model's `workers` default). When a model is opened in the Model workspace, the Run page also prefills its saved default seed, `nsim` and sampler. The model is validated before running: invalid models show the validation panel with node/path errors and the run is blocked. Valid runs execute in a background worker so the event loop stays responsive, update a live progress bar/status, and can be stopped with **Cancel simulation** at the next chunk boundary. Completed runs persist `manifest.json`, `results.json`, `summary.csv`, `samples.csv` and `all_samples.csv` inside the output directory and show the result checksum, model hash/version, seed, sampler/workers and summary table in place, with a shortcut to the results dashboard. Workers \> 1 run independent chunks in parallel and preserve the same deterministic result checksum as a single-process run.
- **Results** — reopen a previous saved run from the workspace list or by path, then explore the interactive dashboard: summary statistics with uncertainty/convergence diagnostics, convergence charts, distribution histogram/density/CDF/exceedance charts, VaR/CVaR risk metrics and stoplight bands, local sensitivity and tornado charts, scenario comparison, CSV/PNG downloads, full dashboard export to a workspace directory and a **Export report** dialog that renders professional HTML/PDF/DOCX reports through Quarto.
- **Export** — create a reproducibility package archive inside the workspace (Quarto report inclusion is opt-in from the form) and open the same Quarto report export dialog.

All paths entered in the UI are confined to the workspace directory by the application service. Empty paths, control characters, URLs (`file://`, `http://`, etc.), `..` traversal components, paths or symlinks escaping the workspace root, unexpected model suffixes and oversized model files are rejected with an error notification. Uploaded YAML files are validated and loaded into memory first; they are written only when an explicit Save action targets a workspace path. Invalid YAML/model errors appear in the validation panel with issue code, node and document path where available. UI event handlers only call the service layer and render returned data; simulation and analytics logic lives in `skrisk.services`.

### Template gallery and reference projects

The Model workspace includes a **Template gallery** of runnable reference models. Each gallery card shows the reference title, category, description, tags, node/output counts and default `nsim`, with actions to load an unsaved draft (**Use template**) or create a saved workspace project (**Open project**). Opening a project writes the model to `projects/<template-key>.yaml` inside the workspace, loads it into the editor and prefills the Run page so it can be run without manual edits.

The gallery discovers portable YAML models under `examples/models/` through `list_model_templates`/`create_template_project`:

- **Starter model** — minimal input/distribution/output starter.
- **Miller Contract Bidding Model** — row-wise competitor bids, scenarios and profit output.
- **Camera Warranty Cost Model** — gamma lifetime, lognormal replacement cost, discounted warranty profit and conditional formulas.
- **Correlated Demand and Cost Model** — truncated marginals, rank correlation, formulas and declared scenarios.
- **Riverbend Coffee: second cart and festival contract** — the flagship tutorial's consolidated 31-node model with calibration, correlations, scenarios, citations and report settings.

![Template gallery with reference models and Open project actions](<https://qu4nt.github.io/scikit-risk/dev/assets/ui/template-gallery.png>)

### Run dashboard, progress and cancellation

The Run page submits the validated model to `ApplicationService.run_model` through a background worker (`run.io_bound`) while a `RunProgressTracker` receives engine `ProgressEvent` chunk updates from the worker thread. The UI polls thread-safe snapshots without blocking the NiceGUI event loop and shows the current completed/total observations, percentage, chunk count and status. Smaller **Chunk size** values produce more frequent progress updates and allow cancellation sooner; deterministic results are identical for any chunk size and match the CLI for the same model, seed, sampler and `nsim`.

**Cancel simulation** sets the tracker's cancellation event. The next progress callback returns `False`, so the engine raises `SimulationCancelled` and stops without writing a manifest; the page shows a cancelled status and warning notification. Model/path/parameter errors are shown in the validation panel and as error notifications, and the Run button is re-enabled after completion, failure or cancellation.

![Run simulation page with background progress, Workers control and Cancel simulation control](<https://qu4nt.github.io/scikit-risk/dev/assets/ui/run-progress.png>)

### Results dashboard, saved runs and exports

Runs are discovered from `manifest.json` files inside the workspace (including `runs/` and CLI-style `out/` directories) by `list_workspace_runs`. The **Saved runs** list shows relative path, optional model title, seed, `nsim` and a short model hash; enter or pick a run directory and click **Open saved run** to call `open_run_artifacts`. Reopening reconstructs the `SimulationResult` from the saved manifest/results payload and `all_samples.csv` (falling back to the output `samples.csv` table for older runs), verifies the stored result checksum and links the run back to its model version through the manifest model path/hash. Opening a saved run never re-executes the simulation or modifies its manifest.

The Results page is backed by deterministic service payloads:

- `build_result_dashboard` returns JSON-safe records built from the core `SimulationResult` analytics APIs for summary statistics, uncertainty and convergence diagnostics (running mean, batch means, ESS, relative confidence interval half-width and convergence target), VaR/CVaR risk metrics, stoplight threshold bands, local sensitivity drivers and tornado data. The UI renders these as tables plus an ECharts running-mean/batch-means convergence chart and a Tornado chart.
- `build_result_chart` renders histogram, density/KDE, empirical CDF, exceedance/CCDF (with optional threshold) and tornado PNGs through the core `SimulationResult` visualization APIs; chart specs come from `SimulationResult.chart_spec`. The selected distribution chart is shown in the dashboard and can be downloaded as PNG.
- **Output**, **Distribution chart**, **Exceedance threshold** and **Stoplight thresholds** controls recompute dashboard data and charts off the event loop, so switching views keeps the UI responsive.
- **Scenario comparison** runs the model's declared scenarios from the model version linked to the run, using the run seed/sampler and rendering a scenario summary table and mean-output bar chart. Declared scenarios can be authored in the Model workspace **Scenario editor** or in YAML/Python; the linked model path must contain the same model hash as the saved run. Advanced parameter sweeps remain a Python/CLI hybrid (`G3`).
- **Download summary CSV** and **Download chart PNG** use `result_dashboard_csv` and `build_result_chart`; **Export dashboard CSV/PNG** writes `dashboard-summary.csv`, `dashboard-risk-metrics.csv`, `dashboard-stoplight.csv`, optional `dashboard-sensitivity.csv` / `dashboard-tornado.csv`, and the selected `dashboard-<chart>.png` into the chosen workspace export directory through `export_result_dashboard`. All paths remain confined to the workspace and all values match the core analytics/CLI computations for the same seed and model.

![Results dashboard with summary diagnostics, distribution chart, risk/stoplight and tornado](<https://qu4nt.github.io/scikit-risk/dev/assets/ui/results-dashboard.png>)

### Export a professional report

From a completed run, click **Export report** on the Results dashboard (or use **Export report** on the Export page) to open the **Export Quarto report** dialog. The dialog works from the existing UI run result and manifest without re-running the simulation. It provides:

- **Report output directory** — workspace-relative output path (defaults to a `report` directory next to the run output). All paths remain confined to the workspace.
- **Report template** — `Consulting report` (`report`) or `Academic manuscript` (`academic`), with matching audience presets (`consulting`, `technical`, `academic`).
- **Branding preset** — model metadata/report settings, consulting, corporate or academic colours/footer/classification, or a custom workspace-relative brand YAML file.
- **Formats** — independently select **HTML**, **PDF** and/or **DOCX** from one staged Quarto project. PDF uses Quarto's Typst engine by default.
- **Quarto executable** — optional explicit executable path, plus **Overwrite existing report directory** and **Keep Quarto source files** controls.
- **Progress/error feedback** — a progress bar and live stage status (checking Quarto, building bundle, rendering each format, publishing) while rendering runs off the event loop via `run.io_bound`.
- **Generated files** — links to each rendered HTML/PDF/DOCX file, the output directory and the report bundle (`report.json`).

![Quarto report export dialog with template, branding, formats, progress and generated file links](<https://qu4nt.github.io/scikit-risk/dev/assets/ui/report-export-dialog.png>)

Report rendering uses the shared service APIs `render_run_report` / `ApplicationService.render_report`, `report_export_options` and `report_branding_preset`, which invoke the core `skrisk.reporting.render_report` renderer. The report bundle records the run manifest, checksum, model version and optional model-DAG descriptor/assets (including `model_dag.svg`/`model_dag.png` and the Model structure section), so exported reports remain traceable to the UI run. Quarto is an external binary and PDF additionally needs Typst (or LaTeX); when either is missing the dialog shows the actionable installation guidance from the reporting layer and writes no partial report. The same report can be rendered from the CLI with `skrisk report`.

### Model workspace details

- **Reference templates** — the starter model and available reference models from `examples/models/` can be loaded as unsaved drafts and saved under a new workspace path.
- **Import from upload** — browser uploads accept `.yaml`/`.yml` files up to 10 MiB, validate them in memory and load valid models as unsaved drafts.
- **Metadata editor** — edits title, description, authors, assumptions, citations, organization, prepared-for and node units (newline-separated `node=unit` lines). Saving validates the updated model against the schema and writes it atomically, preserving nodes, distributions, settings, scenarios and other metadata fields. Organization and prepared-for flow into report bundles and cover metadata; units flow into report tables.
- **Model settings** — edits **Default seed** (integer or quoted string), **Default simulations** (`nsim`) and **Default sampler** (`monte_carlo`, `latin_hypercube`, `sobol` or `halton`). These defaults are written when you validate or save the model, prefill the Run page, and are copied into run manifests and reports. Validation reports actionable errors for empty or non-portable seeds, non-positive `nsim` and unknown samplers before the model can be saved/exported.
- **Scenario editor** — lists declared scenarios with their weights and override counts, and provides **New scenario**, **Edit**, **Save scenario** and **Delete scenario** actions. The form edits scenario name, description, non-negative weight, input overrides (`{"node": value}`), distribution overrides (`{"node": {"parameter": value}}`) and settings overrides (`{"seed": ..., "nsim": ..., "sampling": ...}`) as JSON/YAML mappings. Empty mapping fields mean no override for that category. Saves validate the scenario against the model (unknown input/distribution nodes, bad parameters, invalid settings, duplicate names and malformed mappings produce inline errors and notifications) and are recorded in the structural undo/redo history. The saved YAML `scenarios` section can then be run in the Results dashboard; advanced sweeps remain Python/CLI (`G3`).
- **Validation panel** — shows valid/invalid status, issue counts and each error/warning with severity, code, node, document path and actionable message. Invalid YAML syntax and model errors are clearly surfaced.
- **Unsaved changes** — the editor marks dirty metadata, settings, scenarios, structural edits or unsaved drafts and asks for confirmation before replacing/leaving the current model.
- **Duplicate model** and **Export YAML** — duplicate to another workspace file or download the edited YAML without writing outside explicit actions.

![Model workspace report metadata fields and default simulation settings](<https://qu4nt.github.io/scikit-risk/dev/assets/ui/model-settings.png>)

*Figure — The Model workspace metadata editor includes core report fields (Organization, Prepared for, Units) alongside the compact **Model settings** section for default seed, simulations and sampler; edits validate before save and remain confined to the workspace.*

![Model workspace declared scenario editor with override mapping fields](<https://qu4nt.github.io/scikit-risk/dev/assets/ui/scenario-editor.png>)

*Figure — The **Scenario editor** lists declared scenarios and edits name, description, non-negative weight and optional input, distribution and settings override mappings; invalid scenarios show inline errors before save.*

### Model structure editor

The Model page includes a form-based DAG editor alongside the YAML workspace and metadata editor:

- **Nodes** — add or select any input, distribution, formula, registered operation or output node. Configure input values (JSON/YAML scalars, lists or mappings), distribution types/parameters/optional truncation bounds, safe expressions, registered operation input mappings, output definition mode (expression or operation), descriptions and rowwise evaluation.
- **Formula editor** — expressions are parsed by the safe AST expression engine. A variable picker lists non-output nodes and inserts node names; an optional `variable=node` mapping supports aliased inputs. Inline validation shows syntax, unsafe-expression, unknown-variable, output-as-input and self-cycle errors before and after saving a node.
- **Dependencies and cycles** — operation input fields select source nodes; formula variables resolve to nodes directly or through the mapping. Cycles, invalid edges, missing references and node-level validation issues update the validation panel and graph live after every structural edit. Removing a referenced node intentionally leaves dependent references invalid so the editor can show actionable fixes.
- **Undo/redo** — structural edits record independent model snapshots (bounded history) with toolbar **Undo**/**Redo** controls and keyboard shortcuts **Ctrl+Z** (undo), **Ctrl+Shift+Z** or **Ctrl+Y** (redo). Buttons and graph nodes have accessible labels/focus styling; Tab moves through controls and Enter/Space activates focused buttons and graph nodes.
- **DAG preview** — a read-only custom Vue/SVG component consumes the shared `ModelDAG` deterministic layered layout, shape/badge vocabulary and edge paths and auto-lays out the current nodes and dependency edges, highlights errors, warnings, missing references and cycles, and selects a node into the form on click or Enter/Space. **Download DAG SVG** and **Download DAG PNG** buttons export the same shared layout/shapes/badges as the CLI and report diagrams without writing workspace files. The P5-03 spike chose this read-only preview plus structured forms over a full drag-editing graph canvas; the outcome is recorded in [ADR 0008](<https://qu4nt.github.io/scikit-risk/dev/adr/0008-dag-canvas-spike.html>). The custom component ships as a local JS asset inside `skrisk/ui/` with no Node build chain or external network dependency.
- **Building Miller end-to-end** — starting from the starter template, remove the starter nodes and add `base_bid`, `param_competitors` (mapping input), `my_bid`, `num_competitors` (binomial), `project_cost`/`bid_cost` (triangular), `competing_bids`/`win_contract` (registered operations with rowwise enabled and mapped inputs), and `profit` (output expression) entirely through forms, then save the resulting YAML.

### Distribution picker and live preview

Selecting or adding a distribution node opens the registry-fed distribution picker. All built-in distributions (`normal`, `uniform`, `triangular`, `pert`, `lognormal`, `beta`, `gamma`, `weibull`, `exponential`, `binomial`, `poisson`, `negative_binomial`, `geometric`, `discrete`, `categorical`, `empirical` and `histogram`) have generated parameter inputs from the registry metadata. Values accept JSON/YAML scalars, lists or mappings (for example categorical labels and probabilities or histogram edges). Continuous distributions expose optional lower/upper truncation controls; distributions that do not support numeric truncation hide those controls.

Validation feedback updates as you type: invalid parameters, invalid truncation bounds and unsupported options appear as inline `Distribution error` messages and the preview is withheld. Valid definitions show moments, support/truncation status and a live ECharts preview combining PDF/PMF and CDF series. Discrete distributions use integer support points and a PMF bar series; categorical distributions plot label categories; continuous distributions plot a smooth numeric grid. Parameter or truncation edits update the preview immediately without writing any files.

### Fitting wizard

The **Fitting wizard** accepts CSV/TSV/TXT and XLSX/XLSM uploads (up to 10 MiB) in memory; uploaded files are never written into the workspace by the wizard. The upload summary reports filename, row count and available columns, and multi-column files can select a target column (single-column files and `value` columns auto-select). Choose candidate distributions from the fitting registry, MLE or method-of-moments estimation, a deterministic seed and the Anderson-Darling Monte Carlo sample count, then click **Run fit**.

Fitting runs off the NiceGUI event loop in a worker thread via `run.io_bound`, so the UI remains responsive and reports a loading state until completion. Results show a ranked `FitResult` table (rank, distribution, method, parameters, AIC, BIC, KS/AD p-values and fit warnings) plus one-click **Use  fit** buttons that create a distribution node in the current draft model with the fitted parameters and recorded provenance/rank/AIC in the node description. Saving still follows the explicit **Save model** action; invalid datasets, missing columns and failed candidates produce clear error notifications.

### Correlation matrix editor

The **Correlation matrix editor** lists existing model correlation groups and lets you select distribution nodes for a new or existing group. The upper triangle is editable (mirrored symmetrically) and the diagonal is fixed at 1. Every edit recomputes validation: at least two distinct distribution nodes, numeric/finite square matrix, symmetry, unit diagonal, entries in `[-1, 1]` and positive semidefinite eigenvalues. Errors are shown inline and disable **Apply correlation group**. Warnings explain that discrete/empirical/categorical marginals use Iman-Conover rank adjustment and that achieved Spearman correlations may differ because of ties. A live ECharts heatmap reflects the chosen target matrix and node labels. **Apply correlation group** saves the group into the current model through the service layer (undoable like other structural edits), existing groups can be edited or removed, and saved models serialize the correlation groups in YAML.

### Remaining hybrid authoring bridges and reload verification

The P7-08 controls cover model settings, core report metadata, declared scenarios and run workers directly. The following workflows intentionally keep Python/YAML/CLI authoring (parity audit `G3`-`G15`) with an explicit Workbench reload/verification path:

| Bridge | Author outside the Workbench | Reload and verify in Workbench |
| --- | --- | --- |
| `G3` parameter sweeps | Author/run a sweep in Python (`model.run_scenario_sweep(...)`) or CLI (`uv run skrisk scenarios model.yaml --seed 42 --nsim 1024 --json`); convert chosen sweep points into scenario declarations in YAML or the **Scenario editor**. | Open the saved model with **Open model**, confirm the **Scenario editor** lists the sweep scenarios and **Valid model**, run it on **Run**, then use **Results → Scenario comparison**; verify the scenario model hash matches the saved run and compare the expected summary/mean-output chart. |
| `G5` custom Python operations/distributions | Register custom callables with `@skrisk.operation`/`register_operation` or `register_distribution` in the Python process that launches the UI; author the model in Python/YAML. | Launch the Workbench from that process (`skrisk.ui.launch_ui(...)` or `build_ui(...)`), open/reload the YAML model, confirm **Valid model**, inspect the operation in the node editor/formula dependencies, and verify the DAG preview shows the expected node/edge. |
| `G6` global Sobol sensitivity | Run CLI `uv run skrisk sensitivity model.yaml --node total_profit --method sobol --nsim 256 --output out/sobol --json` or Python `model.sobol_indices(...)`; save the exported table/JSON. | Open/reload the model in the Workbench, run or open the matching saved run, and use the Results dashboard local/tornado tables as the direct view; verify the run model hash matches the model used for the Sobol CLI command and attach/compare the exported Sobol table. |
| `G7` calibration/backtesting | Run Python `compare_simulated_observed(...)` (PIT/CRPS/KS/AD/calibration) and export a table/figure; optionally attach it to a report. | Open/reload the fitted model in the Workbench, validate it, run it and confirm the saved manifest/model hash; document that calibration diagnostics remain Python artifacts rather than a dashboard panel. |
| `G8` extended visualization | Create box/violin/pie/bar/scatter/density/custom-theme/chart-spec figures in Python with explicit `save_path` and `export_results`; optionally add the PNG/CSV to a report. | Open the committed chart PNG/CSV alongside the Workbench Results dashboard; verify the dashboard's core distribution/convergence/tornado chart uses the same saved run checksum and model hash. |
| `G9` Excel/Parquet and result formats | `uv sync --extra excel --extra parquet`; use Python `load_excel`/`export_results(..., formats=("parquet",))` or CLI CSV/TSV/JSON fitting; save fitted/portable YAML or CSV/PNG outputs. | Reload the resulting YAML model with **Open model**, verify **Valid model** and node parameters, run/analyze it on **Run/Results**, and verify the dashboard/exported CSV/PNG matches the exported tabular result and saved-run checksum. |
| `G10` replay and package verification | Use CLI `uv run skrisk export model.yaml --output package.zip --seed 42 --nsim 4096 --json`, or export from the Workbench **Export** page and then extract with `unzip package.zip -d package`, verify `sha256sum -c package/checksums.sha256` and `uv run skrisk replay package/manifest/run-manifest.json --strict-environment --json`. | Exporting a basic archive is direct on the **Export** page; after export, verify the archive path/member count in the archive card, then run the CLI/Python verification commands and confirm `verified: true`, matching model hash and result checksum. |
| `G11` advanced report options | Use CLI/Python for executable academic mode (`--execute` after `uv sync --extra execute`), CSL (`--csl`), custom templates (`--template`), explicit `--sections` and programmatic `branding`/`scenarios` overrides; see the reporting guide and committed report source. | Normal reports render directly from the Workbench **Export report** dialog. Reopen the generated `report.json`/HTML/PDF/DOCX links, verify the report contract model hash/result checksum and model-DAG section, and compare with the CLI `skrisk report` output. |
| `G14` schema inspection and migration | Run `uv run skrisk schema --output /tmp/model-v1.schema.json` or Python `model_schema()`/`migrate_model_data(...)` and write migrated YAML explicitly. | Reload the migrated YAML with **Open model**, confirm the validation panel shows **Valid model** with 0 errors/warnings, and export/save canonical YAML to verify the model hash. |
| `G15` external input files, lockfile and advanced package options | Author external data references, `input_data_files`/`--input-files`, `--lockfile`, `--no-report`, archive format and input-size limits in YAML/Python/CLI. | Open/reload the YAML model in the Workbench, verify validation and any recorded input hashes, run it, and verify the saved manifest inputs/results; inspect package export warnings/member list in the **Export** card and verify checksums/replay with the CLI. |

## Branding and logo

The GUI uses the scikit-risk logo (`skrisk/ui/logo.png`, the same asset staged into Quarto reports) and its brand palette throughout: red `#ef3332`, orange `#fe9506` and navy `#05071e`. These colours drive the Quasar primary/secondary/ accent colours, header, footer, navigation highlight, action icons, ECharts plots and UI PNG charts. The header logo and browser favicon use the original asset; CSS keeps its intrinsic aspect ratio (`object-fit: contain`, automatic height) just like the report template stylesheet. The logo is also included in the Python package data for installed builds.

## Accessibility and keyboard navigation

The workbench applies accessibility checks across the complete workflow:

- Every form control has a visible label (or explicit `aria-label` for uploads/icon-only controls); the dark-mode toggle exposes an accessible name.
- A **Skip to main content** link is the first keyboard focus target, all controls use visible focus outlines, and the main content region has a stable target.
- Navigation and action buttons are native keyboard-focusable controls; **Tab** moves through the page, **Enter/Space** activates focused controls and DAG nodes, and structural editing supports **Ctrl+Z**, **Ctrl+Shift+Z**/**Ctrl+Y** undo/redo shortcuts.
- Run/progress/dialog status labels use polite live regions so status changes are announced; warnings/errors use high-contrast text and icon plus text, not colour alone.
- Base colours meet WCAG AA contrast for small text, and `prefers-reduced-motion` disables non-essential transitions.

The NiceGUI screen E2E suite checks the complete Miller workflow, focus/tab order, labelled controls, accessible names, logo aspect ratio, brand palette and focus-visible styling in a real browser where the tooling is available. It also exercises the P7-08 authoring parity path: report metadata fields, model settings, declared scenario creation/validation, saved YAML round-trip and the Run page **Workers** control with manifest verification.

## Local-first security model

The workbench is designed for a single trusted local user:

- The server binds to `127.0.0.1` by default and has **no authentication**. Non-loopback hosts are refused unless `--allow-remote` is explicitly passed; the CLI prints a warning and documentation recommends never exposing it on a public interface. Native-window mode also requires a loopback host.
- Every model, upload, run, report, dashboard export and archive path is confined to `--workspace`/`ApplicationService.workspace_root` by the shared service layer. URLs, control characters, `..` traversal, escaping symlinks, unexpected suffixes and oversized files are rejected before I/O.
- Browser uploads are read and validated in memory; templates, imported models and edited metadata are written only by an explicit Save, Duplicate or Open-project action inside the workspace.
- Data stays in the local workspace: the UI has no telemetry, cloud storage or external service calls. Quarto/Typst report rendering invokes local external CLIs and writes only to the chosen workspace directory. Generated report download links use unguessable single-use routes.
- NiceGUI local storage/state lives under `.nicegui/`, and generated `out/`, `runs/`, `exports/` and local scenario copies are ignored by git.

## Architecture and testing

The UI stack choice, alternatives and layer boundaries are recorded in [ADR 0007](<https://qu4nt.github.io/scikit-risk/dev/adr/0007-ui-architecture.html>), and the DAG canvas component spike outcome is recorded in [ADR 0008](<https://qu4nt.github.io/scikit-risk/dev/adr/0008-dag-canvas-spike.html>). The `skrisk.ui` package is the NiceGUI presentation layer; `skrisk.services` (`ApplicationService`, `open_model_file`, `validate_model_path`, `run_model_file`, `summarize_result`, `run_export`, `RunProgressTracker`, `list_workspace_runs`, `open_run_artifacts`, `build_result_dashboard`, `build_result_chart`, `result_dashboard_csv`, `export_result_dashboard`, `create_template_project`, `render_run_report`, `report_export_options`, `report_branding_preset`, `model_settings_fields`, `update_model_settings`, `list_model_scenarios`, `set_model_scenario`, `remove_model_scenario`, and the model-editor services such as `add_model_node`, `replace_model_node`, `rename_model_node`, `remove_model_node`, `validate_formula_expression`, `build_model_dag`/`render_model_dag` (and the backward-compatible `build_model_graph` alias) and `ModelEditHistory`) is shared by the CLI and UI. The documented escape hatch allows isolated custom Vue/JS components; `DagCanvas` is the first such component.

Service-layer tests run without NiceGUI:

```
uv run pytest tests/unit/test_ui_services.py
```

NiceGUI pytest fixtures (`nicegui.testing.user_plugin` with `tests/ui/main.py`) render the shell pages and simulate typing, clicks and error notifications:

```
uv sync --extra ui
uv run pytest tests/ui
```

The [tutorial authoring guide](<https://qu4nt.github.io/scikit-risk/dev/tutorials/authoring-guide.html>), [capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>) and [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) map every current and planned Workbench control to tutorial steps/verification, and record which advanced workflows use a documented Python/YAML/CLI hybrid handoff.

The UI job in CI installs `--extra ui` and runs these tests. UI-flow coverage simulates file open/save, template gallery project creation and runnable reference models, uploads, validation errors, export downloads, run blocking, slow-run progress/cancellation and responsive event-loop checks, dashboard table/chart/scenario rendering, CSV/PNG downloads and dashboard export, report export dialog success/missing-Quarto error flows, reopening saved runs before any live UI run, unsaved-changes confirmation, form-based node editing (add/rename/delete, distributions, operations, outputs), formula/cycle validation, undo/redo including keyboard shortcuts, graph node selection via the custom component event, building the full Miller model structure through forms, configuring and previewing all built-in distributions with invalid parameter/truncation feedback, CSV/XLSX fitting wizard uploads/ranking/node creation and off-loop execution, correlation matrix validation, heatmap updates, save/edit/remove flows, model settings and report metadata editing, declared-scenario create/edit/rename/delete validation and undo/redo, DAG download parity, and Run workers validation/determinism. Service-layer tests cover deterministic dashboard records matching the core analytics APIs, chart/CSV exports, saved-run round-trips with checksum restoration, progress snapshots, cancellation, template projects, model settings/scenario/report metadata validation and round-trips, and report-rendering option/error handling.

Browser end-to-end tests live in `tests/e2e` and use NiceGUI's Selenium `screen` fixture to drive the complete Miller workflow (model project, run, dashboard analysis, report export dialog and accessibility checks), the authoring-parity path (report metadata, model settings, declared scenario authoring/validation, saved YAML round-trip and workers), and the full Riverbend Coffee chapter 15 tutorial walkthrough (templates, metadata/settings/ scenarios, node/distribution/formula editing and validation, DAG preview, fitting/correlation editors, path-confinement errors, workers/progress/cancel, results/dashboard/CSV-PNG/scenario comparison, report dialog error/links, package export and saved-run reopen). The NiceGUI user tests cover the same tutorial workflow at the service/component level, and the CLI/service suites verify localhost/no-auth binding refusal, `--allow-remote`, native-window options, loopback guards and actionable `pywebview` guidance. Install the optional browser tooling with `uv sync --extra ui --extra e2e` and run:

```
uv run pytest tests/e2e -q
```

The CI `e2e` job runs them on Ubuntu with Google Chrome; they can also be run locally/nightly on a workstation with Chrome/Chromium available. The base install and default CLI/reporting workflows remain independent of NiceGUI.
