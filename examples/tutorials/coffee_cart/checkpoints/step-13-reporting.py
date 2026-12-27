#!/usr/bin/env python3
"""Riverbend Coffee chapter 13: report bundles, branding and Quarto rendering."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

from skrisk import (
    InvalidParameterError,
    build_report_bundle,
    copy_report_template,
    load_model,
    load_report_bundle,
    render_report,
    write_report_bundle,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
CHECKPOINT_YAML_PATH = TUTORIAL_ROOT / "checkpoints" / "step-11-yaml-cli.yaml"
REFERENCES_PATH = TUTORIAL_ROOT / "references.bib"
BRAND_PATH = TUTORIAL_ROOT / "branding" / "riverbend-brand.yml"
METADATA_PATH = TUTORIAL_ROOT / "reference-metadata.json"
REPORTS_DIR = TUTORIAL_ROOT / "reports"
TARGET = 2_000.0


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    model = load_model(CHECKPOINT_YAML_PATH)
    result = model.run()
    scenarios = model.run_declared_scenarios(
        nodes=["total_profit"],
        seed=42,
        nsim=4_096,
        confidence_levels=(0.90, 0.95),
        tail="lower",
        targets={"total_profit": TARGET},
        stoplight_thresholds={"total_profit": (0.0, TARGET)},
    )
    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    reference_checksum = metadata["model"]["result_checksum"]
    assert metadata["model"]["model_hash"] == model.model_hash
    assert isinstance(reference_checksum, str) and len(reference_checksum) == 64
    int(reference_checksum, 16)
    committed_checksums_ok = all(
        (REPORTS_DIR / relative).is_file() and _sha256(REPORTS_DIR / relative) == digest
        for relative, digest in metadata["report"]["artifacts"].items()
    )
    assert committed_checksums_ok
    assert metadata["report"]["formats"] == ["html", "pdf", "docx"]
    committed_contract = load_report_bundle(REPORTS_DIR / "report.json")
    assert committed_contract.data["model"]["hash"] == model.model_hash
    assert committed_contract.data["run"]["result_checksum"] == reference_checksum
    assert committed_contract.data["layout"]["audience"] == "consulting"
    assert committed_contract.data["model_dag"]["enabled"] is True
    assert committed_contract.data["branding"]["logo_width"] == "20%"

    with tempfile.TemporaryDirectory(prefix="riverbend-step-13-") as raw:
        work = Path(raw)
        bundle = build_report_bundle(
            model,
            result,
            bibliography=REFERENCES_PATH,
            scenarios=scenarios,
            confidence_levels=(0.90, 0.95),
            risk_tail="lower",
            stoplight_thresholds=(0.0, TARGET),
            stoplight_tail="lower",
            outputs=["total_profit"],
            audience="consulting",
        )
        bundle_data = bundle.to_dict()
        assert bundle_data["kind"] == "skrisk.report-bundle"
        assert bundle_data["format_version"] == 1
        assert bundle_data["model"]["hash"] == model.model_hash
        assert bundle_data["run"]["result_checksum"] == result.result_checksum
        assert bundle_data["model_dag"]["enabled"] is True
        assert len(bundle_data["tables"]["scenarios"]) == 5
        assert bundle_data["tables"]["stoplight"]
        assert bundle_data["bibliography"]["entries"]
        assert bundle_data["layout"]["sections"][0] == "cover"
        assert bundle_data["layout"]["sections"][-1] == "bibliography"
        assert load_report_bundle(bundle.to_json()).to_dict() == bundle_data

        bundle_dir = work / "bundle"
        write_report_bundle(bundle, bundle_dir)
        assert (bundle_dir / "report.json").is_file()
        assert (bundle_dir / "manifest.json").is_file()
        assert (bundle_dir / "references.bib").is_file()
        assert (bundle_dir / "model_dag.svg").is_file()
        assert (bundle_dir / "model_dag.png").is_file()
        assert (bundle_dir / "figures" / "total_profit_histogram.png").is_file()

        template_dir = copy_report_template(work / "template")
        styles = (template_dir / "styles.css").read_text(encoding="utf-8")
        cover_rule = styles.split(".report-cover img {", 1)[1].split("}", 1)[0]
        assert "height: auto;" in cover_rule
        assert "width: auto;" in cover_rule
        assert "max-width: 100%;" in cover_rule
        assert "object-fit: contain;" in cover_rule
        assert (template_dir / "report.qmd").is_file()
        logo_css_guard = True

        try:
            render_report(
                model,
                result,
                work / "bad-executable",
                formats="html",
                executable=True,
            )
        except InvalidParameterError as exc:
            assert "academic manuscript template" in str(exc)
            executable_guard = True
        else:  # pragma: no cover - defensive assertion
            raise AssertionError("Executable mode must require academic template.")

        try:
            render_report(
                model,
                result,
                work / "missing-quarto",
                formats="html",
                quarto=work / "missing-quarto-cli",
            )
        except FileNotFoundError as exc:
            missing_quarto_guidance = "quarto" in str(exc).lower()
            assert missing_quarto_guidance
        else:  # pragma: no cover - defensive assertion
            raise AssertionError("Missing Quarto must raise an actionable error.")

        quarto = shutil.which("quarto")
        rendered_formats: tuple[str, ...] = ()
        html_checked = False
        if quarto is None:
            render_status = (
                "Quarto render: skipped (install Quarto from "
                "https://quarto.org/docs/get-started/)"
            )
        else:
            output_dir = work / "render"
            rendered = render_report(
                model,
                result,
                output_dir,
                formats=("html",),
                brand_file=BRAND_PATH,
                bibliography=REFERENCES_PATH,
                scenarios=scenarios,
                confidence_levels=(0.90, 0.95),
                risk_tail="lower",
                stoplight_thresholds=(0.0, TARGET),
                stoplight_tail="lower",
                outputs=["total_profit"],
                audience="consulting",
                overwrite=True,
            )
            rendered_formats = tuple(sorted(rendered.rendered))
            html_path = rendered.rendered["html"]
            html = html_path.read_text(encoding="utf-8")
            assert "Riverbend Coffee: second cart and festival contract" in html
            assert "Model structure" in html
            assert "Executive summary" in html
            assert "Scenario comparison" in html
            assert "Tutorial reference" in html
            assert result.result_checksum in html
            assert "2f4f3a" in html.lower()
            report_contract = json.loads(
                rendered.report_json.read_text(encoding="utf-8")
            )
            assert report_contract["branding"]["name"] == "Riverbend Coffee"
            assert report_contract["branding"]["logo_width"] == "20%"
            assert report_contract["model_dag"]["enabled"] is True
            html_checked = True
            render_status = (
                f"Quarto render: formats={','.join(rendered_formats)} "
                f"report_json={rendered.report_json.name}"
            )
        assert Path(REPORTS_DIR / "report.html").is_file()
        assert Path(REPORTS_DIR / "report.pdf").read_bytes().startswith(b"%PDF")
        with zipfile.ZipFile(REPORTS_DIR / "report.docx") as archive:
            assert "word/document.xml" in archive.namelist()

    print(f"Nodes: {len(model.node_names)}")
    print(f"Model hash: {model.model_hash}")
    print(f"Result checksum: {result.result_checksum}")
    print(f"Bundle kind: {bundle_data['kind']} version={bundle_data['format_version']}")
    print(
        "Bundle sections: "
        f"{len(bundle_data['layout']['sections'])} "
        f"scenario_records={len(bundle_data['tables']['scenarios'])} "
        f"bibliography_entries={len(bundle_data['bibliography']['entries'])}"
    )
    print(
        "Model DAG: "
        f"enabled={bundle_data['model_dag']['enabled']} "
        f"node_count={bundle_data['model_dag']['node_count']} "
        f"edge_count={bundle_data['model_dag']['edge_count']}"
    )
    print(f"Brand: {bundle_data['branding']['name']} logo_width 20%")
    print(f"Logo aspect-ratio CSS guard: {logo_css_guard}")
    print(f"Executable mode guard: {executable_guard}")
    print(f"Missing Quarto guidance: {missing_quarto_guidance}")
    print(
        "Committed report artifacts: html, pdf, docx; "
        f"sections={len(committed_contract.data['layout']['sections'])}"
    )
    print(f"Committed report checksums verified: {committed_checksums_ok}")
    print(render_status)
    print(f"Rendered HTML checked: {html_checked}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
