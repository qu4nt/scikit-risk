# Build reproducibility packages

A reproducibility package is a self-contained archive containing everything a reviewer or consultant needs to verify and rerun a study: model YAML, run manifest, environment snapshot and lockfile, input-data hashes/copies, result tables, Quarto source and report, reproduction README, citations and SHA-256 checksums.

## One-command export from the CLI

```
uv run skrisk export examples/models/miller.yaml \
  --output dist/miller-reproducibility.zip \
  --seed 42 --nsim 2000 --format html
```

`skrisk export` simulates the model once, renders the requested report and creates a path-safe archive. It protects existing archives unless `--overwrite` is passed. Use `--no-report` for a fast package without Quarto, `--no-samples` for large runs, `--input-files/--no-input-files` and `--max-input-file-bytes` to control input copies, and `--archive-format zip|tar|tar.gz` (or `--format tar.gz`) to choose the container.

## Export from Python

```
from skrisk import (
    export_reproducibility_package,
    extract_reproducibility_package,
    verify_reproducibility_package,
)

artifacts = export_reproducibility_package(
    model,
    result,
    "dist/miller-reproducibility.zip",
    report_formats=("html", "pdf"),
    include_samples=True,
)

verification = verify_reproducibility_package(artifacts.archive_path)
assert verification["valid"]
extract_reproducibility_package(artifacts.archive_path, "dist/extracted")
```

The API takes a precomputed `SimulationResult` and never runs a simulation implicitly. For the exact package layout, environment/`uv export --frozen` details and safety behaviour, see the [reproducibility guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>).

## Verify deterministic replay

Every simulation emits a versioned run manifest. Replay re-executes the recorded model, seed, simulation count, sampler and chunking/worker config and compares model hash and per-node/result checksums:

```
from skrisk import replay_manifest

replayed = replay_manifest(
    "out/miller/manifest.json",
    strict_environment=True,
)
print(replayed.replay_verification.summary())
```

Or from the CLI:

```
uv run skrisk replay out/miller/manifest.json --strict-environment
uv run skrisk replay out/miller/manifest.json --json
```

The package's `README.md` gives exact commands that work from the extracted archive root:

```
unzip miller-reproducibility.zip -d miller-reproducibility
cd miller-reproducibility

uv venv .venv-repro
uv pip install --python .venv-repro/bin/python -r environment/requirements.txt
.venv-repro/bin/skrisk replay manifest/run-manifest.json --strict-environment
# Expected: Replay verified: result checksum matches <result_checksum>.
```

The packaged manifest records `"model": {"path": "../model/model.yaml"}`, so replay finds the included model automatically; `--model model/model.yaml` is an explicit alternative. `--json` reports `"verified": true`, `"model_hash_matches": true` and `result_checksum_actual`.

## Safety checklist

- The package never contains environment variables; command arguments and metadata are sanitized.
- Secret-looking input filenames (`.env`, `.pem`, `.key`, `credentials`, tokens/passwords/secrets) are not copied and are recorded with `reason: potential_secret`.
- Input copies larger than `max_input_file_bytes` (default 50 MiB) are skipped with a warning while hashes stay in `data/input-data.json`.
- Archive verification/extraction rejects absolute paths, `..` traversal, backslashes, duplicate members, symlinks and checksum mismatches.
- Model YAML is packaged verbatim for exact replay; never store secrets in model metadata, seeds or filenames.
- Existing archives require explicit `overwrite=True` / `--overwrite`.

## Related reference

- [Run manifests and deterministic replay](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>)
- [Theory: Monte Carlo](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>)
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>): `skrisk.reproducibility`
