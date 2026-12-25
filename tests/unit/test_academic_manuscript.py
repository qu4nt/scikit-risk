import hashlib
import json
import zipfile
from pathlib import Path

import pytest
from pypdf import PdfReader
from skrisk import ACADEMIC_REPORT_SECTION_IDS, Model, Normal
from skrisk.exceptions import InvalidParameterError
from skrisk.reporting import (
    REPORT_AUDIENCE_PRESETS,
    REPORT_TEMPLATE_NAMES,
    ReportBundle,
    _generate_sections,
    _require_jupyter_kernel,
    build_report_bundle,
    copy_report_template,
    render_report,
    write_report_bundle,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = REPO_ROOT / "examples" / "manuscripts" / "miller"
DOCS_MANUSCRIPTS = REPO_ROOT / "docs" / "assets" / "manuscripts"


def _model():
    model = Model(
        seed=42,
        nsim=120,
        metadata={
            "title": "Academic Bundle Test",
            "description": "A reproducible academic manuscript test model.",
            "authors": ["Alice Example", "Bob Example"],
            "keywords": ["simulation", "manuscript"],
            "assumptions": ["Inputs are independent."],
            "limitations": ["Unit test model."],
            "citations": ["Example (2026). Academic source."],
            "language": "en",
        },
    )
    model.add_input("price", 10.0, "Unit price")
    model.add_distribution("demand", Normal(mu=100.0, sigma=10.0))
    model.add_distribution("cost", Normal(mu=20.0, sigma=5.0))
    model.add_output_formula("profit", "price * demand - cost")
    return model


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_academic_template_copy_exposes_documented_variables(tmp_path):
    template = copy_report_template(tmp_path / "academic", template="academic")
    assert REPORT_TEMPLATE_NAMES == ("report", "academic")
    assert REPORT_AUDIENCE_PRESETS["academic"] == ACADEMIC_REPORT_SECTION_IDS
    expected = {
        "_quarto.yml",
        "brand.yml",
        "logo.png",
        "styles.css",
        "report.qmd",
        "references.bib",
    }
    assert {path.name for path in template.iterdir()} == expected
    qmd = (template / "report.qmd").read_text(encoding="utf-8")
    for token in (
        "%%SKRISK_TITLE%%",
        "%%SKRISK_SUBTITLE%%",
        "%%SKRISK_AUTHORS_YAML%%",
        "%%SKRISK_DATE%%",
        "%%SKRISK_ABSTRACT%%",
        "%%SKRISK_KEYWORDS%%",
        "%%SKRISK_LANG%%",
        "%%SKRISK_SECTIONS_START%%",
        "%%SKRISK_SECTIONS_END%%",
        "_sections/introduction.qmd",
        "_sections/methods.qmd",
        "_sections/results.qmd",
        "_sections/discussion.qmd",
        "_sections/conclusions.qmd",
        "_sections/appendices.qmd",
        "_sections/bibliography.qmd",
    ):
        assert token in qmd, token
    quarto_yml = (template / "_quarto.yml").read_text(encoding="utf-8")
    for expected_text in (
        "enabled: false",
        "bibliography: references.bib",
        "reference-section-title: References",
        "jupyter: python3",
        "typst:",
        "pdf:",
        "docx:",
    ):
        assert expected_text in quarto_yml
    styles = (template / "styles.css").read_text(encoding="utf-8")
    cover_rule = styles.split(".report-cover img {", 1)[1].split("}", 1)[0]
    assert "height: auto;" in cover_rule
    assert "width: auto;" in cover_rule
    assert "max-width: 100%;" in cover_rule
    assert "object-fit: contain;" in cover_rule
    with pytest.raises(InvalidParameterError, match="Unsupported report template"):
        copy_report_template(tmp_path / "invalid", template="bogus")


def test_academic_bundle_uses_manifest_metadata_and_citations():
    model = _model()
    result = model.run()
    manifest = result.run_manifest()
    manifest["metadata"]["citations"] = ["Manifest Author (2026). Manifest Citation."]
    model.metadata.pop("citations", None)
    result.metadata.pop("citations", None)
    bundle = build_report_bundle(
        model,
        result,
        manifest=manifest,
        audience="academic",
        include_figures=False,
    )
    assert bundle.data["layout"]["audience"] == "academic"
    assert bundle.data["layout"]["preset"] == "academic"
    assert bundle.data["layout"]["sections"] == list(ACADEMIC_REPORT_SECTION_IDS)
    assert bundle.data["layout"]["available_sections"] == list(
        ACADEMIC_REPORT_SECTION_IDS
    )
    assert bundle.metadata["citations"] == [
        "Manifest Author (2026). Manifest Citation."
    ]
    assert any(
        entry["title"] == "Manifest Author (2026). Manifest Citation."
        for entry in bundle.bibliography["entries"]
    )

    selected = build_report_bundle(
        model,
        result,
        manifest=manifest,
        audience="academic",
        sections=["intro", "methods", "results", "conclusion", "references"],
        include_figures=False,
    )
    assert selected.data["layout"]["sections"] == [
        "introduction",
        "methods",
        "results",
        "conclusions",
        "bibliography",
    ]
    generated = _generate_sections(bundle.data)
    for filename in (
        "overview.qmd",
        "introduction.qmd",
        "methods.qmd",
        "results.qmd",
        "discussion.qmd",
        "conclusions.qmd",
        "appendices.qmd",
        "bibliography.qmd",
    ):
        assert filename in generated
    assert "# Methods" in generated["methods.qmd"]
    assert bundle.data["provenance"]["model_hash"] in generated["methods.qmd"]
    assert bundle.data["provenance"]["result_checksum"] in generated["methods.qmd"]
    assert "{#tbl-academic-methods-provenance}" in generated["methods.qmd"]
    assert "# Results" in generated["results.qmd"]
    assert "@tbl-academic-summary" in generated["results.qmd"]
    assert "# Discussion" in generated["discussion.qmd"]
    assert "# Conclusions" in generated["conclusions.qmd"]
    assert "Appendix A — Provenance and reproducibility" in generated["appendices.qmd"]
    assert bundle.data["provenance"]["result_checksum"] in generated["appendices.qmd"]
    assert "[@reference1]" in generated["introduction.qmd"]
    assert generated["bibliography.qmd"] == ""
    assert "```{python}" not in generated["appendices.qmd"]
    assert "rendered from precomputed result artifacts" in generated["appendices.qmd"]

    executable_generated = _generate_sections(bundle.data, executable=True)
    execution = executable_generated["appendices.qmd"]
    assert "```{python}" in execution
    assert "skrisk.replay_manifest" in execution
    assert "Python executable:" in execution
    assert "Verified:" in execution


def test_academic_csl_bundle_write_and_validation(tmp_path):
    model = _model()
    result = model.run()
    csl_file = tmp_path / "numeric.csl"
    csl_content = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<style xmlns="http://purl.org/net/xbiblio/csl" version="1.0">'
        "<info><title>Numeric</title><id>http://example.com/numeric</id>"
        "<updated>2026-01-01T00:00:00+00:00</updated></info>"
        '<citation><layout><text variable="citation-number"/></layout></citation>'
        '<bibliography><layout><text variable="title"/></layout></bibliography>'
        "</style>\n"
    )
    csl_file.write_text(csl_content, encoding="utf-8")
    bundle = build_report_bundle(
        model,
        result,
        audience="academic",
        csl=csl_file,
        include_sensitivity=False,
        include_figures=False,
    )
    assert bundle.bibliography["csl"] == {
        "file": "citation-style.csl",
        "content": csl_content,
    }
    reloaded = ReportBundle.from_json(bundle.to_json())
    assert reloaded.bibliography == bundle.bibliography
    artifacts = write_report_bundle(bundle, tmp_path / "bundle-out")
    assert (artifacts.output_dir / "citation-style.csl").read_text(
        encoding="utf-8"
    ) == csl_content
    with pytest.raises(FileNotFoundError, match="CSL style file not found"):
        build_report_bundle(
            model,
            result,
            audience="academic",
            csl=tmp_path / "missing.csl",
            include_sensitivity=False,
            include_figures=False,
        )
    wrong_extension = tmp_path / "style.xml"
    wrong_extension.write_text(csl_content, encoding="utf-8")
    with pytest.raises(InvalidParameterError, match=".csl extension"):
        build_report_bundle(
            model,
            result,
            audience="academic",
            csl=wrong_extension,
            include_sensitivity=False,
            include_figures=False,
        )
    with pytest.raises(InvalidParameterError, match="CSL mapping"):
        build_report_bundle(
            model,
            result,
            audience="academic",
            csl={"content": "   "},
            include_sensitivity=False,
            include_figures=False,
        )


def test_executable_mode_is_opt_in_and_requires_jupyter(tmp_path, monkeypatch):
    model = _model()
    result = model.run()
    with pytest.raises(InvalidParameterError, match="academic manuscript template"):
        render_report(
            model,
            result,
            tmp_path / "invalid-executable",
            executable=True,
            format="html",
        )
    assert not (tmp_path / "invalid-executable").exists()

    monkeypatch.setattr("skrisk.reporting.importlib.util.find_spec", lambda name: None)
    with pytest.raises(FileNotFoundError, match="uv sync --extra execute"):
        _require_jupyter_kernel()
    with pytest.raises(FileNotFoundError, match="uv sync --extra execute"):
        render_report(
            model,
            result,
            tmp_path / "missing-jupyter",
            audience="academic",
            executable=True,
            format="html",
        )
    assert not (tmp_path / "missing-jupyter").exists()

    attempts = {"jupyter": 0}

    def forbidden_kernel_check():
        attempts["jupyter"] += 1
        raise AssertionError("default rendering must not require Jupyter")

    monkeypatch.setattr(
        "skrisk.reporting._require_jupyter_kernel", forbidden_kernel_check
    )

    def stop_quarto(*args, **kwargs):
        raise RuntimeError("quarto-stop")

    monkeypatch.setattr("skrisk.reporting.find_quarto", stop_quarto)
    with pytest.raises(RuntimeError, match="quarto-stop"):
        render_report(
            model,
            result,
            tmp_path / "default-no-jupyter",
            audience="academic",
            format="html",
        )
    assert attempts["jupyter"] == 0


def test_committed_sample_academic_manuscript_artifacts_and_docs_links():
    metadata = json.loads(
        (SAMPLE_DIR / "manuscript-metadata.json").read_text(encoding="utf-8")
    )
    assert metadata["kind"] == "skrisk.academic-manuscript"
    assert metadata["template"] == "academic"
    assert metadata["executable"] is False
    assert metadata["seed"] == 42
    assert metadata["nsim"] == 2_000
    assert metadata["formats"] == ["html", "pdf", "docx"]
    assert metadata["citations"] == ["albright2010", "scikitrisk2026"]
    assert metadata["result_checksum"] == (
        "50d1825f9c40c5afdaca9be652d7df9c19ad68f9b88b585a5f60a1a484465a77"
    )
    assert (SAMPLE_DIR / "source" / "model.yaml").read_text(encoding="utf-8") == (
        REPO_ROOT / "examples" / "models" / "miller.yaml"
    ).read_text(encoding="utf-8")
    html = (SAMPLE_DIR / "report.html").read_text(encoding="utf-8")
    for expected in (
        "Contract Bidding under Uncertainty",
        "Abstract",
        "Introduction",
        "Methods",
        "Results",
        "Discussion",
        "Conclusions",
        "Appendices",
        "Model hash",
        "Result checksum",
        "Albright",
        "scikit-risk",
        "References",
        "quarto-xref",
        "tbl-academic-summary",
        "fig-profit_histogram",
    ):
        assert expected in html, expected
    assert "rendered from precomputed result artifacts" in html
    assert "```{python}" not in html
    assert "Table Table" not in html
    assert "Figure Figure" not in html

    reader = PdfReader(str(SAMPLE_DIR / "report.pdf"))
    pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
    for expected in (
        "Contract Bidding under Uncertainty",
        "Abstract",
        "Methods",
        "Results",
        "Discussion",
        "Conclusions",
        "Appendices",
        "Albright",
        "Bibliography",
    ):
        assert expected in pdf_text, expected

    with zipfile.ZipFile(SAMPLE_DIR / "report.docx") as archive:
        docx_xml = archive.read("word/document.xml").decode("utf-8")
    for expected in (
        "Contract Bidding under Uncertainty",
        "Abstract",
        "Methods",
        "Results",
        "Discussion",
        "Conclusions",
        "Appendices",
        "Albright",
        "References",
    ):
        assert expected in docx_xml, expected

    for source_name, docs_name in (
        ("report.html", "miller-manuscript.html"),
        ("report.pdf", "miller-manuscript.pdf"),
        ("report.docx", "miller-manuscript.docx"),
    ):
        assert _sha256(SAMPLE_DIR / source_name) == _sha256(
            DOCS_MANUSCRIPTS / docs_name
        )
    assert (DOCS_MANUSCRIPTS / "miller-manuscript-preview.png").stat().st_size > 0
    english = (REPO_ROOT / "docs" / "examples.md").read_text(encoding="utf-8")
    spanish = (REPO_ROOT / "docs" / "es" / "ejemplos.md").read_text(encoding="utf-8")
    for relative in (
        "assets/manuscripts/miller-manuscript.html",
        "assets/manuscripts/miller-manuscript.pdf",
        "assets/manuscripts/miller-manuscript.docx",
        "assets/manuscripts/miller-manuscript-preview.png",
    ):
        assert relative in english
        assert f"../{relative}" in spanish
        assert (REPO_ROOT / "docs" / relative).is_file()
