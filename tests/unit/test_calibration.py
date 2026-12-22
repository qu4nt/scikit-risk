import json
import math

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure
from scipy import stats
from skrisk import (
    BacktestResult,
    CalibrationResult,
    ComparisonResult,
    InvalidParameterError,
    Model,
    backtest,
    calibration_table,
    compare_samples,
    compare_simulated_observed,
    compare_simulation_to_observed,
    compare_to_observed,
    crps_score,
    empirical_crps,
    pit_table,
    pit_values,
    probability_integral_transform,
    simulated_vs_observed,
)
from skrisk import backtesting as backtesting_module


def _normal_case(seed=42, nsim=5000, nobs=500):
    rng = np.random.default_rng(seed)
    simulated = rng.normal(0.0, 1.0, nsim)
    observed = rng.normal(0.0, 1.0, nobs)
    return simulated, observed


def test_well_calibrated_synthetic_passes_and_miscalibrated_fails():
    simulated, observed = _normal_case()
    result = compare_simulated_observed(
        simulated,
        observed,
        name="profit",
        quantiles=(0.05, 0.5, 0.95),
        calibration_levels=(0.05, 0.25, 0.5, 0.75, 0.95),
    )
    assert isinstance(result, ComparisonResult)
    assert isinstance(result, CalibrationResult)
    assert isinstance(result, BacktestResult)
    assert result.name == "profit"
    assert result.n_simulated == 5000
    assert result.n_observed == 500
    assert result.n_simulated_valid == 5000
    assert result.n_observed_valid == 500
    assert result.n_simulated_missing == 0
    assert result.n_observed_missing == 0
    assert result.simulated_kind == "continuous"
    assert result.observed_kind == "continuous"
    assert result.passed is True
    assert result.calibrated is True
    assert result.is_calibrated is True
    assert result.ok is True
    assert result.ks_statistic is not None and 0.0 <= result.ks_statistic <= 1.0
    assert result.ks_pvalue is not None and result.ks_pvalue > 0.05
    assert result.ks_passed is True
    assert result.anderson_darling_statistic is not None
    assert result.anderson_darling_pvalue is not None
    assert result.anderson_darling_pvalue > 0.05
    assert result.anderson_darling_passed is True
    assert result.pit_uniformity_ks_pvalue is not None
    assert result.pit_uniformity_ks_pvalue > 0.05
    assert result.pit_uniformity_passed is True
    assert result.pit_ks_pvalue == result.pit_uniformity_ks_pvalue
    assert result.pit_ks_passed == result.pit_uniformity_passed
    assert result.pit_chi_square_pvalue is not None
    assert result.pit_chi_square_pvalue > 0.05
    assert result.pit_chi_square_passed is True
    assert result.pit_chi_square_bins == 10
    assert result.pit_chi_square_dof == 9
    assert result.calibration_passed is True
    assert result.calibration_error == result.calibration_max_abs_deviation
    assert result.calibration_max_abs_deviation < 0.15
    assert result.calibration_mean_abs_deviation is not None
    assert result.calibration_rmse is not None
    assert result.crps is not None and result.crps >= 0.0
    assert result.mean_crps == result.crps
    assert result.log_score is not None
    assert result.mean_log_score == result.log_score
    assert result.log_score_method == "gaussian_kde"
    assert result.out_of_support_count == 0
    assert result.ties_present is False
    assert result.warnings == ()
    assert result.ad_statistic == result.anderson_darling_statistic
    assert result.ad_pvalue == result.anderson_darling_pvalue
    np.testing.assert_allclose(result.simulated, simulated)
    np.testing.assert_allclose(result.simulated_values, simulated)
    np.testing.assert_allclose(result.observed, observed)
    np.testing.assert_allclose(result.observed_values, observed)

    shifted = compare_simulated_observed(simulated, observed + 2.0, name="shifted")
    assert shifted.passed is False
    assert shifted.ks_pvalue < 0.01
    assert shifted.ks_passed is False
    assert shifted.anderson_darling_pvalue is not None
    assert shifted.anderson_darling_pvalue < 0.05
    assert shifted.anderson_darling_passed is False
    assert shifted.pit_uniformity_ks_pvalue < 0.01
    assert shifted.pit_uniformity_passed is False
    assert shifted.pit_chi_square_pvalue < 0.01
    assert shifted.pit_chi_square_passed is False
    assert shifted.calibration_passed is False
    assert shifted.calibration_max_abs_deviation > 0.3
    assert shifted.crps > result.crps
    assert shifted.log_score < result.log_score
    assert any("KS test rejects" in warning for warning in shifted.warnings)
    assert any(
        "Anderson-Darling test rejects" in warning for warning in shifted.warnings
    )
    assert any("Calibration curve" in warning for warning in shifted.warnings)

    scaled = compare_simulated_observed(simulated, observed * 3.0)
    assert scaled.passed is False
    assert scaled.ks_passed is False
    assert scaled.crps > result.crps

    # Determinism and JSON serializability.
    repeated = compare_simulated_observed(
        simulated,
        observed,
        name="profit",
        quantiles=(0.05, 0.5, 0.95),
        calibration_levels=(0.05, 0.25, 0.5, 0.75, 0.95),
    )
    assert repeated.to_dict() == result.to_dict()
    json.dumps(result.to_dict(), allow_nan=False)
    json.loads(result.to_json())
    assert result.to_manifest() == result.to_dict()


def test_summary_quantile_tables_and_crps_log_score_reference():
    simulated = np.array([0.0, 2.0])
    observed = np.array([1.0])
    result = compare_simulated_observed(
        simulated,
        observed,
        quantiles=(0.25, 0.5, 0.75),
        calibration_tolerance=2.0,
    )
    assert result.crps == pytest.approx(0.5)
    assert empirical_crps([0.0, 2.0], [1.0]) == pytest.approx(0.5)
    assert crps_score([0.0, 2.0], [1.0]) == pytest.approx(0.5)
    assert result.log_score is not None and math.isfinite(result.log_score)

    summary = result.summary_table()
    assert list(summary.index) == [
        "mean",
        "std",
        "min",
        "max",
        "median",
        "p25",
        "p50",
        "p75",
    ]
    assert summary.loc["mean", "simulated"] == pytest.approx(1.0)
    assert summary.loc["mean", "observed"] == pytest.approx(1.0)
    assert summary.loc["mean", "difference"] == pytest.approx(0.0)
    assert summary.loc["std", "simulated"] == pytest.approx(math.sqrt(2.0))
    assert pd.isna(summary.loc["std", "observed"])
    assert summary.loc["min", "simulated"] == pytest.approx(0.0)
    assert summary.loc["max", "simulated"] == pytest.approx(2.0)
    assert summary.loc["p25", "simulated"] == pytest.approx(0.5)
    assert summary.loc["p75", "observed"] == pytest.approx(1.0)
    assert summary.loc["p25", "metric_type"] == "quantile"
    assert summary.loc["mean", "metric_type"] == "summary"
    assert summary.loc["max", "observed"] == pytest.approx(1.0)
    assert summary.loc["max", "difference"] == pytest.approx(-1.0)
    assert summary.loc["max", "relative_difference"] == pytest.approx(-0.5)
    assert result.summary().equals(summary)
    assert result.summary_comparison().equals(summary)

    quantiles = result.quantile_table()
    assert list(quantiles.index) == ["p25", "p50", "p75"]
    assert quantiles.loc["p50", "simulated"] == pytest.approx(1.0)
    assert quantiles.loc["p50", "observed"] == pytest.approx(1.0)
    assert quantiles.loc["p50", "difference"] == pytest.approx(0.0)
    custom = result.quantile_table(quantiles=(0.1, 0.9))
    assert list(custom.index) == ["p10", "p90"]
    assert custom.loc["p10", "simulated"] == pytest.approx(0.2)
    assert custom.loc["p90", "observed"] == pytest.approx(1.0)
    assert result.quantile_comparison(quantiles=(0.1, 0.9)).equals(custom)

    # Higher CRPS and lower log score for distant observations.
    closer = compare_simulated_observed(
        [0.0, 2.0, 1.0], [1.0], calibration_tolerance=2.0
    )
    farther = compare_simulated_observed(
        [0.0, 2.0, 1.0], [5.0], calibration_tolerance=2.0
    )
    assert farther.crps > closer.crps
    assert farther.log_score < closer.log_score


def test_pit_values_tables_and_out_of_support_diagnostics():
    simulated = np.array([0.0, 1.0, 2.0, 3.0])
    observed = np.array([0.5, 2.0])
    pit = probability_integral_transform(simulated, observed)
    np.testing.assert_allclose(pit, [0.3, 0.6])
    np.testing.assert_allclose(pit_values(simulated, observed), pit)
    result = compare_simulated_observed(simulated, observed, n_bins=5)
    np.testing.assert_allclose(result.pit_values, pit)
    assert result.diagnostics["pit"]["mean"] == pytest.approx(np.mean(pit))
    assert result.diagnostics["pit"]["min"] == pytest.approx(0.3)
    assert result.diagnostics["pit"]["max"] == pytest.approx(0.6)

    table = result.pit_table()
    assert len(table) == 5
    assert list(table.columns) == [
        "bin",
        "lower",
        "upper",
        "count",
        "proportion",
        "expected_count",
        "expected_proportion",
        "difference",
    ]
    assert table["count"].sum() == 2
    assert table["proportion"].sum() == pytest.approx(1.0)
    np.testing.assert_allclose(table["lower"], np.linspace(0, 0.8, 5))
    np.testing.assert_allclose(table["upper"], np.linspace(0.2, 1.0, 5))
    assert len(result.pit_table(n_bins=10)) == 10
    direct_pit = pit_table(pit, n_bins=4)
    assert direct_pit["count"].sum() == 2
    assert pit_table(simulated, observed, n_bins=4)["count"].sum() == 2

    calibration = result.calibration_table(levels=(0.25, 0.5, 0.75))
    assert list(calibration.index) == [0, 1, 2]
    assert calibration.loc[0, "nominal"] == pytest.approx(0.25)
    assert calibration.loc[0, "empirical"] == pytest.approx(0.0)
    assert calibration.loc[0, "difference"] == pytest.approx(-0.25)
    assert calibration.loc[1, "empirical"] == pytest.approx(0.5)
    assert calibration.loc[1, "difference"] == pytest.approx(0.0)
    assert calibration.loc[2, "empirical"] == pytest.approx(1.0)
    assert calibration.loc[2, "difference"] == pytest.approx(0.25)
    assert calibration.loc[2, "count_le"] == 2
    assert int(calibration.loc[2, "n_observed"]) == 2
    direct_cal = calibration_table(pit, levels=(0.25, 0.5, 0.75))
    pd.testing.assert_frame_equal(direct_cal, calibration)
    direct_cal2 = calibration_table(simulated, observed, levels=(0.25, 0.5, 0.75))
    pd.testing.assert_frame_equal(direct_cal2, calibration)

    outside = compare_simulated_observed(
        simulated,
        [-5.0, 10.0],
        calibration_tolerance=2.0,
    )
    assert outside.out_of_support_count == 2
    assert any(
        "outside the simulated sample support" in warning
        for warning in outside.warnings
    )
    np.testing.assert_allclose(outside.pit_values, [0.1, 0.9])

    with pytest.raises(InvalidParameterError, match="pit values"):
        pit_table([0.1, 1.2])
    with pytest.raises(InvalidParameterError, match="non-empty"):
        pit_table([])
    with pytest.raises(InvalidParameterError, match="pit values"):
        calibration_table([-0.1])
    with pytest.raises(InvalidParameterError, match="calibration_levels"):
        calibration_table([0.2], levels=[])


def test_serialization_dataframe_and_headless_calibration_plots(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    simulated, observed = _normal_case(seed=7, nsim=2000, nobs=200)
    result = compare_simulated_observed(simulated, observed, name="revenue")

    payload = result.to_dict()
    assert payload["name"] == "revenue"
    assert payload["passed"] is True
    assert "summary" in payload
    assert "quantile_comparison" in payload
    assert payload["ks"]["passed"] is True
    assert payload["anderson_darling"]["passed"] is True
    assert payload["pit"]["uniformity_ks"]["passed"] is True
    assert payload["calibration"]["passed"] is True
    assert payload["scores"]["crps"] == result.crps
    assert payload["metadata"] == {}
    assert result.diagnostics["calibration"]["max_abs_deviation"] == (
        result.calibration_max_abs_deviation
    )
    json.dumps(payload, allow_nan=False)
    json.loads(result.to_json())
    assert len(result.to_records()) == 10
    assert result.to_dataframe().equals(result.summary_table())
    assert result.to_df().equals(result.summary_table())
    assert result.to_frame().equals(result.summary_table())
    assert result.dataframe.equals(result.summary_table())
    assert result.table.equals(result.summary_table())
    assert result.to_dataframe(table="quantiles").equals(result.quantile_table())
    assert result.to_dataframe(table="pit").equals(result.pit_table())
    assert result.to_dataframe(table="calibration").equals(result.calibration_table())
    with pytest.raises(InvalidParameterError, match="Unknown comparison table"):
        result.to_dataframe(table="unknown")
    assert result.loc["mean", "metric_type"] == "summary"
    assert "ComparisonResult" in repr(result)

    pit_figure = result.plot_pit()
    assert isinstance(pit_figure, Figure)
    assert len(pit_figure.axes) == 1
    assert len(pit_figure.axes[0].patches) == result.n_bins
    assert "PIT histogram" in pit_figure.axes[0].get_title()
    calibration_figure = result.plot_calibration()
    assert isinstance(calibration_figure, Figure)
    assert len(calibration_figure.axes[0].lines) == 2
    assert "Calibration curve" in calibration_figure.axes[0].get_title()
    cdf_figure = result.plot_cdf_comparison()
    assert isinstance(cdf_figure, Figure)
    assert len(cdf_figure.axes[0].lines) == 2
    assert "CDF comparison" in cdf_figure.axes[0].get_title()
    assert list(cwd.iterdir()) == []
    assert plt.get_fignums() == []

    save_path = tmp_path / "calibration" / "pit.png"
    closed = result.plot_pit(save_path=save_path, close=True)
    assert save_path.is_file()
    assert closed.axes == []
    assert list(cwd.iterdir()) == []
    alias_path = tmp_path / "calibration_alias.png"
    result.plot_calibration(output_path=alias_path)
    assert alias_path.is_file()
    with pytest.raises(InvalidParameterError, match="n_bins"):
        result.plot_pit(bins=1)
    with pytest.raises(InvalidParameterError, match="Unknown comparison table"):
        result.to_dataframe(table="bad")


def test_edge_cases_pandas_nonfinite_small_ties_discrete_and_validation():
    simulated, observed = _normal_case(seed=12, nsim=1000, nobs=100)

    series_result = compare_simulated_observed(
        pd.Series(simulated, name="sim"),
        pd.DataFrame({"observed": observed}),
    )
    array_result = compare_simulated_observed(simulated, observed)
    assert series_result.to_dict()["summary"] == array_result.to_dict()["summary"]
    assert series_result.ks_statistic == array_result.ks_statistic
    with pytest.raises(InvalidParameterError, match="one column"):
        compare_simulated_observed(
            pd.DataFrame({"a": simulated, "b": simulated}),
            observed,
        )

    with pytest.raises(InvalidParameterError, match="one-dimensional"):
        compare_simulated_observed(np.ones((4, 2)), observed)
    with pytest.raises(InvalidParameterError, match="at least one"):
        compare_simulated_observed([], observed)
    with pytest.raises(InvalidParameterError, match="at least one"):
        compare_simulated_observed(simulated, [])
    with pytest.raises(InvalidParameterError, match="numeric or boolean"):
        compare_simulated_observed(simulated, ["a", "b", "c"])
    with pytest.raises(InvalidParameterError, match="no finite"):
        compare_simulated_observed([math.nan, math.inf], [1.0, 2.0])
    with pytest.raises(InvalidParameterError, match="must be a mapping"):
        compare_simulated_observed(simulated, observed, metadata=[])  # type: ignore[arg-type]

    missing = compare_simulated_observed(
        [0.0, 1.0, math.nan, 2.0, 3.0],
        [0.5, math.inf, 1.5],
        calibration_tolerance=2.0,
    )
    assert missing.n_simulated == 5
    assert missing.n_simulated_valid == 4
    assert missing.n_simulated_missing == 1
    assert missing.n_observed == 3
    assert missing.n_observed_valid == 2
    assert missing.n_observed_missing == 1
    assert any("non-finite simulated" in warning for warning in missing.warnings)
    assert any("non-finite observed" in warning for warning in missing.warnings)

    small = compare_simulated_observed(
        np.arange(5, dtype=float),
        np.arange(5, dtype=float),
        calibration_tolerance=2.0,
    )
    assert any("Small sample" in warning for warning in small.warnings)
    assert any("PIT chi-square test skipped" in warning for warning in small.warnings)
    assert small.pit_chi_square_pvalue is None

    # Discrete same-distribution samples use a discrete goodness-of-fit check.
    rng = np.random.default_rng(123)
    sim_binom = rng.binomial(5, 0.4, 1000)
    obs_binom = rng.binomial(5, 0.4, 200)
    discrete = compare_simulated_observed(sim_binom, obs_binom)
    assert discrete.passed is True
    assert discrete.discrete_chi_square_passed is True
    assert discrete.discrete_chi_square_pvalue > 0.05
    assert discrete.discrete_chi_square_bins >= 2
    assert discrete.discrete_chi_square_dof == discrete.discrete_chi_square_bins - 1
    assert discrete.log_score is None
    assert discrete.log_score_method is None
    assert discrete.ties_present is True
    assert any("Discrete observations" in warning for warning in discrete.warnings)
    assert any("Log score unavailable" in warning for warning in discrete.warnings)
    assert discrete.diagnostics["discrete_chi_square"]["passed"] is True

    miscalibrated_discrete = compare_simulated_observed(
        sim_binom,
        rng.binomial(5, 0.85, 200),
    )
    assert miscalibrated_discrete.passed is False
    assert miscalibrated_discrete.discrete_chi_square_passed is False
    assert any(
        "Discrete goodness-of-fit chi-square test rejects" in warning
        for warning in miscalibrated_discrete.warnings
    )

    sim_bool = rng.random(1000) < 0.5
    obs_bool = rng.random(200) < 0.5
    boolean = compare_simulated_observed(sim_bool, obs_bool)
    assert boolean.passed is True
    assert boolean.log_score is None
    assert any("Boolean observations" in warning for warning in boolean.warnings)

    constant = compare_simulated_observed(
        [1.0, 1.0, 1.0, 1.0],
        [1.0, 1.0],
        calibration_tolerance=2.0,
    )
    assert any(
        "Simulated sample is constant" in warning for warning in constant.warnings
    )
    assert any(
        "Anderson-Darling test unavailable" in warning for warning in constant.warnings
    )
    assert constant.log_score is None

    support_mismatch = compare_simulated_observed([0, 1], [2, 3])
    assert support_mismatch.passed is False
    assert support_mismatch.discrete_chi_square_pvalue == 0.0
    assert support_mismatch.discrete_chi_square_passed is False

    for kwargs in (
        {"alpha": 0.0},
        {"alpha": 1.0},
        {"alpha": math.nan},
        {"alpha": True},
        {"n_bins": 1},
        {"n_bins": True},
        {"calibration_levels": []},
        {"calibration_levels": [0.0]},
        {"calibration_levels": [1.0]},
        {"calibration_levels": "bad"},
        {"calibration_tolerance": -0.1},
        {"calibration_tolerance": math.inf},
        {"quantiles": [-0.1]},
    ):
        with pytest.raises(InvalidParameterError):
            compare_simulated_observed(simulated, observed, **kwargs)


def test_simulation_result_methods_aliases_and_backtesting_module():
    model = Model(seed=5, nsim=2000)
    model.add_distribution("x", "normal", {})
    model.add_output_formula("y", "x")
    result = model.run()
    observed = np.random.default_rng(5).normal(size=200)
    comparison = result.compare_observed("y", observed)
    assert isinstance(comparison, ComparisonResult)
    assert comparison.name == "y"
    assert np.allclose(comparison.simulated, result["y"])
    assert result.compare_to_observed("y", observed).ks_pvalue == comparison.ks_pvalue
    assert result.backtest("y", observed).ks_pvalue == comparison.ks_pvalue
    assert result.calibration("y", observed).ks_pvalue == comparison.ks_pvalue
    assert result.validate_observed("y", observed).ks_pvalue == comparison.ks_pvalue
    with pytest.raises(KeyError, match="Unknown node"):
        result.compare_observed("missing", observed)

    assert compare_samples is compare_simulated_observed
    assert compare_to_observed is compare_simulated_observed
    assert compare_simulation_to_observed is compare_simulated_observed
    assert simulated_vs_observed is compare_simulated_observed
    assert backtest is compare_simulated_observed
    assert backtesting_module.ComparisonResult is ComparisonResult
    assert backtesting_module.compare_simulated_observed is compare_simulated_observed


def test_real_data_old_faithful_comparison_smoke():
    # Old Faithful geyser waiting times (minutes); a classic real dataset
    # (Azzalini & Bowman, 1990; R datasets::faithful).
    observed = np.array(
        [
            79,
            54,
            74,
            62,
            85,
            55,
            71,
            64,
            77,
            68,
            79,
            60,
            75,
            66,
            77,
            70,
            83,
            58,
            76,
            67,
        ],
        dtype=float,
    )
    fitted = stats.norm.fit(observed)
    simulated = np.random.default_rng(2026).normal(
        loc=fitted[0], scale=fitted[1], size=4000
    )
    result = compare_simulated_observed(
        simulated,
        observed,
        name="waiting_minutes",
        quantiles=(0.1, 0.5, 0.9),
    )
    assert result.n_observed == 20
    summary = result.summary_table()
    assert summary.loc["mean", "observed"] == pytest.approx(float(np.mean(observed)))
    assert summary.loc["median", "observed"] == pytest.approx(
        float(np.median(observed))
    )
    assert summary.loc["p10", "observed"] == pytest.approx(
        float(np.quantile(observed, 0.1))
    )
    assert summary.loc["p90", "observed"] == pytest.approx(
        float(np.quantile(observed, 0.9))
    )
    assert result.crps is not None and result.crps >= 0.0
    assert result.log_score is not None
    json.dumps(result.to_dict(), allow_nan=False)
    repeated = compare_simulated_observed(
        simulated,
        observed,
        name="waiting_minutes",
        quantiles=(0.1, 0.5, 0.9),
    )
    assert repeated.to_dict() == result.to_dict()
    assert "Calibration curve" in result.plot_calibration().axes[0].get_title()
