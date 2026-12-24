"""Selling Condos at Blackstone Development (textbook section 16.9) model.

Source
------
S. Christian Albright, Wayne L. Winston, and Christopher J. Zappe (2010),
*Data Analysis and Decision Making with Microsoft Excel*, 4th edition,
South-Western/Cengage Learning, Example 16.9, "Marketing and Selling Condos,"
section 16.4.2, page 1030; model and output figures 16.34-16.38,
pages 1031-1034 (workbook ``Selling Condos.xlsx``).

Model assumptions
-----------------
- Blackstone Development has 120 condos to sell, each priced at $300,000.
- Pletcher Marketing receives a 10% commission ($30,000) per condo sale.
- Pletcher pays $800 per unsold condo per month in marketing and maintenance
  costs, based on the number still unsold at the end of each month.
- Pletcher receives a $200,000 bonus at the end of year 1 if at least half of
  the condos (60) have been sold by then, and an extra $500,000 bonus at the
  end of year 2 if all 120 condos have been sold by then.
- Monthly demand for condos is independent Poisson with mean 5. Sales in a
  month are the minimum of demand and the condos remaining. The simulation
  runs for 40 months; in practice all condos are almost surely sold by then.
- Cash flows are discounted monthly at 0.8% to compute NPV. Following the
  textbook workbook, monthly net cash flows (including bonuses) are recorded
  only for months that begin with unsold condos; the total bonus output still
  records any bonus earned even if the condos sold out earlier.

Run headless with ``uv run python examples/selling_condos.py``. Pass
``--output-dir DIR`` to write an explicit summary plot there; no files are
written unless an output directory is requested.
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from skrisk import Model

DEFAULT_SEED = 42
DEFAULT_NSIM = 5_000
DEFAULT_CONDOS_TO_SELL = 120
DEFAULT_CONDO_PRICE = 300_000.0
DEFAULT_COMMISSION_RATE = 0.10
DEFAULT_MONTHLY_MARKETING_MAINTENANCE_COST = 800.0
DEFAULT_YEAR1_BONUS = 200_000.0
DEFAULT_YEAR2_BONUS = 500_000.0
DEFAULT_MONTHLY_DISCOUNT_RATE = 0.008
DEFAULT_MEAN_MONTHLY_DEMAND = 5.0
DEFAULT_HORIZON_MONTHS = 40


def _positive_integer(value, name: str) -> int:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be a positive integer.")
    integer = int(number)
    if integer != number:
        raise ValueError(f"{name} must be a positive integer.")
    return integer


def _finite_nonnegative(value, name: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number < 0.0:
        raise ValueError(f"{name} must be a non-negative finite number.")
    return number


def draw_monthly_demands(mean_monthly_demand, horizon_months, rng):
    """Draw independent Poisson monthly condo demands for one observation."""
    mean = _finite_nonnegative(mean_monthly_demand, "mean_monthly_demand")
    horizon = _positive_integer(horizon_months, "horizon_months")
    return rng.poisson(lam=mean, size=horizon).astype(int)


def simulate_condo_cash_flows(
    monthly_demands,
    condos_to_sell,
    commission_per_sale,
    monthly_marketing_maintenance_cost,
    bonus_if_half_sold_year1,
    extra_bonus_if_all_sold_year2,
    monthly_discount_rate,
    year1_sales_threshold,
):
    """Compute sales, bonuses and discounted cash flows for one path."""
    condos = _positive_integer(condos_to_sell, "condos_to_sell")
    commission = _finite_nonnegative(commission_per_sale, "commission_per_sale")
    maintenance_cost = _finite_nonnegative(
        monthly_marketing_maintenance_cost,
        "monthly_marketing_maintenance_cost",
    )
    year1_bonus_value = _finite_nonnegative(
        bonus_if_half_sold_year1,
        "bonus_if_half_sold_year1",
    )
    year2_bonus_value = _finite_nonnegative(
        extra_bonus_if_all_sold_year2,
        "extra_bonus_if_all_sold_year2",
    )
    rate = float(monthly_discount_rate)
    if not math.isfinite(rate) or rate <= -1.0:
        raise ValueError("monthly_discount_rate must be finite and greater than -1.")
    threshold = float(year1_sales_threshold)
    demands = np.asarray(monthly_demands, dtype=int)
    if demands.ndim != 1 or demands.size == 0:
        raise ValueError("monthly_demands must be a non-empty one-dimensional array.")
    if (demands < 0).any():
        raise ValueError("monthly_demands must be non-negative.")

    remaining = condos
    cumulative_sold = 0
    months_to_sell_out = 0
    year1_bonus = 0.0
    year2_bonus = 0.0
    npv_operations = 0.0
    npv_bonuses = 0.0
    total_commission = 0.0
    total_maintenance_cost = 0.0

    for month, demand in enumerate(demands, start=1):
        active = remaining > 0
        operating_cash_flow = 0.0
        if active:
            sold = min(remaining, int(demand))
            remaining -= sold
            cumulative_sold += sold
            months_to_sell_out += 1
            maintenance = maintenance_cost * remaining
            sales_commission = commission * sold
            total_commission += sales_commission
            total_maintenance_cost += maintenance
            operating_cash_flow = sales_commission - maintenance

        if month == 12 and cumulative_sold >= threshold:
            year1_bonus = year1_bonus_value
        if month == 24 and cumulative_sold == condos:
            year2_bonus = year2_bonus_value

        if active:
            bonus_this_month = 0.0
            if month == 12:
                bonus_this_month += year1_bonus
            if month == 24:
                bonus_this_month += year2_bonus
            discount_factor = (1.0 + rate) ** month
            npv_operations += operating_cash_flow / discount_factor
            npv_bonuses += bonus_this_month / discount_factor

    return {
        "months_to_sell_out": months_to_sell_out,
        "year1_bonus": year1_bonus,
        "year2_bonus": year2_bonus,
        "total_bonus": year1_bonus + year2_bonus,
        "npv_operations": npv_operations,
        "npv_bonuses": npv_bonuses,
        "npv": npv_operations + npv_bonuses,
        "total_commission": total_commission,
        "total_maintenance_cost": total_maintenance_cost,
        "unsold_condos": remaining,
    }


def extract_months_to_sell_out(paths):
    """Extract months to sell out from an array of simulated path mappings."""
    return np.asarray(
        [item["months_to_sell_out"] for item in paths],
        dtype=int,
    )


def extract_year1_bonus(paths):
    """Extract year-1 bonus values from simulated path mappings."""
    return np.asarray([item["year1_bonus"] for item in paths], dtype=float)


def extract_year2_bonus(paths):
    """Extract year-2 bonus values from simulated path mappings."""
    return np.asarray([item["year2_bonus"] for item in paths], dtype=float)


def extract_npv_operations(paths):
    """Extract operating-cash-flow NPV values from simulated path mappings."""
    return np.asarray([item["npv_operations"] for item in paths], dtype=float)


def extract_npv_bonuses(paths):
    """Extract bonus NPV values from simulated path mappings."""
    return np.asarray([item["npv_bonuses"] for item in paths], dtype=float)


def run_deterministic_case(
    condos_to_sell=DEFAULT_CONDOS_TO_SELL,
    condo_price=DEFAULT_CONDO_PRICE,
    commission_rate=DEFAULT_COMMISSION_RATE,
    monthly_marketing_maintenance_cost=DEFAULT_MONTHLY_MARKETING_MAINTENANCE_COST,
    bonus_if_half_sold_year1=DEFAULT_YEAR1_BONUS,
    extra_bonus_if_all_sold_year2=DEFAULT_YEAR2_BONUS,
    monthly_discount_rate=DEFAULT_MONTHLY_DISCOUNT_RATE,
    mean_monthly_demand=DEFAULT_MEAN_MONTHLY_DEMAND,
    horizon_months=DEFAULT_HORIZON_MONTHS,
):
    """Evaluate the deterministic model with exactly five sales per month."""
    horizon = _positive_integer(horizon_months, "horizon_months")
    sales_per_month = _positive_integer(mean_monthly_demand, "mean_monthly_demand")
    demands = np.full(horizon, sales_per_month, dtype=int)
    commission_per_sale = float(condo_price) * float(commission_rate)
    return simulate_condo_cash_flows(
        monthly_demands=demands,
        condos_to_sell=condos_to_sell,
        commission_per_sale=commission_per_sale,
        monthly_marketing_maintenance_cost=monthly_marketing_maintenance_cost,
        bonus_if_half_sold_year1=bonus_if_half_sold_year1,
        extra_bonus_if_all_sold_year2=extra_bonus_if_all_sold_year2,
        monthly_discount_rate=monthly_discount_rate,
        year1_sales_threshold=float(condos_to_sell) / 2.0,
    )


def build_model(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    *,
    mean_monthly_demand=DEFAULT_MEAN_MONTHLY_DEMAND,
    horizon_months=DEFAULT_HORIZON_MONTHS,
    workers: int = 1,
):
    """Build the Selling Condos model using the v2 Model API."""
    model = Model(
        seed=seed,
        nsim=nsim,
        workers=workers,
        metadata={
            "name": "selling-condos-blackstone",
            "description": (
                "Selling Condos at Blackstone Development (Albright, "
                "Winston & Zappe, 4th ed., Example 16.9): Poisson monthly "
                "sales, all-or-nothing bonuses and discounted cash flows"
            ),
        },
    )
    model.add_input(
        "condos_to_sell",
        DEFAULT_CONDOS_TO_SELL,
        "Number of condos available to sell",
    )
    model.add_input(
        "condo_price",
        DEFAULT_CONDO_PRICE,
        "Price per condo",
    )
    model.add_input(
        "commission_rate",
        DEFAULT_COMMISSION_RATE,
        "Commission rate per condo sale",
    )
    model.add_input(
        "monthly_marketing_maintenance_cost",
        DEFAULT_MONTHLY_MARKETING_MAINTENANCE_COST,
        "Monthly marketing and maintenance cost per unsold condo",
    )
    model.add_input(
        "bonus_if_half_sold_year1",
        DEFAULT_YEAR1_BONUS,
        "Bonus at end of year 1 if at least half are sold",
    )
    model.add_input(
        "extra_bonus_if_all_sold_year2",
        DEFAULT_YEAR2_BONUS,
        "Extra bonus at end of year 2 if all condos are sold",
    )
    model.add_input(
        "monthly_discount_rate",
        DEFAULT_MONTHLY_DISCOUNT_RATE,
        "Monthly discount rate for cash flows",
    )
    model.add_input(
        "mean_monthly_demand",
        float(mean_monthly_demand),
        "Mean monthly Poisson demand for condos",
    )
    model.add_input(
        "horizon_months",
        int(horizon_months),
        "Number of months simulated",
    )
    model.add_formula(
        "commission_per_sale",
        "condo_price * commission_rate",
        description="Commission received per condo sale",
    )
    model.add_formula(
        "year1_sales_threshold",
        "condos_to_sell / 2",
        description="Sales needed by month 12 for the first bonus",
    )
    model.add_operation(
        "monthly_demands",
        draw_monthly_demands,
        {
            "mean_monthly_demand": "mean_monthly_demand",
            "horizon_months": "horizon_months",
        },
        "Independent Poisson monthly demand draws",
        rowwise=True,
    )
    model.add_operation(
        "condo_path",
        simulate_condo_cash_flows,
        {
            "monthly_demands": "monthly_demands",
            "condos_to_sell": "condos_to_sell",
            "commission_per_sale": "commission_per_sale",
            "monthly_marketing_maintenance_cost": (
                "monthly_marketing_maintenance_cost"
            ),
            "bonus_if_half_sold_year1": "bonus_if_half_sold_year1",
            "extra_bonus_if_all_sold_year2": "extra_bonus_if_all_sold_year2",
            "monthly_discount_rate": "monthly_discount_rate",
            "year1_sales_threshold": "year1_sales_threshold",
        },
        "Condo sales, bonuses and discounted cash flows for one path",
        rowwise=True,
    )
    model.add_output(
        "months_to_sell_out",
        extract_months_to_sell_out,
        ("condo_path",),
        description="Number of months required to sell all condos",
    )
    model.add_operation(
        "year1_bonus",
        extract_year1_bonus,
        ("condo_path",),
        description="Bonus received at the end of year 1",
    )
    model.add_operation(
        "year2_bonus",
        extract_year2_bonus,
        ("condo_path",),
        description="Bonus received at the end of year 2",
    )
    model.add_operation(
        "npv_operations",
        extract_npv_operations,
        ("condo_path",),
        description="NPV of sales commissions minus maintenance costs",
    )
    model.add_operation(
        "npv_bonuses",
        extract_npv_bonuses,
        ("condo_path",),
        description="NPV of bonuses received",
    )
    model.add_output_formula(
        "total_bonus",
        "year1_bonus + year2_bonus",
        description="Total bonus earned across both years",
    )
    model.add_output_formula(
        "npv",
        "npv_operations + npv_bonuses",
        description="NPV of all cash flows including bonuses",
    )
    return model


def validate_result(result) -> None:
    """Assert expected structural and behavioral properties of a run."""
    months = np.asarray(result["months_to_sell_out"])
    total_bonus = np.asarray(result["total_bonus"], dtype=float)
    year1_bonus = np.asarray(result["year1_bonus"], dtype=float)
    year2_bonus = np.asarray(result["year2_bonus"], dtype=float)
    npv = np.asarray(result["npv"], dtype=float)
    npv_operations = np.asarray(result["npv_operations"], dtype=float)
    npv_bonuses = np.asarray(result["npv_bonuses"], dtype=float)
    demand_paths = result["monthly_demands"]
    path_records = result["condo_path"]
    horizon = int(result["horizon_months"])
    bonus1 = float(result["bonus_if_half_sold_year1"])
    bonus2 = float(result["extra_bonus_if_all_sold_year2"])
    allowed_bonuses = np.asarray(
        [0.0, bonus1, bonus2, bonus1 + bonus2],
        dtype=float,
    )

    assert months.shape == (result.nsim,)
    assert np.issubdtype(months.dtype, np.integer)
    assert ((months >= 1) & (months <= horizon)).all()
    assert total_bonus.shape == (result.nsim,)
    assert npv.shape == (result.nsim,)
    assert np.isfinite(total_bonus).all()
    assert np.isfinite(npv).all()
    assert np.isfinite(npv_operations).all()
    assert np.isfinite(npv_bonuses).all()
    assert np.isin(year1_bonus, [0.0, bonus1]).all()
    assert np.isin(year2_bonus, [0.0, bonus2]).all()
    assert np.allclose(total_bonus, year1_bonus + year2_bonus)
    assert np.allclose(npv, npv_operations + npv_bonuses)
    distances = np.abs(total_bonus[:, None] - allowed_bonuses[None, :])
    assert (distances.min(axis=1) < 1e-9).all()
    assert demand_paths.shape == (result.nsim,)
    assert demand_paths.dtype == object
    for row in demand_paths:
        demands = np.asarray(row)
        assert demands.shape == (horizon,)
        assert (demands >= 0).all()
    assert path_records.shape == (result.nsim,)
    assert path_records.dtype == object
    assert all(item["unsold_condos"] >= 0 for item in path_records)
    assert math.isclose(
        float(result["commission_per_sale"]),
        float(result["condo_price"]) * float(result["commission_rate"]),
        rel_tol=0.0,
        abs_tol=1e-9,
    )
    assert math.isclose(
        float(result["year1_sales_threshold"]),
        float(result["condos_to_sell"]) / 2.0,
        rel_tol=0.0,
        abs_tol=1e-9,
    )


def plot_result(result, output_dir: str | Path) -> Path:
    """Save a three-panel summary plot to an explicit output directory."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory = Path(output_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "selling_condos_summary.png"
    figure, axes = plt.subplots(1, 3, figsize=(15, 4))
    result.bar(
        "months_to_sell_out",
        ax=axes[0],
        density=True,
        title="Months to sell out",
        xlabel="Months",
        ylabel="Probability",
    )
    result.bar(
        "total_bonus",
        ax=axes[1],
        density=True,
        title="Total bonus received",
        xlabel="Bonus ($)",
        ylabel="Probability",
    )
    result.histogram(
        "npv",
        ax=axes[2],
        bins=40,
        title="NPV of cash flows",
        xlabel="NPV ($)",
        ylabel="Frequency",
        show_mean=True,
        show_median=True,
    )
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def run_example(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    output_dir=None,
    *,
    mean_monthly_demand=DEFAULT_MEAN_MONTHLY_DEMAND,
    horizon_months=DEFAULT_HORIZON_MONTHS,
):
    """Build, validate and run the example; optionally write an explicit plot."""
    result = build_model(
        seed=seed,
        nsim=nsim,
        mean_monthly_demand=mean_monthly_demand,
        horizon_months=horizon_months,
    ).run()
    validate_result(result)
    if output_dir is not None:
        plot_result(result, output_dir)
    return result


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--nsim", type=int, default=DEFAULT_NSIM)
    parser.add_argument(
        "--mean-demand",
        type=float,
        default=DEFAULT_MEAN_MONTHLY_DEMAND,
    )
    parser.add_argument(
        "--horizon",
        type=int,
        default=DEFAULT_HORIZON_MONTHS,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional explicit directory for saving the summary plot.",
    )
    args = parser.parse_args(argv)
    deterministic = run_deterministic_case(
        mean_monthly_demand=args.mean_demand,
        horizon_months=args.horizon,
    )
    result = run_example(
        seed=args.seed,
        nsim=args.nsim,
        output_dir=args.output_dir,
        mean_monthly_demand=args.mean_demand,
        horizon_months=args.horizon,
    )
    months = np.asarray(result["months_to_sell_out"], dtype=int)
    npv = np.asarray(result["npv"], dtype=float)
    total_bonus = np.asarray(result["total_bonus"], dtype=float)
    risk = result.risk_metrics(
        nodes=["npv"],
        confidence_levels=(0.95,),
        tail="lower",
    )["npv"]
    maximum_bonus = float(result["bonus_if_half_sold_year1"]) + float(
        result["extra_bonus_if_all_sold_year2"]
    )
    print("Deterministic benchmark (5 sales per month):")
    print(f"  Months to sell out: {deterministic['months_to_sell_out']}")
    print(f"  Total bonus: ${deterministic['total_bonus']:,.0f}")
    print(f"  NPV: ${deterministic['npv']:,.0f}")
    print("Simulation with Poisson monthly demand:")
    print(f"  Expected NPV: ${npv.mean():,.0f}")
    print(f"  Median NPV: ${np.median(npv):,.0f}")
    print(f"  5th percentile NPV: ${np.quantile(npv, 0.05):,.0f}")
    print(f"  95% lower-tail VaR (NPV): ${risk.var_at(0.95):,.0f}")
    print(f"  95% lower-tail expected shortfall: ${risk.cvar_at(0.95):,.0f}")
    print(f"  Mean months to sell out: {months.mean():.1f}")
    print(
        "  Probability of selling out by month 24: "
        f"{result.cdf('months_to_sell_out', 24.0):.1%}"
    )
    print(
        "  Probability of receiving both bonuses: "
        f"{result.probability_of_target('total_bonus', maximum_bonus):.1%}"
    )
    print("  Bonus outcome probabilities:")
    bonus_values = (
        0.0,
        float(result["bonus_if_half_sold_year1"]),
        float(result["extra_bonus_if_all_sold_year2"]),
        maximum_bonus,
    )
    for bonus in bonus_values:
        probability = float(np.mean(np.isclose(total_bonus, bonus)))
        print(f"    ${bonus:,.0f}: {probability:.1%}")
    if args.output_dir is not None:
        print(f"Saved summary plot to {args.output_dir / 'selling_condos_summary.png'}")


if __name__ == "__main__":
    main()
