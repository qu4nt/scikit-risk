"""Run runtime/memory benchmarks for sequential vs process-parallel simulation.

Usage:
    uv run python benchmarks/parallel_benchmark.py
    uv run python benchmarks/parallel_benchmark.py --workers 1,2,4 --repeats 2
"""

from __future__ import annotations

import argparse
import json
from typing import Sequence

from skrisk.benchmarks import benchmark_parallel_suite


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", default="1,2,4")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--small-nsim", type=int, default=10_000)
    parser.add_argument("--small-chunk-size", type=int, default=1_000)
    parser.add_argument("--large-nsim", type=int, default=640)
    parser.add_argument("--large-chunk-size", type=int, default=80)
    parser.add_argument("--large-iterations", type=int, default=900)
    parser.add_argument("--no-memory", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    worker_counts = tuple(int(item) for item in args.workers.split(",") if item.strip())
    table = benchmark_parallel_suite(
        worker_counts=worker_counts,
        repeats=args.repeats,
        small_nsim=args.small_nsim,
        small_chunk_size=args.small_chunk_size,
        large_nsim=args.large_nsim,
        large_chunk_size=args.large_chunk_size,
        large_iterations=args.large_iterations,
        measure_peak_memory=not args.no_memory,
    )
    if args.json:
        print(json.dumps(table.to_dict(orient="records"), indent=2))
    else:
        print(table.to_string(index=False))


if __name__ == "__main__":
    main()
