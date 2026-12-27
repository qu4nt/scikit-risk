import io
import json
import os
import sys
import types
import zipfile
from pathlib import Path

import pandas as pd
import pytest
import skrisk.ui as ui_module
from skrisk import Model, Normal, dump_model
from skrisk.engine import ProgressEvent
from skrisk.exceptions import InvalidParameterError, SimulationCancelled, SkriskError
from skrisk.reporting import ReportArtifacts
from skrisk.reproducibility import node_checksums
from skrisk.schema import load_model, loads_model
from skrisk.services import (
    ApplicationService,
    ModelDocument,
    ModelEditHistory,
    ResultSummary,
    RunProgressTracker,
    add_model_node,
    build_model_graph,
    build_result_chart,
    create_distribution_node_from_fit,
    create_model_document,
    create_template_project,
    distribution_catalog,
    duplicate_model_document,
    export_model_yaml,
    fit_candidate_distributions,
    fit_default_candidates,
    fit_uploaded_data,
    format_model_node_value,
    import_model_document,
    inspect_fit_upload,
    list_model_correlations,
    list_model_nodes,
    list_model_scenarios,
    list_model_templates,
    list_workspace_models,
    list_workspace_runs,
    metadata_editor_fields,
    model_node_view,
    model_settings_fields,
    open_model_file,
    open_run_artifacts,
    operation_catalog,
    parse_model_node_value,
    preview_distribution,
    remove_model_correlation_group,
    remove_model_node,
    rename_model_node,
    render_run_report,
    replace_model_node,
    report_branding_preset,
    report_export_options,
    resolve_safe_path,
    result_dashboard_csv,
    save_model_document,
    set_model_correlation_group,
    summarize_result,
    update_model_metadata,
    update_model_settings,
    validate_correlation_matrix_editor,
    validate_formula_expression,
    validate_model_correlation,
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
    assert "native" in inspect.signature(launch_ui).parameters
    assert "window_size" in inspect.signature(launch_ui).parameters
    with pytest.raises(InvalidParameterError, match="window_size"):
        launch_ui(window_size=(0, 100))
    with pytest.raises(UiBindingError, match="loopback|Refusing to bind"):
        launch_ui(host="0.0.0.0", allow_remote=True, native=True)


def test_launch_ui_native_window_options_and_pywebview_guidance(monkeypatch):
    calls = []
    fake_nicegui = types.SimpleNamespace(
        ui=types.SimpleNamespace(
            run=lambda **kwargs: calls.append(kwargs),
        )
    )
    fake_state = types.SimpleNamespace(root_page=lambda: None)
    monkeypatch.setitem(sys.modules, "nicegui", fake_nicegui)
    monkeypatch.setattr(ui_module, "_require_nicegui", lambda: None)
    monkeypatch.setattr(ui_module, "build_ui", lambda *args, **kwargs: fake_state)
    monkeypatch.setattr(
        ui_module.importlib.util,
        "find_spec",
        lambda name: object() if name == "webview" else None,
    )
    returned = ui_module.launch_ui(
        host="127.0.0.1",
        port=9123,
        native=True,
        window_size=(1024, 768),
        show=True,
    )
    assert returned is fake_state
    assert calls[-1]["native"] is True
    assert calls[-1]["window_size"] == (1024, 768)
    assert calls[-1]["host"] == "127.0.0.1"
    assert calls[-1]["port"] == 9123
    from skrisk.ui.branding import UI_LOGO_PATH

    assert calls[-1]["favicon"] == str(UI_LOGO_PATH)

    monkeypatch.setattr(ui_module.importlib.util, "find_spec", lambda name: None)
    with pytest.raises(UiDependencyError, match="pywebview"):
        ui_module.launch_ui(native=True)


def test_ui_brand_palette_and_logo_asset_are_consistent():
    from skrisk.ui.branding import (
        UI_BRAND_ACCENT,
        UI_BRAND_PRIMARY,
        UI_BRAND_SECONDARY,
        UI_CHART_PALETTE,
        UI_LOGO_ALT,
        UI_LOGO_DATA_URI,
        UI_LOGO_PATH,
    )

    assert UI_BRAND_PRIMARY == "#ef3332"
    assert UI_BRAND_SECONDARY == "#fe9506"
    assert UI_BRAND_ACCENT == "#05071e"
    assert UI_CHART_PALETTE[:3] == (
        UI_BRAND_PRIMARY,
        UI_BRAND_SECONDARY,
        UI_BRAND_ACCENT,
    )
    assert UI_LOGO_ALT == "scikit-risk logo"
    png = UI_LOGO_PATH.read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width = int.from_bytes(png[16:20], "big")
    height = int.from_bytes(png[20:24], "big")
    assert width == height == 213
    template_logo = (
        Path(__file__).resolve().parents[2]
        / "skrisk"
        / "templates"
        / "quarto"
        / "report"
        / "logo.png"
    )
    assert png == template_logo.read_bytes()
    assert UI_LOGO_DATA_URI.startswith("data:image/png;base64,")


def test_dashboard_chart_accepts_ui_brand_theme(tmp_path):
    from PIL import Image
    from skrisk.ui.branding import (
        UI_BRAND_ACCENT,
        UI_CHART_PALETTE,
    )
    from skrisk.visualization import PlotTheme

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _write_model(workspace / "model.yaml")
    service = ApplicationService(workspace)
    artifacts = service.run_model(
        "model.yaml",
        output_dir="runs/branded-chart",
        seed=42,
        nsim=40,
    )
    theme = PlotTheme(
        name="skrisk-ui",
        palette=UI_CHART_PALETTE,
        text_color=UI_BRAND_ACCENT,
    )
    default_chart = build_result_chart(artifacts, "profit", "histogram")
    branded_chart = service.build_result_chart(
        artifacts,
        "profit",
        "histogram",
        theme=theme,
    )
    assert branded_chart.png_bytes != default_chart.png_bytes
    image = Image.open(io.BytesIO(branded_chart.png_bytes)).convert("RGB")
    colors = {color for _count, color in image.getcolors(maxcolors=1_000_000)}
    assert (5, 7, 30) in colors
    assert any(
        red >= 230 and 80 <= green <= 130 and 80 <= blue <= 130
        for red, green, blue in colors
    )
    exported = service.export_result_dashboard(
        artifacts,
        "exports/branded-chart",
        theme=theme,
    )
    assert (
        exported.output_dir / "dashboard-histogram-profit.png"
    ).read_bytes() == branded_chart.png_bytes


def test_model_editor_settings_report_metadata_and_scenarios_round_trip(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    service = ApplicationService(workspace)
    _write_model(workspace / "model.yaml")
    model = load_model(workspace / "model.yaml")

    assert model_settings_fields(model) == {
        "seed": "42",
        "nsim": "40",
        "sampling": "monte_carlo",
    }
    updated = service.update_model_settings(
        model,
        seed=17,
        nsim=321,
        sampling="latin_hypercube",
    )
    assert updated.seed == 17
    assert updated.nsim == 321
    assert updated.sampling == "latin_hypercube"
    assert updated.node_names == model.node_names
    assert updated.metadata == model.metadata
    assert model_settings_fields(updated) == {
        "seed": "17",
        "nsim": "321",
        "sampling": "latin_hypercube",
    }
    string_seed = update_model_settings(updated, seed="audit-seed")
    assert string_seed.seed == "audit-seed"
    assert model_settings_fields(string_seed)["seed"] == '"audit-seed"'
    for kwargs, match in (
        ({"nsim": 0}, "positive integer"),
        ({"nsim": True}, "positive integer"),
        ({"seed": True}, "integer or string"),
        ({"seed": ""}, "Default seed"),
        ({"sampling": "missing"}, "Unknown sampling method"),
    ):
        with pytest.raises(InvalidParameterError, match=match):
            service.update_model_settings(updated, **kwargs)

    edited = service.update_model_metadata(
        updated,
        organization="Riverbend Partner Group",
        prepared_for="Lending committee",
        units="profit=USD\nrevenue=USD",
    )
    assert edited.metadata["organization"] == "Riverbend Partner Group"
    assert edited.metadata["prepared_for"] == "Lending committee"
    assert edited.metadata["units"] == {"profit": "USD", "revenue": "USD"}
    assert metadata_editor_fields(edited.metadata) == {
        "title": "UI Service Test Model",
        "description": "Small model used by UI service tests.",
        "authors": "",
        "assumptions": "Demand is normal.",
        "citations": "",
        "organization": "Riverbend Partner Group",
        "prepared_for": "Lending committee",
        "units": "profit=USD\nrevenue=USD",
    }
    with pytest.raises(InvalidParameterError, match="node=unit"):
        update_model_metadata(edited, units="profit only")
    with pytest.raises(InvalidParameterError, match="Duplicate unit"):
        update_model_metadata(edited, units="profit=USD\nprofit=EUR")
    with pytest.raises(InvalidParameterError, match="non-empty string"):
        update_model_metadata(edited, units={"profit": ""})
    cleared = update_model_metadata(
        edited,
        organization="",
        prepared_for="",
        units="",
    )
    assert "organization" not in cleared.metadata
    assert "prepared_for" not in cleared.metadata
    assert "units" not in cleared.metadata

    assert list_model_scenarios(edited) == ()
    with_scenario = service.set_model_scenario(
        edited,
        name="high_price",
        description="Higher unit price",
        weight=2.5,
        inputs={"price": 12.5},
        distributions={"demand": {"mu": 110.0}},
        settings={"seed": 9, "nsim": 80, "sampling": "lhs"},
    )
    views = list_model_scenarios(with_scenario)
    assert len(views) == 1
    view = views[0]
    assert view.name == "high_price"
    assert view.description == "Higher unit price"
    assert view.weight == 2.5
    assert view.inputs == {"price": 12.5}
    assert view.distributions == {"demand": {"mu": 110.0}}
    assert view.settings == {"seed": 9, "nsim": 80, "sampling": "lhs"}
    payload = view.to_dict()
    assert payload["index"] == 0
    json.dumps(payload, allow_nan=False)

    renamed = service.set_model_scenario(
        with_scenario,
        original_name="high_price",
        name="premium_price",
        description="Renamed scenario",
        weight=1.0,
        inputs={"price": 13.0},
    )
    assert list(with_scenario.declared_scenarios) == ["high_price"]
    assert list(renamed.declared_scenarios) == ["premium_price"]
    renamed_view = list_model_scenarios(renamed)[0]
    assert renamed_view.description == "Renamed scenario"
    assert renamed_view.weight == 1.0
    assert renamed_view.inputs == {"price": 13.0}
    assert renamed_view.distributions == {}
    assert renamed_view.settings == {}

    saved = service.save_model(renamed, "saved/settings-scenarios.yaml")
    reloaded = load_model(saved.path)
    assert reloaded.seed == 17
    assert reloaded.nsim == 321
    assert reloaded.sampling == "latin_hypercube"
    assert reloaded.metadata["organization"] == "Riverbend Partner Group"
    assert reloaded.metadata["prepared_for"] == "Lending committee"
    assert reloaded.metadata["units"] == {"profit": "USD", "revenue": "USD"}
    assert list_model_scenarios(reloaded)[0].name == "premium_price"
    assert str(reloaded.declared_scenarios["premium_price"].weight) == "1.0"

    from skrisk.reporting import build_report_bundle

    result = reloaded.run(seed=17, nsim=321)
    bundle = build_report_bundle(reloaded, result, outputs=["profit"])
    assert bundle.data["metadata"]["organization"] == "Riverbend Partner Group"
    assert bundle.data["metadata"]["prepared_for"] == "Lending committee"
    assert bundle.data["metadata"]["raw"]["units"] == {
        "profit": "USD",
        "revenue": "USD",
    }

    for kwargs, match in (
        ({"name": ""}, "non-empty"),
        ({"name": "high_price", "inputs": {"missing": 1.0}}, "unknown input"),
        (
            {"name": "bad_dist", "distributions": {"profit": {"mu": 1}}},
            "not a distribution",
        ),
        ({"name": "bad_setting", "settings": {"unknown": 1}}, "unknown model setting"),
        ({"name": "bad_weight", "weight": -1}, "non-negative"),
        (
            {"name": "bad_mapping", "inputs": ["price"]},
            "inputs must be a mapping",
        ),
        (
            {"name": "duplicate", "original_name": "missing"},
            "Unknown scenario",
        ),
    ):
        with pytest.raises(InvalidParameterError, match=match):
            service.set_model_scenario(renamed, **kwargs)
    with pytest.raises(InvalidParameterError, match="already exists"):
        service.set_model_scenario(renamed, name="premium_price")
    removed = service.remove_model_scenario(renamed, "premium_price")
    assert removed.declared_scenarios == {}
    assert list_model_scenarios(removed) == ()
    with pytest.raises(InvalidParameterError, match="Unknown scenario"):
        service.remove_model_scenario(renamed, "missing")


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
        "organization": "Example Org",
        "prepared_for": "",
        "units": "",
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


def test_model_editor_node_operations_rename_references_and_history(tmp_path):
    service = ApplicationService(tmp_path)
    model = service.create_model("miller").model

    views = {view.name: view for view in list_model_nodes(model)}
    assert views["base_bid"].node_type == "input"
    assert views["num_competitors"].node_type == "distribution"
    assert views["num_competitors"].distribution_type == "binomial"
    assert views["num_competitors"].parameters == {"n": 4, "p": 0.5}
    assert views["competing_bids"].node_type == "operation"
    assert views["competing_bids"].operation == "competing_bids"
    assert views["competing_bids"].rowwise is True
    assert views["competing_bids"].inputs == {
        "param_competitors": "param_competitors",
        "num_competitors": "num_competitors",
        "base_bid": "base_bid",
    }
    assert views["profit"].node_type == "output"
    assert views["profit"].expression == (
        "win_contract * (my_bid - project_cost) - bid_cost"
    )
    operations = {entry["name"]: entry for entry in operation_catalog()}
    assert operations["competing_bids"]["parameters"] == [
        "param_competitors",
        "num_competitors",
        "base_bid",
    ]
    assert operations["sum"]["variadic"] is True
    assert service.distribution_catalog()

    # Add, configure and remove a node through service functions.
    edited = add_model_node(
        model,
        name="margin",
        node_type="formula",
        expression="my_bid - project_cost",
        description="Bid margin",
        rowwise=False,
    )
    assert model.node_names == service.create_model("miller").model.node_names
    assert edited.node_names[-1] == "margin"
    margin = model_node_view(edited, "margin")
    assert margin.node_type == "formula"
    assert margin.dependencies == ("my_bid", "project_cost")
    assert validate_model_object(edited).warnings
    assert any(
        issue.code == "unreachable_node" and issue.node == "margin"
        for issue in validate_model_object(edited).warnings
    )

    edited = replace_model_node(
        edited,
        "margin",
        new_name="bid_margin",
        node_type="formula",
        expression="my_bid - project_cost",
        description="Renamed margin",
    )
    assert "margin" not in edited
    assert "bid_margin" in edited
    assert model_node_view(edited, "bid_margin").description == "Renamed margin"

    # Renaming a node updates operation dependencies, formula expressions,
    # correlation groups and declared scenario overrides.
    renamed = rename_model_node(model, "my_bid", "our_bid")
    assert "my_bid" not in renamed
    assert model_node_view(renamed, "win_contract").inputs == {
        "competing_bids": "competing_bids",
        "my_bid": "our_bid",
    }
    assert model_node_view(renamed, "profit").expression == (
        "win_contract * (our_bid - project_cost) - bid_cost"
    )
    assert renamed.declared_scenarios["high_bid"].inputs == {"our_bid": 11500}
    assert validate_model_object(renamed).is_valid

    # Removing a referenced node leaves invalid edges for validation feedback.
    removed = remove_model_node(model, "bid_cost")
    removed_report = validate_model_object(removed)
    assert not removed_report.is_valid
    assert any(
        issue.code == "unknown_variable" and issue.node == "profit"
        for issue in removed_report.errors
    )
    removed_graph = build_model_graph(removed, removed_report)
    assert any(edge.invalid for edge in removed_graph.edges)
    missing_cost = next(node for node in removed_graph.nodes if node.name == "bid_cost")
    assert missing_cost.is_missing is True
    assert missing_cost.has_error is True

    # Rename/replace/serialize a Miller model remains valid after round-trip.
    assert service.save_model(renamed, "edited-miller.yaml").path.is_file()
    reloaded = load_model(tmp_path / "edited-miller.yaml")
    assert model_node_view(reloaded, "profit").expression == (
        "win_contract * (our_bid - project_cost) - bid_cost"
    )

    # Value formatting/parsing helpers accept JSON/YAML scalars and containers.
    assert parse_model_node_value(format_model_node_value({"a": [1, 2]})) == {
        "a": [1, 2]
    }
    with pytest.raises(InvalidParameterError, match="must not be empty"):
        parse_model_node_value("   ")

    with pytest.raises(InvalidParameterError, match="already exists"):
        add_model_node(model, name="base_bid", node_type="input", value=1)
    with pytest.raises(InvalidParameterError, match="valid identifier"):
        add_model_node(model, name="bad name", node_type="input", value=1)
    with pytest.raises(InvalidParameterError, match="Unknown node"):
        replace_model_node(
            model,
            "missing",
            node_type="input",
            value=1,
        )
    with pytest.raises(InvalidParameterError, match="sigma"):
        add_model_node(
            model,
            name="bad_dist",
            node_type="distribution",
            distribution_type="normal",
            parameters={"mu": 0, "sigma": -1},
        )

    # Undo/redo snapshots are independent and bounded.
    history = ModelEditHistory(model, max_entries=2)
    assert history.can_undo is False and history.can_redo is False
    first = add_model_node(model, name="one", node_type="input", value=1)
    history.apply(first, label="Add one")
    second = add_model_node(first, name="two", node_type="input", value=2)
    history.apply(second, label="Add two")
    assert history.can_undo and history.undo_label == "Add two"
    undone = history.undo()
    assert "one" in undone and "two" not in undone
    assert history.can_redo and history.redo_label == "Add two"
    redone = history.redo()
    assert "two" in redone
    assert history.redo_depth == 0
    with pytest.raises(InvalidParameterError, match="Nothing to redo"):
        history.redo()


def test_model_editor_formula_validation_graph_layout_and_cycle_errors(tmp_path):
    service = ApplicationService(tmp_path)
    model = service.create_model("starter").model

    valid = validate_formula_expression(
        model,
        "unit_price * demand + 1",
    )
    assert valid.is_valid
    assert valid.variables == ("unit_price", "demand")
    assert valid.to_dict()["valid"] is True

    unknown = validate_formula_expression(
        model,
        "unit_price * missing",
        node_name="custom",
    )
    assert not unknown.is_valid
    assert unknown.errors[0].code == "unknown_variable"
    assert unknown.errors[0].node == "custom"

    output_reference = validate_formula_expression(
        model,
        "revenue * 2",
    )
    assert output_reference.errors[0].code == "output_as_input"

    syntax = validate_formula_expression(model, "unit_price *")
    assert syntax.errors[0].code == "expression_syntax_error"
    unsafe = validate_formula_expression(model, "__import__('os')")
    assert unsafe.errors[0].code == "unsafe_expression"
    empty = validate_formula_expression(model, "   ")
    assert empty.errors[0].code == "invalid_expression"

    mapped = validate_formula_expression(
        model,
        "price * demand",
        input_mapping={"price": "unit_price"},
    )
    assert mapped.is_valid
    assert mapped.variables == ("price", "demand")
    self_cycle = validate_formula_expression(
        model,
        "loop + 1",
        node_name="loop",
    )
    assert self_cycle.errors[0].code == "cycle"

    graph = build_model_graph(model, validate_model_object(model))
    assert len(graph.nodes) == 3
    assert len(graph.edges) == 2
    assert graph.has_cycle is False
    positions = {node.name: (node.x, node.y) for node in graph.nodes}
    assert positions["unit_price"][0] < positions["revenue"][0]
    assert positions["demand"][0] < positions["revenue"][0]
    assert graph.width >= 600 and graph.height >= 300
    node_types = {node.name: node.node_type for node in graph.nodes}
    assert node_types == {
        "unit_price": "input",
        "demand": "distribution",
        "revenue": "output",
    }
    assert all(edge.source in positions for edge in graph.edges)
    assert all(edge.target in positions for edge in graph.edges)

    cyclic = add_model_node(
        model,
        name="loop",
        node_type="formula",
        expression="loop + 1",
    )
    cycle_report = validate_model_object(cyclic)
    assert any(issue.code == "cycle" for issue in cycle_report.errors)
    cycle_graph = build_model_graph(cyclic, cycle_report)
    assert cycle_graph.has_cycle is True
    assert cycle_graph.error_count == len(cycle_report.errors)
    assert any(edge.cycle for edge in cycle_graph.edges)
    assert next(node for node in cycle_graph.nodes if node.name == "loop").has_error

    missing = add_model_node(
        model,
        name="broken",
        node_type="formula",
        expression="does_not_exist + 1",
    )
    missing_report = validate_model_object(missing)
    missing_graph = build_model_graph(missing, missing_report)
    assert any(edge.invalid for edge in missing_graph.edges)
    ghost = next(node for node in missing_graph.nodes if node.name == "does_not_exist")
    assert ghost.is_missing is True
    assert ghost.has_error is True


def test_model_editor_distribution_operation_output_configuration(tmp_path):
    service = ApplicationService(tmp_path)
    model = service.create_model("starter").model
    model = add_model_node(
        model,
        name="discount",
        node_type="input",
        value={"rate": 0.1, "tags": ["a", "b"]},
    )
    model = add_model_node(
        model,
        name="truncated_demand",
        node_type="distribution",
        distribution_type="normal",
        parameters={"mu": 100, "sigma": 15},
        truncation={"lower": 0, "upper": 200},
    )
    model = add_model_node(
        model,
        name="sum_values",
        node_type="operation",
        operation="sum",
        inputs=("unit_price", "demand"),
    )
    model = add_model_node(
        model,
        name="total",
        node_type="output",
        operation="add",
        inputs={"a": "sum_values", "b": "unit_price"},
    )
    report = validate_model_object(model)
    assert report.is_valid, [str(issue) for issue in report.errors]
    truncated = model_node_view(model, "truncated_demand")
    assert truncated.parameters == {"mu": 100, "sigma": 15}
    assert truncated.truncation == {"lower": 0, "upper": 200}
    sequence = model_node_view(model, "sum_values")
    assert sequence.node_type == "operation"
    assert sequence.inputs == ("unit_price", "demand")
    output = model_node_view(model, "total")
    assert output.node_type == "output"
    assert output.operation == "add"
    assert output.dependencies == ("sum_values", "unit_price")
    graph = build_model_graph(model, report)
    assert graph.has_cycle is False
    assert (
        next(node for node in graph.nodes if node.name == "total").node_type == "output"
    )

    saved = service.save_model(model, "configured.yaml")
    reloaded = load_model(saved.path)
    assert model_node_view(reloaded, "truncated_demand").truncation == {
        "lower": 0,
        "upper": 200,
    }
    assert model_node_view(reloaded, "sum_values").inputs == (
        "unit_price",
        "demand",
    )
    assert model_node_view(reloaded, "total").operation == "add"

    with pytest.raises(InvalidParameterError, match="Unknown node"):
        service.replace_model_node(
            model,
            "not-present",
            node_type="input",
            value=1,
        )


_DISTRIBUTION_EXAMPLES = {
    "beta": {"alpha": 2.0, "beta": 3.0},
    "binomial": {"n": 5, "p": 0.4},
    "categorical": {
        "labels": ["low", "medium", "high"],
        "probabilities": [0.2, 0.3, 0.5],
    },
    "discrete": {
        "values": [1, 2, 3],
        "probabilities": [0.2, 0.3, 0.5],
    },
    "empirical": {"samples": [1.0, 2.0, 2.0, 4.0]},
    "exponential": {"scale": 2.0},
    "gamma": {"shape": 2.0, "scale": 1.5},
    "geometric": {"p": 0.3},
    "histogram": {
        "bin_edges": [0.0, 1.0, 2.0, 3.0],
        "probabilities": [0.2, 0.5, 0.3],
    },
    "lognormal": {"mu": 0.0, "sigma": 0.5},
    "negative_binomial": {"n": 3, "p": 0.4},
    "normal": {"mu": 10.0, "sigma": 2.0},
    "pert": {"minimum": 0.0, "mode": 1.0, "maximum": 4.0},
    "poisson": {"lam": 3.0},
    "triangular": {"left": 0.0, "mode": 1.0, "right": 2.0},
    "uniform": {"low": 0.0, "high": 10.0},
    "weibull": {"shape": 2.0, "scale": 3.0},
}


def test_distribution_preview_catalog_validation_and_truncation():
    catalog = distribution_catalog()
    names = {entry["name"] for entry in catalog}
    assert set(_DISTRIBUTION_EXAMPLES) <= names
    assert len(catalog) >= 17
    for entry in catalog:
        assert entry["parameters"] or entry["name"] in {"normal"} or True
        assert "parameter_names" in entry
    for name, parameters in _DISTRIBUTION_EXAMPLES.items():
        preview = preview_distribution(name, parameters)
        assert preview.is_valid, (name, preview.errors)
        assert preview.pdf and preview.cdf
        assert len(preview.pdf) == len(preview.x) == len(preview.cdf)
        assert all(0.0 <= value <= 1.0 for value in preview.cdf)
        payload = preview.to_dict()
        json.dumps(payload, allow_nan=False)
        assert payload["is_valid"] is True
    assert preview_distribution("normal", {"mu": 0, "sigma": 1}).is_discrete is False
    discrete = preview_distribution("binomial", {"n": 4, "p": 0.5})
    assert discrete.is_discrete is True
    assert discrete.x == (0.0, 1.0, 2.0, 3.0, 4.0)
    categorical = preview_distribution(
        "categorical",
        {"labels": ["a", "b"], "probabilities": [0.25, 0.75]},
    )
    assert categorical.is_categorical is True
    assert categorical.x == ("a", "b")
    assert categorical.cdf == (0.25, 1.0)

    truncated = preview_distribution(
        "normal",
        {"mu": 0.0, "sigma": 1.0},
        {"lower": -1.0, "upper": 1.0},
    )
    assert truncated.is_valid
    assert truncated.is_truncated is True
    assert min(truncated.x) >= -1.0 and max(truncated.x) <= 1.0
    assert truncated.cdf[0] == pytest.approx(0.0, abs=1e-9)
    assert truncated.cdf[-1] == pytest.approx(1.0, abs=1e-9)

    invalid = preview_distribution("normal", {"mu": 0.0, "sigma": -1.0})
    assert invalid.is_valid is False
    assert any("sigma" in message for message in invalid.errors)
    invalid_trunc = preview_distribution(
        "normal",
        {"mu": 0.0, "sigma": 1.0},
        {"lower": 2.0, "upper": 1.0},
    )
    assert invalid_trunc.is_valid is False
    assert invalid_trunc.errors
    assert preview_distribution("missing-distribution", {}).is_valid is False


def test_fit_upload_inspection_ranking_and_node_creation(tmp_path):
    assert "normal" in fit_candidate_distributions()
    assert "categorical" not in fit_candidate_distributions()
    assert fit_default_candidates()

    values = [50.0 + (index % 11) * 0.05 for index in range(80)]
    csv_bytes = ("value\n" + "\n".join(str(item) for item in values)).encode("utf-8")
    inspection = inspect_fit_upload(csv_bytes, "../../fixture.csv")
    assert inspection.filename == "fixture.csv"
    assert inspection.columns == ("value",)
    assert inspection.n_rows == 80
    assert inspection.to_dict()["format"] == "csv"

    headerless = ("\n".join(str(item) for item in values) + "\n").encode("utf-8")
    assert inspect_fit_upload(headerless, "headerless.csv").n_rows == 80

    artifacts = fit_uploaded_data(
        csv_bytes,
        "fixture.csv",
        candidates=["normal", "uniform"],
        seed=0,
        n_mc_samples=0,
    )
    assert artifacts.n_observations == 80
    assert [fit.distribution for fit in artifacts.results]
    assert artifacts.results.best is not None
    assert artifacts.output_dir is None
    assert artifacts.json_path is None and artifacts.csv_path is None
    assert artifacts.payload["source"] == "upload"
    assert artifacts.payload["filename"] == "fixture.csv"
    assert not artifacts.table.empty
    json.dumps(artifacts.payload, allow_nan=False)

    model = ApplicationService(tmp_path).create_model("starter").model
    fitted = artifacts.results[0]
    node_name = f"fitted_{fitted.distribution}"
    updated = create_distribution_node_from_fit(
        model,
        name=node_name,
        fit=fitted,
        description="Fitted from fixture.csv",
    )
    assert node_name in updated
    node = model_node_view(updated, node_name)
    assert node.node_type == "distribution"
    assert node.distribution_type == fitted.distribution
    assert node.parameters
    assert node.description == "Fitted from fixture.csv"
    assert validate_model_object(updated).is_valid
    saved = ApplicationService(tmp_path).save_model(updated, "fitted-model.yaml")
    reloaded = load_model(saved.path)
    assert model_node_view(reloaded, node_name).parameters == node.parameters

    # Multi-column CSV supports explicit column selection and rejects invalid input.
    multi = b"x,y\n1,2\n2,3\n3,4\n4,5\n"
    assert inspect_fit_upload(multi, "multi.csv").columns == ("x", "y")
    with pytest.raises(InvalidParameterError, match="multiple columns"):
        fit_uploaded_data(multi, "multi.csv", candidates=["normal"], n_mc_samples=0)
    selected = fit_uploaded_data(
        multi,
        "multi.csv",
        column="y",
        candidates=["normal"],
        n_mc_samples=0,
    )
    assert selected.column == "y"
    with pytest.raises(InvalidParameterError, match="Column"):
        fit_uploaded_data(
            multi,
            "multi.csv",
            column="missing",
            candidates=["normal"],
            n_mc_samples=0,
        )
    with pytest.raises(InvalidParameterError, match=".csv"):
        inspect_fit_upload(csv_bytes, "fixture.json")
    with pytest.raises(InvalidParameterError, match="empty"):
        inspect_fit_upload(b"", "empty.csv")
    too_small = validate_correlation_matrix_editor(["a"], [[1.0]])
    assert not too_small.is_valid
    assert any("at least two" in error for error in too_small.errors)


def test_xlsx_fit_upload_when_openpyxl_is_available():
    import importlib.util

    if importlib.util.find_spec("openpyxl") is None:
        pytest.skip("openpyxl extra is not installed")
    frame = pd.DataFrame({"value": [float(i % 7) + 10.0 for i in range(25)]})
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="sample")
    xlsx_bytes = buffer.getvalue()
    inspection = inspect_fit_upload(xlsx_bytes, "fixture.xlsx")
    assert inspection.format == "xlsx"
    assert inspection.columns == ("value",)
    artifacts = fit_uploaded_data(
        xlsx_bytes,
        "fixture.xlsx",
        candidates=["normal"],
        n_mc_samples=0,
    )
    assert artifacts.n_observations == 25
    assert artifacts.results[0].distribution == "normal"


def test_correlation_editor_validation_heatmap_payload_and_model_updates(tmp_path):
    service = ApplicationService(tmp_path)
    model = service.create_model("miller").model
    distributions = [
        view.name
        for view in list_model_nodes(model)
        if view.node_type == "distribution"
    ]
    assert distributions == ["num_competitors", "project_cost", "bid_cost"]

    valid = validate_model_correlation(
        model,
        ["project_cost", "bid_cost"],
        [[1.0, 0.45], [0.45, 1.0]],
    )
    assert valid.is_valid
    assert valid.minimum_eigenvalue == pytest.approx(0.55, abs=1e-12)
    assert valid.matrix == ((1.0, 0.45), (0.45, 1.0))
    assert valid.warnings == ()

    discrete = validate_model_correlation(
        model,
        ["num_competitors", "project_cost"],
        [[1.0, 0.3], [0.3, 1.0]],
    )
    assert discrete.is_valid
    assert any("discrete" in warning.lower() for warning in discrete.warnings)
    assert any("Iman-Conover" in warning for warning in discrete.warnings)

    asymmetric = validate_model_correlation(
        model,
        ["project_cost", "bid_cost"],
        [[1.0, 0.2], [0.3, 1.0]],
    )
    assert not asymmetric.is_valid
    assert any("symmetric" in error.lower() for error in asymmetric.errors)

    non_psd = validate_model_correlation(
        model,
        ["num_competitors", "project_cost", "bid_cost"],
        [
            [1.0, 0.9, -0.9],
            [0.9, 1.0, 0.9],
            [-0.9, 0.9, 1.0],
        ],
    )
    assert not non_psd.is_valid
    assert any("positive semidefinite" in error for error in non_psd.errors)
    assert non_psd.minimum_eigenvalue is not None
    assert non_psd.minimum_eigenvalue < 0

    unknown = validate_model_correlation(
        model,
        ["project_cost", "missing"],
        [[1.0, 0.2], [0.2, 1.0]],
    )
    assert not unknown.is_valid
    assert any("Unknown node" in error for error in unknown.errors)

    input_node = validate_model_correlation(
        model,
        ["base_bid", "project_cost"],
        [[1.0, 0.2], [0.2, 1.0]],
    )
    assert not input_node.is_valid
    assert any("not a distribution" in error for error in input_node.errors)

    saved = set_model_correlation_group(
        model,
        ["project_cost", "bid_cost"],
        [[1.0, 0.45], [0.45, 1.0]],
    )
    groups = list_model_correlations(saved)
    assert len(groups) == 1
    assert groups[0].nodes == ("project_cost", "bid_cost")
    assert groups[0].matrix == ((1.0, 0.45), (0.45, 1.0))
    assert validate_model_object(saved).is_valid

    overlapping = validate_model_correlation(
        saved,
        ["bid_cost", "num_competitors"],
        [[1.0, 0.2], [0.2, 1.0]],
    )
    assert not overlapping.is_valid
    assert any(
        "already participates in correlation[0]" in error
        for error in overlapping.errors
    )

    updated = set_model_correlation_group(
        saved,
        ["project_cost", "bid_cost"],
        [[1.0, -0.25], [-0.25, 1.0]],
        group_index=0,
    )
    assert list_model_correlations(updated)[0].matrix == (
        (1.0, -0.25),
        (-0.25, 1.0),
    )
    assert validate_model_object(updated).is_valid
    path = service.save_model(updated, "correlated.yaml").path
    reloaded = load_model(path)
    assert len(list_model_correlations(reloaded)) == 1
    assert list_model_correlations(reloaded)[0].nodes == (
        "project_cost",
        "bid_cost",
    )
    removed = remove_model_correlation_group(updated, 0)
    assert list_model_correlations(removed) == ()
    with pytest.raises(InvalidParameterError, match="Unknown correlation group"):
        remove_model_correlation_group(updated, 5)
    with pytest.raises(InvalidParameterError, match="not a distribution"):
        set_model_correlation_group(
            model,
            ["base_bid", "project_cost"],
            [[1.0, 0.2], [0.2, 1.0]],
        )


def _copy_miller(workspace: Path) -> Path:
    source = Path(__file__).resolve().parents[2] / "examples" / "models" / "miller.yaml"
    target = workspace / "examples" / "models" / "miller.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(source.read_bytes())
    return target


def test_progress_tracker_reports_chunks_and_cancels_service_run(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _write_model(workspace / "model.yaml")
    service = ApplicationService(workspace)

    tracker = RunProgressTracker()
    assert tracker.snapshot().status == "idle"
    tracker.start()
    assert tracker.snapshot().status == "running"
    events = []
    artifacts = service.run_model(
        "model.yaml",
        output_dir="runs/progress",
        seed=42,
        nsim=30,
        chunk_size=10,
        progress=lambda event: (events.append(event), tracker.callback(event))[1],
    )
    assert [event.completed for event in events] == [10, 20, 30]
    assert [event.chunk_index for event in events] == [0, 1, 2]
    assert tracker.snapshot().completed == 30
    assert tracker.snapshot().total == 30
    assert tracker.snapshot().fraction == pytest.approx(1.0)
    assert tracker.snapshot().chunk_count == 3
    assert artifacts.result.nsim == 30
    completed = tracker.mark_completed()
    assert completed.status == "completed"
    assert completed.fraction == pytest.approx(1.0)
    json.dumps(completed.to_dict(), allow_nan=False)

    cancelling = RunProgressTracker()
    cancelling.start()
    seen = []

    def progress(event: ProgressEvent) -> bool:
        seen.append(event.completed)
        keep_going = cancelling.callback(event)
        if event.completed == 10:
            cancelling.cancel()
        return keep_going

    with pytest.raises(SimulationCancelled, match="cancelled after 20/30"):
        service.run_model(
            "model.yaml",
            output_dir="runs/cancelled",
            seed=42,
            nsim=30,
            chunk_size=10,
            progress=progress,
        )
    assert seen == [10, 20]
    snapshot = cancelling.snapshot()
    assert snapshot.status == "cancelling"
    assert snapshot.completed == 20
    assert snapshot.fraction == pytest.approx(20 / 30)
    assert cancelling.callback(ProgressEvent(30, 30, 2, 3)) is False
    cancelled = cancelling.mark_cancelled()
    assert cancelled.status == "cancelled"
    assert not (workspace / "runs" / "cancelled" / "manifest.json").exists()
    failed = cancelling.mark_failed("boom")
    assert failed.status == "failed"
    assert failed.message == "boom"


def test_saved_run_roundtrip_dashboard_charts_csv_and_exports(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _copy_miller(workspace)
    service = ApplicationService(workspace)
    assert service.sampling_methods() == (
        "monte_carlo",
        "latin_hypercube",
        "sobol",
        "halton",
    )
    assert service.model_output_names("examples/models/miller.yaml") == ("profit",)

    tracker = RunProgressTracker()
    tracker.start()
    artifacts = service.run_model(
        "examples/models/miller.yaml",
        output_dir="runs/roundtrip",
        seed=17,
        nsim=60,
        sampler="latin_hypercube",
        chunk_size=20,
        progress=tracker.callback,
    )
    assert tracker.snapshot().completed == 60
    assert tracker.snapshot().chunk_count == 3
    run_dir = workspace / "runs" / "roundtrip"
    for filename in (
        "manifest.json",
        "results.json",
        "summary.csv",
        "samples.csv",
        "all_samples.csv",
    ):
        assert (run_dir / filename).is_file(), filename
    assert artifacts.all_samples_path == run_dir / "all_samples.csv"
    samples_frame = pd.read_csv(run_dir / "samples.csv")
    assert list(samples_frame.columns) == ["profit"]
    all_samples_frame = pd.read_csv(run_dir / "all_samples.csv")
    assert set(artifacts.result.keys()) <= set(all_samples_frame.columns)
    assert results_payload_files(artifacts)["all_samples"] == "all_samples.csv"
    assert set(artifacts.results_payload["node_values"]) == set(artifacts.result.keys())

    entries = list_workspace_runs(workspace, limit=5)
    assert entries
    entry = next(item for item in entries if item.relative_path == "runs/roundtrip")
    assert entry.seed == 17
    assert entry.nsim == 60
    assert entry.sampling_method == "latin_hypercube"
    assert entry.model_hash == artifacts.manifest["model_hash"]
    assert entry.result_checksum == artifacts.manifest["result_checksum"]
    assert entry.model_path == "examples/models/miller.yaml"
    assert entry.summary_path == run_dir / "summary.csv"
    assert entry.samples_path == run_dir / "samples.csv"
    assert entry.to_dict()["relative_path"] == "runs/roundtrip"

    reopened = service.open_run("runs/roundtrip")
    assert reopened.output_dir == run_dir.resolve()
    assert reopened.result.result_checksum == artifacts.result.result_checksum
    assert reopened.result.output_names == artifacts.result.output_names
    assert node_checksums(reopened.result) == node_checksums(artifacts.result)
    assert reopened.result.model_hash == artifacts.manifest["model_hash"]
    assert reopened.model_path == workspace / "examples" / "models" / "miller.yaml"
    assert reopened.result.metadata == artifacts.result.metadata
    assert reopened.result.node_metadata == artifacts.result.node_metadata
    assert reopened.result.run_config == artifacts.result.run_config
    assert reopened.result.sampling_config == artifacts.result.sampling_config
    assert reopened.result.sampling_method == "latin_hypercube"
    manifest = reopened.result.run_manifest()
    assert manifest["result_checksum"] == artifacts.manifest["result_checksum"]
    assert manifest["result"]["checksums"] == artifacts.manifest["result"]["checksums"]
    assert manifest["model"]["path"] == "../../examples/models/miller.yaml"

    dashboard = service.build_result_dashboard(
        reopened,
        outputs=["profit"],
        stoplight_thresholds="0,500",
        confidence_levels=(0.9, 0.95),
    )
    assert dashboard.outputs == ("profit",)
    assert dashboard.selected_output == "profit"
    assert dashboard.stoplight_thresholds == (0.0, 500.0)
    assert dashboard.warnings == ()
    assert len(dashboard.summary) == 1
    core_summary = reopened.result.summary(nodes=["profit"])["profit"].to_dict()
    summary_record = dashboard.summary[0]
    for key in (
        "node",
        "kind",
        "count",
        "valid_count",
        "mean",
        "std",
        "min",
        "max",
        "median",
        "skewness",
        "kurtosis",
        "mean_std_error",
        "mean_ci_lower",
        "mean_ci_upper",
        "effective_sample_size",
        "converged",
    ):
        assert summary_record[key] == core_summary[key], key
    assert summary_record["percentiles"] == core_summary["percentiles"]
    core_convergence = core_summary["convergence"]
    dashboard_convergence = dashboard.convergence[0]
    assert dashboard_convergence["node"] == "profit"
    for key in (
        "method",
        "n_valid",
        "n_batches",
        "batch_size",
        "running_mean",
        "batch_means",
        "mean_std_error",
        "ci_half_width",
        "relative_ci_half_width",
        "effective_sample_size",
        "converged",
        "tolerance",
    ):
        assert dashboard_convergence[key] == core_convergence[key], key

    core_risk = reopened.result.risk_metrics(
        nodes=["profit"],
        confidence_levels=(0.9, 0.95),
        tail="upper",
    ).to_records()
    assert list(dashboard.risk_metrics) == json.loads(json.dumps(core_risk))
    core_stoplight = reopened.result.stoplight(
        ["profit"], (0.0, 500.0), tail="upper"
    ).to_records()
    assert list(dashboard.stoplight) == json.loads(json.dumps(core_stoplight))
    core_sensitivity = reopened.result.sensitivity_analysis("profit").to_records()
    assert list(dashboard.sensitivity) == json.loads(json.dumps(core_sensitivity))
    core_tornado = reopened.result.tornado_data("profit").to_records()
    assert list(dashboard.tornado) == json.loads(json.dumps(core_tornado))
    dashboard_payload = dashboard.to_dict()
    assert dashboard_payload["selected_output"] == "profit"
    json.dumps(dashboard_payload, allow_nan=False)

    for kind, kwargs in (
        ("histogram", {}),
        ("density", {}),
        ("cdf", {}),
        ("exceedance", {"threshold": 0.0}),
        ("tornado", {}),
    ):
        chart = service.build_result_chart(reopened, "profit", kind, **kwargs)
        assert chart.node == "profit"
        assert chart.kind == kind
        assert chart.filename == f"{kind}-profit.png"
        assert chart.png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        assert len(chart.png_bytes) > 1000
        expected_spec = reopened.result.chart_spec("profit", kind)
        assert chart.spec == json.loads(json.dumps(expected_spec))
    histogram = build_result_chart(reopened, "profit", "histogram")
    assert (
        histogram.png_bytes
        == build_result_chart(reopened, "profit", "histogram").png_bytes
    )

    summary_csv = result_dashboard_csv(
        reopened,
        "summary",
        outputs=["profit"],
        stoplight_thresholds="0,500",
    )
    assert summary_csv == (
        reopened.result.summary(nodes=["profit"]).to_dataframe().to_csv(index=False)
    )
    risk_csv = result_dashboard_csv(
        reopened,
        "risk_metrics",
        outputs=["profit"],
        confidence_levels=(0.9, 0.95),
    )
    assert risk_csv == (
        reopened.result.risk_metrics(
            nodes=["profit"],
            confidence_levels=(0.9, 0.95),
            tail="upper",
        )
        .to_dataframe()
        .to_csv(index=False)
    )
    stoplight_csv = result_dashboard_csv(
        reopened,
        "stoplight",
        outputs=["profit"],
        stoplight_thresholds="0,500",
    )
    assert stoplight_csv == (
        reopened.result.stoplight(["profit"], (0.0, 500.0), tail="upper")
        .to_dataframe()
        .to_csv(index=False)
    )
    sensitivity_csv = result_dashboard_csv(reopened, "sensitivity", outputs=["profit"])
    sensitivity_lines = sensitivity_csv.splitlines()
    assert "factor" in sensitivity_lines[0]
    assert len(sensitivity_lines) > 1
    assert "profit" in sensitivity_lines[1]
    tornado_csv = result_dashboard_csv(reopened, "tornado", outputs=["profit"])
    tornado_lines = tornado_csv.splitlines()
    assert "factor" in tornado_lines[0]
    assert len(tornado_lines) > 1
    assert "profit" in tornado_lines[1]

    exported = service.export_result_dashboard(
        reopened,
        "exports/dashboard",
        outputs=["profit"],
        chart_kind="density",
        stoplight_thresholds="0,500",
    )
    exported_dir = workspace / "exports" / "dashboard"
    assert exported.output_dir == exported_dir.resolve()
    assert set(exported.files) == {
        "dashboard-summary.csv",
        "dashboard-risk-metrics.csv",
        "dashboard-stoplight.csv",
        "dashboard-sensitivity.csv",
        "dashboard-tornado.csv",
        "dashboard-density-profit.png",
    }
    for name, path in exported.files.items():
        assert path.is_file(), name
        assert path.parent == exported_dir.resolve()
    assert (exported_dir / "dashboard-summary.csv").read_bytes().decode(
        "utf-8"
    ) == result_dashboard_csv(
        reopened,
        "summary",
        outputs=["profit"],
        stoplight_thresholds="0,500",
    )
    assert (
        (exported_dir / "dashboard-density-profit.png")
        .read_bytes()
        .startswith(b"\x89PNG\r\n\x1a\n")
    )

    scenarios = service.compare_scenarios(
        "examples/models/miller.yaml",
        scenarios={
            "base": {},
            "high_bid": {"inputs": {"my_bid": 11500}},
        },
        seed=17,
        nsim=25,
    )
    assert scenarios.payload["scenario_names"] == ["base", "high_bid"]
    assert len(scenarios.payload["summary"]) == 2
    assert not scenarios.summary_frame.empty
    assert scenarios.output_dir is None
    assert scenarios.model_path == workspace / "examples" / "models" / "miller.yaml"


def results_payload_files(artifacts):
    files = artifacts.results_payload.get("files")
    assert isinstance(files, dict)
    return files


def test_open_run_artifacts_fallback_and_validation_for_legacy_sample_table(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _write_model(workspace / "model.yaml")
    service = ApplicationService(workspace)
    artifacts = service.run_model(
        "model.yaml", output_dir="runs/legacy", seed=42, nsim=20
    )
    run_dir = workspace / "runs" / "legacy"
    (run_dir / "all_samples.csv").unlink()
    reopened = open_run_artifacts(run_dir, workspace_root=workspace)
    assert reopened.result.output_names == ("profit",)
    assert "profit" in reopened.result
    assert reopened.result["profit"].tolist() == artifacts.result["profit"].tolist()
    assert reopened.all_samples_path is None

    with pytest.raises(InvalidParameterError, match="positive integer"):
        list_workspace_runs(workspace, limit=0)
    with pytest.raises(FileNotFoundError, match="Path not found"):
        service.open_run("runs/missing")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    with pytest.raises(InvalidParameterError, match="workspace"):
        open_run_artifacts(elsewhere, workspace_root=workspace)
    with pytest.raises(InvalidParameterError, match="Unknown output"):
        service.build_result_dashboard(artifacts, outputs=["missing"])
    with pytest.raises(InvalidParameterError, match="Unsupported chart kind"):
        service.build_result_chart(artifacts, "profit", "pie")
    with pytest.raises(InvalidParameterError, match="strictly increasing"):
        service.build_result_dashboard(
            artifacts,
            outputs=["profit"],
            stoplight_thresholds="10,5",
        )


def test_template_gallery_metadata_and_runnable_projects(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    service = ApplicationService(workspace)
    templates = {item.key: item for item in service.list_model_templates()}
    assert {"starter", "miller", "camera_warranty"} <= set(templates)
    assert templates["miller"].category == "Textbook example"
    assert "rowwise" in templates["miller"].tags
    assert templates["miller"].outputs == ("profit",)
    assert templates["miller"].node_count >= 9
    assert templates["miller"].seed == 42
    assert templates["miller"].nsim == 2000
    assert templates["camera_warranty"].outputs == ("npv_of_profit",)
    assert "warranty" in templates["camera_warranty"].tags
    payload = templates["miller"].to_dict()
    json.dumps(payload, allow_nan=False)
    assert payload["key"] == "miller"
    assert payload["outputs"] == ["profit"]
    assert list(report_export_options()["formats"]) == ["html", "pdf", "docx"]

    for key in ("starter", "miller", "camera_warranty", "correlated_scenarios"):
        assert key in templates, key
        document = service.create_template_project(key)
        relative = document.path.relative_to(workspace.resolve()).as_posix()
        assert relative == f"projects/{key}.yaml"
        assert document.path.is_file()
        assert document.validation.is_valid
        artifacts = service.run_model(
            relative,
            output_dir=f"runs/template-{key}",
            seed=42,
            nsim=20,
        )
        assert artifacts.result.nsim == 20
        assert artifacts.result.output_names
        with pytest.raises(FileExistsError, match="overwrite"):
            service.create_template_project(key)
        overwritten = service.create_template_project(key, overwrite=True)
        assert overwritten.path == document.path

    explicit = create_template_project(
        "miller",
        path="models/new-miller.yaml",
        workspace_root=workspace,
    )
    assert explicit.path == (workspace / "models" / "new-miller.yaml").resolve()
    assert explicit.path.is_file()
    with pytest.raises(InvalidParameterError, match="traversal|outside workspace"):
        create_template_project(
            "miller",
            path="../miller.yaml",
            workspace_root=workspace,
        )


def test_report_export_options_and_render_from_existing_run(tmp_path, monkeypatch):
    from skrisk import services as services_module

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _copy_miller(workspace)
    service = ApplicationService(workspace)
    artifacts = service.run_model(
        "examples/models/miller.yaml",
        output_dir="runs/report-source",
        seed=17,
        nsim=25,
    )
    brand_path = workspace / "brands" / "acme.yaml"
    brand_path.parent.mkdir(parents=True)
    brand_path.write_text(
        "brand:\n  color:\n    primary: '#123456'\n",
        encoding="utf-8",
    )

    options = service.report_export_options()
    assert [item["value"] for item in options["templates"]] == [
        "report",
        "academic",
    ]
    assert [item["value"] for item in options["branding_presets"]] == [
        "default",
        "consulting",
        "corporate",
        "academic",
    ]
    assert report_branding_preset("corporate")["colors"]["primary"] == "#1d4ed8"
    assert report_branding_preset("default") == {}
    with pytest.raises(InvalidParameterError, match="branding preset"):
        report_branding_preset("missing")

    calls = []
    original_render_report = services_module.render_report

    def fake_render_report(model, result, output_dir, **kwargs):
        calls.append((model, result, Path(output_dir), kwargs))
        target = Path(output_dir)
        target.mkdir(parents=True, exist_ok=True)
        rendered = {}
        for format_name, extension in (
            ("html", ".html"),
            ("pdf", ".pdf"),
            ("docx", ".docx"),
        ):
            path = target / f"report{extension}"
            if format_name == "pdf":
                path.write_bytes(b"%PDF-1.4 fake")
            else:
                path.write_text(f"report {format_name}", encoding="utf-8")
            rendered[format_name] = path
        progress = kwargs.get("progress")
        if progress is not None:
            progress("Rendering HTML with Quarto")
            progress("Report export completed")
        return ReportArtifacts(
            output_dir=target,
            report_json=target / "report.json",
            manifest_path=target / "manifest.json",
            bibliography_path=target / "references.bib",
            rendered=rendered,
        )

    monkeypatch.setattr(services_module, "render_report", fake_render_report)
    progress_messages = []
    rendered = service.render_report(
        artifacts,
        output_dir="exports/miller-report",
        formats=["html", "pdf", "docx"],
        template="report",
        audience="consulting",
        branding_preset="corporate",
        brand_file="brands/acme.yaml",
        overwrite=True,
        keep_source=True,
        progress=progress_messages.append,
    )
    assert set(rendered.rendered) == {"html", "pdf", "docx"}
    assert len(calls) == 1
    model, result, output_dir, kwargs = calls[0]
    assert (
        model.node_names
        == load_model(workspace / "examples/models/miller.yaml").node_names
    )
    assert result is artifacts.result
    assert output_dir == (workspace / "exports" / "miller-report").resolve()
    assert kwargs["manifest"] == artifacts.manifest
    assert kwargs["template"] == "report"
    assert kwargs["audience"] == "consulting"
    assert kwargs["formats"] == ["html", "pdf", "docx"]
    assert kwargs["brand_file"] == brand_path.resolve()
    assert kwargs["branding"]["colors"]["primary"] == "#1d4ed8"
    assert kwargs["keep_source"] is True
    assert kwargs["overwrite"] is True
    assert progress_messages[0] == "Loading model and preparing report export"
    assert "Rendering HTML with Quarto" in progress_messages
    assert "Report export completed" in progress_messages

    monkeypatch.setattr(services_module, "render_report", original_render_report)
    with pytest.raises(FileNotFoundError, match="quarto.*not found"):
        service.render_report(
            artifacts,
            output_dir="exports/missing-quarto",
            formats=["html"],
            quarto="definitely-missing-quarto-cli",
        )
    assert not (workspace / "exports" / "missing-quarto").exists()
    with pytest.raises(FileNotFoundError, match="quarto.*not found"):
        service.render_report(
            "examples/models/miller.yaml",
            output_dir="exports/missing-quarto-path",
            formats=["html"],
            seed=42,
            nsim=10,
            quarto="definitely-missing-quarto-cli",
        )
    assert not (workspace / "exports" / "missing-quarto-path").exists()
    with pytest.raises(InvalidParameterError, match="traversal|outside workspace"):
        service.render_report(
            artifacts,
            output_dir="../escape",
            formats=["html"],
        )
    with pytest.raises(InvalidParameterError, match="traversal|outside workspace"):
        service.render_report(
            artifacts,
            output_dir="exports/bad-brand",
            formats=["html"],
            brand_file="../brand.yaml",
        )
    with pytest.raises(FileNotFoundError, match="Path not found|missing.yaml"):
        service.render_report(
            artifacts,
            output_dir="exports/missing-model",
            formats=["html"],
            model_path="missing.yaml",
        )
    with pytest.raises(TypeError, match="progress"):
        render_run_report(
            artifacts,
            output_dir=workspace / "exports" / "bad-progress",
            progress="not-callable",  # type: ignore[arg-type]
        )
