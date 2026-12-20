"""Minimal example of the v2 Model API."""

from skrisk import Model


def profit(bid, cost):
    return bid - cost


model = Model(
    seed=42,
    nsim=10_000,
    metadata={"name": "quickstart", "description": "Simple bidding model"},
)
model.add_input("bid", 10_500)
model.add_distribution(
    "cost",
    "triangular",
    {"left": 9_000, "mode": 10_000, "right": 15_000},
    description="Project cost",
)
model.add_output("profit", profit, ("bid", "cost"), description="Project profit")

result = model.run()
profits = result["profit"]
print(f"Expected profit: {profits.mean():,.2f}")
print(f"Probability of profit: {(profits > 0).mean():.1%}")
