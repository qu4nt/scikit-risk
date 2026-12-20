# ADR 0005: Documentation and reporting toolchain

## Status

Accepted — 2026-12-19.

Open questions / maintainer confirmations:

- Confirm Zensical theme variant (`modern` vs `classic`) and bilingual layout
  (manual English/Spanish navigation sections vs a future i18n solution).
- Confirm the pinned Quarto CLI version and default PDF engine (Typst proposed
  for lightweight installs, with LaTeX optional).
- Confirm documentation hosting target/URL (`https://qu4nt.github.io/scikit-risk/`
  is currently referenced) and versioning scheme (mike vs release tags).
- Confirm whether computational Quarto tutorials should ever be embedded in the
  docs site or only published as standalone rendered artifacts.

## Context

The repository contains a few Spanish notes under `doc/`, no documentation site
configuration, and a legacy SnakeMD-based reporter that writes Markdown into
the current working directory. The project needs:

- a maintainable, searchable documentation site with Python API reference and
  guides for academic/consulting users;
- a professional report/manuscript pipeline producing HTML, PDF and DOCX from
  simulation results and reproducibility manifests;
- tooling consistent with uv-based development and Python `>=3.11`.

The full tool evaluation and references live in
`.github/plan/tooling-decisions.md`.

## Decision

1. **Python support floor:** the project supports Python `>=3.11` (also the
   minimum required by Zensical). Development is pinned to Python 3.15 via
   `.python-version`; CI tests 3.11–3.15.
2. **Documentation site: Zensical.**
   - Source documentation lives under `docs/` in portable Markdown, including
     `docs/adr/`, guides, tutorials, theory pages with citations and API
     reference generated with `mkdocstrings`/`mkdocstrings-python`.
   - Use native `zensical.toml` (avoid unsupported MkDocs hooks/arbitrary
     plugins), install Zensical and mkdocstrings in the uv `docs` dependency
     group, and pin versions via `uv.lock`.
   - Build with `uv run zensical build --strict` in CI; preview with
     `uv run zensical serve`.
   - Existing Spanish content will be organized in an explicit Spanish section
     rather than relying on unavailable automatic i18n plugins.
   - Because Zensical is 0.1.x beta, pin its version, keep Markdown portable
     (MkDocs-compatible fallback), and use clean builds when troubleshooting.
3. **Generated reports/manuscripts: Quarto.**
   - Quarto renders consulting reports and academic manuscripts to HTML, PDF
     (Typst by default; LaTeX optional) and DOCX from packaged templates
     (`_quarto.yml`, `.qmd`, branding/bibliography assets).
   - The reporting engine consumes a versioned report data bundle produced from
     `Model` + `SimulationResult` + run manifest; default rendering uses
     precomputed results and never re-runs simulations implicitly. An opt-in
     academic executable mode may run in the project uv environment.
   - `skrisk report` invokes the external Quarto CLI (validated/detected with a
     clear error if missing) in an explicit output/staging directory with no
     writes to the current working directory.
   - Rendered Quarto reports may be linked/published as artifacts in the
     Zensical docs, but Quarto is not used to build the documentation site.
4. **Legacy reporting compatibility:** the legacy SnakeMD reporter in
   `skrisk/report.py` is fixed only for compatibility during the 0.x series and
   is superseded by the v2 Quarto reporting stack; new report features go to
   the Quarto pipeline.

## Consequences

Positive:

- Docs site gets docs-first features (API docs via mkdocstrings, search,
  versioning, portable Markdown) while reports use Quarto's computational and
  scholarly strengths.
- Both docs and report tooling are reproducible via the uv lockfile/environment
  and existing CI patterns.
- Separation prevents report build/execution complexity from leaking into the
  docs build.

Negative / trade-offs:

- Two publishing toolchains to maintain and document; Quarto CLI is an external
  binary dependency for report tests/releases.
- Zensical is beta and lacks arbitrary MkDocs hooks; some custom plugin needs
  may require native alternatives or waiting for upstream support.

## Alternatives considered

- **Quarto for the project documentation site as well:** strong computational
  authoring but external CLI dependency, no native Python API-reference/cross-
  reference integration like mkdocstrings, and docs-site ergonomics are less
  targeted than Zensical.
- **Zensical/MkDocs for reports:** cannot naturally produce polished DOCX/PDF
  manuscripts with citations/cross-references and executable reproducibility
  appendices.
- **Keep SnakeMD reporting as primary:** current API mismatch/maintenance and
  limited multi-format/branding/reproducibility support; rejected for v2.
- **Sphinx/other docs stack:** viable, but Zensical is modern, Markdown-first,
  Python-packaged via uv and aligns with the selected Material-style theme.

## References

- `.github/plan/tooling-decisions.md`
- Roadmap plan items P0-07, P4-01 to P4-07, P6-02.
- Zensical docs (<https://zensical.org/docs/>), Quarto docs
  (<https://quarto.org/docs/websites/>, <https://quarto.org/docs/computations/python.html>).
