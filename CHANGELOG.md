# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Versioned report data contract and packaged Quarto project template
  (P4-01): `skrisk.reporting` (`ReportBundle`, `ReportArtifacts`,
  `build_report_bundle`, `write_report_bundle`, `load_report_bundle`,
  `render_report`, `render_report_bundle`, `copy_report_template`,
  `find_quarto`, `quarto_version`) with contract version `1`, normalized
  metadata/assumptions/bibliography, inputs/distributions/correlations/model
  tables, exact summary/risk/sensitivity/scenario records, deterministic figure
  descriptors and run-manifest provenance/checksums; explicit-directory bundle
  writing with figures/manifest/bibliography; headless Quarto rendering staged
  in temporary directories with `--no-execute`, missing-CLI guidance, custom
  template/branding support, inherited `report` extra for legacy SnakeMD only,
  CI Quarto installation and render smoke job, and reporting guide/API docs.
### Added

- Added the tutorial acceptance and CI verification suite (P7-11, #138):
  `tests/tutorials/` now executes every flagship checkpoint script and
  portable YAML checkpoint with deterministic result/checksum and documented
  numeric-invariant checks, runs all appendix labs, compares Python/YAML
  behavior and exercises the flagship CLI/JSON workflow; verifies SVG/Mermaid/
  terminal DAG snapshots with `--diff-from` highlights plus committed
  screenshots, charts and report artifacts; lints tutorial code fences, links,
  images/alt text, chapter checklist markers, expected checkpoint files and
  stale asset/checkpoint references; and gates optional plot/excel/parquet/
  execute/Quarto/Typst/UI paths with explicit `SKRISK_REQUIRE_*` skip/failure
  behavior. CI adds base/plot/UI/CLI tutorial profiles, report/DAG and
  artifact checks on the Quarto/Typst report job, explicit Workbench user and
  browser E2E tutorial flows, an optional-extras matrix, release triggers and
  required `ci-success` entries; local one-command verification is documented
  as `uv run pytest tests/tutorials`.
- Added an optional MCP server for AI clients: `skrisk mcp` (extra `mcp`,
  module `skrisk.mcp_server`) serves one workspace over stdio with the tools
  `list_catalog`, `list_models`, `read_model`, `validate_model`, `save_model`,
  `run_model`, `summarize_run` and `compare_scenarios`, plus the model JSON
  Schema and example models as resources. Paths are confined to the workspace,
  responses contain statistics instead of samples, and `--max-nsim` limits
  simulations per tool call.
- Made reference-report drift checks platform-portable for raw-array result
  checksums (#138): `scripts/generate_reference_reports.py --check` now masks
  platform-sensitive result checksum hashes while preserving checksum
  structure, normalizes the result-checksum row in generated provenance source
  and validates committed metadata/report checksum consistency separately, so
  CI report jobs do not fail on last-bit libm/CPU differences in Gamma/
  lognormal simulation arrays.
- Added the tutorial acceptance and CI verification suite (P7-11, #138):
  `tests/tutorials/` now executes every flagship checkpoint script and
  portable YAML checkpoint with deterministic result/checksum and documented
  numeric-invariant checks, runs all appendix labs, compares Python/YAML
  behavior and exercises the flagship CLI/JSON workflow; verifies SVG/Mermaid/
  terminal DAG snapshots with `--diff-from` highlights plus committed
  screenshots, charts and report artifacts; lints tutorial code fences, links,
  images/alt text, chapter checklist markers, expected checkpoint files and
  stale asset/checkpoint references; and gates optional plot/excel/parquet/
  execute/Quarto/Typst/UI paths with explicit `SKRISK_REQUIRE_*` skip/failure
  behavior. CI adds base/plot/UI/CLI tutorial profiles, report/DAG and
  artifact checks on the Quarto/Typst report job, explicit Workbench user and
  browser E2E tutorial flows, an optional-extras matrix, release triggers and
  required `ci-success` entries; local one-command verification is documented
  as `uv run pytest tests/tutorials`.
- Added appendices and labs (P7-10, #137): a distribution zoo covering all 17
  registered distributions with parameters, moments, truncation, plots,
  serialization and use cases; a safe expressions and operations lab covering
  all 25 registered operations, every safe operator/function/constant, mapped
  inputs, vectorized vs row-wise semantics and common errors; an extensions lab
  using `register_distribution`, `register_operation`/`OperationSpec` and a
  custom row-wise callable with deterministic injected `rng`, including
  Python/YAML registration caveats and pre-1.0 plugin limits; a CLI cookbook for
  all commands, JSON/exit codes, artifacts, replay and bounded report/export
  workflows; and a legacy `RiskProject` migration lab with deprecation-warning
  capture, before/after exercise and unsupported-conversion checks. Added five
  standalone deterministic checkpoints under
  `examples/tutorials/appendices/checkpoints/`, appendix navigation and LLM
  docs sections, coverage/parity links, inbound tutorial/guide/API links, and
  docs plus checkpoint/behavior/determinism tests.
- Authored the Riverbend Coffee flagship tutorial chapter 15 (P7-09, #136): a
  complete screenshot-rich Workbench walkthrough covering launch/options
  (localhost, workspace, optional native window), Home/Model/template
  gallery/starter flow, metadata/model-settings/scenario editors, node types,
  formula validation and variable picker, distribution picker/live preview,
  fitting wizard, correlation editor/heatmap, save/open/duplicate/export YAML
  and path-confinement errors, Run controls/progress/cancellation/workers,
  Results saved-run reopen/convergence/distribution/risk/stoplight/sensitivity/
  tornado/scenario comparison and CSV/PNG downloads, report dialog
  HTML/PDF/DOCX branding/template/audience/progress/errors/links, and
  reproducibility package export/access/replay checks. Added current
  Workbench screenshots (`workbench-*-step-15.png`), deterministic model-hash/
  result-checksum comparison guidance with cross-platform-safe assertions, a
  complete manual UI checklist, accessibility/keyboard/native-window and
  local-first security verification, and NiceGUI user plus browser E2E tests
  for the full tutorial workflow; updated tutorial index/navigation,
  capability matrix, parity audit and UI guide.
- Closed the Workbench authoring parity gaps required by the flagship
  tutorials (P7-08, #135): Model workspace **Model settings** for default seed,
  `nsim` and sampler with validation and Run-page prefill; metadata editor
  fields for `organization`, `prepared_for` and `units` (plus schema/report
  support for `prepared_for`); **Scenario editor** to create/edit/rename/delete
  validated declared scenarios with descriptions, non-negative weights and
  input/distribution/settings override mappings in undo/redo history; and the
  Run page **Workers** control wired to `ApplicationService.run_model` with
  positive-integer validation, manifest recording and deterministic checksum
  parity. Added shared service APIs and tests for model settings, scenario
  authoring and extended metadata; updated the parity audit, capability matrix,
  UI guide, affected tutorial hybrid notes and Workbench screenshots; and added
  NiceGUI user plus browser E2E coverage for the parity paths.
- Authored the Riverbend Coffee flagship tutorial chapters 11-14 (P7-07):
  consolidated final Python/YAML reference model and template-gallery entry;
  portable YAML/JSON Schema/CLI workflow with exit codes, JSON automation,
  canonical hashing and CSV/Excel/Parquet data paths; headless visualization
  themes/configurations, chart specifications and ten chart kinds plus
  committed CSV/dashboard exports; versioned report bundle contract, Riverbend
  branding, citations/bibliography, Quarto HTML/PDF/DOCX consulting report and
  academic/executable-mode guidance; and run manifests, strict replay,
  reproducibility package export/extract/verify and committed package with
  citations and checksums. Added checkpoint scripts for steps 11-14, committed
  report and reproducibility artifacts with `reference-metadata.json` checksums,
  docs charts/report preview/Workbench screenshots, artifact generator
  `scripts/generate_tutorial_artifacts.py --check`, bundle-logo resolution fix,
  replay environment snapshots resolving the lockfile from the loaded model's
  source directory, navigation/index/changelog updates, and
  CLI/export/report/reproducibility/Workbench tests.
- Authored the Riverbend Coffee flagship tutorial chapters 5-10 (P7-06):
  correlated inputs with target/achieved Spearman diagnostics and correlation
  editor heatmap; sampling strategy comparison, batch-means convergence,
  chunk/worker invariance and cancellation; weather/weekend-normalized 2024
  training and 2025 holdout demand fixtures, MLE/moments candidate fitting,
  frozen Normal parameters and PIT/calibration/CRPS backtesting; lower-tail
  VaR/CVaR, target/exceedance probabilities and stoplight bands; local/tornado
  sensitivity plus global Sobol indices with correlation and row-wise RNG
  warnings; and declared base/second-cart/festival-quote/rainy scenarios with
  weights, dominance, weighted mixtures and a festival quote sweep. Added
  standalone Python and matching portable YAML checkpoints for steps 5-10,
  deterministic demand-fixture generator and provenance, generated full/diff
  DAG assets, charts and real Workbench screenshots (correlation editor,
  fitting wizard, convergence, risk, sensitivity and scenario comparison),
  navigation/index/changelog updates, and checkpoint/docs/statistical
  verification tests.
- Authored the Riverbend Coffee flagship tutorial chapters 0-4 (P7-05):
  tutorial setup, learning tracks, conventions and final-DAG tour in chapter 0;
  deterministic monthly profit baseline in chapter 1; first uncertainty with
  truncated continuous, discrete and proportion distributions in chapter 2;
  safe expressions, capacity, served/lost sales, spoilage and profitability
  indicators in chapter 3; and the row-wise festival contract with ragged
  competitor bids, built-in operations and combined profit in chapter 4.
  Added standalone Python and matching portable YAML checkpoints under
  `examples/tutorials/coffee_cart/checkpoints/`, deterministic synthetic
  historical sales data with generator and provenance documentation, generated
  terminal/SVG/Mermaid full and `--diff-from` DAG assets, Workbench screenshots
  for each modeling step, navigation updates, and docs/checkpoint/data/DAG
  verification tests.
- Embedded shared model DAG diagrams in report bundles, Quarto templates and
  the Workbench (P7-04): additive optional `model_dag` descriptor in report
  bundles/`report.json` (title, caption, alt text, legend, node/edge counts,
  validation, staged asset paths and provenance; version 1 backward
  compatibility); deterministic print-friendly `model_dag.svg` and raster
  `model_dag.png` assets staged at report root, `figures/` and
  `quarto-source/` and in reproducibility packages; new `model_dag` **Model
  structure** section with accessible figure caption/alt text, visual-language
  legend, node type summary, model structure table, validation issues and
  provenance note in consulting, technical and academic reports;
  suppression/configuration through model report settings, brand files,
  `include_model_dag=`/`model_dag=` options and `--model-dag/--no-model-dag`
  CLI flags; Workbench **Download DAG SVG/PNG** actions using the shared
  renderer; report/package/UI/integration tests and documentation updates.
- Added the `skrisk graph` CLI command (P7-03): friendly Unicode/ASCII
  terminal DAG by default, explicit Mermaid/SVG/PNG export paths, `--title`,
  `--theme light|dark|brand`, `--show-params/--no-params`,
  `--compact/--expand`, `--json` metadata/stats payload and no implicit file
  writes (PNG requires `--output`); added `--diff-from PREVIOUS.yaml` DAG diff
  mode with added/removed/changed/unchanged node and edge highlighting, ghost
  removals, diff legend/readable change summary and structured diff payload;
  shared `diff_model_dags` API, `GraphArtifacts`/`render_model_graph_file`
  service layer, actionable validation/error handling, CLI docs, tutorial
  authoring/checkpoint usage examples, `scripts/generate_tutorial_dags.py` for
  deterministic checkpoint DAG/diff asset generation and comprehensive
  CLI/diff tests.
- Added the shared deterministic model DAG representation and dependency-free
  renderers (P7-02): `skrisk.dag` exposes `build_model_dag`/`ModelDAG` with
  `ModelDAGNode` and `ModelDAGEdge` payloads, deterministic left-to-right
  layered layout with routed edge paths, node kinds/parameters/formulas/
  operation mappings/rowwise/output badges/units/validation state, title,
  metadata, legend and optional validation summary; renderers produce
  Unicode/ASCII terminal graphs, Mermaid flowcharts, accessible theme/print
  SVG and Matplotlib PNG with `show_params`, `compact`, `theme` and
  `include_validation` options; `build_model_graph`/`ModelGraph` remain
  compatibility aliases and the Workbench `DagCanvas` now consumes the shared
  payload geometry, shapes and badges; added model DAG guide/API docs, golden
  renderer tests, escaping/layout/renderer coverage and docs matrix updates.
- Added report export, template gallery, UI documentation and accessibility/E2E
  coverage (P5-06): Results/Export report export dialog invoking the shared
  Quarto renderer for HTML/PDF/DOCX with consulting/academic templates,
  audience selection, branding presets or workspace brand YAML, output path,
  optional executable/overwrite/source controls, live progress/error feedback
  and generated-file links, backed by `render_run_report`,
  `ApplicationService.render_report`/`run_report`, `report_export_options` and
  `report_branding_preset` with missing-Quarto guidance; runnable reference
  template gallery metadata (`ModelTemplate` category/tags/outputs/node count/
  seed/nsim, `create_template_project`, `camera_warranty.yaml`) with explicit
  unsaved-template and saved `projects/<key>.yaml` project flows plus Run page
  prefill; optional NiceGUI native-window launch (`--native`,
  `--window-size`, `launch_ui(native=..., window_size=...)` with pywebview
  guidance); UI guide screenshots, local-first security notes and
  accessibility/keyboard documentation; focus-visible styling, skip link,
  accessible labels/live regions and reduced-motion support; the scikit-risk
  logo, favicon and red/orange/navy brand palette across the GUI and charts
  with aspect-ratio-safe logo rendering in the shell and report templates; and
  NiceGUI Screen browser E2E workflow/accessibility tests with CI/nightly
  browser documentation.
- Added the cancellable run dashboard with live progress, convergence and
  interactive results analysis (P5-05): Run page controls for model path,
  output directory, seed, simulation count, sampler, optional outputs and chunk
  size, validated before launch and executed through `skrisk.services` in a
  background worker (`run.io_bound`) with thread-safe `RunProgressTracker`
  progress snapshots, live progress bar/status, `Cancel simulation` handling
  `SimulationCancelled` and clear error notifications while keeping the event
  loop responsive; Results page saved-run discovery/reopening via
  `list_workspace_runs`/`open_run_artifacts` reconstructing results from
  persisted manifest/results payload and `all_samples.csv` with checksum
  verification and manifest model-version linking; deterministic
  `build_result_dashboard` payloads matching core analytics for summary
  uncertainty/convergence diagnostics, risk/VaR/CVaR metrics, stoplight bands,
  local sensitivity and tornado data; histogram/density/CDF/exceedance/tornado
  PNG charts via core visualization APIs (`build_result_chart`); interactive
  ECharts convergence/tornado/scenario views and scenario comparison through
  `ApplicationService.compare_scenarios`; CSV/PNG downloads and dashboard
  exports (`result_dashboard_csv`, `export_result_dashboard`); persisted
  `all_samples.csv` alongside unchanged `samples.csv`/manifest/results outputs;
  service, progress/cancellation, saved-run round-trip, dashboard/export and
  UI flow tests plus UI workbench documentation.
- Added the distribution picker with live PDF/CDF previews, fitting wizard and
  correlation matrix editor (P5-04): registry-fed distribution editor forms for
  every built-in distribution with JSON/YAML parameter inputs, optional
  truncation controls, inline validation errors and live ECharts PDF/PMF/CDF
  previews; in-memory CSV/TSV/TXT and XLSX/XLSM fitting wizard uploads with
  column selection, candidate multiselect, MLE/moments, deterministic seed and
  AD Monte Carlo options executed off the UI event loop (`run.io_bound`),
  ranked FitResult table (AIC/BIC/KS/AD/parameters/warnings) and one-click
  distribution-node creation with recorded fit provenance; correlation matrix
  editor with distribution-node selection, symmetric matrix grid, validation
  for node membership/duplicates/overlap/symmetry/unit diagonal/bounds/PSD,
  discrete and unsupported-margin warnings, live ECharts heatmap, save/edit/
  remove groups with undo history; shared `skrisk.services` APIs
  (`preview_distribution`, `inspect_fit_upload`, `fit_uploaded_data`,
  `create_distribution_node_from_fit`, `validate_model_correlation`,
  `validate_correlation_matrix_editor`, `set_model_correlation_group`,
  `remove_model_correlation_group`, `list_model_correlations`,
  `fit_candidate_distributions`, `fit_default_candidates` and
  `ApplicationService` wrappers); service, validation, upload/preview and UI
  flow tests plus UI workbench documentation.
- Added the model structure editor, formula validation and read-only DAG
  preview (P5-03): Python/NiceGUI forms to add, rename, configure and remove
  input, distribution, formula, registered-operation and output nodes with
  dependencies, distribution types/parameters/truncation, rowwise options,
  input value parsing and safe formula editor variable picker/mapping/inline
  validation; live cycle, invalid-edge, missing-reference and node-level
  validation updates in the panel and graph; undo/redo toolbar and
  Ctrl+Z/Ctrl+Shift+Z/Ctrl+Y shortcuts with bounded model snapshot history;
  accessible keyboard/focus support for core actions and graph node selection;
  custom Vue/SVG `DagCanvas` component with Python-computed auto-layout and
  `selectNode` events (packaged local JS, no Node build chain); shared
  `skrisk.services` editor APIs (`list_model_nodes`, `model_node_view`,
  `add_model_node`, `replace_model_node`, `rename_model_node`,
  `remove_model_node`, `validate_formula_expression`, `build_model_graph`,
  `operation_catalog`, `ModelEditHistory`, value parsing/formatting and
  `ApplicationService` wrappers) including dependency/scenario/correlation
  reference updates on rename and explicit-save-only persistence; ADR-0008
  documenting the graph-canvas spike outcome (read-only preview vs
  drag-editing); form-based Miller-model construction, formula/cycle, undo/redo
  and graph-selection UI tests plus service-layer tests and docs.
- Added the project model workspace and validation panel (P5-02): workspace
  file listing, starter/reference templates, open/import from local workspace
  or browser upload, metadata editor (title, description, authors, assumptions,
  citations) tied to the model schema, explicit safe save/duplicate/export YAML
  flows with atomic writes, unsaved-change confirmation dialogs, node/path-level
  validation panel displaying `Model.validate()` issues and blocking simulation
  runs for invalid models. Added shared `skrisk.services` workspace helpers
  (`create_model_document`, `import_model_document`, `save_model_document`,
  `duplicate_model_document`, `export_model_yaml`, `update_model_metadata`,
  `list_workspace_models`, `list_model_templates`, `validate_model_yaml`) with
  workspace-confined paths and no writes outside explicit save/duplicate
  actions, plus service/UI/upload/download/confirmation tests and documentation.
- Added the local-first NiceGUI UI architecture and application shell (P5-01):
  ADR-0007 documenting the NiceGUI choice, alternatives (Reflex, Flet, Panel,
  Streamlit, Dash, Solara, Taipy, FastAPI+React) and service/UI/Vue-component
  boundaries, linked from the tooling decisions; optional `ui = ["nicegui>=4.2"]`
  extra; `skrisk.ui` package with theme/navigation/pages (Home, Model, Run,
  Results, Export), error notifications and localhost-only binding default
  (`127.0.0.1`, explicit `--allow-remote` opt-in with warning); `skrisk ui` CLI
  command with clear missing-dependency guidance and clean shutdown;
  UI-independent application service layer additions (`ApplicationService`,
  `open_model_file`, `summarize_result`, `resolve_safe_path`) shared with the
  CLI and enclosing UI paths in a workspace with traversal/URL/symlink/suffix
  safeguards; NiceGUI pytest fixture shell tests, subprocess launch/shutdown
  smoke test, service-layer unit tests and dedicated UI CI job; docs for
  `uv sync --extra ui`, `uv run skrisk ui` and `skrisk ui` options.
- Added the academic manuscript template and opt-in executable Quarto mode
  (P4-07): packaged `skrisk/templates/quarto/academic/` template with
  title/abstract, introduction, methods with model provenance, results with
  cross-referenced tables/figures, discussion, conclusions, reproducibility
  appendices and citeproc bibliography; `.bib` and CSL (`csl=`, `--csl`)
  integration merging model/run-manifest citation metadata; `audience="academic"`
  / `template="academic"` selection and `copy_report_template(...,
  template="academic")`; `executable=True` / `skrisk report --execute` opt-in
  Jupyter-kernel replay in the project uv environment with the optional
  `execute` extra (`ipykernel`, `nbclient`, `nbformat`) while default rendering
  remains `--no-execute` and precomputed; sample Miller academic manuscript
  HTML/PDF/DOCX artifacts, source generator and docs gallery downloads; academic
  template variables, executable-mode freeze/caching guidance and Typst vs LaTeX
  PDF-engine limitations documented in Zensical docs and covered by unit,
  integration and docs tests.
- Published reference Quarto reports and example gallery artifacts (P4-06):
  deterministic `scripts/generate_reference_reports.py` regenerates and checks
  Miller (HTML/PDF), camera warranty (PDF), retirement planning (PDF), selling
  condos (PDF) and March Madness (PDF) reference reports with fixed seed,
  `nsim`, timestamps, result checksums, manifests, citation metadata,
  `reference-metadata.json` hashes, source copies, complete `quarto-source/`
  bundles, preview images, `examples/reports/index.json` and downloadable
  `docs/assets/reports/` copies; English and Spanish gallery pages include
  previews, interpretation notes, source links, licensing/citation statements
  and regeneration instructions; CI report job runs `--check` to detect artifact
  drift, with unit/integration coverage for registry/artifacts/links/drift and
  deterministic regeneration.
- Expanded Zensical documentation (P4-05): Diátaxis tutorials for the first
  model, distributions, correlations, sensitivity, scenarios and CLI/output;
  how-to guides for fitting, reports, reproducibility and RiskProject
  migration; theory pages with formulas and references for Monte Carlo,
  deterministic RNG streams, copulas/correlations, VaR/CVaR, Sobol and
  convergence; expanded mkdocstrings API reference covering every top-level
  public name; example gallery with runnable models and a downloadable
  pre-rendered Miller Quarto report; maintained explicit Spanish navigation;
  local `uv run zensical serve`/strict-build workflow; search, offline search,
  `llms.txt`/`llms-full.txt`, MathJax/Arithmatex and mike version-selector
  configuration; and versioned GitHub Pages deployment for main, tags and
  releases using the official Pages actions plus a `docs-versions` artifact
  branch, with structural documentation tests.
- Academic reproducibility package export (P4-04): `skrisk export` and
  `export_reproducibility_package`/`build_reproducibility_package` create
  deterministic path-safe zip/tar/tar.gz archives containing canonical model
  YAML, run manifest, environment snapshot with `uv export --frozen`
  requirements/lockfile copies, input-data hashes and permitted/hash-verified
  copies (skipping secret-looking, unsafe, missing or oversized files with
  warnings), summary/risk/sample/result tables, Quarto source and rendered
  report, `README.md` with exact `uv`/`skrisk` replay/simulation/report commands
  and expected outputs, `CITATION.cff`/`CITATION.bib`/`citations.json`, and
  checksummed `package-manifest.json`/`checksums.sha256`; adds `verify_reproducibility_package`,
  `extract_reproducibility_package` with ZIP-slip/path-traversal/link guards,
  explicit `--overwrite/--no-overwrite` (default protected), `--no-report`,
  `--no-samples`, `--no-input-files`, `--max-input-file-bytes`, deterministic
  archive metadata from the manifest timestamp, CLI/bundle/package tests, and
  academic appendix/consulting handover documentation.
- Consulting-grade report content and branding templates (P4-03):
  reusable Quarto sections for cover, executive summary, scope/methodology,
  assumptions/limitations, data provenance, distributions, correlations,
  convergence diagnostics, results summary, risk metrics/stoplight,
  sensitivity/tornado, scenario comparison, figures, provenance, appendices
  and references; `audience="consulting"|"technical"` presets and explicit
  ordered `sections` selection (`all`/aliases) plus `outputs` selection and
  `stoplight_thresholds`; configurable branding via `brand.yml`/`brand_file`
  (`report.logo`, colors, typography, contact, footer, classification) with
  packaged scikit-risk logo/red-orange-navy/Source Sans Pro-style theme and
  automatic logo staging; optional-section placeholders; parsed-HTML/JSON
  component tests and refreshed Miller reference consulting report example;
  CLI `--audience`, `--sections`, `--outputs` and stoplight options.
- Quarto HTML/PDF/DOCX report rendering (P4-02): Python `formats`
  (`html`, `pdf`, `docx`, comma-separated or `all`) and `pdf_engine`
  (`typst` default, optional `latex`/xelatex/lualatex/tectonic) options,
  `brand_file` overrides, single staged multi-format render with
  deterministic `SOURCE_DATE_EPOCH`, Quarto version validation
  (`>= 1.6.0`), missing-Typst guidance, report bundle metadata/bibliography
  sections, self-contained HTML/offline figures, embedded DOCX/PDF figures and
  tables, `skrisk report` CLI (model or `--bundle` input, `--format`,
  `--template`, `--brand`, `--json`) and `skrisk.services.run_report`;
  Typst installation in the Quarto CI smoke job and integration coverage for
  HTML, PDF and DOCX outputs.
- v2 `Model` API with topological single-pass evaluation, cycle/dependency
  validation, deterministic repeated runs, `SimulationResult` and a quickstart
  example (`examples/model_quickstart.py`).
- Deterministic per-node `SeedSequence` RNG streams derived from the model seed
  and node name, chunk/prefix-invariant block sampling, seed inspection/export
  helpers and `Model.replay()`, documented in ADR-0002.
- Chunked vectorized `SimulationRunner` with chunk-size-invariant results,
  `ProgressEvent` callbacks and cancellation, optional `memory_limit_bytes`
  chunk sizing, and per-node metadata/run configuration stored on
  `SimulationResult`.
- Row-wise operations/outputs (`rowwise=True`) with per-observation RNG
  injection via `rng`, ragged/object intermediate arrays, mixed vectorized
  evaluation, a Miller bidding reference example/guide and validation errors
  for misuse.
- Immutable distribution registry independent of models with Normal, Uniform,
  Triangular, PERT, Lognormal, Beta, Gamma, Weibull and Exponential
  distributions, moments/pdf/cdf/ppf/sample, lower/upper truncation with
  inverse-CDF and rejection fallback, dict serialization and a plugin
  registration hook.
- Discrete, categorical, empirical and histogram distributions (Binomial,
  Poisson, NegativeBinomial, Geometric, DiscreteValues, Categorical, Empirical,
  Histogram) with probability-vector validation/normalization warnings,
  dtype-preserving sampling and serialization.
- Distribution fitting and goodness-of-fit diagnostics (`skrisk.fit`) with
  MLE/method-of-moments fitting for supported built-ins, AIC/BIC/log-likelihood
  ranking, KS, Anderson-Darling (deterministic Monte Carlo p-values) and
  chi-square diagnostics, parameter standard errors, structured
  `FitResult`/`FitResults` objects and invalid-data validation.
- Serializable operation registry (`@operation`/`register_operation`, built-ins
  including arithmetic, math, NPV/IRR helpers) and a safe AST-based expression
  DSL (`skrisk.expressions`) with vectorized arithmetic, comparisons, boolean
  logic, conditionals, math/finance functions and node references; dangerous
  constructs are rejected before evaluation and legacy `RiskProject` resolves
  operations through the registry without relying on graph object methods.
- Correlated stochastic-node sampling with target Spearman correlation
  matrices, positive-semidefinite validation, Gaussian copula marginal
  inversion for continuous distributions, Iman-Conover rank adjustment for
  discrete/general marginals, deterministic blockwise joint streams and
  achieved-correlation diagnostics recorded on simulation results.
- Migrated runnable v2 reference examples: Miller bidding with row-wise
  competing bids, safe formulas and explicit output paths, a complete camera
  warranty model using gamma/lognormal distributions and formulas, integration
  tests for determinism/headless execution, updated README/notebook legacy
  API guidance, and an HTML report script for validating rendered examples.
- Structured `SimulationResult.summary()` analytics with mean, sample standard
  deviation, extrema, median, configurable percentiles, skewness, kurtosis,
  valid/missing counts, batch-means and deterministic bootstrap confidence
  intervals for means and quantiles, effective sample size, running-mean and
  batch-mean convergence diagnostics, DataFrame/JSON serialization and explicit
  discrete/boolean/categorical conventions.
- Local sensitivity analysis on `SimulationResult`: Spearman/Pearson
  associations, standardized regression coefficients, covariance-decomposition
  variance contributions, conditional expectations and conditional variance
  contribution/correlation ratios, factor-role separation for inputs, random
  and intermediate nodes, deterministic quantile-swing tornado data tables,
  structured warnings for discrete/boolean/nonlinear/degenerate cases and
  DataFrame/JSON serialization.
- Risk metrics on `SimulationResult`: upper/lower-tail VaR and CVaR/expected
  shortfall at configurable confidence levels, strict/inclusive exceedance and
  target/profit probabilities, CDF/percentile queries, confidence-interval
  tables, structured multi-node `RiskMetricsResult` with labels/units/metadata
  and stoplight threshold probability tables with JSON/DataFrame output.
- Variance-reduction sampling strategies for `Model` and `SimulationRunner`:
  Latin Hypercube Sampling and randomized quasi-Monte Carlo (scrambled
  Sobol/Halton via SciPy) with per-node deterministic streams, chunk-consistent
  results, marginal inverse-CDF support, correlated-input handling, sampling
  metadata/manifests and replay support.
- Global variance-based sensitivity analysis (`Model.sobol_indices` /
  `skrisk.sobol_indices`): Saltelli first-order and Jansen total-effect Sobol
  indices with documented `N * (d + 2)` budgets, reproducible scrambled QMC
  designs, deterministic bootstrap standard errors/confidence intervals,
  convergence checkpoints, warnings for correlated/stochastic/held-out cases
  and DataFrame/JSON serialization.
- Headless-first result visualization API (`SimulationResult.plot`,
  `histogram`, `density`, `plot_cdf`, `plot_exceedance`/`plot_ccdf`, `box`,
  `violin`, `pie`, `bar`, `scatter`, `tornado_chart`, and `skrisk.visualization`
  functions) returning Matplotlib figures with deterministic themes, per-node
  configuration, explicit output paths, clean figure closure, JSON-friendly
  chart specifications and discrete/boolean/tornado chart support; legacy
  `RiskProject.generate_histogram`/`generate_piechart` now delegate with
  deprecation warnings and no Seaborn requirement.
- Named scenario and strategy comparison (`skrisk.scenarios`): input,
  distribution-parameter and model-setting overrides with weights, validated
  deterministic runs on model clones, scenario metadata/manifests, side-by-side
  summary/risk/target/CDF/exceedance/stoplight/stochastic-dominance and weighted
  comparison tables, parameter sweeps (`Model.run_scenario_sweep`) and a Miller
  bid-sweep example.
- Simulated-vs-observed backtesting and calibration utilities
  (`skrisk.calibration`, `skrisk.backtesting`,
  `SimulationResult.compare_observed`): deterministic summary/quantile
  comparison tables, empirical PIT values and uniformity/calibration checks,
  two-sample KS/Anderson-Darling tests, discrete goodness-of-fit diagnostics,
  empirical CRPS and KDE log scores, structured JSON-serializable
  `ComparisonResult` warnings, and headless PIT/calibration/CDF plots.
- Optional process-based parallel chunk execution for `Model.run`,
  `SimulationRunner` and scenario runs (`workers` argument; default
  single-process): deterministic bit-for-bit-identical results across worker
  counts, auto-sized chunks when `chunk_size` is omitted, snapshot memory-limit
  handling, deterministic progress/cancellation with pool termination,
  worker BLAS/OpenMP thread capping, cross-platform start-method selection and
  sequential fallback diagnostics for unpicklable models.
- Parallel performance/memory benchmark helpers (`skrisk.benchmarks`) and a
  runnable `benchmarks/parallel_benchmark.py` script with representative
  vectorized and row-wise workloads.
- "Investing for Retirement" textbook reference example
  (`examples/retirement_planning.py`; Albright, Winston & Zappe, *Data Analysis
  and Decision Making with Microsoft Excel*, 4th ed., Example 16.6, §16.3.3,
  p. 1014) using the v2 `Model` API, damped historical scenarios, safe formulas,
  deterministic RNG, real final-cash risk metrics, strategy comparison, an
  explicit-output histogram, integration tests and documentation including an
  examples gallery entry.
- "Selling Condos at Blackstone Development" textbook reference example
  (`examples/selling_condos.py`; Albright, Winston & Zappe, 4th ed.,
  Example 16.9, §16.4.2, p. 1030) using the v2 `Model` API, Poisson monthly
  demand, inventory and all-or-nothing bonus rules, safe NPV/bonus formulas,
  deterministic benchmark, risk metrics, three-panel explicit-output summary
  plot, integration tests and documentation/gallery entry.
- "March Madness" textbook reference example (`examples/march_madness.py`;
  Albright, Winston & Zappe, 4th ed., Example 16.11, §16.5.2, p. 1039) using
  the v2 `Model` API, 64-team 2009 NCAA bracket with Normal point spreads,
  deterministic rowwise RNG, champion/finalist/semifinalist outputs and
  tallies, rating-advantage formula, validation, three-panel explicit-output
  summary plot, integration tests and documentation/gallery entry.
- Versioned portable YAML model files and generated JSON Schema validation
  (`skrisk.schema`, `skrisk` CLI `schema` command): format version 1 covering
  metadata, inputs, truncated distributions, formulas, registered operations,
  outputs, correlations, scenarios and report settings; safe YAML loading with
  duplicate/non-string key and Python-tag rejection; node- and path-level
  validation errors; `Model` dict/YAML round-trip methods; migration hooks;
  checked-in `skrisk/schemas/model-v1.schema.json` with CI freshness check;
  reference `examples/models/miller.yaml` and
  `examples/models/correlated_scenarios.yaml` files; and portable-model
  documentation guide/API reference.
- Canonical model hashing and provenance metadata support: deterministic
  SHA-256 `Model.model_hash`/`Model.canonical_hash()`, `canonical_model_dict`,
  `canonical_model_json`, `canonical_model_hash`/`model_hash` over
  order-independent canonical JSON including schema version, distributions,
  formulas, operations, outputs, correlations, scenarios and metadata; stable
  across YAML formatting/key/node/correlation-group order and numeric literal
  variations; expanded metadata validation for `author`, `created` and
  `updated` provenance fields; and round-trip, hash-stability and
  missing-operation tests for Python-defined and YAML models.
- CSV/XLSX data import and result export utilities (P3-07):
  `skrisk.data.load_data`/`load_csv`/`load_excel` with pandas validation,
  source→target column mapping, missing-value raise/drop/fill policies,
  dtype/required-column/min-row checks, sheet selection, deterministic
  file/data/column SHA-256 hashes and `LoadedData` manifest entries;
  `Model.run(input_data=...)` records external file/column hashes in
  `input_data.files`/`hashes` matching loader hashes; `skrisk.export` and
  `SimulationResult.export_*` write explicit deterministic tidy CSV/Parquet
  sample tables, summaries, optional VaR/CVaR risk metrics, metadata JSON and
  optional manifests; optional `excel`/`xlsx` (`openpyxl`) and
  `parquet`/`arrow` (`pyarrow`) extras with actionable install errors; fixture
  CSV/XLSX tests and data import/export documentation.
- Analytics, fitting and scenario CLI workflows (P3-06): `skrisk sensitivity`
  (local/tornado/global Sobol with `--seed`/`--nsim`/`--sampler`, JSON/CSV
  exports and Rich tables), `skrisk fit` (CSV/TSV/JSON sample loading,
  candidate selection, MLE/moments, AIC ranking, JSON/CSV exports and Rich
  tables), `skrisk scenarios` (declared or JSON/YAML scenario definitions,
  summary CSV/JSON and verifiable scenario manifests), and `skrisk replay`
  verification of manifests produced by `skrisk run`; shared service functions
  in `skrisk.services`, copy-paste consulting/academic workflow documentation,
  and integration tests for structured outputs and error handling.
- Typer/Rich command-line interface (`skrisk`, also `python -m skrisk`) with
  shared `skrisk.services` layer: `init` starter-model scaffolding, `validate`
  with node-level readable errors and nonzero invalid exit status, `run` with
  explicit `--output` directory writing `manifest.json`/`results.json`/
  `summary.csv`/`samples.csv` and respecting `--seed`/`--nsim`/`--sampler`/
  manifest/chunk/worker settings, `list-distributions`, `schema` and `replay`;
  Rich tables/progress and non-interactive `--json` output; stable exit codes
  (0 success, 1 operational/validation error, 2 usage error); and CLI tests
  through Typer runner and subprocess/module/console-script entry points.
- Stable public Python API and `RiskProject` compatibility shim (P3-04):
  documented top-level import surface with sorted `skrisk.__all__`,
  `skrisk.__version__`, PEP 561 `py.typed` marker, annotated public callables
  and NumPy-style docstrings; explicit typed DataFrame accessors replacing
  dynamic `__getattr__` forwarding on result wrappers; removal of the
  `skrisk.analytics` dynamic sensitivity re-export; `DeprecationWarning` with
  replacement/removal-target/migration-guide pointers for `RiskProject` and its
  deprecated plotting/reporting methods; `RiskProject.to_model()` structural
  adapter; public API/versioning and Miller before/after migration guides; and
  API surface/signature/deprecation tests aligned with ADR-0004.
- Versioned JSON run manifests and deterministic replay verification
  (`skrisk.reproducibility`): provenance recorded on every `SimulationResult`
  (canonical or runtime model hash and schema version, seed/`nsim`, sampler
  and chunking/parallel settings, input hashes, environment snapshot with
  Python/platform/package versions and `uv.lock` digest, redacted command line
  and timestamps); per-node/output/overall `skrisk-result-v1` SHA-256 result
  checksums; `result.run_manifest()`, `result.write_manifest()`,
  `Model.run(manifest_path=...)`, scenario comparison manifests,
  `replay_manifest()`/`Model.replay()`/`ReplayVerification` mismatch
  diagnostics, `skrisk replay` CLI with strict-environment verification, and
  reproducibility documentation for academic replication and consulting
  audit trails.
- Structured `Model` validation reports collecting all errors/warnings with
  node context, and an expanded public exception hierarchy (`CycleError`,
  `UnknownDistributionError`, `InvalidParameterError`, `SerializationError`).
- Zensical documentation site skeleton with English home page, mkdocstrings API
  reference, ADR navigation and Spanish documentation under `docs/es/`.
- Architecture Decision Records (ADRs) for v2 architecture, deterministic RNG,
  model format/expressions, API/deprecation policy, docs/reporting toolchain
  and development tooling.
- Project documentation, community files, license, security policy, citation
  metadata, and GitHub issue and pull request templates.
- Roadmap planning kit with milestones, labels and issue definitions.
- Optional dependency extras for plotting (`plot`), reports (`report`),
  Jupyter (`jupyter`) and the future UI (`ui`).

### Changed

- Modernized packaging to PEP 621 (`pyproject.toml`) and adopted uv for
  environments, locking, running tools and builds (Python >= 3.11, development
  pinned to Python 3.15).
- Made `seaborn` and `SnakeMD` optional lazy imports so the core package only
  requires its runtime scientific dependencies.
- Documented the uv-based installation and development workflow.

### Removed

- Legacy `setup.py`, pinned 2022 `requirements.txt`, and copied placeholder
  community documentation.

### Fixed

- Legacy `print_stats` printing, Markdown report generation (paths, string
  `skip`, missing stats, closed files, SnakeMD 2.x support), headless plotting
  without global pyplot state, and explicit output directories for plots.

## [0.1.0] - 2022-05-20

### Added

- Initial pre-alpha prototype of graph-based Monte Carlo simulation and
  risk analysis, examples, notebooks and early documentation.
