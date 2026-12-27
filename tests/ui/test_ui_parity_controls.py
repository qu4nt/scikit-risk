import asyncio
import json
import os
import uuid
from pathlib import Path

import pytest
from skrisk import load_model
from skrisk.dag import build_model_dag, render_model_dag

pytest.importorskip("nicegui")

from nicegui.testing import User  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")

_MODEL_YAML = """format_version: 1
metadata:
  title: Parity Editor Model
  description: Small model for authoring parity tests.
seed: 42
nsim: 40
sampling: monte_carlo
inputs:
  price:
    value: 10.0
    description: Unit price
distributions:
  demand:
    type: normal
    parameters:
      mu: 100.0
      sigma: 10.0
    description: Demand
outputs:
  profit:
    expression: price * demand
    description: Total profit
"""


def _workspace() -> Path:
    return Path(os.environ["SKRISK_UI_WORKSPACE"])


def _unique(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


def _write_model(
    workspace: Path, relative_path: str, content: str = _MODEL_YAML
) -> None:
    target = workspace / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")


def _value(user: User, marker: str):
    with user:
        elements = user.find(marker).elements
        assert elements, marker
        return next(iter(elements)).value


def _set_value(user: User, marker: str, value) -> None:
    with user:
        elements = user.find(marker).elements
        assert elements, marker
        next(iter(elements)).value = value


def _graph(user: User) -> dict:
    with user:
        elements = user.find("dag-graph").elements
        assert elements
        value = next(iter(elements)).props.get("graph")
        return dict(value or {})


def _scenario_rows(user: User) -> list[str]:
    rows: list[str] = []
    with user:
        for index in range(10):
            try:
                elements = user.find(f"scenario-summary-{index}").elements
            except AssertionError:
                break
            if not elements:
                break
            rows.append(str(next(iter(elements)).text or ""))
    return rows


async def test_model_settings_report_metadata_and_scenario_authoring(user: User):
    workspace = _workspace()
    model_rel = f"models/{_unique('parity-editor')}.yaml"
    _write_model(workspace, model_rel)
    original_disk_bytes = (workspace / model_rel).read_bytes()

    await user.open("/model")
    user.find("model-path").clear().type(model_rel)
    user.find("open-model").click()
    await user.should_see(f"Opened {Path(model_rel).name}")
    await user.should_see("Valid model")
    assert _value(user, "model-seed") == "42"
    assert _value(user, "model-nsim") == "40"
    assert _value(user, "model-sampler") == "monte_carlo"
    assert _value(user, "metadata-organization") == ""
    assert _value(user, "metadata-prepared-for") == ""
    assert _value(user, "metadata-units") == ""

    # All edits remain in memory until explicit Save.
    user.find("metadata-organization").clear().type("Maya Consulting")
    user.find("metadata-prepared-for").clear().type("Lending committee")
    user.find("metadata-units").clear().type("profit=USD")
    user.find("model-seed").clear().type("17")
    user.find("model-nsim").clear().type("321")
    _set_value(user, "model-sampler", "latin_hypercube")
    await user.should_see("Unsaved changes")
    assert (workspace / model_rel).read_bytes() == original_disk_bytes

    user.find("new-scenario").click()
    await user.should_see("New scenario (unsaved)")
    user.find("scenario-name").clear().type("high_price")
    user.find("scenario-description").clear().type("Higher price scenario")
    _set_value(user, "scenario-weight", 2.5)
    user.find("scenario-inputs").clear().type('{"price": 12.5}')
    user.find("scenario-distributions").clear().type('{"demand": {"mu": 110.0}}')
    user.find("scenario-settings").clear().type(
        '{"seed": 9, "nsim": 80, "sampling": "lhs"}'
    )
    user.find("save-scenario").click()
    await user.should_see("Saved scenario 'high_price'")
    await user.should_see("Editing scenario: high_price")
    assert any("high_price" in row for row in _scenario_rows(user))
    assert (workspace / model_rel).read_bytes() == original_disk_bytes

    user.find("save-model").click()
    await user.should_see(f"Saved {model_rel}")
    saved = load_model(workspace / model_rel)
    assert saved.metadata["organization"] == "Maya Consulting"
    assert saved.metadata["prepared_for"] == "Lending committee"
    assert saved.metadata["units"] == {"profit": "USD"}
    assert saved.seed == 17
    assert saved.nsim == 321
    assert saved.sampling == "latin_hypercube"
    scenario = saved.declared_scenarios["high_price"]
    assert scenario.description == "Higher price scenario"
    assert scenario.weight == 2.5
    assert scenario.inputs == {"price": 12.5}
    assert scenario.distributions == {"demand": {"mu": 110.0}}
    assert scenario.settings == {"seed": 9, "nsim": 80, "sampling": "lhs"}

    # Editing and renaming a scenario is undoable and keeps the DAG unchanged.
    graph_before = _graph(user)
    user.find("scenario-select-0").click()
    await user.should_see("Editing scenario: high_price")
    assert _value(user, "scenario-name") == "high_price"
    user.find("scenario-name").clear().type("premium_price")
    user.find("scenario-description").clear().type("Premium scenario")
    user.find("save-scenario").click()
    await user.should_see("Saved scenario 'premium_price'")
    assert len(_scenario_rows(user)) == 1
    assert list(_graph(user)["nodes"]) == list(graph_before["nodes"])
    assert list(_graph(user)["edges"]) == list(graph_before["edges"])
    assert list(_graph(user)["nodes"]) == list(_graph(user)["nodes"])
    user.find("save-model").click()
    await user.should_see(f"Saved {model_rel}")
    renamed = load_model(workspace / model_rel)
    assert list(renamed.declared_scenarios) == ["premium_price"]
    assert renamed.declared_scenarios["premium_price"].description == "Premium scenario"

    # DAG download uses the shared renderer on the saved model.
    reference_dag = build_model_dag(renamed, report=renamed.validate())
    expected_svg = render_model_dag(reference_dag, format="svg")
    user.find("download-dag-svg").click()
    download = await user.download.next()
    assert download.content.decode("utf-8") == expected_svg

    # Validation failures render inline and do not save invalid changes.
    user.find("new-scenario").click()
    user.find("scenario-name").clear()
    user.find("save-scenario").click()
    await user.should_see("Scenario validation failed")
    assert any("non-empty string" in msg for msg in user.notify.messages)
    assert user.find("scenario-validation").elements

    user.find("scenario-name").clear().type("bad_scenario")
    user.find("scenario-inputs").clear().type('{"missing_node": 1.0}')
    user.find("save-scenario").click()
    await user.should_see("Scenario validation failed")
    assert any("unknown input" in msg for msg in user.notify.messages)

    user.find("scenario-name").clear().type("bad_mapping")
    user.find("scenario-inputs").clear().type("not a mapping")
    user.find("save-scenario").click()
    await user.should_see("Scenario validation failed")
    assert any("must be a YAML/JSON mapping" in msg for msg in user.notify.messages)

    user.find("scenario-name").clear().type("bad_weight")
    user.find("scenario-inputs").clear()
    _set_value(user, "scenario-weight", -1.0)
    user.find("save-scenario").click()
    await user.should_see("Scenario validation failed")
    assert any("non-negative" in msg for msg in user.notify.messages)
    _set_value(user, "scenario-weight", 1.0)

    # Delete the saved scenario and confirm undo/redo restore it.
    user.find("scenario-select-0").click()
    await user.should_see("Editing scenario: premium_price")
    user.find("delete-scenario").click()
    await user.should_see("Removed scenario 'premium_price'")
    await user.should_see("No declared scenarios yet.")
    user.find("undo-edit").click()
    await user.should_see("Undid: Remove scenario 'premium_price'")
    assert any("premium_price" in row for row in _scenario_rows(user))
    user.find("redo-edit").click()
    await user.should_see("Redid: Remove scenario 'premium_price'")
    await user.should_see("No declared scenarios yet.")

    # Invalid default settings fail validation with inline error and no save.
    user.find("model-nsim").clear().type("0")
    user.find("validate-edited").click()
    await user.should_see("positive integer")
    assert any("nsim" in msg for msg in user.notify.messages)
    user.find("model-nsim").clear().type("100")
    user.find("validate-edited").click()
    await user.should_see("Model is valid")

    # Workspace confinement still applies to Save after the new edits.
    user.find("save-path").clear().type("../escape-parity.yaml")
    user.find("save-model").click()
    await asyncio.sleep(0.1)
    assert any("Unsafe path" in msg for msg in user.notify.messages)
    assert not (workspace.parent / "escape-parity.yaml").exists()
    assert load_model(workspace / model_rel).nsim == 321


async def test_run_workers_and_model_defaults_prefill(user: User):
    workspace = _workspace()
    model_rel = f"models/{_unique('workers-model')}.yaml"
    model_yaml = _MODEL_YAML.replace(
        "seed: 42\nnsim: 40\nsampling: monte_carlo",
        "seed: 17\nnsim: 60\nsampling: latin_hypercube\nworkers: 2",
    )
    _write_model(workspace, model_rel, model_yaml)
    await user.open("/model")
    user.find("model-path").clear().type(model_rel)
    user.find("open-model").click()
    await user.should_see(f"Opened {Path(model_rel).name}")
    assert _value(user, "model-seed") == "17"
    assert _value(user, "model-nsim") == "60"
    assert _value(user, "model-sampler") == "latin_hypercube"

    run_rel = f"runs/{_unique('workers-run')}"
    await user.open("/run")
    await user.should_see("Run simulation")
    assert _value(user, "run-model-path") == model_rel
    assert int(_value(user, "run-seed")) == 17
    assert int(_value(user, "run-nsim")) == 60
    assert _value(user, "run-sampler") == "latin_hypercube"
    assert int(_value(user, "run-workers")) == 2
    user.find("run-output-dir").clear().type(run_rel)
    user.find("run-nsim").clear().type("30")
    user.find("run-chunk-size").clear().type("7")
    user.find("run-simulation").click()
    await user.should_see("Result checksum", retries=120)
    await user.should_see("Simulation completed", retries=40)
    manifest = json.loads(
        (workspace / run_rel / "manifest.json").read_text(encoding="utf-8")
    )
    expected = load_model(workspace / model_rel).run(
        seed=17,
        nsim=30,
        sampling="latin_hypercube",
        chunk_size=7,
        workers=1,
    )
    assert manifest["result_checksum"] == expected.result_checksum
    assert manifest["chunking"]["workers"] == 2
    assert manifest["chunking"]["effective_workers"] == 2
    assert manifest["chunking"]["chunk_size"] == 7

    invalid_rel = f"runs/{_unique('invalid-workers')}"
    await user.open("/run")
    user.find("run-model-path").clear().type(model_rel)
    user.find("run-output-dir").clear().type(invalid_rel)
    user.find("run-nsim").clear().type("10")
    _set_value(user, "run-workers", 0)
    user.find("run-simulation").click()
    await asyncio.sleep(0.1)
    assert any(
        "workers must be a positive integer" in msg for msg in user.notify.messages
    )
    assert not (workspace / invalid_rel / "manifest.json").exists()
