from pathlib import Path

from skrisk.utils import (
    check_path,
    generate_repeats,
    incremental_filename,
    node_title,
)


def test_generate_repeats_returns_counts_and_string_labels():
    values, keys = generate_repeats(["a", "b", "a", "a"])

    assert dict(zip(keys, values)) == {"a": 3, "b": 1}


def test_incremental_filename_avoids_existing_files(tmp_path):
    first = incremental_filename("profit", f"{tmp_path}/")
    Path(first).touch()
    second = incremental_filename("profit", f"{tmp_path}/")

    assert Path(first).name == "profit_histogram_1.png"
    assert Path(second).name == "profit_histogram_2.png"


def test_incremental_filename_accepts_directory_without_trailing_separator(tmp_path):
    filename = incremental_filename("profit", tmp_path)

    assert Path(filename) == tmp_path / "profit_histogram_1.png"


def test_check_path_creates_missing_directories(tmp_path):
    target = tmp_path / "nested" / "output"

    result = check_path(str(target))

    assert result == str(target)
    assert target.is_dir()


def test_node_title_converts_snake_case():
    assert node_title("project_cost") == "Project Cost"
