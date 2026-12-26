#!/usr/bin/env python3
"""Generate the synthetic Riverbend Coffee historical sales dataset.

The tutorial data are deliberately synthetic and deterministic. They are
designed to make the modeling lessons concrete without implying anything about
a real coffee cart. Run this script to regenerate the committed CSV or use
``--check`` to verify that the committed file matches its documented seed.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import math
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path

import numpy as np

DEFAULT_SEED = 42
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "riverbend_sales.csv"
START_DATE = date(2024, 1, 1)
END_DATE = date(2025, 12, 31)

COLUMNS = (
    "date",
    "month",
    "day_of_week",
    "is_weekend",
    "weather",
    "temperature_f",
    "cups_sold",
    "catering_requests",
)


def _seasonal_factor(day_of_year: int) -> float:
    """Return a gentle seasonal demand multiplier peaking in summer."""
    return 1.0 + 0.12 * math.sin(2.0 * math.pi * (day_of_year - 100) / 365.25)


def _seasonal_temperature(day_of_year: int) -> float:
    """Return a plausible annual temperature pattern in Fahrenheit."""
    return 60.0 + 18.0 * math.cos(2.0 * math.pi * (day_of_year - 200) / 365.25)


def generate_rows(seed: int = DEFAULT_SEED) -> list[dict[str, object]]:
    """Return deterministic synthetic daily sales rows for open days."""
    rng = np.random.default_rng(seed)
    rows: list[dict[str, object]] = []
    current = START_DATE
    weather_options = np.array(["sunny", "cloudy", "rainy"])
    weather_probabilities = np.array([0.55, 0.30, 0.15])
    weather_factor = {"sunny": 1.00, "cloudy": 0.95, "rainy": 0.78}
    while current <= END_DATE:
        day_of_year = current.timetuple().tm_yday
        day_name = current.strftime("%A")
        # Riverbend Coffee is closed on Mondays, the traditional prep day.
        if day_name == "Monday":
            current += timedelta(days=1)
            continue
        weather = str(rng.choice(weather_options, p=weather_probabilities))
        temperature = (
            _seasonal_temperature(day_of_year)
            + float(rng.normal(0.0, 6.0))
            + (3.0 if weather == "sunny" else -3.0 if weather == "rainy" else 0.0)
        )
        temperature = round(max(18.0, min(108.0, temperature)), 1)
        is_weekend = current.weekday() >= 5
        weekend_factor = 1.18 if is_weekend else 1.0
        temperature_factor = 1.0 + 0.003 * (temperature - 60.0)
        temperature_factor = max(0.88, min(1.14, temperature_factor))
        expected_cups = (
            58.0
            * _seasonal_factor(day_of_year)
            * weekend_factor
            * weather_factor[weather]
            * temperature_factor
        )
        cups_sold = int(max(0, round(expected_cups + float(rng.normal(0.0, 7.5)))))
        catering_requests = int(rng.poisson(0.18))
        rows.append(
            {
                "date": current.isoformat(),
                "month": current.strftime("%Y-%m"),
                "day_of_week": day_name,
                "is_weekend": int(is_weekend),
                "weather": weather,
                "temperature_f": f"{temperature:.1f}",
                "cups_sold": cups_sold,
                "catering_requests": catering_requests,
            }
        )
        current += timedelta(days=1)
    return rows


def render_csv(rows: Sequence[dict[str, object]]) -> str:
    """Render deterministic CSV text with a trailing newline."""
    buffer = io.StringIO()
    writer = csv.DictWriter(
        buffer,
        fieldnames=list(COLUMNS),
        lineterminator="\n",
    )
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Explicit CSV output path (default: data/riverbend_sales.csv).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="NumPy PCG64 seed for deterministic data generation.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify that the existing CSV matches the generated output.",
    )
    args = parser.parse_args(argv)
    text = render_csv(generate_rows(seed=args.seed))
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if args.check:
        target = args.output.expanduser()
        if not target.is_file():
            raise SystemExit(f"Missing Riverbend sales CSV: {target}")
        existing = target.read_text(encoding="utf-8")
        if existing != text:
            raise SystemExit(f"Stale Riverbend sales CSV: {target}")
        print(f"OK {target} rows={len(text.splitlines()) - 1} sha256={digest}")
        return 0
    target = args.output.expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"Wrote {target} rows={len(text.splitlines()) - 1} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
