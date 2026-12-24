"""Generate the reference academic manuscript from the Miller bidding model.

The generator renders the scholarly Quarto manuscript template in default
precomputed mode (no model code executes during Quarto rendering), with a
structured bibliography, CSL-ready references, cross-referenced tables and
figures, and model provenance in the Methods and Appendices. Pass
``--executable`` to opt in to Jupyter-kernel execution of the model in the
active project uv environment (requires ``uv sync --extra execute``).

Examples::

    # Render the committed sample manuscript to HTML, PDF and DOCX
    uv run python examples/manuscripts/generate_miller_manuscript.py \
      --output-dir examples/manuscripts/miller \
      --seed 42 --nsim 2000 --formats html,pdf,docx

    # Opt-in executable mode (Jupyter kernel in the project environment)
    uv run python examples/manuscripts/generate_miller_manuscript.py \
      --output-dir out/miller-manuscript-executable --executable --format html
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any, Sequence

from skrisk import load_model, render_report

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_PATH = REPO_ROOT / "examples" / "models" / "miller.yaml"
REFERENCE_TIMESTAMP = "2026-12-23T00:00:00.000000Z"
DEFAULT_SEED = 42
DEFAULT_NSIM = 2_000
DEFAULT_SCENARIO_NSIM = 1_000

BIBLIOGRAPHY: list[dict[str, Any]] = [
    {
        "id": "albright2010",
        "type": "book",
        "title": "Data Analysis and Decision Making with Microsoft Excel",
        "authors": [
            "Albright, S. Christian",
            "Winston, Wayne L.",
            "Zappe, Christopher J.",
        ],
        "year": "2010",
        "raw": (
            "@book{albright2010,\n"
            "  title = {Data Analysis and Decision Making with Microsoft Excel},\n"
            "  author = {Albright, S. Christian and Winston, Wayne L. and "
            "Zappe, Christopher J.},\n"
            "  year = {2010},\n"
            "  edition = {4th},\n"
            "  publisher = {South-Western/Cengage Learning}\n"
            "}"
        ),
    },
    {
        "id": "scikitrisk2026",
        "type": "software",
        "title": "scikit-risk: Monte Carlo probabilistic modeling and risk analysis",
        "authors": ["qu4nt"],
        "year": "2026",
        "raw": (
            "@software{scikitrisk2026,\n"
            "  title = {scikit-risk: Monte Carlo probabilistic modeling and risk "
            "analysis},\n"
            "  author = {{qu4nt}},\n"
            "  year = {2026},\n"
            "  url = {https://github.com/qu4nt/scikit-risk}\n"
            "}"
        ),
    },
]


def manuscript_metadata() -> dict[str, Any]:
    """Metadata overrides for the sample Miller academic manuscript."""
    return {
        "title": "Contract Bidding under Uncertainty: A Reproducible Monte Carlo Manuscript",
        "subtitle": "Reference academic manuscript generated from the Miller bidding model",
        "description": (
            "A reproducible Monte Carlo analysis of the Miller contract-bidding "
            "model using the academic manuscript template."
        ),
        "abstract": (
            "This reference manuscript demonstrates a reproducible computational "
            "manuscript workflow for the Miller contract-bidding model. We combine "
            "Monte Carlo simulation, tail-risk measures, local sensitivity, "
            "declared scenarios and deterministic run provenance with a scholarly "
            "Quarto template that produces HTML, PDF and DOCX outputs. The "
            "simulation records a fixed seed, simulation size, model hash and "
            "result checksum so that every manuscript table and figure can be "
            "audited and replayed."
        ),
        "authors": [
            {
                "name": "S. Christian Albright",
                "affiliation": "Indiana University",
            },
            {
                "name": "Wayne L. Winston",
                "affiliation": "Indiana University",
            },
            {
                "name": "Christopher J. Zappe",
                "affiliation": "Bucknell University",
            },
        ],
        "organization": "qu4nt",
        "date": "2026-12-23",
        "version": "1.0",
        "keywords": [
            "Monte Carlo simulation",
            "contract bidding",
            "risk analysis",
            "reproducible research",
        ],
        "objective": (
            "We evaluate the profit distribution of Miller's fixed contract bid "
            "under uncertain competitor bids, project cost and bid-preparation "
            "cost, and quantify downside risk and the main value drivers."
        ),
        "scope": (
            "The analysis covers the reference Miller contract-bidding model "
            "with fixed inputs, stochastic competitor bids, project cost and bid "
            "preparation cost, plus three precomputed scenarios."
        ),
        "methodology": (
            "We use Monte Carlo simulation with a fixed random seed to draw "
            "competing bids, project cost and bid-preparation cost independently. "
            "We summarize the profit distribution, compute Value at Risk (VaR) "
            "and Conditional Value at Risk (CVaR), rank local sensitivity drivers "
            "and compare declared scenarios."
        ),
        "limitations": [
            "Competing bids, project cost and bid-preparation cost are idealized "
            "triangular and binomial inputs rather than empirical distributions.",
            "The model is a static single-period bid decision and does not model "
            "contract renegotiation or dynamic information.",
            "Scenario comparisons reframe inputs and are not a full Bayesian "
            "decision analysis.",
        ],
        "citations": [
            "Albright, Winston & Zappe (2010), Data Analysis and Decision Making "
            "with Microsoft Excel, 4th ed., Miller bidding example.",
            "qu4nt (2026), scikit-risk: Monte Carlo probabilistic modeling and "
            "risk analysis.",
        ],
        "license": "BSD-3-Clause",
    }


def _stabilize_provenance(result: Any) -> None:
    provenance = copy.deepcopy(getattr(result, "provenance", {}) or {})
    timestamps = copy.deepcopy(provenance.get("timestamps") or {})
    timestamps.update(
        {
            "started_at": REFERENCE_TIMESTAMP,
            "completed_at": REFERENCE_TIMESTAMP,
            "duration_seconds": 0.0,
            "manifest_created_at": REFERENCE_TIMESTAMP,
        }
    )
    provenance["timestamps"] = timestamps
    provenance["command"] = {
        "name": "generate_miller_manuscript.py",
        "arguments": [],
        "argv": ["generate_miller_manuscript.py"],
    }
    model_info = provenance.get("model")
    model_info = copy.deepcopy(dict(model_info)) if isinstance(model_info, dict) else {}
    model_info["path"] = "examples/models/miller.yaml"
    provenance["model"] = model_info
    result.provenance = provenance


def build_miller_model():
    """Load the reference portable Miller model."""
    return load_model(MODEL_PATH)


def render_miller_manuscript(
    output_dir: str | Path,
    *,
    formats: Sequence[str] = ("html", "pdf", "docx"),
    seed: int = DEFAULT_SEED,
    nsim: int = DEFAULT_NSIM,
    executable: bool = False,
    template_dir: str | Path | None = None,
    overwrite: bool = True,
):
    """Render the sample academic manuscript from the Miller reference model."""
    model = build_miller_model()
    result = model.run(seed=seed, nsim=nsim)
    _stabilize_provenance(result)
    scenarios = model.run_declared_scenarios(
        seed=seed,
        nsim=min(DEFAULT_SCENARIO_NSIM, nsim),
    )
    output_path = Path(output_dir).expanduser()
    artifacts = render_report(
        model,
        result,
        output_path,
        template_dir=template_dir,
        template="academic",
        audience="academic",
        formats=formats,
        metadata=manuscript_metadata(),
        bibliography=BIBLIOGRAPHY,
        scenarios=scenarios,
        confidence_levels=(0.90, 0.95),
        risk_tail="upper",
        stoplight_thresholds=(-500.0, 1_000.0),
        stoplight_tail="upper",
        keep_source=True,
        overwrite=overwrite,
        executable=executable,
    )
    source_dir = output_path / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "model.yaml").write_text(
        MODEL_PATH.read_text(encoding="utf-8"),
        encoding="utf-8",
        newline="\n",
    )
    metadata_payload = {
        "kind": "skrisk.academic-manuscript",
        "format_version": 1,
        "title": manuscript_metadata()["title"],
        "source": "examples/models/miller.yaml",
        "seed": seed,
        "nsim": nsim,
        "scenario_nsim": min(DEFAULT_SCENARIO_NSIM, nsim),
        "model_hash": result.run_manifest()["model_hash"],
        "result_checksum": result.result_checksum,
        "formats": list(artifacts.rendered),
        "template": "academic",
        "executable": bool(executable),
        "citations": [entry["id"] for entry in BIBLIOGRAPHY],
        "license": "BSD-3-Clause",
    }
    (output_path / "manuscript-metadata.json").write_text(
        json.dumps(metadata_payload, indent=2, sort_keys=True, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return artifacts


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument(
        "--formats",
        "--format",
        dest="formats",
        default="html,pdf,docx",
        help="Comma-separated Quarto output formats (html, pdf, docx or all).",
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--nsim", type=int, default=DEFAULT_NSIM)
    parser.add_argument("--template-dir", type=Path, default=None)
    parser.add_argument(
        "--executable",
        action="store_true",
        help=(
            "Opt in to executable manuscript mode through a Jupyter kernel in "
            "the project uv environment (requires uv sync --extra execute)."
        ),
    )
    parser.add_argument("--overwrite", action="store_true", default=True)
    args = parser.parse_args(argv)
    formats = tuple(
        item.strip().lower() for item in args.formats.split(",") if item.strip()
    )
    if args.output_dir is None:
        model = build_miller_model()
        result = model.run(seed=args.seed, nsim=args.nsim)
        print(f"Model hash: {result.run_manifest()['model_hash']}")
        print(f"Result checksum: {result.result_checksum}")
        print("Pass --output-dir to render the academic manuscript.")
        return 0
    artifacts = render_miller_manuscript(
        args.output_dir,
        formats=formats,
        seed=args.seed,
        nsim=args.nsim,
        executable=args.executable,
        template_dir=args.template_dir,
        overwrite=args.overwrite,
    )
    for format_name, path in sorted(artifacts.rendered.items()):
        print(f"Wrote {format_name.upper()}: {path}")
    print(f"Report bundle: {artifacts.report_json}")
    if artifacts.project_dir is not None:
        print(f"Quarto source: {artifacts.project_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
