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
from .branding import (
    UI_BRAND_ACCENT,
    UI_BRAND_PRIMARY,
    UI_BRAND_SECONDARY,
    UI_LOGO_ALT,
    UI_LOGO_DATA_URI,
)
from .dashboard import build_results_page, build_run_page
from .report_export import build_report_export_dialog
from .workspace import build_model_workspace

__all__ = ["NAV_ITEMS", "UIState", "build_ui"]

NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("/", "Home", "home"),
    ("/model", "Model", "schema"),
    ("/run", "Run", "play_arrow"),
    ("/results", "Results", "bar_chart"),
    ("/export", "Export", "inventory_2"),
)

_APP_CSS = """
:root {
  --skrisk-primary: #ef3332;
  --skrisk-secondary: #fe9506;
  --skrisk-accent: #05071e;
}
.q-page { background: #f8fafc; }
.skrisk-header {
  background: #05071e;
  border-bottom: 3px solid #fe9506;
}
.skrisk-header-subtitle { color: #fe9506; }
.skrisk-logo {
  width: 2.75rem;
  height: 2.75rem;
  flex: 0 0 auto;
  border-radius: 0.35rem;
}
.skrisk-logo .q-img__image { object-fit: contain; }
.skrisk-icon-primary { color: var(--skrisk-primary); }
.skrisk-icon-secondary { color: var(--skrisk-secondary); }
.skrisk-page-title { color: var(--skrisk-accent); }
.skrisk-nav-active {
  background: rgba(254, 149, 6, 0.18) !important;
  color: #05071e !important;
  font-weight: 600;
  box-shadow: inset 4px 0 0 #ef3332;
}
.skrisk-footer {
  background: #f1f5f9;
  color: #475569;
  border-top: 3px solid #ef3332;
}
.skrisk-card {
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  padding: 1rem 1.1rem;
  background: #ffffff;
  box-shadow: 0 1px 2px rgba(15, 23, 42, .05);
}
.skrisk-muted { color: #475569; }
.skrisk-mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.skrisk-skip-link {
  position: fixed;
  left: -9999px;
  top: 0.5rem;
  z-index: 10000;
  background: #ffffff;
  color: #0f172a;
  padding: 0.5rem 0.75rem;
  border: 2px solid #1d4ed8;
  border-radius: 0.4rem;
  font-size: 0.85rem;
  font-weight: 600;
}
.skrisk-skip-link:focus,
.skrisk-skip-link:focus-visible { left: 0.5rem; }
:where(button, a, input, textarea, select, [tabindex]):focus-visible {
  outline: 3px solid #1d4ed8 !important;
  outline-offset: 2px !important;
}
.q-field--focused .q-field__control {
  box-shadow: 0 0 0 3px rgba(29, 78, 216, 0.35);
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: 0.01ms !important;
    transition-duration: 0.01ms !important;
  }
}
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
.skrisk-dag-node.node-input .skrisk-dag-node-box { fill: #eff6ff; stroke: #2563eb; }
.skrisk-dag-node.node-distribution .skrisk-dag-node-box { fill: #f5f3ff; stroke: #7c3aed; }
.skrisk-dag-node.node-formula .skrisk-dag-node-box { fill: #f0fdfa; stroke: #0d9488; }
.skrisk-dag-node.node-operation .skrisk-dag-node-box { fill: #eef2ff; stroke: #4f46e5; }
.skrisk-dag-node.node-output .skrisk-dag-node-box { fill: #fff7ed; stroke: #ea580c; }
.skrisk-dag-node.node-missing .skrisk-dag-node-box { fill: #fef2f2; stroke: #dc2626; stroke-dasharray: 5 4; }
.skrisk-dag-node:hover .skrisk-dag-node-box { stroke: #0f172a; }
.skrisk-dag-node:focus .skrisk-dag-node-box { stroke: #2563eb; stroke-width: 3.5; }
.skrisk-dag-node.is-selected .skrisk-dag-node-box { stroke: #0f172a; stroke-width: 4; }
.skrisk-dag-node.has-error .skrisk-dag-node-box { stroke: #dc2626; stroke-width: 3.5; }
.skrisk-dag-node.has-warning .skrisk-dag-node-box { stroke: #d97706; stroke-width: 3; }
.skrisk-dag-node.is-missing .skrisk-dag-node-box { stroke-dasharray: 5 4; }
.skrisk-dag-node-name { font-size: 13px; font-weight: 700; fill: #0f172a; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.skrisk-dag-node-type { font-size: 9px; fill: #64748b; text-transform: uppercase; letter-spacing: .04em; }
.skrisk-dag-node-summary { font-size: 9px; fill: #0f172a; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
.skrisk-dag-node-badges { font-size: 8px; font-weight: 700; fill: #475569; }
.skrisk-dag-chip.node-missing { border-color: #dc2626; color: #b91c1c; }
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
    last_scenarios: Any | None = None
    last_selected_outputs: tuple[str, ...] = ()
    last_report: Any | None = None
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
        ui.label(title).classes("text-3xl font-bold skrisk-page-title")
        ui.label(subtitle).classes("text-slate-500 text-base")

    def _stat_card(label: str, value: str, icon: str) -> None:
        with ui.card().classes("skrisk-card min-w-56 grow"):
            with ui.row().classes("items-center gap-2"):
                ui.icon(icon).classes("text-2xl skrisk-icon-primary")
                ui.label(label).classes(
                    "text-xs uppercase tracking-wide text-slate-500"
                )
            ui.label(value).classes("text-base font-semibold break-all")

    def _action_card(title: str, description: str, target: str, icon: str) -> None:
        with ui.card().classes("skrisk-card grow min-w-64"):
            with ui.row().classes("items-center gap-2"):
                ui.icon(icon).classes("text-2xl skrisk-icon-secondary")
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
                "Explore convergence, distributions, risk, sensitivity and "
                "scenarios, reopen saved runs and export CSV/PNG.",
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
        build_run_page(
            state,
            page_heading=_page_heading,
            stat_card=_stat_card,
            notify_error=_notify_error,
            notify_success=_notify_success,
        )

    def results_page() -> None:
        build_results_page(
            state,
            page_heading=_page_heading,
            stat_card=_stat_card,
            notify_error=_notify_error,
            notify_success=_notify_success,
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
        with ui.card().classes("skrisk-card w-full max-w-3xl"):
            ui.label("Export Quarto report").classes("text-xl font-semibold")
            ui.label(
                "Render the latest run as an HTML, PDF or DOCX report with "
                "template and branding selection. Quarto is an external CLI; "
                "missing Quarto or Typst installations show actionable errors."
            ).classes("text-sm text-slate-600")
            build_report_export_dialog(
                state,
                notify_error=_notify_error,
                notify_success=_notify_success,
                trigger_label="Export report",
                trigger_marker="export-report",
                default_output_dir="exports/report",
            )

    def root_page() -> None:
        ui.colors(
            primary=UI_BRAND_PRIMARY,
            secondary=UI_BRAND_SECONDARY,
            accent=UI_BRAND_ACCENT,
            positive="#2e7d32",
            negative="#c62828",
            warning="#f9a825",
        )
        ui.add_css(_APP_CSS)
        dark = ui.dark_mode(False)
        nav_buttons: dict[str, Any] = {}
        with ui.header(elevated=True).classes(
            "skrisk-header text-white items-center justify-between px-6 py-3"
        ):
            ui.link("Skip to main content", "#main-content").classes(
                "skrisk-skip-link"
            ).mark("skip-to-content")
            with ui.row().classes("items-center gap-3"):
                ui.image(UI_LOGO_DATA_URI).props(
                    f'alt="{UI_LOGO_ALT}" fit=contain'
                ).classes("skrisk-logo").style(
                    "width: 2.75rem; height: 2.75rem; flex: 0 0 auto;"
                ).mark("brand-logo")
                with ui.column().classes("gap-0"):
                    ui.label("scikit-risk").classes("text-2xl font-bold")
                    ui.label("Monte Carlo workbench").classes(
                        "text-xs skrisk-header-subtitle"
                    )
            with ui.row().classes("items-center gap-3"):
                ui.label(f"Workspace: {state.workspace_root}").classes(
                    "text-xs text-slate-300 hidden md:block"
                )
                ui.button(icon="dark_mode", on_click=dark.toggle).props(
                    'flat round color=white aria-label="Toggle dark mode"'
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
        with ui.footer().classes("skrisk-footer px-6 py-2 text-xs"):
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
                    button.classes(add="skrisk-nav-active")
                else:
                    button.classes(remove="skrisk-nav-active")

        router.on_path_changed(update_active)
        with (
            ui.column()
            .classes("w-full max-w-6xl mx-auto p-6 gap-4")
            .props("id=main-content")
        ):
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
