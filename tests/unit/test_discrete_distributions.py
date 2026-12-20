import json
import warnings

import numpy as np
import pytest
from scipy import stats
from skrisk import (
    Beta,
    Binomial,
    Categorical,
    DiscreteValues,
    Empirical,
    Geometric,
    Histogram,
    InvalidParameterError,
    Model,
    NegativeBinomial,
    Normal,
    Poisson,
    distribution_from_dict,
    get_distribution,
)


@pytest.mark.parametrize(
    ("distribution", "reference"),
    [
        (
            Binomial(n=10, p=0.3),
            stats.binom(n=10, p=0.3),
        ),
        (
            Poisson(lam=2.5),
            stats.poisson(mu=2.5),
        ),
        (
            NegativeBinomial(n=3, p=0.4),
            stats.nbinom(n=3, p=0.4),
        ),
        (
            Geometric(p=0.25),
            stats.geom(p=0.25),
        ),
    ],
)
def test_discrete_count_distributions_match_scipy(distribution, reference):
    assert distribution.mean() == pytest.approx(reference.mean(), rel=1e-9)
    assert distribution.variance() == pytest.approx(reference.var(), rel=1e-9)
    assert distribution.std() == pytest.approx(reference.std(), rel=1e-9)

    lower, upper = distribution.support()
    assert lower == pytest.approx(reference.support()[0])
    assert upper == pytest.approx(reference.support()[1])

    for q in (0.1, 0.5, 0.9):
        expected = reference.ppf(q)
        assert distribution.ppf(q) == pytest.approx(expected)
    for point in sorted({distribution.ppf(q) for q in (0.1, 0.5, 0.9)}):
        assert distribution.pdf(point) == pytest.approx(reference.pmf(point))
        assert distribution.pmf(point) == pytest.approx(reference.pmf(point))
        assert distribution.cdf(point) == pytest.approx(reference.cdf(point))

    first = distribution.sample(np.random.default_rng(7), 200)
    second = distribution.sample(np.random.default_rng(7), 200)
    np.testing.assert_array_equal(first, second)
    assert first.dtype == np.dtype(np.int64)
    assert first.shape == (200,)
    assert np.issubdtype(first.dtype, np.integer)
    assert first.min() >= lower
    assert np.all(first <= reference.support()[1])


def test_discrete_values_moments_pdf_cdf_ppf_and_dtype():
    distribution = DiscreteValues(
        values=[1, 2, 5],
        probabilities=[0.2, 0.5, 0.3],
    )
    assert distribution.mean() == pytest.approx(2.7)
    assert distribution.variance() == pytest.approx(
        0.2 * (1 - 2.7) ** 2 + 0.5 * (2 - 2.7) ** 2 + 0.3 * (5 - 2.7) ** 2
    )
    assert distribution.support() == pytest.approx((1.0, 5.0))
    assert distribution.pdf(2) == pytest.approx(0.5)
    assert distribution.pmf(2) == pytest.approx(0.5)
    assert distribution.pdf(3) == 0.0
    assert distribution.cdf(1) == pytest.approx(0.2)
    assert distribution.cdf(2) == pytest.approx(0.7)
    assert distribution.cdf(5) == pytest.approx(1.0)
    assert distribution.ppf(0.1) == 1
    assert distribution.ppf(0.3) == 2
    assert distribution.ppf(0.95) == 5
    np.testing.assert_array_equal(
        distribution.pdf(np.array([1, 2, 5])),
        np.array([0.2, 0.5, 0.3]),
    )
    np.testing.assert_array_equal(
        distribution.ppf(np.array([0.1, 0.5, 0.95])),
        np.array([1, 2, 5]),
    )

    sample = distribution.sample(np.random.default_rng(3), 300)
    assert sample.dtype == np.dtype(np.int64)
    assert set(sample).issubset({1, 2, 5})
    assert sample.mean() == pytest.approx(distribution.mean(), abs=0.35)
    assert distribution.sample(np.random.default_rng(0), 0).dtype == np.dtype(np.int64)

    float_distribution = DiscreteValues([0.5, 1.5], [0.4, 0.6])
    assert float_distribution.sample(np.random.default_rng(0), 5).dtype.kind == "f"
    uniform = DiscreteValues([10, 20], probabilities=None)
    np.testing.assert_allclose(uniform.probabilities, (0.5, 0.5))


def test_probability_vector_validation_and_normalization_warning():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        normalized = DiscreteValues([1, 2], [1, 3], normalize=True)
    assert normalized.probabilities == pytest.approx((0.25, 0.75))
    assert any("normalizing to 1" in str(item.message) for item in caught)
    assert issubclass(caught[0].category, UserWarning)

    with pytest.raises(InvalidParameterError, match="sum to 1"):
        DiscreteValues([1, 2], [0.2, 0.3])
    with pytest.raises(InvalidParameterError, match="non-negative"):
        DiscreteValues([1, 2], [-0.1, 1.1])
    with pytest.raises(InvalidParameterError, match="expected 2 probabilities"):
        DiscreteValues([1, 2], [1.0])
    with pytest.raises(InvalidParameterError, match="duplicates"):
        DiscreteValues([1, 1], [0.5, 0.5])
    with pytest.raises(InvalidParameterError, match="at least one value"):
        DiscreteValues([], [])
    with pytest.raises(InvalidParameterError, match="finite"):
        DiscreteValues([1, float("nan")], [0.5, 0.5])
    with pytest.raises(InvalidParameterError, match="positive finite sum"):
        DiscreteValues([1, 2], [0.0, 0.0])
    with pytest.raises(InvalidParameterError, match="real number"):
        DiscreteValues([1, 2], [True, 0.0])

    with pytest.raises(InvalidParameterError, match="truncation"):
        Binomial(10, 0.5, lower=2)
    with pytest.raises(InvalidParameterError, match="truncation"):
        DiscreteValues([1, 2], [0.5, 0.5], upper=2)


def test_categorical_labels_probabilities_sampling_moments_and_ordering():
    distribution = Categorical(
        labels=["low", "medium", "high"],
        probabilities=[0.2, 0.5, 0.3],
    )
    assert distribution.support() == ("low", "medium", "high")
    assert distribution.pdf("medium") == pytest.approx(0.5)
    assert distribution.pmf("missing") == 0.0
    assert distribution.pdf(["high", "missing"]) == pytest.approx(np.array([0.3, 0.0]))
    assert distribution.cdf("low") == pytest.approx(0.2)
    assert distribution.cdf("medium") == pytest.approx(0.7)
    assert distribution.cdf("high") == pytest.approx(1.0)
    assert distribution.ppf(0.0) == "low"
    assert distribution.ppf(0.3) == "medium"
    assert distribution.ppf(0.8) == "high"
    with pytest.raises(InvalidParameterError, match="unknown label"):
        distribution.cdf("unknown")
    with pytest.raises(InvalidParameterError, match="moments require numeric"):
        distribution.mean()
    with pytest.raises(InvalidParameterError, match="moments require numeric"):
        distribution.variance()

    sample = distribution.sample(np.random.default_rng(5), 500)
    assert set(sample).issubset({"low", "medium", "high"})
    assert sample.dtype.kind in {"U", "O"}
    assert (sample == "medium").mean() == pytest.approx(0.5, abs=0.08)
    np.testing.assert_array_equal(
        distribution.sample(np.random.default_rng(5), 500),
        sample,
    )
    assert distribution.sample(np.random.default_rng(0), 0).shape == (0,)

    numeric = Categorical(labels=[1, 2, 3], probabilities=[0.2, 0.5, 0.3])
    assert numeric.mean() == pytest.approx(2.1)
    assert numeric.sample(np.random.default_rng(1), 20).dtype == np.dtype(np.int64)

    boolean = Categorical(labels=[True, False], probabilities=[0.7, 0.3])
    assert boolean.mean() == pytest.approx(0.7)
    assert boolean.variance() == pytest.approx(0.7 * 0.3)
    assert boolean.sample(np.random.default_rng(1), 20).dtype == np.dtype(bool)

    with pytest.raises(InvalidParameterError, match="duplicates"):
        Categorical(["a", "a"], [0.5, 0.5])
    with pytest.raises(InvalidParameterError, match="at least one label"):
        Categorical([], [])
    with pytest.raises(InvalidParameterError, match="sum to 1"):
        Categorical(["a", "b"], [0.4, 0.4])
    with pytest.raises(InvalidParameterError, match="hashable"):
        Categorical([["a"], ["b"]], [0.5, 0.5])
    with pytest.raises(InvalidParameterError, match="truncation"):
        Categorical(["a", "b"], [0.5, 0.5], lower=0)


def test_empirical_distribution_moments_pdf_cdf_ppf_and_dtype():
    distribution = Empirical(samples=[1, 2, 2, 3])
    assert distribution.mean() == pytest.approx(2.0)
    assert distribution.variance() == pytest.approx(0.5)
    assert distribution.std() == pytest.approx(np.sqrt(0.5))
    assert distribution.support() == pytest.approx((1.0, 3.0))
    assert distribution.pdf(2) == pytest.approx(0.5)
    assert distribution.pmf(1.5) == 0.0
    assert distribution.cdf(2) == pytest.approx(0.75)
    assert distribution.cdf(3) == pytest.approx(1.0)
    assert distribution.ppf(0.25) == 1
    assert distribution.ppf(0.5) == 2
    assert distribution.ppf(0.9) == 3

    sample = distribution.sample(np.random.default_rng(4), 400)
    assert sample.dtype == np.dtype(np.int64)
    assert set(sample).issubset({1, 2, 3})
    assert sample.mean() == pytest.approx(2.0, abs=0.12)
    np.testing.assert_array_equal(
        sample,
        distribution.sample(np.random.default_rng(4), 400),
    )

    floats = Empirical(samples=[1.5, 2.5, 2.5])
    assert floats.sample(np.random.default_rng(1), 10).dtype.kind == "f"
    assert floats.mean() == pytest.approx((1.5 + 2.5 + 2.5) / 3)
    booleans = Empirical(samples=[True, False, True])
    assert booleans.sample(np.random.default_rng(1), 10).dtype == np.dtype(bool)

    with pytest.raises(InvalidParameterError, match="at least one value"):
        Empirical([])
    with pytest.raises(InvalidParameterError, match="real number"):
        Empirical(["a", "b"])
    with pytest.raises(InvalidParameterError, match="finite"):
        Empirical([1.0, float("inf")])
    with pytest.raises(InvalidParameterError, match="truncation"):
        Empirical([1, 2], lower=1)


def test_histogram_distribution_pdf_cdf_ppf_moments_and_sampling():
    distribution = Histogram(
        bin_edges=[0.0, 1.0, 3.0],
        probabilities=[0.25, 0.75],
    )
    assert distribution.support() == pytest.approx((0.0, 3.0))
    assert distribution.pdf(0.5) == pytest.approx(0.25)
    assert distribution.pdf(2.0) == pytest.approx(0.75 / 2.0)
    assert distribution.pdf(-1.0) == 0.0
    assert distribution.pdf(4.0) == 0.0
    assert distribution.cdf(0.0) == pytest.approx(0.0)
    assert distribution.cdf(1.0) == pytest.approx(0.25)
    assert distribution.cdf(2.0) == pytest.approx(0.625)
    assert distribution.cdf(3.0) == pytest.approx(1.0)
    assert distribution.ppf(0.0) == pytest.approx(0.0)
    assert distribution.ppf(0.25) == pytest.approx(1.0)
    assert distribution.ppf(0.625) == pytest.approx(2.0)
    assert distribution.ppf(1.0) == pytest.approx(3.0)

    expected_mean = 0.25 * 0.5 + 0.75 * 2.0
    assert distribution.mean() == pytest.approx(expected_mean)
    first_bin_var = 1.0**2 / 12.0
    second_bin_var = 2.0**2 / 12.0
    expected_second_moment = 0.25 * (0.5**2 + first_bin_var) + 0.75 * (
        2.0**2 + second_bin_var
    )
    assert distribution.variance() == pytest.approx(
        expected_second_moment - expected_mean**2
    )

    samples = distribution.sample(np.random.default_rng(12), 5000)
    np.testing.assert_array_equal(
        samples,
        distribution.sample(np.random.default_rng(12), 5000),
    )
    assert samples.dtype.kind == "f"
    assert samples.min() >= 0.0
    assert samples.max() <= 3.0
    assert samples.mean() == pytest.approx(expected_mean, abs=0.04)

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        counts = Histogram([0, 1, 2], [2, 3], normalize=True)
    assert counts.probabilities == pytest.approx((0.4, 0.6))
    assert any("normalizing to 1" in str(item.message) for item in caught)

    with pytest.raises(InvalidParameterError, match="sum to 1"):
        Histogram([0, 1, 2], [2, 3])
    with pytest.raises(InvalidParameterError, match="strictly increasing"):
        Histogram([0, 2, 2], [0.5, 0.5])
    with pytest.raises(InvalidParameterError, match="strictly increasing"):
        Histogram([0, 2, 1], [0.5, 0.5])
    with pytest.raises(InvalidParameterError, match="at least two edges"):
        Histogram([0], [1.0])
    with pytest.raises(InvalidParameterError, match="expected 2 probabilities"):
        Histogram([0, 1, 2], [1.0, 0.0, 0.0])
    with pytest.raises(InvalidParameterError, match="truncation"):
        Histogram([0, 1], [1.0], lower=0.0)


def test_new_discrete_distributions_serialize_roundtrip():
    distributions = [
        Binomial(n=10, p=0.3),
        Poisson(lam=2.5),
        NegativeBinomial(n=3, p=0.4),
        Geometric(p=0.25),
        DiscreteValues([1, 2, 5], [0.2, 0.5, 0.3]),
        Categorical(["low", "high"], [0.4, 0.6]),
        Categorical([True, False], [0.7, 0.3]),
        Empirical([1, 2, 2, 3]),
        Histogram([0.0, 1.0, 3.0], [0.25, 0.75]),
    ]
    for distribution in distributions:
        data = distribution.to_dict()
        json.dumps(data)
        restored = distribution_from_dict(data)
        assert restored == distribution
        assert restored.to_dict() == data
        assert restored.kind in {
            "binomial",
            "poisson",
            "negative_binomial",
            "geometric",
            "discrete",
            "categorical",
            "empirical",
            "histogram",
        }

    assert isinstance(get_distribution("binomial", {"n": 3, "p": 0.5}), Binomial)
    assert (
        "categorical"
        in __import__(
            "skrisk.distributions", fromlist=["available_distributions"]
        ).available_distributions()
    )


def test_discrete_and_categorical_outputs_integrate_with_model_results():
    model = Model(seed=3, nsim=120)
    model.add_distribution("counts", Binomial(n=5, p=0.4))
    model.add_distribution(
        "category",
        Categorical(labels=["a", "b"], probabilities=[0.3, 0.7]),
    )
    model.add_distribution("values", DiscreteValues([10, 20], [0.25, 0.75]))
    model.add_distribution("empirical", Empirical([1, 2, 2, 3]))
    model.add_distribution("hist", Histogram([0.0, 1.0, 3.0], [0.25, 0.75]))
    model.add_output(
        "total",
        lambda counts, values, empirical, hist: counts + values + empirical + hist,
        ("counts", "values", "empirical", "hist"),
    )
    model.add_output("category_out", lambda category: category, ("category",))

    result = model.run(chunk_size=17)
    chunked = model.run(chunk_size=11)

    assert result["counts"].dtype == np.dtype(np.int64)
    assert result["values"].dtype == np.dtype(np.int64)
    assert result["empirical"].dtype == np.dtype(np.int64)
    assert result["hist"].dtype.kind == "f"
    assert result["category"].dtype.kind in {"U", "O"}
    assert result["category_out"].dtype == result["category"].dtype
    assert result["total"].shape == (120,)
    np.testing.assert_array_equal(result["counts"], chunked["counts"])
    np.testing.assert_array_equal(result["total"], chunked["total"])
    np.testing.assert_array_equal(result["category_out"], chunked["category_out"])
    assert result.node_metadata["counts"]["distribution"] == "binomial"
    assert result.node_metadata["category"]["distribution"] == "categorical"

    # Also exercise registry-only string names through Model validation/engine.
    string_model = Model(seed=1, nsim=20)
    string_model.add_distribution(
        "category",
        "categorical",
        {"labels": ["x", "y"], "probabilities": [0.5, 0.5]},
    )
    string_model.add_output("out", lambda category: category, ("category",))
    string_result = string_model.run()
    assert set(string_result["out"]).issubset({"x", "y"})

    # Existing continuous distributions remain valid alongside the new specs.
    assert Normal().mean() == pytest.approx(0.0)
    assert Beta(2, 3).kind == "beta"
