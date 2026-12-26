# Chapter 7: Data, fitting and calibration

So far every distribution parameter has been a plausible assumption. The synthetic Riverbend Coffee sales file gives Maya a historical sample she can use to estimate the weather-neutral demand distribution instead of guessing `Normal(mu=60, sigma=10)`. But fitting a distribution is only half the job: a fit that looks good on the data used to estimate it can still be overconfident or systematically wrong on future months.

This chapter turns the historical CSV into a **2024 training** sample and a **2025 holdout** sample, fits candidate distributions, freezes the estimated parameters into the model, and evaluates calibration and backtesting on the held-out year.

## What you will build

Starting from the chapter 6 correlated model, you will:

- derive weather- and weekend-normalized daily demand from the synthetic sales CSV, producing two reproducible fixtures:
- `riverbend_demand_train_2024.csv` (313 open days, 2024);
- `riverbend_demand_holdout_2025.csv` (313 open days, 2025);
- fit five candidate families (`normal`, `lognormal`, `gamma`, `weibull`, `triangular`) to the 2024 training sample by maximum likelihood, with deterministic Anderson-Darling Monte Carlo settings (`n_mc_samples=99`, `seed=42`);
- confirm that Normal wins by AIC and freeze its parameters and truncation in `daily_demand_base`:
- `mu = 58.389156731192166`;
- `sigma = 9.753544706881303`;
- truncation `[25, 95]` cups/day;
- evaluate the fitted model against the 2025 holdout with simulated-versus- observed diagnostics (KS, Anderson-Darling, PIT uniformity, calibration curve, CRPS and log score); and
- compare `Empirical` and quantile-`Histogram` alternatives on the same holdout before choosing the parametric Normal model for the tutorial checkpoint.

The DAG keeps the same 31 nodes and 35 edges; only the fitted parameters and description of `daily_demand_base` change. The chapter model defaults to Latin Hypercube sampling with `nsim=4_096` and seed `42`.

The chapter checkpoint model hash is `85c6453e363470895a377a44dd33ce25824082778237bff20424b58412f7e39c`.

## Learning goals

By the end of this chapter you will be able to:

- load a CSV with schema/column validation and record its file hash;
- explain why a temporal train/holdout split is required before claiming out-of-sample calibration;
- normalize modeled multiplicative effects before fitting a baseline demand distribution, and state what the normalization does **not** remove;
- fit candidate distributions by maximum likelihood or method of moments and rank them with AIC/BIC and goodness-of-fit diagnostics;
- explain PIT, calibration curves, KS/Anderson-Darling tests, CRPS and log score as complementary, not interchangeable, diagnostics;
- describe why an empirical or histogram alternative can score slightly better on a holdout yet extrapolate worse outside its training support; and
- reproduce the fit and calibration workflow in Python/CLI and the fitted node in the Workbench fitting wizard, while documenting the calibration hybrid boundary.

## Theory in context

### From the synthetic sales file to normalized demand

The source file [`riverbend_sales.csv`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/riverbend_sales.csv>) contains 626 synthetic open-day records for 2024 and 2025. Its columns are `date`, `month`, `day_of_week`, `is_weekend`, `weather`, `temperature_f`, `cups_sold` and `catering_requests`; see [`PROVENANCE.md`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/PROVENANCE.md>) for the generation model and checksum. The file is synthetic teaching data, not real Riverbend records.

The model multiplies daily demand by a rainy-day factor and includes weekend and weather effects through the sales history. To estimate a baseline `daily_demand_base` that plays the same role as the model's input, the fixture generator removes the two modeled multiplicative effects:

```
normalized_cups = cups_sold / weather_factor / weekend_factor
```

where:

| Source column | Factor used for normalization |
| --- | ---: |
| `weather = sunny` | `1.00` |
| `weather = cloudy` | `0.95` |
| `weather = rainy` | `0.78` |
| `is_weekend = 1` | `1.18` |
| `is_weekend = 0` | `1.00` |

The generator then splits at the calendar year boundary:

| Fixture | Period | Rows | SHA-256 |
| --- | --- | ---: | --- |
| `riverbend_demand_train_2024.csv` | 2024-01-02 to 2024-12-31 | 313 | `64f754be2bfb8b4161e5c633ebfd5c9676a725b9742feefca77eeaf08a16e877` |
| `riverbend_demand_holdout_2025.csv` | 2025-01-01 to 2025-12-31 | 313 | `a5627f94ad80d7c8283fd62483396146b31f9b613c3dfe3e1362d244e156e170` |

The 2024 sample has mean `58.39` and sample standard deviation `9.77`; the 2025 holdout has mean `58.00` and standard deviation `10.17`. The split is deliberately chronological: parameters are estimated on 2024 and evaluated on 2025. If you tune parameters repeatedly against the 2025 holdout, it stops being an unbiased test-set and must not be presented as out-of-sample validation.

**Assumptions and limitations of the normalization.** Removing weather and weekend multipliers is a teaching proxy for extracting a baseline demand input, not a full causal decomposition. Seasonal patterns, temperature, holidays, promotions, autocorrelation and the exact synthetic generation noise remain in `normalized_cups`. Treat the fitted distribution as a model of the historical baseline conditional on those choices, not as a universal demand law.

### Maximum likelihood, moments and information criteria

For an i.i.d. sample \\(x\_1,\\ldots,x\_n\\), the **maximum likelihood estimator** (MLE) chooses parameters \\(\\theta\\) that maximize the log-likelihood:

\\\[ \\ell(\\theta) = \\sum\_{i=1}^{n} \\log f\_\\theta(x\_i) \\\]

For the Normal family the MLE is the sample mean and the population standard deviation:

\\\[ \\hat{\\mu} = \\bar{x}, \\qquad \\hat{\\sigma} = \\sqrt{\\frac{1}{n}\\sum\_{i=1}^{n}(x\_i-\\bar{x})^2} \\\]

so method of moments (matching the first two raw moments) agrees numerically with MLE for this family. The checkpoint verifies both methods produce the same Normal parameters to within `1e-6`. Other families do not generally share that coincidence; method of moments can be faster but may be less efficient or fit different distributional features.

To rank candidates fitted to the **same sample**, use information criteria where lower is better:

\\\[ \\operatorname{AIC} = 2k - 2\\ell(\\hat{\\theta}), \\qquad \\operatorname{BIC} = k\\log n - 2\\ell(\\hat{\\theta}) \\\]

where \\(k\\) is the number of free parameters and \\(n\\) is the number of observations. AIC rewards fit and penalizes complexity; BIC penalizes complexity more strongly for large \\(n\\). Neither has an absolute threshold: “best AIC” means best relative to the other candidates on the same data and transform. The five fitted candidates on 2024 are:

| Rank | Distribution | Fitted parameters | AIC | BIC | KS p | AD p |
| ---: | --- | --- | ---: | ---: | ---: | ---: |
| 1 | `normal` | `mu=58.389157, sigma=9.753545` | 2318.05 | 2325.54 | 0.630 | 0.790 |
| 2 | `weibull` | `shape=6.680036, scale=62.501698` | 2323.83 | 2331.32 | 0.752 | 0.540 |
| 3 | `gamma` | `shape=34.331533, scale=1.700744` | 2325.37 | 2332.86 | 0.275 | 0.440 |
| 4 | `lognormal` | `mu=4.052496, sigma=0.173751` | 2333.54 | 2341.03 | 0.132 | 0.250 |
| 5 | `triangular` | `left=26.813929, mode=63, right=82.194738` | 2342.23 | 2353.47 | 0.017 | 0.020 |

The Normal candidate has the lowest AIC and BIC on 2024, and its KS/AD p-values do not suggest lack of fit. The triangular candidate is visibly worse by AIC/BIC and goodness-of-fit p-values. For teaching determinism, the checkpoint **freezes** the Normal MLE parameters and checks that the fit still reproduces them; it does not re-fit the model on every run.

### Calibration, PIT and scoring rules

Fitting answers “which parameters best describe the training observations?” **Calibration** asks a different question: “if we draw future observations from this fitted distribution, do their frequencies match what the model predicts?”

Given simulated draws \\(X^{(1)},\\ldots,X^{(m)}\\) and a new observed value \\(y\\), the **probability integral transform (PIT)** is the simulated empirical CDF evaluated at \\(y\\):

\\\[ u(y) = \\frac{\\\#\\{X^{(j)} \< y\\} + 0.5\\,\\\#\\{X^{(j)} = y\\} + 0.5}{m + 1} \\\]

If the predictive distribution is well calibrated for continuous data, the \\(u(y\_i)\\) values across held-out observations should look approximately Uniform(0, 1). The mid-rank tie handling keeps the calculation deterministic for discrete/tied samples. The checkpoint evaluates the fitted demand sample against both 2024 (training) and 2025 (holdout). The relevant diagnostics are:

- **PIT histogram and uniformity test**: bins of `[0, 1]` should be roughly flat; the chapter's test asserts the PIT uniformity check passes on holdout.
- **Calibration curve**: compare nominal probability levels (5%, 25%, 50%, 75%, 95%) with the empirical fraction of observations at or below the corresponding simulated quantile. The maximum absolute deviation must stay within the configured tolerance (default `0.15`); the checkpoint reports `calibration_error=0.031`.
- **KS and Anderson-Darling two-sample tests**: compare the simulated and observed distributions without assuming a parametric form for the observed sample. `passed=True` means p-values are above `alpha=0.05`, not that the distributions are proven identical.
- **CRPS** (Continuous Ranked Probability Score): a strictly proper scoring rule measuring the integrated squared difference between predicted and empirical CDFs; lower is better. Unlike a p-value, it gives a relative score even when both models pass.
- **Log score**: mean predictive log density (here from a Gaussian KDE fitted to simulated samples); higher is better, but it depends on the KDE bandwidth and support coverage.

For the chapter checkpoint:

```
Calibration: train passed=True CRPS=5.559; holdout passed=True KS p=0.205 AD p=0.250 calibration_error=0.031 CRPS=5.790
```

The exact tests and scoring rules are documented in the [calibration and backtesting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/calibration.html>) and the [reference list](<https://qu4nt.github.io/scikit-risk/dev/theory/references.html>) (including Gneiting & Raftery, 2007 and Anderson & Darling, 1952).

### Parametric vs empirical vs histogram alternatives

A flexible empirical distribution built from the 2024 training observations can represent the exact training values, and a 10-bin quantile histogram can approximate them with fewer parameters. Compare them on the 2025 holdout:

| Predictive model | Holdout CRPS | Out-of-support holdout values |
| --- | ---: | ---: |
| Fitted `Normal(58.389157, 9.753545)` truncated `[25, 95]` | 5.790 | 1 |
| `Empirical` (2024 training sample) | 5.781 | 3 |
| `Histogram` (10 quantile bins from 2024) | 5.790 | 3 |

The empirical model's CRPS is marginally lower on this one holdout sample (5.781 vs 5.790), while both flexible alternatives have **three** holdout observations outside their training support (the Normal model has one outside its simulated sample range, and its truncated support handles tail plausibility explicitly). A parametric Normal remains the chapter model because:

- it provides a smooth predictive distribution beyond the observed 2024 min/max instead of hard support edges;
- it has interpretable, stable parameters and truncation bounds that can be defended in reports;
- the CRPS difference is tiny for one finite sample and is not a significance test; and
- an empirical model's apparent fidelity can hide sampling noise and make out-of-sample extremes impossible to represent.

This is a good example of **bias–variance and support trade-offs**: flexible models can fit historical details while being brittle on new data. The chapter keeps the comparison code so you can test the choice on your own holdout or rolling-origin splits.

### Assumptions and limitations

- The diagnostics treat simulated and observed samples as exchangeable i.i.d. draws. Monthly open-day demand from this synthetic series may still contain temporal or seasonal structure; KS/AD p-values and calibration curves do not correct for autocorrelation.
- Weather/weekend normalization uses fixed multiplicative factors; if the true effect is additive or depends on temperature or season, normalized demand is still confounded.
- `n_mc_samples=99` controls Monte Carlo p-values for Anderson-Darling in fitting; changing the seed or count can move p-values without changing the point estimates.
- Truncating the fitted Normal to `[25, 95]` changes the simulated predictive distribution (and its moments slightly) relative to the untruncated MLE fit. The calibration comparison uses the model's actual truncated simulation.
- The Workbench fitting wizard runs fitting and creates a node, but calibration and holdout backtesting remain a Python analysis path (parity audit item `G7`); there is no Workbench calibration panel or dedicated CLI subcommand.

## Change the model, node by node

The chapter adds no nodes or edges and no new correlations. It changes the parameters of the existing `daily_demand_base` distribution from `Normal(mu=60, sigma=10)` (chapter 6) to the fitted parameters, retains the `[25, 95]` truncation, and updates its description and model metadata assumptions to record the data split and fitting choice.

| Node | Previous | Chapter 7 | Why it changed |
| --- | --- | --- | --- |
| `daily_demand_base` | `normal(mu=60, sigma=10)`, truncated `[25, 95]` | `normal(mu=58.389156731192166, sigma=9.753544706881303)`, truncated `[25, 95]` | Use MLE from 2024 weather/weekend-normalized demand. |
| Model metadata | Chapter 6 assumptions | Adds 2024 training / 2025 holdout fixtures and MLE selection assumptions | Makes provenance and assumptions explicit in manifests and reports. |
| Run defaults | `latin_hypercube`, `nsim=2048` | `latin_hypercube`, `nsim=4096` | Larger sample for holdout calibration and later risk analysis. |

### Full DAG

![Riverbend Coffee chapter 7 DAG with fitted daily demand distribution and unchanged 31-node structure](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-07-fitting-calibration.svg>)

*Figure 7.1 — The chapter 7 model graph keeps the full 31-node, 35-edge cart and festival structure from chapters 4-6. Only the fitted parameters and metadata of `daily_demand_base` change.*

### Diff from chapter 6

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml --compact
```

![Diff-highlighted DAG from chapter 6 to chapter 7 showing one changed node: daily\_demand\_base parameters and description](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-07-fitting-calibration-diff.svg>)

*Figure 7.2 — The diff highlights `daily_demand_base` as changed (parameters and description) and leaves all 30 other nodes, all edges and the correlation group unchanged.*

Terminal header and diff summary:

```
Model DAG: Riverbend Coffee: second cart and festival contract
31 nodes · 35 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (0): (none)
  Removed nodes (0): (none)
  Changed nodes (1): daily_demand_base (description, parameters)
  Unchanged nodes (30): ...
  Added edges (0): (none)
  Removed edges (0): (none)
  Changed edges (0): (none)
  Unchanged edges (35): ...
```

The complete diff is [`dag-step-07-fitting-calibration-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-07-fitting-calibration-diff.txt>) and the full graph is [`dag-step-07-fitting-calibration.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-07-fitting-calibration.txt>).

### Portable YAML change

The fitted distribution is stored directly in the model file, so a portable YAML model does not need access to the training CSV at run time:

```
daily_demand_base:
  type: normal
  parameters:
    mu: 58.389156731192166
    sigma: 9.753544706881303
  truncation:
    lower: 25.0
    upper: 95.0
  description: Fitted weather-neutral daily demand, truncated to plausible range
```

Fitting is a **preprocessing step**: the checkpoint script loads the fixtures, fits candidates, verifies that the chosen fit matches the frozen constants, and then builds the model. If you change the training period or normalization, you must refit and update both the Python constants and YAML parameters; the schema itself does not execute fitting.

## Build it in Python

### Load and validate the fixtures

```
from pathlib import Path

import numpy as np
from skrisk import load_csv

DATA_DIR = Path("examples/tutorials/coffee_cart/data")
loaded = load_csv(
    DATA_DIR / "riverbend_sales.csv",
    required_columns=("date", "cups_sold", "weather", "is_weekend"),
)
train_loaded = load_csv(
    DATA_DIR / "riverbend_demand_train_2024.csv",
    required_columns=("date", "normalized_cups"),
)
holdout_loaded = load_csv(
    DATA_DIR / "riverbend_demand_holdout_2025.csv",
    required_columns=("date", "normalized_cups"),
)
train = np.asarray(train_loaded.column_values("normalized_cups"), dtype=float)
holdout = np.asarray(holdout_loaded.column_values("normalized_cups"), dtype=float)
print(loaded.rows, loaded.file_hash)
print(train_loaded.rows, holdout_loaded.rows)
```

`load_csv` returns a `LoadedData` object with the parsed DataFrame, row count, file hash and typed column accessors. The checkpoint verifies `626` source rows and `313` rows in each fixture, and checks the date ranges to prevent accidental train/holdout overlap.

Regenerate or verify the derived fixtures with the standalone generator:

```
uv run python examples/tutorials/coffee_cart/data/generate_demand_fixtures.py --check
```

### Fit and freeze the Normal parameters

```
from skrisk import Normal, fit_distributions

fit_results = fit_distributions(
    train,
    candidates=("normal", "lognormal", "gamma", "weibull", "triangular"),
    method="mle",
    n_mc_samples=99,
    seed=42,
)
best = fit_results.best
print(best.distribution, best.parameters, best.aic, best.bic)

assert best.distribution == "normal"
mu = float(best.parameters["mu"])          # 58.389156731192166
sigma = float(best.parameters["sigma"])    # 9.753544706881303
fitted = Normal(mu=mu, sigma=sigma, lower=25.0, upper=95.0)
```

`fit_distributions` returns a `FitResults` list sorted by ascending AIC; `best` is `results[0]`. The optional `method="moments"` can be used to compare estimation approaches, and `n_mc_samples` / `seed` control the deterministic Monte Carlo Anderson-Darling p-value calculation. The checkpoint verifies both MLE and method-of-moments Normal fits agree and freezes the constants above into `build_model()`.

### Evaluate train and holdout calibration

```
from skrisk import compare_simulated_observed

model = build_model()  # chapter 7 model with frozen fitted Normal demand
result = model.run()
simulated = result["daily_demand_base"]

holdout_comparison = compare_simulated_observed(
    simulated,
    holdout,
    name="daily_demand_base",
    calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
)
print(
    holdout_comparison.passed,
    holdout_comparison.ks_pvalue,
    holdout_comparison.anderson_darling_pvalue,
    holdout_comparison.calibration_max_abs_deviation,
    holdout_comparison.crps,
)
assert holdout_comparison.passed is True
assert holdout_comparison.pit_uniformity_passed is True
assert holdout_comparison.calibration_passed is True
```

For visualization, `holdout_comparison.plot_pit(save_path=...)` and `holdout_comparison.plot_calibration(save_path=...)` write deterministic headless figures (requires the optional `plot` extra). Other useful accessors are `summary_table()`, `quantile_table()`, `calibration_table()` and `pit_table()`, plus `to_dict()`/`to_json()` for persistence.

### Compare empirical and histogram alternatives

```
from skrisk import Empirical, Histogram

empirical = Empirical(samples=tuple(float(v) for v in train))
edges = np.unique(np.quantile(train, np.linspace(0.0, 1.0, 11)))
counts, _ = np.histogram(train, bins=edges)
histogram = Histogram(
    bin_edges=tuple(float(v) for v in edges),
    probabilities=tuple(float(v) for v in counts / counts.sum()),
)

rng = np.random.default_rng(42)
for alternative in (empirical, histogram):
    assessed = compare_simulated_observed(
        alternative.sample(rng, 4096),
        holdout,
        calibration_levels=(0.05, 0.25, 0.50, 0.75, 0.95),
    )
    print(assessed.crps, assessed.out_of_support_count)
```

The empirical and histogram alternatives are intentionally evaluated on the holdout only after construction from 2024; never construct them from the holdout and then claim holdout performance. They are useful baselines, not automatically better choices.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.py
```

Expected output:

```
Nodes: 31
Data rows: 626 file_hash=8f7b935592842c621306e76976abebb6b223ff21ca2df49922dc72f18ffcc94c
Normalized daily demand: train n=313 mean=58.39 std=9.77; holdout n=313 mean=58.00 std=10.17
Best fit: normal mu=58.389157 sigma=9.753545 AIC=2318.05 BIC=2325.54
Moments normal: mu=58.389157 sigma=9.753545
Calibration: train passed=True CRPS=5.559; holdout passed=True KS p=0.205 AD p=0.250 calibration_error=0.031 CRPS=5.790
Alternatives on holdout: empirical CRPS=5.781 out_of_support=3; histogram CRPS=5.790 out_of_support=3
Expected total profit: 2,060.41
P(total profit > 0): 93.3%
Model hash: 85c6453e363470895a377a44dd33ce25824082778237bff20424b58412f7e39c
```

The complete script is [`step-07-fitting-calibration.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.py>).

## Build it from YAML and the CLI

The YAML checkpoint stores the fitted parameters and model defaults:

```
seed: 42
nsim: 4096
sampling: latin_hypercube
distributions:
  daily_demand_base:
    type: normal
    parameters:
      mu: 58.389156731192166
      sigma: 9.753544706881303
    truncation:
      lower: 25.0
      upper: 95.0
    description: Fitted weather-neutral daily demand, truncated to plausible range
```

Fit candidates and rank them from the CLI:

```
uv run skrisk fit examples/tutorials/coffee_cart/data/riverbend_demand_train_2024.csv \
  --column normalized_cups \
  --candidates normal,lognormal,gamma,weibull,triangular \
  --method mle --seed 42 --n-mc-samples 99 \
  --output /tmp/riverbend-fit
```

`skrisk fit` writes `fit.json` and `fit.csv` when `--output` is supplied (or use `--json` to print the payload) without creating a model file. The CLI accepted CSV/TSV/JSON data; the Workbench fitting wizard also accepts XLSX/XLSM (optional `excel` extra for Python `load_excel`).

Validate and run the fitted model:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml \
  --output /tmp/riverbend-step-07 --seed 42 --nsim 4096 --sampler latin_hypercube
```

There is no dedicated CLI subcommand for holdout calibration or PIT plots in this version; run the chapter Python script or a small Python analysis cell for `compare_simulated_observed`, then include the exported tables/figures in your report or notes.

## Build it in the Workbench

The Workbench **Model** page exposes fitting directly in the **Fitting wizard** card (above the correlation matrix editor).

### Fit the 2024 training fixture and inspect ranked candidates

1. Open the chapter checkpoint in **Model path**, for example `examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml`, and click **Open model**. The validation panel shows the valid 31-node model with fitted parameters.
2. In **Fitting wizard**, upload `examples/tutorials/coffee_cart/data/riverbend_demand_train_2024.csv` with **Upload sample data (.csv/.tsv/.xlsx)**. The upload summary reports `Uploaded riverbend_demand_train_2024.csv · 313 rows · columns: date,    normalized_cups`.
3. Keep **Column (optional)** as `normalized_cups`.
4. Choose **Candidate distributions**. The wizard default list is `normal, lognormal, gamma, weibull, exponential`; add `triangular` and remove `exponential` if you want to match the Python checkpoint's five candidates exactly.
5. Set **Fitting method** to **Maximum likelihood (MLE)**, **Seed** to `42` and **AD Monte Carlo samples** to `99`. Optionally set **New distribution node name** to `fitted_normal`.
6. Click **Run fit**. The wizard runs the fit off the UI event loop and shows:
7. `Fitted 5 candidate(s) to 313 observations · best: normal`;
8. `Best fit: normal · AIC 2318.052 · BIC 2325.545`;
9. a ranked table with \#, distribution, method, parameters, AIC, BIC, KS p, AD p and warnings;
10. one-click **Use normal fit** (and other candidates) buttons.
11. Inspect the row for `normal`: `mu=58.389156731192166`, `sigma=9.753544706881303`, AIC `2318.0524`, BIC `2325.5448`, KS p `0.62952`, AD p `0.79` with the checkpoint's candidates. Clicking **Use normal fit** creates a distribution node in the current draft with fitted parameters and provenance in its description. It does **not** save the model until you click **Save model**, and it does not replace existing nodes automatically; use **Save node** / select the node if you are authoring your own model, or use **Open model** to reload the prepared checkpoint.

![Workbench Model page fitting wizard after fitting the 2024 normalized demand fixture with the Normal candidate ranked best](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-fitting-step-07.png>)

*Figure 7.3 — The Workbench fitting wizard after uploading `riverbend_demand_train_2024.csv`, selecting `normalized_cups` and running the MLE fit. The ranked table shows Normal as the best AIC/BIC candidate; the screenshot uses the wizard's default candidate list including `exponential` instead of `triangular`, so the fifth row differs from the Python table while the top four fits match.*

> [!NOTE]
>
> **Workbench path and hybrid boundary**
>
> The fitting wizard directly supports CSV/TSV/TXT/XLSX/XLSM uploads, candidate selection, MLE/moments, seed/AD samples, ranked tables and creating a distribution node. It does **not** run holdout calibration, PIT/CRPS/KS/AD backtesting, empirical/histogram alternative comparisons or automatic train/holdout splitting. Those steps are the documented hybrid Python bridge (parity audit item `G7`); save the fitted node in Workbench and run the calibration script/notebook in Python. Also remember the wizard uploads data in memory and never writes the CSV into the workspace.

For a clean checkpoint-based workflow, open the prepared `step-07-fitting-calibration.yaml` in the Workbench, run it on the **Run** page and compare its model hash (`85c6453e...`) and result output with the Python script; use the fitting wizard when you need to refit on new data or inspect candidate rankings interactively.

## Run it and interpret the result

For the fitted chapter model (`seed=42`, Latin Hypercube, `nsim=4096`), the checkpoint produces:

| Result | Value | How to read it |
| --- | ---: | --- |
| Source rows / file hash | 626 / `8f7b9355...` | Synthetic 2024-2025 sales history loaded and hashed |
| Training / holdout rows | 313 / 313 | Chronological 2024 / 2025 split |
| Training mean / std | 58.39 / 9.77 | Normalized cups/day |
| Holdout mean / std | 58.00 / 10.17 | Slightly lower mean and wider spread; no parameter retuning |
| Best fit | Normal, AIC 2318.05, BIC 2325.54 | Lowest AIC/BIC among five candidates on training data |
| Fitted parameters | `mu=58.389157`, `sigma=9.753545` | Frozen in model and YAML; truncated `[25, 95]` |
| Training calibration | `passed=True`, CRPS 5.559 | In-sample fit is good, as expected, but not sufficient evidence |
| Holdout calibration | `passed=True`, KS p 0.205, AD p 0.250 | No evidence of distribution mismatch at 5% level |
| Calibration error | 0.031 | Max nominal-vs-empirical probability deviation under tolerance 0.15 |
| Holdout CRPS | 5.790 | Lower is better; compare alternatives on same holdout |
| Empirical alternative | CRPS 5.781, out-of-support 3 | Marginally better score, rigid 2024 support |
| Histogram alternative | CRPS 5.790, out-of-support 3 | Similar score to Normal, binned support limits |
| Expected total profit | 2,060.41 USD | Model output after fitted demand parameters |
| P(total profit \> 0) | 93.3% | Probability of positive monthly total profit |

The PIT histogram and calibration curve visualize why the holdout diagnostics pass:

![PIT histogram for fitted Normal demand against 2025 holdout observations with a uniform reference line](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-07-pit.png>)

*Figure 7.4 — PIT values of the 2025 holdout observations against the simulated fitted demand sample. The bars are close to the dashed Uniform(0, 1) reference; this is the visual counterpart of the PIT uniformity check.*

![Calibration curve comparing nominal and empirical probabilities for fitted Normal demand on 2025 holdout](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-07-calibration.png>)

*Figure 7.5 — Calibration curve at 5%, 25%, 50%, 75% and 95% levels. The empirical calibration line stays close to the 45-degree perfect-calibration reference; the checkpoint's maximum deviation is 0.031.*

Do not stop at “p-values pass”. Read the diagnostics together:

- **AIC/BIC** chose Normal among the candidates on training data, but they are relative comparisons; a different candidate list or data transform can change rankings.
- **KS/AD/PIT/calibration** test distributional adequacy on the holdout; with 313 observations they have limited power to detect modest tail problems, and a non-rejection is not proof of correctness.
- **CRPS/log score** compare predictive quality; the empirical and histogram alternatives are close in CRPS, so the choice of Normal is also a modeling decision about smoothness, support and interpretability, not solely a score maximization.
- **Out-of-support counts** expose a practical risk of empirical/histogram distributions: they cannot extrapolate beyond the training sample range.
- The **change in expected total profit** compared with the chapter 6 checkpoint (`2,158.56` at `nsim=2048` vs `2,060.41` at `nsim=4096`) reflects both the fitted demand parameters (lower mean and slightly narrower untruncated spread) and a different sampling configuration/sample; do not attribute the whole difference to fitting alone.

### Interpretation checklist

- Check the 2024/2025 date ranges and 313/313 row counts before trusting diagnostics; never overlap train and holdout.
- Confirm AIC/BIC are compared across candidates fitted to the same training values; Normal wins here, with MLE/moments agreement and frozen constants.
- Confirm the model uses the fitted parameters and `[25, 95]` truncation.
- Read holdout KS/AD/PIT, calibration error (`0.031 <= 0.15`) and CRPS (`5.790`) together instead of declaring success from one p-value.
- Compare empirical/histogram alternatives including CRPS and out-of-support counts; a tiny CRPS edge on one split is not proof of out-of-sample superiority.
- Verify the fit improves provenance (data hashes, fixture dates, exact parameters) and that no tuning was performed on the holdout.
- Remember calibration is a Python hybrid step; Workbench fitting wizard covers candidate fitting/node creation only.

> [!WARNING]
>
> **Pitfall: tuning on the holdout**
>
> If you change the normalization, truncation, candidate list or distribution family and keep checking the 2025 holdout until every test passes, you have turned the holdout into a training set. Record one pre-specified evaluation split, or use rolling-origin backtesting / a fresh future period. Also report calibration together with interval uncertainty; pass/fail flags can flip with modest sample changes.

## Checkpoint

**Python checkpoint**: [`step-07-fitting-calibration.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.py>)  
**Portable YAML checkpoint**: [`step-07-fitting-calibration.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml>)  
**Data fixtures and generator**: [`riverbend_demand_train_2024.csv`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/riverbend_demand_train_2024.csv>) · [`riverbend_demand_holdout_2025.csv`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/riverbend_demand_holdout_2025.csv>) · [`generate_demand_fixtures.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/generate_demand_fixtures.py>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-07-fitting-calibration.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-07-fitting-calibration-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-07-fitting-calibration-diff.txt>)  
**Charts / Workbench**: [PIT](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-07-pit.png>) · [calibration curve](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-07-calibration.png>) · [fitting wizard screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-fitting-step-07.png>)

| Check | Expected value |
| --- | --- |
| Source rows / file hash | 626 / `8f7b935592842c621306e76976abebb6b223ff21ca2df49922dc72f18ffcc94c` |
| Train / holdout rows | 313 / 313 |
| Best candidate / params | `normal`, `mu=58.389156731192166`, `sigma=9.753544706881303` |
| AIC / BIC | 2318.05 / 2325.54 |
| Holdout calibration | passed, KS p 0.205, AD p 0.250, error 0.031, CRPS 5.790 |
| Expected total profit | 2,060.41 USD |
| Probability total profit \> 0 | 93.3% |
| Model hash | `85c6453e363470895a377a44dd33ce25824082778237bff20424b58412f7e39c` |
| Result checksum | Linux reference `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. The result checksum shown here was recorded on the Linux reference environment; vectorized floating-point results can differ in the last bits across operating systems or math libraries. On your own machine compare Python and YAML checkpoints with each other (and repeated runs) and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/data/generate_demand_fixtures.py --check
uv run python examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml
uv run skrisk fit examples/tutorials/coffee_cart/data/riverbend_demand_train_2024.csv \
  --column normalized_cups --candidates normal,lognormal,gamma,weibull,triangular \
  --method mle --seed 42 --n-mc-samples 99
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-07-fitting-calibration.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml --compact
```

## Common pitfalls

Common misinterpretations and recovery:

- **Tuning on the holdout.** Evaluating many model variants on 2025 and reporting only the winner as unbiased holdout performance is selection bias. Use rolling-origin splits, pre-register the evaluation window, or validate on a new future period.
- **Confusing p-values with proof.** A non-significant KS/AD test means the sample does not provide enough evidence to reject the fitted model at the chosen alpha; it does not prove the model is true, especially with 313 observations.
- **Comparing AIC across different datasets or transformations.** AIC/BIC are valid for candidates fitted by maximum likelihood to the same response values and sample. Comparing AIC from raw cups to AIC from log-cups is invalid without a Jacobian correction.
- **Ignoring support and truncation.** The fitted Normal is truncated to `[25, 95]`; calibration compares that truncated predictive sample, not an untruncated Normal. Empirical/histogram alternatives cannot generate values outside their observed support, which is why out-of-support counts matter.
- **Over-interpreting a tiny CRPS difference.** The holdout CRPS difference between Normal (`5.790`) and empirical (`5.781`) is small on one finite sample. Prefer the model that is defensible for out-of-sample use, not just the lowest number on one split.
- **Forgetting time dependence.** Daily observations may be autocorrelated or seasonal; i.i.d. calibration tests can look better or worse than warranted. Inspect residuals/time plots and consider rolling backtests.
- **Using normalized demand without documenting factors.** The weather/weekend factors are part of a modeling assumption. A different normalization changes what `daily_demand_base` means and breaks comparability with chapters 2-6.
- **Expecting the Workbench wizard to backtest.** The wizard fits candidates and creates a node; it does not run holdout calibration, PIT plots or CRPS tables. Use the Python checkpoint/guide for those and mark the step as hybrid.

## Exercises and further reading

1. **Compare MLE and moments on other families.** Fit `gamma`, `weibull` and `lognormal` with `method="mle"` and `method="moments"`. Do the parameters and AIC rankings change? Which family shows the largest difference between methods?
2. **Roll a different holdout window.** Refit on January-June 2024 and evaluate on July-December 2024, then evaluate on 2025. Does the Normal model remain calibrated? What does the change tell you about stability?
3. **Test a shifted distribution.** Fit on 2024 but add 5 cups/day to the 2025 holdout observations in a copy. Inspect how PIT, KS, calibration error and CRPS respond. Which diagnostic is most sensitive?
4. **Try a truncated alternative.** Replace `daily_demand_base` with an `Empirical` or `Histogram` distribution in a copy of the model and run the total-profit simulation. How do total profit's lower tail and out-of-support behavior change?
5. **Check sensitivity to AD Monte Carlo settings.** Vary `n_mc_samples` and `seed` in `fit_distributions`. Do parameter estimates change? Do p-values change? Explain why.

Further reading:

- [Calibration and backtesting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/calibration.html>)
- [Fit distributions how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/fitting.html>)
- [Data import and result export guide](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>)
- [Data fixtures provenance](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/PROVENANCE.md>)
- [Theory references](<https://qu4nt.github.io/scikit-risk/dev/theory/references.html>)
- [Next chapter: Risk and stoplight analysis](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/08-risk-stoplight.html>)
