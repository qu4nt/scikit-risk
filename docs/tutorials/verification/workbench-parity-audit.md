# Workbench parity audit

This audit compares the implemented NiceGUI Workbench (`skrisk/ui/`) and the
[UI workbench guide](../../how-to/ui.md) with the planned Riverbend Coffee
curriculum. Its purpose is to make the Python/CLI/Workbench learning paths
honest: every tutorial step must either be authorable in the Workbench or
explicitly use a documented hybrid handoff.

**Audit scope:** metadata/node/distribution/formula/operation/correlation/
fitting/run/results/report/export workflows as of the current UI, including
the P7-08 tutorial-parity controls (model settings, declared scenario
authoring, core report metadata fields and run workers) and the P7-09
chapter 15 full Workbench walkthrough (screenshots, manual UI checklist and
tutorial workflow tests). Remaining advanced capabilities are explicitly
classified as hybrid bridges.

## Disposition legend

- **Implement** — add or extend the Workbench control so the tutorial can be
  completed graphically; include validation, accessible names and tests.
- **Hybrid bridge** — intentionally author in Python/YAML/CLI, then load, run,
  inspect, analyze or export in the Workbench. The chapter must show the exact
  handoff and expected result; it must not pretend a UI control exists.
- **Planned separately** — related infrastructure is owned by another planned
  issue (for example shared DAG rendering/export).

## Authorable or directly supported in Workbench now

These features are already exposed in the current shell and are the backbone
of the Workbench-first learning path:

| Area | Current Workbench capability |
| --- | --- |
| Workspace and paths | Open workspace YAML model by path, recent models list, validate model, workspace confinement/path error notifications, save/duplicate/export YAML, discard changes/unsaved confirmation |
| Templates | Reference template gallery with tags/outputs; **Open project** saves `projects/<key>.yaml`; **Use template** loads an unsaved draft |
| Model metadata | Edit title, description, authors, assumptions, citations, organization, prepared-for and node units while preserving unknown metadata/settings/scenarios on save |
| Model settings | Edit default seed, simulation count (`nsim`) and sampler with validation; Run page prefills from saved model defaults |
| Model graph authoring | Add/select/rename/delete nodes; inputs, distributions with parameters/truncation/preview, output formulas, registered operations with mapped inputs and rowwise toggle; formula validation and variable picker; undo/redo; DAG preview and validation panel |
| Fitting | Upload CSV/TSV/TXT/XLSX/XLSM in memory, choose target/candidates/method/seed/AD samples, inspect ranked fits and create a distribution node from a fit |
| Correlations | Select distribution nodes, edit symmetric Spearman matrix, validation/PSD warnings, live heatmap, save/edit/remove correlation groups |
| Declared scenarios | Create/edit/delete named scenarios with description, weight, input/distribution/settings override mappings; validates against the model and participates in undo/redo |
| Run | Model path, output directory, seed, nsim, sampler, chunk size, workers, output subset, validation gate, background run, live progress/status, cancellation and result summary |
| Saved results | Discover/open saved runs from workspace manifests, restore summary without re-running, inspect checksum/model hash/model version |
| Dashboard | Summary/uncertainty/convergence table and chart, distribution chart kinds (histogram/density/CDF/exceedance) with threshold, risk/stoplight tables, local sensitivity/tornado tables, CSV/PNG downloads and dashboard export |
| Scenario comparison | Run declared scenarios from the model linked to the run and inspect summary table/chart |
| Report export | Export an existing UI run through Quarto as HTML/PDF/DOCX with consulting/academic template, audience, branding preset or brand YAML, output directory, Quarto path, overwrite/keep-source, progress/errors and generated-file links |
| Reproducibility export | Create a workspace-confined reproducibility package archive with optional Quarto report inclusion and overwrite control |
| Shell/accessibility/security | Navigation, dark toggle, skip link, focus-visible outlines, reduced-motion CSS, labelled controls, live regions, localhost default/no-auth warning, workspace confinement, optional native window launch via CLI |

## Authoring gaps and dispositions

| ID | Gap | Current state | Tutorial impact | Disposition |
| --- | --- | --- | --- | --- |
| G1 | Model-level settings (`seed`, `nsim`, `sampling` defaults) | Model workspace **Model settings** edits default seed, simulations and sampler; validation covers empty seeds, non-positive `nsim` and unknown samplers, and Run page prefills from saved model defaults. | Ch 6/11/15 need a model that can be built/edited and exported consistently from the Workbench. | **Delivered in P7-08:** compact **Model settings** section (`model-seed`, `model-nsim`, `model-sampler`) with validation, save/discard/undo preservation and tests. |
| G2 | Declared scenario authoring (names, descriptions, weights, input/distribution/settings overrides) | Model workspace **Scenario editor** lists, creates, edits, renames and deletes declared scenarios using JSON/YAML override mappings, descriptions, non-negative weights and optional seed/nsim/sampling overrides; saves validate against the model and are undoable. | Ch 10 constructs pricing/capacity/bid scenarios and compares them. | **Delivered in P7-08 (basic editor):** declared scenario authoring is direct in the Workbench; advanced parameter sweeps remain a documented Python/CLI hybrid (`G3`). |
| G3 | Parameter sweep authoring/visualization | Scenario stress/comparison exists only via Python `run_scenario_sweep`/CLI; Workbench runs declared scenarios only. | Ch 10 introduces bid/price sweeps as a selection-bias and sensitivity lesson. | **Hybrid bridge:** author/run sweeps in Python or `skrisk scenarios`; inspect/re-run declared scenarios in Workbench. Document expected table/plot and how to save sweep results into YAML scenarios. |
| G4 | Model-level report metadata and report settings | Metadata editor exposes core report metadata fields `organization`, `prepared_for` and `units` (node=unit lines) alongside title/description/authors/assumptions/citations. The Report dialog exposes template/audience/branding/brand file; full `report_settings` schema and custom brand styling remain YAML/CLI hybrid. | Ch 13 personalizes reports and explains provenance metadata. | **Delivered in P7-08 (core fields):** direct authoring of `organization`, `prepared_for` and `units`; **Hybrid bridge** for full `report_settings`/custom YAML and advanced branding. |
| G5 | Custom Python operations/distributions/callables | Workbench can select registered operations from the catalog and edit mappings/rowwise flags, but cannot define a new Python callable/distribution in the browser. YAML referencing custom operations requires the callable to be registered in the process. | [Extensions lab](../appendices/extensions-lab.md) registers a custom rowwise operation/distribution and demonstrates fresh-process YAML validation failures. | **Hybrid bridge:** author/register in Python, document safe registration before launch/serialization, then open/reload the checkpoint YAML where possible. Never imply the UI can edit Python source. |
| G6 | Global Sobol sensitivity | Dashboard shows local sensitivity/tornado; global Sobol is available via Python `Model.sobol_indices`/`sobol_indices` and `skrisk sensitivity --method sobol`. | Ch 9 contrasts local and global drivers and correlation caveats. | **Hybrid bridge:** run Sobol via CLI/Python, inspect exported table/CSV and record interpretation in tutorial/report; no Workbench Sobol panel required for 1.0 tutorial parity. |
| G7 | Calibration/backtesting diagnostics | Python `compare_simulated_observed`/PIT/CRPS/KS/AD/calibration plots have no CLI subcommand or Workbench panel today. | Ch 7 fits data and backtests a held-out sample. | **Hybrid bridge:** run calibration script/notebook in Python, export a table/figure, and optionally include artifacts in a report; document that calibration is a Python analysis path, not a Workbench authoring control. |
| G8 | Extended visualization API (box/violin/pie/bar/scatter/CCDF, themes/configs, chart specs) | Dashboard exposes selected distribution kinds, convergence/tornado/scenario ECharts and PNG/CSV downloads; chart-kind selection is limited. | Ch 12 surveys the full visualization API and themes. | **Hybrid bridge:** create extended plots via Python `PlotTheme`/`plot_*`/`save_figure` with explicit output paths and inspect resulting files; Workbench dashboard remains the interactive chart surface. |
| G9 | Excel/Parquet data import/export and result-format parity | Fitting wizard accepts CSV/TSV/TXT/XLSX/XLSM uploads and dashboard downloads CSV/PNG; result exports expose CSV and optional Parquet via Python API; CLI `fit` reads CSV/TSV/JSON. | Ch 7/11/12 cover CSV/Excel/Parquet workflows and optional extras. | **Hybrid bridge:** use Python `load_excel`/`export_parquet` (requires optional extras) and CLI/data docs; Workbench verifies fitting uploads and dashboard CSV/PNG. |
| G10 | Replay verification and package extraction/verification | Workbench can export a package and reopen saved runs, but `skrisk replay`, `verify_reproducibility_package` and `extract_reproducibility_package` are CLI/Python workflows. | Ch 14 verifies strict replay and package checksums. | **Hybrid bridge:** export from Workbench if desired, then run `skrisk replay`/Python verification and show expected output; no replay button planned for 1.0 tutorials. |
| G11 | Advanced report options: executable academic mode, custom CSL, custom template directory, explicit sections | Report dialog supports packaged template/audience/branding/brand_file/formats/Quarto path/overwrite/keep-source; `--execute`, `--csl`, custom section lists and `--template DIR` are CLI/Python. | Ch 13 demonstrates normal reporting in Workbench and optional academic executable mode. | **Hybrid bridge:** normal reports in Workbench; advanced academic/citation/executable options via CLI/Python with clear warnings and links to reporting docs. |
| G12 | Run/export workers control | Run page exposes **Workers** alongside chunk size, prefills from the opened model's `workers` default and passes it to `ApplicationService.run_model`; validation rejects non-positive values and deterministic result checksums match single-process runs. | Ch 6 compares chunking/parallel reproducibility. | **Delivered in P7-08 (small field):** optional **Workers** input (`run-workers`) wired to the service with positive-integer validation, manifest recording and tests. |
| G13 | Shared DAG export and graph-diff visualization in Workbench | Workbench has a read-only DAG preview, but no shared renderer/SVG export or step-diff highlighting. | Tutorial DAG snapshots/diffs and reports need consistent visual language and downloadable assets. | **Delivered (P7-02/P7-03/P7-04):** `P7-02` provides the shared `ModelDAG` layout/renderers; `P7-03` provides `skrisk graph` terminal/Mermaid/SVG/PNG export and `--diff-from` diffs; `P7-04` adds Model structure DAG sections/assets to reports and packages plus Workbench **Download DAG SVG/PNG** actions. Graph-diff highlighting remains CLI-focused and tutorial chapters consume the shared assets. |
| G14 | Schema inspection and migration helpers | CLI `skrisk schema` and Python schema/migration APIs are not exposed as Workbench panels; YAML save/validation is available. | Ch 11 and the [CLI cookbook](../appendices/cli-cookbook.md) show schema JSON; the [RiskProject migration lab](../appendices/riskproject-migration-lab.md) covers legacy conversion. | **Hybrid bridge:** use `skrisk schema`/Python API and the documented migration lab; no UI schema browser planned for 1.0. |
| G15 | Full model input-data/external-file and lockfile configuration | Workbench loads YAML models and browser-uploaded YAML; external CSV data references, `lockfile_path`/`input_data_files` and reproducibility package advanced options are authored in YAML/CLI/Python. | Ch 7/14 cover data hashes/external inputs and package contents. | **Hybrid bridge:** author in YAML/Python, validate/open in Workbench; record hashes and expected package contents; optional extras documented. |

## P7-08 implementation results

**Delivered controls (Issue #135):**

1. **G1 Model settings** — Model workspace fields **Default seed (integer or
   quoted string)**, **Default simulations** and **Default sampler**, saved
   with the model and used to prefill the Run page. Validation rejects empty
   or non-portable seeds, non-positive `nsim` and unknown sampler names.
2. **G2 Declared scenario editor** — Model workspace fields for scenario name,
   description, non-negative weight and optional input/distribution/settings
   override mappings. Create, edit, rename and delete are recorded in the
   existing undo/redo history and validated against the opened model before
   dirty state is marked. The Results dashboard still runs declared scenarios
   against the linked saved-run model.
3. **G4 Core report metadata fields** — Metadata editor fields for
   **Organization**, **Prepared for** and **Units (one node=unit per line)**,
   serialized in model metadata and consumed by report bundles (for example
   cover "Prepared for", organization branding defaults and node units).
4. **G12 Workers control** — Run page **Workers** field (positive integer,
   defaulting to the opened model's `workers` value), passed through
   `ApplicationService.run_model` and recorded in the run manifest chunking
   metadata. Results and checksum match single-process runs.

All new controls have visible labels, keyboard-focusable native inputs,
workspace-confined save behavior, inline/notification validation errors and
NiceGUI user plus browser E2E coverage. The UI guide and its screenshots
document the final controls.

**Remaining documented hybrid bridges (no 1.0 implementation target):**
G3 parameter sweeps; G5 custom callables; G6 global Sobol; G7
calibration/backtesting; G8 extended visualization themes/types; G9
Excel/Parquet and result-format parity; G10 replay/package verification; G11
advanced academic/CSL/executable/template options; G14 schema/migration
helpers; G15 external input/lockfile/advanced package options. Exact
authoring, reload and verification recipes for each bridge are documented in
the [Workbench guide](../../how-to/ui.md#remaining-hybrid-authoring-bridges-and-reload-verification).

**Delivered visualization infrastructure:**

- G13 shared DAG renderer/export/diff, delivered by the DAG visualization
  issues (P7-02/P7-03/P7-04), not P7-08.

## P7-09 chapter 15 walkthrough verification

**Delivered walkthrough (Issue #136):** the flagship
[Chapter 15: Full Workbench walkthrough](../../tutorials/coffee-cart/15-workbench-walkthrough.md)
turns the direct/hybrid disposition above into click-by-click steps with
current screenshots for every page and control: launch/options
(`--workspace`, localhost, `--allow-remote`, `--native`/`--window-size`),
Home, template gallery/starter/project flow, metadata/model-settings/scenario
editors, node/distribution/formula/operation editing and validation, variable
picker, DAG preview and downloads, undo/redo, fitting wizard, correlation
matrix editor/heatmap, save/open/duplicate/export YAML and path-confinement
errors, Run defaults/workers/progress/cancellation, Results saved-run
reopen/convergence/distribution/risk-stoplight/sensitivity-tornado/scenario
comparison/CSV-PNG exports, report dialog HTML/PDF/DOCX branding/template/
audience/progress/errors/links, and reproducibility package export plus
access/verify/replay hybrid checks. It compares model graph/model hash and
same-platform result checksums between code and Workbench paths and includes a
manual UI checklist for every page, control and error state.

**Verification:** NiceGUI user tests cover the Riverbend tutorial workflow
(template project, node/distribution/scenario/correlation/fitting controls,
run workers/manifest/checksum, dashboard controls/exports/scenario comparison,
report dialog, package export, saved-run reopen and workspace confinement);
Selenium browser E2E tests cover the click-by-click tutorial workflow plus
accessibility labels/focus/contrast; CLI/service tests cover localhost/remote
binding refusal, `--allow-remote`, native options, window-size validation and
actionable pywebview guidance. No new parity gap was introduced by the
walkthrough; the remaining hybrid recipes stay as documented in the
[Workbench guide](../../how-to/ui.md#remaining-hybrid-authoring-bridges-and-reload-verification).

## P7-10 appendices and labs verification

**Delivered appendices (Issue #137):** the [appendices index](../appendices/index.md)
and five labs complete capability coverage without expanding the flagship
story:

- [Distribution zoo](../appendices/distribution-lab.md) exercises every one of
  the 17 registered distributions with parameters, moments, truncation, plots,
  serialization and use cases.
- [Expressions and operations](../appendices/expressions-operations-lab.md)
  covers all 25 registered operations, every safe operator/function/constant,
  mapped inputs, vectorized vs row-wise formula semantics and common errors.
- [Extensions lab](../appendices/extensions-lab.md) demonstrates
  `register_distribution`, `register_operation`/`OperationSpec`, a custom
  row-wise callable with deterministic `rng`, and the YAML registration
  caveats behind hybrid bridge G5 (workflow in the [Workbench guide](../../how-to/ui.md#remaining-hybrid-authoring-bridges-and-reload-verification)).
- [CLI cookbook](../appendices/cli-cookbook.md) covers every command, JSON
  automation, exit codes, artifacts, replay and bounded report/export
  workflows, including the G14 schema/migration bridge.
- [RiskProject migration lab](../appendices/riskproject-migration-lab.md)
  captures deprecation warnings, demonstrates legacy shared-RNG behavior
  differences, runs the before/after exercise and verifies supported and
  unsupported `to_model()` conversions.

**Verification:** `tests/tutorials/test_appendices.py` executes the five
deterministic checkpoints
(`examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py`
through `lab-05-riskproject-migration.py`) in temporary working directories,
asserts repeated-run determinism and empty working directories, and
`tests/unit/test_docs.py` checks appendix navigation, page contents, coverage of
all built-in distributions/operations/safe functions and required documentation
links. No new parity gap was introduced: custom Python authoring remains the
explicit G5 hybrid bridge, and Workbench paths for the labs are documented as
direct distribution/formula/CLI loading where available.

## P7-11 tutorial acceptance and CI verification

**Delivered acceptance suite (Issue #138):** `tests/tutorials/` is the
one-command local verification suite (`uv run pytest tests/tutorials`). It runs
every flagship checkpoint script and portable YAML checkpoint with deterministic
result/checksum and documented numeric-invariant assertions, executes all
appendix lab checkpoints, exercises the flagship CLI/JSON workflow, generates
and verifies SVG/Mermaid/terminal DAG snapshots plus `--diff-from` highlights,
checks committed screenshots/charts/report/DAG artifacts and lints tutorial
Markdown code fences, links, images/alt text, chapter checklist markers,
expected checkpoint files and stale asset/checkpoint references.

CI in `.github/workflows/ci.yml` runs the tutorial checkpoint profiles (base,
plot, UI and CLI), report/DAG/artifact checks on the Quarto/Typst report job,
the Workbench user flow in `tests/ui/test_ui_tutorial_walkthrough.py`, the
browser flow in `tests/e2e/test_riverbend_tutorial_e2e.py`, and optional
`execute`/Excel/Parquet jobs with explicit `SKRISK_REQUIRE_*` failure gates.
Local runs skip a missing optional tool with install guidance; CI jobs require
their installed path so optional-tool skips cannot hide a missing job step.

## Tutorial authoring rules derived from this audit

- Every chapter's **Workbench path** must say whether the step is direct
  authoring, direct inspection/run, or a hybrid handoff.
- If a step is hybrid, show the exact YAML/Python fragment, where to save/load
  it, the Workbench page that consumes it, and how to verify the result.
- Do not instruct users to click controls that do not exist; whenever a
  Workbench control changes, update this audit and the capability matrix in
  the same change.
- Keep the Workbench, CLI and Python paths equivalent at the checkpoint level:
  same model graph/result checksum where deterministic, and clear explanation
  when an advanced capability intentionally differs.
