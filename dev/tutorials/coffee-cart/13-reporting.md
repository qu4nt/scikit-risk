# Chapter 13: Reports, branding and academic mode

A simulation result in a notebook or `results.json` is useful to an analyst, but Maya's lender, partners and reviewers need a document they can read and audit. The document must show what was modeled, which assumptions were made, which results matter, how much risk remains and where every number came from. It also needs consistent branding, citations and reproducible provenance.

This chapter turns the finalized Riverbend Coffee result into a **versioned report bundle** and renders self-contained **HTML**, **PDF** and **DOCX** reports with the external Quarto CLI. It also covers audience presets, branding/logo configuration, citations/bibliography, optional executable academic mode, Workbench report export and the error/recovery paths for missing tools.

## What you will build

Using the consolidated final model (no graph changes), you will:

- build a deterministic `skrisk.report-bundle` version 1 contract from the precomputed result, including:
- 17 consulting sections from cover to bibliography;
- summary, risk, stoplight, sensitivity, scenario tables and figures;
- the optional **Model structure** section and shared model DAG assets (`model_dag.svg`/`model_dag.png`);
- Riverbend branding and a custom brand YAML file; and
- a 12-entry bibliography from `references.bib`;
- render the committed consulting report artifacts under `examples/tutorials/coffee_cart/reports/` in HTML, PDF and DOCX with `quarto-source/` kept for audit;
- re-render the committed bundle to a new output directory without re-running the model;
- inspect the branded report cover preview and report structure; and
- understand and run the academic manuscript path, including the opt-in executable mode boundary (`--execute`), plus Web/CLI error recovery for missing Quarto/Typst.

The model hash remains `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7`; the default result checksum remains `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb`.

## Learning goals

By the end of this chapter you will be able to:

- explain the report bundle contract and why default rendering never re-runs simulations or executes code;
- select consulting, technical or academic audience presets and custom sections;
- configure branding through a brand YAML file (colors, typography, footer, classification, contact and logo width/aspect ratio);
- render HTML, PDF and DOCX through Quarto and understand its external tool requirements (Quarto, Typst or LaTeX);
- include a model DAG section with accessible caption/alt text and provenance;
- add citations, bibliography entries and optional CSL styling; and
- distinguish normal Workbench report export from hybrid advanced options and opt-in executable academic mode.

## Theory in context

### The report bundle contract

scikit-risk separates **computed evidence** from **rendered presentation**. `build_report_bundle(model, result, ...)` produces a versioned `skrisk.report-bundle` format version 1 containing:

| Field group | Contents |
| --- | --- |
| `metadata` | Title, subtitle, authors, organization, version, description, assumptions, limitations, citations, keywords, raw merged metadata |
| `model` | Schema/format version, canonical model hash, hash kind, model metadata, report settings, node/output lists |
| `run` | Seed, seed fingerprint, `nsim`, sampling method/config, RNG scheme version, outputs and deterministic result checksum |
| `tables` | Exact input/distribution/node/correlation tables, summary, convergence, risk metrics, stoplight, sensitivity and precomputed scenario records |
| `figures` | Deterministic figure descriptors (id, kind, node, title, caption, alt text, relative path) |
| `model_dag` | Optional DAG descriptor: enabled flag, title, caption/alt text, legend, node/edge counts, node type counts, validation, provenance, staged SVG/PNG paths |
| `bibliography` | Normalized BibTeX entries and optional staged CSL style |
| `provenance` | Manifest copy/hash, environment snapshot, input hashes, command, timestamps and result checksums |
| `layout` | Audience preset, ordered sections, selected outputs |
| `branding` | Effective name, logo path/alt/width, colors, typography, contact, footer, classification |
| `analysis` | Risk/stoplight/sensitivity/scenario configuration for traceability |

The contract serializes to deterministic strict JSON (`report.json`, sorted keys, no `NaN`/`Infinity`). Every number in `tables` comes from `SimulationResult` analytics methods or supplied precomputed records; default `render_report` passes a precomputed result and runs Quarto with `--no-execute` and `execute.enabled: false`. That means no model code or simulation runs during default reporting.

**What the contract does not guarantee.** A precise report is not proof that the model is correct: calibration, assumptions, correlations and scenario definitions still matter. The contract also does not embed arbitrary Python objects or raw secrets; it embeds sanitized/serialized metadata and manifests. If you pass stale scenario records or tune on a holdout, the report will faithfully render the wrong analysis. Validate the analysis before branding it.

### Audiences, sections and precomputed scenarios

`audience` selects a section preset:

- **consulting** (default): cover, executive summary, scope/methodology, assumptions, data provenance, model structure, distributions, correlations, convergence, summary, risk metrics/stoplight, sensitivity, scenarios, figures, provenance, appendices and bibliography;
- **technical**: same full technical tour without the executive summary; and
- **academic**: scholarly template sections (`introduction`, `methods`, `results`, `discussion`, `conclusions`, `model_dag`, `appendices`, `bibliography`) with a title/abstract block, numbered cross-references and citeproc bibliography.

`sections=`/`--sections` overrides a preset with an ordered list or `all`. Missing optional data degrades to explicit placeholders rather than failing: for example, no stoplight thresholds renders a placeholder instead of colors. Scenario comparison tables are **never computed implicitly** by the renderer; pass a precomputed `ScenarioComparison` from chapter 10 to `build_report_bundle`/`render_report`. The committed Riverbend consulting report therefore includes the five scenario records because the generator passes them; a simple CLI `skrisk report final.yaml` renders a placeholder in the scenarios section unless rendering a bundle that already contains the records.

### External tools: Quarto, Typst and LaTeX

Quarto is an external binary, not a Python dependency. Reporting requires **Quarto \>= 1.6.0** on `PATH` or via `--quarto`:

- **HTML** is self-contained (embedded CSS, resources and figures) and needs only Quarto;
- **DOCX** embeds figures/tables and needs only Quarto;
- **PDF** defaults to Quarto's **Typst** engine, which requires the external `typst` CLI on `PATH`; or select `--pdf-engine latex` / `xelatex` / `lualatex` / `tectonic` with a TeX installation.

Missing tools fail with actionable guidance rather than silently falling back. For example, without Typst:

```
FileNotFoundError: PDF rendering with Quarto's Typst engine requires the
external 'typst' CLI, which is not installed by uv or pip. Install Typst from
https://github.com/typst/typst/releases and ensure 'typst' is on PATH, or pass
pdf_engine='latex' with a LaTeX installation.
```

Missing Quarto/Missing template/format/CSL/brand errors similarly return exit code `1` in CLI (or structured JSON error payloads with `--json`). See the [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>) for install instructions and engine comparison.

### Branding, logo aspect ratio and citations

Branding can come from model metadata/report settings, a brand YAML file (`--brand`), the Workbench dialog preset/brand file, or programmatic `branding=` overrides. The packaged templates use CSS rules such as:

```
.report-cover img {
  height: auto;
  width: auto;
  max-width: 100%;
  object-fit: contain;
}
```

which preserve the logo's intrinsic aspect ratio at any `logo_width` (for example `20%`) instead of stretching or cropping it. Branding covers cover logo/alt text, colors, typography, prepared-by/organization/contact details, footer and classification. The Riverbend brand file uses colors `#6f4e37` (coffee brown), `#c58b4e` (caramel) and `#2f4f3a` (forest green), Source Sans Pro typography and a 20% logo width.

Citations come from model metadata, run-manifest metadata or an explicit `.bib` file/structured entries. The rendered bibliography is backed by `references.bib` in the report output; academic mode can additionally accept a `.csl` style file, staged as `citation-style.csl`, for citeproc formatting. The committed Riverbend `references.bib` contains 12 entries covering the synthetic dataset, textbook/statistics references, risk/copula/Sobol references and the scikit-risk software.

### Academic manuscripts and opt-in executable mode

`--audience academic`/`--report-template academic` uses the scholarly template: title/abstract, Introduction, Methods with model provenance, Model structure DAG, Results with numbered tables/figures, Discussion, Conclusions, Appendices and citeproc References. Default academic rendering is still precomputed (`--no-execute`): no model code runs during Quarto rendering.

**Executable mode is explicit opt-in.** Pass `executable=True` or `--execute` only when you want the academic manuscript to run the portable model through a Jupyter kernel (`uv sync --extra execute` provides `ipykernel`, `nbclient`, `nbformat`) and verify the manifest/result checksum in the appendix. It requires the academic template and a portable model (registered operations); non-portable runtime-fingerprint models fail with guidance. Keep `quarto-source/` (`--keep-source`) for audit, prefer fresh execution (`execute.cache: false`), and clear `_freeze` caches before final verification. Executable mode is intentionally outside default reporting so normal HTML/PDF/DOCX generation works without Jupyter.

### Limitations

- Quarto/Typst/LaTeX are external tools; HTML and DOCX work without Typst, but PDF requires a PDF engine. CI installs Quarto and Typst explicitly.
- PDF/HTML/DOCX layout and pagination differ; HTML embeds resources, PDF is fixed-layout and DOCX is editable. Always inspect the format you will send.
- Branding is configuration and CSS, not a security boundary; do not put secrets in brand files or model metadata.
- The report contract records values but does not prove model validity, calibration or lack of bias; it is evidence, not a certificate.
- Advanced report options (executable mode, CSL, custom template directory, explicit sections) are CLI/Python hybrid paths; the Workbench dialog covers normal template/audience/branding/formats/keep-source exports (parity items `G4`/`G11`).
- Committed report artifacts have environment-dependent metadata/package fields; tests verify contract checksums/model/result identity and content, not cross-platform byte identity of PDF/DOCX/HTML.

## Change the model, node by node

No model nodes or edges change in chapter 13. The report settings/citations that drive this chapter were added to the consolidated final model in chapter 11 (metadata, 12 citations, `report` sections/formats/branding/DAG settings). The DAG is unchanged:

Model DAG: Riverbend Coffee: second cart and festival contract 31 nodes · 35 edges · valid (0 errors · 0 warnings)

Diff against previous model: unchanged from chapter 12 (0 added, 0 removed, 0 changed nodes or edges). See [`dag-step-11-yaml-cli.svg`](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg>) for the full graph. Reporting is a presentation layer over the same precomputed result; the report's **Model structure** section embeds its own staged `model_dag.svg`/`model_dag.png` generated from that same contract.

## Build it in Python

### Build a complete bundle with precomputed scenarios

```
from skrisk import (
    build_report_bundle,
    load_model,
    load_report_bundle,
    render_report,
    write_report_bundle,
)

model = load_model("examples/models/riverbend_coffee.yaml")
result = model.run(seed=42, nsim=4_096)
scenarios = model.run_declared_scenarios(
    nodes=["total_profit"],
    seed=42,
    nsim=4_096,
    confidence_levels=(0.90, 0.95),
    tail="lower",
    targets={"total_profit": 2_000.0},
    stoplight_thresholds={"total_profit": (0.0, 2_000.0)},
)

bundle = build_report_bundle(
    model,
    result,
    bibliography="examples/tutorials/coffee_cart/references.bib",
    scenarios=scenarios,
    confidence_levels=(0.90, 0.95),
    risk_tail="lower",
    stoplight_thresholds=(0.0, 2_000.0),
    stoplight_tail="lower",
    outputs=["total_profit"],
    audience="consulting",
)
assert bundle.data["kind"] == "skrisk.report-bundle"
assert bundle.data["model_dag"]["enabled"] is True
assert len(bundle.data["tables"]["scenarios"]) == 5
assert load_report_bundle(bundle.to_json()).to_dict() == bundle.to_dict()

artifacts = write_report_bundle(bundle, "out/riverbend-bundle")
# writes report.json, manifest.json, references.bib, model_dag.svg/png,
# figures/total_profit_histogram.png and figures/total_profit_tornado.png
```

`write_report_bundle` writes only the evidence contract/assets without running Quarto. `render_report` builds the same bundle and renders requested formats:

```
from skrisk import render_report

report = render_report(
    model,
    result,
    "out/riverbend-report",
    formats=("html", "pdf", "docx"),
    brand_file="examples/tutorials/coffee_cart/branding/riverbend-brand.yml",
    bibliography="examples/tutorials/coffee_cart/references.bib",
    scenarios=scenarios,
    confidence_levels=(0.90, 0.95),
    risk_tail="lower",
    stoplight_thresholds=(0.0, 2_000.0),
    stoplight_tail="lower",
    outputs=["total_profit"],
    audience="consulting",
    keep_source=True,
    overwrite=True,
)
print(report.rendered)
print(report.project_dir)
```

The output directory contains `report.html`, `report.pdf`, `report.docx`, `report.json`, `manifest.json`, `references.bib`, `model_dag.svg`, `model_dag.png`, `figures/` and `quarto-source/`. The generator also keeps `source/model.yaml` and `source/riverbend-brand.yml` alongside the committed artifacts for audit.

### Re-render an existing bundle and customize templates/branding

```
from skrisk import copy_report_template, render_report_bundle

bundle = load_report_bundle("out/riverbend-report/report.json")
html_only = render_report_bundle(
    bundle,
    "out/riverbend-html",
    formats=("html",),
    overwrite=True,
)
print(html_only.rendered)

template = copy_report_template("out/custom-template")
# Edit template/report.qmd, template/brand.yml, template/styles.css or logo
```

Re-rendering a loaded bundle does not simulate the model. Relative logo paths inside a bundle are resolved from the bundle source directory; the bundled `model_dag.svg`/`figures/` are copied into the staging project. Custom template directories allow layout changes without Python edits; keep the `%%SKRISK_SECTIONS_START%%`/`%%SKRISK_SECTIONS_END%%` markers if you want Python-generated sections to be inserted.

### Academic manuscript example

```
academic = render_report(
    model,
    result,
    "out/riverbend-manuscript",
    audience="academic",
    template="academic",
    formats=("html",),  # add pdf/docx when tools/extras are installed
    brand_file="examples/tutorials/coffee_cart/branding/riverbend-brand.yml",
    bibliography="examples/tutorials/coffee_cart/references.bib",
    outputs=["total_profit"],
    confidence_levels=(0.90, 0.95),
    risk_tail="lower",
    stoplight_thresholds=(0.0, 2_000.0),
    stoplight_tail="lower",
    keep_source=True,
)
```

This produces a scholarly manuscript with Introduction, Methods, Model structure, Results, Discussion, Conclusions, Appendices and References. Add `executable=True` only after `uv sync --extra execute`; default rendering never runs a Jupyter kernel.

Run the complete chapter checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-13-reporting.py
```

Expected output on a machine with Quarto installed:

```
Nodes: 31
Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7
Result checksum: ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb
Bundle kind: skrisk.report-bundle version=1
Bundle sections: 17 scenario_records=5 bibliography_entries=12
Model DAG: enabled=True node_count=31 edge_count=35
Brand: Riverbend Coffee logo_width 20%
Logo aspect-ratio CSS guard: True
Executable mode guard: True
Missing Quarto guidance: True
Committed report artifacts: html, pdf, docx; sections=17
Committed report checksums verified: True
Quarto render: formats=html report_json=report.json
Rendered HTML checked: True
```

Without Quarto the `Quarto render` line is replaced by `Quarto render: skipped (install Quarto from https://quarto.org/docs/get-started/)` and `Rendered HTML checked: False`; the bundle checks and committed artifact verification still run. The complete script is [`step-13-reporting.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-13-reporting.py>).

## Build it from YAML and the CLI

The chapter uses the final model YAML and committed report bundle. Render a fresh consulting report from the CLI:

```
uv run skrisk report examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-report \
  --format html,pdf,docx \
  --seed 42 --nsim 4096 \
  --audience consulting \
  --brand examples/tutorials/coffee_cart/branding/riverbend-brand.yml \
  --outputs total_profit \
  --stoplight-thresholds 0,2000 --stoplight-tail lower \
  --keep-source --overwrite
```

Pass `--csl path/to/style.csl` for a CSL style, `--template DIR` for a copied custom template, and `--bundle reports/report.json` to re-render the committed bundle without simulation:

```
uv run skrisk report \
  --bundle examples/tutorials/coffee_cart/reports/report.json \
  --output /tmp/riverbend-report-html \
  --format html --overwrite --json
```

Actual JSON keys from that command include:

```
{
  "status": "ok",
  "bundle": "examples/tutorials/coffee_cart/reports/report.json",
  "output_dir": "/tmp/riverbend-report-html",
  "rendered": {"html": "/tmp/riverbend-report-html/report.html"},
  "report_json": "/tmp/riverbend-report-html/report.json",
  "manifest_path": "/tmp/riverbend-report-html/manifest.json",
  "bibliography_path": "/tmp/riverbend-report-html/references.bib",
  "quarto_version": "1.11.10"
}
```

Remember that `skrisk report model.yaml` simulates once but does not automatically run declared scenarios; the scenarios section shows a placeholder unless you render a bundle that already has precomputed scenario records (as the committed bundle does). For an academic manuscript:

```
uv run skrisk report examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-manuscript \
  --audience academic --format html,pdf,docx \
  --brand examples/tutorials/coffee_cart/branding/riverbend-brand.yml \
  --overwrite

# Optional: format citations with an existing CSL style file.
uv run skrisk report examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-manuscript-csl \
  --audience academic --format html \
  --brand examples/tutorials/coffee_cart/branding/riverbend-brand.yml \
  --csl /path/to/an-existing-style.csl --overwrite

# Opt-in executable academic mode (requires uv sync --extra execute)
uv run skrisk report examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-manuscript-executable \
  --audience academic --format html --execute --overwrite
```

External tool recovery:

```
quarto --version                         # must be >= 1.6.0
typst --version                          # required for default PDF engine
uv run skrisk report ... --format html   # HTML needs only Quarto
uv run skrisk report ... --format html,docx  # no Typst needed
uv run skrisk report ... --format pdf --pdf-engine latex  # TeX alternative
```

If Quarto or Typst is missing, exit code is `1` with install guidance; no partial output directory is published. If you request `--execute` with the consulting template, the CLI returns an error explaining that executable mode requires the academic manuscript template.

## Build it in the Workbench

Normal report export is direct in the Workbench. For a new report run, edit the model's **Organization**, **Prepared for** and **Units** fields in the Model workspace metadata editor, click **Save model**, then run or open the saved run; those values flow into the report bundle metadata and cover. Open the saved final run (`runs/final`) on **Results**, scroll to **Dashboard controls**, and click **Export report** (or open the **Export** page and click the **Export report** card):

1. The **Export Quarto report** dialog shows the source model, seed `42`, `nsim=4096` and sampler from the opened run.
2. Set **Report output directory** to `reports/ui-report`.
3. Choose **Report template** (`Consulting report` or `Academic`), **Report audience** (`Consulting`, `Technical` or `Academic`) and **Branding preset** (`Default`, `Consulting report`, `Corporate risk`, ...) or provide a workspace-relative **Brand YAML file** such as `branding/riverbend-brand.yml`.
4. Check formats **HTML**, **PDF** and/or **DOCX**, optionally **Keep Quarto source files**, **Overwrite existing report directory**, and optionally a custom **Quarto executable** path.
5. Click **Render report**. A background worker shows stage progress/status; on success the dialog lists generated file links with sizes and the report bundle path; on failure it shows the actionable error and notification.

![Workbench Export Quarto report dialog with consulting template, audience, branding file, HTML format and keep-source option](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-report-export-step-13.png>)

*Figure 13.1 — The Workbench report export dialog after opening the final saved run. The dialog exposes template, audience, branding preset/brand YAML file, HTML/PDF/DOCX formats, Quarto path, overwrite and keep-source controls.*

> [!NOTE]
>
> **Workbench path and hybrid boundaries**
>
> The Workbench directly renders normal consulting/technical/academic reports in HTML/PDF/DOCX from the current run or saved run, with branding preset/brand YAML, template, audience, keep-source and Quarto path controls. The Model page metadata editor edits core report metadata **Organization**, **Prepared for** and **Units (one node=unit per line)** (`G4`); save the model before running it so the new run's report picks up the updated metadata and branding defaults. Advanced options remain hybrid CLI/Python: full `report_settings` fields beyond those core metadata fields (classification/contact/footer defaults and custom brand YAML), executable academic mode, custom CSL files, explicit section lists, custom template directories and programmatic `scenarios`/bundle overrides (`G11`). For the exact committed report in this tutorial, use the Python generator/CLI (which pass precomputed scenarios and a custom brand file); use the Workbench dialog for interactive re-rendering of a saved run, then verify the generated links and contract values.

The Export page also exposes a **Report export** card using the same dialog; it requires an opened run/saved run so the latest result is available.

## Run it and interpret the result

The committed Riverbend report is generated from the stabilized final model run (`seed=42`, `nsim=4096`, LHS) with the 5 precomputed scenario records and the Riverbend brand file. Key artifacts under `examples/tutorials/coffee_cart/reports/`:

| Artifact | Size | SHA-256 | Notice |
| --- | ---: | --- | --- |
| `report.html` | 4,849,309 bytes | `be940271...b067c6` | Self-contained HTML with embedded resources/figures |
| `report.pdf` | 557,210 bytes | `b07493b3...fa5cad` | 21-page PDF via Quarto/Typst (reference environment) |
| `report.docx` | 964,318 bytes | `1b1cc3d2...e47c3c` | Editable Word document |
| `report.json` | 390,123 bytes | `0de4b0a5...c94e6d` | Versioned bundle contract |
| `manifest.json` | 30,092 bytes | `47193a6a...32c11a` | Run manifest copy |
| `references.bib` | 2,949 bytes | `8d81d8ae...6d6916` | 12-entry bibliography |
| `model_dag.svg` / `model_dag.png` | 33,944 / 635,022 bytes | `8e8c0c2f...c94c57` / `283987c5...d18b20` | Shared DAG section assets |

The cover preview below shows the branded report (`#2f4f3a` headings, title and table of contents); the HTML/PDF/DOCX outputs contain the full consulting sections from cover and executive summary through the Model structure DAG, risk/stoplight, sensitivity, scenarios, figures, provenance, appendices and references.

![First-page preview of the committed Riverbend Coffee consulting report with branded title and table of contents](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/report-preview-step-13.png>)

*Figure 13.2 — Preview of the committed consulting report (`report.pdf` first page; the HTML/PDF/DOCX bundle also contains the branded cover, Model structure DAG, result tables, figures and references).*

The report contract records:

- kind `skrisk.report-bundle`, format version `1`;
- model hash `1aa852e4...ba7`, result checksum `ea12d60f...27fb`, `seed=42`, `nsim=4096`, `sampling_method=latin_hypercube`;
- 17 consulting sections in order (`cover`, `executive_summary`, `scope_methodology`, `assumptions`, `data_provenance`, `model_dag`, `distributions`, `correlations`, `convergence`, `summary`, `risk_metrics`, `sensitivity`, `scenarios`, `figures`, `provenance`, `appendices`, `bibliography`);
- 5 scenario records and 12 bibliography entries;
- `model_dag.enabled=True`, 31 nodes, 35 edges, `model_dag.svg`/`.png`;
- branding name `Riverbend Coffee`, coffee-brown/caramel/forest-green palette, `logo_width=20%`, footer and classification `Tutorial reference`.

### Interpretation checklist

- Validate the report contract first: kind/version, model hash, result checksum, seed/nsim/sampler and selected sections.
- Check the audience and outputs: consulting includes executive summary; technical omits it; academic uses scholarly sections and citations.
- Verify the **Model structure** section shows the correct DAG nodes/edges and accessible caption/alt text, and that `model_dag.svg/png` are staged.
- Inspect branding visually: logo aspect ratio (no stretching/cropping), colors, typography, footer, classification and contact details.
- Read numbers against the simulation/chapter 8/10 tables: mean 2,060.41, P05 -156.92, P95 3,887.06, target probability 53.2%, risk VaR95 -156.92, scenario records 5 and leading driver `daily_demand_base`.
- Check citations/bibliography and provenance/manifest hash; ensure the report format you send was actually inspected (HTML/PDF/DOCX pagination differs).
- Treat executive/consulting report as communication, not proof of model validity; keep calibration/limitations visible.

> [!WARNING]
>
> **Pitfall: missing tools, stale scenarios and executable surprises**
>
> Default report rendering never runs your model and never computes scenarios implicitly. If you forget to pass precomputed scenarios, the scenarios section shows an explicit placeholder rather than stale or fabricated numbers. If PDF fails with a Typst error, install Typst or use `--pdf-engine latex`/`--format html,docx`. Executable academic mode is opt-in only and requires `uv sync --extra execute` plus a portable model; never enable it in an untrusted or un-audited environment.

## Checkpoint

**Python checkpoint**: [`step-13-reporting.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-13-reporting.py>)  
**Portable model YAML**: [`step-11-yaml-cli.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml>) (reused because chapter 13 changes no model nodes)  
**Report artifacts**: [`report.html`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reports/report.html>) · [`report.pdf`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reports/report.pdf>) · [`report.docx`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reports/report.docx>) · [`report.json`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reports/report.json>) · [`quarto-source`](<https://github.com/qu4nt/scikit-risk/tree/main/examples/tutorials/coffee_cart/reports/quarto-source>)  
**Supporting sources**: [`references.bib`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/references.bib>) · [`riverbend-brand.yml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/branding/riverbend-brand.yml>)  
**Preview / Workbench**: [report preview](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/report-preview-step-13.png>) · [report export dialog screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-report-export-step-13.png>)

| Check | Expected value |
| --- | --- |
| Report contract | `skrisk.report-bundle` version `1` |
| Model / result identity | `1aa852e4...ba7` / `ea12d60f...27fb` |
| Sections / scenarios / citations | 17 / 5 / 12 |
| Model DAG in report | enabled, 31 nodes, 35 edges, SVG+PNG staged |
| Branding | `Riverbend Coffee`, 20% logo width, brand colors/typography |
| Committed formats | HTML (4,849,309 B), PDF (557,210 B), DOCX (964,318 B) |
| Report contract/artifacts | verified by `scripts/generate_tutorial_artifacts.py --check` |
| Missing Quarto/Typst behavior | actionable error; HTML/DOCX work without Typst |

> [!NOTE]
>
> **Artifact checksums and platforms**
>
> The committed report files and their hashes are recorded in `examples/tutorials/coffee_cart/reference-metadata.json` and verified by the generator `--check`. PDF/DOCX/HTML bytes can vary across Quarto, Typst/LaTeX, font and platform versions; the portable contract fields (model hash, result checksum, tables, layout and provenance) are the stable identity used for drift checks.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-13-reporting.py
uv run python scripts/generate_tutorial_artifacts.py --check
uv run skrisk report --bundle examples/tutorials/coffee_cart/reports/report.json \
  --output /tmp/riverbend-report-html --format html --overwrite --json
```

## Common pitfalls

Common misinterpretations and recovery:

- **Quarto not installed.** Install Quarto \>= 1.6 and put it on `PATH`, or pass `--quarto`/`quarto=`; HTML/DOCX still require Quarto. Missing Quarto returns exit code `1` with install guidance.
- **PDF engine missing.** Default PDF uses Typst; install it from [https://github.com/typst/typst/releases](<https://github.com/typst/typst/releases>) or use `--pdf-engine latex` and a TeX distribution. Do not silently switch engines in production.
- **Expecting CLI model report to include scenarios.** The renderer never runs declared scenarios implicitly; pass a precomputed `ScenarioComparison` in Python or render a bundle that already contains scenario records.
- **Overwriting unintentionally.** Existing non-empty directories/archives are protected unless `--overwrite`/`overwrite=True` is explicit.
- **Template/brand path errors.** Pass an existing template directory or brand YAML file; logo paths resolve relative to the brand file directory. Keep `height: auto; width: auto; max-width: 100%; object-fit: contain;` in custom CSS so logo aspect ratio is preserved.
- **Academic/executable confusion.** `--audience academic` selects the scholarly template in precomputed mode; `--execute` is a separate opt-in requiring `uv sync --extra execute`, Jupyter and a portable model.
- **CSL/bibliography errors.** A CSL must be an existing `.csl` file; bibliography paths must exist; malformed citations fail validation rather than disappearing.
- **Editing committed artifacts by hand.** Regenerate with `scripts/generate_tutorial_artifacts.py --write` and verify with `--check`; metadata checksums catch drift.
- **Trusting the report as model validation.** Review assumptions, calibration, risk and limitations; branding does not replace uncertainty communication.

## Exercises and further reading

1. **Render the technical audience.** Run `render_report` or `skrisk report` with `--audience technical --format html` and compare the section list with consulting. Which section disappears, and why?
2. **Customize the brand.** Copy the brand YAML to `/tmp`, change the primary color, footer and `logo_width` to `30%`, render HTML and inspect the cover logo aspect ratio. Then restore the committed files.
3. **Render the academic manuscript.** Use `examples/tutorials/coffee_cart/references.bib` with `--audience academic --format html` and inspect Introduction, Methods, Model structure, Results, Discussion, Conclusions and References. Add a simple `.csl` file and compare citation formatting.
4. **Try executable mode safely.** With `uv sync --extra execute`, render the academic manuscript in a temporary directory with `--execute --format html    --keep-source`; inspect the executable appendix cell and confirm the printed result checksum matches the manifest.
5. **Re-render without simulation.** Render `reports/report.json` to a new directory with `--bundle`; confirm no model simulation runs and the tables/checksums match the committed contract.
6. **Inspect report provenance.** Open `reports/report.json` and list the model hash, result checksum, manifest SHA-256, model DAG asset paths and bibliography entries. Explain how a reviewer uses them to audit the report.

Further reading:

- [Reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>)
- [Render reports how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reports.html>)
- [Academic manuscripts](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html#academic-manuscripts>)
- [PDF engines: Typst vs LaTeX](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html#pdf-engines-typst-vs-latex>)
- [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>)
- [Next chapter: Reproducibility and package verification](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/14-reproducibility.html>)
