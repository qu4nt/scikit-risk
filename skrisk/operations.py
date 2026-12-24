"""Serializable operation registry and built-in model operations.

Operations are registered callables referenced by stable string names in
models and future YAML model files. Register a function with :func:`operation`
(or :func:`register_operation`) and reference its name from
:meth:`skrisk.model.Model.add_operation` or legacy
:meth:`skrisk.base.RiskProject.add_operation`.

The registry entry (:class:`OperationSpec`) is callable, preserves the
underlying function signature for validation, exposes explicit parameter
metadata and serializes by name through :meth:`OperationSpec.to_dict` and
:func:`operation_from_dict`.
"""

from __future__ import annotations

import builtins as _builtins
import inspect
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import numpy as np

from .exceptions import InvalidParameterError, UnknownOperationError

__all__ = [
    "OPERATION_REGISTRY",
    "OperationSpec",
    "abs",
    "add",
    "available_operations",
    "ceil",
    "beats_competing_bids",
    "clip",
    "competing_bids",
    "divide",
    "exp",
    "floor",
    "get_operation",
    "irr",
    "log",
    "maximum",
    "mean",
    "minimum",
    "multiply",
    "negate",
    "npv",
    "operation",
    "operation_from_dict",
    "operation_name",
    "operation_to_dict",
    "power",
    "register_operation",
    "round",
    "sqrt",
    "subtract",
    "sum",
    "where",
]


@dataclass(frozen=True)
class OperationSpec:
    """Registered operation metadata and callable wrapper.

    Attributes
    ----------
    name : str
        Stable registry name used in serialized models and expressions.
    function : callable
        Underlying Python callable.
    parameters : tuple of str
        Explicit parameter names used for documentation and mapping metadata.
    description : str
        Human-readable description of the operation.
    """

    name: str
    function: Callable[..., Any]
    parameters: tuple[str, ...] = ()
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise InvalidParameterError(
                "Operation registry names must be non-empty strings."
            )
        if not callable(self.function):
            raise InvalidParameterError(f"Operation {self.name!r} must be a callable.")

    @property
    def __wrapped__(self) -> Callable[..., Any]:
        return self.function

    @property
    def __name__(self) -> str:
        try:
            return self.function.__name__
        except AttributeError:
            return self.name

    @property
    def __signature__(self) -> inspect.Signature:
        return inspect.signature(self.function)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.function(*args, **kwargs)

    def to_dict(self) -> dict[str, str]:
        """Serialize the registry reference by its stable name."""
        return {"name": self.name}

    def to_reference(self) -> str:
        """Return the operation name used in serialized model nodes."""
        return self.name

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | str) -> OperationSpec:
        """Resolve a serialized operation reference to its registry entry."""
        return operation_from_dict(data)


_REGISTRY: dict[str, OperationSpec] = {}
OPERATION_REGISTRY = MappingProxyType(_REGISTRY)


def _normalize_parameters(
    function: Callable[..., Any],
    parameters: Sequence[str] | Mapping[str, Any] | None,
) -> tuple[str, ...]:
    if parameters is None:
        try:
            signature = inspect.signature(function)
        except (TypeError, ValueError):
            return ()
        names: list[str] = []
        for parameter in signature.parameters.values():
            if parameter.kind in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            ):
                names.append(parameter.name)
        return tuple(names)
    if isinstance(parameters, Mapping):
        raw = list(parameters.keys())
    elif isinstance(parameters, Sequence) and not isinstance(parameters, (str, bytes)):
        raw = list(parameters)
    else:
        raise InvalidParameterError(
            "Operation 'parameters' must be a sequence or mapping of name strings."
        )
    normalized: list[str] = []
    for name in raw:
        if not isinstance(name, str) or not name.strip():
            raise InvalidParameterError(
                "Operation parameter names must be non-empty strings."
            )
        if name in normalized:
            raise InvalidParameterError(
                f"Operation parameter {name!r} is declared more than once."
            )
        normalized.append(name)
    return tuple(normalized)


def _register_operation_impl(
    name: Any,
    function: Callable[..., Any],
    *,
    replace: bool,
    description: str | None,
    parameters: Sequence[str] | Mapping[str, Any] | None,
) -> Callable[..., Any]:
    if not isinstance(name, str) or not name.strip():
        raise InvalidParameterError(
            "Operation registry names must be non-empty strings."
        )
    if not callable(function):
        raise InvalidParameterError("Registered operations must be callable.")
    if name in _REGISTRY and not replace:
        raise InvalidParameterError(
            f"Operation {name!r} is already registered; pass replace=True "
            "to override it."
        )
    resolved_description = (
        description if description is not None else (inspect.getdoc(function) or "")
    )
    resolved_parameters = _normalize_parameters(function, parameters)
    _REGISTRY[name] = OperationSpec(
        name=name,
        function=function,
        parameters=resolved_parameters,
        description=str(resolved_description),
    )
    try:
        setattr(function, "_skrisk_operation_name", name)
    except (AttributeError, TypeError):
        pass
    return function


def register_operation(
    name: str | Callable[..., Any],
    function: Callable[..., Any] | None = None,
    *,
    replace: bool = False,
    description: str | None = None,
    parameters: Sequence[str] | Mapping[str, Any] | None = None,
) -> Callable[..., Any]:
    """Register a callable under a stable operation name.

    Can be used directly as ``register_operation("name", fn)`` or as a
    decorator ``@register_operation("name")``. The decorated callable is
    returned unchanged.

    Returns
    -------
    callable
        Registered callable or decorator when called without ``function``.
    """
    if function is None and callable(name) and not isinstance(name, str):
        target = name
        return _register_operation_impl(
            getattr(target, "__name__", ""),
            target,
            replace=replace,
            description=description,
            parameters=parameters,
        )
    if function is None:

        def _register(target: Callable[..., Any]) -> Callable[..., Any]:
            return _register_operation_impl(
                name,
                target,
                replace=replace,
                description=description,
                parameters=parameters,
            )

        return _register
    return _register_operation_impl(
        name,
        function,
        replace=replace,
        description=description,
        parameters=parameters,
    )


def operation(
    name: str | Callable[..., Any] | None = None,
    function: Callable[..., Any] | None = None,
    *,
    replace: bool = False,
    description: str | None = None,
    parameters: Sequence[str] | Mapping[str, Any] | None = None,
) -> Callable[..., Any]:
    """Decorator registering a Python callable as a named operation.

    Supported forms::

        @operation
        def total(a, b): ...

        @operation("revenue")
        def revenue(price, volume): ...

        @operation(name="npv_helper", parameters=("rate", "cash_flows"))
        def helper(...): ...

    The original function is returned unchanged.

    Returns
    -------
    callable
        Registered callable or decorator when used with arguments.
    """
    if callable(name) and not isinstance(name, str) and function is None:
        target = name
        return _register_operation_impl(
            getattr(target, "__name__", ""),
            target,
            replace=replace,
            description=description,
            parameters=parameters,
        )
    if function is not None:
        return _register_operation_impl(
            name,
            function,
            replace=replace,
            description=description,
            parameters=parameters,
        )

    def _decorate(target: Callable[..., Any]) -> Callable[..., Any]:
        operation_name_value = (
            name if name is not None else getattr(target, "__name__", "")
        )
        return _register_operation_impl(
            operation_name_value,
            target,
            replace=replace,
            description=description,
            parameters=parameters,
        )

    return _decorate


def available_operations() -> tuple[str, ...]:
    """Return sorted names of all registered operations."""
    return tuple(sorted(_REGISTRY))


def get_operation(name: str | OperationSpec) -> OperationSpec:
    """Return the registered :class:`OperationSpec` for ``name``.

    Raises
    ------
    UnknownOperationError
        If ``name`` is not a registered operation name.
    """
    if isinstance(name, OperationSpec):
        if name.name not in _REGISTRY:
            raise UnknownOperationError(f"Operation {name.name!r} is not registered.")
        return _REGISTRY[name.name]
    if not isinstance(name, str) or name not in _REGISTRY:
        available = ", ".join(available_operations())
        raise UnknownOperationError(
            f"Unknown operation {name!r}; available operations: {available}."
        )
    return _REGISTRY[name]


def operation_name(value: Any) -> str | None:
    """Return the registered name for a callable/spec/name, when available."""
    if isinstance(value, OperationSpec):
        return value.name
    if isinstance(value, str):
        return value if value in _REGISTRY else None
    if callable(value):
        attribute = getattr(value, "_skrisk_operation_name", None)
        if isinstance(attribute, str) and attribute in _REGISTRY:
            return attribute
        for name, spec in _REGISTRY.items():
            if spec.function is value:
                return name
    return None


def operation_to_dict(
    value: str | OperationSpec | Callable[..., Any],
) -> dict[str, str]:
    """Serialize an operation reference as ``{"name": "..."}``."""
    name = operation_name(value)
    if name is None:
        if isinstance(value, str):
            name = value
        else:
            raise InvalidParameterError(
                "Only registered operations or callables can be serialized."
            )
    if name not in _REGISTRY:
        raise UnknownOperationError(
            f"Unknown operation {name!r}; available operations: "
            f"{', '.join(available_operations())}."
        )
    return {"name": name}


def operation_from_dict(data: Mapping[str, Any] | str) -> OperationSpec:
    """Resolve a serialized operation reference to its registry entry."""
    if isinstance(data, str):
        return get_operation(data)
    if not isinstance(data, Mapping):
        raise InvalidParameterError(
            "Operation specification must be a registered name or a mapping "
            "with a string 'name' entry."
        )
    allowed = {"name", "operation"}
    unknown = set(data) - allowed
    if unknown:
        raise InvalidParameterError(
            f"Unknown operation specification keys: {sorted(unknown)}."
        )
    name = data.get("name", data.get("operation"))
    if not isinstance(name, str) or not name:
        raise InvalidParameterError(
            "Operation specification requires a string 'name' entry."
        )
    return get_operation(name)


def _maybe_scalar(value: Any) -> Any:
    array = np.asarray(value)
    if array.ndim == 0:
        return array.item()
    return array


@operation(
    "competing_bids",
    parameters=("param_competitors", "num_competitors", "base_bid"),
    description=(
        "Generate a ragged array of competing triangular bids for one "
        "row-wise simulation observation."
    ),
)
def competing_bids(
    param_competitors: Mapping[str, Any],
    num_competitors: Any,
    base_bid: Any,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Return one competing-bid array for a single simulation observation."""
    if rng is None:
        raise InvalidParameterError(
            "competing_bids requires a deterministic rng; use rowwise=True."
        )
    size = int(num_competitors)
    if size <= 0:
        return np.array([], dtype=float)
    return rng.triangular(**dict(param_competitors), size=size) * base_bid


@operation(
    "beats_competing_bids",
    parameters=("competing_bids", "my_bid"),
    description=(
        "Return whether Miller's bid beats every competing bid in a "
        "row-wise observation."
    ),
)
def beats_competing_bids(competing_bids: Any, my_bid: Any) -> bool:
    """Return whether ``my_bid`` beats the cheapest competing bid."""
    bids = np.asarray(competing_bids)
    best = bids.min() if bids.size else np.inf
    return bool(best > my_bid)


@operation("add", description="Elementwise addition of two values.")
def add(a: Any, b: Any) -> Any:
    return _maybe_scalar(np.add(a, b))


@operation("subtract", description="Elementwise subtraction (a - b).")
def subtract(a: Any, b: Any) -> Any:
    return _maybe_scalar(np.subtract(a, b))


@operation("multiply", description="Elementwise multiplication of two values.")
def multiply(a: Any, b: Any) -> Any:
    return _maybe_scalar(np.multiply(a, b))


@operation("divide", description="Elementwise true division (a / b).")
def divide(a: Any, b: Any) -> Any:
    with np.errstate(divide="ignore", invalid="ignore"):
        return _maybe_scalar(np.true_divide(a, b))


@operation("power", description="Elementwise exponentiation (a ** b).")
def power(a: Any, b: Any) -> Any:
    with np.errstate(over="ignore", invalid="ignore"):
        return _maybe_scalar(np.power(a, b))


@operation("abs", description="Elementwise absolute value.")
def abs(a: Any) -> Any:
    return _maybe_scalar(np.abs(a))


@operation("sqrt", description="Elementwise square root.")
def sqrt(x: Any) -> Any:
    with np.errstate(invalid="ignore"):
        return _maybe_scalar(np.sqrt(x))


@operation("exp", description="Elementwise exponential function.")
def exp(x: Any) -> Any:
    with np.errstate(over="ignore"):
        return _maybe_scalar(np.exp(x))


@operation("log", description="Elementwise natural or base-specific logarithm.")
def log(x: Any, base: float | None = None) -> Any:
    with np.errstate(divide="ignore", invalid="ignore"):
        result = np.log(x)
        if base is not None:
            result = result / np.log(base)
    return _maybe_scalar(result)


@operation("floor", description="Elementwise floor.")
def floor(x: Any) -> Any:
    return _maybe_scalar(np.floor(x))


@operation("minimum", description="Elementwise minimum of two values.")
def minimum(a: Any, b: Any) -> Any:
    return _maybe_scalar(np.minimum(a, b))


@operation("maximum", description="Elementwise maximum of two values.")
def maximum(a: Any, b: Any) -> Any:
    return _maybe_scalar(np.maximum(a, b))


@operation("min", description="Elementwise minimum of one or more values.")
def min(*values: Any, **named: Any) -> Any:  # noqa: A001 - registry name
    items = [*values, *named.values()]
    if not items:
        raise ValueError("min() requires at least one argument.")
    result = items[0]
    for item in items[1:]:
        result = np.minimum(result, item)
    return _maybe_scalar(result)


@operation("max", description="Elementwise maximum of one or more values.")
def max(*values: Any, **named: Any) -> Any:  # noqa: A001 - registry name
    items = [*values, *named.values()]
    if not items:
        raise ValueError("max() requires at least one argument.")
    result = items[0]
    for item in items[1:]:
        result = np.maximum(result, item)
    return _maybe_scalar(result)


@operation("sum", description="Elementwise sum of one or more values.")
def sum(*values: Any, **named: Any) -> Any:  # noqa: A001 - registry name
    items = [*values, *named.values()]
    if not items:
        raise ValueError("sum() requires at least one argument.")
    result = items[0]
    for item in items[1:]:
        result = np.add(result, item)
    return _maybe_scalar(result)


@operation("mean", description="Elementwise mean of one or more values.")
def mean(*values: Any, **named: Any) -> Any:
    items = [*values, *named.values()]
    if not items:
        raise ValueError("mean() requires at least one argument.")
    result = items[0]
    for item in items[1:]:
        result = np.add(result, item)
    return _maybe_scalar(np.true_divide(result, len(items)))


@operation("clip", description="Clamp values between lower and upper bounds.")
def clip(x: Any, lower: Any, upper: Any) -> Any:
    return _maybe_scalar(np.clip(x, lower, upper))


@operation("where", description="Choose values elementwise based on a condition.")
def where(condition: Any, if_true: Any, if_false: Any) -> Any:
    return _maybe_scalar(np.where(condition, if_true, if_false))


@operation("negate", description="Elementwise negation.")
def negate(a: Any) -> Any:
    return _maybe_scalar(np.negative(a))


@operation("ceil", description="Elementwise ceiling.")
def ceil(x: Any) -> Any:
    return _maybe_scalar(np.ceil(x))


@operation("round", description="Round values to a number of decimals.")
def round(x: Any, ndigits: int = 0) -> Any:  # noqa: A001 - registry name
    return _maybe_scalar(np.round(x, decimals=int(ndigits)))


@operation("npv", description="Net present value of periodic cash flows.")
def npv(rate: Any, cash_flows: Any) -> Any:
    """Net present value of periodic cash flows starting at period zero.

    Parameters
    ----------
    rate : float or array
        Per-period discount rate(s); must be greater than ``-1``.
    cash_flows : array-like
        Cash flows indexed by period along the last axis. A one-dimensional
        flow series may be combined with a scalar or array of rates; a
        two-dimensional array is treated as one flow series per simulation.
    """
    rates = np.asarray(rate, dtype=float)
    flows = np.asarray(cash_flows, dtype=float)
    if flows.ndim == 0:
        raise ValueError("cash_flows must contain at least one period.")
    if not np.isfinite(rates).all():
        raise ValueError("rate must be finite.")
    if np.any(rates <= -1.0):
        raise ValueError("rate must be greater than -1.")
    periods = np.arange(flows.shape[-1], dtype=float)
    if flows.ndim == 1:
        if rates.ndim == 0:
            return float(np.sum(flows / (1.0 + rates) ** periods))
        discounted = flows / (1.0 + rates[..., None]) ** periods
        return _maybe_scalar(np.sum(discounted, axis=-1))
    if rates.ndim == 0:
        discounted = flows / ((1.0 + rates) ** periods)
    else:
        discounted = flows / (1.0 + rates[..., None]) ** periods
    return _maybe_scalar(np.sum(discounted, axis=-1))


def _irr_scalar(
    cash_flows: np.ndarray,
    *,
    guess: float,
    tol: float,
    max_iterations: int,
) -> float:
    flows = np.asarray(cash_flows, dtype=float)
    if flows.ndim != 1 or flows.size < 2:
        raise ValueError("irr() requires a one-dimensional cash flow series.")
    if not np.isfinite(flows).all():
        raise ValueError("cash_flows must contain only finite values.")
    if not (np.any(flows > 0) and np.any(flows < 0)):
        raise ValueError(
            "IRR requires cash flows with at least one positive and one negative value."
        )
    rate = float(guess)
    if not math.isfinite(rate) or rate <= -1.0:
        raise ValueError("guess must be finite and greater than -1.")
    periods = np.arange(flows.size, dtype=float)
    for _ in range(max_iterations):
        base = 1.0 + rate
        if base <= 0.0:
            break
        value = float(np.sum(flows / (base**periods)))
        if _builtins.abs(value) <= tol:
            return rate
        derivative = float(np.sum(-periods * flows / (base ** (periods + 1.0))))
        if not math.isfinite(derivative) or derivative == 0.0:
            break
        next_rate = rate - value / derivative
        if not math.isfinite(next_rate) or next_rate <= -1.0:
            break
        if _builtins.abs(next_rate - rate) <= tol:
            rate = next_rate
            value = float(np.sum(flows / ((1.0 + rate) ** periods)))
            if _builtins.abs(value) <= _builtins.max(tol, 1e-9) * _builtins.max(
                1.0, float(np.sum(np.abs(flows)))
            ):
                return rate
            break
        rate = next_rate
    # Fallback to polynomial roots: NPV(r) = 0 is a polynomial in y = 1 + r.
    roots = np.roots(flows)
    candidates = [
        float(root.real - 1.0)
        for root in roots
        if _builtins.abs(root.imag) < 1e-7
        and math.isfinite(float(root.real))
        and root.real > 0.0
    ]
    if candidates:
        return _builtins.min(
            candidates,
            key=lambda item: _builtins.abs(item - float(guess)),
        )
    raise ValueError(
        "Could not find a real internal rate of return greater than -1 "
        f"for cash flows starting from guess={guess!r}."
    )


@operation("irr", description="Internal rate of return of periodic cash flows.")
def irr(
    cash_flows: Any,
    guess: float = 0.1,
    tol: float = 1e-7,
    max_iterations: int = 100,
) -> Any:
    """Internal rate of return solving ``npv(rate, cash_flows) == 0``."""
    if not math.isfinite(float(tol)) or float(tol) <= 0.0:
        raise ValueError("tol must be a positive finite number.")
    if (
        isinstance(max_iterations, bool)
        or not isinstance(max_iterations, (int, np.integer))
        or int(max_iterations) < 1
    ):
        raise ValueError("max_iterations must be a positive integer.")
    flows = np.asarray(cash_flows, dtype=float)
    if flows.ndim == 1:
        return _irr_scalar(
            flows,
            guess=float(guess),
            tol=float(tol),
            max_iterations=int(max_iterations),
        )
    if flows.ndim == 2:
        return np.asarray(
            [
                _irr_scalar(
                    row,
                    guess=float(guess),
                    tol=float(tol),
                    max_iterations=int(max_iterations),
                )
                for row in flows
            ],
            dtype=float,
        )
    raise ValueError(
        "irr() expects a one-dimensional series or a two-dimensional array "
        "of cash flow series."
    )
