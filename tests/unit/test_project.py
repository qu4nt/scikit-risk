import numpy as np
import pytest
from skrisk import RiskProject


def test_inputs_and_operations_evaluate_deterministically(deterministic_project):
    deterministic_project.add_operation("total", "add_values", ("a", "b"))

    assert deterministic_project.eval("total") == 5.0


def test_operation_parameter_mapping_with_dict_edges():
    class QuotientProject(RiskProject):
        def divide(self, numerator, denominator):
            return numerator / denominator

    project = QuotientProject(seed=1, nsim=4)
    project.add_input("x", 10)
    project.add_input("y", 2)
    project.add_operation(
        "quotient",
        "divide",
        {"numerator": "x", "denominator": "y"},
    )

    assert project.eval("quotient") == 5


def test_random_node_is_reproducible_with_same_seed():
    def sample(seed):
        project = RiskProject(seed=seed, nsim=50)
        project.add_random(
            "x",
            "triangular",
            {"left": 0, "mode": 1, "right": 2},
        )
        return project.eval("x")

    np.testing.assert_allclose(sample(42), sample(42))
    assert not np.allclose(sample(42), sample(43))


def test_setting_seed_resets_generator(random_project):
    first = random_project.eval("volume").copy()
    random_project.seed = 123
    second = random_project.eval("volume")

    np.testing.assert_allclose(first, second)


def test_add_random_stores_node_metadata():
    project = RiskProject(seed=1, nsim=3)
    project.add_random(
        "successes",
        "binomial",
        {"n": 10, "p": 0.5},
        description="Number of successes",
    )

    node = project.nodes["successes"]
    assert node["node_type"] == "random"
    assert node["distribution"] == "binomial"
    assert node["parameters"] == {"n": 10, "p": 0.5}
    assert node["description"] == "Number of successes"


def test_eval_rejects_missing_operation_attribute():
    project = RiskProject(seed=1, nsim=3)
    project.add_input("x", 1)
    project.add_operation("y", "missing_operation", ("x",))

    with pytest.raises(AttributeError):
        project.eval("y")


def test_print_stats_prints_all_and_selected_statistics(random_project, capsys):
    random_project.add_goal("revenue", "revenue", ("price", "volume"))
    random_project.eval("revenue")
    random_project.generate_stats("revenue")

    random_project.print_stats("revenue")
    output = capsys.readouterr().out
    assert "Stats for revenue" in output
    assert "mean" in output
    assert "std" in output

    random_project.print_stats("revenue", include=["mean"])
    output = capsys.readouterr().out
    assert "mean" in output
    assert "std" not in output


def test_print_stats_requires_generated_stats(random_project):
    with pytest.raises(ValueError, match="generate_stats"):
        random_project.print_stats("revenue")


def test_legacy_validation_helpers(deterministic_project):
    assert deterministic_project.validate_inputs() is True
    assert deterministic_project.validate_goals() is True

    deterministic_project.add_goal("goal", "add_values", ("a", "b"))
    assert deterministic_project.validate_goals() is True

    deterministic_project.add_edge("goal", "a")
    assert deterministic_project.validate_goals() is False
    assert deterministic_project.validate_inputs() is False
