import json
import math
from dataclasses import FrozenInstanceError, dataclass

import numpy as np
import pytest
from scipy import integrate, stats
from skrisk import (
    PERT,
    Beta,
    Exponential,
    Gamma,
    InvalidParameterError,
    Lognormal,
    Model,
    ModelValidationError,
    Normal,
    SkriskError,
    Triangular,
    Uniform,
    UnknownDistributionError,
    Weibull,
)
from skrisk.distributions import (
    DISTRIBUTION_REGISTRY,
    available_distributions,
    distribution_from_dict,
    get_distribution,
    register_distribution,
)


def _reference_cases():
    return [
        (
            Normal(mu=2.0, sigma=1.5),
            stats.norm(loc=2.0, scale=1.5),
        ),
        (
            Uniform(low=-2.0, high=5.0),
            stats.uniform(loc=-2.0, scale=7.0),
        ),
        (
            Triangular(left=-1.0, mode=1.5, right=4.0),
            stats.triang(c=(1.5 + 1.0) / 5.0, loc=-1.0, scale=5.0),
        ),
        (
            Lognormal(mu=0.2, sigma=0.5),
            stats.lognorm(s=0.5, scale=math.exp(0.2)),
        ),
        (
            Beta(alpha=2.5, beta=4.0),
            stats.beta(2.5, 4.0),
        ),
        (
            Gamma(shape=2.5, scale=3.0),
            stats.gamma(a=2.5, scale=3.0),
        ),
        (
            Weibull(shape=1.8, scale=2.5),
            stats.weibull_min(c=1.8, scale=2.5),
        ),
        (
            Exponential(scale=2.5),
            stats.expon(scale=2.5),
        ),
    ]


def test_moments_quantiles_pdf_cdf_match_scipy_references():
    for distribution, reference in _reference_cases():
        assert distribution.mean() == pytest.approx(reference.mean(), rel=1e-9)
        assert distribution.variance() == pytest.approx(
            reference.var(),
            rel=1e-9,
        )
        assert distribution.std() == pytest.approx(reference.std(), rel=1e-9)

        for q in (0.1, 0.25, 0.5, 0.75, 0.9):
            expected_q = reference.ppf(q)
            assert distribution.ppf(q) == pytest.approx(expected_q, rel=1e-7)
            assert distribution.cdf(expected_q) == pytest.approx(q, abs=1e-9)
            pdf_value = distribution.pdf(expected_q)
            ref_pdf = reference.pdf(expected_q)
            assert pdf_value == pytest.approx(ref_pdf, rel=1e-7)
            assert distribution.cdf(expected_q) == pytest.approx(
                reference.cdf(expected_q),
                rel=1e-9,
                abs=1e-12,
            )


def test_pert_matches_scaled_beta_and_analytic_moments():
    distribution = PERT(minimum=1.0, mode=2.0, maximum=5.0, shape=4.0)
    width = 4.0
    alpha = 1.0 + 4.0 * (2.0 - 1.0) / width
    beta = 1.0 + 4.0 * (5.0 - 2.0) / width
    reference = stats.beta(alpha, beta, loc=1.0, scale=width)

    expected_mean = (1.0 + 4.0 * 2.0 + 5.0) / 6.0
    expected_variance = (
        width**2 * alpha * beta / ((alpha + beta) ** 2 * (alpha + beta + 1.0))
    )

    assert distribution.mean() == pytest.approx(expected_mean, rel=1e-9)
    assert distribution.variance() == pytest.approx(
        expected_variance,
        rel=1e-9,
    )
    assert distribution.mean() == pytest.approx(reference.mean(), rel=1e-9)
    for q in (0.05, 0.5, 0.95):
        assert distribution.ppf(q) == pytest.approx(reference.ppf(q), rel=1e-7)
        assert distribution.pdf(distribution.ppf(q)) == pytest.approx(
            reference.pdf(reference.ppf(q)),
            rel=1e-7,
        )


def test_sampling_reproducible_in_support_and_approximately_distributed():
    for distribution, _ in _reference_cases() + [
        (PERT(minimum=0.0, mode=1.0, maximum=4.0), None)
    ]:
        first = distribution.sample(np.random.default_rng(1234), 4000)
        second = distribution.sample(np.random.default_rng(1234), 4000)
        other = distribution.sample(np.random.default_rng(1235), 4000)

        assert first.shape == (4000,)
        assert first.dtype.kind == "f"
        np.testing.assert_array_equal(first, second)
        assert not np.allclose(first, other)

        lower, upper = distribution.support()
        assert first.min() >= lower
        assert first.max() <= upper
        if math.isfinite(lower):
            assert first.min() >= lower
        if math.isfinite(upper):
            assert first.max() <= upper

        standard_error = distribution.std() / math.sqrt(4000)
        assert first.mean() == pytest.approx(
            distribution.mean(),
            abs=6 * standard_error + 1e-6,
        )
        assert distribution.sample(np.random.default_rng(0), 0).shape == (0,)


def test_truncated_uniform_pdf_cdf_ppf_moments_and_sampling():
    distribution = Uniform(
        low=0.0,
        high=1.0,
        lower=0.2,
        upper=0.8,
    )
    assert distribution.is_truncated
    assert distribution.support() == pytest.approx((0.2, 0.8))
    assert distribution.mean() == pytest.approx(0.5)
    assert distribution.variance() == pytest.approx(0.6**2 / 12)
    assert distribution.pdf(0.1) == 0.0
    assert distribution.pdf(0.81) == 0.0
    assert distribution.pdf(0.5) == pytest.approx(1 / 0.6)
    assert distribution.cdf(0.2) == 0.0
    assert distribution.cdf(0.5) == pytest.approx(0.5)
    assert distribution.cdf(0.8) == 1.0
    assert distribution.cdf(2.0) == 1.0
    assert distribution.ppf(0.5) == pytest.approx(0.5)
    assert distribution.ppf(0.0) == pytest.approx(0.2)
    assert distribution.ppf(1.0) == pytest.approx(0.8)

    samples = distribution.sample(np.random.default_rng(7), 20000)
    assert samples.min() >= 0.2
    assert samples.max() <= 0.8
    assert samples.mean() == pytest.approx(0.5, abs=0.01)


def test_truncated_normal_matches_truncnorm_and_samples_target():
    distribution = Normal(mu=0.0, sigma=1.0, lower=-1.0, upper=2.0)
    reference = stats.truncnorm(-1.0, 2.0, loc=0.0, scale=1.0)

    assert distribution.mean() == pytest.approx(reference.mean(), rel=1e-6)
    assert distribution.std() == pytest.approx(reference.std(), rel=1e-6)
    assert distribution.variance() == pytest.approx(reference.var(), rel=1e-6)
    for x in (-0.5, 0.0, 0.5, 1.5):
        assert distribution.pdf(x) == pytest.approx(reference.pdf(x), rel=1e-6)
        assert distribution.cdf(x) == pytest.approx(reference.cdf(x), rel=1e-6)
    for q in (0.1, 0.5, 0.9):
        assert distribution.ppf(q) == pytest.approx(reference.ppf(q), rel=1e-6)
    integral, _ = integrate.quad(
        distribution.pdf,
        -1.0,
        2.0,
        epsabs=1e-9,
    )
    assert integral == pytest.approx(1.0, abs=1e-6)

    samples = distribution.sample(np.random.default_rng(99), 20000)
    assert samples.min() >= -1.0
    assert samples.max() <= 2.0
    assert samples.mean() == pytest.approx(distribution.mean(), abs=0.025)
    assert samples.std() == pytest.approx(distribution.std(), abs=0.025)


def test_truncated_beta_sampling_is_reproducible_and_bounded():
    distribution = Beta(alpha=2.0, beta=5.0, lower=0.1, upper=0.9)
    first = distribution.sample(np.random.default_rng(5), 5000)
    second = distribution.sample(np.random.default_rng(5), 5000)

    np.testing.assert_array_equal(first, second)
    assert first.min() >= 0.1
    assert first.max() <= 0.9
    assert first.mean() == pytest.approx(distribution.mean(), abs=0.01)
    assert distribution.ppf(0.0) == pytest.approx(0.1)
    assert distribution.ppf(1.0) == pytest.approx(0.9)


def test_rejection_sampling_fallback():
    @dataclass(frozen=True)
    class RejectionNormal(Normal):
        inverse_cdf_sampling = False

    distribution = RejectionNormal(mu=0.0, sigma=1.0, lower=-1.0, upper=2.0)
    first = distribution.sample(np.random.default_rng(11), 5000)
    second = distribution.sample(np.random.default_rng(11), 5000)

    np.testing.assert_array_equal(first, second)
    assert first.min() >= -1.0
    assert first.max() <= 2.0
    assert first.mean() == pytest.approx(
        Normal(0, 1, lower=-1, upper=2).mean(), abs=0.03
    )


def test_impossible_and_degenerate_truncation_errors():
    with pytest.raises(InvalidParameterError, match="must not exceed"):
        Normal(lower=2.0, upper=1.0)
    with pytest.raises(InvalidParameterError, match="degenerate"):
        Normal(lower=1.0, upper=1.0)
    with pytest.raises(InvalidParameterError, match="do not overlap"):
        Uniform(low=0.0, high=1.0, lower=2.0)
    with pytest.raises(InvalidParameterError, match="do not overlap"):
        Beta(alpha=2, beta=3, upper=0.0)
    with pytest.raises(InvalidParameterError, match="zero or negligible"):
        Normal(lower=10.0, upper=11.0)
    with pytest.raises(InvalidParameterError, match="finite"):
        Normal(lower=float("nan"))
    with pytest.raises(InvalidParameterError, match="finite"):
        Normal(upper=float("inf"))
    with pytest.raises(InvalidParameterError, match="finite"):
        Normal(lower="0.5")
    with pytest.raises(InvalidParameterError, match="between 0 and 1"):
        Normal().ppf(1.5)
    with pytest.raises(InvalidParameterError, match="numpy.random.Generator"):
        Normal().sample(np.random.RandomState(0), 5)
    with pytest.raises(InvalidParameterError, match="size"):
        Normal().sample(np.random.default_rng(0), -1)


@pytest.mark.parametrize(
    ("factory", "kwargs", "parameter"),
    [
        (Normal, {"sigma": 0}, "sigma"),
        (Uniform, {"low": 2, "high": 1}, "low"),
        (Triangular, {"left": 2, "mode": 1, "right": 3}, "mode"),
        (PERT, {"minimum": 2, "mode": 1, "maximum": 3}, "mode"),
        (PERT, {"minimum": 1, "mode": 2, "maximum": 1}, "minimum"),
        (Lognormal, {"sigma": 0}, "sigma"),
        (Beta, {"alpha": 0, "beta": 1}, "alpha"),
        (Gamma, {"shape": -1}, "shape"),
        (Weibull, {"shape": 1, "scale": 0}, "scale"),
        (Exponential, {"scale": -1}, "scale"),
    ],
)
def test_invalid_parameters_raise_typed_errors(factory, kwargs, parameter):
    with pytest.raises(InvalidParameterError, match=parameter):
        factory(**kwargs)


def test_distribution_specs_are_immutable_and_serializable():
    for distribution, _ in _reference_cases():
        with pytest.raises(FrozenInstanceError):
            distribution.lower = 0.0
        params = distribution.parameters
        params["unexpected"] = 1
        assert "unexpected" not in distribution.parameters

        data = distribution.to_dict()
        json.dumps(data)
        assert data["type"] == distribution.kind
        restored = distribution_from_dict(data)
        assert restored == distribution
        assert restored.to_dict() == data

    truncated = Normal(mu=1.0, sigma=2.0, lower=-1.0, upper=4.0)
    data = truncated.to_dict()
    assert data["truncation"] == {"lower": -1.0, "upper": 4.0}
    assert distribution_from_dict(data) == truncated
    assert Normal.from_dict(data) == truncated
    assert truncated.truncated(lower=-0.5, upper=4.0) == Normal(
        mu=1.0,
        sigma=2.0,
        lower=-0.5,
        upper=4.0,
    )
    assert truncated.truncated(lower=-0.5) == Normal(
        mu=1.0,
        sigma=2.0,
        lower=-0.5,
        upper=None,
    )

    with pytest.raises(InvalidParameterError, match="mapping"):
        distribution_from_dict([])
    with pytest.raises(InvalidParameterError, match="requires a string 'type'"):
        distribution_from_dict({"parameters": {}})
    with pytest.raises(UnknownDistributionError, match="Unknown distribution"):
        distribution_from_dict({"type": "missing"})
    with pytest.raises(UnknownDistributionError, match="Unknown distribution"):
        distribution_from_dict({"type": "missing", "parameters": {}, "truncation": {}})


def test_registry_unknown_and_plugin_hook():
    assert "normal" in available_distributions()
    assert "pert" in available_distributions()
    assert DISTRIBUTION_REGISTRY["normal"] is Normal

    with pytest.raises(UnknownDistributionError) as exc_info:
        get_distribution("not_registered")
    assert isinstance(exc_info.value, SkriskError)
    with pytest.raises(UnknownDistributionError, match="Unknown distribution"):
        distribution_from_dict({"type": "not_registered"})
    with pytest.raises(InvalidParameterError, match="Invalid parameters"):
        get_distribution("normal", {"bad": 1})
    with pytest.raises(InvalidParameterError, match="must be a mapping"):
        get_distribution("normal", parameters=["not", "a", "mapping"])

    register_distribution("test_custom_normal", Normal)
    custom = get_distribution("test_custom_normal", {"mu": 1.0, "sigma": 2.0})
    assert isinstance(custom, Normal)
    assert custom.mu == 1.0
    with pytest.raises(InvalidParameterError, match="already registered"):
        register_distribution("test_custom_normal", Normal)
    register_distribution("test_custom_normal", Normal, replace=True)

    class NotADistribution:
        pass

    with pytest.raises(InvalidParameterError, match="Distribution subclasses"):
        register_distribution("bad", NotADistribution)
    with pytest.raises(InvalidParameterError, match="non-empty"):
        register_distribution("", Normal)


def test_model_accepts_distribution_objects_and_registry_names():
    model = Model(seed=3, nsim=50)
    model.add_distribution(
        "normal",
        Normal(mu=10.0, sigma=2.0, lower=8.0, upper=12.0),
    )
    model.add_distribution(
        "pert",
        "pert",
        {"minimum": 0.0, "mode": 1.0, "maximum": 3.0},
    )
    model.add_output(
        "total",
        lambda normal, pert: normal + pert,
        ("normal", "pert"),
    )

    result = model.run(chunk_size=7)
    chunked = model.run(chunk_size=11)
    assert result["normal"].min() >= 8.0
    assert result["normal"].max() <= 12.0
    assert result["pert"].min() >= 0.0
    assert result["pert"].max() <= 3.0
    np.testing.assert_array_equal(result["total"], chunked["total"])
    assert result.node_metadata["normal"]["distribution"] == "normal"
    assert result.node_metadata["normal"]["truncation"] == {
        "lower": 8.0,
        "upper": 12.0,
    }
    assert result.node_metadata["pert"]["distribution"] == "pert"

    with pytest.raises(ModelValidationError, match="Parameters must be stored"):
        model.add_distribution(
            "bad",
            Normal(mu=0, sigma=1),
            {"mu": 1},
        )

    invalid = Model(seed=1, nsim=5)
    invalid.add_distribution(
        "bad",
        "pert",
        {"minimum": 3.0, "mode": 2.0, "maximum": 1.0},
    )
    report = invalid.validate()
    assert any(
        issue.code == "invalid_parameter" and issue.node == "bad"
        for issue in report.errors
    )
    with pytest.raises(InvalidParameterError):
        invalid.run()
