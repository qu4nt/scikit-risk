# Selling Condos at Blackstone Development (textbook §16.9)

This reference example implements the **Marketing and Selling Condos** case
from:

> S. Christian Albright, Wayne L. Winston, and Christopher J. Zappe (2010),
> *Data Analysis and Decision Making with Microsoft Excel*, 4th edition,
> South-Western/Cengage Learning. Example 16.9, "Marketing and Selling Condos,"
> §16.4.2, p. 1030; Poisson demand figure, simulation model and output
> histograms in Figures 16.34–16.38, pp. 1031–1034 (workbook
> `Selling Condos.xlsx`).

The tracking issue cites p. 817 / §16.9; the 4th edition used here places
Example 16.9 on p. 1030 (the 6th edition prints the same case in Chapter 16.4).

## Model

Blackstone Development has **120 high-end condos** to sell at $300,000 each.
Blackstone hired Pletcher Marketing to market and sell them:

- Pletcher receives a **10% commission ($30,000) per condo sold**.
- Pletcher pays **$800 per unsold condo per month** in marketing and
  maintenance costs, based on the number still unsold at the end of each month.
- Pletcher receives a **$200,000 bonus at the end of year 1** if at least half
  (60) of the condos have been sold by month 12.
- Pletcher receives an **extra $500,000 bonus at the end of year 2** if all 120
  condos have been sold by month 24.
- Monthly demand is modeled as independent **Poisson(5)** draws. Monthly sales
  are the minimum of demand and the condos remaining; the model runs for **40
  months**, after which essentially all condos have been sold.
- Cash flows are discounted monthly at **0.8%** to calculate NPV. Following the
  textbook spreadsheet, monthly net cash flows—including bonuses—are recorded
  only for months that begin with unsold condos; the `total_bonus` output still
  records any bonus earned even if the condos sold out before the bonus month.

For month `m`, let `D_m ~ Poisson(5)` be demand, `R_m` the condos remaining
after month `m`, and `S_m = min(remaining before month m, D_m)` the condos
sold:

```text
R_0 = 120
S_m = min(R_(m-1), D_m)
R_m = R_(m-1) - S_m
maintenance_m = 800 * R_m
commission_m = 30,000 * S_m
year1_bonus = 200,000   if sum(S_1 .. S_12) >= 60, else 0
year2_bonus = 500,000   if sum(S_1 .. S_24) = 120, else 0
cash_flow_m = commission_m - maintenance_m + bonus_m
NPV = sum(cash_flow_m / (1.008 ** m) for m in 1..40)
```

Three outputs are reported:

- `months_to_sell_out` — number of months with condos still available;
- `total_bonus` — `year1_bonus + year2_bonus` (values 0, $200k, $500k or $700k);
- `npv` — discounted operating cash flows plus discounted bonuses.

## scikit-risk implementation

The example uses the declarative v2 `Model` API:

- Contract inputs and the Poisson demand parameter are `Model` inputs.
- Safe formula nodes compute `commission_per_sale` and
  `year1_sales_threshold`.
- The rowwise `monthly_demands` operation uses a deterministic per-observation
  RNG to draw Poisson demand for each month.
- The rowwise `condo_path` operation applies the inventory, maintenance,
  commission and all-or-nothing bonus rules to one simulated path.
- Output formulas compute `total_bonus` and `npv`; `months_to_sell_out` is the
  third output.
- The example validates shapes, dtypes, finite values, allowed bonus values,
  formula relationships and scenario-path structure.
- Results expose lower-tail risk metrics, target probabilities, and a
  three-panel headless summary plot.

Run it headless (no files are written without an explicit output directory):

```bash
uv run python examples/selling_condos.py
uv run python examples/selling_condos.py --seed 42 --nsim 5000
uv run python examples/selling_condos.py --output-dir out/condos
```

The Python entry points are `build_model`, `run_example`,
`run_deterministic_case`, and `validate_result`:

```python
from examples.selling_condos import (
    build_model,
    run_deterministic_case,
    run_example,
)

deterministic = run_deterministic_case()
print(deterministic["npv"])

result = run_example(seed=42, nsim=5_000)
risk = result.risk_metrics(
    nodes=["npv"],
    confidence_levels=(0.95,),
    tail="lower",
)["npv"]
print(result["npv"].mean(), risk.var_at(0.95))
print(result.probability_of_target("total_bonus", 700_000.0))
```

## Expected results and interpretation

The textbook's deterministic model sells exactly five condos per month, so
Pletcher sells out in **24 months**, collects both bonuses ($700,000), and
realizes an **NPV of about $2,824,333**.

With Poisson demand, the 4th-edition @RISK run (1,000 iterations) reports:

- **Months to sell out:** 24 is the most likely outcome, with observed samples
  ranging from 17 to 32 months.
- **Total bonus:** four possible outcomes (0, $200k, $500k, $700k); receiving
  both bonuses has probability about **0.38** (about 0.40 in the 6th edition),
  and the mean total bonus is about $364,000.
- **NPV:** mean about **$2.39 million**, below the deterministic benchmark;
  the histogram has three peaks corresponding to the bonus regimes, and the
  5th/95th percentile markers are roughly $1.97M and $2.88M.

The key insight is the **flaw of averages**: using the expected sales pace in a
deterministic model overstates Pletcher's expected NPV because it assumes both
all-or-nothing bonuses are earned. Uncertain sales timing makes missing one or
both bonuses likely and adds maintenance costs for slower sales. Exact
simulated figures vary with seed and `nsim`; with a fixed seed the example is
reproducible and exposes the full distributions, lower-tail risk and bonus
outcome probabilities.

## Assumptions and limitations

- Monthly demands are independent Poisson draws with constant mean 5; the model
  ignores seasonality, correlation, and demand response to price.
- The horizon is 40 months; paths are stopped at that horizon, though the
  probability of remaining unsold condos is negligible at the textbook inputs.
- Contract terms, commission rate, maintenance cost, bonus thresholds and the
  monthly discount rate are constant over the horizon.
- The bonus payment and cash-flow conventions follow the textbook workbook;
  in particular, monthly cash flows are recorded only while condos remain at
  the start of the month, which affects NPV when sellout occurs before a bonus
  month.
- Monte Carlo means and tail quantiles depend on `nsim`; `nsim=5_000` is the
  example default.
