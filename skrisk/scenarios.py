"""Named scenario and parameter-sweep comparison for Monte Carlo models.

A :class:`Scenario` is a named, weighted set of overrides applied to an
independent clone of a :class:`skrisk.model.Model`:

- ``inputs``: replacement values for input nodes;
- ``distributions``: partial parameter updates for distribution nodes (or a
  replacement :class:`skrisk.distributions.Distribution`);
- ``settings``: model run settings (``seed``, ``nsim``, ``sampling``).

:func:`run_scenarios` runs all scenarios reproducibly from one model and
returns a :class:`ScenarioComparison` with per-scenario results, weights,
manifests and tabular comparisons (summary, risk, CDF/exceedance, target
probabilities, stoplights, stochastic dominance and weighted aggregates).
Overrides are recorded in each scenario result's metadata and manifest.
"""

from __future__ import annotations

import copy
import json
import math
import numbers
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

from ._frames import DataFrameProxy
from .analytics import (
    _normalize_percentiles,
    _normalize_tail,
    _quantile_label,
    _resolve_confidence_levels,
)
from .distributions import Distribution, distribution_from_dict
from .exceptions import InvalidParameterError, ModelValidationError
from .reproducibility import (
    MANIFEST_FORMAT_VERSION,
    SCENARIO_MANIFEST_KIND,
    manifest_json,
    model_provenance,
    sanitize_manifest_data,
    scenario_result_checksum,
    write_run_manifest,
)
from .rng import validate_seed
from .sampling import Sampler, normalize_sampler

__all__ = [
    "Scenario",
    "ScenarioComparison",
    "ScenarioRun",
    "ScenarioStudy",
    "ScenarioSweepResult",
    "compare_scenarios",
    "run_scenario_sweep",
    "run_scenarios",
    "scenario_sweep",
]

_RESERVED_SCENARIO_KEYS = {
    "name",
    "inputs",
    "distributions",
    "parameters",
    "settings",
    "weight",
    "description",
    "metadata",
}
_ALLOWED_SETTINGS = {"seed", "nsim", "sampling"}
_UNSET = object()


def _json_safe(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return _json_safe(value.tolist())
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex()
    if isinstance(value, np.random.SeedSequence):
        return {
            "entropy": _json_safe(value.entropy),
            "spawn_key": _json_safe(list(value.spawn_key)),
            "pool_size": value.pool_size,
        }
    if isinstance(value, Sampler):
        return value.to_dict()
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _mapping_copy(value: Any, *, name: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise InvalidParameterError(f"{name} must be a mapping.")
    result: dict[str, Any] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip():
            raise InvalidParameterError(f"{name} keys must be non-empty strings.")
        result[key] = copy.deepcopy(item)
    return result


@dataclass(frozen=True)
class Scenario:
    """A named set of deterministic model overrides and optional weight."""

    name: str
    inputs: Mapping[str, Any] = field(default_factory=dict)
    distributions: Mapping[str, Any] = field(default_factory=dict)
    settings: Mapping[str, Any] = field(default_factory=dict)
    weight: float = 1.0
    description: str = ""
    metadata: Mapping[str, Any] = field(default_factory=dict)
    overrides: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidParameterError("Scenario name must be a non-empty string.")
        object.__setattr__(
            self,
            "inputs",
            _mapping_copy(self.inputs, name="inputs"),
        )
        object.__setattr__(
            self,
            "distributions",
            _mapping_copy(self.distributions, name="distributions"),
        )
        object.__setattr__(
            self,
            "settings",
            _mapping_copy(self.settings, name="settings"),
        )
        if isinstance(self.weight, bool) or not isinstance(self.weight, numbers.Real):
            raise InvalidParameterError("Scenario weight must be a real number.")
        weight = float(self.weight)
        if not math.isfinite(weight) or weight < 0.0:
            raise InvalidParameterError(
                "Scenario weight must be finite and non-negative."
            )
        object.__setattr__(self, "weight", weight)
        if not isinstance(self.description, str):
            raise InvalidParameterError("Scenario description must be a string.")
        object.__setattr__(
            self,
            "metadata",
            _mapping_copy(self.metadata, name="metadata"),
        )
        object.__setattr__(
            self,
            "overrides",
            _mapping_copy(self.overrides, name="overrides"),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the scenario to a JSON-friendly mapping."""
        distributions: dict[str, Any] = {}
        for node, override in self.distributions.items():
            if isinstance(override, Distribution):
                distributions[node] = {"distribution": override.to_dict()}
            else:
                distributions[node] = _json_safe(override)
        data = {
            "name": self.name,
            "inputs": _json_safe(self.inputs),
            "distributions": distributions,
            "settings": _json_safe(self.settings),
            "weight": self.weight,
            "description": self.description,
            "metadata": _json_safe(self.metadata),
        }
        if self.overrides:
            data["overrides"] = _json_safe(self.overrides)
        return data

    @classmethod
    def from_dict(
        cls,
        data: Mapping[str, Any],
        *,
        name: str | None = None,
    ) -> Scenario:
        """Construct a scenario from :meth:`to_dict`-style data."""
        if not isinstance(data, Mapping):
            raise InvalidParameterError("Scenario data must be a mapping.")
        allowed = _RESERVED_SCENARIO_KEYS | {"overrides", "model_settings"}
        unknown = set(data) - allowed
        if unknown:
            raise InvalidParameterError(f"Unknown scenario fields: {sorted(unknown)}.")
        scenario_name = name if name is not None else data.get("name")
        if not isinstance(scenario_name, str) or not scenario_name.strip():
            raise InvalidParameterError(
                "Scenario data requires a non-empty string 'name'."
            )
        inputs = data.get("inputs") or {}
        raw_distributions = data.get("distributions")
        if raw_distributions is None:
            raw_distributions = data.get("parameters") or {}
        distributions: dict[str, Any] = {}
        if not isinstance(raw_distributions, Mapping):
            raise InvalidParameterError("Scenario distributions must be a mapping.")
        for node, override in raw_distributions.items():
            if (
                isinstance(override, Mapping)
                and set(override) == {"distribution"}
                and isinstance(override.get("distribution"), Mapping)
            ):
                distributions[str(node)] = distribution_from_dict(
                    override["distribution"]
                )
            else:
                distributions[str(node)] = copy.deepcopy(override)
        settings = data.get("settings")
        if settings is None:
            settings = data.get("model_settings") or {}
        return cls(
            name=scenario_name,
            inputs=inputs,
            distributions=distributions,
            settings=settings,
            weight=data.get("weight", 1.0),
            description=data.get("description", ""),
            metadata=data.get("metadata") or {},
            overrides=data.get("overrides") or {},
        )

    from_mapping = from_dict


def _classify_shorthand_override(
    model: Any,
    key: str,
    value: Any,
    *,
    inputs: dict[str, Any],
    distributions: dict[str, Any],
    settings: dict[str, Any],
    context: str,
) -> None:
    if key in model._nodes:
        spec = model._nodes[key]
        if spec.node_type == "input":
            if key in inputs:
                raise InvalidParameterError(
                    f"{context}: duplicate input override for node {key!r}."
                )
            inputs[key] = value
            return
        if spec.node_type == "distribution":
            if key in distributions:
                raise InvalidParameterError(
                    f"{context}: duplicate distribution override for node {key!r}."
                )
            if not isinstance(value, (Mapping, Distribution)):
                raise InvalidParameterError(
                    f"{context}: distribution override for node {key!r} must be "
                    "a parameter mapping or Distribution."
                )
            distributions[key] = value
            return
        raise InvalidParameterError(
            f"{context}: node {key!r} is a {spec.node_type!r} node; only input "
            "values, distribution parameters or model settings can be overridden."
        )
    if "." in key:
        node_name, parameter = key.split(".", 1)
        if node_name in model._nodes:
            spec = model._nodes[node_name]
            if spec.node_type != "distribution":
                raise InvalidParameterError(
                    f"{context}: node {node_name!r} is not a distribution node."
                )
            if not parameter:
                raise InvalidParameterError(
                    f"{context}: distribution parameter name must not be empty."
                )
            target = distributions.setdefault(node_name, {})
            if not isinstance(target, Mapping):
                raise InvalidParameterError(
                    f"{context}: duplicate distribution override for node {node_name!r}."
                )
            mutable = dict(target)
            if parameter in mutable:
                raise InvalidParameterError(
                    f"{context}: duplicate distribution parameter override "
                    f"{node_name!r}.{parameter!r}."
                )
            mutable[parameter] = value
            distributions[node_name] = mutable
            return
    if key in _ALLOWED_SETTINGS:
        if key in settings:
            raise InvalidParameterError(
                f"{context}: duplicate model setting override for {key!r}."
            )
        settings[key] = value
        return
    raise InvalidParameterError(
        f"{context}: unknown override target {key!r}. Use an input node name, "
        "distribution node name, 'distribution.parameter' or model settings "
        f"{sorted(_ALLOWED_SETTINGS)}."
    )


def _coerce_scenario(
    model: Any,
    spec: Any,
    *,
    default_name: str | None = None,
) -> Scenario:
    if isinstance(spec, Scenario):
        resolved = spec
        if spec.overrides:
            context = f"Scenario {spec.name!r}"
            inputs = copy.deepcopy(dict(spec.inputs))
            distributions = copy.deepcopy(dict(spec.distributions))
            settings = copy.deepcopy(dict(spec.settings))
            for key, value in spec.overrides.items():
                _classify_shorthand_override(
                    model,
                    str(key),
                    value,
                    inputs=inputs,
                    distributions=distributions,
                    settings=settings,
                    context=context,
                )
            resolved = replace(
                spec,
                inputs=inputs,
                distributions=distributions,
                settings=settings,
                overrides={},
            )
        if default_name is not None and default_name != resolved.name:
            return replace(resolved, name=default_name)
        return resolved
    if not isinstance(spec, Mapping):
        raise InvalidParameterError(
            "Each scenario must be a Scenario object or mapping."
        )
    reserved_present = any(
        key in spec
        for key in (_RESERVED_SCENARIO_KEYS | {"overrides", "model_settings"})
    )
    context_name = spec.get("name", default_name)
    context = (
        f"Scenario {context_name!r}"
        if isinstance(context_name, str) and context_name
        else "Scenario"
    )
    if reserved_present:
        scenario_name = spec.get("name", default_name)
        if not isinstance(scenario_name, str) or not scenario_name.strip():
            raise InvalidParameterError(
                "Scenario mappings require a non-empty 'name' string."
            )
        context = f"Scenario {scenario_name!r}"
        inputs = _mapping_copy(spec.get("inputs"), name=f"{context} inputs")
        has_distributions = "distributions" in spec
        has_parameters = "parameters" in spec
        if has_distributions and has_parameters:
            raise InvalidParameterError(
                f"{context}: specify either 'distributions' or 'parameters', not both."
            )
        raw_distributions = (
            spec.get("distributions") if has_distributions else spec.get("parameters")
        )
        distributions = _mapping_copy(
            raw_distributions,
            name=f"{context} distributions",
        )
        if "settings" in spec and "model_settings" in spec:
            raise InvalidParameterError(
                f"{context}: specify either 'settings' or 'model_settings', not both."
            )
        raw_settings = spec.get("settings")
        if raw_settings is None:
            raw_settings = spec.get("model_settings")
        settings = _mapping_copy(raw_settings, name=f"{context} settings")
        weight = spec.get("weight", 1.0)
        description = spec.get("description", "")
        metadata = _mapping_copy(spec.get("metadata"), name=f"{context} metadata")
        raw_overrides = _mapping_copy(
            spec.get("overrides"),
            name=f"{context} overrides",
        )
        for key, value in raw_overrides.items():
            _classify_shorthand_override(
                model,
                str(key),
                value,
                inputs=inputs,
                distributions=distributions,
                settings=settings,
                context=context,
            )
        for key, value in spec.items():
            if key in (_RESERVED_SCENARIO_KEYS | {"overrides", "model_settings"}):
                continue
            _classify_shorthand_override(
                model,
                str(key),
                value,
                inputs=inputs,
                distributions=distributions,
                settings=settings,
                context=context,
            )
        return Scenario(
            name=scenario_name,
            inputs=inputs,
            distributions=distributions,
            settings=settings,
            weight=weight,
            description=description,
            metadata=metadata,
        )
    if default_name is None:
        raise InvalidParameterError(
            "Scenario shorthand mappings require an explicit outer scenario name."
        )
    context = f"Scenario {default_name!r}"
    inputs: dict[str, Any] = {}
    distributions: dict[str, Any] = {}
    settings: dict[str, Any] = {}
    for key, value in spec.items():
        if not isinstance(key, str) or not key:
            raise InvalidParameterError(
                f"{context}: override keys must be non-empty strings."
            )
        _classify_shorthand_override(
            model,
            key,
            value,
            inputs=inputs,
            distributions=distributions,
            settings=settings,
            context=context,
        )
    return Scenario(
        name=default_name,
        inputs=inputs,
        distributions=distributions,
        settings=settings,
    )


def _coerce_scenarios(model: Any, scenarios: Any) -> tuple[Scenario, ...]:
    if isinstance(scenarios, Scenario):
        collected = [_coerce_scenario(model, scenarios)]
    elif isinstance(scenarios, Mapping):
        structured_keys = _RESERVED_SCENARIO_KEYS - {"name"}
        if (
            "name" in scenarios
            and isinstance(scenarios.get("name"), str)
            and (
                len(scenarios) == 1 or any(key in scenarios for key in structured_keys)
            )
        ):
            collected = [_coerce_scenario(model, scenarios)]
        elif (
            scenarios
            and set(scenarios).issubset(structured_keys)
            and any(key in scenarios for key in structured_keys - {"weight"})
        ):
            collected = [_coerce_scenario(model, scenarios, default_name="scenario")]
        elif scenarios and not any(
            isinstance(value, (Mapping, Scenario, tuple, list))
            for value in scenarios.values()
        ):
            collected = [_coerce_scenario(model, scenarios, default_name="scenario")]
        else:
            collected = []
            for name, spec in scenarios.items():
                if not isinstance(name, str) or not name.strip():
                    raise InvalidParameterError(
                        "Scenario names in mappings must be non-empty strings."
                    )
                collected.append(_coerce_scenario(model, spec, default_name=name))
    elif isinstance(scenarios, Sequence) and not isinstance(
        scenarios, (str, bytes, bytearray)
    ):
        collected = []
        for index, item in enumerate(scenarios):
            if isinstance(item, Scenario):
                collected.append(item)
            elif isinstance(item, Mapping) and isinstance(item.get("name"), str):
                collected.append(_coerce_scenario(model, item))
            elif (
                isinstance(item, (tuple, list))
                and len(item) == 2
                and isinstance(item[0], str)
            ):
                collected.append(_coerce_scenario(model, item[1], default_name=item[0]))
            elif isinstance(item, Mapping):
                raise InvalidParameterError(
                    f"Scenario item {index} requires a non-empty 'name' string."
                )
            else:
                raise InvalidParameterError(
                    f"Scenario item {index} must be a Scenario, a named mapping "
                    "or a (name, spec) pair."
                )
    else:
        raise InvalidParameterError(
            "scenarios must be a Scenario, mapping or sequence of scenarios."
        )
    if not collected:
        raise InvalidParameterError("At least one scenario is required.")
    names: list[str] = []
    seen: set[str] = set()
    for scenario in collected:
        if scenario.name in seen:
            raise InvalidParameterError(f"Duplicate scenario name {scenario.name!r}.")
        seen.add(scenario.name)
        names.append(scenario.name)
    return tuple(collected)


def _positive_nsim(value: Any) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, numbers.Integral)
        or int(value) <= 0
    ):
        raise InvalidParameterError("nsim must be a positive integer.")
    return int(value)


def _apply_scenario_to_model(
    model: Any,
    scenario: Scenario,
    *,
    default_seed: Any = None,
    default_nsim: int | None = None,
    default_sampling: Any = None,
) -> Any:
    clone = model.clone()
    context = f"Scenario {scenario.name!r}"
    if default_seed is not None:
        validate_seed(default_seed)
        clone.seed = default_seed
    if default_nsim is not None:
        clone.nsim = _positive_nsim(default_nsim)
    if default_sampling is not None:
        sampler = normalize_sampler(default_sampling)
        clone.sampler = sampler
        clone.sampling = sampler.method

    for name, value in scenario.inputs.items():
        if name not in clone._nodes:
            raise InvalidParameterError(f"{context}: unknown input node {name!r}.")
        spec = clone._nodes[name]
        if spec.node_type != "input":
            raise InvalidParameterError(
                f"{context}: node {name!r} is a {spec.node_type!r} node, not an input."
            )
        spec.value = copy.deepcopy(value)

    for name, override in scenario.distributions.items():
        if name not in clone._nodes:
            raise InvalidParameterError(
                f"{context}: unknown distribution node {name!r}."
            )
        spec = clone._nodes[name]
        if spec.node_type != "distribution":
            raise InvalidParameterError(
                f"{context}: node {name!r} is a {spec.node_type!r} node, not a distribution."
            )
        if isinstance(override, Mapping) and {"type", "parameters"} <= set(override):
            try:
                override = distribution_from_dict(override)
            except InvalidParameterError as exc:
                raise InvalidParameterError(
                    f"{context}: invalid distribution specification for node "
                    f"{name!r}: {exc}"
                ) from exc
        if isinstance(override, Distribution):
            spec.distribution = override
            spec.parameters = {}
        elif isinstance(override, Mapping):
            updates = copy.deepcopy(dict(override))
            if set(updates) == {"parameters"} and isinstance(
                updates["parameters"], Mapping
            ):
                updates = copy.deepcopy(dict(updates["parameters"]))
            if spec.distribution is not None and not isinstance(spec.distribution, str):
                try:
                    spec.distribution = replace(spec.distribution, **updates)
                except (TypeError, ValueError) as exc:
                    raise InvalidParameterError(
                        f"{context}: invalid parameters for distribution node "
                        f"{name!r}: {exc}"
                    ) from exc
            else:
                merged = copy.deepcopy(dict(spec.parameters or {}))
                merged.update(updates)
                spec.parameters = merged
        else:
            raise InvalidParameterError(
                f"{context}: distribution override for node {name!r} must be "
                "a parameter mapping or Distribution."
            )

    for key, value in scenario.settings.items():
        if key not in _ALLOWED_SETTINGS:
            raise InvalidParameterError(
                f"{context}: unknown model setting {key!r}; allowed settings: "
                f"{', '.join(sorted(_ALLOWED_SETTINGS))}."
            )
        if key == "seed":
            try:
                validate_seed(value)
            except InvalidParameterError as exc:
                raise InvalidParameterError(
                    f"{context}: invalid seed override: {exc}"
                ) from exc
            clone.seed = value
        elif key == "nsim":
            clone.nsim = _positive_nsim(value)
        elif key == "sampling":
            try:
                sampler = normalize_sampler(value)
            except InvalidParameterError as exc:
                raise InvalidParameterError(
                    f"{context}: invalid sampling override: {exc}"
                ) from exc
            clone.sampler = sampler
            clone.sampling = sampler.method

    try:
        report = clone.validate()
        report.raise_for_errors()
    except ModelValidationError as exc:
        raise InvalidParameterError(
            f"{context}: invalid model overrides: {exc}"
        ) from exc
    return clone


class ScenarioRun(Mapping[str, Any]):
    """One executed scenario and its underlying :class:`SimulationResult`."""

    def __init__(
        self,
        scenario: Scenario,
        result: Any,
        *,
        weight: float,
        normalized_weight: float,
    ) -> None:
        self.scenario = scenario
        self.name = scenario.name
        self.result = result
        self.weight = float(weight)
        self.normalized_weight = float(normalized_weight)

    @property
    def description(self) -> str:
        return self.scenario.description

    @property
    def output_names(self) -> tuple[str, ...]:
        return tuple(getattr(self.result, "output_names", ()) or ())

    @property
    def outputs(self):
        return self.result.outputs

    @property
    def seed(self) -> Any:
        return getattr(self.result, "seed", None)

    @property
    def nsim(self) -> Any:
        return getattr(self.result, "nsim", None)

    @property
    def sampling_method(self) -> Any:
        return getattr(self.result, "sampling_method", None)

    @property
    def metadata(self) -> Any:
        return getattr(self.result, "metadata", {})

    @property
    def run_config(self) -> Any:
        return getattr(self.result, "run_config", {})

    def run_manifest(self, *, base_directory: Any = None) -> dict[str, Any]:
        return self.result.run_manifest(base_directory=base_directory)

    manifest = run_manifest

    def write_manifest(self, path: Any, *, indent: int | None = 2):
        return self.result.write_manifest(path, indent=indent)

    def __getitem__(self, key: str) -> Any:
        return self.result[key]

    def __iter__(self):
        return iter(self.result)

    def __len__(self) -> int:
        return len(self.result)

    def __contains__(self, key: object) -> bool:
        return key in self.result

    def keys(self):
        return self.result.keys()

    def items(self):
        return self.result.items()

    def values(self):
        return self.result.values

    def get(self, key: str, default: Any = None) -> Any:
        return self.result.get(key, default)

    @property
    def provenance(self) -> Any:
        return self.result.provenance

    @property
    def node_metadata(self) -> Any:
        return self.result.node_metadata

    @property
    def correlation_diagnostics(self) -> Any:
        return self.result.correlation_diagnostics

    @property
    def sampling_config(self) -> Any:
        return self.result.sampling_config

    @property
    def model_hash(self) -> Any:
        return self.result.model_hash

    @property
    def result_checksum(self) -> Any:
        return self.result.result_checksum

    @property
    def result_checksums(self) -> Any:
        return self.result.result_checksums

    @property
    def replay_verification(self) -> Any:
        return self.result.replay_verification

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "scenario": self.scenario.to_dict(),
            "weight": self.weight,
            "normalized_weight": self.normalized_weight,
            "seed": _json_safe(self.seed),
            "nsim": self.nsim,
            "sampling_method": self.sampling_method,
        }

    def __repr__(self) -> str:
        return (
            f"ScenarioRun(name={self.name!r}, weight={self.weight!r}, "
            f"nsim={self.nsim!r})"
        )


def _numeric_values(result: Any, node: str) -> tuple[np.ndarray, str]:
    if node not in result:
        raise KeyError(f"Unknown node {node!r}.")
    raw = result[node]
    try:
        array = np.asarray(raw)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"Node {node!r} cannot be interpreted as numeric values: {exc}"
        ) from exc
    if array.ndim == 0:
        array = array.reshape(1)
    elif array.ndim != 1:
        array = array.reshape(-1)
    from .analytics import _infer_kind

    kind = _infer_kind(array)
    if kind in {"categorical", "object"}:
        raise InvalidParameterError(
            f"Comparison metric requires numeric or boolean node {node!r}; "
            f"got {kind} values."
        )
    if kind == "boolean":
        return array.astype(float), "boolean"
    try:
        numeric = array.astype(float)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"Comparison metric requires numeric node {node!r}: {exc}"
        ) from exc
    finite = np.isfinite(numeric)
    if not np.any(finite):
        raise InvalidParameterError(
            f"Node {node!r} contains no finite numeric observations."
        )
    return numeric[finite], kind


def _resolve_nodes_from_available(
    available: Sequence[str],
    nodes: Any,
    *,
    default: tuple[str, ...],
) -> tuple[str, ...]:
    if nodes is None:
        selected = default
    elif isinstance(nodes, str):
        selected = (nodes,)
    elif isinstance(nodes, Sequence) and not isinstance(nodes, (bytes, bytearray)):
        selected = tuple(str(item) for item in nodes)
    else:
        raise InvalidParameterError(
            "nodes must be a node name, a sequence of node names or None."
        )
    if not selected:
        raise InvalidParameterError("At least one node is required.")
    result: list[str] = []
    for name in selected:
        if name not in available:
            raise KeyError(
                f"Unknown node {name!r}; available nodes: {', '.join(available)}."
            )
        if name not in result:
            result.append(name)
    return tuple(result)


def _resolve_scenarios_from_model(
    model: Any,
    nodes: str | Sequence[str] | None,
) -> tuple[str, ...]:
    if nodes is None:
        outputs = tuple(getattr(model, "output_names", ()) or ())
        return outputs if outputs else tuple(model.node_names)
    return _resolve_nodes_from_available(
        tuple(model.node_names),
        nodes,
        default=tuple(getattr(model, "output_names", ()) or ())
        or tuple(model.node_names),
    )


def _weighted_quantile(
    values: np.ndarray,
    weights: np.ndarray,
    q: float,
) -> float:
    if values.size == 0:
        raise InvalidParameterError("No positive-weight observations available.")
    order = np.argsort(values, kind="mergesort")
    ordered_values = values[order]
    ordered_weights = weights[order]
    total = float(np.sum(ordered_weights))
    if total <= 0.0:
        raise InvalidParameterError("Observation weights must sum to a positive value.")
    cumulative = np.cumsum(ordered_weights) / total
    index = int(np.searchsorted(cumulative, float(q), side="left"))
    index = min(max(index, 0), ordered_values.size - 1)
    return float(ordered_values[index])


class ScenarioComparison(DataFrameProxy, Mapping[str, ScenarioRun]):
    """Results, weights, manifests and comparison tables for scenarios."""

    def __init__(
        self,
        *,
        runs: Mapping[str, ScenarioRun],
        output_names: Sequence[str],
        config: Mapping[str, Any] | None = None,
        warnings: Sequence[str] = (),
        model_metadata: Mapping[str, Any] | None = None,
        model_provenance: Mapping[str, Any] | None = None,
    ) -> None:
        self._runs = dict(runs)
        self._scenario_names = tuple(self._runs)
        self._output_names = tuple(output_names)
        self.config = copy.deepcopy(dict(config or {}))
        self.warnings = tuple(str(item) for item in warnings)
        self.metadata = copy.deepcopy(dict(model_metadata or {}))
        self.model_provenance = copy.deepcopy(dict(model_provenance or {}))

    @property
    def scenario_names(self) -> tuple[str, ...]:
        return self._scenario_names

    @property
    def scenarios(self) -> dict[str, Scenario]:
        return {name: run.scenario for name, run in self._runs.items()}

    @property
    def scenario_specs(self) -> dict[str, Scenario]:
        return self.scenarios

    @property
    def runs(self) -> dict[str, ScenarioRun]:
        return dict(self._runs)

    @property
    def results(self) -> dict[str, Any]:
        return {name: run.result for name, run in self._runs.items()}

    @property
    def output_names(self) -> tuple[str, ...]:
        return self._output_names

    @property
    def outputs(self) -> tuple[str, ...]:
        return self._output_names

    @property
    def weights(self) -> dict[str, float]:
        return {name: run.weight for name, run in self._runs.items()}

    @property
    def normalized_weights(self) -> dict[str, float]:
        return {name: run.normalized_weight for name, run in self._runs.items()}

    def __getitem__(self, key: str | int) -> ScenarioRun:
        if isinstance(key, int) and not isinstance(key, bool):
            return self._runs[self._scenario_names[key]]
        return self._runs[key]

    def __iter__(self):
        return iter(self._scenario_names)

    def __len__(self) -> int:
        return len(self._scenario_names)

    def _available_nodes(self) -> tuple[str, ...]:
        if not self._runs:
            return self._output_names
        first = next(iter(self._runs.values())).result
        return tuple(first.keys())

    def _select_nodes(self, nodes: Any) -> tuple[str, ...]:
        return _resolve_nodes_from_available(
            self._available_nodes(),
            nodes,
            default=self._output_names,
        )

    def _combine_weighted_samples(self, node: str) -> tuple[np.ndarray, np.ndarray]:
        values_parts: list[np.ndarray] = []
        weight_parts: list[np.ndarray] = []
        for run in self._runs.values():
            if run.normalized_weight <= 0.0:
                continue
            values, _ = _numeric_values(run.result, node)
            weight = np.full(
                values.size,
                run.normalized_weight / values.size,
                dtype=float,
            )
            values_parts.append(values)
            weight_parts.append(weight)
        if not values_parts:
            raise InvalidParameterError(
                f"Node {node!r} has no observations in positive-weight scenarios."
            )
        values = np.concatenate(values_parts)
        weights = np.concatenate(weight_parts)
        total = float(np.sum(weights))
        if total <= 0.0:
            raise InvalidParameterError(
                f"Node {node!r} has zero total weight across scenarios."
            )
        weights /= total
        return values, weights

    def weighted_mean(self, node: str) -> float:
        """Weighted scenario-mixture mean of ``node``."""
        values, weights = self._combine_weighted_samples(node)
        return float(np.sum(values * weights))

    def weighted_quantile(self, node: str, q: float) -> float:
        """Weighted scenario-mixture empirical quantile of ``node``."""
        if isinstance(q, bool) or not isinstance(q, numbers.Real):
            raise InvalidParameterError("q must be a real number in [0, 1].")
        quantile = float(q)
        if not math.isfinite(quantile) or not 0.0 <= quantile <= 1.0:
            raise InvalidParameterError("q must be in [0, 1].")
        values, weights = self._combine_weighted_samples(node)
        return _weighted_quantile(values, weights, quantile)

    quantile = weighted_quantile

    def weighted_cdf(self, node: str, x: Any) -> float | np.ndarray:
        """Weighted scenario-mixture empirical CDF ``P(X <= x)``."""
        values, weights = self._combine_weighted_samples(node)
        points = np.asarray(x, dtype=float)
        cdf = np.asarray(
            [float(np.sum(weights[values <= point])) for point in points.reshape(-1)],
            dtype=float,
        ).reshape(points.shape)
        if points.ndim == 0:
            return float(cdf)
        return cdf

    def weighted_probability_of_target(
        self,
        node: str,
        target: Any,
        *,
        inclusive: bool = True,
    ) -> float | np.ndarray:
        """Weighted scenario-mixture probability of meeting ``target``."""
        values, weights = self._combine_weighted_samples(node)
        targets = np.asarray(target, dtype=float)
        if np.any(~np.isfinite(targets)):
            raise InvalidParameterError("target must be finite numeric value(s).")
        probabilities = []
        for item in targets.reshape(-1):
            mask = values >= item if inclusive else values > item
            probabilities.append(float(np.sum(weights[mask])))
        array = np.asarray(probabilities, dtype=float).reshape(targets.shape)
        if targets.ndim == 0:
            return float(array)
        return array

    def summary_table(
        self,
        nodes: str | Sequence[str] | None = None,
        *,
        percentiles: Sequence[float] | float | None = None,
        confidence_level: float | None = None,
        method: str | None = None,
        n_batches: int | None = None,
        n_bootstrap: int | None = None,
        seed: Any = _UNSET,
        convergence_tolerance: float | None = None,
    ) -> pd.DataFrame:
        """Side-by-side summary statistics for each scenario and output."""
        selected = self._select_nodes(nodes)
        configured_percentiles = (
            percentiles if percentiles is not None else self.config.get("percentiles")
        )
        effective_confidence = (
            confidence_level
            if confidence_level is not None
            else self.config.get("summary_confidence_level", 0.95)
        )
        effective_method = (
            method
            if method is not None
            else self.config.get("summary_method", "batch_means")
        )
        effective_batches = (
            n_batches if n_batches is not None else self.config.get("summary_n_batches")
        )
        effective_bootstrap = (
            n_bootstrap
            if n_bootstrap is not None
            else self.config.get("summary_n_bootstrap", 500)
        )
        if seed is _UNSET:
            effective_seed = self.config.get("summary_seed")
        else:
            effective_seed = seed
        effective_tolerance = (
            convergence_tolerance
            if convergence_tolerance is not None
            else self.config.get("summary_convergence_tolerance", 0.10)
        )
        rows: list[dict[str, Any]] = []
        for run in self._runs.values():
            summary = run.result.summary(
                nodes=selected,
                percentiles=configured_percentiles,
                confidence_level=effective_confidence,
                method=effective_method,
                n_batches=effective_batches,
                n_bootstrap=effective_bootstrap,
                seed=effective_seed,
                convergence_tolerance=effective_tolerance,
            )
            labels = sorted(
                {label for name in selected for label in summary[name].quantiles_labels}
            )
            for node in selected:
                row = summary[node].row(labels)
                rows.append(
                    {
                        "scenario": run.name,
                        "scenario_description": run.description,
                        "weight": run.weight,
                        "normalized_weight": run.normalized_weight,
                        **row,
                    }
                )
        if not rows:
            return pd.DataFrame(
                columns=["scenario", "node", "weight", "normalized_weight"]
            )
        frame = pd.DataFrame(rows)
        return frame.set_index(["scenario", "node"], drop=False)

    summaries_table = summary_table
    summary_comparison = summary_table
    summary = summary_table

    def risk_table(
        self,
        nodes: str | Sequence[str] | None = None,
        *,
        confidence_levels: Sequence[float] | float | None = None,
        confidence_level: float | None = None,
        tail: str | None = None,
        labels: Mapping[str, str] | None = None,
        units: Mapping[str, str] | None = None,
    ) -> pd.DataFrame:
        """Side-by-side VaR/CVaR risk metrics for each scenario and output."""
        selected = self._select_nodes(nodes)
        levels = (
            confidence_level
            if confidence_level is not None
            else (
                confidence_levels
                if confidence_levels is not None
                else self.config.get("confidence_levels", (0.95,))
            )
        )
        effective_tail = tail if tail is not None else self.config.get("tail", "upper")
        effective_labels = labels if labels is not None else self.config.get("labels")
        effective_units = units if units is not None else self.config.get("units")
        rows: list[dict[str, Any]] = []
        for run in self._runs.values():
            metrics = run.result.risk_metrics(
                nodes=selected,
                confidence_levels=levels,
                tail=effective_tail,
                labels=effective_labels,
                units=effective_units,
            )
            for node in selected:
                row = metrics[node].to_dict()
                rows.append(
                    {
                        "scenario": run.name,
                        "weight": run.weight,
                        "normalized_weight": run.normalized_weight,
                        **row,
                    }
                )
        if not rows:
            return pd.DataFrame(
                columns=["scenario", "node", "weight", "normalized_weight"]
            )
        frame = pd.DataFrame(rows)
        return frame.set_index(["scenario", "node"], drop=False)

    risk_comparison = risk_table
    risk = risk_table

    @staticmethod
    def _normalize_targets(
        targets: Any,
        selected: tuple[str, ...],
    ) -> dict[str, tuple[Any, ...]]:
        if isinstance(targets, Mapping):
            result: dict[str, tuple[Any, ...]] = {}
            for node in selected:
                if node not in targets:
                    raise InvalidParameterError(
                        f"targets mapping is missing a target for node {node!r}."
                    )
                raw = targets[node]
                if isinstance(raw, Sequence) and not isinstance(
                    raw, (str, bytes, bytearray)
                ):
                    values = tuple(raw)
                else:
                    values = (raw,)
                if not values:
                    raise InvalidParameterError(
                        f"targets for node {node!r} must not be empty."
                    )
                result[node] = values
            return result
        if isinstance(targets, Sequence) and not isinstance(
            targets, (str, bytes, bytearray)
        ):
            raw_values = tuple(targets)
            if not raw_values:
                raise InvalidParameterError("targets must not be empty.")
            return {node: raw_values for node in selected}
        if isinstance(targets, (str, bytes, bytearray)):
            raise InvalidParameterError(
                "targets must be numeric value(s) or a mapping."
            )
        return {node: (targets,) for node in selected}

    def target_probability_table(
        self,
        targets: Any = None,
        nodes: str | Sequence[str] | None = None,
        *,
        inclusive: bool = True,
    ) -> pd.DataFrame:
        """Probability of meeting target values for each scenario and output."""
        selected = self._select_nodes(nodes)
        effective_targets = (
            targets if targets is not None else self.config.get("targets")
        )
        if effective_targets is None:
            raise InvalidParameterError(
                "targets are required for probability comparison."
            )
        target_map = self._normalize_targets(effective_targets, selected)
        rows: list[dict[str, Any]] = []
        for run in self._runs.values():
            for node in selected:
                for target in target_map[node]:
                    probability = run.result.probability_of_target(
                        node,
                        target,
                        inclusive=inclusive,
                    )
                    rows.append(
                        {
                            "scenario": run.name,
                            "weight": run.weight,
                            "normalized_weight": run.normalized_weight,
                            "node": node,
                            "target": _json_safe(target),
                            "inclusive": bool(inclusive),
                            "probability": float(probability),
                        }
                    )
        if not rows:
            return pd.DataFrame(
                columns=[
                    "scenario",
                    "weight",
                    "normalized_weight",
                    "node",
                    "target",
                    "inclusive",
                    "probability",
                ]
            )
        return pd.DataFrame(rows)

    target_probabilities = target_probability_table
    target_probability = target_probability_table
    probability_of_target_table = target_probability_table

    def weighted_target_probability_table(
        self,
        targets: Any = None,
        nodes: str | Sequence[str] | None = None,
        *,
        inclusive: bool = True,
    ) -> pd.DataFrame:
        """Weighted scenario-mixture target probabilities for each output."""
        selected = self._select_nodes(nodes)
        effective_targets = (
            targets if targets is not None else self.config.get("targets")
        )
        if effective_targets is None:
            raise InvalidParameterError(
                "targets are required for probability comparison."
            )
        target_map = self._normalize_targets(effective_targets, selected)
        rows = []
        for node in selected:
            for target in target_map[node]:
                probability = self.weighted_probability_of_target(
                    node,
                    target,
                    inclusive=inclusive,
                )
                rows.append(
                    {
                        "node": node,
                        "target": _json_safe(target),
                        "inclusive": bool(inclusive),
                        "probability": float(probability),
                    }
                )
        return pd.DataFrame(
            rows,
            columns=["node", "target", "inclusive", "probability"],
        )

    def _node_grid(
        self,
        node: str,
        grid: Any,
        points: int,
    ) -> np.ndarray:
        if grid is None:
            if (
                isinstance(points, bool)
                or not isinstance(points, numbers.Integral)
                or int(points) < 2
            ):
                raise InvalidParameterError("points must be an integer >= 2.")
            pooled = [
                _numeric_values(run.result, node)[0] for run in self._runs.values()
            ]
            combined = np.concatenate(pooled) if pooled else np.array([], dtype=float)
            if combined.size == 0:
                raise InvalidParameterError(
                    f"Node {node!r} has no finite observations for CDF grid."
                )
            low = float(np.min(combined))
            high = float(np.max(combined))
            if low == high:
                return np.array([low], dtype=float)
            return np.linspace(low, high, int(points))
        if isinstance(grid, Mapping):
            if node not in grid:
                raise InvalidParameterError(
                    f"grid mapping is missing values for node {node!r}."
                )
            raw_grid = grid[node]
        else:
            raw_grid = grid
        try:
            values = np.asarray(raw_grid, dtype=float)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"grid for node {node!r} must be numeric: {exc}"
            ) from exc
        if values.ndim == 0:
            values = values.reshape(1)
        elif values.ndim != 1:
            values = values.reshape(-1)
        if values.size == 0 or not np.all(np.isfinite(values)):
            raise InvalidParameterError(
                f"grid for node {node!r} must contain finite values."
            )
        return values

    def cdf_table(
        self,
        nodes: str | Sequence[str] | None = None,
        *,
        grid: Any = None,
        points: int = 100,
    ) -> pd.DataFrame:
        """CDF/exceedance comparison curves on a common grid per output."""
        selected = self._select_nodes(nodes)
        rows: list[dict[str, Any]] = []
        for node in selected:
            node_grid = self._node_grid(node, grid, points)
            for run in self._runs.values():
                cdf = np.asarray(run.result.cdf(node, node_grid), dtype=float)
                if cdf.ndim == 0:
                    cdf = np.full(node_grid.shape, float(cdf))
                else:
                    cdf = cdf.reshape(node_grid.shape)
                for x_value, cdf_value in zip(node_grid, cdf, strict=True):
                    rows.append(
                        {
                            "scenario": run.name,
                            "weight": run.weight,
                            "normalized_weight": run.normalized_weight,
                            "node": node,
                            "x": float(x_value),
                            "value": float(x_value),
                            "cdf": float(cdf_value),
                            "exceedance": float(1.0 - cdf_value),
                        }
                    )
        columns = [
            "scenario",
            "weight",
            "normalized_weight",
            "node",
            "x",
            "value",
            "cdf",
            "exceedance",
        ]
        return pd.DataFrame(rows, columns=columns)

    cdf_comparison = cdf_table
    cdf = cdf_table

    def exceedance_table(
        self,
        nodes: str | Sequence[str] | None = None,
        *,
        grid: Any = None,
        points: int = 100,
    ) -> pd.DataFrame:
        """Exceedance/CCDF comparison curves on a common grid per output."""
        frame = self.cdf_table(nodes, grid=grid, points=points)
        return frame[
            [
                "scenario",
                "weight",
                "normalized_weight",
                "node",
                "x",
                "value",
                "exceedance",
            ]
        ]

    exceedance_comparison = exceedance_table
    ccdf_table = exceedance_table
    exceedance = exceedance_table
    ccdf = exceedance_table

    def dominance_table(
        self,
        node: str,
        *,
        higher_is_better: bool = True,
        tolerance: float = 1e-12,
    ) -> pd.DataFrame:
        """Pairwise first- and second-order stochastic dominance evidence.

        Dominance is evaluated for higher outcome values by default. For each
        pair the comparison uses the empirical CDF on the pooled support:
        first-order dominance requires ``F_a(x) <= F_b(x)`` everywhere and
        second-order dominance requires the integrated CDF difference to be
        non-positive everywhere.
        """
        if node not in self._available_nodes():
            raise KeyError(f"Unknown node {node!r}.")
        if isinstance(tolerance, bool) or not isinstance(tolerance, numbers.Real):
            raise InvalidParameterError("tolerance must be a non-negative number.")
        tol = float(tolerance)
        if not math.isfinite(tol) or tol < 0.0:
            raise InvalidParameterError("tolerance must be a non-negative number.")
        columns = [
            "scenario_a",
            "scenario_b",
            "weight_a",
            "weight_b",
            "mean_a",
            "mean_b",
            "mean_difference",
            "first_order_a_dominates_b",
            "first_order_b_dominates_a",
            "second_order_a_dominates_b",
            "second_order_b_dominates_a",
            "max_abs_cdf_gap",
            "max_abs_integrated_gap",
            "higher_is_better",
        ]
        names = list(self._scenario_names)
        rows: list[dict[str, Any]] = []
        for left_index in range(len(names)):
            for right_index in range(left_index + 1, len(names)):
                name_a = names[left_index]
                name_b = names[right_index]
                run_a = self._runs[name_a]
                run_b = self._runs[name_b]
                values_a, _ = _numeric_values(run_a.result, node)
                values_b, _ = _numeric_values(run_b.result, node)
                mean_a = float(np.mean(values_a))
                mean_b = float(np.mean(values_b))
                eval_a = values_a if higher_is_better else -values_a
                eval_b = values_b if higher_is_better else -values_b
                sorted_a = np.sort(eval_a)
                sorted_b = np.sort(eval_b)
                support = np.unique(np.concatenate([eval_a, eval_b]))
                if support.size == 0:
                    continue
                cdf_a = np.searchsorted(sorted_a, support, side="right") / sorted_a.size
                cdf_b = np.searchsorted(sorted_b, support, side="right") / sorted_b.size
                first_a = bool(np.all(cdf_a <= cdf_b + tol))
                first_b = bool(np.all(cdf_b <= cdf_a + tol))
                diff = cdf_a - cdf_b
                if support.size == 1:
                    integrated = np.array([0.0])
                else:
                    integrated = np.concatenate(
                        (
                            [0.0],
                            np.cumsum(0.5 * (diff[:-1] + diff[1:]) * np.diff(support)),
                        )
                    )
                second_a = bool(np.all(integrated <= tol))
                second_b = bool(np.all(-integrated <= tol))
                rows.append(
                    {
                        "scenario_a": name_a,
                        "scenario_b": name_b,
                        "weight_a": run_a.weight,
                        "weight_b": run_b.weight,
                        "mean_a": mean_a,
                        "mean_b": mean_b,
                        "mean_difference": mean_a - mean_b,
                        "first_order_a_dominates_b": first_a,
                        "first_order_b_dominates_a": first_b,
                        "second_order_a_dominates_b": second_a,
                        "second_order_b_dominates_a": second_b,
                        "max_abs_cdf_gap": float(np.max(np.abs(diff))),
                        "max_abs_integrated_gap": float(np.max(np.abs(integrated))),
                        "higher_is_better": bool(higher_is_better),
                    }
                )
        return pd.DataFrame(rows, columns=columns)

    stochastic_dominance_table = dominance_table
    stochastic_dominance = dominance_table
    dominance = dominance_table

    def stoplight_table(
        self,
        nodes: str | Sequence[str] | None = None,
        thresholds: Any = None,
        *,
        tail: str | None = None,
        labels: Any = None,
        units: Mapping[str, str] | None = None,
    ) -> pd.DataFrame:
        """Side-by-side stoplight threshold probabilities per scenario."""
        selected = self._select_nodes(nodes)
        effective_thresholds = (
            thresholds
            if thresholds is not None
            else self.config.get("stoplight_thresholds")
        )
        if effective_thresholds is None:
            raise InvalidParameterError(
                "stoplight thresholds are required (or configure them with run_scenarios)."
            )
        effective_tail = (
            tail
            if tail is not None
            else self.config.get("stoplight_tail", self.config.get("tail", "upper"))
        )
        effective_labels = (
            labels if labels is not None else self.config.get("stoplight_labels")
        )
        if effective_labels is None:
            effective_labels = self.config.get("labels")
        effective_units = units if units is not None else self.config.get("units")
        rows: list[dict[str, Any]] = []
        for run in self._runs.values():
            if isinstance(effective_thresholds, Mapping):
                for node in selected:
                    if node not in effective_thresholds:
                        raise InvalidParameterError(
                            f"stoplight thresholds mapping is missing node {node!r}."
                        )
                    result = run.result.stoplight(
                        node,
                        effective_thresholds[node],
                        tail=effective_tail,
                        labels=effective_labels,
                        units=effective_units,
                    )
                    for record in result.to_records():
                        rows.append(
                            {
                                "scenario": run.name,
                                "weight": run.weight,
                                "normalized_weight": run.normalized_weight,
                                **record,
                            }
                        )
            else:
                result = run.result.stoplight(
                    list(selected),
                    effective_thresholds,
                    tail=effective_tail,
                    labels=effective_labels,
                    units=effective_units,
                )
                for record in result.to_records():
                    rows.append(
                        {
                            "scenario": run.name,
                            "weight": run.weight,
                            "normalized_weight": run.normalized_weight,
                            **record,
                        }
                    )
        return pd.DataFrame(rows)

    stoplight_view = stoplight_table
    stoplight = stoplight_table
    stoplight_comparison = stoplight_table

    def weighted_summary_table(
        self,
        nodes: str | Sequence[str] | None = None,
        *,
        percentiles: Sequence[float] | float | None = None,
    ) -> pd.DataFrame:
        """Weighted mixture summary statistics across positive-weight scenarios."""
        selected = self._select_nodes(nodes)
        configured = (
            percentiles if percentiles is not None else self.config.get("percentiles")
        )
        normalized = _normalize_percentiles(configured)
        rows: list[dict[str, Any]] = []
        for node in selected:
            values, weights = self._combine_weighted_samples(node)
            mean = float(np.sum(values * weights))
            variance = float(np.sum(weights * (values - mean) ** 2))
            row: dict[str, Any] = {
                "node": node,
                "mean": mean,
                "std": math.sqrt(max(0.0, variance)),
                "min": float(np.min(values)),
                "max": float(np.max(values)),
                "median": _weighted_quantile(values, weights, 0.5),
                "valid_count": int(values.size),
            }
            for quantile in normalized:
                label = _quantile_label(quantile)
                row[label] = _weighted_quantile(values, weights, quantile)
            rows.append(row)
        if not rows:
            columns = ["node", "mean", "std", "min", "max", "median", "valid_count"]
            return pd.DataFrame(columns=columns)
        frame = pd.DataFrame(rows)
        return frame.set_index("node", drop=False)

    weighted_summary = weighted_summary_table

    def plot_cdf(
        self,
        node: str,
        *,
        ax: Any = None,
        save_path: Any = None,
        config: Any = None,
        theme: Any = None,
        close: bool = False,
        save_kwargs: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Figure:
        """Plot overlaid empirical CDF curves for each scenario."""
        from .visualization import (
            _add_legend,
            _apply_titles,
            _consume_save_alias,
            _finalize_figure,
            _new_figure_and_axes,
            _resolve_config,
        )

        if node not in self._available_nodes():
            raise KeyError(f"Unknown node {node!r}.")
        options = dict(kwargs)
        save_path = _consume_save_alias(save_path, options)
        resolved = _resolve_config(config, theme, node, options)
        figure, axes = _new_figure_and_axes(resolved, ax)
        line_width = resolved.line_width or resolved.theme.line_width
        for index, run in enumerate(self._runs.values()):
            values, _ = _numeric_values(run.result, node)
            unique, counts = np.unique(values, return_counts=True)
            cdf = np.cumsum(counts) / counts.sum()
            step_options = {
                "where": "post",
                "color": resolved.theme.color(index),
                "linewidth": line_width,
                "label": run.name,
            }
            step_options.update(options)
            axes.step(unique, cdf, **step_options)
        axes.set_ylim(0.0, 1.05)
        _apply_titles(
            axes,
            resolved,
            default_title=f"CDF comparison: {node}",
            default_xlabel=node,
            default_ylabel="Cumulative probability",
        )
        _add_legend(axes, resolved)
        return _finalize_figure(
            figure,
            save_path=save_path,
            save_kwargs=save_kwargs,
            close=close,
        )

    def plot_exceedance(
        self,
        node: str,
        *,
        threshold: float | None = None,
        ax: Any = None,
        save_path: Any = None,
        config: Any = None,
        theme: Any = None,
        close: bool = False,
        save_kwargs: Mapping[str, Any] | None = None,
        **kwargs: Any,
    ) -> Figure:
        """Plot overlaid empirical exceedance/CCDF curves for each scenario."""
        from .visualization import (
            _add_legend,
            _apply_titles,
            _consume_save_alias,
            _finalize_figure,
            _new_figure_and_axes,
            _resolve_config,
        )

        if node not in self._available_nodes():
            raise KeyError(f"Unknown node {node!r}.")
        options = dict(kwargs)
        save_path = _consume_save_alias(save_path, options)
        resolved = _resolve_config(config, theme, node, options)
        figure, axes = _new_figure_and_axes(resolved, ax)
        line_width = resolved.line_width or resolved.theme.line_width
        for index, run in enumerate(self._runs.values()):
            values, _ = _numeric_values(run.result, node)
            unique, counts = np.unique(values, return_counts=True)
            cumulative = np.cumsum(counts)
            survival = (counts.sum() - cumulative) / counts.sum()
            step_options = {
                "where": "post",
                "color": resolved.theme.color(index),
                "linewidth": line_width,
                "label": run.name,
            }
            step_options.update(options)
            axes.step(unique, survival, **step_options)
        if threshold is not None:
            if isinstance(threshold, bool) or not isinstance(threshold, numbers.Real):
                raise InvalidParameterError("threshold must be a finite real number.")
            threshold_value = float(threshold)
            if not math.isfinite(threshold_value):
                raise InvalidParameterError("threshold must be a finite real number.")
            axes.axvline(
                threshold_value,
                color=resolved.theme.color(len(self._runs)),
                linestyle="--",
                linewidth=1.2,
                label=f"Threshold {threshold_value:.4g}",
            )
        axes.set_ylim(0.0, 1.05)
        _apply_titles(
            axes,
            resolved,
            default_title=f"Exceedance comparison: {node}",
            default_xlabel=node,
            default_ylabel="Exceedance probability",
        )
        _add_legend(axes, resolved)
        return _finalize_figure(
            figure,
            save_path=save_path,
            save_kwargs=save_kwargs,
            close=close,
        )

    plot_ccdf = plot_exceedance

    def to_dataframe(
        self, nodes: str | Sequence[str] | None = None, **kwargs: Any
    ) -> pd.DataFrame:
        """Alias for :meth:`summary_table`."""
        return self.summary_table(nodes, **kwargs)

    def to_df(
        self, nodes: str | Sequence[str] | None = None, **kwargs: Any
    ) -> pd.DataFrame:
        return self.to_dataframe(nodes, **kwargs)

    def to_frame(
        self, nodes: str | Sequence[str] | None = None, **kwargs: Any
    ) -> pd.DataFrame:
        return self.to_dataframe(nodes, **kwargs)

    @property
    def dataframe(self) -> pd.DataFrame:
        return self.summary_table()

    table = dataframe

    def to_manifest(self, *, base_directory: Any = None) -> dict[str, Any]:
        """Return a JSON-friendly manifest of all scenarios and their runs."""
        runs = {
            name: self._runs[name].run_manifest(base_directory=base_directory)
            for name in self._scenario_names
        }
        checksums = scenario_result_checksum(runs)
        manifest: dict[str, Any] = {
            "manifest_version": MANIFEST_FORMAT_VERSION,
            "kind": SCENARIO_MANIFEST_KIND,
            "scenario_names": list(self._scenario_names),
            "scenarios": [
                sanitize_manifest_data(self._runs[name].scenario.to_dict())
                for name in self._scenario_names
            ],
            "weights": _json_safe(self.weights),
            "normalized_weights": _json_safe(self.normalized_weights),
            "outputs": list(self._output_names),
            "config": sanitize_manifest_data(_json_safe(self.config)),
            "metadata": sanitize_manifest_data(_json_safe(self.metadata)),
            "warnings": sanitize_manifest_data(list(self.warnings)),
            "runs": runs,
            "result": {"checksums": checksums},
            "result_checksum": checksums["overall"],
        }
        if self.model_provenance:
            manifest["model"] = copy.deepcopy(self.model_provenance)
            manifest["model_hash"] = self.model_provenance.get("hash")
            manifest["model_format_version"] = self.model_provenance.get(
                "format_version"
            )
            manifest["schema_version"] = self.model_provenance.get("schema_version")
        if runs:
            first = next(iter(runs.values()))
            if "environment" in first:
                manifest["environment"] = copy.deepcopy(first["environment"])
            starts = [
                run["timestamps"]["started_at"]
                for run in runs.values()
                if isinstance(run.get("timestamps"), Mapping)
                and run["timestamps"].get("started_at")
            ]
            ends = [
                run["timestamps"]["completed_at"]
                for run in runs.values()
                if isinstance(run.get("timestamps"), Mapping)
                and run["timestamps"].get("completed_at")
            ]
            created = [
                run.get("created_at") for run in runs.values() if run.get("created_at")
            ]
            durations = [
                run["timestamps"].get("duration_seconds")
                for run in runs.values()
                if isinstance(run.get("timestamps"), Mapping)
                and run["timestamps"].get("duration_seconds") is not None
            ]
            manifest["timestamps"] = {
                "started_at": min(starts) if starts else None,
                "completed_at": max(ends) if ends else None,
                "duration_seconds": sum(durations) if durations else None,
                "manifest_created_at": max(created) if created else None,
            }
        return manifest

    manifest = to_manifest

    def manifest_json(
        self, *, indent: int | None = 2, base_directory: Any = None
    ) -> str:
        """Serialize the scenario manifest as strict JSON text."""
        return manifest_json(
            self.to_manifest(base_directory=base_directory),
            indent=indent,
        )

    to_manifest_json = manifest_json

    def write_manifest(
        self,
        path: Any,
        *,
        indent: int | None = 2,
        base_directory: Any = None,
    ):
        """Write the scenario comparison manifest as JSON to ``path``."""
        return write_run_manifest(
            self.to_manifest(base_directory=base_directory),
            path,
            indent=indent,
        )

    def to_dict(self, *, orient: str | None = None) -> dict[str, Any]:
        """Serialize scenario comparison data to a JSON-friendly dictionary."""
        if orient is not None:
            return self.summary_table().to_dict(orient=orient)
        return {
            "scenario_names": list(self._scenario_names),
            "scenarios": {
                name: self._runs[name].scenario.to_dict()
                for name in self._scenario_names
            },
            "weights": _json_safe(self.weights),
            "normalized_weights": _json_safe(self.normalized_weights),
            "outputs": list(self._output_names),
            "config": _json_safe(self.config),
            "warnings": list(self.warnings),
            "runs": {name: self._runs[name].to_dict() for name in self._scenario_names},
        }

    def to_json(self, *, orient: str | None = None, **kwargs: Any) -> str:
        """Serialize the comparison to JSON."""
        if orient is not None:
            return self.summary_table().to_json(orient=orient, **kwargs)
        return json.dumps(self.to_dict(), **kwargs)

    def to_records(self) -> list[dict[str, Any]]:
        """Return one summary record per scenario and output."""
        return self.summary_table().to_dict(orient="records")

    def __repr__(self) -> str:
        return (
            f"ScenarioComparison(scenarios={list(self._scenario_names)!r}, "
            f"outputs={list(self._output_names)!r})"
        )


ScenarioStudy = ScenarioComparison
ScenarioSweepResult = ScenarioComparison


def _apply_weight_overrides(
    scenarios: tuple[Scenario, ...],
    weights: Any,
) -> tuple[Scenario, ...]:
    if weights is None:
        return scenarios
    names = {scenario.name for scenario in scenarios}
    if isinstance(weights, Mapping):
        unknown = set(weights) - names
        if unknown:
            raise InvalidParameterError(
                f"weights contains unknown scenario names: {sorted(unknown)}."
            )
        return tuple(
            replace(scenario, weight=weights.get(scenario.name, scenario.weight))
            for scenario in scenarios
        )
    if isinstance(weights, Sequence) and not isinstance(
        weights, (str, bytes, bytearray)
    ):
        values = list(weights)
        if len(values) != len(scenarios):
            raise InvalidParameterError(
                "weights must have the same length as scenarios."
            )
        return tuple(
            replace(scenario, weight=weight)
            for scenario, weight in zip(scenarios, values, strict=True)
        )
    if isinstance(weights, bool) or not isinstance(weights, numbers.Real):
        raise InvalidParameterError(
            "weights must be a mapping, sequence or real number."
        )
    return tuple(replace(scenario, weight=weights) for scenario in scenarios)


def run_scenarios(
    model: Any,
    scenarios: Any,
    *,
    nodes: str | Sequence[str] | None = None,
    outputs: str | Sequence[str] | None = None,
    output: str | None = None,
    confidence_levels: Sequence[float] | float = (0.95,),
    confidence_level: float | None = None,
    tail: str = "upper",
    labels: Mapping[str, str] | None = None,
    units: Mapping[str, str] | None = None,
    targets: Any = 0.0,
    stoplight_thresholds: Any = None,
    stoplight_tail: str | None = None,
    stoplight_labels: Any = None,
    percentiles: Sequence[float] | float | None = None,
    summary_method: str = "batch_means",
    summary_confidence_level: float = 0.95,
    summary_n_batches: int | None = None,
    summary_n_bootstrap: int = 500,
    summary_seed: Any = None,
    summary_convergence_tolerance: float = 0.10,
    seed: Any = None,
    nsim: int | None = None,
    sampling: Any = None,
    chunk_size: int | None = None,
    memory_limit_bytes: int | None = None,
    weights: Any = None,
    workers: int | None = None,
) -> ScenarioComparison:
    """Run named scenarios from one model and return a comparison object.

    Scenario overrides may define input node values, distribution parameter
    overrides and model settings (``seed``, ``nsim``, ``sampling``). Each
    scenario runs on an independent model clone with deterministic RNG streams;
    weights are normalized across scenarios and recorded in every result
    metadata/manifest along with the scenario specification.
    """
    if not hasattr(model, "_nodes") or not hasattr(model, "clone"):
        raise InvalidParameterError("run_scenarios expects a Model-compatible object.")
    if nodes is None:
        if output is not None and outputs is not None:
            raise InvalidParameterError("Specify only one of nodes, outputs or output.")
        if output is not None:
            nodes = output
        elif outputs is not None:
            nodes = outputs
    elif output is not None or outputs is not None:
        raise InvalidParameterError("Specify only one of nodes, outputs or output.")
    selected_nodes = _resolve_scenarios_from_model(model, nodes)
    levels = _resolve_confidence_levels(
        confidence_level if confidence_level is not None else confidence_levels
    )
    normalized_tail = _normalize_tail(tail)
    normalized_stoplight_tail = (
        _normalize_tail(stoplight_tail)
        if stoplight_tail is not None
        else normalized_tail
    )
    normalized_percentiles = (
        list(_normalize_percentiles(percentiles)) if percentiles is not None else None
    )
    if nsim is not None:
        _positive_nsim(nsim)
    scenario_list = _apply_weight_overrides(
        _coerce_scenarios(model, scenarios),
        weights,
    )
    prepared: list[tuple[Scenario, Any]] = []
    for scenario in scenario_list:
        clone = _apply_scenario_to_model(
            model,
            scenario,
            default_seed=seed,
            default_nsim=nsim,
            default_sampling=sampling,
        )
        prepared.append((scenario, clone))
    total_weight = float(sum(scenario.weight for scenario in scenario_list))
    if not math.isfinite(total_weight) or total_weight <= 0.0:
        raise InvalidParameterError(
            "Scenario weights must sum to a positive finite value."
        )
    normalized_weights = {
        scenario.name: scenario.weight / total_weight for scenario in scenario_list
    }
    warnings: list[str] = [
        f"Scenario {scenario.name!r} has zero weight and is excluded from "
        "weighted aggregates."
        for scenario in scenario_list
        if scenario.weight == 0.0
    ]
    runs: dict[str, ScenarioRun] = {}
    for scenario, clone in prepared:
        result = clone.run(
            chunk_size=chunk_size,
            memory_limit_bytes=memory_limit_bytes,
            workers=workers,
        )
        record = scenario.to_dict()
        result.metadata["scenario"] = copy.deepcopy(record)
        result.run_config["scenario"] = copy.deepcopy(record)
        result.run_config["scenario_name"] = scenario.name
        runs[scenario.name] = ScenarioRun(
            scenario,
            result,
            weight=scenario.weight,
            normalized_weight=normalized_weights[scenario.name],
        )
    config = {
        "nodes": list(selected_nodes),
        "confidence_levels": list(levels),
        "tail": normalized_tail,
        "labels": dict(labels or {}),
        "units": dict(units or {}),
        "targets": _json_safe(targets),
        "stoplight_thresholds": _json_safe(stoplight_thresholds),
        "stoplight_tail": normalized_stoplight_tail,
        "stoplight_labels": _json_safe(stoplight_labels),
        "percentiles": normalized_percentiles,
        "summary_method": summary_method,
        "summary_confidence_level": summary_confidence_level,
        "summary_n_batches": summary_n_batches,
        "summary_n_bootstrap": summary_n_bootstrap,
        "summary_seed": _json_safe(summary_seed),
        "summary_convergence_tolerance": summary_convergence_tolerance,
        "run": {
            "seed": _json_safe(seed),
            "nsim": nsim,
            "sampling": _json_safe(sampling),
            "chunk_size": chunk_size,
            "memory_limit_bytes": memory_limit_bytes,
            "workers": workers,
        },
    }
    return ScenarioComparison(
        runs=runs,
        output_names=selected_nodes,
        config=config,
        warnings=warnings,
        model_metadata=model.metadata,
        model_provenance=model_provenance(model),
    )


compare_scenarios = run_scenarios


def _format_sweep_value(value: Any) -> str:
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def run_scenario_sweep(
    model: Any,
    parameter: Any,
    values: Sequence[Any],
    *,
    base: Scenario | Mapping[str, Any] | None = None,
    names: Sequence[str] | None = None,
    weights: Sequence[float] | float = 1.0,
    **compare_kwargs: Any,
) -> ScenarioComparison:
    """Run a one-parameter scenario sweep and return a comparison.

    ``parameter`` may be an input node name, a distribution node name with a
    parameter suffix such as ``"project_cost.mode"``, or a ``(node, parameter)``
    tuple. ``base`` optionally supplies common overrides for every sweep point.
    """
    if not hasattr(model, "_nodes"):
        raise InvalidParameterError(
            "run_scenario_sweep expects a Model-compatible object."
        )
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(values, Sequence):
        raise InvalidParameterError("values must be a non-empty sequence.")
    raw_values = list(values)
    if not raw_values:
        raise InvalidParameterError("values must contain at least one sweep value.")

    if isinstance(parameter, str):
        if parameter in model._nodes:
            node = model._nodes[parameter]
            if node.node_type != "input":
                raise InvalidParameterError(
                    f"Sweep target {parameter!r} is a {node.node_type!r} node; "
                    "use an input node or 'distribution.parameter'."
                )
            parameter_kind = "input"
            node_name = parameter
            parameter_name = None
        elif "." in parameter:
            node_name, parameter_name = parameter.split(".", 1)
            if node_name not in model._nodes:
                raise InvalidParameterError(
                    f"Unknown sweep distribution node {node_name!r}."
                )
            if model._nodes[node_name].node_type != "distribution":
                raise InvalidParameterError(
                    f"Sweep target {node_name!r} is not a distribution node."
                )
            if not parameter_name:
                raise InvalidParameterError(
                    "Distribution sweep parameter name must not be empty."
                )
            parameter_kind = "distribution"
        else:
            raise InvalidParameterError(
                f"Unknown sweep parameter {parameter!r}; use an input node or "
                "'distribution.parameter'."
            )
    elif (
        isinstance(parameter, Sequence)
        and not isinstance(parameter, (str, bytes, bytearray))
        and len(parameter) == 2
    ):
        node_name, parameter_name = str(parameter[0]), str(parameter[1])
        if node_name not in model._nodes:
            raise InvalidParameterError(f"Unknown sweep node {node_name!r}.")
        node_spec = model._nodes[node_name]
        if node_spec.node_type == "input":
            raise InvalidParameterError(
                "Tuple distribution parameter sweeps require a distribution node."
            )
        if node_spec.node_type != "distribution":
            raise InvalidParameterError(
                f"Sweep target {node_name!r} is not a distribution node."
            )
        parameter_kind = "distribution"
    else:
        raise InvalidParameterError(
            "parameter must be an input node name, 'distribution.parameter' or "
            "a (node, parameter) tuple."
        )

    if names is not None:
        if isinstance(names, (str, bytes, bytearray)) or not isinstance(
            names, Sequence
        ):
            raise InvalidParameterError("names must be a non-empty sequence.")
        scenario_names = [str(item) for item in names]
        if len(scenario_names) != len(raw_values):
            raise InvalidParameterError("names must have the same length as values.")
    else:
        if parameter_kind == "input":
            label = node_name
        else:
            label = f"{node_name}.{parameter_name}"
        scenario_names = [
            f"{label}={_format_sweep_value(value)}" for value in raw_values
        ]
    if any(not name.strip() for name in scenario_names):
        raise InvalidParameterError("Sweep scenario names must be non-empty.")
    if len(set(scenario_names)) != len(scenario_names):
        raise InvalidParameterError(
            "Sweep generated duplicate scenario names; provide unique names."
        )

    if weights is None:
        raw_weights = [1.0] * len(raw_values)
    elif isinstance(weights, (str, bytes, bytearray)):
        raise InvalidParameterError("weights must be numeric or a sequence of weights.")
    elif isinstance(weights, Sequence):
        raw_weights = list(weights)
        if len(raw_weights) != len(raw_values):
            raise InvalidParameterError("weights must have the same length as values.")
    else:
        raw_weights = [weights] * len(raw_values)

    if base is None:
        base_scenario = Scenario("__sweep_base__")
    else:
        base_scenario = _coerce_scenario(
            model,
            base,
            default_name="__sweep_base__",
        )
    scenario_specs: list[Scenario] = []
    for name, value, weight in zip(
        scenario_names,
        raw_values,
        raw_weights,
        strict=True,
    ):
        inputs = copy.deepcopy(base_scenario.inputs)
        distributions = copy.deepcopy(base_scenario.distributions)
        settings = copy.deepcopy(base_scenario.settings)
        if parameter_kind == "input":
            inputs[node_name] = copy.deepcopy(value)
        else:
            existing = distributions.get(node_name, {})
            if existing is None:
                existing = {}
            if not isinstance(existing, Mapping):
                raise InvalidParameterError(
                    f"Base distribution override for node {node_name!r} must be "
                    "a parameter mapping when sweeping its parameters."
                )
            target = dict(existing)
            target[parameter_name] = copy.deepcopy(value)
            distributions[node_name] = target
        scenario_specs.append(
            Scenario(
                name=name,
                inputs=inputs,
                distributions=distributions,
                settings=settings,
                weight=weight,
                description=base_scenario.description,
                metadata=base_scenario.metadata,
            )
        )
    return run_scenarios(
        model,
        scenario_specs,
        **compare_kwargs,
    )


scenario_sweep = run_scenario_sweep
