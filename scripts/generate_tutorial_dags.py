#!/usr/bin/env python3
"""Generate deterministic DAG assets for flagship tutorial checkpoints.

The script discovers portable YAML checkpoints under the Riverbend Coffee
tutorial checkpoint directory (or ``--checkpoints``), renders each checkpoint
with the shared ``skrisk graph`` service in SVG/Mermaid/text formats and writes
``-diff`` variants against the previous checkpoint. Assets are deterministic
and never touch the repository unless the default output directory is used.

Usage::

    # Generate assets for every checkpoint under examples/tutorials/coffee_cart/checkpoints
    uv run python scripts/generate_tutorial_dags.py

    # Verify committed assets are up to date (CI)
    uv run python scripts/generate_tutorial_dags.py --check

    # Generate from another checkpoint directory into a custom output directory
    uv run python scripts/generate_tutorial_dags.py \
        --checkpoints path/to/checkpoints --output-dir path/to/dag-assets
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skrisk.services import render_model_graph_file  # noqa: E402

DEFAULT_CHECKPOINTS = (
    REPO_ROOT / "examples" / "tutorials" / "coffee_cart" / "checkpoints"
)
DEFAULT_OUTPUT = REPO_ROOT / "docs" / "assets" / "tutorials" / "coffee-cart"
_FORMAT_EXTENSIONS = {
    "svg": "svg",
    "mermaid": "mmd",
    "text": "txt",
    "unicode": "txt",
    "ascii": "ascii",
    "png": "png",
}


def _parse_formats(value: str) -> list[str]:
    aliases = {
        "text": "unicode",
        "unicode": "unicode",
        "ascii": "ascii",
        "mermaid": "mermaid",
        "mmd": "mermaid",
        "svg": "svg",
        "png": "png",
    }
    selected: list[str] = []
    for raw in value.split(","):
        token = raw.strip().lower()
        if not token:
            continue
        if token not in aliases:
            raise SystemExit(
                f"Unsupported format {raw!r}; choose from text, ascii, "
                "mermaid, svg or png."
            )
        normalized = aliases[token]
        if normalized not in selected:
            selected.append(normalized)
    return selected or ["unicode", "mermaid", "svg"]


def _asset_name(stem: str, *, format_name: str, suffix: str = "") -> str:
    slug = stem.replace("_", "-")
    extension = _FORMAT_EXTENSIONS[format_name]
    return f"dag-{slug}{suffix}.{extension}"


def generate_tutorial_dags(
    *,
    checkpoints_dir: Path,
    output_dir: Path,
    formats: list[str],
    include_diff: bool = True,
    check: bool = False,
) -> list[Path]:
    """Render graph assets from checkpoint YAML files.

    Returns the list of generated/verified asset paths. With ``check=True``
    assets are rendered in memory and compared against existing files; a
    missing or stale asset raises ``SystemExit``.
    """
    checkpoints = (
        sorted(
            path
            for path in checkpoints_dir.iterdir()
            if path.is_file() and path.suffix.lower() in {".yaml", ".yml"}
        )
        if checkpoints_dir.is_dir()
        else []
    )
    if not checkpoints:
        return []
    if not check:
        output_dir.mkdir(parents=True, exist_ok=True)
    assets: list[Path] = []
    previous: Path | None = None
    for checkpoint in checkpoints:
        jobs: list[tuple[Path, dict[str, object]]] = []
        for format_name in formats:
            target = output_dir / _asset_name(checkpoint.stem, format_name=format_name)
            jobs.append(
                (
                    target,
                    {
                        "format": format_name,
                        "output_path": None if check else target,
                    },
                )
            )
        if include_diff and previous is not None:
            for format_name in formats:
                target = output_dir / _asset_name(
                    checkpoint.stem, format_name=format_name, suffix="-diff"
                )
                jobs.append(
                    (
                        target,
                        {
                            "format": format_name,
                            "diff_from": previous,
                            "output_path": None if check else target,
                        },
                    )
                )
        for target, options in jobs:
            artifacts = render_model_graph_file(checkpoint, **options)
            if check:
                if not target.is_file():
                    raise SystemExit(f"Missing generated DAG asset: {target}")
                if isinstance(artifacts.rendered, bytes):
                    current = target.read_bytes()
                else:
                    current = target.read_text(encoding="utf-8")
                if current != artifacts.rendered:
                    raise SystemExit(f"Stale generated DAG asset: {target}")
            assets.append(target)
        previous = checkpoint
    return assets


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate deterministic DAG assets for tutorial checkpoints."
    )
    parser.add_argument(
        "--checkpoints",
        type=Path,
        default=DEFAULT_CHECKPOINTS,
        help="Directory containing tutorial checkpoint YAML files.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Directory receiving generated SVG/Mermaid/text assets.",
    )
    parser.add_argument(
        "--formats",
        default="svg,mermaid,text",
        help="Comma-separated formats: text, ascii, mermaid, svg, png.",
    )
    parser.add_argument(
        "--no-diff",
        action="store_true",
        help="Skip -diff assets against the previous checkpoint.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify existing assets instead of writing files.",
    )
    args = parser.parse_args(argv)
    formats = _parse_formats(args.formats)
    checkpoints_dir = args.checkpoints.expanduser()
    output_dir = args.output_dir.expanduser()
    assets = generate_tutorial_dags(
        checkpoints_dir=checkpoints_dir,
        output_dir=output_dir,
        formats=formats,
        include_diff=not args.no_diff,
        check=args.check,
    )
    if not assets:
        print(
            f"No checkpoint YAML files found under {checkpoints_dir}; "
            "nothing to generate."
        )
        return 0
    action = "Verified" if args.check else "Generated"
    for path in assets:
        print(f"{action} {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
