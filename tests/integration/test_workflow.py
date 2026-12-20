import numpy as np
from skrisk import RiskProject


def test_model_evaluation_and_stats_workflow(random_project):
    random_project.add_goal("revenue", "revenue", ("price", "volume"))

    revenue = random_project.eval("revenue")
    stats = random_project.generate_stats("revenue")

    assert isinstance(revenue, np.ndarray)
    assert revenue.shape == (100,)
    assert np.isfinite(revenue).all()
    assert revenue.min() >= 800.0
    assert revenue.max() <= 1400.0
    assert set(stats) == {"mean", "max", "min", "std", "median", "skew", "kurt"}
    assert stats["mean"] == float(revenue.mean())


def test_risk_project_public_imports():
    project = RiskProject(seed=0, nsim=2)

    assert project.nsim == 2
    assert project.seed == 0
    assert project.input_nodes() == []
    assert project.random_nodes() == []
