import math

import numpy as np
import pytest
from skrisk import (
    OPERATION_REGISTRY,
    Expression,
    ExpressionError,
    ExpressionSyntaxError,
    InvalidParameterError,
    Model,
    ModelValidationError,
    OperationSpec,
    RiskProject,
    UnknownDistributionError,
    UnknownOperationError,
    UnknownVariableError,
    UnsafeExpressionError,
    available_operations,
    compile_expression,
    evaluate_expression,
    expression_from_dict,
    get_operation,
    irr,
    npv,
    operation,
    operation_from_dict,
    operation_name,
    operation_to_dict,
    parse_expression,
    register_operation,
    validate_expression,
)
from skrisk.rng import DistributionStream


def test_operation_registry_builtins_decorators_and_serialization():
    expected = {
        "add",
        "subtract",
        "multiply",
        "divide",
        "power",
        "abs",
        "sqrt",
        "exp",
        "log",
        "minimum",
        "maximum",
        "min",
        "max",
        "sum",
        "mean",
        "clip",
        "where",
        "npv",
        "irr",
    }
    assert expected <= set(available_operations())
    assert set(OPERATION_REGISTRY) == set(available_operations())

    add = get_operation("add")
    assert isinstance(add, OperationSpec)
    assert add.name == "add"
    assert add.parameters == ("a", "b")
    assert add(2, 3) == 5
    assert callable(add)
    assert add.to_dict() == {"name": "add"}
    assert add.to_reference() == "add"
    assert operation_to_dict(add) == {"name": "add"}
    assert operation_to_dict("add") == {"name": "add"}
    assert operation_from_dict({"name": "add"}) is add
    assert operation_from_dict("add") is add
    assert OperationSpec.from_dict({"name": "add"}) is add
    assert operation_name(add) == "add"
    assert operation_name(add.function) == "add"

    @operation
    def local_triple(value):
        return value * 3

    assert operation_name(local_triple) == "local_triple"
    assert get_operation("local_triple")(4) == 12

    @operation(
        "local_linear",
        description="Linear helper",
        parameters=("value", "slope"),
    )
    def local_linear(value, slope):
        return value * slope + 1

    spec = get_operation("local_linear")
    assert spec.parameters == ("value", "slope")
    assert spec.description == "Linear helper"
    assert local_linear(2, 4) == 9
    assert operation_name(local_linear) == "local_linear"

    def local_direct(x):
        return x - 1

    assert register_operation("local_direct", local_direct) is local_direct
    assert get_operation("local_direct")(3) == 2

    @register_operation("local_mapped", parameters={"input": None})
    def local_mapped(input):
        return input + 10

    assert get_operation("local_mapped").parameters == ("input",)
    assert local_mapped(5) == 15

    def local_shorthand(value):
        return value + 100

    assert register_operation(local_shorthand) is local_shorthand
    assert "local_shorthand" in available_operations()

    def local_replace(value):
        return value + 1

    register_operation("local_replaceable", local_replace)
    with pytest.raises(InvalidParameterError, match="already registered"):
        register_operation(
            "local_replaceable",
            lambda value: value + 2,
        )
    register_operation(
        "local_replaceable",
        lambda value: value + 2,
        replace=True,
    )
    assert get_operation("local_replaceable")(1) == 3

    with pytest.raises(UnknownOperationError, match="Unknown operation"):
        get_operation("definitely_not_registered")
    # UnknownOperationError retains AttributeError compatibility for legacy code.
    assert issubclass(UnknownOperationError, AttributeError)
    with pytest.raises(InvalidParameterError, match="non-empty"):
        operation("")(lambda value: value)
    with pytest.raises(InvalidParameterError, match="callable"):
        register_operation("not_callable", 123)
    with pytest.raises(InvalidParameterError, match="parameter"):
        operation("bad_parameters", parameters=[""])(lambda value: value)
    with pytest.raises(InvalidParameterError, match="more than once"):
        operation("duplicate_parameters", parameters=["a", "a"])(lambda a: a)
    with pytest.raises(InvalidParameterError, match="must be a sequence"):
        operation("bad_parameter_type", parameters="a")(lambda a: a)
    with pytest.raises(UnknownOperationError, match="Unknown operation"):
        operation_to_dict("definitely_not_registered")
    with pytest.raises(InvalidParameterError, match="registered operations"):
        operation_to_dict(lambda value: value)
    with pytest.raises(InvalidParameterError, match="Unknown operation specification"):
        operation_from_dict({"name": "add", "extra": True})
    with pytest.raises(InvalidParameterError, match="string 'name'"):
        operation_from_dict({})
    with pytest.raises(InvalidParameterError, match="registered name or a mapping"):
        operation_from_dict(123)


def test_builtin_operations_are_vectorized():
    a = np.array([1.0, 2.0, 3.0])
    b = np.array([4.0, 5.0, 6.0])
    np.testing.assert_allclose(get_operation("add")(a, b), [5.0, 7.0, 9.0])
    np.testing.assert_allclose(get_operation("subtract")(b, a), [3.0, 3.0, 3.0])
    np.testing.assert_allclose(get_operation("multiply")(a, b), [4.0, 10.0, 18.0])
    np.testing.assert_allclose(get_operation("divide")(b, a), [4.0, 2.5, 2.0])
    np.testing.assert_allclose(get_operation("power")(a, 2), [1.0, 4.0, 9.0])
    np.testing.assert_allclose(get_operation("abs")(-a), a)
    np.testing.assert_allclose(get_operation("sqrt")(a), np.sqrt(a))
    np.testing.assert_allclose(get_operation("exp")(np.zeros(3)), np.ones(3))
    np.testing.assert_allclose(get_operation("log")(np.ones(3)), np.zeros(3))
    np.testing.assert_allclose(
        get_operation("log")(np.array([100.0]), base=10),
        [2.0],
    )
    np.testing.assert_allclose(get_operation("floor")(np.array([1.7])), [1.0])
    np.testing.assert_allclose(get_operation("ceil")(np.array([1.2])), [2.0])
    np.testing.assert_allclose(get_operation("round")(np.array([1.26]), 1), [1.3])
    np.testing.assert_allclose(get_operation("negate")(a), -a)
    np.testing.assert_allclose(get_operation("minimum")(a, 2), [1.0, 2.0, 2.0])
    np.testing.assert_allclose(get_operation("maximum")(a, 2), [2.0, 2.0, 3.0])
    np.testing.assert_allclose(get_operation("min")(a, 2, 0), [0.0, 0.0, 0.0])
    np.testing.assert_allclose(get_operation("max")(a, 2, 5), [5.0, 5.0, 5.0])
    np.testing.assert_allclose(get_operation("sum")(a, b, 1), [6.0, 8.0, 10.0])
    np.testing.assert_allclose(get_operation("mean")(a, b), [2.5, 3.5, 4.5])
    np.testing.assert_allclose(get_operation("clip")(a, 1.5, 2.5), [1.5, 2.0, 2.5])
    np.testing.assert_allclose(
        get_operation("where")(a > 1, a, 0),
        [0.0, 2.0, 3.0],
    )

    assert get_operation("add")(2, 3) == 5
    with pytest.raises(ValueError, match="min\\(\\)"):
        _ = get_operation("min").function()
    with pytest.raises(ValueError, match="max\\(\\)"):
        _ = get_operation("max").function()
    with pytest.raises(ValueError, match="sum\\(\\)"):
        _ = get_operation("sum").function()
    with pytest.raises(ValueError, match="mean\\(\\)"):
        _ = get_operation("mean").function()


def test_npv_and_irr_helpers():
    flows = [-100.0, 30.0, 40.0, 50.0]
    expected = -100.0 + 30.0 / 1.1 + 40.0 / 1.1**2 + 50.0 / 1.1**3
    assert npv(0.1, flows) == pytest.approx(expected)
    with pytest.raises(ValueError, match="at least one period"):
        npv(0.1, 5)
    with pytest.raises(ValueError, match="greater than -1"):
        npv(-1.0, flows)
    with pytest.raises(ValueError, match="finite"):
        npv(float("nan"), flows)

    rates = np.array([0.05, 0.1])
    expected_rates = np.array(
        [
            -100.0 + 30.0 / 1.05 + 40.0 / 1.05**2 + 50.0 / 1.05**3,
            expected,
        ]
    )
    np.testing.assert_allclose(npv(rates, flows), expected_rates)
    two_rows = np.array([[-100.0, 110.0], [-100.0, 120.0]])
    np.testing.assert_allclose(
        npv(0.1, two_rows),
        [0.0, 120.0 / 1.1 - 100.0],
        atol=1e-9,
    )
    np.testing.assert_allclose(
        npv(rates, two_rows),
        [-100.0 + 110.0 / 1.05, -100.0 + 120.0 / 1.1],
    )

    assert irr([-100.0, 110.0]) == pytest.approx(0.1, abs=1e-8)
    rate = irr(flows)
    assert npv(rate, flows) == pytest.approx(0.0, abs=1e-5)
    np.testing.assert_allclose(irr(two_rows), [0.1, 0.2], atol=1e-8)
    # Exercise the polynomial-root fallback when Newton stops early.
    assert irr(flows, guess=0.5, max_iterations=1) == pytest.approx(
        rate,
        abs=1e-6,
    )
    with pytest.raises(ValueError, match="positive and one"):
        irr([1.0, 2.0, 3.0])
    with pytest.raises(ValueError, match="one-dimensional"):
        irr([-100.0])
    with pytest.raises(ValueError, match="finite"):
        irr([-100.0, float("inf")])
    with pytest.raises(ValueError, match="greater than -1"):
        irr([-100.0, 110.0], guess=-1.0)
    with pytest.raises(ValueError, match="tol"):
        irr([-100.0, 110.0], tol=0.0)
    with pytest.raises(ValueError, match="max_iterations"):
        irr([-100.0, 110.0], max_iterations=0)
    with pytest.raises(ValueError, match="one-dimensional series or a two-dimensional"):
        irr(np.ones((2, 2, 2)))


def test_legacy_project_uses_registered_operations_without_subclassing():
    @operation("legacy_power_values")
    def legacy_power_values(base, exponent):
        return base**exponent

    model = RiskProject(seed=3, nsim=8)
    model.add_input("a", 2)
    model.add_input("b", 3)
    model.add_operation("total", "add", ("a", "b"))
    model.add_operation("product", "multiply", {"a": "a", "b": "b"})
    model.add_operation(
        "powered",
        "legacy_power_values",
        {"base": "a", "exponent": "b"},
    )
    model.add_operation("direct", lambda left, right: left + right, ("a", "b"))
    model.add_formula("formula", "total + product * 2", "Formula description")
    model.add_formula(
        "mapped_formula", "left_var + right_var", {"left_var": "a", "right_var": "b"}
    )

    assert model.eval("total") == 5
    assert model.eval("product") == 6
    assert model.eval("powered") == 8
    assert model.eval("direct") == 5
    assert model.eval("formula") == 17
    assert model.eval("mapped_formula") == 5

    model.add_random(
        "volume",
        "triangular",
        {"left": 0.0, "mode": 1.0, "right": 2.0},
    )
    model.add_operation("scaled", "multiply", ("volume", "b"))
    scaled = model.eval("scaled")
    assert scaled.shape == (8,)
    np.testing.assert_allclose(scaled, model.nodes["volume"]["value"] * 3)

    model.add_formula(
        "npv_value", "npv(rate, flows)", {"rate": "rate_node", "flows": "flows_node"}
    )
    model.add_input("rate_node", 0.1)
    model.add_input("flows_node", [-100.0, 110.0])
    assert model.eval("npv_value") == pytest.approx(0.0, abs=1e-8)

    model.add_operation("unknown", "missing_registered_operation", ("a",))
    with pytest.raises(UnknownOperationError, match="missing_registered_operation"):
        model.eval("unknown")

    with pytest.raises(UnsafeExpressionError):
        model.add_formula("unsafe", "__import__('os').system('echo no')")
    model.add_formula("missing_formula", "a + missing_node")
    with pytest.raises(UnknownVariableError, match="missing_node"):
        model.eval("missing_formula")

    with pytest.raises(UnknownDistributionError, match="Unknown legacy distribution"):
        model.add_random("bad_random", "unknown_distribution_name", {})
        model.eval("bad_random")


def test_model_operations_from_registry_and_formula_pipeline():
    @operation("model_scale_value")
    def model_scale_value(value, factor):
        return value * factor

    model = Model(seed=9, nsim=40)
    model.add_input("value", 2.0)
    model.add_input("factor", 3.0)
    model.add_operation(
        "scaled",
        "model_scale_value",
        {"value": "value", "factor": "factor"},
    )
    model.add_operation("summed", "add", ("value", "factor"))
    model.add_output(
        "combined",
        lambda scaled, summed: scaled + summed,
        ("scaled", "summed"),
    )

    result = model.run()
    assert result["scaled"] == 6.0
    assert result["summed"] == 5.0
    assert result["combined"] == 11.0
    assert result.node_metadata["scaled"]["operation"] == "model_scale_value"
    assert result.node_metadata["summed"]["operation"] == "add"

    model = Model(seed=5, nsim=30)
    model.add_input("scale", 2.0)
    model.add_distribution("x", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_operation("scaled", "multiply", {"a": "x", "b": "scale"})
    model.add_output_formula("out", "scaled + 1")
    baseline = model.run()
    chunked = model.run(chunk_size=7)
    np.testing.assert_allclose(baseline["scaled"], baseline["x"] * 2.0)
    np.testing.assert_allclose(baseline["out"], baseline["scaled"] + 1.0)
    np.testing.assert_array_equal(baseline["out"], chunked["out"])

    unknown = Model(seed=1, nsim=5)
    unknown.add_input("x", 1)
    unknown.add_operation("bad", "no_such_operation", ("x",))
    unknown.add_output("out", lambda bad: bad, ("bad",))
    report = unknown.validate()
    issue = next(
        item
        for item in report.errors
        if item.code == "unknown_operation" and item.node == "bad"
    )
    assert "no_such_operation" in issue.message
    with pytest.raises(UnknownOperationError, match="no_such_operation"):
        unknown.run()

    wrong_arity = Model(seed=1, nsim=5)
    wrong_arity.add_input("x", 1)
    wrong_arity.add_operation("bad", "add", ("x",))
    wrong_arity.add_output("out", lambda bad: bad, ("bad",))
    report = wrong_arity.validate()
    assert any(
        item.node == "bad" and "signature mismatch" in item.message
        for item in report.errors
    )


def test_model_formulas_are_vectorized_and_chunk_invariant():
    model = Model(seed=11, nsim=97)
    model.add_input("rate", 0.5)
    model.add_distribution("base", "normal", {"loc": 10.0, "scale": 2.0})
    model.add_formula("gross", "base * (1 + rate)", "Gross value")
    model.add_formula("bounded", "clip(gross, 0, 30)")
    model.add_formula("is_large", "bounded > 15")
    model.add_output_formula(
        "result",
        "sqrt(bounded) + 1 if bounded >= 0 else 0",
    )
    model.add_formula(
        "mapped",
        "cost * (1 + tax_rate)",
        {"cost": "base", "tax_rate": "rate"},
    )

    baseline = model.run()
    chunked = model.run(chunk_size=7)

    assert baseline["gross"].shape == (97,)
    np.testing.assert_allclose(baseline["gross"], baseline["base"] * 1.5)
    np.testing.assert_allclose(
        baseline["bounded"],
        np.clip(baseline["gross"], 0.0, 30.0),
    )
    assert baseline["is_large"].dtype == bool
    np.testing.assert_array_equal(
        baseline["is_large"],
        baseline["bounded"] > 15,
    )
    np.testing.assert_allclose(
        baseline["result"],
        np.where(
            baseline["bounded"] >= 0,
            np.sqrt(baseline["bounded"]) + 1,
            0,
        ),
    )
    np.testing.assert_allclose(baseline["mapped"], baseline["base"] * 1.5)
    for node in baseline:
        np.testing.assert_array_equal(baseline[node], chunked[node])
    assert baseline.node_metadata["gross"]["description"] == "Gross value"
    assert baseline.node_metadata["gross"]["expression"] == "base * (1 + rate)"
    assert baseline.node_metadata["result"]["expression"] == (
        "sqrt(bounded) + 1 if bounded >= 0 else 0"
    )
    assert baseline.node_metadata["mapped"]["incoming_nodes"] == {
        "cost": "base",
        "tax_rate": "rate",
    }


def test_formulas_compose_with_rowwise_nodes_and_ragged_values():
    model = Model(seed=13, nsim=60)
    model.add_distribution("counts", "binomial", {"n": 3, "p": 0.5})
    model.add_operation(
        "bids",
        lambda count, rng: rng.uniform(size=int(count)),
        {"count": "counts"},
        rowwise=True,
    )
    model.add_operation(
        "best_bid",
        lambda bids: float(bids.min()) if bids.size else float("inf"),
        ("bids",),
        rowwise=True,
    )
    model.add_formula("doubled_best", "best_bid * 2 if isfinite(best_bid) else -1")
    model.add_formula("row_flag", "best_bid < 0.5", rowwise=True)
    model.add_output_formula("score", "where(row_flag, doubled_best, 0)")

    baseline = model.run()
    chunked = model.run(chunk_size=11)
    assert baseline["bids"].dtype == object
    assert baseline["row_flag"].dtype == bool
    assert baseline["doubled_best"].shape == (60,)
    finite = np.isfinite(baseline["best_bid"])
    np.testing.assert_allclose(
        baseline["doubled_best"],
        np.where(finite, baseline["best_bid"] * 2, -1),
    )
    np.testing.assert_array_equal(
        baseline["score"],
        np.where(baseline["row_flag"], baseline["doubled_best"], 0),
    )
    for node in ("doubled_best", "row_flag", "score"):
        np.testing.assert_array_equal(baseline[node], chunked[node])


def test_expression_arithmetic_comparisons_booleans_and_conditionals():
    assert evaluate_expression("2 + 3 * 4 - 1") == 13
    assert evaluate_expression("(2 + 3) * 4") == 20
    assert evaluate_expression("2 ** 3 ** 2") == 512
    assert evaluate_expression("10 // 3") == 3
    assert evaluate_expression("10 % 3") == 1
    assert evaluate_expression("x ** 2 + 2 * x - -(x + 1)", {"x": 3}) == 19
    assert evaluate_expression("+x", {"x": 4}) == 4

    x = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    np.testing.assert_allclose(
        evaluate_expression("x ** 2 + 2 * x", {"x": x}),
        x**2 + 2 * x,
    )
    np.testing.assert_allclose(
        evaluate_expression("x * 2", x=[1, 2, 3]),
        np.array([2, 4, 6]),
    )

    mask = evaluate_expression("x >= -1 and x <= 1", {"x": x})
    assert mask.dtype == bool
    np.testing.assert_array_equal(mask, (x >= -1) & (x <= 1))
    np.testing.assert_array_equal(
        evaluate_expression("not (x > 0)", {"x": x}),
        ~(x > 0),
    )
    np.testing.assert_array_equal(
        evaluate_expression("x < -1 or x > 1", {"x": x}),
        (x < -1) | (x > 1),
    )
    np.testing.assert_allclose(
        evaluate_expression("x * 10 if x > 0 else -x", {"x": x}),
        np.where(x > 0, x * 10, -x),
    )
    assert evaluate_expression("10 / x if x != 0 else 0", {"x": 0}) == 0
    assert evaluate_expression("x != 0 and 10 / x > 1", {"x": 0}) is False
    assert evaluate_expression("x == 0 or 10 / x > 1", {"x": 0}) is True
    assert evaluate_expression("a < b < c", {"a": 1, "b": 2, "c": 3}) is True
    assert evaluate_expression("a < b < c", {"a": 1, "b": 4, "c": 3}) is False

    categories = np.array(["low", "high", "low"])
    np.testing.assert_array_equal(
        evaluate_expression('category == "high"', {"category": categories}),
        np.array([False, True, False]),
    )
    assert evaluate_expression('category == "high"', {"category": "high"}) is True


def test_expression_math_functions_constants_and_serialization():
    x = np.array([0.0, 1.0, 4.0])
    np.testing.assert_allclose(evaluate_expression("sqrt(x)", {"x": x}), np.sqrt(x))
    np.testing.assert_allclose(
        evaluate_expression("abs(x - 2) + min(x, 1) + max(x, 1)", {"x": x}),
        np.abs(x - 2) + np.minimum(x, 1) + np.maximum(x, 1),
    )
    np.testing.assert_allclose(
        evaluate_expression("clip(x, 0, 2)", {"x": x}),
        np.clip(x, 0, 2),
    )
    np.testing.assert_allclose(
        evaluate_expression("log(exp(x))", {"x": x}),
        x,
        atol=1e-12,
    )
    np.testing.assert_allclose(
        evaluate_expression("log(100, 10)"),
        np.array(2.0),
    )
    assert evaluate_expression("sin(0)") == pytest.approx(0.0)
    assert evaluate_expression("pi") == pytest.approx(math.pi)
    assert evaluate_expression("e") == pytest.approx(math.e)
    assert evaluate_expression("where(True, 1, 2)") == 1
    assert evaluate_expression("where(False, 1 / 0, 2)") == 2
    assert evaluate_expression("true and not false") is True
    assert evaluate_expression("round(1.26, 1)") == pytest.approx(1.3)

    expression = compile_expression("price * quantity + 1")
    assert isinstance(expression, Expression)
    assert expression.source == "price * quantity + 1"
    assert expression.references == ("price", "quantity")
    assert expression.variables == expression.references
    assert expression.position_of("price") == 1
    assert expression.position_of("quantity") == 9
    assert validate_expression("price * quantity + 1") == expression
    assert parse_expression("price * quantity + 1") == expression
    assert expression(price=2, quantity=3) == 7
    assert expression.evaluate({"price": 2, "quantity": 3}) == 7
    assert evaluate_expression(expression, {"price": 2, "quantity": 3}) == 7
    assert evaluate_expression("a + b", a=1, b=2) == 3

    payload = expression.to_dict()
    assert payload == {
        "expression": "price * quantity + 1",
        "variables": ["price", "quantity"],
    }
    restored = expression_from_dict(payload)
    assert restored == expression
    assert restored(price=2, quantity=3) == 7
    assert Expression.from_dict("x + 1")(x=2) == 3
    assert repr(expression) == "Expression('price * quantity + 1')"
    assert hash(expression) == hash(parse_expression(expression.source))
    with pytest.raises(InvalidParameterError, match="string or mapping"):
        Expression.from_dict(123)
    with pytest.raises(InvalidParameterError, match="string 'expression'"):
        Expression.from_dict({"source": 1})
    with pytest.raises(ExpressionError, match="string"):
        compile_expression(123)  # type: ignore[arg-type]
    with pytest.raises(ExpressionError, match="too long"):
        compile_expression("1" * 5000)
    with pytest.raises(ExpressionError, match="nesting depth"):
        compile_expression("+".join(["1"] * 120))
    with pytest.raises(InvalidParameterError, match="mapping"):
        expression.evaluate([("price", 2)])


def test_expression_syntax_and_missing_variable_errors_are_actionable():
    with pytest.raises(ExpressionSyntaxError) as info:
        compile_expression("x +")
    error = info.value
    assert error.expression == "x +"
    assert error.position == 4
    assert "position 4" in str(error)
    assert "syntax error" in str(error).lower()

    with pytest.raises(ExpressionSyntaxError, match="empty"):
        compile_expression("   ")
    with pytest.raises(ExpressionSyntaxError, match="position"):
        compile_expression("(x + 1")
    with pytest.raises(ExpressionError, match="Comparison"):
        compile_expression("x is y")
    with pytest.raises(ExpressionError, match="Unary operator"):
        compile_expression("~x")
    with pytest.raises(UnsafeExpressionError, match="Operator"):
        evaluate_expression("x @ y", {"x": 1, "y": 2})

    expression = compile_expression("x + missing * 2")
    with pytest.raises(UnknownVariableError) as info:
        expression.evaluate({"x": 1})
    missing = info.value
    assert missing.variable == "missing"
    assert missing.position == 5
    assert "missing" in str(missing)
    assert "position 5" in str(missing)
    with pytest.raises(UnknownVariableError, match="missing"):
        evaluate_expression("x + missing", {"x": 1})
    with pytest.raises(ExpressionError, match="division by zero"):
        evaluate_expression("1 / 0")
    with pytest.raises(ExpressionError, match="comparison failed"):
        evaluate_expression("x < y", {"x": "a", "y": 1})
    with pytest.raises(ExpressionError, match="Error evaluating function"):
        evaluate_expression("sqrt(x)", {"x": "not-a-number"})
    with pytest.raises(ExpressionError, match="position"):
        evaluate_expression("sqrt(x, 2)", {"x": 4})


@pytest.mark.parametrize(
    "dangerous_expression",
    [
        "__import__('os').system('echo pwned')",
        "open('/etc/passwd').read()",
        "x.__class__.__bases__[0]().__subclasses__()",
        "().__class__",
        "(lambda: 1)()",
        "lambda x: x",
        "[item for item in x]",
        "{key: value for key in x}",
        "{item for item in x}",
        "(item for item in x)",
        "[1, 2, 3]",
        "(1, 2)",
        "eval('1 + 1')",
        "exec('1 + 1')",
        "globals()",
        "getattr(x, 'real')",
        "x[0]",
        "f'{x}'",
        "__builtins__",
        "x.__dict__",
        "import os",
        "from os import path",
        "x if y else (z := 1)",
    ],
)
def test_dangerous_expressions_are_rejected_before_evaluation(dangerous_expression):
    with pytest.raises(ExpressionError):
        compile_expression(dangerous_expression)


def test_model_rejects_unsafe_expressions_before_any_evaluation(monkeypatch):
    model = Model(seed=1, nsim=10)
    model.add_input("x", 1)
    model.add_distribution("d", "normal", {})
    model.add_formula(
        "unsafe",
        "__import__('os').system('echo pwned')",
    )
    model.add_output_formula("out", "x + 1")

    def fail_if_sampled(*args, **kwargs):
        raise AssertionError("sampling must not start for invalid formulas")

    monkeypatch.setattr(DistributionStream, "sample", fail_if_sampled)
    report = model.validate()
    issue = next(
        item
        for item in report.errors
        if item.node == "unsafe" and item.code == "unsafe_expression"
    )
    assert "position" in issue.message
    with pytest.raises(UnsafeExpressionError):
        model.run()


def test_model_formula_validation_syntax_missing_variable_and_ordering():
    syntax_model = Model(seed=1, nsim=5)
    syntax_model.add_input("x", 1)
    syntax_model.add_formula("bad", "x +")
    syntax_model.add_output_formula("out", "x + 1")
    report = syntax_model.validate()
    issue = next(item for item in report.errors if item.node == "bad")
    assert issue.code == "expression_syntax_error"
    assert "position" in issue.message
    with pytest.raises(ExpressionSyntaxError, match="bad"):
        syntax_model.run()

    missing_model = Model(seed=1, nsim=5)
    missing_model.add_input("x", 1)
    missing_model.add_formula("bad", "x + missing * 2")
    missing_model.add_output_formula("out", "x + 1")
    report = missing_model.validate()
    issue = next(item for item in report.errors if item.node == "bad")
    assert issue.code == "unknown_variable"
    assert "missing" in issue.message
    assert "position" in issue.message
    with pytest.raises(UnknownVariableError, match="missing"):
        missing_model.run()

    output_model = Model(seed=1, nsim=5)
    output_model.add_input("x", 1)
    output_model.add_output_formula("out", "x + 1")
    output_model.add_formula("bad", "out + 1")
    report = output_model.validate()
    assert any(
        issue.code == "output_as_input" and issue.node == "bad"
        for issue in report.errors
    )

    non_string = Model(seed=1, nsim=5)
    non_string.add_input("x", 1)
    non_string.add_formula("bad", 123)  # type: ignore[arg-type]
    with pytest.raises(ExpressionError, match="string"):
        non_string.run()

    bad_rowwise = Model(seed=1, nsim=5)
    bad_rowwise.add_input("x", 1)
    bad_rowwise.add_formula("bad", "x + 1", rowwise="yes")  # type: ignore[arg-type]
    report = bad_rowwise.validate()
    assert any(
        issue.node == "bad" and "rowwise must be a boolean" in issue.message
        for issue in report.errors
    )

    mapping_sequence = Model(seed=1, nsim=5)
    mapping_sequence.add_input("first", 2)
    mapping_sequence.add_input("second", 3)
    mapping_sequence.add_formula(
        "sum",
        "a + b",
        incoming_nodes=("first", "second"),
    )
    mapping_sequence.add_output_formula("out", "sum * 2")
    assert mapping_sequence.run()["out"] == 10

    too_many = Model(seed=1, nsim=5)
    too_many.add_input("x", 1)
    with pytest.raises(ModelValidationError, match="incoming_nodes"):
        too_many.add_formula("bad", "x + 1", incoming_nodes=("x", "extra"))
