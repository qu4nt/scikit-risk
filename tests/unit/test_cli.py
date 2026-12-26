import json
import subprocess
import sys
from pathlib import Path

from skrisk import model_schema
from skrisk.cli import EXIT_ERROR, EXIT_OK, EXIT_USAGE, app, main
from skrisk.schema import load_model as schema_load_model
from typer.main import get_command
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parents[2]


def _runner() -> CliRunner:
    return CliRunner()


def _write_invalid_model(path: Path) -> None:
    path.write_text(
        """
format_version: 1
distributions:
  cost:
    type: normal
    parameters:
      mu: 0
      sigma: -1
outputs:
  profit:
    expression: cost * 2
""".lstrip(),
        encoding="utf-8",
    )


def test_cli_help_lists_documented_core_commands():
    result = _runner().invoke(app, ["--help"])
    assert result.exit_code == EXIT_OK
    output = result.output
    for command in (
        "init",
        "validate",
        "run",
        "graph",
        "list-distributions",
        "schema",
        "replay",
        "sensitivity",
        "fit",
        "scenarios",
        "report",
        "ui",
    ):
        assert command in output
    assert "Exit codes" in output

    version = _runner().invoke(app, ["--version"])
    assert version.exit_code == EXIT_OK
    assert version.stdout.strip()

    from skrisk import __version__

    assert version.stdout.strip() == __version__


def test_cli_init_scaffolds_valid_model_and_handles_existing_files(tmp_path):
    runner = _runner()
    target = tmp_path / "starter.yaml"
    result = runner.invoke(
        app,
        [
            "init",
            str(target),
            "--name",
            "cli-starter",
            "--title",
            "CLI Starter",
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["path"] == str(target)
    assert payload["format_version"] == 1
    assert payload["created"] is True
    assert target.is_file()
    assert payload["model_hash"] == schema_load_model(target).model_hash

    validation = runner.invoke(app, ["validate", str(target), "--json"])
    assert validation.exit_code == EXIT_OK
    report = json.loads(validation.stdout)
    assert report["valid"] is True
    assert report["errors"] == []

    duplicate = runner.invoke(app, ["init", str(target), "--json"])
    assert duplicate.exit_code == EXIT_ERROR
    duplicate_payload = json.loads(duplicate.stdout)
    assert duplicate_payload["status"] == "error"
    assert "overwrite" in duplicate_payload["error"]

    forced = runner.invoke(
        app,
        [
            "init",
            "--output",
            str(target),
            "--force",
            "--title",
            "Replaced",
            "--json",
        ],
    )
    assert forced.exit_code == EXIT_OK
    assert "Replaced" in target.read_text(encoding="utf-8")

    default_target = tmp_path / "default" / "model.yaml"
    default_result = runner.invoke(app, ["init", str(default_target)])
    assert default_result.exit_code == EXIT_OK
    assert "Created model file" in default_result.output

    conflict = runner.invoke(
        app,
        ["init", str(target), "--output", str(tmp_path / "other.yaml"), "--json"],
    )
    assert conflict.exit_code == EXIT_USAGE
    assert conflict.exit_code != EXIT_OK


def test_cli_validate_invalid_model_returns_nonzero_with_node_errors(tmp_path):
    runner = _runner()
    invalid = tmp_path / "invalid.yaml"
    _write_invalid_model(invalid)

    human = runner.invoke(app, ["validate", str(invalid)])
    assert human.exit_code == EXIT_ERROR
    assert "Invalid model" in human.stderr
    assert "cost" in human.stderr
    assert "sigma" in human.stderr
    assert "outputs.profit" in human.stderr

    machine = runner.invoke(app, ["validate", str(invalid), "--json"])
    assert machine.exit_code == EXIT_ERROR
    payload = json.loads(machine.stdout)
    assert payload["valid"] is False
    assert payload["status"] == "invalid"
    assert payload["error_count"] >= 2
    nodes = {issue["node"] for issue in payload["errors"]}
    assert "cost" in nodes
    assert any(issue["code"] == "invalid_parameter" for issue in payload["errors"])
    assert any(issue["code"] == "unknown_variable" for issue in payload["errors"])

    missing = runner.invoke(app, ["validate", str(tmp_path / "missing.yaml")])
    assert missing.exit_code == EXIT_ERROR
    assert "Cannot read model file" in missing.stderr

    valid = runner.invoke(app, ["validate", str(tmp_path / "missing.yaml"), "--json"])
    assert valid.exit_code == EXIT_ERROR
    assert json.loads(valid.stdout)["valid"] is False


def test_cli_list_distributions_human_and_json():
    runner = _runner()
    human = runner.invoke(app, ["list-distributions"])
    assert human.exit_code == EXIT_OK
    for name in ("normal", "triangular", "binomial", "categorical", "pert"):
        assert name in human.stdout
    assert "Registered distributions" in human.stdout
    assert "Parameters" in human.stdout

    machine = runner.invoke(app, ["list-distributions", "--json"])
    assert machine.exit_code == EXIT_OK
    payload = json.loads(machine.stdout)
    assert payload["status"] == "ok"
    assert payload["count"] == len(payload["distributions"])
    names = {item["name"] for item in payload["distributions"]}
    assert {"normal", "uniform", "triangular", "binomial", "categorical"} <= names
    normal = next(item for item in payload["distributions"] if item["name"] == "normal")
    assert normal["kind"] == "normal"
    assert {"mu", "sigma"} <= set(normal["parameter_names"])
    assert normal["supports_truncation"] is True
    assert normal["description"]


def test_cli_run_writes_results_manifest_and_respects_seed_nsim(tmp_path):
    runner = _runner()
    model_path = tmp_path / "model.yaml"
    assert runner.invoke(app, ["init", str(model_path)]).exit_code == EXIT_OK
    output_dir = tmp_path / "out"
    result = runner.invoke(
        app,
        [
            "run",
            str(model_path),
            "--output",
            str(output_dir),
            "--seed",
            "123",
            "--nsim",
            "37",
            "--sampler",
            "lhs",
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["seed"] == 123
    assert payload["nsim"] == 37
    assert payload["sampling_method"] == "latin_hypercube"
    assert payload["output_dir"] == str(output_dir)
    assert payload["outputs"] == ["revenue"]

    manifest_path = output_dir / "manifest.json"
    results_path = output_dir / "results.json"
    summary_path = output_dir / "summary.csv"
    samples_path = output_dir / "samples.csv"
    for path in (manifest_path, results_path, summary_path, samples_path):
        assert path.is_file(), path

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["seed"] == 123
    assert manifest["nsim"] == 37
    assert manifest["sampling_method"] == "latin_hypercube"
    assert manifest["model_hash"] == schema_load_model(model_path).model_hash
    assert manifest["result_checksum"] == payload["result_checksum"]
    assert manifest["model_format_version"] == 1

    results_payload = json.loads(results_path.read_text(encoding="utf-8"))
    assert results_payload["seed"] == 123
    assert results_payload["nsim"] == 37
    assert results_payload["sampling_method"] == "latin_hypercube"
    assert results_payload["result_checksum"] == manifest["result_checksum"]
    assert results_payload["outputs"] == ["revenue"]
    assert results_payload["summary"]["revenue"]["count"] == 37

    summary_lines = summary_path.read_text(encoding="utf-8").splitlines()
    assert summary_lines[0].split(",").count("node") == 1
    sample_lines = samples_path.read_text(encoding="utf-8").splitlines()
    assert sample_lines[0] == "revenue"
    assert len(sample_lines) == 38

    replay = runner.invoke(app, ["replay", str(manifest_path)])
    assert replay.exit_code == EXIT_OK
    assert replay.stdout.startswith("Replay verified")

    repeated_dir = tmp_path / "out-repeated"
    repeated = runner.invoke(
        app,
        [
            "run",
            str(model_path),
            "--output-dir",
            str(repeated_dir),
            "--seed",
            "123",
            "--nsim",
            "37",
            "--sampler",
            "latin_hypercube",
            "--json",
        ],
    )
    assert repeated.exit_code == EXIT_OK
    repeated_payload = json.loads(repeated.stdout)
    assert repeated_payload["result_checksum"] == payload["result_checksum"]

    different_seed = runner.invoke(
        app,
        [
            "run",
            "--model",
            str(model_path),
            "--output",
            str(tmp_path / "out-seed"),
            "--seed",
            "124",
            "--nsim",
            "37",
            "--sampler",
            "latin_hypercube",
            "--json",
        ],
    )
    assert different_seed.exit_code == EXIT_OK
    assert (
        json.loads(different_seed.stdout)["result_checksum"]
        != payload["result_checksum"]
    )

    explicit_manifest = tmp_path / "custom" / "run-manifest.json"
    custom = runner.invoke(
        app,
        [
            "run",
            str(model_path),
            "--output",
            str(tmp_path / "out-manifest"),
            "--manifest",
            str(explicit_manifest),
            "--seed",
            "5",
            "--nsim",
            "9",
            "--json",
        ],
    )
    assert custom.exit_code == EXIT_OK
    assert explicit_manifest.is_file()
    assert json.loads(explicit_manifest.read_text(encoding="utf-8"))["nsim"] == 9

    human = runner.invoke(
        app,
        [
            "run",
            str(model_path),
            "--output",
            str(tmp_path / "out-human"),
            "--seed",
            "5",
            "--nsim",
            "9",
        ],
    )
    assert human.exit_code == EXIT_OK
    assert "Simulation run" in human.stdout
    assert "Output directory" in human.stdout
    assert "Result checksum" in human.stdout
    assert "Output summary" in human.stdout


def test_cli_run_failure_paths_and_return_codes(tmp_path):
    runner = _runner()
    model_path = tmp_path / "model.yaml"
    assert runner.invoke(app, ["init", str(model_path)]).exit_code == EXIT_OK
    output_dir = tmp_path / "out"

    missing_output = runner.invoke(app, ["run", str(model_path), "--json"])
    assert missing_output.exit_code == EXIT_USAGE
    assert json.loads(missing_output.stdout)["status"] == "error"

    missing_model = runner.invoke(
        app,
        ["run", "--output", str(output_dir), "--json"],
    )
    assert missing_model.exit_code == EXIT_USAGE
    assert json.loads(missing_model.stdout)["status"] == "error"

    nonexistent = runner.invoke(
        app,
        ["run", str(tmp_path / "missing.yaml"), "--output", str(output_dir), "--json"],
    )
    assert nonexistent.exit_code == EXIT_ERROR
    payload = json.loads(nonexistent.stdout)
    assert payload["status"] == "error"
    assert "not found" in payload["error"]

    invalid = tmp_path / "invalid.yaml"
    _write_invalid_model(invalid)
    invalid_result = runner.invoke(
        app,
        ["run", str(invalid), "--output", str(output_dir), "--json"],
    )
    assert invalid_result.exit_code == EXIT_ERROR
    invalid_payload = json.loads(invalid_result.stdout)
    assert invalid_payload["issues"]
    assert any(issue["node"] == "cost" for issue in invalid_payload["issues"])

    bad_sampler = runner.invoke(
        app,
        [
            "run",
            str(model_path),
            "--output",
            str(output_dir),
            "--sampler",
            "not-a-sampler",
            "--json",
        ],
    )
    assert bad_sampler.exit_code == EXIT_ERROR
    assert "Unknown sampling method" in json.loads(bad_sampler.stdout)["error"]

    bad_nsim = runner.invoke(
        app,
        ["run", str(model_path), "--output", str(output_dir), "--nsim", "0"],
    )
    assert bad_nsim.exit_code == EXIT_USAGE

    file_output = tmp_path / "not-a-directory"
    file_output.write_text("x", encoding="utf-8")
    conflict = runner.invoke(
        app,
        ["run", str(model_path), "--output", str(file_output), "--json"],
    )
    assert conflict.exit_code == EXIT_ERROR
    assert json.loads(conflict.stdout)["status"] == "error"

    conflict_args = runner.invoke(
        app,
        [
            "run",
            str(model_path),
            "--model",
            str(tmp_path / "other.yaml"),
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert conflict_args.exit_code == EXIT_USAGE


def test_cli_schema_json_and_unknown_command_usage_error(tmp_path):
    runner = _runner()
    result = runner.invoke(app, ["schema", "--json"])
    assert result.exit_code == EXIT_OK
    assert json.loads(result.stdout) == model_schema()

    target = tmp_path / "schema.json"
    written = runner.invoke(app, ["schema", "--output", str(target)])
    assert written.exit_code == EXIT_OK
    assert written.stdout == ""
    assert json.loads(target.read_text(encoding="utf-8")) == model_schema()

    bad_version = runner.invoke(app, ["schema", "--version", "99", "--json"])
    assert bad_version.exit_code == EXIT_ERROR
    assert "Unsupported model format" in json.loads(bad_version.stdout)["error"]

    unknown = runner.invoke(app, ["unknown-command"])
    assert unknown.exit_code == EXIT_USAGE
    assert main(["unknown-command"]) == EXIT_USAGE
    assert main([]) == EXIT_USAGE


def test_cli_delegates_to_shared_service_layer(tmp_path, monkeypatch):
    import skrisk.cli as cli

    model_path = tmp_path / "model.yaml"
    _runner().invoke(app, ["init", str(model_path)])
    calls: dict[str, object] = {}
    original_validate = cli.validate_model_path
    original_run = cli.run_model_file

    def validate_spy(path):
        calls["validate"] = Path(path)
        return original_validate(path)

    def run_spy(model_path_arg, **kwargs):
        calls["run"] = (Path(model_path_arg), kwargs)
        return original_run(model_path_arg, **kwargs)

    monkeypatch.setattr(cli, "validate_model_path", validate_spy)
    monkeypatch.setattr(cli, "run_model_file", run_spy)
    runner = _runner()
    assert runner.invoke(app, ["validate", str(model_path)]).exit_code == EXIT_OK
    assert (
        runner.invoke(
            app,
            [
                "run",
                str(model_path),
                "--output",
                str(tmp_path / "out"),
                "--seed",
                "11",
                "--nsim",
                "12",
                "--sampler",
                "sobol",
                "--json",
            ],
        ).exit_code
        == EXIT_OK
    )
    assert calls["validate"] == model_path
    recorded_path, kwargs = calls["run"]  # type: ignore[misc]
    assert recorded_path == model_path
    assert kwargs["seed"] == 11
    assert kwargs["nsim"] == 12
    assert kwargs["sampler"] == "sobol"
    assert kwargs["output_dir"] == tmp_path / "out"


def test_cli_subprocess_module_and_console_script_entrypoints(tmp_path):
    help_result = subprocess.run(
        [sys.executable, "-m", "skrisk", "--help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert help_result.returncode == EXIT_OK, help_result.stderr
    for command in ("init", "validate", "run", "list-distributions", "schema"):
        assert command in help_result.stdout

    script = Path(sys.executable).with_name("skrisk")
    model_path = tmp_path / "model.yaml"
    commands = [str(script)] if script.is_file() else [sys.executable, "-m", "skrisk"]
    init_result = subprocess.run(
        [*commands, "init", str(model_path), "--json"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert init_result.returncode == EXIT_OK, init_result.stderr
    payload = json.loads(init_result.stdout)
    assert payload["status"] == "ok"
    assert model_path.is_file()

    run_result = subprocess.run(
        [
            *commands,
            "run",
            str(model_path),
            "--output",
            str(tmp_path / "out"),
            "--seed",
            "3",
            "--nsim",
            "8",
            "--json",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert run_result.returncode == EXIT_OK, run_result.stderr
    run_payload = json.loads(run_result.stdout)
    assert run_payload["seed"] == 3
    assert run_payload["nsim"] == 8
    manifest_path = Path(run_payload["manifest"])
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["seed"] == 3
    assert manifest["nsim"] == 8

    replay_result = subprocess.run(
        [*commands, "replay", str(manifest_path), "--json"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert replay_result.returncode == EXIT_OK, replay_result.stderr
    assert json.loads(replay_result.stdout)["verified"] is True


def _write_report_model(path: Path) -> None:
    path.write_text(
        """
format_version: 1
metadata:
  title: CLI Report Test
  authors:
    - Tester
distributions:
  x:
    type: normal
    parameters:
      mu: 0
      sigma: 1
outputs:
  profit:
    expression: x * 10
""".lstrip(),
        encoding="utf-8",
    )


def test_cli_report_help_documents_formats_templates_and_options():
    result = _runner().invoke(app, ["report", "--help"])
    assert result.exit_code == EXIT_OK
    command = get_command(app).commands["report"]
    help_text = (command.help or "").lower()
    for token in ("html", "pdf", "docx", "typst", "latex"):
        assert token in help_text
    option_names = {
        option for param in command.params for option in getattr(param, "opts", ())
    }
    for option in (
        "--format",
        "--template",
        "--report-template",
        "--csl",
        "--execute",
        "--brand",
        "--bundle",
        "--output",
        "--pdf-engine",
        "--audience",
        "--sections",
        "--outputs",
        "--stoplight-thresholds",
        "--model-dag",
    ):
        assert option in option_names
    export_options = {
        option
        for param in get_command(app).commands["export"].params
        for option in getattr(param, "opts", ())
    }
    assert "--model-dag" in export_options


def test_cli_report_error_paths(tmp_path, monkeypatch):
    runner = _runner()
    model_path = tmp_path / "model.yaml"
    _write_report_model(model_path)
    output_dir = tmp_path / "report-out"

    missing_output = runner.invoke(app, ["report", str(model_path), "--json"])
    assert missing_output.exit_code == EXIT_USAGE
    assert "output" in json.loads(missing_output.stdout)["error"]

    missing_model = runner.invoke(
        app, ["report", "--output", str(output_dir), "--json"]
    )
    assert missing_model.exit_code == EXIT_USAGE
    assert "model" in json.loads(missing_model.stdout)["error"].lower()

    both = runner.invoke(
        app,
        [
            "report",
            str(model_path),
            "--bundle",
            str(tmp_path / "report.json"),
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert both.exit_code == EXIT_USAGE
    assert "not both" in json.loads(both.stdout)["error"]

    bad_format = runner.invoke(
        app,
        [
            "report",
            str(model_path),
            "--output",
            str(output_dir),
            "--format",
            "rtf",
            "--json",
        ],
    )
    assert bad_format.exit_code == EXIT_ERROR
    assert "Unsupported report format" in json.loads(bad_format.stdout)["error"]
    assert not output_dir.exists()

    bad_sections = runner.invoke(
        app,
        [
            "report",
            str(model_path),
            "--output",
            str(output_dir),
            "--sections",
            "bogus-section",
            "--json",
        ],
    )
    assert bad_sections.exit_code == EXIT_ERROR
    assert "Unknown report section" in json.loads(bad_sections.stdout)["error"]

    missing_bundle = runner.invoke(
        app,
        [
            "report",
            "--bundle",
            str(tmp_path / "missing-report.json"),
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert missing_bundle.exit_code == EXIT_ERROR
    assert "Report bundle file not found" in json.loads(missing_bundle.stdout)["error"]

    def no_quarto(*args, **kwargs):
        raise FileNotFoundError("The 'quarto' CLI was not found. Install Quarto.")

    monkeypatch.setattr("skrisk.reporting.find_quarto", no_quarto)
    missing_quarto = runner.invoke(
        app,
        [
            "report",
            str(model_path),
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert missing_quarto.exit_code == EXIT_ERROR
    assert "quarto" in json.loads(missing_quarto.stdout)["error"].lower()
    assert not output_dir.exists()


def test_cli_ui_defaults_remote_opt_in_and_missing_dependency(tmp_path, monkeypatch):
    from skrisk.ui import UiDependencyError

    runner = _runner()
    help_result = runner.invoke(app, ["ui", "--help"])
    assert help_result.exit_code == EXIT_OK
    command = get_command(app).commands["ui"]
    option_names = {
        option for param in command.params for option in getattr(param, "opts", ())
    }
    for option in (
        "--host",
        "--port",
        "--allow-remote",
        "--workspace",
        "--show",
        "--native",
        "--window-size",
    ):
        assert option in option_names

    calls: list[dict] = []

    def fake_launch(**kwargs):
        calls.append(kwargs)
        return None

    monkeypatch.setattr("skrisk.cli.ensure_available", lambda: None)
    monkeypatch.setattr("skrisk.cli.launch_ui", fake_launch)
    default = runner.invoke(app, ["ui", "--no-show"])
    assert default.exit_code == EXIT_OK, default.stderr
    assert calls[-1]["host"] == "127.0.0.1"
    assert calls[-1]["port"] == 8080
    assert calls[-1]["allow_remote"] is False
    assert calls[-1]["show"] is False
    assert calls[-1]["reload"] is False
    assert "http://127.0.0.1:8080" in default.stdout

    calls.clear()

    def forbidden_launch(**kwargs):
        raise AssertionError("remote binding must be rejected before launch")

    monkeypatch.setattr("skrisk.cli.launch_ui", forbidden_launch)
    refused = runner.invoke(app, ["ui", "--host", "0.0.0.0"])
    assert refused.exit_code == EXIT_USAGE
    assert "--allow-remote" in refused.stderr
    assert calls == []

    monkeypatch.setattr("skrisk.cli.launch_ui", fake_launch)
    remote = runner.invoke(
        app,
        [
            "ui",
            "--host",
            "0.0.0.0",
            "--allow-remote",
            "--port",
            "9123",
            "--workspace",
            str(tmp_path),
            "--no-show",
        ],
    )
    assert remote.exit_code == EXIT_OK, remote.stderr
    assert "Warning" in remote.stderr
    assert "authentication" in remote.stderr
    assert calls[-1]["host"] == "0.0.0.0"
    assert calls[-1]["port"] == 9123
    assert calls[-1]["allow_remote"] is True
    assert calls[-1]["workspace_root"] == tmp_path
    assert calls[-1]["show"] is False

    calls.clear()
    native = runner.invoke(
        app,
        ["ui", "--native", "--window-size", "1024x768", "--no-show"],
    )
    assert native.exit_code == EXIT_OK, native.stderr
    assert calls[-1]["native"] is True
    assert calls[-1]["window_size"] == (1024, 768)
    bad_size = runner.invoke(app, ["ui", "--window-size", "bad"])
    assert bad_size.exit_code == EXIT_USAGE
    assert "WIDTHxHEIGHT" in bad_size.stderr

    calls.clear()

    def missing_dependencies():
        raise UiDependencyError(
            "NiceGUI is required for `skrisk ui`. Install with `uv sync --extra ui`."
        )

    monkeypatch.setattr("skrisk.cli.ensure_available", missing_dependencies)
    missing = runner.invoke(app, ["ui"])
    assert missing.exit_code == EXIT_ERROR
    assert "uv sync --extra ui" in missing.stderr
    assert calls == []
