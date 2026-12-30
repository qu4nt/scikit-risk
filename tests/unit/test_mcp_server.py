"""Behavior tests for the optional MCP server adapter."""

import asyncio
import json
import shutil
import sys
import textwrap
import time
from pathlib import Path

import pytest
import yaml
from skrisk.cli import app
from skrisk.services import ApplicationService
from typer.testing import CliRunner

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters  # noqa: E402
from skrisk.exceptions import InvalidParameterError  # noqa: E402
from skrisk.mcp_server import McpDependencyError, create_server  # noqa: E402

MODELS = Path(__file__).resolve().parents[2] / "examples" / "models"
SCENARIO_MODEL = MODELS / "correlated_scenarios.yaml"
MODEL_YAML = """\
format_version: 1
seed: 7
nsim: 500
inputs:
  price: {value: 10.0}
distributions:
  demand:
    type: normal
    parameters: {mu: 100.0, sigma: 20.0}
outputs:
  revenue:
    expression: price * demand
"""
INVALID_YAML = MODEL_YAML.replace("price * demand", "price * missing_node")


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    return root


async def call(server, tool, **arguments):
    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content[0].text
    return result.structured_content


async def call_error(server, tool, **arguments):
    async with Client(server) as client:
        result = await client.call_tool(tool, arguments)
    assert result.is_error
    return result.content[0].text


async def test_server_exposes_the_intent_level_tools(workspace):
    async with Client(create_server(workspace)) as client:
        tools = (await client.list_tools()).tools
    assert {tool.name for tool in tools} == {
        "list_catalog",
        "list_models",
        "read_model",
        "validate_model",
        "save_model",
        "run_model",
        "summarize_run",
        "compare_scenarios",
    }
    assert all(tool.description for tool in tools)


async def test_catalog_lists_registries_and_a_valid_starter_model(workspace):
    server = create_server(workspace)
    catalog = await call(server, "list_catalog")
    service = ApplicationService(workspace)
    assert [item["name"] for item in catalog["distributions"]] == [
        item["name"] for item in service.distribution_catalog()
    ]
    assert [item["name"] for item in catalog["operations"]] == [
        item["name"] for item in service.operation_catalog()
    ]
    report = await call(
        server, "validate_model", model_yaml=catalog["starter_model_yaml"]
    )
    assert report["valid"] is True


async def test_validate_reports_located_errors_without_writing(workspace):
    server = create_server(workspace)
    assert (await call(server, "validate_model", model_yaml=MODEL_YAML))["valid"]
    report = await call(server, "validate_model", model_yaml=INVALID_YAML)
    assert report["valid"] is False
    assert any("missing_node" in issue["message"] for issue in report["errors"])
    assert {"code", "message", "node", "path"} <= set(report["errors"][0])
    assert list(workspace.iterdir()) == []


async def test_save_validates_and_requires_explicit_overwrite(workspace):
    server = create_server(workspace)
    saved = await call(server, "save_model", path="m.yaml", model_yaml=MODEL_YAML)
    assert saved["path"] == "m.yaml"
    assert saved["outputs"] == ["revenue"]
    before = (workspace / "m.yaml").read_bytes()

    changed = MODEL_YAML.replace("10.0", "12.0")
    message = await call_error(server, "save_model", path="m.yaml", model_yaml=changed)
    assert "overwrite" in message
    message = await call_error(
        server, "save_model", path="m.yaml", model_yaml=INVALID_YAML, overwrite=True
    )
    assert "missing_node" in message
    assert (workspace / "m.yaml").read_bytes() == before

    await call(server, "save_model", path="m.yaml", model_yaml=changed, overwrite=True)
    assert (workspace / "m.yaml").read_bytes() != before


@pytest.mark.parametrize("path", ["../escape.yaml", "/escape.yaml", "notes.txt"])
async def test_save_rejects_unsafe_paths(workspace, path):
    await call_error(
        create_server(workspace), "save_model", path=path, model_yaml=MODEL_YAML
    )
    assert list(workspace.iterdir()) == []
    assert not (workspace.parent / "escape.yaml").exists()


async def test_run_matches_service_and_never_reuses_a_run_directory(workspace):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")
    server = create_server(workspace)
    first = await call(server, "run_model", path="m.yaml")
    second = await call(server, "run_model", path="m.yaml")
    assert first["output_dir"] == "runs/m-001"
    assert second["output_dir"] == "runs/m-002"
    assert (first["seed"], first["nsim"]) == (7, 500)
    assert (workspace / first["files"]["manifest"]).is_file()

    expected = ApplicationService(workspace).run_model("m.yaml", output_dir="direct")
    assert first["result_checksum"] == expected.manifest["result_checksum"]
    assert second["result_checksum"] == first["result_checksum"]
    assert first["summary"][0]["mean"] == pytest.approx(
        float(expected.result["revenue"].mean())
    )
    # Per-sample and per-batch series stay on disk.
    assert len(json.dumps(first)) < 4_000

    override = await call(
        server, "run_model", path="m.yaml", output_dir="custom", seed=8, nsim=50
    )
    assert (override["seed"], override["nsim"]) == (8, 50)
    before = (workspace / "custom" / "results.json").read_bytes()
    message = await call_error(server, "run_model", path="m.yaml", output_dir="custom")
    assert "not empty" in message
    assert (workspace / "custom" / "results.json").read_bytes() == before


async def test_run_enforces_nsim_limit_for_arguments_and_model_files(workspace):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")
    server = create_server(workspace, max_nsim=100)
    assert "100" in await call_error(server, "run_model", path="m.yaml")
    assert "100" in await call_error(server, "run_model", path="m.yaml", nsim=101)
    assert not (workspace / "runs").exists()
    assert (await call(server, "run_model", path="m.yaml", nsim=100))["nsim"] == 100


async def test_run_reports_model_errors_without_leaving_a_directory(workspace):
    (workspace / "bad.yaml").write_text(INVALID_YAML, encoding="utf-8")
    server = create_server(workspace)
    assert "missing_node" in await call_error(server, "run_model", path="bad.yaml")
    assert "not" in await call_error(server, "run_model", path="absent.yaml")
    assert not (workspace / "runs").exists()


async def test_summarize_run_reports_risk_and_threshold_probabilities(workspace):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")
    server = create_server(workspace)
    run = await call(server, "run_model", path="m.yaml")
    summary = await call(
        server,
        "summarize_run",
        output_dir=run["output_dir"],
        thresholds=[1000.0],
        confidence_levels=[0.9],
        tail="lower",
    )
    result = ApplicationService(workspace).open_run(run["output_dir"]).result
    values = result["revenue"]
    assert summary["probabilities"] == [
        {
            "node": "revenue",
            "threshold": 1000.0,
            "p_above": pytest.approx(float((values > 1000).mean())),
            "p_at_or_below": pytest.approx(float((values <= 1000).mean())),
        }
    ]
    risk = summary["risk_metrics"][0]
    assert risk["tail"] == "lower"
    assert risk["var"]["0.9"] == pytest.approx(
        result.risk_metrics(confidence_levels=[0.9], tail="lower").to_records()[0][
            "var"
        ]["0.9"]
    )
    assert "unknown" in await call_error(
        server, "summarize_run", output_dir=run["output_dir"], nodes=["unknown"]
    )


async def test_compare_scenarios_uses_declared_or_explicit_scenarios(workspace):
    shutil.copy(SCENARIO_MODEL, workspace / "s.yaml")
    server = create_server(workspace)
    declared = await call(server, "compare_scenarios", path="s.yaml", nsim=200)
    assert declared["scenario_names"] == ["base", "high_price", "tight_capacity"]
    means = {row["scenario"]: row["mean"] for row in declared["summary"]}
    assert means["high_price"] > means["base"]

    explicit = await call(
        server,
        "compare_scenarios",
        path="s.yaml",
        nsim=200,
        scenarios={"base": {}, "cheap": {"inputs": {"price": 5.0}}},
    )
    assert explicit["scenario_names"] == ["base", "cheap"]
    assert [path.name for path in workspace.iterdir()] == ["s.yaml"]


async def test_compare_scenarios_limits_total_simulations(workspace):
    shutil.copy(SCENARIO_MODEL, workspace / "s.yaml")
    server = create_server(workspace, max_nsim=500)
    assert "600" in await call_error(
        server, "compare_scenarios", path="s.yaml", nsim=200
    )
    # Scenario settings take precedence over the nsim argument.
    assert "10000" in await call_error(
        server,
        "compare_scenarios",
        path="s.yaml",
        nsim=10,
        scenarios={"big": {"settings": {"nsim": 10_000}}},
    )
    await call(server, "compare_scenarios", path="s.yaml", nsim=100)


async def test_resources_serve_schema_and_example_models(workspace):
    server = create_server(workspace)
    async with Client(server) as client:
        uris = {str(item.uri) for item in (await client.list_resources()).resources}
        assert {
            "skrisk://schema",
            "skrisk://examples/starter",
            "skrisk://examples/miller",
        } <= uris
        schema = await client.read_resource("skrisk://schema")
        assert "$schema" in json.loads(schema.contents[0].text)
        for uri in sorted(uri for uri in uris if "/examples/" in uri):
            text = (await client.read_resource(uri)).contents[0].text
            assert (await call(server, "validate_model", model_yaml=text))["valid"], uri


def test_create_server_rejects_invalid_limits(workspace):
    with pytest.raises(InvalidParameterError):
        create_server(workspace, max_nsim=0)


async def test_cli_serves_over_stdio(workspace):
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-m", "skrisk", "mcp", "--workspace", str(workspace)],
    )
    async with Client(parameters) as client:
        result = await client.call_tool(
            "save_model", {"path": "m.yaml", "model_yaml": MODEL_YAML}
        )
    assert not result.is_error
    assert (workspace / "m.yaml").is_file()


def test_cli_rejects_missing_workspace(tmp_path):
    missing = tmp_path / "missing"
    result = CliRunner().invoke(app, ["mcp", "--workspace", str(missing)])
    assert result.exit_code == 1
    assert "missing" in result.output
    assert not missing.exists()


async def test_categorical_nodes_report_counts_without_blocking_numeric_risk(
    workspace,
):
    text = """\
format_version: 1
seed: 1
nsim: 200
distributions:
  weather:
    type: categorical
    parameters: {labels: [dry, wet], probabilities: [0.3, 0.7]}
  demand:
    type: normal
    parameters: {mu: 100.0, sigma: 20.0}
"""
    server = create_server(workspace)
    await call(server, "save_model", path="w.yaml", model_yaml=text)
    run = await call(server, "run_model", path="w.yaml")
    by_node = {record["node"]: record for record in run["summary"]}
    assert sum(by_node["weather"]["counts"].values()) == 200
    assert "mean" not in by_node["weather"]

    summary = await call(
        server, "summarize_run", output_dir=run["output_dir"], thresholds=[100.0]
    )
    assert {record["node"] for record in summary["summary"]} == {"weather", "demand"}
    assert [record["node"] for record in summary["risk_metrics"]] == ["demand"]
    assert [record["node"] for record in summary["probabilities"]] == ["demand"]


async def test_concurrent_writes_never_overwrite_each_other(workspace):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")
    async with Client(create_server(workspace)) as client:
        for index in range(4):
            runs = await asyncio.gather(
                *(
                    client.call_tool(
                        "run_model",
                        {
                            "path": "m.yaml",
                            "output_dir": f"same-{index}",
                            "seed": seed,
                            "nsim": 5_000 + seed,
                        },
                    )
                    for seed in (1, 2)
                )
            )
            assert sorted(run.is_error for run in runs) == [False, True]
            winner = next(run for run in runs if not run.is_error)
            reopened = await client.call_tool(
                "summarize_run", {"output_dir": f"same-{index}"}
            )
            assert not reopened.is_error, reopened.content[0].text
            assert (
                reopened.structured_content["nsim"] == winner.structured_content["nsim"]
            )

            saves = await asyncio.gather(
                *(
                    client.call_tool(
                        "save_model",
                        {
                            "path": f"new-{index}.yaml",
                            "model_yaml": MODEL_YAML.replace("10.0", price),
                        },
                    )
                    for price in ("11.0", "12.0")
                )
            )
            assert sorted(save.is_error for save in saves) == [False, True]


async def test_failed_runs_leave_the_workspace_unchanged(workspace):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")
    (workspace / "mine").mkdir()
    server = create_server(workspace)
    await call_error(server, "run_model", path="m.yaml", nsim=0)
    await call_error(server, "run_model", path="m.yaml", nsim=0, output_dir="mine")
    await call_error(server, "run_model", path="m.yaml", nsim=0, output_dir="a/b/c")
    await call_error(server, "run_model", path="m.yaml", output_dir="deep/" + "x" * 300)
    assert sorted(path.name for path in workspace.iterdir()) == ["m.yaml", "mine"]


async def test_high_cardinality_counts_are_not_returned(workspace):
    text = """\
format_version: 1
seed: 1
nsim: 2000
distributions:
  d:
    type: normal
    parameters: {mu: 0.0, sigma: 1.0}
outputs:
  mixed: {expression: "where(d > 0, 'a', d)"}
"""
    server = create_server(workspace)
    await call(server, "save_model", path="x.yaml", model_yaml=text)
    run = await call(server, "run_model", path="x.yaml")
    record = run["summary"][0]
    assert "counts" not in record
    assert record["category_count"] > 50
    assert len(json.dumps(run)) < 4_000


@pytest.mark.parametrize("nsim", [None, [1], "many"])
async def test_malformed_scenario_settings_return_readable_errors(workspace, nsim):
    shutil.copy(SCENARIO_MODEL, workspace / "s.yaml")
    message = await call_error(
        create_server(workspace),
        "compare_scenarios",
        path="s.yaml",
        scenarios={"bad": {"settings": {"nsim": nsim}}},
    )
    assert message != "Error executing tool compare_scenarios"


@pytest.mark.parametrize("tool", ["run_model", "compare_scenarios"])
async def test_limit_applies_to_the_model_version_that_runs(
    workspace, monkeypatch, tool
):
    """A save that lands after the limit check must not raise the run's nsim."""
    target = workspace / "s.yaml"
    shutil.copy(SCENARIO_MODEL, target)
    small = target.read_text(encoding="utf-8").replace("nsim: 2000", "nsim: 100")
    target.write_text(small, encoding="utf-8")
    server = create_server(workspace, max_nsim=500)
    large = small.replace("nsim: 100\n", "nsim: 400000\n")
    assert large != small
    original = ApplicationService.open_model
    saves = []

    async with Client(server) as client:
        loop = asyncio.get_running_loop()

        def open_then_save(self, path, **kwargs):
            document = original(self, path, **kwargs)
            if not saves:
                saves.append(
                    asyncio.run_coroutine_threadsafe(
                        client.call_tool(
                            "save_model",
                            {"path": "s.yaml", "model_yaml": large, "overwrite": True},
                        ),
                        loop,
                    )
                )
                # Give the save time to land if nothing prevents it.
                time.sleep(0.5)
            return document

        monkeypatch.setattr(ApplicationService, "open_model", open_then_save)
        result = await client.call_tool(tool, {"path": "s.yaml"})
        saved = await asyncio.wrap_future(saves[0])
    assert not saved.is_error
    assert not result.is_error, result.content[0].text
    assert result.structured_content["summary"][0]["valid_count"] == 100


async def test_negative_scenario_nsim_cannot_offset_the_limit(workspace):
    shutil.copy(SCENARIO_MODEL, workspace / "s.yaml")
    message = await call_error(
        create_server(workspace, max_nsim=500),
        "compare_scenarios",
        path="s.yaml",
        scenarios={
            "big": {"settings": {"nsim": 1_000}},
            "negative": {"settings": {"nsim": -1_000}},
        },
    )
    assert "positive" in message


async def test_run_that_fails_while_writing_leaves_no_partial_run(
    workspace, monkeypatch
):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")

    def fail_midway(self, path, *, output_dir, **kwargs):
        (output_dir / "manifest.json").write_text("{}", encoding="utf-8")
        raise OSError("No space left on device")

    server = create_server(workspace)
    monkeypatch.setattr(ApplicationService, "run_model", fail_midway)
    assert "No space" in await call_error(server, "run_model", path="m.yaml")
    assert [path.name for path in workspace.iterdir()] == ["m.yaml"]

    # Others may write to a directory that already existed, so nothing is deleted.
    (workspace / "mine").mkdir()

    def write_then_fail(*args, **kwargs):
        (workspace / "mine" / "theirs.txt").write_text("keep", encoding="utf-8")
        raise OSError("No space left on device")

    monkeypatch.setattr(ApplicationService, "run_model", write_then_fail)
    message = await call_error(server, "run_model", path="m.yaml", output_dir="mine")
    assert "No space" in message
    assert "partial files" in message
    assert (workspace / "mine" / "theirs.txt").read_text(encoding="utf-8") == "keep"


def test_incompatible_sdk_reports_install_guidance(workspace, monkeypatch):
    monkeypatch.setitem(sys.modules, "mcp.server", None)
    with pytest.raises(McpDependencyError, match="extra mcp"):
        create_server(workspace)


async def test_list_models_reports_paths_titles_and_validity(workspace):
    server = create_server(workspace)
    assert await call(server, "list_models") == {"models": [], "truncated": False}
    (workspace / "sub").mkdir()
    shutil.copy(SCENARIO_MODEL, workspace / "sub" / "s.yaml")
    (workspace / "bad.yaml").write_text(INVALID_YAML, encoding="utf-8")
    (workspace / "compose.yaml").write_text("services: {}\n", encoding="utf-8")
    listing = await call(server, "list_models")
    by_path = {item["path"]: item for item in listing["models"]}
    assert by_path["sub/s.yaml"]["valid"] is True
    assert by_path["sub/s.yaml"]["title"] == "Correlated Demand and Cost Model"
    assert by_path["bad.yaml"]["valid"] is False
    assert not any(str(workspace) in path for path in by_path)

    for index in range(60):
        (workspace / f"m{index}.yaml").write_text("{}", encoding="utf-8")
    listing = await call(server, "list_models")
    assert len(listing["models"]) == 50
    assert listing["truncated"] is True


async def test_read_model_returns_the_exact_text_and_its_errors(workspace):
    commented = "# reviewed by hand\n" + MODEL_YAML
    (workspace / "m.yaml").write_text(commented, encoding="utf-8")
    server = create_server(workspace)
    model = await call(server, "read_model", path="m.yaml")
    assert model["path"] == "m.yaml"
    assert model["model_yaml"] == commented
    assert model["valid"] is True

    # Invalid and even unparsable models stay readable so they can be repaired.
    for broken in (INVALID_YAML, MODEL_YAML + "outputs: [\n"):
        (workspace / "bad.yaml").write_text(broken, encoding="utf-8")
        model = await call(server, "read_model", path="bad.yaml")
        assert model["model_yaml"] == broken
        assert model["valid"] is False
        assert model["errors"]


async def test_read_model_only_exposes_model_files_in_the_workspace(workspace):
    secret = "s3cr3t-value"
    outside = workspace.parent / "outside.yaml"
    outside.write_text(MODEL_YAML, encoding="utf-8")
    (workspace / "link.yaml").symlink_to(outside)
    (workspace / "app.yaml").write_text(f"password: {secret}\n", encoding="utf-8")
    (workspace / "notes.txt").write_text("format_version: 1\n", encoding="utf-8")
    (workspace / "huge.yaml").write_text(MODEL_YAML + "#" * 300_000, encoding="utf-8")
    server = create_server(workspace)
    for path in ("../outside.yaml", str(outside), "link.yaml", "notes.txt", "no.yaml"):
        await call_error(server, "read_model", path=path)
    message = await call_error(server, "read_model", path="app.yaml")
    assert "not a scikit-risk model" in message
    assert secret not in message
    await call_error(server, "read_model", path="huge.yaml")


@pytest.mark.parametrize("tool", ["read_model", "run_model", "compare_scenarios"])
@pytest.mark.parametrize(
    "text",
    [
        "s3cr3t: 1\ns3cr3t: 2\n",
        "a: !s3cr3t 1\n",
        "a: *s3cr3t\n",
        "a: s3cr3t\n",
        "plugin: {format_version: 1}\npassword: s3cr3t\n",
        "plugin:\n  format_version: 1\npassword: s3cr3t\n",
        "# {format_version: 1}\npassword: s3cr3t\n",
        "note: |\n  a\n  format_version: 1\npassword: s3cr3t\n",
        "- format_version: 1\n- s3cr3t\n",
        "plugin: {format_version: 1}\npassword: *s3cr3t\n",
        "",
    ],
)
async def test_errors_never_quote_yaml_files_that_are_not_models(workspace, tool, text):
    (workspace / "app.yaml").write_text(text, encoding="utf-8")
    message = await call_error(create_server(workspace), tool, path="app.yaml")
    assert "not a scikit-risk model" in message
    assert "s3cr3t" not in message


@pytest.mark.parametrize("style", ["quoted", "json", "bom", "indented"])
async def test_model_marker_accepts_equivalent_yaml_styles(workspace, style):
    text = {
        "quoted": MODEL_YAML.replace("format_version", '"format_version"'),
        "json": json.dumps(yaml.safe_load(MODEL_YAML), indent=2),
        "bom": "\ufeff" + MODEL_YAML,
        "indented": textwrap.indent(MODEL_YAML, "  "),
    }[style]
    (workspace / "m.yaml").write_text(text, encoding="utf-8")
    server = create_server(workspace)
    assert (await call(server, "read_model", path="m.yaml"))["valid"] is True
    assert (await call(server, "run_model", path="m.yaml", nsim=50))["nsim"] == 50


async def test_failed_claim_keeps_a_run_created_by_another_process(
    workspace, monkeypatch
):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")
    server = create_server(workspace)
    real_mkdir = Path.mkdir

    def mkdir_after_other_process(self, *args, **kwargs):
        if self.name == "m-001" and not self.exists():
            real_mkdir(self)
            (self / "other.json").write_text("{}", encoding="utf-8")
        return real_mkdir(self, *args, **kwargs)

    monkeypatch.setattr(Path, "mkdir", mkdir_after_other_process)
    await call_error(server, "run_model", path="m.yaml", nsim=50)
    assert (workspace / "runs" / "m-001" / "other.json").is_file()


async def test_cleanup_failure_does_not_hide_the_run_error(workspace, monkeypatch):
    (workspace / "m.yaml").write_text(MODEL_YAML, encoding="utf-8")

    def fail(message):
        def raise_error(*args, **kwargs):
            raise OSError(message)

        return raise_error

    monkeypatch.setattr(ApplicationService, "run_model", fail("No space left"))
    monkeypatch.setattr("skrisk.mcp_server.shutil.rmtree", fail("File is locked"))
    message = await call_error(create_server(workspace), "run_model", path="m.yaml")
    assert message.index("No space left") < message.index("File is locked")
