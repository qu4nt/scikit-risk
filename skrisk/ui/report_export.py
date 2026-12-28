"""NiceGUI report export dialog invoking the shared Quarto report service."""

from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import Any

from nicegui import app as nicegui_app
from nicegui import run, ui

from ..exceptions import InvalidParameterError

__all__ = ["build_report_export_dialog"]

_CHART_FORMAT_LABELS = (("html", "HTML"), ("pdf", "PDF"), ("docx", "DOCX"))


def _relative_to_workspace(state: Any, path: Path | str | None) -> str | None:
    if path is None:
        return None
    try:
        resolved = Path(path).expanduser().resolve()
        return resolved.relative_to(state.workspace_root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def _stage_fraction(message: str, current: float) -> float:
    lowered = message.lower()
    if "completed" in lowered or "report ready" in lowered:
        return 1.0
    if "publishing" in lowered or "collecting" in lowered:
        return 0.85
    if "rendering" in lowered:
        return 0.55
    if "materializing" in lowered or "building" in lowered:
        return 0.35
    if "preparing" in lowered or "checking" in lowered or "loading" in lowered:
        return 0.15
    return min(0.9, current + 0.05)


def build_report_export_dialog(
    state: Any,
    *,
    notify_error: Any,
    notify_success: Any,
    default_output_dir: str | None = None,
    trigger_label: str = "Export report",
    trigger_marker: str = "export-report",
    trigger_props: str = "outline",
    on_exported: Any | None = None,
) -> dict[str, Any]:
    """Add a report-export trigger button and modal dialog to the page.

    The dialog supports PDF/HTML/DOCX selection, consulting/academic templates,
    branding presets or a workspace brand YAML file, output directory, optional
    Quarto executable, live progress feedback and links to generated files.
    """
    options = state.service.report_export_options()
    template_labels = {
        item["value"]: item["label"] for item in options.get("templates", [])
    }
    branding_labels = {
        item["value"]: item["label"] for item in options.get("branding_presets", [])
    }

    def _default_output() -> str:
        if default_output_dir:
            return default_output_dir
        artifacts = state.last_artifacts
        if artifacts is not None:
            relative = _relative_to_workspace(state, artifacts.output_dir)
            if relative and relative != ".":
                return f"{relative}/report"
        return "exports/report"

    progress_state: dict[str, Any] = {
        "message": "Ready to render report.",
        "fraction": 0.0,
    }
    progress_lock = threading.Lock()
    refs: dict[str, Any] = {}

    def _progress(message: str) -> None:
        with progress_lock:
            current = float(progress_state["fraction"])
            progress_state["message"] = str(message)
            progress_state["fraction"] = _stage_fraction(str(message), current)

    def _render_result(artifacts: Any) -> None:
        result_container = refs["result"]
        result_container.clear()
        with result_container:
            relative = _relative_to_workspace(state, artifacts.output_dir)
            ui.label(f"Output directory: {relative or artifacts.output_dir}").classes(
                "text-xs skrisk-mono"
            ).mark("report-output-summary")
            rendered = dict(getattr(artifacts, "rendered", {}) or {})
            if not rendered:
                ui.label("No rendered report files were reported.").classes(
                    "text-sm text-amber-700"
                )
                return
            ui.label("Generated report files").classes("text-sm font-semibold")
            for format_name, file_path in sorted(rendered.items()):
                path = Path(file_path)
                if not path.is_file():
                    continue
                try:
                    url = nicegui_app.add_static_file(
                        local_file=path,
                        single_use=True,
                    )
                except Exception:  # noqa: BLE001 - link degrades to path label
                    url = None
                with ui.row().classes("w-full items-center gap-2 flex-wrap"):
                    if url is not None:
                        ui.link(path.name, target=url, new_tab=True).classes(
                            "text-sm font-semibold text-blue-700 underline"
                        ).mark(f"report-file-{format_name}")
                    else:
                        ui.label(path.name).classes("text-sm font-semibold").mark(
                            f"report-file-{format_name}"
                        )
                    size = path.stat().st_size
                    ui.label(
                        f"{size:,} bytes · {_relative_to_workspace(state, path) or path}"
                    ).classes("text-xs skrisk-mono text-slate-600")
            if getattr(artifacts, "report_json", None) is not None:
                bundle_path = Path(artifacts.report_json)
                if bundle_path.is_file():
                    ui.label(
                        f"Report bundle: {_relative_to_workspace(state, bundle_path) or bundle_path}"
                    ).classes("text-xs skrisk-mono text-slate-600")

    def _open_dialog() -> None:
        if state.last_artifacts is None:
            notify_error(
                state,
                InvalidParameterError(
                    "Run a simulation or open a saved run before exporting a report."
                ),
            )
            return
        output_input.value = _default_output()
        artifacts = state.last_artifacts
        manifest = artifacts.manifest if artifacts is not None else {}
        model_source = (
            _relative_to_workspace(state, artifacts.model_path)
            if artifacts is not None
            else None
        )
        run_summary.set_text(
            f"Source model: {model_source or 'unavailable'} · seed "
            f"{manifest.get('seed')} · nsim {manifest.get('nsim')} · "
            f"{manifest.get('sampling_method')}"
        )
        status_label.set_text("Ready to render report.")
        progress_bar.set_value(0.0)
        dialog.open()

    async def _render_handler() -> None:
        if state.last_artifacts is None:
            notify_error(
                state,
                InvalidParameterError("Run a simulation before exporting a report."),
            )
            return
        if refs.get("running"):
            return
        formats = [
            format_name
            for format_name, checkbox in refs["format_checks"].items()
            if bool(checkbox.value)
        ]
        if not formats:
            message = "Select at least one report format (HTML, PDF or DOCX)."
            status_label.set_text(f"Error: {message}")
            notify_error(state, InvalidParameterError(message))
            return
        output_dir = str(output_input.value or "").strip()
        template_value = str(template_select.value or "report")
        audience_value = str(audience_select.value or "consulting")
        if template_value == "academic" and audience_value == "consulting":
            audience_value = "academic"
        branding_preset = str(branding_select.value or "default")
        brand_file_value = str(brand_file_input.value or "").strip()
        quarto_value = str(quarto_input.value or "").strip()
        overwrite = bool(overwrite_checkbox.value)
        keep_source = bool(keep_source_checkbox.value)
        artifacts = state.last_artifacts
        with progress_lock:
            progress_state["message"] = "Preparing report export"
            progress_state["fraction"] = 0.05
        refs["running"] = True
        render_button.disable()
        status_label.set_text("Preparing report export...")
        progress_bar.set_value(0.05)
        refs["result"].clear()

        def worker() -> Any:
            return state.service.render_report(
                artifacts,
                output_dir=output_dir,
                formats=formats,
                template=template_value,
                audience=audience_value,
                branding_preset=branding_preset,
                brand_file=brand_file_value or None,
                overwrite=overwrite,
                keep_source=keep_source,
                quarto=quarto_value or None,
                progress=_progress,
            )

        task = asyncio.create_task(run.io_bound(worker))
        last_message = ""
        try:
            while not task.done():
                with progress_lock:
                    message = str(progress_state["message"])
                    fraction = float(progress_state["fraction"])
                if message != last_message:
                    status_label.set_text(message)
                    progress_bar.set_value(fraction)
                    last_message = message
                await asyncio.sleep(0.05)
            exported = await task
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            status_label.set_text(f"Error: {exc}")
            progress_bar.set_value(0.0)
            with refs["result"]:
                ui.label(f"Report export failed: {exc}").classes(
                    "text-sm font-semibold text-red-700"
                ).mark("report-error-message")
            notify_error(state, exc)
        else:
            state.last_report = exported
            progress_bar.set_value(1.0)
            formats_text = ", ".join(sorted(exported.rendered))
            relative = _relative_to_workspace(state, exported.output_dir)
            status_label.set_text(
                f"Report ready · {formats_text} · {relative or exported.output_dir}"
            ).mark if False else status_label.set_text(
                f"Report ready · {formats_text} · {relative or exported.output_dir}"
            )
            _render_result(exported)
            notify_success(state, f"Report exported: {formats_text}")
            if on_exported is not None:
                on_exported(exported)
        finally:
            refs["running"] = False
            render_button.enable()

    trigger = (
        ui.button(
            trigger_label,
            icon="description",
            on_click=_open_dialog,
        )
        .props(trigger_props)
        .mark(trigger_marker)
    )

    with ui.dialog().props("maximized=false") as dialog:
        dialog.mark("report-export-dialog")
        with ui.card().classes("skrisk-card w-full max-w-2xl"):
            ui.label("Export Quarto report").classes("text-xl font-semibold")
            ui.label(
                "Render the latest run as a professional report with Quarto. "
                "Requires Quarto on PATH (and Typst or LaTeX for PDF)."
            ).classes("text-sm text-slate-600")
            run_summary = ui.label("").classes("text-xs skrisk-mono text-slate-600")
            output_input = (
                ui.input("Report output directory", value=_default_output())
                .props("outlined dense id=report-output-dir")
                .classes("w-full")
                .mark("report-output-dir")
            )
            with ui.row().classes("w-full gap-3 flex-wrap items-end"):
                template_select = (
                    ui.select(
                        template_labels,
                        label="Report template",
                        value="report",
                    )
                    .props("outlined dense id=report-template")
                    .mark("report-template")
                )
                audience_select = (
                    ui.select(
                        {
                            "consulting": "Consulting",
                            "technical": "Technical",
                            "academic": "Academic",
                        },
                        label="Report audience",
                        value="consulting",
                    )
                    .props("outlined dense id=report-audience")
                    .mark("report-audience")
                )
                branding_select = (
                    ui.select(
                        branding_labels,
                        label="Branding preset",
                        value="default",
                    )
                    .props("outlined dense id=report-branding")
                    .mark("report-branding")
                )
            with ui.row().classes("gap-4 items-center flex-wrap"):
                ui.label("Formats").classes("text-sm font-semibold")
                format_checks = {
                    "html": ui.checkbox("HTML", value=True)
                    .props("id=report-format-html")
                    .mark("report-format-html"),
                    "pdf": ui.checkbox("PDF", value=False)
                    .props("id=report-format-pdf")
                    .mark("report-format-pdf"),
                    "docx": ui.checkbox("DOCX", value=False)
                    .props("id=report-format-docx")
                    .mark("report-format-docx"),
                }
            brand_file_input = (
                ui.input(
                    "Brand YAML file (optional, workspace-relative)",
                    value="",
                    placeholder="branding/brand.yml",
                )
                .props("outlined dense id=report-brand-file")
                .classes("w-full")
                .mark("report-brand-file")
            )
            quarto_input = (
                ui.input(
                    "Quarto executable (optional)",
                    value="",
                    placeholder="quarto",
                )
                .props("outlined dense id=report-quarto-path")
                .classes("w-full")
                .mark("report-quarto-path")
            )
            with ui.row().classes("gap-4 items-center flex-wrap"):
                overwrite_checkbox = (
                    ui.checkbox(
                        "Overwrite existing report directory",
                        value=True,
                    )
                    .props("id=report-overwrite")
                    .mark("report-overwrite")
                )
                keep_source_checkbox = (
                    ui.checkbox(
                        "Keep Quarto source files",
                        value=False,
                    )
                    .props("id=report-keep-source")
                    .mark("report-keep-source")
                )
            with ui.column().classes("w-full gap-1 mt-2").mark("report-progress"):
                progress_bar = (
                    ui.linear_progress(value=0.0, show_value=False)
                    .classes("w-full")
                    .mark("report-progress-bar")
                )
                status_label = (
                    ui.label("Ready to render report.")
                    .classes("text-xs text-slate-600")
                    .props('aria-live="polite" id=report-progress-status')
                    .mark("report-progress-status")
                )
            result_container = (
                ui.column().classes("w-full gap-2 mt-2").mark("report-result")
            )
            with ui.row().classes("w-full justify-end gap-2 mt-2"):
                ui.button("Close", on_click=dialog.close).props("flat").mark(
                    "report-close"
                )
                render_button = (
                    ui.button(
                        "Render report",
                        icon="description",
                        on_click=lambda: _render_handler(),
                    )
                    .props("id=report-render")
                    .mark("report-render")
                )

    syncing_selects = {"active": False}

    def _sync_template_audience(*, changed: str) -> None:
        if syncing_selects["active"]:
            return
        syncing_selects["active"] = True
        try:
            if changed == "template":
                if str(template_select.value) == "academic":
                    audience_select.value = "academic"
                elif str(audience_select.value) == "academic":
                    audience_select.value = "consulting"
            else:
                if str(audience_select.value) == "academic":
                    template_select.value = "academic"
                elif str(template_select.value) == "academic":
                    template_select.value = "report"
        finally:
            syncing_selects["active"] = False

    template_select.on_value_change(
        lambda _event: _sync_template_audience(changed="template")
    )
    audience_select.on_value_change(
        lambda _event: _sync_template_audience(changed="audience")
    )

    refs.update(
        {
            "trigger": trigger,
            "dialog": dialog,
            "output": output_input,
            "template": template_select,
            "audience": audience_select,
            "branding": branding_select,
            "brand_file": brand_file_input,
            "quarto": quarto_input,
            "format_checks": format_checks,
            "overwrite": overwrite_checkbox,
            "keep_source": keep_source_checkbox,
            "progress_bar": progress_bar,
            "status": status_label,
            "result": result_container,
            "render_button": render_button,
            "run_summary": run_summary,
            "running": False,
        }
    )
    return refs
