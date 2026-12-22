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

import copy
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from .callables import call_callable, uses_injected_rng
from .correlations import CorrelationGroupSampler
from .correlations import correlation_diagnostics as build_correlation_diagnostics
from .distributions import available_distributions, get_distribution
from .exceptions import InvalidParameterError, SimulationCancelled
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
    ) -> None:
        self.model = model
        self.nsim = nsim
        self.seed = seed
        self.chunk_size = chunk_size
        self.progress = progress
        self.memory_limit_bytes = memory_limit_bytes
        self.sampling = sampling
        self.distribution_samples = distribution_samples

    @staticmethod
    def _dependency_names(spec) -> tuple[str, ...]:
        incoming = spec.incoming_nodes
        if incoming is None:
            return ()
        if isinstance(incoming, Mapping):
            return tuple(incoming.values())
        return tuple(incoming)

    @staticmethod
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
        return value is None or isinstance(value, np.generic) or np.isscalar(value)

    def _effective_chunk_size(self, nsim: int, node_count: int) -> int:
        requested = nsim if self.chunk_size is None else self.chunk_size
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

    def run(self) -> SimulationResult:
        """Validate and execute the simulation in chunks."""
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
        rowwise_nodes = [
            name
            for name in order
            if nodes[name].node_type in {"operation", "output"}
            and nodes[name].rowwise is True
        ]
        row_rng_streams = {
            name: RowRNGStream(effective_seed, name)
            for name in rowwise_nodes
            if uses_injected_rng(
                nodes[name].resolve_operation(),
                nodes[name].incoming_nodes,
                rowwise=True,
            )
        }
        arrays: dict[str, np.ndarray] = {}
        for chunk_index, start in enumerate(
            range(0, effective_nsim, effective_chunk_size)
        ):
            stop = min(start + effective_chunk_size, effective_nsim)
            chunk_length = stop - start
            if explicit_samples is None and presampled_distributions is None:
                group_chunks = [
                    group.sample_chunk(start, stop)
                    for _, _, group in correlation_groups
                ]
            else:
                group_chunks = []
            chunk_values = dict(scalar_values)
            for name in order:
                if name not in array_valued:
                    continue
                spec = nodes[name]
                if spec.node_type == "distribution":
                    try:
                        if explicit_samples is not None:
                            chunk = explicit_samples[name][start:stop]
                        elif presampled_distributions is not None:
                            chunk = presampled_distributions[name][start:stop]
                        elif name in correlated_node_groups:
                            chunk = group_chunks[correlated_node_groups[name]][name]
                        else:
                            chunk = streams[name].sample(start, stop)
                    except (TypeError, ValueError) as exc:
                        raise InvalidParameterError(
                            f"Invalid parameters for distribution node {name!r}: {exc}"
                        ) from exc
                elif spec.rowwise is True:
                    dependencies = self._dependency_names(spec)
                    row_outputs = []
                    for offset in range(chunk_length):
                        row_values: dict[str, Any] = {}
                        for dependency in dependencies:
                            if dependency in array_valued:
                                row_values[dependency] = chunk_values[dependency][
                                    offset
                                ]
                            else:
                                row_values[dependency] = scalar_values[dependency]
                        rng = None
                        if name in row_rng_streams:
                            rng = row_rng_streams[name].rng(start + offset)
                        row_outputs.append(
                            self._call_operation(
                                spec,
                                row_values,
                                rowwise=True,
                                rng=rng,
                            )
                        )
                    if all(self._is_scalar_value(value) for value in row_outputs):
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
                    chunk = np.asarray(
                        self._call_operation(spec, chunk_values, rowwise=False)
                    )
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
                self._store_chunk(
                    arrays,
                    name,
                    start,
                    stop,
                    chunk,
                    effective_nsim,
                )
                chunk_values[name] = chunk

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
        return SimulationResult(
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
        )
