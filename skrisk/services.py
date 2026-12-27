"""Shared service layer for CLI commands and Python workflows.

The command-line interface delegates model scaffolding, validation, execution,
artifact writing, registry listing, sensitivity analysis, distribution fitting
and scenario comparison to these functions. Services perform filesystem and
simulation/analysis work and never print; presentation, Rich progress and
exit-code handling belong to :mod:`skrisk.cli`.
"""

from __future__ import annotations

import copy
import dataclasses
import importlib.util
import inspect
import io
import json
import math
import numbers
import os
import re
import tempfile
import threading
import tokenize
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from .correlations import validate_correlation_matrix
from .dag import (
    ModelDAG,
    ModelDAGEdge,
    ModelDAGNode,
    build_model_dag,
    diff_model_dags,
    render_model_dag,
)
from .dag import _normalize_format as _normalize_dag_format
from .dag import _theme as _validate_dag_theme
from .data import load_data
from .distributions import (
    DISTRIBUTION_REGISTRY,
    DiscreteDistribution,
    Distribution,
    Normal,
    get_distribution,
)
from .exceptions import (
    ExpressionError,
    ExpressionSyntaxError,
    InvalidParameterError,
    ModelSchemaError,
    ModelValidationError,
    SerializationError,
    UnknownDistributionError,
    UnsafeExpressionError,
)
from .export import samples_dataframe
from .expressions import compile_expression
from .fit import (
    DEFAULT_CANDIDATES,
    FITTABLE_DISTRIBUTIONS,
    FitResult,
    FitResults,
    fit_distributions,
)
from .model import Model
from .operations import OPERATION_REGISTRY, operation_name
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
    MANIFEST_KIND,
    ReproducibilityPackageArtifacts,
    _strict_json_value,
    export_reproducibility_package,
    load_run_manifest,
    write_run_manifest,
)
from .results import SimulationResult
from .rng import validate_seed
from .sampling import list_sampling_methods, normalize_sampler
from .scenarios import Scenario, ScenarioComparison, run_scenarios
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
from .validation import ValidationIssue, ValidationReport

__all__ = [
    "DEFAULT_MODEL_FILENAME",
    "ApplicationService",
    "CorrelationValidation",
    "DistributionPreview",
    "FitArtifacts",
    "FitUploadInspection",
    "FormulaValidation",
    "GraphArtifacts",
    "ModelCorrelationGroup",
    "ModelDAG",
    "ModelDAGEdge",
    "ModelDAGNode",
    "ModelDocument",
    "ModelEditHistory",
    "ModelGraph",
    "ModelGraphEdge",
    "ModelGraphNode",
    "ModelNodeView",
    "ModelScenarioView",
    "ModelTemplate",
    "ModelWorkspaceEntry",
    "ResultSummary",
    "REPORT_EXPORT_FORMATS",
    "DashboardExportArtifacts",
    "ResultChart",
    "ResultDashboard",
    "RunArtifacts",
    "RunProgressSnapshot",
    "RunProgressTracker",
    "RunWorkspaceEntry",
    "ScenarioArtifacts",
    "SensitivityArtifacts",
    "add_model_node",
    "build_model_dag",
    "build_model_graph",
    "build_result_chart",
    "build_result_dashboard",
    "create_distribution_node_from_fit",
    "create_model_document",
    "create_template_project",
    "diff_model_dags",
    "distribution_catalog",
    "duplicate_model_document",
    "export_model_yaml",
    "fit_candidate_distributions",
    "fit_default_candidates",
    "fit_uploaded_data",
    "export_result_dashboard",
    "format_model_node_value",
    "import_model_document",
    "initialize_model_file",
    "inspect_fit_upload",
    "list_model_correlations",
    "list_model_nodes",
    "list_model_scenarios",
    "list_model_templates",
    "list_workspace_models",
    "list_workspace_runs",
    "metadata_editor_fields",
    "model_node_dependents",
    "model_node_view",
    "model_settings_fields",
    "open_model_file",
    "open_run_artifacts",
    "operation_catalog",
    "parse_model_node_value",
    "preview_distribution",
    "remove_model_correlation_group",
    "remove_model_node",
    "remove_model_scenario",
    "rename_model_node",
    "render_model_dag",
    "render_model_graph_file",
    "render_model_yaml",
    "render_run_report",
    "replace_model_node",
    "report_branding_preset",
    "report_export_options",
    "result_dashboard_csv",
    "resolve_safe_path",
    "save_model_document",
    "set_model_correlation_group",
    "set_model_scenario",
    "update_model_metadata",
    "update_model_settings",
    "validate_correlation_matrix_editor",
    "validate_formula_expression",
    "validate_model_correlation",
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
ReportProgressCallback = Callable[[str], None]
REPORT_EXPORT_FORMATS = ("html", "pdf", "docx")
_TEMPLATE_GALLERY_DEFAULTS: dict[str, dict[str, Any]] = {
    "miller": {
        "category": "Textbook example",
        "tags": ("bidding", "rowwise", "scenarios"),
    },
    "camera_warranty": {
        "category": "Reference model",
        "tags": ("warranty", "gamma", "lognormal"),
    },
    "correlated_scenarios": {
        "category": "Reference model",
        "tags": ("correlations", "scenarios", "truncation"),
    },
    "riverbend_coffee": {
        "category": "Flagship tutorial",
        "tags": ("tutorial", "coffee", "correlations", "calibration", "scenarios"),
    },
}
_REPORT_TEMPLATE_OPTIONS: tuple[dict[str, str], ...] = (
    {
        "value": "report",
        "label": "Consulting report",
        "description": "Professional consulting report with executive summary, tables and figures.",
    },
    {
        "value": "academic",
        "label": "Academic manuscript",
        "description": "Scholarly manuscript layout with introduction, methods, results and discussion.",
    },
)
_REPORT_BRANDING_PRESETS: dict[str, dict[str, Any]] = {
    "default": {},
    "consulting": {
        "name": "Consulting report",
        "colors": {
            "primary": "#ef3332",
            "secondary": "#fe9506",
            "accent": "#05071e",
        },
        "footer": "Prepared with scikit-risk.",
        "classification": "Confidential",
    },
    "corporate": {
        "name": "Corporate risk",
        "colors": {
            "primary": "#1d4ed8",
            "secondary": "#0f766e",
            "accent": "#0f172a",
        },
        "footer": "Corporate risk analysis.",
    },
    "academic": {
        "name": "Academic manuscript",
        "colors": {
            "primary": "#334155",
            "secondary": "#7c3aed",
            "accent": "#0f172a",
        },
        "footer": "Academic manuscript.",
    },
}
_REPORT_BRANDING_PRESET_LABELS = {
    "default": "Model metadata and report settings",
    "consulting": "Consulting (red and slate)",
    "corporate": "Corporate (blue and teal)",
    "academic": "Academic (slate and violet)",
}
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
    category : str
        Gallery category label.
    tags : tuple of str
        Gallery keyword tags.
    outputs : tuple of str
        Declared output node names.
    node_count : int
        Number of nodes in the template model.
    seed : Any
        Default model seed.
    nsim : int or None
        Default model simulation count.
    """

    key: str
    title: str
    description: str
    source: str
    default_filename: str
    category: str = "Reference model"
    tags: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    node_count: int = 0
    seed: Any = None
    nsim: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe template summary."""
        return _strict_json_value(
            {
                "key": self.key,
                "title": self.title,
                "description": self.description,
                "source": self.source,
                "default_filename": self.default_filename,
                "category": self.category,
                "tags": list(self.tags),
                "outputs": list(self.outputs),
                "node_count": self.node_count,
                "seed": self.seed,
                "nsim": self.nsim,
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
class GraphArtifacts:
    """Rendered model DAG output and metadata produced for the CLI.

    Attributes
    ----------
    model_path : pathlib.Path
        Model file that was loaded for the DAG.
    previous_model_path : pathlib.Path or None
        Comparison model path when ``diff_from`` was supplied.
    format : str
        Canonical renderer format (``"unicode"``, ``"ascii"``,
        ``"mermaid"``, ``"svg"`` or ``"png"``).
    theme : str
        Validated renderer theme name.
    title : str
        Effective diagram title.
    show_params, compact : bool
        Renderer presentation options.
    output_path : pathlib.Path or None
        Explicit file path written by the service, when supplied.
    rendered : str or bytes
        Deterministic rendered output.
    graph : skrisk.dag.ModelDAG
        Shared graph payload (including diff annotations when applicable).
    """

    model_path: Path
    previous_model_path: Path | None
    format: str
    theme: str
    title: str
    show_params: bool
    compact: bool
    output_path: Path | None
    rendered: str | bytes
    graph: ModelDAG

    @property
    def written(self) -> bool:
        """Whether rendered output was written to an explicit output path."""
        return self.output_path is not None

    def to_dict(self) -> dict[str, Any]:
        """Return a strict JSON-safe automation payload for the CLI."""
        graph_data = self.graph.to_dict()
        node_type_counts: dict[str, int] = {}
        for node in self.graph.nodes:
            node_type_counts[node.node_type] = (
                node_type_counts.get(node.node_type, 0) + 1
            )
        return _strict_json_value(
            {
                "status": "ok",
                "model": str(self.model_path),
                "diff_from": (
                    None
                    if self.previous_model_path is None
                    else str(self.previous_model_path)
                ),
                "format": self.format,
                "theme": self.theme,
                "title": self.title,
                "show_params": self.show_params,
                "compact": self.compact,
                "output": (None if self.output_path is None else str(self.output_path)),
                "written": self.written,
                "node_count": len(self.graph.nodes),
                "edge_count": len(self.graph.edges),
                "error_count": self.graph.error_count,
                "warning_count": self.graph.warning_count,
                "has_cycle": self.graph.has_cycle,
                "valid": self.graph.valid,
                "outputs": list(self.graph.output_names),
                "node_type_counts": dict(sorted(node_type_counts.items())),
                "layout": copy.deepcopy(self.graph.layout),
                "diff": copy.deepcopy(self.graph.diff),
                "nodes": copy.deepcopy(graph_data["nodes"]),
                "edges": copy.deepcopy(graph_data["edges"]),
                "graph": graph_data,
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
    all_samples_path : pathlib.Path or None
        Path of the CSV sample table for all nodes (normally
        ``all_samples.csv``), used when reopening saved runs.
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
    all_samples_path: Path | None = None


@dataclass(frozen=True)
class RunProgressSnapshot:
    """Thread-safe snapshot of background simulation progress."""

    status: str = "idle"
    completed: int = 0
    total: int = 0
    fraction: float = 0.0
    chunk_index: int = -1
    chunk_count: int = 0
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return _strict_json_value(
            {
                "status": self.status,
                "completed": self.completed,
                "total": self.total,
                "fraction": self.fraction,
                "chunk_index": self.chunk_index,
                "chunk_count": self.chunk_count,
                "message": self.message,
            }
        )


class RunProgressTracker:
    """Thread-safe progress callback and cancellation token for Model.run.

    The tracker is created on the UI/event-loop thread, its :meth:`callback`
    is invoked from the simulation worker thread after every engine chunk, and
    a UI timer or async polling loop reads :meth:`snapshot` without blocking
    the event loop. Calling :meth:`cancel` makes the next progress callback
    return ``False`` so the engine raises ``SimulationCancelled``.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cancel_event = threading.Event()
        self._snapshot = RunProgressSnapshot()

    @property
    def is_cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def cancel(self) -> RunProgressSnapshot:
        self._cancel_event.set()
        with self._lock:
            current = self._snapshot
            self._snapshot = RunProgressSnapshot(
                status="cancelling",
                completed=current.completed,
                total=current.total,
                fraction=current.fraction,
                chunk_index=current.chunk_index,
                chunk_count=current.chunk_count,
                message="Cancellation requested; stopping after the current chunk.",
            )
            return self._snapshot

    def start(self, message: str = "Simulation running...") -> RunProgressSnapshot:
        self._cancel_event.clear()
        with self._lock:
            self._snapshot = RunProgressSnapshot(
                status="running",
                message=message,
            )
            return self._snapshot

    def callback(self, event: Any) -> bool:
        completed = int(getattr(event, "completed", 0))
        total = int(getattr(event, "total", 0))
        fraction = (
            float(getattr(event, "fraction", completed / total if total else 0.0))
            if total
            else 0.0
        )
        fraction = min(1.0, max(0.0, fraction))
        with self._lock:
            cancelled = self._cancel_event.is_set()
            self._snapshot = RunProgressSnapshot(
                status="cancelling" if cancelled else "running",
                completed=completed,
                total=total,
                fraction=fraction,
                chunk_index=int(getattr(event, "chunk_index", -1)),
                chunk_count=int(getattr(event, "chunk_count", 0)),
                message=(
                    "Cancellation requested; stopping after the current chunk."
                    if cancelled
                    else f"Running {completed}/{total} observations..."
                ),
            )
        return not cancelled

    def mark_completed(
        self, message: str = "Simulation completed."
    ) -> RunProgressSnapshot:
        with self._lock:
            current = self._snapshot
            total = current.total or current.completed
            self._snapshot = RunProgressSnapshot(
                status="completed",
                completed=total,
                total=total,
                fraction=1.0,
                chunk_index=current.chunk_index,
                chunk_count=current.chunk_count,
                message=message,
            )
            return self._snapshot

    def mark_cancelled(
        self, message: str = "Simulation cancelled."
    ) -> RunProgressSnapshot:
        with self._lock:
            current = self._snapshot
            self._snapshot = RunProgressSnapshot(
                status="cancelled",
                completed=current.completed,
                total=current.total,
                fraction=current.fraction,
                chunk_index=current.chunk_index,
                chunk_count=current.chunk_count,
                message=message,
            )
            return self._snapshot

    def mark_failed(self, message: str) -> RunProgressSnapshot:
        with self._lock:
            current = self._snapshot
            self._snapshot = RunProgressSnapshot(
                status="failed",
                completed=current.completed,
                total=current.total,
                fraction=current.fraction,
                chunk_index=current.chunk_index,
                chunk_count=current.chunk_count,
                message=message,
            )
            return self._snapshot

    def snapshot(self) -> RunProgressSnapshot:
        with self._lock:
            return self._snapshot


@dataclass(frozen=True)
class RunWorkspaceEntry:
    """A persisted run directory discovered inside the application workspace."""

    relative_path: str
    output_dir: Path
    manifest_path: Path
    results_path: Path | None
    summary_path: Path | None
    samples_path: Path | None
    seed: Any
    nsim: int | None
    sampling_method: str | None
    model_hash: str | None
    result_checksum: str | None
    model_path: str | None
    title: str | None
    modified_at: float

    def to_dict(self) -> dict[str, Any]:
        return _strict_json_value(
            {
                "relative_path": self.relative_path,
                "output_dir": str(self.output_dir),
                "manifest_path": str(self.manifest_path),
                "results_path": str(self.results_path)
                if self.results_path is not None
                else None,
                "summary_path": str(self.summary_path)
                if self.summary_path is not None
                else None,
                "samples_path": str(self.samples_path)
                if self.samples_path is not None
                else None,
                "seed": self.seed,
                "nsim": self.nsim,
                "sampling_method": self.sampling_method,
                "model_hash": self.model_hash,
                "result_checksum": self.result_checksum,
                "model_path": self.model_path,
                "title": self.title,
                "modified_at": self.modified_at,
            }
        )


@dataclass(frozen=True)
class ResultDashboard:
    """Deterministic, UI-independent analytics payload for the results dashboard."""

    outputs: tuple[str, ...]
    selected_output: str | None
    manifest: dict[str, Any]
    summary: tuple[dict[str, Any], ...]
    convergence: tuple[dict[str, Any], ...]
    risk_metrics: tuple[dict[str, Any], ...]
    stoplight: tuple[dict[str, Any], ...]
    sensitivity: tuple[dict[str, Any], ...]
    tornado: tuple[dict[str, Any], ...]
    stoplight_thresholds: tuple[float, ...] = ()
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return _strict_json_value(
            {
                "outputs": list(self.outputs),
                "selected_output": self.selected_output,
                "manifest": self.manifest,
                "summary": list(self.summary),
                "convergence": list(self.convergence),
                "risk_metrics": list(self.risk_metrics),
                "stoplight": list(self.stoplight),
                "sensitivity": list(self.sensitivity),
                "tornado": list(self.tornado),
                "stoplight_thresholds": list(self.stoplight_thresholds),
                "warnings": list(self.warnings),
            }
        )


@dataclass(frozen=True)
class ResultChart:
    """PNG chart rendered through the core Matplotlib visualization API."""

    node: str
    kind: str
    filename: str
    png_bytes: bytes
    spec: dict[str, Any]
    threshold: float | None = None

    def to_dict(self, *, include_bytes: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "node": self.node,
            "kind": self.kind,
            "filename": self.filename,
            "spec": self.spec,
            "threshold": self.threshold,
            "size_bytes": len(self.png_bytes),
        }
        if include_bytes:
            payload["png_bytes"] = self.png_bytes
        return payload


@dataclass(frozen=True)
class DashboardExportArtifacts:
    """Files written by :func:`export_result_dashboard`."""

    output_dir: Path
    files: dict[str, Path]

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_dir": str(self.output_dir),
            "files": {name: str(path) for name, path in self.files.items()},
        }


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


def _metadata_units(value: Mapping[str, Any] | str) -> dict[str, str]:
    if isinstance(value, str):
        units: dict[str, str] = {}
        for raw_line in value.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise InvalidParameterError(
                    f"Units line {line!r} must use 'node=unit'."
                )
            node, unit = line.split("=", 1)
            node = node.strip()
            unit = unit.strip()
            if not node or not unit:
                raise InvalidParameterError(
                    "Units lines require non-empty node names and units."
                )
            if node in units:
                raise InvalidParameterError(f"Duplicate unit for node {node!r}.")
            units[node] = unit
        return units
    if isinstance(value, Mapping):
        units = {}
        for key, item in value.items():
            if not isinstance(key, str) or not key.strip():
                raise InvalidParameterError(
                    "metadata unit keys must be non-empty node names."
                )
            if not isinstance(item, str) or not item.strip():
                raise InvalidParameterError(
                    f"metadata unit for {key!r} must be a non-empty string."
                )
            units[key.strip()] = item.strip()
        return units
    raise InvalidParameterError("units must be a mapping or node=unit text lines.")


def metadata_editor_fields(metadata: Mapping[str, Any]) -> dict[str, str]:
    """Return editor-friendly text values for editable model metadata.

    Parameters
    ----------
    metadata : mapping
        Model metadata mapping loaded from a model or document.

    Returns
    -------
    dict of str to str
        Values for ``title``, ``description``, ``authors``, ``assumptions``,
        ``citations``, ``organization``, ``prepared_for`` and ``units``. List
        fields are newline-separated and units use ``node=unit`` lines.
    """
    authors_value = metadata.get("authors", metadata.get("author"))
    raw_units = metadata.get("units")
    units = raw_units if isinstance(raw_units, Mapping) else {}
    return {
        "title": str(metadata.get("title") or ""),
        "description": str(metadata.get("description") or ""),
        "authors": "\n".join(_metadata_string_list(authors_value)),
        "assumptions": "\n".join(_metadata_string_list(metadata.get("assumptions"))),
        "citations": "\n".join(_metadata_string_list(metadata.get("citations"))),
        "organization": str(metadata.get("organization") or ""),
        "prepared_for": str(metadata.get("prepared_for") or ""),
        "units": "\n".join(
            f"{name}={unit}" for name, unit in units.items() if str(unit).strip()
        ),
    }


def update_model_metadata(
    model: Model,
    *,
    title: str | None = None,
    description: str | None = None,
    authors: str | Sequence[str] | None = None,
    assumptions: str | Sequence[str] | None = None,
    citations: str | Sequence[str] | None = None,
    organization: str | None = None,
    prepared_for: str | None = None,
    units: Mapping[str, Any] | str | None = None,
) -> Model:
    """Return a cloned model with edited metadata while preserving all else.

    Only the supplied fields are updated (``None`` preserves the existing
    field). Text fields set to an empty string are removed; list fields set to
    an empty string/sequence remove the corresponding metadata key. ``units``
    accepts a mapping or newline-separated ``node=unit`` text lines. Other
    metadata keys, nodes, correlations, scenarios and report settings are
    preserved without loss.

    Parameters
    ----------
    model : Model
        Model to clone and edit.
    title, description, organization, prepared_for : str, optional
        Replacement text metadata values.
    authors, assumptions, citations : str or sequence of str, optional
        Replacement list metadata. Strings are split into non-empty lines;
        sequences are normalized into lists of non-empty strings.
    units : mapping or str, optional
        Replacement node unit mapping, or ``node=unit`` lines.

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
    for key, raw_value in (
        ("organization", organization),
        ("prepared_for", prepared_for),
    ):
        if raw_value is not None:
            value = str(raw_value).strip()
            if value:
                metadata[key] = value
            else:
                metadata.pop(key, None)
    if units is not None:
        parsed_units = _metadata_units(units)
        if parsed_units:
            metadata["units"] = parsed_units
        else:
            metadata.pop("units", None)
    cloned.metadata = metadata
    return cloned


def model_settings_fields(model: Model) -> dict[str, str]:
    """Return editor-friendly default execution settings for a model."""
    if not isinstance(model, Model):
        raise InvalidParameterError("model_settings_fields expects a Model instance.")
    return {
        "seed": format_model_node_value(model.seed),
        "nsim": str(int(model.nsim)),
        "sampling": str(model.sampler.method),
    }


def update_model_settings(
    model: Model,
    *,
    seed: Any = None,
    nsim: Any = None,
    sampling: Any = None,
) -> Model:
    """Return a cloned model with updated default execution settings.

    ``None`` preserves each setting. The seed must be a portable integer or
    string, ``nsim`` a positive integer and ``sampling`` a canonical sampler
    name or configuration accepted by :func:`normalize_sampler`.
    """
    if not isinstance(model, Model):
        raise InvalidParameterError("update_model_settings expects a Model instance.")
    cloned = model.clone()
    if seed is not None:
        if isinstance(seed, (bool, np.bool_)) or not isinstance(
            seed, (numbers.Integral, str)
        ):
            raise InvalidParameterError(
                "Default seed must be an integer or string to stay portable."
            )
        candidate = int(seed) if isinstance(seed, numbers.Integral) else seed
        if isinstance(candidate, str) and not candidate.strip():
            raise InvalidParameterError(
                "Default seed must be a non-empty string or integer."
            )
        try:
            validate_seed(candidate)
        except InvalidParameterError as exc:
            raise InvalidParameterError(f"Invalid default seed: {exc}") from exc
        cloned.seed = candidate
    if nsim is not None:
        if (
            isinstance(nsim, (bool, np.bool_))
            or not isinstance(nsim, numbers.Integral)
            or int(nsim) <= 0
        ):
            raise InvalidParameterError(
                "Default simulations (nsim) must be a positive integer."
            )
        cloned.nsim = int(nsim)
    if sampling is not None:
        try:
            normalized = normalize_sampler(sampling)
        except InvalidParameterError as exc:
            raise InvalidParameterError(
                f"Invalid default sampling configuration: {exc}"
            ) from exc
        cloned.sampler = normalized
        cloned.sampling = normalized.method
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
    except SerializationError as exc:
        schema_report = ValidationReport()
        schema_report.add_error(
            "schema_validation",
            f"Model cannot be serialized: {exc}",
            path="$",
        )
        return schema_report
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
            category="Starter template",
            tags=("starter", "basic"),
            outputs=("revenue",),
            node_count=3,
            seed=42,
            nsim=1_000,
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
            gallery_defaults = _TEMPLATE_GALLERY_DEFAULTS.get(path.stem, {})
            raw_tags = metadata.get("tags")
            if isinstance(raw_tags, (list, tuple)):
                tags = tuple(str(item) for item in raw_tags if str(item).strip())
            else:
                tags = tuple(gallery_defaults.get("tags", ()))
            category = str(gallery_defaults.get("category") or "Reference model")
            templates.append(
                ModelTemplate(
                    key=path.stem,
                    title=title,
                    description=description,
                    source=source,
                    default_filename=path.name,
                    category=category,
                    tags=tags,
                    outputs=tuple(str(name) for name in model.output_names),
                    node_count=len(model.node_names),
                    seed=model.seed,
                    nsim=model.nsim,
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


def create_template_project(
    template: str = "starter",
    *,
    path: str | Path | None = None,
    workspace_root: str | Path | None = None,
    overwrite: bool = False,
) -> ModelDocument:
    """Create, validate and save a new workspace project from a template.

    Unlike :func:`create_model_document`, which intentionally returns an
    unsaved in-memory draft, this helper explicitly writes the template model
    to a workspace path (default ``projects/<key>.yaml``) and returns the
    saved document ready to open and run.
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
    target_value = path if path is not None else f"projects/{selected.key}.yaml"
    document = create_model_document(
        selected.key,
        path=target_value,
        workspace_root=workspace_root,
    )
    return save_model_document(
        document,
        target_value,
        workspace_root=workspace_root,
        overwrite=overwrite,
    )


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


_MODEL_NODE_TYPES = ("input", "distribution", "formula", "operation", "output")
_NODE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class ModelNodeView:
    """Editable view of one model node for forms and graph rendering."""

    name: str
    node_type: str
    description: str = ""
    value: Any = None
    distribution_type: str | None = None
    parameters: dict[str, Any] = dataclasses.field(default_factory=dict)
    truncation: dict[str, float | None] = dataclasses.field(default_factory=dict)
    expression: str | None = None
    operation: str | None = None
    inputs: dict[str, str] | tuple[str, ...] | None = None
    rowwise: bool = False
    dependencies: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe summary for UI payloads and tests."""
        if isinstance(self.inputs, Mapping):
            inputs: Any = dict(self.inputs)
        elif self.inputs is None:
            inputs = None
        else:
            inputs = list(self.inputs)
        return _strict_json_value(
            {
                "name": self.name,
                "node_type": self.node_type,
                "description": self.description,
                "value": self.value,
                "distribution_type": self.distribution_type,
                "parameters": dict(self.parameters),
                "truncation": dict(self.truncation),
                "expression": self.expression,
                "operation": self.operation,
                "inputs": inputs,
                "rowwise": self.rowwise,
                "dependencies": list(self.dependencies),
            }
        )


@dataclass(frozen=True)
class FormulaValidation:
    """Result of validating a safe formula expression in isolation."""

    expression: str
    variables: tuple[str, ...] = ()
    errors: tuple[ValidationIssue, ...] = ()

    @property
    def is_valid(self) -> bool:
        """Whether the formula compiles and references valid inputs."""
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe validation summary."""
        return {
            "expression": self.expression,
            "variables": list(self.variables),
            "valid": self.is_valid,
            "errors": [
                {
                    "code": issue.code,
                    "message": issue.message,
                    "node": issue.node,
                    "path": issue.path,
                }
                for issue in self.errors
            ],
        }


# Canonical shared DAG payload types live in :mod:`skrisk.dag`; keep the
# historical service names as aliases for existing Workbench/CLI clients.
ModelGraph = ModelDAG
ModelGraphNode = ModelDAGNode
ModelGraphEdge = ModelDAGEdge


class ModelEditHistory:
    """Bounded undo/redo stack of independent model snapshots."""

    def __init__(self, model: Model | None = None, *, max_entries: int = 100) -> None:
        if (
            isinstance(max_entries, bool)
            or not isinstance(max_entries, int)
            or max_entries <= 0
        ):
            raise InvalidParameterError("max_entries must be a positive integer.")
        self.max_entries = max_entries
        self._undo: list[tuple[str, Model]] = []
        self._redo: list[tuple[str, Model]] = []
        self._current: Model | None = None
        if model is not None:
            self.reset(model)

    def _clone_model(self, model: Model) -> Model:
        if not isinstance(model, Model):
            raise InvalidParameterError("ModelEditHistory expects a Model instance.")
        return model.clone()

    @property
    def current(self) -> Model | None:
        """Return an independent clone of the current model snapshot."""
        return None if self._current is None else self._current.clone()

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def undo_label(self) -> str | None:
        return self._undo[-1][0] if self._undo else None

    @property
    def redo_label(self) -> str | None:
        return self._redo[-1][0] if self._redo else None

    @property
    def undo_depth(self) -> int:
        return len(self._undo)

    @property
    def redo_depth(self) -> int:
        return len(self._redo)

    def reset(self, model: Model | None) -> None:
        """Replace the current snapshot and clear both histories."""
        self._undo.clear()
        self._redo.clear()
        self._current = None if model is None else self._clone_model(model)

    def replace_current(self, model: Model) -> None:
        """Update the current snapshot without recording an undo entry."""
        self._current = self._clone_model(model)

    def apply(self, model: Model, *, label: str) -> Model:
        """Record a new model edit and return an independent current clone."""
        cloned = self._clone_model(model)
        if self._current is not None:
            self._undo.append((str(label or "Edit model"), self._current.clone()))
            if len(self._undo) > self.max_entries:
                del self._undo[: len(self._undo) - self.max_entries]
        self._redo.clear()
        self._current = cloned
        return cloned.clone()

    def undo(self) -> Model:
        """Restore the previous snapshot and return it."""
        if not self._undo:
            raise InvalidParameterError("Nothing to undo.")
        label, previous = self._undo.pop()
        if self._current is not None:
            self._redo.append((label, self._current.clone()))
        self._current = previous.clone()
        return self._current.clone()

    def redo(self) -> Model:
        """Reapply the last undone snapshot and return it."""
        if not self._redo:
            raise InvalidParameterError("Nothing to redo.")
        label, next_model = self._redo.pop()
        if self._current is not None:
            self._undo.append((label, self._current.clone()))
            if len(self._undo) > self.max_entries:
                del self._undo[: len(self._undo) - self.max_entries]
        self._current = next_model.clone()
        return self._current.clone()


def _is_expression_spec(spec: Any) -> bool:
    return (
        getattr(spec, "expression_source", None) is not None
        or getattr(spec, "expression", None) is not None
        or getattr(spec, "expression_error", None) is not None
    )


def _distribution_view(
    spec: Any,
) -> tuple[str, dict[str, Any], dict[str, float | None]]:
    if isinstance(spec.distribution, Distribution):
        data = spec.distribution.to_dict()
        parameters = copy.deepcopy(dict(data.get("parameters") or {}))
        raw_truncation = dict(data.get("truncation") or {})
        truncation = {
            key: raw_truncation[key]
            for key in ("lower", "upper")
            if raw_truncation.get(key) is not None
        }
        return str(data.get("type")), parameters, truncation
    distribution_type = str(spec.distribution)
    parameters = copy.deepcopy(dict(spec.parameters or {}))
    lower = parameters.pop("lower", None)
    upper = parameters.pop("upper", None)
    truncation = {}
    if lower is not None:
        truncation["lower"] = lower
    if upper is not None:
        truncation["upper"] = upper
    return distribution_type, parameters, truncation


def _node_dependencies(spec: Any) -> tuple[str, ...]:
    incoming = getattr(spec, "incoming_nodes", None)
    if incoming is None:
        return ()
    if isinstance(incoming, Mapping):
        result: list[str] = []
        for source in incoming.values():
            value = str(source)
            if value not in result:
                result.append(value)
        return tuple(result)
    if isinstance(incoming, str):
        return (incoming,)
    return tuple(str(item) for item in incoming)


def _node_view_from_spec(name: str, spec: Any) -> ModelNodeView:
    description = str(getattr(spec, "description", "") or "")
    if spec.node_type == "input":
        return ModelNodeView(
            name=name,
            node_type="input",
            description=description,
            value=copy.deepcopy(spec.value),
        )
    if spec.node_type == "distribution":
        distribution_type, parameters, truncation = _distribution_view(spec)
        return ModelNodeView(
            name=name,
            node_type="distribution",
            description=description,
            distribution_type=distribution_type,
            parameters=parameters,
            truncation=truncation,
        )
    dependencies = _node_dependencies(spec)
    incoming = spec.incoming_nodes
    if isinstance(incoming, Mapping):
        inputs: dict[str, str] | tuple[str, ...] | None = {
            str(key): str(value) for key, value in incoming.items()
        }
    elif incoming is None:
        inputs = None
    elif isinstance(incoming, str):
        inputs = (incoming,)
    else:
        inputs = tuple(str(item) for item in incoming)
    if spec.node_type == "output":
        if _is_expression_spec(spec):
            return ModelNodeView(
                name=name,
                node_type="output",
                description=description,
                expression=spec.expression_source,
                inputs=inputs if isinstance(inputs, dict) else None,
                rowwise=bool(spec.rowwise),
                dependencies=dependencies,
            )
        return ModelNodeView(
            name=name,
            node_type="output",
            description=description,
            operation=spec.operation_name or operation_name(spec.operation) or None,
            inputs=inputs,
            rowwise=bool(spec.rowwise),
            dependencies=dependencies,
        )
    if _is_expression_spec(spec):
        return ModelNodeView(
            name=name,
            node_type="formula",
            description=description,
            expression=spec.expression_source,
            inputs=inputs if isinstance(inputs, dict) else None,
            rowwise=bool(spec.rowwise),
            dependencies=dependencies,
        )
    return ModelNodeView(
        name=name,
        node_type="operation",
        description=description,
        operation=spec.operation_name or operation_name(spec.operation) or None,
        inputs=inputs,
        rowwise=bool(spec.rowwise),
        dependencies=dependencies,
    )


def model_node_view(model: Model, name: str) -> ModelNodeView:
    """Return an editable view of one model node."""
    if not isinstance(model, Model):
        raise InvalidParameterError("model_node_view expects a Model instance.")
    if not isinstance(name, str) or name not in model._nodes:
        raise InvalidParameterError(f"Unknown node {name!r}.")
    return _node_view_from_spec(name, model._nodes[name])


def list_model_nodes(model: Model) -> tuple[ModelNodeView, ...]:
    """Return editable views of every node in declaration order."""
    if not isinstance(model, Model):
        raise InvalidParameterError("list_model_nodes expects a Model instance.")
    return tuple(
        _node_view_from_spec(name, spec) for name, spec in model._nodes.items()
    )


def model_node_dependents(model: Model, name: str) -> tuple[str, ...]:
    """Return node names that currently reference ``name``."""
    if not isinstance(model, Model):
        raise InvalidParameterError("model_node_dependents expects a Model instance.")
    if name not in model._nodes:
        return ()
    return tuple(
        other
        for other, spec in model._nodes.items()
        if other != name and name in _node_dependencies(spec)
    )


def format_model_node_value(value: Any) -> str:
    """Format an input/parameter value as JSON text for editor forms."""
    try:
        if isinstance(value, (dict, list)):
            return json.dumps(
                _strict_json_value(value),
                indent=2,
                ensure_ascii=False,
                allow_nan=False,
            )
        return json.dumps(
            _strict_json_value(value),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError):
        return str(value)


def parse_model_node_value(text: str) -> Any:
    """Parse a JSON/YAML scalar, list or mapping value from editor text."""
    if not isinstance(text, str) or not text.strip():
        raise InvalidParameterError("Value must not be empty.")
    try:
        value = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise InvalidParameterError(f"Invalid value literal: {exc}") from exc
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"Value must be a finite JSON-compatible number, string, list or mapping: {exc}"
        ) from exc
    return _strict_json_value(value)


def _validate_editor_node_name(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise InvalidParameterError("Node name must not be empty.")
    candidate = name.strip()
    if not _NODE_NAME_RE.match(candidate):
        raise InvalidParameterError(
            f"Node name {candidate!r} must be a valid identifier "
            "(letters, digits and underscore, not starting with a digit)."
        )
    return candidate


def _normalize_node_desc(value: Any) -> str:
    return str(value or "").strip()


def _normalize_node_inputs(
    inputs: Any,
    *,
    expression: bool,
) -> dict[str, str] | tuple[str, ...] | str | None:
    if inputs is None:
        return None
    if isinstance(inputs, Mapping):
        mapping: dict[str, str] = {}
        for key, value in inputs.items():
            if not isinstance(key, str) or not key.strip():
                raise InvalidParameterError(
                    "Dependency keys must be non-empty strings."
                )
            if not isinstance(value, str) or not value.strip():
                raise InvalidParameterError(
                    "Dependency node names must be non-empty strings."
                )
            mapping[key.strip()] = value.strip()
        return mapping or None
    if expression:
        raise InvalidParameterError(
            "Formula inputs must map expression variables to node names."
        )
    if isinstance(inputs, str):
        stripped = inputs.strip()
        return (stripped,) if stripped else None
    if isinstance(inputs, Sequence) and not isinstance(inputs, (bytes, bytearray)):
        values = tuple(str(item).strip() for item in inputs if str(item).strip())
        return values or None
    raise InvalidParameterError(
        "Operation inputs must be a mapping, a sequence or a node name."
    )


def _build_node_spec(
    *,
    name: str,
    node_type: str,
    description: str | None = "",
    value: Any = None,
    distribution_type: str | None = None,
    parameters: Mapping[str, Any] | None = None,
    truncation: Mapping[str, Any] | None = None,
    expression: str | None = None,
    operation: str | None = None,
    inputs: Any = None,
    rowwise: bool = False,
) -> Any:
    normalized_name = _validate_editor_node_name(name)
    normalized_type = str(node_type or "").strip().lower()
    if normalized_type not in _MODEL_NODE_TYPES:
        raise InvalidParameterError(
            f"Unknown node type {node_type!r}; choose one of: "
            + ", ".join(_MODEL_NODE_TYPES)
        )
    desc = _normalize_node_desc(description)
    temp = Model()

    def add_node() -> None:
        if normalized_type == "input":
            temp.add_input(normalized_name, copy.deepcopy(value), desc)
            return
        if normalized_type == "distribution":
            if not isinstance(distribution_type, str) or not distribution_type.strip():
                raise InvalidParameterError(
                    "Distribution node requires a distribution type."
                )
            raw_parameters = {} if parameters is None else parameters
            if not isinstance(raw_parameters, Mapping):
                raise InvalidParameterError(
                    "Distribution parameters must be a mapping."
                )
            raw_truncation = {} if truncation is None else truncation
            if not isinstance(raw_truncation, Mapping):
                raise InvalidParameterError("Truncation must be a mapping.")
            unknown_truncation = set(raw_truncation) - {"lower", "upper"}
            if unknown_truncation:
                raise InvalidParameterError(
                    f"Unknown truncation keys: {sorted(unknown_truncation)}."
                )
            lower = raw_truncation.get("lower")
            upper = raw_truncation.get("upper")
            for bound_name, bound in (("lower", lower), ("upper", upper)):
                if bound is None:
                    continue
                if (
                    isinstance(bound, bool)
                    or not isinstance(bound, numbers.Real)
                    or not math.isfinite(float(bound))
                ):
                    raise InvalidParameterError(
                        f"Truncation {bound_name} must be a finite number or empty."
                    )
            distribution = get_distribution(
                distribution_type.strip(),
                copy.deepcopy(dict(raw_parameters)),
                lower=float(lower) if lower is not None else None,
                upper=float(upper) if upper is not None else None,
            )
            temp.add_distribution(normalized_name, distribution, description=desc)
            return
        if normalized_type == "formula":
            if not isinstance(expression, str):
                raise InvalidParameterError("Formula node requires an expression.")
            normalized_inputs = _normalize_node_inputs(inputs, expression=True)
            temp.add_formula(
                normalized_name,
                expression,
                incoming_nodes=normalized_inputs,
                description=desc,
                rowwise=bool(rowwise),
            )
            return
        if normalized_type == "operation":
            if not isinstance(operation, str) or not operation.strip():
                raise InvalidParameterError(
                    "Operation node requires a registered operation name."
                )
            normalized_inputs = _normalize_node_inputs(inputs, expression=False)
            temp.add_operation(
                normalized_name,
                operation.strip(),
                incoming_nodes={} if normalized_inputs is None else normalized_inputs,
                description=desc,
                rowwise=bool(rowwise),
            )
            return
        if normalized_type == "output":
            normalized_inputs = _normalize_node_inputs(
                inputs,
                expression=isinstance(expression, str) and operation is None,
            )
            if isinstance(expression, str) and operation is None:
                temp.add_output_formula(
                    normalized_name,
                    expression,
                    incoming_nodes=normalized_inputs
                    if isinstance(normalized_inputs, Mapping)
                    else None,
                    description=desc,
                    rowwise=bool(rowwise),
                )
            elif isinstance(operation, str) and operation.strip():
                temp.add_output(
                    normalized_name,
                    operation.strip(),
                    incoming_nodes={}
                    if normalized_inputs is None
                    else normalized_inputs,
                    description=desc,
                    rowwise=bool(rowwise),
                )
            else:
                raise InvalidParameterError(
                    "Output node requires an expression or registered operation."
                )
            return
        raise InvalidParameterError(f"Unsupported node type {normalized_type!r}.")

    try:
        add_node()
    except ModelValidationError as exc:
        raise InvalidParameterError(str(exc)) from exc
    return temp._nodes[normalized_name]


def add_model_node(
    model: Model,
    *,
    name: str,
    node_type: str,
    description: str | None = "",
    value: Any = None,
    distribution_type: str | None = None,
    parameters: Mapping[str, Any] | None = None,
    truncation: Mapping[str, Any] | None = None,
    expression: str | None = None,
    operation: str | None = None,
    inputs: Any = None,
    rowwise: bool = False,
) -> Model:
    """Return a cloned model with a new configured node (draft-safe)."""
    if not isinstance(model, Model):
        raise InvalidParameterError("add_model_node expects a Model instance.")
    spec = _build_node_spec(
        name=name,
        node_type=node_type,
        description=description,
        value=value,
        distribution_type=distribution_type,
        parameters=parameters,
        truncation=truncation,
        expression=expression,
        operation=operation,
        inputs=inputs,
        rowwise=rowwise,
    )
    cloned = model.clone()
    if spec.name in cloned._nodes:
        raise InvalidParameterError(f"Node {spec.name!r} already exists.")
    cloned._nodes[spec.name] = spec
    return cloned


def _rewrite_expression_variables(source: str, old: str, new: str) -> str:
    if not isinstance(source, str) or old not in source or old == new:
        return source
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except (tokenize.TokenError, IndentationError):
        return re.sub(rf"\b{re.escape(old)}\b", new, source)
    rewritten: list[tokenize.TokenInfo] = []
    for index, token in enumerate(tokens):
        if token.type == tokenize.NAME and token.string == old:
            lookahead = index + 1
            while lookahead < len(tokens) and tokens[lookahead].type in {
                tokenize.NL,
                tokenize.NEWLINE,
                tokenize.INDENT,
                tokenize.DEDENT,
            }:
                lookahead += 1
            is_call = lookahead < len(tokens) and tokens[lookahead].string == "("
            if not is_call:
                token = tokenize.TokenInfo(
                    token.type,
                    new,
                    token.start,
                    token.end,
                    token.line,
                )
        rewritten.append(token)
    try:
        return tokenize.untokenize(rewritten)
    except Exception:  # pragma: no cover - defensive tokenizer fallback
        return re.sub(rf"\b{re.escape(old)}\b", new, source)


def _rename_expression_spec(spec: Any, old: str, new: str) -> None:
    mapping = (
        dict(spec.incoming_nodes) if isinstance(spec.incoming_nodes, Mapping) else None
    )
    rename_expression_source = False
    if mapping is not None:
        updated: dict[str, str] = {}
        for key, source in mapping.items():
            if source == old:
                if str(key) == old:
                    updated[new] = new
                    rename_expression_source = True
                else:
                    updated[str(key)] = new
            else:
                updated[str(key)] = str(source)
        spec.incoming_nodes = updated
    else:
        rename_expression_source = spec.expression_source is not None
    if rename_expression_source and spec.expression_source is not None:
        spec.expression_source = _rewrite_expression_variables(
            spec.expression_source, old, new
        )
        try:
            spec.expression = compile_expression(spec.expression_source)
            spec.expression_error = None
        except ExpressionError as exc:
            spec.expression = None
            spec.expression_error = exc


def _rename_node_references(model: Model, old: str, new: str) -> None:
    for spec in model._nodes.values():
        if spec.node_type in {"operation", "output"}:
            if _is_expression_spec(spec):
                _rename_expression_spec(spec, old, new)
                continue
            incoming = spec.incoming_nodes
            if isinstance(incoming, Mapping):
                spec.incoming_nodes = {
                    key: (new if source == old else source)
                    for key, source in incoming.items()
                }
            elif isinstance(incoming, tuple):
                spec.incoming_nodes = tuple(
                    new if source == old else source for source in incoming
                )
            elif isinstance(incoming, str) and incoming == old:
                spec.incoming_nodes = (new,)
    if getattr(model, "_correlations", None):
        updated_correlations = []
        for nodes, matrix in model._correlations:
            updated_nodes = tuple(new if node == old else node for node in nodes)
            updated_correlations.append((updated_nodes, matrix))
        model._correlations = updated_correlations
    scenarios = getattr(model, "declared_scenarios", None)
    if isinstance(scenarios, Mapping) and scenarios:
        updated_scenarios: dict[str, Any] = {}
        for scenario_name, scenario in scenarios.items():
            if isinstance(scenario, Scenario):
                scenario = dataclasses.replace(
                    scenario,
                    inputs={
                        (new if key == old else key): value
                        for key, value in scenario.inputs.items()
                    },
                    distributions={
                        (new if key == old else key): value
                        for key, value in scenario.distributions.items()
                    },
                )
            updated_scenarios[str(scenario_name)] = scenario
        model.declared_scenarios = updated_scenarios


def rename_model_node(model: Model, old_name: str, new_name: str) -> Model:
    """Return a cloned model with a node renamed and references updated."""
    if not isinstance(model, Model):
        raise InvalidParameterError("rename_model_node expects a Model instance.")
    if not isinstance(old_name, str) or old_name not in model._nodes:
        raise InvalidParameterError(f"Unknown node {old_name!r}.")
    target = _validate_editor_node_name(new_name)
    if target == old_name:
        return model.clone()
    if target in model._nodes:
        raise InvalidParameterError(f"Node {target!r} already exists.")
    cloned = model.clone()
    updated_nodes: dict[str, Any] = {}
    for name, spec in cloned._nodes.items():
        if name == old_name:
            spec.name = target
            updated_nodes[target] = spec
        else:
            updated_nodes[name] = spec
    cloned._nodes = updated_nodes
    _rename_node_references(cloned, old_name, target)
    return cloned


def replace_model_node(
    model: Model,
    name: str,
    *,
    new_name: str | None = None,
    node_type: str,
    description: str | None = "",
    value: Any = None,
    distribution_type: str | None = None,
    parameters: Mapping[str, Any] | None = None,
    truncation: Mapping[str, Any] | None = None,
    expression: str | None = None,
    operation: str | None = None,
    inputs: Any = None,
    rowwise: bool = False,
) -> Model:
    """Return a cloned model with one node reconfigured and optionally renamed."""
    if not isinstance(model, Model):
        raise InvalidParameterError("replace_model_node expects a Model instance.")
    if not isinstance(name, str) or name not in model._nodes:
        raise InvalidParameterError(f"Unknown node {name!r}.")
    target = _validate_editor_node_name(new_name if new_name is not None else name)
    if target != name and target in model._nodes:
        raise InvalidParameterError(f"Node {target!r} already exists.")
    spec = _build_node_spec(
        name=target,
        node_type=node_type,
        description=description,
        value=value,
        distribution_type=distribution_type,
        parameters=parameters,
        truncation=truncation,
        expression=expression,
        operation=operation,
        inputs=inputs,
        rowwise=rowwise,
    )
    cloned = model.clone()
    updated_nodes: dict[str, Any] = {}
    for existing_name, existing_spec in cloned._nodes.items():
        if existing_name == name:
            updated_nodes[target] = spec
        else:
            updated_nodes[existing_name] = existing_spec
    cloned._nodes = updated_nodes
    if target != name:
        _rename_node_references(cloned, name, target)
    return cloned


def remove_model_node(model: Model, name: str) -> Model:
    """Return a cloned model with one node removed.

    Dependent references are intentionally left in place so validation can
    highlight invalid edges until the user updates the dependent nodes.
    """
    if not isinstance(model, Model):
        raise InvalidParameterError("remove_model_node expects a Model instance.")
    if not isinstance(name, str) or name not in model._nodes:
        raise InvalidParameterError(f"Unknown node {name!r}.")
    cloned = model.clone()
    del cloned._nodes[name]
    return cloned


def validate_formula_expression(
    model: Model | None,
    expression: str,
    *,
    input_mapping: Mapping[str, str] | None = None,
    node_name: str | None = None,
) -> FormulaValidation:
    """Validate a safe formula and its variable references without mutation."""
    if expression is None:
        expression = ""
    if not isinstance(expression, str):
        return FormulaValidation(
            expression=str(expression),
            errors=(
                ValidationIssue(
                    code="invalid_expression",
                    message="Formula expression must be a string.",
                    node=node_name,
                ),
            ),
        )
    if not expression.strip():
        return FormulaValidation(
            expression=expression,
            errors=(
                ValidationIssue(
                    code="invalid_expression",
                    message="Formula expression must not be empty.",
                    node=node_name,
                ),
            ),
        )
    try:
        compiled = compile_expression(expression)
    except ExpressionSyntaxError as exc:
        return FormulaValidation(
            expression=expression,
            errors=(
                ValidationIssue(
                    code="expression_syntax_error",
                    message=str(exc),
                    node=node_name,
                ),
            ),
        )
    except UnsafeExpressionError as exc:
        return FormulaValidation(
            expression=expression,
            errors=(
                ValidationIssue(
                    code="unsafe_expression",
                    message=str(exc),
                    node=node_name,
                ),
            ),
        )
    except ExpressionError as exc:
        return FormulaValidation(
            expression=expression,
            errors=(
                ValidationIssue(
                    code="invalid_expression",
                    message=str(exc),
                    node=node_name,
                ),
            ),
        )
    errors: list[ValidationIssue] = []
    mapping = (
        {str(key): str(value) for key, value in input_mapping.items()}
        if isinstance(input_mapping, Mapping)
        else {}
    )
    for variable in compiled.references:
        source = mapping.get(variable, variable)
        position = compiled.position_of(variable)
        position_text = f" at position {position}" if position else ""
        if node_name is not None and source == node_name:
            errors.append(
                ValidationIssue(
                    code="cycle",
                    message=(
                        f"Formula node {node_name!r} cannot depend on itself "
                        f"through variable {variable!r}."
                    ),
                    node=node_name,
                )
            )
            continue
        if model is None:
            continue
        if source not in model._nodes:
            errors.append(
                ValidationIssue(
                    code="unknown_variable",
                    message=(
                        f"Formula variable {variable!r}{position_text} references "
                        f"unknown node {source!r}."
                    ),
                    node=node_name,
                )
            )
        elif model._nodes[source].node_type == "output":
            errors.append(
                ValidationIssue(
                    code="output_as_input",
                    message=(
                        f"Output node {source!r} cannot be used as an input "
                        f"(variable {variable!r}{position_text})."
                    ),
                    node=node_name,
                )
            )
    return FormulaValidation(
        expression=expression,
        variables=tuple(compiled.references),
        errors=tuple(errors),
    )


# Backward-compatible service wrapper; the shared implementation and
# deterministic layout live in :mod:`skrisk.dag`.
def build_model_graph(
    model: Model,
    report: ValidationReport | None = None,
) -> ModelDAG:
    """Build a deterministic read-only DAG preview with auto-layout positions."""
    return build_model_dag(model, report=report)


def operation_catalog() -> list[dict[str, Any]]:
    """Return metadata for every registered operation for editor forms."""
    catalog: list[dict[str, Any]] = []
    for name in sorted(OPERATION_REGISTRY):
        spec = OPERATION_REGISTRY[name]
        try:
            signature = inspect.signature(spec.function)
            variadic = any(
                parameter.kind == inspect.Parameter.VAR_POSITIONAL
                for parameter in signature.parameters.values()
            )
        except (TypeError, ValueError):
            variadic = False
        catalog.append(
            {
                "name": name,
                "parameters": list(spec.parameters),
                "variadic": variadic,
                "description": spec.description,
            }
        )
    return catalog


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
        has_truncation_fields = False
        for field in dataclasses.fields(cls):
            if field.name in {"lower", "upper"}:
                has_truncation_fields = True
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
        supports_truncation = bool(
            has_truncation_fields
            and cls._validate_truncation is Distribution._validate_truncation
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


@dataclass(frozen=True)
class DistributionPreview:
    """Validated distribution definition and sampled PDF/CDF preview data.

    Attributes
    ----------
    distribution_type : str
        Registry distribution name.
    parameters : dict
        Parsed parameters supplied by the caller.
    truncation : dict
        Effective lower/upper truncation bounds supplied by the caller.
    is_valid : bool
        Whether the definition is valid and preview arrays are populated.
    errors : tuple of str
        Validation error messages when ``is_valid`` is false.
    x : tuple
        Numeric grid values or categorical labels.
    pdf : tuple of float
        Probability density/mass values aligned with ``x``.
    cdf : tuple of float
        Cumulative probabilities aligned with ``x``.
    mean, std : float or None
        Distribution moments when available.
    support_lower, support_upper : Any
        Numeric support bounds or categorical labels.
    is_discrete, is_categorical, is_truncated : bool
        Distribution characteristics for chart rendering.
    """

    distribution_type: str
    parameters: dict[str, Any] = dataclasses.field(default_factory=dict)
    truncation: dict[str, float | None] = dataclasses.field(default_factory=dict)
    is_valid: bool = False
    errors: tuple[str, ...] = ()
    x: tuple[Any, ...] = ()
    pdf: tuple[float, ...] = ()
    cdf: tuple[float, ...] = ()
    mean: float | None = None
    std: float | None = None
    support_lower: Any = None
    support_upper: Any = None
    is_discrete: bool = False
    is_categorical: bool = False
    is_truncated: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe preview payload for UI and tests."""
        return _strict_json_value(
            {
                "distribution_type": self.distribution_type,
                "parameters": dict(self.parameters),
                "truncation": dict(self.truncation),
                "is_valid": self.is_valid,
                "errors": list(self.errors),
                "x": list(self.x),
                "pdf": list(self.pdf),
                "cdf": list(self.cdf),
                "mean": self.mean,
                "std": self.std,
                "support_lower": self.support_lower,
                "support_upper": self.support_upper,
                "is_discrete": self.is_discrete,
                "is_categorical": self.is_categorical,
                "is_truncated": self.is_truncated,
            }
        )


@dataclass(frozen=True)
class ModelCorrelationGroup:
    """One target correlation group stored on a model."""

    index: int
    nodes: tuple[str, ...]
    matrix: tuple[tuple[float, ...], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "nodes": list(self.nodes),
            "matrix": [list(row) for row in self.matrix],
        }


@dataclass(frozen=True)
class ModelScenarioView:
    """Editable view of one declared scenario stored on a model."""

    index: int
    name: str
    description: str = ""
    weight: float = 1.0
    inputs: dict[str, Any] = dataclasses.field(default_factory=dict)
    distributions: dict[str, Any] = dataclasses.field(default_factory=dict)
    settings: dict[str, Any] = dataclasses.field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return _strict_json_value(
            {
                "index": self.index,
                "name": self.name,
                "description": self.description,
                "weight": self.weight,
                "inputs": dict(self.inputs),
                "distributions": dict(self.distributions),
                "settings": dict(self.settings),
            }
        )


@dataclass(frozen=True)
class CorrelationValidation:
    """Validation result for a correlation group being edited."""

    nodes: tuple[str, ...]
    matrix: tuple[tuple[float, ...], ...] | None = None
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    minimum_eigenvalue: float | None = None

    @property
    def is_valid(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return _strict_json_value(
            {
                "nodes": list(self.nodes),
                "matrix": [list(row) for row in self.matrix]
                if self.matrix is not None
                else None,
                "errors": list(self.errors),
                "warnings": list(self.warnings),
                "minimum_eigenvalue": self.minimum_eigenvalue,
                "is_valid": self.is_valid,
            }
        )


@dataclass(frozen=True)
class FitUploadInspection:
    """Summary of an uploaded CSV/XLSX fitting dataset."""

    filename: str
    format: str
    columns: tuple[str, ...]
    n_rows: int
    n_columns: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "format": self.format,
            "columns": list(self.columns),
            "n_rows": self.n_rows,
            "n_columns": self.n_columns,
        }


def _normalize_preview_truncation(
    truncation: Mapping[str, Any] | None,
) -> tuple[dict[str, float], str | None]:
    if truncation is None:
        return {}, None
    if not isinstance(truncation, Mapping):
        return {}, "Truncation bounds must be a mapping."
    unknown = set(truncation) - {"lower", "upper"}
    if unknown:
        return {}, f"Unknown truncation keys: {sorted(unknown)}."
    normalized: dict[str, float] = {}
    for bound_name in ("lower", "upper"):
        bound = truncation.get(bound_name)
        if bound is None:
            continue
        if (
            isinstance(bound, bool)
            or not isinstance(bound, numbers.Real)
            or not math.isfinite(float(bound))
        ):
            return {}, f"Truncation {bound_name} must be a finite number or empty."
        normalized[bound_name] = float(bound)
    return normalized, None


def preview_distribution(
    distribution_type: str,
    parameters: Mapping[str, Any] | None = None,
    truncation: Mapping[str, Any] | None = None,
) -> DistributionPreview:
    """Validate a distribution definition and compute PDF/CDF preview samples."""
    normalized_type = str(distribution_type or "").strip()
    if not normalized_type:
        return DistributionPreview(
            distribution_type="",
            is_valid=False,
            errors=("Distribution type must not be empty.",),
        )
    if parameters is not None and not isinstance(parameters, Mapping):
        return DistributionPreview(
            distribution_type=normalized_type,
            is_valid=False,
            errors=("Distribution parameters must be a mapping.",),
        )
    normalized_parameters = (
        {} if parameters is None else copy.deepcopy(dict(parameters))
    )
    normalized_truncation, truncation_error = _normalize_preview_truncation(truncation)
    if truncation_error is not None:
        return DistributionPreview(
            distribution_type=normalized_type,
            parameters=normalized_parameters,
            is_valid=False,
            errors=(truncation_error,),
        )
    try:
        distribution = get_distribution(
            normalized_type,
            normalized_parameters,
            lower=normalized_truncation.get("lower"),
            upper=normalized_truncation.get("upper"),
        )
    except (
        InvalidParameterError,
        UnknownDistributionError,
        TypeError,
        ValueError,
        OverflowError,
    ) as exc:
        return DistributionPreview(
            distribution_type=normalized_type,
            parameters=normalized_parameters,
            truncation=normalized_truncation,
            is_valid=False,
            errors=(str(exc),),
        )
    is_discrete = isinstance(distribution, DiscreteDistribution)
    is_categorical = distribution.kind == "categorical"
    mean: float | None
    std: float | None
    try:
        mean = float(distribution.mean())
    except Exception:
        mean = None
    try:
        std = float(distribution.std())
    except Exception:
        std = None

    x_values: list[Any]
    pdf_values: list[float]
    cdf_values: list[float]
    support_lower: Any
    support_upper: Any
    if is_categorical:
        labels = list(distribution.labels)
        probabilities = [float(item) for item in distribution.probabilities]
        x_values = labels
        pdf_values = probabilities
        cdf_values = [float(item) for item in np.cumsum(probabilities)]
        support_lower = labels[0] if labels else None
        support_upper = labels[-1] if labels else None
    else:
        raw_lower, raw_upper = distribution.support()
        lower = float(raw_lower)
        upper = float(raw_upper)
        support_lower, support_upper = lower, upper
        if math.isfinite(lower) and math.isfinite(upper) and upper > lower:
            domain_lower, domain_upper = lower, upper
        else:
            try:
                q_lower, q_upper = (
                    float(item) for item in distribution.ppf(np.array([0.001, 0.999]))
                )
            except Exception:
                center = mean if mean is not None and math.isfinite(mean) else 0.0
                spread = (
                    std if std is not None and math.isfinite(std) and std > 0 else 1.0
                )
                q_lower, q_upper = center - 4.0 * spread, center + 4.0 * spread
            domain_lower = max(lower, q_lower) if math.isfinite(lower) else q_lower
            domain_upper = min(upper, q_upper) if math.isfinite(upper) else q_upper
            if not math.isfinite(domain_lower) or not math.isfinite(domain_upper):
                domain_lower, domain_upper = -1.0, 1.0
            if domain_upper <= domain_lower:
                domain_upper = domain_lower + 1.0
        if is_discrete:
            span = domain_upper - domain_lower
            if math.isfinite(span) and span <= 200:
                start = math.floor(domain_lower)
                stop = math.ceil(domain_upper)
                grid = np.arange(start, stop + 1, dtype=float)
            else:
                grid = np.linspace(domain_lower, domain_upper, 121)
        else:
            grid = np.linspace(domain_lower, domain_upper, 121)
        pdf_raw = np.asarray(distribution.pdf(grid), dtype=float)
        cdf_raw = np.asarray(distribution.cdf(grid), dtype=float)
        if pdf_raw.ndim == 0:
            pdf_raw = np.full(grid.shape, float(pdf_raw))
        if cdf_raw.ndim == 0:
            cdf_raw = np.full(grid.shape, float(cdf_raw))
        pdf_raw = np.nan_to_num(pdf_raw, nan=0.0, posinf=0.0, neginf=0.0)
        cdf_raw = np.clip(
            np.nan_to_num(cdf_raw, nan=0.0, posinf=1.0, neginf=0.0),
            0.0,
            1.0,
        )
        x_values = [float(item) for item in grid]
        pdf_values = [float(max(0.0, item)) for item in pdf_raw]
        cdf_values = [float(item) for item in cdf_raw]
    return DistributionPreview(
        distribution_type=normalized_type,
        parameters=normalized_parameters,
        truncation=normalized_truncation,
        is_valid=True,
        x=tuple(x_values),
        pdf=tuple(pdf_values),
        cdf=tuple(cdf_values),
        mean=mean,
        std=std,
        support_lower=support_lower,
        support_upper=support_upper,
        is_discrete=is_discrete,
        is_categorical=is_categorical,
        is_truncated=bool(distribution.is_truncated),
    )


_DISCRETE_DISTRIBUTION_KINDS = frozenset(
    {
        "binomial",
        "categorical",
        "discrete",
        "empirical",
        "geometric",
        "negative_binomial",
        "poisson",
        "zipf",
    }
)


def list_model_correlations(model: Model) -> tuple[ModelCorrelationGroup, ...]:
    """Return all correlation groups defined on an in-memory model."""
    if not isinstance(model, Model):
        raise InvalidParameterError("list_model_correlations expects a Model instance.")
    groups: list[ModelCorrelationGroup] = []
    for index, (nodes, matrix) in enumerate(getattr(model, "_correlations", [])):
        try:
            array = np.asarray(matrix, dtype=float)
            if array.ndim == 2:
                converted = tuple(
                    tuple(float(value) for value in row) for row in array.tolist()
                )
            else:
                converted = ()
        except (TypeError, ValueError):
            converted = ()
        groups.append(
            ModelCorrelationGroup(
                index=index,
                nodes=tuple(str(node) for node in nodes),
                matrix=converted,
            )
        )
    return tuple(groups)


def _distribution_kind_for_spec(spec: Any) -> str | None:
    distribution = getattr(spec, "distribution", None)
    if isinstance(distribution, Distribution):
        return str(distribution.kind)
    if isinstance(distribution, str):
        return distribution
    return None


def validate_model_correlation(
    model: Model,
    nodes: Sequence[str],
    matrix: Any,
    *,
    group_index: int | None = None,
) -> CorrelationValidation:
    """Validate selected correlation nodes and matrix constraints for the editor."""
    if not isinstance(model, Model):
        raise InvalidParameterError(
            "validate_model_correlation expects a Model instance."
        )
    if isinstance(nodes, str):
        node_list = [nodes]
    elif isinstance(nodes, Sequence) and not isinstance(nodes, (bytes, bytearray)):
        node_list = [str(node) for node in nodes]
    else:
        return CorrelationValidation(
            nodes=(),
            errors=("Correlation nodes must be a sequence of node names.",),
        )
    normalized_nodes = tuple(node_list)
    errors: list[str] = []
    warnings: list[str] = []
    if len(normalized_nodes) < 2:
        errors.append("Correlations require at least two distribution nodes.")
    if len(set(normalized_nodes)) != len(normalized_nodes):
        errors.append("Correlation nodes must be distinct.")
    for node in normalized_nodes:
        if node not in model._nodes:
            errors.append(f"Unknown node {node!r}.")
            continue
        spec = model._nodes[node]
        if spec.node_type != "distribution":
            errors.append(f"Node {node!r} is not a distribution node.")
            continue
        distribution = spec.distribution
        kind = _distribution_kind_for_spec(spec)
        if isinstance(distribution, DiscreteDistribution) or (
            kind in _DISCRETE_DISTRIBUTION_KINDS
        ):
            warnings.append(
                f"Node {node!r} is discrete; correlations use Iman-Conover rank "
                "adjustment and achieved Spearman correlations may differ due to ties."
            )
        elif kind is not None and kind not in {
            "normal",
            "uniform",
            "triangular",
            "pert",
            "lognormal",
            "beta",
            "gamma",
            "weibull",
            "exponential",
            "histogram",
            "gumbel",
            "laplace",
            "logistic",
            "pareto",
            "power",
            "rayleigh",
            "standard_normal",
            "vonmises",
            "wald",
        }:
            warnings.append(
                f"Node {node!r} uses fallback rank adjustment for correlations."
            )
    for index, (other_nodes, _other_matrix) in enumerate(
        getattr(model, "_correlations", [])
    ):
        if group_index is not None and index == group_index:
            continue
        for node in normalized_nodes:
            if node in other_nodes:
                errors.append(
                    f"Node {node!r} already participates in correlation[{index}]."
                )

    normalized_matrix: tuple[tuple[float, ...], ...] | None = None
    minimum_eigenvalue: float | None = None
    if matrix is None:
        errors.append("Correlation matrix is required.")
    else:
        try:
            array = np.asarray(matrix, dtype=float)
        except (TypeError, ValueError) as exc:
            errors.append(f"Correlation matrix must be numeric: {exc}")
            array = None
        if array is not None:
            if array.ndim != 2 or array.shape != (
                len(normalized_nodes),
                len(normalized_nodes),
            ):
                errors.append(
                    f"Correlation matrix dimensions {array.shape} do not match "
                    f"{len(normalized_nodes)} nodes "
                    f"(expected ({len(normalized_nodes)}, {len(normalized_nodes)}))."
                )
            else:
                if np.isfinite(array).all():
                    normalized_matrix = tuple(
                        tuple(float(value) for value in row) for row in array.tolist()
                    )
                    try:
                        symmetric = (array + array.T) / 2.0
                        minimum_eigenvalue = float(np.linalg.eigvalsh(symmetric)[0])
                    except np.linalg.LinAlgError:
                        minimum_eigenvalue = None
                try:
                    validate_correlation_matrix(array)
                except InvalidParameterError as exc:
                    errors.append(str(exc))
    return CorrelationValidation(
        nodes=normalized_nodes,
        matrix=normalized_matrix,
        errors=tuple(errors),
        warnings=tuple(dict.fromkeys(warnings)),
        minimum_eigenvalue=minimum_eigenvalue,
    )


def validate_correlation_matrix_editor(
    nodes: Sequence[str],
    matrix: Any,
) -> CorrelationValidation:
    """Validate a correlation matrix independently of a model."""
    normalized_nodes = tuple(str(node) for node in nodes)
    errors: list[str] = []
    if len(normalized_nodes) < 2:
        errors.append("Correlations require at least two distribution nodes.")
    if len(set(normalized_nodes)) != len(normalized_nodes):
        errors.append("Correlation nodes must be distinct.")
    normalized_matrix: tuple[tuple[float, ...], ...] | None = None
    minimum_eigenvalue: float | None = None
    try:
        array = np.asarray(matrix, dtype=float)
    except (TypeError, ValueError) as exc:
        errors.append(f"Correlation matrix must be numeric: {exc}")
        array = None
    if array is not None:
        if array.ndim != 2 or array.shape != (
            len(normalized_nodes),
            len(normalized_nodes),
        ):
            errors.append(
                f"Correlation matrix dimensions {array.shape} do not match "
                f"{len(normalized_nodes)} nodes (expected "
                f"({len(normalized_nodes)}, {len(normalized_nodes)}))."
            )
        else:
            if np.isfinite(array).all():
                normalized_matrix = tuple(
                    tuple(float(value) for value in row) for row in array.tolist()
                )
                try:
                    minimum_eigenvalue = float(
                        np.linalg.eigvalsh((array + array.T) / 2.0)[0]
                    )
                except np.linalg.LinAlgError:
                    minimum_eigenvalue = None
            try:
                validate_correlation_matrix(array)
            except InvalidParameterError as exc:
                errors.append(str(exc))
    return CorrelationValidation(
        nodes=normalized_nodes,
        matrix=normalized_matrix,
        errors=tuple(errors),
        minimum_eigenvalue=minimum_eigenvalue,
    )


def set_model_correlation_group(
    model: Model,
    nodes: Sequence[str],
    matrix: Any,
    *,
    group_index: int | None = None,
) -> Model:
    """Return a cloned model with a validated correlation group added/replaced."""
    if not isinstance(model, Model):
        raise InvalidParameterError(
            "set_model_correlation_group expects a Model instance."
        )
    if group_index is not None:
        if (
            isinstance(group_index, bool)
            or not isinstance(group_index, numbers.Integral)
            or group_index < 0
            or group_index >= len(getattr(model, "_correlations", []))
        ):
            raise InvalidParameterError(
                f"Unknown correlation group index {group_index!r}."
            )
    validation = validate_model_correlation(
        model,
        nodes,
        matrix,
        group_index=group_index,
    )
    if not validation.is_valid:
        raise InvalidParameterError("\n".join(validation.errors))
    assert validation.matrix is not None
    array = np.asarray(validation.matrix, dtype=float)
    cloned = model.clone()
    group = (tuple(validation.nodes), array)
    if group_index is None:
        cloned._correlations.append(group)
    else:
        cloned._correlations[int(group_index)] = group
    return cloned


def remove_model_correlation_group(model: Model, group_index: int) -> Model:
    """Return a cloned model with one correlation group removed."""
    if not isinstance(model, Model):
        raise InvalidParameterError(
            "remove_model_correlation_group expects a Model instance."
        )
    groups = getattr(model, "_correlations", [])
    if (
        isinstance(group_index, bool)
        or not isinstance(group_index, numbers.Integral)
        or group_index < 0
        or group_index >= len(groups)
    ):
        raise InvalidParameterError(f"Unknown correlation group index {group_index!r}.")
    cloned = model.clone()
    del cloned._correlations[int(group_index)]
    return cloned


def _scenario_object(name: str, value: Any) -> Scenario:
    if isinstance(value, Scenario):
        return value
    if isinstance(value, Mapping):
        return Scenario.from_dict(value, name=name)
    raise InvalidParameterError(f"Scenario {name!r} must be a Scenario or mapping.")


def list_model_scenarios(model: Model) -> tuple[ModelScenarioView, ...]:
    """Return editable views of all declared scenarios on a model."""
    if not isinstance(model, Model):
        raise InvalidParameterError("list_model_scenarios expects a Model instance.")
    views: list[ModelScenarioView] = []
    for index, (name, value) in enumerate(
        (getattr(model, "declared_scenarios", {}) or {}).items()
    ):
        scenario = _scenario_object(str(name), value)
        serialized = scenario.to_dict()
        views.append(
            ModelScenarioView(
                index=index,
                name=str(name),
                description=str(serialized.get("description") or ""),
                weight=float(serialized.get("weight", 1.0)),
                inputs=copy.deepcopy(dict(serialized.get("inputs") or {})),
                distributions=copy.deepcopy(
                    dict(serialized.get("distributions") or {})
                ),
                settings=copy.deepcopy(dict(serialized.get("settings") or {})),
            )
        )
    return tuple(views)


def set_model_scenario(
    model: Model,
    *,
    name: str,
    description: str = "",
    weight: Any = 1.0,
    inputs: Mapping[str, Any] | None = None,
    distributions: Mapping[str, Any] | None = None,
    settings: Mapping[str, Any] | None = None,
    original_name: str | None = None,
) -> Model:
    """Return a cloned model with a validated scenario added or updated.

    Scenario overrides use the portable model scenario format: input values,
    distribution parameter mappings (or full distribution mappings), and
    settings (``seed``, ``nsim`` or ``sampling``). Validation serializes the
    candidate model so unknown nodes, bad parameters, invalid weights/settings
    and duplicate names produce actionable errors before anything is saved.
    """
    if not isinstance(model, Model):
        raise InvalidParameterError("set_model_scenario expects a Model instance.")
    if not isinstance(name, str) or not name.strip():
        raise InvalidParameterError("Scenario name must be a non-empty string.")
    scenario_name = name.strip()
    existing = dict(getattr(model, "declared_scenarios", {}) or {})
    old_name = original_name.strip() if isinstance(original_name, str) else None
    if original_name is not None:
        if not old_name or old_name not in existing:
            raise InvalidParameterError(
                f"Unknown scenario {original_name!r}; load an existing scenario "
                "before saving changes."
            )
    if scenario_name in existing and scenario_name != old_name:
        raise InvalidParameterError(f"Scenario {scenario_name!r} already exists.")
    for field_name, value in (
        ("inputs", inputs),
        ("distributions", distributions),
        ("settings", settings),
    ):
        if value is not None and not isinstance(value, Mapping):
            raise InvalidParameterError(f"Scenario {field_name} must be a mapping.")
    try:
        scenario = Scenario.from_dict(
            {
                "name": scenario_name,
                "description": description,
                "weight": weight,
                "inputs": dict(inputs or {}),
                "distributions": dict(distributions or {}),
                "settings": dict(settings or {}),
            }
        )
    except (InvalidParameterError, ModelValidationError, TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"Scenario {scenario_name!r} is invalid: {exc}"
        ) from exc
    if old_name is not None and old_name in existing:
        previous = existing[old_name]
        if isinstance(previous, Scenario) and previous.metadata:
            scenario = dataclasses.replace(
                scenario,
                metadata=copy.deepcopy(dict(previous.metadata)),
            )
    updated_scenarios = dict(existing)
    if old_name is not None and old_name != scenario_name:
        updated_scenarios.pop(old_name, None)
    updated_scenarios[scenario_name] = scenario
    cloned = model.clone()
    cloned.declared_scenarios = updated_scenarios
    report = validate_model_object(cloned)
    if not report.is_valid:
        details = "; ".join(str(issue) for issue in report.errors)
        raise InvalidParameterError(
            f"Scenario {scenario_name!r} is invalid against this model: {details}"
        )
    return cloned


def remove_model_scenario(model: Model, name: str) -> Model:
    """Return a cloned model with one declared scenario removed."""
    if not isinstance(model, Model):
        raise InvalidParameterError("remove_model_scenario expects a Model instance.")
    existing = dict(getattr(model, "declared_scenarios", {}) or {})
    key = str(name).strip() if isinstance(name, str) else ""
    if key not in existing:
        raise InvalidParameterError(f"Unknown scenario {name!r}.")
    cloned = model.clone()
    updated = dict(existing)
    updated.pop(key, None)
    cloned.declared_scenarios = updated
    return cloned


def fit_candidate_distributions() -> tuple[str, ...]:
    """Return sorted distribution names supported by the fitting API."""
    return tuple(sorted(FITTABLE_DISTRIBUTIONS))


def fit_default_candidates() -> tuple[str, ...]:
    """Return the default fitting candidate distribution names."""
    return tuple(DEFAULT_CANDIDATES)


def _sanitize_upload_filename(filename: str) -> str:
    raw = str(filename or "").replace("\\", "/").split("/")[-1].strip()
    if not raw or raw in {".", ".."}:
        raise InvalidParameterError("Uploaded dataset requires a valid filename.")
    if any(ord(character) < 32 for character in raw):
        raise InvalidParameterError(
            "Uploaded dataset filename contains control characters."
        )
    return raw


def _read_uploaded_fit_frame(
    data: str | bytes | bytearray,
    filename: str,
    *,
    header: bool | None = None,
    delimiter: str = ",",
) -> tuple[pd.DataFrame, str, str]:
    if not isinstance(data, (str, bytes, bytearray)):
        raise InvalidParameterError("Uploaded dataset content must be text or bytes.")
    raw_bytes = (
        bytes(data)
        if isinstance(data, (bytes, bytearray))
        else str(data).encode("utf-8")
    )
    if not raw_bytes:
        raise InvalidParameterError("Uploaded dataset is empty.")
    if len(raw_bytes) > 10 * 1024 * 1024:
        raise InvalidParameterError(
            "Uploaded dataset exceeds the maximum allowed size of 10 MiB."
        )
    name = _sanitize_upload_filename(filename)
    suffix = Path(name).suffix.lower()
    if suffix not in {".csv", ".tsv", ".txt", ".xlsx", ".xlsm"}:
        raise InvalidParameterError(
            "Uploaded dataset must be a CSV (.csv/.tsv/.txt) or XLSX (.xlsx/.xlsm) file."
        )
    if header is not None and not isinstance(header, bool):
        raise InvalidParameterError("header must be a boolean or None.")
    header_row = None if header is False else 0
    format_name = "xlsx" if suffix in {".xlsx", ".xlsm"} else "csv"
    if format_name == "csv":
        if not isinstance(delimiter, str) or not delimiter:
            raise InvalidParameterError("CSV delimiter must be a non-empty string.")
        separator = "\t" if suffix == ".tsv" and delimiter == "," else delimiter
        try:
            frame = pd.read_csv(
                io.BytesIO(raw_bytes),
                sep=separator,
                header=header_row,
            )
        except pd.errors.EmptyDataError as exc:
            raise InvalidParameterError("Uploaded CSV dataset is empty.") from exc
        except pd.errors.ParserError as exc:
            raise InvalidParameterError(
                f"Cannot parse uploaded CSV dataset: {exc}"
            ) from exc
        except UnicodeDecodeError as exc:
            raise InvalidParameterError(
                f"Cannot decode uploaded CSV dataset as UTF-8: {exc}"
            ) from exc
        except Exception as exc:
            raise InvalidParameterError(
                f"Cannot read uploaded CSV dataset: {exc}"
            ) from exc
        if header is None and frame.shape[1] == 1:
            first_label = str(frame.columns[0])
            try:
                float(first_label)
            except ValueError:
                pass
            else:
                try:
                    frame = pd.read_csv(
                        io.BytesIO(raw_bytes),
                        sep=separator,
                        header=None,
                    )
                except Exception as exc:
                    raise InvalidParameterError(
                        f"Cannot read uploaded CSV dataset: {exc}"
                    ) from exc
    else:
        if importlib.util.find_spec("openpyxl") is None:
            raise ImportError(
                "Reading XLSX uploads requires the optional 'openpyxl' dependency. "
                'Install it with: uv add "scikit-risk[excel]" '
                '(or pip install "scikit-risk[excel]").'
            )
        try:
            frame = pd.read_excel(
                io.BytesIO(raw_bytes),
                header=header_row,
                engine="openpyxl",
            )
        except Exception as exc:
            raise InvalidParameterError(
                f"Cannot read uploaded XLSX dataset: {exc}"
            ) from exc
        if header is None and frame.shape[1] == 1:
            first_label = str(frame.columns[0])
            try:
                float(first_label)
            except ValueError:
                pass
            else:
                try:
                    frame = pd.read_excel(
                        io.BytesIO(raw_bytes),
                        header=None,
                        engine="openpyxl",
                    )
                except Exception as exc:
                    raise InvalidParameterError(
                        f"Cannot read uploaded XLSX dataset: {exc}"
                    ) from exc
    if not isinstance(frame, pd.DataFrame) or len(frame.columns) == 0:
        raise InvalidParameterError("Uploaded dataset contains no columns.")
    if len(frame) == 0:
        raise InvalidParameterError("Uploaded dataset contains no data rows.")
    return frame, name, format_name


def inspect_fit_upload(
    data: str | bytes | bytearray,
    filename: str,
    *,
    header: bool | None = None,
    delimiter: str = ",",
) -> FitUploadInspection:
    """Inspect an uploaded fitting dataset without writing it to disk."""
    frame, name, format_name = _read_uploaded_fit_frame(
        data,
        filename,
        header=header,
        delimiter=delimiter,
    )
    columns = tuple(str(column) for column in frame.columns)
    return FitUploadInspection(
        filename=name,
        format=format_name,
        columns=columns,
        n_rows=len(frame),
        n_columns=len(columns),
    )


def _select_fit_frame_values(
    frame: pd.DataFrame,
    column: str | None,
) -> tuple[list[Any], str | None]:
    if column is not None:
        column_text = str(column)
        matched_column: Any = None
        if column in frame.columns:
            matched_column = column
        else:
            for candidate in frame.columns:
                if str(candidate) == column_text:
                    matched_column = candidate
                    break
        if matched_column is not None:
            series = frame[matched_column]
            resolved_column = str(matched_column)
        elif (
            isinstance(frame.columns[0], numbers.Integral)
            if len(frame.columns)
            else False
        ) and column_text.isdigit():
            index = int(column_text)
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
        resolved_column = str(series.name) if series.name is not None else None
    elif "value" in frame.columns:
        series = frame["value"]
        resolved_column = "value"
    else:
        raise InvalidParameterError(
            "Uploaded dataset has multiple columns; specify column with one of: "
            + ", ".join(str(item) for item in frame.columns)
        )
    values = series.tolist()
    if not values:
        raise InvalidParameterError("Uploaded dataset contains no observations.")
    return values, resolved_column


def fit_uploaded_data(
    data: str | bytes | bytearray,
    filename: str,
    *,
    column: str | None = None,
    candidates: Sequence[str] | str | None = None,
    method: str = "mle",
    seed: int | None = 0,
    n_mc_samples: int = 99,
    header: bool | None = None,
    delimiter: str = ",",
) -> FitArtifacts:
    """Fit candidate distributions to uploaded CSV/XLSX bytes without disk writes."""
    frame, name, _format_name = _read_uploaded_fit_frame(
        data,
        filename,
        header=header,
        delimiter=delimiter,
    )
    values, resolved_column = _select_fit_frame_values(frame, column)
    if candidates is None:
        candidate_list: list[str] | None = None
    elif isinstance(candidates, str):
        candidate_list = [
            item.strip() for item in candidates.split(",") if item.strip()
        ] or None
    else:
        candidate_list = [str(item) for item in candidates]
    results = fit_distributions(
        values,
        candidate_list,
        method=method,
        fixed_parameters=None,
        n_mc_samples=n_mc_samples,
        seed=seed,
    )
    table = _fit_table(results)
    best = results.best
    payload = _strict_json_value(
        {
            "status": "ok",
            "source": "upload",
            "data_path": name,
            "filename": name,
            "column": resolved_column,
            "n_observations": len(values),
            "method": method,
            "candidates": candidate_list or list(DEFAULT_CANDIDATES),
            "seed": seed,
            "n_mc_samples": n_mc_samples,
            "fixed_parameters": None,
            "best": best.to_dict() if best is not None else None,
            "results": [item.to_dict() for item in results],
            "warnings": list(results.warnings),
        }
    )
    return FitArtifacts(
        data_path=Path(name),
        column=resolved_column,
        n_observations=len(values),
        results=results,
        payload=payload,
        table=table,
    )


def create_distribution_node_from_fit(
    model: Model,
    *,
    name: str,
    fit: FitResult | Mapping[str, Any],
    description: str = "",
    truncation: Mapping[str, Any] | None = None,
) -> Model:
    """Return a cloned model with a distribution node created from a fit result."""
    if not isinstance(model, Model):
        raise InvalidParameterError(
            "create_distribution_node_from_fit expects a Model instance."
        )
    if isinstance(fit, FitResult):
        distribution_type = fit.distribution
        parameters = _strict_json_value(copy.deepcopy(fit.parameters))
        default_description = (
            f"Fitted {fit.distribution} distribution "
            f"(AIC {fit.aic:.3f}, BIC {fit.bic:.3f}, method {fit.method})"
        )
    elif isinstance(fit, Mapping):
        raw_distribution = fit.get("distribution")
        raw_parameters = fit.get("parameters")
        if not isinstance(raw_distribution, str) or not raw_distribution.strip():
            raise InvalidParameterError(
                "Fit result mapping requires a distribution name."
            )
        if not isinstance(raw_parameters, Mapping):
            raise InvalidParameterError(
                "Fit result mapping requires a parameters mapping."
            )
        distribution_type = raw_distribution.strip()
        parameters = _strict_json_value(copy.deepcopy(dict(raw_parameters)))
        aic = fit.get("aic")
        default_description = f"Fitted {distribution_type} distribution" + (
            f" (AIC {float(aic):.3f})" if isinstance(aic, numbers.Real) else ""
        )
    else:
        raise InvalidParameterError("fit must be a FitResult or a fit-result mapping.")
    return add_model_node(
        model,
        name=name,
        node_type="distribution",
        description=description or default_description,
        distribution_type=distribution_type,
        parameters=parameters,
        truncation=truncation,
    )


def _object_item_hint(item: Any) -> dict[str, Any]:
    if isinstance(item, np.ndarray):
        return {
            "type": "ndarray",
            "dtype": str(item.dtype),
            "shape": list(item.shape),
        }
    if isinstance(item, np.generic):
        return {"type": "numpy_scalar", "dtype": str(item.dtype)}
    if item is None:
        return {"type": "none"}
    if isinstance(item, dict):
        return {"type": "dict"}
    if isinstance(item, list):
        return {"type": "list"}
    if isinstance(item, tuple):
        return {"type": "tuple"}
    if isinstance(item, bool):
        return {"type": "bool"}
    if isinstance(item, int):
        return {"type": "int"}
    if isinstance(item, float):
        return {"type": "float"}
    if isinstance(item, str):
        return {"type": "str"}
    return {"type": type(item).__name__}


def _node_value_metadata(value: Any) -> dict[str, Any]:
    """Describe enough type information to reconstruct saved node values."""
    if isinstance(value, np.ndarray):
        metadata: dict[str, Any] = {
            "kind": "array",
            "dtype": str(value.dtype),
            "shape": list(value.shape),
        }
        if value.dtype.kind == "O":
            metadata["items"] = [_object_item_hint(item) for item in value.tolist()]
        return metadata
    if isinstance(value, np.generic):
        return {
            "kind": "numpy_scalar",
            "dtype": str(value.dtype),
            "value": value.item(),
        }
    return {
        "kind": "scalar",
        "type": type(value).__name__,
        "value": copy.deepcopy(value),
    }


def _restore_scalar_metadata(metadata: Mapping[str, Any]) -> Any:
    kind = metadata.get("kind")
    raw = metadata.get("value")
    if kind == "numpy_scalar":
        try:
            return np.dtype(str(metadata.get("dtype"))).type(raw)
        except (TypeError, ValueError):
            return raw
    type_name = metadata.get("type")
    if type_name == "tuple" and isinstance(raw, list):
        return tuple(raw)
    if type_name == "dict" and isinstance(raw, Mapping):
        return dict(raw)
    if type_name == "list" and isinstance(raw, list):
        return list(raw)
    if type_name == "int" and isinstance(raw, numbers.Real):
        return int(raw)
    if type_name == "float" and isinstance(raw, numbers.Real):
        return float(raw)
    if type_name == "bool":
        return bool(raw)
    if type_name == "str" and raw is not None:
        return str(raw)
    return raw


def _restore_object_item(parsed: Any, hint: Any) -> Any:
    if not isinstance(hint, Mapping):
        return parsed
    hint_type = hint.get("type")
    if hint_type == "ndarray":
        try:
            dtype_text = hint.get("dtype")
            if dtype_text is not None:
                array = np.asarray(parsed, dtype=np.dtype(str(dtype_text)))
            else:
                array = np.asarray(parsed)
        except (TypeError, ValueError):
            array = np.asarray(parsed, dtype=object)
        return array
    if hint_type == "numpy_scalar":
        try:
            return np.dtype(str(hint.get("dtype"))).type(parsed)
        except (TypeError, ValueError):
            return parsed
    if hint_type == "tuple" and isinstance(parsed, list):
        return tuple(parsed)
    if hint_type == "list" and isinstance(parsed, list):
        return parsed
    if hint_type == "dict" and isinstance(parsed, Mapping):
        return dict(parsed)
    if hint_type == "bool":
        return bool(parsed)
    if hint_type == "int" and isinstance(parsed, numbers.Real):
        return int(parsed)
    if hint_type == "float" and isinstance(parsed, numbers.Real):
        return float(parsed)
    return parsed


def _sample_frame(result: SimulationResult) -> pd.DataFrame:
    nsim = int(result.nsim or 0)
    if nsim <= 0:
        return pd.DataFrame()
    names = list(result.output_names) or list(result.keys())
    return samples_dataframe(result, nodes=names)


def render_model_graph_file(
    model_path: str | Path,
    *,
    diff_from: str | Path | None = None,
    format: str = "unicode",
    output_path: str | Path | None = None,
    title: str | None = None,
    theme: str = "light",
    show_params: bool = True,
    compact: bool = False,
    include_validation: bool = True,
) -> GraphArtifacts:
    """Load a model file and render its shared model DAG.

    The model (and optional comparison model for ``diff_from``) is loaded
    through the same safe YAML/schema loader used by other CLI commands.
    Output is written only when an explicit ``output_path`` is supplied;
    otherwise ``GraphArtifacts.rendered`` is returned for stdout or
    programmatic use.

    Parameters
    ----------
    model_path : str or pathlib.Path
        YAML model file to inspect. Missing/invalid files raise actionable
        filesystem or ``ModelSchemaError``/``SerializationError`` exceptions.
    diff_from : str or pathlib.Path, optional
        Previous checkpoint model. When supplied the returned graph has
        deterministic added/removed/changed/unchanged annotations and summary.
    format : {"unicode", "ascii", "mermaid", "svg", "png"}, default "unicode"
        Renderer format (aliases such as ``"text"``/``"mmd"`` are accepted).
    output_path : str or pathlib.Path, optional
        Explicit file path receiving rendered output. Parent directories are
        created; existing files are overwritten.
    title : str, optional
        Diagram title override.
    theme : {"light", "dark", "brand"}, default "light"
        Palette for Mermaid/SVG/PNG renderers.
    show_params, compact, include_validation : bool
        Renderer presentation controls.

    Returns
    -------
    GraphArtifacts
        Shared graph payload, rendered output, paths and JSON-safe metadata.
    """
    source = _normalize_model_path(model_path)
    if not source.is_file():
        raise FileNotFoundError(f"Model file not found: {source}")
    normalized_format = _normalize_dag_format(format)
    normalized_theme = str(theme).strip().lower()
    _validate_dag_theme(normalized_theme)
    current_model = load_model(source)
    current_report = validate_model_object(current_model)
    current_graph = build_model_dag(current_model, current_report, title=title)
    previous_source: Path | None = None
    graph = current_graph
    if diff_from is not None:
        previous_source = _normalize_model_path(diff_from)
        if not previous_source.is_file():
            raise FileNotFoundError(
                f"Comparison model file not found: {previous_source}"
            )
        previous_model = load_model(previous_source)
        previous_report = validate_model_object(previous_model)
        previous_graph = build_model_dag(previous_model, previous_report)
        graph = diff_model_dags(previous_graph, current_graph, title=title)
    rendered = render_model_dag(
        graph,
        format=normalized_format,
        title=title,
        theme=normalized_theme,
        show_params=show_params,
        compact=compact,
        include_validation=include_validation,
    )
    target: Path | None = None
    if output_path is not None:
        target = Path(output_path).expanduser()
        if target.exists() and target.is_dir():
            raise IsADirectoryError(f"Graph output path is a directory: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(rendered, bytes):
            target.write_bytes(rendered)
        else:
            target.write_text(rendered, encoding="utf-8", newline="\n")
    return GraphArtifacts(
        model_path=source,
        previous_model_path=previous_source,
        format=normalized_format,
        theme=normalized_theme,
        title=graph.title,
        show_params=bool(show_params),
        compact=bool(compact),
        output_path=target,
        rendered=rendered,
        graph=graph,
    )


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
    all_samples_target = destination / "all_samples.csv"
    samples_dataframe(result, nodes=None).to_csv(all_samples_target, index=False)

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
            "metadata": result.metadata,
            "node_metadata": result.node_metadata,
            "node_values": {
                str(name): _node_value_metadata(value) for name, value in result.items()
            },
            "run_config": result.run_config,
            "sampling": result.sampling_config,
            "correlation_diagnostics": result.correlation_diagnostics,
            "rng_scheme_version": result.rng_scheme_version,
            "summary": summary.to_dict(),
            "checksums": manifest["result"]["checksums"],
            "files": {
                "manifest": "manifest.json",
                "results": "results.json",
                "summary": "summary.csv",
                "samples": "samples.csv",
                "all_samples": "all_samples.csv",
            },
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
        all_samples_path=all_samples_target,
    )


def _parse_sample_cell(value: Any) -> Any:
    if isinstance(value, str):
        stripped = value.strip()
        if (stripped.startswith("[") and stripped.endswith("]")) or (
            stripped.startswith("{") and stripped.endswith("}")
        ):
            try:
                return json.loads(stripped)
            except Exception:
                return value
    return value


def _manifest_model_path_for_run(
    manifest: Mapping[str, Any],
    output_dir: Path,
    *,
    workspace_root: str | Path | None = None,
) -> Path | None:
    model_info = manifest.get("model")
    if not isinstance(model_info, Mapping):
        return None
    raw_path = model_info.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        return None
    candidate = Path(raw_path).expanduser()
    options = [candidate] if candidate.is_absolute() else [output_dir / candidate]
    root = (
        Path(workspace_root).expanduser().resolve()
        if workspace_root is not None
        else None
    )
    for option in options:
        try:
            resolved = option.resolve()
        except OSError:
            continue
        if not resolved.is_file():
            continue
        if root is not None and not resolved.is_relative_to(root):
            continue
        return resolved
    return None


def open_run_artifacts(
    output_dir: str | Path,
    *,
    workspace_root: str | Path | None = None,
    max_bytes: int | None = 100 * 1024 * 1024,
) -> RunArtifacts:
    """Reopen a persisted run directory without re-running the simulation.

    Reconstructs a :class:`SimulationResult` from the saved manifest, results
    payload and full sample table so results dashboards, sensitivity analysis,
    charts and exports can be reopened from disk. Runs saved before
    ``all_samples.csv`` existed fall back to the output ``samples.csv`` table.
    """
    resolved = resolve_safe_path(
        output_dir,
        workspace_root=workspace_root,
        must_exist=True,
        expect="directory",
    )
    manifest_path = resolved / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Run manifest not found in run directory: {manifest_path}"
        )
    manifest = load_run_manifest(manifest_path)
    if manifest.get("kind") not in {None, MANIFEST_KIND}:
        raise InvalidParameterError(
            f"{manifest_path} is not a scikit-risk run manifest."
        )
    results_path = resolved / "results.json"
    if results_path.is_file():
        if max_bytes is not None and results_path.stat().st_size > max_bytes:
            raise InvalidParameterError(
                f"Saved results payload exceeds maximum size of {max_bytes} bytes."
            )
        try:
            results_payload = json.loads(results_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise InvalidParameterError(
                f"Cannot read saved results payload {results_path}: {exc}"
            ) from exc
        if not isinstance(results_payload, dict):
            raise InvalidParameterError("Saved results payload must be a JSON object.")
    else:
        results_payload = {}

    all_samples_path = resolved / "all_samples.csv"
    samples_path = resolved / "samples.csv"
    sample_source: Path | None = None
    if all_samples_path.is_file():
        sample_source = all_samples_path
    elif samples_path.is_file():
        sample_source = samples_path
    if sample_source is None:
        raise FileNotFoundError(
            f"No saved sample table (all_samples.csv or samples.csv) found in {resolved}."
        )
    if max_bytes is not None and sample_source.stat().st_size > max_bytes:
        raise InvalidParameterError(
            f"Saved sample table exceeds maximum size of {max_bytes} bytes."
        )
    try:
        frame = pd.read_csv(sample_source)
    except Exception as exc:
        raise InvalidParameterError(
            f"Cannot read saved sample table {sample_source}: {exc}"
        ) from exc
    manifest_nodes = [
        str(node)
        for node in (
            (manifest.get("result") or {}).get("nodes")
            or results_payload.get("nodes")
            or list(frame.columns)
        )
    ]
    ordered_columns = [name for name in manifest_nodes if name in frame.columns]
    ordered_columns.extend(
        name for name in frame.columns if name not in ordered_columns
    )
    raw_node_values = results_payload.get("node_values")
    node_values_metadata: Mapping[str, Any] = (
        raw_node_values if isinstance(raw_node_values, Mapping) else {}
    )
    node_metadata_raw = results_payload.get("node_metadata")
    node_metadata_map: Mapping[str, Any] = (
        node_metadata_raw if isinstance(node_metadata_raw, Mapping) else {}
    )
    values: dict[str, Any] = {}
    for column in ordered_columns:
        name = str(column)
        metadata_entry = node_values_metadata.get(name)
        if isinstance(metadata_entry, Mapping) and metadata_entry.get("kind") in {
            "scalar",
            "numpy_scalar",
        }:
            values[name] = _restore_scalar_metadata(metadata_entry)
            continue
        if column not in frame.columns:
            continue
        series = frame[column]
        if (
            isinstance(metadata_entry, Mapping)
            and metadata_entry.get("kind") == "array"
        ):
            dtype_text = metadata_entry.get("dtype")
            if dtype_text == "object" or str(dtype_text or "").startswith("object"):
                item_hints = metadata_entry.get("items")
                if not isinstance(item_hints, Sequence) or isinstance(
                    item_hints, (str, bytes, bytearray)
                ):
                    item_hints = []
                restored = []
                for index, item in enumerate(series.tolist()):
                    parsed = _parse_sample_cell(item)
                    hint = item_hints[index] if index < len(item_hints) else None
                    restored.append(_restore_object_item(parsed, hint))
                values[name] = np.asarray(restored, dtype=object)
            elif pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(
                series
            ):
                array = series.to_numpy(copy=True)
                if dtype_text:
                    try:
                        array = array.astype(np.dtype(str(dtype_text)), copy=False)
                    except (TypeError, ValueError):
                        pass
                values[name] = array
            else:
                values[name] = series.to_numpy(copy=True)
            continue
        node_type = None
        metadata_node = node_metadata_map.get(name)
        if isinstance(metadata_node, Mapping):
            node_type = metadata_node.get("node_type")
        if node_type == "input":
            # Older runs saved scalar inputs as repeated CSV rows.
            cells = series.tolist()
            values[name] = _parse_sample_cell(cells[0]) if cells else None
            continue
        if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
            values[name] = series.to_numpy(copy=True)
        else:
            values[name] = np.asarray(
                [_parse_sample_cell(item) for item in series.tolist()],
                dtype=object,
            )
    for name, metadata_entry in node_values_metadata.items():
        if name in values or not isinstance(metadata_entry, Mapping):
            continue
        if metadata_entry.get("kind") in {"scalar", "numpy_scalar"}:
            values[str(name)] = _restore_scalar_metadata(metadata_entry)
    fallback_nodes = list(values.keys())
    output_source = (
        manifest.get("outputs")
        or results_payload.get("outputs")
        or (manifest.get("result") or {}).get("outputs")
        or fallback_nodes
    )
    output_names = tuple(str(name) for name in output_source if str(name) in values)
    metadata = (
        manifest.get("metadata")
        or results_payload.get("metadata")
        or (manifest.get("result") or {}).get("metadata")
        or {}
    )
    node_metadata = results_payload.get("node_metadata") or {}
    if not isinstance(node_metadata, Mapping):
        node_metadata = {}
    run_config = (
        manifest.get("run_config")
        if isinstance(manifest.get("run_config"), Mapping)
        else {}
    )
    sampling_config = (
        manifest.get("sampling")
        if isinstance(manifest.get("sampling"), Mapping)
        else {}
    )
    provenance: dict[str, Any] = {"model": manifest.get("model", {})}
    for provenance_key in (
        "environment",
        "input_data",
        "command",
        "timestamps",
        "seed_fingerprint",
        "seed_encoding",
    ):
        if provenance_key in manifest:
            provenance[provenance_key] = manifest[provenance_key]
    result = SimulationResult(
        values,
        metadata=dict(metadata) if isinstance(metadata, Mapping) else {},
        seed=manifest.get("seed"),
        nsim=manifest.get("nsim"),
        outputs=output_names,
        rng_scheme_version=manifest.get("rng_scheme_version"),
        node_metadata=dict(node_metadata),
        run_config=dict(run_config),
        correlation_diagnostics=results_payload.get("correlation_diagnostics")
        if isinstance(results_payload.get("correlation_diagnostics"), Mapping)
        else (
            manifest.get("correlation_diagnostics")
            if isinstance(manifest.get("correlation_diagnostics"), Mapping)
            else {}
        ),
        sampling_method=manifest.get("sampling_method"),
        sampling_config=dict(sampling_config),
        provenance=provenance,
    )
    resolved_model_path = _manifest_model_path_for_run(
        manifest,
        resolved,
        workspace_root=workspace_root,
    )
    if resolved_model_path is not None:
        result._source_model_path = resolved_model_path
    summary_path = resolved / "summary.csv"
    if summary_path.is_file():
        try:
            summary_frame = pd.read_csv(summary_path)
        except Exception as exc:
            raise InvalidParameterError(
                f"Cannot read saved summary table {summary_path}: {exc}"
            ) from exc
    else:
        summary_frame = result.summary().to_dataframe()
    return RunArtifacts(
        output_dir=resolved,
        manifest_path=manifest_path,
        results_path=results_path,
        summary_path=summary_path,
        samples_path=samples_path if samples_path.is_file() else all_samples_path,
        manifest=manifest,
        results_payload=results_payload,
        result=result,
        summary_frame=summary_frame,
        model_path=resolved_model_path or resolved,
        all_samples_path=all_samples_path if all_samples_path.is_file() else None,
    )


def list_workspace_runs(
    workspace_root: str | Path,
    *,
    limit: int = 20,
) -> tuple[RunWorkspaceEntry, ...]:
    """List persisted run directories containing a run manifest in a workspace."""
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
        "site",
    }
    candidates: list[tuple[float, Path, dict[str, Any]]] = []
    for current, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = [
            name
            for name in dirnames
            if name not in ignored_dirs and not name.startswith(".")
        ]
        if "manifest.json" not in filenames:
            continue
        manifest_path = Path(current) / "manifest.json"
        try:
            resolved_manifest = manifest_path.resolve()
            if not resolved_manifest.is_relative_to(root_resolved):
                continue
            manifest = load_run_manifest(resolved_manifest)
        except Exception:
            continue
        if manifest.get("kind") not in {None, MANIFEST_KIND}:
            continue
        try:
            modified_at = resolved_manifest.stat().st_mtime
        except OSError:
            continue
        candidates.append((modified_at, resolved_manifest, manifest))
    candidates.sort(key=lambda item: (-item[0], str(item[1])))
    entries: list[RunWorkspaceEntry] = []
    for modified_at, manifest_path, manifest in candidates[:limit]:
        output_dir = manifest_path.parent
        metadata = manifest.get("metadata")
        if not isinstance(metadata, Mapping):
            metadata = (manifest.get("result") or {}).get("metadata")
        if not isinstance(metadata, Mapping):
            metadata = {}
        title = str(metadata.get("title") or metadata.get("name") or "").strip() or None
        model_info = manifest.get("model")
        raw_model_path = (
            str(model_info.get("path"))
            if isinstance(model_info, Mapping) and model_info.get("path")
            else None
        )
        model_path = raw_model_path
        resolved_model = _manifest_model_path_for_run(
            manifest,
            output_dir,
            workspace_root=root_resolved,
        )
        if resolved_model is not None:
            model_path = resolved_model.relative_to(root_resolved).as_posix()
        results_path = output_dir / "results.json"
        summary_path = output_dir / "summary.csv"
        samples_path = output_dir / "samples.csv"
        entries.append(
            RunWorkspaceEntry(
                relative_path=output_dir.relative_to(root_resolved).as_posix() or ".",
                output_dir=output_dir,
                manifest_path=manifest_path,
                results_path=results_path if results_path.is_file() else None,
                summary_path=summary_path if summary_path.is_file() else None,
                samples_path=samples_path if samples_path.is_file() else None,
                seed=manifest.get("seed"),
                nsim=manifest.get("nsim"),
                sampling_method=manifest.get("sampling_method"),
                model_hash=manifest.get("model_hash"),
                result_checksum=manifest.get("result_checksum"),
                model_path=model_path,
                title=title,
                modified_at=modified_at,
            )
        )
    return tuple(entries)


def _extract_result(
    result_or_artifacts: SimulationResult | RunArtifacts,
) -> SimulationResult:
    if isinstance(result_or_artifacts, RunArtifacts):
        return result_or_artifacts.result
    if hasattr(result_or_artifacts, "_values") and callable(
        getattr(result_or_artifacts, "summary", None)
    ):
        return result_or_artifacts
    raise InvalidParameterError("Expected a SimulationResult or RunArtifacts instance.")


def _normalize_dashboard_nodes(
    result: SimulationResult,
    outputs: str | Sequence[str] | None,
) -> tuple[str, ...]:
    available = tuple(str(name) for name in result.keys())
    if outputs is None:
        declared = tuple(str(name) for name in result.output_names)
        selected = declared or available
    elif isinstance(outputs, str):
        selected = (outputs,)
    elif isinstance(outputs, Sequence) and not isinstance(outputs, (bytes, bytearray)):
        selected = tuple(str(name) for name in outputs)
    else:
        raise InvalidParameterError(
            "outputs must be a node name or sequence of node names."
        )
    if not selected:
        raise InvalidParameterError("At least one output node is required.")
    missing = [name for name in selected if name not in result]
    if missing:
        raise InvalidParameterError(
            "Unknown output node(s): "
            + ", ".join(missing)
            + "; available nodes: "
            + ", ".join(available)
        )
    return selected


def _parse_dashboard_thresholds(value: Any) -> tuple[float, ...] | None:
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        raw: list[Any] = [item.strip() for item in text.split(",") if item.strip()]
    elif isinstance(value, numbers.Real) and not isinstance(value, bool):
        raw = [value]
    elif isinstance(value, Sequence) and not isinstance(value, (bytes, bytearray)):
        raw = list(value)
    else:
        raise InvalidParameterError(
            "stoplight thresholds must be a number, comma-separated string or sequence."
        )
    if not raw:
        return None
    thresholds: list[float] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, (numbers.Real, str)):
            raise InvalidParameterError("Stoplight thresholds must be numeric.")
        try:
            number = float(item)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"Stoplight threshold {item!r} is not numeric."
            ) from exc
        if not math.isfinite(number):
            raise InvalidParameterError("Stoplight thresholds must be finite.")
        thresholds.append(number)
    for left, right in zip(thresholds, thresholds[1:], strict=False):
        if right <= left:
            raise InvalidParameterError(
                "Stoplight thresholds must be strictly increasing."
            )
    return tuple(thresholds)


def _downsample_display_series(values: Sequence[Any], limit: int = 500) -> list[Any]:
    items = list(values)
    if len(items) <= limit:
        return items
    if limit <= 1:
        return [items[-1]]
    indices = sorted(
        {round(index * (len(items) - 1) / (limit - 1)) for index in range(limit)}
    )
    return [items[index] for index in indices]


def _compact_convergence_record(
    node: str, convergence: Mapping[str, Any]
) -> dict[str, Any]:
    raw = dict(convergence)
    running_mean = list(raw.pop("running_mean", []) or [])
    batch_means = list(raw.pop("batch_means", []) or [])
    compact = _strict_json_value(raw)
    compact["node"] = node
    compact["running_mean"] = _downsample_display_series(running_mean)
    compact["running_mean_total_points"] = len(running_mean)
    compact["batch_means"] = _downsample_display_series(batch_means)
    return compact


def _compact_summary_record(record: Mapping[str, Any]) -> dict[str, Any]:
    out = {
        key: copy.deepcopy(value)
        for key, value in record.items()
        if key
        not in {
            "running_mean",
            "batch_means",
            "convergence",
        }
    }
    raw_running = list(record.get("running_mean") or [])
    raw_batches = list(record.get("batch_means") or [])
    convergence = record.get("convergence")
    if isinstance(convergence, Mapping):
        compact_convergence = _compact_convergence_record(
            str(record.get("node", "")),
            convergence,
        )
        out["convergence"] = compact_convergence
        out["running_mean"] = compact_convergence["running_mean"]
        out["batch_means"] = compact_convergence["batch_means"]
    else:
        out["running_mean"] = _downsample_display_series(raw_running)
        out["batch_means"] = _downsample_display_series(raw_batches)
    return _strict_json_value(out)


def _resolve_default_stoplight_thresholds(
    result: SimulationResult,
    output: str | None,
) -> tuple[float, ...]:
    if output is not None and output in result:
        try:
            quartiles = result.percentile(output, [0.25, 0.75])
            values = [
                float(item)
                for item in np.asarray(quartiles, dtype=float).reshape(-1).tolist()
            ]
            if (
                len(values) == 2
                and all(math.isfinite(item) for item in values)
                and values[1] > values[0]
            ):
                return (values[0], values[1])
        except Exception:
            pass
        try:
            summary = result.summary(nodes=[output])
            record = summary[output]
            center = float(record.mean) if record.mean is not None else 0.0
            spread = (
                float(record.std)
                if record.std is not None and float(record.std) > 0
                else max(abs(center) * 0.1, 1.0)
            )
            thresholds = (center - spread, center + spread)
            if thresholds[1] > thresholds[0]:
                return thresholds
        except Exception:
            pass
    return (0.0,)


def build_result_dashboard(
    result_or_artifacts: SimulationResult | RunArtifacts,
    *,
    outputs: str | Sequence[str] | None = None,
    selected_output: str | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    risk_tail: str = "upper",
    stoplight_thresholds: Any = None,
    include_sensitivity: bool = True,
    include_tornado: bool = True,
) -> ResultDashboard:
    """Build deterministic analytics tables/chart data using core APIs."""
    result = _extract_result(result_or_artifacts)
    selected_nodes = _normalize_dashboard_nodes(result, outputs)
    if selected_output is None:
        selected = selected_nodes[0]
    else:
        selected = str(selected_output)
        if selected not in selected_nodes:
            raise InvalidParameterError(
                f"selected_output {selected!r} is not among selected outputs."
            )
    summary_obj = result.summary(nodes=selected_nodes)
    summary_records = tuple(
        _compact_summary_record(record) for record in summary_obj.to_records()
    )
    convergence_records = tuple(
        _strict_json_value(
            _compact_convergence_record(
                node,
                summary_obj[node].convergence.to_dict(),
            )
        )
        for node in selected_nodes
    )
    risk_records = tuple(
        _strict_json_value(record)
        for record in result.risk_metrics(
            nodes=selected_nodes,
            confidence_levels=confidence_levels,
            tail=risk_tail,
        ).to_records()
    )
    thresholds = _parse_dashboard_thresholds(stoplight_thresholds)
    if thresholds is None:
        thresholds = _resolve_default_stoplight_thresholds(result, selected)
    warnings: list[str] = []
    try:
        stoplight_records = tuple(
            _strict_json_value(record)
            for record in result.stoplight(
                selected_nodes,
                thresholds,
                tail=risk_tail,
            ).to_records()
        )
    except Exception as exc:
        stoplight_records = ()
        warnings.append(f"Stoplight unavailable: {exc}")
    sensitivity_records: list[dict[str, Any]] = []
    if include_sensitivity:
        for node in selected_nodes:
            try:
                sensitivity_result = result.sensitivity_analysis(node)
                sensitivity_records.extend(
                    _strict_json_value(record)
                    for record in sensitivity_result.to_records()
                )
            except Exception as exc:
                warnings.append(f"Sensitivity unavailable for {node!r}: {exc}")
    tornado_records: list[dict[str, Any]] = []
    if include_tornado:
        for node in selected_nodes:
            try:
                tornado_result = result.tornado_data(node)
                tornado_records.extend(
                    _strict_json_value(record) for record in tornado_result.to_records()
                )
            except Exception as exc:
                warnings.append(f"Tornado data unavailable for {node!r}: {exc}")
    manifest = _strict_json_value(result.run_manifest())
    return ResultDashboard(
        outputs=selected_nodes,
        selected_output=selected,
        manifest=manifest,
        summary=summary_records,
        convergence=convergence_records,
        risk_metrics=risk_records,
        stoplight=stoplight_records,
        sensitivity=tuple(sensitivity_records),
        tornado=tuple(tornado_records),
        stoplight_thresholds=tuple(float(item) for item in thresholds),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def _normalize_chart_kind(kind: str) -> str:
    normal = str(kind or "histogram").strip().lower().replace("-", "_")
    aliases = {
        "hist": "histogram",
        "histogram": "histogram",
        "density": "density",
        "kde": "density",
        "cdf": "cdf",
        "ecdf": "cdf",
        "exceedance": "exceedance",
        "ccdf": "exceedance",
        "survival": "exceedance",
        "tornado": "tornado",
    }
    if normal not in aliases:
        raise InvalidParameterError(
            f"Unsupported chart kind {kind!r}; choose from histogram, density, "
            "cdf, exceedance or tornado."
        )
    return aliases[normal]


def build_result_chart(
    result_or_artifacts: SimulationResult | RunArtifacts,
    node: str,
    kind: str = "histogram",
    *,
    threshold: float | None = None,
    theme: Any | None = None,
) -> ResultChart:
    """Render a deterministic PNG chart via the core visualization API.

    ``theme`` optionally supplies a :class:`skrisk.visualization.PlotTheme`
    mapping/dataclass so presentation layers can apply a consistent palette
    without mutating global Matplotlib state.
    """
    result = _extract_result(result_or_artifacts)
    node_name = str(node)
    if not node_name or node_name not in result:
        raise InvalidParameterError(f"Unknown node {node!r}.")
    normalized_kind = _normalize_chart_kind(kind)
    parsed_threshold: float | None = None
    if threshold is not None and str(threshold).strip() != "":
        try:
            parsed_threshold = float(threshold)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError("threshold must be a finite number.") from exc
        if not math.isfinite(parsed_threshold):
            raise InvalidParameterError("threshold must be a finite number.")
    spec = _strict_json_value(result.chart_spec(node_name, normalized_kind))
    if normalized_kind == "histogram":
        figure = result.histogram(node_name, theme=theme)
    elif normalized_kind == "density":
        figure = result.density(node_name, theme=theme)
    elif normalized_kind == "cdf":
        figure = result.plot_cdf(node_name, theme=theme)
    elif normalized_kind == "exceedance":
        figure = result.plot_exceedance(
            node_name,
            threshold=parsed_threshold,
            theme=theme,
        )
    else:
        figure = result.tornado_chart(node_name, theme=theme)
    buffer = io.BytesIO()
    try:
        figure.savefig(
            buffer,
            format="png",
            bbox_inches="tight",
            metadata={"Software": "scikit-risk"},
        )
    finally:
        result.close_chart(figure)
    filename = f"{normalized_kind}-{node_name}.png"
    return ResultChart(
        node=node_name,
        kind=normalized_kind,
        filename=filename,
        png_bytes=buffer.getvalue(),
        spec=spec,
        threshold=parsed_threshold,
    )


def result_dashboard_csv(
    result_or_artifacts: SimulationResult | RunArtifacts,
    table: str,
    *,
    outputs: str | Sequence[str] | None = None,
    selected_output: str | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    risk_tail: str = "upper",
    stoplight_thresholds: Any = None,
) -> str:
    """Return a canonical CSV string for one dashboard table."""
    result = _extract_result(result_or_artifacts)
    selected_nodes = _normalize_dashboard_nodes(result, outputs)
    normalized = str(table or "").strip().lower().replace("-", "_")
    if normalized == "summary":
        return result.summary(nodes=selected_nodes).to_dataframe().to_csv(index=False)
    if normalized in {"risk", "risk_metrics", "risk_metric"}:
        return (
            result.risk_metrics(
                nodes=selected_nodes,
                confidence_levels=confidence_levels,
                tail=risk_tail,
            )
            .to_dataframe()
            .to_csv(index=False)
        )
    if normalized == "stoplight":
        thresholds = _parse_dashboard_thresholds(stoplight_thresholds)
        if thresholds is None:
            thresholds = _resolve_default_stoplight_thresholds(
                result,
                selected_output or (selected_nodes[0] if selected_nodes else None),
            )
        return (
            result.stoplight(selected_nodes, thresholds, tail=risk_tail)
            .to_dataframe()
            .to_csv(index=False)
        )
    dashboard = build_result_dashboard(
        result,
        outputs=selected_nodes,
        selected_output=selected_output,
        confidence_levels=confidence_levels,
        risk_tail=risk_tail,
        stoplight_thresholds=stoplight_thresholds,
        include_sensitivity=normalized == "sensitivity",
        include_tornado=normalized in {"tornado", "sensitivity"},
    )
    if normalized == "sensitivity":
        records = list(dashboard.sensitivity)
        if not records:
            return ""
        return pd.DataFrame(records).to_csv(index=False)
    if normalized == "tornado":
        records = list(dashboard.tornado)
        if not records:
            return ""
        return pd.DataFrame(records).to_csv(index=False)
    raise InvalidParameterError(
        f"Unknown dashboard table {table!r}; choose summary, risk_metrics, "
        "stoplight, sensitivity or tornado."
    )


def _write_dashboard_csv(path: Path, text: str) -> None:
    """Write dashboard CSV text without platform newline translation."""
    path.write_bytes(text.encode("utf-8"))


def export_result_dashboard(
    result_or_artifacts: SimulationResult | RunArtifacts,
    output_dir: str | Path,
    *,
    workspace_root: str | Path | None = None,
    outputs: str | Sequence[str] | None = None,
    selected_output: str | None = None,
    chart_kind: str = "histogram",
    threshold: float | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    risk_tail: str = "upper",
    stoplight_thresholds: Any = None,
    theme: Any | None = None,
) -> DashboardExportArtifacts:
    """Persist dashboard CSVs and a PNG chart into a workspace directory."""
    target = resolve_safe_path(output_dir, workspace_root=workspace_root)
    if target.exists() and not target.is_dir():
        raise NotADirectoryError(f"Output path is not a directory: {target}")
    target.mkdir(parents=True, exist_ok=True)
    result = _extract_result(result_or_artifacts)
    selected_nodes = _normalize_dashboard_nodes(result, outputs)
    selected = selected_output or selected_nodes[0]
    dashboard = build_result_dashboard(
        result,
        outputs=selected_nodes,
        selected_output=selected,
        confidence_levels=confidence_levels,
        risk_tail=risk_tail,
        stoplight_thresholds=stoplight_thresholds,
        include_sensitivity=True,
        include_tornado=True,
    )
    chart = build_result_chart(
        result,
        selected,
        chart_kind,
        threshold=threshold,
        theme=theme,
    )
    files: dict[str, Path] = {}
    summary_text = result_dashboard_csv(
        result,
        "summary",
        outputs=selected_nodes,
        selected_output=selected,
        confidence_levels=confidence_levels,
        risk_tail=risk_tail,
        stoplight_thresholds=stoplight_thresholds,
    )
    summary_path = target / "dashboard-summary.csv"
    _write_dashboard_csv(summary_path, summary_text)
    files[summary_path.name] = summary_path
    risk_text = result_dashboard_csv(
        result,
        "risk_metrics",
        outputs=selected_nodes,
        selected_output=selected,
        confidence_levels=confidence_levels,
        risk_tail=risk_tail,
        stoplight_thresholds=stoplight_thresholds,
    )
    risk_path = target / "dashboard-risk-metrics.csv"
    _write_dashboard_csv(risk_path, risk_text)
    files[risk_path.name] = risk_path
    stoplight_text = result_dashboard_csv(
        result,
        "stoplight",
        outputs=selected_nodes,
        selected_output=selected,
        confidence_levels=confidence_levels,
        risk_tail=risk_tail,
        stoplight_thresholds=stoplight_thresholds,
    )
    stoplight_path = target / "dashboard-stoplight.csv"
    _write_dashboard_csv(stoplight_path, stoplight_text)
    files[stoplight_path.name] = stoplight_path
    if dashboard.sensitivity:
        sensitivity_path = target / "dashboard-sensitivity.csv"
        _write_dashboard_csv(
            sensitivity_path,
            pd.DataFrame(list(dashboard.sensitivity)).to_csv(index=False),
        )
        files[sensitivity_path.name] = sensitivity_path
    if dashboard.tornado:
        tornado_path = target / "dashboard-tornado.csv"
        _write_dashboard_csv(
            tornado_path,
            pd.DataFrame(list(dashboard.tornado)).to_csv(index=False),
        )
        files[tornado_path.name] = tornado_path
    chart_path = target / f"dashboard-{chart.filename}"
    chart_path.write_bytes(chart.png_bytes)
    files[chart_path.name] = chart_path
    return DashboardExportArtifacts(output_dir=target, files=files)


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


def report_branding_preset(name: str) -> dict[str, Any]:
    """Return a copy of a named report branding preset mapping."""
    normalized = str(name or "default").strip().lower().replace("-", "_")
    aliases = {"model": "default", "metadata": "default", "blue": "corporate"}
    normalized = aliases.get(normalized, normalized)
    if normalized not in _REPORT_BRANDING_PRESETS:
        raise InvalidParameterError(
            f"Unknown report branding preset {name!r}; choose from "
            + ", ".join(_REPORT_BRANDING_PRESETS)
        )
    return copy.deepcopy(_REPORT_BRANDING_PRESETS[normalized])


def report_export_options() -> dict[str, Any]:
    """Return UI/report export options for templates, formats and branding."""
    return _strict_json_value(
        {
            "templates": [dict(item) for item in _REPORT_TEMPLATE_OPTIONS],
            "formats": list(REPORT_EXPORT_FORMATS),
            "branding_presets": [
                {
                    "value": key,
                    "label": _REPORT_BRANDING_PRESET_LABELS.get(key, key),
                    "branding": copy.deepcopy(value),
                }
                for key, value in _REPORT_BRANDING_PRESETS.items()
            ],
        }
    )


def _resolve_report_model_path(
    result_or_artifacts: SimulationResult | RunArtifacts,
    model_path: str | Path | None,
    workspace_root: str | Path | None,
) -> Path:
    candidate: str | Path | None = model_path
    if candidate is None and isinstance(result_or_artifacts, RunArtifacts):
        artifact_model_path = result_or_artifacts.model_path
        if artifact_model_path is not None and Path(artifact_model_path).is_file():
            candidate = artifact_model_path
    if candidate is None:
        raise InvalidParameterError(
            "A source model path is required to export a report for a SimulationResult."
        )
    if workspace_root is not None:
        resolved = resolve_safe_path(
            candidate,
            workspace_root=workspace_root,
            must_exist=True,
            expect="file",
            allowed_suffixes=_MODEL_SUFFIXES,
            max_bytes=10 * 1024 * 1024,
        )
    else:
        resolved = Path(candidate).expanduser()
        if not resolved.is_file():
            raise FileNotFoundError(f"Model file not found: {resolved}")
        resolved = resolved.resolve()
    return resolved


def _resolve_report_brand_file(
    brand_file: str | Path | Mapping[str, Any] | None,
    workspace_root: str | Path | None,
) -> Path | Mapping[str, Any] | None:
    if brand_file is None:
        return None
    if isinstance(brand_file, Mapping):
        return _strict_json_value(copy.deepcopy(dict(brand_file)))
    if workspace_root is not None:
        return resolve_safe_path(
            brand_file,
            workspace_root=workspace_root,
            must_exist=True,
            expect="file",
            allowed_suffixes=(".yaml", ".yml"),
            max_bytes=1024 * 1024,
        )
    resolved = Path(brand_file).expanduser()
    if not resolved.is_file():
        raise FileNotFoundError(f"Report brand file not found: {resolved}")
    return resolved.resolve()


def render_run_report(
    result_or_artifacts: SimulationResult | RunArtifacts,
    *,
    output_dir: str | Path,
    workspace_root: str | Path | None = None,
    model_path: str | Path | None = None,
    formats: Sequence[str] | str | None = ("html",),
    template: str | None = None,
    audience: str | None = None,
    brand_file: str | Path | Mapping[str, Any] | None = None,
    branding: Mapping[str, Any] | None = None,
    branding_preset: str | None = None,
    outputs: str | Sequence[str] | None = None,
    include_sensitivity: bool = True,
    include_figures: bool = True,
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
    stoplight_thresholds: Sequence[float] | float | None = None,
    stoplight_tail: str | None = None,
    stoplight_labels: Sequence[str] | Mapping[str, str] | None = None,
    overwrite: bool = True,
    keep_source: bool = False,
    quarto: str | Path | None = None,
    timeout: float = 300.0,
    pdf_engine: str | None = None,
    progress: ReportProgressCallback | None = None,
) -> ReportArtifacts:
    """Render a report from an existing UI/service run without re-simulating.

    The run result, model metadata and run manifest are linked to the
    workspace model version. ``output_dir`` is confined to the workspace when
    ``workspace_root`` is supplied. ``progress`` receives human-readable
    stage messages while the report is prepared, rendered and published.
    """
    if progress is not None and not callable(progress):
        raise TypeError("progress must be callable or None.")
    result = _extract_result(result_or_artifacts)
    manifest: Mapping[str, Any] | None = None
    if isinstance(result_or_artifacts, RunArtifacts):
        manifest = result_or_artifacts.manifest
    if workspace_root is not None:
        resolved_output = resolve_safe_path(output_dir, workspace_root=workspace_root)
    else:
        resolved_output = Path(output_dir).expanduser()
    resolved_model_path = _resolve_report_model_path(
        result_or_artifacts,
        model_path,
        workspace_root,
    )
    resolved_brand_file = _resolve_report_brand_file(brand_file, workspace_root)
    effective_branding: dict[str, Any] = {}
    if branding_preset is not None and str(branding_preset).strip().lower() not in {
        "",
        "default",
    }:
        effective_branding.update(report_branding_preset(branding_preset))
    if branding is not None:
        if not isinstance(branding, Mapping):
            raise InvalidParameterError("branding must be a mapping.")
        effective_branding.update(copy.deepcopy(dict(branding)))
    if progress is not None:
        progress("Loading model and preparing report export")
    model = load_model(resolved_model_path)
    return render_report(
        model,
        result,
        resolved_output,
        manifest=manifest,
        formats=formats,
        template=template,
        audience=audience,
        brand_file=resolved_brand_file,
        branding=effective_branding or None,
        outputs=outputs,
        include_sensitivity=include_sensitivity,
        include_figures=include_figures,
        include_model_dag=include_model_dag,
        model_dag=model_dag,
        stoplight_thresholds=stoplight_thresholds,
        stoplight_tail=stoplight_tail,
        stoplight_labels=stoplight_labels,
        overwrite=overwrite,
        keep_source=keep_source,
        quarto=quarto,
        timeout=timeout,
        pdf_engine=pdf_engine,
        progress=progress,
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
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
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
    progress: ReportProgressCallback | None = None,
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
    progress : callable, optional
        Optional callback receiving human-readable report rendering stages.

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
    if progress is not None and not callable(progress):
        raise TypeError("progress must be callable or None.")
    if progress is not None:
        progress("Preparing report export")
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
            include_model_dag=include_model_dag,
            model_dag=model_dag,
            executable=executable,
            progress=progress,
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
        include_model_dag=include_model_dag,
        model_dag=model_dag,
        audience=audience,
        sections=sections,
        outputs=outputs,
        branding=branding,
        csl=csl,
        executable=executable,
        stoplight_thresholds=stoplight_thresholds,
        stoplight_tail=stoplight_tail,
        stoplight_labels=stoplight_labels,
        progress=progress,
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
    include_model_dag: bool | None = None,
    model_dag: Mapping[str, Any] | bool | None = None,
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
        include_model_dag=include_model_dag,
        model_dag=model_dag,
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

    def model_output_names(self, path: str | Path) -> tuple[str, ...]:
        """Return declared output node names for a workspace model."""
        return self.open_model(path).outputs

    def sampling_methods(self) -> tuple[str, ...]:
        """Return canonical sampling strategy names supported by the engine."""
        return tuple(list_sampling_methods())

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

    def list_workspace_runs(self, *, limit: int = 20) -> tuple[RunWorkspaceEntry, ...]:
        """List persisted simulation run directories in the service workspace."""
        return list_workspace_runs(self.workspace_root, limit=limit)

    def open_run(self, output_dir: str | Path) -> RunArtifacts:
        """Reopen a persisted run directory confined to the workspace."""
        resolved = self.resolve_path(
            output_dir,
            must_exist=True,
            expect="directory",
        )
        return open_run_artifacts(
            resolved,
            workspace_root=self.workspace_root,
        )

    def build_result_dashboard(
        self,
        result_or_artifacts: SimulationResult | RunArtifacts,
        *,
        outputs: str | Sequence[str] | None = None,
        selected_output: str | None = None,
        confidence_levels: Sequence[float] | float = (0.95,),
        risk_tail: str = "upper",
        stoplight_thresholds: Any = None,
        include_sensitivity: bool = True,
        include_tornado: bool = True,
    ) -> ResultDashboard:
        """Build dashboard analytics tables/chart data using core APIs."""
        return build_result_dashboard(
            result_or_artifacts,
            outputs=outputs,
            selected_output=selected_output,
            confidence_levels=confidence_levels,
            risk_tail=risk_tail,
            stoplight_thresholds=stoplight_thresholds,
            include_sensitivity=include_sensitivity,
            include_tornado=include_tornado,
        )

    def build_result_chart(
        self,
        result_or_artifacts: SimulationResult | RunArtifacts,
        node: str,
        kind: str = "histogram",
        *,
        threshold: float | None = None,
        theme: Any | None = None,
    ) -> ResultChart:
        """Render a deterministic PNG chart through the core visualization API."""
        return build_result_chart(
            result_or_artifacts,
            node,
            kind,
            threshold=threshold,
            theme=theme,
        )

    def result_dashboard_csv(
        self,
        result_or_artifacts: SimulationResult | RunArtifacts,
        table: str,
        *,
        outputs: str | Sequence[str] | None = None,
        selected_output: str | None = None,
        confidence_levels: Sequence[float] | float = (0.95,),
        risk_tail: str = "upper",
        stoplight_thresholds: Any = None,
    ) -> str:
        """Return a canonical CSV string for one dashboard table."""
        return result_dashboard_csv(
            result_or_artifacts,
            table,
            outputs=outputs,
            selected_output=selected_output,
            confidence_levels=confidence_levels,
            risk_tail=risk_tail,
            stoplight_thresholds=stoplight_thresholds,
        )

    def export_result_dashboard(
        self,
        result_or_artifacts: SimulationResult | RunArtifacts,
        output_dir: str | Path,
        *,
        outputs: str | Sequence[str] | None = None,
        selected_output: str | None = None,
        chart_kind: str = "histogram",
        threshold: float | None = None,
        confidence_levels: Sequence[float] | float = (0.95,),
        risk_tail: str = "upper",
        stoplight_thresholds: Any = None,
        theme: Any | None = None,
    ) -> DashboardExportArtifacts:
        """Persist dashboard CSV/PNG artifacts inside the workspace."""
        return export_result_dashboard(
            result_or_artifacts,
            output_dir,
            workspace_root=self.workspace_root,
            outputs=outputs,
            selected_output=selected_output,
            chart_kind=chart_kind,
            threshold=threshold,
            confidence_levels=confidence_levels,
            risk_tail=risk_tail,
            stoplight_thresholds=stoplight_thresholds,
            theme=theme,
        )

    def compare_scenarios(
        self,
        model_path: str | Path,
        *,
        scenarios: Any = None,
        seed: Any = None,
        nsim: int | None = None,
        sampler: str | None = None,
    ) -> ScenarioArtifacts:
        """Run scenario comparison in memory for a workspace model."""
        resolved = self.resolve_path(
            model_path,
            must_exist=True,
            expect="file",
            allowed_suffixes=_MODEL_SUFFIXES,
            max_bytes=10 * 1024 * 1024,
        )
        return run_scenario_comparison(
            resolved,
            scenarios=scenarios,
            seed=seed,
            nsim=nsim,
            sampler=sampler,
            output_dir=None,
            manifest_path=None,
            csv_path=None,
        )

    def list_model_templates(self) -> tuple[ModelTemplate, ...]:
        """Return available starter and reference model templates."""
        return list_model_templates()

    def report_export_options(self) -> dict[str, Any]:
        """Return report templates, formats and branding preset options."""
        return report_export_options()

    def render_report(
        self,
        source: SimulationResult | RunArtifacts | str | Path | None = None,
        *,
        output_dir: str | Path,
        **options: Any,
    ) -> ReportArtifacts:
        """Render a report from a workspace model path or existing run result.

        Path sources run the model through :func:`run_report`; precomputed
        :class:`SimulationResult` or :class:`RunArtifacts` instances render
        directly via :func:`render_run_report` without re-simulating. A
        ``model_path`` or ``bundle_path`` keyword may be supplied instead of a
        positional source.
        """
        if source is None:
            model_path = options.pop("model_path", None)
            bundle_path = options.pop("bundle_path", None)
            if model_path is not None and bundle_path is not None:
                raise InvalidParameterError(
                    "Specify either model_path or bundle_path, not both."
                )
            if model_path is not None:
                return self.run_report(
                    model_path,
                    output_dir=output_dir,
                    **options,
                )
            if bundle_path is not None:
                return self.run_report(
                    None,
                    output_dir=output_dir,
                    bundle_path=bundle_path,
                    **options,
                )
            raise InvalidParameterError(
                "Specify a run result, existing result, model_path or bundle_path."
            )
        if isinstance(source, (str, os.PathLike)):
            return self.run_report(source, output_dir=output_dir, **options)
        if "bundle_path" in options:
            raise InvalidParameterError(
                "bundle_path cannot be combined with a precomputed run result."
            )
        return self.render_run_report(source, output_dir=output_dir, **options)

    def render_run_report(
        self,
        result_or_artifacts: SimulationResult | RunArtifacts,
        *,
        output_dir: str | Path,
        **options: Any,
    ) -> ReportArtifacts:
        """Render a report from an existing result confined to this workspace."""
        return render_run_report(
            result_or_artifacts,
            output_dir=output_dir,
            workspace_root=self.workspace_root,
            **options,
        )

    def run_report(
        self,
        path: str | Path | None = None,
        *,
        output_dir: str | Path,
        **options: Any,
    ) -> ReportArtifacts:
        """Run or replay a workspace model and render its report with confined paths."""
        options = dict(options)
        destination = self.resolve_path(output_dir)
        if path is None:
            bundle_path = options.get("bundle_path")
            if bundle_path is None:
                raise InvalidParameterError(
                    "Specify either a model path or bundle_path."
                )
            options["bundle_path"] = self.resolve_path(
                bundle_path,
                must_exist=True,
                expect="file",
                allowed_suffixes=(".json",),
                max_bytes=10 * 1024 * 1024,
            )
            return run_report(None, output_dir=destination, **options)
        model_path = self.resolve_path(
            path,
            must_exist=True,
            expect="file",
            allowed_suffixes=_MODEL_SUFFIXES,
            max_bytes=10 * 1024 * 1024,
        )
        brand_file = options.get("brand_file")
        if brand_file is not None and not isinstance(brand_file, Mapping):
            options["brand_file"] = self.resolve_path(
                brand_file,
                must_exist=True,
                expect="file",
                allowed_suffixes=(".yaml", ".yml"),
                max_bytes=1024 * 1024,
            )
        return run_report(
            model_path,
            output_dir=destination,
            **options,
        )

    def distribution_catalog(self) -> list[dict[str, Any]]:
        """Return metadata for registered distributions."""
        return distribution_catalog()

    def operation_catalog(self) -> list[dict[str, Any]]:
        """Return metadata for registered operations."""
        return operation_catalog()

    def list_model_nodes(self, model: Model) -> tuple[ModelNodeView, ...]:
        """Return editable node views for an in-memory model."""
        return list_model_nodes(model)

    def model_node(self, model: Model, name: str) -> ModelNodeView:
        """Return one editable node view."""
        return model_node_view(model, name)

    def model_dag(
        self,
        model: Model,
        report: ValidationReport | None = None,
    ) -> ModelDAG:
        """Build the shared deterministic model DAG payload."""
        return build_model_dag(model, report=report)

    def model_graph(
        self,
        model: Model,
        report: ValidationReport | None = None,
    ) -> ModelDAG:
        """Build a read-only auto-laid-out DAG preview payload."""
        return build_model_dag(model, report=report)

    def model_dag_export(
        self,
        model: Model,
        *,
        format: str = "svg",
        theme: str = "light",
        show_params: bool = True,
        compact: bool = False,
    ) -> bytes:
        """Render the current model DAG as downloadable SVG or PNG bytes."""
        dag = build_model_dag(model, report=model.validate())
        rendered = render_model_dag(
            dag,
            format=format,
            theme=theme,
            show_params=show_params,
            compact=compact,
        )
        return rendered.encode("utf-8") if isinstance(rendered, str) else rendered

    def add_model_node(
        self,
        model: Model,
        *,
        name: str,
        node_type: str,
        description: str | None = "",
        value: Any = None,
        distribution_type: str | None = None,
        parameters: Mapping[str, Any] | None = None,
        truncation: Mapping[str, Any] | None = None,
        expression: str | None = None,
        operation: str | None = None,
        inputs: Any = None,
        rowwise: bool = False,
    ) -> Model:
        """Return a cloned draft model with a new node."""
        return add_model_node(
            model,
            name=name,
            node_type=node_type,
            description=description,
            value=value,
            distribution_type=distribution_type,
            parameters=parameters,
            truncation=truncation,
            expression=expression,
            operation=operation,
            inputs=inputs,
            rowwise=rowwise,
        )

    def replace_model_node(
        self,
        model: Model,
        name: str,
        *,
        new_name: str | None = None,
        node_type: str,
        description: str | None = "",
        value: Any = None,
        distribution_type: str | None = None,
        parameters: Mapping[str, Any] | None = None,
        truncation: Mapping[str, Any] | None = None,
        expression: str | None = None,
        operation: str | None = None,
        inputs: Any = None,
        rowwise: bool = False,
    ) -> Model:
        """Return a cloned draft model with a reconfigured/renamed node."""
        return replace_model_node(
            model,
            name,
            new_name=new_name,
            node_type=node_type,
            description=description,
            value=value,
            distribution_type=distribution_type,
            parameters=parameters,
            truncation=truncation,
            expression=expression,
            operation=operation,
            inputs=inputs,
            rowwise=rowwise,
        )

    def rename_model_node(self, model: Model, old_name: str, new_name: str) -> Model:
        """Return a cloned draft model with a node renamed."""
        return rename_model_node(model, old_name, new_name)

    def remove_model_node(self, model: Model, name: str) -> Model:
        """Return a cloned draft model with a node removed."""
        return remove_model_node(model, name)

    def validate_formula(
        self,
        model: Model | None,
        expression: str,
        *,
        input_mapping: Mapping[str, str] | None = None,
        node_name: str | None = None,
    ) -> FormulaValidation:
        """Validate a safe formula expression and references."""
        return validate_formula_expression(
            model,
            expression,
            input_mapping=input_mapping,
            node_name=node_name,
        )

    def preview_distribution(
        self,
        distribution_type: str,
        parameters: Mapping[str, Any] | None = None,
        truncation: Mapping[str, Any] | None = None,
    ) -> DistributionPreview:
        """Validate and compute PDF/CDF preview data for a distribution."""
        return preview_distribution(
            distribution_type,
            parameters,
            truncation,
        )

    def list_model_correlations(
        self, model: Model
    ) -> tuple[ModelCorrelationGroup, ...]:
        """Return correlation groups stored on an in-memory model."""
        return list_model_correlations(model)

    def validate_model_correlation(
        self,
        model: Model,
        nodes: Sequence[str],
        matrix: Any,
        *,
        group_index: int | None = None,
    ) -> CorrelationValidation:
        """Validate correlation node selection and matrix constraints."""
        return validate_model_correlation(
            model,
            nodes,
            matrix,
            group_index=group_index,
        )

    def validate_correlation_matrix(
        self,
        nodes: Sequence[str],
        matrix: Any,
    ) -> CorrelationValidation:
        """Validate a correlation matrix independently of a model."""
        return validate_correlation_matrix_editor(nodes, matrix)

    def set_model_correlation(
        self,
        model: Model,
        nodes: Sequence[str],
        matrix: Any,
        *,
        group_index: int | None = None,
    ) -> Model:
        """Return a cloned model with a validated correlation group saved."""
        return set_model_correlation_group(
            model,
            nodes,
            matrix,
            group_index=group_index,
        )

    def remove_model_correlation(self, model: Model, group_index: int) -> Model:
        """Return a cloned model with one correlation group removed."""
        return remove_model_correlation_group(model, group_index)

    def fit_candidate_distributions(self) -> tuple[str, ...]:
        """Return distribution names supported by the fitting wizard."""
        return fit_candidate_distributions()

    def fit_default_candidates(self) -> tuple[str, ...]:
        """Return default fitting candidates."""
        return fit_default_candidates()

    def inspect_fit_upload(
        self,
        data: str | bytes | bytearray,
        filename: str,
        *,
        header: bool | None = None,
        delimiter: str = ",",
    ) -> FitUploadInspection:
        """Inspect an uploaded CSV/XLSX fitting dataset in memory."""
        return inspect_fit_upload(
            data,
            filename,
            header=header,
            delimiter=delimiter,
        )

    def fit_uploaded_data(
        self,
        data: str | bytes | bytearray,
        filename: str,
        *,
        column: str | None = None,
        candidates: Sequence[str] | str | None = None,
        method: str = "mle",
        seed: int | None = 0,
        n_mc_samples: int = 99,
        header: bool | None = None,
        delimiter: str = ",",
    ) -> FitArtifacts:
        """Fit candidate distributions to uploaded dataset bytes."""
        return fit_uploaded_data(
            data,
            filename,
            column=column,
            candidates=candidates,
            method=method,
            seed=seed,
            n_mc_samples=n_mc_samples,
            header=header,
            delimiter=delimiter,
        )

    def create_fitted_distribution_node(
        self,
        model: Model,
        *,
        name: str,
        fit: FitResult | Mapping[str, Any],
        description: str = "",
        truncation: Mapping[str, Any] | None = None,
    ) -> Model:
        """Create a distribution node from a chosen fit result."""
        return create_distribution_node_from_fit(
            model,
            name=name,
            fit=fit,
            description=description,
            truncation=truncation,
        )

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

    def create_template_project(
        self,
        template: str = "starter",
        *,
        path: str | Path | None = None,
        overwrite: bool = False,
    ) -> ModelDocument:
        """Create and save a new workspace project from a model template."""
        return create_template_project(
            template,
            path=path,
            workspace_root=self.workspace_root,
            overwrite=overwrite,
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
        organization: str | None = None,
        prepared_for: str | None = None,
        units: Mapping[str, Any] | str | None = None,
    ) -> Model:
        """Return a cloned model with edited metadata fields."""
        return update_model_metadata(
            model,
            title=title,
            description=description,
            authors=authors,
            assumptions=assumptions,
            citations=citations,
            organization=organization,
            prepared_for=prepared_for,
            units=units,
        )

    def update_model_settings(
        self,
        model: Model,
        *,
        seed: Any = None,
        nsim: Any = None,
        sampling: Any = None,
    ) -> Model:
        """Return a cloned model with edited default run settings."""
        return update_model_settings(
            model,
            seed=seed,
            nsim=nsim,
            sampling=sampling,
        )

    def list_model_scenarios(self, model: Model) -> tuple[ModelScenarioView, ...]:
        """Return editable declared-scenario views for a model."""
        return list_model_scenarios(model)

    def set_model_scenario(
        self,
        model: Model,
        *,
        name: str,
        description: str = "",
        weight: Any = 1.0,
        inputs: Mapping[str, Any] | None = None,
        distributions: Mapping[str, Any] | None = None,
        settings: Mapping[str, Any] | None = None,
        original_name: str | None = None,
    ) -> Model:
        """Return a cloned model with a validated scenario added or updated."""
        return set_model_scenario(
            model,
            name=name,
            description=description,
            weight=weight,
            inputs=inputs,
            distributions=distributions,
            settings=settings,
            original_name=original_name,
        )

    def remove_model_scenario(self, model: Model, name: str) -> Model:
        """Return a cloned model with one declared scenario removed."""
        return remove_model_scenario(model, name)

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
