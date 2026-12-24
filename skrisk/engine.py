"""Vectorized, chunked simulation runner with progress and cancellation.

The runner evaluates the model in observational chunks so temporary working
memory is bounded by the effective chunk size while the returned
``SimulationResult`` stores one value per node and observation. Supported node
values are:

- scalar values for inputs and operations that only depend on scalar values;
- one-dimensional NumPy arrays for distribution nodes and array-valued
  operations/outputs, preserving float, integer, boolean and object dtypes.

Vectorized operations receive chunk arrays and must return either a scalar
(broadcast over the chunk when an input is array-valued) or a one-dimensional
array matching the chunk length. Row-wise operations (``rowwise=True``) are
invoked once per observation with scalar/per-observation dependency values;
returning only scalars produces a numeric/boolean array, while returning any
lists, arrays, dicts or other objects stores a one-dimensional object array of
ragged/intermediate values. Downstream vectorized or row-wise nodes can consume
those object values. Multi-dimensional rectangular per-observation arrays are
not treated as separate dimensions; each observation remains one top-level
array element. Row-wise callables may declare an ``rng`` parameter to receive a
deterministic per-observation generator.
"""

from __future__ import annotations

import contextlib
import copy
import math
import multiprocessing as mp
import os
import pickle
import sys
import threading
import warnings
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from .callables import call_callable, uses_injected_rng
from .correlations import CorrelationGroupSampler
from .correlations import correlation_diagnostics as build_correlation_diagnostics
from .distributions import available_distributions, get_distribution
from .exceptions import InvalidParameterError, SimulationCancelled
from .reproducibility import _utc_now, build_run_provenance
from .results import SimulationResult
from .rng import (
    RNG_SCHEME_VERSION,
    DistributionStream,
    RowRNGStream,
    validate_seed,
)
from .sampling import Sampler, normalize_sampler, sample_distribution_nodes

if TYPE_CHECKING:
    from .model import Model

__all__ = ["ProgressEvent", "SimulationRunner"]

ProgressCallback = Callable[["ProgressEvent"], bool | None]


@dataclass(frozen=True)
class ProgressEvent:
    """Progress update emitted after each processed simulation chunk.

    Attributes
    ----------
    completed : int
        Number of observations completed so far.
    total : int
        Total number of observations in the run.
    chunk_index : int
        Zero-based index of the chunk just completed.
    chunk_count : int
        Total number of chunks in the run.
    """

    completed: int
    total: int
    chunk_index: int
    chunk_count: int

    @property
    def fraction(self) -> float:
        """Fraction of observations completed in ``[0, 1]``."""
        return self.completed / self.total if self.total else 1.0

    @property
    def finished(self) -> bool:
        """Whether all observations have been completed."""
        return self.completed >= self.total


_WORKER_THREAD_ENV = {
    "OMP_NUM_THREADS": "1",
    "OPENBLAS_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
    "VECLIB_MAXIMUM_THREADS": "1",
}
_WORKER_ENV_LOCK = threading.RLock()
_WORKER_EVALUATOR: "_ChunkEvaluator | None" = None
_WORKER_START_ENV = "SKRISK_MP_START_METHOD"


def _validate_workers(value: Any) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, np.integer))
        or int(value) <= 0
    ):
        raise ValueError("workers must be a positive integer.")
    return int(value)


def _select_worker_context() -> tuple[Any, str]:
    methods = mp.get_all_start_methods()
    requested = os.environ.get(_WORKER_START_ENV)
    if requested:
        normalized = requested.strip().lower()
        if normalized not in methods:
            raise InvalidParameterError(
                f"Unsupported multiprocessing start method {requested!r}; "
                f"available methods: {', '.join(methods)}."
            )
        method = normalized
    elif sys.platform.startswith("linux") and "fork" in methods:
        method = "fork"
    elif "spawn" in methods:
        method = "spawn"
    else:
        method = methods[0]
    return mp.get_context(method), method


@contextlib.contextmanager
def _worker_thread_environment():
    """Temporarily cap BLAS/OpenMP thread env vars for worker startup."""
    with _WORKER_ENV_LOCK:
        previous = {key: os.environ.get(key) for key in _WORKER_THREAD_ENV}
        os.environ.update(_WORKER_THREAD_ENV)
        try:
            yield
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def _init_worker(evaluator: "_ChunkEvaluator") -> None:
    # Best-effort child-side enforcement (especially for fork workers); the
    # parent context also sets these before spawn/forkserver creates workers.
    os.environ.update(_WORKER_THREAD_ENV)
    global _WORKER_EVALUATOR
    _WORKER_EVALUATOR = evaluator


def _worker_evaluate_chunk(start: int, stop: int):
    if _WORKER_EVALUATOR is None:
        raise RuntimeError("Worker evaluator was not initialized.")
    return _WORKER_EVALUATOR.evaluate(start, stop)


def _dependency_names(spec) -> tuple[str, ...]:
    incoming = spec.incoming_nodes
    if incoming is None:
        return ()
    if isinstance(incoming, Mapping):
        return tuple(incoming.values())
    return tuple(incoming)


def _call_operation(
    spec,
    values: Mapping[str, Any],
    *,
    rowwise: bool = False,
    rng: Any = None,
) -> Any:
    function = spec.resolve_operation()
    if not callable(function):
        raise InvalidParameterError(
            f"Node {getattr(spec, 'name', '?')!r} has no callable operation."
        )
    return call_callable(
        function,
        spec.incoming_nodes,
        values,
        rowwise=rowwise,
        rng=rng,
    )


def _is_scalar_value(value: Any) -> bool:
    return value is None or isinstance(value, np.generic) or np.isscalar(value)


class _ChunkEvaluator:
    """Deterministic chunk evaluator usable in-process or in worker processes."""

    def __init__(
        self,
        *,
        model: "Model",
        order: tuple[str, ...],
        array_valued: frozenset[str],
        scalar_values: Mapping[str, Any],
        normalized_distributions: Mapping[str, tuple[Any, dict[str, Any]]],
        effective_seed: Any,
        explicit_samples: Mapping[str, np.ndarray] | None = None,
        presampled_distributions: Mapping[str, np.ndarray] | None = None,
    ) -> None:
        self.model = model
        self.order = tuple(order)
        self.array_valued = frozenset(array_valued)
        self.scalar_values = dict(scalar_values)
        self.normalized_distributions = dict(normalized_distributions)
        self.effective_seed = effective_seed
        self.explicit_samples = (
            None if explicit_samples is None else dict(explicit_samples)
        )
        self.presampled_distributions = (
            None if presampled_distributions is None else dict(presampled_distributions)
        )
        self._build_runtime()

    def _build_runtime(self) -> None:
        self.streams = {}
        for name, (distribution, parameters) in self.normalized_distributions.items():
            self.streams[name] = DistributionStream(
                self.effective_seed,
                name,
                distribution,
                parameters,
            )
        self.correlation_groups: list[
            tuple[tuple[str, ...], np.ndarray, CorrelationGroupSampler]
        ] = []
        self.correlated_node_groups: dict[str, int] = {}
        if (
            self.explicit_samples is None
            and self.presampled_distributions is None
            and self.model._correlations
        ):
            for group_index, (node_names, raw_matrix) in enumerate(
                self.model._correlations
            ):
                names = tuple(node_names)
                group = CorrelationGroupSampler(
                    self.effective_seed,
                    names,
                    raw_matrix,
                    {name: self.normalized_distributions[name] for name in names},
                    {name: self.streams[name] for name in names},
                )
                self.correlation_groups.append(
                    (names, np.asarray(raw_matrix, dtype=float), group)
                )
                for name in names:
                    self.correlated_node_groups[name] = group_index
        self.row_rng_streams: dict[str, RowRNGStream] = {}
        for name in self.order:
            spec = self.model._nodes[name]
            if (
                spec.node_type in {"operation", "output"}
                and spec.rowwise is True
                and uses_injected_rng(
                    spec.resolve_operation(),
                    spec.incoming_nodes,
                    rowwise=True,
                )
            ):
                self.row_rng_streams[name] = RowRNGStream(
                    self.effective_seed,
                    name,
                )

    def __getstate__(self) -> dict[str, Any]:
        state = dict(self.__dict__)
        for attr in (
            "streams",
            "correlation_groups",
            "correlated_node_groups",
            "row_rng_streams",
        ):
            state.pop(attr, None)
        return state

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self._build_runtime()

    def evaluate(self, start: int, stop: int) -> dict[str, np.ndarray]:
        chunk_length = stop - start
        if self.explicit_samples is None and self.presampled_distributions is None:
            group_chunks = [
                group.sample_chunk(start, stop)
                for _, _, group in self.correlation_groups
            ]
        else:
            group_chunks = []
        chunk_values = dict(self.scalar_values)
        chunks: dict[str, np.ndarray] = {}
        nodes = self.model._nodes
        for name in self.order:
            if name not in self.array_valued:
                continue
            spec = nodes[name]
            if spec.node_type == "distribution":
                try:
                    if self.explicit_samples is not None:
                        chunk = self.explicit_samples[name][start:stop]
                    elif self.presampled_distributions is not None:
                        chunk = self.presampled_distributions[name][start:stop]
                    elif name in self.correlated_node_groups:
                        chunk = group_chunks[self.correlated_node_groups[name]][name]
                    else:
                        chunk = self.streams[name].sample(start, stop)
                except (TypeError, ValueError) as exc:
                    raise InvalidParameterError(
                        f"Invalid parameters for distribution node {name!r}: {exc}"
                    ) from exc
            elif spec.rowwise is True:
                dependencies = _dependency_names(spec)
                row_outputs = []
                for offset in range(chunk_length):
                    row_values: dict[str, Any] = {}
                    for dependency in dependencies:
                        if dependency in self.array_valued:
                            row_values[dependency] = chunk_values[dependency][offset]
                        else:
                            row_values[dependency] = self.scalar_values[dependency]
                    rng = None
                    if name in self.row_rng_streams:
                        rng = self.row_rng_streams[name].rng(start + offset)
                    row_outputs.append(
                        _call_operation(
                            spec,
                            row_values,
                            rowwise=True,
                            rng=rng,
                        )
                    )
                if all(_is_scalar_value(value) for value in row_outputs):
                    chunk = np.asarray(row_outputs)
                    if chunk.ndim != 1 or chunk.shape != (chunk_length,):
                        chunk = np.empty(chunk_length, dtype=object)
                        for index, value in enumerate(row_outputs):
                            chunk[index] = value
                else:
                    chunk = np.empty(chunk_length, dtype=object)
                    for index, value in enumerate(row_outputs):
                        chunk[index] = value
            else:
                chunk = np.asarray(_call_operation(spec, chunk_values, rowwise=False))
                if chunk.ndim == 0:
                    chunk = np.full(
                        chunk_length,
                        chunk.item(),
                        dtype=chunk.dtype,
                    )
                elif chunk.shape != (chunk_length,):
                    raise ValueError(
                        f"Node {name!r} returned shape {chunk.shape}; "
                        "expected a scalar or a 1-D array of length "
                        f"{chunk_length}."
                    )
            chunks[name] = chunk
            chunk_values[name] = chunk
        return chunks


class SimulationRunner:
    """Run a validated model in observational chunks.

    Parameters
    ----------
    model : Model
        Model to simulate.
    nsim : int, optional
        Override the model's default number of observations.
    seed : int, str, bytes or numpy.random.SeedSequence, optional
        Override the model's default seed.
    chunk_size : int, optional
        Number of observations processed per chunk. Larger values increase
        temporary memory but reduce chunk overhead.
    progress : callable, optional
        Called with a :class:`ProgressEvent` after each chunk. Return ``False``
        to cancel the simulation (raising :class:`SimulationCancelled`).
    memory_limit_bytes : int, optional
        Optional cap used to derive a smaller effective chunk size from the
        number of model nodes. The final result arrays still require memory
        proportional to ``nsim`` times the number of nodes; the cap bounds the
        per-chunk working set.
    sampling : str, Sampler or mapping, optional
        Sampling strategy override (``"monte_carlo"``, ``"latin_hypercube"``,
        ``"sobol"`` or ``"halton"``). Defaults to the model's configured
        sampling method.
    distribution_samples : mapping of str to array-like, optional
        Explicit samples for every distribution node. Used internally for
        counterfactual/model evaluations such as global Sobol sensitivity
        analysis; when supplied, random distribution sampling is bypassed.
    workers : int, default 1
        Number of worker processes for independent chunks. ``1`` runs
        single-process; ``>1`` uses process-based parallelism while preserving
        deterministic per-node streams. When ``chunk_size`` is omitted and
        ``workers > 1``, chunks are auto-sized to distribute work across
        workers.
    """

    def __init__(
        self,
        model: Model,
        *,
        nsim: int | None = None,
        seed: Any = None,
        chunk_size: int | None = None,
        progress: ProgressCallback | None = None,
        memory_limit_bytes: int | None = None,
        sampling: Any = None,
        distribution_samples: Mapping[str, Any] | None = None,
        workers: int = 1,
    ) -> None:
        self.model = model
        self.nsim = nsim
        self.seed = seed
        self.chunk_size = chunk_size
        self.progress = progress
        self.memory_limit_bytes = memory_limit_bytes
        self.sampling = sampling
        self.distribution_samples = distribution_samples
        self.workers = workers

    @staticmethod
    def _dependency_names(spec) -> tuple[str, ...]:
        return _dependency_names(spec)

    @staticmethod
    def _call_operation(
        spec,
        values: Mapping[str, Any],
        *,
        rowwise: bool = False,
        rng: Any = None,
    ) -> Any:
        return _call_operation(spec, values, rowwise=rowwise, rng=rng)

    @staticmethod
    def _store_chunk(
        arrays: dict[str, np.ndarray],
        name: str,
        start: int,
        stop: int,
        chunk: np.ndarray,
        nsim: int,
    ) -> np.ndarray:
        existing = arrays.get(name)
        if existing is None:
            arrays[name] = np.empty(nsim, dtype=chunk.dtype)
        elif existing.dtype != chunk.dtype:
            try:
                promoted = np.result_type(existing.dtype, chunk.dtype)
            except TypeError:
                promoted = np.dtype(object)
            if promoted != existing.dtype:
                replacement = np.empty(nsim, dtype=promoted)
                replacement[:start] = existing[:start]
                arrays[name] = replacement
        arrays[name][start:stop] = chunk
        return arrays[name]

    @staticmethod
    def _is_scalar_value(value: Any) -> bool:
        return _is_scalar_value(value)

    def _effective_chunk_size(
        self,
        nsim: int,
        node_count: int,
        workers: int = 1,
    ) -> int:
        requested = nsim if self.chunk_size is None else self.chunk_size
        if self.chunk_size is None and workers > 1:
            requested = max(1, int(math.ceil(nsim / workers)))
        if self.memory_limit_bytes is not None:
            bytes_per_observation = max(1, node_count) * np.dtype(np.float64).itemsize
            memory_chunk = max(1, self.memory_limit_bytes // bytes_per_observation)
            requested = min(requested, memory_chunk)
        return max(1, min(nsim, requested))

    @staticmethod
    def _node_metadata(model: Model) -> dict[str, dict[str, Any]]:
        metadata: dict[str, dict[str, Any]] = {}
        for name, spec in model._nodes.items():
            info: dict[str, Any] = {
                "node_type": spec.node_type,
                "description": spec.description,
            }
            if spec.node_type == "distribution":
                if isinstance(spec.distribution, str):
                    info["distribution"] = spec.distribution
                    info["parameters"] = copy.deepcopy(spec.parameters)
                else:
                    info["distribution"] = spec.distribution.kind
                    info["parameters"] = copy.deepcopy(spec.distribution.parameters)
                    info["truncation"] = {
                        "lower": spec.distribution.lower,
                        "upper": spec.distribution.upper,
                    }
            if spec.incoming_nodes is not None:
                info["incoming_nodes"] = copy.deepcopy(spec.incoming_nodes)
            if spec.node_type in {"operation", "output"}:
                info["rowwise"] = spec.rowwise
                if getattr(spec, "operation_name", None) is not None:
                    info["operation"] = spec.operation_name
                if getattr(spec, "expression_source", None) is not None:
                    info["expression"] = spec.expression_source
            metadata[name] = info
        return metadata

    def _run_parallel_chunks(
        self,
        evaluator: _ChunkEvaluator,
        chunk_ranges: list[tuple[int, int]],
        *,
        workers: int,
        worker_context: Any,
        effective_nsim: int,
        arrays: dict[str, np.ndarray],
    ) -> None:
        chunk_count = len(chunk_ranges)
        with _worker_thread_environment():
            pool = worker_context.Pool(
                processes=workers,
                initializer=_init_worker,
                initargs=(evaluator,),
            )
            terminated = False
            try:
                async_results = [
                    pool.apply_async(_worker_evaluate_chunk, (start, stop))
                    for start, stop in chunk_ranges
                ]
                for chunk_index, ((start, stop), async_result) in enumerate(
                    zip(chunk_ranges, async_results, strict=True)
                ):
                    chunks = async_result.get()
                    for name, chunk in chunks.items():
                        self._store_chunk(
                            arrays,
                            name,
                            start,
                            stop,
                            chunk,
                            effective_nsim,
                        )
                    if self.progress is not None:
                        event = ProgressEvent(
                            completed=stop,
                            total=effective_nsim,
                            chunk_index=chunk_index,
                            chunk_count=chunk_count,
                        )
                        if self.progress(event) is False:
                            raise SimulationCancelled(
                                f"Simulation cancelled after {stop}/{effective_nsim} "
                                "observations."
                            )
            except BaseException:
                pool.terminate()
                pool.join()
                terminated = True
                raise
            finally:
                if not terminated:
                    pool.close()
                    pool.join()

    def run(self) -> SimulationResult:
        """Validate and execute the simulation in chunks."""
        started_at = _utc_now()
        if self.progress is not None and not callable(self.progress):
            raise TypeError("progress must be callable or None.")

        report = self.model.validate()
        report.raise_for_errors()

        effective_nsim = self.model.nsim if self.nsim is None else self.nsim
        if not isinstance(effective_nsim, int) or effective_nsim <= 0:
            raise ValueError("nsim must be a positive integer.")
        if self.chunk_size is not None and (
            not isinstance(self.chunk_size, int) or self.chunk_size <= 0
        ):
            raise ValueError("chunk_size must be a positive integer.")
        if self.memory_limit_bytes is not None and (
            not isinstance(self.memory_limit_bytes, int) or self.memory_limit_bytes <= 0
        ):
            raise ValueError("memory_limit_bytes must be a positive integer.")
        requested_workers = _validate_workers(self.workers)

        effective_seed = self.model.seed if self.seed is None else self.seed
        validate_seed(effective_seed)
        nodes = self.model._nodes
        order = self.model._topological_order()

        explicit_samples: dict[str, np.ndarray] | None = None
        sampler: Sampler | None = None
        if self.distribution_samples is not None:
            if not isinstance(self.distribution_samples, Mapping):
                raise InvalidParameterError(
                    "distribution_samples must be a mapping of node names to arrays."
                )
            distribution_names = tuple(
                name for name, spec in nodes.items() if spec.node_type == "distribution"
            )
            unknown = set(self.distribution_samples) - set(distribution_names)
            if unknown:
                raise InvalidParameterError(
                    "distribution_samples contains unknown or non-distribution "
                    f"nodes: {sorted(unknown)}."
                )
            missing = set(distribution_names) - set(self.distribution_samples)
            if missing:
                raise InvalidParameterError(
                    "distribution_samples must provide samples for every "
                    f"distribution node; missing: {sorted(missing)}."
                )
            explicit_samples = {}
            for name in distribution_names:
                array = np.asarray(self.distribution_samples[name])
                if array.ndim != 1 or array.shape[0] < effective_nsim:
                    raise InvalidParameterError(
                        f"distribution_samples[{name!r}] must be a 1-D array "
                        f"with at least {effective_nsim} observations."
                    )
                explicit_samples[name] = array
            sampling_method = "explicit_samples"
            sampling_config: dict[str, Any] = {"method": "explicit_samples"}
        else:
            raw_sampling = self.sampling
            if raw_sampling is None:
                raw_sampling = getattr(
                    self.model,
                    "sampler",
                    getattr(self.model, "sampling", "monte_carlo"),
                )
            sampler = normalize_sampler(raw_sampling)
            sampling_method = sampler.method
            sampling_config = sampler.to_dict()

        array_valued: set[str] = set()
        for name in order:
            spec = nodes[name]
            if spec.node_type == "distribution":
                array_valued.add(name)
            elif spec.node_type in {"operation", "output"} and (
                spec.rowwise is True
                or any(
                    dependency in array_valued
                    for dependency in self._dependency_names(spec)
                )
            ):
                array_valued.add(name)

        scalar_values: dict[str, Any] = {}
        for name in order:
            spec = nodes[name]
            if spec.node_type == "input":
                scalar_values[name] = copy.deepcopy(spec.value)
            elif spec.node_type in {"operation", "output"} and name not in array_valued:
                result = np.asarray(
                    self._call_operation(spec, scalar_values, rowwise=False)
                )
                if result.ndim != 0:
                    raise ValueError(
                        f"Node {name!r} has only scalar inputs and must return "
                        f"a scalar, got shape {result.shape}."
                    )
                scalar_values[name] = result.item()

        effective_chunk_size = self._effective_chunk_size(
            effective_nsim,
            len(nodes),
            requested_workers,
        )
        chunk_count = (
            effective_nsim + effective_chunk_size - 1
        ) // effective_chunk_size
        run_config = {
            "nsim": effective_nsim,
            "seed": effective_seed,
            "chunk_size": effective_chunk_size,
            "requested_chunk_size": self.chunk_size,
            "chunk_count": chunk_count,
            "memory_limit_bytes": self.memory_limit_bytes,
            "rng_scheme_version": RNG_SCHEME_VERSION,
            "sampling_method": sampling_method,
            "sampling": copy.deepcopy(sampling_config),
            "workers": requested_workers,
            "effective_workers": 1,
            "parallel_execution": False,
            "worker_start_method": None,
        }

        normalized_distributions: dict[str, tuple[Any, dict[str, Any]]] = {}
        streams = {}
        for name, spec in nodes.items():
            if spec.node_type != "distribution":
                continue
            distribution = spec.distribution
            parameters = spec.parameters
            if (
                isinstance(distribution, str)
                and not hasattr(np.random.default_rng(0), distribution)
                and distribution in available_distributions()
            ):
                distribution = get_distribution(distribution, parameters)
                parameters = {}
            normalized_distributions[name] = (distribution, parameters)
            streams[name] = DistributionStream(
                effective_seed,
                name,
                distribution,
                parameters,
            )
        correlation_groups: list[
            tuple[tuple[str, ...], np.ndarray, CorrelationGroupSampler]
        ] = []
        correlated_node_groups: dict[str, int] = {}
        correlation_sampler_name: str | None = None
        if self.model._correlations:
            group_methods: set[str] = set()
            for group_index, (node_names, raw_matrix) in enumerate(
                self.model._correlations
            ):
                names = tuple(node_names)
                group = CorrelationGroupSampler(
                    effective_seed,
                    names,
                    raw_matrix,
                    {name: normalized_distributions[name] for name in names},
                    {name: streams[name] for name in names},
                )
                correlation_groups.append(
                    (names, np.asarray(raw_matrix, dtype=float), group)
                )
                for name in names:
                    correlated_node_groups[name] = group_index
                group_methods.add(group.method)
            if group_methods == {"gaussian_copula"}:
                correlation_sampler_name = "gaussian_copula"
            elif group_methods == {"iman_conover"}:
                correlation_sampler_name = "iman_conover"
            else:
                correlation_sampler_name = "gaussian_copula+iman_conover"
            run_config["correlation_sampler"] = correlation_sampler_name
            if sampling_method not in {"monte_carlo", "explicit_samples"}:
                run_config["correlation_sampling_method"] = sampling_method
        presampled_distributions: dict[str, np.ndarray] | None = None
        if (
            explicit_samples is None
            and sampler is not None
            and not sampler.is_monte_carlo
        ):
            presampled_distributions = sample_distribution_nodes(
                sampler,
                effective_seed,
                normalized_distributions,
                effective_nsim,
                correlations=self.model._correlations,
                streams=streams,
            )
        evaluator = _ChunkEvaluator(
            model=self.model,
            order=tuple(order),
            array_valued=frozenset(array_valued),
            scalar_values=scalar_values,
            normalized_distributions=normalized_distributions,
            effective_seed=effective_seed,
            explicit_samples=explicit_samples,
            presampled_distributions=presampled_distributions,
        )
        effective_workers = (
            min(requested_workers, chunk_count) if requested_workers > 1 else 1
        )
        worker_context = None
        worker_start_method: str | None = None
        parallel_fallback: str | None = None
        if effective_workers > 1:
            worker_context, worker_start_method = _select_worker_context()
            if worker_start_method != "fork":
                try:
                    pickle.dumps(evaluator)
                except Exception as exc:
                    parallel_fallback = (
                        f"unpicklable model for '{worker_start_method}' workers: {exc}"
                    )
                    warnings.warn(
                        f"Falling back to sequential execution because the model "
                        f"cannot be pickled for {worker_start_method} workers: {exc}",
                        RuntimeWarning,
                        stacklevel=2,
                    )
                    effective_workers = 1
                    worker_start_method = None
                    worker_context = None
        run_config["workers"] = requested_workers
        run_config["effective_workers"] = effective_workers
        run_config["parallel_execution"] = bool(
            effective_workers > 1 and worker_context is not None
        )
        run_config["worker_start_method"] = worker_start_method
        if parallel_fallback is not None:
            run_config["parallel_fallback"] = parallel_fallback

        chunk_ranges = [
            (start, min(start + effective_chunk_size, effective_nsim))
            for start in range(0, effective_nsim, effective_chunk_size)
        ]
        arrays: dict[str, np.ndarray] = {}
        if effective_workers > 1 and worker_context is not None:
            self._run_parallel_chunks(
                evaluator,
                chunk_ranges,
                workers=effective_workers,
                worker_context=worker_context,
                effective_nsim=effective_nsim,
                arrays=arrays,
            )
        else:
            for chunk_index, (start, stop) in enumerate(chunk_ranges):
                chunks = evaluator.evaluate(start, stop)
                for name, chunk in chunks.items():
                    self._store_chunk(
                        arrays,
                        name,
                        start,
                        stop,
                        chunk,
                        effective_nsim,
                    )
                if self.progress is not None:
                    event = ProgressEvent(
                        completed=stop,
                        total=effective_nsim,
                        chunk_index=chunk_index,
                        chunk_count=chunk_count,
                    )
                    if self.progress(event) is False:
                        raise SimulationCancelled(
                            f"Simulation cancelled after {stop}/{effective_nsim} "
                            "observations."
                        )

        values: dict[str, Any] = {}
        for name in self.model.node_names:
            if name in arrays:
                values[name] = arrays[name]
            else:
                values[name] = scalar_values[name]

        correlation_diagnostics: dict[str, Any] = {}
        if correlation_groups:
            group_diagnostics = []
            for names, target, group in correlation_groups:
                group_diagnostics.append(
                    build_correlation_diagnostics(
                        names,
                        target,
                        {name: arrays[name] for name in names},
                        method=group.method,
                    )
                )
            correlation_diagnostics = {
                "sampler": correlation_sampler_name,
                "sampling_method": sampling_method,
                "target_type": "spearman",
                "groups": group_diagnostics,
            }
            run_config["correlation_diagnostics"] = copy.deepcopy(
                correlation_diagnostics
            )
        node_metadata = self._node_metadata(self.model)
        completed_at = _utc_now()
        provenance = build_run_provenance(
            self.model,
            run_config=run_config,
            started_at=started_at,
            completed_at=completed_at,
            distribution_samples=explicit_samples,
        )
        result = SimulationResult(
            values,
            metadata=self.model.metadata,
            seed=effective_seed,
            nsim=effective_nsim,
            outputs=self.model.output_names,
            rng_scheme_version=RNG_SCHEME_VERSION,
            node_metadata=node_metadata,
            run_config=run_config,
            correlation_diagnostics=correlation_diagnostics,
            sampling_method=sampling_method,
            sampling_config=sampling_config,
            provenance=provenance,
        )
        source_path = getattr(self.model, "_source_path", None)
        if source_path is not None:
            result._source_model_path = source_path
        return result
