import numpy as np
import pytest
from skrisk import (
    RNG_SCHEME_VERSION,
    Model,
    ProgressEvent,
    SimulationCancelled,
)


def build_mixed_model(seed=17, nsim=97):
    model = Model(seed=seed, nsim=nsim, metadata={"name": "mixed"})
    model.add_input("threshold", 0.5)
    model.add_distribution(
        "continuous",
        "triangular",
        {"left": -1.0, "mode": 0.0, "right": 2.0},
        description="Continuous node",
    )
    model.add_distribution(
        "discrete",
        "binomial",
        {"n": 10, "p": 0.3},
        description="Discrete node",
    )
    model.add_operation(
        "flag",
        lambda continuous, threshold: continuous > threshold,
        ("continuous", "threshold"),
        description="Boolean comparison",
    )
    model.add_output(
        "score",
        lambda continuous, discrete, flag: np.where(
            flag,
            continuous,
            discrete,
        ),
        ("continuous", "discrete", "flag"),
        description="Final score",
    )
    return model


def test_chunked_and_unchunked_runs_are_identical_for_supported_dtypes():
    model = build_mixed_model()
    baseline = model.run()

    assert baseline["continuous"].dtype.kind == "f"
    assert baseline["discrete"].dtype.kind in "iu"
    assert baseline["flag"].dtype == bool
    assert baseline["score"].dtype.kind == "f"
    assert baseline["threshold"] == 0.5

    for chunk_size in (1, 2, 7, 31, 97, 500):
        chunked = model.run(chunk_size=chunk_size)
        for node in baseline:
            np.testing.assert_array_equal(chunked[node], baseline[node])
            if isinstance(baseline[node], np.ndarray):
                assert chunked[node].dtype == baseline[node].dtype
        assert chunked.run_config["chunk_size"] == min(chunk_size, 97)


def test_progress_events_are_monotonic_and_finish(capsys):
    model = build_mixed_model(nsim=97)
    events = []

    def progress(event):
        events.append(event)
        return None

    result = model.run(chunk_size=10, progress=progress)

    assert len(result["score"]) == 97
    assert [event.completed for event in events] == list(range(10, 100, 10)) + [97]
    assert all(event.total == 97 for event in events)
    assert [event.chunk_index for event in events] == list(range(10))
    assert all(event.chunk_count == 10 for event in events)
    fractions = [event.fraction for event in events]
    assert fractions == sorted(fractions)
    assert fractions[-1] == 1.0
    assert events[-1].finished is True
    assert isinstance(events[0], ProgressEvent)
    assert capsys.readouterr().out == ""


def test_progress_callback_can_cancel_simulation():
    model = build_mixed_model(nsim=100)
    events = []

    def progress(event):
        events.append(event)
        return event.completed < 30

    with pytest.raises(SimulationCancelled, match="cancelled"):
        model.run(chunk_size=10, progress=progress)

    assert [event.completed for event in events] == [10, 20, 30]


def test_runner_argument_validation():
    model = build_mixed_model(nsim=10)

    with pytest.raises(ValueError, match="chunk_size"):
        model.run(chunk_size=0)
    with pytest.raises(ValueError, match="memory_limit_bytes"):
        model.run(memory_limit_bytes=0)
    with pytest.raises(TypeError, match="progress"):
        model.run(progress="not-callable")


def test_memory_limit_caps_effective_chunk_size_without_changing_results():
    model = build_mixed_model(nsim=60)
    baseline = model.run()
    # 5 nodes, 8 bytes/observation/node -> 40 bytes/obs; 240 bytes -> chunk 6.
    limited = model.run(chunk_size=50, memory_limit_bytes=240)

    assert limited.run_config["chunk_size"] == 6
    assert limited.run_config["requested_chunk_size"] == 50
    assert limited.run_config["memory_limit_bytes"] == 240
    assert limited.run_config["chunk_count"] == 10
    for node in baseline:
        np.testing.assert_array_equal(limited[node], baseline[node])


def test_result_stores_node_metadata_and_run_config():
    model = build_mixed_model(seed=5, nsim=20)
    result = model.run(chunk_size=5)

    assert result.rng_scheme_version == RNG_SCHEME_VERSION
    assert result.run_config == {
        "nsim": 20,
        "seed": 5,
        "chunk_size": 5,
        "requested_chunk_size": 5,
        "chunk_count": 4,
        "memory_limit_bytes": None,
        "rng_scheme_version": RNG_SCHEME_VERSION,
        "sampling_method": "monte_carlo",
        "sampling": {"method": "monte_carlo"},
        "workers": 1,
        "effective_workers": 1,
        "parallel_execution": False,
        "worker_start_method": None,
    }
    assert result.sampling_method == "monte_carlo"
    assert result.run_manifest()["sampling_method"] == "monte_carlo"
    assert result.node_metadata["threshold"]["node_type"] == "input"
    assert result.node_metadata["continuous"]["node_type"] == "distribution"
    assert result.node_metadata["continuous"]["distribution"] == "triangular"
    assert result.node_metadata["continuous"]["parameters"] == {
        "left": -1.0,
        "mode": 0.0,
        "right": 2.0,
    }
    assert result.node_metadata["continuous"]["description"] == "Continuous node"
    assert result.node_metadata["flag"]["node_type"] == "operation"
    assert result.node_metadata["flag"]["incoming_nodes"] == (
        "continuous",
        "threshold",
    )
    assert result.node_metadata["score"]["node_type"] == "output"


def test_scalar_broadcast_and_invalid_operation_shape():
    model = Model(seed=3, nsim=12)
    model.add_input("x", 2.0)
    model.add_distribution("d", "normal", {})
    model.add_operation("scalar", lambda x: 3.0, ("x",))
    model.add_operation("broadcast", lambda d: 1.0, ("d",))
    model.add_output(
        "combined",
        lambda scalar, broadcast: scalar + broadcast,
        ("scalar", "broadcast"),
    )

    unchunked = model.run()
    chunked = model.run(chunk_size=4)

    assert unchunked["scalar"] == 3.0
    assert unchunked["broadcast"].shape == (12,)
    np.testing.assert_array_equal(chunked["broadcast"], np.ones(12))
    np.testing.assert_array_equal(
        chunked["combined"],
        unchunked["combined"],
    )
    np.testing.assert_array_equal(chunked["d"], unchunked["d"])

    bad = Model(seed=1, nsim=10)
    bad.add_distribution("d", "normal", {})
    bad.add_output("wrong", lambda d: np.array([1.0]), ("d",))
    with pytest.raises(ValueError, match="Node 'wrong' returned shape"):
        bad.run(chunk_size=5)
