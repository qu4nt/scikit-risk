# Chapter 3: Safe formulas and capacity decisions

Chapter 2 modeled uncertainty but quietly assumed Riverbend Coffee can serve every cup customers want. A one-cart operation has a real daily limit: during a rush or a sunny Saturday, demand can exceed what Maya and her cart can prepare and serve.

This chapter introduces the **capacity constraint**, **lost sales**, **spoilage accounting** and **event indicators**. It also teaches the safe-formula rules that keep expressions predictable and secure.

## What you will build

The chapter 3 model adds one input, five formulas/outputs and an event indicator to the chapter 2 model:

- `daily_capacity_cups = 62` cups per open day;
- `monthly_capacity_cups = daily_capacity_cups * open_days` (1,612 cups);
- `served_cups = min(potential_cups, monthly_capacity_cups)`;
- `lost_sales_cups = max(potential_cups - monthly_capacity_cups, 0)`;
- `purchased_cups = served_cups / (1 - spoilage_rate)` (changed from `potential_cups` to `served_cups`);
- `spoilage_cups = purchased_cups - served_cups`;
- `monthly_revenue = served_cups * price_per_cup` (changed from `potential_cups`);
- `is_profitable = cart_operating_profit > 0`; and
- the terminal outputs `lost_sales_cups`, `spoilage_cups`, `is_profitable` and `monthly_profit`.

The resulting DAG has 21 nodes and 24 edges. `lost_sales_cups`, `spoilage_cups` and `is_profitable` are terminal output nodes so they can be inspected and summarized without being unused intermediate formulas.

## Learning goals

By the end of this chapter you will be able to:

- write safe vectorized expressions using arithmetic, `min`, `max`, comparisons and `where`;
- distinguish a vectorized formula from a row-wise operation;
- model a capacity constraint, served demand, lost sales and spoilage with explicit formulas;
- create indicator formulas and read event probabilities from simulation results;
- diagnose `unknown_variable`, `unsafe_expression` and `output_as_input` validation errors; and
- build and validate the chapter 3 model in Python, YAML/CLI and Workbench.

## Theory in context

### Capacity and served demand

Suppose monthly potential demand is \\(D\\) (from chapter 2) and monthly serving capacity is \\(C\_{\\text{month}}\\):

\\\[ C\_{\\text{month}} = c\_{\\text{day}} \\cdot N = 62 \\cdot 26 = 1{,}612 \\text{ cups} \\\]

Served demand is the smaller of demand and capacity:

\\\[ S = \\min(D, C\_{\\text{month}}) \\\]

Demand that cannot be served is:

\\\[ L = \\max(D - C\_{\\text{month}}, 0) \\\]

The `min` and `max` functions in the safe expression language operate elementwise on arrays, so these formulas apply to all 2,000 simulated months at once.

### Spoilage accounting

Let \\(s\\) be the spoilage rate. To end up with \\(S\\) sellable cups, the cart must purchase enough cups to account for the fraction that spoils:

\\\[ Q = \\frac{S}{1 - s} \\\]

The number of cups that spoil is:

\\\[ \\text{spoil} = Q - S \\\]

This is why changing `purchased_cups` from \\(D/(1-s)\\) in chapter 2 to \\(S/(1-s)\\) in chapter 3 makes economic sense: the cart only buys enough inventory to serve what capacity allows it to sell.

### Profit and event probability

Revenue and variable cost become:

\\\[ R = p S, \\qquad V = v Q \\\]

and profit is:

\\\[ \\Pi = R - V - F \\\]

The indicator:

\\\[ I = \\mathbf{1}\\{\\Pi \> 0\\} \\\]

is a boolean/output formula. Its sample mean \\(\\hat{\\Pr}(\\Pi \> 0)\\) is the simulated probability that a month is profitable. If your model uses `is_profitable` as an output, `result["is_profitable"].mean()` gives this estimate directly. It is the same idea as `result.probability_of_profit(...)` introduced systematically in chapter 8.

### Assumptions and limitations

- Capacity is modeled as a **monthly total** of 62 cups per open day times 26 open days. In reality capacity is per day; aggregating to a monthly cap is a teaching simplification. A later extension could draw daily demand and apply a daily cap inside a row-wise operation.
- Lost sales are treated as lost, not backordered or carried to another day.
- Purchases are based on served demand and the spoilage rate; there is no beginning inventory or waste from over-purchasing beyond spoilage.
- Rain, demand, cost and spoilage remain independent in this chapter.
- The model still excludes taxes, financing and the festival contract.

### Safe expressions and validation

Expressions are parsed with a safe abstract syntax tree evaluator. You can use arithmetic (`+`, `-`, `*`, `/`, `**`), comparisons (`>`, `>=`, `<`, `<=`, `==`, `!=`), boolean operators, conditional expressions via `where(condition, a, b)` and whitelisted functions such as `min`, `max`, `clip`, `abs`, `exp`, `log` and `sqrt`. You cannot import modules, access attributes, call arbitrary Python objects or use lambdas/comprehensions inside an expression.

The public `model.validate()` call returns a validation report. Useful examples from this chapter include:

| Mistake | Error code | What the reader sees |
| --- | --- | --- |
| Typo in a node name: `served_cupz` | `unknown_variable` | `Node 'lost_sales_cups' expression references unknown variable 'served_cupz' ...` |
| Attempting Python call/attribute access: `__import__('os').system('echo hi')` | `unsafe_expression` | `Node '...' has an invalid expression: Attribute, subscript and computed function calls are not allowed ...` |
| Feeding an output into another formula: `total_profit = monthly_profit + festival_profit` | `output_as_input` | `Output node 'monthly_profit' cannot be used as an input to node 'total_profit' ...` |

These messages include the node name and the offending expression position, so you can fix the model at the source. The [Model files guide](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>) documents the expression and schema rules in detail.

## Change the model, node by node

### Added and changed nodes

| Node | Kind | Unit | Purpose and rule |
| --- | --- | --- | --- |
| `daily_capacity_cups` | Input | cups/day | Maximum cups the one-cart setup can serve per open day (62). |
| `monthly_capacity_cups` | Formula | cups/month | `daily_capacity_cups * open_days`. |
| `served_cups` | Formula | cups/month | `min(potential_cups, monthly_capacity_cups)`. |
| `lost_sales_cups` | Output | cups/month | `max(potential_cups - monthly_capacity_cups, 0)`. |
| `purchased_cups` | Formula | cups/month | Changed to `served_cups / (1 - spoilage_rate)`. |
| `spoilage_cups` | Output | cups/month | `purchased_cups - served_cups`. |
| `monthly_revenue` | Formula | USD/month | Changed to `served_cups * price_per_cup`. |
| `is_profitable` | Output | boolean | `cart_operating_profit > 0`. |
| `monthly_profit` | Output | USD/month | `cart_operating_profit` (now after capacity and spoilage effects). |

Chapter 2 formulas for demand, rain, effective days and cost remain unchanged. `daily_capacity_cups` is a fixed input in this chapter; later chapters can compare scenarios with different capacity investments.

### Full DAG

![Riverbend Coffee chapter 3 DAG showing capacity, served cups, lost sales, spoilage and profitability outputs](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-03-capacity.svg>)

*Figure 3.1 — The chapter 3 model with 21 nodes and 24 edges. Capacity and spoilage now feed revenue, cost and profit formulas; `lost_sales_cups`, `spoilage_cups` and `is_profitable` are terminal outputs.*

The compact terminal DAG view shows the added capacity layers:

```
Model DAG: Riverbend Coffee: second cart and festival contract
21 nodes · 24 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Layers (left → right)
  Layer 0: ▭ open_days [Input] = 26  ▭ price_per_cup [Input] = 5.25  ▭ monthly_fixed_cost [Input] = 3600  ▭ rain_demand_factor [Input] = 0.75  ▭ daily_capacity_cups [Input] = 62  ⬡ daily_demand_base [Distribution] = normal(mu=60, sigma=10)[lower=25, upper=95]  ⬡ rainy_days [Distribution] = binomial(n=26, p=0.22)  ⬡ variable_cost_per_cup [Distribution] = triangular(left=1.35, mode=1.65, right=2.05)  ⬡ spoilage_rate [Distribution] = beta(alpha=2, beta=18)[lower=0.02, upper=0.16]
  Layer 1: ▱ effective_selling_days [Formula] = open_days - (1 - rain_demand_factor) * rainy_days  ▱ monthly_capacity_cups [Formula] = daily_capacity_cups * open_days
  Layer 2: ▱ potential_cups [Formula] = daily_demand_base * effective_selling_days
  Layer 3: ▱ served_cups [Formula] = min(potential_cups, monthly_capacity_cups)  ◉ lost_sales_cups [Output · output] = max(potential_cups - monthly_capacity_cups, 0)
  Layer 4: ▱ purchased_cups [Formula] = served_cups / (1 - spoilage_rate)  ▱ monthly_revenue [Formula] = served_cups * price_per_cup
  Layer 5: ▱ monthly_variable_cost [Formula] = purchased_cups * variable_cost_per_cup  ◉ spoilage_cups [Output · output] = purchased_cups - served_cups
  Layer 6: ▱ cart_operating_profit [Formula] = monthly_revenue - monthly_variable_cost - monthly_fixed_cost
  Layer 7: ◉ is_profitable [Output · output] = cart_operating_profit > 0  ◉ monthly_profit [Output · output] = cart_operating_profit
```

*Terminal Figure 3.2 — Compact view from `skrisk graph ... --compact`; full output including all 24 edge lines is in [`dag-step-03-capacity.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-03-capacity.txt>).*

### Diff from chapter 2

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml --compact
```

![Diff-highlighted DAG from chapter 2 to chapter 3 showing added capacity, served/lost sales, spoilage and profitability nodes](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-03-capacity-diff.svg>)

*Figure 3.3 — The diff view marks the added capacity input, formulas and output nodes with `[+]` and the changed formulas with `[~]`.*

Terminal diff summary:

```
Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (6): daily_capacity_cups, monthly_capacity_cups, served_cups, lost_sales_cups, spoilage_cups, is_profitable
  Removed nodes (0): (none)
  Changed nodes (2): purchased_cups (description, expression, inputs, dependencies), monthly_revenue (expression, inputs, dependencies)
  Unchanged nodes (13): open_days, price_per_cup, monthly_fixed_cost, rain_demand_factor, daily_demand_base, rainy_days, variable_cost_per_cup, spoilage_rate, effective_selling_days, potential_cups, monthly_variable_cost, cart_operating_profit, monthly_profit
```

See the complete terminal diff in [`dag-step-03-capacity-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-03-capacity-diff.txt>) and the full terminal graph in [`dag-step-03-capacity.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-03-capacity.txt>).

## Build it in Python

Start with the chapter 2 model (or the chapter 3 checkpoint skeleton), add the capacity input, and then add the formulas in dependency order.

### Add the capacity input and formula

```
model.add_input(
    "daily_capacity_cups", 62, "Maximum cups the one-cart setup can serve per day"
)
model.add_formula(
    "monthly_capacity_cups",
    "daily_capacity_cups * open_days",
    description="Monthly serving capacity (cups)",
)
```

### Add served and lost sales, then update spoilage purchases

```
model.add_formula(
    "served_cups",
    "min(potential_cups, monthly_capacity_cups)",
    description="Cups actually served after capacity limits",
)
model.add_output_formula(
    "lost_sales_cups",
    "max(potential_cups - monthly_capacity_cups, 0)",
    description="Demand that cannot be served because capacity is full",
)
model.add_formula(
    "purchased_cups",
    "served_cups / (1 - spoilage_rate)",
    description="Cups purchased to deliver served cups after spoilage",
)
model.add_output_formula(
    "spoilage_cups",
    "purchased_cups - served_cups",
    description="Cups spoiled before sale",
)
```

`lost_sales_cups` and `spoilage_cups` are outputs because they are terminal diagnostics that do not feed another formula. If you left them as ordinary formula nodes with no downstream use, validation would flag them as unreachable nodes. Making them outputs keeps the graph warning-free and makes them appear in the run summary table.

### Update revenue and add the event indicator

```
model.add_formula(
    "monthly_revenue",
    "served_cups * price_per_cup",
    description="Monthly beverage revenue (USD)",
)
model.add_output_formula(
    "is_profitable",
    "cart_operating_profit > 0",
    description="Indicator that monthly cart profit is positive",
)
model.add_output_formula(
    "monthly_profit",
    "cart_operating_profit",
    description="Monthly operating profit (USD)",
)
```

The `>` comparison is vectorized: `is_profitable` is a boolean NumPy array of length `nsim`. The model still uses `monthly_variable_cost`, `monthly_fixed_cost` and `cart_operating_profit` from chapter 2, with `purchased_cups` now based on served cups.

### Validate, run and inspect invariants

```
report = model.validate()
assert report.is_valid, [str(issue) for issue in report.errors]
result = model.run()

served = result["served_cups"]
lost = result["lost_sales_cups"]
potential = result["potential_cups"]
capacity = result["monthly_capacity_cups"]
profit = result["monthly_profit"]

assert (served <= potential + 1e-9).all()
assert (served <= capacity + 1e-9).all()
assert (lost >= -1e-9).all()
assert ((lost > 0) == (potential > capacity)).all()
assert result["is_profitable"].dtype == bool
assert (result["is_profitable"] == (profit > 0)).all()
```

These invariants encode the accounting logic: you cannot serve more than demand or capacity, lost sales cannot be negative, and the indicator must agree with the sign of profit.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-03-capacity.py
```

Expected summary:

```
Nodes: 21
Expected monthly profit: 1,280.94
Median monthly profit: 1,407.82
Probability of profit: 94.8%
Expected served cups: 1,429.8
Expected lost sales: 45.2 cups
Expected spoilage: 131.0 cups
Model hash: aab57bddd8cf3181860863528115b33b46128dcb982cec071991cf54a04a45ae
```

The full script is [`step-03-capacity.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-03-capacity.py>).

## Build it from YAML and the CLI

The portable checkpoint adds the same nodes. A focused fragment of the formulas and outputs:

```
formulas:
  monthly_capacity_cups:
    expression: daily_capacity_cups * open_days
    description: Monthly serving capacity (cups)
  served_cups:
    expression: min(potential_cups, monthly_capacity_cups)
    description: Cups actually served after capacity limits
  purchased_cups:
    expression: served_cups / (1 - spoilage_rate)
    description: Cups purchased to deliver served cups after spoilage
  monthly_revenue:
    expression: served_cups * price_per_cup
    description: Monthly beverage revenue (USD)
outputs:
  lost_sales_cups:
    expression: max(potential_cups - monthly_capacity_cups, 0)
    description: Demand that cannot be served because capacity is full
  spoilage_cups:
    expression: purchased_cups - served_cups
    description: Cups spoiled before sale
  is_profitable:
    expression: cart_operating_profit > 0
    description: Indicator that monthly cart profit is positive
  monthly_profit:
    expression: cart_operating_profit
    description: Monthly operating profit (USD)
```

Validate, inspect the diff and run:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml \
  --output /tmp/riverbend-step-03 --seed 42 --nsim 2000
```

The explicit `--output` directory receives `manifest.json`, `results.json`, `summary.csv` and `samples.csv`. The summary table includes `lost_sales_cups`, `spoilage_cups`, `is_profitable` and `monthly_profit`.

### Try a validation failure

You can reproduce the error behavior in Python without modifying the checkpoint:

```
from skrisk import Model
from skrisk.services import validate_model_object

broken = Model(seed=42, nsim=100)
broken.add_input("served_cups", 100)
broken.add_formula("bad_formula", "served_cupz * 5")
report = validate_model_object(broken)
print(report.is_valid)
for issue in report.errors:
    print(issue.code, issue.node, issue)
```

The first line is `False`; the error code is `unknown_variable` and the message names `served_cupz` and the node `bad_formula`. Try replacing the expression with `__import__('os').system('echo hi')` to see `unsafe_expression`, and try feeding an output into another output to see `output_as_input`. The Workbench shows the same messages in the node editor and **Validation** panel.

## Build it in the Workbench

### Start from the chapter 2 checkpoint

1. Open the **Model** page.
2. Enter `examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml` in **Model path** and click **Open model**.
3. Click **Add node**, set **Node name** to `daily_capacity_cups`, choose **Node type** `Input`, enter value `62`, description `Maximum cups the one-cart setup can serve per day`, and click **Save node**.

### Add the new formulas and outputs

For each new expression, use **Add node**, choose the right **Node type**, type the **Expression**, and check the inline formula preview before clicking **Save node**:

| Node | Node type | Expression |
| --- | --- | --- |
| `monthly_capacity_cups` | Formula | `daily_capacity_cups * open_days` |
| `served_cups` | Formula | `min(potential_cups, monthly_capacity_cups)` |
| `lost_sales_cups` | Output | `max(potential_cups - monthly_capacity_cups, 0)` |
| `spoilage_cups` | Output | `purchased_cups - served_cups` |
| `is_profitable` | Output | `cart_operating_profit > 0` |

Then select `purchased_cups` in the **Nodes** list and update its expression to `served_cups / (1 - spoilage_rate)`, and select `monthly_revenue` and update it to `served_cups * price_per_cup`. Click **Save node** after each edit.

Use the variable-picker buttons under **Expression** when names are long; they insert the exact node name and trigger formula validation. For an output such as `is_profitable`, keep **Output mode** on `Expression`; the output value can be a boolean array.

### Validate and inspect

Click **Validate model**. The expected state is **Valid model**, `0 error(s) · 0 warning(s)`, `21 nodes · 24 edges`. Save your work to `projects/riverbend-step-03.yaml` or inspect the checkpoint directly by opening `examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml`.

Try an error in the editor:

1. Select `lost_sales_cups` and add a typo in **Expression**, for example `max(potential_cups - monthly_capacity_cupz, 0)`.
2. The inline area shows a `Formula error [unknown_variable]: ...` message before you save.
3. Fix the name and confirm the green `Formula valid` message returns.
4. Click **Discard changes** if you want to return to the saved file, or click **Undo** to revert the structural edit.

![Workbench Model page showing the chapter 3 checkpoint with capacity, lost sales, spoilage and profitability outputs in a valid 21-node DAG preview](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-step-03.png>)

*Figure 3.4 — The chapter 3 Workbench preview. The output nodes are stadiums, capacity and served formulas are parallelograms and the validation panel reports no errors or warnings.*

## Run it and interpret the result

For `seed=42` and `nsim=2000`, the checkpoint gives:

| Metric | Chapter 2 | Chapter 3 | Interpretation |
| --- | ---: | ---: | --- |
| Expected monthly profit | 1,434.90 USD | 1,280.94 USD | Capacity limits and lower served revenue reduce mean profit |
| Median monthly profit | 1,416.75 USD | 1,407.82 USD | Median remains close because most months are below capacity |
| Probability of profit | 94.8% | 94.8% | About 5.2% of months still lose money |
| 5th percentile profit | \-11.45 USD | \-11.45 USD | Lower tail is unchanged when demand is low |
| Expected served cups | 1,474.9 | 1,429.8 | 45.2 cups/month are lost on average |
| Expected lost sales | 0 | 45.2 cups/month | Capacity binds in 29.4% of simulated months |
| Expected spoilage | n/a | 131.0 cups/month | Spoilage is counted from purchases, not demand |

The mean falls by about 154 USD when capacity is introduced, even though capacity binds in only about 29% of months. This illustrates why capacity planning matters: the constraint cuts off the upside on high-demand months. The median profit changes less because more than half of months are below the monthly capacity of 1,612 cups. The probability of profit is unchanged because the lost-sales reduction is not enough to push additional simulated months below zero at these assumptions.

Notice also that `is_profitable` is a boolean output; its mean is `0.9475`, which reads as 94.8% probability of profit. `lost_sales_cups` and `spoilage_cups` are output quantities you can inspect with `result` methods, run summaries or later report sections.

> [!WARNING]
>
> **Pitfall**
>
> The monthly capacity `62 * 26 = 1,612` cups is an aggregate teaching simplification. It does not prevent a single day from being over capacity while another day is under capacity. Use it to learn the accounting and event logic; a fully daily operational model would simulate each day separately (a natural row-wise extension later).

## Checkpoint

**Python checkpoint**: [`step-03-capacity.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-03-capacity.py>)  
**Portable YAML checkpoint**: [`step-03-capacity.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-03-capacity.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-03-capacity-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-03-capacity-diff.txt>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 21 nodes / 24 edges |
| Expected profit | 1,280.94 USD |
| Probability of profit | 94.8% |
| Expected served cups | 1,429.8 |
| Expected lost sales | 45.2 cups/month |
| Expected spoilage | 131.0 cups/month |
| Capacity binds | 29.4% of simulated months |
| Model hash | `aab57bddd8cf3181860863528115b33b46128dcb982cec071991cf54a04a45ae` |
| Result checksum | `73a913c648cb87e1f6fcbe8e9f011293f3907c36062fb3596c9d7d64da06e81f` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. Result checksums in the tables above were recorded on the Linux reference environment; the last bits of vectorized floating-point results can differ across operating systems or math libraries. On your own machine, compare the Python and YAML checkpoints with each other and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-03-capacity.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml --compact
```

## Common pitfalls

- **Using Python `min(list)` or conditional statements inside a safe expression.** The safe expression language supports elementwise `min(a, b)`, `max(a, b)` and `where(condition, true_value, false_value)`. Use those forms on arrays.
- **Trying to use imports, attributes or methods in a formula.** Expressions are intentionally data-only. `__import__`, attribute access and arbitrary calls produce `unsafe_expression` errors; use a registered operation (chapter 4 and 16) if you need custom logic.
- **Feeding `monthly_profit` into a later formula.** Output nodes cannot be dependencies; use the formula node `cart_operating_profit` as an intermediate and add a separate terminal output such as `total_profit` in chapter 4.
- **Leaving `lost_sales_cups`, `spoilage_cups` or `is_profitable` as unused formulas.** Validation warns about unreachable nodes. Make diagnostic quantities terminal output nodes or connect them to a downstream calculation.
- **Using `potential_cups` in the revenue formula after capacity is added.** Revenue should be based on `served_cups`; otherwise the model earns revenue on cups it cannot serve.
- **Checking only the mean.** `lost_sales_cups` has mean 45.2 but a 95th percentile of 271.6 cups and is zero in many months. Use the distribution and tail summaries, not only the average.

## Exercises and further reading

1. **Draw a capacity-sensitivity comparison.** Change `daily_capacity_cups` from 62 to 70 in your own copy, rerun with `seed=42`, and compute the new expected profit, expected lost sales and probability that capacity binds. Explain why the effect is nonlinear with respect to the capacity increase.
2. **Find a failing formula.** In your own model add a formula `broken = "min(potential_cups, monthly_capacity_cups"` (unbalanced parentheses) and inspect the validation report. Fix it, then try an unknown variable and observe the error code.
3. **Read the indicator as a probability.** Run the model with a different seed and compare `result["is_profitable"].mean()` with `(result["monthly_profit"] > 0).mean()`. They should be identical; explain why.
4. **Look at the lower tail.** Use `np.quantile(result["monthly_profit"], [0.05, 0.5, 0.95])` and compare with chapter 2. Which quantile changed most after capacity?

Further reading:

- [Model files and safe expressions](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>)
- [Row-wise operations and ragged values](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>)
- [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>)
- [Next chapter: A festival contract with row-wise operations](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/04-rowwise-festival.html>)
