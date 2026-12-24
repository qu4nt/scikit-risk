from __future__ import annotations

import copy
import tempfile
import warnings as _warnings
from collections.abc import Callable, Mapping, Sequence
from typing import TYPE_CHECKING, Any

import networkx as nx
import numpy as np
from numpy.random import default_rng
from scipy.stats import kurtosis, skew

from .exceptions import (
    ModelValidationError,
    UnknownDistributionError,
    UnknownOperationError,
)
from .expressions import Expression, compile_expression
from .operations import available_operations, get_operation
from .report import DEFAULT_PLOT_PALETTE, DEFAULT_PLOT_STYLE, skrisk_report
from .utils import check_path, incremental_filename
from .visualization import (
    PlotConfig,
    PlotTheme,
    close_figure,
    plot_histogram,
    plot_pie,
)

if TYPE_CHECKING:  # pragma: no cover
    from .model import Model

__all__ = ["RiskProject"]

_MIGRATION_GUIDE_URL = (
    "https://qu4nt.github.io/scikit-risk/guides/migrating-from-riskproject/"
)
_REMOVAL_TARGET = "v1.0.0"


def _warn_deprecated(feature: str, replacement: str) -> None:
    _warnings.warn(
        f"{feature} is deprecated and will be removed no earlier than "
        f"{_REMOVAL_TARGET}; migrate to {replacement}. See the migration guide "
        f"at {_MIGRATION_GUIDE_URL}.",
        DeprecationWarning,
        stacklevel=3,
    )


def _plot_output_directory(file_path) -> str:
    if file_path is None:
        return tempfile.mkdtemp(prefix="skrisk-")
    return check_path(file_path)


class RiskProject(nx.DiGraph):
    """Legacy graph-based risk project compatibility shim.

    .. deprecated::
        ``RiskProject`` is deprecated and will be removed no earlier than
        ``v1.0.0``. Use :class:`skrisk.model.Model` for new models and see the
        :doc:`migration guide <migrating-from-riskproject>` for behavior
        differences and conversion guidance.

    The legacy API stores mutable values and statistics directly on graph
    nodes and draws random observations from one shared ``numpy.random.Generator``.
    The v2 :class:`skrisk.model.Model` API replaces this with immutable node
    specifications, deterministic per-node streams, a validated DAG and a
    :class:`skrisk.results.SimulationResult`.

    Parameters
    ----------
    seed : int, str, bytes or numpy.random.SeedSequence, default 42
        Seed used for the legacy shared random generator.
    nsim : int, default 1000
        Number of simulated observations.

    Attributes
    ----------
    seed : Any
        Current seed value (setting it resets the legacy generator).
    nsim : int
        Number of simulated observations.
    rng : numpy.random.Generator
        Legacy shared random generator.
    plot_palette : list of str
        Legacy plotting palette.
    plot_style : str
        Legacy plotting style name.
    last_generated_graphic : str
        Path of the most recently generated legacy plot.

    Examples
    --------
    >>> project = RiskProject(seed=42, nsim=100)  # doctest: +SKIP
    >>> project.add_input("price", 10.0)
    >>> project.add_formula("revenue", "price * 2")
    >>> project.eval("revenue")
    """

    def __init__(self, seed: Any = 42, nsim: int = 1000) -> None:
        _warn_deprecated("RiskProject", "skrisk.Model")
        super(RiskProject, self).__init__()
        self._seed = seed
        self.rng = default_rng(seed)
        self.nsim = nsim
        self.plot_palette = DEFAULT_PLOT_PALETTE
        self.plot_style = DEFAULT_PLOT_STYLE
        self.last_generated_graphic = ""

    @property
    def seed(self) -> Any:
        """Legacy random seed; setting it resets the shared generator."""
        return self._seed

    @seed.setter
    def seed(self, new_seed: Any) -> None:
        self._seed = new_seed
        self.rng = default_rng(new_seed)

    def binomial(self, n: int, p: float) -> np.ndarray:
        """
        Returns a RiskProject.nsim-sized array of samples drawn from a binomial distribution.

        Parameters:
            n
                Number of trials for which success will be evaluated during each simulation.
            p
                Probability of success for each trial.
        """
        return self.rng.binomial(n, p, self.nsim)

    def triangular(
        self,
        left: float,
        mode: float,
        right: float,
    ) -> np.ndarray:
        """
        Returns a RiskProject.nsim-sized array of randomly generated numbers using a triangular distribution.

        Parameters:
            left
                Lower limit of the distribution.
            mode
                Most likely value of the distribution.
            right
                Upper limit of the distribution.
        """
        return self.rng.triangular(left, mode, right, self.nsim)

    def gamma(self, shape: float, scale: float) -> np.ndarray:
        """
        Returns a RiskProject.nsim-sized array of randomly generated numbers using a gamma distribution.

        Parameters:
            shape
                Lower limit of the distribution. # TODO: Change this description!
            scale
                Most likely value of the distribution.

        """
        return self.rng.gamma(shape, scale, self.nsim)

    def add_input(self, name: str, value: Any, description: str = "") -> None:
        """Add a fixed-value input node to the legacy graph.

        Parameters
        ----------
        name : str
            Name of the node.
        value : Any
            Value returned when the node is evaluated.
        description : str, optional
            Human-readable summary of the node.
        """
        self.add_node(
            name, **{"value": value, "description": description, "node_type": "input"}
        )

    def add_random(
        self,
        name: str,
        distribution: str,
        parameters: Mapping[str, Any],
        description: str = "",
        graphtype: str = "histogram",
    ) -> None:
        """Add a legacy random node sampled from a NumPy distribution.

        Parameters
        ----------
        name : str
            Name of the node.
        distribution : str
            Name of the NumPy generator distribution method.
        parameters : mapping of str to Any
            Keyword parameters passed to the distribution.
        description : str, optional
            Human-readable summary of the node.
        graphtype : {"histogram", "pie"}, default "histogram"
            Legacy report chart type for the node.
        """
        self.add_node(
            name,
            **{
                "value": None,
                "distribution": distribution,
                "parameters": parameters,
                "description": description,
                "node_type": "random",
                "stats": None,
                "graphtype": graphtype,
            },
        )

    def add_decision(
        self,
        name: str,
        incoming_nodes: tuple[str, ...],
        condition: Callable[..., Any],
        parameters: Mapping[str, Any],
        description: str = "",
    ) -> None:
        """Add a legacy decision node (not supported by the v2 engine).

        .. deprecated::
            Decision nodes remain stored for graph compatibility only and are
            not evaluated by :meth:`eval` or convertible with :meth:`to_model`.
            Model branches with safe formula conditionals or separate scenarios.

        Parameters
        ----------
        name : str
            Name of the decision node.
        incoming_nodes : tuple of str
            Names of predecessor nodes.
        condition : callable
            Legacy condition callable.
        parameters : mapping of str to Any
            Legacy condition parameters.
        description : str, optional
            Human-readable summary of the node.
        """
        _warn_deprecated(
            "RiskProject.add_decision",
            "skrisk.Model formula conditionals or scenarios",
        )
        self.add_node(
            name,
            **{
                "value": None,
                "condition": condition,
                "parameters": parameters,
                "incoming_nodes": incoming_nodes,
                "description": description,
                "node_type": "decision",
            },
        )
        for node in incoming_nodes:
            self.add_edge(node, name)

    def add_operation(
        self,
        name: str,
        operation: str | Callable[..., object],
        incoming_nodes: Sequence[str] | Mapping[str, str],
        description: str = "",
        graphtype: str = "histogram",
    ) -> None:
        """
        Creates a node that performs an operation on incoming nodes when evaluated.

        Parameters:
            name
                Name of the node.
            operation
                Registered operation name (see :mod:`skrisk.operations`) or a
                callable. Legacy subclass method names remain supported for
                backwards compatibility.
            incoming_nodes
                Tuple with names for the input nodes whose value(s) will be
                taken as parameters, or a mapping from operation parameter
                names to incoming node names.
            description
                Comprehensive summary about the node.
        """
        if not isinstance(operation, str) and not callable(operation):
            raise ModelValidationError(
                "Operation must be a registered operation name or callable."
            )
        self.add_node(
            name,
            **{
                "value": None,
                "operation": operation,
                "incoming_nodes": incoming_nodes,
                "description": description,
                "node_type": "operation",
                "stats": None,
                "graphtype": graphtype,
            },
        )
        if isinstance(incoming_nodes, Mapping):
            for param, node in incoming_nodes.items():
                self.add_edge(node, name, param=param)
        else:
            for node in incoming_nodes:
                self.add_edge(node, name)

    def add_goal(
        self,
        name: str,
        operation: str | Callable[..., object],
        incoming_nodes: tuple[str, ...],
        description: str = "",
        graphtype: str = "histogram",
    ) -> None:
        """
        Creates a goal/output node, which serves as an endpoint for the network.

        Parameters:
            name
                Name of the node.
            operation
                Registered operation name or callable.
            incoming_nodes
                Tuple with names for the input nodes whose value(s) will be
                taken as parameters for the function.
            description
                Comprehensive summary about the node.
        """
        if not isinstance(operation, str) and not callable(operation):
            raise ModelValidationError(
                "Operation must be a registered operation name or callable."
            )
        self.add_node(
            name,
            **{
                "value": None,
                "operation": operation,
                "incoming_nodes": incoming_nodes,
                "description": description,
                "node_type": "goal",
                "stats": None,
                "graphtype": graphtype,
            },
        )
        for node in incoming_nodes:
            self.add_edge(node, name)

    def add_formula(
        self,
        name: str,
        expression: str | Expression,
        incoming_nodes: Mapping[str, str] | Sequence[str] | None = None,
        description: str = "",
        graphtype: str = "histogram",
    ) -> None:
        """Add a safe expression formula node to a legacy ``RiskProject``.

        Expressions are validated immediately and evaluated safely without
        Python ``eval``. ``incoming_nodes`` may map expression variable names to
        node names; by default each variable refers to the node with the same
        name.
        """
        if isinstance(incoming_nodes, str):
            if not description:
                description = incoming_nodes
                incoming_nodes = None
            else:
                incoming_nodes = (incoming_nodes,)
        compiled = (
            expression
            if isinstance(expression, Expression)
            else compile_expression(expression)
        )
        mapping: dict[str, str] = {
            reference: reference for reference in compiled.references
        }
        if incoming_nodes is not None:
            if isinstance(incoming_nodes, Mapping):
                mapping.update(
                    {str(key): str(value) for key, value in incoming_nodes.items()}
                )
            elif isinstance(incoming_nodes, Sequence) and not isinstance(
                incoming_nodes, (str, bytes)
            ):
                supplied = tuple(str(item) for item in incoming_nodes)
                if len(supplied) > len(compiled.references):
                    raise ModelValidationError(
                        f"Expression {compiled.source!r} has "
                        f"{len(compiled.references)} variables but "
                        f"incoming_nodes provides {len(supplied)} entries."
                    )
                mapping.update(dict(zip(compiled.references, supplied, strict=False)))
            else:
                raise ModelValidationError(
                    "incoming_nodes must be a mapping or sequence of node names."
                )
        self.add_node(
            name,
            **{
                "value": None,
                "operation": None,
                "expression": compiled.source,
                "compiled_expression": compiled,
                "incoming_nodes": mapping,
                "description": description,
                "node_type": "operation",
                "stats": None,
                "graphtype": graphtype,
            },
        )
        for variable, source in mapping.items():
            self.add_edge(source, name, param=variable)

    def validate_inputs(self) -> bool:
        """Return whether input nodes have no incoming graph edges."""
        return all([not self.in_degree(node) for node in self.input_nodes()])

    def validate_goals(self) -> bool:
        """Return whether all goal nodes are graph sinks."""
        return all(
            self.out_degree(node) == 0
            for node in self.nodes
            if self.nodes[node].get("node_type") == "goal"
        )

    def input_nodes(self) -> list[str]:
        """Return node names whose legacy ``node_type`` is ``"input"``."""
        return [
            node for node in self.nodes if self.nodes[node].get("node_type") == "input"
        ]

    def random_nodes(self) -> list[str]:
        """Return node names whose legacy ``node_type`` is ``"random"``."""
        return [
            node for node in self.nodes if self.nodes[node].get("node_type") == "random"
        ]

    def to_model(
        self,
        *,
        seed: Any = None,
        nsim: int | None = None,
        metadata: Mapping[str, Any] | None = None,
    ) -> Model:
        """Convert this legacy graph into a declarative v2 :class:`Model`.

        Inputs, random nodes, formulas, callable/registered operations and goal
        nodes are translated to equivalent :class:`skrisk.model.Model` nodes.
        The conversion is structural: results differ from legacy evaluation
        because v2 uses deterministic per-node RNG streams and vectorized
        evaluation. Legacy subclass operation methods and decision nodes
        require manual migration.

        Parameters
        ----------
        seed : Any, optional
            Seed override for the returned model (defaults to ``self.seed``).
        nsim : int, optional
            Simulation size override (defaults to ``self.nsim``).
        metadata : mapping of str to Any, optional
            Metadata attached to the returned model.

        Returns
        -------
        skrisk.model.Model
            Declarative model equivalent of this graph.

        Raises
        ------
        ModelValidationError
            If a node type cannot be converted automatically (for example a
            legacy subclass operation name or a decision node).
        """
        from .model import Model

        model = Model(
            seed=self.seed if seed is None else seed,
            nsim=self.nsim if nsim is None else nsim,
            metadata=copy.deepcopy(dict(metadata or {})),
            sampling="monte_carlo",
        )
        for node in self.nodes:
            data = self.nodes[node]
            node_type = data.get("node_type")
            description = str(data.get("description") or "")
            if node_type == "input":
                model.add_input(
                    node,
                    copy.deepcopy(data.get("value")),
                    description,
                )
                continue
            if node_type == "random":
                distribution = data.get("distribution")
                raw_parameters = data.get("parameters") or {}
                if isinstance(raw_parameters, Mapping):
                    parameters = copy.deepcopy(dict(raw_parameters))
                else:
                    raise ModelValidationError(
                        f"Cannot convert legacy random node {node!r}: positional "
                        "distribution parameters must be replaced with a mapping "
                        "in Model.add_distribution()."
                    )
                model.add_distribution(
                    node,
                    distribution,
                    parameters,
                    description,
                )
                continue
            if node_type in {"operation", "goal"}:
                raw_incoming = data.get("incoming_nodes")
                if isinstance(raw_incoming, Mapping):
                    incoming: Any = {
                        str(key): str(value) for key, value in raw_incoming.items()
                    }
                elif raw_incoming is not None:
                    incoming = tuple(str(item) for item in raw_incoming)
                else:
                    edge_mapping: dict[str, str] = {}
                    for pred in self.predecessors(node):
                        edge_data = self.get_edge_data(pred, node)
                        if isinstance(edge_data, Mapping) and edge_data.get("param"):
                            edge_mapping[str(edge_data["param"])] = str(pred)
                    incoming = edge_mapping or tuple(
                        str(pred) for pred in self.predecessors(node)
                    )
                incoming_argument = incoming or None
                if data.get("expression") is not None:
                    expression = data["expression"]
                    if node_type == "goal":
                        model.add_output_formula(
                            node,
                            expression,
                            incoming if isinstance(incoming, Mapping) else None,
                            description=description,
                        )
                    else:
                        model.add_formula(
                            node,
                            expression,
                            incoming if isinstance(incoming, Mapping) else None,
                            description=description,
                        )
                    continue
                operation = data.get("operation")
                if isinstance(operation, str):
                    if self._legacy_subclass_operation(operation) is not None:
                        raise ModelValidationError(
                            f"Cannot convert legacy node {node!r}: operation "
                            f"{operation!r} is a RiskProject subclass method. "
                            "Move it to a module-level function or register it "
                            "with @skrisk.operation, then reference it from "
                            "Model.add_operation()/add_output()."
                        )
                    if operation not in available_operations():
                        raise ModelValidationError(
                            f"Cannot convert legacy node {node!r}: operation "
                            f"{operation!r} is neither a registered operation nor "
                            "a callable. Register it with @skrisk.operation."
                        )
                    target: Any = operation
                elif callable(operation):
                    target = operation
                else:
                    raise ModelValidationError(
                        f"Cannot convert legacy node {node!r}: operation must be "
                        "a callable or registered operation name."
                    )
                if node_type == "goal":
                    model.add_output(
                        node,
                        target,
                        incoming_argument,
                        description=description,
                    )
                else:
                    model.add_operation(
                        node,
                        target,
                        incoming_argument,
                        description=description,
                    )
                continue
            if node_type == "decision":
                raise ModelValidationError(
                    f"Cannot convert legacy decision node {node!r}: decision "
                    "nodes are removed in v2. Express the branch with a safe "
                    "formula using where(condition, true_value, false_value) or "
                    "separate Model scenarios."
                )
            raise ModelValidationError(
                f"Cannot convert legacy node {node!r} with node_type "
                f"{node_type!r}; migrate it manually to a Model node."
            )
        return model

    def _legacy_distribution(self, name: str) -> Callable[..., object]:
        if not isinstance(name, str) or not name or name.startswith("_"):
            raise UnknownDistributionError(f"Unknown legacy distribution {name!r}.")
        legacy_methods = {
            "binomial": RiskProject.binomial,
            "triangular": RiskProject.triangular,
            "gamma": RiskProject.gamma,
        }
        method = legacy_methods.get(name)
        if method is not None:
            return method.__get__(self, type(self))
        try:
            generator_method = object.__getattribute__(self.rng, name)
        except AttributeError:
            generator_method = None
        if not callable(generator_method):
            raise UnknownDistributionError(f"Unknown legacy distribution {name!r}.")

        def draw(**parameters):
            if "size" not in parameters:
                parameters["size"] = self.nsim
            return generator_method(**parameters)

        return draw

    def _legacy_subclass_operation(
        self,
        name: str,
    ) -> Callable[..., object] | None:
        """Resolve legacy methods defined on user subclasses of RiskProject.

        This compatibility path never exposes graph methods from ``RiskProject``
        itself; new code should register operations with :mod:`skrisk.operations`
        or use :class:`skrisk.model.Model`.
        """
        if not isinstance(name, str) or not name or name.startswith("_"):
            return None
        for cls in type(self).__mro__:
            if cls is RiskProject:
                break
            if name in cls.__dict__:
                attribute = cls.__dict__[name]
                if isinstance(attribute, (staticmethod, classmethod, property)):
                    return None
                if callable(attribute):
                    return attribute.__get__(self, type(self))
                return None
        return None

    def eval(self, node: str) -> Any:
        """Evaluate a legacy graph node and cache its value.

        Parameters
        ----------
        node : str
            Name of the node to evaluate (usually a goal node).

        Returns
        -------
        Any
            Evaluated value stored on the node. Stochastic nodes return arrays
            of length ``nsim``; input and scalar operations return scalars.
        """
        data = self.nodes[node]
        if node in self.input_nodes():
            return data["value"]
        if node in self.random_nodes():
            function = self._legacy_distribution(data["distribution"])
            data["value"] = function(**(data["parameters"]))
            return data["value"]
        if data.get("expression") is not None:
            compiled = data.get("compiled_expression")
            if compiled is None:
                compiled = compile_expression(data["expression"])
                data["compiled_expression"] = compiled
            mapping = data.get("incoming_nodes") or {}
            values: dict[str, object] = {}
            for variable, source in mapping.items():
                source_data = self.nodes.get(source)
                if source_data is None or "node_type" not in source_data:
                    continue
                values[variable] = self.eval(source)
            data["value"] = compiled.evaluate(values)
            return data["value"]
        incoming = data.get("incoming_nodes")
        if isinstance(incoming, Mapping):
            param_map = {
                pred: self.get_edge_data(pred, node).get("param")
                for pred in self.predecessors(node)
                if self.get_edge_data(pred, node).get("param")
            }
            values = {pred: self.eval(pred) for pred in self.predecessors(node)}
            parameters = {param_map.get(key, key): values[key] for key in values}
            positional_args: tuple[object, ...] = ()
        else:
            dependencies = (
                tuple(incoming)
                if isinstance(incoming, Sequence)
                and not isinstance(incoming, (str, bytes))
                else tuple(self.predecessors(node))
            )
            positional_args = tuple(self.eval(pred) for pred in dependencies)
            parameters = {}
        operation = data.get("operation")
        if isinstance(operation, str):
            function = self._legacy_subclass_operation(operation)
            if function is None:
                try:
                    function = get_operation(operation)
                except UnknownOperationError:
                    raise UnknownOperationError(
                        f"Unknown operation {operation!r} for node {node!r}; "
                        "register it with skrisk.operations.operation or use "
                        "skrisk.model.Model."
                    ) from None
        elif callable(operation):
            function = operation
        else:
            raise UnknownOperationError(
                f"Node {node!r} requires a callable operation or a registered "
                "operation name."
            )
        if isinstance(incoming, Mapping):
            data["value"] = function(**parameters)
        else:
            data["value"] = function(*positional_args)
        return data["value"]

    def generate_stats(
        self,
        node: str,
        ignore: Any = None,
        additional: Any = None,
    ) -> dict[str, Any]:
        """Compute and store legacy summary statistics for a node.

        Parameters
        ----------
        node : str
            Name of the node whose evaluated value will be summarized.
        ignore : Any, optional
            Reserved legacy argument (ignored).
        additional : Any, optional
            Reserved legacy argument (ignored).

        Returns
        -------
        dict of str to Any
            Basic summary statistics stored on the node.
        """
        stats = {
            "mean": np.mean(self.nodes[node]["value"], axis=0),
            "max": np.max(self.nodes[node]["value"], axis=0),
            "min": np.min(self.nodes[node]["value"], axis=0),
            "std": np.std(self.nodes[node]["value"], axis=0),
            "median": np.median(self.nodes[node]["value"], axis=0),
            "skew": skew(self.nodes[node]["value"]),
            "kurt": kurtosis(self.nodes[node]["value"]),
        }
        self.nodes[node]["stats"] = stats
        return stats

    def print_stats(self, node: str, include: Any = None) -> None:
        """Print stored legacy statistics for a node.

        Parameters
        ----------
        node : str
            Name of the node whose statistics will be printed.
        include : iterable of str, optional
            Optional statistic names to print. All available statistics are
            printed when omitted.
        """
        stats = self.nodes[node].get("stats")
        if stats is None:
            raise ValueError(
                f"Statistics for node {node!r} have not been generated; "
                "call generate_stats() first."
            )
        selected = (
            list(stats.items())
            if include is None
            else [(name, stats[name]) for name in include]
        )
        longesti = max((len(str(name)) for name, _ in selected), default=0)
        longestj = max((len(str(value)) for _, value in selected), default=0)
        fullwidth = longesti + longestj + 3
        print(("Stats for " + node).center(fullwidth))
        print("-" * fullwidth)
        for name, value in selected:
            print(str(name).ljust(longesti) + " # " + str(value).rjust(longestj))

    def _legacy_plot_theme(self) -> PlotTheme:
        palette = tuple(self.plot_palette or DEFAULT_PLOT_PALETTE)
        try:
            return PlotTheme(palette=palette, grid=True, name="legacy")
        except Exception:
            return PlotTheme(grid=True, name="legacy")

    def generate_histogram(
        self,
        node: str,
        title: str = "",
        file_path: Any = None,
        **kwargs: Any,
    ) -> None:
        """Generate a histogram for a node (deprecated legacy API).

        .. deprecated::
            Use :meth:`skrisk.results.SimulationResult.histogram` or
            :func:`skrisk.visualization.plot_histogram` for explicit figure
            handling, themes and output paths. This method delegates to the
            new visualization backend and writes an incrementally named PNG
            inside ``file_path`` (or a fresh temporary directory when omitted).
            It will be removed no earlier than ``v1.0.0``.
        """
        _warn_deprecated(
            "RiskProject.generate_histogram",
            "SimulationResult.histogram() or skrisk.visualization.plot_histogram()",
        )
        output_dir = _plot_output_directory(file_path)
        hist_png_filename = incremental_filename(node, output_dir)
        options = dict(kwargs)
        config_kwargs = {
            "title": title,
            "theme": self._legacy_plot_theme(),
        }
        if "bins" in options:
            config_kwargs["bins"] = options.pop("bins")
        if "legend" in options:
            config_kwargs["legend"] = bool(options.pop("legend"))
        if "color" in options:
            config_kwargs["color"] = options.pop("color")
        if "alpha" in options:
            config_kwargs["alpha"] = options.pop("alpha")
        kde = options.pop("kde", None)
        if kde:
            config_kwargs["kde"] = True
            config_kwargs["density"] = True
        stat = options.pop("stat", None)
        if stat in {"density", "probability", "proportion"}:
            config_kwargs["density"] = True
        # Accept common histogram-axis kwargs while silently dropping
        # seaborn-only styling options that no longer apply.
        artist_kwargs = {}
        for key in (
            "rwidth",
            "histtype",
            "align",
            "orientation",
            "cumulative",
            "edgecolor",
            "linewidth",
        ):
            if key in options:
                artist_kwargs[key] = options.pop(key)
        figure = plot_histogram(
            self.nodes[node]["value"],
            name=node,
            save_path=hist_png_filename,
            config=PlotConfig(**config_kwargs),
            **artist_kwargs,
        )
        close_figure(figure)
        self.last_generated_graphic = hist_png_filename
        print(f"Plot saved in file: {hist_png_filename}")

    def generate_piechart(
        self,
        node: str,
        title: str = "",
        file_path: Any = None,
        **kwargs: Any,
    ) -> None:
        """Generate a pie chart for a node (deprecated legacy API).

        .. deprecated::
            Use :meth:`skrisk.results.SimulationResult.pie` or
            :func:`skrisk.visualization.plot_pie` instead. This delegate keeps
            the legacy output naming and temporary-directory fallback and will
            be removed no earlier than ``v1.0.0``.
        """
        _warn_deprecated(
            "RiskProject.generate_piechart",
            "SimulationResult.pie() or skrisk.visualization.plot_pie()",
        )
        output_dir = _plot_output_directory(file_path)
        hist_png_filename = incremental_filename(node, output_dir)
        options = dict(kwargs)
        config_kwargs = {
            "title": title,
            "theme": self._legacy_plot_theme(),
            "autopct": options.pop("autopct", "%.0f%%"),
        }
        pie_kwargs = {}
        for key in ("startangle", "counterclock", "wedgeprops", "textprops"):
            if key in options:
                pie_kwargs[key] = options.pop(key)
        figure = plot_pie(
            self.nodes[node]["value"],
            name=node,
            save_path=hist_png_filename,
            config=PlotConfig(**config_kwargs),
            **pie_kwargs,
        )
        close_figure(figure)
        self.last_generated_graphic = hist_png_filename
        print(f"Plot saved in file: {hist_png_filename}")

    def generate_report(
        self,
        file: Any,
        skip: Any = None,
        histogram_bins: int = 10,
        markdown_dir: Any = None,
    ) -> Any:
        """Generate a legacy Markdown report for the current graph.

        .. deprecated::
            The SnakeMD report generator is a legacy API retained for
            compatibility; it will be removed no earlier than ``v1.0.0``. Use
            ``SimulationResult`` tables/charts with the future reporting bundle
            API or export the data directly.

        All generated files (report and plots) are written inside the directory
        of ``file``. No artifacts are written to the current working directory
        unless the report path itself points there.

        Parameters
        ----------
        file : path-like
            Output ``.md`` path (with or without extension).
        skip : str or iterable of str, optional
            Node names to exclude from the report.
        histogram_bins : int, default 10
            Number of histogram bins.
        markdown_dir : path-like, optional
            Directory containing optional ``<node>.md`` description files.
            Defaults to the report output directory.

        Returns
        -------
        Any
            The SnakeMD document returned by the legacy reporter.
        """
        _warn_deprecated(
            "RiskProject.generate_report",
            "SimulationResult tables/charts and the reporting workflow",
        )
        return skrisk_report(
            self,
            file,
            skip,
            histogram_bins,
            markdown_dir=markdown_dir,
        )

    def run(self) -> None:
        """Legacy no-op placeholder retained for API compatibility."""
        _warn_deprecated("RiskProject.run", "Model.run()")
