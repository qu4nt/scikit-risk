"""Custom Vue/SVG read-only DAG preview element for NiceGUI.

The component is the result of the P5-03 graph-canvas spike: a small local
Vue component using SVG rendering and Python-computed auto-layout coordinates.
It emits ``selectNode`` events back to Python without requiring a Node build
chain or a separate TypeScript application.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from nicegui.element import Element

__all__ = ["DagCanvas"]


def _event_node_name(event: Any) -> str | None:
    args = getattr(event, "args", event)
    if isinstance(args, dict):
        name = args.get("name") or args.get("node") or args.get("id")
        return None if name is None else str(name)
    if isinstance(args, (list, tuple)) and args:
        return str(args[0])
    if args is None:
        return None
    return str(args)


class DagCanvas(Element, component="dag_canvas.js"):
    """Read-only auto-laid-out DAG preview with keyboard-selectable nodes."""

    def __init__(
        self,
        graph: dict[str, Any] | None = None,
        *,
        selected_node: str | None = None,
        on_select: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self._props["graph"] = graph or {
            "nodes": [],
            "edges": [],
            "width": 600.0,
            "height": 300.0,
            "error_count": 0,
            "warning_count": 0,
            "has_cycle": False,
        }
        self._props["selectedNode"] = selected_node or ""
        if on_select is not None:

            def handle_select(event: Any) -> None:
                name = _event_node_name(event)
                if name:
                    on_select(name)

            self.on("selectNode", handle_select)

    def update_graph(
        self,
        graph: dict[str, Any],
        *,
        selected_node: str | None = None,
    ) -> None:
        """Update graph payload and selected node highlight in place."""
        self._props["graph"] = graph
        self._props["selectedNode"] = selected_node or ""
        self.update()
