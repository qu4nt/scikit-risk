"""Validated, immutable probability distributions with truncation support.

Distributions are independent of graph/model classes and expose parameter
validation, support, moments, ``sample(rng, size)``, ``pdf``, ``cdf`` and
``ppf``. Concrete continuous distributions are immutable specifications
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
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from types import MappingProxyType
from typing import Any, ClassVar

import numpy as np
from scipy import integrate, stats

from .exceptions import InvalidParameterError, UnknownDistributionError

__all__ = [
    "DISTRIBUTION_REGISTRY",
    "Beta",
    "Distribution",
    "Exponential",
    "Gamma",
    "Lognormal",
    "Normal",
    "PERT",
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
):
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


class Distribution:
    """Base class for immutable distribution specifications."""

    kind: ClassVar[str] = ""
    inverse_cdf_sampling: ClassVar[bool] = True

    def __post_init__(self) -> None:
        self._validate_parameters()
        object.__setattr__(self, "_scipy_dist", self._make_scipy_dist())
        self._validate_truncation()

    @property
    def parameters(self) -> dict[str, Any]:
        """Distribution parameters (excluding truncation bounds)."""
        return {
            field.name: getattr(self, field.name)
            for field in fields(self)
            if field.name not in {"lower", "upper"}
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
        """Probability density function (truncated/normalized when truncated)."""
        x_array = np.asarray(x, dtype=float)
        if not self.is_truncated:
            result = self._base_dist().pdf(x_array)
        else:
            lower, upper = self.support()
            mass = self._probability_mass()
            base_pdf = self._base_dist().pdf(x_array)
            inside = (x_array >= lower) & (x_array <= upper)
            result = np.where(inside, base_pdf / mass, 0.0)
        if x_array.ndim == 0:
            return float(np.asarray(result))
        return np.asarray(result)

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
            return np.empty(0, dtype=float)
        if not self.is_truncated:
            return np.asarray(
                self._base_dist().rvs(size=size, random_state=rng),
                dtype=float,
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
            "parameters": self.parameters,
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
