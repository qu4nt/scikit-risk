"""Investing for Retirement (textbook section 16.6) reference model.

Source
------
S. Christian Albright, Wayne L. Winston, and Christopher J. Zappe (2010),
*Data Analysis and Decision Making with Microsoft Excel*, 4th edition,
South-Western/Cengage Learning, Example 16.6, section 16.3.3, page 1014;
historical data and model in Figures 16.19-16.20, pages 1015-1016, and
simulation discussion on pages 1017-1018 (workbook
``Retirement Planning.xlsx``).

Model assumptions
-----------------
- Sally Evans invests $1,000 at the beginning of each of 40 years.
- Each year the whole balance is allocated in fixed percentages (weights) to
  T-bills, T-bonds and stocks, and the weights sum to one.
- Each future year independently draws one historical year from 1946-2007 as
  a scenario. The scenario supplies that year's T-bill, T-bond and stock
  returns together with its inflation rate.
- Historical scenarios are selected with replacement using damped weights:
  2007 has weight 1 and each earlier year has weight
  ``damping_factor ** (2007 - year)``. The default damping factor is 0.98.
  Normalizing the weights gives the scenario probabilities.
- Returns and inflation are compounded annually. Final nominal cash is
  deflated by the cumulative inflation factor to express it in today's
  dollars.

Run headless with ``uv run python examples/retirement_planning.py``. Pass
``--output-dir DIR`` to write an explicit histogram there; no files are written
unless an output directory is requested. Pass ``--compare-strategies`` to run
the three textbook weight sets through the scenario comparison API.
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Mapping, Sequence
from pathlib import Path

import numpy as np
from skrisk import Model

DEFAULT_SEED = 42
DEFAULT_NSIM = 5_000
DEFAULT_HORIZON = 40
DEFAULT_DAMPING_FACTOR = 0.98
DEFAULT_ANNUAL_INVESTMENT = 1_000.0
DEFAULT_WEIGHTS = {
    "t_bills": 0.10,
    "t_bonds": 0.10,
    "stocks": 0.80,
}
TEXTBOOK_STRATEGIES = {
    "stocks_80_bonds_10_bills_10": {
        "description": "10% T-bills, 10% T-bonds, 80% stocks",
        "inputs": {
            "weight_t_bills": 0.10,
            "weight_t_bonds": 0.10,
            "weight_stocks": 0.80,
        },
    },
    "stocks_60_bonds_20_bills_20": {
        "description": "20% T-bills, 20% T-bonds, 60% stocks",
        "inputs": {
            "weight_t_bills": 0.20,
            "weight_t_bonds": 0.20,
            "weight_stocks": 0.60,
        },
    },
    "stocks_40_bonds_30_bills_30": {
        "description": "30% T-bills, 30% T-bonds, 40% stocks",
        "inputs": {
            "weight_t_bills": 0.30,
            "weight_t_bonds": 0.30,
            "weight_stocks": 0.40,
        },
    },
}

# Historical data from Retirement Planning.xlsx, rows 5-66 (Figure 16.19):
# (year, T-bill return, T-bond return, stock return, inflation rate).
HISTORICAL_DATA = (
    (1946, 0.0035, -0.0010, -0.0807, 0.1817),
    (1947, 0.0050, -0.0263, 0.0571, 0.0901),
    (1948, 0.0081, 0.0340, 0.0550, 0.0271),
    (1949, 0.0110, 0.0645, 0.1879, -0.0180),
    (1950, 0.0120, 0.0006, 0.3171, 0.0579),
    (1951, 0.0149, -0.0394, 0.2402, 0.0587),
    (1952, 0.0166, 0.0116, 0.1837, 0.0088),
    (1953, 0.0182, 0.0363, -0.0099, 0.0063),
    (1954, 0.0086, 0.0719, 0.5262, -0.0050),
    (1955, 0.0157, -0.0130, 0.3156, 0.0037),
    (1956, 0.0246, -0.0559, 0.0656, 0.0286),
    (1957, 0.0314, 0.0745, -0.1078, 0.0302),
    (1958, 0.0154, -0.0610, 0.4336, 0.0176),
    (1959, 0.0295, -0.0226, 0.1196, 0.0150),
    (1960, 0.0266, 0.1378, 0.0047, 0.0148),
    (1961, 0.0213, 0.0097, 0.2689, 0.0067),
    (1962, 0.0273, 0.0689, -0.0873, 0.0122),
    (1963, 0.0312, 0.0121, 0.2280, 0.0165),
    (1964, 0.0354, 0.0351, 0.1648, 0.0119),
    (1965, 0.0393, 0.0073, 0.1245, 0.0192),
    (1966, 0.0476, 0.0365, -0.1006, 0.0335),
    (1967, 0.0421, -0.0919, 0.2398, 0.0304),
    (1968, 0.0521, -0.0026, 0.1106, 0.0472),
    (1969, 0.0658, -0.0508, -0.0850, 0.0611),
    (1970, 0.0653, 0.1210, 0.0401, 0.0549),
    (1971, 0.0439, 0.1323, 0.1431, 0.0336),
    (1972, 0.0384, 0.0568, 0.1898, 0.0341),
    (1973, 0.0693, -0.0111, -0.1466, 0.0880),
    (1974, 0.0800, 0.0435, -0.2647, 0.1220),
    (1975, 0.0580, 0.0919, 0.3720, 0.0701),
    (1976, 0.0508, 0.1675, 0.2384, 0.0481),
    (1977, 0.0512, -0.0067, -0.0718, 0.0677),
    (1978, 0.0718, -0.0116, 0.0656, 0.0903),
    (1979, 0.1038, -0.0122, 0.1844, 0.1331),
    (1980, 0.1124, -0.0395, 0.3242, 0.1240),
    (1981, 0.1471, 0.0185, -0.0491, 0.0894),
    (1982, 0.1054, 0.4035, 0.2141, 0.0387),
    (1983, 0.0880, 0.0068, 0.2251, 0.0380),
    (1984, 0.0985, 0.1543, 0.0627, 0.0395),
    (1985, 0.0772, 0.3097, 0.3216, 0.0377),
    (1986, 0.0616, 0.2444, 0.1847, 0.0113),
    (1987, 0.0547, -0.0269, 0.0523, 0.0441),
    (1988, 0.0635, 0.0967, 0.1681, 0.0442),
    (1989, 0.0837, 0.1811, 0.3149, 0.0465),
    (1990, 0.0781, 0.0618, -0.0317, 0.0611),
    (1991, 0.0560, 0.1930, 0.3055, 0.0306),
    (1992, 0.0351, 0.0805, 0.0767, 0.0290),
    (1993, 0.0290, 0.1824, 0.0999, 0.0275),
    (1994, 0.0390, -0.0777, 0.0131, 0.0267),
    (1995, 0.0560, 0.2348, 0.3720, 0.0250),
    (1996, 0.0514, 0.0143, 0.2382, 0.0330),
    (1997, 0.0491, 0.0994, 0.3186, 0.0170),
    (1998, 0.0516, 0.1492, 0.2834, 0.0160),
    (1999, 0.0439, -0.0825, 0.2089, 0.0270),
    (2000, 0.0537, 0.1666, -0.0903, 0.0340),
    (2001, 0.0573, 0.0557, -0.1185, 0.0160),
    (2002, 0.0180, 0.1512, -0.2198, 0.0159),
    (2003, 0.0180, 0.0038, 0.2841, 0.0227),
    (2004, 0.0218, 0.0449, 0.1070, 0.0268),
    (2005, 0.0431, 0.0287, 0.0485, 0.0339),
    (2006, 0.0488, 0.0196, 0.1563, 0.0324),
    (2007, 0.0548, 0.0488, 0.1021, 0.0285),
)


def damped_scenario_probabilities(
    damping_factor: float = DEFAULT_DAMPING_FACTOR,
    years: Sequence[int] | np.ndarray | None = None,
) -> np.ndarray:
    """Return normalized damped probabilities for the historical scenarios."""
    if years is None:
        years = np.asarray([row[0] for row in HISTORICAL_DATA], dtype=int)
    year_array = np.asarray(years, dtype=int)
    if year_array.ndim != 1 or year_array.size == 0:
        raise ValueError("years must be a non-empty one-dimensional sequence.")
    damping = float(damping_factor)
    if not math.isfinite(damping) or damping <= 0.0:
        raise ValueError("damping_factor must be a positive finite number.")
    weights = damping ** (year_array.max() - year_array)
    weights = np.asarray(weights, dtype=float)
    total = float(weights.sum())
    if not math.isfinite(total) or total <= 0.0:
        raise ValueError("damped scenario weights must have a positive sum.")
    return weights / total


def _validate_weights(
    weight_t_bills: float,
    weight_t_bonds: float,
    weight_stocks: float,
) -> np.ndarray:
    weights = np.asarray(
        [weight_t_bills, weight_t_bonds, weight_stocks],
        dtype=float,
    )
    if not np.isfinite(weights).all():
        raise ValueError("investment weights must be finite.")
    if (weights < 0.0).any():
        raise ValueError("investment weights must be non-negative.")
    if not math.isclose(float(weights.sum()), 1.0, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("investment weights must sum to 1.")
    return weights


def _scenario_row_indices(
    scenario_years: np.ndarray,
    historical_years: np.ndarray,
) -> np.ndarray:
    selected_years = np.asarray(scenario_years, dtype=int)
    history_years = np.asarray(historical_years, dtype=int)
    indices = np.searchsorted(history_years, selected_years)
    if (
        (indices < 0).any()
        or (indices >= history_years.size).any()
        or (history_years[indices] != selected_years).any()
    ):
        raise ValueError("scenario years must exist in historical_years.")
    return indices


def draw_scenario_years(
    damping_factor,
    planning_horizon,
    historical_years,
    rng,
):
    """Draw one historical scenario year per future year for one observation."""
    horizon_value = float(planning_horizon)
    if not math.isfinite(horizon_value) or horizon_value <= 0.0:
        raise ValueError("planning_horizon must be a positive integer.")
    horizon = int(horizon_value)
    if horizon != horizon_value:
        raise ValueError("planning_horizon must be an integer.")
    years = np.asarray(historical_years, dtype=int)
    probabilities = damped_scenario_probabilities(damping_factor, years)
    draws = rng.choice(years.size, size=horizon, p=probabilities)
    return years[draws]


def simulate_nominal_cash(
    scenario_years,
    historical_years,
    historical_t_bills,
    historical_t_bonds,
    historical_stocks,
    annual_investment,
    weight_t_bills,
    weight_t_bonds,
    weight_stocks,
):
    """Simulate year-end nominal cash for one draw of scenario years."""
    investment = float(annual_investment)
    if not math.isfinite(investment) or investment < 0.0:
        raise ValueError("annual_investment must be non-negative and finite.")
    weights = _validate_weights(
        weight_t_bills,
        weight_t_bonds,
        weight_stocks,
    )
    indices = _scenario_row_indices(scenario_years, historical_years)
    t_bills = np.asarray(historical_t_bills, dtype=float)[indices]
    t_bonds = np.asarray(historical_t_bonds, dtype=float)[indices]
    stocks = np.asarray(historical_stocks, dtype=float)[indices]
    portfolio_returns = (
        weights[0] * t_bills + weights[1] * t_bonds + weights[2] * stocks
    )
    growth_factors = 1.0 + portfolio_returns
    balance = 0.0
    for growth in growth_factors:
        balance = (balance + investment) * float(growth)
    return float(balance)


def simulate_final_deflator(
    scenario_years,
    historical_years,
    historical_inflation,
):
    """Return the cumulative inflation deflator for one scenario path."""
    indices = _scenario_row_indices(scenario_years, historical_years)
    inflation = np.asarray(historical_inflation, dtype=float)[indices]
    inflation_factor = float(np.prod(1.0 + inflation))
    if not math.isfinite(inflation_factor) or inflation_factor <= 0.0:
        raise ValueError("inflation factors must have a positive product.")
    return 1.0 / inflation_factor


def build_model(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    *,
    horizon=DEFAULT_HORIZON,
    damping_factor=DEFAULT_DAMPING_FACTOR,
    weights: Mapping[str, float] | None = None,
    workers: int = 1,
):
    """Build the Investing for Retirement model using the v2 Model API."""
    selected_weights = dict(DEFAULT_WEIGHTS)
    if weights is not None:
        selected_weights.update(weights)
    _validate_weights(
        selected_weights["t_bills"],
        selected_weights["t_bonds"],
        selected_weights["stocks"],
    )
    model = Model(
        seed=seed,
        nsim=nsim,
        workers=workers,
        metadata={
            "name": "investing-for-retirement",
            "description": (
                "Investing for Retirement (Albright, Winston & Zappe, "
                "4th ed., Example 16.6): damped historical scenarios and "
                "real retirement wealth"
            ),
        },
    )
    data = np.asarray(HISTORICAL_DATA, dtype=float)
    model.add_input(
        "historical_years",
        data[:, 0].astype(int),
        "Historical scenario years (1946-2007)",
    )
    model.add_input(
        "historical_t_bills",
        data[:, 1],
        "Historical annual T-bill returns",
    )
    model.add_input(
        "historical_t_bonds",
        data[:, 2],
        "Historical annual T-bond returns",
    )
    model.add_input(
        "historical_stocks",
        data[:, 3],
        "Historical annual stock returns",
    )
    model.add_input(
        "historical_inflation",
        data[:, 4],
        "Historical annual inflation rates",
    )
    model.add_input(
        "damping_factor",
        float(damping_factor),
        "Damping factor for historical scenario probabilities",
    )
    model.add_input(
        "planning_horizon",
        int(horizon),
        "Number of future years to simulate",
    )
    model.add_input(
        "annual_investment",
        DEFAULT_ANNUAL_INVESTMENT,
        "Yearly beginning-of-year investment",
    )
    model.add_input(
        "weight_t_bills",
        float(selected_weights["t_bills"]),
        "Portfolio weight in T-bills",
    )
    model.add_input(
        "weight_t_bonds",
        float(selected_weights["t_bonds"]),
        "Portfolio weight in T-bonds",
    )
    model.add_input(
        "weight_stocks",
        float(selected_weights["stocks"]),
        "Portfolio weight in stocks",
    )
    model.add_operation(
        "scenario_years",
        draw_scenario_years,
        {
            "damping_factor": "damping_factor",
            "planning_horizon": "planning_horizon",
            "historical_years": "historical_years",
        },
        "Historical scenario year drawn independently for each future year",
        rowwise=True,
    )
    model.add_operation(
        "nominal_cash",
        simulate_nominal_cash,
        {
            "scenario_years": "scenario_years",
            "historical_years": "historical_years",
            "historical_t_bills": "historical_t_bills",
            "historical_t_bonds": "historical_t_bonds",
            "historical_stocks": "historical_stocks",
            "annual_investment": "annual_investment",
            "weight_t_bills": "weight_t_bills",
            "weight_t_bonds": "weight_t_bonds",
            "weight_stocks": "weight_stocks",
        },
        "Ending nominal balance after the planning horizon",
        rowwise=True,
    )
    model.add_operation(
        "final_deflator",
        simulate_final_deflator,
        {
            "scenario_years": "scenario_years",
            "historical_years": "historical_years",
            "historical_inflation": "historical_inflation",
        },
        "Cumulative inflation deflator for the planning horizon",
        rowwise=True,
    )
    model.add_formula(
        "total_contributions",
        "annual_investment * planning_horizon",
        description="Total nominal contributions over the planning horizon",
    )
    model.add_output_formula(
        "final_cash_today",
        "nominal_cash * final_deflator",
        description="Final cash expressed in today's dollars",
    )
    return model


def validate_result(result) -> None:
    """Assert expected structural and behavioral properties of a run."""
    final_cash = np.asarray(result["final_cash_today"], dtype=float)
    nominal_cash = np.asarray(result["nominal_cash"], dtype=float)
    final_deflator = np.asarray(result["final_deflator"], dtype=float)
    scenario_years = result["scenario_years"]
    horizon = int(result["planning_horizon"])
    historical_years = np.asarray(result["historical_years"], dtype=int)
    assert final_cash.shape == (result.nsim,)
    assert nominal_cash.shape == (result.nsim,)
    assert final_deflator.shape == (result.nsim,)
    assert np.isfinite(final_cash).all()
    assert np.isfinite(nominal_cash).all()
    assert np.isfinite(final_deflator).all()
    assert (nominal_cash > 0.0).all()
    assert (final_deflator > 0.0).all()
    assert (final_cash > 0.0).all()
    np.testing.assert_allclose(final_cash, nominal_cash * final_deflator)
    assert scenario_years.shape == (result.nsim,)
    assert scenario_years.dtype == object
    for row in scenario_years:
        years = np.asarray(row, dtype=int)
        assert years.shape == (horizon,)
        assert np.isin(years, historical_years).all()
    expected_contributions = float(result["annual_investment"]) * horizon
    assert math.isclose(
        float(result["total_contributions"]),
        expected_contributions,
        rel_tol=0.0,
        abs_tol=1e-9,
    )


def plot_result(result, output_dir: str | Path) -> Path:
    """Save a final-cash histogram to an explicit output directory."""
    directory = Path(output_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "retirement_final_cash_histogram.png"
    result.histogram(
        "final_cash_today",
        bins=40,
        title="Investing for Retirement: final cash in today's dollars",
        xlabel="Final cash (today's dollars)",
        ylabel="Frequency",
        show_mean=True,
        show_median=True,
        quantiles=(0.05, 0.95),
        save_path=path,
        close=True,
    )
    return path


def run_example(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    output_dir=None,
    *,
    horizon=DEFAULT_HORIZON,
    damping_factor=DEFAULT_DAMPING_FACTOR,
    weights: Mapping[str, float] | None = None,
):
    """Build, validate and run the example; optionally write an explicit plot."""
    result = build_model(
        seed=seed,
        nsim=nsim,
        horizon=horizon,
        damping_factor=damping_factor,
        weights=weights,
    ).run()
    validate_result(result)
    if output_dir is not None:
        plot_result(result, output_dir)
    return result


def run_strategy_comparison(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    *,
    horizon=DEFAULT_HORIZON,
    damping_factor=DEFAULT_DAMPING_FACTOR,
):
    """Run the three textbook weight sets through the scenario API."""
    model = build_model(
        seed=seed,
        nsim=nsim,
        horizon=horizon,
        damping_factor=damping_factor,
    )
    target = DEFAULT_ANNUAL_INVESTMENT * int(horizon)
    scenarios = {
        name: {
            "description": spec["description"],
            "inputs": dict(spec["inputs"]),
        }
        for name, spec in TEXTBOOK_STRATEGIES.items()
    }
    return model.run_scenarios(
        scenarios,
        confidence_levels=(0.95,),
        tail="lower",
        targets={"final_cash_today": target},
        percentiles=(0.05, 0.50, 0.95),
    )


def _print_strategy_comparison(comparison) -> None:
    summary = comparison.summary_table().reset_index(drop=True)
    risk = comparison.risk_table().reset_index(drop=True)
    targets = comparison.target_probability_table().reset_index(drop=True)
    summary["var_95"] = summary["scenario"].map(
        dict(zip(risk["scenario"], risk["var_95"], strict=True))
    )
    summary["cvar_95"] = summary["scenario"].map(
        dict(zip(risk["scenario"], risk["cvar_95"], strict=True))
    )
    summary["p_at_least_contributions"] = summary["scenario"].map(
        dict(zip(targets["scenario"], targets["probability"], strict=True))
    )
    columns = [
        "scenario",
        "mean",
        "median",
        "p05",
        "p95",
        "var_95",
        "cvar_95",
        "p_at_least_contributions",
    ]
    print(summary[columns].to_string(index=False))


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--nsim", type=int, default=DEFAULT_NSIM)
    parser.add_argument("--horizon", type=int, default=DEFAULT_HORIZON)
    parser.add_argument(
        "--damping-factor",
        type=float,
        default=DEFAULT_DAMPING_FACTOR,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional explicit directory for saving the final-cash histogram.",
    )
    parser.add_argument(
        "--compare-strategies",
        action="store_true",
        help="Print the textbook comparison of the three weight sets.",
    )
    args = parser.parse_args(argv)
    result = run_example(
        seed=args.seed,
        nsim=args.nsim,
        output_dir=args.output_dir,
        horizon=args.horizon,
        damping_factor=args.damping_factor,
    )
    final_cash = np.asarray(result["final_cash_today"], dtype=float)
    risk = result.risk_metrics(
        nodes=["final_cash_today"],
        confidence_levels=(0.95,),
        tail="lower",
    )["final_cash_today"]
    total_contributions = float(result["total_contributions"])
    print(f"Planning horizon: {int(result['planning_horizon'])} years")
    print(f"Total contributions: ${total_contributions:,.0f}")
    print(f"Expected final cash (today's dollars): ${final_cash.mean():,.0f}")
    print(f"Median final cash (today's dollars): ${np.median(final_cash):,.0f}")
    print(f"5th percentile final cash: ${np.quantile(final_cash, 0.05):,.0f}")
    print(f"95% lower-tail VaR (final cash): ${risk.var_at(0.95):,.0f}")
    print(f"95% lower-tail expected shortfall: ${risk.cvar_at(0.95):,.0f}")
    print(
        "Probability of at least total contributions: "
        f"{result.probability_of_target('final_cash_today', total_contributions):.1%}"
    )
    if args.compare_strategies:
        comparison = run_strategy_comparison(
            seed=args.seed,
            nsim=args.nsim,
            horizon=args.horizon,
            damping_factor=args.damping_factor,
        )
        _print_strategy_comparison(comparison)
    if args.output_dir is not None:
        print(
            "Saved final-cash histogram to "
            f"{args.output_dir / 'retirement_final_cash_histogram.png'}"
        )


if __name__ == "__main__":
    main()
