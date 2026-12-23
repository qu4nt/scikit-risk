# March Madness (textbook §16.11)

This reference example implements the **March Madness** simulation from:

> S. Christian Albright, Wayne L. Winston, and Christopher J. Zappe (2010),
> *Data Analysis and Decision Making with Microsoft Excel*, 4th edition,
> South-Western/Cengage Learning. Example 16.11, "March Madness,"
> §16.5.2, p. 1039; ratings table, simulation model and winner tallies in
> Figures 16.40–16.42, pp. 1041–1043 (workbook
> `March Madness Men 2009.xlsm`).

The tracking issue cites p. 826 / §16.11; the 4th edition used here prints
Example 16.11 in §16.5.2 on p. 1039.

## Model

The example simulates the **64-team 2009 NCAA men's basketball tournament**
using fixed pre-tournament team ratings and a normal model for each game's
point differential:

- Teams are indexed 1–64 in the workbook's bracket order: East (1–16),
  South (17–32), Midwest (33–48) and West (49–64). First-round opponents are
  adjacent entries in each region, and winners advance within the same
  adjacent-pair bracket structure.
- There are **63 single-elimination games** in six rounds. The model tallies
  the champion, both finalists and the four semifinalists (the Final Four
  teams), corresponding to the seven output cells in the textbook workbook.
- All games are treated as neutral-court games, so no home-court advantage is
  added. For teams A and B:

```text
predicted_margin(A, B) = rating_A - rating_B
actual_margin ~ Normal(mean = predicted_margin(A, B), sd = 10)

A wins if actual_margin >= 0; otherwise B wins.
```

- As stated in the textbook, the normal standard deviation of 10 comes from
  an extensive analysis of historical game margins.
- The 65th team's opening play-in game is omitted, as in the textbook
  footnote; the 64-team field starts with Morehead State as Louisville's
  16th-seeded opponent.

### Inputs and rating provenance

The ratings table is embedded in
[`examples/march_madness.py`](https://github.com/qu4nt/scikit-risk/blob/main/examples/march_madness.py)
so the model is self-contained and reproducible. Figure 16.40 prints 25 of the
64 ratings verbatim (the East region and the first nine South-region teams,
from Pittsburgh 92.78 through Arizona State 87.26). The remaining 39 values
were reconstructed for this example from an independent
[open-source Sagarin-method replica](https://github.com/GU57AV/sagarin)
evaluated through March 15, 2009, and calibrated by an affine fit to those 25
printed ratings; the full table marks each value as printed or reconstructed.
This
keeps the example runnable despite the textbook's companion workbook being
behind publisher access and the original pre-tournament USA Today ratings
page no longer being available. The reconstructed values are approximate
inputs and are called out as a limitation below.

## scikit-risk implementation

The example uses the declarative v2 `Model` API:

- `team_names`, `team_ratings`, `team_count` and `spread_sd` are `Model`
  inputs.
- Safe formulas compute `tournament_games = team_count - 1` (63) and the
  uniform-field benchmark `uniform_champion_probability = 1 / team_count`.
- The rowwise `tournament_path` operation runs one complete tournament per
  observation using a deterministic per-observation RNG injected by
  `Model`. It simulates 63 normal point differentials and returns the
  champion, finalists, semifinalists, champion rating and championship margin.
- Extraction operations expose the seven textbook output indexes as outputs:
  `champion_index`, `finalist_1_index`, `finalist_2_index` and
  `semifinalist_1_index` through `semifinalist_4_index`.
- The output formula `champion_rating_advantage` subtracts the field's average
  rating from the champion's rating.
- `tally_results` converts the simulated indexes into per-team champion,
  finalist and semifinalist counts and probabilities.
- `validate_result` checks shapes, dtypes, index bounds, nested progression
  (champion in finalists, finalists in semifinalists), distinct semifinalists,
  formula relationships and tournament-path structure.
- `plot_result` writes a three-panel summary plot to an explicit output
  directory: top championship probabilities, advancement probabilities and
  the distribution of the champion's rating advantage.

Run it headless (no files are written without an explicit output directory):

```bash
uv run python examples/march_madness.py
uv run python examples/march_madness.py --seed 42 --nsim 5000
uv run python examples/march_madness.py --output-dir out/march-madness
```

The Python entry points are `build_model`, `run_example`, `tally_results`,
`validate_result` and `simulate_tournament`:

```python
from examples.march_madness import (
    build_model,
    run_example,
    tally_results,
)

result = run_example(seed=42, nsim=5_000)
tallies = tally_results(result)
names = tallies["team_names"]
order = tallies["champion_probabilities"].argsort()[::-1][:5]
for index in order:
    print(names[index], tallies["champion_probabilities"][index])
```

## Expected results and interpretation

The textbook runs the 2009 simulation for **1,000 iterations** with @RISK and
reports tallies such as these from Figure 16.42 (winner / finalist /
semifinalist counts):

| Team | Winner | Finalist | Semifinalist |
| --- | ---: | ---: | ---: |
| North Carolina | 138 | 253 | 423 |
| Pittsburgh | 124 | 207 | 373 |
| Duke | 89 | 148 | 276 |
| Xavier | 11 | 25 | 54 |
| UCLA | 16 | 35 | 88 |
| Villanova | 16 | 43 | 97 |
| East Tennessee State | 0 | 0 | 0 |
| Radford | 0 | 0 | 0 |

The textbook highlights that North Carolina wins 138 of 1,000 simulated
tournaments and reaches the Final Four 423 times, while lowly rated East
Tennessee State (and a few other teams) never reach the Final Four in those
1,000 iterations. The main insight is that even the strongest team in the
field is a modest favorite in a single-elimination tournament: the Tar Heels
win roughly one title in seven simulated tournaments, and reaching the Final
Four is far from automatic despite their top rating. Ratings strongly shape
the odds, but upsets are common and a single loss eliminates a team.

With the embedded rating table and the default `seed=42`, `nsim=5000` run,
the implementation produces the same qualitative picture:

| Team | Rating | Champion | Finalist | Semifinalist |
| --- | ---: | ---: | ---: | ---: |
| North Carolina | 93.48 | 15.7% | 24.5% | 39.9% |
| Pittsburgh | 92.78 | 13.5% | 21.7% | 35.9% |
| UConn | 92.38 | 10.9% | 20.4% | 31.9% |
| Duke | 92.20 | 10.4% | 17.8% | 30.1% |
| Memphis | 92.11 | 9.9% | 18.4% | 29.7% |
| Louisville | 90.99 | 7.8% | 16.2% | 30.8% |

Exact counts and probabilities vary with the seed, `nsim` and the
reconstructed ratings; each simulation is deterministic for a fixed seed.
The champion counts sum to `nsim`, finalist counts to `2 * nsim`, and
semifinalist counts to `4 * nsim`.

## Assumptions and limitations

- Team ratings are fixed before the tournament begins; the model ignores
  injuries (such as Ty Lawson's toe injury discussed in contemporary
  coverage), momentum, seeding effects, travel and venue-specific advantages.
- Every game is independent conditional on the ratings and is played on a
  neutral court. The normal approximation permits any real-valued margin,
  including rare large upsets, and does not model basketball's discrete
  scoring or overtime rules.
- The model uses a fixed 64-team bracket; the play-in game and any future
  tournament-format changes are outside its scope.
- The 39 ratings not printed in Figure 16.40 are calibrated reconstructions,
  not verbatim workbook values. They preserve the printed ratings and the
  ranking implied by an independent Sagarin-method replica, but they can shift
  individual probabilities by a few percentage points relative to the
  textbook's @RISK run.
- Monte Carlo probabilities for rare events (for example, a low seed reaching
  the Final Four) need enough simulations to stabilize; `nsim=5_000` is the
  example default.
