"""CSV/XLSX data loading, validation, missing-value handling and hashing.

The data layer is intentionally separate from the simulation engine: it reads
tabular input files with pandas, validates column mappings and values, handles
missing data explicitly, and computes deterministic file/data/column hashes
that can be recorded in run manifests. XLSX support uses the optional
``openpyxl`` dependency.
"""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import numbers
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .exceptions import InvalidParameterError
from .reproducibility import _hash_payload, _sanitize_path, _strict_json_value

__all__ = [
    "DataLoadResult",
    "LoadedData",
    "hash_data",
    "hash_dataframe",
    "load_csv",
    "load_data",
    "load_excel",
    "merge_manifest_input_data",
]

_CSV_SUFFIXES = {".csv", ".tsv", ".txt"}
_EXCEL_SUFFIXES = {".xlsx", ".xlsm"}
_MISSING_POLICIES = {
    "raise": "raise",
    "error": "raise",
    "drop": "drop",
    "drop_rows": "drop",
    "fill": "fill",
    "impute": "fill",
}


@dataclass(frozen=True)
class LoadedData:
    """Validated tabular data with provenance hashes.

    Attributes
    ----------
    data : pandas.DataFrame
        Cleaned and mapped data.
    source_path : pathlib.Path
        Source file path.
    format : {"csv", "xlsx"}
        Detected or explicitly supplied file format.
    sheet_name : str, int or None
        Excel sheet name/index for XLSX files; ``None`` for CSV.
    columns : tuple of str
        Final column names after mapping.
    original_columns : tuple of str
        Original source column names before mapping.
    column_mapping : dict
        Mapping of original column names to final column names.
    column_hashes : dict of str to str
        SHA-256 hashes of each final column's canonical values.
    data_hash : str
        SHA-256 hash of the canonical table payload (columns and rows).
    file_hash : str
        SHA-256 hash of the raw source file bytes.
    rows : int
        Number of rows after missing-value handling.
    original_rows : int
        Number of rows read before missing-value handling.
    missing_counts : dict of str to int
        Missing counts per final column before handling.
    dropped_rows : int
        Number of rows removed by ``missing="drop"``.
    filled_counts : dict of str to int
        Number of values filled per column by ``missing="fill"``.
    missing_policy : str
        Normalized missing-value policy used.
    warnings : tuple of str
        Deterministic data-handling warnings.
    """

    data: pd.DataFrame
    source_path: Path
    format: str
    sheet_name: str | int | None
    columns: tuple[str, ...]
    original_columns: tuple[str, ...]
    column_mapping: dict[str, str]
    column_hashes: dict[str, str]
    data_hash: str
    file_hash: str
    rows: int
    original_rows: int
    missing_counts: dict[str, int]
    dropped_rows: int
    filled_counts: dict[str, int]
    missing_policy: str
    warnings: tuple[str, ...] = ()

    @property
    def hash(self) -> str:
        """Alias for :attr:`data_hash`."""
        return self.data_hash

    @property
    def frame(self) -> pd.DataFrame:
        """Return the loaded DataFrame (the same object as ``data``)."""
        return self.data

    def __len__(self) -> int:
        return self.rows

    def __getitem__(self, column: str) -> pd.Series:
        if column not in self.data.columns:
            raise KeyError(
                f"Unknown column {column!r}; available columns: "
                + ", ".join(self.columns)
            )
        return self.data[column]

    def column_values(self, column: str) -> list[Any]:
        """Return a column as a JSON-friendly Python list."""
        if column not in self.data.columns:
            raise InvalidParameterError(
                f"Unknown data column {column!r}; available columns: "
                + ", ".join(self.columns)
            )
        return [_strict_json_value(value) for value in self.data[column].tolist()]

    def column_hash(self, column: str) -> str:
        """Return the deterministic manifest-compatible hash for a column.

        The hash uses the same canonical payload algorithm as run-manifest
        model input hashes, so passing ``column_values(column)`` as a model
        input value produces the same manifest input hash.
        """
        if column not in self.data.columns:
            raise InvalidParameterError(
                f"Unknown data column {column!r}; available columns: "
                + ", ".join(self.columns)
            )
        return _hash_payload(self.column_values(column))

    def to_manifest_entry(
        self,
        *,
        base_directory: str | Path | None = None,
    ) -> dict[str, Any]:
        """Return a JSON-friendly manifest entry for this data source."""
        portable_path = _sanitize_path(self.source_path, base_directory)
        entry: dict[str, Any] = {
            "path": portable_path or self.source_path.name,
            "format": self.format,
            "algorithm": "sha256",
            "hash": self.data_hash,
            "data_hash": self.data_hash,
            "file_hash": self.file_hash,
            "rows": self.rows,
            "original_rows": self.original_rows,
            "columns": list(self.columns),
            "original_columns": list(self.original_columns),
            "column_mapping": dict(self.column_mapping),
            "column_hashes": dict(self.column_hashes),
            "missing_counts": dict(self.missing_counts),
            "missing": {
                "policy": self.missing_policy,
                "counts": dict(self.missing_counts),
                "dropped_rows": self.dropped_rows,
                "filled": dict(self.filled_counts),
            },
            "warnings": list(self.warnings),
        }
        if self.sheet_name is not None:
            entry["sheet_name"] = self.sheet_name
        return _strict_json_value(entry)

    manifest_entry = to_manifest_entry
    to_manifest = to_manifest_entry

    def to_manifest_files(
        self,
        *,
        base_directory: str | Path | None = None,
    ) -> dict[str, dict[str, Any]]:
        """Return ``{path: entry}`` mapping suitable for manifest ``files``."""
        entry = self.to_manifest_entry(base_directory=base_directory)
        return {str(entry["path"]): entry}


DataLoadResult = LoadedData


def _plain_cell(value: Any) -> Any:
    if isinstance(value, np.generic):
        value = value.item()
    return _strict_json_value(value)


def hash_dataframe(data: pd.DataFrame | Mapping[str, Any] | Sequence[Any]) -> str:
    """Return a deterministic SHA-256 hash of a DataFrame or column mapping.

    Parameters
    ----------
    data : pandas.DataFrame, mapping or sequence
        Table to hash. Mappings are converted to DataFrames; plain sequences
        become a one-column ``value`` table.

    Returns
    -------
    str
        SHA-256 hex digest of canonical columns and rows.
    """
    if isinstance(data, pd.DataFrame):
        frame = data.copy()
    elif isinstance(data, Mapping):
        try:
            frame = pd.DataFrame({str(key): value for key, value in data.items()})
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"hash_dataframe cannot build a table from mapping: {exc}"
            ) from exc
    elif isinstance(data, Sequence) and not isinstance(data, (str, bytes, bytearray)):
        frame = pd.DataFrame({"value": list(data)})
    else:
        raise InvalidParameterError(
            "hash_dataframe expects a pandas DataFrame, column mapping or sequence."
        )
    columns = [str(column) for column in frame.columns]
    rows = [
        [_plain_cell(value) for value in row]
        for row in frame.itertuples(index=False, name=None)
    ]
    return _hash_payload({"columns": columns, "rows": rows})


hash_data = hash_dataframe


def _require_openpyxl() -> None:
    if importlib.util.find_spec("openpyxl") is None:
        raise ImportError(
            "Reading XLSX files requires the optional 'openpyxl' dependency. "
            'Install it with: uv add "scikit-risk[excel]" '
            '(or pip install "scikit-risk[excel]").'
        )


def _resolve_format(
    source: Path,
    format: str | None,
) -> str:
    if format is None:
        suffix = source.suffix.lower()
        if suffix in _CSV_SUFFIXES:
            return "csv"
        if suffix in _EXCEL_SUFFIXES:
            return "xlsx"
        raise InvalidParameterError(
            f"Unsupported data file extension {suffix!r} for {source}; "
            "supported formats: CSV (.csv/.tsv/.txt) and XLSX (.xlsx/.xlsm)."
        )
    normalized = format.strip().lower()
    if normalized in {"csv", "tsv"}:
        return "csv"
    if normalized in {"xlsx", "excel"}:
        return "xlsx"
    raise InvalidParameterError(
        f"Unsupported data format {format!r}; supported formats: csv, xlsx."
    )


def _read_raw_table(
    source: Path,
    *,
    format_name: str,
    sheet_name: str | int,
    delimiter: str | None,
    encoding: str,
    header: bool | int | None,
) -> pd.DataFrame:
    auto_header = header is None
    if header is None or header is True:
        header_row: int | None = 0
    elif header is False:
        header_row = None
    elif isinstance(header, numbers.Integral):
        if int(header) < 0:
            raise InvalidParameterError(
                "header row index must be a non-negative integer."
            )
        header_row = int(header)
    else:
        raise InvalidParameterError("header must be a boolean, integer or None.")
    if format_name == "csv":
        separator = delimiter
        if separator is None:
            separator = "\t" if source.suffix.lower() == ".tsv" else ","
        try:
            frame = pd.read_csv(
                source,
                sep=separator,
                encoding=encoding,
                header=header_row,
            )
        except pd.errors.EmptyDataError as exc:
            raise InvalidParameterError(f"CSV file is empty: {source}") from exc
        except pd.errors.ParserError as exc:
            raise InvalidParameterError(
                f"Cannot parse CSV file {source}: {exc}"
            ) from exc
        except UnicodeDecodeError as exc:
            raise InvalidParameterError(
                f"Cannot decode CSV file {source} using encoding {encoding!r}: {exc}"
            ) from exc
        except Exception as exc:
            raise InvalidParameterError(
                f"Cannot read CSV file {source}: {exc}"
            ) from exc
        if auto_header and frame.shape[1] == 1:
            first_label = str(frame.columns[0])
            try:
                float(first_label)
            except ValueError:
                pass
            else:
                try:
                    frame = pd.read_csv(
                        source,
                        sep=separator,
                        encoding=encoding,
                        header=None,
                    )
                except Exception as exc:
                    raise InvalidParameterError(
                        f"Cannot read CSV file {source}: {exc}"
                    ) from exc
        return frame
    _require_openpyxl()
    try:
        frame = pd.read_excel(
            source,
            sheet_name=sheet_name,
            header=header_row,
            engine="openpyxl",
        )
    except ImportError as exc:
        raise ImportError(
            "Reading XLSX files requires the optional 'openpyxl' dependency. "
            'Install it with: uv add "scikit-risk[excel]" '
            '(or pip install "scikit-risk[excel]").'
        ) from exc
    except ValueError as exc:
        available = ""
        try:
            with pd.ExcelFile(source, engine="openpyxl") as workbook:
                available = (
                    " Available sheets: " + ", ".join(workbook.sheet_names) + "."
                )
        except Exception:
            pass
        raise InvalidParameterError(
            f"Cannot read Excel sheet {sheet_name!r} from {source}: {exc}.{available}"
        ) from exc
    except Exception as exc:
        raise InvalidParameterError(f"Cannot read Excel file {source}: {exc}") from exc
    if auto_header and frame.shape[1] == 1:
        first_label = str(frame.columns[0])
        try:
            float(first_label)
        except ValueError:
            pass
        else:
            try:
                frame = pd.read_excel(
                    source,
                    sheet_name=sheet_name,
                    header=None,
                    engine="openpyxl",
                )
            except Exception as exc:
                raise InvalidParameterError(
                    f"Cannot read Excel file {source}: {exc}"
                ) from exc
    return frame


def _apply_column_mapping(
    frame: pd.DataFrame,
    *,
    columns: Mapping[str, str] | Sequence[str] | str | None,
    column_mapping: Mapping[str, str] | None,
) -> tuple[pd.DataFrame, tuple[str, ...], tuple[str, ...], dict[str, str]]:
    original_columns = tuple(str(column) for column in frame.columns)
    if len(set(original_columns)) != len(original_columns):
        duplicates = sorted(
            {name for name in original_columns if original_columns.count(name) > 1}
        )
        raise InvalidParameterError(
            "Data contains duplicate column names: " + ", ".join(duplicates)
        )
    if any(not name.strip() for name in original_columns):
        raise InvalidParameterError("Data column names must be non-empty strings.")
    frame = frame.copy()
    frame.columns = list(original_columns)
    if columns is not None and column_mapping is not None:
        raise InvalidParameterError(
            "Specify either columns or column_mapping, not both."
        )
    raw_mapping: Any = column_mapping if column_mapping is not None else columns
    mapping: dict[str, str] = {}
    if raw_mapping is None:
        mapping = {}
    elif isinstance(raw_mapping, Mapping):
        for source_name, target_name in raw_mapping.items():
            if not isinstance(source_name, str) or not isinstance(target_name, str):
                raise InvalidParameterError(
                    "Column mapping keys and values must be strings."
                )
            mapping[source_name] = target_name
    elif isinstance(raw_mapping, Sequence) and not isinstance(
        raw_mapping, (str, bytes, bytearray)
    ):
        new_names = [str(item) for item in raw_mapping]
        if len(new_names) != len(original_columns):
            raise InvalidParameterError(
                f"columns sequence length {len(new_names)} does not match data "
                f"columns ({len(original_columns)}): {', '.join(original_columns)}."
            )
        mapping = dict(zip(original_columns, new_names, strict=True))
    else:
        raise InvalidParameterError(
            "columns must be a mapping of source->target names or a sequence of "
            "target names matching the data columns."
        )
    unknown = [name for name in mapping if name not in original_columns]
    if unknown:
        raise InvalidParameterError(
            "Column mapping references unknown column(s): "
            + ", ".join(unknown)
            + "; available columns: "
            + ", ".join(original_columns)
        )
    targets = list(mapping.values())
    if any(not target.strip() for target in targets):
        raise InvalidParameterError("Mapped column names must be non-empty strings.")
    if len(set(targets)) != len(targets):
        duplicates = sorted({name for name in targets if targets.count(name) > 1})
        raise InvalidParameterError(
            "Column mapping produces duplicate target column name(s): "
            + ", ".join(duplicates)
        )
    unmapped = {name for name in original_columns if name not in mapping}
    collisions = sorted(set(targets) & unmapped)
    if collisions:
        raise InvalidParameterError(
            "Column mapping target(s) collide with existing unmapped column(s): "
            + ", ".join(collisions)
        )
    renamed = frame.rename(columns=mapping)
    final_columns = tuple(str(column) for column in renamed.columns)
    return renamed, original_columns, final_columns, mapping


def _handle_missing(
    frame: pd.DataFrame,
    *,
    missing: str,
    fill_value: Any,
) -> tuple[pd.DataFrame, dict[str, int], int, dict[str, int], str, list[str]]:
    policy = _MISSING_POLICIES.get(str(missing).strip().lower())
    if policy is None:
        raise InvalidParameterError(
            f"Unknown missing-value policy {missing!r}; choose from raise, drop or fill."
        )
    missing_mask = frame.isna()
    missing_counts = {
        str(column): int(missing_mask[column].sum()) for column in frame.columns
    }
    total_missing = sum(missing_counts.values())
    warnings: list[str] = []
    dropped_rows = 0
    filled_counts: dict[str, int] = {}
    if total_missing == 0:
        return frame.reset_index(drop=True), missing_counts, 0, {}, policy, warnings
    if policy == "raise":
        details: list[str] = []
        for column, count in missing_counts.items():
            if count <= 0:
                continue
            bad_rows = frame.index[frame[column].isna()].tolist()
            shown = ", ".join(str(index) for index in bad_rows[:5])
            if len(bad_rows) > 5:
                shown += ", ..."
            details.append(f"{column}: {count} missing (rows {shown})")
        raise InvalidParameterError(
            f"Data contains {total_missing} missing value(s): "
            + "; ".join(details)
            + ". Use missing='drop' or missing='fill' (with optional fill_value)."
        )
    if policy == "drop":
        before = len(frame)
        cleaned = frame.dropna(axis=0, how="any").reset_index(drop=True)
        dropped_rows = before - len(cleaned)
        if cleaned.empty:
            raise InvalidParameterError(
                "All rows were removed while handling missing values; "
                "use missing='fill' or provide complete data."
            )
        warnings.append(f"Dropped {dropped_rows} row(s) containing missing values.")
        return cleaned, missing_counts, dropped_rows, filled_counts, policy, warnings
    # fill policy
    if isinstance(fill_value, Mapping):
        unknown = [str(key) for key in fill_value if str(key) not in frame.columns]
        if unknown:
            raise InvalidParameterError(
                "fill_value mapping references unknown column(s): "
                + ", ".join(unknown)
                + "; available columns: "
                + ", ".join(str(column) for column in frame.columns)
            )
        fill_map = {str(key): value for key, value in fill_value.items()}
        default_fill: Any = None
        use_default = False
    elif fill_value is None:
        fill_map = {}
        default_fill = None
        use_default = True
    else:
        fill_map = {}
        default_fill = fill_value
        use_default = True
    cleaned = frame.copy()
    for column in cleaned.columns:
        column_name = str(column)
        count = missing_counts[column_name]
        if count <= 0:
            continue
        if column_name in fill_map:
            value = fill_map[column_name]
        elif use_default:
            if default_fill is not None:
                value = default_fill
            elif pd.api.types.is_numeric_dtype(cleaned[column]):
                mean = cleaned[column].mean()
                if pd.isna(mean):
                    raise InvalidParameterError(
                        f"Cannot fill column {column_name!r}: it has no non-missing "
                        "numeric values; provide an explicit fill_value."
                    )
                value = float(mean)
            else:
                value = ""
        else:
            if pd.api.types.is_numeric_dtype(cleaned[column]):
                mean = cleaned[column].mean()
                if pd.isna(mean):
                    raise InvalidParameterError(
                        f"Cannot fill column {column_name!r}: it has no non-missing "
                        "numeric values; provide an explicit fill_value."
                    )
                value = float(mean)
            else:
                value = ""
        try:
            cleaned[column] = cleaned[column].fillna(value)
        except (TypeError, ValueError) as exc:
            raise InvalidParameterError(
                f"Cannot fill column {column_name!r} with {value!r}: {exc}"
            ) from exc
        filled_counts[column_name] = count
    remaining = int(cleaned.isna().sum().sum())
    if remaining:
        raise InvalidParameterError(
            f"{remaining} missing value(s) remain after applying fill_value."
        )
    if filled_counts:
        total_filled = sum(filled_counts.values())
        columns_text = ", ".join(
            f"{name}: {count}" for name, count in filled_counts.items()
        )
        warnings.append(f"Filled {total_filled} missing value(s) ({columns_text}).")
    return (
        cleaned.reset_index(drop=True),
        missing_counts,
        dropped_rows,
        filled_counts,
        policy,
        warnings,
    )


def load_data(
    source: str | Path,
    *,
    format: str | None = None,
    columns: Mapping[str, str] | Sequence[str] | None = None,
    column_mapping: Mapping[str, str] | None = None,
    sheet_name: str | int = 0,
    delimiter: str | None = None,
    encoding: str = "utf-8",
    header: bool | int | None = None,
    missing: str = "raise",
    fill_value: Any = None,
    dtypes: Mapping[str, Any] | None = None,
    required_columns: Sequence[str] | str | None = None,
    min_rows: int = 0,
) -> LoadedData:
    """Load, validate and hash a CSV or XLSX data file.

    Parameters
    ----------
    source : path-like
        Input file path. Format is inferred from ``.csv``/``.tsv``/``.txt`` or
        ``.xlsx``/``.xlsm`` unless ``format`` is given.
    format : {"csv", "xlsx"}, optional
        Explicit format override.
    columns : mapping or sequence, optional
        Column mapping (source->target names) or sequence of target names
        matching source columns.
    column_mapping : mapping of str to str, optional
        Alias for mapping-valued ``columns`` (source->target names).
    sheet_name : str or int, default 0
        Worksheet name or index for XLSX files.
    delimiter : str, optional
        CSV delimiter; defaults to tab for ``.tsv`` and comma otherwise.
    encoding : str, default "utf-8"
        CSV text encoding.
    header : bool or int, optional
        Whether a header row exists. ``None`` auto-detects a single numeric
        headerless column; ``True`` uses the first row as header; ``False``
        reads all rows as data; integers select a zero-based header row.
    missing : {"raise", "drop", "fill"}, default "raise"
        Missing-value policy. ``raise`` reports columns and row indices;
        ``drop`` removes incomplete rows with a warning; ``fill`` fills
        missing values from ``fill_value`` (or numeric column means / empty
        string by default).
    fill_value : scalar or mapping, optional
        Fill value(s) for ``missing="fill"``; a mapping is keyed by final
        column name.
    dtypes : mapping of str to dtype, optional
        Optional pandas dtype conversions applied after missing handling.
    required_columns : str or sequence of str, optional
        Columns that must exist after mapping.
    min_rows : int, default 0
        Minimum required row count after missing handling.

    Returns
    -------
    LoadedData
        Validated DataFrame with column mapping, hashes and manifest metadata.

    Raises
    ------
    FileNotFoundError
        If ``source`` does not exist.
    ImportError
        If an XLSX file is read without the optional ``openpyxl`` extra.
    InvalidParameterError
        If the file cannot be read or validation fails.
    """
    path = Path(source).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"Data file not found: {path}")
    format_name = _resolve_format(path, format)
    if format_name == "csv" and not isinstance(encoding, str):
        raise InvalidParameterError("encoding must be a string.")
    frame = _read_raw_table(
        path,
        format_name=format_name,
        sheet_name=sheet_name,
        delimiter=delimiter,
        encoding=encoding,
        header=header,
    )
    if not isinstance(frame, pd.DataFrame):
        raise InvalidParameterError("Loaded data is not a tabular DataFrame.")
    if len(frame.columns) == 0:
        raise InvalidParameterError(f"Data file contains no columns: {path}")
    if len(frame) == 0:
        raise InvalidParameterError(f"Data file contains no data rows: {path}")
    frame, original_columns, final_columns, mapping = _apply_column_mapping(
        frame,
        columns=columns,
        column_mapping=column_mapping,
    )
    original_rows = len(frame)
    (
        frame,
        missing_counts,
        dropped_rows,
        filled_counts,
        missing_policy,
        warnings,
    ) = _handle_missing(frame, missing=missing, fill_value=fill_value)
    if dtypes is not None:
        if not isinstance(dtypes, Mapping):
            raise InvalidParameterError("dtypes must be a mapping of column to dtype.")
        unknown_dtypes = [
            str(column) for column in dtypes if str(column) not in final_columns
        ]
        if unknown_dtypes:
            raise InvalidParameterError(
                "dtypes references unknown column(s): "
                + ", ".join(unknown_dtypes)
                + "; available columns: "
                + ", ".join(final_columns)
            )
        for column, dtype in dtypes.items():
            try:
                frame[str(column)] = frame[str(column)].astype(dtype)
            except (TypeError, ValueError) as exc:
                raise InvalidParameterError(
                    f"Cannot convert column {str(column)!r} to dtype {dtype!r}: {exc}"
                ) from exc
    required: list[str] = []
    if required_columns is not None:
        if isinstance(required_columns, str):
            required = [required_columns]
        elif isinstance(required_columns, Sequence) and not isinstance(
            required_columns, (bytes, bytearray)
        ):
            required = [str(item) for item in required_columns]
        else:
            raise InvalidParameterError(
                "required_columns must be a column name or sequence of names."
            )
        missing_required = [name for name in required if name not in frame.columns]
        if missing_required:
            raise InvalidParameterError(
                "Data is missing required column(s): "
                + ", ".join(missing_required)
                + "; available columns: "
                + ", ".join(final_columns)
            )
    if isinstance(min_rows, bool) or not isinstance(min_rows, numbers.Integral):
        raise InvalidParameterError("min_rows must be a non-negative integer.")
    if int(min_rows) < 0:
        raise InvalidParameterError("min_rows must be a non-negative integer.")
    if len(frame) < int(min_rows):
        raise InvalidParameterError(
            f"Data has {len(frame)} row(s); at least {int(min_rows)} required."
        )
    final_columns = tuple(str(column) for column in frame.columns)
    column_hashes = {
        column: _hash_payload(
            [_strict_json_value(value) for value in frame[column].tolist()]
        )
        for column in final_columns
    }
    data_hash = hash_dataframe(frame)
    file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    return LoadedData(
        data=frame,
        source_path=path,
        format=format_name,
        sheet_name=sheet_name if format_name == "xlsx" else None,
        columns=final_columns,
        original_columns=original_columns,
        column_mapping=mapping,
        column_hashes=column_hashes,
        data_hash=data_hash,
        file_hash=file_hash,
        rows=len(frame),
        original_rows=original_rows,
        missing_counts=missing_counts,
        dropped_rows=dropped_rows,
        filled_counts=filled_counts,
        missing_policy=missing_policy,
        warnings=tuple(warnings),
    )


def load_csv(
    source: str | Path,
    *,
    delimiter: str = ",",
    encoding: str = "utf-8",
    header: bool | int | None = None,
    **kwargs: Any,
) -> LoadedData:
    """Load a CSV file with the same validation as :func:`load_data`."""
    return load_data(
        source,
        format="csv",
        delimiter=delimiter,
        encoding=encoding,
        header=header,
        **kwargs,
    )


def load_excel(
    source: str | Path,
    *,
    sheet_name: str | int = 0,
    header: bool | int | None = None,
    **kwargs: Any,
) -> LoadedData:
    """Load an XLSX worksheet with the same validation as :func:`load_data`."""
    return load_data(
        source,
        format="xlsx",
        sheet_name=sheet_name,
        header=header,
        **kwargs,
    )


def _normalize_extra_files(
    extra: Any,
    *,
    base_directory: str | Path | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    files: dict[str, Any] = {}
    hashes: dict[str, Any] = {}
    if extra is None:
        return files, hashes
    if isinstance(extra, LoadedData):
        entry = extra.to_manifest_entry(base_directory=base_directory)
        files[str(entry["path"])] = entry
        return files, hashes
    if isinstance(extra, Sequence) and not isinstance(
        extra, (str, bytes, bytearray, Mapping)
    ):
        for item in extra:
            item_files, item_hashes = _normalize_extra_files(
                item, base_directory=base_directory
            )
            files.update(item_files)
            hashes.update(item_hashes)
        return files, hashes
    if isinstance(extra, Mapping):
        has_files_section = isinstance(extra.get("files"), Mapping)
        has_hashes_section = isinstance(extra.get("hashes"), Mapping)
        if has_files_section:
            for key, value in extra["files"].items():
                files[str(key)] = (
                    copy.deepcopy(dict(value))
                    if isinstance(value, Mapping)
                    else {"algorithm": "sha256", "hash": _strict_json_value(value)}
                )
        if has_hashes_section:
            hashes.update(copy.deepcopy(dict(extra["hashes"])))
        if has_files_section or has_hashes_section:
            return files, hashes
        if "data_hash" in extra or ("columns" in extra and "hash" in extra):
            entry = copy.deepcopy(dict(extra))
            key = entry.get("path") or entry.get("source") or "input_data"
            files[str(key)] = entry
            return files, hashes
        for key, value in extra.items():
            if isinstance(value, LoadedData):
                entry = value.to_manifest_entry(base_directory=base_directory)
                files[str(key)] = entry
            elif isinstance(value, Mapping):
                files[str(key)] = copy.deepcopy(dict(value))
            else:
                files[str(key)] = {
                    "algorithm": "sha256",
                    "hash": _strict_json_value(value),
                }
        return files, hashes
    raise InvalidParameterError(
        "input_data must be a LoadedData, a sequence of LoadedData, or a mapping."
    )


def merge_manifest_input_data(
    base_input_data: Mapping[str, Any] | None,
    extra: Any,
    *,
    base_directory: str | Path | None = None,
) -> dict[str, Any]:
    """Merge loaded external data provenance into manifest ``input_data``.

    Model input node hashes are preserved; external data entries are recorded
    under ``input_data.files`` (keyed by relative/sanitized path or mapping
    key), and explicit mapping ``hashes`` are merged into ``input_data.hashes``.
    """
    merged = copy.deepcopy(dict(base_input_data or {}))
    merged.setdefault("algorithm", "sha256")
    existing_files = merged.get("files")
    files = (
        copy.deepcopy(dict(existing_files))
        if isinstance(existing_files, Mapping)
        else {}
    )
    existing_hashes = merged.get("hashes")
    hashes = (
        copy.deepcopy(dict(existing_hashes))
        if isinstance(existing_hashes, Mapping)
        else {}
    )
    extra_files, extra_hashes = _normalize_extra_files(
        extra, base_directory=base_directory
    )
    files.update(extra_files)
    hashes.update(extra_hashes)
    merged["hashes"] = _strict_json_value(hashes)
    merged["files"] = _strict_json_value(files)
    return merged
