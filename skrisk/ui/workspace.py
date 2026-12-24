"""NiceGUI workspace components for opening, editing and saving YAML models."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from nicegui import ui

from ..exceptions import InvalidParameterError
from ..services import metadata_editor_fields

__all__ = ["build_model_workspace", "render_validation_panel"]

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

    async def _upload_dispatch(event: Any) -> None:
        await upload_handler(event)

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
            ).props("accept=.yaml,.yml").classes("w-full").mark("upload-model")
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

    def _fields() -> dict[str, str]:
        return {
            "title": str(title_input.value or ""),
            "description": str(description_input.value or ""),
            "authors": str(authors_input.value or ""),
            "assumptions": str(assumptions_input.value or ""),
            "citations": str(citations_input.value or ""),
        }

    def _set_fields(values: dict[str, str]) -> None:
        updating["active"] = True
        title_input.value = values.get("title", "")
        description_input.value = values.get("description", "")
        authors_input.value = values.get("authors", "")
        assumptions_input.value = values.get("assumptions", "")
        citations_input.value = values.get("citations", "")
        updating["active"] = False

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
            state.editor_dirty = bool(changed or state.persisted_path is None)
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
            ui.label(f"Model: {title}").classes("text-base font-semibold")
            ui.label(f"Model hash: {document.model_hash}").classes(
                "text-xs skrisk-mono"
            )
            ui.label(
                "Outputs: " + (", ".join(str(item) for item in document.outputs) or "—")
            ).classes("text-sm text-slate-600")
            ui.label(
                f"Path: {_relative_path(document.path)} · "
                f"{len(document.nodes)} nodes · {document.size_bytes} bytes"
            ).classes("text-xs text-slate-500")

    def _load_document(document: Any, *, persisted: bool) -> None:
        state.open_document = document
        state.persisted_path = document.path if persisted else None
        state.editor_dirty = not persisted
        state.editor_snapshot = metadata_editor_fields(document.metadata)
        state.editor_values = dict(state.editor_snapshot)
        state.last_validation = document.validation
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

    def _edited_model_from_fields() -> Any:
        if state.open_document is None:
            raise InvalidParameterError(
                "Open or create a model before editing metadata."
            )
        fields = _fields()
        state.editor_values = fields
        return state.service.update_model_metadata(
            state.open_document.model,
            title=fields["title"],
            description=fields["description"],
            authors=fields["authors"],
            assumptions=fields["assumptions"],
            citations=fields["citations"],
        )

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
        snapshot = state.editor_snapshot or metadata_editor_fields(
            state.open_document.metadata
        )
        state.editor_values = dict(snapshot)
        _set_fields(state.editor_snapshot or snapshot)
        state.editor_dirty = state.persisted_path is None
        _update_dirty_badge()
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
                with ui.row().classes("w-full items-center justify-between gap-2"):
                    with ui.column().classes("gap-0"):
                        ui.label(template.title).classes("text-sm font-semibold")
                        ui.label(template.key).classes("text-xs skrisk-mono")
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

    refresh_recent_models()
    refresh_templates()
    if state.open_document is not None:
        fields = state.editor_values or metadata_editor_fields(
            state.open_document.metadata
        )
        state.editor_snapshot = state.editor_snapshot or metadata_editor_fields(
            state.open_document.metadata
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
