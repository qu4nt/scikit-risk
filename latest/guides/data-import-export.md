# Data import and result export

Consulting inputs often arrive as CSV or Excel spreadsheets, and simulation results need to be shared as tidy CSV/Parquet files or archived with enough metadata to reproduce and audit a run. These utilities live in `skrisk.data` and `skrisk.export` and are also re-exported from `skrisk`; they are separate from the simulation engine.

## Optional dependencies

CSV loading uses pandas (a core dependency). Reading XLSX workbooks and writing Parquet require optional packages:

```
# Excel/XLSX support (openpyxl)
uv sync --locked --extra excel
# Aliases: xlsx also installs openpyxl.

# Add to an installed project:
uv add "scikit-risk[excel]"

# Parquet support (pyarrow)
uv sync --locked --extra parquet
# Alias: arrow also installs pyarrow.
uv add "scikit-risk[parquet]"
```

If XLSX/Parquet support is missing, the API (and `skrisk fit` for XLSX) raises an actionable `ImportError` naming the relevant extra and `uv add` command.

## Loading and validating data

Use `load_data` for CSV/TSV/XLSX auto-detection, or `load_csv`/`load_excel` for explicit formats:

```
from skrisk import load_data, Model

loaded = load_data(
    "history/sales.csv",
    column_mapping={"units_sold": "demand"},
    required_columns=["region", "demand"],
    dtypes={"demand": "float64"},
)

print(loaded.columns)  # final column names
print(loaded.rows)  # rows after missing-value handling
print(loaded.data.head())  # pandas DataFrame
print(loaded.column_hash("demand"))
print(loaded.data_hash, loaded.file_hash)
```

`LoadedData` exposes:

| Attribute | Contents |
| --- | --- |
| `data` / `frame` / `loaded[column]` | Validated pandas DataFrame, Series access. |
| `columns`, `original_columns`, `column_mapping` | Final/input names and source→target rename mapping. |
| `format`, `sheet_name`, `source_path` | File format and sheet/path metadata. |
| `rows`, `original_rows`, `missing_counts`, `dropped_rows`, `filled_counts`, `missing_policy`, `warnings` | Missing-value handling summary. |
| `file_hash` | SHA-256 of raw file bytes. |
| `data_hash` / `hash` | SHA-256 of canonical columns/rows. |
| `column_hashes`, `column_hash(name)` | Manifest-compatible SHA-256 per column. |
| `column_values(name)` | JSON-friendly Python list for model inputs/analysis. |
| `to_manifest_entry(base_directory=...)` / `to_manifest_files(...)` | JSON-safe manifest `input_data.files` entry. |

### CSV and XLSX options

- `sheet_name`: worksheet name or zero-based index for XLSX (default `0`). Invalid sheet names list available sheets in the error message.
- `delimiter`, `encoding`: CSV separator/encoding; `.tsv` defaults to tab.
- `header`: `None` auto-detects a single headerless numeric column; `True` uses the first row as headers; `False` reads all rows as data; an integer selects a zero-based header row.
- `column_mapping` (or `columns`): mapping of source→target column names, or a sequence of target names matching source columns. Unknown source columns, duplicate targets, blank names and collisions with unmapped columns raise `InvalidParameterError`.
- `required_columns`, `min_rows`: validate that expected mapped columns exist and enough rows remain.
- `dtypes`: pandas dtype conversions applied after missing handling (invalid conversions report the column, target dtype and error).

### Missing-value handling

`missing` policy options:

- `"raise"` (default): reports total missing values, per-column counts and affected row indices in an actionable `InvalidParameterError`.
- `"drop"`: drops rows containing any missing value, records `dropped_rows`/warning; fails if all rows would be removed.
- `"fill"`: fills missing values from `fill_value` (scalar or mapping keyed by final column name). Without an explicit fill value, numeric columns use their mean and non-numeric columns use an empty string. Filled counts and warnings are recorded on `LoadedData`.

Empty files, missing data rows, unsupported extensions/formats, unreadable files and invalid mappings produce clear `FileNotFoundError` or `InvalidParameterError` diagnostics.

## Recording input data in run manifests

Pass `LoadedData` (or a sequence/mapping) to `Model.run(input_data=...)` to record external input provenance in the run manifest:

```
model = Model(seed=42, nsim=2_000)
model.add_input("demand", loaded.column_values("demand"))
# ... add distributions and outputs ...

result = model.run(input_data=loaded)
manifest = result.run_manifest()
recorded = manifest["input_data"]["files"]["history/sales.csv"]
assert recorded["data_hash"] == loaded.data_hash
assert recorded["file_hash"] == loaded.file_hash
assert recorded["column_hashes"] == loaded.column_hashes
assert manifest["input_data"]["hashes"]["demand"] == loaded.column_hash("demand")
```

- Model input-node hashes remain in `input_data.hashes` (including mapped columns whose values are used as model input values, because `column_hash` uses the same canonical payload hash as the manifest).
- External file entries are stored under `input_data.files`, keyed by a relative/sanitized path, with `format`, `sheet_name` (XLSX), `hash` / `data_hash`, `file_hash`, `rows`, `columns`, `original_columns`, `column_mapping`, `column_hashes`, missing-value summary and warnings.
- Mapping forms record explicit hashes/files; sequence forms merge multiple `LoadedData` objects or provenance mappings.

## Exporting results

Result export helpers write only to explicit caller-supplied paths or output directories, never to the current working directory implicitly.

```
from skrisk import export_results

artifacts = result.export_results(
    "results/run-2026",
    formats=("csv", "parquet"),  # or "csv", "parquet", "both"
    include_samples=True,
    include_summary=True,
    include_risk_metrics=True,
    confidence_levels=(0.90, 0.95),
    include_metadata=True,
    include_manifest=True,
)
print(artifacts.files)  # {"samples.csv": Path(...), ...}
```

Exported files:

| File | Contents |
| --- | --- |
| `samples.csv` / `samples.parquet` | One row per observation, one column per node (default all result nodes; `nodes=...` selects columns). Numeric/boolean dtypes are preserved in Parquet and pandas dtypes; ragged/object values are serialized as canonical JSON strings for interoperability. |
| `summary.csv` / `summary.parquet` | `SimulationResult.summary()` table with node names, confidence intervals, uncertainty and convergence diagnostics and summary kwargs. |
| `risk_metrics.csv` / `risk_metrics.parquet` | Optional VaR/CVaR (`var_*`, `cvar_*`) columns for each requested confidence level plus labels, units and node metadata when `include_risk_metrics=True`. |
| `metadata.json` | Deterministic JSON with result metadata, per-node metadata, seed/nsim, sampler/config, run config, correlation diagnostics, provenance, checksums, model hash and outputs. |
| `manifest.json` | Optional run manifest when `include_manifest=True` (verifiable with `skrisk replay`). |

Convenience helpers and `SimulationResult` methods:

```
samples = result.to_dataframe(nodes=["profit"])  # samples DataFrame
summary = result.summary().to_dataframe()
risk = result.risk_metrics(nodes=["profit"]).to_dataframe()

result.export_samples("results/samples.csv")
result.export_summary("results/summary.parquet")
result.export_risk_metrics("results/risk.csv", confidence_levels=(0.95,))
result.export_csv("results/csv-bundle")
result.export_parquet("results/parquet-bundle")
```

Lower-level module helpers are also available:

- `samples_dataframe(result, nodes=None)`, `summary_dataframe(result, nodes=None, **summary_kwargs)`, `risk_metrics_dataframe(result, nodes=None, ...)`;
- `write_samples`, `write_summary`, `write_risk_metrics` (aliases `export_samples`, `export_summary`, `export_risk_metrics`) write an explicit `.csv`/`.parquet` file (or a directory with a default filename);
- `export_results`/`export_csv`/`export_parquet` write a deterministic bundle and return `ExportArtifacts(output_dir, formats, files)`;
- `metadata_payload(result)` returns the deterministic metadata dictionary; pass `include_timestamps=True` (or export a manifest) when audit timestamps are required.

`overwrite=False` refuses to overwrite existing artifacts before writing; an output path that is an existing file, unsupported formats and missing optional `pyarrow` produce clear errors with suggested extras.

CSV files use deterministic column order, `\n` line endings and no implicit index column. Parquet preserves numeric/boolean sample and summary dtypes and metadata columns where practical. `metadata.json` omits run provenance timestamps by default so identical results produce byte-identical metadata exports; `include_manifest=True` writes the full run manifest with timestamps.

## Related CLI support

The `skrisk fit` command now uses the same `load_data` CSV/XLSX loader (with `--column`, `--header/--no-header`, `--delimiter`, `--candidates`, `--output` and `--json`), so historical Excel workbooks can be fitted from the command line after installing `--extra excel`. See the [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>) for analytics workflows and the [reproducibility guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>) for manifest/replay details.
