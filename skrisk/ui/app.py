"""NiceGUI presentation layer for the scikit-risk local workbench.

UI callbacks are intentionally thin: all validation, simulation, summary and
export work is delegated to :mod:`skrisk.services`. The presentation layer only
collects inputs, calls the application service, renders results and turns
exceptions into user-facing notifications.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nicegui import ui

from ..services import (
    ApplicationService,
    ModelDocument,
    ResultSummary,
    RunArtifacts,
)
from .workspace import build_model_workspace, render_validation_panel

__all__ = ["NAV_ITEMS", "UIState", "build_ui"]

NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("/", "Home", "home"),
    ("/model", "Model", "schema"),
    ("/run", "Run", "play_arrow"),
    ("/results", "Results", "bar_chart"),
    ("/export", "Export", "inventory_2"),
)

_APP_CSS = """
:root { --skrisk-primary: #ef3332; --skrisk-secondary: #fe9506; }
.q-page { background: #f8fafc; }
.skrisk-card {
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  padding: 1rem 1.1rem;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, .05);
}
.skrisk-muted { color: #64748b; }
.skrisk-mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.skrisk-dag { width: 100%; }
.skrisk-dag-legend {
  display: flex;
  flex-wrap: wrap;
  gap: .4rem;
  align-items: center;
  margin-bottom: .5rem;
}
.skrisk-dag-chip {
  border-radius: 999px;
  padding: .1rem .55rem;
  font-size: .7rem;
  font-weight: 600;
  border: 1px solid #cbd5e1;
  background: #f8fafc;
}
.skrisk-dag-chip.node-input { border-color: #2563eb; color: #1d4ed8; }
.skrisk-dag-chip.node-distribution { border-color: #7c3aed; color: #6d28d9; }
.skrisk-dag-chip.node-formula { border-color: #0d9488; color: #0f766e; }
.skrisk-dag-chip.node-operation { border-color: #4f46e5; color: #4338ca; }
.skrisk-dag-chip.node-output { border-color: #ea580c; color: #c2410c; }
.skrisk-dag-hint { font-size: .7rem; color: #64748b; margin-left: auto; }
.skrisk-dag-scroll {
  width: 100%;
  overflow-x: auto;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  background: #f8fafc;
}
.skrisk-dag-svg { display: block; width: 100%; min-width: 600px; min-height: 300px; height: auto; }
.skrisk-dag-empty { padding: .75rem; color: #64748b; font-size: .85rem; }
.skrisk-dag-node { cursor: pointer; outline: none; }
.skrisk-dag-node-box { fill: #ffffff; stroke: #94a3b8; stroke-width: 2; }
.skrisk-dag-node:hover .skrisk-dag-node-box { stroke: #0f172a; }
.skrisk-dag-node:focus .skrisk-dag-node-box { stroke: #2563eb; stroke-width: 3.5; }
.skrisk-dag-node.is-selected .skrisk-dag-node-box { stroke: #0f172a; stroke-width: 4; }
.skrisk-dag-node.has-error .skrisk-dag-node-box { stroke: #dc2626; stroke-width: 3.5; }
.skrisk-dag-node.has-warning .skrisk-dag-node-box { stroke: #d97706; stroke-width: 3; }
.skrisk-dag-node.is-missing .skrisk-dag-node-box { stroke-dasharray: 5 4; }
.skrisk-dag-node-accent { fill: #64748b; }
.skrisk-dag-node.node-input .skrisk-dag-node-accent { fill: #2563eb; }
.skrisk-dag-node.node-distribution .skrisk-dag-node-accent { fill: #7c3aed; }
.skrisk-dag-node.node-formula .skrisk-dag-node-accent { fill: #0d9488; }
.skrisk-dag-node.node-operation .skrisk-dag-node-accent { fill: #4f46e5; }
.skrisk-dag-node.node-output .skrisk-dag-node-accent { fill: #ea580c; }
.skrisk-dag-node.node-missing .skrisk-dag-node-accent { fill: #dc2626; }
.skrisk-dag-node-name { font-size: 13px; font-weight: 700; fill: #0f172a; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.skrisk-dag-node-type { font-size: 10px; fill: #64748b; text-transform: uppercase; letter-spacing: .04em; }
.skrisk-dag-node-badge.error { fill: #dc2626; }
.skrisk-dag-node-badge.warning { fill: #d97706; }
.skrisk-dag-badge-text { fill: #ffffff; font-size: 10px; font-weight: 700; }
.skrisk-dag-edge-path { stroke: #64748b; stroke-width: 1.8; }
.skrisk-dag-edge.edge-invalid .skrisk-dag-edge-path,
.skrisk-dag-edge.edge-cycle .skrisk-dag-edge-path { stroke: #dc2626; stroke-width: 2.4; stroke-dasharray: 7 4; }
.skrisk-dag-edge-label { font-size: 10px; fill: #475569; paint-order: stroke; stroke: #f8fafc; stroke-width: 3px; }
"""


@dataclass
class UIState:
    """Shared in-process state for the local single-user application shell.

    The state holds the application service and references to the most recent
    opened model, run, result summary and export so navigation pages can render
    the current workflow session without duplicating simulation logic.
    """

    service: ApplicationService
    workspace_root: Path
    open_document: ModelDocument | None = None
    last_artifacts: RunArtifacts | None = None
    last_summary: ResultSummary | None = None
    last_export: Any | None = None
    notifications: list[str] = field(default_factory=list)
    editor_snapshot: dict[str, str] | None = None
    editor_values: dict[str, str] | None = None
    editor_dirty: bool = False
    persisted_path: Path | None = None
    last_validation: Any | None = None
    last_validation_source: str | None = None
    editor_model: Any | None = None
    edit_history: Any | None = None
    selected_node: str | None = None
    structure_dirty: bool = False
    root_page: Callable[[], None] | None = field(
        default=None,
        repr=False,
        compare=False,
    )

    def record_notification(self, message: str) -> None:
        """Record a user-facing notification message for diagnostics/tests."""
        self.notifications.append(message)


def _notify_error(state: UIState, error: Exception) -> None:
    message = str(error).strip() or type(error).__name__
    state.record_notification(message)
    ui.notify(f"Error: {message}", type="negative", multi_line=True, timeout=7000)


def _notify_success(state: UIState, message: str) -> None:
    state.record_notification(message)
    ui.notify(message, type="positive", timeout=4000)


def _summary_percentile(record: dict[str, Any], key: str) -> Any:
    percentiles = record.get("percentiles")
    if isinstance(percentiles, dict):
        return percentiles.get(key)
    return None


def _summary_table_data(
    summary: ResultSummary,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    summary_rows = [
        {
            "node": record.get("node"),
            "mean": record.get("mean"),
            "median": record.get("median"),
            "p05": _summary_percentile(record, "p05"),
            "p95": _summary_percentile(record, "p95"),
            "converged": record.get("converged"),
        }
        for record in summary.summary
    ]
    risk_rows = []
    for record in summary.risk_metrics:
        var_value = record.get("var_95")
        cvar_value = record.get("cvar_95")
        if var_value is None:
            for key, value in record.items():
                if key.startswith("var_"):
                    var_value = value
                    break
        if cvar_value is None:
            for key, value in record.items():
                if key.startswith("cvar_"):
                    cvar_value = value
                    break
        risk_rows.append(
            {
                "node": record.get("node"),
                "tail": record.get("tail"),
                "var": var_value,
                "cvar": cvar_value,
                "mean": record.get("mean"),
            }
        )
    return summary_rows, risk_rows


def _extract_value(input_value: Any, default: Any) -> Any:
    if input_value is None:
        return default
    if isinstance(input_value, str):
        text = input_value.strip()
        return text or default
    return input_value


def build_ui(
    workspace_root: str | Path | None = None,
    *,
    service: ApplicationService | None = None,
    state: UIState | None = None,
) -> UIState:
    """Register the NiceGUI pages and return the shared shell state."""
    if state is not None:
        return state
    effective_service = (
        service if service is not None else ApplicationService(workspace_root)
    )
    state = UIState(
        service=effective_service,
        workspace_root=effective_service.workspace_root,
    )

    def _page_heading(title: str, subtitle: str) -> None:
        ui.label(title).classes("text-3xl font-bold text-slate-900")
        ui.label(subtitle).classes("text-slate-500 text-base")

    def _stat_card(label: str, value: str, icon: str) -> None:
        with ui.card().classes("skrisk-card min-w-56 grow"):
            with ui.row().classes("items-center gap-2"):
                ui.icon(icon).classes("text-2xl text-red-500")
                ui.label(label).classes(
                    "text-xs uppercase tracking-wide text-slate-500"
                )
            ui.label(value).classes("text-base font-semibold break-all")

    def _action_card(title: str, description: str, target: str, icon: str) -> None:
        with ui.card().classes("skrisk-card grow min-w-64"):
            with ui.row().classes("items-center gap-2"):
                ui.icon(icon).classes("text-2xl text-orange-500")
                ui.label(title).classes("text-lg font-semibold")
            ui.label(description).classes("text-sm text-slate-500")
            ui.button(
                f"Open {title.lower()}",
                icon="arrow_forward",
                on_click=lambda: ui.navigate.to(target),
            ).props("flat")

    def _confirm_unsaved(
        action: Callable[[], None],
        *,
        message: str = (
            "You have unsaved model metadata changes. Discard them and continue?"
        ),
    ) -> None:
        if not state.editor_dirty:
            action()
            return
        with ui.dialog() as dialog, ui.card().classes("skrisk-card"):
            ui.label("Unsaved changes").classes("text-lg font-semibold")
            ui.label(message).classes("text-sm text-slate-600")

            def discard() -> None:
                dialog.close()
                action()

            with ui.row().classes("w-full justify-end gap-2"):
                ui.button("Cancel", on_click=dialog.close).props("flat").mark(
                    "confirm-cancel"
                )
                ui.button("Discard changes", on_click=discard).props(
                    "color=negative"
                ).mark("confirm-discard")
        dialog.open()

    def _render_model_details(container: Any, document: ModelDocument) -> None:
        container.clear()
        with container:
            metadata = document.metadata
            with ui.row().classes("w-full gap-4 flex-wrap"):
                _stat_card(
                    "Model",
                    str(
                        metadata.get("title")
                        or metadata.get("name")
                        or document.path.name
                    ),
                    "schema",
                )
                _stat_card("Model hash", document.model_hash, "fingerprint")
                _stat_card(
                    "Graph",
                    f"{len(document.nodes)} nodes · {len(document.outputs)} outputs",
                    "account_tree",
                )
            if document.outputs:
                ui.label(
                    "Outputs: " + ", ".join(str(name) for name in document.outputs)
                ).classes("text-sm text-slate-600")
            ui.label(f"Path: {document.path}").classes("text-xs skrisk-mono")
            ui.label(
                f"Format version {document.format_version} · schema {document.schema_version} "
                f"· {document.size_bytes} bytes"
            ).classes("text-xs text-slate-500")

    def _render_validation_report(container: Any, report: Any) -> None:
        container.clear()
        with container:
            if report.is_valid:
                ui.label("Valid model").classes("text-lg font-semibold text-green-700")
            else:
                ui.label("Invalid model").classes("text-lg font-semibold text-red-700")
            for issue in report.errors:
                location = f" [{issue.code}]"
                if issue.node:
                    location = f" · {issue.node}{location}"
                ui.label(f"Error: {issue}{location}").classes("text-sm text-red-700")
            for issue in report.warnings:
                ui.label(f"Warning: {issue} [{issue.code}]").classes(
                    "text-sm text-amber-700"
                )
            if report.is_valid and not report.warnings:
                ui.label("No validation errors or warnings.").classes(
                    "text-sm text-slate-500"
                )

    def _render_run_result(container: Any, artifacts: RunArtifacts) -> None:
        container.clear()
        with container:
            with ui.row().classes("w-full gap-4 flex-wrap"):
                _stat_card(
                    "Result checksum",
                    str(artifacts.manifest.get("result_checksum")),
                    "verified",
                )
                _stat_card(
                    "Simulations",
                    str(artifacts.manifest.get("nsim")),
                    "numbers",
                )
                _stat_card(
                    "Sampling",
                    str(artifacts.manifest.get("sampling_method")),
                    "tune",
                )
            ui.label(f"Output directory: {artifacts.output_dir}").classes(
                "text-xs skrisk-mono"
            )
            if not artifacts.summary_frame.empty:
                ui.label("Summary").classes("text-lg font-semibold mt-2")
                rows = artifacts.summary_frame.replace({float("nan"): None}).to_dict(
                    orient="records"
                )
                columns = [
                    {"name": str(name), "label": str(name), "field": str(name)}
                    for name in artifacts.summary_frame.columns
                ]
                ui.table(columns=columns, rows=rows, pagination=10).classes("w-full")

    def _render_summary(container: Any, summary: ResultSummary) -> None:
        container.clear()
        with container:
            with ui.row().classes("w-full gap-4 flex-wrap"):
                _stat_card("Model hash", str(summary.model_hash), "fingerprint")
                _stat_card("Result checksum", str(summary.result_checksum), "verified")
                _stat_card(
                    "Run",
                    f"seed {summary.seed} · nsim {summary.nsim}",
                    "play_circle",
                )
            summary_rows, risk_rows = _summary_table_data(summary)
            ui.label("Summary statistics").classes("text-xl font-semibold mt-2")
            if summary_rows:
                ui.table(
                    columns=[
                        {
                            "name": "node",
                            "label": "Output",
                            "field": "node",
                            "align": "left",
                        },
                        {
                            "name": "mean",
                            "label": "Mean",
                            "field": "mean",
                            "align": "right",
                        },
                        {
                            "name": "median",
                            "label": "Median",
                            "field": "median",
                            "align": "right",
                        },
                        {
                            "name": "p05",
                            "label": "P05",
                            "field": "p05",
                            "align": "right",
                        },
                        {
                            "name": "p95",
                            "label": "P95",
                            "field": "p95",
                            "align": "right",
                        },
                        {
                            "name": "converged",
                            "label": "Converged",
                            "field": "converged",
                            "align": "center",
                        },
                    ],
                    rows=summary_rows,
                    row_key="node",
                ).classes("w-full")
            else:
                ui.label("No summary records available.").classes(
                    "text-sm text-slate-500"
                )
            ui.label("Tail risk").classes("text-xl font-semibold mt-2")
            if risk_rows:
                ui.table(
                    columns=[
                        {
                            "name": "node",
                            "label": "Output",
                            "field": "node",
                            "align": "left",
                        },
                        {
                            "name": "tail",
                            "label": "Tail",
                            "field": "tail",
                            "align": "left",
                        },
                        {
                            "name": "var",
                            "label": "VaR",
                            "field": "var",
                            "align": "right",
                        },
                        {
                            "name": "cvar",
                            "label": "CVaR",
                            "field": "cvar",
                            "align": "right",
                        },
                        {
                            "name": "mean",
                            "label": "Mean",
                            "field": "mean",
                            "align": "right",
                        },
                    ],
                    rows=risk_rows,
                    row_key="node",
                ).classes("w-full")
            else:
                ui.label("No risk metrics available.").classes("text-sm text-slate-500")
            if summary.sensitivity:
                ui.label("Sensitivity drivers").classes("text-xl font-semibold mt-2")
                rows = [
                    {
                        "factor": record.get("factor"),
                        "output": record.get("output"),
                        "role": record.get("role"),
                        "spearman": record.get("spearman"),
                        "pearson": record.get("pearson"),
                    }
                    for record in summary.sensitivity
                ]
                ui.table(
                    columns=[
                        {"name": "factor", "label": "Factor", "field": "factor"},
                        {"name": "output", "label": "Output", "field": "output"},
                        {"name": "role", "label": "Role", "field": "role"},
                        {"name": "spearman", "label": "Spearman", "field": "spearman"},
                        {"name": "pearson", "label": "Pearson", "field": "pearson"},
                    ],
                    rows=rows,
                ).classes("w-full")

    def home_page() -> None:
        _page_heading(
            "Monte Carlo workbench",
            "A local-first application shell over the shared scikit-risk service layer.",
        )
        with ui.row().classes("w-full gap-4 flex-wrap"):
            _stat_card("Workspace", str(state.workspace_root), "folder")
            _stat_card(
                "Current model",
                (
                    str(
                        state.open_document.metadata.get("title")
                        or state.open_document.path.name
                    )
                    if state.open_document is not None
                    else "No model opened"
                ),
                "schema",
            )
            _stat_card(
                "Latest run",
                (
                    str(state.last_summary.result_checksum)
                    if state.last_summary is not None
                    else "No run yet"
                ),
                "play_arrow",
            )
        ui.label("Workflow").classes("text-xl font-semibold mt-2")
        with ui.row().classes("w-full gap-4 flex-wrap"):
            _action_card(
                "Model",
                "Open and validate portable YAML models within the workspace.",
                "/model",
                "schema",
            )
            _action_card(
                "Run",
                "Run a simulation with explicit seed, simulation count and output directory.",
                "/run",
                "play_arrow",
            )
            _action_card(
                "Results",
                "Inspect summary statistics, tail risk and sensitivity drivers.",
                "/results",
                "bar_chart",
            )
            _action_card(
                "Export",
                "Create a reproducibility package archive without leaving the UI.",
                "/export",
                "inventory_2",
            )

    def model_page() -> None:
        build_model_workspace(
            state,
            page_heading=_page_heading,
            stat_card=_stat_card,
            notify_error=_notify_error,
            notify_success=_notify_success,
            confirm_unsaved=_confirm_unsaved,
        )

    def run_page() -> None:
        _page_heading(
            "Run simulation",
            "Run a workspace model through the shared simulation service and inspect the result.",
        )
        with ui.card().classes("skrisk-card w-full max-w-3xl"):
            model_input = (
                ui.input("Model path", value="examples/models/miller.yaml")
                .props("outlined dense")
                .classes("w-full")
                .mark("run-model-path")
            )
            output_input = (
                ui.input("Output directory", value="runs/ui-run")
                .props("outlined dense")
                .classes("w-full")
                .mark("run-output-dir")
            )
            with ui.row().classes("gap-4"):
                seed_input = (
                    ui.number("Seed", value=42, precision=0)
                    .props("outlined dense")
                    .mark("run-seed")
                )
                nsim_input = (
                    ui.number("Simulations", value=200, min=1, precision=0)
                    .props("outlined dense")
                    .mark("run-nsim")
                )
            run_validation_area = (
                ui.column().classes("w-full gap-1 mt-2").mark("run-validation")
            )
            result_area = ui.column().classes("w-full gap-3 mt-2").mark("run-result")

            def run_handler() -> None:
                candidate = str(model_input.value or "").strip()
                try:
                    report = state.service.validate_model(candidate)
                except Exception as exc:  # noqa: BLE001 - UI boundary notification
                    render_validation_panel(
                        run_validation_area,
                        None,
                        source=candidate,
                        error_message=str(exc),
                    )
                    _notify_error(state, exc)
                    return
                state.last_validation = report
                state.last_validation_source = candidate
                render_validation_panel(
                    run_validation_area,
                    report,
                    source=candidate,
                )
                if not report.is_valid:
                    message = (
                        "Cannot run an invalid model. Fix the validation errors first."
                    )
                    state.record_notification(message)
                    ui.notify(message, type="negative", multi_line=True)
                    return
                try:
                    artifacts = state.service.run_model(
                        str(model_input.value),
                        output_dir=str(output_input.value),
                        seed=int(seed_input.value)
                        if seed_input.value is not None
                        else None,
                        nsim=int(nsim_input.value)
                        if nsim_input.value is not None
                        else None,
                    )
                    summary = state.service.summarize(
                        artifacts.result,
                        confidence_levels=(0.95,),
                        risk_tail="upper",
                        include_sensitivity=False,
                    )
                    state.last_artifacts = artifacts
                    state.last_summary = summary
                    _notify_success(
                        state,
                        f"Simulation completed: {artifacts.manifest.get('result_checksum')}",
                    )
                    _render_run_result(result_area, artifacts)
                except Exception as exc:  # noqa: BLE001 - UI boundary notification
                    _notify_error(state, exc)

            ui.button("Run simulation", icon="play_arrow", on_click=run_handler).mark(
                "run-simulation"
            )
        if state.last_artifacts is not None:
            _render_run_result(result_area, state.last_artifacts)

    def results_page() -> None:
        _page_heading(
            "Results dashboard",
            "Summary statistics, tail risk and local sensitivity from the latest completed run.",
        )
        result_area = ui.column().classes("w-full gap-3").mark("results-summary")
        if state.last_summary is None:
            with result_area:
                ui.label(
                    "No run yet. Open the Run page to simulate a workspace model."
                ).classes("text-sm text-slate-500")
        else:
            _render_summary(result_area, state.last_summary)
        with ui.row().classes("gap-2 mt-2"):
            ui.button(
                "Go to Run", icon="play_arrow", on_click=lambda: ui.navigate.to("/run")
            )

    def export_page() -> None:
        _page_heading(
            "Export reproducibility package",
            "Archive model, manifest, results, environment and citations inside the workspace.",
        )
        with ui.card().classes("skrisk-card w-full max-w-3xl"):
            model_input = (
                ui.input("Model path", value="examples/models/miller.yaml")
                .props("outlined dense")
                .classes("w-full")
                .mark("export-model-path")
            )
            output_input = (
                ui.input("Archive path", value="exports/model-reproducibility.zip")
                .props("outlined dense")
                .classes("w-full")
                .mark("export-archive-path")
            )
            with ui.row().classes("gap-4"):
                include_report = ui.checkbox("Include Quarto report", value=False).mark(
                    "export-include-report"
                )
                overwrite = ui.checkbox("Overwrite existing archive", value=False).mark(
                    "export-overwrite"
                )
            export_area = ui.column().classes("w-full gap-3 mt-2").mark("export-result")

            def export_handler() -> None:
                try:
                    artifacts = state.service.export(
                        str(model_input.value),
                        output_path=str(output_input.value),
                        include_report=bool(include_report.value),
                        overwrite=bool(overwrite.value),
                    )
                    state.last_export = artifacts
                    _notify_success(state, f"Exported {artifacts.archive_path.name}")
                    export_area.clear()
                    with export_area:
                        _stat_card(
                            "Archive", str(artifacts.archive_path), "inventory_2"
                        )
                        ui.label(
                            f"{len(artifacts.files)} files · format {artifacts.archive_format}"
                        ).classes("text-sm text-slate-600")
                        if artifacts.warnings:
                            for warning in artifacts.warnings:
                                ui.label(f"Warning: {warning}").classes(
                                    "text-sm text-amber-700"
                                )
                except Exception as exc:  # noqa: BLE001 - UI boundary notification
                    _notify_error(state, exc)

            ui.button("Export package", icon="archive", on_click=export_handler).mark(
                "export-package"
            )
        if state.last_export is not None:
            with export_area:
                _stat_card(
                    "Last archive", str(state.last_export.archive_path), "inventory_2"
                )

    def root_page() -> None:
        ui.colors(
            primary="#ef3332",
            secondary="#fe9506",
            accent="#05071e",
            positive="#2e7d32",
            negative="#c62828",
            warning="#f9a825",
        )
        ui.add_css(_APP_CSS)
        dark = ui.dark_mode(False)
        nav_buttons: dict[str, Any] = {}
        with ui.header(elevated=True).classes(
            "bg-slate-900 text-white items-center justify-between px-6 py-3"
        ):
            with ui.row().classes("items-center gap-3"):
                ui.icon("insights").classes("text-3xl text-orange-400")
                with ui.column().classes("gap-0"):
                    ui.label("scikit-risk").classes("text-2xl font-bold")
                    ui.label("Monte Carlo workbench").classes("text-xs text-slate-300")
            with ui.row().classes("items-center gap-3"):
                ui.label(f"Workspace: {state.workspace_root}").classes(
                    "text-xs text-slate-300 hidden md:block"
                )
                ui.button(icon="dark_mode", on_click=dark.toggle).props(
                    "flat round color=white"
                ).tooltip("Toggle dark mode")
        with ui.left_drawer(value=True, bordered=True).classes("bg-slate-50 p-4 gap-2"):
            ui.label("Navigation").classes(
                "text-xs uppercase tracking-wide text-slate-500"
            )
            for path, label, icon in NAV_ITEMS:
                button = ui.button(
                    label,
                    icon=icon,
                    on_click=lambda target=path: navigate_with_guard(target),
                ).props("flat align=left no-caps")
                button.mark("nav-" + (path.strip("/") or "home"))
                nav_buttons[path] = button
            ui.separator()
            ui.label("Application service").classes(
                "text-xs uppercase tracking-wide text-slate-500"
            )
            ui.label("open · validate · run · summarize · export").classes(
                "text-xs text-slate-500"
            )
        with ui.footer().classes("bg-slate-100 text-slate-500 px-6 py-2 text-xs"):
            ui.label(
                "Local-first workbench · data stays in your workspace · "
                "server binds to 127.0.0.1 by default"
            )
        router = ui.context.client.sub_pages_router

        def navigate_with_guard(target_path: str) -> None:
            current_path = router.current_path.split("?", 1)[0] or "/"
            if target_path == current_path:
                return
            if state.editor_dirty and current_path == "/model":

                def discard_and_leave() -> None:
                    if (
                        state.persisted_path is not None
                        and state.open_document is not None
                    ):
                        state.editor_values = dict(state.editor_snapshot or {})
                        state.editor_model = state.open_document.model.clone()
                        if state.edit_history is not None:
                            state.edit_history.reset(state.editor_model)
                        state.selected_node = None
                        state.structure_dirty = False
                        state.last_validation = state.open_document.validation
                    else:
                        state.open_document = None
                        state.editor_model = None
                        state.edit_history = None
                        state.selected_node = None
                        state.editor_values = None
                        state.editor_snapshot = None
                        state.persisted_path = None
                        state.last_validation = None
                        state.structure_dirty = False
                    state.editor_dirty = False
                    ui.navigate.to(target_path)

                _confirm_unsaved(
                    discard_and_leave,
                    message=(
                        "You have unsaved model changes. Discard them and leave "
                        "the workspace?"
                    ),
                )
                return
            ui.navigate.to(target_path)

        def update_active(path: str) -> None:
            normalized = path.split("?", 1)[0] or "/"
            for target, button in nav_buttons.items():
                if target == normalized:
                    button.classes(add="bg-slate-200 text-slate-900 font-semibold")
                else:
                    button.classes(remove="bg-slate-200 text-slate-900 font-semibold")

        router.on_path_changed(update_active)
        with ui.column().classes("w-full max-w-6xl mx-auto p-6 gap-4"):
            ui.sub_pages(
                {
                    "/": home_page,
                    "/model": model_page,
                    "/run": run_page,
                    "/results": results_page,
                    "/export": export_page,
                },
                show_404=True,
            )
        update_active(router.current_path)

    state.root_page = root_page
    return state
