"""Legacy utility helpers used by reporting and plotting compatibility paths."""

from __future__ import annotations

import collections
import os
from collections.abc import Hashable, Iterable

__all__ = [
    "check_path",
    "generate_repeats",
    "incremental_filename",
    "node_title",
]


def generate_repeats(arr: Iterable[Hashable]) -> tuple[list[int], list[str]]:
    """Count repeated values and return parallel counts and string labels.

    Parameters
    ----------
    arr : iterable of hashable
        Values to count.

    Returns
    -------
    counts : list of int
        Occurrence counts in first-seen order.
    labels : list of str
        String form of each corresponding unique value.
    """
    counter = collections.Counter(arr)
    data_values = [counter[item] for item in counter]
    data_keys = [str(item) for item in counter]
    return data_values, data_keys


def incremental_filename(node: str, temporal_path: str | os.PathLike[str]) -> str:
    """Return the first non-existing legacy histogram filename in a directory.

    Parameters
    ----------
    node : str
        Node name used as the filename prefix.
    temporal_path : path-like
        Directory in which the filename is checked.

    Returns
    -------
    str
        Path that does not yet exist on disk.
    """
    directory = os.fspath(temporal_path)
    index = 1
    while True:
        filename = os.path.join(directory, f"{node}_histogram_{index}.png")
        if not os.path.exists(filename):
            return filename
        index += 1


def check_path(path: str | os.PathLike[str]) -> str:
    """Create a directory and its parents if needed and return its path.

    Parameters
    ----------
    path : path-like
        Directory to create.

    Returns
    -------
    str
        Directory path as a string.
    """
    path_str = os.fspath(path)
    os.makedirs(path_str, exist_ok=True)
    return path_str


def node_title(node_name: str) -> str:
    """Convert a snake_case node name to a title-cased display label."""
    return node_name.replace("_", " ").title()
