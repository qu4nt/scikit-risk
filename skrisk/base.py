import tempfile
from collections.abc import Callable, Mapping, Sequence

import networkx as nx
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.random import default_rng
from scipy.stats import kurtosis, skew

from .exceptions import (
    ModelValidationError,
    UnknownDistributionError,
    UnknownOperationError,
)
from .expressions import Expression, compile_expression
from .operations import get_operation
from .report import DEFAULT_PLOT_PALETTE, DEFAULT_PLOT_STYLE, skrisk_report
from .utils import check_path, generate_repeats, incremental_filename


def _plot_output_directory(file_path) -> str:
    if file_path is None:
        return tempfile.mkdtemp(prefix="skrisk-")
    return check_path(file_path)


class RiskProject(nx.DiGraph):
    """
    A class that represents and sets up a network used for visualizing and simulating risk management scenarios.

    Attributes:
        seed(int): Establishes the seed with which to perform all random operations.
        nsim(int): Number of simulations to perform when evaluating the entire network.
    """

    def __init__(self, seed=42, nsim=1000):
        super(RiskProject, self).__init__()
        self._seed = seed
        self.rng = default_rng(seed)
        self.nsim = nsim
        self.plot_palette = DEFAULT_PLOT_PALETTE
        self.plot_style = DEFAULT_PLOT_STYLE
        self.last_generated_graphic = ""

    @property
    def seed(self):
        return self._seed

    @seed.setter
    def seed(self, new_seed):
        self._seed = new_seed
        self.rng = default_rng(new_seed)

    def binomial(self, n: int, p: float):  # TODO Add distributions as mixins
        """
        Returns a RiskProject.nsim-sized array of samples drawn from a binomial distribution.

        Parameters:
            n
                Number of trials for which success will be evaluated during each simulation.
            p
                Probability of success for each trial.
        """
        return self.rng.binomial(n, p, self.nsim)

    def triangular(self, left: float, mode: float, right: float):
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

    def gamma(self, shape, scale):
        """
        Returns a RiskProject.nsim-sized array of randomly generated numbers using a gamma distribution.

        Parameters:
            shape
                Lower limit of the distribution. # TODO: Change this description!
            scale
                Most likely value of the distribution.

        """
        return self.rng.gamma(shape, scale, self.nsim)

    def add_input(self, name: str, value: float, description=""):
        """
        Creates a node that will return a fixed value when evaluated.

        Parameters:
            name
                Name of the node.
            value
                Value returned when the node is evaluated.
            description
                Comprehensive summary about the node.
        """
        self.add_node(
            name, **{"value": value, "description": description, "node_type": "input"}
        )

    def add_random(
        self,
        name: str,
        distribution: str,
        parameters: tuple[str] | dict[str, object],
        description="",
        graphtype="histogram",
    ):
        """
        Creates a node that randomly generates observations inside a RiskProject.nsim-sized array according to the distribution specified when evaluated.

        Parameters:
            name
                Name of the node.
            distribution
                Name of the function whose result will be saved inside this node value attribute when this node is evaluated.
            parameters
                Parameters passed to the distribution.
            description
                Comprehensive summary about the node.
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
        incoming_nodes: tuple[str],
        condition,
        parameters,
        description="",
    ):
        # TODO: Decide whenever to scrap this method, or add related functionality in the eval method.
        """
        Creates a node that represents a decision point in the network.

        Parameters:
            name
                Name of the node.
            incoming_nodes
                Names of the nodes that the conditional will take as an input (in the form of a tuple).
            condition
                Condition to be fulfilled for the decision node to return True.
            description
                Comprehensive summary about the node.
        """
        self.add_node(
            name,
            **{
                "value": None,
                "condition": condition,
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
        description="",
        graphtype="histogram",
    ):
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
        incoming_nodes: tuple[str],
        description="",
        graphtype="histogram",
    ):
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
        description="",
        graphtype="histogram",
    ):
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

    def validate_inputs(self):
        """

        Verifies if the input nodes in the network have other nodes pointing towards them, returning True if so.
        """
        return all([not self.in_degree(node) for node in self.input_nodes()])

    def validate_goals(self):
        """
        Returns True if all goal nodes have no outgoing edges (they are sinks).
        """
        return all(
            self.out_degree(node) == 0
            for node in self.nodes
            if self.nodes[node].get("node_type") == "goal"
        )

    def input_nodes(self):
        """
        Returns a list of all the nodes whose node_type is "input".
        """
        return [
            node for node in self.nodes if self.nodes[node].get("node_type") == "input"
        ]

    def random_nodes(self):
        """
        Returns a list of all the nodes whose node_type is "random".
        """
        return [
            node for node in self.nodes if self.nodes[node].get("node_type") == "random"
        ]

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

    def eval(self, node: str):
        """
        Fills out the "value" attribute of a node, doing the same for all other nodes pointing to it if necessary.
        This method uses the function name and parameters stored in the attributes of each node to generate the relevant RiskProject.nsim-sized arrays.

        Parameters
            node
                Name of the node to be evaluated (usually a goal node).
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

    def generate_stats(self, node: str, ignore=None, additional=None):
        # TODO: Add the functionality related to the ignore/additional parameters.
        """
        Generates and adds to the node an attribute named "stats" from its eval-generated value attribute.

        Parameters
            node
                Name of the node whose statistics will be generated.
            ignore
                List of names of the stats that you don't want to generate.
                  additional
                List of tuples whose first value corresponds to the name of the statistics to be generated, and the second corresponds to the function used.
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

    def print_stats(self, node: str, include=None):
        """
        Prints the stats attribute of a node inside a table.

        Parameters
            node
                Name of the node whose stats will be printed.
            include
                Optional iterable of statistic names to print. Prints all
                available statistics when omitted.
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

    def generate_histogram(
        self,
        node,
        title: str = "",
        file_path=None,
        **kwargs,
    ):
        """
        Generates a histogram for a node.

        Parameters:
            node
                Node for which the histogram will be generated.
            title
                Title for the histogram.
            file_path
                Directory where the histogram will be generated. When omitted,
                a new temporary directory is created.
            **kwargs
                Miscellaneous arguments for the seaborn.histplot() function.
        """
        try:
            import seaborn as sns
        except ImportError as exc:
            raise ImportError(
                "seaborn is required for plotting; install scikit-risk with the "
                "'plot' extra (e.g. `pip install \"scikit-risk[plot]\"`)."
            ) from exc

        output_dir = _plot_output_directory(file_path)
        hist_png_filename = incremental_filename(node, output_dir)
        palette = sns.color_palette(self.plot_palette)
        kwargs.setdefault("color", palette[0])

        figure = Figure()
        FigureCanvasAgg(figure)
        axes = figure.add_subplot(111)
        with sns.axes_style(self.plot_style):
            sns.histplot(self.nodes[node]["value"], ax=axes, **kwargs)
        axes.set_title(title)
        figure.savefig(hist_png_filename)
        self.last_generated_graphic = hist_png_filename
        print(f"Plot saved in file: {hist_png_filename}")

    def generate_piechart(
        self,
        node,
        title: str = "",
        file_path=None,
        **kwargs,
    ):
        """
        Generates a pie chart for a node.

        Parameters:
            node
                Node for which the pie chart will be generated.
            title
                Title for the pie chart.
            file_path
                Directory where the chart will be generated. When omitted,
                a new temporary directory is created.
            **kwargs
                Miscellaneous arguments passed to matplotlib's pie().
        """
        try:
            import seaborn as sns
        except ImportError as exc:
            raise ImportError(
                "seaborn is required for plotting; install scikit-risk with the "
                "'plot' extra (e.g. `pip install \"scikit-risk[plot]\"`)."
            ) from exc

        output_dir = _plot_output_directory(file_path)
        hist_png_filename = incremental_filename(node, output_dir)
        palette = sns.color_palette(self.plot_palette)
        data, keys = generate_repeats(self.nodes[node]["value"])

        figure = Figure()
        FigureCanvasAgg(figure)
        axes = figure.add_subplot(111)
        axes.pie(data, labels=keys, colors=palette, autopct="%.0f%%", **kwargs)
        axes.set_title(title)
        figure.savefig(hist_png_filename)
        self.last_generated_graphic = hist_png_filename
        print(f"Plot saved in file: {hist_png_filename}")

    def generate_report(self, file, skip=None, histogram_bins=10, markdown_dir=None):
        """
        Generates a Markdown report for the current network. Automatically
        appends the contents of markdown files with the same name as any of the
        network's nodes if they exist.

        All generated files (report and plots) are written inside the directory
        of ``file``. No artifacts are written to the current working directory
        unless the report path itself points there.

        Parameters:
            file
                Path of the .md file to be generated (with or without the .md
                extension).
            skip
                Node name or iterable of node names to skip.
            histogram_bins
                Number of bins in histograms.
            markdown_dir
                Optional directory to search for ``<node>.md`` description
                files. Defaults to the report output directory.
        """

        return skrisk_report(
            self,
            file,
            skip,
            histogram_bins,
            markdown_dir=markdown_dir,
        )

    def run(self):
        pass
