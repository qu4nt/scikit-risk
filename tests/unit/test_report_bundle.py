import hashlib
import json
import subprocess
from pathlib import Path

import pytest
from skrisk import Model, Normal
from skrisk.exceptions import InvalidParameterError, SerializationError
from skrisk.reporting import (
    REPORT_AUDIENCE_PRESETS,
    REPORT_BUNDLE_KIND,
    REPORT_BUNDLE_VERSION,
    REPORT_SECTION_IDS,
    ReportBundle,
    build_report_bundle,
    copy_report_template,
    find_quarto,
    load_report_bundle,
    render_report,
    render_report_bundle,
    write_report_bundle,
)
from skrisk.scenarios import run_scenarios
from skrisk.sensitivity import sensitivity_analysis


def _model(seed=42, nsim=120):
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "report-demo",
            "title": "Report Demo",
            "subtitle": "Quarto contract test",
            "description": "A deterministic reporting test model.",
            "authors": ["Alice Example", "Bob Example"],
            "organization": "Qu4nt",
            "client": "Example Client",
            "date": "2026-12-23",
            "version": "1.2",
            "assumptions": [
                "Demand and cost are jointly normal unless correlated.",
                "Prices remain fixed during each simulation.",
            ],
            "limitations": ["Model is for demonstration purposes."],
            "citations": ["Example (2026). Reporting reference."],
            "units": {"profit": "USD"},
        },
        report_settings={"formats": ["html"], "include_plots": True},
    )
    model.add_input("price", 10.0, "Unit price")
    model.add_distribution(
        "demand",
        Normal(mu=100.0, sigma=10.0),
        description="Demand quantity",
    )
    model.add_distribution(
        "cost",
        Normal(mu=20.0, sigma=5.0),
        description="Unit cost",
    )
    model.set_correlations(["demand", "cost"], [[1.0, -0.35], [-0.35, 1.0]])
    model.add_output_formula(
        "profit",
        "price * demand - cost",
        description="Total profit",
    )
    return model


def _bundle_fixture():
    model = _model()
    result = model.run()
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
        nsim=60,
    )
    sensitivity = sensitivity_analysis(result, "profit")
    bundle = build_report_bundle(
        model,
        result,
        sensitivity=sensitivity,
        scenarios=scenarios,
        confidence_levels=(0.90, 0.95),
    )
    return model, result, scenarios, sensitivity, bundle


def test_build_report_bundle_contract_contents_and_traceability():
    model, result, scenarios, sensitivity, bundle = _bundle_fixture()
    manifest = result.run_manifest()
    data = bundle.to_dict()

    assert bundle.kind == REPORT_BUNDLE_KIND
    assert bundle.format_version == REPORT_BUNDLE_VERSION
    assert data["format_version"] == REPORT_BUNDLE_VERSION
    assert data["generated_by"]["package"] == "scikit-risk"
    assert data["metadata"]["title"] == "Report Demo"
    assert data["metadata"]["subtitle"] == "Quarto contract test"
    assert data["metadata"]["authors"] == ["Alice Example", "Bob Example"]
    assert data["metadata"]["organization"] == "Qu4nt"
    assert data["metadata"]["client"] == "Example Client"
    assert data["metadata"]["assumptions"] == [
        "Demand and cost are jointly normal unless correlated.",
        "Prices remain fixed during each simulation.",
    ]
    assert data["metadata"]["limitations"] == ["Model is for demonstration purposes."]
    assert data["metadata"]["author_details"][0]["name"] == "Alice Example"

    assert data["model"]["hash"] == manifest["model_hash"]
    assert data["model"]["format_version"] == model.format_version
    assert data["model"]["report_settings"] == {
        "formats": ["html"],
        "include_plots": True,
    }
    assert data["model"]["outputs"] == ["profit"]
    assert data["run"]["seed"] == result.seed
    assert data["run"]["nsim"] == result.nsim
    assert data["run"]["result_checksum"] == manifest["result_checksum"]
    assert data["run"]["outputs"] == ["profit"]

    tables = data["tables"]
    assert tables["inputs"][0]["node"] == "price"
    assert tables["inputs"][0]["value"] == 10.0
    distributions = {item["node"]: item for item in tables["distributions"]}
    assert set(distributions) == {"demand", "cost"}
    assert distributions["demand"]["distribution"] == "normal"
    assert distributions["demand"]["parameters"] == {"mu": 100.0, "sigma": 10.0}
    assert distributions["demand"]["truncation"] == {
        "lower": None,
        "upper": None,
    }
    correlation = tables["correlations"]["groups"][0]
    assert correlation["nodes"] == ["demand", "cost"]
    assert correlation["matrix"] == [[1.0, -0.35], [-0.35, 1.0]]
    assert tables["correlations"]["diagnostics"]["groups"]
    assert tables["correlations"]["diagnostics"]["groups"][0]["max_abs_error"] >= 0.0

    summary_records = tables["summary"]
    assert len(summary_records) == 1
    summary = summary_records[0]
    expected_summary = result.summary().to_records()[0]
    assert summary["node"] == "profit"
    assert summary["mean"] == pytest.approx(expected_summary["mean"])
    assert summary["std"] == pytest.approx(expected_summary["std"])
    assert summary["mean_ci_lower"] == pytest.approx(expected_summary["mean_ci_lower"])
    assert summary["percentiles"] == expected_summary["percentiles"]

    risk_record = tables["risk_metrics"][0]
    expected_risk = result.risk_metrics(confidence_levels=(0.90, 0.95)).to_records()[0]
    assert risk_record["node"] == "profit"
    assert set(risk_record["confidence_levels"]) == {0.9, 0.95}
    assert risk_record["var_95"] == pytest.approx(expected_risk["var_95"])
    assert risk_record["var_90"] == pytest.approx(expected_risk["var_90"])
    assert risk_record["cvar_95"] == pytest.approx(expected_risk["cvar_95"])
    assert risk_record["unit"] == "USD"

    assert tables["sensitivity"] == sensitivity.to_records()
    assert tables["scenarios"] == scenarios.to_records()
    assert data["analysis"]["sensitivity_outputs"] == ["profit"]
    assert data["analysis"]["scenario_count"] == len(scenarios.to_records())

    assert data["bibliography"]["file"] == "references.bib"
    assert data["bibliography"]["entries"][0]["title"] == (
        "Example (2026). Reporting reference."
    )
    figure_paths = [item["path"] for item in data["figures"]]
    assert figure_paths == [
        "figures/profit_histogram.png",
        "figures/profit_tornado.png",
    ]
    assert all(item["caption"] for item in data["figures"])

    provenance = data["provenance"]
    assert provenance["manifest"] == manifest
    assert provenance["manifest_file"] == "manifest.json"
    assert provenance["manifest_version"] == manifest["manifest_version"]
    assert provenance["model_hash"] == manifest["model_hash"]
    assert provenance["result_checksum"] == manifest["result_checksum"]
    assert provenance["environment"] == manifest["environment"]
    assert provenance["input_data"] == manifest["input_data"]

    # Values serialize deterministically as strict JSON and round-trip.
    text = bundle.to_json()
    parsed = json.loads(text)
    assert parsed == data
    assert "NaN" not in text
    assert "Infinity" not in text
    round_tripped = ReportBundle.from_json(text)
    assert round_tripped.to_dict() == data
    assert ReportBundle.from_dict(data).to_dict() == data
    mutable = bundle.to_dict()
    mutable["metadata"]["title"] = "changed"
    assert bundle.data["metadata"]["title"] == "Report Demo"

    # Invalid or incompatible contracts yield clear serialization errors.
    with pytest.raises(SerializationError, match="kind"):
        ReportBundle.from_dict({**data, "kind": "other"})
    with pytest.raises(SerializationError, match="format_version"):
        ReportBundle.from_dict({**data, "format_version": 99})
    with pytest.raises(SerializationError, match="missing required"):
        ReportBundle.from_dict({"kind": REPORT_BUNDLE_KIND})
    with pytest.raises(SerializationError, match="Invalid report bundle JSON"):
        ReportBundle.from_json("{not json")
    with pytest.raises(SerializationError, match="missing|required|tables"):
        ReportBundle.from_dict({**data, "tables": []})


def test_build_report_bundle_without_optional_sections_and_custom_inputs(tmp_path):
    model = _model()
    result = model.run()
    bib_path = tmp_path / "custom.bib"
    bib_path.write_text(
        "@article{alpha2026,\n"
        "  title = {Alpha Study},\n"
        "  author = {Alpha, Ada and Beta, Bea},\n"
        "  year = {2026}\n"
        "}\n",
        encoding="utf-8",
    )
    bundle = build_report_bundle(
        model,
        result,
        metadata={"title": "Custom Title"},
        assumptions="Only one assumption.",
        bibliography=bib_path,
        include_sensitivity=False,
        include_figures=False,
        summary_options={"percentiles": (0.1, 0.9)},
    )
    data = bundle.to_dict()
    assert data["metadata"]["title"] == "Custom Title"
    assert data["metadata"]["assumptions"] == ["Only one assumption."]
    assert data["figures"] == []
    assert data["tables"]["sensitivity"] == []
    assert data["tables"]["scenarios"] == []
    assert data["analysis"]["sensitivity_outputs"] == []
    entry = data["bibliography"]["entries"][0]
    assert entry["id"] == "alpha2026"
    assert entry["title"] == "Alpha Study"
    assert entry["authors"] == ["Alpha, Ada", "Beta, Bea"]
    assert entry["year"] == "2026"
    assert "@article{alpha2026" in entry["raw"]
    assert "p10" in data["tables"]["summary"][0]["percentiles"]
    assert "p90" in data["tables"]["summary"][0]["percentiles"]

    # User-supplied bibliography entries are also accepted and deterministic.
    structured = build_report_bundle(
        model,
        result,
        bibliography=[
            {
                "id": "manual",
                "title": "Manual Reference",
                "authors": ["Doe, Jane"],
                "year": "2025",
            }
        ],
        include_sensitivity=False,
        include_figures=False,
    )
    raw = structured.bibliography["entries"][0]["raw"]
    assert "@misc{manual" in raw
    assert "Manual Reference" in raw

    with pytest.raises(FileNotFoundError, match="Bibliography file not found"):
        build_report_bundle(
            model,
            result,
            bibliography=tmp_path / "missing.bib",
            include_sensitivity=False,
            include_figures=False,
        )
    with pytest.raises(InvalidParameterError, match="figure_format"):
        build_report_bundle(
            model,
            result,
            figure_format="gif",
            include_sensitivity=False,
        )
    with pytest.raises(InvalidParameterError, match="summary_options"):
        build_report_bundle(
            model,
            result,
            summary_options=[],
            include_sensitivity=False,
            include_figures=False,
        )
    with pytest.raises(InvalidParameterError, match="scenarios"):
        build_report_bundle(
            model,
            result,
            scenarios=42,
            include_sensitivity=False,
            include_figures=False,
        )


def test_write_report_bundle_explicit_locations_figures_and_reload(
    tmp_path, monkeypatch
):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    _, result, _, _, bundle = _bundle_fixture()
    output_dir = tmp_path / "bundle-out"

    artifacts = write_report_bundle(bundle, output_dir)

    assert artifacts.output_dir == output_dir
    assert artifacts.report_json == output_dir / "report.json"
    assert artifacts.manifest_path == output_dir / "manifest.json"
    assert artifacts.bibliography_path == output_dir / "references.bib"
    assert artifacts.rendered == {}
    assert artifacts.project_dir is None
    assert list(cwd.iterdir()) == []
    for path in (
        artifacts.report_json,
        artifacts.manifest_path,
        artifacts.bibliography_path,
        *artifacts.figures,
    ):
        assert path.is_file()
    assert [path.name for path in artifacts.figures] == [
        "profit_histogram.png",
        "profit_tornado.png",
    ]
    for figure in artifacts.figures:
        assert figure.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")

    written_contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    assert written_contract == bundle.to_dict()
    written_manifest = json.loads(artifacts.manifest_path.read_text(encoding="utf-8"))
    assert written_manifest == result.run_manifest()
    assert (
        hashlib.sha256(artifacts.manifest_path.read_bytes()).hexdigest()
        == (written_contract["provenance"]["manifest_sha256"])
    )
    bib = artifacts.bibliography_path.read_text(encoding="utf-8")
    assert "@misc{reference1" in bib
    assert "Reporting reference" in bib

    reloaded = load_report_bundle(artifacts.report_json)
    assert reloaded.to_dict() == bundle.to_dict()
    reloaded_second = tmp_path / "bundle-copy"
    copied = write_report_bundle(reloaded, reloaded_second)
    assert copied.report_json.is_file()
    assert [path.name for path in copied.figures] == [
        "profit_histogram.png",
        "profit_tornado.png",
    ]
    assert (reloaded_second / "figures" / "profit_histogram.png").is_file()
    assert list(cwd.iterdir()) == []

    # A loaded bundle created from a mapping with figure specs and no result or
    # source directory cannot invent figure files silently.
    data_only = ReportBundle.from_dict(bundle.to_dict())
    with pytest.raises(FileNotFoundError, match="Cannot materialize report figure"):
        write_report_bundle(data_only, tmp_path / "no-figures")

    existing_file = tmp_path / "existing.txt"
    existing_file.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError, match="not a directory"):
        write_report_bundle(bundle, existing_file)
    with pytest.raises(InvalidParameterError, match="non-empty"):
        write_report_bundle(bundle, "  ")
    second = tmp_path / "second-out"
    write_report_bundle(bundle, second)
    with pytest.raises(FileExistsError, match="not empty"):
        write_report_bundle(bundle, second, overwrite=False)
    with pytest.raises(FileNotFoundError, match="Report bundle file not found"):
        load_report_bundle(tmp_path / "missing-report.json")


def test_report_bundle_copies_and_does_not_rerun_simulations(tmp_path, monkeypatch):
    model = _model()
    result = model.run()
    calls = {"count": 0}

    def forbidden_run(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("reporting must not re-run simulations")

    monkeypatch.setattr(model, "run", forbidden_run)
    bundle = build_report_bundle(model, result)
    write_report_bundle(bundle, tmp_path / "out")
    assert calls["count"] == 0
    assert bundle.data["run"]["seed"] == result.seed


def test_report_template_copy_and_preflight_validation(tmp_path):
    template_dir = copy_report_template(tmp_path / "template")
    expected = {
        "_quarto.yml",
        "brand.yml",
        "logo.png",
        "styles.css",
        "report.qmd",
        "references.bib",
    }
    assert {path.name for path in template_dir.iterdir()} == expected
    qmd = (template_dir / "report.qmd").read_text(encoding="utf-8")
    assert "%%SKRISK_TITLE%%" in qmd
    assert "{{< include _sections/summary.qmd >}}" in qmd
    quarto_yml = (template_dir / "_quarto.yml").read_text(encoding="utf-8")
    assert "enabled: false" in quarto_yml
    assert "typst:" in quarto_yml
    assert "pdf:" in quarto_yml
    assert "docx:" in quarto_yml
    assert "%%SKRISK_SECTIONS_START%%" in qmd
    brand_yaml = (template_dir / "brand.yml").read_text(encoding="utf-8")
    assert "report:" in brand_yaml
    assert "logo.png" in brand_yaml
    styles = (template_dir / "styles.css").read_text(encoding="utf-8")
    cover_rule = styles.split(".report-cover img {", 1)[1].split("}", 1)[0]
    assert "height: auto;" in cover_rule
    assert "width: auto;" in cover_rule
    assert "max-width: 100%;" in cover_rule
    assert "object-fit: contain;" in cover_rule
    with pytest.raises(FileExistsError, match="not empty"):
        copy_report_template(template_dir)
    copy_report_template(template_dir, overwrite=True)
    existing_file = tmp_path / "file"
    existing_file.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError, match="not a directory"):
        copy_report_template(existing_file)
    with pytest.raises(InvalidParameterError, match="non-empty"):
        copy_report_template("")

    model = _model(nsim=10)
    result = model.run()
    with pytest.raises(NotADirectoryError, match="not a directory"):
        render_report(model, result, existing_file)
    with pytest.raises(InvalidParameterError, match="Unsupported report format"):
        render_report(model, result, tmp_path / "out-format", format="rtf")
    with pytest.raises(FileNotFoundError, match="template directory not found"):
        render_report(
            model,
            result,
            tmp_path / "out-template",
            template_dir=tmp_path / "missing-template",
        )


def test_missing_quarto_is_detected_with_install_guidance(tmp_path, monkeypatch):
    model = _model(nsim=10)
    result = model.run()
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    monkeypatch.setattr("skrisk.reporting.shutil.which", lambda *_: None)
    with pytest.raises(FileNotFoundError) as exc_info:
        find_quarto()
    message = str(exc_info.value)
    assert "quarto" in message
    assert "external binary" in message
    assert "not installed by uv" in message
    assert "https://quarto.org/docs/get-started/" in message

    output_dir = tmp_path / "missing-quarto-out"
    with pytest.raises(FileNotFoundError, match="quarto.org/docs/get-started"):
        render_report(model, result, output_dir)
    assert not output_dir.exists()
    assert list(cwd.iterdir()) == []
    with pytest.raises(InvalidParameterError, match="non-empty"):
        find_quarto("  ")


def test_quarto_render_failure_reports_stderr_and_leaves_output_untouched(
    tmp_path, monkeypatch
):
    model = _model(nsim=10)
    result = model.run()
    calls: list[tuple[list[str], Path | None]] = []

    def fake_run(command, **kwargs):
        calls.append((list(command), kwargs.get("cwd")))
        if "--version" in command:
            return subprocess.CompletedProcess(command, 0, "9.9.9\n", "")
        return subprocess.CompletedProcess(command, 3, "", "pandoc failed to render")

    monkeypatch.setattr("skrisk.reporting.shutil.which", lambda *_: "/fake/quarto")
    monkeypatch.setattr("skrisk.reporting.subprocess.run", fake_run)
    output_dir = tmp_path / "failed-render"
    with pytest.raises(RuntimeError) as exc_info:
        render_report(model, result, output_dir)
    message = str(exc_info.value)
    assert "exit code 3" in message
    assert "pandoc failed to render" in message
    assert not output_dir.exists()
    render_call = next(call for call in calls if "render" in call[0])
    assert "--no-execute" in render_call[0]
    assert "--output-dir" in render_call[0]
    assert render_call[1] is not None
    assert render_call[1] != tmp_path


def test_quarto_overwrite_guard_rejects_non_empty_output_directory(tmp_path):
    model = _model(nsim=10)
    result = model.run()
    output_dir = tmp_path / "existing"
    output_dir.mkdir()
    (output_dir / "old.txt").write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError, match="not empty"):
        render_report(model, result, output_dir, overwrite=False)
    assert (output_dir / "old.txt").read_text(encoding="utf-8") == "keep"


def test_report_format_pdf_engine_brand_and_version_validation(tmp_path, monkeypatch):
    model = _model(nsim=10)
    result = model.run()
    with pytest.raises(InvalidParameterError, match="either format or formats"):
        render_report(model, result, tmp_path / "both", format="html", formats="pdf")
    with pytest.raises(InvalidParameterError, match="Unsupported report format"):
        render_report(model, result, tmp_path / "bad-format", format="markdown")
    with pytest.raises(InvalidParameterError, match="Unsupported PDF engine"):
        render_report(model, result, tmp_path / "bad-engine", pdf_engine="chrome")
    with pytest.raises(FileNotFoundError, match="brand file not found"):
        render_report(
            model,
            result,
            tmp_path / "missing-brand",
            brand_file=tmp_path / "missing-brand.yml",
        )
    brand_dir = tmp_path / "brand-dir"
    brand_dir.mkdir()
    with pytest.raises(NotADirectoryError, match="not a file"):
        render_report(model, result, tmp_path / "brand-dir-out", brand_file=brand_dir)

    # Default PDF requires the external Typst CLI.
    monkeypatch.setattr(
        "skrisk.reporting.shutil.which",
        lambda name: "/fake/quarto" if str(name) == "quarto" else None,
    )
    monkeypatch.setattr(
        "skrisk.reporting.subprocess.run",
        lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0, "9.9.9\n", ""
        ),
    )
    output_dir = tmp_path / "missing-typst"
    with pytest.raises(FileNotFoundError) as exc_info:
        render_report(model, result, output_dir, formats="pdf")
    message = str(exc_info.value)
    assert "typst" in message.lower()
    assert "external" in message
    assert "not installed by uv" in message
    assert not output_dir.exists()

    # Missing brand/typst errors are checked before Quarto render; validate
    # version compatibility before any staging or simulation work.
    versions = iter(["1.5.2", "not-a-version", "9.9.9"])
    monkeypatch.setattr(
        "skrisk.reporting.subprocess.run",
        lambda command, **kwargs: subprocess.CompletedProcess(
            command, 0, next(versions) + "\n", ""
        ),
    )
    with pytest.raises(RuntimeError, match="too old"):
        render_report(model, result, tmp_path / "old-quarto")
    assert not (tmp_path / "old-quarto").exists()
    with pytest.raises(RuntimeError, match="Could not parse Quarto version"):
        render_report(model, result, tmp_path / "unparseable-quarto")


def test_render_report_bundle_reports_progress_stages(tmp_path, monkeypatch):
    from skrisk.reporting import REPORT_BUNDLE_FILENAME

    model = _model(nsim=10)
    result = model.run()
    bundle = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    )
    assert REPORT_BUNDLE_FILENAME == "report.json"
    monkeypatch.setattr(
        "skrisk.reporting.find_quarto", lambda *_args, **_kwargs: "/fake/quarto"
    )
    monkeypatch.setattr(
        "skrisk.reporting._version_for_executable", lambda *_args: "9.9.9"
    )

    def fake_render(project_dir, *, executable, format_name, **_kwargs):
        stage = project_dir / "_output"
        stage.mkdir(exist_ok=True)
        extension = {"html": ".html", "pdf": ".pdf", "docx": ".docx"}[format_name]
        (stage / f"report{extension}").write_text(
            f"rendered {format_name}", encoding="utf-8"
        )
        return ((executable, "render", format_name), subprocess.CompletedProcess([], 0))

    monkeypatch.setattr("skrisk.reporting._run_quarto_render", fake_render)
    messages: list[str] = []
    output_dir = tmp_path / "progress-report"
    artifacts = render_report_bundle(
        bundle,
        output_dir,
        formats=("html", "docx"),
        progress=messages.append,
    )
    assert artifacts.rendered["html"].read_text(encoding="utf-8") == "rendered html"
    assert artifacts.rendered["docx"].read_text(encoding="utf-8") == "rendered docx"
    assert messages[0] == "Checking Quarto and report settings"
    assert "Rendering HTML with Quarto" in messages
    assert "Rendering DOCX with Quarto" in messages
    assert messages[-1] == "Report export completed"


def test_run_report_service_input_validation(tmp_path):
    from skrisk.services import run_report

    with pytest.raises(InvalidParameterError, match="model_path or bundle_path"):
        run_report(output_dir=tmp_path / "out")
    with pytest.raises(InvalidParameterError, match="not both"):
        run_report(
            tmp_path / "model.yaml",
            output_dir=tmp_path / "out",
            bundle_path=tmp_path / "report.json",
        )
    with pytest.raises(InvalidParameterError, match="bundle_path"):
        run_report(
            output_dir=tmp_path / "out",
            bundle_path=tmp_path / "report.json",
            seed=1,
        )


def test_report_layout_audience_outputs_stoplight_and_branding():
    model = _model()
    result = model.run()
    consulting = build_report_bundle(
        model,
        result,
        include_sensitivity=False,
        include_figures=False,
    )
    assert consulting.data["layout"]["audience"] == "consulting"
    assert consulting.data["layout"]["preset"] == "consulting"
    assert consulting.data["layout"]["sections"] == list(REPORT_SECTION_IDS)
    assert consulting.data["layout"]["outputs"] == ["profit"]
    assert consulting.data["branding"]["name"] == "Qu4nt"
    assert consulting.data["branding"]["contact"]["organization"] == "Qu4nt"
    assert consulting.data["tables"]["convergence"][0]["node"] == "profit"
    assert consulting.data["tables"]["stoplight"] == []

    technical = build_report_bundle(
        model,
        result,
        audience="technical",
        include_sensitivity=False,
        include_figures=False,
    )
    assert technical.data["layout"]["audience"] == "technical"
    assert technical.data["layout"]["preset"] == "technical"
    assert technical.data["layout"]["sections"] == list(
        REPORT_AUDIENCE_PRESETS["technical"]
    )
    assert "executive_summary" not in technical.data["layout"]["sections"]

    custom = build_report_bundle(
        model,
        result,
        sections=["cover", "summary", "risk-metrics"],
        include_sensitivity=False,
        include_figures=False,
    )
    assert custom.data["layout"]["sections"] == [
        "cover",
        "summary",
        "risk_metrics",
    ]
    assert custom.data["layout"]["preset"] is None
    all_sections = build_report_bundle(
        model,
        result,
        sections="all",
        include_sensitivity=False,
        include_figures=False,
    )
    assert all_sections.data["layout"]["sections"] == list(REPORT_SECTION_IDS)

    with pytest.raises(InvalidParameterError, match="Unknown report audience"):
        build_report_bundle(
            model,
            result,
            audience="bogus",
            include_sensitivity=False,
            include_figures=False,
        )
    with pytest.raises(InvalidParameterError, match="Unknown report section"):
        build_report_bundle(
            model,
            result,
            sections="bogus",
            include_sensitivity=False,
            include_figures=False,
        )
    with pytest.raises(InvalidParameterError, match="At least one report section"):
        build_report_bundle(
            model,
            result,
            sections=[],
            include_sensitivity=False,
            include_figures=False,
        )

    stoplight = build_report_bundle(
        model,
        result,
        stoplight_thresholds=(0.0, 1000.0),
        include_sensitivity=False,
        include_figures=False,
    )
    labels = stoplight.data["tables"]["stoplight"]
    assert len(labels) == 3
    assert [item["band"] for item in labels] == ["Green", "Yellow", "Red"]
    assert sum(item["probability"] for item in labels) == pytest.approx(1.0)
    assert stoplight.data["analysis"]["stoplight"]["thresholds"] == [0.0, 1000.0]

    branded_model = _model()
    branded_model.report_settings = {
        "branding": {
            "contact": {"email": "reports@example.com", "phone": "+1 555 0100"},
            "footer": "Confidential — Qu4nt",
            "colors": {"primary": "#123456"},
            "classification": "Confidential",
        }
    }
    branded_result = branded_model.run()
    branded = build_report_bundle(
        branded_model,
        branded_result,
        branding={
            "logo": "assets/company-logo.png",
            "logo_alt": "Qu4nt Advisory",
            "typography": {"base": {"size": "12pt"}},
        },
        include_sensitivity=False,
        include_figures=False,
    )
    branding = branded.data["branding"]
    assert branding["name"] == "Qu4nt"
    assert branding["logo"] == "assets/company-logo.png"
    assert branding["logo_alt"] == "Qu4nt Advisory"
    assert branding["contact"]["email"] == "reports@example.com"
    assert branding["contact"]["phone"] == "+1 555 0100"
    assert branding["footer"] == "Confidential — Qu4nt"
    assert branding["classification"] == "Confidential"
    assert branding["colors"]["primary"] == "#123456"
    assert branding["typography"] == {"base": {"size": "12pt"}}
    assert ReportBundle.from_json(branded.to_json()).data["branding"] == branding

    multi = Model(seed=3, nsim=20)
    multi.add_distribution("x", Normal(mu=0.0, sigma=1.0))
    multi.add_output_formula("a", "x")
    multi.add_output_formula("b", "x * 2")
    multi_result = multi.run()
    selected = build_report_bundle(
        multi,
        multi_result,
        outputs=["b"],
        include_sensitivity=False,
        include_figures=False,
    )
    assert selected.data["layout"]["outputs"] == ["b"]
    assert [row["node"] for row in selected.data["tables"]["summary"]] == ["b"]
    assert [row["node"] for row in selected.data["tables"]["risk_metrics"]] == ["b"]
    assert [row["node"] for row in selected.data["tables"]["convergence"]] == ["b"]
    with pytest.raises(InvalidParameterError, match="Unknown report output"):
        build_report_bundle(
            multi,
            multi_result,
            outputs=["missing"],
            include_sensitivity=False,
            include_figures=False,
        )
