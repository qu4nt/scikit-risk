#!/usr/bin/env python3
"""Riverbend Coffee chapter 7: fitting, calibration and holdout checks."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from skrisk import (
    Beta,
    Binomial,
    Empirical,
    Histogram,
    Model,
    Normal,
    Triangular,
    compare_simulated_observed,
    fit_distributions,
    load_csv,
)

DEFAULT_SEED = 42
DEFAULT_NSIM = 4_096

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
DATA_PATH = DATA_DIR / "riverbend_sales.csv"
TRAIN_PATH = DATA_DIR / "riverbend_demand_train_2024.csv"
HOLDOUT_PATH = DATA_DIR / "riverbend_demand_holdout_2025.csv"
FIT_CANDIDATES = ("normal", "lognormal", "gamma", "weibull", "triangular")

FITTED_DEMAND_MU = 58.389156731192166
FITTED_DEMAND_SIGMA = 9.753544706881303

CORRELATION_NODES = ("daily_demand_base", "rainy_days", "spoilage_rate")
CORRELATION_TARGET = (
    (1.0, -0.35, 0.15),
    (-0.35, 1.0, 0.20),
    (0.15, 0.20, 1.0),
)


def build_model(seed: int = DEFAULT_SEED, nsim: int = DEFAULT_NSIM) -> Model:
    """Build the correlated model with demand parameters fitted to 2024 history."""
    model = Model(
        seed=seed,
        nsim=nsim,
        sampling="latin_hypercube",
        metadata={
            "name": "riverbend-coffee",
            "title": "Riverbend Coffee: second cart and festival contract",
            "description": (
                "Flagship Riverbend Coffee tutorial model; chapter 7 fits daily demand to 2024 synthetic history and evaluates 2025 holdout calibration."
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
                "Derived 2024 training and 2025 holdout normalized-demand fixtures come from the synthetic sales CSV.",
                "Weather- and weekend-normalized daily demand is fitted by MLE; Normal(58.39, 9.75) wins by AIC.",
                "Fitted demand parameters are frozen from 2024 and truncated to [25, 95] cups/day.",
                "The checkpoint default is Latin Hypercube sampling with 4,096 observations and seed 42.",
                "Competitor quotes are triangular multipliers of the 3,800 USD reference bid.",
                "Riverbend quotes 4,200 USD, pays 450 USD to prepare the quote, and wins only if its quote is lowest.",
                "Festival delivery cost is Triangular(1,500, 1,900, 2,500) USD when the contract is won.",
                "Monthly fixed cost is 3,600 USD and menu price is 5.25 USD per cup.",
            ],
            "citations": [
                "Riverbend Coffee synthetic teaching dataset and tutorial (2026).",
                "Albright, S. C., Winston, W. L., & Zappe, C. J. (2010). Data Analysis and Decision Making (4th ed.).",
                "James, G., Witten, D., Hastie, T., & Tibshirani, R. (2021). An Introduction to Statistical Learning (2nd ed.). Springer.",
                "Gneiting, T., & Raftery, A. E. (2007). Strictly proper scoring rules, prediction, and estimation. Journal of the American Statistical Association, 102(477), 359-378.",
                "Anderson, T. W., & Darling, D. A. (1952). Asymptotic theory of certain goodness-of-fit criteria based on stochastic processes. Annals of Mathematical Statistics, 23(2), 193-212.",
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


def load_history() -> tuple[object, np.ndarray, np.ndarray]:
    """Load the synthetic source CSV and the derived train/holdout fixtures."""
    loaded = load_csv(
        DATA_PATH,
        required_columns=("date", "cups_sold", "weather", "is_weekend"),
    )
    assert loaded.rows == 626
    train_loaded = load_csv(
        TRAIN_PATH,
        required_columns=("date", "normalized_cups"),
    )
    holdout_loaded = load_csv(
        HOLDOUT_PATH,
        required_columns=("date", "normalized_cups"),
    )
    assert train_loaded.rows == 313 and holdout_loaded.rows == 313
    train_dates = train_loaded.data["date"].astype(str)
    holdout_dates = holdout_loaded.data["date"].astype(str)
    assert str(train_dates.min()).startswith("2024-")
    assert str(train_dates.max()) <= "2024-12-31"
    assert str(holdout_dates.min()) >= "2025-01-01"
    assert str(holdout_dates.max()).startswith("2025-")
    train = np.asarray(
        train_loaded.column_values("normalized_cups"),
        dtype=float,
    )
    holdout = np.asarray(
        holdout_loaded.column_values("normalized_cups"),
        dtype=float,
    )
    return loaded, train, holdout


def fit_demand(train: np.ndarray):
    """Fit candidate distributions and verify the frozen checkpoint constants."""
    results = fit_distributions(
        train,
        candidates=FIT_CANDIDATES,
        method="mle",
        n_mc_samples=99,
        seed=DEFAULT_SEED,
    )
    best = results.best
    assert best.distribution == "normal"
    assert abs(float(best.parameters["mu"]) - FITTED_DEMAND_MU) < 1e-6
    assert abs(float(best.parameters["sigma"]) - FITTED_DEMAND_SIGMA) < 1e-6
    assert results[0].aic < results[1].aic
    moments = fit_distributions(
        train,
        candidates=("normal",),
        method="moments",
        n_mc_samples=0,
        seed=DEFAULT_SEED,
    ).best
    assert abs(float(moments.parameters["mu"]) - FITTED_DEMAND_MU) < 1e-6
    assert abs(float(moments.parameters["sigma"]) - FITTED_DEMAND_SIGMA) < 1e-6
    return results, moments


def build_empirical_alternatives(train: np.ndarray):
    """Construct empirical and quantile-histogram alternatives from training data."""
    empirical = Empirical(samples=tuple(float(value) for value in train))
    edges = np.unique(np.quantile(train, np.linspace(0.0, 1.0, 11)))
    counts, _ = np.histogram(train, bins=edges)
    probabilities = counts / counts.sum()
    histogram = Histogram(
        bin_edges=tuple(float(value) for value in edges),
        probabilities=tuple(float(value) for value in probabilities),
    )
    return empirical, histogram


def validate_result(result) -> None:
    """Assert fitted-model settings, correlation diagnostics and finite profit."""
    assert result.nsim == DEFAULT_NSIM
    assert result.sampling_method == "latin_hypercube"
    groups = result.correlation_diagnostics.get("groups") or []
    assert len(groups) == 1
    assert float(groups[0]["max_abs_error"]) < 0.05
    total = result["total_profit"]
    assert total.shape == (DEFAULT_NSIM,)
    assert np.isfinite(total).all()


def main() -> int:
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    loaded, train, holdout = load_history()
    fit_results, moments = fit_demand(train)
    best = fit_results.best
    result = model.run()
    validate_result(result)
    simulated = result["daily_demand_base"]
    train_comparison = compare_simulated_observed(
        simulated,
        train,
        name="daily_demand_base",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    holdout_comparison = compare_simulated_observed(
        simulated,
        holdout,
        name="daily_demand_base",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    assert train_comparison.passed is True
    assert holdout_comparison.passed is True
    assert holdout_comparison.ks_passed is True
    assert holdout_comparison.anderson_darling_passed is True
    assert holdout_comparison.pit_uniformity_passed is True
    assert holdout_comparison.calibration_passed is True
    assert holdout_comparison.crps is not None
    assert holdout_comparison.log_score is not None
    empirical, histogram = build_empirical_alternatives(train)
    rng = np.random.default_rng(DEFAULT_SEED)
    empirical_comparison = compare_simulated_observed(
        empirical.sample(rng, DEFAULT_NSIM),
        holdout,
        name="empirical_demand",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    histogram_comparison = compare_simulated_observed(
        histogram.sample(rng, DEFAULT_NSIM),
        holdout,
        name="histogram_demand",
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    assert empirical_comparison.crps is not None
    assert histogram_comparison.crps is not None
    assert empirical_comparison.out_of_support_count >= 1
    assert histogram_comparison.out_of_support_count >= 1
    print(f"Nodes: {len(model.node_names)}")
    print(f"Data rows: {loaded.rows} file_hash={loaded.file_hash}")
    print(
        "Normalized daily demand: "
        f"train n={len(train)} mean={train.mean():.2f} std={train.std(ddof=1):.2f}; "
        f"holdout n={len(holdout)} mean={holdout.mean():.2f} std={holdout.std(ddof=1):.2f}"
    )
    print(
        f"Best fit: {best.distribution} mu={best.parameters['mu']:.6f} "
        f"sigma={best.parameters['sigma']:.6f} AIC={best.aic:.2f} BIC={best.bic:.2f}"
    )
    print(
        f"Moments normal: mu={moments.parameters['mu']:.6f} "
        f"sigma={moments.parameters['sigma']:.6f}"
    )
    print(
        "Calibration: "
        f"train passed={train_comparison.passed} CRPS={train_comparison.crps:.3f}; "
        f"holdout passed={holdout_comparison.passed} KS p={holdout_comparison.ks_pvalue:.3f} "
        f"AD p={holdout_comparison.anderson_darling_pvalue:.3f} "
        f"calibration_error={holdout_comparison.calibration_max_abs_deviation:.3f} "
        f"CRPS={holdout_comparison.crps:.3f}"
    )
    print(
        "Alternatives on holdout: "
        f"empirical CRPS={empirical_comparison.crps:.3f} out_of_support={empirical_comparison.out_of_support_count}; "
        f"histogram CRPS={histogram_comparison.crps:.3f} out_of_support={histogram_comparison.out_of_support_count}"
    )
    print(f"Expected total profit: {result['total_profit'].mean():,.2f}")
    print(f"P(total profit > 0): {(result['total_profit'] > 0).mean():.1%}")
    print(f"Model hash: {model.model_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
