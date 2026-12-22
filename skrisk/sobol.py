"""Global variance-based sensitivity analysis with Sobol indices.

First-order (main-effect) indices are estimated with the Saltelli estimator
and total-effect indices with the Jansen estimator using the Saltelli matrix
design (matrices ``A`` and ``B`` plus ``d`` mixed matrices ``A_B^i``).  The
total number of model evaluations for ``N`` base rows and ``d`` factors is
``N * (d + 2)``.

By default the base design is generated in ``2d`` dimensions with a scrambled
Sobol sequence via :mod:`scipy.stats.qmc`, using a deterministic seed stream
derived from the model seed (or an explicit ``seed``).  The design can also
use Halton, LHS or plain Monte Carlo sampling.  Monte Carlo bootstrap
resampling provides standard errors and confidence intervals, and estimates
over increasing prefixes of the base rows provide convergence diagnostics.

The implementation assumes independent uncertain input factors and a scalar,
finite numeric output.  Models with declared input correlations or stochastic
row-wise RNG calls produce explicit warnings because those effects violate the
independent-factor Sobol variance decomposition.  Distribution nodes excluded
through an explicit ``factors`` subset are held at their median value.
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

from .callables import uses_injected_rng
from .engine import SimulationRunner
from .exceptions import InvalidParameterError
from .rng import RNG_SCHEME_VERSION, sampling_rng
from .sampling import (
    Sampler,
    get_sampler,
    inverse_cdf_transform,
    normalize_sampler,
)

__all__ = [
    "SobolConvergence",
    "SobolIndex",
    "SobolResult",
    "global_sensitivity",
    "sobol",
    "sobol_indices",
    "sobol_sensitivity",
]

_DEFAULT_NSIM = 1024
_DEFAULT_N_BOOTSTRAP = 200
_DEFAULT_CONFIDENCE_LEVEL = 0.95
_ESTIMATORS = {
    "first_order": "Saltelli",
    "total_effect": "Jansen",
    "design": "Saltelli A/B/AB_i",
}


def _positive_int(value: Any, name: str) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, numbers.Integral)
        or int(value) <= 0
    ):
        raise InvalidParameterError(f"{name} must be a positive integer.")
    return int(value)


def _non_negative_int(value: Any, name: str) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, numbers.Integral)
        or int(value) < 0
    ):
        raise InvalidParameterError(f"{name} must be a non-negative integer.")
    return int(value)


def _normalize_confidence_level(confidence_level: Any) -> float:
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


def _safe_float(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _json_safe(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, np.random.SeedSequence):
        return {
            "entropy": _json_safe(value.entropy),
            "spawn_key": _json_safe(list(value.spawn_key)),
            "pool_size": value.pool_size,
        }
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.ndarray):
        return [_json_safe(item) for item in value.tolist()]
    return value


def _output_name(model: Any, output: str | None) -> str:
    if output is None:
        outputs = tuple(getattr(model, "output_names", ()) or ())
        if len(outputs) == 1:
            return outputs[0]
        if not outputs:
            raise InvalidParameterError(
                "Model has no output nodes; specify an output node for Sobol analysis."
            )
        raise InvalidParameterError(
            "Model has multiple outputs; specify output=... for Sobol analysis "
            f"(available: {', '.join(outputs)})."
        )
    if not isinstance(output, str) or output not in model._nodes:
        available = ", ".join(
            name for name, spec in model._nodes.items() if spec.node_type == "output"
        )
        raise KeyError(
            f"Unknown output node {output!r}; available outputs: {available}."
        )
    return output


def _ancestors(model: Any, node_name: str) -> set[str]:
    seen: set[str] = set()
    stack = [node_name]
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        spec = model._nodes.get(name)
        if spec is None:
            continue
        for dependency in model._dependency_names(spec):
            if dependency in model._nodes:
                stack.append(dependency)
    return seen


def _select_factors(
    model: Any,
    output: str,
    factors: Sequence[str] | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    nodes = model._nodes
    ancestors = _ancestors(model, output)
    default_factors = tuple(
        name
        for name, spec in nodes.items()
        if spec.node_type == "distribution" and name in ancestors
    )
    if factors is None:
        selected = default_factors
    elif isinstance(factors, str):
        selected = (factors,)
    elif isinstance(factors, Sequence) and not isinstance(factors, (bytes, bytearray)):
        selected = tuple(factors)
    else:
        raise InvalidParameterError(
            "factors must be a node name, a sequence of node names or None."
        )
    if not selected:
        raise InvalidParameterError(
            "Sobol analysis requires at least one distribution factor."
        )
    deduplicated: list[str] = []
    for name in selected:
        if not isinstance(name, str) or name not in nodes:
            raise KeyError(
                f"Unknown Sobol factor {name!r}; distribution nodes: "
                f"{', '.join(name for name, spec in nodes.items() if spec.node_type == 'distribution')}."
            )
        if nodes[name].node_type != "distribution":
            raise InvalidParameterError(
                f"Sobol factor {name!r} must be a distribution node "
                f"(got node type {nodes[name].node_type!r})."
            )
        if name == output:
            raise InvalidParameterError(
                f"Output node {output!r} cannot also be a Sobol factor."
            )
        if name not in deduplicated:
            deduplicated.append(name)
    return tuple(deduplicated), default_factors


def _model_metadata(model: Any) -> dict[str, Any]:
    metadata = getattr(model, "metadata", None)
    return dict(metadata) if isinstance(metadata, Mapping) else {}


def _resolve_label(name: str, labels: Mapping[str, str] | None) -> str:
    if isinstance(labels, Mapping) and labels.get(name) is not None:
        return str(labels[name])
    return name


def _resolve_unit(
    model: Any,
    name: str,
    units: Mapping[str, str] | None,
) -> str | None:
    if isinstance(units, Mapping) and units.get(name) is not None:
        return str(units[name])
    metadata = _model_metadata(model)
    model_units = metadata.get("units")
    if isinstance(model_units, Mapping) and model_units.get(name) is not None:
        return str(model_units[name])
    node_units = metadata.get("node_units")
    if isinstance(node_units, Mapping) and node_units.get(name) is not None:
        return str(node_units[name])
    if isinstance(metadata.get("unit"), str):
        return str(metadata["unit"])
    return None


@dataclass(frozen=True)
class SobolIndex:
    """Global Sobol sensitivity estimates for one input factor."""

    factor: str
    first_order: float | None
    total_effect: float | None
    first_order_std_error: float | None = None
    total_effect_std_error: float | None = None
    first_order_ci_low: float | None = None
    first_order_ci_high: float | None = None
    total_effect_ci_low: float | None = None
    total_effect_ci_high: float | None = None
    label: str = ""
    unit: str | None = None
    description: str = ""

    def __post_init__(self) -> None:
        if not self.label:
            object.__setattr__(self, "label", self.factor)

    @property
    def s1(self) -> float | None:
        """Alias for :attr:`first_order`."""
        return self.first_order

    @property
    def S1(self) -> float | None:
        """Alias for :attr:`first_order`."""
        return self.first_order

    @property
    def st(self) -> float | None:
        """Alias for :attr:`total_effect`."""
        return self.total_effect

    @property
    def ST(self) -> float | None:
        """Alias for :attr:`total_effect`."""
        return self.total_effect

    @property
    def interaction_effect(self) -> float | None:
        """Difference ``total_effect - first_order`` (higher-order share)."""
        if self.first_order is None or self.total_effect is None:
            return None
        return float(self.total_effect - self.first_order)

    def to_dict(self) -> dict[str, Any]:
        """Serialize this factor's estimates to a JSON-friendly mapping."""
        return {
            "factor": self.factor,
            "label": self.label,
            "unit": self.unit,
            "description": self.description,
            "first_order": _safe_float(self.first_order),
            "total_effect": _safe_float(self.total_effect),
            "interaction_effect": _safe_float(self.interaction_effect),
            "S1": _safe_float(self.first_order),
            "ST": _safe_float(self.total_effect),
            "first_order_std_error": _safe_float(self.first_order_std_error),
            "total_effect_std_error": _safe_float(self.total_effect_std_error),
            "first_order_ci_low": _safe_float(self.first_order_ci_low),
            "first_order_ci_high": _safe_float(self.first_order_ci_high),
            "total_effect_ci_low": _safe_float(self.total_effect_ci_low),
            "total_effect_ci_high": _safe_float(self.total_effect_ci_high),
        }


@dataclass(frozen=True)
class SobolConvergence:
    """Sobol estimates at one base-sample budget checkpoint."""

    n_base: int
    n_evaluations: int
    variance: float
    first_order: dict[str, float]
    total_effect: dict[str, float]
    max_abs_first_order_change: float | None = None
    max_abs_total_effect_change: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize this convergence checkpoint."""
        return {
            "n_base": self.n_base,
            "n_evaluations": self.n_evaluations,
            "variance": _safe_float(self.variance),
            "first_order": {
                name: _safe_float(value) for name, value in self.first_order.items()
            },
            "total_effect": {
                name: _safe_float(value) for name, value in self.total_effect.items()
            },
            "max_abs_first_order_change": _safe_float(self.max_abs_first_order_change),
            "max_abs_total_effect_change": _safe_float(
                self.max_abs_total_effect_change
            ),
        }


class SobolResult(Mapping[str, SobolIndex]):
    """Structured global Sobol sensitivity analysis result."""

    def __init__(
        self,
        *,
        output: str,
        factors: Sequence[str],
        indices: Mapping[str, SobolIndex],
        nsim: int,
        n_evaluations: int,
        mean: float,
        variance: float,
        sampling_method: str,
        scramble: bool | None,
        seed: Any,
        confidence_level: float,
        n_bootstrap: int,
        convergence: Sequence[SobolConvergence],
        warnings: Sequence[str] = (),
        output_label: str = "",
        output_unit: str | None = None,
        output_description: str = "",
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        self.output = output
        self.factors = tuple(factors)
        self.indices = dict(indices)
        self.nsim = int(nsim)
        self.n_base = int(nsim)
        self.n_evaluations = int(n_evaluations)
        self.mean = float(mean)
        self.variance = float(variance)
        self.sampling_method = sampling_method
        self.scramble = scramble
        self.seed = seed
        self.confidence_level = confidence_level
        self.n_bootstrap = n_bootstrap
        self.estimators = dict(_ESTIMATORS)
        self.method = sampling_method
        self.convergence = tuple(convergence)
        self.warnings = tuple(str(item) for item in warnings)
        self.output_label = output_label or output
        self.output_unit = output_unit
        self.output_description = output_description
        self.metadata = dict(metadata or {})
        self.rng_scheme_version = RNG_SCHEME_VERSION

    def __getitem__(self, key: str) -> SobolIndex:
        return self.indices[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.factors)

    def __len__(self) -> int:
        return len(self.factors)

    @property
    def n_factors(self) -> int:
        """Number of analyzed input factors."""
        return len(self.factors)

    @property
    def sampling_config(self) -> dict[str, Any]:
        """Sampling configuration used for the Saltelli design."""
        data: dict[str, Any] = {"method": self.sampling_method}
        if self.scramble is not None:
            data["scramble"] = self.scramble
            data["randomized"] = self.scramble
        return data

    @property
    def first_order(self) -> dict[str, float | None]:
        """Mapping of factor name to first-order Sobol index."""
        return {name: self.indices[name].first_order for name in self.factors}

    @property
    def total_effect(self) -> dict[str, float | None]:
        """Mapping of factor name to total-effect Sobol index."""
        return {name: self.indices[name].total_effect for name in self.factors}

    @property
    def s1(self) -> dict[str, float | None]:
        """Alias for :attr:`first_order`."""
        return self.first_order

    @property
    def S1(self) -> dict[str, float | None]:
        """Alias for :attr:`first_order`."""
        return self.first_order

    @property
    def st(self) -> dict[str, float | None]:
        """Alias for :attr:`total_effect`."""
        return self.total_effect

    @property
    def ST(self) -> dict[str, float | None]:
        """Alias for :attr:`total_effect`."""
        return self.total_effect

    @property
    def config(self) -> dict[str, Any]:
        """Sampling and estimator configuration summary."""
        return {
            "output": self.output,
            "factors": list(self.factors),
            "nsim": self.nsim,
            "n_evaluations": self.n_evaluations,
            "sampling_method": self.sampling_method,
            "scramble": self.scramble,
            "confidence_level": self.confidence_level,
            "n_bootstrap": self.n_bootstrap,
            "estimators": dict(self.estimators),
        }

    def ranking(
        self,
        metric: str = "total_effect",
        *,
        descending: bool = True,
    ) -> tuple[str, ...]:
        """Return factor names sorted by a Sobol metric.

        Metrics ``first_order``/``s1``/``S1`` use only first-order indices;
        ``total_effect``/``st``/``ST`` use total-effect indices;
        ``interaction_effect`` uses ``ST - S1``.  Ranking uses absolute values
        (largest first by default) with factor-name tie breaking.
        """
        aliases = {
            "first_order": "first_order",
            "first": "first_order",
            "s1": "first_order",
            "S1": "first_order",
            "total_effect": "total_effect",
            "total": "total_effect",
            "st": "total_effect",
            "ST": "total_effect",
            "interaction_effect": "interaction_effect",
            "interaction": "interaction_effect",
        }
        if not isinstance(metric, str) or metric not in aliases:
            raise InvalidParameterError(
                f"Unknown ranking metric {metric!r}; use 'first_order', "
                "'total_effect' or 'interaction_effect'."
            )
        key = aliases[metric]
        values: dict[str, float] = {}
        for name in self.factors:
            row = self.indices[name]
            value = getattr(row, key)
            values[name] = abs(float(value)) if value is not None else -math.inf
        if descending:
            return tuple(sorted(self.factors, key=lambda name: (-values[name], name)))
        return tuple(sorted(self.factors, key=lambda name: (values[name], name)))

    def detailed_ranking(
        self,
        metric: str = "total_effect",
        *,
        descending: bool = True,
    ) -> tuple[SobolIndex, ...]:
        """Return ranked :class:`SobolIndex` objects."""
        return tuple(
            self.indices[name] for name in self.ranking(metric, descending=descending)
        )

    def to_dataframe(self) -> pd.DataFrame:
        """Return Sobol estimates as a pandas DataFrame indexed by factor."""
        rows = []
        for name in self.factors:
            row = self.indices[name].to_dict()
            rows.append(row)
        if not rows:
            return pd.DataFrame(
                columns=[
                    "factor",
                    "label",
                    "unit",
                    "description",
                    "first_order",
                    "total_effect",
                    "interaction_effect",
                    "S1",
                    "ST",
                ]
            )
        frame = pd.DataFrame(rows)
        return frame.set_index("factor", drop=False)

    def to_df(self) -> pd.DataFrame:
        """Alias for :meth:`to_dataframe`."""
        return self.to_dataframe()

    def to_frame(self) -> pd.DataFrame:
        """Alias for :meth:`to_dataframe`."""
        return self.to_dataframe()

    @property
    def dataframe(self) -> pd.DataFrame:
        """DataFrame view of the Sobol table."""
        return self.to_dataframe()

    table = dataframe

    def convergence_dataframe(self) -> pd.DataFrame:
        """Return convergence checkpoints in long (table) form."""
        rows = []
        for checkpoint in self.convergence:
            for name in self.factors:
                rows.append(
                    {
                        "n_base": checkpoint.n_base,
                        "n_evaluations": checkpoint.n_evaluations,
                        "factor": name,
                        "first_order": _safe_float(checkpoint.first_order.get(name)),
                        "total_effect": _safe_float(checkpoint.total_effect.get(name)),
                        "variance": _safe_float(checkpoint.variance),
                    }
                )
        if not rows:
            return pd.DataFrame(
                columns=[
                    "n_base",
                    "n_evaluations",
                    "factor",
                    "first_order",
                    "total_effect",
                    "variance",
                ]
            )
        return pd.DataFrame(rows)

    @property
    def convergence_table(self) -> pd.DataFrame:
        """DataFrame view of convergence checkpoints."""
        return self.convergence_dataframe()

    def to_dict(self, *, orient: str | None = None) -> dict[str, Any]:
        """Serialize Sobol estimates to a JSON-friendly dictionary."""
        if orient is not None:
            return self.to_dataframe().to_dict(orient=orient)
        return {name: self.indices[name].to_dict() for name in self.factors}

    def to_json(self, *, orient: str | None = None, **kwargs: Any) -> str:
        """Serialize Sobol estimates to JSON."""
        if orient is not None:
            return self.to_dataframe().to_json(orient=orient, **kwargs)
        return json.dumps(self.to_dict(), **kwargs)

    def to_records(self) -> list[dict[str, Any]]:
        """Return Sobol rows as a list of dictionaries."""
        return [self.indices[name].to_dict() for name in self.factors]

    def to_manifest(self) -> dict[str, Any]:
        """Return a JSON-friendly manifest of the Sobol run."""
        sampling: dict[str, Any] = {"method": self.sampling_method}
        if self.scramble is not None:
            sampling["scramble"] = self.scramble
            sampling["randomized"] = self.scramble
        return {
            "output": self.output,
            "factors": list(self.factors),
            "nsim": self.nsim,
            "n_evaluations": self.n_evaluations,
            "sampling_method": self.sampling_method,
            "sampler": self.sampling_method,
            "sampling": sampling,
            "scramble": self.scramble,
            "seed": _json_safe(self.seed),
            "rng_scheme_version": self.rng_scheme_version,
            "confidence_level": self.confidence_level,
            "n_bootstrap": self.n_bootstrap,
            "estimators": dict(self.estimators),
            "mean": _safe_float(self.mean),
            "variance": _safe_float(self.variance),
            "warnings": list(self.warnings),
            "convergence": [item.to_dict() for item in self.convergence],
        }

    manifest = to_manifest

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        frame = self.to_dataframe()
        if hasattr(frame, name):
            return getattr(frame, name)
        raise AttributeError(name)

    def __repr__(self) -> str:
        return (
            f"SobolResult(output={self.output!r}, factors={list(self.factors)!r}, "
            f"nsim={self.nsim!r}, sampling={self.sampling_method!r})"
        )


def _evaluate_output(
    model: Any,
    output: str,
    samples: Mapping[str, np.ndarray],
    nsim: int,
    seed: Any,
) -> np.ndarray:
    runner_result = SimulationRunner(
        model,
        nsim=nsim,
        seed=seed,
        distribution_samples=samples,
    ).run()
    raw = runner_result[output]
    array = np.asarray(raw)
    if array.ndim == 0:
        array = np.full(nsim, array.item())
    if array.ndim != 1 or array.shape[0] != nsim:
        raise InvalidParameterError(
            f"Sobol output node {output!r} must return a scalar or 1-D numeric "
            f"array of length {nsim}; got shape {array.shape}."
        )
    try:
        numeric = array.astype(float)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"Sobol analysis requires a numeric output; node {output!r} "
            f"could not be converted to float: {exc}"
        ) from exc
    if not np.all(np.isfinite(numeric)):
        raise InvalidParameterError(
            f"Sobol analysis requires finite numeric output values; node "
            f"{output!r} contains non-finite observations."
        )
    return numeric


def _estimate_indices(
    f_a: np.ndarray,
    f_b: np.ndarray,
    f_ab: Mapping[str, np.ndarray],
    variance: float,
) -> tuple[dict[str, float], dict[str, float]]:
    first: dict[str, float] = {}
    total: dict[str, float] = {}
    for name, mixed in f_ab.items():
        first[name] = float(np.mean(f_b * (mixed - f_a)) / variance)
        total[name] = float(0.5 * np.mean((f_a - mixed) ** 2) / variance)
    return first, total


def _bootstrap_statistics(
    f_a: np.ndarray,
    f_b: np.ndarray,
    mixed: np.ndarray,
    *,
    n_bootstrap: int,
    confidence_level: float,
    rng: np.random.Generator,
) -> tuple[
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
    float | None,
]:
    if n_bootstrap <= 0:
        return None, None, None, None, None, None
    n = f_a.shape[0]
    indices = rng.integers(0, n, size=(n_bootstrap, n))
    f_a_b = f_a[indices]
    f_b_b = f_b[indices]
    mixed_b = mixed[indices]
    combined = np.concatenate([f_a_b, f_b_b], axis=1)
    variance_b = np.var(combined, axis=1)
    valid = variance_b > 1e-15
    s1_samples = np.full(n_bootstrap, np.nan, dtype=float)
    st_samples = np.full(n_bootstrap, np.nan, dtype=float)
    if np.any(valid):
        numerator = np.mean(f_b_b * (mixed_b - f_a_b), axis=1)
        s1_samples[valid] = numerator[valid] / variance_b[valid]
        st_numerator = 0.5 * np.mean((f_a_b - mixed_b) ** 2, axis=1)
        st_samples[valid] = st_numerator[valid] / variance_b[valid]
    alpha = 1.0 - confidence_level
    lower_q = 100.0 * alpha / 2.0
    upper_q = 100.0 * (1.0 - alpha / 2.0)

    def summarize(samples: np.ndarray):
        finite = samples[np.isfinite(samples)]
        if finite.size == 0:
            return None, None, None
        std = float(np.std(finite, ddof=1)) if finite.size > 1 else None
        low = float(np.percentile(finite, lower_q))
        high = float(np.percentile(finite, upper_q))
        return std, low, high

    s1_std, s1_low, s1_high = summarize(s1_samples)
    st_std, st_low, st_high = summarize(st_samples)
    return s1_std, s1_low, s1_high, st_std, st_low, st_high


def _convergence_points(
    nsim: int,
    convergence_points: Sequence[int] | None,
) -> tuple[int, ...]:
    if convergence_points is None:
        if nsim < 8:
            return (nsim,)
        fractions = (0.25, 0.5, 0.75, 1.0)
        points = sorted(
            {
                max(2, int(round(nsim * fraction)))
                for fraction in fractions
                if max(2, int(round(nsim * fraction))) <= nsim
            }
        )
        if not points or points[-1] != nsim:
            points.append(nsim)
        return tuple(points)
    if isinstance(convergence_points, (str, bytes)) or not isinstance(
        convergence_points, Sequence
    ):
        raise InvalidParameterError(
            "convergence_points must be a sequence of positive integers."
        )
    if not convergence_points:
        raise InvalidParameterError(
            "convergence_points must contain at least one base sample size."
        )
    points = []
    for item in convergence_points:
        value = _positive_int(item, "convergence point")
        if value < 2:
            raise InvalidParameterError("convergence points must be at least 2.")
        if value > nsim:
            raise InvalidParameterError(
                f"convergence point {value} exceeds nsim={nsim}."
            )
        points.append(value)
    return tuple(sorted(set(points)))


def _warnings_for_model(
    model: Any,
    output: str,
    factors: tuple[str, ...],
    default_factors: tuple[str, ...],
) -> list[str]:
    warnings: list[str] = []
    selected = set(factors)
    correlations = getattr(model, "_correlations", ()) or ()
    affected_correlation = False
    for node_names, _matrix in correlations:
        if selected.intersection(node_names):
            affected_correlation = True
            break
    if affected_correlation:
        warnings.append(
            "Model defines correlated stochastic inputs; Sobol indices assume "
            "independent factors and do not attribute shared variance from "
            "input correlation."
        )
    row_rng_nodes = []
    for name, spec in model._nodes.items():
        if spec.node_type not in {"operation", "output"} or not spec.rowwise:
            continue
        try:
            operation = spec.resolve_operation()
            if uses_injected_rng(operation, spec.incoming_nodes, rowwise=True):
                row_rng_nodes.append(name)
        except Exception:  # noqa: BLE001 - validation handles bad operations
            continue
    if row_rng_nodes:
        warnings.append(
            "Row-wise stochastic node(s) "
            f"{', '.join(row_rng_nodes)} use injected RNG streams; random "
            "noise in these nodes can affect Sobol estimates."
        )
    held_factors = [name for name in default_factors if name not in selected]
    if held_factors:
        warnings.append(
            "Distribution factor(s) "
            f"{', '.join(held_factors)} were excluded from the explicit factors "
            "list and held at their median value (conditional Sobol analysis)."
        )
    non_ancestor = [name for name in factors if name not in set(default_factors)]
    if non_ancestor:
        warnings.append(
            "Selected factor(s) "
            f"{', '.join(non_ancestor)} are not ancestors of output {output!r}; "
            "their expected Sobol effect is zero."
        )
    if not set(default_factors).intersection(selected):
        warnings.append(
            f"No selected factor is an ancestor of output {output!r}; output "
            "is expected to be constant or independent of the requested factors."
        )
    return warnings


def sobol_indices(
    model: Any,
    output: str | None = None,
    *,
    factors: Sequence[str] | None = None,
    nsim: int = _DEFAULT_NSIM,
    seed: Any = None,
    sampling: Any = "sobol",
    scramble: bool = True,
    n_bootstrap: int = _DEFAULT_N_BOOTSTRAP,
    confidence_level: float = _DEFAULT_CONFIDENCE_LEVEL,
    convergence_points: Sequence[int] | None = None,
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
) -> SobolResult:
    """Estimate first-order and total-effect Sobol indices for a model output.

    Parameters
    ----------
    model : Model
        Validated or unvalidated model with distribution factors and an output.
    output : str, optional
        Output node to analyze. Optional when the model has exactly one output.
    factors : sequence of str, optional
        Distribution nodes to vary. Defaults to all distribution ancestors of
        the selected output; unselected distribution ancestors are held at
        their median value with a warning.
    nsim : int, default 1024
        Base sample size ``N``. Total model evaluations are
        ``N * (len(factors) + 2)``. Powers of two are recommended for Sobol QMC.
    seed : int, str, bytes or SeedSequence, optional
        Seed for the Saltelli design and deterministic bootstrap. Defaults to
        ``model.seed``.
    sampling : str, Sampler or mapping, default "sobol"
        Design sampler: scrambled Sobol (default), Halton, Latin Hypercube or
        Monte Carlo.
    scramble : bool, default True
        Whether QMC designs are scrambled.
    n_bootstrap : int, default 200
        Number of bootstrap resamples for standard errors and confidence
        intervals (0 disables uncertainty intervals).
    confidence_level : float, default 0.95
        Confidence level for bootstrap intervals.
    convergence_points : sequence of int, optional
        Base sample budgets at which to report convergence checkpoints. Must
        be at least 2 and at most ``nsim``.
    labels, units : mapping of str to str, optional
        Optional display labels/units for factors in tabular output.

    Returns
    -------
    SobolResult
        Mapping of factor names to :class:`SobolIndex` estimates, plus
        convergence checkpoints, warnings and DataFrame/JSON serialization.
    """
    if not hasattr(model, "_nodes") or not hasattr(model, "validate"):
        raise InvalidParameterError("sobol_indices expects a Model-compatible object.")
    report = model.validate()
    report.raise_for_errors()
    nsim = _positive_int(nsim, "nsim")
    if nsim < 2:
        raise InvalidParameterError(
            "nsim must be at least 2 for global Sobol sensitivity analysis."
        )
    n_bootstrap = _non_negative_int(n_bootstrap, "n_bootstrap")
    confidence_level = _normalize_confidence_level(confidence_level)
    output_name = _output_name(model, output)
    selected_factors, default_factors = _select_factors(model, output_name, factors)
    points = _convergence_points(nsim, convergence_points)

    if isinstance(sampling, Sampler) and scramble is True:
        sampler = sampling
    else:
        sampler = get_sampler(sampling, scramble=scramble)
    if not isinstance(sampler, Sampler):
        sampler = normalize_sampler(sampler)

    effective_seed = model.seed if seed is None else seed
    # Validate seed early through the derived stream helper.
    design = sampler.sample_unit_hypercube(
        2 * len(selected_factors),
        nsim,
        effective_seed,
        identifier=f"sobol_indices:{output_name}",
    )
    uniform_a = design[:, : len(selected_factors)]
    uniform_b = design[:, len(selected_factors) :]

    nodes = model._nodes
    normalized_distributions: dict[str, tuple[Any, dict[str, Any]]] = {}
    for name, spec in nodes.items():
        if spec.node_type != "distribution":
            continue
        normalized_distributions[name] = (
            spec.distribution,
            dict(spec.parameters),
        )

    factor_samples_a: dict[str, np.ndarray] = {}
    factor_samples_b: dict[str, np.ndarray] = {}
    for index, name in enumerate(selected_factors):
        distribution, parameters = normalized_distributions[name]
        context = f"Sobol factor {name!r}"
        factor_samples_a[name] = inverse_cdf_transform(
            distribution,
            parameters,
            uniform_a[:, index],
            context=context,
        )
        factor_samples_b[name] = inverse_cdf_transform(
            distribution,
            parameters,
            uniform_b[:, index],
            context=context,
        )

    held_samples: dict[str, np.ndarray] = {}
    for name, (distribution, parameters) in normalized_distributions.items():
        if name in factor_samples_a:
            continue
        median = inverse_cdf_transform(
            distribution,
            parameters,
            np.full(nsim, 0.5, dtype=float),
            context=f"held distribution node {name!r}",
        )
        held_samples[name] = np.asarray(median)

    warnings = _warnings_for_model(
        model,
        output_name,
        selected_factors,
        default_factors,
    )

    def sample_mapping(matrix: Mapping[str, np.ndarray]) -> dict[str, np.ndarray]:
        mapping = dict(held_samples)
        mapping.update(matrix)
        return mapping

    sample_a = sample_mapping(factor_samples_a)
    sample_b = sample_mapping(factor_samples_b)
    f_a = _evaluate_output(model, output_name, sample_a, nsim, effective_seed)
    f_b = _evaluate_output(model, output_name, sample_b, nsim, effective_seed)
    mean = float(0.5 * (np.mean(f_a) + np.mean(f_b)))
    variance = float(np.var(np.concatenate([f_a, f_b]), ddof=0))
    if variance <= 1e-15:
        raise InvalidParameterError(
            f"Output node {output_name!r} has zero variance across the Sobol "
            "design; first-order and total-effect indices are undefined."
        )

    mixed_outputs: dict[str, np.ndarray] = {}
    for index, name in enumerate(selected_factors):
        mixed_samples = dict(factor_samples_a)
        mixed_samples[name] = factor_samples_b[name]
        f_mixed = _evaluate_output(
            model,
            output_name,
            sample_mapping(mixed_samples),
            nsim,
            effective_seed,
        )
        mixed_outputs[name] = f_mixed

    full_first, full_total = _estimate_indices(
        f_a,
        f_b,
        mixed_outputs,
        variance,
    )

    convergence_records: list[SobolConvergence] = []
    previous_first: dict[str, float] | None = None
    previous_total: dict[str, float] | None = None
    for checkpoint in points:
        f_a_prefix = f_a[:checkpoint]
        f_b_prefix = f_b[:checkpoint]
        prefix_variance = float(
            np.var(np.concatenate([f_a_prefix, f_b_prefix]), ddof=0)
        )
        if prefix_variance <= 1e-15:
            prefix_variance = variance
        prefix_mixed = {
            name: values[:checkpoint] for name, values in mixed_outputs.items()
        }
        checkpoint_first, checkpoint_total = _estimate_indices(
            f_a_prefix,
            f_b_prefix,
            prefix_mixed,
            prefix_variance,
        )
        first_change = None
        total_change = None
        if previous_first is not None:
            first_change = float(
                max(
                    abs(checkpoint_first[name] - previous_first[name])
                    for name in selected_factors
                )
            )
        if previous_total is not None:
            total_change = float(
                max(
                    abs(checkpoint_total[name] - previous_total[name])
                    for name in selected_factors
                )
            )
        convergence_records.append(
            SobolConvergence(
                n_base=checkpoint,
                n_evaluations=checkpoint * (len(selected_factors) + 2),
                variance=prefix_variance,
                first_order=checkpoint_first,
                total_effect=checkpoint_total,
                max_abs_first_order_change=first_change,
                max_abs_total_effect_change=total_change,
            )
        )
        previous_first = checkpoint_first
        previous_total = checkpoint_total

    indices: dict[str, SobolIndex] = {}
    for index, name in enumerate(selected_factors):
        bootstrap_rng = sampling_rng(
            effective_seed,
            "sobol_bootstrap",
            f"{output_name}\x1f{name}\x1f{sampler.method}",
        )
        (
            s1_std,
            s1_low,
            s1_high,
            st_std,
            st_low,
            st_high,
        ) = _bootstrap_statistics(
            f_a,
            f_b,
            mixed_outputs[name],
            n_bootstrap=n_bootstrap,
            confidence_level=confidence_level,
            rng=bootstrap_rng,
        )
        spec = nodes[name]
        indices[name] = SobolIndex(
            factor=name,
            first_order=full_first[name],
            total_effect=full_total[name],
            first_order_std_error=s1_std,
            total_effect_std_error=st_std,
            first_order_ci_low=s1_low,
            first_order_ci_high=s1_high,
            total_effect_ci_low=st_low,
            total_effect_ci_high=st_high,
            label=_resolve_label(name, labels),
            unit=_resolve_unit(model, name, units),
            description=getattr(spec, "description", "") or "",
        )

    return SobolResult(
        output=output_name,
        factors=selected_factors,
        indices=indices,
        nsim=nsim,
        n_evaluations=nsim * (len(selected_factors) + 2),
        mean=mean,
        variance=variance,
        sampling_method=sampler.method,
        scramble=sampler.scramble if sampler.is_qmc else None,
        seed=effective_seed,
        confidence_level=confidence_level,
        n_bootstrap=n_bootstrap,
        convergence=convergence_records,
        warnings=warnings,
        output_label=_resolve_label(output_name, labels),
        output_unit=_resolve_unit(model, output_name, units),
        output_description=getattr(nodes[output_name], "description", "") or "",
        metadata=_model_metadata(model),
    )


sobol = sobol_indices
sobol_sensitivity = sobol_indices
global_sensitivity = sobol_indices
