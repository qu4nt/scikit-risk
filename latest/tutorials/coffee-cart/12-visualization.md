# Chapter 12: Visualization and result exports

A simulated distribution is easy to misread in a single summary table. A mean can hide a heavy downside, a quantile cannot show whether two strategies cross or whether the probability of meeting a target changes smoothly, and a tornado chart can make a weak driver look important if it is drawn without labels and scales. Visualization is part of the modeling argument, not decoration.

This chapter uses the final Riverbend Coffee model from chapter 11 to build **headless, deterministic charts** with themes, per-node configuration and JSON chart specifications, then exports the underlying data as CSV, optional Parquet and dashboard artifacts.

## What you will build

Using the consolidated 31-node model (no graph changes), you will:

- build a Riverbend `PlotTheme` (`#6f4e37` coffee brown, `#c58b4e` caramel, `#2f4f3a` forest green) and `PlotConfig`/`VisualizationConfig`;
- render ten chart kinds from the `SimulationResult`:
- histogram and density of `total_profit`;
- CDF and exceedance (CCDF) with a 2,000 USD threshold;
- box and violin comparisons of `monthly_profit` and `total_profit`;
- pie and bar charts for `is_profitable` and competitor count;
- scatter of `daily_demand_base` vs `total_profit`;
- tornado chart of `total_profit` factor swings;
- save explicit PNG files, build and render a JSON `chart_spec`, and verify that no files or global Matplotlib state are changed implicitly;
- export tidy CSV tables and optional Parquet files plus a deterministic dashboard export bundle; and
- inspect the same result interactively in the Workbench dashboard, marking extended plots/themes and Parquet/dashboard-export parity as hybrid.

The model hash remains `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7`; the default simulation result checksum remains `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb`.

## Learning goals

By the end of this chapter you will be able to:

- select a chart type that answers a specific decision question rather than defaulting to a histogram;
- explain how headless Matplotlib figure objects, themes and explicit `save_path` calls keep plotting deterministic and side-effect free;
- build JSON-friendly chart specifications and render them later;
- export result samples, summaries and risk metrics to CSV/Parquet with well-defined dtypes and metadata; and
- use the Workbench dashboard for interactive charts and CSV/PNG downloads while documenting hybrid boundaries for extended chart types, themes and Parquet.

## Theory in context

### Choose the chart for the question

Every chart emphasizes a different projection of the same simulated sample:

| Question | Better chart | Why |
| --- | --- | --- |
| What is a typical outcome and how wide is the spread? | Histogram or density | Shows center, skew, modes and spread, but bin width changes appearance. |
| What is the probability of exceeding a threshold? | Exceedance (CCDF) or CDF | Directly shows \\(P(X\>t)\\) or \\(F(x)\\); the eye reads the threshold probability without rescaling. |
| Where is the downside? | Low quantiles/mean/median markers on histogram, CDF, or risk table | Shows where the worst 5% or 10% sits. |
| Which input drives the output? | Tornado chart plus local/global tables | Compares conditional swings across factors; it is not a causal effect. |
| Is a relationship monotone or nonlinear? | Scatter plot | Reveals bands, thresholds, saturation and outliers that correlation coefficients hide. |
| How do two groups compare? | Box or violin plot | Shows medians, spread and tails; violin adds shape but needs enough observations. |
| How are categories distributed? | Bar chart | Easy comparison of counts/proportions; pie is best only for a few parts of a whole. |

For Riverbend Coffee, the most decision-relevant charts are the profit histogram, CDF/exceedance curves around the 2,000 USD target and the tornado chart of the six stochastic factors. The scatter of `daily_demand_base` vs `total_profit` also reveals a feature that summaries hide: the sample splits into two broad bands because the festival contract either contributes a win (positive contribution) or mostly incurs the sunk preparation cost.

### Headless Matplotlib, themes and deterministic output

The scikit-risk visualization API uses Matplotlib's object-oriented `Agg` backend:

- every chart method returns a `matplotlib.figure.Figure`;
- no files are written unless you pass an explicit `save_path`;
- saving to a path without a suffix writes PNG to exactly that path, without implicit sidecar files;
- `PlotTheme`, `PlotConfig` and `VisualizationConfig` style the figure/axes directly without mutating global `matplotlib.rcParams`; and
- figures can be closed with `close=True` or `close_figure` to release resources in batch scripts and tests.

Themes control palette, backgrounds, text/spine/grid colors, font sizes, line width and legend frame. Per-node configuration can set a title, labels, figure size, DPI, bins, markers and quantile markers. A `VisualizationConfig` resolves default → node-specific overrides for a node, and serializes to a deterministic mapping via `to_dict()`/`from_dict()`.

Headless behavior makes charts testable and reproducible: figure bytes depend on the sample, chart kind, options, theme and Matplotlib/FreeType versions. Cross-platform chart PNG bytes may differ because of font rasterization even when the data are identical, so tests assert structure, file signatures and metadata rather than cross-platform PNG checksums.

### Chart specifications

`result.chart_spec(node, kind=..., ...)` builds a JSON-friendly mapping that records:

- kind and node (or input/output nodes for scatter);
- resolved config and theme;
- chart options (bins, quantiles, threshold, etc.);
- tornado rows when applicable; and
- optional `save_path`.

A spec can be persisted or sent to a UI and later rendered with `result.render_chart_spec(spec, save_path=...)`. This separates **what to draw** from **when/where to draw it**, which is how the Workbench and report layers share chart inputs while keeping file writes explicit. Do not put absolute machine paths in committed chart specs; let the renderer receive an explicit `save_path` at render time.

### CSV, Parquet and dashboard exports

Result exports are handled by `export_results` (and convenience wrappers):

- **CSV** is human-readable and universal; pandas dtypes are inferred on read, and ragged/object arrays are serialized as JSON strings.
- **Parquet** preserves numeric/boolean dtypes and nested metadata where practical and is suitable for large tabular handovers; it requires the optional `parquet` extra (`pyarrow`).
- **`metadata.json`** records result metadata, node metadata, seed/nsim, sampler/run config, correlation diagnostics and checksums deterministically (without timestamps by default unless a manifest is included).
- Optional `risk_metrics.*` tables add VaR/CVaR at requested confidence levels and tail direction.
- The Workbench dashboard export writes summary/risk/stoplight/sensitivity/ tornado CSVs plus a PNG chart through the shared service layer and enforces workspace path confinement.

**Assumptions and limitations.** Charts are summaries of one fixed sample and model; they do not add statistical uncertainty bands unless you draw them or repeat runs across seeds. Histogram bin choice, axis limits, log scales, truncated axes and overly small samples can distort impressions. Pie charts are poor for comparing many categories, violin plots need enough points per group, and scalar correlation/scatter views cannot establish causation. Parquet export requires `pyarrow`; missing extras fail with actionable install guidance rather than silently falling back. The Workbench dashboard exposes histogram/density/CDF/exceedance charts and ECharts convergence/tornado/ scenario views, but not every extended Matplotlib chart type, custom theme or Parquet export (parity items `G8`/`G9`).

See the [visualization guide](<https://qu4nt.github.io/scikit-risk/dev/guides/visualization.html>) and [data import/export guide](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>) for the full API reference.

## Change the model, node by node

No nodes, edges, parameters, correlations, scenarios or settings change in chapter 12. The model remains the consolidated final model from chapter 11. The DAG is unchanged:

Model DAG: Riverbend Coffee: second cart and festival contract 31 nodes · 35 edges · valid (0 errors · 0 warnings)

Diff against previous model: unchanged from chapter 11 (0 added, 0 removed, 0 changed nodes or edges). The full graph is [`dag-step-11-yaml-cli.svg`](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg>) ([terminal view](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.txt>)). Visualization is a read-only projection of simulation results, so it must not require changing the model contract.

## Build it in Python

### Theme, configuration and headless charts

```
from skrisk import (
    PlotConfig,
    PlotTheme,
    VisualizationConfig,
    load_model,
)

model = load_model("examples/models/riverbend_coffee.yaml")
result = model.run(seed=42, nsim=4_096)

theme = PlotTheme(
    name="riverbend",
    palette=("#6f4e37", "#c58b4e", "#2f4f3a", "#b45309", "#8b5e3c"),
    grid=True,
    grid_alpha=0.22,
    axes_facecolor="#fffdf9",
    text_color="#1f2937",
    title_size=13,
)
config = VisualizationConfig(
    theme=theme,
    default=PlotConfig(figsize=(8.8, 4.4), dpi=150, grid=True),
).with_node(
    "total_profit",
    title="Total monthly profit",
    xlabel="Total monthly profit (USD)",
)

result.histogram(
    "total_profit",
    bins=40,
    show_mean=True,
    show_median=True,
    quantiles=(0.05, 0.50, 0.95),
    config=config,
    title="Total monthly profit distribution (nsim=4096)",
    save_path="out/riverbend-histogram.png",
    save_kwargs={"bbox_inches": "tight", "pad_inches": 0.12},
    close=True,
)

result.plot_exceedance(
    "total_profit",
    threshold=2_000.0,
    config=config,
    title="Exceedance probability for total monthly profit",
    save_path="out/riverbend-exceedance.png",
    close=True,
)
```

The checkpoint renders all ten supported chart kinds to a temporary directory and asserts the PNG signature, file size, closed figures and unchanged `matplotlib.rcParams`. The other chart calls follow the same pattern; for example:

```
result.density("total_profit", config=config)
result.plot_cdf("total_profit", show_mean=True, show_median=True, config=config)
result.box(["monthly_profit", "total_profit"], config=config)
result.violin(["monthly_profit", "total_profit"], config=config)
result.pie("is_profitable", config=config)
result.bar("festival_num_competitors", config=config)
result.scatter(
    "daily_demand_base",
    "total_profit",
    config=PlotConfig(
        title="Total monthly profit vs daily demand",
        xlabel="Daily base demand (cups/day)",
        ylabel="Total monthly profit (USD)",
        figsize=(8.8, 4.6),
    ),
    theme=theme,
)
result.tornado_chart("total_profit", config=config)
```

### Chart specification round-trip

```
spec = result.chart_spec(
    "total_profit",
    kind="histogram",
    bins=40,
    show_mean=True,
    show_median=True,
    quantiles=(0.05, 0.50, 0.95),
    config=config,
)
json_text = __import__("json").dumps(spec, sort_keys=True, allow_nan=False)
figure = result.render_chart_spec(spec, save_path="out/from-spec.png", close=True)
```

The spec records the resolved node, kind, theme/config and options; rendering writes only to the explicit path. Keep specs free of machine-specific paths; for deterministic committed artifacts, create the spec without `save_path` and pass the output path at render time.

### CSV, Parquet and dashboard exports

```
from skrisk import export_results
from skrisk.services import export_result_dashboard

artifacts = export_results(
    result,
    "out/riverbend-csv",
    formats=("csv",),  # add "parquet" when pyarrow is installed
    nodes=["total_profit"],
    include_samples=True,
    include_summary=True,
    include_risk_metrics=True,
    include_metadata=True,
    include_manifest=False,
    confidence_levels=(0.90, 0.95),
    tail="lower",
)
print(artifacts.files)

dashboard = export_result_dashboard(
    result,
    "out/riverbend-dashboard",
    outputs=["total_profit"],
    selected_output="total_profit",
    chart_kind="cdf",
    threshold=2_000.0,
    confidence_levels=(0.90, 0.95),
    risk_tail="lower",
    stoplight_thresholds=(0.0, 2_000.0),
    theme=theme,
)
print(dashboard.files)
```

`export_results` writes `samples.csv`, `summary.csv`, optional `risk_metrics.csv` and deterministic `metadata.json`. `export_result_dashboard` writes dashboard-ready CSVs plus `dashboard-cdf-total_profit.png` (or the selected chart kind) through the shared service layer. The Parquet branch in the checkpoint runs when `pyarrow` is present and otherwise prints the exact install guidance.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-12-visualization.py
```

Expected output on a machine with the optional `parquet` extra installed:

```
Nodes: 31
Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7
Chart kinds: histogram, density, cdf, exceedance, box, violin, pie, bar, scatter, tornado
Chart files: 10 rendered + 1 chart spec
Chart spec node: total_profit
CSV export: metadata.json, risk_metrics.csv, samples.csv, summary.csv
Parquet export: 4 files
Dashboard export: dashboard-cdf-total_profit.png, dashboard-risk-metrics.csv, dashboard-sensitivity.csv, dashboard-stoplight.csv, dashboard-summary.csv, dashboard-tornado.csv
Expected total profit: 2,060.41
```

Without `pyarrow`, the Parquet line becomes `Parquet export: skipped (install 'uv sync --extra parquet' or 'uv add "scikit-risk[parquet]"')`. The complete script is [`step-12-visualization.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-12-visualization.py>).

## Build it from YAML and the CLI

The model YAML is unchanged from chapter 11; chapter 12 adds no YAML fields. The CLI produces the underlying data artifacts, while charts themselves are rendered through the Python visualization API (there is no `skrisk plot` subcommand in this version):

```
uv run skrisk validate examples/models/riverbend_coffee.yaml
uv run skrisk run examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-step-12 --seed 42 --nsim 4096 \
  --sampler latin_hypercube --json
```

The run directory contains `summary.csv`, `samples.csv`, `all_samples.csv`, `results.json` and `manifest.json`; use `export_results` in Python for Parquet, risk metrics and deterministic metadata tables, or use the Workbench dashboard export for CSV/PNG artifacts. A minimal Python CLI-independent export command is:

```
uv run python - <<'PY'
from skrisk import export_results, load_model
model = load_model("examples/models/riverbend_coffee.yaml")
result = model.run(seed=42, nsim=4096)
export_results(
    result,
    "/tmp/riverbend-export",
    formats=("csv",),
    nodes=["total_profit"],
    include_risk_metrics=True,
    confidence_levels=(0.90, 0.95),
    tail="lower",
)
PY
```

The committed visualization artifacts from this chapter are listed in `examples/tutorials/coffee_cart/reference-metadata.json` and include the five docs charts plus:

- `examples/tutorials/coffee_cart/artifacts/visualization/chart-specs.json`;
- `artifacts/visualization/csv/{samples.csv,summary.csv,risk_metrics.csv,metadata.json}`; and
- `artifacts/visualization/dashboard/dashboard-*.csv` and `dashboard-cdf-total_profit.png`.

The generator `uv run python scripts/generate_tutorial_artifacts.py --check` verifies these checksums and the committed report/reproducibility artifacts covered in chapters 13-14.

## Build it in the Workbench

The Workbench **Results** dashboard uses the same shared analytics and visualization service layer for interactive output:

1. Open the saved final run `runs/final` on the **Results** page (or open `examples/models/riverbend_coffee.yaml` and run it on the **Run** page).
2. In **Dashboard controls**, select **Output** = `total_profit`.
3. Choose **Distribution chart** = `Exceedance (CCDF)`, enter **Exceedance threshold (optional)** = `2000`, and optionally enter **Stoplight thresholds** = `0, 2000`.
4. Scroll to **Distribution charts**. The caption says `exceedance chart for    total_profit (threshold 2000)`, and the chart annotates `P(X > 2000) = 0.5325` at the threshold.
5. Use **Download chart PNG** or **Download summary CSV** for individual artifacts, or set **Dashboard export directory** (`runs/final/dashboard-export`) and click **Export dashboard CSV/PNG** to write the full dashboard bundle inside the workspace.

![Workbench Results dashboard distribution chart for total\_profit showing exceedance probability at threshold 2000 USD](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-dashboard-step-12.png>)

*Figure 12.1 — The chapter 12 Workbench dashboard after selecting `total_profit`, `Exceedance (CCDF)` and threshold `2000`. The chart matches the Python exceedance chart and the saved run's result checksum; dashboard tables and export buttons are controlled above the chart region.*

> [!NOTE]
>
> **Workbench path and hybrid boundaries**
>
> The Workbench directly provides histogram/density/CDF/exceedance charts, ECharts convergence/tornado/scenario views, summary/risk/stoplight/ sensitivity tables and CSV/PNG downloads or dashboard exports. Extended Matplotlib chart types (box, violin, pie, bar, scatter), custom `PlotTheme`/`VisualizationConfig` palettes, chart-spec JSON authoring and Parquet export/read are Python/CLI hybrid paths (parity audit items `G8` and `G9`). The Workbench dashboard does not accept arbitrary Python chart configuration; export the data or render extended charts in Python and attach the resulting PNG/CSV to your report.

## Run it and interpret the result

The committed Riverbend charts from the final model make the distribution readable in several ways:

![Histogram of total monthly profit with mean, median and 5th/95th percentiles](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-histogram.png>)

*Figure 12.2 — Total monthly profit histogram (`nsim=4096`, LHS, seed 42). The dashed mean is 2,060 USD, the dotted median is 2,192 USD and the dash-dot markers show P05 (-156.9) and P95 (3,887.1). The bimodal-looking structure reflects festival win/loss bands.*

![Empirical CDF of total monthly profit with mean and median markers](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-cdf.png>)

*Figure 12.3 — Empirical CDF of `total_profit`. The CDF crosses 0.5 near 2,192 USD (median) and makes the left tail directly visible.*

![Exceedance probability curve for total monthly profit with threshold 2000 USD](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-exceedance.png>)

*Figure 12.4 — Exceedance probability \\(P(X\>t)\\) for `total_profit`, annotated at threshold 2,000 USD where `P(X > 2000) = 0.5325`. This is the same 53.2% target probability reported in chapters 8-10.*

![Tornado chart of total monthly profit 10th-90th percentile factor swings](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-tornado.png>)

*Figure 12.5 — Tornado chart of `total_profit` factor swings. Daily demand dominates with a +2,004 USD swing; rainy days, competitor count, variable cost, delivery cost and spoilage follow. Bar colour encodes sign and labels carry the factor names and swings.*

![Scatter plot of daily base demand versus total monthly profit showing two festival outcome bands and capacity flattening](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-scatter.png>)

*Figure 12.6 — Scatter of `daily_demand_base` vs `total_profit`. Positive association is clear, with two broad bands from festival win/loss outcomes and visible flattening at high demand where capacity limits bind.*

### Reading the result

| Artifact | Expected value | Interpretation |
| --- | --- | --- |
| Chart kinds | 10 rendered + 1 JSON spec | All headless chart families exercised |
| Histogram markers | mean 2,060, median 2,192, P05 -157, P95 3,887 | Center, skew and tails agree with summary tables |
| Exceedance at 2,000 | `0.5325` (53.2%) | Directly matches target probability |
| Tornado top swing | `daily_demand_base` +2,004 USD | Demand dominates conditional profit swings |
| Scatter shape | two bands + flattening | Festival win/loss and capacity nonlinearities visible |
| CSV export files | `samples.csv`, `summary.csv`, `risk_metrics.csv`, `metadata.json` | Tidy tabular handover with risk metrics |
| Parquet export | 4 files when `pyarrow` installed, else explicit skip | Optional dtype-preserving format |
| Dashboard export files | 5 CSVs + 1 PNG | Same service path as Workbench dashboard export |
| Theme/global state | `matplotlib.rcParams` unchanged, no implicit files | Safe for scripts, reports and tests |

### Interpretation checklist

- Choose the chart for the decision question: CDF/exceedance for threshold probabilities, histogram/density for shape, tornado for drivers and scatter for nonlinear relationships.
- Check axes, bins, thresholds and sample size before reading shape; compare histogram markers and CDF/TARGET annotations against the summary table.
- Verify theme/config/state assumptions: no global `rcParams` mutation and no implicit file writes; save only to explicit output paths.
- Inspect exported CSV/Parquet columns and metadata rather than inspecting only the chart image; export metadata should carry the result checksum.
- Check optional extras explicitly: failing Parquet when `pyarrow` is absent is expected and has a documented install fix.
- Note the Workbench chart is the same result/analytics but a different presentation layer; extended chart types and themes remain Python hybrid.

> [!WARNING]
>
> **Pitfall: pretty charts do not fix a bad sample or bad model**
>
> A polished histogram, CDF or tornado chart is still a summary of one finite simulation sample and the model's assumptions. Check convergence and tail counts (chapter 6), calibration (chapter 7) and correlation/Sobol caveats (chapters 5 and 9) before drawing conclusions from a chart. Also remember that axis limits, bin widths and log scales can change the visual story; label units and thresholds explicitly.

## Checkpoint

**Python checkpoint**: [`step-12-visualization.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-12-visualization.py>)  
**Portable model YAML**: [`step-11-yaml-cli.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml>) (reused because chapter 12 changes no model structure or settings)  
**Committed charts**: [histogram](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-histogram.png>) · [CDF](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-cdf.png>) · [exceedance](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-exceedance.png>) · [tornado](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-tornado.png>) · [scatter](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-12-scatter.png>)  
**Committed tabular/dashboard artifacts**: [chart specs](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/artifacts/visualization/chart-specs.json>) · [CSV exports](<https://github.com/qu4nt/scikit-risk/tree/main/examples/tutorials/coffee_cart/artifacts/visualization/csv>) · [dashboard exports](<https://github.com/qu4nt/scikit-risk/tree/main/examples/tutorials/coffee_cart/artifacts/visualization/dashboard>)  
**Workbench**: [dashboard chart screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-dashboard-step-12.png>)

| Check | Expected value |
| --- | --- |
| Model hash (unchanged) | `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7` |
| Result checksum (unchanged) | `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |
| Chart kinds | histogram, density, cdf, exceedance, box, violin, pie, bar, scatter, tornado |
| Chart files | 10 PNGs + 1 spec render |
| Exceedance at 2,000 USD | `0.5325` |
| CSV export files | `samples.csv`, `summary.csv`, `risk_metrics.csv`, `metadata.json` |
| Dashboard export files | 5 CSVs + `dashboard-cdf-total_profit.png` |
| Optional Parquet | 4 files with `pyarrow`; explicit skip message otherwise |
| Committed metadata check | `uv run python scripts/generate_tutorial_artifacts.py --check` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes and report/package contract metadata are canonical and portable. Result checksums and chart-file hashes are recorded in the reference environment; compare Python/YAML results and repeated runs on your own platform, and expect font rasterization/package differences if you regenerate PNGs locally. Committed file SHA-256 checks verify the checked-in artifacts did not drift.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-12-visualization.py
uv run python scripts/generate_tutorial_artifacts.py --check
```

## Common pitfalls

Common misinterpretations and recovery:

- **Expecting implicit files.** Charts write nothing unless `save_path` is passed; `save_path` must be a file path, not an existing directory. Pass an explicit path in `out/`, `/tmp/` or a workspace directory.
- **Mutating global plotting state.** Use `PlotTheme`/`PlotConfig` rather than changing `matplotlib.rcParams`; restore state and close figures in batch scripts to avoid memory leaks.
- **Reading one visual as the whole story.** A histogram bin change or a truncated axis can exaggerate differences; pair distributions with CDF/ exceedance curves and numeric summaries, and check sample counts.
- **Pie/bar/violin misuse.** Pie charts are poor with many categories; violin plots need enough observations; for boolean `is_profitable`, a bar/pie is descriptive but cannot replace the loss magnitude shown by VaR/CVaR.
- **Nondeterministic chart metadata.** Avoid embedding timestamps or machine paths in chart specs/artifacts; use fixed sample/model and explicit output metadata.
- **Parquet import errors.** Install `uv sync --extra parquet` or use CSV; exported object/ragged columns are JSON strings by design.
- **Forgetting dashboard workspace confinement.** Dashboard export paths are workspace-relative and reject traversal; export outside the workspace only with an explicit trusted path in Python/CLI where supported.
- **Assuming every Workbench chart is available.** Box/violin/pie/bar/scatter, custom themes/configs, chart specs and Parquet are Python/CLI hybrid paths (`G8`/`G9`); the Workbench dashboard covers the core interactive charts and CSV/PNG export.

## Exercises and further reading

1. **Compare CDF and exceedance.** Render both charts for `monthly_profit` and `total_profit`. At which thresholds do the curves differ most, and why is an exceedance curve easier for a non-technical reader asking about the 2,000 USD target?
2. **Design a theme.** Change the palette to a grayscale print theme and render the histogram and tornado chart. Confirm `matplotlib.rcParams` remains unchanged before and after.
3. **Explore the scatter bands.** Color or facet the scatter by `festival_win` using Python/Matplotlib after exporting the samples; explain the two bands you see in Figure 12.6.
4. **Export Parquet.** Install the `parquet` extra, export `samples`/ `summary`/`risk_metrics` to Parquet, read them back with pandas, and verify dtypes match CSV output plus metadata column preservation.
5. **Export the dashboard bundle.** Click **Export dashboard CSV/PNG** for the saved final run and compare its CSV/PNG filenames and values with the committed `artifacts/visualization/dashboard/` bundle.
6. **Pick a chart for a stakeholder.** Write a short memo to Maya: choose one chart for the board, one for the operations manager and one for the analyst, and defend each choice with the decision question it answers.

Further reading:

- [Visualization guide](<https://qu4nt.github.io/scikit-risk/dev/guides/visualization.html>)
- [Data import and result export guide](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>)
- [Risk metrics guide](<https://qu4nt.github.io/scikit-risk/dev/guides/risk-metrics.html>)
- [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>)
- [Next chapter: Reports, branding and academic mode](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/13-reporting.html>)
