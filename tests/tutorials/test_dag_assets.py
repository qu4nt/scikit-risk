"""DAG snapshot generation/verification and committed tutorial image checks."""

from __future__ import annotations

import runpy
import struct
from pathlib import Path

from support import (
    CHECKPOINT_YAML_SLUGS,
    CHECKPOINTS,
    DAG_ASSETS,
    REPO_ROOT,
)

DAG_SLUGS = CHECKPOINT_YAML_SLUGS
EXPECTED_DAG_FILES = frozenset(
    {
        *(
            f"dag-{slug}.{extension}"
            for slug in DAG_SLUGS
            for extension in ("svg", "mmd", "txt")
        ),
        *(
            f"dag-{slug}-diff.{extension}"
            for slug in DAG_SLUGS[1:]
            for extension in ("svg", "mmd", "txt")
        ),
    }
)

SCREENSHOTS = (
    *(f"workbench-model-step-0{step}.png" for step in range(1, 5)),
    "workbench-correlation-step-05.png",
    "workbench-convergence-step-06.png",
    "workbench-fitting-step-07.png",
    "workbench-risk-step-08.png",
    "workbench-sensitivity-step-09.png",
    "workbench-scenarios-step-10.png",
    "workbench-scenario-editor-step-10.png",
    "workbench-template-gallery-step-11.png",
    "workbench-final-model-step-11.png",
    "workbench-dashboard-step-12.png",
    "workbench-report-export-step-13.png",
    "workbench-export-package-step-14.png",
    "workbench-home-step-15.png",
    "workbench-home-after-run-step-15.png",
    "workbench-template-gallery-step-15.png",
    "workbench-model-workspace-step-15.png",
    "workbench-metadata-editor-step-15.png",
    "workbench-report-metadata-step-15.png",
    "workbench-model-settings-step-15.png",
    "workbench-scenario-editor-step-15.png",
    "workbench-node-editor-step-15.png",
    "workbench-distribution-preview-step-15.png",
    "workbench-formula-error-step-15.png",
    "workbench-dag-preview-step-15.png",
    "workbench-fitting-wizard-step-15.png",
    "workbench-correlation-editor-step-15.png",
    "workbench-path-confinement-error-step-15.png",
    "workbench-run-controls-step-15.png",
    "workbench-run-progress-step-15.png",
    "workbench-run-cancelled-step-15.png",
    "workbench-run-result-step-15.png",
    "workbench-saved-run-reopen-step-15.png",
    "workbench-results-dashboard-step-15.png",
    "workbench-convergence-step-15.png",
    "workbench-distribution-chart-step-15.png",
    "workbench-risk-stoplight-step-15.png",
    "workbench-sensitivity-tornado-step-15.png",
    "workbench-tornado-step-15.png",
    "workbench-dashboard-export-step-15.png",
    "workbench-scenario-comparison-step-15.png",
    "workbench-report-dialog-step-15.png",
    "workbench-report-error-step-15.png",
    "workbench-report-ready-step-15.png",
    "workbench-export-package-step-15.png",
)

CHARTS = (
    "chart-step-05-correlation-heatmap.png",
    "chart-step-06-convergence.png",
    "chart-step-07-pit.png",
    "chart-step-07-calibration.png",
    "chart-step-08-profit-histogram.png",
    "chart-step-09-tornado.png",
    "chart-step-10-scenario-cdf.png",
    "chart-step-10-sweep-cdf.png",
    "chart-step-12-histogram.png",
    "chart-step-12-cdf.png",
    "chart-step-12-exceedance.png",
    "chart-step-12-tornado.png",
    "chart-step-12-scatter.png",
    "report-preview-step-13.png",
)


def _png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", path
    width, height = struct.unpack(">II", data[16:24])
    return width, height


def test_coffee_cart_dag_snapshots_are_current_and_complete():
    script = REPO_ROOT / "scripts" / "generate_tutorial_dags.py"
    namespace = runpy.run_path(str(script))
    generated = namespace["generate_tutorial_dags"](
        checkpoints_dir=CHECKPOINTS,
        output_dir=DAG_ASSETS,
        formats=["svg", "mermaid", "unicode"],
        include_diff=True,
        check=True,
    )
    names = {path.name for path in generated}
    assert names == EXPECTED_DAG_FILES
    committed = {path.name for path in DAG_ASSETS.glob("dag-step-*") if path.is_file()}
    assert committed == EXPECTED_DAG_FILES

    for slug in DAG_SLUGS:
        svg = (DAG_ASSETS / f"dag-{slug}.svg").read_text(encoding="utf-8")
        mermaid = (DAG_ASSETS / f"dag-{slug}.mmd").read_text(encoding="utf-8")
        terminal = (DAG_ASSETS / f"dag-{slug}.txt").read_text(encoding="utf-8")
        assert "Riverbend Coffee: second cart and festival contract" in svg
        assert mermaid.startswith("%% Model DAG: Riverbend Coffee:")
        assert "flowchart LR" in mermaid
        assert "Model DAG: Riverbend Coffee:" in terminal
        assert "Layers (left → right)" in terminal
        assert "Legend:" in terminal

    for slug in DAG_SLUGS[1:]:
        svg = (DAG_ASSETS / f"dag-{slug}-diff.svg").read_text(encoding="utf-8")
        mermaid = (DAG_ASSETS / f"dag-{slug}-diff.mmd").read_text(encoding="utf-8")
        terminal = (DAG_ASSETS / f"dag-{slug}-diff.txt").read_text(encoding="utf-8")
        for marker in (
            "diff-added",
            "diff-removed",
            "diff-changed",
            "diff-unchanged",
        ):
            assert marker in svg, (slug, marker)
        for marker in (
            "classDef diffAdded",
            "classDef diffRemoved",
            "classDef diffChanged",
            "classDef diffUnchanged",
        ):
            assert marker in mermaid, (slug, marker)
        for marker in (
            "Diff legend: + added",
            "Added nodes (",
            "Removed nodes (",
            "Changed nodes (",
            "Added edges (",
            "Removed edges (",
            "Changed edges (",
        ):
            assert marker in terminal, (slug, marker)


def test_coffee_cart_screenshots_and_charts_exist_with_valid_png_metadata():
    for filename in SCREENSHOTS:
        screenshot = DAG_ASSETS / filename
        assert screenshot.is_file(), screenshot
        width, height = _png_size(screenshot)
        assert width >= 1280, (filename, width)
        assert height >= 760, (filename, height)
        assert screenshot.stat().st_size > 20_000, filename

    for filename in CHARTS:
        chart = DAG_ASSETS / filename
        assert chart.is_file(), chart
        width, height = _png_size(chart)
        assert width >= 300 and height >= 200, (filename, width, height)
        assert chart.stat().st_size > 10_000, filename
