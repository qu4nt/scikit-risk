"""NiceGUI user tests for the chapter 15 Riverbend Workbench walkthrough."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import uuid
from pathlib import Path

import pytest
from skrisk import load_model, verify_reproducibility_package

if importlib.util.find_spec("nicegui") is None:
    if os.environ.get("SKRISK_REQUIRE_UI") == "1":
        pytest.exit(
            "SKRISK_REQUIRE_UI=1 but NiceGUI is not installed; "
            "run `uv sync --locked --extra ui`.",
            returncode=1,
        )
    pytest.skip(
        "NiceGUI extra is not installed; run `uv sync --locked --extra ui`. "
        "Set SKRISK_REQUIRE_UI=1 to require it.",
        allow_module_level=True,
    )

from nicegui.elements.upload_files import SmallFileUpload  # noqa: E402
from nicegui.testing import User  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")

REPO_ROOT = Path(__file__).resolve().parents[2]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
FINAL_MODEL = REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"
BRAND_FILE = TUTORIAL_ROOT / "branding" / "riverbend-brand.yml"
DEMAND_FIXTURE = TUTORIAL_ROOT / "data" / "riverbend_demand_train_2024.csv"
MODEL_HASH = "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7"


def _workspace() -> Path:
    return Path(os.environ["SKRISK_UI_WORKSPACE"])


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _element(user: User, marker: str):
    elements = user.find(marker).elements
    assert elements, f"marker {marker!r} not found"
    return next(iter(elements))


def _value(user: User, marker: str):
    with user:
        return _element(user, marker).value


def _set_value(user: User, marker: str, value) -> None:
    with user:
        _element(user, marker).value = value


def _table_rows(user: User, marker: str) -> list[dict]:
    return list(_element(user, marker).props.get("rows") or [])


def _copy_final_workspace_assets(workspace: Path) -> None:
    model_target = workspace / "examples" / "models" / "riverbend_coffee.yaml"
    model_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FINAL_MODEL, model_target)
    brand_target = (
        workspace
        / "examples"
        / "tutorials"
        / "coffee_cart"
        / "branding"
        / "riverbend-brand.yml"
    )
    brand_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BRAND_FILE, brand_target)


async def _open_riverbend_template_project(user: User, workspace: Path) -> str:
    _copy_final_workspace_assets(workspace)
    await user.open("/model")
    for expected in (
        "Model workspace",
        "Workspace files",
        "Reference templates",
        "Riverbend Coffee: second cart and festival contract",
        "Starter model",
    ):
        await user.should_see(expected)
    index = 0
    project_rel = "projects/riverbend_coffee.yaml"
    while (workspace / project_rel).exists():
        index += 1
        project_rel = f"projects/riverbend_coffee-{index + 1}.yaml"
    user.find("template-project-riverbend_coffee").click()
    await user.should_see(f"Opened template project {project_rel}", retries=50)
    await user.should_see("Valid model")
    await user.should_see(f"Model hash: {MODEL_HASH}")
    await user.should_see("31 nodes")
    await user.should_see(
        "Outputs: lost_sales_cups, spoilage_cups, is_profitable, monthly_profit, total_profit"
    )
    return project_rel


async def test_riverbend_tutorial_workbench_workflow(user: User):
    workspace = _workspace()
    project_rel = await _open_riverbend_template_project(user, workspace)
    original_bytes = (workspace / project_rel).read_bytes()

    # Metadata, model settings and declared scenario editor inspect the final model.
    assert _value(user, "metadata-title") == (
        "Riverbend Coffee: second cart and festival contract"
    )
    assert _value(user, "metadata-organization") == "scikit-risk tutorials"
    assert "total_profit=USD" in _value(user, "metadata-units")
    assert _value(user, "model-seed") == "42"
    assert _value(user, "model-nsim") == "4096"
    assert _value(user, "model-sampler") == "latin_hypercube"
    scenario_rows = [
        str(_element(user, f"scenario-summary-{index}").text or "")
        for index in range(5)
    ]
    assert {row.split(" · ", 1)[0] for row in scenario_rows} == {
        "base",
        "second_cart",
        "festival_low_quote",
        "festival_premium_quote",
        "rainy_season",
    }
    user.find("scenario-select-2").click()
    await user.should_see("Editing scenario: festival_low_quote")
    assert _value(user, "scenario-name") == "festival_low_quote"
    assert "3800" in _value(user, "scenario-inputs")

    # DAG preview and node editor: formula variable picker + validation + undo.
    graph = _element(user, "dag-graph").props["graph"]
    assert len(graph["nodes"]) == 31
    assert len(graph["edges"]) == 35
    assert graph["error_count"] == 0
    user.find("node-select-total_profit").click()
    await user.should_see("Editing node: total_profit")
    assert _value(user, "node-expression") == (
        "cart_operating_profit + festival_profit"
    )
    user.find("node-expression").clear()
    user.find("insert-variable-open_days").click()
    assert _value(user, "node-expression") == "open_days"
    await user.should_see("Formula valid")
    user.find("node-expression").clear().type(
        "cart_operating_profit + festival_profit + missing_node"
    )
    await user.should_see("Formula error [unknown_variable]")
    user.find("discard-changes").click()
    await user.should_see("Changes discarded")
    await user.should_see("Valid model")
    assert (workspace / project_rel).read_bytes() == original_bytes

    # Distribution picker / live preview / truncation.
    user.find("node-select-daily_demand_base").click()
    await user.should_see("Editing node: daily_demand_base")
    assert _value(user, "node-distribution-type") == "normal"
    assert _value(user, "node-param-mu") == "58.389156731192166"
    assert _value(user, "node-param-sigma") == "9.753544706881303"
    assert _value(user, "node-truncation-lower") == "25.0"
    assert _value(user, "node-truncation-upper") == "95.0"
    await user.should_see("Valid normal distribution")
    await user.should_see("truncated")
    assert user.find("distribution-preview").elements

    # Fitting wizard on the Riverbend training fixture (in-memory upload).
    await user.should_see("Fitting wizard")
    upload = _element(user, "fit-upload")
    with user:
        await upload.handle_uploads(
            [
                SmallFileUpload(
                    name="riverbend_demand_train_2024.csv",
                    content_type="text/csv",
                    _data=DEMAND_FIXTURE.read_bytes(),
                )
            ]
        )
    await user.should_see("Uploaded riverbend_demand_train_2024.csv", retries=60)
    await user.should_see("313 rows")
    assert not (workspace / "riverbend_demand_train_2024.csv").exists()
    _set_value(
        user,
        "fit-candidates",
        ["normal", "lognormal", "gamma", "weibull", "exponential"],
    )
    user.find("fit-column").clear().type("normalized_cups")
    user.find("fit-seed").clear().type("42")
    user.find("fit-nmc").clear().type("0")
    user.find("fit-run").click()
    await user.should_see("Best fit: normal", retries=120)
    await user.should_see("Fitted 5 candidate(s)", retries=40)
    fit_rows = _table_rows(user, "fit-results-table")
    assert fit_rows[0]["distribution"] == "normal"
    assert fit_rows[0]["aic"] == pytest.approx(2318.052, abs=0.01)
    user.find("fit-use-normal").click()
    await user.should_see("Created fitted normal distribution node 'fitted_normal'")
    await user.should_see("node-select-fitted_normal")
    user.find("discard-changes").click()
    await user.should_see("Changes discarded")
    await user.should_see("Valid model")

    # Correlation group, validation warning and heatmap.
    await user.should_see(
        "correlation[0]: daily_demand_base, rainy_days, spoilage_rate"
    )
    await user.should_see("Valid correlation matrix · min eigenvalue")
    await user.should_see("Iman-Conover")
    assert user.find("correlation-heatmap").elements

    # Path confinement error for traversal.
    user.find("model-path").clear().type("../outside.yaml")
    user.find("open-model").click()
    await user.should_see("'..' traversal components are not allowed", retries=40)
    assert any("Unsafe path" in message for message in user.notify.messages)
    assert not (workspace.parent / "outside.yaml").exists()

    # Run with workers/chunking; compare checksum with Python on same platform.
    user.find("nav-run").click()
    await user.should_see("Run simulation")
    assert _value(user, "run-model-path") == project_rel
    assert int(float(_value(user, "run-seed"))) == 42
    assert int(float(_value(user, "run-nsim"))) == 4096
    assert _value(user, "run-sampler") == "latin_hypercube"
    run_rel = f"runs/{_unique('riverbend-tutorial-run')}"
    user.find("run-output-dir").clear().type(run_rel)
    user.find("run-nsim").clear().type("128")
    user.find("run-chunk-size").clear().type("32")
    user.find("run-workers").clear().type("2")
    user.find("run-simulation").click()
    await user.should_see("Result checksum", retries=120)
    model = load_model(workspace / project_rel)
    assert model.model_hash == MODEL_HASH
    expected_checksum = model.run(
        seed=42,
        nsim=128,
        sampling="latin_hypercube",
        chunk_size=32,
        workers=2,
    ).result_checksum
    await user.should_see(expected_checksum, retries=60)
    manifest = json.loads(
        (workspace / run_rel / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["model_hash"] == MODEL_HASH
    assert manifest["seed"] == 42
    assert manifest["nsim"] == 128
    assert manifest["sampling_method"] == "latin_hypercube"
    assert manifest["chunking"]["workers"] == 2
    assert manifest["chunking"]["effective_workers"] == 2
    assert manifest["result_checksum"] == expected_checksum
    for filename in (
        "manifest.json",
        "results.json",
        "summary.csv",
        "samples.csv",
        "all_samples.csv",
    ):
        assert (workspace / run_rel / filename).is_file(), filename

    # Results dashboard: controls, charts/tables, downloads, export, scenarios.
    user.find("open-results-dashboard").click()
    await user.should_see("Results dashboard", retries=30)
    await user.should_see(
        "Summary statistics with uncertainty diagnostics", retries=120
    )
    await user.should_see("Risk metrics and stoplight")
    await user.should_see("Sensitivity drivers and tornado")
    for marker in (
        "summary-table",
        "convergence-chart",
        "distribution-chart",
        "risk-table",
        "stoplight-table",
        "sensitivity-table",
        "tornado-table",
        "tornado-chart",
    ):
        assert user.find(marker).elements
    _set_value(user, "dashboard-output", "total_profit")
    _set_value(user, "dashboard-chart-kind", "exceedance")
    user.find("dashboard-threshold").clear().type("2000")
    await user.should_see("exceedance chart for total_profit", retries=150)
    user.find("dashboard-stoplight-thresholds").clear().type("0, 2000")
    await user.should_see("Stoplight thresholds: 0, 2000", retries=150)
    stoplight_rows = _table_rows(user, "stoplight-table")
    total_profit_bands = {
        row["band"]: float(row["probability"])
        for row in stoplight_rows
        if row["node"] == "total_profit"
    }
    assert set(total_profit_bands) == {"Green", "Yellow", "Red"}
    assert sum(total_profit_bands.values()) == pytest.approx(1.0, abs=1e-9)
    assert {row["node"] for row in _table_rows(user, "summary-table")} >= {
        "total_profit"
    }

    user.find("download-summary-csv").click()
    summary_download = await user.download.next()
    assert "total_profit" in summary_download.content.decode("utf-8")
    user.find("download-chart-png").click()
    chart_download = await user.download.next()
    assert chart_download.content.startswith(b"\x89PNG\r\n\x1a\n")

    dashboard_export_rel = f"exports/{_unique('riverbend-dashboard')}"
    user.find("dashboard-export-dir").clear().type(dashboard_export_rel)
    user.find("export-dashboard").click()
    await user.should_see("Exported 6 dashboard files", retries=120)
    exported_files = {
        path.name for path in (workspace / dashboard_export_rel).iterdir()
    }
    assert {
        "dashboard-summary.csv",
        "dashboard-risk-metrics.csv",
        "dashboard-stoplight.csv",
        "dashboard-sensitivity.csv",
        "dashboard-tornado.csv",
        "dashboard-exceedance-total_profit.png",
    } <= exported_files

    user.find("run-scenario-comparison").click()
    await user.should_see("Compared 5 scenario(s).", retries=150)
    scenario_rows = _table_rows(user, "scenario-table")
    assert {row["scenario"] for row in scenario_rows} == {
        "base",
        "second_cart",
        "festival_low_quote",
        "festival_premium_quote",
        "rainy_season",
    }
    assert {row["node"] for row in scenario_rows} == {
        "lost_sales_cups",
        "spoilage_cups",
        "is_profitable",
        "monthly_profit",
        "total_profit",
    }
    assert user.find("scenario-chart").elements

    # Report dialog: controls, branding file, missing-Quarto error, no partial write.
    user.find("export-report").click()
    await user.should_see("Export Quarto report")
    await user.should_see("Source model:")
    await user.should_see("nsim 128")
    report_rel = f"exports/{_unique('riverbend-report')}"
    user.find("report-output-dir").clear().type(report_rel)
    user.find("report-brand-file").clear().type(
        "examples/tutorials/coffee_cart/branding/riverbend-brand.yml"
    )
    user.find("report-format-pdf").click()
    user.find("report-format-docx").click()
    user.find("report-quarto-path").clear().type("missing-quarto-cli")
    user.find("report-render").click()
    await user.should_see("Report export failed", retries=120)
    assert any("quarto" in message.lower() for message in user.notify.messages)
    assert not (workspace / report_rel).exists()
    user.find("report-close").click()

    # Export page: reproducibility package + workspace path confinement.
    user.find("nav-export").click()
    await user.should_see("Export reproducibility package")
    user.find("export-model-path").clear().type("examples/models/riverbend_coffee.yaml")
    archive_rel = f"exports/{_unique('riverbend-package')}.zip"
    user.find("export-archive-path").clear().type(archive_rel)
    user.find("export-package").click()
    await user.should_see(f"Exported {Path(archive_rel).name}", retries=120)
    archive = workspace / archive_rel
    assert archive.is_file()
    verification = verify_reproducibility_package(archive)
    assert verification["valid"] is True
    assert verification["errors"] == []
    import zipfile

    with zipfile.ZipFile(archive) as package:
        manifest_payload = json.loads(
            package.read("package-manifest.json").decode("utf-8")
        )
    assert manifest_payload["model"]["hash"] == MODEL_HASH
    assert manifest_payload["run"]["seed"] == 42
    assert manifest_payload["run"]["nsim"] == 4096

    user.find("export-model-path").clear().type("../outside.yaml")
    user.find("export-archive-path").clear().type("../outside.zip")
    user.find("export-package").click()
    await user.should_see("Unsafe path", retries=40)
    assert not (workspace.parent / "outside.zip").exists()

    # Saved-run reopen and Home summary.
    user.find("nav-results").click()
    await user.should_see("Results dashboard", retries=30)
    before_manifest = (workspace / run_rel / "manifest.json").stat().st_mtime_ns
    user.find("open-run-dir").clear().type(run_rel)
    user.find("open-run").click()
    await user.should_see(f"Opened saved run: {run_rel}", retries=60)
    await user.should_see(
        "Summary statistics with uncertainty diagnostics", retries=120
    )
    assert (workspace / run_rel / "manifest.json").stat().st_mtime_ns == before_manifest
    assert {row["node"] for row in _table_rows(user, "summary-table")} >= {
        "total_profit"
    }

    user.find("nav-home").click()
    await user.should_see("Monte Carlo workbench", retries=30)
    await user.should_see("Riverbend Coffee: second cart and festival contract")
    await user.should_see(expected_checksum)


async def test_tutorial_chapter_shell_accessibility_and_security_affordances(
    user: User,
):
    workspace = _workspace()
    _copy_final_workspace_assets(workspace)
    await user.open("/")
    for expected in (
        "Monte Carlo workbench",
        "Workspace",
        "Current model",
        "Latest run",
        "No model opened",
        "No run yet",
        "Workflow",
        "Open model",
        "Open run",
        "Open results",
        "Open export",
        "Local-first workbench",
        "server binds to 127.0.0.1 by default",
    ):
        await user.should_see(expected)
    # Accessibility shell markers and labels are present.
    assert user.find("skip-to-content").elements
    assert user.find("brand-logo").elements
    for expected in ("Home", "Model", "Run", "Results", "Export"):
        assert user.find(f"nav-{expected.lower()}").elements

    # Workspace confinement rejects traversal on model and export paths.
    await user.open("/model")
    user.find("model-path").clear().type("../escape.yaml")
    user.find("open-model").click()
    await user.should_see("Unsafe path", retries=40)
    assert not (workspace.parent / "escape.yaml").exists()

    await user.open("/export")
    user.find("export-model-path").clear().type("../escape.yaml")
    user.find("export-archive-path").clear().type("../escape.zip")
    user.find("export-package").click()
    await user.should_see("Unsafe path", retries=40)
    assert not (workspace.parent / "escape.zip").exists()

    # An invalid model is blocked on Run with validation feedback.
    invalid_path = workspace / "invalid-tutorial-model.yaml"
    invalid_path.write_text(
        "format_version: 1\n"
        "distributions:\n"
        "  cost:\n"
        "    type: normal\n"
        "    parameters:\n"
        "      mu: 0\n"
        "      sigma: -1\n"
        "outputs:\n"
        "  profit:\n"
        "    expression: cost * 2\n",
        encoding="utf-8",
    )
    await user.open("/run")
    user.find("run-model-path").clear().type("invalid-tutorial-model.yaml")
    user.find("run-output-dir").clear().type("runs/should-not-exist")
    user.find("run-nsim").clear().type("10")
    user.find("run-simulation").click()
    await user.should_see("Cannot run an invalid model", retries=40)
    await user.should_see("Invalid model")
    assert not (workspace / "runs/should-not-exist").exists()
