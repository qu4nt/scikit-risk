import numpy as np
import pandas as pd
import pytest
from skrisk import RiskProject


class ContractBidding(RiskProject):
    """Headless version of the Miller bidding example."""

    def num_competing_bids(self, num_competitors, prob_competitors):
        return pd.DataFrame(self.binomial(num_competitors, prob_competitors))

    def competing_bids(self, param_competitors, num_competing_bids):
        return num_competing_bids.apply(
            lambda x: (
                self.rng.triangular(**param_competitors, size=x)
                * self.nodes["project_cost"]["parameters"]["mode"]
            ),
            axis=1,
        )

    def win_contract(self, competing_bids, my_bid):
        competitors_best_bid = competing_bids.apply(
            lambda x: x.min() if x.size else np.inf
        )
        return competitors_best_bid > my_bid

    def profit(self, win_contract, my_bid, project_cost, bid_cost):
        return (win_contract * (my_bid - project_cost)) - bid_cost


def build_miller_model(seed=42, nsim=50):
    project = ContractBidding(seed=seed, nsim=nsim)
    project.add_input("num_competitors", 4, "Number of potential competitors")
    project.add_input("prob_competitors", 0.5, "Probability a given competitor bids")
    project.add_input(
        "param_competitors",
        {"left": 0.9, "mode": 1.3, "right": 1.8},
        "Base competitor bid parameters",
    )
    project.add_random(
        "bid_cost",
        "triangular",
        {"left": 300, "mode": 350, "right": 500},
        "Cost to prepare a bid",
    )
    project.add_random(
        "project_cost",
        "triangular",
        {"left": 9000, "mode": 10000, "right": 15000},
        "Cost to complete the project",
    )
    project.add_operation(
        "num_competing_bids",
        "num_competing_bids",
        ("num_competitors", "prob_competitors"),
        "Number of competing bids",
    )
    project.add_operation(
        "competing_bids",
        "competing_bids",
        ("param_competitors", "num_competing_bids"),
        "Competing bids",
    )
    project.add_input("my_bid", 10500, "Miller's bid")
    project.add_operation(
        "win_contract",
        "win_contract",
        ("competing_bids", "my_bid"),
        "Whether Miller wins the contract",
        "pie",
    )
    project.add_goal(
        "profit",
        "profit",
        ("win_contract", "my_bid", "project_cost", "bid_cost"),
        "Profit",
    )
    return project


def test_miller_bidding_example_runs_headless_and_is_reproducible():
    first_model = build_miller_model(seed=42, nsim=50)
    second_model = build_miller_model(seed=42, nsim=50)

    first = np.asarray(first_model.eval("profit"), dtype=float)
    second = np.asarray(second_model.eval("profit"), dtype=float)

    assert first.shape == (50,)
    assert np.isfinite(first).all()
    np.testing.assert_allclose(first, second)


def test_miller_bidding_report_runs_headless(tmp_path, monkeypatch):
    pytest.importorskip("seaborn")
    pytest.importorskip("snakemd")
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    output_dir = tmp_path / "report_out"

    model = build_miller_model(seed=42, nsim=25)
    model.eval("profit")
    model.generate_stats("profit")
    model.generate_stats("project_cost")
    model.generate_report(output_dir / "miller_report.md", skip="competing_bids")

    report_file = output_dir / "miller_report.md"
    assert report_file.is_file()
    content = report_file.read_text(encoding="utf-8")
    assert "# Profit" in content
    assert "Stats" in content
    assert "# Competing Bids" not in content
    assert any(output_dir.glob("*_histogram_*.png"))
    assert list(cwd.iterdir()) == []
