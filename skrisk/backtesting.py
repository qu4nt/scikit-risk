"""Backtesting and calibration compatibility module.

All functionality is implemented in :mod:`skrisk.calibration`; this module
re-exports the public API under the backtesting name for convenience.
"""

from .calibration import (
    BacktestResult,
    CalibrationResult,
    ComparisonResult,
    backtest,
    calibration_table,
    compare_samples,
    compare_simulated_observed,
    compare_simulation_to_observed,
    compare_to_observed,
    crps_score,
    empirical_crps,
    pit_table,
    pit_values,
    probability_integral_transform,
    simulated_vs_observed,
)

__all__ = [
    "BacktestResult",
    "CalibrationResult",
    "ComparisonResult",
    "backtest",
    "calibration_table",
    "compare_samples",
    "compare_simulated_observed",
    "compare_simulation_to_observed",
    "compare_to_observed",
    "crps_score",
    "empirical_crps",
    "pit_table",
    "pit_values",
    "probability_integral_transform",
    "simulated_vs_observed",
]
