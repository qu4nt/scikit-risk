"""Declarative probabilistic model definition and topological evaluation."""

from __future__ import annotations

import copy
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .exceptions import CycleError, ModelValidationError
from .results import SimulationResult

# Distributions currently supported by the NumPy Generator backend. The full
# registry is introduced separately by the distribution framework work.
SUPPORTED_DISTRIBUTIONS = frozenset(
    {
        "beta",
        "binomial",
        "exponential",
        "gamma",
        "geometric",
        "gumbel",
        "laplace",
        "logistic",
        "lognormal",
        "negative_binomial",
        "normal",
        "pareto",
        "poisson",
        "power",
        "rayleigh",
        "standard_normal",
        "triangular",
        "uniform",
        "vonmises",
        "wald",
        "weibull",
        "zipf",
    }
)


@dataclass
class _NodeSpec:
    name: str
    node_type: str
    description: str = ""
    value: Any = None
    distribution: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    operation: Callable[..., Any] | None = None
    incoming_nodes: tuple[str, ...] | dict[str, str] | None = None


class Model:
    """A probabilistic model represented as a directed acyclic graph.

    Nodes can be constants/inputs, random distributions, formula/operation
    nodes or output nodes. Calling :meth:`run` validates the graph and
    evaluates every node exactly once in topological order using a fresh
    random generator.

    Parameters
    ----------
    seed : int or other seed accepted by numpy.random.default_rng, default 42
        Seed used for random sampling.
    nsim : int, default 1000
        Default number of simulated observations.
    metadata : mapping of str to Any, optional
        Metadata stored with the model and copied into each result.

    Examples
    --------
    >>> model = Model(seed=1, nsim=100)
    >>> model.add_input("bid", 10)
    >>> model.add_distribution(
    ...     "cost", "triangular", {"left": 8, "mode": 9, "right": 12}
    ... )
    >>> model.add_output("profit", lambda bid, cost: bid - cost, ("bid", "cost"))
    >>> result = model.run()
    >>> result.seed
    1
    """

    def __init__(
        self,
        seed: Any = 42,
        nsim: int = 1000,
        metadata: Mapping[str, Any] | None = None,
    ) -> None:
        self.seed = seed
        self.nsim = nsim
        self.metadata = copy.deepcopy(dict(metadata or {}))
        self._nodes: dict[str, _NodeSpec] = {}

    @property
    def node_names(self) -> tuple[str, ...]:
        """Names of all nodes in declaration order."""
        return tuple(self._nodes)

    @property
    def output_names(self) -> tuple[str, ...]:
        """Names of the model output nodes."""
        return tuple(
            name for name, spec in self._nodes.items() if spec.node_type == "output"
        )

    def __contains__(self, name: object) -> bool:
        return name in self._nodes

    def _add_node(self, spec: _NodeSpec) -> None:
        if not isinstance(spec.name, str) or not spec.name.strip():
            raise ModelValidationError("Node names must be non-empty strings.")
        if spec.name in self._nodes:
            raise ModelValidationError(f"Node {spec.name!r} already exists.")
        self._nodes[spec.name] = spec

    @staticmethod
    def _normalize_incoming(
        incoming_nodes: Sequence[str] | Mapping[str, str] | str,
    ) -> tuple[str, ...] | dict[str, str]:
        if isinstance(incoming_nodes, Mapping):
            normalized: dict[str, str] = {}
            for parameter, source in incoming_nodes.items():
                if not isinstance(parameter, str) or not isinstance(source, str):
                    raise ModelValidationError(
                        "Mapping keys and node names must be strings."
                    )
                normalized[parameter] = source
            return normalized
        if isinstance(incoming_nodes, str):
            return (incoming_nodes,)
        if isinstance(incoming_nodes, Sequence) and not isinstance(
            incoming_nodes, (str, bytes)
        ):
            dependencies = tuple(incoming_nodes)
            if not all(isinstance(dep, str) for dep in dependencies):
                raise ModelValidationError("Dependency node names must be strings.")
            return dependencies
        raise ModelValidationError(
            "incoming_nodes must be a node name, a sequence of node names or a "
            "mapping from parameter names to node names."
        )

    def add_input(
        self,
        name: str,
        value: Any,
        description: str = "",
    ) -> None:
        """Add a constant/input node.

        Parameters
        ----------
        name : str
            Unique node name.
        value : Any
            Constant value or parameter returned during evaluation.
        description : str, optional
            Human-readable description of the node.
        """
        self._add_node(
            _NodeSpec(
                name=name,
                node_type="input",
                description=description,
                value=value,
            )
        )

    def add_distribution(
        self,
        name: str,
        distribution: str,
        parameters: Mapping[str, Any] | None = None,
        description: str = "",
    ) -> None:
        """Add a stochastic node sampled from a distribution.

        Parameters
        ----------
        name : str
            Unique node name.
        distribution : str
            Name of a NumPy ``Generator`` distribution method (for example
            ``"triangular"``, ``"normal"`` or ``"binomial"``).
        parameters : mapping of str to Any, optional
            Keyword parameters passed to the distribution sampler.
        description : str, optional
            Human-readable description of the node.
        """
        params = copy.deepcopy(dict(parameters or {}))
        self._add_node(
            _NodeSpec(
                name=name,
                node_type="distribution",
                description=description,
                distribution=distribution,
                parameters=params,
            )
        )

    def add_operation(
        self,
        name: str,
        operation: Callable[..., Any],
        incoming_nodes: Sequence[str] | Mapping[str, str] | str,
        description: str = "",
    ) -> None:
        """Add a formula/operation node.

        Parameters
        ----------
        name : str
            Unique node name.
        operation : callable
            Callable evaluated with predecessor values. If ``incoming_nodes``
            is a sequence the values are passed positionally; if it is a
            mapping they are passed as keyword arguments using its keys.
        incoming_nodes : sequence, mapping or str
            Names of predecessor nodes, or a mapping from parameter names to
            predecessor node names.
        description : str, optional
            Human-readable description of the node.
        """
        self._add_node(
            _NodeSpec(
                name=name,
                node_type="operation",
                description=description,
                operation=operation,
                incoming_nodes=self._normalize_incoming(incoming_nodes),
            )
        )

    def add_output(
        self,
        name: str,
        operation: Callable[..., Any],
        incoming_nodes: Sequence[str] | Mapping[str, str] | str,
        description: str = "",
    ) -> None:
        """Add a terminal output node.

        Parameters
        ----------
        name : str
            Unique node name.
        operation : callable
            Callable evaluated with predecessor values to produce the output.
        incoming_nodes : sequence, mapping or str
            Names of predecessor nodes, or a mapping from parameter names to
            predecessor node names.
        description : str, optional
            Human-readable description of the node.
        """
        self._add_node(
            _NodeSpec(
                name=name,
                node_type="output",
                description=description,
                operation=operation,
                incoming_nodes=self._normalize_incoming(incoming_nodes),
            )
        )

    @staticmethod
    def _dependency_names(spec: _NodeSpec) -> tuple[str, ...]:
        incoming = spec.incoming_nodes
        if incoming is None:
            return ()
        if isinstance(incoming, Mapping):
            return tuple(incoming.values())
        return tuple(incoming)

    def validate(self) -> None:
        """Validate the model graph before simulation.

        Raises
        ------
        ModelValidationError
            If node definitions, distribution names or dependency references
            are invalid.
        CycleError
            If the dependency graph contains a cycle.
        """
        errors: list[str] = []
        for name, spec in self._nodes.items():
            if spec.node_type == "input":
                continue
            if spec.node_type == "distribution":
                if spec.distribution not in SUPPORTED_DISTRIBUTIONS:
                    errors.append(
                        f"Distribution node {name!r} uses unsupported distribution "
                        f"{spec.distribution!r}."
                    )
                if "size" in spec.parameters:
                    errors.append(
                        f"Distribution node {name!r} parameters must not include "
                        "'size'."
                    )
                continue
            if spec.node_type in {"operation", "output"}:
                if not callable(spec.operation):
                    errors.append(f"Node {name!r} requires a callable operation.")
                for dependency in self._dependency_names(spec):
                    if dependency not in self._nodes:
                        errors.append(
                            f"Node {name!r} depends on unknown node {dependency!r}."
                        )
                    elif self._nodes[dependency].node_type == "output":
                        errors.append(
                            f"Output node {dependency!r} cannot be used as an input "
                            f"to node {name!r}."
                        )
                continue
            errors.append(f"Node {name!r} has unknown node type {spec.node_type!r}.")
        if errors:
            raise ModelValidationError("\n".join(errors))
        self._topological_order()

    def _find_cycle(self) -> list[str]:
        states: dict[str, int] = {name: 0 for name in self._nodes}
        stack: list[str] = []

        def visit(name: str) -> list[str] | None:
            states[name] = 1
            stack.append(name)
            for dependency in self._dependency_names(self._nodes[name]):
                if dependency not in self._nodes:
                    continue
                if states[dependency] == 1:
                    start = stack.index(dependency)
                    return [*stack[start:], dependency]
                if states[dependency] == 0:
                    cycle = visit(dependency)
                    if cycle:
                        return cycle
            stack.pop()
            states[name] = 2
            return None

        for name in self._nodes:
            if states[name] == 0:
                cycle = visit(name)
                if cycle:
                    return cycle
        return []

    def _topological_order(self) -> list[str]:
        indegree = {name: 0 for name in self._nodes}
        dependents: dict[str, list[str]] = {name: [] for name in self._nodes}
        for name, spec in self._nodes.items():
            for dependency in self._dependency_names(spec):
                if dependency not in self._nodes:
                    continue
                indegree[name] += 1
                dependents[dependency].append(name)

        queue = deque(name for name in self._nodes if indegree[name] == 0)
        order: list[str] = []
        while queue:
            name = queue.popleft()
            order.append(name)
            for dependent in dependents[name]:
                indegree[dependent] -= 1
                if indegree[dependent] == 0:
                    queue.append(dependent)
        if len(order) != len(self._nodes):
            cycle = self._find_cycle()
            details = " -> ".join(cycle) if cycle else "unknown cycle"
            raise CycleError(f"Model graph contains a cycle: {details}")
        return order

    @staticmethod
    def _sample_distribution(
        spec: _NodeSpec,
        rng: np.random.Generator,
        nsim: int,
    ) -> np.ndarray:
        sampler = getattr(rng, spec.distribution)
        try:
            return sampler(size=nsim, **spec.parameters)
        except TypeError as exc:
            raise ModelValidationError(
                f"Invalid parameters for distribution node {spec.name!r}: {exc}"
            ) from exc

    @staticmethod
    def _evaluate_operation(
        spec: _NodeSpec,
        values: dict[str, Any],
        incoming_nodes: tuple[str, ...] | Mapping[str, str] | None,
    ) -> Any:
        if isinstance(incoming_nodes, Mapping):
            kwargs = {
                parameter: values[source]
                for parameter, source in incoming_nodes.items()
            }
            return spec.operation(**kwargs)
        dependencies = incoming_nodes or ()
        return spec.operation(*(values[source] for source in dependencies))

    def run(
        self,
        *,
        nsim: int | None = None,
        seed: Any = None,
    ) -> SimulationResult:
        """Validate and simulate the model in topological order.

        Parameters
        ----------
        nsim : int, optional
            Override the model's default number of simulations.
        seed : Any, optional
            Override the model's default seed.

        Returns
        -------
        SimulationResult
            Container with values for every node, output values, metadata,
            seed and simulation size.

        Raises
        ------
        ModelValidationError
            If the model is invalid.
        CycleError
            If the model graph is cyclic.
        """
        self.validate()
        effective_nsim = self.nsim if nsim is None else nsim
        if not isinstance(effective_nsim, int) or effective_nsim <= 0:
            raise ValueError("nsim must be a positive integer.")
        effective_seed = self.seed if seed is None else seed
        rng = np.random.default_rng(effective_seed)
        order = self._topological_order()
        values: dict[str, Any] = {}
        for name in order:
            spec = self._nodes[name]
            if spec.node_type == "input":
                values[name] = copy.deepcopy(spec.value)
            elif spec.node_type == "distribution":
                values[name] = self._sample_distribution(spec, rng, effective_nsim)
            else:
                values[name] = self._evaluate_operation(
                    spec, values, spec.incoming_nodes
                )
        return SimulationResult(
            values,
            metadata=self.metadata,
            seed=effective_seed,
            nsim=effective_nsim,
            outputs=self.output_names,
        )
