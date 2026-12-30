# Contributing to the documentation

The documentation site is built with **Zensical** and published with GitHub Pages. Quarto is reserved for generated reports; the Zensical build never executes Quarto or simulation code.

## Local workflow

Install the locked docs dependency group and start a live preview from the repository root:

```
uv sync --locked --group docs
uv run zensical serve
```

Zensical prints the local URL (normally `http://127.0.0.1:8000/`); the site is served with the configured `site_url` base path. Use `--open` to open the browser automatically, or bind another address with `--dev-addr`:

```
uv run zensical serve --open
uv run zensical serve --dev-addr 127.0.0.1:8100
```

Run the same strict build used by CI before opening a pull request:

```
uv run zensical build --strict
```

`--strict` turns warnings into errors. The generated HTML is written to `site/` (configured by `site_dir` in `zensical.toml`) and is ignored by git.

## Documentation organization (Diátaxis)

| Section | Purpose | Location |
| --- | --- | --- |
| **Tutorials** | Guided lessons for new users: progressive flagship course, focused topic tutorials and tutorial verification docs. | `docs/tutorials/` |
| **How-to guides** | Goal-oriented recipes: fitting, reports, reproducibility and RiskProject migration, plus detailed subsystem guides. | `docs/how-to/`, `docs/guides/` |
| **Theory and methods** | Formulas, assumptions, limitations and references for Monte Carlo, RNG streams, copulas, VaR/CVaR, Sobol and convergence. | `docs/theory/` |
| **API Reference** | Source-docstring reference rendered with `mkdocstrings`. | `docs/api.md` |
| **Examples** | Runnable reference models, published pre-rendered Quarto reports, previews and source bundles. | `docs/examples.md`, `docs/es/ejemplos.md` |
| **Architecture** | ADRs and design decisions. | `docs/adr/` |
| **Español** | Explicit Spanish navigation; English remains the primary documentation language. | `docs/es/` |

Do not add automatic translation plugins or unsupported MkDocs plugins. Keep Markdown portable and add new pages to `nav` in `zensical.toml` explicitly.

## Educational tutorial contributions

New tutorial chapters must follow the [tutorial authoring guide](<https://qu4nt.github.io/scikit-risk/dev/tutorials/authoring-guide.html>): explain the problem and theory before code, build the model node by node, provide Python/YAML/Workbench paths, include DAG/screenshot conventions and finish with a tested checkpoint and chapter checklist. The [capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>) and [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) must stay current when public APIs, CLI commands, Workbench controls or tutorial coverage change.

Tutorial docs tests check navigation, required outline sections, capability matrix coverage of every public API/CLI/UI feature and explicit hybrid dispositions. The acceptance suite in `tests/tutorials/` executes every flagship and appendix checkpoint, verifies Python/YAML parity, DAG snapshots and `--diff-from` assets, CLI examples, report/DAG output and tutorial docs lint (code-fence syntax, links, images/alt text, chapter checklist markers, expected checkpoint files and stale asset/checkpoint references). Run it locally with:

```
uv run pytest tests/tutorials
```

Optional extras are explicit. Local runs skip a missing optional tool with install guidance; CI sets the matching `SKRISK_REQUIRE_*` gate so a missing required tool fails clearly. The gates are `SKRISK_REQUIRE_PLOT`, `SKRISK_REQUIRE_EXCEL`, `SKRISK_REQUIRE_PARQUET`, `SKRISK_REQUIRE_EXECUTE`, `SKRISK_REQUIRE_QUARTO`, `SKRISK_REQUIRE_TYPST` and `SKRISK_REQUIRE_UI`. Dedicated CI paths cover the base/plot/UI/CLI tutorial profiles, the Quarto/Typst `report` job (including `tests/tutorials/test_tutorial_reporting.py` and DAG/artifact checks), Workbench user and browser E2E tutorial flows (`tests/ui/test_ui_tutorial_walkthrough.py` and `tests/e2e/test_riverbend_tutorial_e2e.py`) and the optional extras matrix (`tests/tutorials/test_optional_extras.py`).

## Search, offline use and `llms.txt`

`zensical.toml` enables:

- **Site search** (`[project.plugins.search]`), including highlighted results;
- **Offline search** (`[project.plugins.offline]`), so downloading/building the `site/` directory allows search to work from `file://` without a server. Instant navigation is disabled because browsers restrict `fetch` from local files; external online links and CDN math rendering still require network access;
- **LLM-readable text** (`[project.plugins.llmstxt]`), producing `site/llms.txt` and `site/llms-full.txt` from the documented sections;
- **MathJax / Arithmatex** for the LaTeX formulas on the theory pages, with a local loader at `docs/javascripts/mathjax.js`.

## Reference report artifacts

The example gallery publishes pre-rendered reference reports under `docs/assets/reports/` (Miller HTML/PDF, camera warranty PDF, retirement PDF, selling-condos PDF and March Madness PDF), together with preview images, source clones under `examples/reports/<slug>/`, Quarto source bundles under `examples/reports/<slug>/quarto-source/`, report data contracts/manifests and per-report `reference-metadata.json` checksums/citations. The documentation build consumes only these committed artifacts and never executes Quarto or simulation code.

Regenerate them from the repository root with:

```
# All reference reports + docs downloads + previews + catalog
uv run python scripts/generate_reference_reports.py --write

# Selected report(s) only
uv run python scripts/generate_reference_reports.py --write --only miller,camera-warranty

# CI drift check (regenerates in a temporary directory; no repo writes)
uv run python scripts/generate_reference_reports.py --check

# List reports/slugs
uv run python scripts/generate_reference_reports.py --list
```

The script fixes seed, `nsim` and the reference timestamps (`2026-12-23T00:00:00Z`), renders all configured formats, copies docs downloads/previews, writes `examples/reports/index.json`, and records SHA-256 checksums in `reference-metadata.json`. `--check` compares deterministic report content (metadata, model hash, tables, layout, figures, bibliography) with floating-point tolerance and normalized Quarto source sections (ignoring environment-specific platform/package metadata and platform-sensitive result checksum hashes while preserving checksum structure), and verifies committed artifact/docs-asset/preview checksums, bundled source copies, catalog entries and Quarto source presence; `--check --strict-bytes` additionally requires byte-identical rendered files in a pinned environment. CI runs `--check` in the Quarto/Typst report job so stale artifacts cannot silently drift.

Requirements: Quarto ≥ 1.6 and Typst for PDF rendering. Refreshing preview images uses `pdftoppm` from Poppler when available and otherwise falls back to the first report figure. `--check` does not require Poppler. The English and Spanish gallery pages (`docs/examples.md` and `docs/es/ejemplos.md`) link to the same committed downloads, previews, source bundles and citations.

The sample academic manuscript is generated separately with `examples/manuscripts/generate_miller_manuscript.py --output-dir examples/manuscripts/miller --seed 42 --nsim 2000 --formats html,pdf,docx`; its downloadable copies live under `docs/assets/manuscripts/`. Live executable manuscript tests in CI require the optional `execute` extra (`uv sync --extra execute`), while default report rendering never executes code or requires Jupyter.

## Local UI workbench

The optional NiceGUI workbench lives in `skrisk/ui/` and depends on the `ui` extra (`uv sync --extra ui`). UI handlers must call `skrisk.services` (`ApplicationService`, `open_model_file`, `validate_model_path`, `run_model_file`, `summarize_result`, `run_export`) rather than duplicating simulation, analytics or path-policy logic. Workspace path validation rejects traversal, URLs, paths escaping the workspace root/symlinks and unexpected suffixes in the service layer. The server binds to `127.0.0.1` by default; non-loopback binding requires `--allow-remote` and a warning.

Run the UI-independent service tests and NiceGUI fixture shell tests with:

```
uv run pytest tests/unit/test_ui_services.py
uv sync --extra ui
uv run pytest tests/ui
```

The CI `ui` job installs the `ui` extra and runs both suites. Base installs and the default CLI/reporting workflows remain independent of NiceGUI.

## Versioned deployment

`.github/workflows/docs.yml` builds the site and deploys the generated artifact through the official GitHub Pages actions (`configure-pages`, `upload-pages-artifact`, `deploy-pages`). The workflow keeps a versioned store in the `docs-versions` branch using the Zensical-compatible `mike` fork:

- pushes to `main` build version `dev` with the `latest` alias and update the root redirect;
- release tags matching `v*` build a version directory (`vX.Y.Z` without the leading `v`) with the `stable` alias;
- all versions, aliases, `versions.json` and the version selector menu are published as one Pages artifact, so the site stays on the repository's GitHub Actions Pages source.

One-time repository setup for release deployments:

1. Ensure **Settings → Pages → Build and deployment → Source** is **GitHub Actions**.
2. Allow release tags to enter the protected `github-pages` environment: **Settings → Environments → github-pages → Deployment branches and tags → add tag rule `v*`** (or use the API):

```
gh api -X POST \
  repos/qu4nt/scikit-risk/environments/github-pages/deployment-branch-policies \
  -f name='v*' -f type=tag
```

1. Trigger the workflow from `main` or push a `v*` tag:

```
gh workflow run docs.yml --ref main
gh run list --workflow=docs.yml
```

The version selector lists `latest`/`dev`, `stable` and released version directories. Pages are served under `/latest/` (main development), `/stable/` (release alias) and `/vX.Y.Z/`; the site root redirects to the configured default through `versions.json`. To reproduce a release build locally with the mike fork installed, set `MIKE_DOCS_VERSION`:

```
MIKE_DOCS_VERSION=dev uv run zensical build --strict
```

## Documentation checks in CI

The `docs` job in `.github/workflows/ci.yml` runs:

```
uv sync --locked --group docs
uv run zensical build --strict
```

The deployment workflow repeats the strict build before uploading `site/`. Broken internal links, invalid plugin configuration, missing nav files and warnings fail the build. The `test`/tutorial CI jobs additionally run the tutorial docs lint in `tests/tutorials/test_docs_contract.py`, which checks fenced code-block syntax, relative and GitHub links, image alt text, chapter checklist markers, expected checkpoint files and stale DAG/screenshot/asset references. The main CI workflow also triggers on published releases so the tutorial checkpoint, report/DAG, Workbench user/E2E and optional-extras jobs run for release validation as well as pull requests.
