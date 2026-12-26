# Run manifests and deterministic replay

Every scikit-risk simulation records **provenance** on its
`SimulationResult` and can emit a versioned JSON **run manifest** alongside
its outputs. The manifest captures what model, inputs, random stream settings,
software environment and command produced a result, plus deterministic
checksums for every node value. It is designed for academic replication
packages, consulting audit trails and regression testing.

## Emitting a manifest

The CLI can run a model file and write the manifest plus result artifacts to
an explicit output directory:

```bash
uv run skrisk run examples/models/miller.yaml \
  --output results/miller-run --seed 42 --nsim 2000
uv run skrisk replay results/miller-run/manifest.json --strict-environment
```

```python
from skrisk import load_model, replay_manifest

model = load_model("examples/models/miller.yaml")
result = model.run(
    seed=42,
    nsim=2_000,
    chunk_size=500,
    workers=2,
    manifest_path="results/miller-run.json",
)

# The same manifest is also available without writing a file:
manifest = result.run_manifest()
print(manifest["model_hash"])
print(manifest["result_checksum"])
print(result.provenance["environment"]["packages"])

# Explicit persistence/JSON helpers:
result.write_manifest("results/copy.json")
json_text = result.manifest_json()
```

`Model.run(..., manifest_path=...)` writes the manifest after execution.
`result.write_manifest(path)` creates parent directories and writes strict
UTF-8 JSON (no `NaN`/`Infinity` tokens). Relative model paths are rebased
relative to the manifest file directory when written with `write_manifest`.

`ScenarioComparison` and each `ScenarioRun` also expose manifests:

```python
comparison = model.run_declared_scenarios(seed=42, nsim=500)
comparison.write_manifest("results/scenarios.json")

for name, run in comparison.runs.items():
    run.write_manifest(f"results/scenario-{name}.json")
```

The comparison manifest contains the base model identity, weights and a
complete run manifest for every scenario under `runs`; replay individual
scenario entries with `replay_manifest(comparison_manifest["runs"][name])`
or `model.replay(comparison_manifest["runs"][name])` (the recorded scenario
overrides are applied automatically when replaying with the base model).

## Manifest format version 1

Manifests are JSON objects with `manifest_version: 1`. Each individual run
has `kind: "skrisk.run-manifest"`; scenario comparison manifests use
`kind: "skrisk.scenario-manifest"`. The format is intentionally explicit and
contains both structured sections and the historical top-level keys used by
earlier `result.run_manifest()` callers:

| Field | Description |
| --- | --- |
| `manifest_version` | Manifest schema version (`1`). |
| `kind` | `skrisk.run-manifest` or `skrisk.scenario-manifest`. |
| `created_at`, `timestamps` | ISO-8601 UTC timestamps: `started_at`, `completed_at`, `duration_seconds`, `manifest_created_at`. |
| `model` | `hash`, `hash_algorithm` (`sha256`), `hash_kind` (`canonical` or `runtime`), `schema_version`/`format_version`, `portable`, and `path` (relative when practical). |
| `model_hash`, `model_format_version`, `schema_version` | Convenience mirrors of `model.hash` and the model format schema version (`model.schema_version`). |
| `seed`, `seed_encoding`, `seed_fingerprint` | Original seed (bytes encoded as hex, NumPy `SeedSequence` as an object), typed `seed_encoding` used to reconstruct bytes/`SeedSequence` seeds exactly on replay, and its stable RNG fingerprint. |
| `nsim`, `rng_scheme_version` | Simulation size and deterministic RNG stream scheme version. |
| `sampling_method`, `sampler`, `sampling` | Canonical sampling method and its JSON configuration (for example Sobol `scramble` or LHS stratification). |
| `chunking` | `chunk_size`, `requested_chunk_size`, `chunk_count`, `memory_limit_bytes`, requested/effective `workers`, `parallel_execution`, `worker_start_method` and optional `parallel_fallback`. |
| `run_config` | Complete engine run configuration (kept for backwards compatibility). |
| `environment` | Exported environment snapshot: `format`, `python`, `platform`, `packages` (core dependency versions plus installed optional extras), `lockfile` (`uv.lock` path, algorithm, SHA-256 digest, `present`) and convenience mirrors `python_version`, `platform_string`, `uv_lock_hash`. |
| `uv_lock_hash` | Convenience mirror of `environment.lockfile.hash`. |
| `python_version`, `packages` | Convenience mirrors of `environment.python.version` and `environment.packages`. |
| `input_data` | Input-data provenance: `algorithm`, flat `hashes` map of input node values and distribution specifications to SHA-256 digests, `files` map of external data-file entries (path, format, `data_hash`/`hash`, `file_hash`, columns, column mapping, column hashes, missing-value summary, warnings) recorded from `skrisk.data.load_data` via `Model.run(input_data=...)`, and optional `explicit_samples` checksums/summaries. |
| `input_data_hashes`, `input_hashes` | Convenience mirrors of `input_data.hashes`. |
| `command` | `name`, `arguments` and `argv` captured from process invocation with secrets redacted and paths made relative where practical. |
| `arguments` | Convenience mirror of `command.arguments`. |
| `result` | `outputs`, `nodes`, sanitized `metadata` and `checksums` (`algorithm`, `format`, `overall`, per-node `nodes`, and output subset `outputs`). |
| `result_checksum`, `result_checksums` | Convenience mirrors of `result.checksums.overall` and `result.checksums`. |
| `outputs`, `metadata`, `correlation_diagnostics` | Result metadata and diagnostics compatible with earlier manifests. |
| `scenario` | Present for scenario runs; records the applied scenario specification. |
| Comparison fields | Scenario manifests add `model`/`model_hash`, `environment`, aggregate `timestamps`, `scenario_names`, `scenarios`, `weights`, `normalized_weights`, `config`, `warnings`, `runs` and an aggregate checksum under `result.checksums`. |

### Model identity and schema version

For portable models (Python-defined models using registered operations and
distributions, or YAML-loaded models), `model.hash` is exactly
`model.model_hash` / `model_hash(model)`: SHA-256 over compact key-sorted
canonical JSON of the complete versioned portable model, including
`format_version`, metadata, settings, inputs, distributions, formulas,
operations, outputs, correlations, scenarios and report settings.
`model.schema_version` records the model format version (currently `1`).

Models containing unregistered Python callables cannot be represented in the
portable YAML schema. They still receive a deterministic **runtime
fingerprint** over node types, parameters, metadata and callable code objects,
marked with `hash_kind: "runtime"` and `portable: false`. Such models can be
replayed in Python by passing the same model object; portable models can be
replayed from a model file or manifest alone.

### Result checksums

Result checksums use format `skrisk-result-v1` and SHA-256. Each node gets a
deterministic digest over its value representation: arrays include dtype kind
and item size, shape, and contiguous little-endian bytes for numeric/boolean
data (object arrays are encoded recursively element by element); scalars are
type-tagged (for example distinguishing booleans, integers, float bit patterns
and strings). The overall checksum hashes every sorted node name together with
its digest, so reordering result mapping keys, changing chunk size or changing
worker count does not change checksums.

Because chunks are evaluated independently from absolute observation indices,
results and checksums are identical for sequential, chunked and parallel runs
with the same model, seed, sampling method and `nsim`. `chunk_size` and worker
settings are still recorded so an audit can see exactly how a run was
executed, and replay uses the recorded chunking/worker configuration.

### Paths, secrets and timestamps

Manifests are safe to include in shared replication packages:

- Environment variables are **never** exported. The environment snapshot
  records only Python/platform details, package versions and the lockfile
  digest.
- Command arguments for secret-bearing flags such as `--token`,
  `--password`, `--api-key` and `--authorization` are replaced with
  `[REDACTED]`; inline credentials in URLs and key/value strings are also
  redacted.
- Freeform model metadata and scenario data are sanitized for secret-looking
  keys (`password`, `secret`, `token`, `api_key`, `access_key`,
  `private_key`, `credential`, `authorization`, and similar variants).
- Paths under the working directory (or within two parent hops when rebasing
  to a manifest directory) are recorded as relative paths; paths elsewhere are
  reduced to their file name. The model file itself is never embedded in the
  manifest, and no result observations are included—only digests and shapes.
- The manifest records no secrets by construction, but do not use a secret
  string as the model seed or metadata: the seed is part of the reproducibility
  contract.

## Replay and verification

Replaying a manifest re-executes the recorded run settings and checks:

1. the current model hash equals `manifest.model.hash` (unless verification is
   disabled);
2. every node exists with the same value checksum, including outputs;
3. the overall `result_checksum` matches;
4. the current environment matches the recorded snapshot (reported as
   warnings by default, or as failures with strict verification).

```python
from skrisk import ReplayMismatchError, replay_manifest

# Resolve the model path recorded in the manifest (relative to manifest dir,
# then the current working directory), or pass model=/model_path= explicitly.
replayed = replay_manifest("results/miller-run.json")
assert replayed.replay_verification.verified

# Using an already loaded model:
model = load_model("examples/models/miller.yaml")
replayed = model.replay("results/miller-run.json")
assert replayed.replay_verification.verified

# Strict environment verification fails on package/Python/platform/lockfile
# differences instead of warning.
replayed = replay_manifest("results/miller-run.json", strict_environment=True)

# Compare an existing result without running again:
from skrisk import verify_result_against_manifest

verification = verify_result_against_manifest(manifest, result, model=model)
assert verification.verified
```

`replay_manifest(..., verify=False)` or `model.replay(..., verify=False)`
re-executes without checksum enforcement and leaves `replay_verification` as
`None`. Verified results expose the structured `ReplayVerification` on
`result.replay_verification` (and return it from direct verification calls).
Its JSON-friendly report includes:

- `verified`, `model_hash_matches`, `result_checksum_matches`,
  `environment_matches` and `strict_environment`;
- expected/actual model hashes and overall checksums;
- expected/actual node lists, `missing_nodes`, `unexpected_nodes`,
  `mismatched_nodes`, and per-node expected/actual checksums;
- structured `mismatches` (for example `model_hash`, `result_checksum`,
  `node_checksum`, `manifest_checksum_conflict`, `missing_model_hash`,
  `missing_result_checksums`, `environment`) and `warnings`;
- `replayed_at` and `replay_duration_seconds`.

When replay fails, `ReplayMismatchError` is raised with a readable message, the
full `verification` object and `diagnostics` (`verification.to_dict()`):

```python
try:
    replay_manifest("results/miller-run.json")
except ReplayMismatchError as exc:
    for mismatch in exc.verification.mismatches:
        print(mismatch["kind"], mismatch.get("node"), mismatch["message"])
```

### CLI replay

```bash
uv run skrisk replay results/miller-run.json
uv run skrisk replay results/miller-run.json --model examples/models/miller.yaml
uv run skrisk replay results/miller-run.json --strict-environment
uv run skrisk replay results/miller-run.json --json
uv run skrisk replay results/miller-run.json --no-verify
```

The command exits `0` when verification succeeds (or verification is disabled)
and `1` on mismatch or invalid manifest/model, printing diagnostics to stderr
or a structured verification report to stdout with `--json`.

### Environment differences and limits

- Environment differences are **warnings** by default because bit-identical
  results can be reproduced across some package/platform changes. Use
  `--strict-environment` or `strict_environment=True` for a strict audit gate.
- `uv.lock` digests are recorded when a nearby lockfile is found; the exported
  environment snapshot (Python, platform, package versions and lockfile digest)
  is always present, as required for academic packages and consulting audits.
- Runs using explicit `distribution_samples` record sample checksums and
  result checksums, but cannot be replayed by random sampling; replay raises
  `InvalidParameterError` with a clear message.
- Runtime-fingerprint models (unregistered Python callables) require the same
  Python model object or registered callables to replay.
- Cross-platform or accelerated-BLAS bitwise differences may surface as node
  checksum mismatches; this is intentional verification behavior. Pin the
  environment with `uv.lock`, Python version and package versions, or use the
  environment snapshot to reproduce the original platform.
- Scenario comparison manifests contain per-scenario run manifests. Replay
  each entry under `runs` (the CLI explains this if given the aggregate file
  directly).

## Exporting an academic reproducibility package

The `skrisk export` command and `export_reproducibility_package` API produce a
self-contained, path-safe `.zip`, `.tar` or `.tar.gz` archive in one step. The
command simulates the model once, renders the report and packages the model,
manifest, environment, data, results, report source and citation metadata:

```bash
uv run skrisk export examples/models/miller.yaml \
  --output dist/miller-reproducibility.zip \
  --seed 42 --nsim 2000 --format html,pdf
```

Existing archives are protected by default; pass `--overwrite` explicitly to
replace one. `--no-report` skips Quarto rendering, `--no-model-dag` suppresses
model DAG assets, `--no-samples` excludes `results/samples.csv` for large runs,
`--no-input-files` or
`--max-input-file-bytes` control external input copies, and
`--archive-format zip|tar|tar.gz` (or a `--format` token) selects the archive
container.

The programmatic API takes an already computed result and never runs a
simulation implicitly:

```python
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
    max_input_file_bytes=50 * 1024 * 1024,
)
print(artifacts.archive_path, artifacts.checksums["package-manifest.json"])

verification = verify_reproducibility_package(artifacts.archive_path)
assert verification["valid"]
extract_reproducibility_package(artifacts.archive_path, "dist/extracted")
```

### Package layout

All archive paths are relative POSIX paths with no absolute paths, `..`
traversal, backslashes, symlinks or duplicate members. Extraction validates
every member and its checksums before writing; unsafe or corrupt archives are
rejected.

| Path | Contents |
| --- | --- |
| `README.md` | Package identity, layout, exact `uv`/`skrisk` reproduction commands, expected outputs, environment/input/citation summaries and handover notes. |
| `package-manifest.json` | Versioned package metadata (`kind: skrisk.reproducibility-package`, `format_version: 1`), model/result provenance, archive format/source epoch, warnings and SHA-256 checksums/sizes for every content file. |
| `checksums.sha256` | Standard SHA-256 checksum file covering every member except itself (including `package-manifest.json`), compatible with `sha256sum -c`. |
| `model/model.yaml` | Canonical portable model YAML used for replay. |
| `manifest/run-manifest.json` | Run manifest with model path `../model/model.yaml`, seed/sampling, environment, input hashes and result checksums. |
| `environment/environment.json` | Run environment snapshot (Python, platform, packages, lockfile hash) plus `uv export --frozen` metadata and copy status. |
| `environment/requirements.txt` | Pinned clean-environment requirements derived from the frozen lock export (or a deterministic manifest-package fallback) with the scikit-risk version pinned. |
| `environment/uv-export.txt` | Raw `uv export --frozen --no-hashes --no-emit-project` output when available. |
| `uv.lock`, `environment/uv.lock` | Matching lockfile copy at the package root and under `environment/` so strict replay discovers the recorded lock hash. |
| `data/input-data.json` | Manifest input-data hashes plus per-file copy decisions (included, missing, unsafe path, secret-looking, oversized, hash-mismatched or copy-disabled). |
| `data/files/...` | Copies of permitted external input data files whose raw SHA-256 matches the manifest `file_hash`. |
| `results/summary.csv`, `results/risk_metrics.csv`, `results/samples.csv` | Tidy result tables; samples are optional and can be omitted. |
| `results/metadata.json`, `results/results.json` | Deterministic result metadata, checksums and JSON summary/risk records. |
| `results` / `report/report.html`, `report/report.pdf`, `report/report.docx` | Rendered report files for each selected format. |
| `report/report.json`, `report/manifest.json`, `report/references.bib`, `report/figures/` | Versioned report contract, matching manifest copy, bibliography and materialized figures. |
| `report/model_dag.svg`, `report/model_dag.png` | Deterministic print-friendly model DAG vector asset and raster fallback (also under `report/figures/` and `report/quarto-source/`). |
| `report/quarto-source/` | Complete Quarto source project (branding, sections, bibliography, scripts/styles, figures, model DAG assets and rendered source). |
| `CITATION.cff`, `CITATION.bib`, `citations.json` | Citation File Format metadata, BibTeX model/software citations and structured citation metadata with recommended citation and model/result hashes. |

### Replay from an extracted package

Extract the archive and follow `README.md`; the generated commands are
intentionally exact and include expected outputs:

```bash
unzip miller-reproducibility.zip -d miller-reproducibility
cd miller-reproducibility

uv venv .venv-repro
uv pip install --python .venv-repro/bin/python -r environment/requirements.txt

# Strict deterministic replay (model path resolves from the manifest)
.venv-repro/bin/skrisk replay manifest/run-manifest.json --strict-environment
# Expected: Replay verified: result checksum matches <result_checksum>.

# Exact simulation reproducer
uv run skrisk run model/model.yaml --output reproduced/run \
  --seed 42 --nsim 2000 --sampler monte_carlo
```

The package's `manifest/run-manifest.json` records
`"model": {"path": "../model/model.yaml"}`, so replay resolves the included
model; `--model model/model.yaml` is also documented as an explicit
alternative. `skrisk replay ... --json` reports `"verified": true` with
`result_checksum_actual` and `model_hash_matches`. The package root includes
the lockfile matching the recorded hash so strict environment verification
can succeed in the recreated environment.

### Safety, secrets and determinism

- **Path safety:** input file names are sanitized to safe archive members;
  manifest paths outside relative roots are skipped; archive verification and
  extraction reject traversal (`..`), absolute paths, backslashes, duplicate
  names, symlinks and link entries (ZIP-slip guard).
- **Secrets:** environment variables are never included. Secret-looking file
  names (`.env`, `.pem`, `.key`, `credentials`, tokens/passwords/secrets, etc.)
  are not copied and are listed with `reason: potential_secret`; derived
  metadata/citations are sanitized. Model YAML is packaged verbatim because it
  is the replay artifact—never place secrets in model metadata, seeds or file
  names.
- **Large files:** input copies larger than `max_input_file_bytes` (default
  50 MiB) are skipped with a warning while hashes remain recorded; use
  `include_samples=False` / `--no-samples` for very large result sets.
- **Overwrites:** archive paths are written atomically and existing packages
  raise `FileExistsError` unless `overwrite=True`/`--overwrite` is explicit.
- **Deterministic metadata:** JSON keys, file order, README/citations and
  ZIP/TAR/gzip timestamps use the manifest timestamp (fixed epoch); exporting
  the same precomputed result twice produces identical archive bytes for fixed
  report artifacts. `package-manifest.json` and `checksums.sha256` cross-check
  every contained file.

## Academic replication package checklist

A minimal reproducible package can be archived with:

1. the portable model YAML file (`dump_model` / `load_model`);
2. the run manifest JSON (`result.write_manifest`) and, for studies, the
   scenario comparison manifest;
3. input data files whose hashes match `input_data.hashes` (or
   `input_data.files` hashes when data loaders record file-level hashes);
4. the environment snapshot from the manifest plus the pinned `uv.lock` and
   Python version;
5. exact commands/arguments and the verification command
   (`skrisk replay ... --strict-environment`);
6. result tables/figures regenerated from the verified replay, with the
   `result_checksum` cited in the manuscript or audit memo.

For a one-command archive of all of the above with checksums, citations,
Quarto source and rendered reports, use `skrisk export` / `export_reproducibility_package`
and retain the resulting archive plus its `package-manifest.json` and
`checksums.sha256` in the journal supplement or engagement archive.

## Consulting audit trail checklist

- Store the manifest next to every deliverable/result set; retain the base
  model YAML and any scenario manifest.
- Record the model `model_hash`, `model_format_version`, `result_checksum`,
  `rng_scheme_version`, seed, sampling strategy, `nsim`, package versions and
  `uv.lock` digest in the engagement file.
- Verify archived manifests before reusing results; mismatches identify the
  exact model or node that changed.
- Keep manifests free of secrets: review model metadata and scenario inputs
  before accepting them into an audit package; use `--model`/`--strict-environment`
  on replay in a pinned environment.
- Treat manifest format versions as a public compatibility contract; future
  changes increment `manifest_version` and provide migration guidance.
