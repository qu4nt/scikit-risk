#!/usr/bin/env python3
"""Riverbend Coffee chapter 2: first uncertainty with distributions."""

from __future__ import annotations

from skrisk import Beta, Binomial, Model, Normal, Triangular

DEFAULT_SEED = 42
DEFAULT_NSIM = 2_000


def build_model(seed: int = DEFAULT_SEED, nsim: int = DEFAULT_NSIM) -> Model:
    """Build the uncertain monthly cart model without capacity limits yet."""
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Flagship Riverbend Coffee tutorial model; chapter 2 introduces "
                "demand, weather, ingredient cost and spoilage uncertainty."
            ),
            "authors": ["Riverbend Coffee tutorial"],
            "organization": "scikit-risk tutorials",
            "assumptions": [
                "The cart operates 26 selling days per month (closed Mondays).",
                "Weather-neutral daily demand is Normal(60, 10) truncated to [25, 95].",
                "Rainy days follow Binomial(26, 0.22); each reduces effective demand to 75%.",
                "Variable cost per cup is Triangular(1.35, 1.65, 2.05).",
                "Spoilage rate is Beta(2, 18) truncated to [0.02, 0.16].",
                "Uncertain inputs are independent in this chapter.",
                "Monthly fixed cost is 3,600 USD and menu price is 5.25 USD per cup.",
            ],
            "citations": [
                "Riverbend Coffee synthetic teaching dataset and tutorial (2026).",
                "James, G., Witten, D., Hastie, T., & Tibshirani, R. (2021). An Introduction to Statistical Learning (2nd ed.). Springer.",
            ],
            "units": {
                "daily_demand_base": "cups/day",
                "rainy_days": "days/month",
                "variable_cost_per_cup": "USD/cup",
                "spoilage_rate": "fraction",
                "effective_selling_days": "days/month",
                "potential_cups": "cups/month",
                "purchased_cups": "cups/month",
                "monthly_revenue": "USD",
                "monthly_variable_cost": "USD",
                "monthly_fixed_cost": "USD",
                "cart_operating_profit": "USD",
                "monthly_profit": "USD",
            },
        },
    )
    model.add_input("open_days", 26, "Selling days in a month (closed Mondays)")
    model.add_input("price_per_cup", 5.25, "Menu price per cup (USD)")
    model.add_input("monthly_fixed_cost", 3_600.0, "Monthly fixed cost (USD)")
    model.add_input("rain_demand_factor", 0.75, "Demand multiplier on a rainy open day")
    model.add_distribution(
        "daily_demand_base",
        Normal(mu=60.0, sigma=10.0, lower=25.0, upper=95.0),
        description="Weather-neutral daily demand, truncated to plausible range",
    )
    model.add_distribution(
        "rainy_days",
        Binomial(n=26, p=0.22),
        description="Number of rainy open days in the month",
    )
    model.add_distribution(
        "variable_cost_per_cup",
        Triangular(left=1.35, mode=1.65, right=2.05),
        description="Contracted supplier cost per cup (USD)",
    )
    model.add_distribution(
        "spoilage_rate",
        Beta(alpha=2.0, beta=18.0, lower=0.02, upper=0.16),
        description="Share of purchased cups spoiled before sale",
    )
    model.add_formula(
        "effective_selling_days",
        "open_days - (1 - rain_demand_factor) * rainy_days",
        description="Rain-adjusted equivalent selling days",
    )
    model.add_formula(
        "potential_cups",
        "daily_demand_base * effective_selling_days",
        description="Monthly demand before capacity limits (cups)",
    )
    model.add_formula(
        "purchased_cups",
        "potential_cups / (1 - spoilage_rate)",
        description="Cups purchased to deliver potential demand after spoilage",
    )
    model.add_formula(
        "monthly_revenue",
        "potential_cups * price_per_cup",
        description="Monthly beverage revenue (USD)",
    )
    model.add_formula(
        "monthly_variable_cost",
        "purchased_cups * variable_cost_per_cup",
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
        description="Monthly operating profit (USD)",
    )
    return model


def validate_result(result) -> None:
    """Assert structural and behavioral invariants for the uncertain model."""
    assert result.nsim == DEFAULT_NSIM
    demand = result["daily_demand_base"]
    rainy = result["rainy_days"]
    spoilage = result["spoilage_rate"]
    cost = result["variable_cost_per_cup"]
    profit = result["monthly_profit"]
    assert demand.min() >= 25.0 and demand.max() <= 95.0
    assert 0 <= int(rainy.min()) and int(rainy.max()) <= 26
    assert spoilage.min() >= 0.02 and spoilage.max() <= 0.16
    assert cost.min() >= 1.35 and cost.max() <= 2.05
    assert profit.shape == (DEFAULT_NSIM,)
    assert (profit > 0).mean() > 0.5


def main() -> int:
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    result = model.run()
    validate_result(result)
    profit = result["monthly_profit"]
    print(f"Nodes: {len(model.node_names)}")
    print(f"Expected monthly profit: {profit.mean():,.2f}")
    print(
        f"Median monthly profit: {float(result.percentile('monthly_profit', 0.5)):,.2f}"
    )
    print(f"Probability of profit: {(profit > 0).mean():.1%}")
    print(f"Expected cups sold: {result['potential_cups'].mean():,.1f}")
    print(f"Expected rainy days: {result['rainy_days'].mean():.2f}")
    print(f"Model hash: {model.model_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
