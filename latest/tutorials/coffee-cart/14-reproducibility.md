# Chapter 14: Reproducibility and package verification

A report can explain a result, but reproducibility requires evidence that the result can be reconstructed and checked: the exact model, seed, simulation configuration, environment snapshot, result checksums, input provenance, generated report and citation metadata bundled into a self-contained archive. If a reviewer asks “was this really produced by that model with that seed, and did any table or number drift?”, the manifest and replay workflow should answer with a deterministic verification result rather than a promise.

This chapter completes the Riverbend Coffee course by teaching run manifests, model/result checksums, environment snapshots, strict replay, reproducibility package export/extract/verify and citation metadata. It verifies both the fast checkpoint package generated on demand and the committed full package with the rendered report.

## What you will build

Using the consolidated final model (no graph changes), you will:

- generate and inspect a version 1 `skrisk.run-manifest` for the final model run (`seed=42`, `nsim=4096`, Latin Hypercube):
- model hash, seed encoding/fingerprint, sampling and chunking settings;
- environment snapshot (Python, platform, packages, `uv.lock` digest);
- input hashes and per-node/result checksums; and
- command/path sanitization rules;
- verify a result against its manifest and replay it with strict environment checking;
- detect a tampered manifest (`manifest_checksum_conflict`/mismatch errors);
- export a deterministic reproducibility package archive, verify it, extract it, inspect `README.md`, `checksums.sha256`, `CITATION.cff`, `CITATION.bib` and `citations.json`, and replay the extracted manifest;
- inspect the committed full package `examples/tutorials/coffee_cart/reproducibility/riverbend-coffee-reproducibility.zip` (64 members including HTML/PDF/DOCX report, Quarto source and environment);
- use Workbench package export directly while keeping strict replay, extraction and verification as documented CLI/Python hybrid steps.

The model hash remains `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7`; the default result checksum remains `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb`.

## Learning goals

By the end of this chapter you will be able to:

- explain what is recorded in a run manifest and why it contains checksums rather than raw observations or environment secrets;
- distinguish portable canonical model hashes, runtime fingerprints and deterministic result checksums;
- verify a result against a manifest, replay a saved run and interpret environment warnings versus strict-environment failures;
- explain deterministic replay limits across platforms and optional dependencies;
- export, verify, extract and replay a self-contained reproducibility package and inspect its citations/checksums; and
- use the Workbench export page for basic packaging while documenting the hybrid CLI/Python verification boundary.

## Theory in context

### What reproducibility has to capture

A simulation result is reproducible only relative to a complete recipe:

1. **model identity** — canonical model hash over the versioned portable model (model structure, metadata, scenarios, report settings);
2. **randomness** — seed, typed seed encoding, seed fingerprint and RNG scheme version;
3. **execution design** — `nsim`, sampling method/config (Sobol scramble or LHS strata), chunk size and worker count;
4. **input provenance** — hashes of model input values and external data files/columns;
5. **environment** — Python version, platform, installed core/optional package versions and `uv.lock` digest; and
6. **result identity** — per-node and overall deterministic result checksums.

The **run manifest** (`skrisk.run-manifest`, `manifest_version: 1`) records all six as JSON. The **result checksum** uses format `skrisk-result-v1` and SHA-256: arrays include dtype kind/item size/shape/contiguous little-endian bytes; object arrays encode elements recursively; scalars are type-tagged. The overall checksum hashes sorted node names with their digests, so reordering mapping keys, changing chunk size or using workers does not change the checksum. Changing the model, seed, sampler or `nsim` does.

**Assumptions and limits.** Bitwise reproducibility depends on the same platform/math libraries/package versions; cross-platform BLAS/vectorized math can differ in last bits and therefore fail strict checksum comparison. Use the environment snapshot/`uv.lock` to reproduce the environment or interpret mismatches carefully. Models with unregistered Python callables receive a runtime fingerprint (`hash_kind: runtime`, `portable: false`) and require the same Python model object or registered callables to replay. Explicit `distribution_samples` bypass random sampling and cannot be replayed by sampling. Manifests never export environment variables, sanitize secrets from command arguments/metadata, and record only digests/shapes—not raw result observations.

### Replay and verification semantics

`verify_result_against_manifest(manifest, result, model=model)` checks model hash and node/overall checksums without running again. `replay_manifest(...)` (or `model.replay(...)`) re-executes the recorded model, seed, `nsim`, sampler and chunk/worker settings, then compares:

1. current model hash to `manifest.model.hash`;
2. every node exists with matching per-node checksum;
3. overall `result_checksum` matches; and
4. current environment matches the recorded snapshot.

`ReplayVerification` exposes `verified`, `model_hash_matches`, `result_checksum_matches`, `environment_matches`, `strict_environment`, expected/actual hashes/checksums, missing/unexpected/mismatched nodes, structured `mismatches`, `warnings` and timing. A failed replay raises `ReplayMismatchError` with the full verification object.

By default environment differences are warnings because results can be bit-identical across some platform/package changes. Pass `strict_environment=True`/`--strict-environment` for an audit gate that treats environment differences as failures. Also note a manifest's own checksum integrity: tampering with `result_checksum` in a saved manifest triggers a `manifest_checksum_conflict` before/with simulation verification, as the chapter checkpoint demonstrates.

Scenario comparison manifests (`kind: skrisk.scenario-manifest`) contain a complete run manifest for each scenario under `runs`; replay each scenario entry individually with `replay_manifest(comparison_manifest["runs"][name])` or `model.replay(...)`. The aggregate scenario manifest itself is not a single run replay unit.

### Reproducibility package contract and safety

`skrisk export` / `export_reproducibility_package` (Python) and `run_export` (service) create a self-contained `.zip`, `.tar` or `.tar.gz` archive containing:

| Path | Contents |
| --- | --- |
| `README.md` | Package identity, layout, exact `uv`/`skrisk` reproduction commands, expected checksums/outputs and handover notes |
| `package-manifest.json` | Versioned package metadata (`kind: skrisk.reproducibility-package`, format version 1), provenance, warnings and SHA-256 checksums/sizes for every content file |
| `checksums.sha256` | Standard `sha256sum -c` file covering every member except itself (including `package-manifest.json`) |
| `model/model.yaml` | Canonical portable model YAML |
| `manifest/run-manifest.json` | Run manifest with model path `../model/model.yaml` so replay resolves the included model |
| `environment/environment.json`, `requirements.txt`, `uv-export.txt`, `uv.lock` | Environment snapshot, pinned frozen-lock requirements, raw uv export and lockfile copy |
| `data/input-data.json`, `data/files/...` | Input-data hashes and permitted copies of hash-matching input files |
| `results/{summary.csv,risk_metrics.csv,samples.csv,metadata.json,results.json}` | Tidy result tables, metadata/results and provenance |
| `report/report.{html,pdf,docx}`, `report/report.json`, `report/manifest.json`, `report/references.bib`, `report/figures/`, `report/model_dag.svg/png`, `report/quarto-source/` | Rendered report, contract, bibliography, figures, DAG assets and editable source (when report rendering is included) |
| `CITATION.cff`, `CITATION.bib`, `citations.json` | Citation File Format metadata, BibTeX and structured recommended citation metadata |

All archive member paths are validated against absolute paths, `..` traversal, backslashes, duplicate members, symlinks and checksum mismatches. Secret-looking inputs (`.env`, keys, credentials/tokens/passwords/secrets) are not copied and oversized files above `max_input_file_bytes` (default 50 MiB) are skipped with warnings while hashes stay recorded. Existing archives are protected unless `--overwrite`/`overwrite=True`. The archive uses deterministic timestamps/metadata derived from the run manifest.

**Limits.** The package is a handover/verification artifact, not a sandbox. Strict environment replay on another OS requires recreating the environment snapshot/lockfile; use `--no-report` when Quarto/Typst are unavailable, and never put secrets in model metadata, seeds, brand files or filenames. Package report rendering does not automatically compute declared scenarios (same contract rule as chapter 13); the committed package report contains the standard sections with a scenarios placeholder. A frozen cache/`freeze: auto` is a writing convenience, not a substitute for fresh replay.

See the [reproducibility guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>) and [reproducibility how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reproducibility.html>) for full schema and safety details.

## Change the model, node by node

No nodes, edges, parameters, correlations, scenarios or settings change in chapter 14. The model is the consolidated final reference model from chapter 11. The DAG is unchanged:

Model DAG: Riverbend Coffee: second cart and festival contract 31 nodes · 35 edges · valid (0 errors · 0 warnings)

Diff against previous model: unchanged from chapter 13 (0 added, 0 removed, 0 changed nodes or edges). See [`dag-step-11-yaml-cli.svg`](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg>). Provenance and packaging are execution/verification layers outside the graph.

## Build it in Python

### Inspect the manifest and verify a result

```
from skrisk import load_model, verify_result_against_manifest

model = load_model("examples/models/riverbend_coffee.yaml")
result = model.run(seed=42, nsim=4_096)
manifest = result.run_manifest()

assert manifest["manifest_version"] == 1
assert manifest["kind"] == "skrisk.run-manifest"
assert manifest["model_hash"] == model.model_hash
assert manifest["result_checksum"] == result.result_checksum
assert manifest["seed"] == 42 and manifest["nsim"] == 4_096
assert manifest["seed_encoding"] and manifest["seed_fingerprint"]
assert manifest["environment"]["format"] == "skrisk-environment-v1"
assert manifest["environment"]["lockfile"]["hash"]
assert manifest["input_data"]["hashes"]

verification = verify_result_against_manifest(manifest, result, model=model)
assert verification.verified is True
```

Replay from an explicit manifest file:

```
from skrisk import ReplayMismatchError, replay_manifest

result.write_manifest("out/riverbend-run.json")
replayed = replay_manifest(
    "out/riverbend-run.json",
    model_path="examples/models/riverbend_coffee.yaml",
    strict_environment=True,
)
assert replayed.replay_verification.verified is True
assert replayed.result_checksum == result.result_checksum

# Tampering with a saved manifest is rejected.
import json
from pathlib import Path

tampered = dict(manifest)
tampered["result_checksum"] = "0" * 64
tampered_path = Path("out/tampered-manifest.json")
tampered_path.write_text(
    json.dumps(tampered, indent=2, sort_keys=True) + "\n",
    encoding="utf-8",
)
replay_manifest(
    tampered_path,
    model_path="examples/models/riverbend_coffee.yaml",
)
```

The tampered replay raises `ReplayMismatchError` and reports `manifest_checksum_conflict` because the top-level `result_checksum` no longer matches the nested result checksum map. The checkpoint asserts that behavior. In real life, preserve the original manifest and investigate any checksum mismatch rather than editing it.

### Export, verify, extract and replay a package

```
from pathlib import Path

from skrisk import (
    export_reproducibility_package,
    extract_reproducibility_package,
    verify_reproducibility_package,
)

first = export_reproducibility_package(
    model,
    result,
    "out/riverbend-reproducibility.zip",
    include_report=False,  # fast package; add report_formats when Quarto works
    include_samples=True,
    lockfile_path="uv.lock",
    overwrite=True,
)
second = export_reproducibility_package(
    model,
    result,
    "out/riverbend-reproducibility-copy.zip",
    include_report=False,
    include_samples=True,
    lockfile_path="uv.lock",
    overwrite=True,
)
assert first.checksums == second.checksums
assert (
    Path("out/riverbend-reproducibility.zip").read_bytes()
    == Path("out/riverbend-reproducibility-copy.zip").read_bytes()
)

verification = verify_reproducibility_package("out/riverbend-reproducibility.zip")
assert verification["valid"] is True

extracted = extract_reproducibility_package(
    "out/riverbend-reproducibility.zip",
    "out/riverbend-extracted",
)
replayed = replay_manifest(
    extracted / "manifest" / "run-manifest.json",
    strict_environment=True,
)
assert replayed.replay_verification.verified is True
```

For a report-included package, pass `report_formats=("html", "pdf", "docx")`, `brand_file=...`, `bibliography=...`, `outputs=["total_profit"]`, `stoplight_thresholds=(0.0, 2_000.0)`, `risk_tail="lower"` and keep `include_report=True`. This requires Quarto (and Typst for PDF) and is what generated the committed archive in `reproducibility/`.

Run the complete chapter checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-14-reproducibility.py
```

Expected output:

```
Nodes: 31
Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7
Result checksum: ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb
Manifest: version=1 kind=skrisk.run-manifest seed=42 nsim=4096 sampling=latin_hypercube
Environment: format=skrisk-environment-v1 python=3.15.3 uv_lock_hash=e191a8fe6161...
Replay strict environment: verified=True checksum_matches=True
Tampered manifest rejected: ['manifest_checksum_conflict']
Package: format=zip members=31 valid=True
Package extraction replay: verified=True model_hash_matches=True
Package deterministic export: True
Package citations: CITATION.cff, CITATION.bib, citations.json
Committed package: members=64 valid=True replay_verified=True
Committed archive sha256: 15b55aaea761f276ef46aad205016d014f8a842be6f466cba2b3a29dd47553c3
```

The Python version/hash/archive checksum and committed package replay line are environment/committed-artifact specific: on the Linux reference environment `replay_verified=True`; on a different platform the committed archive's recorded checksum may differ while the freshly exported checkpoint package still replays strictly on the current platform. The complete script is [`step-14-reproducibility.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-14-reproducibility.py>).

## Build it from YAML and the CLI

### Run, replay and strict environment checking

```
uv run skrisk run examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-run --seed 42 --nsim 4096 \
  --sampler latin_hypercube --json

uv run skrisk replay /tmp/riverbend-run/manifest.json \
  --model examples/models/riverbend_coffee.yaml --json
uv run skrisk replay /tmp/riverbend-run/manifest.json \
  --model examples/models/riverbend_coffee.yaml --strict-environment --json
uv run skrisk replay /tmp/riverbend-run/manifest.json \
  --model examples/models/riverbend_coffee.yaml --no-verify
```

`skrisk run` writes a sanitized model path into the manifest relative to the output directory when practical and otherwise only its file name. For a temporary output directory outside the repository, pass the model explicitly with `--model` (or `replay_manifest(..., model_path=...)`); exported packages include `../model/model.yaml` so the included model resolves automatically.

`replay --json` prints a verification report. Key fields from replaying the committed package manifest in this environment:

```
{
  "verified": true,
  "model_hash_matches": true,
  "result_checksum_matches": true,
  "strict_environment": false,
  "result_checksum_expected": "ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb",
  "result_checksum_actual": "ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb"
}
```

The command exits `0` when verification succeeds (or is disabled) and `1` on mismatch or invalid manifest/model. Use `--strict-environment` when you want package/Python/platform/lockfile differences to fail rather than warn; expect it to fail if you run on a different environment than the recording.

### Export, verify and replay from the CLI

```
uv run skrisk export examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-reproducibility.zip \
  --seed 42 --nsim 4096 --sampler latin_hypercube \
  --format html,pdf,docx --overwrite --json
```

`--json` returns keys `status`, `model`, `archive`, `archive_path`, `archive_format`, `output_dir`, `files`, `checksums`, `package_manifest` and `warnings`. For a fast package without Quarto/Typst:

```
uv run skrisk export examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-fast.tar.gz \
  --seed 42 --nsim 256 \
  --no-report --archive-format tar.gz --overwrite --json
```

The fast export returns `status: "ok"`, `archive_format: "tar.gz"` and the member/checksum summary; no report rendering is attempted. To verify and replay the committed package:

```
rm -rf /tmp/riverbend-committed
unzip examples/tutorials/coffee_cart/reproducibility/riverbend-coffee-reproducibility.zip \
  -d /tmp/riverbend-committed
(cd /tmp/riverbend-committed && sha256sum -c checksums.sha256)
# Run from the scikit-risk repository checkout so uv finds this project:
uv run skrisk replay /tmp/riverbend-committed/manifest/run-manifest.json --json
# Strict audit gate on the recorded environment:
uv run skrisk replay /tmp/riverbend-committed/manifest/run-manifest.json \
  --strict-environment --json
```

The extracted archive is not itself a `uv` project, so run `uv run skrisk` from the repository checkout with the absolute manifest path, or use the clean-environment recipe in the package `README.md` (`uv venv .venv-repro`, `uv pip install --python .venv-repro/bin/python -r environment/requirements.txt`, then `.venv-repro/bin/skrisk replay manifest/run-manifest.json --strict-environment` from the extracted root). The package `README.md` also records the expected checksum, model hash, seed/`nsim`/sampler, citation recommendation and package layout.

## Build it in the Workbench

The Workbench **Export** page creates a reproducibility package archive inside the workspace:

1. Open **Export** in the left navigation.
2. In **Model path**, enter `examples/models/riverbend_coffee.yaml`.
3. In **Archive path**, enter `exports/riverbend-coffee-demo.zip`.
4. Check **Include Quarto report** if you want the archive to contain a rendered report (requires Quarto/Typst for the requested format; this takes longer) and **Overwrite existing archive** when replacing one.
5. Click **Export package**. The page runs the shared export service in a background worker and shows an archive card with the exact path, member count, format and any warnings (for example skipped secret-looking or oversized input copies).

![Workbench Export page after exporting the Riverbend Coffee reproducibility package with report included](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-export-package-step-14.png>)

*Figure 14.1 — The Workbench Export page after exporting `exports/riverbend-coffee-demo.zip` from the final model with the Quarto report included. The result card shows the archive path, `77 files` and `format zip`; the same service writes the path-safe archive described above.*

> [!NOTE]
>
> **Workbench path and hybrid boundaries**
>
> The Workbench directly provides workspace-confined package export with model path, archive path, optional Quarto report and overwrite controls. Strict replay verification, package extraction/verification (`verify_reproducibility_package`, `extract_reproducibility_package`) and advanced options (archive format `tar`/`tar.gz`, `--no-report`, input-file selection/limits, lockfile path, explicit report formats/branding/ stoplight options) are CLI/Python hybrid workflows (`G10`, `G15`). After exporting from Workbench, extract the archive and run `skrisk replay` or the Python verification helpers as shown above; the Workbench does not embed a replay/verify button in this version.

## Run it and interpret the result

The committed Riverbend reproducibility package records:

| Field | Value |
| --- | --- |
| Archive | `examples/tutorials/coffee_cart/reproducibility/riverbend-coffee-reproducibility.zip` |
| Archive format | `zip` |
| Archive size / SHA-256 | 7,147,604 bytes / `15b55aaea761f276ef46aad205016d014f8a842be6f466cba2b3a29dd47553c3` |
| Package manifest | `kind: skrisk.reproducibility-package`, version `1`, SHA-256 algorithm |
| Members | 64 files, including report HTML/PDF/DOCX, report.json, figures, DAG assets, Quarto source, model, manifest, environment, results, citations |
| Model hash | `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7` |
| Result checksum | `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |
| Seed / `nsim` / sampler | `42` / `4096` / `latin_hypercube` |
| Verification | `valid=True`, 64 files verified, 0 errors |
| Extracted replay | `verified=True`, model hash matches, result checksum matches |
| Citations | `CITATION.cff`, `CITATION.bib`, `citations.json` |

### Package layout highlights

```
README.md
package-manifest.json
checksums.sha256
model/model.yaml
manifest/run-manifest.json
environment/{environment.json,requirements.txt,uv-export.txt,uv.lock}
data/input-data.json
results/{summary.csv,risk_metrics.csv,samples.csv,metadata.json,results.json}
report/report.html, report/report.pdf, report/report.docx
report/{report.json,manifest.json,references.bib}
report/{model_dag.svg,model_dag.png,figures/,quarto-source/}
CITATION.cff, CITATION.bib, citations.json
```

The package manifest's `run` section records seed/`nsim`/sampling/result checksum, `report` records formats/rendered status/model DAG inclusion and Quarto version, `environment` records Python/platform/lock hash/uv export mode, and `citations` records BibTeX/CFF/JSON paths plus the recommended citation. `checksums.sha256` uses `sha256sum` format and excludes only itself.

### Interpretation checklist

- Verify the manifest's model hash, result checksum, seed/`nsim`/sampler and environment snapshot before trusting the archive.
- Confirm `verify_reproducibility_package` returns `valid=True` with zero errors and that `checksums.sha256` covers every member except itself.
- Extract to a fresh directory, inspect `README.md` commands, and replay `manifest/run-manifest.json`; check `model_hash_matches`, `result_checksum_matches` and `verified`.
- Use `--strict-environment` when the recording environment matters; treat environment mismatches separately from result checksum mismatches.
- Inspect `report/` members and `report/quarto-source/` in the package; a report without its contract/manifest cannot be audited.
- Check citation metadata (`CITATION.cff`, `CITATION.bib`, `citations.json`) names authors/title/version/model hash/result checksum correctly.
- Confirm no secrets/oversized inputs were copied and warnings are explained.
- Remember the committed archive hash is artifact-specific; cross-platform model/result checksums are the portable verification targets.

> [!WARNING]
>
> **Pitfall: editing manifests, sharing across platforms and trusting frozen caches**
>
> Never “fix” a replay mismatch by editing the manifest's checksum. A changed manifest checksum produces `manifest_checksum_conflict` and hides the real cause. On another OS/BLAS stack, expect possible last-bit result differences; recreate the pinned environment or document the mismatch rather than disabling verification silently. `--strict-environment` checks environment snapshots, not secrets; keep credentials out of metadata/seeds/brand files/input filenames. Finally, cached Quarto execution outputs are not a substitute for a fresh replay check before submission.

## Checkpoint

**Python checkpoint**: [`step-14-reproducibility.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-14-reproducibility.py>)  
**Portable model YAML**: [`step-11-yaml-cli.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml>) (reused because chapter 14 changes no model nodes)  
**Committed package**: [`riverbend-coffee-reproducibility.zip`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reproducibility/riverbend-coffee-reproducibility.zip>)  
**Metadata / reports**: [`reference-metadata.json`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reference-metadata.json>) · [committed report artifacts](<https://github.com/qu4nt/scikit-risk/tree/main/examples/tutorials/coffee_cart/reports>)  
**Workbench**: [Export package screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-export-package-step-14.png>)

| Check | Expected value |
| --- | --- |
| Manifest | version 1, kind `skrisk.run-manifest`, seed `42`, `nsim=4096`, `latin_hypercube` |
| Environment snapshot | `skrisk-environment-v1`, Python/platform/packages, lockfile hash |
| Result verification | `verified=True`, model/result match |
| Tampered manifest | rejected (`manifest_checksum_conflict`) |
| Fast checkpoint package | 31 members, `valid=True`, deterministic repeated bytes |
| Extracted package replay | `verified=True`, `model_hash_matches=True` |
| Committed package | 64 members, `valid=True`, report HTML/PDF/DOCX included; reference-environment replay verified and local replay matches a same-platform rerun |
| Committed archive SHA-256 | `15b55aaea761f276ef46aad205016d014f8a842be6f466cba2b3a29dd47553c3` |
| Citations | `CITATION.cff`, `CITATION.bib`, `citations.json` |
| Model / result identity | `1aa852e4...ba7` / `ea12d60f...27fb` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. Result checksums on the committed reference environment are recorded above and in the package metadata; compare Python/YAML results and repeated runs on your own platform, and use the environment snapshot/`uv.lock` or `--strict-environment` for audit gates. The committed archive file hash is artifact-specific.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-14-reproducibility.py
uv run python scripts/generate_tutorial_artifacts.py --check
rm -rf /tmp/riverbend-committed
unzip -q examples/tutorials/coffee_cart/reproducibility/riverbend-coffee-reproducibility.zip \
  -d /tmp/riverbend-committed
uv run python -m skrisk replay \
  /tmp/riverbend-committed/manifest/run-manifest.json --json
```

## Common pitfalls

Common misinterpretations and recovery:

- **Editing a manifest to resolve a mismatch.** Keep the original; inspect `mismatches`, `missing_nodes`, `unexpected_nodes` and environment differences. A modified manifest is rejected as a checksum conflict.
- **Expecting strict environment replay on another machine.** Strict checks environment/lockfile/package versions; use the snapshot and `uv.lock`/requirements to recreate the environment, or use non-strict verification and record environment warnings.
- **Assuming cross-platform bitwise identity.** BLAS/CPU last-bit differences can change node checksums; compare same-platform repeated runs and use model hashes/contract metadata portably.
- **Forgetting optional tools for packaged reports.** Use `--no-report` for a fast package or install Quarto/Typst/LaTeX; report rendering inside the package follows the chapter 13 tool rules.
- **Trying to replay aggregate scenario manifests as one run.** Replay each scenario entry under `runs`; use the scenario definitions/scenario manifest to apply overrides.
- **Putting secrets in metadata, seeds or filenames.** Manifests/packages sanitize some fields but you should never store secrets in the model in the first place; secret-looking input files are skipped, not encrypted.
- **Assuming package export implies model validity.** A deterministic replay proves consistency with the recorded model/result, not that assumptions are correct or the model is useful.
- **Running `uv run skrisk` inside the extracted package directory.** The archive contains the pinned `uv.lock` and requirements, not a `pyproject.toml`, so `uv run` cannot spawn the project CLI there. Run from the repository checkout with the manifest path, or create the documented `.venv-repro` environment and call `.venv-repro/bin/skrisk`.
- **Losing citation/provenance metadata.** Keep `CITATION.cff`, `CITATION.bib`, `citations.json`, `report.json` and `package-manifest.json` together; regenerate via the artifact generator rather than editing derived files.
- **Expecting Workbench to verify/extract packages.** Workbench export is direct; `skrisk replay`, verification/extraction and advanced package options are hybrid CLI/Python workflows (`G10`/`G15`).

## Exercises and further reading

1. **Replay with different chunking/workers.** Run the final model with `chunk_size=64` and `workers=2`, save its manifest, and replay it. Confirm chunk/worker changes preserve the result checksum while being recorded in the manifest.
2. **Tamper with a copy.** Modify a node checksum or result checksum in a copy of the manifest and run `skrisk replay`; inspect the mismatches and exit code. Restore/ignore the copy and never edit original manifests.
3. **Compare archive formats and report inclusion.** Export `/tmp` packages as zip, tar and tar.gz with and without `--no-report`. Compare member counts, sizes and README commands; explain why `--no-report` is useful without Quarto.
4. **Extract and run a clean-environment replay.** Extract the committed package to `/tmp`, follow the README's `uv venv` + requirements install path (or create an isolated environment), run `skrisk replay    manifest/run-manifest.json --strict-environment`, and compare the printed result checksum.
5. **Inspect citations.** Open `CITATION.cff`, `CITATION.bib` and `citations.json` from the extracted package; verify authors, title, version, license, model hash and recommended citation. Add a new citation to `references.bib`, regenerate, and check it appears in report references and package citation metadata.
6. **Use the Workbench export page.** Export a package from the final model with and without the Quarto report; extract the archive and verify it with the CLI/Python helpers. Document which steps were direct UI and which were hybrid.

Further reading:

- [Run manifests and deterministic replay guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>)
- [Build reproducibility packages how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reproducibility.html>)
- [Workbench export page](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>)
- [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>)
- [Theory: deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>)
- [Return to the tutorial overview](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>)
