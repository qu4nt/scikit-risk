import json
import math

import numpy as np
import pytest
from scipy import stats
from skrisk import (
    InvalidParameterError,
    Model,
    SimulationResult,
    SummaryResult,
)


def _normal_model(seed=42, nsim=5000):
    model = Model(seed=seed, nsim=nsim)
    model.add_distribution("x", "normal", {"loc": 10.0, "scale": 2.0})
    model.add_output_formula("y", "2 * x + 1")
    return model


def test_summary_analytic_normal_estimates_and_intervals():
    result = _normal_model(seed=42, nsim=5000).run()
    summary = result.summary()

    assert isinstance(summary, SummaryResult)
    assert summary.nodes == ("y",)
    assert "x" not in summary
    node = summary["y"]
    expected_mean = 21.0
    expected_std = 4.0
    assert node.mean == pytest.approx(expected_mean, abs=0.25)
    assert node.std == pytest.approx(expected_std, abs=0.2)
    assert node.mean_ci_lower < expected_mean < node.mean_ci_upper
    assert node.mean_std_error > 0.0
    assert node.std_error == node.mean_std_error
    assert node.ci_lower == node.mean_ci_lower
    assert node.ci_upper == node.mean_ci_upper
    assert node.converged is True
    assert node.effective_sample_size > 0
    assert node.effective_sample_size <= node.valid_count
    assert node.ess == node.effective_sample_size
    assert node.kind == "continuous"
    assert node.node_type == "output"
    assert node.count == node.valid_count == 5000
    assert node.missing_count == 0
    assert node.min <= node.median <= node.max
    assert node.percentiles["p05"] < node.median < node.percentiles["p95"]
    assert isinstance(node.skewness, float)
    assert isinstance(node.kurtosis, float)

    p50 = node.quantile_uncertainty["p50"]
    assert p50.estimate == pytest.approx(node.median)
    assert p50.std_error > 0
    assert p50.ci_lower < p50.estimate < p50.ci_upper
    assert node.median_std_error == p50.std_error
    assert node.median_ci_lower == p50.ci_lower
    assert node.median_ci_upper == p50.ci_upper
    assert node.quantile_std_error["p95"] == pytest.approx(
        node.quantile_uncertainty["p95"].std_error
    )
    assert summary.diagnostics["y"].converged is True
    assert summary.convergence["y"].converged is True


def test_summary_confidence_interval_coverage_on_analytic_models():
    normal = stats.norm(loc=10.0, scale=2.0)
    lognormal = stats.lognorm(s=0.4, scale=math.exp(0.5))
    cases = [
        (
            "normal",
            {"loc": 10.0, "scale": 2.0},
            normal.mean(),
            {
                "p05": normal.ppf(0.05),
                "p50": normal.ppf(0.50),
                "p95": normal.ppf(0.95),
            },
        ),
        (
            "lognormal",
            {"mean": 0.5, "sigma": 0.4},
            lognormal.mean(),
            {
                "p05": lognormal.ppf(0.05),
                "p50": lognormal.ppf(0.50),
                "p95": lognormal.ppf(0.95),
            },
        ),
    ]
    total = 25
    for distribution, parameters, true_mean, true_quantiles in cases:
        mean_covered = 0
        quantile_covered = {label: 0 for label in true_quantiles}
        for seed in range(total):
            model = Model(seed=seed, nsim=2000)
            model.add_distribution("x", distribution, parameters)
            model.add_output("out", lambda x: x, ("x",))
            node = model.run().summary()["out"]
            if node.ci_lower <= true_mean <= node.ci_upper:
                mean_covered += 1
            for label, true_value in true_quantiles.items():
                uncertainty = node.quantile_uncertainty[label]
                if uncertainty.ci_lower <= true_value <= uncertainty.ci_upper:
                    quantile_covered[label] += 1
        assert mean_covered / total >= 0.80
        assert all(count / total >= 0.75 for count in quantile_covered.values())


def test_summary_is_deterministic_and_serializable():
    result = _normal_model(seed=7, nsim=3000).run()
    first = result.summary(
        nodes=["x", "y"],
        percentiles=(0.1, 0.5, 0.9),
        confidence_level=0.95,
    )
    second = result.summary(
        nodes=["x", "y"],
        percentiles=(0.1, 0.5, 0.9),
        confidence_level=0.95,
    )
    assert first.to_dict() == second.to_dict()
    assert first.to_json() == second.to_json()
    payload = first.to_dict()
    json.dumps(payload, allow_nan=False)
    assert json.loads(first.to_json()) == payload
    assert payload["x"]["mean"] == pytest.approx(float(result["x"].mean()))
    assert payload["x"]["valid_count"] == 3000
    assert payload["x"]["percentiles"]["p90"] == pytest.approx(
        float(np.quantile(result["x"], 0.90))
    )
    assert len(payload["x"]["convergence"]["running_mean"]) == 3000
    assert (
        len(payload["x"]["convergence"]["batch_means"])
        == (payload["x"]["convergence"]["n_batches"])
    )
    json.dumps(first.to_dict(orient="records"), allow_nan=False)

    frame = first.to_dataframe()
    assert list(frame.index) == ["x", "y"]
    assert frame.loc["x", "mean"] == pytest.approx(float(result["x"].mean()))
    assert frame.loc["y", "mean"] == pytest.approx(float(result["y"].mean()))
    assert "p10" in frame.columns
    assert "p90" in frame.columns
    assert "mean_std_error" in frame.columns
    assert "std_error" in frame.columns
    assert "ci_lower" in frame.columns
    assert "ci_upper" in frame.columns
    assert "ess" in frame.columns
    assert "converged" in frame.columns
    assert "p50_std_error" in frame.columns
    assert "median_std_error" in frame.columns
    json.loads(frame.to_json(orient="records"))
    assert first.loc["x", "mean"] == frame.loc["x", "mean"]
    assert first.to_df().equals(frame)
    assert first.to_frame().equals(frame)
    assert first.dataframe.equals(frame)
    assert first.table.equals(frame)
    assert first.get("x") is first["x"]
    assert first["x"].get("mean") == first["x"]["mean"]
    assert "mean" in first["x"]
    assert list(first.keys()) == ["x", "y"]
    assert len(first) == 2


def test_bootstrap_uncertainty_is_deterministic_and_reports_quantiles():
    result = _normal_model(seed=11, nsim=1200).run()
    first = result.summary(
        nodes="x",
        method="bootstrap",
        n_bootstrap=80,
        seed=123,
    )
    second = result.summary(
        nodes="x",
        method="bootstrap",
        n_bootstrap=80,
        seed=123,
    )
    different_seed = result.summary(
        nodes="x",
        method="bootstrap",
        n_bootstrap=80,
        seed=124,
    )
    assert first.to_dict() == second.to_dict()
    assert first.to_dict() != different_seed.to_dict()
    node = first["x"]
    assert node.mean_std_error > 0
    assert node.mean_ci_lower < node.mean < node.mean_ci_upper
    assert node.quantile_uncertainty["p50"].std_error > 0
    assert (
        node.quantile_uncertainty["p50"].ci_lower
        < node.quantile_uncertainty["p50"].estimate
        < node.quantile_uncertainty["p50"].ci_upper
    )
    assert first.config["method"] == "bootstrap"
    assert first.config["n_bootstrap"] == 80
    assert node.convergence.batch_means
    json.dumps(first.to_dict(), allow_nan=False)


def test_summary_options_nodes_percentiles_and_validation():
    model = _normal_model(seed=3, nsim=500)
    result = model.run()
    default = result.summary()
    assert default.nodes == ("y",)
    both = result.summary(nodes=("x", "y", "x"))
    assert both.nodes == ("x", "y")
    single = result.summary(nodes="x")
    assert single.nodes == ("x",)

    percentages = result.summary(
        nodes="x",
        percentiles=[5, 95],
        confidence_level=90,
    )
    assert set(percentages["x"].percentiles) == {"p05", "p95"}
    assert percentages.config["confidence_level"] == pytest.approx(0.9)
    assert percentages["x"].quantile_uncertainty["p05"].quantile == pytest.approx(0.05)
    no_percentiles = result.summary(nodes="x", percentiles=[])
    assert no_percentiles["x"].percentiles == {}
    assert "p50" in no_percentiles["x"].quantile_uncertainty
    manual_batches = result.summary(nodes="x", n_batches=10)
    assert manual_batches["x"].convergence.n_batches == 10
    assert len(manual_batches["x"].convergence.batch_means) == 10
    assert manual_batches["x"].convergence.batch_size == 50

    with pytest.raises(KeyError, match="missing"):
        result.summary(nodes="missing")
    with pytest.raises(InvalidParameterError, match="method"):
        result.summary(method="unsupported")
    with pytest.raises(InvalidParameterError, match="n_batches"):
        result.summary(n_batches=1)
    with pytest.raises(InvalidParameterError, match="n_batches"):
        result.summary(n_batches=1000)
    with pytest.raises(InvalidParameterError, match="n_bootstrap"):
        result.summary(n_bootstrap=0)
    with pytest.raises(InvalidParameterError, match="seed"):
        result.summary(seed=True)
    with pytest.raises(InvalidParameterError, match="confidence_level"):
        result.summary(confidence_level=100)
    with pytest.raises(InvalidParameterError, match="confidence_level"):
        result.summary(confidence_level=0.0)
    with pytest.raises(InvalidParameterError, match="Percentiles"):
        result.summary(percentiles=(120,))
    with pytest.raises(InvalidParameterError, match="non-negative"):
        result.summary(percentiles=(-0.1,))
    with pytest.raises(InvalidParameterError, match="percentiles"):
        result.summary(percentiles="bad")
    with pytest.raises(InvalidParameterError, match="convergence_tolerance"):
        result.summary(convergence_tolerance=-1)
    with pytest.raises(InvalidParameterError, match="nodes"):
        result.summary(nodes=123)


def test_convergence_diagnostics_detect_undersampled_runs():
    undersampled = _normal_model(seed=1, nsim=80).run().summary()["y"]
    assert undersampled.valid_count == 80
    assert undersampled.converged is False
    assert undersampled.convergence.converged is False
    assert undersampled.convergence.relative_ci_half_width > 0.10
    assert any("convergence tolerance" in warning for warning in undersampled.warnings)
    assert any(
        "convergence tolerance" in warning
        for warning in undersampled.convergence.warnings
    )
    assert len(undersampled.convergence.running_mean) == 80
    assert undersampled.convergence.running_mean[-1] == pytest.approx(undersampled.mean)
    assert undersampled.convergence.batch_means
    assert undersampled.convergence.split_half_difference is not None

    converged = _normal_model(seed=1, nsim=4000).run().summary()["y"]
    assert converged.valid_count == 4000
    assert converged.converged is True
    assert converged.convergence.converged is True
    assert converged.convergence.relative_ci_half_width <= 0.10
    assert not any(
        "convergence tolerance" in warning for warning in converged.convergence.warnings
    )
    assert len(converged.convergence.running_mean) == 4000
    assert len(converged.convergence.batch_means) == (converged.convergence.n_batches)
    assert 0 < converged.effective_sample_size <= 4000
    assert converged.convergence.mean_std_error == pytest.approx(
        converged.mean_std_error
    )
    assert converged.convergence.to_dict()["converged"] is True
    assert converged.to_dict()["convergence"]["converged"] is True


def test_discrete_and_boolean_outputs_use_sensible_conventions():
    model = Model(seed=5, nsim=4000)
    model.add_distribution("counts", "binomial", {"n": 10, "p": 0.4})
    model.add_distribution("flag", "binomial", {"n": 1, "p": 0.3})
    model.add_formula("success", "flag == 1")
    model.add_output_formula("count_out", "counts")
    model.add_output_formula("flag_out", "success")
    result = model.run()
    summary = result.summary()
    assert summary.nodes == ("count_out", "flag_out")

    count = summary["count_out"]
    assert count.kind == "discrete"
    assert count.valid_count == 4000
    assert count.mean == pytest.approx(4.0, abs=0.15)
    assert count.std == pytest.approx(math.sqrt(2.4), abs=0.15)
    assert isinstance(count.min, int)
    assert isinstance(count.max, int)
    assert count.min >= 0 and count.max <= 10
    assert count.skewness is not None
    assert count.kurtosis is not None
    assert count.mean_ci_lower < count.mean < count.mean_ci_upper
    assert count.quantile_uncertainty["p50"].std_error >= 0

    flag = summary["flag_out"]
    assert flag.kind == "boolean"
    assert flag.valid_count == 4000
    assert flag.mean == pytest.approx(0.3, abs=0.05)
    assert flag.std == pytest.approx(math.sqrt(0.21), abs=0.05)
    assert flag.skewness is None
    assert flag.kurtosis is None
    assert isinstance(flag.min, bool)
    assert isinstance(flag.max, bool)
    assert isinstance(flag.median, bool)
    assert all(isinstance(value, bool) for value in flag.percentiles.values())
    assert 0.0 <= flag.mean_ci_lower <= flag.mean <= flag.mean_ci_upper <= 1.0
    assert flag.counts is not None
    assert flag.counts["True"] + flag.counts["False"] == 4000
    assert any("Boolean" in warning for warning in flag.warnings)
    json.dumps(summary.to_dict(), allow_nan=False)


def test_missing_values_categorical_and_constant_nodes():
    result = SimulationResult(
        {
            "x": np.array([1.0, 2.0, np.nan, 3.0, np.inf]),
            "flag": np.array([True, False, True, False, True]),
            "label": np.array(["a", "b", "a", "a", None], dtype=object),
            "constant": np.array([5, 5, 5, 5, 5]),
        },
        nsim=5,
    )
    summary = result.summary(nodes=["x", "flag", "label", "constant"])
    assert summary.nodes == ("x", "flag", "label", "constant")

    x = summary["x"]
    assert x.count == 5
    assert x.valid_count == 3
    assert x.missing_count == 2
    assert x.mean == pytest.approx(2.0)
    assert x.std == pytest.approx(1.0)
    assert x.min == pytest.approx(1.0)
    assert x.max == pytest.approx(3.0)
    assert x.median == pytest.approx(2.0)
    assert any("missing" in warning.lower() for warning in x.warnings)
    json.dumps(summary.to_dict(), allow_nan=False)

    flag = summary["flag"]
    assert flag.kind == "boolean"
    assert flag.mean == pytest.approx(0.6)
    assert flag.counts == {"False": 2, "True": 3}

    label = summary["label"]
    assert label.kind == "categorical"
    assert label.valid_count == 4
    assert label.missing_count == 1
    assert label.mean is None
    assert label.std is None
    assert label.percentiles == {}
    assert label.counts == {"a": 3, "b": 1}
    assert label.converged is None
    assert label.convergence.converged is None
    assert any("Non-numeric" in warning for warning in label.warnings)

    constant = summary["constant"]
    assert constant.kind == "discrete"
    assert constant.mean == pytest.approx(5.0)
    assert constant.std == pytest.approx(0.0)
    assert constant.converged is True
    assert constant.mean_ci_lower == pytest.approx(5.0)
    assert constant.mean_ci_upper == pytest.approx(5.0)

    default_nodes = result.summary()
    assert set(default_nodes.nodes) == {"x", "flag", "label", "constant"}
    assert "x" in summary
    assert summary["x"].quantile(0.5) == pytest.approx(2.0)
    with pytest.raises(InvalidParameterError):
        summary["x"].quantile(1.5)
    with pytest.raises(KeyError):
        summary["x"].quantile(0.33)
    with pytest.raises(InvalidParameterError, match="SimulationResult"):
        from skrisk import summarize_result

        summarize_result(object())
