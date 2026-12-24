"""Simulation result container."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import numpy as np

from .exceptions import InvalidParameterError

if TYPE_CHECKING:
    import pandas as pd

    from .export import ExportArtifacts

__all__ = ["SimulationResult"]


def _json_safe(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, np.random.SeedSequence):
        return {
            "entropy": _json_safe(value.entropy),
            "spawn_key": _json_safe(list(value.spawn_key)),
            "pool_size": value.pool_size,
        }
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    return value


class SimulationResult:
    """Container for the values produced by a simulation run.

    Parameters
    ----------
    values : mapping of str to Any
        Computed value for every node in the model.
    metadata : mapping of str to Any, optional
        Model metadata such as title, description or assumptions.
    seed : Any, optional
        Seed used for the simulation.
    nsim : int, optional
        Number of simulated observations.
    outputs : iterable of str, optional
        Names of the model output nodes.
    rng_scheme_version : str or None, optional
        Version identifier of the deterministic RNG stream scheme.
    node_metadata : mapping of str to Any, optional
        Metadata describing each model node (type, description, distribution,
        dependencies).
    run_config : mapping of str to Any, optional
        Configuration of the simulation run (nsim, seed, effective chunk size,
        memory limit and RNG scheme version).
    correlation_diagnostics : mapping of str to Any, optional
        Diagnostics comparing target and achieved Spearman correlations for
        correlation groups.
    sampling_method : str, optional
        Canonical sampling strategy used for the run (for example
        ``"monte_carlo"``, ``"latin_hypercube"``, ``"sobol"`` or
        ``"halton"``).
    sampling_config : mapping of str to Any, optional
        JSON-friendly configuration of the sampling strategy.
    provenance : mapping of str to Any, optional
        Run provenance captured by the simulation engine: model identity and
        hash, environment snapshot, input data hashes, command line and
        timestamps.

    Attributes
    ----------
    values : mapping of str to Any
        Read-only mapping of all node values.
    outputs : mapping of str to Any
        Read-only mapping containing only output node values.
    metadata : dict
        Copy of the model metadata.
    seed : Any
        Seed used for the run.
    nsim : int or None
        Number of simulations in the run.
    output_names : tuple of str
        Names of the model outputs.
    rng_scheme_version : str or None
        Version identifier of the deterministic RNG stream scheme.
    node_metadata : dict
        Copy of per-node metadata.
    run_config : dict
        Copy of the run configuration.
    correlation_diagnostics : dict
        Copy of correlation diagnostics; empty when no correlations are used.
    sampling_method : str or None
        Canonical sampling strategy used for the run.
    sampling_config : dict
        Copy of the sampling configuration recorded for the run.
    provenance : dict
        Copy of the run provenance captured for the manifest.
    replay_verification : ReplayVerification or None
        Verification report attached when the result was produced by a
        verified manifest replay.
    """

    def __init__(
        self,
        values: dict[str, Any],
        *,
        metadata: dict[str, Any] | None = None,
        seed: Any = None,
        nsim: int | None = None,
        outputs: tuple[str, ...] | list[str] | None = None,
        rng_scheme_version: str | None = None,
        node_metadata: dict[str, Any] | None = None,
        run_config: dict[str, Any] | None = None,
        correlation_diagnostics: dict[str, Any] | None = None,
        sampling_method: str | None = None,
        sampling_config: dict[str, Any] | None = None,
        provenance: dict[str, Any] | None = None,
    ) -> None:
        self._values = dict(values)
        self._output_names = tuple(outputs or ())
        self.metadata = deepcopy(dict(metadata or {}))
        self.seed = seed
        self.nsim = nsim
        self.rng_scheme_version = rng_scheme_version
        self.node_metadata = deepcopy(dict(node_metadata or {}))
        self.run_config = deepcopy(dict(run_config or {}))
        self.correlation_diagnostics = deepcopy(dict(correlation_diagnostics or {}))
        if sampling_method is None:
            sampling_method = self.run_config.get("sampling_method")
        self.sampling_method = sampling_method
        if sampling_config is None:
            config = self.run_config.get("sampling")
            sampling_config = config if isinstance(config, dict) else {}
        self.sampling_config = deepcopy(dict(sampling_config or {}))
        self.provenance = deepcopy(dict(provenance or {}))
        self.replay_verification = None

    @property
    def model_hash(self) -> str | None:
        """Canonical model hash recorded in this result's provenance."""
        model = self.provenance.get("model")
        if isinstance(model, Mapping):
            value = model.get("hash")
            return str(value) if value is not None else None
        return None

    @property
    def result_checksum(self) -> str:
        """Overall deterministic checksum of this result's node values."""
        from .reproducibility import result_checksum

        return result_checksum(self)

    @property
    def result_checksums(self) -> dict[str, Any]:
        """Structured checksums for all nodes and outputs of this result."""
        from .reproducibility import result_checksum_details

        return result_checksum_details(self)

    @property
    def values(self):
        """Read-only mapping of all node values."""
        return MappingProxyType(self._values)

    @property
    def outputs(self):
        """Read-only mapping of output node values."""
        return MappingProxyType(
            {
                name: self._values[name]
                for name in self._output_names
                if name in self._values
            }
        )

    @property
    def output_names(self) -> tuple[str, ...]:
        """Names of the model output nodes."""
        return self._output_names

    def __getitem__(self, node: str) -> Any:
        return self._values[node]

    def __contains__(self, node: object) -> bool:
        return node in self._values

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def keys(self):
        """Return the node names in the result."""
        return self._values.keys()

    def items(self):
        """Return ``(node, value)`` pairs for all nodes."""
        return self._values.items()

    def get(self, node: str, default: Any = None) -> Any:
        """Return the value for ``node`` or ``default`` if it is missing."""
        return self._values.get(node, default)

    @property
    def sampler(self) -> str | None:
        """Canonical sampling method recorded for the run."""
        return self.sampling_method

    def run_manifest(
        self,
        *,
        base_directory: Any = None,
    ) -> dict[str, Any]:
        """Return a JSON-friendly reproducibility manifest for this run.

        The manifest records the seed, simulation size, RNG scheme/sampling,
        chunking and worker settings, model hash and schema version, input
        hashes, environment snapshot, command line and timestamps, plus
        deterministic per-node/overall result checksums. It contains no
        environment variables or secret-bearing command arguments.
        """
        from .reproducibility import build_run_manifest

        return build_run_manifest(self, base_directory=base_directory)

    manifest = run_manifest
    to_manifest = run_manifest

    def manifest_json(self, *, indent: int | None = 2) -> str:
        """Serialize this result's run manifest as strict JSON text."""
        from .reproducibility import manifest_json

        return manifest_json(self, indent=indent)

    to_manifest_json = manifest_json

    def write_manifest(
        self,
        path: Any,
        *,
        indent: int | None = 2,
    ):
        """Write the run manifest as JSON to ``path`` and return the path."""
        from .reproducibility import write_run_manifest

        return write_run_manifest(self, path, indent=indent)

    def to_dataframe(self, nodes: Any = None) -> pd.DataFrame:
        """Return per-node samples as a typed DataFrame."""
        from .export import samples_dataframe

        return samples_dataframe(self, nodes=nodes)

    def export_samples(
        self,
        path: str | Path,
        *,
        nodes: Any = None,
        format: str | None = None,
    ) -> Path:
        """Write per-node samples to an explicit CSV or Parquet file."""
        from .export import write_samples

        return write_samples(self, path, nodes=nodes, format=format)

    def export_summary(
        self,
        path: str | Path,
        *,
        nodes: Any = None,
        format: str | None = None,
        **kwargs: Any,
    ) -> Path:
        """Write summary statistics to an explicit CSV or Parquet file."""
        from .export import write_summary

        return write_summary(self, path, nodes=nodes, format=format, **kwargs)

    def export_risk_metrics(
        self,
        path: str | Path,
        *,
        nodes: Any = None,
        format: str | None = None,
        **kwargs: Any,
    ) -> Path:
        """Write VaR/CVaR/stoplight-compatible risk metrics to CSV or Parquet."""
        from .export import write_risk_metrics

        return write_risk_metrics(self, path, nodes=nodes, format=format, **kwargs)

    def export_results(
        self,
        output_dir: str | Path,
        **kwargs: Any,
    ) -> ExportArtifacts:
        """Export samples, summary, metadata and optional artifacts to a directory."""
        from .export import export_results

        return export_results(self, output_dir, **kwargs)

    def export_csv(
        self,
        output_dir: str | Path,
        **kwargs: Any,
    ) -> ExportArtifacts:
        """Export result artifacts as CSV files into an explicit directory."""
        from .export import export_csv

        return export_csv(self, output_dir, **kwargs)

    def export_parquet(
        self,
        output_dir: str | Path,
        **kwargs: Any,
    ) -> ExportArtifacts:
        """Export result artifacts as Parquet files into an explicit directory."""
        from .export import export_parquet

        return export_parquet(self, output_dir, **kwargs)

    def summary(
        self,
        nodes=None,
        *,
        percentiles=None,
        confidence_level: float = 0.95,
        method: str = "batch_means",
        n_batches: int | None = None,
        n_bootstrap: int = 500,
        seed: Any = None,
        convergence_tolerance: float = 0.10,
    ):
        """Compute summary statistics, uncertainty and convergence diagnostics.

        Parameters
        ----------
        nodes : str or sequence of str, optional
            Node names to summarize. Defaults to model outputs when present,
            otherwise all nodes in the result.
        percentiles : sequence of float or float, optional
            Configurable quantiles as fractions in ``[0, 1]`` or percentages
            in ``[0, 100]``. Defaults to 5, 25, 50, 75 and 95 percentiles.
        confidence_level : float, default 0.95
            Confidence level for mean and quantile intervals.
        method : {"batch_means", "bootstrap"}, default "batch_means"
            Monte Carlo uncertainty method. Bootstrap resampling is
            deterministic for a fixed ``seed``.
        n_batches : int, optional
            Number of contiguous batches for batch-means diagnostics.
        n_bootstrap : int, default 500
            Number of bootstrap resamples when ``method="bootstrap"``.
        seed : int, str, bytes or SeedSequence, optional
            Seed for deterministic bootstrap resampling.
        convergence_tolerance : float, default 0.10
            Maximum allowed ratio of mean confidence-interval half-width to
            node standard deviation (or ``|mean|`` when std is zero) for
            convergence.

        Returns
        -------
        skrisk.analytics.SummaryResult
            Structured summary result with ``.to_dataframe()``,
            ``.to_dict()``, ``.to_json()`` and per-node diagnostics.
        """
        from .analytics import summarize_result

        return summarize_result(
            self,
            nodes=nodes,
            percentiles=percentiles,
            confidence_level=confidence_level,
            method=method,
            n_batches=n_batches,
            n_bootstrap=n_bootstrap,
            seed=seed,
            convergence_tolerance=convergence_tolerance,
        )

    def sensitivity(
        self,
        output: str,
        factors=None,
        *,
        include_intermediate: bool = False,
        low_quantile: float = 0.10,
        high_quantile: float = 0.90,
        conditional_bins: int = 5,
        labels=None,
        units=None,
    ):
        """Compute local sensitivity metrics for one output node.

        Returns a structured :class:`skrisk.sensitivity.SensitivityResult` with
        Spearman/Pearson correlations, standardized regression coefficients,
        variance contributions and conditional expectation/contribution
        measures. Intermediate formula nodes are excluded unless
        ``include_intermediate=True`` or explicitly listed in ``factors``.
        """
        from .sensitivity import sensitivity_analysis

        return sensitivity_analysis(
            self,
            output,
            factors,
            include_intermediate=include_intermediate,
            low_quantile=low_quantile,
            high_quantile=high_quantile,
            conditional_bins=conditional_bins,
            labels=labels,
            units=units,
        )

    sensitivity_analysis = sensitivity
    local_sensitivity = sensitivity

    def tornado_data(
        self,
        output: str,
        factors=None,
        *,
        low_quantile: float = 0.10,
        high_quantile: float = 0.90,
        quantiles=None,
        include_intermediate: bool = False,
        labels=None,
        units=None,
    ):
        """Return tornado-chart-ready low/high quantile swing data."""
        from .sensitivity import tornado_data

        return tornado_data(
            self,
            output,
            factors,
            low_quantile=low_quantile,
            high_quantile=high_quantile,
            quantiles=quantiles,
            include_intermediate=include_intermediate,
            labels=labels,
            units=units,
        )

    tornado = tornado_data
    tornado_chart_data = tornado_data

    def _risk_node_values(self, node: str) -> Any:
        if not isinstance(node, str) or node not in self._values:
            raise KeyError(
                f"Unknown node {node!r}; available nodes: {', '.join(self._values)}."
            )
        return self._values[node]

    def value_at_risk(
        self,
        node: str,
        confidence_level: float = 0.95,
        *,
        tail: str = "upper",
    ) -> float:
        """Empirical Value at Risk at ``confidence_level``.

        ``tail="upper"`` (default) returns the upper-tail confidence quantile;
        ``tail="lower"`` returns the lower-tail ``1 - confidence_level``
        quantile. Values are not sign-flipped.
        """
        from .analytics import value_at_risk

        return value_at_risk(
            self._risk_node_values(node),
            confidence_level,
            tail=tail,
        )

    var = value_at_risk

    def conditional_value_at_risk(
        self,
        node: str,
        confidence_level: float = 0.95,
        *,
        tail: str = "upper",
    ) -> float:
        """Empirical CVaR / expected shortfall at ``confidence_level``."""
        from .analytics import conditional_value_at_risk

        return conditional_value_at_risk(
            self._risk_node_values(node),
            confidence_level,
            tail=tail,
        )

    cvar = conditional_value_at_risk

    def expected_shortfall(
        self,
        node: str,
        confidence_level: float = 0.95,
        *,
        tail: str = "upper",
    ) -> float:
        """Alias for :meth:`conditional_value_at_risk`."""
        return self.conditional_value_at_risk(
            node,
            confidence_level,
            tail=tail,
        )

    def exceedance_probability(
        self,
        node: str,
        threshold: Any,
        *,
        inclusive: bool = False,
    ) -> float | np.ndarray:
        """Empirical probability ``P(X > threshold)`` (or ``P(X >= threshold)``)."""
        from .analytics import exceedance_probability

        return exceedance_probability(
            self._risk_node_values(node),
            threshold,
            inclusive=inclusive,
        )

    probability_of_exceedance = exceedance_probability

    def cdf(self, node: str, x: Any) -> float | np.ndarray:
        """Empirical CDF query ``P(X <= x)``."""
        from .analytics import empirical_cdf

        return empirical_cdf(self._risk_node_values(node), x)

    def percentile(self, node: str, q: Any) -> float | np.ndarray:
        """Empirical quantile/percentile query (linear interpolation)."""
        from .analytics import empirical_percentile

        return empirical_percentile(self._risk_node_values(node), q)

    quantile = percentile
    ppf = percentile

    def probability_of_target(
        self,
        node: str,
        target: Any,
        *,
        inclusive: bool = True,
    ) -> float | np.ndarray:
        """Probability of meeting ``target`` (``P(X >= target)`` by default)."""
        from .analytics import probability_of_target

        return probability_of_target(
            self._risk_node_values(node),
            target,
            inclusive=inclusive,
        )

    target_probability = probability_of_target

    def probability_of_profit(
        self,
        node: str,
        threshold: float = 0.0,
        *,
        inclusive: bool = False,
    ) -> float | np.ndarray:
        """Probability of positive profit, ``P(X > 0)`` by default."""
        from .analytics import probability_of_profit

        return probability_of_profit(
            self._risk_node_values(node),
            threshold,
            inclusive=inclusive,
        )

    positive_profit_probability = probability_of_profit
    probability_of_positive_profit = probability_of_profit

    def risk_metrics(
        self,
        nodes=None,
        *,
        confidence_levels=(0.95,),
        confidence_level=None,
        tail: str = "upper",
        labels=None,
        units=None,
    ):
        """Compute structured VaR/CVaR metrics for one or more nodes."""
        from .analytics import risk_metrics

        return risk_metrics(
            self,
            nodes=nodes,
            confidence_levels=confidence_levels,
            confidence_level=confidence_level,
            tail=tail,
            labels=labels,
            units=units,
        )

    def stoplight(
        self,
        nodes,
        thresholds,
        *,
        tail: str = "upper",
        labels=None,
        units=None,
    ):
        """Build stoplight threshold probability bands for one or more nodes."""
        from .analytics import stoplight_table

        return stoplight_table(
            self,
            nodes,
            thresholds,
            tail=tail,
            labels=labels,
            units=units,
        )

    stoplight_table = stoplight
    stoplight_thresholds = stoplight

    # ------------------------------------------------------------------
    # Backtesting / calibration comparison
    # ------------------------------------------------------------------

    def compare_observed(self, node: str, observed: Any, **kwargs: Any):
        """Compare a simulated output node against observed sample data.

        Returns a :class:`skrisk.calibration.ComparisonResult` with summary and
        quantile comparisons, PIT checks, KS/Anderson-Darling tests, CRPS/log
        score, calibration tables and explicit warnings.
        """
        from .calibration import compare_simulated_observed

        values = self._risk_node_values(node)
        kwargs.setdefault("name", node)
        return compare_simulated_observed(values, observed, **kwargs)

    compare_to_observed = compare_observed
    backtest = compare_observed
    calibration = compare_observed
    validate_observed = compare_observed

    # ------------------------------------------------------------------
    # Visualization API (headless-first Matplotlib figures)
    # ------------------------------------------------------------------

    def plot(
        self,
        node: str | tuple[str, ...] | None = None,
        kind: str = "histogram",
        *,
        output: str | None = None,
        input_node: str | None = None,
        output_node: str | None = None,
        data: Any = None,
        save_path: Any = None,
        config: Any = None,
        theme: Any = None,
        ax: Any = None,
        close: bool = False,
        save_kwargs: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ):
        """Render any supported chart kind and return a Matplotlib Figure.

        Chart kinds: ``histogram``, ``density``, ``cdf``, ``exceedance``/
        ``ccdf``, ``box``, ``violin``, ``pie``, ``bar``, ``scatter`` and
        ``tornado``. No files are written unless ``save_path`` is supplied.
        """
        from .visualization import plot_result

        return plot_result(
            self,
            node,
            kind,
            output=output,
            input_node=input_node,
            output_node=output_node,
            data=data,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )

    def histogram(self, node: str, **kwargs: Any):
        """Return a histogram or aligned discrete/boolean bar chart Figure."""
        from .visualization import plot_histogram

        return plot_histogram(
            self._risk_node_values(node),
            name=node,
            **kwargs,
        )

    def density(self, node: str, **kwargs: Any):
        """Return a density histogram with KDE overlay Figure."""
        from .visualization import plot_density

        return plot_density(
            self._risk_node_values(node),
            name=node,
            **kwargs,
        )

    def plot_cdf(self, node: str, **kwargs: Any):
        """Return an empirical CDF chart Figure for ``node``."""
        from .visualization import plot_cdf

        return plot_cdf(
            self._risk_node_values(node),
            name=node,
            **kwargs,
        )

    def plot_exceedance(
        self,
        node: str,
        threshold: float | None = None,
        *,
        inclusive: bool = False,
        **kwargs: Any,
    ):
        """Return an exceedance/CCDF chart Figure for ``node``."""
        from .visualization import plot_exceedance

        return plot_exceedance(
            self._risk_node_values(node),
            name=node,
            threshold=threshold,
            inclusive=inclusive,
            **kwargs,
        )

    def plot_ccdf(
        self,
        node: str,
        threshold: float | None = None,
        *,
        inclusive: bool = False,
        **kwargs: Any,
    ):
        """Alias for :meth:`plot_exceedance`."""
        return self.plot_exceedance(
            node,
            threshold,
            inclusive=inclusive,
            **kwargs,
        )

    def box(self, node: str | list[str] | tuple[str, ...], **kwargs: Any):
        """Return a box plot Figure for one node or a sequence of nodes."""
        from .visualization import plot_box

        if isinstance(node, str):
            names = [node]
        else:
            names = [str(item) for item in node]
        if not names:
            raise InvalidParameterError("At least one node name is required.")
        series = {name: self._risk_node_values(name) for name in names}
        return plot_box(
            series,
            names=names,
            name=names[0] if len(names) == 1 else None,
            **kwargs,
        )

    def violin(self, node: str | list[str] | tuple[str, ...], **kwargs: Any):
        """Return a violin plot Figure for one node or a sequence of nodes."""
        from .visualization import plot_violin

        if isinstance(node, str):
            names = [node]
        else:
            names = [str(item) for item in node]
        if not names:
            raise InvalidParameterError("At least one node name is required.")
        series = {name: self._risk_node_values(name) for name in names}
        return plot_violin(
            series,
            names=names,
            name=names[0] if len(names) == 1 else None,
            **kwargs,
        )

    def pie(self, node: str, **kwargs: Any):
        """Return a pie chart Figure for discrete/boolean/categorical values."""
        from .visualization import plot_pie

        return plot_pie(
            self._risk_node_values(node),
            name=node,
            **kwargs,
        )

    def bar(self, node: str, **kwargs: Any):
        """Return a bar chart Figure for discrete/boolean/categorical values."""
        from .visualization import plot_bar

        return plot_bar(
            self._risk_node_values(node),
            name=node,
            **kwargs,
        )

    def scatter(self, input_node: str, output_node: str, **kwargs: Any):
        """Return a scatter plot Figure between input and output node samples."""
        from .visualization import plot_scatter

        x_values = self._risk_node_values(input_node)
        y_values = self._risk_node_values(output_node)
        return plot_scatter(
            x_values,
            y_values,
            x_name=input_node,
            y_name=output_node,
            **kwargs,
        )

    def tornado_chart(
        self,
        output: Any = None,
        data: Any = None,
        *,
        sensitivity: Any = None,
        factors: Any = None,
        low_quantile: float = 0.10,
        high_quantile: float = 0.90,
        **kwargs: Any,
    ):
        """Return a tornado chart Figure from sensitivity/tornado data.

        When ``data`` is omitted, ``result.tornado_data(...)`` is used if
        available; otherwise factor low/high quantile swings are derived
        directly from the result node samples. No files are written unless
        ``save_path`` is supplied.
        """
        from .visualization import plot_result

        if output is not None and not isinstance(output, str) and data is None:
            data = output
            output = getattr(data, "output", None)
        if data is None and sensitivity is not None:
            data = sensitivity
        return plot_result(
            self,
            output,
            "tornado",
            data=data,
            factors=factors,
            low_quantile=low_quantile,
            high_quantile=high_quantile,
            **kwargs,
        )

    def chart_spec(self, node: Any = None, kind: str = "histogram", **kwargs: Any):
        """Return a JSON-friendly chart specification without rendering."""
        from .visualization import build_chart_spec

        return build_chart_spec(self, node, kind, **kwargs)

    def render_chart_spec(
        self,
        spec: Mapping[str, Any],
        *,
        save_path: Any = None,
        close: bool = False,
    ):
        """Render a chart specification created by :meth:`chart_spec`."""
        from .visualization import render_chart_spec

        return render_chart_spec(
            self,
            spec,
            save_path=save_path,
            close=close,
        )

    def close_chart(self, figure: Any) -> None:
        """Release axes/artists from a returned figure."""
        from .visualization import close_figure

        close_figure(figure)

    plot_histogram = histogram
    histogram_plot = histogram
    plot_density = density
    density_plot = density
    cdf_plot = plot_cdf
    ecdf_plot = plot_cdf
    plot_ccdf = plot_ccdf
    ccdf_plot = plot_ccdf
    exceedance_plot = plot_exceedance
    plot_box = box
    boxplot = box
    plot_violin = violin
    violinplot = violin
    plot_pie = pie
    pie_chart = pie
    plot_bar = bar
    bar_chart = bar
    plot_scatter = scatter
    scatter_plot = scatter
    plot_tornado = tornado_chart
    tornado_plot = tornado_chart
    plot_spec = chart_spec
    to_chart_spec = chart_spec
    render_spec = render_chart_spec

    def __repr__(self) -> str:
        outputs = ", ".join(self._output_names)
        return (
            f"SimulationResult(nsim={self.nsim!r}, seed={self.seed!r}, "
            f"outputs=[{outputs}])"
        )
