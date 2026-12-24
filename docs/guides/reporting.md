# Report bundles and Quarto reports

scikit-risk uses a versioned **report data contract** plus a packaged
**Quarto project template** to produce consulting reports and research
deliverables. Reports consume an already computed `SimulationResult` and run
manifest; **reporting never re-runs simulations implicitly**. Zensical remains
the project documentation site generator, while Quarto is the report and
manuscript renderer (see [ADR 0005](../adr/0005-docs-and-reporting-toolchain.md)).

The reporting API lives in `skrisk.reporting` and is re-exported from `skrisk`.

## Quarto installation

Quarto is an external binary and is **not** installed by `uv` or `pip`.
Install it from <https://quarto.org/docs/get-started/> and verify:

```bash
quarto --version
```

`skrisk.reporting.find_quarto()` detects the executable on `PATH` (or accepts an
explicit `quarto=` path). If Quarto is missing, rendering raises a
`FileNotFoundError` with installation guidance instead of falling back to a
different renderer. CI installs the pinned Quarto CLI and runs the smoke test in
`tests/integration/test_quarto_report.py`.

The baseline template renders self-contained HTML using Matplotlib figures from
the core dependency set. The legacy SnakeMD `report` extra remains only for
`RiskProject` compatibility.

## Quick start

```python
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

# Builds the bundle, stages Quarto outside cwd, renders and publishes artifacts.
artifacts = render_report(model, result, "results/consulting-report")
print(artifacts.rendered["html"])  # results/consulting-report/report.html
print(artifacts.report_json)  # results/consulting-report/report.json
print(artifacts.figures)  # generated figure paths
```

`render_report` writes only to the explicit `output_dir` and uses a temporary
staging directory for Quarto project files, `_output/` and `.quarto/` caches.
The current working directory is never modified. Existing output paths that are
files, non-empty directories with `overwrite=False`, unsupported formats and
missing Quarto executables produce clear errors before rendering.

To inspect or share the data without rendering:

```python
from skrisk import build_report_bundle, write_report_bundle, load_report_bundle

bundle = build_report_bundle(model, result)
artifacts = write_report_bundle(bundle, "results/bundle-only")

loaded = load_report_bundle(artifacts.report_json)
assert loaded.to_dict() == bundle.to_dict()
```

For a precomputed scenario comparison and sensitivity result, pass them in so
no scenarios are executed during reporting:

```python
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

When `sensitivity` is omitted and `include_sensitivity=True`, local sensitivity
tables are derived from the stored result values only. Scenario tables are
never computed implicitly; pass a `ScenarioComparison` from
`run_scenarios()`/`run_scenario_sweep()` or a sequence of precomputed records.

## Report data contract (version 1)

`ReportBundle` serializes to deterministic strict JSON (`report.json`, sorted
keys, no `NaN`/`Infinity` tokens). `ReportBundle.from_dict()` / `from_json()` /
`load_report_bundle()` validate the envelope and required sections. Unsupported
kinds or format versions raise `SerializationError`.

| Field | Contents |
| --- | --- |
| `kind` | Always `"skrisk.report-bundle"`. |
| `format_version` | Integer contract version (`1` for this release). |
| `generated_by` | Package name and scikit-risk version that built the bundle. |
| `metadata` | Normalized title, subtitle, description, authors/details, organization, client, date, version, language, keywords, assumptions, limitations, citations and raw merged model/result metadata. |
| `model` | Model format/schema version, model hash and hash kind from provenance, model metadata, report settings, node names and outputs. |
| `run` | Seed/encoding/fingerprint, `nsim`, sampling method/config, RNG scheme version, run config, result metadata, outputs, model hash and result checksums from the run manifest. |
| `tables.inputs` | Deterministic input nodes with values and descriptions. |
| `tables.distributions` | Distribution node, distribution type, parameters, truncation bounds, description, label and unit. |
| `tables.nodes` | All model nodes with type, description and operation/formula/dependency metadata. |
| `tables.correlations` | Configured correlation groups (`nodes`, target `matrix`) plus achieved `result.correlation_diagnostics`. |
| `tables.summary` | Exact `result.summary().to_records()` rows (means, std, intervals, percentiles, convergence, warnings). |
| `tables.risk_metrics` | Exact `result.risk_metrics(...).to_records()` rows with flattened `var_*`/`cvar_*` columns. |
| `tables.sensitivity` | Local sensitivity records from a supplied `SensitivityResult` or derived from result values. |
| `tables.scenarios` | Precomputed scenario comparison summary records (empty when none supplied). |
| `figures` | Deterministic figure descriptors: `id`, `kind`, `node`/`output`, `title`, `caption`, `alt_text`, relative `path` under `figures/`, `format` and `source`. |
| `bibliography` | `file` (`references.bib`), `format` (`bibtex`) and parsed/normalized `entries` with `id`, `type`, `title`, `authors`, `year` and raw BibTeX. |
| `provenance` | Manifest file/version/SHA-256, model/hash metadata, environment snapshot, input-data hashes/files, command/argv, timestamps, result checksums and the full manifest mapping. |
| `analysis` | Summary/risk configuration, sensitivity outputs/warnings and scenario record count for traceability. |

All numbers in `tables` come directly from `SimulationResult` analytics methods
or from the supplied manifest/comparison records. Every bundle records the exact
model hash, result checksum, manifest hash and `manifest.json` copy so values
can be traced and verified later.

### Bundle directory layout

`write_report_bundle()` writes to an explicit directory; `render_report()` adds
the rendered document and optional Quarto source:

```text
<output_dir>/
  report.json              # versioned report data contract
  manifest.json            # copied RunManifest JSON (SHA-256 in provenance)
  references.bib           # deterministic BibTeX bibliography
  figures/
    <figure-id>.png        # or .svg/.pdf when figure_format is changed
  report.html              # rendered headless by quarto render
  quarto-source/           # optional: copied staged project (keep_source=True)
```

## Quarto template and extension points

The packaged template ships inside the installed package under
`skrisk/templates/quarto/report/`:

| File | Purpose |
| --- | --- |
| `_quarto.yml` | Quarto project settings: HTML output to `_output`, embedded resources, table of contents, section numbering, `brand.yml`, `references.bib`, and `execute.enabled: false`. |
| `brand.yml` | Baseline brand palette/typography for Quarto's brand support. |
| `styles.css` | Baseline report CSS. |
| `report.qmd` | Report shell with metadata placeholders and includes for generated sections. |
| `references.bib` | Default bibliography file overwritten by the bundle bibliography during staging. |

Python renders the contract into deterministic `_sections/*.qmd` includes:
`overview.qmd`, `distributions.qmd`, `correlations.qmd`, `summary.qmd`,
`risk_metrics.qmd`, `sensitivity.qmd`, `scenarios.qmd`, `figures.qmd` and
`provenance.qmd`. The template's `report.qmd` includes those files in a
customizable order. Quarto is always invoked with `--no-execute`, and the
template configuration disables execution, so report rendering never executes
code or simulations.

### Custom templates and branding

Copy the packaged template to an explicit directory and pass it as
`template_dir`:

```python
from skrisk import copy_report_template, render_report

template = copy_report_template("report-brand/template")
# Edit template/_quarto.yml, template/brand.yml, template/styles.css or
# template/report.qmd with your organization's branding and sections.
artifacts = render_report(
    model,
    result,
    "results/branded-report",
    template_dir=template,
    keep_source=True,
)
```

Template placeholders replaced in `report.qmd`:

- `%%SKRISK_TITLE%%`
- `%%SKRISK_SUBTITLE%%`
- `%%SKRISK_AUTHORS_YAML%%` (replaced with YAML list items)
- `%%SKRISK_DATE%%`

Custom templates can keep the generated `{{< include _sections/... >}}`
directives, reorder/remove them, or add their own static content and assets.
Any files in the custom template directory are copied into the staging project;
generated `_sections/`, `report.json`, `manifest.json`, `references.bib`,
`figures/` and `report.qmd` tokens are then materialized. Pass
`keep_source=True` to publish the staged project (without `.quarto` caches) to
`<output_dir>/quarto-source` for later editing.

Branding can be changed without Python code by copying the template and
editing `brand.yml` (colors/typography) and `styles.css`, then passing that
directory as `template_dir`.

## Reporting API summary

| API | Purpose |
| --- | --- |
| `build_report_bundle(model, result, ...)` | Build `ReportBundle` from a precomputed result, manifest, optional sensitivity/scenarios and bibliography. |
| `ReportBundle.to_dict()` / `to_json()` / `from_dict()` / `from_json()` | Serialize and validate the versioned contract. |
| `write_report_bundle(bundle, output_dir, ...)` | Materialize `report.json`, `manifest.json`, `references.bib` and figures to an explicit directory. |
| `load_report_bundle(source)` | Load a contract from a path, JSON text, stream or mapping. |
| `render_report(model, result, output_dir, ...)` | Build the bundle and render HTML with Quarto headless. |
| `render_report_bundle(bundle, output_dir, ...)` | Render an existing/loaded bundle; pass `result=` if figures need regeneration. |
| `copy_report_template(destination, ...)` | Copy the packaged template to an explicit directory for customization. |
| `find_quarto()` / `quarto_version()` | Detect the external CLI and query its version with clear errors. |
| `ReportArtifacts` | Returned paths: `report_json`, `manifest_path`, `bibliography_path`, `figures`, `rendered`, optional `project_dir`, `command` and `quarto_version`. |

Missing Quarto, invalid output paths, non-empty output directories with
`overwrite=False`, missing custom templates, invalid contract versions and
Quarto render failures all raise actionable errors without writing outside the
explicit output or temporary staging directory.
