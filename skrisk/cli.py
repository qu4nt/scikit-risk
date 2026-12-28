"""Command-line interface for scikit-risk.

The CLI is built with Typer and Rich and delegates model scaffolding,
validation, simulation, manifest writing, registry inspection, sensitivity,
fitting and scenario comparison to the shared service layer in
:mod:`skrisk.services`. Commands support both human-friendly Rich output and
non-interactive ``--json``/CSV output for scripts and CI.

Stable exit codes:

- ``0``: success;
- ``1``: model validation, simulation, replay or filesystem error;
- ``2``: command-line usage error.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Mapping, Sequence
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import typer
from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
)
from rich.table import Table

from . import __version__
from .exceptions import InvalidParameterError, ModelSchemaError, ReplayMismatchError
from .mcp_server import DEFAULT_MAX_NSIM, serve
from .reproducibility import replay_manifest
from .schema import MODEL_FORMAT_VERSION, model_schema, model_schema_json
from .services import (
    DEFAULT_MODEL_FILENAME,
    FitArtifacts,
    RunArtifacts,
    ScenarioArtifacts,
    SensitivityArtifacts,
    distribution_catalog,
    initialize_model_file,
    render_model_graph_file,
    run_export,
    run_fit,
    run_model_file,
    run_report,
    run_scenario_comparison,
    run_sensitivity_analysis,
    validate_model_path,
)
from .ui import (
    DEFAULT_UI_HOST,
    DEFAULT_UI_PORT,
    UiBindingError,
    UiDependencyError,
    ensure_available,
    is_loopback_host,
    launch_ui,
    resolve_bind_address,
)
from .validation import ValidationIssue

__all__ = ["EXIT_ERROR", "EXIT_OK", "EXIT_USAGE", "app", "main"]

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2

_INTEGER_SEED_RE = re.compile(r"^[+-]?\d+$")

app = typer.Typer(
    name="skrisk",
    help=(
        "Monte Carlo probabilistic modeling, risk analysis and reproducible "
        "simulation workflows for scripts, CI and consulting pipelines."
    ),
    epilog=(
        "Exit codes: 0 success; 1 model/validation/run/I/O error; "
        "2 command-line usage error."
    ),
    no_args_is_help=True,
    invoke_without_command=True,
    add_completion=False,
    rich_markup_mode="rich",
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


def _console(*, stderr: bool = False) -> Console:
    return Console(stderr=stderr, highlight=False)


def _write_json(payload: Any) -> None:
    sys.stdout.write(
        json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )


def _issue_payload(issue: ValidationIssue) -> dict[str, Any]:
    return {
        "code": issue.code,
        "message": issue.message,
        "node": issue.node,
        "path": issue.path,
        "severity": issue.severity,
    }


def _format_issue(issue: ValidationIssue) -> str:
    location_parts: list[str] = []
    if issue.node:
        location_parts.append(f"node {issue.node!r}")
    if issue.path and issue.path != "$":
        location_parts.append(issue.path)
    location = " ".join(location_parts)
    if location:
        return f"{location}: {issue.message} [{issue.code}]"
    return f"{issue.message} [{issue.code}]"


def _print_error(message: str, *, issues: Sequence[ValidationIssue] = ()) -> None:
    console = _console(stderr=True)
    console.print(f"Error: {message}", style="bold red", markup=False)
    for issue in issues:
        console.print(f"  - {_format_issue(issue)}", style="red", markup=False)


def _fail(
    message: str,
    *,
    json_output: bool = False,
    exit_code: int = EXIT_ERROR,
    issues: Sequence[ValidationIssue] = (),
    extra: dict[str, Any] | None = None,
) -> None:
    if json_output:
        payload: dict[str, Any] = {
            "status": "error",
            "error": message,
            "issues": [_issue_payload(issue) for issue in issues],
        }
        if extra:
            payload.update(extra)
        _write_json(payload)
    else:
        _print_error(message, issues=issues)
    raise typer.Exit(code=exit_code)


def _parse_seed(value: str | None) -> int | str | None:
    if value is None:
        return None
    stripped = value.strip()
    if _INTEGER_SEED_RE.match(stripped):
        return int(stripped)
    return value


def _resolve_model_argument(
    model: Path | None,
    model_option: Path | None,
    *,
    json_output: bool,
) -> Path:
    if model is None and model_option is None:
        _fail(
            "A model file is required (MODEL or --model).",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    if model is not None and model_option is not None and model != model_option:
        _fail(
            "Specify either positional MODEL or --model, not both.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    selected = model_option or model
    assert selected is not None
    return selected


def _format_number(value: Any, *, digits: int = 4) -> str:
    if value is None:
        return "-"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        if number != number or number in (float("inf"), float("-inf")):
            return "-"
        return f"{number:,.{digits}g}"
    return str(value)


def _status_context(message: str, enabled: bool) -> Any:
    if not enabled:
        return nullcontext()
    return Console(stderr=True).status(message, spinner="dots")


def _render_summary_table(frame: Any, *, title: str) -> Table:
    table = Table(title=title, show_lines=False)
    table.add_column("Node", style="cyan", no_wrap=True)
    available = set(frame.columns)
    requested = [
        ("mean", "Mean"),
        ("std", "Std"),
        ("min", "Min"),
        ("median", "Median"),
        ("max", "Max"),
        ("p05", "P05"),
        ("p95", "P95"),
    ]
    columns = [(key, label) for key, label in requested if key in available]
    if not columns:
        for key in frame.columns:
            if key != "node":
                columns.append((str(key), str(key).replace("_", " ").title()))
    for _, label in columns:
        table.add_column(label, justify="right")
    for node, row in frame.iterrows():
        values = [str(node)]
        for key, _ in columns:
            value = row.get(key)
            if isinstance(value, float):
                values.append(f"{value:,.4g}")
            else:
                values.append(str(value))
        table.add_row(*values)
    return table


def _make_progress() -> Progress:
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=Console(stderr=True),
        transient=True,
    )


@app.callback()
def _root(
    version: bool = typer.Option(
        False,
        "--version",
        help="Show the scikit-risk version and exit.",
    ),
) -> None:
    """Run scikit-risk commands."""
    if version:
        typer.echo(__version__)
        raise typer.Exit(code=EXIT_OK)


@app.command("ui")
def ui_command(
    host: str = typer.Option(
        DEFAULT_UI_HOST,
        "--host",
        help=(
            "Bind host for the local UI (default: 127.0.0.1). Non-loopback hosts "
            "require --allow-remote."
        ),
    ),
    port: int = typer.Option(
        DEFAULT_UI_PORT,
        "--port",
        min=1,
        max=65535,
        help="Bind port for the local UI server (default: 8080).",
    ),
    allow_remote: bool = typer.Option(
        False,
        "--allow-remote",
        help=(
            "Explicitly allow binding to a non-loopback interface. The local UI "
            "has no authentication; use only on trusted networks."
        ),
    ),
    workspace: Path | None = typer.Option(
        None,
        "--workspace",
        help=(
            "Workspace directory confining model and output paths "
            "(default: current working directory)."
        ),
    ),
    show: bool = typer.Option(
        True,
        "--show/--no-show",
        help="Open the UI in the default browser when the server starts.",
    ),
    reload: bool = typer.Option(
        False,
        "--reload/--no-reload",
        help="Enable NiceGUI auto-reload for UI development.",
    ),
    native: bool = typer.Option(
        False,
        "--native/--no-native",
        help=(
            "Open the local UI in a native desktop window (requires pywebview "
            "and a loopback host)."
        ),
    ),
    window_size: str | None = typer.Option(
        None,
        "--window-size",
        help="Native window size as WIDTHxHEIGHT (for example 1280x800).",
    ),
) -> None:
    """Launch the local-first NiceGUI application shell.

    Requires the optional UI extra installed with ``uv sync --extra ui``. The
    server binds to ``127.0.0.1`` by default; exposing it on a network
    interface requires an explicit ``--allow-remote`` opt-in. All model,
    simulation, summary and export work is delegated to the shared service
    layer in :mod:`skrisk.services`.
    """
    parsed_window_size: tuple[int, int] | None = None
    if window_size is not None:
        match = re.fullmatch(r"\s*(\d+)\s*[xX]\s*(\d+)\s*", str(window_size))
        if match is None or int(match.group(1)) <= 0 or int(match.group(2)) <= 0:
            _fail(
                "--window-size must use WIDTHxHEIGHT with positive integers.",
                exit_code=EXIT_USAGE,
            )
        parsed_window_size = (int(match.group(1)), int(match.group(2)))
        native = True
    try:
        bind_host = resolve_bind_address(host, allow_remote=allow_remote)
        if native and not is_loopback_host(bind_host):
            raise UiBindingError(
                "Native window mode requires a loopback host such as 127.0.0.1."
            )
        if not is_loopback_host(bind_host):
            _console(stderr=True).print(
                f"Warning: binding UI to non-loopback host {bind_host}; the local "
                "application has no authentication.",
                style="yellow",
                markup=False,
            )
        ensure_available()
        workspace_path = (
            Path(workspace).expanduser().resolve()
            if workspace is not None
            else Path.cwd().resolve()
        )
        _console().print(
            f"Starting scikit-risk UI at http://{bind_host}:{port} "
            f"(workspace: {workspace_path})",
            markup=False,
        )
        launch_ui(
            host=bind_host,
            port=port,
            allow_remote=allow_remote,
            workspace_root=workspace,
            show=show,
            reload=reload,
            native=native,
            window_size=parsed_window_size,
        )
    except UiDependencyError as exc:
        _fail(str(exc), exit_code=EXIT_ERROR)
    except UiBindingError as exc:
        _fail(str(exc), exit_code=EXIT_USAGE)
    except InvalidParameterError as exc:
        _fail(str(exc), exit_code=EXIT_USAGE)
    except KeyboardInterrupt:
        raise typer.Exit(code=EXIT_OK) from None
    except Exception as exc:
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), exit_code=EXIT_ERROR)


@app.command("mcp")
def mcp_command(
    workspace: Path | None = typer.Option(
        None,
        "--workspace",
        help=(
            "Existing directory confining model and run paths "
            "(default: current working directory)."
        ),
    ),
    max_nsim: int = typer.Option(
        DEFAULT_MAX_NSIM,
        "--max-nsim",
        min=1,
        help=(
            "Maximum simulations per tool call; scenario comparisons count the "
            "total across scenarios."
        ),
    ),
) -> None:
    """Serve a workspace to AI clients over the Model Context Protocol (stdio).

    Requires the optional MCP extra installed with ``uv sync --extra mcp``. The
    client starts this command and exchanges protocol messages over
    stdin/stdout, so nothing else is printed to stdout.
    """
    try:
        serve(workspace, max_nsim=max_nsim)
    except KeyboardInterrupt:
        raise typer.Exit(code=EXIT_OK) from None
    except Exception as exc:
        _fail(str(exc), exit_code=EXIT_ERROR)


@app.command("init")
def init_command(
    path: Path | None = typer.Argument(
        None,
        help=f"Destination YAML model file (default: {DEFAULT_MODEL_FILENAME}).",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Destination YAML model file (alternative to PATH).",
    ),
    name: str = typer.Option(
        "example-model",
        "--name",
        help="Model metadata name.",
    ),
    title: str = typer.Option(
        "Example scikit-risk model",
        "--title",
        help="Model metadata title.",
    ),
    force: bool = typer.Option(
        False,
        "--force",
        "--overwrite",
        "-f",
        help="Overwrite an existing model file.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit a machine-readable JSON result.",
    ),
) -> None:
    """Scaffold a valid starter model YAML file.

    Creates an explicit destination (or ``model.yaml`` by default) using the
    same portable model schema as ``Model.to_yaml``/``dump_model``. Existing
    files are protected unless ``--force`` is supplied.
    """
    if path is not None and output is not None and path != output:
        _fail(
            "Specify either PATH or --output, not both.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    target = output or path or Path(DEFAULT_MODEL_FILENAME)
    try:
        written = initialize_model_file(
            target,
            name=name,
            title=title,
            force=force,
        )
        from .schema import load_model

        model_hash = load_model(written).model_hash
    except FileExistsError as exc:
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    except (OSError, ValueError, ModelSchemaError) as exc:
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    if json_output:
        _write_json(
            {
                "status": "ok",
                "path": str(written),
                "model_hash": model_hash,
                "format_version": MODEL_FORMAT_VERSION,
                "created": True,
            }
        )
        return
    console = _console()
    console.print(f"Created model file: {written}", style="green", markup=False)
    console.print(f"Model hash: {model_hash}", markup=False)
    console.print("Next: skrisk validate " + str(written), markup=False)


@app.command("validate")
def validate_command(
    path: Path = typer.Argument(..., help="YAML model file to validate."),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit a machine-readable JSON validation report.",
    ),
) -> None:
    """Validate a model file using the shared schema and model validator.

    Exit code is ``0`` for a valid model and ``1`` when validation errors are
    found. Errors include node names and document paths where applicable.
    """
    report = validate_model_path(path)
    error_payloads = [_issue_payload(issue) for issue in report.errors]
    warning_payloads = [_issue_payload(issue) for issue in report.warnings]
    payload = {
        "status": "ok" if report.is_valid else "invalid",
        "valid": report.is_valid,
        "path": str(path),
        "error_count": len(report.errors),
        "warning_count": len(report.warnings),
        "errors": error_payloads,
        "warnings": warning_payloads,
        "issues": [*error_payloads, *warning_payloads],
    }
    if json_output:
        _write_json(payload)
    elif report.is_valid:
        console = _console()
        console.print(f"Valid model: {path}", style="green", markup=False)
        for warning in report.warnings:
            console.print(
                f"Warning: {_format_issue(warning)}", style="yellow", markup=False
            )
    else:
        console = _console(stderr=True)
        console.print(f"Invalid model: {path}", style="bold red", markup=False)
        for issue in report.errors:
            console.print(f"  - {_format_issue(issue)}", style="red", markup=False)
        for warning in report.warnings:
            console.print(
                f"  - warning: {_format_issue(warning)}", style="yellow", markup=False
            )
    if not report.is_valid:
        raise typer.Exit(code=EXIT_ERROR)


@app.command("graph")
def graph_command(
    model: Path | None = typer.Argument(
        None,
        help="YAML model file to inspect (or pass --model).",
    ),
    model_option: Path | None = typer.Option(
        None,
        "--model",
        help="YAML model file to inspect (alternative to positional MODEL).",
    ),
    format_name: str | None = typer.Option(
        None,
        "--format",
        help=(
            "Graph format: unicode, ascii, mermaid, svg or png "
            "(default: unicode; inferred from --output suffix when omitted; "
            "aliases text/terminal/mmd accepted)."
        ),
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Write the rendered graph to this explicit file path.",
    ),
    diff_from: Path | None = typer.Option(
        None,
        "--diff-from",
        help="Previous checkpoint model YAML for a highlighted DAG diff.",
    ),
    title: str | None = typer.Option(
        None,
        "--title",
        help="Diagram title override.",
    ),
    theme: str = typer.Option(
        "light",
        "--theme",
        help="Palette for Mermaid/SVG/PNG output: light, dark or brand.",
    ),
    show_params: bool = typer.Option(
        True,
        "--show-params/--no-params",
        help="Show compact parameter, formula and operation-mapping summaries.",
    ),
    compact: bool = typer.Option(
        False,
        "--compact/--expand",
        help="Use compact node/label summaries instead of expanded details.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit machine-readable graph metadata, stats and diff summary.",
    ),
) -> None:
    """Render a model DAG to the terminal or an explicit SVG/PNG/Mermaid file.

    By default prints the friendly Unicode terminal DAG with legend, node
    types, parameters/formulas, rowwise/output/validation badges and edges.
    Use ``--format`` for ASCII, Mermaid, SVG or PNG output and ``--output`` to
    write an explicit file (no files are written without ``--output``).
    ``--diff-from PREVIOUS.yaml`` annotates added, removed, changed and
    unchanged nodes/edges and prints a readable change summary. ``--json``
    emits graph metadata/stats and the structured diff payload instead of the
    rendered diagram. PNG output requires an explicit ``--output`` path.
    """
    model_path = _resolve_model_argument(
        model,
        model_option,
        json_output=json_output,
    )
    normalized_aliases = {
        "text": "unicode",
        "terminal": "unicode",
        "term": "unicode",
        "mmd": "mermaid",
    }
    if format_name is None:
        suffix_formats = {
            ".svg": "svg",
            ".png": "png",
            ".mmd": "mermaid",
            ".mermaid": "mermaid",
            ".txt": "unicode",
            ".ascii": "ascii",
        }
        requested_format = (
            suffix_formats.get(output.suffix.lower(), "unicode")
            if output is not None
            else "unicode"
        )
        effective_format = requested_format
    else:
        normalized_request = str(format_name).strip().lower()
        effective_format = normalized_aliases.get(
            normalized_request, normalized_request
        )
        requested_format = effective_format
    if requested_format == "png" and output is None:
        _fail(
            "PNG graph output requires an explicit --output PATH.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    try:
        artifacts = render_model_graph_file(
            model_path,
            diff_from=diff_from,
            format=effective_format,
            output_path=output,
            title=title,
            theme=theme,
            show_params=show_params,
            compact=compact,
        )
    except ModelSchemaError as exc:
        _fail(
            str(exc),
            json_output=json_output,
            exit_code=EXIT_ERROR,
            issues=exc.issues,
        )
    except Exception as exc:
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    if json_output:
        _write_json(artifacts.to_dict())
        return
    if artifacts.output_path is not None:
        sys.stdout.write(f"Wrote {artifacts.format.upper()}: {artifacts.output_path}\n")
        return
    if isinstance(artifacts.rendered, bytes):
        _fail(
            "Binary graph output requires an explicit --output PATH.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    sys.stdout.write(artifacts.rendered)


@app.command("list-distributions")
def list_distributions_command(
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit a machine-readable JSON catalog.",
    ),
) -> None:
    """List registered distributions and their parameters."""
    catalog = distribution_catalog()
    if json_output:
        _write_json(
            {
                "status": "ok",
                "count": len(catalog),
                "distributions": catalog,
            }
        )
        return
    table = Table(title="Registered distributions", show_lines=False)
    table.add_column("Name", style="cyan", no_wrap=True)
    table.add_column("Parameters")
    table.add_column("Truncation", justify="center")
    table.add_column("Description")
    for entry in catalog:
        parameter_labels: list[str] = []
        for parameter in entry["parameters"]:
            name = parameter["name"]
            if parameter["required"]:
                parameter_labels.append(name)
            else:
                parameter_labels.append(f"{name}={parameter['default']!r}")
        description = (
            entry["description"].splitlines()[0] if entry["description"] else ""
        )
        table.add_row(
            entry["name"],
            ", ".join(parameter_labels) or "-",
            "yes" if entry["supports_truncation"] else "no",
            description,
        )
    _console().print(table)


@app.command("run")
def run_command(
    model: Path | None = typer.Argument(
        None,
        help="YAML model file to run (or pass --model).",
    ),
    model_option: Path | None = typer.Option(
        None,
        "--model",
        help="YAML model file to run (alternative to positional MODEL).",
    ),
    output_dir: Path | None = typer.Option(
        None,
        "--output",
        "--output-dir",
        "-o",
        help="Mandatory explicit output directory for results and manifest.",
    ),
    seed_text: str | None = typer.Option(
        None,
        "--seed",
        help="Seed override (integer or string).",
    ),
    nsim: int | None = typer.Option(
        None,
        "--nsim",
        min=1,
        help="Number of simulations.",
    ),
    sampler: str | None = typer.Option(
        None,
        "--sampler",
        "--sampling",
        help="Sampling method: monte_carlo, latin_hypercube/lhs, sobol or halton.",
    ),
    manifest: Path | None = typer.Option(
        None,
        "--manifest",
        "--manifest-path",
        help="Explicit manifest path (default: OUTPUT/manifest.json).",
    ),
    chunk_size: int | None = typer.Option(
        None,
        "--chunk-size",
        min=1,
        help="Observations evaluated per simulation chunk.",
    ),
    workers: int = typer.Option(
        1,
        "--workers",
        min=1,
        help="Worker processes for independent chunks.",
    ),
    show_progress: bool | None = typer.Option(
        None,
        "--progress/--no-progress",
        help="Show a Rich progress bar (default: auto on interactive terminals).",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit a machine-readable JSON result.",
    ),
) -> None:
    """Run a model and write results and a manifest to an explicit directory.

    Writes ``manifest.json`` (or ``--manifest PATH``), ``results.json``,
    ``summary.csv`` and ``samples.csv`` inside the output directory. Respects
    ``--seed``, ``--nsim``, ``--sampler``, ``--chunk-size`` and ``--workers``.
    Progress is shown with Rich on interactive terminals unless disabled; JSON
    mode suppresses progress so stdout remains machine-readable.
    """
    if model is None and model_option is None:
        _fail(
            "A model file is required (MODEL or --model).",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    if model is not None and model_option is not None and model != model_option:
        _fail(
            "Specify either positional MODEL or --model, not both.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    if output_dir is None:
        _fail(
            "An explicit --output/--output-dir directory is required.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    model_path = model_option or model
    seed = _parse_seed(seed_text)
    use_progress = not json_output and (
        show_progress if show_progress is not None else sys.stderr.isatty()
    )
    progress_context: Progress | None = None
    task_id: Any = None
    progress_callback = None
    if use_progress:
        progress_context = _make_progress()
        progress_context.start()
        task_id = progress_context.add_task("Running simulation", total=nsim)
        total_set = nsim is not None

        def progress_callback(event: Any) -> None:
            nonlocal total_set
            updates: dict[str, Any] = {
                "completed": event.completed,
                "description": f"Running {event.total:,} simulations",
            }
            if not total_set:
                updates["total"] = event.total
                total_set = True
            assert progress_context is not None
            progress_context.update(task_id, **updates)

    artifacts: RunArtifacts | None = None
    try:
        artifacts = run_model_file(
            model_path,
            output_dir=output_dir,
            seed=seed,
            nsim=nsim,
            sampler=sampler,
            manifest_path=manifest,
            chunk_size=chunk_size,
            workers=workers,
            progress=progress_callback,
        )
    except ModelSchemaError as exc:
        _fail(
            str(exc),
            json_output=json_output,
            exit_code=EXIT_ERROR,
            issues=exc.issues,
        )
    except Exception as exc:
        # ModelValidationError, InvalidParameterError, SkriskError and
        # filesystem errors are operational failures with exit code 1.
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    finally:
        if progress_context is not None:
            progress_context.stop()
    assert artifacts is not None
    manifest_data = artifacts.manifest
    output_payload = {
        "status": "ok",
        "model": str(artifacts.model_path),
        "output_dir": str(artifacts.output_dir),
        "manifest": str(artifacts.manifest_path),
        "results": str(artifacts.results_path),
        "summary": str(artifacts.summary_path),
        "samples": str(artifacts.samples_path),
        "seed": manifest_data["seed"],
        "nsim": manifest_data["nsim"],
        "sampling_method": manifest_data["sampling_method"],
        "model_hash": manifest_data["model_hash"],
        "result_checksum": manifest_data["result_checksum"],
        "outputs": manifest_data["outputs"],
    }
    if json_output:
        _write_json(output_payload)
        return
    console = _console()
    details = Table(title="Simulation run", show_header=False)
    details.add_column("Field", style="cyan")
    details.add_column("Value")
    details.add_row("Model", str(artifacts.model_path))
    details.add_row("Output directory", str(artifacts.output_dir))
    details.add_row("Manifest", str(artifacts.manifest_path))
    details.add_row("Results", str(artifacts.results_path))
    details.add_row("Summary table", str(artifacts.summary_path))
    details.add_row("Samples table", str(artifacts.samples_path))
    details.add_row("Seed", str(manifest_data["seed"]))
    details.add_row("nsim", str(manifest_data["nsim"]))
    details.add_row("Sampling", str(manifest_data["sampling_method"]))
    details.add_row("Model hash", str(manifest_data["model_hash"]))
    details.add_row("Result checksum", str(manifest_data["result_checksum"]))
    console.print(details)
    if not artifacts.summary_frame.empty:
        console.print(
            _render_summary_table(
                artifacts.summary_frame,
                title="Output summary",
            )
        )


@app.command("report")
def report_command(
    model: Path | None = typer.Argument(
        None,
        help="YAML model file to run and report (or pass --model/--bundle).",
    ),
    model_option: Path | None = typer.Option(
        None,
        "--model",
        help="YAML model file (alternative to positional MODEL).",
    ),
    bundle_path: Path | None = typer.Option(
        None,
        "--bundle",
        help="Existing report.json bundle to render without re-running a model.",
    ),
    output_dir: Path | None = typer.Option(
        None,
        "--output",
        "--output-dir",
        "-o",
        help="Mandatory explicit output directory for report bundle and rendered files.",
    ),
    formats_text: str = typer.Option(
        "html",
        "--format",
        "--formats",
        help=(
            "Output format(s): html, pdf, docx, comma-separated, or all "
            "(default: html). PDF uses Quarto's Typst engine by default."
        ),
    ),
    template_dir: Path | None = typer.Option(
        None,
        "--template",
        "--template-dir",
        help="Custom Quarto template directory (copy via copy_report_template).",
    ),
    report_template: str | None = typer.Option(
        None,
        "--report-template",
        help=(
            "Packaged Quarto template: report (default) or academic. "
            "--audience academic also selects the academic manuscript template."
        ),
    ),
    brand_file: Path | None = typer.Option(
        None,
        "--brand",
        "--brand-file",
        help="Custom Quarto brand YAML file copied as brand.yml in staging.",
    ),
    csl: Path | None = typer.Option(
        None,
        "--csl",
        help="Citation Style Language (.csl) file for citeproc bibliography styling.",
    ),
    execute: bool = typer.Option(
        False,
        "--execute/--no-execute",
        help=(
            "Opt-in executable academic manuscript mode: runs the model through "
            "a Jupyter kernel in the project uv environment (default: precomputed, "
            "no code execution)."
        ),
    ),
    pdf_engine: str = typer.Option(
        "typst",
        "--pdf-engine",
        help=(
            "PDF engine: typst (default, lightweight), latex, xelatex, "
            "lualatex, tectonic or pdflatex (LaTeX installation optional)."
        ),
    ),
    seed_text: str | None = typer.Option(
        None,
        "--seed",
        help="Seed override when running MODEL (integer or string).",
    ),
    nsim: int | None = typer.Option(
        None,
        "--nsim",
        min=1,
        help="Simulation count override when running MODEL.",
    ),
    sampler: str | None = typer.Option(
        None,
        "--sampler",
        "--sampling",
        help="Sampling strategy override when running MODEL.",
    ),
    chunk_size: int | None = typer.Option(
        None,
        "--chunk-size",
        min=1,
        help="Observations per simulation chunk when running MODEL.",
    ),
    workers: int | None = typer.Option(
        None,
        "--workers",
        min=1,
        help="Worker processes for independent chunks when running MODEL.",
    ),
    audience: str | None = typer.Option(
        None,
        "--audience",
        help="Report preset: consulting (default), technical or academic.",
    ),
    sections: str | None = typer.Option(
        None,
        "--sections",
        help=(
            "Comma-separated report sections (or all), overriding --audience. "
            "Consulting sections: cover, executive_summary, scope_methodology, "
            "assumptions, data_provenance, model_dag, distributions, correlations, "
            "convergence, summary, risk_metrics, sensitivity, scenarios, figures, "
            "provenance, appendices, bibliography; academic sections: "
            "introduction, methods, model_dag, results, discussion, conclusions, "
            "appendices, bibliography."
        ),
    ),
    outputs: str | None = typer.Option(
        None,
        "--outputs",
        help="Comma-separated output node names to include when running MODEL.",
    ),
    stoplight_thresholds_text: str | None = typer.Option(
        None,
        "--stoplight-thresholds",
        help="Comma-separated stoplight thresholds for risk bands when running MODEL.",
    ),
    stoplight_tail: str | None = typer.Option(
        None,
        "--stoplight-tail",
        help="Stoplight tail: upper or lower (defaults to risk tail).",
    ),
    include_sensitivity: bool = typer.Option(
        True,
        "--sensitivity/--no-sensitivity",
        help="Include local sensitivity tables derived from the precomputed result.",
    ),
    include_figures: bool = typer.Option(
        True,
        "--figures/--no-figures",
        help="Include histogram/tornado figures in the report bundle.",
    ),
    include_model_dag: bool | None = typer.Option(
        None,
        "--model-dag/--no-model-dag",
        help=(
            "Include or suppress the shared model DAG diagram and Model structure "
            "section (defaults to model report settings/branding)."
        ),
    ),
    keep_source: bool = typer.Option(
        False,
        "--keep-source",
        help="Copy the staged Quarto project source to OUTPUT/quarto-source.",
    ),
    overwrite: bool = typer.Option(
        True,
        "--overwrite/--no-overwrite",
        help="Allow overwriting generated artifacts in a non-empty output directory.",
    ),
    quarto: Path | None = typer.Option(
        None,
        "--quarto",
        help="Explicit Quarto CLI executable path (external binary, not a uv package).",
    ),
    timeout: float = typer.Option(
        300.0,
        "--timeout",
        min=0.1,
        help="Timeout in seconds for each Quarto render invocation.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit a machine-readable JSON result.",
    ),
) -> None:
    """Render a Quarto report in HTML, PDF and DOCX from a model or bundle.

    Formats are selected with ``--format``/``--formats``: ``html`` (self-contained
    with embedded resources), ``pdf`` (Quarto's Typst engine by default; LaTeX
    is optional via ``--pdf-engine latex``/xelatex/lualatex/tectonic) and
    ``docx``, or ``all`` for all three. Custom templates and branding can be
    selected with ``--template`` and ``--brand``; generated files are written
    only inside the explicit ``--output`` directory.

    Select consulting (default, includes an executive summary), technical or
    academic manuscript audience presets with ``--audience``, or override
    sections explicitly with ``--sections`` (for example
    ``cover,summary,risk_metrics`` or ``all``). Academic manuscripts use the
    scholarly template with title/abstract, methods, results, discussion,
    conclusions, citations/CSL and reproducibility appendices. Executable
    academic mode is opt-in via ``--execute`` and runs the model through a
    Jupyter kernel in the project uv environment; default rendering uses
    precomputed artifacts only and never executes code.
    ``--outputs`` selects output nodes when running MODEL;
    ``--stoplight-thresholds`` adds Green/Yellow/Red risk probability bands.
    Branding (logo, colors, typography, contact, footer) can be customized with
    ``--brand FILE`` and/or a custom template lookup directory via
    ``--template DIR`` without editing Python code.

    Pass a model (MODEL or ``--model``) to simulate once and render, or pass an
    existing ``--bundle report.json`` to render precomputed artifacts without
    re-running a simulation. Quarto must be installed separately and available
    on PATH (or via ``--quarto``); PDF with the default engine also requires
    the external Typst CLI. Use ``--json`` for machine-readable artifact paths.
    """
    if bundle_path is not None and (model is not None or model_option is not None):
        _fail(
            "Specify either MODEL/--model or --bundle, not both.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    model_path: Path | None = None
    if bundle_path is None:
        model_path = _resolve_model_argument(
            model,
            model_option,
            json_output=json_output,
        )
    if output_dir is None:
        _fail(
            "An explicit --output/--output-dir directory is required.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    stoplight_thresholds: list[float] | None = None
    if stoplight_thresholds_text is not None:
        try:
            stoplight_thresholds = [
                float(item.strip())
                for item in stoplight_thresholds_text.split(",")
                if item.strip()
            ]
            if not stoplight_thresholds:
                raise ValueError("at least one threshold is required")
        except ValueError as exc:
            _fail(
                f"--stoplight-thresholds must be comma-separated numbers: {exc}",
                json_output=json_output,
                exit_code=EXIT_ERROR,
            )
    try:
        with _status_context("Rendering Quarto report...", not json_output):
            artifacts = run_report(
                model_path,
                output_dir=output_dir,
                bundle_path=bundle_path,
                formats=formats_text,
                seed=_parse_seed(seed_text),
                nsim=nsim,
                sampler=sampler,
                chunk_size=chunk_size,
                workers=workers,
                template_dir=template_dir,
                template=report_template,
                brand_file=brand_file,
                csl=csl,
                pdf_engine=pdf_engine,
                executable=execute,
                include_sensitivity=include_sensitivity,
                include_figures=include_figures,
                include_model_dag=include_model_dag,
                keep_source=keep_source,
                overwrite=overwrite,
                quarto=quarto,
                timeout=timeout,
                audience=audience,
                sections=sections,
                outputs=outputs,
                stoplight_thresholds=stoplight_thresholds,
                stoplight_tail=stoplight_tail,
            )
    except ModelSchemaError as exc:
        _fail(
            str(exc),
            json_output=json_output,
            exit_code=EXIT_ERROR,
            issues=exc.issues,
        )
    except Exception as exc:
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    report_contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    payload = {
        "status": "ok",
        "model": str(model_path) if model_path is not None else None,
        "bundle": str(bundle_path) if bundle_path is not None else None,
        "layout": report_contract.get("layout"),
        "branding": report_contract.get("branding"),
        "executable": execute,
        **artifacts.to_dict(),
    }
    if json_output:
        _write_json(payload)
        return
    console = _console()
    table = Table(title="Quarto report", show_header=False)
    table.add_column("Field", style="cyan")
    table.add_column("Value", overflow="fold")
    table.add_row("Model", str(model_path) if model_path is not None else "-")
    table.add_row("Bundle input", str(bundle_path) if bundle_path is not None else "-")
    table.add_row("Output directory", str(artifacts.output_dir))
    table.add_row("Formats", ", ".join(artifacts.rendered))
    for format_name, path in sorted(artifacts.rendered.items()):
        table.add_row(f"Rendered {format_name.upper()}", str(path))
    table.add_row("Report bundle", str(artifacts.report_json))
    table.add_row("Manifest", str(artifacts.manifest_path))
    table.add_row("Bibliography", str(artifacts.bibliography_path))
    if artifacts.project_dir is not None:
        table.add_row("Quarto source", str(artifacts.project_dir))
    table.add_row("Quarto version", str(artifacts.quarto_version or "-"))
    console.print(table)
    for format_name, path in sorted(artifacts.rendered.items()):
        console.print(f"Wrote {format_name.upper()}: {path}", markup=False)


_EXPORT_ARCHIVE_ALIASES = {
    "zip": "zip",
    "tar": "tar",
    "tar.gz": "tar.gz",
    "tar_gz": "tar.gz",
    "targz": "tar.gz",
    "tgz": "tar.gz",
    "gztar": "tar.gz",
}


def _resolve_export_formats(
    formats_text: str | None,
    archive_format: str | None,
    report_formats_text: str | None,
    *,
    json_output: bool,
) -> tuple[str | None, str]:
    archive_token: str | None = None
    report_tokens: list[str] = []
    if formats_text is not None:
        for raw_token in formats_text.split(","):
            token = raw_token.strip().lower().lstrip(".")
            if not token:
                continue
            archive_candidate = _EXPORT_ARCHIVE_ALIASES.get(token)
            if archive_candidate is not None:
                if archive_token is not None and archive_token != archive_candidate:
                    _fail(
                        "Multiple archive formats were specified in --format.",
                        json_output=json_output,
                        exit_code=EXIT_ERROR,
                    )
                archive_token = archive_candidate
            else:
                report_tokens.append(token)
    explicit_archive: str | None = None
    if archive_format is not None:
        explicit_archive = _EXPORT_ARCHIVE_ALIASES.get(archive_format.strip().lower())
        if explicit_archive is None:
            _fail(
                f"Unsupported archive format {archive_format!r}; choose zip, "
                "tar or tar.gz.",
                json_output=json_output,
                exit_code=EXIT_ERROR,
            )
    if archive_token is not None:
        if explicit_archive is not None and explicit_archive != archive_token:
            _fail(
                "The archive format in --format conflicts with --archive-format.",
                json_output=json_output,
                exit_code=EXIT_ERROR,
            )
        if explicit_archive is None:
            explicit_archive = archive_token
    if report_tokens and report_formats_text is not None:
        _fail(
            "Specify report formats with either --format/--formats or "
            "--report-formats, not both.",
            json_output=json_output,
            exit_code=EXIT_ERROR,
        )
    if report_formats_text is not None:
        report_text = report_formats_text
    elif report_tokens:
        report_text = ",".join(report_tokens)
    else:
        report_text = "html"
    return explicit_archive, report_text


@app.command("export")
def export_command(
    model: Path | None = typer.Argument(
        None,
        help="YAML model file to run and package (or pass --model).",
    ),
    model_option: Path | None = typer.Option(
        None,
        "--model",
        help="YAML model file (alternative to positional MODEL).",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "--output-dir",
        "-o",
        help=(
            "Explicit reproducibility archive path (.zip, .tar, .tar.gz) or an "
            "existing directory where the archive is created."
        ),
    ),
    formats_text: str = typer.Option(
        "html",
        "--format",
        "--formats",
        help=(
            "Report formats (html, pdf, docx, all, comma-separated) and/or an "
            "archive format token (zip, tar, tar.gz). Default: html report "
            "with archive format inferred from OUTPUT suffix (zip fallback)."
        ),
    ),
    archive_format: str | None = typer.Option(
        None,
        "--archive-format",
        "--bundle-format",
        help="Archive format: zip, tar or tar.gz (inferred from OUTPUT suffix).",
    ),
    report_formats_text: str | None = typer.Option(
        None,
        "--report-format",
        "--report-formats",
        help="Explicit report format(s) to render: html, pdf, docx or all.",
    ),
    template_dir: Path | None = typer.Option(
        None,
        "--template",
        "--template-dir",
        help="Custom Quarto template directory (copy via copy_report_template).",
    ),
    brand_file: Path | None = typer.Option(
        None,
        "--brand",
        "--brand-file",
        help="Custom Quarto brand YAML file copied as brand.yml in staging.",
    ),
    pdf_engine: str = typer.Option(
        "typst",
        "--pdf-engine",
        help="PDF engine for --format pdf: typst (default), latex, xelatex, lualatex, tectonic or pdflatex.",
    ),
    seed_text: str | None = typer.Option(
        None,
        "--seed",
        help="Seed override for the packaged simulation (integer or string).",
    ),
    nsim: int | None = typer.Option(
        None,
        "--nsim",
        min=1,
        help="Simulation count override for the packaged run.",
    ),
    sampler: str | None = typer.Option(
        None,
        "--sampler",
        "--sampling",
        help="Sampling strategy override for the packaged run.",
    ),
    chunk_size: int | None = typer.Option(
        None,
        "--chunk-size",
        min=1,
        help="Observations per simulation chunk for the packaged run.",
    ),
    workers: int | None = typer.Option(
        None,
        "--workers",
        min=1,
        help="Worker processes for independent chunks for the packaged run.",
    ),
    audience: str | None = typer.Option(
        None,
        "--audience",
        help="Report preset: consulting (default), technical or academic.",
    ),
    sections: str | None = typer.Option(
        None,
        "--sections",
        help="Comma-separated report sections (or all), overriding --audience.",
    ),
    outputs: str | None = typer.Option(
        None,
        "--outputs",
        help="Comma-separated output node names to include in report/results.",
    ),
    stoplight_thresholds_text: str | None = typer.Option(
        None,
        "--stoplight-thresholds",
        help="Comma-separated stoplight thresholds for risk bands.",
    ),
    stoplight_tail: str | None = typer.Option(
        None,
        "--stoplight-tail",
        help="Stoplight tail: upper or lower (defaults to risk tail).",
    ),
    include_report: bool = typer.Option(
        True,
        "--report/--no-report",
        help="Render the Quarto report and include its source in the package.",
    ),
    include_sensitivity: bool = typer.Option(
        True,
        "--sensitivity/--no-sensitivity",
        help="Include local sensitivity tables derived from the precomputed result.",
    ),
    include_figures: bool = typer.Option(
        True,
        "--figures/--no-figures",
        help="Include histogram/tornado figures in the report bundle.",
    ),
    include_model_dag: bool | None = typer.Option(
        None,
        "--model-dag/--no-model-dag",
        help=(
            "Include or suppress the model DAG assets and report Model structure "
            "section (defaults to model report settings/branding)."
        ),
    ),
    include_samples: bool = typer.Option(
        True,
        "--samples/--no-samples",
        help="Include results/samples.csv (disable for very large runs).",
    ),
    include_input_files: bool = typer.Option(
        True,
        "--input-files/--no-input-files",
        help="Copy permitted external input files; hashes are always included.",
    ),
    max_input_file_bytes: int = typer.Option(
        50 * 1024 * 1024,
        "--max-input-file-bytes",
        min=0,
        help="Maximum input-file size to copy (bytes); larger files are skipped with a warning.",
    ),
    input_files: list[Path] | None = typer.Option(
        None,
        "--input-file",
        help="Additional external input data file to copy into data/files/.",
    ),
    lockfile: Path | None = typer.Option(
        None,
        "--lockfile",
        help="Explicit uv.lock file to copy and use for uv export --frozen.",
    ),
    overwrite: bool = typer.Option(
        False,
        "--overwrite/--no-overwrite",
        help="Replace an existing archive only when explicitly enabled.",
    ),
    quarto: Path | None = typer.Option(
        None,
        "--quarto",
        help="Explicit Quarto CLI executable path (external binary, not a uv package).",
    ),
    timeout: float = typer.Option(
        300.0,
        "--timeout",
        min=0.1,
        help="Timeout in seconds for each Quarto render invocation.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit a machine-readable JSON result.",
    ),
) -> None:
    """Export a self-contained academic reproducibility package archive.

    One command simulates MODEL once, renders the report (default HTML), and
    creates a deterministic path-safe ``.zip``/``.tar``/``.tar.gz`` archive
    containing model YAML, run manifest, environment snapshot and
    ``uv export --frozen`` pins/lockfile, input-data hashes and permitted
    copies, result tables/samples, Quarto source and rendered report, README
    with exact ``uv``/``skrisk`` reproduction commands and expected outputs,
    citation metadata and SHA-256 checksums.

    Existing archives are protected unless ``--overwrite`` is passed. Set
    ``--no-report`` for a fast package without Quarto, ``--no-samples`` for
    large runs, ``--input-files/--no-input-files`` and
    ``--max-input-file-bytes`` to control input-data copies, and
    ``--archive-format`` or a ``--format`` token (zip/tar/tar.gz) to select
    the archive format. For example::

        skrisk export examples/models/miller.yaml --output miller.zip \
          --seed 42 --nsim 2000 --format html,pdf
    """
    model_path = _resolve_model_argument(
        model,
        model_option,
        json_output=json_output,
    )
    if output is None:
        _fail(
            "An explicit --output archive path is required.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    effective_archive_format, report_formats_text = _resolve_export_formats(
        formats_text,
        archive_format,
        report_formats_text,
        json_output=json_output,
    )
    stoplight_thresholds: list[float] | None = None
    if stoplight_thresholds_text is not None:
        try:
            stoplight_thresholds = [
                float(item.strip())
                for item in stoplight_thresholds_text.split(",")
                if item.strip()
            ]
            if not stoplight_thresholds:
                raise ValueError("at least one threshold is required")
        except ValueError as exc:
            _fail(
                f"--stoplight-thresholds must be comma-separated numbers: {exc}",
                json_output=json_output,
                exit_code=EXIT_ERROR,
            )
    try:
        with _status_context("Building reproducibility package...", not json_output):
            artifacts = run_export(
                model_path,
                output_path=output,
                seed=_parse_seed(seed_text),
                nsim=nsim,
                sampler=sampler,
                chunk_size=chunk_size,
                workers=workers,
                template_dir=template_dir,
                brand_file=brand_file,
                pdf_engine=pdf_engine,
                include_sensitivity=include_sensitivity,
                include_figures=include_figures,
                include_model_dag=include_model_dag,
                include_report=include_report,
                report_formats=report_formats_text,
                archive_format=effective_archive_format,
                include_samples=include_samples,
                include_input_files=include_input_files,
                max_input_file_bytes=max_input_file_bytes,
                input_data_files=tuple(input_files) if input_files else None,
                lockfile_path=lockfile,
                overwrite=overwrite,
                quarto=quarto,
                timeout=timeout,
                audience=audience,
                sections=sections,
                outputs=outputs,
                stoplight_thresholds=stoplight_thresholds,
                stoplight_tail=stoplight_tail,
            )
    except ModelSchemaError as exc:
        _fail(
            str(exc),
            json_output=json_output,
            exit_code=EXIT_ERROR,
            issues=exc.issues,
        )
    except Exception as exc:
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    payload = {
        "status": "ok",
        "model": str(model_path),
        **artifacts.to_dict(),
    }
    if json_output:
        _write_json(payload)
        return
    console = _console()
    table = Table(title="Reproducibility package", show_header=False)
    table.add_column("Field", style="cyan")
    table.add_column("Value", overflow="fold")
    table.add_row("Model", str(model_path))
    table.add_row("Archive", str(artifacts.archive_path))
    table.add_row("Format", artifacts.archive_format)
    table.add_row("Files", str(len(artifacts.files)))
    manifest = artifacts.package_manifest
    run_section = manifest.get("run") if isinstance(manifest, Mapping) else {}
    if isinstance(run_section, Mapping):
        table.add_row("Model hash", str((manifest.get("model") or {}).get("hash")))
        table.add_row("Result checksum", str(run_section.get("result_checksum")))
    table.add_row("Package manifest", "package-manifest.json")
    table.add_row("Checksums", "checksums.sha256")
    if artifacts.warnings:
        table.add_row("Warnings", str(len(artifacts.warnings)))
    console.print(table)
    for warning in artifacts.warnings:
        console.print(f"Warning: {warning}", style="yellow", markup=False)
    console.print(
        f"Wrote reproducibility package: {artifacts.archive_path}", markup=False
    )


def _render_sensitivity_table(artifacts: SensitivityArtifacts) -> Table:
    frame = artifacts.table
    table = Table(
        title=f"{artifacts.method.title()} sensitivity: {artifacts.output_node}",
        show_lines=False,
    )
    if artifacts.method == "sobol":
        columns = [
            ("factor", "Factor", False),
            ("first_order", "S1", True),
            ("total_effect", "ST", True),
            ("interaction_effect", "Interaction", True),
            ("first_order_std_error", "S1 SE", True),
            ("total_effect_std_error", "ST SE", True),
        ]
    elif artifacts.method == "tornado":
        columns = [
            ("factor", "Factor", False),
            ("role", "Role", False),
            ("output_low", "Output low", True),
            ("output_high", "Output high", True),
            ("swing", "Swing", True),
            ("absolute_swing", "Abs swing", True),
            ("rank", "Rank", True),
        ]
    else:
        columns = [
            ("factor", "Factor", False),
            ("role", "Role", False),
            ("spearman", "Spearman", True),
            ("pearson", "Pearson", True),
            ("src", "SRC", True),
            ("contribution_to_variance", "Variance contrib", True),
            ("conditional_expectation_swing", "Cond. swing", True),
        ]
    for key, label, _ in columns:
        table.add_column(
            label,
            justify="right" if key not in {"factor", "role"} else "left",
        )
    for _, row in frame.iterrows():
        values: list[str] = []
        for key, _, numeric in columns:
            value = row.get(key)
            values.append(
                _format_number(value)
                if numeric
                else str(value if value is not None else "-")
            )
        table.add_row(*values)
    return table


def _render_fit_table(artifacts: FitArtifacts) -> Table:
    table = Table(title="Distribution fitting results", show_lines=False)
    table.add_column("Distribution", style="cyan", no_wrap=True)
    table.add_column("Method")
    table.add_column("Parameters")
    table.add_column("AIC", justify="right")
    table.add_column("BIC", justify="right")
    table.add_column("KS p", justify="right")
    table.add_column("AD p", justify="right")
    table.add_column("Chi2 p", justify="right")
    for result in artifacts.results:
        parameters = ", ".join(
            f"{name}={_format_number(value)}"
            for name, value in result.parameters.items()
        )
        table.add_row(
            result.distribution,
            result.method,
            parameters,
            _format_number(result.aic),
            _format_number(result.bic),
            _format_number(result.ks_pvalue),
            _format_number(result.anderson_darling_pvalue),
            _format_number(result.chi_square_pvalue),
        )
    return table


def _render_scenarios_table(artifacts: ScenarioArtifacts) -> Table:
    frame = artifacts.summary_frame
    table = Table(title="Scenario comparison", show_lines=False)
    selected = [
        ("scenario", "Scenario", False),
        ("node", "Node", False),
        ("mean", "Mean", True),
        ("median", "Median", True),
        ("p05", "P05", True),
        ("p95", "P95", True),
    ]
    available = set(frame.columns)
    columns = [item for item in selected if item[0] in available]
    if not columns:
        columns = [
            ("scenario", "Scenario", False),
            ("node", "Node", False),
        ]
    for key, label, numeric in columns:
        table.add_column(
            label,
            justify="right" if numeric else "left",
            no_wrap=not numeric,
        )
    for index, row in frame.iterrows():
        values: list[str] = []
        for key, _, numeric in columns:
            value = row.get(key)
            if value is None and isinstance(index, tuple):
                if key == "scenario" and len(index) > 0:
                    value = index[0]
                elif key == "node" and len(index) > 1:
                    value = index[1]
            values.append(
                _format_number(value)
                if numeric
                else str(value if value is not None else "-")
            )
        table.add_row(*values)
    return table


@app.command("sensitivity")
def sensitivity_command(
    model: Path | None = typer.Argument(
        None,
        help="YAML model file to analyze (or pass --model).",
    ),
    model_option: Path | None = typer.Option(
        None,
        "--model",
        help="YAML model file to analyze (alternative to positional MODEL).",
    ),
    output_node: str | None = typer.Option(
        None,
        "--output-node",
        "--node",
        "--target",
        help="Output/node to analyze (defaults to the single model output).",
    ),
    method: str = typer.Option(
        "local",
        "--method",
        help="Sensitivity method: local, tornado or sobol.",
    ),
    factors_text: str | None = typer.Option(
        None,
        "--factors",
        "--factor",
        help="Comma-separated factor node names (defaults to API selection).",
    ),
    include_intermediate: bool = typer.Option(
        False,
        "--include-intermediate",
        help="Include intermediate formula/operation ancestors as factors.",
    ),
    seed_text: str | None = typer.Option(
        None,
        "--seed",
        help="Seed override (integer or string).",
    ),
    nsim: int | None = typer.Option(
        None,
        "--nsim",
        min=1,
        help="Simulation count (Sobol defaults to 1024 when omitted).",
    ),
    sampler: str | None = typer.Option(
        None,
        "--sampler",
        "--sampling",
        help="Sampling strategy (local/tornado use model default; Sobol uses sobol).",
    ),
    output_dir: Path | None = typer.Option(
        None,
        "--output",
        "--output-dir",
        "-o",
        help="Write sensitivity.json and sensitivity.csv to this directory.",
    ),
    csv_path: Path | None = typer.Option(
        None,
        "--csv",
        help="Write the sensitivity table to an explicit CSV path.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit the structured analysis result as JSON.",
    ),
) -> None:
    """Run local, tornado or global Sobol sensitivity analysis on a model.

    Uses the same simulation, sensitivity and Sobol services as the Python API.
    ``--output DIR`` writes ``sensitivity.json`` and ``sensitivity.csv``;
    ``--csv PATH`` writes an explicit CSV table; ``--json`` prints the
    structured payload to stdout.
    """
    model_path = _resolve_model_argument(
        model,
        model_option,
        json_output=json_output,
    )
    seed = _parse_seed(seed_text)
    status_enabled = not json_output
    try:
        with _status_context(
            f"Running {method} sensitivity analysis...",
            status_enabled,
        ):
            artifacts = run_sensitivity_analysis(
                model_path,
                output_node=output_node,
                method=method,
                seed=seed,
                nsim=nsim,
                sampler=sampler,
                factors=factors_text,
                include_intermediate=include_intermediate,
                output_dir=output_dir,
                csv_path=csv_path,
            )
    except ModelSchemaError as exc:
        _fail(
            str(exc),
            json_output=json_output,
            exit_code=EXIT_ERROR,
            issues=exc.issues,
        )
    except Exception as exc:
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    if json_output:
        _write_json(artifacts.payload)
        return
    console = _console()
    console.print(_render_sensitivity_table(artifacts))
    if artifacts.method == "local" and artifacts.payload.get("r_squared") is not None:
        console.print(
            f"Regression R^2: {_format_number(artifacts.payload['r_squared'])}",
            markup=False,
        )
    for warning in artifacts.payload.get("warnings") or []:
        console.print(f"Warning: {warning}", style="yellow", markup=False)
    if artifacts.json_path is not None:
        console.print(f"Wrote JSON: {artifacts.json_path}", markup=False)
    if artifacts.csv_path is not None:
        console.print(f"Wrote CSV: {artifacts.csv_path}", markup=False)


@app.command("fit")
def fit_command(
    data: Path | None = typer.Argument(
        None,
        help="CSV/TSV/JSON sample data file.",
    ),
    data_option: Path | None = typer.Option(
        None,
        "--data",
        "--input",
        help="Sample data file (alternative to positional DATA).",
    ),
    column: str | None = typer.Option(
        None,
        "--column",
        "-c",
        help="Column to fit when the data file has multiple columns.",
    ),
    candidates_text: str | None = typer.Option(
        None,
        "--candidates",
        "--candidate",
        "--distributions",
        "--distribution",
        "-d",
        help="Comma-separated candidate distributions (default: API default set).",
    ),
    method: str = typer.Option(
        "mle",
        "--method",
        help="Estimation method: mle or moments.",
    ),
    seed: int | None = typer.Option(
        None,
        "--seed",
        help="Seed for deterministic Anderson-Darling Monte Carlo p-values.",
    ),
    n_mc_samples: int = typer.Option(
        199,
        "--n-mc-samples",
        min=0,
        help="Monte Carlo samples for Anderson-Darling p-values.",
    ),
    fixed_parameters_text: str | None = typer.Option(
        None,
        "--fixed-parameters",
        help='JSON object of fixed distribution parameters (for example {\\"n\\": 10}).',
    ),
    header: bool | None = typer.Option(
        None,
        "--header/--no-header",
        help="Whether a CSV file has a header row (auto-detected when omitted).",
    ),
    delimiter: str = typer.Option(
        ",",
        "--delimiter",
        help="CSV delimiter.",
    ),
    output_dir: Path | None = typer.Option(
        None,
        "--output",
        "--output-dir",
        "-o",
        help="Write fit.json and fit.csv to this directory.",
    ),
    csv_path: Path | None = typer.Option(
        None,
        "--csv",
        help="Write the fit comparison table to an explicit CSV path.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit the structured fitting result as JSON.",
    ),
) -> None:
    """Fit candidate distributions to observed sample data.

    Reads a numeric column from CSV/TSV or JSON data, ranks candidates by AIC
    using :func:`skrisk.fit.fit_distributions`, and can export ``fit.json`` and
    ``fit.csv`` with ``--output DIR`` (or ``--csv PATH``).
    """
    if data is None and data_option is None:
        _fail(
            "A data file is required (DATA or --data).",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    if data is not None and data_option is not None and data != data_option:
        _fail(
            "Specify either positional DATA or --data/--input, not both.",
            json_output=json_output,
            exit_code=EXIT_USAGE,
        )
    data_path = data_option or data
    assert data_path is not None
    fixed_parameters: dict[str, Any] | None = None
    if fixed_parameters_text is not None:
        try:
            parsed = json.loads(fixed_parameters_text)
        except json.JSONDecodeError as exc:
            _fail(
                f"--fixed-parameters must be a JSON object: {exc}",
                json_output=json_output,
                exit_code=EXIT_ERROR,
            )
        if not isinstance(parsed, Mapping):
            _fail(
                "--fixed-parameters must be a JSON object.",
                json_output=json_output,
                exit_code=EXIT_ERROR,
            )
        fixed_parameters = dict(parsed)
    try:
        with _status_context("Fitting candidate distributions...", not json_output):
            artifacts = run_fit(
                data_path,
                column=column,
                candidates=candidates_text,
                method=method,
                seed=seed,
                n_mc_samples=n_mc_samples,
                fixed_parameters=fixed_parameters,
                header=header,
                delimiter=delimiter,
                output_dir=output_dir,
                csv_path=csv_path,
            )
    except Exception as exc:
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    if json_output:
        _write_json(artifacts.payload)
        return
    console = _console()
    console.print(_render_fit_table(artifacts))
    if artifacts.results.best is not None:
        best = artifacts.results.best
        console.print(
            f"Best fit by AIC: {best.distribution} (AIC {best.aic:,.4g})",
            style="green",
            markup=False,
        )
    for warning in artifacts.results.warnings:
        console.print(f"Warning: {warning}", style="yellow", markup=False)
    if artifacts.json_path is not None:
        console.print(f"Wrote JSON: {artifacts.json_path}", markup=False)
    if artifacts.csv_path is not None:
        console.print(f"Wrote CSV: {artifacts.csv_path}", markup=False)


@app.command("scenarios")
def scenarios_command(
    model: Path | None = typer.Argument(
        None,
        help="YAML model file to run scenarios for (or pass --model).",
    ),
    model_option: Path | None = typer.Option(
        None,
        "--model",
        help="YAML model file (alternative to positional MODEL).",
    ),
    scenarios_file: Path | None = typer.Option(
        None,
        "--scenarios",
        help="JSON/YAML scenario definitions (defaults to model declared scenarios).",
    ),
    seed_text: str | None = typer.Option(
        None,
        "--seed",
        help="Seed override (integer or string).",
    ),
    nsim: int | None = typer.Option(
        None,
        "--nsim",
        min=1,
        help="Simulation count override.",
    ),
    sampler: str | None = typer.Option(
        None,
        "--sampler",
        "--sampling",
        help="Sampling strategy override.",
    ),
    chunk_size: int | None = typer.Option(
        None,
        "--chunk-size",
        min=1,
        help="Observations per chunk.",
    ),
    workers: int = typer.Option(
        1,
        "--workers",
        min=1,
        help="Worker processes for independent chunks.",
    ),
    output_dir: Path | None = typer.Option(
        None,
        "--output",
        "--output-dir",
        "-o",
        help="Write scenarios.json, scenarios.csv and manifest.json here.",
    ),
    manifest_path: Path | None = typer.Option(
        None,
        "--manifest",
        "--manifest-path",
        help="Explicit scenario manifest path (default: OUTPUT/manifest.json).",
    ),
    csv_path: Path | None = typer.Option(
        None,
        "--csv",
        help="Write the summary comparison table to an explicit CSV path.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit the structured scenario comparison result as JSON.",
    ),
) -> None:
    """Run named scenarios declared in a model or scenarios file and compare.

    Writes ``scenarios.json``, ``scenarios.csv`` and a verifiable scenario
    ``manifest.json`` when ``--output DIR`` is supplied. Uses the same
    :func:`skrisk.scenarios.run_scenarios` service as the Python API.
    """
    model_path = _resolve_model_argument(
        model,
        model_option,
        json_output=json_output,
    )
    seed = _parse_seed(seed_text)
    try:
        with _status_context("Running scenario comparison...", not json_output):
            artifacts = run_scenario_comparison(
                model_path,
                scenarios_path=scenarios_file,
                seed=seed,
                nsim=nsim,
                sampler=sampler,
                chunk_size=chunk_size,
                workers=workers,
                output_dir=output_dir,
                manifest_path=manifest_path,
                csv_path=csv_path,
            )
    except ModelSchemaError as exc:
        _fail(
            str(exc),
            json_output=json_output,
            exit_code=EXIT_ERROR,
            issues=exc.issues,
        )
    except Exception as exc:
        if isinstance(exc, typer.Exit):
            raise
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    if json_output:
        _write_json(artifacts.payload)
        return
    console = _console()
    weights_text = ", ".join(
        f"{name}={entry.weight:g}" for name, entry in artifacts.comparison.runs.items()
    )
    normalized_text = ", ".join(
        f"{name}={entry.normalized_weight:g}"
        for name, entry in artifacts.comparison.runs.items()
    )
    console.print("Weights: " + weights_text, markup=False)
    console.print("Normalized weights: " + normalized_text, markup=False)
    console.print(_render_scenarios_table(artifacts))
    for warning in artifacts.comparison.warnings:
        console.print(f"Warning: {warning}", style="yellow", markup=False)
    if artifacts.json_path is not None:
        console.print(f"Wrote JSON: {artifacts.json_path}", markup=False)
    if artifacts.csv_path is not None:
        console.print(f"Wrote CSV: {artifacts.csv_path}", markup=False)
    if artifacts.manifest_path is not None:
        console.print(f"Wrote manifest: {artifacts.manifest_path}", markup=False)


app.command("compare", hidden=True)(scenarios_command)


@app.command("schema")
def schema_command(
    version: int = typer.Option(
        MODEL_FORMAT_VERSION,
        "--version",
        help="Model format version to print (default: 1).",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Write the schema to an explicit path instead of stdout.",
    ),
    compact: bool = typer.Option(
        False,
        "--compact",
        help="Emit compact JSON instead of pretty-printed JSON.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Emit the JSON Schema (default output; accepted for scripting symmetry).",
    ),
) -> None:
    """Print or write the generated JSON Schema for model files."""
    try:
        schema = model_schema(version)
        if compact:
            text = (
                json.dumps(
                    schema,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
                + "\n"
            )
        else:
            text = model_schema_json(version)
    except Exception as exc:
        _fail(str(exc), json_output=json_output, exit_code=EXIT_ERROR)
    if output is None:
        sys.stdout.write(text)
        return
    output_path = output.expanduser()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text, encoding="utf-8")


@app.command("replay")
def replay_command(
    manifest: Path = typer.Argument(..., help="Path to a run manifest JSON file."),
    model: Path | None = typer.Option(
        None,
        "--model",
        help="Model YAML file to replay (overrides the manifest model path).",
    ),
    strict_environment: bool = typer.Option(
        False,
        "--strict-environment",
        help="Fail when Python/platform/package/lockfile differ from the manifest.",
    ),
    no_verify: bool = typer.Option(
        False,
        "--no-verify",
        help="Re-run without enforcing model/result checksum verification.",
    ),
    json_output: bool = typer.Option(
        False,
        "--json",
        help="Print the verification report as JSON.",
    ),
) -> None:
    """Replay a run manifest and verify deterministic reproduction."""
    try:
        result = replay_manifest(
            manifest,
            model_path=model,
            verify=not no_verify,
            strict_environment=strict_environment,
        )
    except ReplayMismatchError as exc:
        if json_output and exc.diagnostics is not None:
            _write_json(exc.diagnostics)
        else:
            sys.stderr.write(f"skrisk replay: {exc}\n")
        raise typer.Exit(code=EXIT_ERROR) from None
    except Exception as exc:
        sys.stderr.write(f"skrisk replay: {exc}\n")
        raise typer.Exit(code=EXIT_ERROR) from None
    verification = getattr(result, "replay_verification", None)
    if json_output:
        if verification is not None:
            payload = verification.to_dict()
        else:
            payload = {
                "verified": None,
                "verification_enabled": False,
                "result_checksum": result.result_checksum,
            }
        _write_json(payload)
    elif verification is not None:
        sys.stdout.write(verification.summary() + "\n")
    else:
        sys.stdout.write(
            "Replay completed without verification: "
            f"result checksum {result.result_checksum}.\n"
        )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``skrisk`` CLI and return a process exit code.

    Parameters
    ----------
    argv : sequence of str, optional
        Command-line arguments without the program name. Defaults to
        ``sys.argv[1:]`` when omitted.

    Returns
    -------
    int
        ``0`` on success, ``1`` on operational/model errors and ``2`` on
        command-line usage errors.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    try:
        result = app(
            args=args,
            prog_name="skrisk",
            standalone_mode=False,
        )
    except typer.Exit as exc:
        return int(exc.exit_code)
    except typer.Abort:
        return EXIT_ERROR
    except Exception as exc:
        exit_code = getattr(exc, "exit_code", None)
        if exit_code is not None:
            message = str(exc)
            if message:
                sys.stderr.write(f"skrisk: {message}\n")
            return int(exit_code)
        sys.stderr.write(f"skrisk: {exc}\n")
        return EXIT_ERROR
    if isinstance(result, int):
        return result
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
