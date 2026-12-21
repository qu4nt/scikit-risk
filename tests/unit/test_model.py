import numpy as np
import pytest
from skrisk import (
    CycleError,
    InvalidParameterError,
    Model,
    ModelValidationError,
    SerializationError,
    SimulationResult,
    SkriskError,
    UnknownDistributionError,
    ValidationReport,
)
from skrisk.rng import DistributionStream


def test_diamond_model_evaluates_shared_node_once(monkeypatch):
    model = Model(seed=7, nsim=100)
    model.add_distribution(
        "shared",
        "triangular",
        {"left": 0.0, "mode": 1.0, "right": 2.0},
    )
    model.add_operation("left", lambda value: value * 2, ("shared",))
    model.add_operation("right", lambda value: value + 1, ("shared",))
    model.add_output("diff", lambda left, right: left - right, ("left", "right"))

    calls = []
    original = DistributionStream.sample

    def counting_sampler(stream, start, stop):
        calls.append(stream.node_name)
        return original(stream, start, stop)

    monkeypatch.setattr(DistributionStream, "sample", counting_sampler)
    result = model.run()

    assert calls == ["shared"]
    np.testing.assert_allclose(result["left"], result["shared"] * 2)
    np.testing.assert_allclose(result["right"], result["shared"] + 1)
    np.testing.assert_allclose(result["diff"], result["shared"] - 1)


def test_topological_evaluation_ignores_declaration_order():
    model = Model(seed=3, nsim=50)
    model.add_output(
        "total",
        lambda left, right: left + right,
        ("left", "right"),
    )
    model.add_operation("left", lambda base: base * 2, ("base",))
    model.add_operation("right", lambda base: base + 1, ("base",))
    model.add_distribution(
        "base",
        "triangular",
        {"left": 1.0, "mode": 2.0, "right": 3.0},
    )

    result = model.run()

    np.testing.assert_allclose(result["left"], result["base"] * 2)
    np.testing.assert_allclose(result["right"], result["base"] + 1)
    np.testing.assert_allclose(
        result["total"],
        result["base"] * 2 + result["base"] + 1,
    )


def test_repeated_runs_are_reproducible_and_fresh():
    model = Model(
        seed=42,
        nsim=80,
        metadata={"name": "repeatable", "assumptions": ["test"]},
    )
    model.add_input("bid", 100)
    model.add_distribution(
        "cost",
        "triangular",
        {"left": 80, "mode": 95, "right": 130},
    )
    model.add_output("profit", lambda bid, cost: bid - cost, ("bid", "cost"))

    first = model.run()
    second = model.run()

    assert isinstance(first, SimulationResult)
    assert first is not second
    assert first.seed == second.seed == 42
    assert first.nsim == second.nsim == 80
    assert first.rng_scheme_version == second.rng_scheme_version
    assert first.metadata == {"name": "repeatable", "assumptions": ["test"]}
    assert first.metadata is not model.metadata
    assert first["profit"] is not second["profit"]
    np.testing.assert_array_equal(first["profit"], second["profit"])
    assert set(first.outputs) == {"profit"}
    assert first.output_names == ("profit",)
    assert first.get("missing", "fallback") == "fallback"
    assert "profit" in first
    assert len(first) == len(tuple(first.keys()))


def test_repeated_runs_with_different_seed_differ():
    model = Model(seed=1, nsim=40)
    model.add_distribution(
        "x",
        "normal",
        {"loc": 0.0, "scale": 1.0},
    )
    model.add_output("out", lambda x: x, ("x",))

    first = model.run()
    second = model.run(seed=2)

    assert not np.allclose(first["out"], second["out"])


def test_cycle_is_reported_and_rejected_before_sampling():
    model = Model(seed=1, nsim=10)
    model.add_operation("a", lambda b: b, ("b",))
    model.add_operation("b", lambda a: a, ("a",))

    report = model.validate()
    assert not report.is_valid
    assert any(issue.code == "cycle" for issue in report.errors)
    with pytest.raises(CycleError, match="cycle"):
        model.run()


def test_invalid_edge_is_rejected_before_sampling(monkeypatch):
    model = Model(seed=1, nsim=10)
    model.add_distribution(
        "dist",
        "triangular",
        {"left": 0.0, "mode": 1.0, "right": 2.0},
    )
    model.add_output("out", lambda dist, missing: dist, ("dist", "missing"))

    def fail_if_sampled(*args, **kwargs):
        raise AssertionError("sampling must not start for an invalid model")

    monkeypatch.setattr(DistributionStream, "sample", fail_if_sampled)

    report = model.validate()
    assert any(issue.code == "unknown_dependency" for issue in report.errors)
    with pytest.raises(ModelValidationError, match="unknown node 'missing'"):
        model.run()


def test_duplicate_invalid_names_and_output_dependencies():
    model = Model(seed=1, nsim=5)
    model.add_input("x", 1)
    with pytest.raises(ModelValidationError, match="already exists"):
        model.add_input("x", 2)
    with pytest.raises(ModelValidationError, match="non-empty"):
        model.add_input("", 2)
    for invalid_name in ("bad name", "1st", "a-b"):
        with pytest.raises(ModelValidationError, match="valid identifier"):
            model.add_input(invalid_name, 2)

    model.add_output("out", lambda x: x, ("x",))
    model.add_operation("bad", lambda out: out, ("out",))
    report = model.validate()
    assert any(
        issue.code == "output_as_input"
        and issue.node == "bad"
        and "Output node 'out'" in issue.message
        for issue in report.errors
    )


def test_invalid_distribution_and_parameters_validation(monkeypatch):
    model = Model(seed=1, nsim=5)
    model.add_distribution("bad", "not_a_distribution", {})
    with pytest.raises(UnknownDistributionError, match="unsupported distribution"):
        model.run()

    model = Model(seed=1, nsim=5)
    model.add_distribution("bad_size", "normal", {"size": 4})
    with pytest.raises(InvalidParameterError, match="must not include 'size'"):
        model.run()

    model = Model(seed=1, nsim=5)
    model.add_distribution("bad_params", "normal", {"unknown": 1})
    with pytest.raises(InvalidParameterError, match="Invalid parameters"):
        model.run()

    model = Model(seed=1, nsim=5)
    model.add_distribution(
        "bad_triangular",
        "triangular",
        {"left": 2.0, "mode": 1.0, "right": 0.0},
    )

    def fail_if_sampled(*args, **kwargs):
        raise AssertionError("sampling must not start for an invalid model")

    monkeypatch.setattr(DistributionStream, "sample", fail_if_sampled)
    report = model.validate()
    assert any(
        issue.code == "invalid_parameter" and issue.node == "bad_triangular"
        for issue in report.errors
    )
    with pytest.raises(InvalidParameterError, match="left <= mode <= right"):
        model.run()


def test_validation_collects_all_errors_in_one_pass():
    model = Model(seed=1, nsim=5)
    model.add_distribution("bad_dist", "not_a_distribution", {})
    model.add_distribution("bad_params", "normal", {"scale": -1})
    model.add_operation("bad_dep", lambda x: x, ("missing",))
    model.add_operation("bad_arity", lambda x, y: x + y, ("bad_params",))
    model.set_correlations(("bad_dist",), [[1.0]])

    report = model.validate()

    assert isinstance(report, ValidationReport)
    assert not report.is_valid
    assert not report
    codes = {issue.code for issue in report.errors}
    assert {
        "unknown_distribution",
        "invalid_parameter",
        "unknown_dependency",
        "invalid_correlation",
    } <= codes
    nodes = {issue.node for issue in report.errors}
    assert {"bad_dist", "bad_params", "bad_dep", "bad_arity"} <= nodes
    assert all(issue.severity == "error" for issue in report.errors)

    with pytest.raises(ModelValidationError) as exc_info:
        report.raise_for_errors()
    assert exc_info.value.report is report
    message = str(exc_info.value)
    for expected in ("bad_dist", "bad_params", "bad_dep", "bad_arity"):
        assert expected in message


def test_operation_arity_validation():
    model = Model(seed=1, nsim=5)
    model.add_input("x", 1)
    model.add_output("too_many_expected", lambda x, y: x + y, ("x",))
    model.add_output(
        "bad_keyword",
        lambda x, required: x + required,
        {"x": "x"},
    )
    model.add_output("varargs_ok", lambda *args: sum(args), ("x",))

    report = model.validate()
    arity_issues = [
        issue
        for issue in report.errors
        if issue.code == "invalid_parameter" and "signature mismatch" in issue.message
    ]
    assert {issue.node for issue in arity_issues} == {
        "too_many_expected",
        "bad_keyword",
    }
    assert all(issue.node != "varargs_ok" for issue in report.errors)


def test_correlation_validation():
    model = Model(seed=1, nsim=5)
    model.add_input("constant", 1)
    model.add_distribution("a", "normal", {})
    model.add_distribution("b", "normal", {})
    model.add_output("total", lambda a, b: a + b, ("a", "b"))
    model.set_correlations(("a", "b"), [[1.0, 0.2], [0.2, 1.0]])

    valid_report = model.validate()
    assert valid_report.is_valid
    result = model.run()
    assert result["total"].shape == (5,)
    assert result.correlation_diagnostics["groups"][0]["nodes"] == ["a", "b"]

    invalid = Model(seed=1, nsim=5)
    invalid.add_distribution("a", "normal", {})
    invalid.add_distribution("b", "normal", {})
    invalid.set_correlations(("a", "b"), [[1.0, 0.2]])
    invalid.set_correlations(("a", "missing"), [[1.0, 0.2], [0.2, 1.0]])
    invalid.set_correlations(("a", "constant"), [[1.0, 0.2], [0.2, 1.0]])
    invalid.add_input("constant", 1)

    report = invalid.validate()
    messages = "\n".join(issue.message for issue in report.errors)
    assert "dimensions" in messages
    assert "unknown node 'missing'" in messages
    assert "must be a distribution node" in messages


def test_validation_warnings_for_unreachable_and_no_outputs():
    model = Model(seed=1, nsim=5)
    model.add_input("x", 1)
    model.add_input("unused", 2)
    model.add_output("out", lambda x: x, ("x",))

    report = model.validate()
    assert report.is_valid
    warnings = {issue.code: issue for issue in report.warnings}
    assert warnings["unreachable_node"].node == "unused"
    assert warnings["unreachable_node"].severity == "warning"
    assert model.run()["out"] == 1

    no_outputs = Model(seed=1, nsim=5)
    no_outputs.add_input("x", 1)
    report = no_outputs.validate()
    assert report.is_valid
    assert any(issue.code == "no_outputs" for issue in report.warnings)


def test_exception_hierarchy():
    for error_type in (
        ModelValidationError,
        CycleError,
        UnknownDistributionError,
        InvalidParameterError,
        SerializationError,
    ):
        assert issubclass(error_type, SkriskError)
    assert issubclass(CycleError, ModelValidationError)
    assert issubclass(UnknownDistributionError, ModelValidationError)
    assert issubclass(InvalidParameterError, ModelValidationError)


def test_operation_keyword_mapping_and_input_defaults():
    model = Model(seed=1, nsim=4)
    model.add_input("price", 10)
    model.add_input("quantity", 3)
    model.add_output(
        "revenue",
        lambda price, quantity: price * quantity,
        {"price": "price", "quantity": "quantity"},
    )

    result = model.run()

    assert result["revenue"] == 30
    assert result.metadata == {}


def test_miller_bidding_model_without_subclassing():
    model = Model(seed=42, nsim=100, metadata={"name": "miller"})
    model.add_input("my_bid", 10_500)
    model.add_input("base_bid", 10_000)
    model.add_distribution(
        "project_cost",
        "triangular",
        {"left": 9_000, "mode": 10_000, "right": 15_000},
    )
    model.add_distribution(
        "bid_cost",
        "triangular",
        {"left": 300, "mode": 350, "right": 500},
    )

    competitor_bids = []
    for index in range(1, 5):
        participant = f"participates_{index}"
        ratio = f"ratio_{index}"
        bid = f"competitor_bid_{index}"
        model.add_distribution(participant, "binomial", {"n": 1, "p": 0.5})
        model.add_distribution(
            ratio,
            "triangular",
            {"left": 0.9, "mode": 1.3, "right": 1.8},
        )
        model.add_operation(
            bid,
            lambda participates, ratio, base_bid: np.where(
                participates == 1,
                ratio * base_bid,
                np.inf,
            ),
            (participant, ratio, "base_bid"),
        )
        competitor_bids.append(bid)

    model.add_operation(
        "best_competitor_bid",
        lambda *bids: np.minimum.reduce(bids),
        tuple(competitor_bids),
    )
    model.add_operation(
        "win_contract",
        lambda best, my_bid: best > my_bid,
        ("best_competitor_bid", "my_bid"),
    )
    model.add_output(
        "profit",
        lambda win, my_bid, project_cost, bid_cost: (
            win * (my_bid - project_cost) - bid_cost
        ),
        ("win_contract", "my_bid", "project_cost", "bid_cost"),
    )

    result = model.run()

    profit = result["profit"]
    assert profit.shape == (100,)
    assert np.isfinite(profit).all()
    assert result.metadata == {"name": "miller"}
    np.testing.assert_array_equal(profit, model.run()["profit"])
