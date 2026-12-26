import json
import struct
import subprocess

import pytest
from skrisk import (
    ACADEMIC_REPORT_SECTION_IDS,
    REPORT_AUDIENCE_PRESETS,
    REPORT_SECTION_IDS,
    Model,
    Normal,
    build_model_dag,
    build_report_bundle,
    copy_report_template,
    export_reproducibility_package,
    load_report_bundle,
    model_to_dict,
    render_model_dag,
    render_report_bundle,
    validate_model_dict,
    verify_reproducibility_package,
    write_report_bundle,
)
from skrisk.exceptions import InvalidParameterError, SerializationError
from skrisk.reporting import (
    ReportArtifacts,
    ReportBundle,
    _generate_sections,
)


def _model(
    *,
    report_settings=None,
    metadata=None,
) -> Model:
    model = Model(
        seed=42,
        nsim=60,
        metadata={
            "title": "Report DAG Demo",
            "description": "Small model for report DAG tests.",
            "authors": ["Ada Analyst"],
            "assumptions": ["Inputs are independent."],
            "units": {"profit": "USD"},
            **(metadata or {}),
        },
        report_settings=report_settings or {},
    )
    model.add_input("price", 10.0, "Unit price")
    model.add_distribution(
        "demand",
        Normal(mu=100.0, sigma=10.0),
        description="Demand quantity",
    )
    model.add_formula("revenue", "price * demand", description="Revenue")
    model.add_output_formula("profit", "revenue - 5", description="Profit")
    return model


def _png_dimensions(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_report_bundle_model_dag_descriptor_contents_and_determinism():
    model = _model()
    result = model.run()
    bundle = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    )
    assert REPORT_SECTION_IDS[5] == "model_dag"
    assert "model_dag" in REPORT_SECTION_IDS
    assert "model_dag" in ACADEMIC_REPORT_SECTION_IDS
    assert "model_dag" in REPORT_AUDIENCE_PRESETS["consulting"]
    assert "model_dag" in REPORT_AUDIENCE_PRESETS["technical"]
    assert "model_dag" in REPORT_AUDIENCE_PRESETS["academic"]
    assert bundle.data["layout"]["sections"] == list(REPORT_SECTION_IDS)
    descriptor = bundle.data["model_dag"]
    assert bundle.model_dag == descriptor
    assert descriptor["id"] == "model_dag"
    assert descriptor["enabled"] is True
    assert descriptor["title"] == "Report DAG Demo"
    assert descriptor["caption"] == (
        "Model DAG for Report DAG Demo: 4 nodes and 3 edges."
    )
    assert "Directed acyclic graph for Report DAG Demo" in descriptor["alt_text"]
    assert "4 nodes" in descriptor["alt_text"]
    assert "3 edges" in descriptor["alt_text"]
    assert descriptor["node_count"] == 4
    assert descriptor["edge_count"] == 3
    assert descriptor["node_type_counts"] == {
        "distribution": 1,
        "formula": 1,
        "input": 1,
        "output": 1,
    }
    assert descriptor["outputs"] == ["profit"]
    assert descriptor["validation"]["valid"] is True
    assert descriptor["validation"]["error_count"] == 0
    assert descriptor["validation"]["warning_count"] == 0
    assert descriptor["theme"] == "light"
    assert descriptor["show_params"] is True
    assert descriptor["compact"] is False
    assert descriptor["path"] == "model_dag.svg"
    assert descriptor["svg_path"] == "model_dag.svg"
    assert descriptor["png_path"] == "model_dag.png"
    assert descriptor["raster_fallback"] == "model_dag.png"
    assert descriptor["figure_svg_path"] == "figures/model_dag.svg"
    assert descriptor["figure_png_path"] == "figures/model_dag.png"
    assert descriptor["assets"]["svg"]["path"] == "model_dag.svg"
    assert descriptor["assets"]["svg"]["media_type"] == "image/svg+xml"
    assert descriptor["assets"]["png"]["path"] == "model_dag.png"
    assert descriptor["assets"]["png"]["media_type"] == "image/png"
    assert descriptor["figure_assets"]["svg"]["path"] == "figures/model_dag.svg"
    assert descriptor["figure_assets"]["png"]["path"] == "figures/model_dag.png"
    assert set(descriptor["asset_paths"]) == {
        "model_dag.svg",
        "model_dag.png",
        "figures/model_dag.svg",
        "figures/model_dag.png",
    }
    legend_labels = {item["label"] for item in descriptor["legend"]}
    assert {
        "Input",
        "Distribution",
        "Formula",
        "Operation",
        "Output",
        "Missing reference",
        "Row-wise",
        "Error",
        "Warning",
        "Invalid / cycle edge",
    } <= legend_labels
    assert "shape" in descriptor["legend"][0]
    assert "encoding" in descriptor["legend"][0]
    assert descriptor["legend_text"]
    assert [node["name"] for node in descriptor["nodes"]] == [
        "price",
        "demand",
        "revenue",
        "profit",
    ]
    assert {(edge["source"], edge["target"]) for edge in descriptor["edges"]} == {
        ("price", "revenue"),
        ("demand", "revenue"),
        ("revenue", "profit"),
    }
    assert descriptor["model_hash"] == bundle.data["provenance"]["model_hash"]
    assert "shared skrisk.dag" in descriptor["provenance"]
    assert descriptor["source"] == "Model definition and shared skrisk.dag renderer"

    rendered_json = bundle.to_json()
    assert json.loads(rendered_json)["model_dag"] == descriptor
    reloaded = ReportBundle.from_json(rendered_json)
    assert reloaded.to_dict() == bundle.to_dict()
    assert reloaded.model_dag == descriptor
    second = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    )
    assert second.to_json() == rendered_json


def test_report_bundle_model_dag_optional_suppression_and_configuration():
    model = _model()
    result = model.run()
    disabled = build_report_bundle(
        model,
        result,
        include_model_dag=False,
        include_sensitivity=False,
        include_figures=False,
    )
    descriptor = disabled.data["model_dag"]
    assert descriptor["enabled"] is False
    assert descriptor["assets"] == {}
    assert descriptor["figure_assets"] == {}
    assert descriptor["asset_paths"] == []
    assert descriptor["path"] is None
    assert descriptor["svg_path"] is None
    assert descriptor["png_path"] is None
    assert descriptor["node_count"] == 4
    assert _generate_sections(disabled.data)["model_dag.qmd"] == ""

    report_settings_disabled = _model(report_settings={"include_model_dag": False})
    settings_bundle = build_report_bundle(
        report_settings_disabled,
        report_settings_disabled.run(),
        include_sensitivity=False,
        include_figures=False,
    )
    assert settings_bundle.data["model_dag"]["enabled"] is False

    nested_disabled = _model(report_settings={"model_dag": False})
    nested_bundle = build_report_bundle(
        nested_disabled,
        nested_disabled.run(),
        include_sensitivity=False,
        include_figures=False,
    )
    assert nested_bundle.data["model_dag"]["enabled"] is False

    branded_disabled = build_report_bundle(
        model,
        result,
        branding={"model_dag": False},
        include_sensitivity=False,
        include_figures=False,
    )
    assert branded_disabled.data["model_dag"]["enabled"] is False
    assert branded_disabled.data["branding"]["model_dag"] is False

    configured_model = _model(
        report_settings={
            "model_dag": {
                "theme": "dark",
                "show_params": False,
                "compact": True,
                "include_validation": False,
                "title": "Custom DAG",
                "caption": "Custom DAG caption.",
                "alt_text": "Custom DAG alt text.",
            }
        }
    )
    configured = build_report_bundle(
        configured_model,
        configured_model.run(),
        include_sensitivity=False,
        include_figures=False,
    )
    configured_descriptor = configured.data["model_dag"]
    assert configured_descriptor["enabled"] is True
    assert configured_descriptor["theme"] == "dark"
    assert configured_descriptor["show_params"] is False
    assert configured_descriptor["compact"] is True
    assert configured_descriptor["include_validation"] is False
    assert configured_descriptor["title"] == "Custom DAG"
    assert configured_descriptor["caption"] == "Custom DAG caption."
    assert configured_descriptor["alt_text"] == "Custom DAG alt text."

    branding_configured = build_report_bundle(
        model,
        result,
        branding={
            "include_model_dag": True,
            "model_dag": {"theme": "brand", "caption": "Brand DAG."},
        },
        include_sensitivity=False,
        include_figures=False,
    )
    assert branding_configured.data["model_dag"]["theme"] == "brand"
    assert branding_configured.data["model_dag"]["caption"] == "Brand DAG."

    metadata_branded_model = _model(
        metadata={
            "branding": {
                "model_dag": {"theme": "dark", "caption": "Metadata brand DAG."}
            }
        }
    )
    metadata_branded = build_report_bundle(
        metadata_branded_model,
        metadata_branded_model.run(),
        include_sensitivity=False,
        include_figures=False,
    )
    assert metadata_branded.data["model_dag"]["theme"] == "dark"
    assert metadata_branded.data["model_dag"]["caption"] == "Metadata brand DAG."
    explicit_branding = build_report_bundle(
        metadata_branded_model,
        metadata_branded_model.run(),
        branding={"model_dag": {"theme": "brand", "caption": "Explicit brand DAG."}},
        include_sensitivity=False,
        include_figures=False,
    )
    assert explicit_branding.data["model_dag"]["theme"] == "brand"
    assert explicit_branding.data["model_dag"]["caption"] == "Explicit brand DAG."
    explicit_argument = build_report_bundle(
        metadata_branded_model,
        metadata_branded_model.run(),
        branding={"model_dag": {"theme": "brand"}},
        model_dag={"theme": "light", "caption": "Argument DAG."},
        include_sensitivity=False,
        include_figures=False,
    )
    assert explicit_argument.data["model_dag"]["theme"] == "light"
    assert explicit_argument.data["model_dag"]["caption"] == "Argument DAG."
    retitled = build_report_bundle(
        model,
        result,
        model_dag={"title": "Retitled DAG"},
        include_sensitivity=False,
        include_figures=False,
    )
    assert retitled.data["model_dag"]["title"] == "Retitled DAG"
    assert (
        retitled.data["model_dag"]["caption"]
        == "Model DAG for Retitled DAG: 4 nodes and 3 edges."
    )
    assert (
        "Directed acyclic graph for Retitled DAG"
        in retitled.data["model_dag"]["alt_text"]
    )
    assert validate_model_dict(model_to_dict(configured_model)).is_valid

    explicit_enable = build_report_bundle(
        report_settings_disabled,
        report_settings_disabled.run(),
        include_model_dag=True,
        include_sensitivity=False,
        include_figures=False,
    )
    assert explicit_enable.data["model_dag"]["enabled"] is True
    assert explicit_enable.data["model_dag"]["assets"]

    with pytest.raises(InvalidParameterError, match="include_model_dag"):
        build_report_bundle(model, result, include_model_dag="yes")
    with pytest.raises(InvalidParameterError, match="model_dag"):
        build_report_bundle(model, result, model_dag=42)
    with pytest.raises(InvalidParameterError, match="theme"):
        build_report_bundle(model, result, model_dag={"theme": "neon"})
    with pytest.raises(InvalidParameterError, match="show_params"):
        build_report_bundle(model, result, model_dag={"show_params": "yes"})
    with pytest.raises(InvalidParameterError, match="include_model_dag"):
        build_report_bundle(
            model,
            result,
            branding={"include_model_dag": "yes"},
        )


def test_write_report_bundle_stages_deterministic_model_dag_assets(tmp_path):
    model = _model()
    result = model.run()
    bundle = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    )
    output_dir = tmp_path / "bundle"
    artifacts = write_report_bundle(bundle, output_dir)
    assert artifacts.model_dag_svg == output_dir / "model_dag.svg"
    assert artifacts.model_dag_png == output_dir / "model_dag.png"
    assert set(artifacts.model_dag_assets) == {
        output_dir / "model_dag.svg",
        output_dir / "model_dag.png",
        output_dir / "figures" / "model_dag.svg",
        output_dir / "figures" / "model_dag.png",
    }
    artifact_payload = artifacts.to_dict()
    assert artifact_payload["model_dag_svg"] == str(output_dir / "model_dag.svg")
    assert artifact_payload["model_dag_png"] == str(output_dir / "model_dag.png")
    assert len(artifact_payload["model_dag_assets"]) == 4

    expected_dag = build_model_dag(model, title="Report DAG Demo")
    expected_svg = render_model_dag(expected_dag, format="svg", theme="light")
    svg_text = artifacts.model_dag_svg.read_text(encoding="utf-8")
    assert svg_text == expected_svg
    assert (output_dir / "figures" / "model_dag.svg").read_text(
        encoding="utf-8"
    ) == svg_text
    assert svg_text == render_model_dag(
        build_model_dag(model, title="Report DAG Demo"),
        format="svg",
        theme="light",
    )
    assert "Report DAG Demo" in svg_text
    assert "@media print" in svg_text
    assert "<title" in svg_text and "<desc" in svg_text
    assert "price" in svg_text and "profit" in svg_text

    png_bytes = artifacts.model_dag_png.read_bytes()
    width, height = _png_dimensions(png_bytes)
    assert width > 600 and height > 300
    assert (output_dir / "figures" / "model_dag.png").read_bytes() == png_bytes

    second_dir = tmp_path / "bundle-2"
    second = write_report_bundle(bundle, second_dir)
    assert second.model_dag_svg.read_bytes() == artifacts.model_dag_svg.read_bytes()
    assert second.model_dag_png.read_bytes() == png_bytes

    # A loaded bundle copies its existing assets without needing the model.
    loaded = load_report_bundle(artifacts.report_json)
    copied_dir = tmp_path / "bundle-copy"
    copied = write_report_bundle(loaded, copied_dir)
    assert copied.model_dag_svg.read_text(encoding="utf-8") == svg_text
    assert copied.model_dag_png.read_bytes() == png_bytes

    # A bare mapping without model/source cannot invent DAG assets, but an
    # explicit model can regenerate them deterministically.
    data_only = ReportBundle.from_dict(bundle.to_dict())
    with pytest.raises(FileNotFoundError, match="model DAG asset"):
        write_report_bundle(data_only, tmp_path / "data-only")
    regenerated = write_report_bundle(data_only, tmp_path / "regenerated", model=model)
    assert regenerated.model_dag_svg.read_text(encoding="utf-8") == svg_text
    assert regenerated.model_dag_png.read_bytes() == png_bytes

    # Suppressed diagrams do not write DAG assets.
    disabled_bundle = build_report_bundle(
        model,
        result,
        include_model_dag=False,
        include_sensitivity=False,
        include_figures=False,
    )
    disabled_dir = tmp_path / "disabled"
    disabled = write_report_bundle(disabled_bundle, disabled_dir)
    assert disabled.model_dag_svg is None
    assert disabled.model_dag_png is None
    assert disabled.model_dag_assets == ()
    assert list(disabled_dir.glob("model_dag.*")) == []
    assert not (
        (disabled_dir / "figures").is_dir()
        and list((disabled_dir / "figures").glob("model_dag.*"))
    )
    assert json.loads(disabled.report_json.read_text())["model_dag"]["enabled"] is False


def test_model_dag_section_render_and_template_updates(tmp_path):
    model = _model()
    result = model.run()
    bundle = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    )
    sections = _generate_sections(bundle.data)
    model_dag_qmd = sections["model_dag.qmd"]
    for expected in (
        "# Model structure",
        "fig-model_dag",
        "model_dag.svg",
        "fig-alt=",
        "Directed acyclic graph for Report DAG Demo",
        "## DAG legend",
        "tbl-model-dag-legend",
        "Input",
        "Distribution",
        "Formula",
        "Operation",
        "Output",
        "## Model structure summary",
        "The model contains **4** nodes and **3** edges.",
        "tbl-model-dag-summary",
        "## Model structure table",
        "tbl-model-structure",
        "price",
        "demand",
        "revenue",
        "profit",
        "Parameters / expression / operation",
        "## Diagram provenance",
        "Generated deterministically from model",
    ):
        assert expected in model_dag_qmd, expected

    # Academic manuscripts use the same model structure section.
    academic_bundle = build_report_bundle(
        model,
        result,
        audience="academic",
        include_sensitivity=False,
        include_figures=False,
    )
    assert "model_dag" in academic_bundle.data["layout"]["sections"]
    academic_sections = _generate_sections(academic_bundle.data)
    assert "# Model structure" in academic_sections["model_dag.qmd"]

    template = copy_report_template(tmp_path / "template")
    qmd = (template / "report.qmd").read_text(encoding="utf-8")
    assert "{{< include _sections/model_dag.qmd >}}" in qmd
    academic_template = copy_report_template(
        tmp_path / "academic-template", template="academic"
    )
    academic_qmd = (academic_template / "report.qmd").read_text(encoding="utf-8")
    assert "{{< include _sections/model_dag.qmd >}}" in academic_qmd
    for styles_path in (template / "styles.css", academic_template / "styles.css"):
        styles = styles_path.read_text(encoding="utf-8")
        assert 'img[src*="model_dag"]' in styles
        assert "height: auto;" in styles


def test_reproducibility_package_includes_model_dag_assets(tmp_path):
    model = _model()
    result = model.run()
    archive_path = tmp_path / "package.zip"
    artifacts = export_reproducibility_package(
        model,
        result,
        archive_path,
        include_report=False,
    )
    members = set(artifacts.files)
    assert {
        "report/model_dag.svg",
        "report/model_dag.png",
        "report/figures/model_dag.svg",
        "report/figures/model_dag.png",
        "report/quarto-source/model_dag.svg",
        "report/quarto-source/model_dag.png",
    } <= members
    assert artifacts.checksums["report/model_dag.svg"]
    assert artifacts.checksums["report/model_dag.png"]
    report_summary = artifacts.package_manifest["report"]
    assert report_summary["model_dag"]["included"] is True
    assert report_summary["model_dag"]["svg"] == "report/model_dag.svg"
    assert report_summary["model_dag"]["png"] == "report/model_dag.png"
    assert report_summary["model_dag"]["node_count"] == 4
    assert report_summary["model_dag"]["edge_count"] == 3
    assert report_summary["model_dag"]["title"] == "Report DAG Demo"
    assert report_summary["model_dag"]["alt_text"]
    assert report_summary["model_dag"]["legend"]
    assert verify_reproducibility_package(archive_path)["valid"] is True

    import zipfile

    with zipfile.ZipFile(archive_path) as archive:
        assert archive.read("report/model_dag.svg") == archive.read(
            "report/figures/model_dag.svg"
        )
        assert archive.read("report/model_dag.png") == archive.read(
            "report/figures/model_dag.png"
        )
        assert archive.read("report/model_dag.svg") == archive.read(
            "report/quarto-source/model_dag.svg"
        )
        readme = archive.read("README.md").decode("utf-8")
    assert "report/model_dag.svg" in readme
    assert "report/model_dag.png" in readme

    disabled_model = _model(report_settings={"include_model_dag": False})
    disabled_path = tmp_path / "disabled.zip"
    disabled = export_reproducibility_package(
        disabled_model,
        disabled_model.run(),
        disabled_path,
        include_report=False,
    )
    assert "report/model_dag.svg" not in disabled.files
    assert disabled.package_manifest["report"]["model_dag"]["included"] is False

    brand_disabled_path = tmp_path / "brand-disabled.zip"
    brand_disabled = export_reproducibility_package(
        model,
        result,
        brand_disabled_path,
        include_report=False,
        brand_file={"report": {"include_model_dag": False}},
    )
    assert "report/model_dag.svg" not in brand_disabled.files
    assert brand_disabled.package_manifest["report"]["model_dag"]["included"] is False


def test_old_report_bundle_without_model_dag_remains_compatible(tmp_path):
    model = _model()
    result = model.run()
    bundle = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    )
    legacy = bundle.to_dict()
    legacy.pop("model_dag")
    legacy["layout"]["sections"] = [
        section for section in legacy["layout"]["sections"] if section != "model_dag"
    ]
    legacy["layout"]["available_sections"] = [
        section
        for section in legacy["layout"]["available_sections"]
        if section != "model_dag"
    ]
    loaded = ReportBundle.from_dict(legacy)
    assert loaded.model_dag is None
    artifacts = write_report_bundle(loaded, tmp_path / "legacy")
    assert artifacts.model_dag_svg is None
    assert artifacts.model_dag_png is None
    assert artifacts.model_dag_assets == ()
    with pytest.raises(SerializationError, match="model_dag"):
        ReportBundle.from_dict({**legacy, "model_dag": "invalid"})
    assert isinstance(artifacts, ReportArtifacts)


def _fake_quarto_render(monkeypatch) -> None:
    monkeypatch.setattr(
        "skrisk.reporting.find_quarto",
        lambda *_args, **_kwargs: "/fake/quarto",
    )
    monkeypatch.setattr(
        "skrisk.reporting._version_for_executable",
        lambda *_args, **_kwargs: "9.9.9",
    )

    def fake_render(project_dir, *, executable, format_name, **_kwargs):
        stage = project_dir / "_output"
        stage.mkdir(exist_ok=True)
        extension = {"html": ".html", "pdf": ".pdf", "docx": ".docx"}[format_name]
        (stage / f"report{extension}").write_text(
            f"rendered {format_name}", encoding="utf-8"
        )
        return (
            (executable, "render", format_name),
            subprocess.CompletedProcess([], 0),
        )

    monkeypatch.setattr("skrisk.reporting._run_quarto_render", fake_render)


def test_render_report_bundle_regenerates_dag_for_loaded_and_legacy_bundles(
    tmp_path, monkeypatch
):
    _fake_quarto_render(monkeypatch)
    model = _model()
    result = model.run()

    disabled = build_report_bundle(
        model,
        result,
        include_model_dag=False,
        include_sensitivity=False,
        include_figures=False,
    )
    loaded_disabled = ReportBundle.from_dict(disabled.to_dict())
    enabled_output = tmp_path / "enabled-loaded"
    enabled = render_report_bundle(
        loaded_disabled,
        enabled_output,
        format="html",
        include_model_dag=True,
        model=model,
    )
    assert enabled.model_dag_svg == enabled_output / "model_dag.svg"
    assert enabled.model_dag_png == enabled_output / "model_dag.png"
    assert enabled.model_dag_svg.is_file()
    assert enabled.model_dag_png.is_file()
    assert (enabled_output / "figures" / "model_dag.svg").is_file()
    enabled_contract = json.loads(enabled.report_json.read_text(encoding="utf-8"))
    assert enabled_contract["model_dag"]["enabled"] is True
    assert enabled_contract["model_dag"]["title"] == "Report DAG Demo"
    assert enabled_contract["model_dag"]["caption"] == (
        "Model DAG for Report DAG Demo: 4 nodes and 3 edges."
    )

    legacy_data = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    ).to_dict()
    legacy_data.pop("model_dag")
    legacy_data["layout"]["sections"] = [
        section
        for section in legacy_data["layout"]["sections"]
        if section != "model_dag"
    ]
    legacy_data["layout"]["available_sections"] = [
        section
        for section in legacy_data["layout"]["available_sections"]
        if section != "model_dag"
    ]
    loaded_legacy = ReportBundle.from_dict(legacy_data)
    assert "model_dag" not in loaded_legacy.data["layout"]["sections"]
    assert _generate_sections(loaded_legacy.data)["model_dag.qmd"] == ""
    legacy_output = tmp_path / "enabled-legacy"
    legacy = render_report_bundle(
        loaded_legacy,
        legacy_output,
        format="html",
        include_model_dag=True,
        model=model,
    )
    assert legacy.model_dag_svg is not None and legacy.model_dag_svg.is_file()
    assert legacy.model_dag_png is not None and legacy.model_dag_png.is_file()
    legacy_contract = json.loads(legacy.report_json.read_text(encoding="utf-8"))
    assert legacy_contract["model_dag"]["enabled"] is True
    assert legacy_contract["model_dag"]["node_count"] == 4
    sections = legacy_contract["layout"]["sections"]
    assert sections.index("model_dag") == sections.index("data_provenance") + 1
    assert "model_dag" in legacy_contract["layout"]["available_sections"]
