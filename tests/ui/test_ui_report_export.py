import asyncio
import os
import time
import uuid
from pathlib import Path

import pytest

pytest.importorskip("nicegui")

from nicegui.testing import User  # noqa: E402
from skrisk import load_model  # noqa: E402
from skrisk.reporting import ReportArtifacts  # noqa: E402
from skrisk.services import ApplicationService  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")

_MODEL_YAML = """format_version: 1
metadata:
  title: Report Export Model
  description: Small model used by report export UI tests.
seed: 42
nsim: 30
inputs:
  price:
    value: 10
distributions:
  demand:
    type: normal
    parameters:
      mu: 100
      sigma: 10
outputs:
  profit:
    expression: price * demand
    description: Profit
"""


def _workspace() -> Path:
    return Path(os.environ["SKRISK_UI_WORKSPACE"])


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _element(user: User, marker: str):
    elements = user.find(marker).elements
    assert elements, f"marker {marker!r} not found"
    return next(iter(elements))


def _set_value(user: User, marker: str, value) -> None:
    with user:
        _element(user, marker).value = value


async def _open_saved_run(user: User, workspace: Path) -> str:
    model_rel = f"models/{_unique('report-model')}.yaml"
    model_path = workspace / model_rel
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_text(_MODEL_YAML, encoding="utf-8")
    run_rel = f"runs/{_unique('report-source')}"
    ApplicationService(workspace).run_model(
        model_rel,
        output_dir=run_rel,
        seed=42,
        nsim=30,
    )
    await user.open("/results")
    user.find("open-run-dir").clear().type(run_rel)
    user.find("open-run").click()
    await user.should_see(f"Opened saved run: {run_rel}", retries=50)
    await user.should_see(
        "Summary statistics with uncertainty diagnostics", retries=100
    )
    return run_rel


async def test_report_export_dialog_renders_formats_and_links(user: User, monkeypatch):
    workspace = _workspace()
    await _open_saved_run(user, workspace)
    export_rel = f"exports/{_unique('report-dialog')}"
    calls = []

    def fake_render_report(self, source, *, output_dir, **kwargs):
        target = self.resolve_path(output_dir)
        target.mkdir(parents=True, exist_ok=True)
        progress = kwargs.get("progress")
        if progress is not None:
            progress("Preparing report template")
        formats = list(kwargs.get("formats") or [])
        rendered = {}
        for format_name, extension in (
            ("html", ".html"),
            ("pdf", ".pdf"),
            ("docx", ".docx"),
        ):
            if format_name not in formats:
                continue
            path = target / f"report{extension}"
            if format_name == "pdf":
                path.write_bytes(b"%PDF-1.4 fake report")
            else:
                path.write_text(f"<html>{format_name}</html>", encoding="utf-8")
            rendered[format_name] = path
            if progress is not None:
                progress(f"Rendering {format_name.upper()} with Quarto")
                time.sleep(0.12)
        (target / "report.json").write_text("{}", encoding="utf-8")
        calls.append((source, target, dict(kwargs)))
        if progress is not None:
            progress("Report export completed")
        return ReportArtifacts(
            output_dir=target,
            report_json=target / "report.json",
            manifest_path=target / "manifest.json",
            bibliography_path=target / "references.bib",
            rendered=rendered,
        )

    monkeypatch.setattr(ApplicationService, "render_report", fake_render_report)

    user.find("export-report").click()
    await user.should_see("Export Quarto report")
    for marker in (
        "report-export-dialog",
        "report-output-dir",
        "report-template",
        "report-audience",
        "report-branding",
        "report-brand-file",
        "report-quarto-path",
        "report-format-html",
        "report-format-pdf",
        "report-format-docx",
        "report-progress-bar",
        "report-progress-status",
        "report-render",
    ):
        assert user.find(marker).elements, marker
    progress_props = _element(user, "report-progress-status").props
    assert progress_props.get("id") == "report-progress-status"
    assert progress_props.get("aria-live") == "polite"
    template_options = _element(user, "report-template").props.get("options") or []
    assert {item["label"] for item in template_options} == {
        "Consulting report",
        "Academic manuscript",
    }
    branding_options = _element(user, "report-branding").props.get("options") or []
    assert {item["label"] for item in branding_options} == {
        "Model metadata and report settings",
        "Consulting (red and slate)",
        "Corporate (blue and teal)",
        "Academic (slate and violet)",
    }

    user.find("report-output-dir").clear().type(export_rel)
    _set_value(user, "report-template", "academic")
    _set_value(user, "report-branding", "corporate")
    user.find("report-format-pdf").click()
    user.find("report-format-docx").click()
    user.find("report-render").click()
    saw_rendering = False
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        status = str(_element(user, "report-progress-status").text or "")
        if "Rendering" in status:
            saw_rendering = True
            break
        await asyncio.sleep(0.03)
    assert saw_rendering
    await user.should_see("Report ready", retries=100)

    export_dir = workspace / export_rel
    for extension in (".html", ".pdf", ".docx"):
        assert (export_dir / f"report{extension}").is_file()
    for marker in ("report-file-html", "report-file-pdf", "report-file-docx"):
        assert user.find(marker).elements, marker
    assert user.find("report-output-summary").elements
    assert any("Report exported" in message for message in user.notify.messages)
    assert len(calls) == 1
    _, target, kwargs = calls[0]
    assert target == export_dir.resolve()
    assert kwargs["formats"] == ["html", "pdf", "docx"]
    assert kwargs["template"] == "academic"
    assert kwargs["audience"] == "academic"
    assert kwargs["branding_preset"] == "corporate"
    assert callable(kwargs["progress"])


async def test_report_export_missing_quarto_shows_clear_error(user: User):
    workspace = _workspace()
    await _open_saved_run(user, workspace)
    export_rel = f"exports/{_unique('missing-quarto')}"
    user.find("export-report").click()
    await user.should_see("Export Quarto report")
    user.find("report-output-dir").clear().type(export_rel)
    user.find("report-quarto-path").clear().type("missing-quarto-cli")
    user.find("report-render").click()
    await user.should_see("Report export failed", retries=100)
    assert any("quarto" in message.lower() for message in user.notify.messages)
    assert user.find("report-error-message").elements
    assert not (workspace / export_rel).exists()
    assert "Error:" in _element(user, "report-progress-status").text


async def test_template_gallery_opens_project_and_runs_without_edits(user: User):
    workspace = _workspace()
    await user.open("/model")
    for expected in (
        "Reference templates",
        "Miller Contract Bidding Model",
        "Camera Warranty Cost Model",
        "Riverbend Coffee: second cart and festival contract",
        "Starter model",
        "Open project",
        "Use template",
    ):
        await user.should_see(expected)
    assert user.find("template-gallery").elements
    assert user.find("template-card-miller").elements
    assert user.find("template-card-camera_warranty").elements
    assert user.find("template-card-riverbend_coffee").elements
    assert user.find("template-project-miller").elements
    assert user.find("template-miller").elements

    index = 0
    project_rel = "projects/miller.yaml"
    while (workspace / project_rel).exists():
        index += 1
        project_rel = f"projects/miller-{index + 1}.yaml"
    user.find("template-project-miller").click()
    await user.should_see(f"Opened template project {project_rel}", retries=50)
    assert (workspace / project_rel).is_file()

    user.find("nav-run").click()
    await user.should_see("Run simulation")
    assert _element(user, "run-model-path").value == project_rel
    user.find("run-simulation").click()
    await user.should_see("Result checksum", retries=120)
    assert any("Simulation completed" in message for message in user.notify.messages)
    assert (workspace / "runs" / "ui-run" / "manifest.json").is_file()


async def test_riverbend_template_project_matches_python_hash_and_result(user: User):
    workspace = _workspace()
    repo_root = Path(__file__).resolve().parents[2]
    reference_model = load_model(
        repo_root / "examples" / "models" / "riverbend_coffee.yaml"
    )
    expected_hash = "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7"
    assert reference_model.model_hash == expected_hash
    expected_checksum = reference_model.run(
        seed=42,
        nsim=128,
        sampling="latin_hypercube",
    ).result_checksum

    await user.open("/model")
    await user.should_see("Riverbend Coffee: second cart and festival contract")
    assert user.find("template-card-riverbend_coffee").elements
    index = 0
    project_rel = "projects/riverbend_coffee.yaml"
    while (workspace / project_rel).exists():
        index += 1
        project_rel = f"projects/riverbend_coffee-{index + 1}.yaml"
    user.find("template-project-riverbend_coffee").click()
    await user.should_see(f"Opened template project {project_rel}", retries=50)
    await user.should_see("Valid model")
    await user.should_see(f"Model hash: {expected_hash}")
    await user.should_see("31 nodes")

    user.find("nav-run").click()
    await user.should_see("Run simulation")
    assert _element(user, "run-model-path").value == project_rel
    assert int(_element(user, "run-seed").value) == 42
    run_rel = f"runs/{_unique('riverbend-ui-run')}"
    user.find("run-output-dir").clear().type(run_rel)
    user.find("run-nsim").clear().type("128")
    user.find("run-chunk-size").clear().type("64")
    _set_value(user, "run-sampler", "latin_hypercube")
    user.find("run-simulation").click()
    await user.should_see("Result checksum", retries=120)
    await user.should_see(expected_checksum, retries=40)
    assert any(expected_checksum in message for message in user.notify.messages)
