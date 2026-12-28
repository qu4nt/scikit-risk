# Tutorial authoring guide and chapter checklist

This guide is the authoring contract for the progressive scikit-risk
curriculum. It keeps the flagship tutorial, companion capstones and appendices
consistent, teachable and testable.

The style is inspired by the official Django tutorial and Django Girls:

- start from a concrete problem a reader can care about;
- introduce one concept at a time, just before it is needed;
- explain why a model or node exists before showing how to build it;
- keep the reader building, running and checking their work at every step;
- provide complete checkpoints for comparison, not unexplained files to copy.

## Audience and voice

- **Primary audience:** analysts, students, researchers and consultants who
  know basic spreadsheets or Python but may have no prior Monte Carlo or
  probability-modeling experience. State prerequisites at the start of each
  tutorial and name optional prerequisites explicitly.
- Use second person, direct present tense and short paragraphs: "You will add
  a demand node…", "Run the model and compare…".
- Define every term on first use (for example *random variable*,
  *distribution*, *VaR*, *dependent variable*, *row-wise node*) and link to the
  theory page for the full treatment.
- Prefer concrete numbers, units and business meaning over abstractions. Avoid
  unexplained abbreviations, assertoric slogans and "simply/just" language.
- Do not hide important code in a complete-file download. The narrative must
  explain the decisions that lead to the code and the graphical steps.

## Tutorial types

| Type | Purpose | Where it lives |
| --- | --- | --- |
| **Flagship progressive tutorial** | Build one realistic model from a problem statement through reporting and reproducibility in small chapters. | `docs/tutorials/coffee-cart/` |
| **Companion capstones** | Shorter complete studies of distinct domains/features using the same chapter pattern. | `docs/tutorials/miller-bidding/`, `camera-warranty/`, `retirement-planning/` (planned) |
| **Topic tutorials** | Focused introductions to existing features; remain useful as reference lessons. | `docs/tutorials/*.md` |
| **Appendices and labs** | Distribution zoo, expression/operation reference, extensions, CLI cookbook, migration lab. | [`docs/tutorials/appendices/`](appendices/index.md) (or `docs/tutorials/coffee-cart/` appendices) |
| **Verification docs** | Feature matrix, Workbench parity audit, acceptance runner and manual checklists. | `docs/tutorials/verification/` |

## Chapter template

Every tutorial chapter should use this order. Omit a section only when it truly
does not apply, and say why in the chapter.

1. **Problem / question** — the decision or modeling question for this step,
   why it matters and what the reader will have built by the end.
2. **Learning goals** — a short bullet list of 3–6 measurable outcomes.
3. **Theory in context** — notation, assumptions, equations, intuition,
   limitations and a link to the deeper `docs/theory/` page. Define symbols
   before using them and connect them to model node names.
4. **Node-by-node model change** — what changes in the DAG, why the node is
   needed, its inputs/outputs, units, distribution or formula/operation
   semantics, validation rules and a **before/after DAG view**.
5. **Python path** — incremental code for the change, with each new call or
   parameter explained. Use the public `skrisk` API, not private modules.
6. **CLI/YAML path** — the portable YAML fragment and the relevant `skrisk`
   command(s). Show how the YAML checkpoint can be validated and run.
7. **Workbench path** — exact pages, labels/controls, validation feedback,
   save/reload steps and expected state. Mark hybrid steps explicitly when the
   Workbench can run/inspect a feature but authoring requires Python/YAML.
8. **Run and interpret** — a small command or Python call plus the important
   output/table/chart. Explain what changed from the previous checkpoint and
   how to read the result. Include a Pitfall or "What could go wrong" note
   where appropriate.
9. **Checkpoint** — links to the standalone Python and (when portable) YAML
   checkpoint files, expected invariants/checksums or tolerances, and exact
   verification commands. Remind readers to compare their work rather than
   paste blindly.
10. **Common pitfalls and troubleshooting** — error messages they may see,
    invalid inputs, subtle interpretation mistakes and recovery steps.
11. **Exercises and going deeper** — one or two small experiments, a concept
    check and links to theory, API reference, how-to guides and capstones.

Recommended top-level section names for chapters:

- `## What you will build`
- `## Theory in context`
- `## Change the model, node by node`
- `## Build it in Python`
- `## Build it from YAML and the CLI`
- `## Build it in the Workbench`
- `## Run it and interpret the result`
- `## Checkpoint`
- `## Common pitfalls`
- `## Exercises and further reading`

## Code snippet conventions

- Target Python 3.11+ and the v2 `Model` API. Import public objects from
  `skrisk`; do not teach implementation modules.
- Keep snippets focused and executable in context. If a snippet is a fragment,
  say so and link to the complete checkpoint file for the chapter.
- Use fenced blocks with the correct language (`python`, `bash`, `yaml`,
  `text`, `json`). Do not put commands or output in Python code blocks.
- Prefer readable node names in `snake_case`; use matching names in code,
  YAML, equations (as `code` or math symbols) and DAG diagrams.
- Record `seed` and `nsim` explicitly for reproducible examples. Teaching
  checkpoints should use the shared seed `42` and fast `nsim` values
  (`1_000`–`2_000`) unless a chapter explains why a larger count is required.
- Use `description=` and model metadata (`title`, `description`, `assumptions`,
  `units`, `citations`) so reports and manifests explain themselves.
- Do not write files to the current working directory implicitly. Use explicit
  workspace-relative or temporary output paths and state where files are
  written.
- Show the expected error text for validation examples and point to the
  validation panel/CLI message the reader should see.
- Keep code lines reasonably short and avoid `print` output dumps; summarize
  the result and show only the rows/values that teach the point.

## Checkpoint conventions

Checkpoint files live under:

```text
examples/tutorials/<tutorial-slug>/
  data/                         # small synthetic or clearly cited datasets
  checkpoints/
    step-01-slug.py
    step-01-slug.yaml
    step-02-slug.py
    step-02-slug.yaml
  README.md
```

- Name checkpoints by two-digit chapter number plus a short slug:
  `step-02-distributions.py`, `step-02-distributions.yaml`.
- Each checkpoint is standalone and should rebuild the same model state as the
  chapter; it must not depend on files from earlier checkpoints or on the
  current working directory.
- Python and portable YAML checkpoints must validate and produce the same
  model graph and deterministic result for the same settings. If a node uses a
  custom Python callable/distribution that cannot round-trip through YAML,
  say so explicitly and keep the YAML checkpoint as a documented hybrid or
  omit it for that lab chapter.
- Prefer deterministic assertions/invariants and results documented in the
  chapter. When exact checksums depend on a platform or package version,
  document the tested environment and compare stable values/checksums
  according to the repository's reference-artifact policy.
- Checkpoint scripts must leave the repository clean unless an explicit
  output directory is given. Tests will run them in temporary directories.
- In the chapter, link to both checkpoint files near the end and include a
  "compare your work" note; never make the checkpoint the first code a reader
  sees.

## DAG diagram conventions

The shared model-DAG representation is delivered by the DAG visualization
issues before tutorial diagram assets are finalized. Authoring rules:

- Every model-building chapter must include a DAG view showing the full model
  at that step and, where practical, a diff/highlight view showing the nodes
  and edges added or changed since the previous step.
- Generate diagrams from checkpoint models with the shared CLI
  (`skrisk graph ...`), not by hand-editing SVG/PNG or drawing a separate
  picture. For example:
  `uv run skrisk graph checkpoints/step-02.yaml --format svg --output docs/assets/tutorials/<tutorial-slug>/dag-step-02.svg`
  and
  `uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml --compact --output docs/assets/tutorials/<tutorial-slug>/dag-step-02-diff.svg`.
  Store generated assets under `docs/assets/tutorials/<tutorial-slug>/` with
  names such as `dag-step-02.svg` and `dag-step-02-diff.svg`. Use
  `--no-params`, `--theme`, `--json` or Mermaid output when a chapter needs a
  compact variant or machine-readable checkpoint summary. The helper
  `uv run python scripts/generate_tutorial_dags.py` auto-discovers flagship
  checkpoint YAML files, generates SVG/Mermaid/text plus `-diff` assets, and
  supports `--check` for stale-asset CI verification.
- Prefer SVG for documentation and reports; use PNG only as a raster fallback
  where required. Keep a Mermaid or terminal-text alternative when it helps
  readers inspect the graph in plain text.
- Show node type, node name, key parameter/formula/operation summary, rowwise
  badges, outputs and validation status. Include a legend or caption that
  explains shapes/colors without relying on color alone.
- Use accessible Markdown images with descriptive alt text and captions, for
  example:
  `![Model DAG after adding demand, capacity and lost sales](...)`.
- Diagrams must match the Workbench preview/node vocabulary and the final
  report DAG. If the graph is too large, show a focused subgraph and link to
  the full DAG asset.

## Screenshot conventions

- Use real screenshots of the current NiceGUI Workbench (or a deterministic
  browser test capture). Do not hand-draw controls that do not exist.
- Capture at a wide, readable light-theme viewport (1280×760 or larger),
  cropped to the relevant page/section, with no personal paths, secrets or
  unrelated data.
- File names: `docs/assets/tutorials/<tutorial-slug>/workbench-<page>-<step>.png`
  (or `.webp` only if the repository adopts it consistently).
- Every screenshot needs meaningful alt text and a caption stating what the
  reader should notice. Do not use screenshots as a substitute for the
  click-by-click narration.
- Update screenshots when labels/layout change; docs tests will check that
  referenced assets exist and have alt text.

## Equation and notation conventions

- MathJax/Arithmatex is enabled in Zensical. Use `$...$` for inline math and
  `$$ ... $$` for display equations. Render and check formulas in the local
  docs site.
- Introduce symbols in prose or a compact notation table before displaying
  equations; keep node names in `code` and mathematical variables in math
  notation (for example, node `monthly_profit` and symbol $P$).
- State assumptions, domains, units and the meaning of each term. Connect
  formulas to the theory page and identify when an approximation or assumption
  can fail.
- Avoid unexplained Unicode math in place of LaTeX; keep formulas readable in
  plain text where a code block is more natural.

## Callout conventions

Use Zensical/MkDocs admonitions sparingly and consistently:

- `!!! note "Theory"` — a definition, derivation note or important assumption.
- `!!! tip "Try it"` — a quick verification or exercise.
- `!!! example "Checkpoint"` — expected state/results and verification command.
- `!!! warning "Pitfall"` — a likely mistake, misleading interpretation or
  caveat (correlation/Sobol, tails, calibration, path confinement).
- `!!! danger "Security"` — local-first boundary, untrusted data, executable
  report or path escape warnings.
- `!!! info "Workbench path"` — when the GUI differs from the Python/CLI path
  or requires a hybrid reload.

Do not use color alone to convey state; include explicit text in prose and
admonition titles.

## Accessibility and link conventions

- Use one `#` title and a logical heading hierarchy. Do not skip heading levels.
- Give links descriptive text instead of "click here"; use relative links to
  docs pages and absolute links only for external references.
- Always include alt text for images and a language tag for code blocks.
- Write tables with headers and avoid tables as page-layout devices.
- Check keyboard/screen-reader instructions in the Workbench chapter and keep
  screenshots/DAG labels legible at zoom.

## Optional extras and environment conventions

| Capability | Install command | Notes |
| --- | --- | --- |
| Core tutorials | `uv sync --locked` | Base install; deterministic checkpoints, CLI/YAML, risk, scenarios, reports requiring no optional plots/UI. |
| Headless charts | `uv sync --locked --extra plot` | Matplotlib/Seaborn visualization examples. |
| Workbench | `uv sync --locked --extra ui` | NiceGUI Workbench and user fixture tests. |
| Reports | `uv sync --locked --extra report` + Quarto/Typst CLI | HTML/PDF/DOCX examples; missing Quarto/Typst is an actionable error. |
| Academic executable mode | `uv sync --locked --extra report --extra execute` | Requires Jupyter kernel; opt-in `--execute` only. |
| Excel/Parquet data | `uv sync --locked --extra excel --extra parquet` | Optional data formats; skip or document clearly. |
| Browser E2E | `uv sync --locked --extra ui --extra e2e` | Requires Chrome/Chromium; CI `e2e` job supplies browser and Quarto/Typst. |

State optional extras next to the chapter where they first appear. Never make
the docs build require optional tools or network access; tutorial artifacts
consumed by docs are committed/generated ahead of time.

## Chapter checklist

Before considering a chapter complete:

- [ ] The problem statement and learning goals are clear at the top.
- [ ] Theory is explained in context with notation, assumptions, limitations
      and links to `docs/theory/`.
- [ ] Every new node/parameter has a purpose, inputs/outputs, units and
      validation explanation.
- [ ] The change is shown in the DAG (full graph plus diff/highlight view).
- [ ] Python code is incremental, public-API-only and explained line by line.
- [ ] Portable YAML/CLI commands are shown where applicable, with exit/output
      behavior.
- [ ] Workbench instructions use real labels/controls; hybrid steps are
      explicit and link to the parity audit.
- [ ] Expected output/interpretation and a "what changed" explanation are
      included.
- [ ] The checkpoint `.py`/`.yaml` files exist, are standalone, deterministic
      and leave no files outside explicit outputs.
- [ ] Pitfalls/troubleshooting and one or two exercises are included.
- [ ] Images have alt text; code fences have languages; links and formulas
      render under `zensical build --strict`.
- [ ] The chapter is added to `zensical.toml` nav and tutorial index, and
      docs/tutorial tests cover its assets and claims.
- [ ] Optional extras/tool requirements are stated and CI paths are recorded.

### Optional extras in tests and CI

The tutorial suite keeps optional-tool skips explicit. By default a missing
optional package or external CLI skips with the exact install command and the
environment variable that makes it a hard failure. CI sets the matching gate
variable to `1` in the dedicated job so a missing required extra cannot pass:

| Capability | Install command | Required-test gate | CI path |
| --- | --- | --- | --- |
| Base/CLI checkpoints | `uv sync --locked` | base suite | `tests/tutorials` base profile and `test` matrix |
| Plot extra | `uv sync --locked --extra plot` | `SKRISK_REQUIRE_PLOT=1` | tutorials plot profile |
| Excel extra | `uv sync --locked --extra excel` | `SKRISK_REQUIRE_EXCEL=1` | optional-extras matrix |
| Parquet extra | `uv sync --locked --extra parquet` | `SKRISK_REQUIRE_PARQUET=1` | optional-extras matrix |
| Execute extra | `uv sync --locked --extra report --extra execute` | `SKRISK_REQUIRE_EXECUTE=1` | optional-extras matrix and report job |
| Reports | Quarto/Typst plus `--extra report` | `SKRISK_REQUIRE_QUARTO=1`, `SKRISK_REQUIRE_TYPST=1` | report job (`tests/tutorials/test_tutorial_reporting.py`) |
| Workbench UI | `uv sync --locked --extra ui` | `SKRISK_REQUIRE_UI=1` | `tests/ui/test_ui_tutorial_walkthrough.py` and `tests/e2e/test_riverbend_tutorial_e2e.py` |

The report job also runs `tests/tutorials/test_tutorial_reporting.py`,
`scripts/generate_tutorial_dags.py --check` and
`scripts/generate_tutorial_artifacts.py --check` with Quarto, Typst and the
`execute` extra installed.

## Documentation test plan and acceptance suite

The tutorial acceptance suite lives in `tests/tutorials/` and executes the
contract end to end. Run the one-command local verification from the repository
root after syncing the development dependencies:

```bash
uv sync --locked --group dev
uv run pytest tests/tutorials
```

Optional extras are installed on demand (see the table above). For example:

```bash
uv sync --locked --extra plot --extra excel --extra parquet --extra execute --extra report --extra ui
SKRISK_REQUIRE_PLOT=1 SKRISK_REQUIRE_EXCEL=1 SKRISK_REQUIRE_PARQUET=1 SKRISK_REQUIRE_EXECUTE=1 SKRISK_REQUIRE_QUARTO=1 SKRISK_REQUIRE_TYPST=1 SKRISK_REQUIRE_UI=1 uv run pytest tests/tutorials
```

The suite verifies:
1. Every flagship Python checkpoint and portable YAML checkpoint is valid,
   deterministic and matches its documented invariants/checksum behavior, and
   every appendix lab checkpoint runs in temporary working directories.
2. DAG snapshots (SVG, Mermaid and terminal text plus `--diff-from` variants)
   match `scripts/generate_tutorial_dags.py --check`; committed screenshots,
   charts and report artifacts exist and have valid metadata.
3. Tutorial Markdown code fences have language tags and valid Python/JSON/YAML/
   Bash/CSS syntax; relative links, GitHub source links, images and alt text
   resolve; chapter checklist headings/markers and expected checkpoint files are
   present with no missing or stale references.
4. CLI examples, YAML/Python parity, report bundle/DAG output, Workbench user
   and browser E2E tutorial flows, and optional-tool failure/skip behavior are
   covered in CI and by the local command above.
5. Every page added to `zensical.toml` navigation exists and strict Zensical
   build passes; the flagship landing page contains the problem statement,
   audience, learning outcomes and chapter roadmap with time estimates; this
   guide contains the chapter template, conventions and checklist.
6. The capability matrix contains every top-level public API name, every
   shared service/UI public name, every CLI command and every Workbench page/
   control group; every identified Workbench gap appears in the parity audit
   with an explicit `Implement` or `Hybrid` disposition.
