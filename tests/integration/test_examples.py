import importlib.util
import json
import os
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pytest

EXAMPLES_DIR = Path(__file__).resolve().parents[2] / "examples"


@lru_cache(maxsize=None)
def _load_example(filename: str):
    path = EXAMPLES_DIR / filename
    spec = importlib.util.spec_from_file_location(
        f"skrisk_example_{path.stem}",
        path,
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_results_equal(left, right) -> None:
    for node in left:
        first = left[node]
        second = right[node]
        if isinstance(first, np.ndarray) and first.dtype == object:
            assert len(first) == len(second)
            for first_item, second_item in zip(first, second, strict=True):
                np.testing.assert_array_equal(first_item, second_item)
        else:
            np.testing.assert_array_equal(first, second)


def test_miller_example_is_deterministic_and_matches_reference_behavior():
    miller = _load_example("miller_rowwise.py")
    first = miller.run_example(seed=42, nsim=300)
    second = miller.build_model(seed=42, nsim=300).run()
    chunked = miller.build_model(seed=42, nsim=300).run(chunk_size=17)

    assert first.metadata["name"] == "miller-rowwise"
    assert first["competing_bids"].dtype == object
    assert first["win_contract"].dtype == np.dtype(bool)
    assert first["profit"].shape == (300,)
    assert np.isfinite(first["profit"]).all()
    assert 0.0 < float(first["win_contract"].mean()) < 1.0
    assert first["num_competitors"].min() >= 0
    assert first["num_competitors"].max() <= 4
    np.testing.assert_array_equal(
        np.array([len(item) for item in first["competing_bids"]]),
        first["num_competitors"],
    )
    expected_profit = (
        first["win_contract"] * (first["my_bid"] - first["project_cost"])
        - first["bid_cost"]
    )
    np.testing.assert_allclose(first["profit"], expected_profit)
    no_competitors = first["num_competitors"] == 0
    assert np.all(first["win_contract"][no_competitors])

    _assert_results_equal(first, second)
    _assert_results_equal(first, chunked)
    assert first.correlation_diagnostics == second.correlation_diagnostics

    different_seed = miller.build_model(seed=43, nsim=300).run()
    assert not np.allclose(first["profit"], different_seed["profit"])


def test_miller_profit_risk_metrics_and_stoplight_workflow():
    miller = _load_example("miller_rowwise.py")
    result = miller.build_model(seed=42, nsim=600).run()
    metrics = result.risk_metrics(
        nodes=["profit"],
        confidence_levels=(0.90, 0.95),
        tail="lower",
    )
    profit_metrics = metrics["profit"]
    assert profit_metrics.var_at(0.95) == pytest.approx(
        float(np.quantile(result["profit"], 0.05))
    )
    assert profit_metrics.cvar_at(0.95) <= profit_metrics.var_at(0.95)
    assert profit_metrics.cvar_at(0.90) <= profit_metrics.var_at(0.90)
    assert 0.0 <= result.probability_of_profit("profit") <= 1.0
    assert result.exceedance_probability("profit", 0.0) == pytest.approx(
        result.probability_of_profit("profit")
    )
    assert result.cdf("profit", 0.0) == pytest.approx(
        1.0 - result.exceedance_probability("profit", 0.0)
    )
    stoplight = result.stoplight("profit", (-2_000.0, 0.0), tail="lower")
    table = stoplight.to_dataframe()
    assert list(table["band"]) == ["Red", "Yellow", "Green"]
    assert table["probability"].sum() == pytest.approx(1.0)
    json.dumps(stoplight.to_dict(), allow_nan=False)


def test_miller_bid_sweep_uses_scenario_api_and_is_deterministic():
    miller = _load_example("miller_rowwise.py")
    first = miller.run_bid_sweep(
        seed=11,
        nsim=120,
        bids=(9_500, 10_500, 11_500),
    )
    second = miller.run_bid_sweep(
        seed=11,
        nsim=120,
        bids=(9_500, 10_500, 11_500),
    )
    assert first.scenario_names == (
        "my_bid=9500",
        "my_bid=10500",
        "my_bid=11500",
    )
    assert first.output_names == ("profit",)
    assert first.scenarios["my_bid=10500"].inputs == {"my_bid": 10500}
    for name in first.scenario_names:
        for node in ("profit", "win_contract", "project_cost"):
            np.testing.assert_array_equal(
                first.results[name][node],
                second.results[name][node],
            )
        assert first.results[name].metadata["scenario"]["inputs"] == {
            "my_bid": first.scenarios[name].inputs["my_bid"]
        }
    summary = first.summary_table()
    assert len(summary) == 3
    assert list(summary.index.names) == ["scenario", "node"]
    assert (summary["mean"].diff().dropna() > 0).all()
    targets = first.target_probability_table()
    assert len(targets) == 3
    assert ((targets["probability"] >= 0) & (targets["probability"] <= 1)).all()
    stoplight = first.stoplight_table()
    assert set(stoplight["scenario"]) == set(first.scenario_names)
    assert len(stoplight) == 9
    cdf = first.cdf_table(points=7)
    assert len(cdf) == 21
    dominance = first.dominance_table("profit")
    assert len(dominance) == 3
    json.dumps(first.to_manifest(), allow_nan=False)


def test_camera_warranty_example_is_deterministic_and_uses_formulas():
    camera = _load_example("camera_warranty.py")
    model = camera.build_model(seed=7, nsim=500)
    first = model.run()
    second = model.run()
    chunked = model.run(chunk_size=23)

    assert first.metadata["name"] == "camera-warranty"
    assert first.node_metadata["lifetime_of_camera"]["distribution"] == "gamma"
    assert first.node_metadata["replacement_cost"]["distribution"] == "lognormal"
    assert first.node_metadata["discounted_cost"]["expression"] == (
        "cost_to_company / (1 + discount_rate) ** time_of_failure"
    )
    assert first.node_metadata["npv_of_profit"]["node_type"] == "output"
    assert first.node_metadata["npv_of_profit"]["expression"] == (
        "cost_for_customer - discounted_cost"
    )

    failures = first["failures_within_warranty"]
    assert failures.dtype == np.dtype(bool)
    np.testing.assert_array_equal(
        failures,
        first["lifetime_of_camera"] <= first["warranty_period"],
    )
    np.testing.assert_allclose(
        first["time_of_failure"],
        np.where(
            failures,
            first["lifetime_of_camera"],
            first["warranty_period"],
        ),
    )
    np.testing.assert_allclose(
        first["cost_to_company"],
        np.where(failures, first["replacement_cost"], 0.0),
    )
    expected_discounted = (
        first["cost_to_company"]
        / (1.0 + first["discount_rate"]) ** first["time_of_failure"]
    )
    np.testing.assert_allclose(first["discounted_cost"], expected_discounted)
    np.testing.assert_allclose(
        first["npv_of_profit"],
        first["cost_for_customer"] - expected_discounted,
    )
    assert np.all(first["cost_to_company"][~failures] == 0.0)
    assert np.all(first["npv_of_profit"] <= first["cost_for_customer"])
    camera.validate_result(first)

    _assert_results_equal(first, second)
    _assert_results_equal(first, chunked)

    different_seed = camera.build_model(seed=8, nsim=500).run()
    assert not np.allclose(
        first["npv_of_profit"],
        different_seed["npv_of_profit"],
    )


def test_retirement_planning_example_is_deterministic_and_uses_real_cash_formulas():
    retirement = _load_example("retirement_planning.py")
    probabilities = retirement.damped_scenario_probabilities(0.98)
    assert probabilities.shape == (62,)
    assert float(probabilities.sum()) == pytest.approx(1.0)
    assert probabilities[0] == pytest.approx(0.0082, abs=1e-4)
    assert probabilities[-1] == pytest.approx(0.0280, abs=1e-4)
    assert np.all(np.diff(probabilities) > 0.0)
    uniform = retirement.damped_scenario_probabilities(1.0)
    np.testing.assert_allclose(uniform, np.full(62, 1.0 / 62.0))

    model = retirement.build_model(seed=13, nsim=300)
    first = model.run()
    second = model.run()
    chunked = model.run(chunk_size=37)

    assert first.metadata["name"] == "investing-for-retirement"
    assert first.output_names == ("final_cash_today",)
    assert first.node_metadata["nominal_cash"]["node_type"] == "operation"
    assert first.node_metadata["final_cash_today"]["expression"] == (
        "nominal_cash * final_deflator"
    )
    assert first.node_metadata["total_contributions"]["expression"] == (
        "annual_investment * planning_horizon"
    )
    retirement.validate_result(first)
    assert first["scenario_years"].dtype == object
    assert first["scenario_years"].shape == (300,)
    assert all(len(row) == 40 for row in first["scenario_years"])
    assert all(
        set(row).issubset(set(first["historical_years"]))
        for row in first["scenario_years"]
    )
    assert first["final_cash_today"].shape == (300,)
    assert np.isfinite(first["final_cash_today"]).all()
    assert np.all(first["nominal_cash"] > 0.0)
    assert np.all(first["final_deflator"] > 0.0)
    np.testing.assert_allclose(
        first["final_cash_today"],
        first["nominal_cash"] * first["final_deflator"],
    )
    assert float(first["total_contributions"]) == pytest.approx(40_000.0)
    assert float(first["final_cash_today"].mean()) > 40_000.0
    assert 0.0 < float(first.probability_of_target("final_cash_today", 40_000.0)) < 1.0
    lower_tail = first.risk_metrics(
        nodes=["final_cash_today"],
        confidence_levels=(0.95,),
        tail="lower",
    )["final_cash_today"]
    assert lower_tail.var_at(0.95) == pytest.approx(
        float(np.quantile(first["final_cash_today"], 0.05))
    )
    assert lower_tail.cvar_at(0.95) <= lower_tail.var_at(0.95)

    _assert_results_equal(first, second)
    _assert_results_equal(first, chunked)

    different_seed = retirement.build_model(seed=14, nsim=300).run()
    assert not np.allclose(
        first["final_cash_today"],
        different_seed["final_cash_today"],
    )

    shorter = retirement.run_example(seed=5, nsim=40, horizon=10)
    retirement.validate_result(shorter)
    assert all(len(row) == 10 for row in shorter["scenario_years"])
    assert float(shorter["total_contributions"]) == pytest.approx(10_000.0)


def test_retirement_strategy_comparison_uses_scenario_api_and_is_deterministic():
    retirement = _load_example("retirement_planning.py")
    first = retirement.run_strategy_comparison(seed=7, nsim=120)
    second = retirement.run_strategy_comparison(seed=7, nsim=120)
    expected_names = (
        "stocks_80_bonds_10_bills_10",
        "stocks_60_bonds_20_bills_20",
        "stocks_40_bonds_30_bills_30",
    )
    assert first.scenario_names == expected_names
    assert first.output_names == ("final_cash_today",)
    for name in first.scenario_names:
        for node in ("final_cash_today", "nominal_cash", "final_deflator"):
            np.testing.assert_array_equal(
                first.results[name][node],
                second.results[name][node],
            )
        assert first.scenarios[name].description
        assert first.results[name].metadata["scenario"]["description"] == (
            first.scenarios[name].description
        )

    summary = first.summary_table()
    risk = first.risk_table()
    targets = first.target_probability_table()
    assert len(summary) == 3
    assert set(summary["scenario"]) == set(expected_names)
    assert {"mean", "median", "p05", "p95"} <= set(summary.columns)
    assert len(risk) == 3
    assert {"var_95", "cvar_95"} <= set(risk.columns)
    assert (risk["var_95"] > 0.0).all()
    assert (risk["cvar_95"] <= risk["var_95"]).all()
    assert len(targets) == 3
    assert ((targets["probability"] >= 0.0) & (targets["probability"] <= 1.0)).all()
    assert (
        first.results[expected_names[0]]["final_cash_today"].mean()
        > first.results[expected_names[-1]]["final_cash_today"].mean()
    )
    json.dumps(first.to_manifest(), allow_nan=False)


def test_selling_condos_example_is_deterministic_and_reproduces_bonus_logic():
    condos = _load_example("selling_condos.py")
    deterministic = condos.run_deterministic_case()
    assert deterministic["months_to_sell_out"] == 24
    assert deterministic["total_bonus"] == pytest.approx(700_000.0)
    assert deterministic["npv"] == pytest.approx(2_824_333.456, rel=1e-6)

    model = condos.build_model(seed=7, nsim=400)
    first = model.run()
    second = model.run()
    chunked = model.run(chunk_size=37)

    assert first.metadata["name"] == "selling-condos-blackstone"
    assert first.output_names == ("months_to_sell_out", "total_bonus", "npv")
    assert first.node_metadata["commission_per_sale"]["expression"] == (
        "condo_price * commission_rate"
    )
    assert first.node_metadata["year1_sales_threshold"]["expression"] == (
        "condos_to_sell / 2"
    )
    assert first.node_metadata["total_bonus"]["expression"] == (
        "year1_bonus + year2_bonus"
    )
    assert first.node_metadata["npv"]["expression"] == ("npv_operations + npv_bonuses")
    condos.validate_result(first)

    months = first["months_to_sell_out"]
    total_bonus = first["total_bonus"]
    npv = first["npv"]
    assert months.shape == (400,)
    assert np.issubdtype(months.dtype, np.integer)
    assert months.min() >= 1
    assert months.max() <= 40
    assert np.isfinite(npv).all()
    assert np.isfinite(total_bonus).all()
    assert np.isin(total_bonus, [0.0, 200_000.0, 500_000.0, 700_000.0]).all()
    assert np.allclose(npv, first["npv_operations"] + first["npv_bonuses"])
    assert np.allclose(
        total_bonus,
        first["year1_bonus"] + first["year2_bonus"],
    )
    assert first["monthly_demands"].dtype == object
    assert all(len(row) == 40 for row in first["monthly_demands"])
    demand_values = np.concatenate(
        [np.asarray(row, dtype=int) for row in first["monthly_demands"]]
    )
    assert demand_values.min() >= 0
    assert 4.5 < float(demand_values.mean()) < 5.5
    assert first["condo_path"].dtype == object
    assert all(item["unsold_condos"] >= 0 for item in first["condo_path"])

    deterministic_npv = float(deterministic["npv"])
    assert float(npv.mean()) < deterministic_npv
    both_bonus_probability = float(
        first.probability_of_target("total_bonus", 700_000.0)
    )
    assert 0.2 < both_bonus_probability < 0.6
    assert 0.0 < float(first.cdf("months_to_sell_out", 24.0)) < 1.0
    lower_tail = first.risk_metrics(
        nodes=["npv"],
        confidence_levels=(0.95,),
        tail="lower",
    )["npv"]
    assert lower_tail.var_at(0.95) == pytest.approx(float(np.quantile(npv, 0.05)))
    assert lower_tail.cvar_at(0.95) <= lower_tail.var_at(0.95)

    for node in (
        "months_to_sell_out",
        "total_bonus",
        "npv",
        "year1_bonus",
        "year2_bonus",
        "npv_operations",
        "npv_bonuses",
    ):
        np.testing.assert_array_equal(first[node], second[node])
        np.testing.assert_array_equal(first[node], chunked[node])
    for first_row, second_row, chunked_row in zip(
        first["monthly_demands"],
        second["monthly_demands"],
        chunked["monthly_demands"],
        strict=True,
    ):
        np.testing.assert_array_equal(first_row, second_row)
        np.testing.assert_array_equal(first_row, chunked_row)
    for first_row, second_row, chunked_row in zip(
        first["condo_path"],
        second["condo_path"],
        chunked["condo_path"],
        strict=True,
    ):
        assert first_row == second_row == chunked_row

    different_seed = condos.build_model(seed=8, nsim=400).run()
    assert not np.array_equal(months, different_seed["months_to_sell_out"])
    assert not np.allclose(npv, different_seed["npv"])

    shorter = condos.run_example(seed=5, nsim=50, horizon_months=12)
    condos.validate_result(shorter)
    assert all(len(row) == 12 for row in shorter["monthly_demands"])
    assert (shorter["months_to_sell_out"] <= 12).all()
    assert (shorter["year2_bonus"] == 0.0).all()


def test_march_madness_example_is_deterministic_and_tallies_tournament_progress():
    madness = _load_example("march_madness.py")
    assert len(madness.TEAM_NAMES) == 64
    assert len(set(madness.TEAM_NAMES)) == 64
    assert madness.TEAM_RATINGS.shape == (64,)
    assert np.isfinite(madness.TEAM_RATINGS).all()
    ratings_by_name = dict(madness.TOURNAMENT_TEAMS)
    assert ratings_by_name["North Carolina"] == pytest.approx(93.48)
    assert ratings_by_name["Pittsburgh"] == pytest.approx(92.78)
    assert ratings_by_name["Duke"] == pytest.approx(92.20)
    assert ratings_by_name["East Tenn. St."] == pytest.approx(73.94)
    assert ratings_by_name["Radford"] == pytest.approx(72.19)

    model = madness.build_model(seed=11, nsim=300)
    first = model.run()
    second = model.run()
    chunked = model.run(chunk_size=29)

    assert first.metadata["name"] == "march-madness-2009"
    assert first.output_names == (
        "champion_index",
        "finalist_1_index",
        "finalist_2_index",
        "semifinalist_1_index",
        "semifinalist_2_index",
        "semifinalist_3_index",
        "semifinalist_4_index",
        "champion_rating_advantage",
    )
    assert first.node_metadata["tournament_games"]["expression"] == ("team_count - 1")
    assert first.node_metadata["uniform_champion_probability"]["expression"] == (
        "1 / team_count"
    )
    assert first.node_metadata["champion_rating_advantage"]["expression"] == (
        "champion_rating - field_average_rating"
    )
    assert first.node_metadata["tournament_path"]["rowwise"] is True
    madness.validate_result(first)
    assert int(first["tournament_games"]) == 63
    assert float(first["uniform_champion_probability"]) == pytest.approx(1.0 / 64.0)
    assert first["tournament_path"].dtype == object
    assert first["tournament_path"].shape == (300,)

    tallies = madness.tally_results(first)
    assert tallies["champion_counts"].shape == (64,)
    assert tallies["champion_counts"].sum() == 300
    assert tallies["finalist_counts"].sum() == 600
    assert tallies["semifinalist_counts"].sum() == 1200
    assert np.all(tallies["champion_counts"] <= tallies["finalist_counts"])
    assert np.all(tallies["finalist_counts"] <= tallies["semifinalist_counts"])
    assert np.all(tallies["champion_counts"] >= 0)
    assert np.count_nonzero(tallies["champion_counts"]) >= 2
    assert tallies["champion_probabilities"].sum() == pytest.approx(1.0)
    assert tallies["finalist_probabilities"].sum() == pytest.approx(2.0)
    assert tallies["semifinalist_probabilities"].sum() == pytest.approx(4.0)
    assert float(first["champion_rating"].mean()) > float(first["field_average_rating"])

    _assert_results_equal(first, second)
    _assert_results_equal(first, chunked)

    different_seed = madness.build_model(seed=12, nsim=300).run()
    assert not np.array_equal(
        first["champion_index"],
        different_seed["champion_index"],
    )

    smaller_sd = madness.run_example(seed=5, nsim=40, spread_sd=1.0)
    madness.validate_result(smaller_sd)
    assert np.isfinite(smaller_sd["champion_rating_advantage"]).all()


def test_contract_bidding_compatibility_example_uses_v2_api():
    source = (EXAMPLES_DIR / "contract_bidding.py").read_text(encoding="utf-8")
    assert "RiskProject" not in source
    assert "class " not in source
    module = _load_example("contract_bidding.py")
    first = module.run_example(seed=5, nsim=200)
    second = module.build_model(seed=5, nsim=200).run()
    assert first["profit"].shape == (200,)
    assert np.isfinite(first["profit"]).all()
    assert first["win_contract"].dtype == np.dtype(bool)
    _assert_results_equal(first, second)


def test_example_sources_do_not_use_deprecated_riskproject_subclassing():
    for path in sorted(EXAMPLES_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        assert "RiskProject" not in source, path.name
        assert "class " not in source, path.name


def test_examples_run_headless_and_write_only_to_explicit_output_directory(tmp_path):
    cases = [
        ("miller_rowwise.py", "miller_profit_histogram.png"),
        ("camera_warranty.py", "camera_warranty_summary.png"),
        ("retirement_planning.py", "retirement_final_cash_histogram.png"),
        ("selling_condos.py", "selling_condos_summary.png"),
        ("march_madness.py", "march_madness_summary.png"),
    ]
    environment = {**os.environ, "MPLBACKEND": "Agg"}
    for filename, plot_filename in cases:
        stem = Path(filename).stem
        cwd = tmp_path / f"cwd_{stem}"
        cwd.mkdir()
        output_dir = tmp_path / f"out_{stem}"

        base_command = [
            sys.executable,
            str(EXAMPLES_DIR / filename),
            "--seed",
            "11",
            "--nsim",
            "120",
        ]
        without_output = subprocess.run(
            base_command,
            cwd=cwd,
            capture_output=True,
            text=True,
            env=environment,
            timeout=60,
        )
        assert without_output.returncode == 0, without_output.stderr
        assert list(cwd.iterdir()) == []
        assert not output_dir.exists()

        with_output = subprocess.run(
            [*base_command, "--output-dir", str(output_dir)],
            cwd=cwd,
            capture_output=True,
            text=True,
            env=environment,
            timeout=60,
        )
        assert with_output.returncode == 0, with_output.stderr
        assert list(cwd.iterdir()) == []
        assert output_dir.is_dir()
        assert [item.name for item in output_dir.iterdir()] == [plot_filename]
