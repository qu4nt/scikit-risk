# Chapter 10: Scenarios, weights and sweeps

Chapters 7-9 built a calibrated, correlated model that quantifies risk and identifies the main drivers of monthly profit. Maya still has to choose an action: keep the single cart, open a second cart, change the festival quote, plan for a rainier season, or combine strategies. Sensitivities vary one factor at a time in a fixed model; scenarios compare **complete, named alternatives** with several overrides at once.

This chapter declares five scenarios on the fitted model, compares them with common random numbers, computes weighted mixtures, risk and stoplight tables, tests stochastic dominance and sweeps the festival quote across a grid. It also explains why the best grid point on one simulated sample can overstate the true out-of-sample performance.

## What you will build

The DAG stays at the same 31 nodes and 35 edges as chapters 4-9. You will add a top-level `scenarios` section to the model and a Python checkpoint that:

- declares five named strategies with weights:
- `base` (weight `2.0`): current one-cart operation and 4,200 USD festival quote;
- `second_cart` (weight `1.0`): `daily_capacity_cups=100` and `monthly_fixed_cost=6200` USD;
- `festival_low_quote` (weight `1.0`): `festival_quote=3800` USD;
- `festival_premium_quote` (weight `1.0`): `festival_quote=4600` USD;
- `rainy_season` (weight `1.0`): distribution override `rainy_days={p: 0.32}`;
- runs the declared scenarios with `seed=42`, Latin Hypercube, `nsim=4096` and lower-tail confidence levels `0.90` and `0.95`, target `total_profit >= 2,000` USD and stoplight thresholds `(0, 2,000)` USD;
- reports summary, lower-tail risk, target probability, stoplight, weighted mixture and dominance tables; and
- runs a one-parameter festival quote sweep over `(3600, 3800, 4000, 4200, 4400)` USD with `nsim=1024`, lower-tail risk and the same 2,000 USD target.

The checkpoint model hash is `d45a425836c9459c7ebc723395b572565f1fdd7340d22d1c6c02b7c2f6a91ea5`.

## Learning goals

By the end of this chapter you will be able to:

- define named scenarios with input, distribution and run-setting overrides, weights and descriptions, and explain why the base model is cloned rather than mutated;
- explain common random numbers and why shared seeds make scenario differences more precise;
- read summary, risk, target-probability, stoplight, weighted-mixture and dominance tables side by side;
- interpret scenario weights as deterministic mixture weights rather than automatic probabilities;
- build and graph a one-parameter sweep and recognize selection bias, non-monotone trade-offs and finite-grid limitations;
- author declared scenarios in the Workbench scenario editor or portable YAML, run comparisons from the CLI/Workbench, and mark only advanced parameter sweeps as hybrid; and
- make a defensible recommendation that considers expected profit, downside risk, target probability, strategy feasibility and model limitations.

## Theory in context

### What a scenario is

A scenario is a named set of changes applied to a **clone** of the base model. The supported override categories are:

- **`inputs`**: replace values of deterministic input nodes, for example `daily_capacity_cups: 100` or `festival_quote: 3800`;
- **`distributions`**: merge partial parameter updates onto a distribution node, for example `rainy_days: {p: 0.32}` keeps `n=26` and changes `p`;
- **`settings`**: override run settings `seed`, `nsim`, `sampling`;
- **`weight`**, **`description`** and optional **`metadata`**.

The base model is never mutated. All scenarios are validated before any simulation starts; unknown nodes, wrong node kinds, malformed distribution parameters, invalid settings, duplicate names, empty scenario sets, negative or non-finite weights and all-zero weights raise errors. A scenario with no overrides is a valid baseline/as-is scenario.

In this chapter every scenario keeps the same DAG shape, because the strategy changes enter through existing input or distribution parameters. Opening a second cart is represented by capacity `100` cups/day and fixed cost `6,200` USD rather than new nodes; a rainier season changes `rainy_days.p` from `0.22` to `0.32`; quote changes override `festival_quote`. This keeps the diagram stable, but it also means any real-world effect not represented by those parameters (training costs, cannibalization, extra variable labor, etc.) is outside the scenario model and must be listed as a limitation.

### Common random numbers

When scenarios are run with the same model seed and unchanged factor streams, each scenario uses the **same underlying random draws** for nodes whose stream identity and parameters are unchanged. This is called **common random numbers** (CRN). Instead of giving each strategy an unrelated sample, CRN pairs months by their random inputs (demand draw, rainy-day draw, cost draw, etc.), so differences between scenarios reflect the overrides rather than different luck.

Consequences in scikit-risk:

- With a shared seed, unchanged nodes reuse identical deterministic streams across clones; repeated runs with the same definitions produce identical arrays.
- Overriding a distribution's parameters changes its marginal transform while preserving its stream identity. For example, `rainy_days.p=0.32` changes how the same underlying uniform draws map to rainy-day counts; it does not randomize the stream identity.
- A scenario that overrides `settings.seed`, `nsim` or `sampling` changes its design and loses exact CRN pairing with other scenarios. Compare differences cautiously when scenarios have different budgets/settings.
- CRN reduces Monte Carlo error on *differences* between scenarios; it does not remove model uncertainty or make separate scenarios independent. The weighted mixture treats scenario samples with normalized weights as a deterministic mixture, not as independent draws from a single population.

### Scenario weights and weighted mixtures

Weights express how much emphasis each scenario receives in aggregate tables. They can be set per scenario or supplied study-wide; they must be non-negative and finite, and at least one positive weight is required. Raw weights are recorded alongside normalized weights that sum to one:

| Scenario | Raw weight | Normalized weight |
| --- | ---: | ---: |
| `base` | 2.0 | 0.333 |
| `second_cart` | 1.0 | 0.167 |
| `festival_low_quote` | 1.0 | 0.167 |
| `festival_premium_quote` | 1.0 | 0.167 |
| `rainy_season` | 1.0 | 0.167 |

`weighted_summary_table(nodes=["total_profit"])` combines positive-weight scenario samples according to normalized weights. For example, the weighted mean is:

\\\[ \\mathbb{E}\_{\\text{weighted}}\[X\] = \\sum\_s \\tilde{w}\_s \\, \\mathbb{E}\[X \\mid s\] = \\tfrac{1}{3}(2060.41) + \\tfrac{1}{6}(-411.13 + 2472.10 + 1328.48 + 1964.09) \\approx 1579.06 \\\]

The weighted summary reports `valid_count=20,480` (five scenarios × 4,096 samples), `mean=1,579.06`, `p05=-1,322.53` and the weighted quantiles from the pooled weighted empirical CDF. Note:

- **Weights are not automatically probabilities.** Giving `base` twice the weight of other scenarios is a comparison/decision convention (for example “base is the status quo we weight twice as heavily”), not a claim that base has probability 1/3 of being the true state of the world. If you want probability-weighted expected utility, justify the probabilities externally and document their source.
- **A weighted mixture is not a portfolio of independent projects.** The scenarios are alternative strategies (and partly overlapping: base and low quote share the same cart; second cart and low quote could be combined but are not in the declared set). Weighted aggregation combines their output distributions mathematically; it is not an implementable simultaneous portfolio unless you build a joint model.
- **A zero-weight scenario** is still executed and reported but contributes nothing to weighted aggregates and emits a warning.
- **Weighted quantiles** are not weighted averages of scenario quantiles; they are quantiles of the mixture distribution and are sensitive to tail weights and sample size.

### Stochastic dominance

Dominance compares entire outcome distributions rather than only means. For higher-is-better outcomes such as profit and two scenarios A and B with empirical CDFs \\(F\_A\\) and \\(F\_B\\):

- **First-order stochastic dominance**: A dominates B if \\(F\_A(x) \\le F\_B(x)\\) for all \\(x\\). Intuitively, A has at least as high outcomes as B at every threshold (no crossing CDFs; A's distribution is shifted right).
- **Second-order stochastic dominance**: A dominates B if the integrated CDF difference is non-positive everywhere, capturing “greater expected value at every lower-tail level” under risk-aversion assumptions. This is weaker than first-order dominance and can hold when CDFs cross once.

The chapter's `dominance_table("total_profit")` output for selected pairs:

- `base` first-order dominates `second_cart` (and second-order too): the base CDF lies below second-cart CDF across the pooled support, with `max_abs_cdf_gap ≈ 0.600`. The second cart is worse at every threshold in this model, consistent with its higher fixed cost and tiny added capacity value.
- `base` vs `festival_low_quote`: **neither first-order dominates**. Low quote has higher mean and much better floor, but lower upper tail (its p95 is `3,588.97` vs base `3,887.06`), so the CDFs cross. The low quote shows second-order dominance evidence over base in this sample (`second_order_b_dominates_a=True`), meaning it offers a better risk-return trade-off under the integrated-CDF criterion, but not universal first-order superiority.
- `base` first-order dominates `rainy_season` (`max_abs_cdf_gap ≈ 0.037`): the rainier-season scenario shifts the distribution slightly left; because the gap is small, mean/target differences are modest.
- `second_cart` is first-order dominated by every other declared scenario (for example low quote and premium quote), reinforcing that its mean and downside are weak under the current model assumptions; this is not just a tail-noise result.
- `festival_low_quote` vs `festival_premium_quote`: neither first-order dominates; low quote has higher mean/median/floor, premium quote has higher p95 (`3,957.46` vs `3,588.97`), so the CDFs cross. Low quote does show second-order dominance evidence over premium quote (and over base) in this sample, while `festival_premium_quote` vs `rainy_season` has neither first- nor second-order dominance. Dominance is sample evidence, not proof of universal dominance: it depends on the simulated sample, model assumptions and shared random numbers.

See the [scenarios guide](<https://qu4nt.github.io/scikit-risk/dev/guides/scenarios.html>) for the dominance convention (`higher_is_better=True` by default) and table columns including mean differences and CDF/integrated-CDF gaps.

### Parameter sweeps and selection bias

`model.run_scenario_sweep(parameter, values, ...)` builds one scenario per grid point and delegates to the scenario engine. The sweep parameter can be an input node name, a `"distribution.parameter"` path (for example `"rainy_days.p"`) or a `(node, parameter)` tuple; default scenario names are `"parameter=value"`, and `base=` supplies common overrides for every point. Weights/names can be customized and the same comparison tables apply.

The festival quote sweep answers: as quote changes, how do win probability, margin, mean profit, downside and target probability move? The result is not necessarily monotone because profit depends on

\\\[ \\Pi\_{\\text{fest}} = \\mathbf{1}\\{\\text{win}\\}\\,(q - D\_{\\text{fest}}) - C\_{\\text{prep}} \\\]

where a higher quote \\(q\\) increases contribution *if* Riverbend wins but reduces the win probability \\(\\Pr(q \< \\min\_i X\_i)\\) and still pays the 450 USD quote preparation cost. The mean trade-off can peak at an interior quote, while the upper tail keeps rising with \\(q\\) (rare high-margin wins) and the lower tail is protected by a lower quote (more frequent wins, lower prep-cost drag).

**Selection bias / winners’ curse.** Choosing the grid point with the highest sample mean or target probability from the same simulated sample that you use to report its performance is optimistic: the selected point benefits from favorable simulation noise. The true expected performance of the selected quote will regress toward the average on new data or seeds. Mitigations:

- pre-specify a decision rule or selection criterion (for example maximize target probability subject to p05 ≥ threshold) rather than scanning all metrics for a winner;
- validate the chosen quote on a fresh seed or larger `nsim`, or split simulation budget into selection and validation sets;
- inspect the whole CDF/risk table, not only mean/target probability;
- consider neighboring quote values and sensitivity to competitor bid assumptions; and
- avoid claiming a continuous optimum from a coarse five-point grid.

### Assumptions and limitations

- Scenario overrides are deterministic and apply to inputs/distribution parameters/settings; they do not change formula expressions or add/remove nodes. Graph changes require a new model/YAML file.
- The `second_cart` scenario models only capacity 100 cups/day and fixed cost 6,200 USD. It ignores additional capital outlay, training, staffing constraints, cannibalization or demand growth; with demand around 58 cups/day and capacity already 62 cups/day on 26 open days, extra capacity barely binds for most months.
- `rainy_season` changes only `rainy_days.p`; it does not change `rain_demand_factor`, temperature or correlation magnitude. It is a simple one-parameter weather stress, not a full climate scenario.
- Scenario weights and thresholds are decision-analysis inputs, not statistical estimates from data. Report them explicitly with any table.
- Summary/risk/target/stoplight tables inherit Monte Carlo and model uncertainty; with 4,096 observations, tail differences of a few percentage points can be sampling noise. Common random numbers reduce comparison noise but do not eliminate finite-sample uncertainty.
- The quote sweep uses `nsim=1024` (faster, but noisier) and the same model defaults otherwise. Its baseline point `festival_quote=4200` mean (`2,078.50`) differs from the 4,096-run base mean (`2,060.41`) because the sampling budget/design changes, not because the quote changed.
- Workbench **Scenario editor** authors basic declared scenarios (name, description, non-negative weight and input/distribution/settings override mappings) and the Results dashboard runs/inspects comparisons; parameter sweeps remain a Python/CLI workflow (parity audit item `G3`).

## Change the model, node by node

No nodes, edges, distributions, formulas, correlations or run defaults change. The model YAML gains a top-level `scenarios` mapping, and metadata descriptions/assumptions document the strategy definitions and weight convention.

### Full DAG

![Riverbend Coffee chapter 10 DAG unchanged from chapter 9, with declared strategy scenarios configured separately](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-10-scenarios.svg>)

*Figure 10.1 — The scenario chapter keeps the same 31-node, 35-edge model. Strategies are declared as parameter overrides in the model's `scenarios` section and run on cloned models; they are not extra DAG nodes.*

### Diff from chapter 9

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml --compact
```

![Diff-highlighted DAG from chapter 9 to chapter 10 showing no node or edge changes despite declared scenarios](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-10-scenarios-diff.svg>)

*Figure 10.2 — The diff view shows all 31 nodes and 35 edges unchanged. The scenario definitions appear in YAML/metadata rather than as graph structure.*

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

The complete diff is [`dag-step-10-scenarios-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-10-scenarios-diff.txt>) and the full graph is [`dag-step-10-scenarios.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-10-scenarios.txt>).

### Declared scenarios in YAML

The checkpoint's `scenarios` section is:

```
scenarios:
  base:
    weight: 2.0
    description: Current one-cart operation and 4,200 USD festival quote
  second_cart:
    inputs:
      daily_capacity_cups: 100
      monthly_fixed_cost: 6200.0
    description: 'Open second cart: capacity 100 cups/day and fixed cost 6,200 USD'
  festival_low_quote:
    inputs:
      festival_quote: 3800.0
    description: Aggressive low festival quote
  festival_premium_quote:
    inputs:
      festival_quote: 4600.0
    description: Premium festival quote
  rainy_season:
    distributions:
      rainy_days:
        p: 0.32
    description: Rainier season with 32% rainy-day probability
```

`base` has no overrides; its `weight: 2.0` makes it the weighted status-quo emphasis. The other four scenarios default to weight `1.0`. The scenario name is the mapping key; `name` fields are supplied automatically when loading the model. A portable YAML scenario mapping uses `inputs`, `distributions`, `settings`, `weight`, `description` and optional `metadata`; malformed or unknown fields fail validation before any runs execute.

## Build it in Python

### Declare scenarios

```
from skrisk import Scenario

model.declared_scenarios = {
    "base": Scenario(
        "base",
        description="Current one-cart operation and 4,200 USD festival quote",
        weight=2.0,
    ),
    "second_cart": Scenario(
        "second_cart",
        inputs={"daily_capacity_cups": 100, "monthly_fixed_cost": 6_200.0},
        description="Open second cart: capacity 100 cups/day and fixed cost 6,200 USD",
        weight=1.0,
    ),
    "festival_low_quote": Scenario(
        "festival_low_quote",
        inputs={"festival_quote": 3_800.0},
        description="Aggressive low festival quote",
        weight=1.0,
    ),
    "festival_premium_quote": Scenario(
        "festival_premium_quote",
        inputs={"festival_quote": 4_600.0},
        description="Premium festival quote",
        weight=1.0,
    ),
    "rainy_season": Scenario(
        "rainy_season",
        distributions={"rainy_days": {"p": 0.32}},
        description="Rainier season with 32% rainy-day probability",
        weight=1.0,
    ),
}
```

You can also pass mappings directly to `model.run_scenarios({...})` or call `model.run_scenarios` with a list of `(name, overrides)` pairs; `Scenario` objects serialize deterministically via `to_dict()`/`from_dict()` and `dump_model(model, path)` writes the `scenarios` section into YAML. The base model itself is not mutated by scenario runs.

### Run declared scenarios and inspect tables

```
comparison = model.run_declared_scenarios(
    confidence_levels=(0.90, 0.95),
    tail="lower",
    targets={"total_profit": 2_000.0},
    stoplight_thresholds={"total_profit": (0.0, 2_000.0)},
)

summary = comparison.summary_table(nodes=["total_profit"])
risk = comparison.risk_table(nodes=["total_profit"])
targets = comparison.target_probability_table(nodes=["total_profit"])
stoplight = comparison.stoplight_table(nodes=["total_profit"])
weighted = comparison.weighted_summary_table(nodes=["total_profit"])
dominance = comparison.dominance_table("total_profit")

print(summary[["scenario", "mean", "std", "p05", "p50", "p95"]])
print(risk[["scenario", "var_90", "cvar_90", "var_95", "cvar_95"]])
print(targets[["scenario", "probability"]])
print(weighted[["mean", "p05", "p50", "p95", "valid_count"]])
```

Key API details:

- `run_declared_scenarios()` uses the model's stored `declared_scenarios` (from YAML or Python) and forwards comparison options. It raises an error if no scenarios are declared.
- `confidence_levels=(0.90, 0.95)` creates `var_90`/`cvar_90` and `var_95`/`cvar_95` columns in `risk_table` when `tail="lower"`.
- `targets={"total_profit": 2_000.0}` configures the target probability table; the default is inclusive `>=` for each target.
- `stoplight_thresholds={"total_profit": (0.0, 2_000.0)}` uses the same lower-tail convention as the `tail="lower"` setting unless `stoplight_tail` is overridden; each scenario's bands sum to 1.
- `weighted_summary_table()` pools positive-weight scenario samples with normalized weights; `valid_count` is the total number of weighted observation rows across scenarios.
- `comparison.dominance_table("total_profit")` evaluates pairwise first- and second-order dominance on the pooled support. Retrieve a specific pair with boolean filtering on `scenario_a`/`scenario_b` (as the checkpoint does).
- `comparison.to_dict()`, `.to_json()` and `.to_manifest()` preserve scenario definitions, normalized weights and per-scenario run manifests for replay and reporting. Each scenario's `SimulationResult` also stores its applied scenario under `result.metadata["scenario"]` and `result.run_config`.

### Run the festival quote sweep

```
sweep_quotes = (3_600.0, 3_800.0, 4_000.0, 4_200.0, 4_400.0)
sweep = model.run_scenario_sweep(
    "festival_quote",
    sweep_quotes,
    nodes=["total_profit"],
    nsim=1_024,
    tail="lower",
    targets={"total_profit": 2_000.0},
)
sweep_summary = sweep.summary_table(nodes=["total_profit"])
sweep_targets = sweep.target_probability_table(nodes=["total_profit"])
print(sweep_summary[["scenario", "mean", "p05", "p95"]])
print(sweep_targets[["scenario", "probability"]])
```

Scenario names default to `festival_quote=3600`, `festival_quote=3800`, etc. The sweep runs on clones with shared seeds at `nsim=1024`, making its five points comparable to each other; the smaller budget relative to the 4,096 declared-scenario run is a precision/time trade-off. You can also sweep a distribution parameter such as `"rainy_days.p"` or pass `base=` overrides.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.py
```

Expected output:

```
Nodes: 31
Scenarios: base, second_cart, festival_low_quote, festival_premium_quote, rainy_season
Weights: base=0.333, second_cart=0.167, festival_low_quote=0.167, festival_premium_quote=0.167, rainy_season=0.167
Scenario summary (total_profit, USD):
  base: mean=2,060.41 std=1,309.17 p05=-156.92 p50=2,192.25 p95=3,887.06
  second_cart: mean=-411.13 std=1,407.49 p05=-2,756.92 p50=-277.51 p95=1,710.85
  festival_low_quote: mean=2,472.10 std=834.71 p05=967.80 p50=2,606.22 p95=3,588.97
  festival_premium_quote: mean=1,328.48 std=1,320.84 p05=-464.11 p50=1,116.37 p95=3,957.46
  rainy_season: mean=1,964.09 std=1,319.95 p05=-271.07 p50=2,080.21 p95=3,827.22
Scenario lower-tail risk (total_profit, USD):
  base: VaR90=264.17 CVaR90=-264.78 VaR95=-156.92 CVaR95=-596.04
  second_cart: VaR90=-2,335.83 CVaR90=-2,864.78 VaR95=-2,756.92 CVaR95=-3,196.04
  festival_low_quote: VaR90=1,342.78 CVaR90=789.12 VaR95=967.80 CVaR95=396.29
  festival_premium_quote: VaR90=-133.29 CVaR90=-571.84 VaR95=-464.11 CVaR95=-848.63
  rainy_season: VaR90=140.18 CVaR90=-372.42 VaR95=-271.07 CVaR95=-695.95
Target probability P(total_profit >= 2,000 USD):
  base: 53.2%
  second_cart: 2.6%
  festival_low_quote: 73.9%
  festival_premium_quote: 22.1%
  rainy_season: 51.2%
Stoplight Red band probability:
  base: 6.7%
  second_cart: 57.8%
  festival_low_quote: 0.9%
  festival_premium_quote: 13.1%
  rainy_season: 8.0%
Weighted mixture total_profit: mean=1,579.06 p05=-1,322.53
Dominance base vs second_cart: first-order=True
Festival quote sweep (nsim=1024):
  festival_quote=3600: mean=2,355.36 p05=997.52 p95=3,458.23
  festival_quote=3800: mean=2,457.21 p05=883.22 p95=3,643.65
  festival_quote=4000: mean=2,339.72 p05=156.64 p95=3,799.91
  festival_quote=4200: mean=2,078.50 p05=-134.75 p95=3,920.79
  festival_quote=4400: mean=1,667.29 p05=-376.01 p95=4,023.31
Sweep target probability P(total_profit >= 2,000 USD):
  festival_quote=3600: 68.4%
  festival_quote=3800: 72.2%
  festival_quote=4000: 66.6%
  festival_quote=4200: 52.8%
  festival_quote=4400: 36.0%
Model hash: d45a425836c9459c7ebc723395b572565f1fdd7340d22d1c6c02b7c2f6a91ea5
```

The complete script is [`step-10-scenarios.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.py>).

## Build it from YAML and the CLI

The portable YAML declares the five scenarios in the `scenarios` section shown above. Validate and run the declared comparison from the CLI:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml
uv run skrisk scenarios examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml \
  --seed 42 --nsim 4096 --sampler latin_hypercube \
  --output /tmp/riverbend-scenarios
```

`skrisk scenarios` uses the same service layer as Python `run_declared_scenarios`, runs the model's declared scenarios (or passes `--scenarios FILE` for an external JSON/YAML scenario definition), and writes `scenarios.json`, `scenarios.csv` and a verifiable scenario `manifest.json` when `--output DIR` is supplied. Use `--json` for machine-readable stdout, `--csv PATH` for an explicit summary table, and `--manifest PATH` to place the manifest. The scenario manifest records each scenario's raw/normalized weight, override definition, model hash, environment and per-scenario run manifest, so individual scenarios can be replayed with `skrisk replay`.

There is **no `skrisk sweep` subcommand** in this version; parameter sweeps are a Python API workflow (`Model.run_scenario_sweep`) or can be expressed as explicit declared scenarios in YAML/scenario files if you need a portable comparison. That boundary matches parity audit item `G3`.

## Build it in the Workbench

### Author declared scenarios in the Model workspace

1. Open the chapter 10 checkpoint model on the **Model** page (for a safe workspace copy, save it under `projects/step-10-with-scenario.yaml` before editing the committed checkpoint file).
2. Scroll to the **Scenario editor**. The **Declared scenarios** list shows the existing scenarios with their weights and override counts; click **Edit** on a scenario to load its name, description, weight and JSON/YAML override mappings into the form.
3. Click **New scenario**, fill **Scenario name** (for example `festival_quote_3900`), **Scenario description** (`Low festival quote`), **Scenario weight** (`1.0`), and **Input overrides (JSON/YAML mapping)** `{"festival_quote": 3900}`. Leave **Distribution overrides** and **Settings overrides** empty unless needed; they accept mappings keyed by distribution node names and `seed`/`nsim`/`sampling` keys respectively. Click **Save scenario**.
4. Validation errors appear inline under the form (and in a notification) for empty names, duplicate scenarios, unknown nodes, invalid distribution parameters, negative weights or malformed mappings; valid saves mark **Unsaved changes** and participate in **Undo**/**Redo**. Click **Save model** to write the `scenarios` section to YAML.
5. To compare, run the saved model on **Run** or use an existing run whose linked model hash matches your saved model, then open the **Results** dashboard's **Scenario comparison** card. The comparison runs the saved declarations; parameter sweeps remain a Python/CLI workflow (`G3`).

### Run and inspect declared scenarios in the Results dashboard

1. Open the chapter 10 checkpoint model on the **Model** page or use an existing run of `examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml` (`runs/step-10`, seed 42, Latin Hypercube, `nsim=4096`).
2. Go to the **Results** page and open the saved run `runs/step-10` from **Saved runs** (or run the model on **Run** and click **Open results dashboard**). The dashboard restores the saved manifest, model hash and result checksum.
3. Scroll to the **Scenario comparison** card. Set **Scenario model path** to `examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml` (the model version must match the saved run; use the same path or a workspace copy with identical hash).
4. Click **Run scenario comparison**. The status reports `Compared 5 scenario(s).` after the shared scenario service runs the declared scenarios using the saved run's seed, `nsim` and sampler.
5. Inspect the scenario summary table with columns **Scenario**, **Output**, **Mean**, **Std**, **Median**, **P05**, **P95** and additional summary columns, plus the **Scenario comparison — mean output** bar chart below it. Use the table pagination if needed; all five scenarios and all model outputs are included.

![Workbench Model page scenario editor showing declared scenarios and override mapping fields](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-scenario-editor-step-10.png>)

*Figure 10.3 — The chapter 10 Workbench **Scenario editor** showing the five declared scenarios with `second_cart` loaded for editing. Existing declared scenarios appear in the list and the form edits name, description, non-negative weight and optional input, distribution and settings override mappings; invalid scenarios show inline errors and are not saved.*

![Workbench Results dashboard scenario comparison table and mean-output chart for the chapter 10 declared scenarios](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-scenarios-step-10.png>)

*Figure 10.4 — The Workbench Results dashboard after running the chapter 10 declared scenarios from the saved run. The table shows scenario-by-output mean, std, median and percentiles; the bar chart compares mean outputs across the five scenarios. The base and `second_cart` rows are visible in the table region above the mean-output chart `Scenario comparison — mean output`.*

> [!NOTE]
>
> **Workbench path and hybrid boundary**
>
> The Model workspace **Scenario editor** directly creates, edits, renames and deletes basic declared scenarios with descriptions, non-negative weights and input/distribution/settings override mappings (parity audit `G2`, delivered in P7-08). The Results dashboard directly runs and displays declared scenarios for a model linked to the current run, with summary tables and a mean-output bar chart. **Parameter sweeps** remain a documented Python/CLI hybrid (`G3`): there is no sweep panel in the Workbench. Authored YAML/Python scenarios can also be opened and run in the Workbench. For weighted mixtures, dominance tables, lower-tail risk/target/stoplight tables, CDF plots and quote sweeps, use the Python checkpoint/API or CLI `skrisk scenarios`; export the tables/charts and include them in the report. Do not look for a sweep button that does not exist in this version; the parity audit records that hybrid bridge explicitly.

### Inspect the scenario manifest and individual runs

The scenario manifest returned by `skrisk scenarios` (or `comparison.to_manifest()`) includes each scenario's override record, weights and run manifest. In Python you can verify a scenario's result directly:

```
comparison = model.run_declared_scenarios(
    confidence_levels=(0.90, 0.95),
    tail="lower",
    targets={"total_profit": 2_000.0},
    stoplight_thresholds={"total_profit": (0.0, 2_000.0)},
)
print(comparison.normalized_weights)
print(comparison["second_cart"].result["total_profit"].mean())
print(comparison["base"].result.metadata["scenario"]["name"])
```

The Workbench saved-run workflow keeps the manifest path and model hash visible at the top of the dashboard; check them before comparing results across sessions.

## Run it and interpret the result

### Declared scenarios side by side

The checkpoint's declared scenario comparison uses common random numbers at `nsim=4096`, seed 42, Latin Hypercube and lower-tail risk conventions:

| Scenario | Mean | Std | P05 | Median | P95 | P(profit) | P(\>=2k) | Red band | VaR95 | CVaR95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `base` | 2,060.41 | 1,309.17 | \-156.92 | 2,192.25 | 3,887.06 | 93.3% | 53.2% | 6.7% | \-156.92 | \-596.04 |
| `second_cart` | \-411.13 | 1,407.49 | \-2,756.92 | \-277.51 | 1,710.85 | 42.2% | 2.6% | 57.8% | \-2,756.92 | \-3,196.04 |
| `festival_low_quote` | 2,472.10 | 834.71 | 967.80 | 2,606.22 | 3,588.97 | 99.1% | 73.9% | 0.9% | 967.80 | 396.29 |
| `festival_premium_quote` | 1,328.48 | 1,320.84 | \-464.11 | 1,116.37 | 3,957.46 | 86.9% | 22.1% | 13.1% | \-464.11 | \-848.63 |
| `rainy_season` | 1,964.09 | 1,319.95 | \-271.07 | 2,080.21 | 3,827.22 | 92.0% | 51.2% | 8.0% | \-271.07 | \-695.95 |

*(The checkpoint prints mean/std/percentiles, VaR/CVaR, target probability and Red band probability. `P(profit)` values shown here are computed from the same scenario results as `P(total_profit > 0)`. Note that `second_cart` has `P(total_profit > 0)=42.2%` even though its cart-only `is_profitable` mean is only `7.6%`: festival wins can offset a negative cart operating profit, which is why the model reports both `monthly_profit` and `total_profit`.)*

The most important observations:

1. **Second cart is a clear loser under these assumptions.** Mean profit falls from `2,060.41` to `-411.13` USD, P05 falls to `-2,756.92`, Red band rises to `57.8%` and target probability collapses to `2.6%`. Base first-order dominates second cart. Why? Capacity rises from `62` to `100` cups/day (`62 × 26 = 1,612` to `100 × 26 = 2,600` cups/month), but average demand is only about `58.4 × effective_days ≈ 1,440` cups/month, so extra capacity removes only \~38 lost-sales cups on average—worth far less than the additional `2,600 USD` monthly fixed cost. This is a valuable finding: the bottleneck for opening a second cart is demand, not the current one-cart capacity, under the current model.
2. **Low quote improves mean and downside but caps upside.** `festival_low_quote` raises mean profit to `2,472.10` and target probability to `73.9%`, cuts standard deviation from `1,309` to `835`, raises P05 to `967.80` and cuts Red band to `0.9%`. Its P95 (`3,588.97`) is lower than base (`3,887.06`), so neither strategy first-order dominates; low quote offers a stronger floor/mean trade-off while base has a higher upside tail. Whether that is preferable depends on Maya's risk preference and target.
3. **Premium quote hurts mean and downside but raises the upper tail.** At 4,600 USD, mean profit drops to `1,328.48`, P05 to `-464.11`, Red band rises to `13.1%`, target probability falls to `22.1%`, while P95 rises to `3,957.46` because rare wins carry larger margins. Higher variance and lower win probability make the 450 USD prep cost a bigger drag.
4. **Rainier season modestly degrades profit.** Raising rainy-day probability from `0.22` to `0.32` lowers mean to `1,964.09`, target probability to `51.2%`, and raises Red band to `8.0%`. Because rainy days affect effective selling days and demand through the correlation structure, the effect is visible without being catastrophic under this model's mild rain factor.
5. **Weighted mixture is a comparison summary, not a strategy.** The normalized 2:1:1:1:1 weights give mean `1,579.06` and P05 `-1,322.53` across the pooled weighted scenarios; the low/negative mean reflects the heavy weight on base plus the poor second-cart scenario. It does not represent opening multiple carts simultaneously; report weights and interpretation whenever you quote it.
6. **Dominance adds distributional evidence.** Base first-order dominates second cart and rainy season, and every other scenario first-order dominates second cart. Neither base nor low quote first-order dominates the other, and neither base nor low quote first-order dominates premium quote (their CDFs cross because premium has the highest p95); low quote has second-order dominance evidence over base and premium in this sample, and base has second-order dominance over premium. These statements depend on the sample/model and should be paired with CDF plots.

The overlaid empirical CDFs show the full distributions, not just means:

![Overlaid empirical CDFs of total monthly profit for the five named chapter 10 scenarios](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-10-scenario-cdf.png>)

*Figure 10.4 — Named scenario CDFs for `total_profit` at `nsim=4096`. `second_cart` sits far left (worst outcomes), `festival_low_quote` sits right across most of the distribution with a steeper shape (higher floor, less spread), `festival_premium_quote` crosses base near the upper tail (higher upside p95 but worse lower/middle), and `rainy_season` is slightly left of base.*

### Festival quote sweep

At `nsim=1024` with shared seeds, the sweep results are:

| Quote scenario | Mean | P05 | P95 | P(\>=2,000) |
| --- | ---: | ---: | ---: | ---: |
| `festival_quote=3600` | 2,355.36 | 997.52 | 3,458.23 | 68.4% |
| `festival_quote=3800` | 2,457.21 | 883.22 | 3,643.65 | 72.2% |
| `festival_quote=4000` | 2,339.72 | 156.64 | 3,799.91 | 66.6% |
| `festival_quote=4200` | 2,078.50 | \-134.75 | 3,920.79 | 52.8% |
| `festival_quote=4400` | 1,667.29 | \-376.01 | 4,023.31 | 36.0% |

![Overlaid empirical CDFs of total monthly profit across the festival quote sweep values](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-10-sweep-cdf.png>)

*Figure 10.5 — Festival quote sweep CDFs (`nsim=1024`). Lower quotes shift the CDF right across low/mid outcomes; higher quotes stretch the right tail (higher P95) but move much of the distribution left and worsen lower-tail/target probabilities.*

Interpretation:

- Mean profit and target probability peak at `festival_quote=3800` on this grid; `3600` has the best P05 (`997.52`) because lower quote wins more often, while `3800` has higher mean (`2,457.21`) and target probability (`72.2%`) at the cost of slightly lower P05 (`883.22`).
- As quote rises from 3,800 to 4,400, mean falls (`2,457` → `1,667`) and target probability falls (`72.2%` → `36.0%`), while P95 rises (`3,644` → `4,023`)—the classic win-probability versus margin trade-off. A risk-averse owner may favor 3,600-3,800; an owner focused on rare large wins might prefer a higher quote only if the upper tail compensates, which it does not on mean/floor here.
- The sweep's `festival_quote=4200` point (`2,078.50`, 52.8%) is close to but not identical to the main base run (`2,060.41`, 53.2%) because the sweep uses `nsim=1024` with a different LHS design than the 4,096-run base. Never mix numbers from different simulation budgets when comparing a single scenario unless you explicitly account for that.
- **Selection bias warning.** The grid was chosen after seeing the model and the best point (3,800) is the highest sample mean/target on this one sample. On a fresh seed or larger `nsim`, the ranking or the recommended quote could shift. Treat 3,800 as evidence of an interior optimum region, not a precise optimum. A proper decision analysis would validate candidate quotes on new samples, include competitor bid uncertainty and choose based on a stated objective/risk constraint.

### Interpretation checklist

- Verify all five scenarios are present, normalized weights sum to one, and comparisons share seed/`nsim`/sampler (common random numbers).
- Compare mean, median, P05, P95, target probability, Red band and VaR/CVaR together rather than choosing a winner from the mean alone.
- Check first- and second-order dominance statements against CDFs; remember crossings (for example low quote vs premium) rule out first-order dominance.
- Confirm second-cart economics: extra capacity removes only \~38 lost-sales cups while adding 2,600 USD fixed cost, and check omitted implementation cost assumptions before recommending it.
- Treat weighted mixture mean/P05 as aggregation under declared weights, not a portfolio or probability claim.
- Treat the quote sweep's 3,800 optimum as finite-grid/sample evidence; verify it on fresh seeds or larger `nsim` and note the baseline `nsim` mismatch.
- Check hybrid boundaries: the Workbench authors basic declared scenarios and runs comparisons; parameter sweeps plus weighted/risk/dominance tables and CDF charts use YAML/Python/CLI.

> [!WARNING]
>
> **Pitfall: choosing a scenario or quote from the same sample**
>
> Reporting the best of many simulated alternatives as if its sample performance were guaranteed is selection bias. Similarly, comparing a scenario run at `nsim=1024` with a different scenario or baseline at `nsim=4096` can show a difference caused by sampling noise rather than the strategy. Keep seed/nsim/sampler matched for comparisons (common random numbers), pre-declare the selection criterion, and validate the chosen strategy on fresh runs or a larger budget before committing.

## Checkpoint

**Python checkpoint**: [`step-10-scenarios.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.py>)  
**Portable YAML checkpoint**: [`step-10-scenarios.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-10-scenarios.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-10-scenarios-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-10-scenarios-diff.txt>)  
**Charts / Workbench**: [scenario CDF](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-10-scenario-cdf.png>) · [sweep CDF](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-10-sweep-cdf.png>) · [Workbench scenario editor screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-scenario-editor-step-10.png>) · [Workbench scenario comparison screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-scenarios-step-10.png>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 31 / 35 |
| Declared scenarios | `base`, `second_cart`, `festival_low_quote`, `festival_premium_quote`, `rainy_season` |
| Normalized weights | base 0.333; others 0.167 each |
| Base mean / P05 / target | 2,060.41 / -156.92 / 53.2% |
| Second cart mean / P05 / target | \-411.13 / -2,756.92 / 2.6% |
| Low quote mean / P05 / target | 2,472.10 / 967.80 / 73.9% |
| Premium quote mean / P05 / target | 1,328.48 / -464.11 / 22.1% |
| Rainy season mean / P05 / target | 1,964.09 / -271.07 / 51.2% |
| Weighted mixture mean / P05 | 1,579.06 / -1,322.53 |
| Base vs second cart dominance | base first-order dominates (`True`) |
| Sweep best mean / target | `festival_quote=3800`: 2,457.21 / 72.2% |
| Model hash | `d45a425836c9459c7ebc723395b572565f1fdd7340d22d1c6c02b7c2f6a91ea5` |
| Result checksum | Linux reference `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. The result checksum shown here was recorded on the Linux reference environment; vectorized floating-point results can differ in the last bits across operating systems or math libraries. Compare Python and YAML checkpoints and repeated runs on your own platform, and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml
uv run skrisk scenarios examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml \
  --seed 42 --nsim 4096 --sampler latin_hypercube --output /tmp/riverbend-scenarios
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-10-scenarios.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-09-sensitivity.yaml --compact
```

## Common pitfalls

Common misinterpretations and recovery:

- **Breaking common random numbers.** Comparing scenarios with different seeds, `nsim`, samplers or chunking (where sampling design changes) introduces unrelated simulation noise. Keep shared seeds and run settings for like-for-like comparisons; if you must vary settings, report why and validate the difference.
- **Treating weights as probabilities without justification.** The normalized weights are aggregation weights. If they are meant to be probabilities of future states, derive and document them from data/decision analysis; do not let an arbitrary `weight: 2` in YAML imply a probability claim.
- **Interpreting weighted quantiles as portfolios.** The weighted summary pools alternative scenario distributions; it does not create a feasible combined strategy or account for correlations between scenarios (they are not jointly simulated). Build an explicit combined model if strategies can be pursued simultaneously.
- **Using weighted mean to pick a winner.** A weighted mean can be dominated by an arbitrary weight on the base scenario; decision-makers usually care about target probability, downside risk and dominance/CDFs. Report the weight rationale and avoid hiding strategy differences in one aggregate number.
- **Selecting a quote on the same sample.** Picking the best grid point from a finite seeded sweep and reporting its sample metrics is selection bias. Use a validation seed/sample or larger `nsim`, choose a pre-declared criterion, and avoid overclaiming between grid points.
- **Comparing mismatched budgets.** The quote sweep's 4,200 point mean (`2,078.50`, `nsim=1024`) differs from base (`2,060.41`, `nsim=4096`); comparing them as if the quote itself caused the difference is wrong.
- **Assuming second cart must help because capacity increases.** In this model capacity is rarely the binding constraint on average; extra fixed cost dominates. Check lost sales and utilization before recommending capacity expansion, and model real implementation costs.
- **Over-reading sampled dominance.** Dominance is evaluated on the pooled empirical CDF of one simulated sample; CDF crossings near the threshold or sample noise can make a borderline dominance result fragile. Report CDFs, gaps and sample size alongside.
- **Expecting Workbench parameter sweeps or advanced scenario analytics.** The Workbench **Scenario editor** authors basic declared scenarios and the Results dashboard runs/displays comparisons, but parameter sweeps remain Python/CLI (`G3` hybrid). Use CLI/Python for sweeps, weighted mixtures, dominance tables, lower-tail risk/target/stoplight tables and CDF plots, or express sweep points as declared scenarios in the editor/YAML.

## Exercises and further reading

1. **Add a combined strategy scenario.** Create `second_cart_low_quote` with `daily_capacity_cups=100`, `monthly_fixed_cost=6200`, `festival_quote=3800`, weight 1.0. Run the declared comparison and check whether the combined scenario is dominated by base or low quote. What does this show about additive thinking?
2. **Validate the quote sweep.** Rerun the festival quote sweep with `nsim=4096` and with seeds 40-44. Does 3,800 remain best by mean and by target probability? Compare the selected quote's optimistic bias against fresh seeds.
3. **Change the weight convention.** Set weights equal to 1.0 for all five scenarios and also try weights emphasizing base 4.0. How do weighted mean and weighted P05 change? Which conclusions should depend on weights and which should not?
4. **Sweep a distribution parameter.** Run `model.run_scenario_sweep("rainy_days.p", (0.22, 0.27, 0.32, 0.37),    nodes=["total_profit"], nsim=1024, tail="lower")`. How does rainy probability affect mean, P05 and target probability? Compare with the single `rainy_season` scenario.
5. **Inspect dominance tables fully.** Print all columns of `comparison.dominance_table("total_profit")` for every pair. Identify which pairs are first-order, second-order-only or incomparable, and explain why base vs low quote is a trade-off rather than dominance.
6. **Run the CLI scenario workflow.** Run `skrisk scenarios ... --output    /tmp/riverbend-scenarios`, inspect `scenarios.json`, `scenarios.csv` and `manifest.json`, then replay one scenario's manifest with `skrisk replay`.
7. **Write a decision memo.** Using the chapter tables and CDFs, recommend a cart/festival strategy for Maya with an explicit risk criterion (for example maximize `P(total_profit >= 2,000)` subject to `P(red) <= 5%`). State model limitations, weights and selection-bias caveats.

Further reading:

- [Scenarios, sweeps and strategy comparison guide](<https://qu4nt.github.io/scikit-risk/dev/guides/scenarios.html>)
- [Scenarios and sweeps tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/scenarios.html>)
- [Risk metrics guide](<https://qu4nt.github.io/scikit-risk/dev/guides/risk-metrics.html>)
- [Sampling and global sensitivity guide](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>)
- [Theory: Monte Carlo (common random numbers)](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>)
- [Tutorial verification capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>)
- [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>)
