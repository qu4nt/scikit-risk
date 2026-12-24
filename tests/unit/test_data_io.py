import hashlib
import json
from pathlib import Path

import numpy as np
import pytest
from skrisk import (
    DataLoadResult,
    InvalidParameterError,
    LoadedData,
    Model,
    Normal,
    hash_data,
    hash_dataframe,
    load_csv,
    load_data,
    load_excel,
)

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "data"
CLEAN_CSV = FIXTURES / "sales_clean.csv"
MISSING_CSV = FIXTURES / "sales_missing.csv"
WORKBOOK = FIXTURES / "sales_multi_sheet.xlsx"


def test_load_csv_fixture_mapping_dtypes_hashes_and_manifest_roundtrip(tmp_path):
    loaded = load_data(
        CLEAN_CSV,
        column_mapping={"demand": "units"},
        required_columns=["region", "units", "price"],
        dtypes={"price": "float64"},
    )
    assert isinstance(loaded, LoadedData)
    assert DataLoadResult is LoadedData
    assert loaded.format == "csv"
    assert loaded.rows == loaded.original_rows == 4
    assert loaded.original_columns == (
        "region",
        "demand",
        "price",
        "promo_flag",
        "order_date",
    )
    assert loaded.columns == (
        "region",
        "units",
        "price",
        "promo_flag",
        "order_date",
    )
    assert loaded.column_mapping == {"demand": "units"}
    assert loaded.data["units"].dtype == np.dtype("float64")
    assert loaded.data["promo_flag"].dtype == np.dtype("bool")
    assert loaded["units"].tolist() == [120.5, 95.0, 105.25, 110.0]
    assert loaded.column_values("units") == [120.5, 95.0, 105.25, 110.0]
    assert loaded.missing_policy == "raise"
    assert loaded.missing_counts == {
        "region": 0,
        "units": 0,
        "price": 0,
        "promo_flag": 0,
        "order_date": 0,
    }
    assert loaded.warnings == ()
    assert set(loaded.column_hashes) == set(loaded.columns)
    assert loaded.column_hashes["units"] == loaded.column_hash("units")
    assert loaded.hash == loaded.data_hash
    assert loaded.data_hash == hash_dataframe(loaded.data)
    assert hash_data(loaded.data) == loaded.data_hash
    assert loaded.file_hash == hashlib.sha256(CLEAN_CSV.read_bytes()).hexdigest()
    assert len(loaded.data_hash) == 64

    entry = loaded.to_manifest_entry(base_directory=Path.cwd())
    assert entry["path"] == CLEAN_CSV.relative_to(Path.cwd()).as_posix()
    assert entry["format"] == "csv"
    assert entry["hash"] == entry["data_hash"] == loaded.data_hash
    assert entry["file_hash"] == loaded.file_hash
    assert entry["rows"] == 4
    assert entry["columns"] == list(loaded.columns)
    assert entry["original_columns"] == list(loaded.original_columns)
    assert entry["column_mapping"] == {"demand": "units"}
    assert entry["column_hashes"] == loaded.column_hashes
    assert entry["missing"]["policy"] == "raise"
    assert entry["missing"]["counts"] == loaded.missing_counts
    json.dumps(entry, allow_nan=False)
    assert loaded.to_manifest_files(base_directory=Path.cwd()) == {entry["path"]: entry}

    # Passing loaded column values as a model input records the same hash in
    # the run manifest, and input_data=LoadedData records file/data hashes.
    model = Model(seed=4, nsim=3, metadata={"name": "io-demo"})
    model.add_input("history", loaded.column_values("units"))
    model.add_distribution("x", Normal(mu=0.0, sigma=1.0))
    model.add_output_formula("y", "x * 2")
    result = model.run(input_data=loaded)
    manifest = result.run_manifest()
    assert manifest["input_data"]["hashes"]["history"] == loaded.column_hash("units")
    assert manifest["input_data"]["hashes"]["x"]
    files = manifest["input_data"]["files"]
    assert len(files) == 1
    recorded = next(iter(files.values()))
    assert recorded["hash"] == loaded.data_hash
    assert recorded["data_hash"] == loaded.data_hash
    assert recorded["file_hash"] == loaded.file_hash
    assert recorded["column_hashes"] == loaded.column_hashes
    assert recorded["column_mapping"] == {"demand": "units"}
    assert recorded["rows"] == 4

    # A mapping form and sequence form are accepted by input_data manifests.
    result2 = model.run(input_data={"sales.csv": loaded.data_hash})
    files2 = result2.run_manifest()["input_data"]["files"]
    assert files2["sales.csv"]["hash"] == loaded.data_hash
    result3 = model.run(input_data=[loaded])
    assert len(result3.run_manifest()["input_data"]["files"]) == 1
    result4 = model.run(input_data={"files": loaded.to_manifest_files()})
    assert len(result4.run_manifest()["input_data"]["files"]) == 1
    result5 = model.run(input_data={"files": "abc123"})
    entry5 = result5.run_manifest()["input_data"]["files"]["files"]
    assert entry5["algorithm"] == "sha256"
    assert entry5["hash"] == "abc123"
    result6 = model.run(
        input_data=[loaded, {"hashes": {"external_column": "deadbeef"}}]
    )
    manifest6 = result6.run_manifest()
    assert manifest6["input_data"]["hashes"]["external_column"] == "deadbeef"
    assert len(manifest6["input_data"]["files"]) == 1
    with pytest.raises(InvalidParameterError, match="input_data"):
        model.run(input_data=42)
    with pytest.raises(InvalidParameterError, match="Unknown data column"):
        loaded.column_hash("missing")
    with pytest.raises(KeyError, match="Unknown column"):
        _ = loaded["missing"]

    dated = load_data(
        CLEAN_CSV,
        dtypes={"order_date": "datetime64[ns]"},
    )
    dates = dated.column_values("order_date")
    assert dates == [
        "2026-01-02T00:00:00",
        "2026-01-03T00:00:00",
        "2026-01-04T00:00:00",
        "2026-01-05T00:00:00",
    ]
    json.dumps(dates)
    assert dated.column_hash("order_date") == dated.column_hashes["order_date"]


def test_load_csv_columns_sequence_and_headerless_autodetection(tmp_path):
    loaded = load_csv(
        CLEAN_CSV,
        columns=["region", "units", "unit_price", "promo", "date"],
    )
    assert loaded.columns == ("region", "units", "unit_price", "promo", "date")
    assert loaded.column_mapping == {
        "region": "region",
        "demand": "units",
        "price": "unit_price",
        "promo_flag": "promo",
        "order_date": "date",
    }
    assert loaded.rows == 4
    assert loaded.data.columns.tolist() == list(loaded.columns)

    headerless = tmp_path / "values.csv"
    headerless.write_text("1.5\n2.5\n3.5\n", encoding="utf-8")
    loaded_headerless = load_csv(headerless)
    assert loaded_headerless.rows == 3
    assert loaded_headerless.columns == ("0",)
    assert loaded_headerless.data.iloc[:, 0].tolist() == [1.5, 2.5, 3.5]

    explicit_headerless = tmp_path / "pairs.csv"
    explicit_headerless.write_text("1,2\n3,4\n5,6\n", encoding="utf-8")
    loaded_pairs = load_csv(
        explicit_headerless,
        header=False,
        column_mapping={"0": "a", "1": "b"},
    )
    assert loaded_pairs.columns == ("a", "b")
    assert loaded_pairs.data.to_dict(orient="list") == {"a": [1, 3, 5], "b": [2, 4, 6]}

    tsv = tmp_path / "table.tsv"
    tsv.write_text("a\tb\n1\t2\n3\t4\n", encoding="utf-8")
    assert load_data(tsv).data.to_dict(orient="records") == [
        {"a": 1, "b": 2},
        {"a": 3, "b": 4},
    ]


def test_load_csv_missing_value_policies_and_errors(tmp_path):
    with pytest.raises(InvalidParameterError) as exc_info:
        load_data(MISSING_CSV)
    message = str(exc_info.value)
    assert "2 missing value(s)" in message
    assert "demand: 1 missing" in message
    assert "price: 1 missing" in message
    assert "missing='drop'" in message

    dropped = load_data(MISSING_CSV, missing="drop")
    assert dropped.rows == 2
    assert dropped.original_rows == 4
    assert dropped.dropped_rows == 2
    assert dropped.missing_policy == "drop"
    assert dropped.missing_counts["demand"] == 1
    assert dropped.missing_counts["price"] == 1
    assert dropped.data.notna().all().all()
    assert any("Dropped 2 row(s)" in warning for warning in dropped.warnings)
    assert dropped.data["region"].tolist() == ["North", "West"]

    filled = load_data(
        MISSING_CSV,
        missing="fill",
        fill_value={"demand": 100.0, "price": 20.0},
    )
    assert filled.rows == 4
    assert filled.filled_counts == {"demand": 1, "price": 1}
    assert filled.data.loc[1, "demand"] == 100.0
    assert filled.data.loc[2, "price"] == 20.0
    assert filled.data.notna().all().all()
    assert any("Filled 2 missing value(s)" in warning for warning in filled.warnings)

    mean_filled = load_data(MISSING_CSV, missing="fill")
    assert mean_filled.data.notna().all().all()
    assert mean_filled.data.loc[1, "demand"] == pytest.approx(
        np.mean([120.5, 105.25, 110.0])
    )
    assert mean_filled.data.loc[2, "price"] == pytest.approx(
        np.mean([25.0, 25.0, 24.0])
    )
    scalar_filled = load_data(MISSING_CSV, missing="fill", fill_value=0)
    assert scalar_filled.data.loc[1, "demand"] == 0
    assert scalar_filled.data.loc[2, "price"] == 0

    with pytest.raises(InvalidParameterError, match="unknown column"):
        load_data(MISSING_CSV, missing="fill", fill_value={"nope": 1})
    with pytest.raises(InvalidParameterError, match="Unknown missing-value policy"):
        load_data(MISSING_CSV, missing="bogus")
    all_missing = tmp_path / "all_missing.csv"
    all_missing.write_text("value,other\n,1\n,2\n", encoding="utf-8")
    with pytest.raises(InvalidParameterError, match="no non-missing numeric"):
        load_data(all_missing, missing="fill")
    with pytest.raises(InvalidParameterError, match="All rows were removed"):
        all_missing_rows = tmp_path / "all_missing_rows.csv"
        all_missing_rows.write_text("a,b\n,\n,\n", encoding="utf-8")
        load_data(all_missing_rows, missing="drop")


def test_load_data_validation_errors_are_actionable(tmp_path):
    with pytest.raises(FileNotFoundError, match="Data file not found"):
        load_data(tmp_path / "missing.csv")
    unsupported = tmp_path / "data.json"
    unsupported.write_text("[]", encoding="utf-8")
    with pytest.raises(InvalidParameterError, match="Unsupported data file extension"):
        load_data(unsupported)
    with pytest.raises(InvalidParameterError, match="Unsupported data format"):
        load_data(CLEAN_CSV, format="xml")
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(InvalidParameterError, match="CSV file is empty"):
        load_data(empty)
    header_only = tmp_path / "header_only.csv"
    header_only.write_text("a,b\n", encoding="utf-8")
    with pytest.raises(InvalidParameterError, match="no data rows"):
        load_data(header_only)

    with pytest.raises(InvalidParameterError, match="unknown column"):
        load_data(CLEAN_CSV, column_mapping={"missing": "x"})
    with pytest.raises(InvalidParameterError, match="Specify either columns"):
        load_data(
            CLEAN_CSV,
            columns=["a", "b", "c", "d", "e"],
            column_mapping={"demand": "units"},
        )
    with pytest.raises(InvalidParameterError, match="does not match data columns"):
        load_data(CLEAN_CSV, columns=["a", "b"])
    with pytest.raises(InvalidParameterError, match="duplicate target"):
        load_data(
            CLEAN_CSV,
            column_mapping={"demand": "value2", "price": "value2"},
        )
    with pytest.raises(InvalidParameterError, match="collide with existing"):
        load_data(CLEAN_CSV, column_mapping={"demand": "price"})
    with pytest.raises(InvalidParameterError, match="non-empty"):
        load_data(CLEAN_CSV, column_mapping={"demand": " "})
    with pytest.raises(InvalidParameterError, match="keys and values must be strings"):
        load_data(CLEAN_CSV, column_mapping={"demand": 1})  # type: ignore[dict-item]
    with pytest.raises(InvalidParameterError, match="unknown column"):
        load_data(CLEAN_CSV, dtypes={"missing": "float64"})
    with pytest.raises(InvalidParameterError, match="Cannot convert column"):
        load_data(CLEAN_CSV, dtypes={"region": "float64"})
    with pytest.raises(InvalidParameterError, match="missing required column"):
        load_data(CLEAN_CSV, required_columns=["region", "missing"])
    with pytest.raises(InvalidParameterError, match="at least 10 required"):
        load_data(CLEAN_CSV, min_rows=10)
    with pytest.raises(InvalidParameterError, match="min_rows"):
        load_data(CLEAN_CSV, min_rows=-1)
    with pytest.raises(InvalidParameterError, match="hash_dataframe"):
        hash_dataframe(42)  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="cannot build a table"):
        hash_dataframe({"scalar": 1})
    with pytest.raises(InvalidParameterError, match="header must be"):
        load_data(CLEAN_CSV, header="bad")  # type: ignore[arg-type]
    with pytest.raises(InvalidParameterError, match="non-negative"):
        load_data(CLEAN_CSV, header=-1)
    with pytest.raises(InvalidParameterError, match="Cannot fill column"):
        load_data(MISSING_CSV, missing="fill", fill_value={"demand": [1, 2]})
    with pytest.raises(InvalidParameterError, match="remain after applying fill_value"):
        load_data(MISSING_CSV, missing="fill", fill_value={"demand": None})


def test_load_xlsx_fixture_sheets_mapping_and_missing_values():
    pytest.importorskip("openpyxl")
    loaded = load_data(
        WORKBOOK,
        sheet_name="sales",
        column_mapping={"demand": "units"},
    )
    assert loaded.format == "xlsx"
    assert loaded.sheet_name == "sales"
    assert loaded.rows == 4
    assert loaded.columns == (
        "region",
        "units",
        "price",
        "promo_flag",
        "order_date",
    )
    assert loaded.data["units"].tolist() == [120.5, 95.0, 105.25, 110.0]
    assert loaded.column_hashes == {
        column: loaded.column_hash(column) for column in loaded.columns
    }
    assert loaded.file_hash == hashlib.sha256(WORKBOOK.read_bytes()).hexdigest()
    entry = loaded.to_manifest_entry(base_directory=Path.cwd())
    assert entry["format"] == "xlsx"
    assert entry["sheet_name"] == "sales"
    assert entry["hash"] == loaded.data_hash

    excel_missing = load_excel(WORKBOOK, sheet_name="missing", missing="drop")
    assert excel_missing.rows == 2
    assert excel_missing.dropped_rows == 2
    assert excel_missing.data.notna().all().all()

    with pytest.raises(InvalidParameterError) as exc_info:
        load_excel(WORKBOOK, sheet_name="does-not-exist")
    assert "Available sheets" in str(exc_info.value)
    assert "sales" in str(exc_info.value)
    assert "missing" in str(exc_info.value)


def test_xlsx_requires_optional_openpyxl_with_install_guidance(monkeypatch):
    import skrisk.data as data_module

    original_find_spec = data_module.importlib.util.find_spec

    def fake_find_spec(name):
        if name == "openpyxl":
            return None
        return original_find_spec(name)

    monkeypatch.setattr(data_module.importlib.util, "find_spec", fake_find_spec)
    with pytest.raises(ImportError, match=r"openpyxl.*scikit-risk\[excel\]"):
        load_excel(WORKBOOK)
