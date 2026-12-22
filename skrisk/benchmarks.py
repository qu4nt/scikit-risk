"""Performance and memory benchmark helpers for chunked/parallel runs.

Benchmarks are deliberately separate from simulation correctness: they measure
wall-clock execution time, estimated result memory and peak Python allocation
memory for representative models across worker counts while verifying that
parallel results are bit-for-bit identical to a single-process baseline.
"""

from __future__ import annotations

import math
import numbers
import sys
import time
import tracemalloc
from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd

from .exceptions import InvalidParameterError

__all__ = [
    "benchmark_parallel_execution",
    "benchmark_parallel_suite",
    "build_benchmark_models",
    "estimate_result_memory_bytes",
]


def _cpu_kernel(value: float, iterations: float) -> float:
    """Deterministic CPU-bound row-wise workload used in performance tests."""
    count = int(iterations)
    if count <= 0:
        return float(value)
    total = 0.0
    for index in range(count):
        total += math.sin(value + index) ** 2 + 0.1 * math.cos(value - index)
    return float(value + total / count)


def estimate_result_memory_bytes(result: Any) -> int:
    """Estimate stored memory of a SimulationResult in bytes.

    Includes NumPy array buffers, scalar values and object-array elements
    recursively for nested NumPy arrays. Python object overhead is approximate.
    """
    total = 0
    values = getattr(result, "values", None)
    if values is None:
        values = getattr(result, "_values", {})
    for value in values.values():
        if isinstance(value, np.ndarray):
            total += int(value.nbytes)
            if value.dtype == object:
                for item in value.ravel():
                    if isinstance(item, np.ndarray):
                        total += int(item.nbytes)
                    elif item is not None:
                        total += int(sys.getsizeof(item))
        else:
            total += int(sys.getsizeof(value))
    return int(total)


def _values_equal(left: Any, right: Any) -> bool:
    if isinstance(left, np.ndarray) or isinstance(right, np.ndarray):
        if not (isinstance(left, np.ndarray) and isinstance(right, np.ndarray)):
            return False
        if left.dtype != right.dtype or left.shape != right.shape:
            return False
        if left.dtype == object:
            for first, second in zip(left.ravel(), right.ravel(), strict=True):
                if not _values_equal(first, second):
                    return False
            return True
        try:
            return bool(np.array_equal(left, right, equal_nan=True))
        except TypeError:
            return bool(np.array_equal(left, right))
    if isinstance(left, float) and isinstance(right, float):
        if math.isnan(left) and math.isnan(right):
            return True
    return bool(left == right)


def _results_identical(left: Any, right: Any) -> bool:
    left_values = getattr(left, "_values")
    right_values = getattr(right, "_values")
    if tuple(left_values) != tuple(right_values):
        return False
    return all(
        _values_equal(left_values[name], right_values[name]) for name in left_values
    )


def _validate_worker_counts(workers: Any) -> tuple[int, ...]:
    if isinstance(workers, numbers.Integral) and not isinstance(workers, bool):
        raw = [int(workers)]
    elif isinstance(workers, Sequence) and not isinstance(
        workers, (str, bytes, bytearray)
    ):
        raw = list(workers)
    else:
        raise InvalidParameterError(
            "workers must be a positive integer or sequence of positive integers."
        )
    if not raw:
        raise InvalidParameterError("workers must contain at least one value.")
    normalized: list[int] = []
    for item in raw:
        if (
            isinstance(item, bool)
            or not isinstance(item, numbers.Integral)
            or int(item) <= 0
        ):
            raise InvalidParameterError("worker counts must be positive integers.")
        value = int(item)
        if value not in normalized:
            normalized.append(value)
    return tuple(sorted(set([1, *normalized])))


def benchmark_parallel_execution(
    model: Any,
    *,
    nsim: int | None = None,
    chunk_size: int | None = None,
    workers: Sequence[int] | int = (1, 2, 4),
    repeats: int = 1,
    memory_limit_bytes: int | None = None,
    verify_identical: bool = True,
    measure_peak_memory: bool = True,
) -> pd.DataFrame:
    """Benchmark one model across worker counts and report runtime/memory.

    A sequential (``workers=1``) baseline is always included for comparison.
    Runtime is wall-clock seconds; ``speedup`` and ``efficiency`` are relative
    to the sequential baseline mean. ``peak_memory_bytes`` is the maximum
    tracemalloc traced allocation in the parent process when enabled.
    """
    if not hasattr(model, "run"):
        raise InvalidParameterError(
            "benchmark_parallel_execution expects a Model-compatible object."
        )
    if (
        isinstance(repeats, bool)
        or not isinstance(repeats, numbers.Integral)
        or int(repeats) <= 0
    ):
        raise InvalidParameterError("repeats must be a positive integer.")
    worker_counts = _validate_worker_counts(workers)
    rows: list[dict[str, Any]] = []
    baseline_result: Any = None
    baseline_elapsed: float | None = None
    for worker_count in worker_counts:
        times: list[float] = []
        peaks: list[int | None] = []
        last_result: Any = None
        identical = True
        for _ in range(int(repeats)):
            if measure_peak_memory:
                tracemalloc.start()
            start = time.perf_counter()
            result = model.run(
                nsim=nsim,
                chunk_size=chunk_size,
                memory_limit_bytes=memory_limit_bytes,
                workers=worker_count,
            )
            elapsed = time.perf_counter() - start
            if measure_peak_memory:
                _current, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
                peaks.append(int(peak))
            else:
                peaks.append(None)
            times.append(float(elapsed))
            last_result = result
            if worker_count == 1 and baseline_result is None:
                baseline_result = result
            if verify_identical and baseline_result is not None:
                if not _results_identical(baseline_result, result):
                    identical = False
        assert last_result is not None
        mean_elapsed = float(np.mean(times))
        if worker_count == 1:
            baseline_elapsed = mean_elapsed
        run_config = getattr(last_result, "run_config", {})
        rows.append(
            {
                "workers": worker_count,
                "effective_workers": run_config.get("effective_workers", worker_count),
                "parallel_execution": bool(run_config.get("parallel_execution", False)),
                "worker_start_method": run_config.get("worker_start_method"),
                "chunk_size": run_config.get("chunk_size", chunk_size),
                "chunk_count": run_config.get("chunk_count"),
                "elapsed_seconds": mean_elapsed,
                "elapsed_seconds_min": float(np.min(times)),
                "elapsed_seconds_mean": mean_elapsed,
                "elapsed_seconds_max": float(np.max(times)),
                "speedup": (
                    float(baseline_elapsed / mean_elapsed)
                    if baseline_elapsed is not None and mean_elapsed > 0
                    else None
                ),
                "efficiency": (
                    float(baseline_elapsed / (mean_elapsed * worker_count))
                    if baseline_elapsed is not None and mean_elapsed > 0
                    else None
                ),
                "result_memory_bytes": estimate_result_memory_bytes(last_result),
                "peak_memory_bytes": (
                    max(int(item) for item in peaks if item is not None)
                    if measure_peak_memory and any(item is not None for item in peaks)
                    else None
                ),
                "identical_to_sequential": bool(identical),
            }
        )
        if baseline_result is None:
            baseline_result = last_result
    frame = pd.DataFrame(rows)
    if not frame.empty and 1 in worker_counts:
        baseline_row = frame.loc[frame["workers"] == 1].iloc[0]
        baseline_elapsed = float(baseline_row["elapsed_seconds_mean"])
        frame["speedup"] = baseline_elapsed / frame["elapsed_seconds_mean"]
        frame["efficiency"] = frame["speedup"] / frame["workers"]
    return frame


def build_benchmark_models(
    *,
    small_nsim: int = 10_000,
    large_nsim: int = 640,
    large_iterations: int = 900,
) -> dict[str, Any]:
    """Build representative small vectorized and large CPU-row-wise models."""
    from .model import Model

    small = Model(seed=2026, nsim=small_nsim)
    small.add_input("scale", 2.5)
    small.add_distribution("x", "normal", {"loc": 0.0, "scale": 1.0})
    small.add_distribution("u", "uniform", {"low": 0.0, "high": 1.0})
    small.add_output_formula("y", "scale * x + exp(u)")

    large = Model(seed=2026, nsim=large_nsim)
    large.add_input("iterations", int(large_iterations))
    large.add_distribution("x", "normal", {"loc": 0.0, "scale": 1.0})
    large.add_distribution("z", "uniform", {"low": -1.0, "high": 1.0})
    large.add_operation(
        "score",
        _cpu_kernel,
        {"value": "x", "iterations": "iterations"},
        description="CPU-bound row-wise benchmark kernel",
        rowwise=True,
    )
    large.add_output_formula("y", "score + 0.01 * z")
    return {"small": small, "large": large}


def benchmark_parallel_suite(
    *,
    worker_counts: Sequence[int] = (1, 2, 4),
    repeats: int = 1,
    small_nsim: int = 10_000,
    small_chunk_size: int = 1_000,
    large_nsim: int = 640,
    large_chunk_size: int = 80,
    large_iterations: int = 900,
    measure_peak_memory: bool = True,
) -> pd.DataFrame:
    """Run representative small and large benchmarks and return a tidy table."""
    models = build_benchmark_models(
        small_nsim=small_nsim,
        large_nsim=large_nsim,
        large_iterations=large_iterations,
    )
    frames = []
    for workload, options in (
        (
            "small_vectorized",
            {"nsim": small_nsim, "chunk_size": small_chunk_size},
        ),
        (
            "large_cpu_rowwise",
            {"nsim": large_nsim, "chunk_size": large_chunk_size},
        ),
    ):
        table = benchmark_parallel_execution(
            models[workload.split("_")[0]],
            workers=worker_counts,
            repeats=repeats,
            measure_peak_memory=measure_peak_memory,
            **options,
        )
        table.insert(0, "workload", workload)
        frames.append(table)
    return pd.concat(frames, ignore_index=True)
