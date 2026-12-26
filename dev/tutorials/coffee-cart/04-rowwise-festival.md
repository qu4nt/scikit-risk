# Chapter 4: A festival contract with row-wise operations

Riverbend Coffee has a second opportunity: bidding for a seasonal festival catering contract. The guild chooses the lowest valid quote among competing vendors. Maya must decide what to quote: a higher quote earns more if she wins but makes winning less likely, and preparing the quote costs money whether or not she wins.

This chapter adds the festival decision to the cart model. It introduces **row-wise operations**, ragged arrays and deterministic per-observation random number generation, using the built-in `competing_bids` and `beats_competing_bids` operations.

## What you will build

Starting from the chapter 3 model, you will add:

- inputs for the quote and competition:
- `festival_quote = 4,200` USD;
- `festival_base_bid = 3,800` USD;
- `festival_competitor_multipliers = {"left": 0.95, "mode": 1.15, "right": 1.45}`;
- `festival_quote_prep_cost = 450` USD;
- two distributions:
- `festival_num_competitors ~ Binomial(n=4, p=0.50)`;
- `festival_delivery_cost ~ Triangular(1500, 1900, 2500)` USD;
- two row-wise operations:
- `festival_competing_bids` using built-in `competing_bids`;
- `festival_win` using built-in `beats_competing_bids`;
- one festival profit formula:
- `festival_profit = where(festival_win, festival_quote - festival_delivery_cost, 0) - festival_quote_prep_cost`;
- one new terminal output:
- `total_profit = cart_operating_profit + festival_profit`.

The existing `monthly_profit` output remains the cart-only profit. The finished core model has 31 nodes and 35 edges, with zero validation errors and zero warnings.

## Learning goals

By the end of this chapter you will be able to:

- explain when a calculation needs a **row-wise** operation instead of a vectorized formula;
- describe how ragged arrays represent a variable number of competitor bids per simulated month;
- use the built-in `competing_bids` and `beats_competing_bids` operations with explicit input mappings and `rowwise=True`;
- explain deterministic per-observation RNG streams and why row-wise nodes are reproducible;
- model a conditional festival profit with sunk quote-preparation cost and a separate delivery cost; and
- read festival win probability and expected contribution in the chapter 4 checkpoint.

## Theory in context

### The festival decision

Let:

- \\(q = 4{,}200\\) USD be Riverbend's festival quote (`festival_quote`);
- \\(B = 3{,}800\\) USD be the reference bid (`festival_base_bid`);
- \\(K \\sim \\text{Binomial}(4, 0.50)\\) be the number of competing vendors (`festival_num_competitors`);
- \\(M\_i \\sim \\text{Triangular}(0.95, 1.15, 1.45)\\) for each competitor \\(i = 1, \\ldots, K\\), represented by `festival_competitor_multipliers`;
- competitor quote \\(i\\) be \\(X\_i = B M\_i\\); and
- \\(D\_{\\text{fest}} \\sim \\text{Triangular}(1500, 1900, 2500)\\) USD be delivery cost if Riverbend wins (`festival_delivery_cost`).

The win indicator is:

\\\[ W = \\mathbf{1}\\left\\{ q \< \\min\_{i=1,\\ldots,K} X\_i \\right\\} \\\]

If there are no competitors (\\(K=0\\)), the minimum over an empty set is treated as infinity, so Riverbend wins. The built-in `beats_competing_bids` operation implements exactly this logic for a ragged array of bids.

The festival contribution is:

\\\[ \\Pi\_{\\text{fest}} = \\mathbf{1}\\{W\\}\\,(q - D\_{\\text{fest}}) - C\_{\\text{prep}} \\\]

where \\(C\_{\\text{prep}} = 450\\) USD is paid regardless of the outcome. The quote preparation cost is *sunk* once the quote is submitted; delivery cost occurs only if Riverbend wins. Total monthly profit is:

\\\[ \\Pi\_{\\text{total}} = \\Pi\_{\\text{cart}} + \\Pi\_{\\text{fest}} \\\]

### Why row-wise operations are needed

Most scikit-risk nodes are **vectorized**: they receive NumPy arrays for a chunk of simulated months and return arrays of matching length. That works beautifully for arithmetic such as `served_cups * price_per_cup`.

The competition calculation is different. Each simulated month can have a different number of competitors: 0, 1, 2, 3 or 4. Therefore each month needs a different-length list of bids. A rectangular NumPy array would force padding or a fixed length, and a vectorized call cannot easily loop over variable-length arrays. A **row-wise** operation is called once per simulated observation:

- for a row with \\(K=0\\), `competing_bids` returns an empty array;
- for a row with \\(K=3\\), it returns an array of three competitor quotes;
- the result stored in the simulation has dtype `object`, with one entry per observation.

The downstream `festival_win` operation is also row-wise because it consumes one ragged bid array per observation and returns one boolean per observation. Once the result is reduced to scalar/boolean arrays, normal vectorized formulas can use it. This is the recommended pattern: keep row-wise nodes small and use them only for genuinely ragged, variable-size or per-observation calculations.

See [Row-wise operations and ragged values](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>) for the full semantics, performance guidance and validation rules.

### Deterministic RNG per row

`competing_bids` declares an `rng` keyword parameter. When `rowwise=True`, the engine injects a fresh deterministic `numpy.random.Generator` for each observation, derived from the model seed, the operation node name and the absolute observation index. That means:

- repeated runs with the same seed give identical bids and festival profits;
- changing `chunk_size` or `workers` does not change the result;
- increasing `nsim` keeps earlier observations unchanged; and
- renaming the operation creates a new RNG stream.

Never use NumPy's global random state inside a row-wise callable. The built-in `competing_bids` operation uses the injected `rng` correctly and raises an actionable error if called without a deterministic generator.

### Assumptions and limitations

- Competitor bids are independent triangular multiples of the 3,800 USD reference bid; there is no correlation with Riverbend's cart demand or cost (chapter 5 can add correlation for shared inputs).
- Riverbend's quote is fixed at 4,200 USD in this chapter. Chapter 10 sweeps quotes and compares strategies.
- The quote preparation cost 450 USD is sunk whether or not the contract is won.
- The festival delivery cost applies only on a win; the model has no capacity interaction between festival delivery and cart staffing in chapters 0-4.
- `beats_competing_bids` returns a boolean win indicator, not the cheapest competitor bid. If you want to inspect the minimum competitor quote, add a small row-wise helper later and register it as an operation.

## Change the model, node by node

### New inputs, distributions, operations and formulas

| Node | Kind | Unit | Why it exists / rule |
| --- | --- | --- | --- |
| `festival_quote` | Input | USD | Riverbend's submitted festival quote (4,200). |
| `festival_base_bid` | Input | USD | Reference quote used to scale competitor bids (3,800). |
| `festival_competitor_multipliers` | Input | mapping | `{"left": 0.95, "mode": 1.15, "right": 1.45}` passed to `competing_bids`. |
| `festival_quote_prep_cost` | Input | USD | Sunk cost to prepare the quote (450). |
| `festival_num_competitors` | Distribution | vendors | Binomial(`n=4`, `p=0.50`). |
| `festival_delivery_cost` | Distribution | USD | Triangular(`1500`, `1900`, `2500`) if the contract is won. |
| `festival_competing_bids` | Operation (row-wise) | USD | Built-in `competing_bids`; returns one ragged array of competitor quotes per simulated month. |
| `festival_win` | Operation (row-wise) | boolean | Built-in `beats_competing_bids`; true when `festival_quote` is lower than every competitor bid (or there are none). |
| `festival_profit` | Formula | USD | `where(festival_win, festival_quote - festival_delivery_cost, 0) - festival_quote_prep_cost`. |
| `total_profit` | Output | USD | `cart_operating_profit + festival_profit`; combined cart and festival profit. |

The existing cart nodes from chapter 3 are unchanged except that `monthly_profit` now has the description "Monthly cart operating profit excluding festival contract (USD)" so readers do not confuse it with `total_profit`.

### Full DAG

![Riverbend Coffee chapter 4 DAG with row-wise festival competitor bids, win indicator, festival profit and total profit](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-04-festival.svg>)

*Figure 4.1 — The chapter 4 core model has 31 nodes and 35 edges. The two rounded-rectangle operations carry rowwise badges; `monthly_profit` and `total_profit` are separate terminal outputs.*

The compact terminal DAG view shows the rowwise festival branch:

```
Model DAG: Riverbend Coffee: second cart and festival contract
31 nodes · 35 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Layers (left → right)
  Layer 0: ▭ open_days [Input] = 26  ▭ price_per_cup [Input] = 5.25  ▭ monthly_fixed_cost [Input] = 3600  ▭ rain_demand_factor [Input] = 0.75  ▭ daily_capacity_cups [Input] = 62  ▭ festival_quote [Input] = 4200  ▭ festival_base_bid [Input] = 3800  ▭ festival_competitor_multipliers [Input] = {left: 0.95, mode: 1.15, right: 1.45}  ▭ festival_quote_prep_cost [Input] = 450  ⬡ daily_demand_base [Distribution] = normal(mu=60, sigma=10)[lower=25, upper=95]  ⬡ rainy_days [Distribution] = binomial(n=26, p=0.22)  ⬡ variable_cost_per_cup [Distribution] = triangular(left=1.35, mode=1.65, right=2.05)  ⬡ spoilage_rate [Distribution] = beta(alpha=2, beta=18)[lower=0.02, upper=0.16]  ⬡ festival_num_competitors [Distribution] = binomial(n=4, p=0.5)  ⬡ festival_delivery_cost [Distribution] = triangular(left=1500, mode=1900, right=2500)
  Layer 1: ▱ effective_selling_days [Formula] = open_days - (1 - rain_demand_factor) * rainy_days  ▱ monthly_capacity_cups [Formula] = daily_capacity_cups * open_days  ▢ festival_competing_bids [Operation · rowwise] = competing_bids(base_bid=festival_base_bid, num_competitors=festival_num_competitors, param_competitors=festival_competitor_multipliers)
  Layer 2: ▱ potential_cups [Formula] = daily_demand_base * effective_selling_days  ▢ festival_win [Operation · rowwise] = beats_competing_bids(competing_bids=festival_competing_bids, my_bid=festival_quote)
  Layer 3: ▱ served_cups [Formula] = min(potential_cups, monthly_capacity_cups)  ▱ festival_profit [Formula] = where(festival_win, festival_quote - festival_delivery_cost, 0) - festival_quote_prep_cost  ◉ lost_sales_cups [Output · output] = max(potential_cups - monthly_capacity_cups, 0)
  Layer 4: ▱ purchased_cups [Formula] = served_cups / (1 - spoilage_rate)  ▱ monthly_revenue [Formula] = served_cups * price_per_cup
  Layer 5: ▱ monthly_variable_cost [Formula] = purchased_cups * variable_cost_per_cup  ◉ spoilage_cups [Output · output] = purchased_cups - served_cups
  Layer 6: ▱ cart_operating_profit [Formula] = monthly_revenue - monthly_variable_cost - monthly_fixed_cost
  Layer 7: ◉ is_profitable [Output · output] = cart_operating_profit > 0  ◉ monthly_profit [Output · output] = cart_operating_profit  ◉ total_profit [Output · output] = cart_operating_profit + festival_profit
```

*Terminal Figure 4.2 — Compact view from `skrisk graph ... --compact`; full output including all 35 edge lines is in [`dag-step-04-festival.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-04-festival.txt>).*

### Diff from chapter 3

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml --compact
```

![Diff-highlighted DAG from chapter 3 to chapter 4 showing added festival inputs, distributions, row-wise operations and total profit output](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-04-festival-diff.svg>)

*Figure 4.3 — The diff view highlights the 10 added festival nodes with `[+]` and shows mapped operation edges with parameter labels such as `param_competitors`, `num_competitors` and `base_bid`.*

Terminal diff summary:

```
Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (10): festival_quote, festival_base_bid, festival_competitor_multipliers, festival_quote_prep_cost, festival_num_competitors, festival_delivery_cost, festival_profit, festival_competing_bids, festival_win, total_profit
  Removed nodes (0): (none)
  Changed nodes (1): monthly_profit (description)
  Unchanged nodes (20): open_days, price_per_cup, monthly_fixed_cost, rain_demand_factor, daily_capacity_cups, daily_demand_base, rainy_days, variable_cost_per_cup, spoilage_rate, effective_selling_days, potential_cups, monthly_capacity_cups, served_cups, purchased_cups, monthly_revenue, monthly_variable_cost, cart_operating_profit, lost_sales_cups, spoilage_cups, is_profitable
```

The complete terminal text is [`dag-step-04-festival-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-04-festival-diff.txt>) and the full graph text is [`dag-step-04-festival.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-04-festival.txt>).

## Build it in Python

### Festival inputs and distributions

```
model.add_input(
    "festival_quote", 4_200.0, "Riverbend Coffee festival catering quote (USD)"
)
model.add_input(
    "festival_base_bid",
    3_800.0,
    "Reference festival quote used to scale competitors (USD)",
)
model.add_input(
    "festival_competitor_multipliers",
    {"left": 0.95, "mode": 1.15, "right": 1.45},
    "Triangular multipliers for competing festival quotes",
)
model.add_input(
    "festival_quote_prep_cost",
    450.0,
    "Cost paid to prepare and submit the festival quote (USD)",
)
model.add_distribution(
    "festival_num_competitors",
    Binomial(n=4, p=0.50),
    description="Number of competing festival vendors",
)
model.add_distribution(
    "festival_delivery_cost",
    Triangular(left=1_500.0, mode=1_900.0, right=2_500.0),
    description="Cost to deliver the festival contract if won (USD)",
)
```

The mapping input `festival_competitor_multipliers` stores the triangular parameters for competitor quotes. In a portable YAML file it appears as a normal YAML mapping under `inputs.festival_competitor_multipliers.value`.

### Row-wise built-in operations

The operation name is the key to the built-in implementation; the mapping connects Python parameter names to model node names:

```
model.add_operation(
    "festival_competing_bids",
    "competing_bids",
    {
        "param_competitors": "festival_competitor_multipliers",
        "num_competitors": "festival_num_competitors",
        "base_bid": "festival_base_bid",
    },
    description="Ragged array of competing festival quotes per observation (USD)",
    rowwise=True,
)
model.add_operation(
    "festival_win",
    "beats_competing_bids",
    {
        "competing_bids": "festival_competing_bids",
        "my_bid": "festival_quote",
    },
    description="True when Riverbend's festival quote beats every competitor",
    rowwise=True,
)
```

Notice that the second operation maps the parameter name `my_bid` (the operation's public parameter) to the node name `festival_quote`. Mapped input names appear as edge labels in the DAG diff and make the reuse of the built-in operation clear. Both operations must set `rowwise=True`: `competing_bids` needs the per-observation `rng` injection, and `festival_win` consumes the ragged bid array one observation at a time.

### Festival profit and total profit

```
model.add_formula(
    "festival_profit",
    "where(festival_win, festival_quote - festival_delivery_cost, 0) - festival_quote_prep_cost",
    description="Festival contribution after delivery and quote preparation costs (USD)",
)
model.add_output_formula(
    "monthly_profit",
    "cart_operating_profit",
    description="Monthly cart operating profit excluding festival contract (USD)",
)
model.add_output_formula(
    "total_profit",
    "cart_operating_profit + festival_profit",
    description="Combined monthly cart and festival profit (USD)",
)
```

`where(condition, value_if_true, value_if_false)` chooses elementwise whether delivery cost is incurred. The preparation cost is subtracted outside `where`, so it is paid even when `festival_win` is false. `total_profit` uses the formula `cart_operating_profit`, not the `monthly_profit` output, because outputs cannot feed other nodes.

### Validate, run and inspect the ragged result

```
report = model.validate()
assert report.is_valid, [str(issue) for issue in report.errors]
result = model.run()

bids = result["festival_competing_bids"]
counts = result["festival_num_competitors"]
assert bids.dtype == object
assert np.array_equal(np.array([len(item) for item in bids]), counts)
assert result["festival_win"].dtype == bool
assert (result["festival_profit"] >= -450.0 - 1e-9).all()
assert np.allclose(
    result["total_profit"],
    result["monthly_profit"] + result["festival_profit"],
)
```

The `bids` object array contains one NumPy array per observation. Its element `bids[i]` has length `counts[i]`: zero bids when no competitors enter, up to four bids when all four compete. `festival_win` is a boolean array; if you want to inspect a specific simulated month, index both arrays together.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-04-festival.py
```

Expected summary:

```
Nodes: 31
Expected monthly cart profit: 1,280.94
Festival win probability: 61.1%
Expected festival contribution: 917.15
Expected total profit: 2,198.09
P(total profit > 0): 95.1%
Model hash: 5a8a9d84a02a76ebdeb4b8fc62d0b3c67fb1f1ac83d3a68eccf9a7d639fc9d63
```

The full script is [`step-04-festival.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-04-festival.py>).

## Build it from YAML and the CLI

The portable checkpoint expresses the operations with `operation`, `inputs`, `rowwise` and descriptions:

```
inputs:
  festival_quote:
    value: 4200.0
    description: Riverbend Coffee festival catering quote (USD)
  festival_base_bid:
    value: 3800.0
    description: Reference festival quote used to scale competitors (USD)
  festival_competitor_multipliers:
    value:
      left: 0.95
      mode: 1.15
      right: 1.45
    description: Triangular multipliers for competing festival quotes
  festival_quote_prep_cost:
    value: 450.0
    description: Cost paid to prepare and submit the festival quote (USD)
distributions:
  festival_num_competitors:
    type: binomial
    parameters:
      n: 4
      p: 0.5
    description: Number of competing festival vendors
  festival_delivery_cost:
    type: triangular
    parameters:
      left: 1500.0
      mode: 1900.0
      right: 2500.0
    description: Cost to deliver the festival contract if won (USD)
operations:
  festival_competing_bids:
    operation: competing_bids
    inputs:
      param_competitors: festival_competitor_multipliers
      num_competitors: festival_num_competitors
      base_bid: festival_base_bid
    rowwise: true
    description: Ragged array of competing festival quotes per observation (USD)
  festival_win:
    operation: beats_competing_bids
    inputs:
      competing_bids: festival_competing_bids
      my_bid: festival_quote
    rowwise: true
    description: True when Riverbend's festival quote beats every competitor
formulas:
  festival_profit:
    expression: where(festival_win, festival_quote - festival_delivery_cost, 0) - festival_quote_prep_cost
    description: Festival contribution after delivery and quote preparation costs (USD)
outputs:
  total_profit:
    expression: cart_operating_profit + festival_profit
    description: Combined monthly cart and festival profit (USD)
```

Note that the YAML file also contains the chapter 3 cart nodes and the existing `monthly_profit` output; the fragment above focuses on the festival change.

Validate, run and inspect the diff:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml \
  --output /tmp/riverbend-step-04 --seed 42 --nsim 2000
```

The run summary includes outputs for lost sales, spoilage, profitability, cart profit and total profit. For `seed=42`, `nsim=2000`:

```
Node            |   Mean |    Std |    Min | Median |   Max |    P05 |   P95
lost_sales_cups |  45.16 |  97.58 |      0 |      0 | 698.5 |      0 | 271.6
spoilage_cups   |    131 |  67.09 |  22.78 |  123.6 | 305.9 |  40.09 | 257.1
is_profitable   | 0.9475 | 0.2231 |  False |   True |  True |  False |  True
monthly_profit  |  1,281 |  689.6 | -1,287 |  1,408 | 2,561 | -11.45 | 2,205
total_profit    |  2,198 |  1,294 | -1,222 |  2,320 | 4,496 |  12.88 | 3,986
```

## Build it in the Workbench

### Start from the chapter 3 checkpoint

1. On the **Model** page, enter `examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml` in **Model path** and click **Open model**.
2. Add the festival inputs with **Add node** → **Node type** `Input`. Remember that the **Value** field accepts JSON or YAML scalars, lists and mappings. For `festival_competitor_multipliers`, enter: `{"left": 0.95, "mode": 1.15, "right": 1.45}`.
3. Add the two festival distributions with **Add node** → **Node type** `Distribution`:
4. `festival_num_competitors`: type `binomial`, `n = 4`, `p = 0.5`;
5. `festival_delivery_cost`: type `triangular`, `left = 1500`, `mode = 1900`, `right = 2500`.

### Add the row-wise operations

For `festival_competing_bids`:

1. Click **Add node** and set **Node name** to `festival_competing_bids`.
2. Set **Node type** to `Operation (registered)`.
3. In **Registered operation**, choose `competing_bids`. The form shows the operation description and one input selector per parameter.
4. Map the selectors:
5. **Input: param\_competitors** → `festival_competitor_multipliers`;
6. **Input: num\_competitors** → `festival_num_competitors`;
7. **Input: base\_bid** → `festival_base_bid`.
8. Check **Rowwise (evaluate once per observation)**.
9. Add the description and click **Save node**.

Repeat for `festival_win`:

- **Node type**: `Operation (registered)`
- **Registered operation**: `beats_competing_bids`
- **Input: competing\_bids** → `festival_competing_bids`
- **Input: my\_bid** → `festival_quote`
- Check **Rowwise (evaluate once per observation)**
- Description: `True when Riverbend's festival quote beats every competitor`

If you forget to check **Rowwise** on `festival_competing_bids`, validation may accept the graph, but running it raises the actionable error `competing_bids requires a deterministic rng; use rowwise=True.` The Workbench shows this as an error notification and does not write a result.

### Add the formulas and output

1. Add a **Formula** node named `festival_profit` with expression `where(festival_win, festival_quote - festival_delivery_cost, 0) - festival_quote_prep_cost`.
2. Add an **Output** node named `total_profit` with expression `cart_operating_profit + festival_profit` and description `Combined monthly cart and festival profit (USD)`.
3. Optional: select `monthly_profit`, update its description to `Monthly cart operating profit excluding festival contract (USD)`, and click **Save node**.
4. Click **Validate model**. The expected state is **Valid model**, `0 error(s) ·    0 warning(s)`, `31 nodes · 35 edges`. Save your project if desired.

### Open the finished checkpoint

Open `examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml` to compare. Select `festival_competing_bids` in the **Nodes** list to see the mapped operation inputs and the checked **Rowwise** control. Select `festival_win` to see its `my_bid` mapping to `festival_quote`. The DAG preview uses square/rounded operation shapes with rowwise badges.

![Workbench Model page showing the chapter 4 checkpoint with 31 nodes, rowwise festival operations and a valid DAG preview](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-step-04.png>)

*Figure 4.4 — The chapter 4 Workbench preview. The right side of the DAG shows the festival inputs, distributions, row-wise operations and the combined `total_profit` output alongside the cart-only `monthly_profit`.*

## Run it and interpret the result

For `seed=42` and `nsim=2000`, the chapter 4 checkpoint gives:

| Metric | Value | Interpretation |
| --- | ---: | --- |
| Expected cart-only profit (`monthly_profit`) | 1,280.94 USD | Same as chapter 3; adding the festival does not change cart operations in this model |
| Festival win probability | 61.1% | Riverbend has the lowest quote when every competitor bid is above 4,200 USD, or when no competitor enters |
| Expected number of competitors | 1.99 | Binomial(4, 0.50) mean is 2 |
| Expected festival contribution (`festival_profit`) | 917.15 USD | Average after quote preparation and delivery costs |
| Expected total profit (`total_profit`) | 2,198.09 USD | Cart plus festival expected contribution |
| Probability total profit is positive | 95.1% | Slightly higher than cart-only 94.8% in this run because the festival helps offset some low-cart months |
| Probability festival contribution is negative | 38.9% | Almost all of these are the -450 USD quote preparation cost when the quote loses; the festival is not guaranteed to add money |
| Total profit 5th percentile | 12.88 USD | The low tail improves compared with cart-only -11.45 USD in this sample |

The festival contract looks attractive on average, but it is not a sure thing. The expected contribution is positive because the quote is high enough to cover delivery cost easily when Riverbend wins, and the win probability is a little above 60%. But the quote preparation cost is paid even when Riverbend loses; in this simulation the festival contribution is negative in about 38.9% of months (mostly the -450 USD outcome). Meanwhile the upside is valuable: when Riverbend wins, contribution is roughly 1,850 USD or more depending on delivery cost. This asymmetry explains why the expected contribution is positive even though the median festival bid competition may feel risky.

The decision question from the landing page is intentionally not finished here. Chapter 10 will vary `festival_quote` to trace the risk–return trade-off: a lower quote increases win probability but reduces revenue when winning, while a higher quote does the opposite. For now, compare the festival result with the cart-only result and notice how a row-wise ragged operation can be combined with normal vectorized formulas without sacrificing reproducibility.

> [!WARNING]
>
> **Pitfall**
>
> `festival_win` is a **boolean indicator**, not the cheapest competitor bid. `beats_competing_bids` compares the quote to every competitor bid and returns true/false. If you need to inspect the minimum competitor quote, add a dedicated row-wise operation and register it; do not try to index the ragged array from a safe formula.

## Checkpoint

**Python checkpoint**: [`step-04-festival.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-04-festival.py>)  
**Portable YAML checkpoint**: [`step-04-festival.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-04-festival.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-04-festival-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-04-festival-diff.txt>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 31 nodes / 35 edges |
| Festival win probability | 61.1% |
| Expected festival contribution | 917.15 USD |
| Expected total profit | 2,198.09 USD |
| Probability total profit \> 0 | 95.1% |
| Model hash | `5a8a9d84a02a76ebdeb4b8fc62d0b3c67fb1f1ac83d3a68eccf9a7d639fc9d63` |
| Result checksum | `c0c2a5cee2d04d6163986f4a6bceceeb70b19899f6a37130be653f220cd2c85f` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. Result checksums in the tables above were recorded on the Linux reference environment; the last bits of vectorized floating-point results can differ across operating systems or math libraries. On your own machine, compare the Python and YAML checkpoints with each other and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-04-festival.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml --compact
```

The Python and YAML checkpoints have the same model hash and result checksum for `seed=42` and `nsim=2000`. `festival_competing_bids` is a ragged object array, so its per-observation lengths match `festival_num_competitors`; this is checked explicitly by the Python checkpoint.

## Common pitfalls

- **Forgetting `rowwise=True` on `competing_bids`.** The model may validate but fail when run with `competing_bids requires a deterministic rng; use   rowwise=True.` Check the **Rowwise** box in the Workbench operation editor or set `rowwise=True` in Python/YAML.
- **Mismatching operation parameter names.** The mapping keys are defined by the built-in operation (`param_competitors`, `num_competitors`, `base_bid` for `competing_bids`; `competing_bids`, `my_bid` for `beats_competing_bids`). Mapping `festival_win`'s `my_bid` to `festival_quote` is correct; using a nonexistent parameter name produces an operation validation error.
- **Trying to index ragged bids in a formula.** Safe formulas cannot subscript arrays or access attributes. Use a registered row-wise operation to reduce a ragged array to a scalar/boolean, then use vectorized formulas afterward.
- **Forgetting the sunk quote-preparation cost.** If you only model delivery cost when winning, you overstate expected profit and lose the realistic downside of submitting a quote. `festival_profit` subtracts `festival_quote_prep_cost` unconditionally.
- **Treating `monthly_profit` and `total_profit` as the same thing.** `monthly_profit` is cart-only; `total_profit` includes the festival. Reports and exercises should state which output they mean.
- **Assuming more row-wise nodes are free.** Row-wise operations invoke Python once per observation and are slower than vectorized NumPy formulas. Keep the ragged part small and convert back to scalar/boolean arrays as soon as possible.

## Exercises and further reading

1. **Change the quote.** In your own copy set `festival_quote` to `4,000` and then `4,400`. Run with `seed=42` and compare win probability, expected festival contribution and total profit. Which quote maximizes expected total profit in this simple model? How does the risk of losing vary?
2. **Change competition.** Set `festival_num_competitors` to Binomial(`n=6`, `p=0.60`) and rerun. What happens to win probability and expected contribution? Explain using the order-statistics intuition.
3. **Inspect the ragged arrays.** In Python print `len(bids[0])`, `bids.dtype` and the correlation between `festival_win` and whether `counts == 0`. Which simulated months win automatically?
4. **Reflect on capacity interaction.** The festival delivery cost currently does not affect cart capacity or demand. Write one sentence explaining what additional assumption or node you would add to model shared staffing constraints.

Further reading:

- [Row-wise operations and ragged values](<https://qu4nt.github.io/scikit-risk/dev/guides/rowwise-operations.html>)
- [Miller contract bidding guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>) and [`examples/miller_rowwise.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/miller_rowwise.py>) — the same built-in operations in a classic bidding example.
- [Guide: model DAG representation](<https://qu4nt.github.io/scikit-risk/dev/guides/model-dag.html>) — diff views and operation edge labels.
- [Next steps: correlations, risk and scenarios](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>) — chapters 5+ will extend this validated core model.
