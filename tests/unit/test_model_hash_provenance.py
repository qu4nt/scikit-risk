import copy
import hashlib
import json

import numpy as np
import pytest
import skrisk.operations as operations
import yaml
from skrisk import (
    MODEL_FORMAT_VERSION,
    MODEL_HASH_ALGORITHM,
    Model,
    ModelSchemaError,
    Normal,
    Scenario,
    SerializationError,
    Triangular,
    canonical_model_hash,
    dump_model,
    dumps_model,
    load_model,
    loads_model,
    model_from_dict,
    model_hash,
    model_to_dict,
    operation,
    validate_model_dict,
)


def _build_model(seed=19, nsim=80):
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "hash-demo",
            "title": "Canonical Hash Demo",
            "author": "Ada Analyst",
            "authors": ["Ada Analyst", "Grace Reviewer"],
            "organization": "Example Consulting",
            "description": "Python-defined model for round-trip and hash tests",
            "version": "2.1.0",
            "license": "BSD-3-Clause",
            "assumptions": ["Demand is independent", "Costs are truncated"],
            "citations": ["Example citation (2026)"],
            "provenance": {"source": "pytest", "revision": 3},
            "created": "2026-12-20",
            "updated": "2026-12-23",
            "created_at": "2026-12-20T10:00:00Z",
            "updated_at": "2026-12-23T11:30:00Z",
            "tags": ["hash", "provenance"],
        },
        sampling="lhs",
        report_settings={
            "formats": ["html"],
            "sections": ["summary", "results"],
            "include_manifest": True,
        },
    )
    model.add_input("price", 10.0, "Unit price")
    model.add_input("tax_rate", 0.2, "Tax rate")
    model.add_distribution(
        "demand",
        Normal(mu=100.0, sigma=20.0, lower=0.0, upper=200.0),
        description="Truncated demand",
    )
    model.add_distribution(
        "cost",
        Triangular(left=2.0, mode=4.0, right=7.0, lower=2.5),
        description="Truncated unit cost",
    )
    model.add_formula("revenue", "price * demand", description="Revenue")
    model.add_formula("total_cost", "cost * demand", description="Total cost")
    model.add_formula(
        "gross_profit",
        "revenue - total_cost",
        description="Profit before tax",
    )
    model.add_operation(
        "tax_amount",
        "multiply",
        {"a": "revenue", "b": "tax_rate"},
        description="Tax amount",
    )
    model.add_output_formula(
        "profit",
        "gross_profit - tax_amount",
        description="Profit after tax",
    )
    model.add_output(
        "scaled_profit",
        "multiply",
        {"a": "gross_profit", "b": "tax_rate"},
        description="Scaled operation output",
    )
    model.set_correlations(
        ("demand", "cost"),
        [[1.0, -0.35], [-0.35, 1.0]],
    )
    model.declared_scenarios = {
        "base": Scenario(name="base"),
        "high_price": Scenario(
            name="high_price",
            inputs={"price": 12.0},
            description="Higher price",
            weight=2.0,
        ),
        "costlier": Scenario(
            name="costlier",
            distributions={"cost": {"mode": 5.0}},
            settings={"seed": 7, "nsim": 40},
        ),
        "replacement_demand": Scenario(
            name="replacement_demand",
            distributions={"demand": Normal(mu=90.0, sigma=15.0)},
        ),
    }
    return model


def _reverse_mapping_order(value):
    if isinstance(value, dict):
        return {
            key: _reverse_mapping_order(value[key]) for key in reversed(list(value))
        }
    if isinstance(value, list):
        return [_reverse_mapping_order(item) for item in value]
    return value


def _assert_deterministic_results_equal(left, right):
    assert set(left.keys()) == set(right.keys())
    for node in left:
        first = left[node]
        second = right[node]
        if isinstance(first, np.ndarray) and first.dtype == object:
            assert len(first) == len(second)
            for first_row, second_row in zip(first, second, strict=True):
                if isinstance(first_row, dict):
                    assert first_row == second_row
                else:
                    np.testing.assert_array_equal(first_row, second_row)
        else:
            np.testing.assert_array_equal(first, second)
    assert left.correlation_diagnostics == right.correlation_diagnostics


def test_python_model_roundtrip_preserves_behavior_draws_metadata_and_hash(tmp_path):
    model = _build_model()
    first = model.run()

    assert model.format_version == MODEL_FORMAT_VERSION
    assert model.schema_version == MODEL_FORMAT_VERSION
    assert MODEL_HASH_ALGORITHM == "sha256"
    digest = model.model_hash
    assert len(digest) == 64
    assert digest == model.canonical_hash()
    assert digest == canonical_model_hash(model)
    assert digest == model_hash(model)
    assert (
        model.canonical_hash(algorithm="sha512")
        == hashlib.sha512(model.canonical_json().encode("utf-8")).hexdigest()
    )
    assert model.canonical_dict() == json.loads(model.canonical_json())

    data = model.to_dict()
    assert data["metadata"]["author"] == "Ada Analyst"
    assert data["metadata"]["organization"] == "Example Consulting"
    assert data["metadata"]["license"] == "BSD-3-Clause"
    assert data["metadata"]["version"] == "2.1.0"
    assert data["metadata"]["created"] == "2026-12-20"
    assert data["metadata"]["updated"] == "2026-12-23"
    assert data["metadata"]["created_at"] == "2026-12-20T10:00:00Z"
    assert data["metadata"]["updated_at"] == "2026-12-23T11:30:00Z"
    assert data["metadata"]["assumptions"] == [
        "Demand is independent",
        "Costs are truncated",
    ]
    assert data["metadata"]["citations"] == ["Example citation (2026)"]
    assert data["metadata"]["provenance"] == {"source": "pytest", "revision": 3}
    assert data["distributions"]["demand"]["truncation"] == {
        "lower": 0.0,
        "upper": 200.0,
    }
    assert data["correlations"][0]["nodes"] == ["demand", "cost"]
    assert set(data["scenarios"]) == {
        "base",
        "high_price",
        "costlier",
        "replacement_demand",
    }

    from_dict = model_from_dict(copy.deepcopy(data))
    from_yaml_text = Model.from_yaml(model.to_yaml())
    from_yaml_string = loads_model(dumps_model(model))
    path = tmp_path / "model.yaml"
    assert dump_model(model, path) == path
    from_file = load_model(path)
    for loaded in (from_dict, from_yaml_text, from_yaml_string, from_file):
        assert loaded.metadata == model.metadata
        assert loaded.seed == model.seed
        assert loaded.nsim == model.nsim
        assert loaded.sampling == model.sampling
        assert loaded.report_settings == model.report_settings
        assert loaded.node_names == model.node_names
        assert loaded.output_names == model.output_names
        assert loaded.model_hash == model.model_hash
        assert model_to_dict(loaded) == data
        result = loaded.run()
        _assert_deterministic_results_equal(first, result)

    assert validate_model_dict(data).is_valid
    comparison = from_file.run_declared_scenarios(seed=11, nsim=20, workers=1)
    assert comparison.scenario_names == tuple(from_file.declared_scenarios)
    for name in comparison.scenario_names:
        assert comparison.results[name].output_names == from_file.output_names

    with pytest.raises(SerializationError, match="Unsupported model hash"):
        model.canonical_hash(algorithm="not-a-real-hash")


def test_canonical_hash_is_stable_across_key_order_yaml_formatting_and_correlations():
    model = _build_model()
    baseline = model.model_hash
    data = model_to_dict(model)

    reordered = _reverse_mapping_order(copy.deepcopy(data))
    reordered_model = model_from_dict(reordered)
    assert reordered_model.model_hash == baseline
    assert reordered_model.canonical_json() == model.canonical_json()
    # Numeric representation 12 vs 12.0 and 1 vs 1.0 is canonicalized.
    numeric = copy.deepcopy(reordered)
    numeric["inputs"]["price"]["value"] = 10
    numeric["scenarios"]["high_price"]["inputs"]["price"] = 12
    numeric["distributions"]["demand"]["parameters"]["mu"] = 100
    numeric["scenarios"]["high_price"]["weight"] = 2
    assert model_from_dict(numeric).model_hash == baseline

    block_yaml = yaml.safe_dump(data, sort_keys=False)
    flow_yaml = "# reordered formatting\n" + yaml.safe_dump(
        reordered,
        sort_keys=False,
        default_flow_style=True,
    )
    assert loads_model(block_yaml).model_hash == baseline
    assert loads_model(flow_yaml).model_hash == baseline

    permuted = copy.deepcopy(data)
    permuted["correlations"] = [
        {
            "nodes": ["cost", "demand"],
            "matrix": [[1.0, -0.35], [-0.35, 1.0]],
        }
    ]
    assert model_from_dict(permuted).model_hash == baseline

    two_group_model = Model(seed=3, nsim=20)
    for name in ("a", "b", "c", "d"):
        two_group_model.add_distribution(name, Normal(mu=0.0, sigma=1.0))
    two_group_model.set_correlations(("a", "b"), [[1.0, 0.2], [0.2, 1.0]])
    two_group_model.set_correlations(("c", "d"), [[1.0, -0.3], [-0.3, 1.0]])
    two_group_model.add_output_formula("total", "a + b + c + d")
    two_group_data = model_to_dict(two_group_model)
    two_group_hash = two_group_model.model_hash
    two_group_data["correlations"] = list(reversed(two_group_data["correlations"]))
    assert model_from_dict(two_group_data).model_hash == two_group_hash


def test_canonical_hash_changes_when_model_semantics_or_metadata_change():
    model = _build_model()
    baseline = model.model_hash

    def changed(mutator):
        data = copy.deepcopy(model_to_dict(model))
        mutator(data)
        return model_from_dict(data).model_hash

    assert (
        changed(
            lambda data: data["distributions"]["demand"]["parameters"].__setitem__(
                "sigma", 25.0
            )
        )
        != baseline
    )
    assert (
        changed(
            lambda data: data["distributions"]["cost"].__setitem__(
                "description", "changed"
            )
        )
        != baseline
    )
    assert (
        changed(
            lambda data: data["formulas"]["revenue"].__setitem__(
                "expression", "price * demand + 1"
            )
        )
        != baseline
    )
    assert (
        changed(
            lambda data: data["correlations"][0].__setitem__(
                "matrix", [[1.0, -0.5], [-0.5, 1.0]]
            )
        )
        != baseline
    )
    assert (
        changed(
            lambda data: data["scenarios"]["high_price"]["inputs"].__setitem__(
                "price", 13.0
            )
        )
        != baseline
    )
    assert (
        changed(lambda data: data["scenarios"]["base"].__setitem__("weight", 0.5))
        != baseline
    )
    assert (
        changed(lambda data: data["metadata"].__setitem__("license", "Apache-2.0"))
        != baseline
    )
    assert (
        changed(lambda data: data["metadata"].__setitem__("updated", "2026-12-24"))
        != baseline
    )
    assert (
        changed(lambda data: data["report"].__setitem__("include_plots", True))
        != baseline
    )
    assert changed(lambda data: data.__setitem__("seed", 20)) != baseline
    assert changed(lambda data: data.__setitem__("nsim", 81)) != baseline


def test_provenance_metadata_validates_and_roundtrips_in_yaml():
    payload = {
        "format_version": 1,
        "metadata": {
            "title": "Provenance test",
            "author": "Ada",
            "authors": ["Ada", "Grace"],
            "organization": "Example Org",
            "description": "Metadata validation test",
            "version": "1.0.0",
            "license": "MIT",
            "assumptions": ["Assumption A", "Assumption B"],
            "citations": ["Citation A"],
            "provenance": {"created_by": "test", "revision": 1},
            "created": "2026-12-20",
            "updated": "2026-12-23",
            "created_at": "2026-12-20T00:00:00Z",
            "updated_at": "2026-12-23T00:00:00Z",
            "x-custom": {"any": ["json", 1]},
        },
        "inputs": {"x": {"value": 1}},
        "outputs": {"y": {"expression": "x + 1"}},
    }
    model = model_from_dict(payload)
    assert model.metadata == payload["metadata"]
    assert loads_model(dumps_model(model)).metadata == payload["metadata"]
    assert model.model_hash == loads_model(dumps_model(model)).model_hash

    bad_metadata_cases = [
        ({"version": 1}, "version"),
        ({"author": ["Ada"]}, "author"),
        ({"organization": 42}, "organization"),
        ({"license": False}, "license"),
        ({"assumptions": 7}, "assumptions"),
        ({"citations": {"citation": "text"}}, "citations"),
        ({"created": 20261220}, "created"),
        ({"updated": []}, "updated"),
        ({"unknown_field": "not allowed"}, "unknown_field"),
    ]
    for metadata, field in bad_metadata_cases:
        bad = copy.deepcopy(payload)
        bad["metadata"] = metadata
        report = validate_model_dict(bad)
        assert not report.is_valid
        messages = "\n".join(issue.message for issue in report.errors)
        assert field in messages
        assert any(issue.path and "metadata" in issue.path for issue in report.errors)
        with pytest.raises(ModelSchemaError):
            model_from_dict(bad)


def test_missing_registered_operation_fails_cleanly_on_load(monkeypatch):
    name = "p3_02_temporary_operation"

    @operation(name)
    def temporary_operation(value):
        return value * 2

    model = Model(seed=1, nsim=10)
    model.add_input("x", 3)
    model.add_operation("custom", temporary_operation, ("x",))
    model.add_output_formula("out", "custom + 1")
    data = model_to_dict(model)
    yaml_text = dumps_model(model)
    assert "operation: p3_02_temporary_operation" in yaml_text

    monkeypatch.delitem(operations._REGISTRY, name)
    with pytest.raises(ModelSchemaError) as error_info:
        model_from_dict(data)
    message = str(error_info.value)
    assert "operations.custom" in message
    assert f"Unknown operation {name!r}" in message
    assert any(
        issue.code == "unknown_operation"
        and issue.node == "custom"
        and issue.path == "operations.custom"
        for issue in error_info.value.issues
    )

    with pytest.raises(ModelSchemaError) as yaml_error:
        loads_model(yaml_text)
    assert "operations.custom" in str(yaml_error.value)
    assert f"Unknown operation {name!r}" in str(yaml_error.value)
