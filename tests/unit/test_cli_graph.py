import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

from skrisk import Model, Normal, dump_model
from skrisk.cli import EXIT_ERROR, EXIT_OK, EXIT_USAGE, app
from skrisk.services import GraphArtifacts, render_model_graph_file
from typer.testing import CliRunner

_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _plain(text: str) -> str:
    return _ANSI_ESCAPE_RE.sub("", text)


def _runner() -> CliRunner:
    return CliRunner()


def _write_simple(path: Path) -> Path:
    model = Model(
        seed=42,
        nsim=100,
        metadata={
            "title": "Coffee baseline",
            "description": "Simple cart model",
            "authors": ["Maya"],
            "units": {"profit": "USD"},
        },
    )
    model.add_input("price", 4.5, "Price per cup")
    model.add_distribution(
        "demand",
        Normal(mu=100, sigma=15),
        description="Daily cups",
    )
    model.add_formula("revenue", "price * demand", description="Daily revenue")
    model.add_operation(
        "cost",
        "multiply",
        {"a": "price", "b": "demand"},
        rowwise=True,
        description="Cost calculation",
    )
    model.add_output_formula("profit", "revenue - cost", description="Monthly profit")
    dump_model(model, path)
    return path


def _write_diff_models(tmp_path: Path) -> tuple[Path, Path]:
    previous = Model(
        metadata={"title": "Previous cart", "units": {"profit": "USD"}},
        seed=42,
        nsim=100,
    )
    previous.add_input("price", 10, "Price")
    previous.add_input("old_cost", 5, "Old cost")
    previous.add_distribution("demand", Normal(mu=50, sigma=5), description="Demand")
    previous.add_formula("revenue", "price * demand", description="Revenue")
    previous.add_output_formula("profit", "revenue - old_cost", description="Profit")
    previous_path = tmp_path / "previous.yaml"
    dump_model(previous, previous_path)

    current = Model(
        metadata={"title": "Current cart", "units": {"profit": "USD"}},
        seed=42,
        nsim=100,
    )
    current.add_input("price", 12, "Price")
    current.add_input("cost", 5, "Cost")
    current.add_distribution("demand", Normal(mu=50, sigma=5), description="Demand")
    current.add_formula("revenue", "price * demand", description="Revenue")
    current.add_output_formula("profit", "revenue - cost", description="Profit")
    current_path = tmp_path / "current.yaml"
    dump_model(current, current_path)
    return previous_path, current_path


def _write_escaping_model(path: Path) -> Path:
    model = Model(
        metadata={
            "title": 'A <script>& "Cart"',
            "description": "Line <b> & > end",
            "authors": ["Alice & Bob"],
        }
    )
    model.add_input("x", "<script>&\"'", description="<img src=x onerror=1>")
    model.add_distribution("d", Normal(), description="Normal & <dist>")
    model.add_output_formula("y", "x * d", description="Out <script>")
    dump_model(model, path)
    return path


def _write_invalid_model(path: Path) -> Path:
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
    return path


def test_cli_graph_help_and_default_unicode_output(tmp_path):
    runner = _runner()
    help_result = runner.invoke(app, ["graph", "--help"])
    assert help_result.exit_code == EXIT_OK
    help_output = _plain(help_result.output)
    for expected in (
        "Render a model DAG",
        "--format",
        "--output",
        "--diff-from",
        "--title",
        "--theme",
        "--show-params",
        "--no-params",
        "--compact",
        "--expand",
        "--json",
    ):
        assert expected in help_output, expected

    model_path = _write_simple(tmp_path / "model.yaml")
    before = sorted(tmp_path.iterdir())
    result = runner.invoke(app, ["graph", str(model_path)])
    assert result.exit_code == EXIT_OK, result.output
    assert result.stdout.startswith("Model DAG: Coffee baseline\n")
    for expected in (
        "Legend:",
        "Layers (left → right)",
        "Edges (6)",
        "demand [Distribution] = normal(mu=100, sigma=15)",
        "revenue [Formula] = price * demand",
        "cost [Operation, rowwise] = multiply(a=price, b=demand)",
        "profit [Output, output] (USD)",
        "revenue ──▶ profit",
        "price ──▶ revenue",
    ):
        assert expected in result.stdout, expected
    assert sorted(tmp_path.iterdir()) == before  # no implicit writes

    # Explicit options change the terminal presentation.
    ascii_result = runner.invoke(app, ["graph", str(model_path), "--format", "ascii"])
    assert ascii_result.exit_code == EXIT_OK
    assert ascii_result.stdout.isascii()
    assert "Layers (left -> right)" in ascii_result.stdout
    assert "──▶" not in ascii_result.stdout

    no_params = runner.invoke(app, ["graph", str(model_path), "--no-params"])
    assert no_params.exit_code == EXIT_OK
    assert "normal(mu=100, sigma=15)" not in no_params.stdout
    assert "Daily cups" in no_params.stdout

    compact = runner.invoke(app, ["graph", str(model_path), "--compact"])
    assert compact.exit_code == EXIT_OK
    assert len(compact.stdout) < len(result.stdout)
    assert "Layer 0:" in compact.stdout

    retitled = runner.invoke(
        app,
        ["graph", str(model_path), "--title", "Renamed cart"],
    )
    assert retitled.exit_code == EXIT_OK
    assert retitled.stdout.startswith("Model DAG: Renamed cart\n")


def test_cli_graph_writes_mermaid_svg_and_png_with_explicit_outputs(tmp_path):
    runner = _runner()
    model_path = _write_simple(tmp_path / "model.yaml")

    mermaid_path = tmp_path / "nested" / "graph.mmd"
    mermaid = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--format",
            "mermaid",
            "--output",
            str(mermaid_path),
        ],
    )
    assert mermaid.exit_code == EXIT_OK, mermaid.output
    assert mermaid_path.is_file()
    mermaid_text = mermaid_path.read_text(encoding="utf-8")
    assert mermaid_text.startswith("%% Model DAG: Coffee baseline")
    assert "flowchart LR" in mermaid_text
    assert "classDef distribution fill:" in mermaid_text
    assert f"Wrote MERMAID: {mermaid_path}" in mermaid.stdout

    svg_path = tmp_path / "nested" / "graph.svg"
    svg = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--format",
            "svg",
            "--output",
            str(svg_path),
            "--theme",
            "brand",
            "--title",
            "Branded cart",
            "--no-params",
            "--compact",
        ],
    )
    assert svg.exit_code == EXIT_OK, svg.output
    assert svg_path.is_file()
    svg_text = svg_path.read_text(encoding="utf-8")
    ET.fromstring(svg_text)
    assert "Branded cart" in svg_text
    assert "#fffaf5" in svg_text  # brand theme
    assert "normal(mu=100, sigma=15)" not in svg_text
    assert "@media print" in svg_text
    assert f"Wrote SVG: {svg_path}" in svg.stdout

    png_path = tmp_path / "nested" / "graph.png"
    png = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--format",
            "png",
            "--output",
            str(png_path),
            "--theme",
            "dark",
        ],
    )
    assert png.exit_code == EXIT_OK, png.output
    assert png_path.is_file()
    png_bytes = png_path.read_bytes()
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert png_bytes[12:16] == b"IHDR"
    width, height = struct.unpack(">II", png_bytes[16:24])
    assert width > 600 and height > 300
    assert f"Wrote PNG: {png_path}" in png.stdout

    # SVG is text and may be streamed to stdout without writing a file.
    before = sorted(tmp_path.rglob("*"))
    streamed_svg = runner.invoke(
        app,
        ["graph", str(model_path), "--format", "svg"],
    )
    assert streamed_svg.exit_code == EXIT_OK
    assert streamed_svg.stdout.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert sorted(tmp_path.rglob("*")) == before

    # Format is inferred from an explicit output suffix when --format is omitted.
    inferred_svg = tmp_path / "inferred.svg"
    inferred = runner.invoke(
        app,
        ["graph", str(model_path), "--output", str(inferred_svg)],
    )
    assert inferred.exit_code == EXIT_OK, inferred.output
    assert inferred_svg.read_text(encoding="utf-8").startswith(
        '<svg xmlns="http://www.w3.org/2000/svg"'
    )


def test_cli_graph_json_payload_and_error_paths(tmp_path):
    runner = _runner()
    model_path = _write_simple(tmp_path / "model.yaml")

    result = runner.invoke(app, ["graph", str(model_path), "--json"])
    assert result.exit_code == EXIT_OK, result.output
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["model"] == str(model_path)
    assert payload["format"] == "unicode"
    assert payload["written"] is False
    assert payload["output"] is None
    assert payload["node_count"] == 5
    assert payload["edge_count"] == 6
    assert payload["error_count"] == 0
    assert payload["warning_count"] == 0
    assert payload["valid"] is True
    assert payload["has_cycle"] is False
    assert payload["outputs"] == ["profit"]
    assert payload["diff"] is None
    assert payload["node_type_counts"]["distribution"] == 1
    assert {node["name"] for node in payload["nodes"]} == {
        "price",
        "demand",
        "revenue",
        "cost",
        "profit",
    }
    assert len(payload["edges"]) == 6
    assert payload["graph"]["nodes"][0]["name"] == "price"

    json_path = tmp_path / "graph.json"
    with_output = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--format",
            "mermaid",
            "--output",
            str(json_path),
            "--json",
        ],
    )
    assert with_output.exit_code == EXIT_OK
    written_payload = json.loads(with_output.stdout)
    assert written_payload["written"] is True
    assert written_payload["output"] == str(json_path)
    assert json_path.is_file()

    missing_argument = runner.invoke(app, ["graph", "--json"])
    assert missing_argument.exit_code == EXIT_USAGE
    assert "model" in json.loads(missing_argument.stdout)["error"].lower()

    conflict = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--model",
            str(tmp_path / "other.yaml"),
            "--json",
        ],
    )
    assert conflict.exit_code == EXIT_USAGE
    assert "not both" in json.loads(conflict.stdout)["error"]

    missing_file = runner.invoke(
        app,
        ["graph", str(tmp_path / "missing.yaml"), "--json"],
    )
    assert missing_file.exit_code == EXIT_ERROR
    missing_payload = json.loads(missing_file.stdout)
    assert missing_payload["status"] == "error"
    assert "not found" in missing_payload["error"].lower()

    png_without_output = runner.invoke(
        app,
        ["graph", str(model_path), "--format", "png", "--json"],
    )
    assert png_without_output.exit_code == EXIT_USAGE
    assert "--output" in json.loads(png_without_output.stdout)["error"]

    for option, value, expected in (
        ("--format", "dot", "Unsupported DAG format"),
        ("--theme", "neon", "Unsupported DAG theme"),
    ):
        bad = runner.invoke(
            app,
            [
                "graph",
                str(model_path),
                option,
                value,
                "--json",
            ],
        )
        assert bad.exit_code == EXIT_ERROR
        assert expected in json.loads(bad.stdout)["error"]

    output_dir = tmp_path / "output-dir"
    output_dir.mkdir()
    dir_error = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--format",
            "svg",
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert dir_error.exit_code == EXIT_ERROR
    assert "directory" in json.loads(dir_error.stdout)["error"].lower()


def test_cli_graph_invalid_model_errors_are_actionable_and_write_nothing(tmp_path):
    runner = _runner()
    invalid = _write_invalid_model(tmp_path / "invalid.yaml")
    output_path = tmp_path / "out" / "graph.svg"

    human = runner.invoke(
        app,
        [
            "graph",
            str(invalid),
            "--format",
            "svg",
            "--output",
            str(output_path),
        ],
    )
    assert human.exit_code == EXIT_ERROR
    assert "sigma" in human.stderr
    assert "cost" in human.stderr
    assert "outputs.profit" in human.stderr
    assert not output_path.exists()
    assert not output_path.parent.exists()

    machine = runner.invoke(
        app,
        [
            "graph",
            str(invalid),
            "--format",
            "svg",
            "--output",
            str(output_path),
            "--json",
        ],
    )
    assert machine.exit_code == EXIT_ERROR
    payload = json.loads(machine.stdout)
    assert payload["status"] == "error"
    assert payload["issues"]
    assert any(issue["code"] == "invalid_parameter" for issue in payload["issues"])
    assert any(issue["code"] == "unknown_variable" for issue in payload["issues"])
    assert not output_path.parent.exists()


def test_cli_graph_diff_mode_highlights_changes_and_summary(tmp_path):
    runner = _runner()
    previous, current = _write_diff_models(tmp_path)

    human = runner.invoke(
        app,
        ["graph", str(current), "--diff-from", str(previous), "--compact"],
    )
    assert human.exit_code == EXIT_OK, human.output
    output = human.stdout
    for expected in (
        "Diff legend: + added",
        "Diff against previous model: Previous cart -> Current cart",
        "Added nodes (1): cost",
        "Removed nodes (1): old_cost",
        "Changed nodes (2): price (value), profit (expression, inputs, dependencies)",
        "Unchanged nodes (2): demand, revenue",
        "Added edges (1): cost -> profit",
        "Removed edges (1): old_cost -> profit",
        "Unchanged edges (3):",
        "[+]",
        "[-] old_cost",
        "[~]",
        "[=]",
        "cost",
        "old_cost",
    ):
        assert expected in output, expected
    assert "Current cart" in output

    machine = runner.invoke(
        app,
        [
            "graph",
            str(current),
            "--diff-from",
            str(previous),
            "--json",
        ],
    )
    assert machine.exit_code == EXIT_OK, machine.output
    payload = json.loads(machine.stdout)
    assert payload["status"] == "ok"
    assert payload["model"] == str(current)
    assert payload["diff_from"] == str(previous)
    diff = payload["diff"]
    assert diff["enabled"] is True
    assert diff["previous_title"] == "Previous cart"
    assert diff["current_title"] == "Current cart"
    assert diff["added_nodes"] == ["cost"]
    assert diff["removed_nodes"] == ["old_cost"]
    assert set(diff["changed_nodes"]) == {"price", "profit"}
    assert set(diff["unchanged_nodes"]) == {"demand", "revenue"}
    assert diff["added_edges"][0]["source"] == "cost"
    assert diff["added_edges"][0]["target"] == "profit"
    assert diff["removed_edges"][0]["source"] == "old_cost"
    assert diff["removed_edges"][0]["target"] == "profit"
    assert set(diff["node_changes"]["price"]) == {"value"}
    assert "expression" in diff["node_changes"]["profit"]
    assert diff["counts"]["added_nodes"] == 1
    assert diff["counts"]["removed_nodes"] == 1
    assert diff["counts"]["changed_nodes"] == 2
    assert diff["counts"]["unchanged_nodes"] == 2
    assert diff["counts"]["added_edges"] == 1
    assert diff["counts"]["removed_edges"] == 1
    nodes = {node["name"]: node for node in payload["graph"]["nodes"]}
    assert nodes["cost"]["diff_status"] == "added"
    assert nodes["old_cost"]["diff_status"] == "removed"
    assert nodes["price"]["diff_status"] == "changed"
    assert nodes["demand"]["diff_status"] == "unchanged"

    svg_path = tmp_path / "diff.svg"
    svg_result = runner.invoke(
        app,
        [
            "graph",
            str(current),
            "--diff-from",
            str(previous),
            "--format",
            "svg",
            "--output",
            str(svg_path),
        ],
    )
    assert svg_result.exit_code == EXIT_OK
    svg = svg_path.read_text(encoding="utf-8")
    ET.fromstring(svg)
    for expected in (
        "diff-added",
        "diff-removed",
        "diff-changed",
        "diff-unchanged",
        "Diff:",
        "Added nodes",
        "Removed nodes",
        "Changed nodes",
        "Unchanged (",
    ):
        assert expected in svg, expected

    mermaid_path = tmp_path / "diff.mmd"
    mermaid_result = runner.invoke(
        app,
        [
            "graph",
            str(current),
            "--diff-from",
            str(previous),
            "--format",
            "mermaid",
            "--output",
            str(mermaid_path),
        ],
    )
    assert mermaid_result.exit_code == EXIT_OK
    mermaid = mermaid_path.read_text(encoding="utf-8")
    assert "%% Diff: + added, - removed, ~ changed, = unchanged" in mermaid
    assert "%% Added nodes: cost" in mermaid
    assert "classDef diffAdded" in mermaid
    assert "classDef diffRemoved" in mermaid
    assert "diffChanged" in mermaid

    png_path = tmp_path / "diff.png"
    png_result = runner.invoke(
        app,
        [
            "graph",
            str(current),
            "--diff-from",
            str(previous),
            "--format",
            "png",
            "--output",
            str(png_path),
        ],
    )
    assert png_result.exit_code == EXIT_OK
    assert png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_cli_graph_diff_changed_edges_and_diff_error_cases(tmp_path):
    runner = _runner()
    previous = Model(metadata={"title": "Previous mapping"})
    previous.add_input("x", 1)
    previous.add_input("y", 2)
    previous.add_operation("total", "subtract", {"a": "x", "b": "y"})
    previous.add_output_formula("out", "total")
    previous_path = tmp_path / "previous.yaml"
    dump_model(previous, previous_path)

    current = Model(metadata={"title": "Current mapping"})
    current.add_input("x", 1)
    current.add_input("y", 2)
    current.add_operation("total", "subtract", {"a": "y", "b": "x"})
    current.add_output_formula("out", "total")
    current_path = tmp_path / "current.yaml"
    dump_model(current, current_path)

    result = runner.invoke(
        app,
        ["graph", str(current_path), "--diff-from", str(previous_path), "--json"],
    )
    assert result.exit_code == EXIT_OK, result.output
    payload = json.loads(result.stdout)
    diff = payload["diff"]
    assert diff["added_edges"] == []
    assert diff["removed_edges"] == []
    assert len(diff["changed_edges"]) == 2
    changed_keys = {edge["key"] for edge in diff["changed_edges"]}
    assert changed_keys == {"x->total", "y->total"}
    assert all(edge["diff_fields"] == ["label"] for edge in diff["changed_edges"])
    assert any(
        edge.get("previous_label") == "a" and edge.get("label") == "b"
        for edge in diff["changed_edges"]
    )
    human = runner.invoke(
        app,
        ["graph", str(current_path), "--diff-from", str(previous_path)],
    )
    assert human.exit_code == EXIT_OK
    assert "Changed edges (2):" in human.stdout
    assert "x -> total (b) [was: a] [changed: label]" in human.stdout

    missing_diff = runner.invoke(
        app,
        [
            "graph",
            str(current_path),
            "--diff-from",
            str(tmp_path / "missing.yaml"),
            "--json",
        ],
    )
    assert missing_diff.exit_code == EXIT_ERROR
    assert "Comparison model file not found" in json.loads(missing_diff.stdout)["error"]

    invalid_diff = _write_invalid_model(tmp_path / "invalid-previous.yaml")
    bad_diff = runner.invoke(
        app,
        [
            "graph",
            str(current_path),
            "--diff-from",
            str(invalid_diff),
            "--json",
        ],
    )
    assert bad_diff.exit_code == EXIT_ERROR
    bad_payload = json.loads(bad_diff.stdout)
    assert bad_payload["issues"]
    assert str(invalid_diff) in bad_payload["error"]


def test_cli_graph_escapes_user_content_and_service_artifacts(tmp_path):
    runner = _runner()
    model_path = _write_escaping_model(tmp_path / "special.yaml")
    svg_path = tmp_path / "special.svg"
    svg = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--format",
            "svg",
            "--output",
            str(svg_path),
        ],
    )
    assert svg.exit_code == EXIT_OK, svg.output
    svg_text = svg_path.read_text(encoding="utf-8")
    ET.fromstring(svg_text)
    assert "<script>" not in svg_text
    assert "<img" not in svg_text
    assert "&lt;script&gt;" in svg_text
    assert "&amp;" in svg_text

    mermaid_path = tmp_path / "special.mmd"
    mermaid = runner.invoke(
        app,
        [
            "graph",
            str(model_path),
            "--format",
            "mermaid",
            "--output",
            str(mermaid_path),
        ],
    )
    assert mermaid.exit_code == EXIT_OK
    mermaid_text = mermaid_path.read_text(encoding="utf-8")
    assert "<script>" not in mermaid_text
    assert "&lt;script&gt;" in mermaid_text

    json_result = runner.invoke(app, ["graph", str(model_path), "--json"])
    assert json_result.exit_code == EXIT_OK
    payload = json.loads(json_result.stdout)
    assert payload["title"] == 'A <script>& "Cart"'
    assert payload["graph"]["metadata"]["description"] == "Line <b> & > end"

    artifacts = render_model_graph_file(
        model_path,
        format="mermaid",
        output_path=tmp_path / "service.mmd",
    )
    assert isinstance(artifacts, GraphArtifacts)
    assert artifacts.written is True
    assert artifacts.to_dict()["node_count"] == 3
    assert (tmp_path / "service.mmd").is_file()
