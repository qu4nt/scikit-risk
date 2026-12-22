"""Backtesting and calibration diagnostics for simulated vs observed samples.

The primary entry point is :func:`compare_simulated_observed`, which compares
a simulated output sample against observed data and returns a structured
:class:`ComparisonResult`. The diagnostics include:

- summary and quantile comparisons;
- empirical probability integral transform (PIT) values and uniformity tests;
- two-sample Kolmogorov-Smirnov and Anderson-Darling tests;
- empirical CRPS and (for continuous samples) Gaussian-KDE log scores;
- calibration/PIT histograms and calibration curves;
- explicit warnings for small samples, ties, non-finite observations,
  out-of-support observations and unavailable diagnostics.

All calculations are deterministic for fixed inputs. Inputs may be NumPy
arrays, pandas Series/DataFrames (single column), lists, or other one-
dimensional numeric iterables. No data source is required.
"""

from __future__ import annotations

import copy
import json
import math
import numbers
import warnings as _warnings
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from scipy import stats

from .analytics import _infer_kind, _normalize_percentiles, _quantile_label
from .distributions import Uniform
from .exceptions import InvalidParameterError
from .fit import _anderson_darling_statistic

__all__ = [
    "BacktestResult",
    "CalibrationResult",
    "ComparisonResult",
    "backtest",
    "calibration_table",
    "compare_samples",
    "compare_simulated_observed",
    "compare_simulation_to_observed",
    "compare_to_observed",
    "crps_score",
    "empirical_crps",
    "pit_table",
    "pit_values",
    "probability_integral_transform",
    "simulated_vs_observed",
]

DEFAULT_QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)
DEFAULT_CALIBRATION_LEVELS = (
    0.05,
    0.10,
    0.20,
    0.30,
    0.40,
    0.50,
    0.60,
    0.70,
    0.80,
    0.90,
    0.95,
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [_json_safe(item) for item in value.tolist()]
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _validate_fraction(value: Any, name: str, *, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise InvalidParameterError(f"{name} must be a real number.")
    number = float(value)
    if not math.isfinite(number):
        raise InvalidParameterError(f"{name} must be finite.")
    lower_ok = number >= 0.0 if allow_zero else number > 0.0
    if not lower_ok or number >= 1.0:
        bound = "[0, 1)" if allow_zero else "(0, 1)"
        raise InvalidParameterError(f"{name} must be in {bound} (got {value!r}).")
    return number


def _validate_alpha(alpha: Any) -> float:
    return _validate_fraction(alpha, "alpha")


def _validate_n_bins(n_bins: Any, name: str = "n_bins") -> int:
    if (
        isinstance(n_bins, bool)
        or not isinstance(n_bins, numbers.Integral)
        or int(n_bins) < 2
    ):
        raise InvalidParameterError(f"{name} must be an integer >= 2.")
    return int(n_bins)


def _validate_calibration_levels(levels: Any) -> tuple[float, ...]:
    if levels is None:
        return DEFAULT_CALIBRATION_LEVELS
    if isinstance(levels, (str, bytes, bytearray)) or not isinstance(levels, Sequence):
        raise InvalidParameterError(
            "calibration_levels must be a sequence of probabilities in (0, 1)."
        )
    if not levels:
        raise InvalidParameterError(
            "calibration_levels must contain at least one probability."
        )
    normalized = sorted(
        {_validate_fraction(item, "calibration level") for item in levels}
    )
    return tuple(normalized)


def _coerce_sample(data: Any, *, label: str) -> tuple[np.ndarray, str, int, int]:
    """Return finite numeric values, inferred kind, dropped count and total."""
    if isinstance(data, pd.DataFrame):
        if data.shape[1] != 1:
            raise InvalidParameterError(
                f"{label} DataFrame must contain exactly one column."
            )
        values = data.iloc[:, 0].to_numpy()
    elif callable(getattr(data, "to_numpy", None)):
        values = np.asarray(data.to_numpy())
    elif isinstance(data, np.ndarray):
        values = data
    elif isinstance(data, Mapping) or isinstance(data, (str, bytes, bytearray)):
        raise InvalidParameterError(
            f"{label} must be a one-dimensional numeric sample."
        )
    elif isinstance(data, Sequence):
        try:
            values = np.asarray(data)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"{label} must be a one-dimensional numeric sample: {exc}"
            ) from exc
    elif isinstance(data, Iterable):
        try:
            values = np.asarray(list(data))
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"{label} must be a one-dimensional numeric sample: {exc}"
            ) from exc
    else:
        values = np.asarray(data)
    if values.ndim == 0:
        values = values.reshape(1)
    elif values.ndim != 1:
        raise InvalidParameterError(
            f"{label} must be a one-dimensional sample; got shape {values.shape}."
        )
    total = int(values.size)
    if total == 0:
        raise InvalidParameterError(f"{label} must contain at least one observation.")
    kind = _infer_kind(values)
    if kind in {"categorical", "object"}:
        # Object arrays containing purely numeric values are already inferred
        # as numeric/discrete/continuous by _infer_kind; remaining cases are
        # strings or mixed types.
        numeric_candidate: list[float] = []
        for item in values:
            if isinstance(item, (bool, np.bool_)):
                numeric_candidate.append(float(item))
            elif isinstance(item, numbers.Real):
                numeric_candidate.append(float(item))
            else:
                raise InvalidParameterError(
                    f"{label} must contain numeric or boolean observations."
                )
        numeric = np.asarray(numeric_candidate, dtype=float)
        kind = "continuous"
    elif kind == "boolean":
        numeric = values.astype(float)
    else:
        try:
            numeric = values.astype(float)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"{label} must contain numeric or boolean observations: {exc}"
            ) from exc
    finite = np.isfinite(numeric)
    dropped = int(total - np.sum(finite))
    numeric = numeric[finite]
    if numeric.size == 0:
        raise InvalidParameterError(f"{label} contains no finite numeric observations.")
    return numeric, kind, dropped, total


def _empirical_crps(simulated: np.ndarray, observed: np.ndarray) -> float:
    if simulated.size == 0 or observed.size == 0:
        raise InvalidParameterError(
            "CRPS requires at least one simulated and one observed observation."
        )
    ordered = np.sort(np.asarray(simulated, dtype=float))
    n = ordered.size
    coefficients = 2.0 * np.arange(n) + 1.0 - n
    half_pair_term = float(np.sum(coefficients * ordered) / (n * n))
    scores = [
        float(np.mean(np.abs(ordered - value))) - half_pair_term
        for value in np.asarray(observed, dtype=float)
    ]
    return float(np.mean(scores))


def _kde_log_score(
    simulated: np.ndarray,
    observed: np.ndarray,
) -> tuple[float | None, list[str]]:
    warnings: list[str] = []
    if simulated.size < 2 or np.unique(simulated).size < 2:
        warnings.append(
            "Log score unavailable: simulated sample needs at least two "
            "distinct observations for KDE estimation."
        )
        return None, warnings
    try:
        kde = stats.gaussian_kde(simulated)
        densities = np.asarray(kde(observed), dtype=float)
    except (ValueError, np.linalg.LinAlgError) as exc:
        warnings.append(f"Log score unavailable: KDE estimation failed ({exc}).")
        return None, warnings
    if not np.all(np.isfinite(densities)) or np.any(densities <= 0.0):
        tiny = np.finfo(float).tiny
        densities = np.where(
            np.isfinite(densities) & (densities > 0.0),
            densities,
            tiny,
        )
        warnings.append(
            "Log score was floored at the smallest representable positive "
            "density for out-of-support observations."
        )
    return float(np.mean(np.log(densities))), warnings


def _summary_metrics(
    values: np.ndarray,
    quantiles: Sequence[float],
) -> dict[str, float | None]:
    metrics: dict[str, float | None] = {
        "mean": float(np.mean(values)),
        "std": float(np.std(values, ddof=1)) if values.size > 1 else None,
        "min": float(np.min(values)),
        "max": float(np.max(values)),
        "median": float(np.median(values)),
    }
    for quantile in quantiles:
        metrics[_quantile_label(float(quantile))] = float(
            np.quantile(values, float(quantile))
        )
    return metrics


def _summary_comparison(
    simulated: np.ndarray,
    observed: np.ndarray,
    quantiles: Sequence[float],
) -> dict[str, dict[str, Any]]:
    simulated_metrics = _summary_metrics(simulated, quantiles)
    observed_metrics = _summary_metrics(observed, quantiles)
    rows: dict[str, dict[str, Any]] = {}
    for metric, simulated_value in simulated_metrics.items():
        observed_value = observed_metrics[metric]
        if simulated_value is not None and observed_value is not None:
            difference = float(observed_value - simulated_value)
            relative = (
                float(difference / abs(simulated_value))
                if simulated_value != 0.0
                else None
            )
        else:
            difference = None
            relative = None
        metric_type = "quantile" if metric.startswith("p") else "summary"
        rows[metric] = {
            "metric_type": metric_type,
            "simulated": _safe_float(simulated_value),
            "observed": _safe_float(observed_value),
            "difference": _safe_float(difference),
            "relative_difference": _safe_float(relative),
        }
    return rows


def _calibration_rows(
    pit: np.ndarray,
    levels: Sequence[float],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for level in levels:
        count = int(np.sum(pit <= level))
        empirical = count / pit.size
        rows.append(
            {
                "nominal": float(level),
                "expected": float(level),
                "empirical": float(empirical),
                "observed": float(empirical),
                "difference": float(empirical - level),
                "abs_difference": float(abs(empirical - level)),
                "count_le": count,
                "n_observed": int(pit.size),
            }
        )
    return rows


def _pit_histogram_rows(pit: np.ndarray, n_bins: int) -> list[dict[str, Any]]:
    counts, edges = np.histogram(pit, bins=n_bins, range=(0.0, 1.0))
    rows: list[dict[str, Any]] = []
    total = int(pit.size)
    expected = total / n_bins
    for index, count in enumerate(counts):
        proportion = float(count / total)
        rows.append(
            {
                "bin": index,
                "lower": float(edges[index]),
                "upper": float(edges[index + 1]),
                "count": int(count),
                "proportion": proportion,
                "expected_count": float(expected),
                "expected_proportion": float(1.0 / n_bins),
                "difference": float(proportion - 1.0 / n_bins),
            }
        )
    return rows


def _calibration_metrics(rows: Sequence[Mapping[str, Any]]) -> dict[str, float | None]:
    differences = np.asarray([row["difference"] for row in rows], dtype=float)
    if differences.size == 0:
        return {
            "max_abs_deviation": None,
            "mean_abs_deviation": None,
            "rmse": None,
            "error": None,
        }
    max_abs = float(np.max(np.abs(differences)))
    mean_abs = float(np.mean(np.abs(differences)))
    rmse = float(np.sqrt(np.mean(differences**2)))
    return {
        "max_abs_deviation": max_abs,
        "mean_abs_deviation": mean_abs,
        "rmse": rmse,
        "error": max_abs,
    }


def probability_integral_transform(simulated: Any, observed: Any) -> np.ndarray:
    """Return empirical PIT values for ``observed`` against ``simulated``.

    Uses deterministic mid-ranks:
    ``(count(sim < y) + 0.5 * count(sim == y) + 0.5) / (n_sim + 1)``.
    Missing/non-finite observations are excluded with the same rules as
    :func:`compare_simulated_observed`; use that function for warnings and
    diagnostics.
    """
    simulated_array, _, _, _ = _coerce_sample(simulated, label="simulated sample")
    observed_array, _, _, _ = _coerce_sample(observed, label="observed sample")
    ordered = np.sort(simulated_array)
    left = np.searchsorted(ordered, observed_array, side="left")
    right = np.searchsorted(ordered, observed_array, side="right")
    return (left.astype(float) + right.astype(float) + 1.0) / (
        2.0 * (simulated_array.size + 1.0)
    )


pit_values = probability_integral_transform


def empirical_crps(simulated: Any, observed: Any) -> float:
    """Mean empirical CRPS of ``simulated`` against ``observed`` samples."""
    simulated_array, _, _, _ = _coerce_sample(simulated, label="simulated sample")
    observed_array, _, _, _ = _coerce_sample(observed, label="observed sample")
    return _empirical_crps(simulated_array, observed_array)


crps_score = empirical_crps


def pit_table(
    pit_or_simulated: Any,
    observed: Any = None,
    *,
    n_bins: int = 10,
) -> pd.DataFrame:
    """Return a PIT histogram table from PIT values or samples."""
    n_bins = _validate_n_bins(n_bins)
    if observed is None:
        array = np.asarray(pit_or_simulated, dtype=float)
        if array.ndim != 1 or array.size == 0:
            raise InvalidParameterError(
                "pit values must be a non-empty one-dimensional array."
            )
        if np.any(~np.isfinite(array)) or np.any((array < 0.0) | (array > 1.0)):
            raise InvalidParameterError("pit values must be finite and in [0, 1].")
    else:
        array = probability_integral_transform(pit_or_simulated, observed)
    rows = _pit_histogram_rows(array, n_bins)
    frame = pd.DataFrame(rows)
    return frame


def calibration_table(
    pit_or_simulated: Any,
    observed: Any = None,
    *,
    levels: Sequence[float] | None = None,
) -> pd.DataFrame:
    """Return a calibration curve table from PIT values or samples."""
    normalized_levels = _validate_calibration_levels(levels)
    if observed is None:
        array = np.asarray(pit_or_simulated, dtype=float)
        if array.ndim != 1 or array.size == 0:
            raise InvalidParameterError(
                "pit values must be a non-empty one-dimensional array."
            )
        if np.any(~np.isfinite(array)) or np.any((array < 0.0) | (array > 1.0)):
            raise InvalidParameterError("pit values must be finite and in [0, 1].")
    else:
        array = probability_integral_transform(pit_or_simulated, observed)
    rows = _calibration_rows(array, normalized_levels)
    return pd.DataFrame(rows)


def _discrete_chi_square(
    simulated: np.ndarray,
    observed: np.ndarray,
) -> tuple[float | None, float | None, bool | None, int | None, int | None, list[str]]:
    warnings: list[str] = []
    simulated_values, simulated_counts = np.unique(simulated, return_counts=True)
    observed_values, observed_counts = np.unique(observed, return_counts=True)
    sim_prob = {
        float(value): float(count) / simulated.size
        for value, count in zip(simulated_values, simulated_counts, strict=True)
    }
    obs_count = {
        float(value): int(count)
        for value, count in zip(observed_values, observed_counts, strict=True)
    }
    unsupported = [value for value in obs_count if value not in sim_prob]
    if unsupported:
        warnings.append(
            "Discrete goodness-of-fit test rejected: observed values outside "
            f"simulated support ({len(unsupported)} distinct value(s))."
        )
        return None, 0.0, False, None, None, warnings
    n_observed = observed.size
    individual: list[list[float]] = []
    pooled_observed = 0.0
    pooled_expected = 0.0
    for value, probability in sorted(sim_prob.items()):
        expected = n_observed * probability
        observed_count = float(obs_count.get(value, 0))
        if expected >= 5.0:
            individual.append([observed_count, expected])
        else:
            pooled_observed += observed_count
            pooled_expected += expected
    if pooled_expected > 0.0:
        if pooled_expected < 5.0 and individual:
            individual[-1][0] += pooled_observed
            individual[-1][1] += pooled_expected
        else:
            individual.append([pooled_observed, pooled_expected])
    if len(individual) < 2:
        warnings.append(
            "Discrete goodness-of-fit test skipped: fewer than two categories "
            "with adequate expected counts."
        )
        return None, None, None, None, None, warnings
    observed_array = np.asarray([item[0] for item in individual], dtype=float)
    expected_array = np.asarray([item[1] for item in individual], dtype=float)
    statistic = float(np.sum((observed_array - expected_array) ** 2 / expected_array))
    dof = len(individual) - 1
    pvalue = float(stats.chi2.sf(statistic, dof))
    return statistic, pvalue, pvalue >= 0.05, len(individual), dof, warnings


@dataclass(frozen=True)
class ComparisonResult:
    """Structured simulated-vs-observed calibration/backtest diagnostics."""

    name: str | None
    n_simulated: int
    n_observed: int
    n_simulated_valid: int
    n_observed_valid: int
    n_simulated_missing: int
    n_observed_missing: int
    simulated_kind: str
    observed_kind: str
    alpha: float
    quantiles: tuple[float, ...]
    n_bins: int
    calibration_levels: tuple[float, ...]
    calibration_tolerance: float
    summary_metrics: Mapping[str, Mapping[str, Any]]
    pit_values: tuple[float, ...]
    ks_statistic: float | None
    ks_pvalue: float | None
    ks_passed: bool | None
    anderson_darling_statistic: float | None
    anderson_darling_pvalue: float | None
    anderson_darling_passed: bool | None
    discrete_chi_square_statistic: float | None
    discrete_chi_square_pvalue: float | None
    discrete_chi_square_passed: bool | None
    discrete_chi_square_bins: int | None
    discrete_chi_square_dof: int | None
    pit_anderson_darling_statistic: float | None
    pit_uniformity_ks_statistic: float | None
    pit_uniformity_ks_pvalue: float | None
    pit_uniformity_passed: bool | None
    pit_chi_square_statistic: float | None
    pit_chi_square_pvalue: float | None
    pit_chi_square_passed: bool | None
    pit_chi_square_bins: int | None
    pit_chi_square_dof: int | None
    calibration_max_abs_deviation: float | None
    calibration_mean_abs_deviation: float | None
    calibration_rmse: float | None
    calibration_passed: bool | None
    crps: float | None
    log_score: float | None
    log_score_method: str | None
    passed: bool
    out_of_support_count: int
    ties_present: bool
    warnings: tuple[str, ...]
    config: Mapping[str, Any]
    metadata: Mapping[str, Any]
    simulated: tuple[float, ...] = field(repr=False)
    observed: tuple[float, ...] = field(repr=False)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "summary_metrics",
            copy.deepcopy(dict(self.summary_metrics)),
        )
        object.__setattr__(self, "pit_values", tuple(float(v) for v in self.pit_values))
        object.__setattr__(self, "warnings", tuple(str(item) for item in self.warnings))
        object.__setattr__(self, "config", copy.deepcopy(dict(self.config)))
        object.__setattr__(self, "metadata", copy.deepcopy(dict(self.metadata)))
        object.__setattr__(
            self, "simulated", tuple(float(item) for item in self.simulated)
        )
        object.__setattr__(
            self, "observed", tuple(float(item) for item in self.observed)
        )

    @property
    def calibrated(self) -> bool:
        """Alias for :attr:`passed`."""
        return self.passed

    @property
    def is_calibrated(self) -> bool:
        """Alias for :attr:`passed`."""
        return self.passed

    @property
    def ok(self) -> bool:
        """Alias for :attr:`passed`."""
        return self.passed

    @property
    def simulated_values(self) -> tuple[float, ...]:
        """Valid simulated observations used in the comparison."""
        return self.simulated

    @property
    def observed_values(self) -> tuple[float, ...]:
        """Valid observed observations used in the comparison."""
        return self.observed

    @property
    def mean_crps(self) -> float | None:
        """Alias for :attr:`crps`."""
        return self.crps

    @property
    def mean_log_score(self) -> float | None:
        """Alias for :attr:`log_score`."""
        return self.log_score

    @property
    def ad_statistic(self) -> float | None:
        """Alias for :attr:`anderson_darling_statistic`."""
        return self.anderson_darling_statistic

    @property
    def ad_pvalue(self) -> float | None:
        """Alias for :attr:`anderson_darling_pvalue`."""
        return self.anderson_darling_pvalue

    @property
    def calibration_error(self) -> float | None:
        """Alias for maximum absolute calibration-curve deviation."""
        return self.calibration_max_abs_deviation

    @property
    def pit_ks_statistic(self) -> float | None:
        """Alias for PIT uniformity KS statistic."""
        return self.pit_uniformity_ks_statistic

    @property
    def pit_ks_pvalue(self) -> float | None:
        """Alias for PIT uniformity KS p-value."""
        return self.pit_uniformity_ks_pvalue

    @property
    def pit_ks_passed(self) -> bool | None:
        """Alias for PIT uniformity KS pass flag."""
        return self.pit_uniformity_passed

    def summary_table(self) -> pd.DataFrame:
        """Return simulated vs observed summary/quantile metrics."""
        rows = []
        for metric, values in self.summary_metrics.items():
            rows.append(
                {
                    "metric": metric,
                    "metric_type": values.get("metric_type", "summary"),
                    "simulated": values.get("simulated"),
                    "observed": values.get("observed"),
                    "difference": values.get("difference"),
                    "relative_difference": values.get("relative_difference"),
                }
            )
        frame = pd.DataFrame(
            rows,
            columns=[
                "metric",
                "metric_type",
                "simulated",
                "observed",
                "difference",
                "relative_difference",
            ],
        )
        if frame.empty:
            return frame
        return frame.set_index("metric", drop=False)

    summary = summary_table
    summary_comparison = summary_table

    def quantile_table(
        self,
        quantiles: Sequence[float] | float | None = None,
    ) -> pd.DataFrame:
        """Return a simulated vs observed quantile comparison table."""
        normalized = _normalize_percentiles(
            quantiles if quantiles is not None else self.quantiles
        )
        simulated = np.asarray(self.simulated, dtype=float)
        observed = np.asarray(self.observed, dtype=float)
        rows = []
        for quantile in normalized:
            label = _quantile_label(quantile)
            simulated_value = float(np.quantile(simulated, quantile))
            observed_value = float(np.quantile(observed, quantile))
            difference = observed_value - simulated_value
            rows.append(
                {
                    "metric": label,
                    "quantile": float(quantile),
                    "simulated": simulated_value,
                    "observed": observed_value,
                    "difference": difference,
                    "relative_difference": (
                        float(difference / abs(simulated_value))
                        if simulated_value != 0.0
                        else None
                    ),
                }
            )
        frame = pd.DataFrame(
            rows,
            columns=[
                "metric",
                "quantile",
                "simulated",
                "observed",
                "difference",
                "relative_difference",
            ],
        )
        if frame.empty:
            return frame
        return frame.set_index("metric", drop=False)

    quantile_comparison = quantile_table

    def pit_table(self, n_bins: int | None = None) -> pd.DataFrame:
        """Return the PIT histogram table."""
        bins = self.n_bins if n_bins is None else _validate_n_bins(n_bins)
        return pd.DataFrame(
            _pit_histogram_rows(np.asarray(self.pit_values, dtype=float), bins)
        )

    def calibration_table(
        self,
        levels: Sequence[float] | None = None,
    ) -> pd.DataFrame:
        """Return the nominal-vs-empirical calibration curve table."""
        normalized = (
            self.calibration_levels
            if levels is None
            else _validate_calibration_levels(levels)
        )
        return pd.DataFrame(
            _calibration_rows(np.asarray(self.pit_values, dtype=float), normalized)
        )

    @property
    def diagnostics(self) -> dict[str, Any]:
        """Structured diagnostics dictionary for reports and downstream tools."""
        return {
            "ks": {
                "statistic": self.ks_statistic,
                "pvalue": self.ks_pvalue,
                "passed": self.ks_passed,
                "alpha": self.alpha,
            },
            "anderson_darling": {
                "statistic": self.anderson_darling_statistic,
                "pvalue": self.anderson_darling_pvalue,
                "passed": self.anderson_darling_passed,
                "alpha": self.alpha,
            },
            "discrete_chi_square": {
                "statistic": self.discrete_chi_square_statistic,
                "pvalue": self.discrete_chi_square_pvalue,
                "passed": self.discrete_chi_square_passed,
                "bins": self.discrete_chi_square_bins,
                "dof": self.discrete_chi_square_dof,
            },
            "pit": {
                "uniformity_ks_statistic": self.pit_uniformity_ks_statistic,
                "uniformity_ks_pvalue": self.pit_uniformity_ks_pvalue,
                "uniformity_passed": self.pit_uniformity_passed,
                "anderson_darling_statistic": self.pit_anderson_darling_statistic,
                "chi_square_statistic": self.pit_chi_square_statistic,
                "chi_square_pvalue": self.pit_chi_square_pvalue,
                "chi_square_passed": self.pit_chi_square_passed,
                "chi_square_bins": self.pit_chi_square_bins,
                "chi_square_dof": self.pit_chi_square_dof,
                "mean": float(np.mean(self.pit_values)) if self.pit_values else None,
                "std": (
                    float(np.std(self.pit_values, ddof=1))
                    if len(self.pit_values) > 1
                    else None
                ),
                "min": min(self.pit_values) if self.pit_values else None,
                "max": max(self.pit_values) if self.pit_values else None,
            },
            "calibration": {
                "max_abs_deviation": self.calibration_max_abs_deviation,
                "mean_abs_deviation": self.calibration_mean_abs_deviation,
                "rmse": self.calibration_rmse,
                "tolerance": self.calibration_tolerance,
                "passed": self.calibration_passed,
            },
            "scores": {
                "crps": self.crps,
                "log_score": self.log_score,
                "log_score_method": self.log_score_method,
            },
            "support": {
                "out_of_support_count": self.out_of_support_count,
                "ties_present": self.ties_present,
            },
            "warnings": list(self.warnings),
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialize all comparison diagnostics to a JSON-friendly mapping."""
        return {
            "name": self.name,
            "n_simulated": self.n_simulated,
            "n_observed": self.n_observed,
            "n_simulated_valid": self.n_simulated_valid,
            "n_observed_valid": self.n_observed_valid,
            "n_simulated_missing": self.n_simulated_missing,
            "n_observed_missing": self.n_observed_missing,
            "simulated_kind": self.simulated_kind,
            "observed_kind": self.observed_kind,
            "alpha": self.alpha,
            "passed": self.passed,
            "calibrated": self.passed,
            "quantiles": list(self.quantiles),
            "n_bins": self.n_bins,
            "calibration_levels": list(self.calibration_levels),
            "calibration_tolerance": self.calibration_tolerance,
            "summary": _json_safe(self.summary_table().to_dict(orient="records")),
            "quantile_comparison": _json_safe(
                self.quantile_table().to_dict(orient="records")
            ),
            "ks": {
                "statistic": _safe_float(self.ks_statistic),
                "pvalue": _safe_float(self.ks_pvalue),
                "passed": self.ks_passed,
            },
            "anderson_darling": {
                "statistic": _safe_float(self.anderson_darling_statistic),
                "pvalue": _safe_float(self.anderson_darling_pvalue),
                "passed": self.anderson_darling_passed,
            },
            "discrete_chi_square": {
                "statistic": _safe_float(self.discrete_chi_square_statistic),
                "pvalue": _safe_float(self.discrete_chi_square_pvalue),
                "passed": self.discrete_chi_square_passed,
                "bins": self.discrete_chi_square_bins,
                "dof": self.discrete_chi_square_dof,
            },
            "pit": {
                "values": [_safe_float(value) for value in self.pit_values],
                "anderson_darling_statistic": _safe_float(
                    self.pit_anderson_darling_statistic
                ),
                "uniformity_ks": {
                    "statistic": _safe_float(self.pit_uniformity_ks_statistic),
                    "pvalue": _safe_float(self.pit_uniformity_ks_pvalue),
                    "passed": self.pit_uniformity_passed,
                },
                "chi_square": {
                    "statistic": _safe_float(self.pit_chi_square_statistic),
                    "pvalue": _safe_float(self.pit_chi_square_pvalue),
                    "passed": self.pit_chi_square_passed,
                    "bins": self.pit_chi_square_bins,
                    "dof": self.pit_chi_square_dof,
                },
                "table": _json_safe(self.pit_table().to_dict(orient="records")),
            },
            "calibration": {
                "max_abs_deviation": _safe_float(self.calibration_max_abs_deviation),
                "mean_abs_deviation": _safe_float(self.calibration_mean_abs_deviation),
                "rmse": _safe_float(self.calibration_rmse),
                "tolerance": self.calibration_tolerance,
                "passed": self.calibration_passed,
                "table": _json_safe(self.calibration_table().to_dict(orient="records")),
            },
            "scores": {
                "crps": _safe_float(self.crps),
                "log_score": _safe_float(self.log_score),
                "log_score_method": self.log_score_method,
            },
            "out_of_support_count": self.out_of_support_count,
            "ties_present": self.ties_present,
            "warnings": list(self.warnings),
            "config": _json_safe(self.config),
            "metadata": _json_safe(self.metadata),
        }

    to_manifest = to_dict

    def to_json(self, **kwargs: Any) -> str:
        """Serialize the diagnostics to JSON."""
        return json.dumps(self.to_dict(), **kwargs)

    def to_records(self) -> list[dict[str, Any]]:
        """Return summary comparison rows as dictionaries."""
        return self.summary_table().to_dict(orient="records")

    def to_dataframe(self, table: str = "summary", **kwargs: Any) -> pd.DataFrame:
        """Return a named comparison table (summary, quantiles, pit or calibration)."""
        key = table.strip().lower().replace("_", "-")
        if key in {"summary", "summary-comparison"}:
            return self.summary_table()
        if key in {"quantile", "quantiles", "quantile-comparison"}:
            return self.quantile_table(**kwargs)
        if key in {"pit", "pit-histogram"}:
            return self.pit_table(**kwargs)
        if key in {"calibration", "calibration-curve"}:
            return self.calibration_table(**kwargs)
        raise InvalidParameterError(
            f"Unknown comparison table {table!r}; use 'summary', 'quantiles', "
            "'pit' or 'calibration'."
        )

    to_df = to_dataframe
    to_frame = to_dataframe

    @property
    def dataframe(self) -> pd.DataFrame:
        return self.summary_table()

    table = dataframe

    def plot_pit(
        self,
        *,
        bins: int | None = None,
        ax: Any = None,
        save_path: Any = None,
        config: Any = None,
        theme: Any = None,
        close: bool = False,
        save_kwargs: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Figure:
        """Plot a PIT histogram with the uniform reference density."""
        from .visualization import (
            _add_legend,
            _apply_titles,
            _consume_save_alias,
            _finalize_figure,
            _new_figure_and_axes,
            _resolve_config,
        )

        options = dict(kwargs)
        save_path = _consume_save_alias(save_path, options)
        resolved = _resolve_config(config, theme, self.name, options)
        figure, axes = _new_figure_and_axes(resolved, ax)
        n_bins = self.n_bins if bins is None else _validate_n_bins(bins)
        theme_obj = resolved.theme
        hist_options = {
            "bins": n_bins,
            "range": (0.0, 1.0),
            "density": True,
            "color": resolved.color or theme_obj.color(0),
            "alpha": resolved.alpha,
            "edgecolor": theme_obj.axes_facecolor,
            "linewidth": 0.6,
        }
        hist_options.update(options)
        axes.hist(np.asarray(self.pit_values, dtype=float), **hist_options)
        axes.axhline(
            1.0,
            color=theme_obj.color(1),
            linestyle="--",
            linewidth=resolved.line_width or theme_obj.line_width,
            label="Uniform(0, 1)",
        )
        axes.set_xlim(0.0, 1.0)
        _apply_titles(
            axes,
            resolved,
            default_title=(
                f"PIT histogram: {self.name}" if self.name else "PIT histogram"
            ),
            default_xlabel="Probability integral transform",
            default_ylabel="Density",
        )
        _add_legend(axes, resolved)
        return _finalize_figure(
            figure,
            save_path=save_path,
            save_kwargs=save_kwargs,
            close=close,
        )

    def plot_calibration(
        self,
        *,
        levels: Sequence[float] | None = None,
        ax: Any = None,
        save_path: Any = None,
        config: Any = None,
        theme: Any = None,
        close: bool = False,
        save_kwargs: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Figure:
        """Plot nominal vs empirical calibration probabilities."""
        from .visualization import (
            _add_legend,
            _apply_titles,
            _consume_save_alias,
            _finalize_figure,
            _new_figure_and_axes,
            _resolve_config,
        )

        options = dict(kwargs)
        save_path = _consume_save_alias(save_path, options)
        resolved = _resolve_config(config, theme, self.name, options)
        figure, axes = _new_figure_and_axes(resolved, ax)
        table = self.calibration_table(levels)
        theme_obj = resolved.theme
        line_width = resolved.line_width or theme_obj.line_width
        axes.plot(
            [0.0, 1.0],
            [0.0, 1.0],
            color=theme_obj.color(4),
            linestyle="--",
            linewidth=1.2,
            label="Perfect calibration",
        )
        curve_options = {
            "color": resolved.color or theme_obj.color(0),
            "linestyle": "-",
            "linewidth": line_width,
            "marker": "o",
            "label": "Empirical calibration",
        }
        curve_options.update(options)
        axes.plot(
            table["nominal"],
            table["empirical"],
            **curve_options,
        )
        axes.set_xlim(0.0, 1.0)
        axes.set_ylim(0.0, 1.0)
        _apply_titles(
            axes,
            resolved,
            default_title=(
                f"Calibration curve: {self.name}" if self.name else "Calibration curve"
            ),
            default_xlabel="Nominal probability",
            default_ylabel="Empirical probability",
        )
        _add_legend(axes, resolved)
        return _finalize_figure(
            figure,
            save_path=save_path,
            save_kwargs=save_kwargs,
            close=close,
        )

    def plot_cdf_comparison(
        self,
        *,
        ax: Any = None,
        save_path: Any = None,
        config: Any = None,
        theme: Any = None,
        close: bool = False,
        save_kwargs: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Figure:
        """Plot simulated vs observed empirical CDF curves."""
        from .visualization import (
            _add_legend,
            _apply_titles,
            _consume_save_alias,
            _finalize_figure,
            _new_figure_and_axes,
            _resolve_config,
        )

        options = dict(kwargs)
        save_path = _consume_save_alias(save_path, options)
        resolved = _resolve_config(config, theme, self.name, options)
        figure, axes = _new_figure_and_axes(resolved, ax)
        theme_obj = resolved.theme
        line_width = resolved.line_width or theme_obj.line_width
        for index, (label, values) in enumerate(
            (
                ("Simulated", np.asarray(self.simulated, dtype=float)),
                ("Observed", np.asarray(self.observed, dtype=float)),
            )
        ):
            ordered = np.sort(values)
            cdf = np.arange(1, ordered.size + 1) / ordered.size
            step_options = {
                "where": "post",
                "color": resolved.color
                if index == 0 and resolved.color
                else theme_obj.color(index),
                "linewidth": line_width,
                "label": label,
            }
            step_options.update(options)
            axes.step(ordered, cdf, **step_options)
        axes.set_ylim(0.0, 1.05)
        _apply_titles(
            axes,
            resolved,
            default_title=(
                f"CDF comparison: {self.name}"
                if self.name
                else "Simulated vs observed CDF"
            ),
            default_xlabel=self.name or "Value",
            default_ylabel="Cumulative probability",
        )
        _add_legend(axes, resolved)
        return _finalize_figure(
            figure,
            save_path=save_path,
            save_kwargs=save_kwargs,
            close=close,
        )

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        frame = self.summary_table()
        if hasattr(frame, name):
            return getattr(frame, name)
        raise AttributeError(name)

    def __repr__(self) -> str:
        return (
            f"ComparisonResult(name={self.name!r}, n_simulated={self.n_simulated!r}, "
            f"n_observed={self.n_observed!r}, passed={self.passed!r})"
        )


def compare_simulated_observed(
    simulated: Any,
    observed: Any,
    *,
    name: str | None = None,
    quantiles: Sequence[float] | float | None = None,
    n_bins: int = 10,
    calibration_levels: Sequence[float] | None = None,
    calibration_tolerance: float = 0.15,
    alpha: float = 0.05,
    metadata: Mapping[str, Any] | None = None,
) -> ComparisonResult:
    """Compare simulated output samples with observed data.

    Parameters
    ----------
    simulated : array-like, pandas Series or one-column DataFrame
        Simulated output sample.
    observed : array-like, pandas Series or one-column DataFrame
        Observed sample to validate against the simulated distribution.
    name : str, optional
        Output/metric name used in labels and titles.
    quantiles : sequence of float or float, optional
        Quantile levels as fractions in [0, 1] or percentages in [0, 100].
        Defaults to 5th, 25th, 50th, 75th and 95th percentiles.
    n_bins : int, default 10
        Number of equal-width PIT histogram/chi-square bins.
    calibration_levels : sequence of float, optional
        Nominal probabilities used for the calibration curve table.
    calibration_tolerance : float, default 0.15
        Maximum absolute calibration-curve deviation accepted by the
        calibration check.
    alpha : float, default 0.05
        Significance level for KS, Anderson-Darling and PIT uniformity tests.
    metadata : mapping, optional
        Extra JSON-friendly metadata recorded on the result.

    Returns
    -------
    ComparisonResult
        Structured deterministic comparison diagnostics, tables and warnings.
    """
    name_value = None if name is None else str(name)
    normalized_quantiles = _normalize_percentiles(quantiles)
    if not normalized_quantiles:
        normalized_quantiles = DEFAULT_QUANTILES
    n_bins_value = _validate_n_bins(n_bins, "n_bins")
    levels = _validate_calibration_levels(calibration_levels)
    alpha_value = _validate_alpha(alpha)
    if isinstance(calibration_tolerance, bool) or not isinstance(
        calibration_tolerance, numbers.Real
    ):
        raise InvalidParameterError("calibration_tolerance must be a real number.")
    tolerance = float(calibration_tolerance)
    if not math.isfinite(tolerance) or tolerance < 0.0:
        raise InvalidParameterError(
            "calibration_tolerance must be finite and non-negative."
        )
    if metadata is not None and not isinstance(metadata, Mapping):
        raise InvalidParameterError("metadata must be a mapping or None.")

    simulated_array, simulated_kind, simulated_dropped, simulated_total = (
        _coerce_sample(simulated, label="simulated sample")
    )
    observed_array, observed_kind, observed_dropped, observed_total = _coerce_sample(
        observed,
        label="observed sample",
    )
    warnings_list: list[str] = []
    if simulated_dropped:
        warnings_list.append(
            f"Excluded {simulated_dropped} non-finite simulated observation(s)."
        )
    if observed_dropped:
        warnings_list.append(
            f"Excluded {observed_dropped} non-finite observed observation(s)."
        )
    if observed_kind == "boolean" or simulated_kind == "boolean":
        warnings_list.append(
            "Boolean observations are treated as 0/1 values; calibration and "
            "goodness-of-fit tests are approximate for discrete data."
        )
    elif observed_kind == "discrete" or simulated_kind == "discrete":
        warnings_list.append(
            "Discrete observations produce ties; KS/Anderson-Darling p-values "
            "are approximate and PIT values are discrete."
        )
    ties_present = bool(
        np.unique(simulated_array).size < simulated_array.size
        or np.unique(observed_array).size < observed_array.size
    )
    if ties_present:
        warnings_list.append(
            "Ties are present in simulated or observed observations; KS and "
            "Anderson-Darling p-values are approximate and PIT uses mid-ranks."
        )
    if observed_array.size < 10 or simulated_array.size < 10:
        warnings_list.append(
            "Small sample size: calibration and goodness-of-fit diagnostics "
            "have limited power and unstable p-values."
        )
    if simulated_array.size < 2:
        warnings_list.append(
            "Simulated sample has fewer than two observations; ensemble PIT, "
            "CRPS and scoring diagnostics are highly approximate."
        )
    out_of_support_mask = (observed_array < float(np.min(simulated_array))) | (
        observed_array > float(np.max(simulated_array))
    )
    out_of_support_count = int(np.sum(out_of_support_mask))
    if out_of_support_count:
        warnings_list.append(
            f"{out_of_support_count} observed observation(s) lie outside the "
            "simulated sample support [min(simulated), max(simulated)]."
        )
    if np.unique(simulated_array).size == 1:
        warnings_list.append(
            "Simulated sample is constant; calibration tests may be degenerate."
        )

    summary_metrics = _summary_comparison(
        simulated_array,
        observed_array,
        normalized_quantiles,
    )

    ks_statistic = ks_pvalue = None
    ks_passed = None
    try:
        ks_result = stats.ks_2samp(simulated_array, observed_array)
        ks_statistic = float(ks_result.statistic)
        ks_pvalue = float(ks_result.pvalue)
        ks_passed = bool(ks_pvalue >= alpha_value)
    except (TypeError, ValueError) as exc:
        warnings_list.append(f"KS test unavailable: {exc}.")
    if ks_passed is False:
        warnings_list.append(
            f"KS test rejects equality at alpha={alpha_value:g} "
            f"(statistic={ks_statistic:.4g}, pvalue={ks_pvalue:.4g})."
        )

    ad_statistic = ad_pvalue = None
    ad_passed = None
    try:
        with _warnings.catch_warnings():
            _warnings.simplefilter("ignore")
            ad_result = stats.anderson_ksamp([simulated_array, observed_array])
        ad_statistic = float(ad_result.statistic)
        ad_pvalue = float(ad_result.significance_level)
        ad_passed = bool(ad_pvalue >= alpha_value)
    except (TypeError, ValueError) as exc:
        warnings_list.append(f"Anderson-Darling test unavailable: {exc}.")
    if ad_passed is False:
        warnings_list.append(
            f"Anderson-Darling test rejects equality at alpha={alpha_value:g} "
            f"(statistic={ad_statistic:.4g}, pvalue={ad_pvalue:.4g})."
        )

    is_discrete = simulated_kind in {"boolean", "discrete"} or observed_kind in {
        "boolean",
        "discrete",
    }
    discrete_statistic = discrete_pvalue = None
    discrete_passed = None
    discrete_bins = discrete_dof = None
    if is_discrete:
        (
            discrete_statistic,
            discrete_pvalue,
            discrete_passed,
            discrete_bins,
            discrete_dof,
            discrete_warnings,
        ) = _discrete_chi_square(simulated_array, observed_array)
        warnings_list.extend(discrete_warnings)
        if discrete_statistic is not None:
            discrete_passed = bool(discrete_pvalue >= alpha_value)
            if discrete_passed is False:
                warnings_list.append(
                    "Discrete goodness-of-fit chi-square test rejects equality "
                    f"at alpha={alpha_value:g} (statistic={discrete_statistic:.4g}, "
                    f"pvalue={discrete_pvalue:.4g})."
                )
        warnings_list.append(
            "Continuous PIT uniformity/calibration tests are approximate for "
            "discrete/boolean data; use the discrete goodness-of-fit diagnostic "
            "for the overall calibration decision."
        )

    pit = probability_integral_transform(simulated_array, observed_array)
    pit_tuple = tuple(float(value) for value in pit)
    pit_ad_statistic: float | None = None
    try:
        pit_ad_statistic = float(_anderson_darling_statistic(pit, Uniform(0.0, 1.0)))
    except Exception as exc:  # pragma: no cover - defensive
        warnings_list.append(f"PIT Anderson-Darling statistic unavailable: {exc}.")

    pit_ks_statistic = pit_ks_pvalue = None
    pit_ks_passed = None
    try:
        pit_ks = stats.kstest(pit, "uniform")
        pit_ks_statistic = float(pit_ks.statistic)
        pit_ks_pvalue = float(pit_ks.pvalue)
        pit_ks_passed = bool(pit_ks_pvalue >= alpha_value)
    except (TypeError, ValueError) as exc:
        warnings_list.append(f"PIT uniformity KS test unavailable: {exc}.")
    if pit_ks_passed is False:
        warnings_list.append(
            f"PIT uniformity KS test rejects uniformity at alpha={alpha_value:g} "
            f"(statistic={pit_ks_statistic:.4g}, pvalue={pit_ks_pvalue:.4g})."
        )

    pit_chi_statistic = pit_chi_pvalue = None
    pit_chi_passed = None
    pit_chi_dof = None
    expected_per_bin = observed_array.size / n_bins_value
    if expected_per_bin < 5.0:
        warnings_list.append(
            "PIT chi-square test skipped: fewer than 5 expected observations "
            f"per bin ({observed_array.size} observations, {n_bins_value} bins)."
        )
    else:
        counts, _ = np.histogram(pit, bins=n_bins_value, range=(0.0, 1.0))
        expected = np.full(n_bins_value, expected_per_bin, dtype=float)
        chi_result = stats.chisquare(counts, expected)
        pit_chi_statistic = float(chi_result.statistic)
        pit_chi_pvalue = float(chi_result.pvalue)
        pit_chi_dof = int(n_bins_value - 1)
        pit_chi_passed = bool(pit_chi_pvalue >= alpha_value)
        if pit_chi_passed is False:
            warnings_list.append(
                f"PIT chi-square test rejects uniformity at alpha={alpha_value:g} "
                f"(statistic={pit_chi_statistic:.4g}, pvalue={pit_chi_pvalue:.4g})."
            )

    calibration_rows = _calibration_rows(pit, levels)
    calibration_metrics = _calibration_metrics(calibration_rows)
    calibration_passed = bool(
        calibration_metrics["max_abs_deviation"] is not None
        and calibration_metrics["max_abs_deviation"] <= tolerance
    )
    if not calibration_passed:
        warnings_list.append(
            f"Calibration curve maximum absolute deviation "
            f"{calibration_metrics['max_abs_deviation']:.4g} exceeds tolerance "
            f"{tolerance:g}."
        )

    crps = _empirical_crps(simulated_array, observed_array)
    log_score: float | None
    log_score_method: str | None = None
    if simulated_kind in {"boolean", "discrete"} or observed_kind in {
        "boolean",
        "discrete",
    }:
        log_score = None
        score_warnings = [
            "Log score unavailable for discrete/boolean samples; use CRPS or "
            "a parametric discrete pmf."
        ]
        warnings_list.extend(score_warnings)
    else:
        log_score, score_warnings = _kde_log_score(simulated_array, observed_array)
        warnings_list.extend(score_warnings)
        if log_score is not None:
            log_score_method = "gaussian_kde"

    if is_discrete:
        if discrete_passed is not None:
            passed = bool(discrete_passed)
        elif ks_passed is not None:
            passed = bool(ks_passed)
        else:
            passed = False
    else:
        test_decisions = [
            decision
            for decision in (
                ks_passed,
                ad_passed,
                pit_ks_passed,
                pit_chi_passed,
            )
            if decision is not None
        ]
        passed = bool(
            calibration_passed and all(test_decisions)
            if test_decisions
            else calibration_passed
        )
    config = {
        "alpha": alpha_value,
        "quantiles": list(normalized_quantiles),
        "n_bins": n_bins_value,
        "calibration_levels": list(levels),
        "calibration_tolerance": tolerance,
    }
    return ComparisonResult(
        name=name_value,
        n_simulated=simulated_total,
        n_observed=observed_total,
        n_simulated_valid=int(simulated_array.size),
        n_observed_valid=int(observed_array.size),
        n_simulated_missing=simulated_dropped,
        n_observed_missing=observed_dropped,
        simulated_kind=simulated_kind,
        observed_kind=observed_kind,
        alpha=alpha_value,
        quantiles=tuple(float(item) for item in normalized_quantiles),
        n_bins=n_bins_value,
        calibration_levels=levels,
        calibration_tolerance=tolerance,
        summary_metrics=summary_metrics,
        pit_values=pit_tuple,
        ks_statistic=ks_statistic,
        ks_pvalue=ks_pvalue,
        ks_passed=ks_passed,
        anderson_darling_statistic=ad_statistic,
        anderson_darling_pvalue=ad_pvalue,
        anderson_darling_passed=ad_passed,
        discrete_chi_square_statistic=discrete_statistic,
        discrete_chi_square_pvalue=discrete_pvalue,
        discrete_chi_square_passed=discrete_passed,
        discrete_chi_square_bins=discrete_bins,
        discrete_chi_square_dof=discrete_dof,
        pit_anderson_darling_statistic=pit_ad_statistic,
        pit_uniformity_ks_statistic=pit_ks_statistic,
        pit_uniformity_ks_pvalue=pit_ks_pvalue,
        pit_uniformity_passed=pit_ks_passed,
        pit_chi_square_statistic=pit_chi_statistic,
        pit_chi_square_pvalue=pit_chi_pvalue,
        pit_chi_square_passed=pit_chi_passed,
        pit_chi_square_bins=n_bins_value if pit_chi_statistic is not None else None,
        pit_chi_square_dof=pit_chi_dof,
        calibration_max_abs_deviation=calibration_metrics["max_abs_deviation"],
        calibration_mean_abs_deviation=calibration_metrics["mean_abs_deviation"],
        calibration_rmse=calibration_metrics["rmse"],
        calibration_passed=calibration_passed,
        crps=crps,
        log_score=log_score,
        log_score_method=log_score_method,
        passed=passed,
        out_of_support_count=out_of_support_count,
        ties_present=ties_present,
        warnings=tuple(warnings_list),
        config=config,
        metadata=dict(metadata or {}),
        simulated=tuple(float(value) for value in simulated_array),
        observed=tuple(float(value) for value in observed_array),
    )


compare_samples = compare_simulated_observed
compare_simulation_to_observed = compare_simulated_observed
compare_to_observed = compare_simulated_observed
simulated_vs_observed = compare_simulated_observed
backtest = compare_simulated_observed
CalibrationResult = ComparisonResult
BacktestResult = ComparisonResult
