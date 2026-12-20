import json
import math

import numpy as np
import pytest
from scipy import stats
from skrisk import (
    PERT,
    Beta,
    Binomial,
    Empirical,
    Exponential,
    FitResult,
    FitResults,
    Gamma,
    Geometric,
    InvalidParameterError,
    Lognormal,
    Model,
    NegativeBinomial,
    Normal,
    Poisson,
    Triangular,
    Uniform,
    UnknownDistributionError,
    Weibull,
    fit_distribution,
    fit_distributions,
    get_distribution,
)


def _draw(distribution, seed: int, size: int = 2500) -> np.ndarray:
    return distribution.sample(np.random.default_rng(seed), size)


@pytest.mark.parametrize(
    ("distribution", "tolerances", "seed"),
    [
        (
            Normal(mu=10.0, sigma=2.0),
            {"mu": 0.35, "sigma": 0.2},
            101,
        ),
        (
            Exponential(scale=2.0),
            {"scale": 0.25},
            102,
        ),
        (
            Uniform(low=2.0, high=8.0),
            {"low": 0.15, "high": 0.15},
            103,
        ),
        (
            Lognormal(mu=1.0, sigma=0.5),
            {"mu": 0.08, "sigma": 0.06},
            104,
        ),
        (
            Gamma(shape=3.0, scale=2.0),
            {"shape": 0.35, "scale": 0.3},
            105,
        ),
        (
            Weibull(shape=2.0, scale=3.0),
            {"shape": 0.2, "scale": 0.25},
            106,
        ),
        (
            Beta(alpha=2.0, beta=5.0),
            {"alpha": 0.3, "beta": 0.6},
            107,
        ),
        (
            Triangular(left=2.0, mode=4.0, right=8.0),
            {"left": 0.2, "mode": 0.5, "right": 0.2},
            108,
        ),
    ],
)
def test_fit_continuous_distributions_recovers_parameters(
    distribution, tolerances, seed
):
    samples = _draw(distribution, seed)
    result = fit_distribution(
        samples,
        distribution.kind,
        n_mc_samples=9,
        seed=42,
    )
    assert isinstance(result, FitResult)
    assert result.distribution == distribution.kind
    assert set(result.parameters) == set(distribution.parameters)
    for name, tolerance in tolerances.items():
        assert result.parameters[name] == pytest.approx(
            distribution.parameters[name],
            abs=tolerance,
        )
    assert result.n_observations == len(samples)
    assert result.method == "mle"
    assert isinstance(result.warnings, tuple)
    assert math.isfinite(result.log_likelihood)

    n_parameters = len(result.parameters)
    assert result.aic == pytest.approx(2.0 * n_parameters - 2.0 * result.log_likelihood)
    assert result.bic == pytest.approx(
        n_parameters * math.log(len(samples)) - 2.0 * result.log_likelihood
    )

    if result.standard_errors is not None:
        assert set(result.standard_errors).issubset(result.parameters)
        assert all(
            math.isfinite(value) and value > 0
            for value in result.standard_errors.values()
        )

    assert 0.0 <= result.ks_statistic <= 1.0
    assert 0.0 <= result.ks_pvalue <= 1.0
    assert result.anderson_darling_statistic >= 0.0
    assert 0.0 <= result.anderson_darling_pvalue <= 1.0
    assert result.chi_square_statistic is not None
    assert result.chi_square_pvalue == pytest.approx(
        stats.chi2.sf(result.chi_square_statistic, result.chi_square_dof)
    )
    assert result.chi_square_dof == (result.chi_square_bins - 1 - n_parameters)

    restored = result.to_distribution()
    assert type(restored) is type(distribution)
    assert restored.parameters == result.parameters
    json.dumps(result.to_dict())


def test_fit_pert_uses_moment_estimator_with_warning():
    distribution = PERT(minimum=2.0, mode=6.0, maximum=10.0)
    samples = _draw(distribution, 109)
    result = fit_distribution(samples, "pert", n_mc_samples=0)

    assert result.method == "moments"
    assert any("no closed-form MLE" in warning for warning in result.warnings)
    assert result.parameters["shape"] == pytest.approx(4.0)
    assert result.parameters["minimum"] < float(np.min(samples))
    assert result.parameters["maximum"] > float(np.max(samples))
    assert result.parameters["mode"] == pytest.approx(6.0, abs=0.4)
    fitted_mean = (
        result.parameters["minimum"]
        + 4.0 * result.parameters["mode"]
        + result.parameters["maximum"]
    ) / 6.0
    assert fitted_mean == pytest.approx(float(np.mean(samples)), abs=1e-8)
    assert result.standard_errors is None
    assert result.ks_statistic is not None
    assert result.anderson_darling_statistic is not None


@pytest.mark.parametrize(
    ("distribution", "tolerances", "seed", "fixed"),
    [
        (
            Binomial(n=10, p=0.35),
            {"p": 0.03},
            201,
            {"n": 10},
        ),
        (
            Poisson(lam=4.2),
            {"lam": 0.25},
            202,
            None,
        ),
        (
            NegativeBinomial(n=3, p=0.4),
            {"p": 0.05},
            203,
            None,
        ),
        (
            Geometric(p=0.25),
            {"p": 0.025},
            204,
            None,
        ),
    ],
)
def test_fit_discrete_distributions_recovers_parameters(
    distribution,
    tolerances,
    seed,
    fixed,
):
    samples = _draw(distribution, seed)
    result = fit_distribution(
        samples,
        distribution.kind,
        fixed_parameters=fixed,
        n_mc_samples=0,
    )
    assert result.distribution == distribution.kind
    for name, tolerance in tolerances.items():
        assert result.parameters[name] == pytest.approx(
            distribution.parameters[name],
            abs=tolerance,
        )
    assert result.ks_statistic is None
    assert result.ks_pvalue is None
    assert result.anderson_darling_statistic is None
    assert result.anderson_darling_pvalue is None
    assert result.chi_square_statistic is not None
    assert 0.0 <= result.chi_square_pvalue <= 1.0
    assert result.chi_square_pvalue == pytest.approx(
        stats.chi2.sf(result.chi_square_statistic, result.chi_square_dof)
    )
    assert result.to_distribution().kind == result.distribution


def test_binomial_standard_errors_warnings_and_method_selection():
    distribution = Binomial(n=10, p=0.35)
    samples = _draw(distribution, 301)
    fixed = fit_distribution(
        samples,
        "binomial",
        fixed_parameters={"n": 10},
        method="mle",
        n_mc_samples=0,
    )
    assert fixed.parameters["n"] == 10
    assert isinstance(fixed.parameters["n"], int)
    assert fixed.warnings == ()
    assert fixed.method == "mle"
    assert fixed.standard_errors["p"] == pytest.approx(
        math.sqrt(fixed.parameters["p"] * (1.0 - fixed.parameters["p"]) / len(samples))
    )

    moments = fit_distribution(
        samples,
        "binomial",
        fixed_parameters={"n": 10},
        method="moments",
        n_mc_samples=0,
    )
    assert moments.method == "moments"
    assert moments.parameters == fixed.parameters

    estimated = fit_distribution(samples, "binomial", n_mc_samples=0)
    assert estimated.parameters["n"] == int(np.max(samples))
    assert estimated.parameters["p"] == pytest.approx(
        float(np.mean(samples)) / estimated.parameters["n"]
    )
    assert any(
        "estimated from the maximum observed count" in item
        for item in estimated.warnings
    )
    assert estimated.aic != fixed.aic
    assert estimated.to_distribution() == get_distribution(
        "binomial",
        estimated.parameters,
    )


def test_negative_binomial_warning_behavior_and_standard_errors():
    samples = _draw(NegativeBinomial(n=3, p=0.4), 302)
    result_mle = fit_distribution(samples, "negative_binomial", n_mc_samples=0)
    assert result_mle.method == "moments"
    assert any("MLE not implemented" in item for item in result_mle.warnings)
    assert isinstance(result_mle.parameters["n"], int)
    assert result_mle.parameters["n"] >= 1
    assert 0.0 < result_mle.parameters["p"] < 1.0
    assert result_mle.standard_errors["p"] > 0.0
    fitted_mean = (
        result_mle.parameters["n"]
        * (1.0 - result_mle.parameters["p"])
        / result_mle.parameters["p"]
    )
    assert fitted_mean == pytest.approx(float(np.mean(samples)))

    result_moments = fit_distribution(
        samples,
        NegativeBinomial,
        method="moments",
        n_mc_samples=0,
    )
    assert any(
        "estimated by method of moments" in item and "MLE not implemented" not in item
        for item in result_moments.warnings
    )
    assert result_moments.parameters == result_mle.parameters


def test_fit_standard_error_formulas_for_discrete_and_exponential():
    poisson_samples = _draw(Poisson(lam=4.2), 303)
    poisson = fit_distribution(poisson_samples, "poisson", n_mc_samples=0)
    assert poisson.standard_errors["lam"] == pytest.approx(
        math.sqrt(poisson.parameters["lam"] / len(poisson_samples))
    )
    assert poisson.method == "mle"

    poisson_moments = fit_distribution(
        poisson_samples,
        Poisson,
        method="moments",
        n_mc_samples=0,
    )
    assert poisson_moments.method == "moments"
    assert poisson_moments.parameters == poisson.parameters

    geometric_samples = _draw(Geometric(p=0.25), 304)
    geometric = fit_distribution(
        geometric_samples,
        "geometric",
        n_mc_samples=0,
    )
    p = geometric.parameters["p"]
    assert geometric.standard_errors["p"] == pytest.approx(
        p * math.sqrt((1.0 - p) / len(geometric_samples))
    )

    exponential_samples = _draw(Exponential(scale=2.0), 305)
    exponential = fit_distribution(
        exponential_samples,
        "exponential",
        method="moments",
        n_mc_samples=0,
    )
    assert exponential.method == "moments"
    assert exponential.standard_errors["scale"] == pytest.approx(
        exponential.parameters["scale"] / math.sqrt(len(exponential_samples))
    )


def test_method_of_moments_for_continuous_distributions_and_warnings():
    skew_uniform = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 10.0])
    uniform = fit_distribution(
        skew_uniform,
        "uniform",
        method="moments",
        n_mc_samples=0,
    )
    assert uniform.method == "moments"
    assert any(
        "expanded to cover the full sample range" in item for item in uniform.warnings
    )
    assert uniform.parameters["low"] <= float(np.min(skew_uniform))
    assert uniform.parameters["high"] >= float(np.max(skew_uniform))

    skew_triangular = np.array([0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 10.0])
    triangular = fit_distribution(
        skew_triangular,
        "triangular",
        method="moments",
        n_mc_samples=0,
    )
    assert triangular.method == "moments"
    assert any("clamped mode" in item for item in triangular.warnings)
    assert triangular.parameters["left"] < 0.0
    assert triangular.parameters["right"] > 10.0
    assert 0.0 <= triangular.parameters["mode"] <= 10.0

    lognormal_samples = _draw(Lognormal(mu=1.0, sigma=0.5), 306)
    lognormal = fit_distribution(
        lognormal_samples,
        "lognormal",
        method="moments",
        n_mc_samples=0,
    )
    assert lognormal.method == "moments"
    assert lognormal.parameters["mu"] == pytest.approx(1.0, abs=0.1)
    assert lognormal.parameters["sigma"] == pytest.approx(0.5, abs=0.08)

    gamma_samples = _draw(Gamma(shape=3.0, scale=2.0), 307)
    gamma = fit_distribution(
        gamma_samples,
        "gamma",
        method="moments",
        n_mc_samples=0,
    )
    assert gamma.method == "moments"
    assert gamma.parameters["shape"] == pytest.approx(3.0, abs=0.4)
    assert gamma.parameters["scale"] == pytest.approx(2.0, abs=0.3)

    beta_samples = _draw(Beta(alpha=2.0, beta=5.0), 308)
    beta = fit_distribution(
        beta_samples,
        "beta",
        method="moments",
        n_mc_samples=0,
    )
    assert beta.method == "moments"
    assert beta.parameters["alpha"] == pytest.approx(2.0, abs=0.35)
    assert beta.parameters["beta"] == pytest.approx(5.0, abs=0.7)

    normal_samples = _draw(Normal(mu=3.0, sigma=1.5), 309)
    normal_mle = fit_distribution(normal_samples, "normal", n_mc_samples=0)
    normal_moments = fit_distribution(
        normal_samples,
        "normal",
        method="moments",
        n_mc_samples=0,
    )
    assert normal_moments.method == "moments"
    assert normal_moments.parameters == normal_mle.parameters

    pert_samples = _draw(PERT(minimum=2.0, mode=6.0, maximum=10.0), 310)
    pert = fit_distribution(pert_samples, "pert", method="moments", n_mc_samples=0)
    assert pert.method == "moments"
    assert pert.warnings == ()

    with pytest.raises(InvalidParameterError, match="mle"):
        fit_distribution(
            [0.5, 0.8, 1.2, 1.5],
            "weibull",
            method="moments",
        )


def test_goodness_of_fit_diagnostics_and_deterministic_monte_carlo():
    samples = _draw(Normal(mu=5.0, sigma=1.0), 401, size=1200)
    first = fit_distribution(samples, "normal", n_mc_samples=29, seed=123)
    second = fit_distribution(samples, "normal", n_mc_samples=29, seed=123)
    assert first.anderson_darling_pvalue == second.anderson_darling_pvalue
    assert first.ks_statistic == second.ks_statistic
    assert first.ks_pvalue == second.ks_pvalue
    assert first.seed == second.seed == 123

    count = round(first.anderson_darling_pvalue * 30 - 1)
    assert first.anderson_darling_pvalue == pytest.approx((count + 1) / 30)
    assert first.chi_square_bins == 10
    assert first.chi_square_dof == 7

    omitted = fit_distribution(samples, Normal, n_mc_samples=0)
    assert omitted.anderson_darling_pvalue is None
    assert omitted.anderson_darling_statistic is not None
    assert omitted.seed is None
    assert omitted.ks_pvalue is not None

    small = np.array([0.5, 1.0, 1.5, 2.0, 2.5])
    small_result = fit_distribution(small, Exponential, n_mc_samples=0)
    assert small_result.n_observations == 5
    assert small_result.chi_square_statistic is None
    assert small_result.chi_square_pvalue is None
    assert small_result.chi_square_bins is None
    assert small_result.chi_square_dof is None
    assert small_result.ks_statistic is not None
    assert small_result.anderson_darling_statistic is not None


def test_ranking_and_candidate_handling_in_fit_distributions():
    samples = _draw(Lognormal(mu=0.5, sigma=0.4), 501, size=2000)
    results = fit_distributions(
        samples,
        ["normal", "lognormal", "gamma", "weibull", "exponential"],
        n_mc_samples=9,
        seed=9,
    )
    assert isinstance(results, FitResults)
    assert len(results) == 5
    assert [item.aic for item in results] == sorted(item.aic for item in results)
    assert results.best is results[0]
    assert results.best.distribution == "lognormal"
    assert isinstance(results.warnings, tuple)

    class_candidates = fit_distributions(
        samples,
        [Normal, Lognormal],
        n_mc_samples=0,
    )
    assert {item.distribution for item in class_candidates} == {
        "normal",
        "lognormal",
    }
    assert sorted(class_candidates, key=lambda item: item.aic) == list(class_candidates)

    instance_candidates = fit_distributions(
        samples,
        [Normal(), Lognormal()],
        n_mc_samples=0,
    )
    assert len(instance_candidates) == 2

    skipped = fit_distributions(
        samples,
        ["normal", "categorical", "missing-distribution"],
        n_mc_samples=0,
    )
    assert [item.distribution for item in skipped] == ["normal"]
    assert len(skipped.warnings) == 2
    assert any("categorical" in item and "Skipped" in item for item in skipped.warnings)
    assert any("missing-distribution" in item for item in skipped.warnings)

    default_results = fit_distributions(samples, n_mc_samples=0)
    assert len(default_results) == len(
        ("normal", "lognormal", "gamma", "weibull", "exponential")
    )
    assert default_results.best.distribution == "lognormal"

    with pytest.raises(InvalidParameterError, match="No candidate distribution"):
        fit_distributions(
            samples,
            ["categorical", "missing-distribution"],
            n_mc_samples=0,
        )
    with pytest.raises(InvalidParameterError, match="at least one distribution"):
        fit_distributions(samples, [], n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="sequence of distribution"):
        fit_distributions(samples, "normal", n_mc_samples=0)

    counts = _draw(Binomial(n=8, p=0.4), 502, size=1500)
    mixed = fit_distributions(
        counts,
        ["binomial", "poisson"],
        fixed_parameters={"n": 8},
        n_mc_samples=0,
    )
    assert {item.distribution for item in mixed} == {"binomial", "poisson"}
    binomial_result = next(item for item in mixed if item.distribution == "binomial")
    assert binomial_result.parameters["n"] == 8

    with pytest.raises(InvalidParameterError, match="at least one distribution"):
        fit_distributions(samples, (), n_mc_samples=0)


@pytest.mark.parametrize(
    ("bad_data", "match"),
    [
        ([], "At least 3 observations"),
        ([1.0, 2.0], "At least 3 observations"),
        ([1.0, 2.0, float("nan")], "finite"),
        ([1.0, 2.0, float("inf")], "finite"),
        ([1.0, 2.0, float("-inf")], "finite"),
        ([5.0, 5.0, 5.0, 5.0], "constant"),
        (np.ones((2, 3)), "one-dimensional"),
        ("12345", "one-dimensional sequence"),
        ([1.0, 2.0, "three"], "real number"),
        ([True, False, True], "real number"),
    ],
)
def test_invalid_sample_data_raises_actionable_errors(bad_data, match):
    with pytest.raises(InvalidParameterError, match=match):
        fit_distribution(bad_data, "normal", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match=match):
        fit_distributions(bad_data, ["normal"], n_mc_samples=0)


def test_invalid_distribution_specific_data_and_fixed_parameters():
    with pytest.raises(InvalidParameterError, match="strictly positive"):
        fit_distribution([0.0, 1.0, 2.0], "exponential", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="strictly positive"):
        fit_distribution([-1.0, 1.0, 2.0], "gamma", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="strictly positive"):
        fit_distribution([-1.0, 1.0, 2.0], "lognormal", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="strictly positive"):
        fit_distribution([-1.0, 1.0, 2.0], "weibull", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="strictly between 0 and 1"):
        fit_distribution([0.2, 0.5, 1.0], "beta", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="non-negative integer"):
        fit_distribution([0.0, 1.0, 2.5], "poisson", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="non-negative integer"):
        fit_distribution([0.0, 1.0, 2.0 + 1e-10], "poisson", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="non-negative integer"):
        fit_distribution([-1.0, 0.0, 2.0], "poisson", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="non-negative integer"):
        fit_distribution([-1.0, 0.0, 2.0], "binomial", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="non-negative integer"):
        fit_distribution([0.0, 1.0, 2.5], "binomial", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match=">= 1"):
        fit_distribution([0.0, 1.0, 2.0], "geometric", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="integer sample values"):
        fit_distribution([1.0, 2.0, 2.5], "geometric", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="non-negative integer"):
        fit_distribution([0.0, 1.0, 2.5], "negative_binomial", n_mc_samples=0)
    with pytest.raises(InvalidParameterError, match="variance > mean"):
        fit_distribution(
            [0.0, 1.0, 1.0, 1.0, 2.0, 2.0],
            "negative_binomial",
            n_mc_samples=0,
        )
    with pytest.raises(InvalidParameterError, match="constant"):
        fit_distribution(
            [0.0, 0.0, 0.0, 0.0],
            "binomial",
            fixed_parameters={"n": 3},
            n_mc_samples=0,
        )

    for invalid_n in (0, -1, True, 2.5, "3"):
        with pytest.raises(InvalidParameterError, match="positive integer"):
            fit_distribution(
                [0.0, 1.0, 2.0],
                "binomial",
                fixed_parameters={"n": invalid_n},
                n_mc_samples=0,
            )
    with pytest.raises(InvalidParameterError, match="exceed fixed n"):
        fit_distribution(
            [0.0, 1.0, 2.0, 3.0],
            "binomial",
            fixed_parameters={"n": 2},
            n_mc_samples=0,
        )
    with pytest.raises(InvalidParameterError, match="Unknown fixed parameter"):
        fit_distribution(
            [1.0, 2.0, 3.0],
            "normal",
            fixed_parameters={"bogus": 1},
            n_mc_samples=0,
        )
    with pytest.raises(InvalidParameterError, match="only supported for Binomial"):
        fit_distribution(
            [1.0, 2.0, 3.0],
            "normal",
            fixed_parameters={"mu": 1.0},
            n_mc_samples=0,
        )
    with pytest.raises(InvalidParameterError, match="must be a mapping"):
        fit_distribution(
            [1.0, 2.0, 3.0],
            "normal",
            fixed_parameters=[("mu", 1.0)],
            n_mc_samples=0,
        )
    with pytest.raises(InvalidParameterError, match="must be a mapping"):
        fit_distributions(
            [1.0, 2.0, 3.0],
            ["normal"],
            fixed_parameters=[("mu", 1.0)],
            n_mc_samples=0,
        )


def test_unsupported_unknown_and_invalid_candidates():
    data = [1.0, 2.0, 3.0, 4.0, 5.0]
    with pytest.raises(
        InvalidParameterError, match="not supported for parameter fitting"
    ):
        fit_distribution(data, "categorical", n_mc_samples=0)
    with pytest.raises(
        InvalidParameterError, match="not supported for parameter fitting"
    ):
        fit_distribution(data, Empirical, n_mc_samples=0)
    with pytest.raises(UnknownDistributionError, match="Unknown distribution"):
        fit_distribution(data, "not_a_real_distribution", n_mc_samples=0)
    with pytest.raises(
        UnknownDistributionError, match="Invalid distribution candidate"
    ):
        fit_distribution(data, object(), n_mc_samples=0)


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"n_mc_samples": -1}, "non-negative integer"),
        ({"n_mc_samples": 1.5}, "non-negative integer"),
        ({"n_mc_samples": True}, "non-negative integer"),
        ({"seed": 1.5}, "integer or None"),
        ({"seed": True}, "integer or None"),
        ({"seed": "abc"}, "integer or None"),
        ({"method": "bogus"}, "Unsupported fitting method"),
    ],
)
def test_fit_option_validation(kwargs, match):
    with pytest.raises(InvalidParameterError, match=match):
        fit_distribution([1.0, 2.0, 3.0], "normal", **kwargs)
    with pytest.raises(InvalidParameterError, match=match):
        fit_distributions([1.0, 2.0, 3.0], ["normal"], **kwargs)


def test_pandas_series_and_generic_iterable_inputs():
    import pandas as pd

    samples = _draw(Normal(mu=5.0, sigma=1.5), 603, size=400)
    series_result = fit_distribution(
        pd.Series(samples, name="observed"),
        "normal",
        n_mc_samples=0,
    )
    iterable_result = fit_distribution(
        iter(samples.tolist()),
        "normal",
        n_mc_samples=0,
    )
    assert series_result.parameters == iterable_result.parameters
    assert series_result.n_observations == 400

    with pytest.raises(InvalidParameterError, match="one-dimensional"):
        fit_distribution(
            pd.DataFrame({"a": samples, "b": samples}),
            "normal",
            n_mc_samples=0,
        )


def test_serialization_to_dict_and_model_integration():
    samples = _draw(Normal(mu=5.0, sigma=1.5), 601, size=1500)
    result = fit_distribution(samples, Normal, n_mc_samples=9, seed=7)
    payload = result.to_dict()
    assert set(payload) == {
        "distribution",
        "method",
        "parameters",
        "standard_errors",
        "n_observations",
        "log_likelihood",
        "aic",
        "bic",
        "goodness_of_fit",
        "seed",
        "warnings",
    }
    assert set(payload["goodness_of_fit"]) == {
        "ks",
        "anderson_darling",
        "chi_square",
    }
    assert payload["goodness_of_fit"]["chi_square"]["bins"] == result.chi_square_bins
    assert payload["goodness_of_fit"]["chi_square"]["dof"] == result.chi_square_dof
    assert json.loads(json.dumps(payload)) == payload
    assert isinstance(payload["warnings"], list)

    fitted_distribution = result.to_distribution()
    assert isinstance(fitted_distribution, Normal)
    assert fitted_distribution.mu == pytest.approx(result.parameters["mu"])
    assert fitted_distribution.sigma == pytest.approx(result.parameters["sigma"])

    collection = fit_distributions(
        samples,
        ["normal", "lognormal", "gamma", "weibull", "exponential"],
        n_mc_samples=0,
    )
    collection_payload = collection.to_dict()
    assert set(collection_payload) == {"results", "warnings"}
    assert len(collection_payload["results"]) == len(collection)
    assert json.loads(json.dumps(collection_payload)) == collection_payload
    assert collection.best is collection[0]

    count_samples = _draw(Binomial(n=6, p=0.5), 602, size=1000)
    count_result = fit_distribution(
        count_samples,
        "binomial",
        fixed_parameters={"n": 6},
        n_mc_samples=0,
    )

    model = Model(seed=11, nsim=80)
    model.add_distribution("x", fitted_distribution)
    model.add_distribution("counts", count_result.to_distribution())
    model.add_output("total", lambda x, counts: x + counts, ("x", "counts"))
    simulation = model.run(chunk_size=13)
    assert simulation["x"].shape == (80,)
    assert simulation["x"].dtype.kind == "f"
    assert simulation["counts"].dtype == np.dtype(np.int64)
    assert simulation["total"].shape == (80,)
    assert simulation.node_metadata["x"]["distribution"] == "normal"
    assert simulation.node_metadata["counts"]["distribution"] == "binomial"
