"""Local sensitivity analysis and tornado-chart-ready data.

The sensitivity APIs are exposed on
:meth:`skrisk.results.SimulationResult.sensitivity` and
:meth:`skrisk.results.SimulationResult.tornado_data`.

Conventions
-----------
- Candidate factors are model ancestors of the selected output, classified as
  ``input`` (deterministic input node), ``random`` (distribution node), or
  ``intermediate`` (operation/formula node). By default only primitive
  input/random factors with varying numeric values are analyzed; pass
  ``include_intermediate=True`` or an explicit ``factors`` list to include
  intermediate nodes.
- Pairwise finite observations are used for Spearman/Pearson correlations and
  conditional statistics. Standardized regression coefficients (SRC) and
  regression variance contributions use listwise complete observations across
  all analyzed numeric factors.
- SRCs come from ordinary least squares on standardized output/factor samples.
  Contribution to variance is ``SRC_j * corr(X_j, Y)`` (covariance
  decomposition, summing to the regression R² for independent or registered
  factors). ``normalized_contribution`` divides by R² when possible.
- Conditional variance contribution is the empirical correlation ratio
  ``Var(E[Y | bin(X)]) / Var(Y)`` using quantile bins (or unique categories
  for low-cardinality discrete/boolean factors).
- Tornado data reports low/high input quantiles (default 10th/90th
  percentiles), conditional mean output on each tail group, signed swing
  ``high - low``, absolute swing and rank sorted by absolute swing descending.
  Tornado data contain no plotting code and are deterministic for fixed
  simulation results.
"""

from __future__ import annotations

import json
import math
import numbers
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats as scipy_stats

from .analytics import (
    _infer_kind,
    _json_float,
)
from .exceptions import InvalidParameterError


def _model_metadata(result: Any) -> dict[str, Any]:
    metadata = getattr(result, "metadata", None)
    return dict(metadata) if isinstance(metadata, Mapping) else {}


def _node_metadata_entry(result: Any, name: str) -> dict[str, Any]:
    metadata = getattr(result, "node_metadata", None)
    if isinstance(metadata, Mapping):
        entry = metadata.get(name)
        if isinstance(entry, Mapping):
            return dict(entry)
    return {}


def _resolve_node_label(name: str, labels: Any) -> str:
    if isinstance(labels, Mapping):
        value = labels.get(name)
        if value is not None:
            return str(value)
    return name


def _resolve_node_unit(result: Any, name: str, units: Any) -> str | None:
    if isinstance(units, Mapping) and name in units and units[name] is not None:
        return str(units[name])
    model_metadata = _model_metadata(result)
    model_units = model_metadata.get("units")
    if isinstance(model_units, Mapping) and name in model_units:
        if model_units[name] is not None:
            return str(model_units[name])
    entry = _node_metadata_entry(result, name)
    for key in ("unit", "units"):
        if entry.get(key) is not None:
            return str(entry[key])
    if isinstance(model_metadata.get("unit"), str):
        return str(model_metadata["unit"])
    return None


def _extract_numeric_values(
    raw_values: Any,
    *,
    context: str = "node",
) -> tuple[np.ndarray, str, int, int]:
    if isinstance(raw_values, np.ndarray):
        array = raw_values
    else:
        array = np.asarray(raw_values)
    if array.ndim == 0:
        array = array.reshape(1)
    elif array.ndim != 1:
        array = array.reshape(-1)
    kind = _infer_kind(array)
    total = int(array.size)
    if kind in {"categorical", "object"}:
        raise InvalidParameterError(
            f"Sensitivity analysis requires numeric or boolean observations for {context}."
        )
    if kind == "boolean":
        values = array.astype(float)
        missing = 0
    else:
        try:
            numeric = array.astype(float)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"Sensitivity analysis requires numeric observations for {context}: {exc}"
            ) from exc
        finite_mask = np.isfinite(numeric)
        missing = int(total - np.sum(finite_mask))
        values = numeric.copy()
        values[~finite_mask] = np.nan
    if int(np.sum(np.isfinite(values))) == 0:
        raise InvalidParameterError(
            f"No finite numeric observations available for {context}."
        )
    return values, kind, total, missing


__all__ = [
    "FactorSensitivity",
    "SensitivityResult",
    "TornadoResult",
    "TornadoRow",
    "sensitivity_analysis",
    "tornado_data",
]

DEFAULT_LOW_QUANTILE = 0.10
DEFAULT_HIGH_QUANTILE = 0.90
DEFAULT_CONDITIONAL_BINS = 5


def _validate_quantile_value(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise InvalidParameterError(f"{name} must be a real number.")
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise InvalidParameterError(f"{name} must be finite and non-negative.")
    if number <= 1.0:
        normalized = number
    elif number < 100.0:
        normalized = number / 100.0
    else:
        raise InvalidParameterError(
            f"{name} must be a fraction in [0, 1] or percentage in [0, 100)."
        )
    if not 0.0 <= normalized <= 1.0:
        raise InvalidParameterError(f"{name} must be between 0 and 1.")
    return normalized


def _normalize_quantile_pair(
    low_quantile: Any,
    high_quantile: Any,
    quantiles: Any,
) -> tuple[float, float]:
    if quantiles is not None:
        if isinstance(quantiles, (str, bytes)) or not isinstance(quantiles, Sequence):
            raise InvalidParameterError("quantiles must be a (low, high) pair.")
        if len(quantiles) != 2:
            raise InvalidParameterError("quantiles must contain exactly two values.")
        low_quantile, high_quantile = quantiles
    low = _validate_quantile_value(low_quantile, "low_quantile")
    high = _validate_quantile_value(high_quantile, "high_quantile")
    if low >= high:
        raise InvalidParameterError(
            "low_quantile must be strictly less than high_quantile."
        )
    return low, high


def _incoming_sources(entry: Mapping[str, Any]) -> tuple[str, ...]:
    incoming = entry.get("incoming_nodes")
    if isinstance(incoming, Mapping):
        return tuple(str(value) for value in incoming.values())
    if isinstance(incoming, str):
        return (incoming,)
    if isinstance(incoming, Sequence) and not isinstance(incoming, (str, bytes)):
        return tuple(str(value) for value in incoming)
    return ()


def _ancestor_nodes(result: Any, output: str) -> tuple[str, ...]:
    metadata = getattr(result, "node_metadata", None)
    if not isinstance(metadata, Mapping) or output not in metadata:
        return ()
    reachable: set[str] = set()
    stack = [output]
    while stack:
        current = stack.pop()
        entry = metadata.get(current)
        if not isinstance(entry, Mapping):
            continue
        for source in _incoming_sources(entry):
            if source in metadata and source not in reachable:
                reachable.add(source)
                stack.append(source)
    return tuple(name for name in metadata if name in reachable)


def _role_for(result: Any, name: str) -> str:
    entry = _node_metadata_entry(result, name)
    node_type = entry.get("node_type")
    if node_type == "input":
        return "input"
    if node_type == "distribution":
        return "random"
    if node_type == "operation":
        return "intermediate"
    if node_type == "output":
        return "output"
    return "unknown"


def _is_intermediate(result: Any, name: str) -> bool:
    return _role_for(result, name) == "intermediate"


def _validate_output(result: Any, output: str) -> None:
    if not isinstance(output, str) or output not in result._values:
        available = ", ".join(result._values)
        raise KeyError(f"Unknown output node {output!r}; available nodes: {available}.")


@dataclass
class _FactorData:
    name: str
    role: str
    node_type: str | None
    label: str
    unit: str | None
    description: str
    metadata: dict[str, Any]
    warnings: list[str]
    numeric: np.ndarray | None
    kind: str | None
    original_length: int
    missing_count: int


def _prepare_factors(
    result: Any,
    output: str,
    factors: str | Sequence[str] | None,
    *,
    include_intermediate: bool,
    labels: Mapping[str, str] | None,
    units: Mapping[str, str] | None,
) -> tuple[
    list[_FactorData],
    dict[str, str],
    list[str],
    dict[str, str | None],
    dict[str, str | None],
]:
    ancestors = _ancestor_nodes(result, output)
    all_roles = {name: _role_for(result, name) for name in ancestors}
    warnings: list[str] = []
    if factors is None:
        if ancestors:
            candidates = list(ancestors)
        else:
            candidates = [name for name in result._values if name != output]
            warnings.append(
                "Node metadata is unavailable or incomplete; considering all "
                "other result nodes as potential sensitivity factors."
            )
        selected: list[str] = []
        for name in candidates:
            role = all_roles.get(name, _role_for(result, name))
            if role in {"output"}:
                continue
            if role == "intermediate" and not include_intermediate:
                continue
            raw = result._values.get(name)
            if isinstance(raw, np.ndarray):
                array = raw
            else:
                array = np.asarray(raw)
            if array.ndim == 0:
                warnings.append(
                    f"Skipped scalar factor {name!r}; deterministic constants "
                    "have no Monte Carlo variation."
                )
                continue
            if array.size < 2:
                warnings.append(
                    f"Skipped factor {name!r} with fewer than two observations."
                )
                continue
            if _infer_kind(array) in {"categorical", "object"}:
                warnings.append(
                    f"Skipped non-numeric factor {name!r}; sensitivity metrics "
                    "require numeric or boolean observations."
                )
                continue
            selected.append(name)
    else:
        if isinstance(factors, str):
            raw_names = [factors]
        elif isinstance(factors, Sequence) and not isinstance(
            factors, (bytes, bytearray)
        ):
            raw_names = list(factors)
        else:
            raise InvalidParameterError(
                "factors must be a node name, a sequence of node names or None."
            )
        if not raw_names:
            raise InvalidParameterError("factors must contain at least one node name.")
        selected = []
        for name in raw_names:
            if not isinstance(name, str) or name not in result._values:
                raise KeyError(
                    f"Unknown sensitivity factor {name!r}; available nodes: "
                    f"{', '.join(result._values)}."
                )
            if name == output:
                raise InvalidParameterError(
                    "The output node cannot also be a sensitivity factor."
                )
            if name not in selected:
                selected.append(name)

    factor_data: list[_FactorData] = []
    for name in selected:
        entry = _node_metadata_entry(result, name)
        role = all_roles.get(name, _role_for(result, name))
        node_type = entry.get("node_type")
        node_type = node_type if isinstance(node_type, str) else None
        description = str(entry.get("description", "") or "")
        label = _resolve_node_label(name, labels)
        unit = _resolve_node_unit(result, name, units)
        factor_warnings: list[str] = []
        raw = result._values[name]
        array = raw if isinstance(raw, np.ndarray) else np.asarray(raw)
        if array.ndim == 0:
            array = array.reshape(1)
        elif array.ndim != 1:
            array = array.reshape(-1)
        original_length = int(array.size)
        kind = _infer_kind(array)
        numeric: np.ndarray | None
        missing_count = 0
        if kind in {"categorical", "object"}:
            factor_warnings.append(
                f"Factor {name!r} is non-numeric ({kind}); sensitivity metrics "
                "cannot be computed."
            )
            numeric = None
        else:
            if kind == "boolean":
                numeric = array.astype(float)
                factor_warnings.append(
                    f"Factor {name!r} is boolean; correlation and linear "
                    "sensitivity measures may be attenuated by ties."
                )
            else:
                try:
                    converted = array.astype(float)
                    finite = np.isfinite(converted)
                    missing_count = int(original_length - np.sum(finite))
                    numeric = converted.copy()
                    numeric[~finite] = np.nan
                    if missing_count:
                        factor_warnings.append(
                            f"Excluded {missing_count} missing/non-finite "
                            f"observation(s) for factor {name!r}."
                        )
                except (TypeError, ValueError) as exc:
                    factor_warnings.append(
                        f"Factor {name!r} is non-numeric; sensitivity metrics "
                        f"cannot be computed ({exc})."
                    )
                    numeric = None
            if kind == "discrete":
                factor_warnings.append(
                    f"Factor {name!r} is discrete; linear and rank association "
                    "measures may be affected by ties or non-monotonic categories."
                )
        if numeric is not None:
            finite_numeric = numeric[np.isfinite(numeric)]
            if finite_numeric.size < 2 or float(np.var(finite_numeric)) <= 1e-15:
                factor_warnings.append(
                    f"Factor {name!r} is constant across simulations; "
                    "sensitivity metrics are undefined."
                )
        factor_data.append(
            _FactorData(
                name=name,
                role=role,
                node_type=node_type,
                label=label,
                unit=unit,
                description=description,
                metadata=entry,
                warnings=factor_warnings,
                numeric=numeric,
                kind=kind,
                original_length=original_length,
                missing_count=missing_count,
            )
        )
    roles = {data.name: data.role for data in factor_data}
    input_nodes = tuple(name for name, role in all_roles.items() if role == "input")
    random_nodes = tuple(name for name, role in all_roles.items() if role == "random")
    intermediate_nodes = tuple(
        name for name, role in all_roles.items() if role == "intermediate"
    )
    labels_map = {data.name: data.label for data in factor_data}
    units_map = {data.name: data.unit for data in factor_data}
    del input_nodes, random_nodes, intermediate_nodes
    return factor_data, roles, warnings, labels_map, units_map


def _quantile_tail_groups(
    x: np.ndarray,
    low_quantile: float,
    high_quantile: float,
) -> tuple[float, float, np.ndarray, np.ndarray, list[str]]:
    warnings: list[str] = []
    low_value = float(np.quantile(x, low_quantile, method="linear"))
    high_value = float(np.quantile(x, high_quantile, method="linear"))
    if low_value == high_value:
        unique = np.unique(x)
        if unique.size >= 2:
            low_value = float(unique[0])
            high_value = float(unique[-1])
            warnings.append(
                "Quantile thresholds coincide; using minimum and maximum "
                "observed factor values for low/high tail groups."
            )
        else:
            return (
                low_value,
                high_value,
                np.zeros(x.size, bool),
                np.zeros(x.size, bool),
                ["Factor has no variation; low/high tail groups are unavailable."],
            )
    low_mask = x <= low_value
    high_mask = x >= high_value
    return low_value, high_value, low_mask, high_mask, warnings


def _conditional_variance_contribution(
    x: np.ndarray,
    y: np.ndarray,
    *,
    n_bins: int,
) -> float | None:
    if x.size < 3 or y.size != x.size:
        return None
    y_mean = float(np.mean(y))
    total_variance = float(np.mean((y - y_mean) ** 2))
    if total_variance <= 1e-15:
        return None
    unique_x = np.unique(x)
    if unique_x.size < 2:
        return None
    if unique_x.size <= n_bins:
        bin_index = np.searchsorted(unique_x, x, side="left")
        group_count = unique_x.size
    else:
        edges = np.unique(
            np.quantile(x, np.linspace(0.0, 1.0, n_bins + 1), method="linear")
        )
        if edges.size < 2:
            return None
        bin_index = np.searchsorted(edges[1:-1], x, side="right")
        group_count = edges.size - 1
    between = 0.0
    for group in range(group_count):
        mask = bin_index == group
        count = int(np.sum(mask))
        if count == 0:
            continue
        group_mean = float(np.mean(y[mask]))
        between += count * (group_mean - y_mean) ** 2
    ratio = float(between / (x.size * total_variance))
    if not math.isfinite(ratio):
        return None
    return float(np.clip(ratio, 0.0, 1.0))


def _safe_correlation(
    x: np.ndarray,
    y: np.ndarray,
    kind: str,
) -> float | None:
    if x.size < 3 or y.size < 3:
        return None
    if float(np.std(x)) <= 1e-15 or float(np.std(y)) <= 1e-15:
        return None
    if kind == "spearman":
        value = scipy_stats.spearmanr(x, y).statistic
    else:
        value = scipy_stats.pearsonr(x, y).statistic
    if value is None or not math.isfinite(float(value)):
        return None
    return float(np.clip(float(value), -1.0, 1.0))


@dataclass(frozen=True)
class FactorSensitivity:
    """Local sensitivity metrics for one factor against an output node."""

    factor: str
    output: str
    label: str
    unit: str | None
    description: str
    node_type: str | None
    role: str
    kind: str | None
    valid_count: int
    missing_count: int
    spearman: float | None
    pearson: float | None
    src: float | None
    contribution_to_variance: float | None
    normalized_contribution: float | None
    conditional_expectation_low: float | None
    conditional_expectation_high: float | None
    conditional_expectation_swing: float | None
    conditional_variance_contribution: float | None
    warnings: tuple[str, ...] = ()

    @property
    def variance_contribution(self) -> float | None:
        """Alias for :attr:`contribution_to_variance`."""
        return self.contribution_to_variance

    @property
    def correlation_ratio(self) -> float | None:
        """Alias for :attr:`conditional_variance_contribution`."""
        return self.conditional_variance_contribution

    @property
    def is_intermediate(self) -> bool:
        return self.role == "intermediate"

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor": self.factor,
            "output": self.output,
            "label": self.label,
            "unit": self.unit,
            "description": self.description,
            "node_type": self.node_type,
            "role": self.role,
            "is_intermediate": self.is_intermediate,
            "kind": self.kind,
            "valid_count": self.valid_count,
            "missing_count": self.missing_count,
            "spearman": _json_float(self.spearman),
            "pearson": _json_float(self.pearson),
            "src": _json_float(self.src),
            "contribution_to_variance": _json_float(self.contribution_to_variance),
            "variance_contribution": _json_float(self.contribution_to_variance),
            "normalized_contribution": _json_float(self.normalized_contribution),
            "conditional_expectation_low": _json_float(
                self.conditional_expectation_low
            ),
            "conditional_expectation_high": _json_float(
                self.conditional_expectation_high
            ),
            "conditional_expectation_swing": _json_float(
                self.conditional_expectation_swing
            ),
            "conditional_variance_contribution": _json_float(
                self.conditional_variance_contribution
            ),
            "correlation_ratio": _json_float(self.conditional_variance_contribution),
            "warnings": list(self.warnings),
        }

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


class SensitivityResult(Mapping[str, FactorSensitivity]):
    """Structured local sensitivity results for one output node."""

    def __init__(
        self,
        output: str,
        factors: Sequence[FactorSensitivity],
        *,
        output_label: str,
        output_unit: str | None,
        output_description: str,
        output_node_type: str | None,
        output_kind: str | None,
        r_squared: float | None,
        node_roles: Mapping[str, str],
        node_types: Mapping[str, str | None],
        config: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        warnings: Sequence[str] = (),
    ) -> None:
        self.output = output
        self.output_label = output_label
        self.output_unit = output_unit
        self.output_description = output_description
        self.output_node_type = output_node_type
        self.output_kind = output_kind
        self.r_squared = r_squared
        self.node_roles = dict(node_roles)
        self.node_types = dict(node_types)
        self.config = dict(config or {})
        self.metadata = dict(metadata or {})
        self.warnings = tuple(str(item) for item in warnings)
        self._items = {item.factor: item for item in factors}
        self._factor_order = tuple(item.factor for item in factors)

    @property
    def factors(self) -> tuple[str, ...]:
        """Analyzed factor names in result order."""
        return self._factor_order

    @property
    def input_nodes(self) -> tuple[str, ...]:
        """Ancestor deterministic input nodes."""
        return tuple(name for name, role in self.node_roles.items() if role == "input")

    @property
    def random_nodes(self) -> tuple[str, ...]:
        """Ancestor distribution/random nodes."""
        return tuple(name for name, role in self.node_roles.items() if role == "random")

    @property
    def intermediate_nodes(self) -> tuple[str, ...]:
        """Ancestor operation/formula nodes."""
        return tuple(
            name for name, role in self.node_roles.items() if role == "intermediate"
        )

    @property
    def inputs(self) -> tuple[str, ...]:
        """Alias for primitive input/random analyzed factors."""
        return tuple(
            name
            for name in self._factor_order
            if self._items[name].role in {"input", "random"}
        )

    @property
    def intermediate_rows(self) -> tuple[FactorSensitivity, ...]:
        """Analyzed rows for intermediate operation/formula factors."""
        return tuple(item for item in self._items.values() if item.is_intermediate)

    def __getitem__(self, key: str) -> FactorSensitivity:
        return self._items[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._factor_order)

    def __len__(self) -> int:
        return len(self._factor_order)

    def ranking(self, metric: str = "abs_spearman") -> tuple[str, ...]:
        """Return factor names sorted by a sensitivity metric descending."""
        metric_lookup = {
            "spearman": lambda item: item.spearman,
            "abs_spearman": lambda item: (
                None if item.spearman is None else abs(item.spearman)
            ),
            "pearson": lambda item: item.pearson,
            "abs_pearson": lambda item: (
                None if item.pearson is None else abs(item.pearson)
            ),
            "src": lambda item: item.src,
            "abs_src": lambda item: None if item.src is None else abs(item.src),
            "contribution_to_variance": lambda item: item.contribution_to_variance,
            "variance_contribution": lambda item: item.contribution_to_variance,
            "abs_contribution_to_variance": lambda item: (
                None
                if item.contribution_to_variance is None
                else abs(item.contribution_to_variance)
            ),
            "conditional_variance_contribution": lambda item: (
                item.conditional_variance_contribution
            ),
            "correlation_ratio": lambda item: item.conditional_variance_contribution,
            "conditional_expectation_swing": lambda item: (
                None
                if item.conditional_expectation_swing is None
                else abs(item.conditional_expectation_swing)
            ),
        }
        if metric not in metric_lookup:
            raise InvalidParameterError(
                f"Unknown ranking metric {metric!r}; choose from "
                f"{', '.join(sorted(metric_lookup))}."
            )
        getter = metric_lookup[metric]

        def sort_key(name: str) -> tuple[int, float, str]:
            value = getter(self._items[name])
            if value is None or not math.isfinite(float(value)):
                return (1, 0.0, name)
            return (0, -abs(float(value)), name)

        return tuple(sorted(self._factor_order, key=sort_key))

    def to_dataframe(self) -> pd.DataFrame:
        """Return sensitivity rows as a pandas DataFrame."""
        rows = []
        for name in self._factor_order:
            item = self._items[name]
            row = item.to_dict()
            row["is_intermediate"] = item.is_intermediate
            row["r_squared"] = _json_float(self.r_squared)
            rows.append(row)
        if not rows:
            return pd.DataFrame(
                columns=["factor", "output", "spearman", "pearson", "src"]
            )
        frame = pd.DataFrame(rows)
        return frame.set_index("factor", drop=False)

    def to_df(self) -> pd.DataFrame:
        return self.to_dataframe()

    def to_frame(self) -> pd.DataFrame:
        return self.to_dataframe()

    @property
    def dataframe(self) -> pd.DataFrame:
        return self.to_dataframe()

    table = dataframe

    def to_records(self) -> list[dict[str, Any]]:
        records = []
        for name in self._factor_order:
            item = self._items[name].to_dict()
            item["r_squared"] = _json_float(self.r_squared)
            records.append(item)
        return records

    def to_dict(self, *, orient: str | None = None) -> dict[str, Any]:
        if orient is not None:
            return self.to_dataframe().to_dict(orient=orient)
        return {
            name: {
                **self._items[name].to_dict(),
                "r_squared": _json_float(self.r_squared),
            }
            for name in self._factor_order
        }

    def to_json(self, *, orient: str | None = None, **kwargs: Any) -> str:
        if orient is not None:
            return self.to_dataframe().to_json(orient=orient, **kwargs)
        return json.dumps(self.to_dict(), **kwargs)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        frame = self.to_dataframe()
        if hasattr(frame, name):
            return getattr(frame, name)
        raise AttributeError(name)

    def __repr__(self) -> str:
        return f"SensitivityResult(output={self.output!r}, factors={list(self._factor_order)!r})"


def sensitivity_analysis(
    result: Any,
    output: str,
    factors: str | Sequence[str] | None = None,
    *,
    include_intermediate: bool = False,
    low_quantile: float = DEFAULT_LOW_QUANTILE,
    high_quantile: float = DEFAULT_HIGH_QUANTILE,
    conditional_bins: int = DEFAULT_CONDITIONAL_BINS,
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
) -> SensitivityResult:
    """Compute local sensitivity metrics for one output node.

    Parameters
    ----------
    result : SimulationResult
        Simulation result to analyze.
    output : str
        Output node name.
    factors : str or sequence of str, optional
        Explicit factor nodes. Defaults to primitive input/random ancestors of
        the output; intermediate operation nodes require
        ``include_intermediate=True`` or explicit inclusion.
    include_intermediate : bool, default False
        Include operation/formula ancestors as sensitivity factors.
    low_quantile, high_quantile : float, default 0.10 / 0.90
        Tail quantiles for conditional expectation summaries.
    conditional_bins : int, default 5
        Number of quantile bins for the conditional variance contribution
        (correlation ratio); low-cardinality discrete factors use unique values.
    labels, units : mapping, optional
        Optional node display labels and units.
    """
    if not hasattr(result, "_values"):
        raise InvalidParameterError(
            "sensitivity_analysis expects a SimulationResult-like object with _values."
        )
    _validate_output(result, output)
    low_q, high_q = _normalize_quantile_pair(
        low_quantile,
        high_quantile,
        None,
    )
    if (
        isinstance(conditional_bins, bool)
        or not isinstance(conditional_bins, numbers.Integral)
        or int(conditional_bins) < 2
    ):
        raise InvalidParameterError("conditional_bins must be an integer >= 2.")
    n_bins = int(conditional_bins)
    output_entry = _node_metadata_entry(result, output)
    output_description = str(output_entry.get("description", "") or "")
    output_node_type = output_entry.get("node_type")
    output_node_type = output_node_type if isinstance(output_node_type, str) else None
    output_label = _resolve_node_label(output, labels)
    output_unit = _resolve_node_unit(result, output, units)
    result_warnings: list[str] = []
    try:
        y_values, output_kind, output_total, output_missing = _extract_numeric_values(
            result._values[output],
            context=f"output node {output!r}",
        )
    except InvalidParameterError as exc:
        raise InvalidParameterError(
            f"Sensitivity analysis requires a numeric output node {output!r}: {exc}"
        ) from exc
    if output_missing:
        result_warnings.append(
            f"Excluded {output_missing} missing/non-finite output observation(s)."
        )
    finite_output = y_values[np.isfinite(y_values)]
    if finite_output.size < 2 or float(np.var(finite_output)) <= 1e-15:
        result_warnings.append(
            f"Output node {output!r} is constant across simulations; sensitivity "
            "metrics are undefined."
        )
    all_ancestors = _ancestor_nodes(result, output)
    all_roles = {name: _role_for(result, name) for name in all_ancestors}
    all_node_types = {
        name: _node_metadata_entry(result, name).get("node_type")
        for name in all_ancestors
    }
    factor_data, roles, prep_warnings, _, _ = _prepare_factors(
        result,
        output,
        factors,
        include_intermediate=include_intermediate,
        labels=labels,
        units=units,
    )
    result_warnings.extend(prep_warnings)
    for name, role in roles.items():
        if name not in all_roles:
            all_roles[name] = role
            entry = _node_metadata_entry(result, name)
            node_type = entry.get("node_type")
            all_node_types[name] = node_type if isinstance(node_type, str) else None

    original_lengths = [int(y_values.size)]
    for item in factor_data:
        if item.numeric is not None:
            original_lengths.append(int(item.numeric.size))
    common_length = min(original_lengths)
    if len(set(original_lengths)) > 1:
        result_warnings.append(
            "Aligned result nodes to the shortest available common length "
            f"({common_length}) for sensitivity calculations."
        )
    y_array = y_values[:common_length]
    for item in factor_data:
        if item.numeric is not None:
            item.numeric = item.numeric[:common_length]

    # Joint standardized regression (SRC) over complete numeric observations.
    src_values: dict[str, float | None] = {item.name: None for item in factor_data}
    r_squared: float | None = None
    valid_for_regression = [
        item
        for item in factor_data
        if item.numeric is not None and item.numeric.size >= 2
    ]
    if valid_for_regression and y_array.size >= 3:
        masks = [np.isfinite(y_array)]
        for item in valid_for_regression:
            masks.append(np.isfinite(item.numeric))
        complete = np.logical_and.reduce(masks)
        complete_count = int(np.sum(complete))
        if complete_count >= 3:
            y_complete = y_array[complete]
            if float(np.std(y_complete)) > 1e-15:
                varying = []
                for item in valid_for_regression:
                    column = item.numeric[complete]
                    if float(np.std(column)) > 1e-15:
                        varying.append((item, column))
                    else:
                        item.warnings.append(
                            f"Factor {item.name!r} has zero variance on complete "
                            "regression observations; SRC is undefined."
                        )
                if varying:
                    y_std = (y_complete - float(np.mean(y_complete))) / float(
                        np.std(y_complete)
                    )
                    columns = []
                    for item, column in varying:
                        std = float(np.std(column))
                        columns.append((column - float(np.mean(column))) / std)
                    design = np.column_stack(columns)
                    try:
                        coefficients, _, rank, _ = np.linalg.lstsq(
                            design,
                            y_std,
                            rcond=None,
                        )
                    except np.linalg.LinAlgError as exc:
                        result_warnings.append(f"Standardized regression failed: {exc}")
                    else:
                        if len(varying) > 0 and rank < design.shape[1]:
                            result_warnings.append(
                                "Regression design is rank-deficient (collinear "
                                "factors or too few complete observations); SRC "
                                "values may be unstable."
                            )
                        for (item, _), coefficient in zip(
                            varying,
                            coefficients,
                            strict=True,
                        ):
                            src_values[item.name] = float(coefficient)
                        fitted = design @ coefficients
                        denominator = float(np.sum((y_std - np.mean(y_std)) ** 2))
                        if denominator > 0.0:
                            r_squared = float(
                                1.0 - np.sum((y_std - fitted) ** 2) / denominator
                            )
                            r_squared = float(np.clip(r_squared, 0.0, 1.0))
            else:
                result_warnings.append(
                    "Output has zero variance on complete regression "
                    "observations; SRC and R-squared are undefined."
                )
        else:
            result_warnings.append(
                "Fewer than three complete observations across numeric factors "
                "and output; standardized regression coefficients are unavailable."
            )

    factor_results: list[FactorSensitivity] = []
    for item in factor_data:
        warnings_list = list(item.warnings)
        if item.numeric is None:
            factor_results.append(
                FactorSensitivity(
                    factor=item.name,
                    output=output,
                    label=item.label,
                    unit=item.unit,
                    description=item.description,
                    node_type=item.node_type,
                    role=item.role,
                    kind=item.kind,
                    valid_count=0,
                    missing_count=item.missing_count,
                    spearman=None,
                    pearson=None,
                    src=None,
                    contribution_to_variance=None,
                    normalized_contribution=None,
                    conditional_expectation_low=None,
                    conditional_expectation_high=None,
                    conditional_expectation_swing=None,
                    conditional_variance_contribution=None,
                    warnings=tuple(warnings_list),
                )
            )
            continue
        x_full = item.numeric
        pair_mask = np.isfinite(x_full) & np.isfinite(y_array)
        x_pairs = x_full[pair_mask]
        y_pairs = y_array[pair_mask]
        valid_count = int(x_pairs.size)
        missing_count = int(common_length - valid_count)
        if valid_count < 3:
            warnings_list.append(
                f"Fewer than three paired finite observations for factor "
                f"{item.name!r}; sensitivity metrics are unavailable."
            )
        if valid_count < 3 or float(np.var(x_pairs)) <= 1e-15:
            if valid_count >= 3 and float(np.var(x_pairs)) <= 1e-15:
                if not any("constant" in warning for warning in warnings_list):
                    warnings_list.append(
                        f"Factor {item.name!r} is constant across paired "
                        "observations; sensitivity metrics are undefined."
                    )
        spearman = _safe_correlation(x_pairs, y_pairs, "spearman")
        pearson = _safe_correlation(x_pairs, y_pairs, "pearson")
        src = src_values.get(item.name)
        contribution = (
            float(src * pearson) if src is not None and pearson is not None else None
        )
        normalized = None
        if (
            contribution is not None
            and r_squared is not None
            and abs(r_squared) > 1e-15
        ):
            normalized = float(contribution / r_squared)
            if not math.isfinite(normalized):
                normalized = None
        conditional_low = conditional_high = conditional_swing = None
        if valid_count >= 2 and float(np.var(x_pairs)) > 1e-15:
            low_value, high_value, low_mask, high_mask, group_warnings = (
                _quantile_tail_groups(x_pairs, low_q, high_q)
            )
            warnings_list.extend(group_warnings)
            if np.any(low_mask) and np.any(high_mask):
                conditional_low = float(np.mean(y_pairs[low_mask]))
                conditional_high = float(np.mean(y_pairs[high_mask]))
                conditional_swing = conditional_high - conditional_low
            else:
                warnings_list.append(
                    f"Low or high quantile group is empty for factor {item.name!r}; "
                    "conditional expectation is unavailable."
                )
        conditional_variance = _conditional_variance_contribution(
            x_pairs,
            y_pairs,
            n_bins=n_bins,
        )
        if (
            conditional_variance is None
            and valid_count >= 3
            and float(np.var(y_pairs)) > 0.0
        ):
            warnings_list.append(
                f"Conditional variance contribution is undefined for factor "
                f"{item.name!r} (insufficient distinct groups)."
            )
        if (
            spearman is not None
            and conditional_variance is not None
            and abs(spearman) < 0.15
            and conditional_variance >= 0.08
        ):
            warnings_list.append(
                f"Factor {item.name!r} shows a non-monotonic or nonlinear "
                f"association with output {output!r} (Spearman={spearman:.3f}, "
                f"conditional variance contribution={conditional_variance:.3f}); "
                "rank/linear measures may understate its effect."
            )
        if (
            spearman is not None
            and pearson is not None
            and (abs(abs(spearman) - abs(pearson)) > 0.25)
        ):
            warnings_list.append(
                f"Factor {item.name!r} has a substantial rank-vs-linear "
                "correlation difference; inspect nonlinearity or tail effects."
            )
        factor_results.append(
            FactorSensitivity(
                factor=item.name,
                output=output,
                label=item.label,
                unit=item.unit,
                description=item.description,
                node_type=item.node_type,
                role=item.role,
                kind=item.kind,
                valid_count=valid_count,
                missing_count=missing_count,
                spearman=spearman,
                pearson=pearson,
                src=src,
                contribution_to_variance=contribution,
                normalized_contribution=normalized,
                conditional_expectation_low=conditional_low,
                conditional_expectation_high=conditional_high,
                conditional_expectation_swing=conditional_swing,
                conditional_variance_contribution=conditional_variance,
                warnings=tuple(warnings_list),
            )
        )
    config = {
        "low_quantile": low_q,
        "high_quantile": high_q,
        "conditional_bins": n_bins,
        "include_intermediate": bool(include_intermediate),
    }
    return SensitivityResult(
        output,
        factor_results,
        output_label=output_label,
        output_unit=output_unit,
        output_description=output_description,
        output_node_type=output_node_type,
        output_kind=output_kind,
        r_squared=r_squared,
        node_roles=all_roles,
        node_types=all_node_types,
        config=config,
        metadata=_model_metadata(result),
        warnings=result_warnings,
    )


@dataclass(frozen=True)
class TornadoRow:
    """One factor row in tornado-chart-ready data."""

    factor: str
    output: str
    label: str
    unit: str | None
    description: str
    node_type: str | None
    role: str
    kind: str | None
    low_quantile: float
    high_quantile: float
    factor_low: float | None
    factor_high: float | None
    output_low: float | None
    output_high: float | None
    swing: float | None
    absolute_swing: float | None
    baseline: float | None
    low_count: int
    high_count: int
    rank: int | None
    warnings: tuple[str, ...] = ()

    @property
    def is_intermediate(self) -> bool:
        return self.role == "intermediate"

    @property
    def variance_contribution(self) -> float | None:
        return self.absolute_swing

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor": self.factor,
            "output": self.output,
            "label": self.label,
            "unit": self.unit,
            "description": self.description,
            "node_type": self.node_type,
            "role": self.role,
            "is_intermediate": self.is_intermediate,
            "kind": self.kind,
            "low_quantile": _json_float(self.low_quantile),
            "high_quantile": _json_float(self.high_quantile),
            "factor_low": _json_float(self.factor_low),
            "factor_high": _json_float(self.factor_high),
            "low_factor_value": _json_float(self.factor_low),
            "high_factor_value": _json_float(self.factor_high),
            "output_low": _json_float(self.output_low),
            "output_high": _json_float(self.output_high),
            "swing": _json_float(self.swing),
            "absolute_swing": _json_float(self.absolute_swing),
            "baseline": _json_float(self.baseline),
            "low_count": self.low_count,
            "high_count": self.high_count,
            "rank": self.rank,
            "warnings": list(self.warnings),
        }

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


class TornadoResult:
    """Ordered tornado-chart-ready factor rows sorted by absolute swing."""

    def __init__(
        self,
        output: str,
        rows: Sequence[TornadoRow],
        *,
        output_label: str,
        output_unit: str | None,
        output_description: str,
        node_roles: Mapping[str, str],
        node_types: Mapping[str, str | None],
        config: Mapping[str, Any] | None = None,
        metadata: Mapping[str, Any] | None = None,
        warnings: Sequence[str] = (),
    ) -> None:
        self.output = output
        self.output_label = output_label
        self.output_unit = output_unit
        self.output_description = output_description
        self.node_roles = dict(node_roles)
        self.node_types = dict(node_types)
        self.config = dict(config or {})
        self.metadata = dict(metadata or {})
        self.warnings = tuple(str(item) for item in warnings)
        self.rows = tuple(rows)
        self._by_factor = {row.factor: row for row in rows}

    def __len__(self) -> int:
        return len(self.rows)

    def __iter__(self) -> Iterator[TornadoRow]:
        return iter(self.rows)

    def __getitem__(self, key: int | slice | str) -> Any:
        if isinstance(key, str):
            return self._by_factor[key]
        return self.rows[key]

    def __contains__(self, key: object) -> bool:
        return key in self._by_factor

    @property
    def factors(self) -> tuple[str, ...]:
        return tuple(row.factor for row in self.rows)

    @property
    def input_nodes(self) -> tuple[str, ...]:
        return tuple(name for name, role in self.node_roles.items() if role == "input")

    @property
    def random_nodes(self) -> tuple[str, ...]:
        return tuple(name for name, role in self.node_roles.items() if role == "random")

    @property
    def intermediate_nodes(self) -> tuple[str, ...]:
        return tuple(
            name for name, role in self.node_roles.items() if role == "intermediate"
        )

    @property
    def inputs(self) -> tuple[TornadoRow, ...]:
        """Tornado rows for primitive input/random factors."""
        return tuple(row for row in self.rows if row.role in {"input", "random"})

    @property
    def intermediate_rows(self) -> tuple[TornadoRow, ...]:
        """Tornado rows for analyzed intermediate operation/formula factors."""
        return tuple(row for row in self.rows if row.is_intermediate)

    def to_records(self) -> list[dict[str, Any]]:
        return [row.to_dict() for row in self.rows]

    def to_dataframe(self) -> pd.DataFrame:
        rows = self.to_records()
        if not rows:
            return pd.DataFrame(
                columns=[
                    "factor",
                    "output",
                    "label",
                    "unit",
                    "node_type",
                    "role",
                    "is_intermediate",
                    "kind",
                    "low_quantile",
                    "high_quantile",
                    "factor_low",
                    "factor_high",
                    "output_low",
                    "output_high",
                    "swing",
                    "absolute_swing",
                    "baseline",
                    "low_count",
                    "high_count",
                    "rank",
                    "warnings",
                ]
            )
        frame = pd.DataFrame(rows)
        return frame.set_index("factor", drop=False)

    def to_df(self) -> pd.DataFrame:
        return self.to_dataframe()

    def to_frame(self) -> pd.DataFrame:
        return self.to_dataframe()

    @property
    def dataframe(self) -> pd.DataFrame:
        return self.to_dataframe()

    table = dataframe

    def to_dict(self, *, orient: str | None = None) -> dict[str, Any]:
        if orient is not None:
            return self.to_dataframe().to_dict(orient=orient)
        return {row.factor: row.to_dict() for row in self.rows}

    def to_json(self, *, orient: str | None = None, **kwargs: Any) -> str:
        if orient is not None:
            return self.to_dataframe().to_json(orient=orient, **kwargs)
        return json.dumps(self.to_dict(), **kwargs)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        frame = self.to_dataframe()
        if hasattr(frame, name):
            return getattr(frame, name)
        raise AttributeError(name)

    def __repr__(self) -> str:
        return f"TornadoResult(output={self.output!r}, factors={list(self.factors)!r})"


def tornado_data(
    result: Any,
    output: str,
    factors: str | Sequence[str] | None = None,
    *,
    low_quantile: float = DEFAULT_LOW_QUANTILE,
    high_quantile: float = DEFAULT_HIGH_QUANTILE,
    quantiles: Sequence[float] | None = None,
    include_intermediate: bool = False,
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
) -> TornadoResult:
    """Build tornado-chart-ready low/high quantile swing data.

    For each factor, observations at or below the ``low_quantile`` and at or
    above the ``high_quantile`` are selected; ``output_low``/``output_high``
    are conditional mean outputs on those groups and ``swing = output_high -
    output_low``. Rows are sorted by ``abs(swing)`` descending with factor name
    as deterministic tie-breaker. No plotting is performed here.
    """
    if not hasattr(result, "_values"):
        raise InvalidParameterError(
            "tornado_data expects a SimulationResult-like object with _values."
        )
    _validate_output(result, output)
    low_q, high_q = _normalize_quantile_pair(
        low_quantile,
        high_quantile,
        quantiles,
    )
    output_entry = _node_metadata_entry(result, output)
    output_description = str(output_entry.get("description", "") or "")
    output_label = _resolve_node_label(output, labels)
    output_unit = _resolve_node_unit(result, output, units)
    result_warnings: list[str] = []
    try:
        y_values, _, _, output_missing = _extract_numeric_values(
            result._values[output],
            context=f"output node {output!r}",
        )
    except InvalidParameterError as exc:
        raise InvalidParameterError(
            f"Tornado analysis requires a numeric output node {output!r}: {exc}"
        ) from exc
    if output_missing:
        result_warnings.append(
            f"Excluded {output_missing} missing/non-finite output observation(s)."
        )
    finite_output = y_values[np.isfinite(y_values)]
    if finite_output.size < 2 or float(np.var(finite_output)) <= 1e-15:
        result_warnings.append(
            f"Output node {output!r} is constant across simulations; tornado "
            "swings are zero or undefined."
        )
    all_ancestors = _ancestor_nodes(result, output)
    all_roles = {name: _role_for(result, name) for name in all_ancestors}
    all_node_types = {
        name: _node_metadata_entry(result, name).get("node_type")
        for name in all_ancestors
    }
    factor_data, roles, prep_warnings, _, _ = _prepare_factors(
        result,
        output,
        factors,
        include_intermediate=include_intermediate,
        labels=labels,
        units=units,
    )
    result_warnings.extend(prep_warnings)
    for name, role in roles.items():
        if name not in all_roles:
            all_roles[name] = role
            entry = _node_metadata_entry(result, name)
            node_type = entry.get("node_type")
            all_node_types[name] = node_type if isinstance(node_type, str) else None
    original_lengths = [int(y_values.size)]
    for item in factor_data:
        if item.numeric is not None:
            original_lengths.append(int(item.numeric.size))
    common_length = min(original_lengths)
    if len(set(original_lengths)) > 1:
        result_warnings.append(
            "Aligned result nodes to the shortest available common length "
            f"({common_length}) for tornado calculations."
        )
    y_array = y_values[:common_length]
    finite_baseline = y_array[np.isfinite(y_array)]
    baseline = float(np.mean(finite_baseline)) if finite_baseline.size else None
    unsorted_rows: list[TornadoRow] = []
    for item in factor_data:
        warnings_list = list(item.warnings)
        factor_low = factor_high = output_low = output_high = None
        swing = absolute_swing = None
        low_count = high_count = 0
        if item.numeric is not None:
            x_full = item.numeric[:common_length]
            pair_mask = np.isfinite(x_full) & np.isfinite(y_array)
            x_pairs = x_full[pair_mask]
            y_pairs = y_array[pair_mask]
            if (
                x_pairs.size >= 2
                and float(np.var(x_pairs)) > 1e-15
                and y_pairs.size >= 2
            ):
                factor_low, factor_high, low_mask, high_mask, group_warnings = (
                    _quantile_tail_groups(x_pairs, low_q, high_q)
                )
                warnings_list.extend(group_warnings)
                low_count = int(np.sum(low_mask))
                high_count = int(np.sum(high_mask))
                if low_count > 0 and high_count > 0:
                    output_low = float(np.mean(y_pairs[low_mask]))
                    output_high = float(np.mean(y_pairs[high_mask]))
                    swing = output_high - output_low
                    absolute_swing = abs(swing)
                elif not warnings_list:
                    warnings_list.append(
                        f"Low or high tail group is empty for factor {item.name!r}."
                    )
            elif x_pairs.size < 2:
                warnings_list.append(
                    f"Fewer than two paired observations for factor {item.name!r}; "
                    "tornado swing is unavailable."
                )
        unsorted_rows.append(
            TornadoRow(
                factor=item.name,
                output=output,
                label=item.label,
                unit=item.unit,
                description=item.description,
                node_type=item.node_type,
                role=item.role,
                kind=item.kind,
                low_quantile=low_q,
                high_quantile=high_q,
                factor_low=factor_low,
                factor_high=factor_high,
                output_low=output_low,
                output_high=output_high,
                swing=swing,
                absolute_swing=absolute_swing,
                baseline=baseline,
                low_count=low_count,
                high_count=high_count,
                rank=None,
                warnings=tuple(warnings_list),
            )
        )

    def tornado_sort_key(row: TornadoRow) -> tuple[int, float, str]:
        if row.absolute_swing is None or not math.isfinite(row.absolute_swing):
            return (1, 0.0, row.factor)
        return (0, -row.absolute_swing, row.factor)

    sorted_rows = sorted(unsorted_rows, key=tornado_sort_key)
    ranked_rows = [
        TornadoRow(
            factor=row.factor,
            output=row.output,
            label=row.label,
            unit=row.unit,
            description=row.description,
            node_type=row.node_type,
            role=row.role,
            kind=row.kind,
            low_quantile=row.low_quantile,
            high_quantile=row.high_quantile,
            factor_low=row.factor_low,
            factor_high=row.factor_high,
            output_low=row.output_low,
            output_high=row.output_high,
            swing=row.swing,
            absolute_swing=row.absolute_swing,
            baseline=row.baseline,
            low_count=row.low_count,
            high_count=row.high_count,
            rank=index + 1 if row.absolute_swing is not None else None,
            warnings=row.warnings,
        )
        for index, row in enumerate(sorted_rows)
    ]
    config = {
        "low_quantile": low_q,
        "high_quantile": high_q,
        "include_intermediate": bool(include_intermediate),
    }
    return TornadoResult(
        output,
        ranked_rows,
        output_label=output_label,
        output_unit=output_unit,
        output_description=output_description,
        node_roles=all_roles,
        node_types=all_node_types,
        config=config,
        metadata=_model_metadata(result),
        warnings=result_warnings,
    )
