import json
import math

import numpy as np
import pytest
from skrisk import (
    SAMPLING_METHODS,
    Binomial,
    Categorical,
    Histogram,
    InvalidParameterError,
    Model,
    Normal,
    Sampler,
    Uniform,
    get_sampler,
    inverse_cdf_transform,
    list_sampling_methods,
    normalize_sampler,
    normalize_sampling_method,
    sampling_rng,
    sampling_seed_words,
    spearman_correlation_matrix,
)
from skrisk.sampling import (
    _legacy_scipy_reference,
    sample_correlated_group,
)


def _mixed_model(seed=123, nsim=97, reverse=False, extra=False):
    model = Model(seed=seed, nsim=nsim)
    entries = [
        ("x1", Normal(mu=10.0, sigma=2.0)),
        ("x2", "uniform", {"low": -1.0, "high": 1.0}),
        ("x3", "binomial", {"n": 4, "p": 0.4}),
    ]
    if extra:
        entries.append(("unrelated", "normal", {"loc": 0.0, "scale": 1.0}))
    if reverse:
        entries.reverse()
    for name, distribution, *rest in entries:
        if rest:
            model.add_distribution(name, distribution, rest[0])
        else:
            model.add_distribution(name, distribution)
    model.add_output_formula("total", "x1 + x2 + x3")
    return model


def test_sampling_method_normalization_and_sampler_configuration():
    assert list_sampling_methods() == SAMPLING_METHODS
    assert SAMPLING_METHODS == ("monte_carlo", "latin_hypercube", "sobol", "halton")
    for alias, expected in (
        ("mc", "monte_carlo"),
        ("Monte-Carlo", "monte_carlo"),
        ("random", "monte_carlo"),
        ("lhs", "latin_hypercube"),
        ("Latin Hypercube", "latin_hypercube"),
        ("sobol", "sobol"),
        ("Scrambled-Sobol", "sobol"),
        ("randomized_qmc", "sobol"),
        ("qmc", "sobol"),
        ("halton", "halton"),
        ("scrambled halton", "halton"),
        (Sampler("lhs"), "latin_hypercube"),
    ):
        assert normalize_sampling_method(alias) == expected

    for bad in (None, "", " ", "unknown", 42, True):
        with pytest.raises(InvalidParameterError):
            normalize_sampling_method(bad)

    mc = get_sampler("mc")
    assert isinstance(mc, Sampler)
    assert mc.method == "monte_carlo"
    assert mc.is_monte_carlo is True
    assert mc.is_qmc is False
    assert mc.randomized is True
    assert mc.to_dict() == {"method": "monte_carlo"}

    lhs = get_sampler("lhs")
    assert lhs.method == "latin_hypercube"
    assert lhs.to_dict() == {
        "method": "latin_hypercube",
        "stratified": True,
        "randomized": True,
    }

    sobol = get_sampler("scrambled_sobol")
    assert sobol.method == "sobol"
    assert sobol.is_qmc is True
    assert sobol.scramble is True
    assert sobol.to_dict() == {
        "method": "sobol",
        "scramble": True,
        "randomized": True,
    }

    unscrambled = get_sampler("sobol", scramble=False)
    assert unscrambled.scramble is False
    assert unscrambled.randomized is False
    assert unscrambled.to_dict() == {
        "method": "sobol",
        "scramble": False,
        "randomized": False,
    }
    assert get_sampler(unscrambled) is unscrambled
    assert get_sampler(unscrambled, scramble=True) is unscrambled
    assert get_sampler(unscrambled, scramble=False).scramble is False

    assert normalize_sampler(None) == Sampler()
    assert normalize_sampler("lhs") == Sampler("latin_hypercube")
    assert normalize_sampler({"method": "halton", "scramble": False}) == Sampler(
        "halton", scramble=False
    )
    assert normalize_sampler({"sampling_method": "mc"}) == Sampler("monte_carlo")
    assert normalize_sampler(sobol) is sobol

    with pytest.raises(InvalidParameterError, match="Unknown sampler"):
        normalize_sampler({"method": "sobol", "unexpected": True})
    with pytest.raises(InvalidParameterError, match="sampling must be"):
        normalize_sampler(123)
    with pytest.raises(InvalidParameterError, match="scramble must be a boolean"):
        Sampler("sobol", scramble="yes")  # type: ignore[arg-type]


def test_sampling_stream_helpers_are_deterministic_and_domain_separated():
    words = sampling_seed_words(42, "latin_hypercube", "node")
    assert words == sampling_seed_words(42, "latin_hypercube", "node")
    assert len(words) == 8
    assert words != sampling_seed_words(43, "latin_hypercube", "node")
    assert words != sampling_seed_words(42, "sobol", "node")
    assert words != sampling_seed_words(42, "latin_hypercube", "other")

    first = sampling_rng(42, "sobol", "design").random(10)
    second = sampling_rng(42, "sobol", "design").random(10)
    other = sampling_rng(42, "sobol", "other").random(10)
    np.testing.assert_array_equal(first, second)
    assert not np.allclose(first, other)
    with pytest.raises(InvalidParameterError, match="non-empty string"):
        sampling_seed_words(42, "", "x")
    with pytest.raises(InvalidParameterError, match="identifier must be a string"):
        sampling_seed_words(42, "sobol", 1)  # type: ignore[arg-type]


def test_lhs_and_qmc_runs_reproducible_chunk_consistent_and_metadata():
    model = _mixed_model(seed=123, nsim=97)
    for method, canonical in (
        ("mc", "monte_carlo"),
        ("lhs", "latin_hypercube"),
        ("sobol", "sobol"),
        ("halton", "halton"),
    ):
        baseline = model.run(sampling=method)
        assert baseline.run_config["sampling_method"] == canonical
        assert baseline.sampling_method == canonical
        assert baseline.run_config["sampling"]["method"] == canonical
        assert baseline.run_manifest()["sampling_method"] == canonical
        assert baseline.run_manifest()["sampler"] == canonical
        assert model.export_rng_info(sampling=method)["sampling_method"] == canonical
        assert baseline["x3"].dtype.kind in "iu"
        assert model.run(sampling=method).run_config["sampling_method"] == canonical

        repeated = model.run(sampling=method)
        for node in baseline:
            np.testing.assert_array_equal(repeated[node], baseline[node])
        for chunk_size in (1, 7, 31, 97, 500):
            chunked = model.run(sampling=method, chunk_size=chunk_size)
            assert chunked.run_config["chunk_size"] == min(chunk_size, 97)
            for node in baseline:
                np.testing.assert_array_equal(chunked[node], baseline[node])

        different = model.run(seed=124, sampling=method)
        assert not np.array_equal(different["x1"], baseline["x1"])

        payload = baseline.run_manifest()
        encoded = json.dumps(payload)
        assert json.loads(encoded)["sampling_method"] == canonical


def test_lhs_and_qmc_are_declaration_order_invariant_and_lhs_node_independent():
    base = _mixed_model(seed=77, nsim=111)
    reordered = _mixed_model(seed=77, nsim=111, reverse=True)
    extra = _mixed_model(seed=77, nsim=111, extra=True)
    for method in ("lhs", "sobol", "halton"):
        first = base.run(sampling=method)
        second = reordered.run(sampling=method)
        for node in ("x1", "x2", "x3", "total"):
            np.testing.assert_array_equal(first[node], second[node])

    # LHS stores each node's stream independently, so unrelated nodes do not
    # alter existing node samples.
    lhs_base = base.run(sampling="lhs")
    lhs_extra = extra.run(sampling="lhs")
    for node in ("x1", "x2", "x3", "total"):
        np.testing.assert_array_equal(lhs_base[node], lhs_extra[node])


def test_lhs_stratification_and_qmc_sample_matrix_properties():
    nsim = 64
    model = Model(seed=9, nsim=nsim)
    model.add_distribution("u", Uniform(low=0.0, high=1.0))
    model.add_output_formula("y", "u")
    lhs = model.run(sampling="lhs")
    strata = np.floor(lhs["u"] * nsim).astype(int)
    np.testing.assert_array_equal(np.sort(strata), np.arange(nsim))
    assert lhs["u"].min() >= 0.0
    assert lhs["u"].max() <= 1.0

    for method in ("monte_carlo", "latin_hypercube", "sobol", "halton"):
        sampler = Sampler(method)
        points = sampler.sample_unit_hypercube(3, nsim, 123, identifier="test")
        assert points.shape == (nsim, 3)
        assert points.dtype == float
        assert np.all((points >= 0.0) & (points <= 1.0))
        np.testing.assert_array_equal(
            points,
            sampler.sample_unit_hypercube(3, nsim, 123, identifier="test"),
        )
        assert not np.allclose(
            points,
            sampler.sample_unit_hypercube(3, nsim, 124, identifier="test"),
        )
        with pytest.raises(InvalidParameterError, match="dimensions"):
            sampler.sample_unit_hypercube(0, nsim, 123)
        with pytest.raises(InvalidParameterError, match="nsim"):
            sampler.sample_unit_hypercube(2, 0, 123)

    sobol = Sampler("sobol")
    assert sobol.sample_unit_hypercube(2, 17, 5).shape == (17, 2)
    halton = Sampler("halton", scramble=False)
    assert halton.sample_unit_hypercube(2, 17, 5).shape == (17, 2)

    with pytest.raises(InvalidParameterError, match="non-empty strings"):
        sobol.sample_uniforms(["a", ""], 5, 1)
    with pytest.raises(InvalidParameterError, match="unique"):
        sobol.sample_uniforms(["a", "a"], 5, 1)
    with pytest.raises(InvalidParameterError, match="sequence"):
        sobol.sample_uniforms(1, 5, 1)  # type: ignore[arg-type]
    assert sobol.sample_uniforms([], 5, 1) == {}


def test_inverse_cdf_transform_supports_distribution_objects_and_legacy_names():
    uniforms = np.linspace(0.05, 0.95, 11)
    categorical = Categorical(labels=["a", "b"], probabilities=[0.4, 0.6])
    values = inverse_cdf_transform(categorical, {}, uniforms)
    assert set(values).issubset({"a", "b"})
    assert values.dtype.kind in "OUS"

    histogram = Histogram(bin_edges=[0.0, 1.0, 3.0], probabilities=[0.25, 0.75])
    values = inverse_cdf_transform(histogram, {}, uniforms)
    assert np.all((values >= 0.0) & (values <= 3.0))
    assert values.dtype == float

    truncated = Normal(mu=0.0, sigma=1.0, lower=-1.0, upper=1.0)
    values = inverse_cdf_transform(truncated, {}, uniforms)
    assert np.all((values >= -1.0) & (values <= 1.0))

    negative_binomial = inverse_cdf_transform(
        "negative_binomial", {"n": 3, "p": 0.3}, uniforms
    )
    assert negative_binomial.dtype == np.int64
    assert np.all(negative_binomial >= 0)
    normal_values = inverse_cdf_transform("normal", {}, uniforms)
    assert np.all(np.isfinite(normal_values))
    degenerate = inverse_cdf_transform("uniform", {"low": 2.0, "high": 2.0}, uniforms)
    np.testing.assert_array_equal(degenerate, np.full(uniforms.shape, 2.0))

    with pytest.raises(InvalidParameterError, match="inverse-CDF"):
        inverse_cdf_transform("totally_unknown", {}, uniforms)
    with pytest.raises(InvalidParameterError, match="Unsupported distribution"):
        inverse_cdf_transform(123, {}, uniforms)
    assert _legacy_scipy_reference("totally_unknown", {}) == (None, False)


def test_sampling_works_for_discrete_categorical_and_legacy_distributions():
    model = Model(seed=31, nsim=80)
    model.add_distribution("normal", Normal(mu=1.0, sigma=0.5, lower=0.2, upper=2.0))
    model.add_distribution("uniform", Uniform(low=-1.0, high=1.0))
    model.add_distribution("binomial", Binomial(n=5, p=0.4))
    model.add_distribution("hist", Histogram([0.0, 1.0, 2.0], [0.3, 0.7]))
    model.add_distribution("gamma", "gamma", {"shape": 2.0, "scale": 1.5})
    model.add_output_formula("total", "normal + uniform + binomial + hist + gamma")
    for method in ("lhs", "sobol", "halton"):
        result = model.run(sampling=method)
        assert result["binomial"].dtype.kind in "iu"
        assert result["binomial"].min() >= 0
        assert result["binomial"].max() <= 5
        assert result["normal"].min() >= 0.2
        assert result["normal"].max() <= 2.0
        assert result["hist"].min() >= 0.0
        assert result["hist"].max() <= 2.0
        assert result["gamma"].min() > 0.0
        assert np.all(np.isfinite(result["total"]))

    categorical = Model(seed=3, nsim=40)
    categorical.add_distribution(
        "choice", Categorical(labels=["red", "green"], probabilities=[0.5, 0.5])
    )
    categorical.add_output_formula("label", "choice")
    for method in ("lhs", "sobol", "halton"):
        result = categorical.run(sampling=method)
        assert set(result["label"]).issubset({"red", "green"})
        assert result["choice"].dtype.kind in "OUS"


def test_sampling_with_correlations_preserves_ranks_and_diagnostics():
    target = [
        [1.0, 0.6, -0.3],
        [0.6, 1.0, 0.2],
        [-0.3, 0.2, 1.0],
    ]
    model = Model(seed=2026, nsim=1200)
    model.add_distribution("a", Normal(mu=0.0, sigma=1.0))
    model.add_distribution("b", Uniform(low=-2.0, high=3.0))
    model.add_distribution("c", "binomial", {"n": 10, "p": 0.4})
    model.set_correlations(("a", "b", "c"), target)
    model.add_output_formula("total", "a + b + c")
    for method, canonical in (
        ("lhs", "latin_hypercube"),
        ("sobol", "sobol"),
        ("halton", "halton"),
    ):
        baseline = model.run(sampling=method)
        chunked = model.run(sampling=method, chunk_size=137)
        for node in baseline:
            np.testing.assert_array_equal(baseline[node], chunked[node])
        assert baseline.run_config["correlation_sampler"] == (
            "gaussian_copula+iman_conover"
        )
        assert baseline.run_config["correlation_sampling_method"] == canonical
        assert baseline.correlation_diagnostics["sampling_method"] == canonical
        achieved = spearman_correlation_matrix(
            {"a": baseline["a"], "b": baseline["b"], "c": baseline["c"]}
        )
        target_array = np.asarray(target, dtype=float)
        off_diagonal = ~np.eye(3, dtype=bool)
        np.testing.assert_allclose(
            achieved[off_diagonal],
            target_array[off_diagonal],
            atol=0.06,
        )

    sampler = Sampler("lhs")
    samples, label = sample_correlated_group(
        sampler,
        123,
        ("x", "y"),
        [[1.0, 0.5], [0.5, 1.0]],
        {
            "x": (Normal(0.0, 1.0), {}),
            "y": (Uniform(-1.0, 1.0), {}),
        },
        200,
    )
    assert label == "gaussian_copula"
    assert set(samples) == {"x", "y"}
    assert len(samples["x"]) == len(samples["y"]) == 200


def test_sampling_accuracy_improvement_benchmark():
    exact_mean = ((math.exp(0.5) - 1.0) / 0.5) ** 3
    model_cache = {}

    def build(seed, nsim=512):
        key = (seed, nsim)
        if key not in model_cache:
            model = Model(seed=seed, nsim=nsim)
            for name in ("x1", "x2", "x3"):
                model.add_distribution(name, Uniform(low=0.0, high=1.0))
            model.add_output_formula("y", "exp(0.5 * (x1 + x2 + x3))")
            model_cache[key] = model
        return model_cache[key]

    errors = {method: [] for method in SAMPLING_METHODS}
    for seed in range(8):
        for method in SAMPLING_METHODS:
            result = build(seed).run(sampling=method)
            errors[method].append(abs(float(np.mean(result["y"])) - exact_mean))
    mean_errors = {method: float(np.mean(values)) for method, values in errors.items()}
    assert mean_errors["monte_carlo"] > 0.005
    assert mean_errors["latin_hypercube"] < 0.5 * mean_errors["monte_carlo"]
    assert mean_errors["sobol"] < 0.25 * mean_errors["monte_carlo"]
    assert mean_errors["halton"] < 0.5 * mean_errors["monte_carlo"]
    assert mean_errors["sobol"] < mean_errors["latin_hypercube"]


def test_model_default_sampling_override_export_replay_and_manifest():
    model = Model(seed=17, nsim=60, sampling="lhs")
    assert isinstance(model.sampler, Sampler)
    assert model.sampling == "latin_hypercube"
    model.add_distribution("x", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_output_formula("y", "x * 2")

    default_result = model.run()
    explicit_result = model.run(sampling="lhs")
    for node in default_result:
        np.testing.assert_array_equal(default_result[node], explicit_result[node])
    assert default_result.run_config["sampling_method"] == "latin_hypercube"
    assert default_result.run_manifest()["sampling"]["method"] == "latin_hypercube"

    override = model.run(sampling="mc")
    assert override.run_config["sampling_method"] == "monte_carlo"
    assert not np.array_equal(override["x"], default_result["x"])

    info = model.export_rng_info()
    assert info["sampling_method"] == "latin_hypercube"
    assert info["sampling"] == Sampler("lhs").to_dict()
    json.dumps(info)
    replayed = model.replay(info)
    for node in default_result:
        np.testing.assert_array_equal(default_result[node], replayed[node])
    replayed_result = model.replay(default_result)
    for node in default_result:
        np.testing.assert_array_equal(default_result[node], replayed_result[node])

    qmc_model = Model(seed=5, nsim=32, sampling=Sampler("sobol", scramble=False))
    qmc_model.add_distribution("x", Uniform(low=0.0, high=1.0))
    qmc_model.add_output_formula("y", "x")
    qmc_result = qmc_model.run()
    assert qmc_result.run_config["sampling"]["scramble"] is False
    assert qmc_model.export_rng_info()["sampling"]["scramble"] is False
    qmc_replayed = qmc_model.replay(qmc_result.run_manifest())
    for node in qmc_result:
        np.testing.assert_array_equal(qmc_result[node], qmc_replayed[node])
    with pytest.raises(InvalidParameterError, match="scramble must be a boolean"):
        Sampler("sobol", scramble=1)  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="Unknown sampling method"):
        Model(sampling="not-a-method")


def test_explicit_distribution_samples_and_validation_errors():
    model = Model(seed=1, nsim=4)
    model.add_distribution("x", "normal", {})
    model.add_distribution("y", "uniform", {"low": 0.0, "high": 1.0})
    model.add_output_formula("total", "x + y")
    samples = {
        "x": np.array([1.0, 2.0, 3.0, 4.0]),
        "y": np.array([10.0, 20.0, 30.0, 40.0]),
    }
    result = model.run(distribution_samples=samples, chunk_size=2)
    np.testing.assert_allclose(result["total"], [11.0, 22.0, 33.0, 44.0])
    assert result.run_config["sampling_method"] == "explicit_samples"
    assert result.run_config["sampling"] == {"method": "explicit_samples"}
    assert result.sampling_method == "explicit_samples"
    with pytest.raises(InvalidParameterError, match="Cannot replay"):
        model.replay(result)
    with pytest.raises(InvalidParameterError, match="mapping"):
        model.run(distribution_samples=[1, 2])  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="missing"):
        model.run(distribution_samples={"x": np.ones(4)})
    with pytest.raises(InvalidParameterError, match="unknown"):
        model.run(distribution_samples={**samples, "total": np.ones(4)})
    with pytest.raises(InvalidParameterError, match="1-D array"):
        model.run(distribution_samples={"x": np.ones((4, 1)), "y": samples["y"]})
    with pytest.raises(InvalidParameterError, match="at least 4"):
        model.run(distribution_samples={"x": np.ones(3), "y": samples["y"]})

    with pytest.raises(InvalidParameterError, match="Unknown sampling method"):
        model.run(sampling="bogus")
    with pytest.raises(InvalidParameterError, match="sampling must be"):
        model.run(sampling=3.14)
