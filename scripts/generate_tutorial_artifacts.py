#!/usr/bin/env python3
"""Generate deterministic Riverbend Coffee tutorial artifacts for chapters 11-14.

The script owns the committed artifacts under ``examples/tutorials/coffee_cart``:

- the canonical final model YAML (``examples/models/riverbend_coffee.yaml``)
  and its checkpoint copy (``checkpoints/step-11-yaml-cli.yaml``);
- headless visualization chart PNGs in ``docs/assets/tutorials/coffee-cart``
  and CSV/JSON/dashboard export artifacts under ``artifacts/visualization``;
- the consulting report bundle and rendered HTML/PDF/DOCX artifacts under
  ``reports`` plus the report cover preview in docs assets;
- the self-contained reproducibility package archive under
  ``reproducibility``;
- ``reference-metadata.json`` recording every artifact checksum, model/result
  checksums and expected outputs.

Usage::

    # Verify committed artifacts and metadata without rendering
    uv run python scripts/generate_tutorial_artifacts.py --check

    # Regenerate all artifacts (requires Quarto and Typst; latex optional)
    uv run python scripts/generate_tutorial_artifacts.py --write

The docs build consumes only committed artifacts and never runs Quarto.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from skrisk import (  # noqa: E402
    PlotConfig,
    PlotTheme,
    VisualizationConfig,
    export_reproducibility_package,
    export_results,
    extract_reproducibility_package,
    load_model,
    render_report,
    replay_manifest,
    verify_reproducibility_package,
)
from skrisk.reporting import (  # noqa: E402
    REPORT_BUNDLE_KIND,
    REPORT_BUNDLE_VERSION,
    load_report_bundle,
)
from skrisk.services import export_result_dashboard  # noqa: E402

TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
FINAL_MODEL_PATH = REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"
CHECKPOINT_MODEL_PATH = TUTORIAL_ROOT / "checkpoints" / "step-11-yaml-cli.yaml"
REFERENCE_TIMESTAMP = "2026-12-26T00:00:00.000000Z"
REFERENCE_COMMAND = {
    "name": "generate_tutorial_artifacts.py",
    "arguments": [],
    "argv": ["generate_tutorial_artifacts.py"],
}
MODEL_SOURCE = "examples/models/riverbend_coffee.yaml"
BIBLIOGRAPHY_PATH = TUTORIAL_ROOT / "references.bib"
BRAND_PATH = TUTORIAL_ROOT / "branding" / "riverbend-brand.yml"
REPORTS_DIR = TUTORIAL_ROOT / "reports"
REPRODUCIBILITY_DIR = TUTORIAL_ROOT / "reproducibility"
ARCHIVE_PATH = REPRODUCIBILITY_DIR / "riverbend-coffee-reproducibility.zip"
VISUALIZATION_DIR = TUTORIAL_ROOT / "artifacts" / "visualization"
METADATA_PATH = TUTORIAL_ROOT / "reference-metadata.json"
DOCS_ASSETS_DIR = REPO_ROOT / "docs" / "assets" / "tutorials" / "coffee-cart"
REPORT_PREVIEW_PATH = DOCS_ASSETS_DIR / "report-preview-step-13.png"

SCENARIOS_SEED = 42
SCENARIOS_NSIM = 4_096
CONFIDENCE_LEVELS = (0.90, 0.95)
TARGET = 2_000.0
STOPLIGHT_THRESHOLDS = (0.0, TARGET)

PLOT_THEME = PlotTheme(
    name="riverbend",
    palette=("#6f4e37", "#c58b4e", "#2f4f3a", "#b45309", "#8b5e3c"),
    grid=True,
    grid_alpha=0.22,
    figure_facecolor="#ffffff",
    axes_facecolor="#fffdf9",
    text_color="#1f2937",
    title_size=13,
    label_size=10,
    tick_size=9,
)

CHART_FILES = {
    "histogram": "chart-step-12-histogram.png",
    "cdf": "chart-step-12-cdf.png",
    "exceedance": "chart-step-12-exceedance.png",
    "tornado": "chart-step-12-tornado.png",
    "scatter": "chart-step-12-scatter.png",
}


def _load_reference_module():
    path = TUTORIAL_ROOT / "reference_model.py"
    spec = importlib.util.spec_from_file_location("_skrisk_riverbend_reference", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_text(payload: Any) -> str:
    return (
        json.dumps(
            payload,
            indent=2,
            sort_keys=True,
            ensure_ascii=False,
            allow_nan=False,
        )
        + "\n"
    )


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_json_text(payload), encoding="utf-8", newline="\n")


def _relative(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def _stabilize_result_provenance(result: Any) -> None:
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
    provenance["command"] = copy.deepcopy(REFERENCE_COMMAND)
    model_info = provenance.get("model")
    if isinstance(model_info, Mapping):
        model_info = copy.deepcopy(dict(model_info))
    else:
        model_info = {}
    model_info["path"] = MODEL_SOURCE
    provenance["model"] = model_info
    result.provenance = provenance


def _build_result():
    model = load_model(FINAL_MODEL_PATH)
    result = model.run(seed=42, nsim=4_096)
    _stabilize_result_provenance(result)
    return model, result


def _run_scenarios(model: Any):
    return model.run_declared_scenarios(
        nodes=["total_profit"],
        seed=SCENARIOS_SEED,
        nsim=SCENARIOS_NSIM,
        confidence_levels=CONFIDENCE_LEVELS,
        tail="lower",
        targets={"total_profit": TARGET},
        stoplight_thresholds={"total_profit": STOPLIGHT_THRESHOLDS},
    )


def _expected_outputs(result: Any) -> dict[str, Any]:
    total = result["total_profit"]
    risk = result.risk_metrics(
        nodes=["total_profit"],
        confidence_levels=CONFIDENCE_LEVELS,
        tail="lower",
    )["total_profit"]
    return {
        "nodes": 31,
        "edges": 35,
        "total_profit_mean": float(total.mean()),
        "total_profit_std": float(total.std(ddof=1)),
        "total_profit_p05": float(result.percentile("total_profit", 0.05)),
        "total_profit_p50": float(result.percentile("total_profit", 0.50)),
        "total_profit_p95": float(result.percentile("total_profit", 0.95)),
        "probability_of_profit": float(result.probability_of_profit("total_profit")),
        "probability_target_2000": float(
            result.probability_of_target("total_profit", TARGET)
        ),
        "lower_tail_var_90": float(risk.var_at(0.90)),
        "lower_tail_cvar_90": float(risk.cvar_at(0.90)),
        "lower_tail_var_95": float(risk.var_at(0.95)),
        "lower_tail_cvar_95": float(risk.cvar_at(0.95)),
    }


def _generate_visualization_artifacts(result: Any) -> dict[str, Any]:
    DOCS_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    config = VisualizationConfig(
        theme=PLOT_THEME,
        default=PlotConfig(figsize=(8.8, 4.4), dpi=150, grid=True),
    ).with_node(
        "total_profit",
        title="Total monthly profit",
        xlabel="Total monthly profit (USD)",
    )

    save_kwargs = {"bbox_inches": "tight", "pad_inches": 0.12}
    tornado_config = config.with_node(
        "total_profit",
        title="Total monthly profit tornado (10th-90th percentile swing)",
        xlabel="Total monthly profit (USD)",
        figsize=(10.8, 4.6),
    )
    scatter_config = PlotConfig(
        title="Total monthly profit vs daily demand",
        xlabel="Daily base demand (cups/day)",
        ylabel="Total monthly profit (USD)",
        figsize=(8.8, 4.6),
        dpi=150,
        grid=True,
    )
    figures = {
        "histogram": result.histogram(
            "total_profit",
            bins=40,
            show_mean=True,
            show_median=True,
            quantiles=(0.05, 0.50, 0.95),
            config=config,
            title="Total monthly profit distribution (nsim=4096)",
            save_path=DOCS_ASSETS_DIR / CHART_FILES["histogram"],
            save_kwargs=save_kwargs,
            close=True,
        ),
        "cdf": result.plot_cdf(
            "total_profit",
            show_mean=True,
            show_median=True,
            config=config,
            title="Total monthly profit empirical CDF",
            save_path=DOCS_ASSETS_DIR / CHART_FILES["cdf"],
            save_kwargs=save_kwargs,
            close=True,
        ),
        "exceedance": result.plot_exceedance(
            "total_profit",
            threshold=TARGET,
            config=config,
            title="Exceedance probability for total monthly profit",
            save_path=DOCS_ASSETS_DIR / CHART_FILES["exceedance"],
            save_kwargs=save_kwargs,
            close=True,
        ),
        "tornado": result.tornado_chart(
            "total_profit",
            config=tornado_config,
            title="Total monthly profit tornado (10th-90th percentile swing)",
            save_path=DOCS_ASSETS_DIR / CHART_FILES["tornado"],
            save_kwargs=save_kwargs,
            close=True,
        ),
        "scatter": result.scatter(
            "daily_demand_base",
            "total_profit",
            config=scatter_config,
            theme=PLOT_THEME,
            title="Total monthly profit vs daily demand",
            save_path=DOCS_ASSETS_DIR / CHART_FILES["scatter"],
            save_kwargs=save_kwargs,
            close=True,
        ),
    }
    for figure in figures.values():
        figure.clear()
    assert plt.get_fignums() == []

    if VISUALIZATION_DIR.exists():
        shutil.rmtree(VISUALIZATION_DIR)
    csv_dir = VISUALIZATION_DIR / "csv"
    dashboard_dir = VISUALIZATION_DIR / "dashboard"
    csv_dir.mkdir(parents=True, exist_ok=True)
    dashboard_dir.mkdir(parents=True, exist_ok=True)

    exported = export_results(
        result,
        csv_dir,
        formats=("csv",),
        nodes=["total_profit"],
        include_samples=True,
        include_summary=True,
        include_risk_metrics=True,
        include_metadata=True,
        include_manifest=False,
        confidence_levels=CONFIDENCE_LEVELS,
        tail="lower",
        overwrite=True,
    )
    dashboard = export_result_dashboard(
        result,
        dashboard_dir,
        workspace_root=REPO_ROOT,
        outputs=["total_profit"],
        selected_output="total_profit",
        chart_kind="cdf",
        threshold=TARGET,
        confidence_levels=CONFIDENCE_LEVELS,
        risk_tail="lower",
        stoplight_thresholds=STOPLIGHT_THRESHOLDS,
        theme=PLOT_THEME,
    )

    specs = {}
    for kind in CHART_FILES:
        if kind == "scatter":
            continue
        kwargs: dict[str, Any] = {}
        if kind == "histogram":
            kwargs = {
                "bins": 40,
                "show_mean": True,
                "show_median": True,
                "quantiles": (0.05, 0.50, 0.95),
            }
        elif kind == "cdf":
            kwargs = {"show_mean": True, "show_median": True}
        elif kind == "exceedance":
            kwargs = {"threshold": TARGET}
        config_for_spec = config.with_node(
            "total_profit",
            title="Total monthly profit",
            xlabel="Total monthly profit (USD)",
        )
        specs[kind] = result.chart_spec(
            "total_profit",
            kind=kind,
            config=config_for_spec,
            **kwargs,
        )
    # Scatter chart spec uses input/output node arguments.
    specs["scatter"] = result.chart_spec(
        kind="scatter",
        input_node="daily_demand_base",
        output_node="total_profit",
        config=scatter_config,
        theme=PLOT_THEME,
    )
    spec_path = VISUALIZATION_DIR / "chart-specs.json"
    _write_json(spec_path, specs)

    return {
        "charts": {
            _relative(DOCS_ASSETS_DIR / filename): _sha256_file(
                DOCS_ASSETS_DIR / filename
            )
            for filename in CHART_FILES.values()
        },
        "exports": {
            _relative(path): _sha256_file(path)
            for path in sorted(
                [*exported.files.values(), *dashboard.files.values(), spec_path],
                key=lambda item: item.as_posix(),
            )
        },
        "chart_specs": _relative(spec_path),
        "csv_export_files": sorted(exported.files),
        "dashboard_export_files": sorted(dashboard.files),
    }


def _generate_preview(pdf_path: Path, target: Path) -> None:
    pdftoppm = shutil.which("pdftoppm")
    if pdftoppm is None:
        raise RuntimeError(
            "Generating the report cover preview requires Poppler's pdftoppm CLI."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    prefix = target.with_suffix("")
    completed = subprocess.run(
        [
            pdftoppm,
            "-png",
            "-f",
            "1",
            "-singlefile",
            "-scale-to",
            "1200",
            str(pdf_path),
            str(prefix),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    generated = Path(f"{prefix}.png")
    if completed.returncode != 0 or not generated.is_file():
        raise RuntimeError(
            f"Could not render report preview from {pdf_path}: {completed.stderr or completed.stdout}"
        )
    generated.replace(target)


def _generate_report_artifacts(model: Any, result: Any) -> dict[str, Any]:
    if REPORTS_DIR.exists():
        shutil.rmtree(REPORTS_DIR)
    scenarios = _run_scenarios(model)
    artifacts = render_report(
        model,
        result,
        REPORTS_DIR,
        formats=("html", "pdf", "docx"),
        brand_file=BRAND_PATH,
        bibliography=BIBLIOGRAPHY_PATH,
        scenarios=scenarios,
        confidence_levels=CONFIDENCE_LEVELS,
        risk_tail="lower",
        stoplight_thresholds=STOPLIGHT_THRESHOLDS,
        stoplight_tail="lower",
        outputs=["total_profit"],
        audience="consulting",
        keep_source=True,
        overwrite=True,
    )
    source_dir = REPORTS_DIR / "source"
    source_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FINAL_MODEL_PATH, source_dir / "model.yaml")
    shutil.copyfile(BRAND_PATH, source_dir / "riverbend-brand.yml")
    shutil.copyfile(BRAND_PATH.parent / "logo.png", source_dir / "logo.png")
    preview = DOCS_ASSETS_DIR / REPORT_PREVIEW_PATH.name
    _generate_preview(REPORTS_DIR / "report.pdf", preview)
    artifact_checksums = {
        path.relative_to(REPORTS_DIR).as_posix(): _sha256_file(path)
        for path in sorted(REPORTS_DIR.rglob("*"), key=lambda item: item.as_posix())
        if path.is_file()
    }
    return {
        "directory": _relative(REPORTS_DIR),
        "formats": ["html", "pdf", "docx"],
        "rendered": {
            format_name: _relative(Path(path))
            for format_name, path in sorted(artifacts.rendered.items())
        },
        "preview": {
            "path": _relative(preview),
            "sha256": _sha256_file(preview),
        },
        "artifacts": artifact_checksums,
        "model_hash": result.model_hash,
        "result_checksum": result.result_checksum,
    }


def _generate_reproducibility_artifacts(model: Any, result: Any) -> dict[str, Any]:
    if REPRODUCIBILITY_DIR.exists():
        shutil.rmtree(REPRODUCIBILITY_DIR)
    REPRODUCIBILITY_DIR.mkdir(parents=True, exist_ok=True)
    artifacts = export_reproducibility_package(
        model,
        result,
        ARCHIVE_PATH,
        report_formats=("html", "pdf", "docx"),
        brand_file=BRAND_PATH,
        bibliography=BIBLIOGRAPHY_PATH,
        outputs=["total_profit"],
        confidence_levels=CONFIDENCE_LEVELS,
        risk_tail="lower",
        stoplight_thresholds=STOPLIGHT_THRESHOLDS,
        stoplight_tail="lower",
        include_samples=True,
        lockfile_path=REPO_ROOT / "uv.lock",
        overwrite=True,
    )
    verification = verify_reproducibility_package(ARCHIVE_PATH)
    assert verification["valid"], verification["errors"]
    with tempfile.TemporaryDirectory(prefix="riverbend-repro-") as raw:
        extracted = extract_reproducibility_package(ARCHIVE_PATH, Path(raw) / "pkg")
        replayed = replay_manifest(
            extracted / "manifest" / "run-manifest.json",
            strict_environment=False,
        )
        assert replayed.replay_verification is not None
        assert replayed.replay_verification.verified is True
        assert replayed.result_checksum == result.result_checksum
        manifest = json.loads(
            (extracted / "manifest" / "run-manifest.json").read_text(encoding="utf-8")
        )
        readme = (extracted / "README.md").read_text(encoding="utf-8")
        package_manifest = json.loads(
            (extracted / "package-manifest.json").read_text(encoding="utf-8")
        )
    return {
        "archive": _relative(ARCHIVE_PATH),
        "model_hash": result.model_hash,
        "result_checksum": result.result_checksum,
        "archive_format": artifacts.archive_format,
        "archive_sha256": _sha256_file(ARCHIVE_PATH),
        "archive_size_bytes": ARCHIVE_PATH.stat().st_size,
        "member_count": len(artifacts.files),
        "package_manifest_kind": package_manifest.get("kind"),
        "package_manifest_version": package_manifest.get("format_version"),
        "verification": {
            "valid": bool(verification["valid"]),
            "errors": list(verification["errors"]),
            "files_verified": len(verification["files"]),
        },
        "replay": {
            "verified": bool(replayed.replay_verification.verified),
            "model_hash_matches": bool(replayed.replay_verification.model_hash_matches),
            "result_checksum_matches": bool(
                replayed.replay_verification.result_checksum_matches
            ),
            "model_hash": manifest["model_hash"],
            "result_checksum": manifest["result_checksum"],
            "readme_mentions_strict_replay": (
                "uv run skrisk replay manifest/run-manifest.json --strict-environment"
                in readme
            ),
        },
        "citations": {
            "cff": _relative(ARCHIVE_PATH) + "!CITATION.cff",
            "bib": _relative(ARCHIVE_PATH) + "!CITATION.bib",
            "json": _relative(ARCHIVE_PATH) + "!citations.json",
        },
    }


def _generate_all_metadata() -> dict[str, Any]:
    reference = _load_reference_module()
    reference.write_reference_yaml()
    model, result = _build_result()
    assert model.model_hash == reference.build_model().model_hash
    visualization = _generate_visualization_artifacts(result)
    report = _generate_report_artifacts(model, result)
    reproducibility = _generate_reproducibility_artifacts(model, result)
    metadata = {
        "kind": "skrisk.tutorial-artifacts",
        "format_version": 1,
        "slug": "coffee-cart",
        "reference_timestamp": REFERENCE_TIMESTAMP,
        "model": {
            "python": "examples/tutorials/coffee_cart/reference_model.py",
            "gallery_yaml": _relative(FINAL_MODEL_PATH),
            "checkpoint_yaml": _relative(CHECKPOINT_MODEL_PATH),
            "model_hash": model.model_hash,
            "seed": 42,
            "nsim": 4_096,
            "sampling_method": result.sampling_method,
            "result_checksum": result.result_checksum,
            "expected_outputs": _expected_outputs(result),
        },
        "visualization": visualization,
        "report": report,
        "reproducibility": reproducibility,
    }
    _write_json(METADATA_PATH, metadata)
    return metadata


def _check_artifacts() -> dict[str, Any]:
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    if metadata.get("kind") != "skrisk.tutorial-artifacts":
        raise SystemExit("Invalid tutorial artifact metadata kind")
    reference = _load_reference_module()
    reference_result = reference.check_reference_yaml()
    model = load_model(FINAL_MODEL_PATH)
    metadata_model = metadata["model"]
    if reference_result["model_hash"] != model.model_hash:
        raise SystemExit("Reference model hash does not match final model YAML")
    if metadata_model["model_hash"] != model.model_hash:
        raise SystemExit("Metadata model hash does not match final model YAML")
    if (
        metadata["reproducibility"]["result_checksum"]
        != metadata_model["result_checksum"]
    ):
        raise SystemExit("Metadata reproducibility result checksum mismatch")

    for asset, digest in metadata["visualization"]["charts"].items():
        path = REPO_ROOT / asset
        if not path.is_file() or _sha256_file(path) != digest:
            raise SystemExit(f"Visualization chart drift: {asset}")
    for asset, digest in metadata["visualization"]["exports"].items():
        path = REPO_ROOT / asset
        if not path.is_file() or _sha256_file(path) != digest:
            raise SystemExit(f"Visualization export drift: {asset}")
    for asset, digest in metadata["report"]["artifacts"].items():
        path = REPORTS_DIR / asset
        if not path.is_file() or _sha256_file(path) != digest:
            raise SystemExit(f"Report artifact drift: {asset}")
    preview = REPO_ROOT / metadata["report"]["preview"]["path"]
    if (
        not preview.is_file()
        or _sha256_file(preview) != metadata["report"]["preview"]["sha256"]
    ):
        raise SystemExit("Report preview drift")
    archive = REPO_ROOT / metadata["reproducibility"]["archive"]
    if (
        not archive.is_file()
        or _sha256_file(archive) != metadata["reproducibility"]["archive_sha256"]
    ):
        raise SystemExit("Reproducibility archive drift")
    verification = verify_reproducibility_package(archive)
    if not verification.get("valid"):
        raise SystemExit(f"Invalid reproducibility archive: {verification['errors']}")
    report_contract = load_report_bundle(REPORTS_DIR / "report.json")
    data = report_contract.to_dict()
    if data.get("kind") != REPORT_BUNDLE_KIND:
        raise SystemExit("Unexpected report bundle kind")
    if data.get("format_version") != REPORT_BUNDLE_VERSION:
        raise SystemExit("Unexpected report bundle version")
    if data["model"]["hash"] != model.model_hash:
        raise SystemExit("Report bundle model hash mismatch")
    if data["run"]["result_checksum"] != metadata_model["result_checksum"]:
        raise SystemExit("Report bundle result checksum mismatch")
    if not data.get("model_dag", {}).get("enabled"):
        raise SystemExit("Report bundle model DAG is disabled")
    if data["run"]["seed"] != 42 or data["run"]["nsim"] != 4_096:
        raise SystemExit("Report bundle run settings drift")
    if data["layout"]["audience"] != "consulting":
        raise SystemExit("Report bundle audience drift")
    if not data["bibliography"]["entries"]:
        raise SystemExit("Report bundle bibliography is empty")
    if not data["tables"]["summary"]:
        raise SystemExit("Report bundle summary table is empty")
    if not data["tables"]["scenarios"]:
        raise SystemExit("Report bundle scenario table is empty")
    if data["branding"].get("name") != "Riverbend Coffee":
        raise SystemExit("Report bundle branding drift")
    if data["branding"].get("logo_width") != "20%":
        raise SystemExit("Report bundle logo aspect-ratio setting drift")
    if data["model_dag"].get("svg_path") != "model_dag.svg":
        raise SystemExit("Report bundle DAG asset drift")
    return metadata


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--write",
        action="store_true",
        help="Regenerate all committed tutorial artifacts and metadata.",
    )
    action.add_argument(
        "--check",
        action="store_true",
        help="Verify committed artifacts and metadata without rendering.",
    )
    args = parser.parse_args(argv)
    if args.write:
        metadata = _generate_all_metadata()
        print(f"Wrote final model: {_relative(FINAL_MODEL_PATH)}")
        print(f"Wrote metadata: {_relative(METADATA_PATH)}")
        print(f"Model hash: {metadata['model']['model_hash']}")
        print(f"Result checksum: {metadata['model']['result_checksum']}")
        print(f"Report artifacts: {len(metadata['report']['artifacts'])}")
        print(
            "Reproducibility archive: "
            f"{metadata['reproducibility']['archive']} "
            f"({metadata['reproducibility']['member_count']} files)"
        )
        return 0
    metadata = _check_artifacts()
    print(f"Verified tutorial artifacts: {_relative(METADATA_PATH)}")
    print(f"Model hash: {metadata['model']['model_hash']}")
    print(f"Result checksum: {metadata['model']['result_checksum']}")
    print(
        "Report artifacts: "
        f"{len(metadata['report']['artifacts'])} · reproducibility members: "
        f"{metadata['reproducibility']['member_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
