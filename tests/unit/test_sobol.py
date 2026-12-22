import json
import math

import numpy as np
import pytest
from skrisk import (
    InvalidParameterError,
    Model,
    Normal,
    SobolConvergence,
    SobolIndex,
    SobolResult,
    Uniform,
    global_sensitivity,
    sobol,
    sobol_indices,
    sobol_sensitivity,
)


def _ishigami_model(seed=42, nsim=2048):
    pi = math.pi
    model = Model(seed=seed, nsim=nsim)
    for name in ("x1", "x2", "x3"):
        model.add_distribution(name, Uniform(low=-pi, high=pi))
    model.add_output_formula(
        "y",
        "sin(x1) + 7 * sin(x2) ** 2 + 0.1 * x3 ** 4 * sin(x1)",
        description="Ishigami benchmark",
    )
    return model


def _linear_model(seed=7, nsim=1024):
    model = Model(seed=seed, nsim=nsim, metadata={"name": "linear-benchmark"})
    model.add_distribution("a", Uniform(low=0.0, high=1.0))
    model.add_distribution("b", Uniform(low=0.0, high=1.0))
    model.add_distribution("c", Uniform(low=0.0, high=1.0))
    model.add_output_formula("y", "2 * a + 3 * b + c", description="Weighted sum")
    return model


def test_sobol_ishigami_reference_indices_uncertainty_and_convergence():
    model = _ishigami_model()
    result = model.sobol_indices("y", nsim=2048, seed=42)
    assert isinstance(result, SobolResult)
    assert result.output == "y"
    assert result.factors == ("x1", "x2", "x3")
    assert result.n_factors == 3
    assert result.nsim == 2048
    assert result.n_base == 2048
    assert result.n_evaluations == 2048 * 5
    assert result.sampling_method == "sobol"
    assert result.scramble is True
    assert result.seed == 42
    assert result.estimators == {
        "first_order": "Saltelli",
        "total_effect": "Jansen",
        "design": "Saltelli A/B/AB_i",
    }
    assert result.mean == pytest.approx(3.5, abs=0.05)
    assert result.variance == pytest.approx(13.844, abs=0.15)
    assert result.output_description == "Ishigami benchmark"

    assert result.first_order["x1"] == pytest.approx(0.3139, abs=0.04)
    assert result.first_order["x2"] == pytest.approx(0.4424, abs=0.02)
    assert result.first_order["x3"] == pytest.approx(0.0, abs=0.03)
    assert result.total_effect["x1"] == pytest.approx(0.5576, abs=0.03)
    assert result.total_effect["x2"] == pytest.approx(0.4424, abs=0.02)
    assert result.total_effect["x3"] == pytest.approx(0.2439, abs=0.02)
    assert result.s1 == result.first_order
    assert result.S1 == result.first_order
    assert result.st == result.total_effect
    assert result.ST == result.total_effect
    assert result["x1"].S1 == result["x1"].first_order
    assert result["x1"].ST == result["x1"].total_effect

    x1 = result["x1"]
    assert isinstance(x1, SobolIndex)
    assert x1.s1 == x1.first_order
    assert x1.st == x1.total_effect
    assert x1.interaction_effect == pytest.approx(x1.total_effect - x1.first_order)
    assert x1.first_order_std_error is not None
    assert x1.total_effect_std_error is not None
    assert x1.first_order_std_error > 0.0
    assert x1.total_effect_std_error > 0.0
    assert x1.first_order_ci_low < x1.first_order_ci_high
    assert x1.total_effect_ci_low < x1.total_effect_ci_high
    assert x1.first_order_ci_low <= 0.3139 <= x1.first_order_ci_high
    assert x1.total_effect_ci_low <= 0.5576 <= x1.total_effect_ci_high
    assert result.confidence_level == pytest.approx(0.95)
    assert result.n_bootstrap == 200
    assert result.warnings == ()
    assert result["x2"].interaction_effect == pytest.approx(0.0, abs=0.03)
    assert result["x1"].interaction_effect > 0.1
    assert result["x3"].interaction_effect > 0.1

    assert result.ranking() == ("x1", "x2", "x3")
    assert result.ranking("total_effect") == ("x1", "x2", "x3")
    assert result.ranking("ST") == ("x1", "x2", "x3")
    assert result.ranking("first_order") == ("x2", "x1", "x3")
    assert result.ranking("S1") == ("x2", "x1", "x3")
    assert result.ranking("interaction_effect") == ("x3", "x1", "x2")
    assert result.ranking("first_order", descending=False) == ("x3", "x1", "x2")
    assert [row.factor for row in result.detailed_ranking()] == [
        "x1",
        "x2",
        "x3",
    ]
    with pytest.raises(InvalidParameterError, match="Unknown ranking metric"):
        result.ranking("bogus")

    assert len(result.convergence) == 4
    assert all(isinstance(item, SobolConvergence) for item in result.convergence)
    assert [item.n_base for item in result.convergence] == [512, 1024, 1536, 2048]
    assert [item.n_evaluations for item in result.convergence] == [
        2560,
        5120,
        7680,
        10240,
    ]
    assert result.convergence[0].max_abs_first_order_change is None
    assert result.convergence[0].max_abs_total_effect_change is None
    assert result.convergence[-1].max_abs_first_order_change is not None
    assert result.convergence[-1].max_abs_total_effect_change is not None
    assert result.convergence[-1].first_order == pytest.approx(result.first_order)
    assert result.convergence[-1].total_effect == pytest.approx(result.total_effect)
    convergence_frame = result.convergence_dataframe()
    assert len(convergence_frame) == 12
    assert list(convergence_frame.columns) == [
        "n_base",
        "n_evaluations",
        "factor",
        "first_order",
        "total_effect",
        "variance",
    ]
    assert result.convergence_table.equals(convergence_frame)

    frame = result.to_dataframe()
    assert list(frame.index) == ["x1", "x2", "x3"]
    assert frame.loc["x1", "first_order"] == pytest.approx(result["x1"].first_order)
    assert frame.loc["x1", "S1"] == pytest.approx(result["x1"].first_order)
    assert frame.loc["x1", "ST"] == pytest.approx(result["x1"].total_effect)
    assert frame.loc["x1", "interaction_effect"] == pytest.approx(
        result["x1"].interaction_effect
    )
    assert "first_order_std_error" in frame.columns
    assert "total_effect_ci_high" in frame.columns
    assert result.to_df().equals(frame)
    assert result.to_frame().equals(frame)
    assert result.dataframe.equals(frame)
    assert result.table.equals(frame)
    assert result.loc["x1", "total_effect"] == pytest.approx(result["x1"].total_effect)

    payload = result.to_dict()
    assert payload["x1"]["first_order"] == pytest.approx(result["x1"].first_order)
    assert payload["x1"]["S1"] == pytest.approx(result["x1"].first_order)
    assert payload["x1"]["ST"] == pytest.approx(result["x1"].total_effect)
    json.dumps(payload, allow_nan=False)
    json.loads(result.to_json())
    json.loads(result.to_json(orient="records"))
    assert len(result.to_records()) == 3
    manifest = result.to_manifest()
    assert manifest["sampling_method"] == "sobol"
    assert manifest["sampler"] == "sobol"
    assert manifest["sampling"]["scramble"] is True
    assert manifest["n_evaluations"] == 10240
    assert len(manifest["convergence"]) == 4
    assert result.manifest() == manifest
    assert json.loads(json.dumps(manifest, allow_nan=False))["output"] == "y"

    repeated = sobol_indices(model, "y", nsim=2048, seed=42)
    assert repeated.to_dict() == result.to_dict()
    assert [item.to_dict() for item in repeated.convergence] == [
        item.to_dict() for item in result.convergence
    ]
    assert model.sobol("y", nsim=256, n_bootstrap=0).factors == result.factors
    assert model.global_sensitivity("y", nsim=256, n_bootstrap=0).factors == (
        result.factors
    )
    assert sobol_sensitivity(model, "y", nsim=64, n_bootstrap=0).factors == (
        result.factors
    )
    assert global_sensitivity is sobol_sensitivity
    assert sobol is sobol_sensitivity


def test_sobol_linear_additive_ranking_labels_units_and_serialization():
    model = _linear_model(seed=7, nsim=1024)
    result = sobol_indices(
        model,
        nsim=1024,
        seed=7,
        labels={"a": "Factor A", "b": "Factor B", "c": "Factor C", "y": "Output Y"},
        units={"a": "kg", "b": "m", "c": "s", "y": "USD"},
    )
    assert result.output == "y"
    assert result.output_label == "Output Y"
    assert result.output_unit == "USD"
    assert result.output_description == "Weighted sum"
    assert result.metadata == {"name": "linear-benchmark"}
    assert result["a"].label == "Factor A"
    assert result["a"].unit == "kg"
    assert result["a"].description == ""
    assert result.first_order["a"] == pytest.approx(4 / 14, abs=0.02)
    assert result.first_order["b"] == pytest.approx(9 / 14, abs=0.02)
    assert result.first_order["c"] == pytest.approx(1 / 14, abs=0.02)
    assert result.total_effect["a"] == pytest.approx(result.first_order["a"], abs=0.02)
    assert result.total_effect["b"] == pytest.approx(result.first_order["b"], abs=0.02)
    assert result.total_effect["c"] == pytest.approx(result.first_order["c"], abs=0.02)
    assert result.ranking("total_effect") == ("b", "a", "c")
    assert result.ranking("first_order") == ("b", "a", "c")
    assert sum(result.first_order.values()) == pytest.approx(1.0, abs=0.04)
    assert sum(result.total_effect.values()) == pytest.approx(1.0, abs=0.04)
    assert result.config["sampling_method"] == "sobol"
    assert result.sampling_config == {
        "method": "sobol",
        "scramble": True,
        "randomized": True,
    }

    frame = result.to_dataframe()
    assert frame.loc["a", "label"] == "Factor A"
    assert frame.loc["a", "unit"] == "kg"
    assert frame.loc["a", "S1"] == pytest.approx(result["a"].first_order)
    assert frame.loc["a", "ST"] == pytest.approx(result["a"].total_effect)

    direct = sobol_indices(
        model,
        "y",
        nsim=512,
        seed=11,
        n_bootstrap=0,
        convergence_points=(128, 512),
        sampling="mc",
    )
    assert direct.sampling_method == "monte_carlo"
    assert direct.scramble is None
    assert direct.n_bootstrap == 0
    assert direct["a"].first_order_std_error is None
    assert direct["a"].first_order_ci_low is None
    assert [item.n_base for item in direct.convergence] == [128, 512]
    assert direct.convergence[0].n_evaluations == 128 * 5
    assert direct.first_order["b"] == pytest.approx(9 / 14, abs=0.10)

    # Fixed-label/unit metadata is also honored without explicit mappings.
    metric_model = Model(seed=3, nsim=256, metadata={"units": {"x": "units"}})
    metric_model.add_distribution("x", Normal(0.0, 1.0))
    metric_model.add_output_formula("out", "x ** 2", description="Squared")
    metric_result = sobol_indices(metric_model, nsim=256, n_bootstrap=10)
    assert metric_result.output == "out"
    assert metric_result["x"].unit == "units"
    assert metric_result.output_unit is None


def test_sobol_held_factor_correlation_and_rowwise_warning_paths():
    model = Model(seed=5, nsim=128)
    model.add_distribution("x1", Uniform(0.0, 1.0))
    model.add_distribution("x2", Uniform(0.0, 1.0))
    model.add_distribution("unused", Uniform(0.0, 1.0))
    model.add_output_formula("y", "x1 + x2")
    partial = sobol_indices(
        model,
        "y",
        factors=["x1"],
        nsim=128,
        seed=5,
        n_bootstrap=0,
    )
    assert partial.factors == ("x1",)
    assert partial.n_evaluations == 128 * 3
    assert partial.first_order["x1"] == pytest.approx(1.0, abs=0.01)
    assert partial.total_effect["x1"] == pytest.approx(1.0, abs=0.01)
    assert any("median" in warning for warning in partial.warnings)
    assert any("x2" in warning for warning in partial.warnings)
    assert not any("unused" in warning for warning in partial.warnings)

    correlated = Model(seed=6, nsim=256)
    correlated.add_distribution("a", Normal(0.0, 1.0))
    correlated.add_distribution("b", Normal(0.0, 1.0))
    correlated.set_correlations(("a", "b"), [[1.0, 0.5], [0.5, 1.0]])
    correlated.add_output_formula("y", "a + b")
    correlated_result = correlated.sobol_indices("y", nsim=256, seed=6, n_bootstrap=10)
    assert any("correlated" in warning for warning in correlated_result.warnings)
    assert correlated_result.first_order["a"] == pytest.approx(0.5, abs=0.12)

    rowwise = Model(seed=8, nsim=64)
    rowwise.add_distribution("x", Normal(0.0, 1.0))
    rowwise.add_output(
        "y",
        lambda x, rng: x + rng.normal(),
        "x",
        rowwise=True,
    )
    rowwise_result = rowwise.sobol_indices("y", nsim=64, seed=8, n_bootstrap=0)
    assert any("injected RNG" in warning for warning in rowwise_result.warnings)
    assert math.isfinite(rowwise_result.first_order["x"])

    unrelated = Model(seed=9, nsim=64)
    unrelated.add_distribution("x", Normal(0.0, 1.0))
    unrelated.add_distribution("z", Normal(0.0, 1.0))
    unrelated.add_output_formula("y", "x")
    unrelated_result = unrelated.sobol_indices(
        "y", factors=["x", "z"], nsim=64, seed=9, n_bootstrap=0
    )
    assert any("ancestor" in warning for warning in unrelated_result.warnings)
    assert unrelated_result.first_order["z"] == pytest.approx(0.0, abs=0.05)
    assert unrelated_result.total_effect["x"] == pytest.approx(1.0, abs=0.08)


def test_sobol_validation_and_degenerate_errors():
    model = _linear_model(seed=1, nsim=64)
    with pytest.raises(KeyError, match="Unknown output"):
        sobol_indices(model, "missing")
    with pytest.raises(KeyError, match="Unknown Sobol factor"):
        sobol_indices(model, "y", factors=["missing"])
    with pytest.raises(InvalidParameterError, match="distribution node"):
        sobol_indices(model, "y", factors=["y"])
    with pytest.raises(InvalidParameterError, match="at least one"):
        sobol_indices(model, "y", factors=[])
    with pytest.raises(InvalidParameterError, match="at least 2"):
        sobol_indices(model, "y", nsim=1)
    with pytest.raises(InvalidParameterError, match="nsim must be a positive"):
        sobol_indices(model, "y", nsim=0)
    with pytest.raises(InvalidParameterError, match="nsim must be a positive"):
        sobol_indices(model, "y", nsim=True)
    with pytest.raises(InvalidParameterError, match="n_bootstrap"):
        sobol_indices(model, "y", nsim=16, n_bootstrap=-1)
    with pytest.raises(InvalidParameterError, match="confidence_level"):
        sobol_indices(model, "y", nsim=16, confidence_level=1.0)
    with pytest.raises(InvalidParameterError, match="convergence"):
        sobol_indices(model, "y", nsim=16, convergence_points=[8, 32])
    with pytest.raises(InvalidParameterError, match="at least 2"):
        sobol_indices(model, "y", nsim=16, convergence_points=[1])
    with pytest.raises(InvalidParameterError, match="sequence"):
        sobol_indices(model, "y", nsim=16, convergence_points=8)  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="Unknown sampling method"):
        sobol_indices(model, "y", nsim=16, sampling="bogus")
    with pytest.raises(InvalidParameterError, match="Model-compatible"):
        sobol_indices(object(), "y")

    no_output = Model(seed=1, nsim=16)
    no_output.add_distribution("x", Normal(0.0, 1.0))
    with pytest.raises(InvalidParameterError, match="no output nodes"):
        sobol_indices(no_output)

    multiple = Model(seed=1, nsim=16)
    multiple.add_distribution("x", Normal(0.0, 1.0))
    multiple.add_output_formula("y", "x")
    multiple.add_output_formula("z", "x * 2")
    with pytest.raises(InvalidParameterError, match="multiple outputs"):
        sobol_indices(multiple)
    assert sobol_indices(multiple, "z", nsim=64, n_bootstrap=0).output == "z"

    deterministic = Model(seed=1, nsim=16)
    deterministic.add_input("constant", 2.0)
    deterministic.add_output_formula("y", "constant * 3")
    with pytest.raises(InvalidParameterError, match="at least one"):
        sobol_indices(deterministic)

    constant_output = Model(seed=1, nsim=32)
    constant_output.add_distribution("x", Normal(0.0, 1.0))
    constant_output.add_output_formula("y", "0 * x + 5.0")
    with pytest.raises(InvalidParameterError, match="zero variance"):
        constant_output.sobol_indices("y", nsim=32, n_bootstrap=0)

    categorical = Model(seed=1, nsim=32)
    categorical.add_distribution("choice", "categorical", {"labels": ["a", "b"]})
    categorical.add_output_formula("y", "choice")
    with pytest.raises(InvalidParameterError, match="numeric output"):
        categorical.sobol_indices("y", nsim=32, n_bootstrap=0)

    nonfinite = Model(seed=1, nsim=32)
    nonfinite.add_distribution("x", Normal(0.0, 1.0))
    nonfinite.add_output("y", lambda x: np.full_like(x, np.nan), "x")
    with pytest.raises(InvalidParameterError, match="finite numeric output"):
        nonfinite.sobol_indices("y", nsim=32, n_bootstrap=0)

    bad_shape = Model(seed=1, nsim=16)
    bad_shape.add_distribution("x", Normal(0.0, 1.0))
    bad_shape.add_output("y", lambda x: np.column_stack([x, x]), "x")
    with pytest.raises(ValueError, match="expected a scalar or a 1-D array"):
        bad_shape.sobol_indices("y", nsim=16, n_bootstrap=0)


def test_sobol_manifest_json_safe_for_non_integer_seeds():
    model = _linear_model(seed="experiment-1", nsim=64)
    result = sobol_indices(model, nsim=64, seed=b"seed-bytes", n_bootstrap=0)
    manifest = result.to_manifest()
    assert manifest["seed"] == b"seed-bytes".hex()
    encoded = json.dumps(manifest, allow_nan=False)
    assert json.loads(encoded)["sampling_method"] == "sobol"

    sequence_seed = np.random.SeedSequence(42)
    from_sequence = sobol_indices(
        model,
        nsim=64,
        seed=sequence_seed,
        n_bootstrap=0,
    )
    sequence_manifest = from_sequence.to_manifest()
    assert isinstance(sequence_manifest["seed"], dict)
    json.dumps(sequence_manifest, allow_nan=False)
