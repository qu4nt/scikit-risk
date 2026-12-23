#!/usr/bin/env python3
"""Generate or check the checked-in JSON Schema for portable model files.

Run ``uv run python scripts/generate_model_schema.py`` to refresh
``skrisk/schemas/model-v1.schema.json`` and
``uv run python scripts/generate_model_schema.py --check`` in CI to ensure the
checked-in schema matches the Python schema builder.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skrisk.schema import MODEL_FORMAT_VERSION, SCHEMA_PATH, model_schema_json


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=SCHEMA_PATH,
        help="Explicit output path for the generated JSON Schema.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check that the target file matches the generated schema.",
    )
    parser.add_argument(
        "--version",
        type=int,
        default=MODEL_FORMAT_VERSION,
        help="Model format schema version to generate.",
    )
    args = parser.parse_args(argv)
    target = args.output.expanduser()
    expected = model_schema_json(args.version)
    if args.check:
        if not target.is_file():
            print(f"Model schema file is missing: {target}", file=sys.stderr)
            return 1
        actual = target.read_text(encoding="utf-8")
        if actual != expected:
            print(
                "Model schema is out of date; run "
                "`uv run python scripts/generate_model_schema.py`.",
                file=sys.stderr,
            )
            return 1
        print(f"Model schema is up to date: {target}")
        return 0
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(expected, encoding="utf-8")
    print(f"Wrote model schema version {args.version} to {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
