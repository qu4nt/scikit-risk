import json
import math

import numpy as np
import pytest
from skrisk import (
    InvalidParameterError,
    Model,
    Normal,
    Triangular,
    Uniform,
    correlation_diagnostics,
    correlation_rng,
    correlation_seed_words,
    latent_correlation_from_spearman,
    spearman_correlation_matrix,
    validate_correlation_matrix,
)
from skrisk.correlations import CorrelationGroupSampler
from skrisk.rng import DistributionStream


def _assert_spearman_close(
    values: dict[str, np.ndarray],
    target: list[list[float]],
    *,
    tolerance: float,
) -> np.ndarray:
    achieved = spearman_correlation_matrix(values)
    target_array = np.asarray(target, dtype=float)
    off_diagonal = ~np.eye(target_array.shape[0], dtype=bool)
    np.testing.assert_allclose(
        achieved[off_diagonal],
        target_array[off_diagonal],
        atol=tolerance,
    )
    return achieved


def test_correlation_matrix_validation_accepts_valid_and_singular_matrices():
    valid = validate_correlation_matrix([[1.0, 0.2], [0.2, 1.0]])
    np.testing.assert_allclose(valid, [[1.0, 0.2], [0.2, 1.0]])

    singular = validate_correlation_matrix([[1.0, 1.0], [1.0, 1.0]])
    np.testing.assert_allclose(singular, [[1.0, 1.0], [1.0, 1.0]])
    negative_singular = validate_correlation_matrix([[1.0, -1.0], [-1.0, 1.0]])
    np.testing.assert_allclose(negative_singular, [[1.0, -1.0], [-1.0, 1.0]])

    with pytest.raises(InvalidParameterError, match="numeric"):
        validate_correlation_matrix([["a", "b"]])
    with pytest.raises(InvalidParameterError, match="dimensions"):
        validate_correlation_matrix([[1.0, 0.2]])
    with pytest.raises(InvalidParameterError, match="at least two"):
        validate_correlation_matrix([[1.0]])
    with pytest.raises(InvalidParameterError, match="finite"):
        validate_correlation_matrix([[1.0, math.nan], [math.nan, 1.0]])
    with pytest.raises(InvalidParameterError, match="symmetric"):
        validate_correlation_matrix([[1.0, 0.2], [0.3, 1.0]])
    with pytest.raises(InvalidParameterError, match="diagonal"):
        validate_correlation_matrix([[0.9, 0.2], [0.2, 1.0]])
    with pytest.raises(InvalidParameterError, match="between -1 and 1"):
        validate_correlation_matrix([[1.0, 1.2], [1.2, 1.0]])
    with pytest.raises(InvalidParameterError, match="positive semidefinite"):
        validate_correlation_matrix(
            [
                [1.0, 0.9, -0.9],
                [0.9, 1.0, 0.9],
                [-0.9, 0.9, 1.0],
            ]
        )


def test_model_validation_rejects_non_psd_overlapping_and_bad_matrices():
    model = Model(seed=1, nsim=20)
    for name in ("a", "b", "c"):
        model.add_distribution(name, "normal", {})
    model.add_output("total", lambda a, b, c: a + b + c, ("a", "b", "c"))
    model.set_correlations(
        ("a", "b", "c"),
        [
            [1.0, 0.9, -0.9],
            [0.9, 1.0, 0.9],
            [-0.9, 0.9, 1.0],
        ],
    )
    report = model.validate()
    issue = next(
        item
        for item in report.errors
        if item.code == "invalid_correlation"
        and "positive semidefinite" in item.message
    )
    assert "minimum eigenvalue" in issue.message
    with pytest.raises(InvalidParameterError, match="positive semidefinite"):
        model.run()

    overlapping = Model(seed=1, nsim=10)
    for name in ("a", "b", "c"):
        overlapping.add_distribution(name, "normal", {})
    overlapping.add_output("total", lambda a, b, c: a + b + c, ("a", "b", "c"))
    overlapping.set_correlations(("a", "b"), [[1.0, 0.2], [0.2, 1.0]])
    overlapping.set_correlations(("b", "c"), [[1.0, 0.3], [0.3, 1.0]])
    report = overlapping.validate()
    message = "\n".join(item.message for item in report.errors)
    assert "already participates in correlation[0]" in message
    assert "node 'b'" in message

    out_of_range = Model(seed=1, nsim=10)
    out_of_range.add_distribution("a", "normal", {})
    out_of_range.add_distribution("b", "normal", {})
    out_of_range.add_output("total", lambda a, b: a + b, ("a", "b"))
    out_of_range.set_correlations(("a", "b"), [[1.0, 1.2], [1.2, 1.0]])
    report = out_of_range.validate()
    assert any(
        item.code == "invalid_correlation" and "between -1 and 1" in item.message
        for item in report.errors
    )
    with pytest.raises(InvalidParameterError, match="between -1 and 1"):
        out_of_range.run()

    multiple_groups = Model(seed=4, nsim=100)
    multiple_groups.add_distribution("a", "normal", {})
    multiple_groups.add_distribution("b", "normal", {})
    multiple_groups.add_distribution("c", "normal", {})
    multiple_groups.add_distribution("d", "normal", {})
    multiple_groups.set_correlations(("a", "b"), [[1.0, 0.4], [0.4, 1.0]])
    multiple_groups.set_correlations(("c", "d"), [[1.0, -0.4], [-0.4, 1.0]])
    multiple_groups.add_output(
        "total",
        lambda a, b, c, d: a + b + c + d,
        ("a", "b", "c", "d"),
    )
    assert multiple_groups.validate().is_valid
    result = multiple_groups.run()
    assert len(result.correlation_diagnostics["groups"]) == 2


def test_gaussian_copula_continuous_reproduces_spearman_and_marginals():
    normal = Normal(mu=10.0, sigma=2.0)
    uniform = Uniform(low=-2.0, high=5.0)
    triangular = Triangular(left=-1.0, mode=1.0, right=4.0)
    target = [
        [1.0, 0.6, -0.3],
        [0.6, 1.0, 0.2],
        [-0.3, 0.2, 1.0],
    ]
    model = Model(seed=2026, nsim=6000)
    model.add_distribution("a", normal)
    model.add_distribution("b", uniform)
    model.add_distribution("c", triangular)
    model.set_correlations(("a", "b", "c"), target)
    model.add_output("total", lambda a, b, c: a + b + c, ("a", "b", "c"))

    result = model.run()
    _assert_spearman_close(
        {"a": result["a"], "b": result["b"], "c": result["c"]},
        target,
        tolerance=0.05,
    )

    for name, distribution in (
        ("a", normal),
        ("b", uniform),
        ("c", triangular),
    ):
        values = result[name]
        standard_error = distribution.std() / math.sqrt(len(values))
        assert values.mean() == pytest.approx(
            distribution.mean(), abs=4 * standard_error + 1e-9
        )
        assert values.std() == pytest.approx(
            distribution.std(), abs=4 * standard_error + 1e-9
        )
        lower, upper = distribution.support()
        assert values.min() >= lower
        assert values.max() <= upper
    for name, distribution in (
        ("b", uniform),
        ("c", triangular),
    ):
        empirical = np.quantile(result[name], [0.1, 0.5, 0.9])
        theoretical = distribution.ppf(np.array([0.1, 0.5, 0.9]))
        np.testing.assert_allclose(empirical, theoretical, atol=0.12)

    diagnostics = result.correlation_diagnostics
    assert diagnostics["sampler"] == "gaussian_copula"
    assert diagnostics["target_type"] == "spearman"
    group = diagnostics["groups"][0]
    assert group["nodes"] == ["a", "b", "c"]
    assert group["method"] == "gaussian_copula"
    assert group["target_type"] == "spearman"
    achieved = np.asarray(group["achieved"], dtype=float)
    np.testing.assert_allclose(group["target"], target)
    assert group["max_abs_error"] == pytest.approx(
        np.max(np.abs(achieved - np.asarray(target))),
        abs=1e-12,
    )
    assert group["max_abs_error"] <= 0.05
    assert result.run_config["correlation_sampler"] == "gaussian_copula"
    assert result.run_config["correlation_diagnostics"] == diagnostics
    json.dumps(diagnostics)


def test_legacy_continuous_distributions_use_gaussian_copula():
    model = Model(seed=17, nsim=5000)
    model.add_distribution("log", "lognormal", {"mean": 0.0, "sigma": 0.5})
    model.add_distribution("exp", "exponential", {"scale": 2.0})
    model.add_distribution("uni", "uniform", {"low": 3.0, "high": 8.0})
    target = [
        [1.0, 0.5, -0.2],
        [0.5, 1.0, 0.3],
        [-0.2, 0.3, 1.0],
    ]
    model.set_correlations(("log", "exp", "uni"), target)
    model.add_output(
        "sum", lambda log, exp, uni: log + exp + uni, ("log", "exp", "uni")
    )

    result = model.run()
    _assert_spearman_close(
        {"log": result["log"], "exp": result["exp"], "uni": result["uni"]},
        target,
        tolerance=0.06,
    )
    assert np.median(result["log"]) == pytest.approx(1.0, abs=0.05)
    assert result["exp"].mean() == pytest.approx(2.0, abs=0.15)
    assert result["uni"].mean() == pytest.approx(5.5, abs=0.12)
    assert result["uni"].min() >= 3.0
    assert result["uni"].max() <= 8.0
    assert result["exp"].min() >= 0.0


def test_iman_conover_discrete_reproduces_rank_correlation_and_marginals():
    target = [[1.0, 0.55], [0.55, 1.0]]
    model = Model(seed=31, nsim=4096)
    model.add_distribution("binom", "binomial", {"n": 20, "p": 0.5})
    model.add_distribution("poisson", "poisson", {"lam": 4.0})
    model.set_correlations(("binom", "poisson"), target)
    model.add_output(
        "total", lambda binom, poisson: binom + poisson, ("binom", "poisson")
    )

    result = model.run()
    achieved = _assert_spearman_close(
        {"binom": result["binom"], "poisson": result["poisson"]},
        target,
        tolerance=0.06,
    )
    assert achieved[0, 1] > 0.45
    assert result["binom"].dtype == np.dtype(np.int64)
    assert result["poisson"].dtype == np.dtype(np.int64)
    assert result["binom"].min() >= 0
    assert result["binom"].max() <= 20
    assert result["binom"].mean() == pytest.approx(10.0, abs=0.3)
    assert result["binom"].std() == pytest.approx(math.sqrt(5.0), abs=0.2)
    assert result["poisson"].mean() == pytest.approx(4.0, abs=0.2)
    assert result["poisson"].std() == pytest.approx(2.0, abs=0.15)

    # The marginal sample multiset is preserved by rank reordering.
    for name, distribution, parameters in (
        ("binom", "binomial", {"n": 20, "p": 0.5}),
        ("poisson", "poisson", {"lam": 4.0}),
    ):
        independent = DistributionStream(
            31,
            name,
            distribution,
            parameters,
        ).sample(0, 4096)
        np.testing.assert_array_equal(
            np.sort(result[name]),
            np.sort(independent),
        )

    diagnostics = result.correlation_diagnostics
    assert diagnostics["sampler"] == "iman_conover"
    assert diagnostics["groups"][0]["method"] == "iman_conover"
    assert diagnostics["groups"][0]["max_abs_error"] <= 0.06


def test_mixed_and_categorical_correlated_groups_preserve_dtypes():
    model = Model(seed=53, nsim=3000)
    model.add_distribution("normal", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_distribution(
        "category",
        "categorical",
        {
            "labels": ["low", "mid", "high"],
            "probabilities": [0.2, 0.5, 0.3],
        },
    )
    model.add_distribution("count", "binomial", {"n": 10, "p": 0.4})
    target = [
        [1.0, 0.5, 0.6],
        [0.5, 1.0, 0.4],
        [0.6, 0.4, 1.0],
    ]
    model.set_correlations(("normal", "category", "count"), target)
    model.add_output(
        "out",
        lambda normal, count: normal + count,
        ("normal", "count"),
    )

    result = model.run()
    assert result["category"].dtype.kind in {"U", "O"}
    assert set(result["category"]).issubset({"low", "mid", "high"})
    assert result["count"].dtype == np.dtype(np.int64)
    assert result["normal"].dtype.kind == "f"
    diagnostics = result.correlation_diagnostics
    assert diagnostics["sampler"] == "gaussian_copula+iman_conover"
    assert diagnostics["groups"][0]["method"] == "gaussian_copula+iman_conover"
    assert result["normal"].mean() == pytest.approx(0.0, abs=0.12)
    assert result["count"].mean() == pytest.approx(4.0, abs=0.25)
    counts = {
        label: int(np.sum(result["category"] == label))
        for label in ("low", "mid", "high")
    }
    assert 0.15 <= counts["low"] / 3000 <= 0.25
    assert 0.44 <= counts["mid"] / 3000 <= 0.56
    assert 0.25 <= counts["high"] / 3000 <= 0.35
    assert result["out"].shape == (3000,)


def test_singular_positive_semidefinite_correlation_matrices():
    same = Model(seed=19, nsim=2000)
    same.add_distribution("a", "normal", {"loc": 0.0, "scale": 1.0})
    same.add_distribution("b", "normal", {"loc": 0.0, "scale": 1.0})
    same.set_correlations(("a", "b"), [[1.0, 1.0], [1.0, 1.0]])
    same.add_output("sum", lambda a, b: a + b, ("a", "b"))
    same_result = same.run()
    np.testing.assert_array_equal(same_result["a"], same_result["b"])
    assert same_result.correlation_diagnostics["groups"][0]["achieved"][0][
        1
    ] == pytest.approx(1.0)

    opposite = Model(seed=19, nsim=2000)
    opposite.add_distribution("a", "normal", {"loc": 0.0, "scale": 1.0})
    opposite.add_distribution("b", "normal", {"loc": 0.0, "scale": 1.0})
    opposite.set_correlations(("a", "b"), [[1.0, -1.0], [-1.0, 1.0]])
    opposite.add_output("sum", lambda a, b: a + b, ("a", "b"))
    opposite_result = opposite.run()
    np.testing.assert_allclose(opposite_result["a"], -opposite_result["b"], atol=1e-12)
    assert opposite_result.correlation_diagnostics["groups"][0]["achieved"][0][
        1
    ] == pytest.approx(-1.0)


def test_correlated_sampling_is_deterministic_chunk_prefix_and_unrelated_safe():
    def build(seed=77, nsim=2600, extra=False, reverse=False):
        model = Model(seed=seed, nsim=nsim)
        distributions = [
            ("a", "normal", {"loc": 1.0, "scale": 2.0}),
            ("b", "binomial", {"n": 8, "p": 0.3}),
            ("c", "normal", {"loc": -2.0, "scale": 0.5}),
        ]
        if extra:
            distributions.append(("unrelated", "normal", {"loc": 0.0, "scale": 1.0}))
        if reverse:
            distributions.reverse()
        for name, distribution, parameters in distributions:
            model.add_distribution(name, distribution, parameters)
        model.set_correlations(
            ("a", "b", "c"),
            [
                [1.0, 0.4, -0.2],
                [0.4, 1.0, 0.1],
                [-0.2, 0.1, 1.0],
            ],
        )
        model.add_output("total", lambda a, b, c: a + b + c, ("a", "b", "c"))
        return model

    model = build()
    baseline = model.run()
    for chunk_size in (1, 37, 500, 2600, 5000):
        chunked = model.run(chunk_size=chunk_size)
        for node in baseline:
            np.testing.assert_array_equal(chunked[node], baseline[node])
        assert chunked.correlation_diagnostics == baseline.correlation_diagnostics
    repeated = model.run()
    for node in baseline:
        np.testing.assert_array_equal(repeated[node], baseline[node])

    shorter = model.run(nsim=1500)
    for node in baseline:
        np.testing.assert_array_equal(shorter[node], baseline[node][:1500])

    other_seed = model.run(seed=78)
    assert not np.allclose(other_seed["a"], baseline["a"])

    replayed = model.replay(baseline)
    for node in baseline:
        np.testing.assert_array_equal(replayed[node], baseline[node])

    with_extra = build(extra=True).run()
    reordered = build(reverse=True).run()
    for node in ("a", "b", "c", "total"):
        np.testing.assert_array_equal(baseline[node], with_extra[node])
        np.testing.assert_array_equal(baseline[node], reordered[node])


def test_correlation_rng_and_spearman_diagnostics_helpers():
    words = correlation_seed_words(42, ("a", "b"))
    assert words == correlation_seed_words(42, ("a", "b"))
    assert len(words) == 8
    assert words != correlation_seed_words(43, ("a", "b"))
    assert words != correlation_seed_words(42, ("b", "a"))
    assert words != correlation_seed_words(42, ("a", "c"))

    first = correlation_rng(7, ("a", "b")).normal(size=5)
    second = correlation_rng(7, ("a", "b")).normal(size=5)
    other_block = correlation_rng(7, ("a", "b"), block_index=1).normal(size=5)
    other_group = correlation_rng(7, ("a", "c")).normal(size=5)
    np.testing.assert_array_equal(first, second)
    assert not np.allclose(first, other_block)
    assert not np.allclose(first, other_group)

    with pytest.raises(InvalidParameterError, match="at least two"):
        correlation_seed_words(42, ("a",))
    with pytest.raises(InvalidParameterError, match="non-empty node names"):
        correlation_seed_words(42, ("a", ""))
    with pytest.raises(InvalidParameterError, match="sequence"):
        correlation_seed_words(42, "ab")
    with pytest.raises(InvalidParameterError, match="block_index"):
        correlation_rng(42, ("a", "b"), block_index=-1)

    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    y = np.array([2.0, 4.0, 6.0, 8.0, 10.0])
    z = np.array([5.0, 4.0, 3.0, 2.0, 1.0])
    matrix = spearman_correlation_matrix({"x": x, "y": y, "z": z})
    np.testing.assert_allclose(
        matrix,
        [[1.0, 1.0, -1.0], [1.0, 1.0, -1.0], [-1.0, -1.0, 1.0]],
    )
    np.testing.assert_allclose(
        spearman_correlation_matrix(np.column_stack([x, y, z])),
        matrix,
    )
    np.testing.assert_allclose(
        spearman_correlation_matrix([x, y, z]),
        matrix,
    )
    constant = spearman_correlation_matrix({"x": x, "const": np.ones(5)})
    assert constant[0, 0] == 1.0
    assert math.isnan(constant[0, 1])

    with pytest.raises(InvalidParameterError, match="equal sample lengths"):
        spearman_correlation_matrix({"a": [1, 2], "b": [1, 2, 3]})
    with pytest.raises(InvalidParameterError, match="at least one variable"):
        spearman_correlation_matrix({})
    with pytest.raises(InvalidParameterError, match="mapping, sequence"):
        spearman_correlation_matrix(123)

    latent = latent_correlation_from_spearman([[1.0, 0.6], [0.6, 1.0]])
    assert latent[0, 1] == pytest.approx(2.0 * math.sin(math.pi * 0.6 / 6.0))
    latent_neg = latent_correlation_from_spearman([[1.0, -0.6], [-0.6, 1.0]])
    assert latent_neg[0, 1] == pytest.approx(-latent[0, 1])
    assert np.linalg.eigvalsh(latent).min() >= -1e-10

    diagnostics = correlation_diagnostics(
        ("x", "y"),
        [[1.0, 1.0], [1.0, 1.0]],
        {"x": x, "y": y},
        method="test",
    )
    assert diagnostics["nodes"] == ["x", "y"]
    assert diagnostics["method"] == "test"
    assert diagnostics["target_type"] == "spearman"
    assert diagnostics["max_abs_error"] == pytest.approx(0.0)
    json.dumps(diagnostics)


def test_correlation_group_sampler_direct_api():
    streams = {
        "a": DistributionStream(1, "a", "normal", {"loc": 0.0, "scale": 1.0}),
        "b": DistributionStream(1, "b", "normal", {"loc": 0.0, "scale": 1.0}),
    }
    group = CorrelationGroupSampler(
        1,
        ("a", "b"),
        [[1.0, 0.5], [0.5, 1.0]],
        {
            "a": ("normal", {"loc": 0.0, "scale": 1.0}),
            "b": ("normal", {"loc": 0.0, "scale": 1.0}),
        },
        streams,
        block_size=64,
    )
    assert group.method == "gaussian_copula"
    chunk = group.sample_chunk(0, 40)
    np.testing.assert_array_equal(chunk["a"], group.sample("a", 0, 40))
    np.testing.assert_array_equal(chunk["b"], group.sample("b", 0, 40))
    assert group.sample_chunk(10, 10)["a"].size == 0
    with pytest.raises(InvalidParameterError, match="not part of this"):
        group.sample("missing", 0, 1)
    with pytest.raises(InvalidParameterError, match="indices"):
        group.sample_chunk(-1, 1)
    with pytest.raises(InvalidParameterError, match="distinct node names"):
        CorrelationGroupSampler(1, ("a", "a"), [[1.0, 0.0], [0.0, 1.0]], {}, {})
    with pytest.raises(InvalidParameterError, match="Missing distribution"):
        CorrelationGroupSampler(
            1,
            ("a", "b"),
            [[1.0, 0.0], [0.0, 1.0]],
            {},
            streams,
        )
    with pytest.raises(InvalidParameterError, match="Missing marginal stream"):
        CorrelationGroupSampler(
            1,
            ("a", "b"),
            [[1.0, 0.0], [0.0, 1.0]],
            {
                "a": ("normal", {"loc": 0.0, "scale": 1.0}),
                "b": ("normal", {"loc": 0.0, "scale": 1.0}),
            },
            {"a": streams["a"]},
        )
