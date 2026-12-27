"""NiceGUI workspace components for opening, editing and saving YAML models."""

from __future__ import annotations

import json
import math
import numbers
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from nicegui import run, ui

from ..exceptions import InvalidParameterError
from ..services import (
    ModelEditHistory,
    format_model_node_value,
    metadata_editor_fields,
    model_settings_fields,
    parse_model_node_value,
)
from .branding import UI_CHART_PALETTE
from .dag_canvas import DagCanvas

__all__ = ["build_model_workspace", "render_validation_panel"]

_SAMPLER_LABELS = {
    "monte_carlo": "Monte Carlo",
    "latin_hypercube": "Latin Hypercube",
    "sobol": "Sobol (QMC)",
    "halton": "Halton (QMC)",
}

_METADATA_FIELD_NAMES = (
    "title",
    "description",
    "authors",
    "assumptions",
    "citations",
)


def format_validation_issue(issue: Any) -> str:
    """Format one validation issue with severity, node, path and message."""
    text = f"{str(issue.severity or 'error').title()} [{issue.code}]"
    if issue.node:
        text += f" · node {issue.node}"
    if issue.path:
        text += f" · {issue.path}"
    text += f": {issue}"
    return text


def render_validation_panel(
    container: Any,
    report: Any | None,
    *,
    source: str | None = None,
    error_message: str | None = None,
    placeholder: str | None = None,
) -> None:
    """Render a validation status card and node-level issues into a container."""
    container.clear()
    with container:
        if error_message is not None:
            ui.label("Validation error").classes("text-lg font-semibold text-red-700")
            if source:
                ui.label(f"Source: {source}").classes("text-xs skrisk-mono")
            ui.label(str(error_message)).classes("text-sm text-red-700")
            return
        if report is None:
            if placeholder:
                ui.label(placeholder).classes("text-sm text-slate-500")
            return
        has_errors = bool(report.errors)
        has_warnings = bool(report.warnings)
        if report.is_valid:
            ui.label("Valid model").classes("text-lg font-semibold text-green-700")
        else:
            ui.label("Invalid model").classes("text-lg font-semibold text-red-700")
        if source:
            ui.label(f"Source: {source}").classes("text-xs skrisk-mono")
        summary = f"{len(report.errors)} error(s) · {len(report.warnings)} warning(s)"
        ui.label(summary).classes("text-xs text-slate-500")
        for issue in report.errors:
            ui.label("Error: " + format_validation_issue(issue)).classes(
                "text-sm text-red-700"
            )
        for issue in report.warnings:
            ui.label("Warning: " + format_validation_issue(issue)).classes(
                "text-sm text-amber-700"
            )
        if not has_errors and not has_warnings:
            ui.label("No validation errors or warnings.").classes(
                "text-sm text-slate-500"
            )


def _duplicate_filename(relative_path: str) -> str:
    path = Path(relative_path)
    return f"{path.stem}-copy{path.suffix or '.yaml'}"


def build_model_workspace(
    state: Any,
    *,
    page_heading: Callable[[str, str], None],
    stat_card: Callable[[str, str, str], None],
    notify_error: Callable[[Any, Exception], None],
    notify_success: Callable[[Any, str], None],
    confirm_unsaved: Callable[..., None],
) -> None:
    """Build the model workspace page: files, templates, upload and editor."""
    page_heading(
        "Model workspace",
        "Create, open, import, validate and save portable YAML models inside the workspace.",
    )
    updating = {"active": False}
    fit_state: dict[str, Any] = {
        "data": None,
        "filename": None,
        "inspection": None,
        "artifacts": None,
        "node_name_custom": False,
        "updating_name": False,
    }
    correlation_state: dict[str, Any] = {
        "group_index": None,
        "nodes": [],
        "matrix": [],
        "updating": False,
        "touched": False,
    }
    scenario_state: dict[str, Any] = {
        "original_name": None,
    }

    def _graph_select_handler(name: str) -> None:
        select_node_handler(name)

    async def _upload_dispatch(event: Any) -> None:
        await upload_handler(event)

    async def _fit_upload_dispatch(event: Any) -> None:
        await fit_upload_handler(event)

    async def _fit_run_dispatch(_event: Any = None) -> None:
        await fit_run_handler()

    def download_dag_handler(format_name: str) -> None:
        model = state.editor_model
        if model is None:
            notify_error(
                state,
                InvalidParameterError(
                    "Open or create a model before downloading its DAG."
                ),
            )
            return
        try:
            payload = state.service.model_dag_export(model, format=format_name)
            filename = f"model_dag.{format_name}"
            ui.download(payload, filename)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        notify_success(state, f"Downloaded {filename}")

    def _relative_path(path: Path) -> str:
        try:
            return Path(path).resolve().relative_to(state.workspace_root).as_posix()
        except ValueError:
            return Path(path).name

    with ui.row().classes("w-full gap-4 flex-wrap"):
        stat_card("Workspace", str(state.workspace_root), "folder")
        stat_card(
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
        stat_card(
            "Validation",
            (
                "Valid"
                if state.last_validation is not None
                and getattr(state.last_validation, "is_valid", False)
                else (
                    "Invalid" if state.last_validation is not None else "Not validated"
                )
            ),
            "fact_check",
        )

    with ui.row().classes("w-full gap-4 items-start flex-wrap"):
        with ui.card().classes("skrisk-card grow min-w-80"):
            ui.label("Workspace files").classes("text-xl font-semibold")
            model_path_input = (
                ui.input("Model path", value="examples/models/miller.yaml")
                .props("outlined dense")
                .classes("w-full")
                .mark("model-path")
            )
            with ui.row().classes("gap-2"):
                ui.button(
                    "Open model",
                    icon="folder_open",
                    on_click=lambda: open_handler(),
                ).mark("open-model")
                ui.button(
                    "Validate",
                    icon="fact_check",
                    on_click=lambda: validate_file_handler(),
                ).props("outline").mark("validate-model")
            recent_container = (
                ui.column().classes("w-full gap-1 mt-2").mark("recent-models")
            )
            ui.separator()
            ui.label("Reference templates").classes("text-lg font-semibold mt-2")
            ui.label(
                "Template gallery · open a reference model as a new project "
                "or load an unsaved draft."
            ).classes("text-xs text-slate-500").mark("template-gallery")
            template_container = (
                ui.column().classes("w-full gap-2").mark("reference-templates")
            )
            ui.separator()
            ui.label("Import from upload").classes("text-lg font-semibold mt-2")
            ui.upload(
                label="Import YAML model (.yaml/.yml)",
                on_upload=_upload_dispatch,
                auto_upload=True,
                max_file_size=10 * 1024 * 1024,
            ).props('accept=.yaml,.yml aria-label="Import YAML model"').classes(
                "w-full"
            ).mark("upload-model")
            ui.label(
                "Uploads load into the editor only. Nothing is written until "
                "you click Save model."
            ).classes("text-xs text-slate-500")

        with ui.card().classes("skrisk-card grow min-w-96"):
            with ui.row().classes("w-full items-center justify-between"):
                editor_title_label = (
                    ui.label("No model loaded")
                    .classes("text-xl font-semibold")
                    .mark("editor-title")
                )
                dirty_label = (
                    ui.label("No model open")
                    .classes("text-xs font-semibold text-slate-500")
                    .mark("dirty-state")
                )
            details_area = ui.column().classes("w-full gap-1").mark("model-details")
            validation_container = (
                ui.column().classes("w-full gap-1 mt-2").mark("validation-panel")
            )
            render_validation_panel(
                validation_container,
                None,
                placeholder=(
                    "Enter a model path relative to the workspace and click Open model."
                ),
            )
            ui.separator()
            ui.label("Metadata editor").classes("text-lg font-semibold mt-2")
            title_input = (
                ui.input("Title", value="")
                .props("outlined dense")
                .classes("w-full")
                .mark("metadata-title")
                .on_value_change(lambda _event: on_editor_change())
            )
            description_input = (
                ui.textarea("Description", value="")
                .props("outlined autogrow")
                .classes("w-full")
                .mark("metadata-description")
                .on_value_change(lambda _event: on_editor_change())
            )
            authors_input = (
                ui.textarea("Authors (one per line)", value="")
                .props("outlined autogrow")
                .classes("w-full")
                .mark("metadata-authors")
                .on_value_change(lambda _event: on_editor_change())
            )
            assumptions_input = (
                ui.textarea("Assumptions (one per line)", value="")
                .props("outlined autogrow")
                .classes("w-full")
                .mark("metadata-assumptions")
                .on_value_change(lambda _event: on_editor_change())
            )
            citations_input = (
                ui.textarea("Citations (one per line)", value="")
                .props("outlined autogrow")
                .classes("w-full")
                .mark("metadata-citations")
                .on_value_change(lambda _event: on_editor_change())
            )
            with ui.row().classes("w-full gap-4 flex-wrap items-start mt-1"):
                organization_input = (
                    ui.input("Organization", value="")
                    .props("outlined dense")
                    .classes("grow min-w-64")
                    .mark("metadata-organization")
                    .on_value_change(lambda _event: on_editor_change())
                )
                prepared_for_input = (
                    ui.input("Prepared for", value="")
                    .props("outlined dense")
                    .classes("grow min-w-64")
                    .mark("metadata-prepared-for")
                    .on_value_change(lambda _event: on_editor_change())
                )
            units_input = (
                ui.textarea("Units (one node=unit per line)", value="")
                .props("outlined autogrow")
                .classes("w-full")
                .mark("metadata-units")
                .on_value_change(lambda _event: on_editor_change())
            )
            ui.separator()
            ui.label("Model settings").classes("text-lg font-semibold mt-2")
            with ui.row().classes("w-full gap-4 flex-wrap items-start"):
                default_seed_input = (
                    ui.input("Default seed (integer or quoted string)", value="42")
                    .props("outlined dense")
                    .classes("grow min-w-44")
                    .mark("model-seed")
                    .on_value_change(lambda _event: on_editor_change())
                )
                default_nsim_input = (
                    ui.input("Default simulations", value="1000")
                    .props("outlined dense")
                    .classes("grow min-w-36")
                    .mark("model-nsim")
                    .on_value_change(lambda _event: on_editor_change())
                )
                default_sampler_select = (
                    ui.select(
                        {
                            name: _SAMPLER_LABELS.get(name, name)
                            for name in state.service.sampling_methods()
                        },
                        label="Default sampler",
                        value="monte_carlo",
                    )
                    .props("outlined dense")
                    .classes("grow min-w-48")
                    .mark("model-sampler")
                    .on_value_change(lambda _event: on_editor_change())
                )
            ui.label(
                "Model defaults are validated and written when you validate or save. "
                "The Run page prefills from them and can override per run."
            ).classes("text-xs text-slate-500")
            with ui.row().classes("gap-2 mt-2 flex-wrap"):
                ui.button(
                    "Validate model",
                    icon="fact_check",
                    on_click=lambda: validate_editor_handler(),
                ).props("outline").mark("validate-edited")
                ui.button(
                    "Save model",
                    icon="save",
                    on_click=lambda: save_handler(),
                ).mark("save-model")
                ui.button(
                    "Discard changes",
                    icon="undo",
                    on_click=lambda: discard_handler(),
                ).props("flat").mark("discard-changes")
                ui.button(
                    "Export YAML",
                    icon="download",
                    on_click=lambda: export_handler(),
                ).props("flat").mark("export-yaml")
            save_path_input = (
                ui.input("Save path (workspace-relative)", value="new-model.yaml")
                .props("outlined dense")
                .classes("w-full")
                .mark("save-path")
            )
            overwrite_checkbox = ui.checkbox(
                "Overwrite existing target file", value=False
            ).mark("save-overwrite")
            with ui.row().classes("w-full items-end gap-2 mt-2"):
                duplicate_path_input = (
                    ui.input(
                        "Duplicate to path",
                        value=_duplicate_filename("new-model.yaml"),
                    )
                    .props("outlined dense")
                    .classes("grow")
                    .mark("duplicate-path")
                )
                ui.button(
                    "Duplicate model",
                    icon="content_copy",
                    on_click=lambda: duplicate_handler(),
                ).mark("duplicate-model")

    with ui.card().classes("skrisk-card w-full"):
        ui.label("Model structure editor").classes("text-xl font-semibold")
        ui.label(
            "Add, rename, configure and remove input, distribution, formula, "
            "operation and output nodes without writing YAML. Validation and the "
            "read-only DAG preview update after every structural edit."
        ).classes("text-sm text-slate-500")
        with ui.row().classes("w-full gap-2 items-center flex-wrap mt-2"):
            undo_button = (
                ui.button("Undo", icon="undo", on_click=lambda: undo_handler())
                .props('outline dense aria-label="Undo last structural edit"')
                .mark("undo-edit")
            )
            redo_button = (
                ui.button("Redo", icon="redo", on_click=lambda: redo_handler())
                .props('outline dense aria-label="Redo last undone structural edit"')
                .mark("redo-edit")
            )
            history_label = (
                ui.label("No structural edits yet")
                .classes("text-xs text-slate-500")
                .mark("history-status")
            )
            ui.button(
                "Add node", icon="add", on_click=lambda: begin_add_handler()
            ).mark("add-node")
            ui.button(
                "Clear form", icon="clear", on_click=lambda: clear_form_handler()
            ).props("flat dense").mark("clear-node-form")
        ui.label(
            "Keyboard shortcuts: Ctrl+Z undo · Ctrl+Shift+Z / Ctrl+Y redo · "
            "Tab moves between controls · Enter/Space activates focused buttons and graph nodes."
        ).classes("text-xs text-slate-500")
        ui.keyboard(
            on_key=lambda event: keyboard_handler(event),
            ignore=("input", "select", "textarea"),
        ).mark("editor-keyboard")
        ui.separator()
        ui.label("DAG preview").classes("text-lg font-semibold mt-2")
        graph_summary_label = (
            ui.label("No model loaded")
            .classes("text-xs text-slate-500")
            .mark("graph-summary")
        )
        graph_element = (
            DagCanvas(on_select=_graph_select_handler)
            .classes("w-full mt-2")
            .mark("dag-graph")
        )
        graph_edges_label = (
            ui.label("Edges: none")
            .classes("text-xs skrisk-mono text-slate-500 mt-1")
            .mark("graph-edges")
        )
        with ui.row().classes("w-full gap-2 items-center mt-2 flex-wrap"):
            ui.button(
                "Download DAG SVG",
                icon="download",
                on_click=lambda: download_dag_handler("svg"),
            ).props(
                'outline dense aria-label="Download model DAG as accessible SVG"'
            ).mark("download-dag-svg")
            ui.button(
                "Download DAG PNG",
                icon="download",
                on_click=lambda: download_dag_handler("png"),
            ).props(
                'outline dense aria-label="Download model DAG as raster PNG fallback"'
            ).mark("download-dag-png")
            ui.label(
                "Exports use the shared layered layout, shapes, badges and validation styling."
            ).classes("text-xs text-slate-500")
        ui.separator()
        with ui.row().classes("w-full gap-4 items-start flex-wrap"):
            with ui.column().classes("min-w-72 grow"):
                ui.label("Nodes").classes("text-lg font-semibold")
                ui.label(
                    "Select a node to edit it, or click Add node to create one."
                ).classes("text-xs text-slate-500")
                node_list_container = (
                    ui.column().classes("w-full gap-1").mark("node-list")
                )
            with ui.card().classes("skrisk-card grow min-w-96"):
                ui.label("Node editor").classes("text-lg font-semibold")
                form_status_label = (
                    ui.label("Select a node or click Add node.")
                    .classes("text-sm text-slate-500")
                    .mark("node-form-status")
                )
                node_name_input = (
                    ui.input("Node name", value="")
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("node-name")
                )
                node_type_select = (
                    ui.select(
                        {
                            "input": "Input",
                            "distribution": "Distribution",
                            "formula": "Formula",
                            "operation": "Operation (registered)",
                            "output": "Output",
                        },
                        label="Node type",
                        value="input",
                        on_change=lambda _event: on_node_type_change(),
                    )
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("node-type")
                )
                node_description_input = (
                    ui.input("Description", value="")
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("node-description")
                )
                node_type_fields = (
                    ui.column().classes("w-full gap-2 mt-2").mark("node-type-fields")
                )
                formula_validation_container = (
                    ui.column()
                    .classes("w-full gap-1 mt-1")
                    .mark("node-formula-validation")
                )
                with ui.row().classes("gap-2 mt-2"):
                    ui.button(
                        "Save node",
                        icon="save",
                        on_click=lambda: save_node_handler(),
                    ).mark("save-node")
                    delete_node_button = (
                        ui.button(
                            "Delete node",
                            icon="delete",
                            on_click=lambda: delete_node_handler(),
                        )
                        .props("outline color=negative")
                        .mark("delete-node")
                    )

    with ui.card().classes("skrisk-card w-full"):
        ui.label("Scenario editor").classes("text-xl font-semibold")
        ui.label(
            "Create, edit and remove declared scenarios with input, distribution "
            "and run-setting overrides, descriptions and weights. Advanced "
            "parameter sweeps remain a Python/CLI workflow."
        ).classes("text-sm text-slate-500")
        with ui.row().classes("w-full gap-4 items-start flex-wrap mt-2"):
            with ui.column().classes("grow min-w-72"):
                ui.label("Declared scenarios").classes("text-sm font-semibold")
                scenario_list_container = (
                    ui.column().classes("w-full gap-1").mark("scenario-list")
                )
                ui.button(
                    "New scenario",
                    icon="add",
                    on_click=lambda: new_scenario_handler(),
                ).props("flat").mark("new-scenario")
                ui.label(
                    "Saved scenarios are written to the model's scenarios section "
                    "and can be compared on the Results dashboard after a run."
                ).classes("text-xs text-slate-500")
            with ui.column().classes("grow min-w-96"):
                scenario_status_label = (
                    ui.label("Select a scenario or click New scenario.")
                    .classes("text-xs text-slate-500")
                    .props('aria-live="polite"')
                    .mark("scenario-form-status")
                )
                scenario_name_input = (
                    ui.input("Scenario name", value="")
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("scenario-name")
                )
                scenario_description_input = (
                    ui.input("Scenario description", value="")
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("scenario-description")
                )
                scenario_weight_input = (
                    ui.number(
                        "Scenario weight",
                        value=1.0,
                        min=0.0,
                        step=0.1,
                        precision=4,
                    )
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("scenario-weight")
                )
                scenario_inputs_input = (
                    ui.textarea("Input overrides (JSON/YAML mapping)", value="")
                    .props("outlined autogrow")
                    .classes("w-full")
                    .mark("scenario-inputs")
                )
                scenario_distributions_input = (
                    ui.textarea("Distribution overrides (JSON/YAML mapping)", value="")
                    .props("outlined autogrow")
                    .classes("w-full")
                    .mark("scenario-distributions")
                )
                scenario_settings_input = (
                    ui.textarea("Settings overrides (JSON/YAML mapping)", value="")
                    .props("outlined autogrow")
                    .classes("w-full")
                    .mark("scenario-settings")
                )
                ui.label(
                    "Use input node names and values, distribution node names with "
                    "partial parameter mappings, and optional seed/nsim/sampling "
                    "settings. Leave a field empty for no override."
                ).classes("text-xs text-slate-500")
                scenario_validation_container = (
                    ui.column().classes("w-full gap-1").mark("scenario-validation")
                )
                with ui.row().classes("gap-2 mt-2 flex-wrap"):
                    ui.button(
                        "Save scenario",
                        icon="save",
                        on_click=lambda: save_scenario_handler(),
                    ).mark("save-scenario")
                    ui.button(
                        "Delete scenario",
                        icon="delete",
                        on_click=lambda: delete_scenario_handler(),
                    ).props("outline color=negative").mark("delete-scenario")

    with ui.card().classes("skrisk-card w-full"):
        ui.label("Fitting wizard").classes("text-xl font-semibold")
        ui.label(
            "Upload CSV/TSV/XLSX sample data, rank candidate distributions by "
            "AIC and create a distribution node from a chosen fit."
        ).classes("text-sm text-slate-500")
        ui.upload(
            label="Upload sample data (.csv/.tsv/.xlsx)",
            on_upload=_fit_upload_dispatch,
            auto_upload=True,
            max_file_size=10 * 1024 * 1024,
        ).props("accept=.csv,.tsv,.txt,.xlsx,.xlsm").classes("w-full").mark(
            "fit-upload"
        )
        fit_upload_summary_label = (
            ui.label("No sample data uploaded.")
            .classes("text-xs text-slate-500")
            .mark("fit-upload-summary")
        )
        with ui.row().classes("w-full gap-4 items-start flex-wrap mt-2"):
            with ui.column().classes("grow min-w-72"):
                fit_candidates_select = (
                    ui.select(
                        {
                            name: name
                            for name in state.service.fit_candidate_distributions()
                        },
                        label="Candidate distributions",
                        value=list(state.service.fit_default_candidates()),
                        multiple=True,
                    )
                    .props("outlined dense use-chips")
                    .classes("w-full")
                    .mark("fit-candidates")
                )
                with ui.row().classes("gap-3 flex-wrap"):
                    fit_method_select = (
                        ui.select(
                            {
                                "mle": "Maximum likelihood (MLE)",
                                "moments": "Method of moments",
                            },
                            label="Fitting method",
                            value="mle",
                        )
                        .props("outlined dense")
                        .mark("fit-method")
                    )
                    fit_seed_input = (
                        ui.number("Seed", value=0, precision=0)
                        .props("outlined dense")
                        .mark("fit-seed")
                    )
                    fit_nmc_input = (
                        ui.number(
                            "AD Monte Carlo samples",
                            value=0,
                            min=0,
                            precision=0,
                        )
                        .props("outlined dense")
                        .mark("fit-nmc")
                    )
                fit_column_input = (
                    ui.input("Column (optional)", value="")
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("fit-column")
                )
                fit_node_name_input = (
                    ui.input("New distribution node name", value="fitted_distribution")
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("fit-node-name")
                    .on_value_change(lambda _event: on_fit_node_name_change())
                )
                fit_run_button = ui.button(
                    "Run fit",
                    icon="science",
                    on_click=_fit_run_dispatch,
                ).mark("fit-run")
            with ui.column().classes("grow min-w-80"):
                fit_status_label = (
                    ui.label("Upload a dataset and run a fit.")
                    .classes("text-sm text-slate-600")
                    .mark("fit-status")
                )
                fit_results_container = (
                    ui.column().classes("w-full gap-2 mt-2").mark("fit-results")
                )

    with ui.card().classes("skrisk-card w-full"):
        ui.label("Correlation matrix editor").classes("text-xl font-semibold")
        ui.label(
            "Select distribution nodes, edit target Spearman correlations, "
            "validate symmetry and positive-semidefinite constraints, and inspect "
            "the heatmap and discrete/unsupported warnings."
        ).classes("text-sm text-slate-500")
        with ui.row().classes("w-full gap-4 items-start flex-wrap mt-2"):
            with ui.column().classes("grow min-w-72"):
                ui.label("Existing correlation groups").classes("text-sm font-semibold")
                correlation_groups_container = (
                    ui.column().classes("w-full gap-1").mark("correlation-groups")
                )
                ui.separator()
                correlation_nodes_select = (
                    ui.select(
                        {},
                        label="Distribution nodes",
                        value=[],
                        multiple=True,
                        on_change=lambda _event: on_correlation_nodes_change(),
                    )
                    .props("outlined dense use-chips")
                    .classes("w-full")
                    .mark("correlation-nodes")
                )
                ui.label(
                    "Choose at least two distribution nodes and edit the upper-triangle correlations."
                ).classes("text-xs text-slate-500")
                with ui.row().classes("gap-2 mt-1 flex-wrap"):
                    correlation_save_button = ui.button(
                        "Apply correlation group",
                        icon="save",
                        on_click=lambda: save_correlation_handler(),
                    ).mark("save-correlation")
                    correlation_remove_button = (
                        ui.button(
                            "Remove correlation group",
                            icon="delete",
                            on_click=lambda: remove_correlation_handler(),
                        )
                        .props("outline color=negative")
                        .mark("remove-correlation")
                    )
                    ui.button(
                        "New correlation group",
                        icon="add",
                        on_click=lambda: new_correlation_handler(),
                    ).props("flat").mark("new-correlation")
            with ui.column().classes("grow min-w-96"):
                ui.label("Target Spearman correlation matrix").classes(
                    "text-sm font-semibold"
                )
                correlation_matrix_container = (
                    ui.column().classes("w-full gap-2").mark("correlation-matrix-grid")
                )
                correlation_validation_container = (
                    ui.column().classes("w-full gap-1").mark("correlation-validation")
                )
                correlation_heatmap_container = (
                    ui.column().classes("w-full").mark("correlation-heatmap-container")
                )

    def _fields() -> dict[str, str]:
        return {
            "title": str(title_input.value or ""),
            "description": str(description_input.value or ""),
            "authors": str(authors_input.value or ""),
            "assumptions": str(assumptions_input.value or ""),
            "citations": str(citations_input.value or ""),
            "organization": str(organization_input.value or ""),
            "prepared_for": str(prepared_for_input.value or ""),
            "units": str(units_input.value or ""),
            "seed": str(default_seed_input.value or ""),
            "nsim": str(default_nsim_input.value or ""),
            "sampling": str(default_sampler_select.value or "monte_carlo"),
        }

    def _set_fields(values: dict[str, str]) -> None:
        updating["active"] = True
        title_input.value = values.get("title", "")
        description_input.value = values.get("description", "")
        authors_input.value = values.get("authors", "")
        assumptions_input.value = values.get("assumptions", "")
        citations_input.value = values.get("citations", "")
        organization_input.value = values.get("organization", "")
        prepared_for_input.value = values.get("prepared_for", "")
        units_input.value = values.get("units", "")
        default_seed_input.value = values.get("seed", "42")
        default_nsim_input.value = values.get("nsim", "1000")
        default_sampler_select.value = values.get("sampling", "monte_carlo")
        updating["active"] = False

    def _editor_snapshot_fields(document: Any) -> dict[str, str]:
        return {
            **metadata_editor_fields(document.metadata),
            **model_settings_fields(document.model),
        }

    def _apply_fields_to_model(model: Any, fields: Mapping[str, str]) -> Any:
        updated = state.service.update_model_metadata(
            model,
            title=fields.get("title", ""),
            description=fields.get("description", ""),
            authors=fields.get("authors", ""),
            assumptions=fields.get("assumptions", ""),
            citations=fields.get("citations", ""),
            organization=fields.get("organization", ""),
            prepared_for=fields.get("prepared_for", ""),
            units=fields.get("units", ""),
        )
        seed_text = str(fields.get("seed", "")).strip()
        nsim_text = str(fields.get("nsim", "")).strip()
        if not seed_text:
            raise InvalidParameterError("Default seed must not be empty.")
        if not nsim_text:
            raise InvalidParameterError("Default simulations must not be empty.")
        seed_value = parse_model_node_value(seed_text)
        nsim_value = parse_model_node_value(nsim_text)
        return state.service.update_model_settings(
            updated,
            seed=seed_value,
            nsim=nsim_value,
            sampling=fields.get("sampling", "monte_carlo"),
        )

    def _update_dirty_badge() -> None:
        if state.open_document is None:
            dirty_label.set_text("No model open")
            dirty_label.classes(replace="text-xs font-semibold text-slate-500")
        elif state.editor_dirty:
            dirty_label.set_text("Unsaved changes")
            dirty_label.classes(replace="text-xs font-semibold text-amber-700")
        else:
            dirty_label.set_text("Saved")
            dirty_label.classes(replace="text-xs font-semibold text-green-700")

    def _update_dirty_from_fields() -> None:
        if updating["active"]:
            return
        if state.open_document is None:
            state.editor_dirty = False
        else:
            fields = _fields()
            state.editor_values = fields
            changed = state.editor_snapshot is None or fields != state.editor_snapshot
            state.editor_dirty = bool(
                changed or state.persisted_path is None or state.structure_dirty
            )
        _update_dirty_badge()

    def on_editor_change() -> None:
        _update_dirty_from_fields()

    def _render_model_details(document: Any | None) -> None:
        details_area.clear()
        with details_area:
            if document is None:
                ui.label("No model loaded yet.").classes("text-sm text-slate-500")
                return
            metadata = document.metadata
            title = str(
                metadata.get("title") or metadata.get("name") or document.path.name
            )
            current_model = state.editor_model or document.model
            outputs = tuple(current_model.output_names)
            nodes = tuple(current_model.node_names)
            ui.label(f"Model: {title}").classes("text-base font-semibold")
            ui.label(f"Model hash: {document.model_hash}").classes(
                "text-xs skrisk-mono"
            )
            ui.label(
                "Outputs: " + (", ".join(str(item) for item in outputs) or "—")
            ).classes("text-sm text-slate-600")
            ui.label(
                f"Path: {_relative_path(document.path)} · "
                f"{len(nodes)} nodes · {document.size_bytes} bytes"
            ).classes("text-xs text-slate-500")

    def _load_document(document: Any, *, persisted: bool) -> None:
        state.open_document = document
        state.persisted_path = document.path if persisted else None
        state.editor_dirty = not persisted
        state.structure_dirty = False
        state.editor_snapshot = _editor_snapshot_fields(document)
        state.editor_values = dict(state.editor_snapshot)
        state.last_validation = document.validation
        state.editor_model = document.model.clone()
        state.edit_history = ModelEditHistory(state.editor_model)
        state.selected_node = None
        correlation_state["group_index"] = None
        correlation_state["nodes"] = []
        correlation_state["matrix"] = []
        correlation_state["touched"] = False
        scenario_state["original_name"] = None
        source = _relative_path(document.path)
        state.last_validation_source = source
        _set_fields(state.editor_values)
        model_path_input.value = source
        save_path_input.value = source
        duplicate_path_input.value = _duplicate_filename(source)
        overwrite_checkbox.value = False
        editor_title_label.set_text(
            f"Editing: {document.metadata.get('title') or document.path.name}"
        )
        _update_dirty_badge()
        _render_model_details(document)
        render_validation_panel(
            validation_container,
            document.validation,
            source=source,
        )
        clear_form_handler(update_status=False)
        _clear_scenario_form()
        refresh_structure_views(repopulate_selected=True)

    def _edited_model_from_fields() -> Any:
        if state.open_document is None and state.editor_model is None:
            raise InvalidParameterError(
                "Open or create a model before editing metadata."
            )
        if state.editor_model is None:
            assert state.open_document is not None
            state.editor_model = state.open_document.model.clone()
        fields = _fields()
        state.editor_values = fields
        edited = _apply_fields_to_model(state.editor_model, fields)
        state.editor_model = edited
        if state.edit_history is not None:
            state.edit_history.replace_current(edited)
        return edited

    def _notify_validation_failure(message: str) -> None:
        state.record_notification(message)
        ui.notify(message, type="negative", multi_line=True, timeout=6000)

    def _validate_editor() -> Any | None:
        if state.open_document is None:
            _notify_validation_failure("Open or create a model first.")
            return None
        try:
            model = _edited_model_from_fields()
            report = state.service.validate_model_object(model)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            render_validation_panel(
                validation_container,
                None,
                error_message=str(exc),
            )
            notify_error(state, exc)
            return None
        source = _relative_path(state.persisted_path or state.open_document.path)
        state.last_validation = report
        state.last_validation_source = source
        render_validation_panel(
            validation_container,
            report,
            source=source,
        )
        if report.is_valid:
            notify_success(state, "Model is valid")
        else:
            _notify_validation_failure("Model validation failed")
        return report

    def validate_editor_handler() -> None:
        _validate_editor()

    def open_handler(path_value: str | None = None) -> None:
        candidate = str(
            path_value if path_value is not None else model_path_input.value or ""
        ).strip()
        try:
            document = state.service.open_model(candidate)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            try:
                report = state.service.validate_model(candidate)
            except Exception as validation_exc:  # noqa: BLE001
                state.last_validation = None
                render_validation_panel(
                    validation_container,
                    None,
                    source=candidate,
                    error_message=str(validation_exc),
                )
                notify_error(state, validation_exc)
                return
            state.last_validation = report
            state.last_validation_source = candidate
            render_validation_panel(
                validation_container,
                report,
                source=candidate,
            )
            notify_error(state, exc)
            return
        _load_document(document, persisted=True)
        notify_success(state, f"Opened {document.path.name}")

    def validate_file_handler() -> None:
        candidate = str(model_path_input.value or "").strip()
        persisted = state.persisted_path
        if (
            state.open_document is not None
            and persisted is not None
            and candidate == _relative_path(persisted)
        ):
            _validate_editor()
            return
        try:
            report = state.service.validate_model(candidate)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            state.last_validation = None
            render_validation_panel(
                validation_container,
                None,
                source=candidate,
                error_message=str(exc),
            )
            notify_error(state, exc)
            return
        state.last_validation = report
        state.last_validation_source = candidate
        render_validation_panel(
            validation_container,
            report,
            source=candidate,
        )
        if report.is_valid:
            notify_success(state, "Model is valid")
        else:
            _notify_validation_failure("Model validation failed")

    def save_handler() -> None:
        report = _validate_editor()
        if report is None or not report.is_valid:
            if report is not None:
                _notify_validation_failure("Cannot save an invalid model.")
            return
        try:
            model = _edited_model_from_fields()
            target_value = str(save_path_input.value or "").strip()
            overwrite = bool(overwrite_checkbox.value)
            if state.persisted_path is not None:
                try:
                    target_resolved = state.service.resolve_path(
                        target_value, allowed_suffixes=(".yaml", ".yml")
                    )
                except Exception:  # noqa: BLE001 - let save report the error
                    target_resolved = None
                if (
                    target_resolved is not None
                    and target_resolved == state.persisted_path.resolve()
                ):
                    overwrite = True
            saved = state.service.save_model(
                model,
                target_value,
                overwrite=overwrite,
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        _load_document(saved, persisted=True)
        notify_success(state, f"Saved {_relative_path(saved.path)}")
        refresh_recent_models()

    def discard_handler() -> None:
        if state.open_document is None:
            return
        snapshot = state.editor_snapshot or _editor_snapshot_fields(state.open_document)
        state.editor_values = dict(snapshot)
        _set_fields(snapshot)
        baseline = _apply_fields_to_model(state.open_document.model, snapshot)
        state.editor_model = baseline
        state.edit_history = ModelEditHistory(baseline)
        state.selected_node = None
        correlation_state["group_index"] = None
        correlation_state["nodes"] = []
        correlation_state["matrix"] = []
        correlation_state["touched"] = False
        scenario_state["original_name"] = None
        _clear_scenario_form()
        state.structure_dirty = False
        state.last_validation = state.open_document.validation
        state.last_validation_source = _relative_path(state.open_document.path)
        state.editor_dirty = state.persisted_path is None
        _update_dirty_badge()
        _render_model_details(state.open_document)
        clear_form_handler(update_status=False)
        refresh_structure_views(repopulate_selected=True)
        notify_success(state, "Changes discarded")

    def export_handler() -> None:
        report = _validate_editor()
        if report is None or not report.is_valid:
            _notify_validation_failure("Cannot export an invalid model.")
            return
        try:
            model = _edited_model_from_fields()
            yaml_text = state.service.export_model_yaml(model)
            filename = Path(str(save_path_input.value or "model.yaml")).name
            ui.download(yaml_text.encode("utf-8"), filename)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        notify_success(state, f"Exported {filename}")

    def duplicate_handler() -> None:
        report = _validate_editor()
        if report is None or not report.is_valid:
            _notify_validation_failure("Cannot duplicate an invalid model.")
            return
        try:
            model = _edited_model_from_fields()
            target_value = str(duplicate_path_input.value or "").strip()
            duplicated = state.service.duplicate_model(
                model,
                target_value,
                overwrite=bool(overwrite_checkbox.value),
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        notify_success(
            state,
            f"Duplicated model to {_relative_path(duplicated.path)}",
        )
        refresh_recent_models()

    def _apply_upload(data: bytes, filename: str) -> None:
        try:
            report = state.service.validate_model_text(data)
            if not report.is_valid:
                state.last_validation = report
                state.last_validation_source = filename
                render_validation_panel(
                    validation_container,
                    report,
                    source=filename,
                )
                _notify_validation_failure(f"Uploaded model {filename} is invalid.")
                return
            document = state.service.import_model_upload(data, filename)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            render_validation_panel(
                validation_container,
                None,
                source=filename,
                error_message=str(exc),
            )
            notify_error(state, exc)
            return
        _load_document(document, persisted=False)
        notify_success(state, f"Imported {filename} (unsaved)")

    async def upload_handler(event: Any) -> None:
        try:
            data = bytes(await event.file.read())
            filename = str(event.file.name)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return

        def apply() -> None:
            _apply_upload(data, filename)

        try:
            report = state.service.validate_model_text(data)
        except Exception as exc:  # noqa: BLE001
            notify_error(state, exc)
            return
        if not report.is_valid:
            state.last_validation = report
            state.last_validation_source = filename
            render_validation_panel(
                validation_container,
                report,
                source=filename,
            )
            _notify_validation_failure(f"Uploaded model {filename} is invalid.")
            return
        if state.editor_dirty:
            confirm_unsaved(
                apply,
                message=(
                    "Importing this YAML model will discard unsaved metadata "
                    "changes. Continue?"
                ),
            )
        else:
            apply()

    def _create_from_template(template_key: str) -> None:
        try:
            document = state.service.create_model(template_key)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        _load_document(document, persisted=False)
        notify_success(state, f"Created {template_key} draft (unsaved)")

    def _create_template_project(template_key: str) -> None:
        index = 0
        candidate = f"projects/{template_key}.yaml"
        while (state.workspace_root / candidate).exists():
            index += 1
            candidate = f"projects/{template_key}-{index + 1}.yaml"
        try:
            document = state.service.create_template_project(
                template_key,
                path=candidate,
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        _load_document(document, persisted=True)
        notify_success(
            state,
            f"Opened template project {_relative_path(document.path)}",
        )
        refresh_recent_models()

    def refresh_recent_models() -> None:
        recent_container.clear()
        try:
            entries = state.service.list_workspace_models(limit=8)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            with recent_container:
                ui.label(f"Could not list workspace models: {exc}").classes(
                    "text-sm text-red-700"
                )
            return
        with recent_container:
            ui.label("Recent models").classes("text-sm font-semibold")
            if not entries:
                ui.label("No YAML models found in the workspace.").classes(
                    "text-xs text-slate-500"
                )
                return
            for index, entry in enumerate(entries):
                label = entry.relative_path
                if entry.title:
                    label += f" — {entry.title}"
                if not entry.valid:
                    label += " (invalid)"
                ui.button(
                    label,
                    icon="description",
                    on_click=lambda path=entry.relative_path: confirm_unsaved(
                        lambda: open_handler(path),
                        message=(
                            "Opening another model will discard unsaved metadata "
                            "changes. Continue?"
                        ),
                    ),
                ).props("flat align=left no-caps dense").classes("text-xs").mark(
                    f"recent-model-{index}"
                )

    def refresh_templates() -> None:
        template_container.clear()
        try:
            templates = state.service.list_model_templates()
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            with template_container:
                ui.label(f"Could not load templates: {exc}").classes(
                    "text-sm text-red-700"
                )
            return
        with template_container:
            for template in templates:
                with (
                    ui.card()
                    .classes("skrisk-card w-full p-2 gap-1")
                    .mark(f"template-card-{template.key}")
                ):
                    with ui.row().classes("w-full items-center justify-between gap-2"):
                        with ui.column().classes("gap-0"):
                            ui.label(template.title).classes("text-sm font-semibold")
                            ui.label(template.category).classes(
                                "text-[10px] uppercase tracking-wide text-slate-500"
                            )
                        ui.label(template.key).classes("text-xs skrisk-mono")
                    if template.description:
                        ui.label(template.description).classes("text-xs text-slate-600")
                    with ui.row().classes("items-center gap-1 flex-wrap"):
                        for tag in template.tags:
                            ui.label(tag).classes(
                                "text-[10px] rounded-full bg-slate-100 px-2 py-0.5 "
                                "text-slate-700"
                            )
                        ui.label(
                            f"{template.node_count} nodes · "
                            f"{len(template.outputs)} output(s)"
                            + (f" · nsim {template.nsim}" if template.nsim else "")
                        ).classes("text-[10px] text-slate-500")
                    if template.outputs:
                        ui.label("Outputs: " + ", ".join(template.outputs)).classes(
                            "text-[10px] skrisk-mono text-slate-600"
                        )
                    with ui.row().classes("w-full justify-end gap-2 mt-1"):
                        ui.button(
                            "Open project",
                            icon="play_arrow",
                            on_click=lambda key=template.key: confirm_unsaved(
                                lambda: _create_template_project(key),
                                message=(
                                    "Opening a template project will discard "
                                    "unsaved metadata changes. Continue?"
                                ),
                            ),
                        ).props("flat dense").mark(f"template-project-{template.key}")
                        ui.button(
                            "Use template",
                            icon="note_add",
                            on_click=lambda key=template.key: confirm_unsaved(
                                lambda: _create_from_template(key),
                                message=(
                                    "Creating a model from a template will discard "
                                    "unsaved metadata changes. Continue?"
                                ),
                            ),
                        ).props("flat dense").mark(f"template-{template.key}")

    form_state: dict[str, Any] = {
        "original_name": None,
        "updating": False,
        "refs": {},
    }

    def _editor_model_or_none() -> Any:
        if state.editor_model is not None:
            return state.editor_model
        if state.open_document is not None:
            return state.open_document.model
        return None

    def _available_input_node_names() -> list[str]:
        model = _editor_model_or_none()
        if model is None:
            return []
        names: list[str] = []
        for view in state.service.list_model_nodes(model):
            if view.node_type == "output":
                continue
            names.append(view.name)
        return names

    def _parse_input_mapping_text(text: str) -> dict[str, str] | None:
        mapping: dict[str, str] = {}
        for raw_line in str(text or "").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                raise InvalidParameterError(
                    f"Dependency mapping line {line!r} must use 'variable=node'."
                )
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip()
            if not key or not value:
                raise InvalidParameterError(
                    "Dependency mapping lines require non-empty variable and node names."
                )
            mapping[key] = value
        return mapping or None

    def _parse_optional_truncation(text: str, label: str) -> float | None:
        if not str(text or "").strip():
            return None
        value = parse_model_node_value(str(text))
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise InvalidParameterError(f"Truncation {label} must be a number.")
        return float(value)

    def _update_formula_validation_preview() -> None:
        formula_validation_container.clear()
        refs = form_state["refs"]
        expression_element = refs.get("expression")
        if expression_element is None:
            return
        expression_text = str(expression_element.value or "")
        mapping: dict[str, str] | None = None
        mapping_error: str | None = None
        mapping_element = refs.get("mapping")
        if mapping_element is not None:
            try:
                mapping = _parse_input_mapping_text(str(mapping_element.value or ""))
            except Exception as exc:  # noqa: BLE001 - inline feedback
                mapping_error = str(exc)
        current_name = (
            form_state["original_name"]
            or str(node_name_input.value or "").strip()
            or None
        )
        model = _editor_model_or_none()
        with formula_validation_container:
            if mapping_error is not None:
                ui.label(f"Mapping error: {mapping_error}").classes(
                    "text-xs text-red-700"
                ).mark("formula-error")
                return
            if not expression_text.strip():
                ui.label("Formula preview: enter an expression.").classes(
                    "text-xs text-slate-500"
                )
                return
            validation = state.service.validate_formula(
                model,
                expression_text,
                input_mapping=mapping,
                node_name=current_name,
            )
            if validation.is_valid:
                variables = ", ".join(validation.variables) or "(none)"
                ui.label(f"Formula valid · variables: {variables}").classes(
                    "text-xs text-green-700"
                ).mark("formula-valid")
            else:
                for issue in validation.errors:
                    ui.label(f"Formula error [{issue.code}]: {issue.message}").classes(
                        "text-xs text-red-700"
                    ).mark("formula-error")

    def _formula_mapping_from_refs() -> dict[str, str] | None:
        mapping_element = form_state["refs"].get("mapping")
        if mapping_element is None:
            return None
        return _parse_input_mapping_text(str(mapping_element.value or ""))

    def _collect_distribution_form_definition() -> tuple[
        str, dict[str, Any], dict[str, float]
    ]:
        refs = form_state["refs"]
        distribution_type = str(refs["distribution_type"].value or "normal")
        catalog = {
            entry["name"]: entry for entry in state.service.distribution_catalog()
        }
        entry = catalog.get(distribution_type)
        parameters: dict[str, Any] = {}
        if entry is not None:
            for parameter in entry.get("parameters", []):
                parameter_name = str(parameter["name"])
                field = refs.get(f"dist_param:{parameter_name}")
                if field is None:
                    continue
                text = str(field.value or "").strip()
                if not text:
                    continue
                parameters[parameter_name] = parse_model_node_value(text)
        truncation: dict[str, float] = {}
        lower_field = refs.get("truncation_lower")
        if lower_field is not None:
            lower_text = str(lower_field.value or "").strip()
            if lower_text:
                lower = _parse_optional_truncation(lower_text, "lower")
                if lower is not None:
                    truncation["lower"] = lower
        upper_field = refs.get("truncation_upper")
        if upper_field is not None:
            upper_text = str(upper_field.value or "").strip()
            if upper_text:
                upper = _parse_optional_truncation(upper_text, "upper")
                if upper is not None:
                    truncation["upper"] = upper
        return distribution_type, parameters, truncation

    def _distribution_chart_options(preview: Any) -> dict[str, Any]:
        x_values = list(preview.x)
        pdf_values = list(preview.pdf)
        cdf_values = list(preview.cdf)
        if preview.is_categorical:
            x_axis: dict[str, Any] = {
                "type": "category",
                "data": [str(value) for value in x_values],
                "name": "Value",
            }
            pdf_data = [
                [str(x_values[index]), float(pdf_values[index])]
                for index in range(len(x_values))
            ]
            cdf_data = [
                [str(x_values[index]), float(cdf_values[index])]
                for index in range(len(x_values))
            ]
        else:
            x_axis = {"type": "value", "name": "x", "scale": True}
            pdf_data = [
                [float(x_values[index]), float(pdf_values[index])]
                for index in range(len(x_values))
            ]
            cdf_data = [
                [float(x_values[index]), float(cdf_values[index])]
                for index in range(len(x_values))
            ]
        pdf_series: dict[str, Any] = {
            "name": "PDF / PMF",
            "type": "bar" if preview.is_discrete else "line",
            "data": pdf_data,
            "yAxisIndex": 0,
            "smooth": False,
            "showSymbol": bool(preview.is_discrete),
        }
        if preview.is_discrete:
            pdf_series["barMaxWidth"] = 18
        cdf_series: dict[str, Any] = {
            "name": "CDF",
            "type": "line",
            "data": cdf_data,
            "yAxisIndex": 1,
            "smooth": False,
            "showSymbol": False,
        }
        if preview.is_discrete:
            cdf_series["step"] = "end"
        return {
            "color": list(UI_CHART_PALETTE),
            "title": {
                "text": f"{preview.distribution_type} distribution preview",
                "left": "center",
                "textStyle": {"fontSize": 13},
            },
            "tooltip": {"trigger": "axis"},
            "legend": {"top": 24, "data": ["PDF / PMF", "CDF"]},
            "grid": {"left": 55, "right": 55, "top": 70, "bottom": 40},
            "xAxis": x_axis,
            "yAxis": [
                {"type": "value", "name": "PDF / PMF", "min": 0},
                {"type": "value", "name": "CDF", "min": 0, "max": 1},
            ],
            "series": [pdf_series, cdf_series],
        }

    def _update_distribution_preview_from_form() -> None:
        refs = form_state["refs"]
        status_container = refs.get("dist_preview_status")
        chart_container = refs.get("dist_preview_chart")
        if status_container is None or chart_container is None:
            return
        status_container.clear()
        chart_container.clear()
        try:
            distribution_type, parameters, truncation = (
                _collect_distribution_form_definition()
            )
        except Exception as exc:  # noqa: BLE001 - inline validation feedback
            with status_container:
                ui.label(f"Distribution error: {exc}").classes(
                    "text-xs text-red-700"
                ).mark("distribution-preview-error")
            with chart_container:
                ui.label("Preview unavailable until parameters are valid.").classes(
                    "text-xs text-slate-500"
                )
            return
        preview = state.service.preview_distribution(
            distribution_type,
            parameters,
            truncation,
        )
        with status_container:
            if preview.is_valid:
                summary_parts = [f"Valid {preview.distribution_type} distribution"]
                if preview.mean is not None and preview.std is not None:
                    summary_parts.append(
                        f"mean={preview.mean:.4g} · std={preview.std:.4g}"
                    )
                if preview.is_truncated:
                    summary_parts.append("truncated")
                ui.label(" · ".join(summary_parts)).classes(
                    "text-xs text-green-700"
                ).mark("distribution-preview-valid")
            else:
                for error in preview.errors:
                    ui.label(f"Distribution error: {error}").classes(
                        "text-xs text-red-700"
                    ).mark("distribution-preview-error")
        with chart_container:
            if preview.is_valid:
                ui.echart(_distribution_chart_options(preview)).classes(
                    "w-full h-72"
                ).mark("distribution-preview")
            else:
                ui.label("Preview unavailable until parameters are valid.").classes(
                    "text-xs text-slate-500"
                )

    def _render_distribution_params(
        distribution_type: str,
        parameters: dict[str, Any] | None,
        truncation: dict[str, Any] | None,
    ) -> None:
        refs = form_state["refs"]
        container = refs.get("dist_params_container")
        if container is None:
            return
        for key in list(refs):
            if key.startswith("dist_param:") or key.startswith("truncation_"):
                refs.pop(key, None)
        catalog = {
            entry["name"]: entry for entry in state.service.distribution_catalog()
        }
        entry = catalog.get(distribution_type)
        container.clear()
        with container:
            if entry is None:
                ui.label(f"Unknown distribution type {distribution_type!r}.").classes(
                    "text-xs text-red-700"
                ).mark("formula-error")
                return
            parameters = parameters or {}
            truncation = truncation or {}
            for parameter in entry.get("parameters", []):
                parameter_name = str(parameter["name"])
                if parameter_name in parameters:
                    initial_value = format_model_node_value(parameters[parameter_name])
                elif parameter.get("default") is not None:
                    initial_value = format_model_node_value(parameter["default"])
                else:
                    initial_value = ""
                field = (
                    ui.input(parameter_name, value=initial_value)
                    .props("outlined dense")
                    .classes("w-full")
                    .mark(f"node-param-{parameter_name}")
                    .on_value_change(
                        lambda _event: _update_distribution_preview_from_form()
                    )
                )
                refs[f"dist_param:{parameter_name}"] = field
            if entry.get("supports_truncation"):
                lower_value = (
                    format_model_node_value(truncation["lower"])
                    if truncation.get("lower") is not None
                    else ""
                )
                upper_value = (
                    format_model_node_value(truncation["upper"])
                    if truncation.get("upper") is not None
                    else ""
                )
                lower_field = (
                    ui.input("Lower truncation (optional)", value=lower_value)
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("node-truncation-lower")
                    .on_value_change(
                        lambda _event: _update_distribution_preview_from_form()
                    )
                )
                upper_field = (
                    ui.input("Upper truncation (optional)", value=upper_value)
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("node-truncation-upper")
                    .on_value_change(
                        lambda _event: _update_distribution_preview_from_form()
                    )
                )
                refs["truncation_lower"] = lower_field
                refs["truncation_upper"] = upper_field

    def _on_distribution_type_change() -> None:
        if form_state["updating"]:
            return
        distribution_type = str(form_state["refs"]["distribution_type"].value or "")
        _render_distribution_params(distribution_type, {}, {})
        _update_distribution_preview_from_form()

    def _render_operation_params(
        operation: str,
        inputs: Any | None,
    ) -> None:
        refs = form_state["refs"]
        container = refs.get("op_params_container")
        if container is None:
            return
        for key in list(refs):
            if key.startswith("op_input:") or key == "op_sequence":
                refs.pop(key, None)
        catalog = {entry["name"]: entry for entry in state.service.operation_catalog()}
        entry = catalog.get(operation)
        container.clear()
        with container:
            if entry is None:
                ui.label(f"Unknown operation {operation!r}.").classes(
                    "text-xs text-red-700"
                ).mark("formula-error")
                return
            parameters = list(entry.get("parameters") or [])
            if parameters:
                options: dict[str, str] = {"": "(not set)"}
                for node_name in _available_input_node_names():
                    options[node_name] = node_name
                if isinstance(inputs, Mapping):
                    for source in inputs.values():
                        source_name = str(source)
                        if source_name not in options:
                            options[source_name] = f"{source_name} (missing/invalid)"
                current_mapping = dict(inputs) if isinstance(inputs, Mapping) else {}
                for parameter in parameters:
                    select = (
                        ui.select(
                            options,
                            label=f"Input: {parameter}",
                            value=current_mapping.get(parameter, ""),
                        )
                        .props("outlined dense")
                        .classes("w-full")
                        .mark(f"node-op-input-{parameter}")
                    )
                    refs[f"op_input:{parameter}"] = select
            elif entry.get("variadic"):
                if isinstance(inputs, Mapping):
                    initial = ", ".join(str(source) for source in inputs.values())
                elif isinstance(inputs, (list, tuple)):
                    initial = ", ".join(str(source) for source in inputs)
                elif isinstance(inputs, str):
                    initial = inputs
                else:
                    initial = ""
                sequence_field = (
                    ui.input(
                        "Inputs (comma-separated node names)",
                        value=initial,
                    )
                    .props("outlined dense")
                    .classes("w-full")
                    .mark("node-operation-inputs")
                )
                refs["op_sequence"] = sequence_field
            else:
                ui.label("This operation takes no inputs.").classes(
                    "text-xs text-slate-500"
                )

    def _on_operation_change() -> None:
        if form_state["updating"]:
            return
        refs = form_state["refs"]
        operation = str(refs["operation"].value or "")
        catalog = {entry["name"]: entry for entry in state.service.operation_catalog()}
        entry = catalog.get(operation)
        description_label = refs.get("operation_description")
        if description_label is not None:
            description_label.set_text(
                str(entry.get("description") or "") if entry else ""
            )
        _render_operation_params(operation, None)

    def _insert_formula_variable(variable: str) -> None:
        expression_element = form_state["refs"].get("expression")
        if expression_element is None:
            return
        current = str(expression_element.value or "")
        if current and (current[-1].isalnum() or current[-1] in {"_", ")"}):
            current += " "
        expression_element.value = current + variable
        _update_formula_validation_preview()

    def _render_expression_fields(view: Any | None) -> None:
        refs = form_state["refs"]
        initial_expression = (
            str(view.expression or "")
            if view is not None and view.expression is not None
            else ""
        )
        ui.label(
            "Safe expression — arithmetic, comparisons, conditionals and whitelisted functions."
        ).classes("text-xs text-slate-500")
        expression_input = (
            ui.textarea("Expression", value=initial_expression)
            .props("outlined autogrow")
            .classes("w-full")
            .mark("node-expression")
        )
        refs["expression"] = expression_input
        expression_input.on_value_change(lambda _event: on_formula_change())
        ui.label("Variable picker (click to insert)").classes(
            "text-xs font-semibold text-slate-600"
        )
        candidates = _available_input_node_names()
        if candidates:
            with ui.row().classes("gap-1 flex-wrap"):
                for variable in candidates:
                    ui.button(
                        variable,
                        on_click=lambda name=variable: _insert_formula_variable(name),
                    ).props("flat dense no-caps").classes("text-xs skrisk-mono").mark(
                        f"insert-variable-{variable}"
                    )
        else:
            ui.label(
                "No input, distribution, formula or operation nodes available yet."
            ).classes("text-xs text-slate-500")
        override_lines: list[str] = []
        if view is not None and isinstance(view.inputs, Mapping):
            override_lines = [
                f"{variable}={source}"
                for variable, source in view.inputs.items()
                if str(variable) != str(source)
            ]
        mapping_input = (
            ui.textarea(
                "Variable mapping (variable=node per line, optional)",
                value="\n".join(override_lines),
            )
            .props("outlined autogrow")
            .classes("w-full")
            .mark("node-input-mapping")
        )
        refs["mapping"] = mapping_input
        mapping_input.on_value_change(lambda _event: on_formula_change())
        rowwise_checkbox = ui.checkbox(
            "Rowwise (evaluate once per observation)",
            value=bool(view.rowwise) if view is not None else False,
        ).mark("node-rowwise")
        refs["rowwise"] = rowwise_checkbox

    def _render_operation_fields(view: Any | None) -> None:
        refs = form_state["refs"]
        catalog = state.service.operation_catalog()
        options = {entry["name"]: entry["name"] for entry in catalog}
        catalog_map = {entry["name"]: entry for entry in catalog}
        current_operation = (
            view.operation
            if view is not None and view.operation
            else (catalog[0]["name"] if catalog else "")
        )
        operation_select = (
            ui.select(
                options,
                label="Registered operation",
                value=current_operation,
                on_change=lambda _event: _on_operation_change(),
            )
            .props("outlined dense")
            .classes("w-full")
            .mark("node-operation")
        )
        refs["operation"] = operation_select
        description_label = (
            ui.label(
                str(catalog_map.get(current_operation, {}).get("description") or "")
            )
            .classes("text-xs text-slate-500")
            .mark("node-operation-description")
        )
        refs["operation_description"] = description_label
        params_container = (
            ui.column().classes("w-full gap-2").mark("node-operation-inputs-container")
        )
        refs["op_params_container"] = params_container
        initial_inputs = (
            view.inputs
            if view is not None and view.operation == current_operation
            else None
        )
        _render_operation_params(current_operation, initial_inputs)
        rowwise_checkbox = ui.checkbox(
            "Rowwise (evaluate once per observation)",
            value=bool(view.rowwise) if view is not None else False,
        ).mark("node-rowwise")
        refs["rowwise"] = rowwise_checkbox

    def _render_output_mode_fields(mode: str, view: Any | None) -> None:
        refs = form_state["refs"]
        container = refs.get("output_fields_container")
        if container is None:
            return
        container.clear()
        for key in (
            "expression",
            "mapping",
            "rowwise",
            "operation",
            "operation_description",
            "op_params_container",
        ):
            refs.pop(key, None)
        with container:
            if mode == "operation":
                _render_operation_fields(
                    view if view is not None and view.operation is not None else None
                )
            else:
                _render_expression_fields(
                    view if view is not None and view.expression is not None else None
                )

    def _on_output_mode_change() -> None:
        if form_state["updating"]:
            return
        refs = form_state["refs"]
        mode = str(refs["output_mode"].value or "expression")
        _render_output_mode_fields(mode, None)
        _update_formula_validation_preview()

    def _render_node_type_fields(view: Any | None) -> None:
        previous_updating = form_state["updating"]
        form_state["updating"] = True
        try:
            node_type_fields.clear()
            form_state["refs"].clear()
            node_type = str(node_type_select.value or "input")
            with node_type_fields:
                if node_type == "input":
                    ui.label("Value (JSON or YAML scalar, list or mapping)").classes(
                        "text-xs text-slate-500"
                    )
                    initial_value = (
                        format_model_node_value(view.value) if view is not None else "0"
                    )
                    value_field = (
                        ui.textarea("Value", value=initial_value)
                        .props("outlined autogrow")
                        .classes("w-full")
                        .mark("node-value")
                    )
                    form_state["refs"]["value"] = value_field
                elif node_type == "distribution":
                    catalog = state.service.distribution_catalog()
                    options = {entry["name"]: entry["name"] for entry in catalog}
                    distribution_type = (
                        view.distribution_type
                        if view is not None
                        and view.node_type == "distribution"
                        and view.distribution_type
                        else (
                            "normal"
                            if "normal" in options
                            else next(iter(options), "normal")
                        )
                    )
                    distribution_select = (
                        ui.select(
                            options,
                            label="Distribution type",
                            value=distribution_type,
                            on_change=lambda _event: _on_distribution_type_change(),
                        )
                        .props("outlined dense")
                        .classes("w-full")
                        .mark("node-distribution-type")
                    )
                    form_state["refs"]["distribution_type"] = distribution_select
                    params_container = (
                        ui.column()
                        .classes("w-full gap-2")
                        .mark("node-distribution-parameters")
                    )
                    form_state["refs"]["dist_params_container"] = params_container
                    _render_distribution_params(
                        distribution_type,
                        view.parameters
                        if view is not None and view.node_type == "distribution"
                        else {},
                        view.truncation
                        if view is not None and view.node_type == "distribution"
                        else {},
                    )
                    ui.label("Distribution picker preview (PDF / PMF and CDF)").classes(
                        "text-xs font-semibold text-slate-600 mt-2"
                    )
                    form_state["refs"]["dist_preview_status"] = (
                        ui.column()
                        .classes("w-full gap-1")
                        .mark("distribution-preview-status")
                    )
                    form_state["refs"]["dist_preview_chart"] = (
                        ui.column().classes("w-full").mark("distribution-preview-chart")
                    )
                    _update_distribution_preview_from_form()
                elif node_type == "formula":
                    _render_expression_fields(
                        view
                        if view is not None and view.node_type == "formula"
                        else None
                    )
                elif node_type == "operation":
                    _render_operation_fields(
                        view
                        if view is not None and view.node_type == "operation"
                        else None
                    )
                elif node_type == "output":
                    mode = "expression"
                    if (
                        view is not None
                        and view.node_type == "output"
                        and view.operation is not None
                        and view.expression is None
                    ):
                        mode = "operation"
                    mode_select = (
                        ui.select(
                            {
                                "expression": "Expression formula",
                                "operation": "Registered operation",
                            },
                            label="Output definition",
                            value=mode,
                            on_change=lambda _event: _on_output_mode_change(),
                        )
                        .props("outlined dense")
                        .classes("w-full")
                        .mark("node-output-mode")
                    )
                    form_state["refs"]["output_mode"] = mode_select
                    output_container = (
                        ui.column().classes("w-full gap-2").mark("node-output-fields")
                    )
                    form_state["refs"]["output_fields_container"] = output_container
                    _render_output_mode_fields(
                        mode,
                        view
                        if view is not None and view.node_type == "output"
                        else None,
                    )
            _update_formula_validation_preview()
        finally:
            form_state["updating"] = previous_updating

    def on_formula_change() -> None:
        if form_state["updating"]:
            return
        _update_formula_validation_preview()

    def on_node_type_change() -> None:
        if form_state["updating"]:
            return
        _render_node_type_fields(None)

    def _populate_node_form(view: Any) -> None:
        form_state["updating"] = True
        form_state["original_name"] = view.name
        node_name_input.value = view.name
        node_type_select.value = view.node_type
        node_description_input.value = view.description
        form_state["updating"] = False
        _render_node_type_fields(view)
        form_status_label.set_text(f"Editing node: {view.name}")
        delete_node_button.set_enabled(True)

    def clear_form_handler(*, update_status: bool = True) -> None:
        form_state["updating"] = True
        form_state["original_name"] = None
        node_name_input.value = ""
        node_type_select.value = "input"
        node_description_input.value = ""
        form_state["updating"] = False
        _render_node_type_fields(None)
        form_status_label.set_text(
            "Adding a new node" if update_status else "Select a node or click Add node."
        )
        delete_node_button.set_enabled(False)

    def _update_graph_selection() -> None:
        model = _editor_model_or_none()
        if model is None:
            return
        report = state.last_validation
        try:
            graph = state.service.model_graph(model, report)
        except Exception:  # noqa: BLE001 - graph refresh must not break selection
            graph = state.service.model_graph(model)
        graph_element.update_graph(graph.to_dict(), selected_node=state.selected_node)

    def select_node_handler(name: str) -> None:
        model = _editor_model_or_none()
        if model is None:
            return
        if name not in model:
            message = (
                f"Node {name!r} is not defined in the current model "
                "(it is a missing dependency reference)."
            )
            state.record_notification(message)
            ui.notify(f"Error: {message}", type="negative", multi_line=True)
            return
        state.selected_node = name
        _populate_node_form(state.service.model_node(model, name))
        _update_graph_selection()

    def begin_add_handler() -> None:
        state.selected_node = None
        clear_form_handler(update_status=True)
        _update_graph_selection()

    def _collect_operation_payload() -> tuple[str, Any]:
        refs = form_state["refs"]
        operation = str(refs["operation"].value or "")
        catalog = {entry["name"]: entry for entry in state.service.operation_catalog()}
        entry = catalog.get(operation)
        if entry is None:
            return operation, {}
        parameters = list(entry.get("parameters") or [])
        if parameters:
            mapping: dict[str, str] = {}
            for parameter in parameters:
                field = refs.get(f"op_input:{parameter}")
                if field is None:
                    continue
                source = str(field.value or "").strip()
                if source:
                    mapping[parameter] = source
            return operation, mapping
        if entry.get("variadic"):
            field = refs.get("op_sequence")
            if field is None:
                return operation, ()
            values = tuple(
                part.strip()
                for part in str(field.value or "").split(",")
                if part.strip()
            )
            return operation, values
        return operation, {}

    def _collect_node_form_payload() -> dict[str, Any]:
        node_type = str(node_type_select.value or "input")
        payload: dict[str, Any] = {
            "name": str(node_name_input.value or "").strip(),
            "node_type": node_type,
            "description": str(node_description_input.value or ""),
        }
        refs = form_state["refs"]
        if node_type == "input":
            value_field = refs.get("value")
            if value_field is None:
                raise InvalidParameterError("Input node value field is missing.")
            payload["value"] = parse_model_node_value(str(value_field.value or ""))
            return payload
        if node_type == "distribution":
            distribution_type, parameters, truncation = (
                _collect_distribution_form_definition()
            )
            payload.update(
                {
                    "distribution_type": distribution_type,
                    "parameters": parameters,
                    "truncation": truncation,
                }
            )
            return payload
        if node_type == "formula":
            expression_field = refs.get("expression")
            payload.update(
                {
                    "expression": str(expression_field.value or "")
                    if expression_field is not None
                    else "",
                    "inputs": _formula_mapping_from_refs(),
                    "rowwise": bool(refs["rowwise"].value),
                }
            )
            return payload
        if node_type == "operation":
            operation, inputs = _collect_operation_payload()
            payload.update(
                {
                    "operation": operation,
                    "inputs": inputs,
                    "rowwise": bool(refs["rowwise"].value),
                }
            )
            return payload
        if node_type == "output":
            mode = str(refs["output_mode"].value or "expression")
            if mode == "operation":
                operation, inputs = _collect_operation_payload()
                payload.update(
                    {
                        "operation": operation,
                        "inputs": inputs,
                        "rowwise": bool(refs["rowwise"].value),
                    }
                )
            else:
                expression_field = refs.get("expression")
                payload.update(
                    {
                        "expression": str(expression_field.value or "")
                        if expression_field is not None
                        else "",
                        "inputs": _formula_mapping_from_refs(),
                        "rowwise": bool(refs["rowwise"].value),
                    }
                )
            return payload
        raise InvalidParameterError(f"Unsupported node type {node_type!r}.")

    def save_node_handler() -> None:
        try:
            current = _edited_model_from_fields()
            payload = _collect_node_form_payload()
            target_name = payload["name"]
            original = form_state["original_name"]
            if original is None:
                updated = state.service.add_model_node(current, **payload)
                label = f"Add node {target_name!r}"
                message = f"Added node {target_name!r}"
            else:
                replace_payload = dict(payload)
                replace_payload["new_name"] = replace_payload.pop("name")
                updated = state.service.replace_model_node(
                    current, original, **replace_payload
                )
                if target_name != original:
                    label = f"Rename node {original!r} to {target_name!r}"
                    message = f"Renamed node {original!r} to {target_name!r}"
                else:
                    label = f"Update node {original!r}"
                    message = f"Updated node {original!r}"
            if state.edit_history is None:
                state.edit_history = ModelEditHistory(current)
            state.edit_history.apply(updated, label=label)
            state.editor_model = state.edit_history.current or updated
            state.structure_dirty = True
            state.editor_dirty = True
            state.selected_node = target_name
            refresh_structure_views(repopulate_selected=True)
            _update_dirty_badge()
            notify_success(state, message)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)

    def delete_node_handler() -> None:
        original = form_state["original_name"]
        if not original:
            notify_error(
                state,
                InvalidParameterError("Select a node to delete first."),
            )
            return
        try:
            current = _edited_model_from_fields()
            updated = state.service.remove_model_node(current, original)
            if state.edit_history is None:
                state.edit_history = ModelEditHistory(current)
            state.edit_history.apply(updated, label=f"Delete node {original!r}")
            state.editor_model = state.edit_history.current or updated
            state.structure_dirty = True
            state.editor_dirty = True
            state.selected_node = None
            clear_form_handler(update_status=False)
            refresh_structure_views(repopulate_selected=False)
            _update_dirty_badge()
            notify_success(state, f"Deleted node {original!r}")
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)

    def _restore_history_model(restored: Any) -> None:
        fields = _fields()
        model = _apply_fields_to_model(restored, fields)
        assert state.edit_history is not None
        state.edit_history.replace_current(model)
        state.editor_model = model
        state.structure_dirty = True
        state.editor_dirty = True
        if state.selected_node is not None and state.selected_node not in model:
            state.selected_node = None
        refresh_structure_views(repopulate_selected=True)
        _update_dirty_badge()

    def undo_handler() -> None:
        history = state.edit_history
        if history is None or not history.can_undo:
            notify_error(state, InvalidParameterError("Nothing to undo."))
            return
        label = history.undo_label
        try:
            restored = history.undo()
            _restore_history_model(restored)
            notify_success(state, f"Undid: {label}")
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)

    def redo_handler() -> None:
        history = state.edit_history
        if history is None or not history.can_redo:
            notify_error(state, InvalidParameterError("Nothing to redo."))
            return
        label = history.redo_label
        try:
            restored = history.redo()
            _restore_history_model(restored)
            notify_success(state, f"Redid: {label}")
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)

    def keyboard_handler(event: Any) -> None:
        action = getattr(event, "action", None)
        if action is None or not getattr(action, "keydown", False):
            return
        modifiers = getattr(event, "modifiers", None)
        if modifiers is None:
            return
        primary = bool(
            getattr(modifiers, "ctrl", False) or getattr(modifiers, "meta", False)
        )
        if not primary:
            return
        key = str(getattr(getattr(event, "key", None), "name", "") or "").lower()
        if key == "z":
            if getattr(modifiers, "shift", False):
                redo_handler()
            else:
                undo_handler()
        elif key == "y":
            redo_handler()

    def _parse_scenario_mapping_text(text: str, label: str) -> dict[str, Any]:
        raw = str(text or "").strip()
        if not raw:
            return {}
        value = parse_model_node_value(raw)
        if not isinstance(value, Mapping):
            raise InvalidParameterError(
                f'{label} must be a YAML/JSON mapping (for example {{"node": value}}).'
            )
        return {str(key): item for key, item in value.items()}

    def _scenario_mapping_text(value: Mapping[str, Any] | None) -> str:
        return format_model_node_value(dict(value)) if value else ""

    def _clear_scenario_validation() -> None:
        scenario_validation_container.clear()

    def _set_scenario_validation_errors(messages: Iterable[str]) -> None:
        scenario_validation_container.clear()
        with scenario_validation_container:
            for message in messages:
                ui.label(f"Error: {message}").classes("text-xs text-red-700")

    def _clear_scenario_form() -> None:
        scenario_state["original_name"] = None
        scenario_name_input.value = ""
        scenario_description_input.value = ""
        scenario_weight_input.value = 1.0
        scenario_inputs_input.value = ""
        scenario_distributions_input.value = ""
        scenario_settings_input.value = ""
        scenario_status_label.set_text("Select a scenario or click New scenario.")
        _clear_scenario_validation()

    def _populate_scenario_form(view: Any) -> None:
        scenario_state["original_name"] = view.name
        scenario_name_input.value = view.name
        scenario_description_input.value = view.description
        scenario_weight_input.value = float(view.weight)
        scenario_inputs_input.value = _scenario_mapping_text(view.inputs)
        scenario_distributions_input.value = _scenario_mapping_text(view.distributions)
        scenario_settings_input.value = _scenario_mapping_text(view.settings)
        scenario_status_label.set_text(f"Editing scenario: {view.name}")
        _clear_scenario_validation()

    def _render_scenario_list() -> None:
        scenario_list_container.clear()
        model = _editor_model_or_none()
        try:
            views = (
                state.service.list_model_scenarios(model) if model is not None else ()
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary rendering
            with scenario_list_container:
                ui.label(f"Could not read scenarios: {exc}").classes(
                    "text-xs text-red-700"
                )
            return
        with scenario_list_container:
            if not views:
                ui.label("No declared scenarios yet.").classes("text-xs text-slate-500")
                return
            for view in views:
                overrides: list[str] = []
                if view.inputs:
                    overrides.append(f"{len(view.inputs)} input(s)")
                if view.distributions:
                    overrides.append(f"{len(view.distributions)} distribution(s)")
                if view.settings:
                    overrides.append(f"{len(view.settings)} setting(s)")
                summary = f"{view.name} · weight {view.weight:g}"
                if view.description:
                    summary += f" — {view.description}"
                if overrides:
                    summary += f" · {', '.join(overrides)}"
                with ui.row().classes("w-full items-center justify-between gap-2"):
                    ui.label(summary).classes("text-xs skrisk-mono break-all").mark(
                        f"scenario-summary-{view.index}"
                    )
                    ui.button(
                        "Edit",
                        icon="edit",
                        on_click=lambda index=view.index: load_scenario_handler(index),
                    ).props("flat dense").mark(f"scenario-select-{view.index}")

    def _find_scenario_view(name: str) -> Any | None:
        model = _editor_model_or_none()
        if model is None:
            return None
        views = state.service.list_model_scenarios(model)
        return next((view for view in views if view.name == name), None)

    def refresh_scenario_ui() -> None:
        model = _editor_model_or_none()
        if model is None:
            scenario_state["original_name"] = None
            _render_scenario_list()
            return
        try:
            views = state.service.list_model_scenarios(model)
        except Exception as exc:  # noqa: BLE001 - inline validation feedback
            scenario_list_container.clear()
            with scenario_list_container:
                ui.label(f"Could not read scenarios: {exc}").classes(
                    "text-xs text-red-700"
                )
            return
        original = scenario_state.get("original_name")
        if original is not None and not any(view.name == original for view in views):
            scenario_state["original_name"] = None
            scenario_name_input.value = ""
            scenario_description_input.value = ""
            scenario_weight_input.value = 1.0
            scenario_inputs_input.value = ""
            scenario_distributions_input.value = ""
            scenario_settings_input.value = ""
            scenario_status_label.set_text("Select a scenario or click New scenario.")
            _clear_scenario_validation()
        _render_scenario_list()

    def new_scenario_handler() -> None:
        _clear_scenario_form()
        scenario_status_label.set_text("New scenario (unsaved)")
        scenario_name_input.value = ""

    def load_scenario_handler(index: int) -> None:
        model = _editor_model_or_none()
        if model is None:
            return
        views = state.service.list_model_scenarios(model)
        selected = next((view for view in views if view.index == index), None)
        if selected is None:
            return
        _populate_scenario_form(selected)

    def save_scenario_handler() -> None:
        try:
            current = _edited_model_from_fields()
            name = str(scenario_name_input.value or "").strip()
            description = str(scenario_description_input.value or "").strip()
            weight_raw = scenario_weight_input.value
            if weight_raw is None:
                raise InvalidParameterError("Scenario weight must be a finite number.")
            try:
                weight = float(weight_raw)
            except (TypeError, ValueError) as exc:
                raise InvalidParameterError(
                    "Scenario weight must be a finite non-negative number."
                ) from exc
            if not math.isfinite(weight) or weight < 0:
                raise InvalidParameterError(
                    "Scenario weight must be a finite non-negative number."
                )
            inputs = _parse_scenario_mapping_text(
                str(scenario_inputs_input.value or ""),
                "Input overrides",
            )
            distributions = _parse_scenario_mapping_text(
                str(scenario_distributions_input.value or ""),
                "Distribution overrides",
            )
            settings = _parse_scenario_mapping_text(
                str(scenario_settings_input.value or ""),
                "Settings overrides",
            )
            original = scenario_state.get("original_name")
            updated = state.service.set_model_scenario(
                current,
                name=name,
                description=description,
                weight=weight,
                inputs=inputs,
                distributions=distributions,
                settings=settings,
                original_name=original,
            )
            if state.edit_history is None:
                state.edit_history = ModelEditHistory(current)
            label = (
                f"Update scenario {original!r}"
                if original is not None
                else f"Add scenario {name!r}"
            )
            state.edit_history.apply(updated, label=label)
            state.editor_model = state.edit_history.current or updated
            saved_name = name
            scenario_state["original_name"] = saved_name
            state.structure_dirty = True
            state.editor_dirty = True
            refresh_structure_views(repopulate_selected=True)
            saved_view = _find_scenario_view(saved_name)
            if saved_view is not None:
                _populate_scenario_form(saved_view)
            _update_dirty_badge()
            notify_success(state, f"Saved scenario {saved_name!r}")
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            scenario_status_label.set_text("Scenario validation failed")
            _set_scenario_validation_errors((str(exc),))
            notify_error(state, exc)

    def delete_scenario_handler() -> None:
        original = scenario_state.get("original_name")
        if not original:
            notify_error(
                state,
                InvalidParameterError("Load an existing scenario before deleting."),
            )
            return
        try:
            current = _edited_model_from_fields()
            updated = state.service.remove_model_scenario(current, original)
            if state.edit_history is None:
                state.edit_history = ModelEditHistory(current)
            state.edit_history.apply(updated, label=f"Remove scenario {original!r}")
            state.editor_model = state.edit_history.current or updated
            scenario_state["original_name"] = None
            state.structure_dirty = True
            state.editor_dirty = True
            _clear_scenario_form()
            refresh_structure_views(repopulate_selected=True)
            _update_dirty_badge()
            notify_success(state, f"Removed scenario {original!r}")
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            scenario_status_label.set_text("Scenario validation failed")
            _set_scenario_validation_errors((str(exc),))
            notify_error(state, exc)

    def refresh_structure_views(*, repopulate_selected: bool = True) -> None:
        history = state.edit_history
        undo_button.set_enabled(bool(history is not None and history.can_undo))
        redo_button.set_enabled(bool(history is not None and history.can_redo))
        if history is None:
            history_label.set_text("No structural edits yet")
        else:
            parts: list[str] = []
            if history.undo_label:
                parts.append(f"Undo: {history.undo_label}")
            if history.redo_label:
                parts.append(f"Redo: {history.redo_label}")
            history_label.set_text(
                " · ".join(parts) if parts else "No structural edits yet"
            )
        model = state.editor_model
        if model is None:
            node_list_container.clear()
            with node_list_container:
                ui.label("No model loaded. Open a model or create a draft.").classes(
                    "text-sm text-slate-500"
                )
            graph_summary_label.set_text("No model loaded")
            graph_edges_label.set_text("Edges: none")
            graph_element.update_graph(
                {
                    "nodes": [],
                    "edges": [],
                    "width": 600.0,
                    "height": 300.0,
                    "error_count": 0,
                    "warning_count": 0,
                    "has_cycle": False,
                },
                selected_node="",
            )
            refresh_correlation_ui()
            refresh_scenario_ui()
            return
        report = None
        try:
            report = state.service.validate_model_object(model)
            state.last_validation = report
            source = (
                _relative_path(state.persisted_path or state.open_document.path)
                if state.open_document is not None
                else "draft"
            )
            state.last_validation_source = source
            render_validation_panel(validation_container, report, source=source)
        except Exception as exc:  # noqa: BLE001 - inline validation feedback
            state.last_validation = None
            state.last_validation_source = None
            render_validation_panel(
                validation_container,
                None,
                error_message=str(exc),
            )
        graph = state.service.model_graph(model, report)
        graph_data = graph.to_dict()
        graph_element.update_graph(graph_data, selected_node=state.selected_node)
        summary = (
            f"{len(graph.nodes)} nodes · {len(graph.edges)} edges · "
            f"{graph.error_count} error(s) · {graph.warning_count} warning(s)"
        )
        if graph.has_cycle:
            summary += " · cycle detected"
        graph_summary_label.set_text(summary)
        edge_descriptions = [
            f"{edge.source} → {edge.target}"
            + (f" ({edge.label})" if edge.label else "")
            + (" [invalid]" if edge.invalid else "")
            + (" [cycle]" if edge.cycle else "")
            for edge in graph.edges
        ]
        graph_edges_label.set_text("Edges: " + (", ".join(edge_descriptions) or "none"))
        error_nodes = {
            issue.node
            for issue in (report.errors if report is not None else ())
            if issue.node
        }
        warning_nodes = {
            issue.node
            for issue in (report.warnings if report is not None else ())
            if issue.node
        }
        nodes = state.service.list_model_nodes(model)
        node_list_container.clear()
        with node_list_container:
            if not nodes:
                ui.label("No nodes yet. Click Add node to create one.").classes(
                    "text-sm text-slate-500"
                )
            for node in nodes:
                label = f"{node.name} · {node.node_type}"
                if node.name in error_nodes:
                    label += " · error"
                if node.name in warning_nodes:
                    label += " · warning"
                icon = "error" if node.name in error_nodes else "schema"
                color_class = (
                    "text-red-700" if node.name in error_nodes else "text-slate-800"
                )
                button = (
                    ui.button(
                        label,
                        icon=icon,
                        on_click=lambda name=node.name: select_node_handler(name),
                    )
                    .props("flat align=left no-caps dense")
                    .classes(f"w-full text-xs {color_class}")
                )
                button.mark(f"node-select-{node.name}")
        _render_model_details(state.open_document)
        refresh_correlation_ui()
        refresh_scenario_ui()
        if repopulate_selected:
            if state.selected_node is not None and state.selected_node in model:
                _populate_node_form(
                    state.service.model_node(model, state.selected_node)
                )
            else:
                state.selected_node = None
                clear_form_handler(update_status=False)

    def _render_fit_results(artifacts: Any) -> None:
        fit_results_container.clear()
        results = list(artifacts.results)
        with fit_results_container:
            if not results:
                ui.label("No candidate fits succeeded.").classes("text-sm text-red-700")
                return
            best = results[0]
            ui.label(
                f"Best fit: {best.distribution} · AIC {best.aic:.3f} · "
                f"BIC {best.bic:.3f}"
            ).classes("text-sm font-semibold text-green-700").mark("fit-best")
            for warning in artifacts.payload.get("warnings") or []:
                ui.label(f"Warning: {warning}").classes("text-xs text-amber-700").mark(
                    "fit-warning"
                )
            rows: list[dict[str, Any]] = []
            for rank, fit in enumerate(results, 1):
                fit_data = fit.to_dict()
                rows.append(
                    {
                        "rank": rank,
                        "distribution": fit.distribution,
                        "method": fit.method,
                        "parameters": json.dumps(
                            fit_data["parameters"], sort_keys=True
                        ),
                        "aic": round(float(fit.aic), 4),
                        "bic": round(float(fit.bic), 4),
                        "ks_pvalue": fit.ks_pvalue,
                        "ad_pvalue": fit.anderson_darling_pvalue,
                        "warnings": "; ".join(fit.warnings),
                    }
                )
            ui.table(
                columns=[
                    {
                        "name": "rank",
                        "label": "#",
                        "field": "rank",
                        "align": "left",
                    },
                    {
                        "name": "distribution",
                        "label": "Distribution",
                        "field": "distribution",
                        "align": "left",
                    },
                    {
                        "name": "method",
                        "label": "Method",
                        "field": "method",
                        "align": "left",
                    },
                    {
                        "name": "parameters",
                        "label": "Parameters",
                        "field": "parameters",
                        "align": "left",
                    },
                    {
                        "name": "aic",
                        "label": "AIC",
                        "field": "aic",
                        "align": "right",
                    },
                    {
                        "name": "bic",
                        "label": "BIC",
                        "field": "bic",
                        "align": "right",
                    },
                    {
                        "name": "ks_pvalue",
                        "label": "KS p",
                        "field": "ks_pvalue",
                        "align": "right",
                    },
                    {
                        "name": "ad_pvalue",
                        "label": "AD p",
                        "field": "ad_pvalue",
                        "align": "right",
                    },
                    {
                        "name": "warnings",
                        "label": "Warnings",
                        "field": "warnings",
                        "align": "left",
                    },
                ],
                rows=rows,
                row_key="rank",
                pagination=0,
            ).classes("w-full").mark("fit-results-table")
            ui.label("Create a distribution node from a ranked fit:").classes(
                "text-sm font-semibold mt-2"
            )
            for rank, fit in enumerate(results, 1):
                fit_data = fit.to_dict()
                with ui.row().classes("w-full items-center justify-between gap-2"):
                    ui.label(
                        f"#{rank} {fit.distribution} · AIC {fit.aic:.3f} · "
                        f"{json.dumps(fit_data['parameters'], sort_keys=True)}"
                    ).classes("text-xs skrisk-mono break-all")
                    ui.button(
                        f"Use {fit.distribution} fit",
                        icon="add_circle",
                        on_click=lambda selected=fit, position=rank: fit_use_handler(
                            selected, position
                        ),
                    ).props("flat dense").mark(
                        f"fit-use-{fit.distribution}",
                        f"fit-use-rank-{rank}",
                    )

    def on_fit_node_name_change() -> None:
        if not fit_state["updating_name"]:
            fit_state["node_name_custom"] = True

    async def fit_upload_handler(event: Any) -> None:
        try:
            data = bytes(await event.file.read())
            filename = str(event.file.name)
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)
            return
        fit_state["data"] = data
        fit_state["filename"] = filename
        fit_state["inspection"] = None
        fit_state["artifacts"] = None
        fit_run_button.set_enabled(True)
        fit_results_container.clear()
        fit_upload_summary_label.set_text(f"Reading {filename} ({len(data)} bytes)...")
        fit_status_label.set_text("Inspecting uploaded sample data...")
        try:
            inspection = await run.io_bound(
                state.service.inspect_fit_upload,
                data,
                filename,
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            fit_upload_summary_label.set_text(
                f"Uploaded {filename} ({len(data)} bytes)"
            )
            fit_status_label.set_text(f"Error: {exc}")
            notify_error(state, exc)
            return
        fit_state["inspection"] = inspection
        fit_upload_summary_label.set_text(
            f"Uploaded {inspection.filename} · {inspection.n_rows} rows · "
            f"columns: {', '.join(inspection.columns) or '—'}"
        )
        fit_status_label.set_text(
            "Sample dataset loaded. Select candidates and click Run fit."
        )
        if len(inspection.columns) == 1:
            fit_column_input.value = inspection.columns[0]

    async def fit_run_handler() -> None:
        if fit_state["data"] is None:
            message = "Upload a CSV, TSV or XLSX sample dataset first."
            fit_status_label.set_text(f"Error: {message}")
            notify_error(state, InvalidParameterError(message))
            return
        selected_candidates = fit_candidates_select.value
        if isinstance(selected_candidates, str):
            candidates = [selected_candidates]
        elif selected_candidates:
            candidates = [str(item) for item in selected_candidates]
        else:
            candidates = []
        column = str(fit_column_input.value or "").strip() or None
        method = str(fit_method_select.value or "mle")
        seed_value = fit_seed_input.value
        seed = int(seed_value) if seed_value is not None else 0
        nmc_value = fit_nmc_input.value
        nmc = int(nmc_value) if nmc_value is not None else 0
        fit_run_button.disable()
        fit_status_label.set_text(
            "Fitting candidate distributions in a background worker..."
        )
        fit_results_container.clear()
        try:
            artifacts = await run.io_bound(
                state.service.fit_uploaded_data,
                fit_state["data"],
                fit_state["filename"],
                column=column,
                candidates=candidates,
                method=method,
                seed=seed,
                n_mc_samples=nmc,
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            fit_state["artifacts"] = None
            fit_status_label.set_text(f"Error: {exc}")
            notify_error(state, exc)
            return
        finally:
            fit_run_button.enable()
        fit_state["artifacts"] = artifacts
        best = artifacts.results.best
        best_text = f" · best: {best.distribution}" if best is not None else ""
        fit_status_label.set_text(
            f"Fitted {len(artifacts.results)} candidate(s) to "
            f"{artifacts.n_observations} observations{best_text}"
        )
        if best is not None and not fit_state["node_name_custom"]:
            fit_state["updating_name"] = True
            try:
                fit_node_name_input.value = f"fitted_{best.distribution}"
            finally:
                fit_state["updating_name"] = False
        _render_fit_results(artifacts)

    def fit_use_handler(fit: Any, rank: int) -> None:
        try:
            current = _edited_model_from_fields()
            if fit_state["node_name_custom"]:
                node_name = (
                    str(fit_node_name_input.value or "").strip()
                    or f"fitted_{fit.distribution}"
                )
            else:
                node_name = f"fitted_{fit.distribution}"
            filename = str(fit_state["filename"] or "uploaded dataset")
            description = (
                f"Fitted {fit.distribution} distribution from {filename} "
                f"(AIC {fit.aic:.3f}, BIC {fit.bic:.3f}, method {fit.method}, "
                f"rank #{rank})"
            )
            updated = state.service.create_fitted_distribution_node(
                current,
                name=node_name,
                fit=fit,
                description=description,
            )
            if state.edit_history is None:
                state.edit_history = ModelEditHistory(current)
            state.edit_history.apply(
                updated,
                label=f"Add fitted distribution node {node_name!r}",
            )
            state.editor_model = state.edit_history.current or updated
            state.structure_dirty = True
            state.editor_dirty = True
            state.selected_node = node_name
            refresh_structure_views(repopulate_selected=True)
            _update_dirty_badge()
            notify_success(
                state,
                f"Created fitted {fit.distribution} distribution node {node_name!r}",
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)

    def _correlation_distribution_nodes() -> list[str]:
        model = _editor_model_or_none()
        if model is None:
            return []
        return [
            view.name
            for view in state.service.list_model_nodes(model)
            if view.node_type == "distribution"
        ]

    def _resize_correlation_matrix(
        nodes: list[str],
        previous_nodes: list[str],
        previous_matrix: list[list[float]],
    ) -> list[list[float]]:
        size = len(nodes)
        matrix = [
            [1.0 if row == column else 0.0 for column in range(size)]
            for row in range(size)
        ]
        old_index = {node: index for index, node in enumerate(previous_nodes)}
        if previous_matrix and len(previous_matrix) == len(previous_nodes):
            for row in range(size):
                for column in range(row + 1, size):
                    value = 0.0
                    old_row = old_index.get(nodes[row])
                    old_column = old_index.get(nodes[column])
                    if (
                        old_row is not None
                        and old_column is not None
                        and old_row < len(previous_matrix)
                        and old_column < len(previous_matrix[old_row])
                    ):
                        value = float(previous_matrix[old_row][old_column])
                    matrix[row][column] = value
                    matrix[column][row] = value
        return matrix

    def _correlation_heatmap_options(
        nodes: list[str],
        matrix: list[list[float]],
    ) -> dict[str, Any]:
        size = len(nodes)
        data: list[list[Any]] = []
        for row in range(size):
            for column in range(size):
                value = 0.0
                if row < len(matrix) and column < len(matrix[row]):
                    candidate = matrix[row][column]
                    if isinstance(candidate, numbers.Real) and math.isfinite(
                        float(candidate)
                    ):
                        value = float(candidate)
                data.append([row, column, value])
        return {
            "title": {
                "text": "Target Spearman correlation heatmap",
                "left": "center",
                "textStyle": {"fontSize": 13},
            },
            "tooltip": {"position": "top"},
            "grid": {"left": 80, "right": 90, "top": 55, "bottom": 55},
            "xAxis": {
                "type": "category",
                "data": nodes,
                "splitArea": {"show": True},
            },
            "yAxis": {
                "type": "category",
                "data": nodes,
                "splitArea": {"show": True},
            },
            "visualMap": {
                "min": -1,
                "max": 1,
                "calculable": True,
                "orient": "vertical",
                "right": 0,
                "top": "center",
                "inRange": {"color": ["#2563eb", "#f8fafc", "#dc2626"]},
            },
            "series": [
                {
                    "name": "Target Spearman rho",
                    "type": "heatmap",
                    "data": data,
                    "label": {"show": True},
                }
            ],
        }

    def _render_correlation_matrix_grid() -> None:
        correlation_matrix_container.clear()
        nodes = list(correlation_state["nodes"])
        matrix = correlation_state["matrix"]
        correlation_state["cells"] = {}
        correlation_state["mirror_labels"] = {}
        with correlation_matrix_container:
            if len(nodes) < 2:
                ui.label(
                    "Select at least two distribution nodes to edit a correlation matrix."
                ).classes("text-sm text-slate-500")
                return
            with ui.grid(columns=len(nodes) + 1).classes("gap-2 items-center"):
                ui.label("").classes("text-xs")
                for node in nodes:
                    ui.label(node).classes(
                        "text-xs font-semibold skrisk-mono text-center break-all"
                    )
                for row in range(len(nodes)):
                    ui.label(nodes[row]).classes("text-xs font-semibold skrisk-mono")
                    for column in range(len(nodes)):
                        if row == column:
                            ui.label("1.00").classes(
                                "text-xs text-center text-slate-500"
                            )
                            continue
                        if column < row:
                            value = 0.0
                            if row < len(matrix) and column < len(matrix[row]):
                                value = matrix[row][column]
                            mirror = ui.label(f"{value:.2f}").classes(
                                "text-xs text-center text-slate-500"
                            )
                            correlation_state["mirror_labels"][(row, column)] = mirror
                            continue
                        value = 0.0
                        if row < len(matrix) and column < len(matrix[row]):
                            value = matrix[row][column]
                        cell = (
                            ui.number(
                                value=value,
                                min=-1.0,
                                max=1.0,
                                step=0.05,
                                format="%.2f",
                                on_change=lambda event, r=row, c=column: (
                                    on_correlation_cell_change(r, c, event.value)
                                ),
                            )
                            .props("outlined dense")
                            .classes("w-24")
                            .mark(f"corr-cell-{row}-{column}")
                        )
                        correlation_state["cells"][(row, column)] = cell

    def _update_correlation_validation_and_heatmap() -> None:
        correlation_validation_container.clear()
        correlation_heatmap_container.clear()
        model = _editor_model_or_none()
        nodes = list(correlation_state["nodes"])
        matrix = correlation_state["matrix"]
        if model is None:
            correlation_save_button.disable()
            correlation_remove_button.disable()
            with correlation_validation_container:
                ui.label("Open or create a model to edit correlation groups.").classes(
                    "text-sm text-slate-500"
                ).mark("correlation-empty")
            return
        validation = state.service.validate_model_correlation(
            model,
            nodes,
            matrix,
            group_index=correlation_state["group_index"],
        )
        with correlation_validation_container:
            if len(nodes) >= 2 and validation.errors:
                ui.label("Invalid correlation matrix").classes(
                    "text-sm font-semibold text-red-700"
                ).mark("correlation-invalid")
                for error in validation.errors:
                    ui.label(f"Error: {error}").classes("text-xs text-red-700").mark(
                        "correlation-error"
                    )
            elif len(nodes) >= 2:
                eigenvalue_text = (
                    f" · min eigenvalue {validation.minimum_eigenvalue:.4g}"
                    if validation.minimum_eigenvalue is not None
                    else ""
                )
                ui.label(f"Valid correlation matrix{eigenvalue_text}").classes(
                    "text-sm font-semibold text-green-700"
                ).mark("correlation-valid")
            else:
                ui.label(
                    "Select at least two distribution nodes to validate a matrix."
                ).classes("text-xs text-slate-500")
            for warning in validation.warnings:
                ui.label(f"Warning: {warning}").classes("text-xs text-amber-700").mark(
                    "correlation-warning"
                )
        correlation_save_button.set_enabled(len(nodes) >= 2 and validation.is_valid)
        correlation_remove_button.set_enabled(
            correlation_state["group_index"] is not None
        )
        with correlation_heatmap_container:
            if len(nodes) >= 2 and matrix:
                ui.echart(_correlation_heatmap_options(nodes, matrix)).classes(
                    "w-full h-80"
                ).mark("correlation-heatmap")
            else:
                ui.label(
                    "Heatmap appears after selecting at least two distribution nodes."
                ).classes("text-xs text-slate-500")

    def _render_correlation_groups() -> None:
        correlation_groups_container.clear()
        model = _editor_model_or_none()
        groups = (
            state.service.list_model_correlations(model) if model is not None else ()
        )
        with correlation_groups_container:
            if not groups:
                ui.label("No correlation groups defined yet.").classes(
                    "text-xs text-slate-500"
                )
                return
            for group in groups:
                off_diagonal = [
                    f"{group.nodes[row]}~{group.nodes[column]}={group.matrix[row][column]:.2f}"
                    for row in range(len(group.nodes))
                    for column in range(row + 1, len(group.nodes))
                    if row < len(group.matrix) and column < len(group.matrix[row])
                ]
                with ui.row().classes("w-full items-center justify-between gap-2"):
                    ui.label(
                        f"correlation[{group.index}]: {', '.join(group.nodes)}"
                        + (" · " + ", ".join(off_diagonal) if off_diagonal else "")
                    ).classes("text-xs skrisk-mono break-all")
                    ui.button(
                        "Edit",
                        icon="edit",
                        on_click=lambda index=group.index: load_correlation_group(
                            index
                        ),
                    ).props("flat dense").mark(f"correlation-group-{group.index}")

    def _load_correlation_group(index: int) -> None:
        model = _editor_model_or_none()
        if model is None:
            return
        groups = state.service.list_model_correlations(model)
        selected = next((group for group in groups if group.index == index), None)
        if selected is None:
            return
        correlation_state["group_index"] = index
        correlation_state["nodes"] = list(selected.nodes)
        correlation_state["matrix"] = [
            [float(value) for value in row] for row in selected.matrix
        ]
        correlation_state["touched"] = True
        correlation_state["updating"] = True
        try:
            correlation_nodes_select.value = list(selected.nodes)
        finally:
            correlation_state["updating"] = False
        _render_correlation_matrix_grid()
        _update_correlation_validation_and_heatmap()

    def refresh_correlation_ui() -> None:
        model = _editor_model_or_none()
        distribution_nodes = _correlation_distribution_nodes()
        current_nodes = [
            node for node in correlation_state["nodes"] if node in distribution_nodes
        ]
        if current_nodes != correlation_state["nodes"]:
            correlation_state["matrix"] = _resize_correlation_matrix(
                current_nodes,
                list(correlation_state["nodes"]),
                correlation_state["matrix"],
            )
            correlation_state["nodes"] = current_nodes
        groups = (
            state.service.list_model_correlations(model) if model is not None else ()
        )
        if correlation_state["group_index"] is not None and correlation_state[
            "group_index"
        ] >= len(groups):
            correlation_state["group_index"] = None
        correlation_state["updating"] = True
        try:
            correlation_nodes_select.set_options(
                {name: name for name in distribution_nodes},
                value=list(correlation_state["nodes"]),
            )
        finally:
            correlation_state["updating"] = False
        if (
            not correlation_state["touched"]
            and not correlation_state["nodes"]
            and groups
        ):
            _load_correlation_group(groups[0].index)
        _render_correlation_groups()
        _render_correlation_matrix_grid()
        _update_correlation_validation_and_heatmap()

    def on_correlation_nodes_change() -> None:
        if correlation_state["updating"]:
            return
        selected = correlation_nodes_select.value
        if isinstance(selected, str):
            nodes = [selected]
        elif selected:
            nodes = [str(node) for node in selected]
        else:
            nodes = []
        correlation_state["matrix"] = _resize_correlation_matrix(
            nodes,
            list(correlation_state["nodes"]),
            correlation_state["matrix"],
        )
        correlation_state["nodes"] = nodes
        correlation_state["touched"] = True
        _render_correlation_matrix_grid()
        _update_correlation_validation_and_heatmap()

    def on_correlation_cell_change(row: int, column: int, value: Any) -> None:
        if correlation_state["updating"]:
            return
        matrix = correlation_state["matrix"]
        try:
            numeric = float(value) if value is not None else math.nan
        except (TypeError, ValueError):
            numeric = math.nan
        if row < len(matrix) and column < len(matrix[row]):
            matrix[row][column] = numeric
        if column < len(matrix) and row < len(matrix[column]):
            matrix[column][row] = numeric
        mirror = correlation_state.get("mirror_labels", {}).get((column, row))
        if mirror is not None:
            mirror.set_text(f"{numeric:.2f}" if math.isfinite(numeric) else "nan")
        _update_correlation_validation_and_heatmap()

    def load_correlation_group(index: int) -> None:
        _load_correlation_group(index)

    def new_correlation_handler() -> None:
        correlation_state["group_index"] = None
        correlation_state["nodes"] = []
        correlation_state["matrix"] = []
        correlation_state["touched"] = True
        correlation_state["updating"] = True
        try:
            correlation_nodes_select.value = []
        finally:
            correlation_state["updating"] = False
        _render_correlation_matrix_grid()
        _update_correlation_validation_and_heatmap()

    def save_correlation_handler() -> None:
        try:
            current = _edited_model_from_fields()
            nodes = list(correlation_state["nodes"])
            matrix = correlation_state["matrix"]
            group_index = correlation_state["group_index"]
            validation = state.service.validate_model_correlation(
                current,
                nodes,
                matrix,
                group_index=group_index,
            )
            if not validation.is_valid:
                _update_correlation_validation_and_heatmap()
                raise InvalidParameterError(
                    "Correlation group is invalid: " + "; ".join(validation.errors)
                )
            updated = state.service.set_model_correlation(
                current,
                nodes,
                matrix,
                group_index=group_index,
            )
            if state.edit_history is None:
                state.edit_history = ModelEditHistory(current)
            label = (
                f"Update correlation group {group_index}"
                if group_index is not None
                else f"Add correlation group ({', '.join(nodes)})"
            )
            state.edit_history.apply(updated, label=label)
            state.editor_model = state.edit_history.current or updated
            saved_index = (
                group_index
                if group_index is not None
                else len(state.service.list_model_correlations(current)) - 1
            )
            if saved_index < 0:
                saved_index = 0
            correlation_state["group_index"] = saved_index
            correlation_state["touched"] = True
            state.structure_dirty = True
            state.editor_dirty = True
            refresh_structure_views(repopulate_selected=True)
            _update_dirty_badge()
            notify_success(
                state,
                f"Saved correlation group {saved_index}: {', '.join(nodes)}",
            )
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)

    def remove_correlation_handler() -> None:
        group_index = correlation_state["group_index"]
        if group_index is None:
            notify_error(
                state,
                InvalidParameterError("Load an existing correlation group first."),
            )
            return
        try:
            current = _edited_model_from_fields()
            updated = state.service.remove_model_correlation(current, group_index)
            if state.edit_history is None:
                state.edit_history = ModelEditHistory(current)
            state.edit_history.apply(
                updated, label=f"Remove correlation group {group_index}"
            )
            state.editor_model = state.edit_history.current or updated
            correlation_state["group_index"] = None
            correlation_state["nodes"] = []
            correlation_state["matrix"] = []
            correlation_state["touched"] = False
            state.structure_dirty = True
            state.editor_dirty = True
            refresh_structure_views(repopulate_selected=True)
            _update_dirty_badge()
            notify_success(state, f"Removed correlation group {group_index}")
        except Exception as exc:  # noqa: BLE001 - UI boundary notification
            notify_error(state, exc)

    refresh_recent_models()
    refresh_templates()
    if state.open_document is not None:
        fields = state.editor_values or _editor_snapshot_fields(state.open_document)
        state.editor_snapshot = state.editor_snapshot or _editor_snapshot_fields(
            state.open_document
        )
        state.editor_values = dict(fields)
        _set_fields(fields)
        source = _relative_path(state.open_document.path)
        model_path_input.value = source
        save_path_input.value = source
        duplicate_path_input.value = _duplicate_filename(source)
        editor_title_label.set_text(
            f"Editing: {state.open_document.metadata.get('title') or state.open_document.path.name}"
        )
        _update_dirty_badge()
        _render_model_details(state.open_document)
        render_validation_panel(
            validation_container,
            state.last_validation or state.open_document.validation,
            source=state.last_validation_source or source,
        )

    refresh_structure_views(repopulate_selected=True)
