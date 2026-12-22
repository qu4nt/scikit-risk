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
