import multiprocessing as mp
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from skrisk import (
    Model,
    Normal,
    SimulationCancelled,
    SimulationRunner,
    Uniform,
    benchmark_parallel_execution,
    estimate_result_memory_bytes,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _ragged_draw(count, rng):
    size = int(count)
    if size <= 0:
        return np.array([])
    return rng.normal(loc=0.0, scale=1.0, size=size)


def _ragged_best(bids):
    return float(bids.min()) if bids.size else 0.0


def _flag_above(x, t):
    return x > t


def _parallel_model(seed=17, nsim=300):
    model = Model(seed=seed, nsim=nsim, metadata={"name": "parallel-test"})
    model.add_input("threshold", 0.0)
    model.add_distribution("continuous", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_distribution("count", "binomial", {"n": 4, "p": 0.5})
    model.add_operation(
        "bids",
        _ragged_draw,
        {"count": "count"},
        rowwise=True,
    )
    model.add_operation(
        "best",
        _ragged_best,
        ("bids",),
        rowwise=True,
    )
    model.add_operation("flag", _flag_above, ("continuous", "threshold"))
    model.add_output_formula("score", "continuous + count + best + 2 * flag")
    return model


def _results_equal(left, right):
    assert tuple(left.keys()) == tuple(right.keys())
    for node in left:
        a = left[node]
        b = right[node]
        if isinstance(a, np.ndarray):
            assert isinstance(b, np.ndarray)
            assert a.dtype == b.dtype
            assert a.shape == b.shape
            if a.dtype == object:
                for first, second in zip(a, b, strict=True):
                    np.testing.assert_array_equal(first, second)
            else:
                np.testing.assert_array_equal(a, b)
        else:
            assert a == b


def test_parallel_matches_sequential_and_worker_count_is_deterministic():
    model = _parallel_model(seed=11, nsim=240)
    baseline = model.run(chunk_size=37)
    assert baseline.run_config["workers"] == 1
    assert baseline.run_config["effective_workers"] == 1
    assert baseline.run_config["parallel_execution"] is False
    assert baseline.run_config["worker_start_method"] is None

    for workers in (2, 3, 4, 8):
        parallel = model.run(chunk_size=37, workers=workers)
        _results_equal(baseline, parallel)
        assert parallel.run_config["workers"] == workers
        assert parallel.run_config["effective_workers"] == min(workers, 7)
        assert parallel.run_config["parallel_execution"] is True
        assert parallel.run_config["worker_start_method"] in {
            "fork",
            "spawn",
            "forkserver",
        }
        assert parallel.metadata == baseline.metadata
        assert parallel.node_metadata == baseline.node_metadata
        assert parallel.seed == baseline.seed
        assert parallel.nsim == baseline.nsim

    # Model-level default workers and direct SimulationRunner workers.
    model_default = _parallel_model(seed=11, nsim=240)
    model_default.workers = 2
    _results_equal(baseline, model_default.run(chunk_size=37))
    direct = SimulationRunner(model, nsim=240, chunk_size=37, workers=2).run()
    _results_equal(baseline, direct)
    # Explicit run override takes precedence over model default.
    _results_equal(baseline, model_default.run(chunk_size=37, workers=1))
    assert model_default.run(chunk_size=37, workers=1).run_config["workers"] == 1

    # For fewer than two chunks there is nothing to parallelize.
    single_chunk = model.run(chunk_size=1000, workers=4)
    _results_equal(baseline, single_chunk)
    assert single_chunk.run_config["effective_workers"] == 1
    assert single_chunk.run_config["parallel_execution"] is False

    # With chunk_size omitted, workers auto-size chunks for useful parallelism.
    auto = model.run(workers=4)
    _results_equal(baseline, auto)
    assert auto.run_config["chunk_size"] == 60
    assert auto.run_config["chunk_count"] == 4
    assert auto.run_config["effective_workers"] == 4
    assert auto.run_config["parallel_execution"] is True


def test_parallel_progress_and_cancellation_match_sequential_semantics():
    model = _parallel_model(seed=5, nsim=100)
    seq_events = []

    def seq_progress(event):
        seq_events.append(
            (event.completed, event.total, event.chunk_index, event.chunk_count)
        )
        return None

    sequential = model.run(chunk_size=10, progress=seq_progress)
    par_events = []

    def par_progress(event):
        par_events.append(
            (event.completed, event.total, event.chunk_index, event.chunk_count)
        )
        return None

    parallel = model.run(chunk_size=10, workers=3, progress=par_progress)
    _results_equal(sequential, parallel)
    assert par_events == seq_events
    assert par_events == [
        (stop, 100, index, 10) for index, stop in enumerate(range(10, 101, 10))
    ]
    assert parallel.run_config["effective_workers"] == 3

    cancelled_events = []

    def cancel(event):
        cancelled_events.append((event.completed, event.chunk_index))
        return event.completed < 30

    with pytest.raises(SimulationCancelled, match="cancelled after 30/100"):
        model.run(chunk_size=10, workers=3, progress=cancel)
    assert cancelled_events == [(10, 0), (20, 1), (30, 2)]
    # Pool cleanup should be complete; give helper processes a moment to exit.
    deadline = time.monotonic() + 2.0
    while mp.active_children() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert mp.active_children() == []

    # A callback exception also propagates without leaking workers.
    def explode(event):
        if event.completed >= 20:
            raise RuntimeError("progress failed")

    with pytest.raises(RuntimeError, match="progress failed"):
        model.run(chunk_size=10, workers=3, progress=explode)


def test_parallel_with_sampling_correlations_explicit_samples_and_memory_limit():
    correlated = Model(seed=3, nsim=240)
    correlated.add_distribution("a", Normal(mu=0.0, sigma=1.0))
    correlated.add_distribution("b", Uniform(low=-1.0, high=1.0))
    correlated.add_output_formula("y", "a + b")
    correlated.set_correlations(("a", "b"), [[1.0, 0.5], [0.5, 1.0]])
    for method, canonical in (
        ("monte_carlo", "monte_carlo"),
        ("lhs", "latin_hypercube"),
        ("sobol", "sobol"),
    ):
        sequential = correlated.run(sampling=method, chunk_size=53)
        parallel = correlated.run(sampling=method, chunk_size=53, workers=2)
        _results_equal(sequential, parallel)
        assert (
            parallel.run_config["sampling_method"]
            == sequential.run_config["sampling_method"]
        )
        assert parallel.run_manifest()["sampling_method"] == canonical

    explicit_model = Model(seed=1, nsim=12)
    explicit_model.add_distribution("x", "normal", {})
    explicit_model.add_output_formula("y", "x * 2 + 1")
    samples = {"x": np.arange(12.0)}
    seq = explicit_model.run(distribution_samples=samples, chunk_size=5)
    par = explicit_model.run(distribution_samples=samples, chunk_size=5, workers=3)
    _results_equal(seq, par)

    limited_model = _parallel_model(seed=9, nsim=60)
    baseline = limited_model.run(chunk_size=50, memory_limit_bytes=240)
    limited = limited_model.run(
        chunk_size=50,
        memory_limit_bytes=240,
        workers=3,
    )
    _results_equal(baseline, limited)
    assert limited.run_config["chunk_size"] == 4
    assert limited.run_config["chunk_count"] == 15
    assert limited.run_config["effective_workers"] == 3
    assert limited.run_config["memory_limit_bytes"] == 240

    with pytest.raises(ValueError, match="workers must be a positive integer"):
        limited_model.run(workers=0)
    with pytest.raises(ValueError, match="workers must be a positive integer"):
        limited_model.run(workers=-1)
    with pytest.raises(ValueError, match="workers must be a positive integer"):
        limited_model.run(workers=True)
    with pytest.raises(ValueError, match="workers must be a positive integer"):
        limited_model.run(workers=1.5)


def _thread_environment_check():
    keys = (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
        "NUMEXPR_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
    )
    return 0 if all(os.environ.get(key) == "1" for key in keys) else 1


def test_parallel_worker_environment_caps_blas_threads_and_restores_parent(
    monkeypatch,
):
    if "fork" not in mp.get_all_start_methods():
        pytest.skip("fork start method required for deterministic env inspection")
    monkeypatch.setenv("SKRISK_MP_START_METHOD", "fork")
    monkeypatch.setenv("OMP_NUM_THREADS", "7")
    monkeypatch.delenv("OPENBLAS_NUM_THREADS", raising=False)
    parent_before = os.environ.get("OMP_NUM_THREADS")
    model = Model(seed=3, nsim=40)
    model.add_distribution("x", "normal", {})
    model.add_operation("env_ok", _thread_environment_check, (), rowwise=True)
    model.add_output_formula("y", "x + env_ok")
    result = model.run(chunk_size=10, workers=2)
    assert np.all(result["env_ok"] == 0)
    assert os.environ.get("OMP_NUM_THREADS") == parent_before == "7"
    assert "OPENBLAS_NUM_THREADS" not in os.environ


def test_parallel_error_propagation_and_invalid_start_method(monkeypatch):
    bad_model = Model(seed=1, nsim=40)
    bad_model.add_distribution("x", "normal", {})
    bad_model.add_output("bad", lambda x: np.array([1.0]), ("x",))
    with pytest.raises(ValueError, match="Node 'bad' returned shape"):
        bad_model.run(chunk_size=10, workers=2)

    model = Model(seed=2, nsim=20)
    model.add_distribution("x", "normal", {})
    model.add_output_formula("y", "x")
    monkeypatch.setenv("SKRISK_MP_START_METHOD", "not-a-real-method")
    from skrisk import InvalidParameterError

    with pytest.raises(InvalidParameterError, match="start method"):
        model.run(chunk_size=5, workers=2)


def test_spawn_start_method_and_unpicklable_fallback_in_subprocess(tmp_path):
    script = tmp_path / "spawn_check.py"
    script.write_text(
        """
import os
import warnings
import numpy as np
from skrisk import Model


def main():
    os.environ["SKRISK_MP_START_METHOD"] = "spawn"
    model = Model(seed=4, nsim=60)
    model.add_distribution("x", "normal", {})
    model.add_output_formula("y", "x * 3")
    sequential = model.run(chunk_size=11)
    parallel = model.run(chunk_size=11, workers=2)
    assert parallel.run_config["parallel_execution"] is True
    assert parallel.run_config["worker_start_method"] == "spawn"
    assert sequential.run_config["parallel_execution"] is False
    np.testing.assert_array_equal(sequential["y"], parallel["y"])

    lambda_model = Model(seed=4, nsim=60)
    lambda_model.add_input("a", 2)
    lambda_model.add_operation("b", lambda a: a + 1, ("a",))
    lambda_model.add_output_formula("y", "b * 3")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        fallback = lambda_model.run(chunk_size=11, workers=2)
    sequential_lambda = lambda_model.run(chunk_size=11)
    np.testing.assert_array_equal(sequential_lambda["y"], fallback["y"])
    assert fallback.run_config["parallel_execution"] is False
    assert fallback.run_config["effective_workers"] == 1
    assert "parallel_fallback" in fallback.run_config
    assert any(issubclass(item.category, RuntimeWarning) for item in caught)
    print("SPAWN_OK")


if __name__ == "__main__":
    main()
""".lstrip(),
        encoding="utf-8",
    )
    environment = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(
            [str(REPO_ROOT), os.environ.get("PYTHONPATH", "")]
        ).rstrip(os.pathsep),
    }
    completed = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        env=environment,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    assert "SPAWN_OK" in completed.stdout


def test_scenarios_and_benchmark_utilities_respect_workers(tmp_path):
    model = _parallel_model(seed=21, nsim=100)
    sequential = model.run_scenarios(
        {"base": {}, "high": {"inputs": {"threshold": 1.0}}},
        chunk_size=25,
        workers=1,
        targets={"score": 0.0},
    )
    parallel = model.run_scenarios(
        {"base": {}, "high": {"inputs": {"threshold": 1.0}}},
        chunk_size=25,
        workers=2,
        targets={"score": 0.0},
    )
    for name in sequential.scenario_names:
        _results_equal(sequential.results[name], parallel.results[name])
        assert parallel.results[name].run_config["workers"] == 2
    assert parallel.config["run"]["workers"] == 2

    on_disk_before = set(tmp_path.iterdir())
    benchmark = benchmark_parallel_execution(
        model,
        nsim=40,
        chunk_size=10,
        workers=(1, 2),
        repeats=1,
        measure_peak_memory=True,
    )
    assert isinstance(benchmark, pd.DataFrame)
    assert list(benchmark["workers"]) == [1, 2]
    for column in (
        "effective_workers",
        "parallel_execution",
        "worker_start_method",
        "chunk_size",
        "chunk_count",
        "elapsed_seconds",
        "elapsed_seconds_mean",
        "speedup",
        "efficiency",
        "result_memory_bytes",
        "peak_memory_bytes",
        "identical_to_sequential",
    ):
        assert column in benchmark.columns
    assert benchmark["identical_to_sequential"].all()
    assert (benchmark["result_memory_bytes"] > 0).all()
    assert (benchmark["peak_memory_bytes"] > 0).all()
    assert benchmark.loc[benchmark["workers"] == 1, "speedup"].iloc[0] == pytest.approx(
        1.0
    )
    assert set(tmp_path.iterdir()) == on_disk_before

    result = model.run(nsim=10)
    assert estimate_result_memory_bytes(result) > 0
    from skrisk.benchmarks import (
        benchmark_parallel_suite,
        build_benchmark_models,
    )

    models = build_benchmark_models(
        small_nsim=60,
        large_nsim=20,
        large_iterations=20,
    )
    assert set(models) == {"small", "large"}
    _results_equal(
        models["small"].run(chunk_size=10),
        models["small"].run(chunk_size=10, workers=2),
    )
    _results_equal(
        models["large"].run(chunk_size=5), models["large"].run(chunk_size=5, workers=2)
    )
    suite = benchmark_parallel_suite(
        worker_counts=(1, 2),
        repeats=1,
        small_nsim=40,
        small_chunk_size=10,
        large_nsim=16,
        large_chunk_size=4,
        large_iterations=10,
        measure_peak_memory=False,
    )
    assert set(suite["workload"]) == {"small_vectorized", "large_cpu_rowwise"}
    assert len(suite) == 4
    assert suite["identical_to_sequential"].all()
    assert suite["peak_memory_bytes"].isna().all()

    with pytest.raises(Exception, match="worker"):
        benchmark_parallel_execution(model, workers=0)
    with pytest.raises(Exception, match="worker"):
        benchmark_parallel_execution(model, workers=[])
    with pytest.raises(Exception, match="repeats"):
        benchmark_parallel_execution(model, repeats=0)
