"""Versioned YAML model files, JSON Schema validation and migrations.

The canonical portable model format is YAML 1.2 with a top-level
``format_version`` entry. Version 1 is described by a generated JSON Schema
and supports metadata, inputs, distributions (including truncation), formulas,
registered operations, outputs, correlations, scenarios and report settings.

Loading is deliberately safe: YAML is parsed with ``SafeLoader`` semantics,
custom Python object constructors are rejected, mappings must use string keys
without duplicates, and only registered distribution/operation names are
resolved. Unknown fields and malformed values produce path- and node-level
validation errors rather than partial models.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import numbers
from collections.abc import Callable, Mapping, Sequence
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

import numpy as np
import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from .distributions import (
    Distribution,
    available_distributions,
    distribution_from_dict,
    get_distribution,
)
from .exceptions import (
    InvalidParameterError,
    ModelSchemaError,
    ModelValidationError,
    SerializationError,
    UnknownDistributionError,
    UnknownOperationError,
)
from .model import Model
from .operations import get_operation, operation_name
from .rng import validate_seed
from .sampling import Sampler, normalize_sampler
from .scenarios import Scenario, _apply_scenario_to_model, _coerce_scenario
from .validation import ValidationIssue, ValidationReport

__all__ = [
    "FORMAT_VERSION",
    "MIGRATIONS",
    "MIGRATION_REGISTRY",
    "MODEL_FORMAT_VERSION",
    "MODEL_HASH_ALGORITHM",
    "SCHEMA_PATH",
    "canonical_model_dict",
    "canonical_model_hash",
    "canonical_model_json",
    "dump_model",
    "dumps_model",
    "load_model",
    "loads_model",
    "migrate_model_data",
    "model_from_dict",
    "model_hash",
    "model_schema",
    "model_schema_json",
    "model_to_dict",
    "register_migration",
    "unregister_migration",
    "validate_model_data",
    "validate_model_dict",
    "validate_model_file",
]

MODEL_FORMAT_VERSION = 1
FORMAT_VERSION = MODEL_FORMAT_VERSION
MODEL_HASH_ALGORITHM = "sha256"
SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "model-v1.schema.json"

_NODE_SECTIONS = ("inputs", "distributions", "formulas", "operations", "outputs")
_NODE_NAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_]*$"
_MIGRATIONS: dict[int, tuple[int, Callable[[dict[str, Any]], dict[str, Any]]]] = {}
MIGRATION_REGISTRY = MappingProxyType(_MIGRATIONS)
MIGRATIONS = MIGRATION_REGISTRY


# ---------------------------------------------------------------------------
# JSON Schema


def _json_value_schema() -> dict[str, Any]:
    return {
        "oneOf": [
            {"type": "null"},
            {"type": "boolean"},
            {"type": "number"},
            {"type": "string"},
            {
                "type": "array",
                "items": {"$ref": "#/$defs/json_value"},
            },
            {
                "type": "object",
                "additionalProperties": {"$ref": "#/$defs/json_value"},
            },
        ]
    }


def _schema_v1() -> dict[str, Any]:
    node_name = {
        "type": "string",
        "minLength": 1,
        "pattern": _NODE_NAME_PATTERN,
    }
    text_or_list = {
        "oneOf": [
            {"type": "string"},
            {"type": "array", "items": {"type": "string"}},
        ]
    }
    seed_schema = {"oneOf": [{"type": "integer"}, {"type": "string"}]}
    sampling_schema = {
        "oneOf": [
            {"type": "string", "minLength": 1},
            {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "method": {"type": "string", "minLength": 1},
                    "sampling_method": {"type": "string", "minLength": 1},
                    "scramble": {"type": "boolean"},
                    "stratified": {"type": "boolean"},
                    "randomized": {"type": "boolean"},
                },
            },
        ]
    }
    dependencies_schema = {
        "oneOf": [
            {
                "type": "array",
                "items": {"type": "string", "minLength": 1},
            },
            {
                "type": "object",
                "propertyNames": {"type": "string", "minLength": 1},
                "additionalProperties": {"type": "string", "minLength": 1},
            },
        ]
    }
    expression_fields = {
        "expression": {"type": "string", "minLength": 1},
        "inputs": {
            "type": "object",
            "propertyNames": {"type": "string", "minLength": 1},
            "additionalProperties": {"type": "string", "minLength": 1},
        },
        "description": {"type": "string"},
        "rowwise": {"type": "boolean"},
    }
    operation_fields = {
        "operation": {"type": "string", "minLength": 1},
        "inputs": {"$ref": "#/$defs/dependencies"},
        "description": {"type": "string"},
        "rowwise": {"type": "boolean"},
    }
    distribution_schema = {
        "type": "object",
        "additionalProperties": False,
        "required": ["type"],
        "properties": {
            "type": {"type": "string", "minLength": 1},
            "parameters": {
                "type": "object",
                "additionalProperties": {"$ref": "#/$defs/json_value"},
            },
            "truncation": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "lower": {"type": ["number", "null"]},
                    "upper": {"type": ["number", "null"]},
                },
            },
            "description": {"type": "string"},
        },
    }
    scenario_distribution_schema = {
        "anyOf": [
            {"$ref": "#/$defs/distribution"},
            {
                "type": "object",
                "additionalProperties": False,
                "required": ["distribution"],
                "properties": {
                    "distribution": {"$ref": "#/$defs/distribution"},
                },
            },
            {
                "type": "object",
                "minProperties": 1,
                "not": {"required": ["type"]},
                "additionalProperties": {"$ref": "#/$defs/json_value"},
            },
        ]
    }
    scenario_schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "description": {"type": "string"},
            "weight": {"type": "number", "minimum": 0},
            "inputs": {
                "type": "object",
                "additionalProperties": {"$ref": "#/$defs/json_value"},
            },
            "distributions": {
                "type": "object",
                "propertyNames": node_name,
                "additionalProperties": {"$ref": "#/$defs/scenario_distribution"},
            },
            "settings": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "seed": {"$ref": "#/$defs/seed"},
                    "nsim": {"type": "integer", "minimum": 1},
                    "sampling": {"$ref": "#/$defs/sampling"},
                },
            },
            "metadata": {
                "type": "object",
                "additionalProperties": {"$ref": "#/$defs/json_value"},
            },
            "overrides": {
                "type": "object",
                "additionalProperties": {"$ref": "#/$defs/json_value"},
            },
        },
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://qu4nt.github.io/scikit-risk/schema/model-v1.schema.json",
        "title": "scikit-risk model format version 1",
        "description": (
            "Portable, versioned YAML/JSON model document schema for scikit-risk."
        ),
        "type": "object",
        "additionalProperties": False,
        "required": ["format_version"],
        "properties": {
            "format_version": {
                "type": "integer",
                "const": MODEL_FORMAT_VERSION,
                "description": "Version of the portable model format.",
            },
            "metadata": {"$ref": "#/$defs/metadata"},
            "seed": {"$ref": "#/$defs/seed"},
            "nsim": {"type": "integer", "minimum": 1},
            "sampling": {"$ref": "#/$defs/sampling"},
            "workers": {"type": "integer", "minimum": 1},
            "inputs": {
                "type": "object",
                "propertyNames": node_name,
                "additionalProperties": {"$ref": "#/$defs/input"},
            },
            "distributions": {
                "type": "object",
                "propertyNames": node_name,
                "additionalProperties": {"$ref": "#/$defs/distribution"},
            },
            "formulas": {
                "type": "object",
                "propertyNames": node_name,
                "additionalProperties": {"$ref": "#/$defs/formula"},
            },
            "operations": {
                "type": "object",
                "propertyNames": node_name,
                "additionalProperties": {"$ref": "#/$defs/operation"},
            },
            "outputs": {
                "type": "object",
                "propertyNames": node_name,
                "additionalProperties": {"$ref": "#/$defs/output"},
            },
            "correlations": {
                "type": "array",
                "items": {"$ref": "#/$defs/correlation"},
            },
            "scenarios": {
                "type": "object",
                "propertyNames": {"type": "string", "minLength": 1},
                "additionalProperties": {"$ref": "#/$defs/scenario"},
            },
            "report": {"$ref": "#/$defs/report"},
        },
        "$defs": {
            "node_name": node_name,
            "json_value": _json_value_schema(),
            "seed": seed_schema,
            "sampling": sampling_schema,
            "dependencies": dependencies_schema,
            "metadata": {
                "type": "object",
                "additionalProperties": False,
                "patternProperties": {"^x-": {"$ref": "#/$defs/json_value"}},
                "properties": {
                    "name": {"type": "string"},
                    "title": {"type": "string"},
                    "author": {"type": "string"},
                    "authors": {"$ref": "#/$defs/text_or_list"},
                    "organization": {"type": "string"},
                    "prepared_for": {"type": "string"},
                    "description": {"type": "string"},
                    "version": {"type": "string"},
                    "license": {"type": "string"},
                    "assumptions": {"$ref": "#/$defs/text_or_list"},
                    "citations": {"$ref": "#/$defs/text_or_list"},
                    "provenance": {
                        "oneOf": [
                            {"type": "string"},
                            {
                                "type": "object",
                                "additionalProperties": {"$ref": "#/$defs/json_value"},
                            },
                        ]
                    },
                    "created": {"type": "string"},
                    "updated": {"type": "string"},
                    "created_at": {"type": "string"},
                    "updated_at": {"type": "string"},
                    "tags": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                    },
                    "units": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    },
                },
            },
            "text_or_list": text_or_list,
            "input": {
                "type": "object",
                "additionalProperties": False,
                "required": ["value"],
                "properties": {
                    "value": {"$ref": "#/$defs/json_value"},
                    "description": {"type": "string"},
                },
            },
            "distribution": distribution_schema,
            "formula": {
                "type": "object",
                "additionalProperties": False,
                "required": ["expression"],
                "properties": expression_fields,
            },
            "operation": {
                "type": "object",
                "additionalProperties": False,
                "required": ["operation"],
                "properties": operation_fields,
            },
            "output": {
                "oneOf": [
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["expression"],
                        "properties": expression_fields,
                    },
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["operation"],
                        "properties": operation_fields,
                    },
                ]
            },
            "correlation": {
                "type": "object",
                "additionalProperties": False,
                "required": ["nodes", "matrix"],
                "properties": {
                    "description": {"type": "string"},
                    "nodes": {
                        "type": "array",
                        "minItems": 2,
                        "uniqueItems": True,
                        "items": {"$ref": "#/$defs/node_name"},
                    },
                    "matrix": {
                        "type": "array",
                        "minItems": 2,
                        "items": {
                            "type": "array",
                            "minItems": 2,
                            "items": {"type": "number"},
                        },
                    },
                },
            },
            "scenario_distribution": scenario_distribution_schema,
            "scenario": scenario_schema,
            "report": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "template": {"type": "string"},
                    "formats": {
                        "type": "array",
                        "minItems": 1,
                        "uniqueItems": True,
                        "items": {"enum": ["html", "pdf", "docx"]},
                    },
                    "sections": {
                        "type": "array",
                        "uniqueItems": True,
                        "items": {"type": "string", "minLength": 1},
                    },
                    "include_plots": {"type": "boolean"},
                    "include_manifest": {"type": "boolean"},
                    "include_model_dag": {"type": "boolean"},
                    "model_dag": {
                        "oneOf": [
                            {"type": "boolean"},
                            {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "enabled": {"type": "boolean"},
                                    "theme": {"enum": ["light", "dark", "brand"]},
                                    "show_params": {"type": "boolean"},
                                    "compact": {"type": "boolean"},
                                    "include_validation": {"type": "boolean"},
                                    "title": {"type": "string"},
                                    "caption": {"type": "string"},
                                    "alt_text": {"type": "string"},
                                },
                            },
                        ]
                    },
                    "branding": {
                        "type": "object",
                        "additionalProperties": {"$ref": "#/$defs/json_value"},
                    },
                    "options": {
                        "type": "object",
                        "additionalProperties": {"$ref": "#/$defs/json_value"},
                    },
                },
            },
        },
    }
    return schema


@lru_cache(maxsize=1)
def _cached_model_schema_v1() -> dict[str, Any]:
    return _schema_v1()


def model_schema(version: int = MODEL_FORMAT_VERSION) -> dict[str, Any]:
    """Return the generated JSON Schema for a model format version."""
    if isinstance(version, bool) or not isinstance(version, numbers.Integral):
        raise ModelSchemaError("Schema version must be an integer.")
    if int(version) != MODEL_FORMAT_VERSION:
        raise ModelSchemaError(
            f"Unsupported model format version {version!r}; available schema "
            f"versions: {MODEL_FORMAT_VERSION}."
        )
    schema = copy.deepcopy(_cached_model_schema_v1())
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:  # pragma: no cover - internal invariant
        raise ModelSchemaError(f"Generated model schema is invalid: {exc}") from exc
    return schema


def model_schema_json(
    version: int = MODEL_FORMAT_VERSION,
    *,
    indent: int | None = 2,
) -> str:
    """Return the JSON Schema as deterministic, formatted JSON text."""
    text = json.dumps(
        model_schema(version),
        indent=indent,
        sort_keys=True,
        ensure_ascii=False,
    )
    return text + "\n"


# ---------------------------------------------------------------------------
# Migrations


def register_migration(
    from_version: int,
    to_version: int,
    function: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    *,
    replace: bool = False,
) -> (
    Callable[
        [Callable[[dict[str, Any]], dict[str, Any]]],
        Callable[[dict[str, Any]], dict[str, Any]],
    ]
    | Callable[[dict[str, Any]], dict[str, Any]]
):
    """Register a forward migration hook between two format versions.

    The hook receives a deep copy of the raw document for ``from_version`` and
    must return a mapping with ``format_version`` equal to ``to_version``.
    Can be used as a decorator or called with an explicit callable.

    Returns
    -------
    callable
        Registered hook or decorator when ``function`` is omitted.
    """
    for label, value in (
        ("from_version", from_version),
        ("to_version", to_version),
    ):
        if isinstance(value, bool) or not isinstance(value, numbers.Integral):
            raise ModelSchemaError(f"{label} must be an integer.")
    source = int(from_version)
    target = int(to_version)
    if source < 0 or target <= source:
        raise ModelSchemaError(
            "Migration versions must satisfy 0 <= from_version < to_version."
        )

    def _register(hook: Callable[[dict[str, Any]], dict[str, Any]]):
        if not callable(hook):
            raise ModelSchemaError("Migration hooks must be callable.")
        if source in _MIGRATIONS and not replace:
            raise ModelSchemaError(
                f"A migration from format_version {source} is already "
                "registered; pass replace=True to override it."
            )
        _MIGRATIONS[source] = (target, hook)
        return hook

    if function is not None:
        return _register(function)
    return _register


def unregister_migration(from_version: int) -> None:
    """Remove a registered migration hook if present."""
    _MIGRATIONS.pop(int(from_version), None)


def migrate_model_data(
    data: Mapping[str, Any],
    *,
    target_version: int = MODEL_FORMAT_VERSION,
) -> dict[str, Any]:
    """Migrate a raw model mapping to the requested format version.

    Migration hooks are applied in sequence until ``target_version`` is
    reached. Missing, malformed, future or unmigratable versions raise
    :class:`ModelSchemaError` with a ``format_version`` path.
    """
    if not isinstance(data, Mapping):
        issue = ValidationIssue(
            code="schema_validation",
            message="$: model document must be a mapping.",
            path="$",
        )
        raise ModelSchemaError(issue.message, issues=(issue,))
    if isinstance(target_version, bool) or not isinstance(
        target_version, numbers.Integral
    ):
        raise ModelSchemaError("target_version must be an integer.")
    target_version = int(target_version)
    if target_version != MODEL_FORMAT_VERSION:
        issue = ValidationIssue(
            code="unsupported_format_version",
            message=(
                f"format_version: unsupported target schema version {target_version!r}."
            ),
            path="format_version",
        )
        raise ModelSchemaError(issue.message, issues=(issue,))

    working = copy.deepcopy(dict(data))
    version = working.get("format_version")
    if isinstance(version, bool) or not isinstance(version, numbers.Integral):
        issue = ValidationIssue(
            code="unsupported_format_version",
            message=(
                "format_version: model requires an integer format_version "
                f"(got {version!r})."
            ),
            path="format_version",
        )
        raise ModelSchemaError(issue.message, issues=(issue,))
    current = int(version)
    if current > MODEL_FORMAT_VERSION:
        issue = ValidationIssue(
            code="unsupported_format_version",
            message=(
                f"format_version: version {current} is newer than this loader "
                f"supports (maximum {MODEL_FORMAT_VERSION})."
            ),
            path="format_version",
        )
        raise ModelSchemaError(issue.message, issues=(issue,))

    steps = 0
    while current != MODEL_FORMAT_VERSION:
        entry = _MIGRATIONS.get(current)
        if entry is None:
            available = ", ".join(str(v) for v in sorted(_MIGRATIONS)) or "none"
            issue = ValidationIssue(
                code="migration_error",
                message=(
                    f"format_version: no migration registered from version "
                    f"{current} to {MODEL_FORMAT_VERSION} (registered sources: "
                    f"{available})."
                ),
                path="format_version",
            )
            raise ModelSchemaError(issue.message, issues=(issue,))
        next_version, hook = entry
        try:
            migrated = hook(copy.deepcopy(working))
        except ModelSchemaError:
            raise
        except Exception as exc:
            issue = ValidationIssue(
                code="migration_error",
                message=(
                    f"format_version: migration from {current} to "
                    f"{next_version} failed: {exc}"
                ),
                path="format_version",
            )
            raise ModelSchemaError(issue.message, issues=(issue,)) from exc
        if not isinstance(migrated, Mapping):
            issue = ValidationIssue(
                code="migration_error",
                message=(
                    f"format_version: migration from {current} to "
                    f"{next_version} must return a mapping."
                ),
                path="format_version",
            )
            raise ModelSchemaError(issue.message, issues=(issue,))
        working = copy.deepcopy(dict(migrated))
        actual = working.get("format_version")
        if actual != next_version:
            issue = ValidationIssue(
                code="migration_error",
                message=(
                    f"format_version: migration from {current} to "
                    f"{next_version} returned format_version {actual!r}."
                ),
                path="format_version",
            )
            raise ModelSchemaError(issue.message, issues=(issue,))
        current = next_version
        steps += 1
        if steps > len(_MIGRATIONS) + 1:
            issue = ValidationIssue(
                code="migration_error",
                message="format_version: migration chain contains a loop.",
                path="format_version",
            )
            raise ModelSchemaError(issue.message, issues=(issue,))
    return working


# ---------------------------------------------------------------------------
# Safe YAML loading and serialization


class _StrictSafeLoader(yaml.SafeLoader):
    """SafeLoader variant with string-only, duplicate-free mappings."""

    yaml_implicit_resolvers = {
        key: [
            resolver
            for resolver in value
            if resolver[0] != "tag:yaml.org,2002:timestamp"
        ]
        for key, value in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }


def _construct_strict_mapping(
    loader: _StrictSafeLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict[str, Any]:
    if not isinstance(node, yaml.MappingNode):
        raise yaml.constructor.ConstructorError(
            None,
            None,
            f"expected a mapping node, got {type(node).__name__}",
            node.start_mark,
        )
    loader.flatten_mapping(node)
    mapping: dict[str, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str):
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"mapping keys must be strings (got {type(key).__name__})",
                key_node.start_mark,
            )
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"duplicate mapping key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_strict_mapping,
)


def _yaml_mark_location(exc: yaml.YAMLError) -> tuple[int | None, int | None]:
    mark = getattr(exc, "problem_mark", None) or getattr(exc, "context_mark", None)
    if mark is None:
        return None, None
    return mark.line + 1, mark.column + 1


def _safe_load_yaml(text: str | bytes) -> Any:
    if isinstance(text, bytes):
        try:
            text = text.decode("utf-8")
        except UnicodeDecodeError as exc:
            issue = ValidationIssue(
                code="yaml_syntax",
                message=f"YAML input is not valid UTF-8: {exc}",
            )
            raise ModelSchemaError(issue.message, issues=(issue,)) from exc
    if not isinstance(text, str):
        raise SerializationError("YAML model input must be text or bytes.")
    try:
        return yaml.load(text, Loader=_StrictSafeLoader)
    except yaml.constructor.ConstructorError as exc:
        line, column = _yaml_mark_location(exc)
        location = ""
        if line is not None:
            location = f" at line {line}, column {column}"
        problem = getattr(exc, "problem", None) or str(exc)
        issue = ValidationIssue(
            code="yaml_safety",
            message=(
                f"Unsafe or unsupported YAML construct{location}: {problem}. "
                "Only plain YAML/JSON data types are allowed."
            ),
            path=f"line {line}" if line is not None else None,
        )
        raise ModelSchemaError(issue.message, issues=(issue,)) from exc
    except yaml.YAMLError as exc:
        line, column = _yaml_mark_location(exc)
        location = ""
        if line is not None:
            location = f" at line {line}, column {column}"
        problem = getattr(exc, "problem", None) or str(exc)
        issue = ValidationIssue(
            code="yaml_syntax",
            message=f"YAML syntax error{location}: {problem}.",
            path=f"line {line}" if line is not None else None,
        )
        raise ModelSchemaError(issue.message, issues=(issue,)) from exc


def _json_compatible(value: Any, *, context: str) -> Any:
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, numbers.Integral) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        number = float(value)
        if not math.isfinite(number):
            raise SerializationError(
                f"{context}: numbers must be finite (got {value!r})."
            )
        return number
    if isinstance(value, np.generic):
        return _json_compatible(value.item(), context=context)
    if isinstance(value, Mapping):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise SerializationError(
                    f"{context}: mapping keys must be strings (got {key!r})."
                )
            result[key] = _json_compatible(item, context=f"{context}.{key}")
        return result
    if isinstance(value, (list, tuple, np.ndarray)):
        if isinstance(value, np.ndarray) and value.ndim != 1:
            raise SerializationError(
                f"{context}: only one-dimensional arrays can be serialized."
            )
        return [
            _json_compatible(item, context=f"{context}[{index}]")
            for index, item in enumerate(value)
        ]
    raise SerializationError(
        f"{context}: value of type {type(value).__name__} is not portable "
        "YAML/JSON data."
    )


def _yaml_safe_value(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [_yaml_safe_value(item) for item in value.tolist()]
    if isinstance(value, Mapping):
        return {str(key): _yaml_safe_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_yaml_safe_value(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        raise SerializationError("Cannot serialize non-finite float values.")
    return value


def _format_path(parts: Sequence[Any]) -> str:
    if not parts:
        return "$"
    rendered = "$"
    for part in parts:
        if isinstance(part, numbers.Integral) and not isinstance(part, bool):
            rendered += f"[{int(part)}]"
        else:
            rendered += f".{part}"
    return rendered


def _node_from_path(parts: Sequence[Any]) -> str | None:
    if (
        len(parts) >= 2
        and isinstance(parts[0], str)
        and parts[0] in _NODE_SECTIONS
        and isinstance(parts[1], str)
    ):
        return parts[1]
    return None


def _check_json_values(
    value: Any,
    *,
    parts: tuple[Any, ...] = (),
    ancestors: set[int] | None = None,
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    active = set() if ancestors is None else ancestors
    if isinstance(value, Mapping):
        if id(value) in active:
            path = _format_path(parts)
            issues.append(
                ValidationIssue(
                    code="schema_validation",
                    message=f"{path}: recursive YAML aliases are not supported.",
                    node=_node_from_path(parts),
                    path=path,
                )
            )
            return issues
        active.add(id(value))
        for key, item in value.items():
            if not isinstance(key, str):
                path = _format_path(parts)
                issues.append(
                    ValidationIssue(
                        code="schema_validation",
                        message=(
                            f"{path}: mapping keys must be strings "
                            f"(got {type(key).__name__})."
                        ),
                        node=_node_from_path(parts),
                        path=path,
                    )
                )
                continue
            issues.extend(
                _check_json_values(
                    item,
                    parts=(*parts, key),
                    ancestors=active,
                )
            )
        active.remove(id(value))
    elif isinstance(value, list):
        if id(value) in active:
            path = _format_path(parts)
            issues.append(
                ValidationIssue(
                    code="schema_validation",
                    message=f"{path}: recursive YAML aliases are not supported.",
                    node=_node_from_path(parts),
                    path=path,
                )
            )
            return issues
        active.add(id(value))
        for index, item in enumerate(value):
            issues.extend(
                _check_json_values(
                    item,
                    parts=(*parts, index),
                    ancestors=active,
                )
            )
        active.remove(id(value))
    elif value is None or isinstance(value, (bool, int, str)):
        pass
    elif isinstance(value, float):
        if not math.isfinite(value):
            path = _format_path(parts)
            issues.append(
                ValidationIssue(
                    code="schema_validation",
                    message=f"{path}: numbers must be finite (got {value!r}).",
                    node=_node_from_path(parts),
                    path=path,
                )
            )
    else:
        path = _format_path(parts)
        issues.append(
            ValidationIssue(
                code="schema_validation",
                message=(
                    f"{path}: value of type {type(value).__name__} is not "
                    "portable YAML/JSON data."
                ),
                node=_node_from_path(parts),
                path=path,
            )
        )
    return issues


def _validate_schema(data: Mapping[str, Any]) -> list[ValidationIssue]:
    validator = Draft202012Validator(model_schema())
    errors = sorted(
        validator.iter_errors(data),
        key=lambda error: (
            tuple(str(part) for part in error.absolute_path),
            error.message,
        ),
    )
    issues: list[ValidationIssue] = []
    for error in errors:
        parts = tuple(error.absolute_path)
        path = _format_path(parts)
        node = _node_from_path(parts)
        node_text = f" (node {node!r})" if node is not None else ""
        issues.append(
            ValidationIssue(
                code="schema_validation",
                message=f"{path}{node_text}: {error.message}",
                node=node,
                path=path,
            )
        )
    return issues


# ---------------------------------------------------------------------------
# Building and validating model documents


def _issue_with_node_path(
    issue: ValidationIssue,
    section_by_name: Mapping[str, str],
) -> ValidationIssue:
    if issue.path is not None:
        return issue
    path = None
    if issue.node is not None and issue.node in section_by_name:
        path = f"{section_by_name[issue.node]}.{issue.node}"
    elif issue.code == "invalid_correlation" and issue.message.startswith(
        "correlation["
    ):
        path = issue.message.split(":", 1)[0]
    return ValidationIssue(
        code=issue.code,
        message=issue.message,
        node=issue.node,
        severity=issue.severity,
        path=path,
    )


def _model_settings_from_data(
    data: Mapping[str, Any],
) -> tuple[dict[str, Any], list[ValidationIssue]]:
    issues: list[ValidationIssue] = []
    seed = data.get("seed", 42)
    try:
        validate_seed(seed)
    except InvalidParameterError as exc:
        issues.append(
            ValidationIssue(
                code="invalid_parameter",
                message=f"seed: {exc}",
                path="seed",
            )
        )
    nsim = data.get("nsim", 1000)
    if isinstance(nsim, bool) or not isinstance(nsim, numbers.Integral) or nsim <= 0:
        issues.append(
            ValidationIssue(
                code="invalid_parameter",
                message=f"nsim: must be a positive integer (got {nsim!r}).",
                path="nsim",
            )
        )
    workers = data.get("workers", 1)
    if (
        isinstance(workers, bool)
        or not isinstance(workers, numbers.Integral)
        or int(workers) <= 0
    ):
        issues.append(
            ValidationIssue(
                code="invalid_parameter",
                message=f"workers: must be a positive integer (got {workers!r}).",
                path="workers",
            )
        )
    try:
        sampler = normalize_sampler(data.get("sampling", "monte_carlo"))
    except InvalidParameterError as exc:
        issues.append(
            ValidationIssue(
                code="invalid_parameter",
                message=f"sampling: {exc}",
                path="sampling",
            )
        )
        sampler = normalize_sampler("monte_carlo")
    return {
        "seed": seed,
        "nsim": int(nsim)
        if isinstance(nsim, numbers.Integral) and not isinstance(nsim, bool)
        else 1000,
        "sampling": sampler,
        "workers": (
            int(workers)
            if isinstance(workers, numbers.Integral) and not isinstance(workers, bool)
            else 1
        ),
    }, issues


def _build_model_from_data(
    data: Mapping[str, Any],
) -> tuple[Model | None, ValidationReport]:
    report = ValidationReport()
    section_by_name: dict[str, str] = {}
    for section in _NODE_SECTIONS:
        section_data = data.get(section) or {}
        for name in section_data:
            if name in section_by_name:
                report.add_error(
                    "duplicate_node_name",
                    f"{section}.{name}: node {name!r} is also declared in "
                    f"{section_by_name[name]}.",
                    node=name,
                    path=f"{section}.{name}",
                )
            else:
                section_by_name[name] = section
    if report.has_errors:
        return None, report

    settings, setting_issues = _model_settings_from_data(data)
    report.errors.extend(setting_issues)
    if report.has_errors:
        return None, report

    metadata = copy.deepcopy(data.get("metadata") or {})
    report_settings = copy.deepcopy(data.get("report") or {})
    try:
        model = Model(
            seed=settings["seed"],
            nsim=settings["nsim"],
            metadata=metadata,
            sampling=settings["sampling"],
            workers=settings["workers"],
            report_settings=report_settings,
        )
    except (InvalidParameterError, ModelValidationError, TypeError, ValueError) as exc:
        report.add_error(
            "invalid_model_setting",
            f"Model settings: {exc}",
        )
        return None, report

    for name, spec in (data.get("inputs") or {}).items():
        try:
            model.add_input(
                name,
                copy.deepcopy(spec["value"]),
                spec.get("description", ""),
            )
        except ModelValidationError as exc:
            report.add_error(
                "invalid_node",
                f"inputs.{name}: {exc}",
                node=name,
                path=f"inputs.{name}",
            )

    for name, spec in (data.get("distributions") or {}).items():
        parameters = copy.deepcopy(dict(spec.get("parameters") or {}))
        truncation = spec.get("truncation") or {}
        try:
            distribution = get_distribution(
                spec["type"],
                parameters,
                lower=truncation.get("lower"),
                upper=truncation.get("upper"),
            )
        except (UnknownDistributionError, InvalidParameterError) as exc:
            code = (
                "unknown_distribution"
                if isinstance(exc, UnknownDistributionError)
                else "invalid_parameter"
            )
            report.add_error(
                code,
                f"distributions.{name}: {exc}",
                node=name,
                path=f"distributions.{name}",
            )
            continue
        try:
            model.add_distribution(
                name,
                distribution,
                description=spec.get("description", ""),
            )
        except ModelValidationError as exc:
            report.add_error(
                "invalid_node",
                f"distributions.{name}: {exc}",
                node=name,
                path=f"distributions.{name}",
            )

    for name, spec in (data.get("formulas") or {}).items():
        inputs = spec.get("inputs")
        try:
            model.add_formula(
                name,
                spec["expression"],
                incoming_nodes=inputs,
                description=spec.get("description", ""),
                rowwise=bool(spec.get("rowwise", False)),
            )
        except ModelValidationError as exc:
            report.add_error(
                "invalid_expression",
                f"formulas.{name}: {exc}",
                node=name,
                path=f"formulas.{name}",
            )

    for section, is_output in (("operations", False), ("outputs", True)):
        for name, spec in (data.get(section) or {}).items():
            description = spec.get("description", "")
            rowwise = bool(spec.get("rowwise", False))
            inputs = spec.get("inputs")
            if "expression" in spec:
                try:
                    if is_output:
                        model.add_output_formula(
                            name,
                            spec["expression"],
                            incoming_nodes=inputs,
                            description=description,
                            rowwise=rowwise,
                        )
                    else:
                        model.add_formula(
                            name,
                            spec["expression"],
                            incoming_nodes=inputs,
                            description=description,
                            rowwise=rowwise,
                        )
                except ModelValidationError as exc:
                    report.add_error(
                        "invalid_expression",
                        f"{section}.{name}: {exc}",
                        node=name,
                        path=f"{section}.{name}",
                    )
                continue
            operation_name_value = spec["operation"]
            try:
                get_operation(operation_name_value)
            except UnknownOperationError as exc:
                report.add_error(
                    "unknown_operation",
                    f"{section}.{name}: {exc}",
                    node=name,
                    path=f"{section}.{name}",
                )
                continue
            try:
                if is_output:
                    model.add_output(
                        name,
                        operation_name_value,
                        incoming_nodes=inputs,
                        description=description,
                        rowwise=rowwise,
                    )
                else:
                    model.add_operation(
                        name,
                        operation_name_value,
                        incoming_nodes=inputs,
                        description=description,
                        rowwise=rowwise,
                    )
            except ModelValidationError as exc:
                report.add_error(
                    "invalid_operation",
                    f"{section}.{name}: {exc}",
                    node=name,
                    path=f"{section}.{name}",
                )

    for index, spec in enumerate(data.get("correlations") or []):
        try:
            model.set_correlations(
                tuple(spec["nodes"]),
                copy.deepcopy(spec["matrix"]),
            )
        except (InvalidParameterError, ModelValidationError) as exc:
            report.add_error(
                "invalid_correlation",
                f"correlations[{index}]: {exc}",
                path=f"correlations[{index}]",
            )

    scenarios: dict[str, Scenario] = {}
    for name, spec in (data.get("scenarios") or {}).items():
        scenario_data = copy.deepcopy(dict(spec))
        scenario_data.pop("name", None)
        raw_distributions = scenario_data.get("distributions")
        if isinstance(raw_distributions, Mapping):
            normalized_distributions: dict[str, Any] = {}
            for node, override in raw_distributions.items():
                if (
                    isinstance(override, Mapping)
                    and "type" in override
                    and set(override) != {"distribution"}
                ):
                    normalized_distributions[node] = {"distribution": dict(override)}
                else:
                    normalized_distributions[node] = override
            scenario_data["distributions"] = normalized_distributions
        try:
            scenarios[name] = Scenario.from_dict(scenario_data, name=name)
        except (InvalidParameterError, ModelValidationError, TypeError) as exc:
            report.add_error(
                "invalid_scenario",
                f"scenarios.{name}: {exc}",
                path=f"scenarios.{name}",
            )
    model_report = model.validate()
    report.errors.extend(
        _issue_with_node_path(issue, section_by_name) for issue in model_report.errors
    )
    report.warnings.extend(
        _issue_with_node_path(issue, section_by_name) for issue in model_report.warnings
    )
    resolved_scenarios: dict[str, Scenario] = {}
    if not report.has_errors and scenarios:
        for name, scenario in scenarios.items():
            try:
                resolved = _coerce_scenario(
                    model,
                    scenario,
                    default_name=name,
                )
                _apply_scenario_to_model(model, resolved)
                resolved_scenarios[name] = resolved
            except (InvalidParameterError, ModelValidationError) as exc:
                report.add_error(
                    "invalid_scenario",
                    f"scenarios.{name}: {exc}",
                    path=f"scenarios.{name}",
                )
    if not report.has_errors:
        model.declared_scenarios = resolved_scenarios
    return (None if report.has_errors else model), report


def _parse_model_dict(
    data: Mapping[str, Any],
) -> tuple[Model | None, ValidationReport]:
    report = ValidationReport()
    if not isinstance(data, Mapping):
        report.add_error(
            "schema_validation",
            "$: model document must be a mapping.",
            path="$",
        )
        return None, report
    try:
        migrated = migrate_model_data(data)
    except ModelSchemaError as exc:
        issues = exc.issues or (
            ValidationIssue(
                code="unsupported_format_version",
                message=str(exc),
                path="format_version",
            ),
        )
        report.errors.extend(issues)
        return None, report
    report.errors.extend(_check_json_values(migrated))
    if report.has_errors:
        return None, report
    report.errors.extend(_validate_schema(migrated))
    if report.has_errors:
        return None, report
    return _build_model_from_data(migrated)


def validate_model_dict(data: Mapping[str, Any]) -> ValidationReport:
    """Validate a raw model mapping against the schema and model rules."""
    _, report = _parse_model_dict(data)
    return report


validate_model_data = validate_model_dict


def _read_text(source: Any) -> tuple[str, str]:
    if hasattr(source, "read"):
        text = source.read()
        if isinstance(text, bytes):
            text = text.decode("utf-8")
        return text, str(getattr(source, "name", "<stream>"))
    path = Path(source).expanduser()
    return path.read_text(encoding="utf-8"), str(path)


def load_model(source: Any) -> Model:
    """Load and validate a model from a YAML file path or text stream."""
    try:
        text, name = _read_text(source)
    except OSError as exc:
        raise SerializationError(f"Cannot read model file {source!r}: {exc}") from exc
    try:
        raw = _safe_load_yaml(text)
        model = model_from_dict(raw)
        if not hasattr(source, "read"):
            model._source_path = Path(source).expanduser().resolve()
        return model
    except ModelSchemaError as exc:
        raise ModelSchemaError(
            f"{name}: {exc}",
            issues=exc.issues,
            report=exc.report,
        ) from exc


def loads_model(text: str | bytes) -> Model:
    """Load and validate a model from safe YAML text."""
    raw = _safe_load_yaml(text)
    return model_from_dict(raw)


def validate_model_file(source: Any) -> ValidationReport:
    """Validate a YAML model file and return a collected report."""
    report = ValidationReport()
    try:
        text, _ = _read_text(source)
    except (OSError, UnicodeDecodeError) as exc:
        report.add_error(
            "schema_validation",
            f"Cannot read model file: {exc}",
            path="$",
        )
        return report
    try:
        raw = _safe_load_yaml(text)
    except ModelSchemaError as exc:
        report.errors.extend(
            exc.issues or (ValidationIssue(code="yaml_syntax", message=str(exc)),)
        )
        return report
    return validate_model_dict(raw)


# ---------------------------------------------------------------------------
# Serialization


def _portable_seed(seed: Any) -> int | str:
    if isinstance(seed, (bool, np.bool_)):
        raise SerializationError(
            "Model seed must be an integer or string to serialize."
        )
    if isinstance(seed, numbers.Integral):
        return int(seed)
    if isinstance(seed, str):
        return seed
    raise SerializationError(
        f"Model seed of type {type(seed).__name__} is not portable; use an "
        "integer or string."
    )


def _sampling_to_data(sampler: Sampler) -> str | dict[str, Any]:
    if sampler.method == "monte_carlo":
        return "monte_carlo"
    if sampler.method == "latin_hypercube":
        return "latin_hypercube"
    if sampler.scramble:
        return sampler.method
    return {"method": sampler.method, "scramble": False}


def _legacy_parameters_to_canonical(
    distribution_name: str,
    parameters: Mapping[str, Any],
) -> dict[str, Any]:
    values = copy.deepcopy(dict(parameters))
    if distribution_name == "normal":
        if "loc" in values and "mu" not in values:
            values["mu"] = values.pop("loc")
        if "scale" in values and "sigma" not in values:
            values["sigma"] = values.pop("scale")
    elif distribution_name == "lognormal":
        if "mean" in values and "mu" not in values:
            values["mu"] = values.pop("mean")
    elif distribution_name == "beta":
        if "a" in values and "alpha" not in values:
            values["alpha"] = values.pop("a")
        if "b" in values and "beta" not in values:
            values["beta"] = values.pop("b")
    elif distribution_name == "weibull":
        if "a" in values and "shape" not in values:
            values["shape"] = values.pop("a")
    return values


def _distribution_to_data(name: str, spec) -> dict[str, Any]:
    if isinstance(spec.distribution, Distribution):
        distribution_data = spec.distribution.to_dict()
    else:
        distribution_name = spec.distribution
        if (
            not isinstance(distribution_name, str)
            or distribution_name not in available_distributions()
        ):
            raise SerializationError(
                f"Distribution node {name!r} references distribution "
                f"{distribution_name!r}, which is not registered in the "
                "portable model format."
            )
        raw_parameters = _legacy_parameters_to_canonical(
            distribution_name,
            spec.parameters or {},
        )
        lower = raw_parameters.pop("lower", None)
        upper = raw_parameters.pop("upper", None)
        try:
            distribution = get_distribution(
                distribution_name,
                raw_parameters,
                lower=lower,
                upper=upper,
            )
        except (UnknownDistributionError, InvalidParameterError) as exc:
            raise SerializationError(
                f"Distribution node {name!r} cannot be serialized: {exc}"
            ) from exc
        distribution_data = distribution.to_dict()
    result: dict[str, Any] = {
        "type": distribution_data["type"],
        "parameters": _json_compatible(
            distribution_data.get("parameters") or {},
            context=f"distributions.{name}.parameters",
        ),
    }
    truncation = distribution_data.get("truncation") or {}
    lower = truncation.get("lower")
    upper = truncation.get("upper")
    if lower is not None or upper is not None:
        truncation_data: dict[str, Any] = {}
        if lower is not None:
            truncation_data["lower"] = _json_compatible(
                lower,
                context=f"distributions.{name}.truncation.lower",
            )
        if upper is not None:
            truncation_data["upper"] = _json_compatible(
                upper,
                context=f"distributions.{name}.truncation.upper",
            )
        result["truncation"] = truncation_data
    if spec.description:
        result["description"] = spec.description
    return result


def _formula_to_data(name: str, spec) -> dict[str, Any]:
    result: dict[str, Any] = {"expression": spec.expression_source}
    mapping = spec.incoming_nodes if isinstance(spec.incoming_nodes, Mapping) else None
    if mapping:
        overrides = {
            str(variable): str(source)
            for variable, source in mapping.items()
            if variable != source
        }
        if overrides:
            result["inputs"] = overrides
    if spec.description:
        result["description"] = spec.description
    if spec.rowwise:
        result["rowwise"] = True
    return result


def _registered_operation_name(name: str, spec) -> str:
    resolved = spec.operation_name
    if resolved is None:
        resolved = operation_name(spec.operation)
    if resolved is None:
        raise SerializationError(
            f"Node {name!r} uses an unregistered Python callable; register it "
            "with @operation so it can be referenced by name in YAML."
        )
    try:
        get_operation(resolved)
    except UnknownOperationError as exc:
        raise SerializationError(
            f"Node {name!r} references operation {resolved!r} which is not registered."
        ) from exc
    return resolved


def _operation_to_data(name: str, spec) -> dict[str, Any]:
    result: dict[str, Any] = {
        "operation": _registered_operation_name(name, spec),
    }
    incoming = spec.incoming_nodes
    if isinstance(incoming, Mapping):
        if incoming:
            result["inputs"] = {
                str(parameter): str(source) for parameter, source in incoming.items()
            }
    elif incoming is not None:
        sequence = list(incoming)
        if sequence:
            result["inputs"] = [str(source) for source in sequence]
    if spec.description:
        result["description"] = spec.description
    if spec.rowwise:
        result["rowwise"] = True
    return result


def _scenario_to_data(name: str, scenario: Any) -> dict[str, Any]:
    if isinstance(scenario, Scenario):
        data = scenario.to_dict()
    elif isinstance(scenario, Mapping):
        data = Scenario.from_dict(scenario, name=name).to_dict()
    else:
        raise SerializationError(f"Scenario {name!r} must be a Scenario or mapping.")
    data.pop("name", None)
    if not data.get("inputs"):
        data.pop("inputs", None)
    if not data.get("distributions"):
        data.pop("distributions", None)
    if not data.get("settings"):
        data.pop("settings", None)
    if data.get("weight", 1.0) == 1.0:
        data.pop("weight", None)
    if not data.get("description"):
        data.pop("description", None)
    if not data.get("metadata"):
        data.pop("metadata", None)
    if not data.get("overrides"):
        data.pop("overrides", None)
    raw_distributions = data.get("distributions")
    if isinstance(raw_distributions, Mapping):
        normalized_distributions: dict[str, Any] = {}
        for node, override in raw_distributions.items():
            if isinstance(override, Mapping):
                if "type" in override and set(override) != {"distribution"}:
                    try:
                        spec = distribution_from_dict(override).to_dict()
                    except (InvalidParameterError, TypeError, ValueError) as exc:
                        raise SerializationError(
                            f"Scenario {name!r} distribution override for node "
                            f"{node!r} is invalid: {exc}"
                        ) from exc
                    normalized_distributions[node] = {"distribution": spec}
                    continue
                if set(override) == {"distribution"} and isinstance(
                    override.get("distribution"), Mapping
                ):
                    try:
                        spec = distribution_from_dict(
                            override["distribution"]
                        ).to_dict()
                    except (InvalidParameterError, TypeError, ValueError) as exc:
                        raise SerializationError(
                            f"Scenario {name!r} distribution override for node "
                            f"{node!r} is invalid: {exc}"
                        ) from exc
                    normalized_distributions[node] = {"distribution": spec}
                    continue
            normalized_distributions[node] = override
        data["distributions"] = normalized_distributions
    return _json_compatible(data, context=f"scenarios.{name}")


def model_to_dict(model: Model) -> dict[str, Any]:
    """Serialize a model to the versioned portable model dictionary."""
    if not hasattr(model, "_nodes") or not hasattr(model, "validate"):
        raise SerializationError("model_to_dict expects a Model instance.")
    report = model.validate()
    if report.has_errors:
        message = "\n".join(issue.message for issue in report.errors)
        raise ModelSchemaError(
            f"Cannot serialize invalid model:\n{message}",
            issues=tuple(report.errors),
            report=report,
        )
    data: dict[str, Any] = {"format_version": MODEL_FORMAT_VERSION}
    metadata = _json_compatible(model.metadata, context="metadata")
    if metadata:
        data["metadata"] = metadata
    data["seed"] = _portable_seed(model.seed)
    data["nsim"] = int(model.nsim)
    data["sampling"] = _sampling_to_data(model.sampler)
    if int(model.workers) != 1:
        data["workers"] = int(model.workers)

    sections: dict[str, dict[str, Any]] = {section: {} for section in _NODE_SECTIONS}
    for name, spec in model._nodes.items():
        if spec.node_type == "input":
            entry: dict[str, Any] = {
                "value": _json_compatible(
                    spec.value,
                    context=f"inputs.{name}.value",
                )
            }
            if spec.description:
                entry["description"] = spec.description
            sections["inputs"][name] = entry
        elif spec.node_type == "distribution":
            sections["distributions"][name] = _distribution_to_data(name, spec)
        elif spec.node_type == "operation":
            if (
                spec.expression_source is not None
                or spec.expression is not None
                or spec.expression_error is not None
            ):
                sections["formulas"][name] = _formula_to_data(name, spec)
            else:
                sections["operations"][name] = _operation_to_data(name, spec)
        elif spec.node_type == "output":
            if (
                spec.expression_source is not None
                or spec.expression is not None
                or spec.expression_error is not None
            ):
                sections["outputs"][name] = _formula_to_data(name, spec)
            else:
                sections["outputs"][name] = _operation_to_data(name, spec)
        else:  # pragma: no cover - defensive
            raise SerializationError(
                f"Node {name!r} has unsupported node type {spec.node_type!r}."
            )
    for section, values in sections.items():
        if values:
            data[section] = values

    if model._correlations:
        data["correlations"] = [
            {
                "nodes": [str(node) for node in node_names],
                "matrix": _json_compatible(
                    np.asarray(matrix, dtype=float).tolist(),
                    context=f"correlations[{index}].matrix",
                ),
            }
            for index, (node_names, matrix) in enumerate(model._correlations)
        ]

    declared_scenarios = getattr(model, "declared_scenarios", {}) or {}
    if declared_scenarios:
        serialized_scenarios: dict[str, Any] = {}
        for name, scenario in declared_scenarios.items():
            scenario_name = str(name)
            try:
                resolved_scenario = _coerce_scenario(
                    model,
                    scenario,
                    default_name=scenario_name,
                )
                _apply_scenario_to_model(model, resolved_scenario)
            except (InvalidParameterError, ModelValidationError) as exc:
                raise SerializationError(
                    f"Scenario {scenario_name!r} cannot be serialized: {exc}"
                ) from exc
            serialized_scenarios[scenario_name] = _scenario_to_data(
                scenario_name,
                resolved_scenario,
            )
        data["scenarios"] = serialized_scenarios
    report_settings = getattr(model, "report_settings", {}) or {}
    if report_settings:
        data["report"] = _json_compatible(
            report_settings,
            context="report",
        )

    issues = _check_json_values(data)
    if not issues:
        issues = _validate_schema(data)
    if issues:
        raise ModelSchemaError(
            "Model cannot be represented by the portable model schema:\n"
            + "\n".join(issue.message for issue in issues),
            issues=tuple(issues),
        )
    return data


def model_from_dict(data: Mapping[str, Any]) -> Model:
    """Build and validate a model from a portable model dictionary."""
    model, report = _parse_model_dict(data)
    if model is None:
        message = "\n".join(str(issue) for issue in report.errors) or (
            "Invalid model document."
        )
        raise ModelSchemaError(
            message,
            issues=tuple(report.errors),
            report=report,
        )
    return model


def _canonicalize_value(value: Any, *, path: str = "$") -> Any:
    if value is None or isinstance(value, bool) or isinstance(value, str):
        return value
    if isinstance(value, numbers.Integral) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, numbers.Real) and not isinstance(value, bool):
        number = float(value)
        if not math.isfinite(number):
            raise SerializationError(
                f"{path}: canonical model data must contain finite numbers."
            )
        if number == 0.0:
            return 0
        if number.is_integer() and abs(number) <= 2**53:
            return int(number)
        return number
    if isinstance(value, Mapping):
        for key in value:
            if not isinstance(key, str):
                raise SerializationError(
                    f"{path}: canonical model mappings must have string keys."
                )
        return {
            key: _canonicalize_value(value[key], path=f"{path}.{key}")
            for key in sorted(value)
        }
    if isinstance(value, (list, tuple)):
        return [
            _canonicalize_value(item, path=f"{path}[{index}]")
            for index, item in enumerate(value)
        ]
    raise SerializationError(
        f"{path}: value of type {type(value).__name__} cannot be hashed "
        "as canonical model data."
    )


def _canonical_correlation_group(group: Mapping[str, Any]) -> dict[str, Any]:
    nodes = list(group.get("nodes") or [])
    matrix = group.get("matrix") or []
    order = sorted(range(len(nodes)), key=lambda index: str(nodes[index]))
    sorted_nodes = [str(nodes[index]) for index in order]
    try:
        canonical_matrix = [[matrix[row][column] for column in order] for row in order]
    except (IndexError, TypeError):
        canonical_matrix = matrix
    result = {
        key: value for key, value in group.items() if key not in {"nodes", "matrix"}
    }
    result["nodes"] = sorted_nodes
    result["matrix"] = canonical_matrix
    return result


def canonical_model_dict(model: Model) -> dict[str, Any]:
    """Return the canonical, order-independent mapping for a model.

    The canonical mapping is derived from the versioned portable
    representation and recursively sorts mapping keys, normalizes numeric
    representations, sorts independent correlation-group blocks, and
    canonicalizes correlation node ordering (with matching matrix row/column
    permutation). It is the input to :func:`canonical_model_json` and
    :func:`model_hash`.
    """
    data = model_to_dict(model)
    if isinstance(data.get("correlations"), list):
        groups = [_canonical_correlation_group(group) for group in data["correlations"]]
        groups.sort(
            key=lambda group: json.dumps(
                _canonicalize_value(group),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            )
        )
        data["correlations"] = groups
    return _canonicalize_value(data)


def canonical_model_json(model: Model, *, ensure_ascii: bool = False) -> str:
    """Return canonical compact JSON text for a model."""
    canonical = canonical_model_dict(model)
    return json.dumps(
        canonical,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=ensure_ascii,
        allow_nan=False,
    )


def model_hash(model: Model, *, algorithm: str = MODEL_HASH_ALGORITHM) -> str:
    """Return the canonical hexadecimal hash of a model.

    Parameters
    ----------
    model : Model
        Model to hash using its complete versioned portable representation,
        including schema version, inputs, distributions, formulas,
        operations, outputs, correlations, scenarios, settings and metadata.
    algorithm : str, default "sha256"
        Any hashlib-supported algorithm name.

    Returns
    -------
    str
        Lowercase hexadecimal digest.
    """
    if not isinstance(algorithm, str) or not algorithm.strip():
        raise SerializationError("Hash algorithm must be a non-empty string.")
    name = algorithm.strip().lower()
    try:
        digest = hashlib.new(name)
    except ValueError as exc:
        raise SerializationError(
            f"Unsupported model hash algorithm {algorithm!r}."
        ) from exc
    digest.update(canonical_model_json(model).encode("utf-8"))
    return digest.hexdigest()


canonical_model_hash = model_hash


def dumps_model(model: Model) -> str:
    """Serialize a model to deterministic, human-readable YAML text."""
    data = model_to_dict(model)
    return yaml.safe_dump(
        _yaml_safe_value(data),
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        indent=2,
        width=120,
    )


def dump_model(model: Model, target: Any) -> Any:
    """Write a model to an explicit path or writable text stream."""
    text = dumps_model(model)
    if hasattr(target, "write"):
        target.write(text)
        return target
    path = Path(target).expanduser()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    model._source_path = path.resolve()
    return path
