# Report bundles and Quarto reports

scikit-risk uses a versioned **report data contract** plus a packaged **Quarto project template** to produce consulting reports and research deliverables. Reports consume an already computed `SimulationResult` and run manifest; **the reporting and rendering API never re-runs simulations implicitly**. Zensical remains the project documentation site generator, while Quarto is the report and manuscript renderer (see [ADR 0005](<https://qu4nt.github.io/scikit-risk/dev/adr/0005-docs-and-reporting-toolchain.html>)).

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

LaTeX is optional. Select it with `pdf_engine="latex"` (or an explicit engine such as `xelatex`, `lualatex`, `tectonic` or `pdflatex`) along with a LaTeX installation, and optionally adjust `format.pdf.pdf-engine` in a custom template. Missing Quarto, too-old Quarto versions and missing Typst produce `FileNotFoundError`/`RuntimeError` messages with installation guidance instead of falling back silently. CI installs Quarto `1.11.9` and Typst `0.15.1` and runs the integration tests in `tests/integration/test_quarto_report.py`:

```
- uses: quarto-dev/quarto-actions/setup@v2
  with:
    version: "1.11.9"
- uses: typst-community/setup-typst@v5.3.3
  with:
    typst-version: "0.15.1"
- run: uv sync --locked
- run: uv run pytest tests/integration/test_quarto_report.py -q
  env:
    SKRISK_REQUIRE_QUARTO: "1"
    SKRISK_REQUIRE_TYPST: "1"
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
| `bibliography` | `file` (`references.bib`), `format` (`bibtex`) and parsed/normalized `entries` with `id`, `type`, `title`, `authors`, `year` and raw BibTeX. |
| `provenance` | Manifest file/version/SHA-256, model/hash metadata, environment snapshot, input-data hashes/files, command/argv, timestamps, result checksums and the full manifest mapping. |
| `layout` | Audience preset (`consulting` or `technical`), ordered `sections`, `available_sections`, selected `outputs` and preset name (or `null` for explicit selection). |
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
  figures/
    <figure-id>.png        # or .svg/.pdf when figure_format is changed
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
| `report.qmd` | Report shell with metadata placeholders and a selectable section block between `%%SKRISK_SECTIONS_START%%` and `%%SKRISK_SECTIONS_END%%`. |
| `references.bib` | Default bibliography file overwritten by the bundle bibliography during staging. |

Python renders the contract into deterministic `_sections/*.qmd` includes for the reusable report sections:

| Section ID | Content |
| --- | --- |
| `cover` | Branded cover block with logo, prepared-for/by metadata, organization, date/version/classification, contact and footer. |
| `executive_summary` | Headline output metrics, tail-risk highlights, convergence summary, leading sensitivity driver and scenario summary. |
| `scope_methodology` | Scope/objective and methodology text (or generated summary) plus simulation configuration and risk settings. |
| `assumptions` | Model assumptions and limitations (with clear placeholders when omitted). |
| `data_provenance` | Deterministic input/distribution hashes and external input-file provenance from the run manifest. |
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

The template's `report.qmd` marks this section block and Python replaces it with the selected sections in order. Quarto is always invoked with `--no-execute`, `--no-clean`, an explicit staging output directory and `execute.enabled: false`, so report rendering never executes code or simulations.

### Audience presets and section selection

`audience="consulting"` (default) includes all sections including the executive summary. `audience="technical"` omits the executive summary by default and leads with scope/method, assumptions, provenance and technical tables. Pass `sections=...` (API) or `--sections` (CLI) to override the preset with an ordered comma-separated list or `all`:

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

Template placeholders replaced in `report.qmd`:

- `%%SKRISK_TITLE%%`
- `%%SKRISK_SUBTITLE%%`
- `%%SKRISK_AUTHORS_YAML%%` (replaced with YAML list items)
- `%%SKRISK_DATE%%`

Custom templates can keep `%%SKRISK_SECTIONS_START%%`/`%%SKRISK_SECTIONS_END%%` (or static `{{< include _sections/... >}}` directives), reorder/remove sections, or add their own content/assets. Any files in the custom template directory are copied into the staging project; generated `_sections/`, `report.json`, `manifest.json`, `references.bib`, `figures/`, staged logos and `report.qmd` tokens are then materialized. Pass `keep_source=True` to publish the staged project (without `.quarto` caches) to `<output_dir>/quarto-source` for later editing.

## Reporting API summary

| API | Purpose |
| --- | --- |
| `build_report_bundle(model, result, ...)` | Build `ReportBundle` from a precomputed result, manifest, optional sensitivity/scenarios and bibliography. |
| `ReportBundle.to_dict()` / `to_json()` / `from_dict()` / `from_json()` | Serialize and validate the versioned contract. |
| `write_report_bundle(bundle, output_dir, ...)` | Materialize `report.json`, `manifest.json`, `references.bib` and figures to an explicit directory. |
| `load_report_bundle(source)` | Load a contract from a path, JSON text, stream or mapping. |
| `render_report(model, result, output_dir, ...)` | Build the bundle and render `html`, `pdf` and/or `docx`; supports `audience`, `sections`, `outputs`, `brand_file`, `branding`, `stoplight_thresholds` and formatting options. |
| `render_report_bundle(bundle, output_dir, ...)` | Render an existing/loaded bundle; supports `audience`/`sections` overrides and `brand_file`; pass `result=` if figures need regeneration. |
| `copy_report_template(destination, ...)` | Copy the packaged template to an explicit directory for customization. |
| `find_quarto()` / `quarto_version()` | Detect the external CLI and query its version with clear errors. |
| `MIN_QUARTO_VERSION` / `SUPPORTED_REPORT_FORMATS` | Minimum Quarto version (`1.6.0`) and format names (`html`, `pdf`, `docx`). |
| `ReportArtifacts` | Returned paths: `report_json`, `manifest_path`, `bibliography_path`, `figures`, `rendered` (format → path), optional `project_dir`, `command`, `commands` and `quarto_version`. |
| `REPORT_SECTION_IDS` / `REPORT_AUDIENCE_PRESETS` | Canonical section IDs and consulting/technical preset mappings. |

Missing Quarto/Typst, too-old Quarto, invalid output paths, non-empty output directories with `overwrite=False`, missing custom templates/brands, invalid contract versions, unsupported formats/PDF engines and Quarto render failures all raise actionable errors without writing outside the explicit output or temporary staging directory.
