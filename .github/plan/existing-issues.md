# Triage of existing GitHub issues

Repository: `qu4nt/scikit-risk` (reviewed December 2026).

## Summary

- Open issues at review time: **8** (`#1 #2 #3 #4 #5 #6 #23 #25`).
- Open milestone: **`Sprint 2`** (number `1`, due 2022-06-24; 7 open issues, 1 closed issue).
- **Recommendation:** do **not** delete any open issue. Preserve discussion/history by rewriting the existing issues in place and moving them to version-based milestones. The importer (`import_to_github.py --apply`) performs every modification below automatically.
- After the plan is applied, **close** the obsolete `Sprint 2` milestone (do not delete it). All mapped issues will have been reassigned.

## Per-issue recommendations

All 8 open issues remain relevant but their titles/bodies are outdated or too broad. Each plan entry listed below uses `existing_issue` in `plan.json`, so the importer **updates the existing issue** instead of creating a duplicate.

| Issue | Current title | Action | New plan ID / title | New milestone | New labels | Notes |
|---|---|---|---|---|---|---|
| #1 | Desplegar gráficos individuales | **Modify in place** | `P2-05`: Implement result visualization API and headless plot export | v0.4.0 | area:analytics, type:feature, priority:p1, size:M | Expand from "plot nodes" to a tested plotting API (histogram, CDF, exceedance, tornado, discrete), explicit output paths, no global style state. |
| #2 | Implementar validaciones y tipos de error | **Modify in place** | `P1-02`: Implement model validation and a clear exception hierarchy | v0.3.0 | area:core, type:feature, priority:p0, size:M | Make concrete: `SkriskError` hierarchy, `Model.validate()`, node-level actionable errors, tests. |
| #3 | Implementar cálculos de estadísticas descriptivas... | **Modify in place** | `P2-01`: Implement summary statistics with Monte Carlo uncertainty and convergence diagnostics | v0.4.0 | area:analytics, type:feature, priority:p0, size:M | Narrow/upgrade scope to structured summaries + MC standard errors/CIs/convergence; Rich/Jupyter display is handled by CLI/UI issues. |
| #4 | Desarrollar el Ejemplo 16.6 INVESTING FOR RETIREMENT p 804 | **Modify in place** | `P2-09`: Implement reference example: Investing for Retirement (textbook §16.6) | v0.4.0 | area:examples, type:task, priority:p2, size:M, good first issue, help wanted | Add full source citation, v2 API implementation, deterministic test; blocked until core v2/analytics land (keep `good first issue` for later). |
| #5 | Desarrollar el Ejemplo 16.9 SELLING CONDOS AT BLACKSTONE DEVELOPMENT p 817 | **Modify in place** | `P2-10`: Implement reference example: Selling Condos at Blackstone Development (textbook §16.9) | v0.4.0 | area:examples, type:task, priority:p2, size:M, good first issue, help wanted | Same treatment as #4: citation, assumptions, headless test, gallery entry. |
| #6 | Desarrollar el Ejemplo 16.11 MARCH MADNESS p 826 | **Modify in place** | `P2-11`: Implement reference example: March Madness (textbook §16.11) | v0.4.0 | area:examples, type:task, priority:p2, size:M, good first issue, help wanted | Same treatment as #4: citation, assumptions, headless test, gallery entry. |
| #23 | Set and config mkdocs | **Modify in place** | `P0-07`: Set up Zensical documentation site skeleton and strict build | v0.2.0 | area:docs, type:task, priority:p1, size:S, good first issue | Tooling decision changed from MkDocs to **Zensical** (still uses `mkdocstrings`); add `zensical.toml`, uv docs group, strict build in CI. |
| #25 | Primera versión API | **Modify in place** | `P3-04`: Stabilize public Python API and RiskProject compatibility shim | v0.5.0 | area:core, area:model-io, type:feature, priority:p1, size:M | Replace vague "first API" with concrete export surface, typing/docs, deprecation shim and migration guide; engine API itself is delivered in v0.3.0 (P1-01). |

### Note on #4/#5/#6 citations

Each existing issue gives a textbook section/page but not the book citation. The plan bodies require recording the **full source citation** when implementing these examples.

### Closed issues — no action

Previously closed issues `#7` (installable package), `#9` (docstrings style), `#14` (install error) and `#19` (reuse functions in operation nodes) stay closed. New plan issues cover remaining gaps (packaging in `P0-01`, API docs in `P3-04`/`P4-05`, operation registry/DSL in `P1-09`); do not reopen them.

## Legacy milestone: close after applying the plan

`Sprint 2` is from 2022, mixes unrelated items and is superseded by the version milestones (`v0.2.0` … `v1.0.0`). Recommended action: **close the milestone, not delete it** (deleting removes its association with historical issues and provides no benefit).

After applying `import_to_github.py --apply`:

```bash
# Verify no open issues remain assigned to the legacy milestone
gh issue list --repo qu4nt/scikit-risk --state open --milestone "Sprint 2"

# Close milestone number 1 (keep it for history)
gh api --method PATCH repos/qu4nt/scikit-risk/milestones/1 -f state=closed
```

## Why modify instead of delete/recreate

- Existing issue numbers are linked from commits/PRs/notifications; updating in place preserves context and avoids broken references.
- The importer replaces title, body, labels and milestone and adds a marker, so the backlog is clean without losing the original issue identity.
- If you prefer a completely fresh backlog, close old issues with a pointer to the new ones rather than deleting them — never delete open issues just to "clean up".

## Optional repository metadata follow-ups

Not part of the issue import, but worth doing alongside P0-02:

- Confirm the GitHub license detection (BSD-3-Clause) after adding `LICENSE`.
- Add repository topics (e.g. `monte-carlo`, `risk-analysis`, `simulation`, `python`).
- Consider disabling the Telegram workflow as a required check; it is informational only.
