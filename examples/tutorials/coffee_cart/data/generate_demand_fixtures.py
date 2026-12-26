#!/usr/bin/env python3
"""Generate weather/weekend-normalized Riverbend demand fixtures.

The source file is the synthetic Riverbend sales CSV. The derived fixtures keep
the training (2024) and holdout (2025) evaluation periods explicit for fitting
and calibration lessons and for the Workbench fitting wizard.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
from collections.abc import Sequence
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parent
SOURCE_FILENAME = "riverbend_sales.csv"
TRAIN_FILENAME = "riverbend_demand_train_2024.csv"
HOLDOUT_FILENAME = "riverbend_demand_holdout_2025.csv"
WEATHER_FACTORS = {"sunny": 1.0, "cloudy": 0.95, "rainy": 0.78}
WEEKEND_FACTOR = 1.18
COLUMNS = ("date", "normalized_cups")


def _normalized_cups(row: dict[str, str]) -> float:
    weekend = 1 if int(row["is_weekend"]) == 1 else 0
    return (
        float(row["cups_sold"])
        / WEATHER_FACTORS[row["weather"]]
        / (WEEKEND_FACTOR if weekend else 1.0)
    )


def generate_fixtures(data_dir: Path) -> dict[str, str]:
    """Return CSV text keyed by fixture filename derived from the source CSV."""
    source_path = data_dir / SOURCE_FILENAME
    with source_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    train: list[dict[str, str]] = []
    holdout: list[dict[str, str]] = []
    for row in rows:
        target = train if row["date"] <= "2024-12-31" else holdout
        target.append(
            {
                "date": row["date"],
                "normalized_cups": str(_normalized_cups(row)),
            }
        )
    assert len(train) == 313 and len(holdout) == 313
    rendered: dict[str, str] = {}
    for filename, fixture_rows in (
        (TRAIN_FILENAME, train),
        (HOLDOUT_FILENAME, holdout),
    ):
        buffer = io.StringIO()
        writer = csv.DictWriter(
            buffer,
            fieldnames=list(COLUMNS),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(fixture_rows)
        rendered[filename] = buffer.getvalue()
    return rendered


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help="Directory containing riverbend_sales.csv and receiving fixtures.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the committed fixtures match the generator output.",
    )
    args = parser.parse_args(argv)
    data_dir = args.data_dir.expanduser()
    rendered = generate_fixtures(data_dir)
    if args.check:
        for filename, text in rendered.items():
            target = data_dir / filename
            if not target.is_file():
                raise SystemExit(f"Missing demand fixture: {target}")
            if target.read_text(encoding="utf-8") != text:
                raise SystemExit(f"Stale demand fixture: {target}")
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            print(f"OK {target.name} rows={len(text.splitlines()) - 1} sha256={digest}")
        return 0
    for filename, text in rendered.items():
        target = data_dir / filename
        target.write_text(text, encoding="utf-8", newline="\n")
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        print(f"Wrote {target} rows={len(text.splitlines()) - 1} sha256={digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
