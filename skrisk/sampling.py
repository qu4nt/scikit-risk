"""Variance-reduction sampling strategies for Monte Carlo simulation.

The sampler abstraction supports:

- ``monte_carlo`` (default): pseudo-random draws from the fixed per-node
  deterministic streams, preserving the original RNG scheme exactly;
- ``latin_hypercube`` (LHS): one randomly jittered draw per marginal stratum
  per stochastic node;
- ``sobol``: randomized quasi-Monte Carlo points from a scrambled Sobol
  sequence;
- ``halton``: randomized quasi-Monte Carlo points from a scrambled Halton
  sequence.

LHS and QMC sampling work by transforming low-discrepancy uniform variates
through each marginal inverse CDF.  Uniform matrices are generated once for
the requested simulation size and then sliced by the simulation engine, so
results are identical for every ``chunk_size``.  LHS uses node-name-derived
streams, keeping nodes independent and declaration-order invariant; QMC uses
a deterministic dimension ordering and therefore depends on the set of
stochastic nodes.  Correlated groups retain their Gaussian-copula / Iman-Conover
joint dependence construction using the selected sampler for their underlying
uniform or marginal draws.
"""

from __future__ import annotations

import inspect
import math
import numbers
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import stats

from .correlations import (
    _build_correlation_variable,
    _correlation_factor,
    latent_correlation_from_spearman,
    validate_correlation_matrix,
)
from .distributions import (
    Categorical,
    Distribution,
    available_distributions,
    get_distribution,
)
from .exceptions import InvalidParameterError
from .rng import DistributionStream, sampling_rng

__all__ = [
    "SAMPLING_METHODS",
    "Sampler",
    "create_sampler",
    "get_sampler",
    "inverse_cdf_transform",
    "list_sampling_methods",
    "normalize_sampling_method",
    "normalize_sampler",
]

SAMPLING_METHODS: tuple[str, ...] = (
    "monte_carlo",
    "latin_hypercube",
    "sobol",
    "halton",
)

_SAMPLING_ALIASES = {
    "monte_carlo": "monte_carlo",
    "montecarlo": "monte_carlo",
    "monte_carlo_sampling": "monte_carlo",
    "mc": "monte_carlo",
    "iid": "monte_carlo",
    "random": "monte_carlo",
    "pseudo_random": "monte_carlo",
    "prng": "monte_carlo",
    "latin_hypercube": "latin_hypercube",
    "latin_hypercube_sampling": "latin_hypercube",
    "latin_hypercube_sampler": "latin_hypercube",
    "latinhypercube": "latin_hypercube",
    "lhs": "latin_hypercube",
    "sobol": "sobol",
    "scrambled_sobol": "sobol",
    "randomized_sobol": "sobol",
    "qmc_sobol": "sobol",
    "qmc": "sobol",
    "rqmc": "sobol",
    "randomized_qmc": "sobol",
    "halton": "halton",
    "scrambled_halton": "halton",
    "randomized_halton": "halton",
    "qmc_halton": "halton",
}

_QMC_METHODS = frozenset({"sobol", "halton"})


def normalize_sampling_method(method: Any) -> str:
    """Return the canonical sampling method name for a string or alias."""
    if isinstance(method, Sampler):
        return method.method
    if not isinstance(method, str) or not method.strip():
        raise InvalidParameterError(
            "sampling method must be a non-empty string or Sampler; "
            f"available methods: {', '.join(SAMPLING_METHODS)}."
        )
    key = method.strip().lower().replace("-", "_").replace(" ", "_")
    canonical = _SAMPLING_ALIASES.get(key)
    if canonical is None:
        raise InvalidParameterError(
            f"Unknown sampling method {method!r}; available methods: "
            f"{', '.join(SAMPLING_METHODS)}."
        )
    return canonical


@dataclass(frozen=True)
class Sampler:
    """Configuration for a simulation sampling strategy.

    Parameters
    ----------
    method : str, default "monte_carlo"
        Canonical method or alias: ``monte_carlo`` (``mc``),
        ``latin_hypercube`` (``lhs``), ``sobol`` (scrambled QMC) or
        ``halton`` (scrambled QMC).
    scramble : bool, default True
        Whether randomized QMC methods use Owen scrambling. Ignored for
        Monte Carlo and Latin Hypercube sampling.
    """

    method: str = "monte_carlo"
    scramble: bool = True

    def __post_init__(self) -> None:
        canonical = normalize_sampling_method(self.method)
        if not isinstance(self.scramble, bool):
            raise InvalidParameterError("scramble must be a boolean.")
        object.__setattr__(self, "method", canonical)
        if canonical not in _QMC_METHODS:
            object.__setattr__(self, "scramble", True)

    @property
    def is_monte_carlo(self) -> bool:
        """Whether this is plain Monte Carlo sampling."""
        return self.method == "monte_carlo"

    @property
    def is_qmc(self) -> bool:
        """Whether this is a randomized quasi-Monte Carlo method."""
        return self.method in _QMC_METHODS

    @property
    def randomized(self) -> bool:
        """Whether the method uses randomized sampling."""
        if self.is_monte_carlo:
            return True
        if self.method == "latin_hypercube":
            return True
        return self.scramble

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly sampling configuration mapping."""
        data: dict[str, Any] = {"method": self.method}
        if self.is_qmc:
            data["scramble"] = self.scramble
            data["randomized"] = self.scramble
        elif self.method == "latin_hypercube":
            data["stratified"] = True
            data["randomized"] = True
        return data

    @staticmethod
    def _validate_positive_int(value: Any, name: str) -> int:
        if (
            isinstance(value, bool)
            or not isinstance(value, numbers.Integral)
            or int(value) <= 0
        ):
            raise InvalidParameterError(f"{name} must be a positive integer.")
        return int(value)

    def sample_unit_hypercube(
        self,
        dimensions: int,
        nsim: int,
        seed: Any,
        *,
        identifier: str = "",
    ) -> np.ndarray:
        """Return an ``(nsim, dimensions)`` matrix of uniform variates.

        The generation is deterministic for a fixed seed, method, identifier
        and size, and independent of simulation chunk sizes.  Sobol sequences
        are generated at the next power-of-two length and sliced to ``nsim``,
        avoiding unbalanced-sequence warnings while preserving reproducibility.
        """
        dimensions = self._validate_positive_int(dimensions, "dimensions")
        nsim = self._validate_positive_int(nsim, "nsim")
        if self.method == "monte_carlo":
            rng = sampling_rng(seed, self.method, identifier)
            return rng.random((nsim, dimensions))
        if self.method == "latin_hypercube":
            result = np.empty((nsim, dimensions), dtype=float)
            for index in range(dimensions):
                scoped = f"{identifier}\x1fdimension:{index}"
                rng = sampling_rng(seed, self.method, scoped)
                permutation = rng.permutation(nsim)
                jitter = rng.random(nsim)
                result[:, index] = (permutation + jitter) / float(nsim)
            return result
        rng = sampling_rng(seed, self.method, identifier)
        try:
            if self.method == "sobol":
                engine = stats.qmc.Sobol(
                    d=dimensions,
                    scramble=self.scramble,
                    rng=rng,
                )
                power = max(1, int(math.ceil(math.log2(nsim))))
                points = engine.random_base2(power)[:nsim]
            else:
                engine = stats.qmc.Halton(
                    d=dimensions,
                    scramble=self.scramble,
                    rng=rng,
                )
                points = engine.random(nsim)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"Cannot generate {self.method} samples for {dimensions} "
                f"dimensions: {exc}"
            ) from exc
        return np.asarray(points, dtype=float)

    sample = sample_unit_hypercube

    def sample_uniforms(
        self,
        node_names: Sequence[str],
        nsim: int,
        seed: Any,
        *,
        identifier: str = "",
    ) -> dict[str, np.ndarray]:
        """Generate uniform draws keyed by stochastic node name.

        Monte Carlo and LHS streams are derived independently per node so
        edits or declaration reordering of unrelated nodes do not change a
        node's draws.  Joint QMC sequences use node names sorted
        lexicographically as their deterministic coordinate order.
        """
        if isinstance(node_names, str):
            names = (node_names,)
        elif isinstance(node_names, Sequence) and not isinstance(
            node_names, (bytes, bytearray)
        ):
            names = tuple(node_names)
        else:
            raise InvalidParameterError(
                "node_names must be a sequence of stochastic node names."
            )
        if not all(isinstance(name, str) and name for name in names):
            raise InvalidParameterError("node_names must contain non-empty strings.")
        if len(set(names)) != len(names):
            raise InvalidParameterError("node_names must be unique.")
        nsim = self._validate_positive_int(nsim, "nsim")
        if not names:
            return {}
        if self.method in {"monte_carlo", "latin_hypercube"}:
            result: dict[str, np.ndarray] = {}
            for name in names:
                scoped = f"{identifier}\x1fnode:{name}" if identifier else name
                rng = sampling_rng(seed, self.method, scoped)
                if self.method == "monte_carlo":
                    result[name] = rng.random(nsim)
                else:
                    permutation = rng.permutation(nsim)
                    jitter = rng.random(nsim)
                    result[name] = (permutation + jitter) / float(nsim)
            return result
        ordered = tuple(sorted(names))
        matrix = self.sample_unit_hypercube(
            len(ordered),
            nsim,
            seed,
            identifier=identifier,
        )
        return {name: matrix[:, index] for index, name in enumerate(ordered)}


def normalize_sampler(value: Any = None) -> Sampler:
    """Normalize ``None``, a method string or a mapping into a :class:`Sampler`."""
    if value is None:
        return Sampler()
    if isinstance(value, Sampler):
        return value
    if isinstance(value, str):
        return Sampler(value)
    if isinstance(value, Mapping):
        unknown = set(value) - {
            "method",
            "sampling_method",
            "scramble",
            "stratified",
            "randomized",
        }
        if unknown:
            raise InvalidParameterError(
                f"Unknown sampler configuration keys: {sorted(unknown)}."
            )
        method = value.get("method", value.get("sampling_method", "monte_carlo"))
        scramble = value.get("scramble", True)
        return Sampler(method=method, scramble=scramble)
    raise InvalidParameterError(
        "sampling must be a method name, Sampler, mapping or None."
    )


def get_sampler(method: Any = "monte_carlo", *, scramble: bool = True) -> Sampler:
    """Return a configured :class:`Sampler` for ``method``."""
    if isinstance(method, Sampler) and scramble is True:
        return method
    if isinstance(method, Mapping):
        config = dict(method)
        if scramble is not True and "scramble" not in config:
            config["scramble"] = scramble
        return normalize_sampler(config)
    return Sampler(method=method, scramble=scramble)


create_sampler = get_sampler


def list_sampling_methods() -> tuple[str, ...]:
    """Return the canonical sampling method names."""
    return SAMPLING_METHODS


def _normalize_distribution_spec(
    distribution: Any,
    parameters: Mapping[str, Any] | None,
) -> tuple[Any, dict[str, Any]]:
    params = dict(parameters or {})
    if (
        isinstance(distribution, str)
        and not hasattr(np.random.default_rng(0), distribution)
        and distribution in available_distributions()
    ):
        return get_distribution(distribution, params), {}
    return distribution, params


def _legacy_parameters(name: str, parameters: Mapping[str, Any]) -> dict[str, Any]:
    signature = inspect.signature(getattr(np.random.default_rng(0), name))
    bound = signature.bind(size=1, **dict(parameters))
    bound.apply_defaults()
    arguments = dict(bound.arguments)
    arguments.pop("size", None)
    arguments.pop("dtype", None)
    arguments.pop("out", None)
    return arguments


def _legacy_scipy_reference(
    name: str,
    parameters: Mapping[str, Any],
) -> tuple[Any | None, bool]:
    """Map a legacy NumPy Generator distribution to a SciPy reference.

    Returns ``(frozen_distribution, is_discrete)``.  ``(None, False)`` is
    returned when no inverse-CDF reference exists.
    """
    if not isinstance(name, str) or not hasattr(np.random.default_rng(0), name):
        return None, False
    try:
        params = _legacy_parameters(name, parameters)
    except (AttributeError, TypeError, ValueError):
        return None, False
    try:
        if name == "beta":
            return stats.beta(float(params["a"]), float(params["b"])), False
        if name == "binomial":
            return stats.binom(
                n=int(params["n"]),
                p=float(params["p"]),
            ), True
        if name == "exponential":
            return stats.expon(scale=float(params["scale"])), False
        if name == "gamma":
            return (
                stats.gamma(
                    a=float(params["shape"]),
                    scale=float(params["scale"]),
                ),
                False,
            )
        if name == "geometric":
            return stats.geom(p=float(params["p"])), True
        if name == "gumbel":
            return (
                stats.gumbel_r(
                    loc=float(params["loc"]),
                    scale=float(params["scale"]),
                ),
                False,
            )
        if name == "laplace":
            return (
                stats.laplace(
                    loc=float(params["loc"]),
                    scale=float(params["scale"]),
                ),
                False,
            )
        if name == "logistic":
            return (
                stats.logistic(
                    loc=float(params["loc"]),
                    scale=float(params["scale"]),
                ),
                False,
            )
        if name == "lognormal":
            return (
                stats.lognorm(
                    s=float(params["sigma"]),
                    scale=math.exp(float(params["mean"])),
                ),
                False,
            )
        if name == "negative_binomial":
            return (
                stats.nbinom(
                    n=int(params["n"]),
                    p=float(params["p"]),
                ),
                True,
            )
        if name == "normal":
            return (
                stats.norm(
                    loc=float(params["loc"]),
                    scale=float(params["scale"]),
                ),
                False,
            )
        if name == "pareto":
            return stats.lomax(c=float(params["a"])), False
        if name == "poisson":
            return stats.poisson(mu=float(params["lam"])), True
        if name == "power":
            return stats.powerlaw(a=float(params["a"])), False
        if name == "rayleigh":
            return stats.rayleigh(scale=float(params["scale"])), False
        if name == "standard_normal":
            return stats.norm(), False
        if name == "triangular":
            left = float(params["left"])
            right = float(params["right"])
            if right <= left:
                return None, False
            return (
                stats.triang(
                    c=(float(params["mode"]) - left) / (right - left),
                    loc=left,
                    scale=right - left,
                ),
                False,
            )
        if name == "uniform":
            low = float(params["low"])
            high = float(params["high"])
            if high < low:
                return None, False
            if high == low:
                return None, False
            return stats.uniform(loc=low, scale=high - low), False
        if name == "vonmises":
            return (
                stats.vonmises(
                    float(params["kappa"]),
                    loc=float(params["mu"]),
                ),
                False,
            )
        if name == "wald":
            scale = float(params["scale"])
            return (
                stats.invgauss(
                    mu=float(params["mean"]) / scale,
                    scale=scale,
                ),
                False,
            )
        if name == "weibull":
            return stats.weibull_min(c=float(params["a"])), False
        if name == "zipf":
            return stats.zipf(a=float(params["a"])), True
    except (KeyError, TypeError, ValueError, ZeroDivisionError, OverflowError):
        return None, False
    return None, False


def _degenerate_legacy_value(
    distribution: str,
    parameters: Mapping[str, Any],
) -> float | None:
    if distribution in {"uniform", "triangular"}:
        try:
            params = _legacy_parameters(distribution, parameters)
        except (TypeError, ValueError):
            return None
        if distribution == "uniform":
            low = float(params["low"])
            high = float(params["high"])
            if low == high:
                return low
            return None
        left = float(params["left"])
        right = float(params["right"])
        if left == right:
            return left
        return None
    if distribution == "standard_normal":
        return None
    return None


def inverse_cdf_transform(
    distribution: Any,
    parameters: Mapping[str, Any] | None,
    uniforms: Any,
    *,
    context: str = "distribution",
) -> np.ndarray:
    """Transform uniform variates through a marginal inverse CDF.

    Supports every ``Distribution`` object (including categorical, discrete,
    empirical, histogram and truncated distributions) and legacy NumPy
    ``Generator`` distribution names via equivalent SciPy distributions.
    """
    raw = np.asarray(uniforms, dtype=float)
    epsilon = np.finfo(float).eps
    clipped = np.clip(raw, epsilon, 1.0 - epsilon)
    spec, params = _normalize_distribution_spec(distribution, parameters)
    if isinstance(spec, Distribution):
        try:
            values = spec.ppf(clipped)
        except Exception as exc:  # noqa: BLE001 - surface actionable error
            raise InvalidParameterError(
                f"Inverse-CDF sampling for {context} failed for distribution "
                f"{getattr(spec, 'kind', type(spec).__name__)!r}: {exc}"
            ) from exc
        array = np.asarray(values)
        if isinstance(spec, Categorical):
            return array
        try:
            dtype = spec._sample_dtype()
        except Exception:  # noqa: BLE001 - custom distributions may omit it
            return array
        try:
            return array.astype(dtype)
        except (TypeError, ValueError):
            return array
    if isinstance(spec, str):
        degenerate = _degenerate_legacy_value(spec, params)
        if degenerate is not None:
            return np.full(raw.shape, degenerate, dtype=float)
        reference, is_discrete = _legacy_scipy_reference(spec, params)
        if reference is None:
            raise InvalidParameterError(
                f"Sampling method requires inverse-CDF support for {context} "
                f"(distribution {spec!r} could not be mapped to a marginal "
                "quantile function). Use a Distribution object from "
                "skrisk.distributions or plain Monte Carlo sampling."
            )
        try:
            values = reference.ppf(clipped)
        except Exception as exc:  # noqa: BLE001 - surface actionable error
            raise InvalidParameterError(
                f"Inverse-CDF sampling for {context} failed for distribution "
                f"{spec!r}: {exc}"
            ) from exc
        array = np.asarray(values)
        if is_discrete:
            return array.astype(np.int64)
        return array.astype(float)
    raise InvalidParameterError(
        f"Unsupported distribution specification for {context}: {type(spec).__name__}."
    )


def sample_correlated_group(
    sampler: Sampler,
    seed: Any,
    node_names: Sequence[str],
    target_matrix: Any,
    distributions: Mapping[str, tuple[Any, Mapping[str, Any]]],
    nsim: int,
    *,
    streams: Mapping[str, DistributionStream] | None = None,
) -> tuple[dict[str, np.ndarray], str]:
    """Sample one correlated group using LHS/QMC base draws.

    Continuous marginals use a Gaussian copula on low-discrepancy latent
    normal scores; discrete or non-invertible marginals use Iman-Conover rank
    assignment of low-discrepancy marginal draws.  Block/chunk consistency is
    preserved by generating the full requested sample once.
    """
    names = tuple(node_names)
    target = validate_correlation_matrix(target_matrix)
    if target.shape != (len(names), len(names)):
        raise InvalidParameterError(
            f"Correlation matrix dimensions {target.shape} do not match "
            f"{len(names)} nodes."
        )
    latent_correlation = latent_correlation_from_spearman(target)
    factor = _correlation_factor(latent_correlation)
    streams = streams or {}
    variables = {}
    for name in names:
        if name not in distributions:
            raise InvalidParameterError(
                f"Missing distribution specification for correlated node {name!r}."
            )
        distribution, parameters = distributions[name]
        variables[name] = _build_correlation_variable(
            name,
            distribution,
            parameters,
            streams.get(name),  # type: ignore[arg-type]
        )
    methods = {variable.method for variable in variables.values()}
    if methods == {"gaussian_copula"}:
        method_label = "gaussian_copula"
    elif methods == {"iman_conover"}:
        method_label = "iman_conover"
    else:
        method_label = "gaussian_copula+iman_conover"

    group_key = ",".join(sorted(names))
    group_uniforms = sampler.sample_uniforms(
        names,
        nsim,
        seed,
        identifier=f"correlation:{group_key}",
    )
    uniform_matrix = np.column_stack([group_uniforms[name] for name in names])
    epsilon = np.finfo(float).eps
    clipped = np.clip(uniform_matrix, epsilon, 1.0 - epsilon)
    latent = (stats.norm.ppf(clipped) @ factor.T).reshape(nsim, len(names))

    samples: dict[str, np.ndarray] = {}
    for column, name in enumerate(names):
        variable = variables[name]
        distribution, parameters = distributions[name]
        if variable.ppf is not None:
            correlated_uniforms = stats.norm.cdf(latent[:, column])
            correlated_uniforms = np.clip(
                correlated_uniforms,
                epsilon,
                1.0 - epsilon,
            )
            samples[name] = np.asarray(
                variable.ppf(correlated_uniforms),
                dtype=float,
            )
        else:
            marginal_uniforms = sampler.sample_uniforms(
                (name,),
                nsim,
                seed,
                identifier=f"correlation_marginal:{group_key}",
            )[name]
            marginal = inverse_cdf_transform(
                distribution,
                parameters,
                marginal_uniforms,
                context=f"correlated node {name!r}",
            )
            scores = latent[:, column]
            order = np.argsort(scores, kind="mergesort")
            sorted_values = np.sort(marginal, kind="mergesort")
            values = np.empty_like(marginal)
            values[order] = sorted_values
            samples[name] = values
    return samples, method_label


def sample_distribution_nodes(
    sampler: Sampler,
    seed: Any,
    distributions: Mapping[str, tuple[Any, Mapping[str, Any]]],
    nsim: int,
    *,
    correlations: Sequence[tuple[Sequence[str], Any]] = (),
    streams: Mapping[str, DistributionStream] | None = None,
) -> dict[str, np.ndarray]:
    """Generate complete samples for every distribution node using ``sampler``.

    ``distributions`` maps node names to normalized ``(distribution,
    parameters)`` pairs.  Correlated groups are handled as joint low-discrepancy
    blocks; all other nodes receive independent per-node draws.
    """
    if sampler.is_monte_carlo:
        raise InvalidParameterError(
            "sample_distribution_nodes is intended for LHS/QMC sampling; "
            "Monte Carlo uses the engine's deterministic streams directly."
        )
    names = tuple(distributions)
    correlated: dict[str, int] = {}
    groups: list[tuple[tuple[str, ...], Any]] = []
    for index, (group_names, target_matrix) in enumerate(correlations):
        group = tuple(group_names)
        groups.append((group, target_matrix))
        for name in group:
            if name in correlated:
                raise InvalidParameterError(
                    f"Node {name!r} appears in multiple correlation groups."
                )
            correlated[name] = index
    samples: dict[str, np.ndarray] = {}
    for index, (group_names, target_matrix) in enumerate(groups):
        group_samples, _ = sample_correlated_group(
            sampler,
            seed,
            group_names,
            target_matrix,
            distributions,
            nsim,
            streams=streams,
        )
        samples.update(group_samples)
    independent = tuple(name for name in names if name not in correlated)
    if independent:
        uniforms = sampler.sample_uniforms(
            independent,
            nsim,
            seed,
            identifier="independent",
        )
        for name in independent:
            distribution, parameters = distributions[name]
            samples[name] = inverse_cdf_transform(
                distribution,
                parameters,
                uniforms[name],
                context=f"distribution node {name!r}",
            )
    return samples
