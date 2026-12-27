#!/usr/bin/env python3
"""Consolidated Riverbend Coffee flagship reference model.

This module is the final, copy-only-as-comparison Python definition of the
Riverbend Coffee model built incrementally in tutorial chapters 1-10. It adds
report-ready metadata, citations and report settings for chapters 11-14 while
keeping the 31-node graph, fitted demand parameters, correlation group,
sampling defaults and declared strategy scenarios unchanged from chapter 10.

Usage::

    # Verify the committed YAML files match this Python definition
    uv run python examples/tutorials/coffee_cart/reference_model.py --check

    # Regenerate the canonical YAML and checkpoint copy
    uv run python examples/tutorials/coffee_cart/reference_model.py --write

    # Print model/result identity without writing files
    uv run python examples/tutorials/coffee_cart/reference_model.py
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Sequence

from skrisk import (
    Beta,
    Binomial,
    Model,
    Normal,
    Scenario,
    Triangular,
    dump_model,
    dumps_model,
    load_model,
)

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

REPO_ROOT = Path(__file__).resolve().parents[3]
FINAL_MODEL_PATH = REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"
CHECKPOINT_MODEL_PATH = (
    REPO_ROOT
    / "examples"
    / "tutorials"
    / "coffee_cart"
    / "checkpoints"
    / "step-11-yaml-cli.yaml"
)

ASSUMPTIONS = (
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
    "Derived 2024 training and 2025 holdout normalized-demand fixtures come from the synthetic sales CSV.",
    "Weather- and weekend-normalized daily demand is fitted by MLE; Normal(58.39, 9.75) wins by AIC.",
    "Fitted demand parameters are frozen from 2024 and truncated to [25, 95] cups/day.",
    "The consolidated reference default is Latin Hypercube sampling with 4,096 observations and seed 42.",
    "Declared scenarios compare the base cart, a second cart, low and premium festival quotes, and a rainier season.",
    "Shared seeds use common random numbers across scenarios; weights form a deterministic mixture.",
    "Competitor quotes are triangular multipliers of the 3,800 USD reference bid.",
    "Riverbend quotes 4,200 USD, pays 450 USD to prepare the quote, and wins only if its quote is lowest.",
    "Festival delivery cost is Triangular(1,500, 1,900, 2,500) USD when the contract is won.",
    "Monthly fixed cost is 3,600 USD and menu price is 5.25 USD per cup.",
)

CITATIONS = (
    "Riverbend Coffee synthetic teaching dataset and tutorial (2026). scikit-risk flagship tutorial.",
    "Albright, S. C., Winston, W. L., & Zappe, C. J. (2010). Data Analysis and Decision Making with Microsoft Excel (4th ed.). South-Western/Cengage Learning.",
    "James, G., Witten, D., Hastie, T., & Tibshirani, R. (2021). An Introduction to Statistical Learning (2nd ed.). Springer.",
    "Gneiting, T., & Raftery, A. E. (2007). Strictly proper scoring rules, prediction, and estimation. Journal of the American Statistical Association, 102(477), 359-378.",
    "Anderson, T. W., & Darling, D. A. (1952). Asymptotic theory of certain goodness-of-fit criteria based on stochastic processes. Annals of Mathematical Statistics, 23(2), 193-212.",
    "Artzner, P., Delbaen, F., Eber, J.-M., & Heath, D. (1999). Coherent measures of risk. Mathematical Finance, 9(3), 203-228.",
    "McNeil, A. J., Frey, R., & Embrechts, P. (2015). Quantitative Risk Management (revised ed.). Princeton University Press.",
    "Nelsen, R. B. (2006). An Introduction to Copulas (2nd ed.). Springer.",
    "Sobol, I. M. (1993). Sensitivity estimates for nonlinear mathematical models. Mathematical Modelling and Computational Experiments, 1(4), 407-414.",
    "Saltelli, A., Ratto, M., Andres, T., Campolongo, F., Cariboni, J., Gatelli, D., Saisana, M., & Tarantola, S. (2008). Global Sensitivity Analysis: The Primer. Wiley.",
    "Glasserman, P. (2004). Monte Carlo Methods in Financial Engineering. Springer.",
    "scikit-risk maintainers (2026). scikit-risk: Monte Carlo probabilistic modeling and risk analysis. https://github.com/qu4nt/scikit-risk",
)

UNITS = {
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
}

REPORT_SETTINGS = {
    "template": "report",
    "formats": ["html", "pdf", "docx"],
    "sections": [
        "cover",
        "executive_summary",
        "scope_methodology",
        "assumptions",
        "data_provenance",
        "model_dag",
        "distributions",
        "correlations",
        "convergence",
        "summary",
        "risk_metrics",
        "sensitivity",
        "scenarios",
        "figures",
        "provenance",
        "appendices",
        "bibliography",
    ],
    "include_plots": True,
    "include_manifest": True,
    "include_model_dag": True,
    "model_dag": {
        "enabled": True,
        "theme": "brand",
        "show_params": True,
        "compact": False,
        "include_validation": True,
    },
    "branding": {
        "name": "Riverbend Coffee",
        "logo_alt": "scikit-risk logo",
        "logo_width": "20%",
        "colors": {
            "primary": "#6f4e37",
            "secondary": "#c58b4e",
            "accent": "#2f4f3a",
        },
        "footer": "Riverbend Coffee flagship tutorial — generated with scikit-risk.",
        "classification": "Tutorial reference",
    },
}


def build_model(seed: int = DEFAULT_SEED, nsim: int = DEFAULT_NSIM) -> Model:
    """Build the consolidated 31-node Riverbend Coffee reference model."""
    model = Model(
        seed=seed,
        nsim=nsim,
        sampling="latin_hypercube",
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Consolidated Riverbend Coffee flagship model with fitted weather-normalized demand, correlated inputs, capacity, spoilage, festival competition, risk/sensitivity analysis and declared strategy scenarios."
            ),
            "authors": ["Riverbend Coffee tutorial", "scikit-risk maintainers"],
            "organization": "scikit-risk tutorials",
            "version": "1.0.0",
            "license": "BSD-3-Clause",
            "created": "2026-12-26",
            "updated": "2026-12-26",
            "provenance": (
                "Flagship Riverbend Coffee tutorial chapters 1-10 consolidated "
                "for reporting and reproducibility chapters 11-14; synthetic "
                "teaching data and model are distributed with scikit-risk."
            ),
            "tags": ["tutorial", "coffee", "correlations", "calibration", "scenarios"],
            "keywords": [
                "Monte Carlo simulation",
                "risk analysis",
                "coffee cart",
                "capacity",
                "reproducibility",
            ],
            "assumptions": list(ASSUMPTIONS),
            "citations": list(CITATIONS),
            "units": dict(UNITS),
        },
        report_settings=REPORT_SETTINGS,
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


def write_reference_yaml(paths: Sequence[Path] | None = None) -> tuple[Path, ...]:
    """Write canonical final model YAML to the gallery and checkpoint paths."""
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    targets = (
        tuple(paths)
        if paths is not None
        else (
            FINAL_MODEL_PATH,
            CHECKPOINT_MODEL_PATH,
        )
    )
    for target in targets:
        target.parent.mkdir(parents=True, exist_ok=True)
        dump_model(model, target)
    return targets


def check_reference_yaml() -> dict[str, object]:
    """Validate committed YAML copies against the Python reference model."""
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    expected = dumps_model(model)
    for path in (FINAL_MODEL_PATH, CHECKPOINT_MODEL_PATH):
        if not path.is_file():
            raise SystemExit(f"Missing final reference YAML: {path}")
        actual = path.read_text(encoding="utf-8")
        if actual != expected:
            raise SystemExit(f"Stale final reference YAML: {path}")
        loaded = load_model(path)
        if loaded.model_hash != model.model_hash:
            raise SystemExit(f"Model hash mismatch for {path}")
    return {
        "model": model,
        "model_hash": model.model_hash,
        "result_checksum": model.run().result_checksum,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write the canonical gallery and checkpoint YAML copies.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the committed YAML copies match this Python definition.",
    )
    args = parser.parse_args(argv)
    if args.write:
        for path in write_reference_yaml():
            print(f"Wrote {path.relative_to(REPO_ROOT).as_posix()}")
        return 0
    model = build_model()
    if args.check:
        result = check_reference_yaml()
        print(f"Model hash: {result['model_hash']}")
        print(f"Result checksum: {result['result_checksum']}")
        print("Final reference YAML copies verified")
        return 0
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    result = model.run()
    print(f"Nodes: {len(model.node_names)}")
    print(f"Model hash: {model.model_hash}")
    print(f"Result checksum: {result.result_checksum}")
    print(f"Expected total profit: {result['total_profit'].mean():,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
