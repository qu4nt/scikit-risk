import json
import os
import zipfile
from pathlib import Path

import pytest
from skrisk import Model, Normal, dump_model
from skrisk.exceptions import InvalidParameterError, SkriskError
from skrisk.schema import load_model, loads_model
from skrisk.services import (
    ApplicationService,
    ModelDocument,
    ResultSummary,
    create_model_document,
    duplicate_model_document,
    export_model_yaml,
    import_model_document,
    list_model_templates,
    list_workspace_models,
    metadata_editor_fields,
    open_model_file,
    resolve_safe_path,
    save_model_document,
    summarize_result,
    update_model_metadata,
    validate_model_object,
    validate_model_yaml,
)
from skrisk.ui import (
    DEFAULT_UI_HOST,
    DEFAULT_UI_PORT,
    UiBindingError,
    UiDependencyError,
    build_ui,
    ensure_available,
    is_loopback_host,
    launch_ui,
    resolve_bind_address,
)


def _write_model(path: Path, *, nsim: int = 40) -> Path:
    model = Model(
        seed=42,
        nsim=nsim,
        metadata={
            "name": "ui-service-test",
            "title": "UI Service Test Model",
            "description": "Small model used by UI service tests.",
            "assumptions": ["Demand is normal."],
        },
    )
    model.add_input("price", 10.0, "Unit price")
    model.add_distribution("demand", Normal(mu=100.0, sigma=10.0))
    model.add_output_formula("profit", "price * demand", description="Total profit")
    dump_model(model, path)
    return path


def test_application_service_open_validate_run_summarize_and_export(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    model_path = _write_model(workspace / "model.yaml")
    service = ApplicationService(workspace)
    assert service.workspace_root == workspace.resolve()

    document = service.open_model("model.yaml")
    assert isinstance(document, ModelDocument)
    assert document.path == model_path.resolve()
    assert document.model_hash == document.model.model_hash
    assert document.metadata["title"] == "UI Service Test Model"
    assert document.validation.is_valid
    assert "profit" in document.nodes
    assert document.outputs == ("profit",)
    assert document.size_bytes > 0
    payload = document.to_dict()
    assert payload["valid"] is True
    json.dumps(payload, allow_nan=False)

    validation = service.validate_model("model.yaml")
    assert validation.is_valid
    assert validation.errors == []

    invalid = workspace / "invalid.yaml"
    invalid.write_text(
        "format_version: 1\n"
        "distributions:\n"
        "  x:\n"
        "    type: normal\n"
        "    parameters: {mu: 0, sigma: -1}\n"
        "outputs:\n"
        "  y:\n"
        "    expression: x * 2\n",
        encoding="utf-8",
    )
    invalid_report = service.validate_model("invalid.yaml")
    assert invalid_report.is_valid is False
    assert invalid_report.errors
    with pytest.raises(SkriskError):
        service.open_model("invalid.yaml")

    artifacts = service.run_model(
        "model.yaml",
        output_dir="runs/test",
        seed=42,
        nsim=30,
    )
    assert artifacts.output_dir == (workspace / "runs" / "test").resolve()
    assert artifacts.manifest["seed"] == 42
    assert artifacts.manifest["nsim"] == 30
    assert artifacts.manifest_path.is_file()
    assert artifacts.results_path.is_file()
    assert artifacts.summary_path.is_file()
    assert artifacts.samples_path.is_file()

    summary = service.summarize(
        artifacts.result,
        confidence_levels=(0.90, 0.95),
        risk_tail="lower",
        include_sensitivity=True,
    )
    assert isinstance(summary, ResultSummary)
    assert summary.outputs == ("profit",)
    assert summary.seed == 42
    assert summary.nsim == 30
    assert summary.model_hash == artifacts.manifest["model_hash"]
    assert summary.result_checksum == artifacts.manifest["result_checksum"]
    assert summary.summary[0]["node"] == "profit"
    assert summary.risk_metrics[0]["tail"] == "lower"
    assert "var_95" in summary.risk_metrics[0]
    assert "cvar_95" in summary.risk_metrics[0]
    assert summary.sensitivity
    summary_payload = summary.to_dict()
    assert summary_payload["result_checksum"] == artifacts.manifest["result_checksum"]
    assert summary_payload["summary"][0]["node"] == "profit"
    json.dumps(summary_payload, allow_nan=False)

    direct_summary = summarize_result(
        artifacts.result,
        include_sensitivity=False,
        sensitivity=None,
    )
    assert direct_summary.summary == summary.summary
    assert direct_summary.sensitivity == ()

    exported = service.export(
        "model.yaml",
        output_path="exports/model.zip",
        seed=42,
        nsim=15,
        include_report=False,
        include_samples=False,
    )
    archive = workspace / "exports" / "model.zip"
    assert exported.archive_path == archive.resolve()
    assert exported.archive_path.is_file()
    with zipfile.ZipFile(exported.archive_path) as package:
        members = set(package.namelist())
        assert "package-manifest.json" in members
        assert "checksums.sha256" in members
        assert "model/model.yaml" in members
        assert "manifest/run-manifest.json" in members


def test_application_service_and_safe_path_helpers_reject_unsafe_paths(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _write_model(workspace / "model.yaml")
    outside = tmp_path / "outside.yaml"
    _write_model(outside)
    text_file = workspace / "model.txt"
    text_file.write_text("not a model", encoding="utf-8")
    service = ApplicationService(workspace)

    assert (
        open_model_file(workspace / "model.yaml").path
        == (workspace / "model.yaml").resolve()
    )
    assert (
        resolve_safe_path("model.yaml", workspace_root=workspace).resolve()
        == (workspace / "model.yaml").resolve()
    )

    for unsafe in ("../outside.yaml", outside, "file:///etc/passwd"):
        with pytest.raises(InvalidParameterError, match="Unsafe path|URLs"):
            service.open_model(str(unsafe) if not isinstance(unsafe, Path) else unsafe)
    with pytest.raises(InvalidParameterError, match="control characters"):
        resolve_safe_path("bad\x00path.yaml", workspace_root=workspace)
    with pytest.raises(InvalidParameterError, match="'..' traversal"):
        resolve_safe_path("sub/../model.yaml", workspace_root=workspace)
    with pytest.raises(InvalidParameterError, match="allowed suffixes"):
        service.open_model("model.txt")
    with pytest.raises(InvalidParameterError, match="traversal|outside workspace"):
        service.run_model("model.yaml", output_dir="../escape")
    with pytest.raises(InvalidParameterError, match="Unsafe path"):
        service.export("model.yaml", output_path="../archive.zip", include_report=False)
    with pytest.raises(FileNotFoundError):
        service.open_model("missing.yaml")
    with pytest.raises(FileNotFoundError, match="Workspace root not found"):
        resolve_safe_path("model.yaml", workspace_root=tmp_path / "missing-workspace")

    root_file = tmp_path / "root-file"
    root_file.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError, match="Workspace root"):
        ApplicationService(root_file)

    link = workspace / "link.yaml"
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        link = None
    if link is not None and link.is_symlink():
        with pytest.raises(InvalidParameterError, match="outside workspace"):
            service.open_model("link.yaml")

    with pytest.raises(InvalidParameterError, match="non-empty"):
        resolve_safe_path("", workspace_root=workspace)
    with pytest.raises(InvalidParameterError, match="Unsupported path expectation"):
        resolve_safe_path("model.yaml", workspace_root=workspace, expect="socket")


def test_ui_bind_address_defaults_and_remote_opt_in():
    assert DEFAULT_UI_HOST == "127.0.0.1"
    assert DEFAULT_UI_PORT == 8080
    assert resolve_bind_address(None) == "127.0.0.1"
    assert resolve_bind_address("127.0.0.1") == "127.0.0.1"
    assert resolve_bind_address("localhost") == "localhost"
    assert resolve_bind_address("::1") == "::1"
    assert resolve_bind_address("[::1]") == "::1"
    assert is_loopback_host("127.0.0.1") is True
    assert is_loopback_host("localhost") is True
    assert is_loopback_host("0.0.0.0") is False

    with pytest.raises(UiBindingError, match="Refusing to bind"):
        resolve_bind_address("0.0.0.0")
    with pytest.raises(UiBindingError, match="--allow-remote"):
        resolve_bind_address("192.168.1.20")
    assert resolve_bind_address("0.0.0.0", allow_remote=True) == "0.0.0.0"
    assert resolve_bind_address("192.168.1.20", allow_remote=True) == "192.168.1.20"
    with pytest.raises(UiBindingError, match="explicit IP address"):
        resolve_bind_address("example.com", allow_remote=True)
    for invalid in ("", "bad host", "http://127.0.0.1", "127.0.0.1/path"):
        with pytest.raises(UiBindingError):
            resolve_bind_address(invalid)


def test_ui_optional_dependency_missing_gives_install_guidance(monkeypatch):
    monkeypatch.setattr("skrisk.ui.is_available", lambda: False)
    with pytest.raises(UiDependencyError, match="uv sync --extra ui"):
        ensure_available()
    with pytest.raises(UiDependencyError, match="scikit-risk\\[ui\\]"):
        launch_ui()
    with pytest.raises(UiDependencyError, match="uv sync --extra ui"):
        build_ui()


def test_ui_launch_defaults_use_loopback_and_validate_port(monkeypatch):
    import inspect

    # Validation runs before loading NiceGUI, so these checks work without a server.
    with pytest.raises(InvalidParameterError, match="port"):
        launch_ui(port=0)
    with pytest.raises(InvalidParameterError, match="port"):
        launch_ui(port=70000)
    with pytest.raises(UiBindingError, match="Refusing to bind"):
        launch_ui(host="0.0.0.0")
    assert "host" in inspect.signature(launch_ui).parameters


def test_workspace_templates_create_list_edit_save_duplicate_and_export(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    service = ApplicationService(workspace)

    templates = service.list_model_templates()
    template_keys = {item.key for item in templates}
    assert "starter" in template_keys
    assert "miller" in template_keys
    assert list_model_templates() == templates

    starter = service.create_model("starter", path="drafts/new-model.yaml")
    assert starter.path == (workspace / "drafts" / "new-model.yaml").resolve()
    assert not starter.path.exists()
    assert starter.validation.is_valid
    assert starter.outputs == ("revenue",)
    assert starter.metadata["name"] == "new-model"

    miller = create_model_document("miller", workspace_root=workspace)
    assert miller.path.name == "miller.yaml"
    assert not miller.path.exists()
    assert "profit" in miller.outputs
    assert miller.validation.is_valid

    original_metadata = dict(miller.model.metadata)
    original_metadata["organization"] = "Example Org"
    miller.model.metadata = original_metadata
    edited = service.update_model_metadata(
        miller.model,
        title="Edited Miller Model",
        description="Edited workspace description.",
        authors="Alice Example\nBob Example",
        assumptions=["First assumption", "Second assumption"],
        citations="Citation One\nCitation Two",
    )
    assert edited is not miller.model
    assert miller.model.metadata["title"] == "Miller Contract Bidding Model"
    assert edited.metadata["title"] == "Edited Miller Model"
    assert edited.metadata["description"] == "Edited workspace description."
    assert edited.metadata["authors"] == ["Alice Example", "Bob Example"]
    assert edited.metadata["assumptions"] == [
        "First assumption",
        "Second assumption",
    ]
    assert edited.metadata["citations"] == ["Citation One", "Citation Two"]
    assert edited.metadata["organization"] == "Example Org"
    assert edited.node_names == miller.model.node_names
    assert edited.output_names == ("profit",)
    assert edited.seed == miller.model.seed
    assert edited.nsim == miller.model.nsim
    assert metadata_editor_fields(edited.metadata) == {
        "title": "Edited Miller Model",
        "description": "Edited workspace description.",
        "authors": "Alice Example\nBob Example",
        "assumptions": "First assumption\nSecond assumption",
        "citations": "Citation One\nCitation Two",
    }
    assert validate_model_object(edited).is_valid

    cleared = update_model_metadata(
        edited,
        title="",
        description="",
        authors="",
        assumptions="",
        citations="",
    )
    assert "title" not in cleared.metadata
    assert "description" not in cleared.metadata
    assert "authors" not in cleared.metadata
    assert "assumptions" not in cleared.metadata
    assert "citations" not in cleared.metadata
    assert cleared.metadata["organization"] == "Example Org"

    saved = service.save_model(edited, "saved/edited-miller.yaml")
    assert saved.path == (workspace / "saved" / "edited-miller.yaml").resolve()
    assert saved.path.is_file()
    assert saved.model_hash == edited.model_hash
    reloaded = load_model(saved.path)
    assert reloaded.metadata["title"] == "Edited Miller Model"
    assert reloaded.metadata["authors"] == ["Alice Example", "Bob Example"]
    assert reloaded.node_names == edited.node_names
    assert reloaded.output_names == ("profit",)
    assert reloaded.seed == edited.seed
    assert reloaded.nsim == edited.nsim

    with pytest.raises(FileExistsError, match="overwrite"):
        service.save_model(edited, "saved/edited-miller.yaml")
    overwritten = service.save_model(
        update_model_metadata(edited, title="Overwritten"),
        "saved/edited-miller.yaml",
        overwrite=True,
    )
    assert overwritten.metadata["title"] == "Overwritten"

    duplicate = service.duplicate_model(
        overwritten.model,
        "saved/edited-miller-copy.yaml",
    )
    assert duplicate.path.is_file()
    assert duplicate.metadata["title"] == "Overwritten"
    with pytest.raises(InvalidParameterError, match="must differ"):
        duplicate_model_document(
            duplicate,
            duplicate.path,
            workspace_root=workspace,
        )

    yaml_text = export_model_yaml(edited)
    assert "title: Edited Miller Model" in yaml_text
    assert "format_version: 1" in yaml_text
    assert loads_model(yaml_text).model_hash == edited.model_hash

    entries = list_workspace_models(workspace, limit=10)
    relative_paths = [entry.relative_path for entry in entries]
    assert "saved/edited-miller.yaml" in relative_paths
    assert "saved/edited-miller-copy.yaml" in relative_paths
    assert all(entry.path.is_relative_to(workspace.resolve()) for entry in entries)
    saved_entry = next(
        entry for entry in entries if entry.relative_path == "saved/edited-miller.yaml"
    )
    assert saved_entry.valid is True
    assert saved_entry.title == "Overwritten"


def test_upload_import_validation_and_explicit_save_behavior(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    service = ApplicationService(workspace)
    model_text = (
        Path(__file__).resolve().parents[2] / "examples" / "models" / "miller.yaml"
    ).read_text(encoding="utf-8")

    uploaded = service.import_model_upload(
        model_text.encode("utf-8"),
        "../../miller-upload.yaml",
    )
    assert uploaded.path == (workspace / "miller-upload.yaml").resolve()
    assert not uploaded.path.exists()
    assert uploaded.validation.is_valid
    assert uploaded.metadata["title"] == "Miller Contract Bidding Model"
    assert uploaded.outputs == ("profit",)

    import_model_document(model_text, "nested/upload.yaml", workspace_root=workspace)
    assert not (workspace / "nested").exists()

    with pytest.raises(InvalidParameterError, match=".yaml or .yml"):
        import_model_document(
            "format_version: 1\n", "model.txt", workspace_root=workspace
        )
    with pytest.raises(InvalidParameterError, match="10 MiB"):
        import_model_document(
            "x" * (11 * 1024 * 1024), "big.yaml", workspace_root=workspace
        )

    invalid_text = (
        "format_version: 1\n"
        "distributions:\n"
        "  cost:\n"
        "    type: normal\n"
        "    parameters:\n"
        "      mu: 0\n"
        "      sigma: -1\n"
        "outputs:\n"
        "  profit:\n"
        "    expression: cost * 2\n"
    )
    report = service.validate_model_text(invalid_text)
    assert report.is_valid is False
    issue_codes = {issue.code for issue in report.errors}
    assert "invalid_parameter" in issue_codes or "schema_validation" in issue_codes
    assert any(issue.node == "cost" for issue in report.errors) or any(
        issue.path and "cost" in issue.path for issue in report.errors
    )
    with pytest.raises(SkriskError) as exc_info:
        service.import_model_upload(invalid_text, "invalid.yaml")
    assert getattr(exc_info.value, "report", None) is not None or getattr(
        exc_info.value, "issues", ()
    )

    syntax_report = validate_model_yaml("format_version: 1\noutputs: [unclosed\n")
    assert syntax_report.is_valid is False
    assert any(
        issue.code in {"yaml_syntax", "schema_validation"}
        for issue in syntax_report.errors
    )

    uploaded.path.write_text("placeholder", encoding="utf-8")
    with pytest.raises(FileExistsError, match="overwrite"):
        save_model_document(uploaded, "miller-upload.yaml", workspace_root=workspace)
    uploaded.path.unlink()
    with pytest.raises(SkriskError):
        service.save_model(loads_model(invalid_text), "invalid-saved.yaml")
    assert not (workspace / "invalid-saved.yaml").exists()
