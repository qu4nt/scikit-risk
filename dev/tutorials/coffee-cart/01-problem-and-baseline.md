# Chapter 1: The problem and the deterministic baseline

Maya, the owner of Riverbend Coffee, wants to know whether opening a second cart is worth the risk. Before adding uncertainty, financing or competition, we need a clean answer to a smaller question: **how much profit does the current cart make in a normal month if every assumption is fixed?**

This chapter builds that baseline as a DAG of inputs, safe formulas and one output. You will see the calculation in Python, portable YAML, the CLI and the Workbench.

## What you will build

A deterministic monthly profit model named **Riverbend Coffee: second cart and festival contract**. The model has 9 nodes, 10 edges and one output, `monthly_profit`.

At the baseline assumptions the cart:

- is open `26` selling days per month (closed Mondays);
- sells `60` cups per day;
- charges `5.25` USD per cup;
- pays `1.65` USD in ingredients and cup cost per cup; and
- pays `3,600` USD in monthly fixed costs (rent, permits and base staffing).

The arithmetic gives:

```
monthly_revenue       = 26 * 60 * 5.25                  = 8,190.00 USD
monthly_variable_cost = 26 * 60 * 1.65                  = 2,574.00 USD
monthly_profit        = 8,190 - 2,574 - 3,600           = 2,016.00 USD
```

Those numbers are simple enough to verify with a calculator, which is exactly why we build them first.

## Learning goals

By the end of this chapter you will be able to:

- turn a business statement into explicit input, formula and output nodes;
- explain fixed cost, variable cost and contribution margin in a monthly profit model;
- read a model DAG and its terminal `skrisk graph` view;
- create, validate and run the model with the public Python API and portable YAML;
- build the same model from the Workbench **Model** page; and
- check the `step-01-baseline` Python and YAML checkpoints against expected outputs.

## Theory in context

### From a business story to an equation

Let:

- \\(N\\) = `open_days`, the number of selling days in a month;
- \\(C\\) = `cups_per_day`, cups sold on each selling day;
- \\(p\\) = `price_per_cup`, revenue per cup in USD;
- \\(v\\) = `variable_cost_per_cup`, ingredient and cup cost per cup in USD; and
- \\(F\\) = `monthly_fixed_cost`, fixed monthly cost in USD.

Monthly revenue is:

\\\[ R = N \\cdot C \\cdot p \\\]

Monthly variable cost is:

\\\[ V = N \\cdot C \\cdot v \\\]

Operating profit is revenue minus variable cost minus fixed cost:

\\\[ \\Pi = R - V - F = N \\cdot C \\cdot (p - v) - F \\\]

The difference \\(p - v = 5.25 - 1.65 = 3.60\\) USD per cup is the **contribution margin**. Every cup sold contributes 3.60 USD toward fixed costs and profit. Once fixed costs are covered, additional cups add 3.60 USD each. Break-even demand is:

\\\[ C\_{\\text{break-even}} = \\frac{F}{N \\cdot (p - v)} = \\frac{3{,}600}{26 \\cdot 3.60} \\approx 38.46 \\text{ cups per day} \\\]

At 60 cups per day, the cart sells 21.54 cups per day above break-even. That interpretation matters more than the bare number 2,016: it tells Maya how much cushion the business has before a bad month becomes a loss.

### Assumptions and limits of the baseline

The chapter 1 model deliberately assumes:

- the cart is open 26 days each month and closed on Mondays;
- demand is exactly 60 cups every open day (no seasonality or weather);
- price and variable cost are fixed;
- fixed cost is 3,600 USD per month;
- there is no spoilage, capacity limit, festival contract, tax or financing cost; and
- every cup demanded is served.

These are **modeling assumptions**, not predictions. Chapters 2-4 relax them one at a time. Read the [Monte Carlo theory page](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) for the probability and simulation background used when fixed inputs are replaced by random variables.

### Directed acyclic graph interpretation

The equation can be drawn as nodes and directed edges. An input node has no dependencies. A formula node depends on every node it references in its expression. An output node is a terminal node used for summaries and reports. The graph is acyclic because all edges point from a dependency to a formula or output, so no node can depend on itself directly or indirectly.

The model is called a **DAG** (directed acyclic graph) even in chapter 1 when it has no random distributions. The same graph structure and validation rules carry forward into the probabilistic chapters.

## Change the model, node by node

### Why each node exists

| Node | Kind | Unit | Why it exists |
| --- | --- | --- | --- |
| `open_days` | Input | days/month | Controls how many selling days are in the month (26, closed Mondays). |
| `cups_per_day` | Input | cups/day | The chapter 1 deterministic demand assumption. |
| `price_per_cup` | Input | USD/cup | Translates cups into revenue. |
| `variable_cost_per_cup` | Input | USD/cup | Translates purchased/served cups into variable cost. |
| `monthly_fixed_cost` | Input | USD/month | Captures rent, permits and base staffing that do not vary per cup. |
| `monthly_revenue` | Formula | USD/month | Computes `open_days * cups_per_day * price_per_cup`. |
| `monthly_variable_cost` | Formula | USD/month | Computes `open_days * cups_per_day * variable_cost_per_cup`. |
| `cart_operating_profit` | Formula | USD/month | Combines revenue, variable cost and fixed cost. Kept as an intermediate so later chapters can reuse it when adding the festival contract. |
| `monthly_profit` | Output | USD/month | Terminal quantity summarized and reported in this chapter. |

Every node has a description and the model metadata maps each node to a unit. The validator checks that expressions reference known nodes, that no node is used before it is defined, that there are no cycles and that outputs are not used as inputs.

### From an empty model to the baseline DAG

Before this chapter there is no model. After adding the five inputs, three formulas and one output, the DAG has 9 nodes and 10 edges:

![Deterministic Riverbend Coffee baseline DAG with 9 nodes and 10 edges](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-01-baseline.svg>)

*Figure 1.1 — The chapter 1 deterministic baseline. All inputs are rectangles, the three formulas are parallelograms and `monthly_profit` is the single stadium output.*

Because this is the first checkpoint there is no previous model to diff against. Later chapters show a highlighted `--diff-from` view.

### Terminal view from `skrisk graph`

The following is the actual terminal output for the chapter 1 checkpoint:

```
Model DAG: Riverbend Coffee: second cart and festival contract
Description: Flagship Riverbend Coffee tutorial model; chapter 1 deterministic monthly cart profit baseline.
Authors: Riverbend Coffee tutorial
Organization: scikit-risk tutorials
Assumptions: The cart operates 26 selling days per month (closed Mondays)., The deterministic baseline sells 60 cups per day., The menu price is 5.25 USD per cup and variable cost is 1.65 USD per cup., Monthly fixed cost is 3,600 USD (rent, permits, base staffing)., The baseline excludes taxes, financing, spoilage and weather variation.
Citations: Riverbend Coffee synthetic teaching dataset and tutorial (2026).
Units: cart_operating_profit: USD, monthly_fixed_cost: USD, monthly_profit: USD, monthly_revenue: USD, monthly_variable_cost: USD
9 nodes · 10 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Layers (left → right)
  Layer 0
    ▭ open_days [Input] = 26
      Selling days in a month (closed Mondays)
    ▭ cups_per_day [Input] = 60
      Deterministic cups sold per open day
    ▭ price_per_cup [Input] = 5.25
      Menu price per cup (USD)
    ▭ variable_cost_per_cup [Input] = 1.65
      Ingredients and cup cost per cup (USD)
    ▭ monthly_fixed_cost [Input] (USD) = 3600
      Monthly fixed cost (USD)
  Layer 1
    ▱ monthly_revenue [Formula] (USD) = open_days * cups_per_day * price_per_cup
      Monthly beverage revenue (USD)
    ▱ monthly_variable_cost [Formula] (USD) = open_days * cups_per_day * variable_cost_per_cup
      Monthly ingredient and cup cost (USD)
  Layer 2
    ▱ cart_operating_profit [Formula] (USD) = monthly_revenue - monthly_variable_cost - monthly_fixed_cost
      Monthly operating profit before festival contract (USD)
  Layer 3
    ◉ monthly_profit [Output, output] (USD) = cart_operating_profit
      Deterministic monthly operating profit (USD)

Edges (10)
  open_days ──▶ monthly_revenue
  cups_per_day ──▶ monthly_revenue
  price_per_cup ──▶ monthly_revenue
  open_days ──▶ monthly_variable_cost
  cups_per_day ──▶ monthly_variable_cost
  variable_cost_per_cup ──▶ monthly_variable_cost
  monthly_revenue ──▶ cart_operating_profit
  monthly_variable_cost ──▶ cart_operating_profit
  monthly_fixed_cost ──▶ cart_operating_profit
  cart_operating_profit ──▶ monthly_profit
```

*Terminal Figure 1.1 — Generated with `uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml`. The layer numbers show evaluation depth from left to right.*

## Build it in Python

Create a file for your work (or edit your own copy of the checkpoint). Add the model step by step and read the comment beside each call.

### Step 1: Create the model and metadata

```
from skrisk import Model

model = Model(
    seed=42,
    nsim=2_000,
    metadata={
        "name": "riverbend-coffee",
        "title": "Riverbend Coffee: second cart and festival contract",
        "description": (
            "Flagship Riverbend Coffee tutorial model; chapter 1 deterministic "
            "monthly cart profit baseline."
        ),
        "authors": ["Riverbend Coffee tutorial"],
        "organization": "scikit-risk tutorials",
        "assumptions": [
            "The cart operates 26 selling days per month (closed Mondays).",
            "The deterministic baseline sells 60 cups per day.",
            "The menu price is 5.25 USD per cup and variable cost is 1.65 USD per cup.",
            "Monthly fixed cost is 3,600 USD (rent, permits, base staffing).",
            "The baseline excludes taxes, financing, spoilage and weather variation.",
        ],
        "units": {
            "monthly_revenue": "USD",
            "monthly_variable_cost": "USD",
            "monthly_fixed_cost": "USD",
            "cart_operating_profit": "USD",
            "monthly_profit": "USD",
        },
    },
)
```

`Model` stores the seed and simulation count, but no random draws happen yet. The metadata is not decoration: it appears in `skrisk graph`, report bundles and run manifests.

### Step 2: Add the fixed inputs

```
model.add_input("open_days", 26, "Selling days in a month (closed Mondays)")
model.add_input("cups_per_day", 60, "Deterministic cups sold per open day")
model.add_input("price_per_cup", 5.25, "Menu price per cup (USD)")
model.add_input("variable_cost_per_cup", 1.65, "Ingredients and cup cost per cup (USD)")
model.add_input("monthly_fixed_cost", 3_600.0, "Monthly fixed cost (USD)")
```

Each call takes a unique `snake_case` name, a value accepted by the model schema, and a description. The value can be a number, list or mapping; later chapters will also use mapping inputs for operation parameters.

### Step 3: Add formulas and the terminal output

```
model.add_formula(
    "monthly_revenue",
    "open_days * cups_per_day * price_per_cup",
    description="Monthly beverage revenue (USD)",
)
model.add_formula(
    "monthly_variable_cost",
    "open_days * cups_per_day * variable_cost_per_cup",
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
    description="Deterministic monthly operating profit (USD)",
)
```

`add_formula()` creates a non-terminal formula node. `add_output_formula()` creates a terminal output node. The expression engine parses these strings with a safe abstract syntax tree evaluator: arithmetic, comparisons, conditionals and whitelisted functions are allowed, while arbitrary Python calls and attribute access are rejected. Those rules become especially important in chapter 3.

### Step 4: Validate and run

```
report = model.validate()
assert report.is_valid, [str(issue) for issue in report.errors]

result = model.run()
monthly_profit = float(result["monthly_profit"])
print(f"Monthly profit: {monthly_profit:,.2f} USD")
```

Because the baseline has no distributions, the result for `monthly_profit` is a single deterministic number: `2,016.00`. This is why the example uses `float(result["monthly_profit"])` rather than indexing an array. Once chapter 2 adds distributions, the same result access returns a NumPy array of 2,000 observations.

The complete standalone script is [`step-01-baseline.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-01-baseline.py>). Run it with:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-01-baseline.py
```

Expected summary:

```
Nodes: 9
Monthly revenue: 8,190.00
Monthly variable cost: 2,574.00
Monthly profit: 2,016.00
Model hash: 38cddff77298275279c5b778cd3fcc44eedb663ec274ad504984dba5d8c5dab5
```

## Build it from YAML and the CLI

The portable YAML checkpoint has the same model definition. A focused excerpt shows the structure (the complete file is [`step-01-baseline.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml>)):

```
format_version: 1
seed: 42
nsim: 2000
inputs:
  open_days:
    value: 26
    description: Selling days in a month (closed Mondays)
  cups_per_day:
    value: 60
    description: Deterministic cups sold per open day
  price_per_cup:
    value: 5.25
    description: Menu price per cup (USD)
  variable_cost_per_cup:
    value: 1.65
    description: Ingredients and cup cost per cup (USD)
  monthly_fixed_cost:
    value: 3600.0
    description: Monthly fixed cost (USD)
formulas:
  monthly_revenue:
    expression: open_days * cups_per_day * price_per_cup
    description: Monthly beverage revenue (USD)
  monthly_variable_cost:
    expression: open_days * cups_per_day * variable_cost_per_cup
    description: Monthly ingredient and cup cost (USD)
  cart_operating_profit:
    expression: monthly_revenue - monthly_variable_cost - monthly_fixed_cost
    description: Monthly operating profit before festival contract (USD)
outputs:
  monthly_profit:
    expression: cart_operating_profit
    description: Deterministic monthly operating profit (USD)
```

Validate it from the repository root:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
```

The command prints:

```
Valid model: examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
```

Run the portable model with an explicit output directory. The CLI never writes to the current working directory unless you pass `--output`:

```
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml \
  --output /tmp/riverbend-step-01 --seed 42 --nsim 2000
```

The summary table reports `monthly_profit` with mean, median, minimum, maximum, P05 and P95 all equal to `2,016` because the model is deterministic. The run also writes `manifest.json`, `results.json`, `summary.csv` and `samples.csv` in the output directory.

Inspect the DAG in the terminal or export an SVG:

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml \
  --format svg --output /tmp/riverbend-step-01.svg
```

## Build it in the Workbench

This is the complete graphical path. It uses actual controls from the current Workbench; no manual YAML editing is required.

> [!NOTE]
>
> **Workbench path**
>
> The Workbench does not have a "new empty file" button. Start from the built-in **Starter model** template, then remove its three example nodes. This gives you a clean draft without touching the filesystem until you click **Save model**.

### 1\. Launch the Workbench

```
uv sync --locked --extra ui
uv run skrisk ui --workspace . --no-show
```

Open `http://127.0.0.1:8080` and select **Model** in the left navigation.

### 2\. Start a clean draft and edit metadata

1. Under **Reference templates**, find the **Starter model** card and click **Use template**. The editor reports `Created starter draft (unsaved)`.
2. In the **Nodes** list, select `revenue`, then click **Delete node** in the **Node editor**. Repeat for `demand`, then `unit_price`. The DAG preview becomes empty and the **Validation** panel prompts you to add outputs.
3. In the **Metadata editor**, enter the title `Riverbend Coffee: second cart and festival contract`, the description, the author `Riverbend Coffee tutorial` and the baseline assumptions. Keep each assumption on its own line in the **Assumptions (one per line)** field.

### 3\. Add the five inputs

Click **Add node** and fill the **Node editor** for each input. For example, for `open_days`:

| Field | Value |
| --- | --- |
| **Node name** | `open_days` |
| **Node type** | `Input` |
| **Description** | `Selling days in a month (closed Mondays)` |
| **Value** | `26` |

Click **Save node**. Repeat with **Add node** for:

| Node name | Value | Description |
| --- | --- | --- |
| `cups_per_day` | `60` | `Deterministic cups sold per open day` |
| `price_per_cup` | `5.25` | `Menu price per cup (USD)` |
| `variable_cost_per_cup` | `1.65` | `Ingredients and cup cost per cup (USD)` |
| `monthly_fixed_cost` | `3600` | `Monthly fixed cost (USD)` |

After each save the **DAG preview** updates and the **Nodes** list grows.

### 4\. Add the formulas and output

For each formula, click **Add node**, set **Node type** to `Formula`, enter the **Expression** and optionally use the **Variable picker** buttons to insert a node name into the expression:

| Node name | Expression | Description |
| --- | --- | --- |
| `monthly_revenue` | `open_days * cups_per_day * price_per_cup` | `Monthly beverage revenue (USD)` |
| `monthly_variable_cost` | `open_days * cups_per_day * variable_cost_per_cup` | `Monthly ingredient and cup cost (USD)` |
| `cart_operating_profit` | `monthly_revenue - monthly_variable_cost - monthly_fixed_cost` | `Monthly operating profit before festival contract (USD)` |

As you type a formula, the inline validator under the expression shows `Formula valid · variables: ...` when all references resolve. Click **Save node**.

Finally add the output:

1. Click **Add node**.
2. Set **Node name** to `monthly_profit`.
3. Set **Node type** to `Output`; leave **Output mode** on `Expression`.
4. Enter `cart_operating_profit` in **Expression**, set the description `Deterministic monthly operating profit (USD)`, and click **Save node**.

### 5\. Validate and save

Click **Validate model** in the metadata card. The **Validation** card should show **Valid model**, `0 error(s) · 0 warning(s)`, and the DAG summary should show `9 nodes · 10 edges`.

Set **Save path (workspace-relative)** to `projects/riverbend-step-01.yaml`, click **Save model**, and expect `Saved projects/riverbend-step-01.yaml`. To compare with the tutorial checkpoint instead, enter `examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml` in **Model path** and click **Open model**.

![Workbench Model page showing the chapter 1 baseline DAG with 9 nodes, a valid model status and Download DAG controls](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-step-01.png>)

*Figure 1.2 — The chapter 1 checkpoint opened in the Workbench. Notice the rectangle inputs, parallelogram formulas, stadium output, edge labels and the shared visual-language legend above the graph.*

### 6\. Run it in the Workbench (optional)

The **Run** page can run the saved checkpoint or the opened checkpoint path. Choose **Run** in the navigation, verify the model path, set the seed to `42` and the simulation count to `2000`, choose an explicit workspace output directory such as `runs/riverbend-step-01`, and click **Run simulation**. The summary table shows `monthly_profit` equal to `2,016`; the output directory receives the same manifest/result artifacts as the CLI because both call the shared service and simulation engine.

## Run it and interpret the result

The Python, YAML/CLI and Workbench paths all produce the same number:

| Quantity | Value | Interpretation |
| --- | ---: | --- |
| `monthly_revenue` | 8,190.00 USD | Revenue from 1,560 cups at 5.25 USD |
| `monthly_variable_cost` | 2,574.00 USD | Cost of 1,560 cups at 1.65 USD |
| `monthly_fixed_cost` | 3,600.00 USD | Monthly fixed cost |
| `monthly_profit` | 2,016.00 USD | Operating profit at the baseline |
| Contribution margin | 3.60 USD/cup | Profit before fixed cost per cup |
| Break-even demand | 38.46 cups/day | Demand needed for zero monthly profit |

The key insight is not the precise 2,016 USD number; it is the structure of the decision. At 60 cups per day the cart has a 21.5-cup-per-day cushion above break-even. Whether that cushion is safe depends on how much demand, weather, cost and spoilage vary. That is the question chapter 2 starts to answer.

> [!WARNING]
>
> **Pitfall**
>
> The baseline is a **deterministic arithmetic model**, not a forecast and not a Monte Carlo result. Do not interpret P05 or P95 as risk ranges here: they all equal 2,016 because there is no randomness yet.

## Checkpoint

**Python checkpoint**: [`step-01-baseline.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-01-baseline.py>)  
**Portable YAML checkpoint**: [`step-01-baseline.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Node count | 9 nodes |
| Edge count | 10 edges |
| Output | `monthly_profit = 2,016.00` |
| Model hash | `38cddff77298275279c5b778cd3fcc44eedb663ec274ad504984dba5d8c5dab5` |
| Result checksum (`seed=42`, `nsim=2000`) | `5d236e5e711386bc6033b92c1df614f025146a7bb1829cd85c7a5d5d3a3c53fb` |

Verify your work from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-01-baseline.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
```

Compare your outputs with the expected table. If you modified the model yourself, your model hash will change even if the baseline profit is the same; use the hash check when you want to compare an exact copy.

## Common pitfalls

- **Using `monthly_profit` as an input to another formula.** Outputs are terminal in scikit-risk. Keep reusable arithmetic in a separate formula node such as `cart_operating_profit`, then reference that formula from `monthly_profit`. A dependency on an output raises an `output_as_input` validation error.
- **Mixing units.** `open_days * cups_per_day * price_per_cup` is USD; mixing a per-day value with a monthly total without multiplying by the number of days is a common modeling error. Check the unit column in the node table.
- **Expecting an array from a deterministic model.** With no distribution nodes, `result["monthly_profit"]` is a scalar. `result["monthly_profit"][0]` raises `TypeError`; convert with `float(result["monthly_profit"])` instead.
- **Forgetting fixed costs.** Fixed costs do not vary with cups, but they are real cash costs in the monthly decision. Excluding them overstates profit and changes the break-even interpretation.
- **Leaving the starter template nodes in place.** The **Starter model** has `unit_price`, `demand` and `revenue`. Delete all three before adding the Riverbend nodes, otherwise old nodes remain in the graph and validation may show extra outputs or warnings.

## Exercises and further reading

1. **Check the break-even calculation.** Change `monthly_fixed_cost` to `4,000` in your own copy and calculate how many cups per day are needed to break even. Verify your answer by running the model and seeing whether monthly profit is positive or negative.
2. **Change the price.** Raise `price_per_cup` by 0.50 USD while holding other inputs fixed. What is the new monthly profit? What happens to the contribution margin and break-even demand?
3. **Read the graph as a plan.** Before chapter 2, write down which of the five fixed inputs you expect to become uncertain in real life, and why. You will replace several of them with distributions in the next chapter.

Further reading:

- [Your first model](<https://qu4nt.github.io/scikit-risk/dev/tutorials/first-model.html>) — a shorter standalone model tutorial.
- [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) — random variables and repeated sampling.
- [Model DAG representation](<https://qu4nt.github.io/scikit-risk/dev/guides/model-dag.html>) — visual language and CLI graph options.
- [Next chapter: First uncertainty](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/02-distributions.html>)
