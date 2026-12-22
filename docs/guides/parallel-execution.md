# Parallel and chunked execution

`Model.run(...)`, `SimulationRunner` and `Model.run_scenarios(...)` support
optional process-based execution of independent simulation chunks:

```python
from skrisk import Model

model = Model(seed=42, nsim=20_000)
model.add_distribution("cost", "normal", {"loc": 100.0, "scale": 10.0})
model.add_output_formula("profit", "120.0 - cost")

sequential = model.run(chunk_size=1_000)  # default workers=1
parallel = model.run(chunk_size=1_000, workers=4)
assert all(
    (sequential[node] == parallel[node]).all()
    for node in sequential
    if hasattr(sequential[node], "shape")
)
print(parallel.run_config["workers"], parallel.run_config["effective_workers"])
```

Workers can also be configured as a model default:

```python
model = Model(seed=42, nsim=20_000, workers=4)
result = model.run(chunk_size=1_000)  # uses 4 workers
```

`Model.run(workers=1)` (the default) is always single-process; `workers > 1`
enables a process pool. The same keyword is accepted by `SimulationRunner` and
by `run_scenarios`/`run_scenario_sweep` (applied to every scenario run).

## Determinism and chunking

Parallelism evaluates **independent chunks** whose contents depend only on
absolute observation indices `[start, stop)`:

- per-node distribution streams slice deterministic stream blocks by absolute
  index (`DistributionStream.sample(start, stop)`);
- correlated groups slice deterministic group blocks and preserve Iman-Conover /
  Gaussian-copula rank construction;
- LHS/QMC and explicit distribution samples are generated once at parent setup
  and sliced consistently;
- row-wise injected `rng` streams derive per-observation generators from the
  absolute observation index.

Consequently, for a fixed model, seed, sampling strategy and `chunk_size`,
results are bit-for-bit identical for every worker count, scheduling order and
chunk completion order. Dtypes and ragged object arrays are preserved when
chunk results are merged back in the parent. `run_config` records:

- `workers`: requested worker count;
- `effective_workers`: actual worker count (at most the number of chunks);
- `parallel_execution`: whether a worker pool was used;
- `worker_start_method`: `"fork"`, `"spawn"` or `"forkserver"` when parallel;
- `parallel_fallback`: reason when parallel execution fell back to sequential.

`chunk_size` and `memory_limit_bytes` are respected unchanged. When
`chunk_size=None` and `workers > 1`, the effective chunk size is auto-sized to
`ceil(nsim / workers)` so there are enough chunks to occupy the pool; an
explicit `chunk_size` is never enlarged. If fewer than two chunks are needed,
execution remains sequential with `effective_workers=1`.

## Progress, cancellation and errors

Progress callbacks receive the same deterministic `ProgressEvent` sequence as a
sequential run with the same `chunk_size`: chunks are collected in input order,
`completed` is cumulative and `chunk_index` runs from `0` to `chunk_count - 1`.
Returning `False` from the callback raises `SimulationCancelled` and immediately
terminates/joins the worker pool; worker exceptions and callback exceptions
propagate without leaving pools behind. Chunk output is merged before the
progress event for that chunk is emitted.

## BLAS / OpenMP and oversubscription

Using many Python worker processes together with multi-threaded BLAS/OpenMP can
oversubscribe CPU cores. During parallel execution the engine sets and restores
a worker environment with:

```text
OMP_NUM_THREADS=1
OPENBLAS_NUM_THREADS=1
MKL_NUM_THREADS=1
NUMEXPR_NUM_THREADS=1
VECLIB_MAXIMUM_THREADS=1
```

Workers also enforce these values in their initializer. For the best guarantee,
export them in the shell **before** starting Python as well:

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  uv run python my_simulation.py
```

Avoid nested process pools (for example calling parallel `Model.run` inside a
worker) and choose `workers` no larger than available physical cores. The parent
process environment is restored after the parallel run.

## Platform and start-method behavior

| Platform | Preferred start method | Notes |
| --- | --- | --- |
| Linux | `fork` | Inherited local closures/lambdas work; top-level functions and expressions also work. |
| macOS | `spawn` | Models must be picklable for process workers; put script entry points under `if __name__ == "__main__":`. |
| Windows | `spawn` | Same pickling/main-guard requirements as macOS. |

Expressions (`add_formula`/`add_output_formula`) and module-level/top-level
callables are picklable. Lambdas and nested/local closures are not picklable
under `spawn`/`forkserver`; when this is detected before pool creation, the run
falls back to sequential execution with a `RuntimeWarning` and records
`parallel_fallback` in `run_config`. This keeps results correct everywhere
while preserving speedups on platforms/start methods that support them. For
cross-platform parallel code, prefer expression formulas or module-level
functions.

The start method can be overridden for testing or platform tuning with the
`SKRISK_MP_START_METHOD` environment variable (`fork`, `spawn` or
`forkserver`). Forkserver/spawn processes import the main module, so scripts
must use the standard `if __name__ == "__main__":` guard.

## Performance and memory benchmarks

`skrisk.benchmarks` provides `benchmark_parallel_execution`,
`benchmark_parallel_suite`, `build_benchmark_models` and
`estimate_result_memory_bytes`. A runnable script reports runtime and memory
for a small vectorized model and a large CPU-bound row-wise model:

```bash
uv run python benchmarks/parallel_benchmark.py --workers 1,2,4 --repeats 2
```

Example result from one Linux machine (Python 3.15 / uv environment; absolute
times and memory vary by hardware):

| Workload | Workers | Elapsed (s) | Speedup | Result memory |
| --- | ---: | ---: | ---: | ---: |
| Small vectorized (10k sims, chunk 1k) | 1 | 0.0058 | 1.00× | 240,024 B |
| Small vectorized | 2 | 0.0276 | 0.21× | 240,024 B |
| Small vectorized | 4 | 0.0239 | 0.24× | 240,024 B |
| Large CPU row-wise (640 sims, chunk 80, row kernel) | 1 | 0.625 | 1.00× | 20,508 B |
| Large CPU row-wise | 2 | 0.306 | 2.04× | 20,508 B |
| Large CPU row-wise | 4 | 0.183 | 3.42× | 20,508 B |

All parallel benchmark rows were verified bit-for-bit identical to sequential.
The small model shows the process startup/communication overhead clearly:
parallel execution is slower below roughly tens of milliseconds of work. The
CPU-bound row-wise workload scales close to 2×/3.4× at 2/4 workers. Peak
tracemalloc memory in the benchmark includes worker-result buffering and
interpreter overhead; the authoritative stored output memory is
`result_memory_bytes`.

### Guidance

- Use parallel workers for CPU-heavy Python callables, large row-wise loops,
  expensive formulas, or sensitivity/scenario studies with many independent
  runs.
- Choose `chunk_size` large enough to amortize per-chunk process communication
  but small enough to create at least `workers` chunks; use
  `memory_limit_bytes` to cap parent result/chunk working estimates.
- Each worker holds its own model/stream state and a chunk's working arrays;
  the parent additionally holds full result arrays of `nsim × nodes` and queued
  chunk results. Use a moderate number of workers for memory-heavy models.
- For small/fast models, `workers=1` is usually faster; keep progress callbacks
  lightweight because they are invoked in the parent between chunks.

## Implementation notes

- `_ChunkEvaluator` holds immutable run setup (model, node order, scalar values,
  normalized distributions, pre-sampled arrays) and evaluates one absolute
  chunk. It rebuilds stream/correlation/row-RNG state lazily after pickling.
- Worker processes receive the evaluator once via pool initializer (no model
  copying per chunk); tasks carry only `(start, stop)` and results carry only
  chunk arrays.
- Pool termination is used on cancellation/errors, and the parent thread
  environment is restored in a `finally` block.
