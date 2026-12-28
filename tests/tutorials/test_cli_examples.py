"""Riverbend Coffee CLI tutorial workflow and DAG-diff command examples."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from skrisk import load_model, verify_reproducibility_package
from support import CHECKPOINTS, FINAL_MODEL, MODEL_HASH, REPO_ROOT


def test_coffee_cart_cli_json_workflow_exit_codes_and_artifacts(tmp_path):
    model_path = FINAL_MODEL
    model_hash = MODEL_HASH

    def run_cli(*args: str, cwd: Path = tmp_path):
        return subprocess.run(
            [sys.executable, "-m", "skrisk", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )

    valid = run_cli("validate", str(model_path), "--json")
    assert valid.returncode == 0, valid.stdout + valid.stderr
    assert json.loads(valid.stdout)["valid"] is True

    invalid_path = tmp_path / "invalid.yaml"
    invalid_path.write_text("format_version: 1\nunknown_key: true\n", encoding="utf-8")
    invalid = run_cli("validate", str(invalid_path), "--json")
    assert invalid.returncode == 1
    invalid_payload = json.loads(invalid.stdout)
    assert invalid_payload["valid"] is False
    assert invalid_payload["errors"][0]["code"] == "schema_validation"

    usage = run_cli("run", str(model_path))
    assert usage.returncode == 2

    schema = run_cli("schema", "--json")
    assert schema.returncode == 0, schema.stderr
    assert json.loads(schema.stdout)["type"] == "object"

    graph = run_cli("graph", str(model_path), "--json")
    assert graph.returncode == 0, graph.stderr
    graph_payload = json.loads(graph.stdout)
    assert graph_payload["status"] == "ok"
    assert graph_payload["node_count"] == 31
    assert graph_payload["edge_count"] == 35

    run_dir = tmp_path / "cli-run"
    run_completed = run_cli(
        "run",
        str(model_path),
        "--output",
        str(run_dir),
        "--seed",
        "42",
        "--nsim",
        "128",
        "--sampler",
        "latin_hypercube",
        "--json",
    )
    assert run_completed.returncode == 0, run_completed.stdout + run_completed.stderr
    run_payload = json.loads(run_completed.stdout)
    expected_result = load_model(model_path).run(
        seed=42, nsim=128, sampling="latin_hypercube"
    )
    assert run_payload["model_hash"] == model_hash
    assert run_payload["result_checksum"] == expected_result.result_checksum
    assert {
        "manifest.json",
        "results.json",
        "summary.csv",
        "samples.csv",
    } <= {path.name for path in run_dir.iterdir()}

    replay = run_cli(
        "replay",
        str(run_dir / "manifest.json"),
        "--model",
        str(model_path),
        "--json",
    )
    assert replay.returncode == 0, replay.stdout + replay.stderr
    replay_payload = json.loads(replay.stdout)
    assert replay_payload["verified"] is True
    assert replay_payload["model_hash_matches"] is True
    assert replay_payload["result_checksum_matches"] is True

    export_path = tmp_path / "tutorial-package.tar.gz"
    export = run_cli(
        "export",
        str(model_path),
        "--output",
        str(export_path),
        "--seed",
        "42",
        "--nsim",
        "128",
        "--no-report",
        "--archive-format",
        "tar.gz",
        "--overwrite",
        "--json",
        cwd=REPO_ROOT,
    )
    assert export.returncode == 0, export.stdout + export.stderr
    export_payload = json.loads(export.stdout)
    assert export_payload["status"] == "ok"
    assert export_payload["archive_format"] == "tar.gz"
    assert export_payload["model"] == str(model_path)
    assert export_payload["package_manifest"]["model"]["hash"] == model_hash
    assert export_payload["package_manifest"]["report"]["included"] is False
    assert export_path.is_file()
    assert verify_reproducibility_package(export_path)["valid"] is True


def test_coffee_cart_cli_graph_diff_example_highlights_changes(tmp_path):
    def run_cli(*args: str):
        return subprocess.run(
            [sys.executable, "-m", "skrisk", *args],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )

    previous = CHECKPOINTS / "step-03-capacity.yaml"
    current = CHECKPOINTS / "step-04-festival.yaml"
    human = run_cli(
        "graph",
        str(current),
        "--diff-from",
        str(previous),
        "--compact",
    )
    assert human.returncode == 0, human.stdout + human.stderr
    for expected in (
        "Diff legend: + added",
        "Diff against previous model: Riverbend Coffee: second cart and festival contract",
        "Added nodes (10):",
        "Changed nodes (1):",
        "Added edges (11):",
        "[+]",
        "[~]",
    ):
        assert expected in human.stdout, (expected, human.stdout)

    machine = run_cli(
        "graph",
        str(current),
        "--diff-from",
        str(previous),
        "--json",
    )
    assert machine.returncode == 0, machine.stdout + machine.stderr
    payload = json.loads(machine.stdout)
    diff = payload["diff"]
    assert payload["status"] == "ok"
    assert diff["enabled"] is True
    assert {
        "festival_quote",
        "festival_competitor_multipliers",
        "festival_quote_prep_cost",
        "festival_win",
        "festival_profit",
        "total_profit",
    } <= set(diff["added_nodes"])
    assert set(diff["changed_nodes"]) == {"monthly_profit"}
    assert payload["node_count"] == 31
    assert payload["edge_count"] == 35
    assert len(payload["graph"]["nodes"]) == 31
    assert len(payload["graph"]["edges"]) == 35
    assert diff["counts"]["added_nodes"] == len(diff["added_nodes"])
    assert diff["counts"]["added_edges"] == len(diff["added_edges"])
    assert list(tmp_path.iterdir()) == []
