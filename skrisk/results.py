"""Simulation result container."""

from __future__ import annotations

from copy import deepcopy
from types import MappingProxyType
from typing import Any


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

    def __repr__(self) -> str:
        outputs = ", ".join(self._output_names)
        return (
            f"SimulationResult(nsim={self.nsim!r}, seed={self.seed!r}, "
            f"outputs=[{outputs}])"
        )
