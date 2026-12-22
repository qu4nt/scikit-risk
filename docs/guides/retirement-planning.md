# Investing for Retirement (textbook §16.6)

This reference example implements **Investing for Retirement**, the Monte Carlo
retirement-savings case from:

> S. Christian Albright, Wayne L. Winston, and Christopher J. Zappe (2010),
> *Data Analysis and Decision Making with Microsoft Excel*, 4th edition,
> South-Western/Cengage Learning. Example 16.6, "Investing for Retirement,"
> §16.3.3, p. 1014; historical data and model in Figures 16.19–16.20,
> pp. 1015–1016; simulation discussion on pp. 1017–1018 (workbook
> `Retirement Planning.xlsx`).

The tracking issue cites p. 804; the 4th edition used for the data and figures
places Example 16.6 on p. 1014 (earlier editions also present this case as
Example 11.7). The complete historical data table from the workbook is embedded
in [`examples/retirement_planning.py`](https://github.com/qu4nt/scikit-risk/blob/main/examples/retirement_planning.py)
so the example is self-contained and reproducible.

## Model

Sally Evans invests **$1,000 at the beginning of each of 40 years** in fixed
portfolio weights of T-bills, T-bonds and stocks. This implementation follows
the textbook's assumptions:

- The weights are non-negative and sum to one; the entire accumulated balance
  is rebalanced to those weights each year.
- Each future year independently draws one historical year from 1946–2007 as a
  scenario. A scenario carries that year's T-bill return, T-bond return, stock
  return, and inflation rate.
- Historical scenarios are drawn with replacement using damped weights. With
  damping factor `d = 0.98`, the 2007 scenario has weight `1` and an earlier
  year `y` has weight `d ** (2007 - y)`. The probabilities are
  `p_y = d ** (2007 - y) / sum(d ** (2007 - k) for k in 1946..2007)`; the
  weights sum to `35.7115`.
- There are no taxes, fees, or transaction costs. Contributions are fixed in
  nominal dollars, and final cash is deflated by accumulated inflation to
  report it in today's dollars.

For a simulated path, let `g_t` be the portfolio growth factor in future year
`t` and `pi_t` the inflation rate drawn for that year:

```text
g_t = 1 + w_bill * r_bill_t + w_bond * r_bond_t + w_stock * r_stock_t

B_0 = 0,    B_t = (B_(t-1) + 1000) * g_t    for t = 1, ..., 40

D_0 = 1,    D_t = D_(t-1) / (1 + pi_t)

final cash (today's dollars) = B_40 * D_40
```

## scikit-risk implementation

The example uses the declarative v2 `Model` API:

- Historical returns, inflation rates, input assumptions, and portfolio weights
  are `Model` inputs.
- The rowwise `scenario_years` operation uses a deterministic per-observation
  RNG to draw the independent historical scenario years from the damped
  empirical distribution.
- Rowwise `nominal_cash` and `final_deflator` operations implement the
  bookkeeping; the safe formula `total_contributions` computes total
  contributions, and the output formula `final_cash_today` multiplies nominal
  cash by the cumulative deflator.
- The example validates node shapes, finiteness, deflator and nominal-cash
  positivity, scenario-year bounds, and the output formula.
- Results expose the risk-analytics and visualization APIs, including lower-tail
  VaR/CVaR (`tail="lower"`), target probabilities, and headless histograms.

Run it headless (no files are written without an explicit output directory):

```bash
uv run python examples/retirement_planning.py
uv run python examples/retirement_planning.py --seed 42 --nsim 5000
uv run python examples/retirement_planning.py --compare-strategies
uv run python examples/retirement_planning.py --output-dir out/retirement
```

The Python entry points are `build_model`, `run_example`, and
`run_strategy_comparison`:

```python
from examples.retirement_planning import (
    build_model,
    run_example,
    run_strategy_comparison,
)

result = run_example(seed=42, nsim=5_000)
final_cash = result["final_cash_today"]
risk = result.risk_metrics(
    nodes=["final_cash_today"],
    confidence_levels=(0.95,),
    tail="lower",
)["final_cash_today"]
print(final_cash.mean(), risk.var_at(0.95))

comparison = run_strategy_comparison(seed=42, nsim=5_000)
print(comparison.summary_table())
print(comparison.risk_table())
print(comparison.target_probability_table())
```

`run_strategy_comparison` runs the textbook's three weight sets through
`Model.run_scenarios` with common random numbers and reports their mean,
median, 5th/95th percentiles, lower-tail VaR/CVaR, and the probability of
ending with at least the $40,000 contributed.

## Expected results and interpretation

The textbook runs three weight sets and reports the following @RISK summary
results (1,000 iterations, USD in today's dollars):

| Strategy (T-bills / T-bonds / stocks) | Mean | Median | 5th percentile | 95th percentile |
| --- | ---: | ---: | ---: | ---: |
| 10% / 10% / 80% | $153,132 | $124,095 | $40,501 | $358,603 |
| 20% / 20% / 60% | $104,836 | $90,869 | $37,854 | $216,871 |
| 30% / 30% / 40% | $72,080 | $66,265 | $33,291 | $130,838 |

The stock-heavy portfolio has the highest mean and the best 5th percentile
(traditionally called VaR 5% in the textbook), but its distribution is strongly
right-skewed and variable: the textbook reports a minimum of about $12,500 and
a standard deviation of about $113,000 for the 80% stock strategy. The 5th
percentile is only slightly above the $40,000 total contributed, which is why
the textbook encourages exploring alternative weights and shorter horizons.

The textbook also discusses investing entirely in stocks (Problem 13): it
raises the mean further (about $224,000) and slightly improves the 5th
percentile (about $41,000), but increases dispersion substantially (standard
deviation about $216,000 and a minimum near $10,000). The main insight is the
risk-return trade-off: heavier stock allocations improve expected real wealth
over long horizons, while downside outcomes remain material.

Exact simulated figures vary with seed and `nsim`. The implementation should
reproduce the qualitative ranking—higher stock weight gives higher mean and
generally better lower-tail outcomes at the 40-year horizon—while the
`--compare-strategies` table makes the comparison reproducible for any chosen
seed and sample size.

## Assumptions and limitations

- The scenario bootstrap treats historical years as equally exchangeable draws
  apart from the damping weights; serial correlation, regime changes, and
  parameter estimation uncertainty are not modeled.
- The damping factor controls how strongly recent years dominate. The textbook
  notes that choosing it is a modeling judgment.
- The example assumes annual rebalancing to fixed weights and ignores taxes,
  fees, inflation-indexed contributions, and liquidity constraints.
- Monte Carlo tail estimates, especially the 5th percentile and CVaR, require
  enough simulations to be stable; `nsim=5_000` is the example default.
