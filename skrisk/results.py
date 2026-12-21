"""Simulation result container."""

from __future__ import annotations

from copy import deepcopy
from types import MappingProxyType
from typing import Any

import numpy as np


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

    def __repr__(self) -> str:
        outputs = ", ".join(self._output_names)
        return (
            f"SimulationResult(nsim={self.nsim!r}, seed={self.seed!r}, "
            f"outputs=[{outputs}])"
        )
