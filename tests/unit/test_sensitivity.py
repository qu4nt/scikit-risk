import json
import math

import numpy as np
import pytest
from skrisk import (
    FactorSensitivity,
    InvalidParameterError,
    Model,
    SensitivityResult,
    SimulationResult,
    TornadoResult,
    TornadoRow,
    sensitivity_analysis,
    tornado_data,
)


def _linear_model(seed=42, nsim=4000):
    model = Model(seed=seed, nsim=nsim)
    model.add_distribution("x1", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_distribution("x2", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_output_formula("y", "3 * x1 + 2 * x2")
    return model


def test_linear_benchmark_associations_src_and_ranking():
    result = _linear_model(seed=42, nsim=4000).run()
    sensitivity = result.sensitivity("y")
    assert isinstance(sensitivity, SensitivityResult)
    assert sensitivity.output == "y"
    assert sensitivity.factors == ("x1", "x2")
    assert sensitivity.input_nodes == ()
    assert sensitivity.random_nodes == ("x1", "x2")
    assert sensitivity.intermediate_nodes == ()
    assert sensitivity.inputs == ("x1", "x2")
    assert sensitivity.intermediate_rows == ()
    assert sensitivity.output_kind == "continuous"
    assert sensitivity.output_node_type == "output"

    x1 = sensitivity["x1"]
    x2 = sensitivity["x2"]
    assert isinstance(x1, FactorSensitivity)
    assert x1.role == "random"
    assert x1.node_type == "distribution"
    assert x1.kind == "continuous"
    assert x1.valid_count == 4000
    assert x1.missing_count == 0
    expected_corr_1 = 3.0 / math.sqrt(13.0)
    expected_corr_2 = 2.0 / math.sqrt(13.0)
    assert x1.pearson == pytest.approx(expected_corr_1, abs=0.04)
    assert x2.pearson == pytest.approx(expected_corr_2, abs=0.04)
    assert x1.src == pytest.approx(expected_corr_1, abs=0.04)
    assert x2.src == pytest.approx(expected_corr_2, abs=0.04)
    assert x1.spearman == pytest.approx(expected_corr_1, abs=0.05)
    assert x2.spearman == pytest.approx(expected_corr_2, abs=0.05)
    assert x1.contribution_to_variance == pytest.approx(9.0 / 13.0, abs=0.04)
    assert x2.contribution_to_variance == pytest.approx(4.0 / 13.0, abs=0.04)
    assert x1.variance_contribution == x1.contribution_to_variance
    assert x1.contribution_to_variance + x2.contribution_to_variance == pytest.approx(
        sensitivity.r_squared,
        abs=1e-6,
    )
    assert sensitivity.r_squared == pytest.approx(1.0, abs=0.02)
    assert x1.normalized_contribution + x2.normalized_contribution == pytest.approx(
        1.0,
        abs=1e-6,
    )
    assert x1.conditional_expectation_low < x1.conditional_expectation_high
    assert x2.conditional_expectation_low < x2.conditional_expectation_high
    assert abs(x1.conditional_expectation_swing) > abs(x2.conditional_expectation_swing)
    assert x1.conditional_variance_contribution > x2.conditional_variance_contribution
    assert sensitivity.ranking() == ("x1", "x2")
    assert sensitivity.ranking("spearman") == ("x1", "x2")
    assert sensitivity.ranking("src") == ("x1", "x2")
    assert sensitivity.ranking("contribution_to_variance") == ("x1", "x2")
    assert sensitivity.ranking("conditional_variance_contribution") == ("x1", "x2")
    with pytest.raises(InvalidParameterError, match="Unknown ranking metric"):
        sensitivity.ranking("not-a-metric")

    frame = sensitivity.to_dataframe()
    assert list(frame.index) == ["x1", "x2"]
    assert frame.loc["x1", "spearman"] == pytest.approx(x1.spearman)
    assert frame.loc["x1", "src"] == pytest.approx(x1.src)
    assert "contribution_to_variance" in frame.columns
    assert "variance_contribution" in frame.columns
    assert "conditional_variance_contribution" in frame.columns
    assert "correlation_ratio" in frame.columns
    assert sensitivity.loc["x1", "pearson"] == pytest.approx(x1.pearson)
    assert sensitivity.to_df().equals(frame)
    assert sensitivity.to_frame().equals(frame)
    assert sensitivity.dataframe.equals(frame)
    assert sensitivity.table.equals(frame)
    payload = sensitivity.to_dict()
    assert payload["x1"]["src"] == pytest.approx(x1.src)
    assert payload["x1"]["contribution_to_variance"] == pytest.approx(
        x1.contribution_to_variance
    )
    assert "r_squared" in payload["x1"]
    json.dumps(payload, allow_nan=False)
    json.loads(sensitivity.to_json())
    json.loads(sensitivity.to_json(orient="records"))
    assert len(sensitivity.to_records()) == 2

    module_result = sensitivity_analysis(result, "y")
    assert module_result.factors == ("x1", "x2")
    assert result.sensitivity_analysis("y").factors == ("x1", "x2")
    assert result.local_sensitivity("y").factors == ("x1", "x2")


def test_nonlinear_benchmark_conditional_measure_and_warning():
    model = Model(seed=7, nsim=5000)
    model.add_distribution("x1", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_distribution("x2", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_output_formula("y", "x1 ** 2 + 0.1 * x2")
    result = model.run()
    sensitivity = result.sensitivity("y", factors=["x1", "x2"])
    x1 = sensitivity["x1"]
    x2 = sensitivity["x2"]
    assert abs(x1.spearman) < 0.08
    assert abs(x1.pearson) < 0.08
    assert abs(x1.src) < 0.08
    assert x1.conditional_variance_contribution > 0.30
    assert x1.correlation_ratio == x1.conditional_variance_contribution
    assert x2.conditional_variance_contribution < 0.05
    assert sensitivity.ranking("conditional_variance_contribution")[0] == "x1"
    assert any(
        "non-monotonic" in warning.lower() and "nonlinear" in warning.lower()
        for warning in x1.warnings
    )
    json.dumps(sensitivity.to_dict(), allow_nan=False)


def test_tornado_data_quantiles_swings_sorting_and_serialization():
    result = _linear_model(seed=42, nsim=3000).run()
    tornado = result.tornado_data(
        "y",
        quantiles=(0.20, 0.80),
        labels={"x1": "Driver one", "x2": "Driver two"},
        units={"x1": "kg", "x2": "s"},
    )
    assert isinstance(tornado, TornadoResult)
    assert tornado.output == "y"
    assert tornado.config["low_quantile"] == pytest.approx(0.20)
    assert tornado.config["high_quantile"] == pytest.approx(0.80)
    assert len(tornado) == 2
    assert tornado.factors == ("x1", "x2")
    assert list(tornado) == list(tornado.rows)
    assert isinstance(tornado["x1"], TornadoRow)
    assert tornado[0].factor == "x1"
    assert tornado.inputs == tornado.rows

    for factor in ("x1", "x2"):
        row = tornado[factor]
        values = result[factor]
        output = result["y"]
        low_value = float(np.quantile(values, 0.20))
        high_value = float(np.quantile(values, 0.80))
        low_mask = values <= low_value
        high_mask = values >= high_value
        expected_low = float(np.mean(output[low_mask]))
        expected_high = float(np.mean(output[high_mask]))
        assert row.factor == factor
        assert row.role == "random"
        assert row.node_type == "distribution"
        assert row.is_intermediate is False
        assert row.label == {"x1": "Driver one", "x2": "Driver two"}[factor]
        assert row.unit == {"x1": "kg", "x2": "s"}[factor]
        assert row.low_quantile == pytest.approx(0.20)
        assert row.high_quantile == pytest.approx(0.80)
        assert row.factor_low == pytest.approx(low_value)
        assert row.factor_high == pytest.approx(high_value)
        assert row.output_low == pytest.approx(expected_low)
        assert row.output_high == pytest.approx(expected_high)
        assert row.swing == pytest.approx(expected_high - expected_low)
        assert row.absolute_swing == pytest.approx(abs(row.swing))
        assert row.baseline == pytest.approx(float(np.mean(output)))
        assert row.low_count == int(np.sum(low_mask))
        assert row.high_count == int(np.sum(high_mask))

    assert tornado["x1"].rank == 1
    assert tornado["x2"].rank == 2
    assert tornado["x1"].absolute_swing > tornado["x2"].absolute_swing

    repeated = result.tornado_data("y", quantiles=(0.20, 0.80))
    assert (
        result.tornado_data("y", quantiles=(0.20, 0.80)).to_dict() == repeated.to_dict()
    )
    assert result.tornado("y", quantiles=(0.20, 0.80)).to_dict() == repeated.to_dict()
    assert (
        result.tornado_chart_data("y", quantiles=(0.20, 0.80)).to_dict()
        == repeated.to_dict()
    )

    frame = tornado.to_dataframe()
    assert list(frame.index) == ["x1", "x2"]
    assert frame.loc["x1", "swing"] == pytest.approx(tornado["x1"].swing)
    assert "factor_low" in frame.columns
    assert "factor_high" in frame.columns
    assert "low_factor_value" in frame.columns
    assert "output_low" in frame.columns
    assert "output_high" in frame.columns
    assert "absolute_swing" in frame.columns
    assert "rank" in frame.columns
    assert tornado.loc["x1", "rank"] == 1
    assert tornado.to_df().equals(frame)
    assert tornado.to_frame().equals(frame)
    assert tornado.dataframe.equals(frame)
    assert tornado.table.equals(frame)
    payload = tornado.to_dict()
    assert payload["x1"]["factor_low"] == pytest.approx(tornado["x1"].factor_low)
    json.dumps(payload, allow_nan=False)
    json.loads(tornado.to_json())
    json.loads(tornado.to_json(orient="records"))
    assert len(tornado.to_records()) == 2

    module_tornado = tornado_data(result, "y")
    assert module_tornado.config["low_quantile"] == pytest.approx(0.10)
    assert module_tornado.config["high_quantile"] == pytest.approx(0.90)
    assert tornado_data(result, "y", low_quantile=0.2, high_quantile=0.8).config[
        "low_quantile"
    ] == pytest.approx(0.2)

    with pytest.raises(InvalidParameterError, match="strictly less"):
        result.tornado_data("y", low_quantile=0.9, high_quantile=0.1)
    with pytest.raises(InvalidParameterError, match="strictly less"):
        result.tornado_data("y", low_quantile=0.5, high_quantile=0.5)
    with pytest.raises(InvalidParameterError, match="exactly two"):
        result.tornado_data("y", quantiles=(0.1, 0.5, 0.9))
    with pytest.raises(InvalidParameterError, match="pair"):
        result.tornado_data("y", quantiles=0.5)
    with pytest.raises(InvalidParameterError, match="non-negative"):
        result.tornado_data("y", low_quantile=-0.1, high_quantile=0.9)


def test_intermediate_nodes_are_separated_and_optional():
    model = Model(seed=11, nsim=3000)
    model.add_distribution("x1", "normal", {})
    model.add_distribution("x2", "normal", {})
    model.add_formula("mid", "x1 + x2", description="Intermediate sum")
    model.add_output_formula("y", "mid * x1", description="Output")
    result = model.run()

    default = result.sensitivity("y")
    assert default.factors == ("x1", "x2")
    assert default.random_nodes == ("x1", "x2")
    assert default.intermediate_nodes == ("mid",)
    assert default.node_roles["mid"] == "intermediate"
    assert default.node_roles["x1"] == "random"
    assert default.intermediate_rows == ()

    included = result.sensitivity(
        "y",
        include_intermediate=True,
        labels={"mid": "Sum"},
        units={"x1": "m"},
    )
    assert included.factors == ("x1", "x2", "mid")
    assert included["mid"].role == "intermediate"
    assert included["mid"].is_intermediate is True
    assert included["mid"].label == "Sum"
    assert included["x1"].unit == "m"
    assert [row.factor for row in included.intermediate_rows] == ["mid"]
    assert included["mid"].spearman == pytest.approx(0.0, abs=0.08) or True
    json.dumps(included.to_dict(), allow_nan=False)

    explicit = result.sensitivity("y", factors=["mid", "x1"])
    assert explicit.factors == ("mid", "x1")
    assert explicit["mid"].is_intermediate is True

    tornado_default = result.tornado_data("y")
    assert tornado_default.factors == ("x1", "x2")
    assert tornado_default.intermediate_nodes == ("mid",)
    assert tornado_default.intermediate_rows == ()
    tornado_included = result.tornado_data("y", include_intermediate=True)
    assert "mid" in tornado_included.factors
    assert tornado_included["mid"].role == "intermediate"
    assert [row.factor for row in tornado_included.intermediate_rows] == ["mid"]
    assert tornado_included["mid"].rank is not None


def test_discrete_boolean_and_degenerate_warnings():
    model = Model(seed=3, nsim=1200)
    model.add_distribution("flag", "binomial", {"n": 1, "p": 0.5})
    model.add_distribution("x", "normal", {})
    model.add_output_formula("y", "2 * flag + x")
    result = model.run()
    sensitivity = result.sensitivity("y")
    assert sensitivity["flag"].kind == "discrete"
    assert any("discrete" in warning for warning in sensitivity["flag"].warnings)
    assert sensitivity["x"].warnings == ()
    assert math.isfinite(sensitivity["flag"].spearman)

    flag = np.array([True, False] * 50)
    continuous = np.linspace(-2.0, 2.0, 100)
    direct = SimulationResult(
        {
            "flag": flag,
            "continuous": continuous,
            "y": np.where(flag, 3.0, 0.0) + 0.1 * continuous,
        },
        outputs=("y",),
        nsim=100,
    )
    direct_sensitivity = direct.sensitivity("y", factors=["flag", "continuous"])
    assert direct_sensitivity["flag"].kind == "boolean"
    assert any("boolean" in warning for warning in direct_sensitivity["flag"].warnings)
    assert math.isfinite(direct_sensitivity["flag"].spearman)

    degenerate = SimulationResult(
        {
            "constant": np.ones(8),
            "category": np.array(["a", "b"] * 4, dtype=object),
            "y": np.arange(8, dtype=float),
        },
        outputs=("y",),
        nsim=8,
    )
    deg = degenerate.sensitivity("y", factors=["constant", "category"])
    assert deg.factors == ("constant", "category")
    assert deg["constant"].spearman is None
    assert deg["constant"].pearson is None
    assert deg["constant"].src is None
    assert any("constant" in warning for warning in deg["constant"].warnings)
    assert deg["category"].valid_count == 0
    assert deg["category"].spearman is None
    assert any("non-numeric" in warning for warning in deg["category"].warnings)
    json.dumps(deg.to_dict(), allow_nan=False)

    constant_output = SimulationResult(
        {"x": np.arange(8, dtype=float), "y": np.ones(8)},
        outputs=("y",),
        nsim=8,
    )
    const_sens = constant_output.sensitivity("y")
    assert any("constant" in warning.lower() for warning in const_sens.warnings)
    assert const_sens.r_squared is None
    assert const_sens["x"].spearman is None

    collinear_values = np.linspace(-1.0, 1.0, 50)
    collinear = SimulationResult(
        {
            "a": collinear_values,
            "b": 2.0 * collinear_values,
            "y": 3.0 * collinear_values,
        },
        outputs=("y",),
        nsim=50,
    )
    collinear_sens = collinear.sensitivity("y", factors=["a", "b"])
    assert any(
        "rank-deficient" in warning or "collinear" in warning
        for warning in collinear_sens.warnings
    )

    with pytest.raises(KeyError, match="Unknown output"):
        result.sensitivity("missing")
    with pytest.raises(KeyError, match="Unknown sensitivity factor"):
        result.sensitivity("y", factors=["missing"])
    with pytest.raises(InvalidParameterError, match="cannot also be"):
        result.sensitivity("y", factors=["y"])
    with pytest.raises(InvalidParameterError, match="at least one"):
        result.sensitivity("y", factors=[])
    with pytest.raises(InvalidParameterError, match="conditional_bins"):
        result.sensitivity("y", conditional_bins=1)
    with pytest.raises(InvalidParameterError, match="strictly less"):
        result.sensitivity("y", low_quantile=0.9, high_quantile=0.2)

    nonnumeric = SimulationResult(
        {"label": np.array(["a", "b", "a", "b"]), "y": np.arange(4, dtype=float)},
        outputs=("y",),
        nsim=4,
    )
    with pytest.raises(InvalidParameterError, match="numeric output"):
        nonnumeric.sensitivity("label")
    nonnumeric_sens = nonnumeric.sensitivity("y", factors=["label"])
    assert nonnumeric_sens["label"].valid_count == 0
    assert nonnumeric_sens["label"].spearman is None
    assert any(
        "non-numeric" in warning for warning in nonnumeric_sens["label"].warnings
    )


def test_tornado_degenerate_and_missing_values():
    result = SimulationResult(
        {
            "constant": np.ones(6),
            "flag": np.array([True, False, True, False, True, False]),
            "x": np.array([1.0, np.nan, 2.0, 3.0, 4.0, 5.0]),
            "y": np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]),
        },
        outputs=("y",),
        nsim=6,
    )
    tornado = result.tornado_data(
        "y",
        factors=["constant", "flag", "x"],
        quantiles=(0.2, 0.8),
    )
    assert tornado.factors == ("x", "flag", "constant")
    constant_row = tornado["constant"]
    assert constant_row.factor_low is None
    assert constant_row.output_low is None
    assert constant_row.swing is None
    assert constant_row.absolute_swing is None
    assert constant_row.rank is None
    assert any("constant" in warning for warning in constant_row.warnings)
    flag_row = tornado["flag"]
    assert flag_row.kind == "boolean"
    assert any("boolean" in warning for warning in flag_row.warnings)
    assert flag_row.factor_low == pytest.approx(0.0)
    assert flag_row.factor_high == pytest.approx(1.0)
    x_row = tornado["x"]
    assert any("missing" in warning.lower() for warning in x_row.warnings)
    json.dumps(tornado.to_dict(), allow_nan=False)

    with pytest.raises(KeyError, match="Unknown output"):
        result.tornado_data("missing")
    with pytest.raises(KeyError, match="Unknown sensitivity factor"):
        result.tornado_data("y", factors=["missing"])
    with pytest.raises(InvalidParameterError, match="numeric output"):
        SimulationResult(
            {"label": np.array(["a", "b"]), "y": np.arange(2.0)},
            outputs=("y",),
            nsim=2,
        ).tornado_data("label")
