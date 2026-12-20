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
