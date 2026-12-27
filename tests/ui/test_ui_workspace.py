import asyncio
import os
from pathlib import Path

import pytest
from skrisk.schema import load_model

pytest.importorskip("nicegui")

from nicegui.elements.upload_files import SmallFileUpload  # noqa: E402
from nicegui.testing import User  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")


def _workspace() -> Path:
    return Path(os.environ["SKRISK_UI_WORKSPACE"])


def _input_value(user: User, marker: str):
    with user:
        elements = user.find(marker).elements
        assert elements
        return next(iter(elements)).value


async def test_workspace_renders_files_templates_upload_and_metadata_editor(user: User):
    await user.open("/model")
    for expected in (
        "Model workspace",
        "Workspace files",
        "Model path",
        "Open model",
        "Validate",
        "Recent models",
        "Reference templates",
        "Starter model",
        "Import from upload",
        "Metadata editor",
        "Title",
        "Description",
        "Authors (one per line)",
        "Assumptions (one per line)",
        "Citations (one per line)",
        "Organization",
        "Prepared for",
        "Units (one node=unit per line)",
        "Model settings",
        "Default seed (integer or quoted string)",
        "Default simulations",
        "Default sampler",
        "Scenario editor",
        "New scenario",
        "Scenario name",
        "Scenario weight",
        "Input overrides (JSON/YAML mapping)",
        "Distribution overrides (JSON/YAML mapping)",
        "Settings overrides (JSON/YAML mapping)",
        "Save model",
        "Export YAML",
        "Duplicate model",
    ):
        await user.should_see(expected)


async def test_create_edit_validate_save_duplicate_and_export_model(user: User):
    workspace = _workspace()
    await user.open("/model")

    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")
    await user.should_see("Unsaved changes")
    await user.should_see("Valid model")

    user.find("metadata-title").clear().type("Workspace Created Model")
    user.find("metadata-description").clear().type("Created in the workspace UI.")
    user.find("metadata-authors").clear().type("Alice Example\nBob Example")
    user.find("metadata-assumptions").clear().type("Assumption one\nAssumption two")
    user.find("metadata-citations").clear().type("Citation one\nCitation two")
    user.find("save-path").clear().type("saved/created-model.yaml")
    user.find("validate-edited").click()
    await user.should_see("Model is valid")
    user.find("save-model").click()
    await user.should_see("Saved saved/created-model.yaml")

    saved_path = workspace / "saved" / "created-model.yaml"
    assert saved_path.is_file()
    saved_model = load_model(saved_path)
    assert saved_model.metadata["title"] == "Workspace Created Model"
    assert saved_model.metadata["description"] == "Created in the workspace UI."
    assert saved_model.metadata["authors"] == ["Alice Example", "Bob Example"]
    assert saved_model.metadata["assumptions"] == [
        "Assumption one",
        "Assumption two",
    ]
    assert saved_model.metadata["citations"] == ["Citation one", "Citation two"]
    assert saved_model.output_names == ("revenue",)
    assert saved_model.node_names == (
        "unit_price",
        "demand",
        "revenue",
    )
    assert _input_value(user, "metadata-title") == "Workspace Created Model"

    user.find("duplicate-path").clear().type("saved/created-copy.yaml")
    user.find("duplicate-model").click()
    await user.should_see("Duplicated model to saved/created-copy.yaml")
    copy_path = workspace / "saved" / "created-copy.yaml"
    assert copy_path.is_file()
    assert load_model(copy_path).metadata["title"] == "Workspace Created Model"

    user.find("export-yaml").click()
    response = await user.download.next()
    exported = response.content.decode("utf-8")
    assert "title: Workspace Created Model" in exported
    assert "format_version: 1" in exported
    assert "revenue" in exported


async def test_open_existing_model_edit_metadata_and_save_without_data_loss(user: User):
    workspace = _workspace()
    await user.open("/model")
    user.find("open-model").click()
    await user.should_see("Opened miller.yaml")
    await user.should_see("Miller Contract Bidding Model")
    assert _input_value(user, "metadata-title") == "Miller Contract Bidding Model"
    title_before = load_model(workspace / "examples/models/miller.yaml")
    original_nodes = title_before.node_names
    original_outputs = title_before.output_names
    original_seed = title_before.seed
    original_nsim = title_before.nsim

    user.find("metadata-title").clear().type("Edited Miller Workspace Model")
    user.find("metadata-description").clear().type("Updated in the metadata editor.")
    assert (
        "Unsaved changes"
        in user.find("dirty-state").elements.__iter__().__next__().text
    )
    user.find("save-model").click()
    await user.should_see("Saved examples/models/miller.yaml")
    await user.should_see("Saved")

    reloaded = load_model(workspace / "examples/models/miller.yaml")
    assert reloaded.metadata["title"] == "Edited Miller Workspace Model"
    assert reloaded.metadata["description"] == "Updated in the metadata editor."
    assert reloaded.node_names == original_nodes
    assert reloaded.output_names == original_outputs
    assert reloaded.seed == original_seed
    assert reloaded.nsim == original_nsim


async def test_invalid_model_errors_appear_in_panel_and_block_run(user: User):
    workspace = _workspace()
    invalid_path = workspace / "invalid-node.yaml"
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
    await user.open("/model")
    user.find("model-path").clear().type("invalid-node.yaml")
    user.find("open-model").click()
    await user.should_see("Invalid model")
    await user.should_see("cost")
    await user.should_see("invalid_parameter")
    assert user.notify.contains("Error:")

    syntax_path = workspace / "invalid-syntax.yaml"
    syntax_path.write_text("format_version: 1\noutputs: [unclosed\n", encoding="utf-8")
    user.find("model-path").clear().type("invalid-syntax.yaml")
    user.find("open-model").click()
    await user.should_see("yaml_syntax")

    await user.open("/run")
    user.find("run-model-path").clear().type("invalid-node.yaml")
    user.find("run-output-dir").clear().type("runs/should-not-exist")
    user.find("run-nsim").clear().type("10")
    user.find("run-simulation").click()
    await user.should_see("Cannot run an invalid model")
    await user.should_see("Invalid model")
    assert not (workspace / "runs" / "should-not-exist").exists()


async def test_upload_valid_and_invalid_models_without_writing_on_import(user: User):
    workspace = _workspace()
    await user.open("/model")
    valid_yaml = (
        "format_version: 1\n"
        "metadata:\n"
        "  title: Uploaded Model\n"
        "  description: Imported from browser upload\n"
        "distributions:\n"
        "  x:\n"
        "    type: normal\n"
        "    parameters: {mu: 0, sigma: 1}\n"
        "outputs:\n"
        "  y:\n"
        "    expression: x * 2\n"
    ).encode("utf-8")
    upload = next(iter(user.find("upload-model").elements))
    with user:
        await upload.handle_uploads(
            [
                SmallFileUpload(
                    name="uploaded-model.yaml",
                    content_type="application/x-yaml",
                    _data=valid_yaml,
                )
            ]
        )
    await asyncio.sleep(0.05)
    await user.should_see("Imported uploaded-model.yaml (unsaved)")
    assert not (workspace / "uploaded-model.yaml").exists()
    await user.should_see("Uploaded Model")
    user.find("save-path").clear().type("imported/saved-upload.yaml")
    user.find("save-model").click()
    await user.should_see("Saved imported/saved-upload.yaml")
    saved = workspace / "imported" / "saved-upload.yaml"
    assert saved.is_file()
    assert load_model(saved).metadata["title"] == "Uploaded Model"

    invalid_yaml = (
        "format_version: 1\n"
        "distributions:\n"
        "  x:\n"
        "    type: normal\n"
        "    parameters: {mu: 0, sigma: -5}\n"
        "outputs:\n"
        "  y:\n"
        "    expression: x * 2\n"
    ).encode("utf-8")
    with user:
        await upload.handle_uploads(
            [
                SmallFileUpload(
                    name="invalid-upload.yaml",
                    content_type="application/x-yaml",
                    _data=invalid_yaml,
                )
            ]
        )
    await asyncio.sleep(0.05)
    await user.should_see("Uploaded model invalid-upload.yaml is invalid.")
    await user.should_see("Invalid model")
    await user.should_see("invalid_parameter")
    assert not (workspace / "invalid-upload.yaml").exists()


async def test_unsaved_changes_confirmation_on_template_and_navigation(user: User):
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")
    user.find("metadata-title").clear().type("Unsaved draft title")
    await user.should_see("Unsaved changes")

    user.find("template-miller").click()
    await user.should_see("Unsaved changes")
    await user.should_see("Discard changes")
    user.find("confirm-cancel").click()
    await user.should_see("Unsaved draft title")

    user.find("nav-run").click()
    await user.should_see("Unsaved changes")
    user.find("confirm-cancel").click()
    await user.should_see("Metadata editor")

    user.find("template-miller").click()
    user.find("confirm-discard").click()
    await user.should_see("Created miller draft (unsaved)")
    assert _input_value(user, "metadata-title") == "Miller Contract Bidding Model"
