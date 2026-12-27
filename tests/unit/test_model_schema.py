import json

import numpy as np
import pytest
from jsonschema import Draft202012Validator
from skrisk import (
    FORMAT_VERSION,
    MODEL_FORMAT_VERSION,
    SCHEMA_PATH,
    Model,
    ModelSchemaError,
    ModelValidationError,
    Normal,
    Scenario,
    SerializationError,
    Triangular,
    dump_model,
    dumps_model,
    load_model,
    loads_model,
    migrate_model_data,
    model_from_dict,
    model_schema,
    model_schema_json,
    model_to_dict,
    register_migration,
    unregister_migration,
    validate_model_dict,
    validate_model_file,
)


def _model_paths():
    return [
        SCHEMA_PATH.parents[2] / "examples" / "models" / "miller.yaml",
        SCHEMA_PATH.parents[2] / "examples" / "models" / "correlated_scenarios.yaml",
    ]


def _build_complex_model():
    model = Model(
        seed=17,
        nsim=120,
        metadata={
            "name": "portable-demo",
            "title": "Portable Model Demo",
            "authors": ["Analyst A", "Analyst B"],
            "organization": "Example Org",
            "prepared_for": "Review committee",
            "description": "Round-trip coverage model",
            "assumptions": ["Inputs are fixed", "Shocks are correlated"],
            "citations": ["Example citation"],
            "license": "BSD-3-Clause",
            "version": "1.2.0",
            "provenance": {"source": "unit-test"},
            "tags": ["schema", "roundtrip"],
            "units": {"profit": "USD"},
        },
        sampling="sobol",
        workers=2,
        report_settings={
            "formats": ["html", "pdf"],
            "sections": ["summary", "results"],
            "include_plots": True,
            "include_manifest": True,
            "branding": {"logo": "logo.png"},
            "options": {"audience": "technical"},
        },
    )
    model.add_input("bid", 10.5, "Bid price")
    model.add_input("rate", 0.2, "Tax rate")
    model.add_distribution(
        "cost",
        Triangular(left=8.0, mode=9.5, right=12.0, lower=8.25, upper=11.5),
        description="Truncated triangular cost",
    )
    model.add_distribution(
        "shock",
        Normal(mu=0.0, sigma=1.0, lower=-2.0, upper=2.5),
        description="Truncated normal shock",
    )
    model.add_formula("gross", "bid - cost", description="Gross margin")
    model.add_formula(
        "after_tax",
        "gross * (1 - rate)",
        {"gross": "gross", "rate": "rate"},
        description="After-tax margin",
    )
    model.add_operation(
        "adjusted",
        "multiply",
        {"a": "after_tax", "b": "shock"},
        description="Shock-adjusted margin",
    )
    model.add_output_formula(
        "profit",
        "after_tax + adjusted",
        description="Final profit",
    )
    model.add_output(
        "margin",
        "add",
        {"a": "gross", "b": "rate"},
        description="Operation output",
    )
    model.set_correlations(
        ("cost", "shock"),
        [[1.0, -0.4], [-0.4, 1.0]],
    )
    model.declared_scenarios = {
        "base": Scenario(name="base"),
        "high_bid": Scenario(
            name="high_bid",
            inputs={"bid": 12.0},
            weight=2.0,
            description="Higher bid",
            metadata={"tag": "upside"},
        ),
        "higher_cost": Scenario(
            name="higher_cost",
            distributions={"cost": {"mode": 10.5}},
            settings={"seed": 3, "nsim": 60, "sampling": "lhs"},
        ),
        "replacement_shock": Scenario(
            name="replacement_shock",
            distributions={"shock": Normal(mu=0.5, sigma=0.5)},
        ),
    }
    return model


def test_generated_schema_is_valid_and_matches_checked_in_file():
    schema = model_schema()
    Draft202012Validator.check_schema(schema)
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["properties"]["format_version"]["const"] == MODEL_FORMAT_VERSION
    assert FORMAT_VERSION == MODEL_FORMAT_VERSION == 1
    assert {
        "metadata",
        "inputs",
        "distributions",
        "formulas",
        "operations",
        "outputs",
        "correlations",
        "scenarios",
        "report",
    } <= set(schema["properties"])
    assert "prepared_for" in schema["$defs"]["metadata"]["properties"]
    assert SCHEMA_PATH.is_file()
    assert SCHEMA_PATH.read_text(encoding="utf-8") == model_schema_json()
    parsed = json.loads(model_schema_json())
    assert parsed == schema
    with pytest.raises(ModelSchemaError, match="Unsupported model format"):
        model_schema(version=2)


def test_schema_cli_prints_and_writes_schema(tmp_path, capsys):
    from skrisk.cli import main

    assert main(["schema"]) == 0
    output = capsys.readouterr().out
    assert json.loads(output) == model_schema()

    target = tmp_path / "schemas" / "model.json"
    assert main(["schema", "--output", str(target)]) == 0
    assert target.read_text(encoding="utf-8") == model_schema_json()

    assert main(["schema", "--compact"]) == 0
    compact = capsys.readouterr().out
    assert compact.count("\n") == 1
    assert json.loads(compact) == model_schema()

    assert main(["schema", "--version", "99"]) == 1
    assert "Unsupported model format" in capsys.readouterr().err


def test_reference_model_files_validate_load_run_and_round_trip(tmp_path):
    for path in _model_paths():
        report = validate_model_file(path)
        assert report.is_valid, [str(issue) for issue in report.errors]
        model = load_model(path)
        assert model.output_names
        assert model.declared_scenarios
        assert model.report_settings

        first = model.run(seed=23, nsim=80)
        second = model.run(seed=23, nsim=80)
        for output in model.output_names:
            np.testing.assert_array_equal(first[output], second[output])

        target = tmp_path / path.name
        assert dump_model(model, target) == target
        reloaded = load_model(target)
        assert model_to_dict(reloaded) == model_to_dict(model)
        reloaded_result = reloaded.run(seed=23, nsim=80)
        for output in model.output_names:
            np.testing.assert_array_equal(first[output], reloaded_result[output])

        if model.declared_scenarios:
            comparison = model.run_declared_scenarios(seed=11, nsim=30)
            assert comparison.scenario_names == tuple(model.declared_scenarios)

    miller = load_model(_model_paths()[0])
    result = miller.run(seed=42, nsim=150)
    assert result["profit"].shape == (150,)
    assert np.isfinite(result["profit"]).all()
    assert result["win_contract"].dtype == np.dtype(bool)
    assert 0.0 <= float(result["win_contract"].mean()) <= 1.0
    assert "high_bid" in miller.declared_scenarios


def test_yaml_round_trip_preserves_full_model_semantics():
    model = _build_complex_model()
    data = model_to_dict(model)
    assert data["format_version"] == MODEL_FORMAT_VERSION
    assert data["metadata"]["citations"] == ["Example citation"]
    assert data["metadata"]["prepared_for"] == "Review committee"
    assert data["distributions"]["cost"]["truncation"] == {
        "lower": 8.25,
        "upper": 11.5,
    }
    assert data["distributions"]["shock"]["truncation"] == {
        "lower": -2.0,
        "upper": 2.5,
    }
    assert data["correlations"][0]["nodes"] == ["cost", "shock"]
    assert set(data["scenarios"]) == {
        "base",
        "high_bid",
        "higher_cost",
        "replacement_shock",
    }
    assert data["report"]["formats"] == ["html", "pdf"]

    report = validate_model_dict(data)
    assert report.is_valid, [str(issue) for issue in report.errors]
    assert not report.warnings

    yaml_text = dumps_model(model)
    loaded = loads_model(yaml_text)
    assert loaded.metadata == model.metadata
    assert loaded.seed == model.seed
    assert loaded.nsim == model.nsim
    assert loaded.sampling == model.sampling
    assert loaded.workers == model.workers
    assert loaded.report_settings == model.report_settings
    assert loaded.node_names == model.node_names
    assert loaded.output_names == model.output_names
    assert loaded.declared_scenarios.keys() == model.declared_scenarios.keys()
    assert loaded.declared_scenarios["high_bid"].inputs == {"bid": 12.0}
    assert loaded.declared_scenarios["high_bid"].weight == 2.0
    assert loaded.declared_scenarios["higher_cost"].settings == {
        "seed": 3,
        "nsim": 60,
        "sampling": "lhs",
    }
    assert model_to_dict(loaded) == data
    assert dumps_model(loaded) == yaml_text

    original_result = model.run(seed=5, nsim=90, workers=1)
    loaded_result = loaded.run(seed=5, nsim=90, workers=1)
    for node in model.node_names:
        np.testing.assert_allclose(
            loaded_result[node],
            original_result[node],
            rtol=0.0,
            atol=1e-12,
        )
    assert (
        loaded_result.correlation_diagnostics == original_result.correlation_diagnostics
    )

    comparison = loaded.run_declared_scenarios(
        seed=4,
        nsim=25,
        workers=1,
    )
    assert comparison.scenario_names == tuple(loaded.declared_scenarios)
    base = comparison.results["base"]
    assert base["profit"].shape == (25,)


def test_safe_yaml_rejects_python_objects_duplicate_and_non_string_keys(tmp_path):
    sentinel = tmp_path / "must_not_exist"
    payload = (
        "format_version: 1\n"
        "inputs:\n"
        "  x:\n"
        f"    value: !!python/object/apply:pathlib.Path ['{sentinel}']\n"
    )
    with pytest.raises(ModelSchemaError) as error_info:
        loads_model(payload)
    assert isinstance(error_info.value, SerializationError)
    assert "Unsafe or unsupported YAML construct" in str(error_info.value)
    assert not sentinel.exists()

    duplicate = "format_version: 1\ninputs:\n  x: {value: 1}\n  x: {value: 2}\n"
    with pytest.raises(ModelSchemaError, match="duplicate mapping key 'x'"):
        loads_model(duplicate)

    non_string = "format_version: 1\ninputs:\n  1: {value: 1}\n"
    with pytest.raises(ModelSchemaError, match="mapping keys must be strings"):
        loads_model(non_string)

    unsafe_tag = "format_version: 1\nmetadata:\n  title: !!python/name:os.system test\n"
    with pytest.raises(ModelSchemaError, match="Unsafe or unsupported YAML"):
        loads_model(unsafe_tag)


def test_schema_and_loader_report_precise_node_level_errors():
    raw = {
        "format_version": 1,
        "unknown_top": True,
        "inputs": {"bid": {"value": 10}},
        "distributions": {
            "bad_distribution": {"type": "not_registered", "parameters": {}},
            "bad_parameters": {
                "type": "triangular",
                "parameters": {"left": 10, "mode": 1, "right": 2},
            },
        },
        "formulas": {"bad_formula": {"expression": "bid +"}},
        "operations": {
            "bad_operation": {
                "operation": "not_registered",
                "inputs": {"a": "bid"},
            }
        },
        "outputs": {
            "bad_output": {
                "expression": "bid",
                "operation": "add",
            }
        },
        "correlations": [
            {
                "nodes": ["bad_distribution", "bad_parameters"],
                "matrix": [[1.0, 0.5], [0.5, 1.0]],
            }
        ],
    }
    report = validate_model_dict(raw)
    assert not report.is_valid
    messages = "\n".join(issue.message for issue in report.errors)
    assert "unknown_top" in messages
    assert "$.outputs.bad_output" in messages
    assert "bad_output" in messages
    assert report.warnings == []

    with pytest.raises(ModelSchemaError) as error_info:
        model_from_dict(raw)
    assert error_info.value.issues
    assert isinstance(error_info.value.report, object)

    missing_operation = {
        "format_version": 1,
        "inputs": {"x": {"value": 1}},
        "operations": {
            "bad_op": {"operation": "definitely_not_registered", "inputs": {"a": "x"}}
        },
        "outputs": {"out": {"expression": "x"}},
    }
    with pytest.raises(ModelSchemaError) as op_error:
        model_from_dict(missing_operation)
    op_message = str(op_error.value)
    assert "operations.bad_op" in op_message
    assert "Unknown operation 'definitely_not_registered'" in op_message
    assert any(
        issue.code == "unknown_operation"
        and issue.path == "operations.bad_op"
        and issue.node == "bad_op"
        for issue in op_error.value.issues
    )

    bad_distribution = {
        "format_version": 1,
        "distributions": {"cost": {"type": "not_registered", "parameters": {}}},
    }
    with pytest.raises(ModelSchemaError) as dist_error:
        model_from_dict(bad_distribution)
    assert "distributions.cost" in str(dist_error.value)
    assert "Unknown distribution 'not_registered'" in str(dist_error.value)

    bad_parameter = {
        "format_version": 1,
        "distributions": {
            "cost": {
                "type": "triangular",
                "parameters": {"left": 0, "mode": 5, "right": 2},
            }
        },
        "outputs": {"profit": {"expression": "cost"}},
    }
    with pytest.raises(ModelSchemaError) as param_error:
        model_from_dict(bad_parameter)
    assert "distributions.cost" in str(param_error.value)
    assert "left <= mode <= right" in str(param_error.value)

    bad_scenario = {
        "format_version": 1,
        "inputs": {"x": {"value": 1}},
        "outputs": {"out": {"expression": "x"}},
        "scenarios": {
            "bad": {"inputs": {"missing_input": 2}},
        },
    }
    with pytest.raises(ModelSchemaError) as scenario_error:
        model_from_dict(bad_scenario)
    scenario_message = str(scenario_error.value)
    assert "scenarios.bad" in scenario_message
    assert "unknown input node 'missing_input'" in scenario_message


def test_migrations_and_unsupported_versions():
    def migrate_v0(data):
        for name, value in list(data.get("inputs", {}).items()):
            if not isinstance(value, dict):
                data["inputs"][name] = {"value": value}
        data["format_version"] = 1
        return data

    register_migration(0, 1, migrate_v0)
    try:
        legacy = {
            "format_version": 0,
            "inputs": {"bid": 10},
            "distributions": {
                "cost": {
                    "type": "triangular",
                    "parameters": {"left": 0, "mode": 1, "right": 2},
                }
            },
            "outputs": {"profit": {"expression": "bid - cost"}},
        }
        migrated = migrate_model_data(legacy)
        assert migrated["format_version"] == 1
        model = model_from_dict(legacy)
        assert model.run(nsim=10)["profit"].shape == (10,)
        assert "format_version" in str(
            pytest.raises(
                ModelSchemaError, model_from_dict, {"format_version": 99}
            ).value
        )
    finally:
        unregister_migration(0)

    def bad_version_migration(data):
        data["format_version"] = 2
        return data

    register_migration(0, 1, bad_version_migration, replace=True)
    try:
        with pytest.raises(ModelSchemaError, match="migration"):
            model_from_dict({"format_version": 0})
    finally:
        unregister_migration(0)

    with pytest.raises(ModelSchemaError, match="newer than this loader"):
        migrate_model_data({"format_version": 5})
    with pytest.raises(ModelSchemaError, match="no migration registered"):
        migrate_model_data({"format_version": 0})
    with pytest.raises(ModelSchemaError, match="integer format_version"):
        migrate_model_data({"format_version": "1"})


def test_model_serialization_rejects_unregistered_callable_and_invalid_model():
    def unregistered(value):
        return value + 1

    model = Model(seed=1, nsim=10)
    model.add_input("x", 1)
    model.add_output("out", unregistered, ("x",))
    with pytest.raises(SerializationError, match="unregistered Python callable"):
        model_to_dict(model)

    invalid = Model(seed=1, nsim=10)
    invalid.add_operation("a", "add", {"a": "missing", "b": "missing"})
    with pytest.raises(ModelSchemaError, match="Cannot serialize invalid model"):
        dumps_model(invalid)

    with pytest.raises(ModelValidationError):
        invalid.run()


def test_legacy_distribution_parameters_and_scenario_overrides_load():
    model = Model(seed=1, nsim=20)
    model.add_input("bid", 10)
    model.add_distribution("x", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_output_formula("out", "bid + x")
    data = model_to_dict(model)
    assert data["distributions"]["x"] == {
        "type": "normal",
        "parameters": {"mu": 0.0, "sigma": 1.0},
    }
    loaded = model_from_dict(data)
    assert loaded.run(seed=2, nsim=15)["out"].shape == (15,)

    override_yaml = """
format_version: 1
inputs:
  bid: {value: 10}
outputs:
  profit: {expression: bid * 2}
scenarios:
  default: {}
  higher:
    overrides:
      bid: 15
"""
    override_model = loads_model(override_yaml)
    comparison = override_model.run_declared_scenarios(nsim=10)
    assert comparison.results["default"]["profit"] == pytest.approx(20.0)
    assert comparison.results["higher"]["profit"] == pytest.approx(30.0)


def test_input_description_and_truncation_values_survive_yaml_round_trip():
    model = Model(seed=1, nsim=20)
    model.add_input("x", {"nested": [1, 2, 3]}, "Nested input")
    model.add_distribution(
        "x_dist",
        Triangular(left=0.0, mode=1.0, right=2.0, upper=1.8),
    )
    model.add_output_formula("total", "x_dist + 1")
    loaded = model_from_dict(model_to_dict(model))
    assert loaded._nodes["x"].value == {"nested": [1, 2, 3]}
    assert loaded._nodes["x"].description == "Nested input"
    distribution = loaded._nodes["x_dist"].distribution
    assert distribution.lower is None
    assert distribution.upper == 1.8
    result = loaded.run(seed=3, nsim=30)
    assert result["x_dist"].max() <= 1.8
    assert result["x_dist"].min() >= 0.0
