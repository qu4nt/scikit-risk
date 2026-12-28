#!/usr/bin/env python3
"""Appendix A: distribution zoo covering all 17 built-in distributions."""

from __future__ import annotations

import math
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from skrisk import (
    PERT,
    Beta,
    Binomial,
    Categorical,
    DiscreteValues,
    Empirical,
    Exponential,
    Gamma,
    Geometric,
    Histogram,
    InvalidParameterError,
    Lognormal,
    NegativeBinomial,
    Normal,
    Poisson,
    Triangular,
    Uniform,
    Weibull,
    available_distributions,
    close_figure,
    distribution_from_dict,
    get_distribution,
    plot_histogram,
    plot_pie,
)
from skrisk.services import distribution_catalog

SEED = 42
NSIM = 2_000


@dataclass(frozen=True)
class DistributionCase:
    """One built-in distribution with analytic moments and use-case metadata."""

    name: str
    distribution: Any
    expected_mean: float
    expected_variance: float
    use_case: str
    truncation: tuple[float, float] | None = None


def _cases() -> tuple[DistributionCase, ...]:
    lognormal_mu = 4.5
    lognormal_sigma = 0.4
    return (
        DistributionCase(
            "normal",
            Normal(mu=100.0, sigma=15.0),
            expected_mean=100.0,
            expected_variance=225.0,
            use_case="Symmetric continuous demand or measurement error",
            truncation=(80.0, 120.0),
        ),
        DistributionCase(
            "uniform",
            Uniform(low=10.0, high=20.0),
            expected_mean=15.0,
            expected_variance=100.0 / 12.0,
            use_case="Minimum-information bounded quantity",
            truncation=(12.0, 18.0),
        ),
        DistributionCase(
            "triangular",
            Triangular(left=0.0, mode=2.0, right=6.0),
            expected_mean=(0.0 + 2.0 + 6.0) / 3.0,
            expected_variance=(0.0 + 4.0 + 36.0 - 0.0 - 0.0 - 12.0) / 18.0,
            use_case="Three-point expert estimate with clear mode",
            truncation=(1.0, 5.0),
        ),
        DistributionCase(
            "pert",
            PERT(minimum=100.0, mode=150.0, maximum=300.0, shape=4.0),
            expected_mean=(100.0 + 4.0 * 150.0 + 300.0) / 6.0,
            expected_variance=2.0 / 63.0 * 200.0**2,
            use_case="Smooth project-cost or schedule estimate",
            truncation=(120.0, 250.0),
        ),
        DistributionCase(
            "lognormal",
            Lognormal(mu=lognormal_mu, sigma=lognormal_sigma),
            expected_mean=math.exp(lognormal_mu + lognormal_sigma**2 / 2.0),
            expected_variance=(math.exp(lognormal_sigma**2) - 1.0)
            * math.exp(2.0 * lognormal_mu + lognormal_sigma**2),
            use_case="Positive right-skewed price or severity",
            truncation=(40.0, 160.0),
        ),
        DistributionCase(
            "beta",
            Beta(alpha=2.0, beta=5.0),
            expected_mean=2.0 / 7.0,
            expected_variance=10.0 / (49.0 * 8.0),
            use_case="Proportion or probability on [0, 1]",
            truncation=(0.1, 0.8),
        ),
        DistributionCase(
            "gamma",
            Gamma(shape=2.0, scale=3.0),
            expected_mean=6.0,
            expected_variance=18.0,
            use_case="Positive waiting time or aggregate loss",
            truncation=(1.0, 12.0),
        ),
        DistributionCase(
            "weibull",
            Weibull(shape=2.0, scale=10.0),
            expected_mean=10.0 * math.gamma(1.5),
            expected_variance=100.0 * (1.0 - math.pi / 4.0),
            use_case="Lifetime or failure-time reliability",
            truncation=(2.0, 18.0),
        ),
        DistributionCase(
            "exponential",
            Exponential(scale=5.0),
            expected_mean=5.0,
            expected_variance=25.0,
            use_case="Memoryless inter-arrival time",
            truncation=(0.5, 10.0),
        ),
        DistributionCase(
            "binomial",
            Binomial(n=20, p=0.3),
            expected_mean=6.0,
            expected_variance=4.2,
            use_case="Success count among fixed trials",
        ),
        DistributionCase(
            "poisson",
            Poisson(lam=3.0),
            expected_mean=3.0,
            expected_variance=3.0,
            use_case="Arrival or defect count per period",
        ),
        DistributionCase(
            "negative_binomial",
            NegativeBinomial(n=3, p=0.4),
            expected_mean=3.0 * 0.6 / 0.4,
            expected_variance=3.0 * 0.6 / 0.4**2,
            use_case="Over-dispersed count relative to Poisson",
        ),
        DistributionCase(
            "geometric",
            Geometric(p=0.25),
            expected_mean=1.0 / 0.25,
            expected_variance=0.75 / 0.25**2,
            use_case="Number of trials until first success",
        ),
        DistributionCase(
            "discrete",
            DiscreteValues(values=[1.0, 2.0, 5.0], probabilities=[0.2, 0.5, 0.3]),
            expected_mean=2.7,
            expected_variance=2.41,
            use_case="Small explicit numeric scenario table",
        ),
        DistributionCase(
            "categorical",
            Categorical(labels=[1, 2, 3], probabilities=[0.2, 0.5, 0.3]),
            expected_mean=2.1,
            expected_variance=0.49,
            use_case="Named category with numeric coding for moments",
        ),
        DistributionCase(
            "empirical",
            Empirical(samples=[12.0, 14.0, 15.0, 15.0, 17.0]),
            expected_mean=14.6,
            expected_variance=2.64,
            use_case="Historical observations with equal weight",
        ),
        DistributionCase(
            "histogram",
            Histogram(
                bin_edges=[0.0, 2.0, 5.0, 10.0],
                probabilities=[0.25, 0.5, 0.25],
            ),
            expected_mean=3.875,
            expected_variance=6.401041666666667,
            use_case="Binned data approximated as piecewise uniform",
        ),
    )


EXPECTED_NAMES = {
    "normal",
    "uniform",
    "triangular",
    "pert",
    "lognormal",
    "beta",
    "gamma",
    "weibull",
    "exponential",
    "binomial",
    "poisson",
    "negative_binomial",
    "geometric",
    "discrete",
    "categorical",
    "empirical",
    "histogram",
}


def main() -> int:
    cases = _cases()
    names = {case.name for case in cases}
    assert names == EXPECTED_NAMES
    assert set(available_distributions()) == EXPECTED_NAMES

    catalog = {entry["name"]: entry for entry in distribution_catalog()}
    assert set(catalog) == EXPECTED_NAMES
    truncatable = {
        name for name, entry in catalog.items() if entry["supports_truncation"]
    }
    assert truncatable == {
        "normal",
        "uniform",
        "triangular",
        "pert",
        "lognormal",
        "beta",
        "gamma",
        "weibull",
        "exponential",
    }

    moment_checks = 0
    sample_checks = 0
    truncation_checks = 0
    discrete_truncation_rejections = 0
    plot_count = 0
    deterministic_sampling = True

    with tempfile.TemporaryDirectory(prefix="skrisk-distribution-zoo-") as raw:
        plot_dir = Path(raw)
        for case in cases:
            dist = case.distribution
            assert case.name in available_distributions()

            # Registry, parameters and serialization round trip.
            restored = get_distribution(
                case.name,
                dist.parameters,
                lower=dist.lower,
                upper=dist.upper,
            )
            assert restored == dist, case.name
            assert distribution_from_dict(dist.to_dict()) == dist, case.name
            assert dist.to_dict()["type"] == case.name

            # Analytic moments and support.
            mean = dist.mean()
            variance = dist.variance()
            std = dist.std()
            assert math.isclose(mean, case.expected_mean, rel_tol=1e-9, abs_tol=1e-9), (
                case.name,
                mean,
                case.expected_mean,
            )
            assert math.isclose(
                variance, case.expected_variance, rel_tol=1e-9, abs_tol=1e-9
            ), (case.name, variance, case.expected_variance)
            assert math.isclose(
                std, math.sqrt(case.expected_variance), rel_tol=1e-9, abs_tol=1e-9
            ), case.name
            moment_checks += 1

            # Deterministic sampling and moments within Monte Carlo error.
            first = dist.sample(np.random.default_rng(SEED), NSIM)
            second = dist.sample(np.random.default_rng(SEED), NSIM)
            assert first.shape == (NSIM,)
            deterministic_sampling = deterministic_sampling and bool(
                np.array_equal(first, second)
            )
            sample_mean = float(np.mean(first))
            assert (
                abs(sample_mean - case.expected_mean)
                <= 0.25 * math.sqrt(case.expected_variance) + 1e-9
            ), (case.name, sample_mean)
            if case.name in {
                "binomial",
                "poisson",
                "negative_binomial",
                "geometric",
            }:
                assert np.issubdtype(first.dtype, np.integer), case.name
            sample_checks += 1

            # PDF/PMF, CDF and PPF agree at a quantile for numeric labels.
            quantile = 0.25
            point = dist.ppf(quantile)
            density = dist.pdf(point)
            cumulative = dist.cdf(point)
            assert float(density) >= 0.0, case.name
            assert 0.0 <= float(cumulative) <= 1.0, case.name
            assert float(cumulative) >= quantile - 1e-9, case.name
            assert float(restored.cdf(restored.ppf(0.5))) >= 0.5 - 1e-9, case.name

            # Truncation: supported for continuous families; rejected otherwise.
            if case.truncation is not None:
                lower, upper = case.truncation
                truncated = dist.truncated(lower=lower, upper=upper)
                assert truncated.is_truncated
                assert truncated.support() == (lower, upper), case.name
                assert truncated.cdf(lower) == 0.0, case.name
                assert truncated.cdf(upper) == 1.0, case.name
                truncated_samples = truncated.sample(np.random.default_rng(SEED), NSIM)
                assert np.all(
                    (truncated_samples >= lower) & (truncated_samples <= upper)
                ), case.name
                truncated_mean = truncated.mean()
                truncated_variance = truncated.variance()
                assert lower <= truncated_mean <= upper, case.name
                assert truncated_variance < variance, case.name
                assert distribution_from_dict(truncated.to_dict()) == truncated
                assert truncated.to_dict()["truncation"] == {
                    "lower": lower,
                    "upper": upper,
                }
                truncation_checks += 1
            else:
                try:
                    dist.truncated(lower=0.0)
                except InvalidParameterError as exc:
                    assert "truncation" in str(exc).lower(), case.name
                    discrete_truncation_rejections += 1
                else:  # pragma: no cover - defensive assertion
                    raise AssertionError(
                        f"{case.name} unexpectedly accepted truncation"
                    )

            # Headless plot smoke check for every distribution.
            plot_path = plot_dir / f"{case.name}.png"
            if case.name == "categorical":
                figure = plot_pie(first, name=case.name, save_path=plot_path)
            else:
                figure = plot_histogram(first, name=case.name, save_path=plot_path)
            close_figure(figure)
            assert plot_path.is_file() and plot_path.stat().st_size > 1_000, case.name
            plot_count += 1

    # Categorical labels may be arbitrary; moments require numeric labels.
    labelled = Categorical(
        labels=["low", "medium", "high"],
        probabilities=[0.2, 0.5, 0.3],
    )
    labels = labelled.sample(np.random.default_rng(SEED), 100)
    assert set(labels) <= {"low", "medium", "high"}
    assert labelled.support() == ("low", "medium", "high")
    try:
        labelled.mean()
    except InvalidParameterError as exc:
        assert "numeric labels" in str(exc)
    else:  # pragma: no cover - defensive assertion
        raise AssertionError("Categorical string labels must not have moments")

    print(f"Built-in distributions covered: {len(cases)}/{len(EXPECTED_NAMES)}")
    print(f"Moment checks passed: {moment_checks}")
    print(f"Deterministic sampling: {deterministic_sampling}")
    print(f"Sample checks passed: {sample_checks}")
    print(f"Continuous truncation checks passed: {truncation_checks}")
    print(f"Non-truncatable families rejected: {discrete_truncation_rejections}")
    print(f"Headless plots written: {plot_count}")
    print("Categorical string-label support: True")
    print("Distribution zoo lab OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
