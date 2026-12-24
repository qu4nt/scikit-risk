"""Command-line entry point for scikit-risk.

The CLI exposes machine-readable access to the versioned model JSON Schema
and deterministic run-manifest replay verification. The full workflow CLI is
expanded in later roadmap items while sharing the same service layer as the
Python API.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from .exceptions import ReplayMismatchError
from .reproducibility import replay_manifest
from .schema import MODEL_FORMAT_VERSION, model_schema

__all__ = ["main"]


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
    replay_parser = subparsers.add_parser(
        "replay",
        help="Replay a run manifest and verify deterministic reproduction.",
    )
    replay_parser.add_argument(
        "manifest",
        type=Path,
        help="Path to a run manifest JSON file.",
    )
    replay_parser.add_argument(
        "--model",
        type=Path,
        default=None,
        help="Model YAML file to replay (overrides the manifest model path).",
    )
    replay_parser.add_argument(
        "--strict-environment",
        action="store_true",
        help="Fail when Python/platform/package/lockfile differ from the manifest.",
    )
    replay_parser.add_argument(
        "--no-verify",
        action="store_true",
        help="Re-run without enforcing model/result checksum verification.",
    )
    replay_parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Print the verification report as JSON.",
    )
    return parser


def _replay_command(args: argparse.Namespace) -> int:
    try:
        result = replay_manifest(
            args.manifest,
            model_path=args.model,
            verify=not args.no_verify,
            strict_environment=args.strict_environment,
        )
    except ReplayMismatchError as exc:
        if args.json_output and exc.diagnostics is not None:
            print(
                json.dumps(
                    exc.diagnostics,
                    indent=2,
                    sort_keys=True,
                    ensure_ascii=False,
                )
            )
        else:
            print(f"skrisk replay: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"skrisk replay: {exc}", file=sys.stderr)
        return 1
    verification = getattr(result, "replay_verification", None)
    if args.json_output:
        if verification is not None:
            payload = verification.to_dict()
        else:
            payload = {
                "verified": None,
                "verification_enabled": False,
                "result_checksum": result.result_checksum,
            }
        print(
            json.dumps(
                payload,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
            )
        )
    elif verification is not None:
        print(verification.summary())
    else:
        print(
            "Replay completed without verification: "
            f"result checksum {result.result_checksum}."
        )
    return 0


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
    if args.command == "replay":
        return _replay_command(args)
    parser.error(f"Unknown command {args.command!r}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
