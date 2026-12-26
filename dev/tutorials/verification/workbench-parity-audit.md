# Workbench parity audit

This audit compares the implemented NiceGUI Workbench (`skrisk/ui/`) and the [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) with the planned Riverbend Coffee curriculum. Its purpose is to make the Python/CLI/Workbench learning paths honest: every tutorial step must either be authorable in the Workbench or explicitly use a documented hybrid handoff.

**Audit scope:** metadata/node/distribution/formula/operation/correlation/ fitting/run/results/report/export workflows as of the current `v0.7.0` UI, plus deferred tutorial capabilities. Dispositions are assigned to follow-up tutorial parity work (`P7-08`, Issue \#135 in the roadmap).

## Disposition legend

- **Implement** — add or extend the Workbench control so the tutorial can be completed graphically; include validation, accessible names and tests.
- **Hybrid bridge** — intentionally author in Python/YAML/CLI, then load, run, inspect, analyze or export in the Workbench. The chapter must show the exact handoff and expected result; it must not pretend a UI control exists.
- **Planned separately** — related infrastructure is owned by another planned issue (for example shared DAG rendering/export).

## Authorable or directly supported in Workbench now

These features are already exposed in the current shell and are the backbone of the Workbench-first learning path:

| Area | Current Workbench capability |
| --- | --- |
| Workspace and paths | Open workspace YAML model by path, recent models list, validate model, workspace confinement/path error notifications, save/duplicate/export YAML, discard changes/unsaved confirmation |
| Templates | Reference template gallery with tags/outputs; **Open project** saves `projects/<key>.yaml`; **Use template** loads an unsaved draft |
| Model metadata | Edit title, description, authors, assumptions and citations while preserving unknown metadata/settings/scenarios on save |
| Model graph authoring | Add/select/rename/delete nodes; inputs, distributions with parameters/truncation/preview, output formulas, registered operations with mapped inputs and rowwise toggle; formula validation and variable picker; undo/redo; DAG preview and validation panel |
| Fitting | Upload CSV/TSV/TXT/XLSX/XLSM in memory, choose target/candidates/method/seed/AD samples, inspect ranked fits and create a distribution node from a fit |
| Correlations | Select distribution nodes, edit symmetric Spearman matrix, validation/PSD warnings, live heatmap, save/edit/remove correlation groups |
| Run | Model path, output directory, seed, nsim, sampler, chunk size, output subset, validation gate, background run, live progress/status, cancellation and result summary |
| Saved results | Discover/open saved runs from workspace manifests, restore summary without re-running, inspect checksum/model hash/model version |
| Dashboard | Summary/uncertainty/convergence table and chart, distribution chart kinds (histogram/density/CDF/exceedance) with threshold, risk/stoplight tables, local sensitivity/tornado tables, CSV/PNG downloads and dashboard export |
| Scenario comparison | Run declared scenarios from the model linked to the run and inspect summary table/chart |
| Report export | Export an existing UI run through Quarto as HTML/PDF/DOCX with consulting/academic template, audience, branding preset or brand YAML, output directory, Quarto path, overwrite/keep-source, progress/errors and generated-file links |
| Reproducibility export | Create a workspace-confined reproducibility package archive with optional Quarto report inclusion and overwrite control |
| Shell/accessibility/security | Navigation, dark toggle, skip link, focus-visible outlines, reduced-motion CSS, labelled controls, live regions, localhost default/no-auth warning, workspace confinement, optional native window launch via CLI |

## Authoring gaps and dispositions

| ID | Gap | Current state | Tutorial impact | Disposition |
| --- | --- | --- | --- | --- |
| G1 | Model-level settings (`seed`, `nsim`, `sampling` defaults) | Run page overrides seed/nsim/sampler per run, but the model YAML's default settings cannot be edited in Model workspace; saves preserve them as loaded. | Ch 6/11/15 need a model that can be built/edited and exported consistently from the Workbench. | **Implement in P7-08:** add a compact Model settings section (seed, nsim, sampling) with validation and a test checkpoint. |
| G2 | Declared scenario authoring (names, descriptions, weights, input/distribution/settings overrides) | Results can run declared scenarios and compare them, but Model workspace has no scenario editor. | Ch 10 constructs pricing/capacity/bid scenarios and compares them. | **Implement in P7-08 (basic editor):** create/edit/delete named scenarios with input/distribution overrides, description and weight; advanced sweeps remain hybrid. |
| G3 | Parameter sweep authoring/visualization | Scenario stress/comparison exists only via Python `run_scenario_sweep`/CLI; Workbench runs declared scenarios only. | Ch 10 introduces bid/price sweeps as a selection-bias and sensitivity lesson. | **Hybrid bridge:** author/run sweeps in Python or `skrisk scenarios`; inspect/re-run declared scenarios in Workbench. Document expected table/plot and how to save sweep results into YAML scenarios. |
| G4 | Model-level report metadata and report settings | Metadata editor covers title/description/authors/assumptions/citations; report settings (`organization`, `prepared_for`, `units`, `report_settings`, classification/contact/footer defaults) are not editable in Workbench. Report dialog exposes template/audience/branding/brand file. | Ch 13 personalizes reports and explains provenance metadata. | **Implement in P7-08 (core fields):** expose `organization`, `units` and `prepared_for` in metadata/report settings if feasible; **Hybrid bridge** for full `report_settings`/custom YAML and advanced branding. |
| G5 | Custom Python operations/distributions/callables | Workbench can select registered operations from the catalog and edit mappings/rowwise flags, but cannot define a new Python callable/distribution in the browser. YAML referencing custom operations requires the callable to be registered in the process. | Ch 16 extension lab registers a custom rowwise operation/distribution. | **Hybrid bridge:** author/register in Python, document safe registration before launch/serialization, then open/reload the checkpoint YAML where possible. Never imply the UI can edit Python source. |
| G6 | Global Sobol sensitivity | Dashboard shows local sensitivity/tornado; global Sobol is available via Python `Model.sobol_indices`/`sobol_indices` and `skrisk sensitivity --method sobol`. | Ch 9 contrasts local and global drivers and correlation caveats. | **Hybrid bridge:** run Sobol via CLI/Python, inspect exported table/CSV and record interpretation in tutorial/report; no Workbench Sobol panel required for 1.0 tutorial parity. |
| G7 | Calibration/backtesting diagnostics | Python `compare_simulated_observed`/PIT/CRPS/KS/AD/calibration plots have no CLI subcommand or Workbench panel today. | Ch 7 fits data and backtests a held-out sample. | **Hybrid bridge:** run calibration script/notebook in Python, export a table/figure, and optionally include artifacts in a report; document that calibration is a Python analysis path, not a Workbench authoring control. |
| G8 | Extended visualization API (box/violin/pie/bar/scatter/CCDF, themes/configs, chart specs) | Dashboard exposes selected distribution kinds, convergence/tornado/scenario ECharts and PNG/CSV downloads; chart-kind selection is limited. | Ch 12 surveys the full visualization API and themes. | **Hybrid bridge:** create extended plots via Python `PlotTheme`/`plot_*`/`save_figure` with explicit output paths and inspect resulting files; Workbench dashboard remains the interactive chart surface. |
| G9 | Excel/Parquet data import/export and result-format parity | Fitting wizard accepts CSV/TSV/TXT/XLSX/XLSM uploads and dashboard downloads CSV/PNG; result exports expose CSV and optional Parquet via Python API; CLI `fit` reads CSV/TSV/JSON. | Ch 7/11/12 cover CSV/Excel/Parquet workflows and optional extras. | **Hybrid bridge:** use Python `load_excel`/`export_parquet` (requires optional extras) and CLI/data docs; Workbench verifies fitting uploads and dashboard CSV/PNG. |
| G10 | Replay verification and package extraction/verification | Workbench can export a package and reopen saved runs, but `skrisk replay`, `verify_reproducibility_package` and `extract_reproducibility_package` are CLI/Python workflows. | Ch 14 verifies strict replay and package checksums. | **Hybrid bridge:** export from Workbench if desired, then run `skrisk replay`/Python verification and show expected output; no replay button planned for 1.0 tutorials. |
| G11 | Advanced report options: executable academic mode, custom CSL, custom template directory, explicit sections | Report dialog supports packaged template/audience/branding/brand\_file/formats/Quarto path/overwrite/keep-source; `--execute`, `--csl`, custom section lists and `--template DIR` are CLI/Python. | Ch 13 demonstrates normal reporting in Workbench and optional academic executable mode. | **Hybrid bridge:** normal reports in Workbench; advanced academic/citation/executable options via CLI/Python with clear warnings and links to reporting docs. |
| G12 | Run/export workers control | Run page has chunk size but no workers field; service/CLI supports workers for parallel chunk execution. | Ch 6 compares chunking/parallel reproducibility. | **Implement in P7-08 (small field):** add optional workers input to Run page wired to the service; keep `chunk_size` control and validate positive integers. |
| G13 | Shared DAG export and graph-diff visualization in Workbench | Workbench has a read-only DAG preview, but no shared renderer/SVG export or step-diff highlighting. | Tutorial DAG snapshots/diffs and reports need consistent visual language and downloadable assets. | **Delivered (P7-02/P7-03/P7-04):** `P7-02` provides the shared `ModelDAG` layout/renderers; `P7-03` provides `skrisk graph` terminal/Mermaid/SVG/PNG export and `--diff-from` diffs; `P7-04` adds Model structure DAG sections/assets to reports and packages plus Workbench **Download DAG SVG/PNG** actions. Graph-diff highlighting remains CLI-focused and tutorial chapters consume the shared assets. |
| G14 | Schema inspection and migration helpers | CLI `skrisk schema` and Python schema/migration APIs are not exposed as Workbench panels; YAML save/validation is available. | Ch 11/16 show schema JSON and legacy migration. | **Hybrid bridge:** use `skrisk schema`/Python API and document migration lab; no UI schema browser planned for 1.0. |
| G15 | Full model input-data/external-file and lockfile configuration | Workbench loads YAML models and browser-uploaded YAML; external CSV data references, `lockfile_path`/`input_data_files` and reproducibility package advanced options are authored in YAML/CLI/Python. | Ch 7/14 cover data hashes/external inputs and package contents. | **Hybrid bridge:** author in YAML/Python, validate/open in Workbench; record hashes and expected package contents; optional extras documented. |

## Parity implementation plan for tutorials

**P7-08 implementation targets (small, high-value UI controls):**

1. G1 model settings (`seed`, `nsim`, `sampling`);
2. G2 basic declared-scenario editor;
3. G4 core report metadata fields (`organization`, `units`, `prepared_for`);
4. G12 optional workers field in Run controls.

These changes require NiceGUI user/browser tests, validation error coverage and screenshot updates in the UI guide.

**Documented hybrid bridges (tutorial must show exact commands/scripts):**

- G3 parameter sweeps; G5 custom callables; G6 Sobol; G7 calibration; G8 extended visualization; G9 Excel/Parquet; G10 replay/package verification;
- G11 advanced academic/citation report options; G14 schema/migration; G15 external input/lockfile/advanced package options.

**Separately planned visualization infrastructure:**

- G13 shared DAG renderer/export/diff, delivered by the DAG visualization issues (P7-02/P7-03/P7-04), not P7-08.

## Tutorial authoring rules derived from this audit

- Every chapter's **Workbench path** must say whether the step is direct authoring, direct inspection/run, or a hybrid handoff.
- If a step is hybrid, show the exact YAML/Python fragment, where to save/load it, the Workbench page that consumes it, and how to verify the result.
- Do not instruct users to click controls that do not exist; if P7-08 adds a control, update this audit and the capability matrix in the same change.
- Keep the Workbench, CLI and Python paths equivalent at the checkpoint level: same model graph/result checksum where deterministic, and clear explanation when an advanced capability intentionally differs.
