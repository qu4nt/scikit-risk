#!/usr/bin/env python3
"""Riverbend Coffee chapter 11: portable YAML, JSON Schema, CLI and data formats."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from skrisk import (
    dump_model,
    dumps_model,
    export_results,
    load_csv,
    load_excel,
    load_model,
    loads_model,
    model_from_dict,
    model_schema,
    model_schema_json,
    model_to_dict,
    validate_model_dict,
    validate_model_file,
)
from skrisk.services import validate_model_object

REPO_ROOT = Path(__file__).resolve().parents[4]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
FINAL_MODEL_PATH = REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"
CHECKPOINT_YAML_PATH = TUTORIAL_ROOT / "checkpoints" / "step-11-yaml-cli.yaml"
SOURCE_CSV_PATH = TUTORIAL_ROOT / "data" / "riverbend_sales.csv"


def build_model():
    """Load the consolidated final model (the chapter 11 checkpoint model)."""
    return load_model(CHECKPOINT_YAML_PATH)


def _run_cli(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "skrisk", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _optional_extras() -> tuple[bool, bool]:
    return (
        importlib.util.find_spec("openpyxl") is not None,
        importlib.util.find_spec("pyarrow") is not None,
    )


def main() -> int:
    model = build_model()
    validation = validate_model_file(CHECKPOINT_YAML_PATH)
    object_validation = validate_model_object(model)
    assert validation.is_valid, [str(issue) for issue in validation.errors]
    assert validation.warnings == []
    assert object_validation.is_valid and object_validation.warnings == []
    assert model.model_hash == load_model(FINAL_MODEL_PATH).model_hash
    assert CHECKPOINT_YAML_PATH.read_text(encoding="utf-8") == dumps_model(model)
    schema = model_schema()
    schema_text = model_schema_json()
    assert schema["type"] == "object"
    assert "properties" in schema and "metadata" in schema["properties"]
    assert json.loads(schema_text) == schema

    result = model.run()
    assert result.model_hash == model.model_hash
    assert result.nsim == 4_096
    assert result.sampling_method == "latin_hypercube"

    with tempfile.TemporaryDirectory(prefix="riverbend-step-11-") as raw:
        work = Path(raw)
        (work / "cwd").mkdir()
        roundtrip_path = work / "roundtrip.yaml"
        dump_model(model, roundtrip_path)
        loaded = loads_model(roundtrip_path.read_text(encoding="utf-8"))
        assert loaded.model_hash == model.model_hash
        assert model_from_dict(model_to_dict(model)).model_hash == model.model_hash
        assert validate_model_dict(model_to_dict(model)).is_valid
        cwd = work / "cwd"
        invalid_path = work / "invalid.yaml"
        invalid_path.write_text(
            "format_version: 1\nunknown_key: true\n", encoding="utf-8"
        )

        valid_cli = _run_cli("validate", str(FINAL_MODEL_PATH), "--json", cwd=cwd)
        assert valid_cli.returncode == 0, valid_cli.stdout + valid_cli.stderr
        valid_payload = json.loads(valid_cli.stdout)
        assert valid_payload["status"] == "ok"
        assert valid_payload["valid"] is True
        assert valid_payload["error_count"] == 0

        invalid_cli = _run_cli("validate", str(invalid_path), "--json", cwd=cwd)
        assert invalid_cli.returncode == 1
        invalid_payload = json.loads(invalid_cli.stdout)
        assert invalid_payload["status"] == "invalid"
        assert invalid_payload["valid"] is False
        assert invalid_payload["error_count"] == 1
        assert invalid_payload["errors"][0]["code"] == "schema_validation"

        usage_cli = _run_cli("run", str(FINAL_MODEL_PATH), cwd=cwd)
        assert usage_cli.returncode == 2
        assert "output" in (usage_cli.stdout + usage_cli.stderr).lower()

        schema_cli = _run_cli("schema", "--json", cwd=cwd)
        assert schema_cli.returncode == 0, schema_cli.stderr
        assert json.loads(schema_cli.stdout)["type"] == "object"

        run_dir = work / "cli-run"
        run_cli = _run_cli(
            "run",
            str(FINAL_MODEL_PATH),
            "--output",
            str(run_dir),
            "--seed",
            "42",
            "--nsim",
            "256",
            "--sampler",
            "latin_hypercube",
            "--json",
            cwd=cwd,
        )
        assert run_cli.returncode == 0, run_cli.stdout + run_cli.stderr
        run_payload = json.loads(run_cli.stdout)
        expected_small = model.run(seed=42, nsim=256, sampling="latin_hypercube")
        assert run_payload["status"] == "ok"
        assert run_payload["model_hash"] == model.model_hash
        assert run_payload["result_checksum"] == expected_small.result_checksum
        assert {
            "manifest.json",
            "results.json",
            "summary.csv",
            "samples.csv",
        } <= {path.name for path in run_dir.iterdir()}
        assert list(cwd.iterdir()) == []

        graph_cli = _run_cli("graph", str(FINAL_MODEL_PATH), "--json", cwd=cwd)
        assert graph_cli.returncode == 0, graph_cli.stderr
        graph_payload = json.loads(graph_cli.stdout)
        assert graph_payload["status"] == "ok"
        assert graph_payload["node_count"] == 31
        assert graph_payload["edge_count"] == 35

        init_path = work / "init.yaml"
        init_cli = _run_cli(
            "init",
            str(init_path),
            "--name",
            "riverbend-scratch",
            "--json",
            cwd=cwd,
        )
        assert init_cli.returncode == 0, init_cli.stderr
        assert init_path.is_file()

        loaded_csv = load_csv(
            SOURCE_CSV_PATH,
            required_columns=("date", "cups_sold", "weather", "is_weekend"),
        )
        assert loaded_csv.rows == 626
        assert loaded_csv.file_hash
        assert loaded_csv.column_hash("cups_sold")

        csv_dir = work / "csv-export"
        csv_artifacts = export_results(
            result,
            csv_dir,
            formats=("csv",),
            nodes=["total_profit"],
            include_samples=True,
            include_summary=True,
            include_risk_metrics=True,
            include_metadata=True,
            include_manifest=False,
            confidence_levels=(0.90, 0.95),
            tail="lower",
            overwrite=True,
        )
        assert {
            "samples.csv",
            "summary.csv",
            "risk_metrics.csv",
            "metadata.json",
        } <= set(csv_artifacts.files)

        has_excel, has_parquet = _optional_extras()
        if has_excel:
            xlsx_path = work / "sales.xlsx"
            loaded_csv.data.to_excel(xlsx_path, index=False, sheet_name="sales")
            loaded_xlsx = load_excel(
                xlsx_path,
                sheet_name="sales",
                required_columns=("cups_sold", "weather"),
                dtypes={"cups_sold": "float64"},
            )
            assert loaded_xlsx.rows == 626
            assert loaded_xlsx.format == "xlsx"
            assert [
                float(value) for value in loaded_xlsx.column_values("cups_sold")
            ] == [float(value) for value in loaded_csv.column_values("cups_sold")]
            xlsx_status = f"XLSX load: {loaded_xlsx.rows} rows"
        else:
            xlsx_status = (
                "XLSX load: skipped (install 'uv sync --extra excel' or "
                "'uv add \"scikit-risk[excel]\"')"
            )

        if has_parquet:
            parquet_dir = work / "parquet-export"
            parquet_artifacts = export_results(
                result,
                parquet_dir,
                formats=("parquet",),
                nodes=["total_profit"],
                include_samples=True,
                include_summary=True,
                include_risk_metrics=True,
                include_metadata=True,
                include_manifest=False,
                confidence_levels=(0.90, 0.95),
                tail="lower",
                overwrite=True,
            )
            assert "samples.parquet" in parquet_artifacts.files
            assert "summary.parquet" in parquet_artifacts.files
            assert "risk_metrics.parquet" in parquet_artifacts.files
            parquet_status = f"Parquet export: {len(parquet_artifacts.files)} files"
        else:
            parquet_status = (
                "Parquet export: skipped (install 'uv sync --extra parquet' or "
                "'uv add \"scikit-risk[parquet]\"')"
            )

        assert list(cwd.iterdir()) == []

    print(f"Nodes: {len(model.node_names)}")
    print(f"Model hash: {model.model_hash}")
    print(
        f"Model YAML roundtrip: {CHECKPOINT_YAML_PATH.read_text(encoding='utf-8') == dumps_model(model)}"
    )
    print(f"Schema title: {schema.get('title', 'model-v1')}")
    print(f"CLI validate: exit={valid_cli.returncode} status={valid_payload['status']}")
    print(
        "CLI invalid model: "
        f"exit={invalid_cli.returncode} status={invalid_payload['status']} "
        f"code={invalid_payload['errors'][0]['code']}"
    )
    print(f"CLI usage error: exit={usage_cli.returncode}")
    print(
        "CLI run: "
        f"exit={run_cli.returncode} nsim={run_payload['nsim']} "
        f"checksum={run_payload['result_checksum']}"
    )
    print(
        "CLI graph: "
        f"nodes={graph_payload['node_count']} edges={graph_payload['edge_count']}"
    )
    print(f"CSV load: {loaded_csv.rows} rows file_hash={loaded_csv.file_hash}")
    print("CSV export: " + ", ".join(sorted(csv_artifacts.files)))
    print(xlsx_status)
    print(parquet_status)
    print(f"Expected total profit: {result['total_profit'].mean():,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
