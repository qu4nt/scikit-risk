# Launch the local UI workbench

`skrisk ui` starts a local-first [NiceGUI](https://nicegui.io/) application
shell for opening and validating models, running simulations, inspecting
summaries and exporting reproducibility packages. The UI is an optional extra
and delegates all model, simulation, summary and export work to the shared
application service layer in `skrisk.services`.

## Install and launch

Install the optional UI dependencies into the project environment:

```bash
uv sync --extra ui
```

Launch the app with the default localhost-only binding:

```bash
uv run skrisk ui
```

The shell starts at `http://127.0.0.1:8080` and opens the default browser tab.
Stop it cleanly with `Ctrl+C`. If NiceGUI is not installed, `skrisk ui` exits
with guidance to run `uv sync --extra ui` (or install
`scikit-risk[ui]`).

Useful options:

| Option | Purpose |
| --- | --- |
| `--host HOST` | Bind address; defaults to `127.0.0.1` (localhost only). |
| `--port PORT` | TCP port (default `8080`, range `1`–`65535`). |
| `--allow-remote` | Explicit opt-in required for non-loopback bind addresses such as `0.0.0.0` or a LAN IP. |
| `--workspace DIR` | Workspace directory confining model and output paths (default: current working directory). |
| `--show/--no-show` | Open the browser tab automatically (default on). |
| `--reload/--no-reload` | Enable NiceGUI auto-reload for UI development (default off). |

The local app has **no authentication**. Non-loopback hosts are refused unless
`--allow-remote` is supplied explicitly, and a warning is printed when remote
binding is enabled. Only expose it on trusted networks and never on a public
interface:

```bash
# Refused: remote host without explicit opt-in
uv run skrisk ui --host 0.0.0.0

# Explicit opt-in (prints a warning; use only on a trusted network)
uv run skrisk ui --host 0.0.0.0 --allow-remote --port 9123

# Headless launch for automation or testing
uv run skrisk ui --host 127.0.0.1 --port 9123 --no-show
```

## Pages and workflow

- **Home** — workspace summary, current model/latest run status and workflow
  shortcuts.
- **Model workspace** — browse recent YAML models in the workspace, create a
  draft from the starter or reference templates, open a workspace-relative or
  uploaded YAML model, and inspect/edit metadata. The metadata editor covers
  title, description, authors, assumptions and citations while preserving
  nodes, settings, scenarios and any other metadata keys on save. Use
  **Validate model** to refresh the node/path-level validation panel, **Save
  model** to write the YAML file explicitly, **Duplicate model** to copy it to
  another workspace path, **Export YAML** to download it in the browser, or
  **Discard changes** to revert metadata edits. Creating, opening, importing
  and export-download actions do not write model files; only explicit Save
  and Duplicate actions write inside the workspace. Unsaved changes are marked
  in the editor and guarded by a confirmation dialog before replacing the
  current draft or leaving the workspace page.
- **Run** — choose model path, workspace-relative output directory, seed and
  simulation count. The model is validated before running: invalid models show
  the validation panel with node/path errors and the run is blocked. Valid runs
  show the result checksum and summary table in place.
- **Results** — summary statistics, tail-risk metrics and local sensitivity
  drivers from the latest completed run.
- **Export** — create a reproducibility package archive inside the workspace
  (Quarto report inclusion is opt-in from the form).

All paths entered in the UI are confined to the workspace directory by the
application service. Empty paths, control characters, URLs (`file://`,
`http://`, etc.), `..` traversal components, paths or symlinks escaping the
workspace root, unexpected model suffixes and oversized model files are
rejected with an error notification. Uploaded YAML files are validated and
loaded into memory first; they are written only when an explicit Save action
targets a workspace path. Invalid YAML/model errors appear in the validation
panel with issue code, node and document path where available. UI event
handlers only call the service layer and render returned data; simulation and
analytics logic lives in `skrisk.services`.

### Model workspace details

- **Reference templates** — the starter model and available reference models
  from `examples/models/` can be loaded as unsaved drafts and saved under a new
  workspace path.
- **Import from upload** — browser uploads accept `.yaml`/`.yml` files up to
  10 MiB, validate them in memory and load valid models as unsaved drafts.
- **Metadata editor** — edits title, description, authors, assumptions and
  citations. Saving validates the updated model against the schema and writes
  it atomically, preserving nodes, distributions, settings, scenarios and other
  metadata fields.
- **Validation panel** — shows valid/invalid status, issue counts and each
  error/warning with severity, code, node, document path and actionable message.
  Invalid YAML syntax and model errors are clearly surfaced.
- **Unsaved changes** — the editor marks dirty metadata or unsaved drafts and
  asks for confirmation before replacing/leaving the current model.
- **Duplicate model** and **Export YAML** — duplicate to another workspace file
  or download the edited YAML without writing outside explicit actions.

## Architecture and testing

The UI stack choice, alternatives and layer boundaries are recorded in
[ADR 0007](../adr/0007-ui-architecture.md). The `skrisk.ui` package is the
NiceGUI presentation layer; `skrisk.services.ApplicationService`,
`open_model_file`, `validate_model_path`, `run_model_file`,
`summarize_result` and `run_export` are shared by the CLI and UI. A documented
escape hatch allows isolated custom Vue/JS components (for example a future
graph canvas) when Python NiceGUI elements are insufficient.

Service-layer tests run without NiceGUI:

```bash
uv run pytest tests/unit/test_ui_services.py
```

NiceGUI pytest fixtures (`nicegui.testing.user_plugin` with
`tests/ui/main.py`) render the shell pages and simulate typing, clicks and
error notifications:

```bash
uv sync --extra ui
uv run pytest tests/ui
```

The UI job in CI installs `--extra ui` and runs these tests. Browser-flow
coverage simulates file open/save, template creation, uploads, validation
errors, export downloads, run blocking and unsaved-changes confirmation. The
base install and default CLI/reporting workflows remain independent of NiceGUI.
