import asyncio
import os
from pathlib import Path

import pytest
from skrisk.schema import load_model
from skrisk.services import model_node_view, validate_model_object

pytest.importorskip("nicegui")

from nicegui.elements.upload_files import SmallFileUpload  # noqa: E402
from nicegui.testing import User  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")

_DISTRIBUTION_EXAMPLES = {
    "beta": {"alpha": "2", "beta": "3"},
    "binomial": {"n": "5", "p": "0.4"},
    "categorical": {
        "labels": '["low", "medium", "high"]',
        "probabilities": "[0.2, 0.3, 0.5]",
    },
    "discrete": {
        "values": "[1, 2, 3]",
        "probabilities": "[0.2, 0.3, 0.5]",
    },
    "empirical": {"samples": "[1, 2, 2, 4]"},
    "exponential": {"scale": "2"},
    "gamma": {"shape": "2", "scale": "1.5"},
    "geometric": {"p": "0.3"},
    "histogram": {
        "bin_edges": "[0, 1, 2, 3]",
        "probabilities": "[0.2, 0.5, 0.3]",
    },
    "lognormal": {"mu": "0", "sigma": "0.5"},
    "negative_binomial": {"n": "3", "p": "0.4"},
    "normal": {"mu": "10", "sigma": "2"},
    "pert": {"minimum": "0", "mode": "1", "maximum": "4"},
    "poisson": {"lam": "3"},
    "triangular": {"left": "0", "mode": "1", "right": "2"},
    "uniform": {"low": "0", "high": "10"},
    "weibull": {"shape": "2", "scale": "3"},
}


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


def _options(user: User, marker: str) -> dict:
    return _element(user, marker).props["options"]


async def test_distribution_picker_preview_validation_and_truncation_updates(
    user: User,
):
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")
    user.find("node-select-demand").click()
    await user.should_see("Editing node: demand")
    await user.should_see("Valid normal distribution")
    await user.should_see("Distribution picker preview")

    preview_options = _options(user, "distribution-preview")
    series = preview_options["series"]
    assert [item["name"] for item in series] == ["PDF / PMF", "CDF"]
    assert len(series[0]["data"]) == 121
    assert len(series[1]["data"]) == 121
    assert series[1]["data"][-1][1] > 0.99
    assert series[1]["data"][0][1] < 0.01
    initial_pdf = [point[1] for point in series[0]["data"]]

    # Changing a parameter updates the live preview chart in place.
    user.find("node-param-sigma").clear().type("200")
    await user.should_see("Valid normal distribution")
    updated_pdf = [
        point[1]
        for point in _options(user, "distribution-preview")["series"][0]["data"]
    ]
    assert updated_pdf != initial_pdf
    assert max(updated_pdf) < max(initial_pdf)

    # Invalid parameter values show clear validation feedback and no chart.
    user.find("node-param-sigma").clear().type("-1")
    await user.should_see("Distribution error")
    await user.should_see("sigma")
    await user.should_not_see("distribution-preview")

    user.find("node-param-sigma").clear().type("100")
    await user.should_see("Valid normal distribution")
    # Invalid truncation bounds produce an error as well.
    user.find("node-truncation-upper").clear().type("-5")
    await user.should_see("Distribution error")
    await user.should_see("truncation")
    user.find("node-truncation-upper").clear()
    await user.should_see("Valid normal distribution")

    # Discrete previews use integer support points and PMF bars.
    _set_value(user, "node-distribution-type", "binomial")
    user.find("node-param-n").clear().type("4")
    user.find("node-param-p").clear().type("0.5")
    await user.should_see("Valid binomial distribution")
    binomial_options = _options(user, "distribution-preview")
    assert binomial_options["series"][0]["type"] == "bar"
    assert [point[0] for point in binomial_options["series"][0]["data"]] == [
        0.0,
        1.0,
        2.0,
        3.0,
        4.0,
    ]


async def test_all_builtin_distributions_can_be_configured_and_previewed(user: User):
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")
    user.find("add-node").click()
    user.find("node-name").clear().type("preview_dist")
    _set_value(user, "node-type", "distribution")
    for name, parameters in _DISTRIBUTION_EXAMPLES.items():
        _set_value(user, "node-distribution-type", name)
        for parameter_name, parameter_value in parameters.items():
            field = user.find(f"node-param-{parameter_name}")
            field.clear().type(parameter_value)
        await user.should_see(f"Valid {name} distribution")
        options = _options(user, "distribution-preview")
        assert options["series"][0]["data"]
        assert options["series"][1]["data"]


async def test_fitting_wizard_upload_ranking_and_node_creation(user: User):
    workspace = _workspace()
    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")

    values = [50.0 + (index % 11) * 0.05 for index in range(80)]
    csv_bytes = ("value\n" + "\n".join(str(item) for item in values)).encode("utf-8")
    upload = next(iter(user.find("fit-upload").elements))
    with user:
        await upload.handle_uploads(
            [
                SmallFileUpload(
                    name="fixture.csv",
                    content_type="text/csv",
                    _data=csv_bytes,
                )
            ]
        )
    await user.should_see("Uploaded fixture.csv", retries=50)
    await user.should_see("80 rows")
    assert not (workspace / "fixture.csv").exists()
    assert _value(user, "fit-column") == "value"

    _set_value(user, "fit-candidates", ["normal", "uniform"])
    _set_value(user, "fit-nmc", 0)
    user.find("fit-run").click()
    await user.should_see("Best fit:", retries=100)
    await user.should_see("Fitted 2 candidate(s)")
    table = _element(user, "fit-results-table")
    rows = table.props["rows"]
    assert len(rows) == 2
    assert {row["distribution"] for row in rows} == {"normal", "uniform"}
    assert rows[0]["rank"] == 1 and rows[0]["aic"] <= rows[1]["aic"]
    await user.should_see("Use normal fit")
    await user.should_see("Use uniform fit")

    user.find("fit-use-normal").click()
    await user.should_see("Created fitted normal distribution node 'fitted_normal'")
    await user.should_see("node-select-fitted_normal")
    await user.should_see("Editing node: fitted_normal")
    assert _value(user, "node-distribution-type") == "normal"
    await user.should_see("Valid normal distribution")

    user.find("save-path").clear().type("fitted-from-wizard.yaml")
    user.find("save-model").click()
    await user.should_see("Saved fitted-from-wizard.yaml")
    saved_path = workspace / "fitted-from-wizard.yaml"
    assert saved_path.is_file()
    saved = load_model(saved_path)
    fitted = model_node_view(saved, "fitted_normal")
    assert fitted.node_type == "distribution"
    assert fitted.distribution_type == "normal"
    assert fitted.parameters["mu"] == pytest.approx(50.25, abs=0.1)
    assert fitted.parameters["sigma"] > 0
    assert "fixture.csv" in fitted.description
    assert validate_model_object(saved).is_valid


async def test_fitting_runs_off_event_loop_and_reports_errors(user: User, monkeypatch):
    from skrisk.services import ApplicationService

    await user.open("/model")
    user.find("template-starter").click()
    await user.should_see("Created starter draft (unsaved)")
    csv_bytes = b"value\n1\n2\n3\n4\n5\n6\n7\n8\n"
    upload = next(iter(user.find("fit-upload").elements))
    with user:
        await upload.handle_uploads(
            [
                SmallFileUpload(
                    name="small.csv",
                    content_type="text/csv",
                    _data=csv_bytes,
                )
            ]
        )
    await user.should_see("Uploaded small.csv", retries=50)

    original_fit = ApplicationService.fit_uploaded_data
    started = {"calls": 0}

    def delayed_fit(self, *args, **kwargs):
        started["calls"] += 1
        import time

        time.sleep(0.25)
        return original_fit(self, *args, **kwargs)

    monkeypatch.setattr(ApplicationService, "fit_uploaded_data", delayed_fit)
    _set_value(user, "fit-candidates", ["normal"])
    _set_value(user, "fit-nmc", 0)
    user.find("fit-run").click()
    await asyncio.sleep(0.05)
    # The handler is awaiting a worker thread, so the loop can still update UI
    # state while fitting is still in progress.
    assert started["calls"] == 1
    assert "background worker" in _element(user, "fit-status").text
    await user.should_see("Best fit: normal", retries=100)
    assert _element(user, "fit-status").text.startswith("Fitted 1 candidate")

    # Trigger an error state cleanly: choose an unknown column.
    user.find("fit-column").clear().type("missing")
    user.find("fit-run").click()
    await user.should_see("Error:", retries=100)
    assert user.notify.contains("Column")
    assert started["calls"] >= 2


async def test_correlation_matrix_editor_validation_heatmap_and_save_remove(user: User):
    workspace = _workspace()
    await user.open("/model")
    user.find("template-miller").click()
    await user.should_see("Created miller draft (unsaved)")

    _set_value(
        user,
        "correlation-nodes",
        ["num_competitors", "project_cost", "bid_cost"],
    )
    await user.should_see("corr-cell-0-1")
    await user.should_see("Warning:")
    await user.should_see("discrete")

    # Non-PSD matrix is rejected with actionable feedback and no valid badge.
    _set_value(user, "corr-cell-0-1", 0.9)
    _set_value(user, "corr-cell-0-2", -0.9)
    _set_value(user, "corr-cell-1-2", 0.9)
    await user.should_see("Invalid correlation matrix")
    await user.should_see("positive semidefinite")
    assert _element(user, "save-correlation").enabled is False
    heatmap = _options(user, "correlation-heatmap")
    assert len(heatmap["series"][0]["data"]) == 9

    # A valid PSD target enables save and reflects the matrix in the heatmap.
    _set_value(user, "corr-cell-0-1", 0.5)
    _set_value(user, "corr-cell-1-2", 0.4)
    _set_value(user, "corr-cell-0-2", -0.2)
    await user.should_see("Valid correlation matrix")
    await user.should_see("min eigenvalue")
    assert _element(user, "save-correlation").enabled is True
    heatmap_data = _options(user, "correlation-heatmap")["series"][0]["data"]
    assert [0, 1, 0.5] in heatmap_data
    assert [0, 2, -0.2] in heatmap_data
    user.find("save-correlation").click()
    await user.should_see("Saved correlation group 0")
    await user.should_see("correlation[0]: num_competitors, project_cost, bid_cost")

    user.find("save-path").clear().type("correlated-wizard.yaml")
    user.find("save-model").click()
    await user.should_see("Saved correlated-wizard.yaml")
    saved = load_model(workspace / "correlated-wizard.yaml")
    assert len(saved._correlations) == 1
    nodes, matrix = saved._correlations[0]
    assert tuple(nodes) == ("num_competitors", "project_cost", "bid_cost")
    assert matrix[0][1] == pytest.approx(0.5)
    assert matrix[0][2] == pytest.approx(-0.2)
    assert validate_model_object(saved).is_valid

    # Editing an existing group and removing it keeps validation and UI synced.
    user.find("correlation-group-0").click()
    _set_value(user, "corr-cell-0-1", 0.25)
    await user.should_see("Valid correlation matrix")
    user.find("save-correlation").click()
    await user.should_see("Saved correlation group 0")
    user.find("remove-correlation").click()
    await user.should_see("Removed correlation group 0")
    await user.should_see("No correlation groups defined yet.")
    assert _element(user, "save-correlation").enabled is False
