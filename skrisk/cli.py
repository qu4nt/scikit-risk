"""Command-line entry point for scikit-risk.

The initial command surface focuses on machine-readable access to the
versioned model JSON Schema. The full workflow CLI is expanded in later
roadmap items while sharing the same schema/service layer with this module.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from .schema import MODEL_FORMAT_VERSION, model_schema


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skrisk",
        description="scikit-risk command-line tools.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    schema_parser = subparsers.add_parser(
        "schema",
        help="Print or write the generated JSON Schema for model files.",
    )
    schema_parser.add_argument(
        "--version",
        type=int,
        default=MODEL_FORMAT_VERSION,
        help="Model format version to print (default: 1).",
    )
    schema_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Write the schema to an explicit path instead of stdout.",
    )
    schema_parser.add_argument(
        "--compact",
        action="store_true",
        help="Emit compact JSON instead of pretty-printed JSON.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the ``skrisk`` CLI and return a process exit code."""
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.command == "schema":
        try:
            schema = model_schema(args.version)
        except Exception as exc:
            print(f"skrisk schema: {exc}", file=sys.stderr)
            return 1
        if args.compact:
            text = (
                json.dumps(
                    schema,
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                )
                + "\n"
            )
        else:
            text = (
                json.dumps(
                    schema,
                    indent=2,
                    sort_keys=True,
                    ensure_ascii=False,
                )
                + "\n"
            )
        if args.output is None:
            sys.stdout.write(text)
        else:
            output_path = args.output.expanduser()
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(text, encoding="utf-8")
        return 0
    parser.error(f"Unknown command {args.command!r}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
