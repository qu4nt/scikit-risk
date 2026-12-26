#!/usr/bin/env python3
"""Riverbend Coffee chapter 4: festival contract with row-wise competition."""

from __future__ import annotations

import numpy as np
from skrisk import Beta, Binomial, Model, Normal, Triangular

DEFAULT_SEED = 42
DEFAULT_NSIM = 2_000


def build_model(seed: int = DEFAULT_SEED, nsim: int = DEFAULT_NSIM) -> Model:
    """Build the core cart plus row-wise festival contract model."""
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Flagship Riverbend Coffee tutorial model; chapter 4 adds the "
                "row-wise festival contract with ragged competitor bids."
            ),
            "authors": ["Riverbend Coffee tutorial"],
            "organization": "scikit-risk tutorials",
            "assumptions": [
                "The cart operates 26 selling days per month (closed Mondays).",
                "Weather-neutral daily demand is Normal(60, 10) truncated to [25, 95].",
                "Rainy days follow Binomial(26, 0.22); each reduces effective demand to 75%.",
                "The one-cart setup can serve at most 62 cups on each open day.",
                "Variable cost per cup is Triangular(1.35, 1.65, 2.05).",
                "Spoilage rate is Beta(2, 18) truncated to [0.02, 0.16].",
                "Festival competitor count is Binomial(4, 0.50).",
                "Competitor quotes are triangular multipliers of the 3,800 USD reference bid.",
                "Riverbend quotes 4,200 USD, pays 450 USD to prepare the quote, and wins only if its quote is lowest.",
                "Festival delivery cost is Triangular(1,500, 1,900, 2,500) USD when the contract is won.",
                "Monthly fixed cost is 3,600 USD and menu price is 5.25 USD per cup.",
            ],
            "citations": [
                "Riverbend Coffee synthetic teaching dataset and tutorial (2026).",
                "Albright, S. C., Winston, W. L., & Zappe, C. J. (2010). Data Analysis and Decision Making (4th ed.).",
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
                "festival_num_competitors": "vendors",
                "festival_competing_bids": "USD",
                "festival_quote": "USD",
                "festival_delivery_cost": "USD",
                "festival_quote_prep_cost": "USD",
                "festival_profit": "USD",
                "monthly_revenue": "USD",
                "monthly_variable_cost": "USD",
                "monthly_fixed_cost": "USD",
                "cart_operating_profit": "USD",
                "monthly_profit": "USD",
                "total_profit": "USD",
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
    model.add_input(
        "festival_quote", 4_200.0, "Riverbend Coffee festival catering quote (USD)"
    )
    model.add_input(
        "festival_base_bid",
        3_800.0,
        "Reference festival quote used to scale competitors (USD)",
    )
    model.add_input(
        "festival_competitor_multipliers",
        {"left": 0.95, "mode": 1.15, "right": 1.45},
        "Triangular multipliers for competing festival quotes",
    )
    model.add_input(
        "festival_quote_prep_cost",
        450.0,
        "Cost paid to prepare and submit the festival quote (USD)",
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
    model.add_distribution(
        "festival_num_competitors",
        Binomial(n=4, p=0.50),
        description="Number of competing festival vendors",
    )
    model.add_distribution(
        "festival_delivery_cost",
        Triangular(left=1_500.0, mode=1_900.0, right=2_500.0),
        description="Cost to deliver the festival contract if won (USD)",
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
    model.add_operation(
        "festival_competing_bids",
        "competing_bids",
        {
            "param_competitors": "festival_competitor_multipliers",
            "num_competitors": "festival_num_competitors",
            "base_bid": "festival_base_bid",
        },
        description="Ragged array of competing festival quotes per observation (USD)",
        rowwise=True,
    )
    model.add_operation(
        "festival_win",
        "beats_competing_bids",
        {
            "competing_bids": "festival_competing_bids",
            "my_bid": "festival_quote",
        },
        description="True when Riverbend's festival quote beats every competitor",
        rowwise=True,
    )
    model.add_formula(
        "festival_profit",
        "where(festival_win, festival_quote - festival_delivery_cost, 0) - festival_quote_prep_cost",
        description="Festival contribution after delivery and quote preparation costs (USD)",
    )
    model.add_output_formula(
        "monthly_profit",
        "cart_operating_profit",
        description="Monthly cart operating profit excluding festival contract (USD)",
    )
    model.add_output_formula(
        "total_profit",
        "cart_operating_profit + festival_profit",
        description="Combined monthly cart and festival profit (USD)",
    )
    return model


def validate_result(result) -> None:
    """Assert row-wise festival invariants for the chapter 4 model."""
    bids = result["festival_competing_bids"]
    counts = result["festival_num_competitors"]
    win = result["festival_win"]
    festival_profit = result["festival_profit"]
    total_profit = result["total_profit"]
    monthly_profit = result["monthly_profit"]
    assert bids.dtype == object
    assert win.dtype == bool
    assert np.array_equal(np.array([len(item) for item in bids]), counts)
    assert counts.min() >= 0 and counts.max() <= 4
    assert (festival_profit >= -450.0 - 1e-9).all()
    assert (festival_profit <= 4_200.0 - 1_500.0 - 450.0 + 1e-9).all()
    assert np.allclose(total_profit, monthly_profit + festival_profit)
    assert win.mean() > 0.2 and win.mean() < 0.95


def main() -> int:
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    result = model.run()
    validate_result(result)
    total = result["total_profit"]
    print(f"Nodes: {len(model.node_names)}")
    print(f"Expected monthly cart profit: {result['monthly_profit'].mean():,.2f}")
    print(f"Festival win probability: {result['festival_win'].mean():.1%}")
    print(f"Expected festival contribution: {result['festival_profit'].mean():,.2f}")
    print(f"Expected total profit: {total.mean():,.2f}")
    print(f"P(total profit > 0): {(total > 0).mean():.1%}")
    print(f"Model hash: {model.model_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
