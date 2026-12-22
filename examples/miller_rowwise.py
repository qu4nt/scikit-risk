"""Miller bidding reference model using the v2 Model API and row-wise operations.

The competing-bids node returns a variable-length array per simulation using a
deterministic per-observation RNG. The ``win_contract`` row-wise node reduces
each ragged array to a scalar boolean, and the final profit output is a safe
vectorized formula combining the resulting arrays. Prefer vectorized formulas
where possible: row-wise nodes add Python per-observation overhead but are
useful for ragged or variable-size values.

Run headless with ``uv run python examples/miller_rowwise.py``. Pass
``--output-dir DIR`` to write an explicit profit histogram there; no files are
written unless an output directory is requested. Pass ``--sweep-bids`` to run
the bid-price grid through the scenario comparison API and print the summary
table.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

import numpy as np
from skrisk import Model

DEFAULT_SEED = 42
DEFAULT_NSIM = 2_000
DEFAULT_BID_SWEEP = (9_500, 10_000, 10_500, 11_000, 11_500)


def competing_bids(param_competitors, num_competitors, base_bid, rng):
    """Return one competitor-bid array for a single simulation."""
    size = int(num_competitors)
    if size <= 0:
        return np.array([])
    return rng.triangular(**param_competitors, size=size) * base_bid


def win_contract(competing_bids, my_bid):
    """Return whether Miller's bid beats the best competitor bid."""
    best = competing_bids.min() if competing_bids.size else np.inf
    return best > my_bid


def build_model(seed=DEFAULT_SEED, nsim=DEFAULT_NSIM):
    """Build the Miller bidding model using the v2 Model API."""
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "miller-rowwise",
            "description": "Miller contracting bid model with ragged competitor bids",
        },
    )
    model.add_input("base_bid", 10_000, "Reference project bid")
    model.add_input(
        "param_competitors",
        {"left": 0.9, "mode": 1.3, "right": 1.8},
        "Triangular multipliers for competitor bids",
    )
    model.add_input("my_bid", 10_500, "Miller's bid")
    model.add_distribution(
        "num_competitors",
        "binomial",
        {"n": 4, "p": 0.5},
        "Number of competing bids",
    )
    model.add_distribution(
        "project_cost",
        "triangular",
        {"left": 9_000, "mode": 10_000, "right": 15_000},
        "Cost to complete the project",
    )
    model.add_distribution(
        "bid_cost",
        "triangular",
        {"left": 300, "mode": 350, "right": 500},
        "Cost to prepare the bid",
    )
    model.add_operation(
        "competing_bids",
        competing_bids,
        {
            "param_competitors": "param_competitors",
            "num_competitors": "num_competitors",
            "base_bid": "base_bid",
        },
        "Competing bids (ragged per simulation)",
        rowwise=True,
    )
    model.add_operation(
        "win_contract",
        win_contract,
        ("competing_bids", "my_bid"),
        "Whether Miller wins the contract",
        rowwise=True,
    )
    model.add_output_formula(
        "profit",
        "win_contract * (my_bid - project_cost) - bid_cost",
        description="Profit for Miller's bid",
    )
    return model


def validate_result(result) -> None:
    """Assert expected structural and behavioral properties of a run."""
    profit = result["profit"]
    win = result["win_contract"]
    bids = result["competing_bids"]
    counts = result["num_competitors"]
    assert profit.shape == (result.nsim,)
    assert np.isfinite(profit).all()
    assert win.dtype == np.dtype(bool)
    assert 0.0 <= float(win.mean()) <= 1.0
    assert bids.dtype == object
    assert np.array_equal(
        np.array([len(item) for item in bids]),
        counts,
    )
    assert counts.min() >= 0
    assert counts.max() <= 4


def plot_result(result, output_dir: str | Path) -> Path:
    """Save a profit histogram to an explicit output directory."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory = Path(output_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "miller_profit_histogram.png"
    figure, axis = plt.subplots()
    axis.hist(result["profit"], bins=30, color="#30a2da", edgecolor="white")
    axis.set_title("Miller bidding model: profit distribution")
    axis.set_xlabel("Profit")
    axis.set_ylabel("Frequency")
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def run_example(seed=DEFAULT_SEED, nsim=DEFAULT_NSIM, output_dir=None):
    """Build, validate and run the example; optionally write an explicit plot."""
    result = build_model(seed=seed, nsim=nsim).run()
    validate_result(result)
    if output_dir is not None:
        plot_result(result, output_dir)
    return result


def run_bid_sweep(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    bids=DEFAULT_BID_SWEEP,
):
    """Run a deterministic bid-price sweep using the scenario API."""
    model = build_model(seed=seed, nsim=nsim)
    return model.run_scenario_sweep(
        "my_bid",
        tuple(bids),
        tail="lower",
        targets={"profit": 0.0},
        stoplight_thresholds={"profit": (0.0, 2_000.0)},
    )


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--nsim", type=int, default=DEFAULT_NSIM)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional explicit directory for saving the profit histogram.",
    )
    parser.add_argument(
        "--sweep-bids",
        action="store_true",
        help="Print the Miller bid-price scenario comparison table.",
    )
    args = parser.parse_args(argv)
    result = run_example(seed=args.seed, nsim=args.nsim, output_dir=args.output_dir)
    profit = result["profit"]
    risk = result.risk_metrics(
        nodes=["profit"],
        confidence_levels=(0.95,),
        tail="lower",
    )["profit"]
    print(f"Expected profit: {profit.mean():,.2f}")
    print(f"Win probability: {result['win_contract'].mean():.1%}")
    print(f"5th percentile profit: {np.quantile(profit, 0.05):,.2f}")
    print(f"95% lower-tail VaR (profit): {risk.var_at(0.95):,.2f}")
    print(f"95% lower-tail expected shortfall: {risk.cvar_at(0.95):,.2f}")
    print(f"Probability of profit: {result.probability_of_profit('profit'):.1%}")
    if args.sweep_bids:
        comparison = run_bid_sweep(seed=args.seed, nsim=args.nsim)
        table = comparison.summary_table()
        columns = [
            "scenario",
            "mean",
            "median",
            "p05",
            "probability_of_target",
        ]
        table = table.copy()
        targets = comparison.target_probability_table()
        target_map = {
            row["scenario"]: row["probability"] for row in targets.to_dict("records")
        }
        table["probability_of_target"] = table["scenario"].map(target_map)
        print(table[columns].to_string(index=False))
    if args.output_dir is not None:
        print(
            f"Saved profit histogram to {args.output_dir / 'miller_profit_histogram.png'}"
        )


if __name__ == "__main__":
    main()
