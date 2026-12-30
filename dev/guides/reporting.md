# Report bundles and Quarto reports

scikit-risk uses a versioned **report data contract** plus packaged **Quarto project templates** to produce consulting reports and academic manuscripts. Reports consume an already computed `SimulationResult` and run manifest; **default rendering never re-runs simulations or executes code implicitly**. Zensical remains the project documentation site generator, while Quarto is the report and manuscript renderer (see [ADR 0005](<https://qu4nt.github.io/scikit-risk/dev/adr/0005-docs-and-reporting-toolchain.html>)).

The reporting API lives in `skrisk.reporting` and is re-exported from `skrisk`.

## External tools: Quarto and Typst

Quarto is an external binary and is **not** installed by `uv` or `pip`. Reporting requires **Quarto \>= 1.6.0** (the template uses Quarto brand support and native Typst output):

```
# Install from https://quarto.org/docs/get-started/
quarto --version
```

PDF output defaults to Quarto's lightweight **Typst** engine, which requires the external `typst` binary on `PATH`:

```
# Install from https://github.com/typst/typst/releases
typst --version
```

LaTeX is optional. Select it with `pdf_engine="latex"` (or an explicit engine such as `xelatex`, `lualatex`, `tectonic` or `pdflatex`) along with a LaTeX installation, and optionally adjust `format.pdf.pdf-engine` in a custom template. Missing Quarto, too-old Quarto versions and missing Typst produce `FileNotFoundError`/`RuntimeError` messages with installation guidance instead of falling back silently. CI installs Quarto `1.11.9` and Typst `0.15.1` and runs the integration tests in `tests/integration/test_quarto_report.py` plus the tutorial report/DAG checks (`tests/tutorials/test_tutorial_reporting.py`, `scripts/generate_tutorial_dags.py --check` and `scripts/generate_tutorial_artifacts.py --check`):

```
- uses: quarto-dev/quarto-actions/setup@v2
  with:
    version: "1.11.9"
- uses: typst-community/setup-typst@v5.3.3
  with:
    typst-version: "0.15.1"
- run: uv sync --locked --extra report --extra execute
- run: uv run pytest tests/integration/test_quarto_report.py tests/tutorials/test_tutorial_reporting.py -q
  env:
    SKRISK_REQUIRE_QUARTO: "1"
    SKRISK_REQUIRE_TYPST: "1"
    SKRISK_REQUIRE_EXECUTE: "1"
```

The legacy SnakeMD `report` extra remains only for `RiskProject` compatibility.

## Quick start

```
from skrisk import Normal, Model, render_report

model = Model(
    seed=42,
    nsim=2_000,
    metadata={
        "title": "Contract bidding analysis",
        "description": "Miller bidding model summary.",
        "authors": ["Analyst"],
        "assumptions": ["Competitor bids are independent triangular draws."],
    },
)
model.add_input("bid", 10_500, "Miller's bid")
model.add_distribution(
    "cost", "triangular", {"left": 9_000, "mode": 10_000, "right": 15_000}
)
model.add_output_formula("profit", "bid - cost")

# Compute the simulation explicitly before reporting.
result = model.run()

# One call renders HTML, Typst PDF and DOCX from the same staged bundle.
artifacts = render_report(
    model,
    result,
    "results/consulting-report",
    formats=("html", "pdf", "docx"),  # or format="all"
)
print(artifacts.rendered["html"])  # .../report.html (self-contained)
print(artifacts.rendered["pdf"])  # .../report.pdf
print(artifacts.rendered["docx"])  # .../report.docx
print(artifacts.report_json)  # .../report.json
print(artifacts.figures)  # generated figure paths
```

`render_report` writes only to the explicit `output_dir` and uses a temporary staging directory for Quarto project files, `_output/` and `.quarto/` caches. The current working directory is never modified. Existing output paths that are files, non-empty directories with `overwrite=False`, unsupported formats, unsupported PDF engines, missing templates/brands and missing external tools produce actionable errors before publishing artifacts. A generated Miller contract-bidding reference report is committed at `examples/reports/miller/report.html` together with `report.json`, `manifest.json` and its editable `quarto-source/` project.

To inspect or share the data without rendering:

```
from skrisk import build_report_bundle, write_report_bundle, load_report_bundle

bundle = build_report_bundle(model, result)
artifacts = write_report_bundle(bundle, "results/bundle-only")

loaded = load_report_bundle(artifacts.report_json)
assert loaded.to_dict() == bundle.to_dict()
```

For a precomputed scenario comparison and sensitivity result, pass them in so no scenarios are executed during reporting:

```
from skrisk import run_scenarios, sensitivity_analysis

scenarios = run_scenarios(model, {"base": {}, "high_bid": {"inputs": {"bid": 11_500}}})
sensitivity = sensitivity_analysis(result, "profit")
artifacts = render_report(
    model,
    result,
    "results/report",
    sensitivity=sensitivity,
    scenarios=scenarios,
    confidence_levels=(0.90, 0.95),
    include_figures=True,
)
```

When `sensitivity` is omitted and `include_sensitivity=True`, local sensitivity tables are derived from the stored result values only. Scenario tables are never computed implicitly; pass a `ScenarioComparison` from `run_scenarios()`/`run_scenario_sweep()` or a sequence of precomputed records.

### CLI

The same renderer is available from `skrisk report`. Passing a model simulates it once and renders the requested formats; passing `--bundle report.json` renders an existing precomputed bundle without re-running a simulation:

```
# Run a model once and render all formats
uv run skrisk report examples/models/miller.yaml \
  --output results/miller-report \
  --format html,pdf,docx \
  --seed 42 --nsim 2000

# Re-render an existing precomputed bundle without simulation
uv run skrisk report \
  --bundle results/miller-report/report.json \
  --output results/miller-html \
  --format html --json

# Custom template/brand and optional LaTeX PDF engine
uv run skrisk report models/pricing.yaml \
  --output results/pricing-report \
  --format html,pdf,docx \
  --template report-brand/template \
  --brand report-brand/brand.yml \
  --pdf-engine typst \
  --audience consulting \
  --sections cover,executive_summary,summary,risk_metrics \
  --stoplight-thresholds 0,500 \
  --json
```

`--format`/`--formats` accepts `html`, `pdf`, `docx`, comma-separated lists or `all` (default: `html`). `--pdf-engine` defaults to `typst` and accepts `latex`, `xelatex`, `lualatex`, `tectonic` or `pdflatex`. Quarto must be installed separately and available on `PATH` or passed with `--quarto`; see the [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>) for all options and JSON payload details.

## Report data contract (version 1)

`ReportBundle` serializes to deterministic strict JSON (`report.json`, sorted keys, no `NaN`/`Infinity` tokens). `ReportBundle.from_dict()` / `from_json()` / `load_report_bundle()` validate the envelope and required sections. Unsupported kinds or format versions raise `SerializationError`.

| Field | Contents |
| --- | --- |
| `kind` | Always `"skrisk.report-bundle"`. |
| `format_version` | Integer contract version (`1` for this release). |
| `generated_by` | Package name and scikit-risk version that built the bundle. |
| `metadata` | Normalized title, subtitle, description, executive summary, objective, scope, methodology, authors/details, organization, client/prepared-for, date, version, language, keywords, assumptions, limitations, citations and raw merged model/result metadata. |
| `model` | Model format/schema version, model hash and hash kind from provenance, model metadata, report settings, node names and outputs. |
| `run` | Seed/encoding/fingerprint, `nsim`, sampling method/config, RNG scheme version, run config, result metadata, outputs, model hash and result checksums from the run manifest. |
| `tables.inputs` | Deterministic input nodes with values and descriptions. |
| `tables.distributions` | Distribution node, distribution type, parameters, truncation bounds, description, label and unit. |
| `tables.nodes` | All model nodes with type, description and operation/formula/dependency metadata. |
| `tables.correlations` | Configured correlation groups (`nodes`, target `matrix`) plus achieved `result.correlation_diagnostics`. |
| `tables.summary` | Exact `result.summary().to_records()` rows (means, std, intervals, percentiles, convergence, warnings). |
| `tables.convergence` | Flattened convergence diagnostics per output (method, batches, ESS, CI half-width, tolerance, converged, warnings). |
| `tables.risk_metrics` | Exact `result.risk_metrics(...).to_records()` rows with flattened `var_*`/`cvar_*` columns. |
| `tables.stoplight` | Stoplight band probability records when `stoplight_thresholds` are supplied; empty list otherwise (rendered with a clear placeholder). |
| `tables.sensitivity` | Local sensitivity records from a supplied `SensitivityResult` or derived from result values. |
| `tables.scenarios` | Precomputed scenario comparison summary records (empty when none supplied). |
| `figures` | Deterministic figure descriptors: `id`, `kind`, `node`/`output`, `title`, `caption`, `alt_text`, relative `path` under `figures/`, `format` and `source`. |
| `model_dag` | Optional model-DAG diagram descriptor (additive in bundle version 1; absent in older bundles): `id`, `enabled`, `title`, `caption`, `alt_text`, `legend`/`legend_text`, `node_count`, `edge_count`, `node_type_counts`, `outputs`, `nodes`, `edges`, `validation`, `provenance`, `source`, `theme`/rendering options, staged `svg_path`/`png_path`/`raster_fallback`, `assets`/`figure_assets`, `asset_paths` and model hash/format provenance. |
| `bibliography` | `file` (`references.bib`), `format` (`bibtex`) and parsed/normalized `entries` with `id`, `type`, `title`, `authors`, `year` and raw BibTeX. Includes an optional `csl` mapping with the staged style file name and content when a CSL file is supplied from the model manifest/citations or with `csl=...`. |
| `provenance` | Manifest file/version/SHA-256, model/hash metadata, environment snapshot, input-data hashes/files, command/argv, timestamps, result checksums and the full manifest mapping. |
| `layout` | Audience preset (`consulting`, `technical` or `academic`), ordered `sections`, `available_sections`, selected `outputs` and preset name (or `null` for explicit selection). |
| `branding` | Effective branding configuration: name, staged logo path/alt/width, colors, typography, contact details, footer and classification. |
| `analysis` | Summary/risk/stoplight configuration, sensitivity outputs/warnings and scenario record count for traceability. |

All numbers in `tables` come directly from `SimulationResult` analytics methods or from the supplied manifest/comparison records. Every bundle records the exact model hash, result checksum, manifest hash and `manifest.json` copy so values can be traced and verified later.

### Bundle directory layout

`write_report_bundle()` writes to an explicit directory; `render_report()` adds the rendered documents and optional Quarto source:

```
<output_dir>/
  report.json              # versioned report data contract
  manifest.json            # copied RunManifest JSON (SHA-256 in provenance)
  references.bib           # deterministic BibTeX bibliography
  citation-style.csl       # optional CSL style passed with csl=...
  model_dag.svg            # print-friendly accessible model DAG (vector)
  model_dag.png            # deterministic raster fallback
  figures/
    <figure-id>.png        # or .svg/.pdf when figure_format is changed
    model_dag.svg/.png     # duplicate DAG assets under figures/
  report.html              # self-contained HTML with embedded resources/figures
  report.pdf               # Typst PDF by default (or LaTeX PDF when selected)
  report.docx              # Word document with embedded figures/tables
  quarto-source/           # optional: copied staged project (keep_source=True)
```

Rendering is deterministic for a fixed bundle: the generated section files, tables, figures and bundle artifacts are stable, and `SOURCE_DATE_EPOCH` is derived from the manifest timestamps so HTML, PDF and DOCX outputs are byte-identical between repeated renders of the same bundle.

## Quarto template and extension points

The packaged template ships inside the installed package under `skrisk/templates/quarto/report/`:

| File | Purpose |
| --- | --- |
| `_quarto.yml` | Quarto project settings for `html` (self-contained, embedded resources), `typst` (default PDF engine), `pdf` (optional LaTeX engine) and `docx`, including `brand.yml`, `references.bib`, table of contents, section numbering and `execute.enabled: false`. |
| `brand.yml` | scikit-risk baseline brand palette (red/orange/navy from the project logo), typography, logo and footer via Quarto brand support plus the `report:` scikit-risk branding section. |
| `logo.png` | Default scikit-risk logo shown on the report cover and configurable through `brand_file`. |
| `styles.css` | Baseline report CSS for cover/branding/footer/captions/tables. |
| `report.qmd` | Report shell with metadata placeholders and a selectable section block between `%%SKRISK_SECTIONS_START%%` and `%%SKRISK_SECTIONS_END%%`, including `_sections/model_dag.qmd` in consulting/technical and academic templates. |
| `references.bib` | Default bibliography file overwritten by the bundle bibliography during staging. |

Python renders the contract into deterministic `_sections/*.qmd` includes for the reusable report sections:

| Section ID | Content |
| --- | --- |
| `cover` | Branded cover block with logo, prepared-for/by metadata, organization, date/version/classification, contact and footer. |
| `executive_summary` | Headline output metrics, tail-risk highlights, convergence summary, leading sensitivity driver and scenario summary. |
| `scope_methodology` | Scope/objective and methodology text (or generated summary) plus simulation configuration and risk settings. |
| `assumptions` | Model assumptions and limitations (with clear placeholders when omitted). |
| `data_provenance` | Deterministic input/distribution hashes and external input-file provenance from the run manifest. |
| `model_dag` | Print-friendly shared model DAG figure with accessible caption/alt text, visual-language legend, node type counts, model structure/node inventory table, validation issues and diagram provenance. |
| `distributions` | Deterministic inputs and stochastic distribution tables with parameters and truncation. |
| `correlations` | Target correlation matrices and achieved-correlation diagnostics. |
| `convergence` | Batch-means/bootstrap convergence diagnostics, ESS, CI half-widths, tolerances and warnings. |
| `summary` | Results summary statistics table, uncertainty intervals, percentiles and warnings. |
| `risk_metrics` | VaR/CVaR table and optional stoplight probability bands. |
| `sensitivity` | Local sensitivity table and tornado chart section. |
| `scenarios` | Precomputed scenario comparison table. |
| `figures` | Distribution figures with explicit captions and sources. |
| `provenance` | Model hash, seed/nsim/sampling, result checksum, manifest hash/link. |
| `appendices` | Execution environment/package versions, run configuration, model node inventory and contact/footer information. |
| `bibliography` | Generated References section. |

The template's `report.qmd` marks this section block and Python replaces it with the selected sections in order. In the default mode Quarto is invoked with `--no-execute`, `--no-clean`, an explicit staging output directory and `execute.enabled: false`, so default report rendering never executes code or simulations. The explicit academic executable mode described below is the only exception and is always opt-in.

## Model DAG section and diagram assets

Normal consulting, technical and academic reports include a **Model structure** section built from the shared `skrisk.dag` payload and layout used by the CLI `skrisk graph` command and the Workbench preview. The report bundle records the optional `model_dag` descriptor and rendering stages:

- `model_dag.svg` (root) and `model_dag.png` (raster fallback), plus duplicate copies under `figures/` and `quarto-source/` when source is kept;
- an accessible Markdown figure (`#fig-model_dag`) with caption and `fig-alt`;
- a visual-language legend, node type summary, model structure table with parameters/formulas/operations/inputs and a provenance note.

The section appears in successful HTML, PDF and DOCX renders and is deterministic for a fixed bundle. The report.json schema is additive and remains `format_version: 1`; older bundles without `model_dag` continue to load and render.

Suppress or configure the diagram through model report settings, branding or render options:

```
# Disable in model YAML: report.include_model_dag: false or report.model_dag: false
# Branding file report block:
# report:
#   include_model_dag: false
#   # or model_dag: {enabled: false, theme: light, caption: "...", alt_text: "..."}

render_report(
    model,
    result,
    "out/report",
    include_model_dag=True,  # explicit enable/disable override
    model_dag={"theme": "light", "show_params": True, "compact": False},
)
```

`include_model_dag`/`model_dag` are also accepted by `build_report_bundle`, `render_report_bundle`, `run_report` and the reproducibility packager. The CLI `skrisk report`/`skrisk export` commands provide `--model-dag/--no-model-dag`. When disabled, no diagram assets are staged and the section is omitted. Configuration precedence is defaults, metadata, model report settings and branding, contract branding, then explicit bundle/render arguments; an external brand file passed to `render_report`/`render_report_bundle` with a `report` block (`include_model_dag` or `model_dag`) is applied at render time over the bundle descriptor.

## Academic manuscripts

The packaged academic template lives under `skrisk/templates/quarto/academic/` and is selected with `template="academic"` / `audience="academic"` (the `--audience academic` or `--report-template academic` CLI options). Copy it for customization with `copy_report_template(destination, template="academic")`. It renders a scholarly manuscript from the same versioned report bundle and supports HTML, PDF and DOCX:

```
from skrisk import load_model, render_report

model = load_model("examples/models/miller.yaml")
result = model.run(seed=42, nsim=2_000)

artifacts = render_report(
    model,
    result,
    "results/miller-manuscript",
    audience="academic",
    template="academic",
    formats=("html", "pdf", "docx"),
    bibliography="references.bib",  # optional .bib file
    csl="styles/numeric.csl",  # optional CSL style file
    keep_source=True,
)
```

The sample manuscript generated from the Miller reference model is committed at [`examples/manuscripts/miller/`](<https://github.com/qu4nt/scikit-risk/tree/main/examples/manuscripts/miller>) with downloadable HTML/PDF/DOCX copies in the [example gallery](<https://qu4nt.github.io/scikit-risk/dev/examples.html#academic-manuscript-example>):

```
uv run python examples/manuscripts/generate_miller_manuscript.py \
  --output-dir examples/manuscripts/miller \
  --seed 42 --nsim 2000 --formats html,pdf,docx
```

The academic manuscript contains:

- **Title block and abstract** from model/report metadata, including keywords and language (`abstract`, `keywords`, `language`, `authors`, `date`);
- **Introduction** with objective/scope and citation keys;
- **Methods** with model specification, assumptions/limitations, simulation design, model provenance (model hash, seed/nsim, result checksum, manifest SHA-256), convergence diagnostics and input data hashes;
- **Model structure** with the shared model DAG figure, accessible caption/alt text, visual-language legend, node inventory and diagram provenance;
- **Results** with summary statistics, VaR/CVaR, sensitivity, scenarios and figures, all using numbered cross-references (`@tbl-academic-*`, `@fig-*`) rather than duplicated labels;
- **Discussion** and **Conclusions** interpreting the results and citing provenance/checksums;
- **Appendices** with complete provenance, execution environment/package versions, model node inventory and a computational reproduction note; and
- **Bibliography** rendered by Pandoc/Quarto citeproc from `references.bib` using citation keys in the text. Bibliography metadata is merged from model metadata, run-manifest metadata and explicit `bibliography=`/`csl=` inputs.

Academic section IDs are `introduction`, `methods`, `model_dag`, `results`, `discussion`, `conclusions`, `appendices` and `bibliography` (also exposed as `ACADEMIC_REPORT_SECTION_IDS`). Section selection accepts aliases such as `intro`, `methodology`, `finding`, `conclusion`, `references`, `dag` and `model_structure`; title and abstract metadata are in the template front matter rather than a selectable section. Citations render with Quarto/Pandoc citeproc in HTML, PDF (Typst or LaTeX) and DOCX; a supplied `.csl` file is staged as `citation-style.csl` and configured as the project `csl` style.

### Executable academic mode (opt-in)

Default rendering always runs Quarto with `--no-execute` and `execute.enabled: false`; **no model code or Jupyter kernel runs during default report rendering**. Executable mode is an explicit opt-in for the academic manuscript:

```
# Install the opt-in Jupyter/nbclient dependencies in the project env once
uv sync --extra execute

# Re-run the model in the project uv environment through a Jupyter kernel
uv run skrisk report examples/models/miller.yaml \
  --output out/miller-manuscript-executable \
  --audience academic --format html,pdf --execute
```

```
artifacts = render_report(
    model,
    result,
    "out/miller-manuscript-executable",
    audience="academic",
    executable=True,  # opt-in; default is False
    formats=("html", "pdf"),
)
```

In executable mode the renderer:

1. serializes the portable model to the staged project as `model.yaml` (a non-portable/runtime model raises an actionable error);
2. sets `QUARTO_PYTHON` to the active project interpreter and invokes Quarto with `--execute` and `execute.enabled: true`;
3. adds a visible executable code cell in Appendix D that calls `skrisk.replay_manifest("manifest.json", model_path="model.yaml")` through the Jupyter kernel, printing verification status, model hash and result checksum; and
4. writes `quarto-source/` with `keep_source=True`, including `model.yaml`, `manifest.json`, the generated `.qmd` sources and `_quarto.yml` for audit.

Executable mode requires the optional `execute` extra (`ipykernel`, `nbclient` and `nbformat`; install with `uv sync --extra execute`) and a portable model. It deliberately runs outside the default reporting path, so installing Quarto without Jupyter still renders all precomputed reports and manuscripts.

**Freeze/caching guidance.** For reproducible validation prefer a fresh run (the default `execute.cache: false`) and compare the printed result checksum to the manifest. For iterative manuscript writing, a custom template or copied academic template can enable Quarto `freeze: auto` / `execute.cache: true` so unchanged code cells reuse frozen execution output; keep `quarto-source/` (`keep_source=True`) when auditing cached output, and clear `_freeze` caches before a final submission or strict-environment verification. Cached outputs are a writing convenience, not a substitute for a fresh replay check.

### PDF engines: Typst vs LaTeX

`pdf_engine` (`--pdf-engine`) controls PDF rendering for both templates:

| Engine | Install | Strengths | Limitations |
| --- | --- | --- | --- |
| **Typst** (default) | Single external `typst` binary; no TeX distribution | Lightweight, fast, reproducible CI, good default typography, supports HTML/PDF/DOCX parity for the templates | Not a LaTeX distribution; custom `.cls`/journal LaTeX macros and TeX packages are unavailable, and some complex LaTeX constructs/citation-template edge cases differ from LaTeX output |
| **LaTeX** (`latex`, `xelatex`, `lualatex`, `tectonic`, `pdflatex`) | TeX distribution (for example TeX Live/MiKTeX/Tectonic) | Broad journal/LaTeX template compatibility, custom packages and traditional academic typesetting | Larger installation/first-run cost; missing packages/fonts produce LaTeX errors; output may vary by TeX distribution and engine |

HTML and DOCX rendering do not need Typst or LaTeX. The renderer never falls back silently: a missing Typst binary raises installation guidance, and a missing/unsupported LaTeX engine surfaces Quarto's error. Use `pdf_engine="latex"` or an explicit engine name when a journal requires LaTeX; Typst remains the lightweight default for routine reports and academic manuscripts.

### Audience presets and section selection

`audience="consulting"` (default) includes all sections including the executive summary. `audience="technical"` omits the executive summary by default and leads with scope/method, assumptions, provenance and technical tables. `audience="academic"` selects the scholarly manuscript preset and template (see above). Pass `sections=...` (API) or `--sections` (CLI) to override the preset with an ordered comma-separated list or `all`:

```
render_report(
    model,
    result,
    "results/selected",
    sections="cover,executive_summary,summary,risk_metrics",
    outputs=["profit"],
    stoplight_thresholds=(0.0, 500.0),
)
```

Section names accept `-`/`_` aliases and convenient aliases such as `methodology`, `results`, `risk`, `stoplight`, `tornado`, `appendix` and `references`. `sections="all"` includes every section. `outputs=` (CLI `--outputs`) restricts summary/risk/stoplight/sensitivity/figure tables to the chosen model outputs. Missing optional data renders explicit placeholders, for example no configured stoplight thresholds, no sensitivity table, no scenario comparison, no generated figures or no external input-data files.

### Custom templates and branding

Copy the packaged template to an explicit custom template lookup directory and pass it as `template_dir`; optionally pass a brand YAML file or mapping as `brand_file` (CLI `--brand`). No Python edits are required to change branding:

```
from skrisk import copy_report_template, render_report

template = copy_report_template("report-brand/template")
# Edit template/_quarto.yml, template/brand.yml, template/logo.png,
# template/styles.css or template/report.qmd as needed.
artifacts = render_report(
    model,
    result,
    "results/branded-report",
    template_dir=template,
    brand_file="report-brand/brand.yml",
    formats=("html", "pdf", "docx"),
    keep_source=True,
)
```

A `brand.yml` can use standard Quarto brand keys (`meta`, `color`, `typography`, `logo`) plus the optional scikit-risk `report` section for cover/contact/footer/classification information. Paths for `logo` are resolved relative to the brand file directory and copied into the staged project (`branding/...`); colors and typography are passed to Quarto's brand engine so they apply to HTML/PDF/DOCX without code changes:

```
meta:
  name: Example Advisory
color:
  palette:
    primary: "#13579b"
    secondary: "#fe9506"
  primary: "#13579b"
  secondary: "#fe9506"
typography:
  base:
    family: "Source Sans Pro"
    size: 11pt
report:
  logo: company-logo.png
  logo_alt: Example Advisory logo
  logo_width: "22%"
  classification: Confidential
  contact:
    organization: Example Advisory
    email: reports@example.com
    phone: "+1 555 0100"
    website: https://example.com
  footer: "Confidential — Example Advisory"
```

The `report` section, top-level `contact`/`footer`/`logo_alt`/`logo_width`/ `classification` keys, and a nested `brand:`/`report:` wrapper are all supported. Standard Quarto brand keys are written to the staged `brand.yml` after removing scikit-risk-only keys; logo assets are staged automatically. Branding defaults can also be supplied through model metadata/report settings (`report.branding`) or the Python `branding=` mapping. The default template uses the scikit-risk logo (`logo.png`), red/orange/navy palette and bold Source Sans Pro-style headings; missing optional contact/footer/logo values degrade gracefully.

Two packaged template directory names are available through `copy_report_template(destination, template=...)` or `template="report"` / `template="academic"` (also `REPORT_TEMPLATE_NAMES = ("report", "academic")`): the consulting report template (`report/`) and the scholarly manuscript template (`academic/`). The academic template adds front-matter abstract, keywords and language metadata, academic section includes and the `reference-section-title: References` setting.

Template placeholders replaced in `report.qmd` (both templates; academic tokens are ignored by the default report shell):

- `%%SKRISK_TITLE%%`
- `%%SKRISK_SUBTITLE%%`
- `%%SKRISK_AUTHORS_YAML%%` (replaced with YAML list items)
- `%%SKRISK_DATE%%`
- `%%SKRISK_ABSTRACT%%` (JSON-escaped abstract text derived from explicit `abstract` metadata, `executive_summary`, or `description`)
- `%%SKRISK_KEYWORDS%%` (comma-separated quoted YAML keyword strings)
- `%%SKRISK_LANG%%` (JSON-escaped language code, default `en`)

Custom templates can keep `%%SKRISK_SECTIONS_START%%`/`%%SKRISK_SECTIONS_END%%` (or static `{{< include _sections/... >}}` directives), reorder/remove sections, or add their own content/assets. Any files in the custom template directory are copied into the staging project; generated `_sections/`, `report.json`, `manifest.json`, `references.bib`, `figures/`, staged logos and `report.qmd` tokens are then materialized. Pass `keep_source=True` to publish the staged project (without `.quarto` caches) to `<output_dir>/quarto-source` for later editing.

## Reporting API summary

| API | Purpose |
| --- | --- |
| `build_report_bundle(model, result, ...)` | Build `ReportBundle` from a precomputed result, manifest, optional sensitivity/scenarios, bibliography and CSL style. |
| `ReportBundle.to_dict()` / `to_json()` / `from_dict()` / `from_json()` | Serialize and validate the versioned contract. |
| `write_report_bundle(bundle, output_dir, ...)` | Materialize `report.json`, `manifest.json`, `references.bib` and figures to an explicit directory. |
| `load_report_bundle(source)` | Load a contract from a path, JSON text, stream or mapping. |
| `render_report(model, result, output_dir, ...)` | Build the bundle and render `html`, `pdf` and/or `docx`; supports `template`/`audience` (consulting, technical, academic), `sections`, `outputs`, `brand_file`, `branding`, `csl`, `executable` (opt-in academic mode), `stoplight_thresholds` and formatting options. |
| `render_report_bundle(bundle, output_dir, ...)` | Render an existing/loaded bundle; supports `template`/`audience`/`sections` overrides, `brand_file`, `model=` and `executable`; pass `result=` if figures need regeneration. |
| `copy_report_template(destination, ...)` | Copy the packaged report or academic template (`template="report"`/`"academic"`) to an explicit directory for customization. |
| `find_quarto()` / `quarto_version()` | Detect the external CLI and query its version with clear errors. |
| `MIN_QUARTO_VERSION` / `SUPPORTED_REPORT_FORMATS` | Minimum Quarto version (`1.6.0`) and format names (`html`, `pdf`, `docx`). |
| `ReportArtifacts` | Returned paths: `report_json`, `manifest_path`, `bibliography_path`, `figures`, `rendered` (format → path), optional `project_dir`, `command`, `commands` and `quarto_version`. |
| `REPORT_SECTION_IDS` / `REPORT_AUDIENCE_PRESETS` / `ACADEMIC_REPORT_SECTION_IDS` / `REPORT_TEMPLATE_NAMES` | Canonical section IDs, consulting/technical/academic preset mappings, academic manuscript sections and packaged template names. |

Missing Quarto/Typst, too-old Quarto, invalid output paths, non-empty output directories with `overwrite=False`, missing custom templates/brands, invalid contract versions, unsupported formats/PDF engines and Quarto render failures all raise actionable errors without writing outside the explicit output or temporary staging directory.
