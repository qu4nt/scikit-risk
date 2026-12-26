import os
from pathlib import Path

import pytest
from skrisk import build_model_dag, render_model_dag
from skrisk.schema import load_model
from skrisk.services import validate_model_object

pytest.importorskip("nicegui")

from nicegui.testing import User  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")


def _workspace() -> Path:
    return Path(os.environ["SKRISK_UI_WORKSPACE"])


def _element(user: User, marker: str):
    with user:
        elements = user.find(marker).elements
        assert elements, f"marker {marker!r} not found"
        return next(iter(elements))


def _value(user: User, marker: str):
    return _element(user, marker).value


def _set_value(user: User, marker: str, value) -> None:
    with user:
        _element(user, marker).value = value


def _graph(user: User) -> dict:
    return _element(user, "dag-graph").props["graph"]


def _add_node(
    user: User,
    *,
    name: str,
    node_type: str,
    description: str = "",
    value: str | None = None,
    distribution_type: str | None = None,
    parameters: dict[str, str] | None = None,
    truncation: dict[str, str] | None = None,
    expression: str | None = None,
    operation: str | None = None,
    operation_inputs: dict[str, str] | None = None,
    operation_sequence: str | None = None,
    rowwise: bool | None = None,
) -> None:
    user.find("add-node").click()
    user.find("node-name").clear().type(name)
    _set_value(user, "node-type", node_type)
    if description:
        user.find("node-description").clear().type(description)
    if node_type == "input":
        if value is not None:
            user.find("node-value").clear().type(value)
    elif node_type == "distribution":
        assert distribution_type is not None
        _set_value(user, "node-distribution-type", distribution_type)
        for parameter, parameter_value in (parameters or {}).items():
            user.find(f"node-param-{parameter}").clear().type(parameter_value)
        for bound, bound_value in (truncation or {}).items():
            user.find(f"node-truncation-{bound}").clear().type(bound_value)
    elif node_type == "formula":
        assert expression is not None
        user.find("node-expression").clear().type(expression)
    elif node_type == "operation":
        assert operation is not None
        _set_value(user, "node-operation", operation)
        for parameter, source in (operation_inputs or {}).items():
            _set_value(user, f"node-op-input-{parameter}", source)
        if operation_sequence is not None:
            user.find("node-operation-inputs").clear().type(operation_sequence)
    elif node_type == "output":
        if operation is not None:
            _set_value(user, "node-output-mode", "operation")
            _set_value(user, "node-operation", operation)
            for parameter, source in (operation_inputs or {}).items():
                _set_value(user, f"node-op-input-{parameter}", source)
        else:
            assert expression is not None
            user.find("node-expression").clear().type(expression)
    if rowwise:
        user.find("node-rowwise").click()
    user.find("save-node").click()


def test_dag_canvas_js_asset_is_packaged_with_keyboard_and_aria_support():
    import skrisk.ui as ui_package

    js_path = Path(ui_package.__file__).parent / "dag_canvas.js"
    assert js_path.is_file()
    js = js_path.read_text(encoding="utf-8")
    for expected in (
        "selectNode",
        'tabindex="0"',
        'role="button"',
        '@keydown.enter.prevent="select(node)"',
        '@keydown.space.prevent="select(node)"',
        ':aria-label="nodeAria(node)"',
        "skrisk-dag-svg",
    ):
        assert expected in js, expected
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    assert '"ui/*.js"' in pyproject.read_text(encoding="utf-8")


async def test_editor_renders_node_forms_dag_preview_and_selects_graph_node(user: User):
    await user.open("/model")
    for expected in (
        "Model structure editor",
        "DAG preview",
        "Node editor",
        "Undo",
        "Redo",
        "Add node",
        "Delete node",
        "Nodes",
        "Node name",
        "Node type",
        "Description",
        "Save node",
    ):
        await user.should_see(expected)

    user.find("open-model").click()
    await user.should_see("Opened miller.yaml")
    await user.should_see("node-select-profit")
    await user.should_see("node-select-competing_bids")
    await user.should_see("Miller Contract Bidding Model")

    graph = _graph(user)
    assert len(graph["nodes"]) == 9
    assert len(graph["edges"]) == 9
    assert graph["has_cycle"] is False
    assert graph["error_count"] == 0
    node_types = {node["name"]: node["node_type"] for node in graph["nodes"]}
    assert node_types["base_bid"] == "input"
    assert node_types["num_competitors"] == "distribution"
    assert node_types["competing_bids"] == "operation"
    assert node_types["profit"] == "output"
    await user.should_see("9 nodes · 9 edges")
    await user.should_see("competing_bids → win_contract")
    await user.should_see("win_contract → profit")

    # Simulate the Vue component's selectNode event from the custom DAG canvas.
    graph_element = _element(user, "dag-graph")
    user.find("dag-graph").trigger("selectNode", {"name": "profit"})
    await user.should_see("Editing node: profit")
    assert _value(user, "node-name") == "profit"
    assert _value(user, "node-type") == "output"
    assert (
        _value(user, "node-expression")
        == "win_contract * (my_bid - project_cost) - bid_cost"
    )
    assert graph_element.props["selectedNode"] == "profit"

    # Selecting the distribution node populates typed distribution parameters.
    user.find("node-select-project_cost").click()
    await user.should_see("Editing node: project_cost")
    assert _value(user, "node-distribution-type") == "triangular"
    assert _value(user, "node-param-left") == "9000"
    assert _value(user, "node-param-mode") == "10000"
    assert _value(user, "node-param-right") == "15000"

    # Selecting the operation node populates registered operation mapping fields.
    user.find("node-select-competing_bids").click()
    await user.should_see("Editing node: competing_bids")
    assert _value(user, "node-operation") == "competing_bids"
    assert _value(user, "node-op-input-param_competitors") == "param_competitors"
    assert _value(user, "node-op-input-num_competitors") == "num_competitors"
    assert _value(user, "node-op-input-base_bid") == "base_bid"
    assert _value(user, "node-rowwise") is True


async def test_add_rename_delete_undo_redo_and_keyboard_shortcuts_via_forms(user: User):
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")

    _add_node(
        user,
        name="extra_factor",
        node_type="input",
        description="Extra multiplier",
        value="2.5",
    )
    await user.should_see("Added node 'extra_factor'")
    await user.should_see("node-select-extra_factor")
    graph = _graph(user)
    assert graph["nodes"][-1]["name"] == "extra_factor"
    assert graph["nodes"][-1]["node_type"] == "input"
    assert _value(user, "node-name") == "extra_factor"
    assert _value(user, "node-value") == "2.5"

    user.find("node-select-extra_factor").click()
    user.find("node-name").clear().type("scaled_factor")
    user.find("save-node").click()
    await user.should_see("Renamed node 'extra_factor' to 'scaled_factor'")
    await user.should_see("node-select-scaled_factor")
    await user.should_not_see("node-select-extra_factor")
    assert any(node["name"] == "scaled_factor" for node in _graph(user)["nodes"])

    user.find("undo-edit").click()
    await user.should_see("Undid: Rename node 'extra_factor' to 'scaled_factor'")
    await user.should_see("node-select-extra_factor")
    user.find("node-select-extra_factor").click()
    assert _value(user, "node-name") == "extra_factor"

    user.find("redo-edit").click()
    await user.should_see("Redid: Rename node 'extra_factor' to 'scaled_factor'")
    await user.should_see("node-select-scaled_factor")

    # Keyboard shortcut: Ctrl+Z triggers undo via ui.keyboard.
    user.find("editor-keyboard").trigger(
        "key",
        {
            "action": "keydown",
            "key": "z",
            "code": "KeyZ",
            "location": 0,
            "altKey": False,
            "ctrlKey": True,
            "metaKey": False,
            "shiftKey": False,
            "repeat": False,
        },
    )
    await user.should_see("node-select-extra_factor")

    user.find("node-select-extra_factor").click()
    user.find("delete-node").click()
    await user.should_see("Deleted node 'extra_factor'")
    await user.should_not_see("node-select-extra_factor")
    assert all(node["name"] != "extra_factor" for node in _graph(user)["nodes"])

    user.find("undo-edit").click()
    await user.should_see("node-select-extra_factor")
    assert any(node["name"] == "extra_factor" for node in _graph(user)["nodes"])


async def test_structural_edit_marks_dirty_and_guards_navigation(user: User):
    await user.open("/model")
    user.find("open-model").click()
    await user.should_see("Opened miller.yaml")
    await user.should_see("Saved")

    user.find("node-select-profit").click()
    user.find("node-description").clear().type("Changed profit description")
    user.find("save-node").click()
    await user.should_see("Updated node 'profit'")
    await user.should_see("Unsaved changes")

    user.find("nav-run").click()
    await user.should_see("Unsaved changes")
    user.find("confirm-cancel").click()
    await user.should_see("Model structure editor")

    user.find("nav-run").click()
    user.find("confirm-discard").click()
    await user.should_see("Run simulation")


async def test_formula_validation_cycle_errors_and_live_graph_updates(user: User):
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")
    user.find("node-select-revenue").click()
    await user.should_see("Editing node: revenue")

    # Unknown variable appears in the inline formula preview before saving.
    user.find("node-expression").clear().type("unit_price * demand + missing_factor")
    await user.should_see("Formula error [unknown_variable]")
    user.find("save-node").click()
    await user.should_see("Updated node 'revenue'")
    await user.should_see("Invalid model")
    await user.should_see("unknown_variable")

    graph = _graph(user)
    revenue_node = next(node for node in graph["nodes"] if node["name"] == "revenue")
    assert revenue_node["has_error"] is True
    assert graph["error_count"] >= 1
    assert any(edge["invalid"] for edge in graph["edges"])

    # Syntax and unsafe expressions are rejected by the safe formula preview.
    user.find("node-expression").clear().type("unit_price *")
    await user.should_see("Formula error [expression_syntax_error]")
    user.find("node-expression").clear().type("__import__('os').system('id')")
    await user.should_see("Formula error [unsafe_expression]")

    # Fix the formula and confirm validation recovers; variable picker inserts names.
    user.find("node-expression").clear()
    user.find("insert-variable-unit_price").click()
    assert _value(user, "node-expression") == "unit_price"
    user.find("node-expression").type(" * demand")
    await user.should_see("Formula valid")
    user.find("save-node").click()
    await user.should_see("Updated node 'revenue'")
    await user.should_see("Valid model")
    assert _graph(user)["error_count"] == 0

    # A self-referencing formula node introduces a cycle shown in preview,
    # validation panel and graph payload.
    _add_node(user, name="loop", node_type="formula", expression="loop + 1")
    await user.should_see("Added node 'loop'")
    await user.should_see("Formula error [cycle]")
    await user.should_see("Invalid model")
    await user.should_see("cycle")
    graph = _graph(user)
    assert graph["has_cycle"] is True
    loop_node = next(node for node in graph["nodes"] if node["name"] == "loop")
    assert loop_node["has_error"] is True
    assert any(edge["cycle"] for edge in graph["edges"])
    await user.should_see("cycle detected")

    # Fix by selecting the loop node and changing it into an input node.
    user.find("node-select-loop").click()
    _set_value(user, "node-type", "input")
    user.find("node-value").clear().type("1")
    user.find("save-node").click()
    await user.should_see("Updated node 'loop'")
    await user.should_see("Valid model")
    graph = _graph(user)
    assert graph["has_cycle"] is False
    assert graph["nodes"][-1]["node_type"] == "input"


async def test_build_miller_model_structure_entirely_through_forms(user: User):
    workspace = _workspace()
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")

    for existing in ("unit_price", "demand", "revenue"):
        user.find(f"node-select-{existing}").click()
        user.find("delete-node").click()
        await user.should_see(f"Deleted node '{existing}'")

    _add_node(
        user,
        name="base_bid",
        node_type="input",
        description="Reference project bid",
        value="10000",
    )
    _add_node(
        user,
        name="param_competitors",
        node_type="input",
        description="Triangular multipliers for competitor bids",
        value='{"left": 0.9, "mode": 1.3, "right": 1.8}',
    )
    _add_node(
        user,
        name="my_bid",
        node_type="input",
        description="Miller's bid",
        value="10500",
    )
    _add_node(
        user,
        name="num_competitors",
        node_type="distribution",
        description="Number of competing bids",
        distribution_type="binomial",
        parameters={"n": "4", "p": "0.5"},
    )
    _add_node(
        user,
        name="project_cost",
        node_type="distribution",
        description="Cost to complete the project",
        distribution_type="triangular",
        parameters={"left": "9000", "mode": "10000", "right": "15000"},
    )
    _add_node(
        user,
        name="bid_cost",
        node_type="distribution",
        description="Cost to prepare the bid",
        distribution_type="triangular",
        parameters={"left": "300", "mode": "350", "right": "500"},
    )
    _add_node(
        user,
        name="competing_bids",
        node_type="operation",
        description="Competing bids (ragged per simulation)",
        operation="competing_bids",
        operation_inputs={
            "param_competitors": "param_competitors",
            "num_competitors": "num_competitors",
            "base_bid": "base_bid",
        },
        rowwise=True,
    )
    _add_node(
        user,
        name="win_contract",
        node_type="operation",
        description="Whether Miller wins the contract",
        operation="beats_competing_bids",
        operation_inputs={
            "competing_bids": "competing_bids",
            "my_bid": "my_bid",
        },
        rowwise=True,
    )
    _add_node(
        user,
        name="profit",
        node_type="output",
        description="Profit for Miller's bid",
        expression="win_contract * (my_bid - project_cost) - bid_cost",
    )
    await user.should_see("Added node 'profit'")
    await user.should_see("Valid model")
    await user.should_see("9 nodes · 9 edges")

    user.find("save-path").clear().type("built-miller.yaml")
    user.find("save-model").click()
    await user.should_see("Saved built-miller.yaml")

    saved_path = workspace / "built-miller.yaml"
    assert saved_path.is_file()
    saved = load_model(saved_path)
    assert saved.node_names == (
        "base_bid",
        "param_competitors",
        "my_bid",
        "num_competitors",
        "project_cost",
        "bid_cost",
        "competing_bids",
        "win_contract",
        "profit",
    )
    assert saved.output_names == ("profit",)
    assert saved.metadata["title"] == "Example scikit-risk model"
    report = validate_model_object(saved)
    assert report.is_valid, [str(issue) for issue in report.errors]
    assert saved._nodes["competing_bids"].rowwise is True
    assert saved._nodes["win_contract"].rowwise is True
    assert saved._nodes["profit"].expression_source == (
        "win_contract * (my_bid - project_cost) - bid_cost"
    )


async def test_output_operation_and_formula_input_mapping_forms(user: User):
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")

    user.find("node-select-revenue").click()
    await user.should_see("Editing node: revenue")
    _set_value(user, "node-output-mode", "operation")
    _set_value(user, "node-operation", "add")
    _set_value(user, "node-op-input-a", "unit_price")
    _set_value(user, "node-op-input-b", "demand")
    user.find("save-node").click()
    await user.should_see("Updated node 'revenue'")
    await user.should_see("Valid model")
    assert _value(user, "node-output-mode") == "operation"
    assert _value(user, "node-operation") == "add"
    assert _value(user, "node-op-input-a") == "unit_price"
    assert _value(user, "node-op-input-b") == "demand"

    _add_node(
        user,
        name="scaled_demand",
        node_type="formula",
        expression="price * demand",
    )
    await user.should_see("Added node 'scaled_demand'")
    await user.should_see("Formula error [unknown_variable]")
    user.find("node-input-mapping").clear().type("price=unit_price")
    await user.should_see("Formula valid")
    user.find("save-node").click()
    await user.should_see("Updated node 'scaled_demand'")
    await user.should_see("Valid model")
    assert _value(user, "node-input-mapping") == "price=unit_price"
    graph = _graph(user)
    scaled_edges = [
        edge for edge in graph["edges"] if edge["target"] == "scaled_demand"
    ]
    assert {edge["source"] for edge in scaled_edges} == {"unit_price", "demand"}
    assert all(not edge["invalid"] for edge in scaled_edges)


async def test_dag_download_actions_export_shared_visual_language_assets(user: User):
    workspace = _workspace()
    await user.open("/model")
    workspace_model = workspace / "examples" / "models" / "miller.yaml"
    assert workspace_model.is_file()

    user.find("open-model").click()
    await user.should_see("Opened miller.yaml")
    await user.should_see("node-select-profit")
    graph = _graph(user)

    for marker in ("download-dag-svg", "download-dag-png"):
        assert user.find(marker).elements, marker

    reference_model = load_model(workspace_model)
    reference_dag = build_model_dag(
        reference_model,
        report=reference_model.validate(),
    )
    expected_svg = render_model_dag(reference_dag, format="svg")

    user.find("download-dag-svg").click()
    svg_download = await user.download.next()
    svg = svg_download.content.decode("utf-8")
    assert svg == expected_svg
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert 'role="img"' in svg
    assert "<title" in svg and "<desc" in svg
    assert "@media print" in svg
    assert "Miller Contract Bidding Model" in svg
    assert "skrisk-dag-legend" in svg or "Legend" in svg
    for node in graph["nodes"]:
        assert node["name"] in svg
        assert f"node-{node['node_type']}" in svg
    for expected in (
        "#2563eb",  # input kind
        "#7c3aed",  # distribution kind
        "#0d9488",  # formula kind
        "#4f46e5",  # operation kind
        "#ea580c",  # output kind
        "rowwise",
        "output",
    ):
        assert expected in svg, expected

    user.find("download-dag-png").click()
    png_download = await user.download.next()
    assert png_download.content == render_model_dag(reference_dag, format="png")
    assert png_download.content[:8] == b"\x89PNG\r\n\x1a\n"
