"""Optional Model Context Protocol (MCP) server for local workspaces.

The server is a thin adapter over :class:`skrisk.services.ApplicationService`:
clients author portable YAML models and scikit-risk validates and simulates
them. It holds no model state; every tool reads or writes files confined to one
workspace directory. Tools return compact statistics and artifact paths, never
raw samples.

Importing this module does not require the MCP SDK; install it with
``uv sync --extra mcp``.
"""

from __future__ import annotations

import importlib.util
import re
import shutil
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import yaml

from . import __version__
from .exceptions import InvalidParameterError, SkriskError
from .scenarios import _coerce_scenarios, _positive_nsim
from .schema import loads_model, model_schema_json
from .services import (
    ApplicationService,
    RunArtifacts,
    _strict_json_value,
    create_model_document,
    list_model_templates,
    render_model_yaml,
)
from .validation import ValidationIssue

if TYPE_CHECKING:
    from mcp.server import MCPServer

__all__ = [
    "DEFAULT_MAX_NSIM",
    "McpDependencyError",
    "create_server",
    "ensure_available",
    "is_available",
    "serve",
]

DEFAULT_MAX_NSIM = 100_000
_MAX_CATEGORIES = 50
_MAX_LISTED_MODELS = 50
# Text returned to the client is limited more tightly than files that are only run.
_MAX_MODEL_TEXT_BYTES = 256 * 1024
_MAX_MODEL_FILE_BYTES = 10 * 1024 * 1024
# Only for text that is not valid YAML; see _declares_model.
_BROKEN_MODEL_MARKER = re.compile(r"^\ufeff?format_version\s*:", re.MULTILINE)

_MCP_GUIDANCE = (
    "The MCP SDK is required for `skrisk mcp`. Install the optional MCP extra "
    "with `uv sync --extra mcp` (or `pip install 'scikit-risk[mcp]'`) and try "
    "again."
)
_INSTRUCTIONS = (
    "Build and run Monte Carlo risk models with scikit-risk. Models are YAML "
    "files in the workspace; use list_models and read_model to resume existing "
    "ones. Typical flow for a new model: list_catalog for available "
    "distributions, operations and a starter model; validate_model until it is "
    "valid; save_model; run_model; then summarize_run or compare_scenarios. "
    "Always report numbers returned by these tools instead of estimating them. "
    "All paths are relative to the workspace."
)
_SUMMARY_FIELDS = (
    "scenario",
    "node",
    "kind",
    "valid_count",
    "missing_count",
    "mean",
    "std",
    "min",
    "p05",
    "p25",
    "p50",
    "p75",
    "p95",
    "max",
    "mean_ci_lower",
    "mean_ci_upper",
    "converged",
    "counts",
    "category_count",
)
_RISK_FIELDS = ("node", "unit", "tail", "var", "cvar", "warnings")


class McpDependencyError(RuntimeError):
    """Raised when the optional MCP SDK is unavailable."""


def is_available() -> bool:
    """Return whether the optional MCP SDK is importable."""
    return importlib.util.find_spec("mcp") is not None


def ensure_available() -> None:
    """Raise :class:`McpDependencyError` with install guidance if MCP is absent."""
    if not is_available():
        raise McpDependencyError(_MCP_GUIDANCE)


def _issue(issue: ValidationIssue) -> dict[str, Any]:
    return {
        "code": issue.code,
        "message": issue.message,
        "node": issue.node,
        "path": issue.path,
    }


def _compact_summary(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    compact = []
    for record in records:
        # Run summaries nest percentiles; scenario summaries flatten them.
        merged = {**record, **(record.get("percentiles") or {})}
        counts = merged.get("counts")
        if counts is not None and len(counts) > _MAX_CATEGORIES:
            # Nearly unique labels would return the samples themselves.
            merged["counts"] = None
            merged["category_count"] = len(counts)
        # Statistics that do not apply to a node (such as categorical means) are None.
        compact.append(
            {key: merged[key] for key in _SUMMARY_FIELDS if merged.get(key) is not None}
        )
    return _strict_json_value(compact)


def _first_paragraph(text: str) -> str:
    return " ".join(text.split("\n\n", 1)[0].split())


@contextmanager
def _claimed_run_directory(
    service: ApplicationService, path: str, output_dir: str | None
) -> Iterator[Path]:
    """Yield an empty directory for one run, undoing its creation on failure.

    Callers must serialize claims. Only directories created here are removed:
    others may write to one that already existed, so its content is kept.
    """
    if output_dir is not None:
        target = service.resolve_path(output_dir)
        if target.is_dir() and any(target.iterdir()):
            raise InvalidParameterError(
                f"Output directory {output_dir!r} is not empty; choose another one "
                "or omit output_dir."
            )
    else:
        parent = service.resolve_path("runs")
        stem = Path(path).stem
        index = 1
        while (target := parent / f"{stem}-{index:03d}").exists():
            index += 1
    missing = [item for item in (target, *target.parents) if not item.exists()]
    created: list[Path] = []
    try:
        for directory in reversed(missing):
            directory.mkdir()
            created.append(directory)
        yield target
    except BaseException as exc:
        # A cleanup failure must not hide the original error.
        try:
            if target in created:
                shutil.rmtree(target)
                created.remove(target)
            elif target.is_dir() and any(target.iterdir()):
                exc.add_note(
                    f"Nothing was deleted from {target.name!r}, which may contain "
                    "partial files from this run."
                )
            for directory in reversed(created):
                if any(directory.iterdir()):
                    break
                directory.rmdir()
        except OSError as cleanup_error:
            exc.add_note(f"Partial files could not be removed: {cleanup_error}")
        raise


def _declares_model(text: str) -> bool:
    """Return whether format_version is a top-level key of the YAML document."""
    try:
        # Composing builds no objects, so unknown tags and duplicate keys are fine.
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except (yaml.YAMLError, RecursionError):
        # Models with syntax errors can still be read in order to repair them.
        return _BROKEN_MODEL_MARKER.search(text) is not None
    return isinstance(root, yaml.MappingNode) and any(
        key.value == "format_version" for key, _ in root.value
    )


def create_server(
    workspace_root: str | Path | None = None,
    *,
    max_nsim: int = DEFAULT_MAX_NSIM,
) -> MCPServer:
    """Create an MCP server confined to a workspace directory.

    Parameters
    ----------
    workspace_root : str or pathlib.Path, optional
        Directory that confines every model and run path. Defaults to the
        current working directory.
    max_nsim : int, default 100_000
        Maximum simulations per tool call. Scenario comparisons count the total
        across scenarios.

    Returns
    -------
    mcp.server.MCPServer
        Configured server, ready for ``run()`` or an in-memory client.

    Raises
    ------
    McpDependencyError
        If the optional MCP SDK is not installed.
    InvalidParameterError
        If ``max_nsim`` is not a positive integer.
    """
    ensure_available()
    try:
        from mcp.server import MCPServer
        from mcp.server.mcpserver.exceptions import ToolError
        from mcp.types import ToolAnnotations
    except ImportError as exc:
        # An SDK outside the supported range, or one that cannot load.
        raise McpDependencyError(f"{_MCP_GUIDANCE} ({exc})") from exc

    if isinstance(max_nsim, bool) or not isinstance(max_nsim, int) or max_nsim <= 0:
        raise InvalidParameterError("max_nsim must be a positive integer.")

    service = ApplicationService(workspace_root)
    server = MCPServer(
        "scikit-risk",
        instructions=_INSTRUCTIONS,
        version=__version__,
        log_level="WARNING",
    )
    # The SDK runs tools on worker threads. Checking a target and writing to it
    # must be one step so that parallel calls cannot overwrite each other or
    # replace a model between its limit check and its run.
    write_lock = threading.Lock()
    read_only = ToolAnnotations(read_only_hint=True, open_world_hint=False)

    @contextmanager
    def tool_errors() -> Iterator[None]:
        """Turn anticipated library failures into messages the client can read."""
        try:
            yield
        except (
            SkriskError,
            ValueError,
            TypeError,
            LookupError,
            ArithmeticError,
            RuntimeError,
            OSError,
        ) as exc:
            message = str(exc) or type(exc).__name__
            notes = getattr(exc, "__notes__", [])
            raise ToolError(" ".join([message, *notes])) from exc

    def relative(path: Path) -> str:
        return path.resolve().relative_to(service.workspace_root).as_posix()

    def check_budget(total: int) -> None:
        if total > max_nsim:
            raise InvalidParameterError(
                f"Requested {total} simulations, above this server's limit of "
                f"{max_nsim}. Lower nsim or restart the server with a higher "
                "--max-nsim."
            )

    def read_model_text(path: str, max_bytes: int) -> tuple[Path, str]:
        """Read a model file, refusing other YAML before any parser quotes it."""
        source = service.resolve_path(
            path,
            must_exist=True,
            expect="file",
            allowed_suffixes=(".yaml", ".yml"),
            max_bytes=max_bytes,
        )
        text = source.read_text(encoding="utf-8")
        if not _declares_model(text):
            raise InvalidParameterError(
                f"{path!r} is not a scikit-risk model: it does not declare "
                "format_version."
            )
        return source, text

    def run_files(artifacts: RunArtifacts) -> dict[str, str]:
        paths = {
            "manifest": artifacts.manifest_path,
            "results": artifacts.results_path,
            "summary": artifacts.summary_path,
            "samples": artifacts.samples_path,
            "all_samples": artifacts.all_samples_path,
        }
        return {
            name: relative(path)
            for name, path in paths.items()
            if path is not None and path.is_file()
        }

    @server.tool(annotations=read_only)
    def list_catalog() -> dict[str, Any]:
        """List distributions and operations, plus a starter model in YAML.

        Call this before writing a model: it gives the exact distribution and
        parameter names and a valid YAML document to adapt.
        """
        with tool_errors():
            return {
                "distributions": [
                    {
                        "name": item["name"],
                        "description": _first_paragraph(item["description"]),
                        "parameters": item["parameters"],
                        "supports_truncation": item["supports_truncation"],
                    }
                    for item in service.distribution_catalog()
                ],
                "operations": service.operation_catalog(),
                "starter_model_yaml": render_model_yaml(
                    create_model_document("starter").model
                ),
            }

    @server.tool(annotations=read_only)
    def list_models() -> dict[str, Any]:
        """List YAML files saved in the workspace, most recent first.

        valid is false for broken models and for YAML files that are not
        scikit-risk models. truncated is true when older files were left out.
        """
        with tool_errors():
            entries = service.list_workspace_models(limit=_MAX_LISTED_MODELS + 1)
            return {
                "models": [
                    {
                        "path": entry.relative_path,
                        "title": entry.title,
                        "valid": entry.valid,
                    }
                    for entry in entries[:_MAX_LISTED_MODELS]
                ],
                "truncated": len(entries) > _MAX_LISTED_MODELS,
            }

    @server.tool(annotations=read_only)
    def read_model(path: str) -> dict[str, Any]:
        """Return the YAML of a saved model and its validation result.

        Read a model before changing it, then pass the edited YAML to save_model
        with overwrite=true. Invalid models can be read in order to repair them.
        """
        with tool_errors():
            source, text = read_model_text(path, _MAX_MODEL_TEXT_BYTES)
            report = service.validate_model_text(text)
            return {
                "path": relative(source),
                "model_yaml": text,
                "valid": report.is_valid,
                "errors": [_issue(item) for item in report.errors],
                "warnings": [_issue(item) for item in report.warnings],
            }

    @server.tool(annotations=read_only)
    def validate_model(model_yaml: str) -> dict[str, Any]:
        """Validate model YAML without writing files.

        Returns located errors and warnings; fix every error before saving.
        """
        with tool_errors():
            report = service.validate_model_text(model_yaml)
            return {
                "valid": report.is_valid,
                "errors": [_issue(item) for item in report.errors],
                "warnings": [_issue(item) for item in report.warnings],
            }

    @server.tool(
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=True, open_world_hint=False
        )
    )
    def save_model(
        path: str, model_yaml: str, overwrite: bool = False
    ) -> dict[str, Any]:
        """Validate model YAML and save it to a .yaml file in the workspace.

        Invalid models are never written, and an existing file is kept unless
        overwrite is true. The file is stored in canonical form, so YAML
        comments are not preserved.
        """
        with tool_errors():
            report = service.validate_model_text(model_yaml)
            if not report.is_valid:
                report.raise_for_errors()
            model = loads_model(model_yaml)
            with write_lock:
                document = service.save_model(model, path, overwrite=overwrite)
            return {
                "path": relative(document.path),
                "model_hash": document.model_hash,
                "nodes": list(document.nodes),
                "outputs": list(document.outputs),
                "warnings": [_issue(item) for item in document.validation.warnings],
            }

    @server.tool(
        annotations=ToolAnnotations(
            read_only_hint=False, destructive_hint=False, open_world_hint=False
        )
    )
    def run_model(
        path: str,
        output_dir: str | None = None,
        nsim: int | None = None,
        seed: int | str | None = None,
    ) -> dict[str, Any]:
        """Simulate a saved model and return summary statistics per output.

        nsim and seed default to the model's own settings. Samples and the
        reproducibility manifest are written to output_dir, which must be new or
        empty; by default a new runs/<model>-NNN directory is created.
        """
        with tool_errors():
            # Hold the lock from the limit check on: the service reads the file again.
            with write_lock:
                read_model_text(path, _MAX_MODEL_FILE_BYTES)
                model = service.open_model(path).model
                check_budget(model.nsim if nsim is None else nsim)
                with _claimed_run_directory(service, path, output_dir) as target:
                    artifacts = service.run_model(
                        path, output_dir=target, seed=seed, nsim=nsim
                    )
            return {
                "output_dir": relative(artifacts.output_dir),
                "seed": artifacts.manifest["seed"],
                "nsim": artifacts.manifest["nsim"],
                "model_hash": artifacts.manifest.get("model_hash"),
                "result_checksum": artifacts.manifest["result_checksum"],
                "summary": _compact_summary(artifacts.result.summary().to_records()),
                "files": run_files(artifacts),
            }

    @server.tool(annotations=read_only)
    def summarize_run(
        output_dir: str,
        nodes: list[str] | None = None,
        confidence_levels: list[float] | None = None,
        tail: Literal["upper", "lower"] = "upper",
        thresholds: list[float] | None = None,
    ) -> dict[str, Any]:
        """Summarize a finished run: statistics, VaR/CVaR and probabilities.

        Use tail="upper" when large values are bad (costs) and tail="lower" when
        small values are bad (profits). For each threshold the result includes
        the probability of being above it and of being at or below it. nodes
        defaults to the model outputs and confidence_levels to [0.95]. Categorical
        nodes report category counts, or only category_count when there are
        more than 50 categories.
        """
        with tool_errors():
            artifacts = service.open_run(output_dir)
            result = artifacts.result
            records = result.summary(nodes=nodes or None).to_records()
            numeric = [
                record["node"] for record in records if record.get("mean") is not None
            ]
            risk_records = (
                result.risk_metrics(
                    nodes=numeric,
                    confidence_levels=confidence_levels or [0.95],
                    tail=tail,
                ).to_records()
                if numeric
                else []
            )
            return {
                "seed": artifacts.manifest.get("seed"),
                "nsim": artifacts.manifest.get("nsim"),
                "summary": _compact_summary(records),
                "risk_metrics": _strict_json_value(
                    [
                        {key: record[key] for key in _RISK_FIELDS if key in record}
                        for record in risk_records
                    ]
                ),
                "probabilities": [
                    {
                        "node": node,
                        "threshold": threshold,
                        "p_above": float(
                            result.exceedance_probability(node, threshold)
                        ),
                        "p_at_or_below": float(result.cdf(node, threshold)),
                    }
                    for node in numeric
                    for threshold in thresholds or []
                ],
            }

    @server.tool(annotations=read_only)
    def compare_scenarios(
        path: str,
        scenarios: dict[str, dict[str, Any]] | None = None,
        nsim: int | None = None,
        seed: int | str | None = None,
    ) -> dict[str, Any]:
        """Run what-if scenarios for a saved model and compare its outputs.

        Uses the scenarios declared in the model file unless scenarios is given,
        for example {"base": {}, "high_price": {"inputs": {"price": 12}}}. No
        files are written. The simulation limit applies to the total across
        scenarios.
        """
        with tool_errors():
            with write_lock:
                read_model_text(path, _MAX_MODEL_FILE_BYTES)
                model = service.open_model(path).model
                selected = model.declared_scenarios if scenarios is None else scenarios
                if selected:
                    default_nsim = model.nsim if nsim is None else nsim
                    check_budget(
                        sum(
                            _positive_nsim(scenario.settings.get("nsim", default_nsim))
                            for scenario in _coerce_scenarios(model, selected)
                        )
                    )
                payload = service.compare_scenarios(
                    path, scenarios=scenarios, nsim=nsim, seed=seed
                ).payload
            return {
                "scenario_names": payload["scenario_names"],
                "scenarios": payload["scenarios"],
                "summary": _compact_summary(payload["summary"]),
                "warnings": payload["warnings"],
            }

    @server.resource(
        "skrisk://schema",
        name="model-schema",
        description="JSON Schema of the portable model format.",
        mime_type="application/schema+json",
    )
    def schema_resource() -> str:
        return model_schema_json()

    def add_example(key: str, title: str, description: str) -> None:
        @server.resource(
            f"skrisk://examples/{key}",
            name=f"example-{key}",
            title=title,
            description=description or title,
            mime_type="application/yaml",
        )
        def example_resource() -> str:
            return render_model_yaml(create_model_document(key).model)

    for template in list_model_templates():
        add_example(template.key, template.title, template.description)

    return server


def serve(
    workspace_root: str | Path | None = None,
    *,
    max_nsim: int = DEFAULT_MAX_NSIM,
) -> None:
    """Serve one workspace over stdio until the client disconnects.

    Parameters
    ----------
    workspace_root : str or pathlib.Path, optional
        Existing workspace directory. Defaults to the current working directory.
    max_nsim : int, default 100_000
        Maximum simulations per tool call.

    Raises
    ------
    NotADirectoryError
        If the workspace does not exist or is not a directory.
    """
    if workspace_root is not None and not Path(workspace_root).expanduser().is_dir():
        raise NotADirectoryError(f"Workspace directory not found: {workspace_root}")
    create_server(workspace_root, max_nsim=max_nsim).run("stdio")
