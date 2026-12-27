"""NiceGUI Run page and interactive Results dashboard components."""

from __future__ import annotations

import asyncio
import base64
import math
from pathlib import Path
from typing import Any

from nicegui import run, ui

from ..exceptions import InvalidParameterError, SimulationCancelled
from ..services import RunProgressTracker
from ..visualization import PlotTheme
from .branding import UI_BRAND_ACCENT, UI_CHART_PALETTE
from .report_export import build_report_export_dialog
from .workspace import render_validation_panel

__all__ = ["build_run_page", "build_results_page"]

_UI_PLOT_THEME = PlotTheme(
    name="skrisk-ui",
    palette=UI_CHART_PALETTE,
    text_color=UI_BRAND_ACCENT,
)

_SAMPLER_LABELS = {
    "monte_carlo": "Monte Carlo",
    "latin_hypercube": "Latin Hypercube",
    "sobol": "Sobol (QMC)",
    "halton": "Halton (QMC)",
}

_CHART_KIND_LABELS = {
    "histogram": "Histogram",
    "density": "Density / KDE",
    "cdf": "CDF",
    "exceedance": "Exceedance (CCDF)",
}


def _relative_to_workspace(state: Any, path: Path | str | None) -> str | None:
    if path is None:
        return None
    try:
        resolved = Path(path).expanduser().resolve()
        return resolved.relative_to(state.workspace_root.resolve()).as_posix()
    except (OSError, ValueError):
        return str(path)


def _format_number(value: Any, digits: int = 4) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not math.isfinite(number):
        return "—"
    if number == 0:
        return "0"
    if abs(number) >= 1e6 or abs(number) < 1e-3:
        return f"{number:.{digits}e}"
    return f"{number:.{digits}g}"


def _parse_optional_float(text: Any, *, name: str) -> float | None:
    if text is None:
        return None
    if isinstance(text, str) and not text.strip():
        return None
    try:
        value = float(text)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(f"{name} must be a finite number.") from exc
    if not math.isfinite(value):
        raise InvalidParameterError(f"{name} must be a finite number.")
    return value


def _update_progress_elements(
    *,
    progress_bar: Any,
    progress_label: Any,
    snapshot: Any,
) -> None:
    progress_bar.set_value(max(0.0, min(1.0, float(snapshot.fraction))))
    status = str(snapshot.status or "idle")
    if snapshot.total:
        progress_label.set_text(
            f"{status.title()} · {snapshot.completed}/{snapshot.total} observations "
            f"· {snapshot.fraction * 100:.0f}% · {snapshot.message}"
        )
    else:
        progress_label.set_text(f"{status.title()} · {snapshot.message}")


def build_run_page(
    state: Any,
    *,
    page_heading: Any,
    stat_card: Any,
    notify_error: Any,
    notify_success: Any,
) -> None:
    """Build the Run page with async background execution and cancellation."""
    page_heading(
        "Run simulation",
        "Run a workspace model through the shared simulation service in a background worker.",
    )
    default_model_path = "examples/models/miller.yaml"
    default_seed: Any = 42
    default_nsim: Any = 200
    default_sampler = "monte_carlo"
    default_workers = 1
    if state.open_document is not None:
        document_path = Path(state.open_document.path)
        if state.persisted_path is not None and document_path.is_file():
            try:
                default_model_path = (
                    document_path.resolve()
                    .relative_to(state.workspace_root.resolve())
                    .as_posix()
                )
            except (OSError, ValueError):
                default_model_path = str(document_path)
            template_model = state.open_document.model
            if getattr(template_model, "seed", None) is not None:
                default_seed = template_model.seed
            if getattr(template_model, "nsim", None) is not None:
                default_nsim = template_model.nsim
            sampler = getattr(template_model, "sampler", None)
            if getattr(sampler, "method", None) is not None:
                default_sampler = str(sampler.method)
            if getattr(template_model, "workers", None) is not None:
                default_workers = int(template_model.workers)
    active_run: dict[str, Any] = {
        "tracker": None,
        "running": False,
    }
    with ui.card().classes("skrisk-card w-full max-w-4xl"):
        model_input = (
            ui.input("Model path", value=default_model_path)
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
        with ui.row().classes("w-full gap-4 flex-wrap items-start"):
            seed_input = (
                ui.number("Seed", value=default_seed, precision=0)
                .props("outlined dense")
                .mark("run-seed")
            )
            nsim_input = (
                ui.number("Simulations", value=default_nsim, min=1, precision=0)
                .props("outlined dense")
                .mark("run-nsim")
            )
            sampler_select = (
                ui.select(
                    {
                        name: _SAMPLER_LABELS.get(name, name)
                        for name in state.service.sampling_methods()
                    },
                    label="Sampler",
                    value=default_sampler,
                )
                .props("outlined dense")
                .mark("run-sampler")
            )
            chunk_input = (
                ui.number("Chunk size", value=100, min=1, precision=0)
                .props("outlined dense")
                .mark("run-chunk-size")
            )
            workers_input = (
                ui.number(
                    "Workers",
                    value=default_workers,
                    min=1,
                    precision=0,
                )
                .props("outlined dense")
                .mark("run-workers")
            )
        outputs_select = (
            ui.select(
                {},
                label="Outputs (optional)",
                value=[],
                multiple=True,
            )
            .props("outlined dense use-chips")
            .classes("w-full")
            .mark("run-outputs")
        )
        ui.label(
            "Leave outputs empty to summarize all declared outputs. "
            "Smaller chunks produce more frequent progress updates. "
            "Workers > 1 run independent chunks in parallel and keep the same "
            "deterministic result checksum as a single-process run."
        ).classes("text-xs text-slate-500")

        def refresh_output_options() -> None:
            candidate = str(model_input.value or "").strip()
            if not candidate:
                return
            try:
                outputs = state.service.model_output_names(candidate)
            except Exception:
                return
            options = {name: name for name in outputs}
            current = outputs_select.value
            selected = (
                [str(item) for item in current if str(item) in options]
                if isinstance(current, list)
                else []
            )
            outputs_select.set_options(options, value=selected)

        model_input.on("blur", lambda _event: refresh_output_options())
        refresh_output_options()

        run_validation_area = (
            ui.column().classes("w-full gap-1 mt-2").mark("run-validation")
        )
        with ui.row().classes("w-full items-center gap-2 mt-2 flex-wrap"):
            run_button = ui.button(
                "Run simulation",
                icon="play_arrow",
                on_click=lambda: run_handler(),
            ).mark("run-simulation")
            cancel_button = (
                ui.button(
                    "Cancel simulation",
                    icon="cancel",
                    on_click=lambda: cancel_handler(),
                )
                .props("outline color=negative")
                .mark("cancel-run")
            )
            cancel_button.disable()
        progress_area = ui.column().classes("w-full gap-1 mt-2").mark("run-progress")
        with progress_area:
            progress_bar = (
                ui.linear_progress(value=0.0, show_value=False)
                .props("color=primary")
                .classes("w-full")
                .mark("run-progress-bar")
            )
            progress_label = (
                ui.label("Idle")
                .classes("text-xs text-slate-600")
                .props('aria-live="polite"')
                .mark("run-progress-status")
            )
        result_area = ui.column().classes("w-full gap-3 mt-2").mark("run-result")

    def _render_run_summary(
        artifacts: Any,
        summary: Any | None = None,
    ) -> None:
        result_area.clear()
        with result_area:
            with ui.row().classes("w-full gap-4 flex-wrap"):
                stat_card(
                    "Result checksum",
                    str(artifacts.manifest.get("result_checksum")),
                    "verified",
                )
                stat_card(
                    "Simulations",
                    str(artifacts.manifest.get("nsim")),
                    "numbers",
                )
                stat_card(
                    "Sampling",
                    str(artifacts.manifest.get("sampling_method")),
                    "tune",
                )
            ui.label(f"Output directory: {artifacts.output_dir}").classes(
                "text-xs skrisk-mono"
            )
            chunking = artifacts.manifest.get("chunking") or {}
            ui.label(
                f"Model hash: {artifacts.manifest.get('model_hash')} · seed "
                f"{artifacts.manifest.get('seed')} · workers "
                f"{chunking.get('workers', 1)}"
            ).classes("text-xs skrisk-slate text-slate-500")
            if summary is not None:
                ui.label("Summary").classes("text-lg font-semibold mt-2")
                rows = [
                    {
                        "node": record.get("node"),
                        "mean": record.get("mean"),
                        "std": record.get("std"),
                        "median": record.get("median"),
                        "p05": (record.get("percentiles") or {}).get("p05"),
                        "p95": (record.get("percentiles") or {}).get("p95"),
                        "converged": record.get("converged"),
                    }
                    for record in summary.summary
                ]
                ui.table(
                    columns=[
                        {"name": "node", "label": "Output", "field": "node"},
                        {"name": "mean", "label": "Mean", "field": "mean"},
                        {"name": "std", "label": "Std", "field": "std"},
                        {"name": "median", "label": "Median", "field": "median"},
                        {"name": "p05", "label": "P05", "field": "p05"},
                        {"name": "p95", "label": "P95", "field": "p95"},
                        {
                            "name": "converged",
                            "label": "Converged",
                            "field": "converged",
                        },
                    ],
                    rows=rows,
                    row_key="node",
                    pagination=10,
                ).classes("w-full").mark("run-summary-table")
            ui.button(
                "Open results dashboard",
                icon="bar_chart",
                on_click=lambda: ui.navigate.to("/results"),
            ).mark("open-results-dashboard")

    def cancel_handler() -> None:
        tracker = active_run.get("tracker")
        if tracker is None or not active_run.get("running"):
            return
        snapshot = tracker.cancel()
        _update_progress_elements(
            progress_bar=progress_bar,
            progress_label=progress_label,
            snapshot=snapshot,
        )
        cancel_button.disable()
        progress_label.set_text(
            f"Cancelling · {snapshot.completed}/{snapshot.total} observations "
            "· waiting for the current chunk..."
        )

    async def run_handler() -> None:
        if active_run.get("running"):
            return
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
            notify_error(state, exc)
            return
        state.last_validation = report
        state.last_validation_source = candidate
        render_validation_panel(
            run_validation_area,
            report,
            source=candidate,
        )
        if not report.is_valid:
            message = "Cannot run an invalid model. Fix the validation errors first."
            state.record_notification(message)
            ui.notify(message, type="negative", multi_line=True)
            return
        try:
            seed_value = int(seed_input.value) if seed_input.value is not None else None
            nsim_value = int(nsim_input.value) if nsim_input.value is not None else None
            sampler_value = str(sampler_select.value or "monte_carlo")
            chunk_value = (
                int(chunk_input.value) if chunk_input.value is not None else 100
            )
            workers_value = (
                int(workers_input.value) if workers_input.value is not None else 1
            )
            if workers_value <= 0:
                raise ValueError("workers must be a positive integer.")
            if chunk_value <= 0:
                raise ValueError("chunk size must be a positive integer.")
            if nsim_value is not None and nsim_value <= 0:
                raise ValueError("simulations must be a positive integer.")
            output_dir = str(output_input.value or "").strip()
            selected_outputs_raw = outputs_select.value
            if isinstance(selected_outputs_raw, str):
                selected_outputs = [selected_outputs_raw]
            elif selected_outputs_raw:
                selected_outputs = [str(item) for item in selected_outputs_raw]
            else:
                selected_outputs = []
        except (TypeError, ValueError) as exc:
            notify_error(state, InvalidParameterError(str(exc)))
            return

        tracker = RunProgressTracker()
        tracker.start()
        active_run["tracker"] = tracker
        active_run["running"] = True
        run_button.disable()
        cancel_button.enable()
        result_area.clear()
        _update_progress_elements(
            progress_bar=progress_bar,
            progress_label=progress_label,
            snapshot=tracker.snapshot(),
        )

        def worker() -> Any:
            return state.service.run_model(
                candidate,
                output_dir=output_dir,
                seed=seed_value,
                nsim=nsim_value,
                sampler=sampler_value,
                chunk_size=chunk_value,
                workers=workers_value,
                progress=tracker.callback,
            )

        task = asyncio.create_task(run.io_bound(worker))
        last_snapshot: Any | None = None
        try:
            while not task.done():
                snapshot = tracker.snapshot()
                if snapshot != last_snapshot:
                    _update_progress_elements(
                        progress_bar=progress_bar,
                        progress_label=progress_label,
                        snapshot=snapshot,
                    )
                    last_snapshot = snapshot
                await asyncio.sleep(0.05)
            artifacts = await task
        except SimulationCancelled as exc:
            snapshot = tracker.mark_cancelled(str(exc))
            _update_progress_elements(
                progress_bar=progress_bar,
                progress_label=progress_label,
                snapshot=snapshot,
            )
            progress_label.set_text(f"Simulation cancelled · {exc}")
            state.record_notification("Simulation cancelled")
            ui.notify("Simulation cancelled", type="warning", multi_line=True)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            snapshot = tracker.mark_failed(str(exc))
            _update_progress_elements(
                progress_bar=progress_bar,
                progress_label=progress_label,
                snapshot=snapshot,
            )
            progress_label.set_text(f"Error: {exc}")
            notify_error(state, exc)
        else:
            snapshot = tracker.mark_completed()
            _update_progress_elements(
                progress_bar=progress_bar,
                progress_label=progress_label,
                snapshot=snapshot,
            )
            try:
                summary = await run.io_bound(
                    state.service.summarize,
                    artifacts.result,
                    nodes=selected_outputs or None,
                    confidence_levels=(0.95,),
                    risk_tail="upper",
                    include_sensitivity=True,
                )
            except Exception as exc:  # noqa: BLE001 - UI boundary notification
                notify_error(state, exc)
                summary = None
            state.last_artifacts = artifacts
            state.last_summary = summary
            state.last_scenarios = None
            state.last_selected_outputs = tuple(
                selected_outputs
                or list(artifacts.result.output_names)
                or list(artifacts.result.keys())
            )
            notify_success(
                state,
                f"Simulation completed: {artifacts.manifest.get('result_checksum')}",
            )
            _render_run_summary(artifacts, summary)
        finally:
            active_run["running"] = False
            active_run["tracker"] = None
            run_button.enable()
            cancel_button.disable()

    if state.last_artifacts is not None:
        _render_run_summary(state.last_artifacts, state.last_summary)


def _convergence_chart_options(
    node: str,
    convergence: dict[str, Any],
) -> dict[str, Any]:
    running = list(convergence.get("running_mean") or [])
    batch = list(convergence.get("batch_means") or [])
    running_data = [
        [index, float(value)]
        for index, value in enumerate(running)
        if value is not None and math.isfinite(float(value))
    ]
    batch_data = [
        [index, float(value)]
        for index, value in enumerate(batch)
        if value is not None and math.isfinite(float(value))
    ]
    return {
        "color": list(UI_CHART_PALETTE),
        "title": {
            "text": f"Running mean convergence — {node}",
            "left": "center",
            "textStyle": {"fontSize": 13},
        },
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 24, "data": ["Running mean", "Batch means"]},
        "grid": {"left": 55, "right": 30, "top": 65, "bottom": 40},
        "xAxis": {"type": "value", "name": "Display index"},
        "yAxis": {"type": "value", "name": "Mean"},
        "series": [
            {
                "name": "Running mean",
                "type": "line",
                "showSymbol": False,
                "data": running_data,
            },
            {
                "name": "Batch means",
                "type": "scatter",
                "symbolSize": 7,
                "data": batch_data,
            },
        ],
    }


def _tornado_chart_options(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not rows:
        return None
    ordered = sorted(
        rows,
        key=lambda row: (
            -abs(float(row.get("absolute_swing") or row.get("swing") or 0.0)),
            str(row.get("factor") or ""),
        ),
    )
    categories = [str(row.get("label") or row.get("factor") or "") for row in ordered]
    lows: list[float | None] = []
    highs: list[float | None] = []
    for row in ordered:
        low = row.get("output_low")
        high = row.get("output_high")
        lows.append(
            float(low)
            if isinstance(low, (int, float)) and math.isfinite(float(low))
            else None
        )
        highs.append(
            float(high)
            if isinstance(high, (int, float)) and math.isfinite(float(high))
            else None
        )
    return {
        "color": list(UI_CHART_PALETTE),
        "title": {
            "text": "Tornado sensitivity",
            "left": "center",
            "textStyle": {"fontSize": 13},
        },
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
        "legend": {"top": 24, "data": ["Low quantile output", "High quantile output"]},
        "grid": {"left": 120, "right": 30, "top": 65, "bottom": 40},
        "xAxis": {"type": "value", "name": "Output"},
        "yAxis": {"type": "category", "data": categories},
        "series": [
            {
                "name": "Low quantile output",
                "type": "bar",
                "data": lows,
            },
            {
                "name": "High quantile output",
                "type": "bar",
                "data": highs,
            },
        ],
    }


def _scenario_chart_options(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not records:
        return None
    scenarios: list[str] = []
    nodes: list[str] = []
    for record in records:
        scenario = str(record.get("scenario") or "")
        node = str(record.get("node") or "")
        if scenario and scenario not in scenarios:
            scenarios.append(scenario)
        if node and node not in nodes:
            nodes.append(node)
    if not scenarios or not nodes:
        return None
    lookup: dict[tuple[str, str], float | None] = {}
    for record in records:
        scenario = str(record.get("scenario") or "")
        node = str(record.get("node") or "")
        mean = record.get("mean")
        lookup[(scenario, node)] = (
            float(mean)
            if isinstance(mean, (int, float)) and math.isfinite(float(mean))
            else None
        )
    series = [
        {
            "name": node,
            "type": "bar",
            "data": [lookup.get((scenario, node)) for scenario in scenarios],
        }
        for node in nodes
    ]
    return {
        "color": list(UI_CHART_PALETTE),
        "title": {
            "text": "Scenario comparison — mean output",
            "left": "center",
            "textStyle": {"fontSize": 13},
        },
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 24, "data": nodes},
        "grid": {"left": 55, "right": 30, "top": 65, "bottom": 50},
        "xAxis": {"type": "category", "data": scenarios},
        "yAxis": {"type": "value", "name": "Mean"},
        "series": series,
    }


def build_results_page(
    state: Any,
    *,
    page_heading: Any,
    stat_card: Any,
    notify_error: Any,
    notify_success: Any,
) -> None:
    """Build the interactive results dashboard and saved-run reopening flows."""
    page_heading(
        "Results dashboard",
        "Summary, uncertainty and convergence diagnostics, distribution charts, risk/stoplight tables, sensitivity/tornado views, scenario comparison and CSV/PNG exports.",
    )

    run_state: dict[str, Any] = {
        "generation": 0,
        "dashboard": None,
        "chart": None,
    }
    dashboard_ui: dict[str, Any] = {}

    with ui.card().classes("skrisk-card w-full"):
        ui.label("Saved runs").classes("text-xl font-semibold")
        ui.label(
            "Open a persisted run directory in the workspace to reopen its "
            "results and manifest without re-running the simulation."
        ).classes("text-sm text-slate-500")
        with ui.row().classes("w-full items-end gap-2 flex-wrap"):
            run_dir_input = (
                ui.input("Run directory (workspace-relative)", value="runs/ui-run")
                .props("outlined dense")
                .classes("grow min-w-64")
                .mark("open-run-dir")
            )
            ui.button(
                "Open saved run",
                icon="folder_open",
                on_click=lambda: open_saved_run_handler(),
            ).mark("open-run")
        saved_status_label = (
            ui.label("").classes("text-xs text-slate-500").mark("saved-runs-status")
        )
        saved_runs_container = (
            ui.column().classes("w-full gap-1 mt-2").mark("saved-runs")
        )

    results_root = ui.column().classes("w-full gap-3").mark("results-summary")

    def _summary_row(record: dict[str, Any]) -> dict[str, Any]:
        percentiles = (
            record.get("percentiles")
            if isinstance(record.get("percentiles"), dict)
            else {}
        )
        return {
            "node": record.get("node"),
            "mean": record.get("mean"),
            "std": record.get("std"),
            "mean_std_error": record.get("mean_std_error"),
            "mean_ci_lower": record.get("mean_ci_lower"),
            "mean_ci_upper": record.get("mean_ci_upper"),
            "median": record.get("median"),
            "median_ci_lower": record.get("median_ci_lower"),
            "median_ci_upper": record.get("median_ci_upper"),
            "p05": percentiles.get("p05"),
            "p95": percentiles.get("p95"),
            "ess": record.get("effective_sample_size"),
            "converged": record.get("converged"),
        }

    def _risk_row(record: dict[str, Any]) -> dict[str, Any]:
        var_value = record.get("var_95")
        if var_value is None:
            for key, value in record.items():
                if key.startswith("var_"):
                    var_value = value
                    break
        cvar_value = record.get("cvar_95")
        if cvar_value is None:
            for key, value in record.items():
                if key.startswith("cvar_"):
                    cvar_value = value
                    break
        return {
            "node": record.get("node"),
            "tail": record.get("tail"),
            "mean": record.get("mean"),
            "std": record.get("std"),
            "var": var_value,
            "cvar": cvar_value,
        }

    def _render_scenario_results() -> None:
        container = dashboard_ui.get("scenario_results")
        status_label = dashboard_ui.get("scenario_status")
        if container is None:
            return
        container.clear()
        scenarios = state.last_scenarios
        if scenarios is None:
            if status_label is not None:
                status_label.set_text(
                    "Run declared scenarios on the model to compare outcomes."
                )
            with container:
                ui.label("No scenario comparison loaded for this run yet.").classes(
                    "text-xs text-slate-500"
                )
            return
        records = scenarios.payload.get("summary") or []
        if status_label is not None:
            status_label.set_text(
                f"Compared {len(scenarios.comparison.scenario_names)} scenario(s)."
            )
        with container:
            if not records:
                ui.label("Scenario comparison returned no records.").classes(
                    "text-sm text-slate-500"
                )
                return
            rows = [
                {
                    "_key": f"{record.get('scenario')}:{record.get('node')}",
                    "scenario": record.get("scenario"),
                    "node": record.get("node"),
                    "mean": record.get("mean"),
                    "std": record.get("std"),
                    "median": record.get("median"),
                    "p05": record.get("p05"),
                    "p95": record.get("p95"),
                    "converged": record.get("converged"),
                    "weight": record.get("weight"),
                }
                for record in records
            ]
            ui.table(
                columns=[
                    {"name": "scenario", "label": "Scenario", "field": "scenario"},
                    {"name": "node", "label": "Output", "field": "node"},
                    {"name": "mean", "label": "Mean", "field": "mean"},
                    {"name": "std", "label": "Std", "field": "std"},
                    {"name": "median", "label": "Median", "field": "median"},
                    {"name": "p05", "label": "P05", "field": "p05"},
                    {"name": "p95", "label": "P95", "field": "p95"},
                    {"name": "converged", "label": "Converged", "field": "converged"},
                    {"name": "weight", "label": "Weight", "field": "weight"},
                ],
                rows=rows,
                row_key="_key",
                pagination=10,
            ).classes("w-full").mark("scenario-table")
            options = _scenario_chart_options(records)
            if options is not None:
                ui.echart(options).classes("w-full h-72").mark("scenario-chart")

    async def run_scenario_handler() -> None:
        if state.last_artifacts is None:
            notify_error(
                state,
                InvalidParameterError("Run a simulation first."),
            )
            return
        refs = dashboard_ui
        model_path = str(refs.get("scenario_model").value or "").strip()
        if not model_path:
            notify_error(
                state,
                InvalidParameterError("Enter a workspace model path for scenarios."),
            )
            return
        manifest = state.last_artifacts.manifest
        status_label = refs.get("scenario_status")
        if status_label is not None:
            status_label.set_text(
                "Running scenario comparison in a background worker..."
            )
        try:
            scenario_artifacts = await run.io_bound(
                state.service.compare_scenarios,
                model_path,
                seed=manifest.get("seed"),
                nsim=manifest.get("nsim"),
                sampler=manifest.get("sampling_method"),
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            if status_label is not None:
                status_label.set_text(f"Error: {exc}")
            notify_error(state, exc)
            return
        state.last_scenarios = scenario_artifacts
        _render_scenario_results()

    async def export_dashboard_handler() -> None:
        if state.last_artifacts is None or not dashboard_ui:
            notify_error(state, InvalidParameterError("Run a simulation first."))
            return
        refs = dashboard_ui
        output_dir = str(refs["export_dir"].value or "").strip()
        try:
            threshold = _parse_optional_float(
                refs["threshold"].value,
                name="Exceedance threshold",
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        selected_outputs = tuple(
            str(name)
            for name in (
                state.last_artifacts.result.output_names
                or state.last_artifacts.result.keys()
            )
        )
        refs["status"].set_text("Exporting dashboard CSV/PNG artifacts in a worker...")
        try:
            exported = await run.io_bound(
                state.service.export_result_dashboard,
                state.last_artifacts,
                output_dir,
                outputs=selected_outputs,
                selected_output=str(refs["output"].value or ""),
                chart_kind=str(refs["chart_kind"].value or "histogram"),
                threshold=threshold,
                stoplight_thresholds=refs["stoplight_thresholds"].value,
                theme=_UI_PLOT_THEME,
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            refs["status"].set_text(f"Export error: {exc}")
            notify_error(state, exc)
            return
        relative = _relative_to_workspace(state, exported.output_dir) or str(
            exported.output_dir
        )
        message = f"Exported {len(exported.files)} dashboard files to {relative}"
        notify_success(state, message)
        refs["status"].set_text(message)
        files_container = refs.get("export_files")
        if files_container is not None:
            files_container.clear()
            with files_container:
                for name in sorted(exported.files):
                    ui.label(
                        f"{name} · {exported.files[name].stat().st_size} bytes"
                    ).classes("text-xs skrisk-mono")

    async def download_summary_csv_handler() -> None:
        if state.last_artifacts is None or not dashboard_ui:
            notify_error(state, InvalidParameterError("Run a simulation first."))
            return
        refs = dashboard_ui
        artifacts = state.last_artifacts
        selected_outputs = tuple(
            str(name)
            for name in (artifacts.result.output_names or artifacts.result.keys())
        )
        try:
            csv_text = await run.io_bound(
                state.service.result_dashboard_csv,
                artifacts,
                "summary",
                outputs=selected_outputs,
                selected_output=str(refs["output"].value or ""),
                stoplight_thresholds=refs["stoplight_thresholds"].value,
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        ui.download(csv_text.encode("utf-8"), "dashboard-summary.csv")
        notify_success(state, "Downloaded dashboard-summary.csv")

    async def download_chart_png_handler() -> None:
        if state.last_artifacts is None or not dashboard_ui:
            notify_error(state, InvalidParameterError("Run a simulation first."))
            return
        refs = dashboard_ui
        artifacts = state.last_artifacts
        try:
            threshold = _parse_optional_float(
                refs["threshold"].value,
                name="Exceedance threshold",
            )
            chart = run_state.get("chart")
            selected_output = str(refs["output"].value or "")
            kind = str(refs["chart_kind"].value or "histogram")
            if (
                chart is None
                or chart.node != selected_output
                or chart.kind != kind
                or chart.threshold != threshold
            ):
                chart = await run.io_bound(
                    state.service.build_result_chart,
                    artifacts,
                    selected_output,
                    kind,
                    threshold=threshold,
                    theme=_UI_PLOT_THEME,
                )
                run_state["chart"] = chart
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        ui.download(chart.png_bytes, chart.filename)
        notify_success(state, f"Downloaded {chart.filename}")

    def _render_dashboard_content() -> None:
        container = dashboard_ui.get("content")
        if container is None:
            return
        container.clear()
        dashboard = run_state.get("dashboard")
        chart = run_state.get("chart")
        if dashboard is None or chart is None:
            with container:
                ui.label("Computing dashboard data...").classes(
                    "text-sm text-slate-500"
                )
            return
        selected_output = dashboard.selected_output or (
            dashboard.outputs[0] if dashboard.outputs else None
        )
        with container:
            with ui.row().classes("w-full gap-4 flex-wrap"):
                stat_card(
                    "Model hash",
                    str(dashboard.manifest.get("model_hash")),
                    "fingerprint",
                )
                stat_card(
                    "Result checksum",
                    str(dashboard.manifest.get("result_checksum")),
                    "verified",
                )
                stat_card(
                    "Run",
                    f"seed {dashboard.manifest.get('seed')} · "
                    f"nsim {dashboard.manifest.get('nsim')} · "
                    f"{dashboard.manifest.get('sampling_method')}",
                    "play_circle",
                )
            model_info = dashboard.manifest.get("model")
            if not isinstance(model_info, dict):
                model_info = {}
            model_path_display = model_info.get("path")
            if state.last_artifacts is not None:
                relative_model = _relative_to_workspace(
                    state, state.last_artifacts.model_path
                )
                if relative_model and (state.workspace_root / relative_model).is_file():
                    model_path_display = relative_model
            ui.label(
                f"Model version: {model_info.get('hash')} · path: {model_path_display}"
            ).classes("text-xs skrisk-mono")
            if state.last_artifacts is not None:
                ui.label(
                    f"Output directory: {_relative_to_workspace(state, state.last_artifacts.output_dir) or state.last_artifacts.output_dir}"
                ).classes("text-xs skrisk-mono")

            ui.label("Summary statistics with uncertainty diagnostics").classes(
                "text-xl font-semibold mt-2"
            )
            summary_rows = [_summary_row(record) for record in dashboard.summary]
            ui.table(
                columns=[
                    {"name": "node", "label": "Output", "field": "node"},
                    {"name": "mean", "label": "Mean", "field": "mean"},
                    {"name": "std", "label": "Std", "field": "std"},
                    {
                        "name": "mean_std_error",
                        "label": "Mean SE",
                        "field": "mean_std_error",
                    },
                    {
                        "name": "mean_ci_lower",
                        "label": "Mean CI low",
                        "field": "mean_ci_lower",
                    },
                    {
                        "name": "mean_ci_upper",
                        "label": "Mean CI high",
                        "field": "mean_ci_upper",
                    },
                    {"name": "median", "label": "Median", "field": "median"},
                    {
                        "name": "median_ci_lower",
                        "label": "Median CI low",
                        "field": "median_ci_lower",
                    },
                    {
                        "name": "median_ci_upper",
                        "label": "Median CI high",
                        "field": "median_ci_upper",
                    },
                    {"name": "p05", "label": "P05", "field": "p05"},
                    {"name": "p95", "label": "P95", "field": "p95"},
                    {"name": "ess", "label": "ESS", "field": "ess"},
                    {"name": "converged", "label": "Converged", "field": "converged"},
                ],
                rows=summary_rows,
                row_key="node",
                pagination=10,
            ).classes("w-full").mark("summary-table")
            for warning in dashboard.warnings:
                ui.label(f"Warning: {warning}").classes("text-xs text-amber-700").mark(
                    "dashboard-warning"
                )

            ui.label("Convergence view").classes("text-xl font-semibold mt-2")
            convergence_records = [
                record
                for record in dashboard.convergence
                if record.get("node") == selected_output
            ] or list(dashboard.convergence)
            if convergence_records:
                convergence = convergence_records[0]
                ui.label(
                    f"Convergence for {selected_output}: converged="
                    f"{_format_number(convergence.get('converged'))} · ESS="
                    f"{_format_number(convergence.get('effective_sample_size'))} · "
                    f"relative CI half-width="
                    f"{_format_number(convergence.get('relative_ci_half_width'))} · "
                    f"tolerance="
                    f"{_format_number(convergence.get('tolerance'))}"
                ).classes("text-sm text-slate-600").mark("convergence-summary")
                if convergence.get("converged") is False:
                    ui.label(
                        "Convergence target not yet met; consider increasing nsim."
                    ).classes("text-xs text-amber-700").mark("convergence-warning")
                ui.echart(
                    _convergence_chart_options(selected_output or "", convergence)
                ).classes("w-full h-72").mark("convergence-chart")
            else:
                ui.label("No convergence diagnostics available.").classes(
                    "text-sm text-slate-500"
                )

            ui.label("Distribution charts").classes("text-xl font-semibold mt-2")
            caption = f"{chart.kind} chart for {chart.node}"
            if chart.threshold is not None:
                caption += f" (threshold {chart.threshold:g})"
            ui.label(caption).classes("text-sm text-slate-600").mark(
                "distribution-chart-caption"
            )
            encoded = base64.b64encode(chart.png_bytes).decode("ascii")
            ui.image(f"data:image/png;base64,{encoded}").classes(
                "w-full max-w-3xl"
            ).mark("distribution-chart")

            ui.label("Risk metrics and stoplight").classes("text-xl font-semibold mt-2")
            risk_rows = [_risk_row(record) for record in dashboard.risk_metrics]
            ui.table(
                columns=[
                    {"name": "node", "label": "Output", "field": "node"},
                    {"name": "tail", "label": "Tail", "field": "tail"},
                    {"name": "mean", "label": "Mean", "field": "mean"},
                    {"name": "std", "label": "Std", "field": "std"},
                    {"name": "var", "label": "VaR", "field": "var"},
                    {"name": "cvar", "label": "CVaR", "field": "cvar"},
                ],
                rows=risk_rows,
                row_key="node",
                pagination=10,
            ).classes("w-full").mark("risk-table")
            threshold_text = ", ".join(
                _format_number(value) for value in dashboard.stoplight_thresholds
            )
            ui.label(f"Stoplight thresholds: {threshold_text}").classes(
                "text-xs text-slate-500"
            ).mark("stoplight-thresholds")
            stoplight_rows = [
                {
                    "_key": f"{record.get('node')}:{record.get('band')}",
                    "node": record.get("node"),
                    "tail": record.get("tail"),
                    "band": record.get("band"),
                    "lower": record.get("lower"),
                    "upper": record.get("upper"),
                    "probability": record.get("probability"),
                    "percentage": record.get("percentage"),
                }
                for record in dashboard.stoplight
            ]
            ui.table(
                columns=[
                    {"name": "node", "label": "Output", "field": "node"},
                    {"name": "tail", "label": "Tail", "field": "tail"},
                    {"name": "band", "label": "Band", "field": "band"},
                    {"name": "lower", "label": "Lower", "field": "lower"},
                    {"name": "upper", "label": "Upper", "field": "upper"},
                    {
                        "name": "probability",
                        "label": "Probability",
                        "field": "probability",
                    },
                    {"name": "percentage", "label": "%", "field": "percentage"},
                ],
                rows=stoplight_rows,
                row_key="_key",
                pagination=10,
            ).classes("w-full").mark("stoplight-table")

            ui.label("Sensitivity drivers and tornado").classes(
                "text-xl font-semibold mt-2"
            )
            sensitivity_records = [
                record
                for record in dashboard.sensitivity
                if record.get("output") == selected_output
            ] or list(dashboard.sensitivity)
            sensitivity_rows = [
                {
                    "_key": f"{record.get('output')}:{record.get('factor')}",
                    "factor": record.get("factor"),
                    "output": record.get("output"),
                    "role": record.get("role"),
                    "spearman": record.get("spearman"),
                    "pearson": record.get("pearson"),
                    "src": record.get("src"),
                    "contribution_to_variance": record.get("contribution_to_variance"),
                    "conditional_expectation_swing": record.get(
                        "conditional_expectation_swing"
                    ),
                }
                for record in sensitivity_records
            ]
            ui.table(
                columns=[
                    {"name": "factor", "label": "Factor", "field": "factor"},
                    {"name": "output", "label": "Output", "field": "output"},
                    {"name": "role", "label": "Role", "field": "role"},
                    {"name": "spearman", "label": "Spearman", "field": "spearman"},
                    {"name": "pearson", "label": "Pearson", "field": "pearson"},
                    {"name": "src", "label": "SRC", "field": "src"},
                    {
                        "name": "contribution_to_variance",
                        "label": "Variance contribution",
                        "field": "contribution_to_variance",
                    },
                    {
                        "name": "conditional_expectation_swing",
                        "label": "Conditional swing",
                        "field": "conditional_expectation_swing",
                    },
                ],
                rows=sensitivity_rows,
                row_key="_key",
                pagination=10,
            ).classes("w-full").mark("sensitivity-table")
            tornado_records = [
                record
                for record in dashboard.tornado
                if record.get("output") == selected_output
            ] or list(dashboard.tornado)
            tornado_rows = [
                {
                    "_key": f"{record.get('output')}:{record.get('factor')}",
                    "factor": record.get("factor"),
                    "output": record.get("output"),
                    "output_low": record.get("output_low"),
                    "output_high": record.get("output_high"),
                    "swing": record.get("swing"),
                    "absolute_swing": record.get("absolute_swing"),
                }
                for record in tornado_records
            ]
            ui.table(
                columns=[
                    {"name": "factor", "label": "Factor", "field": "factor"},
                    {"name": "output", "label": "Output", "field": "output"},
                    {
                        "name": "output_low",
                        "label": "Low output",
                        "field": "output_low",
                    },
                    {
                        "name": "output_high",
                        "label": "High output",
                        "field": "output_high",
                    },
                    {"name": "swing", "label": "Swing", "field": "swing"},
                    {
                        "name": "absolute_swing",
                        "label": "Abs swing",
                        "field": "absolute_swing",
                    },
                ],
                rows=tornado_rows,
                row_key="_key",
                pagination=10,
            ).classes("w-full").mark("tornado-table")
            tornado_options = _tornado_chart_options(tornado_records)
            if tornado_options is not None:
                ui.echart(tornado_options).classes("w-full h-72").mark("tornado-chart")

    async def refresh_dashboard(*, tables: bool, chart: bool) -> None:
        refs = dashboard_ui
        if not refs or state.last_artifacts is None:
            return
        run_state["generation"] += 1
        generation = run_state["generation"]
        refs["status"].set_text("Computing dashboard in a background worker...")
        artifacts = state.last_artifacts
        output_value = str(refs["output"].value or "")
        kind_value = str(refs["chart_kind"].value or "histogram")
        selected_outputs = tuple(
            str(name)
            for name in (artifacts.result.output_names or artifacts.result.keys())
            if str(name) in artifacts.result
        )
        try:
            threshold = _parse_optional_float(
                refs["threshold"].value,
                name="Exceedance threshold",
            )
            if tables:
                dashboard = await run.io_bound(
                    state.service.build_result_dashboard,
                    artifacts,
                    outputs=selected_outputs,
                    selected_output=output_value or None,
                    stoplight_thresholds=refs["stoplight_thresholds"].value,
                )
                if generation != run_state["generation"] or not dashboard_ui:
                    return
                run_state["dashboard"] = dashboard
            if chart:
                chart_result = await run.io_bound(
                    state.service.build_result_chart,
                    artifacts,
                    output_value or selected_outputs[0],
                    kind_value,
                    threshold=threshold,
                    theme=_UI_PLOT_THEME,
                )
                if generation != run_state["generation"] or not dashboard_ui:
                    return
                run_state["chart"] = chart_result
            if not dashboard_ui:
                return
            _render_dashboard_content()
            dashboard_ui["status"].set_text("Dashboard ready.")
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            if dashboard_ui:
                dashboard_ui["status"].set_text(f"Error: {exc}")
            notify_error(state, exc)

    async def initial_dashboard_load() -> None:
        await refresh_dashboard(tables=True, chart=True)

    def render_current_dashboard() -> None:
        results_root.clear()
        dashboard_ui.clear()
        run_state["dashboard"] = None
        run_state["chart"] = None
        if state.last_artifacts is None:
            with results_root:
                ui.label(
                    "No run yet. Open the Run page to simulate a workspace model."
                ).classes("text-sm text-slate-500")
                ui.button(
                    "Go to Run",
                    icon="play_arrow",
                    on_click=lambda: ui.navigate.to("/run"),
                )
            return
        artifacts = state.last_artifacts
        result = artifacts.result
        available_outputs = tuple(
            str(name) for name in (result.output_names or result.keys())
        )
        preferred_outputs = [
            name
            for name in (state.last_selected_outputs or ())
            if name in available_outputs
        ]
        selected_outputs = list(available_outputs) or preferred_outputs
        default_output = (
            preferred_outputs[0]
            if preferred_outputs
            else (selected_outputs[0] if selected_outputs else None)
        )
        default_export_dir = (
            f"{_relative_to_workspace(state, artifacts.output_dir)}/dashboard-export"
            if _relative_to_workspace(state, artifacts.output_dir)
            else "exports/dashboard"
        )
        drain = _relative_to_workspace(state, artifacts.model_path)
        if not drain or not (state.workspace_root / drain).is_file():
            fallback_model = "examples/models/miller.yaml"
            drain = (
                fallback_model
                if (state.workspace_root / fallback_model).is_file()
                else ""
            )
        with results_root:
            with ui.card().classes("skrisk-card w-full"):
                ui.label("Dashboard controls").classes("text-lg font-semibold")
                with ui.row().classes("w-full gap-3 items-end flex-wrap"):
                    output_select = (
                        ui.select(
                            {name: name for name in selected_outputs},
                            label="Output",
                            value=default_output,
                        )
                        .props("outlined dense")
                        .mark("dashboard-output")
                    )
                    chart_kind_select = (
                        ui.select(
                            _CHART_KIND_LABELS,
                            label="Distribution chart",
                            value="histogram",
                        )
                        .props("outlined dense")
                        .mark("dashboard-chart-kind")
                    )
                    threshold_input = (
                        ui.input("Exceedance threshold (optional)", value="")
                        .props("outlined dense")
                        .mark("dashboard-threshold")
                    )
                    stoplight_input = (
                        ui.input(
                            "Stoplight thresholds (comma-separated, optional)",
                            value="",
                        )
                        .props("outlined dense")
                        .mark("dashboard-stoplight-thresholds")
                    )
                with ui.row().classes("w-full gap-3 items-end flex-wrap"):
                    export_dir_input = (
                        ui.input(
                            "Dashboard export directory",
                            value=default_export_dir,
                        )
                        .props("outlined dense")
                        .classes("grow min-w-64")
                        .mark("dashboard-export-dir")
                    )
                    ui.button(
                        "Export dashboard CSV/PNG",
                        icon="download",
                        on_click=lambda: export_dashboard_handler(),
                    ).mark("export-dashboard")
                    ui.button(
                        "Download summary CSV",
                        icon="table_view",
                        on_click=lambda: download_summary_csv_handler(),
                    ).props("flat dense").mark("download-summary-csv")
                    ui.button(
                        "Download chart PNG",
                        icon="image",
                        on_click=lambda: download_chart_png_handler(),
                    ).props("flat dense").mark("download-chart-png")
                    build_report_export_dialog(
                        state,
                        notify_error=notify_error,
                        notify_success=notify_success,
                        trigger_label="Export report",
                        trigger_marker="export-report",
                        trigger_props="outline",
                    )
                dashboard_status_label = (
                    ui.label("Computing dashboard...")
                    .classes("text-xs text-slate-500")
                    .props('aria-live="polite"')
                    .mark("dashboard-status")
                )
                export_files_container = (
                    ui.column().classes("w-full gap-1").mark("dashboard-export-files")
                )
            dashboard_content = (
                ui.column().classes("w-full gap-3").mark("dashboard-content")
            )
            with ui.card().classes("skrisk-card w-full"):
                ui.label("Scenario comparison").classes("text-xl font-semibold")
                ui.label(
                    "Run the model's declared scenarios from the matching model "
                    "version and compare outputs in a table and chart."
                ).classes("text-sm text-slate-500")
                with ui.row().classes("w-full items-end gap-2 flex-wrap"):
                    scenario_model_input = (
                        ui.input("Scenario model path", value=drain)
                        .props("outlined dense")
                        .classes("grow min-w-64")
                        .mark("scenario-model-path")
                    )
                    ui.button(
                        "Run scenario comparison",
                        icon="compare_arrows",
                        on_click=lambda: run_scenario_handler(),
                    ).mark("run-scenario-comparison")
                scenario_status = (
                    ui.label("Run declared scenarios on the model to compare outcomes.")
                    .classes("text-xs text-slate-500")
                    .mark("scenario-status")
                )
                scenario_results = (
                    ui.column().classes("w-full gap-2").mark("scenario-results")
                )
        dashboard_ui.update(
            {
                "output": output_select,
                "chart_kind": chart_kind_select,
                "threshold": threshold_input,
                "stoplight_thresholds": stoplight_input,
                "export_dir": export_dir_input,
                "status": dashboard_status_label,
                "content": dashboard_content,
                "export_files": export_files_container,
                "scenario_model": scenario_model_input,
                "scenario_status": scenario_status,
                "scenario_results": scenario_results,
            }
        )
        output_select.on_value_change(
            lambda _event: refresh_dashboard(tables=True, chart=True)
        )
        chart_kind_select.on_value_change(
            lambda _event: refresh_dashboard(tables=False, chart=True)
        )
        threshold_input.on_value_change(
            lambda _event: refresh_dashboard(tables=False, chart=True)
        )
        stoplight_input.on_value_change(
            lambda _event: refresh_dashboard(tables=True, chart=False)
        )
        _render_scenario_results()
        ui.timer(0.01, initial_dashboard_load, once=True)

    async def open_saved_run_handler(path_value: Any = None) -> None:
        candidate = str(
            path_value if path_value is not None else run_dir_input.value or ""
        ).strip()
        if not candidate:
            notify_error(
                state,
                InvalidParameterError("Enter a saved run directory to open."),
            )
            return
        saved_status_label.set_text(f"Opening saved run {candidate}...")
        try:
            artifacts = await run.io_bound(state.service.open_run, candidate)
            summary = await run.io_bound(
                state.service.summarize,
                artifacts.result,
                include_sensitivity=True,
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            saved_status_label.set_text(f"Error: {exc}")
            notify_error(state, exc)
            return
        state.last_artifacts = artifacts
        state.last_summary = summary
        state.last_scenarios = None
        state.last_selected_outputs = tuple(
            artifacts.result.output_names or artifacts.result.keys()
        )
        saved_status_label.set_text(f"Opened saved run: {candidate}")
        notify_success(state, f"Opened saved run: {candidate}")
        refresh_saved_runs()
        render_current_dashboard()

    def refresh_saved_runs() -> tuple[Any, ...]:
        saved_runs_container.clear()
        try:
            entries = state.service.list_workspace_runs(limit=10)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            with saved_runs_container:
                ui.label(f"Could not list saved runs: {exc}").classes(
                    "text-sm text-red-700"
                )
            return ()
        with saved_runs_container:
            if not entries:
                ui.label("No saved runs found in the workspace.").classes(
                    "text-xs text-slate-500"
                )
            for index, entry in enumerate(entries):
                parts = [entry.relative_path]
                if entry.title:
                    parts.append(entry.title)
                if entry.seed is not None:
                    parts.append(f"seed {entry.seed}")
                if entry.nsim is not None:
                    parts.append(f"nsim {entry.nsim}")
                if entry.model_hash:
                    parts.append(f"model {entry.model_hash[:12]}")
                ui.button(
                    " · ".join(parts),
                    icon="folder_open",
                    on_click=lambda path=entry.relative_path: open_saved_run_handler(
                        path
                    ),
                ).props("flat align=left no-caps dense").classes("w-full text-xs").mark(
                    f"saved-run-{index}"
                )
        return entries

    initial_entries = refresh_saved_runs()
    if initial_entries:
        run_dir_input.value = initial_entries[0].relative_path
    render_current_dashboard()
