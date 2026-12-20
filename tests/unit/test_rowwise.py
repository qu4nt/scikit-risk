import numpy as np
import pytest
from skrisk import (
    InvalidParameterError,
    Model,
    ModelValidationError,
    observation_rng,
)


def test_rowwise_ragged_object_values_and_empty_arrays():
    def draw_bids(count, rng):
        return rng.triangular(1.0, 2.0, 3.0, size=int(count))

    def best_bid(bids):
        return float(bids.min()) if bids.size else float("inf")

    model = Model(seed=11, nsim=150)
    model.add_distribution(
        "num_competitors",
        "binomial",
        {"n": 3, "p": 0.5},
        description="Number of competing bids",
    )
    model.add_operation(
        "bids",
        draw_bids,
        {"count": "num_competitors"},
        description="Ragged competitor bid arrays",
        rowwise=True,
    )
    model.add_operation(
        "best",
        best_bid,
        ("bids",),
        description="Best competitor bid",
        rowwise=True,
    )
    model.add_output(
        "score",
        lambda best: np.where(np.isfinite(best), best, -1.0),
        ("best",),
    )

    result = model.run(chunk_size=13)
    counts = result["num_competitors"]
    bids = result["bids"]
    best = result["best"]
    score = result["score"]

    assert bids.shape == (150,)
    assert bids.dtype == object
    lengths = np.array([len(item) for item in bids])
    np.testing.assert_array_equal(lengths, counts)
    assert 0 in lengths
    assert any(length > 0 for length in lengths)
    assert best.dtype.kind == "f"
    assert np.all(best[counts == 0] == np.inf)
    assert np.all(np.isfinite(best[counts > 0]))
    assert score.dtype.kind == "f"
    assert np.all(score[counts == 0] == -1.0)
    assert np.array_equal(
        result["score"],
        np.where(np.isfinite(best), best, -1.0),
    )

    chunked = model.run(chunk_size=7)
    np.testing.assert_array_equal(chunked["best"], best)
    np.testing.assert_array_equal(chunked["score"], score)
    assert chunked["bids"].dtype == object
    for first, second in zip(chunked["bids"], bids, strict=True):
        np.testing.assert_array_equal(first, second)

    repeated = model.run()
    for first, second in zip(repeated["bids"], bids, strict=True):
        np.testing.assert_array_equal(first, second)
    np.testing.assert_array_equal(repeated["score"], score)


def test_rowwise_callable_with_zero_length_values():
    model = Model(seed=3, nsim=5)
    model.add_input("count", 0)
    model.add_operation(
        "items",
        lambda count, rng: rng.uniform(size=int(count)),
        {"count": "count"},
        rowwise=True,
    )
    model.add_operation(
        "result",
        lambda items: items.max() if items.size else -1.0,
        ("items",),
        rowwise=True,
    )
    model.add_output("doubled", lambda result: result * 2, ("result",))

    result = model.run()

    assert all(item.size == 0 for item in result["items"])
    np.testing.assert_array_equal(result["result"], np.full(5, -1.0))
    np.testing.assert_array_equal(result["doubled"], np.full(5, -2.0))


def test_rowwise_rng_is_reproducible_independent_and_chunk_invariant():
    def draw(rng):
        return float(rng.normal())

    model = Model(seed=21, nsim=40)
    model.add_operation("draw", draw, (), rowwise=True)
    model.add_output("doubled", lambda draw: draw * 2, ("draw",))

    first = model.run()
    second = model.run()
    chunked = model.run(chunk_size=7)
    np.testing.assert_array_equal(first["draw"], second["draw"])
    np.testing.assert_array_equal(first["draw"], chunked["draw"])
    np.testing.assert_array_equal(first["doubled"], chunked["doubled"])

    expected = np.array(
        [observation_rng(21, "draw", index).normal() for index in range(40)]
    )
    np.testing.assert_array_equal(first["draw"], expected)

    shorter = model.run(nsim=10)
    np.testing.assert_array_equal(shorter["draw"], first["draw"][:10])

    other_seed = model.run(seed=22)
    assert not np.allclose(first["draw"], other_seed["draw"])

    edited = Model(seed=21, nsim=40)
    edited.add_distribution("unrelated", "normal", {})
    edited.add_operation("draw", draw, (), rowwise=True)
    edited.add_output("doubled", lambda draw: draw * 2, ("draw",))
    np.testing.assert_array_equal(edited.run()["draw"], first["draw"])


def test_rowwise_and_vectorized_mixing_and_validation():
    model = Model(seed=2, nsim=8)
    model.add_input("base", 1)
    model.add_operation(
        "rows",
        lambda base: [base, base + 1],
        ("base",),
        rowwise=True,
    )
    model.add_operation(
        "lengths",
        lambda rows: np.array([len(row) for row in rows]),
        ("rows",),
    )
    model.add_output("doubled", lambda lengths: lengths * 2, ("lengths",))

    result = model.run(chunk_size=3)
    assert result["rows"].dtype == object
    assert all(row == [1, 2] for row in result["rows"])
    np.testing.assert_array_equal(result["lengths"], np.full(8, 2))
    np.testing.assert_array_equal(result["doubled"], np.full(8, 4))

    chunked = model.run(chunk_size=1)
    np.testing.assert_array_equal(chunked["lengths"], result["lengths"])
    np.testing.assert_array_equal(chunked["doubled"], result["doubled"])

    invalid = Model(seed=1, nsim=4)
    invalid.add_input("x", 1)
    invalid.add_output("needs_rng", lambda x, rng: x, ("x",))
    report = invalid.validate()
    issue = next(
        item
        for item in report.errors
        if item.node == "needs_rng" and "signature mismatch" in item.message
    )
    assert "rowwise=True" in issue.message
    with pytest.raises(InvalidParameterError, match="rowwise=True"):
        invalid.run()

    invalid_row = Model(seed=1, nsim=4)
    invalid_row.add_input("x", 1)
    invalid_row.add_operation("bad", lambda x: x, ("x",), rowwise="yes")
    report = invalid_row.validate()
    assert any(
        issue.node == "bad" and "rowwise must be a boolean" in issue.message
        for issue in report.errors
    )
    with pytest.raises(ModelValidationError, match="rowwise must be a boolean"):
        invalid_row.run()

    missing_arg = Model(seed=1, nsim=4)
    missing_arg.add_input("x", 1)
    missing_arg.add_operation("bad", lambda x, y: x, ("x",), rowwise=True)
    report = missing_arg.validate()
    assert any(
        issue.node == "bad" and "signature mismatch" in issue.message
        for issue in report.errors
    )


def build_miller_rowwise_model(seed=42, nsim=200):
    def competing_bids(param_competitors, num_competitors, base_bid, rng):
        size = int(num_competitors)
        if size <= 0:
            return np.array([])
        return rng.triangular(**param_competitors, size=size) * base_bid

    def win_contract(competing_bids, my_bid):
        best = competing_bids.min() if competing_bids.size else np.inf
        return best > my_bid

    model = Model(seed=seed, nsim=nsim, metadata={"name": "miller-rowwise"})
    model.add_input("base_bid", 10_000)
    model.add_input(
        "param_competitors",
        {"left": 0.9, "mode": 1.3, "right": 1.8},
    )
    model.add_input("my_bid", 10_500)
    model.add_distribution(
        "num_competitors",
        "binomial",
        {"n": 4, "p": 0.5},
    )
    model.add_distribution(
        "project_cost",
        "triangular",
        {"left": 9_000, "mode": 10_000, "right": 15_000},
    )
    model.add_distribution(
        "bid_cost",
        "triangular",
        {"left": 300, "mode": 350, "right": 500},
    )
    model.add_operation(
        "competing_bids",
        competing_bids,
        {
            "param_competitors": "param_competitors",
            "num_competitors": "num_competitors",
            "base_bid": "base_bid",
        },
        "Competing bids",
        rowwise=True,
    )
    model.add_operation(
        "win_contract",
        win_contract,
        ("competing_bids", "my_bid"),
        "Whether Miller wins the contract",
        rowwise=True,
    )
    model.add_output(
        "profit",
        lambda win_contract, my_bid, project_cost, bid_cost: (
            win_contract * (my_bid - project_cost) - bid_cost
        ),
        ("win_contract", "my_bid", "project_cost", "bid_cost"),
    )
    return model


def test_miller_competing_bids_rowwise_reference_case():
    model = build_miller_rowwise_model(seed=42, nsim=200)
    result = model.run(chunk_size=17)
    chunked = model.run(chunk_size=9)
    repeated = model.run()

    bids = result["competing_bids"]
    counts = result["num_competitors"]
    assert bids.dtype == object
    np.testing.assert_array_equal(
        np.array([len(item) for item in bids]),
        counts,
    )
    assert len(set(counts.tolist())) > 1
    assert result["win_contract"].dtype == bool
    assert result["win_contract"].shape == (200,)
    assert result["profit"].shape == (200,)
    assert np.isfinite(result["profit"]).all()

    np.testing.assert_array_equal(chunked["win_contract"], result["win_contract"])
    np.testing.assert_array_equal(chunked["profit"], result["profit"])
    np.testing.assert_array_equal(repeated["profit"], result["profit"])
    for first, second in zip(chunked["competing_bids"], bids, strict=True):
        np.testing.assert_array_equal(first, second)
    for first, second in zip(repeated["competing_bids"], bids, strict=True):
        np.testing.assert_array_equal(first, second)
