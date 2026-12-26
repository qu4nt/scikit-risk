import csv
import hashlib
import runpy
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from skrisk import compare_simulated_observed, dumps_model, load_model
from skrisk.exceptions import SimulationCancelled
from skrisk.services import validate_model_object

REPO_ROOT = Path(__file__).resolve().parents[2]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
CHECKPOINTS = TUTORIAL_ROOT / "checkpoints"
DATA = TUTORIAL_ROOT / "data"
DAG_ASSETS = REPO_ROOT / "docs" / "assets" / "tutorials" / "coffee-cart"

CHECKPOINT_SPECS = {
    "step-01-baseline": {
        "nodes": 9,
        "model_hash": "38cddff77298275279c5b778cd3fcc44eedb663ec274ad504984dba5d8c5dab5",
    },
    "step-02-distributions": {
        "nodes": 15,
        "model_hash": "8103c8249ce33b4e0c5d3339626caa15188523f8831f4902a83b91742b74ca67",
    },
    "step-03-capacity": {
        "nodes": 21,
        "model_hash": "aab57bddd8cf3181860863528115b33b46128dcb982cec071991cf54a04a45ae",
    },
    "step-04-festival": {
        "nodes": 31,
        "model_hash": "5a8a9d84a02a76ebdeb4b8fc62d0b3c67fb1f1ac83d3a68eccf9a7d639fc9d63",
    },
    "step-05-correlations": {
        "nodes": 31,
        "model_hash": "03305ae5033a943bd8b76549b57ab7d32af37046664f94cac3f5dbc2bf72e9f5",
    },
    "step-06-sampling": {
        "nodes": 31,
        "model_hash": "e0d9589bde40b6bcb3771a2fa4bf6c12b6671c5994b5a2399bfbcdd79eb537b2",
    },
    "step-07-fitting-calibration": {
        "nodes": 31,
        "model_hash": "85c6453e363470895a377a44dd33ce25824082778237bff20424b58412f7e39c",
    },
    "step-08-risk": {
        "nodes": 31,
        "model_hash": "024bb0661d3f7e98719f34de8ffd70b901bb3d630328e71e7dc1704e308e9aaf",
    },
    "step-09-sensitivity": {
        "nodes": 31,
        "model_hash": "8ef6fa4fdf1842c7a62e159087b667c242344f68ebe8c5f07ccff8e3921e34b2",
    },
    "step-10-scenarios": {
        "nodes": 31,
        "model_hash": "d45a425836c9459c7ebc723395b572565f1fdd7340d22d1c6c02b7c2f6a91ea5",
    },
}

SCRIPT_OUTPUT_TOKENS = {
    "step-05-correlations": (
        "Correlation method:",
        "Achieved Spearman matrix:",
        "Max absolute correlation error:",
        "Expected total profit:",
    ),
    "step-06-sampling": (
        "Default sampling: latin_hypercube (nsim=2048)",
        "Sampler comparison (nsim=1024, seed=42):",
        "Convergence:",
        "Chunk invariance: True",
        "Parallel workers=2: True",
        "Cancellation: stopped after 1 progress event",
    ),
    "step-07-fitting-calibration": (
        "Data rows: 626",
        "Normalized daily demand:",
        "Best fit: normal",
        "Calibration: train passed=True",
        "Alternatives on holdout:",
        "Expected total profit:",
    ),
    "step-08-risk": (
        "Lower-tail 90% VaR:",
        "Lower-tail 95% VaR:",
        "Probability of profit:",
        "Stoplight bands:",
    ),
    "step-09-sensitivity": (
        "Local sensitivity ranking",
        "Tornado swings",
        "Global Sobol:",
        "Sobol warnings:",
    ),
    "step-10-scenarios": (
        "Scenario summary",
        "Scenario lower-tail risk",
        "Target probability",
        "Weighted mixture total_profit:",
        "Festival quote sweep",
    ),
}

DEMAND_FIXTURES = {
    "riverbend_demand_train_2024.csv": (
        313,
        "64f754be2bfb8b4161e5c633ebfd5c9676a725b9742feefca77eeaf08a16e877",
    ),
    "riverbend_demand_holdout_2025.csv": (
        313,
        "a5627f94ad80d7c8283fd62483396146b31f9b613c3dfe3e1362d244e156e170",
    ),
}


def test_coffee_cart_data_is_deterministic_and_documented():
    generator = DATA / "generate_riverbend_sales.py"
    completed = subprocess.run(
        [sys.executable, str(generator), "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "rows=626" in completed.stdout

    data_path = DATA / "riverbend_sales.csv"
    digest = hashlib.sha256(data_path.read_bytes()).hexdigest()
    provenance = (DATA / "PROVENANCE.md").read_text(encoding="utf-8")
    assert digest in provenance
    with data_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 626
    assert rows[0]["date"] == "2024-01-02"
    assert rows[-1]["date"] == "2025-12-31"
    assert set(rows[0]) == {
        "date",
        "month",
        "day_of_week",
        "is_weekend",
        "weather",
        "temperature_f",
        "cups_sold",
        "catering_requests",
    }
    assert {row["day_of_week"] for row in rows} == {
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    }
    assert len({row["month"] for row in rows}) == 24

    fixture_generator = DATA / "generate_demand_fixtures.py"
    completed = subprocess.run(
        [sys.executable, str(fixture_generator), "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "rows=313" in completed.stdout
    weather_factors = {"sunny": 1.0, "cloudy": 0.95, "rainy": 0.78}
    first = rows[0]
    expected_first = (
        float(first["cups_sold"])
        / weather_factors[first["weather"]]
        / (1.18 if int(first["is_weekend"]) == 1 else 1.0)
    )
    for filename, (expected_rows, expected_digest) in DEMAND_FIXTURES.items():
        fixture_path = DATA / filename
        fixture_digest = hashlib.sha256(fixture_path.read_bytes()).hexdigest()
        assert fixture_digest == expected_digest
        assert fixture_digest in provenance
        with fixture_path.open(encoding="utf-8", newline="") as handle:
            fixture_rows = list(csv.DictReader(handle))
        assert len(fixture_rows) == expected_rows
        assert list(fixture_rows[0]) == ["date", "normalized_cups"]
        if filename.endswith("2024.csv"):
            assert fixture_rows[0]["date"] == "2024-01-02"
            assert fixture_rows[-1]["date"] == "2024-12-31"
            assert (
                abs(float(fixture_rows[0]["normalized_cups"]) - expected_first) < 1e-9
            )
        else:
            assert fixture_rows[0]["date"] == "2025-01-01"
            assert fixture_rows[-1]["date"] == "2025-12-31"


def test_coffee_cart_setup_checkpoint_runs_cleanly(tmp_path):
    script = CHECKPOINTS / "step-00-setup.py"
    completed = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Riverbend Coffee setup OK" in completed.stdout
    assert list(tmp_path.iterdir()) == []


def test_coffee_cart_python_and_yaml_checkpoints_match(tmp_path):
    for slug, expected in CHECKPOINT_SPECS.items():
        script = CHECKPOINTS / f"{slug}.py"
        yaml_path = CHECKPOINTS / f"{slug}.yaml"

        namespace = runpy.run_path(str(script))
        python_model = namespace["build_model"]()
        yaml_model = load_model(yaml_path)

        python_report = validate_model_object(python_model)
        yaml_report = validate_model_object(yaml_model)
        assert python_report.is_valid, [str(issue) for issue in python_report.errors]
        assert python_report.warnings == []
        assert yaml_report.is_valid, [str(issue) for issue in yaml_report.errors]
        assert yaml_report.warnings == []

        assert len(python_model.node_names) == expected["nodes"]
        assert python_model.model_hash == expected["model_hash"]
        assert yaml_model.model_hash == python_model.model_hash
        assert yaml_path.read_text(encoding="utf-8") == dumps_model(python_model)

        python_result = python_model.run()
        repeated_result = python_model.run()
        yaml_result = yaml_model.run()
        # Exact result checksums can differ across platforms because vectorized
        # math libraries differ in the last bits. Python and YAML on the same
        # platform must agree, and repeated runs must be deterministic.
        assert repeated_result.result_checksum == python_result.result_checksum
        assert yaml_result.result_checksum == python_result.result_checksum

        completed = subprocess.run(
            [sys.executable, str(script)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        assert "Nodes:" in completed.stdout
        assert "Model hash:" in completed.stdout
        for token in SCRIPT_OUTPUT_TOKENS.get(slug, ()):
            assert token in completed.stdout, (slug, token)
        assert list(tmp_path.iterdir()) == []


def test_coffee_cart_chapter_05_correlation_invariants():
    namespace = runpy.run_path(str(CHECKPOINTS / "step-05-correlations.py"))
    model = namespace["build_model"]()
    result = model.run()
    namespace["validate_result"](result)
    assert result.nsim == 2_000
    assert result.sampling_method == "monte_carlo"
    groups = result.correlation_diagnostics["groups"]
    assert len(groups) == 1
    group = groups[0]
    assert "gaussian_copula" in group["method"]
    assert "iman_conover" in group["method"]
    assert np.allclose(
        np.asarray(group["target"], dtype=float),
        namespace["CORRELATION_TARGET"],
    )
    assert float(group["max_abs_error"]) < 0.05
    assert abs(float(result["total_profit"].mean()) - 2_206.02) < 1.0
    assert abs(float((result["total_profit"] > 0).mean()) - 0.95) < 0.01


def test_coffee_cart_chapter_06_sampling_and_convergence_invariants():
    namespace = runpy.run_path(str(CHECKPOINTS / "step-06-sampling.py"))
    model = namespace["build_model"]()
    result = model.run()
    namespace["validate_result"](result)
    assert result.sampling_method == "latin_hypercube"
    assert result.nsim == 2_048

    summary = result.summary(nodes=["total_profit"], n_batches=8)["total_profit"]
    assert summary.converged is True
    assert summary.effective_sample_size is not None
    assert summary.effective_sample_size > 256
    assert summary.relative_ci_half_width <= 0.10
    assert summary.mean_ci_lower < summary.mean < summary.mean_ci_upper
    assert abs(float(summary.mean) - 2_158.56) < 1.0

    chunked = model.run(nsim=512, seed=42, chunk_size=128)
    single = model.run(nsim=512, seed=42, chunk_size=512)
    assert chunked.result_checksum == single.result_checksum
    assert np.array_equal(chunked["total_profit"], single["total_profit"])

    parallel = model.run(nsim=512, seed=42, chunk_size=256, workers=2)
    assert parallel.result_checksum == single.result_checksum

    events = []

    def cancel_after_first(event) -> bool:
        events.append(event)
        return False

    try:
        model.run(
            nsim=512,
            seed=42,
            chunk_size=128,
            progress=cancel_after_first,
        )
    except SimulationCancelled:
        pass
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("Progress callback cancellation did not raise.")
    assert len(events) == 1


def test_coffee_cart_chapter_07_fitting_and_calibration_invariants():
    namespace = runpy.run_path(str(CHECKPOINTS / "step-07-fitting-calibration.py"))
    loaded, train, holdout = namespace["load_history"]()
    assert loaded.rows == 626
    assert len(train) == 313 and len(holdout) == 313
    fit_results, moments = namespace["fit_demand"](train)
    best = fit_results.best
    assert best is not None
    assert best.distribution == "normal"
    assert abs(float(best.parameters["mu"]) - 58.389156731192166) < 1e-6
    assert abs(float(best.parameters["sigma"]) - 9.753544706881303) < 1e-6
    assert abs(float(moments.parameters["mu"]) - 58.389156731192166) < 1e-6
    assert abs(float(moments.parameters["sigma"]) - 9.753544706881303) < 1e-6
    assert len(fit_results) == 5
    assert [fit.aic for fit in fit_results] == sorted(fit.aic for fit in fit_results)
    assert fit_results[0].aic < fit_results[1].aic

    model = namespace["build_model"]()
    result = model.run()
    namespace["validate_result"](result)
    simulated = result["daily_demand_base"]
    train_comparison = compare_simulated_observed(
        simulated,
        train,
        name="daily_demand_base",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    holdout_comparison = compare_simulated_observed(
        simulated,
        holdout,
        name="daily_demand_base",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    assert train_comparison.passed is True
    assert holdout_comparison.passed is True
    assert holdout_comparison.ks_passed is True
    assert holdout_comparison.anderson_darling_passed is True
    assert holdout_comparison.pit_uniformity_passed is True
    assert holdout_comparison.calibration_passed is True
    assert holdout_comparison.ks_pvalue is not None
    assert holdout_comparison.ks_pvalue > 0.05
    assert holdout_comparison.calibration_max_abs_deviation is not None
    assert holdout_comparison.calibration_max_abs_deviation < 0.10
    assert holdout_comparison.crps is not None
    assert abs(holdout_comparison.crps - 5.790) < 0.25
    assert holdout_comparison.log_score is not None

    empirical, histogram = namespace["build_empirical_alternatives"](train)
    rng = np.random.default_rng(42)
    empirical_comparison = compare_simulated_observed(
        empirical.sample(rng, 4_096),
        holdout,
        name="empirical_demand",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    histogram_comparison = compare_simulated_observed(
        histogram.sample(rng, 4_096),
        holdout,
        name="histogram_demand",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    assert empirical_comparison.crps is not None
    assert histogram_comparison.crps is not None
    assert abs(empirical_comparison.crps - 5.781) < 0.25
    assert abs(histogram_comparison.crps - 5.790) < 0.25
    assert empirical_comparison.out_of_support_count >= 1
    assert histogram_comparison.out_of_support_count >= 1
    assert abs(float(result["total_profit"].mean()) - 2_060.41) < 1.0
    assert abs(float((result["total_profit"] > 0).mean()) - 0.933) < 0.01


def test_coffee_cart_chapter_08_risk_and_stoplight_invariants():
    model = load_model(CHECKPOINTS / "step-08-risk.yaml")
    result = model.run()
    assert result.nsim == 4_096
    assert result.sampling_method == "latin_hypercube"
    risk = result.risk_metrics(
        nodes=["monthly_profit", "total_profit"],
        confidence_levels=(0.90, 0.95),
        tail="lower",
    )
    total_risk = risk["total_profit"]
    assert abs(total_risk.var_at(0.90) - 264.17) < 1.0
    assert abs(total_risk.cvar_at(0.90) - (-264.78)) < 1.0
    assert abs(total_risk.var_at(0.95) - (-156.92)) < 1.0
    assert abs(total_risk.cvar_at(0.95) - (-596.04)) < 1.0
    assert total_risk.cvar_at(0.95) <= total_risk.var_at(0.95) + 1e-9
    assert total_risk.cvar_at(0.90) <= total_risk.var_at(0.90) + 1e-9
    assert total_risk.var_at(0.95) <= total_risk.var_at(0.90)
    probability_profit = float(result.probability_of_profit("total_profit"))
    target = float(result.probability_of_target("total_profit", 2_000.0))
    assert abs(probability_profit - 0.9333) < 0.005
    assert (
        abs(probability_profit - float((result["total_profit"] > 0.0).mean())) < 1e-12
    )
    assert abs(target - 0.5325) < 0.005
    thresholds = (0.0, 1_000.0, 2_000.0, 3_000.0)
    exceedance = np.asarray(
        result.exceedance_probability("total_profit", thresholds),
        dtype=float,
    )
    assert exceedance.shape == (len(thresholds),)
    assert np.all(np.diff(exceedance) <= 1e-12)
    expected_exceedance = (0.9333, 0.7600, 0.5325, 0.3125)
    assert np.allclose(exceedance, expected_exceedance, atol=0.01)
    stoplight = result.stoplight(
        "total_profit",
        (0.0, 2_000.0),
        tail="lower",
    ).to_dataframe()
    assert list(stoplight["band"]) == ["Red", "Yellow", "Green"]
    assert abs(float(stoplight["probability"].sum()) - 1.0) < 1e-12
    assert int(stoplight["count"].sum()) == 4_096
    probabilities = dict(zip(stoplight["band"], stoplight["probability"]))
    assert abs(float(probabilities["Red"]) - 0.0667) < 0.01
    assert abs(float(probabilities["Yellow"]) - 0.4009) < 0.01
    assert abs(float(probabilities["Green"]) - 0.5325) < 0.01
    assert np.isnan(float(stoplight["lower"].iloc[0]))
    assert abs(float(stoplight["upper"].iloc[0]) - 0.0) < 1e-9
    assert abs(float(stoplight["lower"].iloc[1]) - 0.0) < 1e-9
    assert abs(float(stoplight["upper"].iloc[1]) - 2_000.0) < 1e-9
    assert abs(float(stoplight["lower"].iloc[2]) - 2_000.0) < 1e-9
    assert np.isnan(float(stoplight["upper"].iloc[2]))


def test_coffee_cart_chapter_09_sensitivity_invariants():
    namespace = runpy.run_path(str(CHECKPOINTS / "step-09-sensitivity.py"))
    model = namespace["build_model"]()
    result, local, tornado, sobol = namespace["analyse_sensitivity"](model)
    local_frame = local.to_dataframe().set_index("factor")
    assert len(local_frame) == 6
    assert abs(float(local_frame.loc["daily_demand_base", "spearman"]) - 0.472) < 0.01
    assert (
        abs(
            float(local_frame.loc["daily_demand_base", "contribution_to_variance"])
            - 0.218
        )
        < 0.01
    )
    assert (
        abs(float(local_frame.loc["festival_num_competitors", "spearman"]) - (-0.270))
        < 0.01
    )
    tornado_frame = tornado.to_dataframe()
    assert len(tornado_frame) == 6
    assert tornado_frame.iloc[0]["factor"] == "daily_demand_base"
    assert abs(float(tornado_frame.iloc[0]["swing"]) - 2_004.11) < 1.0
    assert tornado_frame["absolute_swing"].is_monotonic_decreasing
    assert sobol.n_evaluations == 2_048
    assert set(sobol.ranking("total_effect")[:2]) == {
        "festival_num_competitors",
        "daily_demand_base",
    }
    sobol_frame = sobol.to_dataframe().set_index("factor")
    assert (
        abs(float(sobol_frame.loc["festival_num_competitors", "total_effect"]) - 0.303)
        < 0.05
    )
    assert (
        abs(float(sobol_frame.loc["daily_demand_base", "total_effect"]) - 0.264) < 0.05
    )
    assert any("correlated" in warning.lower() for warning in sobol.warnings)
    assert any("row-wise" in warning.lower() for warning in sobol.warnings)
    assert abs(float(result["total_profit"].mean()) - 2_060.41) < 1.0


def test_coffee_cart_chapter_10_scenarios_and_sweep_invariants():
    namespace = runpy.run_path(str(CHECKPOINTS / "step-10-scenarios.py"))
    model = namespace["build_model"]()
    analysis = namespace["analyse_scenarios"](model)
    (
        comparison,
        summary,
        risk,
        targets,
        stoplight,
        weighted,
        dominance,
        sweep,
        sweep_summary,
        sweep_targets,
    ) = analysis
    expected_names = {
        "base",
        "second_cart",
        "festival_low_quote",
        "festival_premium_quote",
        "rainy_season",
    }
    assert set(comparison.scenario_names) == expected_names
    assert np.isclose(sum(comparison.normalized_weights.values()), 1.0)
    means = summary.set_index("scenario")["mean"]
    assert abs(float(means["base"]) - 2_060.41) < 1.0
    assert abs(float(means["second_cart"]) - (-411.13)) < 1.0
    assert abs(float(means["festival_low_quote"]) - 2_472.10) < 1.0
    assert abs(float(means["festival_premium_quote"]) - 1_328.48) < 1.0
    assert abs(float(means["rainy_season"]) - 1_964.09) < 1.0
    target_map = targets.set_index("scenario")["probability"]
    assert (
        target_map["festival_low_quote"]
        > target_map["base"]
        > target_map["second_cart"]
    )
    assert abs(float(target_map["festival_low_quote"]) - 0.7388) < 0.01
    assert abs(float(target_map["base"]) - 0.5325) < 0.01
    assert abs(float(target_map["second_cart"]) - 0.0261) < 0.01
    red = stoplight[stoplight["band"] == "Red"].set_index("scenario")["probability"]
    assert red["second_cart"] > red["base"] > red["festival_low_quote"]
    assert abs(float(red["second_cart"]) - 0.578) < 0.01
    stoplight_sums = stoplight.groupby("scenario")["probability"].sum()
    assert np.allclose(stoplight_sums.to_numpy(), 1.0)
    assert len(risk) == len(expected_names)
    assert int(weighted.iloc[0]["valid_count"]) == len(expected_names) * 4_096
    assert abs(float(weighted.iloc[0]["mean"]) - 1_579.06) < 1.0
    assert abs(float(weighted.iloc[0]["p05"]) - (-1_322.53)) < 1.0
    base_vs_second = dominance[
        (dominance["scenario_a"] == "base") & (dominance["scenario_b"] == "second_cart")
    ].iloc[0]
    assert bool(base_vs_second["first_order_a_dominates_b"]) is True
    base_vs_low = dominance[
        (dominance["scenario_a"] == "base")
        & (dominance["scenario_b"] == "festival_low_quote")
    ].iloc[0]
    assert bool(base_vs_low["first_order_a_dominates_b"]) is False
    assert bool(base_vs_low["first_order_b_dominates_a"]) is False

    assert len(sweep_summary) == 5
    sweep_means = sweep_summary.set_index("scenario")["mean"]
    sweep_probs = sweep_targets.set_index("scenario")["probability"]
    assert list(sweep_means.index) == [
        "festival_quote=3600",
        "festival_quote=3800",
        "festival_quote=4000",
        "festival_quote=4200",
        "festival_quote=4400",
    ]
    assert sweep_means.idxmax() == "festival_quote=3800"
    assert sweep_probs.idxmax() == "festival_quote=3800"
    assert abs(float(sweep_means.loc["festival_quote=3800"]) - 2_457.21) < 1.0
    assert abs(float(sweep_probs.loc["festival_quote=3800"]) - 0.722) < 0.02
    assert (
        sweep_means.loc["festival_quote=3800"] > sweep_means.loc["festival_quote=4400"]
    )
    assert len(sweep.scenario_names) == 5


def test_coffee_cart_dag_assets_are_current_and_screenshots_exist():
    script = REPO_ROOT / "scripts" / "generate_tutorial_dags.py"
    namespace = runpy.run_path(str(script))
    generated = namespace["generate_tutorial_dags"](
        checkpoints_dir=CHECKPOINTS,
        output_dir=DAG_ASSETS,
        formats=["svg", "mermaid", "unicode"],
        include_diff=True,
        check=True,
    )
    names = {path.name for path in generated}
    for slug in CHECKPOINT_SPECS:
        assert f"dag-{slug}.svg" in names
        assert f"dag-{slug}.mmd" in names
        assert f"dag-{slug}.txt" in names
    for slug in list(CHECKPOINT_SPECS)[1:]:
        assert f"dag-{slug}-diff.svg" in names
        assert f"dag-{slug}-diff.txt" in names

    screenshots = [
        *(f"workbench-model-step-0{step}.png" for step in range(1, 5)),
        "workbench-correlation-step-05.png",
        "workbench-convergence-step-06.png",
        "workbench-fitting-step-07.png",
        "workbench-risk-step-08.png",
        "workbench-sensitivity-step-09.png",
        "workbench-scenarios-step-10.png",
    ]
    for filename in screenshots:
        screenshot = DAG_ASSETS / filename
        assert screenshot.is_file(), screenshot
        data = screenshot.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert width >= 1280
        assert height >= 760
        assert len(data) > 20_000

    charts = [
        "chart-step-05-correlation-heatmap.png",
        "chart-step-06-convergence.png",
        "chart-step-07-pit.png",
        "chart-step-07-calibration.png",
        "chart-step-08-profit-histogram.png",
        "chart-step-09-tornado.png",
        "chart-step-10-scenario-cdf.png",
        "chart-step-10-sweep-cdf.png",
    ]
    for filename in charts:
        chart = DAG_ASSETS / filename
        assert chart.is_file(), chart
        data = chart.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        assert len(data) > 10_000
