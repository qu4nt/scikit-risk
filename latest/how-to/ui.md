# Launch the local UI workbench

`skrisk ui` starts a local-first [NiceGUI](<https://nicegui.io/>) application shell for opening and validating models, running simulations, inspecting summaries and exporting reproducibility packages. The UI is an optional extra and delegates all model, simulation, summary and export work to the shared application service layer in `skrisk.services`.

## Install and launch

Install the optional UI dependencies into the project environment:

```
uv sync --extra ui
```

Launch the app with the default localhost-only binding:

```
uv run skrisk ui
```

The shell starts at `http://127.0.0.1:8080` and opens the default browser tab. Stop it cleanly with `Ctrl+C`. If NiceGUI is not installed, `skrisk ui` exits with guidance to run `uv sync --extra ui` (or install `scikit-risk[ui]`).

Useful options:

| Option | Purpose |
| --- | --- |
| `--host HOST` | Bind address; defaults to `127.0.0.1` (localhost only). |
| `--port PORT` | TCP port (default `8080`, range `1`–`65535`). |
| `--allow-remote` | Explicit opt-in required for non-loopback bind addresses such as `0.0.0.0` or a LAN IP. |
| `--workspace DIR` | Workspace directory confining model and output paths (default: current working directory). |
| `--show/--no-show` | Open the browser tab automatically (default on). |
| `--reload/--no-reload` | Enable NiceGUI auto-reload for UI development (default off). |

The local app has **no authentication**. Non-loopback hosts are refused unless `--allow-remote` is supplied explicitly, and a warning is printed when remote binding is enabled. Only expose it on trusted networks and never on a public interface:

```
# Refused: remote host without explicit opt-in
uv run skrisk ui --host 0.0.0.0

# Explicit opt-in (prints a warning; use only on a trusted network)
uv run skrisk ui --host 0.0.0.0 --allow-remote --port 9123

# Headless launch for automation or testing
uv run skrisk ui --host 127.0.0.1 --port 9123 --no-show
```

## Pages and workflow

- **Home** — workspace summary, current model/latest run status and workflow shortcuts.
- **Model** — enter a workspace-relative YAML model path, open/inspect its metadata, hash, nodes and outputs, or validate it without running.
- **Run** — choose model path, workspace-relative output directory, seed and simulation count; the result checksum and summary table are shown in place.
- **Results** — summary statistics, tail-risk metrics and local sensitivity drivers from the latest completed run.
- **Export** — create a reproducibility package archive inside the workspace (Quarto report inclusion is opt-in from the form).

All paths entered in the UI are confined to the workspace directory by the application service. Empty paths, control characters, URLs (`file://`, `http://`, etc.), `..` traversal components, paths or symlinks escaping the workspace root, unexpected model suffixes and oversized model files are rejected with an error notification. UI event handlers only call the service layer and render returned data; simulation and analytics logic lives in `skrisk.services`.

## Architecture and testing

The UI stack choice, alternatives and layer boundaries are recorded in [ADR 0007](<https://qu4nt.github.io/scikit-risk/dev/adr/0007-ui-architecture.html>). The `skrisk.ui` package is the NiceGUI presentation layer; `skrisk.services.ApplicationService`, `open_model_file`, `validate_model_path`, `run_model_file`, `summarize_result` and `run_export` are shared by the CLI and UI. A documented escape hatch allows isolated custom Vue/JS components (for example a future graph canvas) when Python NiceGUI elements are insufficient.

Service-layer tests run without NiceGUI:

```
uv run pytest tests/unit/test_ui_services.py
```

NiceGUI pytest fixtures (`nicegui.testing.user_plugin` with `tests/ui/main.py`) render the shell pages and simulate typing, clicks and error notifications:

```
uv sync --extra ui
uv run pytest tests/ui
```

The UI job in CI installs `--extra ui` and runs these tests. The base install and default CLI/reporting workflows remain independent of NiceGUI.
