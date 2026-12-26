import csv
import hashlib
import runpy
import struct
import subprocess
import sys
from pathlib import Path

from skrisk import dumps_model, load_model
from skrisk.services import validate_model_object

REPO_ROOT = Path(__file__).resolve().parents[2]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
CHECKPOINTS = TUTORIAL_ROOT / "checkpoints"
DATA = TUTORIAL_ROOT / "data"
DAG_ASSETS = REPO_ROOT / "docs" / "assets" / "tutorials" / "coffee-cart"

CHECKPOINT_SPECS = {
    "step-01-baseline": {
        "nodes": 9,
        "model_hash": "38cddff77298275279c5b778cd3fcc44eedb663ec274ad504984dba5d8c5dab5",
        "result_checksum": "5d236e5e711386bc6033b92c1df614f025146a7bb1829cd85c7a5d5d3a3c53fb",
    },
    "step-02-distributions": {
        "nodes": 15,
        "model_hash": "8103c8249ce33b4e0c5d3339626caa15188523f8831f4902a83b91742b74ca67",
        "result_checksum": "6e6deb1f22739c76d79712e67b92e27fa25a41f04c0c95c91a318f44c0c0d7b8",
    },
    "step-03-capacity": {
        "nodes": 21,
        "model_hash": "aab57bddd8cf3181860863528115b33b46128dcb982cec071991cf54a04a45ae",
        "result_checksum": "73a913c648cb87e1f6fcbe8e9f011293f3907c36062fb3596c9d7d64da06e81f",
    },
    "step-04-festival": {
        "nodes": 31,
        "model_hash": "5a8a9d84a02a76ebdeb4b8fc62d0b3c67fb1f1ac83d3a68eccf9a7d639fc9d63",
        "result_checksum": "c0c2a5cee2d04d6163986f4a6bceceeb70b19899f6a37130be653f220cd2c85f",
    },
}


def test_coffee_cart_data_is_deterministic_and_documented():
    generator = DATA / "generate_riverbend_sales.py"
    completed = subprocess.run(
        [sys.executable, str(generator), "--check"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "rows=626" in completed.stdout

    data_path = DATA / "riverbend_sales.csv"
    digest = hashlib.sha256(data_path.read_bytes()).hexdigest()
    provenance = (DATA / "PROVENANCE.md").read_text(encoding="utf-8")
    assert digest in provenance
    with data_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 626
    assert rows[0]["date"] == "2024-01-02"
    assert rows[-1]["date"] == "2025-12-31"
    assert set(rows[0]) == {
        "date",
        "month",
        "day_of_week",
        "is_weekend",
        "weather",
        "temperature_f",
        "cups_sold",
        "catering_requests",
    }
    assert {row["day_of_week"] for row in rows} == {
        "Tuesday",
        "Wednesday",
        "Thursday",
        "Friday",
        "Saturday",
        "Sunday",
    }
    assert len({row["month"] for row in rows}) == 24


def test_coffee_cart_setup_checkpoint_runs_cleanly(tmp_path):
    script = CHECKPOINTS / "step-00-setup.py"
    completed = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    assert "Riverbend Coffee setup OK" in completed.stdout
    assert list(tmp_path.iterdir()) == []


def test_coffee_cart_python_and_yaml_checkpoints_match(tmp_path):
    for slug, expected in CHECKPOINT_SPECS.items():
        script = CHECKPOINTS / f"{slug}.py"
        yaml_path = CHECKPOINTS / f"{slug}.yaml"

        namespace = runpy.run_path(str(script))
        python_model = namespace["build_model"]()
        yaml_model = load_model(yaml_path)

        python_report = validate_model_object(python_model)
        yaml_report = validate_model_object(yaml_model)
        assert python_report.is_valid, [str(issue) for issue in python_report.errors]
        assert python_report.warnings == []
        assert yaml_report.is_valid, [str(issue) for issue in yaml_report.errors]
        assert yaml_report.warnings == []

        assert len(python_model.node_names) == expected["nodes"]
        assert python_model.model_hash == expected["model_hash"]
        assert yaml_model.model_hash == python_model.model_hash
        assert yaml_path.read_text(encoding="utf-8") == dumps_model(python_model)

        python_result = python_model.run()
        yaml_result = yaml_model.run()
        assert python_result.result_checksum == expected["result_checksum"]
        assert yaml_result.result_checksum == python_result.result_checksum

        completed = subprocess.run(
            [sys.executable, str(script)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        assert "Nodes:" in completed.stdout
        assert "Model hash:" in completed.stdout
        assert list(tmp_path.iterdir()) == []


def test_coffee_cart_dag_assets_are_current_and_screenshots_exist():
    script = REPO_ROOT / "scripts" / "generate_tutorial_dags.py"
    namespace = runpy.run_path(str(script))
    generated = namespace["generate_tutorial_dags"](
        checkpoints_dir=CHECKPOINTS,
        output_dir=DAG_ASSETS,
        formats=["svg", "mermaid", "unicode"],
        include_diff=True,
        check=True,
    )
    names = {path.name for path in generated}
    for slug in CHECKPOINT_SPECS:
        assert f"dag-{slug}.svg" in names
        assert f"dag-{slug}.mmd" in names
        assert f"dag-{slug}.txt" in names
    for slug in list(CHECKPOINT_SPECS)[1:]:
        assert f"dag-{slug}-diff.svg" in names
        assert f"dag-{slug}-diff.txt" in names

    for step in range(1, 5):
        screenshot = DAG_ASSETS / f"workbench-model-step-0{step}.png"
        assert screenshot.is_file(), screenshot
        data = screenshot.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert width >= 1280
        assert height >= 760
        assert len(data) > 20_000
