import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from html.parser import HTMLParser
from pathlib import Path

import pytest
from pypdf import PdfReader
from skrisk import ACADEMIC_REPORT_SECTION_IDS, Model, Normal, dump_model, load_model
from skrisk.cli import EXIT_OK, app
from skrisk.reporting import (
    REPORT_BUNDLE_KIND,
    REPORT_BUNDLE_VERSION,
    build_report_bundle,
    copy_report_template,
    load_report_bundle,
    render_report,
    render_report_bundle,
)
from skrisk.reproducibility import (
    extract_reproducibility_package,
    verify_reproducibility_package,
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


def _require_execute_extra() -> None:
    if importlib.util.find_spec("ipykernel") is None or shutil.which("jupyter") is None:
        if os.environ.get("SKRISK_REQUIRE_EXECUTE") == "1":
            pytest.fail(
                "SKRISK_REQUIRE_EXECUTE=1 but ipykernel/jupyter is not installed; "
                "run uv sync --locked --extra execute.",
                pytrace=False,
            )
        pytest.skip(
            "Executable academic manuscript tests require ipykernel/jupyter; "
            "run uv sync --extra execute."
        )


def _available_formats() -> tuple[str, ...]:
    if shutil.which("typst") is not None:
        return ("html", "pdf", "docx")
    if os.environ.get("SKRISK_REQUIRE_TYPST") == "1":
        pytest.fail(
            "SKRISK_REQUIRE_TYPST=1 but the Typst CLI is not installed.",
            pytrace=False,
        )
    return ("html", "docx")


class _ReportHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.headings: list[str] = []
        self.captions: list[str] = []
        self._capture: str | None = None
        self._buffer: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"h1", "h2", "h3", "h4"}:
            self._capture = "heading"
            self._buffer = []
        elif tag == "figcaption":
            self._capture = "caption"
            self._buffer = []

    def handle_data(self, data: str) -> None:
        if self._capture is not None:
            self._buffer.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self._capture == "heading" and tag in {"h1", "h2", "h3", "h4"}:
            self.headings.append(" ".join("".join(self._buffer).split()))
            self._capture = None
            self._buffer = []
        elif self._capture == "caption" and tag == "figcaption":
            self.captions.append(" ".join("".join(self._buffer).split()))
            self._capture = None
            self._buffer = []


def _html_components(path: Path) -> tuple[list[str], list[str]]:
    parser = _ReportHTMLParser()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser.headings, parser.captions


def _assert_report_components(
    path: Path,
    *,
    sections: tuple[str, ...],
    expect_source: bool = True,
) -> None:
    headings, captions = _html_components(path)
    for section in sections:
        assert any(section.lower() in heading.lower() for heading in headings), (
            section,
            headings,
        )
    assert captions
    if expect_source:
        assert all("Source:" in caption for caption in captions)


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
        "Appendices",
        "References",
        "Doe",
        "profit",
    ):
        assert text in content
    assert "data:image/png;base64" in content
    _assert_report_components(
        path,
        sections=(
            "Executive summary",
            "Scope and methodology",
            "Assumptions and limitations",
            "Data provenance",
            "Model structure",
            "Model specification",
            "Correlations",
            "Convergence diagnostics",
            "Results summary",
            "Risk metrics and stoplight",
            "Sensitivity and tornado",
            "Scenario comparison",
            "Figures",
            "Provenance and reproducibility",
            "Appendices",
            "References",
        ),
    )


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
    artifacts = render_report(
        model,
        result,
        output_dir,
        formats=formats,
        stoplight_thresholds=(0.0, 500.0),
    )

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
        "Appendices",
        "References",
        "Stoplight",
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
            "Appendices",
            "References",
            "Stoplight",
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
            "--audience",
            "consulting",
            "--stoplight-thresholds",
            "0,500",
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["model"] == str(model_path)
    assert payload["bundle"] is None
    assert set(payload["rendered"]) == set(formats)
    assert payload["layout"]["audience"] == "consulting"
    assert set(payload["branding"]) >= {
        "logo",
        "colors",
        "typography",
        "contact",
        "footer",
    }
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
            "--sections",
            "cover,summary",
            "--json",
        ],
    )
    assert bundle_result.exit_code == EXIT_OK, bundle_result.stderr
    bundle_payload = json.loads(bundle_result.stdout)
    assert bundle_payload["status"] == "ok"
    assert bundle_payload["model"] is None
    assert bundle_payload["bundle"] == str(output_dir / "report.json")
    assert set(bundle_payload["rendered"]) == {"html"}
    assert bundle_payload["layout"]["sections"] == ["cover", "summary"]
    assert (second_output / "report.html").is_file()
    assert (second_output / "report.json").is_file()
    selected_html = (second_output / "report.html").read_text(encoding="utf-8")
    assert "Assumptions and limitations" not in selected_html
    assert "Summary statistics" in selected_html


def test_coffee_cart_committed_bundle_rerenders_with_brand_logo(tmp_path):
    _require_quarto()
    repo_root = Path(__file__).resolve().parents[2]
    bundle_path = (
        repo_root / "examples" / "tutorials" / "coffee_cart" / "reports" / "report.json"
    )
    bundle = load_report_bundle(bundle_path)
    artifacts = render_report_bundle(
        bundle,
        tmp_path / "riverbend-html",
        formats=("html",),
        overwrite=True,
    )
    assert artifacts.rendered["html"] == tmp_path / "riverbend-html" / "report.html"
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    for expected in (
        "Riverbend Coffee: second cart and festival contract",
        "Executive summary",
        "Model structure",
        "Scenario comparison",
        "Tutorial reference",
    ):
        assert expected in html
    assert (tmp_path / "riverbend-html" / "branding" / "logo.png").is_file() or (
        tmp_path / "riverbend-html" / "logo.png"
    ).is_file()


def test_coffee_cart_academic_manuscript_html_with_bibliography(tmp_path):
    _require_quarto()
    repo_root = Path(__file__).resolve().parents[2]
    model_path = repo_root / "examples" / "models" / "riverbend_coffee.yaml"
    model = load_model(model_path)
    result = model.run(seed=42, nsim=1_024)
    artifacts = render_report(
        model,
        result,
        tmp_path / "riverbend-academic",
        audience="academic",
        template="academic",
        formats=("html",),
        brand_file=repo_root
        / "examples"
        / "tutorials"
        / "coffee_cart"
        / "branding"
        / "riverbend-brand.yml",
        bibliography=repo_root
        / "examples"
        / "tutorials"
        / "coffee_cart"
        / "references.bib",
        confidence_levels=(0.90, 0.95),
        risk_tail="lower",
        stoplight_thresholds=(0.0, 2_000.0),
        stoplight_tail="lower",
        outputs=["total_profit"],
        overwrite=True,
    )
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    for expected in (
        "Introduction",
        "Methods",
        "Model structure",
        "Results",
        "Discussion",
        "Conclusions",
        "References",
        "Albright",
        "Riverbend Coffee",
    ):
        assert expected in html, expected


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
    logo_source = (
        Path(__file__).resolve().parents[2]
        / "skrisk"
        / "templates"
        / "quarto"
        / "report"
        / "logo.png"
    )
    custom_logo = tmp_path / "custom-logo.png"
    shutil.copyfile(logo_source, custom_logo)
    brand = tmp_path / "brand.yml"
    brand.write_text(
        """
meta:
  name: custom-brand
color:
  palette:
    primary: "#13579b"
    secondary: "#fe9506"
  primary: "#13579b"
  secondary: "#fe9506"
typography:
  base:
    family: "Source Sans Pro"
    size: 11pt
report:
  logo: custom-logo.png
  logo_alt: Custom Advisory Logo
  logo_width: "22%"
  classification: Confidential
  contact:
    organization: Custom Advisory
    email: reports@example.com
    website: https://example.com
  footer: "Confidential — Custom Advisory"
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
    for expected in (
        "Custom template marker.",
        "13579b",
        "Custom Advisory",
        "reports@example.com",
        "https://example.com",
        "Confidential",
        "Confidential — Custom Advisory",
    ):
        assert expected in html
    assert artifacts.project_dir is not None
    staged_brand = (artifacts.project_dir / "brand.yml").read_text(encoding="utf-8")
    assert "#13579b" in staged_brand
    assert "report:" not in staged_brand
    assert "Custom Advisory" not in staged_brand
    assert (artifacts.project_dir / "branding" / "custom-logo.png").is_file()
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    branding = contract["branding"]
    assert branding["logo"] == "branding/custom-logo.png"
    assert branding["logo_alt"] == "Custom Advisory Logo"
    assert branding["colors"]["primary"] == "#13579b"
    assert branding["contact"]["email"] == "reports@example.com"
    assert branding["contact"]["website"] == "https://example.com"
    assert branding["footer"] == "Confidential — Custom Advisory"
    assert branding["classification"] == "Confidential"


def test_quarto_report_template_branding_without_python_edits(tmp_path):
    _require_quarto()
    model = _model()
    result = model.run()
    template = copy_report_template(tmp_path / "template")
    logo_source = (
        Path(__file__).resolve().parents[2]
        / "skrisk"
        / "templates"
        / "quarto"
        / "report"
        / "logo.png"
    )
    shutil.copyfile(logo_source, template / "agency-logo.png")
    (template / "brand.yml").write_text(
        """meta:
  name: Agency Analytics
color:
  palette:
    primary: "#2468ac"
  primary: "#2468ac"
  secondary: "#f2a900"
typography:
  base:
    family: "Source Sans Pro"
    size: 11pt
report:
  logo: agency-logo.png
  logo_alt: Agency Analytics logo
  logo_width: "20%"
  contact:
    organization: Agency Analytics
    email: hello@agency.example
  footer: "Prepared by Agency Analytics."
""",
        encoding="utf-8",
    )
    (template / "styles.css").write_text(
        "/* Custom agency stylesheet. */\n"
        ".report-cover { border-top: 5px solid #2468ac; }\n",
        encoding="utf-8",
    )
    artifacts = render_report(
        model,
        result,
        tmp_path / "template-branded-report",
        template_dir=template,
        format="html",
        keep_source=True,
    )
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    for expected in (
        "2468ac",
        "Agency Analytics",
        "hello@agency.example",
        "Prepared by Agency Analytics.",
    ):
        assert expected in html
    assert artifacts.project_dir is not None
    assert (artifacts.project_dir / "agency-logo.png").is_file()
    staged_brand = (artifacts.project_dir / "brand.yml").read_text(encoding="utf-8")
    assert "report:" not in staged_brand
    assert "hello@agency.example" not in staged_brand
    assert "Prepared by Agency Analytics." not in staged_brand
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    branding = contract["branding"]
    assert branding["name"] == "Agency Analytics"
    assert branding["logo"] == "agency-logo.png"
    assert branding["logo_alt"] == "Agency Analytics logo"
    assert branding["colors"]["primary"] == "#2468ac"
    assert branding["contact"]["email"] == "hello@agency.example"
    assert branding["footer"] == "Prepared by Agency Analytics."


def test_quarto_report_programmatic_branding_overrides_theme(tmp_path):
    _require_quarto()
    model = _model()
    result = model.run()
    artifacts = render_report(
        model,
        result,
        tmp_path / "api-branded-report",
        format="html",
        branding={
            "colors": {"primary": "#123456", "muted": "#654321"},
            "typography": {"base": {"family": "Fira Sans", "size": "12pt"}},
            "contact": {"email": "reports@example.com"},
            "footer": "Confidential — Qu4nt",
            "classification": "Confidential",
        },
        keep_source=True,
    )
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    for expected in (
        "123456",
        "654321",
        "Fira",
        "reports@example.com",
        "Confidential — Qu4nt",
    ):
        assert expected in html
    assert artifacts.project_dir is not None
    staged_brand = (artifacts.project_dir / "brand.yml").read_text(encoding="utf-8")
    assert "#123456" in staged_brand
    assert "#654321" in staged_brand
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    branding = contract["branding"]
    assert branding["colors"]["primary"] == "#123456"
    assert branding["colors"]["muted"] == "#654321"
    assert branding["typography"]["base"]["family"] == "Fira Sans"
    assert branding["contact"]["email"] == "reports@example.com"
    assert branding["contact"]["organization"] == "Qu4nt"
    assert branding["footer"] == "Confidential — Qu4nt"
    assert branding["classification"] == "Confidential"
    assert branding["logo"] == "logo.png"


def test_quarto_report_selected_sections_placeholders_and_technical_audience(
    tmp_path,
):
    _require_quarto()
    model = _model()
    result = model.run()
    output_dir = tmp_path / "selected-report"
    artifacts = render_report(
        model,
        result,
        output_dir,
        format="html",
        audience="technical",
        sections=(
            "cover",
            "summary",
            "risk_metrics",
            "sensitivity",
            "scenarios",
            "figures",
            "data_provenance",
        ),
        include_sensitivity=False,
        include_figures=False,
    )
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    headings, _captions = _html_components(artifacts.rendered["html"])
    assert any("Results summary" in heading for heading in headings)
    assert any("Risk metrics and stoplight" in heading for heading in headings)
    assert not any("Executive summary" in heading for heading in headings)
    assert not any("Correlations" in heading for heading in headings)
    assert not any("Appendices" in heading for heading in headings)
    assert "No stoplight thresholds were configured" in html
    assert "No sensitivity table was included" in html
    assert "No scenario comparison table was included" in html
    assert "No distribution figures were generated" in html
    assert "No external input-data files were recorded" in html
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    assert contract["layout"]["audience"] == "technical"
    assert contract["layout"]["sections"] == [
        "cover",
        "summary",
        "risk_metrics",
        "sensitivity",
        "scenarios",
        "figures",
        "data_provenance",
    ]
    assert contract["layout"]["preset"] is None


def test_miller_reference_model_renders_complete_consulting_report(tmp_path):
    _require_quarto()
    repo_root = Path(__file__).resolve().parents[2]
    model = load_model(repo_root / "examples" / "models" / "miller.yaml")
    result = model.run(seed=42, nsim=80)
    scenarios = model.run_declared_scenarios(seed=42, nsim=40)
    output_dir = tmp_path / "miller-report"
    artifacts = render_report(
        model,
        result,
        output_dir,
        format="html",
        scenarios=scenarios,
        stoplight_thresholds=(-500.0, 1000.0),
        keep_source=True,
    )
    assert artifacts.rendered["html"].is_file()
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    assert contract["layout"]["audience"] == "consulting"
    assert "executive_summary" in contract["layout"]["sections"]
    assert contract["tables"]["summary"][0]["node"] == "profit"
    assert {record["scenario"] for record in contract["tables"]["scenarios"]} == {
        "base",
        "high_bid",
        "costlier_project",
    }
    assert len(contract["tables"]["stoplight"]) == 3
    assert contract["tables"]["convergence"][0]["node"] == "profit"
    assert contract["provenance"]["result_checksum"] == result.result_checksum

    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    headings, captions = _html_components(artifacts.rendered["html"])
    expected_sections = (
        "Executive summary",
        "Scope and methodology",
        "Assumptions and limitations",
        "Data provenance",
        "Model specification",
        "Correlations",
        "Convergence diagnostics",
        "Results summary",
        "Risk metrics and stoplight",
        "Sensitivity and tornado",
        "Scenario comparison",
        "Figures",
        "Provenance and reproducibility",
        "Appendices",
        "References",
    )
    for section in expected_sections:
        assert any(section.lower() in heading.lower() for heading in headings), (
            section,
            headings,
        )
    assert "Miller Contract Bidding Model" in html
    assert "my_bid" in html
    assert "Binomial(4, 0.5)" in html
    assert "Stoplight" in html
    assert "Green" in html and "Yellow" in html and "Red" in html
    assert "base" in html and "high_bid" in html and "costlier_project" in html
    assert "Albright" in html
    assert "Generated with scikit-risk." in html
    assert "data:image/png;base64" in html
    assert captions
    assert all("Source:" in caption for caption in captions)
    assert artifacts.project_dir is not None
    assert (artifacts.project_dir / "logo.png").is_file()


def test_cli_export_miller_reproducibility_package_with_report(tmp_path):
    _require_quarto()
    repo_root = Path(__file__).resolve().parents[2]
    report_formats = ("html", "pdf") if shutil.which("typst") is not None else ("html",)
    output_path = tmp_path / "miller-reproducibility.zip"
    runner = CliRunner()
    result = runner.invoke(
        app,
        [
            "export",
            str(repo_root / "examples" / "models" / "miller.yaml"),
            "--output",
            str(output_path),
            "--seed",
            "42",
            "--nsim",
            "80",
            "--format",
            ",".join(report_formats),
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["archive"] == str(output_path)
    assert payload["archive_format"] == "zip"
    assert "report/report.html" in payload["files"]
    assert "report/quarto-source/report.qmd" in payload["files"]
    if "pdf" in report_formats:
        assert "report/report.pdf" in payload["files"]
    verification = verify_reproducibility_package(output_path)
    assert verification["valid"] is True
    assert verification["errors"] == []

    with zipfile.ZipFile(output_path) as archive:
        members = set(archive.namelist())
        for expected in (
            "README.md",
            "CITATION.cff",
            "CITATION.bib",
            "citations.json",
            "package-manifest.json",
            "checksums.sha256",
            "model/model.yaml",
            "manifest/run-manifest.json",
            "environment/environment.json",
            "environment/requirements.txt",
            "environment/uv.lock",
            "data/input-data.json",
            "results/summary.csv",
            "results/samples.csv",
            "results/risk_metrics.csv",
            "report/report.html",
            "report/report.json",
            "report/manifest.json",
            "report/references.bib",
            "report/model_dag.svg",
            "report/model_dag.png",
            "report/figures/model_dag.svg",
            "report/figures/model_dag.png",
            "report/quarto-source/report.qmd",
            "report/quarto-source/_quarto.yml",
            "report/quarto-source/model_dag.svg",
            "report/quarto-source/model_dag.png",
        ):
            assert expected in members
        package_manifest = json.loads(archive.read("package-manifest.json"))
        run_manifest = json.loads(archive.read("manifest/run-manifest.json"))
        readme = archive.read("README.md").decode("utf-8")
        report_html = archive.read("report/report.html").decode("utf-8")
    assert package_manifest["run"]["seed"] == 42
    assert package_manifest["run"]["nsim"] == 80
    assert package_manifest["report"]["rendered"] is True
    assert package_manifest["report"]["rendered_formats"] == list(report_formats)
    assert package_manifest["report"]["model_dag"]["included"] is True
    assert package_manifest["report"]["model_dag"]["svg"] == "report/model_dag.svg"
    assert package_manifest["report"]["model_dag"]["png"] == "report/model_dag.png"
    result_checksum = run_manifest["result_checksum"]
    assert result_checksum == package_manifest["run"]["result_checksum"]
    assert result_checksum in readme
    assert (
        "uv run skrisk replay manifest/run-manifest.json --strict-environment" in readme
    )
    assert "--model model/model.yaml" in readme
    assert "Miller Contract Bidding Model" in readme
    assert "Miller Contract Bidding Model" in report_html
    assert "Executive summary" in report_html
    assert "Model structure" in report_html
    assert "fig-model_dag" in report_html

    extracted = tmp_path / "miller-extracted"
    extract_reproducibility_package(output_path, extracted)
    replay = subprocess.run(
        [
            sys.executable,
            "-m",
            "skrisk",
            "replay",
            "manifest/run-manifest.json",
            "--strict-environment",
            "--json",
        ],
        cwd=extracted,
        capture_output=True,
        text=True,
        check=False,
    )
    assert replay.returncode == 0, replay.stderr
    replay_payload = json.loads(replay.stdout)
    assert replay_payload["verified"] is True
    assert replay_payload["result_checksum_actual"] == result_checksum
    assert replay_payload["result_checksum_expected"] == result_checksum
    assert replay_payload["environment_matches"] is True


def _academic_bibliography():
    return [
        {
            "id": "alpha2026",
            "type": "article",
            "title": "Alpha Study",
            "authors": ["Alpha, Ada", "Beta, Bea"],
            "year": "2026",
            "raw": (
                "@article{alpha2026,\n"
                "  title = {Alpha Study},\n"
                "  author = {Alpha, Ada and Beta, Bea},\n"
                "  year = {2026},\n"
                "  journal = {Journal of Examples}\n"
                "}"
            ),
        },
        {
            "id": "scikitrisk2026",
            "type": "software",
            "title": "scikit-risk: Monte Carlo probabilistic modeling and risk analysis",
            "authors": ["qu4nt"],
            "year": "2026",
            "raw": (
                "@software{scikitrisk2026,\n"
                "  title = {scikit-risk: Monte Carlo probabilistic modeling and "
                "risk analysis},\n"
                "  author = {{qu4nt}},\n"
                "  year = {2026}\n"
                "}"
            ),
        },
    ]


def _csl_style_text() -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0" '
        'class="in-text">\n'
        "  <info>\n"
        "    <title>Numeric Test Style</title>\n"
        "    <id>http://example.com/numeric-test</id>\n"
        "    <updated>2026-01-01T00:00:00+00:00</updated>\n"
        "  </info>\n"
        "  <citation>\n"
        '    <layout prefix="[" suffix="]" delimiter=", ">\n'
        '      <text variable="citation-number"/>\n'
        "    </layout>\n"
        "  </citation>\n"
        "  <bibliography>\n"
        "    <layout>\n"
        '      <text variable="citation-number" prefix="[" suffix="] "/>\n'
        '      <text variable="title"/>\n'
        "    </layout>\n"
        "  </bibliography>\n"
        "</style>\n"
    )


def test_academic_manuscript_renders_all_formats_with_citations_and_provenance(
    tmp_path, monkeypatch
):
    _require_quarto()
    formats = _available_formats()
    model = _model()
    result = model.run()
    calls = {"run": 0}

    def forbidden_run(*args, **kwargs):
        calls["run"] += 1
        raise AssertionError("default academic rendering must not run the model")

    monkeypatch.setattr(model, "run", forbidden_run)
    output_dir = tmp_path / "academic-report"
    artifacts = render_report(
        model,
        result,
        output_dir,
        audience="academic",
        formats=formats,
        bibliography=_academic_bibliography(),
        keep_source=True,
    )
    assert calls["run"] == 0
    assert list(artifacts.rendered) == list(formats)
    for command in artifacts.commands:
        assert "--no-execute" in command
        assert "--execute" not in command
    assert artifacts.project_dir is not None
    qmd = (artifacts.project_dir / "report.qmd").read_text(encoding="utf-8")
    assert "abstract:" in qmd
    assert 'title: "Quarto Smoke Report"' in qmd
    assert "%%SKRISK_" not in qmd
    assert not (artifacts.project_dir / "model.yaml").exists()
    sections_dir = artifacts.project_dir / "_sections"
    sections = {
        path.name: path.read_text(encoding="utf-8")
        for path in sections_dir.glob("*.qmd")
    }
    for filename in (
        "introduction.qmd",
        "methods.qmd",
        "model_dag.qmd",
        "results.qmd",
        "discussion.qmd",
        "conclusions.qmd",
        "appendices.qmd",
        "bibliography.qmd",
    ):
        assert filename in sections
    assert "# Model structure" in sections["model_dag.qmd"]
    assert "fig-model_dag" in sections["model_dag.qmd"]
    model_hash = result.run_manifest()["model_hash"]
    for content in (sections["methods.qmd"], sections["appendices.qmd"]):
        assert model_hash in content
        assert result.result_checksum in content
    assert "skrisk.replay_manifest" not in sections["appendices.qmd"]
    assert "rendered from precomputed result artifacts" in sections["appendices.qmd"]
    assert "{#tbl-academic-methods-provenance}" in sections["methods.qmd"]
    assert "{#tbl-academic-summary}" in sections["results.qmd"]
    assert "@tbl-academic-summary" in sections["results.qmd"]
    assert "@fig-profit_histogram" in sections["results.qmd"]
    assert "[@alpha2026; @scikitrisk2026]" in sections["introduction.qmd"]
    assert sections["bibliography.qmd"] == ""

    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    assert contract["layout"]["audience"] == "academic"
    assert contract["layout"]["sections"] == list(ACADEMIC_REPORT_SECTION_IDS)
    assert contract["provenance"]["model_hash"] == model_hash

    html_path = artifacts.rendered["html"]
    html = html_path.read_text(encoding="utf-8")
    for expected in (
        "Quarto Smoke Report",
        "Abstract",
        "Introduction",
        "Methods",
        "Model structure",
        "Results",
        "Discussion",
        "Conclusions",
        "Appendices",
        "Model hash",
        "Result checksum",
        model_hash,
        result.result_checksum,
        "Alpha Study",
        "scikit-risk",
        "References",
        "quarto-xref",
        "tbl-academic-summary",
        "fig-profit_histogram",
        'role="doc-biblioref"',
    ):
        assert expected in html, expected
    assert "Table Table" not in html
    assert "Figure Figure" not in html
    assert "rendered from precomputed result artifacts" in html

    docx_path = artifacts.rendered["docx"]
    docx_text, docx_tables, docx_media = _docx_content(docx_path)
    for expected in (
        "Quarto Smoke Report",
        "Abstract",
        "Introduction",
        "Methods",
        "Model structure",
        "Results",
        "Discussion",
        "Conclusions",
        "Appendices",
        "Model hash",
        "Result checksum",
        "Alpha",
        "References",
    ):
        assert expected in docx_text, expected
    assert docx_tables >= 4
    assert len(docx_media) >= 2

    if "pdf" in formats:
        pdf_path = artifacts.rendered["pdf"]
        reader, pdf_text, pdf_images = _pdf_content(pdf_path)
        assert len(reader.pages) >= 1
        for expected in (
            "Quarto Smoke Report",
            "Abstract",
            "Introduction",
            "Methods",
            "Results",
            "Discussion",
            "Conclusions",
            "Appendices",
            "Model hash",
            "Result checksum",
            "Alpha",
        ):
            assert expected in pdf_text, expected
        assert pdf_images >= 2
        assert pdf_path.read_bytes().startswith(b"%PDF-")


def test_academic_manuscript_csl_style_is_staged_and_applied(tmp_path):
    _require_quarto()
    model = _model()
    result = model.run()
    csl_file = tmp_path / "numeric.csl"
    csl_content = _csl_style_text()
    csl_file.write_text(csl_content, encoding="utf-8")
    output_dir = tmp_path / "csl-report"
    artifacts = render_report(
        model,
        result,
        output_dir,
        audience="academic",
        format="html",
        bibliography=_academic_bibliography(),
        csl=csl_file,
        keep_source=True,
    )
    assert (output_dir / "citation-style.csl").read_text(
        encoding="utf-8"
    ) == csl_content
    assert artifacts.project_dir is not None
    assert (artifacts.project_dir / "citation-style.csl").read_text(
        encoding="utf-8"
    ) == csl_content
    staged_quarto = (artifacts.project_dir / "_quarto.yml").read_text(encoding="utf-8")
    assert "csl: citation-style.csl" in staged_quarto
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    assert 'role="doc-biblioref">1</a>' in html
    assert "Alpha" in html
    assert "References" in html


def test_academic_executable_mode_replays_model_in_project_environment(tmp_path):
    _require_quarto()
    _require_execute_extra()
    repo_root = Path(__file__).resolve().parents[2]
    model = load_model(repo_root / "examples" / "models" / "miller.yaml")
    result = model.run(seed=42, nsim=60)
    output_dir = tmp_path / "executable-manuscript"
    artifacts = render_report(
        model,
        result,
        output_dir,
        audience="academic",
        executable=True,
        format="html",
        keep_source=True,
    )
    assert artifacts.command
    assert "--execute" in artifacts.command
    assert "--no-execute" not in artifacts.command
    assert artifacts.project_dir is not None
    assert (artifacts.project_dir / "model.yaml").is_file()
    staged_quarto = (artifacts.project_dir / "_quarto.yml").read_text(encoding="utf-8")
    assert "enabled: true" in staged_quarto
    appendices = (artifacts.project_dir / "_sections" / "appendices.qmd").read_text(
        encoding="utf-8"
    )
    assert "```{python}" in appendices
    assert "skrisk.replay_manifest" in appendices
    assert "rendered from precomputed result artifacts" not in appendices
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    assert "Verified: True" in html
    assert "Model hash:" in html
    assert "Result checksum:" in html
    assert result.run_manifest()["model_hash"] in html
    assert result.result_checksum in html
    assert "Python executable:" in html
    assert sys.executable in html


def test_cli_academic_manuscript_render_and_executable_payload(
    tmp_path,
):
    _require_quarto()
    repo_root = Path(__file__).resolve().parents[2]
    model_path = repo_root / "examples" / "models" / "miller.yaml"
    runner = CliRunner()
    output_dir = tmp_path / "cli-academic"
    result = runner.invoke(
        app,
        [
            "report",
            str(model_path),
            "--output",
            str(output_dir),
            "--format",
            "html",
            "--seed",
            "42",
            "--nsim",
            "40",
            "--audience",
            "academic",
            "--report-template",
            "academic",
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["layout"]["audience"] == "academic"
    assert payload["executable"] is False
    html = (output_dir / "report.html").read_text(encoding="utf-8")
    for expected in (
        "Miller Contract Bidding Model",
        "Abstract",
        "Methods",
        "Results",
        "Discussion",
        "Conclusions",
        "Appendices",
        "Albright",
    ):
        assert expected in html
    assert "```{python}" not in html

    _require_execute_extra()
    executable_dir = tmp_path / "cli-academic-executable"
    executable_result = runner.invoke(
        app,
        [
            "report",
            str(model_path),
            "--output",
            str(executable_dir),
            "--format",
            "html",
            "--seed",
            "42",
            "--nsim",
            "40",
            "--audience",
            "academic",
            "--execute",
            "--json",
        ],
    )
    assert executable_result.exit_code == EXIT_OK, executable_result.stderr
    executable_payload = json.loads(executable_result.stdout)
    assert executable_payload["layout"]["audience"] == "academic"
    assert executable_payload["executable"] is True
    assert "--execute" in executable_payload["command"]
    executable_html = (executable_dir / "report.html").read_text(encoding="utf-8")
    assert "Verified: True" in executable_html


def test_reference_reports_generator_check():
    _require_quarto()
    if shutil.which("typst") is None:
        if os.environ.get("SKRISK_REQUIRE_TYPST") == "1":
            pytest.fail(
                "SKRISK_REQUIRE_TYPST=1 but the Typst CLI is not installed.",
                pytrace=False,
            )
        pytest.skip("Typst is required to verify PDF reference report artifacts.")
    repo_root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            sys.executable,
            str(repo_root / "scripts" / "generate_reference_reports.py"),
            "--check",
            "--only",
            "miller",
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "OK miller" in result.stdout


def test_quarto_report_model_dag_section_assets_and_branding_suppression(tmp_path):
    _require_quarto()
    formats = _available_formats()
    model = _model()
    result = model.run()
    output_dir = tmp_path / "dag-report"
    artifacts = render_report(
        model,
        result,
        output_dir,
        formats=formats,
        keep_source=True,
    )
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    descriptor = contract["model_dag"]
    assert descriptor["enabled"] is True
    assert descriptor["node_count"] == 4
    assert descriptor["edge_count"] == 3
    assert descriptor["title"] == "Quarto Smoke Report"
    assert "fig-model_dag" in artifacts.rendered["html"].read_text(encoding="utf-8")
    assert artifacts.model_dag_svg == output_dir / "model_dag.svg"
    assert artifacts.model_dag_png == output_dir / "model_dag.png"
    assert artifacts.model_dag_svg.is_file()
    assert artifacts.model_dag_png.is_file()
    assert (output_dir / "figures" / "model_dag.svg").is_file()
    assert (output_dir / "figures" / "model_dag.png").is_file()
    assert artifacts.project_dir is not None
    for name in (
        "model_dag.svg",
        "model_dag.png",
        "_sections/model_dag.qmd",
    ):
        assert (artifacts.project_dir / name).is_file(), name
    svg = artifacts.model_dag_svg.read_text(encoding="utf-8")
    ET.fromstring(svg)
    assert "<title" in svg and "<desc" in svg
    assert "Quarto Smoke Report" in svg
    assert "@media print" in svg
    assert "price" in svg and "profit" in svg
    assert artifacts.model_dag_png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

    html_path = artifacts.rendered["html"]
    html = html_path.read_text(encoding="utf-8")
    headings, captions = _html_components(html_path)
    assert any("Model structure" in heading for heading in headings)
    assert captions
    assert all("Source:" in caption for caption in captions)
    assert "fig-model_dag" in html
    assert "tbl-model-structure" in html
    assert "tbl-model-dag-legend" in html
    assert "Model DAG for Quarto Smoke Report" in html
    assert "Directed acyclic graph for Quarto Smoke Report" in html
    assert "Diagram provenance" in html
    assert "data:image/svg+xml" in html
    assert "data:image/png;base64" in html

    docx_path = artifacts.rendered["docx"]
    docx_text, docx_tables, docx_media = _docx_content(docx_path)
    for expected in (
        "Model structure",
        "Model DAG for Quarto Smoke Report",
        "Model structure and node inventory",
        "price",
        "demand",
        "cost",
        "profit",
        "Diagram provenance",
    ):
        assert expected in docx_text, expected
    assert docx_tables >= 6
    assert len(docx_media) >= 2

    if "pdf" in formats:
        reader, pdf_text, pdf_images = _pdf_content(artifacts.rendered["pdf"])
        assert len(reader.pages) >= 2
        for expected in (
            "Model structure",
            "Model DAG for Quarto Smoke Report",
            "Model structure and node inventory",
            "Quarto Smoke Report",
            "profit",
        ):
            assert expected in pdf_text, expected
        assert pdf_images >= 1

    suppressed_dir = tmp_path / "suppressed-dag-report"
    suppressed = render_report(
        model,
        result,
        suppressed_dir,
        format="html",
        brand_file={"report": {"include_model_dag": False}},
    )
    suppressed_contract = json.loads(suppressed.report_json.read_text(encoding="utf-8"))
    assert suppressed_contract["model_dag"]["enabled"] is False
    assert suppressed.model_dag_svg is None
    assert suppressed.model_dag_png is None
    assert not (suppressed_dir / "model_dag.svg").exists()
    assert not (suppressed_dir / "model_dag.png").exists()
    suppressed_html = suppressed.rendered["html"].read_text(encoding="utf-8")
    assert "fig-model_dag" not in suppressed_html
    assert "Model structure and node inventory" not in suppressed_html
    suppressed_headings, _ = _html_components(suppressed.rendered["html"])
    assert not any("Model structure" in heading for heading in suppressed_headings)


def test_quarto_report_model_dag_theme_and_missing_logo(tmp_path):
    _require_quarto()
    model = _model()
    result = model.run()
    template = copy_report_template(tmp_path / "no-logo-template")
    (template / "logo.png").unlink()
    brand_path = template / "brand.yml"
    brand_lines = [
        line
        for line in brand_path.read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith(("logo:", "logo_alt:", "logo_width:"))
    ]
    brand_path.write_text("\n".join(brand_lines) + "\n", encoding="utf-8")
    theme_brand = tmp_path / "theme-brand.yml"
    theme_brand.write_text(
        """
report:
  include_model_dag: true
  model_dag:
    theme: dark
    show_params: false
    compact: false
    caption: "Dark themed DAG."
    alt_text: "Dark themed DAG alt text."
""".lstrip(),
        encoding="utf-8",
    )
    artifacts = render_report(
        model,
        result,
        tmp_path / "themed-report",
        template_dir=template,
        brand_file=theme_brand,
        format="html",
        keep_source=True,
    )
    assert artifacts.project_dir is not None
    assert not (artifacts.project_dir / "logo.png").exists()
    cover = (artifacts.project_dir / "_sections" / "cover.qmd").read_text(
        encoding="utf-8"
    )
    assert "![](" not in cover
    contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    assert contract["branding"]["logo"] is None
    descriptor = contract["model_dag"]
    assert descriptor["enabled"] is True
    assert descriptor["theme"] == "dark"
    assert descriptor["show_params"] is False
    assert descriptor["caption"] == "Dark themed DAG."
    assert descriptor["alt_text"] == "Dark themed DAG alt text."
    svg = artifacts.model_dag_svg.read_text(encoding="utf-8")
    assert "#0f172a" in svg
    assert "#172554" in svg
    assert "Dark themed DAG" not in svg
    html = artifacts.rendered["html"].read_text(encoding="utf-8")
    assert "fig-model_dag" in html
    assert "Dark themed DAG." in html
    assert "Dark themed DAG alt text." in html
    assert "scikit-risk logo" not in html
