#!/usr/bin/env python3
"""Generate deterministic reference Quarto reports for the example gallery.

The script owns the reference report artifacts committed under
``examples/reports/<slug>/`` and the downloadable copies published under
``docs/assets/reports/``. Each report is rendered from a reference model with
fixed seed, simulation size and timestamps so that metadata, figures, tables
and source bundles remain reproducible. The documentation site only consumes
the committed artifacts; it never executes Quarto during a Zensical build.

Usage::

    # Regenerate every reference report and copy gallery downloads
    uv run python scripts/generate_reference_reports.py --write

    # Regenerate selected reports only
    uv run python scripts/generate_reference_reports.py --write --only miller,camera-warranty

    # Verify committed artifacts against current reference models (CI)
    uv run python scripts/generate_reference_reports.py --check

    # List available reference reports
    uv run python scripts/generate_reference_reports.py --list

Quarto >= 1.6 and Typst are required to render PDF artifacts. Refreshing preview
images uses ``pdftoppm`` (Poppler) when available; otherwise the first report
figure is used as a fallback preview. ``--check`` is environment-portable: it
compares deterministic report content (model hash, tables with float
tolerance, layout, metadata, citations and checksum structure) and verifies
the committed artifact/metadata checksums and docs download copies without
requiring identical platform environment fields or bit-identical raw-array
result checksums. Committed artifacts can be checked byte-for-byte with
``--check --strict-bytes`` in a pinned environment.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skrisk import load_model, render_report  # noqa: E402

REPORTS_DIR = REPO_ROOT / "examples" / "reports"
DOCS_REPORTS_DIR = REPO_ROOT / "docs" / "assets" / "reports"
REFERENCE_TIMESTAMP = "2026-12-23T00:00:00.000000Z"
REFERENCE_COMMAND = {
    "name": "generate_reference_reports.py",
    "arguments": [],
    "argv": ["generate_reference_reports.py"],
}
REFERENCE_METADATA_FILENAME = "reference-metadata.json"
REPORT_CATALOG_FILENAME = "index.json"
REPORT_METADATA_KIND = "skrisk.reference-report"
REPORT_CATALOG_KIND = "skrisk.reference-report-catalog"
REPORT_METADATA_VERSION = 1
# Derived sensitivity/regression metrics use linear algebra routines whose
# floating-point rounding differs slightly across BLAS/CPU implementations.
# Compare report floats with a tight tolerance so environment-portable checks
# detect real content drift without failing on last-bit platform differences.
_DRIFT_REL_TOL = 1e-9
_DRIFT_ABS_TOL = 1e-12

_TEXTBOOK_CITATION = (
    "Albright, S. C., Winston, W. L., & Zappe, C. J. (2010). Data Analysis and "
    "Decision Making with Microsoft Excel (4th ed.). South-Western/Cengage Learning."
)


@dataclass(frozen=True)
class ReferenceReportSpec:
    """Description of one published reference report and its gallery assets."""

    slug: str
    title: str
    source: str
    source_kind: str
    description: str
    seed: int = 42
    nsim: int = 5_000
    formats: tuple[str, ...] = ("pdf",)
    builder: str | None = None
    confidence_levels: tuple[float, ...] = (0.90, 0.95)
    risk_tail: str = "upper"
    stoplight_thresholds: tuple[float, ...] | None = None
    stoplight_tail: str | None = None
    scenario_seed: int | None = None
    scenario_nsim: int | None = None
    include_sensitivity: bool = True
    metadata: Mapping[str, Any] = field(default_factory=dict)
    docs_assets: Mapping[str, str] = field(default_factory=dict)
    preview_asset: str | None = None
    license: str = "BSD-3-Clause"


REFERENCE_REPORTS: tuple[ReferenceReportSpec, ...] = (
    ReferenceReportSpec(
        slug="miller",
        title="Miller Contract Bidding Model",
        source="examples/models/miller.yaml",
        source_kind="yaml",
        description=(
            "Consulting-style contract bidding report with row-wise competitor "
            "bids, summary statistics, tail-risk metrics, stoplight thresholds, "
            "sensitivity, tornado chart and declared scenarios."
        ),
        seed=42,
        nsim=2_000,
        formats=("html", "pdf"),
        confidence_levels=(0.90, 0.95),
        risk_tail="upper",
        stoplight_thresholds=(-500.0, 1_000.0),
        scenario_seed=42,
        scenario_nsim=1_000,
        metadata={
            "license": "BSD-3-Clause",
            "description": (
                "Reference Miller contract-bidding simulation with a random "
                "number of competing triangular bids and a row-wise win/loss "
                "calculation."
            ),
        },
        docs_assets={
            "html": "docs/assets/reports/miller-report.html",
            "pdf": "docs/assets/reports/miller-report.pdf",
        },
        preview_asset="docs/assets/reports/miller-report-preview.png",
    ),
    ReferenceReportSpec(
        slug="camera-warranty",
        title="Camera Warranty Cost Model",
        source="examples/camera_warranty.py",
        source_kind="python",
        builder="build_model",
        description=(
            "Warranty claim cost report combining a Gamma camera lifetime, "
            "lognormal replacement cost and discounted company profit."
        ),
        seed=42,
        nsim=5_000,
        formats=("pdf",),
        confidence_levels=(0.90, 0.95),
        risk_tail="lower",
        metadata={
            "title": "Camera Warranty Cost Model",
            "authors": ["scikit-risk maintainers"],
            "organization": "qu4nt",
            "description": (
                "Camera warranty claims with Gamma lifetime and lognormal "
                "replacement cost."
            ),
            "assumptions": [
                "Camera lifetime is Gamma(shape=3, scale=2) years.",
                "Replacement cost is lognormal with median 180 and sigma=0.25.",
                "Failures within the 3-year warranty trigger replacement cost.",
            ],
            "citations": [
                "scikit-risk maintainers (2026). Camera warranty cost model example."
            ],
            "license": "BSD-3-Clause",
        },
        docs_assets={"pdf": "docs/assets/reports/camera-warranty-report.pdf"},
        preview_asset="docs/assets/reports/camera-warranty-report-preview.png",
    ),
    ReferenceReportSpec(
        slug="retirement-planning",
        title="Investing for Retirement (Textbook §16.6)",
        source="examples/retirement_planning.py",
        source_kind="python",
        builder="build_model",
        description=(
            "Textbook retirement-savings report using damped historical "
            "scenarios for T-bills, T-bonds, stocks and inflation."
        ),
        seed=42,
        nsim=5_000,
        formats=("pdf",),
        confidence_levels=(0.90, 0.95),
        risk_tail="lower",
        metadata={
            "title": "Investing for Retirement (Textbook §16.6)",
            "authors": [
                "S. Christian Albright",
                "Wayne L. Winston",
                "Christopher J. Zappe",
            ],
            "description": (
                "Investing for Retirement (Albright, Winston & Zappe, 4th ed., "
                "Example 16.6): damped historical scenarios and real retirement "
                "wealth."
            ),
            "assumptions": [
                "The investor contributes $1,000 at the beginning of each of 40 years.",
                "Portfolio weights are rebalanced annually to fixed T-bill, T-bond and stock weights.",
                "Historical years 1946-2007 are drawn with replacement using damped weights (0.98).",
            ],
            "citations": [
                _TEXTBOOK_CITATION
                + " Example 16.6, §16.3.3, p. 1014; Figures 16.19-16.20, pp. 1015-1016."
            ],
            "license": "BSD-3-Clause",
        },
        docs_assets={"pdf": "docs/assets/reports/retirement-planning-report.pdf"},
        preview_asset="docs/assets/reports/retirement-planning-report-preview.png",
    ),
    ReferenceReportSpec(
        slug="selling-condos",
        title="Selling Condos at Blackstone Development (Textbook §16.9)",
        source="examples/selling_condos.py",
        source_kind="python",
        builder="build_model",
        description=(
            "Textbook condo-marketing report with Poisson monthly demand, "
            "sales bonuses, discounted cash flows and deterministic benchmark."
        ),
        seed=42,
        nsim=5_000,
        formats=("pdf",),
        confidence_levels=(0.90, 0.95),
        risk_tail="lower",
        include_sensitivity=False,
        metadata={
            "title": "Selling Condos at Blackstone Development (Textbook §16.9)",
            "authors": [
                "S. Christian Albright",
                "Wayne L. Winston",
                "Christopher J. Zappe",
            ],
            "description": (
                "Selling Condos at Blackstone Development (Albright, Winston & "
                "Zappe, 4th ed., Example 16.9): Poisson monthly sales, "
                "all-or-nothing bonuses and discounted cash flows."
            ),
            "assumptions": [
                "120 condos are available at $300,000 each with a 10% commission.",
                "Monthly demand is independent Poisson with mean 5.",
                "Marketing and maintenance costs $800 per unsold condo per month.",
                "Year-1 and year-2 bonuses are awarded at the textbook thresholds.",
            ],
            "citations": [
                _TEXTBOOK_CITATION
                + " Example 16.9, §16.4.2, p. 1030; Figures 16.34-16.38, pp. 1031-1034."
            ],
            "license": "BSD-3-Clause",
        },
        docs_assets={"pdf": "docs/assets/reports/selling-condos-report.pdf"},
        preview_asset="docs/assets/reports/selling-condos-report-preview.png",
    ),
    ReferenceReportSpec(
        slug="march-madness",
        title="March Madness (Textbook §16.11)",
        source="examples/march_madness.py",
        source_kind="python",
        builder="build_model",
        description=(
            "Textbook 64-team NCAA tournament report with Normal point spreads "
            "and champion, finalist and semifinalist probabilities."
        ),
        seed=42,
        nsim=5_000,
        formats=("pdf",),
        confidence_levels=(0.90, 0.95),
        risk_tail="upper",
        include_sensitivity=False,
        metadata={
            "title": "March Madness (Textbook §16.11)",
            "authors": [
                "S. Christian Albright",
                "Wayne L. Winston",
                "Christopher J. Zappe",
            ],
            "description": (
                "March Madness (Albright, Winston & Zappe, 4th ed., Example "
                "16.11): 64-team NCAA tournament simulation with Normal point "
                "spreads and champion/finalist/semifinalist tallies."
            ),
            "assumptions": [
                "The 64-team 2009 NCAA field is simulated through 63 single-elimination games.",
                "Each game point differential is Normal with mean equal to the Sagarin rating difference and standard deviation 10.",
                "Game outcomes are conditionally independent given the fixed pre-tournament ratings.",
            ],
            "citations": [
                _TEXTBOOK_CITATION
                + " Example 16.11, §16.5.2, p. 1039; Figures 16.40-16.42, pp. 1041-1043."
            ],
            "license": "BSD-3-Clause",
        },
        docs_assets={"pdf": "docs/assets/reports/march-madness-report.pdf"},
        preview_asset="docs/assets/reports/march-madness-report-preview.png",
    ),
)

_SPEC_BY_SLUG = {spec.slug: spec for spec in REFERENCE_REPORTS}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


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


def _rel(path: Path) -> str:
    return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()


def list_specs() -> tuple[ReferenceReportSpec, ...]:
    """Return all registered reference report specifications."""
    return REFERENCE_REPORTS


def select_specs(selection: Sequence[str] | None) -> tuple[ReferenceReportSpec, ...]:
    """Resolve ``--only`` values to report specifications."""
    if not selection:
        return REFERENCE_REPORTS
    selected: list[str] = []
    for item in selection:
        for token in str(item).split(","):
            slug = token.strip().lower()
            if not slug:
                continue
            if slug not in _SPEC_BY_SLUG:
                available = ", ".join(_SPEC_BY_SLUG)
                raise ValueError(
                    f"Unknown reference report {token.strip()!r}; available: {available}"
                )
            if slug not in selected:
                selected.append(slug)
    if not selected:
        raise ValueError("At least one reference report slug is required.")
    return tuple(_SPEC_BY_SLUG[slug] for slug in selected)


def _load_model_for_spec(spec: ReferenceReportSpec) -> Any:
    source_path = (REPO_ROOT / spec.source).resolve()
    if spec.source_kind == "yaml":
        return load_model(source_path)
    if spec.source_kind == "python":
        module_name = "examples." + source_path.stem
        module = importlib.import_module(module_name)
        builder_name = spec.builder or "build_model"
        builder = getattr(module, builder_name, None)
        if not callable(builder):
            raise AttributeError(
                f"{spec.source} does not define callable {builder_name!r}."
            )
        return builder(seed=spec.seed, nsim=spec.nsim)
    raise ValueError(
        f"Unsupported source_kind {spec.source_kind!r} for report {spec.slug!r}."
    )


def _stabilize_result_provenance(result: Any, spec: ReferenceReportSpec) -> None:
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
    model_info["path"] = spec.source
    provenance["model"] = model_info
    result.provenance = provenance


def _build_result(spec: ReferenceReportSpec) -> tuple[Any, Any, Any | None]:
    model = _load_model_for_spec(spec)
    result = model.run(seed=spec.seed, nsim=spec.nsim)
    _stabilize_result_provenance(result, spec)
    scenarios = None
    if spec.scenario_seed is not None and getattr(model, "declared_scenarios", None):
        scenarios = model.run_declared_scenarios(
            seed=spec.scenario_seed,
            nsim=spec.scenario_nsim,
        )
    return model, result, scenarios


def _copy_source_bundle(spec: ReferenceReportSpec, output_dir: Path) -> None:
    source = REPO_ROOT / spec.source
    target_name = "model.yaml" if spec.source_kind == "yaml" else source.name
    target = output_dir / "source" / target_name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)


def _generate_preview(
    artifacts: Any,
    output_dir: Path,
) -> str:
    target = output_dir / "preview.png"
    pdf_path = artifacts.rendered.get("pdf")
    pdftoppm = shutil.which("pdftoppm")
    if pdf_path is not None and Path(pdf_path).is_file() and pdftoppm:
        prefix = output_dir / ".preview"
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
        if completed.returncode == 0 and generated.is_file():
            generated.replace(target)
            return "pdf-first-page"
    figures_dir = output_dir / "figures"
    if figures_dir.is_dir():
        figures = sorted(figures_dir.glob("*.png"))
        if figures:
            shutil.copyfile(figures[0], target)
            return "figure-fallback"
    html_path = artifacts.rendered.get("html")
    if html_path is not None and Path(html_path).is_file():
        raise RuntimeError(
            "Cannot generate a preview image without PDF rendering or report figures "
            f"for {output_dir}."
        )
    raise RuntimeError(
        f"No rendered report or figure available for preview in {output_dir}."
    )


def _artifact_checksums(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): _sha256_file(path)
        for path in sorted(root.rglob("*"), key=lambda item: item.as_posix())
        if path.is_file() and path.name != REFERENCE_METADATA_FILENAME
    }


_HEX_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


def _mask_checksum_tree(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _mask_checksum_tree(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_mask_checksum_tree(item) for item in value]
    if isinstance(value, str) and _HEX_HASH_RE.fullmatch(value):
        return "<platform-dependent>"
    return value


def _normalize_result_checksums(value: Any) -> Any:
    if isinstance(value, Mapping):
        normalized: dict[Any, Any] = {}
        for key, item in value.items():
            if key == "result_checksum" and isinstance(item, str):
                normalized[key] = "<platform-dependent>"
            elif key == "result_checksums":
                normalized[key] = _mask_checksum_tree(item)
            else:
                normalized[key] = _normalize_result_checksums(item)
        return normalized
    if isinstance(value, list):
        return [_normalize_result_checksums(item) for item in value]
    return value


def _report_drift_payload(payload: Mapping[str, Any]) -> dict[str, Any]:
    keys = (
        "metadata",
        "model",
        "run",
        "tables",
        "figures",
        "bibliography",
        "layout",
        "branding",
        "analysis",
    )
    projection = {key: payload.get(key) for key in keys}
    # Result hashes include raw floating-point arrays; last-bit libm/CPU
    # differences on another platform can change them even when the model,
    # numeric tables and all other report content match. Preserve checksum
    # structure (node/output keys and format labels) but mask hash values.
    return _normalize_result_checksums(projection)


def _is_real_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _diff_paths(left: Any, right: Any, prefix: str = "") -> list[str]:
    if _is_real_number(left) and _is_real_number(right):
        left_number = float(left)
        right_number = float(right)
        if math.isfinite(left_number) and math.isfinite(right_number):
            if math.isclose(
                left_number,
                right_number,
                rel_tol=_DRIFT_REL_TOL,
                abs_tol=_DRIFT_ABS_TOL,
            ):
                return []
            return [prefix or "<root>"]
        if left_number == right_number:
            return []
        return [prefix or "<root>"]
    if type(left) is not type(right):
        return [prefix or "<root>"]
    if isinstance(left, Mapping) and isinstance(right, Mapping):
        differences: list[str] = []
        for key in sorted(set(left) | set(right), key=str):
            path = f"{prefix}.{key}" if prefix else str(key)
            if key not in left or key not in right:
                differences.append(path)
            else:
                differences.extend(_diff_paths(left[key], right[key], path))
            if len(differences) >= 12:
                return differences
        return differences
    if isinstance(left, list) and isinstance(right, list):
        differences = []
        if len(left) != len(right):
            differences.append(f"{prefix} (length {len(left)} != {len(right)})")
        for index, (a, b) in enumerate(zip(left, right, strict=False)):
            differences.extend(_diff_paths(a, b, f"{prefix}[{index}]"))
            if len(differences) >= 12:
                break
        return differences
    if left != right:
        return [prefix or "<root>"]
    return []


def _normalize_quarto_source_text(relative: str, text: str) -> str:
    """Mask environment-dependent values in generated Quarto source sections.

    The provenance section includes the run-manifest digest (which changes when
    platform or package environment fields change) and the appendices include
    the environment snapshot. Everything else in the generated sections is
    deterministic and is compared to detect report-template drift.
    """
    normalized = relative.replace("\\", "/")
    if normalized.endswith("_sections/provenance.qmd"):
        text = re.sub(
            r"^\| Result checksum \| [0-9a-f]{64} \|$",
            "| Result checksum | <platform-dependent> |",
            text,
            flags=re.MULTILINE,
        )
        text = re.sub(
            r"^\| Manifest SHA-256 \| [0-9a-f]{64} \|$",
            "| Manifest SHA-256 | <environment-dependent> |",
            text,
            flags=re.MULTILINE,
        )
    if normalized.endswith("_sections/appendices.qmd"):
        text = re.sub(
            r"^- Python: .+$",
            "- Python: <environment-dependent>",
            text,
            flags=re.MULTILINE,
        )
        text = re.sub(
            r"^- Platform: .+$",
            "- Platform: <environment-dependent>",
            text,
            flags=re.MULTILINE,
        )
        lines: list[str] = []
        in_package_table = False
        for line in text.splitlines(keepends=True):
            stripped = line.strip()
            if stripped == "| Package | Version |":
                in_package_table = True
                lines.append(line)
                continue
            if in_package_table:
                if stripped == "| --- | --- |":
                    lines.append(line)
                    continue
                cells = [cell.strip() for cell in stripped.strip("|").split("|")]
                if (
                    stripped.startswith("|")
                    and stripped.endswith("|")
                    and len(cells) == 2
                ):
                    # Optional extras installed in a contributor environment can
                    # add or remove package rows; ignore the entire snapshot body.
                    continue
                in_package_table = False
            lines.append(line)
        text = "".join(lines)
    return text


_TEXT_SOURCE_SUFFIXES = {
    ".bib",
    ".css",
    ".md",
    ".qmd",
    ".txt",
    ".yaml",
    ".yml",
}
_IGNORED_SOURCE_DRIFT_FILES = {"manifest.json", "report.json"}


def _quarto_source_drift(
    committed_source: Path,
    generated_source: Path,
) -> list[str]:
    """Return human-readable drift paths between two expanded Quarto bundles."""
    drift: list[str] = []

    def _files(root: Path) -> set[str]:
        if not root.is_dir():
            return set()
        return {
            path.relative_to(root).as_posix()
            for path in root.rglob("*")
            if path.is_file()
        }

    committed_files = _files(committed_source)
    generated_files = _files(generated_source)
    for relative in sorted(committed_files - generated_files):
        drift.append(f"quarto-source/{relative} (missing from regenerated report)")
    for relative in sorted(generated_files - committed_files):
        drift.append(f"quarto-source/{relative} (missing from committed report)")
    for relative in sorted(committed_files & generated_files):
        if relative in _IGNORED_SOURCE_DRIFT_FILES:
            continue
        if Path(relative).suffix.lower() not in _TEXT_SOURCE_SUFFIXES:
            continue
        committed = (committed_source / relative).read_text(encoding="utf-8")
        generated = (generated_source / relative).read_text(encoding="utf-8")
        if _normalize_quarto_source_text(
            relative, committed
        ) != _normalize_quarto_source_text(relative, generated):
            drift.append(f"quarto-source/{relative}")
    return drift


def _generate_in_directory(
    spec: ReferenceReportSpec,
    output_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    model, result, scenarios = _build_result(spec)
    artifacts = render_report(
        model,
        result,
        output_dir,
        formats=spec.formats,
        metadata=dict(spec.metadata) if spec.metadata else None,
        audience="consulting",
        include_sensitivity=spec.include_sensitivity,
        include_figures=True,
        confidence_levels=spec.confidence_levels,
        risk_tail=spec.risk_tail,
        stoplight_thresholds=spec.stoplight_thresholds,
        stoplight_tail=spec.stoplight_tail,
        scenarios=scenarios,
        keep_source=True,
        overwrite=True,
    )
    _copy_source_bundle(spec, output_dir)
    preview_scheme = None
    if spec.preview_asset:
        preview_scheme = _generate_preview(artifacts, output_dir)
    report_contract = json.loads(artifacts.report_json.read_text(encoding="utf-8"))
    manifest = json.loads(artifacts.manifest_path.read_text(encoding="utf-8"))
    citations = report_contract.get("metadata", {}).get("citations", [])
    docs_assets: dict[str, str] = {}
    for format_name in spec.formats:
        asset = spec.docs_assets.get(format_name)
        if asset is None:
            raise ValueError(
                f"Report {spec.slug!r} format {format_name!r} has no docs asset mapping."
            )
        docs_path = (REPO_ROOT / asset).resolve()
        if DOCS_REPORTS_DIR.resolve() not in docs_path.parents:
            raise ValueError(
                f"Docs asset {asset!r} for report {spec.slug!r} must be under "
                f"{_rel(DOCS_REPORTS_DIR)}."
            )
        rendered_path = artifacts.rendered.get(format_name)
        if rendered_path is None or not Path(rendered_path).is_file():
            raise FileNotFoundError(
                f"Rendered {format_name!r} artifact missing for report {spec.slug!r}."
            )
        docs_assets[asset] = _sha256_file(Path(rendered_path))
    artifact_checksums = _artifact_checksums(output_dir)
    preview_payload = None
    if spec.preview_asset:
        preview_payload = {
            "path": spec.preview_asset,
            "scheme": preview_scheme,
            "sha256": _sha256_file(output_dir / "preview.png"),
        }
    metadata_payload = {
        "kind": REPORT_METADATA_KIND,
        "format_version": REPORT_METADATA_VERSION,
        "slug": spec.slug,
        "title": report_contract.get("metadata", {}).get("title") or spec.title,
        "description": report_contract.get("metadata", {}).get("description")
        or spec.description,
        "source": spec.source,
        "source_kind": spec.source_kind,
        "seed": report_contract.get("run", {}).get("seed"),
        "nsim": report_contract.get("run", {}).get("nsim"),
        "sampling_method": report_contract.get("run", {}).get("sampling_method"),
        "model_hash": report_contract.get("model", {}).get("hash"),
        "result_checksum": report_contract.get("run", {}).get("result_checksum"),
        "reference_timestamp": REFERENCE_TIMESTAMP,
        "formats": list(spec.formats),
        "license": spec.license,
        "citations": list(citations),
        "docs_assets": docs_assets,
        "preview": preview_payload,
        "artifacts": artifact_checksums,
        "manifest_version": manifest.get("manifest_version"),
        "report_kind": report_contract.get("kind"),
    }
    return report_contract, metadata_payload


def _format_suffix(format_name: str) -> str:
    return {"html": ".html", "pdf": ".pdf", "docx": ".docx"}[format_name]


def _docs_asset_source(staging: Path, spec: ReferenceReportSpec, asset: str) -> Path:
    for format_name in spec.formats:
        if spec.docs_assets.get(format_name) == asset:
            return staging / f"report{_format_suffix(format_name)}"
    raise KeyError(asset)


def _write_report_artifacts(
    spec: ReferenceReportSpec,
) -> dict[str, Any]:
    destination = REPORTS_DIR / spec.slug
    with tempfile.TemporaryDirectory(prefix=f"skrisk-reference-{spec.slug}-") as temp:
        staging = Path(temp) / "report"
        staging.mkdir(parents=True, exist_ok=True)
        _contract, metadata_payload = _generate_in_directory(spec, staging)
        _write_json(staging / REFERENCE_METADATA_FILENAME, metadata_payload)
        for asset in metadata_payload["docs_assets"]:
            source = _docs_asset_source(staging, spec, asset)
            target = REPO_ROOT / asset
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        if spec.preview_asset:
            preview_source = staging / "preview.png"
            preview_target = REPO_ROOT / spec.preview_asset
            preview_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(preview_source, preview_target)
        if destination.exists():
            shutil.rmtree(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(staging, destination)
    _update_report_catalog()
    return metadata_payload


def _verify_committed_metadata(
    spec: ReferenceReportSpec, metadata: Mapping[str, Any]
) -> list[str]:
    errors: list[str] = []
    destination = REPORTS_DIR / spec.slug
    if not destination.is_dir():
        return [f"{spec.slug}: committed report directory is missing: {destination}"]
    for relative, expected_hash in sorted((metadata.get("artifacts") or {}).items()):
        path = destination / Path(relative)
        if not path.is_file():
            errors.append(f"{spec.slug}: missing committed artifact {relative}")
            continue
        actual = _sha256_file(path)
        if actual != expected_hash:
            errors.append(
                f"{spec.slug}: committed artifact checksum mismatch for {relative}"
            )
    for asset, expected_hash in sorted((metadata.get("docs_assets") or {}).items()):
        path = REPO_ROOT / asset
        if not path.is_file():
            errors.append(f"{spec.slug}: missing docs download asset {asset}")
            continue
        actual = _sha256_file(path)
        if actual != expected_hash:
            errors.append(f"{spec.slug}: docs download checksum mismatch for {asset}")
        matching_report = [
            f"report{_format_suffix(format_name)}"
            for format_name, candidate in spec.docs_assets.items()
            if candidate == asset
        ]
        if matching_report and matching_report[0] in (metadata.get("artifacts") or {}):
            if expected_hash != metadata["artifacts"][matching_report[0]]:
                errors.append(
                    f"{spec.slug}: docs asset {asset} does not match committed "
                    f"{matching_report[0]}"
                )
    preview = metadata.get("preview")
    if spec.preview_asset:
        if (
            not isinstance(preview, Mapping)
            or preview.get("path") != spec.preview_asset
        ):
            errors.append(f"{spec.slug}: reference-metadata preview path mismatch")
        preview_path = REPO_ROOT / spec.preview_asset
        if not preview_path.is_file() or preview_path.stat().st_size == 0:
            errors.append(f"{spec.slug}: missing preview image {spec.preview_asset}")
        elif isinstance(preview, Mapping) and preview.get("sha256") is not None:
            if _sha256_file(preview_path) != preview.get("sha256"):
                errors.append(
                    f"{spec.slug}: docs preview image checksum mismatch for "
                    f"{spec.preview_asset}"
                )
            report_preview = destination / "preview.png"
            if not report_preview.is_file() or _sha256_file(
                report_preview
            ) != preview.get("sha256"):
                errors.append(
                    f"{spec.slug}: committed report preview.png does not match docs preview"
                )
    else:
        if preview is not None:
            errors.append(f"{spec.slug}: unexpected preview metadata")
    if not (destination / "quarto-source" / "report.qmd").is_file():
        errors.append(f"{spec.slug}: missing Quarto source bundle report.qmd")
    if not (destination / "quarto-source" / "report.json").is_file():
        errors.append(f"{spec.slug}: missing Quarto source bundle report.json")
    source_path = REPO_ROOT / spec.source
    source_name = "model.yaml" if spec.source_kind == "yaml" else source_path.name
    bundled_source = destination / "source" / source_name
    if not bundled_source.is_file():
        errors.append(f"{spec.slug}: missing source bundle {_rel(bundled_source)}")
    elif _sha256_file(bundled_source) != _sha256_file(source_path):
        errors.append(
            f"{spec.slug}: bundled source {_rel(bundled_source)} is out of date"
        )
    source_bundle_dir = destination / "quarto-source"
    if source_bundle_dir.is_dir():
        for bundled in sorted(source_bundle_dir.rglob("*")):
            if not bundled.is_file():
                continue
            relative = bundled.relative_to(source_bundle_dir)
            counterpart = destination / relative
            if counterpart.is_file() and _sha256_file(bundled) != _sha256_file(
                counterpart
            ):
                errors.append(
                    f"{spec.slug}: quarto-source/{relative.as_posix()} does not "
                    "match committed root artifact"
                )
    report_path = destination / "report.json"
    if report_path.is_file():
        committed_report = json.loads(report_path.read_text(encoding="utf-8"))
        report_checksum = (committed_report.get("run") or {}).get("result_checksum")
        if metadata.get("result_checksum") != report_checksum:
            errors.append(
                f"{spec.slug}: reference-metadata result_checksum does not match "
                "committed report.json"
            )
    catalog_path = REPORTS_DIR / REPORT_CATALOG_FILENAME
    if not catalog_path.is_file():
        errors.append(f"{spec.slug}: missing report catalog {_rel(catalog_path)}")
    else:
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        entries = {
            entry.get("slug"): entry
            for entry in catalog.get("reports", [])
            if isinstance(entry, Mapping)
        }
        expected_entry = _catalog_entry(spec, metadata)
        actual_entry = entries.get(spec.slug)
        if actual_entry != expected_entry:
            errors.append(
                f"{spec.slug}: report catalog entry drift in {_rel(catalog_path)}"
            )
    return errors


def _check_spec(spec: ReferenceReportSpec, *, strict_bytes: bool = False) -> list[str]:
    errors: list[str] = []
    destination = REPORTS_DIR / spec.slug
    committed_metadata_path = destination / REFERENCE_METADATA_FILENAME
    committed_report_path = destination / "report.json"
    if not committed_metadata_path.is_file():
        return [f"{spec.slug}: missing {committed_metadata_path}"]
    if not committed_report_path.is_file():
        return [f"{spec.slug}: missing {committed_report_path}"]
    committed_metadata = json.loads(committed_metadata_path.read_text(encoding="utf-8"))
    committed_contract = json.loads(committed_report_path.read_text(encoding="utf-8"))
    errors.extend(_verify_committed_metadata(spec, committed_metadata))
    with tempfile.TemporaryDirectory(
        prefix=f"skrisk-reference-check-{spec.slug}-"
    ) as temp:
        staging = Path(temp) / "report"
        staging.mkdir(parents=True, exist_ok=True)
        generated_contract, generated_metadata = _generate_in_directory(spec, staging)
        drift = _diff_paths(
            _report_drift_payload(committed_contract),
            _report_drift_payload(generated_contract),
        )
        if drift:
            errors.append(
                f"{spec.slug}: report content drift detected at: " + ", ".join(drift)
            )
        source_drift = _quarto_source_drift(
            destination / "quarto-source",
            staging / "quarto-source",
        )
        if source_drift:
            errors.append(
                f"{spec.slug}: Quarto source drift detected at: "
                + ", ".join(source_drift)
            )
        stable_fields = (
            "kind",
            "format_version",
            "slug",
            "title",
            "description",
            "source",
            "source_kind",
            "seed",
            "nsim",
            "sampling_method",
            "model_hash",
            "reference_timestamp",
            "formats",
            "license",
            "citations",
        )
        for field_name in stable_fields:
            if committed_metadata.get(field_name) != generated_metadata.get(field_name):
                errors.append(
                    f"{spec.slug}: reference-metadata field {field_name!r} "
                    "does not match regenerated report"
                )
        if set((committed_metadata.get("docs_assets") or {}).keys()) != set(
            generated_metadata.get("docs_assets", {}).keys()
        ):
            errors.append(f"{spec.slug}: docs asset list mismatch")
        if strict_bytes:
            for format_name in spec.formats:
                relative = f"report{_format_suffix(format_name)}"
                committed = destination / relative
                generated = staging / relative
                if not committed.is_file() or not generated.is_file():
                    errors.append(f"{spec.slug}: missing {relative} for byte check")
                elif _sha256_file(committed) != _sha256_file(generated):
                    errors.append(
                        f"{spec.slug}: rendered {relative} differs from regenerated bytes"
                    )
            for relative, expected_hash in sorted(
                (committed_metadata.get("artifacts") or {}).items()
            ):
                generated_file = staging / Path(relative)
                if (
                    generated_file.is_file()
                    and _sha256_file(generated_file) != expected_hash
                ):
                    if relative.startswith("quarto-source/") or relative in {
                        "report.json",
                        "manifest.json",
                        "references.bib",
                    }:
                        errors.append(
                            f"{spec.slug}: deterministic artifact {relative} differs"
                        )
    return errors


def _catalog_entry(
    spec: ReferenceReportSpec, metadata: Mapping[str, Any]
) -> dict[str, Any]:
    metadata_path = REPORTS_DIR / spec.slug / REFERENCE_METADATA_FILENAME
    return {
        "slug": metadata.get("slug"),
        "title": metadata.get("title"),
        "description": metadata.get("description"),
        "source": metadata.get("source"),
        "source_kind": metadata.get("source_kind"),
        "seed": metadata.get("seed"),
        "nsim": metadata.get("nsim"),
        "model_hash": metadata.get("model_hash"),
        "result_checksum": metadata.get("result_checksum"),
        "formats": metadata.get("formats"),
        "license": metadata.get("license"),
        "citations": metadata.get("citations"),
        "report_dir": _rel(REPORTS_DIR / spec.slug),
        "reference_metadata": _rel(metadata_path),
        "quarto_source": _rel(REPORTS_DIR / spec.slug / "quarto-source"),
        "docs_assets": metadata.get("docs_assets"),
        "preview": metadata.get("preview"),
    }


def _build_report_catalog() -> dict[str, Any]:
    reports: list[dict[str, Any]] = []
    for spec in REFERENCE_REPORTS:
        metadata_path = REPORTS_DIR / spec.slug / REFERENCE_METADATA_FILENAME
        if not metadata_path.is_file():
            continue
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        reports.append(_catalog_entry(spec, metadata))
    return {
        "kind": REPORT_CATALOG_KIND,
        "format_version": REPORT_METADATA_VERSION,
        "reference_timestamp": REFERENCE_TIMESTAMP,
        "reports": reports,
    }


def _update_report_catalog() -> Path:
    target = REPORTS_DIR / REPORT_CATALOG_FILENAME
    _write_json(target, _build_report_catalog())
    return target


def _print_report_list() -> None:
    for spec in REFERENCE_REPORTS:
        assets = ", ".join(spec.docs_assets.values())
        print(f"{spec.slug:20s} {spec.source_kind:6s} {spec.source:40s} {assets}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--write",
        action="store_true",
        help="Regenerate report artifacts, docs downloads and previews.",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="Regenerate in a temporary directory and fail on artifact drift.",
    )
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="SLUG[,SLUG]",
        help="Generate/check selected report slugs (repeatable or comma-separated).",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List available reference reports and exit.",
    )
    parser.add_argument(
        "--strict-bytes",
        action="store_true",
        help=(
            "With --check, also require byte-identical rendered HTML/PDF artifacts "
            "(use in a pinned generation environment)."
        ),
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.list:
        _print_report_list()
        return 0
    if not args.write and not args.check:
        build_parser().print_usage(sys.stderr)
        sys.stderr.write("Specify --write, --check or --list.\n")
        return 2
    if args.strict_bytes and not args.check:
        sys.stderr.write("--strict-bytes is only valid with --check.\n")
        return 2
    try:
        specs = select_specs(args.only)
    except ValueError as exc:
        sys.stderr.write(f"generate_reference_reports: {exc}\n")
        return 2
    if args.write:
        for spec in specs:
            metadata = _write_report_artifacts(spec)
            print(
                f"Wrote {spec.slug}: model_hash={metadata.get('model_hash')} "
                f"result_checksum={metadata.get('result_checksum')} "
                f"artifacts={len(metadata.get('artifacts', {}))}"
            )
        return 0
    all_errors: list[str] = []
    for spec in specs:
        errors = _check_spec(spec, strict_bytes=args.strict_bytes)
        if errors:
            all_errors.extend(errors)
        else:
            print(f"OK {spec.slug}: artifacts match current reference results")
    if all_errors:
        for error in all_errors:
            sys.stderr.write(f"DRIFT {error}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
