import hashlib
import json
import os
import shutil

import pytest
from skrisk import Model, Normal
from skrisk.reporting import (
    REPORT_BUNDLE_KIND,
    REPORT_BUNDLE_VERSION,
    render_report,
)
from skrisk.scenarios import run_scenarios
from skrisk.sensitivity import sensitivity_analysis


def _require_quarto() -> str:
    executable = shutil.which("quarto")
    if executable is None:
        if os.environ.get("SKRISK_REQUIRE_QUARTO") == "1":
            pytest.fail(
                "SKRISK_REQUIRE_QUARTO=1 but the Quarto CLI is not installed.",
                pytrace=False,
            )
        pytest.skip("Quarto CLI is not available; install Quarto to run render tests.")
    return executable


def _model() -> Model:
    model = Model(
        seed=42,
        nsim=120,
        metadata={
            "title": "Quarto Smoke Report",
            "subtitle": "Headless rendering test",
            "description": "End-to-end report bundle rendering with precomputed results.",
            "authors": ["Alice Example", "Bob Example"],
            "organization": "Qu4nt",
            "client": "Smoke Client",
            "date": "2026-12-23",
            "assumptions": [
                "Demand and cost are jointly normal with target correlation -0.35.",
                "Price is held constant within a simulation.",
            ],
            "citations": [
                "Doe, Jane (2026). Smoke Report Methodology. Example Press.",
            ],
            "units": {"profit": "USD"},
        },
        report_settings={"formats": ["html"], "include_plots": True},
    )
    model.add_input("price", 10.0, "Unit price")
    model.add_distribution("demand", Normal(mu=100.0, sigma=10.0))
    model.add_distribution("cost", Normal(mu=20.0, sigma=5.0))
    model.set_correlations(["demand", "cost"], [[1.0, -0.35], [-0.35, 1.0]])
    model.add_output_formula(
        "profit",
        "price * demand - cost",
        description="Total profit",
    )
    return model


@pytest.mark.parametrize("with_quarto_source", [False, True])
def test_quarto_report_renders_headless_from_precomputed_bundle(
    tmp_path, monkeypatch, with_quarto_source
):
    _require_quarto()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    model = _model()
    result = model.run()
    sensitivity = sensitivity_analysis(result, "profit")
    scenarios = run_scenarios(
        model,
        {
            "base": {"description": "Base case"},
            "high_price": {
                "description": "Higher price",
                "inputs": {"price": 12.0},
            },
        },
        seed=42,
        nsim=50,
    )
    calls = {"count": 0}

    def forbidden_run(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("rendering must never re-run simulations")

    monkeypatch.setattr(model, "run", forbidden_run)
    output_dir = tmp_path / "rendered-report"
    artifacts = render_report(
        model,
        result,
        output_dir,
        sensitivity=sensitivity,
        scenarios=scenarios,
        confidence_levels=(0.90, 0.95),
        keep_source=with_quarto_source,
    )

    assert calls["count"] == 0
    assert artifacts.output_dir == output_dir
    assert artifacts.quarto_version
    assert artifacts.command[:2] == (shutil.which("quarto"), "render")
    assert "--no-execute" in artifacts.command
    assert list(artifacts.rendered) == ["html"]
    rendered_path = artifacts.rendered["html"]
    assert rendered_path == output_dir / "report.html"
    assert rendered_path.is_file()
    assert artifacts.report_json.is_file()
    assert artifacts.manifest_path.is_file()
    assert artifacts.bibliography_path.is_file()
    assert [path.name for path in artifacts.figures] == [
        "profit_histogram.png",
        "profit_tornado.png",
    ]
    assert all(path.is_file() for path in artifacts.figures)
    assert all(
        path.resolve().is_relative_to(output_dir.resolve())
        for path in [
            artifacts.report_json,
            artifacts.manifest_path,
            artifacts.bibliography_path,
            *artifacts.figures,
            rendered_path,
        ]
    )
    if with_quarto_source:
        assert artifacts.project_dir == output_dir / "quarto-source"
        assert (artifacts.project_dir / "report.qmd").is_file()
        assert (artifacts.project_dir / "_quarto.yml").is_file()
        assert not (artifacts.project_dir / ".quarto").exists()
        assert not (artifacts.project_dir / "_output").exists()
    else:
        assert artifacts.project_dir is None
    assert list(cwd.iterdir()) == []

    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    assert contract["kind"] == REPORT_BUNDLE_KIND
    assert contract["format_version"] == REPORT_BUNDLE_VERSION
    assert contract["metadata"]["title"] == "Quarto Smoke Report"
    manifest = json.loads(artifacts.manifest_path.read_text(encoding="utf-8"))
    assert manifest == result.run_manifest()
    assert (
        hashlib.sha256(artifacts.manifest_path.read_bytes()).hexdigest()
        == (contract["provenance"]["manifest_sha256"])
    )
    html = rendered_path.read_text(encoding="utf-8")
    assert "Quarto Smoke Report" in html
    assert "Headless rendering test" in html
    assert "Alice Example" in html
    assert "Assumptions" in html
    assert "Demand and cost are jointly normal" in html
    assert "distributions" in html.lower()
    assert "Correlations" in html
    assert "Summary statistics" in html
    assert "Risk metrics" in html
    assert "Sensitivity" in html
    assert "Scenario comparison" in html
    assert "Figures" in html
    assert "Provenance and reproducibility" in html
    assert "References" in html
    assert "Doe" in html
    assert "data:image/png;base64" in html
    assert contract["provenance"]["result_checksum"] == result.result_checksum
