# Chapter 8: Risk and stoplight analysis

Expected profit is not enough to answer Maya's question. A strategy with a higher average profit can still have a meaningful chance of losing money or failing a lender's target. Risk analytics turns the simulated profit distribution into the numbers a decision-maker actually needs: downside thresholds, average shortfall beyond those thresholds, probabilities of meeting targets and explicit warning bands.

This chapter uses the fitted correlated model from chapter 7 and computes **lower-tail** risk metrics for `total_profit`: 90% and 95% VaR/CVaR, probability of profit, target probabilities, exceedance probabilities and Red/Yellow/Green stoplight bands. It also explains how the Workbench Results dashboard presents risk and stoplight tables, including the current upper-tail display convention.

## What you will build

The model structure and parameters stay exactly as in chapter 7 (31 nodes, 35 edges, fitted Normal demand, correlations, Latin Hypercube with `nsim=4096` and seed `42`). You will:

- compute lower-tail risk metrics for `total_profit` at confidence levels `0.90` and `0.95` using `result.risk_metrics(...)`;
- compute `P(total_profit > 0)`, `P(total_profit >= 2,000 USD)`, and exceedance probabilities at thresholds `0`, `1,000`, `2,000` and `3,000` USD;
- define lower-tail stoplight thresholds `(0, 2,000)` USD and report the Red/Yellow/Green band probabilities; and
- compare the interpretation of mean, median, VaR, CVaR, target probability and stoplight bands, and understand their sampling limitations.

The checkpoint model hash is `024bb0661d3f7e98719f34de8ffd70b901bb3d630328e71e7dc1704e308e9aaf`. The chapter adds no structural model changes; only the metadata assumptions record the risk conventions and stoplight thresholds.

## Learning goals

By the end of this chapter you will be able to:

- define lower-tail empirical VaR and CVaR for a profit output and explain why signs are easy to misread;
- distinguish a quantile threshold from an expected shortfall and from the probability of falling below a threshold;
- compute probability of profit, probability of meeting a target and exceedance curves with the public `SimulationResult` API;
- construct and read lower-tail stoplight bands with explicit thresholds;
- explain how risk metrics depend on the simulation sample, fitted model, correlations and tail confidence level; and
- use the Workbench Results dashboard for direct inspection while documenting its current upper-tail risk display and Python hybrid needs for lower-tail profit bands.

## Theory in context

### Setting the direction: profit versus loss

scikit-risk never silently sign-flips an output. You choose the adverse tail: `tail="lower"` treats small values as bad (profits, revenue), while `tail="upper"` treats large values as bad (costs, losses). For `total_profit`, the chapter uses the lower tail. Let \\(X\\) be monthly total profit with CDF \\(F\\). At confidence level \\(c \\in (0,1)\\) and lower-tail direction:

\\\[ \\operatorname{VaR}^{\\mathrm{low}}\_c(X) = F^{-1}(1-c), \\qquad \\operatorname{CVaR}^{\\mathrm{low}}\_c(X) = \\frac{1}{1-c}\\int\_0^{1-c} F^{-1}(u)\\,du \\\]

In words:

- **VaR at 95% lower tail** is the 5th percentile of profit: 5% of simulated months are at or below this value.
- **CVaR at 95% lower tail** is the average profit across the worst 5% tail, integrating the empirical quantile function exactly (including fractional boundary mass for discrete ties). It is always at least as adverse as VaR (for profit, \\(\\operatorname{CVaR}^{\\mathrm{low}} \\le \\operatorname{VaR}^{\\mathrm{low}}\\)).
- Both values are reported in profit units. A negative value is a loss. If you want positive loss magnitudes, define \\(L=-X\\) and compute upper-tail risk on \\(L\\); the guide and API never hide the sign convention.

For the chapter checkpoint:

- 90% lower-tail VaR is `264.17 USD`; CVaR is `-264.78 USD`. This means 10% of simulated months have total profit at or below about 264 USD, and the average across that worst 10% is about a 265 USD loss.
- 95% lower-tail VaR is `-156.92 USD`; CVaR is `-596.04 USD`. This means 5% of simulated months lose more than about 157 USD, and the average loss in that worst 5% is about 596 USD.

See [VaR and CVaR theory](<https://qu4nt.github.io/scikit-risk/dev/theory/var-cvar.html>) for the formal definitions, coherence properties (CVaR/expected shortfall is coherent under standard conditions; VaR is not subadditive in general) and references (Jorion, 2007; McNeil, Frey & Embrechts, 2015; Artzner et al., 1999).

### Probability of profit, targets and exceedance

Quantiles describe the shape of the tail; probabilities answer threshold questions:

- **Probability of profit** is \\(P(X\>0)\\) by default (`inclusive=False`). The checkpoint reports `93.3%`: about 6.7% of simulated months have negative or zero total profit. Notice this is a *probability*, not a magnitude; a 6.7% chance of a small loss and a 6.7% chance of ruin would produce the same number.
- **Probability of target** is \\(P(X\\ge t)\\) by default (`inclusive=True`). For a 2,000 USD monthly target the checkpoint reports `53.2%`.
- **Exceedance** at thresholds `0`, `1,000`, `2,000` and `3,000` USD gives `P(X>t)` = `93.3%`, `76.0%`, `53.2%` and `31.2%`. Exceedance is non-increasing in the threshold. Boundary equality is rare for continuous profit except at zero or exact target values created by discrete festival outcomes; always state whether the comparison is strict or inclusive.

The API functions are `result.probability_of_profit(node)`, `result.probability_of_target(node, target)` and `result.exceedance_probability(node, thresholds)`. The module-level helpers `risk_metrics` / `stoplight_table` in `skrisk.analytics` expose the same calculations outside a simulation result.

### Stoplight bands

A **stoplight** partitions an output distribution into ordered probability bands using thresholds \\(t\_1 \< \\cdots \< t\_n\\):

\\\[ (-\\infty, t\_1\],\\quad (t\_1, t\_2\],\\quad \\ldots,\\quad (t\_n, \\infty) \\\]

Boundary values fall into the lower band. For an **upper tail** (large values bad), the default labels are `Green` below the first threshold, `Yellow` in the middle and `Red` above the last threshold. For a **lower tail** (small values bad), the labels reverse: `Red` below the first threshold, `Yellow` in the middle and `Green` above the last threshold.

The chapter uses lower-tail thresholds `(0, 2,000)` USD for `total_profit`:

| Band | Profit range | Probability | Count of 4,096 |
| --- | --- | ---: | ---: |
| Red | `total_profit <= 0` | 6.7% | 273 |
| Yellow | `0 < total_profit <= 2,000` | 40.1% | 1,642 |
| Green | `total_profit > 2,000` | 53.2% | 2,181 |

The bands sum to 100% of valid observations. Each band is a probability statement about the model, not a statistical confidence interval and not a guarantee that boundary outcomes cannot occur. Choosing thresholds is a business/governance decision: `0` separates loss from profit, while `2,000` encodes a minimum acceptable monthly result. The thresholds must be declared and justified before looking at the favorable band, and the band labels must match the tail direction.

### Assumptions, precision and limitations

- **Empirical tails depend on sample size.** With `nsim=4,096`, the worst 5% tail contains about 205 observations and the worst 10% about 410. That is adequate for a rough 90/95% summary in this teaching model, but 99% or 99.9% tails would have only \~41 or \~4 observations and would be very noisy. Increase `nsim` and/or examine variability across seeds before making extreme-tail claims.
- **CVaR does not extrapolate.** Empirical CVaR averages the simulated values in the tail; it cannot invent outcomes beyond the observed support. A parametric tail model or much larger simulation is needed for rare-event extrapolation.
- **Model risk dominates tail risk.** These numbers depend on the fitted demand truncation, Binomial rainy days, correlated inputs, row-wise festival competition and triangular costs. If the model's assumptions are wrong, a precise simulation gives a precise wrong answer. Chapter 7 showed the demand distribution is calibrated on one holdout; that does not validate every node.
- **Correlation matters in the tail.** Chapter 5's negative demand/rain correlation and positive rainy/spoilage correlation change joint bad months. Marginal risk metrics computed from a model without those correlations can understate joint downside risk even when means are similar.
- **VaR is not a maximum loss.** VaR is a quantile; losses can be much larger than VaR (as CVaR makes visible). VaR can also fail subadditivity, so adding or splitting projects requires simulating their joint distribution.
- **Threshold direction matters.** Workbench/API callers must select `tail="lower"` for profit risk or `tail="upper"` for cost risk. Using the wrong tail silently inverts the interpretation of VaR and stoplight colors.
- **One-month horizon.** The model estimates one month's operating profit. It does not model cash reserves, multi-month ruin, financing costs or path-dependent survival.

## Change the model, node by node

No nodes, edges, distributions, formulas, correlations or settings change in this chapter. The model remains the fitted chapter 7 model with 31 nodes and 35 edges; the chapter adds metadata assumptions documenting lower-tail risk conventions and stoplight thresholds so reports and manifests carry the analysis choices alongside the model.

### Full DAG

![Riverbend Coffee chapter 8 DAG unchanged from chapter 7, used for risk and stoplight analysis](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-08-risk.svg>)

*Figure 8.1 — The risk chapter reuses the fitted 31-node model. Risk analysis is a post-processing and decision layer over the same simulated profit distribution.*

### Diff from chapter 7

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml --compact
```

![Diff-highlighted DAG from chapter 7 to chapter 8 showing zero changed nodes and edges](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-08-risk-diff.svg>)

*Figure 8.2 — The diff view reports 31 unchanged nodes, 35 unchanged edges, zero added/removed/changed nodes and edges. Only model metadata descriptions and assumptions change to document the risk analysis.*

Terminal header and diff summary:

```
Model DAG: Riverbend Coffee: second cart and festival contract
31 nodes · 35 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (0): (none)
  Removed nodes (0): (none)
  Changed nodes (0): (none)
  Unchanged nodes (31): ...
  Added edges (0): (none)
  Removed edges (0): (none)
  Changed edges (0): (none)
  Unchanged edges (35): ...
```

The complete diff is [`dag-step-08-risk-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-08-risk-diff.txt>) and the full graph is [`dag-step-08-risk.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-08-risk.txt>).

### YAML change

The checkpoint YAML adds risk assumptions to metadata and keeps the model parameters from chapter 7. The risk thresholds are analysis configuration, not new model nodes; the Python checkpoint passes them to `risk_metrics`, `stoplight` and `run_declared_scenarios` (chapter 10). For example, the checkpoint uses:

```
risk = result.risk_metrics(
    nodes=["monthly_profit", "total_profit"],
    confidence_levels=(0.90, 0.95),
    tail="lower",
)
```

and:

```
stoplight = result.stoplight(
    "total_profit",
    (0.0, 2_000.0),
    tail="lower",
)
```

Keeping thresholds explicit in analysis code/report configuration avoids hiding the decision convention inside the model graph.

## Build it in Python

Start from the chapter 7 fitted model and run it with the default Latin Hypercube settings (`nsim=4096`, seed `42`). Then compute lower-tail risk:

```
from skrisk import load_model

model = load_model(
    "examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml"
)
result = model.run()

risk = result.risk_metrics(
    nodes=["monthly_profit", "total_profit"],
    confidence_levels=(0.90, 0.95),
    tail="lower",
)
total_risk = risk["total_profit"]

print(total_risk.var_at(0.90), total_risk.cvar_at(0.90))
print(total_risk.var_at(0.95), total_risk.cvar_at(0.95))
print(result.probability_of_profit("total_profit"))
print(result.probability_of_target("total_profit", 2_000.0))
```

`risk_metrics` returns a `RiskMetricsResult` mapping node names to `NodeRiskMetrics`; each node exposes `mean`, `std`, `var_at(level)`, `cvar_at(level)`, `var_95`, `cvar_95` and `to_dict()`. The checkpoint asserts the ordering relationships:

```
cvar95 <= var95 <= median(profit)
cvar90 <= var90
```

and verifies that `probability_of_profit` matches `(result["total_profit"] > 0).mean()` exactly.

Compute exceedance probabilities and stoplight bands:

```
thresholds = (0.0, 1_000.0, 2_000.0, 3_000.0)
exceedance = result.exceedance_probability("total_profit", thresholds)
assert all(b <= a for a, b in zip(exceedance, exceedance[1:]))

stoplight = result.stoplight(
    "total_profit",
    (0.0, 2_000.0),
    tail="lower",
)
for band in stoplight["total_profit"]:
    print(band.band, band.lower, band.upper, band.probability, band.count)
assert sum(band.probability for band in stoplight["total_profit"]) == 1.0
```

Key behaviors to note:

- `risk_metrics` uses linear empirical quantiles for VaR and exact fractional boundary integration for CVaR, so results are deterministic for a fixed sample even with ties.
- `stoplight` returns a `StoplightResult` with `StoplightBand` records; its `to_dataframe()` includes lower/upper thresholds, probabilities, percentages, counts and valid counts.
- Exceedance uses strict `>` by default; `probability_of_target` uses inclusive `>=` by default. The API accepts both fractions and percentages for confidence levels and normalizes them.
- You can compute risk for `monthly_profit` (cart only) alongside `total_profit` (cart plus festival) to see how the festival contract shifts the tail.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-08-risk.py
```

Expected output:

```
Nodes: 31
Total profit mean: 2,060.41 std: 1,309.17
Lower-tail 90% VaR: 264.17 CVaR: -264.78
Lower-tail 95% VaR: -156.92 CVaR: -596.04
Probability of profit: 93.3%
Probability of total profit >= 2,000 USD: 53.2%
Exceedance: P(total_profit > 0)=93.3%, P(total_profit > 1,000)=76.0%, P(total_profit > 2,000)=53.2%, P(total_profit > 3,000)=31.2%
Stoplight bands:
  Red: 6.7% (273 of 4096 observations)
  Yellow: 40.1% (1642 of 4096 observations)
  Green: 53.2% (2181 of 4096 observations)
Model hash: 024bb0661d3f7e98719f34de8ffd70b901bb3d630328e71e7dc1704e308e9aaf
```

The complete script is [`step-08-risk.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-08-risk.py>).

## Build it from YAML and the CLI

Validate and run the chapter checkpoint from the CLI:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml \
  --output /tmp/riverbend-step-08 --seed 42 --nsim 4096 --sampler latin_hypercube
```

`skrisk run` writes `manifest.json`, `results.json`, `summary.csv` and `samples.csv` to the explicit output directory. In this version there is no standalone `skrisk risk` subcommand for lower-tail VaR/CVaR/stoplight tables; use the Python API shown above, the Workbench Results dashboard for direct upper-tail inspection, or a report/export workflow that calls the analytics service. For reproducible lower-tail tables, the checkpoint script is the authoritative CLI-equivalent calculation:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-08-risk.py
```

The manifest records the exact model hash, seed, sampler, `nsim` and result checksum so a saved run can be reopened and analyzed later.

## Build it in the Workbench

### Run or open the chapter 8 model

1. On the **Model** page, open `examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml` in **Model path** and click **Open model**. Confirm the validation panel shows `Valid model` with 31 nodes.
2. On the **Run** page, set:
3. **Model path** to the checkpoint path;
4. **Output directory** to `runs/step-08`;
5. **Seed** `42`, **Simulations** `4096`, **Sampler** `Latin Hypercube`, **Chunk size** `256` (or another positive chunk size).
6. Click **Run simulation**, wait for completion, then click **Open results dashboard** (or open `runs/step-08` later from **Saved runs** on the **Results** page).
7. In **Dashboard controls**, choose **Output** = `total_profit` so the distribution chart and convergence view focus on total profit, and optionally set **Distribution chart** to `Histogram` or `CDF`.

### Inspect the risk and stoplight tables

Scroll to **Risk metrics and stoplight**. The dashboard shows:

- a risk table with columns **Output**, **Tail**, **Mean**, **Std**, **VaR** and **CVaR**;
- a **Stoplight thresholds** line and a **Stoplight** table with columns **Output**, **Tail**, **Band**, **Lower**, **Upper**, **Probability** and **%**;
- below that, the **Sensitivity drivers and tornado** tables.

![Workbench Results dashboard risk metrics and stoplight tables for the chapter 8 run](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-risk-step-08.png>)

*Figure 8.3 — The Workbench Results dashboard after opening the chapter 8 run. The risk table shows upper-tail (`Tail = upper`) metrics for the selected outputs and stoplight thresholds default to the selected output's 25th/75th percentiles (`1045.08` and `3205.69` USD for `total_profit`). Enter custom comma-separated thresholds in **Stoplight thresholds** to recompute the band table; the dashboard's current display convention is upper-tail, not the lower-tail profit bands reported by the Python checkpoint.*

> [!NOTE]
>
> **Workbench path and hybrid boundary**
>
> The Results dashboard directly displays summary/risk/stoplight tables, convergence charts, distribution charts and local sensitivity/tornado tables. In this build the dashboard builds risk and stoplight tables with `tail="upper"` and defaults stoplight thresholds to the selected output's 25th/75th percentiles; there is no tail-direction selector. To reproduce the chapter's lower-tail 90%/95% VaR/CVaR, `P(total_profit > 0)`, target probability and lower-tail `(0, 2000)` stoplight bands, run the Python checkpoint (or call `result.risk_metrics(..., tail="lower")` / `result.stoplight(..., tail="lower")` in Python) and compare/export those tables. This is a documented Workbench inspection/analysis boundary, not a missing model feature; the dashboard remains useful for quickly inspecting the run's upper-tail metrics and saved-run provenance.

If you want to explore the Workbench stoplight interactively, enter thresholds such as `0, 2000` in **Stoplight thresholds (comma-separated, optional)** and inspect the resulting probabilities. Remember the upper-tail color direction: with `tail="upper"`, `Green` is below the first threshold, `Yellow` between and `Red` above the last, which is appropriate for cost or loss outputs but opposite to the lower-tail profit interpretation. Do not relabel risk bands in a report without stating the tail direction.

## Run it and interpret the result

The chapter's simulation results are summarized below. The profit distribution is slightly left-skewed and heavy in both tails because festival outcomes add a win/loss component on top of cart operating profit:

| Metric | Value | Interpretation |
| --- | ---: | --- |
| Mean total profit | 2,060.41 USD | Expected monthly profit across all simulated months |
| Standard deviation | 1,309.17 USD | Wide month-to-month variation, comparable to the mean |
| Median total profit | 2,192.25 USD | Typical month is above the mean; lower tail pulls mean down |
| Lower-tail VaR 90% | 264.17 USD | 10th percentile of profit |
| Lower-tail CVaR 90% | \-264.78 USD | Average profit in the worst 10% |
| Lower-tail VaR 95% | \-156.92 USD | 5th percentile of profit |
| Lower-tail CVaR 95% | \-596.04 USD | Average profit in the worst 5% |
| Probability of profit | 93.3% | `P(total_profit > 0)` |
| Probability of target | 53.2% | `P(total_profit >= 2,000)` |
| Exceedance at 0 / 1,000 / 2,000 / 3,000 USD | 93.3% / 76.0% / 53.2% / 31.2% | Strict exceedance curve, non-increasing |
| Stoplight Red / Yellow / Green | 6.7% / 40.1% / 53.2% | Lower-tail bands at thresholds 0 and 2,000 USD |

The histogram visualizes the center, spread and both tails of the chapter 8 simulation:

![Histogram of simulated total monthly profit with mean, median and 5th/95th percentile markers](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-08-profit-histogram.png>)

*Figure 8.4 — Simulated `total_profit` for chapter 8 (`nsim=4096`, Latin Hypercube, seed 42). The dashed mean is 2,060 USD, the dotted median is 2,192 USD, and the dash-dot markers show the 5th and 95th percentiles (-156.9 and 3,887.1 USD). The left tail contains the loss outcomes summarized by lower-tail VaR/CVaR and the stoplight Red band.*

Reading the numbers together:

- The mean (`2,060`) is noticeably below the median (`2,192`) because the left tail is heavier than the right in this sample; the festival contract has outcomes where the prep cost is paid but the quote loses, while wins add a bounded contribution. A single “average profit” number hides that asymmetry.
- `P(profit) = 93.3%` and Red band `6.7%` are complementary because the Red threshold is `0` and probability of profit is strict `> 0`; equality at zero does not occur in this continuous-demand sample. Always check strict versus inclusive definitions when percentages do not add exactly in other models.
- The 95% CVaR (`-596.04`) is much worse than the 95% VaR (`-156.92`). A report that mentions only VaR would understate the severity of the worst 5% tail.
- The 90% CVaR (`-264.78`) is worse than the 90% VaR (`264.17`), illustrating the same tail-averaging effect at a less extreme cutoff.
- Target probability (`53.2%`) is close to the probability of exceeding 2,000 USD (`53.2%`) because the target uses inclusive `>=` and exceedance uses strict `>`; they coincide here to reported precision.
- Stoplight bands translate those probabilities into governance language, but the thresholds are chosen policy limits. Changing the Yellow/Green boundary from 2,000 to 1,000 USD redistributes probability between bands without changing the underlying simulation.

### Interpretation checklist

- Verify `tail="lower"`, confidence levels `0.90/0.95` and the sign convention (negative profit values are losses).
- Check VaR90/CVaR90 (`264.17/-264.78`) and VaR95/CVaR95 (`-156.92/-596.04`), confirming CVaR is never less adverse than VaR.
- Check probability of profit (`93.3%`), target probability (`53.2%`) and monotone exceedance probabilities (`93.3/76.0/53.2/31.2%`).
- Confirm lower-tail stoplight thresholds `(0, 2,000)` map Red/Yellow/Green to `6.7%/40.1%/53.2%` and sum to 100%.
- Check tail sample counts and whether the decision depends on a rare tail; do not call VaR a maximum loss or a stoplight band a confidence interval.
- Compare the Workbench dashboard's upper-tail display/default-quartile thresholds with the Python lower-tail outputs and do not mix their labels.

> [!WARNING]
>
> **Pitfall: misreading VaR or tail direction**
>
> Negative lower-tail profit VaR is not an error: it says 5% of months lose at least about 157 USD. Meanwhile `CVaR` is not another quantile—it is the average beyond the quantile and is more negative than VaR for this profit distribution. If you switch to `tail="upper"` without changing the story, you will report the 95th percentile of profit (about 3,887 USD) as if it were a downside risk number, and stoplight colors will invert. State the output, tail, confidence level, threshold units and strict/inclusive rule every time you report a risk metric.

## Checkpoint

**Python checkpoint**: [`step-08-risk.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-08-risk.py>)  
**Portable YAML checkpoint**: [`step-08-risk.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-08-risk.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-08-risk-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-08-risk-diff.txt>)  
**Chart / Workbench**: [profit histogram](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-08-profit-histogram.png>) · [Workbench risk dashboard screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-risk-step-08.png>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 31 / 35 |
| Default sampler / nsim | `latin_hypercube` / `4096` |
| Mean / std total profit | 2,060.41 / 1,309.17 USD |
| Lower-tail VaR 90% / CVaR 90% | 264.17 / -264.78 USD |
| Lower-tail VaR 95% / CVaR 95% | \-156.92 / -596.04 USD |
| Probability of profit | 93.3% |
| Probability total profit \>= 2,000 USD | 53.2% |
| Exceedance (\>0, \>1k, \>2k, \>3k) | 93.3% / 76.0% / 53.2% / 31.2% |
| Lower-tail stoplight Red / Yellow / Green | 6.7% / 40.1% / 53.2% |
| Model hash | `024bb0661d3f7e98719f34de8ffd70b901bb3d630328e71e7dc1704e308e9aaf` |
| Result checksum | Linux reference `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. The result checksum shown here was recorded on the Linux reference environment; vectorized floating-point results can differ in the last bits across operating systems or math libraries. On your own machine compare Python and YAML checkpoints with each other (and repeated runs) and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-08-risk.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml --compact
```

## Common pitfalls

Common misinterpretations and recovery:

- **Wrong tail direction.** Using `tail="upper"` for profit reports the 95th percentile as “VaR” and reverses stoplight colors. Always pair a profit output with `tail="lower"` (or sign-flip to loss explicitly).
- **Reporting VaR without CVaR or probability.** A quantile alone hides the average severity beyond it and the chance of crossing a policy limit. Report VaR, CVaR, target/profit probabilities and stoplight bands together with the model assumptions.
- **Reading negative VaR as a bug.** For profitable-but-risky distributions, the lower tail can cross zero; a negative 95% VaR means a real loss threshold.
- **Treating stoplight thresholds as statistical confidence levels.** The thresholds are business limits; the probabilities depend on the simulation sample and model. Changing thresholds does not change the underlying risk.
- **Ignoring tail sample size.** With a few thousand simulations, 5% tail estimates are noisy and 1% tails are very noisy. Compare seeds or increase `nsim` before relying on a tail number for a high-stakes decision.
- **Ignoring model/parameter uncertainty.** Risk metrics computed from fixed fitted parameters do not include uncertainty in the fitted distribution or in assumptions such as correlations, festival competitor bid shapes or truncation. Treat them as conditional on the model.
- **Pooling dependent observations as if independent.** The summary assumes exchangeable draws for its uncertainty diagnostics; correlated inputs and row-wise RNG are handled inside the model, but you should not reuse one sample as repeated independent backtests.
- **Using the Workbench dashboard's upper-tail table as the chapter result.** The dashboard displays upper-tail metrics in this build; use Python `risk_metrics(..., tail="lower")` and `stoplight(..., tail="lower")` for the chapter's lower-tail numbers.

## Exercises and further reading

1. **Stress the tail sample.** Run the chapter model with `nsim=512`, `2048` and `8192` (seed 42) and print 90%/95% VaR and CVaR. How much do the tail estimates move? Repeat with seeds 40-44 to see seed sensitivity.
2. **Change the policy thresholds.** Keep the lower-tail stoplight but use thresholds `(0, 1000)` and `(0, 2500)` USD. Recompute the band probabilities. Which threshold better matches Maya's cash-flow needs?
3. **Compare cart-only and total profit.** Run risk metrics for `monthly_profit` and `total_profit` with `tail="lower"`. How do the festival contract and its prep cost affect the lower tail and median?
4. **Compute loss-space risk.** Construct `loss = -result["total_profit"]` and compute upper-tail 95% VaR/CVaR with the module-level `risk_metrics` helper. Verify the relationship between profit lower-tail and loss upper-tail numbers.
5. **Inspect the Workbench dashboard.** Open `runs/step-08` in the Workbench and compare the upper-tail table/thresholds with custom thresholds. Then export or call the Python risk API and explain why the bands differ.
6. **Test a wrong-tail mistake.** Compute `risk_metrics(...,    tail="upper")` for `total_profit` and explain how a reader could be misled if the tail label were dropped from a report.

Further reading:

- [VaR and CVaR theory](<https://qu4nt.github.io/scikit-risk/dev/theory/var-cvar.html>)
- [Risk metrics guide](<https://qu4nt.github.io/scikit-risk/dev/guides/risk-metrics.html>)
- [Scenarios and sweeps tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/scenarios.html>)
- [Theory references](<https://qu4nt.github.io/scikit-risk/dev/theory/references.html>)
- [Next chapter: Sensitivity analysis](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/09-sensitivity.html>)
