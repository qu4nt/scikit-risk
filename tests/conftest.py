import importlib.util
import os

os.environ.setdefault("MPLBACKEND", "Agg")

import pytest  # noqa: E402
from skrisk import RiskProject  # noqa: E402

if importlib.util.find_spec("nicegui") is not None:
    pytest_plugins = ["nicegui.testing.user_plugin"]
    if importlib.util.find_spec("selenium") is not None:
        pytest_plugins.append("nicegui.testing.screen_plugin")


class WorkflowProject(RiskProject):
    """Small model used across unit and integration tests."""

    def add_values(self, a, b):
        return a + b

    def revenue(self, price, volume):
        return price * volume


@pytest.fixture
def deterministic_project():
    project = WorkflowProject(seed=7, nsim=16)
    project.add_input("a", 2.0)
    project.add_input("b", 3.0)
    return project


@pytest.fixture
def random_project():
    project = WorkflowProject(seed=123, nsim=100)
    project.add_input("price", 10.0)
    project.add_random(
        "volume",
        "triangular",
        {"left": 80.0, "mode": 100.0, "right": 140.0},
        "Demand volume",
    )
    project.add_operation("revenue", "revenue", ("price", "volume"), "Total revenue")
    return project
