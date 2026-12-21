"""Correlated-input sampling with Gaussian copulas and Iman-Conover ranks.

The target correlation matrix is interpreted as target **Spearman rank
correlations** between stochastic nodes. Continuous marginal distributions are
sampled with a Gaussian copula: correlated latent standard normals are
transformed through their marginal inverse CDFs (probability integral
transform). Discrete or otherwise non-invertible marginals use an
Iman-Conover-style rank adjustment: independent marginal samples are reordered
according to the ranks of the same correlated latent normal scores, preserving
the sampled marginal values (and therefore their distribution) exactly.

For a bivariate normal latent correlation ``rho`` the expected Spearman
correlation is ``(6 / pi) * arcsin(rho / 2)``; target Spearman correlations are
therefore converted elementwise to latent Pearson correlations with
``rho = 2 * sin(pi * target / 6)`` before factorization. Finite samples,
discrete ties and non-normal marginals can make achieved Pearson correlations
differ from the Spearman targets; achieved rank correlations are reported in
:attr:`skrisk.results.SimulationResult.correlation_diagnostics`.

Joint streams are derived from the model seed and the ordered group node names
with domain separation from independent node streams, and fixed-size blocks
make correlated sampling deterministic, prefix-stable and independent of
simulation chunk sizes and unrelated nodes.
"""

from __future__ import annotations

import inspect
import math
import numbers
from collections.abc import Mapping, Sequence
from typing import Any, Callable

import numpy as np
from scipy import stats

from .distributions import (
    DiscreteDistribution,
    Distribution,
    available_distributions,
    get_distribution,
)
from .exceptions import InvalidParameterError
from .rng import (
    STREAM_BLOCK_SIZE,
    DistributionStream,
    correlation_rng,
)

__all__ = [
    "CorrelationGroupSampler",
    "correlation_diagnostics",
    "latent_correlation_from_spearman",
    "spearman_correlation_matrix",
    "validate_correlation_matrix",
]

_LEGACY_DISCRETE = frozenset(
    {
        "binomial",
        "geometric",
        "negative_binomial",
        "poisson",
        "zipf",
    }
)


def validate_correlation_matrix(matrix: Any, *, tolerance: float = 1e-8) -> np.ndarray:
    """Validate and return a target correlation matrix as float array.

    The matrix must be numeric, square (at least two nodes), finite, symmetric,
    have a unit diagonal, entries within ``[-1, 1]`` and be positive
    semidefinite. Singular positive-semidefinite matrices (for example perfect
    correlation ``[[1, 1], [1, 1]]``) are accepted.

    Raises
    ------
    InvalidParameterError
        With an actionable explanation when a constraint is violated.
    """
    try:
        array = np.asarray(matrix, dtype=float)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"Correlation matrix must be numeric: {exc}"
        ) from exc
    if array.ndim != 2 or array.shape[0] != array.shape[1]:
        raise InvalidParameterError(
            f"Correlation matrix dimensions {array.shape} must be square "
            "(expected (n, n))."
        )
    if array.shape[0] < 2:
        raise InvalidParameterError(
            "Correlations require a matrix for at least two nodes."
        )
    if not np.isfinite(array).all():
        raise InvalidParameterError(
            "Correlation matrix must contain only finite values."
        )
    if not np.allclose(array, array.T, atol=tolerance):
        raise InvalidParameterError("Correlation matrix must be symmetric.")
    if not np.allclose(np.diag(array), 1.0, atol=tolerance):
        raise InvalidParameterError("Correlation matrix diagonal must be 1.")
    if np.any(np.abs(array) > 1.0 + tolerance):
        raise InvalidParameterError(
            "Correlation matrix entries must be between -1 and 1."
        )
    symmetric = (array + array.T) / 2.0
    eigenvalues = np.linalg.eigvalsh(symmetric)
    if float(eigenvalues[0]) < -tolerance:
        raise InvalidParameterError(
            "Correlation matrix must be positive semidefinite "
            f"(minimum eigenvalue {float(eigenvalues[0]):.6g})."
        )
    return array.copy()


def latent_correlation_from_spearman(target: Any) -> np.ndarray:
    """Convert a target Spearman matrix into a latent Gaussian correlation.

    Uses the bivariate normal relation
    ``spearman = (6 / pi) * arcsin(latent / 2)``, inverted elementwise with
    ``latent = 2 * sin(pi * spearman / 6)``. If the elementwise transform
    introduces a negative eigenvalue due to finite precision or an unusual
    positive-semidefinite target, the result is projected back to the nearest
    correlation matrix.
    """
    target_array = validate_correlation_matrix(target)
    symmetric = (target_array + target_array.T) / 2.0
    latent = 2.0 * np.sin(np.pi * symmetric / 6.0)
    np.fill_diagonal(latent, 1.0)
    latent = (latent + latent.T) / 2.0
    return _nearest_correlation(latent)


def _nearest_correlation(matrix: np.ndarray) -> np.ndarray:
    """Return a positive-semidefinite correlation matrix close to ``matrix``."""
    array = (matrix + matrix.T) / 2.0
    np.fill_diagonal(array, 1.0)
    for _ in range(100):
        eigenvalues, eigenvectors = np.linalg.eigh(array)
        if float(eigenvalues[0]) >= -1e-12:
            break
        clipped = np.clip(eigenvalues, 0.0, None)
        array = (eigenvectors * clipped) @ eigenvectors.T
        diagonal = np.sqrt(np.maximum(np.diag(array), np.finfo(float).tiny))
        array = array / np.outer(diagonal, diagonal)
        array = (array + array.T) / 2.0
        np.fill_diagonal(array, 1.0)
    eigenvalues, eigenvectors = np.linalg.eigh(array)
    clipped = np.clip(eigenvalues, 0.0, None)
    projected = (eigenvectors * clipped) @ eigenvectors.T
    diagonal = np.sqrt(np.maximum(np.diag(projected), np.finfo(float).tiny))
    projected = projected / np.outer(diagonal, diagonal)
    projected = (projected + projected.T) / 2.0
    np.fill_diagonal(projected, 1.0)
    return projected


def _correlation_factor(correlation: np.ndarray) -> np.ndarray:
    eigenvalues, eigenvectors = np.linalg.eigh(correlation)
    clipped = np.clip(eigenvalues, 0.0, None)
    return eigenvectors * np.sqrt(clipped)


def _legacy_parameters(name: str, parameters: Mapping[str, Any]) -> dict[str, Any]:
    signature = inspect.signature(getattr(np.random.default_rng(0), name))
    bound = signature.bind(size=1, **dict(parameters))
    bound.apply_defaults()
    arguments = dict(bound.arguments)
    arguments.pop("size", None)
    return arguments


def _legacy_scipy_distribution(
    name: str,
    parameters: Mapping[str, Any],
) -> tuple[Any | None, bool]:
    """Map a legacy NumPy Generator distribution to a frozen SciPy reference."""
    if name in _LEGACY_DISCRETE:
        return None, True
    try:
        params = _legacy_parameters(name, parameters)
    except (TypeError, ValueError):
        return None, False
    if name == "beta":
        return stats.beta(params["a"], params["b"]), False
    if name == "exponential":
        return stats.expon(scale=params["scale"]), False
    if name == "gamma":
        return stats.gamma(a=params["shape"], scale=params["scale"]), False
    if name == "gumbel":
        return stats.gumbel_r(loc=params["loc"], scale=params["scale"]), False
    if name == "laplace":
        return stats.laplace(loc=params["loc"], scale=params["scale"]), False
    if name == "logistic":
        return stats.logistic(loc=params["loc"], scale=params["scale"]), False
    if name == "lognormal":
        return (
            stats.lognorm(s=params["sigma"], scale=math.exp(params["mean"])),
            False,
        )
    if name == "normal":
        return stats.norm(loc=params["loc"], scale=params["scale"]), False
    if name == "pareto":
        return stats.lomax(c=params["a"]), False
    if name == "power":
        return stats.powerlaw(a=params["a"]), False
    if name == "rayleigh":
        return stats.rayleigh(scale=params["scale"]), False
    if name == "standard_normal":
        return stats.norm(), False
    if name == "triangular":
        left = params["left"]
        right = params["right"]
        if right <= left:
            return None, False
        mode = params["mode"]
        return stats.triang(
            c=(mode - left) / (right - left), loc=left, scale=right - left
        ), False
    if name == "uniform":
        low = params["low"]
        high = params["high"]
        if high <= low:
            return None, False
        return stats.uniform(loc=low, scale=high - low), False
    if name == "vonmises":
        return stats.vonmises(params["kappa"], loc=params["mu"]), False
    if name == "wald":
        return (
            stats.invgauss(
                mu=params["mean"] / params["scale"],
                scale=params["scale"],
            ),
            False,
        )
    if name == "weibull":
        return stats.weibull_min(c=params["a"]), False
    return None, False


class _CorrelationVariable:
    def __init__(
        self,
        name: str,
        stream: DistributionStream,
        ppf: Callable[[np.ndarray], np.ndarray] | None,
    ) -> None:
        self.name = name
        self.stream = stream
        self.ppf = ppf

    @property
    def method(self) -> str:
        return "gaussian_copula" if self.ppf is not None else "iman_conover"


def _build_correlation_variable(
    name: str,
    distribution: Any,
    parameters: Mapping[str, Any],
    stream: DistributionStream,
) -> _CorrelationVariable:
    params = dict(parameters)
    if (
        isinstance(distribution, str)
        and not hasattr(np.random.default_rng(0), distribution)
        and distribution in available_distributions()
    ):
        distribution = get_distribution(distribution, params)
        params = {}
    if isinstance(distribution, Distribution):
        if isinstance(distribution, DiscreteDistribution):
            return _CorrelationVariable(name, stream, None)
        return _CorrelationVariable(
            name,
            stream,
            lambda values, spec=distribution: np.asarray(
                spec.ppf(values),
                dtype=float,
            ),
        )
    if isinstance(distribution, str):
        frozen, is_discrete = _legacy_scipy_distribution(distribution, params)
        if frozen is not None and not is_discrete:
            return _CorrelationVariable(
                name,
                stream,
                lambda values, reference=frozen: np.asarray(
                    reference.ppf(values),
                    dtype=float,
                ),
            )
    return _CorrelationVariable(name, stream, None)


class CorrelationGroupSampler:
    """Sample a correlated group with blockwise deterministic joint streams.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence
        Model seed used to derive the group's joint stream.
    node_names : sequence of str
        Ordered node names corresponding to rows/columns of ``target_matrix``.
    target_matrix : array-like
        Target Spearman rank-correlation matrix.
    distributions : mapping
        Mapping ``node_name -> (distribution, parameters)`` with normalized
        distribution specs (legacy generator name or ``Distribution`` object).
    streams : mapping
        Mapping ``node_name -> DistributionStream`` for independent marginal
        draws used by Iman-Conover rank adjustment.
    block_size : int, default STREAM_BLOCK_SIZE
        Internal fixed block size for chunk- and prefix-invariant sampling.
    """

    def __init__(
        self,
        seed: Any,
        node_names: Sequence[str],
        target_matrix: Any,
        distributions: Mapping[str, tuple[Any, Mapping[str, Any]]],
        streams: Mapping[str, DistributionStream],
        *,
        block_size: int = STREAM_BLOCK_SIZE,
    ) -> None:
        if (
            not isinstance(block_size, numbers.Integral)
            or isinstance(block_size, bool)
            or block_size <= 0
        ):
            raise InvalidParameterError("block_size must be a positive integer.")
        names = tuple(node_names)
        if len(names) < 2 or len(set(names)) != len(names):
            raise InvalidParameterError(
                "Correlation groups require at least two distinct node names."
            )
        self.seed = seed
        self.node_names = names
        self.target_matrix = validate_correlation_matrix(target_matrix)
        if self.target_matrix.shape != (len(names), len(names)):
            raise InvalidParameterError(
                f"Correlation matrix dimensions {self.target_matrix.shape} "
                f"do not match {len(names)} nodes."
            )
        self.latent_correlation = latent_correlation_from_spearman(self.target_matrix)
        self.factor = _correlation_factor(self.latent_correlation)
        self.block_size = int(block_size)
        self.variables: dict[str, _CorrelationVariable] = {}
        for name in names:
            if name not in distributions:
                raise InvalidParameterError(
                    f"Missing distribution specification for correlated node {name!r}."
                )
            if name not in streams:
                raise InvalidParameterError(
                    f"Missing marginal stream for correlated node {name!r}."
                )
            distribution, parameters = distributions[name]
            self.variables[name] = _build_correlation_variable(
                name,
                distribution,
                parameters,
                streams[name],
            )
        methods = {variable.method for variable in self.variables.values()}
        if methods == {"gaussian_copula"}:
            self.method = "gaussian_copula"
        elif methods == {"iman_conover"}:
            self.method = "iman_conover"
        else:
            self.method = "gaussian_copula+iman_conover"
        self._cached_index: int | None = None
        self._cached_blocks: dict[str, np.ndarray] | None = None

    def _block(self, block_index: int) -> dict[str, np.ndarray]:
        if self._cached_index == block_index and self._cached_blocks is not None:
            return self._cached_blocks
        rng = correlation_rng(
            self.seed,
            self.node_names,
            block_index=block_index,
        )
        standard = rng.standard_normal((self.block_size, len(self.node_names)))
        latent = standard @ self.factor.T
        block_start = block_index * self.block_size
        block_stop = block_start + self.block_size
        blocks: dict[str, np.ndarray] = {}
        epsilon = np.finfo(float).eps
        for column, name in enumerate(self.node_names):
            variable = self.variables[name]
            scores = latent[:, column]
            if variable.ppf is not None:
                uniforms = stats.norm.cdf(scores)
                uniforms = np.clip(uniforms, epsilon, 1.0 - epsilon)
                values = np.asarray(variable.ppf(uniforms), dtype=float)
                blocks[name] = values.reshape(self.block_size)
            else:
                marginal = variable.stream.sample(block_start, block_stop)
                order = np.argsort(scores, kind="mergesort")
                sorted_values = np.sort(marginal, kind="mergesort")
                values = np.empty_like(marginal)
                values[order] = sorted_values
                blocks[name] = values
        self._cached_index = block_index
        self._cached_blocks = blocks
        return blocks

    @staticmethod
    def _validate_slice(start: Any, stop: Any) -> tuple[int, int]:
        if (
            not isinstance(start, numbers.Integral)
            or isinstance(start, bool)
            or not isinstance(stop, numbers.Integral)
            or isinstance(stop, bool)
            or start < 0
            or stop < start
        ):
            raise InvalidParameterError(
                "sample() requires integer indices with 0 <= start <= stop."
            )
        return int(start), int(stop)

    def sample_chunk(self, start: int, stop: int) -> dict[str, np.ndarray]:
        """Return chunk samples for every correlated node in ``[start, stop)``."""
        start, stop = self._validate_slice(start, stop)
        if start == stop:
            return {name: np.empty(0, dtype=float) for name in self.node_names}
        pieces: dict[str, list[np.ndarray]] = {name: [] for name in self.node_names}
        position = start
        while position < stop:
            block_index = position // self.block_size
            offset = position % self.block_size
            blocks = self._block(block_index)
            take = min(self.block_size - offset, stop - position)
            for name in self.node_names:
                pieces[name].append(blocks[name][offset : offset + take])
            position += take
        result: dict[str, np.ndarray] = {}
        for name in self.node_names:
            if len(pieces[name]) == 1:
                result[name] = np.array(pieces[name][0], copy=True)
            else:
                result[name] = np.concatenate(pieces[name])
        return result

    def sample(self, name: str, start: int, stop: int) -> np.ndarray:
        """Return samples for one correlated node in ``[start, stop)``."""
        if name not in self.variables:
            raise InvalidParameterError(
                f"Node {name!r} is not part of this correlation group."
            )
        return self.sample_chunk(start, stop)[name]


def spearman_correlation_matrix(
    values: Mapping[str, Any] | Sequence[Any] | np.ndarray,
) -> np.ndarray:
    """Compute a pairwise Spearman rank-correlation matrix.

    Parameters
    ----------
    values : mapping of str to array, sequence of arrays, or 2-D array
        Samples to compare. With a mapping, insertion order determines row and
        column order. With a 2-D array, columns are variables and rows are
        observations.
    """
    if isinstance(values, Mapping):
        columns = [np.asarray(values[key]) for key in values]
    elif isinstance(values, np.ndarray):
        if values.ndim != 2:
            raise InvalidParameterError(
                "Spearman correlation expects a 2-D array with variables in columns."
            )
        columns = [values[:, index] for index in range(values.shape[1])]
    elif isinstance(values, Sequence) and not isinstance(values, (str, bytes)):
        columns = [np.asarray(item) for item in values]
    else:
        raise InvalidParameterError(
            "Spearman correlation expects a mapping, sequence of arrays or a 2-D array."
        )
    if not columns:
        raise InvalidParameterError(
            "Spearman correlation requires at least one variable."
        )
    lengths = {len(column) for column in columns}
    if len(lengths) != 1:
        raise InvalidParameterError(
            "Spearman correlation inputs must have equal sample lengths."
        )
    count = len(columns)
    result = np.eye(count, dtype=float)
    if count == 1 or not lengths or next(iter(lengths)) == 0:
        return result
    rank_columns = np.vstack(
        [stats.rankdata(column, method="average") for column in columns]
    ).astype(float)
    centered = rank_columns - rank_columns.mean(axis=1, keepdims=True)
    norms = np.sqrt(np.sum(centered * centered, axis=1))
    for left in range(count):
        for right in range(left + 1, count):
            if norms[left] > 0.0 and norms[right] > 0.0:
                correlation = float(
                    np.dot(centered[left], centered[right])
                    / (norms[left] * norms[right])
                )
                correlation = float(np.clip(correlation, -1.0, 1.0))
            else:
                correlation = math.nan
            result[left, right] = correlation
            result[right, left] = correlation
    return result


def _json_float(value: float) -> float | None:
    return float(value) if math.isfinite(float(value)) else None


def correlation_diagnostics(
    nodes: Sequence[str],
    target_matrix: Any,
    values: Mapping[str, Any],
    *,
    method: str | None = None,
) -> dict[str, Any]:
    """Compare target and achieved Spearman correlations for a group.

    Parameters
    ----------
    nodes : sequence of str
        Ordered node names matching ``target_matrix``.
    target_matrix : array-like
        Target Spearman rank-correlation matrix.
    values : mapping
        Simulated arrays keyed by node name.
    method : str, optional
        Sampling method label recorded in the diagnostics.

    Returns
    -------
    dict
        JSON-friendly mapping with ``nodes``, ``method``, ``target_type``,
        ``target``, ``achieved`` and ``max_abs_error`` entries.
    """
    names = tuple(nodes)
    target = np.asarray(target_matrix, dtype=float)
    achieved = spearman_correlation_matrix({name: values[name] for name in names})
    off_diagonal = ~np.eye(len(names), dtype=bool)
    valid = off_diagonal & np.isfinite(achieved)
    errors = np.abs(achieved - target)
    max_abs_error = float(np.max(errors[valid])) if np.any(valid) else None
    return {
        "nodes": list(names),
        "method": method,
        "target_type": "spearman",
        "target": [[_json_float(item) for item in row] for row in target],
        "achieved": [[_json_float(item) for item in row] for row in achieved],
        "max_abs_error": max_abs_error,
    }
