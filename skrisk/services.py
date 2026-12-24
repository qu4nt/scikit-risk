"""Shared service layer for CLI commands and Python workflows.

The command-line interface delegates model scaffolding, validation, execution,
artifact writing and registry listing to these functions. Services perform
filesystem and simulation work and never print; presentation, Rich progress
and exit-code handling belong to :mod:`skrisk.cli`.
"""

from __future__ import annotations

import dataclasses
import inspect
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .distributions import DISTRIBUTION_REGISTRY, Normal
from .model import Model
from .reproducibility import (
    _strict_json_value,
    write_run_manifest,
)
from .results import SimulationResult
from .sampling import normalize_sampler
from .schema import dump_model, load_model, validate_model_file
from .validation import ValidationReport

__all__ = [
    "DEFAULT_MODEL_FILENAME",
    "RunArtifacts",
    "distribution_catalog",
    "initialize_model_file",
    "run_model_file",
    "validate_model_path",
]

DEFAULT_MODEL_FILENAME = "model.yaml"
ProgressCallback = Callable[[Any], None]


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


def _normalize_model_path(path: str | Path) -> Path:
    resolved = Path(path).expanduser()
    if not resolved.exists():
        # Keep the caller-provided path for validation error messages while
        # still allowing the schema loader to report missing files.
        return resolved
    return resolved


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


def _sample_cell(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return json.dumps(
            _strict_json_value(value.tolist()),
            sort_keys=True,
            ensure_ascii=False,
        )
    if isinstance(value, (Mapping, list, tuple)):
        return json.dumps(
            _strict_json_value(value),
            sort_keys=True,
            ensure_ascii=False,
        )
    return value


def _sample_frame(result: SimulationResult) -> pd.DataFrame:
    nsim = int(result.nsim or 0)
    if nsim <= 0:
        return pd.DataFrame()
    names = list(result.output_names) or list(result.keys())
    columns: dict[str, Any] = {}
    for name in names:
        value = result[name]
        if isinstance(value, np.ndarray):
            if value.ndim == 1 and value.shape[0] == nsim:
                if value.dtype == object:
                    columns[name] = [_sample_cell(item) for item in value]
                else:
                    columns[name] = value
            else:
                columns[name] = [_sample_cell(value)] * nsim
        else:
            columns[name] = [_sample_cell(value)] * nsim
    return pd.DataFrame(columns)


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
