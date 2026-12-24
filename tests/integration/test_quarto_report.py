import hashlib
import json
import os
import shutil
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfReader
from skrisk import Model, Normal, dump_model
from skrisk.cli import EXIT_OK, app
from skrisk.reporting import (
    REPORT_BUNDLE_KIND,
    REPORT_BUNDLE_VERSION,
    build_report_bundle,
    copy_report_template,
    render_report,
    render_report_bundle,
)
from skrisk.scenarios import run_scenarios
from skrisk.sensitivity import sensitivity_analysis
from typer.testing import CliRunner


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


def _available_formats() -> tuple[str, ...]:
    if shutil.which("typst") is not None:
        return ("html", "pdf", "docx")
    if os.environ.get("SKRISK_REQUIRE_TYPST") == "1":
        pytest.fail(
            "SKRISK_REQUIRE_TYPST=1 but the Typst CLI is not installed.",
            pytrace=False,
        )
    return ("html", "docx")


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


def _assert_html_report(path, *, expected_formats: tuple[str, ...]) -> None:
    content = path.read_text(encoding="utf-8")
    for text in (
        "Quarto Smoke Report",
        "Headless rendering test",
        "Alice Example",
        "Assumptions",
        "Demand and cost are jointly normal",
        "Correlations",
        "Summary statistics",
        "Risk metrics",
        "Sensitivity",
        "Scenario comparison",
        "Figures",
        "Provenance and reproducibility",
        "References",
        "Doe",
        "profit",
    ):
        assert text in content
    assert "data:image/png;base64" in content


def _docx_content(path):
    with zipfile.ZipFile(path) as archive:
        tree = ET.fromstring(archive.read("word/document.xml"))
        namespace = {
            "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        }
        text = " ".join(node.text or "" for node in tree.findall(".//w:t", namespace))
        tables = len(tree.findall(".//w:tbl", namespace))
        media = [name for name in archive.namelist() if name.startswith("word/media/")]
    return text, tables, media


def _pdf_content(path):
    reader = PdfReader(str(path))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    images = 0
    for page in reader.pages:
        resources = page.get("/Resources") or {}
        xobjects = resources.get("/XObject")
        if xobjects is None:
            continue
        for value in xobjects.get_object().values():
            if value.get_object().get("/Subtype") == "/Image":
                images += 1
    return reader, text, images


def test_quarto_report_renders_all_formats_with_expected_content(tmp_path, monkeypatch):
    _require_quarto()
    formats = _available_formats()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    model = _model()
    result = model.run()
    output_dir = tmp_path / "all-formats"
    artifacts = render_report(model, result, output_dir, formats=formats)

    assert list(artifacts.rendered) == list(formats)
    assert len(artifacts.commands) == len(formats)
    assert artifacts.command == artifacts.commands[0]
    assert "--no-clean" in artifacts.command
    assert list(cwd.iterdir()) == []
    for format_name in formats:
        assert artifacts.rendered[format_name] == output_dir / f"report.{format_name}"
        assert artifacts.rendered[format_name].is_file()
    assert any(
        "--to" in command and "typst" in command for command in artifacts.commands
    ) == ("pdf" in formats)

    html_path = artifacts.rendered["html"]
    _assert_html_report(html_path, expected_formats=formats)

    docx_path = artifacts.rendered["docx"]
    docx_text, docx_tables, docx_media = _docx_content(docx_path)
    for text in (
        "Quarto Smoke Report",
        "Headless rendering test",
        "Alice Example",
        "Assumptions",
        "Correlations",
        "Summary statistics",
        "Risk metrics",
        "Sensitivity",
        "Scenario comparison",
        "Figures",
        "Provenance and reproducibility",
        "References",
        "Doe",
        "profit",
    ):
        assert text in docx_text
    assert docx_tables >= 5
    assert len(docx_media) >= 2

    if "pdf" in formats:
        pdf_path = artifacts.rendered["pdf"]
        reader, pdf_text, pdf_images = _pdf_content(pdf_path)
        assert len(reader.pages) >= 1
        for text in (
            "Quarto Smoke Report",
            "Alice Example",
            "Assumptions",
            "Summary statistics",
            "Risk metrics",
            "Sensitivity",
            "Scenario comparison",
            "Figures",
            "Provenance and reproducibility",
            "References",
            "Doe",
        ):
            assert text in pdf_text
        assert pdf_images >= 2
        assert pdf_path.read_bytes().startswith(b"%PDF-")


def test_quarto_report_rendering_is_deterministic_for_fixed_bundle(tmp_path):
    _require_quarto()
    formats = _available_formats()
    model = _model()
    result = model.run()
    bundle = build_report_bundle(model, result)
    first = render_report_bundle(bundle, tmp_path / "first", formats=formats)
    second = render_report_bundle(bundle, tmp_path / "second", formats=formats)
    for format_name in formats:
        assert first.rendered[format_name].read_bytes() == (
            second.rendered[format_name].read_bytes()
        )
    assert first.report_json.read_bytes() == second.report_json.read_bytes()
    assert first.manifest_path.read_bytes() == second.manifest_path.read_bytes()
    assert first.bibliography_path.read_bytes() == second.bibliography_path.read_bytes()
    for first_figure, second_figure in zip(first.figures, second.figures, strict=True):
        assert first_figure.read_bytes() == second_figure.read_bytes()


def test_cli_report_renders_formats_and_bundle_input(tmp_path, monkeypatch):
    _require_quarto()
    formats = _available_formats()
    model_path = tmp_path / "model.yaml"
    cli_model = _model()
    cli_model.metadata = {
        "title": "CLI Quarto Report",
        "authors": ["Alice Example"],
        "description": "CLI report smoke test",
        "assumptions": ["Demand and cost are jointly normal."],
        "citations": ["Doe, Jane (2026). Smoke Report Methodology."],
        "units": {"profit": "USD"},
    }
    dump_model(cli_model, model_path)
    runner = CliRunner()
    output_dir = tmp_path / "cli-report"
    result = runner.invoke(
        app,
        [
            "report",
            str(model_path),
            "--output",
            str(output_dir),
            "--format",
            ",".join(formats),
            "--seed",
            "42",
            "--nsim",
            "40",
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["model"] == str(model_path)
    assert payload["bundle"] is None
    assert set(payload["rendered"]) == set(formats)
    assert (
        json.loads(Path(payload["report_json"]).read_text(encoding="utf-8"))["kind"]
        == REPORT_BUNDLE_KIND
    )
    for format_name, path_text in payload["rendered"].items():
        path = Path(path_text)
        assert path.is_file()
        assert path == output_dir / f"report.{format_name}"

    second_output = tmp_path / "cli-bundle-report"
    bundle_result = runner.invoke(
        app,
        [
            "report",
            "--bundle",
            str(output_dir / "report.json"),
            "--output",
            str(second_output),
            "--format",
            "html",
            "--json",
        ],
    )
    assert bundle_result.exit_code == EXIT_OK, bundle_result.stderr
    bundle_payload = json.loads(bundle_result.stdout)
    assert bundle_payload["status"] == "ok"
    assert bundle_payload["model"] is None
    assert bundle_payload["bundle"] == str(output_dir / "report.json")
    assert set(bundle_payload["rendered"]) == {"html"}
    assert (second_output / "report.html").is_file()
    assert (second_output / "report.json").is_file()


def test_quarto_report_custom_template_and_brand_file(tmp_path):
    _require_quarto()
    model = _model()
    result = model.run()
    template = copy_report_template(tmp_path / "template")
    qmd = template / "report.qmd"
    qmd.write_text(
        qmd.read_text(encoding="utf-8") + "\nCustom template marker.\n",
        encoding="utf-8",
    )
    brand = tmp_path / "brand.yml"
    brand.write_text(
        """
meta:
  name: custom-brand
color:
  palette:
    primary: "#13579b"
  primary: "#13579b"
typography:
  base:
    size: 11pt
""".lstrip(),
        encoding="utf-8",
    )
    artifacts = render_report(
        model,
        result,
        tmp_path / "branded-report",
        template_dir=template,
        brand_file=brand,
        format="html",
        keep_source=True,
    )
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    assert "Custom template marker." in html
    assert "13579b" in html
    assert artifacts.project_dir is not None
    staged_brand = (artifacts.project_dir / "brand.yml").read_text(encoding="utf-8")
    assert "#13579b" in staged_brand
