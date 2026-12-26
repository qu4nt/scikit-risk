# Chapter 9: Sensitivity analysis

Maya now has a calibrated profit distribution and a clear picture of its downside. The next question is practical: **where should she focus attention and data collection to improve the decision?** If daily demand variation drives most of the profit spread, improving the demand forecast or adding capacity may matter more than renegotiating a small supplier cost. If festival competition dominates, the bidding strategy deserves the next experiment.

This chapter compares **local sensitivity measures** computed from the stored simulation sample with **global variance-based Sobol indices** from a new Saltelli design. It also teaches the most important caveat in this model: standard Sobol decomposition assumes independent inputs, while Riverbend's model declares correlations and uses a row-wise operation with injected RNG streams. The result includes explicit warnings, and you must read the indices as conditional on those violations rather than as an exact variance budget.

## What you will build

The model structure remains the fitted 31-node correlated model from chapters 7-8 with Latin Hypercube defaults (`nsim=4096`, seed `42`). You will:

- compute local sensitivity for `total_profit` from the stored samples: Spearman, Pearson, standardized regression coefficients (SRC), contribution to variance, conditional expectation swings and conditional variance contributions;
- build tornado data comparing the 10th and 90th percentile factor groups;
- run global Sobol analysis for the six stochastic distribution factors with a `256`-row Saltelli base design, `seed=42` and `100` bootstrap resamples (`2048` model evaluations total);
- inspect the recorded warnings about correlated inputs and the row-wise `festival_competing_bids` RNG stream; and
- compare which drivers rank highest under local, tornado and global views and explain disagreements.

The checkpoint model hash is `8ef6fa4fdf1842c7a62e159087b667c242344f68ebe8c5f07ccff8e3921e34b2`. Only model metadata/assumptions describing the analysis choices change; the DAG, parameters, correlations and run defaults are identical to chapter 8.

## Learning goals

By the end of this chapter you will be able to:

- interpret Spearman/Pearson association, standardized regression coefficients and contribution-to-variance measures, including their linearity and collinearity limitations;
- construct tornado swings from conditional factor quantiles and read the signed `output_high - output_low` convention;
- explain first-order Sobol `S1`, total-effect `ST` and interaction share `ST - S1` using the Saltelli/Jansen design;
- state the independence assumptions of Sobol decomposition and recognize when correlated inputs or row-wise injected randomness invalidate a clean variance share;
- combine local, tornado and global evidence instead of relying on a single ranking; and
- use the Workbench local/tornado dashboard directly and the CLI/Python Sobol path documented as a hybrid bridge.

## Theory in context

### Factor roles and what sensitivity analysis measures

For an output \\(Y\\) (`total_profit`) and uncertain factors \\(X\_1,\\ldots,X\_d\\), sensitivity analysis asks how variation in \\(Y\\) would change if one or more inputs changed. In this model the default factors are the distribution ancestors of `total_profit`:

| Factor | Distribution | Unit |
| --- | --- | --- |
| `daily_demand_base` | `Normal(58.389, 9.754)` truncated `[25, 95]` | cups/day |
| `rainy_days` | `Binomial(26, 0.22)` | days/month |
| `variable_cost_per_cup` | `Triangular(1.35, 1.65, 2.05)` | USD/cup |
| `spoilage_rate` | `Beta(2, 18)` truncated `[0.02, 0.16]` | fraction |
| `festival_num_competitors` | `Binomial(4, 0.50)` | vendors |
| `festival_delivery_cost` | `Triangular(1500, 1900, 2500)` | USD |

Deterministic input nodes (`price_per_cup`, `festival_quote`, etc.) are constants and have no Monte Carlo variation; the local analysis skips them with a warning. Intermediate formula/operation nodes are excluded by default unless you pass `include_intermediate=True` or an explicit `factors=[...]` list.

Local and global methods answer related but different questions:

- **Local sensitivity** uses the existing simulation rows. It measures association and linearized contribution in the sample actually simulated.
- **Global Sobol** runs a new designed experiment that independently varies factors to decompose output variance into main effects and interactions.
- **Tornado** compares conditional output means at low versus high quantiles of each factor—useful for communication, but not a variance decomposition and not causal.

See the [sensitivity analysis guide](<https://qu4nt.github.io/scikit-risk/dev/guides/sensitivity-analysis.html>) for full metric definitions and the [Sobol theory page](<https://qu4nt.github.io/scikit-risk/dev/theory/sobol.html>) for estimators and references.

### Local measures from stored samples

Let \\(Y\\) be total profit and \\(X\_j\\) a factor sample over the same \\(N=4096\\) simulation rows. The checkpoint reports:

- **Spearman rank correlation** \\(\\rho\_S(X\_j, Y)\\): correlation of average ranks, capturing monotone (including nonlinear but monotone) association robust to extreme values. It is not directionally causal and can be shared across correlated factors.
- **Pearson correlation** \\(\\rho(X\_j, Y)\\): linear association of the raw values.
- **Standardized regression coefficient (SRC)** \\(\\beta\_j\\): coefficient from ordinary least squares on standardized \\(X\_j\\) and \\(Y\\). Positive/negative sign shows the direction of the linearized effect, and magnitude ranks relative importance if factors are not strongly collinear. With nonlinearity, collinearity or interactions, the linear model may fit poorly.
- **Contribution to variance** \\(C\_j = \\mathrm{SRC}\_j \\cdot \\rho(X\_j, Y)\\): covariance-based share that sums to the regression \\(R^2\\) when factors are independent or registered. Here the six contributions sum to about `0.340`, matching the CLI's reported regression \\(R^2 \\approx 0.339\\); the remaining \~66% of output variance is not explained by a linear additive model of These six factors.
- **Conditional expectation low/high and swing**: mean output for rows where a factor is at or below its low quantile versus at or above its high quantile.
- **Conditional variance contribution / correlation ratio**: binned \\(\\eta^2 = \\operatorname{Var}(\\mathbb{E}\[Y\\mid \\text{bin}(X)\]) / \\operatorname{Var}(Y)\\), which can reveal non-monotone effects missed by rank correlation.

### Tornado swings

For each factor, `tornado_data("total_profit", quantiles=(0.10, 0.90))` finds the 10th and 90th percentile groups of the factor and computes conditional mean output in each group:

\\\[ \\text{swing}\_j = \\mathbb{E}\[Y \\mid X\_j \\ge Q\_{0.90}(X\_j)\] - \\mathbb{E}\[Y \\mid X\_j \\le Q\_{0.10}(X\_j)\] \\\]

`output_low` is the conditional mean in the low-factor group and `output_high` in the high-factor group; `swing = output_high - output_low` can be positive or negative. Rows are sorted by absolute swing. The baseline mean (`2,060.41 USD`) is shown for orientation.

Important cautions:

- The swing compares overlapping tails of the factor's marginal distribution and is not a full-range effect; discrete factors such as `rainy_days` and `festival_num_competitors` can have different group sizes and ties.
- Conditional groups in a correlated simulation blend the factor's direct effect with correlated partners. For example, low-rainy-day months also tend to have higher demand under the `-0.35` demand/rain correlation, so the rainy-day tornado swing is not purely a weather-only intervention effect.
- Quantile groups are descriptive associations, not do-interventions.

### Sobol variance decomposition

For independent uncertain inputs \\(X\_1,\\ldots,X\_d\\) and square-integrable output \\(Y=f(X)\\), the Hoeffding-Sobol decomposition writes \\(Y\\) as a constant plus main effects plus interactions. First-order and total-effect indices are:

\\\[ S\_i = \\frac{\\operatorname{Var}(\\mathbb{E}\[Y \\mid X\_i\])} {\\operatorname{Var}(Y)}, \\qquad S\_{T,i} = 1 - \\frac{\\operatorname{Var}(\\mathbb{E}\[Y \\mid X\_{\\sim i}\])} {\\operatorname{Var}(Y)} \\\]

Interpretation:

- `S1` is the fraction of output variance explained by factor \\(i\\) alone.
- `ST` includes all variance involving factor \\(i\\), including interactions with other factors.
- Interaction share is approximately `ST - S1`. Small negative values can occur from estimator noise and finite-sample bootstrap variation.

scikit-risk uses a Saltelli design with two base matrices \\(A, B\\) of size \\(N \\times d\\) plus \\(d\\) mixed matrices \\(A\_B^{(i)}\\), using the Saltelli first-order estimator and Jansen total-effect estimator. The total evaluation budget is:

\\\[ N(d+2) = 256 \\times (6+2) = 2{,}048 \\\]

model evaluations for the checkpoint, which is why Sobol is more expensive than a single simulation. The base design uses a scrambled Sobol sequence in \\(2d\\) dimensions by default, bootstrap resampling produces standard errors and confidence intervals (`n_bootstrap=100` here), and convergence can be inspected at increasing prefixes of `nsim`.

**Assumptions and diagnostics.** The decomposition is valid for independent factors. Two warnings are recorded for this model:

```
Model defines correlated stochastic inputs; Sobol indices assume independent
factors and do not attribute shared variance from input correlation.
Row-wise stochastic node(s) festival_competing_bids use injected RNG streams;
random noise in these nodes can affect Sobol estimates.
```

Consequences:

1. **Correlation breaks additivity of shares.** `daily_demand_base`, `rainy_days` and `spoilage_rate` are correlated in chapter 5. Shared variance between them is not attributable to one factor in a standard Sobol decomposition, and the Renyi/Ishigami-style variance decomposition no longer partitions total variance cleanly.
2. **Row-wise injected RNG adds uncontrolled noise.** The built-in `competing_bids` operation draws per-observation random competitor bids from an injected deterministic RNG stream. That randomness affects `total_profit` but is not an input dimension of the Sobol design, so it behaves like extra noise and can bias indices or keep their sum below 1.
3. **Finite `nsim=256` and interactions.** The model has nonlinear `min`/`max` capacity and `where(festival_win, ...)` terms. With only 256 base rows, bootstrap standard errors are non-trivial and negative interaction estimates can appear from noise.
4. **Sum of indices is not guaranteed to be 1 here.** Because of the correlation and row-wise noise warnings, do not interpret the six Sobol indices as a complete variance budget or adjust them by force to sum to 1. Use them as approximate rankings under explicit caveats, and compare with local/tornado analysis.

## Change the model, node by node

No model graph, parameters, correlation, settings or outputs change in this chapter. The chapter adds metadata assumptions describing the local/tornado analysis and the 256-row Saltelli Sobol design with its warnings. The DAG diff therefore shows zero changed nodes/edges.

### Full DAG

![Riverbend Coffee chapter 9 DAG unchanged from chapter 8, used for local tornado and Sobol sensitivity analysis](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-09-sensitivity.svg>)

*Figure 9.1 — Sensitivity analysis operates on the same fitted 31-node model. The six distribution nodes are the default factors; deterministic constants and intermediate formulas are not varied independently by default.*

### Diff from chapter 8

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml --compact
```

![Diff-highlighted DAG from chapter 8 to chapter 9 showing no node or edge changes](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-09-sensitivity-diff.svg>)

*Figure 9.2 — The chapter 9 diff reports all 31 nodes and 35 edges unchanged; the sensitivity analysis configuration lives in analysis code and metadata assumptions.*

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

The complete diff is [`dag-step-09-sensitivity-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-09-sensitivity-diff.txt>) and the full graph is [`dag-step-09-sensitivity.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-09-sensitivity.txt>).

### YAML and analysis configuration

The YAML checkpoint keeps the fitted model from chapter 8 and adds metadata assumptions such as:

- `Local sensitivity uses stored simulation samples; global Sobol uses a   256-row Saltelli base design.`
- `Sobol warnings document that declared correlations and row-wise injected RNG   streams violate its ideal assumptions.`

The Sobol sample size, bootstrap count and target output are analysis arguments:

```
sobol = model.sobol_indices(
    "total_profit",
    nsim=256,
    seed=42,
    n_bootstrap=100,
)
```

Documenting these choices matters because changing `nsim`, `seed`, the Sobol design or `n_bootstrap` changes the reported indices and intervals just as changing `nsim` changes Monte Carlo means.

## Build it in Python

### Local sensitivity and tornado data

```
from skrisk import load_model

model = load_model(
    "examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml"
)
result = model.run()  # Latin Hypercube, nsim=4096, seed=42

local = result.sensitivity("total_profit")
local_frame = local.to_dataframe()
print(local_frame[["factor", "spearman", "pearson", "src",
                   "contribution_to_variance"]])
print(local.ranking("abs_spearman"))

tornado = result.tornado_data("total_profit", quantiles=(0.10, 0.90))
print(tornado.to_dataframe()[["factor", "output_low", "output_high", "swing"]])
```

`result.sensitivity(...)` uses only the already simulated sample and does not re-run the model. `SensitivityResult` exposes `.to_dataframe()`, `.ranking(metric)` and `.to_records()`; `TornadoResult.to_dataframe()` includes factor quantile values, conditional means, swing, baseline, counts and rank. The checkpoint asserts:

- six local rows and six tornado rows (the six distribution factors);
- finite Spearman/SRC/variance-contribution values;
- top local factor by absolute Spearman is `daily_demand_base`;
- tornado rows sorted by decreasing `absolute_swing`; and
- top local factor and top tornado factor agree on `daily_demand_base`.

### Global Sobol indices

```
sobol = model.sobol_indices(
    "total_profit",
    nsim=256,
    seed=42,
    n_bootstrap=100,
)
print(sobol.to_dataframe())
print(sobol.ranking("total_effect"))
for warning in sobol.warnings:
    print(warning)
assert sobol.n_evaluations == 256 * (len(sobol.factors) + 2)  # 2048
```

`SobolResult.to_dataframe()` returns columns including `factor`, `first_order`, `total_effect`, `interaction_effect` (also `S1`/`ST` aliases), bootstrap standard errors and confidence interval bounds. The checkpoint asserts all first-order/total-effect values are finite, the top two by `total_effect` are `festival_num_competitors` and `daily_demand_base`, and both warnings (correlation and row-wise RNG) are present.

You can also compute bootstrap-free indices by setting `n_bootstrap=0` when you want faster exploratory runs; for reporting, keep bootstrap uncertainty visible. To analyze a factor subset, pass `factors=[...]`; unselected distribution ancestors are held at a central value and a warning is recorded. Prefer power-of-two `nsim` when using the default scrambled Sobol design.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.py
```

Expected output:

```
Nodes: 31
Local sensitivity ranking (absolute Spearman):
  daily_demand_base: spearman=0.472 pearson=0.468 src=0.466 variance_contribution=0.218
  festival_num_competitors: spearman=-0.270 pearson=-0.273 src=-0.271 variance_contribution=0.074
  rainy_days: spearman=-0.248 pearson=-0.248 src=-0.059 variance_contribution=0.015
  variable_cost_per_cup: spearman=-0.157 pearson=-0.151 src=-0.154 variance_contribution=0.023
  festival_delivery_cost: spearman=-0.094 pearson=-0.080 src=-0.095 variance_contribution=0.008
  spoilage_rate: spearman=-0.023 pearson=-0.019 src=-0.081 variance_contribution=0.002
Tornado swings (90% vs 10% factor quantiles):
  daily_demand_base: low=717.99 high=2,722.10 swing=2,004.11
  rainy_days: low=2,574.44 high=1,555.29 swing=-1,019.15
  festival_num_competitors: low=2,523.84 high=1,664.09 swing=-859.75
  variable_cost_per_cup: low=2,369.88 high=1,747.72 swing=-622.16
  festival_delivery_cost: low=2,267.95 high=1,914.32 swing=-353.63
  spoilage_rate: low=2,092.02 high=2,030.15 swing=-61.87
Global Sobol: nsim=256 base rows, 2048 model evaluations
  daily_demand_base: S1=0.262 ST=0.264 interaction=0.002
  rainy_days: S1=0.002 ST=0.004 interaction=0.002
  variable_cost_per_cup: S1=0.042 ST=0.030 interaction=-0.012
  spoilage_rate: S1=0.002 ST=0.007 interaction=0.005
  festival_num_competitors: S1=0.294 ST=0.303 interaction=0.009
  festival_delivery_cost: S1=0.016 ST=0.015 interaction=-0.002
Sobol warnings:
  - Model defines correlated stochastic inputs; Sobol indices assume independent factors and do not attribute shared variance from input correlation.
  - Row-wise stochastic node(s) festival_competing_bids use injected RNG streams; random noise in these nodes can affect Sobol estimates.
Expected total profit: 2,060.41
Model hash: 8ef6fa4fdf1842c7a62e159087b667c242344f68ebe8c5f07ccff8e3921e34b2
```

The complete script is [`step-09-sensitivity.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.py>).

## Build it from YAML and the CLI

The CLI exposes local, tornado and Sobol sensitivity modes via the shared service layer:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml

uv run skrisk sensitivity examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml \
  --node total_profit --method local --seed 42 --nsim 4096 \
  --output /tmp/riverbend-sensitivity-local

uv run skrisk sensitivity examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml \
  --node total_profit --method tornado --seed 42 --nsim 4096 \
  --output /tmp/riverbend-sensitivity-tornado

uv run skrisk sensitivity examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml \
  --node total_profit --method sobol --seed 42 --nsim 256 \
  --output /tmp/riverbend-sensitivity-sobol
```

`--output DIR` writes `sensitivity.json` and `sensitivity.csv`; `--json` prints the structured payload and `--csv PATH` writes an explicit table. The local/tornado commands consume the model's simulation default (`nsim=4096`, Latin Hypercube) unless overridden; the Sobol command uses `--nsim` as the number of base rows (so `256` gives `256 * (6 + 2) = 2,048` evaluations) and uses a designed Sobol sample rather than the model's default LHS. The Sobol command prints the same two warnings shown above; preserve those warnings in notes or reports rather than copying only the numeric table. Passing `--output` paths outside the repository (for example `/tmp/...`) keeps the working tree clean.

## Build it in the Workbench

### Inspect local sensitivity and tornado in the Results dashboard

1. Open the chapter 9 checkpoint model in **Model** or run it on the **Run** page using `examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml` with output directory `runs/step-09`, seed `42`, simulations `4096`, sampler `Latin Hypercube`, chunk size `256`.
2. On the **Results** page, open the saved run `runs/step-09`.
3. In **Dashboard controls**, select **Output** = `total_profit`. (The saved run can also be opened directly from **Saved runs**; the dashboard restores the manifest, result checksum and summary without re-running the model.)
4. Scroll to **Sensitivity drivers and tornado**. You will see:
5. a table with columns **Factor**, **Output**, **Role**, **Spearman**, **Pearson**, **SRC**, **Variance contribution** and **Conditional swing**;
6. a tornado table with columns **Factor**, **Output**, **Low output**, **High output** and **Swing**, sorted by absolute swing;
7. a red/orange tornado chart with the baseline mean line.

![Workbench Results dashboard sensitivity drivers table and tornado view for the chapter 9 run](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-sensitivity-step-09.png>)

*Figure 9.3 — The Workbench Results dashboard after selecting `total_profit` in the chapter 9 saved run. The local sensitivity table and tornado data show `daily_demand_base` at the top with Spearman \~0.472 and a 10th-90th percentile swing of about 2,004 USD. The tornado chart below the tables visualizes the same conditional means and signed swings.*

> [!NOTE]
>
> **Workbench path and hybrid boundary**
>
> The dashboard directly provides local sensitivity driver tables and tornado tables/charts from the stored simulation samples. Global Sobol analysis is **not** exposed as a Workbench panel in this version (parity audit item `G6`): use the Python checkpoint or the `skrisk sensitivity --method sobol` CLI command above, inspect `sensitivity.csv`/`sensitivity.json`, and include the warnings and table in your report. Local sensitivity on the dashboard also shows the same deterministic constants-skipped warning in its underlying service output; only the stochastic/numeric factors appear.
>
> The dashboard's tornado chart labels bars "Low quantile output" and "High quantile output"; remember the signed swing convention is `output_high - output_low`, so a negative swing means higher values of the factor are associated with lower total profit.

## Run it and interpret the result

### Local ranking and variance contribution

For the chapter 9 run (`total_profit`, `nsim=4096`, seed 42), the local sensitivity table is:

| Factor | Spearman | Pearson | SRC | Variance contribution | Conditional swing (USD) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `daily_demand_base` | 0.472 | 0.468 | 0.466 | 0.218 | \+2,004.11 |
| `festival_num_competitors` | \-0.270 | \-0.273 | \-0.271 | 0.074 | \-859.75 |
| `rainy_days` | \-0.248 | \-0.248 | \-0.059 | 0.015 | \-1,019.15 |
| `variable_cost_per_cup` | \-0.157 | \-0.151 | \-0.154 | 0.023 | \-622.16 |
| `festival_delivery_cost` | \-0.094 | \-0.080 | \-0.095 | 0.008 | \-353.63 |
| `spoilage_rate` | \-0.023 | \-0.019 | \-0.081 | 0.002 | \-61.87 |

Read these as complementary signals:

- **`daily_demand_base` is the dominant local driver** by absolute Spearman (`0.472`), SRC (`0.466`) and variance contribution (`0.218`). Higher demand raises revenue, though capacity limits flatten the effect at high demand. Its tornado swing is positive: high-demand months average `2,722.10` USD vs `717.99` USD in low-demand months.
- **`festival_num_competitors` is second** by rank/SRC/variance (`-0.270`, variance contribution `0.074`). More competitors reduce win probability and make the sunk quote preparation cost more likely to be unrecovered. Its tornado swing is `-859.75` USD (low-competitor mean `2,523.84` vs high-competitor `1,664.09`).
- **`rainy_days` shows a large tornado swing (`-1,019.15`) but a small SRC (`-0.059`) and variance contribution (`0.015`).** This is not a contradiction: Spearman/Pearson are moderate (`-0.248`) and tornado compares the conditions of low- vs high-rain groups, while SRC measures a linear additive slope in the presence of correlated demand, capacity nonlinearity and discrete ties. Low-rain months also tend to have higher demand through the `-0.35` demand/rain correlation, so its conditional swing blends direct weather effects with correlated demand.
- **`variable_cost_per_cup` and `festival_delivery_cost`** have moderate negative effects; a higher cost reduces profit, and delivery cost matters only when the festival is won.
- **`spoilage_rate`** is small in this sample locally (`-0.023`, variance contribution `0.002`) and has the smallest tornado swing (`-61.87`), because spoilage interacts with purchased cups and capacity but varies over a relatively narrow `[0.02, 0.16]` range.
- **Linear variance coverage is modest.** The six variance contributions sum to about `0.340`, matching the CLI's `Regression R^2: 0.3394`. Most profit variance comes from nonlinearities, interactions or marginal effects that a linear additive regression does not capture; this is why local metrics alone are insufficient.

![Tornado chart of total monthly profit 10th-90th percentile factor swings](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-09-tornado.png>)

*Figure 9.4 — Tornado chart for `total_profit`: blue bar for positive swing (`daily_demand_base`, high demand -\> higher profit), red bars for negative swings (higher rainy days, competitor count, costs -\> lower profit). The dashed baseline is the overall mean 2,060 USD. Bar length is the conditional swing between factor 10th/90th percentile groups, not a causal effect.*

### Global Sobol results and the warnings

The Saltelli/Jansen Sobol result with `nsim=256` base rows (`2,048` evaluations) and `100` bootstrap resamples is:

| Factor | S1 | ST | Interaction | Approx. bootstrap SE (S1, ST) |
| --- | ---: | ---: | ---: | --- |
| `daily_demand_base` | 0.262 | 0.264 | 0.002 | 0.086, 0.026 |
| `rainy_days` | 0.002 | 0.004 | 0.002 | 0.011, 0.0005 |
| `variable_cost_per_cup` | 0.042 | 0.030 | \-0.012 | 0.029, 0.003 |
| `spoilage_rate` | 0.002 | 0.007 | 0.005 | 0.015, 0.0007 |
| `festival_num_competitors` | 0.294 | 0.303 | 0.009 | 0.087, 0.045 |
| `festival_delivery_cost` | 0.016 | 0.015 | \-0.002 | 0.024, 0.002 |

Sobol ranks `festival_num_competitors` (`ST=0.303`) and `daily_demand_base` (`ST=0.264`) as the top two factors, consistent with the local/tornado view that these two dominate. Interpret the rest cautiously:

- `variable_cost_per_cup` (`S1=0.042`, `ST=0.030`) and `festival_delivery_cost` (`S1=0.016`, `ST=0.015`) have small shares; `spoilage_rate` has `ST=0.007`.
- `rainy_days` has almost zero Sobol effect (`ST=0.004`, confidence interval very narrow), which contrasts with its large local/tornado swing. The standard Sobol design varies factors without preserving the model's declared correlation group, and correlated inputs' shared variance is not attributed to any one index. Do not interpret either number as a clean causal share for rainy days; use the warning and complementary local analysis.
- The six `ST` values sum to about `0.62`, and `S1` values to about `0.62`, not `1.0`. The correlated-input warning, row-wise injected RNG stream in `festival_competing_bids`, nonlinear capacity/festival logic and finite `nsim=256` design noise mean these indices are approximate rankings, not an exhaustive variance budget. Negative interaction values (`-0.012`, `-0.002`) are estimator noise, not literal negative variance shares; bootstrap uncertainty and convergence diagnostics in `SobolResult` help quantify this.
- The row-wise RNG warning is easy to overlook because `festival_competing_bids` is not one of the six factors. Its per-row random competitor draws still vary across evaluations, adding output variation that Sobol's input matrix does not control. When row-wise noise matters, increase `nsim` or use a seeded/decomposed design and report the warning; compare with scenarios or a conditional analysis of festival outcomes.

### Interpretation checklist

- Confirm the six distribution factors are analyzed and deterministic inputs are skipped with warnings; check intermediate formulas are excluded unless requested.
- Read Spearman, Pearson, SRC, variance contribution and tornado swing together; note the linear regression only covers `R^2 ≈ 0.339` of variance.
- Read the tornado signed swing convention (`output_high - output_low`) and remember correlated conditional groups mix effects.
- Read Sobol `S1`, `ST`, interaction and bootstrap uncertainty together; top two total effects are `festival_num_competitors` (`0.303`) and `daily_demand_base` (`0.264`).
- Do not ignore the correlated-input and row-wise RNG warnings, and do not force indices to sum to 1 or call a low rainy-day Sobol share proof that weather is irrelevant.
- Explain method disagreements (for example `rainy_days` tornado vs Sobol) from assumptions and design, not by selecting the most convenient ranking.
- Use Workbench for local/tornado inspection and CLI/Python for Sobol.

> [!WARNING]
>
> **Pitfall: treating Sobol as a causal variance budget here**
>
> Standard Sobol decomposition requires independent inputs and deterministic (or input-controlled) output evaluation. This model declares correlations among demand, rainy days and spoilage and uses a row-wise stochastic operation. Reporting only “Sobol says rainy days are 0%” or scaling indices to sum to 100% would be misleading. Report the warnings alongside the indices, compare with local/tornado evidence, and frame Sobol as a sensitivity diagnostic under known violations—not a proof that weather does not matter.

## Checkpoint

**Python checkpoint**: [`step-09-sensitivity.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.py>)  
**Portable YAML checkpoint**: [`step-09-sensitivity.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-09-sensitivity.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-09-sensitivity-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-09-sensitivity-diff.txt>)  
**Chart / Workbench**: [tornado chart](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-09-tornado.png>) · [Workbench sensitivity dashboard screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-sensitivity-step-09.png>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 31 / 35 |
| Default sampler / nsim | `latin_hypercube` / `4096` |
| Top local factor (absolute Spearman) | `daily_demand_base` (0.472) |
| Local second / third | `festival_num_competitors` (-0.270), `rainy_days` (-0.248) |
| Top tornado swing | `daily_demand_base`: 2,004.11 USD |
| Local regression variance coverage | \~0.340 (R^2 0.3394) |
| Sobol design / evaluations | 256 base rows × (6+2) = 2,048 |
| Sobol top two (total effect) | `festival_num_competitors` (0.303), `daily_demand_base` (0.264) |
| Sobol warnings | correlated inputs + row-wise `festival_competing_bids` RNG |
| Expected total profit | 2,060.41 USD |
| Model hash | `8ef6fa4fdf1842c7a62e159087b667c242344f68ebe8c5f07ccff8e3921e34b2` |
| Result checksum | Linux reference `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. The result checksum shown here was recorded on the Linux reference environment; vectorized floating-point results can differ in the last bits across operating systems or math libraries. Compare Python and YAML checkpoints and repeated runs on your own platform, and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml
uv run skrisk sensitivity examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml \
  --node total_profit --method sobol --seed 42 --nsim 256 --output /tmp/riverbend-sensitivity-sobol
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-08-risk.yaml --compact
```

## Common pitfalls

Common misinterpretations and recovery:

- **Treating Sobol as valid with correlations.** The model has a declared correlation group; standard Sobol shares are not a clean partition of correlated variance. Keep the warning visible and supplement with local, tornado, conditional or scenario analyses.
- **Ignoring row-wise injected noise.** `festival_competing_bids` draws competitor bids from per-row injected RNG streams; Sobol's design does not vary that noise as a factor. This can affect indices and contributes to missing variance; do not treat all residual variance as interaction.
- **Confusing local/tornado/global ranks.** Local/tornado use the correlated simulation sample (conditional associations), while Sobol uses an independent design; disagreements such as `rainy_days` are expected diagnostics, not something to average away.
- **Reading base-case correlation in tornado swings as causal effect.** Low-rain groups also have higher demand due to correlation. Intervene on one factor only if the model's causal/decision structure actually supports that intervention, and consider re-simulating with modified correlations.
- **Over-interpreting small Sobol `nsim=256`.** Bootstrap standard errors are large for `daily_demand_base` and `festival_num_competitors`; interactions can appear negative. Increase `nsim` (powers of two) and inspect convergence and bootstrap intervals before making fine rankings.
- **Forgetting deterministic constants and intermediate nodes.** `price_per_cup`, `festival_quote`, `daily_capacity_cups`, etc. are fixed inputs and skipped with warnings; intermediate formulas such as `served_cups` are excluded by default. To study them, use scenarios/sweeps (chapter 10) or pass `include_intermediate=True` deliberately.
- **Using local regression `R^2` as a complete explanation.** The linear approximation explains only \~34% of variance here; missing nonlinearity and interactions do not mean the factors are unimportant.
- **Expecting the Workbench to show Sobol.** The dashboard directly shows local sensitivity and tornado; Sobol is a CLI/Python hybrid path (`G6`) in this version. Do not claim a Workbench Sobol button exists.

## Exercises and further reading

1. **Stabilize Sobol with a larger design.** Run `sobol_indices` with `nsim=512` and `1024` (keeping `seed=42`, `n_bootstrap=100`). How do `S1`, `ST`, bootstrap intervals and the warnings change? How many model evaluations does each run require?
2. **Analyze a factor subset.** Run `model.sobol_indices("total_profit",    factors=["daily_demand_base", "rainy_days", "festival_num_competitors"],    nsim=512, seed=42, n_bootstrap=100)`. Read the recorded warnings and explain why holding other distribution ancestors fixed changes the analysis.
3. **Compare outputs.** Run `result.sensitivity("monthly_profit")` and `result.sensitivity("total_profit")`. Which factors enter or leave the top ranks when festival profit is included? Compare the tornado tables.
4. **Try a correlation-free counterfactual.** Clone the model, remove the correlation group and rerun local/tornado/Sobol analyses. Does the `rainy_days` ranking converge across methods? What does that tell you about the effect of correlation on sensitivity?
5. **Inspect bootstrap uncertainty.** Export `sobol.to_dataframe()` and compare the 95% confidence intervals for `daily_demand_base` and `festival_num_competitors`. Which factor's ranking is more certain at `nsim=256`?
6. **Run the hybrid CLI workflow.** Execute the three `skrisk sensitivity` commands above, inspect `sensitivity.csv`/`sensitivity.json`, and write a short note explaining which results came directly from the Workbench dashboard and which required CLI/Python.

Further reading:

- [Sensitivity analysis guide](<https://qu4nt.github.io/scikit-risk/dev/guides/sensitivity-analysis.html>)
- [Sampling and global Sobol sensitivity guide](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>)
- [Theory: Sobol sensitivity](<https://qu4nt.github.io/scikit-risk/dev/theory/sobol.html>)
- [Theory: Monte Carlo](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>)
- [Sensitivity tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/sensitivity.html>)
- [Next chapter: Scenarios, weights and sweeps](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/10-scenarios-sweeps.html>)
