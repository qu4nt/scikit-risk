# Launch the local UI workbench

`skrisk ui` starts a local-first [NiceGUI](https://nicegui.io/) application
shell for opening and validating models, running cancellable simulations with
live progress, exploring interactive results dashboards (convergence,
distributions, risk/stoplight, sensitivity/tornado and scenario comparison),
reopening saved runs and exporting reproducibility packages or dashboard
CSV/PNG artifacts. The UI is an optional extra and delegates all model,
simulation, analytics, chart, persistence and export work to the shared
application service layer in `skrisk.services`.

## Install and launch

Install the optional UI dependencies into the project environment:

```bash
uv sync --extra ui
```

Launch the app with the default localhost-only binding:

```bash
uv run skrisk ui
```

The shell starts at `http://127.0.0.1:8080` and opens the default browser tab.
Stop it cleanly with `Ctrl+C`. If NiceGUI is not installed, `skrisk ui` exits
with guidance to run `uv sync --extra ui` (or install
`scikit-risk[ui]`).

Useful options:

| Option | Purpose |
| --- | --- |
| `--host HOST` | Bind address; defaults to `127.0.0.1` (localhost only). |
| `--port PORT` | TCP port (default `8080`, range `1`–`65535`). |
| `--allow-remote` | Explicit opt-in required for non-loopback bind addresses such as `0.0.0.0` or a LAN IP. |
| `--workspace DIR` | Workspace directory confining model and output paths (default: current working directory). |
| `--show/--no-show` | Open the browser tab automatically (default on). |
| `--reload/--no-reload` | Enable NiceGUI auto-reload for UI development (default off). |

The local app has **no authentication**. Non-loopback hosts are refused unless
`--allow-remote` is supplied explicitly, and a warning is printed when remote
binding is enabled. Only expose it on trusted networks and never on a public
interface:

```bash
# Refused: remote host without explicit opt-in
uv run skrisk ui --host 0.0.0.0

# Explicit opt-in (prints a warning; use only on a trusted network)
uv run skrisk ui --host 0.0.0.0 --allow-remote --port 9123

# Headless launch for automation or testing
uv run skrisk ui --host 127.0.0.1 --port 9123 --no-show
```

## Pages and workflow

- **Home** — workspace summary, current model/latest run status and workflow
  shortcuts.
- **Model workspace** — browse recent YAML models in the workspace, create a
  draft from the starter or reference templates, open a workspace-relative or
  uploaded YAML model, edit metadata and build/edit the model DAG through
  forms. The metadata editor covers title, description, authors, assumptions
  and citations while preserving nodes, settings, scenarios and any other
  metadata keys on save. The **Model structure editor** adds, renames,
  configures and removes input, distribution, formula, registered-operation
  and output nodes, including formula validation, variable picking,
  dependency configuration, distribution parameter previews,
  cycle/invalid-edge feedback, undo/redo and a read-only auto-layout DAG
  preview. The **Fitting wizard** fits uploaded CSV/TSV/XLSX sample data and
  creates distribution nodes; the **Correlation matrix editor** edits validated
  Spearman correlation groups with a heatmap preview. Use **Validate model** to refresh the
  node/path-level validation panel, **Save model** to write the YAML file
  explicitly, **Duplicate model** to copy it to another workspace path,
  **Export YAML** to download it in the browser, or **Discard changes** to
  revert edits. Creating, opening, importing and export-download actions do
  not write model files; only explicit Save and Duplicate actions write
  inside the workspace. Unsaved changes are marked in the editor and guarded
  by a confirmation dialog before replacing the current draft or leaving the
  workspace page.
- **Run** — choose model path, workspace-relative output directory, seed,
  simulation count, sampler (`monte_carlo`, `latin_hypercube`, `sobol` or
  `halton`), optional output subset and chunk size. The model is validated
  before running: invalid models show the validation panel with node/path
  errors and the run is blocked. Valid runs execute in a background worker so
  the event loop stays responsive, update a live progress bar/status, and can
  be stopped with **Cancel simulation** at the next chunk boundary. Completed
  runs persist `manifest.json`, `results.json`, `summary.csv`, `samples.csv`
  and `all_samples.csv` inside the output directory and show the result
  checksum, model hash/version, seed, sampler and summary table in place, with
  a shortcut to the results dashboard.
- **Results** — reopen a previous saved run from the workspace list or by
  path, then explore the interactive dashboard: summary statistics with
  uncertainty/convergence diagnostics, convergence charts, distribution
  histogram/density/CDF/exceedance charts, VaR/CVaR risk metrics and stoplight
  bands, local sensitivity and tornado charts, scenario comparison, CSV/PNG
  downloads and full dashboard export to a workspace directory.
- **Export** — create a reproducibility package archive inside the workspace
  (Quarto report inclusion is opt-in from the form).

All paths entered in the UI are confined to the workspace directory by the
application service. Empty paths, control characters, URLs (`file://`,
`http://`, etc.), `..` traversal components, paths or symlinks escaping the
workspace root, unexpected model suffixes and oversized model files are
rejected with an error notification. Uploaded YAML files are validated and
loaded into memory first; they are written only when an explicit Save action
targets a workspace path. Invalid YAML/model errors appear in the validation
panel with issue code, node and document path where available. UI event
handlers only call the service layer and render returned data; simulation and
analytics logic lives in `skrisk.services`.

### Run dashboard, progress and cancellation

The Run page submits the validated model to `ApplicationService.run_model`
through a background worker (`run.io_bound`) while a `RunProgressTracker`
receives engine `ProgressEvent` chunk updates from the worker thread. The UI
polls thread-safe snapshots without blocking the NiceGUI event loop and shows
the current completed/total observations, percentage, chunk count and status.
Smaller **Chunk size** values produce more frequent progress updates and allow
cancellation sooner; deterministic results are identical for any chunk size
and match the CLI for the same model, seed, sampler and `nsim`.

**Cancel simulation** sets the tracker's cancellation event. The next progress
callback returns `False`, so the engine raises `SimulationCancelled` and stops
without writing a manifest; the page shows a cancelled status and warning
notification. Model/path/parameter errors are shown in the validation panel
and as error notifications, and the Run button is re-enabled after completion,
failure or cancellation.

### Results dashboard, saved runs and exports

Runs are discovered from `manifest.json` files inside the workspace (including
`runs/` and CLI-style `out/` directories) by `list_workspace_runs`. The
**Saved runs** list shows relative path, optional model title, seed, `nsim` and
a short model hash; enter or pick a run directory and click **Open saved run**
to call `open_run_artifacts`. Reopening reconstructs the `SimulationResult` from the
saved manifest/results payload and `all_samples.csv` (falling back to the output
`samples.csv` table for older runs), verifies the stored result checksum and
links the run back to its model version through the manifest model path/hash.
Opening a saved run never re-executes the simulation or modifies its manifest.

The Results page is backed by deterministic service payloads:

- `build_result_dashboard` returns JSON-safe records built from the core
  `SimulationResult` analytics APIs for summary statistics, uncertainty and
  convergence diagnostics (running mean, batch means, ESS, relative confidence
  interval half-width and convergence target), VaR/CVaR risk metrics, stoplight
  threshold bands, local sensitivity drivers and tornado data. The UI renders
  these as tables plus an ECharts running-mean/batch-means convergence chart
  and a Tornado chart.
- `build_result_chart` renders histogram, density/KDE, empirical CDF,
  exceedance/CCDF (with optional threshold) and tornado PNGs through the core
  `SimulationResult` visualization APIs; chart specs come from
  `SimulationResult.chart_spec`. The selected distribution chart is shown in
  the dashboard and can be downloaded as PNG.
- **Output**, **Distribution chart**, **Exceedance threshold** and
  **Stoplight thresholds** controls recompute dashboard data and charts off the
  event loop, so switching views keeps the UI responsive.
- **Scenario comparison** runs the model's declared scenarios from the model
  version linked to the run, using the run seed/sampler and rendering a
  scenario summary table and mean-output bar chart.
- **Download summary CSV** and **Download chart PNG** use
  `result_dashboard_csv` and `build_result_chart`; **Export dashboard CSV/PNG**
  writes `dashboard-summary.csv`, `dashboard-risk-metrics.csv`,
  `dashboard-stoplight.csv`, optional `dashboard-sensitivity.csv` /
  `dashboard-tornado.csv`, and the selected `dashboard-<chart>.png` into the
  chosen workspace export directory through `export_result_dashboard`. All
  paths remain confined to the workspace and all values match the core
  analytics/CLI computations for the same seed and model.

### Model workspace details

- **Reference templates** — the starter model and available reference models
  from `examples/models/` can be loaded as unsaved drafts and saved under a new
  workspace path.
- **Import from upload** — browser uploads accept `.yaml`/`.yml` files up to
  10 MiB, validate them in memory and load valid models as unsaved drafts.
- **Metadata editor** — edits title, description, authors, assumptions and
  citations. Saving validates the updated model against the schema and writes
  it atomically, preserving nodes, distributions, settings, scenarios and other
  metadata fields.
- **Validation panel** — shows valid/invalid status, issue counts and each
  error/warning with severity, code, node, document path and actionable message.
  Invalid YAML syntax and model errors are clearly surfaced.
- **Unsaved changes** — the editor marks dirty metadata, structural edits or
  unsaved drafts and asks for confirmation before replacing/leaving the
  current model.
- **Duplicate model** and **Export YAML** — duplicate to another workspace file
  or download the edited YAML without writing outside explicit actions.

### Model structure editor

The Model page includes a form-based DAG editor alongside the YAML workspace
and metadata editor:

- **Nodes** — add or select any input, distribution, formula, registered
  operation or output node. Configure input values (JSON/YAML scalars, lists
  or mappings), distribution types/parameters/optional truncation bounds,
  safe expressions, registered operation input mappings, output definition
  mode (expression or operation), descriptions and rowwise evaluation.
- **Formula editor** — expressions are parsed by the safe AST expression
  engine. A variable picker lists non-output nodes and inserts node names; an
  optional `variable=node` mapping supports aliased inputs. Inline validation
  shows syntax, unsafe-expression, unknown-variable, output-as-input and
  self-cycle errors before and after saving a node.
- **Dependencies and cycles** — operation input fields select source nodes;
  formula variables resolve to nodes directly or through the mapping. Cycles,
  invalid edges, missing references and node-level validation issues update
  the validation panel and graph live after every structural edit. Removing a
  referenced node intentionally leaves dependent references invalid so the
  editor can show actionable fixes.
- **Undo/redo** — structural edits record independent model snapshots
  (bounded history) with toolbar **Undo**/**Redo** controls and keyboard
  shortcuts **Ctrl+Z** (undo), **Ctrl+Shift+Z** or **Ctrl+Y** (redo). Buttons
  and graph nodes have accessible labels/focus styling; Tab moves through
  controls and Enter/Space activates focused buttons and graph nodes.
- **DAG preview** — a read-only custom Vue/SVG component auto-lays out the
  current nodes and dependency edges, highlights errors, warnings, missing
  references and cycles, and selects a node into the form on click or
  Enter/Space. The P5-03 spike chose this read-only preview plus structured
  forms over a full drag-editing graph canvas; the outcome is recorded in
  [ADR 0008](../adr/0008-dag-canvas-spike.md). The custom component ships as a
  local JS asset inside `skrisk/ui/` with no Node build chain or external
  network dependency.
- **Building Miller end-to-end** — starting from the starter template, remove
  the starter nodes and add `base_bid`, `param_competitors` (mapping input),
  `my_bid`, `num_competitors` (binomial), `project_cost`/`bid_cost`
  (triangular), `competing_bids`/`win_contract` (registered operations with
  rowwise enabled and mapped inputs), and `profit` (output expression) entirely
  through forms, then save the resulting YAML.

### Distribution picker and live preview

Selecting or adding a distribution node opens the registry-fed distribution
picker. All built-in distributions (`normal`, `uniform`, `triangular`, `pert`,
`lognormal`, `beta`, `gamma`, `weibull`, `exponential`, `binomial`, `poisson`,
`negative_binomial`, `geometric`, `discrete`, `categorical`, `empirical` and
`histogram`) have generated parameter inputs from the registry metadata. Values
accept JSON/YAML scalars, lists or mappings (for example categorical labels and
probabilities or histogram edges). Continuous distributions expose optional
lower/upper truncation controls; distributions that do not support numeric
truncation hide those controls.

Validation feedback updates as you type: invalid parameters, invalid
truncation bounds and unsupported options appear as inline
`Distribution error` messages and the preview is withheld. Valid definitions
show moments, support/truncation status and a live ECharts preview combining
PDF/PMF and CDF series. Discrete distributions use integer support points and a
PMF bar series; categorical distributions plot label categories; continuous
distributions plot a smooth numeric grid. Parameter or truncation edits update
the preview immediately without writing any files.

### Fitting wizard

The **Fitting wizard** accepts CSV/TSV/TXT and XLSX/XLSM uploads (up to
10 MiB) in memory; uploaded files are never written into the workspace by the
wizard. The upload summary reports filename, row count and available columns,
and multi-column files can select a target column (single-column files and
`value` columns auto-select). Choose candidate distributions from the fitting
registry, MLE or method-of-moments estimation, a deterministic seed and the
Anderson-Darling Monte Carlo sample count, then click **Run fit**.

Fitting runs off the NiceGUI event loop in a worker thread via
`run.io_bound`, so the UI remains responsive and reports a loading state until
completion. Results show a ranked
`FitResult` table (rank, distribution, method, parameters, AIC, BIC, KS/AD
p-values and fit warnings) plus one-click **Use <distribution> fit** buttons
that create a distribution node in the current draft model with the fitted
parameters and recorded provenance/rank/AIC in the node description. Saving
still follows the explicit **Save model** action; invalid datasets, missing
columns and failed candidates produce clear error notifications.

### Correlation matrix editor

The **Correlation matrix editor** lists existing model correlation groups and
lets you select distribution nodes for a new or existing group. The upper
triangle is editable (mirrored symmetrically) and the diagonal is fixed at 1.
Every edit recomputes validation: at least two distinct distribution nodes,
numeric/finite square matrix, symmetry, unit diagonal, entries in `[-1, 1]`
and positive semidefinite eigenvalues. Errors are shown inline and disable
**Apply correlation group**. Warnings explain that discrete/empirical/categorical
marginals use Iman-Conover rank adjustment and that achieved Spearman
correlations may differ because of ties. A live ECharts heatmap reflects the
chosen target matrix and node labels. **Apply correlation group** saves the
group into the current model through the service layer (undoable like other
structural edits), existing groups can be edited or removed, and saved models
serialize the correlation groups in YAML.

## Architecture and testing

The UI stack choice, alternatives and layer boundaries are recorded in
[ADR 0007](../adr/0007-ui-architecture.md), and the DAG canvas component spike
outcome is recorded in [ADR 0008](../adr/0008-dag-canvas-spike.md). The
`skrisk.ui` package is the NiceGUI presentation layer; `skrisk.services`
(`ApplicationService`, `open_model_file`, `validate_model_path`,
`run_model_file`, `summarize_result`, `run_export`, `RunProgressTracker`,
`list_workspace_runs`, `open_run_artifacts`, `build_result_dashboard`,
`build_result_chart`, `result_dashboard_csv`, `export_result_dashboard`, and
the model-editor services such as `add_model_node`, `replace_model_node`,
`rename_model_node`, `remove_model_node`, `validate_formula_expression`,
`build_model_graph` and `ModelEditHistory`) is shared by the CLI and UI. The
documented escape hatch allows isolated custom Vue/JS components; `DagCanvas`
is the first such component.

Service-layer tests run without NiceGUI:

```bash
uv run pytest tests/unit/test_ui_services.py
```

NiceGUI pytest fixtures (`nicegui.testing.user_plugin` with
`tests/ui/main.py`) render the shell pages and simulate typing, clicks and
error notifications:

```bash
uv sync --extra ui
uv run pytest tests/ui
```

The UI job in CI installs `--extra ui` and runs these tests. UI-flow coverage
simulates file open/save, template creation, uploads, validation errors,
export downloads, run blocking, slow-run progress/cancellation and responsive
event-loop checks, dashboard table/chart/scenario rendering, CSV/PNG downloads
and dashboard export, reopening saved runs before any live UI run,
unsaved-changes confirmation, form-based node editing (add/rename/delete,
distributions, operations, outputs), formula/cycle validation, undo/redo
including keyboard shortcuts, graph node selection via the custom component
event, building the full Miller model structure through forms, configuring and
previewing all built-in distributions with invalid parameter/truncation
feedback, CSV/XLSX fitting wizard uploads/ranking/node creation and off-loop
execution, and correlation matrix validation, heatmap updates,
save/edit/remove flows. Service-layer tests cover deterministic dashboard
records matching the core analytics APIs, chart/CSV exports, saved-run
round-trips with checksum restoration, progress snapshots and cancellation.
The base install and default CLI/reporting workflows remain independent of
NiceGUI.
