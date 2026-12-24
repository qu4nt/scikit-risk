"""Safe AST-based expression DSL for model formulas.

Expressions support numeric arithmetic, comparisons, boolean logic,
conditionals, whitelisted math/finance functions and references to model
nodes. Expressions are parsed with :func:`ast.parse` and interpreted by a
strict AST walker; Python ``eval``/``exec`` are never used. Attribute access,
subscripts, imports, lambdas, comprehensions and calls to unwhitelisted
functions are rejected during validation, before any node values are read or
any expression is evaluated.

All operations are NumPy-aware and evaluate vectorized over simulation arrays
by default. Conditional expressions use :func:`numpy.where`, and boolean
connectives use logical array operations so scalar and array formulas share
the same semantics. Expressions compose naturally with row-wise nodes because
the engine supplies one scalar value per observation.
"""

from __future__ import annotations

import ast
import math
import operator
from collections.abc import Mapping
from typing import Any, Callable

import numpy as np

from .exceptions import (
    ExpressionError,
    ExpressionSyntaxError,
    InvalidParameterError,
    UnknownVariableError,
    UnsafeExpressionError,
)
from .operations import OPERATION_REGISTRY, get_operation, irr, npv

__all__ = [
    "Expression",
    "ExpressionError",
    "ExpressionSyntaxError",
    "MAX_EXPRESSION_LENGTH",
    "UnknownVariableError",
    "UnsafeExpressionError",
    "compile_expression",
    "evaluate",
    "evaluate_expression",
    "expression_from_dict",
    "parse_expression",
    "validate_expression",
]

MAX_EXPRESSION_LENGTH = 4096
_MAX_EXPRESSION_DEPTH = 100

_CONSTANTS: dict[str, Any] = {
    "pi": math.pi,
    "e": math.e,
    "tau": math.tau,
    "inf": math.inf,
    "nan": math.nan,
    "true": True,
    "false": False,
    "none": None,
}


def _maybe_scalar(value: Any) -> Any:
    if isinstance(value, np.ndarray) and value.ndim == 0:
        return value.item()
    if isinstance(value, np.generic):
        return value.item()
    return value


def _logical_result(value: Any) -> Any:
    array = np.asarray(value)
    if array.ndim == 0:
        return bool(array)
    return array.astype(bool)


def _logical_and(left: Any, right: Any) -> Any:
    return _logical_result(np.logical_and(left, right))


def _logical_or(left: Any, right: Any) -> Any:
    return _logical_result(np.logical_or(left, right))


def _round(x: Any, ndigits: int = 0) -> Any:
    return _maybe_scalar(np.round(x, decimals=int(ndigits)))


def _log(x: Any, base: float | None = None) -> Any:
    result = np.log(x)
    if base is not None:
        result = result / np.log(base)
    return _maybe_scalar(result)


def _min(*values: Any) -> Any:
    if not values:
        raise ValueError("min() requires at least one argument.")
    result = values[0]
    for item in values[1:]:
        result = np.minimum(result, item)
    return _maybe_scalar(result)


def _max(*values: Any) -> Any:
    if not values:
        raise ValueError("max() requires at least one argument.")
    result = values[0]
    for item in values[1:]:
        result = np.maximum(result, item)
    return _maybe_scalar(result)


def _clip(x: Any, lower: Any, upper: Any) -> Any:
    return _maybe_scalar(np.clip(x, lower, upper))


def _where(condition: Any, if_true: Any, if_false: Any) -> Any:
    return _maybe_scalar(np.where(condition, if_true, if_false))


_SAFE_FUNCTIONS: dict[str, Callable[..., Any]] = {
    "abs": np.abs,
    "sqrt": np.sqrt,
    "exp": np.exp,
    "expm1": np.expm1,
    "log": _log,
    "log1p": np.log1p,
    "log10": np.log10,
    "log2": np.log2,
    "sin": np.sin,
    "cos": np.cos,
    "tan": np.tan,
    "arcsin": np.arcsin,
    "arccos": np.arccos,
    "arctan": np.arctan,
    "asin": np.arcsin,
    "acos": np.arccos,
    "atan": np.arctan,
    "arctan2": np.arctan2,
    "atan2": np.arctan2,
    "sinh": np.sinh,
    "cosh": np.cosh,
    "tanh": np.tanh,
    "floor": np.floor,
    "ceil": np.ceil,
    "trunc": np.trunc,
    "round": _round,
    "minimum": np.minimum,
    "maximum": np.maximum,
    "min": _min,
    "max": _max,
    "clip": _clip,
    "clamp": _clip,
    "where": _where,
    "ifelse": _where,
    "select": _where,
    "isnan": np.isnan,
    "isfinite": np.isfinite,
    "isinf": np.isinf,
    "sign": np.sign,
    "power": np.power,
    "pow": np.power,
    "mod": np.mod,
    "logical_and": np.logical_and,
    "logical_or": np.logical_or,
    "logical_not": np.logical_not,
    "npv": npv,
    "irr": irr,
}

_BIN_OPS: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Not: np.logical_not,
}

_COMPARE_OPS: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}

_UNSAFE_COMPARE_NAMES: dict[type[ast.cmpop], str] = {
    ast.Is: "is",
    ast.IsNot: "is not",
    ast.In: "in",
    ast.NotIn: "not in",
}

_UNSAFE_NODE_DESCRIPTIONS: dict[type[ast.AST], str] = {
    ast.Attribute: "attribute access",
    ast.Subscript: "subscript access",
    ast.Lambda: "lambda expressions",
    ast.Import: "imports",
    ast.ImportFrom: "imports",
    ast.ListComp: "list comprehensions",
    ast.DictComp: "dict comprehensions",
    ast.SetComp: "set comprehensions",
    ast.GeneratorExp: "generator expressions",
    ast.List: "list literals",
    ast.Tuple: "tuple literals",
    ast.Dict: "dict literals",
    ast.Set: "set literals",
    ast.JoinedStr: "f-strings",
    ast.FormattedValue: "f-strings",
    ast.NamedExpr: "assignment expressions",
    ast.Await: "await expressions",
    ast.Yield: "yield expressions",
    ast.YieldFrom: "yield expressions",
    ast.Starred: "starred expressions",
}


def _allowed_callables() -> dict[str, Callable[..., Any]]:
    callables = dict(_SAFE_FUNCTIONS)
    for name in OPERATION_REGISTRY:
        if name not in callables:
            callables[name] = get_operation(name)
    return callables


def _position(node: ast.AST, source: str) -> int:
    lineno = getattr(node, "lineno", 1) or 1
    col = getattr(node, "col_offset", 0) or 0
    if lineno <= 1:
        return int(col) + 1
    lines = source.splitlines(keepends=True)
    offset = sum(len(line) for line in lines[: lineno - 1])
    return int(offset + col) + 1


def _depth(node: ast.AST) -> int:
    children = list(ast.iter_child_nodes(node))
    if not children:
        return 1
    return 1 + max(_depth(child) for child in children)


class Expression:
    """Compiled, validated safe expression.

    Parameters
    ----------
    source : str
        Expression source text. Node names are referenced directly by name.
    """

    def __init__(self, source: str) -> None:
        if not isinstance(source, str):
            raise ExpressionError(
                "Expression source must be a string.",
                expression=source if isinstance(source, str) else None,
            )
        if not source.strip():
            raise ExpressionSyntaxError(
                "Expression syntax error at position 1: expression is empty.",
                expression=source,
                position=1,
            )
        if len(source) > MAX_EXPRESSION_LENGTH:
            raise ExpressionError(
                f"Expression is too long ({len(source)} characters; maximum "
                f"{MAX_EXPRESSION_LENGTH}).",
                expression=source,
            )
        self.source = source
        try:
            parsed = ast.parse(source, mode="eval")
        except SyntaxError as exc:
            stripped = source.lstrip()
            if stripped.startswith(("import ", "from ")):
                raise UnsafeExpressionError(
                    "Imports are not allowed in expressions at position "
                    f"1 in expression {source!r}.",
                    expression=source,
                    position=1,
                ) from None
            lineno = exc.lineno or 1
            if exc.offset:
                position = _position_from_line_column(
                    source,
                    lineno,
                    exc.offset - 1,
                )
            else:
                last_line = source.splitlines()[-1] if source.splitlines() else source
                position = _position_from_line_column(
                    source,
                    max(1, len(source.splitlines())),
                    len(last_line.rstrip()),
                )
            detail = exc.msg or str(exc)
            raise ExpressionSyntaxError(
                f"Expression syntax error at position {position} in "
                f"{source!r}: {detail}.",
                expression=source,
                position=position,
            ) from None
        if _depth(parsed.body) > _MAX_EXPRESSION_DEPTH:
            raise UnsafeExpressionError(
                f"Expression exceeds the maximum nesting depth of "
                f"{_MAX_EXPRESSION_DEPTH}.",
                expression=source,
            )
        self._tree = parsed
        self._functions = _allowed_callables()
        self._reference_positions: dict[str, int] = {}
        self._references: list[str] = []
        self._validate(parsed.body, self._functions)
        self.references: tuple[str, ...] = tuple(self._references)

    def _unsafe(
        self,
        message: str,
        node: ast.AST,
        *,
        position: int | None = None,
    ) -> UnsafeExpressionError:
        resolved_position = (
            position if position is not None else _position(node, self.source)
        )
        base = message.rstrip(".")
        return UnsafeExpressionError(
            f"{base} at position {resolved_position} in expression {self.source!r}.",
            expression=self.source,
            position=resolved_position,
        )

    def _validate(
        self,
        node: ast.AST,
        functions: Mapping[str, Callable[..., Any]],
    ) -> None:
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float, complex, bool, str, type(None))):
                raise self._unsafe(
                    f"Unsupported literal type {type(node.value).__name__!r}.",
                    node,
                )
            return
        if isinstance(node, ast.Name):
            if not isinstance(node.ctx, ast.Load):
                raise self._unsafe("Assignment is not allowed in expressions.", node)
            if node.id.startswith("__") or node.id.endswith("__"):
                raise self._unsafe(
                    f"Dunder name {node.id!r} is not allowed in expressions.",
                    node,
                )
            if node.id not in self._reference_positions and node.id not in _CONSTANTS:
                self._reference_positions[node.id] = _position(node, self.source)
                self._references.append(node.id)
            return
        if isinstance(node, ast.BinOp):
            if type(node.op) not in _BIN_OPS:
                operator_name = type(node.op).__name__
                raise self._unsafe(
                    f"Operator {operator_name!r} is not allowed in expressions.",
                    node,
                    position=_position(node, self.source),
                )
            self._validate(node.left, functions)
            self._validate(node.right, functions)
            return
        if isinstance(node, ast.UnaryOp):
            if type(node.op) not in _UNARY_OPS:
                raise self._unsafe(
                    f"Unary operator {type(node.op).__name__!r} is not allowed.",
                    node,
                )
            self._validate(node.operand, functions)
            return
        if isinstance(node, ast.BoolOp):
            if not isinstance(node.op, (ast.And, ast.Or)):
                raise self._unsafe("Boolean operator is not allowed.", node)
            for value in node.values:
                self._validate(value, functions)
            return
        if isinstance(node, ast.Compare):
            for op in node.ops:
                if type(op) not in _COMPARE_OPS:
                    descriptive = _UNSAFE_COMPARE_NAMES.get(
                        type(op),
                        type(op).__name__,
                    )
                    raise self._unsafe(
                        f"Comparison operator {descriptive!r} is not allowed.",
                        node,
                    )
            self._validate(node.left, functions)
            for comparator in node.comparators:
                self._validate(comparator, functions)
            return
        if isinstance(node, ast.IfExp):
            self._validate(node.test, functions)
            self._validate(node.body, functions)
            self._validate(node.orelse, functions)
            return
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                try:
                    callable_text = ast.unparse(node.func)
                except Exception:
                    callable_text = type(node.func).__name__
                raise self._unsafe(
                    "Attribute, subscript and computed function calls are not "
                    f"allowed in expressions (got {callable_text!r}); only "
                    "direct calls to whitelisted functions are permitted.",
                    node.func if hasattr(node.func, "lineno") else node,
                )
            function_name = node.func.id
            if function_name not in functions:
                allowed = ", ".join(sorted(functions))
                raise self._unsafe(
                    f"Unknown or disallowed function {function_name!r}; "
                    f"allowed functions: {allowed}.",
                    node.func,
                )
            for argument in node.args:
                if isinstance(argument, ast.Starred):
                    raise self._unsafe(
                        "Starred arguments are not allowed in expressions.",
                        argument,
                    )
                self._validate(argument, functions)
            for keyword in node.keywords:
                if keyword.arg is None:
                    raise self._unsafe(
                        "Keyword unpacking is not allowed in expressions.",
                        keyword,
                    )
                self._validate(keyword.value, functions)
            return
        if isinstance(node, ast.Load):
            return
        for node_type, description in _UNSAFE_NODE_DESCRIPTIONS.items():
            if isinstance(node, node_type):
                raise self._unsafe(
                    f"Unsafe expression construct ({description}) is not allowed.",
                    node,
                )
        raise self._unsafe(
            f"Expression construct {type(node).__name__!r} is not allowed.",
            node,
        )

    @property
    def variables(self) -> tuple[str, ...]:
        """Alias for :attr:`references` (referenced variable names)."""
        return self.references

    def position_of(self, variable: str) -> int | None:
        """Return the 1-based source position of a referenced variable."""
        return self._reference_positions.get(variable)

    def _unknown_variable(self, name: str) -> UnknownVariableError:
        position = self._reference_positions.get(name)
        position_text = f" at position {position}" if position is not None else ""
        return UnknownVariableError(
            f"Unknown variable {name!r}{position_text} in expression "
            f"{self.source!r}; the variable is missing from the evaluation "
            "inputs.",
            expression=self.source,
            position=position,
            variable=name,
        )

    def _evaluate_node(self, node: ast.AST, variables: Mapping[str, Any]) -> Any:
        if isinstance(node, ast.Constant):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in variables:
                return variables[node.id]
            if node.id in _CONSTANTS:
                return _CONSTANTS[node.id]
            raise self._unknown_variable(node.id)
        if isinstance(node, ast.BinOp):
            left = self._evaluate_node(node.left, variables)
            right = self._evaluate_node(node.right, variables)
            operation = _BIN_OPS[type(node.op)]
            try:
                return _maybe_scalar(operation(left, right))
            except ZeroDivisionError as exc:
                raise ExpressionError(
                    f"Expression evaluation failed at position "
                    f"{_position(node, self.source)} in {self.source!r}: "
                    "division by zero.",
                    expression=self.source,
                    position=_position(node, self.source),
                ) from exc
            except (TypeError, ValueError) as exc:
                raise ExpressionError(
                    f"Expression evaluation failed at position "
                    f"{_position(node, self.source)} in {self.source!r}: {exc}.",
                    expression=self.source,
                    position=_position(node, self.source),
                ) from exc
        if isinstance(node, ast.UnaryOp):
            operand = self._evaluate_node(node.operand, variables)
            operation = _UNARY_OPS[type(node.op)]
            if isinstance(node.op, ast.Not):
                return _logical_result(operation(operand))
            try:
                return _maybe_scalar(operation(operand))
            except (TypeError, ValueError) as exc:
                raise ExpressionError(
                    f"Expression evaluation failed at position "
                    f"{_position(node, self.source)} in {self.source!r}: {exc}.",
                    expression=self.source,
                    position=_position(node, self.source),
                ) from exc
        if isinstance(node, ast.BoolOp):
            is_and = isinstance(node.op, ast.And)
            result = self._evaluate_node(node.values[0], variables)
            for value_node in node.values[1:]:
                if np.ndim(result) == 0:
                    truth = bool(result)
                    if is_and and not truth:
                        return False
                    if not is_and and truth:
                        return True
                    result = _logical_result(self._evaluate_node(value_node, variables))
                else:
                    value = self._evaluate_node(value_node, variables)
                    result = (
                        _logical_and(result, value)
                        if is_and
                        else _logical_or(result, value)
                    )
            return result
        if isinstance(node, ast.Compare):
            left = self._evaluate_node(node.left, variables)
            result: Any = True
            for op, comparator_node in zip(
                node.ops,
                node.comparators,
                strict=True,
            ):
                right = self._evaluate_node(comparator_node, variables)
                try:
                    comparison = _COMPARE_OPS[type(op)](left, right)
                except (TypeError, ValueError) as exc:
                    raise ExpressionError(
                        f"Expression comparison failed at position "
                        f"{_position(node, self.source)} in {self.source!r}: "
                        f"{exc}.",
                        expression=self.source,
                        position=_position(node, self.source),
                    ) from exc
                result = _logical_and(result, comparison)
                left = right
            return result
        if isinstance(node, ast.IfExp):
            condition = self._evaluate_node(node.test, variables)
            if np.ndim(condition) == 0:
                if bool(condition):
                    return self._evaluate_node(node.body, variables)
                return self._evaluate_node(node.orelse, variables)
            with np.errstate(all="ignore"):
                if_true = self._evaluate_node(node.body, variables)
                if_false = self._evaluate_node(node.orelse, variables)
                return _maybe_scalar(np.where(condition, if_true, if_false))
        if isinstance(node, ast.Call):
            function_name = node.func.id  # validated to be ast.Name
            if (
                function_name in {"where", "ifelse", "select"}
                and len(node.args) == 3
                and not node.keywords
            ):
                condition = self._evaluate_node(node.args[0], variables)
                if np.ndim(condition) == 0:
                    selected = node.args[1] if bool(condition) else node.args[2]
                    return self._evaluate_node(selected, variables)
            function = self._functions[function_name]
            arguments = [
                self._evaluate_node(argument, variables) for argument in node.args
            ]
            keywords = {
                keyword.arg: self._evaluate_node(keyword.value, variables)
                for keyword in node.keywords
                if keyword.arg is not None
            }
            try:
                result = function(*arguments, **keywords)
            except (TypeError, ValueError, ZeroDivisionError) as exc:
                raise ExpressionError(
                    f"Error evaluating function {function_name!r} at position "
                    f"{_position(node.func, self.source)} in {self.source!r}: "
                    f"{exc}.",
                    expression=self.source,
                    position=_position(node.func, self.source),
                ) from exc
            return _maybe_scalar(result)
        raise self._unsafe(
            f"Expression construct {type(node).__name__!r} is not allowed.",
            node,
        )

    @staticmethod
    def _normalize_value(value: Any) -> Any:
        if isinstance(value, (list, tuple)):
            return np.asarray(value)
        return value

    def __getstate__(self) -> dict[str, Any]:
        state = dict(self.__dict__)
        # The registry snapshot contains Python callables that may be local or
        # otherwise unpicklable; rebuild it from the registry on unpickling so
        # models can be sent to spawn-based parallel workers.
        state.pop("_functions", None)
        return state

    def __setstate__(self, state: Mapping[str, Any]) -> None:
        self.__dict__.update(dict(state))
        self._functions = _allowed_callables()

    def evaluate(
        self,
        variables: Mapping[str, Any] | None = None,
        /,
        **kwargs: Any,
    ) -> Any:
        """Evaluate the expression with node values in ``variables``.

        Parameters
        ----------
        variables : mapping of str to Any, optional
            Node values keyed by reference name. Keyword arguments are merged
            on top of this mapping. List/tuple values are converted to NumPy
            arrays so formulas evaluate vectorized by default.
        """
        environment: dict[str, Any] = {}
        if variables is not None:
            if not isinstance(variables, Mapping):
                raise InvalidParameterError(
                    "Expression variables must be provided as a mapping."
                )
            environment.update(
                {key: self._normalize_value(value) for key, value in variables.items()}
            )
        environment.update(
            {key: self._normalize_value(value) for key, value in kwargs.items()}
        )
        return _maybe_scalar(self._evaluate_node(self._tree.body, environment))

    def __call__(self, **variables: Any) -> Any:
        return self.evaluate(variables)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the expression source and referenced node names."""
        return {
            "expression": self.source,
            "variables": list(self.references),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | str) -> Expression:
        """Compile an expression from a string or serialized mapping."""
        if isinstance(data, str):
            return cls(data)
        if not isinstance(data, Mapping):
            raise InvalidParameterError(
                "Expression specification must be a string or mapping."
            )
        source = data.get("expression", data.get("source"))
        if not isinstance(source, str):
            raise InvalidParameterError(
                "Expression specification requires a string 'expression' entry."
            )
        return cls(source)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Expression) and self.source == other.source

    def __hash__(self) -> int:
        return hash((Expression, self.source))

    def __repr__(self) -> str:
        return f"Expression({self.source!r})"


def _position_from_line_column(source: str, lineno: int, col_offset: int) -> int:
    if lineno <= 1:
        return int(col_offset) + 1
    lines = source.splitlines(keepends=True)
    return int(sum(len(line) for line in lines[: lineno - 1]) + col_offset) + 1


def compile_expression(source: str | Expression) -> Expression:
    """Parse and validate an expression, returning an :class:`Expression`."""
    if isinstance(source, Expression):
        return source
    return Expression(source)


# Common aliases
parse_expression = compile_expression


def validate_expression(source: str | Expression) -> Expression:
    """Parse and validate an expression without evaluating it."""
    return compile_expression(source)


def evaluate_expression(
    source: str | Expression,
    variables: Mapping[str, Any] | None = None,
    /,
    **kwargs: Any,
) -> Any:
    """Compile (if needed) and evaluate a safe expression."""
    expression = compile_expression(source)
    return expression.evaluate(variables, **kwargs)


evaluate = evaluate_expression


def expression_from_dict(data: Mapping[str, Any] | str) -> Expression:
    """Compile an expression from its serialized representation."""
    return Expression.from_dict(data)
