# scikit-risk GitHub roadmap kit

This directory turns the project roadmap into GitHub-ready **labels**, **milestones** and **issues**, plus an idempotent importer. It was generated from an analysis of the current repository and incorporates these decisions:

- **uv** as the single Python environment/lock/build tool.
- **Zensical** for the project documentation site (Markdown + `mkdocstrings`, built with uv).
- **Quarto** for generated consulting/academic reports and manuscripts — not as the docs site generator.
- **NiceGUI** as the Python-first framework for the local-first web UI, with an escape hatch for a custom Vue graph canvas.

The full reasoning and references are in [`tooling-decisions.md`](tooling-decisions.md). Existing open issues and their triage are in [`existing-issues.md`](existing-issues.md).

## Contents

| File | Purpose |
|---|---|
| `plan.json` | Source of truth: labels, milestones and issue metadata (including `depends_on` and `existing_issue` mappings). |
| `issues/<ID>.md` | Markdown body of each issue. |
| `import_to_github.py` | Idempotent importer using the authenticated `gh` CLI (standard library only). |
| `tooling-decisions.md` | Analysis/recommendation for uv, Zensical vs Quarto, and the GUI framework. |
| `existing-issues.md` | Recommended actions (modify/close/leave) for current open issues and the legacy milestone. |

## Plan at a glance

80 issues across 10 milestones:

| Milestone | Issues | Outcome |
|---|---:|---|
| `v0.2.0: Foundation & quality baseline` | 7 | uv packaging/lock, CI, bug fixes, ADRs and Zensical docs skeleton. |
| `v0.3.0: Simulation core v2` | 11 | Trustworthy `Model` engine, deterministic RNG, distributions, correlations, safe formulas, examples. |
| `v0.4.0: Risk analytics & statistical rigor` | 11 | Uncertainty diagnostics, risk metrics, sensitivity/Sobol, plots, scenarios, backtesting, reference examples. |
| `v0.5.0: Model format, API & CLI` | 7 | Versioned YAML/JSON Schema, hashing, manifests/replay, stable API, CLI and data I/O. |
| `v0.6.0: Reporting, docs & academic dissemination` | 7 | Quarto HTML/PDF/DOCX reports, branding, reproducibility bundles, expanded Zensical docs, academic templates. |
| `v0.7.0: Web UI MVP` | 6 | NiceGUI local-first workspace, model editor, distribution/correlation editors, run dashboard, report export. |
| `v0.8.0: Educational examples & DAG visualization` | 11 | Progressive flagship tutorial, shared model DAG renderer, CLI/report DAG visualization and Workbench parity chapter. |
| `v0.9.0: Complete example suite & 1.0 verification` | 8 | Companion capstone tutorials, distribution/extension labs, feature matrix, acceptance runner and pre-1.0 verification campaign. |
| `v1.0.0: Validation, ecosystem & release` | 8 | Plugins, validation/benchmarks, security, automated releases, pilots, publication and API freeze. |
| `Future: post-1.0 backlog` | 4 | Stochastic optimization, spreadsheet companion, cloud collaboration, time-indexed/domain modules. |

All 8 currently open issues in the repository are mapped to plan issues and updated in place rather than duplicated. No existing issue needs to be deleted.

## How to upload to GitHub

Prerequisites: an authenticated GitHub CLI (`gh auth status`) with permission to manage issues and milestones in `qu4nt/scikit-risk`.

```bash
# 1. Preview what will be created/updated (no API calls)
python .github/plan/import_to_github.py

# 2. Apply to the repository (auto-detects qu4nt/scikit-risk from git origin)
python .github/plan/import_to_github.py --apply

# Or specify the repository explicitly
python .github/plan/import_to_github.py --apply --repo qu4nt/scikit-risk
```

What `--apply` does:

1. Creates/updates the 26 plan labels (`area:*`, `type:*`, `priority:*`, `size:*`, and the standard `good first issue`/`help wanted` labels).
2. Creates/updates all 10 plan milestones, including the pre-1.0 educational examples and DAG visualization milestones (no due dates are set).
3. Creates/updates all 80 plan issues and preserves mapped existing issues (`#1 #2 #3 #4 #5 #6 #23 #25`) with their current title, body, labels and milestone.
4. Adds a hidden marker `<!-- skrisk-plan-id: ... -->` to every managed issue so re-running is safe.

Useful options:

- `--skip-existing-issues`: leave mapped existing issues untouched and skip those plan entries (their markers are not added); new plan issues are still created.
- `--plan-file PATH`: use a different plan file.

After applying, follow [`existing-issues.md`](existing-issues.md) to close the obsolete `Sprint 2` milestone and verify the mapping.

## Editing and re-importing

- Edit issue content in `issues/<ID>.md` and/or metadata in `plan.json`, then re-run `--apply`: existing managed issues are found by their hidden marker and updated, while labels are replaced with the plan's label list.
- Milestones are matched by exact title; renaming a milestone title in `plan.json` creates a new milestone rather than renaming the old one.
- `depends_on` values are plan IDs (e.g. `P1-03`); they are printed in each issue footer. After import you can see the actual issue numbers in the importer output.
- Keep IDs stable; they are referenced by other issues and by this kit.
