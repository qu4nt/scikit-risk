# Result visualization and headless plot export

`SimulationResult` provides a headless-first Matplotlib visualization API. Every chart method returns a :class:`matplotlib.figure.Figure`, uses an object-oriented `Agg` canvas, and writes **no files** unless an explicit `save_path` is supplied:

```
import matplotlib

matplotlib.use("Agg")

from skrisk import Model

model = Model(seed=42, nsim=5_000)
model.add_distribution("price", "normal", {"loc": 100.0, "scale": 10.0})
model.add_distribution("demand", "normal", {"loc": 500.0, "scale": 80.0})
model.add_distribution("channel", "categorical", {"labels": ["direct", "reseller"]})
model.add_output_formula("revenue", "price * demand")
result = model.run()

figure = result.histogram("revenue", bins=30)
figure.savefig("revenue_histogram.png")  # explicit caller save
figure.clear()

saved = result.plot_cdf(
    "revenue",
    save_path="plots/revenue_cdf.png",  # explicit API save
)
```

The returned figure can be passed directly to report, notebook or UI layers. `save_path` accepts a file path (parent directories are created on request); it must not be an existing directory. Paths without an extension are written exactly as given using PNG, so no implicit side files are produced. Keep figures alive as long as you need them, or call `figure.clear()` / `skrisk.visualization.close_figure(figure)` (or pass `close=True`) to release axes and artists in headless tests.

## Chart types

Methods are available both on `SimulationResult` and as module-level functions in `skrisk.visualization` for raw arrays:

| Chart | Result API | Module function | Notes |
| --- | --- | --- | --- |
| Histogram | `result.histogram(node)` | `plot_histogram(values)` | Aligned discrete/boolean frequency bars; continuous histogram otherwise. |
| Density | `result.density(node)` | `plot_density(values)` | Density histogram with empirical Gaussian KDE overlay. |
| CDF/ECDF | `result.plot_cdf(node)` | `plot_cdf(values)` | Empirical step CDF, discrete/boolean aware. |
| Exceedance/CCDF | `result.plot_exceedance(node, threshold=...)` / `result.plot_ccdf(node)` | `plot_exceedance` / `plot_ccdf` | Survival probability `P(X > x)` or `P(X >= x)` (`inclusive=True`), optional threshold guides. |
| Box | `result.box(node_or_nodes)` | `plot_box(data)` | One series or named series mapping; boolean ticks supported. |
| Violin | `result.violin(node_or_nodes)` | `plot_violin(data)` | One series or named series mapping; boolean ticks supported. |
| Pie | `result.pie(node)` | `plot_pie(values)` | Deterministic empirical category counts. |
| Bar | `result.bar(node)` | `plot_bar(values)` | Deterministic discrete/boolean/categorical frequency bars. |
| Scatter | `result.scatter(input_node, output_node)` | `plot_scatter(x, y)` | Drops non-finite pairs, preserves equal-length pairing. |
| Tornado | `result.tornado_chart(output, ...)` | `plot_tornado(data)` / `tornado_chart(...)` | Horizontal low/high output swings sorted by absolute swing descending. |

A generic dispatcher is also available:

```
figure = result.plot("revenue", kind="density")
figure = result.plot("revenue", kind="exceedance", threshold=50_000)
figure = result.plot(kind="scatter", input_node="price", output_node="revenue")
```

Supported kind aliases include `hist`, `density`/`kde`, `cdf`/`ecdf`, `exceedance`/`ccdf`/`survival`, `box`/`boxplot`, `violin`/`violinplot`, `pie`/`piechart`, `bar`/`barchart`, `scatter`/`scatterplot` and `tornado`/`tornado_chart`.

### Discrete, boolean and categorical nodes

- Boolean and low-cardinality integer nodes use aligned frequency/probability bars for histograms and `False`/`True` tick labels for CDF, exceedance, box and violin charts.
- Pie and bar charts compute deterministic sorted category counts for numeric, boolean, categorical and object nodes.
- Histogram, density, CDF, exceedance, box and violin charts require numeric or boolean observations and raise an informative `InvalidParameterError` for categorical/string data.

### Tornado charts

`result.tornado_chart(output, ...)` accepts tornado/sensitivity data in any of these forms:

- a `TornadoResult`/sensitivity result object with `.rows` or `.to_dataframe()`;
- a pandas `DataFrame` of tornado rows;
- a mapping from factor name to row data, a row mapping, or a sequence of row mappings/objects (supporting fields such as `factor`, `label`, `output_low`, `output_high`, `swing`, `absolute_swing`, `baseline` and `factor_low`/`factor_high`).

Pass it with `data=...` or `sensitivity=...`. When omitted, `result.tornado_data(output)` is used if the model/result provides it; otherwise low/high quantile swings are derived directly from the simulation result samples and node metadata. Set `sort=False` to preserve input row order or `show_values=False` to hide swing annotations.

## Themes and per-node configuration

`PlotTheme`, `PlotConfig` and `VisualizationConfig` provide deterministic styling without mutating global Matplotlib/Seaborn state:

```
from skrisk import PlotConfig, PlotTheme, VisualizationConfig

theme = PlotTheme(
    name="report",
    palette=("#1f77b4", "#d62728", "#2ca02c"),
    grid=True,
    grid_alpha=0.25,
)
config = VisualizationConfig(
    theme=theme,
    default=PlotConfig(figsize=(7.5, 4.0), dpi=120, legend=False),
).with_node("revenue", title="Revenue distribution", bins=40, color="#1f77b4")

result.histogram("revenue", config=config)
result.plot_cdf("revenue", config=config, title="Revenue CDF")
```

Charts accept per-call options such as `bins`, `density`, `kde`, `color`, `alpha`, `title`, `xlabel`, `ylabel`, `figsize`, `dpi`, `grid`, `legend`, `show_mean`, `show_median`, `quantiles`, `marker_size`, `line_width`, `rotate_xticks`, `autopct`, `sort` and `show_values`. Theme colors, figure and axes backgrounds, text/spine/tick colors, grid alpha and font sizes are applied directly to each figure/axis via the object API; `matplotlib.rcParams` is not changed.

## Chart specifications for reports and UIs

Charts can be described as JSON-friendly dictionaries without rendering or writing anything:

```
spec = result.chart_spec("revenue", kind="histogram", config=config)
payload = spec  # json.dumps(spec) is safe

figure = result.render_chart_spec(spec, save_path="plots/revenue.png")
# module-level equivalent:
from skrisk.visualization import render_chart_spec

figure = render_chart_spec(result, spec)
```

`build_chart_spec`/`chart_spec` record the chart kind, node(s), resolved configuration/theme, options, optional `save_path` and tornado rows. Rendering a spec is side-effect-free unless `save_path` is supplied.

## Legacy `RiskProject` plotting migration

`RiskProject.generate_histogram()` and `RiskProject.generate_piechart()` are deprecated and now emit `DeprecationWarning`. They delegate to `plot_histogram`/`plot_pie` for backward compatibility, preserving the legacy incremental PNG filenames, `file_path` directory/temporary-directory behavior and `last_generated_graphic` attribute; they no longer require Seaborn.

| Legacy | New API |
| --- | --- |
| `project.generate_histogram(node, title=..., file_path=dir)` | `result.histogram(node, title=..., save_path=dir / "file.png")` |
| `project.generate_piechart(node, title=..., file_path=dir)` | `result.pie(node, title=..., save_path=dir / "file.png")` |

New code should use the explicit `save_path` API above so output locations are fully under the caller's control. Legacy plotting methods emit `DeprecationWarning` with the replacement and removal target; see the [RiskProject migration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>).
