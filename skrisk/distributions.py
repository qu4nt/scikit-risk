"""Validated, immutable probability distributions with truncation support.

Distributions are independent of graph/model classes and expose parameter
validation, support, moments, ``sample(rng, size)``, ``pdf``, ``cdf`` and
``ppf``. Concrete continuous, discrete, categorical, empirical and histogram
distributions are immutable specifications
(frozen dataclasses) that can be serialized with :meth:`Distribution.to_dict`
and reconstructed through the registry with
:func:`distribution_from_dict` or :func:`get_distribution`.

Lower/upper truncation bounds are stored on the specification (``lower`` and
``upper`` keywords or :meth:`Distribution.truncated`). Truncated sampling uses
inverse-CDF sampling when available and falls back to rejection sampling for
custom distributions that disable inverse-CDF sampling; impossible, degenerate
or zero-mass truncation intervals raise :class:`InvalidParameterError`.
"""

from __future__ import annotations

import math
import numbers
import warnings
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, fields, replace
from types import MappingProxyType
from typing import Any, ClassVar

import numpy as np
from scipy import integrate, stats

from .exceptions import InvalidParameterError, UnknownDistributionError

__all__ = [
    "DISTRIBUTION_REGISTRY",
    "Beta",
    "Binomial",
    "Categorical",
    "DiscreteDistribution",
    "DiscreteValues",
    "Distribution",
    "Empirical",
    "Exponential",
    "Gamma",
    "Geometric",
    "Histogram",
    "Lognormal",
    "NegativeBinomial",
    "Normal",
    "PERT",
    "Poisson",
    "Triangular",
    "Uniform",
    "Weibull",
    "available_distributions",
    "distribution_from_dict",
    "get_distribution",
    "register_distribution",
]

_REGISTRY: dict[str, type["Distribution"]] = {}
DISTRIBUTION_REGISTRY = MappingProxyType(_REGISTRY)


def register_distribution(
    name: str,
    cls: type["Distribution"] | None = None,
    *,
    replace: bool = False,
) -> Callable[[type["Distribution"]], type["Distribution"]] | type["Distribution"]:
    """Register a distribution class (plugin hook placeholder).

    Can be used as a decorator ``@register_distribution("name")`` or called as
    ``register_distribution("name", MyDistribution)``. Full plugin discovery
    via entry points is planned for the v1.0 ecosystem milestone.

    Parameters
    ----------
    name : str
        Registry key used in serialized specifications.
    cls : type of Distribution, optional
        Distribution class to register when not used as a decorator.
    replace : bool, default False
        Allow replacing an existing registration.

    Returns
    -------
    type of Distribution or callable
        Registered class, or a decorator when ``cls`` is omitted.
    """

    def _register(target: type["Distribution"]) -> type["Distribution"]:
        if not isinstance(name, str) or not name.strip():
            raise InvalidParameterError(
                "Distribution registry names must be non-empty strings."
            )
        if not isinstance(target, type) or not issubclass(target, Distribution):
            raise InvalidParameterError(
                "Registered distributions must be Distribution subclasses."
            )
        if name in _REGISTRY and not replace:
            raise InvalidParameterError(
                f"Distribution {name!r} is already registered; pass replace=True "
                "to override it."
            )
        _REGISTRY[name] = target
        return target

    if cls is None:
        return _register
    return _register(cls)


def available_distributions() -> tuple[str, ...]:
    """Return the sorted names of registered distributions."""
    return tuple(sorted(_REGISTRY))


def get_distribution(
    name: str,
    parameters: Mapping[str, Any] | None = None,
    *,
    lower: float | None = None,
    upper: float | None = None,
) -> Distribution:
    """Create a validated distribution specification from a registry name.

    Parameters
    ----------
    name : str
        Registered distribution name (for example ``"normal"`` or ``"pert"``).
    parameters : mapping of str to Any, optional
        Distribution-specific parameters.
    lower, upper : float, optional
        Optional truncation bounds.

    Raises
    ------
    UnknownDistributionError
        If ``name`` is not registered.
    InvalidParameterError
        If parameters or truncation bounds are invalid.
    """
    if not isinstance(name, str) or name not in _REGISTRY:
        raise UnknownDistributionError(
            f"Unknown distribution {name!r}; available distributions: "
            f"{', '.join(available_distributions())}."
        )
    if parameters is None:
        params: dict[str, Any] = {}
    elif isinstance(parameters, Mapping):
        params = dict(parameters)
    else:
        raise InvalidParameterError(
            f"Parameters for distribution {name!r} must be a mapping."
        )
    distribution_class = _REGISTRY[name]
    try:
        return distribution_class(**params, lower=lower, upper=upper)
    except TypeError as exc:
        raise InvalidParameterError(
            f"Invalid parameters for distribution {name!r}: {exc}"
        ) from exc


def distribution_from_dict(data: Mapping[str, Any]) -> Distribution:
    """Reconstruct a distribution from :meth:`Distribution.to_dict` output."""
    if not isinstance(data, Mapping):
        raise InvalidParameterError("Distribution specification must be a mapping.")
    allowed = {"type", "parameters", "truncation"}
    unknown = set(data) - allowed
    if unknown:
        raise InvalidParameterError(
            f"Unknown distribution specification keys: {sorted(unknown)}."
        )
    if "type" not in data or not isinstance(data["type"], str):
        raise InvalidParameterError(
            "Distribution specification requires a string 'type' entry."
        )
    parameters = data.get("parameters", {})
    if not isinstance(parameters, Mapping):
        raise InvalidParameterError(
            "Distribution specification 'parameters' must be a mapping."
        )
    truncation = data.get("truncation") or {}
    if not isinstance(truncation, Mapping):
        raise InvalidParameterError(
            "Distribution specification 'truncation' must be a mapping."
        )
    unknown_truncation = set(truncation) - {"lower", "upper"}
    if unknown_truncation:
        raise InvalidParameterError(
            f"Unknown truncation keys: {sorted(unknown_truncation)}."
        )
    return get_distribution(
        data["type"],
        parameters,
        lower=truncation.get("lower"),
        upper=truncation.get("upper"),
    )


def _check_real(kind: str, name: str, value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise InvalidParameterError(
            f"{kind}: parameter {name!r} must be a real number."
        )
    numeric = float(value)
    if not math.isfinite(numeric):
        raise InvalidParameterError(f"{kind}: parameter {name!r} must be finite.")
    return numeric


def _check_positive(kind: str, name: str, value: Any) -> float:
    numeric = _check_real(kind, name, value)
    if numeric <= 0:
        raise InvalidParameterError(
            f"{kind}: parameter {name!r} must be > 0 (got {value!r})."
        )
    return numeric


def _check_integer(
    kind: str,
    name: str,
    value: Any,
    *,
    minimum: int,
) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, numbers.Integral)
        or int(value) < minimum
    ):
        comparator = ">=" if minimum == 0 else ">"
        raise InvalidParameterError(
            f"{kind}: parameter {name!r} must be an integer {comparator} "
            f"{minimum} (got {value!r})."
        )
    return int(value)


def _validate_numeric_values(
    kind: str,
    name: str,
    values: Any,
) -> tuple[bool | int | float, ...]:
    if isinstance(values, np.ndarray):
        if values.ndim != 1:
            raise InvalidParameterError(
                f"{kind}: parameter {name!r} must be a one-dimensional sequence."
            )
        raw_values = list(values)
    elif isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
        raw_values = list(values)
    else:
        raise InvalidParameterError(
            f"{kind}: parameter {name!r} must be a sequence of real numbers."
        )
    if not raw_values:
        raise InvalidParameterError(
            f"{kind}: parameter {name!r} must contain at least one value."
        )
    normalized: list[bool | int | float] = []
    for index, value in enumerate(raw_values):
        if isinstance(value, (bool, np.bool_)):
            normalized.append(bool(value))
            continue
        if isinstance(value, (int, np.integer)):
            numeric = float(value)
            if not math.isfinite(numeric):
                raise InvalidParameterError(
                    f"{kind}: {name} value at index {index} must be finite."
                )
            normalized.append(int(value))
            continue
        if isinstance(value, numbers.Real) and not isinstance(value, bool):
            numeric = float(value)
            if not math.isfinite(numeric):
                raise InvalidParameterError(
                    f"{kind}: {name} value at index {index} must be finite."
                )
            normalized.append(numeric)
            continue
        raise InvalidParameterError(
            f"{kind}: {name} value at index {index} must be a real number "
            f"(got {value!r})."
        )
    return tuple(normalized)


def _inferred_numeric_dtype(values: Sequence[Any]) -> np.dtype:
    if values and all(isinstance(value, bool) for value in values):
        return np.dtype(bool)
    if values and all(
        isinstance(value, int) and not isinstance(value, bool) for value in values
    ):
        return np.dtype(np.int64)
    return np.dtype(float)


def _validate_probability_vector(
    kind: str,
    probabilities: Any,
    length: int,
    normalize: bool,
) -> tuple[float, ...]:
    if probabilities is None:
        if length <= 0:
            raise InvalidParameterError(
                f"{kind}: at least one category/value is required."
            )
        return tuple(1.0 / length for _ in range(length))
    if isinstance(probabilities, np.ndarray):
        if probabilities.ndim != 1:
            raise InvalidParameterError(
                f"{kind}: probabilities must be a one-dimensional sequence."
            )
        raw_probabilities = list(probabilities)
    elif isinstance(probabilities, Sequence) and not isinstance(
        probabilities, (str, bytes)
    ):
        raw_probabilities = list(probabilities)
    else:
        raise InvalidParameterError(
            f"{kind}: probabilities must be a sequence of non-negative numbers."
        )
    if len(raw_probabilities) != length:
        raise InvalidParameterError(
            f"{kind}: expected {length} probabilities, got {len(raw_probabilities)}."
        )
    parsed: list[float] = []
    for index, value in enumerate(raw_probabilities):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
            raise InvalidParameterError(
                f"{kind}: probability at index {index} must be a real number "
                f"(got {value!r})."
            )
        numeric = float(value)
        if not math.isfinite(numeric):
            raise InvalidParameterError(
                f"{kind}: probability at index {index} must be finite."
            )
        if numeric < 0:
            raise InvalidParameterError(
                f"{kind}: probabilities must be non-negative (got {numeric} at "
                f"index {index})."
            )
        parsed.append(numeric)
    total = sum(parsed)
    if not math.isfinite(total) or total <= 0:
        raise InvalidParameterError(
            f"{kind}: probabilities must have a positive finite sum."
        )
    if abs(total - 1.0) > 1e-12:
        if not normalize:
            raise InvalidParameterError(
                f"{kind}: probabilities must sum to 1 (got {total:.6g}); "
                "pass normalize=True to normalize with a warning."
            )
        warnings.warn(
            f"{kind}: probabilities sum to {total:.6g}; normalizing to 1.",
            UserWarning,
            stacklevel=3,
        )
    return tuple(value / total for value in parsed)


def _json_friendly(value: Any) -> Any:
    if isinstance(value, (tuple, list)):
        return [_json_friendly(item) for item in value]
    if isinstance(value, Mapping):
        return {key: _json_friendly(item) for key, item in value.items()}
    if isinstance(value, np.generic):
        return value.item()
    return value


def _scalar_or_array(original: Any, result: Any) -> Any:
    array = np.asarray(result)
    if np.ndim(original) == 0:
        return float(array)
    return array


class Distribution:
    """Base class for immutable distribution specifications."""

    kind: ClassVar[str] = ""
    inverse_cdf_sampling: ClassVar[bool] = True

    def __post_init__(self) -> None:
        self._validate_parameters()
        scipy_dist = self._make_scipy_dist()
        if scipy_dist is not None:
            object.__setattr__(self, "_scipy_dist", scipy_dist)
        self._validate_truncation()

    @property
    def parameters(self) -> dict[str, Any]:
        """Distribution parameters (excluding truncation bounds)."""
        return {
            field.name: getattr(self, field.name)
            for field in fields(self)
            if field.name not in {"lower", "upper", "normalize"}
        }

    @property
    def is_truncated(self) -> bool:
        """Whether either truncation bound is set."""
        return self.lower is not None or self.upper is not None

    def _validate_parameters(self) -> None:
        raise NotImplementedError

    def _make_scipy_dist(self):
        raise NotImplementedError

    def _base_support(self) -> tuple[float, float]:
        raise NotImplementedError

    def _base_dist(self):
        dist = getattr(self, "_scipy_dist", None)
        if dist is None:
            dist = self._make_scipy_dist()
            object.__setattr__(self, "_scipy_dist", dist)
        return dist

    def _base_pdf_array(self, x_array: np.ndarray) -> np.ndarray:
        base = self._base_dist()
        if hasattr(base, "pmf"):
            return base.pmf(x_array)
        return base.pdf(x_array)

    def _sample_dtype(self) -> np.dtype:
        return np.dtype(float)

    def _convert_samples(self, samples: Any) -> np.ndarray:
        return np.asarray(samples, dtype=self._sample_dtype())

    def _validate_truncation(self) -> None:
        for name in ("lower", "upper"):
            value = getattr(self, name)
            if value is None:
                continue
            if (
                isinstance(value, bool)
                or not isinstance(value, numbers.Real)
                or not math.isfinite(float(value))
            ):
                raise InvalidParameterError(
                    f"{self.kind}: truncation {name} bound must be a finite "
                    f"real number or None (got {value!r})."
                )
        if self.lower is not None and self.upper is not None:
            lower = float(self.lower)
            upper = float(self.upper)
            if lower > upper:
                raise InvalidParameterError(
                    f"{self.kind}: lower truncation bound {lower} must not "
                    f"exceed upper bound {upper}."
                )
            if lower == upper:
                raise InvalidParameterError(
                    f"{self.kind}: degenerate truncation interval "
                    f"[{lower}, {upper}] has zero probability mass."
                )
        base_lower, base_upper = self._base_support()
        effective_lower, effective_upper = self._effective_bounds()
        if effective_lower >= effective_upper:
            raise InvalidParameterError(
                f"{self.kind}: truncation bounds [{self.lower}, {self.upper}] "
                "do not overlap the distribution support "
                f"({base_lower}, {base_upper}) with positive probability."
            )
        p_lower, p_upper = self._cdf_bounds()
        mass = p_upper - p_lower
        if not math.isfinite(mass) or mass <= 1e-15:
            raise InvalidParameterError(
                f"{self.kind}: truncation interval has zero or negligible "
                "probability mass."
            )

    def _effective_bounds(self) -> tuple[float, float]:
        base_lower, base_upper = self._base_support()
        lower = (
            float(base_lower)
            if self.lower is None
            else max(float(base_lower), float(self.lower))
        )
        upper = (
            float(base_upper)
            if self.upper is None
            else min(float(base_upper), float(self.upper))
        )
        return lower, upper

    def _cdf_bounds(self) -> tuple[float, float]:
        lower, upper = self._effective_bounds()
        base = self._base_dist()
        p_lower = 0.0 if math.isinf(lower) and lower < 0 else float(base.cdf(lower))
        p_upper = 1.0 if math.isinf(upper) and upper > 0 else float(base.cdf(upper))
        return p_lower, p_upper

    def _probability_mass(self) -> float:
        p_lower, p_upper = self._cdf_bounds()
        return p_upper - p_lower

    def support(self) -> tuple[float, float]:
        """Return the effective support ``(lower, upper)`` including truncation."""
        return self._effective_bounds()

    def pdf(self, x):
        """Probability density/mass function (truncated/normalized when truncated)."""
        x_array = np.asarray(x, dtype=float)
        if not self.is_truncated:
            result = self._base_pdf_array(x_array)
        else:
            lower, upper = self.support()
            mass = self._probability_mass()
            base_pdf = self._base_pdf_array(x_array)
            inside = (x_array >= lower) & (x_array <= upper)
            result = np.where(inside, base_pdf / mass, 0.0)
        if x_array.ndim == 0:
            return float(np.asarray(result))
        return np.asarray(result)

    def pmf(self, x):
        """Probability mass function alias (for discrete distributions)."""
        return self.pdf(x)

    def cdf(self, x):
        """Cumulative distribution function (truncated when truncated)."""
        x_array = np.asarray(x, dtype=float)
        if not self.is_truncated:
            result = self._base_dist().cdf(x_array)
        else:
            lower, upper = self.support()
            p_lower, p_upper = self._cdf_bounds()
            mass = p_upper - p_lower
            raw = self._base_dist().cdf(x_array)
            result = np.clip((raw - p_lower) / mass, 0.0, 1.0)
            result = np.where(x_array <= lower, 0.0, result)
            result = np.where(x_array >= upper, 1.0, result)
        if x_array.ndim == 0:
            return float(np.asarray(result))
        return np.asarray(result)

    def ppf(self, q):
        """Inverse cumulative distribution function (truncated when truncated)."""
        q_array = np.asarray(q, dtype=float)
        if np.any(np.isnan(q_array)) or np.any((q_array < 0) | (q_array > 1)):
            raise InvalidParameterError(
                f"{self.kind}: probability q must be between 0 and 1."
            )
        if not self.is_truncated:
            result = self._base_dist().ppf(q_array)
        else:
            p_lower, p_upper = self._cdf_bounds()
            mass = p_upper - p_lower
            result = self._base_dist().ppf(p_lower + q_array * mass)
            lower, upper = self.support()
            result = np.clip(result, lower, upper)
        if q_array.ndim == 0:
            return float(np.asarray(result))
        return np.asarray(result)

    def sample(self, rng: np.random.Generator, size: int) -> np.ndarray:
        """Draw ``size`` i.i.d. samples using ``rng``.

        Truncated distributions use inverse-CDF sampling when
        ``inverse_cdf_sampling`` is true, falling back to rejection sampling
        for custom distributions that disable it.
        """
        if not isinstance(rng, np.random.Generator):
            raise InvalidParameterError(
                "sample() requires a numpy.random.Generator instance."
            )
        if not isinstance(size, numbers.Integral) or isinstance(size, bool) or size < 0:
            raise InvalidParameterError("size must be a non-negative integer.")
        size = int(size)
        if size == 0:
            return np.empty(0, dtype=self._sample_dtype())
        if not self.is_truncated:
            return self._convert_samples(
                self._base_dist().rvs(size=size, random_state=rng)
            )
        if self.inverse_cdf_sampling:
            try:
                p_lower, p_upper = self._cdf_bounds()
                uniforms = rng.uniform(p_lower, p_upper, size=size)
                lower, upper = self.support()
                samples = self._base_dist().ppf(uniforms)
                return np.clip(np.asarray(samples, dtype=float), lower, upper)
            except NotImplementedError:
                pass
        return self._sample_rejection(rng, size)

    def _sample_rejection(
        self,
        rng: np.random.Generator,
        size: int,
    ) -> np.ndarray:
        lower, upper = self.support()
        collected: list[np.ndarray] = []
        needed = size
        rounds = 0
        while needed > 0 and rounds < 1000:
            batch_size = max(needed * 2, 256)
            draws = np.asarray(
                self._base_dist().rvs(size=batch_size, random_state=rng),
                dtype=float,
            )
            accepted = draws[(draws >= lower) & (draws <= upper)]
            if accepted.size:
                take = accepted[:needed]
                collected.append(take)
                needed -= take.size
            rounds += 1
        if needed > 0:
            raise InvalidParameterError(
                f"{self.kind}: rejection sampling failed to produce enough "
                "samples within the truncation bounds."
            )
        return np.concatenate(collected)[:size]

    def _truncated_raw_moment(self, power: int) -> float:
        lower, upper = self.support()
        mass = self._probability_mass()
        base = self._base_dist()
        value, _ = integrate.quad(
            lambda x: (x**power) * base.pdf(x),
            lower,
            upper,
            epsabs=1e-9,
            epsrel=1e-7,
            limit=200,
        )
        return float(value) / mass

    def mean(self) -> float:
        """Expected value (of the truncated distribution when truncated)."""
        if not self.is_truncated:
            return float(self._base_dist().mean())
        return self._truncated_raw_moment(1)

    def variance(self) -> float:
        """Variance (of the truncated distribution when truncated)."""
        if not self.is_truncated:
            return float(self._base_dist().var())
        lower, upper = self.support()
        mass = self._probability_mass()
        base = self._base_dist()
        mean = self.mean()
        value, _ = integrate.quad(
            lambda x: ((x - mean) ** 2) * base.pdf(x),
            lower,
            upper,
            epsabs=1e-9,
            epsrel=1e-7,
            limit=200,
        )
        return max(0.0, float(value) / mass)

    def std(self) -> float:
        """Standard deviation."""
        return math.sqrt(self.variance())

    def truncated(
        self,
        lower: float | None = None,
        upper: float | None = None,
    ) -> Distribution:
        """Return a copy with the given truncation bounds (``None`` clears)."""
        return replace(self, lower=lower, upper=upper)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the distribution specification to a plain dictionary."""
        return {
            "type": self.kind,
            "parameters": _json_friendly(self.parameters),
            "truncation": {"lower": self.lower, "upper": self.upper},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Distribution:
        """Reconstruct a distribution specification from ``to_dict`` data."""
        return distribution_from_dict(data)


@register_distribution("normal")
@dataclass(frozen=True)
class Normal(Distribution):
    """Normal distribution with mean ``mu`` and positive ``sigma``."""

    kind: ClassVar[str] = "normal"
    mu: float = 0.0
    sigma: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_real(self.kind, "mu", self.mu)
        _check_positive(self.kind, "sigma", self.sigma)

    def _make_scipy_dist(self):
        return stats.norm(loc=float(self.mu), scale=float(self.sigma))

    def _base_support(self) -> tuple[float, float]:
        return (-math.inf, math.inf)


@register_distribution("uniform")
@dataclass(frozen=True)
class Uniform(Distribution):
    """Continuous uniform distribution on ``[low, high]``."""

    kind: ClassVar[str] = "uniform"
    low: float = 0.0
    high: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        low = _check_real(self.kind, "low", self.low)
        high = _check_real(self.kind, "high", self.high)
        if low >= high:
            raise InvalidParameterError(
                f"{self.kind}: parameter 'low' must be < 'high' "
                f"(got {self.low!r} >= {self.high!r})."
            )

    def _make_scipy_dist(self):
        return stats.uniform(
            loc=float(self.low),
            scale=float(self.high) - float(self.low),
        )

    def _base_support(self) -> tuple[float, float]:
        return (float(self.low), float(self.high))


@register_distribution("triangular")
@dataclass(frozen=True)
class Triangular(Distribution):
    """Triangular distribution on ``[left, right]`` with mode ``mode``."""

    kind: ClassVar[str] = "triangular"
    left: float
    mode: float
    right: float
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        left = _check_real(self.kind, "left", self.left)
        mode = _check_real(self.kind, "mode", self.mode)
        right = _check_real(self.kind, "right", self.right)
        if left >= right:
            raise InvalidParameterError(
                f"{self.kind}: requires left < right (got {left} >= {right})."
            )
        if not (left <= mode <= right):
            raise InvalidParameterError(
                f"{self.kind}: requires left <= mode <= right "
                f"(got left={left}, mode={mode}, right={right})."
            )

    def _make_scipy_dist(self):
        width = float(self.right) - float(self.left)
        return stats.triang(
            c=(float(self.mode) - float(self.left)) / width,
            loc=float(self.left),
            scale=width,
        )

    def _base_support(self) -> tuple[float, float]:
        return (float(self.left), float(self.right))


@register_distribution("pert")
@dataclass(frozen=True)
class PERT(Distribution):
    """Modified PERT distribution on ``[minimum, maximum]``.

    Uses a scaled Beta distribution with
    ``alpha = 1 + shape * (mode - minimum) / (maximum - minimum)`` and
    ``beta = 1 + shape * (maximum - mode) / (maximum - minimum)``.
    The conventional PERT shape parameter is 4.
    """

    kind: ClassVar[str] = "pert"
    minimum: float
    mode: float
    maximum: float
    shape: float = 4.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        minimum = _check_real(self.kind, "minimum", self.minimum)
        mode = _check_real(self.kind, "mode", self.mode)
        maximum = _check_real(self.kind, "maximum", self.maximum)
        _check_positive(self.kind, "shape", self.shape)
        if minimum >= maximum:
            raise InvalidParameterError(
                f"{self.kind}: requires minimum < maximum (got {minimum} >= {maximum})."
            )
        if not (minimum <= mode <= maximum):
            raise InvalidParameterError(
                f"{self.kind}: requires minimum <= mode <= maximum "
                f"(got minimum={minimum}, mode={mode}, maximum={maximum})."
            )

    def _beta_parameters(self) -> tuple[float, float]:
        width = float(self.maximum) - float(self.minimum)
        alpha = (
            1.0 + float(self.shape) * (float(self.mode) - float(self.minimum)) / width
        )
        beta = (
            1.0 + float(self.shape) * (float(self.maximum) - float(self.mode)) / width
        )
        return alpha, beta

    def _make_scipy_dist(self):
        alpha, beta = self._beta_parameters()
        return stats.beta(
            alpha,
            beta,
            loc=float(self.minimum),
            scale=float(self.maximum) - float(self.minimum),
        )

    def _base_support(self) -> tuple[float, float]:
        return (float(self.minimum), float(self.maximum))


@register_distribution("lognormal")
@dataclass(frozen=True)
class Lognormal(Distribution):
    """Lognormal distribution where ``log(X) ~ Normal(mu, sigma)``."""

    kind: ClassVar[str] = "lognormal"
    mu: float = 0.0
    sigma: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_real(self.kind, "mu", self.mu)
        _check_positive(self.kind, "sigma", self.sigma)
        try:
            scale = math.exp(float(self.mu))
        except OverflowError as exc:
            raise InvalidParameterError(
                f"{self.kind}: parameter 'mu' is too large for exp()."
            ) from exc
        if not math.isfinite(scale):
            raise InvalidParameterError(
                f"{self.kind}: parameter 'mu' is too large for exp()."
            )

    def _make_scipy_dist(self):
        return stats.lognorm(
            s=float(self.sigma),
            scale=math.exp(float(self.mu)),
        )

    def _base_support(self) -> tuple[float, float]:
        return (0.0, math.inf)


@register_distribution("beta")
@dataclass(frozen=True)
class Beta(Distribution):
    """Beta distribution on ``[0, 1]`` with positive ``alpha``/``beta``."""

    kind: ClassVar[str] = "beta"
    alpha: float
    beta: float
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_positive(self.kind, "alpha", self.alpha)
        _check_positive(self.kind, "beta", self.beta)

    def _make_scipy_dist(self):
        return stats.beta(float(self.alpha), float(self.beta))

    def _base_support(self) -> tuple[float, float]:
        return (0.0, 1.0)


@register_distribution("gamma")
@dataclass(frozen=True)
class Gamma(Distribution):
    """Gamma distribution with positive ``shape`` and ``scale``."""

    kind: ClassVar[str] = "gamma"
    shape: float
    scale: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_positive(self.kind, "shape", self.shape)
        _check_positive(self.kind, "scale", self.scale)

    def _make_scipy_dist(self):
        return stats.gamma(a=float(self.shape), scale=float(self.scale))

    def _base_support(self) -> tuple[float, float]:
        return (0.0, math.inf)


@register_distribution("weibull")
@dataclass(frozen=True)
class Weibull(Distribution):
    """Weibull distribution with positive ``shape`` and ``scale``."""

    kind: ClassVar[str] = "weibull"
    shape: float
    scale: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_positive(self.kind, "shape", self.shape)
        _check_positive(self.kind, "scale", self.scale)

    def _make_scipy_dist(self):
        return stats.weibull_min(c=float(self.shape), scale=float(self.scale))

    def _base_support(self) -> tuple[float, float]:
        return (0.0, math.inf)


@register_distribution("exponential")
@dataclass(frozen=True)
class Exponential(Distribution):
    """Exponential distribution with positive ``scale`` (mean)."""

    kind: ClassVar[str] = "exponential"
    scale: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_positive(self.kind, "scale", self.scale)

    def _make_scipy_dist(self):
        return stats.expon(scale=float(self.scale))

    def _base_support(self) -> tuple[float, float]:
        return (0.0, math.inf)


class DiscreteDistribution(Distribution):
    """Base class for discrete/categorical distributions.

    Numeric truncation bounds are not supported for discrete distributions;
    constructing one with ``lower``/``upper`` raises
    :class:`InvalidParameterError`.
    """

    def _validate_truncation(self) -> None:
        if self.lower is not None or self.upper is not None:
            raise InvalidParameterError(
                f"{self.kind}: truncation bounds are not supported for "
                "discrete distributions."
            )


@register_distribution("binomial")
@dataclass(frozen=True)
class Binomial(DiscreteDistribution):
    """Binomial distribution with ``n`` trials and success probability ``p``."""

    kind: ClassVar[str] = "binomial"
    n: int
    p: float
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_integer(self.kind, "n", self.n, minimum=0)
        p = _check_real(self.kind, "p", self.p)
        if not (0.0 <= p <= 1.0):
            raise InvalidParameterError(
                f"{self.kind}: requires 0 <= p <= 1 (got {self.p!r})."
            )

    def _make_scipy_dist(self):
        return stats.binom(n=int(self.n), p=float(self.p))

    def _base_support(self) -> tuple[float, float]:
        return (0.0, float(self.n))

    def _sample_dtype(self) -> np.dtype:
        return np.dtype(np.int64)


@register_distribution("poisson")
@dataclass(frozen=True)
class Poisson(DiscreteDistribution):
    """Poisson distribution with positive rate ``lam``."""

    kind: ClassVar[str] = "poisson"
    lam: float
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_positive(self.kind, "lam", self.lam)

    def _make_scipy_dist(self):
        return stats.poisson(mu=float(self.lam))

    def _base_support(self) -> tuple[float, float]:
        return (0.0, math.inf)

    def _sample_dtype(self) -> np.dtype:
        return np.dtype(np.int64)


@register_distribution("negative_binomial")
@dataclass(frozen=True)
class NegativeBinomial(DiscreteDistribution):
    """Negative binomial distribution with ``n`` successes and probability ``p``."""

    kind: ClassVar[str] = "negative_binomial"
    n: int
    p: float
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        _check_integer(self.kind, "n", self.n, minimum=1)
        p = _check_real(self.kind, "p", self.p)
        if not (0.0 < p <= 1.0):
            raise InvalidParameterError(
                f"{self.kind}: requires 0 < p <= 1 (got {self.p!r})."
            )

    def _make_scipy_dist(self):
        return stats.nbinom(n=int(self.n), p=float(self.p))

    def _base_support(self) -> tuple[float, float]:
        return (0.0, math.inf)

    def _sample_dtype(self) -> np.dtype:
        return np.dtype(np.int64)


@register_distribution("geometric")
@dataclass(frozen=True)
class Geometric(DiscreteDistribution):
    """Geometric number of trials until first success (support 1, 2, ...)."""

    kind: ClassVar[str] = "geometric"
    p: float
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        p = _check_real(self.kind, "p", self.p)
        if not (0.0 < p <= 1.0):
            raise InvalidParameterError(
                f"{self.kind}: requires 0 < p <= 1 (got {self.p!r})."
            )

    def _make_scipy_dist(self):
        return stats.geom(p=float(self.p))

    def _base_support(self) -> tuple[float, float]:
        return (1.0, math.inf)

    def _sample_dtype(self) -> np.dtype:
        return np.dtype(np.int64)


@register_distribution("discrete")
@dataclass(frozen=True)
class DiscreteValues(DiscreteDistribution):
    """Discrete distribution over explicit numeric ``values`` with probabilities."""

    kind: ClassVar[str] = "discrete"
    values: Sequence[float]
    probabilities: Sequence[float] | None = None
    normalize: bool = False
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        values = _validate_numeric_values(self.kind, "values", self.values)
        seen: set[Any] = set()
        for value in values:
            if value in seen:
                raise InvalidParameterError(
                    f"{self.kind}: values must not contain duplicates "
                    f"(duplicate: {value!r})."
                )
            seen.add(value)
        probabilities = _validate_probability_vector(
            self.kind,
            self.probabilities,
            len(values),
            self.normalize,
        )
        ordered = sorted(zip(values, probabilities), key=lambda pair: float(pair[0]))
        object.__setattr__(
            self,
            "values",
            tuple(value for value, _ in ordered),
        )
        object.__setattr__(
            self,
            "probabilities",
            tuple(probability for _, probability in ordered),
        )
        object.__setattr__(self, "normalize", False)

    def _make_scipy_dist(self):
        return stats.rv_discrete(
            name=self.kind,
            values=(
                np.asarray(self.values, dtype=float),
                np.asarray(self.probabilities, dtype=float),
            ),
        )

    def _base_support(self) -> tuple[float, float]:
        return (float(self.values[0]), float(self.values[-1]))

    def _sample_dtype(self) -> np.dtype:
        return _inferred_numeric_dtype(self.values)


@register_distribution("categorical")
@dataclass(frozen=True)
class Categorical(DiscreteDistribution):
    """Categorical distribution over arbitrary hashable ``labels``.

    The label order given at construction defines the order used by
    :meth:`cdf` and :meth:`ppf`; probabilities are normalized with a warning
    when ``normalize=True``.
    """

    kind: ClassVar[str] = "categorical"
    labels: Sequence[Any]
    probabilities: Sequence[float] | None = None
    normalize: bool = False
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        if isinstance(self.labels, np.ndarray):
            if self.labels.ndim != 1:
                raise InvalidParameterError(
                    f"{self.kind}: labels must be a one-dimensional sequence."
                )
            raw_labels = list(self.labels)
        elif isinstance(self.labels, Sequence) and not isinstance(
            self.labels, (str, bytes)
        ):
            raw_labels = list(self.labels)
        else:
            raise InvalidParameterError(
                f"{self.kind}: labels must be a sequence of at least one label."
            )
        if not raw_labels:
            raise InvalidParameterError(
                f"{self.kind}: labels must contain at least one label."
            )
        seen: set[Any] = set()
        for label in raw_labels:
            try:
                if label in seen:
                    raise InvalidParameterError(
                        f"{self.kind}: labels must not contain duplicates "
                        f"(duplicate: {label!r})."
                    )
                seen.add(label)
            except TypeError as exc:
                raise InvalidParameterError(
                    f"{self.kind}: labels must be hashable (got {label!r})."
                ) from exc
        probabilities = _validate_probability_vector(
            self.kind,
            self.probabilities,
            len(raw_labels),
            self.normalize,
        )
        labels = tuple(raw_labels)
        object.__setattr__(self, "labels", labels)
        object.__setattr__(self, "probabilities", probabilities)
        object.__setattr__(self, "normalize", False)
        object.__setattr__(
            self,
            "_probability_map",
            {
                label: probability
                for label, probability in zip(labels, probabilities, strict=True)
            },
        )
        object.__setattr__(
            self,
            "_cumulative",
            np.cumsum(np.asarray(probabilities, dtype=float)),
        )
        if all(isinstance(label, (bool, np.bool_)) for label in labels):
            dtype = np.dtype(bool)
        elif all(isinstance(label, str) for label in labels):
            dtype = np.asarray(labels).dtype
        elif all(
            isinstance(label, (int, np.integer))
            and not isinstance(label, (bool, np.bool_))
            for label in labels
        ):
            dtype = np.dtype(np.int64)
        elif all(
            isinstance(label, numbers.Real)
            and not isinstance(label, (bool, np.bool_, str, bytes))
            for label in labels
        ):
            dtype = np.dtype(float)
        else:
            dtype = np.dtype(object)
        label_array = np.empty(len(labels), dtype=dtype)
        for index, label in enumerate(labels):
            label_array[index] = label
        object.__setattr__(self, "_label_array", label_array)

    def _make_scipy_dist(self):
        return None

    def _is_vector_argument(self, value: Any) -> bool:
        if isinstance(value, np.ndarray):
            return value.ndim > 0
        return isinstance(value, list)

    def pdf(self, value):
        """Probability mass at one label or an array/list of labels."""
        if self._is_vector_argument(value):
            items = list(value)
            return np.asarray(
                [
                    self._probability_map.get(
                        item.item() if isinstance(item, np.generic) else item,
                        0.0,
                    )
                    for item in items
                ],
                dtype=float,
            )
        key = value.item() if isinstance(value, np.generic) else value
        try:
            return float(self._probability_map.get(key, 0.0))
        except TypeError as exc:
            raise InvalidParameterError(
                f"{self.kind}: labels must be hashable (got {value!r})."
            ) from exc

    def _cdf_for_label(self, label: Any) -> float:
        key = label.item() if isinstance(label, np.generic) else label
        for index, candidate in enumerate(self.labels):
            if candidate == key:
                return float(self._cumulative[index])
        raise InvalidParameterError(f"{self.kind}: unknown label {label!r}.")

    def cdf(self, value):
        """Cumulative probability using the configured label order."""
        if self._is_vector_argument(value):
            return np.asarray(
                [self._cdf_for_label(item) for item in value],
                dtype=float,
            )
        return self._cdf_for_label(value)

    def ppf(self, q):
        """Return the label at the quantile ``q`` in configured label order."""
        q_array = np.asarray(q, dtype=float)
        if np.any(np.isnan(q_array)) or np.any((q_array < 0) | (q_array > 1)):
            raise InvalidParameterError(
                f"{self.kind}: probability q must be between 0 and 1."
            )
        indices = np.searchsorted(self._cumulative, q_array, side="left")
        indices = np.clip(indices, 0, len(self.labels) - 1)
        result = self._label_array[indices]
        if q_array.ndim == 0:
            item = result[()] if isinstance(result, np.ndarray) else result
            return item.item() if isinstance(item, np.generic) else item
        return result

    def support(self) -> tuple[Any, ...]:
        """Return the tuple of categorical labels."""
        return tuple(self.labels)

    def sample(self, rng: np.random.Generator, size: int) -> np.ndarray:
        """Draw categorical labels using ``rng``."""
        if not isinstance(rng, np.random.Generator):
            raise InvalidParameterError(
                "sample() requires a numpy.random.Generator instance."
            )
        if not isinstance(size, numbers.Integral) or isinstance(size, bool) or size < 0:
            raise InvalidParameterError("size must be a non-negative integer.")
        size = int(size)
        if size == 0:
            return np.empty(0, dtype=self._label_array.dtype)
        indices = rng.choice(
            len(self.labels),
            size=size,
            p=np.asarray(self.probabilities, dtype=float),
        )
        return self._label_array[indices]

    def _numeric_labels(self) -> np.ndarray:
        for label in self.labels:
            if isinstance(label, (str, bytes)) or not isinstance(
                label, (bool, numbers.Real)
            ):
                raise InvalidParameterError(
                    f"{self.kind}: moments require numeric labels."
                )
        return np.asarray([float(label) for label in self.labels], dtype=float)

    def mean(self) -> float:
        """Expected value (requires numeric labels)."""
        values = self._numeric_labels()
        probabilities = np.asarray(self.probabilities, dtype=float)
        return float(np.dot(values, probabilities))

    def variance(self) -> float:
        """Variance (requires numeric labels)."""
        values = self._numeric_labels()
        probabilities = np.asarray(self.probabilities, dtype=float)
        mean = self.mean()
        return max(0.0, float(np.dot((values - mean) ** 2, probabilities)))


@register_distribution("empirical")
@dataclass(frozen=True)
class Empirical(DiscreteDistribution):
    """Empirical distribution over observed numeric ``samples``.

    Each observation has equal probability; duplicate values increase their
    probability mass. Sampling draws uniformly with replacement from the
    observed sample and preserves integer/boolean dtypes.
    """

    kind: ClassVar[str] = "empirical"
    samples: Sequence[float]
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        samples = _validate_numeric_values(self.kind, "samples", self.samples)
        ordered = tuple(sorted(samples, key=float))
        object.__setattr__(self, "samples", ordered)

    def _make_scipy_dist(self):
        values = np.asarray(self.samples, dtype=float)
        unique_values, counts = np.unique(values, return_counts=True)
        probabilities = counts / counts.sum()
        return stats.rv_discrete(
            name=self.kind,
            values=(unique_values, probabilities),
        )

    def _base_support(self) -> tuple[float, float]:
        return (float(self.samples[0]), float(self.samples[-1]))

    def _sample_dtype(self) -> np.dtype:
        return _inferred_numeric_dtype(self.samples)


@register_distribution("histogram")
@dataclass(frozen=True)
class Histogram(Distribution):
    """Piecewise-uniform quantile/histogram distribution for binned data.

    Parameters are strictly increasing ``bin_edges`` (length ``n + 1``) and
    non-negative ``probabilities`` (length ``n``) summing to 1 (or normalized
    with a warning when ``normalize=True``). Within each bin the distribution
    is uniform, so CDF and PPF are piecewise-linear and PDF is piecewise
    constant. Numeric truncation bounds are not supported.
    """

    kind: ClassVar[str] = "histogram"
    bin_edges: Sequence[float]
    probabilities: Sequence[float] | None = None
    normalize: bool = False
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        if isinstance(self.bin_edges, np.ndarray):
            if self.bin_edges.ndim != 1:
                raise InvalidParameterError(
                    f"{self.kind}: bin_edges must be a one-dimensional sequence."
                )
            raw_edges = list(self.bin_edges)
        elif isinstance(self.bin_edges, Sequence) and not isinstance(
            self.bin_edges, (str, bytes)
        ):
            raw_edges = list(self.bin_edges)
        else:
            raise InvalidParameterError(
                f"{self.kind}: bin_edges must be a sequence of real numbers."
            )
        if len(raw_edges) < 2:
            raise InvalidParameterError(
                f"{self.kind}: bin_edges must contain at least two edges."
            )
        edges = tuple(
            _check_real(self.kind, f"bin_edges[{index}]", edge)
            for index, edge in enumerate(raw_edges)
        )
        for index in range(len(edges) - 1):
            if edges[index + 1] <= edges[index]:
                raise InvalidParameterError(
                    f"{self.kind}: bin_edges must be strictly increasing with "
                    "no duplicate or zero-width bins."
                )
        probabilities = _validate_probability_vector(
            self.kind,
            self.probabilities,
            len(edges) - 1,
            self.normalize,
        )
        object.__setattr__(self, "bin_edges", edges)
        object.__setattr__(self, "probabilities", probabilities)
        object.__setattr__(self, "normalize", False)

    def _validate_truncation(self) -> None:
        if self.lower is not None or self.upper is not None:
            raise InvalidParameterError(
                f"{self.kind}: truncation bounds are not supported for "
                "Histogram distributions."
            )

    def _make_scipy_dist(self):
        return None

    def support(self) -> tuple[float, float]:
        """Return the effective support ``(first_edge, last_edge)``."""
        return (float(self.bin_edges[0]), float(self.bin_edges[-1]))

    def _cdf_edges(self) -> np.ndarray:
        cdf = np.concatenate(
            (
                [0.0],
                np.cumsum(np.asarray(self.probabilities, dtype=float)),
            )
        )
        cdf[-1] = 1.0
        return cdf

    def pdf(self, x):
        """Piecewise-constant probability density."""
        x_array = np.asarray(x, dtype=float)
        edges = np.asarray(self.bin_edges, dtype=float)
        probabilities = np.asarray(self.probabilities, dtype=float)
        densities = probabilities / np.diff(edges)
        indices = np.searchsorted(edges, x_array, side="right") - 1
        indices = np.clip(indices, 0, len(densities) - 1)
        inside = (x_array >= edges[0]) & (x_array <= edges[-1])
        result = np.where(inside, densities[indices], 0.0)
        return _scalar_or_array(x, result)

    def cdf(self, x):
        """Piecewise-linear cumulative distribution function."""
        x_array = np.asarray(x, dtype=float)
        edges = np.asarray(self.bin_edges, dtype=float)
        result = np.interp(
            x_array,
            edges,
            self._cdf_edges(),
            left=0.0,
            right=1.0,
        )
        return _scalar_or_array(x, result)

    def ppf(self, q):
        """Piecewise-linear inverse cumulative distribution function."""
        q_array = np.asarray(q, dtype=float)
        if np.any(np.isnan(q_array)) or np.any((q_array < 0) | (q_array > 1)):
            raise InvalidParameterError(
                f"{self.kind}: probability q must be between 0 and 1."
            )
        result = np.interp(
            q_array,
            self._cdf_edges(),
            np.asarray(self.bin_edges, dtype=float),
        )
        return _scalar_or_array(q, result)

    def sample(self, rng: np.random.Generator, size: int) -> np.ndarray:
        """Draw samples by choosing a bin and a uniform point inside it."""
        if not isinstance(rng, np.random.Generator):
            raise InvalidParameterError(
                "sample() requires a numpy.random.Generator instance."
            )
        if not isinstance(size, numbers.Integral) or isinstance(size, bool) or size < 0:
            raise InvalidParameterError("size must be a non-negative integer.")
        size = int(size)
        if size == 0:
            return np.empty(0, dtype=float)
        edges = np.asarray(self.bin_edges, dtype=float)
        indices = rng.choice(
            len(self.probabilities),
            size=size,
            p=np.asarray(self.probabilities, dtype=float),
        )
        lows = edges[indices]
        highs = edges[indices + 1]
        return rng.uniform(lows, highs, size=size)

    def mean(self) -> float:
        """Expected value of the piecewise-uniform bin distribution."""
        edges = np.asarray(self.bin_edges, dtype=float)
        probabilities = np.asarray(self.probabilities, dtype=float)
        bin_means = 0.5 * (edges[:-1] + edges[1:])
        return float(np.dot(probabilities, bin_means))

    def variance(self) -> float:
        """Variance of the piecewise-uniform bin distribution."""
        edges = np.asarray(self.bin_edges, dtype=float)
        probabilities = np.asarray(self.probabilities, dtype=float)
        second_moments = (
            edges[:-1] ** 2 + edges[:-1] * edges[1:] + edges[1:] ** 2
        ) / 3.0
        mean = self.mean()
        return max(0.0, float(np.dot(probabilities, second_moments)) - mean**2)
