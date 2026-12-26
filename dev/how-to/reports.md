# Render reports

scikit-risk renders consulting and academic reports with the external **Quarto** CLI. Reporting consumes a precomputed `SimulationResult` and a versioned report data bundle; the default path never re-runs simulations.

## Install the external tools

Quarto is not a Python dependency. Install **Quarto \>= 1.6.0** and ensure it is on `PATH` (or pass `quarto="/path/to/quarto"` / `--quarto`):

```
quarto --version
```

PDF output defaults to Quarto's **Typst** engine and therefore also needs the external `typst` binary on `PATH`. LaTeX is optional and can be selected with `--pdf-engine latex` or `xelatex`/`lualatex`/`tectonic`. Missing tools produce an actionable `FileNotFoundError`/`RuntimeError`; no silent fallback is attempted.

Typst is a single lightweight binary well suited to routine reports and manuscripts, but it is not a LaTeX distribution: custom `.cls` files, TeX packages and complex journal LaTeX macros require `--pdf-engine latex` (or an explicit engine such as `xelatex`/`lualatex`/`tectonic`) and a TeX installation. HTML and DOCX rendering do not need either PDF engine. See [PDF engines: Typst vs LaTeX](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html#pdf-engines-typst-vs-latex>) for the full comparison and limitations.

## Render from Python

```
from skrisk import load_model, render_report

model = load_model("examples/models/miller.yaml")
result = model.run(seed=42, nsim=2_000)

artifacts = render_report(
    model,
    result,
    "out/miller-report",
    formats=("html", "pdf"),  # or "all", "html", "docx", ...
    audience="consulting",
    stoplight_thresholds=(-500.0, 1_000.0),
    keep_source=True,
)

print(artifacts.rendered["html"])
print(artifacts.report_json)
print(artifacts.project_dir)
```

`render_report` stages Quarto files in a temporary directory and writes only to the explicit output directory. `report.html` is self-contained with embedded CSS, figures and resources; DOCX/PDF embed figures and tables.

## Render from the CLI

```
uv run skrisk report examples/models/miller.yaml \
  --output out/miller-report \
  --format html,pdf \
  --seed 42 --nsim 2000 \
  --audience consulting
```

Useful options:

| Option | Purpose |
| --- | --- |
| `--format` / `--formats` | `html`, `pdf`, `docx`, comma-separated, or `all`. |
| `--audience` | `consulting` (default, includes executive summary), `technical` (omits it) or `academic` (scholarly manuscript template). |
| `--report-template` | Packaged template name: `report` (default) or `academic` (`--audience academic` also selects it). |
| `--sections` | Explicit ordered section IDs (for example `cover,summary,risk_metrics`, or academic `introduction,methods,results`) or `all`. |
| `--outputs` | Restrict tables/figures to selected output nodes. |
| `--template` | Custom Quarto template directory (`copy_report_template(..., template='report' or 'academic')`). |
| `--brand` | Brand YAML file (logo, colors, typography, contact, footer, classification). |
| `--csl` | Citation Style Language `.csl` file for bibliography styling. |
| `--execute/--no-execute` | Opt-in executable academic mode through a Jupyter kernel in the project uv environment (default off; never runs during default rendering). |
| `--bundle` | Render an existing `report.json` without re-running a simulation. |
| `--sensitivity/--no-sensitivity`, `--figures/--no-figures` | Control optional tables/figures. |
| `--model-dag/--no-model-dag` | Include or suppress the shared Model structure section and `model_dag.svg`/`.png` assets (defaults to report settings/branding). |
| `--overwrite/--no-overwrite` | Protect existing output directories. |

For an existing bundle:

```
uv run skrisk report --bundle out/miller-report/report.json \
  --output out/miller-report-html --format html --json
```

## Render an academic manuscript

Use the scholarly template for a citable manuscript with title/abstract, Methods, Results, Discussion, Conclusions, cross-referenced figures/tables, bibliography and reproducibility appendices:

```
from skrisk import load_model, render_report

model = load_model("examples/models/miller.yaml")
result = model.run(seed=42, nsim=2_000)

artifacts = render_report(
    model,
    result,
    "out/miller-manuscript",
    audience="academic",
    template="academic",
    formats=("html", "pdf", "docx"),
    metadata={"abstract": "A reproducible Monte Carlo manuscript."},
    bibliography="references.bib",  # .bib file or structured entries
    csl="styles/numeric.csl",  # optional CSL style
    keep_source=True,
)
```

Or from the CLI:

```
uv run skrisk report examples/models/miller.yaml \
  --output out/miller-manuscript \
  --audience academic --format html,pdf,docx \
  --csl styles/numeric.csl --keep-source
```

The committed sample manuscript from the Miller reference model is available as [HTML](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript.html>), [PDF](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript.pdf>) and [DOCX](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript.docx>); see the [academic manuscript example](<https://qu4nt.github.io/scikit-risk/dev/examples.html#academic-manuscript-example>) and the generator source [`examples/manuscripts/generate_miller_manuscript.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/manuscripts/generate_miller_manuscript.py>).

**Executable mode is opt-in.** Default rendering uses `--no-execute` and precomputed artifacts only. To run the model in the project uv environment through a Jupyter kernel and verify its manifest/result checksum in the manuscript appendix:

```
uv sync --extra execute
uv run skrisk report examples/models/miller.yaml \
  --output out/miller-manuscript-executable \
  --audience academic --format html --execute
```

Executable mode requires a portable model and the optional `execute` extra (`ipykernel`, `nbclient`, `nbformat`). Prefer fresh execution for audit runs; `freeze: auto`/cache options in a custom template are for iterative writing and should be cleared before final verification. See the [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html#executable-academic-mode-opt-in>) for caching guidance and limitations.

## Custom templates and branding

Copy the packaged template to customize layout, sections and assets without editing Python code:

```
from skrisk import copy_report_template, render_report

template = copy_report_template("brand/template")
# Edit template/report.qmd, template/brand.yml, template/styles.css and logo.
render_report(
    model,
    result,
    "out/branded-report",
    template_dir=template,
    brand_file="brand/brand.yml",
    formats="html,pdf,docx",
    keep_source=True,
)
```

A brand file supports standard Quarto keys (`meta`, `color`, `typography`, `logo`) plus the scikit-risk `report` block (`logo`, `logo_alt`, `logo_width`, `contact`, `footer`, `classification`, and `include_model_dag`/`model_dag` for DAG suppression/configuration). The packaged default uses the scikit-risk logo, red/orange/navy palette and Source Sans Pro-style typography.

## Report content

The default consulting report includes cover/branding, executive summary, scope and methodology, assumptions and limitations, data provenance, **Model structure** (shared model DAG figure, legend, model structure table, validation and provenance), distributions, correlations, convergence diagnostics, results summary, risk metrics/stoplight, sensitivity/tornado, scenario comparison, figures, provenance, appendices and references. The academic manuscript template includes a title/abstract block, introduction, methods, model structure, results, discussion, conclusions, computational reproducibility appendix and citeproc bibliography. Missing optional metrics degrade to explicit placeholders instead of failing the render.

The output directory contains `report.<format>`, `report.json`, `manifest.json`, `references.bib`, `model_dag.svg`, `model_dag.png`, `figures/` and optional `quarto-source/`. See the complete [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>) for the versioned bundle contract, branding precedence and section list.

## Troubleshooting

- **“Quarto CLI was not found”**: install Quarto and put it on `PATH`, or pass `--quarto`.
- **PDF missing Typst**: install `typst` from [https://github.com/typst/typst/releases](<https://github.com/typst/typst/releases>), or select LaTeX with `--pdf-engine latex`.
- **Template/brand path errors**: use an explicit existing directory/file; `copy_report_template` creates a safe starting point.
- **No network during docs build**: the documentation site never executes Quarto; reports are rendered on demand or committed as pre-rendered artifacts in the [examples gallery](<https://qu4nt.github.io/scikit-risk/dev/examples.html>).
