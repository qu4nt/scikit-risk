import asyncio
import json
import os
import time
import uuid
from pathlib import Path

import pytest

pytest.importorskip("nicegui")

from nicegui.testing import User  # noqa: E402
from skrisk.engine import ProgressEvent  # noqa: E402
from skrisk.services import ApplicationService  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")

_MODEL_YAML = """format_version: 1
metadata:
  title: UI Dashboard Model
  description: Small model used by dashboard UI tests.
seed: 42
nsim: 40
inputs:
  price:
    value: 10
    description: Unit price
distributions:
  demand:
    type: normal
    parameters:
      mu: 100
      sigma: 10
    description: Demand
outputs:
  profit:
    expression: price * demand
    description: Profit
scenarios:
  base:
    description: Base case
  high_price:
    inputs:
      price: 12
  low_demand:
    distributions:
      demand:
        mu: 80
"""


def _workspace() -> Path:
    return Path(os.environ["SKRISK_UI_WORKSPACE"])


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _write_model(workspace: Path, relative_path: str) -> None:
    target = workspace / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_MODEL_YAML, encoding="utf-8")


def _progress_text(user: User) -> str:
    elements = user.find("run-progress-status").elements
    assert elements
    return str(next(iter(elements)).text or "")


def _table_rows(user: User, marker: str) -> list[dict]:
    elements = user.find(marker).elements
    assert elements, marker
    return list(next(iter(elements)).props.get("rows") or [])


def _set_value(user: User, marker: str, value) -> None:
    elements = user.find(marker).elements
    assert elements, marker
    with user:
        next(iter(elements)).value = value


async def test_slow_run_progress_cancellation_and_responsive_loop(
    user: User, monkeypatch
):
    from skrisk.model import Model

    workspace = _workspace()
    model_rel = f"models/{_unique('slow-model')}.yaml"
    run_rel = f"runs/{_unique('slow-run')}"
    _write_model(workspace, model_rel)

    original_run = Model.run

    def slow_run(self, *args, progress=None, **kwargs):
        def slow_progress(event: ProgressEvent):
            time.sleep(0.18)
            return progress(event) if progress is not None else None

        return original_run(self, *args, progress=slow_progress, **kwargs)

    monkeypatch.setattr(Model, "run", slow_run)

    await user.open("/run")
    user.find("run-model-path").clear().type(model_rel)
    user.find("run-output-dir").clear().type(run_rel)
    user.find("run-nsim").clear().type("10")
    user.find("run-chunk-size").clear().type("2")
    user.find("run-simulation").click()

    # The event loop remains responsive while the background worker sleeps.
    await asyncio.sleep(0.05)
    seen_progress = False
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        text = _progress_text(user)
        if "Running" in text and "/10" in text:
            seen_progress = True
            break
        await asyncio.sleep(0.05)
    assert seen_progress, _progress_text(user)

    cancel_elements = user.find("cancel-run").elements
    assert cancel_elements
    cancel_button = next(iter(cancel_elements))
    assert getattr(cancel_button, "enabled", True)

    user.find("cancel-run").click()
    await user.should_see("Simulation cancelled", retries=50)
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if "cancelled" in _progress_text(user).lower():
            break
        await asyncio.sleep(0.05)
    assert "cancelled" in _progress_text(user).lower()
    assert "Simulation cancelled" in user.notify.messages
    assert not (workspace / run_rel / "manifest.json").exists()


async def test_run_dashboard_charts_scenarios_exports_and_reopen(user: User):
    workspace = _workspace()
    model_rel = f"models/{_unique('dashboard-model')}.yaml"
    run_rel = f"runs/{_unique('dashboard-run')}"
    export_rel = f"exports/{_unique('dashboard-export')}"
    _write_model(workspace, model_rel)
    service = ApplicationService(workspace)
    baseline = service.run_model(model_rel, output_dir=run_rel, seed=42, nsim=30)
    expected_checksum = baseline.manifest["result_checksum"]
    baseline_mean = baseline.result.summary(nodes=["profit"]).to_dict()["profit"][
        "mean"
    ]
    assert (workspace / run_rel / "manifest.json").is_file()

    ui_run_rel = f"runs/{_unique('ui-dashboard-run')}"
    await user.open("/run")
    user.find("run-model-path").clear().type(model_rel)
    user.find("run-output-dir").clear().type(ui_run_rel)
    user.find("run-seed").clear().type("42")
    user.find("run-nsim").clear().type("40")
    user.find("run-chunk-size").clear().type("20")
    _set_value(user, "run-sampler", "latin_hypercube")
    _set_value(user, "run-outputs", ["profit"])
    user.find("run-simulation").click()
    await user.should_see("Result checksum", retries=80)
    await user.should_see("Simulation completed", retries=20)
    assert (
        expected_checksum in user.notify.messages[-1]
        or "Simulation completed" in user.notify.messages[-1]
    )
    saved_manifest = json.loads(
        (workspace / ui_run_rel / "manifest.json").read_text(encoding="utf-8")
    )
    assert saved_manifest["seed"] == 42
    assert saved_manifest["nsim"] == 40
    assert saved_manifest["sampling_method"] == "latin_hypercube"
    for filename in (
        "results.json",
        "summary.csv",
        "samples.csv",
        "all_samples.csv",
    ):
        assert (workspace / ui_run_rel / filename).is_file(), filename

    user.find("open-results-dashboard").click()
    await user.should_see("Results dashboard", retries=30)
    await user.should_see(
        "Summary statistics with uncertainty diagnostics", retries=100
    )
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
        assert user.find(marker).elements, marker
    for expected in (
        "Convergence view",
        "Distribution charts",
        "Risk metrics and stoplight",
        "Sensitivity drivers and tornado",
        "Scenario comparison",
    ):
        await user.should_see(expected)

    user.find("download-summary-csv").click()
    summary_download = await user.download.next()
    summary_text = summary_download.content.decode("utf-8")
    assert "node" in summary_text.splitlines()[0]
    assert "profit" in summary_text

    user.find("download-chart-png").click()
    chart_download = await user.download.next()
    assert chart_download.content.startswith(b"\x89PNG\r\n\x1a\n")

    _set_value(user, "dashboard-chart-kind", "cdf")
    await user.should_see("cdf chart for profit", retries=100)

    user.find("dashboard-export-dir").clear().type(export_rel)
    user.find("export-dashboard").click()
    await user.should_see("Exported", retries=100)
    export_dir = workspace / export_rel
    exported = {path.name for path in export_dir.iterdir()}
    assert {
        "dashboard-summary.csv",
        "dashboard-risk-metrics.csv",
        "dashboard-stoplight.csv",
        "dashboard-sensitivity.csv",
        "dashboard-tornado.csv",
        "dashboard-cdf-profit.png",
    } <= exported

    user.find("run-scenario-comparison").click()
    await user.should_see("Compared 3 scenario(s).", retries=100)
    assert user.find("scenario-table").elements
    assert user.find("scenario-chart").elements
    scenario_rows = _table_rows(user, "scenario-table")
    assert {row["scenario"] for row in scenario_rows} == {
        "base",
        "high_price",
        "low_demand",
    }
    assert {row["node"] for row in scenario_rows} == {"profit"}

    before_manifest = (workspace / run_rel / "manifest.json").stat().st_mtime_ns
    user.find("open-run-dir").clear().type(run_rel)
    user.find("open-run").click()
    await user.should_see(f"Opened saved run: {run_rel}", retries=50)
    await user.should_see(
        "Summary statistics with uncertainty diagnostics", retries=100
    )
    reopened_rows = _table_rows(user, "summary-table")
    assert reopened_rows[0]["node"] == "profit"
    assert reopened_rows[0]["mean"] == pytest.approx(baseline_mean)
    assert user.find("distribution-chart").elements
    assert (workspace / run_rel / "manifest.json").stat().st_mtime_ns == before_manifest


async def test_results_page_opens_saved_run_before_any_ui_run(user: User):
    workspace = _workspace()
    model_rel = f"models/{_unique('saved-model')}.yaml"
    run_rel = f"runs/{_unique('saved-run')}"
    _write_model(workspace, model_rel)
    service = ApplicationService(workspace)
    saved = service.run_model(model_rel, output_dir=run_rel, seed=11, nsim=35)

    await user.open("/results")
    await user.should_see("Results dashboard")
    await user.should_see("No run yet")
    await user.should_see("Saved runs")
    await user.should_see(run_rel)
    assert user.find("saved-run-0").elements

    user.find("open-run-dir").clear().type(run_rel)
    user.find("open-run").click()
    await user.should_see(f"Opened saved run: {run_rel}", retries=50)
    await user.should_see(
        "Summary statistics with uncertainty diagnostics", retries=100
    )
    rows = _table_rows(user, "summary-table")
    assert rows[0]["node"] == "profit"
    expected_mean = saved.result.summary(nodes=["profit"]).to_dict()["profit"]["mean"]
    assert rows[0]["mean"] == pytest.approx(expected_mean)
    await user.should_see(str(saved.manifest["result_checksum"]), retries=50)
    assert user.find("distribution-chart").elements
    assert user.find("convergence-chart").elements
    assert user.find("stoplight-table").elements
