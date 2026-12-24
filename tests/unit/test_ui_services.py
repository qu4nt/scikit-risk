import json
import os
import zipfile
from pathlib import Path

import pytest
from skrisk import Model, Normal, dump_model
from skrisk.exceptions import InvalidParameterError, SkriskError
from skrisk.services import (
    ApplicationService,
    ModelDocument,
    ResultSummary,
    open_model_file,
    resolve_safe_path,
    summarize_result,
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
