#!/usr/bin/env python3
"""Riverbend Coffee chapter 1: deterministic monthly profit baseline."""

from __future__ import annotations

from skrisk import Model

DEFAULT_SEED = 42
DEFAULT_NSIM = 2_000


def build_model(seed: int = DEFAULT_SEED, nsim: int = DEFAULT_NSIM) -> Model:
    """Build the deterministic monthly cart baseline."""
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Flagship Riverbend Coffee tutorial model; chapter 1 deterministic "
                "monthly cart profit baseline."
            ),
            "authors": ["Riverbend Coffee tutorial"],
            "organization": "scikit-risk tutorials",
            "assumptions": [
                "The cart operates 26 selling days per month (closed Mondays).",
                "The deterministic baseline sells 60 cups per day.",
                "The menu price is 5.25 USD per cup and variable cost is 1.65 USD per cup.",
                "Monthly fixed cost is 3,600 USD (rent, permits, base staffing).",
                "The baseline excludes taxes, financing, spoilage and weather variation.",
            ],
            "citations": [
                "Riverbend Coffee synthetic teaching dataset and tutorial (2026)."
            ],
            "units": {
                "monthly_revenue": "USD",
                "monthly_variable_cost": "USD",
                "monthly_fixed_cost": "USD",
                "cart_operating_profit": "USD",
                "monthly_profit": "USD",
            },
        },
    )
    model.add_input("open_days", 26, "Selling days in a month (closed Mondays)")
    model.add_input("cups_per_day", 60, "Deterministic cups sold per open day")
    model.add_input("price_per_cup", 5.25, "Menu price per cup (USD)")
    model.add_input(
        "variable_cost_per_cup", 1.65, "Ingredients and cup cost per cup (USD)"
    )
    model.add_input("monthly_fixed_cost", 3_600.0, "Monthly fixed cost (USD)")
    model.add_formula(
        "monthly_revenue",
        "open_days * cups_per_day * price_per_cup",
        description="Monthly beverage revenue (USD)",
    )
    model.add_formula(
        "monthly_variable_cost",
        "open_days * cups_per_day * variable_cost_per_cup",
        description="Monthly ingredient and cup cost (USD)",
    )
    model.add_formula(
        "cart_operating_profit",
        "monthly_revenue - monthly_variable_cost - monthly_fixed_cost",
        description="Monthly operating profit before festival contract (USD)",
    )
    model.add_output_formula(
        "monthly_profit",
        "cart_operating_profit",
        description="Deterministic monthly operating profit (USD)",
    )
    return model


def validate_result(result) -> None:
    """Assert the deterministic baseline values."""
    profit = float(result["monthly_profit"])
    assert abs(profit - 2_016.0) < 1e-9, profit
    assert float(result["monthly_revenue"]) == 8_190.0
    assert float(result["monthly_variable_cost"]) == 2_574.0


def main() -> int:
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    result = model.run()
    validate_result(result)
    print(f"Nodes: {len(model.node_names)}")
    print(f"Monthly revenue: {float(result['monthly_revenue']):,.2f}")
    print(f"Monthly variable cost: {float(result['monthly_variable_cost']):,.2f}")
    print(f"Monthly profit: {float(result['monthly_profit']):,.2f}")
    print(f"Model hash: {model.model_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
