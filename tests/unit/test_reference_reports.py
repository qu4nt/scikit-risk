import copy
import hashlib
import importlib.util
import json
import sys
import tomllib
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "generate_reference_reports.py"


def _load_generator():
    name = "_skrisk_generate_reference_reports"
    existing = sys.modules.get(name)
    if existing is not None:
        return existing
    spec = importlib.util.spec_from_file_location(name, SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_reference_report_registry_and_selection(capsys):
    generator = _load_generator()
    specs = generator.list_specs()
    slugs = [spec.slug for spec in specs]
    assert len(slugs) == len(set(slugs))
    assert {
        "miller",
        "camera-warranty",
        "retirement-planning",
        "selling-condos",
        "march-madness",
    } <= set(slugs)
    for spec in specs:
        assert (REPO_ROOT / spec.source).is_file(), spec.source
        assert spec.formats
        assert set(spec.docs_assets) == set(spec.formats)
        assert spec.preview_asset is not None
        assert spec.preview_asset.startswith("docs/assets/reports/")
        assert spec.license == "BSD-3-Clause"
        assert spec.metadata.get("citations") or spec.source_kind == "yaml"
    miller = next(spec for spec in specs if spec.slug == "miller")
    assert set(miller.formats) == {"html", "pdf"}
    assert generator.select_specs(["miller,camera-warranty"]) == (
        specs[slugs.index("miller")],
        specs[slugs.index("camera-warranty")],
    )
    with pytest.raises(ValueError, match="Unknown reference report"):
        generator.select_specs(["missing"])
    with pytest.raises(ValueError, match="At least one"):
        generator.select_specs([","])
    assert generator.main(["--list"]) == 0
    output = capsys.readouterr().out
    for slug in slugs:
        assert slug in output


def test_committed_reference_reports_have_provenance_checksums_and_sources():
    generator = _load_generator()
    catalog_path = REPO_ROOT / "examples" / "reports" / "index.json"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    assert catalog["kind"] == generator.REPORT_CATALOG_KIND
    assert catalog["format_version"] == generator.REPORT_METADATA_VERSION
    catalog_by_slug = {entry["slug"]: entry for entry in catalog["reports"]}
    assert set(catalog_by_slug) == {spec.slug for spec in generator.list_specs()}

    for spec in generator.list_specs():
        report_dir = REPO_ROOT / "examples" / "reports" / spec.slug
        metadata_path = report_dir / "reference-metadata.json"
        report_path = report_dir / "report.json"
        manifest_path = report_dir / "manifest.json"
        assert metadata_path.is_file(), spec.slug
        assert report_path.is_file(), spec.slug
        assert manifest_path.is_file(), spec.slug
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        report = json.loads(report_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        assert metadata["kind"] == generator.REPORT_METADATA_KIND
        assert metadata["format_version"] == generator.REPORT_METADATA_VERSION
        assert metadata["slug"] == spec.slug
        assert metadata["seed"] == spec.seed
        assert metadata["nsim"] == spec.nsim
        assert metadata["seed"] == report["run"]["seed"]
        assert metadata["nsim"] == report["run"]["nsim"]
        assert metadata["model_hash"] == report["model"]["hash"]
        assert metadata["model_hash"] == manifest["model_hash"]
        assert metadata["result_checksum"] == report["run"]["result_checksum"]
        assert metadata["result_checksum"] == manifest["result_checksum"]
        assert metadata["reference_timestamp"] == generator.REFERENCE_TIMESTAMP
        assert report["provenance"]["timestamps"]["manifest_created_at"] == (
            generator.REFERENCE_TIMESTAMP
        )
        assert metadata["license"] == spec.license
        assert metadata["citations"]
        assert metadata["formats"] == list(spec.formats)

        assert set(metadata["docs_assets"]) == set(spec.docs_assets.values())
        for asset, digest in metadata["docs_assets"].items():
            path = REPO_ROOT / asset
            assert path.is_file(), asset
            assert _sha256(path) == digest
            matching = [
                format_name
                for format_name, candidate in spec.docs_assets.items()
                if candidate == asset
            ]
            assert len(matching) == 1
            rendered = report_dir / f"report{generator._format_suffix(matching[0])}"
            assert rendered.is_file()
            assert _sha256(rendered) == digest

        for relative, digest in metadata["artifacts"].items():
            path = report_dir / relative
            assert path.is_file(), f"{spec.slug}:{relative}"
            assert _sha256(path) == digest
        assert (report_dir / "quarto-source" / "report.qmd").is_file()
        assert (report_dir / "quarto-source" / "report.json").is_file()
        assert (report_dir / "quarto-source" / "manifest.json").is_file()
        source_name = (
            "model.yaml" if spec.source_kind == "yaml" else Path(spec.source).name
        )
        bundled_source = report_dir / "source" / source_name
        assert bundled_source.is_file()
        assert _sha256(bundled_source) == _sha256(REPO_ROOT / spec.source)
        if spec.preview_asset:
            preview = metadata["preview"]
            assert preview["path"] == spec.preview_asset
            assert preview["sha256"] == _sha256(report_dir / "preview.png")
            assert preview["sha256"] == _sha256(REPO_ROOT / spec.preview_asset)

        entry = catalog_by_slug[spec.slug]
        assert entry["seed"] == metadata["seed"]
        assert entry["nsim"] == metadata["nsim"]
        assert entry["model_hash"] == metadata["model_hash"]
        assert entry["result_checksum"] == metadata["result_checksum"]
        assert entry["docs_assets"] == metadata["docs_assets"]
        assert entry["quarto_source"].endswith(f"/{spec.slug}/quarto-source")


def test_docs_gallery_links_english_and_spanish_reports_and_previews():
    generator = _load_generator()
    english = (REPO_ROOT / "docs" / "examples.md").read_text(encoding="utf-8")
    spanish = (REPO_ROOT / "docs" / "es" / "ejemplos.md").read_text(encoding="utf-8")
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))
    nav = config["project"]["nav"]
    spanish_nav = next(item["Español"] for item in nav if "Español" in item)
    assert any(entry.get("Ejemplos") == "es/ejemplos.md" for entry in spanish_nav)
    assert "ejemplos.md" in (REPO_ROOT / "docs" / "es" / "index.md").read_text(
        encoding="utf-8"
    )
    for spec in generator.list_specs():
        metadata = json.loads(
            (
                REPO_ROOT
                / "examples"
                / "reports"
                / spec.slug
                / "reference-metadata.json"
            ).read_text(encoding="utf-8")
        )
        for asset in metadata["docs_assets"]:
            relative = asset.removeprefix("docs/")
            assert relative in english, asset
            assert f"../{relative}" in spanish, asset
        preview = metadata["preview"]["path"].removeprefix("docs/")
        assert preview in english
        assert f"../{preview}" in spanish
        assert spec.slug in english
        assert metadata["result_checksum"] in english
        assert metadata["result_checksum"] in spanish
        assert spec.source in english
        assert "generate_reference_reports.py" in english
        assert "generate_reference_reports.py" in spanish
    assert "BSD-3-Clause" in english and "BSD-3-Clause" in spanish
    assert "Albright" in english and "Albright" in spanish


def test_reference_report_drift_helpers_detect_changes():
    generator = _load_generator()
    baseline = {
        "metadata": {"title": "Example"},
        "model": {"hash": "abc"},
        "run": {
            "result_checksum": "a" * 64,
            "result_checksums": {
                "format": "skrisk-result-v1",
                "nodes": {"profit": "b" * 64},
                "outputs": {"profit": "b" * 64},
                "overall": "c" * 64,
            },
        },
        "tables": {"summary": [{"mean": 1.0}]},
        "figures": [],
        "bibliography": {},
        "layout": {"sections": ["cover"]},
        "branding": {},
        "analysis": {},
        "provenance": {"environment": {"platform": "a"}},
        "generated_by": {"version": "1"},
    }
    same_projection = copy.deepcopy(baseline)
    same_projection["provenance"]["environment"]["platform"] = "b"
    same_projection["generated_by"]["version"] = "2"
    assert (
        generator._diff_paths(
            generator._report_drift_payload(baseline),
            generator._report_drift_payload(same_projection),
        )
        == []
    )
    changed = copy.deepcopy(baseline)
    changed["run"]["result_checksum"] = "two"
    changed["tables"]["summary"][0]["mean"] = 2.0
    differences = generator._diff_paths(
        generator._report_drift_payload(baseline),
        generator._report_drift_payload(changed),
    )
    assert "run.result_checksum" not in differences
    assert "tables.summary[0].mean" in differences

    # Result checksum hashes are platform-sensitive for raw float arrays;
    # mask only hash values while still detecting structural/node drift.
    checksum_noise = copy.deepcopy(baseline)
    checksum_noise["run"]["result_checksum"] = "d" * 64
    checksum_noise["run"]["result_checksums"]["nodes"]["profit"] = "e" * 64
    checksum_noise["run"]["result_checksums"]["outputs"]["profit"] = "f" * 64
    checksum_noise["run"]["result_checksums"]["overall"] = "0" * 64
    assert (
        generator._diff_paths(
            generator._report_drift_payload(baseline),
            generator._report_drift_payload(checksum_noise),
        )
        == []
    )
    changed_structure = copy.deepcopy(checksum_noise)
    changed_structure["run"]["result_checksums"]["nodes"]["cost"] = "1" * 64
    structural_differences = generator._diff_paths(
        generator._report_drift_payload(baseline),
        generator._report_drift_payload(changed_structure),
    )
    assert "run.result_checksums.nodes.cost" in structural_differences

    # Last-bit floating-point noise from platform BLAS/CPU differences is
    # tolerated, while meaningful numeric drift is still reported.
    floating = copy.deepcopy(baseline)
    floating["tables"]["summary"][0]["mean"] = 1.0 + 1e-14
    assert (
        generator._diff_paths(
            generator._report_drift_payload(baseline),
            generator._report_drift_payload(floating),
        )
        == []
    )
    floating["tables"]["summary"][0]["mean"] = 1.0 + 1e-6
    assert generator._diff_paths(
        generator._report_drift_payload(baseline),
        generator._report_drift_payload(floating),
    ) == ["tables.summary[0].mean"]
    assert generator._format_suffix("html") == ".html"
    assert generator._format_suffix("pdf") == ".pdf"
    assert generator._format_suffix("docx") == ".docx"


def test_quarto_source_drift_normalizes_environment_sections(tmp_path):
    generator = _load_generator()
    committed = tmp_path / "committed"
    generated = tmp_path / "generated"
    (committed / "_sections").mkdir(parents=True)
    (generated / "_sections").mkdir(parents=True)
    (committed / "report.qmd").write_text("# Report\n", encoding="utf-8")
    (generated / "report.qmd").write_text("# Report\n", encoding="utf-8")
    (committed / "_sections" / "provenance.qmd").write_text(
        "| Result checksum | " + "1" * 64 + " |\n"
        "| Manifest SHA-256 | " + "a" * 64 + " |\n",
        encoding="utf-8",
    )
    (generated / "_sections" / "provenance.qmd").write_text(
        "| Result checksum | " + "2" * 64 + " |\n"
        "| Manifest SHA-256 | " + "b" * 64 + " |\n",
        encoding="utf-8",
    )
    (committed / "_sections" / "appendices.qmd").write_text(
        "- Python: CPython 3.15.3\n"
        "- Platform: Linux\n"
        "| Package | Version |\n"
        "| --- | --- |\n"
        "| numpy | 2.5.5 |\n",
        encoding="utf-8",
    )
    (generated / "_sections" / "appendices.qmd").write_text(
        "- Python: CPython 3.13.0\n"
        "- Platform: Darwin\n"
        "| Package | Version |\n"
        "| --- | --- |\n"
        "| numpy | 2.4.0 |\n"
        "| optional-extra-package | 1.0.0 |\n",
        encoding="utf-8",
    )
    assert generator._quarto_source_drift(committed, generated) == []

    (generated / "_sections" / "executive_summary.qmd").write_text(
        "# Changed summary\n", encoding="utf-8"
    )
    (committed / "_sections" / "executive_summary.qmd").write_text(
        "# Executive summary\n", encoding="utf-8"
    )
    drift = generator._quarto_source_drift(committed, generated)
    assert "quarto-source/_sections/executive_summary.qmd" in drift

    (committed / "_sections" / "provenance.qmd").write_text(
        "| Model hash | changed |\n"
        "| Result checksum | " + "1" * 64 + " |\n"
        "| Manifest SHA-256 | " + "a" * 64 + " |\n",
        encoding="utf-8",
    )
    (generated / "_sections" / "provenance.qmd").write_text(
        "| Model hash | other |\n"
        "| Result checksum | " + "2" * 64 + " |\n"
        "| Manifest SHA-256 | " + "b" * 64 + " |\n",
        encoding="utf-8",
    )
    drift = generator._quarto_source_drift(committed, generated)
    assert "quarto-source/_sections/provenance.qmd" in drift
    assert generator.main(["--write", "--strict-bytes"]) == 2
