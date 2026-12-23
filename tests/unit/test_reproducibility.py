import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from skrisk import (
    MANIFEST_FORMAT_VERSION,
    MANIFEST_KIND,
    RESULT_CHECKSUM_FORMAT,
    SCENARIO_MANIFEST_KIND,
    InvalidParameterError,
    Model,
    Normal,
    ReplayMismatchError,
    ReplayVerification,
    SerializationError,
    SimulationResult,
    load_model,
    load_run_manifest,
    manifest_json,
    replay_manifest,
    result_checksum,
    result_checksum_details,
    sanitize_command,
    scenario_result_checksum,
    verify_result_against_manifest,
    write_run_manifest,
)
from skrisk.cli import main
from skrisk.schema import dump_model


def _model(seed=17, nsim=60, metadata=None):
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata=metadata
        or {
            "name": "reproducibility-demo",
            "title": "Reproducibility Demo",
            "author": "Ada Analyst",
            "organization": "Example Consulting",
            "provenance": {"source": "unit-test"},
        },
    )
    model.add_input("bid", 12.5)
    model.add_distribution("cost", Normal(mu=9.0, sigma=1.5))
    model.add_formula("margin", "bid - cost")
    model.add_output_formula("profit", "margin * 0.8")
    return model


def _assert_values_equal(left, right):
    assert tuple(left.keys()) == tuple(right.keys())
    for name in left:
        a = left[name]
        b = right[name]
        if isinstance(a, np.ndarray):
            assert isinstance(b, np.ndarray)
            assert a.dtype == b.dtype
            np.testing.assert_array_equal(a, b)
        else:
            assert a == b


def test_single_run_manifest_has_required_fields_and_checksums(tmp_path):
    model = _model()
    model_path = tmp_path / "model.yaml"
    dump_model(model, model_path)
    loaded = load_model(model_path)
    result = loaded.run(
        chunk_size=13,
        manifest_path=tmp_path / "run.json",
    )

    assert result.provenance["model"]["hash"] == loaded.model_hash
    assert result.provenance["model"]["schema_version"] == 1
    assert result.model_hash == loaded.model_hash
    assert isinstance(result.provenance["environment"], dict)
    assert isinstance(result.provenance["input_data"]["hashes"], dict)
    assert result.provenance["timestamps"]["started_at"]
    assert result.provenance["timestamps"]["completed_at"]

    manifest = result.run_manifest()
    assert manifest["manifest_version"] == MANIFEST_FORMAT_VERSION == 1
    assert manifest["kind"] == MANIFEST_KIND
    assert manifest["created_at"] == manifest["timestamps"]["manifest_created_at"]
    assert manifest["model"]["hash"] == loaded.model_hash
    assert manifest["model_hash"] == loaded.model_hash
    assert manifest["model"]["hash_algorithm"] == "sha256"
    assert manifest["model"]["hash_kind"] == "canonical"
    assert manifest["model"]["portable"] is True
    assert manifest["model"]["schema_version"] == 1
    assert manifest["model_format_version"] == 1
    assert manifest["model"]["path"] == "model.yaml"

    assert manifest["seed"] == loaded.seed
    assert manifest["nsim"] == loaded.nsim
    assert manifest["rng_scheme_version"] == result.rng_scheme_version
    assert manifest["sampling_method"] == "monte_carlo"
    assert manifest["sampler"] == "monte_carlo"
    assert manifest["sampling"]["method"] == "monte_carlo"
    assert manifest["chunking"]["chunk_size"] == 13
    assert manifest["chunking"]["chunk_count"] == 5
    assert manifest["chunking"]["workers"] == 1
    assert manifest["run_config"]["chunk_size"] == 13

    environment = manifest["environment"]
    assert environment["format"] == "skrisk-environment-v1"
    assert environment["python"]["implementation"]
    assert environment["python"]["version"]
    assert environment["platform"]["system"]
    assert environment["platform"]["machine"]
    assert environment["packages"]["scikit-risk"] is not None
    assert environment["packages"]["numpy"] == np.__version__
    assert environment["lockfile"]["present"] is True
    assert environment["lockfile"]["path"] == "uv.lock"
    lockfile = Path(__file__).resolve().parents[2] / "uv.lock"
    if lockfile.is_file():
        assert (
            environment["lockfile"]["hash"]
            == hashlib.sha256(lockfile.read_bytes()).hexdigest()
        )
        assert manifest["uv_lock_hash"] == environment["lockfile"]["hash"]

    input_hashes = manifest["input_data"]["hashes"]
    expected_bid_hash = hashlib.sha256(
        json.dumps(12.5, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert manifest["input_data"]["algorithm"] == "sha256"
    assert input_hashes["bid"] == expected_bid_hash
    assert "cost" in input_hashes
    assert manifest["input_data"]["files"] == {}
    assert manifest["input_data_hashes"] == input_hashes

    assert manifest["command"]["name"]
    assert isinstance(manifest["command"]["arguments"], list)
    assert manifest["command"]["argv"] == [
        manifest["command"]["name"],
        *manifest["command"]["arguments"],
    ]
    assert manifest["arguments"] == manifest["command"]["arguments"]
    assert (
        manifest["timestamps"]["started_at"] <= manifest["timestamps"]["completed_at"]
    )
    assert manifest["timestamps"]["duration_seconds"] >= 0.0

    checksums = manifest["result"]["checksums"]
    assert checksums["format"] == RESULT_CHECKSUM_FORMAT
    assert checksums["algorithm"] == "sha256"
    assert checksums["overall"] == manifest["result_checksum"]
    assert checksums["overall"] == result.result_checksum
    assert checksums["overall"] == result_checksum(result)
    assert checksums == manifest["result_checksums"]
    assert checksums == result.result_checksums
    assert checksums == result_checksum_details(result)
    assert set(checksums["nodes"]) >= {"bid", "cost", "margin", "profit"}
    assert set(checksums["outputs"]) == {"profit"}
    assert checksums["outputs"]["profit"] == checksums["nodes"]["profit"]
    assert manifest["result"]["outputs"] == ["profit"]
    assert manifest["result"]["nodes"] == list(result.keys())
    assert manifest["result"]["metadata"] == manifest["metadata"]
    assert manifest["metadata"]["author"] == "Ada Analyst"
    assert "scenario" not in manifest

    encoded = json.dumps(manifest, allow_nan=False)
    assert json.loads(encoded) == manifest
    assert json.loads(result.manifest_json()) == manifest
    assert manifest_json(result) == result.manifest_json()

    written = tmp_path / "run.json"
    loaded_manifest = load_run_manifest(written)
    assert loaded_manifest["manifest_version"] == 1
    assert loaded_manifest["result_checksum"] == manifest["result_checksum"]
    assert loaded_manifest["model"]["hash"] == loaded.model_hash
    assert load_run_manifest(written.read_text(encoding="utf-8")) == loaded_manifest
    with written.open(encoding="utf-8") as handle:
        assert load_run_manifest(handle) == loaded_manifest
    assert load_run_manifest(manifest) == manifest


def test_manifest_replay_round_trip_and_mismatch_diagnostics(tmp_path):
    model = _model(seed=19, nsim=50)
    model_path = tmp_path / "nested" / "model.yaml"
    dump_model(model, model_path)
    loaded = load_model(model_path)
    result = loaded.run(chunk_size=11)
    manifest_path = tmp_path / "outputs" / "run.json"
    result.write_manifest(manifest_path)
    written = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Model path is relative to the directory containing the manifest.
    assert written["model"]["path"] == "../nested/model.yaml"

    replayed = replay_manifest(manifest_path)
    _assert_values_equal(result, replayed)
    verification = replayed.replay_verification
    assert isinstance(verification, ReplayVerification)
    assert verification.verified is True
    assert verification.ok is True
    assert verification.matches is True
    assert verification.model_hash_matches is True
    assert verification.result_checksum_matches is True
    assert verification.result_checksum_expected == result.result_checksum
    assert verification.result_checksum_actual == result.result_checksum
    assert verification.mismatched_nodes == ()
    assert verification.environment_matches is True
    assert verification.environment_differences == ()
    assert verification.to_dict()["verified"] is True
    assert verification.summary().startswith("Replay verified")

    # Model methods accept manifests as mappings, paths and JSON text.
    from_model = loaded.replay(manifest_path)
    _assert_values_equal(result, from_model)
    assert from_model.replay_verification.verified is True
    from_mapping = loaded.replay(written)
    _assert_values_equal(result, from_mapping)
    from_method = loaded.replay_from_manifest(written)
    _assert_values_equal(result, from_method)
    unverified = replay_manifest(manifest_path, verify=False)
    _assert_values_equal(result, unverified)
    assert unverified.replay_verification is None

    # Direct verification API accepts the replayed result without raising.
    direct = verify_result_against_manifest(written, replayed, model=loaded)
    assert direct.verified is True
    assert direct.to_dict()["result_checksum_matches"] is True

    # Node checksum tampering reports the exact differing node.
    node_tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
    node_tampered["result"]["checksums"]["nodes"]["profit"] = "0" * 64
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(node_tampered)
    verification = exc_info.value.verification
    assert verification.verified is False
    assert verification.mismatched_nodes == ("profit",)
    assert verification.mismatches[0]["kind"] == "node_checksum"
    assert "profit" in str(exc_info.value)
    assert exc_info.value.diagnostics["verified"] is False
    assert exc_info.value.diagnostics["mismatched_nodes"] == ["profit"]

    # Tampering only the top-level alias is detected as a checksum conflict.
    alias_tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
    alias_tampered["result_checksum"] = "f" * 64
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(alias_tampered)
    assert exc_info.value.verification.mismatches[0]["kind"] == (
        "manifest_checksum_conflict"
    )

    # Model changes and model hash tampering fail before execution with clear
    # model-hash diagnostics.
    different = loaded.clone()
    different.add_input("fee", 1.0)
    with pytest.raises(ReplayMismatchError) as exc_info:
        different.replay(written)
    assert exc_info.value.verification.model_hash_matches is False
    assert exc_info.value.verification.mismatches[0]["kind"] == "model_hash"
    assert "model hash mismatch" in str(exc_info.value)

    hash_tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
    hash_tampered["model"]["hash"] = "a" * 64
    hash_tampered["model_hash"] = "a" * 64
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(hash_tampered)
    assert exc_info.value.verification.model_hash_matches is False

    # Changing replay settings produces result checksum mismatch diagnostics.
    seed_tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
    seed_tampered["seed"] = 999
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(seed_tampered)
    verification = exc_info.value.verification
    assert verification.model_hash_matches is True
    assert verification.result_checksum_matches is False
    assert set(verification.mismatched_nodes) == {"cost", "margin", "profit"}
    assert any(item["kind"] == "result_checksum" for item in verification.mismatches)

    # Missing required manifest fields are reported clearly.
    missing_hash = json.loads(manifest_path.read_text(encoding="utf-8"))
    missing_hash["model"].pop("hash")
    missing_hash.pop("model_hash")
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(missing_hash)
    # No model hash means execution still runs and verification reports it.
    assert any(
        item["kind"] == "missing_model_hash"
        for item in exc_info.value.verification.mismatches
    )

    missing_checksums = json.loads(manifest_path.read_text(encoding="utf-8"))
    missing_checksums.pop("result")
    missing_checksums.pop("result_checksum")
    missing_checksums.pop("result_checksums")
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(missing_checksums)
    assert any(
        item["kind"] == "missing_result_checksums"
        for item in exc_info.value.verification.mismatches
    )


def test_environment_differences_warn_or_fail_strict_and_missing_model(tmp_path):
    model = _model(seed=21, nsim=30)
    model_path = tmp_path / "model.yaml"
    dump_model(model, model_path)
    loaded = load_model(model_path)
    result = loaded.run()
    manifest = result.run_manifest()

    environment_tampered = json.loads(json.dumps(manifest))
    environment_tampered["environment"]["python"]["version"] = "0.0.0"
    environment_tampered["environment"]["packages"]["numpy"] = "0.0.0"
    relaxed = loaded.replay(environment_tampered)
    assert relaxed.replay_verification.verified is True
    assert relaxed.replay_verification.environment_matches is False
    assert len(relaxed.replay_verification.environment_differences) >= 2
    assert any(
        "Environment differs from manifest" in warning
        for warning in relaxed.replay_verification.warnings
    )
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(environment_tampered, strict_environment=True)
    verification = exc_info.value.verification
    assert verification.verified is False
    assert verification.strict_environment is True
    assert any(item["kind"] == "environment" for item in verification.mismatches)

    # Manifest paths can be overridden explicitly when moving a manifest.
    moved = tmp_path / "other" / "moved.json"
    write_run_manifest(result, moved)
    moved_manifest = json.loads(moved.read_text(encoding="utf-8"))
    assert moved_manifest["model"]["path"] == "../model.yaml"
    with pytest.raises(SerializationError, match="Cannot locate the model"):
        replay_manifest(moved_manifest)
    replayed = replay_manifest(moved, model_path=model_path)
    assert replayed.replay_verification.verified is True
    replayed_from_object = replay_manifest(moved_manifest, model=loaded)
    assert replayed_from_object.replay_verification.verified is True

    unsupported = tmp_path / "future.json"
    unsupported.write_text(
        json.dumps({**manifest, "manifest_version": 2}),
        encoding="utf-8",
    )
    with pytest.raises(SerializationError, match="Unsupported run manifest version"):
        load_run_manifest(unsupported)
    with pytest.raises(SerializationError, match="must be an object"):
        load_run_manifest("[]")


def test_chunked_and_parallel_manifests_and_replay(tmp_path):
    model = Model(seed=31, nsim=42, sampling="latin_hypercube")
    model.add_distribution("a", Normal(mu=0.0, sigma=1.0))
    model.add_distribution("b", Normal(mu=2.0, sigma=0.5))
    model.add_formula("total", "a + b")
    model.add_output_formula("scaled", "total * 3.0")
    model.set_correlations(("a", "b"), [[1.0, 0.4], [0.4, 1.0]])

    sequential = model.run(chunk_size=7, workers=1)
    parallel = model.run(chunk_size=7, workers=2)
    _assert_values_equal(sequential, parallel)
    assert sequential.result_checksum == parallel.result_checksum

    sequential_manifest = sequential.run_manifest()
    parallel_manifest = parallel.run_manifest()
    assert (
        sequential_manifest["result_checksum"] == parallel_manifest["result_checksum"]
    )
    assert sequential_manifest["chunking"]["workers"] == 1
    assert parallel_manifest["chunking"]["workers"] == 2
    assert parallel_manifest["chunking"]["effective_workers"] == 2
    assert parallel_manifest["chunking"]["parallel_execution"] is True
    assert parallel_manifest["chunking"]["chunk_size"] == 7
    assert parallel_manifest["chunking"]["chunk_count"] == 6
    assert sequential_manifest["chunking"]["chunk_size"] == 7
    assert sequential_manifest["chunking"]["chunk_count"] == 6
    assert (
        sequential_manifest["sampling_method"] == "latin_hypercube"
        and parallel_manifest["sampling_method"] == "latin_hypercube"
    )
    assert sequential_manifest["sampling"]["randomized"] is True

    replayed = replay_manifest(
        parallel_manifest,
        model=model,
        strict_environment=True,
    )
    _assert_values_equal(parallel, replayed)
    assert replayed.replay_verification.verified is True
    assert replayed.run_config["workers"] == 2
    assert replayed.run_config["chunk_size"] == 7

    # Writing a parallel manifest to disk keeps its checksums and environment.
    path = tmp_path / "parallel.json"
    parallel.write_manifest(path)
    written = load_run_manifest(path)
    assert written["chunking"]["effective_workers"] == 2
    assert written["result_checksum"] == parallel.result_checksum


def test_scenario_manifest_and_replay(tmp_path):
    model = _model(seed=11, nsim=32, metadata={"name": "scenario-source"})
    model_path = tmp_path / "model.yaml"
    dump_model(model, model_path)
    loaded = load_model(model_path)
    comparison = loaded.run_scenarios(
        {
            "base": {"weight": 1.0},
            "high_bid": {
                "inputs": {"bid": 15.0},
                "settings": {"seed": 23, "nsim": 40, "sampling": "lhs"},
                "weight": 2.0,
            },
            "costlier": {
                "distributions": {"cost": {"mu": 10.0}},
                "weight": 1.0,
            },
        }
    )
    manifest = comparison.to_manifest()
    assert manifest["manifest_version"] == MANIFEST_FORMAT_VERSION
    assert manifest["kind"] == SCENARIO_MANIFEST_KIND
    assert manifest["model"]["hash"] == loaded.model_hash
    assert manifest["scenario_names"] == ["base", "high_bid", "costlier"]
    assert manifest["environment"]["format"] == "skrisk-environment-v1"
    assert manifest["result"]["checksums"] == scenario_result_checksum(manifest["runs"])
    assert manifest["result_checksum"] == manifest["result"]["checksums"]["overall"]
    assert manifest["metadata"] == {"name": "scenario-source"}
    encoded = json.dumps(manifest, allow_nan=False)
    assert json.loads(encoded)["kind"] == SCENARIO_MANIFEST_KIND

    for name in comparison.scenario_names:
        run_manifest = manifest["runs"][name]
        assert run_manifest["manifest_version"] == MANIFEST_FORMAT_VERSION
        assert run_manifest["kind"] == MANIFEST_KIND
        assert run_manifest["seed"] == comparison.results[name].seed
        assert run_manifest["nsim"] == comparison.results[name].nsim
        assert run_manifest["scenario"]["name"] == name
        assert run_manifest["model"]["hash_kind"] == "canonical"
        assert run_manifest["model"]["portable"] is True
        assert len(run_manifest["model"]["hash"]) == 64
        assert run_manifest["result"]["checksums"]["overall"] == (
            comparison.results[name].result_checksum
        )
        assert run_manifest["input_data"]["hashes"]
        assert run_manifest["environment"]["packages"]["numpy"]

        replayed = loaded.replay(run_manifest)
        assert replayed.replay_verification.verified is True
        _assert_values_equal(comparison.results[name], replayed)
        assert replayed.run_config["scenario"]["name"] == name
        if name == "high_bid":
            assert replayed.seed == 23
            assert replayed.nsim == 40
            assert replayed.sampling_method == "latin_hypercube"
            assert (
                run_manifest["input_data"]["hashes"]["bid"]
                != (manifest["runs"]["base"]["input_data"]["hashes"]["bid"])
            )

    assert comparison.results["base"]["bid"] == 12.5
    assert manifest["runs"]["base"]["model"]["hash"] == loaded.model_hash
    assert manifest["runs"]["high_bid"]["model"]["hash"] != loaded.model_hash
    assert manifest["runs"]["costlier"]["model"]["hash"] != loaded.model_hash
    assert manifest["runs"]["high_bid"]["scenario"]["inputs"] == {"bid": 15.0}

    # Replaying with an altered scenario result checksum produces diagnostics.
    tampered = json.loads(json.dumps(manifest["runs"]["costlier"]))
    tampered["result"]["checksums"]["nodes"]["cost"] = "1" * 64
    with pytest.raises(ReplayMismatchError) as exc_info:
        loaded.replay(tampered)
    assert "cost" in exc_info.value.verification.mismatched_nodes
    assert exc_info.value.verification.model_hash_matches is True

    comparison_path = tmp_path / "scenarios.json"
    written_path = comparison.write_manifest(comparison_path)
    assert written_path == comparison_path
    written = load_run_manifest(comparison_path)
    assert written["kind"] == SCENARIO_MANIFEST_KIND
    assert written["result_checksum"] == manifest["result_checksum"]
    assert json.loads(comparison.manifest_json())["kind"] == SCENARIO_MANIFEST_KIND
    with pytest.raises(SerializationError, match="individual scenario manifest"):
        replay_manifest(written, model=loaded)


def test_non_integer_seed_encoding_replays_exactly(tmp_path):
    for seed in (b"bytes-seed", "text-seed", 77, np.random.SeedSequence(12345)):
        model = _model(seed=5, nsim=18)
        result = model.run(seed=seed)
        manifest = result.run_manifest()
        path = tmp_path / f"seed-{type(seed).__name__}.json"
        result.write_manifest(path)
        written = load_run_manifest(path)
        assert written["seed_encoding"]["type"] in {
            "bytes",
            "str",
            "int",
            "seed_sequence",
        }
        replayed = replay_manifest(path, model=model)
        assert replayed.replay_verification.verified is True
        _assert_values_equal(result, replayed)
        assert replayed.seed == seed or (
            isinstance(seed, np.random.SeedSequence)
            and isinstance(replayed.seed, np.random.SeedSequence)
            and seed.generate_state(4).tolist()
            == replayed.seed.generate_state(4).tolist()
        )
        if isinstance(seed, bytes):
            assert manifest["seed"] == seed.hex()
            assert manifest["seed_encoding"] == {
                "type": "bytes",
                "value": seed.hex(),
            }


def test_manifest_redacts_secrets_and_sanitizes_command_and_paths(monkeypatch):
    monkeypatch.setattr(
        "sys.argv",
        [
            "/usr/bin/python3",
            "run_script.py",
            "--token",
            "command-token-secret",
            "--api-key=command-api-secret",
            "--password=command-password-secret",
            "/home/private/user/input data.csv",
            "--output=/home/private/user/report.html",
            "https://user:password@example.com/path",
        ],
    )
    model = _model(
        metadata={
            "name": "secret-safe",
            "author": "Ada Analyst",
            "provenance": {
                "api_key": "model-api-secret",
                "token": "model-token-secret",
                "endpoint": "https://svc:endpointpass@example.com/api",
            },
            "citations": ["Reference (2026)"],
        }
    )
    result = model.run(nsim=12)
    manifest = result.run_manifest()
    encoded = json.dumps(manifest, allow_nan=False)
    for secret in (
        "command-token-secret",
        "command-api-secret",
        "command-password-secret",
        "/home/private/user",
        "user:password",
        "model-api-secret",
        "model-token-secret",
        "svc:endpointpass",
    ):
        assert secret not in encoded
    assert "[REDACTED]" in encoded
    command = manifest["command"]
    assert command["name"] == "python3"
    assert command["arguments"] == [
        "run_script.py",
        "--token",
        "[REDACTED]",
        "--api-key=[REDACTED]",
        "--password=[REDACTED]",
        "input data.csv",
        "--output=report.html",
        "https://[REDACTED]@example.com/path",
    ]
    assert manifest["metadata"]["author"] == "Ada Analyst"
    assert manifest["metadata"]["provenance"]["api_key"] == "[REDACTED]"
    assert manifest["metadata"]["provenance"]["endpoint"] == (
        "https://[REDACTED]@example.com/api"
    )
    assert manifest["metadata"]["citations"] == ["Reference (2026)"]

    relative = sanitize_command(
        [
            "/usr/bin/python3",
            str(Path.cwd() / "examples" / "models" / "miller.yaml"),
            "--seed=42",
        ]
    )
    assert relative["arguments"] == ["examples/models/miller.yaml", "--seed=42"]
    assert sanitize_command([]) == {"name": None, "arguments": [], "argv": []}

    # The environment snapshot never exposes environment variables.
    assert "env" not in manifest["environment"]
    assert "environment_variables" not in manifest["environment"]


def test_explicit_samples_manifest_and_non_replayable_error():
    model = Model(seed=1, nsim=4)
    model.add_distribution("x", "normal", {})
    model.add_output_formula("y", "x * 2")
    samples = {"x": np.array([1.0, 2.0, 3.0, 4.0])}
    result = model.run(distribution_samples=samples, chunk_size=2)
    manifest = result.run_manifest()
    assert manifest["sampling_method"] == "explicit_samples"
    explicit = manifest["input_data"]["explicit_samples"]["x"]
    assert explicit["summary"]["kind"] == "array"
    assert explicit["summary"]["dtype"] == "float64"
    assert explicit["summary"]["shape"] == [4]
    assert len(explicit["checksum"]) == 64
    assert manifest["result_checksum"] == result.result_checksum
    assert "x" in manifest["result"]["checksums"]["nodes"]
    with pytest.raises(InvalidParameterError, match="explicit distribution samples"):
        model.replay(manifest)
    with pytest.raises(InvalidParameterError, match="explicit distribution samples"):
        replay_manifest(manifest, model=model)


def test_runtime_fingerprint_and_direct_result_manifest_fallback():
    model = Model(seed=3, nsim=20)
    model.add_distribution("x", Normal(mu=0.0, sigma=1.0))
    model.add_output("y", lambda x: x * 2.0, ("x",))
    result = model.run(chunk_size=6)
    manifest = result.run_manifest()
    assert manifest["model"]["portable"] is False
    assert manifest["model"]["hash_kind"] == "runtime"
    assert len(manifest["model"]["hash"]) == 64
    assert manifest["model_hash"] == manifest["model"]["hash"]
    replayed = model.replay(manifest)
    assert replayed.replay_verification.verified is True
    _assert_values_equal(result, replayed)

    # A changed runtime callable changes the runtime fingerprint.
    changed = Model(seed=3, nsim=20)
    changed.add_distribution("x", Normal(mu=0.0, sigma=1.0))
    changed.add_output("y", lambda x: x * 3.0, ("x",))
    with pytest.raises(ReplayMismatchError) as exc_info:
        changed.replay(manifest)
    assert exc_info.value.verification.model_hash_matches is False

    # Manually constructed SimulationResults still emit complete manifests with
    # strict JSON checksums and environment/command fallbacks.
    direct = SimulationResult(
        {"value": np.array([1.0, np.nan, 3.0]), "ok": True},
        seed=5,
        nsim=3,
        metadata={"description": "direct result"},
        outputs=("value",),
    )
    direct_manifest = direct.run_manifest()
    assert direct_manifest["model"]["hash"] is None
    assert direct_manifest["environment"]["packages"]["numpy"] == np.__version__
    assert direct_manifest["result"]["checksums"]["nodes"]["value"]
    assert direct_manifest["result"]["checksums"]["outputs"] == {
        "value": direct_manifest["result"]["checksums"]["nodes"]["value"]
    }
    json.dumps(direct_manifest, allow_nan=False)
    assert direct.result_checksum == direct_manifest["result_checksum"]


def test_cli_replay_success_json_and_failure_diagnostics(tmp_path, capsys):
    model = _model(seed=7, nsim=24)
    model_path = tmp_path / "model.yaml"
    dump_model(model, model_path)
    loaded = load_model(model_path)
    result = loaded.run(chunk_size=5)
    manifest_path = tmp_path / "run.json"
    result.write_manifest(manifest_path)

    assert main(["replay", str(manifest_path), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["verified"] is True
    assert payload["result_checksum_matches"] is True
    assert payload["result_checksum_expected"] == result.result_checksum

    assert main(["replay", str(manifest_path)]) == 0
    output = capsys.readouterr().out
    assert output.startswith("Replay verified")

    assert main(["replay", str(manifest_path), "--no-verify", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["verified"] is None
    assert payload["verification_enabled"] is False
    assert payload["result_checksum"] == result.result_checksum

    # Moved manifest with explicit --model override.
    moved_dir = tmp_path / "moved"
    moved_dir.mkdir()
    moved = moved_dir / "run.json"
    write_run_manifest(result, moved)
    assert main(["replay", str(moved), "--model", str(model_path)]) == 0
    capsys.readouterr()

    tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
    tampered["result"]["checksums"]["nodes"]["profit"] = "0" * 64
    tampered_path = tmp_path / "tampered.json"
    tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
    assert main(["replay", str(tampered_path)]) == 1
    error = capsys.readouterr().err
    assert "profit" in error
    assert "checksum mismatch" in error

    assert main(["replay", str(tampered_path), "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["verified"] is False
    assert payload["mismatched_nodes"] == ["profit"]

    assert main(["replay", str(tmp_path / "missing.json")]) == 1
    assert "not found" in capsys.readouterr().err

    # Scenario comparison manifests direct users to individual run manifests.
    comparison = loaded.run_scenarios({"base": {}, "high": {"inputs": {"bid": 15.0}}})
    comparison_path = tmp_path / "scenarios.json"
    comparison.write_manifest(comparison_path)
    assert main(["replay", str(comparison_path)]) == 1
    assert "individual scenario manifest" in capsys.readouterr().err
