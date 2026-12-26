#!/usr/bin/env python3
"""Riverbend Coffee chapter 3: capacity, lost sales and spoilage formulas."""

from __future__ import annotations

from skrisk import Beta, Binomial, Model, Normal, Triangular

DEFAULT_SEED = 42
DEFAULT_NSIM = 2_000


def build_model(seed: int = DEFAULT_SEED, nsim: int = DEFAULT_NSIM) -> Model:
    """Build the uncertain cart model with daily capacity and event formulas."""
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Flagship Riverbend Coffee tutorial model; chapter 3 adds cart "
                "capacity, served and lost sales, spoilage and event indicators."
            ),
            "authors": ["Riverbend Coffee tutorial"],
            "organization": "scikit-risk tutorials",
            "assumptions": [
                "The cart operates 26 selling days per month (closed Mondays).",
                "Weather-neutral daily demand is Normal(60, 10) truncated to [25, 95].",
                "Rainy days follow Binomial(26, 0.22); each reduces effective demand to 75%.",
                "The cart can serve at most 62 cups on each open day.",
                "Variable cost per cup is Triangular(1.35, 1.65, 2.05).",
                "Spoilage rate is Beta(2, 18) truncated to [0.02, 0.16].",
                "Purchases cover served cups grossed up for spoilage.",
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
                "daily_capacity_cups": "cups/day",
                "effective_selling_days": "days/month",
                "potential_cups": "cups/month",
                "monthly_capacity_cups": "cups/month",
                "served_cups": "cups/month",
                "lost_sales_cups": "cups/month",
                "purchased_cups": "cups/month",
                "spoilage_cups": "cups/month",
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
    model.add_input(
        "daily_capacity_cups", 62, "Maximum cups the one-cart setup can serve per day"
    )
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
        "monthly_capacity_cups",
        "daily_capacity_cups * open_days",
        description="Monthly serving capacity (cups)",
    )
    model.add_formula(
        "served_cups",
        "min(potential_cups, monthly_capacity_cups)",
        description="Cups actually served after capacity limits",
    )
    model.add_output_formula(
        "lost_sales_cups",
        "max(potential_cups - monthly_capacity_cups, 0)",
        description="Demand that cannot be served because capacity is full",
    )
    model.add_formula(
        "purchased_cups",
        "served_cups / (1 - spoilage_rate)",
        description="Cups purchased to deliver served cups after spoilage",
    )
    model.add_output_formula(
        "spoilage_cups",
        "purchased_cups - served_cups",
        description="Cups spoiled before sale",
    )
    model.add_formula(
        "monthly_revenue",
        "served_cups * price_per_cup",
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
        "is_profitable",
        "cart_operating_profit > 0",
        description="Indicator that monthly cart profit is positive",
    )
    model.add_output_formula(
        "monthly_profit",
        "cart_operating_profit",
        description="Monthly operating profit (USD)",
    )
    return model


def validate_result(result) -> None:
    """Assert capacity and formula invariants for the chapter 3 model."""
    served = result["served_cups"]
    lost = result["lost_sales_cups"]
    potential = result["potential_cups"]
    capacity = result["monthly_capacity_cups"]
    spoilage = result["spoilage_cups"]
    purchased = result["purchased_cups"]
    profit = result["monthly_profit"]
    assert served.shape == (DEFAULT_NSIM,)
    assert (served <= potential + 1e-9).all()
    assert (served <= capacity + 1e-9).all()
    assert (lost >= -1e-9).all()
    assert ((lost > 0) == (potential > capacity)).all()
    assert (spoilage >= -1e-9).all()
    assert (purchased >= served - 1e-9).all()
    assert result["is_profitable"].dtype == bool
    assert bool((result["is_profitable"] == (profit > 0)).all())
    assert profit.shape == (DEFAULT_NSIM,)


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
    print(f"Probability of profit: {result['is_profitable'].mean():.1%}")
    print(f"Expected served cups: {result['served_cups'].mean():,.1f}")
    print(f"Expected lost sales: {result['lost_sales_cups'].mean():,.1f} cups")
    print(f"Expected spoilage: {result['spoilage_cups'].mean():,.1f} cups")
    print(f"Model hash: {model.model_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
