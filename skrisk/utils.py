import collections
import os


def generate_repeats(arr: list):
    """Generates the amount of repetitions and names of values in an array in two arrays with matching indexes."""
    c = collections.Counter(arr)
    data_values = [c[i] for i in c]
    data_keys = [str(i) for i in c]
    return data_values, data_keys


def incremental_filename(node, temporal_path: str | os.PathLike) -> str:
    """Returns the first non-existing plot filename inside the given directory."""
    directory = os.fspath(temporal_path)
    i = 1
    while True:
        filename = os.path.join(directory, f"{node}_histogram_{i}.png")
        if not os.path.exists(filename):
            return filename
        i += 1


def check_path(path: str | os.PathLike) -> str:
    """Creates the directory (and parents) if needed and returns its path as a string."""
    path_str = os.fspath(path)
    os.makedirs(path_str, exist_ok=True)
    return path_str


def node_title(node_name: str) -> str:
    return node_name.replace("_", " ").title()
