#!/usr/bin/env python3
"""Riverbend Coffee chapter 14: manifests, replay and reproducibility packages."""

from __future__ import annotations

import hashlib
import json
import tempfile
import zipfile
from pathlib import Path

from skrisk import (
    ReplayMismatchError,
    export_reproducibility_package,
    extract_reproducibility_package,
    load_model,
    replay_manifest,
    verify_reproducibility_package,
    verify_result_against_manifest,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
CHECKPOINT_YAML_PATH = TUTORIAL_ROOT / "checkpoints" / "step-11-yaml-cli.yaml"
REFERENCES_PATH = TUTORIAL_ROOT / "references.bib"
BRAND_PATH = TUTORIAL_ROOT / "branding" / "riverbend-brand.yml"
METADATA_PATH = TUTORIAL_ROOT / "reference-metadata.json"
TARGET = 2_000.0


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    model = load_model(CHECKPOINT_YAML_PATH)
    result = model.run(seed=42, nsim=4_096)
    manifest = result.run_manifest()
    assert manifest["manifest_version"] == 1
    assert manifest["kind"] == "skrisk.run-manifest"
    assert manifest["model_hash"] == model.model_hash
    assert manifest["model"]["hash"] == model.model_hash
    assert manifest["result_checksum"] == result.result_checksum
    assert manifest["seed"] == 42
    assert manifest["nsim"] == 4_096
    assert manifest["sampling_method"] == "latin_hypercube"
    assert manifest["seed_encoding"]
    assert manifest["seed_fingerprint"]
    assert manifest["environment"]["format"] == "skrisk-environment-v1"
    assert manifest["environment"]["lockfile"]["hash"]
    assert manifest["input_data"]["hashes"]
    verification = verify_result_against_manifest(manifest, result, model=model)
    assert verification.verified is True
    assert verification.model_hash_matches is True
    assert verification.result_checksum_matches is True

    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    committed_archive = REPO_ROOT / metadata["reproducibility"]["archive"]
    assert committed_archive.is_file()
    reference_checksum = metadata["reproducibility"]["result_checksum"]
    assert metadata["reproducibility"]["model_hash"] == model.model_hash
    assert isinstance(reference_checksum, str) and len(reference_checksum) == 64
    int(reference_checksum, 16)
    committed_verification = verify_reproducibility_package(committed_archive)
    assert committed_verification["valid"] is True

    with tempfile.TemporaryDirectory(prefix="riverbend-step-14-") as raw:
        work = Path(raw)
        manifest_path = work / "run-manifest.json"
        result.write_manifest(manifest_path)
        replayed = replay_manifest(
            manifest_path,
            model_path=CHECKPOINT_YAML_PATH,
            strict_environment=True,
        )
        assert replayed.replay_verification is not None
        assert replayed.replay_verification.verified is True
        assert replayed.replay_verification.model_hash_matches is True
        assert replayed.replay_verification.result_checksum_matches is True
        assert replayed.result_checksum == result.result_checksum

        tampered = json.loads(manifest_path.read_text(encoding="utf-8"))
        tampered["result_checksum"] = "0" * 64
        tampered_path = work / "tampered-manifest.json"
        tampered_path.write_text(
            json.dumps(tampered, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        try:
            replay_manifest(
                tampered_path,
                model_path=CHECKPOINT_YAML_PATH,
                strict_environment=False,
            )
        except ReplayMismatchError as exc:
            mismatch_kinds = sorted(
                {item.get("kind", "") for item in exc.verification.mismatches}
            )
            assert any("checksum" in kind for kind in mismatch_kinds)
        else:  # pragma: no cover - defensive assertion
            raise AssertionError("Tampered manifest replay must be rejected.")

        first_archive = work / "first.zip"
        second_archive = work / "second.zip"
        common = dict(
            report_formats=None,
            include_report=False,
            include_samples=True,
            lockfile_path=REPO_ROOT / "uv.lock",
            overwrite=True,
        )
        first = export_reproducibility_package(
            model,
            result,
            first_archive,
            **common,
        )
        second = export_reproducibility_package(
            model,
            result,
            second_archive,
            **common,
        )
        assert first_archive.read_bytes() == second_archive.read_bytes()
        assert dict(first.checksums) == dict(second.checksums)
        assert first.archive_format == "zip"
        package_verification = verify_reproducibility_package(first_archive)
        assert package_verification["valid"] is True

        extracted = extract_reproducibility_package(first_archive, work / "extracted")
        assert (extracted / "model" / "model.yaml").is_file()
        assert (extracted / "manifest" / "run-manifest.json").is_file()
        assert (extracted / "environment" / "requirements.txt").is_file()
        assert (extracted / "results" / "summary.csv").is_file()
        assert (extracted / "results" / "samples.csv").is_file()
        assert (extracted / "CITATION.cff").is_file()
        assert (extracted / "CITATION.bib").is_file()
        assert (extracted / "citations.json").is_file()
        readme = (extracted / "README.md").read_text(encoding="utf-8")
        assert (
            "uv run skrisk replay manifest/run-manifest.json --strict-environment"
            in readme
        )
        assert result.result_checksum in readme
        assert model.model_hash in readme
        extracted_manifest = json.loads(
            (extracted / "manifest" / "run-manifest.json").read_text(encoding="utf-8")
        )
        assert extracted_manifest["model"]["path"] == "../model/model.yaml"
        package_replay = replay_manifest(
            extracted / "manifest" / "run-manifest.json",
            strict_environment=True,
        )
        assert package_replay.replay_verification is not None
        assert package_replay.replay_verification.verified is True
        assert package_replay.result_checksum == result.result_checksum

        with zipfile.ZipFile(first_archive) as archive:
            member_names = set(archive.namelist())
            package_manifest = json.loads(
                archive.read("package-manifest.json").decode("utf-8")
            )
            checksum_lines = (
                archive.read("checksums.sha256").decode("utf-8").splitlines()
            )
            assert "report/report.html" not in member_names
            assert "checksums.sha256" not in package_manifest["checksums"]
            assert all(
                hashlib.sha256(archive.read(name)).hexdigest() == digest
                for digest, name in (line.split("  ", 1) for line in checksum_lines)
            )

        committed_extracted = extract_reproducibility_package(
            committed_archive, work / "committed"
        )
        committed_manifest = json.loads(
            (committed_extracted / "manifest" / "run-manifest.json").read_text(
                encoding="utf-8"
            )
        )
        assert committed_manifest["model_hash"] == model.model_hash
        assert committed_manifest["result_checksum"] == reference_checksum
        committed_model = load_model(committed_extracted / "model" / "model.yaml")
        local_committed_result = committed_model.run(
            seed=committed_manifest["seed"],
            nsim=committed_manifest["nsim"],
            sampling=committed_manifest["sampling_method"],
        )
        committed_replay = replay_manifest(
            committed_extracted / "manifest" / "run-manifest.json",
            strict_environment=False,
            verify=False,
        )
        assert committed_replay.result_checksum == (
            local_committed_result.result_checksum
        )
        committed_reference_matches = (
            committed_replay.result_checksum == committed_manifest["result_checksum"]
        )

    citations = package_manifest["citations"]
    assert citations
    print(f"Nodes: {len(model.node_names)}")
    print(f"Model hash: {model.model_hash}")
    print(f"Result checksum: {result.result_checksum}")
    print(
        "Manifest: "
        f"version={manifest['manifest_version']} kind={manifest['kind']} "
        f"seed={manifest['seed']} nsim={manifest['nsim']} "
        f"sampling={manifest['sampling_method']}"
    )
    print(
        "Environment: "
        f"format={manifest['environment']['format']} "
        f"python={manifest['environment']['python'].get('version')} "
        f"uv_lock_hash={manifest['environment']['lockfile']['hash'][:12]}..."
    )
    print(
        "Replay strict environment: "
        f"verified={replayed.replay_verification.verified} "
        f"checksum_matches={replayed.replay_verification.result_checksum_matches}"
    )
    print(f"Tampered manifest rejected: {mismatch_kinds}")
    print(
        "Package: "
        f"format={first.archive_format} members={len(first.files)} "
        f"valid={package_verification['valid']}"
    )
    print(
        "Package extraction replay: "
        f"verified={package_replay.replay_verification.verified} "
        f"model_hash_matches={package_replay.replay_verification.model_hash_matches}"
    )
    print("Package deterministic export: True")
    print("Package citations: CITATION.cff, CITATION.bib, citations.json")
    print(
        "Committed package: "
        f"members={metadata['reproducibility']['member_count']} "
        f"valid={committed_verification['valid']} "
        f"replay_verified={committed_reference_matches}"
    )
    print(f"Committed archive sha256: {_sha256(committed_archive)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
