"""Shared model DAG representation, deterministic layout and renderers.

The module provides one JSON-safe graph payload (:class:`ModelDAG`), a
deterministic left-to-right layered layout and four dependency-light
renderers:

- friendly Unicode and ASCII terminal views;
- Mermaid ``flowchart`` source;
- standalone accessible SVG;
- raster PNG rendered with Matplotlib.

The Workbench DAG preview consumes this payload and its node coordinates; the
CLI graph command and report pipelines can build on the same representation so
node shapes, badges, labels and edge routing stay consistent everywhere. No
Graphviz or other external binary is required.
"""

from __future__ import annotations

import copy
import io
import json
import math
import numbers
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any
from xml.sax.saxutils import escape as _xml_escape

from .distributions import Distribution
from .exceptions import InvalidParameterError
from .model import Model
from .operations import operation_name
from .reproducibility import _strict_json_value
from .validation import ValidationIssue, ValidationReport

__all__ = [
    "ModelDAG",
    "ModelDAGEdge",
    "ModelDAGNode",
    "build_model_dag",
    "diff_model_dags",
    "render_model_dag",
]

DAG_NODE_WIDTH = 288.0
DAG_NODE_HEIGHT = 120.0
DAG_COLUMN_GAP = 104.0
DAG_ROW_GAP = 32.0
DAG_PADDING_X = 40.0
DAG_PADDING_Y = 40.0
_DAG_MIN_WIDTH = 600.0
_DAG_MIN_HEIGHT = 300.0

_FORMULA_SLANT = 16.0
_NODE_TYPE_LABELS = {
    "input": "Input",
    "distribution": "Distribution",
    "formula": "Formula",
    "operation": "Operation",
    "output": "Output",
    "missing": "Missing reference",
}
_NODE_TYPE_SHAPES = {
    "input": "rectangle",
    "distribution": "hexagon",
    "formula": "parallelogram",
    "operation": "rounded_rectangle",
    "output": "stadium",
    "missing": "dashed_rectangle",
}
_CORE_METADATA_KEYS = {
    "title",
    "name",
    "subtitle",
    "description",
    "units",
    "authors",
    "author",
    "organization",
    "company",
    "institution",
}
_NODE_SECTION_PREFIXES = {
    "inputs",
    "distributions",
    "formulas",
    "operations",
    "outputs",
}
_SUPPORTED_FORMATS = ("ascii", "mermaid", "png", "svg", "unicode")
_FORMAT_ALIASES = {
    "ascii": "ascii",
    "text": "unicode",
    "unicode": "unicode",
    "term": "unicode",
    "terminal": "unicode",
    "mermaid": "mermaid",
    "mmd": "mermaid",
    "svg": "svg",
    "png": "png",
}

_THEMES: dict[str, dict[str, Any]] = {
    "light": {
        "background": "#f8fafc",
        "panel": "#ffffff",
        "text": "#0f172a",
        "muted": "#64748b",
        "edge": "#64748b",
        "error": "#dc2626",
        "warning": "#d97706",
        "grid": "#cbd5e1",
        "diff": {
            "added": "#16a34a",
            "removed": "#dc2626",
            "changed": "#d97706",
            "unchanged": "#64748b",
        },
        "kinds": {
            "input": {
                "stroke": "#2563eb",
                "fill": "#eff6ff",
                "text": "#1e3a8a",
            },
            "distribution": {
                "stroke": "#7c3aed",
                "fill": "#f5f3ff",
                "text": "#5b21b6",
            },
            "formula": {
                "stroke": "#0d9488",
                "fill": "#f0fdfa",
                "text": "#115e59",
            },
            "operation": {
                "stroke": "#4f46e5",
                "fill": "#eef2ff",
                "text": "#3730a3",
            },
            "output": {
                "stroke": "#ea580c",
                "fill": "#fff7ed",
                "text": "#9a3412",
            },
            "missing": {
                "stroke": "#dc2626",
                "fill": "#fef2f2",
                "text": "#991b1b",
            },
        },
    },
    "dark": {
        "background": "#0f172a",
        "panel": "#111827",
        "text": "#e2e8f0",
        "muted": "#94a3b8",
        "edge": "#94a3b8",
        "error": "#f87171",
        "warning": "#fbbf24",
        "grid": "#334155",
        "diff": {
            "added": "#4ade80",
            "removed": "#f87171",
            "changed": "#fbbf24",
            "unchanged": "#94a3b8",
        },
        "kinds": {
            "input": {
                "stroke": "#60a5fa",
                "fill": "#172554",
                "text": "#dbeafe",
            },
            "distribution": {
                "stroke": "#c084fc",
                "fill": "#2e1065",
                "text": "#ede9fe",
            },
            "formula": {
                "stroke": "#2dd4bf",
                "fill": "#134e4a",
                "text": "#ccfbf1",
            },
            "operation": {
                "stroke": "#818cf8",
                "fill": "#1e1b4b",
                "text": "#e0e7ff",
            },
            "output": {
                "stroke": "#fb923c",
                "fill": "#431407",
                "text": "#ffedd5",
            },
            "missing": {
                "stroke": "#f87171",
                "fill": "#450a0a",
                "text": "#fee2e2",
            },
        },
    },
    "brand": {
        "background": "#fffaf5",
        "panel": "#ffffff",
        "text": "#05071e",
        "muted": "#675f57",
        "edge": "#64748b",
        "error": "#dc2626",
        "warning": "#d97706",
        "grid": "#ef3332",
        "diff": {
            "added": "#16a34a",
            "removed": "#dc2626",
            "changed": "#d97706",
            "unchanged": "#64748b",
        },
        "kinds": {
            "input": {
                "stroke": "#1d4ed8",
                "fill": "#eff6ff",
                "text": "#1e3a8a",
            },
            "distribution": {
                "stroke": "#7c3aed",
                "fill": "#f5f3ff",
                "text": "#5b21b6",
            },
            "formula": {
                "stroke": "#0f766e",
                "fill": "#f0fdfa",
                "text": "#115e59",
            },
            "operation": {
                "stroke": "#4f46e5",
                "fill": "#eef2ff",
                "text": "#3730a3",
            },
            "output": {
                "stroke": "#fe9506",
                "fill": "#fff7ed",
                "text": "#9a3412",
            },
            "missing": {
                "stroke": "#dc2626",
                "fill": "#fef2f2",
                "text": "#991b1b",
            },
        },
    },
}

_LEGEND: tuple[dict[str, str], ...] = (
    *(
        {
            "group": "node",
            "key": key,
            "label": _NODE_TYPE_LABELS[key],
            "shape": _NODE_TYPE_SHAPES[key],
        }
        for key in (
            "input",
            "distribution",
            "formula",
            "operation",
            "output",
            "missing",
        )
    ),
    {"group": "badge", "key": "rowwise", "label": "Row-wise", "shape": "badge"},
    {"group": "badge", "key": "output", "label": "Output", "shape": "badge"},
    {"group": "badge", "key": "error", "label": "Error", "shape": "badge"},
    {"group": "badge", "key": "warning", "label": "Warning", "shape": "badge"},
    {
        "group": "edge",
        "key": "invalid",
        "label": "Invalid / cycle edge",
        "shape": "dashed_arrow",
    },
)


def _json_safe(value: Any) -> Any:
    """Convert arbitrary node payload values to strict JSON-safe data."""
    try:
        return _strict_json_value(copy.deepcopy(value))
    except Exception:  # pragma: no cover - defensive fallback for exotic values
        return str(value)


def _format_number(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if isinstance(value, numbers.Real):
        number = float(value)
        if math.isnan(number):
            return "NaN"
        if math.isinf(number):
            return "Infinity" if number > 0 else "-Infinity"
        if number.is_integer():
            return str(int(number))
        return f"{number:.6g}"
    return str(value)


def _format_scalar(value: Any) -> str:
    if value is None:
        return "none"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, numbers.Real):
        return _format_number(value)
    if isinstance(value, str):
        return repr(value) if not value else value
    if isinstance(value, Mapping):
        items = sorted(
            ((str(key), item) for key, item in value.items()), key=lambda x: x[0]
        )
        inner = ", ".join(f"{key}: {_format_scalar(item)}" for key, item in items)
        return "{" + inner + "}"
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return "[" + ", ".join(_format_scalar(item) for item in value) + "]"
    return str(value)


def _format_mapping(mapping: Mapping[str, Any]) -> str:
    items = sorted(
        ((str(key), item) for key, item in mapping.items()), key=lambda x: x[0]
    )
    return ", ".join(f"{key}={_format_scalar(item)}" for key, item in items)


def _distribution_details(spec: Any) -> tuple[str, dict[str, Any], dict[str, Any]]:
    distribution = getattr(spec, "distribution", None)
    if isinstance(distribution, Distribution):
        data = distribution.to_dict()
        parameters = copy.deepcopy(dict(data.get("parameters") or {}))
        raw_truncation = dict(data.get("truncation") or {})
        truncation = {
            key: raw_truncation[key]
            for key in ("lower", "upper")
            if raw_truncation.get(key) is not None
        }
        return str(data.get("type") or distribution.kind), parameters, truncation
    distribution_type = str(distribution)
    parameters = copy.deepcopy(dict(getattr(spec, "parameters", {}) or {}))
    lower = parameters.pop("lower", None)
    upper = parameters.pop("upper", None)
    truncation = {}
    if lower is not None:
        truncation["lower"] = lower
    if upper is not None:
        truncation["upper"] = upper
    return distribution_type, parameters, truncation


def _is_expression_spec(spec: Any) -> bool:
    return (
        getattr(spec, "expression_source", None) is not None
        or getattr(spec, "expression", None) is not None
        or getattr(spec, "expression_error", None) is not None
    )


def _node_dependencies(spec: Any) -> tuple[str, ...]:
    incoming = getattr(spec, "incoming_nodes", None)
    if incoming is None:
        return ()
    if isinstance(incoming, Mapping):
        result: list[str] = []
        for source in incoming.values():
            value = str(source)
            if value not in result:
                result.append(value)
        return tuple(result)
    if isinstance(incoming, str):
        return (incoming,)
    return tuple(str(item) for item in incoming)


def _normalize_inputs(spec: Any) -> dict[str, str] | tuple[str, ...] | None:
    incoming = getattr(spec, "incoming_nodes", None)
    if incoming is None:
        return None
    if isinstance(incoming, Mapping):
        return {str(key): str(value) for key, value in incoming.items()}
    if isinstance(incoming, str):
        return (incoming,)
    return tuple(str(item) for item in incoming)


def _operation_label(spec: Any) -> str | None:
    name = getattr(spec, "operation_name", None)
    if name:
        return str(name)
    operation = getattr(spec, "operation", None)
    if operation is not None:
        registered = operation_name(operation)
        if registered:
            return registered
        function_name = getattr(operation, "__name__", None)
        if function_name:
            return str(function_name)
        return "custom"
    return None


def _node_summary(
    *,
    node_type: str,
    value: Any,
    distribution_type: str | None,
    parameters: Mapping[str, Any],
    truncation: Mapping[str, Any],
    expression: str | None,
    operation: str | None,
    inputs: dict[str, str] | tuple[str, ...] | None,
    is_missing: bool,
) -> str:
    if is_missing:
        return "Missing dependency referenced by a node"
    if node_type == "input":
        return _format_scalar(value)
    if node_type == "distribution":
        name = distribution_type or "distribution"
        inner = _format_mapping(parameters)
        summary = f"{name}({inner})" if inner else f"{name}()"
        if truncation:
            bounds: list[str] = []
            if "lower" in truncation:
                bounds.append(f"lower={_format_scalar(truncation['lower'])}")
            if "upper" in truncation:
                bounds.append(f"upper={_format_scalar(truncation['upper'])}")
            summary += f"[{', '.join(bounds)}]"
        return summary
    if node_type == "formula":
        return str(expression or "")
    if node_type in {"operation", "output"}:
        if expression is not None:
            return str(expression)
        name = operation or "operation"
        if isinstance(inputs, Mapping):
            args = ", ".join(
                f"{key}={value}"
                for key, value in sorted(
                    ((str(key), str(item)) for key, item in inputs.items()),
                    key=lambda item: item[0],
                )
            )
        elif isinstance(inputs, Sequence) and not isinstance(inputs, (str, bytes)):
            args = ", ".join(str(item) for item in inputs)
        else:
            args = ""
        return f"{name}({args})"
    return ""


def _issue_payload(issue: ValidationIssue) -> dict[str, Any]:
    return {
        "code": str(issue.code),
        "message": str(issue.message),
        "node": None if issue.node is None else str(issue.node),
        "path": None if issue.path is None else str(issue.path),
        "severity": str(issue.severity),
    }


def _node_issue_map(
    report: ValidationReport | None,
) -> dict[str, list[ValidationIssue]]:
    issues: dict[str, list[ValidationIssue]] = {}
    if report is None:
        return issues
    for issue in (*report.errors, *report.warnings):
        node = issue.node
        if not node and issue.path:
            parts = str(issue.path).split(".")
            if len(parts) >= 2 and parts[0] in _NODE_SECTION_PREFIXES:
                node = parts[1]
        if node:
            issues.setdefault(str(node), []).append(issue)
    return issues


def _cycle_edges(
    model: Model, dependency_map: Mapping[str, Sequence[str]]
) -> set[tuple[str, str]]:
    states: dict[str, int] = {name: 0 for name in model._nodes}
    cycle_edges: set[tuple[str, str]] = set()
    for start in model._nodes:
        if states[start] != 0:
            continue
        states[start] = 1
        path = [start]
        frames: list[tuple[str, Any]] = [(start, iter(dependency_map.get(start, ())))]
        while frames:
            name, iterator = frames[-1]
            try:
                dependency = next(iterator)
            except StopIteration:
                states[name] = 2
                path.pop()
                frames.pop()
                continue
            if dependency not in model._nodes:
                continue
            if states.get(dependency, 0) == 0:
                states[dependency] = 1
                path.append(dependency)
                frames.append((dependency, iter(dependency_map.get(dependency, ()))))
            elif states.get(dependency) == 1:
                start_index = path.index(dependency)
                cycle_nodes = set(path[start_index:])
                for node_name in cycle_nodes:
                    for dep in dependency_map.get(node_name, ()):
                        if dep in cycle_nodes:
                            cycle_edges.add((dep, node_name))
    return cycle_edges


def _compute_layers(
    all_names: Sequence[str],
    dependency_map: Mapping[str, Sequence[str]],
) -> dict[str, int]:
    names = set(all_names)
    layers: dict[str, int] = {}
    state: dict[str, int] = {}

    for start in all_names:
        if state.get(start) == 2:
            continue
        state[start] = 1
        frames: list[dict[str, Any]] = [
            {
                "name": start,
                "iterator": iter(
                    str(dep)
                    for dep in dependency_map.get(start, ())
                    if str(dep) in names
                ),
                "deps": [],
            }
        ]
        while frames:
            frame = frames[-1]
            try:
                dependency = next(frame["iterator"])
            except StopIteration:
                deps = frame["deps"]
                layer = 0 if not deps else 1 + max(deps)
                name = frame["name"]
                layers[name] = layer
                state[name] = 2
                frames.pop()
                if frames:
                    frames[-1]["deps"].append(layer)
                continue
            if dependency == frame["name"]:
                continue
            dep_state = state.get(dependency, 0)
            if dep_state == 0:
                state[dependency] = 1
                frames.append(
                    {
                        "name": dependency,
                        "iterator": iter(
                            str(dep)
                            for dep in dependency_map.get(dependency, ())
                            if str(dep) in names
                        ),
                        "deps": [],
                    }
                )
            elif dep_state == 2:
                frame["deps"].append(layers[dependency])
            # dep_state == 1 is a back-edge in a cycle; skip it so layout
            # remains finite while the edge is flagged separately.

    for name in all_names:
        layers.setdefault(name, 0)
    return layers


def _node_port_inset(node_type: str) -> float:
    return _FORMULA_SLANT / 2.0 if node_type == "formula" else 0.0


def _port_offset(index: int, count: int, extent: float) -> float:
    if count <= 1:
        return 0.0
    span = min(max(extent - 36.0, 0.0), max(16.0, (count - 1) * 14.0))
    if span <= 0:
        return 0.0
    return -span / 2.0 + span * index / (count - 1)


def _format_coord(value: float) -> str:
    text = f"{float(value):.2f}"
    text = text.rstrip("0").rstrip(".")
    return "0" if text in {"-0", ""} else text


def _edge_geometry(
    source: "ModelDAGNode",
    target: "ModelDAGNode",
    *,
    source_index: int,
    source_count: int,
    target_index: int,
    target_count: int,
) -> tuple[str, float, float]:
    if source.id == target.id:
        y = source.y
        sx = source.x + source.width * 0.62
        sy = y
        tx = source.x + source.width * 0.86
        ty = y
        c1x, c1y = sx, y - 58.0
        c2x, c2y = tx, y - 58.0
        label_x = (sx + tx) / 2.0
        label_y = y - 32.0
    elif target.x >= source.x + source.width:
        inset_source = _node_port_inset(source.node_type)
        inset_target = _node_port_inset(target.node_type)
        sx = source.x + source.width - inset_source
        sy = (
            source.y
            + source.height / 2.0
            + _port_offset(source_index, source_count, source.height)
        )
        tx = target.x + inset_target
        ty = (
            target.y
            + target.height / 2.0
            + _port_offset(target_index, target_count, target.height)
        )
        span = max(48.0, (tx - sx) * 0.45)
        c1x, c1y = sx + span, sy
        c2x, c2y = tx - span, ty
        label_x = (sx + tx) / 2.0
        label_y = (sy + ty) / 2.0 - 8.0
    else:
        # Back/cycle edge routed below the involved nodes.
        if target.x == source.x and target.id != source.id:
            sx = (
                source.x
                + source.width / 2.0
                + _port_offset(source_index, source_count, source.width)
            )
            tx = (
                target.x
                + target.width / 2.0
                + _port_offset(target_index, target_count, target.width)
            )
        else:
            sx = source.x + source.width / 2.0
            tx = target.x + target.width / 2.0
        sy = source.y + source.height
        ty = target.y + target.height
        cy = max(sy, ty) + 58.0
        c1x, c1y = sx, cy
        c2x, c2y = tx, cy
        label_x = (sx + tx) / 2.0
        label_y = max(sy, ty) + 28.0
    path = (
        "M "
        f"{_format_coord(sx)} {_format_coord(sy)} "
        "C "
        f"{_format_coord(c1x)} {_format_coord(c1y)}, "
        f"{_format_coord(c2x)} {_format_coord(c2y)}, "
        f"{_format_coord(tx)} {_format_coord(ty)}"
    )
    return path, label_x, label_y


@dataclass(frozen=True)
class ModelDAGNode:
    """One model node positioned in the deterministic DAG layout.

    The first fields mirror the historical :class:`ModelGraphNode` payload
    for compatibility with existing Workbench clients. Additional fields
    expose node type, parameters, formulas, operation mappings, rowwise and
    output flags, units, summaries and validation details.
    """

    id: str
    name: str
    node_type: str
    description: str = ""
    x: float = 0.0
    y: float = 0.0
    has_error: bool = False
    has_warning: bool = False
    issue_codes: tuple[str, ...] = ()
    is_missing: bool = False
    width: float = DAG_NODE_WIDTH
    height: float = DAG_NODE_HEIGHT
    layer: int = 0
    order: int = 0
    issues: tuple[dict[str, Any], ...] = ()
    is_output: bool = False
    rowwise: bool = False
    value: Any = None
    distribution_type: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    truncation: dict[str, Any] = field(default_factory=dict)
    expression: str | None = None
    operation: str | None = None
    inputs: dict[str, str] | tuple[str, ...] | None = None
    dependencies: tuple[str, ...] = ()
    summary: str = ""
    unit: str | None = None
    diff_status: str = "unchanged"
    diff_fields: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return a strict JSON-safe dictionary representation."""
        inputs: Any
        if isinstance(self.inputs, Mapping):
            inputs = {str(key): str(value) for key, value in self.inputs.items()}
        elif self.inputs is None:
            inputs = None
        else:
            inputs = [str(item) for item in self.inputs]
        return _json_safe(
            {
                "id": self.id,
                "name": self.name,
                "node_type": self.node_type,
                "description": self.description,
                "x": self.x,
                "y": self.y,
                "width": self.width,
                "height": self.height,
                "layer": self.layer,
                "order": self.order,
                "has_error": self.has_error,
                "has_warning": self.has_warning,
                "issue_codes": list(self.issue_codes),
                "issues": [copy.deepcopy(item) for item in self.issues],
                "is_missing": self.is_missing,
                "is_output": self.is_output,
                "rowwise": self.rowwise,
                "value": self.value,
                "distribution_type": self.distribution_type,
                "parameters": dict(self.parameters),
                "truncation": dict(self.truncation),
                "expression": self.expression,
                "operation": self.operation,
                "inputs": inputs,
                "dependencies": list(self.dependencies),
                "summary": self.summary,
                "unit": self.unit,
                "diff_status": self.diff_status,
                "diff_fields": list(self.diff_fields),
            }
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ModelDAGNode":
        """Reconstruct a node payload from :meth:`to_dict` output."""
        if not isinstance(data, Mapping):
            raise InvalidParameterError("DAG node payload must be a mapping.")
        inputs_raw = data.get("inputs")
        if isinstance(inputs_raw, Mapping):
            inputs: dict[str, str] | tuple[str, ...] | None = {
                str(key): str(value) for key, value in inputs_raw.items()
            }
        elif isinstance(inputs_raw, Sequence) and not isinstance(
            inputs_raw, (str, bytes, bytearray)
        ):
            inputs = tuple(str(item) for item in inputs_raw)
        elif inputs_raw is None:
            inputs = None
        else:
            raise InvalidParameterError("DAG node 'inputs' must be a mapping or list.")
        issues_raw = data.get("issues") or ()
        return cls(
            id=str(data.get("id", data.get("name", ""))),
            name=str(data.get("name", data.get("id", ""))),
            node_type=str(data.get("node_type", "operation")),
            description=str(data.get("description", "") or ""),
            x=float(data.get("x", 0.0) or 0.0),
            y=float(data.get("y", 0.0) or 0.0),
            has_error=bool(data.get("has_error", False)),
            has_warning=bool(data.get("has_warning", False)),
            issue_codes=tuple(str(item) for item in data.get("issue_codes") or ()),
            is_missing=bool(data.get("is_missing", False)),
            width=float(data.get("width", DAG_NODE_WIDTH) or DAG_NODE_WIDTH),
            height=float(data.get("height", DAG_NODE_HEIGHT) or DAG_NODE_HEIGHT),
            layer=int(data.get("layer", 0) or 0),
            order=int(data.get("order", 0) or 0),
            issues=tuple(
                dict(item) for item in issues_raw if isinstance(item, Mapping)
            ),
            is_output=bool(data.get("is_output", data.get("node_type") == "output")),
            rowwise=bool(data.get("rowwise", False)),
            value=copy.deepcopy(data.get("value")),
            distribution_type=(
                None
                if data.get("distribution_type") is None
                else str(data.get("distribution_type"))
            ),
            parameters=dict(data.get("parameters") or {}),
            truncation=dict(data.get("truncation") or {}),
            expression=(
                None if data.get("expression") is None else str(data.get("expression"))
            ),
            operation=(
                None if data.get("operation") is None else str(data.get("operation"))
            ),
            inputs=inputs,
            dependencies=tuple(str(item) for item in data.get("dependencies") or ()),
            summary=str(data.get("summary", "") or ""),
            unit=None if data.get("unit") is None else str(data.get("unit")),
            diff_status=str(data.get("diff_status", "unchanged") or "unchanged"),
            diff_fields=tuple(str(item) for item in data.get("diff_fields") or ()),
        )


@dataclass(frozen=True)
class ModelDAGEdge:
    """One dependency edge with deterministic routed path coordinates."""

    id: str
    source: str
    target: str
    label: str = ""
    invalid: bool = False
    cycle: bool = False
    path: str = ""
    label_x: float = 0.0
    label_y: float = 0.0
    diff_status: str = "unchanged"
    diff_fields: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return a strict JSON-safe dictionary representation."""
        return _json_safe(
            {
                "id": self.id,
                "source": self.source,
                "target": self.target,
                "label": self.label,
                "invalid": self.invalid,
                "cycle": self.cycle,
                "path": self.path,
                "label_x": self.label_x,
                "label_y": self.label_y,
                "diff_status": self.diff_status,
                "diff_fields": list(self.diff_fields),
            }
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ModelDAGEdge":
        """Reconstruct an edge payload from :meth:`to_dict` output."""
        if not isinstance(data, Mapping):
            raise InvalidParameterError("DAG edge payload must be a mapping.")
        return cls(
            id=str(data.get("id", "")),
            source=str(data.get("source", "")),
            target=str(data.get("target", "")),
            label=str(data.get("label", "") or ""),
            invalid=bool(data.get("invalid", False)),
            cycle=bool(data.get("cycle", False)),
            path=str(data.get("path", "") or ""),
            label_x=float(data.get("label_x", 0.0) or 0.0),
            label_y=float(data.get("label_y", 0.0) or 0.0),
            diff_status=str(data.get("diff_status", "unchanged") or "unchanged"),
            diff_fields=tuple(str(item) for item in data.get("diff_fields") or ()),
        )


@dataclass(frozen=True)
class ModelDAG:
    """Shared deterministic model DAG payload used by renderers and the UI.

    Attributes
    ----------
    nodes, edges : tuple
        Ordered node and edge payloads in model declaration order.
    width, height : float
        Diagram canvas size in layout units.
    error_count, warning_count : int
        Validation issue counts.
    has_cycle : bool
        Whether the dependency graph contains (or reports) a cycle.
    title, subtitle, description : str
        Model display metadata.
    metadata : dict
        Strict JSON-safe copy of model metadata.
    units : dict
        Node-to-unit mapping from model metadata.
    validation : dict
        Validation summary with error/warning issue payloads.
    layout : dict
        Layout metadata (direction, spacing, layer count and algorithm).
    legend : tuple of dict
        Shared visual vocabulary entries for node kinds, badges and edges.
    diff : dict or None
        Structured diff summary (statuses, changed fields, counts and
        added/removed/changed/unchanged node/edge lists) when built with
        :func:`diff_model_dags`.
    """

    nodes: tuple[ModelDAGNode, ...]
    edges: tuple[ModelDAGEdge, ...]
    width: float
    height: float
    error_count: int = 0
    warning_count: int = 0
    has_cycle: bool = False
    title: str = ""
    subtitle: str = ""
    description: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    units: dict[str, str] = field(default_factory=dict)
    validation: dict[str, Any] = field(default_factory=dict)
    layout: dict[str, Any] = field(default_factory=dict)
    legend: tuple[dict[str, Any], ...] = ()
    diff: dict[str, Any] | None = None

    @property
    def node_map(self) -> dict[str, ModelDAGNode]:
        """Return a mapping from node name to node payload."""
        return {node.name: node for node in self.nodes}

    @property
    def output_names(self) -> tuple[str, ...]:
        """Names of output nodes in declaration order."""
        return tuple(
            node.name
            for node in self.nodes
            if node.is_output or node.node_type == "output"
        )

    @property
    def valid(self) -> bool:
        """Whether the payload contains no validation errors."""
        return self.error_count == 0

    def to_dict(self) -> dict[str, Any]:
        """Return a strict JSON-safe dictionary representation."""
        return _json_safe(
            {
                "nodes": [node.to_dict() for node in self.nodes],
                "edges": [edge.to_dict() for edge in self.edges],
                "output_names": list(self.output_names),
                "width": self.width,
                "height": self.height,
                "error_count": self.error_count,
                "warning_count": self.warning_count,
                "has_cycle": self.has_cycle,
                "title": self.title,
                "subtitle": self.subtitle,
                "description": self.description,
                "metadata": copy.deepcopy(self.metadata),
                "units": dict(self.units),
                "validation": copy.deepcopy(self.validation),
                "layout": copy.deepcopy(self.layout),
                "legend": [copy.deepcopy(item) for item in self.legend],
                "diff": copy.deepcopy(self.diff),
            }
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ModelDAG":
        """Reconstruct a :class:`ModelDAG` payload from :meth:`to_dict`."""
        if not isinstance(data, Mapping):
            raise InvalidParameterError("DAG payload must be a mapping.")
        nodes_raw = data.get("nodes") or []
        edges_raw = data.get("edges") or []
        if not isinstance(nodes_raw, Sequence) or isinstance(
            nodes_raw, (str, bytes, bytearray)
        ):
            raise InvalidParameterError("DAG payload 'nodes' must be a sequence.")
        if not isinstance(edges_raw, Sequence) or isinstance(
            edges_raw, (str, bytes, bytearray)
        ):
            raise InvalidParameterError("DAG payload 'edges' must be a sequence.")
        legend_raw = data.get("legend") or _LEGEND
        return cls(
            nodes=tuple(ModelDAGNode.from_dict(item) for item in nodes_raw),
            edges=tuple(ModelDAGEdge.from_dict(item) for item in edges_raw),
            width=float(data.get("width", _DAG_MIN_WIDTH) or _DAG_MIN_WIDTH),
            height=float(data.get("height", _DAG_MIN_HEIGHT) or _DAG_MIN_HEIGHT),
            error_count=int(data.get("error_count", 0) or 0),
            warning_count=int(data.get("warning_count", 0) or 0),
            has_cycle=bool(data.get("has_cycle", False)),
            title=str(data.get("title", "") or ""),
            subtitle=str(data.get("subtitle", "") or ""),
            description=str(data.get("description", "") or ""),
            metadata=copy.deepcopy(dict(data.get("metadata") or {})),
            units={
                str(key): str(value) for key, value in (data.get("units") or {}).items()
            },
            validation=copy.deepcopy(dict(data.get("validation") or {})),
            layout=copy.deepcopy(dict(data.get("layout") or {})),
            legend=tuple(
                copy.deepcopy(dict(item))
                for item in legend_raw
                if isinstance(item, Mapping)
            ),
            diff=(
                copy.deepcopy(dict(data["diff"]))
                if isinstance(data.get("diff"), Mapping)
                else None
            ),
        )


def _build_layout(
    all_names: Sequence[str],
    dependency_map: Mapping[str, Sequence[str]],
) -> tuple[
    dict[str, tuple[float, float]], dict[str, int], dict[str, Any], float, float
]:
    layers = _compute_layers(all_names, dependency_map)
    columns: dict[int, list[str]] = {}
    for name in all_names:
        columns.setdefault(layers.get(name, 0), []).append(name)
    max_layer = max(columns) if columns else 0
    max_rows = max((len(names) for names in columns.values()), default=1)
    positions: dict[str, tuple[float, float]] = {}
    for layer in sorted(columns):
        for row, name in enumerate(columns[layer]):
            x = DAG_PADDING_X + layer * (DAG_NODE_WIDTH + DAG_COLUMN_GAP)
            y = DAG_PADDING_Y + row * (DAG_NODE_HEIGHT + DAG_ROW_GAP)
            positions[name] = (float(x), float(y))
    column_count = max_layer + 1
    width = max(
        _DAG_MIN_WIDTH,
        DAG_PADDING_X * 2
        + column_count * DAG_NODE_WIDTH
        + max(0, column_count - 1) * DAG_COLUMN_GAP,
    )
    height = max(
        _DAG_MIN_HEIGHT,
        DAG_PADDING_Y * 2
        + max_rows * DAG_NODE_HEIGHT
        + max(0, max_rows - 1) * DAG_ROW_GAP,
    )
    layout = {
        "algorithm": "layered-lr-v1",
        "direction": "LR",
        "node_width": DAG_NODE_WIDTH,
        "node_height": DAG_NODE_HEIGHT,
        "column_gap": DAG_COLUMN_GAP,
        "row_gap": DAG_ROW_GAP,
        "layer_count": column_count,
        "max_rows": max_rows,
    }
    return positions, layers, layout, width, height


def build_model_dag(
    model: Model,
    report: ValidationReport | None = None,
    *,
    title: str | None = None,
) -> ModelDAG:
    """Build the deterministic shared DAG payload for a model.

    Parameters
    ----------
    model : Model
        Model whose nodes, dependency mappings, metadata and validation state
        should be represented.
    report : ValidationReport, optional
        Precomputed validation report. When omitted, the model is validated
        using :func:`skrisk.services.validate_model_object`.
    title : str, optional
        Diagram title override. Defaults to model metadata ``title``,
        ``name`` or ``"Model DAG"``.

    Returns
    -------
    ModelDAG
        JSON-safe graph payload with deterministic layered left-to-right
        coordinates, edge route paths, summaries, units, legend entries and
        validation annotations.
    """
    if not isinstance(model, Model):
        raise InvalidParameterError("build_model_dag expects a Model instance.")
    if report is None:
        from .services import validate_model_object

        effective_report = validate_model_object(model)
    else:
        effective_report = report
    errors = list(getattr(effective_report, "errors", ()) or ())
    warnings = list(getattr(effective_report, "warnings", ()) or ())
    issue_map = _node_issue_map(effective_report)

    model_names = list(model._nodes)
    dependency_map: dict[str, list[str]] = {
        name: list(dict.fromkeys(_node_dependencies(model._nodes[name])))
        for name in model_names
    }
    missing_names: list[str] = []
    for name in model_names:
        for dependency in dependency_map[name]:
            if dependency not in model._nodes and dependency not in missing_names:
                missing_names.append(dependency)
    all_names = [*model_names, *missing_names]
    for missing in missing_names:
        dependency_map[missing] = []

    cycle_edges = _cycle_edges(model, dependency_map)
    positions, layers, layout_meta, width, height = _build_layout(
        all_names, dependency_map
    )

    raw_metadata = copy.deepcopy(dict(getattr(model, "metadata", {}) or {}))
    metadata = _json_safe(raw_metadata)
    if not isinstance(metadata, dict):
        metadata = {}
    raw_units = raw_metadata.get("units")
    units = (
        {
            str(key): str(value)
            for key, value in sorted(raw_units.items(), key=lambda item: str(item[0]))
            if value is not None
        }
        if isinstance(raw_units, Mapping)
        else {}
    )
    resolved_title = (
        str(title).strip()
        if title is not None and str(title).strip()
        else str(metadata.get("title") or metadata.get("name") or "Model DAG").strip()
        or "Model DAG"
    )
    subtitle = str(metadata.get("subtitle") or "")
    description = str(metadata.get("description") or "")

    graph_nodes: list[ModelDAGNode] = []
    for index, name in enumerate(model_names):
        spec = model._nodes[name]
        node_issues = issue_map.get(name, [])
        node_type = str(getattr(spec, "node_type", "operation"))
        if node_type == "operation" and _is_expression_spec(spec):
            node_type = "formula"
        description_text = str(getattr(spec, "description", "") or "")
        value: Any = None
        distribution_type: str | None = None
        parameters: dict[str, Any] = {}
        truncation: dict[str, Any] = {}
        expression: str | None = None
        operation: str | None = None
        inputs = _normalize_inputs(spec)
        dependencies = tuple(dependency_map.get(name, ()))
        rowwise = bool(getattr(spec, "rowwise", False))
        is_output = node_type == "output"
        if node_type == "input":
            value = _json_safe(getattr(spec, "value", None))
        elif node_type == "distribution":
            dtype, raw_params, raw_trunc = _distribution_details(spec)
            distribution_type = dtype
            parameters = _json_safe(raw_params)
            truncation = _json_safe(raw_trunc)
        elif node_type == "formula":
            expression = (
                None
                if getattr(spec, "expression_source", None) is None
                else str(getattr(spec, "expression_source"))
            )
        elif node_type in {"operation", "output"}:
            if _is_expression_spec(spec):
                expression = (
                    None
                    if getattr(spec, "expression_source", None) is None
                    else str(getattr(spec, "expression_source"))
                )
            else:
                operation = _operation_label(spec)
        summary = _node_summary(
            node_type=node_type,
            value=value,
            distribution_type=distribution_type,
            parameters=parameters if isinstance(parameters, Mapping) else {},
            truncation=truncation if isinstance(truncation, Mapping) else {},
            expression=expression,
            operation=operation,
            inputs=inputs,
            is_missing=False,
        )
        x, y = positions.get(name, (DAG_PADDING_X, DAG_PADDING_Y))
        graph_nodes.append(
            ModelDAGNode(
                id=name,
                name=name,
                node_type=node_type,
                description=description_text,
                x=x,
                y=y,
                has_error=any(issue.severity == "error" for issue in node_issues),
                has_warning=any(issue.severity == "warning" for issue in node_issues),
                issue_codes=tuple(str(issue.code) for issue in node_issues),
                is_missing=False,
                width=DAG_NODE_WIDTH,
                height=DAG_NODE_HEIGHT,
                layer=layers.get(name, 0),
                order=index,
                issues=tuple(_issue_payload(issue) for issue in node_issues),
                is_output=is_output,
                rowwise=rowwise,
                value=value,
                distribution_type=distribution_type,
                parameters=(
                    dict(parameters) if isinstance(parameters, Mapping) else {}
                ),
                truncation=(
                    dict(truncation) if isinstance(truncation, Mapping) else {}
                ),
                expression=expression,
                operation=operation,
                inputs=inputs,
                dependencies=dependencies,
                summary=summary,
                unit=units.get(name),
            )
        )
    for offset, name in enumerate(missing_names):
        node_issues = issue_map.get(name, [])
        x, y = positions.get(name, (DAG_PADDING_X, DAG_PADDING_Y))
        issue_codes = tuple(str(issue.code) for issue in node_issues) or (
            "unknown_dependency",
        )
        graph_nodes.append(
            ModelDAGNode(
                id=name,
                name=name,
                node_type="missing",
                description="Missing dependency referenced by a node",
                x=x,
                y=y,
                has_error=True,
                issue_codes=issue_codes,
                is_missing=True,
                width=DAG_NODE_WIDTH,
                height=DAG_NODE_HEIGHT,
                layer=layers.get(name, 0),
                order=len(model_names) + offset,
                issues=tuple(_issue_payload(issue) for issue in node_issues),
                is_output=False,
                summary="Missing dependency referenced by a node",
            )
        )

    node_by_name = {node.name: node for node in graph_nodes}
    raw_edges: list[dict[str, Any]] = []
    raw_edge_lookup: dict[tuple[str, str], dict[str, Any]] = {}
    for name in model_names:
        spec = model._nodes[name]
        incoming = getattr(spec, "incoming_nodes", None)
        labeled_edges: list[tuple[str, str]] = []
        if isinstance(incoming, Mapping):
            labeled_edges = [
                (str(value), str(key) if str(key) != str(value) else "")
                for key, value in incoming.items()
            ]
        else:
            labeled_edges = [
                (dependency, "") for dependency in _node_dependencies(spec)
            ]
        for dependency, label in labeled_edges:
            key = (dependency, name)
            existing = raw_edge_lookup.get(key)
            if existing is not None:
                if label:
                    labels = existing["labels"]
                    if label not in labels:
                        labels.append(label)
                continue
            invalid = dependency not in model._nodes or (
                dependency in model._nodes
                and model._nodes[dependency].node_type == "output"
            )
            record = {
                "source": dependency,
                "target": name,
                "labels": [label] if label else [],
                "invalid": invalid,
                "cycle": (dependency, name) in cycle_edges,
            }
            raw_edge_lookup[key] = record
            raw_edges.append(record)

    source_groups: dict[str, list[int]] = {}
    target_groups: dict[str, list[int]] = {}
    for index, record in enumerate(raw_edges):
        source_groups.setdefault(record["source"], []).append(index)
        target_groups.setdefault(record["target"], []).append(index)

    def edge_sort_key(index: int) -> tuple[Any, ...]:
        record = raw_edges[index]
        target_node = node_by_name.get(record["target"])
        source_node = node_by_name.get(record["source"])
        return (
            target_node.y if target_node is not None else 0.0,
            record["target"],
            source_node.y if source_node is not None else 0.0,
            record["source"],
            index,
        )

    source_positions: dict[int, tuple[int, int]] = {}
    target_positions: dict[int, tuple[int, int]] = {}
    for indices in source_groups.values():
        ordered = sorted(indices, key=edge_sort_key)
        for position_index, edge_index in enumerate(ordered):
            source_positions[edge_index] = (position_index, len(ordered))
    for indices in target_groups.values():
        ordered = sorted(indices, key=edge_sort_key)
        for position_index, edge_index in enumerate(ordered):
            target_positions[edge_index] = (position_index, len(ordered))

    graph_edges: list[ModelDAGEdge] = []
    for edge_index, record in enumerate(raw_edges):
        source_node = node_by_name.get(record["source"])
        target_node = node_by_name.get(record["target"])
        if source_node is None or target_node is None:
            path, label_x, label_y = "", 0.0, 0.0
        else:
            source_index, source_count = source_positions.get(edge_index, (0, 1))
            target_index, target_count = target_positions.get(edge_index, (0, 1))
            path, label_x, label_y = _edge_geometry(
                source_node,
                target_node,
                source_index=source_index,
                source_count=source_count,
                target_index=target_index,
                target_count=target_count,
            )
        label = ", ".join(record["labels"])
        graph_edges.append(
            ModelDAGEdge(
                id=f"edge-{edge_index}",
                source=record["source"],
                target=record["target"],
                label=label,
                invalid=bool(record["invalid"]),
                cycle=bool(record["cycle"]),
                path=path,
                label_x=label_x,
                label_y=label_y,
            )
        )

    has_cycle = bool(cycle_edges) or any(
        str(getattr(issue, "code", "")) == "cycle" for issue in errors
    )
    validation = _json_safe(
        {
            "valid": not errors,
            "error_count": len(errors),
            "warning_count": len(warnings),
            "has_cycle": has_cycle,
            "errors": [_issue_payload(issue) for issue in errors],
            "warnings": [_issue_payload(issue) for issue in warnings],
        }
    )
    return ModelDAG(
        nodes=tuple(graph_nodes),
        edges=tuple(graph_edges),
        width=width,
        height=height,
        error_count=len(errors),
        warning_count=len(warnings),
        has_cycle=has_cycle,
        title=resolved_title,
        subtitle=subtitle,
        description=description,
        metadata=metadata,
        units=units,
        validation=validation,
        layout=layout_meta,
        legend=tuple(copy.deepcopy(item) for item in _LEGEND),
    )


_DIFF_STATUSES = ("added", "removed", "changed", "unchanged")
_DIFF_NODE_FIELDS = (
    "node_type",
    "description",
    "is_missing",
    "is_output",
    "rowwise",
    "value",
    "distribution_type",
    "parameters",
    "truncation",
    "expression",
    "operation",
    "inputs",
    "dependencies",
    "unit",
)
_DIFF_EDGE_FIELDS = ("label", "invalid", "cycle")


def _diff_canonical(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            str(key): _diff_canonical(value[key])
            for key in sorted(value, key=lambda item: str(item))
        }
    if isinstance(value, (list, tuple)):
        return [_diff_canonical(item) for item in value]
    return value


def _node_diff_fields(
    previous: ModelDAGNode,
    current: ModelDAGNode,
) -> tuple[str, ...]:
    fields: list[str] = []
    for field_name in _DIFF_NODE_FIELDS:
        if _diff_canonical(getattr(previous, field_name)) != _diff_canonical(
            getattr(current, field_name)
        ):
            fields.append(field_name)
    return tuple(fields)


def _edge_diff_fields(
    previous: ModelDAGEdge,
    current: ModelDAGEdge,
) -> tuple[str, ...]:
    return tuple(
        field_name
        for field_name in _DIFF_EDGE_FIELDS
        if getattr(previous, field_name) != getattr(current, field_name)
    )


def diff_model_dags(
    previous: ModelDAG | Model | Mapping[str, Any],
    current: ModelDAG | Model | Mapping[str, Any],
    *,
    title: str | None = None,
) -> ModelDAG:
    """Build a deterministic diff-annotated DAG from two model graphs.

    Nodes and edges present in both graphs are marked ``unchanged`` or
    ``changed`` (with the changed field names recorded); nodes and edges only
    in the current graph are marked ``added``. Nodes and edges only in the
    previous graph are retained as ghost elements marked ``removed`` so every
    renderer can highlight the complete evolution between two checkpoints.

    Parameters
    ----------
    previous, current : ModelDAG, Model or mapping
        Previous/current graph payloads or models to compare. Models are
        converted with :func:`build_model_dag`; a mapping is accepted through
        :meth:`ModelDAG.from_dict`.
    title : str, optional
        Title override for the resulting current-model graph.

    Returns
    -------
    ModelDAG
        Current graph payload with diff statuses on every node/edge,
        recomputed deterministic layout coordinates and a ``diff`` summary
        mapping (added/removed/changed/unchanged node and edge lists, changed
        field details and counts).
    """
    previous_graph = _resolve_graph(previous)
    current_graph = _resolve_graph(current, title=title)
    if title is not None and str(title).strip():
        current_graph = replace(current_graph, title=str(title).strip())

    previous_nodes = previous_graph.node_map
    current_nodes = current_graph.node_map
    ordered_nodes: list[ModelDAGNode] = []
    for node in current_graph.nodes:
        previous_node = previous_nodes.get(node.name)
        if previous_node is None:
            ordered_nodes.append(replace(node, diff_status="added", diff_fields=()))
            continue
        changed_fields = _node_diff_fields(previous_node, node)
        ordered_nodes.append(
            replace(
                node,
                diff_status="changed" if changed_fields else "unchanged",
                diff_fields=changed_fields,
            )
        )
    for node in previous_graph.nodes:
        if node.name in current_nodes:
            continue
        ordered_nodes.append(
            replace(
                node,
                diff_status="removed",
                diff_fields=(),
                has_error=False,
                has_warning=False,
                issue_codes=(),
                issues=(),
            )
        )

    previous_edges = {(edge.source, edge.target): edge for edge in previous_graph.edges}
    current_edges = {(edge.source, edge.target): edge for edge in current_graph.edges}
    previous_edge_labels = {key: edge.label for key, edge in previous_edges.items()}
    edge_items: list[dict[str, Any]] = []
    for edge in current_graph.edges:
        key = (edge.source, edge.target)
        previous_edge = previous_edges.get(key)
        if previous_edge is None:
            status = "added"
            changed_fields: tuple[str, ...] = ()
        else:
            changed_fields = _edge_diff_fields(previous_edge, edge)
            status = "changed" if changed_fields else "unchanged"
        edge_items.append(
            {
                "source": edge.source,
                "target": edge.target,
                "label": edge.label,
                "invalid": edge.invalid,
                "cycle": edge.cycle,
                "diff_status": status,
                "diff_fields": changed_fields,
            }
        )
    for edge in previous_graph.edges:
        key = (edge.source, edge.target)
        if key in current_edges:
            continue
        edge_items.append(
            {
                "source": edge.source,
                "target": edge.target,
                "label": edge.label,
                "invalid": edge.invalid,
                "cycle": edge.cycle,
                "diff_status": "removed",
                "diff_fields": (),
            }
        )

    all_names = [node.name for node in ordered_nodes]
    dependency_map: dict[str, list[str]] = {name: [] for name in all_names}
    for node in ordered_nodes:
        if node.name not in dependency_map:
            continue
        for dependency in node.dependencies:
            if (
                dependency in dependency_map
                and dependency not in dependency_map[node.name]
            ):
                dependency_map[node.name].append(dependency)
    for item in edge_items:
        source = str(item["source"])
        target = str(item["target"])
        if (
            source in dependency_map
            and target in dependency_map
            and source not in dependency_map[target]
        ):
            dependency_map[target].append(source)
    positions, layers, layout_meta, width, height = _build_layout(
        all_names, dependency_map
    )
    laid_nodes: list[ModelDAGNode] = []
    for index, node in enumerate(ordered_nodes):
        x, y = positions.get(node.name, (DAG_PADDING_X, DAG_PADDING_Y))
        laid_nodes.append(
            replace(
                node,
                x=x,
                y=y,
                width=DAG_NODE_WIDTH,
                height=DAG_NODE_HEIGHT,
                layer=layers.get(node.name, 0),
                order=index,
            )
        )
    node_by_name = {node.name: node for node in laid_nodes}

    source_groups: dict[str, list[int]] = {}
    target_groups: dict[str, list[int]] = {}
    for index, item in enumerate(edge_items):
        source_groups.setdefault(str(item["source"]), []).append(index)
        target_groups.setdefault(str(item["target"]), []).append(index)

    def edge_sort_key(index: int) -> tuple[Any, ...]:
        item = edge_items[index]
        target_node = node_by_name.get(str(item["target"]))
        source_node = node_by_name.get(str(item["source"]))
        return (
            target_node.y if target_node is not None else 0.0,
            str(item["target"]),
            source_node.y if source_node is not None else 0.0,
            str(item["source"]),
            index,
        )

    source_positions: dict[int, tuple[int, int]] = {}
    target_positions: dict[int, tuple[int, int]] = {}
    for indices in source_groups.values():
        ordered = sorted(indices, key=edge_sort_key)
        for position_index, edge_index in enumerate(ordered):
            source_positions[edge_index] = (position_index, len(ordered))
    for indices in target_groups.values():
        ordered = sorted(indices, key=edge_sort_key)
        for position_index, edge_index in enumerate(ordered):
            target_positions[edge_index] = (position_index, len(ordered))

    graph_edges: list[ModelDAGEdge] = []
    for edge_index, item in enumerate(edge_items):
        source = str(item["source"])
        target = str(item["target"])
        source_node = node_by_name.get(source)
        target_node = node_by_name.get(target)
        if source_node is None or target_node is None:
            path, label_x, label_y = "", 0.0, 0.0
        else:
            source_index, source_count = source_positions.get(edge_index, (0, 1))
            target_index, target_count = target_positions.get(edge_index, (0, 1))
            path, label_x, label_y = _edge_geometry(
                source_node,
                target_node,
                source_index=source_index,
                source_count=source_count,
                target_index=target_index,
                target_count=target_count,
            )
        graph_edges.append(
            ModelDAGEdge(
                id=f"edge-{edge_index}",
                source=source,
                target=target,
                label=str(item["label"]),
                invalid=bool(item["invalid"]),
                cycle=bool(item["cycle"]),
                path=path,
                label_x=label_x,
                label_y=label_y,
                diff_status=str(item["diff_status"]),
                diff_fields=tuple(str(field) for field in item["diff_fields"]),
            )
        )

    node_groups: dict[str, list[str]] = {status: [] for status in _DIFF_STATUSES}
    for node in laid_nodes:
        node_groups.setdefault(node.diff_status, []).append(node.name)
    edge_groups: dict[str, list[dict[str, Any]]] = {
        status: [] for status in _DIFF_STATUSES
    }
    edge_changes: dict[str, list[str]] = {}
    for edge in graph_edges:
        key = (edge.source, edge.target)
        item_payload: dict[str, Any] = {
            "key": f"{edge.source}->{edge.target}",
            "source": edge.source,
            "target": edge.target,
            "label": edge.label,
            "invalid": edge.invalid,
            "cycle": edge.cycle,
            "diff_fields": list(edge.diff_fields),
        }
        previous_label = previous_edge_labels.get(key)
        if previous_label is not None and previous_label != edge.label:
            item_payload["previous_label"] = previous_label
        edge_groups.setdefault(edge.diff_status, []).append(item_payload)
        if edge.diff_fields:
            edge_changes[item_payload["key"]] = list(edge.diff_fields)
    node_changes = {
        node.name: list(node.diff_fields)
        for node in laid_nodes
        if node.diff_status == "changed"
    }
    counts = {
        f"{status}_nodes": len(node_groups.get(status, [])) for status in _DIFF_STATUSES
    }
    counts.update(
        {
            f"{status}_edges": len(edge_groups.get(status, []))
            for status in _DIFF_STATUSES
        }
    )
    diff_payload = _json_safe(
        {
            "enabled": True,
            "previous_title": previous_graph.title,
            "current_title": current_graph.title,
            "counts": counts,
            "nodes": {
                status: list(node_groups.get(status, [])) for status in _DIFF_STATUSES
            },
            "edges": {
                status: list(edge_groups.get(status, [])) for status in _DIFF_STATUSES
            },
            "node_changes": node_changes,
            "edge_changes": edge_changes,
            "added_nodes": list(node_groups.get("added", [])),
            "removed_nodes": list(node_groups.get("removed", [])),
            "changed_nodes": list(node_groups.get("changed", [])),
            "unchanged_nodes": list(node_groups.get("unchanged", [])),
            "added_edges": list(edge_groups.get("added", [])),
            "removed_edges": list(edge_groups.get("removed", [])),
            "changed_edges": list(edge_groups.get("changed", [])),
            "unchanged_edges": list(edge_groups.get("unchanged", [])),
        }
    )
    return ModelDAG(
        nodes=tuple(laid_nodes),
        edges=tuple(graph_edges),
        width=width,
        height=height,
        error_count=current_graph.error_count,
        warning_count=current_graph.warning_count,
        has_cycle=current_graph.has_cycle,
        title=current_graph.title,
        subtitle=current_graph.subtitle,
        description=current_graph.description,
        metadata=copy.deepcopy(current_graph.metadata),
        units=dict(current_graph.units),
        validation=copy.deepcopy(current_graph.validation),
        layout=layout_meta,
        legend=tuple(copy.deepcopy(item) for item in (current_graph.legend or _LEGEND)),
        diff=diff_payload,
    )


# ---------------------------------------------------------------------------
# Rendering helpers


def _normalize_format(value: str) -> str:
    if not isinstance(value, str):
        raise InvalidParameterError("DAG render format must be a string.")
    key = value.strip().lower()
    normalized = _FORMAT_ALIASES.get(key)
    if normalized is None:
        raise InvalidParameterError(
            f"Unsupported DAG format {value!r}; choose one of: "
            + ", ".join(_SUPPORTED_FORMATS)
            + "."
        )
    return normalized


def _theme(value: str) -> dict[str, Any]:
    if not isinstance(value, str):
        raise InvalidParameterError("DAG theme must be a string.")
    key = value.strip().lower()
    if key not in _THEMES:
        raise InvalidParameterError(
            f"Unsupported DAG theme {value!r}; choose one of: "
            + ", ".join(sorted(_THEMES))
            + "."
        )
    return _THEMES[key]


def _resolve_graph(
    source: ModelDAG | Model | Mapping[str, Any],
    *,
    title: str | None = None,
) -> ModelDAG:
    if isinstance(source, ModelDAG):
        return source
    if isinstance(source, Model):
        return build_model_dag(source, title=title)
    if isinstance(source, Mapping):
        return ModelDAG.from_dict(source)
    raise InvalidParameterError(
        "render_model_dag expects a ModelDAG, skrisk Model instance or DAG mapping."
    )


def _display_title(graph: ModelDAG, title: str | None) -> str:
    if title is not None and str(title).strip():
        return str(title).strip()
    return graph.title or "Model DAG"


def _type_label(node: ModelDAGNode) -> str:
    return _NODE_TYPE_LABELS.get(
        node.node_type, node.node_type.replace("_", " ").title()
    )


def _badge_labels(node: ModelDAGNode) -> list[str]:
    badges: list[str] = []
    if node.rowwise:
        badges.append("rowwise")
    if node.is_output or node.node_type == "output":
        badges.append("output")
    if node.has_error:
        badges.append("error")
    if node.has_warning:
        badges.append("warning")
    return badges


def _metadata_items(graph: ModelDAG) -> list[tuple[str, str]]:
    metadata = graph.metadata if isinstance(graph.metadata, Mapping) else {}
    items: list[tuple[str, str]] = []
    if graph.subtitle:
        items.append(("Subtitle", graph.subtitle))
    if graph.description:
        items.append(("Description", graph.description))
    authors_value = metadata.get("authors", metadata.get("author"))
    if authors_value:
        if isinstance(authors_value, Sequence) and not isinstance(
            authors_value, (str, bytes, bytearray)
        ):
            authors = ", ".join(str(item) for item in authors_value)
        else:
            authors = str(authors_value)
        if authors:
            items.append(("Authors", authors))
    organization = metadata.get("organization") or metadata.get("company")
    if organization is None:
        organization = metadata.get("institution")
    if organization:
        items.append(("Organization", str(organization)))
    for key in sorted(metadata, key=str):
        if str(key) in _CORE_METADATA_KEYS:
            continue
        value = metadata[key]
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            text = _format_scalar(value)
        elif (
            isinstance(value, Sequence)
            and not isinstance(value, (str, bytes, bytearray))
            and all(
                isinstance(item, (str, int, float, bool, type(None))) for item in value
            )
        ):
            text = ", ".join(_format_scalar(item) for item in value)
        else:
            text = json.dumps(value, ensure_ascii=False, sort_keys=True)
        items.append((str(key).replace("_", " ").title(), text))
    return items


def _units_text(graph: ModelDAG) -> str:
    return ", ".join(
        f"{name}: {unit}"
        for name, unit in sorted(graph.units.items(), key=lambda item: item[0])
    )


def _validation_summary_text(graph: ModelDAG, *, ascii_only: bool = False) -> str:
    errors = "error" if graph.error_count == 1 else "errors"
    warnings = "warning" if graph.warning_count == 1 else "warnings"
    separator = ", " if ascii_only else " · "
    text = f"{graph.error_count} {errors}{separator}{graph.warning_count} {warnings}"
    if graph.error_count == 0 and graph.warning_count == 0:
        status = "valid"
    elif graph.error_count == 0:
        status = "warnings"
    else:
        status = "invalid"
    if graph.has_cycle:
        text += " cycle" if ascii_only else " · cycle detected"
        if status == "valid":
            status = "cycle"
    return f"{status} ({text})"


def _wrap_text(text: str, width: int) -> list[str]:
    if width <= 0:
        return []
    normalized = " ".join(str(text).replace("\t", " ").split())
    if not normalized:
        return []
    words = normalized.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        if len(word) > width:
            if current:
                lines.append(current)
                current = ""
            start = 0
            while start < len(word):
                chunk = word[start : start + width]
                if len(word) - start <= width:
                    current = chunk
                else:
                    lines.append(chunk)
                start += width
            continue
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _wrap_limited(text: str, width: int, max_lines: int) -> list[str]:
    lines = _wrap_text(text, width)
    if len(lines) <= max_lines:
        return lines
    if max_lines <= 0:
        return []
    trimmed = lines[:max_lines]
    trimmed[-1] = trimmed[-1].rstrip(".") + "..."
    return trimmed


def _truncate_text(text: str, limit: int) -> str:
    value = str(text)
    if limit <= 0:
        return ""
    if len(value) <= limit:
        return value
    if limit <= 3:
        return value[:limit]
    return value[: limit - 1] + "…"


def _strip_control_chars(text: str) -> str:
    result: list[str] = []
    for char in str(text):
        code = ord(char)
        if char in {"\n", "\r", "\t"}:
            result.append(char)
        elif code < 32 or 0xD800 <= code <= 0xDFFF or code in {0xFFFE, 0xFFFF}:
            continue
        else:
            result.append(char)
    return "".join(result)


def _xml_text(value: Any) -> str:
    return _xml_escape(_strip_control_chars(str(value)))


def _xml_attr(value: Any) -> str:
    return _xml_escape(_strip_control_chars(str(value)), {'"': "&quot;", "'": "&apos;"})


def _mermaid_text(value: Any) -> str:
    text = _strip_control_chars(str(value)).replace("\r", " ").replace("\n", " ")
    return (
        text.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("#", "&#35;")
    )


def _mermaid_edge_label(value: Any) -> str:
    return _mermaid_text(value).replace("|", "&#124;").replace("\n", " ")


def _mermaid_comment(value: Any) -> str:
    text = _strip_control_chars(str(value)).replace("\r", " ").replace("\n", " ")
    return _mermaid_text(" ".join(text.split()))


def _node_badge_colors(badge: str, theme: dict[str, Any]) -> tuple[str, str]:
    if badge == "rowwise":
        kind = theme["kinds"]["operation"]
        return kind["fill"], kind["stroke"]
    if badge == "output":
        kind = theme["kinds"]["output"]
        return kind["fill"], kind["stroke"]
    if badge == "error":
        return theme["error"], "#ffffff"
    if badge == "warning":
        return theme["warning"], "#05101f"
    return theme["grid"], theme["text"]


_DIFF_MARKERS = {
    "added": "+",
    "removed": "-",
    "changed": "~",
    "unchanged": "=",
}
_DIFF_LABELS = {
    "added": "Added",
    "removed": "Removed",
    "changed": "Changed",
    "unchanged": "Unchanged",
}


def _diff_active(graph: ModelDAG) -> bool:
    return isinstance(graph.diff, Mapping) and bool(graph.diff.get("enabled", True))


def _diff_marker(status: str) -> str:
    return _DIFF_MARKERS.get(str(status), "=")


def _diff_label(status: str) -> str:
    return _DIFF_LABELS.get(str(status), str(status).title())


def _diff_color(theme: dict[str, Any], status: str) -> str:
    colors = theme.get("diff") if isinstance(theme.get("diff"), Mapping) else {}
    if isinstance(colors, Mapping) and status in colors:
        return str(colors[status])
    return str(theme.get("muted", "#64748b"))


def _diff_node_text(name: str, *, status: str, diff: Mapping[str, Any] | None) -> str:
    if status != "changed" or not isinstance(diff, Mapping):
        return name
    changes = diff.get("node_changes")
    if isinstance(changes, Mapping):
        fields = changes.get(name)
        if isinstance(fields, Sequence) and not isinstance(fields, (str, bytes)):
            field_list = [str(item) for item in fields if str(item)]
            if field_list:
                return f"{name} ({', '.join(field_list)})"
    return name


def _diff_edge_text(item: Mapping[str, Any]) -> str:
    source = str(item.get("source") or "")
    target = str(item.get("target") or "")
    text = f"{source} -> {target}"
    label = str(item.get("label") or "")
    if label:
        text += f" ({label})"
    previous_label = item.get("previous_label")
    if previous_label is not None and str(previous_label) != label:
        text += f" [was: {previous_label or '(none)'}]"
    fields = item.get("diff_fields")
    if isinstance(fields, Sequence) and not isinstance(fields, (str, bytes)) and fields:
        text += f" [changed: {', '.join(str(field) for field in fields)}]"
    return text


def _diff_sections(graph: ModelDAG) -> list[tuple[str, list[str]]]:
    diff = graph.diff if isinstance(graph.diff, Mapping) else {}
    nodes = diff.get("nodes") if isinstance(diff.get("nodes"), Mapping) else {}
    edges = diff.get("edges") if isinstance(diff.get("edges"), Mapping) else {}
    sections: list[tuple[str, list[str]]] = []
    for status in _DIFF_STATUSES:
        names = nodes.get(status) if isinstance(nodes, Mapping) else []
        items = [
            _diff_node_text(str(name), status=status, diff=diff)
            for name in (names or [])
            if str(name)
        ]
        sections.append((f"{_diff_label(status)} nodes", items))
    for status in _DIFF_STATUSES:
        entries = edges.get(status) if isinstance(edges, Mapping) else []
        items = [
            _diff_edge_text(item)
            for item in (entries or [])
            if isinstance(item, Mapping)
        ]
        sections.append((f"{_diff_label(status)} edges", items))
    return sections


def _diff_header_items(graph: ModelDAG) -> list[tuple[str, str, str]]:
    if not _diff_active(graph):
        return []
    diff = graph.diff if isinstance(graph.diff, Mapping) else {}
    previous_title = str(diff.get("previous_title") or "previous model")
    counts = diff.get("counts") if isinstance(diff.get("counts"), Mapping) else {}
    summary = (
        f"vs {previous_title} (+{int(counts.get('added_nodes', 0) or 0)} "
        f"-{int(counts.get('removed_nodes', 0) or 0)} "
        f"~{int(counts.get('changed_nodes', 0) or 0)} "
        f"={int(counts.get('unchanged_nodes', 0) or 0)} nodes; "
        f"+{int(counts.get('added_edges', 0) or 0)} "
        f"-{int(counts.get('removed_edges', 0) or 0)} "
        f"~{int(counts.get('changed_edges', 0) or 0)} "
        f"={int(counts.get('unchanged_edges', 0) or 0)} edges)"
    )
    items: list[tuple[str, str, str]] = [("diff", "Diff", summary)]
    has_changes = False
    for status in ("added", "removed", "changed"):
        names = [str(name) for name in (diff.get("nodes", {}).get(status, []) or [])]
        if names:
            has_changes = True
            items.append(
                (
                    "diff",
                    f"{_diff_label(status)} nodes",
                    ", ".join(
                        _diff_node_text(name, status=status, diff=diff)
                        for name in names
                    ),
                )
            )
    for status in ("added", "removed", "changed"):
        entries = [
            item
            for item in (diff.get("edges", {}).get(status, []) or [])
            if isinstance(item, Mapping)
        ]
        if entries:
            has_changes = True
            items.append(
                (
                    "diff",
                    f"{_diff_label(status)} edges",
                    "; ".join(_diff_edge_text(item) for item in entries),
                )
            )
    if not has_changes:
        items.append(("diff", "Changes", "No node or edge changes"))
    return items


# ---------------------------------------------------------------------------
# Terminal text renderer


def _render_terminal(
    graph: ModelDAG,
    *,
    title: str,
    show_params: bool,
    compact: bool,
    include_validation: bool,
    ascii_only: bool,
) -> str:
    dot = " | " if ascii_only else " · "
    arrow = "-->" if ascii_only else "──▶"
    dotted_arrow = "..>" if ascii_only else "╌╌▶"
    layer_arrow = "->" if ascii_only else "→"
    glyphs = (
        {
            "input": "[I]",
            "distribution": "[D]",
            "formula": "[F]",
            "operation": "[X]",
            "output": "[O]",
            "missing": "[?]",
        }
        if ascii_only
        else {
            "input": "▭",
            "distribution": "⬡",
            "formula": "▱",
            "operation": "▢",
            "output": "◉",
            "missing": "⊠",
        }
    )
    diff_active = _diff_active(graph)
    lines: list[str] = [f"Model DAG: {title}"]
    if graph.subtitle:
        lines.append(f"Subtitle: {graph.subtitle}")
    for label, value in _metadata_items(graph):
        if label in {"Subtitle", "Description"}:
            if label == "Description" and not compact:
                lines.append(f"Description: {value}")
            continue
        if compact and label not in {"Authors", "Organization"}:
            continue
        lines.append(f"{label}: {value}")
    units = _units_text(graph)
    if units:
        lines.append(f"Units: {units}")
    stats = f"{len(graph.nodes)} nodes{dot}{len(graph.edges)} edges"
    if include_validation:
        stats += f"{dot}{_validation_summary_text(graph, ascii_only=ascii_only)}"
    lines.append(stats)

    if ascii_only:
        lines.append(
            "Legend: [I] Input | [D] Distribution | [F] Formula | "
            "[X] Operation | [O] Output | [?] Missing"
        )
        lines.append(
            "Badges: [rowwise] [output] [error] [warning] | "
            "Edges: --> valid, ..> invalid/cycle"
        )
    else:
        lines.append(
            "Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · "
            "◉ Output · ⊠ Missing"
        )
        lines.append(
            "Badges: [rowwise] [output] [error] [warning] · "
            "Edges: ──▶ valid, ╌╌▶ invalid/cycle"
        )
    if diff_active:
        if ascii_only:
            lines.append("Diff: + added | - removed | ~ changed | = unchanged")
        else:
            lines.append("Diff legend: + added · - removed · ~ changed · = unchanged")
        diff = graph.diff if isinstance(graph.diff, Mapping) else {}
        previous_title = str(diff.get("previous_title") or "previous model")
        lines.append("")
        lines.append(f"Diff against previous model: {previous_title} -> {title}")
        for section_label, items in _diff_sections(graph):
            rendered_items = ", ".join(items) if items else "(none)"
            lines.append(f"  {section_label} ({len(items)}): {rendered_items}")

    layers: dict[int, list[ModelDAGNode]] = {}
    for node in graph.nodes:
        layers.setdefault(node.layer, []).append(node)
    lines.append("")
    lines.append(f"Layers (left {layer_arrow} right)")
    if compact:
        for layer in sorted(layers):
            segments: list[str] = []
            for node in layers[layer]:
                badge_text = ",".join(_badge_labels(node))
                type_text = _type_label(node)
                if badge_text:
                    type_text += f", {badge_text}" if ascii_only else f" · {badge_text}"
                marker = f"[{_diff_marker(node.diff_status)}] " if diff_active else ""
                segment = (
                    f"{marker}{glyphs.get(node.node_type, '?')} {node.name} "
                    f"[{type_text}]"
                )
                if show_params and node.summary:
                    segment += f" = {node.summary}"
                segments.append(segment)
            separator = "; " if ascii_only else "  "
            lines.append(f"  Layer {layer}: " + separator.join(segments))
    else:
        for layer in sorted(layers):
            lines.append(f"  Layer {layer}")
            for node in layers[layer]:
                type_label = _type_label(node)
                badge_text = ", ".join(_badge_labels(node))
                heading = f"{type_label}, {badge_text}" if badge_text else type_label
                marker = f"[{_diff_marker(node.diff_status)}] " if diff_active else ""
                line = (
                    f"    {marker}{glyphs.get(node.node_type, '?')} {node.name} "
                    f"[{heading}]"
                )
                if node.unit:
                    line += f" ({node.unit})"
                if show_params and node.summary:
                    line += f" = {node.summary}"
                lines.append(line)
                if node.description and node.description != node.summary:
                    lines.append(f"      {node.description}")
                if node.has_error or node.has_warning:
                    codes = ", ".join(node.issue_codes)
                    if codes:
                        lines.append(f"      validation: {codes}")
    lines.append("")
    lines.append(f"Edges ({len(graph.edges)})")
    if not graph.edges:
        lines.append("  (none)")
    else:
        for edge in graph.edges:
            connector = dotted_arrow if edge.invalid or edge.cycle else arrow
            if edge.label:
                if ascii_only:
                    connector = f"--({edge.label})--" + (
                        ">" if connector == arrow else "!>"
                    )
                else:
                    connector = f"──({edge.label})──" + (
                        "▶" if connector == arrow else "╌▶"
                    )
            flags: list[str] = []
            if edge.invalid:
                flags.append("invalid")
            if edge.cycle:
                flags.append("cycle")
            suffix = f" [{', '.join(flags)}]" if flags else ""
            marker = f"[{_diff_marker(edge.diff_status)}] " if diff_active else ""
            lines.append(f"  {marker}{edge.source} {connector} {edge.target}{suffix}")
    if include_validation:
        issues = list(getattr(graph.validation, "get", lambda *_: [])("errors") or [])
        issues += list(
            getattr(graph.validation, "get", lambda *_: [])("warnings") or []
        )
        if issues:
            lines.append("")
            lines.append("Validation")
            for issue in issues:
                if not isinstance(issue, Mapping):
                    continue
                severity = str(issue.get("severity") or "error").upper()
                code = str(issue.get("code") or "issue")
                node_name = issue.get("node")
                location = f" node {node_name!r}" if node_name else ""
                lines.append(
                    f"  {severity} [{code}]{location}: {issue.get('message') or ''}"
                )
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Mermaid renderer


def _mermaid_node_label(
    node: ModelDAGNode,
    *,
    show_params: bool,
    compact: bool,
    diff_active: bool = False,
) -> list[str]:
    type_line = _type_label(node)
    badges = _badge_labels(node)
    if diff_active:
        type_line = f"{_diff_label(node.diff_status)} · {type_line}"
    if badges:
        type_line += " · " + ", ".join(badges)
    if node.unit:
        type_line += f" · {node.unit}"
    display_name = (
        f"[{_diff_marker(node.diff_status)}] {node.name}" if diff_active else node.name
    )
    if compact:
        lines = [display_name, type_line]
        if show_params and node.summary:
            lines.append(_truncate_text(node.summary, 56))
        return lines
    lines = [display_name, type_line]
    if show_params and node.summary:
        lines.append(_truncate_text(node.summary, 96))
        if node.description and node.description != node.summary:
            lines.append(_truncate_text(node.description, 96))
    elif not show_params and node.description:
        lines.append(_truncate_text(node.description, 96))
    elif node.description and node.description != node.summary:
        lines.append(_truncate_text(node.description, 96))
    return lines


def _render_mermaid(
    graph: ModelDAG,
    *,
    title: str,
    theme_name: str,
    show_params: bool,
    compact: bool,
    include_validation: bool,
) -> str:
    theme = _theme(theme_name)
    diff_active = _diff_active(graph)
    lines: list[str] = [
        "%% Model DAG: " + _mermaid_comment(title),
        "%% Nodes: "
        f"{len(graph.nodes)}, Edges: {len(graph.edges)}"
        + (
            f", Errors: {graph.error_count}, Warnings: {graph.warning_count}"
            if include_validation
            else ""
        ),
    ]
    if not compact:
        lines.append(
            "%% Legend: rectangle=input, hexagon=distribution, "
            "parallelogram=formula, subroutine=operation, stadium=output, "
            "rounded-dashed=missing"
        )
    if diff_active:
        lines.append("%% Diff: + added, - removed, ~ changed, = unchanged")
        diff = graph.diff if isinstance(graph.diff, Mapping) else {}
        previous_title = str(diff.get("previous_title") or "previous model")
        lines.append("%% Diff against: " + _mermaid_comment(previous_title))
        for section_label, items in _diff_sections(graph):
            if items:
                lines.append(
                    "%% "
                    + _mermaid_comment(section_label)
                    + ": "
                    + _mermaid_comment(", ".join(items))
                )
    lines.append("flowchart LR")
    node_ids = {node.name: f"n{index}" for index, node in enumerate(graph.nodes)}
    for index, node in enumerate(graph.nodes):
        node_id = node_ids[node.name]
        label = "<br/>".join(
            _mermaid_text(part)
            for part in _mermaid_node_label(
                node,
                show_params=show_params,
                compact=compact,
                diff_active=diff_active,
            )
        )
        if node.node_type == "input":
            shape = f'{node_id}[/"{label}"/]'
        elif node.node_type == "distribution":
            shape = f'{node_id}{{{{"{label}"}}}}'
        elif node.node_type == "formula":
            shape = f'{node_id}[/"{label}"\\]'
        elif node.node_type == "operation":
            shape = f'{node_id}[["{label}"]]'
        elif node.node_type == "output":
            shape = f'{node_id}(["{label}"])'
        elif node.node_type == "missing":
            shape = f'{node_id}("{label}")'
        else:
            shape = f'{node_id}["{label}"]'
        lines.append(f"  {shape}")
    for edge in graph.edges:
        source_id = node_ids.get(edge.source)
        target_id = node_ids.get(edge.target)
        if source_id is None or target_id is None:
            continue
        edge_label = edge.label
        if diff_active and edge_label:
            edge_label = f"{_diff_marker(edge.diff_status)} {edge_label}"
        connector = "-.->" if diff_active and edge.diff_status == "removed" else "-->"
        if edge_label:
            lines.append(
                f"  {source_id} {connector}|{_mermaid_edge_label(edge_label)}| "
                f"{target_id}"
            )
        else:
            lines.append(f"  {source_id} {connector} {target_id}")

    for key in ("input", "distribution", "formula", "operation", "output", "missing"):
        colors = theme["kinds"][key]
        dash = "stroke-dasharray:5 4," if key == "missing" else ""
        lines.append(
            f"  classDef {key} fill:{colors['fill']},stroke:{colors['stroke']},"
            f"color:{colors['text']},{dash}stroke-width:2px"
        )
    lines.append(f"  classDef hasError stroke:{theme['error']},stroke-width:3px")
    lines.append(f"  classDef hasWarning stroke:{theme['warning']},stroke-width:3px")
    if diff_active:
        lines.append(
            f"  classDef diffAdded stroke:{_diff_color(theme, 'added')},stroke-width:3px"
        )
        lines.append(
            f"  classDef diffRemoved stroke:{_diff_color(theme, 'removed')},"
            "stroke-width:3px,stroke-dasharray:6 4"
        )
        lines.append(
            f"  classDef diffChanged stroke:{_diff_color(theme, 'changed')},"
            "stroke-width:3px,stroke-dasharray:3 2"
        )
        lines.append("  classDef diffUnchanged stroke-width:2px,opacity:0.75")
    for node in graph.nodes:
        classes = [node.node_type if node.node_type in theme["kinds"] else "operation"]
        if diff_active:
            classes.append(
                {
                    "added": "diffAdded",
                    "removed": "diffRemoved",
                    "changed": "diffChanged",
                    "unchanged": "diffUnchanged",
                }.get(node.diff_status, "diffUnchanged")
            )
        if node.has_error or node.is_missing:
            classes.append("hasError")
        elif node.has_warning:
            classes.append("hasWarning")
        lines.append(f"  class {node_ids[node.name]} {','.join(classes)}")
    for edge_index, edge in enumerate(graph.edges):
        if diff_active and edge.diff_status in {"added", "removed", "changed"}:
            color = _diff_color(theme, edge.diff_status)
            props = [f"stroke:{color}", "stroke-width:2.4px"]
            if edge.diff_status in {"removed", "changed"}:
                props.append("stroke-dasharray:6 4")
            lines.append(f"  linkStyle {edge_index} " + ",".join(props))
            continue
        if edge.invalid or edge.cycle:
            lines.append(
                f"  linkStyle {edge_index} stroke:{theme['error']},"
                "stroke-width:2px,stroke-dasharray:6 4"
            )
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------------------
# Shared presentation preparation for SVG and PNG


def _node_summary_lines(
    node: ModelDAGNode,
    *,
    show_params: bool,
    compact: bool,
    width_chars: int = 38,
) -> list[str]:
    if show_params and node.summary:
        return _wrap_limited(node.summary, width_chars, 1 if compact else 2)
    if not show_params and node.description:
        return _wrap_limited(node.description, width_chars, 1 if compact else 2)
    if node.description and node.description != node.summary and not compact:
        return _wrap_limited(node.description, width_chars, 2)
    return []


def _prepare_header_and_footer(
    graph: ModelDAG,
    *,
    title: str,
    theme: dict[str, Any],
    show_params: bool,
    compact: bool,
    include_validation: bool,
    inner_width: float,
) -> dict[str, Any]:
    char_width = 6.4
    text_chars = max(40, int((inner_width - 8.0) / char_width))
    title_lines = _wrap_limited(title, max(20, int((inner_width - 8.0) / 10.0)), 2)
    header_items: list[tuple[str, str, str]] = []  # (kind, label, value)
    if not compact and graph.subtitle:
        header_items.append(("meta", "Subtitle", graph.subtitle))
    if not compact and graph.description:
        header_items.append(("meta", "Description", graph.description))
    for label, value in _metadata_items(graph):
        if label in {"Subtitle", "Description"}:
            continue
        if compact and label not in {"Authors", "Organization"}:
            continue
        header_items.append(("meta", label, value))
    units = _units_text(graph)
    if units:
        header_items.append(("meta", "Units", units))
    header_items.extend(_diff_header_items(graph))
    if include_validation:
        header_items.append(
            (
                "validation",
                "Validation",
                _validation_summary_text(graph),
            )
        )
    header_lines: list[tuple[str, str]] = []  # (style, text)
    for kind, label, value in header_items:
        wrapped = _wrap_limited(f"{label}: {value}", text_chars, 2 if compact else 3)
        style = (
            "diff"
            if kind == "diff"
            else "error"
            if kind == "validation" and graph.error_count
            else "warning"
            if kind == "validation" and graph.warning_count
            else "ok"
            if kind == "validation"
            else "meta"
        )
        for line in wrapped:
            header_lines.append((style, line))
    legend_entries = [
        item for item in graph.legend if isinstance(item, Mapping)
    ] or list(_LEGEND)
    if _diff_active(graph):
        legend_entries.extend(
            {
                "group": "diff",
                "key": status,
                "label": f"{_diff_label(status)} ({_diff_marker(status)})",
                "shape": "diff_badge",
            }
            for status in _DIFF_STATUSES
        )
    legend_rows: list[list[dict[str, Any]]] = []
    current_row: list[dict[str, Any]] = []
    current_width = 0.0
    for entry in legend_entries:
        label = str(entry.get("label") or entry.get("key") or "")
        chip_width = 42.0 + len(label) * 6.2
        if current_row and current_width + chip_width > inner_width:
            legend_rows.append(current_row)
            current_row = []
            current_width = 0.0
        current_row.append(dict(entry))
        current_width += chip_width
    if current_row:
        legend_rows.append(current_row)

    # Header Y layout is recomputed deterministically by both renderers.
    y_cursor = 18.0
    title_line_height = 25.0
    meta_line_height = 16.5
    header_height = y_cursor
    header_height += len(title_lines) * title_line_height
    header_height += 8.0
    header_height += len(header_lines) * meta_line_height
    if legend_rows:
        header_height += 8.0 + len(legend_rows) * 24.0
    header_height += 16.0

    footer_issues: list[tuple[str, str]] = []
    if include_validation:
        validation = graph.validation if isinstance(graph.validation, Mapping) else {}
        for issue in list(validation.get("errors") or []) + list(
            validation.get("warnings") or []
        ):
            if not isinstance(issue, Mapping):
                continue
            severity = str(issue.get("severity") or "error")
            code = str(issue.get("code") or "issue")
            node_name = issue.get("node")
            location = f" node {node_name!r}" if node_name else ""
            text = (
                f"{severity.upper()} [{code}]{location}: {issue.get('message') or ''}"
            )
            for wrapped in _wrap_limited(text, text_chars, 4):
                footer_issues.append((severity, wrapped))
    footer_height = 0.0
    if footer_issues:
        footer_height = 54.0 + len(footer_issues) * 18.0
    return {
        "title_lines": title_lines,
        "header_lines": header_lines,
        "legend_rows": legend_rows,
        "header_height": header_height,
        "footer_issues": footer_issues,
        "footer_height": footer_height,
        "inner_width": inner_width,
        "text_chars": text_chars,
    }


def _validation_desc(graph: ModelDAG, *, include_validation: bool = True) -> str:
    kinds = sorted({node.node_type for node in graph.nodes})
    text = (
        f"Model DAG with {len(graph.nodes)} nodes and {len(graph.edges)} edges. "
        f"Node types present: {', '.join(kinds) or 'none'}."
    )
    if include_validation:
        text += (
            f" {graph.error_count} validation error(s) and "
            f"{graph.warning_count} warning(s)"
        )
        if graph.has_cycle:
            text += "; cycle detected"
        text += "."
    return text


def _node_shape_svg(
    node: ModelDAGNode,
    *,
    x_offset: float,
    y_offset: float,
    theme: dict[str, Any],
    diff_active: bool = False,
) -> str:
    x = node.x + x_offset
    y = node.y + y_offset
    width = node.width
    height = node.height
    colors = theme["kinds"].get(node.node_type, theme["kinds"]["operation"])
    opacity = ""
    if diff_active and node.diff_status in {"added", "removed", "changed"}:
        stroke = _diff_color(theme, node.diff_status)
        stroke_width = 3.0
        if node.diff_status == "removed":
            dash = ' stroke-dasharray="7 4"'
            opacity = ' opacity="0.72"'
        elif node.diff_status == "changed":
            dash = ' stroke-dasharray="3 2"'
        else:
            dash = ""
    elif node.has_error or node.is_missing:
        stroke = theme["error"]
        stroke_width = 3.0
        dash = ' stroke-dasharray="5 4"' if node.node_type == "missing" else ""
    elif node.has_warning:
        stroke = theme["warning"]
        stroke_width = 2.5
        dash = ' stroke-dasharray="5 4"' if node.node_type == "missing" else ""
    else:
        stroke = colors["stroke"]
        stroke_width = 2.0
        dash = ' stroke-dasharray="5 4"' if node.node_type == "missing" else ""
    if node.node_type == "distribution":
        points = [
            (x + 24.0, y),
            (x + width - 24.0, y),
            (x + width, y + height / 2.0),
            (x + width - 24.0, y + height),
            (x + 24.0, y + height),
            (x, y + height / 2.0),
        ]
        point_text = " ".join(
            f"{_format_coord(px)},{_format_coord(py)}" for px, py in points
        )
        return (
            f'<polygon class="skrisk-dag-node-shape" points="{point_text}" '
            f'fill="{colors["fill"]}" stroke="{stroke}" '
            f'stroke-width="{_format_coord(stroke_width)}"{dash}{opacity} />'
        )
    if node.node_type == "formula":
        points = [
            (x + _FORMULA_SLANT, y),
            (x + width, y),
            (x + width - _FORMULA_SLANT, y + height),
            (x, y + height),
        ]
        point_text = " ".join(
            f"{_format_coord(px)},{_format_coord(py)}" for px, py in points
        )
        return (
            f'<polygon class="skrisk-dag-node-shape" points="{point_text}" '
            f'fill="{colors["fill"]}" stroke="{stroke}" '
            f'stroke-width="{_format_coord(stroke_width)}"{dash}{opacity} />'
        )
    rx = {
        "input": 4.0,
        "operation": 14.0,
        "output": height / 2.0,
        "missing": 10.0,
    }.get(node.node_type, 12.0)
    return (
        f'<rect class="skrisk-dag-node-shape" x="{_format_coord(x)}" '
        f'y="{_format_coord(y)}" width="{_format_coord(width)}" '
        f'height="{_format_coord(height)}" rx="{_format_coord(rx)}" '
        f'ry="{_format_coord(rx)}" fill="{colors["fill"]}" '
        f'stroke="{stroke}" stroke-width="{_format_coord(stroke_width)}"{dash}{opacity} />'
    )


def _draw_legend_entry_svg(
    entry: Mapping[str, Any],
    x: float,
    y: float,
    theme: dict[str, Any],
) -> tuple[str, float]:
    label = str(entry.get("label") or entry.get("key") or "")
    group = str(entry.get("group") or "node")
    key = str(entry.get("key") or "")
    if group == "node":
        colors = theme["kinds"].get(key, theme["kinds"]["operation"])
        shape = str(entry.get("shape") or _NODE_TYPE_SHAPES.get(key, "rectangle"))
        if shape == "hexagon":
            points = [
                (x + 8, y - 8),
                (x + 20, y - 8),
                (x + 26, y),
                (x + 20, y + 8),
                (x + 8, y + 8),
                (x + 2, y),
            ]
            markup = (
                '<polygon points="'
                + " ".join(
                    f"{_format_coord(px)},{_format_coord(py)}" for px, py in points
                )
                + f'" fill="{colors["fill"]}" stroke="{colors["stroke"]}" stroke-width="1.6" />'
            )
        elif shape == "parallelogram":
            points = [
                (x + 6, y - 8),
                (x + 26, y - 8),
                (x + 20, y + 8),
                (x, y + 8),
            ]
            markup = (
                '<polygon points="'
                + " ".join(
                    f"{_format_coord(px)},{_format_coord(py)}" for px, py in points
                )
                + f'" fill="{colors["fill"]}" stroke="{colors["stroke"]}" stroke-width="1.6" />'
            )
        else:
            rx = (
                8.0
                if shape == "stadium"
                else 4.0
                if shape == "rounded_rectangle"
                else 2.0
            )
            dash = ' stroke-dasharray="4 3"' if shape == "dashed_rectangle" else ""
            markup = (
                f'<rect x="{_format_coord(x)}" y="{_format_coord(y - 8)}" '
                f'width="26" height="16" rx="{_format_coord(rx)}" '
                f'fill="{colors["fill"]}" stroke="{colors["stroke"]}" '
                f'stroke-width="1.6"{dash} />'
            )
        text_color = theme["muted"]
    elif group == "badge":
        fill, stroke = _node_badge_colors(key, theme)
        markup = (
            f'<rect x="{_format_coord(x)}" y="{_format_coord(y - 8)}" '
            f'width="26" height="16" rx="5" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="1.4" />'
        )
        text_color = theme["muted"]
    elif group == "diff":
        color = _diff_color(theme, key)
        dash = (
            ' stroke-dasharray="4 3"'
            if key == "removed"
            else ' stroke-dasharray="2 2"'
            if key == "changed"
            else ""
        )
        markup = (
            f'<rect x="{_format_coord(x)}" y="{_format_coord(y - 8)}" '
            f'width="26" height="16" rx="4" fill="{theme["background"]}" '
            f'stroke="{color}" stroke-width="1.8"{dash} />'
            f'<text x="{_format_coord(x + 13)}" y="{_format_coord(y + 4)}" '
            f'text-anchor="middle" font-size="11" font-weight="700" '
            f'fill="{color}">{_diff_marker(key)}</text>'
        )
        text_color = theme["muted"]
    else:
        markup = (
            f'<line x1="{_format_coord(x)}" y1="{_format_coord(y)}" '
            f'x2="{_format_coord(x + 24)}" y2="{_format_coord(y)}" '
            f'stroke="{theme["error"]}" stroke-width="2" stroke-dasharray="5 4" />'
            f'<circle cx="{_format_coord(x + 24)}" cy="{_format_coord(y)}" r="2.4" '
            f'fill="{theme["error"]}" />'
        )
        text_color = theme["muted"]
    text_x = x + 32.0
    return (
        markup + f'<text x="{_format_coord(text_x)}" y="{_format_coord(y + 4)}" '
        f'class="skrisk-dag-legend-text" fill="{text_color}">'
        f"{_xml_text(label)}</text>"
    ), 32.0 + len(label) * 6.2 + 10.0


def _render_svg(
    graph: ModelDAG,
    *,
    title: str,
    theme_name: str,
    show_params: bool,
    compact: bool,
    include_validation: bool,
) -> str:
    theme = _theme(theme_name)
    diff_active = _diff_active(graph)
    diff_markers = (
        "\n".join(
            f'<marker id="skrisk-dag-arrow-diff-{status}" viewBox="0 0 10 10" '
            'refX="9" refY="5" markerWidth="7" markerHeight="7" '
            'orient="auto-start-reverse">'
            f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{_diff_color(theme, status)}" />'
            "</marker>"
            for status in ("added", "removed", "changed")
        )
        if diff_active
        else ""
    )
    diff_css = (
        "\n".join(
            [
                f".skrisk-dag-meta-diff {{ font-size: 11.5px; fill: {theme['muted']}; }}",
                f".skrisk-dag-edge.diff-added .skrisk-dag-edge-path {{ stroke: {_diff_color(theme, 'added')}; stroke-width: 2.4; }}",
                f".skrisk-dag-edge.diff-removed .skrisk-dag-edge-path {{ stroke: {_diff_color(theme, 'removed')}; stroke-width: 2.4; stroke-dasharray: 7 4; opacity: 0.78; }}",
                f".skrisk-dag-edge.diff-changed .skrisk-dag-edge-path {{ stroke: {_diff_color(theme, 'changed')}; stroke-width: 2.4; stroke-dasharray: 3 2; }}",
                ".skrisk-dag-edge.diff-unchanged .skrisk-dag-edge-path { opacity: 0.65; }",
            ]
        )
        if diff_active
        else ""
    )
    outer_margin = 24.0
    inner_width = max(graph.width, 640.0)
    outer_width = inner_width + outer_margin * 2.0
    presentation = _prepare_header_and_footer(
        graph,
        title=title,
        theme=theme,
        show_params=show_params,
        compact=compact,
        include_validation=include_validation,
        inner_width=inner_width,
    )
    header_height = presentation["header_height"]
    footer_height = presentation["footer_height"]
    outer_height = header_height + graph.height + footer_height
    outer_height = max(_DAG_MIN_HEIGHT, outer_height)
    x_offset = outer_margin
    y_offset = header_height

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_format_coord(outer_width)}" '
        f'height="{_format_coord(outer_height)}" viewBox="0 0 {_format_coord(outer_width)} '
        f'{_format_coord(outer_height)}" role="img" '
        'aria-labelledby="skrisk-dag-title skrisk-dag-desc">',
        f'<title id="skrisk-dag-title">{_xml_text(title)} — Model DAG</title>',
        f'<desc id="skrisk-dag-desc">'
        f"{_xml_text(_validation_desc(graph, include_validation=include_validation))}"
        "</desc>",
        "<defs>",
        '<marker id="skrisk-dag-arrow" viewBox="0 0 10 10" refX="9" refY="5" '
        'markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{theme["edge"]}" />',
        "</marker>",
        '<marker id="skrisk-dag-arrow-error" viewBox="0 0 10 10" refX="9" '
        'refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">',
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{theme["error"]}" />',
        "</marker>",
        *([diff_markers] if diff_markers else []),
        "<style>",
        "text { font-family: 'DejaVu Sans', 'Helvetica Neue', Arial, sans-serif; }",
        f".skrisk-dag-bg {{ fill: {theme['background']}; }}",
        f".skrisk-dag-title {{ font-size: 20px; font-weight: 700; fill: {theme['text']}; }}",
        f".skrisk-dag-meta {{ font-size: 11.5px; fill: {theme['muted']}; }}",
        f".skrisk-dag-meta-error {{ font-size: 11.5px; fill: {theme['error']}; font-weight: 600; }}",
        f".skrisk-dag-meta-warning {{ font-size: 11.5px; fill: {theme['warning']}; font-weight: 600; }}",
        f".skrisk-dag-meta-ok {{ font-size: 11.5px; fill: {theme['muted']}; }}",
        ".skrisk-dag-legend-text { font-size: 10.5px; }",
        f".skrisk-dag-node-name {{ font-family: 'DejaVu Sans Mono', ui-monospace, Menlo, monospace; font-size: 13px; font-weight: 700; fill: {theme['text']}; }}",
        f".skrisk-dag-node-type {{ font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 9px; font-weight: 600; letter-spacing: .05em; fill: {theme['muted']}; }}",
        f".skrisk-dag-node-summary {{ font-family: 'DejaVu Sans Mono', ui-monospace, Menlo, monospace; font-size: 9.5px; fill: {theme['text']}; }}",
        ".skrisk-dag-badge-text { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 8px; font-weight: 700; }",
        f".skrisk-dag-edge-path {{ fill: none; stroke: {theme['edge']}; stroke-width: 1.8; }}",
        f".skrisk-dag-edge-invalid .skrisk-dag-edge-path {{ stroke: {theme['error']}; stroke-width: 2.4; stroke-dasharray: 7 4; }}",
        f".skrisk-dag-edge-label {{ font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 9.5px; fill: {theme['muted']}; paint-order: stroke; stroke: {theme['background']}; stroke-width: 3.5px; }}",
        f".skrisk-dag-footer-title {{ font-size: 11px; font-weight: 700; fill: {theme['text']}; }}",
        f".skrisk-dag-footer-error {{ font-size: 10px; fill: {theme['error']}; }}",
        f".skrisk-dag-footer-warning {{ font-size: 10px; fill: {theme['warning']}; }}",
        "@media print { .skrisk-dag-bg { fill: #ffffff; } svg { print-color-adjust: exact; -webkit-print-color-adjust: exact; } }",
        *([diff_css] if diff_css else []),
        "</style>",
        "</defs>",
        f'<rect class="skrisk-dag-bg" x="0" y="0" width="{_format_coord(outer_width)}" '
        f'height="{_format_coord(outer_height)}" />',
    ]

    # Header
    y = 18.0
    for line in presentation["title_lines"]:
        y += 25.0 * 0.82
        parts.append(
            f'<text x="{_format_coord(outer_margin)}" y="{_format_coord(y)}" '
            f'class="skrisk-dag-title">{_xml_text(line)}</text>'
        )
    y = 18.0 + len(presentation["title_lines"]) * 25.0 + 8.0
    for style, line in presentation["header_lines"]:
        css = {
            "diff": "skrisk-dag-meta-diff",
            "error": "skrisk-dag-meta-error",
            "warning": "skrisk-dag-meta-warning",
            "ok": "skrisk-dag-meta-ok",
        }.get(style, "skrisk-dag-meta")
        y += 12.5
        parts.append(
            f'<text x="{_format_coord(outer_margin)}" y="{_format_coord(y)}" '
            f'class="{css}">{_xml_text(line)}</text>'
        )
        y += 4.0
    legend_y = (
        18.0
        + len(presentation["title_lines"]) * 25.0
        + 8.0
        + len(presentation["header_lines"]) * 16.5
    )
    if presentation["legend_rows"]:
        legend_y += 18.0
        for row in presentation["legend_rows"]:
            x = outer_margin
            center_y = legend_y
            for entry in row:
                markup, width = _draw_legend_entry_svg(entry, x, center_y, theme)
                parts.append(markup)
                x += width
            legend_y += 24.0

    # Edges and nodes translated into graph coordinates.
    parts.append(
        f'<g class="skrisk-dag-content" transform="translate({_format_coord(x_offset)}, '
        f'{_format_coord(y_offset)})">'
    )
    parts.append('<g class="skrisk-dag-edges">')
    for edge in graph.edges:
        if diff_active and edge.diff_status in {"added", "removed", "changed"}:
            marker = f"url(#skrisk-dag-arrow-diff-{edge.diff_status})"
        else:
            marker = (
                "url(#skrisk-dag-arrow-error)"
                if edge.invalid or edge.cycle
                else "url(#skrisk-dag-arrow)"
            )
        css = "skrisk-dag-edge " + (
            "skrisk-dag-edge-invalid"
            if edge.invalid or edge.cycle
            else "skrisk-dag-edge-valid"
        )
        if diff_active:
            css += f" diff-{edge.diff_status}"
        parts.append(f'<g class="{css}">')
        if edge.path:
            parts.append(
                f'<path class="skrisk-dag-edge-path" d="{_xml_attr(edge.path)}" '
                f'marker-end="{marker}" />'
            )
        if edge.label:
            label_text = (
                f"{_diff_marker(edge.diff_status)} {edge.label}"
                if diff_active
                else edge.label
            )
            parts.append(
                f'<text class="skrisk-dag-edge-label" '
                f'x="{_format_coord(edge.label_x)}" '
                f'y="{_format_coord(edge.label_y)}" text-anchor="middle">'
                f"{_xml_text(label_text)}</text>"
            )
        parts.append("</g>")
    parts.append("</g>")
    parts.append('<g class="skrisk-dag-nodes">')
    for index, node in enumerate(graph.nodes):
        type_label = _type_label(node).upper()
        if node.unit:
            type_label += f" · {node.unit}"
        diff_class = f" diff-{node.diff_status}" if diff_active else ""
        parts.append(
            f'<g class="skrisk-dag-node node-{_xml_attr(node.node_type)}'
            f'{diff_class}" id="skrisk-dag-node-{index}" tabindex="0">'
        )
        parts.append(
            _node_shape_svg(
                node,
                x_offset=0.0,
                y_offset=0.0,
                theme=theme,
                diff_active=diff_active,
            )
        )
        text_x = node.x + 22.0
        display_name = (
            f"[{_diff_marker(node.diff_status)}] {node.name}"
            if diff_active
            else node.name
        )
        parts.append(
            f'<text x="{_format_coord(text_x)}" y="{_format_coord(node.y + 27.0)}" '
            f'class="skrisk-dag-node-name">{_xml_text(_truncate_text(display_name, 30))}</text>'
        )
        parts.append(
            f'<text x="{_format_coord(text_x)}" y="{_format_coord(node.y + 47.0)}" '
            f'class="skrisk-dag-node-type">{_xml_text(_truncate_text(type_label, 40))}</text>'
        )
        summary_lines = _node_summary_lines(
            node,
            show_params=show_params,
            compact=compact,
            width_chars=38,
        )
        for line_index, line in enumerate(summary_lines[:2]):
            parts.append(
                f'<text x="{_format_coord(text_x)}" '
                f'y="{_format_coord(node.y + 67.0 + line_index * 16.0)}" '
                f'class="skrisk-dag-node-summary">{_xml_text(_truncate_text(line, 40))}</text>'
            )
        badges = _badge_labels(node)
        badge_x = text_x
        badge_y = node.y + node.height - 26.0
        for badge in badges:
            label = badge
            fill, stroke = _node_badge_colors(badge, theme)
            badge_width = max(30.0, len(label) * 5.6 + 12.0)
            if badge_x + badge_width > node.x + node.width - 12.0:
                break
            parts.append(
                f'<rect x="{_format_coord(badge_x)}" y="{_format_coord(badge_y)}" '
                f'width="{_format_coord(badge_width)}" height="18" rx="5" '
                f'fill="{fill}" stroke="{stroke}" stroke-width="1.2" />'
            )
            parts.append(
                f'<text x="{_format_coord(badge_x + badge_width / 2.0)}" '
                f'y="{_format_coord(badge_y + 12.5)}" text-anchor="middle" '
                f'class="skrisk-dag-badge-text" fill="{stroke}">'
                f"{_xml_text(label)}</text>"
            )
            badge_x += badge_width + 6.0
        parts.append("</g>")
    parts.append("</g>")
    parts.append("</g>")

    # Footer validation details
    footer_y = header_height + graph.height
    if presentation["footer_issues"]:
        parts.append(
            f'<g class="skrisk-dag-footer">'
            f'<line x1="{_format_coord(outer_margin)}" y1="{_format_coord(footer_y)}" '
            f'x2="{_format_coord(outer_width - outer_margin)}" y2="{_format_coord(footer_y)}" '
            f'stroke="{theme["grid"]}" stroke-width="1" />'
        )
        footer_y += 22.0
        parts.append(
            f'<text x="{_format_coord(outer_margin)}" y="{_format_coord(footer_y)}" '
            f'class="skrisk-dag-footer-title">Validation details</text>'
        )
        for severity, line in presentation["footer_issues"]:
            footer_y += 17.0
            css = (
                "skrisk-dag-footer-error"
                if severity == "error"
                else "skrisk-dag-footer-warning"
            )
            parts.append(
                f'<text x="{_format_coord(outer_margin)}" y="{_format_coord(footer_y)}" '
                f'class="{css}">{_xml_text(line)}</text>'
            )
        parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


# ---------------------------------------------------------------------------
# PNG renderer (Matplotlib)


def _parse_edge_path(path: str) -> tuple[float, ...] | None:
    numbers = re.findall(r"-?\d+(?:\.\d+)?", str(path or ""))
    if len(numbers) < 8:
        return None
    values = tuple(float(item) for item in numbers[:8])
    return values


def _render_png(
    graph: ModelDAG,
    *,
    title: str,
    theme_name: str,
    show_params: bool,
    compact: bool,
    include_validation: bool,
) -> bytes:
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import FancyBboxPatch, PathPatch, Polygon, Rectangle
    from matplotlib.path import Path as MplPath

    theme = _theme(theme_name)
    diff_active = _diff_active(graph)
    outer_margin = 24.0
    inner_width = max(graph.width, 640.0)
    outer_width = inner_width + outer_margin * 2.0
    presentation = _prepare_header_and_footer(
        graph,
        title=title,
        theme=theme,
        show_params=show_params,
        compact=compact,
        include_validation=include_validation,
        inner_width=inner_width,
    )
    header_height = presentation["header_height"]
    footer_height = presentation["footer_height"]
    outer_height = max(_DAG_MIN_HEIGHT, header_height + graph.height + footer_height)
    x_offset = outer_margin
    y_offset = header_height

    dpi = 100.0
    # Keep very large diagrams renderable without allocating unbounded raster
    # canvases. Layout coordinates stay in layout units; the scale factor only
    # changes the output resolution and font/line point sizes proportionally.
    pixel_scale = min(1.0, 16000.0 / max(outer_width, outer_height, 1.0))
    figure = Figure(
        figsize=(outer_width * pixel_scale / dpi, outer_height * pixel_scale / dpi),
        dpi=dpi,
        facecolor=theme["background"],
    )
    canvas = FigureCanvasAgg(figure)
    axes = figure.add_axes((0.0, 0.0, 1.0, 1.0))
    axes.set_xlim(0.0, outer_width)
    axes.set_ylim(outer_height, 0.0)
    axes.set_axis_off()
    axes.set_facecolor(theme["background"])

    def axes_text(*args: Any, **kwargs: Any) -> Any:
        kwargs.setdefault("parse_math", False)
        return axes.text(*args, **kwargs)

    axes.add_patch(
        Rectangle(
            (0.0, 0.0),
            outer_width,
            outer_height,
            facecolor=theme["background"],
            edgecolor="none",
            zorder=0,
        )
    )

    def point_size(px: float) -> float:
        return px * pixel_scale * 72.0 / dpi

    y = 18.0
    for line in presentation["title_lines"]:
        y += 25.0 * 0.82
        axes_text(
            outer_margin,
            y,
            line,
            color=theme["text"],
            fontsize=point_size(20.0),
            fontweight="bold",
            va="baseline",
            ha="left",
            zorder=5,
        )
    y = 18.0 + len(presentation["title_lines"]) * 25.0 + 8.0
    for style, line in presentation["header_lines"]:
        color = (
            theme["error"]
            if style == "error"
            else theme["warning"]
            if style == "warning"
            else theme["muted"]
        )
        y += 12.5
        axes_text(
            outer_margin,
            y,
            line,
            color=color,
            fontsize=point_size(11.5),
            fontweight="bold" if style in {"error", "warning"} else "normal",
            va="baseline",
            ha="left",
            zorder=5,
        )
        y += 4.0
    legend_y = (
        18.0
        + len(presentation["title_lines"]) * 25.0
        + 8.0
        + len(presentation["header_lines"]) * 16.5
    )
    if presentation["legend_rows"]:
        legend_y += 18.0
        for row in presentation["legend_rows"]:
            x = outer_margin
            center_y = legend_y
            for entry in row:
                group = str(entry.get("group") or "node")
                key = str(entry.get("key") or "")
                label = str(entry.get("label") or key)
                if group == "node":
                    colors = theme["kinds"].get(key, theme["kinds"]["operation"])
                    shape = str(entry.get("shape") or "rectangle")
                    if shape == "hexagon":
                        points = [
                            (x + 8.0, center_y - 8.0),
                            (x + 20.0, center_y - 8.0),
                            (x + 26.0, center_y),
                            (x + 20.0, center_y + 8.0),
                            (x + 8.0, center_y + 8.0),
                            (x + 2.0, center_y),
                        ]
                        axes.add_patch(
                            Polygon(
                                points,
                                closed=True,
                                facecolor=colors["fill"],
                                edgecolor=colors["stroke"],
                                linewidth=point_size(1.6),
                                zorder=3,
                            )
                        )
                    elif shape == "parallelogram":
                        points = [
                            (x + 6.0, center_y - 8.0),
                            (x + 26.0, center_y - 8.0),
                            (x + 20.0, center_y + 8.0),
                            (x, center_y + 8.0),
                        ]
                        axes.add_patch(
                            Polygon(
                                points,
                                closed=True,
                                facecolor=colors["fill"],
                                edgecolor=colors["stroke"],
                                linewidth=point_size(1.6),
                                zorder=3,
                            )
                        )
                    else:
                        radius = (
                            8.0
                            if shape == "stadium"
                            else 4.0
                            if shape == "rounded_rectangle"
                            else 2.0
                        )
                        patch = FancyBboxPatch(
                            (x, center_y - 8.0),
                            26.0,
                            16.0,
                            boxstyle=f"round,pad=0,rounding_size={radius}",
                            facecolor=colors["fill"],
                            edgecolor=colors["stroke"],
                            linewidth=point_size(1.6),
                            linestyle=(
                                (0, (4, 3)) if shape == "dashed_rectangle" else "solid"
                            ),
                            zorder=3,
                        )
                        axes.add_patch(patch)
                elif group == "badge":
                    fill, stroke = _node_badge_colors(key, theme)
                    axes.add_patch(
                        FancyBboxPatch(
                            (x, center_y - 8.0),
                            26.0,
                            16.0,
                            boxstyle="round,pad=0,rounding_size=5",
                            facecolor=fill,
                            edgecolor=stroke,
                            linewidth=point_size(1.4),
                            zorder=3,
                        )
                    )
                elif group == "diff":
                    color = _diff_color(theme, key)
                    axes.add_patch(
                        FancyBboxPatch(
                            (x, center_y - 8.0),
                            26.0,
                            16.0,
                            boxstyle="round,pad=0,rounding_size=4",
                            facecolor=theme["background"],
                            edgecolor=color,
                            linewidth=point_size(1.8),
                            linestyle=(
                                (0, (4, 3))
                                if key == "removed"
                                else (0, (2, 2))
                                if key == "changed"
                                else "solid"
                            ),
                            zorder=3,
                        )
                    )
                    axes_text(
                        x + 13.0,
                        center_y + 4.0,
                        _diff_marker(key),
                        color=color,
                        fontsize=point_size(11.0),
                        fontweight="bold",
                        ha="center",
                        va="baseline",
                        zorder=6,
                    )
                else:
                    axes.plot(
                        [x, x + 24.0],
                        [center_y, center_y],
                        color=theme["error"],
                        linewidth=point_size(2.0),
                        linestyle=(0, (5, 4)),
                        zorder=3,
                    )
                    axes.plot(
                        [x + 24.0],
                        [center_y],
                        marker="o",
                        markersize=point_size(4.8),
                        color=theme["error"],
                        zorder=3,
                    )
                axes_text(
                    x + 32.0,
                    center_y + 4.0,
                    label,
                    color=theme["muted"],
                    fontsize=point_size(10.5),
                    va="baseline",
                    ha="left",
                    zorder=5,
                )
                x += 32.0 + len(label) * 6.2 + 10.0
            legend_y += 24.0

    # Edges
    for edge in graph.edges:
        edge_alpha = 1.0
        if diff_active and edge.diff_status in {"added", "removed", "changed"}:
            color = _diff_color(theme, edge.diff_status)
            edge_linestyle = (
                (0, (7, 4))
                if edge.diff_status == "removed"
                else (0, (3, 2))
                if edge.diff_status == "changed"
                else "solid"
            )
            edge_linewidth = 2.2
        else:
            color = theme["error"] if edge.invalid or edge.cycle else theme["edge"]
            edge_linestyle = (0, (7, 4)) if edge.invalid or edge.cycle else "solid"
            edge_linewidth = 1.8
            if diff_active and edge.diff_status == "unchanged":
                edge_alpha = 0.65
        values = _parse_edge_path(edge.path)
        if values is not None:
            sx, sy, c1x, c1y, c2x, c2y, tx, ty = values
            sx += x_offset
            c1x += x_offset
            c2x += x_offset
            tx += x_offset
            sy += y_offset
            c1y += y_offset
            c2y += y_offset
            ty += y_offset
            path = MplPath(
                [(sx, sy), (c1x, c1y), (c2x, c2y), (tx, ty)],
                [MplPath.MOVETO, MplPath.CURVE4, MplPath.CURVE4, MplPath.CURVE4],
            )
            axes.add_patch(
                PathPatch(
                    path,
                    fill=False,
                    edgecolor=color,
                    linewidth=point_size(edge_linewidth),
                    linestyle=edge_linestyle,
                    alpha=edge_alpha,
                    zorder=2,
                )
            )
            dx = tx - c2x
            dy = ty - c2y
            length = math.hypot(dx, dy)
            if length > 1e-6:
                ux, uy = dx / length, dy / length
                px, py = -uy, ux
                size = 8.0
                arrow = [
                    (tx, ty),
                    (
                        tx - ux * size + px * size * 0.42,
                        ty - uy * size + py * size * 0.42,
                    ),
                    (
                        tx - ux * size - px * size * 0.42,
                        ty - uy * size - py * size * 0.42,
                    ),
                ]
                axes.add_patch(
                    Polygon(
                        arrow,
                        closed=True,
                        facecolor=color,
                        edgecolor=color,
                        linewidth=point_size(0.8),
                        alpha=edge_alpha,
                        zorder=3,
                    )
                )
            if edge.label:
                label_text = (
                    f"{_diff_marker(edge.diff_status)} {edge.label}"
                    if diff_active
                    else edge.label
                )
                axes_text(
                    edge.label_x + x_offset,
                    edge.label_y + y_offset,
                    label_text,
                    color=theme["muted"],
                    fontsize=point_size(9.5),
                    ha="center",
                    va="baseline",
                    zorder=6,
                    bbox={
                        "facecolor": theme["background"],
                        "edgecolor": "none",
                        "pad": 1.0,
                    },
                )

    # Nodes
    for node in graph.nodes:
        x = node.x + x_offset
        y = node.y + y_offset
        width = node.width
        height = node.height
        colors = theme["kinds"].get(node.node_type, theme["kinds"]["operation"])
        node_alpha = 1.0
        if diff_active and node.diff_status in {"added", "removed", "changed"}:
            stroke = _diff_color(theme, node.diff_status)
            stroke_width = 3.0
            dash = (
                (0, (7, 4))
                if node.diff_status == "removed"
                else (0, (3, 2))
                if node.diff_status == "changed"
                else "solid"
            )
            if node.diff_status == "removed":
                node_alpha = 0.72
        elif node.has_error or node.is_missing:
            stroke = theme["error"]
            stroke_width = 3.0
            dash = (0, (5, 4)) if node.node_type == "missing" else "solid"
        elif node.has_warning:
            stroke = theme["warning"]
            stroke_width = 2.5
            dash = (0, (5, 4)) if node.node_type == "missing" else "solid"
        else:
            stroke = colors["stroke"]
            stroke_width = 2.0
            dash = (0, (5, 4)) if node.node_type == "missing" else "solid"
        if node.node_type == "distribution":
            points = [
                (x + 24.0, y),
                (x + width - 24.0, y),
                (x + width, y + height / 2.0),
                (x + width - 24.0, y + height),
                (x + 24.0, y + height),
                (x, y + height / 2.0),
            ]
            axes.add_patch(
                Polygon(
                    points,
                    closed=True,
                    facecolor=colors["fill"],
                    edgecolor=stroke,
                    linewidth=point_size(stroke_width),
                    linestyle=dash,
                    alpha=node_alpha,
                    zorder=4,
                )
            )
        elif node.node_type == "formula":
            points = [
                (x + _FORMULA_SLANT, y),
                (x + width, y),
                (x + width - _FORMULA_SLANT, y + height),
                (x, y + height),
            ]
            axes.add_patch(
                Polygon(
                    points,
                    closed=True,
                    facecolor=colors["fill"],
                    edgecolor=stroke,
                    linewidth=point_size(stroke_width),
                    linestyle=dash,
                    alpha=node_alpha,
                    zorder=4,
                )
            )
        else:
            radius = {
                "input": 4.0,
                "operation": 14.0,
                "output": height / 2.0,
                "missing": 10.0,
            }.get(node.node_type, 12.0)
            axes.add_patch(
                FancyBboxPatch(
                    (x, y),
                    width,
                    height,
                    boxstyle=f"round,pad=0,rounding_size={radius}",
                    facecolor=colors["fill"],
                    edgecolor=stroke,
                    linewidth=point_size(stroke_width),
                    linestyle=dash,
                    alpha=node_alpha,
                    zorder=4,
                )
            )
        text_x = x + 22.0
        display_name = (
            f"[{_diff_marker(node.diff_status)}] {node.name}"
            if diff_active
            else node.name
        )
        axes_text(
            text_x,
            y + 27.0,
            _truncate_text(display_name, 30),
            color=theme["text"],
            fontsize=point_size(13.0),
            fontweight="bold",
            fontfamily="DejaVu Sans Mono",
            va="baseline",
            ha="left",
            zorder=6,
        )
        type_label = _type_label(node).upper()
        if node.unit:
            type_label += f" · {node.unit}"
        axes_text(
            text_x,
            y + 47.0,
            _truncate_text(type_label, 40),
            color=theme["muted"],
            fontsize=point_size(9.0),
            fontweight="bold",
            va="baseline",
            ha="left",
            zorder=6,
        )
        summary_lines = _node_summary_lines(
            node,
            show_params=show_params,
            compact=compact,
            width_chars=38,
        )
        for line_index, line in enumerate(summary_lines[:2]):
            axes_text(
                text_x,
                y + 67.0 + line_index * 16.0,
                _truncate_text(line, 40),
                color=theme["text"],
                fontsize=point_size(9.5),
                fontfamily="DejaVu Sans Mono",
                va="baseline",
                ha="left",
                zorder=6,
            )
        badge_x = text_x
        badge_y = y + height - 26.0
        for badge in _badge_labels(node):
            fill, badge_stroke = _node_badge_colors(badge, theme)
            badge_width = max(30.0, len(badge) * 5.6 + 12.0)
            if badge_x + badge_width > x + width - 12.0:
                break
            axes.add_patch(
                FancyBboxPatch(
                    (badge_x, badge_y),
                    badge_width,
                    18.0,
                    boxstyle="round,pad=0,rounding_size=5",
                    facecolor=fill,
                    edgecolor=badge_stroke,
                    linewidth=point_size(1.2),
                    zorder=5,
                )
            )
            axes_text(
                badge_x + badge_width / 2.0,
                badge_y + 12.5,
                badge,
                color=badge_stroke,
                fontsize=point_size(8.0),
                fontweight="bold",
                ha="center",
                va="baseline",
                zorder=6,
            )
            badge_x += badge_width + 6.0

    # Footer
    footer_y = header_height + graph.height
    if presentation["footer_issues"]:
        axes.plot(
            [outer_margin, outer_width - outer_margin],
            [footer_y, footer_y],
            color=theme["grid"],
            linewidth=point_size(1.0),
            zorder=3,
        )
        footer_y += 22.0
        axes_text(
            outer_margin,
            footer_y,
            "Validation details",
            color=theme["text"],
            fontsize=point_size(11.0),
            fontweight="bold",
            va="baseline",
            ha="left",
            zorder=5,
        )
        for severity, line in presentation["footer_issues"]:
            footer_y += 17.0
            axes_text(
                outer_margin,
                footer_y,
                line,
                color=theme["error"] if severity == "error" else theme["warning"],
                fontsize=point_size(10.0),
                va="baseline",
                ha="left",
                zorder=5,
            )

    buffer = io.BytesIO()
    canvas.print_png(buffer)
    return buffer.getvalue()


def render_model_dag(
    source: ModelDAG | Model | Mapping[str, Any],
    format: str = "unicode",
    *,
    title: str | None = None,
    theme: str = "light",
    show_params: bool = True,
    compact: bool = False,
    include_validation: bool = True,
) -> str | bytes:
    """Render a model or DAG payload as text, Mermaid, SVG or PNG.

    Parameters
    ----------
    source : ModelDAG, Model or mapping
        Shared DAG payload (for example from :func:`build_model_dag`), an
        in-memory model converted with :func:`build_model_dag`, or a serialized
        DAG mapping accepted by :meth:`ModelDAG.from_dict`.
    format : {"unicode", "ascii", "mermaid", "svg", "png"}, default "unicode"
        Renderer to use. ``"text"``/``"terminal"`` alias ``"unicode"`` and
        ``"mmd"`` aliases ``"mermaid"``. PNG output is returned as bytes;
        all other formats return text.
    title : str, optional
        Diagram title override. When ``source`` is a model this is forwarded
        to :func:`build_model_dag`.
    theme : {"light", "dark", "brand"}, default "light"
        Palette used by Mermaid/SVG/PNG renderers. Terminal renderers are
        uncolored and deterministic.
    show_params : bool, default True
        Include compact distribution parameter, formula, operation mapping
        and input value summaries. Disable for a parameter-free overview.
    compact : bool, default False
        Use condensed labels/layout content suitable for quick inspection or
        dense diagrams.
    include_validation : bool, default True
        Include validation summary/issue details. When false the diagram still
        carries node error/warning badges but omits the textual validation
        summary and issue list.

    Returns
    -------
    str or bytes
        Deterministic rendered output: text for ``unicode``, ``ascii``,
        ``mermaid`` and ``svg``; PNG bytes for ``png``.

    Raises
    ------
    InvalidParameterError
        If the source, format, theme or options are invalid.
    """
    normalized_format = _normalize_format(format)
    _theme(theme)
    graph = _resolve_graph(source, title=title)
    resolved_title = _display_title(graph, title)
    if normalized_format == "unicode":
        return _render_terminal(
            graph,
            title=resolved_title,
            show_params=bool(show_params),
            compact=bool(compact),
            include_validation=bool(include_validation),
            ascii_only=False,
        )
    if normalized_format == "ascii":
        return _render_terminal(
            graph,
            title=resolved_title,
            show_params=bool(show_params),
            compact=bool(compact),
            include_validation=bool(include_validation),
            ascii_only=True,
        )
    if normalized_format == "mermaid":
        return _render_mermaid(
            graph,
            title=resolved_title,
            theme_name=theme,
            show_params=bool(show_params),
            compact=bool(compact),
            include_validation=bool(include_validation),
        )
    if normalized_format == "svg":
        return _render_svg(
            graph,
            title=resolved_title,
            theme_name=theme,
            show_params=bool(show_params),
            compact=bool(compact),
            include_validation=bool(include_validation),
        )
    return _render_png(
        graph,
        title=resolved_title,
        theme_name=theme,
        show_params=bool(show_params),
        compact=bool(compact),
        include_validation=bool(include_validation),
    )
