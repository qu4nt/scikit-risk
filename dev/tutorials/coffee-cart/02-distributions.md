# Chapter 2: First uncertainty: distributions

Chapter 1 assumed that Riverbend Coffee sells exactly 60 cups every day at a fixed cost. Real demand moves with weather and weekends, ingredient prices change, and some purchased inventory spoils before it can be sold. A single number cannot tell Maya how often a month loses money.

In this chapter you replace the fixed demand and cost assumptions with **random variables**, choose appropriate distributions and run the first Monte Carlo simulation. You still assume no capacity limit and no festival contract; those come in chapters 3 and 4.

## What you will build

The chapter 2 model replaces `cups_per_day` with a weather-sensitive demand process and adds uncertain ingredient cost and spoilage:

| Distribution | Definition | Role |
| --- | --- | --- |
| `daily_demand_base` | Normal(`mu=60`, `sigma=10`), truncated to `[25, 95]` | Weather-neutral daily demand |
| `rainy_days` | Binomial(`n=26`, `p=0.22`) | Number of rainy open days in the month |
| `variable_cost_per_cup` | Triangular(`left=1.35`, `mode=1.65`, `right=2.05`) | Supplier cost per cup |
| `spoilage_rate` | Beta(`alpha=2`, `beta=18`), truncated to `[0.02, 0.16]` | Share of purchased cups wasted before sale |

The new formulas convert rainy days into effective selling days, compute potential monthly demand, gross up purchases for spoilage and then feed the existing revenue, cost and profit formulas. The model has 15 nodes and 15 edges.

## Learning goals

By the end of this chapter you will be able to:

- explain why a random variable is represented by a distribution rather than a point estimate;
- choose continuous, truncated, discrete and proportion distributions for a business problem and justify the choice;
- interpret distribution parameters, truncation bounds, means and standard deviations;
- add distributions with Python objects and portable YAML;
- use the Workbench **Distribution** node editor and live PDF/PMF and CDF preview; and
- run the `step-02-distributions` checkpoint and interpret its expected profit and loss probability.

## Theory in context

### Random variables and distributions

A **random variable** is a quantity whose value is not fixed in advance. In a simulation we draw values from a **probability distribution**:

- a **probability density function** (PDF) describes relative likelihood for a continuous variable such as daily demand or spoilage rate;
- a **probability mass function** (PMF) gives probabilities for discrete counts such as the number of rainy days; and
- a **cumulative distribution function** (CDF) gives the probability that a variable is at most a value, \\(F(x) = \\Pr(X \\le x)\\).

The **mean** \\(\\mu\\) is the long-run average and the **standard deviation** \\(\\sigma\\) measures typical spread around that mean. The variance is \\(\\sigma^2\\). For a Monte Carlo model with \\(N\\) observations, the sample mean \\(\\hat{\\mu}\_N\\) itself has simulation error approximately \\(\\sigma/\\sqrt{N}\\). With `nsim=2000` and a monthly profit standard deviation around 880 USD, the simulation standard error of the mean is roughly \\(880/\\sqrt{2000} \\approx 20\\) USD; changing seeds or simulation count will move the reported mean by a small amount of that order. See [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) and [convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>).

### Notation and assumptions for chapter 2

Let:

- \\(B \\sim \\text{TruncatedNormal}(60, 10^2; 25, 95)\\) be weather-neutral daily demand in cups;
- \\(R \\sim \\text{Binomial}(26, 0.22)\\) be rainy open days in the month;
- \\(\\rho = 0.75\\) be `rain_demand_factor`, the fraction of normal demand retained on a rainy day;
- \\(v \\sim \\text{Triangular}(1.35, 1.65, 2.05)\\) be variable cost per cup;
- \\(s \\sim \\text{TruncatedBeta}(2, 18; 0.02, 0.16)\\) be the spoilage rate; and
- \\(N = 26\\) be open days and \\(p = 5.25\\) be price per cup.

The rain-adjusted equivalent selling days are:

\\\[ N\_{\\text{eff}} = N - (1 - \\rho) R \\\]

Potential demand in cups is:

\\\[ D = B \\cdot N\_{\\text{eff}} \\\]

To serve \\(D\\) cups when a fraction \\(s\\) of purchased cups spoils, purchases are:

\\\[ Q = \\frac{D}{1 - s} \\\]

Revenue and variable cost are \\(pD\\) and \\(vQ\\), so profit is:

\\\[ \\Pi = pD - vQ - F \\\]

where \\(F = 3{,}600\\) USD is monthly fixed cost.

This model makes several simplifying assumptions:

- the four uncertain inputs are **independent** in chapter 2 (chapter 5 adds correlation);
- rainy days affect demand multiplicatively through a fixed factor 0.75;
- spoilage is a single monthly proportion applied to all purchases;
- Daily demand variation is summarized at the monthly level in this first version; chapter 3 adds a monthly capacity constraint; and
- price and fixed cost remain fixed.

### Why these distributions?

Distributions are modeling choices, not truths. Each choice encodes what we know about the possible values and shape of a quantity:

- **Daily demand — truncated Normal:** a symmetric “bell around 60 cups” is a natural first approximation, but a Normal distribution can produce impossible negative demand and extreme high values. Truncating to `[25, 95]` keeps draws plausible while preserving the central tendency. The synthetic history in [`riverbend_sales.csv`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/riverbend_sales.csv>) shows average daily sales around 58.6 cups, weekend sales higher than weekdays and rainy days lower; the parameters are simplified teaching anchors, not a fitted statistical estimate. Later chapter 7 fits distributions properly and checks calibration.
- **Rainy days — Binomial:** there are 26 open days, each approximately rainy with probability 0.22, so the count of rainy days is a natural discrete count on 0 through 26. Its mean is \\(26 \\times 0.22 = 5.72\\) days.
- **Variable cost — Triangular:** supplier quotes give a minimum, most likely and maximum cost per cup. Triangular is transparent for teaching when only those three anchors are known; it is bounded and easy to explain to a non-specialist.
- **Spoilage — truncated Beta:** spoilage is a proportion between 0 and 1. Beta is conjugate-like and flexible for proportions; truncating to `[0.02, 0.16]` rules out impossible 0% or extreme 100% outcomes. The plotted mean is about 8.3% after truncation.

For a wider distribution catalog and empirical/data-driven options, see the [Distributions tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/distributions.html>), [fit distributions how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>) and the [data import guide](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>).

## Change the model, node by node

### What changes from chapter 1

- **Removed:** `cups_per_day` is too simplistic; it is replaced by `daily_demand_base`, `rainy_days` and `rain_demand_factor`.
- **Added inputs:** `rain_demand_factor = 0.75`.
- **Added distributions:** `daily_demand_base`, `rainy_days`, `variable_cost_per_cup`, `spoilage_rate`.
- **Added formulas:** `effective_selling_days`, `potential_cups`, `purchased_cups`.
- **Changed formulas:** `monthly_revenue` now uses `potential_cups`; `monthly_variable_cost` now uses `purchased_cups` and the uncertain `variable_cost_per_cup`.
- **Unchanged:** `open_days`, `price_per_cup`, `monthly_fixed_cost`, `cart_operating_profit` and the terminal `monthly_profit` output (with an updated description).

### Node details

| Node | Kind | Unit | Purpose and rule |
| --- | --- | --- | --- |
| `rain_demand_factor` | Input | multiplier | Fraction of demand retained on a rainy day (0.75). |
| `daily_demand_base` | Distribution | cups/day | Truncated Normal(`mu=60`, `sigma=10`, `lower=25`, `upper=95`). |
| `rainy_days` | Distribution | days/month | Binomial(`n=26`, `p=0.22`); discrete count of rainy open days. |
| `variable_cost_per_cup` | Distribution | USD/cup | Triangular(`left=1.35`, `mode=1.65`, `right=2.05`). |
| `spoilage_rate` | Distribution | fraction | Beta(`alpha=2`, `beta=18`) truncated to `[0.02, 0.16]`. |
| `effective_selling_days` | Formula | days/month | `open_days - (1 - rain_demand_factor) * rainy_days`; always between 22.75 and 26 for valid draws. |
| `potential_cups` | Formula | cups/month | `daily_demand_base * effective_selling_days`. |
| `purchased_cups` | Formula | cups/month | `potential_cups / (1 - spoilage_rate)`; grosses purchases up for spoilage. |
| `monthly_revenue` | Formula | USD/month | `potential_cups * price_per_cup`. |
| `monthly_variable_cost` | Formula | USD/month | `purchased_cups * variable_cost_per_cup`. |
| `monthly_profit` | Output | USD/month | `cart_operating_profit`; terminal profit output. |

Validation checks the distribution parameters and truncation bounds before the model can run. For example, `sigma` must be positive, Binomial `n` must be a non-negative integer and `p` must be between 0 and 1, and lower truncation must be below upper truncation. The full graph is:

![Riverbend Coffee chapter 2 DAG showing truncated demand, rainy days, variable cost and spoilage distributions feeding revenue and profit formulas](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-02-distributions.svg>)

*Figure 2.1 — The chapter 2 model (15 nodes, 15 edges). The hexagon nodes show the four new distributions; `cups_per_day` has been removed.*

The compact terminal DAG view summarizes the chapter 2 layers:

```
Model DAG: Riverbend Coffee: second cart and festival contract
15 nodes · 15 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Layers (left → right)
  Layer 0: ▭ open_days [Input] = 26  ▭ price_per_cup [Input] = 5.25  ▭ monthly_fixed_cost [Input] = 3600  ▭ rain_demand_factor [Input] = 0.75  ⬡ daily_demand_base [Distribution] = normal(mu=60, sigma=10)[lower=25, upper=95]  ⬡ rainy_days [Distribution] = binomial(n=26, p=0.22)  ⬡ variable_cost_per_cup [Distribution] = triangular(left=1.35, mode=1.65, right=2.05)  ⬡ spoilage_rate [Distribution] = beta(alpha=2, beta=18)[lower=0.02, upper=0.16]
  Layer 1: ▱ effective_selling_days [Formula] = open_days - (1 - rain_demand_factor) * rainy_days
  Layer 2: ▱ potential_cups [Formula] = daily_demand_base * effective_selling_days
  Layer 3: ▱ purchased_cups [Formula] = potential_cups / (1 - spoilage_rate)  ▱ monthly_revenue [Formula] = potential_cups * price_per_cup
  Layer 4: ▱ monthly_variable_cost [Formula] = purchased_cups * variable_cost_per_cup
  Layer 5: ▱ cart_operating_profit [Formula] = monthly_revenue - monthly_variable_cost - monthly_fixed_cost
  Layer 6: ◉ monthly_profit [Output · output] = cart_operating_profit
```

*Terminal Figure 2.2 — Compact view from `skrisk graph ... --compact`; full output including all 15 edge lines is in [`dag-step-02-distributions.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-02-distributions.txt>).*

### Diff from chapter 1

Generate the diff view from the repository root:

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml --compact
```

![Diff-highlighted DAG from chapter 1 to chapter 2 showing added distributions, formulas and removed cups\_per\_day node](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-02-distributions-diff.svg>)

*Figure 2.3 — `--diff-from` highlights added nodes with `[+]`, removed nodes with `[-]`, changed nodes with `[~]` and unchanged nodes with `[=]`. It makes the replacement of the fixed demand input visible.*

The terminal diff summary states the exact structural changes:

```
Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (7): rain_demand_factor, daily_demand_base, rainy_days, spoilage_rate, effective_selling_days, potential_cups, purchased_cups
  Removed nodes (1): cups_per_day
  Changed nodes (4): variable_cost_per_cup (node_type, description, value, distribution_type, parameters, unit), monthly_revenue (expression, inputs, dependencies), monthly_variable_cost (expression, inputs, dependencies), monthly_profit (description)
  Unchanged nodes (4): open_days, price_per_cup, monthly_fixed_cost, cart_operating_profit
```

The full terminal text is available as [`dag-step-02-distributions-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-02-distributions-diff.txt>). The plain terminal full graph is in [`dag-step-02-distributions.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-02-distributions.txt>).

## Build it in Python

The imports make the distribution families explicit:

```
from skrisk import Beta, Binomial, Model, Normal, Triangular
```

Create the model with the same metadata structure as chapter 1, then add the unchanged fixed inputs and the new rain factor:

```
model = Model(seed=42, nsim=2_000, metadata={...})
model.add_input("open_days", 26, "Selling days in a month (closed Mondays)")
model.add_input("price_per_cup", 5.25, "Menu price per cup (USD)")
model.add_input("monthly_fixed_cost", 3_600.0, "Monthly fixed cost (USD)")
model.add_input("rain_demand_factor", 0.75, "Demand multiplier on a rainy open day")
```

Use distribution objects when truncation is part of the definition. The object stores both the family parameters and optional bounds:

```
model.add_distribution(
    "daily_demand_base",
    Normal(mu=60.0, sigma=10.0, lower=25.0, upper=95.0),
    description="Weather-neutral daily demand, truncated to plausible range",
)
model.add_distribution(
    "rainy_days",
    Binomial(n=26, p=0.22),
    description="Number of rainy open days in the month",
)
model.add_distribution(
    "variable_cost_per_cup",
    Triangular(left=1.35, mode=1.65, right=2.05),
    description="Contracted supplier cost per cup (USD)",
)
model.add_distribution(
    "spoilage_rate",
    Beta(alpha=2.0, beta=18.0, lower=0.02, upper=0.16),
    description="Share of purchased cups spoiled before sale",
)
```

The string form is equivalent for portable models, for example `model.add_distribution("rainy_days", "binomial", {"n": 26, "p": 0.22})`. Using the class form in Python makes the family obvious and catches parameter errors through dataclass validation.

Now wire the formulas:

```
model.add_formula(
    "effective_selling_days",
    "open_days - (1 - rain_demand_factor) * rainy_days",
    description="Rain-adjusted equivalent selling days",
)
model.add_formula(
    "potential_cups",
    "daily_demand_base * effective_selling_days",
    description="Monthly demand before capacity limits (cups)",
)
model.add_formula(
    "purchased_cups",
    "potential_cups / (1 - spoilage_rate)",
    description="Cups purchased to deliver potential demand after spoilage",
)
model.add_formula(
    "monthly_revenue",
    "potential_cups * price_per_cup",
    description="Monthly beverage revenue (USD)",
)
model.add_formula(
    "monthly_variable_cost",
    "purchased_cups * variable_cost_per_cup",
    description="Monthly ingredient and cup cost (USD)",
)
model.add_formula(
    "cart_operating_profit",
    "monthly_revenue - monthly_variable_cost - monthly_fixed_cost",
    description="Monthly operating profit before festival contract (USD)",
)
model.add_output_formula(
    "monthly_profit",
    "cart_operating_profit",
    description="Monthly operating profit (USD)",
)
```

Safe expressions operate elementwise over arrays. `(1 - rain_demand_factor) * rainy_days` multiplies the scalar rain factor by the vector of rainy-day draws; `daily_demand_base * effective_selling_days` multiplies two aligned arrays. No Python loop is needed, and the expression evaluator rejects arbitrary code.

Validate and run:

```
report = model.validate()
assert report.is_valid, [str(issue) for issue in report.errors]
result = model.run()
profit = result["monthly_profit"]
print(f"Expected monthly profit: {profit.mean():,.2f}")
print(f"Probability of profit: {(profit > 0).mean():.1%}")
```

Compare `profit` with the chapter 1 result: it is now an array of 2,000 values, not a scalar. The checkpoint also asserts that draws respect the truncation bounds, that rainy days stay in `[0, 26]` and that profit has shape `(2000,)`.

Run the complete script:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-02-distributions.py
```

Expected output:

```
Nodes: 15
Expected monthly profit: 1,434.90
Median monthly profit: 1,416.75
Probability of profit: 94.8%
Expected cups sold: 1,474.9
Expected rainy days: 5.62
Model hash: 8103c8249ce33b4e0c5d3339626caa15188523f8831f4902a83b91742b74ca67
```

The full script is [`step-02-distributions.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-02-distributions.py>).

## Build it from YAML and the CLI

The portable YAML checkpoint records the same distribution choices. A focused fragment:

```
distributions:
  daily_demand_base:
    type: normal
    parameters:
      mu: 60.0
      sigma: 10.0
    truncation:
      lower: 25.0
      upper: 95.0
    description: Weather-neutral daily demand, truncated to plausible range
  rainy_days:
    type: binomial
    parameters:
      n: 26
      p: 0.22
    description: Number of rainy open days in the month
  variable_cost_per_cup:
    type: triangular
    parameters:
      left: 1.35
      mode: 1.65
      right: 2.05
    description: Contracted supplier cost per cup (USD)
  spoilage_rate:
    type: beta
    parameters:
      alpha: 2.0
      beta: 18.0
    truncation:
      lower: 0.02
      upper: 0.16
    description: Share of purchased cups spoiled before sale
```

The formulas are plain safe-expression strings:

```
formulas:
  effective_selling_days:
    expression: open_days - (1 - rain_demand_factor) * rainy_days
  potential_cups:
    expression: daily_demand_base * effective_selling_days
  purchased_cups:
    expression: potential_cups / (1 - spoilage_rate)
  monthly_revenue:
    expression: potential_cups * price_per_cup
  monthly_variable_cost:
    expression: purchased_cups * variable_cost_per_cup
```

Validate, run and compare graphs with the CLI:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml \
  --output /tmp/riverbend-step-02 --seed 42 --nsim 2000
```

The YAML and Python checkpoints are equivalent: both have the same model hash `8103c824...` and result checksum. The CLI run writes the summary and sample tables to the explicit `/tmp/riverbend-step-02` directory; it does not modify the repository.

## Build it in the Workbench

You can continue from the chapter 1 draft or open the chapter 2 checkpoint directly.

### Option A: Continue from chapter 1

1. On the **Model** page, select `cups_per_day` in the **Nodes** list and click **Delete node**. Because `monthly_revenue` and `monthly_variable_cost` still reference it, the validation panel shows errors until you edit those formulas below; this is expected and useful feedback.
2. Click **Add node**, set **Node type** to `Distribution`, choose **Distribution type** `normal`. Enter `mu = 60`, `sigma = 10`, **Lower truncation (optional)** `25` and **Upper truncation (optional)** `95`. Set **Node name** to `daily_demand_base`, add a description, and click **Save node**.
3. Repeat **Add node** → `Distribution` for:
4. `rainy_days`: type `binomial`, parameters `n = 26`, `p = 0.22`;
5. `variable_cost_per_cup`: type `triangular`, parameters `left = 1.35`, `mode = 1.65`, `right = 2.05`;
6. `spoilage_rate`: type `beta`, parameters `alpha = 2`, `beta = 18`, lower truncation `0.02`, upper truncation `0.16`.
7. While editing each distribution, watch the **Distribution picker preview (PDF / PMF and CDF)** chart and the green preview status line (`Valid ...    distribution · mean=... · std=...`). Invalid parameters show `Distribution error: ...` and withhold the chart.
8. Add `rain_demand_factor` as an **Input** with value `0.75`.
9. Add the three new formulas `effective_selling_days`, `potential_cups` and `purchased_cups` as **Formula** nodes, then select the existing `monthly_revenue` and `monthly_variable_cost` nodes and update their expressions using the **Expression** field and variable picker.
10. Click **Validate model** and confirm **Valid model** with 15 nodes and 15 edges.

### Option B: Open the checkpoint and inspect the change

1. In **Model path**, enter `examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml` and click **Open model**.
2. Select `daily_demand_base` in the **Nodes** list. Observe the distribution picker, parameter fields, truncation fields and live PDF/PMF + CDF preview.
3. Select `spoilage_rate` and notice the Beta-specific `alpha` and `beta` fields plus the truncation bounds.
4. Look at the **DAG preview** summary: `15 nodes · 15 edges · 0 error(s) ·    0 warning(s)`.

![Workbench Model page showing the chapter 2 checkpoint with distribution nodes, live parser/validation status and 15-node DAG preview](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-step-02.png>)

*Figure 2.4 — The chapter 2 Workbench preview. The DAG uses hexagons for the four contiguous distributions, and the validation panel reports no errors or warnings.*

> [!NOTE]
>
> **Workbench path**
>
> The Workbench can author all four distribution families used here, including parameter validation, truncation bounds and live previews. For fitting distributions from the synthetic CSV, use the **Fitting wizard** in later chapters; that is a separate workflow from manual distribution authoring.

## Run it and interpret the result

The chapter 2 checkpoint gives these worked outputs for `seed=42` and `nsim=2000`:

| Metric | Value | Interpretation |
| --- | ---: | --- |
| Expected monthly profit | 1,434.90 USD | Mean across simulations; below the 2,016 baseline because rain reduces effective demand and spoilage increases purchases |
| Median monthly profit | 1,416.75 USD | Middle outcome; mean is slightly higher due to the right tail |
| Standard deviation of profit | about 883 USD | Typical month-to-month variability in this model |
| Probability of profit | 94.8% | About 5.2% of simulated months lose money |
| 5th percentile profit | about -11.45 USD | Lower-tail month near break-even/small loss |
| Expected potential cups | 1,474.9 cups/month | Mean monthly demand before capacity |
| Expected rainy days | 5.62 days/month | Consistent with Binomial(26, 0.22) |
| Expected spoilage rate | about 8.3% | Truncated Beta mean |
| Expected variable cost | about 1.68 USD/cup | Triangular draw average |

Two lessons stand out:

1. **Uncertainty changes the decision, not just the range.** The expected profit falls from 2,016 to about 1,435 USD because the baseline ignored rainy demand reductions and spoilage. A point estimate of 2,016 was optimistic for this set of assumptions.
2. **A 94.8% chance of profit still leaves meaningful downside.** Roughly one month in twenty is a loss, and the lower tail reaches negative territory. Chapter 3 will add the real one-cart capacity limit, which reduces profit further and introduces lost sales; chapter 8 will formalize tail risk and stoplight metrics.

The probability of profit is `(profit > 0).mean()` on the simulated sample. It is an estimate with Monte Carlo error, not an exact population probability; with 2,000 simulations, a 95% rule-of-thumb error band for a probability near 0.95 is about \\(\\pm 1.96\\sqrt{0.95 \\cdot 0.05 / 2000} \\approx \\pm 0.96\\) percentage points.

> [!WARNING]
>
> **Pitfall**
>
> Do not compare the chapter 2 profit mean to the chapter 1 baseline and call the difference “uncertainty cost” without checking the assumptions. Here rain reduces effective demand and spoilage raises purchases, so both a different mean and different variability contribute. Isolating individual effects comes with sensitivity analysis in chapter 9.

## Checkpoint

**Python checkpoint**: [`step-02-distributions.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-02-distributions.py>)  
**Portable YAML checkpoint**: [`step-02-distributions.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-02-distributions.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-02-distributions-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-02-distributions-diff.txt>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 15 nodes / 15 edges |
| Expected profit (`seed=42`, `nsim=2000`) | 1,434.90 USD |
| Probability of profit | 94.8% |
| Expected cups | 1,474.9 |
| Model hash | `8103c8249ce33b4e0c5d3339626caa15188523f8831f4902a83b91742b74ca67` |
| Result checksum | `6e6deb1f22739c76d79712e67b92e27fa25a41f04c0c95c91a318f44c0c0d7b8` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. Result checksums in the tables above were recorded on the Linux reference environment; the last bits of vectorized floating-point results can differ across operating systems or math libraries. On your own machine, compare the Python and YAML checkpoints with each other and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-02-distributions.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml --compact
```

The Python script and YAML file have the same model hash and, for fixed seed and `nsim`, the same result checksum. Floating-point summary values are shown to two decimals; use the stored result checksum for exact comparison.

## Common pitfalls

- **Negative or impossible draws.** A Normal demand distribution without truncation can produce negative cups or unrealistic extremes. Check the truncation bounds and inspect `result["daily_demand_base"].min()` and `.max()`.
- **Invalid truncation or parameters.** For `Normal`, `sigma` must be positive; for `Binomial`, `n` is an integer and `p` is in `[0, 1]`; for `Beta`, `alpha` and `beta` must be positive; lower truncation must be below upper. The validator reports the distribution node and a clear message.
- **Using `[0]` on the result.** After adding distributions, `result["monthly_profit"]` is an array. Use `.mean()`, `np.quantile(profit, 0.05)` or `float(result.percentile("monthly_profit", 0.5))`; direct indexing gives only the first simulation.
- **Forgetting independence.** This chapter assumes the four distributions are independent. Real demand, weather and spoilage may move together; chapter 5 introduces a target rank-correlation matrix.
- **Confusing the synthetic data with fitted parameters.** The data file is a teaching fixture, not an empirical sample of Riverbend Coffee. Chapter 7 fits candidate distributions and evaluates calibration explicitly.

## Exercises and further reading

1. **Change demand variability.** In your own copy set `sigma=6` and then `sigma=15` for `daily_demand_base`. Run with `seed=42` and compare expected profit, standard deviation and probability of profit. Which changes more: the mean or the spread?
2. **Change the rain frequency.** Set Binomial `p=0.10` and then `p=0.35`. Explain the direction of the effect on `effective_selling_days`, revenue and profit.
3. **Inspect the live distribution preview.** Open the chapter 2 checkpoint in the Workbench, select `spoilage_rate`, and compare the Beta density shape with the `variable_cost_per_cup` triangular density. Which has a longer right tail?
4. **Check simulation error.** Run the same model with `nsim=2000` and `nsim=8000` and compare the expected profit; use the standard error intuition from the theory section to explain the difference.

Further reading:

- [Distributions tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/distributions.html>) — catalog and additional families.
- [Fit distributions](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>) — estimating distributions from data.
- [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) and [convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>) — simulation error and batch means.
- [Synthetic sales data provenance](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/PROVENANCE.md>).
- [Previous chapter](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/01-problem-and-baseline.html>) · [Next chapter](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/03-formulas-and-capacity.html>)
