"""Declarative probabilistic model definition and topological evaluation."""

from __future__ import annotations

import copy
import inspect
import math
import numbers
import os
import re
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .callables import callable_argument_error
from .distributions import (
    Distribution,
    available_distributions,
    get_distribution,
)
from .engine import SimulationRunner
from .exceptions import (
    CycleError,
    ExpressionError,
    ExpressionSyntaxError,
    InvalidParameterError,
    ModelValidationError,
    UnknownDistributionError,
    UnknownOperationError,
    UnknownVariableError,
    UnsafeExpressionError,
)
from .expressions import Expression, compile_expression
from .operations import get_operation, operation_name
from .reproducibility import MANIFEST_KIND
from .results import SimulationResult
from .rng import (
    RNG_SCHEME_VERSION,
    node_seed_hex,
    node_seed_words,
    seed_fingerprint,
    validate_seed,
)
from .sampling import normalize_sampler
from .validation import ValidationReport

__all__ = ["Model"]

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


_NODE_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _is_real_number(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, numbers.Real)


def _is_integer(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, numbers.Integral)


def _finite_number_error(name: str, value: Any) -> str | None:
    if not _is_real_number(value):
        return f"parameter {name!r} must be a real number."
    if not math.isfinite(float(value)):
        return f"parameter {name!r} must be finite."
    return None


def _distribution_parameter_error(
    distribution: str,
    parameters: Mapping[str, Any],
) -> str | None:
    for name, value in parameters.items():
        error = _finite_number_error(name, value)
        if error:
            return error
    if distribution == "triangular":
        if not (parameters["left"] <= parameters["mode"] <= parameters["right"]):
            return "requires left <= mode <= right."
    elif distribution == "uniform":
        if parameters["low"] > parameters["high"]:
            return "requires low <= high."
    elif distribution in {"normal", "gumbel", "laplace", "logistic"}:
        if parameters["scale"] <= 0:
            return "requires scale > 0."
    elif distribution == "lognormal":
        if parameters["sigma"] <= 0:
            return "requires sigma > 0."
    elif distribution == "beta":
        if parameters["a"] <= 0 or parameters["b"] <= 0:
            return "requires a > 0 and b > 0."
    elif distribution == "gamma":
        if parameters["shape"] <= 0 or parameters["scale"] <= 0:
            return "requires shape > 0 and scale > 0."
    elif distribution == "exponential":
        if parameters["scale"] <= 0:
            return "requires scale > 0."
    elif distribution == "binomial":
        n = parameters["n"]
        if not _is_integer(n) or n < 0:
            return "requires integer n >= 0."
        if not (0 <= parameters["p"] <= 1):
            return "requires 0 <= p <= 1."
    elif distribution == "negative_binomial":
        n = parameters["n"]
        if not _is_integer(n) or n <= 0:
            return "requires integer n > 0."
        if not (0 < parameters["p"] <= 1):
            return "requires 0 < p <= 1."
    elif distribution == "geometric":
        if not (0 < parameters["p"] <= 1):
            return "requires 0 < p <= 1."
    elif distribution == "poisson":
        if parameters["lam"] < 0:
            return "requires lam >= 0."
    elif distribution in {"weibull", "pareto", "power"}:
        if parameters["a"] <= 0:
            return "requires a > 0."
    elif distribution == "rayleigh":
        if parameters["scale"] <= 0:
            return "requires scale > 0."
    elif distribution == "vonmises":
        if parameters["kappa"] < 0:
            return "requires kappa >= 0."
    elif distribution == "wald":
        if parameters["mean"] <= 0 or parameters["scale"] <= 0:
            return "requires mean > 0 and scale > 0."
    elif distribution == "zipf":
        if parameters["a"] <= 1:
            return "requires a > 1."
    return None


@dataclass
class _NodeSpec:
    name: str
    node_type: str
    description: str = ""
    value: Any = None
    distribution: Any = None
    parameters: dict[str, Any] = field(default_factory=dict)
    operation: Callable[..., Any] | None = None
    operation_name: str | None = None
    incoming_nodes: tuple[str, ...] | dict[str, str] | None = None
    rowwise: bool = False
    expression_source: str | None = None
    expression: Expression | None = None
    expression_error: ExpressionError | None = None

    def resolve_operation(self) -> Callable[..., Any] | None:
        if self.expression is not None:
            return self.expression
        if self.operation is not None:
            return self.operation
        if self.operation_name is not None:
            return get_operation(self.operation_name)
        return None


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
    sampling : str, Sampler or mapping, default "monte_carlo"
        Default sampling strategy for :meth:`run`: ``"monte_carlo"`` /
        ``"mc"``, ``"latin_hypercube"`` / ``"lhs"``, ``"sobol"`` or
        ``"halton"``.
    workers : int, default 1
        Default number of worker processes for independent simulation chunks.
        ``1`` runs single-process; larger values enable process-based
        parallelism and can be overridden per :meth:`run` call.
    declared_scenarios : mapping, optional
        Named scenario declarations carried with the model (for example when
        loaded from a portable YAML file).
    report_settings : mapping, optional
        Report configuration carried with the model and serialized separately
        from simulation semantics.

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
        *,
        sampling: Any = "monte_carlo",
        workers: int = 1,
        declared_scenarios: Mapping[str, Any] | None = None,
        report_settings: Mapping[str, Any] | None = None,
    ) -> None:
        self.seed = seed
        self.nsim = nsim
        self.metadata = copy.deepcopy(dict(metadata or {}))
        self.sampler = normalize_sampler(sampling)
        self.sampling = self.sampler.method
        self.workers = workers
        self.declared_scenarios = copy.deepcopy(dict(declared_scenarios or {}))
        self.report_settings = copy.deepcopy(dict(report_settings or {}))
        self._nodes: dict[str, _NodeSpec] = {}
        self._correlations: list[tuple[tuple[str, ...], Any]] = []
        self._source_path: Any = None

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
        if not _NODE_NAME_RE.match(spec.name):
            raise ModelValidationError(
                f"Node name {spec.name!r} must be a valid identifier "
                "(letters, digits and underscore, not starting with a digit)."
            )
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
        distribution: str | Distribution,
        parameters: Mapping[str, Any] | None = None,
        description: str = "",
    ) -> None:
        """Add a stochastic node sampled from a distribution.

        Parameters
        ----------
        name : str
            Unique node name.
        distribution : str or Distribution
            A registered coordinator specification from
            :mod:`skrisk.distributions` (for example ``Normal(mu=0, sigma=1,
            lower=-1)``) or a legacy NumPy ``Generator`` distribution name
            (for example ``"triangular"`` or ``"binomial"``).
        parameters : mapping of str to Any, optional
            Keyword parameters passed to a string-named distribution. Must be
            omitted/empty when passing a ``Distribution`` object.
        description : str, optional
            Human-readable description of the node.
        """
        if isinstance(distribution, Distribution):
            if parameters:
                raise ModelValidationError(
                    "Parameters must be stored in the Distribution object; "
                    "'parameters' must be omitted or empty."
                )
            params: dict[str, Any] = {}
        else:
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
        operation: Callable[..., Any] | str | Expression,
        incoming_nodes: Sequence[str] | Mapping[str, str] | str | None = None,
        description: str = "",
        rowwise: bool = False,
    ) -> None:
        """Add a formula/operation node.

        Parameters
        ----------
        name : str
            Unique node name.
        operation : callable, str or Expression
            Callable evaluated with predecessor values, a registered operation
            name from :mod:`skrisk.operations`, or a compiled
            :class:`skrisk.expressions.Expression`. Vectorized callables
            receive arrays for the current chunk and must return a scalar or a
            1-D array matching the chunk. Row-wise callables (``rowwise=True``)
            are invoked once per observation with scalar or per-observation
            predecessor values and may return arbitrary objects/ragged values.
        incoming_nodes : sequence, mapping or str, optional
            Names of predecessor nodes, or a mapping from parameter names to
            predecessor node names. For a safe expression string, a mapping
            maps expression variable names to node names; omitted variables
            default to nodes of the same name.
        description : str, optional
            Human-readable description of the node.
        rowwise : bool, default False
            Invoke ``operation`` once per observation. A row-wise callable may
            declare a keyword-capable ``rng`` parameter to receive a
            deterministic per-observation ``numpy.random.Generator``.
        """
        if isinstance(operation, str):
            # Registry operation names are resolved lazily so registration
            # order does not matter and validation can report clear errors.
            self._add_node(
                _NodeSpec(
                    name=name,
                    node_type="operation",
                    description=description,
                    operation=None,
                    operation_name=operation,
                    incoming_nodes=self._normalize_incoming(
                        {} if incoming_nodes is None else incoming_nodes
                    ),
                    rowwise=rowwise,
                )
            )
            return
        if isinstance(operation, Expression):
            self._add_expression_node(
                name,
                operation,
                description=description,
                rowwise=rowwise,
                node_type="operation",
                incoming_nodes=incoming_nodes,
            )
            return
        self._add_node(
            _NodeSpec(
                name=name,
                node_type="operation",
                description=description,
                operation=operation,
                operation_name=operation_name(operation),
                incoming_nodes=self._normalize_incoming(
                    {} if incoming_nodes is None else incoming_nodes
                ),
                rowwise=rowwise,
            )
        )

    def add_formula(
        self,
        name: str,
        expression: str | Expression,
        incoming_nodes: Sequence[str] | Mapping[str, str] | None = None,
        description: str = "",
        rowwise: bool = False,
        *,
        output: bool = False,
    ) -> None:
        """Add a safe expression formula node.

        Parameters
        ----------
        name : str
            Unique node name.
        expression : str or Expression
            Safe expression source referencing node names directly (for
            example ``"price * quantity - cost"``). See
            :mod:`skrisk.expressions` for the supported syntax and functions.
        incoming_nodes : mapping or sequence, optional
            Optional mapping from expression variable names to node names (or
            a positional sequence matching the expression's variables). For
            convenience a third positional string is interpreted as
            ``description``.
        description : str, optional
            Human-readable description of the node.
        rowwise : bool, default False
            Evaluate the expression once per observation. Expressions are
            vectorized over arrays by default.
        output : bool, default False
            Create an output node instead of an intermediate operation node.
        """
        if isinstance(incoming_nodes, str):
            # Allow the common ``add_formula(name, expression, "description")``
            # positional form while retaining explicit mapping as third arg.
            if not description:
                description = incoming_nodes
                incoming_nodes = None
            else:
                incoming_nodes = (incoming_nodes,)
        self._add_expression_node(
            name,
            expression,
            description=description,
            rowwise=rowwise,
            node_type="output" if output else "operation",
            incoming_nodes=incoming_nodes,
        )

    def _add_expression_node(
        self,
        name: str,
        expression: Any,
        *,
        description: str,
        rowwise: bool,
        node_type: str,
        incoming_nodes: Sequence[str] | Mapping[str, str] | None,
    ) -> None:
        source: str | None = None
        compiled: Expression | None = None
        error: ExpressionError | None = None
        if isinstance(expression, Expression):
            compile_input: Any = expression
            source = expression.source
        elif isinstance(expression, str):
            compile_input = expression
            source = expression
        else:
            compile_input = None
            error = ExpressionError(
                "Expression source must be a string.",
                expression=None,
            )
        if error is None:
            try:
                compiled = compile_expression(compile_input)
            except ExpressionError as exc:
                error = exc
                if compile_input is expression and isinstance(expression, str):
                    source = expression
        normalized: dict[str, str] = {}
        if compiled is not None:
            normalized = {reference: reference for reference in compiled.references}
            if incoming_nodes is not None:
                supplied = self._normalize_incoming(incoming_nodes)
                if isinstance(supplied, Mapping):
                    normalized.update(
                        {str(key): str(value) for key, value in supplied.items()}
                    )
                else:
                    supplied_tuple = tuple(supplied)
                    if len(supplied_tuple) > len(compiled.references):
                        count = len(compiled.references)
                        noun = "variable" if count == 1 else "variables"
                        raise ModelValidationError(
                            f"Expression {source!r} has {count} {noun} but "
                            f"incoming_nodes provides {len(supplied_tuple)} "
                            "entries."
                        )
                    normalized.update(
                        dict(zip(compiled.references, supplied_tuple, strict=False))
                    )
        elif incoming_nodes is not None and isinstance(incoming_nodes, Mapping):
            normalized = {str(key): str(value) for key, value in incoming_nodes.items()}
        self._add_node(
            _NodeSpec(
                name=name,
                node_type=node_type,
                description=description,
                operation=None,
                operation_name=None,
                incoming_nodes=normalized,
                rowwise=rowwise,
                expression_source=source,
                expression=compiled,
                expression_error=error,
            )
        )

    def add_expression(
        self,
        name: str,
        expression: str | Expression,
        incoming_nodes: Sequence[str] | Mapping[str, str] | None = None,
        description: str = "",
        rowwise: bool = False,
        *,
        output: bool = False,
    ) -> None:
        """Alias for :meth:`add_formula`."""
        self.add_formula(
            name,
            expression,
            incoming_nodes=incoming_nodes,
            description=description,
            rowwise=rowwise,
            output=output,
        )

    def add_output_formula(
        self,
        name: str,
        expression: str | Expression,
        incoming_nodes: Sequence[str] | Mapping[str, str] | None = None,
        description: str = "",
        rowwise: bool = False,
    ) -> None:
        """Add a terminal output node from a safe expression."""
        self.add_formula(
            name,
            expression,
            incoming_nodes=incoming_nodes,
            description=description,
            rowwise=rowwise,
            output=True,
        )

    def add_output(
        self,
        name: str,
        operation: Callable[..., Any] | str | Expression,
        incoming_nodes: Sequence[str] | Mapping[str, str] | str | None = None,
        description: str = "",
        rowwise: bool = False,
    ) -> None:
        """Add a terminal output node.

        Parameters
        ----------
        name : str
            Unique node name.
        operation : callable, str or Expression
            Callable, registered operation name or compiled expression
            evaluated with predecessor values to produce the output. Supports
            vectorized and ``rowwise=True`` semantics like
            :meth:`add_operation`.
        incoming_nodes : sequence, mapping or str, optional
            Names of predecessor nodes, or a mapping from parameter names to
            predecessor node names.
        description : str, optional
            Human-readable description of the node.
        rowwise : bool, default False
            Invoke ``operation`` once per observation; supports an injected
            deterministic ``rng`` parameter as in :meth:`add_operation`.
        """
        if isinstance(operation, str):
            self._add_node(
                _NodeSpec(
                    name=name,
                    node_type="output",
                    description=description,
                    operation=None,
                    operation_name=operation,
                    incoming_nodes=self._normalize_incoming(
                        {} if incoming_nodes is None else incoming_nodes
                    ),
                    rowwise=rowwise,
                )
            )
            return
        if isinstance(operation, Expression):
            self._add_expression_node(
                name,
                operation,
                description=description,
                rowwise=rowwise,
                node_type="output",
                incoming_nodes=incoming_nodes,
            )
            return
        self._add_node(
            _NodeSpec(
                name=name,
                node_type="output",
                description=description,
                operation=operation,
                operation_name=operation_name(operation),
                incoming_nodes=self._normalize_incoming(
                    {} if incoming_nodes is None else incoming_nodes
                ),
                rowwise=rowwise,
            )
        )

    def set_correlations(
        self,
        nodes: Sequence[str],
        matrix: Any,
    ) -> None:
        """Register a target correlation matrix between stochastic nodes.

        Parameters
        ----------
        nodes : sequence of str
            Names of the distribution nodes included in the matrix.
        matrix : array-like
            Square target Spearman rank-correlation matrix. Entries describe
            target rank dependence between the listed distribution nodes.
            Dimensions, symmetry, unit diagonal, bounds, positive
            semidefiniteness and node membership are checked during
            :meth:`validate`. A node may participate in at most one correlation
            group.
        """
        if isinstance(nodes, str):
            node_names = (nodes,)
        else:
            try:
                node_names = tuple(nodes)
            except TypeError as exc:
                raise ModelValidationError(
                    "Correlation nodes must be a sequence of node names."
                ) from exc
        self._correlations.append((node_names, copy.deepcopy(matrix)))

    @staticmethod
    def _dependency_names(spec: _NodeSpec) -> tuple[str, ...]:
        incoming = spec.incoming_nodes
        if incoming is None:
            return ()
        if isinstance(incoming, Mapping):
            return tuple(incoming.values())
        return tuple(incoming)

    def _validate_distribution_spec(
        self,
        name: str,
        spec: _NodeSpec,
        report: ValidationReport,
    ) -> None:
        if isinstance(spec.distribution, Distribution):
            if spec.parameters:
                report.add_error(
                    "invalid_parameter",
                    f"Distribution node {name!r} must not define parameters "
                    "when using a Distribution object.",
                    node=name,
                )
            return
        if (
            not isinstance(spec.distribution, str)
            or spec.distribution not in SUPPORTED_DISTRIBUTIONS
        ):
            if (
                isinstance(spec.distribution, str)
                and spec.distribution in available_distributions()
            ):
                try:
                    get_distribution(spec.distribution, spec.parameters)
                except UnknownDistributionError as exc:
                    report.add_error(
                        "unknown_distribution",
                        str(exc),
                        node=name,
                    )
                except InvalidParameterError as exc:
                    report.add_error(
                        "invalid_parameter",
                        f"Invalid parameters for distribution node {name!r}: {exc}",
                        node=name,
                    )
                return
            report.add_error(
                "unknown_distribution",
                f"Distribution node {name!r} uses unsupported distribution "
                f"{spec.distribution!r}.",
                node=name,
            )
            return
        if "size" in spec.parameters:
            report.add_error(
                "invalid_parameter",
                f"Distribution node {name!r} parameters must not include 'size'.",
                node=name,
            )
        try:
            signature = inspect.signature(
                getattr(np.random.default_rng(0), spec.distribution)
            )
        except (TypeError, ValueError):
            signature = None
        if signature is not None:
            try:
                bound = signature.bind(size=1, **spec.parameters)
            except TypeError as exc:
                report.add_error(
                    "invalid_parameter",
                    f"Invalid parameters for distribution node {name!r}: {exc}",
                    node=name,
                )
                return
            bound.apply_defaults()
            parameters = dict(bound.arguments)
            parameters.pop("size", None)
            error = _distribution_parameter_error(spec.distribution, parameters)
            if error:
                report.add_error(
                    "invalid_parameter",
                    f"Invalid parameters for distribution node {name!r}: {error}",
                    node=name,
                )

    @staticmethod
    def _expression_error_code(error: ExpressionError) -> str:
        if isinstance(error, ExpressionSyntaxError):
            return "expression_syntax_error"
        if isinstance(error, UnsafeExpressionError):
            return "unsafe_expression"
        if isinstance(error, UnknownVariableError):
            return "unknown_variable"
        return "invalid_expression"

    def _validate_operation_spec(
        self,
        name: str,
        spec: _NodeSpec,
        report: ValidationReport,
    ) -> None:
        if not isinstance(spec.rowwise, bool):
            report.add_error(
                "invalid_parameter",
                f"Node {name!r} rowwise must be a boolean.",
                node=name,
            )
        dependencies = self._dependency_names(spec)
        is_expression = (
            spec.expression is not None
            or spec.expression_error is not None
            or spec.expression_source is not None
        )
        if is_expression:
            if spec.expression_error is not None:
                error = spec.expression_error
                report.add_error(
                    self._expression_error_code(error),
                    f"Node {name!r} has an invalid expression: {error}",
                    node=name,
                )
                return
            expression = spec.expression
            assert expression is not None
            mapping = (
                spec.incoming_nodes if isinstance(spec.incoming_nodes, Mapping) else {}
            )
            checked_sources: set[str] = set()
            for variable in expression.references:
                source = mapping.get(variable, variable)
                checked_sources.add(source)
                position = expression.position_of(variable)
                position_text = f" at position {position}" if position else ""
                if source not in self._nodes:
                    report.add_error(
                        "unknown_variable",
                        f"Node {name!r} expression references unknown variable "
                        f"{variable!r}{position_text}; missing node "
                        f"{source!r}.",
                        node=name,
                    )
                elif self._nodes[source].node_type == "output":
                    report.add_error(
                        "output_as_input",
                        f"Output node {source!r} cannot be used as an input to "
                        f"node {name!r} (variable {variable!r}{position_text}).",
                        node=name,
                    )
            for dependency in dependencies:
                if dependency in checked_sources:
                    continue
                if dependency not in self._nodes:
                    report.add_error(
                        "unknown_dependency",
                        f"Node {name!r} depends on unknown node {dependency!r}.",
                        node=name,
                    )
                elif self._nodes[dependency].node_type == "output":
                    report.add_error(
                        "output_as_input",
                        f"Output node {dependency!r} cannot be used as an input "
                        f"to node {name!r}.",
                        node=name,
                    )
            return
        for dependency in dependencies:
            if dependency not in self._nodes:
                report.add_error(
                    "unknown_dependency",
                    f"Node {name!r} depends on unknown node {dependency!r}.",
                    node=name,
                )
            elif self._nodes[dependency].node_type == "output":
                report.add_error(
                    "output_as_input",
                    f"Output node {dependency!r} cannot be used as an input to "
                    f"node {name!r}.",
                    node=name,
                )
        resolved: Callable[..., Any] | None = None
        if spec.operation_name is not None:
            if (
                not isinstance(spec.operation_name, str)
                or not spec.operation_name.strip()
            ):
                report.add_error(
                    "unknown_operation",
                    f"Node {name!r} requires a non-empty operation name.",
                    node=name,
                )
                return
            try:
                resolved = get_operation(spec.operation_name)
            except UnknownOperationError as exc:
                report.add_error(
                    "unknown_operation",
                    f"Node {name!r}: {exc}",
                    node=name,
                )
                return
        else:
            resolved = spec.operation
        if not callable(resolved):
            report.add_error(
                "invalid_operation",
                f"Node {name!r} requires a callable operation or registered "
                "operation name.",
                node=name,
            )
            return
        error = callable_argument_error(
            resolved,
            spec.incoming_nodes,
            rowwise=spec.rowwise is True,
        )
        if error:
            report.add_error(
                "invalid_parameter",
                f"Node {name!r} operation signature mismatch: {error}.",
                node=name,
            )

    def _validate_correlations(self, report: ValidationReport) -> None:
        group_membership: dict[str, int] = {}
        for index, (node_names, matrix) in enumerate(self._correlations):
            context = f"correlation[{index}]"
            if len(node_names) < 2:
                report.add_error(
                    "invalid_correlation",
                    f"{context}: correlations require at least two nodes.",
                    node=node_names[0] if node_names else None,
                )
            seen: set[str] = set()
            for node in node_names:
                if node in seen:
                    report.add_error(
                        "invalid_correlation",
                        f"{context}: node {node!r} appears more than once.",
                        node=node if isinstance(node, str) else None,
                    )
                elif isinstance(node, str):
                    previous_group = group_membership.get(node)
                    if previous_group is not None and previous_group != index:
                        report.add_error(
                            "invalid_correlation",
                            f"{context}: node {node!r} already participates in "
                            f"correlation[{previous_group}].",
                            node=node,
                        )
                seen.add(node)
                if node not in self._nodes:
                    report.add_error(
                        "invalid_correlation",
                        f"{context}: unknown node {node!r}.",
                        node=node if isinstance(node, str) else None,
                    )
                elif self._nodes[node].node_type != "distribution":
                    report.add_error(
                        "invalid_correlation",
                        f"{context}: node {node!r} must be a distribution node.",
                        node=node,
                    )
                if isinstance(node, str) and node not in group_membership:
                    group_membership[node] = index
            try:
                array = np.asarray(matrix, dtype=float)
            except (TypeError, ValueError) as exc:
                report.add_error(
                    "invalid_correlation",
                    f"{context}: correlation matrix must be numeric: {exc}",
                )
                continue
            size = len(node_names)
            if array.ndim != 2 or array.shape != (size, size):
                report.add_error(
                    "invalid_correlation",
                    f"{context}: correlation matrix dimensions {array.shape} "
                    f"do not match {size} nodes (expected ({size}, {size})).",
                )
                continue
            if not np.isfinite(array).all():
                report.add_error(
                    "invalid_correlation",
                    f"{context}: correlation matrix must contain finite values.",
                )
                continue
            symmetric = np.allclose(array, array.T, atol=1e-8)
            if not symmetric:
                report.add_error(
                    "invalid_correlation",
                    f"{context}: correlation matrix must be symmetric.",
                )
            if not np.allclose(np.diag(array), 1.0, atol=1e-8):
                report.add_error(
                    "invalid_correlation",
                    f"{context}: correlation matrix diagonal must be 1.",
                )
            if np.any(np.abs(array) > 1.0 + 1e-8):
                report.add_error(
                    "invalid_correlation",
                    f"{context}: correlation matrix entries must be between -1 and 1.",
                )
            if symmetric:
                eigenvalues = np.linalg.eigvalsh((array + array.T) / 2.0)
                if float(eigenvalues[0]) < -1e-8:
                    report.add_error(
                        "invalid_correlation",
                        f"{context}: correlation matrix must be positive "
                        f"semidefinite (minimum eigenvalue "
                        f"{float(eigenvalues[0]):.6g}).",
                    )

    def _validate_reachability(self, report: ValidationReport) -> None:
        outputs = self.output_names
        if not outputs:
            report.add_warning(
                "no_outputs",
                "Model has no output nodes declared.",
            )
            return
        reachable = set(outputs)
        stack = list(outputs)
        while stack:
            name = stack.pop()
            for dependency in self._dependency_names(self._nodes[name]):
                if dependency in self._nodes and dependency not in reachable:
                    reachable.add(dependency)
                    stack.append(dependency)
        for name in self._nodes:
            if name not in reachable:
                report.add_warning(
                    "unreachable_node",
                    f"Node {name!r} is not used by any output.",
                    node=name,
                )

    def validate(self) -> ValidationReport:
        """Validate the model and return all collected issues.

        Validation checks node identifiers, distribution names and parameter
        constraints, dependency references, callable signatures, correlation
        matrices and graph acyclicity. Warnings are added for unused nodes or
        models without outputs. No random sampling is performed.

        Returns
        -------
        ValidationReport
            Report containing collected ``errors`` and ``warnings``. Use
            ``report.raise_for_errors()`` to raise the most specific
            ``SkriskError`` subclass for the errors.
        """
        report = ValidationReport()
        for name, spec in self._nodes.items():
            if not isinstance(name, str) or not name.strip():
                report.add_error(
                    "invalid_identifier",
                    f"Node name {name!r} must be non-empty.",
                )
                continue
            if not _NODE_NAME_RE.match(name):
                report.add_error(
                    "invalid_identifier",
                    f"Node name {name!r} must be a valid identifier "
                    "(letters, digits and underscore, not starting with a digit).",
                    node=name,
                )
            if spec.node_type == "input":
                continue
            if spec.node_type == "distribution":
                self._validate_distribution_spec(name, spec, report)
                continue
            if spec.node_type in {"operation", "output"}:
                self._validate_operation_spec(name, spec, report)
                continue
            report.add_error(
                "invalid_node_type",
                f"Node {name!r} has unknown node type {spec.node_type!r}.",
                node=name,
            )
        self._validate_correlations(report)
        cycle = self._find_cycle()
        if cycle:
            report.add_error(
                "cycle",
                f"Model graph contains a cycle: {' -> '.join(cycle)}",
                node=cycle[0],
            )
        self._validate_reachability(report)
        return report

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

    def clone(self) -> Model:
        """Return an independent deep copy of this model.

        The clone preserves node specifications, correlations, metadata,
        simulation defaults and sampling configuration. Later edits to the
        clone do not affect the original model.
        """
        cloned = Model(
            seed=self.seed,
            nsim=self.nsim,
            metadata=copy.deepcopy(self.metadata),
            sampling=self.sampler,
            workers=self.workers,
            declared_scenarios=copy.deepcopy(self.declared_scenarios),
            report_settings=copy.deepcopy(self.report_settings),
        )
        cloned._nodes = copy.deepcopy(self._nodes)
        cloned._correlations = copy.deepcopy(self._correlations)
        cloned._source_path = self._source_path
        return cloned

    def export_rng_info(
        self,
        seed: Any = None,
        *,
        sampling: Any = None,
    ) -> dict[str, Any]:
        """Export the RNG scheme, seed, sampler and derived node seeds.

        Parameters
        ----------
        seed : int, str, bytes or numpy.random.SeedSequence, optional
            Seed to describe; defaults to the model seed.
        sampling : str, Sampler or mapping, optional
            Sampling strategy to describe; defaults to the model's configured
            sampler.

        Returns
        -------
        dict
            Mapping with ``rng_scheme_version``, ``seed``,
            ``seed_fingerprint``, ``nsim``, ``sampling_method``,
            ``sampling`` and per-distribution-node ``seed_words``/``seed_hex``
            entries.
        """
        effective_seed = self.seed if seed is None else seed
        validate_seed(effective_seed)
        effective_sampler = (
            self.sampler if sampling is None else normalize_sampler(sampling)
        )
        nodes: dict[str, dict[str, Any]] = {}
        for name, spec in self._nodes.items():
            if spec.node_type == "distribution":
                nodes[name] = {
                    "seed_words": node_seed_words(effective_seed, name),
                    "seed_hex": node_seed_hex(effective_seed, name),
                }
        return {
            "rng_scheme_version": RNG_SCHEME_VERSION,
            "seed": effective_seed,
            "seed_fingerprint": seed_fingerprint(effective_seed),
            "nsim": self.nsim,
            "sampling_method": effective_sampler.method,
            "sampling": effective_sampler.to_dict(),
            "nodes": nodes,
        }

    def replay(
        self,
        source: SimulationResult | Mapping[str, Any] | str | os.PathLike[str],
        *,
        verify: bool = True,
        strict_environment: bool = False,
    ) -> SimulationResult:
        """Replay a previous run, exported RNG description or run manifest.

        Parameters
        ----------
        source : SimulationResult, mapping or path
            A previous result (uses its ``seed`` and ``nsim``), an exported
            RNG info mapping from :meth:`export_rng_info`, or a versioned run
            manifest (mapping, JSON path, stream or JSON text). Manifests are
            verified against the model identity and recorded result checksums.
        verify : bool, default True
            Verify model identity, result checksums and manifest metadata for
            versioned manifests. When false the run is re-executed without
            checksum enforcement.
        strict_environment : bool, default False
            Treat Python/platform/package/lockfile differences as replay
            mismatches for versioned manifests.

        Returns
        -------
        SimulationResult
            Reproduced result using the same model seed, sampling settings and
            simulation size. Verified manifest replays carry a
            ``replay_verification`` report.

        Raises
        ------
        InvalidParameterError
            If the source is missing a seed or uses an unsupported RNG scheme.
        ReplayMismatchError
            If manifest verification detects a model, result or strict
            environment mismatch.
        TypeError
            If the source type is not supported.
        """
        if isinstance(source, (str, os.PathLike)) or (
            callable(getattr(source, "read", None)) and not isinstance(source, Mapping)
        ):
            from .reproducibility import replay_manifest

            return replay_manifest(
                source,
                model=self,
                verify=verify,
                strict_environment=strict_environment,
            )
        if isinstance(source, Mapping) and (
            "manifest_version" in source or source.get("kind") == MANIFEST_KIND
        ):
            from .reproducibility import replay_manifest

            return replay_manifest(
                source,
                model=self,
                verify=verify,
                strict_environment=strict_environment,
            )
        replay_sampling: Any = self.sampler
        if isinstance(source, SimulationResult):
            seed = source.seed
            nsim = source.nsim
            config = source.run_config.get("sampling")
            method = getattr(source, "sampling_method", None) or source.run_config.get(
                "sampling_method"
            )
            if method == "explicit_samples":
                raise InvalidParameterError(
                    "Cannot replay a run that used explicit distribution samples."
                )
            if isinstance(config, Mapping) and config:
                replay_sampling = config
            elif method is not None:
                replay_sampling = method
        elif isinstance(source, Mapping):
            if "seed" not in source:
                raise InvalidParameterError(
                    "Replay source mapping has no 'seed' entry."
                )
            scheme = source.get("rng_scheme_version")
            if scheme is not None and scheme != RNG_SCHEME_VERSION:
                raise InvalidParameterError(
                    f"Unsupported RNG scheme version {scheme!r}; expected "
                    f"{RNG_SCHEME_VERSION!r}."
                )
            seed = source["seed"]
            nsim = source.get("nsim", self.nsim)
            config = source.get("sampling")
            method = source.get("sampling_method")
            if method == "explicit_samples":
                raise InvalidParameterError(
                    "Cannot replay a run that used explicit distribution samples."
                )
            if isinstance(config, Mapping) and config:
                replay_sampling = config
            elif method is not None:
                replay_sampling = method
        else:
            raise TypeError(
                "replay() expects a SimulationResult, an exported RNG mapping, "
                "or a run manifest path/mapping."
            )
        return self.run(seed=seed, nsim=nsim, sampling=replay_sampling)

    def replay_from_manifest(
        self,
        manifest: Mapping[str, Any] | str | os.PathLike[str],
        *,
        verify: bool = True,
        strict_environment: bool = False,
    ) -> SimulationResult:
        """Replay a versioned run manifest against this model."""
        from .reproducibility import replay_manifest

        return replay_manifest(
            manifest,
            model=self,
            verify=verify,
            strict_environment=strict_environment,
        )

    def run(
        self,
        *,
        nsim: int | None = None,
        seed: Any = None,
        chunk_size: int | None = None,
        progress=None,
        memory_limit_bytes: int | None = None,
        sampling: Any = None,
        distribution_samples: Mapping[str, Any] | None = None,
        workers: int | None = None,
        manifest_path: str | os.PathLike[str] | None = None,
        input_data: Any = None,
    ) -> SimulationResult:
        """Validate and simulate the model in topological order.

        Parameters
        ----------
        nsim : int, optional
            Override the model's default number of simulations.
        seed : int, str, bytes or numpy.random.SeedSequence, optional
            Override the model's default seed.
        chunk_size : int, optional
            Number of observations evaluated per chunk. Results are identical
            for any chunk size; larger chunks trade memory for less overhead.
        progress : callable, optional
            Callback receiving a :class:`skrisk.engine.ProgressEvent` after
            each chunk. Return ``False`` to cancel (raises
            :class:`skrisk.exceptions.SimulationCancelled`).
        memory_limit_bytes : int, optional
            Optional memory hint used to cap the effective chunk size based on
            the number of model nodes. Result arrays still scale with
            ``nsim``; the cap bounds per-chunk working temporaries.
        sampling : str, Sampler, mapping or None, optional
            Sampling strategy override for this run: ``"monte_carlo"`` /
            ``"mc"``, ``"latin_hypercube"`` / ``"lhs"``, ``"sobol"`` or
            ``"halton"``. Defaults to the model's configured sampler.
        distribution_samples : mapping of str to array-like, optional
            Explicit samples for every distribution node. Mainly used by
            global sensitivity / counterfactual evaluations.
        workers : int, optional
            Number of worker processes for independent chunks. ``1`` (default
            model setting) runs single-process; larger values use process-based
            parallelism with identical deterministic results and streams.
            When ``chunk_size`` is omitted and ``workers > 1``, chunks are
            auto-sized to spread work across workers.
        manifest_path : path, optional
            If supplied, write the run's JSON reproducibility manifest to this
            explicit path after execution.
        input_data : LoadedData, sequence or mapping, optional
            External input-data provenance recorded in the run manifest under
            ``input_data.files`` (and optional explicit ``hashes`` for
            mappings). Use :func:`skrisk.data.load_data` results to include
            validated CSV/XLSX file/column hashes.

        Returns
        -------
        SimulationResult
            Container with values for every node, output values, metadata,
            seed, simulation size, node metadata, run configuration and
            captured run provenance.

        Raises
        ------
        ModelValidationError
            If the model is invalid. Specific subclasses such as
            ``CycleError``, ``UnknownDistributionError`` or
            ``InvalidParameterError`` are raised when all errors belong to a
            single category; the collected report is attached as ``report``.
        SimulationCancelled
            If a progress callback returns ``False``.
        """
        result = SimulationRunner(
            self,
            nsim=nsim,
            seed=seed,
            chunk_size=chunk_size,
            progress=progress,
            memory_limit_bytes=memory_limit_bytes,
            sampling=self.sampler if sampling is None else sampling,
            distribution_samples=distribution_samples,
            workers=self.workers if workers is None else workers,
        ).run()
        if input_data is not None:
            from .data import merge_manifest_input_data

            result.provenance["input_data"] = merge_manifest_input_data(
                result.provenance.get("input_data"),
                input_data,
            )
        if manifest_path is not None:
            result.write_manifest(manifest_path)
        return result

    def sobol_indices(
        self,
        output: str | None = None,
        *,
        factors: Sequence[str] | None = None,
        nsim: int = 1024,
        seed: Any = None,
        sampling: Any = "sobol",
        scramble: bool = True,
        n_bootstrap: int = 200,
        confidence_level: float = 0.95,
        convergence_points: Sequence[int] | None = None,
        labels: Mapping[str, str] | None = None,
        units: Mapping[str, str] | None = None,
    ):
        """Compute global first-order and total-effect Sobol indices.

        Uses Saltelli/Jansen estimators with a scrambled Sobol design by
        default. See :func:`skrisk.sobol.sobol_indices` for parameter details.
        """
        from .sobol import sobol_indices

        return sobol_indices(
            self,
            output,
            factors=factors,
            nsim=nsim,
            seed=seed,
            sampling=sampling,
            scramble=scramble,
            n_bootstrap=n_bootstrap,
            confidence_level=confidence_level,
            convergence_points=convergence_points,
            labels=labels,
            units=units,
        )

    sobol = sobol_indices
    global_sensitivity = sobol_indices
    sobol_sensitivity = sobol_indices

    def run_scenarios(self, scenarios, **kwargs):
        """Run named scenarios from this model and return a comparison object.

        See :func:`skrisk.scenarios.run_scenarios` for supported scenario
        overrides (input values, distribution parameters and model settings)
        and comparison options.
        """
        from .scenarios import run_scenarios

        return run_scenarios(self, scenarios, **kwargs)

    scenarios = run_scenarios
    compare_scenarios = run_scenarios

    def run_declared_scenarios(self, **kwargs):
        """Run the scenarios declared on this model (for example from YAML)."""
        if not self.declared_scenarios:
            raise InvalidParameterError(
                "Model has no declared scenarios; load a model file with a "
                "'scenarios' section or set declared_scenarios."
            )
        return self.run_scenarios(self.declared_scenarios, **kwargs)

    def run_scenario(self, scenario, **kwargs):
        """Run one scenario on a model clone and return its SimulationResult."""
        comparison = self.run_scenarios(scenario, **kwargs)
        return next(iter(comparison.runs.values())).result

    def run_scenario_sweep(self, parameter, values, **kwargs):
        """Run a one-parameter scenario sweep and return a comparison object."""
        from .scenarios import run_scenario_sweep

        return run_scenario_sweep(self, parameter, values, **kwargs)

    scenario_sweep = run_scenario_sweep
    sweep = run_scenario_sweep

    def to_dict(self) -> dict[str, Any]:
        """Serialize the model to the versioned portable model dictionary."""
        from .schema import model_to_dict

        return model_to_dict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Model:
        """Build and validate a model from a portable model dictionary."""
        from .schema import model_from_dict

        return model_from_dict(data)

    def to_yaml(self) -> str:
        """Serialize the model to canonical versioned YAML text."""
        from .schema import dumps_model

        return dumps_model(self)

    @classmethod
    def from_yaml(cls, text: str) -> Model:
        """Build and validate a model from safe YAML text."""
        from .schema import loads_model

        return loads_model(text)

    @classmethod
    def from_yaml_file(cls, path) -> Model:
        """Build and validate a model from a YAML file path."""
        from .schema import load_model

        return load_model(path)

    @property
    def source_path(self):
        """Path this model was loaded from or saved to, when known."""
        return self._source_path

    @property
    def format_version(self) -> int:
        """Portable model format version represented by this model."""
        from .schema import MODEL_FORMAT_VERSION

        return MODEL_FORMAT_VERSION

    @property
    def schema_version(self) -> int:
        """Alias for :attr:`format_version`."""
        return self.format_version

    def canonical_dict(self) -> dict[str, Any]:
        """Return the canonical order-independent mapping for this model."""
        from .schema import canonical_model_dict

        return canonical_model_dict(self)

    def canonical_json(self) -> str:
        """Return compact canonical JSON text for this model."""
        from .schema import canonical_model_json

        return canonical_model_json(self)

    def canonical_hash(self, *, algorithm: str = "sha256") -> str:
        """Return this model's canonical hexadecimal hash."""
        from .schema import model_hash

        return model_hash(self, algorithm=algorithm)

    @property
    def model_hash(self) -> str:
        """Canonical SHA-256 hash of this model's portable representation."""
        return self.canonical_hash()
