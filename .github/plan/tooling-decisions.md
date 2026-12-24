# Tooling and architecture evaluation (December 2026)

This document records the analysis behind several roadmap issues:

- **uv** is the canonical Python project/environment/build tool (`P0-01`, `P0-03`, `P0-04`, `P0-06`, `P3-03`, `P6-05`).
- **Zensical** is used for the project documentation site; **Quarto** is used for generated reports and manuscripts, not as the primary docs generator (`P0-06`, `P0-07`, `P4-*`).
- **NiceGUI** is the recommended Python-first GUI framework for the local-first application (`P5-01`), with a deliberate escape hatch for a custom Vue graph canvas. The formal decision and service/UI boundary are recorded in [ADR-0007](../../docs/adr/0007-ui-architecture.md).

These are recommendations for the plan; the corresponding ADRs in `P0-06` and `P5-01` are where the final decisions get formally recorded.

---

## 1. Python project tooling: uv

**Recommendation: adopt uv as the single project tool.**

uv provides project environments, a universal lockfile (`uv.lock`), Python version management, dependency groups/extras, tool execution and build/publish in one fast binary. It replaces the old `pip` + pinned `requirements.txt` workflow and fits both library development and reproducible scientific runs.

Consequences for the repository:

- `pyproject.toml` (PEP 621) + committed `uv.lock` + `.python-version` are the single source of truth; remove the obsolete 2022 `requirements.txt` pins.
- Runtime dependencies live in `[project.dependencies]`; optional capabilities (`plot`, `report`, `jupyter`, `ui`) use extras; maintainer tooling (`dev`, `docs`) uses PEP 735 dependency groups.
- Standard developer commands: `uv sync --locked`, `uv add`, `uv run pytest`, `uv run ruff ...`, `uv run zensical ...`, `uv build`, `uv publish`.
- CI uses `astral-sh/setup-uv` and locked installs; release automation and reproducibility bundles record the lockfile hash (or a `uv export` snapshot).
- Target Python floor: **>= 3.11** (matches modern tooling and is required by Zensical).
- Zensical documents a caveat with uv's symlink install mode; keep the default uv link mode (or set copy mode if needed) and pin Zensical in `uv.lock`.

References: <https://docs.astral.sh/uv/>

---

## 2. Documentation toolchain: Zensical vs Quarto

### Decision

- **Zensical** builds the scikit-risk documentation site: home, tutorials, how-to guides, theory pages with citations, API reference via `mkdocstrings`, changelog, contributor docs and a Spanish section.
- **Quarto** is the *reporting and manuscript engine* used by scikit-risk to generate consulting deliverables and academic outputs (HTML, PDF, DOCX) from model results and manifests.
- Quarto is **not** used as the primary project documentation generator.

### Why Zensical for the documentation site

Zensical (v0.1.x beta as of December 2026, MIT) is built by the creators of Material for MkDocs. It is a Rust + Python static site generator with first-class documentation UX:

- Native config via `zensical.toml` (and compatibility with `mkdocs.yml`), `zensical new/serve/build --strict`.
- Support for `mkdocstrings` (Python API reference from docstrings), `mkdocstrings-python`, `mkdocs-jupyter`, macros, tags, search/offline search, `llms.txt`, redirects and versioning via the `mike` integration.
- Material-style docs features (navigation, admonitions, math, diagrams, 60+ languages, blog/tags) and a modern or classic theme; fast Rust-based builds.
- Installed and pinned with uv (`uv add --group docs zensical mkdocstrings-python`), no separate system runtime required.
- Risks to manage: it is still beta 0.1.x, does not run arbitrary MkDocs plugins/hooks, uses MiniJinja templates and may need `zensical build --clean` after upgrades. Mitigation: pin the version in `uv.lock`, avoid custom plugins/hooks, keep content portable Markdown (so MkDocs/Material remains a fallback), and use `--strict` in CI.

### Why Quarto fits reports but not the primary docs site

Quarto is a technical publishing system for computational documents, websites and books:

- Executes Python code via Jupyter kernels, produces HTML, PDF (LaTeX or Typst), DOCX, EPUB, presentations and dashboards from `.qmd`/`.ipynb` sources.
- Strong scholarly features: citations/bibliographies, cross-references for figures/tables/equations, appendices, book/manuscript structures, `brand.yml` theming, website search/navigation.
- This is an excellent match for **consulting reports** (branded PDF/DOCX/HTML), **academic manuscripts** (methods/results with citations) and executable reproducibility appendices.

Reasons not to make Quarto the primary documentation site:

| Concern | Zensical | Quarto |
|---|---|---|
| Runtime/install | Python package, managed by uv/lockfile | Separate Quarto CLI binary/toolchain (not a Python package installed via uv) |
| API reference | Native `mkdocstrings` integration and Python object cross-references | No equivalent built-in API doc generator for Python; requires custom scripting/tooling |
| Docs-site ergonomics | Docs-first navigation, search, offline/LLM docs, tags, versioned docs (mike), MkDocs-compatible layout | Website/book features are good, but oriented to narrative/computational publishing rather than API/software docs |
| Build behavior | Pure static Markdown rendering, fast/stable CI | Executes code when requested; rich but heavier and potentially slower/more variable in CI |
| Multi-format scholarly/report output | Not its purpose | Best-in-class HTML/PDF/DOCX/DOCX manuscripts, citations and cross-refs |
| Maturity/ecosystem | Beta 0.1.x but backed by Material for MkDocs team | Mature, large ecosystem; separate dependency/version to manage |

### Resulting boundary

- Docs live in `docs/` and are built with Zensical. API pages use mkdocstrings; theory pages include formulas/references; reference Quarto reports are published as rendered artifacts/downloads (not generated during the Zensical build).
- Reports are generated from a versioned result/manifest data contract into a packaged Quarto template; `skrisk report` shells out to the pinned/validated Quarto CLI in a staging/output directory. Default reports use precomputed results (no implicit simulation); an opt-in academic mode can execute code in the project uv environment.
- CI installs Zensical through uv and Quarto separately for report smoke tests; report tests skip or run conditionally when Quarto is absent locally.

References: <https://zensical.org/docs/>, <https://zensical.org/docs/compatibility/mkdocs/> (plugins), <https://zensical.org/docs/setup/basics/>, <https://quarto.org/docs/websites/>, <https://quarto.org/docs/computations/python.html>, <https://quarto.org/docs/books/>

---

## 3. GUI frontend framework analysis

### Requirements

The GUI should be:

- Local-first (`skrisk ui` opens an app on localhost, optional native window later) and installable as an optional extra via uv.
- Python-first for a small scientific team, with a good component library, charts and testing tools.
- Capable of a real workbench: project/file workspace, validation, model editor with a DAG view, distribution/correlation editors with previews, long-running simulation with progress/cancellation, interactive analytics, and report export.
- Extensible enough to embed a high-quality node-graph canvas (the hardest UI widget to build purely in Python).

### Comparison

| Framework | Model / strengths | Limitations for this product | Fit |
|---|---|---|---|
| **NiceGUI** | Python backend-first; built on FastAPI + Vue/Quasar + Tailwind; browser and optional native window; Plotly/ECharts/Matplotlib/AG Grid/CodeMirror elements; async events and background worker helpers; fast Python-level pytest fixtures + Playwright-based browser tests; custom Vue/JS components | Not a pure-Python node-graph editor; complex UI may still need a custom Vue component; browser-first | **Best overall fit** |
| Reflex | Pure Python full-stack compiling to React/Next.js; state model; large component set; wrap React components; good deployment story | Adds Node/Bun frontend toolchain and compiled frontend; heavier local packaging; state/compiler mental model; overkill for a local-first single-user tool; graph editor still needs a React component | Good if product becomes a hosted web/SaaS app |
| Flet | Python -> Flutter controls; web, desktop and mobile targets; packaged native desktop apps; hot reload | Custom node-graph canvas requires drawing/low-level work; smaller web/data-chart component ecosystem; extension path less direct for rich web widgets | Good if native desktop app is the top priority |
| Panel (HoloViz) | Mature analytics stack; 130+ components, Tabulator, Plotly/Matplotlib/ECharts/Bokeh; runs in Jupyter and served apps; testable; custom JS components | Dashboard-centric layout/API; heavier dependency stack (Bokeh/Param ecosystem); weaker for complex stateful app chrome and graph editing | Strong alternative for an analytics dashboard/Jupyter-first UI |
| Solara | Reactive React-like Python components; good Jupyter-to-web story; typed | Smaller ecosystem/community; fewer batteries for complex editors; custom canvas still JS/React component | Niche; better if Jupyter is the primary surface |
| Streamlit | Huge adoption; extremely fast dashboards/prototypes; polished defaults | Script-rerun model and limited layout/state patterns make complex multi-panel editors, undo/redo and long-lived workspaces awkward; custom components require frontend code | Good for demos/prototypes, not the core workbench |
| Dash | Mature Plotly analytics apps; AG Grid; callbacks | Verbose component/callback wiring; dashboard-focused; enterprise polish/design kit is commercial; graph editing needs custom React | Not preferred |
| Gradio | Fast ML demo interfaces | Demo-oriented, not a full application workspace | Not suitable as the main UI |
| Taipy | Python data/BI apps plus built-in scenario/task/pipeline concepts; GUI and orchestration | Heavier vendor-led framework; smaller community; complex model editor/DAG canvas still needs custom frontend work | Interesting for scenario pipelines, not chosen as MVP base |
| FastAPI + React/TypeScript (or HTMX) | Maximum visual control and performance; can use React Flow/Cytoscape directly | Two-language development/maintenance, separate build chain, slower iteration for a small Python team | Keep as future option if UI grows into a team/cloud product; may be used incrementally for isolated components |

### Recommendation: NiceGUI

This recommendation is formally recorded in [ADR-0007](../../docs/adr/0007-ui-architecture.md). Use **NiceGUI** for the web UI MVP (`skrisk.ui`, optional `ui` extra, launched by `skrisk ui`):

1. It is genuinely Python-first while sitting on a solid FastAPI/Vue/Quasar foundation, matching the project's Python-only team and uv packaging.
2. It has native elements for the domain needs: Plotly/ECharts/Matplotlib charts, tables/AG Grid, forms, dialogs, upload, code editor, progress and notifications; async handlers keep the UI responsive.
3. It supports background work (`run.cpu_bound`/`run.io_bound` or a process worker) so simulations with progress/cancellation do not block the event loop, and it ships fast pytest user-simulation fixtures plus browser-based screen tests.
4. It provides a clean escape hatch: a Vue Flow or Cytoscape.js canvas can be embedded as a custom Vue/JS component only for the DAG editor, avoiding a full TypeScript rewrite. This will be validated in a time-boxed spike in `P5-03`; fallback for the MVP is a structured node list/forms plus read-only graph preview.
5. It can run in a browser or optional native window, supports local binding (`127.0.0.1` default), and keeps the local-first/security profile simple.

### Architecture guardrails

- Keep the application **service layer** independent of NiceGUI so CLI, tests and future frontends share open/validate/run/analyze/report behavior.
- Do not put analytics or simulation logic in UI event handlers; use `SimulationResult` analytics APIs and the background worker bridge.
- Add custom frontend code only for components that genuinely benefit (node canvas, complex chart interactions); keep it isolated behind a documented component boundary.
- Re-evaluate only if requirements shift to a public multi-user/cloud workspace; then a FastAPI + React/TS frontend can reuse the same service layer/API.

References: <https://nicegui.io/documentation>, <https://reflex.dev/docs/>, <https://flet.dev/docs/>, <https://panel.holoviz.org/>, <https://solara.dev/>, <https://streamlit.io/>, <https://dash.plotly.com/>, <https://www.taipy.io/>, <https://www.gradio.app/guides/quickstart>
