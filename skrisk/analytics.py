"""Summary statistics with Monte Carlo uncertainty and convergence diagnostics.

The summary API is available from :meth:`skrisk.results.SimulationResult.summary`
and produces JSON/DataFrame-friendly :class:`SummaryResult` objects.

Conventions
-----------
- Numeric finite values are used for moment, quantile and uncertainty
  calculations; NaN/infinite values are excluded from the valid count and
  included in the missing count.
- ``std`` is the sample standard deviation (``ddof=1`` when at least two
  observations exist).
- ``skewness`` and ``kurtosis`` use the biased moment estimators from
  :func:`scipy.stats.skew` and :func:`scipy.stats.kurtosis` (Fisher excess
  kurtosis). They are omitted for boolean nodes.
- Boolean nodes report ``mean`` as the proportion of ``True`` values, retain
  boolean estimates for min/max/median/percentiles and omit continuous-only
  skewness/kurtosis. Categorical/object nodes report valid counts and category
  frequencies only.
- The target correlation matrix in models does not affect these conventions;
  Monte Carlo uncertainty assumes observations are exchangeable (i.i.d. or
  weakly dependent). Batch-means CIs capture serial dependence in chunks; for
  correlated inputs or complex models treat intervals as approximate.

Uncertainty methods
-------------------
- ``"batch_means"`` (default, fully deterministic): split the valid sample
  into ``n_batches`` contiguous batches, compute batch means/quantiles, and use
  the batch standard error with a Student-t critical value. Batch means also
  drive convergence diagnostics and effective sample size.
- ``"bootstrap"``: deterministic non-parametric bootstrap with a seed derived
  from ``seed`` and the node name; percentile confidence intervals are reported
  for means and quantiles. Batch means are still computed for convergence
  diagnostics and effective sample size.
"""

from __future__ import annotations

import json
import math
import numbers
import warnings as _warnings
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from .exceptions import InvalidParameterError

__all__ = [
    "ConvergenceDiagnostics",
    "DEFAULT_PERCENTILES",
    "NodeSummary",
    "QuantileUncertainty",
    "SummaryResult",
    "summarize_result",
]

DEFAULT_PERCENTILES: tuple[float, ...] = (0.05, 0.25, 0.5, 0.75, 0.95)
_DEFAULT_CONVERGENCE_TOLERANCE = 0.10


def _as_python_scalar(value: Any) -> Any:
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _json_float(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _normalize_percentiles(
    percentiles: Sequence[float] | float | None,
) -> tuple[float, ...]:
    if percentiles is None:
        return DEFAULT_PERCENTILES
    if isinstance(percentiles, numbers.Real) and not isinstance(percentiles, bool):
        raw = [percentiles]
    elif isinstance(percentiles, Sequence) and not isinstance(
        percentiles, (str, bytes)
    ):
        raw = list(percentiles)
    else:
        raise InvalidParameterError(
            "percentiles must be a sequence of quantiles in [0, 1] or percentages in [0, 100]."
        )
    values: list[float] = []
    for item in raw:
        if isinstance(item, bool) or not isinstance(item, numbers.Real):
            raise InvalidParameterError(f"Percentile {item!r} must be a real number.")
        value = float(item)
        if not math.isfinite(value) or value < 0.0:
            raise InvalidParameterError(
                f"Percentile {item!r} must be finite and non-negative."
            )
        values.append(value)
    if not values:
        return ()
    if all(value <= 1.0 for value in values):
        normalized = values
    elif all(value <= 100.0 for value in values):
        normalized = [value / 100.0 for value in values]
    else:
        raise InvalidParameterError(
            "Percentiles must be fractions in [0, 1] or percentages in [0, 100]."
        )
    return tuple(sorted(set(normalized)))


def _normalize_confidence_level(confidence_level: float) -> float:
    if isinstance(confidence_level, bool) or not isinstance(
        confidence_level, numbers.Real
    ):
        raise InvalidParameterError("confidence_level must be a real number.")
    level = float(confidence_level)
    if not math.isfinite(level):
        raise InvalidParameterError("confidence_level must be finite.")
    if 0.0 < level < 1.0:
        return level
    if 1.0 < level < 100.0:
        return level / 100.0
    raise InvalidParameterError(
        "confidence_level must be strictly between 0 and 1 (or a percentage in (0, 100))."
    )


def _quantile_label(quantile: float) -> str:
    percent = quantile * 100.0
    if abs(percent - round(percent)) < 1e-9:
        return f"p{int(round(percent)):02d}"
    return f"p{percent:g}".replace(".", "_")


def _infer_kind(array: np.ndarray) -> str:
    if array.dtype == np.dtype(bool):
        return "boolean"
    if np.issubdtype(array.dtype, np.integer):
        return "discrete"
    if np.issubdtype(array.dtype, np.floating):
        return "continuous"
    if array.dtype.kind in {"U", "S"}:
        return "categorical"
    if array.dtype == object:
        non_missing = [
            item
            for item in array
            if item is not None and not (isinstance(item, float) and math.isnan(item))
        ]
        if non_missing:
            if all(isinstance(item, (bool, np.bool_)) for item in non_missing):
                return "boolean"
            if all(
                isinstance(item, (int, np.integer))
                and not isinstance(item, (bool, np.bool_))
                for item in non_missing
            ):
                return "discrete"
            if all(
                isinstance(item, numbers.Real)
                and not isinstance(item, (bool, np.bool_))
                for item in non_missing
            ):
                return "continuous"
        return "categorical"
    return "object"


def _auto_batch_count(n: int) -> int:
    if n <= 1:
        return max(1, n)
    count = int(round(math.sqrt(n)))
    return max(2, min(50, count, n))


def _batch_arrays(values: np.ndarray, n_batches: int) -> list[np.ndarray]:
    return [np.asarray(batch) for batch in np.array_split(values, n_batches)]


@dataclass(frozen=True)
class QuantileUncertainty:
    """Estimated quantile with its Monte Carlo uncertainty."""

    quantile: float
    label: str
    estimate: Any
    std_error: float | None
    ci_lower: float | None
    ci_upper: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "quantile": float(self.quantile),
            "label": self.label,
            "estimate": _as_python_scalar(self.estimate),
            "std_error": _json_float(self.std_error),
            "ci_lower": _json_float(self.ci_lower),
            "ci_upper": _json_float(self.ci_upper),
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)


@dataclass(frozen=True)
class ConvergenceDiagnostics:
    """Running-mean, batch-means and convergence diagnostics for a node."""

    method: str
    n_valid: int
    n_batches: int
    batch_size: int
    batch_means: tuple[float, ...]
    running_mean: tuple[float, ...]
    mean_std_error: float | None
    ci_half_width: float | None
    relative_ci_half_width: float | None
    effective_sample_size: float | None
    converged: bool | None
    tolerance: float
    split_half_difference: float | None = None
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "n_valid": self.n_valid,
            "n_batches": self.n_batches,
            "batch_size": self.batch_size,
            "batch_means": [_json_float(item) for item in self.batch_means],
            "running_mean": [_json_float(item) for item in self.running_mean],
            "mean_std_error": _json_float(self.mean_std_error),
            "ci_half_width": _json_float(self.ci_half_width),
            "relative_ci_half_width": _json_float(self.relative_ci_half_width),
            "effective_sample_size": _json_float(self.effective_sample_size),
            "ess": _json_float(self.effective_sample_size),
            "converged": self.converged,
            "tolerance": float(self.tolerance),
            "split_half_difference": _json_float(self.split_half_difference),
            "warnings": list(self.warnings),
        }

    def __getitem__(self, key: str) -> Any:
        return self.to_dict()[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.to_dict().get(key, default)


@dataclass(frozen=True)
class NodeSummary:
    """Summary statistics and diagnostics for one simulation node."""

    name: str
    node_type: str | None
    kind: str
    count: int
    valid_count: int
    missing_count: int
    mean: float | None
    std: float | None
    min: Any
    max: Any
    median: Any
    percentiles: Mapping[str, Any]
    skewness: float | None
    kurtosis: float | None
    mean_std_error: float | None
    mean_ci_lower: float | None
    mean_ci_upper: float | None
    effective_sample_size: float | None
    quantile_uncertainty: Mapping[str, QuantileUncertainty]
    convergence: ConvergenceDiagnostics
    counts: Mapping[str, int] | None = None
    warnings: tuple[str, ...] = ()

    @property
    def std_error(self) -> float | None:
        """Alias for :attr:`mean_std_error`."""
        return self.mean_std_error

    @property
    def ci_lower(self) -> float | None:
        """Alias for :attr:`mean_ci_lower`."""
        return self.mean_ci_lower

    @property
    def ci_upper(self) -> float | None:
        """Alias for :attr:`mean_ci_upper`."""
        return self.mean_ci_upper

    @property
    def ess(self) -> float | None:
        """Alias for :attr:`effective_sample_size`."""
        return self.effective_sample_size

    @property
    def converged(self) -> bool | None:
        """Whether convergence diagnostics consider the run sufficient."""
        return self.convergence.converged

    @property
    def n_valid(self) -> int:
        """Alias for :attr:`valid_count`."""
        return self.valid_count

    @property
    def quantiles_labels(self) -> tuple[str, ...]:
        """Labels of the configured percentile columns."""
        return tuple(self.percentiles.keys())

    @property
    def running_mean(self) -> tuple[float, ...]:
        """Running mean history from convergence diagnostics."""
        return self.convergence.running_mean

    @property
    def batch_means(self) -> tuple[float, ...]:
        """Batch means from convergence diagnostics."""
        return self.convergence.batch_means

    @property
    def n_batches(self) -> int:
        """Number of batches used for diagnostics."""
        return self.convergence.n_batches

    @property
    def batch_size(self) -> int:
        """Approximate batch size used for diagnostics."""
        return self.convergence.batch_size

    @property
    def relative_ci_half_width(self) -> float | None:
        """Mean CI half-width relative to node scale."""
        return self.convergence.relative_ci_half_width

    @property
    def median_std_error(self) -> float | None:
        item = self.quantile_uncertainty.get("p50")
        return item.std_error if item is not None else None

    @property
    def median_ci_lower(self) -> float | None:
        item = self.quantile_uncertainty.get("p50")
        return item.ci_lower if item is not None else None

    @property
    def median_ci_upper(self) -> float | None:
        item = self.quantile_uncertainty.get("p50")
        return item.ci_upper if item is not None else None

    @property
    def quantile_std_error(self) -> dict[str, float | None]:
        return {
            label: item.std_error for label, item in self.quantile_uncertainty.items()
        }

    @property
    def quantile_ci_lower(self) -> dict[str, float | None]:
        return {
            label: item.ci_lower for label, item in self.quantile_uncertainty.items()
        }

    @property
    def quantile_ci_upper(self) -> dict[str, float | None]:
        return {
            label: item.ci_upper for label, item in self.quantile_uncertainty.items()
        }

    def quantile(self, q: float) -> Any:
        """Return the estimated quantile for ``q`` in ``[0, 1]``."""
        value = float(q)
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise InvalidParameterError("Quantile q must be between 0 and 1.")
        label = _quantile_label(value)
        if label in self.percentiles:
            return self.percentiles[label]
        item = self.quantile_uncertainty.get(label)
        if item is not None:
            return item.estimate
        raise KeyError(f"Quantile {q!r} was not requested in this summary.")

    percentile = quantile

    def to_dict(self) -> dict[str, Any]:
        quantile_dict = {
            label: item.to_dict() for label, item in self.quantile_uncertainty.items()
        }
        result = {
            "node": self.name,
            "node_type": self.node_type,
            "kind": self.kind,
            "count": self.count,
            "valid_count": self.valid_count,
            "non_missing_count": self.valid_count,
            "n_valid": self.valid_count,
            "missing_count": self.missing_count,
            "mean": _json_float(self.mean),
            "std": _json_float(self.std),
            "min": _as_python_scalar(self.min),
            "max": _as_python_scalar(self.max),
            "median": _as_python_scalar(self.median),
            "percentiles": {
                label: _as_python_scalar(value)
                for label, value in self.percentiles.items()
            },
            "skewness": _json_float(self.skewness),
            "kurtosis": _json_float(self.kurtosis),
            "mean_std_error": _json_float(self.mean_std_error),
            "std_error": _json_float(self.mean_std_error),
            "mean_ci_lower": _json_float(self.mean_ci_lower),
            "mean_ci_upper": _json_float(self.mean_ci_upper),
            "ci_lower": _json_float(self.mean_ci_lower),
            "ci_upper": _json_float(self.mean_ci_upper),
            "effective_sample_size": _json_float(self.effective_sample_size),
            "ess": _json_float(self.effective_sample_size),
            "quantile_uncertainty": quantile_dict,
            "quantile_std_error": {
                label: _json_float(item.std_error)
                for label, item in self.quantile_uncertainty.items()
            },
            "quantile_ci_lower": {
                label: _json_float(item.ci_lower)
                for label, item in self.quantile_uncertainty.items()
            },
            "quantile_ci_upper": {
                label: _json_float(item.ci_upper)
                for label, item in self.quantile_uncertainty.items()
            },
            "median_std_error": _json_float(self.median_std_error),
            "median_ci_lower": _json_float(self.median_ci_lower),
            "median_ci_upper": _json_float(self.median_ci_upper),
            "converged": self.convergence.converged,
            "n_batches": self.convergence.n_batches,
            "batch_size": self.convergence.batch_size,
            "batch_means": [_json_float(item) for item in self.convergence.batch_means],
            "running_mean": [
                _json_float(item) for item in self.convergence.running_mean
            ],
            "relative_ci_half_width": _json_float(
                self.convergence.relative_ci_half_width
            ),
            "convergence": self.convergence.to_dict(),
            "counts": dict(self.counts) if self.counts is not None else None,
            "warnings": list(self.warnings),
        }
        return result

    def row(self, percentile_labels: Sequence[str]) -> dict[str, Any]:
        row: dict[str, Any] = {
            "node": self.name,
            "node_type": self.node_type,
            "kind": self.kind,
            "count": self.count,
            "valid_count": self.valid_count,
            "n_valid": self.valid_count,
            "missing_count": self.missing_count,
            "mean": _json_float(self.mean),
            "std": _json_float(self.std),
            "min": _as_python_scalar(self.min),
            "max": _as_python_scalar(self.max),
            "median": _as_python_scalar(self.median),
            "skewness": _json_float(self.skewness),
            "kurtosis": _json_float(self.kurtosis),
            "mean_std_error": _json_float(self.mean_std_error),
            "std_error": _json_float(self.mean_std_error),
            "mean_ci_lower": _json_float(self.mean_ci_lower),
            "mean_ci_upper": _json_float(self.mean_ci_upper),
            "ci_lower": _json_float(self.mean_ci_lower),
            "ci_upper": _json_float(self.mean_ci_upper),
            "effective_sample_size": _json_float(self.effective_sample_size),
            "ess": _json_float(self.effective_sample_size),
            "converged": self.convergence.converged,
            "convergence_tolerance": float(self.convergence.tolerance),
        }
        for label in percentile_labels:
            row[label] = _as_python_scalar(self.percentiles.get(label))
        for label, item in self.quantile_uncertainty.items():
            row[f"{label}_std_error"] = _json_float(item.std_error)
            row[f"{label}_ci_lower"] = _json_float(item.ci_lower)
            row[f"{label}_ci_upper"] = _json_float(item.ci_upper)
        row["median_std_error"] = _json_float(self.median_std_error)
        row["median_ci_lower"] = _json_float(self.median_ci_lower)
        row["median_ci_upper"] = _json_float(self.median_ci_upper)
        return row

    def __getitem__(self, key: str) -> Any:
        data = self.to_dict()
        if key in data:
            return data[key]
        raise KeyError(key)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and key in self.to_dict()

    def get(self, key: str, default: Any = None) -> Any:
        try:
            return self[key]
        except KeyError:
            return default

    def keys(self):
        return self.to_dict().keys()

    def items(self):
        return self.to_dict().items()


class SummaryResult(Mapping[str, NodeSummary]):
    """Structured collection of :class:`NodeSummary` objects."""

    def __init__(
        self,
        nodes: Sequence[str],
        summaries: Mapping[str, NodeSummary],
        *,
        config: Mapping[str, Any] | None = None,
    ) -> None:
        self._nodes = tuple(nodes)
        self._summaries = dict(summaries)
        self.config = dict(config or {})

    @property
    def nodes(self) -> tuple[str, ...]:
        """Node names in the order included in this summary."""
        return self._nodes

    @property
    def summaries(self) -> Mapping[str, NodeSummary]:
        """Read-only mapping of node names to :class:`NodeSummary`."""
        return dict(self._summaries)

    @property
    def diagnostics(self) -> dict[str, ConvergenceDiagnostics]:
        """Mapping of node names to convergence diagnostics."""
        return {name: self._summaries[name].convergence for name in self._nodes}

    @property
    def convergence(self) -> dict[str, ConvergenceDiagnostics]:
        """Alias for :attr:`diagnostics`."""
        return self.diagnostics

    def __getitem__(self, key: str) -> NodeSummary:
        return self._summaries[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._nodes)

    def __len__(self) -> int:
        return len(self._nodes)

    def to_dataframe(self) -> pd.DataFrame:
        """Return the summary table as a pandas DataFrame indexed by node."""
        percentile_labels = sorted(
            {
                label
                for summary in self._summaries.values()
                for label in summary.quantiles_labels
            }
        )
        rows = [self._summaries[name].row(percentile_labels) for name in self._nodes]
        if not rows:
            return pd.DataFrame(columns=["node", "mean", "std"])
        frame = pd.DataFrame(rows)
        return frame.set_index("node", drop=False)

    def to_df(self) -> pd.DataFrame:
        """Alias for :meth:`to_dataframe`."""
        return self.to_dataframe()

    def to_frame(self) -> pd.DataFrame:
        """Alias for :meth:`to_dataframe`."""
        return self.to_dataframe()

    @property
    def dataframe(self) -> pd.DataFrame:
        """DataFrame view of the summary table."""
        return self.to_dataframe()

    table = dataframe

    def to_dict(self, *, orient: str | None = None) -> dict[str, Any]:
        """Serialize the summary to a JSON-friendly dictionary."""
        if orient is not None:
            return self.to_dataframe().to_dict(orient=orient)
        return {name: self._summaries[name].to_dict() for name in self._nodes}

    def to_json(self, *, orient: str | None = None, **kwargs: Any) -> str:
        """Serialize the summary to JSON."""
        if orient is not None:
            return self.to_dataframe().to_json(orient=orient, **kwargs)
        return json.dumps(self.to_dict(), **kwargs)

    def to_records(self) -> list[dict[str, Any]]:
        """Return summary rows as a list of dictionaries."""
        return [self._summaries[name].to_dict() for name in self._nodes]

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        frame = self.to_dataframe()
        if hasattr(frame, name):
            return getattr(frame, name)
        raise AttributeError(name)

    def __repr__(self) -> str:
        return f"SummaryResult(nodes={list(self._nodes)!r})"


def _node_type_for(result: Any, name: str) -> str | None:
    metadata = getattr(result, "node_metadata", None)
    if isinstance(metadata, Mapping):
        entry = metadata.get(name)
        if isinstance(entry, Mapping):
            value = entry.get("node_type")
            if isinstance(value, str):
                return value
    return None


def _critical_value(confidence_level: float, degrees_of_freedom: int) -> float:
    alpha = 1.0 - confidence_level
    if degrees_of_freedom > 0:
        return float(scipy_stats.t.ppf(1.0 - alpha / 2.0, degrees_of_freedom))
    return float(scipy_stats.norm.ppf(1.0 - alpha / 2.0))


def _bootstrap_seed(seed: Any, name: str) -> Any:
    from .rng import node_rng  # local import to avoid module cycle

    effective_seed = 0 if seed is None else seed
    return node_rng(effective_seed, f"__summary__:{name}")


def _validate_common_options(
    method: str,
    n_batches: int | None,
    n_bootstrap: int,
    seed: Any,
    convergence_tolerance: float,
) -> tuple[int, int]:
    if method not in {"batch_means", "bootstrap"}:
        raise InvalidParameterError("method must be 'batch_means' or 'bootstrap'.")
    if (
        isinstance(n_bootstrap, bool)
        or not isinstance(n_bootstrap, numbers.Integral)
        or int(n_bootstrap) < 1
    ):
        raise InvalidParameterError("n_bootstrap must be a positive integer.")
    if seed is not None and (
        isinstance(seed, bool)
        or not isinstance(seed, (numbers.Integral, str, bytes, np.random.SeedSequence))
    ):
        raise InvalidParameterError(
            "seed must be an integer, string, bytes, SeedSequence or None."
        )
    if (
        isinstance(convergence_tolerance, bool)
        or not isinstance(convergence_tolerance, numbers.Real)
        or not math.isfinite(float(convergence_tolerance))
        or float(convergence_tolerance) < 0.0
    ):
        raise InvalidParameterError(
            "convergence_tolerance must be a non-negative finite number."
        )
    if n_batches is not None:
        if (
            isinstance(n_batches, bool)
            or not isinstance(n_batches, numbers.Integral)
            or int(n_batches) < 2
        ):
            raise InvalidParameterError("n_batches must be an integer >= 2 or None.")
        return int(n_batches), int(n_bootstrap)
    return 0, int(n_bootstrap)


def _categorical_counts(array: np.ndarray) -> dict[str, int] | None:
    try:
        values, counts = np.unique(array, return_counts=True)
    except TypeError:
        return None
    return {
        str(_as_python_scalar(value)): int(count)
        for value, count in zip(values, counts, strict=True)
    }


def _summarize_node(
    name: str,
    raw_values: Any,
    *,
    node_type: str | None,
    percentiles: tuple[float, ...],
    confidence_level: float,
    method: str,
    n_batches: int | None,
    n_bootstrap: int,
    seed: Any,
    convergence_tolerance: float,
) -> NodeSummary:
    if isinstance(raw_values, np.ndarray):
        array = raw_values
    else:
        array = np.asarray(raw_values)
    if array.ndim == 0:
        array = array.reshape(1)
    elif array.ndim != 1:
        array = array.reshape(-1)
    count = int(array.size)
    kind = _infer_kind(array)
    warnings: list[str] = []

    if kind in {"categorical", "object"}:
        missing_mask = np.array(
            [
                item is None
                or (
                    isinstance(item, (float, np.floating))
                    and not math.isfinite(float(item))
                )
                for item in array
            ],
            dtype=bool,
        )
        valid_array = array[~missing_mask]
        valid_count = int(valid_array.size)
        missing_count = count - valid_count
        counts = _categorical_counts(valid_array)
        warnings.append(
            "Non-numeric node: numeric statistics are omitted; only valid "
            "counts and category frequencies are reported."
        )
        if missing_count:
            warnings.append(
                f"Excluded {missing_count} missing/non-finite observation(s)."
            )
        convergence = ConvergenceDiagnostics(
            method=method,
            n_valid=valid_count,
            n_batches=0,
            batch_size=0,
            batch_means=(),
            running_mean=(),
            mean_std_error=None,
            ci_half_width=None,
            relative_ci_half_width=None,
            effective_sample_size=None,
            converged=None,
            tolerance=float(convergence_tolerance),
            warnings=(),
        )
        return NodeSummary(
            name=name,
            node_type=node_type,
            kind=kind,
            count=count,
            valid_count=valid_count,
            missing_count=missing_count,
            mean=None,
            std=None,
            min=None,
            max=None,
            median=None,
            percentiles={},
            skewness=None,
            kurtosis=None,
            mean_std_error=None,
            mean_ci_lower=None,
            mean_ci_upper=None,
            effective_sample_size=None,
            quantile_uncertainty={},
            convergence=convergence,
            counts=counts,
            warnings=tuple(warnings),
        )

    if kind == "boolean":
        numeric_array = array.astype(float)
        valid_values = numeric_array
    else:
        valid_mask = np.isfinite(array.astype(float))
        valid_values = array[valid_mask].astype(float)
    valid_count = int(valid_values.size)
    missing_count = count - valid_count
    if missing_count:
        warnings.append(f"Excluded {missing_count} missing/non-finite observation(s).")
    if kind == "boolean":
        warnings.append(
            "Boolean node: mean is the proportion of True values; "
            "skewness and kurtosis are omitted."
        )

    def _cast_estimate(value: Any) -> Any:
        if value is None or not math.isfinite(float(value)):
            return None
        if kind == "boolean":
            return bool(float(value) >= 0.5)
        if kind == "discrete":
            return float(value)
        return float(value)

    if valid_count == 0:
        warnings.append("No valid numeric observations.")
        convergence = ConvergenceDiagnostics(
            method=method,
            n_valid=0,
            n_batches=0,
            batch_size=0,
            batch_means=(),
            running_mean=(),
            mean_std_error=None,
            ci_half_width=None,
            relative_ci_half_width=None,
            effective_sample_size=None,
            converged=False,
            tolerance=float(convergence_tolerance),
            warnings=("No valid numeric observations.",),
        )
        return NodeSummary(
            name=name,
            node_type=node_type,
            kind=kind,
            count=count,
            valid_count=0,
            missing_count=count,
            mean=None,
            std=None,
            min=None,
            max=None,
            median=None,
            percentiles={},
            skewness=None,
            kurtosis=None,
            mean_std_error=None,
            mean_ci_lower=None,
            mean_ci_upper=None,
            effective_sample_size=None,
            quantile_uncertainty={},
            convergence=convergence,
            counts=_categorical_counts(array) if kind == "boolean" else None,
            warnings=tuple(warnings),
        )

    values = valid_values
    mean = float(np.mean(values))
    std = float(np.std(values, ddof=1)) if valid_count > 1 else None
    if valid_count == 1:
        min_value = max_value = values[0]
        median = values[0]
        percentile_values = {q: float(values[0]) for q in percentiles}
        skewness = None
        kurtosis = None
    else:
        min_value = float(np.min(values))
        max_value = float(np.max(values))
        median = float(np.quantile(values, 0.5))
        percentile_values = {q: float(np.quantile(values, q)) for q in percentiles}
        if std is not None and std > 0.0:
            with _warnings.catch_warnings():
                _warnings.simplefilter("ignore", RuntimeWarning)
                skewness = float(scipy_stats.skew(values)) if valid_count >= 3 else None
                kurtosis = (
                    float(scipy_stats.kurtosis(values)) if valid_count >= 4 else None
                )
        else:
            skewness = None
            kurtosis = None
        if skewness is not None and not math.isfinite(skewness):
            skewness = None
        if kurtosis is not None and not math.isfinite(kurtosis):
            kurtosis = None
        if kind == "boolean":
            skewness = None
            kurtosis = None
    if kind == "discrete":
        min_value = (
            int(round(float(min_value))) if math.isfinite(float(min_value)) else None
        )
        max_value = (
            int(round(float(max_value))) if math.isfinite(float(max_value)) else None
        )
    else:
        min_value = float(min_value)
        max_value = float(max_value)

    median_out = _cast_estimate(median)
    percentiles_out = {
        _quantile_label(q): _cast_estimate(percentile_values[q]) for q in percentiles
    }
    all_quantiles = sorted(set(percentiles) | {0.5})
    quantile_labels = {q: _quantile_label(q) for q in all_quantiles}

    selected_batches = n_batches
    if selected_batches is None:
        selected_batches = _auto_batch_count(valid_count)
    elif valid_count < 2 or selected_batches > valid_count:
        raise InvalidParameterError(
            f"n_batches must be between 2 and the valid observation count "
            f"({valid_count}) for node {name!r}."
        )
    batches = (
        _batch_arrays(values, selected_batches)
        if selected_batches >= 1 and valid_count >= selected_batches
        else []
    )

    # Batch diagnostics (always computed for convergence/ESS).
    batch_means = [float(np.mean(batch)) for batch in batches]
    n_batches_effective = len(batch_means)
    if n_batches_effective >= 2:
        batch_means_array = np.asarray(batch_means, dtype=float)
        batch_se = float(
            np.std(batch_means_array, ddof=1) / math.sqrt(n_batches_effective)
        )
        batch_batch_size = int(valid_count // n_batches_effective)
        batch_ci_half_width = (
            _critical_value(confidence_level, n_batches_effective - 1) * batch_se
        )
    else:
        batch_se = None
        batch_batch_size = int(valid_count)
        batch_ci_half_width = None

    # Per-quantile batch estimates/uncertainties.
    batch_quantile_estimates: dict[str, np.ndarray] = {}
    if n_batches_effective >= 2:
        for label in quantile_labels.values():
            # Resolve q from label by mapping above.
            q = next(
                q for q, candidate in quantile_labels.items() if candidate == label
            )
            batch_quantile_estimates[label] = np.asarray(
                [np.quantile(batch, q) for batch in batches],
                dtype=float,
            )

    bootstrap_means: np.ndarray | None = None
    bootstrap_quantiles: dict[str, np.ndarray] | None = None
    if method == "bootstrap" and valid_count > 0:
        rng = _bootstrap_seed(seed, name)
        bootstrap_means = np.empty(n_bootstrap, dtype=float)
        bootstrap_quantiles = {
            label: np.empty(n_bootstrap, dtype=float)
            for label in quantile_labels.values()
        }
        for index in range(n_bootstrap):
            sample = rng.choice(values, size=valid_count, replace=True)
            bootstrap_means[index] = float(np.mean(sample))
            sorted_sample = np.sort(sample)
            for q, label in quantile_labels.items():
                bootstrap_quantiles[label][index] = float(np.quantile(sorted_sample, q))

    if method == "bootstrap" and bootstrap_means is not None:
        mean_std_error = (
            float(np.std(bootstrap_means, ddof=1)) if n_bootstrap > 1 else None
        )
        if mean_std_error is not None and math.isfinite(mean_std_error):
            alpha = 1.0 - confidence_level
            mean_ci_lower = float(np.quantile(bootstrap_means, alpha / 2.0))
            mean_ci_upper = float(np.quantile(bootstrap_means, 1.0 - alpha / 2.0))
        else:
            mean_ci_lower = mean_ci_upper = None
    else:
        mean_std_error = batch_se
        if mean_std_error is not None and batch_ci_half_width is not None:
            mean_ci_lower = mean - batch_ci_half_width
            mean_ci_upper = mean + batch_ci_half_width
        else:
            mean_ci_lower = mean_ci_upper = None

    if kind == "boolean":
        if mean_ci_lower is not None:
            mean_ci_lower = float(np.clip(mean_ci_lower, 0.0, 1.0))
        if mean_ci_upper is not None:
            mean_ci_upper = float(np.clip(mean_ci_upper, 0.0, 1.0))

    # Effective sample size from batch-means variance inflation.
    sample_variance = float(np.var(values, ddof=1)) if valid_count > 1 else 0.0
    if batch_se is not None and batch_se > 0.0 and sample_variance > 0.0:
        ess = float(sample_variance / (batch_se * batch_se))
        ess = max(0.0, min(float(valid_count), ess))
    elif valid_count > 0:
        ess = float(valid_count)
    else:
        ess = None

    quantile_uncertainty: dict[str, QuantileUncertainty] = {}
    for q, label in quantile_labels.items():
        estimate = float(np.quantile(values, q))
        if method == "bootstrap" and bootstrap_quantiles is not None:
            samples = bootstrap_quantiles[label]
            q_se = float(np.std(samples, ddof=1)) if samples.size > 1 else None
            if q_se is not None and math.isfinite(q_se):
                alpha = 1.0 - confidence_level
                q_lower = float(np.quantile(samples, alpha / 2.0))
                q_upper = float(np.quantile(samples, 1.0 - alpha / 2.0))
            else:
                q_lower = q_upper = None
        elif n_batches_effective >= 2 and label in batch_quantile_estimates:
            samples = batch_quantile_estimates[label]
            q_se = float(np.std(samples, ddof=1) / math.sqrt(n_batches_effective))
            critical = _critical_value(
                confidence_level,
                n_batches_effective - 1,
            )
            q_lower = estimate - critical * q_se
            q_upper = estimate + critical * q_se
        else:
            q_se = q_lower = q_upper = None
        if q_se is not None and not math.isfinite(q_se):
            q_se = None
        if q_lower is not None and not math.isfinite(q_lower):
            q_lower = None
        if q_upper is not None and not math.isfinite(q_upper):
            q_upper = None
        if q_lower is not None and q_upper is not None:
            lower_bound = float(np.min(values))
            upper_bound = float(np.max(values))
            if kind == "boolean":
                lower_bound, upper_bound = 0.0, 1.0
            q_lower = float(np.clip(q_lower, lower_bound, upper_bound))
            q_upper = float(np.clip(q_upper, lower_bound, upper_bound))
        quantile_uncertainty[label] = QuantileUncertainty(
            quantile=float(q),
            label=label,
            estimate=_cast_estimate(estimate),
            std_error=q_se,
            ci_lower=q_lower,
            ci_upper=q_upper,
        )

    running_mean = np.cumsum(values) / np.arange(1, valid_count + 1)
    if valid_count >= 2:
        midpoint = valid_count // 2
        split_half_difference = abs(
            float(np.mean(values[:midpoint])) - float(np.mean(values[midpoint:]))
        )
    else:
        split_half_difference = None

    if kind == "discrete":
        min_out = int(min_value) if min_value is not None else None
        max_out = int(max_value) if max_value is not None else None
    elif kind == "boolean":
        min_out = bool(values.min() >= 0.5) if valid_count else None
        max_out = bool(values.max() >= 0.5) if valid_count else None
    else:
        min_out = _json_float(min_value)
        max_out = _json_float(max_value)

    ci_half_width = None
    if mean_ci_lower is not None and mean_ci_upper is not None:
        ci_half_width = 0.5 * (mean_ci_upper - mean_ci_lower)
    if std is not None and float(std) > 0.0:
        standard_deviation_scale = float(std)
    else:
        standard_deviation_scale = max(abs(mean), 1e-12)
    relative_ci_half_width = (
        ci_half_width / standard_deviation_scale if ci_half_width is not None else None
    )
    diagnostic_warnings: list[str] = []
    if valid_count < 2:
        diagnostic_warnings.append(
            "Fewer than two valid observations; standard errors and "
            "confidence intervals are unavailable."
        )
    converged = (
        ci_half_width is not None
        and valid_count >= 2
        and relative_ci_half_width is not None
        and relative_ci_half_width <= convergence_tolerance
    )
    if ci_half_width is not None and not converged:
        diagnostic_warnings.append(
            "Mean confidence interval half-width relative to scale is "
            f"{relative_ci_half_width:.4g}, exceeding convergence tolerance "
            f"{convergence_tolerance:.4g}; increase nsim or loosen "
            "convergence_tolerance."
        )
    if missing_count:
        diagnostic_warnings.extend(warnings[:1])
    if kind == "boolean":
        diagnostic_warnings.append(
            "Boolean node: uncertainty applies to the True proportion; "
            "skewness and kurtosis are omitted."
        )
    convergence = ConvergenceDiagnostics(
        method=method,
        n_valid=valid_count,
        n_batches=n_batches_effective,
        batch_size=batch_batch_size,
        batch_means=tuple(batch_means),
        running_mean=tuple(float(item) for item in running_mean),
        mean_std_error=mean_std_error,
        ci_half_width=ci_half_width,
        relative_ci_half_width=relative_ci_half_width,
        effective_sample_size=ess,
        converged=bool(converged),
        tolerance=float(convergence_tolerance),
        split_half_difference=split_half_difference,
        warnings=tuple(diagnostic_warnings),
    )
    all_warnings = list(warnings)
    for warning in diagnostic_warnings:
        if warning not in all_warnings:
            all_warnings.append(warning)
    if kind == "boolean":
        counts = _categorical_counts(array)
    else:
        counts = None
    return NodeSummary(
        name=name,
        node_type=node_type,
        kind=kind,
        count=count,
        valid_count=valid_count,
        missing_count=missing_count,
        mean=mean,
        std=std,
        min=min_out,
        max=max_out,
        median=median_out,
        percentiles=percentiles_out,
        skewness=skewness,
        kurtosis=kurtosis,
        mean_std_error=_json_float(mean_std_error),
        mean_ci_lower=_json_float(mean_ci_lower),
        mean_ci_upper=_json_float(mean_ci_upper),
        effective_sample_size=_json_float(ess),
        quantile_uncertainty=quantile_uncertainty,
        convergence=convergence,
        counts=counts,
        warnings=tuple(all_warnings),
    )


def summarize_result(
    result: Any,
    nodes: str | Sequence[str] | None = None,
    *,
    percentiles: Sequence[float] | float | None = None,
    confidence_level: float = 0.95,
    method: str = "batch_means",
    n_batches: int | None = None,
    n_bootstrap: int = 500,
    seed: Any = None,
    convergence_tolerance: float = _DEFAULT_CONVERGENCE_TOLERANCE,
) -> SummaryResult:
    """Compute summary statistics, uncertainty and convergence diagnostics.

    Parameters
    ----------
    result : SimulationResult
        Simulation result to summarize.
    nodes : str or sequence of str, optional
        Nodes to include. Defaults to output nodes when present, otherwise all
        nodes in the result.
    percentiles : sequence of float or float, optional
        Quantiles to report (fractions in ``[0, 1]`` or percentages in
        ``[0, 100]``). Defaults to 5th, 25th, 50th, 75th and 95th percentiles.
    confidence_level : float, default 0.95
        Confidence level for mean and quantile intervals.
    method : {"batch_means", "bootstrap"}, default "batch_means"
        Monte Carlo uncertainty method.
    n_batches : int, optional
        Number of contiguous batches for batch-means diagnostics. Defaults to
        an automatic choice based on the sample size.
    n_bootstrap : int, default 500
        Number of bootstrap resamples when ``method="bootstrap"``.
    seed : int, str, bytes or SeedSequence, optional
        Seed for deterministic bootstrap resampling.
    convergence_tolerance : float, default 0.10
        Maximum allowed ratio of mean CI half-width to the node standard
        deviation (falling back to ``|mean|`` when the standard deviation is
        zero) for a run to be marked converged.
    """
    if not hasattr(result, "_values"):
        raise InvalidParameterError(
            "summarize_result expects a SimulationResult-like object with _values."
        )
    normalized_percentiles = _normalize_percentiles(percentiles)
    confidence_level = _normalize_confidence_level(confidence_level)
    _, n_bootstrap = _validate_common_options(
        method,
        n_batches,
        n_bootstrap,
        seed,
        convergence_tolerance,
    )
    available = tuple(result._values.keys())
    if nodes is None:
        output_names = tuple(getattr(result, "output_names", ()) or ())
        selected = output_names if output_names else available
    elif isinstance(nodes, str):
        selected = (nodes,)
    elif isinstance(nodes, Sequence) and not isinstance(nodes, (bytes, bytearray)):
        selected = tuple(nodes)
    else:
        raise InvalidParameterError(
            "nodes must be a node name, a sequence of node names or None."
        )
    for name in selected:
        if not isinstance(name, str) or name not in result._values:
            raise KeyError(
                f"Unknown node {name!r}; available nodes: {', '.join(available)}."
            )
    deduplicated: list[str] = []
    for name in selected:
        if name not in deduplicated:
            deduplicated.append(name)
    summaries: dict[str, NodeSummary] = {}
    for name in deduplicated:
        summaries[name] = _summarize_node(
            name,
            result._values[name],
            node_type=_node_type_for(result, name),
            percentiles=normalized_percentiles,
            confidence_level=confidence_level,
            method=method,
            n_batches=n_batches,
            n_bootstrap=n_bootstrap,
            seed=seed,
            convergence_tolerance=float(convergence_tolerance),
        )
    config = {
        "percentiles": list(normalized_percentiles),
        "confidence_level": confidence_level,
        "method": method,
        "n_batches": n_batches,
        "n_bootstrap": n_bootstrap,
        "seed": seed if isinstance(seed, (int, str)) else None,
        "convergence_tolerance": float(convergence_tolerance),
    }
    return SummaryResult(
        deduplicated,
        summaries,
        config=config,
    )


_SENSITIVITY_FORWARDED_NAMES = {
    "FactorSensitivity",
    "SensitivityResult",
    "TornadoResult",
    "TornadoRow",
    "sensitivity_analysis",
    "tornado_data",
}


def __getattr__(name: str) -> Any:
    if name in _SENSITIVITY_FORWARDED_NAMES:
        from . import sensitivity as _sensitivity

        return getattr(_sensitivity, name)
    raise AttributeError(name)
