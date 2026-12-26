#!/usr/bin/env python3
"""Verify the local environment for the Riverbend Coffee tutorial."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as distribution_version
from pathlib import Path

import numpy as np
import skrisk


def _package_version() -> str:
    try:
        return distribution_version("scikit-risk")
    except PackageNotFoundError:  # pragma: no cover - source checkout fallback
        return "0.1.0"


def main() -> int:
    data_path = Path(__file__).resolve().parents[1] / "data" / "riverbend_sales.csv"
    if not data_path.is_file():
        raise SystemExit(f"Missing tutorial data file: {data_path}")
    print(f"scikit-risk version: {_package_version()}")
    print(f"scikit-risk module: {Path(skrisk.__file__).resolve()}")
    print(f"NumPy version: {np.__version__}")
    print(f"Tutorial data: {data_path}")
    print("Riverbend Coffee setup OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
