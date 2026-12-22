import json
import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from skrisk import (
    InvalidParameterError,
    Model,
    Normal,
    Scenario,
    ScenarioComparison,
    ScenarioRun,
    SimulationResult,
    Triangular,
    compare_scenarios,
    run_scenarios,
)


def _profit_model(seed=17, nsim=120):
    model = Model(seed=seed, nsim=nsim, metadata={"name": "scenario-test"})
    model.add_input("bid", 10.0)
    model.add_distribution(
        "cost",
        "triangular",
        {"left": 6.0, "mode": 8.0, "right": 11.0},
    )
    model.add_output_formula("profit", "bid - cost", description="Profit")
    return model


def test_scenarios_overrides_weights_metadata_and_determinism():
    model = _profit_model(seed=11, nsim=80)
    original_clone = model.clone()
    scenarios = {
        "base": {},
        "aggressive": {"inputs": {"bid": 12.0}, "weight": 2.0},
        "costly": {
            "distributions": {"cost": {"mode": 9.0, "right": 12.0}},
            "settings": {"seed": 21, "nsim": 100, "sampling": "lhs"},
            "weight": 1.0,
            "description": "Higher cost scenario",
            "metadata": {"tag": "cost"},
        },
    }
    comparison = model.run_scenarios(
        scenarios,
        confidence_levels=(0.90, 0.95),
        tail="lower",
        targets={"profit": 1.0},
        stoplight_thresholds={"profit": (0.0, 2.0)},
    )
    assert isinstance(comparison, ScenarioComparison)
    assert comparison.scenario_names == ("base", "aggressive", "costly")
    assert comparison.scenarios["base"] == Scenario("base")
    assert comparison.weights == {"base": 1.0, "aggressive": 2.0, "costly": 1.0}
    assert comparison.normalized_weights == pytest.approx(
        {"base": 0.25, "aggressive": 0.5, "costly": 0.25}
    )
    assert sum(comparison.normalized_weights.values()) == pytest.approx(1.0)
    assert comparison.output_names == ("profit",)
    assert comparison.outputs == ("profit",)
    assert isinstance(comparison["base"], ScenarioRun)
    assert comparison["base"].result is comparison.results["base"]
    assert comparison.results["aggressive"]["profit"].shape == (80,)
    assert comparison.results["costly"]["profit"].shape == (100,)
    assert comparison.results["costly"].seed == 21
    assert comparison.results["costly"].nsim == 100
    assert comparison.results["costly"].sampling_method == "latin_hypercube"
    assert comparison["base"]["bid"] == 10.0
    assert comparison.get("costly") is comparison["costly"]
    assert list(comparison) == ["base", "aggressive", "costly"]
    assert comparison[1].name == "aggressive"

    # Original model is untouched.
    assert model._nodes["bid"].value == 10.0
    assert model._nodes["cost"].parameters == {
        "left": 6.0,
        "mode": 8.0,
        "right": 11.0,
    }
    assert model.seed == 11
    assert model.nsim == 80
    assert original_clone.metadata == model.metadata

    # Result metadata, run config and manifest record overrides.
    base_result = comparison.results["base"]
    assert base_result.metadata["scenario"]["name"] == "base"
    assert base_result.run_config["scenario"]["name"] == "base"
    assert base_result.run_config["scenario_name"] == "base"
    assert base_result.run_manifest()["scenario"]["name"] == "base"

    aggressive_result = comparison.results["aggressive"]
    assert aggressive_result.metadata["scenario"]["inputs"] == {"bid": 12.0}
    assert aggressive_result.metadata["scenario"]["weight"] == 2.0
    assert aggressive_result.run_manifest()["scenario"]["inputs"] == {"bid": 12.0}
    costly_result = comparison.results["costly"]
    assert costly_result.metadata["scenario"]["distributions"]["cost"] == {
        "mode": 9.0,
        "right": 12.0,
    }
    assert costly_result.metadata["scenario"]["settings"] == {
        "seed": 21,
        "nsim": 100,
        "sampling": "lhs",
    }
    assert costly_result.metadata["scenario"]["description"] == "Higher cost scenario"
    assert costly_result.metadata["scenario"]["metadata"] == {"tag": "cost"}
    assert costly_result.node_metadata["cost"]["parameters"]["mode"] == pytest.approx(
        9.0
    )
    assert base_result.metadata["name"] == "scenario-test"
    assert comparison.metadata == {"name": "scenario-test"}

    # Reproducible repeated run and JSON-friendly serialization.
    repeated = model.run_scenarios(
        scenarios,
        confidence_levels=(0.90, 0.95),
        tail="lower",
        targets={"profit": 1.0},
        stoplight_thresholds={"profit": (0.0, 2.0)},
    )
    for name in comparison.scenario_names:
        for node in ("profit", "cost", "bid"):
            np.testing.assert_array_equal(
                comparison.results[name][node],
                repeated.results[name][node],
            )
        assert comparison.results[name].metadata == repeated.results[name].metadata
        assert comparison.results[name].run_config == repeated.results[name].run_config
    manifest = comparison.to_manifest()
    assert manifest["scenario_names"] == ["base", "aggressive", "costly"]
    assert manifest["normalized_weights"]["aggressive"] == pytest.approx(0.5)
    assert manifest["scenarios"][1]["inputs"] == {"bid": 12.0}
    json.dumps(manifest, allow_nan=False)
    json.dumps(comparison.to_dict(), allow_nan=False)
    json.loads(comparison.to_json())
    assert len(comparison.to_records()) == 3
    assert comparison.loc[("base", "profit"), "mean"] == pytest.approx(
        float(np.mean(base_result["profit"]))
    )


def test_scenario_parsing_shorthand_settings_scenario_and_sweep_serialization():
    model = _profit_model()
    scenarios = [
        ("base", {}),
        ("high_bid", {"bid": 13.0, "weight": 0.5}),
        (
            "cost_change",
            {
                "cost": {"mode": 9.5},
                "nsim": 40,
                "seed": 3,
                "weight": 1.5,
            },
        ),
        Scenario(
            name="object_dist",
            distributions={"cost": Triangular(left=1.0, mode=2.0, right=3.0)},
            settings={"nsim": 30},
        ),
    ]
    comparison = model.scenarios(scenarios)
    assert comparison.scenario_names == (
        "base",
        "high_bid",
        "cost_change",
        "object_dist",
    )
    assert comparison.weights["high_bid"] == 0.5
    assert comparison.scenarios["high_bid"].inputs == {"bid": 13.0}
    assert comparison.scenarios["cost_change"].distributions == {"cost": {"mode": 9.5}}
    assert comparison.scenarios["cost_change"].settings == {"nsim": 40, "seed": 3}
    assert comparison.scenarios["object_dist"].distributions["cost"] == Triangular(
        left=1.0, mode=2.0, right=3.0
    )
    object_result = comparison.results["object_dist"]
    assert object_result.nsim == 30
    assert object_result["cost"].min() >= 1.0
    assert object_result["cost"].max() <= 3.0
    assert object_result.metadata["scenario"]["distributions"]["cost"] == {
        "distribution": Triangular(left=1.0, mode=2.0, right=3.0).to_dict()
    }
    json.dumps(comparison.to_manifest(), allow_nan=False)

    # Scenario serialization round-trip, including distribution objects and
    # the legacy "parameters" alias.
    scenario = Scenario.from_dict(
        {
            "name": "roundtrip",
            "inputs": {"bid": 11.0},
            "parameters": {"cost": {"mode": 8.5}},
            "settings": {"nsim": 25},
            "weight": 0.25,
            "description": "desc",
            "metadata": {"k": "v"},
        }
    )
    assert scenario == Scenario(
        name="roundtrip",
        inputs={"bid": 11.0},
        distributions={"cost": {"mode": 8.5}},
        settings={"nsim": 25},
        weight=0.25,
        description="desc",
        metadata={"k": "v"},
    )
    assert Scenario.from_dict(scenario.to_dict()) == scenario
    assert Scenario.from_mapping(scenario.to_dict()) == scenario
    dist_scenario = Scenario(
        name="d",
        distributions={"cost": Normal(mu=1.0, sigma=2.0)},
    )
    assert Scenario.from_dict(dist_scenario.to_dict()) == dist_scenario

    override_scenario = Scenario("via_overrides", overrides={"bid": 11.0})
    assert override_scenario.overrides == {"bid": 11.0}
    assert Scenario.from_dict(override_scenario.to_dict()) == override_scenario
    resolved_override = model.run_scenarios(override_scenario)
    assert resolved_override.scenarios["via_overrides"].inputs == {"bid": 11.0}
    assert resolved_override.scenarios["via_overrides"].overrides == {}
    weighted_alias = run_scenarios(
        model,
        {"base": {}, "high": {"bid": 12.0}},
        weights={"base": 1.0, "high": 3.0},
        outputs="profit",
    )
    assert weighted_alias.normalized_weights == pytest.approx(
        {"base": 0.25, "high": 0.75}
    )
    assert model.run_scenarios({"base": {}}, output="profit").output_names == (
        "profit",
    )

    single = model.run_scenario({"inputs": {"bid": 12.5}, "settings": {"seed": 5}})
    assert isinstance(single, SimulationResult)
    assert single.metadata["scenario"]["name"]
    assert single.seed == 5
    assert np.all(single["profit"] == 12.5 - single["cost"])
    detail = model.run_scenario(Scenario("named_single", inputs={"bid": 9.0}))
    assert detail.metadata["scenario"]["name"] == "named_single"


def test_scenario_sweep_input_distribution_base_weights_and_aliases():
    model = _profit_model(seed=5, nsim=60)
    sweep = model.run_scenario_sweep(
        "bid",
        [8.0, 10.0, 12.0],
        base={"settings": {"seed": 9}},
        weights=[1.0, 2.0, 1.0],
        targets={"profit": 1.0},
    )
    assert isinstance(sweep, ScenarioComparison)
    assert sweep.scenario_names == ("bid=8", "bid=10", "bid=12")
    assert sweep.weights == {"bid=8": 1.0, "bid=10": 2.0, "bid=12": 1.0}
    assert sweep.normalized_weights == pytest.approx(
        {"bid=8": 0.25, "bid=10": 0.5, "bid=12": 0.25}
    )
    for name, bid in zip(sweep.scenario_names, (8.0, 10.0, 12.0), strict=True):
        result = sweep.results[name]
        assert result.seed == 9
        assert result.metadata["scenario"]["inputs"] == {"bid": bid}
        np.testing.assert_allclose(result["profit"], bid - result["cost"])
        # Common random numbers across sweep points (same seed and streams).
        np.testing.assert_array_equal(
            result["cost"],
            sweep.results["bid=8"]["cost"],
        )
    # Means differ exactly by the bid shift under common random numbers.
    means = sweep.summary_table()["mean"].to_numpy()
    assert means[1] - means[0] == pytest.approx(2.0)
    assert means[2] - means[1] == pytest.approx(2.0)

    distribution_sweep = run_scenarios(
        model,
        [
            Scenario(
                "m7",
                distributions={"cost": {"mode": 7.0}},
                weight=1.0,
            ),
            Scenario(
                "m9",
                distributions={"cost": {"mode": 9.0}},
                weight=3.0,
            ),
        ],
    )
    assert distribution_sweep.scenario_names == ("m7", "m9")
    assert distribution_sweep.results["m7"].seed == 5

    param_sweep = model.sweep(
        "cost.mode",
        [7.0, 8.0, 9.0],
        names=["low", "mid", "high"],
    )
    assert param_sweep.scenario_names == ("low", "mid", "high")
    assert param_sweep.scenarios["high"].distributions == {"cost": {"mode": 9.0}}
    means = param_sweep.summary_table()["mean"].to_numpy()
    assert means[0] > means[1] > means[2]

    tuple_sweep = model.scenario_sweep(
        ("cost", "mode"),
        [7.5, 8.5],
    )
    assert tuple_sweep.scenario_names == ("cost.mode=7.5", "cost.mode=8.5")
    assert tuple_sweep.scenarios["cost.mode=8.5"].distributions == {
        "cost": {"mode": 8.5}
    }

    # Distribution object target sweep uses dataclass field replacement.
    object_model = Model(seed=2, nsim=30)
    object_model.add_distribution("x", Normal(mu=0.0, sigma=1.0))
    object_model.add_output_formula("y", "x")
    object_sweep = object_model.run_scenario_sweep("x.mu", [1.0, 2.0])
    assert object_sweep.scenario_names == ("x.mu=1", "x.mu=2")
    assert object_sweep.results["x.mu=2"]["y"].mean() == pytest.approx(
        object_sweep.results["x.mu=1"]["y"].mean() + 1.0
    )

    # compare_scenarios alias.
    aliased = compare_scenarios(model, {"base": {}})
    assert aliased.scenario_names == ("base",)


def test_comparison_tables_cover_summary_risk_target_cdf_stoplight_and_dominance():
    model = _profit_model(seed=7, nsim=150)
    comparison = run_scenarios(
        model,
        {
            "low": {"inputs": {"bid": 9.0}},
            "high": {"inputs": {"bid": 11.0}, "weight": 2.0},
        },
        confidence_levels=(0.90, 0.95),
        tail="lower",
        targets={"profit": (0.0, 2.0)},
        stoplight_thresholds={"profit": (0.0, 2.0)},
        percentiles=(5, 50, 95),
    )
    summary = comparison.summary_table()
    assert isinstance(summary, pd.DataFrame)
    assert list(summary.index.names) == ["scenario", "node"]
    for column in (
        "scenario",
        "node",
        "weight",
        "normalized_weight",
        "mean",
        "std",
        "median",
        "p05",
        "p50",
        "p95",
        "mean_ci_lower",
        "mean_ci_upper",
    ):
        assert column in summary.columns
    assert len(summary) == 2
    assert summary.loc[("high", "profit"), "mean"] - summary.loc[
        ("low", "profit"), "mean"
    ] == pytest.approx(2.0)
    assert summary.loc[("high", "profit"), "normalized_weight"] == pytest.approx(
        2.0 / 3.0
    )
    assert comparison.summaries_table().equals(summary)
    assert comparison.summary_comparison().equals(summary)
    assert comparison.to_dataframe().equals(summary)
    assert comparison.to_df().equals(summary)
    assert comparison.to_frame().equals(summary)
    assert comparison.dataframe.equals(summary)
    assert comparison.table.equals(summary)

    risk = comparison.risk_table()
    assert list(risk.index.names) == ["scenario", "node"]
    for column in (
        "scenario",
        "node",
        "tail",
        "mean",
        "std",
        "var_90",
        "cvar_90",
        "var_95",
        "cvar_95",
        "weight",
        "normalized_weight",
    ):
        assert column in risk.columns
    assert set(risk["tail"]) == {"lower"}
    assert len(risk) == 2
    # Risk metrics match the scenario results.
    low_metrics = comparison.results["low"].risk_metrics(
        nodes=["profit"],
        confidence_levels=(0.90, 0.95),
        tail="lower",
    )["profit"]
    assert risk.loc[("low", "profit"), "var_95"] == pytest.approx(
        low_metrics.var_at(0.95)
    )
    assert risk.loc[("low", "profit"), "cvar_95"] == pytest.approx(
        low_metrics.cvar_at(0.95)
    )

    targets = comparison.target_probability_table()
    assert list(targets["target"]) == [0.0, 2.0, 0.0, 2.0]
    assert set(targets["scenario"]) == {"low", "high"}
    assert set(targets["inclusive"]) == {True}
    assert ((targets["probability"] >= 0) & (targets["probability"] <= 1)).all()
    explicit_targets = comparison.target_probability_table(
        targets={"profit": 0.0}, inclusive=False
    )
    assert explicit_targets["inclusive"].tolist() == [False, False]
    strict_probability = comparison.results["low"].probability_of_target(
        "profit", 0.0, inclusive=False
    )
    assert explicit_targets.iloc[0]["probability"] == pytest.approx(strict_probability)

    cdf = comparison.cdf_table(points=21)
    assert list(cdf.columns) == [
        "scenario",
        "weight",
        "normalized_weight",
        "node",
        "x",
        "value",
        "cdf",
        "exceedance",
    ]
    assert len(cdf) == 21 * 2
    assert ((cdf["cdf"] >= 0) & (cdf["cdf"] <= 1)).all()
    np.testing.assert_allclose(cdf["cdf"] + cdf["exceedance"], 1.0)
    for _, rows in cdf.groupby("scenario"):
        assert rows["cdf"].is_monotonic_increasing
        assert rows["exceedance"].is_monotonic_decreasing
    custom_grid = comparison.cdf_table(grid=[0.0, 1.0, 2.0], nodes="profit")
    assert len(custom_grid) == 6
    assert custom_grid["x"].tolist()[:3] == [0.0, 1.0, 2.0]
    exceedance = comparison.exceedance_table(points=10)
    assert "exceedance" in exceedance.columns
    assert "cdf" not in exceedance.columns
    assert comparison.exceedance_comparison(points=5).equals(
        comparison.exceedance_table(points=5)
    )
    assert comparison.ccdf_table(points=5).equals(comparison.exceedance_table(points=5))
    assert comparison.cdf_comparison(points=5).equals(comparison.cdf_table(points=5))

    stoplight = comparison.stoplight_table()
    assert len(stoplight) == 6
    assert set(stoplight["scenario"]) == {"low", "high"}
    assert set(stoplight["band"]) == {"Red", "Yellow", "Green"}
    assert stoplight["percentage"].sum() == pytest.approx(200.0)
    assert "weight" in stoplight.columns
    assert comparison.stoplight_view().equals(stoplight)
    custom_stoplight = comparison.stoplight_table(
        thresholds=0.0,
        tail="upper",
    )
    assert len(custom_stoplight) == 4
    assert set(custom_stoplight["band"]) == {"Green", "Red"}

    dominance = comparison.dominance_table("profit")
    assert len(dominance) == 1
    row = dominance.iloc[0]
    assert row["scenario_a"] == "low"
    assert row["scenario_b"] == "high"
    assert bool(row["first_order_a_dominates_b"]) is False
    assert bool(row["first_order_b_dominates_a"]) is True
    assert bool(row["second_order_b_dominates_a"]) is True
    assert row["mean_difference"] == pytest.approx(-2.0)
    assert bool(row["higher_is_better"]) is True
    reversed_dominance = comparison.dominance_table("profit", higher_is_better=False)
    reversed_row = reversed_dominance.iloc[0]
    assert bool(reversed_row["first_order_a_dominates_b"]) is True
    assert bool(reversed_row["first_order_b_dominates_a"]) is False
    assert comparison.stochastic_dominance_table("profit").equals(dominance)
    assert comparison.stochastic_dominance("profit").equals(dominance)
    assert comparison.dominance("profit").equals(dominance)

    no_targets = run_scenarios(model, {"base": {}}, targets=None)
    with pytest.raises(InvalidParameterError, match="targets are required"):
        no_targets.target_probability_table()
    with pytest.raises(InvalidParameterError, match="missing a target"):
        comparison.target_probability_table(targets={})
    with pytest.raises(InvalidParameterError, match="stoplight thresholds"):
        run_scenarios(model, {"base": {}}).stoplight_table()
    with pytest.raises(InvalidParameterError, match="grid"):
        comparison.cdf_table(grid={"other": [1, 2]})
    with pytest.raises(InvalidParameterError, match="points"):
        comparison.cdf_table(points=1)
    with pytest.raises(InvalidParameterError, match="tolerance"):
        comparison.dominance_table("profit", tolerance=-1)
    with pytest.raises(KeyError, match="Unknown node"):
        comparison.dominance_table("missing")
    with pytest.raises(KeyError, match="Unknown node"):
        comparison.summary_table(nodes="missing")


def test_weighted_scenarios_and_weighted_aggregates():
    model = _profit_model(seed=4, nsim=50)
    comparison = run_scenarios(
        model,
        [
            Scenario("a", inputs={"bid": 9.0}, weight=1.0),
            Scenario("b", inputs={"bid": 12.0}, weight=3.0),
            Scenario("zero", inputs={"bid": 20.0}, weight=0.0),
        ],
        targets={"profit": 2.0},
    )
    assert comparison.normalized_weights == pytest.approx(
        {"a": 0.25, "b": 0.75, "zero": 0.0}
    )
    assert any("zero weight" in warning for warning in comparison.warnings)
    means = {
        name: float(np.mean(comparison.results[name]["profit"]))
        for name in comparison.scenario_names
    }
    expected_mean = 0.25 * means["a"] + 0.75 * means["b"]
    assert comparison.weighted_mean("profit") == pytest.approx(expected_mean)
    assert comparison.weighted_mean("profit") != pytest.approx(means["zero"])
    weighted = comparison.weighted_summary_table()
    assert list(weighted.index) == ["profit"]
    assert weighted.loc["profit", "mean"] == pytest.approx(expected_mean)
    assert weighted.loc["profit", "valid_count"] == 100
    assert weighted.loc["profit", "p50"] == pytest.approx(
        comparison.weighted_quantile("profit", 0.5)
    )
    combined_values = np.concatenate(
        [
            comparison.results["a"]["profit"],
            comparison.results["b"]["profit"],
        ]
    )
    combined_weights = np.concatenate(
        [
            np.full(50, 0.25 / 50),
            np.full(50, 0.75 / 50),
        ]
    )
    order = np.argsort(combined_values, kind="mergesort")
    expected_quantile = combined_values[order][
        np.searchsorted(
            np.cumsum(combined_weights[order]) / combined_weights.sum(),
            0.25,
            side="left",
        )
    ]
    assert comparison.quantile("profit", 0.25) == pytest.approx(
        float(expected_quantile)
    )
    # Weighted CDF/target probabilities equal the normalized scenario sums.
    point = 2.0
    expected_cdf = 0.25 * float(
        np.mean(comparison.results["a"]["profit"] <= point)
    ) + 0.75 * float(np.mean(comparison.results["b"]["profit"] <= point))
    assert comparison.weighted_cdf("profit", point) == pytest.approx(expected_cdf)
    np.testing.assert_allclose(
        comparison.weighted_cdf("profit", [point, 10.0]),
        [
            expected_cdf,
            0.25 * float(np.mean(comparison.results["a"]["profit"] <= 10.0))
            + 0.75 * float(np.mean(comparison.results["b"]["profit"] <= 10.0)),
        ],
    )
    expected_target = 0.25 * float(
        np.mean(comparison.results["a"]["profit"] >= point)
    ) + 0.75 * float(np.mean(comparison.results["b"]["profit"] >= point))
    assert comparison.weighted_probability_of_target("profit", point) == pytest.approx(
        expected_target
    )
    weighted_targets = comparison.weighted_target_probability_table()
    assert weighted_targets.iloc[0]["probability"] == pytest.approx(expected_target)
    summary = comparison.summary_table()
    assert summary.loc[("zero", "profit"), "weight"] == 0.0
    assert summary.loc[("zero", "profit"), "normalized_weight"] == 0.0
    risk = comparison.risk_table()
    assert risk.loc[("zero", "profit"), "normalized_weight"] == 0.0
    targets = comparison.target_probability_table()
    assert set(targets["normalized_weight"]) == {0.25, 0.75, 0.0}
    json.dumps(comparison.to_manifest(), allow_nan=False)
    with pytest.raises(InvalidParameterError, match="weight"):
        Scenario("bad", weight=-1)
    with pytest.raises(InvalidParameterError, match="weight"):
        Scenario("bad", weight=math.nan)
    with pytest.raises(InvalidParameterError, match="weight"):
        Scenario("bad", weight=True)  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="positive finite"):
        run_scenarios(
            model,
            [Scenario("a", weight=0), Scenario("b", weight=0)],
        )


def test_override_validation_empty_and_degenerate_scenarios():
    model = _profit_model()
    with pytest.raises(InvalidParameterError, match="unknown scenario names"):
        model.run_scenarios({"base": {}}, weights={"missing": 1.0})
    with pytest.raises(InvalidParameterError, match="same length"):
        model.run_scenarios({"base": {}, "high": {"bid": 1.0}}, weights=[1.0])
    with pytest.raises(InvalidParameterError, match="weights must be"):
        model.run_scenarios({"base": {}}, weights="bad")
    with pytest.raises(InvalidParameterError, match="only one of nodes"):
        model.run_scenarios({"base": {}}, nodes="profit", outputs="profit")
    with pytest.raises(InvalidParameterError, match="At least one scenario"):
        model.run_scenarios([])
    with pytest.raises(InvalidParameterError, match="At least one scenario"):
        model.run_scenarios({})
    with pytest.raises(InvalidParameterError, match="Duplicate scenario name"):
        model.scenarios(
            [Scenario("dup", inputs={"bid": 1}), Scenario("dup", inputs={"bid": 2})]
        )
    with pytest.raises(InvalidParameterError, match="name"):
        Scenario("")
    with pytest.raises(InvalidParameterError, match="must be a mapping"):
        Scenario("x", inputs=[])  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="must be a mapping"):
        Scenario("x", distributions=[])  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="mapping"):
        run_scenarios(model, {"base": ["not", "a", "mapping"]})
    with pytest.raises(InvalidParameterError, match="requires a non-empty 'name'"):
        run_scenarios(model, [{"inputs": {"bid": 1}}])
    with pytest.raises(InvalidParameterError, match="unknown input node"):
        model.run_scenarios({"bad": {"inputs": {"missing": 1}}})
    with pytest.raises(InvalidParameterError, match="not an input"):
        model.run_scenarios({"bad": {"inputs": {"cost": 1}}})
    with pytest.raises(InvalidParameterError, match="not a distribution"):
        model.run_scenarios({"bad": {"distributions": {"bid": {"mode": 1}}}})
    with pytest.raises(InvalidParameterError, match="unknown distribution node"):
        model.run_scenarios({"bad": {"distributions": {"missing": {"x": 1}}}})
    with pytest.raises(InvalidParameterError, match="output.*node"):
        model.run_scenarios({"bad": {"profit": {"x": 1}}})
    with pytest.raises(InvalidParameterError, match="parameter mapping"):
        model.run_scenarios({"bad": {"distributions": {"cost": 12.0}}})
    with pytest.raises(InvalidParameterError, match="invalid model overrides"):
        model.run_scenarios(
            {"bad": {"distributions": {"cost": {"left": 12.0, "mode": 13.0}}}}
        )
    with pytest.raises(InvalidParameterError, match="unknown model setting"):
        model.run_scenarios({"bad": {"settings": {"unknown": 1}}})
    with pytest.raises(InvalidParameterError, match="invalid seed"):
        model.run_scenarios({"bad": {"settings": {"seed": object()}}})
    with pytest.raises(InvalidParameterError, match="nsim must be a positive"):
        model.run_scenarios({"bad": {"settings": {"nsim": 0}}})
    with pytest.raises(InvalidParameterError, match="invalid sampling"):
        model.run_scenarios({"bad": {"settings": {"sampling": "bogus"}}})
    with pytest.raises(InvalidParameterError, match="Invalid parameters"):
        model.run_scenarios({"bad": {"distributions": {"cost": {"unknown": 1}}}})
    with pytest.raises(InvalidParameterError, match="unknown override target"):
        run_scenarios(model, {"bad": {"not_a_node": 1}})
    with pytest.raises(InvalidParameterError, match="duplicate input override"):
        model.run_scenarios(
            {
                "bad": {
                    "name": "bad",
                    "inputs": {"bid": 1},
                    "bid": 2,
                }
            }
        )

    # One empty-override scenario and single scenario comparisons are valid.
    base_only = run_scenarios(model, {"base": {}})
    assert len(base_only) == 1
    assert len(base_only.dominance_table("profit")) == 0
    assert list(base_only.dominance_table("profit").columns)[:4] == [
        "scenario_a",
        "scenario_b",
        "weight_a",
        "weight_b",
    ]
    assert len(base_only.weighted_summary_table()) == 1
    # DataFrame attribute proxy and repr.
    assert "ScenarioComparison" in repr(base_only)
    assert "ScenarioRun" in repr(base_only["base"])

    # Sweep validation and degenerate grids.
    with pytest.raises(InvalidParameterError, match="values must contain"):
        model.run_scenario_sweep("bid", [])
    with pytest.raises(InvalidParameterError, match="values must be a non-empty"):
        model.run_scenario_sweep("bid", "10")
    with pytest.raises(InvalidParameterError, match="Unknown sweep parameter"):
        model.run_scenario_sweep("missing", [1, 2])
    with pytest.raises(InvalidParameterError, match="use an input node"):
        model.run_scenario_sweep("cost", [1, 2])
    with pytest.raises(InvalidParameterError, match="Unknown sweep distribution"):
        model.run_scenario_sweep("missing.mode", [1, 2])
    with pytest.raises(InvalidParameterError, match="not a distribution"):
        model.run_scenario_sweep("bid.param", [1, 2])
    with pytest.raises(InvalidParameterError, match="same length"):
        model.run_scenario_sweep("bid", [1, 2], names=["a"])
    with pytest.raises(InvalidParameterError, match="same length"):
        model.run_scenario_sweep("bid", [1, 2], weights=[1])
    with pytest.raises(InvalidParameterError, match="duplicate scenario names"):
        model.run_scenario_sweep("bid", [10, 10])
    with pytest.raises(InvalidParameterError, match="non-empty"):
        model.run_scenario_sweep("bid", [1], names=[""])
    with pytest.raises(InvalidParameterError, match="sequence"):
        model.run_scenario_sweep("bid", [1, 2], names="ab")
    with pytest.raises(InvalidParameterError, match="Base distribution override"):
        model.run_scenario_sweep(
            "cost.mode",
            [7.0, 8.0],
            base={"distributions": {"cost": Triangular(1, 2, 3)}},
        )
    with pytest.raises(KeyError, match="Unknown node"):
        run_scenarios(model, {"base": {}}, nodes="missing")
    with pytest.raises(InvalidParameterError, match="At least one node"):
        run_scenarios(model, {"base": {}}, nodes=[])
    with pytest.raises(InvalidParameterError, match="Model-compatible"):
        run_scenarios(object(), {"base": {}})


def test_comparison_plots_are_headless_and_side_effect_free(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    model = _profit_model(seed=5, nsim=80)
    comparison = run_scenarios(
        model,
        {
            "low": {"inputs": {"bid": 9.0}},
            "high": {"inputs": {"bid": 11.0}},
        },
    )
    cdf_figure = comparison.plot_cdf("profit")
    assert isinstance(cdf_figure, Figure)
    assert len(cdf_figure.axes) == 1
    assert len(cdf_figure.axes[0].lines) == 2
    assert list(cwd.iterdir()) == []
    assert plt.get_fignums() == []

    exceedance_figure = comparison.plot_exceedance("profit", threshold=0.0)
    assert isinstance(exceedance_figure, Figure)
    axes = exceedance_figure.axes[0]
    assert len(axes.lines) == 3
    assert axes.get_ylim()[1] == pytest.approx(1.05)
    assert plt.get_fignums() == []

    saved = tmp_path / "comparison_cdf.png"
    comparison.plot_cdf("profit", save_path=saved, close=True)
    assert saved.is_file()
    assert list(cwd.iterdir()) == []
    with pytest.raises(InvalidParameterError, match="threshold"):
        comparison.plot_exceedance("profit", threshold=math.nan)
    with pytest.raises(KeyError, match="Unknown node"):
        comparison.plot_cdf("missing")
    with pytest.raises(KeyError, match="Unknown node"):
        comparison.plot_exceedance("missing")


def test_legacy_scenario_aliases_and_json_manifest_seed_types():
    model = _profit_model(seed="seed-text", nsim=30)
    comparison = model.compare_scenarios(
        {
            "base": {"settings": {"seed": b"bytes-seed"}},
        },
    )
    manifest = comparison.to_manifest()
    assert manifest["runs"]["base"]["seed"] == b"bytes-seed".hex()
    json.dumps(manifest, allow_nan=False)
    assert model.run_scenario_sweep("bid", [10.0]).scenario_names == ("bid=10",)
