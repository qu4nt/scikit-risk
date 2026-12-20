"""Miller bidding reference model using row-wise ragged operations.

The competing-bids node returns a variable-length array per simulation using a
deterministic per-observation RNG. The ``win_contract`` row-wise node reduces
each ragged array to a scalar, and the final vectorized output combines the
resulting arrays. Prefer vectorized formulas where possible: row-wise nodes add
Python per-observation overhead but are useful for ragged or variable-size
values.
"""

import numpy as np
from skrisk import Model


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


def build_model(seed=42, nsim=2_000):
    model = Model(seed=seed, nsim=nsim, metadata={"name": "miller-rowwise"})
    model.add_input("base_bid", 10_000)
    model.add_input(
        "param_competitors",
        {"left": 0.9, "mode": 1.3, "right": 1.8},
    )
    model.add_input("my_bid", 10_500)
    model.add_distribution(
        "num_competitors",
        "binomial",
        {"n": 4, "p": 0.5},
    )
    model.add_distribution(
        "project_cost",
        "triangular",
        {"left": 9_000, "mode": 10_000, "right": 15_000},
    )
    model.add_distribution(
        "bid_cost",
        "triangular",
        {"left": 300, "mode": 350, "right": 500},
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
    model.add_output(
        "profit",
        lambda win_contract, my_bid, project_cost, bid_cost: (
            win_contract * (my_bid - project_cost) - bid_cost
        ),
        ("win_contract", "my_bid", "project_cost", "bid_cost"),
        "Profit",
    )
    return model


if __name__ == "__main__":
    result = build_model().run()
    profit = result["profit"]
    print(f"Expected profit: {profit.mean():,.2f}")
    print(f"Win probability: {result['win_contract'].mean():.1%}")
