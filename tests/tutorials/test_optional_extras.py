"""Optional tutorial extras with explicit skip/require behavior.

By default a missing optional dependency skips with the install command and
the environment variable that turns the check into a hard failure. CI sets the
matching ``SKRISK_REQUIRE_*`` variable for each dedicated optional job so a
missing extra cannot silently skip.
"""

from __future__ import annotations

import json
import subprocess
import sys

import pytest
import support
from skrisk import (
    environment_snapshot,
    export_results,
    load_csv,
    load_excel,
    load_model,
)
from support import (
    DATA,
    FINAL_MODEL,
    TUTORIAL_ROOT,
    require_excel_extra,
    require_execute_extra,
    require_parquet_extra,
    require_plot_extra,
    require_quarto,
    require_ui_extra,
)


def test_optional_requirement_gate_fails_clearly_when_missing(monkeypatch):
    monkeypatch.setenv("SKRISK_REQUIRE_TEST_EXTRA", "1")
    with pytest.raises(pytest.fail.Exception) as excinfo:
        support.require_module(
            "skrisk_missing_optional_test_module",
            env_var="SKRISK_REQUIRE_TEST_EXTRA",
            extra="excel",
            description="test optional extra",
        )
    message = str(excinfo.value)
    assert "SKRISK_REQUIRE_TEST_EXTRA=1 requires test optional extra" in message
    assert "uv sync --locked --extra excel" in message


def test_optional_requirement_gate_skips_with_install_hint(monkeypatch):
    monkeypatch.delenv("SKRISK_REQUIRE_TEST_EXTRA", raising=False)
    with pytest.raises(pytest.skip.Exception) as excinfo:
        support.require_module(
            "skrisk_missing_optional_test_module",
            env_var="SKRISK_REQUIRE_TEST_EXTRA",
            extra="parquet",
            description="test optional extra",
        )
    message = str(excinfo.value)
    assert "test optional extra" in message
    assert "uv sync --locked --extra parquet" in message
    assert "SKRISK_REQUIRE_TEST_EXTRA=1" in message


def test_plot_extra_tutorial_visualization_stack(tmp_path):
    require_plot_extra()
    import seaborn

    assert seaborn.__version__
    model = load_model(FINAL_MODEL)
    result = model.run(seed=42, nsim=512)
    chart_path = tmp_path / "plot-extra-histogram.png"
    figure = result.histogram("total_profit", save_path=chart_path, close=True)
    figure.clear()
    assert chart_path.is_file()
    assert chart_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert list(tmp_path.iterdir()) == [chart_path]
    assert "seaborn" in environment_snapshot()["packages"]


def test_ui_extra_tutorial_workbench_available():
    require_ui_extra()
    import nicegui
    from skrisk.ui import is_available

    assert nicegui.__version__
    assert is_available() is True


def test_coffee_cart_optional_excel_path(tmp_path):
    require_excel_extra()
    loaded = load_csv(
        DATA / "riverbend_sales.csv",
        required_columns=("date", "cups_sold", "weather", "is_weekend"),
    )
    xlsx_path = tmp_path / "sales.xlsx"
    loaded.data.to_excel(xlsx_path, index=False, sheet_name="sales")
    loaded_xlsx = load_excel(
        xlsx_path,
        sheet_name="sales",
        required_columns=("cups_sold", "weather"),
        dtypes={"cups_sold": "float64"},
    )
    assert loaded_xlsx.rows == 626
    assert loaded_xlsx.format == "xlsx"
    assert [float(value) for value in loaded_xlsx.column_values("cups_sold")] == [
        float(value) for value in loaded.column_values("cups_sold")
    ]
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "skrisk",
            "fit",
            str(xlsx_path),
            "--column",
            "cups_sold",
            "--candidates",
            "normal",
            "--method",
            "mle",
            "--seed",
            "42",
            "--n-mc-samples",
            "0",
            "--json",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["best"]["distribution"] == "normal"


def test_coffee_cart_optional_parquet_export(tmp_path):
    require_parquet_extra()
    model = load_model(FINAL_MODEL)
    result = model.run(seed=42, nsim=128)
    artifacts = export_results(
        result,
        tmp_path / "parquet",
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
    assert {"samples.parquet", "summary.parquet", "risk_metrics.parquet"} <= set(
        artifacts.files
    )
    import pandas as pd

    samples = pd.read_parquet(artifacts.files["samples.parquet"])
    summary = pd.read_parquet(artifacts.files["summary.parquet"])
    risk = pd.read_parquet(artifacts.files["risk_metrics.parquet"])
    assert len(samples) == 128
    assert list(samples.columns) == ["total_profit"]
    assert float(summary.iloc[0]["mean"]) == pytest.approx(
        float(result["total_profit"].mean())
    )
    assert float(risk.iloc[0]["var_95"]) == pytest.approx(
        result.risk_metrics(
            nodes=["total_profit"], confidence_levels=(0.95,), tail="lower"
        )["total_profit"].var_at(0.95)
    )


def test_execute_extra_renders_executable_tutorial_manuscript(tmp_path):
    require_execute_extra()
    require_quarto()
    from skrisk import render_report

    model = load_model(FINAL_MODEL)
    result = model.run(seed=42, nsim=64)
    output_dir = tmp_path / "executable-manuscript"
    artifacts = render_report(
        model,
        result,
        output_dir,
        audience="academic",
        executable=True,
        formats=("html",),
        keep_source=True,
    )
    assert artifacts.command
    assert "--execute" in artifacts.command
    assert "--no-execute" not in artifacts.command
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    assert "Verified: True" in html
    assert result.result_checksum in html
    assert model.model_hash in html
    assert artifacts.project_dir is not None
    assert (artifacts.project_dir / "model.yaml").is_file()
    assert (artifacts.project_dir / "_sections" / "appendices.qmd").is_file()
    assert (TUTORIAL_ROOT / "reference_model.py").is_file()
