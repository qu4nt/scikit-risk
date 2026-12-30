"""Quarto/Typst tutorial report and DAG verification for the report CI job."""

from __future__ import annotations

import json
import subprocess
import sys

from pypdf import PdfReader
from skrisk import load_model, render_report
from support import (
    CHECKPOINTS,
    FINAL_MODEL,
    MODEL_HASH,
    REPO_ROOT,
    require_quarto,
    require_typst,
)


def test_tutorial_reporting_checkpoint_renders_with_quarto(tmp_path):
    require_quarto()
    completed = subprocess.run(
        [sys.executable, str(CHECKPOINTS / "step-13-reporting.py")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    for token in (
        "Bundle kind: skrisk.report-bundle version=1",
        "Model DAG: enabled=True node_count=31 edge_count=35",
        "Rendered HTML checked: True",
    ):
        assert token in completed.stdout, token
    assert "Quarto render: formats=html report_json=report.json" in completed.stdout
    assert list(tmp_path.iterdir()) == []


def test_tutorial_report_bundle_renders_dag_and_all_formats_with_typst(tmp_path):
    require_quarto()
    require_typst()
    model = load_model(FINAL_MODEL)
    result = model.run(seed=42, nsim=64)
    output_dir = tmp_path / "tutorial-report"
    artifacts = render_report(
        model,
        result,
        output_dir,
        formats=("html", "pdf", "docx"),
        keep_source=True,
        overwrite=True,
    )
    assert set(artifacts.rendered) == {"html", "pdf", "docx"}
    for format_name in ("html", "pdf", "docx"):
        assert artifacts.rendered[format_name].is_file(), format_name
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    assert "Riverbend Coffee: second cart and festival contract" in html
    assert "Model structure" in html
    assert model.model_hash in html
    assert result.result_checksum in html
    assert artifacts.model_dag_svg is not None
    assert artifacts.model_dag_png is not None
    assert artifacts.model_dag_svg.is_file()
    assert artifacts.model_dag_png.is_file()
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    assert contract["model"]["hash"] == MODEL_HASH
    assert contract["model_dag"]["enabled"] is True
    assert contract["model_dag"]["node_count"] == 31
    assert contract["model_dag"]["edge_count"] == 35
    assert PdfReader(str(artifacts.rendered["pdf"])).pages
    assert (REPO_ROOT / "scripts" / "generate_tutorial_dags.py").is_file()
    assert list(tmp_path.iterdir()) == [output_dir]
