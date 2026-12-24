# Command-line interface

The `skrisk` CLI is built with [Typer](https://typer.tiangolo.com/) and
[Rich](https://rich.readthedocs.io/). It is installed by the package's
`[project.scripts]` entry point and works as a console command or through
`python -m skrisk`:

```bash
uv run skrisk --help
uv run skrisk --version
uv run skrisk init model.yaml
uv run skrisk validate model.yaml
uv run skrisk run model.yaml --output results/run --seed 42 --nsim 2000
uv run skrisk list-distributions
uv run skrisk schema --compact
uv run skrisk replay results/run/manifest.json
```

Every command supports `--json` where meaningful for scripts, CI and
consulting pipelines. JSON mode writes strict JSON to stdout and suppresses
Rich progress/banners so stdout stays parseable. Human mode uses Rich tables,
colour and progress on interactive terminals (progress is written to stderr).

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success. |
| `1` | Model validation, simulation, replay or filesystem error. Readable diagnostics are printed to stderr in human mode or returned as JSON error payloads with `--json`. |
| `2` | Command-line usage error (missing required arguments/options, invalid integer option values, unknown command). |

The engine remains free of printing: progress is passed into `Model.run` as a
callback and all rendering is handled by the CLI layer.

## Commands

### `skrisk init`

Scaffold a valid starter YAML model using the same portable schema and
`dump_model` serializer as the Python API:

```bash
uv run skrisk init model.yaml
uv run skrisk init --output pricing.yaml --name pricing --title "Pricing model"
uv run skrisk init model.yaml --force
uv run skrisk init pricing.yaml --json
```

Options: `PATH` or `--output/-o` (default `model.yaml`), `--name`, `--title`,
`--force/-f` and `--json`. Existing files are protected unless `--force` is
passed. JSON output contains `path`, `model_hash`, `format_version` and
`created`.

### `skrisk validate`

Validate a model file with the same safe YAML loader, JSON Schema and graph
validator as `load_model`/`validate_model_file`:

```bash
uv run skrisk validate examples/models/miller.yaml
uv run skrisk validate broken.yaml --json
```

Exit code is `0` for valid models and `1` for invalid or unreadable models.
Invalid-model diagnostics include node names, document paths and issue codes
(for example `node 'cost' distributions.cost: ... [invalid_parameter]`). JSON
output includes `valid`, `error_count`, `warning_count`, `errors` and
`warnings`, with each issue carrying `code`, `message`, `node`, `path` and
`severity`.

### `skrisk run`

Load, validate and simulate a model, writing artifacts to an **explicit output
directory**:

```bash
uv run skrisk run examples/models/miller.yaml \
  --output out/miller \
  --seed 42 \
  --nsim 2000 \
  --sampler latin_hypercube \
  --manifest out/miller/manifest.json

uv run skrisk run model.yaml --output out/model --seed 7 --nsim 500 --json
```

Required option: `--output/-o` (alias `--output-dir`).

Common options:

- `MODEL` (or `--model PATH`): YAML model file;
- `--seed`: integer or string seed override (defaults to the model seed);
- `--nsim`: positive simulation count override (defaults to the model `nsim`);
- `--sampler` (alias `--sampling`): `monte_carlo`/`mc`,
  `latin_hypercube`/`lhs`, `sobol` or `halton`;
- `--manifest PATH`: explicit manifest path (default:
  `<output>/manifest.json`);
- `--chunk-size`: observations per simulation chunk;
- `--workers`: worker processes for independent chunks (default `1`);
- `--progress/--no-progress`: force or disable the Rich progress bar (auto on
  interactive terminals; always disabled in JSON mode);
- `--json`: print a machine-readable completion payload and suppress Rich
  output.

Artifacts written inside the output directory:

| File | Contents |
| --- | --- |
| `manifest.json` (or `--manifest PATH`) | Versioned run manifest with model/schema hash, seed, `nsim`, sampler/chunking/worker settings, input hashes, environment snapshot, command/arguments, timestamps and result checksums. |
| `results.json` | JSON-safe run metadata, output list, per-node/output checksums and the summary statistics table. |
| `summary.csv` | Pandas summary table (`SimulationResult.summary().to_dataframe()`) for output nodes. |
| `samples.csv` | One column per output node and one row per simulation observation; ragged/object outputs are serialized as JSON strings. |

The command uses `skrisk.services.run_model_file`, which delegates to
`load_model` and `Model.run`; there is no duplicate simulation or validation
logic in the CLI. A completed manifest can be verified immediately with
`uv run skrisk replay out/model/manifest.json`.

### `skrisk list-distributions`

List registered distributions with parameter names/required flags/truncation
support and descriptions:

```bash
uv run skrisk list-distributions
uv run skrisk list-distributions --json
```

### `skrisk schema`

Print or write the generated model format JSON Schema (same behavior as the
Python `model_schema`/`model_schema_json` helpers):

```bash
uv run skrisk schema
uv run skrisk schema --version 1
uv run skrisk schema --compact
uv run skrisk schema --json
uv run skrisk schema --output build/model-v1.schema.json
```

### `skrisk replay`

Replay a run manifest produced by `skrisk run` (or `SimulationResult.write_manifest`)
and verify model/result checksums, with optional strict environment checks:

```bash
uv run skrisk replay out/model/manifest.json
uv run skrisk replay out/model/manifest.json --model model.yaml
uv run skrisk replay out/model/manifest.json --strict-environment
uv run skrisk replay out/model/manifest.json --json
uv run skrisk replay out/model/manifest.json --no-verify
```

See the [reproducibility guide](reproducibility.md) for manifest fields,
verification semantics and mismatch diagnostics.

## Shared service layer

The CLI commands delegate work to `skrisk.services` and the public Python API
rather than duplicating logic:

- `initialize_model_file` — build a starter `Model` and save it with
  `dump_model`;
- `validate_model_path` — call `validate_model_file`/schema validation;
- `run_model_file` — call `load_model` and `Model.run`, write result artifacts
  and the manifest via `result.run_manifest`/`write_run_manifest`;
- `distribution_catalog` — inspect the same distribution registry used by
  `Model.add_distribution`.

This keeps `skrisk run`, `skrisk validate`, `python -m skrisk` and Python API
calls consistent for model files, validation errors, sampling and
manifests. Programmatic users can also call `skrisk.services.run_model_file`
directly when they want the same artifact layout without Rich output.
