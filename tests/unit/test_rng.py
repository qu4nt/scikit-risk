import json

import numpy as np
import pytest
from skrisk import (
    RNG_SCHEME_VERSION,
    InvalidParameterError,
    Model,
    node_rng,
    node_seed_hex,
    node_seed_sequence,
    node_seed_words,
    seed_fingerprint,
)


def build_stream_model(seed=123, nsim=60, reverse=False, extra=False):
    model = Model(seed=seed, nsim=nsim)
    model.add_input("x", 10.0)
    distributions = [
        ("a", "triangular", {"left": 1.0, "mode": 2.0, "right": 4.0}),
        ("b", "normal", {"loc": 0.0, "scale": 1.0}),
    ]
    if extra:
        distributions.append(("unrelated", "uniform", {"low": -1.0, "high": 1.0}))
    if reverse:
        distributions.reverse()
    for name, distribution, parameters in distributions:
        model.add_distribution(name, distribution, parameters)
    model.add_output("total", lambda x, a, b: x + a + b, ("x", "a", "b"))
    return model


def test_node_seed_derivation_is_stable_and_identity_based():
    words = node_seed_words(42, "profit")
    assert words == node_seed_words(42, "profit")
    assert len(words) == 8
    assert all(0 <= word < 2**32 for word in words)
    assert node_seed_hex(42, "profit") == "".join(f"{word:08x}" for word in words)
    assert node_seed_sequence(42, "profit") is not None
    assert isinstance(node_seed_sequence(42, "profit"), np.random.SeedSequence)

    assert words != node_seed_words(42, "cost")
    assert words != node_seed_words(43, "profit")
    assert len(seed_fingerprint(42)) == 32
    assert seed_fingerprint(42) == seed_fingerprint(42)

    for seed in (42, "experiment-1", b"bytes-seed", np.random.SeedSequence(42)):
        assert node_seed_words(seed, "node")
    with pytest.raises(InvalidParameterError, match="Unsupported seed type"):
        node_seed_words(object(), "node")


def test_node_rng_is_block_deterministic_and_validates_inputs():
    first = node_rng(7, "node").normal(size=5)
    second = node_rng(7, "node").normal(size=5)
    other_block = node_rng(7, "node", block_index=1).normal(size=5)
    other_node = node_rng(7, "other").normal(size=5)

    np.testing.assert_array_equal(first, second)
    assert not np.allclose(first, other_block)
    assert not np.allclose(first, other_node)
    with pytest.raises(InvalidParameterError, match="block_index"):
        node_rng(7, "node", block_index=-1)


def test_unrelated_edits_and_declaration_order_keep_node_streams():
    base = build_stream_model()
    base_result = base.run()

    edited = build_stream_model(extra=True)
    edited_result = edited.run()
    for node in ("a", "b", "total"):
        np.testing.assert_array_equal(base_result[node], edited_result[node])

    reordered = build_stream_model(reverse=True)
    reordered_result = reordered.run()
    for node in ("a", "b", "total"):
        np.testing.assert_array_equal(base_result[node], reordered_result[node])

    renamed = Model(seed=123, nsim=60)
    renamed.add_distribution(
        "c",
        "triangular",
        {"left": 1.0, "mode": 2.0, "right": 4.0},
    )
    assert not np.allclose(base_result["a"], renamed.run()["c"])


def test_reproducibility_across_chunk_sizes_and_prefix_stability():
    model = build_stream_model(seed=99, nsim=120)
    baseline = model.run()
    for chunk_size in (1, 7, 64, 1024):
        chunked = model.run(chunk_size=chunk_size)
        for node in baseline:
            np.testing.assert_array_equal(baseline[node], chunked[node])
        assert chunked.rng_scheme_version == RNG_SCHEME_VERSION

    shorter = model.run(nsim=25)
    longer = model.run(nsim=130)
    for node in ("a", "b"):
        np.testing.assert_array_equal(longer[node][:25], shorter[node])
    np.testing.assert_array_equal(longer["total"][:25], shorter["total"])
    assert len(shorter["total"]) == 25
    assert len(longer["total"]) == 130

    with pytest.raises(ValueError, match="chunk_size"):
        model.run(chunk_size=0)
    with pytest.raises(InvalidParameterError, match="Unsupported seed type"):
        model.run(seed=object())


def test_export_rng_info_and_replay_roundtrip():
    model = build_stream_model(seed=2026, nsim=40)
    first = model.run()
    info = model.export_rng_info()

    assert info["rng_scheme_version"] == RNG_SCHEME_VERSION
    assert info["seed"] == 2026
    assert info["nsim"] == 40
    assert info["seed_fingerprint"] == seed_fingerprint(2026)
    assert set(info["nodes"]) == {"a", "b"}
    assert info["nodes"]["a"]["seed_words"] == node_seed_words(2026, "a")
    assert info["nodes"]["a"]["seed_hex"] == node_seed_hex(2026, "a")
    json.dumps(info)

    from_info = model.replay(info)
    from_result = model.replay(first)
    for replayed in (from_info, from_result):
        assert replayed.seed == 2026
        assert replayed.nsim == 40
        assert replayed.rng_scheme_version == RNG_SCHEME_VERSION
        for node in first:
            np.testing.assert_array_equal(first[node], replayed[node])

    override = model.export_rng_info(seed=7)
    assert override["seed"] == 7
    assert override["nodes"]["a"]["seed_hex"] != info["nodes"]["a"]["seed_hex"]

    with pytest.raises(InvalidParameterError, match="Unsupported RNG scheme"):
        model.replay({**info, "rng_scheme_version": "future"})
    with pytest.raises(InvalidParameterError, match="no 'seed'"):
        model.replay({"nsim": 10})
    with pytest.raises(TypeError, match="SimulationResult"):
        model.replay(123)
