"""Command-line interface for scikit-risk.

The CLI is built with Typer and Rich and delegates model scaffolding,
validation, simulation, manifest writing and registry inspection to the shared
service layer in :mod:`skrisk.services`. Commands support both human-friendly
Rich output and non-interactive ``--json`` output for scripts and CI.

Stable exit codes:

- ``0``: success;
- ``1``: model validation, simulation, replay or filesystem error;
- ``2``: command-line usage error.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Sequence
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
from .exceptions import ModelSchemaError, ReplayMismatchError
from .reproducibility import replay_manifest
from .schema import MODEL_FORMAT_VERSION, model_schema, model_schema_json
from .services import (
    DEFAULT_MODEL_FILENAME,
    RunArtifacts,
    distribution_catalog,
    initialize_model_file,
    run_model_file,
    validate_model_path,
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
