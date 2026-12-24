"""Shared service layer for CLI commands and Python workflows.

The command-line interface delegates model scaffolding, validation, execution,
artifact writing, registry listing, sensitivity analysis, distribution fitting
and scenario comparison to these functions. Services perform filesystem and
simulation/analysis work and never print; presentation, Rich progress and
exit-code handling belong to :mod:`skrisk.cli`.
"""

from __future__ import annotations

import dataclasses
import inspect
import io
import json
import math
import numbers
import os
import re
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from .data import load_data
from .distributions import DISTRIBUTION_REGISTRY, Normal
from .exceptions import InvalidParameterError, ModelSchemaError
from .export import samples_dataframe
from .fit import DEFAULT_CANDIDATES, FitResults, fit_distributions
from .model import Model
from .reporting import (
    ReportArtifacts,
    _normalize_layout,
    _preflight_report_render,
    _resolve_template_selection,
    load_report_bundle,
    render_report,
    render_report_bundle,
)
from .reproducibility import (
    ReproducibilityPackageArtifacts,
    _strict_json_value,
    export_reproducibility_package,
    write_run_manifest,
)
from .results import SimulationResult
from .sampling import normalize_sampler
from .scenarios import ScenarioComparison, run_scenarios
from .schema import (
    dump_model,
    dumps_model,
    load_model,
    loads_model,
    model_to_dict,
    validate_model_dict,
    validate_model_file,
)
from .sensitivity import sensitivity_analysis, tornado_data
from .sobol import sobol_indices
from .validation import ValidationReport

__all__ = [
    "DEFAULT_MODEL_FILENAME",
    "ApplicationService",
    "FitArtifacts",
    "ModelDocument",
    "ModelTemplate",
    "ModelWorkspaceEntry",
    "ResultSummary",
    "RunArtifacts",
    "ScenarioArtifacts",
    "SensitivityArtifacts",
    "create_model_document",
    "distribution_catalog",
    "duplicate_model_document",
    "export_model_yaml",
    "import_model_document",
    "initialize_model_file",
    "list_model_templates",
    "list_workspace_models",
    "metadata_editor_fields",
    "open_model_file",
    "render_model_yaml",
    "resolve_safe_path",
    "save_model_document",
    "update_model_metadata",
    "validate_model_object",
    "validate_model_yaml",
    "run_export",
    "run_fit",
    "run_model_file",
    "run_report",
    "run_scenario_comparison",
    "run_sensitivity_analysis",
    "summarize_result",
    "validate_model_path",
]

DEFAULT_MODEL_FILENAME = "model.yaml"
ProgressCallback = Callable[[Any], None]
_SAFE_PATH_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")
_MODEL_SUFFIXES = (".yaml", ".yml")


@dataclass(frozen=True)
class ModelDocument:
    """Opened portable model document and its validated metadata.

    Attributes
    ----------
    path : pathlib.Path
        Resolved model file path inside the application workspace.
    model : skrisk.model.Model
        Validated model object ready for simulation.
    validation : skrisk.validation.ValidationReport
        Validation report for the model file.
    metadata : dict
        JSON-safe copy of model metadata.
    model_hash : str
        Canonical model hash.
    format_version : int
        Model format version.
    schema_version : int
        Model schema version.
    nodes : tuple of str
        Model node names in declaration order.
    outputs : tuple of str
        Declared output node names.
    size_bytes : int
        Model file size in bytes.
    """

    path: Path
    model: Model
    validation: ValidationReport
    metadata: dict[str, Any]
    model_hash: str
    format_version: int
    schema_version: int
    nodes: tuple[str, ...]
    outputs: tuple[str, ...]
    size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe summary of the opened model."""
        return _strict_json_value(
            {
                "path": str(self.path),
                "metadata": self.metadata,
                "model_hash": self.model_hash,
                "format_version": self.format_version,
                "schema_version": self.schema_version,
                "nodes": list(self.nodes),
                "outputs": list(self.outputs),
                "size_bytes": self.size_bytes,
                "valid": self.validation.is_valid,
                "errors": [str(issue) for issue in self.validation.errors],
                "warnings": [str(issue) for issue in self.validation.warnings],
            }
        )


@dataclass(frozen=True)
class ModelWorkspaceEntry:
    """A readable YAML model file discovered in a workspace directory.

    Attributes
    ----------
    relative_path : str
        POSIX path relative to the workspace root.
    path : pathlib.Path
        Resolved file path inside the workspace.
    name : str
        File name.
    title : str or None
        Model metadata title/name when the file loads successfully.
    valid : bool
        Whether the file loads and passes model/schema validation.
    modified_at : float
        File modification timestamp (seconds since epoch).
    size_bytes : int
        File size in bytes.
    """

    relative_path: str
    path: Path
    name: str
    title: str | None
    valid: bool
    modified_at: float
    size_bytes: int

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe workspace entry summary."""
        return _strict_json_value(
            {
                "relative_path": self.relative_path,
                "path": str(self.path),
                "name": self.name,
                "title": self.title,
                "valid": self.valid,
                "modified_at": self.modified_at,
                "size_bytes": self.size_bytes,
            }
        )


@dataclass(frozen=True)
class ModelTemplate:
    """A model template that can be loaded into an unsaved editor draft.

    Attributes
    ----------
    key : str
        Stable template identifier used by :func:`create_model_document`.
    title : str
        Human-readable template title.
    description : str
        Template description shown in the UI.
    source : str
        Source label/path (``built-in`` for the starter model).
    default_filename : str
        Suggested workspace-relative YAML filename.
    """

    key: str
    title: str
    description: str
    source: str
    default_filename: str

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe template summary."""
        return _strict_json_value(
            {
                "key": self.key,
                "title": self.title,
                "description": self.description,
                "source": self.source,
                "default_filename": self.default_filename,
            }
        )


@dataclass(frozen=True)
class ResultSummary:
    """UI-independent summary of a completed simulation result.

    Attributes
    ----------
    result : skrisk.results.SimulationResult
        Original simulation result object.
    summary : tuple of dict
        JSON-safe summary-statistics records for selected output nodes.
    risk_metrics : tuple of dict
        JSON-safe VaR/CVaR records for selected output nodes.
    sensitivity : tuple of dict
        JSON-safe local sensitivity records (empty when disabled).
    manifest : dict
        Run manifest captured for the result.
    metadata : dict
        JSON-safe result metadata.
    """

    result: SimulationResult
    summary: tuple[dict[str, Any], ...]
    risk_metrics: tuple[dict[str, Any], ...]
    sensitivity: tuple[dict[str, Any], ...]
    manifest: dict[str, Any]
    metadata: dict[str, Any]

    @property
    def outputs(self) -> tuple[str, ...]:
        """Output node names included in this result."""
        return tuple(str(name) for name in self.result.output_names)

    @property
    def seed(self) -> Any:
        """Simulation seed recorded in the manifest."""
        return self.manifest.get("seed")

    @property
    def nsim(self) -> int | None:
        """Simulation count recorded in the manifest."""
        value = self.manifest.get("nsim")
        return int(value) if value is not None else None

    @property
    def model_hash(self) -> str | None:
        """Model hash recorded in the manifest."""
        value = self.manifest.get("model_hash")
        return str(value) if value is not None else None

    @property
    def result_checksum(self) -> str | None:
        """Result checksum recorded in the manifest."""
        value = self.manifest.get("result_checksum")
        return str(value) if value is not None else None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe summary payload for UI/CLI presentation."""
        return _strict_json_value(
            {
                "outputs": list(self.outputs),
                "seed": self.seed,
                "nsim": self.nsim,
                "model_hash": self.model_hash,
                "result_checksum": self.result_checksum,
                "summary": list(self.summary),
                "risk_metrics": list(self.risk_metrics),
                "sensitivity": list(self.sensitivity),
                "manifest": self.manifest,
                "metadata": self.metadata,
            }
        )


@dataclass(frozen=True)
class RunArtifacts:
    """Files and structured data produced by :func:`run_model_file`.

    Attributes
    ----------
    output_dir : pathlib.Path
        Explicit output directory that received the run artifacts.
    manifest_path : pathlib.Path
        Path of the written JSON run manifest (normally ``manifest.json``).
    results_path : pathlib.Path
        Path of the JSON results summary (normally ``results.json``).
    summary_path : pathlib.Path
        Path of the CSV summary table (normally ``summary.csv``).
    samples_path : pathlib.Path
        Path of the CSV sample table for output nodes (normally ``samples.csv``).
    manifest : dict
        In-memory run manifest mapping.
    results_payload : dict
        In-memory JSON-safe payload written to ``results_path``.
    result : skrisk.results.SimulationResult
        Simulation result returned by the model run.
    summary_frame : pandas.DataFrame
        Summary statistics table written to ``summary_path``.
    model_path : pathlib.Path
        Source model path that was loaded and executed.
    """

    output_dir: Path
    manifest_path: Path
    results_path: Path
    summary_path: Path
    samples_path: Path
    manifest: dict[str, Any]
    results_payload: dict[str, Any]
    result: SimulationResult
    summary_frame: pd.DataFrame
    model_path: Path


@dataclass(frozen=True)
class SensitivityArtifacts:
    """Structured analytics output produced by :func:`run_sensitivity_analysis`.

    Attributes
    ----------
    method : str
        Analysis method (``"local"``, ``"sobol"`` or ``"tornado"``).
    output_node : str
        Analyzed output node name.
    payload : dict
        JSON-safe structured result payload.
    result : Any
        Library result object (``SensitivityResult``, ``SobolResult`` or
        ``TornadoResult``).
    table : pandas.DataFrame
        Tabular result written to CSV when requested.
    output_dir : pathlib.Path or None
        Explicit artifact directory, when supplied.
    json_path : pathlib.Path or None
        Written JSON artifact path, when applicable.
    csv_path : pathlib.Path or None
        Written CSV artifact path, when applicable.
    """

    method: str
    output_node: str
    payload: dict[str, Any]
    result: Any
    table: pd.DataFrame
    output_dir: Path | None = None
    json_path: Path | None = None
    csv_path: Path | None = None


@dataclass(frozen=True)
class FitArtifacts:
    """Structured fitting output produced by :func:`run_fit`.

    Attributes
    ----------
    data_path : pathlib.Path
        Input sample data file.
    column : str or None
        Selected data column, when applicable.
    n_observations : int
        Number of observations fitted.
    results : skrisk.fit.FitResults
        Ranked fitting results.
    payload : dict
        JSON-safe structured result payload.
    table : pandas.DataFrame
        Tabular fit comparison written to CSV when requested.
    output_dir : pathlib.Path or None
        Explicit artifact directory, when supplied.
    json_path : pathlib.Path or None
        Written JSON artifact path, when applicable.
    csv_path : pathlib.Path or None
        Written CSV artifact path, when applicable.
    """

    data_path: Path
    column: str | None
    n_observations: int
    results: FitResults
    payload: dict[str, Any]
    table: pd.DataFrame
    output_dir: Path | None = None
    json_path: Path | None = None
    csv_path: Path | None = None


@dataclass(frozen=True)
class ScenarioArtifacts:
    """Structured scenario output produced by :func:`run_scenario_comparison`.

    Attributes
    ----------
    comparison : skrisk.scenarios.ScenarioComparison
        Executed scenario comparison object.
    summary_frame : pandas.DataFrame
        Side-by-side summary table for scenario outputs.
    payload : dict
        JSON-safe structured result payload.
    model_path : pathlib.Path
        Source model path.
    output_dir : pathlib.Path or None
        Explicit artifact directory, when supplied.
    json_path : pathlib.Path or None
        Written JSON artifact path, when applicable.
    csv_path : pathlib.Path or None
        Written summary CSV path, when applicable.
    manifest_path : pathlib.Path or None
        Written scenario manifest path, when applicable.
    """

    comparison: ScenarioComparison
    summary_frame: pd.DataFrame
    payload: dict[str, Any]
    model_path: Path
    output_dir: Path | None = None
    json_path: Path | None = None
    csv_path: Path | None = None
    manifest_path: Path | None = None


def _normalize_model_path(path: str | Path) -> Path:
    return Path(path).expanduser()


def resolve_safe_path(
    path: str | Path,
    *,
    workspace_root: str | Path | None = None,
    must_exist: bool = False,
    expect: str | None = None,
    allowed_suffixes: Sequence[str] | None = None,
    max_bytes: int | None = None,
) -> Path:
    """Resolve a local path safely, optionally confined to a workspace root.

    Unsafe path forms (empty paths, control characters, URLs, ``..`` traversal
    components, paths escaping the workspace root, unexpected file suffixes or
    oversized files) raise :class:`~skrisk.exceptions.InvalidParameterError` or
    the corresponding filesystem error. Symlinks are resolved before checking
    workspace confinement.

    Parameters
    ----------
    path : str or pathlib.Path
        Local path to resolve. Relative paths are resolved against
        ``workspace_root`` when supplied, otherwise the current directory.
    workspace_root : str or pathlib.Path, optional
        Existing directory that confines the resolved path. When omitted only
        structural traversal/URL checks apply.
    must_exist : bool, default False
        Require the resolved path to exist.
    expect : {"file", "directory"}, optional
        Require the resolved path to be a file or directory.
    allowed_suffixes : sequence of str, optional
        Allowed case-insensitive filename endings (checked before existence
        for output paths).
    max_bytes : int, optional
        Maximum size for an existing file.

    Returns
    -------
    pathlib.Path
        Resolved absolute path.
    """
    try:
        raw = os.fspath(path)
    except TypeError as exc:
        raise InvalidParameterError("path must be a filesystem path.") from exc
    if not isinstance(raw, str) or not raw.strip():
        raise InvalidParameterError("path must be a non-empty filesystem path.")
    if "\x00" in raw or any(ord(character) < 32 for character in raw):
        raise InvalidParameterError(
            f"Unsafe path {raw!r}: control characters are not allowed."
        )
    if _SAFE_PATH_SCHEME_RE.match(raw) or raw.lower().startswith("file:"):
        raise InvalidParameterError(
            f"Unsafe path {raw!r}: URLs are not allowed; use a local workspace path."
        )
    if os.name != "nt" and re.match(r"^[A-Za-z]:[\\/]", raw):
        raise InvalidParameterError(
            f"Unsafe path {raw!r}: Windows drive paths are not allowed on this platform."
        )
    if raw.startswith("\\\\"):
        raise InvalidParameterError(
            f"Unsafe path {raw!r}: UNC network paths are not allowed."
        )
    candidate = Path(raw).expanduser()
    if any(part == ".." for part in candidate.parts):
        raise InvalidParameterError(
            f"Unsafe path {raw!r}: '..' traversal components are not allowed."
        )
    root_resolved: Path | None = None
    if workspace_root is not None:
        root = Path(workspace_root).expanduser()
        if not root.exists():
            raise FileNotFoundError(f"Workspace root not found: {root}")
        if not root.is_dir():
            raise NotADirectoryError(f"Workspace root is not a directory: {root}")
        root_resolved = root.resolve()
        raw_candidate = (
            candidate if candidate.is_absolute() else root_resolved / candidate
        )
        resolved = raw_candidate.resolve(strict=False)
        if not resolved.is_relative_to(root_resolved):
            raise InvalidParameterError(
                f"Unsafe path {raw!r}: resolves outside workspace root {root_resolved}."
            )
    else:
        raw_candidate = candidate if candidate.is_absolute() else Path.cwd() / candidate
        resolved = raw_candidate.resolve(strict=False)
    if must_exist and not resolved.exists():
        raise FileNotFoundError(f"Path not found: {resolved}")
    if expect == "file":
        if not resolved.exists():
            raise FileNotFoundError(f"File not found: {resolved}")
        if not resolved.is_file():
            raise IsADirectoryError(f"Expected a file path: {resolved}")
    elif expect == "directory":
        if not resolved.exists():
            raise FileNotFoundError(f"Directory not found: {resolved}")
        if not resolved.is_dir():
            raise NotADirectoryError(f"Expected a directory path: {resolved}")
    elif expect is not None:
        raise InvalidParameterError(
            f"Unsupported path expectation {expect!r}; choose 'file' or 'directory'."
        )
    if allowed_suffixes is not None and expect != "directory":
        suffixes = tuple(str(suffix).lower() for suffix in allowed_suffixes)
        if suffixes and not any(
            str(resolved).lower().endswith(suffix) for suffix in suffixes
        ):
            raise InvalidParameterError(
                f"Unsupported path {raw!r}; allowed suffixes: {', '.join(suffixes)}."
            )
    if max_bytes is not None and resolved.is_file():
        if max_bytes < 0:
            raise InvalidParameterError("max_bytes must be non-negative.")
        if resolved.stat().st_size > max_bytes:
            raise InvalidParameterError(
                f"Unsafe path {raw!r}: file exceeds maximum allowed size of "
                f"{max_bytes} bytes."
            )
    return resolved


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _prepare_output_paths(
    output_dir: str | Path | None,
    csv_path: str | Path | None,
    *,
    default_json: str,
    default_csv: str,
) -> tuple[Path | None, Path | None, Path | None]:
    directory: Path | None = None
    json_target: Path | None = None
    if output_dir is not None:
        directory = Path(output_dir).expanduser()
        if directory.exists() and not directory.is_dir():
            raise NotADirectoryError(f"Output path is not a directory: {directory}")
        directory.mkdir(parents=True, exist_ok=True)
        json_target = directory / default_json
    csv_target = (
        Path(csv_path).expanduser()
        if csv_path is not None
        else (directory / default_csv if directory is not None else None)
    )
    if csv_target is not None:
        if csv_target.exists() and csv_target.is_dir():
            raise IsADirectoryError(f"CSV output path is a directory: {csv_target}")
        csv_target.parent.mkdir(parents=True, exist_ok=True)
    return directory, json_target, csv_target


def _write_json_file(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            _strict_json_value(payload),
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


def _write_csv_frame(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)


def _resolve_output_node(model: Model, output_node: str | None) -> str:
    if output_node is not None:
        if output_node not in model.node_names:
            available = ", ".join(model.output_names) or "(none)"
            raise InvalidParameterError(
                f"Unknown output node {output_node!r}; available outputs: {available}."
            )
        return output_node
    outputs = model.output_names
    if len(outputs) == 1:
        return outputs[0]
    if not outputs:
        raise InvalidParameterError(
            "Model has no output nodes; add an output or specify --output-node."
        )
    raise InvalidParameterError(
        "Model has multiple outputs; specify --output-node with one of: "
        + ", ".join(outputs)
    )


def _parse_factors_text(factors: str | Sequence[str] | None) -> list[str] | None:
    if factors is None:
        return None
    if isinstance(factors, str):
        raw = [item.strip() for item in factors.split(",")]
    else:
        raw = [str(item).strip() for item in factors]
    selected = [item for item in raw if item]
    return selected or None


def _starter_model(
    *,
    name: str = "example-model",
    title: str = "Example scikit-risk model",
) -> Model:
    model = Model(
        seed=42,
        nsim=1_000,
        metadata={
            "name": name,
            "title": title,
            "description": "Starter model created by skrisk init.",
            "assumptions": [
                "Replace the example input, distribution and output with your model."
            ],
        },
    )
    model.add_input("unit_price", 25.0, "Price per unit")
    model.add_distribution(
        "demand",
        Normal(mu=1_000.0, sigma=100.0, lower=0.0),
        description="Units demanded per period (truncated below zero)",
    )
    model.add_output_formula(
        "revenue",
        "unit_price * demand",
        description="Revenue = unit_price * demand",
    )
    return model


def initialize_model_file(
    path: str | Path = DEFAULT_MODEL_FILENAME,
    *,
    name: str = "example-model",
    title: str = "Example scikit-risk model",
    force: bool = False,
) -> Path:
    """Create a valid starter YAML model file.

    Parameters
    ----------
    path : path-like, default "model.yaml"
        Destination YAML file path. Parent directories are created.
    name : str, default "example-model"
        Model metadata ``name``.
    title : str, default "Example scikit-risk model"
        Model metadata ``title``.
    force : bool, default False
        Overwrite an existing destination file.

    Returns
    -------
    pathlib.Path
        Path of the written model file.

    Raises
    ------
    FileExistsError
        If ``path`` exists and ``force`` is false.
    IsADirectoryError
        If ``path`` points to an existing directory.
    """
    target = _normalize_model_path(path)
    if target.exists():
        if target.is_dir():
            raise IsADirectoryError(f"Model destination is a directory: {target}")
        if not force:
            raise FileExistsError(
                f"Refusing to overwrite existing model file {target}; pass --force."
            )
    model = _starter_model(name=name, title=title)
    dump_model(model, target)
    return target


def validate_model_path(path: str | Path) -> ValidationReport:
    """Validate a model file using the same loader/schema as the Python API.

    Parameters
    ----------
    path : path-like
        YAML model file to validate.

    Returns
    -------
    skrisk.validation.ValidationReport
        Collected errors and warnings, including node and document paths.
    """
    return validate_model_file(_normalize_model_path(path))


def open_model_file(
    path: str | Path,
    *,
    workspace_root: str | Path | None = None,
    max_bytes: int | None = 10 * 1024 * 1024,
) -> ModelDocument:
    """Open and validate a portable YAML model for application services.

    Parameters
    ----------
    path : str or pathlib.Path
        YAML model path. Relative paths resolve against ``workspace_root`` when
        provided; unsafe paths are rejected by :func:`resolve_safe_path`.
    workspace_root : str or pathlib.Path, optional
        Workspace directory confining the model path.
    max_bytes : int, optional
        Maximum allowed model file size in bytes (default 10 MiB).

    Returns
    -------
    ModelDocument
        Validated model, metadata, hash, node/output names and validation
        report.

    Raises
    ------
    FileNotFoundError, IsADirectoryError, InvalidParameterError
        For missing, non-file or unsafe paths.
    ModelSchemaError, ModelValidationError
        If the model fails loading/validation.
    """
    resolved = resolve_safe_path(
        path,
        workspace_root=workspace_root,
        must_exist=True,
        expect="file",
        allowed_suffixes=_MODEL_SUFFIXES,
        max_bytes=max_bytes,
    )
    report = validate_model_file(resolved)
    if not report.is_valid:
        report.raise_for_errors()
    model = load_model(resolved)
    return ModelDocument(
        path=resolved,
        model=model,
        validation=report,
        metadata=_strict_json_value(dict(model.metadata)),
        model_hash=model.model_hash,
        format_version=model.format_version,
        schema_version=model.schema_version,
        nodes=tuple(model.node_names),
        outputs=tuple(model.output_names),
        size_bytes=resolved.stat().st_size,
    )


def _metadata_string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [line.strip() for line in value.splitlines() if line.strip()]
    if isinstance(value, Mapping):
        raise InvalidParameterError("metadata list fields must be text or a sequence.")
    if isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        items = [str(item).strip() for item in value if item is not None]
        return [item for item in items if item]
    text = str(value).strip()
    return [text] if text else []


def metadata_editor_fields(metadata: Mapping[str, Any]) -> dict[str, str]:
    """Return editor-friendly text values for editable model metadata.

    Parameters
    ----------
    metadata : mapping
        Model metadata mapping loaded from a model or document.

    Returns
    -------
    dict of str to str
        Values for ``title``, ``description``, ``authors``, ``assumptions``
        and ``citations``. List fields are newline-separated.
    """
    authors_value = metadata.get("authors", metadata.get("author"))
    return {
        "title": str(metadata.get("title") or ""),
        "description": str(metadata.get("description") or ""),
        "authors": "\n".join(_metadata_string_list(authors_value)),
        "assumptions": "\n".join(_metadata_string_list(metadata.get("assumptions"))),
        "citations": "\n".join(_metadata_string_list(metadata.get("citations"))),
    }


def update_model_metadata(
    model: Model,
    *,
    title: str | None = None,
    description: str | None = None,
    authors: str | Sequence[str] | None = None,
    assumptions: str | Sequence[str] | None = None,
    citations: str | Sequence[str] | None = None,
) -> Model:
    """Return a cloned model with edited metadata while preserving all else.

    Only the supplied fields are updated (``None`` preserves the existing
    field). Text fields set to an empty string are removed; list fields set to
    an empty string/sequence remove the corresponding metadata key. Other
    metadata keys, nodes, correlations, scenarios and report settings are
    preserved without loss.

    Parameters
    ----------
    model : Model
        Model to clone and edit.
    title, description : str, optional
        Replacement text metadata values.
    authors, assumptions, citations : str or sequence of str, optional
        Replacement list metadata. Strings are split into non-empty lines;
        sequences are normalized into lists of non-empty strings.

    Returns
    -------
    Model
        Edited clone; the original model is unchanged.
    """
    if not isinstance(model, Model):
        raise InvalidParameterError("update_model_metadata expects a Model instance.")
    cloned = model.clone()
    metadata = dict(cloned.metadata)
    if title is not None:
        value = str(title).strip()
        if value:
            metadata["title"] = value
        else:
            metadata.pop("title", None)
    if description is not None:
        value = str(description).strip()
        if value:
            metadata["description"] = value
        else:
            metadata.pop("description", None)
    if authors is not None:
        items = _metadata_string_list(authors)
        metadata.pop("author", None)
        if items:
            metadata["authors"] = items
        else:
            metadata.pop("authors", None)
    if assumptions is not None:
        items = _metadata_string_list(assumptions)
        if items:
            metadata["assumptions"] = items
        else:
            metadata.pop("assumptions", None)
    if citations is not None:
        items = _metadata_string_list(citations)
        if items:
            metadata["citations"] = items
        else:
            metadata.pop("citations", None)
    cloned.metadata = metadata
    return cloned


def validate_model_object(model: Model) -> ValidationReport:
    """Validate an in-memory model graph and portable schema representation."""
    if not isinstance(model, Model):
        raise InvalidParameterError("validate_model_object expects a Model instance.")
    report = model.validate()
    if report.has_errors:
        return report
    try:
        data = model_to_dict(model)
    except ModelSchemaError as exc:
        if exc.report is not None:
            return exc.report
        raise
    return validate_model_dict(data)


def render_model_yaml(model: Model) -> str:
    """Serialize an in-memory model to deterministic YAML after validation."""
    report = validate_model_object(model)
    if not report.is_valid:
        report.raise_for_errors()
    return dumps_model(model)


def validate_model_yaml(data: str | bytes) -> ValidationReport:
    """Validate YAML model text/bytes without writing any file."""
    if not isinstance(data, (str, bytes, bytearray)):
        raise InvalidParameterError("Model YAML input must be text or bytes.")
    raw = bytes(data) if isinstance(data, bytearray) else data
    size = len(raw.encode("utf-8") if isinstance(raw, str) else raw)
    if size > 10 * 1024 * 1024:
        report = ValidationReport()
        report.add_error(
            "schema_validation",
            f"Model YAML input exceeds the maximum allowed size of {10 * 1024 * 1024} bytes.",
            path="$",
        )
        return report
    stream: io.StringIO | io.BytesIO
    stream = io.StringIO(raw) if isinstance(raw, str) else io.BytesIO(raw)
    return validate_model_file(stream)


def _document_from_model(
    model: Model,
    path: Path,
    *,
    validation: ValidationReport | None = None,
    size_bytes: int | None = None,
) -> ModelDocument:
    report = validation if validation is not None else validate_model_object(model)
    if size_bytes is None:
        size_bytes = path.stat().st_size if path.is_file() else 0
    return ModelDocument(
        path=path,
        model=model,
        validation=report,
        metadata=_strict_json_value(dict(model.metadata)),
        model_hash=model.model_hash,
        format_version=model.format_version,
        schema_version=model.schema_version,
        nodes=tuple(model.node_names),
        outputs=tuple(model.output_names),
        size_bytes=size_bytes,
    )


def _reference_models_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "examples" / "models"


def list_model_templates() -> tuple[ModelTemplate, ...]:
    """Return built-in starter and available reference model templates."""
    templates: list[ModelTemplate] = [
        ModelTemplate(
            key="starter",
            title="Starter model",
            description=(
                "Minimal valid model with a unit price input, truncated normal "
                "demand and revenue output."
            ),
            source="built-in",
            default_filename="new-model.yaml",
        )
    ]
    repo_root = Path(__file__).resolve().parents[1]
    models_dir = _reference_models_dir()
    if models_dir.is_dir():
        for path in sorted(models_dir.iterdir(), key=lambda item: item.name):
            if not path.is_file() or path.suffix.lower() not in _MODEL_SUFFIXES:
                continue
            try:
                model = load_model(path)
            except Exception:
                continue
            metadata = model.metadata
            title = str(metadata.get("title") or metadata.get("name") or path.stem)
            description = str(metadata.get("description") or "")
            try:
                source = path.relative_to(repo_root).as_posix()
            except ValueError:
                source = path.as_posix()
            templates.append(
                ModelTemplate(
                    key=path.stem,
                    title=title,
                    description=description,
                    source=source,
                    default_filename=path.name,
                )
            )
    return tuple(templates)


def create_model_document(
    template: str = "starter",
    *,
    path: str | Path | None = None,
    workspace_root: str | Path | None = None,
    name: str | None = None,
    title: str | None = None,
) -> ModelDocument:
    """Create an unsaved in-memory model document from a known template.

    No file is written; the caller must invoke :func:`save_model_document` for
    an explicit save. The returned document's ``path`` is the proposed target
    path inside the workspace.
    """
    template_key = str(template or "starter").strip().lower()
    aliases = {"blank": "starter", "default": "starter", "new": "starter"}
    template_key = aliases.get(template_key, template_key)
    catalog = {item.key: item for item in list_model_templates()}
    selected = catalog.get(template_key)
    if selected is None:
        raise InvalidParameterError(
            f"Unknown model template {template!r}; available templates: "
            + ", ".join(catalog)
        )
    if selected.key == "starter":
        model = _starter_model(
            name=name or "new-model",
            title=title or "Example scikit-risk model",
        )
    else:
        repo_root = Path(__file__).resolve().parents[1]
        source_path = repo_root / selected.source
        model = load_model(source_path)
    target_value = path if path is not None else selected.default_filename
    target = resolve_safe_path(
        target_value,
        workspace_root=workspace_root,
        allowed_suffixes=_MODEL_SUFFIXES,
    )
    return _document_from_model(model, target)


def import_model_document(
    data: str | bytes | bytearray,
    filename: str,
    *,
    workspace_root: str | Path | None = None,
    target_path: str | Path | None = None,
) -> ModelDocument:
    """Validate and load uploaded YAML model content without writing files."""
    raw_name = Path(str(filename or "uploaded.yaml")).name
    if not raw_name or raw_name in {".", ".."}:
        raise InvalidParameterError("Uploaded model requires a valid YAML filename.")
    if any(ord(character) < 32 for character in raw_name):
        raise InvalidParameterError(
            "Uploaded model filename contains control characters."
        )
    if Path(raw_name).suffix.lower() not in _MODEL_SUFFIXES:
        raise InvalidParameterError(
            "Uploaded model must have a .yaml or .yml filename."
        )
    if not isinstance(data, (str, bytes, bytearray)):
        raise InvalidParameterError("Uploaded model content must be text or bytes.")
    raw_bytes = (
        bytes(data)
        if isinstance(data, (bytes, bytearray))
        else str(data).encode("utf-8")
    )
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise InvalidParameterError(
            "Uploaded model exceeds the maximum allowed size of 10 MiB."
        )
    report = validate_model_yaml(raw_bytes)
    if not report.is_valid:
        report.raise_for_errors()
    text = raw_bytes.decode("utf-8")
    model = loads_model(text)
    target = resolve_safe_path(
        target_path if target_path is not None else raw_name,
        workspace_root=workspace_root,
        allowed_suffixes=_MODEL_SUFFIXES,
    )
    return _document_from_model(
        model,
        target,
        validation=report,
        size_bytes=len(raw_bytes),
    )


def _extract_model(model_or_document: Model | ModelDocument, *, action: str) -> Model:
    if isinstance(model_or_document, ModelDocument):
        return model_or_document.model
    if isinstance(model_or_document, Model):
        return model_or_document
    raise InvalidParameterError(f"{action} expects a Model or ModelDocument.")


def save_model_document(
    model_or_document: Model | ModelDocument,
    path: str | Path,
    *,
    workspace_root: str | Path | None = None,
    overwrite: bool = False,
) -> ModelDocument:
    """Validate and atomically save a model to an explicit workspace path.

    This is the only workspace model function that writes a model file. It
    refuses existing targets unless ``overwrite=True`` and writes via a
    temporary file in the target directory followed by an atomic replace so a
    failed save cannot leave a partial model.
    """
    model = _extract_model(model_or_document, action="save_model_document")
    target = resolve_safe_path(
        path,
        workspace_root=workspace_root,
        allowed_suffixes=_MODEL_SUFFIXES,
    )
    if target.exists():
        if target.is_dir():
            raise IsADirectoryError(f"Model target path is a directory: {target}")
        if not overwrite:
            raise FileExistsError(
                f"Refusing to overwrite existing model file {target}; "
                "enable overwrite explicitly."
            )
    report = validate_model_object(model)
    if not report.is_valid:
        exception = report.to_exception()
        assert exception is not None
        raise exception
    text = dumps_model(model)
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(
        prefix=".skrisk-model-",
        suffix=".tmp",
        dir=target.parent,
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temp_path, target)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise
    return open_model_file(target)


def duplicate_model_document(
    model_or_document: Model | ModelDocument,
    target_path: str | Path,
    *,
    workspace_root: str | Path | None = None,
    overwrite: bool = False,
) -> ModelDocument:
    """Duplicate a model to a different explicit workspace path."""
    target = resolve_safe_path(
        target_path,
        workspace_root=workspace_root,
        allowed_suffixes=_MODEL_SUFFIXES,
    )
    if isinstance(model_or_document, ModelDocument):
        if model_or_document.path.resolve() == target.resolve():
            raise InvalidParameterError(
                "Duplicate target path must differ from the current model path."
            )
    return save_model_document(
        model_or_document,
        target,
        workspace_root=workspace_root,
        overwrite=overwrite,
    )


def export_model_yaml(model_or_document: Model | ModelDocument) -> str:
    """Serialize the current model to YAML text for an explicit download."""
    model = _extract_model(model_or_document, action="export_model_yaml")
    return render_model_yaml(model)


def list_workspace_models(
    workspace_root: str | Path,
    *,
    limit: int = 20,
) -> tuple[ModelWorkspaceEntry, ...]:
    """List recent YAML model files confined to a workspace directory."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise InvalidParameterError("limit must be a positive integer.")
    root = Path(workspace_root).expanduser()
    if not root.exists():
        raise FileNotFoundError(f"Workspace root not found: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Workspace root is not a directory: {root}")
    root_resolved = root.resolve()
    ignored_dirs = {
        ".git",
        ".venv",
        ".pytest_cache",
        ".mypy_cache",
        ".ruff_cache",
        "__pycache__",
        "build",
        "dist",
        "node_modules",
        "out",
        "site",
    }
    candidates: list[tuple[float, Path, int]] = []
    for current, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = [
            name
            for name in dirnames
            if name not in ignored_dirs and not name.startswith(".")
        ]
        current_path = Path(current)
        for filename in filenames:
            candidate = current_path / filename
            if candidate.suffix.lower() not in _MODEL_SUFFIXES:
                continue
            try:
                resolved = candidate.resolve()
                if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
                    continue
                stat = resolved.stat()
            except OSError:
                continue
            candidates.append((stat.st_mtime, resolved, stat.st_size))
    candidates.sort(key=lambda item: (-item[0], str(item[1])))
    entries: list[ModelWorkspaceEntry] = []
    for modified_at, candidate, size_bytes in candidates[:limit]:
        valid = False
        title: str | None = None
        try:
            if size_bytes <= 10 * 1024 * 1024:
                report = validate_model_file(candidate)
                if report.is_valid:
                    model = load_model(candidate)
                    valid = True
                    title = (
                        str(
                            model.metadata.get("title")
                            or model.metadata.get("name")
                            or ""
                        ).strip()
                        or None
                    )
        except Exception:
            valid = False
            title = None
        entries.append(
            ModelWorkspaceEntry(
                relative_path=candidate.relative_to(root_resolved).as_posix(),
                path=candidate,
                name=candidate.name,
                title=title,
                valid=valid,
                modified_at=modified_at,
                size_bytes=size_bytes,
            )
        )
    return tuple(entries)


def distribution_catalog() -> list[dict[str, Any]]:
    """Return metadata for every registered distribution.

    Returns
    -------
    list of dict
        Sorted entries with ``name``, ``kind``, ``description``,
        ``parameters`` (name/required/default entries), ``parameter_names``
        and ``supports_truncation``.
    """
    catalog: list[dict[str, Any]] = []
    for name in sorted(DISTRIBUTION_REGISTRY):
        cls = DISTRIBUTION_REGISTRY[name]
        parameters: list[dict[str, Any]] = []
        parameter_names: list[str] = []
        supports_truncation = False
        for field in dataclasses.fields(cls):
            if field.name in {"lower", "upper"}:
                supports_truncation = True
                continue
            if field.name == "normalize":
                continue
            parameter_names.append(field.name)
            required = (
                field.default is dataclasses.MISSING
                and field.default_factory is dataclasses.MISSING
            )
            default: Any = None
            if not required:
                if field.default is not dataclasses.MISSING:
                    default = _strict_json_value(field.default)
            parameters.append(
                {
                    "name": field.name,
                    "required": required,
                    "default": default,
                }
            )
        description = inspect.getdoc(cls) or ""
        catalog.append(
            {
                "name": name,
                "kind": str(getattr(cls, "kind", name)),
                "description": description,
                "parameters": parameters,
                "parameter_names": parameter_names,
                "supports_truncation": supports_truncation,
            }
        )
    return catalog


def _sample_frame(result: SimulationResult) -> pd.DataFrame:
    nsim = int(result.nsim or 0)
    if nsim <= 0:
        return pd.DataFrame()
    names = list(result.output_names) or list(result.keys())
    return samples_dataframe(result, nodes=names)


def run_model_file(
    model_path: str | Path,
    *,
    output_dir: str | Path,
    seed: Any = None,
    nsim: int | None = None,
    sampler: str | None = None,
    manifest_path: str | Path | None = None,
    chunk_size: int | None = None,
    workers: int | None = None,
    progress: ProgressCallback | None = None,
) -> RunArtifacts:
    """Load, validate and run a model file, writing artifacts to a directory.

    The model is loaded with :func:`skrisk.schema.load_model` (sharing schema
    validation with the Python API) and executed with :meth:`Model.run`. The
    service writes ``manifest.json``, ``results.json``, ``summary.csv`` and
    ``samples.csv`` inside ``output_dir``.

    Parameters
    ----------
    model_path : path-like
        YAML model file to load.
    output_dir : path-like
        Explicit output directory. It is created when missing.
    seed : Any, optional
        Seed override passed to :meth:`Model.run`.
    nsim : int, optional
        Simulation count override passed to :meth:`Model.run`.
    sampler : str, optional
        Sampling strategy override (canonical name or documented alias).
    manifest_path : path-like, optional
        Explicit manifest path; defaults to ``output_dir / "manifest.json"``.
    chunk_size : int, optional
        Chunk size passed to :meth:`Model.run`.
    workers : int, optional
        Worker process count passed to :meth:`Model.run`.
    progress : callable, optional
        Progress callback receiving :class:`skrisk.engine.ProgressEvent`.
        The CLI provides Rich progress here; services never print.

    Returns
    -------
    RunArtifacts
        Paths and structured metadata for the completed run.

    Raises
    ------
    FileNotFoundError
        If the model file does not exist.
    ModelSchemaError
        If the model file is invalid.
    ModelValidationError
        If the model or sampler is invalid.
    OSError
        If the output path cannot be written.
    """
    source = _normalize_model_path(model_path)
    if not source.is_file():
        raise FileNotFoundError(f"Model file not found: {source}")
    if sampler is not None:
        normalize_sampler(sampler)
    if nsim is not None and (isinstance(nsim, bool) or int(nsim) <= 0):
        raise ValueError("nsim must be a positive integer.")
    if chunk_size is not None and (
        isinstance(chunk_size, bool) or int(chunk_size) <= 0
    ):
        raise ValueError("chunk_size must be a positive integer.")
    if workers is not None and (isinstance(workers, bool) or int(workers) <= 0):
        raise ValueError("workers must be a positive integer.")
    if manifest_path is not None and Path(manifest_path).expanduser().is_dir():
        raise IsADirectoryError(f"Manifest path is a directory: {manifest_path}")

    destination = Path(output_dir).expanduser()
    if destination.exists() and not destination.is_dir():
        raise NotADirectoryError(f"Output path is not a directory: {destination}")
    destination.mkdir(parents=True, exist_ok=True)

    model = load_model(source)
    result = model.run(
        seed=seed,
        nsim=nsim,
        sampling=sampler,
        chunk_size=chunk_size,
        workers=workers,
        progress=progress,
    )

    manifest_target = (
        Path(manifest_path).expanduser()
        if manifest_path is not None
        else destination / "manifest.json"
    )
    manifest = result.run_manifest(base_directory=manifest_target.parent)
    write_run_manifest(manifest, manifest_target)

    summary = result.summary()
    summary_frame = summary.to_dataframe()
    summary_target = destination / "summary.csv"
    summary_frame.to_csv(summary_target, index=False)
    samples_target = destination / "samples.csv"
    _sample_frame(result).to_csv(samples_target, index=False)

    results_payload = _strict_json_value(
        {
            "model": manifest.get("model", {}),
            "seed": manifest["seed"],
            "nsim": manifest["nsim"],
            "sampling_method": manifest["sampling_method"],
            "model_hash": manifest.get("model_hash"),
            "result_checksum": manifest["result_checksum"],
            "outputs": list(result.output_names),
            "nodes": list(result.keys()),
            "summary": summary.to_dict(),
            "checksums": manifest["result"]["checksums"],
        }
    )
    results_target = destination / "results.json"
    results_target.write_text(
        json.dumps(
            results_payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return RunArtifacts(
        output_dir=destination,
        manifest_path=manifest_target,
        results_path=results_target,
        summary_path=summary_target,
        samples_path=samples_target,
        manifest=manifest,
        results_payload=results_payload,
        result=result,
        summary_frame=summary_frame,
        model_path=source,
    )


def summarize_result(
    result: SimulationResult,
    *,
    nodes: str | Sequence[str] | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    risk_tail: str = "upper",
    include_sensitivity: bool = True,
    sensitivity: Any | None = None,
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
) -> ResultSummary:
    """Summarize a precomputed result without running a simulation.

    Parameters
    ----------
    result : SimulationResult
        Completed simulation result to summarize.
    nodes : str or sequence of str, optional
        Output nodes to summarize. Defaults to the result's declared outputs
        (or all result nodes when no outputs are declared).
    confidence_levels : float or sequence of float, default (0.95,)
        Confidence levels for VaR/CVaR metrics.
    risk_tail : {"upper", "lower"}, default "upper"
        Tail used for risk metrics.
    include_sensitivity : bool, default True
        Derive local sensitivity records for each summarized output when
        ``sensitivity`` is not supplied.
    sensitivity : SensitivityResult or sequence of mappings, optional
        Precomputed sensitivity result or records to include instead of
        deriving local sensitivity.
    labels, units : mapping, optional
        Display labels and units forwarded to analytics functions.

    Returns
    -------
    ResultSummary
        JSON-safe summary, risk, sensitivity, manifest and metadata payload.

    Raises
    ------
    InvalidParameterError
        If ``result`` is not a simulation result or inputs are invalid.
    """
    if not hasattr(result, "_values") or not callable(getattr(result, "summary", None)):
        raise InvalidParameterError(
            "summarize_result expects a SimulationResult-like result."
        )
    if sensitivity is not None and not include_sensitivity:
        include_sensitivity = True
    if isinstance(nodes, str):
        selected_nodes: str | tuple[str, ...] = nodes
    elif nodes is not None and isinstance(nodes, Sequence):
        selected_nodes = tuple(str(item) for item in nodes)
    elif nodes is not None:
        raise InvalidParameterError(
            "nodes must be an output name or sequence of output names."
        )
    else:
        selected_nodes = None
    summary_obj = result.summary(nodes=selected_nodes)
    risk_obj = result.risk_metrics(
        nodes=selected_nodes,
        confidence_levels=confidence_levels,
        tail=risk_tail,
        labels=labels,
        units=units,
    )
    summary_records = tuple(
        _strict_json_value(record) for record in summary_obj.to_records()
    )
    risk_records = tuple(_strict_json_value(record) for record in risk_obj.to_records())
    sensitivity_records: list[dict[str, Any]] = []
    if sensitivity is not None:
        if hasattr(sensitivity, "to_records"):
            raw_records = sensitivity.to_records()
        elif isinstance(sensitivity, Mapping):
            raw_records = [sensitivity]
        elif isinstance(sensitivity, Sequence) and not isinstance(
            sensitivity, (str, bytes, bytearray)
        ):
            raw_records = list(sensitivity)
        else:
            raise InvalidParameterError(
                "sensitivity must be a SensitivityResult or sequence of records."
            )
        sensitivity_records = [_strict_json_value(record) for record in raw_records]
    elif include_sensitivity:
        output_nodes = [str(record.get("node")) for record in summary_records]
        for output_node in output_nodes:
            sensitivity_obj = sensitivity_analysis(
                result,
                output_node,
                labels=labels,
                units=units,
            )
            sensitivity_records.extend(
                _strict_json_value(record) for record in sensitivity_obj.to_records()
            )
    manifest = _strict_json_value(result.run_manifest())
    return ResultSummary(
        result=result,
        summary=summary_records,
        risk_metrics=risk_records,
        sensitivity=tuple(sensitivity_records),
        manifest=manifest,
        metadata=_strict_json_value(dict(result.metadata)),
    )


def run_report(
    model_path: str | Path | None = None,
    *,
    output_dir: str | Path,
    bundle_path: str | Path | None = None,
    formats: Sequence[str] | str | None = None,
    seed: Any = None,
    nsim: int | None = None,
    sampler: str | None = None,
    chunk_size: int | None = None,
    workers: int | None = None,
    template_dir: str | Path | None = None,
    template: str | None = None,
    brand_file: str | Path | Mapping[str, Any] | None = None,
    csl: str | Path | Mapping[str, Any] | None = None,
    pdf_engine: str | None = None,
    executable: bool = False,
    include_sensitivity: bool = True,
    include_figures: bool = True,
    keep_source: bool = False,
    overwrite: bool = True,
    quarto: str | Path | None = None,
    timeout: float = 300.0,
    audience: str | None = None,
    sections: Sequence[str] | str | None = None,
    outputs: str | Sequence[str] | None = None,
    branding: Mapping[str, Any] | None = None,
    stoplight_thresholds: Sequence[float] | float | None = None,
    stoplight_tail: str | None = None,
    stoplight_labels: Sequence[str] | Mapping[str, str] | None = None,
) -> ReportArtifacts:
    """Run a model (or load a bundle) and render a Quarto report.

    When ``model_path`` is supplied the model is simulated once with the
    requested seed/nsim/sampling options and the resulting precomputed result
    is rendered using :func:`skrisk.reporting.render_report`. When
    ``bundle_path`` is supplied an existing ``report.json`` bundle is rendered
    without running a simulation. All requested formats (``html``, ``pdf``,
    ``docx`` or ``all``) are rendered from one staged project.

    Parameters
    ----------
    model_path : path-like, optional
        YAML model file to load and run.
    output_dir : path-like
        Explicit output directory for bundle and rendered artifacts.
    bundle_path : path-like, optional
        Existing report bundle (``report.json``) to render without a model.
    formats : str or sequence of str, optional
        Output formats: ``html``, ``pdf``, ``docx`` or ``all``. Defaults to
        ``html``; PDF uses Quarto's Typst engine unless ``pdf_engine`` selects
        LaTeX.
    seed, nsim, sampler, chunk_size, workers : optional
        Simulation overrides used when ``model_path`` is supplied.
    template_dir : path-like, optional
        Custom Quarto template directory.
    brand_file : path-like or mapping, optional
        Brand YAML file or mapping copied as ``brand.yml`` in the staging
        project.
    pdf_engine : str, optional
        PDF engine: ``typst`` (default), ``latex`` or an explicit LaTeX engine.
    include_sensitivity, include_figures : bool, default True
        Include local sensitivity tables and figures in the report bundle.
    keep_source : bool, default False
        Copy the staged Quarto source project to ``output_dir/quarto-source``.
    overwrite : bool, default True
        If false, fail when ``output_dir`` is non-empty.
    quarto : path-like, optional
        Explicit Quarto executable path.
    timeout : float, default 300.0
        Timeout in seconds for each Quarto render invocation.
    audience : {"consulting", "technical", "academic"}, optional
        Default section preset/template for the report. Defaults to consulting;
        academic selects the scholarly manuscript template.
    sections : str or sequence of str, optional
        Explicit section selection (names or comma-separated string)
        overriding the audience preset.
    outputs : str or sequence of str, optional
        Model output nodes to include in summary, risk, stoplight,
        sensitivity and figure sections.
    branding : mapping, optional
        Branding overrides merged with model metadata/report settings
        (name, logo, colors, typography, contact, footer, classification).
    template : {"report", "academic"}, optional
        Packaged template name. Defaults to ``report`` (or ``academic`` when
        ``audience="academic"``).
    csl : path-like or mapping, optional
        Optional CSL citation style for the manuscript/report bibliography.
    executable : bool, default False
        Opt-in executable academic manuscript mode. Replays the portable model
        through a Jupyter kernel in the project uv environment (requires the
        ``execute`` extra); default rendering never executes code.
    stoplight_thresholds : float or sequence of float, optional
        Strictly increasing stoplight cut points for the report.
    stoplight_tail : {"upper", "lower"}, optional
        Stoplight tail; defaults to the report risk tail.
    stoplight_labels : sequence of str or mapping, optional
        Stoplight band labels or node display labels.

    Returns
    -------
    ReportArtifacts
        Paths to the bundle, figures and rendered report(s), plus Quarto
        version and command metadata.
    """
    if model_path is None and bundle_path is None:
        raise InvalidParameterError("Specify either model_path or bundle_path.")
    if model_path is not None and bundle_path is not None:
        raise InvalidParameterError(
            "Specify either model_path or bundle_path, not both."
        )
    model_source: Path | None = None
    bundle_source: Path | None = None
    model: Model | None = None
    bundle = None
    if bundle_path is not None:
        if any(item is not None for item in (seed, nsim, sampler, chunk_size, workers)):
            raise InvalidParameterError(
                "Simulation options cannot be combined with bundle_path."
            )
        if any(
            item is not None
            for item in (
                outputs,
                branding,
                csl,
                stoplight_thresholds,
                stoplight_tail,
                stoplight_labels,
            )
        ):
            raise InvalidParameterError(
                "Output selection, branding overrides and stoplight options "
                "cannot be combined with bundle_path."
            )
        _normalize_layout(audience, sections)
        bundle_source = Path(bundle_path).expanduser()
        bundle = load_report_bundle(bundle_source)
        if template is None and audience is None:
            layout = bundle.layout
            if (
                isinstance(layout, Mapping)
                and str(layout.get("audience")) == "academic"
            ):
                template = "academic"
    else:
        assert model_path is not None
        model_source = _normalize_model_path(model_path)
        if not model_source.is_file():
            raise FileNotFoundError(f"Model file not found: {model_source}")
        if sampler is not None:
            normalize_sampler(sampler)
        if nsim is not None and (isinstance(nsim, bool) or int(nsim) <= 0):
            raise ValueError("nsim must be a positive integer.")
        if chunk_size is not None and (
            isinstance(chunk_size, bool) or int(chunk_size) <= 0
        ):
            raise ValueError("chunk_size must be a positive integer.")
        if workers is not None and (isinstance(workers, bool) or int(workers) <= 0):
            raise ValueError("workers must be a positive integer.")
        _normalize_layout(audience, sections)
        model = load_model(model_source)
    template_kind, audience = _resolve_template_selection(template, audience)
    if executable and template_kind != "academic":
        raise InvalidParameterError(
            "Executable report mode requires the academic manuscript template; "
            "pass audience='academic' or template='academic'."
        )
    (
        output_path,
        format_names,
        engine,
        _executable,
        _version,
        template_path,
        brand_source,
    ) = _preflight_report_render(
        output_dir,
        format_value=None,
        formats_value=formats,
        pdf_engine=pdf_engine,
        template_dir=template_dir,
        brand_file=brand_file,
        quarto=quarto,
        overwrite=overwrite,
        run_executable=executable,
    )
    if bundle is not None:
        return render_report_bundle(
            bundle,
            output_path,
            template_dir=template_path,
            template=template_kind,
            brand_file=brand_source,
            formats=format_names,
            pdf_engine=engine,
            quarto=quarto,
            timeout=timeout,
            overwrite=overwrite,
            keep_source=keep_source,
            audience=audience,
            sections=sections,
            executable=executable,
        )
    assert model is not None
    result = model.run(
        seed=seed,
        nsim=nsim,
        sampling=sampler,
        chunk_size=chunk_size,
        workers=workers,
    )
    return render_report(
        model,
        result,
        output_path,
        template_dir=template_path,
        template=template_kind,
        brand_file=brand_source,
        formats=format_names,
        pdf_engine=engine,
        quarto=quarto,
        timeout=timeout,
        overwrite=overwrite,
        keep_source=keep_source,
        include_sensitivity=include_sensitivity,
        include_figures=include_figures,
        audience=audience,
        sections=sections,
        outputs=outputs,
        branding=branding,
        csl=csl,
        executable=executable,
        stoplight_thresholds=stoplight_thresholds,
        stoplight_tail=stoplight_tail,
        stoplight_labels=stoplight_labels,
    )


def run_export(
    model_path: str | Path,
    *,
    output_path: str | Path | None = None,
    output_dir: str | Path | None = None,
    seed: Any = None,
    nsim: int | None = None,
    sampler: str | None = None,
    chunk_size: int | None = None,
    workers: int | None = None,
    template_dir: str | Path | None = None,
    brand_file: str | Path | Mapping[str, Any] | None = None,
    pdf_engine: str | None = None,
    include_sensitivity: bool = True,
    include_figures: bool = True,
    include_report: bool = True,
    report_formats: Sequence[str] | str | None = None,
    archive_format: str | None = None,
    include_samples: bool = True,
    include_input_files: bool = True,
    max_input_file_bytes: int | None = 50 * 1024 * 1024,
    input_data_files: Mapping[str, str | Path] | Sequence[str | Path] | None = None,
    lockfile_path: str | Path | None = None,
    overwrite: bool = False,
    quarto: str | Path | None = None,
    timeout: float = 300.0,
    audience: str | None = None,
    sections: Sequence[str] | str | None = None,
    outputs: str | Sequence[str] | None = None,
    branding: Mapping[str, Any] | None = None,
    stoplight_thresholds: Sequence[float] | float | None = None,
    stoplight_tail: str | None = None,
    stoplight_labels: Sequence[str] | Mapping[str, str] | None = None,
    progress: ProgressCallback | None = None,
) -> ReproducibilityPackageArtifacts:
    """Run a model once and export an academic reproducibility package.

    The model is simulated explicitly by this service and then passed with the
    precomputed result to
    :func:`skrisk.reproducibility.export_reproducibility_package`. The archive
    contains model YAML, run manifest, environment snapshot/requirements,
    input-data provenance, result tables/samples, Quarto source and report,
    README and citation metadata.

    Parameters
    ----------
    model_path : str or pathlib.Path
        YAML model file to load and simulate once.
    output_path : str or pathlib.Path, optional
        Explicit archive file path (``.zip``, ``.tar`` or ``.tar.gz``) or an
        existing directory.
    output_dir : str or pathlib.Path, optional
        Alias for ``output_path``; directory targets receive the generated
        ``<model-slug>-reproducibility.<ext>`` archive.
    seed, nsim, sampler, chunk_size, workers : optional
        Simulation overrides for this run.
    template_dir, brand_file, pdf_engine, include_sensitivity,
    include_figures, include_report, report_formats, quarto, timeout, audience,
    sections, outputs, branding, stoplight_thresholds, stoplight_tail,
    stoplight_labels
        Forwarded to report rendering and package export.
    archive_format : {"zip", "tar", "tar.gz"}, optional
        Explicit archive format; inferred from ``output_path`` when omitted.
    include_samples : bool, default True
        Include ``results/samples.csv``.
    include_input_files : bool, default True
        Copy permitted external input files recorded in the run manifest.
    max_input_file_bytes : int or None, default 50 MiB
        Skip larger input files while retaining their hashes/warnings.
    input_data_files : mapping or sequence, optional
        Explicit external input files to copy in addition to manifest paths.
    lockfile_path : str or pathlib.Path, optional
        Explicit ``uv.lock`` to copy/use for ``uv export --frozen``.
    overwrite : bool, default False
        Replace an existing archive only when explicitly true.
    progress : callable, optional
        Optional simulation progress callback.

    Returns
    -------
    ReproducibilityPackageArtifacts
        Archive path, format, files, checksums, package manifest and warnings.
    """
    if output_path is not None and output_dir is not None:
        raise InvalidParameterError(
            "Specify either output_path or output_dir, not both."
        )
    if output_path is None and output_dir is None:
        raise InvalidParameterError(
            "An explicit output_path or output_dir is required."
        )
    source = _normalize_model_path(model_path)
    if not source.is_file():
        raise FileNotFoundError(f"Model file not found: {source}")
    if sampler is not None:
        normalize_sampler(sampler)
    if nsim is not None and (isinstance(nsim, bool) or int(nsim) <= 0):
        raise ValueError("nsim must be a positive integer.")
    if chunk_size is not None and (
        isinstance(chunk_size, bool) or int(chunk_size) <= 0
    ):
        raise ValueError("chunk_size must be a positive integer.")
    if workers is not None and (isinstance(workers, bool) or int(workers) <= 0):
        raise ValueError("workers must be a positive integer.")
    model = load_model(source)
    result = model.run(
        seed=seed,
        nsim=nsim,
        sampling=sampler,
        chunk_size=chunk_size,
        workers=workers,
        progress=progress,
    )
    return export_reproducibility_package(
        model,
        result,
        output_path,
        output_dir=output_dir,
        template_dir=template_dir,
        brand_file=brand_file,
        pdf_engine=pdf_engine,
        quarto=quarto,
        timeout=timeout,
        include_sensitivity=include_sensitivity,
        include_figures=include_figures,
        include_report=include_report,
        report_formats=report_formats,
        archive_format=archive_format,
        include_samples=include_samples,
        include_input_files=include_input_files,
        max_input_file_bytes=max_input_file_bytes,
        input_data_files=input_data_files,
        lockfile_path=lockfile_path,
        overwrite=overwrite,
        audience=audience,
        sections=sections,
        outputs=outputs,
        branding=branding,
        stoplight_thresholds=stoplight_thresholds,
        stoplight_tail=stoplight_tail,
        stoplight_labels=stoplight_labels,
    )


def _model_summary(model: Model, source: Path) -> dict[str, Any]:
    return {
        "path": str(source),
        "hash": model.model_hash,
        "format_version": model.format_version,
    }


def run_sensitivity_analysis(
    model_path: str | Path,
    *,
    output_node: str | None = None,
    method: str = "local",
    seed: Any = None,
    nsim: int | None = None,
    sampler: str | None = None,
    factors: Sequence[str] | str | None = None,
    include_intermediate: bool = False,
    output_dir: str | Path | None = None,
    csv_path: str | Path | None = None,
    progress: ProgressCallback | None = None,
) -> SensitivityArtifacts:
    """Run local, tornado or global Sobol sensitivity analysis for a model file.

    Parameters
    ----------
    model_path : path-like
        YAML model file to load and simulate/analyze.
    output_node : str, optional
        Node to analyze. Defaults to the model's single output; required when
        the model has multiple outputs.
    method : {"local", "tornado", "sobol"}, default "local"
        Local regression/correlation sensitivity, quantile tornado data or
        global Saltelli/Jansen Sobol indices.
    seed : Any, optional
        Seed override for simulation/Sobol design.
    nsim : int, optional
        Simulation count. Local/tornado use the model ``nsim`` when omitted;
        Sobol uses 1024 when omitted.
    sampler : str, optional
        Sampling strategy override. Sobol defaults to ``"sobol"``; local and
        tornado default to the model sampler.
    factors : sequence of str or comma-separated str, optional
        Explicit factor node names.
    include_intermediate : bool, default False
        Include intermediate formula/operation ancestors as factors for local
        or tornado analysis.
    output_dir : path-like, optional
        Write ``sensitivity.json`` and ``sensitivity.csv`` here.
    csv_path : path-like, optional
        Explicit CSV output path (overrides the default CSV path).
    progress : callable, optional
        Progress callback forwarded to ``Model.run`` for local/tornado methods.

    Returns
    -------
    SensitivityArtifacts
        Structured JSON-safe payload, library result, table and written paths.
    """
    source = _normalize_model_path(model_path)
    if not source.is_file():
        raise FileNotFoundError(f"Model file not found: {source}")
    normalized_method = str(method).strip().lower()
    aliases = {
        "local": "local",
        "sensitivity": "local",
        "sobol": "sobol",
        "global": "sobol",
        "tornado": "tornado",
    }
    if normalized_method not in aliases:
        raise InvalidParameterError(
            f"Unknown sensitivity method {method!r}; choose from local, tornado or sobol."
        )
    normalized_method = aliases[normalized_method]
    model = load_model(source)
    resolved_output = _resolve_output_node(model, output_node)
    factor_list = _parse_factors_text(factors)
    if nsim is not None and (isinstance(nsim, bool) or int(nsim) <= 0):
        raise ValueError("nsim must be a positive integer.")
    if sampler is not None:
        normalize_sampler(sampler)

    output_directory, json_target, csv_target = _prepare_output_paths(
        output_dir,
        csv_path,
        default_json="sensitivity.json",
        default_csv="sensitivity.csv",
    )
    model_info = _model_summary(model, source)
    if normalized_method == "sobol":
        effective_nsim = 1024 if nsim is None else int(nsim)
        effective_sampler = "sobol" if sampler is None else sampler
        result = sobol_indices(
            model,
            resolved_output,
            factors=factor_list,
            nsim=effective_nsim,
            seed=seed,
            sampling=effective_sampler,
        )
        table = result.to_dataframe()
        payload = _strict_json_value(
            {
                "status": "ok",
                "method": "sobol",
                "model": model_info,
                "model_path": str(source),
                "model_hash": model.model_hash,
                "output": result.output,
                "factors": list(result.factors),
                "nsim": result.nsim,
                "n_evaluations": result.n_evaluations,
                "seed": result.seed,
                "sampling_method": result.sampling_method,
                "scramble": result.scramble,
                "mean": _optional_float(result.mean),
                "variance": _optional_float(result.variance),
                "results": result.to_dict(),
                "records": result.to_records(),
                "convergence": [item.to_dict() for item in result.convergence],
                "config": result.config,
                "warnings": list(result.warnings),
                "manifest": result.to_manifest(),
            }
        )
    else:
        simulation = model.run(
            seed=seed,
            nsim=nsim,
            sampling=sampler,
            progress=progress,
        )
        if normalized_method == "tornado":
            result = tornado_data(
                simulation,
                resolved_output,
                factors=factor_list,
                include_intermediate=include_intermediate,
            )
            table = result.to_dataframe()
            payload = _strict_json_value(
                {
                    "status": "ok",
                    "method": "tornado",
                    "model": model_info,
                    "model_path": str(source),
                    "model_hash": model.model_hash,
                    "output": result.output,
                    "factors": list(result.factors),
                    "seed": simulation.seed,
                    "nsim": simulation.nsim,
                    "sampling_method": simulation.sampling_method,
                    "results": result.to_dict(),
                    "records": result.to_records(),
                    "config": result.config,
                    "warnings": list(result.warnings),
                }
            )
        else:
            result = sensitivity_analysis(
                simulation,
                resolved_output,
                factors=factor_list,
                include_intermediate=include_intermediate,
            )
            table = result.to_dataframe()
            payload = _strict_json_value(
                {
                    "status": "ok",
                    "method": "local",
                    "model": model_info,
                    "model_path": str(source),
                    "model_hash": model.model_hash,
                    "output": result.output,
                    "factors": list(result.factors),
                    "ranking": list(result.ranking()),
                    "r_squared": _optional_float(result.r_squared),
                    "seed": simulation.seed,
                    "nsim": simulation.nsim,
                    "sampling_method": simulation.sampling_method,
                    "result_checksum": simulation.result_checksum,
                    "results": result.to_dict(),
                    "records": result.to_records(),
                    "config": result.config,
                    "metadata": result.metadata,
                    "warnings": list(result.warnings),
                }
            )

    files: dict[str, str] = {}
    if json_target is not None:
        files["json"] = str(json_target)
    if csv_target is not None:
        files["csv"] = str(csv_target)
    if files:
        payload["files"] = files
    if json_target is not None:
        _write_json_file(json_target, payload)
    if csv_target is not None:
        _write_csv_frame(csv_target, table)
    return SensitivityArtifacts(
        method=normalized_method,
        output_node=resolved_output,
        payload=payload,
        result=result,
        table=table,
        output_dir=output_directory,
        json_path=json_target,
        csv_path=csv_target,
    )


def _read_fit_data(
    data_path: str | Path,
    *,
    column: str | None = None,
    header: bool | None = None,
    delimiter: str = ",",
) -> tuple[list[Any], str | None]:
    source = Path(data_path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"Data file not found: {source}")
    if source.suffix.lower() == ".json":
        try:
            raw = json.loads(source.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise InvalidParameterError(
                f"Cannot read JSON data file {source}: {exc}"
            ) from exc
        if isinstance(raw, Mapping):
            frame = pd.DataFrame({str(key): value for key, value in raw.items()})
        elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
            if raw and all(isinstance(item, Mapping) for item in raw):
                frame = pd.DataFrame(raw)
            else:
                frame = pd.DataFrame({column or "value": list(raw)})
        else:
            raise InvalidParameterError(
                "JSON data must be a list of numbers/objects or a mapping of columns."
            )
        resolved_column = column
    else:
        loaded = load_data(
            source,
            header=header,
            delimiter=(
                None
                if source.suffix.lower() == ".tsv" and delimiter == ","
                else delimiter
            ),
        )
        frame = loaded.data
        resolved_column = None
    if column is not None:
        if column in frame.columns:
            series = frame[column]
            resolved_column = str(column)
        elif (
            isinstance(frame.columns[0], numbers.Integral)
            if len(frame.columns)
            else False
        ) and str(column).isdigit():
            index = int(column)
            if index not in frame.columns:
                raise InvalidParameterError(
                    f"Column {column!r} not found; available columns: "
                    + ", ".join(str(item) for item in frame.columns)
                )
            series = frame[index]
            resolved_column = str(index)
        else:
            raise InvalidParameterError(
                f"Column {column!r} not found; available columns: "
                + ", ".join(str(item) for item in frame.columns)
            )
    elif frame.shape[1] == 1:
        series = frame.iloc[:, 0]
        resolved_column = (
            str(series.name) if series.name is not None else resolved_column
        )
    elif "value" in frame.columns:
        series = frame["value"]
        resolved_column = "value"
    else:
        raise InvalidParameterError(
            "Data file has multiple columns; specify --column with one of: "
            + ", ".join(str(item) for item in frame.columns)
        )
    values = series.tolist()
    if not values:
        raise InvalidParameterError("Sample data contain no observations.")
    return values, resolved_column


def _fit_table(results: FitResults) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    for item in results:
        data = item.to_dict()
        goodness = data.get("goodness_of_fit") or {}
        ks = goodness.get("ks") or {}
        ad = goodness.get("anderson_darling") or {}
        chi = goodness.get("chi_square") or {}
        row: dict[str, Any] = {
            "distribution": data["distribution"],
            "method": data["method"],
            "n_observations": data["n_observations"],
            "log_likelihood": data["log_likelihood"],
            "aic": data["aic"],
            "bic": data["bic"],
            "ks_statistic": ks.get("statistic"),
            "ks_pvalue": ks.get("pvalue"),
            "anderson_darling_statistic": ad.get("statistic"),
            "anderson_darling_pvalue": ad.get("pvalue"),
            "chi_square_statistic": chi.get("statistic"),
            "chi_square_pvalue": chi.get("pvalue"),
            "parameters": json.dumps(data.get("parameters") or {}, sort_keys=True),
            "standard_errors": json.dumps(
                data.get("standard_errors") or {}, sort_keys=True
            ),
            "warnings": "; ".join(data.get("warnings") or []),
        }
        rows.append(row)
    columns = [
        "distribution",
        "method",
        "n_observations",
        "log_likelihood",
        "aic",
        "bic",
        "ks_statistic",
        "ks_pvalue",
        "anderson_darling_statistic",
        "anderson_darling_pvalue",
        "chi_square_statistic",
        "chi_square_pvalue",
        "parameters",
        "standard_errors",
        "warnings",
    ]
    return pd.DataFrame(rows, columns=columns)


def run_fit(
    data_path: str | Path,
    *,
    column: str | None = None,
    candidates: Sequence[str] | str | None = None,
    method: str = "mle",
    seed: int | None = None,
    n_mc_samples: int = 199,
    fixed_parameters: Mapping[str, Any] | None = None,
    header: bool | None = None,
    delimiter: str = ",",
    output_dir: str | Path | None = None,
    csv_path: str | Path | None = None,
) -> FitArtifacts:
    """Fit candidate distributions to numeric sample data from a file.

    Supports CSV/TSV, XLSX (with the optional ``excel``/``openpyxl`` extra) and
    JSON data files with a single numeric series or an explicit column
    selection. CSV/XLSX files are read through :func:`skrisk.data.load_data`.
    Uses :func:`skrisk.fit.fit_distributions` for ranking, goodness-of-fit and
    serialization.

    Parameters
    ----------
    data_path : path-like
        CSV/TSV, XLSX or JSON data file.
    column : str, optional
        Column to fit when the file has multiple columns.
    candidates : sequence of str or comma-separated str, optional
        Candidate distribution names. Defaults to the fitting API default set.
    method : {"mle", "moments"}, default "mle"
        Estimation method.
    seed : int, optional
        Seed for deterministic Anderson-Darling Monte Carlo p-values.
    n_mc_samples : int, default 199
        Monte Carlo sample count for Anderson-Darling p-values.
    fixed_parameters : mapping, optional
        Fixed parameters forwarded to the fitting API.
    header : bool, optional
        Whether a CSV/XLSX file contains a header row. ``None`` auto-detects a
        single headerless numeric CSV column.
    delimiter : str, default ","
        CSV delimiter.
    output_dir : path-like, optional
        Write ``fit.json`` and ``fit.csv`` here.
    csv_path : path-like, optional
        Explicit CSV output path.

    Returns
    -------
    FitArtifacts
        Ranked results, JSON-safe payload, CSV table and written paths.
    """
    source = Path(data_path).expanduser()
    values, resolved_column = _read_fit_data(
        source,
        column=column,
        header=header,
        delimiter=delimiter,
    )
    if candidates is None:
        candidate_list: list[str] | None = None
    elif isinstance(candidates, str):
        candidate_list = [
            item.strip() for item in candidates.split(",") if item.strip()
        ] or None
    else:
        candidate_list = [str(item) for item in candidates]
    parsed_fixed = dict(fixed_parameters) if fixed_parameters is not None else None
    results = fit_distributions(
        values,
        candidate_list,
        method=method,
        fixed_parameters=parsed_fixed,
        n_mc_samples=n_mc_samples,
        seed=seed,
    )
    table = _fit_table(results)
    output_directory, json_target, csv_target = _prepare_output_paths(
        output_dir,
        csv_path,
        default_json="fit.json",
        default_csv="fit.csv",
    )
    best = results.best
    payload = _strict_json_value(
        {
            "status": "ok",
            "data_path": str(source),
            "column": resolved_column,
            "n_observations": len(values),
            "method": method,
            "candidates": candidate_list or list(DEFAULT_CANDIDATES),
            "seed": seed,
            "n_mc_samples": n_mc_samples,
            "fixed_parameters": parsed_fixed,
            "best": best.to_dict() if best is not None else None,
            "results": [item.to_dict() for item in results],
            "warnings": list(results.warnings),
        }
    )
    files: dict[str, str] = {}
    if json_target is not None:
        files["json"] = str(json_target)
    if csv_target is not None:
        files["csv"] = str(csv_target)
    if files:
        payload["files"] = files
    if json_target is not None:
        _write_json_file(json_target, payload)
    if csv_target is not None:
        _write_csv_frame(csv_target, table)
    return FitArtifacts(
        data_path=source,
        column=resolved_column,
        n_observations=len(values),
        results=results,
        payload=payload,
        table=table,
        output_dir=output_directory,
        json_path=json_target,
        csv_path=csv_target,
    )


def _load_scenarios_file(path: str | Path) -> Any:
    source = Path(path).expanduser()
    if not source.is_file():
        raise FileNotFoundError(f"Scenarios file not found: {source}")
    text = source.read_text(encoding="utf-8")
    try:
        if source.suffix.lower() == ".json":
            return json.loads(text)
        return yaml.safe_load(text)
    except Exception as exc:
        raise InvalidParameterError(
            f"Cannot parse scenarios file {source}: {exc}"
        ) from exc


def run_scenario_comparison(
    model_path: str | Path,
    *,
    scenarios: Any = None,
    scenarios_path: str | Path | None = None,
    seed: Any = None,
    nsim: int | None = None,
    sampler: str | None = None,
    chunk_size: int | None = None,
    workers: int | None = None,
    output_dir: str | Path | None = None,
    manifest_path: str | Path | None = None,
    csv_path: str | Path | None = None,
) -> ScenarioArtifacts:
    """Run named scenarios from a model file and export comparison tables.

    Scenarios come from ``scenarios``, ``scenarios_path`` (JSON/YAML) or the
    model's declared ``scenarios`` section. The comparison shares
    :func:`skrisk.scenarios.run_scenarios` with the Python API and can write
    ``scenarios.json``, ``scenarios.csv`` and a verifiable scenario manifest
    (``manifest.json`` by default).

    Parameters
    ----------
    model_path : path-like
        YAML model file to load.
    scenarios : mapping or sequence, optional
        Explicit scenario definitions (same forms accepted by
        :func:`skrisk.scenarios.run_scenarios`).
    scenarios_path : path-like, optional
        JSON or YAML file containing scenario definitions.
    seed, nsim, sampler, chunk_size, workers : optional
        Simulation overrides shared with :func:`run_scenarios`.
    output_dir : path-like, optional
        Directory for default JSON/CSV/manifest artifacts.
    manifest_path : path-like, optional
        Explicit scenario manifest path.
    csv_path : path-like, optional
        Explicit summary CSV path.

    Returns
    -------
    ScenarioArtifacts
        Comparison object, summary table, JSON-safe payload and written paths.
    """
    source = _normalize_model_path(model_path)
    if not source.is_file():
        raise FileNotFoundError(f"Model file not found: {source}")
    model = load_model(source)
    if scenarios is None and scenarios_path is not None:
        scenarios = _load_scenarios_file(scenarios_path)
    if scenarios is None:
        if not model.declared_scenarios:
            raise InvalidParameterError(
                "Model has no declared scenarios; add a 'scenarios' section to "
                "the model file or pass --scenarios PATH."
            )
        scenarios = model.declared_scenarios
    if sampler is not None:
        normalize_sampler(sampler)
    if nsim is not None and (isinstance(nsim, bool) or int(nsim) <= 0):
        raise ValueError("nsim must be a positive integer.")
    if chunk_size is not None and (
        isinstance(chunk_size, bool) or int(chunk_size) <= 0
    ):
        raise ValueError("chunk_size must be a positive integer.")
    if workers is not None and (isinstance(workers, bool) or int(workers) <= 0):
        raise ValueError("workers must be a positive integer.")

    output_directory, json_target, csv_target = _prepare_output_paths(
        output_dir,
        csv_path,
        default_json="scenarios.json",
        default_csv="scenarios.csv",
    )
    if manifest_path is not None:
        manifest_target: Path | None = Path(manifest_path).expanduser()
    elif output_directory is not None:
        manifest_target = output_directory / "manifest.json"
    else:
        manifest_target = None
    if (
        manifest_target is not None
        and manifest_target.exists()
        and manifest_target.is_dir()
    ):
        raise IsADirectoryError(f"Manifest path is a directory: {manifest_target}")

    comparison = run_scenarios(
        model,
        scenarios,
        seed=seed,
        nsim=nsim,
        sampling=sampler,
        chunk_size=chunk_size,
        workers=workers,
    )
    summary_frame = comparison.summary_table()
    manifest_data = comparison.to_manifest(
        base_directory=manifest_target.parent if manifest_target is not None else None
    )
    runs_payload: dict[str, Any] = {}
    for name, run in comparison.runs.items():
        run_payload = run.to_dict()
        run_payload["result_checksum"] = run.result.result_checksum
        run_payload["model_hash"] = run.result.model_hash
        run_payload["manifest"] = run.run_manifest(
            base_directory=manifest_target.parent
            if manifest_target is not None
            else None
        )
        runs_payload[name] = run_payload
    payload = _strict_json_value(
        {
            "status": "ok",
            "model_path": str(source),
            "model_hash": model.model_hash,
            "model": manifest_data.get("model"),
            "scenario_names": list(comparison.scenario_names),
            "scenarios": {
                name: scenario.to_dict()
                for name, scenario in comparison.scenarios.items()
            },
            "weights": comparison.weights,
            "normalized_weights": comparison.normalized_weights,
            "outputs": list(comparison.output_names),
            "config": comparison.config,
            "warnings": list(comparison.warnings),
            "summary": comparison.to_records(),
            "runs": runs_payload,
            "result_checksum": manifest_data.get("result_checksum"),
        }
    )
    files: dict[str, str] = {}
    if json_target is not None:
        files["json"] = str(json_target)
    if csv_target is not None:
        files["csv"] = str(csv_target)
    if manifest_target is not None:
        files["manifest"] = str(manifest_target)
    if files:
        payload["files"] = files
    if manifest_target is not None:
        write_run_manifest(manifest_data, manifest_target)
    if json_target is not None:
        _write_json_file(json_target, payload)
    if csv_target is not None:
        _write_csv_frame(csv_target, summary_frame)
    return ScenarioArtifacts(
        comparison=comparison,
        summary_frame=summary_frame,
        payload=payload,
        model_path=source,
        output_dir=output_directory,
        json_path=json_target,
        csv_path=csv_target,
        manifest_path=manifest_target,
    )


class ApplicationService:
    """UI-independent application facade for local workspaces.

    The service combines the shared model validation, simulation, summary and
    export functions used by the CLI with workspace-confined path validation
    for GUI/application callers. NiceGUI handlers only invoke these methods and
    format their results; no simulation or analytics logic lives in the UI
    layer.

    Parameters
    ----------
    workspace_root : str or pathlib.Path, optional
        Directory that confines all model/input/output paths opened through
        this service. Defaults to the current working directory and is created
        when missing.
    """

    def __init__(self, workspace_root: str | Path | None = None) -> None:
        root = (
            Path.cwd() if workspace_root is None else Path(workspace_root).expanduser()
        )
        if root.exists() and not root.is_dir():
            raise NotADirectoryError(f"Workspace root is not a directory: {root}")
        if not root.exists():
            root.mkdir(parents=True, exist_ok=True)
        self.workspace_root = root.resolve()

    def resolve_path(
        self,
        path: str | Path,
        *,
        must_exist: bool = False,
        expect: str | None = None,
        allowed_suffixes: Sequence[str] | None = None,
        max_bytes: int | None = None,
    ) -> Path:
        """Resolve a path inside this service's workspace safely."""
        return resolve_safe_path(
            path,
            workspace_root=self.workspace_root,
            must_exist=must_exist,
            expect=expect,
            allowed_suffixes=allowed_suffixes,
            max_bytes=max_bytes,
        )

    def open_model(
        self,
        path: str | Path,
        *,
        max_bytes: int | None = 10 * 1024 * 1024,
    ) -> ModelDocument:
        """Open and validate a model path confined to the workspace."""
        resolved = self.resolve_path(
            path,
            must_exist=True,
            expect="file",
            allowed_suffixes=_MODEL_SUFFIXES,
            max_bytes=max_bytes,
        )
        return open_model_file(
            resolved,
            workspace_root=self.workspace_root,
            max_bytes=max_bytes,
        )

    def validate_model(self, path: str | Path) -> ValidationReport:
        """Validate a model path confined to the workspace without raising on
        model validation errors."""
        resolved = self.resolve_path(
            path,
            must_exist=False,
            allowed_suffixes=_MODEL_SUFFIXES,
        )
        return validate_model_path(resolved)

    def list_workspace_models(
        self, *, limit: int = 20
    ) -> tuple[ModelWorkspaceEntry, ...]:
        """List recent YAML models in the service workspace."""
        return list_workspace_models(self.workspace_root, limit=limit)

    def list_model_templates(self) -> tuple[ModelTemplate, ...]:
        """Return available starter and reference model templates."""
        return list_model_templates()

    def create_model(
        self,
        template: str = "starter",
        *,
        path: str | Path | None = None,
        name: str | None = None,
        title: str | None = None,
    ) -> ModelDocument:
        """Create an unsaved in-memory model draft from a known template."""
        return create_model_document(
            template,
            path=path,
            workspace_root=self.workspace_root,
            name=name,
            title=title,
        )

    def validate_model_object(self, model: Model) -> ValidationReport:
        """Validate an in-memory edited model graph and schema."""
        return validate_model_object(model)

    def validate_model_text(self, data: str | bytes) -> ValidationReport:
        """Validate uploaded YAML model content without writing files."""
        return validate_model_yaml(data)

    def update_model_metadata(
        self,
        model: Model,
        *,
        title: str | None = None,
        description: str | None = None,
        authors: str | Sequence[str] | None = None,
        assumptions: str | Sequence[str] | None = None,
        citations: str | Sequence[str] | None = None,
    ) -> Model:
        """Return a cloned model with edited metadata fields."""
        return update_model_metadata(
            model,
            title=title,
            description=description,
            authors=authors,
            assumptions=assumptions,
            citations=citations,
        )

    def import_model_upload(
        self,
        data: str | bytes | bytearray,
        filename: str,
        *,
        target_path: str | Path | None = None,
    ) -> ModelDocument:
        """Validate and load an uploaded YAML model without saving it."""
        return import_model_document(
            data,
            filename,
            workspace_root=self.workspace_root,
            target_path=target_path,
        )

    def save_model(
        self,
        model_or_document: Model | ModelDocument,
        path: str | Path,
        *,
        overwrite: bool = False,
    ) -> ModelDocument:
        """Explicitly save a model to a workspace path."""
        return save_model_document(
            model_or_document,
            path,
            workspace_root=self.workspace_root,
            overwrite=overwrite,
        )

    def duplicate_model(
        self,
        model_or_document: Model | ModelDocument,
        target_path: str | Path,
        *,
        overwrite: bool = False,
    ) -> ModelDocument:
        """Explicitly duplicate a model to a different workspace path."""
        return duplicate_model_document(
            model_or_document,
            target_path,
            workspace_root=self.workspace_root,
            overwrite=overwrite,
        )

    def export_model_yaml(self, model_or_document: Model | ModelDocument) -> str:
        """Serialize a model to YAML text for an explicit browser download."""
        return export_model_yaml(model_or_document)

    def run_model(
        self,
        path: str | Path,
        *,
        output_dir: str | Path,
        seed: Any = None,
        nsim: int | None = None,
        sampler: str | None = None,
        manifest_path: str | Path | None = None,
        chunk_size: int | None = None,
        workers: int | None = None,
        progress: ProgressCallback | None = None,
    ) -> RunArtifacts:
        """Run a workspace model and write artifacts inside the workspace."""
        model_path = self.resolve_path(
            path,
            must_exist=True,
            expect="file",
            allowed_suffixes=_MODEL_SUFFIXES,
            max_bytes=10 * 1024 * 1024,
        )
        destination = self.resolve_path(output_dir)
        if destination.exists() and not destination.is_dir():
            raise NotADirectoryError(f"Output path is not a directory: {destination}")
        manifest_target = (
            None if manifest_path is None else self.resolve_path(manifest_path)
        )
        return run_model_file(
            model_path,
            output_dir=destination,
            seed=seed,
            nsim=nsim,
            sampler=sampler,
            manifest_path=manifest_target,
            chunk_size=chunk_size,
            workers=workers,
            progress=progress,
        )

    def summarize(
        self,
        result: SimulationResult,
        *,
        nodes: str | Sequence[str] | None = None,
        confidence_levels: Sequence[float] | float = (0.95,),
        risk_tail: str = "upper",
        include_sensitivity: bool = True,
        sensitivity: Any | None = None,
        labels: Mapping[str, str] | None = None,
        units: Mapping[str, str] | None = None,
    ) -> ResultSummary:
        """Summarize a completed result using shared analytics services."""
        return summarize_result(
            result,
            nodes=nodes,
            confidence_levels=confidence_levels,
            risk_tail=risk_tail,
            include_sensitivity=include_sensitivity,
            sensitivity=sensitivity,
            labels=labels,
            units=units,
        )

    def export(
        self,
        path: str | Path,
        *,
        output_path: str | Path,
        **options: Any,
    ) -> ReproducibilityPackageArtifacts:
        """Export a reproducibility package for a workspace model.

        ``options`` are forwarded to :func:`run_export` (for example
        ``seed``, ``nsim``, ``include_report``, ``report_formats`` or
        ``overwrite``). Both the model path and archive target are confined to
        the service workspace.
        """
        if "model_path" in options or "output_path" in options:
            raise TypeError(
                "Use ApplicationService.export(path, output_path=...) instead "
                "of passing model_path/output_path in options."
            )
        model_path = self.resolve_path(
            path,
            must_exist=True,
            expect="file",
            allowed_suffixes=_MODEL_SUFFIXES,
            max_bytes=10 * 1024 * 1024,
        )
        destination = self.resolve_path(output_path)
        return run_export(model_path, output_path=destination, **options)
