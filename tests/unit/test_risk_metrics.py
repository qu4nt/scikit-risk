import json
import math

import numpy as np
import pytest
from scipy import stats
from skrisk import (
    InvalidParameterError,
    Model,
    SimulationResult,
    conditional_value_at_risk,
    empirical_cdf,
    empirical_percentile,
    exceedance_probability,
    expected_shortfall,
    risk_metrics,
    stoplight_table,
    value_at_risk,
)


def _normal_model(seed=42, nsim=40_000):
    model = Model(seed=seed, nsim=nsim)
    model.add_distribution("x", "normal", {"loc": 10.0, "scale": 2.0})
    model.add_output_formula("profit", "x - 1.0")
    return model


def _lognormal_model(seed=17, nsim=50_000):
    model = Model(seed=seed, nsim=nsim)
    model.add_distribution(
        "x",
        "lognormal",
        {"mean": 0.2, "sigma": 0.4},
    )
    model.add_output("value", lambda x: x, ("x",))
    return model


def test_var_and_cvar_match_analytic_normal_and_lognormal():
    normal_level = 0.95
    z = stats.norm.ppf(normal_level)
    normal_var_upper = 9.0 + 2.0 * z
    normal_cvar_upper = 9.0 + 2.0 * stats.norm.pdf(z) / (1.0 - normal_level)
    normal_var_lower = 9.0 + 2.0 * stats.norm.ppf(1.0 - normal_level)
    normal_cvar_lower = 9.0 - 2.0 * stats.norm.pdf(z) / (1.0 - normal_level)

    normal_result = _normal_model(seed=42, nsim=40_000).run()
    assert normal_result.var("profit", normal_level) == pytest.approx(
        normal_var_upper,
        abs=0.12,
    )
    assert normal_result.value_at_risk("profit", normal_level) == pytest.approx(
        normal_var_upper,
        abs=0.12,
    )
    assert normal_result.cvar("profit", normal_level) == pytest.approx(
        normal_cvar_upper,
        abs=0.12,
    )
    assert normal_result.expected_shortfall("profit", normal_level) == pytest.approx(
        normal_cvar_upper,
        abs=0.12,
    )
    assert normal_result.var("profit", normal_level, tail="lower") == pytest.approx(
        normal_var_lower,
        abs=0.12,
    )
    assert normal_result.cvar("profit", normal_level, tail="lower") == pytest.approx(
        normal_cvar_lower,
        abs=0.12,
    )
    assert normal_result.var("profit", 95) == pytest.approx(
        normal_result.var("profit", 0.95)
    )
    assert normal_result.cvar("profit", 0.90) <= normal_result.cvar(
        "profit",
        0.95,
    )

    lognormal_level = 0.95
    lognormal_z = stats.norm.ppf(lognormal_level)
    mu, sigma = 0.2, 0.4
    lognormal_var_upper = math.exp(mu + sigma * lognormal_z)
    lognormal_cvar_upper = (
        math.exp(mu + 0.5 * sigma**2)
        * stats.norm.cdf(sigma - lognormal_z)
        / (1.0 - lognormal_level)
    )
    lower_z = stats.norm.ppf(1.0 - lognormal_level)
    lognormal_var_lower = math.exp(mu + sigma * lower_z)
    lognormal_cvar_lower = (
        math.exp(mu + 0.5 * sigma**2)
        * stats.norm.cdf(lower_z - sigma)
        / (1.0 - lognormal_level)
    )

    lognormal_result = _lognormal_model(seed=17, nsim=50_000).run()
    assert lognormal_result.var("value", lognormal_level) == pytest.approx(
        lognormal_var_upper,
        abs=0.12,
    )
    assert lognormal_result.cvar("value", lognormal_level) == pytest.approx(
        lognormal_cvar_upper,
        abs=0.15,
    )
    assert lognormal_result.var(
        "value",
        lognormal_level,
        tail="lower",
    ) == pytest.approx(lognormal_var_lower, abs=0.05)
    assert lognormal_result.cvar(
        "value",
        lognormal_level,
        tail="lower",
    ) == pytest.approx(lognormal_cvar_lower, abs=0.05)


def test_empirical_binomial_risk_metrics_match_discrete_reference():
    rng = np.random.default_rng(1234)
    samples = rng.binomial(n=10, p=0.4, size=50_000)
    result = SimulationResult(
        {"counts": samples},
        outputs=("counts",),
        nsim=len(samples),
    )
    reference = stats.binom(n=10, p=0.4)
    level = 0.90
    assert result.var("counts", level) == pytest.approx(
        float(reference.ppf(level)),
        abs=0.01,
    )
    # Discrete expected shortfall: integral of the empirical quantile over
    # [level, 1] divided by 1 - level.
    pmf = reference.pmf(np.arange(11))
    cdf = np.cumsum(pmf)
    previous = np.concatenate(([0.0], cdf[:-1]))
    lengths = np.maximum(
        0.0,
        cdf - np.maximum(level, previous),
    )
    expected_shortfall_reference = float(
        np.sum(np.arange(11) * lengths) / (1.0 - level)
    )
    assert result.cvar("counts", level) == pytest.approx(
        expected_shortfall_reference,
        abs=0.04,
    )
    assert result.exceedance_probability("counts", 5) == pytest.approx(
        float(reference.sf(5)),
        abs=0.01,
    )
    assert result.exceedance_probability(
        "counts",
        5,
        inclusive=True,
    ) == pytest.approx(float(reference.sf(4)), abs=0.01)
    assert result.cdf("counts", 5) == pytest.approx(
        float(reference.cdf(5)),
        abs=0.01,
    )
    assert result.probability_of_target("counts", 5) == pytest.approx(
        float(reference.sf(4)),
        abs=0.01,
    )
    assert result.probability_of_target(
        "counts",
        5,
        inclusive=False,
    ) == pytest.approx(float(reference.sf(5)), abs=0.01)


def test_tail_metrics_ties_boundaries_and_probability_queries():
    values = np.array([0.0, 1.0, 1.0, 2.0, 3.0])
    result = SimulationResult(
        {"x": values, "flag": np.array([True, False, True, True, False])},
        outputs=("x",),
        nsim=5,
    )
    assert result.var("x", 0.75) == pytest.approx(2.0)
    assert result.cvar("x", 0.75) == pytest.approx((3.0 + 0.25 * 2.0) / 1.25)
    assert result.var("x", 0.75, tail="lower") == pytest.approx(1.0)
    assert result.cvar("x", 0.75, tail="lower") == pytest.approx(
        (0.0 + 0.25 * 1.0) / 1.25
    )
    assert expected_shortfall(values, 0.75) == pytest.approx(
        conditional_value_at_risk(values, 0.75)
    )
    assert value_at_risk(values, 0.75) == pytest.approx(2.0)
    assert conditional_value_at_risk(values, 0.75, tail="left") == pytest.approx(0.2)

    assert result.exceedance_probability("x", 1.0) == pytest.approx(0.4)
    assert result.exceedance_probability(
        "x",
        1.0,
        inclusive=True,
    ) == pytest.approx(0.8)
    assert result.probability_of_exceedance("x", 0.0) == pytest.approx(0.8)
    assert result.probability_of_profit("x") == pytest.approx(0.8)
    assert result.probability_of_profit("x", threshold=1.0) == pytest.approx(0.4)
    assert result.positive_profit_probability("x") == pytest.approx(0.8)
    assert result.probability_of_target("x", 1.0) == pytest.approx(0.8)
    assert result.probability_of_target(
        "x",
        1.0,
        inclusive=False,
    ) == pytest.approx(0.4)
    assert result.target_probability("x", 2.0) == pytest.approx(0.4)
    assert result.exceedance_probability("x", 0.0) == pytest.approx(
        exceedance_probability(values, 0.0)
    )
    np.testing.assert_allclose(
        result.exceedance_probability("x", [0.0, 1.0, 3.0]),
        [0.8, 0.4, 0.0],
    )
    assert result.probability_of_profit("flag") == pytest.approx(0.6)
    assert result.probability_of_target("flag", True) == pytest.approx(0.6)

    assert result.cdf("x", 1.0) == pytest.approx(0.6)
    assert result.cdf("x", 2.5) == pytest.approx(0.8)
    assert result.cdf("x", -1.0) == 0.0
    assert result.cdf("x", 5.0) == 1.0
    np.testing.assert_allclose(
        result.cdf("x", [0.5, 1.0, 3.0]),
        [0.2, 0.6, 1.0],
    )
    assert empirical_cdf(values, 1.0) == pytest.approx(0.6)
    assert result.percentile("x", 0.5) == pytest.approx(1.0)
    assert result.percentile("x", 0.25) == pytest.approx(1.0)
    assert result.quantile("x", 0.75) == pytest.approx(2.0)
    assert result.ppf("x", 95) == pytest.approx(2.8)
    np.testing.assert_allclose(
        result.percentile("x", [0.25, 0.75]),
        [1.0, 2.0],
    )
    assert empirical_percentile(values, 0.25) == pytest.approx(1.0)


def test_missing_values_and_invalid_risk_metric_inputs():
    result = SimulationResult(
        {
            "x": np.array([1.0, np.nan, 3.0, np.inf, 5.0]),
            "label": np.array(["a", "b", "a", "b", "a"], dtype=object),
        },
        outputs=("x",),
        nsim=5,
    )
    assert result.var("x", 0.5) == pytest.approx(3.0)
    assert result.cvar("x", 0.5) == pytest.approx((5.0 + 0.5 * 3.0) / 1.5)
    assert result.cdf("x", 3.0) == pytest.approx(2.0 / 3.0)
    assert result.exceedance_probability("x", 3.0) == pytest.approx(1.0 / 3.0)
    assert result.probability_of_profit("x") == 1.0
    assert math.isfinite(result.var("x", 0.95))

    with pytest.raises(KeyError, match="missing"):
        result.var("missing", 0.95)
    with pytest.raises(InvalidParameterError, match="numeric"):
        result.var("label", 0.95)
    with pytest.raises(InvalidParameterError, match="tail"):
        result.var("x", 0.95, tail="middle")
    with pytest.raises(InvalidParameterError, match="confidence_level"):
        result.var("x", 1.0)
    with pytest.raises(InvalidParameterError, match="confidence_level"):
        result.var("x", 0.0)
    with pytest.raises(InvalidParameterError, match="No finite numeric"):
        SimulationResult(
            {"empty": np.array([np.nan, np.inf])},
            nsim=2,
        ).var("empty", 0.95)
    with pytest.raises(InvalidParameterError, match="Threshold"):
        result.exceedance_probability("x", np.nan)
    with pytest.raises(InvalidParameterError, match="Quantile"):
        result.percentile("x", 150)
    with pytest.raises(InvalidParameterError, match="non-negative"):
        result.percentile("x", -0.1)
    with pytest.raises(InvalidParameterError, match="NaN"):
        result.cdf("x", np.nan)


def test_risk_metrics_table_labels_units_metadata_and_serialization():
    model = Model(
        seed=5,
        nsim=4000,
        metadata={"units": {"profit_out": "USD"}, "title": "Risk model"},
    )
    model.add_distribution(
        "x",
        "normal",
        {"loc": 100.0, "scale": 10.0},
        description="Project cost",
    )
    model.add_formula("profit", "120.0 - x", description="Profit")
    model.add_output_formula("profit_out", "profit", description="Profit output")
    model.add_distribution("counts", "binomial", {"n": 5, "p": 0.3})
    model.add_output_formula("count_out", "counts", description="Event count")
    result = model.run()

    metrics = result.risk_metrics(
        nodes=["profit_out", "count_out"],
        confidence_levels=(0.95, 0.99),
        tail="lower",
        labels={"profit_out": "Net profit"},
        units={"count_out": "events"},
    )
    assert metrics.nodes == ("profit_out", "count_out")
    assert len(metrics) == 2
    assert metrics.tail == "lower"
    assert metrics.confidence_levels == (0.95, 0.99)
    assert metrics.metadata == result.metadata
    assert metrics.labels == {
        "profit_out": "Net profit",
        "count_out": "count_out",
    }
    assert metrics.units == {
        "profit_out": "USD",
        "count_out": "events",
    }

    profit = metrics["profit_out"]
    assert profit.label == "Net profit"
    assert profit.unit == "USD"
    assert profit.description == "Profit output"
    assert profit.node_type == "output"
    assert profit.kind == "continuous"
    assert profit.tail == "lower"
    assert profit.valid_count == 4000
    assert profit.var_at(0.95) == pytest.approx(profit.var["0.95"])
    assert profit.cvar_at(0.95) == pytest.approx(profit.cvar["0.95"])
    assert profit.value_at_risk(0.99) == pytest.approx(profit.var["0.99"])
    assert profit.expected_shortfall(0.99) == pytest.approx(profit.cvar["0.99"])
    assert profit.cvar_at(0.95) <= profit.var_at(0.95)
    assert profit.cvar_at(0.99) <= profit.var_at(0.99)
    assert profit["label"] == "Net profit"
    assert profit.get("unit") == "USD"
    with pytest.raises(KeyError, match="Confidence level"):
        profit.var_at(0.90)

    count = metrics["count_out"]
    assert count.kind == "discrete"
    assert count.unit == "events"
    assert isinstance(count.var["0.95"], float)
    assert isinstance(count.cvar["0.95"], float)
    assert metrics.get("profit_out") is profit

    frame = metrics.to_dataframe()
    assert list(frame.index) == ["profit_out", "count_out"]
    assert frame.loc["profit_out", "label"] == "Net profit"
    assert frame.loc["profit_out", "unit"] == "USD"
    assert frame.loc["count_out", "unit"] == "events"
    assert "var_95" in frame.columns
    assert "cvar_95" in frame.columns
    assert "var_99" in frame.columns
    assert "cvar_99" in frame.columns
    assert frame.loc["profit_out", "var_95"] == pytest.approx(profit.var["0.95"])
    assert metrics.loc["profit_out", "label"] == "Net profit"
    assert metrics.to_df().equals(frame)
    assert metrics.to_frame().equals(frame)
    assert metrics.dataframe.equals(frame)
    assert metrics.table.equals(frame)

    payload = metrics.to_dict()
    assert payload["profit_out"]["var_95"] == pytest.approx(profit.var["0.95"])
    assert payload["profit_out"]["cvar_99"] == pytest.approx(profit.cvar["0.99"])
    assert payload["profit_out"]["metadata"]["description"] == "Profit output"
    json.dumps(payload, allow_nan=False)
    json.loads(metrics.to_json())
    json.loads(metrics.to_json(orient="records"))
    assert len(metrics.to_records()) == 2

    scalar_level = result.risk_metrics(nodes="profit_out", confidence_levels=0.9)
    assert scalar_level["profit_out"].confidence_levels == (0.9,)
    default_metrics = result.risk_metrics()
    assert default_metrics.nodes == ("profit_out", "count_out")
    module_metrics = risk_metrics(result, nodes="profit_out")
    assert module_metrics["profit_out"].var["0.95"] == pytest.approx(
        result.var("profit_out", 0.95)
    )

    with pytest.raises(KeyError, match="missing"):
        result.risk_metrics(nodes="missing")
    with pytest.raises(InvalidParameterError, match="at least one"):
        result.risk_metrics(confidence_levels=[])
    with pytest.raises(InvalidParameterError, match="confidence_level"):
        result.risk_metrics(confidence_levels=(1.0,))
    with pytest.raises(InvalidParameterError, match="tail"):
        result.risk_metrics(tail="both")

    nonnumeric = SimulationResult(
        {"label": np.array(["a", "b", "a"])},
        nsim=3,
    )
    with pytest.raises(InvalidParameterError, match="numeric"):
        nonnumeric.risk_metrics(nodes="label")

    with_missing = SimulationResult(
        {"x": np.array([1.0, np.nan, 3.0])},
        outputs=("x",),
        nsim=3,
    )
    missing_metrics = with_missing.risk_metrics()
    assert missing_metrics["x"].valid_count == 2
    assert missing_metrics["x"].missing_count == 1
    assert any("Excluded 1" in warning for warning in missing_metrics["x"].warnings)


def test_stoplight_threshold_tables_boundaries_and_serialization():
    values = np.array([-1.0, 0.0, 5.0, 10.0, 15.0])
    result = SimulationResult(
        {"score": values},
        outputs=("score",),
        nsim=5,
        metadata={"units": {"score": "points"}},
    )
    table = result.stoplight("score", (0.0, 10.0), labels={"score": "Risk score"})
    frame = table.to_dataframe()
    assert list(frame["band"]) == ["Green", "Yellow", "Red"]
    assert frame["lower_threshold"].isna().tolist() == [True, False, False]
    assert frame["lower_threshold"].iloc[1:].tolist() == [0.0, 10.0]
    assert frame["upper_threshold"].iloc[:2].tolist() == [0.0, 10.0]
    assert bool(frame["upper_threshold"].isna().iloc[2]) is True
    np.testing.assert_allclose(frame["probability"], [0.4, 0.4, 0.2])
    np.testing.assert_allclose(frame["percentage"], [40.0, 40.0, 20.0])
    assert list(frame["count"]) == [2, 2, 1]
    assert list(frame["valid_count"]) == [5, 5, 5]
    assert list(frame["label"]) == ["Risk score", "Risk score", "Risk score"]
    assert list(frame["unit"]) == ["points", "points", "points"]
    assert frame["probability"].sum() == pytest.approx(1.0)
    assert result.stoplight_table("score", (0.0, 10.0)).to_dataframe()[
        "probability"
    ].sum() == pytest.approx(1.0)
    assert result.stoplight_thresholds("score", (0.0, 10.0)).to_dataframe()[
        "band"
    ].tolist() == ["Green", "Yellow", "Red"]

    lower = result.stoplight("score", (0.0, 10.0), tail="lower")
    lower_frame = lower.to_dataframe()
    assert list(lower_frame["band"]) == ["Red", "Yellow", "Green"]
    np.testing.assert_allclose(lower_frame["probability"], [0.4, 0.4, 0.2])
    assert list(lower_frame["tail"]) == ["lower", "lower", "lower"]

    custom = result.stoplight(
        "score",
        (0.0, 10.0),
        labels=("ok", "watch", "breach"),
    )
    assert list(custom.to_dataframe()["band"]) == ["ok", "watch", "breach"]

    multi = SimulationResult(
        {
            "a": values,
            "b": np.array([0.0, 1.0, 1.0, 2.0, 3.0]),
        },
        outputs=("a", "b"),
        nsim=5,
    )
    multi_table = stoplight_table(multi, ["a", "b"], (0.0, 10.0))
    multi_frame = multi_table.to_dataframe()
    assert list(multi_frame["node"]) == [
        "a",
        "a",
        "a",
        "b",
        "b",
        "b",
    ]
    for node in ("a", "b"):
        subset = multi_frame[multi_frame["node"] == node]
        assert subset["probability"].sum() == pytest.approx(1.0)
    assert set(multi_table.nodes) == {"a", "b"}
    assert multi_table["a"][0].band == "Green"
    assert multi_table.loc[0, "band"] == "Green"
    assert multi_table.to_df().equals(multi_frame)
    assert multi_table.to_frame().equals(multi_frame)
    assert multi_table.dataframe.equals(multi_frame)
    assert multi_table.table.equals(multi_frame)

    payload = table.to_dict()
    assert payload["score"]["bands"][0]["band"] == "Green"
    assert payload["score"]["bands"][0]["probability"] == pytest.approx(0.4)
    json.dumps(payload, allow_nan=False)
    json.loads(table.to_json())
    json.loads(table.to_json(orient="records"))
    assert len(table.to_records()) == 3

    missing = SimulationResult(
        {"score": np.array([-1.0, np.nan, 5.0, 15.0])},
        outputs=("score",),
        nsim=4,
    )
    missing_frame = missing.stoplight("score", (0.0, 10.0)).to_dataframe()
    np.testing.assert_allclose(missing_frame["probability"], [1 / 3, 1 / 3, 1 / 3])

    with pytest.raises(InvalidParameterError, match="increasing"):
        result.stoplight("score", (10.0, 0.0))
    with pytest.raises(InvalidParameterError, match="increasing"):
        result.stoplight("score", (0.0, 0.0))
    with pytest.raises(InvalidParameterError, match="at least one"):
        result.stoplight("score", [])
    with pytest.raises(InvalidParameterError, match="finite"):
        result.stoplight("score", (0.0, math.inf))
    with pytest.raises(InvalidParameterError, match="entries"):
        result.stoplight("score", (0.0, 10.0), labels=("only", "two"))
    with pytest.raises(InvalidParameterError, match="tail"):
        result.stoplight("score", (0.0, 10.0), tail="sideways")
    with pytest.raises(KeyError, match="missing"):
        result.stoplight("missing", (0.0, 10.0))
    categorical = SimulationResult(
        {"label": np.array(["a", "b", "a"])},
        nsim=3,
    )
    with pytest.raises(InvalidParameterError, match="numeric"):
        categorical.stoplight("label", (0.0, 1.0))
