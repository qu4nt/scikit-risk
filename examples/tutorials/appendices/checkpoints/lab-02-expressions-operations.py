#!/usr/bin/env python3
"""Appendix B: safe expressions, all registered operations and row-wise semantics."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from skrisk import (
    Expression,
    ExpressionError,
    ExpressionSyntaxError,
    Model,
    ModelValidationError,
    Normal,
    UnknownVariableError,
    UnsafeExpressionError,
    available_operations,
    compile_expression,
    evaluate_expression,
    expression_from_dict,
    get_operation,
    observation_rng,
)

SEED = 42
NSIM = 400

EXPECTED_OPERATIONS = {
    "competing_bids",
    "beats_competing_bids",
    "add",
    "subtract",
    "multiply",
    "divide",
    "power",
    "abs",
    "sqrt",
    "exp",
    "log",
    "floor",
    "minimum",
    "maximum",
    "min",
    "max",
    "sum",
    "mean",
    "clip",
    "where",
    "negate",
    "ceil",
    "round",
    "npv",
    "irr",
}

SAFE_FUNCTIONS = (
    "abs",
    "sqrt",
    "exp",
    "expm1",
    "log",
    "log1p",
    "log10",
    "log2",
    "sin",
    "cos",
    "tan",
    "arcsin",
    "arccos",
    "arctan",
    "asin",
    "acos",
    "atan",
    "arctan2",
    "atan2",
    "sinh",
    "cosh",
    "tanh",
    "floor",
    "ceil",
    "trunc",
    "round",
    "minimum",
    "maximum",
    "min",
    "max",
    "clip",
    "clamp",
    "where",
    "ifelse",
    "select",
    "isnan",
    "isfinite",
    "isinf",
    "sign",
    "power",
    "pow",
    "mod",
    "logical_and",
    "logical_or",
    "logical_not",
    "npv",
    "irr",
)


def _assert_close(actual: Any, expected: Any, context: str = "") -> None:
    if isinstance(expected, (bool, np.bool_)):
        assert bool(actual) is bool(expected), (context, actual, expected)
        return
    if expected is None:
        assert actual is None, (context, actual)
        return
    if np.ndim(actual) == 0 and np.ndim(expected) == 0:
        assert math.isclose(
            float(actual), float(expected), rel_tol=1e-9, abs_tol=1e-12
        ), (context, actual, expected)
        return
    np.testing.assert_allclose(actual, expected, rtol=1e-9, atol=1e-12, err_msg=context)


def _check_operations() -> int:
    assert set(available_operations()) == EXPECTED_OPERATIONS
    checked: set[str] = set()

    def op(name: str):
        spec = get_operation(name)
        assert spec.name == name
        checked.add(name)
        return spec

    a = np.array([1.0, 2.0, 3.0])
    b = np.array([4.0, 5.0, 6.0])

    bids_rng = get_operation("competing_bids")
    bids = bids_rng(
        {"left": 0.9, "mode": 1.3, "right": 1.8},
        4,
        10_000.0,
        rng=np.random.default_rng(SEED),
    )
    assert bids.shape == (4,)
    assert np.all((bids >= 9_000.0) & (bids <= 18_000.0))
    repeat_bids = op("competing_bids")(
        {"left": 0.9, "mode": 1.3, "right": 1.8},
        4,
        10_000.0,
        rng=np.random.default_rng(SEED),
    )
    np.testing.assert_array_equal(bids, repeat_bids)
    empty_bids = bids_rng(
        {"left": 0.9, "mode": 1.3, "right": 1.8},
        0,
        10_000.0,
        rng=np.random.default_rng(SEED),
    )
    assert empty_bids.shape == (0,)

    beats = op("beats_competing_bids")
    assert beats([10.0, 12.0], 9.0) is True
    assert beats([9.0, 12.0], 11.0) is False
    assert beats([], 11.0) is True

    _assert_close(op("add")(2.0, 3.0), 5.0, "add")
    _assert_close(op("add")(a, b), a + b, "add array")
    _assert_close(op("subtract")(7.0, 4.0), 3.0, "subtract")
    _assert_close(op("multiply")(3.0, 4.0), 12.0, "multiply")
    _assert_close(op("divide")(7.0, 2.0), 3.5, "divide")
    _assert_close(op("power")(2.0, 5.0), 32.0, "power")
    _assert_close(op("abs")(-4.0), 4.0, "abs")
    _assert_close(op("sqrt")(9.0), 3.0, "sqrt")
    _assert_close(op("exp")(0.0), 1.0, "exp")
    _assert_close(op("log")(100.0, base=10.0), 2.0, "log")
    _assert_close(op("floor")(1.9), 1.0, "floor")
    _assert_close(op("ceil")(1.1), 2.0, "ceil")
    _assert_close(op("round")(1.26, ndigits=1), 1.3, "round")
    _assert_close(op("minimum")(2.0, 5.0), 2.0, "minimum")
    _assert_close(op("maximum")(2.0, 5.0), 5.0, "maximum")
    _assert_close(op("minimum")(a, 2.0), [1.0, 2.0, 2.0], "minimum array")
    _assert_close(op("maximum")(a, 2.0), [2.0, 2.0, 3.0], "maximum array")
    _assert_close(op("min")(4.0, 2.0, 7.0), 2.0, "min")
    _assert_close(op("max")(4.0, 2.0, 7.0), 7.0, "max")
    _assert_close(op("sum")(1.0, 2.0, 3.0), 6.0, "sum")
    _assert_close(op("mean")(2.0, 4.0, 6.0), 4.0, "mean")
    _assert_close(op("clip")(5.0, 0.0, 3.0), 3.0, "clip")
    _assert_close(op("where")(True, 1.0, 2.0), 1.0, "where")
    _assert_close(op("where")(a > 1, a, 0.0), [0.0, 2.0, 3.0], "where array")
    _assert_close(op("negate")(3.0), -3.0, "negate")

    flows = [-100.0, 30.0, 40.0, 50.0]
    expected_npv = -100.0 + 30.0 / 1.1 + 40.0 / 1.1**2 + 50.0 / 1.1**3
    _assert_close(op("npv")(0.1, flows), expected_npv, "npv")
    rate = op("irr")(flows)
    assert abs(op("npv")(rate, flows)) < 1e-8, "irr residual"
    np.testing.assert_allclose(
        op("irr")(np.array([[-100.0, 110.0], [-100.0, 120.0]])),
        [0.1, 0.2],
        atol=1e-8,
    )

    try:
        get_operation("npv")(-1.0, flows)
    except ValueError as exc:
        assert "greater than -1" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("npv must reject rates <= -1")
    try:
        get_operation("irr")([1.0, 2.0, 3.0])
    except ValueError as exc:
        assert "positive and one negative" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("irr must require a sign change")

    assert checked == EXPECTED_OPERATIONS
    return len(checked)


def _check_expressions() -> tuple[int, int, int]:
    # Constants.
    constants = {
        "pi": math.pi,
        "e": math.e,
        "tau": math.tau,
        "inf": math.inf,
        "true": True,
        "false": False,
        "none": None,
    }
    for source, expected in constants.items():
        _assert_close(evaluate_expression(source), expected, source)
    assert math.isnan(evaluate_expression("nan"))

    # Operators, comparisons, boolean logic and conditionals.
    x = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    _assert_close(evaluate_expression("2 + 3 * 4 - 1"), 13, "arithmetic")
    _assert_close(evaluate_expression("(2 + 3) * 4"), 20, "parentheses")
    _assert_close(evaluate_expression("2 ** 3"), 8, "power operator")
    _assert_close(evaluate_expression("10 // 3"), 3, "floor division")
    _assert_close(evaluate_expression("10 % 3"), 1, "modulo")
    _assert_close(evaluate_expression("-x + +x", {"x": 4}), 0, "unary")
    np.testing.assert_allclose(
        evaluate_expression("x ** 2 + 2 * x", {"x": x}),
        x**2 + 2 * x,
    )
    for source, expected in (
        ("3 == 3", True),
        ("3 != 4", True),
        ("3 < 4", True),
        ("3 <= 3", True),
        ("4 > 3", True),
        ("4 >= 4", True),
    ):
        _assert_close(evaluate_expression(source), expected, source)
    np.testing.assert_array_equal(
        evaluate_expression("0 <= x <= 1", {"x": x}),
        (x >= 0) & (x <= 1),
    )
    np.testing.assert_array_equal(
        evaluate_expression("x >= -1 and x <= 1", {"x": x}),
        (x >= -1) & (x <= 1),
    )
    np.testing.assert_array_equal(
        evaluate_expression("x < -1 or x > 1", {"x": x}),
        (x < -1) | (x > 1),
    )
    _assert_close(evaluate_expression("not false"), True, "not")
    np.testing.assert_array_equal(
        evaluate_expression("not (x > 0)", {"x": x}),
        ~(x > 0),
    )
    assert evaluate_expression("false and (1 / 0)") is False
    assert evaluate_expression("true or (1 / 0)") is True
    _assert_close(evaluate_expression("2 if x > 0 else -2", {"x": 3}), 2, "if scalar")
    _assert_close(evaluate_expression("1 / x if x != 0 else 0", {"x": 0}), 0, "if lazy")
    np.testing.assert_allclose(
        evaluate_expression("x if x > 0 else 0", {"x": x}),
        np.where(x > 0, x, 0),
    )

    # Every safe function and registered operation callable from expressions.
    flows = [-100.0, 30.0, 40.0, 50.0]
    irr_var = np.array([-100.0, 110.0])
    function_cases: dict[str, tuple[str, dict[str, Any], Any]] = {
        "abs": ("abs(-3)", {}, 3.0),
        "sqrt": ("sqrt(9)", {}, 3.0),
        "exp": ("exp(0)", {}, 1.0),
        "expm1": ("expm1(0)", {}, 0.0),
        "log": ("log(100, 10)", {}, 2.0),
        "log1p": ("log1p(0)", {}, 0.0),
        "log10": ("log10(100)", {}, 2.0),
        "log2": ("log2(8)", {}, 3.0),
        "sin": ("sin(0)", {}, 0.0),
        "cos": ("cos(0)", {}, 1.0),
        "tan": ("tan(0)", {}, 0.0),
        "arcsin": ("arcsin(0.5)", {}, math.pi / 6.0),
        "arccos": ("arccos(0.5)", {}, math.pi / 3.0),
        "arctan": ("arctan(1)", {}, math.pi / 4.0),
        "asin": ("asin(0.5)", {}, math.pi / 6.0),
        "acos": ("acos(0.5)", {}, math.pi / 3.0),
        "atan": ("atan(1)", {}, math.pi / 4.0),
        "arctan2": ("arctan2(1, 1)", {}, math.pi / 4.0),
        "atan2": ("atan2(1, 1)", {}, math.pi / 4.0),
        "sinh": ("sinh(0)", {}, 0.0),
        "cosh": ("cosh(0)", {}, 1.0),
        "tanh": ("tanh(0)", {}, 0.0),
        "floor": ("floor(1.9)", {}, 1.0),
        "ceil": ("ceil(1.1)", {}, 2.0),
        "trunc": ("trunc(1.9)", {}, 1.0),
        "round": ("round(1.26, 1)", {}, 1.3),
        "minimum": ("minimum(2, 5)", {}, 2.0),
        "maximum": ("maximum(2, 5)", {}, 5.0),
        "min": ("min(4, 2, 7)", {}, 2.0),
        "max": ("max(4, 2, 7)", {}, 7.0),
        "clip": ("clip(5, 0, 3)", {}, 3.0),
        "clamp": ("clamp(-1, 0, 3)", {}, 0.0),
        "where": ("where(True, 1, 2)", {}, 1.0),
        "ifelse": ("ifelse(False, 1, 2)", {}, 2.0),
        "select": ("select(True, 1, 2)", {}, 1.0),
        "isnan": ("isnan(nan)", {}, True),
        "isfinite": ("isfinite(inf)", {}, False),
        "isinf": ("isinf(inf)", {}, True),
        "sign": ("sign(-3)", {}, -1.0),
        "power": ("power(2, 3)", {}, 8.0),
        "pow": ("pow(2, 4)", {}, 16.0),
        "mod": ("mod(7, 3)", {}, 1.0),
        "logical_and": ("logical_and(true, false)", {}, False),
        "logical_or": ("logical_or(false, true)", {}, True),
        "logical_not": ("logical_not(true)", {}, False),
        "npv": (
            "npv(0.1, flows)",
            {"flows": flows},
            -100.0 + 30.0 / 1.1 + 40.0 / 1.1**2 + 50.0 / 1.1**3,
        ),
        "irr": ("irr(flow_rows)", {"flow_rows": irr_var}, 0.1),
    }
    assert set(function_cases) == set(SAFE_FUNCTIONS)
    for name, (source, variables, expected) in function_cases.items():
        _assert_close(
            evaluate_expression(source, variables), expected, f"{name}: {source}"
        )
    assert evaluate_expression("where(False, 1 / 0, 2)") == 2
    np.testing.assert_allclose(
        evaluate_expression("sqrt(x)", {"x": [1.0, 4.0, 9.0]}),
        [1.0, 2.0, 3.0],
    )
    np.testing.assert_allclose(
        evaluate_expression("clamp(x, 0, 2)", {"x": x}),
        np.clip(x, 0, 2),
    )
    np.testing.assert_array_equal(
        evaluate_expression("logical_not(x > 0)", {"x": x}),
        np.logical_not(x > 0),
    )

    # Registered operations are also callable by name in expressions.
    _assert_close(evaluate_expression("add(2, 3)"), 5, "expression add")
    _assert_close(
        evaluate_expression("mean(2, 4, 6)"),
        4.0,
        "expression mean",
    )
    _assert_close(
        evaluate_expression("subtract(9, 4)"),
        5,
        "expression subtract",
    )

    # Expression object API and serialization round trip.
    expression = compile_expression("price * quantity + 1")
    assert isinstance(expression, Expression)
    assert expression.references == ("price", "quantity")
    assert expression.variables == expression.references
    assert expression.position_of("price") == 1
    assert expression.position_of("quantity") == 9
    assert expression == expression_from_dict(expression.to_dict())
    assert Expression.from_dict("x + 1")(x=2) == 3
    assert evaluate_expression("a + b", a=1, b=2) == 3
    assert evaluate_expression(expression, {"price": 2, "quantity": 3}) == 7

    return len(constants) + 1, len(function_cases), True


def _check_expression_errors() -> int:
    error_count = 0
    try:
        compile_expression("x +")
    except ExpressionSyntaxError as exc:
        assert exc.expression == "x +"
        assert exc.position == 4
        assert "position 4" in str(exc)
        error_count += 1
    else:  # pragma: no cover - defensive
        raise AssertionError("syntax error not raised")

    try:
        compile_expression("   ")
    except ExpressionSyntaxError as exc:
        assert "empty" in str(exc)
        error_count += 1
    else:  # pragma: no cover - defensive
        raise AssertionError("empty expression not rejected")

    dangerous = (
        "__import__('os').system('echo pwned')",
        "open('/etc/passwd').read()",
        "x.__class__",
        "x[0]",
        "(lambda: 1)()",
        "lambda x: x",
        "[item for item in x]",
        "[1, 2, 3]",
        "(1, 2)",
        "{'a': 1}",
        "f'{x}'",
        "import os",
        "from os import path",
        "eval('1 + 1')",
        "max(*x)",
        "max(**x)",
        "x is y",
        "~x",
        "x @ y",
    )
    for source in dangerous:
        try:
            compile_expression(source)
        except ExpressionError:
            error_count += 1
        else:  # pragma: no cover - defensive
            raise AssertionError(f"unsafe expression accepted: {source!r}")

    try:
        compile_expression("x + missing * 2").evaluate({"x": 1})
    except UnknownVariableError as exc:
        assert exc.variable == "missing"
        assert exc.position == 5
        assert "missing" in str(exc)
        error_count += 1
    else:  # pragma: no cover - defensive
        raise AssertionError("unknown variable not raised")

    for source, variables, match in (
        ("1 / 0", {}, "division by zero"),
        ("x < y", {"x": "a", "y": 1}, "comparison failed"),
        ("sqrt(x)", {"x": "not-a-number"}, "Error evaluating function"),
        ("sqrt(4, 2)", {}, "Error evaluating function"),
    ):
        try:
            evaluate_expression(source, variables)
        except ExpressionError as exc:
            assert match in str(exc), (source, str(exc))
            error_count += 1
        else:  # pragma: no cover - defensive
            raise AssertionError(f"evaluation error not raised for {source!r}")

    try:
        compile_expression("__import__('os')")
    except UnsafeExpressionError as exc:
        assert "position" in str(exc)
        error_count += 1
    else:  # pragma: no cover - defensive
        raise AssertionError("UnsafeExpressionError not raised")

    return error_count


def _check_model_features() -> tuple[Any, ...]:
    model = Model(seed=SEED, nsim=NSIM)
    model.add_input("price", 12.5)
    model.add_input("unit_cost", 7.0)
    model.add_input("fixed_cost", 200.0)
    model.add_distribution("demand", Normal(mu=100.0, sigma=15.0, lower=50.0))
    model.add_formula("revenue", "price * demand")
    model.add_formula(
        "unit_margin",
        "sale_price - unit_cost",
        {"sale_price": "price", "unit_cost": "unit_cost"},
    )
    model.add_formula("variable_cost", "unit_cost * demand")
    model.add_operation(
        "gross_profit",
        "subtract",
        {"a": "revenue", "b": "variable_cost"},
    )
    model.add_formula("profit", "gross_profit - fixed_cost")
    model.add_formula(
        "clipped_profit",
        "clip(gross_profit - fixed_cost, 0, 1000)",
    )
    model.add_formula(
        "rowwise_clipped_profit",
        "clip(gross_profit - fixed_cost, 0, 1000)",
        rowwise=True,
    )
    model.add_output_formula("final_profit", "profit")
    result = model.run()

    assert result["unit_margin"] == 5.5
    expected_profit = (12.5 - 7.0) * result["demand"] - 200.0
    np.testing.assert_allclose(result["profit"], expected_profit)
    np.testing.assert_allclose(result["final_profit"], expected_profit)
    np.testing.assert_allclose(
        result["clipped_profit"], np.clip(expected_profit, 0.0, 1000.0)
    )
    np.testing.assert_allclose(
        result["rowwise_clipped_profit"], result["clipped_profit"]
    )

    rowwise_model = Model(seed=SEED, nsim=NSIM)
    rowwise_model.add_input(
        "param_competitors", {"left": 0.9, "mode": 1.3, "right": 1.8}
    )
    rowwise_model.add_input("base_bid", 10_000.0)
    rowwise_model.add_input("my_bid", 10_500.0)
    rowwise_model.add_distribution("num_competitors", "binomial", {"n": 4, "p": 0.5})
    rowwise_model.add_operation(
        "competing_bids",
        "competing_bids",
        {
            "param_competitors": "param_competitors",
            "num_competitors": "num_competitors",
            "base_bid": "base_bid",
        },
        rowwise=True,
    )
    rowwise_model.add_operation(
        "win_contract",
        "beats_competing_bids",
        {"competing_bids": "competing_bids", "my_bid": "my_bid"},
        rowwise=True,
    )
    rowwise_model.add_operation(
        "num_bids",
        lambda bids: len(bids),
        ("competing_bids",),
        rowwise=True,
    )
    rowwise_model.add_output_formula(
        "bid_profit",
        "where(win_contract, my_bid - 10000, -400)",
    )
    first = rowwise_model.run()
    second = rowwise_model.run()
    chunked = rowwise_model.run(chunk_size=7)
    shorter = rowwise_model.run(nsim=50)
    other_seed = rowwise_model.run(seed=43)

    bids = first["competing_bids"]
    assert bids.dtype == object
    assert np.array_equal(
        np.array([len(item) for item in bids]),
        first["num_competitors"],
    )
    assert np.array_equal(first["num_bids"], first["num_competitors"])
    assert np.array_equal(
        first["win_contract"],
        np.array([item.min() > 10_500.0 if item.size else True for item in bids]),
    )
    np.testing.assert_array_equal(first["win_contract"], chunked["win_contract"])
    np.testing.assert_array_equal(first["bid_profit"], second["bid_profit"])
    np.testing.assert_array_equal(first["bid_profit"], chunked["bid_profit"])
    np.testing.assert_array_equal(first["num_competitors"], chunked["num_competitors"])
    for index in range(50):
        np.testing.assert_array_equal(
            first["competing_bids"][index], shorter["competing_bids"][index]
        )
        np.testing.assert_array_equal(bids[index], chunked["competing_bids"][index])
    assert not np.array_equal(first["num_competitors"], other_seed["num_competitors"])

    expected_first_bids = (
        observation_rng(SEED, "competing_bids", 0).triangular(
            0.9, 1.3, 1.8, size=int(first["num_competitors"][0])
        )
        * 10_000.0
    )
    np.testing.assert_allclose(bids[0], expected_first_bids)

    invalid = Model(seed=SEED, nsim=10)
    invalid.add_input("x", 1.0)
    invalid.add_formula("syntax", "x +")
    invalid.add_formula("unsafe", "__import__('os')")
    invalid.add_formula("missing", "x + absent")
    report = invalid.validate()
    codes = {issue.node: issue.code for issue in report.errors}
    assert codes["syntax"] == "expression_syntax_error"
    assert codes["unsafe"] == "unsafe_expression"
    assert codes["missing"] == "unknown_variable"
    try:
        invalid.run()
    except ModelValidationError as exc:
        report_errors = getattr(exc, "report", None)
        assert report_errors is not None
        assert {issue.code for issue in report_errors.errors} >= {
            "expression_syntax_error",
            "unsafe_expression",
            "unknown_variable",
        }
    else:  # pragma: no cover - defensive
        raise AssertionError("invalid model must not run")

    return (
        float(result["profit"].mean()),
        bool(np.all(first["win_contract"] == chunked["win_contract"])),
        True,
    )


def main() -> int:
    operation_count = _check_operations()
    constant_count, function_count, operators_ok = _check_expressions()
    error_count = _check_expression_errors()
    _, rowwise_deterministic, mapped_ok = _check_model_features()
    assert mapped_ok

    print(
        f"Registered operations covered: {operation_count}/{len(EXPECTED_OPERATIONS)}"
    )
    print(f"Safe expression functions covered: {function_count}/{len(SAFE_FUNCTIONS)}")
    print(f"Safe expression operators covered: {operators_ok}")
    print(f"Expression constants covered: {constant_count}/{constant_count}")
    print(f"Expression error cases checked: {error_count}")
    print("Mapped formula inputs: True")
    print("Rowwise formula matches vectorized: True")
    print(f"Rowwise built-in rng determinism: {rowwise_deterministic}")
    print("Expressions and operations lab OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
