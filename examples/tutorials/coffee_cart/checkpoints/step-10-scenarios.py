#!/usr/bin/env python3
"""Riverbend Coffee chapter 10: named scenarios, weights and sweeps."""

from __future__ import annotations

import numpy as np
from skrisk import Beta, Binomial, Model, Normal, Scenario, Triangular

DEFAULT_SEED = 42
DEFAULT_NSIM = 4_096

FITTED_DEMAND_MU = 58.389156731192166
FITTED_DEMAND_SIGMA = 9.753544706881303

CORRELATION_NODES = ("daily_demand_base", "rainy_days", "spoilage_rate")
CORRELATION_TARGET = (
    (1.0, -0.35, 0.15),
    (-0.35, 1.0, 0.20),
    (0.15, 0.20, 1.0),
)


def build_model(seed: int = DEFAULT_SEED, nsim: int = DEFAULT_NSIM) -> Model:
    """Build the fitted correlated model with declared strategy scenarios."""
    model = Model(
        seed=seed,
        nsim=nsim,
        sampling="latin_hypercube",
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Flagship Riverbend Coffee tutorial model; chapter 10 compares named strategies, weighted mixtures and festival quote sweeps."
            ),
            "authors": ["Riverbend Coffee tutorial"],
            "organization": "scikit-risk tutorials",
            "assumptions": [
                "The cart operates 26 selling days per month (closed Mondays).",
                "Rainy days follow Binomial(26, 0.22); each reduces effective demand to 75%.",
                "The one-cart setup can serve at most 62 cups on each open day.",
                "Variable cost per cup is Triangular(1.35, 1.65, 2.05).",
                "Spoilage rate is Beta(2, 18) truncated to [0.02, 0.16].",
                "Festival competitor count is Binomial(4, 0.50).",
                "Daily demand, rainy days and spoilage follow target Spearman correlations of -0.35, 0.15 and 0.20.",
                "Correlations use a Gaussian copula for continuous marginals and Iman-Conover rank adjustment for discrete rainy days.",
                "Correlations are unconditional and each distribution belongs to one correlation group.",
                "Training data are the 2024 synthetic open-day records; 2025 is held out for calibration evaluation.",
                "Weather- and weekend-normalized daily demand is fitted by MLE; Normal(58.39, 9.75) wins by AIC.",
                "Fitted demand parameters are frozen from 2024 and truncated to [25, 95] cups/day.",
                "The checkpoint default is Latin Hypercube sampling with 4,096 observations and seed 42.",
                "Declared scenarios compare the base cart, a second cart, low and premium festival quotes, and a rainier season.",
                "Shared seeds use common random numbers across scenarios; weights form a deterministic mixture.",
                "Competitor quotes are triangular multipliers of the 3,800 USD reference bid.",
                "Riverbend quotes 4,200 USD, pays 450 USD to prepare the quote, and wins only if its quote is lowest.",
                "Festival delivery cost is Triangular(1,500, 1,900, 2,500) USD when the contract is won.",
                "Monthly fixed cost is 3,600 USD and menu price is 5.25 USD per cup.",
            ],
            "citations": [
                "Riverbend Coffee synthetic teaching dataset and tutorial (2026).",
                "Albright, S. C., Winston, W. L., & Zappe, C. J. (2010). Data Analysis and Decision Making (4th ed.).",
                "James, G., Witten, D., Hastie, T., & Tibshirani, R. (2021). An Introduction to Statistical Learning (2nd ed.). Springer.",
                "Glasserman, P. (2004). Monte Carlo Methods in Financial Engineering. Springer.",
                "Nelsen, R. B. (2006). An Introduction to Copulas (2nd ed.). Springer.",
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
        Normal(
            mu=FITTED_DEMAND_MU,
            sigma=FITTED_DEMAND_SIGMA,
            lower=25.0,
            upper=95.0,
        ),
        description="Fitted weather-neutral daily demand, truncated to plausible range",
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
        description="Share of purchased cups spoiled before sale, correlated with demand and weather",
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
    model.set_correlations(CORRELATION_NODES, CORRELATION_TARGET)
    model.declared_scenarios = {
        "base": Scenario(
            "base",
            description="Current one-cart operation and 4,200 USD festival quote",
            weight=2.0,
        ),
        "second_cart": Scenario(
            "second_cart",
            inputs={"daily_capacity_cups": 100, "monthly_fixed_cost": 6_200.0},
            description="Open second cart: capacity 100 cups/day and fixed cost 6,200 USD",
            weight=1.0,
        ),
        "festival_low_quote": Scenario(
            "festival_low_quote",
            inputs={"festival_quote": 3_800.0},
            description="Aggressive low festival quote",
            weight=1.0,
        ),
        "festival_premium_quote": Scenario(
            "festival_premium_quote",
            inputs={"festival_quote": 4_600.0},
            description="Premium festival quote",
            weight=1.0,
        ),
        "rainy_season": Scenario(
            "rainy_season",
            distributions={"rainy_days": {"p": 0.32}},
            description="Rainier season with 32% rainy-day probability",
            weight=1.0,
        ),
    }
    return model


SWEEP_QUOTES = (3_600.0, 3_800.0, 4_000.0, 4_200.0, 4_400.0)
SWEEP_NSIM = 1_024


def validate_result(result) -> None:
    """Assert base simulation settings and finite profit values."""
    assert result.nsim == DEFAULT_NSIM
    assert result.sampling_method == "latin_hypercube"
    total = result["total_profit"]
    assert total.shape == (DEFAULT_NSIM,)
    assert np.isfinite(total).all()


def analyse_scenarios(model):
    """Compare declared strategies, weighted mixtures and quote sweeps."""
    comparison = model.run_declared_scenarios(
        confidence_levels=(0.90, 0.95),
        tail="lower",
        targets={"total_profit": 2_000.0},
        stoplight_thresholds={"total_profit": (0.0, 2_000.0)},
    )
    summary = comparison.summary_table(nodes=["total_profit"])
    risk = comparison.risk_table(nodes=["total_profit"])
    targets = comparison.target_probability_table(nodes=["total_profit"])
    stoplight = comparison.stoplight_table(nodes=["total_profit"])
    weighted = comparison.weighted_summary_table(nodes=["total_profit"])
    dominance = comparison.dominance_table("total_profit")
    expected_names = {
        "base",
        "second_cart",
        "festival_low_quote",
        "festival_premium_quote",
        "rainy_season",
    }
    assert set(comparison.scenario_names) == expected_names
    assert np.isclose(sum(comparison.normalized_weights.values()), 1.0)
    means = summary.set_index("scenario")["mean"]
    assert means["festival_low_quote"] > means["base"] > means["second_cart"]
    target_map = targets.set_index("scenario")["probability"]
    assert target_map["festival_low_quote"] > target_map["base"]
    assert target_map["base"] > target_map["second_cart"]
    red = stoplight[stoplight["band"] == "Red"].set_index("scenario")["probability"]
    assert red["second_cart"] > red["base"] > red["festival_low_quote"]
    stoplight_sums = stoplight.groupby("scenario")["probability"].sum()
    assert np.allclose(stoplight_sums.to_numpy(), 1.0)
    base_vs_second = dominance[
        (dominance["scenario_a"] == "base") & (dominance["scenario_b"] == "second_cart")
    ].iloc[0]
    assert bool(base_vs_second["first_order_a_dominates_b"]) is True
    base_vs_low = dominance[
        (dominance["scenario_a"] == "base")
        & (dominance["scenario_b"] == "festival_low_quote")
    ].iloc[0]
    assert bool(base_vs_low["first_order_a_dominates_b"]) is False
    assert bool(base_vs_low["first_order_b_dominates_a"]) is False
    assert int(weighted.iloc[0]["valid_count"]) == len(expected_names) * DEFAULT_NSIM
    assert len(risk) == len(expected_names)
    sweep = model.run_scenario_sweep(
        "festival_quote",
        SWEEP_QUOTES,
        nodes=["total_profit"],
        nsim=SWEEP_NSIM,
        tail="lower",
        targets={"total_profit": 2_000.0},
    )
    sweep_summary = sweep.summary_table(nodes=["total_profit"])
    sweep_targets = sweep.target_probability_table(nodes=["total_profit"])
    assert len(sweep_summary) == len(SWEEP_QUOTES)
    sweep_means = sweep_summary.set_index("scenario")["mean"]
    sweep_probs = sweep_targets.set_index("scenario")["probability"]
    assert sweep_means.idxmax() == "festival_quote=3800"
    assert sweep_probs.idxmax() == "festival_quote=3800"
    return (
        comparison,
        summary,
        risk,
        targets,
        stoplight,
        weighted,
        dominance,
        sweep,
        sweep_summary,
        sweep_targets,
    )


def main() -> int:
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    (
        comparison,
        summary,
        risk,
        targets,
        stoplight,
        weighted,
        dominance,
        sweep,
        sweep_summary,
        sweep_targets,
    ) = analyse_scenarios(model)
    print(f"Nodes: {len(model.node_names)}")
    print(f"Scenarios: {', '.join(comparison.scenario_names)}")
    print(
        "Weights: "
        + ", ".join(
            f"{name}={weight:.3f}"
            for name, weight in comparison.normalized_weights.items()
        )
    )
    print("Scenario summary (total_profit, USD):")
    for row in summary.itertuples(index=False):
        print(
            f"  {row.scenario}: mean={row.mean:,.2f} std={row.std:,.2f} "
            f"p05={row.p05:,.2f} p50={row.p50:,.2f} p95={row.p95:,.2f}"
        )
    print("Scenario lower-tail risk (total_profit, USD):")
    for row in risk.itertuples(index=False):
        print(
            f"  {row.scenario}: VaR90={row.var_90:,.2f} CVaR90={row.cvar_90:,.2f} "
            f"VaR95={row.var_95:,.2f} CVaR95={row.cvar_95:,.2f}"
        )
    print("Target probability P(total_profit >= 2,000 USD):")
    for row in targets.itertuples(index=False):
        print(f"  {row.scenario}: {row.probability:.1%}")
    print("Stoplight Red band probability:")
    red = stoplight[stoplight["band"] == "Red"]
    for row in red.itertuples(index=False):
        print(f"  {row.scenario}: {row.probability:.1%}")
    print(
        "Weighted mixture total_profit: "
        f"mean={float(weighted.iloc[0]['mean']):,.2f} "
        f"p05={float(weighted.iloc[0]['p05']):,.2f}"
    )
    print(
        "Dominance base vs second_cart: first-order="
        f"{bool(dominance[(dominance['scenario_a'] == 'base') & (dominance['scenario_b'] == 'second_cart')].iloc[0]['first_order_a_dominates_b'])}"
    )
    print(f"Festival quote sweep (nsim={SWEEP_NSIM}):")
    for row in sweep_summary.itertuples(index=False):
        print(
            f"  {row.scenario}: mean={row.mean:,.2f} "
            f"p05={row.p05:,.2f} p95={row.p95:,.2f}"
        )
    print("Sweep target probability P(total_profit >= 2,000 USD):")
    for row in sweep_targets.itertuples(index=False):
        print(f"  {row.scenario}: {row.probability:.1%}")
    print(f"Model hash: {model.model_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
