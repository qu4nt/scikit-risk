import numpy as np
import pytest
from skrisk import RiskProject


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: eval resamples shared stochastic predecessors (tracked by P1-01)",
)
def test_shared_random_predecessor_is_sampled_once():
    class DiamondProject(RiskProject):
        def identity(self, value):
            return value

        def difference(self, left, right):
            return left - right

    project = DiamondProject(seed=7, nsim=200)
    project.add_random(
        "shared",
        "triangular",
        {"left": 0, "mode": 1, "right": 2},
    )
    project.add_operation("left", "identity", ("shared",))
    project.add_operation("right", "identity", ("shared",))
    project.add_goal("diff", "difference", ("left", "right"))

    diff = project.eval("diff")

    np.testing.assert_allclose(diff, 0)


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: print_stats references undefined include (tracked by P0-05)",
)
def test_print_stats_displays_node_statistics(capsys):
    project = RiskProject(seed=3, nsim=50)
    project.add_random(
        "x",
        "triangular",
        {"left": 0, "mode": 1, "right": 2},
    )
    project.eval("x")
    project.generate_stats("x")

    project.print_stats("x")

    captured = capsys.readouterr()
    assert "Stats for x" in captured.out
