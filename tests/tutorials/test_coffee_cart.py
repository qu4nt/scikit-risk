import csv
import hashlib
import importlib.util
import json
import runpy
import subprocess
import sys
import zipfile

import numpy as np
from pypdf import PdfReader
from skrisk import (
    compare_simulated_observed,
    dumps_model,
    extract_reproducibility_package,
    load_model,
    replay_manifest,
    validate_model_file,
    verify_reproducibility_package,
)
from skrisk.exceptions import SimulationCancelled
from skrisk.reporting import (
    REPORT_BUNDLE_KIND,
    REPORT_BUNDLE_VERSION,
    load_report_bundle,
)
from skrisk.services import list_model_templates, validate_model_object
from support import (
    CHECKPOINTS,
    DATA,
    MODEL_HASH,
    REPO_ROOT,
    TUTORIAL_ROOT,
)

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
    "step-11-yaml-cli": {
        "nodes": 31,
        "model_hash": "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7",
    },
}

SCRIPT_OUTPUT_TOKENS = {
    "step-01-baseline": (
        "Monthly revenue: 8,190.00",
        "Monthly variable cost: 2,574.00",
        "Monthly profit: 2,016.00",
    ),
    "step-02-distributions": (
        "Expected monthly profit: 1,434.90",
        "Median monthly profit: 1,416.75",
        "Probability of profit: 94.8%",
        "Expected cups sold: 1,474.9",
        "Expected rainy days: 5.62",
    ),
    "step-03-capacity": (
        "Expected monthly profit: 1,280.94",
        "Median monthly profit: 1,407.82",
        "Probability of profit: 94.8%",
        "Expected served cups: 1,429.8",
        "Expected lost sales: 45.2 cups",
        "Expected spoilage: 131.0 cups",
    ),
    "step-04-festival": (
        "Expected monthly cart profit: 1,280.94",
        "Festival win probability: 61.1%",
        "Expected festival contribution: 917.15",
        "Expected total profit: 2,198.09",
        "P(total profit > 0): 95.1%",
    ),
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
    "step-11-yaml-cli": (
        "Model hash:",
        "Model YAML roundtrip: True",
        "CLI validate: exit=0 status=ok",
        "CLI invalid model: exit=1",
        "CLI usage error: exit=2",
        "XLSX load:",
        "Parquet export:",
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
        schema_report = validate_model_file(yaml_path)
        assert python_report.is_valid, [str(issue) for issue in python_report.errors]
        assert python_report.warnings == []
        assert yaml_report.is_valid, [str(issue) for issue in yaml_report.errors]
        assert yaml_report.warnings == []
        assert schema_report.is_valid, [str(issue) for issue in schema_report.errors]
        assert schema_report.warnings == []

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
        if slug == "step-11-yaml-cli":
            if importlib.util.find_spec("openpyxl") is None:
                assert "XLSX load: skipped (install 'uv sync --extra excel'" in (
                    completed.stdout
                )
            else:
                assert "XLSX load: 626 rows" in completed.stdout
            if importlib.util.find_spec("pyarrow") is None:
                assert "Parquet export: skipped (install 'uv sync --extra parquet'" in (
                    completed.stdout
                )
            else:
                assert "Parquet export: 4 files" in completed.stdout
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


def test_coffee_cart_final_reference_model_and_template_gallery():
    namespace = runpy.run_path(str(TUTORIAL_ROOT / "reference_model.py"))
    model = namespace["build_model"]()
    gallery_yaml = REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"
    checkpoint_yaml = CHECKPOINTS / "step-11-yaml-cli.yaml"
    expected_hash = MODEL_HASH
    assert model.model_hash == expected_hash
    gallery_model = load_model(gallery_yaml)
    checkpoint_model = load_model(checkpoint_yaml)
    assert gallery_model.model_hash == expected_hash
    assert checkpoint_model.model_hash == expected_hash
    assert gallery_yaml.read_text(encoding="utf-8") == dumps_model(model)
    assert checkpoint_yaml.read_text(encoding="utf-8") == dumps_model(model)
    python_result = model.run()
    gallery_result = gallery_model.run()
    checkpoint_result = checkpoint_model.run()
    assert python_result.result_checksum == gallery_result.result_checksum
    assert python_result.result_checksum == checkpoint_result.result_checksum
    assert abs(float(python_result["total_profit"].mean()) - 2_060.41) < 1.0
    assert abs(float((python_result["total_profit"] > 0).mean()) - 0.933) < 0.01

    templates = {template.key: template for template in list_model_templates()}
    assert "riverbend_coffee" in templates
    template = templates["riverbend_coffee"]
    assert template.source == "examples/models/riverbend_coffee.yaml"
    assert template.category == "Flagship tutorial"
    assert template.node_count == 31
    assert set(template.outputs) == {
        "lost_sales_cups",
        "spoilage_cups",
        "is_profitable",
        "monthly_profit",
        "total_profit",
    }


def test_coffee_cart_chapter_12_visualization_checkpoint(tmp_path):
    completed = subprocess.run(
        [sys.executable, str(CHECKPOINTS / "step-12-visualization.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    for token in (
        "Chart kinds: histogram, density, cdf, exceedance, box, violin, pie, bar, scatter, tornado",
        "Chart files: 10 rendered + 1 chart spec",
        "Chart spec node: total_profit",
        "CSV export: metadata.json, risk_metrics.csv, samples.csv, summary.csv",
        "Dashboard export: dashboard-cdf-total_profit.png",
    ):
        assert token in completed.stdout, token
    assert "Parquet export: 4 files" in completed.stdout or (
        "Parquet export: skipped" in completed.stdout
    )
    assert list(tmp_path.iterdir()) == []


def test_coffee_cart_chapter_13_reporting_checkpoint(tmp_path):
    completed = subprocess.run(
        [sys.executable, str(CHECKPOINTS / "step-13-reporting.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    for token in (
        "Bundle kind: skrisk.report-bundle version=1",
        "Bundle sections: 17 scenario_records=5 bibliography_entries=12",
        "Model DAG: enabled=True node_count=31 edge_count=35",
        "Brand: Riverbend Coffee logo_width 20%",
        "Logo aspect-ratio CSS guard: True",
        "Executable mode guard: True",
        "Missing Quarto guidance: True",
        "Committed report checksums verified: True",
    ):
        assert token in completed.stdout, token
    assert "Quarto render:" in completed.stdout
    assert list(tmp_path.iterdir()) == []


def test_coffee_cart_chapter_14_reproducibility_checkpoint(tmp_path):
    completed = subprocess.run(
        [sys.executable, str(CHECKPOINTS / "step-14-reproducibility.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    for token in (
        "Manifest: version=1 kind=skrisk.run-manifest seed=42 nsim=4096 sampling=latin_hypercube",
        "Replay strict environment: verified=True checksum_matches=True",
        "Tampered manifest rejected:",
        "Package: format=zip members=31 valid=True",
        "Package extraction replay: verified=True model_hash_matches=True",
        "Package deterministic export: True",
        "Package citations: CITATION.cff, CITATION.bib, citations.json",
        "Committed package: members=64 valid=True",
    ):
        assert token in completed.stdout, token
    assert list(tmp_path.iterdir()) == []


def test_coffee_cart_committed_report_and_reproducibility_artifacts(tmp_path):
    metadata = json.loads(
        (TUTORIAL_ROOT / "reference-metadata.json").read_text(encoding="utf-8")
    )
    assert metadata["kind"] == "skrisk.tutorial-artifacts"
    assert metadata["format_version"] == 1
    assert metadata["slug"] == "coffee-cart"
    model_hash = MODEL_HASH
    result_checksum = metadata["model"]["result_checksum"]
    assert isinstance(result_checksum, str) and len(result_checksum) == 64
    int(result_checksum, 16)
    assert metadata["model"]["model_hash"] == model_hash
    assert metadata["reproducibility"]["model_hash"] == model_hash
    assert metadata["reproducibility"]["result_checksum"] == result_checksum
    expected_outputs = metadata["model"]["expected_outputs"]
    assert expected_outputs["nodes"] == 31
    assert expected_outputs["edges"] == 35
    assert abs(expected_outputs["total_profit_mean"] - 2_060.41) < 0.1
    assert abs(expected_outputs["probability_of_profit"] - 0.9333) < 0.005

    for asset, digest in metadata["visualization"]["charts"].items():
        path = REPO_ROOT / asset
        assert path.is_file(), asset
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    for asset, digest in metadata["visualization"]["exports"].items():
        path = REPO_ROOT / asset
        assert path.is_file(), asset
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    reports_dir = TUTORIAL_ROOT / "reports"
    for asset, digest in metadata["report"]["artifacts"].items():
        path = reports_dir / asset
        assert path.is_file(), asset
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
    preview = REPO_ROOT / metadata["report"]["preview"]["path"]
    assert preview.is_file()
    assert (
        metadata["report"]["preview"]["sha256"]
        == hashlib.sha256(preview.read_bytes()).hexdigest()
    )

    contract = load_report_bundle(reports_dir / "report.json")
    assert contract.kind == REPORT_BUNDLE_KIND
    assert contract.format_version == REPORT_BUNDLE_VERSION
    data = contract.to_dict()
    assert data["model"]["hash"] == model_hash
    assert data["run"]["result_checksum"] == result_checksum
    assert data["run"]["seed"] == 42
    assert data["run"]["nsim"] == 4_096
    assert len(data["layout"]["sections"]) == 17
    assert data["layout"]["audience"] == "consulting"
    assert len(data["tables"]["scenarios"]) == 5
    assert len(data["metadata"]["citations"]) == 12
    assert data["model_dag"]["enabled"] is True
    assert data["model_dag"]["node_count"] == 31
    assert data["model_dag"]["edge_count"] == 35
    assert data["branding"]["name"] == "Riverbend Coffee"
    assert data["branding"]["logo_width"] == "20%"
    assert data["branding"]["colors"]["primary"] == "#6f4e37"
    manifest_bytes = (reports_dir / "manifest.json").read_bytes()
    assert (
        hashlib.sha256(manifest_bytes).hexdigest()
        == data["provenance"]["manifest_sha256"]
    )
    assert (reports_dir / "source" / "model.yaml").read_bytes() == (
        REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"
    ).read_bytes()
    assert (reports_dir / "source" / "riverbend-brand.yml").read_bytes() == (
        TUTORIAL_ROOT / "branding" / "riverbend-brand.yml"
    ).read_bytes()

    html_text = (reports_dir / "report.html").read_text(encoding="utf-8")
    for token in (
        "Riverbend Coffee: second cart and festival contract",
        "Executive summary",
        "Model structure",
        "Scenario comparison",
        "Tutorial reference",
        result_checksum,
    ):
        assert token in html_text, token
    pdf = PdfReader(str(reports_dir / "report.pdf"))
    assert len(pdf.pages) >= 10
    pdf_text = "\n".join((page.extract_text() or "") for page in pdf.pages)
    for token in ("Model structure", "Executive summary", "References"):
        assert token in pdf_text, token
    with zipfile.ZipFile(reports_dir / "report.docx") as docx:
        assert "word/document.xml" in docx.namelist()
        assert any(name.startswith("word/media/") for name in docx.namelist())
    references = (reports_dir / "references.bib").read_text(encoding="utf-8")
    assert "@book{albright2010" in references
    assert "@software{scikitrisk2026" in references

    archive = REPO_ROOT / metadata["reproducibility"]["archive"]
    assert archive.is_file()
    assert (
        hashlib.sha256(archive.read_bytes()).hexdigest()
        == (metadata["reproducibility"]["archive_sha256"])
    )
    verification = verify_reproducibility_package(archive)
    assert verification["valid"] is True
    assert verification["errors"] == []
    extracted = extract_reproducibility_package(archive, tmp_path / "extracted")
    packaged_manifest = json.loads(
        (extracted / "manifest" / "run-manifest.json").read_text(encoding="utf-8")
    )
    assert packaged_manifest["model_hash"] == model_hash
    assert packaged_manifest["result_checksum"] == result_checksum
    packaged_model = load_model(extracted / "model" / "model.yaml")
    local_result = packaged_model.run(
        seed=packaged_manifest["seed"],
        nsim=packaged_manifest["nsim"],
        sampling=packaged_manifest["sampling_method"],
    )
    # The committed manifest records the Linux reference checksum. Compare
    # replay against a same-platform rerun instead of assuming cross-platform
    # bitwise identity.
    replay = replay_manifest(
        extracted / "manifest" / "run-manifest.json",
        strict_environment=False,
        verify=False,
    )
    assert replay.result_checksum == local_result.result_checksum
    for relative in (
        "README.md",
        "package-manifest.json",
        "checksums.sha256",
        "CITATION.cff",
        "CITATION.bib",
        "citations.json",
        "model/model.yaml",
        "manifest/run-manifest.json",
        "environment/environment.json",
        "environment/requirements.txt",
        "environment/uv.lock",
        "results/summary.csv",
        "results/risk_metrics.csv",
        "results/samples.csv",
        "results/metadata.json",
        "report/report.html",
        "report/report.pdf",
        "report/report.docx",
        "report/report.json",
        "report/model_dag.svg",
        "report/model_dag.png",
        "report/quarto-source/report.qmd",
    ):
        assert (extracted / relative).is_file(), relative
    readme = (extracted / "README.md").read_text(encoding="utf-8")
    assert result_checksum in readme
    assert (
        "uv run skrisk replay manifest/run-manifest.json --strict-environment" in readme
    )


def test_coffee_cart_artifact_generator_check_passes():
    completed = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "generate_tutorial_artifacts.py"),
            "--check",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Verified tutorial artifacts" in completed.stdout
    assert "Model hash: 1aa852e4" in completed.stdout
