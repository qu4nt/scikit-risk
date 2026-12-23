"""March Madness (textbook section 16.5.2) reference model.

Source
------
S. Christian Albright, Wayne L. Winston, and Christopher J. Zappe (2010),
*Data Analysis and Decision Making with Microsoft Excel*, 4th edition,
South-Western/Cengage Learning, Example 16.11, "March Madness," section
16.5.2, page 1039; model and output figures 16.40-16.42, pages 1041-1043
(workbook ``March Madness Men 2009.xlsm``).

Model assumptions
-----------------
- The model simulates the 64-team 2009 NCAA men's tournament: four regions
  of 16 teams, each region ordered as first-round pairs, and 63
  single-elimination games in six rounds.
- The tournament is played on neutral courts, so there is no home-court
  advantage.
- For a game between teams A and B, Sagarin's rating difference predicts the
  point differential: ``point_differential ~ Normal(rating_A - rating_B, 10)``.
  A wins when the simulated differential is positive and B wins when it is
  negative (an exact zero is treated as an A win).
- Each game is simulated independently conditional on the fixed team ratings.
  The simulation tallies the champion, the two finalists and the four
  semifinalists (Final Four teams), matching the seven output cells in the
  textbook spreadsheet.
- The 25 team ratings printed in Figure 16.40 are reproduced verbatim. The
  remaining 39 values are reconstructed from an independent Sagarin-method
  replica calibrated to those printed ratings because the full workbook and
  the original pre-tournament USA Today table are not available in the
  textbook; the complete rating table is embedded below.
- As in the textbook footnote, the 65th team's play-in game is omitted and
  the 64-team field starts with the 16th seed that won that game.

Run headless with ``uv run python examples/march_madness.py``. Pass
``--output-dir DIR`` to write an explicit summary plot there; no files are
written unless an output directory is requested.
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from skrisk import Model

DEFAULT_SEED = 42
DEFAULT_NSIM = 5_000
DEFAULT_SPREAD_SD = 10.0
TEAM_COUNT = 64
ROUND_COUNT = 6
GAMES_PER_TOURNAMENT = TEAM_COUNT - 1

# Bracket order (indices 1-64) from Figure 16.40 / workbook columns A-C.
# Each region has 16 teams in first-round pair order:
#   East: indices 1-16, South: 17-32, Midwest: 33-48, West: 49-64.
# Twenty-five ratings are printed verbatim in Figure 16.40 (marked printed);
# the other 39 are documented reconstructions on the same rating scale.
TOURNAMENT_TEAMS = (
    # East regional: Pittsburgh, East Tenn. St., Oklahoma St., Tennessee,
    # Florida St., Wisconsin, Xavier, Portland St., UCLA, VCU, Villanova,
    # American, Texas, Minnesota, Duke, Binghamton.
    ("Pittsburgh", 92.78),  # printed
    ("East Tenn. St.", 73.94),  # printed
    ("Oklahoma St.", 85.04),  # printed
    ("Tennessee", 83.73),  # printed
    ("Florida St.", 85.35),  # printed
    ("Wisconsin", 84.78),  # printed
    ("Xavier", 86.19),  # printed
    ("Portland St.", 76.37),  # printed
    ("UCLA", 87.83),  # printed
    ("VCU", 79.97),  # printed
    ("Villanova", 88.23),  # printed
    ("American", 75.64),  # printed
    ("Texas", 85.15),  # printed
    ("Minnesota", 84.52),  # printed
    ("Duke", 92.20),  # printed
    ("Binghamton", 72.73),  # printed
    # South regional: North Carolina, Radford, LSU, Butler, Illinois,
    # Western Ky., Gonzaga, Akron, Arizona St., Temple, Syracuse,
    # Stephen F. Austin, Clemson, Michigan, Oklahoma, Morgan St.
    ("North Carolina", 93.48),  # printed
    ("Radford", 72.19),  # printed
    ("LSU", 83.59),  # printed
    ("Butler", 84.47),  # printed
    ("Illinois", 87.20),  # printed
    ("Western Ky.", 77.90),  # printed
    ("Gonzaga", 89.31),  # printed
    ("Akron", 80.25),  # printed
    ("Arizona St.", 87.26),  # printed
    ("Temple", 82.19),  # reconstructed
    ("Syracuse", 88.04),  # reconstructed
    ("Stephen F. Austin", 77.27),  # reconstructed
    ("Clemson", 86.95),  # reconstructed
    ("Michigan", 83.54),  # reconstructed
    ("Oklahoma", 89.35),  # reconstructed
    ("Morgan St.", 73.46),  # reconstructed
    # Midwest regional: Louisville, Morehead St., Ohio St., Siena, Utah,
    # Arizona, Wake Forest, Cleveland St., West Virginia, Dayton, Kansas,
    # North Dakota St., Boston College, USC, Michigan St., Robert Morris.
    ("Louisville", 90.99),  # reconstructed
    ("Morehead St.", 70.95),  # reconstructed
    ("Ohio St.", 85.41),  # reconstructed
    ("Siena", 81.76),  # reconstructed
    ("Utah", 85.04),  # reconstructed
    ("Arizona", 82.85),  # reconstructed
    ("Wake Forest", 88.23),  # reconstructed
    ("Cleveland St.", 80.92),  # reconstructed
    ("West Virginia", 88.39),  # reconstructed
    ("Dayton", 81.64),  # reconstructed
    ("Kansas", 88.46),  # reconstructed
    ("North Dakota St.", 80.06),  # reconstructed
    ("Boston College", 82.69),  # reconstructed
    ("USC", 84.47),  # reconstructed
    ("Michigan St.", 89.44),  # reconstructed
    ("Robert Morris", 74.11),  # reconstructed
    # West regional: UConn, Chattanooga, BYU, Texas A&M, Purdue,
    # Northern Iowa, Washington, Mississippi St., Marquette, Utah St.,
    # Missouri, Cornell, California, Maryland, Memphis, Cal St. Northridge.
    ("UConn", 92.38),  # reconstructed
    ("Chattanooga", 70.47),  # reconstructed
    ("BYU", 86.37),  # reconstructed
    ("Texas A&M", 82.89),  # reconstructed
    ("Purdue", 87.77),  # reconstructed
    ("Northern Iowa", 79.59),  # reconstructed
    ("Washington", 86.96),  # reconstructed
    ("Mississippi St.", 80.69),  # reconstructed
    ("Marquette", 86.41),  # reconstructed
    ("Utah St.", 83.59),  # reconstructed
    ("Missouri", 89.62),  # reconstructed
    ("Cornell", 75.45),  # reconstructed
    ("California", 84.85),  # reconstructed
    ("Maryland", 82.67),  # reconstructed
    ("Memphis", 92.11),  # reconstructed
    ("Cal St. Northridge", 74.66),  # reconstructed
)

TEAM_NAMES = tuple(name for name, _ in TOURNAMENT_TEAMS)
TEAM_RATINGS = np.asarray([rating for _, rating in TOURNAMENT_TEAMS], dtype=float)


def _positive_finite(value, name: str) -> float:
    number = float(value)
    if not math.isfinite(number) or number <= 0.0:
        raise ValueError(f"{name} must be a positive finite number.")
    return number


def _validate_field(team_ratings, team_names=None) -> np.ndarray:
    ratings = np.asarray(team_ratings, dtype=float)
    if ratings.shape != (TEAM_COUNT,):
        raise ValueError(f"team_ratings must contain exactly {TEAM_COUNT} ratings.")
    if not np.isfinite(ratings).all():
        raise ValueError("team_ratings must be finite.")
    if team_names is not None:
        names = tuple(team_names)
        if len(names) != TEAM_COUNT:
            raise ValueError(f"team_names must contain exactly {TEAM_COUNT} names.")
        if len(set(names)) != TEAM_COUNT:
            raise ValueError("team_names must be unique.")
    return ratings


def simulate_tournament(team_ratings, spread_sd, rng):
    """Simulate one 64-team single-elimination tournament observation."""
    ratings = _validate_field(team_ratings)
    sd = _positive_finite(spread_sd, "spread_sd")
    alive = np.arange(TEAM_COUNT, dtype=int)
    semifinalists: tuple[int, ...] = ()
    finalists: tuple[int, ...] = ()
    champion_index = -1
    championship_margin = 0.0

    for round_index in range(ROUND_COUNT):
        left = alive[0::2]
        right = alive[1::2]
        predicted = ratings[left] - ratings[right]
        simulated_margins = rng.normal(loc=predicted, scale=sd)
        winners = np.where(simulated_margins >= 0.0, left, right)
        if round_index == 3:
            semifinalists = tuple(int(index) for index in winners)
        elif round_index == 4:
            finalists = tuple(int(index) for index in winners)
        elif round_index == 5:
            champion_index = int(winners[0])
            championship_margin = float(simulated_margins[0])
        alive = winners

    return {
        "champion_index": champion_index,
        "finalists": finalists,
        "semifinalists": semifinalists,
        "champion_rating": float(ratings[champion_index]),
        "championship_margin": championship_margin,
        "games_played": GAMES_PER_TOURNAMENT,
    }


def compute_field_average_rating(team_ratings):
    """Return the average pre-tournament rating of the field."""
    ratings = _validate_field(team_ratings)
    return float(np.mean(ratings))


def _extract_index(paths, field: str, position: int | None = None) -> np.ndarray:
    values = np.empty(len(paths), dtype=int)
    for index, item in enumerate(paths):
        value = item[field]
        if position is not None:
            value = value[position]
        values[index] = int(value)
    return values


def extract_champion_index(paths):
    """Extract champion indexes from simulated tournament path mappings."""
    return _extract_index(paths, "champion_index")


def extract_finalist_1_index(paths):
    """Extract the first finalist index from simulated tournament paths."""
    return _extract_index(paths, "finalists", 0)


def extract_finalist_2_index(paths):
    """Extract the second finalist index from simulated tournament paths."""
    return _extract_index(paths, "finalists", 1)


def extract_semifinalist_1_index(paths):
    """Extract the first semifinalist index from simulated tournament paths."""
    return _extract_index(paths, "semifinalists", 0)


def extract_semifinalist_2_index(paths):
    """Extract the second semifinalist index from simulated tournament paths."""
    return _extract_index(paths, "semifinalists", 1)


def extract_semifinalist_3_index(paths):
    """Extract the third semifinalist index from simulated tournament paths."""
    return _extract_index(paths, "semifinalists", 2)


def extract_semifinalist_4_index(paths):
    """Extract the fourth semifinalist index from simulated tournament paths."""
    return _extract_index(paths, "semifinalists", 3)


def extract_champion_rating(paths):
    """Extract the pre-tournament rating of each simulated champion."""
    values = np.empty(len(paths), dtype=float)
    for index, item in enumerate(paths):
        values[index] = float(item["champion_rating"])
    return values


def build_model(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    *,
    spread_sd=DEFAULT_SPREAD_SD,
    workers: int = 1,
):
    """Build the March Madness model using the v2 Model API."""
    sd = _positive_finite(spread_sd, "spread_sd")
    model = Model(
        seed=seed,
        nsim=nsim,
        workers=workers,
        metadata={
            "name": "march-madness-2009",
            "description": (
                "March Madness (Albright, Winston & Zappe, 4th ed., "
                "Example 16.11): 64-team NCAA tournament simulation with "
                "Normal point spreads and champion/finalist/semifinalist "
                "tallies"
            ),
        },
    )
    model.add_input(
        "team_names",
        TEAM_NAMES,
        "Team names in 2009 bracket order (64 teams)",
    )
    model.add_input(
        "team_ratings",
        TEAM_RATINGS.copy(),
        "Pre-tournament Sagarin ratings in bracket order",
    )
    model.add_input(
        "team_count",
        TEAM_COUNT,
        "Number of teams in the tournament field",
    )
    model.add_input(
        "spread_sd",
        sd,
        "Standard deviation of the Normal point differential",
    )
    model.add_formula(
        "tournament_games",
        "team_count - 1",
        description="Number of single-elimination games in one tournament",
    )
    model.add_formula(
        "uniform_champion_probability",
        "1 / team_count",
        description="Championship probability under a uniform 64-team field",
    )
    model.add_operation(
        "field_average_rating",
        compute_field_average_rating,
        {"team_ratings": "team_ratings"},
        "Average pre-tournament rating of the 64-team field",
    )
    model.add_operation(
        "tournament_path",
        simulate_tournament,
        {
            "team_ratings": "team_ratings",
            "spread_sd": "spread_sd",
        },
        "Simulated champion, finalists and semifinalists for one tournament",
        rowwise=True,
    )
    model.add_output(
        "champion_index",
        extract_champion_index,
        ("tournament_path",),
        description="Zero-based index of the simulated tournament champion",
    )
    model.add_output(
        "finalist_1_index",
        extract_finalist_1_index,
        ("tournament_path",),
        description="Zero-based index of the first finalist",
    )
    model.add_output(
        "finalist_2_index",
        extract_finalist_2_index,
        ("tournament_path",),
        description="Zero-based index of the second finalist",
    )
    model.add_output(
        "semifinalist_1_index",
        extract_semifinalist_1_index,
        ("tournament_path",),
        description="Zero-based index of the first semifinalist (Final Four)",
    )
    model.add_output(
        "semifinalist_2_index",
        extract_semifinalist_2_index,
        ("tournament_path",),
        description="Zero-based index of the second semifinalist (Final Four)",
    )
    model.add_output(
        "semifinalist_3_index",
        extract_semifinalist_3_index,
        ("tournament_path",),
        description="Zero-based index of the third semifinalist (Final Four)",
    )
    model.add_output(
        "semifinalist_4_index",
        extract_semifinalist_4_index,
        ("tournament_path",),
        description="Zero-based index of the fourth semifinalist (Final Four)",
    )
    model.add_operation(
        "champion_rating",
        extract_champion_rating,
        ("tournament_path",),
        description="Pre-tournament rating of the simulated champion",
    )
    model.add_output_formula(
        "champion_rating_advantage",
        "champion_rating - field_average_rating",
        description="Champion rating minus the field average rating",
    )
    return model


def validate_result(result) -> None:
    """Assert expected structural and behavioral properties of a run."""
    names = tuple(result["team_names"])
    ratings = np.asarray(result["team_ratings"], dtype=float)
    assert len(names) == TEAM_COUNT
    assert len(set(names)) == TEAM_COUNT
    assert ratings.shape == (TEAM_COUNT,)
    assert np.isfinite(ratings).all()
    assert int(result["team_count"]) == TEAM_COUNT
    assert float(result["spread_sd"]) > 0.0
    assert int(result["tournament_games"]) == GAMES_PER_TOURNAMENT
    assert math.isclose(
        float(result["uniform_champion_probability"]),
        1.0 / TEAM_COUNT,
        rel_tol=0.0,
        abs_tol=1e-12,
    )
    field_average = float(result["field_average_rating"])
    assert math.isclose(
        field_average,
        float(np.mean(ratings)),
        rel_tol=0.0,
        abs_tol=1e-9,
    )

    nsim = result.nsim
    output_names = (
        "champion_index",
        "finalist_1_index",
        "finalist_2_index",
        "semifinalist_1_index",
        "semifinalist_2_index",
        "semifinalist_3_index",
        "semifinalist_4_index",
    )
    outputs = {}
    for node_name in output_names:
        values = np.asarray(result[node_name])
        assert values.shape == (nsim,)
        assert np.issubdtype(values.dtype, np.integer)
        assert ((values >= 0) & (values < TEAM_COUNT)).all()
        outputs[node_name] = values

    champion = outputs["champion_index"]
    finalists = np.column_stack(
        [
            outputs["finalist_1_index"],
            outputs["finalist_2_index"],
        ]
    )
    semifinalists = np.column_stack(
        [
            outputs["semifinalist_1_index"],
            outputs["semifinalist_2_index"],
            outputs["semifinalist_3_index"],
            outputs["semifinalist_4_index"],
        ]
    )
    assert (finalists[:, 0] != finalists[:, 1]).all()
    for column in range(4):
        for other in range(column + 1, 4):
            assert (semifinalists[:, column] != semifinalists[:, other]).all()
    assert ((champion == finalists[:, 0]) | (champion == finalists[:, 1])).all()
    finalist_is_semifinalist = np.zeros((nsim, 2), dtype=bool)
    for finalist_column in range(2):
        for semifinalist_column in range(4):
            finalist_is_semifinalist[:, finalist_column] |= (
                finalists[:, finalist_column] == semifinalists[:, semifinalist_column]
            )
    assert finalist_is_semifinalist.all()

    champion_rating = np.asarray(result["champion_rating"], dtype=float)
    assert champion_rating.shape == (nsim,)
    assert np.isfinite(champion_rating).all()
    np.testing.assert_allclose(champion_rating, ratings[champion])
    advantage = np.asarray(result["champion_rating_advantage"], dtype=float)
    assert advantage.shape == (nsim,)
    assert np.isfinite(advantage).all()
    np.testing.assert_allclose(
        advantage,
        champion_rating - field_average,
        rtol=0.0,
        atol=1e-9,
    )

    paths = result["tournament_path"]
    assert paths.shape == (nsim,)
    assert paths.dtype == object
    for observation, item in enumerate(paths):
        assert int(item["games_played"]) == GAMES_PER_TOURNAMENT
        assert int(item["champion_index"]) == int(champion[observation])
        assert tuple(item["finalists"]) == tuple(finalists[observation])
        assert tuple(item["semifinalists"]) == tuple(semifinalists[observation])
        assert math.isclose(
            float(item["champion_rating"]),
            float(ratings[champion[observation]]),
            rel_tol=0.0,
            abs_tol=1e-9,
        )
        assert math.isfinite(float(item["championship_margin"]))


def tally_results(result) -> dict[str, np.ndarray]:
    """Return per-team champion, finalist and semifinalist tallies."""
    nsim = int(result.nsim)
    names = tuple(result["team_names"])
    ratings = np.asarray(result["team_ratings"], dtype=float)
    champion = np.asarray(result["champion_index"], dtype=int)
    finalists = np.concatenate(
        [
            np.asarray(result["finalist_1_index"], dtype=int),
            np.asarray(result["finalist_2_index"], dtype=int),
        ]
    )
    semifinalists = np.concatenate(
        [
            np.asarray(result["semifinalist_1_index"], dtype=int),
            np.asarray(result["semifinalist_2_index"], dtype=int),
            np.asarray(result["semifinalist_3_index"], dtype=int),
            np.asarray(result["semifinalist_4_index"], dtype=int),
        ]
    )
    champion_counts = np.bincount(champion, minlength=TEAM_COUNT)
    finalist_counts = np.bincount(finalists, minlength=TEAM_COUNT)
    semifinalist_counts = np.bincount(semifinalists, minlength=TEAM_COUNT)
    assert int(champion_counts.sum()) == nsim
    assert int(finalist_counts.sum()) == 2 * nsim
    assert int(semifinalist_counts.sum()) == 4 * nsim
    return {
        "team_names": names,
        "team_ratings": ratings,
        "champion_counts": champion_counts,
        "finalist_counts": finalist_counts,
        "semifinalist_counts": semifinalist_counts,
        "champion_probabilities": champion_counts / nsim,
        "finalist_probabilities": finalist_counts / nsim,
        "semifinalist_probabilities": semifinalist_counts / nsim,
    }


def plot_result(result, output_dir: str | Path) -> Path:
    """Save a three-panel tournament summary plot to an explicit directory."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    directory = Path(output_dir).expanduser()
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "march_madness_summary.png"
    tallies = tally_results(result)
    names = tallies["team_names"]
    ratings = tallies["team_ratings"]
    champion_probabilities = tallies["champion_probabilities"]
    finalist_probabilities = tallies["finalist_probabilities"]
    semifinalist_probabilities = tallies["semifinalist_probabilities"]
    order = sorted(
        range(TEAM_COUNT),
        key=lambda index: (
            -champion_probabilities[index],
            -finalist_probabilities[index],
            -semifinalist_probabilities[index],
            -ratings[index],
            names[index],
        ),
    )[:10]
    labels = [names[index] for index in order]
    positions = np.arange(len(order))

    figure, axes = plt.subplots(1, 3, figsize=(17, 5.5))
    axes[0].barh(
        positions,
        champion_probabilities[order],
        color="#30a2da",
    )
    axes[0].set_yticks(positions)
    axes[0].set_yticklabels(labels)
    axes[0].invert_yaxis()
    axes[0].set_title("Top championship probabilities")
    axes[0].set_xlabel("Probability")

    width = 0.26
    axes[1].bar(
        positions - width,
        semifinalist_probabilities[order],
        width=width,
        label="Semifinalist",
        color="#6d904f",
    )
    axes[1].bar(
        positions,
        finalist_probabilities[order],
        width=width,
        label="Finalist",
        color="#fc4f30",
    )
    axes[1].bar(
        positions + width,
        champion_probabilities[order],
        width=width,
        label="Champion",
        color="#30a2da",
    )
    axes[1].set_xticks(positions)
    axes[1].set_xticklabels(labels, rotation=45, ha="right")
    axes[1].set_title("Tournament advancement probabilities")
    axes[1].set_ylabel("Probability")
    axes[1].legend()

    result.histogram(
        "champion_rating_advantage",
        ax=axes[2],
        bins=30,
        title="Champion rating over field average",
        xlabel="Rating advantage",
        ylabel="Frequency",
        show_mean=True,
    )
    figure.tight_layout()
    figure.savefig(path)
    plt.close(figure)
    return path


def run_example(
    seed=DEFAULT_SEED,
    nsim=DEFAULT_NSIM,
    output_dir=None,
    *,
    spread_sd=DEFAULT_SPREAD_SD,
):
    """Build, validate and run the example; optionally write an explicit plot."""
    result = build_model(
        seed=seed,
        nsim=nsim,
        spread_sd=spread_sd,
    ).run()
    validate_result(result)
    if output_dir is not None:
        plot_result(result, output_dir)
    return result


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--nsim", type=int, default=DEFAULT_NSIM)
    parser.add_argument(
        "--spread-sd",
        type=float,
        default=DEFAULT_SPREAD_SD,
        help="Standard deviation of the Normal point differential.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional explicit directory for saving the summary plot.",
    )
    args = parser.parse_args(argv)
    result = run_example(
        seed=args.seed,
        nsim=args.nsim,
        output_dir=args.output_dir,
        spread_sd=args.spread_sd,
    )
    tallies = tally_results(result)
    names = tallies["team_names"]
    ratings = tallies["team_ratings"]
    champion_counts = tallies["champion_counts"]
    finalist_counts = tallies["finalist_counts"]
    semifinalist_counts = tallies["semifinalist_counts"]
    nsim = int(result.nsim)
    order = sorted(
        range(TEAM_COUNT),
        key=lambda index: (
            -champion_counts[index],
            -finalist_counts[index],
            -semifinalist_counts[index],
            -ratings[index],
            names[index],
        ),
    )[:10]
    print("NCAA men's 2009 tournament simulation")
    print(f"  Field: {int(result['team_count'])} teams")
    print(f"  Games per tournament: {int(result['tournament_games'])}")
    print(f"  Simulations: {nsim}")
    print(
        "  Textbook Figure 16.42 benchmark (1,000 iterations): "
        "North Carolina 138 winners, 253 finalists, 423 semifinalists; "
        "Pittsburgh 124 / 207 / 373; Duke 89 / 148 / 276"
    )
    print("Top teams by championship probability:")
    print(
        f"  {'Team':<20}{'Rating':>8}{'Champion':>13}"
        f"{'Finalist':>13}{'Semifinalist':>15}"
    )
    for index in order:
        print(
            f"  {names[index]:<20}{ratings[index]:>8.2f}"
            f"{champion_counts[index]:>5} ({champion_counts[index] / nsim:>4.1%})"
            f"{finalist_counts[index]:>5} ({finalist_counts[index] / nsim:>4.1%})"
            f"{semifinalist_counts[index]:>6} "
            f"({semifinalist_counts[index] / nsim:>4.1%})"
        )
    if args.output_dir is not None:
        print(f"Saved summary plot to {args.output_dir / 'march_madness_summary.png'}")


if __name__ == "__main__":
    main()
