"""Deterministic result export utilities for CSV and Parquet outputs.

Exports are written only to explicit caller-provided paths/directories. The
module builds tidy per-node sample, summary and optional risk-metric tables
while preserving node names, dtypes (where the format supports them), metadata
and manifest provenance. Parquet requires the optional ``pyarrow`` dependency.
"""

from __future__ import annotations

import importlib.util
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .exceptions import InvalidParameterError
from .reproducibility import _json_safe, _strict_json_value

__all__ = [
    "ExportArtifacts",
    "export_csv",
    "export_parquet",
    "export_results",
    "export_risk_metrics",
    "export_samples",
    "export_summary",
    "metadata_payload",
    "risk_metrics_dataframe",
    "samples_dataframe",
    "summary_dataframe",
    "write_risk_metrics",
    "write_samples",
    "write_summary",
]

_FORMAT_ALIASES = {
    "csv": "csv",
    "parquet": "parquet",
    "pq": "parquet",
    "arrow": "parquet",
    "both": "both",
}


@dataclass(frozen=True)
class ExportArtifacts:
    """Files produced by :func:`export_results`.

    Attributes
    ----------
    output_dir : pathlib.Path
        Explicit output directory.
    formats : tuple of str
        Normalized export formats (``"csv"`` and/or ``"parquet"``).
    files : dict of str to pathlib.Path
        Mapping from written filename (for example ``"samples.csv"``) to path.
    """

    output_dir: Path
    formats: tuple[str, ...]
    files: dict[str, Path]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly description of exported files."""
        return {
            "output_dir": str(self.output_dir),
            "formats": list(self.formats),
            "files": {name: str(path) for name, path in self.files.items()},
        }


def _require_parquet() -> None:
    if importlib.util.find_spec("pyarrow") is None:
        raise ImportError(
            "Writing Parquet files requires the optional 'pyarrow' dependency. "
            'Install it with: uv add "scikit-risk[parquet]" '
            '(or pip install "scikit-risk[parquet]").'
        )


def _normalize_formats(formats: Sequence[str] | str) -> tuple[str, ...]:
    if isinstance(formats, str):
        raw = [formats]
    elif isinstance(formats, Sequence) and not isinstance(formats, (bytes, bytearray)):
        raw = [str(item) for item in formats]
    else:
        raise InvalidParameterError(
            "formats must be a format name or a sequence of format names."
        )
    if not raw:
        raise InvalidParameterError("At least one export format is required.")
    selected: list[str] = []
    for item in raw:
        normalized = _FORMAT_ALIASES.get(item.strip().lower())
        if normalized is None:
            raise InvalidParameterError(
                f"Unsupported export format {item!r}; choose from csv or parquet."
            )
        if normalized == "both":
            for part in ("csv", "parquet"):
                if part not in selected:
                    selected.append(part)
        elif normalized not in selected:
            selected.append(normalized)
    return tuple(selected)


def _single_format(format_value: str) -> str:
    normalized = _normalize_formats(format_value)
    if len(normalized) != 1:
        raise InvalidParameterError(
            "Single-file export accepts one format ('csv' or 'parquet'); use "
            "export_results(formats=...) for multiple formats."
        )
    return normalized[0]


def _resolve_export_path(
    path: str | Path,
    *,
    format: str | None,
    default_name: str,
    default_format: str,
) -> tuple[Path, str]:
    target = Path(path).expanduser()
    if target.exists() and target.is_dir():
        chosen_format = _single_format(format) if format is not None else default_format
        suffix = ".csv" if chosen_format == "csv" else ".parquet"
        return target / f"{default_name}{suffix}", chosen_format
    if format is None:
        suffix = target.suffix.lower()
        if suffix == ".csv":
            chosen = "csv"
        elif suffix in {".parquet", ".pq"}:
            chosen = "parquet"
        else:
            raise InvalidParameterError(
                f"Cannot infer export format from path {target}; use a .csv or "
                f".parquet suffix or pass format='{default_format}'."
            )
    else:
        chosen = _single_format(format)
        expected_suffix = ".csv" if chosen == "csv" else ".parquet"
        if target.suffix == "":
            target = target.with_suffix(expected_suffix)
        else:
            allowed_suffixes = {".csv"} if chosen == "csv" else {".parquet", ".pq"}
            if target.suffix.lower() not in allowed_suffixes:
                raise InvalidParameterError(
                    f"Export path {target} does not match format {chosen!r}; use a "
                    f"{expected_suffix} suffix or select another format."
                )
    if chosen == "parquet":
        _require_parquet()
    return target, chosen


def _cell_for_export(value: Any) -> Any:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, np.ndarray):
        return json.dumps(
            _strict_json_value(value.tolist()),
            sort_keys=True,
            ensure_ascii=False,
        )
    if isinstance(value, (Mapping, list, tuple, set, frozenset)):
        return json.dumps(
            _strict_json_value(value),
            sort_keys=True,
            ensure_ascii=False,
        )
    if value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if hasattr(value, "isoformat") and callable(value.isoformat):
        try:
            return value.isoformat()
        except Exception:
            pass
    return value


def _resolve_nodes(result: Any, nodes: str | Sequence[str] | None) -> list[str]:
    available = [str(name) for name in result.keys()]
    if nodes is None:
        return available
    if isinstance(nodes, str):
        selected = [nodes]
    elif isinstance(nodes, Sequence) and not isinstance(nodes, (bytes, bytearray)):
        selected = [str(item) for item in nodes]
    else:
        raise InvalidParameterError(
            "nodes must be a node name or a sequence of node names."
        )
    if not selected:
        raise InvalidParameterError("At least one node is required.")
    missing = [name for name in selected if name not in available]
    if missing:
        raise InvalidParameterError(
            "Unknown node(s) for export: "
            + ", ".join(missing)
            + "; available nodes: "
            + ", ".join(available)
        )
    return selected


def _resolve_nsim(result: Any, selected: Sequence[str]) -> int:
    nsim = getattr(result, "nsim", None)
    if isinstance(nsim, (int, np.integer)) and not isinstance(nsim, bool) and nsim > 0:
        return int(nsim)
    lengths: list[int] = []
    for name in selected:
        value = result[name]
        if isinstance(value, np.ndarray) and value.ndim >= 1:
            lengths.append(int(value.shape[0]))
    if lengths:
        return min(lengths)
    raise InvalidParameterError(
        "Result has no positive nsim or array-valued nodes to export."
    )


def _sample_series(value: Any, *, nsim: int, node: str) -> Any:
    if isinstance(value, np.ndarray):
        if value.ndim != 1:
            raise InvalidParameterError(
                f"Cannot export node {node!r}: expected a 1-D sample array, got "
                f"shape {value.shape}."
            )
        if value.shape[0] != nsim:
            raise InvalidParameterError(
                f"Cannot export node {node!r}: array length {value.shape[0]} does "
                f"not match nsim={nsim}."
            )
        if value.dtype == object:
            return pd.Series([_cell_for_export(item) for item in value], name=node)
        return pd.Series(value, name=node)
    if isinstance(value, np.generic):
        value = value.item()
    return pd.Series([_cell_for_export(value)] * nsim, name=node)


def samples_dataframe(
    result: Any,
    nodes: str | Sequence[str] | None = None,
) -> pd.DataFrame:
    """Return per-node sample observations as a typed DataFrame.

    Parameters
    ----------
    result : skrisk.results.SimulationResult
        Result whose node values should be exported. Defaults to all nodes in
        result order; pass ``nodes=result.output_names`` for outputs only.
    nodes : str or sequence of str, optional
        Explicit node names to include.

    Returns
    -------
    pandas.DataFrame
        One column per node, preserving numeric/boolean dtypes. Ragged/object
        values are serialized as canonical JSON strings for CSV/Parquet
        interoperability.
    """
    selected = _resolve_nodes(result, nodes)
    nsim = _resolve_nsim(result, selected)
    columns = {
        node: _sample_series(result[node], nsim=nsim, node=node) for node in selected
    }
    return pd.DataFrame(columns, index=pd.RangeIndex(nsim, name=None))


def summary_dataframe(
    result: Any,
    nodes: str | Sequence[str] | None = None,
    **kwargs: Any,
) -> pd.DataFrame:
    """Return the result summary table as a DataFrame (see ``result.summary``)."""
    summary = result.summary(nodes=nodes, **kwargs)
    return summary.to_dataframe()


def risk_metrics_dataframe(
    result: Any,
    nodes: str | Sequence[str] | None = None,
    *,
    confidence_levels: Sequence[float] | float = (0.95,),
    confidence_level: float | None = None,
    tail: str = "upper",
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """Return a risk metrics table (``var_*``/``cvar_*`` and metadata)."""
    metrics = result.risk_metrics(
        nodes=nodes,
        confidence_levels=confidence_levels,
        confidence_level=confidence_level,
        tail=tail,
        labels=labels,
        units=units,
    )
    return metrics.to_dataframe()


def metadata_payload(
    result: Any,
    *,
    include_timestamps: bool = False,
) -> dict[str, Any]:
    """Build deterministic result/node metadata for ``metadata.json`` exports.

    Parameters
    ----------
    result : skrisk.results.SimulationResult
        Result whose metadata should be summarized.
    include_timestamps : bool, default False
        Include run provenance timestamps. Timestamps are excluded by default
        so identical results produce byte-identical metadata exports; use
        ``include_manifest=True`` when full audit timestamps are needed.

    Returns
    -------
    dict
        Strict JSON-safe metadata with nodes, checksums and provenance.
    """
    provenance_raw = getattr(result, "provenance", {}) or {}
    if isinstance(provenance_raw, Mapping):
        provenance: Any = dict(provenance_raw)
        if not include_timestamps:
            provenance.pop("timestamps", None)
    else:
        provenance = provenance_raw
    payload = {
        "metadata": result.metadata,
        "node_metadata": getattr(result, "node_metadata", {}),
        "seed": result.seed,
        "nsim": result.nsim,
        "sampling_method": getattr(result, "sampling_method", None),
        "sampling_config": getattr(result, "sampling_config", {}),
        "rng_scheme_version": getattr(result, "rng_scheme_version", None),
        "run_config": getattr(result, "run_config", {}),
        "correlation_diagnostics": getattr(result, "correlation_diagnostics", {}),
        "provenance": provenance,
        "outputs": list(getattr(result, "output_names", ()) or ()),
        "model_hash": getattr(result, "model_hash", None),
        "result_checksum": getattr(result, "result_checksum", None),
        "result_checksums": getattr(result, "result_checksums", None),
    }
    return _strict_json_value(_json_safe(payload))


def _write_frame(frame: pd.DataFrame, target: Path, format_name: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if format_name == "csv":
        frame.to_csv(target, index=False, lineterminator="\n")
        return
    if format_name == "parquet":
        _require_parquet()
        try:
            frame.to_parquet(target, index=False, engine="pyarrow")
        except ImportError as exc:
            raise ImportError(
                "Writing Parquet files requires the optional 'pyarrow' dependency. "
                'Install it with: uv add "scikit-risk[parquet]" '
                '(or pip install "scikit-risk[parquet]").'
            ) from exc
        return
    raise InvalidParameterError(f"Unsupported export format {format_name!r}.")


def write_samples(
    result: Any,
    path: str | Path,
    *,
    nodes: str | Sequence[str] | None = None,
    format: str | None = None,
) -> Path:
    """Write per-node samples to an explicit CSV or Parquet file."""
    target, chosen = _resolve_export_path(
        path,
        format=format,
        default_name="samples",
        default_format="csv",
    )
    frame = samples_dataframe(result, nodes=nodes)
    _write_frame(frame, target, chosen)
    return target


def write_summary(
    result: Any,
    path: str | Path,
    *,
    nodes: str | Sequence[str] | None = None,
    format: str | None = None,
    **summary_kwargs: Any,
) -> Path:
    """Write the summary table to an explicit CSV or Parquet file."""
    target, chosen = _resolve_export_path(
        path,
        format=format,
        default_name="summary",
        default_format="csv",
    )
    frame = summary_dataframe(result, nodes=nodes, **summary_kwargs)
    _write_frame(frame, target, chosen)
    return target


def write_risk_metrics(
    result: Any,
    path: str | Path,
    *,
    nodes: str | Sequence[str] | None = None,
    format: str | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    confidence_level: float | None = None,
    tail: str = "upper",
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
) -> Path:
    """Write risk metrics (VaR/CVaR) to an explicit CSV or Parquet file."""
    target, chosen = _resolve_export_path(
        path,
        format=format,
        default_name="risk_metrics",
        default_format="csv",
    )
    frame = risk_metrics_dataframe(
        result,
        nodes=nodes,
        confidence_levels=confidence_levels,
        confidence_level=confidence_level,
        tail=tail,
        labels=labels,
        units=units,
    )
    _write_frame(frame, target, chosen)
    return target


export_samples = write_samples
export_summary = write_summary
export_risk_metrics = write_risk_metrics


def _write_metadata(result: Any, target: Path) -> None:
    payload = metadata_payload(result)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )


def export_results(
    result: Any,
    output_dir: str | Path,
    *,
    formats: Sequence[str] | str = ("csv",),
    nodes: str | Sequence[str] | None = None,
    include_samples: bool = True,
    include_summary: bool = True,
    include_risk_metrics: bool = False,
    include_metadata: bool = True,
    include_manifest: bool = False,
    confidence_levels: Sequence[float] | float = (0.95,),
    confidence_level: float | None = None,
    tail: str = "upper",
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
    summary_kwargs: Mapping[str, Any] | None = None,
    overwrite: bool = True,
) -> ExportArtifacts:
    """Export samples, summaries, optional risk metrics and metadata artifacts.

    Parameters
    ----------
    result : skrisk.results.SimulationResult
        Simulation result to export.
    output_dir : path-like
        Explicit output directory. It is created when missing.
    formats : str or sequence of str, default ("csv",)
        Export formats: ``"csv"``, ``"parquet"`` or ``"both"`` (aliases ``pq``
        and ``arrow`` are accepted).
    nodes : str or sequence of str, optional
        Nodes to include in sample/summary/risk exports. Defaults to all result
        nodes for samples and API defaults for summary/risk.
    include_samples, include_summary : bool, default True
        Write ``samples.*`` and ``summary.*`` files.
    include_risk_metrics : bool, default False
        Write ``risk_metrics.*`` VaR/CVaR tables.
    include_metadata : bool, default True
        Write deterministic ``metadata.json`` with result/node metadata,
        checksums and provenance.
    include_manifest : bool, default False
        Write ``manifest.json`` via the result manifest helpers.
    confidence_levels, confidence_level, tail, labels, units : optional
        Forwarded to risk-metric export when enabled.
    summary_kwargs : mapping, optional
        Extra keyword arguments forwarded to ``result.summary()``.
    overwrite : bool, default True
        If false, fail before overwriting any existing artifact.

    Returns
    -------
    ExportArtifacts
        Output directory, formats and mapping of written filenames to paths.
    """
    output_path = Path(output_dir).expanduser()
    if output_path.exists() and not output_path.is_dir():
        raise NotADirectoryError(
            f"Output directory path is not a directory: {output_path}"
        )
    normalized_formats = _normalize_formats(formats)
    if "parquet" in normalized_formats:
        _require_parquet()
    selected_nodes = _resolve_nodes(result, nodes) if nodes is not None else None
    samples_frame: pd.DataFrame | None = None
    summary_frame: pd.DataFrame | None = None
    risk_frame: pd.DataFrame | None = None
    planned: dict[str, Path] = {}
    if include_samples:
        samples_frame = samples_dataframe(result, nodes=nodes)
        for format_name in normalized_formats:
            suffix = ".csv" if format_name == "csv" else ".parquet"
            planned[f"samples{suffix}"] = output_path / f"samples{suffix}"
    if include_summary:
        kwargs = dict(summary_kwargs or {})
        summary_nodes = nodes if selected_nodes is not None else None
        summary_frame = summary_dataframe(result, nodes=summary_nodes, **kwargs)
        for format_name in normalized_formats:
            suffix = ".csv" if format_name == "csv" else ".parquet"
            planned[f"summary{suffix}"] = output_path / f"summary{suffix}"
    if include_risk_metrics:
        risk_nodes = selected_nodes
        if risk_nodes is None:
            risk_nodes = list(getattr(result, "output_names", ()) or ()) or None
        risk_frame = risk_metrics_dataframe(
            result,
            nodes=risk_nodes,
            confidence_levels=confidence_levels,
            confidence_level=confidence_level,
            tail=tail,
            labels=labels,
            units=units,
        )
        for format_name in normalized_formats:
            suffix = ".csv" if format_name == "csv" else ".parquet"
            planned[f"risk_metrics{suffix}"] = output_path / f"risk_metrics{suffix}"
    if include_metadata:
        planned["metadata.json"] = output_path / "metadata.json"
    if include_manifest:
        planned["manifest.json"] = output_path / "manifest.json"
    if not planned:
        raise InvalidParameterError(
            "No export artifacts selected; enable samples, summary, risk "
            "metrics, metadata or manifest."
        )
    if not overwrite:
        existing = [path for path in planned.values() if path.exists()]
        if existing:
            raise FileExistsError(
                "Refusing to overwrite existing export artifact(s): "
                + ", ".join(str(path) for path in existing)
            )
    output_path.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    if samples_frame is not None:
        for format_name in normalized_formats:
            suffix = ".csv" if format_name == "csv" else ".parquet"
            target = output_path / f"samples{suffix}"
            _write_frame(samples_frame, target, format_name)
            written[target.name] = target
    if summary_frame is not None:
        for format_name in normalized_formats:
            suffix = ".csv" if format_name == "csv" else ".parquet"
            target = output_path / f"summary{suffix}"
            _write_frame(summary_frame, target, format_name)
            written[target.name] = target
    if risk_frame is not None:
        for format_name in normalized_formats:
            suffix = ".csv" if format_name == "csv" else ".parquet"
            target = output_path / f"risk_metrics{suffix}"
            _write_frame(risk_frame, target, format_name)
            written[target.name] = target
    if include_metadata:
        target = output_path / "metadata.json"
        _write_metadata(result, target)
        written["metadata.json"] = target
    if include_manifest:
        from .reproducibility import write_run_manifest

        target = output_path / "manifest.json"
        write_run_manifest(result, target)
        written["manifest.json"] = target
    return ExportArtifacts(
        output_dir=output_path,
        formats=normalized_formats,
        files=dict(sorted(written.items())),
    )


def export_csv(
    result: Any,
    output_dir: str | Path,
    **kwargs: Any,
) -> ExportArtifacts:
    """Export result artifacts as tidy CSV files into ``output_dir``."""
    kwargs["formats"] = ("csv",)
    return export_results(result, output_dir, **kwargs)


def export_parquet(
    result: Any,
    output_dir: str | Path,
    **kwargs: Any,
) -> ExportArtifacts:
    """Export result artifacts as Parquet files into ``output_dir``."""
    kwargs["formats"] = ("parquet",)
    return export_results(result, output_dir, **kwargs)
