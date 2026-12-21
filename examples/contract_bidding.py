"""Miller contract-bidding example using the v2 Model API.

This compatibility entry point preserves the historical ``contract_bidding.py``
filename while using the declarative ``Model`` API (no legacy subclassing).
The canonical reference with plotting options lives in
``examples/miller_rowwise.py``.

Run headless with ``uv run python examples/contract_bidding.py``.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

import numpy as np
from skrisk import Model


def build_model(seed=42, nsim=2_000):
    """Build the Miller contract-bidding model."""
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={"name": "miller-contract-bidding"},
    )
    model.add_input("base_bid", 10_000, "Reference project bid")
    model.add_input(
        "param_competitors",
        {"left": 0.9, "mode": 1.3, "right": 1.8},
        "Competitor bid multipliers",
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
        "Project completion cost",
    )
    model.add_distribution(
        "bid_cost",
        "triangular",
        {"left": 300, "mode": 350, "right": 500},
        "Bid preparation cost",
    )

    def competing_bids(param_competitors, num_competitors, base_bid, rng):
        size = int(num_competitors)
        if size <= 0:
            return np.array([])
        return rng.triangular(**param_competitors, size=size) * base_bid

    def win_contract(competing_bids, my_bid):
        best = competing_bids.min() if competing_bids.size else np.inf
        return best > my_bid

    model.add_operation(
        "competing_bids",
        competing_bids,
        {
            "param_competitors": "param_competitors",
            "num_competitors": "num_competitors",
            "base_bid": "base_bid",
        },
        rowwise=True,
    )
    model.add_operation(
        "win_contract",
        win_contract,
        ("competing_bids", "my_bid"),
        rowwise=True,
    )
    model.add_output_formula(
        "profit",
        "win_contract * (my_bid - project_cost) - bid_cost",
    )
    return model


def plot_result(result, output_dir: str | Path) -> Path:
    """Save a profit histogram to an explicit output directory."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory = Path(output_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "contract_bidding_profit_histogram.png"
    figure, axis = plt.subplots()
    axis.hist(result["profit"], bins=30, color="#30a2da", edgecolor="white")
    axis.set_title("Miller contract-bidding model: profit distribution")
    axis.set_xlabel("Profit")
    axis.set_ylabel("Frequency")
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def run_example(seed=42, nsim=2_000, output_dir=None):
    """Build and run the model, asserting expected output behavior."""
    result = build_model(seed=seed, nsim=nsim).run()
    profit = result["profit"]
    win = result["win_contract"]
    assert profit.shape == (nsim,)
    assert np.isfinite(profit).all()
    assert win.dtype == np.dtype(bool)
    assert 0.0 <= float(win.mean()) <= 1.0
    assert result["competing_bids"].dtype == object
    assert np.array_equal(
        np.array([len(item) for item in result["competing_bids"]]),
        result["num_competitors"],
    )
    if output_dir is not None:
        plot_result(result, output_dir)
    return result


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--nsim", type=int, default=2_000)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional explicit directory for saving the profit histogram.",
    )
    args = parser.parse_args(argv)
    result = run_example(
        seed=args.seed,
        nsim=args.nsim,
        output_dir=args.output_dir,
    )
    print(f"Expected profit: {result['profit'].mean():,.2f}")
    print(f"Win probability: {result['win_contract'].mean():.1%}")
    if args.output_dir is not None:
        print(
            "Saved profit histogram to "
            f"{args.output_dir / 'contract_bidding_profit_histogram.png'}"
        )


if __name__ == "__main__":
    main()
