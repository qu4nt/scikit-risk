import json
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from skrisk import (
    InvalidParameterError,
    Model,
    ModelDAG,
    ModelDAGEdge,
    ModelDAGNode,
    Normal,
    build_model_dag,
    diff_model_dags,
    render_model_dag,
)
from skrisk.services import (
    ApplicationService,
    ModelGraph,
    ModelGraphEdge,
    ModelGraphNode,
    build_model_graph,
    validate_model_object,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "dag"


def _golden_model() -> Model:
    model = Model(
        seed=7,
        nsim=100,
        metadata={
            "title": "Sample DAG",
            "description": "Small deterministic graph for golden snapshots.",
            "authors": ["Ada Example"],
            "units": {"profit": "USD"},
        },
    )
    model.add_input("price", 10, description="Unit price")
    model.add_distribution(
        "demand",
        Normal(mu=50, sigma=5),
        description="Daily demand",
    )
    model.add_input("cost", 20, description="Fixed cost")
    model.add_formula("revenue", "price * demand", description="Revenue")
    model.add_operation(
        "total",
        "subtract",
        {"a": "revenue", "b": "cost"},
        rowwise=True,
        description="Net contribution",
    )
    model.add_output_formula("profit", "total", description="Profit")
    return model


def _golden_dag() -> ModelDAG:
    model = _golden_model()
    return build_model_dag(model, validate_model_object(model))


def _special_char_model() -> Model:
    model = Model(
        metadata={
            "title": 'A <script>& "Model"',
            "description": "Line <b> & > end",
            "authors": ["Alice & Bob"],
            "units": {"x": "<USD> & EUR"},
        }
    )
    model.add_input("x", "<script>&\"'", description="<img src=x onerror=1>")
    model.add_distribution("d", Normal(), description="Normal & <dist>")
    model.add_output_formula("y", "d * 2", description="Out <script>")
    return model


def _png_dimensions(data: bytes) -> tuple[int, int]:
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[12:16] == b"IHDR"
    return struct.unpack(">II", data[16:24])


def test_build_model_dag_payload_metadata_nodes_edges_and_layout():
    model = _golden_model()
    report = validate_model_object(model)
    dag = build_model_dag(model, report)

    assert dag.title == "Sample DAG"
    assert dag.subtitle == ""
    assert dag.description == "Small deterministic graph for golden snapshots."
    assert dag.metadata["authors"] == ["Ada Example"]
    assert dag.units == {"profit": "USD"}
    assert dag.error_count == 0
    assert dag.warning_count == 0
    assert dag.has_cycle is False
    assert dag.validation["valid"] is True
    assert dag.validation["errors"] == []
    assert dag.layout["algorithm"] == "layered-lr-v1"
    assert dag.layout["direction"] == "LR"
    assert dag.layout["layer_count"] >= 4
    assert dag.width >= 600 and dag.height >= 300
    assert {item["key"] for item in dag.legend} >= {
        "input",
        "distribution",
        "formula",
        "operation",
        "output",
        "rowwise",
        "output",
        "error",
        "warning",
        "invalid",
    }

    nodes = {node.name: node for node in dag.nodes}
    assert [node.name for node in dag.nodes] == [
        "price",
        "demand",
        "cost",
        "revenue",
        "total",
        "profit",
    ]
    assert nodes["price"].node_type == "input"
    assert nodes["price"].value == 10
    assert nodes["price"].summary == "10"
    assert nodes["price"].x < nodes["revenue"].x

    demand = nodes["demand"]
    assert demand.node_type == "distribution"
    assert demand.distribution_type == "normal"
    assert demand.parameters == {"mu": 50.0, "sigma": 5.0}
    assert demand.truncation == {}
    assert demand.summary == "normal(mu=50, sigma=5)"

    revenue = nodes["revenue"]
    assert revenue.node_type == "formula"
    assert revenue.expression == "price * demand"
    assert revenue.summary == "price * demand"
    assert revenue.dependencies == ("price", "demand")

    total = nodes["total"]
    assert total.node_type == "operation"
    assert total.operation == "subtract"
    assert total.rowwise is True
    assert total.inputs == {"a": "revenue", "b": "cost"}
    assert total.summary == "subtract(a=revenue, b=cost)"
    assert total.layer > revenue.layer
    assert total.layer > nodes["cost"].layer

    profit = nodes["profit"]
    assert profit.node_type == "output"
    assert profit.is_output is True
    assert profit.unit == "USD"
    assert profit.summary == "total"

    edges = {(edge.source, edge.target): edge for edge in dag.edges}
    assert set(edges) == {
        ("price", "revenue"),
        ("demand", "revenue"),
        ("revenue", "total"),
        ("cost", "total"),
        ("total", "profit"),
    }
    assert edges[("revenue", "total")].label == "a"
    assert edges[("cost", "total")].label == "b"
    assert edges[("price", "revenue")].label == ""
    for edge in dag.edges:
        assert edge.path.startswith("M ")
        assert " C " in edge.path
        assert edge.invalid is False and edge.cycle is False
        source = nodes[edge.source]
        target = nodes[edge.target]
        assert source.x < target.x

    # Every node box is unique and non-overlapping; coordinates are stable.
    boxes = [(node.x, node.y, node.width, node.height) for node in dag.nodes]
    assert len(set(boxes)) == len(boxes)
    for index, (x1, y1, w1, h1) in enumerate(boxes):
        for x2, y2, w2, h2 in boxes[index + 1 :]:
            assert x1 + w1 <= x2 or x2 + w2 <= x1 or y1 + h1 <= y2 or y2 + h2 <= y1

    payload = dag.to_dict()
    text = json.dumps(payload, allow_nan=False, sort_keys=True)
    assert '"node_type": "distribution"' in text
    assert "NaN" not in text
    restored = ModelDAG.from_dict(payload)
    assert restored.to_dict() == payload
    assert isinstance(restored.nodes[0], ModelDAGNode)
    assert isinstance(restored.edges[0], ModelDAGEdge)
    assert build_model_dag(model, report).to_dict() == payload


def test_dag_validation_cycle_missing_warning_ragged_and_disconnected():
    model = Model(
        metadata={"title": "Broken & ragged"},
        seed=1,
        nsim=10,
    )
    model.add_input("x", 1.0)
    model.add_distribution("d", Normal(mu=0.0, sigma=1.0))
    model.add_operation("total", "add", {"a": "x", "b": "d"}, rowwise=True)
    model.add_output_formula("y", "total + ghost")
    model.add_formula("loop", "loop + 1")
    model.add_input("unused", 3.0)
    model.add_input("disconnected", 4.0)
    report = validate_model_object(model)
    dag = build_model_dag(model, report)

    assert dag.error_count == len(report.errors) >= 2
    assert dag.warning_count == len(report.warnings) >= 1
    assert dag.has_cycle is True
    assert dag.validation["valid"] is False
    assert any(issue["code"] == "cycle" for issue in dag.validation["errors"])

    nodes = {node.name: node for node in dag.nodes}
    assert nodes["ghost"].node_type == "missing"
    assert nodes["ghost"].is_missing is True
    assert nodes["ghost"].has_error is True
    assert "unknown_dependency" in nodes["ghost"].issue_codes
    assert nodes["loop"].has_error is True
    assert "cycle" in nodes["loop"].issue_codes
    assert nodes["unused"].has_warning is True
    assert len({node.layer for node in dag.nodes}) >= 3
    assert nodes["x"].x < nodes["total"].x < nodes["y"].x
    assert nodes["loop"].x == nodes["x"].x  # cycle node stays in layer 0
    assert nodes["disconnected"].layer == 0

    edges = {(edge.source, edge.target): edge for edge in dag.edges}
    assert edges[("ghost", "y")].invalid is True
    assert edges[("loop", "loop")].cycle is True
    assert any(edge.invalid for edge in dag.edges)
    assert any(edge.cycle for edge in dag.edges)

    for format_name in ("unicode", "ascii", "mermaid", "svg", "png"):
        rendered = render_model_dag(dag, format=format_name)
        if format_name == "png":
            assert rendered[:8] == b"\x89PNG\r\n\x1a\n"
        else:
            assert isinstance(rendered, str) and rendered
        if format_name == "svg":
            ET.fromstring(rendered)
            assert "Unknown" in rendered or "unknown" in rendered
        if format_name in {"unicode", "ascii", "mermaid"}:
            assert "error" in rendered
            assert "rowwise" in rendered
        if format_name in {"unicode", "svg"}:
            assert "warning" in rendered.lower()

    svg = render_model_dag(dag, "svg")
    assert "Validation details" in svg
    assert "cycle" in svg
    assert "unknown_variable" in svg or "unknown_dependency" in svg


def test_dag_large_deep_layout_and_renderers_remain_deterministic():
    model = Model(seed=1, nsim=10, metadata={"title": "Deep model"})
    model.add_input("x0", 1.0)
    for index in range(1, 180):
        model.add_formula(f"x{index}", f"x{index - 1} + 1")
    for index in range(15):
        model.add_input(f"extra_{index}", index)
    model.add_output_formula("result", "x179 + extra_0")
    report = model.validate()
    dag = build_model_dag(model, report)

    assert len(dag.nodes) == 180 + 15 + 1
    assert max(node.layer for node in dag.nodes) == 180
    assert dag.error_count == 0
    positions = {(node.x, node.y) for node in dag.nodes}
    assert len(positions) == len(dag.nodes)
    for index in range(1, 180):
        assert dag.node_map[f"x{index}"].x > dag.node_map[f"x{index - 1}"].x

    first = dag.to_dict()
    second = build_model_dag(model, report).to_dict()
    assert first == second

    text = render_model_dag(dag, "unicode", compact=True)
    assert "Deep model" in text
    mermaid = render_model_dag(dag, "mermaid", compact=True)
    assert mermaid.startswith("%% Model DAG: Deep model")
    svg = render_model_dag(dag, "svg", compact=True)
    ET.fromstring(svg)
    assert "x179" in svg
    png = render_model_dag(dag, "png", compact=True)
    width, height = _png_dimensions(png)
    assert width > 0 and height > 0
    assert max(width, height) <= 16000


def test_dag_terminal_renderers_options_and_golden_snapshot():
    dag = _golden_dag()
    text = render_model_dag(dag, "unicode")
    assert text == (FIXTURES / "sample.txt").read_text(encoding="utf-8")
    assert text == render_model_dag(dag, "text")
    assert text == render_model_dag(dag, "terminal")
    assert "Sample DAG" in text
    assert "Description: Small deterministic graph" in text
    assert "Authors: Ada Example" in text
    assert "Units: profit: USD" in text
    assert "Layers (left → right)" in text
    assert "normal(mu=50, sigma=5)" in text
    assert "subtract(a=revenue, b=cost)" in text
    assert "rowwise" in text and "output" in text
    assert "revenue ──(a)──▶ total" in text
    assert "cost ──(b)──▶ total" in text

    ascii_text = render_model_dag(dag, "ascii")
    assert ascii_text.isascii()
    assert "Layers (left -> right)" in ascii_text
    assert "revenue --(a)--> total" in ascii_text
    assert "──▶" not in ascii_text
    assert "→" not in ascii_text

    compact = render_model_dag(dag, "unicode", compact=True)
    assert len(compact) < len(text)
    assert "Layer 0:" in compact

    no_params = render_model_dag(dag, "unicode", show_params=False)
    assert "normal(mu=50, sigma=5)" not in no_params
    assert "Daily demand" in no_params

    no_validation = render_model_dag(dag, "unicode", include_validation=False)
    assert "Validation" not in no_validation
    assert "0 errors" not in no_validation

    retitled = render_model_dag(dag, "unicode", title="Renamed")
    assert retitled.startswith("Model DAG: Renamed\n")


def test_dag_mermaid_renderer_golden_shapes_classes_labels_and_escaping():
    dag = _golden_dag()
    mermaid = render_model_dag(dag, "mermaid")
    assert mermaid == (FIXTURES / "sample.mmd").read_text(encoding="utf-8")
    assert mermaid == render_model_dag(dag, "mmd")
    assert "flowchart LR" in mermaid
    assert "%% Model DAG: Sample DAG" in mermaid
    assert 'n0[/"price<br/>Input<br/>10<br/>Unit price"/]' in mermaid
    assert (
        'n1{{"demand<br/>Distribution<br/>normal(mu=50, sigma=5)<br/>Daily demand"}}'
        in mermaid
    )
    assert 'n3[/"revenue<br/>Formula<br/>price * demand<br/>Revenue"\\]' in mermaid
    assert (
        'n4[["total<br/>Operation · rowwise<br/>subtract(a=revenue, b=cost)'
        '<br/>Net contribution"]]'
    ) in mermaid
    assert 'n5(["profit<br/>Output · output · USD<br/>total<br/>Profit"])' in mermaid
    assert "n3 -->|a| n4" in mermaid
    assert "n2 -->|b| n4" in mermaid
    assert "classDef input fill:" in mermaid
    assert "classDef distribution fill:" in mermaid
    assert "classDef formula fill:" in mermaid
    assert "classDef operation fill:" in mermaid
    assert "classDef output fill:" in mermaid
    assert "classDef hasError" in mermaid

    compact = render_model_dag(dag, "mermaid", compact=True)
    assert "Small deterministic" not in compact
    no_params = render_model_dag(dag, "mermaid", show_params=False)
    assert "normal(mu=50, sigma=5)" not in no_params
    no_validation = render_model_dag(dag, "mermaid", include_validation=False)
    assert "Errors: 0" not in no_validation
    dark = render_model_dag(dag, "mermaid", theme="dark")
    assert "#172554" in dark
    assert dark != mermaid

    special = build_model_dag(_special_char_model())
    rendered = render_model_dag(special, "mermaid")
    assert "<script>" not in rendered
    assert "<img" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "&quot;Model&quot;" in rendered
    assert "&amp;" in rendered


def test_dag_svg_renderer_golden_accessibility_themes_and_escaping():
    dag = _golden_dag()
    svg = render_model_dag(dag, "svg")
    assert svg == (FIXTURES / "sample.svg").read_text(encoding="utf-8")
    assert svg == render_model_dag(dag, "svg")
    root = ET.fromstring(svg)
    assert root.tag == "{http://www.w3.org/2000/svg}svg"
    assert root.attrib["role"] == "img"
    assert "skrisk-dag-title" in root.attrib["aria-labelledby"]
    assert root.attrib["viewBox"].startswith("0 0 ")
    title = root.find("{http://www.w3.org/2000/svg}title")
    desc = root.find("{http://www.w3.org/2000/svg}desc")
    assert title is not None and "Sample DAG" in (title.text or "")
    assert desc is not None and "6 nodes" in (desc.text or "")
    assert "@media print" in svg
    assert "node-distribution" in svg and "<polygon" in svg
    assert "node-output" in svg
    assert "subtract(a=revenue, b=cost)" in svg
    assert "Validation details" not in svg  # no issues to list
    assert "→" not in svg

    dark = render_model_dag(dag, "svg", theme="dark")
    brand = render_model_dag(dag, "svg", theme="brand")
    assert dark != svg and brand != svg
    assert "#0f172a" in dark
    assert "#fffaf5" in brand

    compact = render_model_dag(dag, "svg", compact=True)
    assert len(compact) < len(svg)
    no_params = render_model_dag(dag, "svg", show_params=False)
    assert "normal(mu=50, sigma=5)" not in no_params
    assert "Daily demand" in no_params

    special_model = _special_char_model()
    special_dag = build_model_dag(special_model)
    special_svg = render_model_dag(special_dag, "svg")
    ET.fromstring(special_svg)
    assert "<script>" not in special_svg
    assert "<img" not in special_svg
    assert "&lt;script&gt;" in special_svg
    assert "&lt;b&gt;" in special_svg
    assert "&amp;" in special_svg
    assert "Model" in special_svg
    assert "&lt;USD&gt; &amp; EUR" in special_svg

    invalid_svg = render_model_dag(
        build_model_dag(
            _broken_validation_model(),
            validate_model_object(_broken_validation_model()),
        ),
        "svg",
    )
    assert "Validation details" in invalid_svg
    assert "unknown" in invalid_svg
    ET.fromstring(invalid_svg)
    no_validation = render_model_dag(
        build_model_dag(
            _broken_validation_model(),
            validate_model_object(_broken_validation_model()),
        ),
        "svg",
        include_validation=False,
    )
    assert "Validation details" not in no_validation
    assert "unknown_variable" not in no_validation


def _broken_validation_model() -> Model:
    model = Model(metadata={"title": "Broken"})
    model.add_input("x", 1.0)
    model.add_output_formula("y", "x + missing_value")
    return model


def test_dag_png_renderer_signature_dimensions_themes_and_determinism():
    dag = _golden_dag()
    png = render_model_dag(dag, "png")
    assert isinstance(png, bytes)
    width, height = _png_dimensions(png)
    assert width > 600 and height > 300
    assert render_model_dag(dag, "png") == png

    compact = render_model_dag(dag, "png", compact=True)
    compact_width, compact_height = _png_dimensions(compact)
    assert compact_width > 0 and compact_height > 0
    assert compact != png

    dark = render_model_dag(dag, "png", theme="dark")
    brand = render_model_dag(dag, "png", theme="brand")
    assert _png_dimensions(dark)[0] == width
    assert dark != png and brand != png

    no_params = render_model_dag(dag, "png", show_params=False)
    assert _png_dimensions(no_params)[0] == width
    assert no_params != png

    broken = _broken_validation_model()
    broken_dag = build_model_dag(broken, validate_model_object(broken))
    assert _png_dimensions(render_model_dag(broken_dag, "png"))[0] > 600


def test_dag_api_validation_aliases_and_service_integration(tmp_path):
    assert ModelGraph is ModelDAG
    assert ModelGraphNode is ModelDAGNode
    assert ModelGraphEdge is ModelDAGEdge
    model = _golden_model()
    dag = build_model_dag(model)
    legacy = build_model_graph(model)
    assert isinstance(legacy, ModelDAG)
    assert legacy.to_dict() == dag.to_dict()
    service = ApplicationService(tmp_path)
    service_dag = service.model_dag(model)
    assert service_dag.to_dict() == dag.to_dict()
    assert service.model_graph(model).to_dict() == dag.to_dict()

    rendered = render_model_dag(model, "unicode")
    assert rendered == render_model_dag(dag, "unicode")

    with pytest.raises(InvalidParameterError, match="Model instance"):
        build_model_dag(object())
    with pytest.raises(InvalidParameterError, match="ModelDAG, skrisk Model"):
        render_model_dag(object())
    assert render_model_dag(dag.to_dict(), "unicode") == rendered
    with pytest.raises(InvalidParameterError, match="Unsupported DAG format"):
        render_model_dag(dag, "dot")
    with pytest.raises(InvalidParameterError, match="Unsupported DAG theme"):
        render_model_dag(dag, "svg", theme="neon")
    with pytest.raises(InvalidParameterError, match="mapping"):
        ModelDAG.from_dict([])
    with pytest.raises(InvalidParameterError, match="nodes"):
        ModelDAG.from_dict({"nodes": "bad", "edges": []})
    with pytest.raises(InvalidParameterError, match="edge payload"):
        ModelDAGEdge.from_dict([])
    with pytest.raises(InvalidParameterError, match="node payload"):
        ModelDAGNode.from_dict([])


def test_dag_merges_edge_labels_for_repeated_source_mappings():
    model = Model()
    model.add_input("x", 2.0)
    model.add_operation(
        "same_source",
        "add",
        {"first": "x", "second": "x"},
    )
    model.add_output_formula("y", "same_source")
    dag = build_model_dag(model)
    edge = next(
        edge
        for edge in dag.edges
        if edge.source == "x" and edge.target == "same_source"
    )
    assert edge.label == "first, second"
    text = render_model_dag(dag, "unicode")
    assert "(first, second)" in text
    mermaid = render_model_dag(dag, "mermaid")
    assert "-->|first, second|" in mermaid


def test_diff_model_dags_statuses_fields_ghost_elements_and_renderers():
    previous = Model(metadata={"title": "Previous"})
    previous.add_input("price", 10)
    previous.add_input("old_cost", 5)
    previous.add_distribution("demand", Normal(mu=50, sigma=5))
    previous.add_formula("revenue", "price * demand")
    previous.add_output_formula("profit", "revenue - old_cost")

    current = Model(metadata={"title": "Current"})
    current.add_input("price", 12)
    current.add_input("cost", 5)
    current.add_distribution("demand", Normal(mu=50, sigma=5))
    current.add_formula("revenue", "price * demand")
    current.add_output_formula("profit", "revenue - cost")

    previous_dag = build_model_dag(previous)
    current_dag = build_model_dag(current)
    diff = diff_model_dags(previous_dag, current_dag)
    assert diff.title == "Current"
    assert diff.diff is not None
    payload = diff.diff
    assert payload["enabled"] is True
    assert payload["previous_title"] == "Previous"
    assert payload["current_title"] == "Current"
    assert payload["added_nodes"] == ["cost"]
    assert payload["removed_nodes"] == ["old_cost"]
    assert set(payload["changed_nodes"]) == {"price", "profit"}
    assert set(payload["unchanged_nodes"]) == {"demand", "revenue"}
    assert "expression" in payload["node_changes"]["profit"]
    assert "value" in payload["node_changes"]["price"]
    assert payload["added_edges"] == [
        {
            "key": "cost->profit",
            "source": "cost",
            "target": "profit",
            "label": "",
            "invalid": False,
            "cycle": False,
            "diff_fields": [],
        }
    ]
    assert payload["removed_edges"][0]["source"] == "old_cost"
    assert payload["removed_edges"][0]["target"] == "profit"
    assert payload["counts"]["added_nodes"] == 1
    assert payload["counts"]["removed_nodes"] == 1
    assert payload["counts"]["changed_nodes"] == 2
    assert payload["counts"]["unchanged_nodes"] == 2
    assert payload["counts"]["added_edges"] == 1
    assert payload["counts"]["removed_edges"] == 1

    nodes = diff.node_map
    assert nodes["cost"].diff_status == "added"
    assert nodes["old_cost"].diff_status == "removed"
    assert nodes["price"].diff_status == "changed"
    assert nodes["demand"].diff_status == "unchanged"
    assert nodes["profit"].diff_fields == (
        "expression",
        "inputs",
        "dependencies",
    )
    edges = {(edge.source, edge.target): edge for edge in diff.edges}
    assert edges[("cost", "profit")].diff_status == "added"
    assert edges[("old_cost", "profit")].diff_status == "removed"
    assert edges[("price", "revenue")].diff_status == "unchanged"

    restored = ModelDAG.from_dict(diff.to_dict())
    assert restored.to_dict() == diff.to_dict()
    assert diff_model_dags(previous_dag, current_dag).to_dict() == diff.to_dict()

    text = render_model_dag(diff, "unicode")
    assert "Diff legend: + added" in text
    assert "Added nodes (1): cost" in text
    assert "Removed nodes (1): old_cost" in text
    assert (
        "Changed nodes (2): price (value), profit (expression, inputs, dependencies)"
        in text
    )
    assert "Unchanged nodes (2): demand, revenue" in text
    assert "[+]" in text and "[-]" in text and "[~]" in text and "[=]" in text
    assert "[+] cost ──▶ profit" in text
    assert "[-] old_cost ──▶ profit" in text

    mermaid = render_model_dag(diff, "mermaid")
    assert "%% Diff: + added, - removed, ~ changed, = unchanged" in mermaid
    assert "%% Added nodes: cost" in mermaid
    assert "%% Removed nodes: old_cost" in mermaid
    assert "classDef diffAdded" in mermaid
    assert "classDef diffRemoved" in mermaid
    assert "classDef diffChanged" in mermaid
    assert "classDef diffUnchanged" in mermaid
    assert "diffAdded" in mermaid and "diffRemoved" in mermaid

    svg = render_model_dag(diff, "svg")
    ET.fromstring(svg)
    for expected in (
        "diff-added",
        "diff-removed",
        "diff-changed",
        "diff-unchanged",
        "Added nodes:",
        "Removed nodes:",
        "Changed nodes:",
        "skrisk-dag-arrow-diff-added",
        "skrisk-dag-arrow-diff-removed",
    ):
        assert expected in svg, expected

    png = render_model_dag(diff, "png", compact=True)
    assert _png_dimensions(png)[0] > 0

    unchanged = diff_model_dags(current_dag, current_dag)
    assert unchanged.diff["added_nodes"] == []
    assert unchanged.diff["removed_nodes"] == []
    assert unchanged.diff["changed_nodes"] == []
    assert set(unchanged.diff["unchanged_nodes"]) == {
        "price",
        "cost",
        "demand",
        "revenue",
        "profit",
    }
    assert "No node or edge changes" in render_model_dag(
        unchanged, "mermaid", compact=True
    ) or "No node or edge changes" in render_model_dag(
        diff_model_dags(current_dag, current_dag), "svg"
    )


def test_diff_model_dags_changed_edge_labels_are_recorded():
    previous = Model(metadata={"title": "Previous"})
    previous.add_input("x", 1)
    previous.add_input("y", 2)
    previous.add_operation("total", "subtract", {"a": "x", "b": "y"})
    previous.add_output_formula("out", "total")

    current = Model(metadata={"title": "Current"})
    current.add_input("x", 1)
    current.add_input("y", 2)
    current.add_operation("total", "subtract", {"a": "y", "b": "x"})
    current.add_output_formula("out", "total")

    diff = diff_model_dags(build_model_dag(previous), build_model_dag(current))
    assert diff.diff["added_edges"] == []
    assert diff.diff["removed_edges"] == []
    assert len(diff.diff["changed_edges"]) == 2
    by_key = {item["key"]: item for item in diff.diff["changed_edges"]}
    assert by_key["x->total"]["diff_fields"] == ["label"]
    assert by_key["x->total"]["label"] == "b"
    assert by_key["x->total"]["previous_label"] == "a"
    assert by_key["y->total"]["label"] == "a"
    assert by_key["y->total"]["previous_label"] == "b"
    text = render_model_dag(diff, "unicode")
    assert "Changed edges (2):" in text
    assert "x -> total (b) [was: a] [changed: label]" in text
    assert "x -> total (b)" in text
