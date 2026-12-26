#!/usr/bin/env python3
"""Riverbend Coffee chapter 9: local and global sensitivity analysis."""

from __future__ import annotations

import numpy as np
from skrisk import Beta, Binomial, Model, Normal, Triangular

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
    """Build the fitted correlated model for local and global driver analysis."""
    model = Model(
        seed=seed,
        nsim=nsim,
        sampling="latin_hypercube",
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Flagship Riverbend Coffee tutorial model; chapter 9 ranks local drivers, tornado swings and global Sobol sensitivity indices."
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
                "Local sensitivity uses stored simulation samples; global Sobol uses a 256-row Saltelli base design.",
                "Sobol warnings document that declared correlations and row-wise injected RNG streams violate its ideal assumptions.",
                "Competitor quotes are triangular multipliers of the 3,800 USD reference bid.",
                "Riverbend quotes 4,200 USD, pays 450 USD to prepare the quote, and wins only if its quote is lowest.",
                "Festival delivery cost is Triangular(1,500, 1,900, 2,500) USD when the contract is won.",
                "Monthly fixed cost is 3,600 USD and menu price is 5.25 USD per cup.",
            ],
            "citations": [
                "Riverbend Coffee synthetic teaching dataset and tutorial (2026).",
                "Albright, S. C., Winston, W. L., & Zappe, C. J. (2010). Data Analysis and Decision Making (4th ed.).",
                "James, G., Witten, D., Hastie, T., & Tibshirani, R. (2021). An Introduction to Statistical Learning (2nd ed.). Springer.",
                "Sobol, I. M. (1993). Sensitivity estimates for nonlinear mathematical models. Mathematical Modelling and Computational Experiments, 1(4), 407-414.",
                "Saltelli, A., Ratto, M., Andres, T., Campolongo, F., Cariboni, J., Gatelli, D., Saisana, M., & Tarantola, S. (2008). Global Sensitivity Analysis: The Primer. Wiley.",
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
    return model


def validate_result(result) -> None:
    """Assert base simulation settings and finite profit values."""
    assert result.nsim == DEFAULT_NSIM
    assert result.sampling_method == "latin_hypercube"
    total = result["total_profit"]
    assert total.shape == (DEFAULT_NSIM,)
    assert np.isfinite(total).all()


def analyse_sensitivity(model):
    """Compute local sensitivity, tornado swings and global Sobol indices."""
    result = model.run()
    validate_result(result)
    local = result.sensitivity("total_profit")
    frame = local.to_dataframe()
    assert len(frame) == 6
    assert frame["spearman"].notna().all()
    assert np.isfinite(frame["contribution_to_variance"].dropna()).all()
    top_local = (
        frame.assign(abs_spearman=frame["spearman"].abs())
        .sort_values("abs_spearman", ascending=False)
        .iloc[0]["factor"]
    )
    assert top_local == "daily_demand_base"
    tornado = result.tornado_data("total_profit", quantiles=(0.10, 0.90))
    tornado_frame = tornado.to_dataframe()
    assert len(tornado_frame) == 6
    assert tornado_frame["factor"].iloc[0] == "daily_demand_base"
    assert tornado_frame["absolute_swing"].is_monotonic_decreasing
    sobol = model.sobol_indices(
        "total_profit",
        nsim=256,
        seed=DEFAULT_SEED,
        n_bootstrap=100,
    )
    assert sobol.output == "total_profit"
    assert len(sobol.factors) == 6
    assert sobol.n_evaluations == 256 * (len(sobol.factors) + 2)
    assert any("correlated" in warning.lower() for warning in sobol.warnings)
    assert any("row-wise" in warning.lower() for warning in sobol.warnings)
    sobol_frame = sobol.to_dataframe()
    assert np.isfinite(sobol_frame["first_order"].astype(float)).all()
    assert np.isfinite(sobol_frame["total_effect"].astype(float)).all()
    top_two = set(sobol.ranking("total_effect")[:2])
    assert top_two == {"festival_num_competitors", "daily_demand_base"}
    return result, local, tornado, sobol


def main() -> int:
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    result, local, tornado, sobol = analyse_sensitivity(model)
    local_frame = local.to_dataframe().sort_values(
        "spearman", key=lambda values: values.abs(), ascending=False
    )
    print(f"Nodes: {len(model.node_names)}")
    print("Local sensitivity ranking (absolute Spearman):")
    for row in local_frame.itertuples(index=False):
        print(
            f"  {row.factor}: spearman={row.spearman:.3f} "
            f"pearson={row.pearson:.3f} src={row.src:.3f} "
            f"variance_contribution={row.contribution_to_variance:.3f}"
        )
    print("Tornado swings (90% vs 10% factor quantiles):")
    for row in tornado.to_dataframe().itertuples(index=False):
        print(
            f"  {row.factor}: low={row.output_low:,.2f} "
            f"high={row.output_high:,.2f} swing={row.swing:,.2f}"
        )
    print(
        f"Global Sobol: nsim={sobol.nsim} base rows, "
        f"{sobol.n_evaluations} model evaluations"
    )
    for row in sobol.to_dataframe().itertuples(index=False):
        print(
            f"  {row.factor}: S1={row.first_order:.3f} "
            f"ST={row.total_effect:.3f} interaction={row.interaction_effect:.3f}"
        )
    print("Sobol warnings:")
    for warning in sobol.warnings:
        print(f"  - {warning}")
    print(f"Expected total profit: {result['total_profit'].mean():,.2f}")
    print(f"Model hash: {model.model_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
