import hashlib
import io
import json
import tarfile
import zipfile
from pathlib import Path

import pytest
from skrisk import (
    REPRODUCIBILITY_PACKAGE_KIND,
    REPRODUCIBILITY_PACKAGE_VERSION,
    InvalidParameterError,
    Model,
    Normal,
    SerializationError,
    dump_model,
    export_reproducibility_package,
    extract_reproducibility_package,
    load_csv,
    load_model,
    replay_manifest,
    verify_reproducibility_package,
)
from skrisk.cli import EXIT_ERROR, EXIT_OK, EXIT_USAGE, app
from skrisk.reproducibility import _pkg_manifest_datetime
from typer.testing import CliRunner


def _model(seed=13, nsim=60):
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={
            "name": "package-demo",
            "title": "Reproducibility Package Demo",
            "description": "Academic replication package export test.",
            "authors": ["Ada Analyst", "Bob Reviewer"],
            "organization": "Example University",
            "version": "1.2.0",
            "license": "BSD-3-Clause",
            "assumptions": ["Demand and cost are independent."],
            "citations": [
                "Analyst, Ada (2026). Reproducible Simulation Methods. Example Press."
            ],
            "keywords": ["simulation", "replication"],
            "units": {"profit": "USD"},
        },
        report_settings={"formats": ["html"], "include_plots": True},
    )
    model.add_input("price", 10.0, "Unit price")
    model.add_distribution("demand", Normal(mu=100.0, sigma=10.0))
    model.add_distribution("cost", Normal(mu=20.0, sigma=5.0))
    model.add_output_formula("profit", "price * demand - cost")
    return model


def _bundle_model(tmp_path: Path, source_name: str = "model.yaml"):
    model = _model()
    model_path = tmp_path / source_name
    dump_model(model, model_path)
    return load_model(model_path)


def _read_zip(path: Path) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as archive:
        assert all(
            not name.startswith("/") and ".." not in Path(name).parts
            for name in archive.namelist()
        )
        return {name: archive.read(name) for name in archive.namelist()}


def test_export_reproducibility_package_contents_checksums_and_replay(tmp_path):
    data_path = tmp_path / "sales.csv"
    data_path.write_text("units\n10\n20\n30\n", encoding="utf-8")
    loaded_data = load_csv(data_path)
    model = _bundle_model(tmp_path)
    result = model.run(input_data=loaded_data)
    archive_path = tmp_path / "bundle.zip"

    artifacts = export_reproducibility_package(
        model,
        result,
        archive_path,
        include_report=False,
    )
    assert artifacts.archive_path == archive_path
    assert artifacts.archive_format == "zip"
    assert artifacts.archive_path.is_file()
    assert artifacts.warnings == ()
    assert artifacts.manifest["kind"] == REPRODUCIBILITY_PACKAGE_KIND
    assert artifacts.manifest["format_version"] == REPRODUCIBILITY_PACKAGE_VERSION

    members = _read_zip(archive_path)
    expected_members = {
        "README.md",
        "CITATION.cff",
        "CITATION.bib",
        "citations.json",
        "package-manifest.json",
        "checksums.sha256",
        "model/model.yaml",
        "manifest/run-manifest.json",
        "environment/environment.json",
        "environment/requirements.txt",
        "environment/uv.lock",
        "environment/uv-export.txt",
        "uv.lock",
        "data/input-data.json",
        "data/files/sales.csv",
        "results/summary.csv",
        "results/samples.csv",
        "results/risk_metrics.csv",
        "results/metadata.json",
        "results/results.json",
        "report/quarto-source/_quarto.yml",
        "report/quarto-source/report.qmd",
        "report/quarto-source/brand.yml",
        "report/quarto-source/logo.png",
        "report/quarto-source/styles.css",
    }
    assert expected_members <= set(members)
    assert not any(name.startswith("report/report.") for name in members)

    package_manifest = json.loads(members["package-manifest.json"])
    assert package_manifest["kind"] == REPRODUCIBILITY_PACKAGE_KIND
    assert package_manifest["format_version"] == REPRODUCIBILITY_PACKAGE_VERSION
    assert package_manifest["model"]["hash"] == model.model_hash
    assert package_manifest["run"]["result_checksum"] == result.result_checksum
    assert package_manifest["run"]["seed"] == 13
    assert package_manifest["run"]["nsim"] == 60
    assert package_manifest["environment"]["uv_lock_hash"]
    assert package_manifest["input_data"]["included_files"] == ["data/files/sales.csv"]
    assert package_manifest["report"]["rendered"] is False
    assert package_manifest["report"]["source_template"] == "report/quarto-source"

    for member, digest in package_manifest["checksums"].items():
        assert hashlib.sha256(members[member]).hexdigest() == digest
        assert artifacts.checksums[member] == digest
    assert "package-manifest.json" not in package_manifest["checksums"]
    assert "checksums.sha256" not in package_manifest["checksums"]
    for line in members["checksums.sha256"].decode("utf-8").splitlines():
        digest, member = line.split("  ", 1)
        assert hashlib.sha256(members[member]).hexdigest() == digest
        assert member != "checksums.sha256"

    run_manifest = json.loads(members["manifest/run-manifest.json"])
    assert run_manifest["result_checksum"] == result.result_checksum
    assert run_manifest["model_hash"] == model.model_hash
    assert run_manifest["model"]["path"] == "../model/model.yaml"

    environment = json.loads(members["environment/environment.json"])
    assert environment["format"] == "skrisk-environment-v1"
    assert environment["package_export"]["uv_export"]["mode"] == "uv-export-frozen"
    assert environment["package_export"]["lockfile_copy"]["copied"] is True
    assert (
        environment["uv_lock_hash"]
        == hashlib.sha256(members["environment/uv.lock"]).hexdigest()
    )
    assert "uv export --frozen" in members["environment/uv-export.txt"].decode("utf-8")
    assert "scikit-risk==" in members["environment/requirements.txt"].decode("utf-8")

    input_provenance = json.loads(members["data/input-data.json"])
    assert input_provenance["hashes"] == run_manifest["input_data"]["hashes"]
    exported_file = input_provenance["package_export"]["files"][0]
    assert exported_file["status"] == "included"
    assert exported_file["archive_path"] == "data/files/sales.csv"
    assert exported_file["file_hash_matches"] is True
    assert (
        exported_file["sha256"]
        == hashlib.sha256(members["data/files/sales.csv"]).hexdigest()
    )

    results_payload = json.loads(members["results/results.json"])
    assert results_payload["model_hash"] == model.model_hash
    assert results_payload["result_checksum"] == result.result_checksum
    assert results_payload["outputs"] == ["profit"]
    risk_csv = members["results/risk_metrics.csv"].decode("utf-8")
    assert "profit" in risk_csv

    readme = members["README.md"].decode("utf-8")
    assert "uv export --frozen" in readme
    assert (
        "uv run skrisk replay manifest/run-manifest.json --strict-environment" in readme
    )
    assert "--model model/model.yaml" in readme
    assert "--seed 13 --nsim 60" in readme
    assert result.result_checksum in readme
    assert model.model_hash in readme
    assert "Replay verified: result checksum matches" in readme
    assert "Expected outputs" in readme
    assert "CITATION.cff" in readme

    citations = json.loads(members["citations.json"])
    assert citations["model"]["title"] == "Reproducibility Package Demo"
    assert citations["model"]["model_hash"] == model.model_hash
    assert citations["software"]["name"] == "scikit-risk"
    assert "Reproducibility Package Demo" in citations["recommended_citation"]
    cff = members["CITATION.cff"].decode("utf-8")
    assert "cff-version: 1.2.0" in cff
    assert "Reproducibility Package Demo" in cff
    assert "family-names: Analyst" in cff
    assert "family-names: Reviewer" in cff
    citation_bib = members["CITATION.bib"].decode("utf-8")
    assert "Analyst, Ada" in citation_bib
    assert "Reproducible Simulation Methods" in citation_bib

    verification = verify_reproducibility_package(archive_path)
    assert verification["valid"] is True
    assert verification["errors"] == []
    assert verification["archive_format"] == "zip"
    assert verification["files"] == sorted(members)

    extraction = tmp_path / "extracted"
    assert extract_reproducibility_package(archive_path, extraction) == extraction
    assert (extraction / "model/model.yaml").is_file()
    assert (extraction / "data/files/sales.csv").read_bytes() == data_path.read_bytes()
    replayed = replay_manifest(
        extraction / "manifest/run-manifest.json",
        strict_environment=True,
    )
    assert replayed.replay_verification.verified is True
    assert replayed.result_checksum == result.result_checksum


def test_export_is_deterministic_for_fixed_result_and_archives(tmp_path):
    model = _bundle_model(tmp_path)
    result = model.run()
    first = export_reproducibility_package(
        model,
        result,
        tmp_path / "first.zip",
        include_report=False,
    )
    second = export_reproducibility_package(
        model,
        result,
        tmp_path / "second.zip",
        include_report=False,
    )
    assert first.files == second.files
    assert dict(first.checksums) == dict(second.checksums)
    assert first.package_manifest == second.package_manifest
    assert (
        first.package_manifest["package"]["created_at"]
        == second.package_manifest["package"]["created_at"]
    )
    assert first.archive_path.read_bytes() == second.archive_path.read_bytes()
    manifest = result.run_manifest()
    expected_epoch = int(_pkg_manifest_datetime(manifest).timestamp())
    assert first.package_manifest["archive"]["source_date_epoch"] == expected_epoch
    with zipfile.ZipFile(first.archive_path) as archive:
        assert all(
            info.date_time == _zip_date_time(expected_epoch)
            for info in archive.infolist()
        )


def _zip_date_time(epoch: int):
    from skrisk.reproducibility import _pkg_zip_date_time

    return _pkg_zip_date_time(epoch)


def test_export_protects_existing_archives_and_supports_directory_output(tmp_path):
    model = _bundle_model(tmp_path)
    result = model.run()
    archive_path = tmp_path / "existing.zip"
    archive_path.write_bytes(b"sentinel")
    with pytest.raises(FileExistsError, match="already exists"):
        export_reproducibility_package(
            model,
            result,
            archive_path,
            include_report=False,
        )
    assert archive_path.read_bytes() == b"sentinel"
    replaced = export_reproducibility_package(
        model,
        result,
        archive_path,
        include_report=False,
        overwrite=True,
    )
    assert replaced.archive_path == archive_path
    assert verify_reproducibility_package(archive_path)["valid"] is True

    output_dir = tmp_path / "packages" / "nested"
    directory_artifact = export_reproducibility_package(
        model,
        result,
        output_dir=output_dir,
        include_report=False,
    )
    assert output_dir.is_dir()
    assert directory_artifact.archive_path.parent == output_dir
    assert directory_artifact.archive_path.name == "package-demo-reproducibility.zip"
    assert directory_artifact.archive_path.is_file()

    with pytest.raises(InvalidParameterError, match="output_path or output_dir"):
        export_reproducibility_package(model, result, include_report=False)


@pytest.mark.parametrize(
    ("filename", "expected_format"),
    [
        ("bundle.tar", "tar"),
        ("bundle.tar.gz", "tar.gz"),
        ("bundle.tgz", "tar.gz"),
    ],
)
def test_export_tar_formats_verify_and_extract(tmp_path, filename, expected_format):
    model = _bundle_model(tmp_path)
    result = model.run()
    archive_path = tmp_path / filename
    artifacts = export_reproducibility_package(
        model,
        result,
        archive_path,
        include_report=False,
    )
    assert artifacts.archive_format == expected_format
    verification = verify_reproducibility_package(archive_path)
    assert verification["valid"] is True
    assert verification["archive_format"] == expected_format
    extraction = tmp_path / f"extract-{expected_format}"
    extract_reproducibility_package(archive_path, extraction)
    assert (extraction / "package-manifest.json").is_file()
    assert (extraction / "README.md").is_file()


def test_export_handles_secrets_large_files_unsafe_paths_and_zip_slip(tmp_path):
    model = _bundle_model(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("do not include by traversal\n", encoding="utf-8")
    secret = tmp_path / "credentials.csv"
    secret.write_text("password\nsuper-secret\n", encoding="utf-8")
    large = tmp_path / "large.csv"
    large.write_text("value\n" + "1234567890\n" * 10, encoding="utf-8")
    result = model.run()
    manifest = result.run_manifest()
    manifest["input_data"]["files"] = {
        "../outside.txt": {
            "path": "../outside.txt",
            "file_hash": hashlib.sha256(outside.read_bytes()).hexdigest(),
            "rows": 1,
        },
        "credentials.csv": {
            "path": "credentials.csv",
            "file_hash": hashlib.sha256(secret.read_bytes()).hexdigest(),
            "rows": 1,
        },
        "large.csv": {
            "path": "large.csv",
            "file_hash": hashlib.sha256(large.read_bytes()).hexdigest(),
            "rows": 10,
        },
    }
    archive_path = tmp_path / "guarded.zip"
    artifacts = export_reproducibility_package(
        model,
        result,
        archive_path,
        manifest=manifest,
        include_report=False,
        max_input_file_bytes=25,
        input_data_files={"../nested/normal.csv": large},
    )
    assert "not a safe relative path" in " ".join(artifacts.warnings)
    assert "secret-bearing" in " ".join(artifacts.warnings)
    assert "exceeds max_input_file_bytes" in " ".join(artifacts.warnings)
    members = _read_zip(archive_path)
    assert not any("outside" in name or ".." in Path(name).parts for name in members)
    assert "data/files/credentials.csv" not in members
    assert "data/files/large.csv" not in members
    assert b"super-secret" not in b"".join(members.values())
    input_provenance = json.loads(members["data/input-data.json"])
    records = {
        item["manifest_path"] or item["archive_path"]: item
        for item in input_provenance["package_export"]["files"]
    }
    assert records["../outside.txt"]["reason"] == "unsafe_path"
    assert records["credentials.csv"]["reason"] == "potential_secret"
    assert records["large.csv"]["reason"] == "exceeds_max_input_file_bytes"
    assert verify_reproducibility_package(archive_path)["valid"] is True

    malicious = tmp_path / "malicious.zip"
    with zipfile.ZipFile(malicious, "w") as archive:
        archive.writestr("../escape.txt", "escaped")
        archive.writestr("README.md", "hello")
    verification = verify_reproducibility_package(malicious)
    assert verification["valid"] is False
    assert any(
        "Unsafe archive member path" in error for error in verification["errors"]
    )
    with pytest.raises(SerializationError, match="unsafe or corrupt"):
        extract_reproducibility_package(malicious, tmp_path / "malicious-extract")
    assert not (tmp_path / "malicious-extract").exists()
    assert not (tmp_path / "escape.txt").exists()

    tar_malicious = tmp_path / "malicious.tar"
    with tarfile.open(tar_malicious, "w") as archive:
        info = tarfile.TarInfo("../tar-escape.txt")
        payload = b"escaped"
        info.size = len(payload)
        archive.addfile(info, io.BytesIO(payload))
    tar_verification = verify_reproducibility_package(tar_malicious)
    assert tar_verification["valid"] is False
    with pytest.raises(SerializationError):
        extract_reproducibility_package(tar_malicious, tmp_path / "tar-extract")

    corrupt = tmp_path / "corrupt.zip"
    corrupt.write_bytes(b"not an archive")
    corrupt_verification = verify_reproducibility_package(corrupt)
    assert corrupt_verification["valid"] is False
    assert corrupt_verification["errors"]


def test_cli_export_package_json_overwrite_formats_and_errors(tmp_path):
    _bundle_model(tmp_path)
    runner = CliRunner()
    archive_path = tmp_path / "cli-package.tar.gz"
    result = runner.invoke(
        app,
        [
            "export",
            str(tmp_path / "model.yaml"),
            "--output",
            str(archive_path),
            "--seed",
            "17",
            "--nsim",
            "40",
            "--no-report",
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["archive"] == payload["archive_path"] == str(archive_path)
    assert payload["archive_format"] == "tar.gz"
    assert payload["model"] == str(tmp_path / "model.yaml")
    assert "README.md" in payload["files"]
    assert payload["package_manifest"]["run"]["seed"] == 17
    assert payload["package_manifest"]["run"]["nsim"] == 40
    assert verify_reproducibility_package(archive_path)["valid"] is True
    with tarfile.open(archive_path, "r:gz") as archive:
        manifest_member = archive.extractfile("manifest/run-manifest.json")
        assert manifest_member is not None
        manifest_text = manifest_member.read()
    manifest = json.loads(manifest_text.decode("utf-8"))
    assert manifest["seed"] == 17
    assert manifest["nsim"] == 40

    second = runner.invoke(
        app,
        [
            "export",
            str(tmp_path / "model.yaml"),
            "--output",
            str(archive_path),
            "--seed",
            "17",
            "--nsim",
            "40",
            "--no-report",
            "--json",
        ],
    )
    assert second.exit_code == EXIT_ERROR
    assert "already exists" in json.loads(second.stdout)["error"]
    overwritten = runner.invoke(
        app,
        [
            "export",
            str(tmp_path / "model.yaml"),
            "--output",
            str(archive_path),
            "--seed",
            "17",
            "--nsim",
            "40",
            "--no-report",
            "--overwrite",
            "--json",
        ],
    )
    assert overwritten.exit_code == EXIT_OK, overwritten.stderr

    zip_archive = tmp_path / "cli-package.zip"
    zip_result = runner.invoke(
        app,
        [
            "export",
            str(tmp_path / "model.yaml"),
            "--output",
            str(zip_archive),
            "--format",
            "zip",
            "--no-report",
            "--json",
        ],
    )
    assert zip_result.exit_code == EXIT_OK, zip_result.stderr
    assert json.loads(zip_result.stdout)["archive_format"] == "zip"

    invalid_format = runner.invoke(
        app,
        [
            "export",
            str(tmp_path / "model.yaml"),
            "--output",
            str(tmp_path / "bad.bin"),
            "--archive-format",
            "rar",
            "--json",
        ],
    )
    assert invalid_format.exit_code == EXIT_ERROR
    assert "Unsupported archive format" in json.loads(invalid_format.stdout)["error"]
    missing_output = runner.invoke(
        app,
        ["export", str(tmp_path / "model.yaml"), "--json"],
    )
    assert missing_output.exit_code == EXIT_USAGE
    assert "--output" in json.loads(missing_output.stdout)["error"]
