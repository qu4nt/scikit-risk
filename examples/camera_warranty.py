"""Camera warranty cost model using the v2 Model API.

A gamma lifetime distribution and a lognormal replacement-cost distribution
drive the expected warranty claim cost. Safe formula nodes determine failures
within the warranty period, time to failure, discounted company cost and the
net present value (NPV) of warranty profit.

Run headless with ``uv run python examples/camera_warranty.py``. Pass
``--output-dir DIR`` to write an explicit summary plot there; no files are
written unless an output directory is requested.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from typing import Sequence

import numpy as np
from skrisk import Gamma, Lognormal, Model

DEFAULT_SEED = 42
DEFAULT_NSIM = 5_000


def build_model(seed=DEFAULT_SEED, nsim=DEFAULT_NSIM):
    """Build the camera warranty model using the v2 Model API."""
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "camera-warranty",
            "description": "Camera warranty claims with gamma lifetime and lognormal replacement cost",
        },
    )
    model.add_input(
        "warranty_period",
        3.0,
        "Warranty coverage period in years",
    )
    model.add_input(
        "discount_rate",
        0.08,
        "Annual discount rate",
    )
    model.add_input(
        "cost_for_customer",
        399.0,
        "Warranty price paid by the customer",
    )
    model.add_distribution(
        "lifetime_of_camera",
        Gamma(shape=3.0, scale=2.0),
        description="Camera lifetime in years (mean 6 years)",
    )
    model.add_distribution(
        "replacement_cost",
        Lognormal(mu=math.log(180.0), sigma=0.25),
        description="Replacement cost when a warranty claim occurs",
    )
    model.add_formula(
        "failures_within_warranty",
        "lifetime_of_camera <= warranty_period",
        "Whether the camera fails during the warranty period",
    )
    model.add_formula(
        "time_of_failure",
        "lifetime_of_camera if failures_within_warranty else warranty_period",
        "Failure time within the warranty period",
    )
    model.add_formula(
        "cost_to_company",
        "replacement_cost if failures_within_warranty else 0",
        "Claim replacement cost incurred by the company",
    )
    model.add_formula(
        "discounted_cost",
        "cost_to_company / (1 + discount_rate) ** time_of_failure",
        "Present value of the company's warranty cost",
    )
    model.add_output_formula(
        "npv_of_profit",
        "cost_for_customer - discounted_cost",
        description="NPV of profit per camera warranty",
    )
    return model


def validate_result(result) -> None:
    """Assert expected structural and behavioral properties of a run."""
    failures = result["failures_within_warranty"]
    cost = result["cost_to_company"]
    discounted = result["discounted_cost"]
    profit = result["npv_of_profit"]
    failure_time = result["time_of_failure"]
    assert failures.dtype == np.dtype(bool)
    assert profit.shape == (result.nsim,)
    assert np.isfinite(profit).all()
    assert np.isfinite(discounted).all()
    assert np.all(cost >= 0.0)
    assert np.all(discounted >= 0.0)
    assert np.all(failure_time >= 0.0)
    assert np.all(failure_time <= result["warranty_period"] + 1e-12)
    assert np.all(profit <= result["cost_for_customer"] + 1e-12)
    assert 0.0 <= float(failures.mean()) <= 1.0


def plot_result(result, output_dir: str | Path) -> Path:
    """Save a warranty summary plot to an explicit output directory."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory = Path(output_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "camera_warranty_summary.png"
    figure, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].hist(
        result["lifetime_of_camera"],
        bins=40,
        color="#30a2da",
        edgecolor="white",
    )
    axes[0].axvline(
        result["warranty_period"],
        color="#fc4f30",
        linestyle="--",
        label="Warranty period",
    )
    axes[0].set_title("Camera lifetime")
    axes[0].set_xlabel("Years")
    axes[0].set_ylabel("Frequency")
    axes[0].legend()
    axes[1].hist(
        result["npv_of_profit"],
        bins=40,
        color="#6d904f",
        edgecolor="white",
    )
    axes[1].set_title("NPV of warranty profit")
    axes[1].set_xlabel("Profit")
    axes[1].set_ylabel("Frequency")
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def run_example(seed=DEFAULT_SEED, nsim=DEFAULT_NSIM, output_dir=None):
    """Build, validate and run the example; optionally write an explicit plot."""
    result = build_model(seed=seed, nsim=nsim).run()
    validate_result(result)
    if output_dir is not None:
        plot_result(result, output_dir)
    return result


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--nsim", type=int, default=DEFAULT_NSIM)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional explicit directory for saving the warranty summary plot.",
    )
    args = parser.parse_args(argv)
    result = run_example(seed=args.seed, nsim=args.nsim, output_dir=args.output_dir)
    failures = result["failures_within_warranty"]
    print(f"Expected failure rate within warranty: {failures.mean():.1%}")
    print(f"Expected company cost: {result['cost_to_company'].mean():,.2f}")
    print(f"Expected NPV of profit: {result['npv_of_profit'].mean():,.2f}")
    print(
        f"5th percentile NPV of profit: "
        f"{np.quantile(result['npv_of_profit'], 0.05):,.2f}"
    )
    if args.output_dir is not None:
        print(
            f"Saved summary plot to {args.output_dir / 'camera_warranty_summary.png'}"
        )


if __name__ == "__main__":
    main()
