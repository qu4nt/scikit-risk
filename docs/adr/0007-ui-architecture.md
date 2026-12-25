# ADR 0007: Local-first UI architecture (NiceGUI shell and service boundary)

## Status

Accepted — 2026-12-24.

Open questions / maintainer confirmations:

- Confirm the first-wave page scope beyond the shell (model editor/DAG canvas
  and background simulation cancellation are planned for follow-up P5 issues).
- Confirm whether a future desktop-native window (`pywebview`) should be
  offered as an additional optional extra; the browser UI remains the default.
- ~~Confirm the long-term native Vue graph-canvas component choice (Vue Flow vs
  Cytoscape.js) during the P5-03 graph-editor spike.~~ Resolved in
  [ADR 0008](0008-dag-canvas-spike.md): the MVP embeds a local custom Vue/SVG
  read-only DAG preview with Python/NiceGUI node forms; Vue Flow or Cytoscape.js
  remains a future option for full drag-editing.

## Context

The library, CLI and reporting pipeline are Python-first, local-first and
maintained by a small team. Users need an attractive graphical workbench to
open and validate models, run simulations with explicit seeds and output
directories, inspect summaries and export reproducibility packages without
leaving the project environment. The UI must remain testable without a browser
server, keep simulation/analytics logic out of event handlers, and avoid
introducing a second frontend language/toolchain for the whole application.

The evaluation in `.github/plan/tooling-decisions.md`
recommended **NiceGUI** as the primary UI framework, with a deliberate escape
hatch for an embedded Vue/JS graph canvas. This ADR records that decision and
the layer boundaries.

## Decision

1. **NiceGUI is the UI presentation framework.**
   - The optional dependency extra is `ui = ["nicegui>=4.2"]` in
     `pyproject.toml`; users install it with `uv sync --extra ui` and launch
     the app with `uv run skrisk ui`.
   - NiceGUI provides the Python-first server-rendered/Vue/Quasar shell on top
     of FastAPI. It gives forms, tables, notifications, themes, navigation,
     background worker hooks and pytest user-simulation fixtures without a
     Node build chain. A native-window mode can be enabled later as an optional
     extension; browser-local serving is the default.
   - The optional dependency is isolated behind `skrisk.ui`: importing
     `skrisk` or using the CLI/reporting APIs does not require NiceGUI, and
     `skrisk ui` reports clear `uv sync --extra ui` guidance when it is absent.

2. **Presentation layer: `skrisk.ui`.**
   - `skrisk/ui/__init__.py` owns launch/binding policy and lazy dependency
     checks; `skrisk/ui/app.py` owns the NiceGUI shell, theme, navigation,
     pages, forms, result rendering and error notifications.
   - The default server bind address is **`127.0.0.1`** (loopback only).
     Non-loopback hosts such as `0.0.0.0` or LAN IPs require the explicit
     `--allow-remote` CLI opt-in (and print a warning because the local app has
     no authentication). Invalid host strings and out-of-range ports are
     rejected before binding.
   - UI handlers are thin: they collect form values, call the application
     service, render returned data/tables/messages, and convert exceptions to
     `ui.notify(..., type="negative")`. They must not contain simulation,
     analytics, schema-validation or filesystem-policy logic.

3. **Application service boundary: `skrisk.services`.**
   - `ApplicationService` is the UI-independent facade over shared functions
     used by both CLI and UI: `open_model_file` (open), `validate_model_path`
     (validate), `run_model_file` (run), `summarize_result` (summarize) and
     `run_export` (export). The facade also defines JSON-friendly result
     objects (`ModelDocument`, `ResultSummary`) that a future API/frontend can
     reuse.
   - Workspace path policy lives in the service layer
     (`resolve_safe_path`): empty paths, control characters, URLs, `..`
     traversal components, UNC/foreign drive paths, paths resolving outside the
     configured workspace root (including via symlinks), unexpected model
     suffixes and oversized model files are rejected with actionable errors.
     The UI only supplies workspace-relative paths and displays the error.
   - CLI commands already delegate to `skrisk.services`; the UI calls the same
     functions, so a result, manifest or error has identical semantics across
     surfaces.

4. **Escape hatch for custom frontend components.**
   - Custom Vue/JS is allowed only for components that genuinely need rich
     browser interactions beyond NiceGUI/Python elements. Components stay
     isolated under `skrisk/ui/` and communicate through explicit element
     props/events or the service boundary; they never bypass validation or call
     simulation logic directly.
   - P5-03 added `skrisk.ui.dag_canvas.DagCanvas` (`dag_canvas.js`), the
     custom Vue/SVG read-only DAG preview, alongside structured node forms and
     the undoable service-layer model editor. The spike outcome and rationale
     are recorded in [ADR 0008](0008-dag-canvas-spike.md).

5. **Testing and documentation.**
   - Service-layer tests live in `tests/unit/test_ui_services.py` and run
     without NiceGUI installed. UI shell tests use NiceGUI's pytest fixtures
     (`nicegui.testing.user_plugin` + `tests/ui/main.py` harness) to render
     pages and simulate clicks/typing/notifications; a subprocess smoke test
     verifies localhost startup and clean shutdown. CI runs a dedicated UI job
     with `--extra ui`.
   - Docs cover `uv sync --extra ui`, `uv run skrisk ui`, `--host`, `--port`,
     `--allow-remote`, `--workspace`, `--show/--no-show` and the service/UI
     boundary.

## Consequences

Positive:

- Python-only team can build and test a polished local workbench quickly with
  one language and the existing uv/pytest toolchain.
- Simulation and analytics remain reusable by the CLI, Python users, tests and
  future API/frontend clients; UI bugs cannot silently change numerical logic.
- Localhost-by-default and workspace-confined paths keep the local-first
  security profile simple.
- The embedded Vue escape hatch avoids a full frontend rewrite while leaving
  room for a high-quality graph canvas later.

Negative / trade-offs:

- NiceGUI is a sizeable optional dependency tree (FastAPI/Starlette, uvicorn,
  socket.io, Vue/Quasar assets) and must be pinned in the `ui` extra; base
  users do not pay its install cost.
- NiceGUI's global page/app model and browser event loop require care in tests
  and background operations; long-running simulations will use NiceGUI worker
  helpers/process workers in a follow-up rather than blocking handlers.
- Custom Vue components add a small JavaScript surface when introduced; they
  must be kept behind a documented boundary.

## Alternatives considered

- **Reflex:** pure-Python full-stack compiled to React/Next.js; strong hosted
  web story, but adds a Node/Bun/compiled-frontend toolchain, a state/compiler
  model and heavier local packaging for a single-user local tool; a graph
  editor would still require a React component.
- **Flet:** Python-to-Flutter controls with web/desktop/mobile targets; good
  native packaging, but a smaller web/data-table/chart ecosystem and a less
  direct path for embedding rich custom web graph widgets.
- **Panel (HoloViz):** mature analytics components and plotting with Jupyter
  integration, but a heavier Bokeh/Param stack and dashboard-centric layout
  patterns that fit complex stateful app chrome and graph editing less well.
- **Streamlit:** extremely fast dashboards/prototypes and large adoption, but
  its script-rerun state model and constrained multi-panel layouts make a
  long-lived workbench, undo/redo and fine-grained event handling awkward;
  custom components require frontend code.
- **Dash:** mature Plotly analytics and tables, but callback wiring is verbose,
  design polish is partly commercial, and custom graph editing still needs a
  React component.
- **Solara:** reactive React-like Python components with a good Jupyter story,
  but a smaller ecosystem and fewer batteries for a full workspace shell.
- **Taipy:** built-in scenario/pipeline concepts and Python GUI, but a heavier
  vendor-led framework with a smaller community; complex model editing still
  needs custom frontend work.
- **FastAPI + React/TypeScript (or HTMX):** maximum visual control and can use
  React Flow/Cytoscape directly, but introduces two languages/build chains and
  slower iteration for a small Python team; remains a future option for a
  hosted multi-user product that can reuse the service layer.

## References

- `.github/plan/tooling-decisions.md`
- Roadmap issue P5-01 (`skrisk ui` shell and service layer); follow-up UI
  issues P5-03 (model editor/DAG canvas) and related workspace features.
- Related ADRs: [ADR 0001](0001-core-architecture.md),
  [ADR 0004](0004-api-and-deprecation-policy.md),
  [ADR 0006](0006-development-tooling.md).
- NiceGUI documentation (<https://nicegui.io/documentation>), pytest user
  simulation fixtures (<https://nicegui.io/documentation/section_testing>).
