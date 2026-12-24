"""Internal helpers for validating and invoking model operation callables."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping, Sequence
from typing import Any

__all__: list[str] = []


def dependencies_from(
    incoming_nodes: Sequence[str] | Mapping[str, str] | str | None,
) -> tuple[str, ...]:
    """Return dependency node names from an ``incoming_nodes`` specification."""
    if incoming_nodes is None:
        return ()
    if isinstance(incoming_nodes, Mapping):
        return tuple(incoming_nodes.values())
    if isinstance(incoming_nodes, str):
        return (incoming_nodes,)
    return tuple(incoming_nodes)


def _signature(function: Callable[..., Any]):
    try:
        return inspect.signature(function)
    except (TypeError, ValueError):
        return None


def uses_injected_rng(
    function: Callable[..., Any],
    incoming_nodes: Sequence[str] | Mapping[str, str] | str | None,
    *,
    rowwise: bool,
) -> bool:
    """Whether an operation receives an engine-provided per-observation RNG.

    A row-wise callable gets a deterministic ``numpy.random.Generator`` when it
    declares a keyword-capable parameter named ``rng`` that is not already
    supplied by the explicit incoming nodes.
    """
    if not rowwise:
        return False
    signature = _signature(function)
    if signature is None:
        return False
    parameter = signature.parameters.get("rng")
    if parameter is None:
        return False
    if parameter.kind not in (
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
        inspect.Parameter.KEYWORD_ONLY,
    ):
        return False
    if isinstance(incoming_nodes, Mapping):
        return "rng" not in incoming_nodes
    dependencies = dependencies_from(incoming_nodes)
    positional_parameters = [
        item
        for item in signature.parameters.values()
        if item.kind
        in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
    ]
    for index, item in enumerate(positional_parameters):
        if item.name == "rng":
            return index >= len(dependencies)
    return True


def callable_argument_error(
    function: Callable[..., Any],
    incoming_nodes: Sequence[str] | Mapping[str, str] | str | None,
    *,
    rowwise: bool,
) -> str | None:
    """Return an actionable signature mismatch message, or ``None`` if valid."""
    signature = _signature(function)
    if signature is None:
        return None
    sentinel = object()
    try:
        if isinstance(incoming_nodes, Mapping):
            kwargs = {key: sentinel for key in incoming_nodes}
            if uses_injected_rng(function, incoming_nodes, rowwise=rowwise):
                kwargs["rng"] = sentinel
            signature.bind(**kwargs)
        else:
            dependencies = dependencies_from(incoming_nodes)
            args = [sentinel] * len(dependencies)
            kwargs = {}
            if uses_injected_rng(function, incoming_nodes, rowwise=rowwise):
                kwargs["rng"] = sentinel
            signature.bind(*args, **kwargs)
    except TypeError as exc:
        message = str(exc)
        if (
            not rowwise
            and "rng" in signature.parameters
            and not (isinstance(incoming_nodes, Mapping) and "rng" in incoming_nodes)
        ):
            message += (
                "; declare rowwise=True to receive an injected per-observation rng"
            )
        return message
    return None


def call_callable(
    function: Callable[..., Any],
    incoming_nodes: Sequence[str] | Mapping[str, str] | str | None,
    values: Mapping[str, Any],
    *,
    rowwise: bool = False,
    rng: Any = None,
) -> Any:
    """Invoke an operation callable with mapped/positional dependency values."""
    inject_rng = uses_injected_rng(function, incoming_nodes, rowwise=rowwise)
    if isinstance(incoming_nodes, Mapping):
        kwargs = {
            parameter: values[source] for parameter, source in incoming_nodes.items()
        }
        if inject_rng:
            kwargs["rng"] = rng
        return function(**kwargs)
    dependencies = dependencies_from(incoming_nodes)
    args = [values[source] for source in dependencies]
    kwargs = {"rng": rng} if inject_rng else {}
    return function(*args, **kwargs)
