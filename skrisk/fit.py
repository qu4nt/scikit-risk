"""Distribution fitting and goodness-of-fit diagnostics.

The fitting API is independent of plotting, CLI and UI layers:

- :func:`fit_distribution` fits one candidate distribution to sample data and
  returns a :class:`FitResult`.
- :func:`fit_distributions` fits a list of candidates, ranks the successful
  results by AIC (ascending) and returns a :class:`FitResults` collection with
  warnings for skipped candidates.
- :class:`FitResult` contains fitted parameters, standard errors (when
  available), log-likelihood, AIC/BIC, goodness-of-fit diagnostics (KS,
  Anderson-Darling and/or chi-square where applicable), warnings and a
  conversion helper to a model-ready :class:`skrisk.distributions.Distribution`.

Both MLE (default) and method-of-moments fitting are supported for the
distributions where those estimators are available. Degenerate data (NaN,
infinite, constant arrays, fewer than three observations) raise
:class:`skrisk.exceptions.InvalidParameterError` with actionable messages.
Monte Carlo Anderson-Darling p-values use a deterministic random generator
seeded from ``seed`` (default 0) so repeated calls are reproducible.

Estimators are based on finite samples: with a few thousand synthetic
observations, parameters are typically recovered within a few percent of the
generating values (covered by explicit tolerances in the test suite).
"""

from __future__ import annotations

import copy
import math
import numbers
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats

from .distributions import DISTRIBUTION_REGISTRY, get_distribution
from .exceptions import InvalidParameterError, UnknownDistributionError

__all__ = [
    "DEFAULT_CANDIDATES",
    "FITTABLE_DISTRIBUTIONS",
    "FitResult",
    "FitResults",
    "fit_distribution",
    "fit_distributions",
]

DEFAULT_CANDIDATES = (
    "normal",
    "lognormal",
    "gamma",
    "weibull",
    "exponential",
)

FITTABLE_DISTRIBUTIONS = frozenset(
    {
        "beta",
        "binomial",
        "exponential",
        "gamma",
        "geometric",
        "lognormal",
        "negative_binomial",
        "normal",
        "pert",
        "poisson",
        "triangular",
        "uniform",
        "weibull",
    }
)

_DISCRETE_KINDS = frozenset(
    {
        "binomial",
        "geometric",
        "negative_binomial",
        "poisson",
    }
)


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.generic):
        return value.item()
    return value


@dataclass(frozen=True)
class FitResult:
    """Result of fitting one candidate distribution.

    Attributes
    ----------
    distribution : str
        Registered distribution kind (for example ``"normal"``).
    parameters : dict
        Fitted parameters in names accepted by the distribution registry.
    standard_errors : dict or None
        Approximate standard errors for estimated parameters when available.
    log_likelihood : float
        Total log-likelihood of the observed sample under the fitted model.
    aic, bic : float
        Akaike and Bayesian information criteria (lower is better).
    n_observations : int
        Number of observations used in the fit.
    method : str
        Estimation method actually used (``"mle"`` or ``"moments"``).
    ks_statistic, ks_pvalue : float or None
        Kolmogorov-Smirnov test against the fitted continuous CDF.
    anderson_darling_statistic, anderson_darling_pvalue : float or None
        Anderson-Darling statistic and deterministic Monte Carlo p-value for
        continuous distributions.
    chi_square_statistic, chi_square_pvalue : float or None
        Pearson chi-square goodness-of-fit statistic and p-value where
        applicable (discrete counts always; binned quantiles for continuous
        data when sample size allows).
    chi_square_bins, chi_square_dof : int or None
        Number of bins/cells and degrees of freedom for the chi-square test.
    seed : int or None
        Seed controlling deterministic Monte Carlo p-values.
    warnings : tuple of str
        Fit-specific warnings (for example estimated discrete support or
        moment approximations).
    """

    distribution: str
    parameters: dict[str, Any]
    standard_errors: dict[str, float] | None
    log_likelihood: float
    aic: float
    bic: float
    n_observations: int
    method: str
    ks_statistic: float | None = None
    ks_pvalue: float | None = None
    anderson_darling_statistic: float | None = None
    anderson_darling_pvalue: float | None = None
    chi_square_statistic: float | None = None
    chi_square_pvalue: float | None = None
    chi_square_bins: int | None = None
    chi_square_dof: int | None = None
    seed: int | None = None
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "parameters", copy.deepcopy(dict(self.parameters)))
        if self.standard_errors is not None:
            object.__setattr__(
                self,
                "standard_errors",
                copy.deepcopy(dict(self.standard_errors)),
            )
        object.__setattr__(
            self,
            "warnings",
            tuple(str(item) for item in self.warnings),
        )

    def to_distribution(self):
        """Return the fitted distribution specification from the registry."""
        return get_distribution(self.distribution, self.parameters)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly dictionary representation."""
        return {
            "distribution": self.distribution,
            "method": self.method,
            "parameters": _jsonable(self.parameters),
            "standard_errors": _jsonable(self.standard_errors),
            "n_observations": self.n_observations,
            "log_likelihood": self.log_likelihood,
            "aic": self.aic,
            "bic": self.bic,
            "goodness_of_fit": {
                "ks": {
                    "statistic": self.ks_statistic,
                    "pvalue": self.ks_pvalue,
                },
                "anderson_darling": {
                    "statistic": self.anderson_darling_statistic,
                    "pvalue": self.anderson_darling_pvalue,
                },
                "chi_square": {
                    "statistic": self.chi_square_statistic,
                    "pvalue": self.chi_square_pvalue,
                    "bins": self.chi_square_bins,
                    "dof": self.chi_square_dof,
                },
            },
            "seed": self.seed,
            "warnings": list(self.warnings),
        }


class FitResults(list[FitResult]):
    """List-like collection of :class:`FitResult` sorted by AIC ascending.

    Attributes
    ----------
    warnings : tuple of str
        Warnings for candidates that could not be fitted or were skipped.
    """

    def __init__(
        self,
        results: Sequence[FitResult] = (),
        *,
        warnings: Sequence[str] = (),
    ) -> None:
        super().__init__(results)
        self.warnings = tuple(str(item) for item in warnings)

    @property
    def best(self) -> FitResult | None:
        """Best result by AIC, or ``None`` when no candidate fit."""
        return self[0] if self else None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly dictionary with results and warnings."""
        return {
            "results": [result.to_dict() for result in self],
            "warnings": list(self.warnings),
        }


def _validate_samples(
    data: Any,
    *,
    min_observations: int = 3,
) -> np.ndarray:
    if isinstance(data, np.ndarray):
        if data.ndim != 1:
            raise InvalidParameterError(
                "Sample data must be a one-dimensional sequence of numbers."
            )
        raw = list(data)
    elif callable(getattr(data, "to_numpy", None)):
        converted = np.asarray(data.to_numpy())
        if converted.ndim != 1:
            raise InvalidParameterError(
                "Sample data must be a one-dimensional sequence of numbers."
            )
        raw = list(converted)
    elif isinstance(data, Sequence) and not isinstance(data, (str, bytes)):
        raw = list(data)
    elif isinstance(data, Iterable) and not isinstance(data, (str, bytes, Mapping)):
        raw = list(data)
    else:
        raise InvalidParameterError(
            "Sample data must be a one-dimensional sequence of numbers."
        )
    if len(raw) < min_observations:
        raise InvalidParameterError(
            f"At least {min_observations} observations are required to fit a "
            f"distribution; got {len(raw)}."
        )
    numeric: list[float] = []
    for index, value in enumerate(raw):
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, numbers.Real):
            raise InvalidParameterError(
                f"Sample value at index {index} must be a real number (got {value!r})."
            )
        number = float(value)
        if not math.isfinite(number):
            raise InvalidParameterError(
                "Sample data must contain only finite numeric values "
                "(NaN and infinite values are not allowed)."
            )
        numeric.append(number)
    array = np.asarray(numeric, dtype=float)
    if np.allclose(array, array[0]):
        raise InvalidParameterError(
            "Sample data are constant (zero variance); cannot fit a "
            "probability distribution."
        )
    return array


def _candidate_kind(candidate: Any) -> str:
    if isinstance(candidate, str):
        kind = candidate
    else:
        kind = getattr(candidate, "kind", None)
    if not isinstance(kind, str) or not kind:
        raise UnknownDistributionError(f"Invalid distribution candidate {candidate!r}.")
    if kind not in DISTRIBUTION_REGISTRY:
        raise UnknownDistributionError(
            f"Unknown distribution {kind!r}; available distributions: "
            f"{', '.join(sorted(DISTRIBUTION_REGISTRY))}."
        )
    return kind


def _resolve_candidate(candidate: Any) -> str:
    kind = _candidate_kind(candidate)
    if kind not in FITTABLE_DISTRIBUTIONS:
        raise InvalidParameterError(
            f"Distribution {kind!r} is not supported for parameter fitting."
        )
    return kind


def _validate_fit_options(method: str, n_mc_samples: Any, seed: Any) -> int:
    if method not in {"mle", "moments"}:
        raise InvalidParameterError(
            f"Unsupported fitting method {method!r}; use 'mle' or 'moments'."
        )
    if (
        not isinstance(n_mc_samples, numbers.Integral)
        or isinstance(n_mc_samples, bool)
        or n_mc_samples < 0
    ):
        raise InvalidParameterError("n_mc_samples must be a non-negative integer.")
    if seed is None:
        return 0
    if isinstance(seed, (bool, np.bool_)) or not isinstance(seed, numbers.Integral):
        raise InvalidParameterError("seed must be an integer or None.")
    return int(seed)


def _pad_support(low: float, high: float) -> tuple[float, float]:
    """Pad a bounded support minimally to keep boundary densities finite."""
    scale = max(abs(low), abs(high), high - low)
    margin = max((high - low) * 1e-9, float(np.spacing(scale)) * 16.0)
    return low - margin, high + margin


def _estimate_count(kind: str, data: np.ndarray, fixed: Mapping[str, Any]) -> int:
    cls = DISTRIBUTION_REGISTRY[kind]
    field_names = set(getattr(cls, "__dataclass_fields__", {}))
    field_names -= {"lower", "upper", "normalize"}
    unknown = sorted(set(fixed) - field_names)
    if unknown:
        raise InvalidParameterError(
            f"Unknown fixed parameter(s) for distribution {kind!r}: {unknown}."
        )
    if kind == "binomial":
        if "n" in fixed:
            return 1
        return 2
    if fixed:
        raise InvalidParameterError(
            f"Fixed parameters are only supported for Binomial 'n' fitting; "
            f"got {sorted(fixed)} for {kind!r}."
        )
    return len(field_names)


def _fit_normal(data: np.ndarray, method: str):
    mean = float(np.mean(data))
    sigma = float(np.std(data, ddof=0))
    if sigma <= 0:
        raise InvalidParameterError("Cannot fit Normal to zero-variance data.")
    params = {"mu": mean, "sigma": sigma}
    n = len(data)
    se = {
        "mu": sigma / math.sqrt(n),
        "sigma": sigma / math.sqrt(2 * n),
    }
    return params, se, "mle" if method == "mle" else "moments", [], ["mu", "sigma"]


def _fit_exponential(data: np.ndarray, method: str):
    if np.any(data <= 0):
        raise InvalidParameterError(
            "Exponential requires strictly positive sample values."
        )
    scale = float(np.mean(data))
    se = {"scale": scale / math.sqrt(len(data))}
    return (
        {"scale": scale},
        se,
        "mle" if method == "mle" else "moments",
        [],
        ["scale"],
    )


def _fit_uniform(data: np.ndarray, method: str):
    n = len(data)
    warnings: list[str] = []
    if method == "moments":
        mean = float(np.mean(data))
        std = float(np.std(data, ddof=0))
        spread = math.sqrt(3.0) * std
        low = mean - spread
        high = mean + spread
        sample_low = float(np.min(data))
        sample_high = float(np.max(data))
        if low > sample_low or high < sample_high:
            low = min(low, sample_low)
            high = max(high, sample_high)
            warnings.append(
                "Uniform moment-based bounds were expanded to cover the "
                "full sample range."
            )
    else:
        low = float(np.min(data))
        high = float(np.max(data))
    if low >= high:
        raise InvalidParameterError(
            "Cannot fit Uniform distribution: estimated bounds are degenerate."
        )
    slope = (high - low) * math.sqrt(n / ((n + 1) ** 2 * (n + 2)))
    return (
        {"low": low, "high": high},
        {"low": slope, "high": slope},
        "mle" if method == "mle" else "moments",
        warnings,
        ["low", "high"],
    )


def _fit_lognormal(data: np.ndarray, method: str):
    if np.any(data <= 0):
        raise InvalidParameterError(
            "Lognormal requires strictly positive sample values."
        )
    if method == "moments":
        mean = float(np.mean(data))
        variance = float(np.var(data, ddof=0))
        if mean <= 0 or variance <= 0:
            raise InvalidParameterError(
                "Lognormal moment fitting requires positive mean and variance."
            )
        sigma_squared = math.log1p(variance / (mean**2))
        sigma = math.sqrt(sigma_squared)
        mu = math.log(mean) - 0.5 * sigma_squared
        method_used = "moments"
    else:
        shape, _loc, scale = stats.lognorm.fit(data, floc=0)
        sigma = float(shape)
        mu = float(math.log(scale))
        method_used = "mle"
    n = len(data)
    se = {
        "mu": sigma / math.sqrt(n),
        "sigma": sigma / math.sqrt(2 * n),
    }
    return {"mu": mu, "sigma": sigma}, se, method_used, [], ["mu", "sigma"]


def _fit_gamma(data: np.ndarray, method: str):
    if np.any(data <= 0):
        raise InvalidParameterError("Gamma requires strictly positive sample values.")
    if method == "moments":
        mean = float(np.mean(data))
        variance = float(np.var(data, ddof=0))
        if mean <= 0 or variance <= 0:
            raise InvalidParameterError(
                "Gamma moment fitting requires positive mean and variance."
            )
        shape = mean**2 / variance
        scale = variance / mean
        method_used = "moments"
    else:
        shape, _loc, scale = stats.gamma.fit(data, floc=0)
        shape = float(shape)
        scale = float(scale)
        method_used = "mle"
    return (
        {"shape": shape, "scale": scale},
        None,
        method_used,
        [],
        ["shape", "scale"],
    )


def _fit_weibull(data: np.ndarray, method: str):
    if method == "moments":
        raise InvalidParameterError("Weibull fitting supports method='mle' only.")
    if np.any(data <= 0):
        raise InvalidParameterError("Weibull requires strictly positive sample values.")
    shape, _loc, scale = stats.weibull_min.fit(data, floc=0)
    return (
        {"shape": float(shape), "scale": float(scale)},
        None,
        "mle",
        [],
        ["shape", "scale"],
    )


def _fit_beta(data: np.ndarray, method: str):
    if np.any(data <= 0) or np.any(data >= 1):
        raise InvalidParameterError(
            "Beta requires sample values strictly between 0 and 1."
        )
    if method == "moments":
        mean = float(np.mean(data))
        variance = float(np.var(data, ddof=0))
        if not (0 < mean < 1) or variance <= 0:
            raise InvalidParameterError(
                "Beta moment fitting requires values strictly inside (0, 1) "
                "with positive variance."
            )
        factor = mean * (1.0 - mean) / variance - 1.0
        if factor <= 0:
            raise InvalidParameterError(
                "Beta moment fitting requires variance < mean * (1 - mean)."
            )
        alpha = mean * factor
        beta = (1.0 - mean) * factor
        method_used = "moments"
    else:
        alpha, beta, _loc, _scale = stats.beta.fit(
            data,
            floc=0,
            fscale=1,
        )
        alpha = float(alpha)
        beta = float(beta)
        method_used = "mle"
    return (
        {"alpha": alpha, "beta": beta},
        None,
        method_used,
        [],
        ["alpha", "beta"],
    )


def _fit_triangular(data: np.ndarray, method: str):
    warnings: list[str] = []
    if method == "moments":
        sample_left = float(np.min(data))
        sample_right = float(np.max(data))
        mean = float(np.mean(data))
        mode = 3.0 * mean - sample_left - sample_right
        clamped = min(max(mode, sample_left), sample_right)
        if clamped != mode:
            warnings.append(
                "Triangular moment estimate clamped mode to the sample range "
                f"[{sample_left}, {sample_right}]."
            )
        mode = clamped
        left, right = _pad_support(sample_left, sample_right)
        method_used = "moments"
    else:
        c, loc, scale = stats.triang.fit(data)
        left = float(loc)
        right = float(loc + scale)
        mode = float(loc + c * scale)
        method_used = "mle"
    if left >= right:
        raise InvalidParameterError(
            "Cannot fit Triangular distribution: estimated bounds are degenerate."
        )
    if method == "mle":
        left, right = _pad_support(left, right)
    return (
        {"left": left, "mode": mode, "right": right},
        None,
        method_used,
        warnings,
        ["left", "mode", "right"],
    )


def _fit_pert(data: np.ndarray, method: str):
    warnings: list[str] = []
    if method == "mle":
        warnings.append(
            "PERT has no closed-form MLE; using a moment-based fit with "
            "shape=4 and a minimally padded sample minimum/maximum support."
        )
    sample_minimum = float(np.min(data))
    sample_maximum = float(np.max(data))
    if sample_minimum >= sample_maximum:
        raise InvalidParameterError(
            "Cannot fit PERT distribution: sample range is degenerate."
        )
    # Beta/PERT densities vanish at the exact support boundaries when both
    # shape parameters exceed one, so observed extrema would have zero
    # likelihood. A negligible padding keeps the support tied to the sample
    # range while making every observed likelihood finite.
    minimum, maximum = _pad_support(sample_minimum, sample_maximum)
    shape = 4.0
    mean = float(np.mean(data))
    mode = ((shape + 2.0) * mean - sample_minimum - sample_maximum) / shape
    clamped = min(max(mode, sample_minimum), sample_maximum)
    if clamped != mode:
        warnings.append(
            "PERT moment estimate clamped mode to the sample range "
            f"[{sample_minimum}, {sample_maximum}]."
        )
    return (
        {
            "minimum": minimum,
            "mode": clamped,
            "maximum": maximum,
            "shape": shape,
        },
        None,
        "moments",
        warnings,
        ["minimum", "mode", "maximum"],
    )


def _fit_binomial(data: np.ndarray, method: str, fixed: Mapping[str, Any]):
    if not np.all(data == np.round(data)) or np.any(data < 0):
        raise InvalidParameterError(
            "Binomial requires non-negative integer sample values."
        )
    warnings: list[str] = []
    if "n" in fixed:
        n = fixed["n"]
        if isinstance(n, bool) or not isinstance(n, numbers.Integral) or int(n) <= 0:
            raise InvalidParameterError(
                "Binomial fixed parameter 'n' must be a positive integer."
            )
        n = int(n)
        estimated_keys = ["p"]
        if np.any(data > n):
            raise InvalidParameterError(f"Binomial samples exceed fixed n={n}.")
    else:
        n = int(round(float(np.max(data))))
        if n <= 0:
            raise InvalidParameterError(
                "Cannot estimate Binomial n from all-zero samples."
            )
        estimated_keys = ["n", "p"]
        warnings.append(
            "Binomial parameter n was estimated from the maximum observed "
            "count; pass fixed_parameters={'n': ...} to fix it."
        )
    p = float(np.mean(data) / n)
    if not (0.0 <= p <= 1.0):
        raise InvalidParameterError("Binomial fitted p is outside [0, 1].")
    se = {"p": math.sqrt(max(p * (1.0 - p), 0.0) / len(data))}
    method_used = "mle" if method == "mle" else "moments"
    return {"n": n, "p": p}, se, method_used, warnings, estimated_keys


def _fit_poisson(data: np.ndarray, method: str):
    if not np.all(data == np.round(data)) or np.any(data < 0):
        raise InvalidParameterError(
            "Poisson requires non-negative integer sample values."
        )
    lam = float(np.mean(data))
    if lam <= 0:
        raise InvalidParameterError(
            "Cannot fit Poisson distribution to all-zero samples."
        )
    return (
        {"lam": lam},
        {"lam": math.sqrt(lam / len(data))},
        "mle" if method == "mle" else "moments",
        [],
        ["lam"],
    )


def _fit_negative_binomial(data: np.ndarray, method: str):
    if not np.all(data == np.round(data)) or np.any(data < 0):
        raise InvalidParameterError(
            "NegativeBinomial requires non-negative integer sample values."
        )
    mean = float(np.mean(data))
    variance = float(np.var(data, ddof=0))
    if variance <= mean:
        raise InvalidParameterError(
            "NegativeBinomial moment fitting requires variance > mean "
            f"(got mean={mean:.6g}, variance={variance:.6g})."
        )
    p_moments = mean / variance
    n_float = mean * p_moments / (1.0 - p_moments)
    n = max(1, int(round(n_float)))
    # Recompute p for the rounded integer n so the fitted mean equals the
    # sample mean exactly (p = n / (n + mean)).
    p = n / (n + mean)
    se_p = math.sqrt(((1.0 - p) ** 5) / (n * (p**2) * len(data)))
    warning = (
        "NegativeBinomial parameters estimated by method of moments; "
        "n rounded to an integer."
        if method == "moments"
        else "NegativeBinomial parameters estimated by method of moments "
        "(MLE not implemented); n rounded to an integer."
    )
    return (
        {"n": n, "p": float(p)},
        {"p": se_p},
        "moments",
        [warning],
        ["n", "p"],
    )


def _fit_geometric(data: np.ndarray, method: str):
    if not np.all(data == np.round(data)) or np.any(data < 1):
        raise InvalidParameterError("Geometric requires integer sample values >= 1.")
    mean = float(np.mean(data))
    if mean <= 0:
        raise InvalidParameterError("Cannot fit Geometric to non-positive data.")
    p = 1.0 / mean
    if not (0.0 < p <= 1.0):
        raise InvalidParameterError("Geometric fitted p is outside (0, 1].")
    return (
        {"p": p},
        {"p": p * math.sqrt(max(1.0 - p, 0.0) / len(data))},
        "mle" if method == "mle" else "moments",
        [],
        ["p"],
    )


def _fit_parameters(
    kind: str,
    data: np.ndarray,
    method: str,
    fixed: Mapping[str, Any],
):
    if method not in {"mle", "moments"}:
        raise InvalidParameterError(
            f"Unsupported fitting method {method!r}; use 'mle' or 'moments'."
        )
    if kind not in FITTABLE_DISTRIBUTIONS:
        raise InvalidParameterError(
            f"Distribution {kind!r} is not supported for parameter fitting."
        )
    if kind != "binomial" and fixed:
        raise InvalidParameterError(
            "Fixed parameters are only supported for Binomial 'n' fitting; "
            f"got {sorted(fixed)} for {kind!r}."
        )
    if kind == "normal":
        return _fit_normal(data, method)
    if kind == "exponential":
        return _fit_exponential(data, method)
    if kind == "uniform":
        return _fit_uniform(data, method)
    if kind == "lognormal":
        return _fit_lognormal(data, method)
    if kind == "gamma":
        return _fit_gamma(data, method)
    if kind == "weibull":
        return _fit_weibull(data, method)
    if kind == "beta":
        return _fit_beta(data, method)
    if kind == "triangular":
        return _fit_triangular(data, method)
    if kind == "pert":
        return _fit_pert(data, method)
    if kind == "binomial":
        return _fit_binomial(data, method, fixed)
    if kind == "poisson":
        return _fit_poisson(data, method)
    if kind == "negative_binomial":
        return _fit_negative_binomial(data, method)
    if kind == "geometric":
        return _fit_geometric(data, method)
    raise InvalidParameterError(
        f"Distribution {kind!r} is not supported for parameter fitting."
    )


def _numerical_standard_errors(
    kind: str,
    parameters: Mapping[str, Any],
    data: np.ndarray,
    estimated_keys: Sequence[str],
) -> dict[str, float] | None:
    keys = list(estimated_keys)
    if not keys:
        return {}
    theta = np.asarray([float(parameters[key]) for key in keys], dtype=float)

    def negative_log_likelihood(vector: np.ndarray) -> float:
        candidate = dict(parameters)
        for key, value in zip(keys, vector, strict=True):
            candidate[key] = float(value)
        try:
            spec = get_distribution(kind, candidate)
            with np.errstate(divide="ignore", invalid="ignore"):
                log_pdf = np.log(spec.pdf(data))
        except (InvalidParameterError, ValueError, FloatingPointError):
            return math.nan
        if not np.isfinite(log_pdf).all():
            return math.nan
        return -float(np.sum(log_pdf))

    n_params = len(theta)
    f0 = negative_log_likelihood(theta)
    if not math.isfinite(f0):
        return None
    steps = np.maximum(np.abs(theta) * 1e-4, 1e-5)
    hessian = np.zeros((n_params, n_params), dtype=float)
    for i in range(n_params):
        step_i = steps[i]
        plus = theta.copy()
        plus[i] += step_i
        minus = theta.copy()
        minus[i] -= step_i
        f_plus = negative_log_likelihood(plus)
        f_minus = negative_log_likelihood(minus)
        if not (math.isfinite(f_plus) and math.isfinite(f_minus)):
            return None
        hessian[i, i] = (f_plus - 2.0 * f0 + f_minus) / (step_i**2)
        for j in range(i):
            step_j = steps[j]
            pp = theta.copy()
            pp[i] += step_i
            pp[j] += step_j
            pm = theta.copy()
            pm[i] += step_i
            pm[j] -= step_j
            mp = theta.copy()
            mp[i] -= step_i
            mp[j] += step_j
            mm = theta.copy()
            mm[i] -= step_i
            mm[j] -= step_j
            values = [
                negative_log_likelihood(pp),
                negative_log_likelihood(pm),
                negative_log_likelihood(mp),
                negative_log_likelihood(mm),
            ]
            if not all(math.isfinite(value) for value in values):
                return None
            hessian[i, j] = hessian[j, i] = (
                values[0] - values[1] - values[2] + values[3]
            ) / (4.0 * step_i * step_j)
    try:
        covariance = np.linalg.inv(hessian)
    except np.linalg.LinAlgError:
        return None
    diagonal = np.diag(covariance)
    if not np.isfinite(diagonal).all() or np.any(diagonal <= 0):
        return None
    return {
        key: float(math.sqrt(variance))
        for key, variance in zip(keys, diagonal, strict=True)
    }


def _anderson_darling_statistic(data: np.ndarray, spec) -> float:
    ordered = np.sort(np.asarray(data, dtype=float))
    n = ordered.size
    cdf_values = np.asarray(spec.cdf(ordered), dtype=float)
    epsilon = np.finfo(float).eps
    cdf_values = np.clip(cdf_values, epsilon, 1.0 - epsilon)
    indices = np.arange(1, n + 1, dtype=float)
    summed = np.sum(
        (2.0 * indices - 1.0) * (np.log(cdf_values) + np.log(1.0 - cdf_values[::-1]))
    )
    return float(-n - summed / n)


def _continuous_goodness_of_fit(
    data: np.ndarray,
    spec,
    *,
    n_mc_samples: int,
    seed: int,
    n_parameters: int,
) -> dict[str, Any]:
    ks_result = stats.kstest(data, spec.cdf)
    ad_statistic = _anderson_darling_statistic(data, spec)
    ad_pvalue = None
    if n_mc_samples > 0:
        rng = np.random.default_rng(seed)
        null_statistics = np.empty(n_mc_samples, dtype=float)
        for index in range(n_mc_samples):
            simulated = spec.sample(rng, len(data))
            null_statistics[index] = _anderson_darling_statistic(
                simulated,
                spec,
            )
        ad_pvalue = float(
            (1 + np.sum(null_statistics >= ad_statistic)) / (n_mc_samples + 1)
        )

    chi_square_statistic = chi_square_pvalue = None
    chi_square_bins = chi_square_dof = None
    if len(data) >= 10:
        bins = min(10, len(data) // 5)
        if bins >= 2:
            quantiles = np.linspace(0.0, 1.0, bins + 1)[1:-1]
            edges = np.asarray(spec.ppf(quantiles), dtype=float)
            edges = np.unique(edges[np.isfinite(edges)])
            if edges.size >= 1:
                observed = np.histogram(data, bins=[-np.inf, *edges, np.inf])[0]
                edge_cdfs = np.clip(
                    np.asarray(spec.cdf(edges), dtype=float),
                    0.0,
                    1.0,
                )
                cell_probabilities = np.diff(np.concatenate(([0.0], edge_cdfs, [1.0])))
                expected = len(data) * cell_probabilities
                positive = expected > 0
                observed = observed[positive]
                expected = expected[positive]
                actual_bins = int(expected.size)
                if actual_bins >= 2:
                    statistic = float(np.sum((observed - expected) ** 2 / expected))
                    dof = actual_bins - 1 - n_parameters
                    if dof >= 1:
                        chi_square_statistic = statistic
                        chi_square_pvalue = float(stats.chi2.sf(statistic, dof))
                        chi_square_bins = actual_bins
                        chi_square_dof = dof
    return {
        "ks_statistic": float(ks_result.statistic),
        "ks_pvalue": float(ks_result.pvalue),
        "anderson_darling_statistic": ad_statistic,
        "anderson_darling_pvalue": ad_pvalue,
        "chi_square_statistic": chi_square_statistic,
        "chi_square_pvalue": chi_square_pvalue,
        "chi_square_bins": chi_square_bins,
        "chi_square_dof": chi_square_dof,
    }


def _discrete_goodness_of_fit(
    data: np.ndarray,
    kind: str,
    spec,
    n_parameters: int,
) -> dict[str, Any]:
    if kind == "geometric":
        start = 1
        upper_from_quantile = spec.ppf(0.9999)
        upper_cap = int(math.ceil(float(upper_from_quantile)))
        upper = max(int(round(float(np.max(data)))), upper_cap)
        if upper - start + 1 > 1000:
            return {}
        values = list(range(start, upper + 1))
        probabilities = np.asarray(spec.pdf(np.asarray(values)), dtype=float)
        tail_probability = max(0.0, 1.0 - float(np.sum(probabilities)))
        categories = values
    elif kind == "binomial":
        n = int(spec.n)
        if n + 1 > 1000:
            return {}
        categories = list(range(0, n + 1))
        probabilities = np.asarray(spec.pdf(np.asarray(categories)), dtype=float)
        tail_probability = 0.0
    else:
        start = 0
        upper_from_quantile = spec.ppf(0.9999)
        upper_cap = int(math.ceil(float(upper_from_quantile)))
        upper = max(int(round(float(np.max(data)))), upper_cap)
        if upper - start + 1 > 1000:
            return {}
        categories = list(range(start, upper + 1))
        probabilities = np.asarray(spec.pdf(np.asarray(categories)), dtype=float)
        tail_probability = max(0.0, 1.0 - float(np.sum(probabilities)))

    rounded = np.rint(data).astype(int)
    observed_counts = np.array(
        [int(np.sum(rounded == value)) for value in categories],
        dtype=float,
    )
    probabilities_list = list(probabilities)
    counts_list = list(observed_counts)
    if tail_probability > 1e-12:
        probabilities_list.append(tail_probability)
        counts_list.append(float(np.sum(rounded > categories[-1])))

    cells: list[tuple[float, float]] = []
    pending_obs = 0.0
    pending_exp = 0.0
    total = len(data)
    for obs, prob in zip(counts_list, probabilities_list, strict=True):
        expected = total * prob
        if expected <= 0:
            continue
        pending_obs += obs
        pending_exp += expected
        if pending_exp >= 5.0:
            cells.append((pending_obs, pending_exp))
            pending_obs = pending_exp = 0.0
    if pending_exp > 0:
        if cells:
            last_obs, last_exp = cells[-1]
            cells[-1] = (last_obs + pending_obs, last_exp + pending_exp)
        else:
            cells.append((pending_obs, pending_exp))
    if len(cells) < 2:
        return {}
    statistic = float(sum((obs - expected) ** 2 / expected for obs, expected in cells))
    dof = len(cells) - 1 - n_parameters
    if dof < 1:
        return {}
    return {
        "chi_square_statistic": statistic,
        "chi_square_pvalue": float(stats.chi2.sf(statistic, dof)),
        "chi_square_bins": len(cells),
        "chi_square_dof": dof,
    }


def fit_distribution(
    data: Iterable[float] | np.ndarray,
    distribution: str | type | Any,
    *,
    method: str = "mle",
    fixed_parameters: Mapping[str, Any] | None = None,
    n_mc_samples: int = 199,
    seed: int | None = None,
) -> FitResult:
    """Fit one candidate distribution to sample data.

    Parameters
    ----------
    data : iterable of float or numpy.ndarray
        One-dimensional observed sample (lists, arrays, pandas Series and
        other iterables are accepted). At least three finite, non-constant
        numeric observations are required.
    distribution : str, Distribution class or instance
        Distribution to fit (for example ``"normal"`` or ``Normal``).
    method : {"mle", "moments"}, default "mle"
        Estimation method. Distributions without an implementation for the
        requested method raise :class:`InvalidParameterError`.
    fixed_parameters : mapping, optional
        Fixed parameters; currently Binomial ``n`` is supported.
    n_mc_samples : int, default 199
        Number of Monte Carlo samples for deterministic Anderson-Darling
        p-values (set 0 to omit the p-value).
    seed : int, optional
        Seed for Monte Carlo p-values (default 0 when omitted).

    Returns
    -------
    FitResult
        Structured fitted parameters, standard errors, information criteria
        and goodness-of-fit diagnostics.

    Raises
    ------
    InvalidParameterError
        If data are invalid, the distribution is not fittable for the
        requested method, or the fit fails.
    UnknownDistributionError
        If the candidate distribution is not registered.
    """
    effective_seed = _validate_fit_options(method, n_mc_samples, seed)
    kind = _resolve_candidate(distribution)
    if fixed_parameters is None:
        fixed: dict[str, Any] = {}
    elif isinstance(fixed_parameters, Mapping):
        fixed = dict(fixed_parameters)
    else:
        raise InvalidParameterError(
            "fixed_parameters must be a mapping of parameter names to values."
        )
    samples = _validate_samples(data)
    _estimate_count(kind, samples, fixed)
    try:
        parameters, standard_errors, method_used, warnings_list, estimated_keys = (
            _fit_parameters(kind, samples, method, fixed)
        )
    except InvalidParameterError:
        raise
    except Exception as exc:
        raise InvalidParameterError(
            f"Failed to fit distribution {kind!r}: {exc}"
        ) from exc

    try:
        spec = get_distribution(kind, parameters)
    except Exception as exc:
        raise InvalidParameterError(
            f"Fitted parameters for {kind!r} are invalid: {exc}"
        ) from exc

    pdf_values = np.asarray(spec.pdf(samples), dtype=float)
    if np.any(pdf_values <= 0) or not np.isfinite(pdf_values).all():
        raise InvalidParameterError(
            f"Fitted distribution {kind!r} assigns zero/non-finite likelihood "
            "to some observations."
        )
    log_likelihood = float(np.sum(np.log(pdf_values)))
    if not math.isfinite(log_likelihood):
        raise InvalidParameterError(
            f"Log-likelihood is not finite for fitted distribution {kind!r}."
        )
    n_parameters = len(estimated_keys)
    n_observations = len(samples)
    aic = float(2.0 * n_parameters - 2.0 * log_likelihood)
    bic = float(n_parameters * math.log(n_observations) - 2.0 * log_likelihood)

    if standard_errors is None and kind not in {
        "normal",
        "exponential",
        "poisson",
        "binomial",
        "geometric",
        "uniform",
        "lognormal",
    }:
        standard_errors = _numerical_standard_errors(
            kind,
            parameters,
            samples,
            estimated_keys,
        )
    if standard_errors is not None:
        standard_errors = {
            key: float(value)
            for key, value in standard_errors.items()
            if key in estimated_keys
        }

    if kind in _DISCRETE_KINDS:
        fit_details = _discrete_goodness_of_fit(
            samples,
            kind,
            spec,
            n_parameters,
        )
    else:
        fit_details = _continuous_goodness_of_fit(
            samples,
            spec,
            n_mc_samples=int(n_mc_samples),
            seed=effective_seed,
            n_parameters=n_parameters,
        )

    return FitResult(
        distribution=kind,
        parameters=parameters,
        standard_errors=standard_errors,
        log_likelihood=log_likelihood,
        aic=aic,
        bic=bic,
        n_observations=n_observations,
        method=method_used,
        ks_statistic=fit_details.get("ks_statistic"),
        ks_pvalue=fit_details.get("ks_pvalue"),
        anderson_darling_statistic=fit_details.get("anderson_darling_statistic"),
        anderson_darling_pvalue=fit_details.get("anderson_darling_pvalue"),
        chi_square_statistic=fit_details.get("chi_square_statistic"),
        chi_square_pvalue=fit_details.get("chi_square_pvalue"),
        chi_square_bins=fit_details.get("chi_square_bins"),
        chi_square_dof=fit_details.get("chi_square_dof"),
        seed=seed,
        warnings=tuple(warnings_list),
    )


def fit_distributions(
    data: Iterable[float] | np.ndarray,
    candidates: Sequence[Any] | None = None,
    *,
    method: str = "mle",
    fixed_parameters: Mapping[str, Any] | None = None,
    n_mc_samples: int = 199,
    seed: int | None = None,
) -> FitResults:
    """Fit several candidate distributions and rank them by AIC.

    Failed/incompatible candidates are skipped and recorded in
    ``FitResults.warnings``; if no candidate can be fitted an
    :class:`InvalidParameterError` is raised. Results are sorted by ascending
    AIC (lower is better). ``fixed_parameters`` are forwarded only to the
    Binomial candidate (``n`` is the only supported fixed parameter).

    Parameters are estimates from finite samples; with a few thousand
    synthetic observations, parameters are typically recovered within a few
    percent of their generating values (tested with explicit tolerances).
    """
    effective_seed = _validate_fit_options(method, n_mc_samples, seed)
    if fixed_parameters is not None and not isinstance(fixed_parameters, Mapping):
        raise InvalidParameterError(
            "fixed_parameters must be a mapping of parameter names to values."
        )
    samples = _validate_samples(data)
    resolved = candidates if candidates is not None else DEFAULT_CANDIDATES
    if isinstance(resolved, (str, bytes)) or not isinstance(resolved, Sequence):
        raise InvalidParameterError(
            "candidates must be a sequence of distribution names/classes."
        )
    if len(resolved) == 0:
        raise InvalidParameterError(
            "candidates must contain at least one distribution."
        )
    results: list[FitResult] = []
    warnings_list: list[str] = []
    errors: list[str] = []
    for candidate in resolved:
        try:
            kind = _resolve_candidate(candidate)
            result = fit_distribution(
                samples,
                candidate,
                method=method,
                fixed_parameters=fixed_parameters if kind == "binomial" else None,
                n_mc_samples=n_mc_samples,
                seed=effective_seed if seed is not None else None,
            )
        except (InvalidParameterError, UnknownDistributionError) as exc:
            kind = getattr(candidate, "kind", candidate)
            message = f"Skipped candidate {kind!r}: {exc}"
            warnings_list.append(message)
            errors.append(message)
            continue
        results.append(result)
        warnings_list.extend(
            f"{result.distribution}: {warning}" for warning in result.warnings
        )
    if not results:
        raise InvalidParameterError(
            "No candidate distribution could be fitted to the data. " + " ".join(errors)
        )
    results.sort(key=lambda item: item.aic)
    return FitResults(results, warnings=warnings_list)
