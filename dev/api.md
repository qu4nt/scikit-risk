# API Reference

This reference is generated from the Python source docstrings with [`mkdocstrings`](<https://mkdocstrings.github.io/>) using the NumPy docstring convention. Every stable public object is importable directly from `skrisk`; the complete grouped export list, typing guarantees and deprecation policy are documented in [Public API and versioning](<https://qu4nt.github.io/scikit-risk/dev/guides/public-api.html>).

The deprecated legacy graph API (`RiskProject`) is summarized at the end and covered in detail by the [RiskProject migration guide](<https://qu4nt.github.io/scikit-risk/dev/guides/migrating-from-riskproject.html>) and [RiskProject migration lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/riskproject-migration-lab.html>). For runnable examples covering every distribution, safe expression and operation, custom registration and the CLI, see the [appendices and labs](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/index.html>).

## Core model and simulation

A probabilistic model represented as a directed acyclic graph.

Nodes can be constants/inputs, random distributions, formula/operation nodes or output nodes. Calling :meth:`run` validates the graph and evaluates every node exactly once in topological order using a fresh random generator.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `int or other seed accepted by numpy.random.default_rng` | Seed used for random sampling. | `42` |
| `nsim` | `int` | Default number of simulated observations. | `1000` |
| `metadata` | `mapping of str to Any` | Metadata stored with the model and copied into each result. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Default sampling strategy for :meth:`run`: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. | `"monte_carlo"` |
| `workers` | `int` | Default number of worker processes for independent simulation chunks. `1` runs single-process; larger values enable process-based parallelism and can be overridden per :meth:`run` call. | `1` |
| `declared_scenarios` | `mapping` | Named scenario declarations carried with the model (for example when loaded from a portable YAML file). | `None` |
| `report_settings` | `mapping` | Report configuration carried with the model and serialized separately from simulation semantics. | `None` |

Examples:

```
>>> model = Model(seed=1, nsim=100)
>>> model.add_input("bid", 10)
>>> model.add_distribution(
...     "cost", "triangular", {"left": 8, "mode": 9, "right": 12}
... )
>>> model.add_output("profit", lambda bid, cost: bid - cost, ("bid", "cost"))
>>> result = model.run()
>>> result.seed
1
```

## `_correlations = []`

## `_nodes = {}`

## `_source_path = None`

## `compare_scenarios = run_scenarios`

## `declared_scenarios = copy.deepcopy(dict(declared_scenarios or {}))`

## `format_version`

Portable model format version represented by this model.

## `global_sensitivity = sobol_indices`

## `metadata = copy.deepcopy(dict(metadata or {}))`

## `model_hash`

Canonical SHA-256 hash of this model's portable representation.

## `node_names`

Names of all nodes in declaration order.

## `nsim = nsim`

## `output_names`

Names of the model output nodes.

## `report_settings = copy.deepcopy(dict(report_settings or {}))`

## `sampler = normalize_sampler(sampling)`

## `sampling = self.sampler.method`

## `scenario_sweep = run_scenario_sweep`

## `scenarios = run_scenarios`

## `schema_version`

Alias for :attr:`format_version`.

## `seed = seed`

## `sobol = sobol_indices`

## `sobol_sensitivity = sobol_indices`

## `source_path`

Path this model was loaded from or saved to, when known.

## `sweep = run_scenario_sweep`

## `workers = workers`

## `__contains__(name)`

## `__init__(seed=42, nsim=1000, metadata=None, *, sampling='monte_carlo', workers=1, declared_scenarios=None, report_settings=None)`

## `_add_expression_node(name, expression, *, description, rowwise, node_type, incoming_nodes)`

## `_add_node(spec)`

## `_dependency_names(spec)`

## `_expression_error_code(error)`

## `_find_cycle()`

## `_normalize_incoming(incoming_nodes)`

## `_topological_order()`

## `_validate_correlations(report)`

## `_validate_distribution_spec(name, spec, report)`

## `_validate_operation_spec(name, spec, report)`

## `_validate_reachability(report)`

## `add_distribution(name, distribution, parameters=None, description='')`

Add a stochastic node sampled from a distribution.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `distribution` | `str or Distribution` | A registered coordinator specification from :mod:`skrisk.distributions` (for example `Normal(mu=0, sigma=1, lower=-1)`) or a legacy NumPy `Generator` distribution name (for example `"triangular"` or `"binomial"`). | *required* |
| `parameters` | `mapping of str to Any` | Keyword parameters passed to a string-named distribution. Must be omitted/empty when passing a `Distribution` object. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |

## `add_expression(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Alias for :meth:`add_formula`.

## `add_formula(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Add a safe expression formula node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `expression` | `str or Expression` | Safe expression source referencing node names directly (for example `"price * quantity - cost"`). See :mod:`skrisk.expressions` for the supported syntax and functions. | *required* |
| `incoming_nodes` | `mapping or sequence` | Optional mapping from expression variable names to node names (or a positional sequence matching the expression's variables). For convenience a third positional string is interpreted as `description`. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Evaluate the expression once per observation. Expressions are vectorized over arrays by default. | `False` |
| `output` | `bool` | Create an output node instead of an intermediate operation node. | `False` |

## `add_input(name, value, description='')`

Add a constant/input node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `value` | `Any` | Constant value or parameter returned during evaluation. | *required* |
| `description` | `str` | Human-readable description of the node. | `''` |

## `add_operation(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a formula/operation node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable evaluated with predecessor values, a registered operation name from :mod:`skrisk.operations`, or a compiled :class:`skrisk.expressions.Expression`. Vectorized callables receive arrays for the current chunk and must return a scalar or a 1-D array matching the chunk. Row-wise callables (`rowwise=True`) are invoked once per observation with scalar or per-observation predecessor values and may return arbitrary objects/ragged values. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. For a safe expression string, a mapping maps expression variable names to node names; omitted variables default to nodes of the same name. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation. A row-wise callable may declare a keyword-capable `rng` parameter to receive a deterministic per-observation `numpy.random.Generator`. | `False` |

## `add_output(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable, registered operation name or compiled expression evaluated with predecessor values to produce the output. Supports vectorized and `rowwise=True` semantics like :meth:`add_operation`. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation; supports an injected deterministic `rng` parameter as in :meth:`add_operation`. | `False` |

## `add_output_formula(name, expression, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node from a safe expression.

## `canonical_dict()`

Return the canonical order-independent mapping for this model.

## `canonical_hash(*, algorithm='sha256')`

Return this model's canonical hexadecimal hash.

## `canonical_json()`

Return compact canonical JSON text for this model.

## `clone()`

Return an independent deep copy of this model.

The clone preserves node specifications, correlations, metadata, simulation defaults and sampling configuration. Later edits to the clone do not affect the original model.

## `export_rng_info(seed=None, *, sampling=None)`

Export the RNG scheme, seed, sampler and derived node seeds.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed to describe; defaults to the model seed. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Sampling strategy to describe; defaults to the model's configured sampler. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | Mapping with `rng_scheme_version`, `seed`, `seed_fingerprint`, `nsim`, `sampling_method`, `sampling` and per-distribution-node `seed_words`/`seed_hex` entries. |

## `from_dict(data)`

Build and validate a model from a portable model dictionary.

## `from_yaml(text)`

Build and validate a model from safe YAML text.

## `from_yaml_file(path)`

Build and validate a model from a YAML file path.

## `replay(source, *, verify=True, strict_environment=False)`

Replay a previous run, exported RNG description or run manifest.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(SimulationResult, mapping or path)` | A previous result (uses its `seed` and `nsim`), an exported RNG info mapping from :meth:`export_rng_info`, or a versioned run manifest (mapping, JSON path, stream or JSON text). Manifests are verified against the model identity and recorded result checksums. | *required* |
| `verify` | `bool` | Verify model identity, result checksums and manifest metadata for versioned manifests. When false the run is re-executed without checksum enforcement. | `True` |
| `strict_environment` | `bool` | Treat Python/platform/package/lockfile differences as replay mismatches for versioned manifests. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Reproduced result using the same model seed, sampling settings and simulation size. Verified manifest replays carry a `replay_verification` report. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source is missing a seed or uses an unsupported RNG scheme. |
| `ReplayMismatchError` | If manifest verification detects a model, result or strict environment mismatch. |
| `TypeError` | If the source type is not supported. |

## `replay_from_manifest(manifest, *, verify=True, strict_environment=False)`

Replay a versioned run manifest against this model.

## `run(*, nsim=None, seed=None, chunk_size=None, progress=None, memory_limit_bytes=None, sampling=None, distribution_samples=None, workers=None, manifest_path=None, input_data=None)`

Validate and simulate the model in topological order.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nsim` | `int` | Override the model's default number of simulations. | `None` |
| `seed` | `(int, str, bytes or SeedSequence)` | Override the model's default seed. | `None` |
| `chunk_size` | `int` | Number of observations evaluated per chunk. Results are identical for any chunk size; larger chunks trade memory for less overhead. | `None` |
| `progress` | `callable` | Callback receiving a :class:`skrisk.engine.ProgressEvent` after each chunk. Return `False` to cancel (raises :class:`skrisk.exceptions.SimulationCancelled`). | `None` |
| `memory_limit_bytes` | `int` | Optional memory hint used to cap the effective chunk size based on the number of model nodes. Result arrays still scale with `nsim`; the cap bounds per-chunk working temporaries. | `None` |
| `sampling` | `(str, Sampler, mapping or None)` | Sampling strategy override for this run: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. Defaults to the model's configured sampler. | `None` |
| `distribution_samples` | `mapping of str to array-like` | Explicit samples for every distribution node. Mainly used by global sensitivity / counterfactual evaluations. | `None` |
| `workers` | `int` | Number of worker processes for independent chunks. `1` (default model setting) runs single-process; larger values use process-based parallelism with identical deterministic results and streams. When `chunk_size` is omitted and `workers > 1`, chunks are auto-sized to spread work across workers. | `None` |
| `manifest_path` | `path` | If supplied, write the run's JSON reproducibility manifest to this explicit path after execution. | `None` |
| `input_data` | `(LoadedData, sequence or mapping)` | External input-data provenance recorded in the run manifest under `input_data.files` (and optional explicit `hashes` for mappings). Use :func:`skrisk.data.load_data` results to include validated CSV/XLSX file/column hashes. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Container with values for every node, output values, metadata, seed, simulation size, node metadata, run configuration and captured run provenance. |

Raises:

| Type | Description |
| --- | --- |
| `ModelValidationError` | If the model is invalid. Specific subclasses such as `CycleError`, `UnknownDistributionError` or `InvalidParameterError` are raised when all errors belong to a single category; the collected report is attached as `report`. |
| `SimulationCancelled` | If a progress callback returns `False`. |

## `run_declared_scenarios(**kwargs)`

Run the scenarios declared on this model (for example from YAML).

## `run_scenario(scenario, **kwargs)`

Run one scenario on a model clone and return its SimulationResult.

## `run_scenario_sweep(parameter, values, **kwargs)`

Run a one-parameter scenario sweep and return a comparison object.

## `run_scenarios(scenarios, **kwargs)`

Run named scenarios from this model and return a comparison object.

See :func:`skrisk.scenarios.run_scenarios` for supported scenario overrides (input values, distribution parameters and model settings) and comparison options.

## `set_correlations(nodes, matrix)`

Register a target correlation matrix between stochastic nodes.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `sequence of str` | Names of the distribution nodes included in the matrix. | *required* |
| `matrix` | `array - like` | Square target Spearman rank-correlation matrix. Entries describe target rank dependence between the listed distribution nodes. Dimensions, symmetry, unit diagonal, bounds, positive semidefiniteness and node membership are checked during :meth:`validate`. A node may participate in at most one correlation group. | *required* |

## `sobol_indices(output=None, *, factors=None, nsim=1024, seed=None, sampling='sobol', scramble=True, n_bootstrap=200, confidence_level=0.95, convergence_points=None, labels=None, units=None)`

Compute global first-order and total-effect Sobol indices.

Uses Saltelli/Jansen estimators with a scrambled Sobol design by default. See :func:`skrisk.sobol.sobol_indices` for parameter details.

## `to_dict()`

Serialize the model to the versioned portable model dictionary.

## `to_yaml()`

Serialize the model to canonical versioned YAML text.

## `validate()`

Validate the model and return all collected issues.

Validation checks node identifiers, distribution names and parameter constraints, dependency references, callable signatures, correlation matrices and graph acyclicity. Warnings are added for unused nodes or models without outputs. No random sampling is performed.

Returns:

| Type | Description |
| --- | --- |
| `ValidationReport` | Report containing collected `errors` and `warnings`. Use `report.raise_for_errors()` to raise the most specific `SkriskError` subclass for the errors. |

Container for the values produced by a simulation run.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `values` | `mapping of str to Any` | Computed value for every node in the model. | *required* |
| `metadata` | `mapping of str to Any` | Model metadata such as title, description or assumptions. | `None` |
| `seed` | `Any` | Seed used for the simulation. | `None` |
| `nsim` | `int` | Number of simulated observations. | `None` |
| `outputs` | `iterable of str` | Names of the model output nodes. | `None` |
| `rng_scheme_version` | `str or None` | Version identifier of the deterministic RNG stream scheme. | `None` |
| `node_metadata` | `mapping of str to Any` | Metadata describing each model node (type, description, distribution, dependencies). | `None` |
| `run_config` | `mapping of str to Any` | Configuration of the simulation run (nsim, seed, effective chunk size, memory limit and RNG scheme version). | `None` |
| `correlation_diagnostics` | `mapping of str to Any` | Diagnostics comparing target and achieved Spearman correlations for correlation groups. | `None` |
| `sampling_method` | `str` | Canonical sampling strategy used for the run (for example `"monte_carlo"`, `"latin_hypercube"`, `"sobol"` or `"halton"`). | `None` |
| `sampling_config` | `mapping of str to Any` | JSON-friendly configuration of the sampling strategy. | `None` |
| `provenance` | `mapping of str to Any` | Run provenance captured by the simulation engine: model identity and hash, environment snapshot, input data hashes, command line and timestamps. | `None` |

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `values` | `mapping of str to Any` | Read-only mapping of all node values. |
| `outputs` | `mapping of str to Any` | Read-only mapping containing only output node values. |
| `metadata` | `dict` | Copy of the model metadata. |
| `seed` | `Any` | Seed used for the run. |
| `nsim` | `int or None` | Number of simulations in the run. |
| `output_names` | `tuple of str` | Names of the model outputs. |
| `rng_scheme_version` | `str or None` | Version identifier of the deterministic RNG stream scheme. |
| `node_metadata` | `dict` | Copy of per-node metadata. |
| `run_config` | `dict` | Copy of the run configuration. |
| `correlation_diagnostics` | `dict` | Copy of correlation diagnostics; empty when no correlations are used. |
| `sampling_method` | `str or None` | Canonical sampling strategy used for the run. |
| `sampling_config` | `dict` | Copy of the sampling configuration recorded for the run. |
| `provenance` | `dict` | Copy of the run provenance captured for the manifest. |
| `replay_verification` | `ReplayVerification or None` | Verification report attached when the result was produced by a verified manifest replay. |

## `_output_names = tuple(outputs or ())`

## `_values = dict(values)`

## `backtest = compare_observed`

## `bar_chart = bar`

## `boxplot = box`

## `calibration = compare_observed`

## `ccdf_plot = plot_ccdf`

## `cdf_plot = plot_cdf`

## `compare_to_observed = compare_observed`

## `correlation_diagnostics = deepcopy(dict(correlation_diagnostics or {}))`

## `cvar = conditional_value_at_risk`

## `density_plot = density`

## `ecdf_plot = plot_cdf`

## `exceedance_plot = plot_exceedance`

## `histogram_plot = histogram`

## `local_sensitivity = sensitivity`

## `manifest = run_manifest`

## `metadata = deepcopy(dict(metadata or {}))`

## `model_hash`

Canonical model hash recorded in this result's provenance.

## `node_metadata = deepcopy(dict(node_metadata or {}))`

## `nsim = nsim`

## `output_names`

Names of the model output nodes.

## `outputs`

Read-only mapping of output node values.

## `pie_chart = pie`

## `plot_bar = bar`

## `plot_box = box`

## `plot_ccdf = plot_ccdf`

Alias for :meth:`plot_exceedance`.

## `plot_density = density`

## `plot_histogram = histogram`

## `plot_pie = pie`

## `plot_scatter = scatter`

## `plot_spec = chart_spec`

## `plot_tornado = tornado_chart`

## `plot_violin = violin`

## `positive_profit_probability = probability_of_profit`

## `ppf = percentile`

## `probability_of_exceedance = exceedance_probability`

## `probability_of_positive_profit = probability_of_profit`

## `provenance = deepcopy(dict(provenance or {}))`

## `quantile = percentile`

## `render_spec = render_chart_spec`

## `replay_verification = None`

## `result_checksum`

Overall deterministic checksum of this result's node values.

## `result_checksums`

Structured checksums for all nodes and outputs of this result.

## `rng_scheme_version = rng_scheme_version`

## `run_config = deepcopy(dict(run_config or {}))`

## `sampler`

Canonical sampling method recorded for the run.

## `sampling_config = deepcopy(dict(sampling_config or {}))`

## `sampling_method = sampling_method`

## `scatter_plot = scatter`

## `seed = seed`

## `sensitivity_analysis = sensitivity`

## `stoplight_table = stoplight`

## `stoplight_thresholds = stoplight`

## `target_probability = probability_of_target`

## `to_chart_spec = chart_spec`

## `to_manifest = run_manifest`

## `to_manifest_json = manifest_json`

## `tornado = tornado_data`

## `tornado_chart_data = tornado_data`

## `tornado_plot = tornado_chart`

## `validate_observed = compare_observed`

## `values`

Read-only mapping of all node values.

## `var = value_at_risk`

## `violinplot = violin`

## `__contains__(node)`

## `__getitem__(node)`

## `__init__(values, *, metadata=None, seed=None, nsim=None, outputs=None, rng_scheme_version=None, node_metadata=None, run_config=None, correlation_diagnostics=None, sampling_method=None, sampling_config=None, provenance=None)`

## `__iter__()`

## `__len__()`

## `__repr__()`

## `_risk_node_values(node)`

## `bar(node, **kwargs)`

Return a bar chart Figure for discrete/boolean/categorical values.

## `box(node, **kwargs)`

Return a box plot Figure for one node or a sequence of nodes.

## `cdf(node, x)`

Empirical CDF query `P(X <= x)`.

## `chart_spec(node=None, kind='histogram', **kwargs)`

Return a JSON-friendly chart specification without rendering.

## `close_chart(figure)`

Release axes/artists from a returned figure.

## `compare_observed(node, observed, **kwargs)`

Compare a simulated output node against observed sample data.

Returns a :class:`skrisk.calibration.ComparisonResult` with summary and quantile comparisons, PIT checks, KS/Anderson-Darling tests, CRPS/log score, calibration tables and explicit warnings.

## `conditional_value_at_risk(node, confidence_level=0.95, *, tail='upper')`

Empirical CVaR / expected shortfall at `confidence_level`.

## `density(node, **kwargs)`

Return a density histogram with KDE overlay Figure.

## `exceedance_probability(node, threshold, *, inclusive=False)`

Empirical probability `P(X > threshold)` (or `P(X >= threshold)`).

## `expected_shortfall(node, confidence_level=0.95, *, tail='upper')`

Alias for :meth:`conditional_value_at_risk`.

## `export_csv(output_dir, **kwargs)`

Export result artifacts as CSV files into an explicit directory.

## `export_parquet(output_dir, **kwargs)`

Export result artifacts as Parquet files into an explicit directory.

## `export_results(output_dir, **kwargs)`

Export samples, summary, metadata and optional artifacts to a directory.

## `export_risk_metrics(path, *, nodes=None, format=None, **kwargs)`

Write VaR/CVaR/stoplight-compatible risk metrics to CSV or Parquet.

## `export_samples(path, *, nodes=None, format=None)`

Write per-node samples to an explicit CSV or Parquet file.

## `export_summary(path, *, nodes=None, format=None, **kwargs)`

Write summary statistics to an explicit CSV or Parquet file.

## `get(node, default=None)`

Return the value for `node` or `default` if it is missing.

## `histogram(node, **kwargs)`

Return a histogram or aligned discrete/boolean bar chart Figure.

## `items()`

Return `(node, value)` pairs for all nodes.

## `keys()`

Return the node names in the result.

## `manifest_json(*, indent=2)`

Serialize this result's run manifest as strict JSON text.

## `percentile(node, q)`

Empirical quantile/percentile query (linear interpolation).

## `pie(node, **kwargs)`

Return a pie chart Figure for discrete/boolean/categorical values.

## `plot(node=None, kind='histogram', *, output=None, input_node=None, output_node=None, data=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Render any supported chart kind and return a Matplotlib Figure.

Chart kinds: `histogram`, `density`, `cdf`, `exceedance`/ `ccdf`, `box`, `violin`, `pie`, `bar`, `scatter` and `tornado`. No files are written unless `save_path` is supplied.

## `plot_cdf(node, **kwargs)`

Return an empirical CDF chart Figure for `node`.

## `plot_exceedance(node, threshold=None, *, inclusive=False, **kwargs)`

Return an exceedance/CCDF chart Figure for `node`.

## `probability_of_profit(node, threshold=0.0, *, inclusive=False)`

Probability of positive profit, `P(X > 0)` by default.

## `probability_of_target(node, target, *, inclusive=True)`

Probability of meeting `target` (`P(X >= target)` by default).

## `render_chart_spec(spec, *, save_path=None, close=False)`

Render a chart specification created by :meth:`chart_spec`.

## `risk_metrics(nodes=None, *, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None)`

Compute structured VaR/CVaR metrics for one or more nodes.

## `run_manifest(*, base_directory=None)`

Return a JSON-friendly reproducibility manifest for this run.

The manifest records the seed, simulation size, RNG scheme/sampling, chunking and worker settings, model hash and schema version, input hashes, environment snapshot, command line and timestamps, plus deterministic per-node/overall result checksums. It contains no environment variables or secret-bearing command arguments.

## `scatter(input_node, output_node, **kwargs)`

Return a scatter plot Figure between input and output node samples.

## `sensitivity(output, factors=None, *, include_intermediate=False, low_quantile=0.1, high_quantile=0.9, conditional_bins=5, labels=None, units=None)`

Compute local sensitivity metrics for one output node.

Returns a structured :class:`skrisk.sensitivity.SensitivityResult` with Spearman/Pearson correlations, standardized regression coefficients, variance contributions and conditional expectation/contribution measures. Intermediate formula nodes are excluded unless `include_intermediate=True` or explicitly listed in `factors`.

## `stoplight(nodes, thresholds, *, tail='upper', labels=None, units=None)`

Build stoplight threshold probability bands for one or more nodes.

## `summary(nodes=None, *, percentiles=None, confidence_level=0.95, method='batch_means', n_batches=None, n_bootstrap=500, seed=None, convergence_tolerance=0.1)`

Compute summary statistics, uncertainty and convergence diagnostics.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `str or sequence of str` | Node names to summarize. Defaults to model outputs when present, otherwise all nodes in the result. | `None` |
| `percentiles` | `sequence of float or float` | Configurable quantiles as fractions in `[0, 1]` or percentages in `[0, 100]`. Defaults to 5, 25, 50, 75 and 95 percentiles. | `None` |
| `confidence_level` | `float` | Confidence level for mean and quantile intervals. | `0.95` |
| `method` | `('batch_means', 'bootstrap')` | Monte Carlo uncertainty method. Bootstrap resampling is deterministic for a fixed `seed`. | `"batch_means"` |
| `n_batches` | `int` | Number of contiguous batches for batch-means diagnostics. | `None` |
| `n_bootstrap` | `int` | Number of bootstrap resamples when `method="bootstrap"`. | `500` |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed for deterministic bootstrap resampling. | `None` |
| `convergence_tolerance` | `float` | Maximum allowed ratio of mean confidence-interval half-width to node standard deviation (or `\|mean\|` when std is zero) for convergence. | `0.10` |

Returns:

| Type | Description |
| --- | --- |
| `SummaryResult` | Structured summary result with `.to_dataframe()`, `.to_dict()`, `.to_json()` and per-node diagnostics. |

## `to_dataframe(nodes=None)`

Return per-node samples as a typed DataFrame.

## `tornado_chart(output=None, data=None, *, sensitivity=None, factors=None, low_quantile=0.1, high_quantile=0.9, **kwargs)`

Return a tornado chart Figure from sensitivity/tornado data.

When `data` is omitted, `result.tornado_data(...)` is used if available; otherwise factor low/high quantile swings are derived directly from the result node samples. No files are written unless `save_path` is supplied.

## `tornado_data(output, factors=None, *, low_quantile=0.1, high_quantile=0.9, quantiles=None, include_intermediate=False, labels=None, units=None)`

Return tornado-chart-ready low/high quantile swing data.

## `value_at_risk(node, confidence_level=0.95, *, tail='upper')`

Empirical Value at Risk at `confidence_level`.

`tail="upper"` (default) returns the upper-tail confidence quantile; `tail="lower"` returns the lower-tail `1 - confidence_level` quantile. Values are not sign-flipped.

## `violin(node, **kwargs)`

Return a violin plot Figure for one node or a sequence of nodes.

## `write_manifest(path, *, indent=2)`

Write the run manifest as JSON to `path` and return the path.

Vectorized, chunked simulation runner with progress and cancellation.

The runner evaluates the model in observational chunks so temporary working memory is bounded by the effective chunk size while the returned `SimulationResult` stores one value per node and observation. Supported node values are:

- scalar values for inputs and operations that only depend on scalar values;
- one-dimensional NumPy arrays for distribution nodes and array-valued operations/outputs, preserving float, integer, boolean and object dtypes.

Vectorized operations receive chunk arrays and must return either a scalar (broadcast over the chunk when an input is array-valued) or a one-dimensional array matching the chunk length. Row-wise operations (`rowwise=True`) are invoked once per observation with scalar/per-observation dependency values; returning only scalars produces a numeric/boolean array, while returning any lists, arrays, dicts or other objects stores a one-dimensional object array of ragged/intermediate values. Downstream vectorized or row-wise nodes can consume those object values. Multi-dimensional rectangular per-observation arrays are not treated as separate dimensions; each observation remains one top-level array element. Row-wise callables may declare an `rng` parameter to receive a deterministic per-observation generator.

## `ProgressCallback = Callable[['ProgressEvent'], bool | None]`

## `RNG_SCHEME_VERSION = '1'`

## `_WORKER_ENV_LOCK = threading.RLock()`

## `_WORKER_EVALUATOR = None`

## `_WORKER_START_ENV = 'SKRISK_MP_START_METHOD'`

## `_WORKER_THREAD_ENV = {'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'NUMEXPR_NUM_THREADS': '1', 'VECLIB_MAXIMUM_THREADS': '1'}`

## `__all__ = ['ProgressEvent', 'SimulationRunner']`

## `CorrelationGroupSampler`

Sample a correlated group with blockwise deterministic joint streams.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed used to derive the group's joint stream. | *required* |
| `node_names` | `sequence of str` | Ordered node names corresponding to rows/columns of `target_matrix`. | *required* |
| `target_matrix` | `array - like` | Target Spearman rank-correlation matrix. | *required* |
| `distributions` | `mapping` | Mapping `node_name -> (distribution, parameters)` with normalized distribution specs (legacy generator name or `Distribution` object). | *required* |
| `streams` | `mapping` | Mapping `node_name -> DistributionStream` for independent marginal draws used by Iman-Conover rank adjustment. | *required* |
| `block_size` | `int` | Internal fixed block size for chunk- and prefix-invariant sampling. | `STREAM_BLOCK_SIZE` |

### `block_size = int(block_size)`

### `factor = _correlation_factor(self.latent_correlation)`

### `latent_correlation = latent_correlation_from_spearman(self.target_matrix)`

### `method = 'gaussian_copula'`

### `node_names = names`

### `seed = seed`

### `target_matrix = validate_correlation_matrix(target_matrix)`

### `variables = {}`

### `__init__(seed, node_names, target_matrix, distributions, streams, *, block_size=STREAM_BLOCK_SIZE)`

### `sample(name, start, stop)`

Return samples for one correlated node in `[start, stop)`.

### `sample_chunk(start, stop)`

Return chunk samples for every correlated node in `[start, stop)`.

## `DistributionStream`

Sequential reader of fixed deterministic stream blocks for one node.

The stream caches only the current block, so requesting arbitrary `[start, stop)` slices produces values identical to reading the whole stream while keeping working memory bounded by the block and slice size.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |
| `distribution` | `str` | Name of a `numpy.random.Generator` distribution method. | *required* |
| `parameters` | `mapping of str to Any` | Distribution parameters (without `size`). | *required* |
| `block_size` | `int` | Number of observations per deterministic stream block. | `STREAM_BLOCK_SIZE` |

### `block_size = int(block_size)`

### `distribution = distribution`

### `node_name = node_name`

### `parameters = dict(parameters)`

### `seed = seed`

### `__init__(seed, node_name, distribution, parameters, *, block_size=STREAM_BLOCK_SIZE)`

### `sample(start, stop)`

Sample observations for absolute indices `[start, stop)`.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `start` | `int` | Inclusive start index (non-negative). | *required* |
| `stop` | `int` | Exclusive stop index (\>= `start`). | *required* |

Returns:

| Type | Description |
| --- | --- |
| `ndarray` | One-dimensional array of length `stop - start`. |

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Model`

A probabilistic model represented as a directed acyclic graph.

Nodes can be constants/inputs, random distributions, formula/operation nodes or output nodes. Calling :meth:`run` validates the graph and evaluates every node exactly once in topological order using a fresh random generator.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `int or other seed accepted by numpy.random.default_rng` | Seed used for random sampling. | `42` |
| `nsim` | `int` | Default number of simulated observations. | `1000` |
| `metadata` | `mapping of str to Any` | Metadata stored with the model and copied into each result. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Default sampling strategy for :meth:`run`: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. | `"monte_carlo"` |
| `workers` | `int` | Default number of worker processes for independent simulation chunks. `1` runs single-process; larger values enable process-based parallelism and can be overridden per :meth:`run` call. | `1` |
| `declared_scenarios` | `mapping` | Named scenario declarations carried with the model (for example when loaded from a portable YAML file). | `None` |
| `report_settings` | `mapping` | Report configuration carried with the model and serialized separately from simulation semantics. | `None` |

Examples:

```
>>> model = Model(seed=1, nsim=100)
>>> model.add_input("bid", 10)
>>> model.add_distribution(
...     "cost", "triangular", {"left": 8, "mode": 9, "right": 12}
... )
>>> model.add_output("profit", lambda bid, cost: bid - cost, ("bid", "cost"))
>>> result = model.run()
>>> result.seed
1
```

### `compare_scenarios = run_scenarios`

### `declared_scenarios = copy.deepcopy(dict(declared_scenarios or {}))`

### `format_version`

Portable model format version represented by this model.

### `global_sensitivity = sobol_indices`

### `metadata = copy.deepcopy(dict(metadata or {}))`

### `model_hash`

Canonical SHA-256 hash of this model's portable representation.

### `node_names`

Names of all nodes in declaration order.

### `nsim = nsim`

### `output_names`

Names of the model output nodes.

### `report_settings = copy.deepcopy(dict(report_settings or {}))`

### `sampler = normalize_sampler(sampling)`

### `sampling = self.sampler.method`

### `scenario_sweep = run_scenario_sweep`

### `scenarios = run_scenarios`

### `schema_version`

Alias for :attr:`format_version`.

### `seed = seed`

### `sobol = sobol_indices`

### `sobol_sensitivity = sobol_indices`

### `source_path`

Path this model was loaded from or saved to, when known.

### `sweep = run_scenario_sweep`

### `workers = workers`

### `__contains__(name)`

### `__init__(seed=42, nsim=1000, metadata=None, *, sampling='monte_carlo', workers=1, declared_scenarios=None, report_settings=None)`

### `add_distribution(name, distribution, parameters=None, description='')`

Add a stochastic node sampled from a distribution.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `distribution` | `str or Distribution` | A registered coordinator specification from :mod:`skrisk.distributions` (for example `Normal(mu=0, sigma=1, lower=-1)`) or a legacy NumPy `Generator` distribution name (for example `"triangular"` or `"binomial"`). | *required* |
| `parameters` | `mapping of str to Any` | Keyword parameters passed to a string-named distribution. Must be omitted/empty when passing a `Distribution` object. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_expression(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Alias for :meth:`add_formula`.

### `add_formula(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Add a safe expression formula node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `expression` | `str or Expression` | Safe expression source referencing node names directly (for example `"price * quantity - cost"`). See :mod:`skrisk.expressions` for the supported syntax and functions. | *required* |
| `incoming_nodes` | `mapping or sequence` | Optional mapping from expression variable names to node names (or a positional sequence matching the expression's variables). For convenience a third positional string is interpreted as `description`. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Evaluate the expression once per observation. Expressions are vectorized over arrays by default. | `False` |
| `output` | `bool` | Create an output node instead of an intermediate operation node. | `False` |

### `add_input(name, value, description='')`

Add a constant/input node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `value` | `Any` | Constant value or parameter returned during evaluation. | *required* |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_operation(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a formula/operation node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable evaluated with predecessor values, a registered operation name from :mod:`skrisk.operations`, or a compiled :class:`skrisk.expressions.Expression`. Vectorized callables receive arrays for the current chunk and must return a scalar or a 1-D array matching the chunk. Row-wise callables (`rowwise=True`) are invoked once per observation with scalar or per-observation predecessor values and may return arbitrary objects/ragged values. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. For a safe expression string, a mapping maps expression variable names to node names; omitted variables default to nodes of the same name. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation. A row-wise callable may declare a keyword-capable `rng` parameter to receive a deterministic per-observation `numpy.random.Generator`. | `False` |

### `add_output(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable, registered operation name or compiled expression evaluated with predecessor values to produce the output. Supports vectorized and `rowwise=True` semantics like :meth:`add_operation`. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation; supports an injected deterministic `rng` parameter as in :meth:`add_operation`. | `False` |

### `add_output_formula(name, expression, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node from a safe expression.

### `canonical_dict()`

Return the canonical order-independent mapping for this model.

### `canonical_hash(*, algorithm='sha256')`

Return this model's canonical hexadecimal hash.

### `canonical_json()`

Return compact canonical JSON text for this model.

### `clone()`

Return an independent deep copy of this model.

The clone preserves node specifications, correlations, metadata, simulation defaults and sampling configuration. Later edits to the clone do not affect the original model.

### `export_rng_info(seed=None, *, sampling=None)`

Export the RNG scheme, seed, sampler and derived node seeds.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed to describe; defaults to the model seed. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Sampling strategy to describe; defaults to the model's configured sampler. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | Mapping with `rng_scheme_version`, `seed`, `seed_fingerprint`, `nsim`, `sampling_method`, `sampling` and per-distribution-node `seed_words`/`seed_hex` entries. |

### `from_dict(data)`

Build and validate a model from a portable model dictionary.

### `from_yaml(text)`

Build and validate a model from safe YAML text.

### `from_yaml_file(path)`

Build and validate a model from a YAML file path.

### `replay(source, *, verify=True, strict_environment=False)`

Replay a previous run, exported RNG description or run manifest.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(SimulationResult, mapping or path)` | A previous result (uses its `seed` and `nsim`), an exported RNG info mapping from :meth:`export_rng_info`, or a versioned run manifest (mapping, JSON path, stream or JSON text). Manifests are verified against the model identity and recorded result checksums. | *required* |
| `verify` | `bool` | Verify model identity, result checksums and manifest metadata for versioned manifests. When false the run is re-executed without checksum enforcement. | `True` |
| `strict_environment` | `bool` | Treat Python/platform/package/lockfile differences as replay mismatches for versioned manifests. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Reproduced result using the same model seed, sampling settings and simulation size. Verified manifest replays carry a `replay_verification` report. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source is missing a seed or uses an unsupported RNG scheme. |
| `ReplayMismatchError` | If manifest verification detects a model, result or strict environment mismatch. |
| `TypeError` | If the source type is not supported. |

### `replay_from_manifest(manifest, *, verify=True, strict_environment=False)`

Replay a versioned run manifest against this model.

### `run(*, nsim=None, seed=None, chunk_size=None, progress=None, memory_limit_bytes=None, sampling=None, distribution_samples=None, workers=None, manifest_path=None, input_data=None)`

Validate and simulate the model in topological order.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nsim` | `int` | Override the model's default number of simulations. | `None` |
| `seed` | `(int, str, bytes or SeedSequence)` | Override the model's default seed. | `None` |
| `chunk_size` | `int` | Number of observations evaluated per chunk. Results are identical for any chunk size; larger chunks trade memory for less overhead. | `None` |
| `progress` | `callable` | Callback receiving a :class:`skrisk.engine.ProgressEvent` after each chunk. Return `False` to cancel (raises :class:`skrisk.exceptions.SimulationCancelled`). | `None` |
| `memory_limit_bytes` | `int` | Optional memory hint used to cap the effective chunk size based on the number of model nodes. Result arrays still scale with `nsim`; the cap bounds per-chunk working temporaries. | `None` |
| `sampling` | `(str, Sampler, mapping or None)` | Sampling strategy override for this run: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. Defaults to the model's configured sampler. | `None` |
| `distribution_samples` | `mapping of str to array-like` | Explicit samples for every distribution node. Mainly used by global sensitivity / counterfactual evaluations. | `None` |
| `workers` | `int` | Number of worker processes for independent chunks. `1` (default model setting) runs single-process; larger values use process-based parallelism with identical deterministic results and streams. When `chunk_size` is omitted and `workers > 1`, chunks are auto-sized to spread work across workers. | `None` |
| `manifest_path` | `path` | If supplied, write the run's JSON reproducibility manifest to this explicit path after execution. | `None` |
| `input_data` | `(LoadedData, sequence or mapping)` | External input-data provenance recorded in the run manifest under `input_data.files` (and optional explicit `hashes` for mappings). Use :func:`skrisk.data.load_data` results to include validated CSV/XLSX file/column hashes. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Container with values for every node, output values, metadata, seed, simulation size, node metadata, run configuration and captured run provenance. |

Raises:

| Type | Description |
| --- | --- |
| `ModelValidationError` | If the model is invalid. Specific subclasses such as `CycleError`, `UnknownDistributionError` or `InvalidParameterError` are raised when all errors belong to a single category; the collected report is attached as `report`. |
| `SimulationCancelled` | If a progress callback returns `False`. |

### `run_declared_scenarios(**kwargs)`

Run the scenarios declared on this model (for example from YAML).

### `run_scenario(scenario, **kwargs)`

Run one scenario on a model clone and return its SimulationResult.

### `run_scenario_sweep(parameter, values, **kwargs)`

Run a one-parameter scenario sweep and return a comparison object.

### `run_scenarios(scenarios, **kwargs)`

Run named scenarios from this model and return a comparison object.

See :func:`skrisk.scenarios.run_scenarios` for supported scenario overrides (input values, distribution parameters and model settings) and comparison options.

### `set_correlations(nodes, matrix)`

Register a target correlation matrix between stochastic nodes.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `sequence of str` | Names of the distribution nodes included in the matrix. | *required* |
| `matrix` | `array - like` | Square target Spearman rank-correlation matrix. Entries describe target rank dependence between the listed distribution nodes. Dimensions, symmetry, unit diagonal, bounds, positive semidefiniteness and node membership are checked during :meth:`validate`. A node may participate in at most one correlation group. | *required* |

### `sobol_indices(output=None, *, factors=None, nsim=1024, seed=None, sampling='sobol', scramble=True, n_bootstrap=200, confidence_level=0.95, convergence_points=None, labels=None, units=None)`

Compute global first-order and total-effect Sobol indices.

Uses Saltelli/Jansen estimators with a scrambled Sobol design by default. See :func:`skrisk.sobol.sobol_indices` for parameter details.

### `to_dict()`

Serialize the model to the versioned portable model dictionary.

### `to_yaml()`

Serialize the model to canonical versioned YAML text.

### `validate()`

Validate the model and return all collected issues.

Validation checks node identifiers, distribution names and parameter constraints, dependency references, callable signatures, correlation matrices and graph acyclicity. Warnings are added for unused nodes or models without outputs. No random sampling is performed.

Returns:

| Type | Description |
| --- | --- |
| `ValidationReport` | Report containing collected `errors` and `warnings`. Use `report.raise_for_errors()` to raise the most specific `SkriskError` subclass for the errors. |

## `ProgressEvent`

Progress update emitted after each processed simulation chunk.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `completed` | `int` | Number of observations completed so far. |
| `total` | `int` | Total number of observations in the run. |
| `chunk_index` | `int` | Zero-based index of the chunk just completed. |
| `chunk_count` | `int` | Total number of chunks in the run. |

### `chunk_count`

### `chunk_index`

### `completed`

### `finished`

Whether all observations have been completed.

### `fraction`

Fraction of observations completed in `[0, 1]`.

### `total`

### `__init__(completed, total, chunk_index, chunk_count)`

## `RowRNGStream`

Deterministic per-observation RNG generator for a row-wise node.

Each observation index receives an independent generator derived from the node stream and the absolute observation index, so row-wise stochastic callables remain reproducible across runs, chunk sizes and simulation lengths without sharing mutable RNG state.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |

### `node_name = node_name`

### `__init__(seed, node_name)`

### `rng(observation_index)`

Return the deterministic generator for `observation_index`.

## `Sampler`

Configuration for a simulation sampling strategy.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `method` | `str` | Canonical method or alias: `monte_carlo` (`mc`), `latin_hypercube` (`lhs`), `sobol` (scrambled QMC) or `halton` (scrambled QMC). | `"monte_carlo"` |
| `scramble` | `bool` | Whether randomized QMC methods use Owen scrambling. Ignored for Monte Carlo and Latin Hypercube sampling. | `True` |

### `is_monte_carlo`

Whether this is plain Monte Carlo sampling.

### `is_qmc`

Whether this is a randomized quasi-Monte Carlo method.

### `method = 'monte_carlo'`

### `randomized`

Whether the method uses randomized sampling.

### `sample = sample_unit_hypercube`

### `scramble = True`

### `__init__(method='monte_carlo', scramble=True)`

### `__post_init__()`

### `sample_uniforms(node_names, nsim, seed, *, identifier='')`

Generate uniform draws keyed by stochastic node name.

Monte Carlo and LHS streams are derived independently per node so edits or declaration reordering of unrelated nodes do not change a node's draws. Joint QMC sequences use node names sorted lexicographically as their deterministic coordinate order.

### `sample_unit_hypercube(dimensions, nsim, seed, *, identifier='')`

Return an `(nsim, dimensions)` matrix of uniform variates.

The generation is deterministic for a fixed seed, method, identifier and size, and independent of simulation chunk sizes. Sobol sequences are generated at the next power-of-two length and sliced to `nsim`, avoiding unbalanced-sequence warnings while preserving reproducibility.

### `to_dict()`

Return a JSON-friendly sampling configuration mapping.

## `SimulationCancelled`

Bases: `SkriskError`

Raised when a simulation is cancelled by a progress callback.

## `SimulationResult`

Container for the values produced by a simulation run.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `values` | `mapping of str to Any` | Computed value for every node in the model. | *required* |
| `metadata` | `mapping of str to Any` | Model metadata such as title, description or assumptions. | `None` |
| `seed` | `Any` | Seed used for the simulation. | `None` |
| `nsim` | `int` | Number of simulated observations. | `None` |
| `outputs` | `iterable of str` | Names of the model output nodes. | `None` |
| `rng_scheme_version` | `str or None` | Version identifier of the deterministic RNG stream scheme. | `None` |
| `node_metadata` | `mapping of str to Any` | Metadata describing each model node (type, description, distribution, dependencies). | `None` |
| `run_config` | `mapping of str to Any` | Configuration of the simulation run (nsim, seed, effective chunk size, memory limit and RNG scheme version). | `None` |
| `correlation_diagnostics` | `mapping of str to Any` | Diagnostics comparing target and achieved Spearman correlations for correlation groups. | `None` |
| `sampling_method` | `str` | Canonical sampling strategy used for the run (for example `"monte_carlo"`, `"latin_hypercube"`, `"sobol"` or `"halton"`). | `None` |
| `sampling_config` | `mapping of str to Any` | JSON-friendly configuration of the sampling strategy. | `None` |
| `provenance` | `mapping of str to Any` | Run provenance captured by the simulation engine: model identity and hash, environment snapshot, input data hashes, command line and timestamps. | `None` |

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `values` | `mapping of str to Any` | Read-only mapping of all node values. |
| `outputs` | `mapping of str to Any` | Read-only mapping containing only output node values. |
| `metadata` | `dict` | Copy of the model metadata. |
| `seed` | `Any` | Seed used for the run. |
| `nsim` | `int or None` | Number of simulations in the run. |
| `output_names` | `tuple of str` | Names of the model outputs. |
| `rng_scheme_version` | `str or None` | Version identifier of the deterministic RNG stream scheme. |
| `node_metadata` | `dict` | Copy of per-node metadata. |
| `run_config` | `dict` | Copy of the run configuration. |
| `correlation_diagnostics` | `dict` | Copy of correlation diagnostics; empty when no correlations are used. |
| `sampling_method` | `str or None` | Canonical sampling strategy used for the run. |
| `sampling_config` | `dict` | Copy of the sampling configuration recorded for the run. |
| `provenance` | `dict` | Copy of the run provenance captured for the manifest. |
| `replay_verification` | `ReplayVerification or None` | Verification report attached when the result was produced by a verified manifest replay. |

### `backtest = compare_observed`

### `bar_chart = bar`

### `boxplot = box`

### `calibration = compare_observed`

### `ccdf_plot = plot_ccdf`

### `cdf_plot = plot_cdf`

### `compare_to_observed = compare_observed`

### `correlation_diagnostics = deepcopy(dict(correlation_diagnostics or {}))`

### `cvar = conditional_value_at_risk`

### `density_plot = density`

### `ecdf_plot = plot_cdf`

### `exceedance_plot = plot_exceedance`

### `histogram_plot = histogram`

### `local_sensitivity = sensitivity`

### `manifest = run_manifest`

### `metadata = deepcopy(dict(metadata or {}))`

### `model_hash`

Canonical model hash recorded in this result's provenance.

### `node_metadata = deepcopy(dict(node_metadata or {}))`

### `nsim = nsim`

### `output_names`

Names of the model output nodes.

### `outputs`

Read-only mapping of output node values.

### `pie_chart = pie`

### `plot_bar = bar`

### `plot_box = box`

### `plot_ccdf = plot_ccdf`

Alias for :meth:`plot_exceedance`.

### `plot_density = density`

### `plot_histogram = histogram`

### `plot_pie = pie`

### `plot_scatter = scatter`

### `plot_spec = chart_spec`

### `plot_tornado = tornado_chart`

### `plot_violin = violin`

### `positive_profit_probability = probability_of_profit`

### `ppf = percentile`

### `probability_of_exceedance = exceedance_probability`

### `probability_of_positive_profit = probability_of_profit`

### `provenance = deepcopy(dict(provenance or {}))`

### `quantile = percentile`

### `render_spec = render_chart_spec`

### `replay_verification = None`

### `result_checksum`

Overall deterministic checksum of this result's node values.

### `result_checksums`

Structured checksums for all nodes and outputs of this result.

### `rng_scheme_version = rng_scheme_version`

### `run_config = deepcopy(dict(run_config or {}))`

### `sampler`

Canonical sampling method recorded for the run.

### `sampling_config = deepcopy(dict(sampling_config or {}))`

### `sampling_method = sampling_method`

### `scatter_plot = scatter`

### `seed = seed`

### `sensitivity_analysis = sensitivity`

### `stoplight_table = stoplight`

### `stoplight_thresholds = stoplight`

### `target_probability = probability_of_target`

### `to_chart_spec = chart_spec`

### `to_manifest = run_manifest`

### `to_manifest_json = manifest_json`

### `tornado = tornado_data`

### `tornado_chart_data = tornado_data`

### `tornado_plot = tornado_chart`

### `validate_observed = compare_observed`

### `values`

Read-only mapping of all node values.

### `var = value_at_risk`

### `violinplot = violin`

### `__contains__(node)`

### `__getitem__(node)`

### `__init__(values, *, metadata=None, seed=None, nsim=None, outputs=None, rng_scheme_version=None, node_metadata=None, run_config=None, correlation_diagnostics=None, sampling_method=None, sampling_config=None, provenance=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `bar(node, **kwargs)`

Return a bar chart Figure for discrete/boolean/categorical values.

### `box(node, **kwargs)`

Return a box plot Figure for one node or a sequence of nodes.

### `cdf(node, x)`

Empirical CDF query `P(X <= x)`.

### `chart_spec(node=None, kind='histogram', **kwargs)`

Return a JSON-friendly chart specification without rendering.

### `close_chart(figure)`

Release axes/artists from a returned figure.

### `compare_observed(node, observed, **kwargs)`

Compare a simulated output node against observed sample data.

Returns a :class:`skrisk.calibration.ComparisonResult` with summary and quantile comparisons, PIT checks, KS/Anderson-Darling tests, CRPS/log score, calibration tables and explicit warnings.

### `conditional_value_at_risk(node, confidence_level=0.95, *, tail='upper')`

Empirical CVaR / expected shortfall at `confidence_level`.

### `density(node, **kwargs)`

Return a density histogram with KDE overlay Figure.

### `exceedance_probability(node, threshold, *, inclusive=False)`

Empirical probability `P(X > threshold)` (or `P(X >= threshold)`).

### `expected_shortfall(node, confidence_level=0.95, *, tail='upper')`

Alias for :meth:`conditional_value_at_risk`.

### `export_csv(output_dir, **kwargs)`

Export result artifacts as CSV files into an explicit directory.

### `export_parquet(output_dir, **kwargs)`

Export result artifacts as Parquet files into an explicit directory.

### `export_results(output_dir, **kwargs)`

Export samples, summary, metadata and optional artifacts to a directory.

### `export_risk_metrics(path, *, nodes=None, format=None, **kwargs)`

Write VaR/CVaR/stoplight-compatible risk metrics to CSV or Parquet.

### `export_samples(path, *, nodes=None, format=None)`

Write per-node samples to an explicit CSV or Parquet file.

### `export_summary(path, *, nodes=None, format=None, **kwargs)`

Write summary statistics to an explicit CSV or Parquet file.

### `get(node, default=None)`

Return the value for `node` or `default` if it is missing.

### `histogram(node, **kwargs)`

Return a histogram or aligned discrete/boolean bar chart Figure.

### `items()`

Return `(node, value)` pairs for all nodes.

### `keys()`

Return the node names in the result.

### `manifest_json(*, indent=2)`

Serialize this result's run manifest as strict JSON text.

### `percentile(node, q)`

Empirical quantile/percentile query (linear interpolation).

### `pie(node, **kwargs)`

Return a pie chart Figure for discrete/boolean/categorical values.

### `plot(node=None, kind='histogram', *, output=None, input_node=None, output_node=None, data=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Render any supported chart kind and return a Matplotlib Figure.

Chart kinds: `histogram`, `density`, `cdf`, `exceedance`/ `ccdf`, `box`, `violin`, `pie`, `bar`, `scatter` and `tornado`. No files are written unless `save_path` is supplied.

### `plot_cdf(node, **kwargs)`

Return an empirical CDF chart Figure for `node`.

### `plot_exceedance(node, threshold=None, *, inclusive=False, **kwargs)`

Return an exceedance/CCDF chart Figure for `node`.

### `probability_of_profit(node, threshold=0.0, *, inclusive=False)`

Probability of positive profit, `P(X > 0)` by default.

### `probability_of_target(node, target, *, inclusive=True)`

Probability of meeting `target` (`P(X >= target)` by default).

### `render_chart_spec(spec, *, save_path=None, close=False)`

Render a chart specification created by :meth:`chart_spec`.

### `risk_metrics(nodes=None, *, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None)`

Compute structured VaR/CVaR metrics for one or more nodes.

### `run_manifest(*, base_directory=None)`

Return a JSON-friendly reproducibility manifest for this run.

The manifest records the seed, simulation size, RNG scheme/sampling, chunking and worker settings, model hash and schema version, input hashes, environment snapshot, command line and timestamps, plus deterministic per-node/overall result checksums. It contains no environment variables or secret-bearing command arguments.

### `scatter(input_node, output_node, **kwargs)`

Return a scatter plot Figure between input and output node samples.

### `sensitivity(output, factors=None, *, include_intermediate=False, low_quantile=0.1, high_quantile=0.9, conditional_bins=5, labels=None, units=None)`

Compute local sensitivity metrics for one output node.

Returns a structured :class:`skrisk.sensitivity.SensitivityResult` with Spearman/Pearson correlations, standardized regression coefficients, variance contributions and conditional expectation/contribution measures. Intermediate formula nodes are excluded unless `include_intermediate=True` or explicitly listed in `factors`.

### `stoplight(nodes, thresholds, *, tail='upper', labels=None, units=None)`

Build stoplight threshold probability bands for one or more nodes.

### `summary(nodes=None, *, percentiles=None, confidence_level=0.95, method='batch_means', n_batches=None, n_bootstrap=500, seed=None, convergence_tolerance=0.1)`

Compute summary statistics, uncertainty and convergence diagnostics.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `str or sequence of str` | Node names to summarize. Defaults to model outputs when present, otherwise all nodes in the result. | `None` |
| `percentiles` | `sequence of float or float` | Configurable quantiles as fractions in `[0, 1]` or percentages in `[0, 100]`. Defaults to 5, 25, 50, 75 and 95 percentiles. | `None` |
| `confidence_level` | `float` | Confidence level for mean and quantile intervals. | `0.95` |
| `method` | `('batch_means', 'bootstrap')` | Monte Carlo uncertainty method. Bootstrap resampling is deterministic for a fixed `seed`. | `"batch_means"` |
| `n_batches` | `int` | Number of contiguous batches for batch-means diagnostics. | `None` |
| `n_bootstrap` | `int` | Number of bootstrap resamples when `method="bootstrap"`. | `500` |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed for deterministic bootstrap resampling. | `None` |
| `convergence_tolerance` | `float` | Maximum allowed ratio of mean confidence-interval half-width to node standard deviation (or `\|mean\|` when std is zero) for convergence. | `0.10` |

Returns:

| Type | Description |
| --- | --- |
| `SummaryResult` | Structured summary result with `.to_dataframe()`, `.to_dict()`, `.to_json()` and per-node diagnostics. |

### `to_dataframe(nodes=None)`

Return per-node samples as a typed DataFrame.

### `tornado_chart(output=None, data=None, *, sensitivity=None, factors=None, low_quantile=0.1, high_quantile=0.9, **kwargs)`

Return a tornado chart Figure from sensitivity/tornado data.

When `data` is omitted, `result.tornado_data(...)` is used if available; otherwise factor low/high quantile swings are derived directly from the result node samples. No files are written unless `save_path` is supplied.

### `tornado_data(output, factors=None, *, low_quantile=0.1, high_quantile=0.9, quantiles=None, include_intermediate=False, labels=None, units=None)`

Return tornado-chart-ready low/high quantile swing data.

### `value_at_risk(node, confidence_level=0.95, *, tail='upper')`

Empirical Value at Risk at `confidence_level`.

`tail="upper"` (default) returns the upper-tail confidence quantile; `tail="lower"` returns the lower-tail `1 - confidence_level` quantile. Values are not sign-flipped.

### `violin(node, **kwargs)`

Return a violin plot Figure for one node or a sequence of nodes.

### `write_manifest(path, *, indent=2)`

Write the run manifest as JSON to `path` and return the path.

## `SimulationRunner`

Run a validated model in observational chunks.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model to simulate. | *required* |
| `nsim` | `int` | Override the model's default number of observations. | `None` |
| `seed` | `(int, str, bytes or SeedSequence)` | Override the model's default seed. | `None` |
| `chunk_size` | `int` | Number of observations processed per chunk. Larger values increase temporary memory but reduce chunk overhead. | `None` |
| `progress` | `callable` | Called with a :class:`ProgressEvent` after each chunk. Return `False` to cancel the simulation (raising :class:`SimulationCancelled`). | `None` |
| `memory_limit_bytes` | `int` | Optional cap used to derive a smaller effective chunk size from the number of model nodes. The final result arrays still require memory proportional to `nsim` times the number of nodes; the cap bounds the per-chunk working set. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Sampling strategy override (`"monte_carlo"`, `"latin_hypercube"`, `"sobol"` or `"halton"`). Defaults to the model's configured sampling method. | `None` |
| `distribution_samples` | `mapping of str to array-like` | Explicit samples for every distribution node. Used internally for counterfactual/model evaluations such as global Sobol sensitivity analysis; when supplied, random distribution sampling is bypassed. | `None` |
| `workers` | `int` | Number of worker processes for independent chunks. `1` runs single-process; `>1` uses process-based parallelism while preserving deterministic per-node streams. When `chunk_size` is omitted and `workers > 1`, chunks are auto-sized to distribute work across workers. | `1` |

### `chunk_size = chunk_size`

### `distribution_samples = distribution_samples`

### `memory_limit_bytes = memory_limit_bytes`

### `model = model`

### `nsim = nsim`

### `progress = progress`

### `sampling = sampling`

### `seed = seed`

### `workers = workers`

### `__init__(model, *, nsim=None, seed=None, chunk_size=None, progress=None, memory_limit_bytes=None, sampling=None, distribution_samples=None, workers=1)`

### `run()`

Validate and execute the simulation in chunks.

## `_ChunkEvaluator`

Deterministic chunk evaluator usable in-process or in worker processes.

### `array_valued = frozenset(array_valued)`

### `effective_seed = effective_seed`

### `explicit_samples = None if explicit_samples is None else dict(explicit_samples)`

### `model = model`

### `normalized_distributions = dict(normalized_distributions)`

### `order = tuple(order)`

### `presampled_distributions = None if presampled_distributions is None else dict(presampled_distributions)`

### `scalar_values = dict(scalar_values)`

### `__getstate__()`

### `__init__(*, model, order, array_valued, scalar_values, normalized_distributions, effective_seed, explicit_samples=None, presampled_distributions=None)`

### `__setstate__(state)`

### `evaluate(start, stop)`

## `_call_operation(spec, values, *, rowwise=False, rng=None)`

## `_dependency_names(spec)`

## `_init_worker(evaluator)`

## `_is_scalar_value(value)`

## `_select_worker_context()`

## `_utc_now()`

Return the current UTC timestamp in ISO-8601 `Z` form.

## `_validate_workers(value)`

## `_worker_evaluate_chunk(start, stop)`

## `_worker_thread_environment()`

Temporarily cap BLAS/OpenMP thread env vars for worker startup.

## `available_distributions()`

Return the sorted names of registered distributions.

## `build_correlation_diagnostics(nodes, target_matrix, values, *, method=None)`

Compare target and achieved Spearman correlations for a group.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `sequence of str` | Ordered node names matching `target_matrix`. | *required* |
| `target_matrix` | `array - like` | Target Spearman rank-correlation matrix. | *required* |
| `values` | `mapping` | Simulated arrays keyed by node name. | *required* |
| `method` | `str` | Sampling method label recorded in the diagnostics. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | JSON-friendly mapping with `nodes`, `method`, `target_type`, `target`, `achieved` and `max_abs_error` entries. |

## `build_run_provenance(model, *, run_config=None, started_at=None, completed_at=None, distribution_samples=None, base_directory=None, argv=None)`

Capture JSON-ready provenance for a simulation run.

## `call_callable(function, incoming_nodes, values, *, rowwise=False, rng=None)`

Invoke an operation callable with mapped/positional dependency values.

## `get_distribution(name, parameters=None, *, lower=None, upper=None)`

Create a validated distribution specification from a registry name.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registered distribution name (for example `"normal"` or `"pert"`). | *required* |
| `parameters` | `mapping of str to Any` | Distribution-specific parameters. | `None` |
| `lower` | `float` | Optional truncation bounds. | `None` |
| `upper` | `float` | Optional truncation bounds. | `None` |

Raises:

| Type | Description |
| --- | --- |
| `UnknownDistributionError` | If `name` is not registered. |
| `InvalidParameterError` | If parameters or truncation bounds are invalid. |

## `normalize_sampler(value=None)`

Normalize `None`, a method string or a mapping into a :class:`Sampler`.

## `sample_distribution_nodes(sampler, seed, distributions, nsim, *, correlations=(), streams=None)`

Generate complete samples for every distribution node using `sampler`.

`distributions` maps node names to normalized `(distribution, parameters)` pairs. Correlated groups are handled as joint low-discrepancy blocks; all other nodes receive independent per-node draws.

## `uses_injected_rng(function, incoming_nodes, *, rowwise)`

Whether an operation receives an engine-provided per-observation RNG.

A row-wise callable gets a deterministic `numpy.random.Generator` when it declares a keyword-capable parameter named `rng` that is not already supplied by the explicit incoming nodes.

## `validate_seed(seed)`

Validate that `seed` is a supported deterministic seed type.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed value to validate. | *required* |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the seed type is unsupported. |

Collected errors and warnings from :meth:`skrisk.model.Model.validate`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `errors` | `list of ValidationIssue` | Validation errors that prevent simulation. |
| `warnings` | `list of ValidationIssue` | Non-blocking validation warnings. |

## `errors = []`

## `has_errors`

Whether any errors were collected.

## `is_valid`

Whether the report contains no errors.

## `warnings = []`

## `__bool__()`

## `__init__()`

## `__repr__()`

## `add_error(code, message, *, node=None, path=None)`

Add an error issue and return it.

## `add_warning(code, message, *, node=None, path=None)`

Add a warning issue and return it.

## `raise_for_errors()`

Raise the collected validation exception, if any.

## `to_exception()`

Build the most specific exception for the collected errors.

Returns `None` when there are no errors. A single error category maps to a specific exception class (for example `CycleError`, `UnknownDistributionError`, `UnknownOperationError`, `ExpressionSyntaxError` or `InvalidParameterError`); mixed errors produce a `ModelValidationError` containing all messages.

A single validation error or warning.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `code` | `str` | Machine-readable issue category (for example `"cycle"` or `"invalid_parameter"`). |
| `message` | `str` | Actionable human-readable description including node context. |
| `node` | `str or None` | Name of the node related to the issue, when applicable. |
| `severity` | `{'error', 'warning'}` | Severity of the issue. |
| `path` | `str or None` | Document path for model-file/schema issues (for example `distributions.project_cost.parameters.left`). |

## `code`

## `message`

## `node = None`

## `path = None`

## `severity = 'error'`

## `__init__(code, message, node=None, severity='error', path=None)`

## `__str__()`

Legacy utility helpers used by reporting and plotting compatibility paths.

## `__all__ = ['check_path', 'generate_repeats', 'incremental_filename', 'node_title']`

## `check_path(path)`

Create a directory and its parents if needed and return its path.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `path` | `path - like` | Directory to create. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `str` | Directory path as a string. |

## `generate_repeats(arr)`

Count repeated values and return parallel counts and string labels.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `arr` | `iterable of hashable` | Values to count. | *required* |

Returns:

| Name | Type | Description |
| --- | --- | --- |
| `counts` | `list of int` | Occurrence counts in first-seen order. |
| `labels` | `list of str` | String form of each corresponding unique value. |

## `incremental_filename(node, temporal_path)`

Return the first non-existing legacy histogram filename in a directory.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `node` | `str` | Node name used as the filename prefix. | *required* |
| `temporal_path` | `path - like` | Directory in which the filename is checked. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `str` | Path that does not yet exist on disk. |

## `node_title(node_name)`

Convert a snake\_case node name to a title-cased display label.

## Model DAG representation and renderers

Shared model DAG representation, deterministic layout and renderers.

The module provides one JSON-safe graph payload (:class:`ModelDAG`), a deterministic left-to-right layered layout and four dependency-light renderers:

- friendly Unicode and ASCII terminal views;
- Mermaid `flowchart` source;
- standalone accessible SVG;
- raster PNG rendered with Matplotlib.

The Workbench DAG preview consumes this payload and its node coordinates; the CLI graph command and report pipelines can build on the same representation so node shapes, badges, labels and edge routing stay consistent everywhere. No Graphviz or other external binary is required.

## `DAG_COLUMN_GAP = 104.0`

## `DAG_NODE_HEIGHT = 120.0`

## `DAG_NODE_WIDTH = 288.0`

## `DAG_PADDING_X = 40.0`

## `DAG_PADDING_Y = 40.0`

## `DAG_ROW_GAP = 32.0`

## `_CORE_METADATA_KEYS = {'title', 'name', 'subtitle', 'description', 'units', 'authors', 'author', 'organization', 'company', 'institution'}`

## `_DAG_MIN_HEIGHT = 300.0`

## `_DAG_MIN_WIDTH = 600.0`

## `_DIFF_EDGE_FIELDS = ('label', 'invalid', 'cycle')`

## `_DIFF_LABELS = {'added': 'Added', 'removed': 'Removed', 'changed': 'Changed', 'unchanged': 'Unchanged'}`

## `_DIFF_MARKERS = {'added': '+', 'removed': '-', 'changed': '~', 'unchanged': '='}`

## `_DIFF_NODE_FIELDS = ('node_type', 'description', 'is_missing', 'is_output', 'rowwise', 'value', 'distribution_type', 'parameters', 'truncation', 'expression', 'operation', 'inputs', 'dependencies', 'unit')`

## `_DIFF_STATUSES = ('added', 'removed', 'changed', 'unchanged')`

## `_FORMAT_ALIASES = {'ascii': 'ascii', 'text': 'unicode', 'unicode': 'unicode', 'term': 'unicode', 'terminal': 'unicode', 'mermaid': 'mermaid', 'mmd': 'mermaid', 'svg': 'svg', 'png': 'png'}`

## `_FORMULA_SLANT = 16.0`

## `_LEGEND = (*({'group': 'node', 'key': key, 'label': _NODE_TYPE_LABELS[key], 'shape': _NODE_TYPE_SHAPES[key]} for key in ('input', 'distribution', 'formula', 'operation', 'output', 'missing')), {'group': 'badge', 'key': 'rowwise', 'label': 'Row-wise', 'shape': 'badge'}, {'group': 'badge', 'key': 'output', 'label': 'Output', 'shape': 'badge'}, {'group': 'badge', 'key': 'error', 'label': 'Error', 'shape': 'badge'}, {'group': 'badge', 'key': 'warning', 'label': 'Warning', 'shape': 'badge'}, {'group': 'edge', 'key': 'invalid', 'label': 'Invalid / cycle edge', 'shape': 'dashed_arrow'})`

## `_NODE_SECTION_PREFIXES = {'inputs', 'distributions', 'formulas', 'operations', 'outputs'}`

## `_NODE_TYPE_LABELS = {'input': 'Input', 'distribution': 'Distribution', 'formula': 'Formula', 'operation': 'Operation', 'output': 'Output', 'missing': 'Missing reference'}`

## `_NODE_TYPE_SHAPES = {'input': 'rectangle', 'distribution': 'hexagon', 'formula': 'parallelogram', 'operation': 'rounded_rectangle', 'output': 'stadium', 'missing': 'dashed_rectangle'}`

## `_SUPPORTED_FORMATS = ('ascii', 'mermaid', 'png', 'svg', 'unicode')`

## `_THEMES = {'light': {'background': '#f8fafc', 'panel': '#ffffff', 'text': '#0f172a', 'muted': '#64748b', 'edge': '#64748b', 'error': '#dc2626', 'warning': '#d97706', 'grid': '#cbd5e1', 'diff': {'added': '#16a34a', 'removed': '#dc2626', 'changed': '#d97706', 'unchanged': '#64748b'}, 'kinds': {'input': {'stroke': '#2563eb', 'fill': '#eff6ff', 'text': '#1e3a8a'}, 'distribution': {'stroke': '#7c3aed', 'fill': '#f5f3ff', 'text': '#5b21b6'}, 'formula': {'stroke': '#0d9488', 'fill': '#f0fdfa', 'text': '#115e59'}, 'operation': {'stroke': '#4f46e5', 'fill': '#eef2ff', 'text': '#3730a3'}, 'output': {'stroke': '#ea580c', 'fill': '#fff7ed', 'text': '#9a3412'}, 'missing': {'stroke': '#dc2626', 'fill': '#fef2f2', 'text': '#991b1b'}}}, 'dark': {'background': '#0f172a', 'panel': '#111827', 'text': '#e2e8f0', 'muted': '#94a3b8', 'edge': '#94a3b8', 'error': '#f87171', 'warning': '#fbbf24', 'grid': '#334155', 'diff': {'added': '#4ade80', 'removed': '#f87171', 'changed': '#fbbf24', 'unchanged': '#94a3b8'}, 'kinds': {'input': {'stroke': '#60a5fa', 'fill': '#172554', 'text': '#dbeafe'}, 'distribution': {'stroke': '#c084fc', 'fill': '#2e1065', 'text': '#ede9fe'}, 'formula': {'stroke': '#2dd4bf', 'fill': '#134e4a', 'text': '#ccfbf1'}, 'operation': {'stroke': '#818cf8', 'fill': '#1e1b4b', 'text': '#e0e7ff'}, 'output': {'stroke': '#fb923c', 'fill': '#431407', 'text': '#ffedd5'}, 'missing': {'stroke': '#f87171', 'fill': '#450a0a', 'text': '#fee2e2'}}}, 'brand': {'background': '#fffaf5', 'panel': '#ffffff', 'text': '#05071e', 'muted': '#675f57', 'edge': '#64748b', 'error': '#dc2626', 'warning': '#d97706', 'grid': '#ef3332', 'diff': {'added': '#16a34a', 'removed': '#dc2626', 'changed': '#d97706', 'unchanged': '#64748b'}, 'kinds': {'input': {'stroke': '#1d4ed8', 'fill': '#eff6ff', 'text': '#1e3a8a'}, 'distribution': {'stroke': '#7c3aed', 'fill': '#f5f3ff', 'text': '#5b21b6'}, 'formula': {'stroke': '#0f766e', 'fill': '#f0fdfa', 'text': '#115e59'}, 'operation': {'stroke': '#4f46e5', 'fill': '#eef2ff', 'text': '#3730a3'}, 'output': {'stroke': '#fe9506', 'fill': '#fff7ed', 'text': '#9a3412'}, 'missing': {'stroke': '#dc2626', 'fill': '#fef2f2', 'text': '#991b1b'}}}}`

## `__all__ = ['ModelDAG', 'ModelDAGEdge', 'ModelDAGNode', 'build_model_dag', 'diff_model_dags', 'render_model_dag']`

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Model`

A probabilistic model represented as a directed acyclic graph.

Nodes can be constants/inputs, random distributions, formula/operation nodes or output nodes. Calling :meth:`run` validates the graph and evaluates every node exactly once in topological order using a fresh random generator.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `int or other seed accepted by numpy.random.default_rng` | Seed used for random sampling. | `42` |
| `nsim` | `int` | Default number of simulated observations. | `1000` |
| `metadata` | `mapping of str to Any` | Metadata stored with the model and copied into each result. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Default sampling strategy for :meth:`run`: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. | `"monte_carlo"` |
| `workers` | `int` | Default number of worker processes for independent simulation chunks. `1` runs single-process; larger values enable process-based parallelism and can be overridden per :meth:`run` call. | `1` |
| `declared_scenarios` | `mapping` | Named scenario declarations carried with the model (for example when loaded from a portable YAML file). | `None` |
| `report_settings` | `mapping` | Report configuration carried with the model and serialized separately from simulation semantics. | `None` |

Examples:

```
>>> model = Model(seed=1, nsim=100)
>>> model.add_input("bid", 10)
>>> model.add_distribution(
...     "cost", "triangular", {"left": 8, "mode": 9, "right": 12}
... )
>>> model.add_output("profit", lambda bid, cost: bid - cost, ("bid", "cost"))
>>> result = model.run()
>>> result.seed
1
```

### `compare_scenarios = run_scenarios`

### `declared_scenarios = copy.deepcopy(dict(declared_scenarios or {}))`

### `format_version`

Portable model format version represented by this model.

### `global_sensitivity = sobol_indices`

### `metadata = copy.deepcopy(dict(metadata or {}))`

### `model_hash`

Canonical SHA-256 hash of this model's portable representation.

### `node_names`

Names of all nodes in declaration order.

### `nsim = nsim`

### `output_names`

Names of the model output nodes.

### `report_settings = copy.deepcopy(dict(report_settings or {}))`

### `sampler = normalize_sampler(sampling)`

### `sampling = self.sampler.method`

### `scenario_sweep = run_scenario_sweep`

### `scenarios = run_scenarios`

### `schema_version`

Alias for :attr:`format_version`.

### `seed = seed`

### `sobol = sobol_indices`

### `sobol_sensitivity = sobol_indices`

### `source_path`

Path this model was loaded from or saved to, when known.

### `sweep = run_scenario_sweep`

### `workers = workers`

### `__contains__(name)`

### `__init__(seed=42, nsim=1000, metadata=None, *, sampling='monte_carlo', workers=1, declared_scenarios=None, report_settings=None)`

### `add_distribution(name, distribution, parameters=None, description='')`

Add a stochastic node sampled from a distribution.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `distribution` | `str or Distribution` | A registered coordinator specification from :mod:`skrisk.distributions` (for example `Normal(mu=0, sigma=1, lower=-1)`) or a legacy NumPy `Generator` distribution name (for example `"triangular"` or `"binomial"`). | *required* |
| `parameters` | `mapping of str to Any` | Keyword parameters passed to a string-named distribution. Must be omitted/empty when passing a `Distribution` object. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_expression(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Alias for :meth:`add_formula`.

### `add_formula(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Add a safe expression formula node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `expression` | `str or Expression` | Safe expression source referencing node names directly (for example `"price * quantity - cost"`). See :mod:`skrisk.expressions` for the supported syntax and functions. | *required* |
| `incoming_nodes` | `mapping or sequence` | Optional mapping from expression variable names to node names (or a positional sequence matching the expression's variables). For convenience a third positional string is interpreted as `description`. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Evaluate the expression once per observation. Expressions are vectorized over arrays by default. | `False` |
| `output` | `bool` | Create an output node instead of an intermediate operation node. | `False` |

### `add_input(name, value, description='')`

Add a constant/input node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `value` | `Any` | Constant value or parameter returned during evaluation. | *required* |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_operation(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a formula/operation node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable evaluated with predecessor values, a registered operation name from :mod:`skrisk.operations`, or a compiled :class:`skrisk.expressions.Expression`. Vectorized callables receive arrays for the current chunk and must return a scalar or a 1-D array matching the chunk. Row-wise callables (`rowwise=True`) are invoked once per observation with scalar or per-observation predecessor values and may return arbitrary objects/ragged values. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. For a safe expression string, a mapping maps expression variable names to node names; omitted variables default to nodes of the same name. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation. A row-wise callable may declare a keyword-capable `rng` parameter to receive a deterministic per-observation `numpy.random.Generator`. | `False` |

### `add_output(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable, registered operation name or compiled expression evaluated with predecessor values to produce the output. Supports vectorized and `rowwise=True` semantics like :meth:`add_operation`. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation; supports an injected deterministic `rng` parameter as in :meth:`add_operation`. | `False` |

### `add_output_formula(name, expression, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node from a safe expression.

### `canonical_dict()`

Return the canonical order-independent mapping for this model.

### `canonical_hash(*, algorithm='sha256')`

Return this model's canonical hexadecimal hash.

### `canonical_json()`

Return compact canonical JSON text for this model.

### `clone()`

Return an independent deep copy of this model.

The clone preserves node specifications, correlations, metadata, simulation defaults and sampling configuration. Later edits to the clone do not affect the original model.

### `export_rng_info(seed=None, *, sampling=None)`

Export the RNG scheme, seed, sampler and derived node seeds.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed to describe; defaults to the model seed. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Sampling strategy to describe; defaults to the model's configured sampler. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | Mapping with `rng_scheme_version`, `seed`, `seed_fingerprint`, `nsim`, `sampling_method`, `sampling` and per-distribution-node `seed_words`/`seed_hex` entries. |

### `from_dict(data)`

Build and validate a model from a portable model dictionary.

### `from_yaml(text)`

Build and validate a model from safe YAML text.

### `from_yaml_file(path)`

Build and validate a model from a YAML file path.

### `replay(source, *, verify=True, strict_environment=False)`

Replay a previous run, exported RNG description or run manifest.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(SimulationResult, mapping or path)` | A previous result (uses its `seed` and `nsim`), an exported RNG info mapping from :meth:`export_rng_info`, or a versioned run manifest (mapping, JSON path, stream or JSON text). Manifests are verified against the model identity and recorded result checksums. | *required* |
| `verify` | `bool` | Verify model identity, result checksums and manifest metadata for versioned manifests. When false the run is re-executed without checksum enforcement. | `True` |
| `strict_environment` | `bool` | Treat Python/platform/package/lockfile differences as replay mismatches for versioned manifests. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Reproduced result using the same model seed, sampling settings and simulation size. Verified manifest replays carry a `replay_verification` report. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source is missing a seed or uses an unsupported RNG scheme. |
| `ReplayMismatchError` | If manifest verification detects a model, result or strict environment mismatch. |
| `TypeError` | If the source type is not supported. |

### `replay_from_manifest(manifest, *, verify=True, strict_environment=False)`

Replay a versioned run manifest against this model.

### `run(*, nsim=None, seed=None, chunk_size=None, progress=None, memory_limit_bytes=None, sampling=None, distribution_samples=None, workers=None, manifest_path=None, input_data=None)`

Validate and simulate the model in topological order.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nsim` | `int` | Override the model's default number of simulations. | `None` |
| `seed` | `(int, str, bytes or SeedSequence)` | Override the model's default seed. | `None` |
| `chunk_size` | `int` | Number of observations evaluated per chunk. Results are identical for any chunk size; larger chunks trade memory for less overhead. | `None` |
| `progress` | `callable` | Callback receiving a :class:`skrisk.engine.ProgressEvent` after each chunk. Return `False` to cancel (raises :class:`skrisk.exceptions.SimulationCancelled`). | `None` |
| `memory_limit_bytes` | `int` | Optional memory hint used to cap the effective chunk size based on the number of model nodes. Result arrays still scale with `nsim`; the cap bounds per-chunk working temporaries. | `None` |
| `sampling` | `(str, Sampler, mapping or None)` | Sampling strategy override for this run: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. Defaults to the model's configured sampler. | `None` |
| `distribution_samples` | `mapping of str to array-like` | Explicit samples for every distribution node. Mainly used by global sensitivity / counterfactual evaluations. | `None` |
| `workers` | `int` | Number of worker processes for independent chunks. `1` (default model setting) runs single-process; larger values use process-based parallelism with identical deterministic results and streams. When `chunk_size` is omitted and `workers > 1`, chunks are auto-sized to spread work across workers. | `None` |
| `manifest_path` | `path` | If supplied, write the run's JSON reproducibility manifest to this explicit path after execution. | `None` |
| `input_data` | `(LoadedData, sequence or mapping)` | External input-data provenance recorded in the run manifest under `input_data.files` (and optional explicit `hashes` for mappings). Use :func:`skrisk.data.load_data` results to include validated CSV/XLSX file/column hashes. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Container with values for every node, output values, metadata, seed, simulation size, node metadata, run configuration and captured run provenance. |

Raises:

| Type | Description |
| --- | --- |
| `ModelValidationError` | If the model is invalid. Specific subclasses such as `CycleError`, `UnknownDistributionError` or `InvalidParameterError` are raised when all errors belong to a single category; the collected report is attached as `report`. |
| `SimulationCancelled` | If a progress callback returns `False`. |

### `run_declared_scenarios(**kwargs)`

Run the scenarios declared on this model (for example from YAML).

### `run_scenario(scenario, **kwargs)`

Run one scenario on a model clone and return its SimulationResult.

### `run_scenario_sweep(parameter, values, **kwargs)`

Run a one-parameter scenario sweep and return a comparison object.

### `run_scenarios(scenarios, **kwargs)`

Run named scenarios from this model and return a comparison object.

See :func:`skrisk.scenarios.run_scenarios` for supported scenario overrides (input values, distribution parameters and model settings) and comparison options.

### `set_correlations(nodes, matrix)`

Register a target correlation matrix between stochastic nodes.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `sequence of str` | Names of the distribution nodes included in the matrix. | *required* |
| `matrix` | `array - like` | Square target Spearman rank-correlation matrix. Entries describe target rank dependence between the listed distribution nodes. Dimensions, symmetry, unit diagonal, bounds, positive semidefiniteness and node membership are checked during :meth:`validate`. A node may participate in at most one correlation group. | *required* |

### `sobol_indices(output=None, *, factors=None, nsim=1024, seed=None, sampling='sobol', scramble=True, n_bootstrap=200, confidence_level=0.95, convergence_points=None, labels=None, units=None)`

Compute global first-order and total-effect Sobol indices.

Uses Saltelli/Jansen estimators with a scrambled Sobol design by default. See :func:`skrisk.sobol.sobol_indices` for parameter details.

### `to_dict()`

Serialize the model to the versioned portable model dictionary.

### `to_yaml()`

Serialize the model to canonical versioned YAML text.

### `validate()`

Validate the model and return all collected issues.

Validation checks node identifiers, distribution names and parameter constraints, dependency references, callable signatures, correlation matrices and graph acyclicity. Warnings are added for unused nodes or models without outputs. No random sampling is performed.

Returns:

| Type | Description |
| --- | --- |
| `ValidationReport` | Report containing collected `errors` and `warnings`. Use `report.raise_for_errors()` to raise the most specific `SkriskError` subclass for the errors. |

## `ModelDAG`

Shared deterministic model DAG payload used by renderers and the UI.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `nodes, edges` | `tuple` | Ordered node and edge payloads in model declaration order. |
| `width, height` | `float` | Diagram canvas size in layout units. |
| `error_count, warning_count` | `int` | Validation issue counts. |
| `has_cycle` | `bool` | Whether the dependency graph contains (or reports) a cycle. |
| `title, subtitle, description` | `str` | Model display metadata. |
| `metadata` | `dict` | Strict JSON-safe copy of model metadata. |
| `units` | `dict` | Node-to-unit mapping from model metadata. |
| `validation` | `dict` | Validation summary with error/warning issue payloads. |
| `layout` | `dict` | Layout metadata (direction, spacing, layer count and algorithm). |
| `legend` | `tuple of dict` | Shared visual vocabulary entries for node kinds, badges and edges. |
| `diff` | `dict or None` | Structured diff summary (statuses, changed fields, counts and added/removed/changed/unchanged node/edge lists) when built with :func:`diff_model_dags`. |

### `description = ''`

### `diff = None`

### `edges`

### `error_count = 0`

### `has_cycle = False`

### `height`

### `layout = field(default_factory=dict)`

### `legend = ()`

### `metadata = field(default_factory=dict)`

### `node_map`

Return a mapping from node name to node payload.

### `nodes`

### `output_names`

Names of output nodes in declaration order.

### `subtitle = ''`

### `title = ''`

### `units = field(default_factory=dict)`

### `valid`

Whether the payload contains no validation errors.

### `validation = field(default_factory=dict)`

### `warning_count = 0`

### `width`

### `__init__(nodes, edges, width, height, error_count=0, warning_count=0, has_cycle=False, title='', subtitle='', description='', metadata=dict(), units=dict(), validation=dict(), layout=dict(), legend=(), diff=None)`

### `from_dict(data)`

Reconstruct a :class:`ModelDAG` payload from :meth:`to_dict`.

### `to_dict()`

Return a strict JSON-safe dictionary representation.

## `ModelDAGEdge`

One dependency edge with deterministic routed path coordinates.

### `cycle = False`

### `diff_fields = ()`

### `diff_status = 'unchanged'`

### `id`

### `invalid = False`

### `label = ''`

### `label_x = 0.0`

### `label_y = 0.0`

### `path = ''`

### `source`

### `target`

### `__init__(id, source, target, label='', invalid=False, cycle=False, path='', label_x=0.0, label_y=0.0, diff_status='unchanged', diff_fields=())`

### `from_dict(data)`

Reconstruct an edge payload from :meth:`to_dict` output.

### `to_dict()`

Return a strict JSON-safe dictionary representation.

## `ModelDAGNode`

One model node positioned in the deterministic DAG layout.

The first fields mirror the historical :class:`ModelGraphNode` payload for compatibility with existing Workbench clients. Additional fields expose node type, parameters, formulas, operation mappings, rowwise and output flags, units, summaries and validation details.

### `dependencies = ()`

### `description = ''`

### `diff_fields = ()`

### `diff_status = 'unchanged'`

### `distribution_type = None`

### `expression = None`

### `has_error = False`

### `has_warning = False`

### `height = DAG_NODE_HEIGHT`

### `id`

### `inputs = None`

### `is_missing = False`

### `is_output = False`

### `issue_codes = ()`

### `issues = ()`

### `layer = 0`

### `name`

### `node_type`

### `operation = None`

### `order = 0`

### `parameters = field(default_factory=dict)`

### `rowwise = False`

### `summary = ''`

### `truncation = field(default_factory=dict)`

### `unit = None`

### `value = None`

### `width = DAG_NODE_WIDTH`

### `x = 0.0`

### `y = 0.0`

### `__init__(id, name, node_type, description='', x=0.0, y=0.0, has_error=False, has_warning=False, issue_codes=(), is_missing=False, width=DAG_NODE_WIDTH, height=DAG_NODE_HEIGHT, layer=0, order=0, issues=(), is_output=False, rowwise=False, value=None, distribution_type=None, parameters=dict(), truncation=dict(), expression=None, operation=None, inputs=None, dependencies=(), summary='', unit=None, diff_status='unchanged', diff_fields=())`

### `from_dict(data)`

Reconstruct a node payload from :meth:`to_dict` output.

### `to_dict()`

Return a strict JSON-safe dictionary representation.

## `ValidationIssue`

A single validation error or warning.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `code` | `str` | Machine-readable issue category (for example `"cycle"` or `"invalid_parameter"`). |
| `message` | `str` | Actionable human-readable description including node context. |
| `node` | `str or None` | Name of the node related to the issue, when applicable. |
| `severity` | `{'error', 'warning'}` | Severity of the issue. |
| `path` | `str or None` | Document path for model-file/schema issues (for example `distributions.project_cost.parameters.left`). |

### `code`

### `message`

### `node = None`

### `path = None`

### `severity = 'error'`

### `__init__(code, message, node=None, severity='error', path=None)`

### `__str__()`

## `ValidationReport`

Collected errors and warnings from :meth:`skrisk.model.Model.validate`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `errors` | `list of ValidationIssue` | Validation errors that prevent simulation. |
| `warnings` | `list of ValidationIssue` | Non-blocking validation warnings. |

### `errors = []`

### `has_errors`

Whether any errors were collected.

### `is_valid`

Whether the report contains no errors.

### `warnings = []`

### `__bool__()`

### `__init__()`

### `__repr__()`

### `add_error(code, message, *, node=None, path=None)`

Add an error issue and return it.

### `add_warning(code, message, *, node=None, path=None)`

Add a warning issue and return it.

### `raise_for_errors()`

Raise the collected validation exception, if any.

### `to_exception()`

Build the most specific exception for the collected errors.

Returns `None` when there are no errors. A single error category maps to a specific exception class (for example `CycleError`, `UnknownDistributionError`, `UnknownOperationError`, `ExpressionSyntaxError` or `InvalidParameterError`); mixed errors produce a `ModelValidationError` containing all messages.

## `_badge_labels(node)`

## `_build_layout(all_names, dependency_map)`

## `_compute_layers(all_names, dependency_map)`

## `_cycle_edges(model, dependency_map)`

## `_diff_active(graph)`

## `_diff_canonical(value)`

## `_diff_color(theme, status)`

## `_diff_edge_text(item)`

## `_diff_header_items(graph)`

## `_diff_label(status)`

## `_diff_marker(status)`

## `_diff_node_text(name, *, status, diff)`

## `_diff_sections(graph)`

## `_display_title(graph, title)`

## `_distribution_details(spec)`

## `_draw_legend_entry_svg(entry, x, y, theme)`

## `_edge_diff_fields(previous, current)`

## `_edge_geometry(source, target, *, source_index, source_count, target_index, target_count)`

## `_format_coord(value)`

## `_format_mapping(mapping)`

## `_format_number(value)`

## `_format_scalar(value)`

## `_is_expression_spec(spec)`

## `_issue_payload(issue)`

## `_json_safe(value)`

Convert arbitrary node payload values to strict JSON-safe data.

## `_mermaid_comment(value)`

## `_mermaid_edge_label(value)`

## `_mermaid_node_label(node, *, show_params, compact, diff_active=False)`

## `_mermaid_text(value)`

## `_metadata_items(graph)`

## `_node_badge_colors(badge, theme)`

## `_node_dependencies(spec)`

## `_node_diff_fields(previous, current)`

## `_node_issue_map(report)`

## `_node_port_inset(node_type)`

## `_node_shape_svg(node, *, x_offset, y_offset, theme, diff_active=False)`

## `_node_summary(*, node_type, value, distribution_type, parameters, truncation, expression, operation, inputs, is_missing)`

## `_node_summary_lines(node, *, show_params, compact, width_chars=38)`

## `_normalize_format(value)`

## `_normalize_inputs(spec)`

## `_operation_label(spec)`

## `_parse_edge_path(path)`

## `_port_offset(index, count, extent)`

## `_prepare_header_and_footer(graph, *, title, theme, show_params, compact, include_validation, inner_width)`

## `_render_mermaid(graph, *, title, theme_name, show_params, compact, include_validation)`

## `_render_png(graph, *, title, theme_name, show_params, compact, include_validation)`

## `_render_svg(graph, *, title, theme_name, show_params, compact, include_validation)`

## `_render_terminal(graph, *, title, show_params, compact, include_validation, ascii_only)`

## `_resolve_graph(source, *, title=None)`

## `_strict_json_value(value)`

Recursively enforce strict JSON values (no NaN/Infinity, str keys).

## `_strip_control_chars(text)`

## `_theme(value)`

## `_truncate_text(text, limit)`

## `_type_label(node)`

## `_units_text(graph)`

## `_validation_desc(graph, *, include_validation=True)`

## `_validation_summary_text(graph, *, ascii_only=False)`

## `_wrap_limited(text, width, max_lines)`

## `_wrap_text(text, width)`

## `_xml_attr(value)`

## `_xml_text(value)`

## `build_model_dag(model, report=None, *, title=None)`

Build the deterministic shared DAG payload for a model.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model whose nodes, dependency mappings, metadata and validation state should be represented. | *required* |
| `report` | `ValidationReport` | Precomputed validation report. When omitted, the model is validated using :func:`skrisk.services.validate_model_object`. | `None` |
| `title` | `str` | Diagram title override. Defaults to model metadata `title`, `name` or `"Model DAG"`. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ModelDAG` | JSON-safe graph payload with deterministic layered left-to-right coordinates, edge route paths, summaries, units, legend entries and validation annotations. |

## `diff_model_dags(previous, current, *, title=None)`

Build a deterministic diff-annotated DAG from two model graphs.

Nodes and edges present in both graphs are marked `unchanged` or `changed` (with the changed field names recorded); nodes and edges only in the current graph are marked `added`. Nodes and edges only in the previous graph are retained as ghost elements marked `removed` so every renderer can highlight the complete evolution between two checkpoints.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `previous` | `(ModelDAG, Model or mapping)` | Previous/current graph payloads or models to compare. Models are converted with :func:`build_model_dag`; a mapping is accepted through :meth:`ModelDAG.from_dict`. | *required* |
| `current` | `(ModelDAG, Model or mapping)` | Previous/current graph payloads or models to compare. Models are converted with :func:`build_model_dag`; a mapping is accepted through :meth:`ModelDAG.from_dict`. | *required* |
| `title` | `str` | Title override for the resulting current-model graph. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ModelDAG` | Current graph payload with diff statuses on every node/edge, recomputed deterministic layout coordinates and a `diff` summary mapping (added/removed/changed/unchanged node and edge lists, changed field details and counts). |

## `operation_name(value)`

Return the registered name for a callable/spec/name, when available.

## `render_model_dag(source, format='unicode', *, title=None, theme='light', show_params=True, compact=False, include_validation=True)`

Render a model or DAG payload as text, Mermaid, SVG or PNG.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(ModelDAG, Model or mapping)` | Shared DAG payload (for example from :func:`build_model_dag`), an in-memory model converted with :func:`build_model_dag`, or a serialized DAG mapping accepted by :meth:`ModelDAG.from_dict`. | *required* |
| `format` | `('unicode', 'ascii', 'mermaid', 'svg', 'png')` | Renderer to use. `"text"`/`"terminal"` alias `"unicode"` and `"mmd"` aliases `"mermaid"`. PNG output is returned as bytes; all other formats return text. | `"unicode"` |
| `title` | `str` | Diagram title override. When `source` is a model this is forwarded to :func:`build_model_dag`. | `None` |
| `theme` | `('light', 'dark', 'brand')` | Palette used by Mermaid/SVG/PNG renderers. Terminal renderers are uncolored and deterministic. | `"light"` |
| `show_params` | `bool` | Include compact distribution parameter, formula, operation mapping and input value summaries. Disable for a parameter-free overview. | `True` |
| `compact` | `bool` | Use condensed labels/layout content suitable for quick inspection or dense diagrams. | `False` |
| `include_validation` | `bool` | Include validation summary/issue details. When false the diagram still carries node error/warning badges but omits the textual validation summary and issue list. | `True` |

Returns:

| Type | Description |
| --- | --- |
| `str or bytes` | Deterministic rendered output: text for `unicode`, `ascii`, `mermaid` and `svg`; PNG bytes for `png`. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source, format, theme or options are invalid. |

## Model files, schema and hashing

Versioned YAML model files, JSON Schema validation and migrations.

The canonical portable model format is YAML 1.2 with a top-level `format_version` entry. Version 1 is described by a generated JSON Schema and supports metadata, inputs, distributions (including truncation), formulas, registered operations, outputs, correlations, scenarios and report settings.

Loading is deliberately safe: YAML is parsed with `SafeLoader` semantics, custom Python object constructors are rejected, mappings must use string keys without duplicates, and only registered distribution/operation names are resolved. Unknown fields and malformed values produce path- and node-level validation errors rather than partial models.

## `FORMAT_VERSION = MODEL_FORMAT_VERSION`

## `MIGRATIONS = MIGRATION_REGISTRY`

## `MIGRATION_REGISTRY = MappingProxyType(_MIGRATIONS)`

## `MODEL_FORMAT_VERSION = 1`

## `MODEL_HASH_ALGORITHM = 'sha256'`

## `SCHEMA_PATH = Path(__file__).resolve().parent / 'schemas' / 'model-v1.schema.json'`

## `_MIGRATIONS = {}`

## `_NODE_NAME_PATTERN = '^[A-Za-z_][A-Za-z0-9_]*$'`

## `_NODE_SECTIONS = ('inputs', 'distributions', 'formulas', 'operations', 'outputs')`

## `__all__ = ['FORMAT_VERSION', 'MIGRATIONS', 'MIGRATION_REGISTRY', 'MODEL_FORMAT_VERSION', 'MODEL_HASH_ALGORITHM', 'SCHEMA_PATH', 'canonical_model_dict', 'canonical_model_hash', 'canonical_model_json', 'dump_model', 'dumps_model', 'load_model', 'loads_model', 'migrate_model_data', 'model_from_dict', 'model_hash', 'model_schema', 'model_schema_json', 'model_to_dict', 'register_migration', 'unregister_migration', 'validate_model_data', 'validate_model_dict', 'validate_model_file']`

## `canonical_model_hash = model_hash`

## `validate_model_data = validate_model_dict`

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Model`

A probabilistic model represented as a directed acyclic graph.

Nodes can be constants/inputs, random distributions, formula/operation nodes or output nodes. Calling :meth:`run` validates the graph and evaluates every node exactly once in topological order using a fresh random generator.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `int or other seed accepted by numpy.random.default_rng` | Seed used for random sampling. | `42` |
| `nsim` | `int` | Default number of simulated observations. | `1000` |
| `metadata` | `mapping of str to Any` | Metadata stored with the model and copied into each result. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Default sampling strategy for :meth:`run`: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. | `"monte_carlo"` |
| `workers` | `int` | Default number of worker processes for independent simulation chunks. `1` runs single-process; larger values enable process-based parallelism and can be overridden per :meth:`run` call. | `1` |
| `declared_scenarios` | `mapping` | Named scenario declarations carried with the model (for example when loaded from a portable YAML file). | `None` |
| `report_settings` | `mapping` | Report configuration carried with the model and serialized separately from simulation semantics. | `None` |

Examples:

```
>>> model = Model(seed=1, nsim=100)
>>> model.add_input("bid", 10)
>>> model.add_distribution(
...     "cost", "triangular", {"left": 8, "mode": 9, "right": 12}
... )
>>> model.add_output("profit", lambda bid, cost: bid - cost, ("bid", "cost"))
>>> result = model.run()
>>> result.seed
1
```

### `compare_scenarios = run_scenarios`

### `declared_scenarios = copy.deepcopy(dict(declared_scenarios or {}))`

### `format_version`

Portable model format version represented by this model.

### `global_sensitivity = sobol_indices`

### `metadata = copy.deepcopy(dict(metadata or {}))`

### `model_hash`

Canonical SHA-256 hash of this model's portable representation.

### `node_names`

Names of all nodes in declaration order.

### `nsim = nsim`

### `output_names`

Names of the model output nodes.

### `report_settings = copy.deepcopy(dict(report_settings or {}))`

### `sampler = normalize_sampler(sampling)`

### `sampling = self.sampler.method`

### `scenario_sweep = run_scenario_sweep`

### `scenarios = run_scenarios`

### `schema_version`

Alias for :attr:`format_version`.

### `seed = seed`

### `sobol = sobol_indices`

### `sobol_sensitivity = sobol_indices`

### `source_path`

Path this model was loaded from or saved to, when known.

### `sweep = run_scenario_sweep`

### `workers = workers`

### `__contains__(name)`

### `__init__(seed=42, nsim=1000, metadata=None, *, sampling='monte_carlo', workers=1, declared_scenarios=None, report_settings=None)`

### `add_distribution(name, distribution, parameters=None, description='')`

Add a stochastic node sampled from a distribution.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `distribution` | `str or Distribution` | A registered coordinator specification from :mod:`skrisk.distributions` (for example `Normal(mu=0, sigma=1, lower=-1)`) or a legacy NumPy `Generator` distribution name (for example `"triangular"` or `"binomial"`). | *required* |
| `parameters` | `mapping of str to Any` | Keyword parameters passed to a string-named distribution. Must be omitted/empty when passing a `Distribution` object. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_expression(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Alias for :meth:`add_formula`.

### `add_formula(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Add a safe expression formula node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `expression` | `str or Expression` | Safe expression source referencing node names directly (for example `"price * quantity - cost"`). See :mod:`skrisk.expressions` for the supported syntax and functions. | *required* |
| `incoming_nodes` | `mapping or sequence` | Optional mapping from expression variable names to node names (or a positional sequence matching the expression's variables). For convenience a third positional string is interpreted as `description`. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Evaluate the expression once per observation. Expressions are vectorized over arrays by default. | `False` |
| `output` | `bool` | Create an output node instead of an intermediate operation node. | `False` |

### `add_input(name, value, description='')`

Add a constant/input node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `value` | `Any` | Constant value or parameter returned during evaluation. | *required* |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_operation(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a formula/operation node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable evaluated with predecessor values, a registered operation name from :mod:`skrisk.operations`, or a compiled :class:`skrisk.expressions.Expression`. Vectorized callables receive arrays for the current chunk and must return a scalar or a 1-D array matching the chunk. Row-wise callables (`rowwise=True`) are invoked once per observation with scalar or per-observation predecessor values and may return arbitrary objects/ragged values. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. For a safe expression string, a mapping maps expression variable names to node names; omitted variables default to nodes of the same name. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation. A row-wise callable may declare a keyword-capable `rng` parameter to receive a deterministic per-observation `numpy.random.Generator`. | `False` |

### `add_output(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable, registered operation name or compiled expression evaluated with predecessor values to produce the output. Supports vectorized and `rowwise=True` semantics like :meth:`add_operation`. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation; supports an injected deterministic `rng` parameter as in :meth:`add_operation`. | `False` |

### `add_output_formula(name, expression, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node from a safe expression.

### `canonical_dict()`

Return the canonical order-independent mapping for this model.

### `canonical_hash(*, algorithm='sha256')`

Return this model's canonical hexadecimal hash.

### `canonical_json()`

Return compact canonical JSON text for this model.

### `clone()`

Return an independent deep copy of this model.

The clone preserves node specifications, correlations, metadata, simulation defaults and sampling configuration. Later edits to the clone do not affect the original model.

### `export_rng_info(seed=None, *, sampling=None)`

Export the RNG scheme, seed, sampler and derived node seeds.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed to describe; defaults to the model seed. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Sampling strategy to describe; defaults to the model's configured sampler. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | Mapping with `rng_scheme_version`, `seed`, `seed_fingerprint`, `nsim`, `sampling_method`, `sampling` and per-distribution-node `seed_words`/`seed_hex` entries. |

### `from_dict(data)`

Build and validate a model from a portable model dictionary.

### `from_yaml(text)`

Build and validate a model from safe YAML text.

### `from_yaml_file(path)`

Build and validate a model from a YAML file path.

### `replay(source, *, verify=True, strict_environment=False)`

Replay a previous run, exported RNG description or run manifest.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(SimulationResult, mapping or path)` | A previous result (uses its `seed` and `nsim`), an exported RNG info mapping from :meth:`export_rng_info`, or a versioned run manifest (mapping, JSON path, stream or JSON text). Manifests are verified against the model identity and recorded result checksums. | *required* |
| `verify` | `bool` | Verify model identity, result checksums and manifest metadata for versioned manifests. When false the run is re-executed without checksum enforcement. | `True` |
| `strict_environment` | `bool` | Treat Python/platform/package/lockfile differences as replay mismatches for versioned manifests. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Reproduced result using the same model seed, sampling settings and simulation size. Verified manifest replays carry a `replay_verification` report. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source is missing a seed or uses an unsupported RNG scheme. |
| `ReplayMismatchError` | If manifest verification detects a model, result or strict environment mismatch. |
| `TypeError` | If the source type is not supported. |

### `replay_from_manifest(manifest, *, verify=True, strict_environment=False)`

Replay a versioned run manifest against this model.

### `run(*, nsim=None, seed=None, chunk_size=None, progress=None, memory_limit_bytes=None, sampling=None, distribution_samples=None, workers=None, manifest_path=None, input_data=None)`

Validate and simulate the model in topological order.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nsim` | `int` | Override the model's default number of simulations. | `None` |
| `seed` | `(int, str, bytes or SeedSequence)` | Override the model's default seed. | `None` |
| `chunk_size` | `int` | Number of observations evaluated per chunk. Results are identical for any chunk size; larger chunks trade memory for less overhead. | `None` |
| `progress` | `callable` | Callback receiving a :class:`skrisk.engine.ProgressEvent` after each chunk. Return `False` to cancel (raises :class:`skrisk.exceptions.SimulationCancelled`). | `None` |
| `memory_limit_bytes` | `int` | Optional memory hint used to cap the effective chunk size based on the number of model nodes. Result arrays still scale with `nsim`; the cap bounds per-chunk working temporaries. | `None` |
| `sampling` | `(str, Sampler, mapping or None)` | Sampling strategy override for this run: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. Defaults to the model's configured sampler. | `None` |
| `distribution_samples` | `mapping of str to array-like` | Explicit samples for every distribution node. Mainly used by global sensitivity / counterfactual evaluations. | `None` |
| `workers` | `int` | Number of worker processes for independent chunks. `1` (default model setting) runs single-process; larger values use process-based parallelism with identical deterministic results and streams. When `chunk_size` is omitted and `workers > 1`, chunks are auto-sized to spread work across workers. | `None` |
| `manifest_path` | `path` | If supplied, write the run's JSON reproducibility manifest to this explicit path after execution. | `None` |
| `input_data` | `(LoadedData, sequence or mapping)` | External input-data provenance recorded in the run manifest under `input_data.files` (and optional explicit `hashes` for mappings). Use :func:`skrisk.data.load_data` results to include validated CSV/XLSX file/column hashes. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Container with values for every node, output values, metadata, seed, simulation size, node metadata, run configuration and captured run provenance. |

Raises:

| Type | Description |
| --- | --- |
| `ModelValidationError` | If the model is invalid. Specific subclasses such as `CycleError`, `UnknownDistributionError` or `InvalidParameterError` are raised when all errors belong to a single category; the collected report is attached as `report`. |
| `SimulationCancelled` | If a progress callback returns `False`. |

### `run_declared_scenarios(**kwargs)`

Run the scenarios declared on this model (for example from YAML).

### `run_scenario(scenario, **kwargs)`

Run one scenario on a model clone and return its SimulationResult.

### `run_scenario_sweep(parameter, values, **kwargs)`

Run a one-parameter scenario sweep and return a comparison object.

### `run_scenarios(scenarios, **kwargs)`

Run named scenarios from this model and return a comparison object.

See :func:`skrisk.scenarios.run_scenarios` for supported scenario overrides (input values, distribution parameters and model settings) and comparison options.

### `set_correlations(nodes, matrix)`

Register a target correlation matrix between stochastic nodes.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `sequence of str` | Names of the distribution nodes included in the matrix. | *required* |
| `matrix` | `array - like` | Square target Spearman rank-correlation matrix. Entries describe target rank dependence between the listed distribution nodes. Dimensions, symmetry, unit diagonal, bounds, positive semidefiniteness and node membership are checked during :meth:`validate`. A node may participate in at most one correlation group. | *required* |

### `sobol_indices(output=None, *, factors=None, nsim=1024, seed=None, sampling='sobol', scramble=True, n_bootstrap=200, confidence_level=0.95, convergence_points=None, labels=None, units=None)`

Compute global first-order and total-effect Sobol indices.

Uses Saltelli/Jansen estimators with a scrambled Sobol design by default. See :func:`skrisk.sobol.sobol_indices` for parameter details.

### `to_dict()`

Serialize the model to the versioned portable model dictionary.

### `to_yaml()`

Serialize the model to canonical versioned YAML text.

### `validate()`

Validate the model and return all collected issues.

Validation checks node identifiers, distribution names and parameter constraints, dependency references, callable signatures, correlation matrices and graph acyclicity. Warnings are added for unused nodes or models without outputs. No random sampling is performed.

Returns:

| Type | Description |
| --- | --- |
| `ValidationReport` | Report containing collected `errors` and `warnings`. Use `report.raise_for_errors()` to raise the most specific `SkriskError` subclass for the errors. |

## `ModelSchemaError`

Bases: `SerializationError`

Raised when model file parsing, schema validation or migration fails.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `issues` | `tuple of skrisk.validation.ValidationIssue` | Collected node- and path-level issues, when available. |
| `report` | `ValidationReport or None` | Full validation report attached by loaders, when available. |

### `issues = tuple(issues)`

### `report = report`

### `__init__(message, *, issues=(), report=None)`

## `ModelValidationError`

Bases: `SkriskError`, `ValueError`

Raised when a model definition is invalid.

When raised from :meth:`skrisk.model.Model.run`, the exception may carry the collected :class:`skrisk.validation.ValidationReport` on its `report` attribute.

## `Sampler`

Configuration for a simulation sampling strategy.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `method` | `str` | Canonical method or alias: `monte_carlo` (`mc`), `latin_hypercube` (`lhs`), `sobol` (scrambled QMC) or `halton` (scrambled QMC). | `"monte_carlo"` |
| `scramble` | `bool` | Whether randomized QMC methods use Owen scrambling. Ignored for Monte Carlo and Latin Hypercube sampling. | `True` |

### `is_monte_carlo`

Whether this is plain Monte Carlo sampling.

### `is_qmc`

Whether this is a randomized quasi-Monte Carlo method.

### `method = 'monte_carlo'`

### `randomized`

Whether the method uses randomized sampling.

### `sample = sample_unit_hypercube`

### `scramble = True`

### `__init__(method='monte_carlo', scramble=True)`

### `__post_init__()`

### `sample_uniforms(node_names, nsim, seed, *, identifier='')`

Generate uniform draws keyed by stochastic node name.

Monte Carlo and LHS streams are derived independently per node so edits or declaration reordering of unrelated nodes do not change a node's draws. Joint QMC sequences use node names sorted lexicographically as their deterministic coordinate order.

### `sample_unit_hypercube(dimensions, nsim, seed, *, identifier='')`

Return an `(nsim, dimensions)` matrix of uniform variates.

The generation is deterministic for a fixed seed, method, identifier and size, and independent of simulation chunk sizes. Sobol sequences are generated at the next power-of-two length and sliced to `nsim`, avoiding unbalanced-sequence warnings while preserving reproducibility.

### `to_dict()`

Return a JSON-friendly sampling configuration mapping.

## `Scenario`

A named set of deterministic model overrides and optional weight.

### `description = ''`

### `distributions = field(default_factory=dict)`

### `from_mapping = from_dict`

### `inputs = field(default_factory=dict)`

### `metadata = field(default_factory=dict)`

### `name`

### `overrides = field(default_factory=dict)`

### `settings = field(default_factory=dict)`

### `weight = 1.0`

### `__init__(name, inputs=dict(), distributions=dict(), settings=dict(), weight=1.0, description='', metadata=dict(), overrides=dict())`

### `__post_init__()`

### `from_dict(data, *, name=None)`

Construct a scenario from :meth:`to_dict`-style data.

### `to_dict()`

Serialize the scenario to a JSON-friendly mapping.

## `SerializationError`

Bases: `SkriskError`

Raised when saving or loading a model fails.

## `UnknownDistributionError`

Bases: `ModelValidationError`

Raised when a model references an unsupported distribution.

## `UnknownOperationError`

Bases: `ModelValidationError`, `AttributeError`

Raised when a model or expression references an unknown operation.

## `ValidationIssue`

A single validation error or warning.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `code` | `str` | Machine-readable issue category (for example `"cycle"` or `"invalid_parameter"`). |
| `message` | `str` | Actionable human-readable description including node context. |
| `node` | `str or None` | Name of the node related to the issue, when applicable. |
| `severity` | `{'error', 'warning'}` | Severity of the issue. |
| `path` | `str or None` | Document path for model-file/schema issues (for example `distributions.project_cost.parameters.left`). |

### `code`

### `message`

### `node = None`

### `path = None`

### `severity = 'error'`

### `__init__(code, message, node=None, severity='error', path=None)`

### `__str__()`

## `ValidationReport`

Collected errors and warnings from :meth:`skrisk.model.Model.validate`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `errors` | `list of ValidationIssue` | Validation errors that prevent simulation. |
| `warnings` | `list of ValidationIssue` | Non-blocking validation warnings. |

### `errors = []`

### `has_errors`

Whether any errors were collected.

### `is_valid`

Whether the report contains no errors.

### `warnings = []`

### `__bool__()`

### `__init__()`

### `__repr__()`

### `add_error(code, message, *, node=None, path=None)`

Add an error issue and return it.

### `add_warning(code, message, *, node=None, path=None)`

Add a warning issue and return it.

### `raise_for_errors()`

Raise the collected validation exception, if any.

### `to_exception()`

Build the most specific exception for the collected errors.

Returns `None` when there are no errors. A single error category maps to a specific exception class (for example `CycleError`, `UnknownDistributionError`, `UnknownOperationError`, `ExpressionSyntaxError` or `InvalidParameterError`); mixed errors produce a `ModelValidationError` containing all messages.

## `_StrictSafeLoader`

Bases: `SafeLoader`

SafeLoader variant with string-only, duplicate-free mappings.

### `yaml_implicit_resolvers = {key: [resolver for resolver in value if resolver[0] != 'tag:yaml.org,2002:timestamp'] for key, value in yaml.SafeLoader.yaml_implicit_resolvers.items()}`

## `_apply_scenario_to_model(model, scenario, *, default_seed=None, default_nsim=None, default_sampling=None)`

## `_build_model_from_data(data)`

## `_cached_model_schema_v1()`

## `_canonical_correlation_group(group)`

## `_canonicalize_value(value, *, path='$')`

## `_check_json_values(value, *, parts=(), ancestors=None)`

## `_coerce_scenario(model, spec, *, default_name=None)`

## `_construct_strict_mapping(loader, node, deep=False)`

## `_distribution_to_data(name, spec)`

## `_format_path(parts)`

## `_formula_to_data(name, spec)`

## `_issue_with_node_path(issue, section_by_name)`

## `_json_compatible(value, *, context)`

## `_json_value_schema()`

## `_legacy_parameters_to_canonical(distribution_name, parameters)`

## `_model_settings_from_data(data)`

## `_node_from_path(parts)`

## `_operation_to_data(name, spec)`

## `_parse_model_dict(data)`

## `_portable_seed(seed)`

## `_read_text(source)`

## `_registered_operation_name(name, spec)`

## `_safe_load_yaml(text)`

## `_sampling_to_data(sampler)`

## `_scenario_to_data(name, scenario)`

## `_schema_v1()`

## `_validate_schema(data)`

## `_yaml_mark_location(exc)`

## `_yaml_safe_value(value)`

## `available_distributions()`

Return the sorted names of registered distributions.

## `canonical_model_dict(model)`

Return the canonical, order-independent mapping for a model.

The canonical mapping is derived from the versioned portable representation and recursively sorts mapping keys, normalizes numeric representations, sorts independent correlation-group blocks, and canonicalizes correlation node ordering (with matching matrix row/column permutation). It is the input to :func:`canonical_model_json` and :func:`model_hash`.

## `canonical_model_json(model, *, ensure_ascii=False)`

Return canonical compact JSON text for a model.

## `distribution_from_dict(data)`

Reconstruct a distribution from :meth:`Distribution.to_dict` output.

## `dump_model(model, target)`

Write a model to an explicit path or writable text stream.

## `dumps_model(model)`

Serialize a model to deterministic, human-readable YAML text.

## `get_distribution(name, parameters=None, *, lower=None, upper=None)`

Create a validated distribution specification from a registry name.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registered distribution name (for example `"normal"` or `"pert"`). | *required* |
| `parameters` | `mapping of str to Any` | Distribution-specific parameters. | `None` |
| `lower` | `float` | Optional truncation bounds. | `None` |
| `upper` | `float` | Optional truncation bounds. | `None` |

Raises:

| Type | Description |
| --- | --- |
| `UnknownDistributionError` | If `name` is not registered. |
| `InvalidParameterError` | If parameters or truncation bounds are invalid. |

## `get_operation(name)`

Return the registered :class:`OperationSpec` for `name`.

Raises:

| Type | Description |
| --- | --- |
| `UnknownOperationError` | If `name` is not a registered operation name. |

## `load_model(source)`

Load and validate a model from a YAML file path or text stream.

## `loads_model(text)`

Load and validate a model from safe YAML text.

## `migrate_model_data(data, *, target_version=MODEL_FORMAT_VERSION)`

Migrate a raw model mapping to the requested format version.

Migration hooks are applied in sequence until `target_version` is reached. Missing, malformed, future or unmigratable versions raise :class:`ModelSchemaError` with a `format_version` path.

## `model_from_dict(data)`

Build and validate a model from a portable model dictionary.

## `model_hash(model, *, algorithm=MODEL_HASH_ALGORITHM)`

Return the canonical hexadecimal hash of a model.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model to hash using its complete versioned portable representation, including schema version, inputs, distributions, formulas, operations, outputs, correlations, scenarios, settings and metadata. | *required* |
| `algorithm` | `str` | Any hashlib-supported algorithm name. | `"sha256"` |

Returns:

| Type | Description |
| --- | --- |
| `str` | Lowercase hexadecimal digest. |

## `model_schema(version=MODEL_FORMAT_VERSION)`

Return the generated JSON Schema for a model format version.

## `model_schema_json(version=MODEL_FORMAT_VERSION, *, indent=2)`

Return the JSON Schema as deterministic, formatted JSON text.

## `model_to_dict(model)`

Serialize a model to the versioned portable model dictionary.

## `normalize_sampler(value=None)`

Normalize `None`, a method string or a mapping into a :class:`Sampler`.

## `operation_name(value)`

Return the registered name for a callable/spec/name, when available.

## `register_migration(from_version, to_version, function=None, *, replace=False)`

Register a forward migration hook between two format versions.

The hook receives a deep copy of the raw document for `from_version` and must return a mapping with `format_version` equal to `to_version`. Can be used as a decorator or called with an explicit callable.

Returns:

| Type | Description |
| --- | --- |
| `callable` | Registered hook or decorator when `function` is omitted. |

## `unregister_migration(from_version)`

Remove a registered migration hook if present.

## `validate_model_dict(data)`

Validate a raw model mapping against the schema and model rules.

## `validate_model_file(source)`

Validate a YAML model file and return a collected report.

## `validate_seed(seed)`

Validate that `seed` is a supported deterministic seed type.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed value to validate. | *required* |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the seed type is unsupported. |

## Distributions and fitting

Validated, immutable probability distributions with truncation support.

Distributions are independent of graph/model classes and expose parameter validation, support, moments, `sample(rng, size)`, `pdf`, `cdf` and `ppf`. Concrete continuous, discrete, categorical, empirical and histogram distributions are immutable specifications (frozen dataclasses) that can be serialized with :meth:`Distribution.to_dict` and reconstructed through the registry with :func:`distribution_from_dict` or :func:`get_distribution`.

Lower/upper truncation bounds are stored on the specification (`lower` and `upper` keywords or :meth:`Distribution.truncated`). Truncated sampling uses inverse-CDF sampling when available and falls back to rejection sampling for custom distributions that disable inverse-CDF sampling; impossible, degenerate or zero-mass truncation intervals raise :class:`InvalidParameterError`.

## `DISTRIBUTION_REGISTRY = MappingProxyType(_REGISTRY)`

## `_REGISTRY = {}`

## `__all__ = ['DISTRIBUTION_REGISTRY', 'Beta', 'Binomial', 'Categorical', 'DiscreteDistribution', 'DiscreteValues', 'Distribution', 'Empirical', 'Exponential', 'Gamma', 'Geometric', 'Histogram', 'Lognormal', 'NegativeBinomial', 'Normal', 'PERT', 'Poisson', 'Triangular', 'Uniform', 'Weibull', 'available_distributions', 'distribution_from_dict', 'get_distribution', 'register_distribution']`

## `Beta`

Bases: `Distribution`

Beta distribution on `[0, 1]` with positive `alpha`/`beta`.

### `alpha`

### `beta`

### `kind = 'beta'`

### `lower = None`

### `upper = None`

### `__init__(alpha, beta, lower=None, upper=None)`

## `Binomial`

Bases: `DiscreteDistribution`

Binomial distribution with `n` trials and success probability `p`.

### `kind = 'binomial'`

### `lower = None`

### `n`

### `p`

### `upper = None`

### `__init__(n, p, lower=None, upper=None)`

## `Categorical`

Bases: `DiscreteDistribution`

Categorical distribution over arbitrary hashable `labels`.

The label order given at construction defines the order used by :meth:`cdf` and :meth:`ppf`; probabilities are normalized with a warning when `normalize=True`.

### `kind = 'categorical'`

### `labels`

### `lower = None`

### `normalize = False`

### `probabilities = None`

### `upper = None`

### `__init__(labels, probabilities=None, normalize=False, lower=None, upper=None)`

### `cdf(value)`

Cumulative probability using the configured label order.

### `mean()`

Expected value (requires numeric labels).

### `pdf(value)`

Probability mass at one label or an array/list of labels.

### `ppf(q)`

Return the label at the quantile `q` in configured label order.

### `sample(rng, size)`

Draw categorical labels using `rng`.

### `support()`

Return the tuple of categorical labels.

### `variance()`

Variance (requires numeric labels).

## `DiscreteDistribution`

Bases: `Distribution`

Base class for discrete/categorical distributions.

Numeric truncation bounds are not supported for discrete distributions; constructing one with `lower`/`upper` raises :class:`InvalidParameterError`.

## `DiscreteValues`

Bases: `DiscreteDistribution`

Discrete distribution over explicit numeric `values` with probabilities.

### `kind = 'discrete'`

### `lower = None`

### `normalize = False`

### `probabilities = None`

### `upper = None`

### `values`

### `__init__(values, probabilities=None, normalize=False, lower=None, upper=None)`

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `Empirical`

Bases: `DiscreteDistribution`

Empirical distribution over observed numeric `samples`.

Each observation has equal probability; duplicate values increase their probability mass. Sampling draws uniformly with replacement from the observed sample and preserves integer/boolean dtypes.

### `kind = 'empirical'`

### `lower = None`

### `samples`

### `upper = None`

### `__init__(samples, lower=None, upper=None)`

## `Exponential`

Bases: `Distribution`

Exponential distribution with positive `scale` (mean).

### `kind = 'exponential'`

### `lower = None`

### `scale = 1.0`

### `upper = None`

### `__init__(scale=1.0, lower=None, upper=None)`

## `Gamma`

Bases: `Distribution`

Gamma distribution with positive `shape` and `scale`.

### `kind = 'gamma'`

### `lower = None`

### `scale = 1.0`

### `shape`

### `upper = None`

### `__init__(shape, scale=1.0, lower=None, upper=None)`

## `Geometric`

Bases: `DiscreteDistribution`

Geometric number of trials until first success (support 1, 2, ...).

### `kind = 'geometric'`

### `lower = None`

### `p`

### `upper = None`

### `__init__(p, lower=None, upper=None)`

## `Histogram`

Bases: `Distribution`

Piecewise-uniform quantile/histogram distribution for binned data.

Parameters are strictly increasing `bin_edges` (length `n + 1`) and non-negative `probabilities` (length `n`) summing to 1 (or normalized with a warning when `normalize=True`). Within each bin the distribution is uniform, so CDF and PPF are piecewise-linear and PDF is piecewise constant. Numeric truncation bounds are not supported.

### `bin_edges`

### `kind = 'histogram'`

### `lower = None`

### `normalize = False`

### `probabilities = None`

### `upper = None`

### `__init__(bin_edges, probabilities=None, normalize=False, lower=None, upper=None)`

### `cdf(x)`

Piecewise-linear cumulative distribution function.

### `mean()`

Expected value of the piecewise-uniform bin distribution.

### `pdf(x)`

Piecewise-constant probability density.

### `ppf(q)`

Piecewise-linear inverse cumulative distribution function.

### `sample(rng, size)`

Draw samples by choosing a bin and a uniform point inside it.

### `support()`

Return the effective support `(first_edge, last_edge)`.

### `variance()`

Variance of the piecewise-uniform bin distribution.

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Lognormal`

Bases: `Distribution`

Lognormal distribution where `log(X) ~ Normal(mu, sigma)`.

### `kind = 'lognormal'`

### `lower = None`

### `mu = 0.0`

### `sigma = 1.0`

### `upper = None`

### `__init__(mu=0.0, sigma=1.0, lower=None, upper=None)`

## `NegativeBinomial`

Bases: `DiscreteDistribution`

Negative binomial distribution with `n` successes and probability `p`.

### `kind = 'negative_binomial'`

### `lower = None`

### `n`

### `p`

### `upper = None`

### `__init__(n, p, lower=None, upper=None)`

## `Normal`

Bases: `Distribution`

Normal distribution with mean `mu` and positive `sigma`.

### `kind = 'normal'`

### `lower = None`

### `mu = 0.0`

### `sigma = 1.0`

### `upper = None`

### `__init__(mu=0.0, sigma=1.0, lower=None, upper=None)`

## `PERT`

Bases: `Distribution`

Modified PERT distribution on `[minimum, maximum]`.

Uses a scaled Beta distribution with `alpha = 1 + shape * (mode - minimum) / (maximum - minimum)` and `beta = 1 + shape * (maximum - mode) / (maximum - minimum)`. The conventional PERT shape parameter is 4.

### `kind = 'pert'`

### `lower = None`

### `maximum`

### `minimum`

### `mode`

### `shape = 4.0`

### `upper = None`

### `__init__(minimum, mode, maximum, shape=4.0, lower=None, upper=None)`

## `Poisson`

Bases: `DiscreteDistribution`

Poisson distribution with positive rate `lam`.

### `kind = 'poisson'`

### `lam`

### `lower = None`

### `upper = None`

### `__init__(lam, lower=None, upper=None)`

## `Triangular`

Bases: `Distribution`

Triangular distribution on `[left, right]` with mode `mode`.

### `kind = 'triangular'`

### `left`

### `lower = None`

### `mode`

### `right`

### `upper = None`

### `__init__(left, mode, right, lower=None, upper=None)`

## `Uniform`

Bases: `Distribution`

Continuous uniform distribution on `[low, high]`.

### `high = 1.0`

### `kind = 'uniform'`

### `low = 0.0`

### `lower = None`

### `upper = None`

### `__init__(low=0.0, high=1.0, lower=None, upper=None)`

## `UnknownDistributionError`

Bases: `ModelValidationError`

Raised when a model references an unsupported distribution.

## `Weibull`

Bases: `Distribution`

Weibull distribution with positive `shape` and `scale`.

### `kind = 'weibull'`

### `lower = None`

### `scale = 1.0`

### `shape`

### `upper = None`

### `__init__(shape, scale=1.0, lower=None, upper=None)`

## `_check_integer(kind, name, value, *, minimum)`

## `_check_positive(kind, name, value)`

## `_check_real(kind, name, value)`

## `_inferred_numeric_dtype(values)`

## `_json_friendly(value)`

## `_scalar_or_array(original, result)`

## `_validate_numeric_values(kind, name, values)`

## `_validate_probability_vector(kind, probabilities, length, normalize)`

## `available_distributions()`

Return the sorted names of registered distributions.

## `distribution_from_dict(data)`

Reconstruct a distribution from :meth:`Distribution.to_dict` output.

## `get_distribution(name, parameters=None, *, lower=None, upper=None)`

Create a validated distribution specification from a registry name.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registered distribution name (for example `"normal"` or `"pert"`). | *required* |
| `parameters` | `mapping of str to Any` | Distribution-specific parameters. | `None` |
| `lower` | `float` | Optional truncation bounds. | `None` |
| `upper` | `float` | Optional truncation bounds. | `None` |

Raises:

| Type | Description |
| --- | --- |
| `UnknownDistributionError` | If `name` is not registered. |
| `InvalidParameterError` | If parameters or truncation bounds are invalid. |

## `register_distribution(name, cls=None, *, replace=False)`

Register a distribution class (plugin hook placeholder).

Can be used as a decorator `@register_distribution("name")` or called as `register_distribution("name", MyDistribution)`. Full plugin discovery via entry points is planned for the v1.0 ecosystem milestone.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registry key used in serialized specifications. | *required* |
| `cls` | `type of Distribution` | Distribution class to register when not used as a decorator. | `None` |
| `replace` | `bool` | Allow replacing an existing registration. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `type of Distribution or callable` | Registered class, or a decorator when `cls` is omitted. |

Distribution fitting and goodness-of-fit diagnostics.

The fitting API is independent of plotting, CLI and UI layers:

- :func:`fit_distribution` fits one candidate distribution to sample data and returns a :class:`FitResult`.
- :func:`fit_distributions` fits a list of candidates, ranks the successful results by AIC (ascending) and returns a :class:`FitResults` collection with warnings for skipped candidates.
- :class:`FitResult` contains fitted parameters, standard errors (when available), log-likelihood, AIC/BIC, goodness-of-fit diagnostics (KS, Anderson-Darling and/or chi-square where applicable), warnings and a conversion helper to a model-ready :class:`skrisk.distributions.Distribution`.

Both MLE (default) and method-of-moments fitting are supported for the distributions where those estimators are available. Degenerate data (NaN, infinite, constant arrays, fewer than three observations) raise :class:`skrisk.exceptions.InvalidParameterError` with actionable messages. Monte Carlo Anderson-Darling p-values use a deterministic random generator seeded from `seed` (default 0) so repeated calls are reproducible.

Estimators are based on finite samples: with a few thousand synthetic observations, parameters are typically recovered within a few percent of the generating values (covered by explicit tolerances in the test suite).

## `DEFAULT_CANDIDATES = ('normal', 'lognormal', 'gamma', 'weibull', 'exponential')`

## `DISTRIBUTION_REGISTRY = MappingProxyType(_REGISTRY)`

## `FITTABLE_DISTRIBUTIONS = frozenset({'beta', 'binomial', 'exponential', 'gamma', 'geometric', 'lognormal', 'negative_binomial', 'normal', 'pert', 'poisson', 'triangular', 'uniform', 'weibull'})`

## `_DISCRETE_KINDS = frozenset({'binomial', 'geometric', 'negative_binomial', 'poisson'})`

## `__all__ = ['DEFAULT_CANDIDATES', 'FITTABLE_DISTRIBUTIONS', 'FitResult', 'FitResults', 'fit_distribution', 'fit_distributions']`

## `FitResult`

Result of fitting one candidate distribution.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `distribution` | `str` | Registered distribution kind (for example `"normal"`). |
| `parameters` | `dict` | Fitted parameters in names accepted by the distribution registry. |
| `standard_errors` | `dict or None` | Approximate standard errors for estimated parameters when available. |
| `log_likelihood` | `float` | Total log-likelihood of the observed sample under the fitted model. |
| `aic, bic` | `float` | Akaike and Bayesian information criteria (lower is better). |
| `n_observations` | `int` | Number of observations used in the fit. |
| `method` | `str` | Estimation method actually used (`"mle"` or `"moments"`). |
| `ks_statistic, ks_pvalue` | `float or None` | Kolmogorov-Smirnov test against the fitted continuous CDF. |
| `anderson_darling_statistic, anderson_darling_pvalue` | `float or None` | Anderson-Darling statistic and deterministic Monte Carlo p-value for continuous distributions. |
| `chi_square_statistic, chi_square_pvalue` | `float or None` | Pearson chi-square goodness-of-fit statistic and p-value where applicable (discrete counts always; binned quantiles for continuous data when sample size allows). |
| `chi_square_bins, chi_square_dof` | `int or None` | Number of bins/cells and degrees of freedom for the chi-square test. |
| `seed` | `int or None` | Seed controlling deterministic Monte Carlo p-values. |
| `warnings` | `tuple of str` | Fit-specific warnings (for example estimated discrete support or moment approximations). |

### `aic`

### `anderson_darling_pvalue = None`

### `anderson_darling_statistic = None`

### `bic`

### `chi_square_bins = None`

### `chi_square_dof = None`

### `chi_square_pvalue = None`

### `chi_square_statistic = None`

### `distribution`

### `ks_pvalue = None`

### `ks_statistic = None`

### `log_likelihood`

### `method`

### `n_observations`

### `parameters`

### `seed = None`

### `standard_errors`

### `warnings = ()`

### `__init__(distribution, parameters, standard_errors, log_likelihood, aic, bic, n_observations, method, ks_statistic=None, ks_pvalue=None, anderson_darling_statistic=None, anderson_darling_pvalue=None, chi_square_statistic=None, chi_square_pvalue=None, chi_square_bins=None, chi_square_dof=None, seed=None, warnings=())`

### `__post_init__()`

### `to_dict()`

Return a JSON-friendly dictionary representation.

### `to_distribution()`

Return the fitted distribution specification from the registry.

## `FitResults`

Bases: `list[FitResult]`

List-like collection of :class:`FitResult` sorted by AIC ascending.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `warnings` | `tuple of str` | Warnings for candidates that could not be fitted or were skipped. |

### `best`

Best result by AIC, or `None` when no candidate fit.

### `warnings = tuple(str(item) for item in warnings)`

### `__init__(results=(), *, warnings=())`

### `to_dict()`

Return a JSON-friendly dictionary with results and warnings.

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `UnknownDistributionError`

Bases: `ModelValidationError`

Raised when a model references an unsupported distribution.

## `_anderson_darling_statistic(data, spec)`

## `_candidate_kind(candidate)`

## `_continuous_goodness_of_fit(data, spec, *, n_mc_samples, seed, n_parameters)`

## `_discrete_goodness_of_fit(data, kind, spec, n_parameters)`

## `_estimate_count(kind, data, fixed)`

## `_fit_beta(data, method)`

## `_fit_binomial(data, method, fixed)`

## `_fit_exponential(data, method)`

## `_fit_gamma(data, method)`

## `_fit_geometric(data, method)`

## `_fit_lognormal(data, method)`

## `_fit_negative_binomial(data, method)`

## `_fit_normal(data, method)`

## `_fit_parameters(kind, data, method, fixed)`

## `_fit_pert(data, method)`

## `_fit_poisson(data, method)`

## `_fit_triangular(data, method)`

## `_fit_uniform(data, method)`

## `_fit_weibull(data, method)`

## `_jsonable(value)`

## `_numerical_standard_errors(kind, parameters, data, estimated_keys)`

## `_pad_support(low, high)`

Pad a bounded support minimally to keep boundary densities finite.

## `_resolve_candidate(candidate)`

## `_validate_fit_options(method, n_mc_samples, seed)`

## `_validate_samples(data, *, min_observations=3)`

## `fit_distribution(data, distribution, *, method='mle', fixed_parameters=None, n_mc_samples=199, seed=None)`

Fit one candidate distribution to sample data.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `data` | `iterable of float or numpy.ndarray` | One-dimensional observed sample (lists, arrays, pandas Series and other iterables are accepted). At least three finite, non-constant numeric observations are required. | *required* |
| `distribution` | `str, Distribution class or instance` | Distribution to fit (for example `"normal"` or `Normal`). | *required* |
| `method` | `('mle', 'moments')` | Estimation method. Distributions without an implementation for the requested method raise :class:`InvalidParameterError`. | `"mle"` |
| `fixed_parameters` | `mapping` | Fixed parameters; currently Binomial `n` is supported. | `None` |
| `n_mc_samples` | `int` | Number of Monte Carlo samples for deterministic Anderson-Darling p-values (set 0 to omit the p-value). | `199` |
| `seed` | `int` | Seed for Monte Carlo p-values (default 0 when omitted). | `None` |

Returns:

| Type | Description |
| --- | --- |
| `FitResult` | Structured fitted parameters, standard errors, information criteria and goodness-of-fit diagnostics. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If data are invalid, the distribution is not fittable for the requested method, or the fit fails. |
| `UnknownDistributionError` | If the candidate distribution is not registered. |

## `fit_distributions(data, candidates=None, *, method='mle', fixed_parameters=None, n_mc_samples=199, seed=None)`

Fit several candidate distributions and rank them by AIC.

Failed/incompatible candidates are skipped and recorded in `FitResults.warnings`; if no candidate can be fitted an :class:`InvalidParameterError` is raised. Results are sorted by ascending AIC (lower is better). `fixed_parameters` are forwarded only to the Binomial candidate (`n` is the only supported fixed parameter).

Parameters are estimates from finite samples; with a few thousand synthetic observations, parameters are typically recovered within a few percent of their generating values (tested with explicit tolerances).

## `get_distribution(name, parameters=None, *, lower=None, upper=None)`

Create a validated distribution specification from a registry name.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registered distribution name (for example `"normal"` or `"pert"`). | *required* |
| `parameters` | `mapping of str to Any` | Distribution-specific parameters. | `None` |
| `lower` | `float` | Optional truncation bounds. | `None` |
| `upper` | `float` | Optional truncation bounds. | `None` |

Raises:

| Type | Description |
| --- | --- |
| `UnknownDistributionError` | If `name` is not registered. |
| `InvalidParameterError` | If parameters or truncation bounds are invalid. |

## Operations and safe expressions

Serializable operation registry and built-in model operations.

Operations are registered callables referenced by stable string names in models and future YAML model files. Register a function with :func:`operation` (or :func:`register_operation`) and reference its name from :meth:`skrisk.model.Model.add_operation` or legacy :meth:`skrisk.base.RiskProject.add_operation`.

The registry entry (:class:`OperationSpec`) is callable, preserves the underlying function signature for validation, exposes explicit parameter metadata and serializes by name through :meth:`OperationSpec.to_dict` and :func:`operation_from_dict`.

## `OPERATION_REGISTRY = MappingProxyType(_REGISTRY)`

## `_REGISTRY = {}`

## `__all__ = ['OPERATION_REGISTRY', 'OperationSpec', 'abs', 'add', 'available_operations', 'ceil', 'beats_competing_bids', 'clip', 'competing_bids', 'divide', 'exp', 'floor', 'get_operation', 'irr', 'log', 'maximum', 'mean', 'minimum', 'multiply', 'negate', 'npv', 'operation', 'operation_from_dict', 'operation_name', 'operation_to_dict', 'power', 'register_operation', 'round', 'sqrt', 'subtract', 'sum', 'where']`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `OperationSpec`

Registered operation metadata and callable wrapper.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `name` | `str` | Stable registry name used in serialized models and expressions. |
| `function` | `callable` | Underlying Python callable. |
| `parameters` | `tuple of str` | Explicit parameter names used for documentation and mapping metadata. |
| `description` | `str` | Human-readable description of the operation. |

### `__name__`

### `__signature__`

### `__wrapped__`

### `description = ''`

### `function`

### `name`

### `parameters = ()`

### `__call__(*args, **kwargs)`

### `__init__(name, function, parameters=(), description='')`

### `__post_init__()`

### `from_dict(data)`

Resolve a serialized operation reference to its registry entry.

### `to_dict()`

Serialize the registry reference by its stable name.

### `to_reference()`

Return the operation name used in serialized model nodes.

## `UnknownOperationError`

Bases: `ModelValidationError`, `AttributeError`

Raised when a model or expression references an unknown operation.

## `_irr_scalar(cash_flows, *, guess, tol, max_iterations)`

## `_maybe_scalar(value)`

## `_normalize_parameters(function, parameters)`

## `_register_operation_impl(name, function, *, replace, description, parameters)`

## `abs(a)`

## `add(a, b)`

## `available_operations()`

Return sorted names of all registered operations.

## `beats_competing_bids(competing_bids, my_bid)`

Return whether `my_bid` beats the cheapest competing bid.

## `ceil(x)`

## `clip(x, lower, upper)`

## `competing_bids(param_competitors, num_competitors, base_bid, rng=None)`

Return one competing-bid array for a single simulation observation.

## `divide(a, b)`

## `exp(x)`

## `floor(x)`

## `get_operation(name)`

Return the registered :class:`OperationSpec` for `name`.

Raises:

| Type | Description |
| --- | --- |
| `UnknownOperationError` | If `name` is not a registered operation name. |

## `irr(cash_flows, guess=0.1, tol=1e-07, max_iterations=100)`

Internal rate of return solving `npv(rate, cash_flows) == 0`.

## `log(x, base=None)`

## `max(*values, **named)`

## `maximum(a, b)`

## `mean(*values, **named)`

## `min(*values, **named)`

## `minimum(a, b)`

## `multiply(a, b)`

## `negate(a)`

## `npv(rate, cash_flows)`

Net present value of periodic cash flows starting at period zero.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `rate` | `float or array` | Per-period discount rate(s); must be greater than `-1`. | *required* |
| `cash_flows` | `array - like` | Cash flows indexed by period along the last axis. A one-dimensional flow series may be combined with a scalar or array of rates; a two-dimensional array is treated as one flow series per simulation. | *required* |

## `operation(name=None, function=None, *, replace=False, description=None, parameters=None)`

Decorator registering a Python callable as a named operation.

Supported forms::

```
@operation
def total(a, b): ...

@operation("revenue")
def revenue(price, volume): ...

@operation(name="npv_helper", parameters=("rate", "cash_flows"))
def helper(...): ...
```

The original function is returned unchanged.

Returns:

| Type | Description |
| --- | --- |
| `callable` | Registered callable or decorator when used with arguments. |

## `operation_from_dict(data)`

Resolve a serialized operation reference to its registry entry.

## `operation_name(value)`

Return the registered name for a callable/spec/name, when available.

## `operation_to_dict(value)`

Serialize an operation reference as `{"name": "..."}`.

## `power(a, b)`

## `register_operation(name, function=None, *, replace=False, description=None, parameters=None)`

Register a callable under a stable operation name.

Can be used directly as `register_operation("name", fn)` or as a decorator `@register_operation("name")`. The decorated callable is returned unchanged.

Returns:

| Type | Description |
| --- | --- |
| `callable` | Registered callable or decorator when called without `function`. |

## `round(x, ndigits=0)`

## `sqrt(x)`

## `subtract(a, b)`

## `sum(*values, **named)`

## `where(condition, if_true, if_false)`

Safe AST-based expression DSL for model formulas.

Expressions support numeric arithmetic, comparisons, boolean logic, conditionals, whitelisted math/finance functions and references to model nodes. Expressions are parsed with :func:`ast.parse` and interpreted by a strict AST walker; Python `eval`/`exec` are never used. Attribute access, subscripts, imports, lambdas, comprehensions and calls to unwhitelisted functions are rejected during validation, before any node values are read or any expression is evaluated.

All operations are NumPy-aware and evaluate vectorized over simulation arrays by default. Conditional expressions use :func:`numpy.where`, and boolean connectives use logical array operations so scalar and array formulas share the same semantics. Expressions compose naturally with row-wise nodes because the engine supplies one scalar value per observation.

## `MAX_EXPRESSION_LENGTH = 4096`

## `OPERATION_REGISTRY = MappingProxyType(_REGISTRY)`

## `_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod, ast.Pow: operator.pow}`

## `_COMPARE_OPS = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}`

## `_CONSTANTS = {'pi': math.pi, 'e': math.e, 'tau': math.tau, 'inf': math.inf, 'nan': math.nan, 'true': True, 'false': False, 'none': None}`

## `_MAX_EXPRESSION_DEPTH = 100`

## `_SAFE_FUNCTIONS = {'abs': np.abs, 'sqrt': np.sqrt, 'exp': np.exp, 'expm1': np.expm1, 'log': _log, 'log1p': np.log1p, 'log10': np.log10, 'log2': np.log2, 'sin': np.sin, 'cos': np.cos, 'tan': np.tan, 'arcsin': np.arcsin, 'arccos': np.arccos, 'arctan': np.arctan, 'asin': np.arcsin, 'acos': np.arccos, 'atan': np.arctan, 'arctan2': np.arctan2, 'atan2': np.arctan2, 'sinh': np.sinh, 'cosh': np.cosh, 'tanh': np.tanh, 'floor': np.floor, 'ceil': np.ceil, 'trunc': np.trunc, 'round': _round, 'minimum': np.minimum, 'maximum': np.maximum, 'min': _min, 'max': _max, 'clip': _clip, 'clamp': _clip, 'where': _where, 'ifelse': _where, 'select': _where, 'isnan': np.isnan, 'isfinite': np.isfinite, 'isinf': np.isinf, 'sign': np.sign, 'power': np.power, 'pow': np.power, 'mod': np.mod, 'logical_and': np.logical_and, 'logical_or': np.logical_or, 'logical_not': np.logical_not, 'npv': npv, 'irr': irr}`

## `_UNARY_OPS = {ast.USub: operator.neg, ast.UAdd: operator.pos, ast.Not: np.logical_not}`

## `_UNSAFE_COMPARE_NAMES = {ast.Is: 'is', ast.IsNot: 'is not', ast.In: 'in', ast.NotIn: 'not in'}`

## `_UNSAFE_NODE_DESCRIPTIONS = {ast.Attribute: 'attribute access', ast.Subscript: 'subscript access', ast.Lambda: 'lambda expressions', ast.Import: 'imports', ast.ImportFrom: 'imports', ast.ListComp: 'list comprehensions', ast.DictComp: 'dict comprehensions', ast.SetComp: 'set comprehensions', ast.GeneratorExp: 'generator expressions', ast.List: 'list literals', ast.Tuple: 'tuple literals', ast.Dict: 'dict literals', ast.Set: 'set literals', ast.JoinedStr: 'f-strings', ast.FormattedValue: 'f-strings', ast.NamedExpr: 'assignment expressions', ast.Await: 'await expressions', ast.Yield: 'yield expressions', ast.YieldFrom: 'yield expressions', ast.Starred: 'starred expressions'}`

## `__all__ = ['Expression', 'ExpressionError', 'ExpressionSyntaxError', 'MAX_EXPRESSION_LENGTH', 'UnknownVariableError', 'UnsafeExpressionError', 'compile_expression', 'evaluate', 'evaluate_expression', 'expression_from_dict', 'parse_expression', 'validate_expression']`

## `evaluate = evaluate_expression`

## `parse_expression = compile_expression`

## `Expression`

Compiled, validated safe expression.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `str` | Expression source text. Node names are referenced directly by name. | *required* |

### `references = tuple(self._references)`

### `source = source`

### `variables`

Alias for :attr:`references` (referenced variable names).

### `__call__(**variables)`

### `__eq__(other)`

### `__getstate__()`

### `__hash__()`

### `__init__(source)`

### `__repr__()`

### `__setstate__(state)`

### `evaluate(variables=None, /, **kwargs)`

Evaluate the expression with node values in `variables`.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `variables` | `mapping of str to Any` | Node values keyed by reference name. Keyword arguments are merged on top of this mapping. List/tuple values are converted to NumPy arrays so formulas evaluate vectorized by default. | `None` |

### `from_dict(data)`

Compile an expression from a string or serialized mapping.

### `position_of(variable)`

Return the 1-based source position of a referenced variable.

### `to_dict()`

Serialize the expression source and referenced node names.

## `ExpressionError`

Bases: `ModelValidationError`

Base class for safe expression DSL errors.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `expression` | `str or None` | Source expression text that caused the error. |
| `position` | `int or None` | 1-based character position of the error in `expression` when known. |

### `expression = expression`

### `position = position`

### `__init__(message, *, expression=None, position=None)`

## `ExpressionSyntaxError`

Bases: `ExpressionError`

Raised when an expression cannot be parsed.

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `UnknownVariableError`

Bases: `ExpressionError`

Raised when an expression references a variable not supplied to it.

### `variable = variable`

### `__init__(message, *, expression=None, position=None, variable=None)`

## `UnsafeExpressionError`

Bases: `ExpressionError`

Raised when an expression uses disallowed syntax or functions.

## `_allowed_callables()`

## `_clip(x, lower, upper)`

## `_depth(node)`

## `_log(x, base=None)`

## `_logical_and(left, right)`

## `_logical_or(left, right)`

## `_logical_result(value)`

## `_max(*values)`

## `_maybe_scalar(value)`

## `_min(*values)`

## `_position(node, source)`

## `_position_from_line_column(source, lineno, col_offset)`

## `_round(x, ndigits=0)`

## `_where(condition, if_true, if_false)`

## `compile_expression(source)`

Parse and validate an expression, returning an :class:`Expression`.

## `evaluate_expression(source, variables=None, /, **kwargs)`

Compile (if needed) and evaluate a safe expression.

## `expression_from_dict(data)`

Compile an expression from its serialized representation.

## `get_operation(name)`

Return the registered :class:`OperationSpec` for `name`.

Raises:

| Type | Description |
| --- | --- |
| `UnknownOperationError` | If `name` is not a registered operation name. |

## `irr(cash_flows, guess=0.1, tol=1e-07, max_iterations=100)`

Internal rate of return solving `npv(rate, cash_flows) == 0`.

## `npv(rate, cash_flows)`

Net present value of periodic cash flows starting at period zero.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `rate` | `float or array` | Per-period discount rate(s); must be greater than `-1`. | *required* |
| `cash_flows` | `array - like` | Cash flows indexed by period along the last axis. A one-dimensional flow series may be combined with a scalar or array of rates; a two-dimensional array is treated as one flow series per simulation. | *required* |

## `validate_expression(source)`

Parse and validate an expression without evaluating it.

## Correlations, sampling and random streams

Correlated-input sampling with Gaussian copulas and Iman-Conover ranks.

The target correlation matrix is interpreted as target **Spearman rank correlations** between stochastic nodes. Continuous marginal distributions are sampled with a Gaussian copula: correlated latent standard normals are transformed through their marginal inverse CDFs (probability integral transform). Discrete or otherwise non-invertible marginals use an Iman-Conover-style rank adjustment: independent marginal samples are reordered according to the ranks of the same correlated latent normal scores, preserving the sampled marginal values (and therefore their distribution) exactly.

For a bivariate normal latent correlation `rho` the expected Spearman correlation is `(6 / pi) * arcsin(rho / 2)`; target Spearman correlations are therefore converted elementwise to latent Pearson correlations with `rho = 2 * sin(pi * target / 6)` before factorization. Finite samples, discrete ties and non-normal marginals can make achieved Pearson correlations differ from the Spearman targets; achieved rank correlations are reported in :attr:`skrisk.results.SimulationResult.correlation_diagnostics`.

Joint streams are derived from the model seed and the ordered group node names with domain separation from independent node streams, and fixed-size blocks make correlated sampling deterministic, prefix-stable and independent of simulation chunk sizes and unrelated nodes.

## `STREAM_BLOCK_SIZE = 1024`

## `_LEGACY_DISCRETE = frozenset({'binomial', 'geometric', 'negative_binomial', 'poisson', 'zipf'})`

## `__all__ = ['CorrelationGroupSampler', 'correlation_diagnostics', 'latent_correlation_from_spearman', 'spearman_correlation_matrix', 'validate_correlation_matrix']`

## `CorrelationGroupSampler`

Sample a correlated group with blockwise deterministic joint streams.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed used to derive the group's joint stream. | *required* |
| `node_names` | `sequence of str` | Ordered node names corresponding to rows/columns of `target_matrix`. | *required* |
| `target_matrix` | `array - like` | Target Spearman rank-correlation matrix. | *required* |
| `distributions` | `mapping` | Mapping `node_name -> (distribution, parameters)` with normalized distribution specs (legacy generator name or `Distribution` object). | *required* |
| `streams` | `mapping` | Mapping `node_name -> DistributionStream` for independent marginal draws used by Iman-Conover rank adjustment. | *required* |
| `block_size` | `int` | Internal fixed block size for chunk- and prefix-invariant sampling. | `STREAM_BLOCK_SIZE` |

### `block_size = int(block_size)`

### `factor = _correlation_factor(self.latent_correlation)`

### `latent_correlation = latent_correlation_from_spearman(self.target_matrix)`

### `method = 'gaussian_copula'`

### `node_names = names`

### `seed = seed`

### `target_matrix = validate_correlation_matrix(target_matrix)`

### `variables = {}`

### `__init__(seed, node_names, target_matrix, distributions, streams, *, block_size=STREAM_BLOCK_SIZE)`

### `sample(name, start, stop)`

Return samples for one correlated node in `[start, stop)`.

### `sample_chunk(start, stop)`

Return chunk samples for every correlated node in `[start, stop)`.

## `DiscreteDistribution`

Bases: `Distribution`

Base class for discrete/categorical distributions.

Numeric truncation bounds are not supported for discrete distributions; constructing one with `lower`/`upper` raises :class:`InvalidParameterError`.

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `DistributionStream`

Sequential reader of fixed deterministic stream blocks for one node.

The stream caches only the current block, so requesting arbitrary `[start, stop)` slices produces values identical to reading the whole stream while keeping working memory bounded by the block and slice size.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |
| `distribution` | `str` | Name of a `numpy.random.Generator` distribution method. | *required* |
| `parameters` | `mapping of str to Any` | Distribution parameters (without `size`). | *required* |
| `block_size` | `int` | Number of observations per deterministic stream block. | `STREAM_BLOCK_SIZE` |

### `block_size = int(block_size)`

### `distribution = distribution`

### `node_name = node_name`

### `parameters = dict(parameters)`

### `seed = seed`

### `__init__(seed, node_name, distribution, parameters, *, block_size=STREAM_BLOCK_SIZE)`

### `sample(start, stop)`

Sample observations for absolute indices `[start, stop)`.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `start` | `int` | Inclusive start index (non-negative). | *required* |
| `stop` | `int` | Exclusive stop index (\>= `start`). | *required* |

Returns:

| Type | Description |
| --- | --- |
| `ndarray` | One-dimensional array of length `stop - start`. |

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `_CorrelationVariable`

### `method`

### `name = name`

### `ppf = ppf`

### `stream = stream`

### `__init__(name, stream, ppf)`

## `_build_correlation_variable(name, distribution, parameters, stream)`

## `_correlation_factor(correlation)`

## `_json_float(value)`

## `_legacy_parameters(name, parameters)`

## `_legacy_scipy_distribution(name, parameters)`

Map a legacy NumPy Generator distribution to a frozen SciPy reference.

## `_nearest_correlation(matrix)`

Return a positive-semidefinite correlation matrix close to `matrix`.

## `available_distributions()`

Return the sorted names of registered distributions.

## `correlation_diagnostics(nodes, target_matrix, values, *, method=None)`

Compare target and achieved Spearman correlations for a group.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `sequence of str` | Ordered node names matching `target_matrix`. | *required* |
| `target_matrix` | `array - like` | Target Spearman rank-correlation matrix. | *required* |
| `values` | `mapping` | Simulated arrays keyed by node name. | *required* |
| `method` | `str` | Sampling method label recorded in the diagnostics. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | JSON-friendly mapping with `nodes`, `method`, `target_type`, `target`, `achieved` and `max_abs_error` entries. |

## `correlation_rng(seed, node_names, *, block_index=0)`

Return the deterministic generator for one correlation group block.

## `get_distribution(name, parameters=None, *, lower=None, upper=None)`

Create a validated distribution specification from a registry name.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registered distribution name (for example `"normal"` or `"pert"`). | *required* |
| `parameters` | `mapping of str to Any` | Distribution-specific parameters. | `None` |
| `lower` | `float` | Optional truncation bounds. | `None` |
| `upper` | `float` | Optional truncation bounds. | `None` |

Raises:

| Type | Description |
| --- | --- |
| `UnknownDistributionError` | If `name` is not registered. |
| `InvalidParameterError` | If parameters or truncation bounds are invalid. |

## `latent_correlation_from_spearman(target)`

Convert a target Spearman matrix into a latent Gaussian correlation.

Uses the bivariate normal relation `spearman = (6 / pi) * arcsin(latent / 2)`, inverted elementwise with `latent = 2 * sin(pi * spearman / 6)`. If the elementwise transform introduces a negative eigenvalue due to finite precision or an unusual positive-semidefinite target, the result is projected back to the nearest correlation matrix.

## `spearman_correlation_matrix(values)`

Compute a pairwise Spearman rank-correlation matrix.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `values` | `mapping of str to array, sequence of arrays, or 2-D array` | Samples to compare. With a mapping, insertion order determines row and column order. With a 2-D array, columns are variables and rows are observations. | *required* |

## `validate_correlation_matrix(matrix, *, tolerance=1e-08)`

Validate and return a target correlation matrix as float array.

The matrix must be numeric, square (at least two nodes), finite, symmetric, have a unit diagonal, entries within `[-1, 1]` and be positive semidefinite. Singular positive-semidefinite matrices (for example perfect correlation `[[1, 1], [1, 1]]`) are accepted.

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | With an actionable explanation when a constraint is violated. |

Variance-reduction sampling strategies for Monte Carlo simulation.

The sampler abstraction supports:

- `monte_carlo` (default): pseudo-random draws from the fixed per-node deterministic streams, preserving the original RNG scheme exactly;
- `latin_hypercube` (LHS): one randomly jittered draw per marginal stratum per stochastic node;
- `sobol`: randomized quasi-Monte Carlo points from a scrambled Sobol sequence;
- `halton`: randomized quasi-Monte Carlo points from a scrambled Halton sequence.

LHS and QMC sampling work by transforming low-discrepancy uniform variates through each marginal inverse CDF. Uniform matrices are generated once for the requested simulation size and then sliced by the simulation engine, so results are identical for every `chunk_size`. LHS uses node-name-derived streams, keeping nodes independent and declaration-order invariant; QMC uses a deterministic dimension ordering and therefore depends on the set of stochastic nodes. Correlated groups retain their Gaussian-copula / Iman-Conover joint dependence construction using the selected sampler for their underlying uniform or marginal draws.

## `SAMPLING_METHODS = ('monte_carlo', 'latin_hypercube', 'sobol', 'halton')`

## `_QMC_METHODS = frozenset({'sobol', 'halton'})`

## `_SAMPLING_ALIASES = {'monte_carlo': 'monte_carlo', 'montecarlo': 'monte_carlo', 'monte_carlo_sampling': 'monte_carlo', 'mc': 'monte_carlo', 'iid': 'monte_carlo', 'random': 'monte_carlo', 'pseudo_random': 'monte_carlo', 'prng': 'monte_carlo', 'latin_hypercube': 'latin_hypercube', 'latin_hypercube_sampling': 'latin_hypercube', 'latin_hypercube_sampler': 'latin_hypercube', 'latinhypercube': 'latin_hypercube', 'lhs': 'latin_hypercube', 'sobol': 'sobol', 'scrambled_sobol': 'sobol', 'randomized_sobol': 'sobol', 'qmc_sobol': 'sobol', 'qmc': 'sobol', 'rqmc': 'sobol', 'randomized_qmc': 'sobol', 'halton': 'halton', 'scrambled_halton': 'halton', 'randomized_halton': 'halton', 'qmc_halton': 'halton'}`

## `__all__ = ['SAMPLING_METHODS', 'Sampler', 'create_sampler', 'get_sampler', 'inverse_cdf_transform', 'list_sampling_methods', 'normalize_sampling_method', 'normalize_sampler']`

## `create_sampler = get_sampler`

## `Categorical`

Bases: `DiscreteDistribution`

Categorical distribution over arbitrary hashable `labels`.

The label order given at construction defines the order used by :meth:`cdf` and :meth:`ppf`; probabilities are normalized with a warning when `normalize=True`.

### `kind = 'categorical'`

### `labels`

### `lower = None`

### `normalize = False`

### `probabilities = None`

### `upper = None`

### `__init__(labels, probabilities=None, normalize=False, lower=None, upper=None)`

### `cdf(value)`

Cumulative probability using the configured label order.

### `mean()`

Expected value (requires numeric labels).

### `pdf(value)`

Probability mass at one label or an array/list of labels.

### `ppf(q)`

Return the label at the quantile `q` in configured label order.

### `sample(rng, size)`

Draw categorical labels using `rng`.

### `support()`

Return the tuple of categorical labels.

### `variance()`

Variance (requires numeric labels).

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `DistributionStream`

Sequential reader of fixed deterministic stream blocks for one node.

The stream caches only the current block, so requesting arbitrary `[start, stop)` slices produces values identical to reading the whole stream while keeping working memory bounded by the block and slice size.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |
| `distribution` | `str` | Name of a `numpy.random.Generator` distribution method. | *required* |
| `parameters` | `mapping of str to Any` | Distribution parameters (without `size`). | *required* |
| `block_size` | `int` | Number of observations per deterministic stream block. | `STREAM_BLOCK_SIZE` |

### `block_size = int(block_size)`

### `distribution = distribution`

### `node_name = node_name`

### `parameters = dict(parameters)`

### `seed = seed`

### `__init__(seed, node_name, distribution, parameters, *, block_size=STREAM_BLOCK_SIZE)`

### `sample(start, stop)`

Sample observations for absolute indices `[start, stop)`.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `start` | `int` | Inclusive start index (non-negative). | *required* |
| `stop` | `int` | Exclusive stop index (\>= `start`). | *required* |

Returns:

| Type | Description |
| --- | --- |
| `ndarray` | One-dimensional array of length `stop - start`. |

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Sampler`

Configuration for a simulation sampling strategy.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `method` | `str` | Canonical method or alias: `monte_carlo` (`mc`), `latin_hypercube` (`lhs`), `sobol` (scrambled QMC) or `halton` (scrambled QMC). | `"monte_carlo"` |
| `scramble` | `bool` | Whether randomized QMC methods use Owen scrambling. Ignored for Monte Carlo and Latin Hypercube sampling. | `True` |

### `is_monte_carlo`

Whether this is plain Monte Carlo sampling.

### `is_qmc`

Whether this is a randomized quasi-Monte Carlo method.

### `method = 'monte_carlo'`

### `randomized`

Whether the method uses randomized sampling.

### `sample = sample_unit_hypercube`

### `scramble = True`

### `__init__(method='monte_carlo', scramble=True)`

### `__post_init__()`

### `sample_uniforms(node_names, nsim, seed, *, identifier='')`

Generate uniform draws keyed by stochastic node name.

Monte Carlo and LHS streams are derived independently per node so edits or declaration reordering of unrelated nodes do not change a node's draws. Joint QMC sequences use node names sorted lexicographically as their deterministic coordinate order.

### `sample_unit_hypercube(dimensions, nsim, seed, *, identifier='')`

Return an `(nsim, dimensions)` matrix of uniform variates.

The generation is deterministic for a fixed seed, method, identifier and size, and independent of simulation chunk sizes. Sobol sequences are generated at the next power-of-two length and sliced to `nsim`, avoiding unbalanced-sequence warnings while preserving reproducibility.

### `to_dict()`

Return a JSON-friendly sampling configuration mapping.

## `_build_correlation_variable(name, distribution, parameters, stream)`

## `_correlation_factor(correlation)`

## `_degenerate_legacy_value(distribution, parameters)`

## `_legacy_parameters(name, parameters)`

## `_legacy_scipy_reference(name, parameters)`

Map a legacy NumPy Generator distribution to a SciPy reference.

Returns `(frozen_distribution, is_discrete)`. `(None, False)` is returned when no inverse-CDF reference exists.

## `_normalize_distribution_spec(distribution, parameters)`

## `available_distributions()`

Return the sorted names of registered distributions.

## `get_distribution(name, parameters=None, *, lower=None, upper=None)`

Create a validated distribution specification from a registry name.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registered distribution name (for example `"normal"` or `"pert"`). | *required* |
| `parameters` | `mapping of str to Any` | Distribution-specific parameters. | `None` |
| `lower` | `float` | Optional truncation bounds. | `None` |
| `upper` | `float` | Optional truncation bounds. | `None` |

Raises:

| Type | Description |
| --- | --- |
| `UnknownDistributionError` | If `name` is not registered. |
| `InvalidParameterError` | If parameters or truncation bounds are invalid. |

## `get_sampler(method='monte_carlo', *, scramble=True)`

Return a configured :class:`Sampler` for `method`.

## `inverse_cdf_transform(distribution, parameters, uniforms, *, context='distribution')`

Transform uniform variates through a marginal inverse CDF.

Supports every `Distribution` object (including categorical, discrete, empirical, histogram and truncated distributions) and legacy NumPy `Generator` distribution names via equivalent SciPy distributions.

## `latent_correlation_from_spearman(target)`

Convert a target Spearman matrix into a latent Gaussian correlation.

Uses the bivariate normal relation `spearman = (6 / pi) * arcsin(latent / 2)`, inverted elementwise with `latent = 2 * sin(pi * spearman / 6)`. If the elementwise transform introduces a negative eigenvalue due to finite precision or an unusual positive-semidefinite target, the result is projected back to the nearest correlation matrix.

## `list_sampling_methods()`

Return the canonical sampling method names.

## `normalize_sampler(value=None)`

Normalize `None`, a method string or a mapping into a :class:`Sampler`.

## `normalize_sampling_method(method)`

Return the canonical sampling method name for a string or alias.

## `sample_correlated_group(sampler, seed, node_names, target_matrix, distributions, nsim, *, streams=None)`

Sample one correlated group using LHS/QMC base draws.

Continuous marginals use a Gaussian copula on low-discrepancy latent normal scores; discrete or non-invertible marginals use Iman-Conover rank assignment of low-discrepancy marginal draws. Block/chunk consistency is preserved by generating the full requested sample once.

## `sample_distribution_nodes(sampler, seed, distributions, nsim, *, correlations=(), streams=None)`

Generate complete samples for every distribution node using `sampler`.

`distributions` maps node names to normalized `(distribution, parameters)` pairs. Correlated groups are handled as joint low-discrepancy blocks; all other nodes receive independent per-node draws.

## `sampling_rng(seed, method, identifier='')`

Return a deterministic generator for a sampling strategy stream.

The generator is reproducible for a fixed seed, method and identifier and independent of unrelated model nodes or other sampling streams.

## `validate_correlation_matrix(matrix, *, tolerance=1e-08)`

Validate and return a target correlation matrix as float array.

The matrix must be numeric, square (at least two nodes), finite, symmetric, have a unit diagonal, entries within `[-1, 1]` and be positive semidefinite. Singular positive-semidefinite matrices (for example perfect correlation `[[1, 1], [1, 1]]`) are accepted.

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | With an actionable explanation when a constraint is violated. |

Deterministic per-node random number streams.

The stream layout is versioned (`RNG_SCHEME_VERSION`) and stable across model edits that do not touch the node itself: each stochastic node's seed is derived from the model seed and the node name with domain-separated hashing, independent of declaration order or other nodes. Observations are generated in fixed-size stream blocks whose seeds depend only on the node stream and the absolute block index, so results do not depend on requested simulation chunk sizes or on how many observations are requested at a time.

## `RNG_SCHEME_VERSION = '1'`

## `STREAM_BLOCK_SIZE = 1024`

## `_BLOCK_PREFIX = b'\x00block\x00'`

## `_CORRELATION_PREFIX = b'\x00correlation\x00'`

## `_HASH_DOMAIN = b'scikit-risk/rng'`

## `_NODE_PREFIX = b'\x00node\x00'`

## `_ROW_PREFIX = b'\x00row\x00'`

## `_SAMPLING_PREFIX = b'\x00sampling\x00'`

## `_SEED_PREFIX = b'\x00seed\x00'`

## `__all__ = ['RNG_SCHEME_VERSION', 'STREAM_BLOCK_SIZE', 'DistributionStream', 'RowRNGStream', 'correlation_rng', 'correlation_seed_words', 'node_rng', 'node_seed_hex', 'node_seed_sequence', 'node_seed_words', 'observation_rng', 'sample_distribution', 'sampling_rng', 'sampling_seed_words', 'seed_fingerprint', 'validate_seed']`

## `DistributionStream`

Sequential reader of fixed deterministic stream blocks for one node.

The stream caches only the current block, so requesting arbitrary `[start, stop)` slices produces values identical to reading the whole stream while keeping working memory bounded by the block and slice size.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |
| `distribution` | `str` | Name of a `numpy.random.Generator` distribution method. | *required* |
| `parameters` | `mapping of str to Any` | Distribution parameters (without `size`). | *required* |
| `block_size` | `int` | Number of observations per deterministic stream block. | `STREAM_BLOCK_SIZE` |

### `block_size = int(block_size)`

### `distribution = distribution`

### `node_name = node_name`

### `parameters = dict(parameters)`

### `seed = seed`

### `__init__(seed, node_name, distribution, parameters, *, block_size=STREAM_BLOCK_SIZE)`

### `sample(start, stop)`

Sample observations for absolute indices `[start, stop)`.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `start` | `int` | Inclusive start index (non-negative). | *required* |
| `stop` | `int` | Exclusive stop index (\>= `start`). | *required* |

Returns:

| Type | Description |
| --- | --- |
| `ndarray` | One-dimensional array of length `stop - start`. |

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `RowRNGStream`

Deterministic per-observation RNG generator for a row-wise node.

Each observation index receives an independent generator derived from the node stream and the absolute observation index, so row-wise stochastic callables remain reproducible across runs, chunk sizes and simulation lengths without sharing mutable RNG state.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |

### `node_name = node_name`

### `__init__(seed, node_name)`

### `rng(observation_index)`

Return the deterministic generator for `observation_index`.

## `_rng_from_node_words(words, prefix, index)`

## `_seed_material(seed)`

## `correlation_rng(seed, node_names, *, block_index=0)`

Return the deterministic generator for one correlation group block.

## `correlation_seed_words(seed, node_names)`

Derive stable 32-bit seed words for a correlated-node group stream.

The joint stream identity depends on the model seed and the ordered tuple of correlated node names, with domain separation from independent node, block and row-wise streams. Adding or editing unrelated nodes therefore does not change the joint stream.

## `node_rng(seed, node_name, *, block_index=0)`

Return the generator for a node's fixed-size stream block.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |
| `block_index` | `int` | Absolute block index in the node stream (must be non-negative). | `0` |

Returns:

| Type | Description |
| --- | --- |
| `Generator` | Generator seeded deterministically for this node and block. |

## `node_seed_hex(seed, node_name)`

Return the derived node seed words as a hexadecimal string.

## `node_seed_sequence(seed, node_name)`

Return the `SeedSequence` for a node stream.

## `node_seed_words(seed, node_name)`

Derive stable 32-bit seed words for a node from `seed` and its name.

The derivation uses BLAKE2b with domain separation including the RNG scheme version. It does not depend on node declaration order or other nodes.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier (typically the model node name). | *required* |

Returns:

| Type | Description |
| --- | --- |
| `list of int` | Eight unsigned 32-bit words suitable for a `SeedSequence`. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the seed or node name is invalid. |

## `observation_rng(seed, node_name, observation_index)`

Return a deterministic per-observation generator for a node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |
| `observation_index` | `int` | Zero-based absolute observation index. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `Generator` | Generator for the requested node observation. |

## `sample_distribution(seed, node_name, distribution, parameters, nsim, *, chunk_size=None)`

Sample a distribution node using fixed deterministic stream blocks.

Each block is generated from its own block generator seeded from the node stream and absolute block index, and a full block is drawn before slicing. Consequently the returned array is a prefix-stable, chunk-size-independent sequence: requesting a different `nsim` or `chunk_size` does not change the first observations.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Model seed. | *required* |
| `node_name` | `str` | Stable node identifier. | *required* |
| `distribution` | `str` | Name of a `numpy.random.Generator` distribution method. | *required* |
| `parameters` | `mapping of str to Any` | Distribution parameters (without `size`). | *required* |
| `nsim` | `int` | Number of observations to return. | *required* |
| `chunk_size` | `int` | Optional chunk-size hint validated for forward compatibility. Stream block generation ensures results are independent of this value. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ndarray` | Sampled values with length `nsim`. |

## `sampling_rng(seed, method, identifier='')`

Return a deterministic generator for a sampling strategy stream.

The generator is reproducible for a fixed seed, method and identifier and independent of unrelated model nodes or other sampling streams.

## `sampling_seed_words(seed, method, identifier='')`

Derive stable 32-bit seed words for a sampling strategy stream.

The stream identity is domain-separated from independent distribution, correlation-group and row-wise streams. `identifier` optionally scopes the stream to a particular group or purpose so different sampling plans never share random material.

## `seed_fingerprint(seed)`

Return a stable hexadecimal fingerprint of the seed material.

## `validate_seed(seed)`

Validate that `seed` is a supported deterministic seed type.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed value to validate. | *required* |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the seed type is unsupported. |

## Summary analytics and risk metrics

Summary statistics with Monte Carlo uncertainty and convergence diagnostics.

The summary API is available from :meth:`skrisk.results.SimulationResult.summary` and produces JSON/DataFrame-friendly :class:`SummaryResult` objects.

**Conventions**

- Numeric finite values are used for moment, quantile and uncertainty calculations; NaN/infinite values are excluded from the valid count and included in the missing count.
- `std` is the sample standard deviation (`ddof=1` when at least two observations exist).
- `skewness` and `kurtosis` use the biased moment estimators from :func:`scipy.stats.skew` and :func:`scipy.stats.kurtosis` (Fisher excess kurtosis). They are omitted for boolean nodes.
- Boolean nodes report `mean` as the proportion of `True` values, retain boolean estimates for min/max/median/percentiles and omit continuous-only skewness/kurtosis. Categorical/object nodes report valid counts and category frequencies only.
- The target correlation matrix in models does not affect these conventions; Monte Carlo uncertainty assumes observations are exchangeable (i.i.d. or weakly dependent). Batch-means CIs capture serial dependence in chunks; for correlated inputs or complex models treat intervals as approximate.

**Uncertainty methods**

- `"batch_means"` (default, fully deterministic): split the valid sample into `n_batches` contiguous batches, compute batch means/quantiles, and use the batch standard error with a Student-t critical value. Batch means also drive convergence diagnostics and effective sample size.
- `"bootstrap"`: deterministic non-parametric bootstrap with a seed derived from `seed` and the node name; percentile confidence intervals are reported for means and quantiles. Batch means are still computed for convergence diagnostics and effective sample size.

## `DEFAULT_PERCENTILES = (0.05, 0.25, 0.5, 0.75, 0.95)`

## `_DEFAULT_CONVERGENCE_TOLERANCE = 0.1`

## `_VALID_TAILS = {'upper': 'upper', 'right': 'upper', 'high': 'upper', 'lower': 'lower', 'left': 'lower', 'low': 'lower'}`

## `__all__ = ['ConvergenceDiagnostics', 'DEFAULT_PERCENTILES', 'NodeRiskMetrics', 'NodeSummary', 'QuantileUncertainty', 'RiskMetricsResult', 'StoplightBand', 'StoplightResult', 'SummaryResult', 'conditional_value_at_risk', 'cvar', 'empirical_cdf', 'empirical_percentile', 'exceedance_probability', 'expected_shortfall', 'probability_of_positive_profit', 'probability_of_profit', 'probability_of_target', 'risk_metrics', 'stoplight_table', 'summarize_result', 'value_at_risk', 'var']`

## `cvar = conditional_value_at_risk`

## `probability_of_positive_profit = probability_of_profit`

## `var = value_at_risk`

## `ConvergenceDiagnostics`

Running-mean, batch-means and convergence diagnostics for a node.

### `batch_means`

### `batch_size`

### `ci_half_width`

### `converged`

### `effective_sample_size`

### `mean_std_error`

### `method`

### `n_batches`

### `n_valid`

### `relative_ci_half_width`

### `running_mean`

### `split_half_difference = None`

### `tolerance`

### `warnings = ()`

### `__getitem__(key)`

### `__init__(method, n_valid, n_batches, batch_size, batch_means, running_mean, mean_std_error, ci_half_width, relative_ci_half_width, effective_sample_size, converged, tolerance, split_half_difference=None, warnings=())`

### `get(key, default=None)`

### `to_dict()`

## `DataFrameProxy`

Explicit pandas accessors for result objects with `to_dataframe()`.

Result wrapper classes expose their tabular view through explicit properties rather than dynamic attribute forwarding. This keeps the public surface inspectable and typed while preserving common read-only access such as `result.loc[...]` and `result.columns`.

### `at`

Pandas `.at` indexer for the DataFrame view.

### `axes`

Axes of the DataFrame view.

### `columns`

Column labels of the DataFrame view.

### `dtypes`

Column dtypes of the DataFrame view.

### `empty`

Whether the DataFrame view contains no rows or columns.

### `iat`

Pandas `.iat` indexer for the DataFrame view.

### `iloc`

Pandas `.iloc` indexer for the DataFrame view.

### `index`

Row labels of the DataFrame view.

### `loc`

Pandas `.loc` indexer for the DataFrame view.

### `ndim`

Number of dimensions of the DataFrame view.

### `shape`

Shape of the DataFrame view.

### `size`

Number of elements in the DataFrame view.

### `describe(*args, **kwargs)`

Return pandas summary statistics for the DataFrame view.

### `head(n=5)`

Return the first `n` rows of the DataFrame view.

### `tail(n=5)`

Return the last `n` rows of the DataFrame view.

### `to_dataframe()`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `NodeRiskMetrics`

Risk metrics for one simulation node.

### `confidence_levels`

### `cvar`

### `description`

### `expected_shortfall = cvar_at`

### `kind`

### `label`

### `mean`

### `metadata`

### `missing_count`

### `name`

### `node_type`

### `std`

### `tail`

### `unit`

### `valid_count`

### `value_at_risk = var_at`

### `var`

### `warnings = ()`

### `__contains__(key)`

### `__getitem__(key)`

### `__init__(name, label, node_type, description, unit, kind, tail, confidence_levels, valid_count, missing_count, mean, std, var, cvar, metadata, warnings=())`

### `cvar_at(confidence_level)`

Return CVaR/expected shortfall for a configured confidence level.

### `get(key, default=None)`

### `to_dict()`

### `var_at(confidence_level)`

Return VaR for a configured confidence level.

## `NodeSummary`

Summary statistics and diagnostics for one simulation node.

### `batch_means`

Batch means from convergence diagnostics.

### `batch_size`

Approximate batch size used for diagnostics.

### `ci_lower`

Alias for :attr:`mean_ci_lower`.

### `ci_upper`

Alias for :attr:`mean_ci_upper`.

### `converged`

Whether convergence diagnostics consider the run sufficient.

### `convergence`

### `count`

### `counts = None`

### `effective_sample_size`

### `ess`

Alias for :attr:`effective_sample_size`.

### `kind`

### `kurtosis`

### `max`

### `mean`

### `mean_ci_lower`

### `mean_ci_upper`

### `mean_std_error`

### `median`

### `median_ci_lower`

### `median_ci_upper`

### `median_std_error`

### `min`

### `missing_count`

### `n_batches`

Number of batches used for diagnostics.

### `n_valid`

Alias for :attr:`valid_count`.

### `name`

### `node_type`

### `percentile = quantile`

### `percentiles`

### `quantile_ci_lower`

### `quantile_ci_upper`

### `quantile_std_error`

### `quantile_uncertainty`

### `quantiles_labels`

Labels of the configured percentile columns.

### `relative_ci_half_width`

Mean CI half-width relative to node scale.

### `running_mean`

Running mean history from convergence diagnostics.

### `skewness`

### `std`

### `std_error`

Alias for :attr:`mean_std_error`.

### `valid_count`

### `warnings = ()`

### `__contains__(key)`

### `__getitem__(key)`

### `__init__(name, node_type, kind, count, valid_count, missing_count, mean, std, min, max, median, percentiles, skewness, kurtosis, mean_std_error, mean_ci_lower, mean_ci_upper, effective_sample_size, quantile_uncertainty, convergence, counts=None, warnings=())`

### `get(key, default=None)`

### `items()`

### `keys()`

### `quantile(q)`

Return the estimated quantile for `q` in `[0, 1]`.

### `row(percentile_labels)`

### `to_dict()`

## `QuantileUncertainty`

Estimated quantile with its Monte Carlo uncertainty.

### `ci_lower`

### `ci_upper`

### `estimate`

### `label`

### `quantile`

### `std_error`

### `__getitem__(key)`

### `__init__(quantile, label, estimate, std_error, ci_lower, ci_upper)`

### `get(key, default=None)`

### `to_dict()`

## `RiskMetricsResult`

Bases: `DataFrameProxy`, `Mapping[str, NodeRiskMetrics]`

Structured multi-node risk metrics table.

### `confidence_levels`

### `config = dict(config or {})`

### `dataframe`

### `labels`

### `metadata = dict(metadata or {})`

### `nodes`

### `table = dataframe`

### `tail`

### `units`

### `__getitem__(key)`

### `__init__(nodes, metrics, *, config=None, metadata=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `to_dataframe()`

### `to_df()`

### `to_dict(*, orient=None)`

### `to_frame()`

### `to_json(*, orient=None, **kwargs)`

### `to_records()`

## `StoplightBand`

One probability band in a stoplight threshold table.

### `band`

### `count`

### `description`

### `label`

### `lower`

### `lower_threshold`

### `node`

### `node_type`

### `percentage`

### `probability`

### `tail`

### `unit`

### `upper`

### `upper_threshold`

### `valid_count`

### `__getitem__(key)`

### `__init__(node, label, node_type, description, unit, tail, band, lower, upper, probability, percentage, count, valid_count)`

### `to_dict()`

## `StoplightResult`

Bases: `DataFrameProxy`, `Mapping[str, tuple[StoplightBand, ...]]`

Stoplight threshold probability table for one or more nodes.

### `config = dict(config or {})`

### `dataframe`

### `metadata = dict(metadata or {})`

### `nodes`

### `table = dataframe`

### `__getitem__(key)`

### `__init__(nodes, bands, *, config=None, metadata=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `to_dataframe()`

### `to_df()`

### `to_dict(*, orient=None)`

### `to_frame()`

### `to_json(*, orient=None, **kwargs)`

### `to_records()`

## `SummaryResult`

Bases: `DataFrameProxy`, `Mapping[str, NodeSummary]`

Structured collection of :class:`NodeSummary` objects.

### `config = dict(config or {})`

### `convergence`

Alias for :attr:`diagnostics`.

### `dataframe`

DataFrame view of the summary table.

### `diagnostics`

Mapping of node names to convergence diagnostics.

### `nodes`

Node names in the order included in this summary.

### `summaries`

Read-only mapping of node names to :class:`NodeSummary`.

### `table = dataframe`

### `__getitem__(key)`

### `__init__(nodes, summaries, *, config=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `to_dataframe()`

Return the summary table as a pandas DataFrame indexed by node.

### `to_df()`

Alias for :meth:`to_dataframe`.

### `to_dict(*, orient=None)`

Serialize the summary to a JSON-friendly dictionary.

### `to_frame()`

Alias for :meth:`to_dataframe`.

### `to_json(*, orient=None, **kwargs)`

Serialize the summary to JSON.

### `to_records()`

Return summary rows as a list of dictionaries.

## `_as_python_scalar(value)`

## `_auto_batch_count(n)`

## `_batch_arrays(values, n_batches)`

## `_bootstrap_seed(seed, name)`

## `_categorical_counts(array)`

## `_confidence_column_label(level)`

## `_confidence_key(level)`

## `_critical_value(confidence_level, degrees_of_freedom)`

## `_default_stoplight_labels(tail, band_count)`

## `_extract_numeric_values(raw_values, *, context='node')`

## `_infer_kind(array)`

## `_json_float(value)`

## `_model_metadata(result)`

## `_node_metadata_entry(result, name)`

## `_node_type_for(result, name)`

## `_normalize_confidence_level(confidence_level)`

## `_normalize_percentiles(percentiles)`

## `_normalize_quantile_query(q)`

## `_normalize_stoplight_thresholds(thresholds)`

## `_normalize_tail(tail)`

## `_quantile_label(quantile)`

## `_resolve_confidence_levels(confidence_levels)`

## `_resolve_node_label(name, labels)`

## `_resolve_node_unit(result, name, units)`

## `_resolve_selected_nodes(result, nodes)`

## `_summarize_node(name, raw_values, *, node_type, percentiles, confidence_level, method, n_batches, n_bootstrap, seed, convergence_tolerance)`

## `_tail_expected_shortfall(sorted_values, alpha, tail)`

## `_validate_common_options(method, n_batches, n_bootstrap, seed, convergence_tolerance)`

## `_validate_threshold_values(threshold)`

## `conditional_value_at_risk(values, confidence_level=0.95, *, tail='upper')`

Empirical CVaR / expected shortfall at `confidence_level`.

The tail expected shortfall is the sample analogue of `(1 / (1 - c)) * integral_c^1 VaR_u du` (upper tail), or the symmetric lower-tail integral. Ties and discrete observations are handled by including a fractional mass of the observation at the tail boundary so the tail probability is represented exactly.

## `empirical_cdf(values, x)`

Empirical cumulative distribution function `P(X <= x)`.

## `empirical_percentile(values, q)`

Empirical quantile query using linear interpolation.

## `exceedance_probability(values, threshold, *, inclusive=False)`

Empirical probability `P(X > threshold)` (or `P(X >= threshold)`).

By default the inequality is strictly greater than `threshold`; set `inclusive=True` for `P(X >= threshold)`. Valid finite observations form the denominator.

## `expected_shortfall(values, confidence_level=0.95, *, tail='upper')`

Alias for :func:`conditional_value_at_risk`.

## `probability_of_profit(values, threshold=0.0, *, inclusive=False)`

Probability of positive profit: `P(X > 0)` by default.

## `probability_of_target(values, target, *, inclusive=True)`

Probability of meeting `target` (`P(X >= target)` by default).

## `risk_metrics(result, nodes=None, *, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None)`

Compute VaR and CVaR risk metrics for one or more result nodes.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Simulation result to analyze. | *required* |
| `nodes` | `str or sequence of str` | Node names to include; defaults to output nodes (or all nodes when no outputs are declared). | `None` |
| `confidence_levels` | `float or sequence of float` | Confidence levels as fractions in `(0, 1)` or percentages in `(0, 100)`. | `0.95` |
| `tail` | `('upper', 'lower')` | Tail examined for VaR/CVaR. Values are not sign-flipped. | `"upper"` |
| `labels` | `mapping` | Optional display labels keyed by node name. | `None` |
| `units` | `mapping` | Optional units keyed by node name; model metadata `units` mapping and node metadata units are used as fallbacks. | `None` |

## `stoplight_table(result, nodes, thresholds, *, tail='upper', labels=None, units=None)`

Build stoplight threshold probability bands for one or more nodes.

`thresholds` is a strictly increasing sequence of cut points. For `tail="upper"` the highest band (values above the last cut point) is labelled `Red` by default; for `tail="lower"` the lowest band is labelled `Red`. Bands are half-open except for the inclusive upper bound: `X <= t1`, `t1 < X <= t2`, ..., `X > tn`. Boundary values therefore fall into the lower band.

## `summarize_result(result, nodes=None, *, percentiles=None, confidence_level=0.95, method='batch_means', n_batches=None, n_bootstrap=500, seed=None, convergence_tolerance=_DEFAULT_CONVERGENCE_TOLERANCE)`

Compute summary statistics, uncertainty and convergence diagnostics.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Simulation result to summarize. | *required* |
| `nodes` | `str or sequence of str` | Nodes to include. Defaults to output nodes when present, otherwise all nodes in the result. | `None` |
| `percentiles` | `sequence of float or float` | Quantiles to report (fractions in `[0, 1]` or percentages in `[0, 100]`). Defaults to 5th, 25th, 50th, 75th and 95th percentiles. | `None` |
| `confidence_level` | `float` | Confidence level for mean and quantile intervals. | `0.95` |
| `method` | `('batch_means', 'bootstrap')` | Monte Carlo uncertainty method. | `"batch_means"` |
| `n_batches` | `int` | Number of contiguous batches for batch-means diagnostics. Defaults to an automatic choice based on the sample size. | `None` |
| `n_bootstrap` | `int` | Number of bootstrap resamples when `method="bootstrap"`. | `500` |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed for deterministic bootstrap resampling. | `None` |
| `convergence_tolerance` | `float` | Maximum allowed ratio of mean CI half-width to the node standard deviation (falling back to `\|mean\|` when the standard deviation is zero) for a run to be marked converged. | `0.10` |

## `value_at_risk(values, confidence_level=0.95, *, tail='upper')`

Empirical Value at Risk at `confidence_level`.

`tail="upper"` returns the `confidence_level` quantile (upper tail); `tail="lower"` returns the `1 - confidence_level` quantile (lower tail). Values are not sign-flipped: for a profit node the lower tail often yields negative values, while a loss/cost node typically uses the upper tail.

Local sensitivity analysis and tornado-chart-ready data.

The sensitivity APIs are exposed on :meth:`skrisk.results.SimulationResult.sensitivity` and :meth:`skrisk.results.SimulationResult.tornado_data`.

**Conventions**

- Candidate factors are model ancestors of the selected output, classified as `input` (deterministic input node), `random` (distribution node), or `intermediate` (operation/formula node). By default only primitive input/random factors with varying numeric values are analyzed; pass `include_intermediate=True` or an explicit `factors` list to include intermediate nodes.
- Pairwise finite observations are used for Spearman/Pearson correlations and conditional statistics. Standardized regression coefficients (SRC) and regression variance contributions use listwise complete observations across all analyzed numeric factors.
- SRCs come from ordinary least squares on standardized output/factor samples. Contribution to variance is `SRC_j * corr(X_j, Y)` (covariance decomposition, summing to the regression R² for independent or registered factors). `normalized_contribution` divides by R² when possible.
- Conditional variance contribution is the empirical correlation ratio `Var(E[Y | bin(X)]) / Var(Y)` using quantile bins (or unique categories for low-cardinality discrete/boolean factors).
- Tornado data reports low/high input quantiles (default 10th/90th percentiles), conditional mean output on each tail group, signed swing `high - low`, absolute swing and rank sorted by absolute swing descending. Tornado data contain no plotting code and are deterministic for fixed simulation results.

## `DEFAULT_CONDITIONAL_BINS = 5`

## `DEFAULT_HIGH_QUANTILE = 0.9`

## `DEFAULT_LOW_QUANTILE = 0.1`

## `__all__ = ['FactorSensitivity', 'SensitivityResult', 'TornadoResult', 'TornadoRow', 'sensitivity_analysis', 'tornado_data']`

## `DataFrameProxy`

Explicit pandas accessors for result objects with `to_dataframe()`.

Result wrapper classes expose their tabular view through explicit properties rather than dynamic attribute forwarding. This keeps the public surface inspectable and typed while preserving common read-only access such as `result.loc[...]` and `result.columns`.

### `at`

Pandas `.at` indexer for the DataFrame view.

### `axes`

Axes of the DataFrame view.

### `columns`

Column labels of the DataFrame view.

### `dtypes`

Column dtypes of the DataFrame view.

### `empty`

Whether the DataFrame view contains no rows or columns.

### `iat`

Pandas `.iat` indexer for the DataFrame view.

### `iloc`

Pandas `.iloc` indexer for the DataFrame view.

### `index`

Row labels of the DataFrame view.

### `loc`

Pandas `.loc` indexer for the DataFrame view.

### `ndim`

Number of dimensions of the DataFrame view.

### `shape`

Shape of the DataFrame view.

### `size`

Number of elements in the DataFrame view.

### `describe(*args, **kwargs)`

Return pandas summary statistics for the DataFrame view.

### `head(n=5)`

Return the first `n` rows of the DataFrame view.

### `tail(n=5)`

Return the last `n` rows of the DataFrame view.

### `to_dataframe()`

## `FactorSensitivity`

Local sensitivity metrics for one factor against an output node.

### `conditional_expectation_high`

### `conditional_expectation_low`

### `conditional_expectation_swing`

### `conditional_variance_contribution`

### `contribution_to_variance`

### `correlation_ratio`

Alias for :attr:`conditional_variance_contribution`.

### `description`

### `factor`

### `is_intermediate`

### `kind`

### `label`

### `missing_count`

### `node_type`

### `normalized_contribution`

### `output`

### `pearson`

### `role`

### `spearman`

### `src`

### `unit`

### `valid_count`

### `variance_contribution`

Alias for :attr:`contribution_to_variance`.

### `warnings = ()`

### `__contains__(key)`

### `__getitem__(key)`

### `__init__(factor, output, label, unit, description, node_type, role, kind, valid_count, missing_count, spearman, pearson, src, contribution_to_variance, normalized_contribution, conditional_expectation_low, conditional_expectation_high, conditional_expectation_swing, conditional_variance_contribution, warnings=())`

### `get(key, default=None)`

### `to_dict()`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `SensitivityResult`

Bases: `DataFrameProxy`, `Mapping[str, FactorSensitivity]`

Structured local sensitivity results for one output node.

### `config = dict(config or {})`

### `dataframe`

### `factors`

Analyzed factor names in result order.

### `input_nodes`

Ancestor deterministic input nodes.

### `inputs`

Alias for primitive input/random analyzed factors.

### `intermediate_nodes`

Ancestor operation/formula nodes.

### `intermediate_rows`

Analyzed rows for intermediate operation/formula factors.

### `metadata = dict(metadata or {})`

### `node_roles = dict(node_roles)`

### `node_types = dict(node_types)`

### `output = output`

### `output_description = output_description`

### `output_kind = output_kind`

### `output_label = output_label`

### `output_node_type = output_node_type`

### `output_unit = output_unit`

### `r_squared = r_squared`

### `random_nodes`

Ancestor distribution/random nodes.

### `table = dataframe`

### `warnings = tuple(str(item) for item in warnings)`

### `__getitem__(key)`

### `__init__(output, factors, *, output_label, output_unit, output_description, output_node_type, output_kind, r_squared, node_roles, node_types, config=None, metadata=None, warnings=())`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `ranking(metric='abs_spearman')`

Return factor names sorted by a sensitivity metric descending.

### `to_dataframe()`

Return sensitivity rows as a pandas DataFrame.

### `to_df()`

### `to_dict(*, orient=None)`

### `to_frame()`

### `to_json(*, orient=None, **kwargs)`

### `to_records()`

## `TornadoResult`

Bases: `DataFrameProxy`

Ordered tornado-chart-ready factor rows sorted by absolute swing.

### `config = dict(config or {})`

### `dataframe`

### `factors`

### `input_nodes`

### `inputs`

Tornado rows for primitive input/random factors.

### `intermediate_nodes`

### `intermediate_rows`

Tornado rows for analyzed intermediate operation/formula factors.

### `metadata = dict(metadata or {})`

### `node_roles = dict(node_roles)`

### `node_types = dict(node_types)`

### `output = output`

### `output_description = output_description`

### `output_label = output_label`

### `output_unit = output_unit`

### `random_nodes`

### `rows = tuple(rows)`

### `table = dataframe`

### `warnings = tuple(str(item) for item in warnings)`

### `__contains__(key)`

### `__getitem__(key)`

### `__init__(output, rows, *, output_label, output_unit, output_description, node_roles, node_types, config=None, metadata=None, warnings=())`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `to_dataframe()`

### `to_df()`

### `to_dict(*, orient=None)`

### `to_frame()`

### `to_json(*, orient=None, **kwargs)`

### `to_records()`

## `TornadoRow`

One factor row in tornado-chart-ready data.

### `absolute_swing`

### `baseline`

### `description`

### `factor`

### `factor_high`

### `factor_low`

### `high_count`

### `high_quantile`

### `is_intermediate`

### `kind`

### `label`

### `low_count`

### `low_quantile`

### `node_type`

### `output`

### `output_high`

### `output_low`

### `rank`

### `role`

### `swing`

### `unit`

### `variance_contribution`

### `warnings = ()`

### `__contains__(key)`

### `__getitem__(key)`

### `__init__(factor, output, label, unit, description, node_type, role, kind, low_quantile, high_quantile, factor_low, factor_high, output_low, output_high, swing, absolute_swing, baseline, low_count, high_count, rank, warnings=())`

### `get(key, default=None)`

### `to_dict()`

## `_FactorData`

### `description`

### `kind`

### `label`

### `metadata`

### `missing_count`

### `name`

### `node_type`

### `numeric`

### `original_length`

### `role`

### `unit`

### `warnings`

### `__init__(name, role, node_type, label, unit, description, metadata, warnings, numeric, kind, original_length, missing_count)`

## `_ancestor_nodes(result, output)`

## `_conditional_variance_contribution(x, y, *, n_bins)`

## `_extract_numeric_values(raw_values, *, context='node')`

## `_incoming_sources(entry)`

## `_infer_kind(array)`

## `_is_intermediate(result, name)`

## `_json_float(value)`

## `_model_metadata(result)`

## `_node_metadata_entry(result, name)`

## `_normalize_quantile_pair(low_quantile, high_quantile, quantiles)`

## `_prepare_factors(result, output, factors, *, include_intermediate, labels, units)`

## `_quantile_tail_groups(x, low_quantile, high_quantile)`

## `_resolve_node_label(name, labels)`

## `_resolve_node_unit(result, name, units)`

## `_role_for(result, name)`

## `_safe_correlation(x, y, kind)`

## `_validate_output(result, output)`

## `_validate_quantile_value(value, name)`

## `sensitivity_analysis(result, output, factors=None, *, include_intermediate=False, low_quantile=DEFAULT_LOW_QUANTILE, high_quantile=DEFAULT_HIGH_QUANTILE, conditional_bins=DEFAULT_CONDITIONAL_BINS, labels=None, units=None)`

Compute local sensitivity metrics for one output node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Simulation result to analyze. | *required* |
| `output` | `str` | Output node name. | *required* |
| `factors` | `str or sequence of str` | Explicit factor nodes. Defaults to primitive input/random ancestors of the output; intermediate operation nodes require `include_intermediate=True` or explicit inclusion. | `None` |
| `include_intermediate` | `bool` | Include operation/formula ancestors as sensitivity factors. | `False` |
| `low_quantile` | `float` | Tail quantiles for conditional expectation summaries. | `0.10 / 0.90` |
| `high_quantile` | `float` | Tail quantiles for conditional expectation summaries. | `0.10 / 0.90` |
| `conditional_bins` | `int` | Number of quantile bins for the conditional variance contribution (correlation ratio); low-cardinality discrete factors use unique values. | `5` |
| `labels` | `mapping` | Optional node display labels and units. | `None` |
| `units` | `mapping` | Optional node display labels and units. | `None` |

## `tornado_data(result, output, factors=None, *, low_quantile=DEFAULT_LOW_QUANTILE, high_quantile=DEFAULT_HIGH_QUANTILE, quantiles=None, include_intermediate=False, labels=None, units=None)`

Build tornado-chart-ready low/high quantile swing data.

For each factor, observations at or below the `low_quantile` and at or above the `high_quantile` are selected; `output_low`/`output_high` are conditional mean outputs on those groups and `swing = output_high - output_low`. Rows are sorted by `abs(swing)` descending with factor name as deterministic tie-breaker. No plotting is performed here.

Global variance-based sensitivity analysis with Sobol indices.

First-order (main-effect) indices are estimated with the Saltelli estimator and total-effect indices with the Jansen estimator using the Saltelli matrix design (matrices `A` and `B` plus `d` mixed matrices `A_B^i`). The total number of model evaluations for `N` base rows and `d` factors is `N * (d + 2)`.

By default the base design is generated in `2d` dimensions with a scrambled Sobol sequence via :mod:`scipy.stats.qmc`, using a deterministic seed stream derived from the model seed (or an explicit `seed`). The design can also use Halton, LHS or plain Monte Carlo sampling. Monte Carlo bootstrap resampling provides standard errors and confidence intervals, and estimates over increasing prefixes of the base rows provide convergence diagnostics.

The implementation assumes independent uncertain input factors and a scalar, finite numeric output. Models with declared input correlations or stochastic row-wise RNG calls produce explicit warnings because those effects violate the independent-factor Sobol variance decomposition. Distribution nodes excluded through an explicit `factors` subset are held at their median value.

## `RNG_SCHEME_VERSION = '1'`

## `_DEFAULT_CONFIDENCE_LEVEL = 0.95`

## `_DEFAULT_NSIM = 1024`

## `_DEFAULT_N_BOOTSTRAP = 200`

## `_ESTIMATORS = {'first_order': 'Saltelli', 'total_effect': 'Jansen', 'design': 'Saltelli A/B/AB_i'}`

## `__all__ = ['SobolConvergence', 'SobolIndex', 'SobolResult', 'global_sensitivity', 'sobol', 'sobol_indices', 'sobol_sensitivity']`

## `global_sensitivity = sobol_indices`

## `sobol = sobol_indices`

## `sobol_sensitivity = sobol_indices`

## `DataFrameProxy`

Explicit pandas accessors for result objects with `to_dataframe()`.

Result wrapper classes expose their tabular view through explicit properties rather than dynamic attribute forwarding. This keeps the public surface inspectable and typed while preserving common read-only access such as `result.loc[...]` and `result.columns`.

### `at`

Pandas `.at` indexer for the DataFrame view.

### `axes`

Axes of the DataFrame view.

### `columns`

Column labels of the DataFrame view.

### `dtypes`

Column dtypes of the DataFrame view.

### `empty`

Whether the DataFrame view contains no rows or columns.

### `iat`

Pandas `.iat` indexer for the DataFrame view.

### `iloc`

Pandas `.iloc` indexer for the DataFrame view.

### `index`

Row labels of the DataFrame view.

### `loc`

Pandas `.loc` indexer for the DataFrame view.

### `ndim`

Number of dimensions of the DataFrame view.

### `shape`

Shape of the DataFrame view.

### `size`

Number of elements in the DataFrame view.

### `describe(*args, **kwargs)`

Return pandas summary statistics for the DataFrame view.

### `head(n=5)`

Return the first `n` rows of the DataFrame view.

### `tail(n=5)`

Return the last `n` rows of the DataFrame view.

### `to_dataframe()`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Sampler`

Configuration for a simulation sampling strategy.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `method` | `str` | Canonical method or alias: `monte_carlo` (`mc`), `latin_hypercube` (`lhs`), `sobol` (scrambled QMC) or `halton` (scrambled QMC). | `"monte_carlo"` |
| `scramble` | `bool` | Whether randomized QMC methods use Owen scrambling. Ignored for Monte Carlo and Latin Hypercube sampling. | `True` |

### `is_monte_carlo`

Whether this is plain Monte Carlo sampling.

### `is_qmc`

Whether this is a randomized quasi-Monte Carlo method.

### `method = 'monte_carlo'`

### `randomized`

Whether the method uses randomized sampling.

### `sample = sample_unit_hypercube`

### `scramble = True`

### `__init__(method='monte_carlo', scramble=True)`

### `__post_init__()`

### `sample_uniforms(node_names, nsim, seed, *, identifier='')`

Generate uniform draws keyed by stochastic node name.

Monte Carlo and LHS streams are derived independently per node so edits or declaration reordering of unrelated nodes do not change a node's draws. Joint QMC sequences use node names sorted lexicographically as their deterministic coordinate order.

### `sample_unit_hypercube(dimensions, nsim, seed, *, identifier='')`

Return an `(nsim, dimensions)` matrix of uniform variates.

The generation is deterministic for a fixed seed, method, identifier and size, and independent of simulation chunk sizes. Sobol sequences are generated at the next power-of-two length and sliced to `nsim`, avoiding unbalanced-sequence warnings while preserving reproducibility.

### `to_dict()`

Return a JSON-friendly sampling configuration mapping.

## `SimulationRunner`

Run a validated model in observational chunks.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model to simulate. | *required* |
| `nsim` | `int` | Override the model's default number of observations. | `None` |
| `seed` | `(int, str, bytes or SeedSequence)` | Override the model's default seed. | `None` |
| `chunk_size` | `int` | Number of observations processed per chunk. Larger values increase temporary memory but reduce chunk overhead. | `None` |
| `progress` | `callable` | Called with a :class:`ProgressEvent` after each chunk. Return `False` to cancel the simulation (raising :class:`SimulationCancelled`). | `None` |
| `memory_limit_bytes` | `int` | Optional cap used to derive a smaller effective chunk size from the number of model nodes. The final result arrays still require memory proportional to `nsim` times the number of nodes; the cap bounds the per-chunk working set. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Sampling strategy override (`"monte_carlo"`, `"latin_hypercube"`, `"sobol"` or `"halton"`). Defaults to the model's configured sampling method. | `None` |
| `distribution_samples` | `mapping of str to array-like` | Explicit samples for every distribution node. Used internally for counterfactual/model evaluations such as global Sobol sensitivity analysis; when supplied, random distribution sampling is bypassed. | `None` |
| `workers` | `int` | Number of worker processes for independent chunks. `1` runs single-process; `>1` uses process-based parallelism while preserving deterministic per-node streams. When `chunk_size` is omitted and `workers > 1`, chunks are auto-sized to distribute work across workers. | `1` |

### `chunk_size = chunk_size`

### `distribution_samples = distribution_samples`

### `memory_limit_bytes = memory_limit_bytes`

### `model = model`

### `nsim = nsim`

### `progress = progress`

### `sampling = sampling`

### `seed = seed`

### `workers = workers`

### `__init__(model, *, nsim=None, seed=None, chunk_size=None, progress=None, memory_limit_bytes=None, sampling=None, distribution_samples=None, workers=1)`

### `run()`

Validate and execute the simulation in chunks.

## `SobolConvergence`

Sobol estimates at one base-sample budget checkpoint.

### `first_order`

### `max_abs_first_order_change = None`

### `max_abs_total_effect_change = None`

### `n_base`

### `n_evaluations`

### `total_effect`

### `variance`

### `__init__(n_base, n_evaluations, variance, first_order, total_effect, max_abs_first_order_change=None, max_abs_total_effect_change=None)`

### `to_dict()`

Serialize this convergence checkpoint.

## `SobolIndex`

Global Sobol sensitivity estimates for one input factor.

### `S1`

Alias for :attr:`first_order`.

### `ST`

Alias for :attr:`total_effect`.

### `description = ''`

### `factor`

### `first_order`

### `first_order_ci_high = None`

### `first_order_ci_low = None`

### `first_order_std_error = None`

### `interaction_effect`

Difference `total_effect - first_order` (higher-order share).

### `label = ''`

### `s1`

Alias for :attr:`first_order`.

### `st`

Alias for :attr:`total_effect`.

### `total_effect`

### `total_effect_ci_high = None`

### `total_effect_ci_low = None`

### `total_effect_std_error = None`

### `unit = None`

### `__init__(factor, first_order, total_effect, first_order_std_error=None, total_effect_std_error=None, first_order_ci_low=None, first_order_ci_high=None, total_effect_ci_low=None, total_effect_ci_high=None, label='', unit=None, description='')`

### `__post_init__()`

### `to_dict()`

Serialize this factor's estimates to a JSON-friendly mapping.

## `SobolResult`

Bases: `DataFrameProxy`, `Mapping[str, SobolIndex]`

Structured global Sobol sensitivity analysis result.

### `S1`

Alias for :attr:`first_order`.

### `ST`

Alias for :attr:`total_effect`.

### `confidence_level = confidence_level`

### `config`

Sampling and estimator configuration summary.

### `convergence = tuple(convergence)`

### `convergence_table`

DataFrame view of convergence checkpoints.

### `dataframe`

DataFrame view of the Sobol table.

### `estimators = dict(_ESTIMATORS)`

### `factors = tuple(factors)`

### `first_order`

Mapping of factor name to first-order Sobol index.

### `indices = dict(indices)`

### `manifest = to_manifest`

### `mean = float(mean)`

### `metadata = dict(metadata or {})`

### `method = sampling_method`

### `n_base = int(nsim)`

### `n_bootstrap = n_bootstrap`

### `n_evaluations = int(n_evaluations)`

### `n_factors`

Number of analyzed input factors.

### `nsim = int(nsim)`

### `output = output`

### `output_description = output_description`

### `output_label = output_label or output`

### `output_unit = output_unit`

### `rng_scheme_version = RNG_SCHEME_VERSION`

### `s1`

Alias for :attr:`first_order`.

### `sampling_config`

Sampling configuration used for the Saltelli design.

### `sampling_method = sampling_method`

### `scramble = scramble`

### `seed = seed`

### `st`

Alias for :attr:`total_effect`.

### `table = dataframe`

### `total_effect`

Mapping of factor name to total-effect Sobol index.

### `variance = float(variance)`

### `warnings = tuple(str(item) for item in warnings)`

### `__getitem__(key)`

### `__init__(*, output, factors, indices, nsim, n_evaluations, mean, variance, sampling_method, scramble, seed, confidence_level, n_bootstrap, convergence, warnings=(), output_label='', output_unit=None, output_description='', metadata=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `convergence_dataframe()`

Return convergence checkpoints in long (table) form.

### `detailed_ranking(metric='total_effect', *, descending=True)`

Return ranked :class:`SobolIndex` objects.

### `ranking(metric='total_effect', *, descending=True)`

Return factor names sorted by a Sobol metric.

Metrics `first_order`/`s1`/`S1` use only first-order indices; `total_effect`/`st`/`ST` use total-effect indices; `interaction_effect` uses `ST - S1`. Ranking uses absolute values (largest first by default) with factor-name tie breaking.

### `to_dataframe()`

Return Sobol estimates as a pandas DataFrame indexed by factor.

### `to_df()`

Alias for :meth:`to_dataframe`.

### `to_dict(*, orient=None)`

Serialize Sobol estimates to a JSON-friendly dictionary.

### `to_frame()`

Alias for :meth:`to_dataframe`.

### `to_json(*, orient=None, **kwargs)`

Serialize Sobol estimates to JSON.

### `to_manifest()`

Return a JSON-friendly manifest of the Sobol run.

### `to_records()`

Return Sobol rows as a list of dictionaries.

## `_ancestors(model, node_name)`

## `_bootstrap_statistics(f_a, f_b, mixed, *, n_bootstrap, confidence_level, rng)`

## `_convergence_points(nsim, convergence_points)`

## `_estimate_indices(f_a, f_b, f_ab, variance)`

## `_evaluate_output(model, output, samples, nsim, seed)`

## `_json_safe(value)`

## `_model_metadata(model)`

## `_non_negative_int(value, name)`

## `_normalize_confidence_level(confidence_level)`

## `_output_name(model, output)`

## `_positive_int(value, name)`

## `_resolve_label(name, labels)`

## `_resolve_unit(model, name, units)`

## `_safe_float(value)`

## `_select_factors(model, output, factors)`

## `_warnings_for_model(model, output, factors, default_factors)`

## `get_sampler(method='monte_carlo', *, scramble=True)`

Return a configured :class:`Sampler` for `method`.

## `inverse_cdf_transform(distribution, parameters, uniforms, *, context='distribution')`

Transform uniform variates through a marginal inverse CDF.

Supports every `Distribution` object (including categorical, discrete, empirical, histogram and truncated distributions) and legacy NumPy `Generator` distribution names via equivalent SciPy distributions.

## `normalize_sampler(value=None)`

Normalize `None`, a method string or a mapping into a :class:`Sampler`.

## `sampling_rng(seed, method, identifier='')`

Return a deterministic generator for a sampling strategy stream.

The generator is reproducible for a fixed seed, method and identifier and independent of unrelated model nodes or other sampling streams.

## `sobol_indices(model, output=None, *, factors=None, nsim=_DEFAULT_NSIM, seed=None, sampling='sobol', scramble=True, n_bootstrap=_DEFAULT_N_BOOTSTRAP, confidence_level=_DEFAULT_CONFIDENCE_LEVEL, convergence_points=None, labels=None, units=None)`

Estimate first-order and total-effect Sobol indices for a model output.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Validated or unvalidated model with distribution factors and an output. | *required* |
| `output` | `str` | Output node to analyze. Optional when the model has exactly one output. | `None` |
| `factors` | `sequence of str` | Distribution nodes to vary. Defaults to all distribution ancestors of the selected output; unselected distribution ancestors are held at their median value with a warning. | `None` |
| `nsim` | `int` | Base sample size `N`. Total model evaluations are `N * (len(factors) + 2)`. Powers of two are recommended for Sobol QMC. | `1024` |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed for the Saltelli design and deterministic bootstrap. Defaults to `model.seed`. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Design sampler: scrambled Sobol (default), Halton, Latin Hypercube or Monte Carlo. | `"sobol"` |
| `scramble` | `bool` | Whether QMC designs are scrambled. | `True` |
| `n_bootstrap` | `int` | Number of bootstrap resamples for standard errors and confidence intervals (0 disables uncertainty intervals). | `200` |
| `confidence_level` | `float` | Confidence level for bootstrap intervals. | `0.95` |
| `convergence_points` | `sequence of int` | Base sample budgets at which to report convergence checkpoints. Must be at least 2 and at most `nsim`. | `None` |
| `labels` | `mapping of str to str` | Optional display labels/units for factors in tabular output. | `None` |
| `units` | `mapping of str to str` | Optional display labels/units for factors in tabular output. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SobolResult` | Mapping of factor names to :class:`SobolIndex` estimates, plus convergence checkpoints, warnings and DataFrame/JSON serialization. |

## `uses_injected_rng(function, incoming_nodes, *, rowwise)`

Whether an operation receives an engine-provided per-observation RNG.

A row-wise callable gets a deterministic `numpy.random.Generator` when it declares a keyword-capable parameter named `rng` that is not already supplied by the explicit incoming nodes.

Backtesting and calibration diagnostics for simulated vs observed samples.

The primary entry point is :func:`compare_simulated_observed`, which compares a simulated output sample against observed data and returns a structured :class:`ComparisonResult`. The diagnostics include:

- summary and quantile comparisons;
- empirical probability integral transform (PIT) values and uniformity tests;
- two-sample Kolmogorov-Smirnov and Anderson-Darling tests;
- empirical CRPS and (for continuous samples) Gaussian-KDE log scores;
- calibration/PIT histograms and calibration curves;
- explicit warnings for small samples, ties, non-finite observations, out-of-support observations and unavailable diagnostics.

All calculations are deterministic for fixed inputs. Inputs may be NumPy arrays, pandas Series/DataFrames (single column), lists, or other one- dimensional numeric iterables. No data source is required.

## `BacktestResult = ComparisonResult`

## `CalibrationResult = ComparisonResult`

## `DEFAULT_CALIBRATION_LEVELS = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95)`

## `DEFAULT_QUANTILES = (0.05, 0.25, 0.5, 0.75, 0.95)`

## `__all__ = ['BacktestResult', 'CalibrationResult', 'ComparisonResult', 'backtest', 'calibration_table', 'compare_samples', 'compare_simulated_observed', 'compare_simulation_to_observed', 'compare_to_observed', 'crps_score', 'empirical_crps', 'pit_table', 'pit_values', 'probability_integral_transform', 'simulated_vs_observed']`

## `backtest = compare_simulated_observed`

## `compare_samples = compare_simulated_observed`

## `compare_simulation_to_observed = compare_simulated_observed`

## `compare_to_observed = compare_simulated_observed`

## `crps_score = empirical_crps`

## `pit_values = probability_integral_transform`

## `simulated_vs_observed = compare_simulated_observed`

## `ComparisonResult`

Bases: `DataFrameProxy`

Structured simulated-vs-observed calibration/backtest diagnostics.

### `ad_pvalue`

Alias for :attr:`anderson_darling_pvalue`.

### `ad_statistic`

Alias for :attr:`anderson_darling_statistic`.

### `alpha`

### `anderson_darling_passed`

### `anderson_darling_pvalue`

### `anderson_darling_statistic`

### `calibrated`

Alias for :attr:`passed`.

### `calibration_error`

Alias for maximum absolute calibration-curve deviation.

### `calibration_levels`

### `calibration_max_abs_deviation`

### `calibration_mean_abs_deviation`

### `calibration_passed`

### `calibration_rmse`

### `calibration_tolerance`

### `config`

### `crps`

### `dataframe`

### `diagnostics`

Structured diagnostics dictionary for reports and downstream tools.

### `discrete_chi_square_bins`

### `discrete_chi_square_dof`

### `discrete_chi_square_passed`

### `discrete_chi_square_pvalue`

### `discrete_chi_square_statistic`

### `is_calibrated`

Alias for :attr:`passed`.

### `ks_passed`

### `ks_pvalue`

### `ks_statistic`

### `log_score`

### `log_score_method`

### `mean_crps`

Alias for :attr:`crps`.

### `mean_log_score`

Alias for :attr:`log_score`.

### `metadata`

### `n_bins`

### `n_observed`

### `n_observed_missing`

### `n_observed_valid`

### `n_simulated`

### `n_simulated_missing`

### `n_simulated_valid`

### `name`

### `observed = field(repr=False)`

### `observed_kind`

### `observed_values`

Valid observed observations used in the comparison.

### `ok`

Alias for :attr:`passed`.

### `out_of_support_count`

### `passed`

### `pit_anderson_darling_statistic`

### `pit_chi_square_bins`

### `pit_chi_square_dof`

### `pit_chi_square_passed`

### `pit_chi_square_pvalue`

### `pit_chi_square_statistic`

### `pit_ks_passed`

Alias for PIT uniformity KS pass flag.

### `pit_ks_pvalue`

Alias for PIT uniformity KS p-value.

### `pit_ks_statistic`

Alias for PIT uniformity KS statistic.

### `pit_uniformity_ks_pvalue`

### `pit_uniformity_ks_statistic`

### `pit_uniformity_passed`

### `pit_values`

### `quantile_comparison = quantile_table`

### `quantiles`

### `simulated = field(repr=False)`

### `simulated_kind`

### `simulated_values`

Valid simulated observations used in the comparison.

### `summary = summary_table`

### `summary_comparison = summary_table`

### `summary_metrics`

### `table = dataframe`

### `ties_present`

### `to_df = to_dataframe`

### `to_frame = to_dataframe`

### `to_manifest = to_dict`

### `warnings`

### `__init__(name, n_simulated, n_observed, n_simulated_valid, n_observed_valid, n_simulated_missing, n_observed_missing, simulated_kind, observed_kind, alpha, quantiles, n_bins, calibration_levels, calibration_tolerance, summary_metrics, pit_values, ks_statistic, ks_pvalue, ks_passed, anderson_darling_statistic, anderson_darling_pvalue, anderson_darling_passed, discrete_chi_square_statistic, discrete_chi_square_pvalue, discrete_chi_square_passed, discrete_chi_square_bins, discrete_chi_square_dof, pit_anderson_darling_statistic, pit_uniformity_ks_statistic, pit_uniformity_ks_pvalue, pit_uniformity_passed, pit_chi_square_statistic, pit_chi_square_pvalue, pit_chi_square_passed, pit_chi_square_bins, pit_chi_square_dof, calibration_max_abs_deviation, calibration_mean_abs_deviation, calibration_rmse, calibration_passed, crps, log_score, log_score_method, passed, out_of_support_count, ties_present, warnings, config, metadata, simulated, observed)`

### `__post_init__()`

### `__repr__()`

### `calibration_table(levels=None)`

Return the nominal-vs-empirical calibration curve table.

### `pit_table(n_bins=None)`

Return the PIT histogram table.

### `plot_calibration(*, levels=None, ax=None, save_path=None, config=None, theme=None, close=False, save_kwargs=None, **kwargs)`

Plot nominal vs empirical calibration probabilities.

### `plot_cdf_comparison(*, ax=None, save_path=None, config=None, theme=None, close=False, save_kwargs=None, **kwargs)`

Plot simulated vs observed empirical CDF curves.

### `plot_pit(*, bins=None, ax=None, save_path=None, config=None, theme=None, close=False, save_kwargs=None, **kwargs)`

Plot a PIT histogram with the uniform reference density.

### `quantile_table(quantiles=None)`

Return a simulated vs observed quantile comparison table.

### `summary_table()`

Return simulated vs observed summary/quantile metrics.

### `to_dataframe(table='summary', **kwargs)`

Return a named comparison table (summary, quantiles, pit or calibration).

### `to_dict()`

Serialize all comparison diagnostics to a JSON-friendly mapping.

### `to_json(**kwargs)`

Serialize the diagnostics to JSON.

### `to_records()`

Return summary comparison rows as dictionaries.

## `DataFrameProxy`

Explicit pandas accessors for result objects with `to_dataframe()`.

Result wrapper classes expose their tabular view through explicit properties rather than dynamic attribute forwarding. This keeps the public surface inspectable and typed while preserving common read-only access such as `result.loc[...]` and `result.columns`.

### `at`

Pandas `.at` indexer for the DataFrame view.

### `axes`

Axes of the DataFrame view.

### `columns`

Column labels of the DataFrame view.

### `dtypes`

Column dtypes of the DataFrame view.

### `empty`

Whether the DataFrame view contains no rows or columns.

### `iat`

Pandas `.iat` indexer for the DataFrame view.

### `iloc`

Pandas `.iloc` indexer for the DataFrame view.

### `index`

Row labels of the DataFrame view.

### `loc`

Pandas `.loc` indexer for the DataFrame view.

### `ndim`

Number of dimensions of the DataFrame view.

### `shape`

Shape of the DataFrame view.

### `size`

Number of elements in the DataFrame view.

### `describe(*args, **kwargs)`

Return pandas summary statistics for the DataFrame view.

### `head(n=5)`

Return the first `n` rows of the DataFrame view.

### `tail(n=5)`

Return the last `n` rows of the DataFrame view.

### `to_dataframe()`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Uniform`

Bases: `Distribution`

Continuous uniform distribution on `[low, high]`.

### `high = 1.0`

### `kind = 'uniform'`

### `low = 0.0`

### `lower = None`

### `upper = None`

### `__init__(low=0.0, high=1.0, lower=None, upper=None)`

## `_anderson_darling_statistic(data, spec)`

## `_calibration_metrics(rows)`

## `_calibration_rows(pit, levels)`

## `_coerce_sample(data, *, label)`

Return finite numeric values, inferred kind, dropped count and total.

## `_discrete_chi_square(simulated, observed)`

## `_empirical_crps(simulated, observed)`

## `_infer_kind(array)`

## `_json_safe(value)`

## `_kde_log_score(simulated, observed)`

## `_normalize_percentiles(percentiles)`

## `_pit_histogram_rows(pit, n_bins)`

## `_quantile_label(quantile)`

## `_safe_float(value)`

## `_summary_comparison(simulated, observed, quantiles)`

## `_summary_metrics(values, quantiles)`

## `_validate_alpha(alpha)`

## `_validate_calibration_levels(levels)`

## `_validate_fraction(value, name, *, allow_zero=False)`

## `_validate_n_bins(n_bins, name='n_bins')`

## `calibration_table(pit_or_simulated, observed=None, *, levels=None)`

Return a calibration curve table from PIT values or samples.

## `compare_simulated_observed(simulated, observed, *, name=None, quantiles=None, n_bins=10, calibration_levels=None, calibration_tolerance=0.15, alpha=0.05, metadata=None)`

Compare simulated output samples with observed data.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `simulated` | `array-like, pandas Series or one-column DataFrame` | Simulated output sample. | *required* |
| `observed` | `array-like, pandas Series or one-column DataFrame` | Observed sample to validate against the simulated distribution. | *required* |
| `name` | `str` | Output/metric name used in labels and titles. | `None` |
| `quantiles` | `sequence of float or float` | Quantile levels as fractions in \[0, 1\] or percentages in \[0, 100\]. Defaults to 5th, 25th, 50th, 75th and 95th percentiles. | `None` |
| `n_bins` | `int` | Number of equal-width PIT histogram/chi-square bins. | `10` |
| `calibration_levels` | `sequence of float` | Nominal probabilities used for the calibration curve table. | `None` |
| `calibration_tolerance` | `float` | Maximum absolute calibration-curve deviation accepted by the calibration check. | `0.15` |
| `alpha` | `float` | Significance level for KS, Anderson-Darling and PIT uniformity tests. | `0.05` |
| `metadata` | `mapping` | Extra JSON-friendly metadata recorded on the result. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ComparisonResult` | Structured deterministic comparison diagnostics, tables and warnings. |

## `empirical_crps(simulated, observed)`

Mean empirical CRPS of `simulated` against `observed` samples.

## `pit_table(pit_or_simulated, observed=None, *, n_bins=10)`

Return a PIT histogram table from PIT values or samples.

## `probability_integral_transform(simulated, observed)`

Return empirical PIT values for `observed` against `simulated`.

Uses deterministic mid-ranks: `(count(sim < y) + 0.5 * count(sim == y) + 0.5) / (n_sim + 1)`. Missing/non-finite observations are excluded with the same rules as :func:`compare_simulated_observed`; use that function for warnings and diagnostics.

`skrisk.risk` is a compatibility module re-exporting risk helpers from `skrisk.analytics`; `skrisk.backtesting` re-exports calibration helpers from `skrisk.calibration`. Prefer the top-level `skrisk` exports in new code.

## Scenarios and visualization

Named scenario and parameter-sweep comparison for Monte Carlo models.

A :class:`Scenario` is a named, weighted set of overrides applied to an independent clone of a :class:`skrisk.model.Model`:

- `inputs`: replacement values for input nodes;
- `distributions`: partial parameter updates for distribution nodes (or a replacement :class:`skrisk.distributions.Distribution`);
- `settings`: model run settings (`seed`, `nsim`, `sampling`).

:func:`run_scenarios` runs all scenarios reproducibly from one model and returns a :class:`ScenarioComparison` with per-scenario results, weights, manifests and tabular comparisons (summary, risk, CDF/exceedance, target probabilities, stoplights, stochastic dominance and weighted aggregates). Overrides are recorded in each scenario result's metadata and manifest.

## `MANIFEST_FORMAT_VERSION = 1`

## `SCENARIO_MANIFEST_KIND = 'skrisk.scenario-manifest'`

## `ScenarioStudy = ScenarioComparison`

## `ScenarioSweepResult = ScenarioComparison`

## `_ALLOWED_SETTINGS = {'seed', 'nsim', 'sampling'}`

## `_RESERVED_SCENARIO_KEYS = {'name', 'inputs', 'distributions', 'parameters', 'settings', 'weight', 'description', 'metadata'}`

## `_UNSET = object()`

## `__all__ = ['Scenario', 'ScenarioComparison', 'ScenarioRun', 'ScenarioStudy', 'ScenarioSweepResult', 'compare_scenarios', 'run_scenario_sweep', 'run_scenarios', 'scenario_sweep']`

## `compare_scenarios = run_scenarios`

## `scenario_sweep = run_scenario_sweep`

## `DataFrameProxy`

Explicit pandas accessors for result objects with `to_dataframe()`.

Result wrapper classes expose their tabular view through explicit properties rather than dynamic attribute forwarding. This keeps the public surface inspectable and typed while preserving common read-only access such as `result.loc[...]` and `result.columns`.

### `at`

Pandas `.at` indexer for the DataFrame view.

### `axes`

Axes of the DataFrame view.

### `columns`

Column labels of the DataFrame view.

### `dtypes`

Column dtypes of the DataFrame view.

### `empty`

Whether the DataFrame view contains no rows or columns.

### `iat`

Pandas `.iat` indexer for the DataFrame view.

### `iloc`

Pandas `.iloc` indexer for the DataFrame view.

### `index`

Row labels of the DataFrame view.

### `loc`

Pandas `.loc` indexer for the DataFrame view.

### `ndim`

Number of dimensions of the DataFrame view.

### `shape`

Shape of the DataFrame view.

### `size`

Number of elements in the DataFrame view.

### `describe(*args, **kwargs)`

Return pandas summary statistics for the DataFrame view.

### `head(n=5)`

Return the first `n` rows of the DataFrame view.

### `tail(n=5)`

Return the last `n` rows of the DataFrame view.

### `to_dataframe()`

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `ModelValidationError`

Bases: `SkriskError`, `ValueError`

Raised when a model definition is invalid.

When raised from :meth:`skrisk.model.Model.run`, the exception may carry the collected :class:`skrisk.validation.ValidationReport` on its `report` attribute.

## `Sampler`

Configuration for a simulation sampling strategy.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `method` | `str` | Canonical method or alias: `monte_carlo` (`mc`), `latin_hypercube` (`lhs`), `sobol` (scrambled QMC) or `halton` (scrambled QMC). | `"monte_carlo"` |
| `scramble` | `bool` | Whether randomized QMC methods use Owen scrambling. Ignored for Monte Carlo and Latin Hypercube sampling. | `True` |

### `is_monte_carlo`

Whether this is plain Monte Carlo sampling.

### `is_qmc`

Whether this is a randomized quasi-Monte Carlo method.

### `method = 'monte_carlo'`

### `randomized`

Whether the method uses randomized sampling.

### `sample = sample_unit_hypercube`

### `scramble = True`

### `__init__(method='monte_carlo', scramble=True)`

### `__post_init__()`

### `sample_uniforms(node_names, nsim, seed, *, identifier='')`

Generate uniform draws keyed by stochastic node name.

Monte Carlo and LHS streams are derived independently per node so edits or declaration reordering of unrelated nodes do not change a node's draws. Joint QMC sequences use node names sorted lexicographically as their deterministic coordinate order.

### `sample_unit_hypercube(dimensions, nsim, seed, *, identifier='')`

Return an `(nsim, dimensions)` matrix of uniform variates.

The generation is deterministic for a fixed seed, method, identifier and size, and independent of simulation chunk sizes. Sobol sequences are generated at the next power-of-two length and sliced to `nsim`, avoiding unbalanced-sequence warnings while preserving reproducibility.

### `to_dict()`

Return a JSON-friendly sampling configuration mapping.

## `Scenario`

A named set of deterministic model overrides and optional weight.

### `description = ''`

### `distributions = field(default_factory=dict)`

### `from_mapping = from_dict`

### `inputs = field(default_factory=dict)`

### `metadata = field(default_factory=dict)`

### `name`

### `overrides = field(default_factory=dict)`

### `settings = field(default_factory=dict)`

### `weight = 1.0`

### `__init__(name, inputs=dict(), distributions=dict(), settings=dict(), weight=1.0, description='', metadata=dict(), overrides=dict())`

### `__post_init__()`

### `from_dict(data, *, name=None)`

Construct a scenario from :meth:`to_dict`-style data.

### `to_dict()`

Serialize the scenario to a JSON-friendly mapping.

## `ScenarioComparison`

Bases: `DataFrameProxy`, `Mapping[str, ScenarioRun]`

Results, weights, manifests and comparison tables for scenarios.

### `ccdf = exceedance_table`

### `ccdf_table = exceedance_table`

### `cdf = cdf_table`

### `cdf_comparison = cdf_table`

### `config = copy.deepcopy(dict(config or {}))`

### `dataframe`

### `dominance = dominance_table`

### `exceedance = exceedance_table`

### `exceedance_comparison = exceedance_table`

### `manifest = to_manifest`

### `metadata = copy.deepcopy(dict(model_metadata or {}))`

### `model_provenance = copy.deepcopy(dict(model_provenance or {}))`

### `normalized_weights`

### `output_names`

### `outputs`

### `plot_ccdf = plot_exceedance`

### `probability_of_target_table = target_probability_table`

### `quantile = weighted_quantile`

### `results`

### `risk = risk_table`

### `risk_comparison = risk_table`

### `runs`

### `scenario_names`

### `scenario_specs`

### `scenarios`

### `stochastic_dominance = dominance_table`

### `stochastic_dominance_table = dominance_table`

### `stoplight = stoplight_table`

### `stoplight_comparison = stoplight_table`

### `stoplight_view = stoplight_table`

### `summaries_table = summary_table`

### `summary = summary_table`

### `summary_comparison = summary_table`

### `table = dataframe`

### `target_probabilities = target_probability_table`

### `target_probability = target_probability_table`

### `to_manifest_json = manifest_json`

### `warnings = tuple(str(item) for item in warnings)`

### `weighted_summary = weighted_summary_table`

### `weights`

### `__getitem__(key)`

### `__init__(*, runs, output_names, config=None, warnings=(), model_metadata=None, model_provenance=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `cdf_table(nodes=None, *, grid=None, points=100)`

CDF/exceedance comparison curves on a common grid per output.

### `dominance_table(node, *, higher_is_better=True, tolerance=1e-12)`

Pairwise first- and second-order stochastic dominance evidence.

Dominance is evaluated for higher outcome values by default. For each pair the comparison uses the empirical CDF on the pooled support: first-order dominance requires `F_a(x) <= F_b(x)` everywhere and second-order dominance requires the integrated CDF difference to be non-positive everywhere.

### `exceedance_table(nodes=None, *, grid=None, points=100)`

Exceedance/CCDF comparison curves on a common grid per output.

### `manifest_json(*, indent=2, base_directory=None)`

Serialize the scenario manifest as strict JSON text.

### `plot_cdf(node, *, ax=None, save_path=None, config=None, theme=None, close=False, save_kwargs=None, **kwargs)`

Plot overlaid empirical CDF curves for each scenario.

### `plot_exceedance(node, *, threshold=None, ax=None, save_path=None, config=None, theme=None, close=False, save_kwargs=None, **kwargs)`

Plot overlaid empirical exceedance/CCDF curves for each scenario.

### `risk_table(nodes=None, *, confidence_levels=None, confidence_level=None, tail=None, labels=None, units=None)`

Side-by-side VaR/CVaR risk metrics for each scenario and output.

### `stoplight_table(nodes=None, thresholds=None, *, tail=None, labels=None, units=None)`

Side-by-side stoplight threshold probabilities per scenario.

### `summary_table(nodes=None, *, percentiles=None, confidence_level=None, method=None, n_batches=None, n_bootstrap=None, seed=_UNSET, convergence_tolerance=None)`

Side-by-side summary statistics for each scenario and output.

### `target_probability_table(targets=None, nodes=None, *, inclusive=True)`

Probability of meeting target values for each scenario and output.

### `to_dataframe(nodes=None, **kwargs)`

Alias for :meth:`summary_table`.

### `to_df(nodes=None, **kwargs)`

### `to_dict(*, orient=None)`

Serialize scenario comparison data to a JSON-friendly dictionary.

### `to_frame(nodes=None, **kwargs)`

### `to_json(*, orient=None, **kwargs)`

Serialize the comparison to JSON.

### `to_manifest(*, base_directory=None)`

Return a JSON-friendly manifest of all scenarios and their runs.

### `to_records()`

Return one summary record per scenario and output.

### `weighted_cdf(node, x)`

Weighted scenario-mixture empirical CDF `P(X <= x)`.

### `weighted_mean(node)`

Weighted scenario-mixture mean of `node`.

### `weighted_probability_of_target(node, target, *, inclusive=True)`

Weighted scenario-mixture probability of meeting `target`.

### `weighted_quantile(node, q)`

Weighted scenario-mixture empirical quantile of `node`.

### `weighted_summary_table(nodes=None, *, percentiles=None)`

Weighted mixture summary statistics across positive-weight scenarios.

### `weighted_target_probability_table(targets=None, nodes=None, *, inclusive=True)`

Weighted scenario-mixture target probabilities for each output.

### `write_manifest(path, *, indent=2, base_directory=None)`

Write the scenario comparison manifest as JSON to `path`.

## `ScenarioRun`

Bases: `Mapping[str, Any]`

One executed scenario and its underlying :class:`SimulationResult`.

### `correlation_diagnostics`

### `description`

### `manifest = run_manifest`

### `metadata`

### `model_hash`

### `name = scenario.name`

### `node_metadata`

### `normalized_weight = float(normalized_weight)`

### `nsim`

### `output_names`

### `outputs`

### `provenance`

### `replay_verification`

### `result = result`

### `result_checksum`

### `result_checksums`

### `run_config`

### `sampling_config`

### `sampling_method`

### `scenario = scenario`

### `seed`

### `weight = float(weight)`

### `__contains__(key)`

### `__getitem__(key)`

### `__init__(scenario, result, *, weight, normalized_weight)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `get(key, default=None)`

### `items()`

### `keys()`

### `run_manifest(*, base_directory=None)`

### `to_dict()`

### `values()`

### `write_manifest(path, *, indent=2)`

## `_apply_scenario_to_model(model, scenario, *, default_seed=None, default_nsim=None, default_sampling=None)`

## `_apply_weight_overrides(scenarios, weights)`

## `_classify_shorthand_override(model, key, value, *, inputs, distributions, settings, context)`

## `_coerce_scenario(model, spec, *, default_name=None)`

## `_coerce_scenarios(model, scenarios)`

## `_format_sweep_value(value)`

## `_json_safe(value)`

## `_mapping_copy(value, *, name)`

## `_normalize_percentiles(percentiles)`

## `_normalize_tail(tail)`

## `_numeric_values(result, node)`

## `_positive_nsim(value)`

## `_quantile_label(quantile)`

## `_resolve_confidence_levels(confidence_levels)`

## `_resolve_nodes_from_available(available, nodes, *, default)`

## `_resolve_scenarios_from_model(model, nodes)`

## `_weighted_quantile(values, weights, q)`

## `distribution_from_dict(data)`

Reconstruct a distribution from :meth:`Distribution.to_dict` output.

## `manifest_json(source, *, indent=2, base_directory=None)`

Serialize a SimulationResult manifest or manifest mapping to JSON.

## `model_provenance(model, *, base_directory=None)`

Return manifest model identity for `model`.

Portable models are hashed with the canonical model hash. Models that contain unregistered Python callables (which cannot be represented in the portable YAML schema) receive a deterministic runtime fingerprint so that every simulated run can still emit a manifest. `hash_kind` distinguishes the two cases.

## `normalize_sampler(value=None)`

Normalize `None`, a method string or a mapping into a :class:`Sampler`.

## `run_scenario_sweep(model, parameter, values, *, base=None, names=None, weights=1.0, **compare_kwargs)`

Run a one-parameter scenario sweep and return a comparison.

`parameter` may be an input node name, a distribution node name with a parameter suffix such as `"project_cost.mode"`, or a `(node, parameter)` tuple. `base` optionally supplies common overrides for every sweep point.

## `run_scenarios(model, scenarios, *, nodes=None, outputs=None, output=None, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None, targets=0.0, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, percentiles=None, summary_method='batch_means', summary_confidence_level=0.95, summary_n_batches=None, summary_n_bootstrap=500, summary_seed=None, summary_convergence_tolerance=0.1, seed=None, nsim=None, sampling=None, chunk_size=None, memory_limit_bytes=None, weights=None, workers=None)`

Run named scenarios from one model and return a comparison object.

Scenario overrides may define input node values, distribution parameter overrides and model settings (`seed`, `nsim`, `sampling`). Each scenario runs on an independent model clone with deterministic RNG streams; weights are normalized across scenarios and recorded in every result metadata/manifest along with the scenario specification.

## `sanitize_manifest_data(value)`

Redact secret-looking keys and inline credentials from freeform data.

## `scenario_result_checksum(run_manifests)`

Return a deterministic aggregate checksum over scenario run manifests.

## `validate_seed(seed)`

Validate that `seed` is a supported deterministic seed type.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed value to validate. | *required* |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the seed type is unsupported. |

## `write_run_manifest(source, path, *, indent=2)`

Write a run manifest as JSON and return the written path.

Headless-first Matplotlib visualization for simulation results.

The visualization layer returns :class:`matplotlib.figure.Figure` objects and writes files only when an explicit `save_path` is supplied. It avoids mutating global Matplotlib/Seaborn state by constructing object-oriented figures with explicit :class:`matplotlib.backends.backend_agg.FigureCanvasAgg` canvases and applying a deterministic :class:`PlotTheme` directly to each axis.

Charts are available through :class:`skrisk.results.SimulationResult` methods (`histogram`, `density`, `plot_cdf`, `plot_exceedance`, `box`, `violin`, `pie`, `bar`, `scatter` and `tornado_chart`) and through the module-level functions in this module for raw arrays.

## `DEFAULT_PALETTE = ('#30a2da', '#fc4f30', '#e5ae38', '#6d904f', '#8b8b8b', '#7b6cf6', '#e56b6f', '#2d6a4f')`

## `DEFAULT_THEME = PlotTheme()`

## `_KIND_ALIASES = {'hist': 'histogram', 'histogram': 'histogram', 'density': 'density', 'kde': 'density', 'density_plot': 'density', 'cdf': 'cdf', 'ecdf': 'cdf', 'cumulative': 'cdf', 'exceedance': 'exceedance', 'ccdf': 'exceedance', 'survival': 'exceedance', 'exceedance_ccdf': 'exceedance', 'box': 'box', 'boxplot': 'box', 'violin': 'violin', 'violinplot': 'violin', 'pie': 'pie', 'piechart': 'pie', 'pie_chart': 'pie', 'bar': 'bar', 'barchart': 'bar', 'bar_chart': 'bar', 'scatter': 'scatter', 'scatterplot': 'scatter', 'scatter_plot': 'scatter', 'tornado': 'tornado', 'tornado_chart': 'tornado', 'tornado_plot': 'tornado'}`

## `__all__ = ['DEFAULT_PALETTE', 'DEFAULT_THEME', 'PlotConfig', 'PlotTheme', 'VisualizationConfig', 'build_chart_spec', 'chart_spec', 'close_figure', 'plot_bar', 'plot_box', 'plot_ccdf', 'plot_cdf', 'plot_density', 'plot_exceedance', 'plot_histogram', 'plot_pie', 'plot_result', 'plot_scatter', 'plot_tornado', 'plot_violin', 'render_chart_spec', 'save_figure', 'tornado_chart']`

## `chart_spec = build_chart_spec`

## `tornado_chart = plot_tornado`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `PlotConfig`

Per-chart configuration with deterministic defaults.

### `alpha = 0.75`

### `autopct = '%.1f%%'`

### `bins = 30`

### `color = None`

### `density = False`

### `dpi = 100`

### `figsize = (7.0, 4.5)`

### `grid = None`

### `kde = False`

### `legend = True`

### `line_width = None`

### `marker_size = 18.0`

### `quantiles = ()`

### `rotate_xticks = None`

### `show_mean = False`

### `show_median = False`

### `show_values = True`

### `sort = None`

### `theme = DEFAULT_THEME`

### `title = None`

### `xlabel = None`

### `ylabel = None`

### `__init__(title=None, xlabel=None, ylabel=None, figsize=(7.0, 4.5), dpi=100, bins=30, density=False, kde=False, alpha=0.75, color=None, grid=None, legend=True, show_mean=False, show_median=False, quantiles=(), marker_size=18.0, line_width=None, rotate_xticks=None, autopct='%.1f%%', sort=None, show_values=True, theme=DEFAULT_THEME)`

### `__post_init__()`

### `from_dict(data)`

Construct a configuration from :meth:`to_dict` data.

### `to_dict()`

Serialize the configuration to a JSON-friendly dictionary.

### `with_options(**options)`

Return a copy with selected field overrides applied.

## `PlotTheme`

Deterministic visual theme applied explicitly to figures and axes.

### `axes_facecolor = '#ffffff'`

### `figure_facecolor = '#ffffff'`

### `grid = True`

### `grid_alpha = 0.35`

### `grid_color = '#d9e2ec'`

### `label_size = 10.0`

### `legend_frameon = False`

### `line_width = 1.8`

### `name = 'skrisk'`

### `palette = DEFAULT_PALETTE`

### `spine_color = '#b6c2cf'`

### `text_color = '#1f2933'`

### `tick_size = 9.0`

### `title_size = 12.0`

### `__init__(name='skrisk', palette=DEFAULT_PALETTE, figure_facecolor='#ffffff', axes_facecolor='#ffffff', text_color='#1f2933', grid_color='#d9e2ec', spine_color='#b6c2cf', grid=True, grid_alpha=0.35, title_size=12.0, label_size=10.0, tick_size=9.0, line_width=1.8, legend_frameon=False)`

### `__post_init__()`

### `color(index)`

Return the deterministic palette color at `index`.

### `from_dict(data)`

Construct a theme from :meth:`to_dict` data.

### `to_dict()`

Serialize the theme to a JSON-friendly dictionary.

## `VisualizationConfig`

Theme plus default and per-node :class:`PlotConfig` overrides.

### `default = None`

### `nodes = field(default_factory=dict)`

### `theme = DEFAULT_THEME`

### `__init__(theme=DEFAULT_THEME, default=None, nodes=dict())`

### `__post_init__()`

### `for_node(node)`

Return the resolved configuration for `node`.

### `from_dict(data)`

Construct a configuration from :meth:`to_dict` data.

### `to_dict()`

Serialize the config to a JSON-friendly dictionary.

### `with_node(node, config=None, **overrides)`

Return a new config with an override for one node/output.

### `with_theme(theme)`

Return a new config with a different theme applied consistently.

## `_add_legend(axes, config)`

## `_apply_titles(axes, config, *, default_title='', default_xlabel='', default_ylabel='')`

## `_as_1d_array(values, *, context='values')`

## `_category_counts(values, *, context='values')`

## `_coerce_theme(value)`

## `_consume_save_alias(save_path, options)`

## `_display_name(name, default)`

## `_draw_kde(axes, values, *, color, line_width, label)`

## `_fallback_tornado_rows(result, output)`

## `_finalize_figure(figure, *, save_path, save_kwargs, close)`

## `_finite_float(value)`

## `_format_number(value)`

## `_infer_kind(array)`

## `_json_safe(value)`

## `_maybe_swap_node_kind(node, kind)`

## `_new_figure_and_axes(config, ax=None)`

## `_normalize_kind(kind)`

## `_normalize_tornado_rows(data)`

## `_numeric_array(values, *, context, allow_bool=True)`

## `_palette_for(count, config)`

## `_plot_histogram_values(values, *, name, config, ax=None, force_kde=False, save_path=None, save_kwargs=None, close=False, artist_kwargs=None)`

## `_plot_spec_internal(result, *, kind, node=None, output=None, input_node=None, output_node=None, data=None, config=None, theme=None, save_path=None, factors=None, low_quantile=0.1, high_quantile=0.9, options=None)`

## `_resolve_config(config, theme, node, options)`

## `_resolve_result_node(result, node)`

## `_resolve_result_nodes(result, node)`

## `_resolve_save_path(save_path)`

## `_result_tornado_data(result, output, *, factors, low_quantile, high_quantile)`

## `_row_get(row, names, default=None)`

## `_series_mapping(data, *, names=None, name=None)`

## `_style_axes(axes, config)`

## `build_chart_spec(result, node=None, kind='histogram', *, output=None, input_node=None, output_node=None, data=None, config=None, theme=None, save_path=None, factors=None, low_quantile=0.1, high_quantile=0.9, **kwargs)`

Build a JSON-friendly chart specification without rendering or writing.

## `close_figure(figure)`

Release axes/artists from a figure after optional saving.

## `plot_bar(values, *, name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot a deterministic vertical bar chart of discrete/categorical counts.

## `plot_box(data, *, names=None, name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot box-and-whisker summaries for one or more numeric series.

## `plot_ccdf(values, **kwargs)`

Alias for :func:`plot_exceedance`.

## `plot_cdf(values, *, name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot the empirical cumulative distribution function (ECDF).

## `plot_density(values, *, name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot a density histogram with an empirical Gaussian KDE overlay.

## `plot_exceedance(values, *, name=None, threshold=None, inclusive=False, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot an exceedance/CCDF curve `P(X > x)` (or `P(X >= x)`).

## `plot_histogram(values, *, name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot a histogram or aligned discrete frequency bars for `values`.

## `plot_pie(values, *, name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot a deterministic pie chart of discrete/boolean/categorical counts.

## `plot_result(result, node=None, kind='histogram', *, output=None, input_node=None, output_node=None, data=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Render any supported chart kind from a :class:`SimulationResult`-like result.

## `plot_scatter(x_values, y_values, *, x_name=None, y_name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot a scatter chart between two numeric or boolean node samples.

## `plot_tornado(data=None, *, sensitivity=None, output=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot a tornado chart from sensitivity/tornado rows.

## `plot_violin(data, *, names=None, name=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Plot violin density summaries for one or more numeric series.

## `render_chart_spec(result, spec, *, save_path=None, close=False)`

Render a previously built chart specification for `result`.

## `save_figure(figure, save_path, *, close=False, **save_kwargs)`

Save `figure` to exactly `save_path` without extra side files.

Performance and memory benchmark helpers for chunked/parallel runs.

Benchmarks are deliberately separate from simulation correctness: they measure wall-clock execution time, estimated result memory and peak Python allocation memory for representative models across worker counts while verifying that parallel results are bit-for-bit identical to a single-process baseline.

## `__all__ = ['benchmark_parallel_execution', 'benchmark_parallel_suite', 'build_benchmark_models', 'estimate_result_memory_bytes']`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `_cpu_kernel(value, iterations)`

Deterministic CPU-bound row-wise workload used in performance tests.

## `_results_identical(left, right)`

## `_validate_worker_counts(workers)`

## `_values_equal(left, right)`

## `benchmark_parallel_execution(model, *, nsim=None, chunk_size=None, workers=(1, 2, 4), repeats=1, memory_limit_bytes=None, verify_identical=True, measure_peak_memory=True)`

Benchmark one model across worker counts and report runtime/memory.

A sequential (`workers=1`) baseline is always included for comparison. Runtime is wall-clock seconds; `speedup` and `efficiency` are relative to the sequential baseline mean. `peak_memory_bytes` is the maximum tracemalloc traced allocation in the parent process when enabled.

## `benchmark_parallel_suite(*, worker_counts=(1, 2, 4), repeats=1, small_nsim=10000, small_chunk_size=1000, large_nsim=640, large_chunk_size=80, large_iterations=900, measure_peak_memory=True)`

Run representative small and large benchmarks and return a tidy table.

## `build_benchmark_models(*, small_nsim=10000, large_nsim=640, large_iterations=900)`

Build representative small vectorized and large CPU-row-wise models.

## `estimate_result_memory_bytes(result)`

Estimate stored memory of a SimulationResult in bytes.

Includes NumPy array buffers, scalar values and object-array elements recursively for nested NumPy arrays. Python object overhead is approximate.

## Data import and result export

CSV/XLSX data loading, validation, missing-value handling and hashing.

The data layer is intentionally separate from the simulation engine: it reads tabular input files with pandas, validates column mappings and values, handles missing data explicitly, and computes deterministic file/data/column hashes that can be recorded in run manifests. XLSX support uses the optional `openpyxl` dependency.

## `DataLoadResult = LoadedData`

## `_CSV_SUFFIXES = {'.csv', '.tsv', '.txt'}`

## `_EXCEL_SUFFIXES = {'.xlsx', '.xlsm'}`

## `_MISSING_POLICIES = {'raise': 'raise', 'error': 'raise', 'drop': 'drop', 'drop_rows': 'drop', 'fill': 'fill', 'impute': 'fill'}`

## `__all__ = ['DataLoadResult', 'LoadedData', 'hash_data', 'hash_dataframe', 'load_csv', 'load_data', 'load_excel', 'merge_manifest_input_data']`

## `hash_data = hash_dataframe`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `LoadedData`

Validated tabular data with provenance hashes.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `data` | `DataFrame` | Cleaned and mapped data. |
| `source_path` | `Path` | Source file path. |
| `format` | `{'csv', 'xlsx'}` | Detected or explicitly supplied file format. |
| `sheet_name` | `(str, int or None)` | Excel sheet name/index for XLSX files; `None` for CSV. |
| `columns` | `tuple of str` | Final column names after mapping. |
| `original_columns` | `tuple of str` | Original source column names before mapping. |
| `column_mapping` | `dict` | Mapping of original column names to final column names. |
| `column_hashes` | `dict of str to str` | SHA-256 hashes of each final column's canonical values. |
| `data_hash` | `str` | SHA-256 hash of the canonical table payload (columns and rows). |
| `file_hash` | `str` | SHA-256 hash of the raw source file bytes. |
| `rows` | `int` | Number of rows after missing-value handling. |
| `original_rows` | `int` | Number of rows read before missing-value handling. |
| `missing_counts` | `dict of str to int` | Missing counts per final column before handling. |
| `dropped_rows` | `int` | Number of rows removed by `missing="drop"`. |
| `filled_counts` | `dict of str to int` | Number of values filled per column by `missing="fill"`. |
| `missing_policy` | `str` | Normalized missing-value policy used. |
| `warnings` | `tuple of str` | Deterministic data-handling warnings. |

### `column_hashes`

### `column_mapping`

### `columns`

### `data`

### `data_hash`

### `dropped_rows`

### `file_hash`

### `filled_counts`

### `format`

### `frame`

Return the loaded DataFrame (the same object as `data`).

### `hash`

Alias for :attr:`data_hash`.

### `manifest_entry = to_manifest_entry`

### `missing_counts`

### `missing_policy`

### `original_columns`

### `original_rows`

### `rows`

### `sheet_name`

### `source_path`

### `to_manifest = to_manifest_entry`

### `warnings = ()`

### `__getitem__(column)`

### `__init__(data, source_path, format, sheet_name, columns, original_columns, column_mapping, column_hashes, data_hash, file_hash, rows, original_rows, missing_counts, dropped_rows, filled_counts, missing_policy, warnings=())`

### `__len__()`

### `column_hash(column)`

Return the deterministic manifest-compatible hash for a column.

The hash uses the same canonical payload algorithm as run-manifest model input hashes, so passing `column_values(column)` as a model input value produces the same manifest input hash.

### `column_values(column)`

Return a column as a JSON-friendly Python list.

### `to_manifest_entry(*, base_directory=None)`

Return a JSON-friendly manifest entry for this data source.

### `to_manifest_files(*, base_directory=None)`

Return `{path: entry}` mapping suitable for manifest `files`.

## `_apply_column_mapping(frame, *, columns, column_mapping)`

## `_handle_missing(frame, *, missing, fill_value)`

## `_hash_payload(value)`

Return a SHA-256 hex digest of a canonical JSON payload.

## `_normalize_extra_files(extra, *, base_directory=None)`

## `_plain_cell(value)`

## `_read_raw_table(source, *, format_name, sheet_name, delimiter, encoding, header)`

## `_require_openpyxl()`

## `_resolve_format(source, format)`

## `_sanitize_path(path, base_directory=None)`

Return a relative path when practical, otherwise only the file name.

## `_strict_json_value(value)`

Recursively enforce strict JSON values (no NaN/Infinity, str keys).

## `hash_dataframe(data)`

Return a deterministic SHA-256 hash of a DataFrame or column mapping.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `data` | `(DataFrame, mapping or sequence)` | Table to hash. Mappings are converted to DataFrames; plain sequences become a one-column `value` table. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `str` | SHA-256 hex digest of canonical columns and rows. |

## `load_csv(source, *, delimiter=',', encoding='utf-8', header=None, **kwargs)`

Load a CSV file with the same validation as :func:`load_data`.

## `load_data(source, *, format=None, columns=None, column_mapping=None, sheet_name=0, delimiter=None, encoding='utf-8', header=None, missing='raise', fill_value=None, dtypes=None, required_columns=None, min_rows=0)`

Load, validate and hash a CSV or XLSX data file.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `path - like` | Input file path. Format is inferred from `.csv`/`.tsv`/`.txt` or `.xlsx`/`.xlsm` unless `format` is given. | *required* |
| `format` | `('csv', 'xlsx')` | Explicit format override. | `"csv"` |
| `columns` | `mapping or sequence` | Column mapping (source-\>target names) or sequence of target names matching source columns. | `None` |
| `column_mapping` | `mapping of str to str` | Alias for mapping-valued `columns` (source-\>target names). | `None` |
| `sheet_name` | `str or int` | Worksheet name or index for XLSX files. | `0` |
| `delimiter` | `str` | CSV delimiter; defaults to tab for `.tsv` and comma otherwise. | `None` |
| `encoding` | `str` | CSV text encoding. | `"utf-8"` |
| `header` | `bool or int` | Whether a header row exists. `None` auto-detects a single numeric headerless column; `True` uses the first row as header; `False` reads all rows as data; integers select a zero-based header row. | `None` |
| `missing` | `('raise', 'drop', 'fill')` | Missing-value policy. `raise` reports columns and row indices; `drop` removes incomplete rows with a warning; `fill` fills missing values from `fill_value` (or numeric column means / empty string by default). | `"raise"` |
| `fill_value` | `scalar or mapping` | Fill value(s) for `missing="fill"`; a mapping is keyed by final column name. | `None` |
| `dtypes` | `mapping of str to dtype` | Optional pandas dtype conversions applied after missing handling. | `None` |
| `required_columns` | `str or sequence of str` | Columns that must exist after mapping. | `None` |
| `min_rows` | `int` | Minimum required row count after missing handling. | `0` |

Returns:

| Type | Description |
| --- | --- |
| `LoadedData` | Validated DataFrame with column mapping, hashes and manifest metadata. |

Raises:

| Type | Description |
| --- | --- |
| `FileNotFoundError` | If `source` does not exist. |
| `ImportError` | If an XLSX file is read without the optional `openpyxl` extra. |
| `InvalidParameterError` | If the file cannot be read or validation fails. |

## `load_excel(source, *, sheet_name=0, header=None, **kwargs)`

Load an XLSX worksheet with the same validation as :func:`load_data`.

## `merge_manifest_input_data(base_input_data, extra, *, base_directory=None)`

Merge loaded external data provenance into manifest `input_data`.

Model input node hashes are preserved; external data entries are recorded under `input_data.files` (keyed by relative/sanitized path or mapping key), and explicit mapping `hashes` are merged into `input_data.hashes`.

Deterministic result export utilities for CSV and Parquet outputs.

Exports are written only to explicit caller-provided paths/directories. The module builds tidy per-node sample, summary and optional risk-metric tables while preserving node names, dtypes (where the format supports them), metadata and manifest provenance. Parquet requires the optional `pyarrow` dependency.

## `_FORMAT_ALIASES = {'csv': 'csv', 'parquet': 'parquet', 'pq': 'parquet', 'arrow': 'parquet', 'both': 'both'}`

## `__all__ = ['ExportArtifacts', 'export_csv', 'export_parquet', 'export_results', 'export_risk_metrics', 'export_samples', 'export_summary', 'metadata_payload', 'risk_metrics_dataframe', 'samples_dataframe', 'summary_dataframe', 'write_risk_metrics', 'write_samples', 'write_summary']`

## `export_risk_metrics = write_risk_metrics`

## `export_samples = write_samples`

## `export_summary = write_summary`

## `ExportArtifacts`

Files produced by :func:`export_results`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `output_dir` | `Path` | Explicit output directory. |
| `formats` | `tuple of str` | Normalized export formats (`"csv"` and/or `"parquet"`). |
| `files` | `dict of str to pathlib.Path` | Mapping from written filename (for example `"samples.csv"`) to path. |

### `files`

### `formats`

### `output_dir`

### `__init__(output_dir, formats, files)`

### `to_dict()`

Return a JSON-friendly description of exported files.

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `_cell_for_export(value)`

## `_json_safe(value)`

Convert NumPy and binary values to JSON-friendly Python objects.

## `_normalize_formats(formats)`

## `_require_parquet()`

## `_resolve_export_path(path, *, format, default_name, default_format)`

## `_resolve_nodes(result, nodes)`

## `_resolve_nsim(result, selected)`

## `_sample_series(value, *, nsim, node)`

## `_single_format(format_value)`

## `_strict_json_value(value)`

Recursively enforce strict JSON values (no NaN/Infinity, str keys).

## `_write_frame(frame, target, format_name)`

## `_write_metadata(result, target)`

## `export_csv(result, output_dir, **kwargs)`

Export result artifacts as tidy CSV files into `output_dir`.

## `export_parquet(result, output_dir, **kwargs)`

Export result artifacts as Parquet files into `output_dir`.

## `export_results(result, output_dir, *, formats=('csv',), nodes=None, include_samples=True, include_summary=True, include_risk_metrics=False, include_metadata=True, include_manifest=False, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None, summary_kwargs=None, overwrite=True)`

Export samples, summaries, optional risk metrics and metadata artifacts.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Simulation result to export. | *required* |
| `output_dir` | `path - like` | Explicit output directory. It is created when missing. | *required* |
| `formats` | `str or sequence of str` | Export formats: `"csv"`, `"parquet"` or `"both"` (aliases `pq` and `arrow` are accepted). | `("csv",)` |
| `nodes` | `str or sequence of str` | Nodes to include in sample/summary/risk exports. Defaults to all result nodes for samples and API defaults for summary/risk. | `None` |
| `include_samples` | `bool` | Write `samples.*` and `summary.*` files. | `True` |
| `include_summary` | `bool` | Write `samples.*` and `summary.*` files. | `True` |
| `include_risk_metrics` | `bool` | Write `risk_metrics.*` VaR/CVaR tables. | `False` |
| `include_metadata` | `bool` | Write deterministic `metadata.json` with result/node metadata, checksums and provenance. | `True` |
| `include_manifest` | `bool` | Write `manifest.json` via the result manifest helpers. | `False` |
| `confidence_levels` | `optional` | Forwarded to risk-metric export when enabled. | `(0.95,)` |
| `confidence_level` | `optional` | Forwarded to risk-metric export when enabled. | `(0.95,)` |
| `tail` | `optional` | Forwarded to risk-metric export when enabled. | `(0.95,)` |
| `labels` | `optional` | Forwarded to risk-metric export when enabled. | `(0.95,)` |
| `units` | `optional` | Forwarded to risk-metric export when enabled. | `(0.95,)` |
| `summary_kwargs` | `mapping` | Extra keyword arguments forwarded to `result.summary()`. | `None` |
| `overwrite` | `bool` | If false, fail before overwriting any existing artifact. | `True` |

Returns:

| Type | Description |
| --- | --- |
| `ExportArtifacts` | Output directory, formats and mapping of written filenames to paths. |

## `metadata_payload(result, *, include_timestamps=False)`

Build deterministic result/node metadata for `metadata.json` exports.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Result whose metadata should be summarized. | *required* |
| `include_timestamps` | `bool` | Include run provenance timestamps. Timestamps are excluded by default so identical results produce byte-identical metadata exports; use `include_manifest=True` when full audit timestamps are needed. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | Strict JSON-safe metadata with nodes, checksums and provenance. |

## `risk_metrics_dataframe(result, nodes=None, *, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None)`

Return a risk metrics table (`var_*`/`cvar_*` and metadata).

## `samples_dataframe(result, nodes=None)`

Return per-node sample observations as a typed DataFrame.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Result whose node values should be exported. Defaults to all nodes in result order; pass `nodes=result.output_names` for outputs only. | *required* |
| `nodes` | `str or sequence of str` | Explicit node names to include. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `DataFrame` | One column per node, preserving numeric/boolean dtypes. Ragged/object values are serialized as canonical JSON strings for CSV/Parquet interoperability. |

## `summary_dataframe(result, nodes=None, **kwargs)`

Return the result summary table as a DataFrame (see `result.summary`).

## `write_risk_metrics(result, path, *, nodes=None, format=None, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None)`

Write risk metrics (VaR/CVaR) to an explicit CSV or Parquet file.

## `write_samples(result, path, *, nodes=None, format=None)`

Write per-node samples to an explicit CSV or Parquet file.

## `write_summary(result, path, *, nodes=None, format=None, **summary_kwargs)`

Write the summary table to an explicit CSV or Parquet file.

## Reproducibility and reporting

Run manifests, result checksums and deterministic replay verification.

Every simulation run records provenance on its :class:`SimulationResult` (model identity, input hashes, runtime environment, command line and timestamps). :meth:`SimulationResult.run_manifest` turns that provenance into a versioned JSON-ready manifest with deterministic per-node and overall result checksums, and :func:`write_run_manifest` persists it alongside outputs.

A manifest can be replayed with :func:`replay_manifest`, :meth:`Model.replay` or the `skrisk replay` CLI. Replay verifies the model identity and recomputes the recorded checksums so identical environments reproduce the exact result and mismatches produce structured diagnostics.

## `ENVIRONMENT_SNAPSHOT_FORMAT = 'skrisk-environment-v1'`

## `MANIFEST_FORMAT_VERSION = 1`

## `MANIFEST_KIND = 'skrisk.run-manifest'`

## `REPRODUCIBILITY_PACKAGE_FORMATS = ('zip', 'tar', 'tar.gz')`

## `REPRODUCIBILITY_PACKAGE_KIND = 'skrisk.reproducibility-package'`

## `REPRODUCIBILITY_PACKAGE_VERSION = 1`

## `RESULT_CHECKSUM_ALGORITHM = 'sha256'`

## `RESULT_CHECKSUM_FORMAT = 'skrisk-result-v1'`

## `SCENARIO_MANIFEST_KIND = 'skrisk.scenario-manifest'`

## `_CORE_PACKAGES = (('scikit-risk', 'skrisk'), ('numpy', 'numpy'), ('scipy', 'scipy'), ('pandas', 'pandas'), ('networkx', 'networkx'), ('jsonschema', 'jsonschema'), ('PyYAML', 'yaml'), ('matplotlib', 'matplotlib'))`

## `_INLINE_SECRET_RE = re.compile('(?i)\\b(password|passwd|pwd|secret|token|api[_-]?key|authorization)(\\s*[=:]\\s*)([^\\s,;]+)')`

## `_LOCKFILE_HASH_CACHE = {}`

## `_OPTIONAL_PACKAGES = (('seaborn', 'seaborn'), ('SnakeMD', 'snakemd'))`

## `_PACKAGE_ARCHIVE_ALIASES = {'zip': 'zip', 'tar': 'tar', 'tar.gz': 'tar.gz', 'tar_gz': 'tar.gz', 'targz': 'tar.gz', 'tgz': 'tar.gz', 'gztar': 'tar.gz'}`

## `_PACKAGE_ARCHIVE_SUFFIXES = {'zip': '.zip', 'tar': '.tar', 'tar.gz': '.tar.gz'}`

## `_PACKAGE_CONTROL_FILES = ('package-manifest.json', 'checksums.sha256')`

## `_SECRET_KEY_TOKENS = ('password', 'passwd', 'secret', 'token', 'apikey', 'accesskey', 'privatekey', 'authorization', 'credential', 'clientsecret', 'pwd')`

## `_URL_CREDENTIAL_RE = re.compile('(?i)([a-z][a-z0-9+.-]*://)([^/@\\s]+)@')`

## `_WINDOWS_DRIVE_RE = re.compile('^[A-Za-z]:[\\\\/]')`

## `__all__ = ['ENVIRONMENT_SNAPSHOT_FORMAT', 'MANIFEST_FORMAT_VERSION', 'MANIFEST_KIND', 'REPRODUCIBILITY_PACKAGE_FORMATS', 'REPRODUCIBILITY_PACKAGE_KIND', 'REPRODUCIBILITY_PACKAGE_VERSION', 'RESULT_CHECKSUM_ALGORITHM', 'RESULT_CHECKSUM_FORMAT', 'SCENARIO_MANIFEST_KIND', 'ReplayVerification', 'ReproducibilityPackageArtifacts', 'build_reproducibility_package', 'build_run_manifest', 'environment_snapshot', 'export_reproducibility_package', 'extract_reproducibility_package', 'load_run_manifest', 'manifest_json', 'model_provenance', 'node_checksums', 'replay_manifest', 'result_checksum', 'result_checksum_details', 'sanitize_command', 'sanitize_manifest_data', 'scenario_result_checksum', 'verify_replay', 'verify_reproducibility_package', 'verify_result_against_manifest', 'write_run_manifest']`

## `_sanitize_user_data = sanitize_manifest_data`

## `build_reproducibility_package = export_reproducibility_package`

## `verify_replay = verify_result_against_manifest`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `ReplayMismatchError`

Bases: `SerializationError`

Raised when a manifest replay does not reproduce recorded results.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `verification` | `ReplayVerification or None` | Structured verification report with checksum and environment details. |
| `diagnostics` | `dict or None` | JSON-friendly diagnostics for the failed verification. |

### `diagnostics = verification.to_dict() if verification is not None and hasattr(verification, 'to_dict') else None`

### `verification = verification`

### `__init__(message, *, verification=None)`

## `ReplayVerification`

Structured result of comparing a replay against a run manifest.

### `actual_nodes = ()`

### `environment_differences = ()`

### `environment_matches = None`

### `expected_nodes = ()`

### `manifest_version`

### `matches`

Alias for :attr:`verified`.

### `mismatched_nodes = ()`

### `mismatches = ()`

### `missing_nodes = ()`

### `model_hash_actual = None`

### `model_hash_expected = None`

### `model_hash_matches = None`

### `node_checksums_actual = field(default_factory=dict)`

### `node_checksums_expected = field(default_factory=dict)`

### `ok`

Whether verification passed.

### `replay_duration_seconds = None`

### `replayed_at = None`

### `result_checksum_actual = None`

### `result_checksum_expected = None`

### `result_checksum_matches = None`

### `strict_environment = False`

### `unexpected_nodes = ()`

### `verified`

### `warnings = ()`

### `__bool__()`

### `__init__(manifest_version, verified, model_hash_expected=None, model_hash_actual=None, model_hash_matches=None, result_checksum_expected=None, result_checksum_actual=None, result_checksum_matches=None, expected_nodes=(), actual_nodes=(), missing_nodes=(), unexpected_nodes=(), mismatched_nodes=(), node_checksums_expected=dict(), node_checksums_actual=dict(), environment_matches=None, environment_differences=(), strict_environment=False, mismatches=(), warnings=(), replayed_at=None, replay_duration_seconds=None)`

### `summary()`

Return a human-readable single-paragraph verification summary.

### `to_dict()`

Return a strict JSON-friendly verification report.

## `ReproducibilityPackageArtifacts`

Paths, checksums and metadata for an exported reproducibility package.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `output_dir` | `Path` | Parent directory containing the archive. |
| `archive_path` | `Path` | Path to the deterministic `.zip`, `.tar` or `.tar.gz` archive. |
| `archive_format` | `str` | Normalized archive format: `"zip"`, `"tar"` or `"tar.gz"`. |
| `files` | `tuple of str` | Sorted relative member paths contained in the archive. |
| `checksums` | `dict of str to str` | SHA-256 digests for every archive member (including package control files). |
| `package_manifest` | `dict` | Parsed `package-manifest.json` payload with provenance, layout, environment and per-file checksums. |
| `warnings` | `tuple of str` | Non-fatal packaging warnings (for example skipped input copies). |

### `archive_format`

### `archive_path`

### `checksums`

### `files`

### `manifest`

Alias for :attr:`package_manifest`.

### `output_dir`

### `package_manifest`

### `path`

Alias for :attr:`archive_path`.

### `warnings = ()`

### `__init__(output_dir, archive_path, archive_format, files, checksums, package_manifest, warnings=())`

### `to_dict()`

Return a strict JSON-friendly description of the exported package.

## `SerializationError`

Bases: `SkriskError`

Raised when saving or loading a model fails.

## `_callable_descriptor(value)`

## `_canonical_json(value)`

Return compact key-sorted strict JSON text for `value`.

## `_chunking_section(run_config)`

## `_constant_descriptor(value)`

## `_decode_seed(manifest)`

Decode a manifest seed, including bytes/SeedSequence provenance.

## `_digest_value(value)`

## `_distribution_payload(spec)`

## `_effective_scenario_model(manifest, model)`

Apply a recorded scenario override when replaying on the base model.

## `_encode_seed(seed)`

Encode a supported seed with an explicit type for replay.

## `_environment_differences(expected, actual)`

## `_expected_checksums(manifest)`

## `_find_lockfile(search_paths, base_directory)`

## `_hash_file(path)`

## `_hash_payload(value)`

Return a SHA-256 hex digest of a canonical JSON payload.

## `_input_data_provenance(model, *, explicit_samples=None)`

## `_is_secret_key(key)`

## `_iter_paths(value, prefix='')`

## `_iter_result_items(result)`

## `_json_safe(value)`

Convert NumPy and binary values to JSON-friendly Python objects.

## `_manifest_checksum_conflicts(manifest)`

## `_manifest_model_path(manifest, manifest_path, base_directory)`

## `_manifest_object(source, *, base_directory=None)`

## `_overall_result_checksum(checksums)`

## `_package_version(distribution, module)`

## `_pkg_archive_epoch(manifest)`

## `_pkg_build_citations(model, result, *, metadata, bibliography, manifest)`

## `_pkg_cff_author(details, names)`

## `_pkg_collect_input_data(manifest, root, *, model, manifest_path, input_data_files, include_input_files, max_input_file_bytes, warnings)`

## `_pkg_copy_tree(source, destination)`

## `_pkg_created_at_text(manifest)`

## `_pkg_finalize_package(root, *, package_manifest, manifest)`

## `_pkg_format_cli_seed(value)`

## `_pkg_infer_archive_format(path)`

## `_pkg_is_safe_manifest_relative_path(value)`

## `_pkg_json_text(payload)`

## `_pkg_locate_lockfile(manifest_environment, *, model, manifest_path, lockfile_path, explicit)`

## `_pkg_manifest_datetime(manifest)`

## `_pkg_normalize_archive_format(value)`

## `_pkg_package_version()`

## `_pkg_parse_datetime(value)`

## `_pkg_parse_format_arguments(*, format_value, formats_value, archive_format, report_formats)`

## `_pkg_prepare_environment(manifest, root, *, model, manifest_path, lockfile_path, uv_executable, warnings)`

## `_pkg_read_archive(path)`

## `_pkg_render_readme(*, metadata, manifest, environment, input_payload, citations, archive_format, report_formats, include_report, report_rendered, report_quarto_version, warnings, slug, template_present, model_dag=None)`

## `_pkg_report_commands(*, manifest, archive_format, report_formats, slug, include_report=True)`

## `_pkg_resolve_archive_target(output_path, archive_format, *, slug, directory_target=False)`

## `_pkg_run_external_command(command, *, cwd, timeout)`

## `_pkg_safe_input_member_name(value, *, fallback)`

## `_pkg_secret_filename(name)`

## `_pkg_sha256_bytes(payload)`

## `_pkg_sha256_file(path)`

## `_pkg_slug(value)`

## `_pkg_suffix_archive_format(path)`

## `_pkg_unique_member_name(candidate, used)`

## `_pkg_walk_files(root)`

## `_pkg_write_archive(root, target, *, archive_format, epoch)`

## `_pkg_write_bytes(root, relative, payload)`

## `_pkg_write_json(root, relative, payload)`

## `_pkg_write_text(root, relative, text)`

## `_pkg_zip_date_time(epoch)`

## `_redact_string(value)`

## `_replay_sampling_from_manifest(manifest)`

## `_resolve_manifest_source(source)`

## `_resolve_replay_model(manifest, *, model, model_path, manifest_path, base_directory)`

## `_runtime_encode(value)`

## `_runtime_model_dict(model)`

## `_safe_repr(value)`

## `_sanitize_argument_value(token, base_directory)`

## `_sanitize_path(path, base_directory=None)`

Return a relative path when practical, otherwise only the file name.

## `_static_environment()`

## `_strict_json_value(value)`

Recursively enforce strict JSON values (no NaN/Infinity, str keys).

## `_update_length_prefixed(hasher, payload)`

## `_update_tag(hasher, tag)`

## `_update_value_digest(hasher, value)`

## `_utc_now()`

Return the current UTC timestamp in ISO-8601 `Z` form.

## `_validate_package_member_name(name)`

Validate a safe POSIX relative archive member path.

## `_value_summary(value)`

## `_verification_for_model_mismatch(manifest, *, expected_hash, actual_hash, strict_environment)`

## `build_run_manifest(result, *, base_directory=None)`

Build a versioned, JSON-ready run manifest for `result`.

Existing legacy manifest fields (seed, nsim, sampling, run\_config, outputs, metadata, correlation diagnostics and scenario) remain available alongside the structured provenance, environment, input-data, command, timestamp and checksum sections.

## `build_run_provenance(model, *, run_config=None, started_at=None, completed_at=None, distribution_samples=None, base_directory=None, argv=None)`

Capture JSON-ready provenance for a simulation run.

## `environment_snapshot(*, base_directory=None, lockfile_path=None, search_paths=())`

Return a portable environment snapshot for reproducibility manifests.

The snapshot contains the Python implementation/version, platform details, versions of core and installed optional packages, and the SHA-256 digest of the nearest `uv.lock` (or an explicitly supplied lockfile). It never reads or records environment variables, so secrets are not exported.

## `export_reproducibility_package(model, result, output_path=None, *, output_dir=None, manifest=None, metadata=None, bibliography=None, input_data_files=None, include_input_files=True, max_input_file_bytes=50 * 1024 * 1024, include_report=True, report_formats=None, template_dir=None, brand_file=None, pdf_engine=None, quarto=None, timeout=300.0, audience=None, sections=None, outputs=None, branding=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, include_samples=True, confidence_levels=(0.95,), risk_tail='upper', labels=None, units=None, lockfile_path=None, archive_format=None, format=None, formats=None, uv_executable='uv', overwrite=False)`

Export a self-contained academic reproducibility package archive.

The archive contains a canonical model YAML, run manifest, environment snapshot and `uv export --frozen` requirements/lockfile, input-data hashes and permitted input copies, result summary/sample/risk tables, Quarto report source and rendered report, README with exact reproduction commands, citation metadata and a checksummed package manifest. All members use safe relative paths; secrets/oversized input copies and overwrites are handled explicitly. Exporting the same precomputed `result` repeatedly produces deterministic metadata and archive bytes for fixed artifacts.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Portable model that produced `result`. | *required* |
| `result` | `SimulationResult` | Precomputed simulation result; no simulation is run implicitly. | *required* |
| `output_path` | `str or Path` | Explicit archive file path (`.zip`, `.tar` or `.tar.gz`). If an existing directory is supplied, an archive named `<model-slug>-reproducibility.<ext>` is created inside it. | `None` |
| `output_dir` | `str or Path` | Alias for `output_path`. When supplied as a directory, the archive is created inside it. | `None` |
| `manifest` | `mapping or path` | Run manifest to package. Defaults to `result.run_manifest()`. The packaged copy records the model path `../model/model.yaml` so replay resolves the included model. | `None` |
| `metadata` | `mapping` | Metadata overrides for report rendering and citation metadata. | `None` |
| `bibliography` | `(path, mapping or sequence)` | Bibliography source used by the report and `CITATION.bib`. | `None` |
| `input_data_files` | `mapping or sequence` | Explicit external input files to copy when manifest paths cannot be resolved (or to map archive names to source paths). | `None` |
| `include_input_files` | `bool` | Copy resolvable external input files matching manifest hashes. Missing, secret-looking, unsafe or oversized files are skipped with warnings. | `True` |
| `max_input_file_bytes` | `int or None` | Maximum input-file size to copy; None removes the limit. | `50 MiB` |
| `include_report` | `bool` | Render a Quarto report and package its source. When False, only the packaged Quarto template source is included without rendering. | `True` |
| `report_formats` | `str or sequence of str` | Rendered report formats (`html`, `pdf`, `docx`, `all`; default `html`). PDF uses Quarto's Typst engine unless `pdf_engine` selects LaTeX. | `None` |
| `template_dir` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `brand_file` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `pdf_engine` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `quarto` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `timeout` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `audience` | `str \| None` |  | `None` |
| `sections` | `str \| None` |  | `None` |
| `outputs` | `str \| None` |  | `None` |
| `branding` | `str \| None` |  | `None` |
| `stoplight_thresholds` | `str \| None` |  | `None` |
| `stoplight_tail` | `str \| None` |  | `None` |
| `stoplight_labels` | `str \| None` |  | `None` |
| `include_sensitivity` | `str \| None` |  | `None` |
| `include_figures` | `str \| None` |  | `None` |
| `include_model_dag` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `model_dag` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `confidence_levels` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `risk_tail` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `labels` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `units` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `include_samples` | `bool` | Include `results/samples.csv`; set False for very large runs. | `True` |
| `lockfile_path` | `str or Path` | Explicit `uv.lock` to copy/use for `uv export --frozen`. | `None` |
| `archive_format` | `('zip', 'tar', 'tar.gz')` | Archive format; inferred from `output_path` suffix or defaults to `zip`. | `"zip"` |
| `format` | `str \| None` | Optional convenience aliases accepting report formats and/or archive tokens (for example `"zip"` or `"html,pdf"`). | `None` |
| `formats` | `str \| None` | Optional convenience aliases accepting report formats and/or archive tokens (for example `"zip"` or `"html,pdf"`). | `None` |
| `uv_executable` | `str` | uv executable used for environment export. | `"uv"` |
| `overwrite` | `bool` | Existing archives are protected unless explicitly set to True. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `ReproducibilityPackageArtifacts` | Archive path, format, sorted members, checksums, package manifest and warnings. |

## `extract_reproducibility_package(archive_path, destination, *, overwrite=False)`

Safely extract a verified reproducibility package.

Archive members are validated against absolute paths, `..` traversal, backslashes, duplicate names, links and checksum mismatches before any file is written. Existing non-empty destinations are protected unless `overwrite=True` is passed explicitly.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `archive_path` | `str or Path` | Explicit reproducibility archive path. | *required* |
| `destination` | `str or Path` | Explicit extraction directory. | *required* |
| `overwrite` | `bool` | Allow writing into a non-empty existing directory and replacing files. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `Path` | The extraction directory. |

## `load_run_manifest(source)`

Load and validate the envelope of a JSON run manifest.

`source` may be a path, a text stream, JSON text or an existing mapping. The returned mapping is a deep copy.

## `manifest_json(source, *, indent=2, base_directory=None)`

Serialize a SimulationResult manifest or manifest mapping to JSON.

## `model_provenance(model, *, base_directory=None)`

Return manifest model identity for `model`.

Portable models are hashed with the canonical model hash. Models that contain unregistered Python callables (which cannot be represented in the portable YAML schema) receive a deterministic runtime fingerprint so that every simulated run can still emit a manifest. `hash_kind` distinguishes the two cases.

## `node_checksums(result)`

Return deterministic SHA-256 checksums for every result node value.

## `replay_manifest(source, *, model=None, model_path=None, base_directory=None, verify=True, strict_environment=False)`

Replay a run manifest and verify deterministic reproduction.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `mapping, path, stream or JSON text` | Full run manifest produced by :meth:`SimulationResult.run_manifest` or :func:`build_run_manifest`. | *required* |
| `model` | `Model` | Model to execute. When omitted, the model is loaded from `model_path` or from the relative `model.path` recorded in the manifest. | `None` |
| `model_path` | `path` | Explicit portable YAML model file to load. | `None` |
| `base_directory` | `path` | Base directory used to resolve relative manifest paths (defaults to the manifest file directory, then the current working directory). | `None` |
| `verify` | `bool` | Verify model identity and result checksums. When false, the run is executed without raising on mismatches. | `True` |
| `strict_environment` | `bool` | Treat Python/platform/package/lockfile differences as verification failures. By default environment differences are reported as warnings. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Replayed result with `replay_verification` attached when verification is enabled. |

Raises:

| Type | Description |
| --- | --- |
| `ReplayMismatchError` | If verification detects a model, result or strict-environment mismatch. The structured report is available on `exception.verification` and `exception.diagnostics`. |
| `SerializationError` | If the manifest or model cannot be loaded/resolved. |
| `InvalidParameterError` | If the manifest records a non-replayable explicit-samples run. |

## `result_checksum(result)`

Return the overall deterministic SHA-256 checksum of a result.

## `result_checksum_details(result)`

Return structured result checksums for manifest and verification use.

## `sanitize_command(argv=None, *, base_directory=None)`

Return a JSON-friendly, secret-redacted command description.

Secret-bearing flags (for example `--token`, `--password` or `--api-key=...`) have their values replaced with `[REDACTED]`. Absolute paths outside the working directory are reduced to file names, and paths under the working directory are recorded as relative paths.

## `sanitize_manifest_data(value)`

Redact secret-looking keys and inline credentials from freeform data.

## `scenario_result_checksum(run_manifests)`

Return a deterministic aggregate checksum over scenario run manifests.

## `verify_reproducibility_package(archive_path)`

Verify member path safety, control files and SHA-256 checksums.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `archive_path` | `str or Path` | Explicit `.zip`, `.tar` or `.tar.gz` reproducibility package. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `dict` | JSON-friendly verification report with `valid`, `errors`, `files`, computed `checksums` and parsed `package_manifest`. Unsafe paths, duplicate members, symlinks, missing control files and checksum mismatches are reported as errors. |

## `verify_result_against_manifest(manifest, result, *, model=None, strict_environment=False, replay_duration_seconds=None)`

Compare a replayed result and model against a run manifest.

Returns a :class:`ReplayVerification` instead of raising. Result checksum/model-hash mismatches always fail verification; environment differences are recorded as warnings unless `strict_environment=True`.

## `write_run_manifest(source, path, *, indent=2)`

Write a run manifest as JSON and return the written path.

Versioned report data bundle and Quarto report rendering.

The reporting layer converts a :class:`~skrisk.model.Model`, an already computed :class:`~skrisk.results.SimulationResult` and a run manifest into a versioned, JSON-safe report data contract. It never re-runs simulations: summary, risk, sensitivity and figure data are derived from the supplied result values and manifest, and scenario tables must be supplied as a precomputed scenario comparison.

Rendering copies the packaged Quarto project template into a temporary staging directory, materializes the bundle (JSON, manifest, figures and bibliography) there, invokes the external `quarto` CLI headlessly, and publishes artifacts to an explicit output directory. The current working directory is never modified implicitly. Quarto is an external binary, not a uv-managed Python package.

## `ACADEMIC_REPORT_SECTION_IDS = ('introduction', 'methods', 'model_dag', 'results', 'discussion', 'conclusions', 'appendices', 'bibliography')`

## `MIN_QUARTO_VERSION = '1.6.0'`

## `REPORT_AUDIENCE_PRESETS = {'consulting': REPORT_SECTION_IDS, 'technical': tuple(section for section in REPORT_SECTION_IDS if section != 'executive_summary'), 'academic': ACADEMIC_REPORT_SECTION_IDS}`

## `REPORT_BUNDLE_FILENAME = 'report.json'`

## `REPORT_BUNDLE_KIND = 'skrisk.report-bundle'`

## `REPORT_BUNDLE_VERSION = 1`

## `REPORT_SECTION_IDS = ('cover', 'executive_summary', 'scope_methodology', 'assumptions', 'data_provenance', 'model_dag', 'distributions', 'correlations', 'convergence', 'summary', 'risk_metrics', 'sensitivity', 'scenarios', 'figures', 'provenance', 'appendices', 'bibliography')`

## `REPORT_TEMPLATE_NAMES = ('report', 'academic')`

## `SUPPORTED_REPORT_FORMATS = ('html', 'pdf', 'docx')`

## `_ACADEMIC_SECTION_ALIASES = {**_SECTION_ALIASES, 'introduction': 'introduction', 'intro': 'introduction', 'background': 'introduction', 'methods': 'methods', 'methodology': 'methods', 'method': 'methods', 'results': 'results', 'result': 'results', 'findings': 'results', 'discussion': 'discussion', 'conclusions': 'conclusions', 'conclusion': 'conclusions'}`

## `_ACADEMIC_SECTION_FORMATTERS = {'introduction': _format_section_academic_introduction, 'methods': _format_section_academic_methods, 'results': _format_section_academic_results, 'discussion': _format_section_academic_discussion, 'conclusions': _format_section_academic_conclusions, 'appendices': _format_section_academic_appendices, 'bibliography': _format_section_academic_bibliography}`

## `_DEFAULT_BRANDING = {'name': 'scikit-risk', 'logo': None, 'logo_alt': 'scikit-risk logo', 'logo_width': '18%', 'colors': {'primary': '#ef3332', 'secondary': '#fe9506', 'accent': '#05071e', 'muted': '#6c757d'}, 'typography': {}, 'contact': {}, 'footer': None, 'classification': None}`

## `_DEFAULT_MODEL_DAG_CONFIG = {'enabled': True, 'theme': 'light', 'show_params': True, 'compact': False, 'include_validation': True, 'title': None, 'caption': None, 'alt_text': None}`

## `_JUPYTER_INSTALL_GUIDANCE = "Executable academic manuscript rendering requires a Jupyter kernel in the active project Python environment (ipykernel and the jupyter executable). Install the opt-in extra with 'uv sync --extra execute' (or 'uv add ipykernel') and run the render from 'uv run ...'."`

## `_MIN_QUARTO_VERSION_TUPLE = (1, 6, 0)`

## `_MODEL_DAG_FIGURE_PNG_PATH = f'figures/{_MODEL_DAG_PNG_FILENAME}'`

## `_MODEL_DAG_FIGURE_SVG_PATH = f'figures/{_MODEL_DAG_SVG_FILENAME}'`

## `_MODEL_DAG_NODE_COLOR_NAMES = {'input': 'blue', 'distribution': 'purple', 'formula': 'teal', 'operation': 'indigo', 'output': 'orange', 'missing': 'red'}`

## `_MODEL_DAG_PNG_FILENAME = 'model_dag.png'`

## `_MODEL_DAG_PNG_PATH = _MODEL_DAG_PNG_FILENAME`

## `_MODEL_DAG_SVG_FILENAME = 'model_dag.svg'`

## `_MODEL_DAG_SVG_PATH = _MODEL_DAG_SVG_FILENAME`

## `_PACKAGED_TEMPLATE_REPORT_DEFAULTS = {'logo': 'logo.png', 'logo_alt': 'scikit-risk logo', 'logo_width': '18%', 'footer': 'Generated with scikit-risk.'}`

## `_PDF_ENGINE_ALIASES = {'typst': 'typst', 'latex': 'latex', 'xelatex': 'xelatex', 'lualatex': 'lualatex', 'tectonic': 'tectonic', 'pdflatex': 'pdflatex'}`

## `_QUARTO_BRAND_KEYS = {'meta', 'logo', 'color', 'typography', 'defaults'}`

## `_QUARTO_INSTALL_GUIDANCE = "Quarto is an external binary and is not installed by uv or pip. Install it from https://quarto.org/docs/get-started/ and ensure the 'quarto' executable is on PATH (or pass quarto='/path/to/quarto')."`

## `_REPORT_BIBLIOGRAPHY_FILENAME = 'references.bib'`

## `_REPORT_CSL_FILENAME = 'citation-style.csl'`

## `_REPORT_MANIFEST_FILENAME = 'manifest.json'`

## `_REQUIRED_CONTRACT_SECTIONS = ('kind', 'format_version', 'generated_by', 'metadata', 'model', 'run', 'tables', 'figures', 'bibliography', 'provenance')`

## `_SECTION_ALIASES = {'cover': 'cover', 'title': 'cover', 'executive_summary': 'executive_summary', 'executive': 'executive_summary', 'summary_executive': 'executive_summary', 'scope_methodology': 'scope_methodology', 'scope': 'scope_methodology', 'methodology': 'scope_methodology', 'assumptions': 'assumptions', 'limitations': 'assumptions', 'data_provenance': 'data_provenance', 'data': 'data_provenance', 'provenance_data': 'data_provenance', 'model_dag': 'model_dag', 'dag': 'model_dag', 'model_graph': 'model_dag', 'model_structure': 'model_dag', 'structure': 'model_dag', 'distributions': 'distributions', 'model_specification': 'distributions', 'correlations': 'correlations', 'convergence': 'convergence', 'summary': 'summary', 'results': 'summary', 'results_summary': 'summary', 'risk_metrics': 'risk_metrics', 'risk': 'risk_metrics', 'stoplight': 'risk_metrics', 'sensitivity': 'sensitivity', 'tornado': 'sensitivity', 'scenarios': 'scenarios', 'figures': 'figures', 'plots': 'figures', 'provenance': 'provenance', 'reproducibility': 'provenance', 'appendices': 'appendices', 'appendix': 'appendices', 'bibliography': 'bibliography', 'references': 'bibliography', 'citations': 'bibliography'}`

## `_SECTION_FILES = {'cover': 'cover.qmd', 'executive_summary': 'executive_summary.qmd', 'scope_methodology': 'scope_methodology.qmd', 'assumptions': 'assumptions.qmd', 'data_provenance': 'data_provenance.qmd', 'model_dag': 'model_dag.qmd', 'distributions': 'distributions.qmd', 'correlations': 'correlations.qmd', 'convergence': 'convergence.qmd', 'summary': 'summary.qmd', 'risk_metrics': 'risk_metrics.qmd', 'sensitivity': 'sensitivity.qmd', 'scenarios': 'scenarios.qmd', 'figures': 'figures.qmd', 'provenance': 'provenance.qmd', 'appendices': 'appendices.qmd', 'bibliography': 'bibliography.qmd', 'introduction': 'introduction.qmd', 'methods': 'methods.qmd', 'results': 'results.qmd', 'discussion': 'discussion.qmd', 'conclusions': 'conclusions.qmd'}`

## `_SECTION_FORMATTERS = {'cover': _format_section_cover, 'executive_summary': _format_section_executive_summary, 'scope_methodology': _format_section_scope_methodology, 'assumptions': _format_section_assumptions, 'data_provenance': _format_section_data_provenance, 'model_dag': _format_section_model_dag, 'distributions': _format_section_distributions, 'correlations': _format_section_correlations, 'convergence': _format_section_convergence, 'summary': _format_section_summary, 'risk_metrics': _format_section_risk, 'sensitivity': _format_section_sensitivity, 'scenarios': _format_section_scenarios, 'figures': _format_section_figures, 'provenance': _format_section_provenance, 'appendices': _format_section_appendices, 'bibliography': _format_section_bibliography}`

## `_SUPPORTED_FORMATS = {'html': '.html', 'pdf': '.pdf', 'docx': '.docx'}`

## `_TEMPLATE_RESOURCES = {'report': ('templates', 'quarto', 'report'), 'academic': ('templates', 'quarto', 'academic')}`

## `_TYPST_INSTALL_GUIDANCE = "PDF rendering with Quarto's Typst engine requires the external 'typst' CLI, which is not installed by uv or pip. Install Typst from https://github.com/typst/typst/releases and ensure 'typst' is on PATH, or pass pdf_engine='latex' with a LaTeX installation."`

## `__all__ = ['ACADEMIC_REPORT_SECTION_IDS', 'MIN_QUARTO_VERSION', 'REPORT_AUDIENCE_PRESETS', 'REPORT_BUNDLE_FILENAME', 'REPORT_BUNDLE_KIND', 'REPORT_BUNDLE_VERSION', 'REPORT_SECTION_IDS', 'REPORT_TEMPLATE_NAMES', 'SUPPORTED_REPORT_FORMATS', 'ReportArtifacts', 'ReportBundle', 'build_report_bundle', 'copy_report_template', 'find_quarto', 'load_report_bundle', 'quarto_version', 'render_report', 'render_report_bundle', 'write_report_bundle']`

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `ModelDAG`

Shared deterministic model DAG payload used by renderers and the UI.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `nodes, edges` | `tuple` | Ordered node and edge payloads in model declaration order. |
| `width, height` | `float` | Diagram canvas size in layout units. |
| `error_count, warning_count` | `int` | Validation issue counts. |
| `has_cycle` | `bool` | Whether the dependency graph contains (or reports) a cycle. |
| `title, subtitle, description` | `str` | Model display metadata. |
| `metadata` | `dict` | Strict JSON-safe copy of model metadata. |
| `units` | `dict` | Node-to-unit mapping from model metadata. |
| `validation` | `dict` | Validation summary with error/warning issue payloads. |
| `layout` | `dict` | Layout metadata (direction, spacing, layer count and algorithm). |
| `legend` | `tuple of dict` | Shared visual vocabulary entries for node kinds, badges and edges. |
| `diff` | `dict or None` | Structured diff summary (statuses, changed fields, counts and added/removed/changed/unchanged node/edge lists) when built with :func:`diff_model_dags`. |

### `description = ''`

### `diff = None`

### `edges`

### `error_count = 0`

### `has_cycle = False`

### `height`

### `layout = field(default_factory=dict)`

### `legend = ()`

### `metadata = field(default_factory=dict)`

### `node_map`

Return a mapping from node name to node payload.

### `nodes`

### `output_names`

Names of output nodes in declaration order.

### `subtitle = ''`

### `title = ''`

### `units = field(default_factory=dict)`

### `valid`

Whether the payload contains no validation errors.

### `validation = field(default_factory=dict)`

### `warning_count = 0`

### `width`

### `__init__(nodes, edges, width, height, error_count=0, warning_count=0, has_cycle=False, title='', subtitle='', description='', metadata=dict(), units=dict(), validation=dict(), layout=dict(), legend=(), diff=None)`

### `from_dict(data)`

Reconstruct a :class:`ModelDAG` payload from :meth:`to_dict`.

### `to_dict()`

Return a strict JSON-safe dictionary representation.

## `ReportArtifacts`

Paths and metadata for generated report artifacts.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `output_dir` | `Path` | Explicit output directory. |
| `report_json` | `Path` | Path to the versioned report data contract (`report.json`). |
| `manifest_path` | `Path` | Path to the copied run manifest (`manifest.json`). |
| `bibliography_path` | `Path` | Path to the generated BibTeX bibliography (`references.bib`). |
| `figures` | `tuple of pathlib.Path` | Paths to materialized figure files declared by the contract. |
| `rendered` | `dict of str to pathlib.Path` | Mapping of rendered format name (for example `"html"`) to output file path. Empty for bundle-only writes. |
| `project_dir` | `Path or None` | Copied Quarto project source directory when `keep_source=True`. |
| `command` | `tuple of str` | First Quarto command executed for rendering, or empty for bundle-only writes. |
| `commands` | `tuple of tuple of str` | All Quarto commands executed, one per rendered format. |
| `quarto_version` | `str or None` | Detected Quarto CLI version used for rendering. |
| `model_dag_svg, model_dag_png` | `Path or None` | Staged print-friendly model DAG vector/raster assets when enabled. |
| `model_dag_assets` | `tuple of pathlib.Path` | All materialized model DAG asset copies (root and figures paths). |

### `bibliography_path`

### `command = ()`

### `commands = ()`

### `figures = ()`

### `manifest_path`

### `model_dag_assets = ()`

### `model_dag_png = None`

### `model_dag_svg = None`

### `output_dir`

### `project_dir = None`

### `quarto_version = None`

### `rendered = field(default_factory=dict)`

### `report_json`

### `__init__(output_dir, report_json, manifest_path, bibliography_path, figures=(), rendered=dict(), project_dir=None, command=(), commands=(), quarto_version=None, model_dag_svg=None, model_dag_png=None, model_dag_assets=())`

### `to_dict()`

Return a JSON-friendly mapping of artifact paths and metadata.

## `ReportBundle`

Versioned report data contract.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `data` | `dict` | JSON-safe contract mapping. Use :func:`build_report_bundle` to create a populated contract; use :meth:`from_dict`, :meth:`from_json` or :func:`load_report_bundle` to validate an existing contract. | *required* |

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `data` | `dict` | Deep-copied contract content. The top-level sections are `kind`, `format_version`, `generated_by`, `metadata`, `model`, `run`, `tables`, `figures`, `bibliography` and `provenance`. |

### `bibliography`

Bibliography metadata and entries.

### `branding`

Branding configuration (logo, colors, typography, contact, footer).

### `data`

### `figures`

Figure descriptors in deterministic contract order.

### `format_version`

Contract format version.

### `kind`

Contract kind identifier (`"skrisk.report-bundle"`).

### `layout`

Selected audience, preset and ordered report sections.

### `metadata`

Normalized report metadata and assumptions.

### `model_dag`

Optional model-DAG diagram descriptor, when present.

### `provenance`

Model, result, manifest and environment provenance.

### `tables`

Structured report tables (distributions, correlations, summaries, ...).

### `__init__(data)`

### `from_dict(data)`

Validate and construct a report bundle from a mapping.

### `from_json(text)`

Parse and validate a report bundle from JSON text.

### `to_dict()`

Return a deep copy of the JSON-safe contract mapping.

### `to_json(*, indent=2, sort_keys=True)`

Serialize the contract to deterministic strict JSON text.

## `SerializationError`

Bases: `SkriskError`

Raised when saving or loading a model fails.

## `_academic_abstract_text(data)`

## `_academic_citation_marker(data)`

## `_academic_figure_id(figure)`

## `_academic_keywords(data)`

## `_apply_branding_model_dag_config(data, branding)`

## `_apply_branding_options(target, options, *, skip_none=False)`

## `_apply_model_dag_override(config, value, *, context)`

## `_apply_model_dag_override_to_descriptor(descriptor, *, include_model_dag=None, model_dag=None)`

## `_apply_quarto_brand_colors(quarto_brand, colors)`

## `_bib_escape(text)`

## `_bibtex_from_bibliography(bibliography)`

## `_branding_from_mapping(value, *, base=None)`

## `_build_bibliography(metadata, bibliography)`

## `_build_figures(result, summary_records, sensitivity_runtime, *, include_figures, figure_format, outputs=None)`

## `_build_model_dag_descriptor(model, metadata, config, *, model_provenance=None, manifest_data=None)`

## `_bundle_with_layout(bundle, *, audience, sections)`

## `_confidence_suffix(level)`

## `_contact_rows(contact)`

## `_convergence_records(summary_records)`

## `_copy_bundle_with_data(bundle, data)`

## `_copy_staged_logo(value, *, base_dir, project_dir, search_dirs)`

## `_copy_template(template_dir, destination, *, template='report')`

## `_copy_traversable(source, destination)`

## `_copy_tree_contents(source, destination)`

## `_custom_template_report_options(template_report)`

## `_deep_merge_mapping(base, override)`

## `_distribution_record(model, result, name, *, labels, units)`

## `_extract_brand_colors(quarto_brand, report_options=None)`

## `_figure_markdown(figure)`

## `_format_academic_execution_block(*, executable)`

## `_format_section_academic_appendices(data, *, executable=False)`

## `_format_section_academic_bibliography(data)`

## `_format_section_academic_conclusions(data)`

## `_format_section_academic_discussion(data)`

## `_format_section_academic_introduction(data)`

## `_format_section_academic_methods(data)`

## `_format_section_academic_results(data)`

## `_format_section_appendices(data)`

## `_format_section_assumptions(data)`

## `_format_section_bibliography(data)`

## `_format_section_convergence(data)`

## `_format_section_correlations(data)`

## `_format_section_cover(data)`

## `_format_section_data_provenance(data)`

## `_format_section_distributions(data)`

## `_format_section_executive_summary(data)`

## `_format_section_figures(data)`

## `_format_section_model_dag(data)`

## `_format_section_provenance(data)`

## `_format_section_risk(data)`

## `_format_section_scenarios(data)`

## `_format_section_scope_methodology(data)`

## `_format_section_sensitivity(data)`

## `_format_section_summary(data)`

## `_generate_sections(data, *, executable=False)`

## `_is_academic_layout(data)`

## `_json_text(payload)`

## `_load_csl(source)`

## `_manifest_from_result_or_input(result, manifest)`

## `_markdown_table(headers, rows, *, caption=None, label=None, source=None)`

## `_materialize_bundle(bundle, target_root, *, result=None, model=None)`

## `_materialize_csl(bibliography, target_root)`

## `_materialize_model_dag_assets(data, target_root, *, model, source_root)`

## `_md_cell(value)`

## `_model_dag_artifact_paths(descriptor, output_root)`

## `_model_dag_asset_descriptors(enabled)`

## `_model_dag_asset_specs(descriptor)`

## `_model_dag_bool(value, *, field)`

## `_model_dag_legend(dag)`

## `_node_records(model, result)`

## `_normalize_audience(audience)`

## `_normalize_authors(value)`

## `_normalize_bibliography_entry(value, *, index)`

## `_normalize_contact(value)`

## `_normalize_contract_branding(model, metadata, branding)`

## `_normalize_correlations(model)`

## `_normalize_layout(audience, sections)`

## `_normalize_metadata(model, result, *, metadata, assumptions, manifest_metadata=None)`

## `_normalize_pdf_engine(pdf_engine)`

## `_normalize_report_formats(value)`

## `_normalize_scenarios(scenarios)`

## `_normalize_sections(sections, *, audience='consulting')`

## `_normalize_sensitivity(result, sensitivity, *, include_sensitivity, outputs=None)`

## `_normalize_string_list(value, *, name)`

## `_normalize_template_name(template)`

## `_notify_report_progress(progress, message)`

## `_package_version()`

## `_parse_bibtex_entries(text)`

## `_parse_brand_document(source)`

## `_parse_quarto_version(version)`

## `_placeholder(text)`

## `_preflight_report_render(output_dir, *, format_value, formats_value, pdf_engine, template_dir, brand_file, quarto, overwrite, run_executable=False)`

## `_prepare_branding(bundle, brand_source, project_dir)`

## `_primary_risk_keys(risk_records, analysis)`

## `_process_report_qmd(path, data, *, executable=False)`

## `_quarto_render_spec(format_name, pdf_engine)`

## `_render_bundle_impl(bundle, output_path, *, template_dir, template_kind, brand_file, format_names, pdf_engine, executable, version, timeout, keep_source, result, model=None, run_executable=False, progress=None)`

## `_render_figure(figure, *, result, sensitivity_runtime, target, source_root)`

## `_require_jupyter_kernel()`

## `_require_typst()`

## `_resolve_model_dag_config(model, metadata, branding, *, include_model_dag=None, model_dag=None)`

## `_resolve_report_formats(format_value, formats_value)`

## `_resolve_report_outputs(result, outputs)`

## `_resolve_template_selection(template, audience)`

## `_run_quarto_render(project_dir, *, executable, format_name, pdf_engine, timeout, environment=None, run_executable=False)`

## `_safe_relative_path(root, relative)`

## `_selected_sections(data)`

## `_source_caption(caption, source)`

## `_source_date_epoch(bundle)`

## `_stage_brand_logo_value(value, *, base_dir, project_dir, search_dirs)`

## `_strict_json_value(value)`

Recursively enforce strict JSON values (no NaN/Infinity, str keys).

## `_string_or_none(value)`

## `_summary_percentile(record, key)`

## `_update_quarto_project(project_dir, *, executable=False, csl_filename=None)`

## `_validate_brand_source(brand_file)`

## `_validate_output_directory(output_dir, *, overwrite, label='output_dir')`

## `_validate_quarto_version(version)`

## `_validate_template_dir(template_dir)`

## `_version_for_executable(executable)`

## `_write_executable_model(project_dir, bundle, *, model=None)`

## `_write_json_file(path, payload)`

## `_write_sections(data, project_dir, *, executable=False)`

## `build_model_dag(model, report=None, *, title=None)`

Build the deterministic shared DAG payload for a model.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model whose nodes, dependency mappings, metadata and validation state should be represented. | *required* |
| `report` | `ValidationReport` | Precomputed validation report. When omitted, the model is validated using :func:`skrisk.services.validate_model_object`. | `None` |
| `title` | `str` | Diagram title override. Defaults to model metadata `title`, `name` or `"Model DAG"`. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ModelDAG` | JSON-safe graph payload with deterministic layered left-to-right coordinates, edge route paths, summaries, units, legend entries and validation annotations. |

## `build_report_bundle(model, result, *, manifest=None, metadata=None, assumptions=None, bibliography=None, csl=None, sensitivity=None, scenarios=None, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, confidence_levels=(0.95,), risk_tail='upper', labels=None, units=None, summary_options=None, figure_format='png', audience=None, sections=None, outputs=None, branding=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None)`

Build a versioned, JSON-safe report data bundle without running simulations.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model that produced `result`. Used for node/distribution/correlation tables, metadata and assumptions. | *required* |
| `result` | `SimulationResult` | Precomputed simulation result. Summary, risk, sensitivity and figure data are derived from its stored values only. | *required* |
| `manifest` | `mapping or path` | Run manifest to record in provenance. Defaults to `result.run_manifest()`. | `None` |
| `metadata` | `mapping` | Metadata overrides merged over model/result metadata (title, subtitle, description, authors, organization, client, date, version, keywords, assumptions, limitations, citations, ...). | `None` |
| `assumptions` | `str or sequence of str` | Explicit assumptions overriding model metadata. | `None` |
| `bibliography` | `(path, str, mapping or sequence)` | Bibliography source. A `.bib` file is parsed and retained, strings become citation entries, mappings/sequences provide structured entries or entries with `id`, `title`, `authors` and `year` fields. Defaults to citations merged from the model, result and run-manifest metadata. | `None` |
| `csl` | `path - like or mapping` | Optional Citation Style Language (`.csl`) style file staged as `citation-style.csl` and recorded in the bibliography contract. | `None` |
| `sensitivity` | `(SensitivityResult, sequence or mapping)` | Precomputed local sensitivity results. When omitted and `include_sensitivity=True`, local sensitivity is derived from the precomputed result values for each output (never by re-running a simulation). | `None` |
| `scenarios` | `ScenarioComparison or sequence` | Precomputed scenario comparison (for example from :func:`skrisk.scenarios.run_scenarios`). Scenario comparisons are never executed implicitly. | `None` |
| `include_sensitivity` | `bool` | Derive local sensitivity tables from the result when `sensitivity` is not supplied. | `True` |
| `include_figures` | `bool` | Include histogram/tornado figure descriptors for numeric outputs. | `True` |
| `include_model_dag` | `bool` | Explicitly enable or suppress the model DAG diagram and section. Defaults to report settings/branding configuration or enabled. | `None` |
| `model_dag` | `mapping or bool` | Model DAG configuration override (`enabled`, `theme`, `show_params`, `compact`, `include_validation`, `title`, `caption`, `alt_text`) or boolean suppression. | `None` |
| `confidence_levels` | `float or sequence of float` | Confidence levels for VaR/CVaR risk metrics. | `(0.95,)` |
| `risk_tail` | `('upper', 'lower')` | Tail used for risk metrics. | `"upper"` |
| `labels` | `mapping` | Display labels and units forwarded to risk metrics and tables. | `None` |
| `units` | `mapping` | Display labels and units forwarded to risk metrics and tables. | `None` |
| `summary_options` | `mapping` | Keyword options forwarded to `result.summary()`. | `None` |
| `figure_format` | `('png', 'svg', 'pdf')` | Figure file format descriptor extension. | `"png"` |
| `audience` | `('consulting', 'technical', 'academic')` | Section preset used when `sections` is not supplied. Defaults to consulting (all sections including the executive summary); technical omits the executive summary; academic selects the scholarly manuscript sections (introduction, methods, results, discussion, conclusions, appendices, bibliography). | `"consulting"` |
| `sections` | `str or sequence of str` | Explicit ordered section selection overriding `audience`. Accepts canonical IDs, `-`/`_` aliases, comma-separated strings or `"all"`. | `None` |
| `outputs` | `str or sequence of str` | Output node names to include in summary, risk, stoplight, sensitivity and figure tables. Defaults to all declared outputs. | `None` |
| `branding` | `mapping` | Branding overrides (name, logo, colors, typography, contact, footer, classification) merged with model metadata/report settings. | `None` |
| `stoplight_thresholds` | `float or sequence of float` | Strictly increasing cut points for stoplight probability bands. When omitted the stoplight table is empty and renders a clear placeholder. | `None` |
| `stoplight_tail` | `('upper', 'lower')` | Tail used for stoplight probabilities; defaults to `risk_tail`. | `"upper"` |
| `stoplight_labels` | `sequence of str or mapping` | Band labels or output-node display labels for stoplight records. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ReportBundle` | Versioned contract object with runtime result/sensitivity references for later figure materialization (runtime references are not part of the serialized contract). |

## `copy_report_template(destination, *, template='report', overwrite=False)`

Copy a packaged Quarto report template to an explicit directory.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `destination` | `str or Path` | Explicit directory where the template files will be copied. This is the extension point for customizing `_quarto.yml`, `brand.yml`, `styles.css` or `report.qmd` before passing the directory as `template_dir` to :func:`render_report`. | *required* |
| `template` | `('report', 'academic')` | Packaged template to copy. `"academic"` copies the scholarly manuscript template with abstract, methods, results, discussion, conclusions, appendix and bibliography structure. Aliases `"default"`/`"consulting"` map to `"report"` and `"manuscript"` maps to `"academic"`. | `"report"` |
| `overwrite` | `bool` | Allow copying into a non-empty existing directory. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `Path` | The destination directory containing the copied template. |

## `find_quarto(quarto=None)`

Locate the external `quarto` CLI executable.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `quarto` | `str or Path` | Explicit executable name or path. Defaults to `"quarto"` on PATH. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `str` | Resolved executable path. |

Raises:

| Type | Description |
| --- | --- |
| `FileNotFoundError` | If Quarto is not available, with installation guidance. |
| `InvalidParameterError` | If an empty executable path is supplied. |

## `load_report_bundle(source)`

Load and validate a versioned report bundle from disk or text.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(path, str, bytes, stream or mapping)` | `report.json` path, JSON text/bytes, readable text stream or an already-decoded mapping. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `ReportBundle` | Validated bundle. When loaded from a file, the source directory is remembered so figure files can be copied during re-rendering. |

## `load_run_manifest(source)`

Load and validate the envelope of a JSON run manifest.

`source` may be a path, a text stream, JSON text or an existing mapping. The returned mapping is a deep copy.

## `quarto_version(quarto=None)`

Return the installed Quarto CLI version string.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `quarto` | `str or Path` | Explicit executable name or path. Defaults to `"quarto"` on PATH. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `str` | Version reported by `quarto --version`. |

## `render_model_dag(source, format='unicode', *, title=None, theme='light', show_params=True, compact=False, include_validation=True)`

Render a model or DAG payload as text, Mermaid, SVG or PNG.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(ModelDAG, Model or mapping)` | Shared DAG payload (for example from :func:`build_model_dag`), an in-memory model converted with :func:`build_model_dag`, or a serialized DAG mapping accepted by :meth:`ModelDAG.from_dict`. | *required* |
| `format` | `('unicode', 'ascii', 'mermaid', 'svg', 'png')` | Renderer to use. `"text"`/`"terminal"` alias `"unicode"` and `"mmd"` aliases `"mermaid"`. PNG output is returned as bytes; all other formats return text. | `"unicode"` |
| `title` | `str` | Diagram title override. When `source` is a model this is forwarded to :func:`build_model_dag`. | `None` |
| `theme` | `('light', 'dark', 'brand')` | Palette used by Mermaid/SVG/PNG renderers. Terminal renderers are uncolored and deterministic. | `"light"` |
| `show_params` | `bool` | Include compact distribution parameter, formula, operation mapping and input value summaries. Disable for a parameter-free overview. | `True` |
| `compact` | `bool` | Use condensed labels/layout content suitable for quick inspection or dense diagrams. | `False` |
| `include_validation` | `bool` | Include validation summary/issue details. When false the diagram still carries node error/warning badges but omits the textual validation summary and issue list. | `True` |

Returns:

| Type | Description |
| --- | --- |
| `str or bytes` | Deterministic rendered output: text for `unicode`, `ascii`, `mermaid` and `svg`; PNG bytes for `png`. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source, format, theme or options are invalid. |

## `render_report(model, result, output_dir, *, manifest=None, template_dir=None, template=None, brand_file=None, format=None, formats=None, pdf_engine=None, quarto=None, timeout=300.0, overwrite=True, keep_source=False, metadata=None, assumptions=None, bibliography=None, csl=None, executable=False, sensitivity=None, scenarios=None, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, confidence_levels=(0.95,), risk_tail='upper', labels=None, units=None, summary_options=None, figure_format='png', audience=None, sections=None, outputs=None, branding=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, progress=None)`

Build and render a Quarto report from a precomputed simulation result.

This is the high-level reporting entry point. It never invokes `model.run()`; all numbers are derived from the supplied `result` and run manifest. One call can render HTML, Typst/LaTeX PDF and DOCX from the same report bundle. Rendering is staged in a temporary directory and published to `output_dir`; nothing is written to the current working directory implicitly.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model that produced `result`. | *required* |
| `result` | `SimulationResult` | Precomputed simulation result. | *required* |
| `output_dir` | `str or Path` | Explicit output directory for bundle files and rendered reports. | *required* |
| `manifest` | `mapping or path` | Run manifest; defaults to `result.run_manifest()`. | `None` |
| `template_dir` | `str or Path` | Custom Quarto template directory; see :func:`copy_report_template` and the reporting guide. | `None` |
| `template` | `('report', 'academic')` | Packaged template name. Defaults to `report`; `academic` selects the scholarly manuscript template (and defaults `audience` to `academic` when not supplied). | `"report"` |
| `brand_file` | `(str, Path or mapping)` | Brand YAML file or mapping overriding the staged `brand.yml`. | `None` |
| `format` | `str, sequence of str or None` | Backward-compatible single format or sequence alias for `formats`. | `None` |
| `formats` | `str, sequence of str or None` | Output formats: `html`, `pdf`, `docx` or `all` (default: `html`). PDF defaults to Quarto's Typst engine. | `None` |
| `pdf_engine` | `str` | PDF engine: `typst` (default), `latex` or explicit LaTeX engine. | `None` |
| `quarto` | `str or Path` | Explicit Quarto executable path. | `None` |
| `timeout` | `float` | Quarto render timeout in seconds per format. | `300.0` |
| `overwrite` | `bool` | If false, fail before rendering when `output_dir` is non-empty. | `True` |
| `keep_source` | `bool` | Copy the staged Quarto source to `output_dir/quarto-source`. | `False` |
| `metadata` | `Mapping[str, Any] \| None` |  | `None` |
| `assumptions` | `Mapping[str, Any] \| None` |  | `None` |
| `bibliography` | `Mapping[str, Any] \| None` |  | `None` |
| `csl` | `Mapping[str, Any] \| None` |  | `None` |
| `sensitivity` | `Mapping[str, Any] \| None` |  | `None` |
| `scenarios` | `Mapping[str, Any] \| None` |  | `None` |
| `include_sensitivity` | `bool` |  | `True` |
| `include_figures` | `bool` |  | `True` |
| `include_model_dag` | `bool` |  | `True` |
| `model_dag` | `bool` |  | `True` |
| `confidence_levels` | `Sequence[float] \| float` |  | `(0.95,)` |
| `risk_tail` | `Sequence[float] \| float` |  | `(0.95,)` |
| `labels` | `Sequence[float] \| float` |  | `(0.95,)` |
| `units` | `Sequence[float] \| float` |  | `(0.95,)` |
| `summary_options` | `Sequence[float] \| float` |  | `(0.95,)` |
| `figure_format` | `str` |  | `'png'` |
| `audience` | `str` |  | `'png'` |
| `sections` | `str` |  | `'png'` |
| `outputs` | `str` |  | `'png'` |
| `branding` | `str` |  | `'png'` |
| `stoplight_thresholds` | `Sequence[float] \| float \| None` | Forwarded to :func:`build_report_bundle`. `audience` selects the consulting (default), technical or academic section preset; `sections` overrides it with an ordered selection; `outputs` restricts tables and figures to chosen nodes; `branding` supplies programmatic brand overrides; `csl` styles the bibliography; stoplight thresholds add Green/Yellow/Red probability bands. | `None` |
| `stoplight_tail` | `Sequence[float] \| float \| None` | Forwarded to :func:`build_report_bundle`. `audience` selects the consulting (default), technical or academic section preset; `sections` overrides it with an ordered selection; `outputs` restricts tables and figures to chosen nodes; `branding` supplies programmatic brand overrides; `csl` styles the bibliography; stoplight thresholds add Green/Yellow/Red probability bands. | `None` |
| `stoplight_labels` | `Sequence[float] \| float \| None` | Forwarded to :func:`build_report_bundle`. `audience` selects the consulting (default), technical or academic section preset; `sections` overrides it with an ordered selection; `outputs` restricts tables and figures to chosen nodes; `branding` supplies programmatic brand overrides; `csl` styles the bibliography; stoplight thresholds add Green/Yellow/Red probability bands. | `None` |
| `executable` | `bool` | Opt-in executable academic manuscript mode. Replays the portable model through a Jupyter kernel in the project uv environment, verifies the manifest and requires the optional `execute` extra. Default rendering always uses precomputed results with `--no-execute`. | `False` |
| `progress` | `callable` | Optional callback receiving human-readable stage messages while building, rendering and publishing the report. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ReportArtifacts` | Paths to `report.json`, `manifest.json`, `references.bib`, figures, rendered reports per format and optional project source. |

## `render_report_bundle(bundle, output_dir, *, template_dir=None, template=None, brand_file=None, format=None, formats=None, pdf_engine=None, quarto=None, timeout=300.0, overwrite=True, keep_source=False, result=None, model=None, include_model_dag=None, model_dag=None, audience=None, sections=None, executable=False, progress=None)`

Render a precomputed report bundle with the external Quarto CLI.

The packaged template is copied to a temporary staging directory, the bundle is materialized there, Quarto runs with `--no-execute` for every requested format, and the rendered documents plus bundle artifacts are published to `output_dir`. No files are written to the current working directory.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `bundle` | `ReportBundle or mapping` | Report data contract to render. | *required* |
| `output_dir` | `str or Path` | Explicit output directory for published artifacts. | *required* |
| `template_dir` | `str or Path` | Custom Quarto template directory overriding the packaged template. | `None` |
| `template` | `('report', 'academic')` | Packaged template name. Defaults to `report`; `academic` selects the scholarly manuscript template (and defaults `audience` to `academic` when not supplied). | `"report"` |
| `brand_file` | `(str, Path or mapping)` | Brand YAML file copied as `brand.yml` in the staged project, or a brand mapping serialized to YAML. Defaults to the template's file. | `None` |
| `format` | `str, sequence of str or None` | Backward-compatible single format or sequence alias for `formats`. Supported values: `html`, `pdf`, `docx` or `all`. | `None` |
| `formats` | `str, sequence of str or None` | Output formats rendered from the same staged project in one call (default: `html`). Comma-separated strings and `all` are accepted. PDF defaults to Quarto's Typst engine; see `pdf_engine`. | `None` |
| `pdf_engine` | `str` | PDF engine: `typst` (default), `latex` or explicit LaTeX engine names such as `xelatex`, `lualatex`, `tectonic` or `pdflatex`. | `None` |
| `quarto` | `str or Path` | Explicit Quarto executable path; defaults to `quarto` on PATH. | `None` |
| `timeout` | `float` | Timeout in seconds for each Quarto subprocess. | `300.0` |
| `overwrite` | `bool` | If false, fail before rendering when `output_dir` is non-empty. | `True` |
| `keep_source` | `bool` | Copy the staged Quarto project source (excluding caches) to `output_dir/quarto-source`. | `False` |
| `result` | `SimulationResult` | Optional result for regenerating figures when rendering a loaded bundle without source figure files. | `None` |
| `model` | `Model` | Optional portable model used by executable academic mode or to regenerate model DAG assets when rendering a loaded bundle without runtime model state. | `None` |
| `include_model_dag` | `bool` | Explicitly enable or suppress the model DAG diagram/section for this render. | `None` |
| `model_dag` | `mapping or bool` | Model DAG configuration override for this render. | `None` |
| `audience` | `('consulting', 'technical', 'academic')` | Override the bundle audience preset for this render. | `"consulting"` |
| `sections` | `str or sequence of str` | Explicit ordered section selection overriding the bundle layout for this render. | `None` |
| `executable` | `bool` | Opt-in executable academic manuscript mode. Runs the portable model through a Jupyter kernel in the project uv environment, verifies the manifest and requires the optional `execute` extra; default rendering always uses `--no-execute`. | `False` |
| `progress` | `callable` | Optional callback receiving human-readable stage messages while preparing, rendering and publishing the report. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ReportArtifacts` | Paths to the bundle, figures and rendered documents for every format, plus Quarto version and command metadata. |

## `write_report_bundle(bundle, output_dir, *, result=None, model=None, overwrite=True)`

Write a report data bundle to an explicit output directory.

Writes `report.json` (versioned data contract), `manifest.json`, the bibliography file `references.bib` and declared figure files under `figures/`. No files are written to the current working directory.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `bundle` | `ReportBundle or mapping` | Report bundle from :func:`build_report_bundle` or a loaded contract. | *required* |
| `output_dir` | `str or Path` | Explicit output directory. | *required* |
| `result` | `SimulationResult` | Result used to render figures when the bundle was loaded from JSON. Bundles created by :func:`build_report_bundle` already carry their runtime result reference. | `None` |
| `model` | `Model` | Model used to regenerate the model DAG assets when the bundle was loaded from JSON and no source bundle directory is available. | `None` |
| `overwrite` | `bool` | If false, fail before writing when the output directory is non-empty. | `True` |

Returns:

| Type | Description |
| --- | --- |
| `ReportArtifacts` | Paths to the generated bundle artifacts (with an empty `rendered` mapping). |

## CLI and shared services

Run the `skrisk` CLI and return a process exit code.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `argv` | `sequence of str` | Command-line arguments without the program name. Defaults to `sys.argv[1:]` when omitted. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `int` | `0` on success, `1` on operational/model errors and `2` on command-line usage errors. |

Shared service layer for CLI commands and Python workflows.

The command-line interface delegates model scaffolding, validation, execution, artifact writing, registry listing, sensitivity analysis, distribution fitting and scenario comparison to these functions. Services perform filesystem and simulation/analysis work and never print; presentation, Rich progress and exit-code handling belong to :mod:`skrisk.cli`.

## `DEFAULT_CANDIDATES = ('normal', 'lognormal', 'gamma', 'weibull', 'exponential')`

## `DEFAULT_MODEL_FILENAME = 'model.yaml'`

## `DISTRIBUTION_REGISTRY = MappingProxyType(_REGISTRY)`

## `FITTABLE_DISTRIBUTIONS = frozenset({'beta', 'binomial', 'exponential', 'gamma', 'geometric', 'lognormal', 'negative_binomial', 'normal', 'pert', 'poisson', 'triangular', 'uniform', 'weibull'})`

## `MANIFEST_KIND = 'skrisk.run-manifest'`

## `ModelGraph = ModelDAG`

## `ModelGraphEdge = ModelDAGEdge`

## `ModelGraphNode = ModelDAGNode`

## `OPERATION_REGISTRY = MappingProxyType(_REGISTRY)`

## `ProgressCallback = Callable[[Any], None]`

## `REPORT_EXPORT_FORMATS = ('html', 'pdf', 'docx')`

## `ReportProgressCallback = Callable[[str], None]`

## `_DISCRETE_DISTRIBUTION_KINDS = frozenset({'binomial', 'categorical', 'discrete', 'empirical', 'geometric', 'negative_binomial', 'poisson', 'zipf'})`

## `_MODEL_NODE_TYPES = ('input', 'distribution', 'formula', 'operation', 'output')`

## `_MODEL_SUFFIXES = ('.yaml', '.yml')`

## `_NODE_NAME_RE = re.compile('^[A-Za-z_][A-Za-z0-9_]*$')`

## `_REPORT_BRANDING_PRESETS = {'default': {}, 'consulting': {'name': 'Consulting report', 'colors': {'primary': '#ef3332', 'secondary': '#fe9506', 'accent': '#05071e'}, 'footer': 'Prepared with scikit-risk.', 'classification': 'Confidential'}, 'corporate': {'name': 'Corporate risk', 'colors': {'primary': '#1d4ed8', 'secondary': '#0f766e', 'accent': '#0f172a'}, 'footer': 'Corporate risk analysis.'}, 'academic': {'name': 'Academic manuscript', 'colors': {'primary': '#334155', 'secondary': '#7c3aed', 'accent': '#0f172a'}, 'footer': 'Academic manuscript.'}}`

## `_REPORT_BRANDING_PRESET_LABELS = {'default': 'Model metadata and report settings', 'consulting': 'Consulting (red and slate)', 'corporate': 'Corporate (blue and teal)', 'academic': 'Academic (slate and violet)'}`

## `_REPORT_TEMPLATE_OPTIONS = ({'value': 'report', 'label': 'Consulting report', 'description': 'Professional consulting report with executive summary, tables and figures.'}, {'value': 'academic', 'label': 'Academic manuscript', 'description': 'Scholarly manuscript layout with introduction, methods, results and discussion.'})`

## `_SAFE_PATH_SCHEME_RE = re.compile('^[A-Za-z][A-Za-z0-9+.-]*://')`

## `_TEMPLATE_GALLERY_DEFAULTS = {'miller': {'category': 'Textbook example', 'tags': ('bidding', 'rowwise', 'scenarios')}, 'camera_warranty': {'category': 'Reference model', 'tags': ('warranty', 'gamma', 'lognormal')}, 'correlated_scenarios': {'category': 'Reference model', 'tags': ('correlations', 'scenarios', 'truncation')}, 'riverbend_coffee': {'category': 'Flagship tutorial', 'tags': ('tutorial', 'coffee', 'correlations', 'calibration', 'scenarios')}}`

## `__all__ = ['DEFAULT_MODEL_FILENAME', 'ApplicationService', 'CorrelationValidation', 'DistributionPreview', 'FitArtifacts', 'FitUploadInspection', 'FormulaValidation', 'GraphArtifacts', 'ModelCorrelationGroup', 'ModelDAG', 'ModelDAGEdge', 'ModelDAGNode', 'ModelDocument', 'ModelEditHistory', 'ModelGraph', 'ModelGraphEdge', 'ModelGraphNode', 'ModelNodeView', 'ModelScenarioView', 'ModelTemplate', 'ModelWorkspaceEntry', 'ResultSummary', 'REPORT_EXPORT_FORMATS', 'DashboardExportArtifacts', 'ResultChart', 'ResultDashboard', 'RunArtifacts', 'RunProgressSnapshot', 'RunProgressTracker', 'RunWorkspaceEntry', 'ScenarioArtifacts', 'SensitivityArtifacts', 'add_model_node', 'build_model_dag', 'build_model_graph', 'build_result_chart', 'build_result_dashboard', 'create_distribution_node_from_fit', 'create_model_document', 'create_template_project', 'diff_model_dags', 'distribution_catalog', 'duplicate_model_document', 'export_model_yaml', 'fit_candidate_distributions', 'fit_default_candidates', 'fit_uploaded_data', 'export_result_dashboard', 'format_model_node_value', 'import_model_document', 'initialize_model_file', 'inspect_fit_upload', 'list_model_correlations', 'list_model_nodes', 'list_model_scenarios', 'list_model_templates', 'list_workspace_models', 'list_workspace_runs', 'metadata_editor_fields', 'model_node_dependents', 'model_node_view', 'model_settings_fields', 'open_model_file', 'open_run_artifacts', 'operation_catalog', 'parse_model_node_value', 'preview_distribution', 'remove_model_correlation_group', 'remove_model_node', 'remove_model_scenario', 'rename_model_node', 'render_model_dag', 'render_model_graph_file', 'render_model_yaml', 'render_run_report', 'replace_model_node', 'report_branding_preset', 'report_export_options', 'result_dashboard_csv', 'resolve_safe_path', 'save_model_document', 'set_model_correlation_group', 'set_model_scenario', 'update_model_metadata', 'update_model_settings', 'validate_correlation_matrix_editor', 'validate_formula_expression', 'validate_model_correlation', 'validate_model_object', 'validate_model_yaml', 'run_export', 'run_fit', 'run_model_file', 'run_report', 'run_scenario_comparison', 'run_sensitivity_analysis', 'summarize_result', 'validate_model_path']`

## `ApplicationService`

UI-independent application facade for local workspaces.

The service combines the shared model validation, simulation, summary and export functions used by the CLI with workspace-confined path validation for GUI/application callers. NiceGUI handlers only invoke these methods and format their results; no simulation or analytics logic lives in the UI layer.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `workspace_root` | `str or Path` | Directory that confines all model/input/output paths opened through this service. Defaults to the current working directory and is created when missing. | `None` |

### `workspace_root = root.resolve()`

### `__init__(workspace_root=None)`

### `add_model_node(model, *, name, node_type, description='', value=None, distribution_type=None, parameters=None, truncation=None, expression=None, operation=None, inputs=None, rowwise=False)`

Return a cloned draft model with a new node.

### `build_result_chart(result_or_artifacts, node, kind='histogram', *, threshold=None, theme=None)`

Render a deterministic PNG chart through the core visualization API.

### `build_result_dashboard(result_or_artifacts, *, outputs=None, selected_output=None, confidence_levels=(0.95,), risk_tail='upper', stoplight_thresholds=None, include_sensitivity=True, include_tornado=True)`

Build dashboard analytics tables/chart data using core APIs.

### `compare_scenarios(model_path, *, scenarios=None, seed=None, nsim=None, sampler=None)`

Run scenario comparison in memory for a workspace model.

### `create_fitted_distribution_node(model, *, name, fit, description='', truncation=None)`

Create a distribution node from a chosen fit result.

### `create_model(template='starter', *, path=None, name=None, title=None)`

Create an unsaved in-memory model draft from a known template.

### `create_template_project(template='starter', *, path=None, overwrite=False)`

Create and save a new workspace project from a model template.

### `distribution_catalog()`

Return metadata for registered distributions.

### `duplicate_model(model_or_document, target_path, *, overwrite=False)`

Explicitly duplicate a model to a different workspace path.

### `export(path, *, output_path, **options)`

Export a reproducibility package for a workspace model.

`options` are forwarded to :func:`run_export` (for example `seed`, `nsim`, `include_report`, `report_formats` or `overwrite`). Both the model path and archive target are confined to the service workspace.

### `export_model_yaml(model_or_document)`

Serialize a model to YAML text for an explicit browser download.

### `export_result_dashboard(result_or_artifacts, output_dir, *, outputs=None, selected_output=None, chart_kind='histogram', threshold=None, confidence_levels=(0.95,), risk_tail='upper', stoplight_thresholds=None, theme=None)`

Persist dashboard CSV/PNG artifacts inside the workspace.

### `fit_candidate_distributions()`

Return distribution names supported by the fitting wizard.

### `fit_default_candidates()`

Return default fitting candidates.

### `fit_uploaded_data(data, filename, *, column=None, candidates=None, method='mle', seed=0, n_mc_samples=99, header=None, delimiter=',')`

Fit candidate distributions to uploaded dataset bytes.

### `import_model_upload(data, filename, *, target_path=None)`

Validate and load an uploaded YAML model without saving it.

### `inspect_fit_upload(data, filename, *, header=None, delimiter=',')`

Inspect an uploaded CSV/XLSX fitting dataset in memory.

### `list_model_correlations(model)`

Return correlation groups stored on an in-memory model.

### `list_model_nodes(model)`

Return editable node views for an in-memory model.

### `list_model_scenarios(model)`

Return editable declared-scenario views for a model.

### `list_model_templates()`

Return available starter and reference model templates.

### `list_workspace_models(*, limit=20)`

List recent YAML models in the service workspace.

### `list_workspace_runs(*, limit=20)`

List persisted simulation run directories in the service workspace.

### `model_dag(model, report=None)`

Build the shared deterministic model DAG payload.

### `model_dag_export(model, *, format='svg', theme='light', show_params=True, compact=False)`

Render the current model DAG as downloadable SVG or PNG bytes.

### `model_graph(model, report=None)`

Build a read-only auto-laid-out DAG preview payload.

### `model_node(model, name)`

Return one editable node view.

### `model_output_names(path)`

Return declared output node names for a workspace model.

### `open_model(path, *, max_bytes=10 * 1024 * 1024)`

Open and validate a model path confined to the workspace.

### `open_run(output_dir)`

Reopen a persisted run directory confined to the workspace.

### `operation_catalog()`

Return metadata for registered operations.

### `preview_distribution(distribution_type, parameters=None, truncation=None)`

Validate and compute PDF/CDF preview data for a distribution.

### `remove_model_correlation(model, group_index)`

Return a cloned model with one correlation group removed.

### `remove_model_node(model, name)`

Return a cloned draft model with a node removed.

### `remove_model_scenario(model, name)`

Return a cloned model with one declared scenario removed.

### `rename_model_node(model, old_name, new_name)`

Return a cloned draft model with a node renamed.

### `render_report(source=None, *, output_dir, **options)`

Render a report from a workspace model path or existing run result.

Path sources run the model through :func:`run_report`; precomputed :class:`SimulationResult` or :class:`RunArtifacts` instances render directly via :func:`render_run_report` without re-simulating. A `model_path` or `bundle_path` keyword may be supplied instead of a positional source.

### `render_run_report(result_or_artifacts, *, output_dir, **options)`

Render a report from an existing result confined to this workspace.

### `replace_model_node(model, name, *, new_name=None, node_type, description='', value=None, distribution_type=None, parameters=None, truncation=None, expression=None, operation=None, inputs=None, rowwise=False)`

Return a cloned draft model with a reconfigured/renamed node.

### `report_export_options()`

Return report templates, formats and branding preset options.

### `resolve_path(path, *, must_exist=False, expect=None, allowed_suffixes=None, max_bytes=None)`

Resolve a path inside this service's workspace safely.

### `result_dashboard_csv(result_or_artifacts, table, *, outputs=None, selected_output=None, confidence_levels=(0.95,), risk_tail='upper', stoplight_thresholds=None)`

Return a canonical CSV string for one dashboard table.

### `run_model(path, *, output_dir, seed=None, nsim=None, sampler=None, manifest_path=None, chunk_size=None, workers=None, progress=None)`

Run a workspace model and write artifacts inside the workspace.

### `run_report(path=None, *, output_dir, **options)`

Run or replay a workspace model and render its report with confined paths.

### `sampling_methods()`

Return canonical sampling strategy names supported by the engine.

### `save_model(model_or_document, path, *, overwrite=False)`

Explicitly save a model to a workspace path.

### `set_model_correlation(model, nodes, matrix, *, group_index=None)`

Return a cloned model with a validated correlation group saved.

### `set_model_scenario(model, *, name, description='', weight=1.0, inputs=None, distributions=None, settings=None, original_name=None)`

Return a cloned model with a validated scenario added or updated.

### `summarize(result, *, nodes=None, confidence_levels=(0.95,), risk_tail='upper', include_sensitivity=True, sensitivity=None, labels=None, units=None)`

Summarize a completed result using shared analytics services.

### `update_model_metadata(model, *, title=None, description=None, authors=None, assumptions=None, citations=None, organization=None, prepared_for=None, units=None)`

Return a cloned model with edited metadata fields.

### `update_model_settings(model, *, seed=None, nsim=None, sampling=None)`

Return a cloned model with edited default run settings.

### `validate_correlation_matrix(nodes, matrix)`

Validate a correlation matrix independently of a model.

### `validate_formula(model, expression, *, input_mapping=None, node_name=None)`

Validate a safe formula expression and references.

### `validate_model(path)`

Validate a model path confined to the workspace without raising on model validation errors.

### `validate_model_correlation(model, nodes, matrix, *, group_index=None)`

Validate correlation node selection and matrix constraints.

### `validate_model_object(model)`

Validate an in-memory edited model graph and schema.

### `validate_model_text(data)`

Validate uploaded YAML model content without writing files.

## `CorrelationValidation`

Validation result for a correlation group being edited.

### `errors = ()`

### `is_valid`

### `matrix = None`

### `minimum_eigenvalue = None`

### `nodes`

### `warnings = ()`

### `__init__(nodes, matrix=None, errors=(), warnings=(), minimum_eigenvalue=None)`

### `to_dict()`

## `DashboardExportArtifacts`

Files written by :func:`export_result_dashboard`.

### `files`

### `output_dir`

### `__init__(output_dir, files)`

### `to_dict()`

## `DiscreteDistribution`

Bases: `Distribution`

Base class for discrete/categorical distributions.

Numeric truncation bounds are not supported for discrete distributions; constructing one with `lower`/`upper` raises :class:`InvalidParameterError`.

## `Distribution`

Base class for immutable distribution specifications.

### `inverse_cdf_sampling = True`

### `is_truncated`

Whether either truncation bound is set.

### `kind = ''`

### `parameters`

Distribution parameters (excluding truncation bounds).

### `__post_init__()`

### `cdf(x)`

Cumulative distribution function (truncated when truncated).

### `from_dict(data)`

Reconstruct a distribution specification from `to_dict` data.

### `mean()`

Expected value (of the truncated distribution when truncated).

### `pdf(x)`

Probability density/mass function (truncated/normalized when truncated).

### `pmf(x)`

Probability mass function alias (for discrete distributions).

### `ppf(q)`

Inverse cumulative distribution function (truncated when truncated).

### `sample(rng, size)`

Draw `size` i.i.d. samples using `rng`.

Truncated distributions use inverse-CDF sampling when `inverse_cdf_sampling` is true, falling back to rejection sampling for custom distributions that disable it.

### `std()`

Standard deviation.

### `support()`

Return the effective support `(lower, upper)` including truncation.

### `to_dict()`

Serialize the distribution specification to a plain dictionary.

### `truncated(lower=None, upper=None)`

Return a copy with the given truncation bounds (`None` clears).

### `variance()`

Variance (of the truncated distribution when truncated).

## `DistributionPreview`

Validated distribution definition and sampled PDF/CDF preview data.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `distribution_type` | `str` | Registry distribution name. |
| `parameters` | `dict` | Parsed parameters supplied by the caller. |
| `truncation` | `dict` | Effective lower/upper truncation bounds supplied by the caller. |
| `is_valid` | `bool` | Whether the definition is valid and preview arrays are populated. |
| `errors` | `tuple of str` | Validation error messages when `is_valid` is false. |
| `x` | `tuple` | Numeric grid values or categorical labels. |
| `pdf` | `tuple of float` | Probability density/mass values aligned with `x`. |
| `cdf` | `tuple of float` | Cumulative probabilities aligned with `x`. |
| `mean, std` | `float or None` | Distribution moments when available. |
| `support_lower, support_upper` | `Any` | Numeric support bounds or categorical labels. |
| `is_discrete, is_categorical, is_truncated` | `bool` | Distribution characteristics for chart rendering. |

### `cdf = ()`

### `distribution_type`

### `errors = ()`

### `is_categorical = False`

### `is_discrete = False`

### `is_truncated = False`

### `is_valid = False`

### `mean = None`

### `parameters = dataclasses.field(default_factory=dict)`

### `pdf = ()`

### `std = None`

### `support_lower = None`

### `support_upper = None`

### `truncation = dataclasses.field(default_factory=dict)`

### `x = ()`

### `__init__(distribution_type, parameters=dict(), truncation=dict(), is_valid=False, errors=(), x=(), pdf=(), cdf=(), mean=None, std=None, support_lower=None, support_upper=None, is_discrete=False, is_categorical=False, is_truncated=False)`

### `to_dict()`

Return a JSON-safe preview payload for UI and tests.

## `ExpressionError`

Bases: `ModelValidationError`

Base class for safe expression DSL errors.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `expression` | `str or None` | Source expression text that caused the error. |
| `position` | `int or None` | 1-based character position of the error in `expression` when known. |

### `expression = expression`

### `position = position`

### `__init__(message, *, expression=None, position=None)`

## `ExpressionSyntaxError`

Bases: `ExpressionError`

Raised when an expression cannot be parsed.

## `FitArtifacts`

Structured fitting output produced by :func:`run_fit`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `data_path` | `Path` | Input sample data file. |
| `column` | `str or None` | Selected data column, when applicable. |
| `n_observations` | `int` | Number of observations fitted. |
| `results` | `FitResults` | Ranked fitting results. |
| `payload` | `dict` | JSON-safe structured result payload. |
| `table` | `DataFrame` | Tabular fit comparison written to CSV when requested. |
| `output_dir` | `Path or None` | Explicit artifact directory, when supplied. |
| `json_path` | `Path or None` | Written JSON artifact path, when applicable. |
| `csv_path` | `Path or None` | Written CSV artifact path, when applicable. |

### `column`

### `csv_path = None`

### `data_path`

### `json_path = None`

### `n_observations`

### `output_dir = None`

### `payload`

### `results`

### `table`

### `__init__(data_path, column, n_observations, results, payload, table, output_dir=None, json_path=None, csv_path=None)`

## `FitResult`

Result of fitting one candidate distribution.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `distribution` | `str` | Registered distribution kind (for example `"normal"`). |
| `parameters` | `dict` | Fitted parameters in names accepted by the distribution registry. |
| `standard_errors` | `dict or None` | Approximate standard errors for estimated parameters when available. |
| `log_likelihood` | `float` | Total log-likelihood of the observed sample under the fitted model. |
| `aic, bic` | `float` | Akaike and Bayesian information criteria (lower is better). |
| `n_observations` | `int` | Number of observations used in the fit. |
| `method` | `str` | Estimation method actually used (`"mle"` or `"moments"`). |
| `ks_statistic, ks_pvalue` | `float or None` | Kolmogorov-Smirnov test against the fitted continuous CDF. |
| `anderson_darling_statistic, anderson_darling_pvalue` | `float or None` | Anderson-Darling statistic and deterministic Monte Carlo p-value for continuous distributions. |
| `chi_square_statistic, chi_square_pvalue` | `float or None` | Pearson chi-square goodness-of-fit statistic and p-value where applicable (discrete counts always; binned quantiles for continuous data when sample size allows). |
| `chi_square_bins, chi_square_dof` | `int or None` | Number of bins/cells and degrees of freedom for the chi-square test. |
| `seed` | `int or None` | Seed controlling deterministic Monte Carlo p-values. |
| `warnings` | `tuple of str` | Fit-specific warnings (for example estimated discrete support or moment approximations). |

### `aic`

### `anderson_darling_pvalue = None`

### `anderson_darling_statistic = None`

### `bic`

### `chi_square_bins = None`

### `chi_square_dof = None`

### `chi_square_pvalue = None`

### `chi_square_statistic = None`

### `distribution`

### `ks_pvalue = None`

### `ks_statistic = None`

### `log_likelihood`

### `method`

### `n_observations`

### `parameters`

### `seed = None`

### `standard_errors`

### `warnings = ()`

### `__init__(distribution, parameters, standard_errors, log_likelihood, aic, bic, n_observations, method, ks_statistic=None, ks_pvalue=None, anderson_darling_statistic=None, anderson_darling_pvalue=None, chi_square_statistic=None, chi_square_pvalue=None, chi_square_bins=None, chi_square_dof=None, seed=None, warnings=())`

### `__post_init__()`

### `to_dict()`

Return a JSON-friendly dictionary representation.

### `to_distribution()`

Return the fitted distribution specification from the registry.

## `FitResults`

Bases: `list[FitResult]`

List-like collection of :class:`FitResult` sorted by AIC ascending.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `warnings` | `tuple of str` | Warnings for candidates that could not be fitted or were skipped. |

### `best`

Best result by AIC, or `None` when no candidate fit.

### `warnings = tuple(str(item) for item in warnings)`

### `__init__(results=(), *, warnings=())`

### `to_dict()`

Return a JSON-friendly dictionary with results and warnings.

## `FitUploadInspection`

Summary of an uploaded CSV/XLSX fitting dataset.

### `columns`

### `filename`

### `format`

### `n_columns`

### `n_rows`

### `__init__(filename, format, columns, n_rows, n_columns)`

### `to_dict()`

## `FormulaValidation`

Result of validating a safe formula expression in isolation.

### `errors = ()`

### `expression`

### `is_valid`

Whether the formula compiles and references valid inputs.

### `variables = ()`

### `__init__(expression, variables=(), errors=())`

### `to_dict()`

Return a JSON-safe validation summary.

## `GraphArtifacts`

Rendered model DAG output and metadata produced for the CLI.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `model_path` | `Path` | Model file that was loaded for the DAG. |
| `previous_model_path` | `Path or None` | Comparison model path when `diff_from` was supplied. |
| `format` | `str` | Canonical renderer format (`"unicode"`, `"ascii"`, `"mermaid"`, `"svg"` or `"png"`). |
| `theme` | `str` | Validated renderer theme name. |
| `title` | `str` | Effective diagram title. |
| `show_params, compact` | `bool` | Renderer presentation options. |
| `output_path` | `Path or None` | Explicit file path written by the service, when supplied. |
| `rendered` | `str or bytes` | Deterministic rendered output. |
| `graph` | `ModelDAG` | Shared graph payload (including diff annotations when applicable). |

### `compact`

### `format`

### `graph`

### `model_path`

### `output_path`

### `previous_model_path`

### `rendered`

### `show_params`

### `theme`

### `title`

### `written`

Whether rendered output was written to an explicit output path.

### `__init__(model_path, previous_model_path, format, theme, title, show_params, compact, output_path, rendered, graph)`

### `to_dict()`

Return a strict JSON-safe automation payload for the CLI.

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `Model`

A probabilistic model represented as a directed acyclic graph.

Nodes can be constants/inputs, random distributions, formula/operation nodes or output nodes. Calling :meth:`run` validates the graph and evaluates every node exactly once in topological order using a fresh random generator.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `int or other seed accepted by numpy.random.default_rng` | Seed used for random sampling. | `42` |
| `nsim` | `int` | Default number of simulated observations. | `1000` |
| `metadata` | `mapping of str to Any` | Metadata stored with the model and copied into each result. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Default sampling strategy for :meth:`run`: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. | `"monte_carlo"` |
| `workers` | `int` | Default number of worker processes for independent simulation chunks. `1` runs single-process; larger values enable process-based parallelism and can be overridden per :meth:`run` call. | `1` |
| `declared_scenarios` | `mapping` | Named scenario declarations carried with the model (for example when loaded from a portable YAML file). | `None` |
| `report_settings` | `mapping` | Report configuration carried with the model and serialized separately from simulation semantics. | `None` |

Examples:

```
>>> model = Model(seed=1, nsim=100)
>>> model.add_input("bid", 10)
>>> model.add_distribution(
...     "cost", "triangular", {"left": 8, "mode": 9, "right": 12}
... )
>>> model.add_output("profit", lambda bid, cost: bid - cost, ("bid", "cost"))
>>> result = model.run()
>>> result.seed
1
```

### `compare_scenarios = run_scenarios`

### `declared_scenarios = copy.deepcopy(dict(declared_scenarios or {}))`

### `format_version`

Portable model format version represented by this model.

### `global_sensitivity = sobol_indices`

### `metadata = copy.deepcopy(dict(metadata or {}))`

### `model_hash`

Canonical SHA-256 hash of this model's portable representation.

### `node_names`

Names of all nodes in declaration order.

### `nsim = nsim`

### `output_names`

Names of the model output nodes.

### `report_settings = copy.deepcopy(dict(report_settings or {}))`

### `sampler = normalize_sampler(sampling)`

### `sampling = self.sampler.method`

### `scenario_sweep = run_scenario_sweep`

### `scenarios = run_scenarios`

### `schema_version`

Alias for :attr:`format_version`.

### `seed = seed`

### `sobol = sobol_indices`

### `sobol_sensitivity = sobol_indices`

### `source_path`

Path this model was loaded from or saved to, when known.

### `sweep = run_scenario_sweep`

### `workers = workers`

### `__contains__(name)`

### `__init__(seed=42, nsim=1000, metadata=None, *, sampling='monte_carlo', workers=1, declared_scenarios=None, report_settings=None)`

### `add_distribution(name, distribution, parameters=None, description='')`

Add a stochastic node sampled from a distribution.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `distribution` | `str or Distribution` | A registered coordinator specification from :mod:`skrisk.distributions` (for example `Normal(mu=0, sigma=1, lower=-1)`) or a legacy NumPy `Generator` distribution name (for example `"triangular"` or `"binomial"`). | *required* |
| `parameters` | `mapping of str to Any` | Keyword parameters passed to a string-named distribution. Must be omitted/empty when passing a `Distribution` object. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_expression(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Alias for :meth:`add_formula`.

### `add_formula(name, expression, incoming_nodes=None, description='', rowwise=False, *, output=False)`

Add a safe expression formula node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `expression` | `str or Expression` | Safe expression source referencing node names directly (for example `"price * quantity - cost"`). See :mod:`skrisk.expressions` for the supported syntax and functions. | *required* |
| `incoming_nodes` | `mapping or sequence` | Optional mapping from expression variable names to node names (or a positional sequence matching the expression's variables). For convenience a third positional string is interpreted as `description`. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Evaluate the expression once per observation. Expressions are vectorized over arrays by default. | `False` |
| `output` | `bool` | Create an output node instead of an intermediate operation node. | `False` |

### `add_input(name, value, description='')`

Add a constant/input node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `value` | `Any` | Constant value or parameter returned during evaluation. | *required* |
| `description` | `str` | Human-readable description of the node. | `''` |

### `add_operation(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a formula/operation node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable evaluated with predecessor values, a registered operation name from :mod:`skrisk.operations`, or a compiled :class:`skrisk.expressions.Expression`. Vectorized callables receive arrays for the current chunk and must return a scalar or a 1-D array matching the chunk. Row-wise callables (`rowwise=True`) are invoked once per observation with scalar or per-observation predecessor values and may return arbitrary objects/ragged values. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. For a safe expression string, a mapping maps expression variable names to node names; omitted variables default to nodes of the same name. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation. A row-wise callable may declare a keyword-capable `rng` parameter to receive a deterministic per-observation `numpy.random.Generator`. | `False` |

### `add_output(name, operation, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Unique node name. | *required* |
| `operation` | `(callable, str or Expression)` | Callable, registered operation name or compiled expression evaluated with predecessor values to produce the output. Supports vectorized and `rowwise=True` semantics like :meth:`add_operation`. | *required* |
| `incoming_nodes` | `(sequence, mapping or str)` | Names of predecessor nodes, or a mapping from parameter names to predecessor node names. | `None` |
| `description` | `str` | Human-readable description of the node. | `''` |
| `rowwise` | `bool` | Invoke `operation` once per observation; supports an injected deterministic `rng` parameter as in :meth:`add_operation`. | `False` |

### `add_output_formula(name, expression, incoming_nodes=None, description='', rowwise=False)`

Add a terminal output node from a safe expression.

### `canonical_dict()`

Return the canonical order-independent mapping for this model.

### `canonical_hash(*, algorithm='sha256')`

Return this model's canonical hexadecimal hash.

### `canonical_json()`

Return compact canonical JSON text for this model.

### `clone()`

Return an independent deep copy of this model.

The clone preserves node specifications, correlations, metadata, simulation defaults and sampling configuration. Later edits to the clone do not affect the original model.

### `export_rng_info(seed=None, *, sampling=None)`

Export the RNG scheme, seed, sampler and derived node seeds.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed to describe; defaults to the model seed. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Sampling strategy to describe; defaults to the model's configured sampler. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict` | Mapping with `rng_scheme_version`, `seed`, `seed_fingerprint`, `nsim`, `sampling_method`, `sampling` and per-distribution-node `seed_words`/`seed_hex` entries. |

### `from_dict(data)`

Build and validate a model from a portable model dictionary.

### `from_yaml(text)`

Build and validate a model from safe YAML text.

### `from_yaml_file(path)`

Build and validate a model from a YAML file path.

### `replay(source, *, verify=True, strict_environment=False)`

Replay a previous run, exported RNG description or run manifest.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(SimulationResult, mapping or path)` | A previous result (uses its `seed` and `nsim`), an exported RNG info mapping from :meth:`export_rng_info`, or a versioned run manifest (mapping, JSON path, stream or JSON text). Manifests are verified against the model identity and recorded result checksums. | *required* |
| `verify` | `bool` | Verify model identity, result checksums and manifest metadata for versioned manifests. When false the run is re-executed without checksum enforcement. | `True` |
| `strict_environment` | `bool` | Treat Python/platform/package/lockfile differences as replay mismatches for versioned manifests. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Reproduced result using the same model seed, sampling settings and simulation size. Verified manifest replays carry a `replay_verification` report. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source is missing a seed or uses an unsupported RNG scheme. |
| `ReplayMismatchError` | If manifest verification detects a model, result or strict environment mismatch. |
| `TypeError` | If the source type is not supported. |

### `replay_from_manifest(manifest, *, verify=True, strict_environment=False)`

Replay a versioned run manifest against this model.

### `run(*, nsim=None, seed=None, chunk_size=None, progress=None, memory_limit_bytes=None, sampling=None, distribution_samples=None, workers=None, manifest_path=None, input_data=None)`

Validate and simulate the model in topological order.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nsim` | `int` | Override the model's default number of simulations. | `None` |
| `seed` | `(int, str, bytes or SeedSequence)` | Override the model's default seed. | `None` |
| `chunk_size` | `int` | Number of observations evaluated per chunk. Results are identical for any chunk size; larger chunks trade memory for less overhead. | `None` |
| `progress` | `callable` | Callback receiving a :class:`skrisk.engine.ProgressEvent` after each chunk. Return `False` to cancel (raises :class:`skrisk.exceptions.SimulationCancelled`). | `None` |
| `memory_limit_bytes` | `int` | Optional memory hint used to cap the effective chunk size based on the number of model nodes. Result arrays still scale with `nsim`; the cap bounds per-chunk working temporaries. | `None` |
| `sampling` | `(str, Sampler, mapping or None)` | Sampling strategy override for this run: `"monte_carlo"` / `"mc"`, `"latin_hypercube"` / `"lhs"`, `"sobol"` or `"halton"`. Defaults to the model's configured sampler. | `None` |
| `distribution_samples` | `mapping of str to array-like` | Explicit samples for every distribution node. Mainly used by global sensitivity / counterfactual evaluations. | `None` |
| `workers` | `int` | Number of worker processes for independent chunks. `1` (default model setting) runs single-process; larger values use process-based parallelism with identical deterministic results and streams. When `chunk_size` is omitted and `workers > 1`, chunks are auto-sized to spread work across workers. | `None` |
| `manifest_path` | `path` | If supplied, write the run's JSON reproducibility manifest to this explicit path after execution. | `None` |
| `input_data` | `(LoadedData, sequence or mapping)` | External input-data provenance recorded in the run manifest under `input_data.files` (and optional explicit `hashes` for mappings). Use :func:`skrisk.data.load_data` results to include validated CSV/XLSX file/column hashes. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SimulationResult` | Container with values for every node, output values, metadata, seed, simulation size, node metadata, run configuration and captured run provenance. |

Raises:

| Type | Description |
| --- | --- |
| `ModelValidationError` | If the model is invalid. Specific subclasses such as `CycleError`, `UnknownDistributionError` or `InvalidParameterError` are raised when all errors belong to a single category; the collected report is attached as `report`. |
| `SimulationCancelled` | If a progress callback returns `False`. |

### `run_declared_scenarios(**kwargs)`

Run the scenarios declared on this model (for example from YAML).

### `run_scenario(scenario, **kwargs)`

Run one scenario on a model clone and return its SimulationResult.

### `run_scenario_sweep(parameter, values, **kwargs)`

Run a one-parameter scenario sweep and return a comparison object.

### `run_scenarios(scenarios, **kwargs)`

Run named scenarios from this model and return a comparison object.

See :func:`skrisk.scenarios.run_scenarios` for supported scenario overrides (input values, distribution parameters and model settings) and comparison options.

### `set_correlations(nodes, matrix)`

Register a target correlation matrix between stochastic nodes.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `sequence of str` | Names of the distribution nodes included in the matrix. | *required* |
| `matrix` | `array - like` | Square target Spearman rank-correlation matrix. Entries describe target rank dependence between the listed distribution nodes. Dimensions, symmetry, unit diagonal, bounds, positive semidefiniteness and node membership are checked during :meth:`validate`. A node may participate in at most one correlation group. | *required* |

### `sobol_indices(output=None, *, factors=None, nsim=1024, seed=None, sampling='sobol', scramble=True, n_bootstrap=200, confidence_level=0.95, convergence_points=None, labels=None, units=None)`

Compute global first-order and total-effect Sobol indices.

Uses Saltelli/Jansen estimators with a scrambled Sobol design by default. See :func:`skrisk.sobol.sobol_indices` for parameter details.

### `to_dict()`

Serialize the model to the versioned portable model dictionary.

### `to_yaml()`

Serialize the model to canonical versioned YAML text.

### `validate()`

Validate the model and return all collected issues.

Validation checks node identifiers, distribution names and parameter constraints, dependency references, callable signatures, correlation matrices and graph acyclicity. Warnings are added for unused nodes or models without outputs. No random sampling is performed.

Returns:

| Type | Description |
| --- | --- |
| `ValidationReport` | Report containing collected `errors` and `warnings`. Use `report.raise_for_errors()` to raise the most specific `SkriskError` subclass for the errors. |

## `ModelCorrelationGroup`

One target correlation group stored on a model.

### `index`

### `matrix`

### `nodes`

### `__init__(index, nodes, matrix)`

### `to_dict()`

## `ModelDAG`

Shared deterministic model DAG payload used by renderers and the UI.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `nodes, edges` | `tuple` | Ordered node and edge payloads in model declaration order. |
| `width, height` | `float` | Diagram canvas size in layout units. |
| `error_count, warning_count` | `int` | Validation issue counts. |
| `has_cycle` | `bool` | Whether the dependency graph contains (or reports) a cycle. |
| `title, subtitle, description` | `str` | Model display metadata. |
| `metadata` | `dict` | Strict JSON-safe copy of model metadata. |
| `units` | `dict` | Node-to-unit mapping from model metadata. |
| `validation` | `dict` | Validation summary with error/warning issue payloads. |
| `layout` | `dict` | Layout metadata (direction, spacing, layer count and algorithm). |
| `legend` | `tuple of dict` | Shared visual vocabulary entries for node kinds, badges and edges. |
| `diff` | `dict or None` | Structured diff summary (statuses, changed fields, counts and added/removed/changed/unchanged node/edge lists) when built with :func:`diff_model_dags`. |

### `description = ''`

### `diff = None`

### `edges`

### `error_count = 0`

### `has_cycle = False`

### `height`

### `layout = field(default_factory=dict)`

### `legend = ()`

### `metadata = field(default_factory=dict)`

### `node_map`

Return a mapping from node name to node payload.

### `nodes`

### `output_names`

Names of output nodes in declaration order.

### `subtitle = ''`

### `title = ''`

### `units = field(default_factory=dict)`

### `valid`

Whether the payload contains no validation errors.

### `validation = field(default_factory=dict)`

### `warning_count = 0`

### `width`

### `__init__(nodes, edges, width, height, error_count=0, warning_count=0, has_cycle=False, title='', subtitle='', description='', metadata=dict(), units=dict(), validation=dict(), layout=dict(), legend=(), diff=None)`

### `from_dict(data)`

Reconstruct a :class:`ModelDAG` payload from :meth:`to_dict`.

### `to_dict()`

Return a strict JSON-safe dictionary representation.

## `ModelDAGEdge`

One dependency edge with deterministic routed path coordinates.

### `cycle = False`

### `diff_fields = ()`

### `diff_status = 'unchanged'`

### `id`

### `invalid = False`

### `label = ''`

### `label_x = 0.0`

### `label_y = 0.0`

### `path = ''`

### `source`

### `target`

### `__init__(id, source, target, label='', invalid=False, cycle=False, path='', label_x=0.0, label_y=0.0, diff_status='unchanged', diff_fields=())`

### `from_dict(data)`

Reconstruct an edge payload from :meth:`to_dict` output.

### `to_dict()`

Return a strict JSON-safe dictionary representation.

## `ModelDAGNode`

One model node positioned in the deterministic DAG layout.

The first fields mirror the historical :class:`ModelGraphNode` payload for compatibility with existing Workbench clients. Additional fields expose node type, parameters, formulas, operation mappings, rowwise and output flags, units, summaries and validation details.

### `dependencies = ()`

### `description = ''`

### `diff_fields = ()`

### `diff_status = 'unchanged'`

### `distribution_type = None`

### `expression = None`

### `has_error = False`

### `has_warning = False`

### `height = DAG_NODE_HEIGHT`

### `id`

### `inputs = None`

### `is_missing = False`

### `is_output = False`

### `issue_codes = ()`

### `issues = ()`

### `layer = 0`

### `name`

### `node_type`

### `operation = None`

### `order = 0`

### `parameters = field(default_factory=dict)`

### `rowwise = False`

### `summary = ''`

### `truncation = field(default_factory=dict)`

### `unit = None`

### `value = None`

### `width = DAG_NODE_WIDTH`

### `x = 0.0`

### `y = 0.0`

### `__init__(id, name, node_type, description='', x=0.0, y=0.0, has_error=False, has_warning=False, issue_codes=(), is_missing=False, width=DAG_NODE_WIDTH, height=DAG_NODE_HEIGHT, layer=0, order=0, issues=(), is_output=False, rowwise=False, value=None, distribution_type=None, parameters=dict(), truncation=dict(), expression=None, operation=None, inputs=None, dependencies=(), summary='', unit=None, diff_status='unchanged', diff_fields=())`

### `from_dict(data)`

Reconstruct a node payload from :meth:`to_dict` output.

### `to_dict()`

Return a strict JSON-safe dictionary representation.

## `ModelDocument`

Opened portable model document and its validated metadata.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `path` | `Path` | Resolved model file path inside the application workspace. |
| `model` | `Model` | Validated model object ready for simulation. |
| `validation` | `ValidationReport` | Validation report for the model file. |
| `metadata` | `dict` | JSON-safe copy of model metadata. |
| `model_hash` | `str` | Canonical model hash. |
| `format_version` | `int` | Model format version. |
| `schema_version` | `int` | Model schema version. |
| `nodes` | `tuple of str` | Model node names in declaration order. |
| `outputs` | `tuple of str` | Declared output node names. |
| `size_bytes` | `int` | Model file size in bytes. |

### `format_version`

### `metadata`

### `model`

### `model_hash`

### `nodes`

### `outputs`

### `path`

### `schema_version`

### `size_bytes`

### `validation`

### `__init__(path, model, validation, metadata, model_hash, format_version, schema_version, nodes, outputs, size_bytes)`

### `to_dict()`

Return a JSON-safe summary of the opened model.

## `ModelEditHistory`

Bounded undo/redo stack of independent model snapshots.

### `can_redo`

### `can_undo`

### `current`

Return an independent clone of the current model snapshot.

### `max_entries = max_entries`

### `redo_depth`

### `redo_label`

### `undo_depth`

### `undo_label`

### `__init__(model=None, *, max_entries=100)`

### `apply(model, *, label)`

Record a new model edit and return an independent current clone.

### `redo()`

Reapply the last undone snapshot and return it.

### `replace_current(model)`

Update the current snapshot without recording an undo entry.

### `reset(model)`

Replace the current snapshot and clear both histories.

### `undo()`

Restore the previous snapshot and return it.

## `ModelNodeView`

Editable view of one model node for forms and graph rendering.

### `dependencies = ()`

### `description = ''`

### `distribution_type = None`

### `expression = None`

### `inputs = None`

### `name`

### `node_type`

### `operation = None`

### `parameters = dataclasses.field(default_factory=dict)`

### `rowwise = False`

### `truncation = dataclasses.field(default_factory=dict)`

### `value = None`

### `__init__(name, node_type, description='', value=None, distribution_type=None, parameters=dict(), truncation=dict(), expression=None, operation=None, inputs=None, rowwise=False, dependencies=())`

### `to_dict()`

Return a JSON-safe summary for UI payloads and tests.

## `ModelScenarioView`

Editable view of one declared scenario stored on a model.

### `description = ''`

### `distributions = dataclasses.field(default_factory=dict)`

### `index`

### `inputs = dataclasses.field(default_factory=dict)`

### `name`

### `settings = dataclasses.field(default_factory=dict)`

### `weight = 1.0`

### `__init__(index, name, description='', weight=1.0, inputs=dict(), distributions=dict(), settings=dict())`

### `to_dict()`

## `ModelSchemaError`

Bases: `SerializationError`

Raised when model file parsing, schema validation or migration fails.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `issues` | `tuple of skrisk.validation.ValidationIssue` | Collected node- and path-level issues, when available. |
| `report` | `ValidationReport or None` | Full validation report attached by loaders, when available. |

### `issues = tuple(issues)`

### `report = report`

### `__init__(message, *, issues=(), report=None)`

## `ModelTemplate`

A model template that can be loaded into an unsaved editor draft.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `key` | `str` | Stable template identifier used by :func:`create_model_document`. |
| `title` | `str` | Human-readable template title. |
| `description` | `str` | Template description shown in the UI. |
| `source` | `str` | Source label/path (`built-in` for the starter model). |
| `default_filename` | `str` | Suggested workspace-relative YAML filename. |
| `category` | `str` | Gallery category label. |
| `tags` | `tuple of str` | Gallery keyword tags. |
| `outputs` | `tuple of str` | Declared output node names. |
| `node_count` | `int` | Number of nodes in the template model. |
| `seed` | `Any` | Default model seed. |
| `nsim` | `int or None` | Default model simulation count. |

### `category = 'Reference model'`

### `default_filename`

### `description`

### `key`

### `node_count = 0`

### `nsim = None`

### `outputs = ()`

### `seed = None`

### `source`

### `tags = ()`

### `title`

### `__init__(key, title, description, source, default_filename, category='Reference model', tags=(), outputs=(), node_count=0, seed=None, nsim=None)`

### `to_dict()`

Return a JSON-safe template summary.

## `ModelValidationError`

Bases: `SkriskError`, `ValueError`

Raised when a model definition is invalid.

When raised from :meth:`skrisk.model.Model.run`, the exception may carry the collected :class:`skrisk.validation.ValidationReport` on its `report` attribute.

## `ModelWorkspaceEntry`

A readable YAML model file discovered in a workspace directory.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `relative_path` | `str` | POSIX path relative to the workspace root. |
| `path` | `Path` | Resolved file path inside the workspace. |
| `name` | `str` | File name. |
| `title` | `str or None` | Model metadata title/name when the file loads successfully. |
| `valid` | `bool` | Whether the file loads and passes model/schema validation. |
| `modified_at` | `float` | File modification timestamp (seconds since epoch). |
| `size_bytes` | `int` | File size in bytes. |

### `modified_at`

### `name`

### `path`

### `relative_path`

### `size_bytes`

### `title`

### `valid`

### `__init__(relative_path, path, name, title, valid, modified_at, size_bytes)`

### `to_dict()`

Return a JSON-safe workspace entry summary.

## `Normal`

Bases: `Distribution`

Normal distribution with mean `mu` and positive `sigma`.

### `kind = 'normal'`

### `lower = None`

### `mu = 0.0`

### `sigma = 1.0`

### `upper = None`

### `__init__(mu=0.0, sigma=1.0, lower=None, upper=None)`

## `ReportArtifacts`

Paths and metadata for generated report artifacts.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `output_dir` | `Path` | Explicit output directory. |
| `report_json` | `Path` | Path to the versioned report data contract (`report.json`). |
| `manifest_path` | `Path` | Path to the copied run manifest (`manifest.json`). |
| `bibliography_path` | `Path` | Path to the generated BibTeX bibliography (`references.bib`). |
| `figures` | `tuple of pathlib.Path` | Paths to materialized figure files declared by the contract. |
| `rendered` | `dict of str to pathlib.Path` | Mapping of rendered format name (for example `"html"`) to output file path. Empty for bundle-only writes. |
| `project_dir` | `Path or None` | Copied Quarto project source directory when `keep_source=True`. |
| `command` | `tuple of str` | First Quarto command executed for rendering, or empty for bundle-only writes. |
| `commands` | `tuple of tuple of str` | All Quarto commands executed, one per rendered format. |
| `quarto_version` | `str or None` | Detected Quarto CLI version used for rendering. |
| `model_dag_svg, model_dag_png` | `Path or None` | Staged print-friendly model DAG vector/raster assets when enabled. |
| `model_dag_assets` | `tuple of pathlib.Path` | All materialized model DAG asset copies (root and figures paths). |

### `bibliography_path`

### `command = ()`

### `commands = ()`

### `figures = ()`

### `manifest_path`

### `model_dag_assets = ()`

### `model_dag_png = None`

### `model_dag_svg = None`

### `output_dir`

### `project_dir = None`

### `quarto_version = None`

### `rendered = field(default_factory=dict)`

### `report_json`

### `__init__(output_dir, report_json, manifest_path, bibliography_path, figures=(), rendered=dict(), project_dir=None, command=(), commands=(), quarto_version=None, model_dag_svg=None, model_dag_png=None, model_dag_assets=())`

### `to_dict()`

Return a JSON-friendly mapping of artifact paths and metadata.

## `ReproducibilityPackageArtifacts`

Paths, checksums and metadata for an exported reproducibility package.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `output_dir` | `Path` | Parent directory containing the archive. |
| `archive_path` | `Path` | Path to the deterministic `.zip`, `.tar` or `.tar.gz` archive. |
| `archive_format` | `str` | Normalized archive format: `"zip"`, `"tar"` or `"tar.gz"`. |
| `files` | `tuple of str` | Sorted relative member paths contained in the archive. |
| `checksums` | `dict of str to str` | SHA-256 digests for every archive member (including package control files). |
| `package_manifest` | `dict` | Parsed `package-manifest.json` payload with provenance, layout, environment and per-file checksums. |
| `warnings` | `tuple of str` | Non-fatal packaging warnings (for example skipped input copies). |

### `archive_format`

### `archive_path`

### `checksums`

### `files`

### `manifest`

Alias for :attr:`package_manifest`.

### `output_dir`

### `package_manifest`

### `path`

Alias for :attr:`archive_path`.

### `warnings = ()`

### `__init__(output_dir, archive_path, archive_format, files, checksums, package_manifest, warnings=())`

### `to_dict()`

Return a strict JSON-friendly description of the exported package.

## `ResultChart`

PNG chart rendered through the core Matplotlib visualization API.

### `filename`

### `kind`

### `node`

### `png_bytes`

### `spec`

### `threshold = None`

### `__init__(node, kind, filename, png_bytes, spec, threshold=None)`

### `to_dict(*, include_bytes=False)`

## `ResultDashboard`

Deterministic, UI-independent analytics payload for the results dashboard.

### `convergence`

### `manifest`

### `outputs`

### `risk_metrics`

### `selected_output`

### `sensitivity`

### `stoplight`

### `stoplight_thresholds = ()`

### `summary`

### `tornado`

### `warnings = ()`

### `__init__(outputs, selected_output, manifest, summary, convergence, risk_metrics, stoplight, sensitivity, tornado, stoplight_thresholds=(), warnings=())`

### `to_dict()`

## `ResultSummary`

UI-independent summary of a completed simulation result.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `result` | `SimulationResult` | Original simulation result object. |
| `summary` | `tuple of dict` | JSON-safe summary-statistics records for selected output nodes. |
| `risk_metrics` | `tuple of dict` | JSON-safe VaR/CVaR records for selected output nodes. |
| `sensitivity` | `tuple of dict` | JSON-safe local sensitivity records (empty when disabled). |
| `manifest` | `dict` | Run manifest captured for the result. |
| `metadata` | `dict` | JSON-safe result metadata. |

### `manifest`

### `metadata`

### `model_hash`

Model hash recorded in the manifest.

### `nsim`

Simulation count recorded in the manifest.

### `outputs`

Output node names included in this result.

### `result`

### `result_checksum`

Result checksum recorded in the manifest.

### `risk_metrics`

### `seed`

Simulation seed recorded in the manifest.

### `sensitivity`

### `summary`

### `__init__(result, summary, risk_metrics, sensitivity, manifest, metadata)`

### `to_dict()`

Return a JSON-safe summary payload for UI/CLI presentation.

## `RunArtifacts`

Files and structured data produced by :func:`run_model_file`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `output_dir` | `Path` | Explicit output directory that received the run artifacts. |
| `manifest_path` | `Path` | Path of the written JSON run manifest (normally `manifest.json`). |
| `results_path` | `Path` | Path of the JSON results summary (normally `results.json`). |
| `summary_path` | `Path` | Path of the CSV summary table (normally `summary.csv`). |
| `samples_path` | `Path` | Path of the CSV sample table for output nodes (normally `samples.csv`). |
| `all_samples_path` | `Path or None` | Path of the CSV sample table for all nodes (normally `all_samples.csv`), used when reopening saved runs. |
| `manifest` | `dict` | In-memory run manifest mapping. |
| `results_payload` | `dict` | In-memory JSON-safe payload written to `results_path`. |
| `result` | `SimulationResult` | Simulation result returned by the model run. |
| `summary_frame` | `DataFrame` | Summary statistics table written to `summary_path`. |
| `model_path` | `Path` | Source model path that was loaded and executed. |

### `all_samples_path = None`

### `manifest`

### `manifest_path`

### `model_path`

### `output_dir`

### `result`

### `results_path`

### `results_payload`

### `samples_path`

### `summary_frame`

### `summary_path`

### `__init__(output_dir, manifest_path, results_path, summary_path, samples_path, manifest, results_payload, result, summary_frame, model_path, all_samples_path=None)`

## `RunProgressSnapshot`

Thread-safe snapshot of background simulation progress.

### `chunk_count = 0`

### `chunk_index = -1`

### `completed = 0`

### `fraction = 0.0`

### `message = ''`

### `status = 'idle'`

### `total = 0`

### `__init__(status='idle', completed=0, total=0, fraction=0.0, chunk_index=-1, chunk_count=0, message='')`

### `to_dict()`

## `RunProgressTracker`

Thread-safe progress callback and cancellation token for Model.run.

The tracker is created on the UI/event-loop thread, its :meth:`callback` is invoked from the simulation worker thread after every engine chunk, and a UI timer or async polling loop reads :meth:`snapshot` without blocking the event loop. Calling :meth:`cancel` makes the next progress callback return `False` so the engine raises `SimulationCancelled`.

### `is_cancelled`

### `__init__()`

### `callback(event)`

### `cancel()`

### `mark_cancelled(message='Simulation cancelled.')`

### `mark_completed(message='Simulation completed.')`

### `mark_failed(message)`

### `snapshot()`

### `start(message='Simulation running...')`

## `RunWorkspaceEntry`

A persisted run directory discovered inside the application workspace.

### `manifest_path`

### `model_hash`

### `model_path`

### `modified_at`

### `nsim`

### `output_dir`

### `relative_path`

### `result_checksum`

### `results_path`

### `samples_path`

### `sampling_method`

### `seed`

### `summary_path`

### `title`

### `__init__(relative_path, output_dir, manifest_path, results_path, summary_path, samples_path, seed, nsim, sampling_method, model_hash, result_checksum, model_path, title, modified_at)`

### `to_dict()`

## `Scenario`

A named set of deterministic model overrides and optional weight.

### `description = ''`

### `distributions = field(default_factory=dict)`

### `from_mapping = from_dict`

### `inputs = field(default_factory=dict)`

### `metadata = field(default_factory=dict)`

### `name`

### `overrides = field(default_factory=dict)`

### `settings = field(default_factory=dict)`

### `weight = 1.0`

### `__init__(name, inputs=dict(), distributions=dict(), settings=dict(), weight=1.0, description='', metadata=dict(), overrides=dict())`

### `__post_init__()`

### `from_dict(data, *, name=None)`

Construct a scenario from :meth:`to_dict`-style data.

### `to_dict()`

Serialize the scenario to a JSON-friendly mapping.

## `ScenarioArtifacts`

Structured scenario output produced by :func:`run_scenario_comparison`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `comparison` | `ScenarioComparison` | Executed scenario comparison object. |
| `summary_frame` | `DataFrame` | Side-by-side summary table for scenario outputs. |
| `payload` | `dict` | JSON-safe structured result payload. |
| `model_path` | `Path` | Source model path. |
| `output_dir` | `Path or None` | Explicit artifact directory, when supplied. |
| `json_path` | `Path or None` | Written JSON artifact path, when applicable. |
| `csv_path` | `Path or None` | Written summary CSV path, when applicable. |
| `manifest_path` | `Path or None` | Written scenario manifest path, when applicable. |

### `comparison`

### `csv_path = None`

### `json_path = None`

### `manifest_path = None`

### `model_path`

### `output_dir = None`

### `payload`

### `summary_frame`

### `__init__(comparison, summary_frame, payload, model_path, output_dir=None, json_path=None, csv_path=None, manifest_path=None)`

## `ScenarioComparison`

Bases: `DataFrameProxy`, `Mapping[str, ScenarioRun]`

Results, weights, manifests and comparison tables for scenarios.

### `ccdf = exceedance_table`

### `ccdf_table = exceedance_table`

### `cdf = cdf_table`

### `cdf_comparison = cdf_table`

### `config = copy.deepcopy(dict(config or {}))`

### `dataframe`

### `dominance = dominance_table`

### `exceedance = exceedance_table`

### `exceedance_comparison = exceedance_table`

### `manifest = to_manifest`

### `metadata = copy.deepcopy(dict(model_metadata or {}))`

### `model_provenance = copy.deepcopy(dict(model_provenance or {}))`

### `normalized_weights`

### `output_names`

### `outputs`

### `plot_ccdf = plot_exceedance`

### `probability_of_target_table = target_probability_table`

### `quantile = weighted_quantile`

### `results`

### `risk = risk_table`

### `risk_comparison = risk_table`

### `runs`

### `scenario_names`

### `scenario_specs`

### `scenarios`

### `stochastic_dominance = dominance_table`

### `stochastic_dominance_table = dominance_table`

### `stoplight = stoplight_table`

### `stoplight_comparison = stoplight_table`

### `stoplight_view = stoplight_table`

### `summaries_table = summary_table`

### `summary = summary_table`

### `summary_comparison = summary_table`

### `table = dataframe`

### `target_probabilities = target_probability_table`

### `target_probability = target_probability_table`

### `to_manifest_json = manifest_json`

### `warnings = tuple(str(item) for item in warnings)`

### `weighted_summary = weighted_summary_table`

### `weights`

### `__getitem__(key)`

### `__init__(*, runs, output_names, config=None, warnings=(), model_metadata=None, model_provenance=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `cdf_table(nodes=None, *, grid=None, points=100)`

CDF/exceedance comparison curves on a common grid per output.

### `dominance_table(node, *, higher_is_better=True, tolerance=1e-12)`

Pairwise first- and second-order stochastic dominance evidence.

Dominance is evaluated for higher outcome values by default. For each pair the comparison uses the empirical CDF on the pooled support: first-order dominance requires `F_a(x) <= F_b(x)` everywhere and second-order dominance requires the integrated CDF difference to be non-positive everywhere.

### `exceedance_table(nodes=None, *, grid=None, points=100)`

Exceedance/CCDF comparison curves on a common grid per output.

### `manifest_json(*, indent=2, base_directory=None)`

Serialize the scenario manifest as strict JSON text.

### `plot_cdf(node, *, ax=None, save_path=None, config=None, theme=None, close=False, save_kwargs=None, **kwargs)`

Plot overlaid empirical CDF curves for each scenario.

### `plot_exceedance(node, *, threshold=None, ax=None, save_path=None, config=None, theme=None, close=False, save_kwargs=None, **kwargs)`

Plot overlaid empirical exceedance/CCDF curves for each scenario.

### `risk_table(nodes=None, *, confidence_levels=None, confidence_level=None, tail=None, labels=None, units=None)`

Side-by-side VaR/CVaR risk metrics for each scenario and output.

### `stoplight_table(nodes=None, thresholds=None, *, tail=None, labels=None, units=None)`

Side-by-side stoplight threshold probabilities per scenario.

### `summary_table(nodes=None, *, percentiles=None, confidence_level=None, method=None, n_batches=None, n_bootstrap=None, seed=_UNSET, convergence_tolerance=None)`

Side-by-side summary statistics for each scenario and output.

### `target_probability_table(targets=None, nodes=None, *, inclusive=True)`

Probability of meeting target values for each scenario and output.

### `to_dataframe(nodes=None, **kwargs)`

Alias for :meth:`summary_table`.

### `to_df(nodes=None, **kwargs)`

### `to_dict(*, orient=None)`

Serialize scenario comparison data to a JSON-friendly dictionary.

### `to_frame(nodes=None, **kwargs)`

### `to_json(*, orient=None, **kwargs)`

Serialize the comparison to JSON.

### `to_manifest(*, base_directory=None)`

Return a JSON-friendly manifest of all scenarios and their runs.

### `to_records()`

Return one summary record per scenario and output.

### `weighted_cdf(node, x)`

Weighted scenario-mixture empirical CDF `P(X <= x)`.

### `weighted_mean(node)`

Weighted scenario-mixture mean of `node`.

### `weighted_probability_of_target(node, target, *, inclusive=True)`

Weighted scenario-mixture probability of meeting `target`.

### `weighted_quantile(node, q)`

Weighted scenario-mixture empirical quantile of `node`.

### `weighted_summary_table(nodes=None, *, percentiles=None)`

Weighted mixture summary statistics across positive-weight scenarios.

### `weighted_target_probability_table(targets=None, nodes=None, *, inclusive=True)`

Weighted scenario-mixture target probabilities for each output.

### `write_manifest(path, *, indent=2, base_directory=None)`

Write the scenario comparison manifest as JSON to `path`.

## `SensitivityArtifacts`

Structured analytics output produced by :func:`run_sensitivity_analysis`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `method` | `str` | Analysis method (`"local"`, `"sobol"` or `"tornado"`). |
| `output_node` | `str` | Analyzed output node name. |
| `payload` | `dict` | JSON-safe structured result payload. |
| `result` | `Any` | Library result object (`SensitivityResult`, `SobolResult` or `TornadoResult`). |
| `table` | `DataFrame` | Tabular result written to CSV when requested. |
| `output_dir` | `Path or None` | Explicit artifact directory, when supplied. |
| `json_path` | `Path or None` | Written JSON artifact path, when applicable. |
| `csv_path` | `Path or None` | Written CSV artifact path, when applicable. |

### `csv_path = None`

### `json_path = None`

### `method`

### `output_dir = None`

### `output_node`

### `payload`

### `result`

### `table`

### `__init__(method, output_node, payload, result, table, output_dir=None, json_path=None, csv_path=None)`

## `SerializationError`

Bases: `SkriskError`

Raised when saving or loading a model fails.

## `SimulationResult`

Container for the values produced by a simulation run.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `values` | `mapping of str to Any` | Computed value for every node in the model. | *required* |
| `metadata` | `mapping of str to Any` | Model metadata such as title, description or assumptions. | `None` |
| `seed` | `Any` | Seed used for the simulation. | `None` |
| `nsim` | `int` | Number of simulated observations. | `None` |
| `outputs` | `iterable of str` | Names of the model output nodes. | `None` |
| `rng_scheme_version` | `str or None` | Version identifier of the deterministic RNG stream scheme. | `None` |
| `node_metadata` | `mapping of str to Any` | Metadata describing each model node (type, description, distribution, dependencies). | `None` |
| `run_config` | `mapping of str to Any` | Configuration of the simulation run (nsim, seed, effective chunk size, memory limit and RNG scheme version). | `None` |
| `correlation_diagnostics` | `mapping of str to Any` | Diagnostics comparing target and achieved Spearman correlations for correlation groups. | `None` |
| `sampling_method` | `str` | Canonical sampling strategy used for the run (for example `"monte_carlo"`, `"latin_hypercube"`, `"sobol"` or `"halton"`). | `None` |
| `sampling_config` | `mapping of str to Any` | JSON-friendly configuration of the sampling strategy. | `None` |
| `provenance` | `mapping of str to Any` | Run provenance captured by the simulation engine: model identity and hash, environment snapshot, input data hashes, command line and timestamps. | `None` |

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `values` | `mapping of str to Any` | Read-only mapping of all node values. |
| `outputs` | `mapping of str to Any` | Read-only mapping containing only output node values. |
| `metadata` | `dict` | Copy of the model metadata. |
| `seed` | `Any` | Seed used for the run. |
| `nsim` | `int or None` | Number of simulations in the run. |
| `output_names` | `tuple of str` | Names of the model outputs. |
| `rng_scheme_version` | `str or None` | Version identifier of the deterministic RNG stream scheme. |
| `node_metadata` | `dict` | Copy of per-node metadata. |
| `run_config` | `dict` | Copy of the run configuration. |
| `correlation_diagnostics` | `dict` | Copy of correlation diagnostics; empty when no correlations are used. |
| `sampling_method` | `str or None` | Canonical sampling strategy used for the run. |
| `sampling_config` | `dict` | Copy of the sampling configuration recorded for the run. |
| `provenance` | `dict` | Copy of the run provenance captured for the manifest. |
| `replay_verification` | `ReplayVerification or None` | Verification report attached when the result was produced by a verified manifest replay. |

### `backtest = compare_observed`

### `bar_chart = bar`

### `boxplot = box`

### `calibration = compare_observed`

### `ccdf_plot = plot_ccdf`

### `cdf_plot = plot_cdf`

### `compare_to_observed = compare_observed`

### `correlation_diagnostics = deepcopy(dict(correlation_diagnostics or {}))`

### `cvar = conditional_value_at_risk`

### `density_plot = density`

### `ecdf_plot = plot_cdf`

### `exceedance_plot = plot_exceedance`

### `histogram_plot = histogram`

### `local_sensitivity = sensitivity`

### `manifest = run_manifest`

### `metadata = deepcopy(dict(metadata or {}))`

### `model_hash`

Canonical model hash recorded in this result's provenance.

### `node_metadata = deepcopy(dict(node_metadata or {}))`

### `nsim = nsim`

### `output_names`

Names of the model output nodes.

### `outputs`

Read-only mapping of output node values.

### `pie_chart = pie`

### `plot_bar = bar`

### `plot_box = box`

### `plot_ccdf = plot_ccdf`

Alias for :meth:`plot_exceedance`.

### `plot_density = density`

### `plot_histogram = histogram`

### `plot_pie = pie`

### `plot_scatter = scatter`

### `plot_spec = chart_spec`

### `plot_tornado = tornado_chart`

### `plot_violin = violin`

### `positive_profit_probability = probability_of_profit`

### `ppf = percentile`

### `probability_of_exceedance = exceedance_probability`

### `probability_of_positive_profit = probability_of_profit`

### `provenance = deepcopy(dict(provenance or {}))`

### `quantile = percentile`

### `render_spec = render_chart_spec`

### `replay_verification = None`

### `result_checksum`

Overall deterministic checksum of this result's node values.

### `result_checksums`

Structured checksums for all nodes and outputs of this result.

### `rng_scheme_version = rng_scheme_version`

### `run_config = deepcopy(dict(run_config or {}))`

### `sampler`

Canonical sampling method recorded for the run.

### `sampling_config = deepcopy(dict(sampling_config or {}))`

### `sampling_method = sampling_method`

### `scatter_plot = scatter`

### `seed = seed`

### `sensitivity_analysis = sensitivity`

### `stoplight_table = stoplight`

### `stoplight_thresholds = stoplight`

### `target_probability = probability_of_target`

### `to_chart_spec = chart_spec`

### `to_manifest = run_manifest`

### `to_manifest_json = manifest_json`

### `tornado = tornado_data`

### `tornado_chart_data = tornado_data`

### `tornado_plot = tornado_chart`

### `validate_observed = compare_observed`

### `values`

Read-only mapping of all node values.

### `var = value_at_risk`

### `violinplot = violin`

### `__contains__(node)`

### `__getitem__(node)`

### `__init__(values, *, metadata=None, seed=None, nsim=None, outputs=None, rng_scheme_version=None, node_metadata=None, run_config=None, correlation_diagnostics=None, sampling_method=None, sampling_config=None, provenance=None)`

### `__iter__()`

### `__len__()`

### `__repr__()`

### `bar(node, **kwargs)`

Return a bar chart Figure for discrete/boolean/categorical values.

### `box(node, **kwargs)`

Return a box plot Figure for one node or a sequence of nodes.

### `cdf(node, x)`

Empirical CDF query `P(X <= x)`.

### `chart_spec(node=None, kind='histogram', **kwargs)`

Return a JSON-friendly chart specification without rendering.

### `close_chart(figure)`

Release axes/artists from a returned figure.

### `compare_observed(node, observed, **kwargs)`

Compare a simulated output node against observed sample data.

Returns a :class:`skrisk.calibration.ComparisonResult` with summary and quantile comparisons, PIT checks, KS/Anderson-Darling tests, CRPS/log score, calibration tables and explicit warnings.

### `conditional_value_at_risk(node, confidence_level=0.95, *, tail='upper')`

Empirical CVaR / expected shortfall at `confidence_level`.

### `density(node, **kwargs)`

Return a density histogram with KDE overlay Figure.

### `exceedance_probability(node, threshold, *, inclusive=False)`

Empirical probability `P(X > threshold)` (or `P(X >= threshold)`).

### `expected_shortfall(node, confidence_level=0.95, *, tail='upper')`

Alias for :meth:`conditional_value_at_risk`.

### `export_csv(output_dir, **kwargs)`

Export result artifacts as CSV files into an explicit directory.

### `export_parquet(output_dir, **kwargs)`

Export result artifacts as Parquet files into an explicit directory.

### `export_results(output_dir, **kwargs)`

Export samples, summary, metadata and optional artifacts to a directory.

### `export_risk_metrics(path, *, nodes=None, format=None, **kwargs)`

Write VaR/CVaR/stoplight-compatible risk metrics to CSV or Parquet.

### `export_samples(path, *, nodes=None, format=None)`

Write per-node samples to an explicit CSV or Parquet file.

### `export_summary(path, *, nodes=None, format=None, **kwargs)`

Write summary statistics to an explicit CSV or Parquet file.

### `get(node, default=None)`

Return the value for `node` or `default` if it is missing.

### `histogram(node, **kwargs)`

Return a histogram or aligned discrete/boolean bar chart Figure.

### `items()`

Return `(node, value)` pairs for all nodes.

### `keys()`

Return the node names in the result.

### `manifest_json(*, indent=2)`

Serialize this result's run manifest as strict JSON text.

### `percentile(node, q)`

Empirical quantile/percentile query (linear interpolation).

### `pie(node, **kwargs)`

Return a pie chart Figure for discrete/boolean/categorical values.

### `plot(node=None, kind='histogram', *, output=None, input_node=None, output_node=None, data=None, save_path=None, config=None, theme=None, ax=None, close=False, save_kwargs=None, **kwargs)`

Render any supported chart kind and return a Matplotlib Figure.

Chart kinds: `histogram`, `density`, `cdf`, `exceedance`/ `ccdf`, `box`, `violin`, `pie`, `bar`, `scatter` and `tornado`. No files are written unless `save_path` is supplied.

### `plot_cdf(node, **kwargs)`

Return an empirical CDF chart Figure for `node`.

### `plot_exceedance(node, threshold=None, *, inclusive=False, **kwargs)`

Return an exceedance/CCDF chart Figure for `node`.

### `probability_of_profit(node, threshold=0.0, *, inclusive=False)`

Probability of positive profit, `P(X > 0)` by default.

### `probability_of_target(node, target, *, inclusive=True)`

Probability of meeting `target` (`P(X >= target)` by default).

### `render_chart_spec(spec, *, save_path=None, close=False)`

Render a chart specification created by :meth:`chart_spec`.

### `risk_metrics(nodes=None, *, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None)`

Compute structured VaR/CVaR metrics for one or more nodes.

### `run_manifest(*, base_directory=None)`

Return a JSON-friendly reproducibility manifest for this run.

The manifest records the seed, simulation size, RNG scheme/sampling, chunking and worker settings, model hash and schema version, input hashes, environment snapshot, command line and timestamps, plus deterministic per-node/overall result checksums. It contains no environment variables or secret-bearing command arguments.

### `scatter(input_node, output_node, **kwargs)`

Return a scatter plot Figure between input and output node samples.

### `sensitivity(output, factors=None, *, include_intermediate=False, low_quantile=0.1, high_quantile=0.9, conditional_bins=5, labels=None, units=None)`

Compute local sensitivity metrics for one output node.

Returns a structured :class:`skrisk.sensitivity.SensitivityResult` with Spearman/Pearson correlations, standardized regression coefficients, variance contributions and conditional expectation/contribution measures. Intermediate formula nodes are excluded unless `include_intermediate=True` or explicitly listed in `factors`.

### `stoplight(nodes, thresholds, *, tail='upper', labels=None, units=None)`

Build stoplight threshold probability bands for one or more nodes.

### `summary(nodes=None, *, percentiles=None, confidence_level=0.95, method='batch_means', n_batches=None, n_bootstrap=500, seed=None, convergence_tolerance=0.1)`

Compute summary statistics, uncertainty and convergence diagnostics.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `nodes` | `str or sequence of str` | Node names to summarize. Defaults to model outputs when present, otherwise all nodes in the result. | `None` |
| `percentiles` | `sequence of float or float` | Configurable quantiles as fractions in `[0, 1]` or percentages in `[0, 100]`. Defaults to 5, 25, 50, 75 and 95 percentiles. | `None` |
| `confidence_level` | `float` | Confidence level for mean and quantile intervals. | `0.95` |
| `method` | `('batch_means', 'bootstrap')` | Monte Carlo uncertainty method. Bootstrap resampling is deterministic for a fixed `seed`. | `"batch_means"` |
| `n_batches` | `int` | Number of contiguous batches for batch-means diagnostics. | `None` |
| `n_bootstrap` | `int` | Number of bootstrap resamples when `method="bootstrap"`. | `500` |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed for deterministic bootstrap resampling. | `None` |
| `convergence_tolerance` | `float` | Maximum allowed ratio of mean confidence-interval half-width to node standard deviation (or `\|mean\|` when std is zero) for convergence. | `0.10` |

Returns:

| Type | Description |
| --- | --- |
| `SummaryResult` | Structured summary result with `.to_dataframe()`, `.to_dict()`, `.to_json()` and per-node diagnostics. |

### `to_dataframe(nodes=None)`

Return per-node samples as a typed DataFrame.

### `tornado_chart(output=None, data=None, *, sensitivity=None, factors=None, low_quantile=0.1, high_quantile=0.9, **kwargs)`

Return a tornado chart Figure from sensitivity/tornado data.

When `data` is omitted, `result.tornado_data(...)` is used if available; otherwise factor low/high quantile swings are derived directly from the result node samples. No files are written unless `save_path` is supplied.

### `tornado_data(output, factors=None, *, low_quantile=0.1, high_quantile=0.9, quantiles=None, include_intermediate=False, labels=None, units=None)`

Return tornado-chart-ready low/high quantile swing data.

### `value_at_risk(node, confidence_level=0.95, *, tail='upper')`

Empirical Value at Risk at `confidence_level`.

`tail="upper"` (default) returns the upper-tail confidence quantile; `tail="lower"` returns the lower-tail `1 - confidence_level` quantile. Values are not sign-flipped.

### `violin(node, **kwargs)`

Return a violin plot Figure for one node or a sequence of nodes.

### `write_manifest(path, *, indent=2)`

Write the run manifest as JSON to `path` and return the path.

## `UnknownDistributionError`

Bases: `ModelValidationError`

Raised when a model references an unsupported distribution.

## `UnsafeExpressionError`

Bases: `ExpressionError`

Raised when an expression uses disallowed syntax or functions.

## `ValidationIssue`

A single validation error or warning.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `code` | `str` | Machine-readable issue category (for example `"cycle"` or `"invalid_parameter"`). |
| `message` | `str` | Actionable human-readable description including node context. |
| `node` | `str or None` | Name of the node related to the issue, when applicable. |
| `severity` | `{'error', 'warning'}` | Severity of the issue. |
| `path` | `str or None` | Document path for model-file/schema issues (for example `distributions.project_cost.parameters.left`). |

### `code`

### `message`

### `node = None`

### `path = None`

### `severity = 'error'`

### `__init__(code, message, node=None, severity='error', path=None)`

### `__str__()`

## `ValidationReport`

Collected errors and warnings from :meth:`skrisk.model.Model.validate`.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `errors` | `list of ValidationIssue` | Validation errors that prevent simulation. |
| `warnings` | `list of ValidationIssue` | Non-blocking validation warnings. |

### `errors = []`

### `has_errors`

Whether any errors were collected.

### `is_valid`

Whether the report contains no errors.

### `warnings = []`

### `__bool__()`

### `__init__()`

### `__repr__()`

### `add_error(code, message, *, node=None, path=None)`

Add an error issue and return it.

### `add_warning(code, message, *, node=None, path=None)`

Add a warning issue and return it.

### `raise_for_errors()`

Raise the collected validation exception, if any.

### `to_exception()`

Build the most specific exception for the collected errors.

Returns `None` when there are no errors. A single error category maps to a specific exception class (for example `CycleError`, `UnknownDistributionError`, `UnknownOperationError`, `ExpressionSyntaxError` or `InvalidParameterError`); mixed errors produce a `ModelValidationError` containing all messages.

## `_build_node_spec(*, name, node_type, description='', value=None, distribution_type=None, parameters=None, truncation=None, expression=None, operation=None, inputs=None, rowwise=False)`

## `_compact_convergence_record(node, convergence)`

## `_compact_summary_record(record)`

## `_distribution_kind_for_spec(spec)`

## `_distribution_view(spec)`

## `_document_from_model(model, path, *, validation=None, size_bytes=None)`

## `_downsample_display_series(values, limit=500)`

## `_extract_model(model_or_document, *, action)`

## `_extract_result(result_or_artifacts)`

## `_fit_table(results)`

## `_is_expression_spec(spec)`

## `_load_scenarios_file(path)`

## `_manifest_model_path_for_run(manifest, output_dir, *, workspace_root=None)`

## `_metadata_string_list(value)`

## `_metadata_units(value)`

## `_model_summary(model, source)`

## `_node_dependencies(spec)`

## `_node_value_metadata(value)`

Describe enough type information to reconstruct saved node values.

## `_node_view_from_spec(name, spec)`

## `_normalize_chart_kind(kind)`

## `_normalize_dag_format(value)`

## `_normalize_dashboard_nodes(result, outputs)`

## `_normalize_layout(audience, sections)`

## `_normalize_model_path(path)`

## `_normalize_node_desc(value)`

## `_normalize_node_inputs(inputs, *, expression)`

## `_normalize_preview_truncation(truncation)`

## `_object_item_hint(item)`

## `_optional_float(value)`

## `_parse_dashboard_thresholds(value)`

## `_parse_factors_text(factors)`

## `_parse_sample_cell(value)`

## `_preflight_report_render(output_dir, *, format_value, formats_value, pdf_engine, template_dir, brand_file, quarto, overwrite, run_executable=False)`

## `_prepare_output_paths(output_dir, csv_path, *, default_json, default_csv)`

## `_read_fit_data(data_path, *, column=None, header=None, delimiter=',')`

## `_read_uploaded_fit_frame(data, filename, *, header=None, delimiter=',')`

## `_reference_models_dir()`

## `_rename_expression_spec(spec, old, new)`

## `_rename_node_references(model, old, new)`

## `_resolve_default_stoplight_thresholds(result, output)`

## `_resolve_output_node(model, output_node)`

## `_resolve_report_brand_file(brand_file, workspace_root)`

## `_resolve_report_model_path(result_or_artifacts, model_path, workspace_root)`

## `_resolve_template_selection(template, audience)`

## `_restore_object_item(parsed, hint)`

## `_restore_scalar_metadata(metadata)`

## `_rewrite_expression_variables(source, old, new)`

## `_sample_frame(result)`

## `_sanitize_upload_filename(filename)`

## `_scenario_object(name, value)`

## `_select_fit_frame_values(frame, column)`

## `_starter_model(*, name='example-model', title='Example scikit-risk model')`

## `_strict_json_value(value)`

Recursively enforce strict JSON values (no NaN/Infinity, str keys).

## `_validate_dag_theme(value)`

## `_validate_editor_node_name(name)`

## `_write_csv_frame(path, frame)`

## `_write_dashboard_csv(path, text)`

Write dashboard CSV text without platform newline translation.

## `_write_json_file(path, payload)`

## `add_model_node(model, *, name, node_type, description='', value=None, distribution_type=None, parameters=None, truncation=None, expression=None, operation=None, inputs=None, rowwise=False)`

Return a cloned model with a new configured node (draft-safe).

## `build_model_dag(model, report=None, *, title=None)`

Build the deterministic shared DAG payload for a model.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model whose nodes, dependency mappings, metadata and validation state should be represented. | *required* |
| `report` | `ValidationReport` | Precomputed validation report. When omitted, the model is validated using :func:`skrisk.services.validate_model_object`. | `None` |
| `title` | `str` | Diagram title override. Defaults to model metadata `title`, `name` or `"Model DAG"`. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ModelDAG` | JSON-safe graph payload with deterministic layered left-to-right coordinates, edge route paths, summaries, units, legend entries and validation annotations. |

## `build_model_graph(model, report=None)`

Build a deterministic read-only DAG preview with auto-layout positions.

## `build_result_chart(result_or_artifacts, node, kind='histogram', *, threshold=None, theme=None)`

Render a deterministic PNG chart via the core visualization API.

`theme` optionally supplies a :class:`skrisk.visualization.PlotTheme` mapping/dataclass so presentation layers can apply a consistent palette without mutating global Matplotlib state.

## `build_result_dashboard(result_or_artifacts, *, outputs=None, selected_output=None, confidence_levels=(0.95,), risk_tail='upper', stoplight_thresholds=None, include_sensitivity=True, include_tornado=True)`

Build deterministic analytics tables/chart data using core APIs.

## `compile_expression(source)`

Parse and validate an expression, returning an :class:`Expression`.

## `create_distribution_node_from_fit(model, *, name, fit, description='', truncation=None)`

Return a cloned model with a distribution node created from a fit result.

## `create_model_document(template='starter', *, path=None, workspace_root=None, name=None, title=None)`

Create an unsaved in-memory model document from a known template.

No file is written; the caller must invoke :func:`save_model_document` for an explicit save. The returned document's `path` is the proposed target path inside the workspace.

## `create_template_project(template='starter', *, path=None, workspace_root=None, overwrite=False)`

Create, validate and save a new workspace project from a template.

Unlike :func:`create_model_document`, which intentionally returns an unsaved in-memory draft, this helper explicitly writes the template model to a workspace path (default `projects/<key>.yaml`) and returns the saved document ready to open and run.

## `diff_model_dags(previous, current, *, title=None)`

Build a deterministic diff-annotated DAG from two model graphs.

Nodes and edges present in both graphs are marked `unchanged` or `changed` (with the changed field names recorded); nodes and edges only in the current graph are marked `added`. Nodes and edges only in the previous graph are retained as ghost elements marked `removed` so every renderer can highlight the complete evolution between two checkpoints.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `previous` | `(ModelDAG, Model or mapping)` | Previous/current graph payloads or models to compare. Models are converted with :func:`build_model_dag`; a mapping is accepted through :meth:`ModelDAG.from_dict`. | *required* |
| `current` | `(ModelDAG, Model or mapping)` | Previous/current graph payloads or models to compare. Models are converted with :func:`build_model_dag`; a mapping is accepted through :meth:`ModelDAG.from_dict`. | *required* |
| `title` | `str` | Title override for the resulting current-model graph. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ModelDAG` | Current graph payload with diff statuses on every node/edge, recomputed deterministic layout coordinates and a `diff` summary mapping (added/removed/changed/unchanged node and edge lists, changed field details and counts). |

## `distribution_catalog()`

Return metadata for every registered distribution.

Returns:

| Type | Description |
| --- | --- |
| `list of dict` | Sorted entries with `name`, `kind`, `description`, `parameters` (name/required/default entries), `parameter_names` and `supports_truncation`. |

## `dump_model(model, target)`

Write a model to an explicit path or writable text stream.

## `dumps_model(model)`

Serialize a model to deterministic, human-readable YAML text.

## `duplicate_model_document(model_or_document, target_path, *, workspace_root=None, overwrite=False)`

Duplicate a model to a different explicit workspace path.

## `export_model_yaml(model_or_document)`

Serialize the current model to YAML text for an explicit download.

## `export_reproducibility_package(model, result, output_path=None, *, output_dir=None, manifest=None, metadata=None, bibliography=None, input_data_files=None, include_input_files=True, max_input_file_bytes=50 * 1024 * 1024, include_report=True, report_formats=None, template_dir=None, brand_file=None, pdf_engine=None, quarto=None, timeout=300.0, audience=None, sections=None, outputs=None, branding=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, include_samples=True, confidence_levels=(0.95,), risk_tail='upper', labels=None, units=None, lockfile_path=None, archive_format=None, format=None, formats=None, uv_executable='uv', overwrite=False)`

Export a self-contained academic reproducibility package archive.

The archive contains a canonical model YAML, run manifest, environment snapshot and `uv export --frozen` requirements/lockfile, input-data hashes and permitted input copies, result summary/sample/risk tables, Quarto report source and rendered report, README with exact reproduction commands, citation metadata and a checksummed package manifest. All members use safe relative paths; secrets/oversized input copies and overwrites are handled explicitly. Exporting the same precomputed `result` repeatedly produces deterministic metadata and archive bytes for fixed artifacts.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Portable model that produced `result`. | *required* |
| `result` | `SimulationResult` | Precomputed simulation result; no simulation is run implicitly. | *required* |
| `output_path` | `str or Path` | Explicit archive file path (`.zip`, `.tar` or `.tar.gz`). If an existing directory is supplied, an archive named `<model-slug>-reproducibility.<ext>` is created inside it. | `None` |
| `output_dir` | `str or Path` | Alias for `output_path`. When supplied as a directory, the archive is created inside it. | `None` |
| `manifest` | `mapping or path` | Run manifest to package. Defaults to `result.run_manifest()`. The packaged copy records the model path `../model/model.yaml` so replay resolves the included model. | `None` |
| `metadata` | `mapping` | Metadata overrides for report rendering and citation metadata. | `None` |
| `bibliography` | `(path, mapping or sequence)` | Bibliography source used by the report and `CITATION.bib`. | `None` |
| `input_data_files` | `mapping or sequence` | Explicit external input files to copy when manifest paths cannot be resolved (or to map archive names to source paths). | `None` |
| `include_input_files` | `bool` | Copy resolvable external input files matching manifest hashes. Missing, secret-looking, unsafe or oversized files are skipped with warnings. | `True` |
| `max_input_file_bytes` | `int or None` | Maximum input-file size to copy; None removes the limit. | `50 MiB` |
| `include_report` | `bool` | Render a Quarto report and package its source. When False, only the packaged Quarto template source is included without rendering. | `True` |
| `report_formats` | `str or sequence of str` | Rendered report formats (`html`, `pdf`, `docx`, `all`; default `html`). PDF uses Quarto's Typst engine unless `pdf_engine` selects LaTeX. | `None` |
| `template_dir` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `brand_file` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `pdf_engine` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `quarto` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `timeout` | `str \| Path \| None` | Forwarded to :func:`skrisk.reporting.render_report`. | `None` |
| `audience` | `str \| None` |  | `None` |
| `sections` | `str \| None` |  | `None` |
| `outputs` | `str \| None` |  | `None` |
| `branding` | `str \| None` |  | `None` |
| `stoplight_thresholds` | `str \| None` |  | `None` |
| `stoplight_tail` | `str \| None` |  | `None` |
| `stoplight_labels` | `str \| None` |  | `None` |
| `include_sensitivity` | `str \| None` |  | `None` |
| `include_figures` | `str \| None` |  | `None` |
| `include_model_dag` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `model_dag` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `confidence_levels` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `risk_tail` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `labels` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `units` | `bool \| None` | Forwarded to report/result generation. `include_model_dag` and `model_dag` also control packaged model DAG asset generation. | `None` |
| `include_samples` | `bool` | Include `results/samples.csv`; set False for very large runs. | `True` |
| `lockfile_path` | `str or Path` | Explicit `uv.lock` to copy/use for `uv export --frozen`. | `None` |
| `archive_format` | `('zip', 'tar', 'tar.gz')` | Archive format; inferred from `output_path` suffix or defaults to `zip`. | `"zip"` |
| `format` | `str \| None` | Optional convenience aliases accepting report formats and/or archive tokens (for example `"zip"` or `"html,pdf"`). | `None` |
| `formats` | `str \| None` | Optional convenience aliases accepting report formats and/or archive tokens (for example `"zip"` or `"html,pdf"`). | `None` |
| `uv_executable` | `str` | uv executable used for environment export. | `"uv"` |
| `overwrite` | `bool` | Existing archives are protected unless explicitly set to True. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `ReproducibilityPackageArtifacts` | Archive path, format, sorted members, checksums, package manifest and warnings. |

## `export_result_dashboard(result_or_artifacts, output_dir, *, workspace_root=None, outputs=None, selected_output=None, chart_kind='histogram', threshold=None, confidence_levels=(0.95,), risk_tail='upper', stoplight_thresholds=None, theme=None)`

Persist dashboard CSVs and a PNG chart into a workspace directory.

## `fit_candidate_distributions()`

Return sorted distribution names supported by the fitting API.

## `fit_default_candidates()`

Return the default fitting candidate distribution names.

## `fit_distributions(data, candidates=None, *, method='mle', fixed_parameters=None, n_mc_samples=199, seed=None)`

Fit several candidate distributions and rank them by AIC.

Failed/incompatible candidates are skipped and recorded in `FitResults.warnings`; if no candidate can be fitted an :class:`InvalidParameterError` is raised. Results are sorted by ascending AIC (lower is better). `fixed_parameters` are forwarded only to the Binomial candidate (`n` is the only supported fixed parameter).

Parameters are estimates from finite samples; with a few thousand synthetic observations, parameters are typically recovered within a few percent of their generating values (tested with explicit tolerances).

## `fit_uploaded_data(data, filename, *, column=None, candidates=None, method='mle', seed=0, n_mc_samples=99, header=None, delimiter=',')`

Fit candidate distributions to uploaded CSV/XLSX bytes without disk writes.

## `format_model_node_value(value)`

Format an input/parameter value as JSON text for editor forms.

## `get_distribution(name, parameters=None, *, lower=None, upper=None)`

Create a validated distribution specification from a registry name.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Registered distribution name (for example `"normal"` or `"pert"`). | *required* |
| `parameters` | `mapping of str to Any` | Distribution-specific parameters. | `None` |
| `lower` | `float` | Optional truncation bounds. | `None` |
| `upper` | `float` | Optional truncation bounds. | `None` |

Raises:

| Type | Description |
| --- | --- |
| `UnknownDistributionError` | If `name` is not registered. |
| `InvalidParameterError` | If parameters or truncation bounds are invalid. |

## `import_model_document(data, filename, *, workspace_root=None, target_path=None)`

Validate and load uploaded YAML model content without writing files.

## `initialize_model_file(path=DEFAULT_MODEL_FILENAME, *, name='example-model', title='Example scikit-risk model', force=False)`

Create a valid starter YAML model file.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `path` | `path - like` | Destination YAML file path. Parent directories are created. | `"model.yaml"` |
| `name` | `str` | Model metadata `name`. | `"example-model"` |
| `title` | `str` | Model metadata `title`. | `"Example scikit-risk model"` |
| `force` | `bool` | Overwrite an existing destination file. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `Path` | Path of the written model file. |

Raises:

| Type | Description |
| --- | --- |
| `FileExistsError` | If `path` exists and `force` is false. |
| `IsADirectoryError` | If `path` points to an existing directory. |

## `inspect_fit_upload(data, filename, *, header=None, delimiter=',')`

Inspect an uploaded fitting dataset without writing it to disk.

## `list_model_correlations(model)`

Return all correlation groups defined on an in-memory model.

## `list_model_nodes(model)`

Return editable views of every node in declaration order.

## `list_model_scenarios(model)`

Return editable views of all declared scenarios on a model.

## `list_model_templates()`

Return built-in starter and available reference model templates.

## `list_sampling_methods()`

Return the canonical sampling method names.

## `list_workspace_models(workspace_root, *, limit=20)`

List recent YAML model files confined to a workspace directory.

## `list_workspace_runs(workspace_root, *, limit=20)`

List persisted run directories containing a run manifest in a workspace.

## `load_data(source, *, format=None, columns=None, column_mapping=None, sheet_name=0, delimiter=None, encoding='utf-8', header=None, missing='raise', fill_value=None, dtypes=None, required_columns=None, min_rows=0)`

Load, validate and hash a CSV or XLSX data file.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `path - like` | Input file path. Format is inferred from `.csv`/`.tsv`/`.txt` or `.xlsx`/`.xlsm` unless `format` is given. | *required* |
| `format` | `('csv', 'xlsx')` | Explicit format override. | `"csv"` |
| `columns` | `mapping or sequence` | Column mapping (source-\>target names) or sequence of target names matching source columns. | `None` |
| `column_mapping` | `mapping of str to str` | Alias for mapping-valued `columns` (source-\>target names). | `None` |
| `sheet_name` | `str or int` | Worksheet name or index for XLSX files. | `0` |
| `delimiter` | `str` | CSV delimiter; defaults to tab for `.tsv` and comma otherwise. | `None` |
| `encoding` | `str` | CSV text encoding. | `"utf-8"` |
| `header` | `bool or int` | Whether a header row exists. `None` auto-detects a single numeric headerless column; `True` uses the first row as header; `False` reads all rows as data; integers select a zero-based header row. | `None` |
| `missing` | `('raise', 'drop', 'fill')` | Missing-value policy. `raise` reports columns and row indices; `drop` removes incomplete rows with a warning; `fill` fills missing values from `fill_value` (or numeric column means / empty string by default). | `"raise"` |
| `fill_value` | `scalar or mapping` | Fill value(s) for `missing="fill"`; a mapping is keyed by final column name. | `None` |
| `dtypes` | `mapping of str to dtype` | Optional pandas dtype conversions applied after missing handling. | `None` |
| `required_columns` | `str or sequence of str` | Columns that must exist after mapping. | `None` |
| `min_rows` | `int` | Minimum required row count after missing handling. | `0` |

Returns:

| Type | Description |
| --- | --- |
| `LoadedData` | Validated DataFrame with column mapping, hashes and manifest metadata. |

Raises:

| Type | Description |
| --- | --- |
| `FileNotFoundError` | If `source` does not exist. |
| `ImportError` | If an XLSX file is read without the optional `openpyxl` extra. |
| `InvalidParameterError` | If the file cannot be read or validation fails. |

## `load_model(source)`

Load and validate a model from a YAML file path or text stream.

## `load_report_bundle(source)`

Load and validate a versioned report bundle from disk or text.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(path, str, bytes, stream or mapping)` | `report.json` path, JSON text/bytes, readable text stream or an already-decoded mapping. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `ReportBundle` | Validated bundle. When loaded from a file, the source directory is remembered so figure files can be copied during re-rendering. |

## `load_run_manifest(source)`

Load and validate the envelope of a JSON run manifest.

`source` may be a path, a text stream, JSON text or an existing mapping. The returned mapping is a deep copy.

## `loads_model(text)`

Load and validate a model from safe YAML text.

## `metadata_editor_fields(metadata)`

Return editor-friendly text values for editable model metadata.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `metadata` | `mapping` | Model metadata mapping loaded from a model or document. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `dict of str to str` | Values for `title`, `description`, `authors`, `assumptions`, `citations`, `organization`, `prepared_for` and `units`. List fields are newline-separated and units use `node=unit` lines. |

## `model_node_dependents(model, name)`

Return node names that currently reference `name`.

## `model_node_view(model, name)`

Return an editable view of one model node.

## `model_settings_fields(model)`

Return editor-friendly default execution settings for a model.

## `model_to_dict(model)`

Serialize a model to the versioned portable model dictionary.

## `normalize_sampler(value=None)`

Normalize `None`, a method string or a mapping into a :class:`Sampler`.

## `open_model_file(path, *, workspace_root=None, max_bytes=10 * 1024 * 1024)`

Open and validate a portable YAML model for application services.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `path` | `str or Path` | YAML model path. Relative paths resolve against `workspace_root` when provided; unsafe paths are rejected by :func:`resolve_safe_path`. | *required* |
| `workspace_root` | `str or Path` | Workspace directory confining the model path. | `None` |
| `max_bytes` | `int` | Maximum allowed model file size in bytes (default 10 MiB). | `10 * 1024 * 1024` |

Returns:

| Type | Description |
| --- | --- |
| `ModelDocument` | Validated model, metadata, hash, node/output names and validation report. |

Raises:

| Type | Description |
| --- | --- |
| `(FileNotFoundError, IsADirectoryError, InvalidParameterError)` | For missing, non-file or unsafe paths. |
| `(ModelSchemaError, ModelValidationError)` | If the model fails loading/validation. |

## `open_run_artifacts(output_dir, *, workspace_root=None, max_bytes=100 * 1024 * 1024)`

Reopen a persisted run directory without re-running the simulation.

Reconstructs a :class:`SimulationResult` from the saved manifest, results payload and full sample table so results dashboards, sensitivity analysis, charts and exports can be reopened from disk. Runs saved before `all_samples.csv` existed fall back to the output `samples.csv` table.

## `operation_catalog()`

Return metadata for every registered operation for editor forms.

## `operation_name(value)`

Return the registered name for a callable/spec/name, when available.

## `parse_model_node_value(text)`

Parse a JSON/YAML scalar, list or mapping value from editor text.

## `preview_distribution(distribution_type, parameters=None, truncation=None)`

Validate a distribution definition and compute PDF/CDF preview samples.

## `remove_model_correlation_group(model, group_index)`

Return a cloned model with one correlation group removed.

## `remove_model_node(model, name)`

Return a cloned model with one node removed.

Dependent references are intentionally left in place so validation can highlight invalid edges until the user updates the dependent nodes.

## `remove_model_scenario(model, name)`

Return a cloned model with one declared scenario removed.

## `rename_model_node(model, old_name, new_name)`

Return a cloned model with a node renamed and references updated.

## `render_model_dag(source, format='unicode', *, title=None, theme='light', show_params=True, compact=False, include_validation=True)`

Render a model or DAG payload as text, Mermaid, SVG or PNG.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `source` | `(ModelDAG, Model or mapping)` | Shared DAG payload (for example from :func:`build_model_dag`), an in-memory model converted with :func:`build_model_dag`, or a serialized DAG mapping accepted by :meth:`ModelDAG.from_dict`. | *required* |
| `format` | `('unicode', 'ascii', 'mermaid', 'svg', 'png')` | Renderer to use. `"text"`/`"terminal"` alias `"unicode"` and `"mmd"` aliases `"mermaid"`. PNG output is returned as bytes; all other formats return text. | `"unicode"` |
| `title` | `str` | Diagram title override. When `source` is a model this is forwarded to :func:`build_model_dag`. | `None` |
| `theme` | `('light', 'dark', 'brand')` | Palette used by Mermaid/SVG/PNG renderers. Terminal renderers are uncolored and deterministic. | `"light"` |
| `show_params` | `bool` | Include compact distribution parameter, formula, operation mapping and input value summaries. Disable for a parameter-free overview. | `True` |
| `compact` | `bool` | Use condensed labels/layout content suitable for quick inspection or dense diagrams. | `False` |
| `include_validation` | `bool` | Include validation summary/issue details. When false the diagram still carries node error/warning badges but omits the textual validation summary and issue list. | `True` |

Returns:

| Type | Description |
| --- | --- |
| `str or bytes` | Deterministic rendered output: text for `unicode`, `ascii`, `mermaid` and `svg`; PNG bytes for `png`. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the source, format, theme or options are invalid. |

## `render_model_graph_file(model_path, *, diff_from=None, format='unicode', output_path=None, title=None, theme='light', show_params=True, compact=False, include_validation=True)`

Load a model file and render its shared model DAG.

The model (and optional comparison model for `diff_from`) is loaded through the same safe YAML/schema loader used by other CLI commands. Output is written only when an explicit `output_path` is supplied; otherwise `GraphArtifacts.rendered` is returned for stdout or programmatic use.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model_path` | `str or Path` | YAML model file to inspect. Missing/invalid files raise actionable filesystem or `ModelSchemaError`/`SerializationError` exceptions. | *required* |
| `diff_from` | `str or Path` | Previous checkpoint model. When supplied the returned graph has deterministic added/removed/changed/unchanged annotations and summary. | `None` |
| `format` | `('unicode', 'ascii', 'mermaid', 'svg', 'png')` | Renderer format (aliases such as `"text"`/`"mmd"` are accepted). | `"unicode"` |
| `output_path` | `str or Path` | Explicit file path receiving rendered output. Parent directories are created; existing files are overwritten. | `None` |
| `title` | `str` | Diagram title override. | `None` |
| `theme` | `('light', 'dark', 'brand')` | Palette for Mermaid/SVG/PNG renderers. | `"light"` |
| `show_params` | `bool` | Renderer presentation controls. | `True` |
| `compact` | `bool` | Renderer presentation controls. | `True` |
| `include_validation` | `bool` | Renderer presentation controls. | `True` |

Returns:

| Type | Description |
| --- | --- |
| `GraphArtifacts` | Shared graph payload, rendered output, paths and JSON-safe metadata. |

## `render_model_yaml(model)`

Serialize an in-memory model to deterministic YAML after validation.

## `render_report(model, result, output_dir, *, manifest=None, template_dir=None, template=None, brand_file=None, format=None, formats=None, pdf_engine=None, quarto=None, timeout=300.0, overwrite=True, keep_source=False, metadata=None, assumptions=None, bibliography=None, csl=None, executable=False, sensitivity=None, scenarios=None, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, confidence_levels=(0.95,), risk_tail='upper', labels=None, units=None, summary_options=None, figure_format='png', audience=None, sections=None, outputs=None, branding=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, progress=None)`

Build and render a Quarto report from a precomputed simulation result.

This is the high-level reporting entry point. It never invokes `model.run()`; all numbers are derived from the supplied `result` and run manifest. One call can render HTML, Typst/LaTeX PDF and DOCX from the same report bundle. Rendering is staged in a temporary directory and published to `output_dir`; nothing is written to the current working directory implicitly.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model that produced `result`. | *required* |
| `result` | `SimulationResult` | Precomputed simulation result. | *required* |
| `output_dir` | `str or Path` | Explicit output directory for bundle files and rendered reports. | *required* |
| `manifest` | `mapping or path` | Run manifest; defaults to `result.run_manifest()`. | `None` |
| `template_dir` | `str or Path` | Custom Quarto template directory; see :func:`copy_report_template` and the reporting guide. | `None` |
| `template` | `('report', 'academic')` | Packaged template name. Defaults to `report`; `academic` selects the scholarly manuscript template (and defaults `audience` to `academic` when not supplied). | `"report"` |
| `brand_file` | `(str, Path or mapping)` | Brand YAML file or mapping overriding the staged `brand.yml`. | `None` |
| `format` | `str, sequence of str or None` | Backward-compatible single format or sequence alias for `formats`. | `None` |
| `formats` | `str, sequence of str or None` | Output formats: `html`, `pdf`, `docx` or `all` (default: `html`). PDF defaults to Quarto's Typst engine. | `None` |
| `pdf_engine` | `str` | PDF engine: `typst` (default), `latex` or explicit LaTeX engine. | `None` |
| `quarto` | `str or Path` | Explicit Quarto executable path. | `None` |
| `timeout` | `float` | Quarto render timeout in seconds per format. | `300.0` |
| `overwrite` | `bool` | If false, fail before rendering when `output_dir` is non-empty. | `True` |
| `keep_source` | `bool` | Copy the staged Quarto source to `output_dir/quarto-source`. | `False` |
| `metadata` | `Mapping[str, Any] \| None` |  | `None` |
| `assumptions` | `Mapping[str, Any] \| None` |  | `None` |
| `bibliography` | `Mapping[str, Any] \| None` |  | `None` |
| `csl` | `Mapping[str, Any] \| None` |  | `None` |
| `sensitivity` | `Mapping[str, Any] \| None` |  | `None` |
| `scenarios` | `Mapping[str, Any] \| None` |  | `None` |
| `include_sensitivity` | `bool` |  | `True` |
| `include_figures` | `bool` |  | `True` |
| `include_model_dag` | `bool` |  | `True` |
| `model_dag` | `bool` |  | `True` |
| `confidence_levels` | `Sequence[float] \| float` |  | `(0.95,)` |
| `risk_tail` | `Sequence[float] \| float` |  | `(0.95,)` |
| `labels` | `Sequence[float] \| float` |  | `(0.95,)` |
| `units` | `Sequence[float] \| float` |  | `(0.95,)` |
| `summary_options` | `Sequence[float] \| float` |  | `(0.95,)` |
| `figure_format` | `str` |  | `'png'` |
| `audience` | `str` |  | `'png'` |
| `sections` | `str` |  | `'png'` |
| `outputs` | `str` |  | `'png'` |
| `branding` | `str` |  | `'png'` |
| `stoplight_thresholds` | `Sequence[float] \| float \| None` | Forwarded to :func:`build_report_bundle`. `audience` selects the consulting (default), technical or academic section preset; `sections` overrides it with an ordered selection; `outputs` restricts tables and figures to chosen nodes; `branding` supplies programmatic brand overrides; `csl` styles the bibliography; stoplight thresholds add Green/Yellow/Red probability bands. | `None` |
| `stoplight_tail` | `Sequence[float] \| float \| None` | Forwarded to :func:`build_report_bundle`. `audience` selects the consulting (default), technical or academic section preset; `sections` overrides it with an ordered selection; `outputs` restricts tables and figures to chosen nodes; `branding` supplies programmatic brand overrides; `csl` styles the bibliography; stoplight thresholds add Green/Yellow/Red probability bands. | `None` |
| `stoplight_labels` | `Sequence[float] \| float \| None` | Forwarded to :func:`build_report_bundle`. `audience` selects the consulting (default), technical or academic section preset; `sections` overrides it with an ordered selection; `outputs` restricts tables and figures to chosen nodes; `branding` supplies programmatic brand overrides; `csl` styles the bibliography; stoplight thresholds add Green/Yellow/Red probability bands. | `None` |
| `executable` | `bool` | Opt-in executable academic manuscript mode. Replays the portable model through a Jupyter kernel in the project uv environment, verifies the manifest and requires the optional `execute` extra. Default rendering always uses precomputed results with `--no-execute`. | `False` |
| `progress` | `callable` | Optional callback receiving human-readable stage messages while building, rendering and publishing the report. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ReportArtifacts` | Paths to `report.json`, `manifest.json`, `references.bib`, figures, rendered reports per format and optional project source. |

## `render_report_bundle(bundle, output_dir, *, template_dir=None, template=None, brand_file=None, format=None, formats=None, pdf_engine=None, quarto=None, timeout=300.0, overwrite=True, keep_source=False, result=None, model=None, include_model_dag=None, model_dag=None, audience=None, sections=None, executable=False, progress=None)`

Render a precomputed report bundle with the external Quarto CLI.

The packaged template is copied to a temporary staging directory, the bundle is materialized there, Quarto runs with `--no-execute` for every requested format, and the rendered documents plus bundle artifacts are published to `output_dir`. No files are written to the current working directory.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `bundle` | `ReportBundle or mapping` | Report data contract to render. | *required* |
| `output_dir` | `str or Path` | Explicit output directory for published artifacts. | *required* |
| `template_dir` | `str or Path` | Custom Quarto template directory overriding the packaged template. | `None` |
| `template` | `('report', 'academic')` | Packaged template name. Defaults to `report`; `academic` selects the scholarly manuscript template (and defaults `audience` to `academic` when not supplied). | `"report"` |
| `brand_file` | `(str, Path or mapping)` | Brand YAML file copied as `brand.yml` in the staged project, or a brand mapping serialized to YAML. Defaults to the template's file. | `None` |
| `format` | `str, sequence of str or None` | Backward-compatible single format or sequence alias for `formats`. Supported values: `html`, `pdf`, `docx` or `all`. | `None` |
| `formats` | `str, sequence of str or None` | Output formats rendered from the same staged project in one call (default: `html`). Comma-separated strings and `all` are accepted. PDF defaults to Quarto's Typst engine; see `pdf_engine`. | `None` |
| `pdf_engine` | `str` | PDF engine: `typst` (default), `latex` or explicit LaTeX engine names such as `xelatex`, `lualatex`, `tectonic` or `pdflatex`. | `None` |
| `quarto` | `str or Path` | Explicit Quarto executable path; defaults to `quarto` on PATH. | `None` |
| `timeout` | `float` | Timeout in seconds for each Quarto subprocess. | `300.0` |
| `overwrite` | `bool` | If false, fail before rendering when `output_dir` is non-empty. | `True` |
| `keep_source` | `bool` | Copy the staged Quarto project source (excluding caches) to `output_dir/quarto-source`. | `False` |
| `result` | `SimulationResult` | Optional result for regenerating figures when rendering a loaded bundle without source figure files. | `None` |
| `model` | `Model` | Optional portable model used by executable academic mode or to regenerate model DAG assets when rendering a loaded bundle without runtime model state. | `None` |
| `include_model_dag` | `bool` | Explicitly enable or suppress the model DAG diagram/section for this render. | `None` |
| `model_dag` | `mapping or bool` | Model DAG configuration override for this render. | `None` |
| `audience` | `('consulting', 'technical', 'academic')` | Override the bundle audience preset for this render. | `"consulting"` |
| `sections` | `str or sequence of str` | Explicit ordered section selection overriding the bundle layout for this render. | `None` |
| `executable` | `bool` | Opt-in executable academic manuscript mode. Runs the portable model through a Jupyter kernel in the project uv environment, verifies the manifest and requires the optional `execute` extra; default rendering always uses `--no-execute`. | `False` |
| `progress` | `callable` | Optional callback receiving human-readable stage messages while preparing, rendering and publishing the report. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ReportArtifacts` | Paths to the bundle, figures and rendered documents for every format, plus Quarto version and command metadata. |

## `render_run_report(result_or_artifacts, *, output_dir, workspace_root=None, model_path=None, formats=('html',), template=None, audience=None, brand_file=None, branding=None, branding_preset=None, outputs=None, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, overwrite=True, keep_source=False, quarto=None, timeout=300.0, pdf_engine=None, progress=None)`

Render a report from an existing UI/service run without re-simulating.

The run result, model metadata and run manifest are linked to the workspace model version. `output_dir` is confined to the workspace when `workspace_root` is supplied. `progress` receives human-readable stage messages while the report is prepared, rendered and published.

## `replace_model_node(model, name, *, new_name=None, node_type, description='', value=None, distribution_type=None, parameters=None, truncation=None, expression=None, operation=None, inputs=None, rowwise=False)`

Return a cloned model with one node reconfigured and optionally renamed.

## `report_branding_preset(name)`

Return a copy of a named report branding preset mapping.

## `report_export_options()`

Return UI/report export options for templates, formats and branding.

## `resolve_safe_path(path, *, workspace_root=None, must_exist=False, expect=None, allowed_suffixes=None, max_bytes=None)`

Resolve a local path safely, optionally confined to a workspace root.

Unsafe path forms (empty paths, control characters, URLs, `..` traversal components, paths escaping the workspace root, unexpected file suffixes or oversized files) raise :class:`~skrisk.exceptions.InvalidParameterError` or the corresponding filesystem error. Symlinks are resolved before checking workspace confinement.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `path` | `str or Path` | Local path to resolve. Relative paths are resolved against `workspace_root` when supplied, otherwise the current directory. | *required* |
| `workspace_root` | `str or Path` | Existing directory that confines the resolved path. When omitted only structural traversal/URL checks apply. | `None` |
| `must_exist` | `bool` | Require the resolved path to exist. | `False` |
| `expect` | `('file', 'directory')` | Require the resolved path to be a file or directory. | `"file"` |
| `allowed_suffixes` | `sequence of str` | Allowed case-insensitive filename endings (checked before existence for output paths). | `None` |
| `max_bytes` | `int` | Maximum size for an existing file. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `Path` | Resolved absolute path. |

## `result_dashboard_csv(result_or_artifacts, table, *, outputs=None, selected_output=None, confidence_levels=(0.95,), risk_tail='upper', stoplight_thresholds=None)`

Return a canonical CSV string for one dashboard table.

## `run_export(model_path, *, output_path=None, output_dir=None, seed=None, nsim=None, sampler=None, chunk_size=None, workers=None, template_dir=None, brand_file=None, pdf_engine=None, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, include_report=True, report_formats=None, archive_format=None, include_samples=True, include_input_files=True, max_input_file_bytes=50 * 1024 * 1024, input_data_files=None, lockfile_path=None, overwrite=False, quarto=None, timeout=300.0, audience=None, sections=None, outputs=None, branding=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, progress=None)`

Run a model once and export an academic reproducibility package.

The model is simulated explicitly by this service and then passed with the precomputed result to :func:`skrisk.reproducibility.export_reproducibility_package`. The archive contains model YAML, run manifest, environment snapshot/requirements, input-data provenance, result tables/samples, Quarto source and report, README and citation metadata.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model_path` | `str or Path` | YAML model file to load and simulate once. | *required* |
| `output_path` | `str or Path` | Explicit archive file path (`.zip`, `.tar` or `.tar.gz`) or an existing directory. | `None` |
| `output_dir` | `str or Path` | Alias for `output_path`; directory targets receive the generated `<model-slug>-reproducibility.<ext>` archive. | `None` |
| `seed` | `optional` | Simulation overrides for this run. | `None` |
| `nsim` | `optional` | Simulation overrides for this run. | `None` |
| `sampler` | `optional` | Simulation overrides for this run. | `None` |
| `chunk_size` | `optional` | Simulation overrides for this run. | `None` |
| `workers` | `optional` | Simulation overrides for this run. | `None` |
| `template_dir` | `str \| Path \| None` |  | `None` |
| `brand_file` | `str \| Path \| None` |  | `None` |
| `pdf_engine` | `str \| Path \| None` |  | `None` |
| `include_sensitivity` | `str \| Path \| None` |  | `None` |
| `include_figures` | `bool` |  | `True` |
| `include_report` | `bool` |  | `True` |
| `report_formats` | `bool` |  | `True` |
| `quarto` | `bool` |  | `True` |
| `timeout` | `bool` |  | `True` |
| `audience` | `bool` |  | `True` |
| `sections` | `Sequence[str] \| str \| None` |  | `None` |
| `outputs` | `Sequence[str] \| str \| None` |  | `None` |
| `branding` | `Sequence[str] \| str \| None` |  | `None` |
| `stoplight_thresholds` | `Sequence[str] \| str \| None` |  | `None` |
| `stoplight_tail` | `Sequence[str] \| str \| None` |  | `None` |
| `stoplight_labels` | `Sequence[str] \| Mapping[str, str] \| None` | Forwarded to report rendering and package export. | `None` |
| `archive_format` | `('zip', 'tar', 'tar.gz')` | Explicit archive format; inferred from `output_path` when omitted. | `"zip"` |
| `include_samples` | `bool` | Include `results/samples.csv`. | `True` |
| `include_input_files` | `bool` | Copy permitted external input files recorded in the run manifest. | `True` |
| `max_input_file_bytes` | `int or None` | Skip larger input files while retaining their hashes/warnings. | `50 MiB` |
| `input_data_files` | `mapping or sequence` | Explicit external input files to copy in addition to manifest paths. | `None` |
| `lockfile_path` | `str or Path` | Explicit `uv.lock` to copy/use for `uv export --frozen`. | `None` |
| `overwrite` | `bool` | Replace an existing archive only when explicitly true. | `False` |
| `progress` | `callable` | Optional simulation progress callback. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ReproducibilityPackageArtifacts` | Archive path, format, files, checksums, package manifest and warnings. |

## `run_fit(data_path, *, column=None, candidates=None, method='mle', seed=None, n_mc_samples=199, fixed_parameters=None, header=None, delimiter=',', output_dir=None, csv_path=None)`

Fit candidate distributions to numeric sample data from a file.

Supports CSV/TSV, XLSX (with the optional `excel`/`openpyxl` extra) and JSON data files with a single numeric series or an explicit column selection. CSV/XLSX files are read through :func:`skrisk.data.load_data`. Uses :func:`skrisk.fit.fit_distributions` for ranking, goodness-of-fit and serialization.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `data_path` | `path - like` | CSV/TSV, XLSX or JSON data file. | *required* |
| `column` | `str` | Column to fit when the file has multiple columns. | `None` |
| `candidates` | `sequence of str or comma-separated str` | Candidate distribution names. Defaults to the fitting API default set. | `None` |
| `method` | `('mle', 'moments')` | Estimation method. | `"mle"` |
| `seed` | `int` | Seed for deterministic Anderson-Darling Monte Carlo p-values. | `None` |
| `n_mc_samples` | `int` | Monte Carlo sample count for Anderson-Darling p-values. | `199` |
| `fixed_parameters` | `mapping` | Fixed parameters forwarded to the fitting API. | `None` |
| `header` | `bool` | Whether a CSV/XLSX file contains a header row. `None` auto-detects a single headerless numeric CSV column. | `None` |
| `delimiter` | `str` | CSV delimiter. | `","` |
| `output_dir` | `path - like` | Write `fit.json` and `fit.csv` here. | `None` |
| `csv_path` | `path - like` | Explicit CSV output path. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `FitArtifacts` | Ranked results, JSON-safe payload, CSV table and written paths. |

## `run_model_file(model_path, *, output_dir, seed=None, nsim=None, sampler=None, manifest_path=None, chunk_size=None, workers=None, progress=None)`

Load, validate and run a model file, writing artifacts to a directory.

The model is loaded with :func:`skrisk.schema.load_model` (sharing schema validation with the Python API) and executed with :meth:`Model.run`. The service writes `manifest.json`, `results.json`, `summary.csv` and `samples.csv` inside `output_dir`.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model_path` | `path - like` | YAML model file to load. | *required* |
| `output_dir` | `path - like` | Explicit output directory. It is created when missing. | *required* |
| `seed` | `Any` | Seed override passed to :meth:`Model.run`. | `None` |
| `nsim` | `int` | Simulation count override passed to :meth:`Model.run`. | `None` |
| `sampler` | `str` | Sampling strategy override (canonical name or documented alias). | `None` |
| `manifest_path` | `path - like` | Explicit manifest path; defaults to `output_dir / "manifest.json"`. | `None` |
| `chunk_size` | `int` | Chunk size passed to :meth:`Model.run`. | `None` |
| `workers` | `int` | Worker process count passed to :meth:`Model.run`. | `None` |
| `progress` | `callable` | Progress callback receiving :class:`skrisk.engine.ProgressEvent`. The CLI provides Rich progress here; services never print. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `RunArtifacts` | Paths and structured metadata for the completed run. |

Raises:

| Type | Description |
| --- | --- |
| `FileNotFoundError` | If the model file does not exist. |
| `ModelSchemaError` | If the model file is invalid. |
| `ModelValidationError` | If the model or sampler is invalid. |
| `OSError` | If the output path cannot be written. |

## `run_report(model_path=None, *, output_dir, bundle_path=None, formats=None, seed=None, nsim=None, sampler=None, chunk_size=None, workers=None, template_dir=None, template=None, brand_file=None, csl=None, pdf_engine=None, executable=False, include_sensitivity=True, include_figures=True, include_model_dag=None, model_dag=None, keep_source=False, overwrite=True, quarto=None, timeout=300.0, audience=None, sections=None, outputs=None, branding=None, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, progress=None)`

Run a model (or load a bundle) and render a Quarto report.

When `model_path` is supplied the model is simulated once with the requested seed/nsim/sampling options and the resulting precomputed result is rendered using :func:`skrisk.reporting.render_report`. When `bundle_path` is supplied an existing `report.json` bundle is rendered without running a simulation. All requested formats (`html`, `pdf`, `docx` or `all`) are rendered from one staged project.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model_path` | `path - like` | YAML model file to load and run. | `None` |
| `output_dir` | `path - like` | Explicit output directory for bundle and rendered artifacts. | *required* |
| `bundle_path` | `path - like` | Existing report bundle (`report.json`) to render without a model. | `None` |
| `formats` | `str or sequence of str` | Output formats: `html`, `pdf`, `docx` or `all`. Defaults to `html`; PDF uses Quarto's Typst engine unless `pdf_engine` selects LaTeX. | `None` |
| `seed` | `optional` | Simulation overrides used when `model_path` is supplied. | `None` |
| `nsim` | `optional` | Simulation overrides used when `model_path` is supplied. | `None` |
| `sampler` | `optional` | Simulation overrides used when `model_path` is supplied. | `None` |
| `chunk_size` | `optional` | Simulation overrides used when `model_path` is supplied. | `None` |
| `workers` | `optional` | Simulation overrides used when `model_path` is supplied. | `None` |
| `template_dir` | `path - like` | Custom Quarto template directory. | `None` |
| `brand_file` | `path - like or mapping` | Brand YAML file or mapping copied as `brand.yml` in the staging project. | `None` |
| `pdf_engine` | `str` | PDF engine: `typst` (default), `latex` or an explicit LaTeX engine. | `None` |
| `include_sensitivity` | `bool` | Include local sensitivity tables and figures in the report bundle. | `True` |
| `include_figures` | `bool` | Include local sensitivity tables and figures in the report bundle. | `True` |
| `keep_source` | `bool` | Copy the staged Quarto source project to `output_dir/quarto-source`. | `False` |
| `overwrite` | `bool` | If false, fail when `output_dir` is non-empty. | `True` |
| `quarto` | `path - like` | Explicit Quarto executable path. | `None` |
| `timeout` | `float` | Timeout in seconds for each Quarto render invocation. | `300.0` |
| `audience` | `('consulting', 'technical', 'academic')` | Default section preset/template for the report. Defaults to consulting; academic selects the scholarly manuscript template. | `"consulting"` |
| `sections` | `str or sequence of str` | Explicit section selection (names or comma-separated string) overriding the audience preset. | `None` |
| `outputs` | `str or sequence of str` | Model output nodes to include in summary, risk, stoplight, sensitivity and figure sections. | `None` |
| `branding` | `mapping` | Branding overrides merged with model metadata/report settings (name, logo, colors, typography, contact, footer, classification). | `None` |
| `template` | `('report', 'academic')` | Packaged template name. Defaults to `report` (or `academic` when `audience="academic"`). | `"report"` |
| `csl` | `path - like or mapping` | Optional CSL citation style for the manuscript/report bibliography. | `None` |
| `executable` | `bool` | Opt-in executable academic manuscript mode. Replays the portable model through a Jupyter kernel in the project uv environment (requires the `execute` extra); default rendering never executes code. | `False` |
| `stoplight_thresholds` | `float or sequence of float` | Strictly increasing stoplight cut points for the report. | `None` |
| `stoplight_tail` | `('upper', 'lower')` | Stoplight tail; defaults to the report risk tail. | `"upper"` |
| `stoplight_labels` | `sequence of str or mapping` | Stoplight band labels or node display labels. | `None` |
| `progress` | `callable` | Optional callback receiving human-readable report rendering stages. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ReportArtifacts` | Paths to the bundle, figures and rendered report(s), plus Quarto version and command metadata. |

## `run_scenario_comparison(model_path, *, scenarios=None, scenarios_path=None, seed=None, nsim=None, sampler=None, chunk_size=None, workers=None, output_dir=None, manifest_path=None, csv_path=None)`

Run named scenarios from a model file and export comparison tables.

Scenarios come from `scenarios`, `scenarios_path` (JSON/YAML) or the model's declared `scenarios` section. The comparison shares :func:`skrisk.scenarios.run_scenarios` with the Python API and can write `scenarios.json`, `scenarios.csv` and a verifiable scenario manifest (`manifest.json` by default).

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model_path` | `path - like` | YAML model file to load. | *required* |
| `scenarios` | `mapping or sequence` | Explicit scenario definitions (same forms accepted by :func:`skrisk.scenarios.run_scenarios`). | `None` |
| `scenarios_path` | `path - like` | JSON or YAML file containing scenario definitions. | `None` |
| `seed` | `optional` | Simulation overrides shared with :func:`run_scenarios`. | `None` |
| `nsim` | `optional` | Simulation overrides shared with :func:`run_scenarios`. | `None` |
| `sampler` | `optional` | Simulation overrides shared with :func:`run_scenarios`. | `None` |
| `chunk_size` | `optional` | Simulation overrides shared with :func:`run_scenarios`. | `None` |
| `workers` | `optional` | Simulation overrides shared with :func:`run_scenarios`. | `None` |
| `output_dir` | `path - like` | Directory for default JSON/CSV/manifest artifacts. | `None` |
| `manifest_path` | `path - like` | Explicit scenario manifest path. | `None` |
| `csv_path` | `path - like` | Explicit summary CSV path. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ScenarioArtifacts` | Comparison object, summary table, JSON-safe payload and written paths. |

## `run_scenarios(model, scenarios, *, nodes=None, outputs=None, output=None, confidence_levels=(0.95,), confidence_level=None, tail='upper', labels=None, units=None, targets=0.0, stoplight_thresholds=None, stoplight_tail=None, stoplight_labels=None, percentiles=None, summary_method='batch_means', summary_confidence_level=0.95, summary_n_batches=None, summary_n_bootstrap=500, summary_seed=None, summary_convergence_tolerance=0.1, seed=None, nsim=None, sampling=None, chunk_size=None, memory_limit_bytes=None, weights=None, workers=None)`

Run named scenarios from one model and return a comparison object.

Scenario overrides may define input node values, distribution parameter overrides and model settings (`seed`, `nsim`, `sampling`). Each scenario runs on an independent model clone with deterministic RNG streams; weights are normalized across scenarios and recorded in every result metadata/manifest along with the scenario specification.

## `run_sensitivity_analysis(model_path, *, output_node=None, method='local', seed=None, nsim=None, sampler=None, factors=None, include_intermediate=False, output_dir=None, csv_path=None, progress=None)`

Run local, tornado or global Sobol sensitivity analysis for a model file.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model_path` | `path - like` | YAML model file to load and simulate/analyze. | *required* |
| `output_node` | `str` | Node to analyze. Defaults to the model's single output; required when the model has multiple outputs. | `None` |
| `method` | `('local', 'tornado', 'sobol')` | Local regression/correlation sensitivity, quantile tornado data or global Saltelli/Jansen Sobol indices. | `"local"` |
| `seed` | `Any` | Seed override for simulation/Sobol design. | `None` |
| `nsim` | `int` | Simulation count. Local/tornado use the model `nsim` when omitted; Sobol uses 1024 when omitted. | `None` |
| `sampler` | `str` | Sampling strategy override. Sobol defaults to `"sobol"`; local and tornado default to the model sampler. | `None` |
| `factors` | `sequence of str or comma-separated str` | Explicit factor node names. | `None` |
| `include_intermediate` | `bool` | Include intermediate formula/operation ancestors as factors for local or tornado analysis. | `False` |
| `output_dir` | `path - like` | Write `sensitivity.json` and `sensitivity.csv` here. | `None` |
| `csv_path` | `path - like` | Explicit CSV output path (overrides the default CSV path). | `None` |
| `progress` | `callable` | Progress callback forwarded to `Model.run` for local/tornado methods. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SensitivityArtifacts` | Structured JSON-safe payload, library result, table and written paths. |

## `samples_dataframe(result, nodes=None)`

Return per-node sample observations as a typed DataFrame.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Result whose node values should be exported. Defaults to all nodes in result order; pass `nodes=result.output_names` for outputs only. | *required* |
| `nodes` | `str or sequence of str` | Explicit node names to include. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `DataFrame` | One column per node, preserving numeric/boolean dtypes. Ragged/object values are serialized as canonical JSON strings for CSV/Parquet interoperability. |

## `save_model_document(model_or_document, path, *, workspace_root=None, overwrite=False)`

Validate and atomically save a model to an explicit workspace path.

This is the only workspace model function that writes a model file. It refuses existing targets unless `overwrite=True` and writes via a temporary file in the target directory followed by an atomic replace so a failed save cannot leave a partial model.

## `sensitivity_analysis(result, output, factors=None, *, include_intermediate=False, low_quantile=DEFAULT_LOW_QUANTILE, high_quantile=DEFAULT_HIGH_QUANTILE, conditional_bins=DEFAULT_CONDITIONAL_BINS, labels=None, units=None)`

Compute local sensitivity metrics for one output node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Simulation result to analyze. | *required* |
| `output` | `str` | Output node name. | *required* |
| `factors` | `str or sequence of str` | Explicit factor nodes. Defaults to primitive input/random ancestors of the output; intermediate operation nodes require `include_intermediate=True` or explicit inclusion. | `None` |
| `include_intermediate` | `bool` | Include operation/formula ancestors as sensitivity factors. | `False` |
| `low_quantile` | `float` | Tail quantiles for conditional expectation summaries. | `0.10 / 0.90` |
| `high_quantile` | `float` | Tail quantiles for conditional expectation summaries. | `0.10 / 0.90` |
| `conditional_bins` | `int` | Number of quantile bins for the conditional variance contribution (correlation ratio); low-cardinality discrete factors use unique values. | `5` |
| `labels` | `mapping` | Optional node display labels and units. | `None` |
| `units` | `mapping` | Optional node display labels and units. | `None` |

## `set_model_correlation_group(model, nodes, matrix, *, group_index=None)`

Return a cloned model with a validated correlation group added/replaced.

## `set_model_scenario(model, *, name, description='', weight=1.0, inputs=None, distributions=None, settings=None, original_name=None)`

Return a cloned model with a validated scenario added or updated.

Scenario overrides use the portable model scenario format: input values, distribution parameter mappings (or full distribution mappings), and settings (`seed`, `nsim` or `sampling`). Validation serializes the candidate model so unknown nodes, bad parameters, invalid weights/settings and duplicate names produce actionable errors before anything is saved.

## `sobol_indices(model, output=None, *, factors=None, nsim=_DEFAULT_NSIM, seed=None, sampling='sobol', scramble=True, n_bootstrap=_DEFAULT_N_BOOTSTRAP, confidence_level=_DEFAULT_CONFIDENCE_LEVEL, convergence_points=None, labels=None, units=None)`

Estimate first-order and total-effect Sobol indices for a model output.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Validated or unvalidated model with distribution factors and an output. | *required* |
| `output` | `str` | Output node to analyze. Optional when the model has exactly one output. | `None` |
| `factors` | `sequence of str` | Distribution nodes to vary. Defaults to all distribution ancestors of the selected output; unselected distribution ancestors are held at their median value with a warning. | `None` |
| `nsim` | `int` | Base sample size `N`. Total model evaluations are `N * (len(factors) + 2)`. Powers of two are recommended for Sobol QMC. | `1024` |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed for the Saltelli design and deterministic bootstrap. Defaults to `model.seed`. | `None` |
| `sampling` | `(str, Sampler or mapping)` | Design sampler: scrambled Sobol (default), Halton, Latin Hypercube or Monte Carlo. | `"sobol"` |
| `scramble` | `bool` | Whether QMC designs are scrambled. | `True` |
| `n_bootstrap` | `int` | Number of bootstrap resamples for standard errors and confidence intervals (0 disables uncertainty intervals). | `200` |
| `confidence_level` | `float` | Confidence level for bootstrap intervals. | `0.95` |
| `convergence_points` | `sequence of int` | Base sample budgets at which to report convergence checkpoints. Must be at least 2 and at most `nsim`. | `None` |
| `labels` | `mapping of str to str` | Optional display labels/units for factors in tabular output. | `None` |
| `units` | `mapping of str to str` | Optional display labels/units for factors in tabular output. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `SobolResult` | Mapping of factor names to :class:`SobolIndex` estimates, plus convergence checkpoints, warnings and DataFrame/JSON serialization. |

## `summarize_result(result, *, nodes=None, confidence_levels=(0.95,), risk_tail='upper', include_sensitivity=True, sensitivity=None, labels=None, units=None)`

Summarize a precomputed result without running a simulation.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `result` | `SimulationResult` | Completed simulation result to summarize. | *required* |
| `nodes` | `str or sequence of str` | Output nodes to summarize. Defaults to the result's declared outputs (or all result nodes when no outputs are declared). | `None` |
| `confidence_levels` | `float or sequence of float` | Confidence levels for VaR/CVaR metrics. | `(0.95,)` |
| `risk_tail` | `('upper', 'lower')` | Tail used for risk metrics. | `"upper"` |
| `include_sensitivity` | `bool` | Derive local sensitivity records for each summarized output when `sensitivity` is not supplied. | `True` |
| `sensitivity` | `SensitivityResult or sequence of mappings` | Precomputed sensitivity result or records to include instead of deriving local sensitivity. | `None` |
| `labels` | `mapping` | Display labels and units forwarded to analytics functions. | `None` |
| `units` | `mapping` | Display labels and units forwarded to analytics functions. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `ResultSummary` | JSON-safe summary, risk, sensitivity, manifest and metadata payload. |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If `result` is not a simulation result or inputs are invalid. |

## `tornado_data(result, output, factors=None, *, low_quantile=DEFAULT_LOW_QUANTILE, high_quantile=DEFAULT_HIGH_QUANTILE, quantiles=None, include_intermediate=False, labels=None, units=None)`

Build tornado-chart-ready low/high quantile swing data.

For each factor, observations at or below the `low_quantile` and at or above the `high_quantile` are selected; `output_low`/`output_high` are conditional mean outputs on those groups and `swing = output_high - output_low`. Rows are sorted by `abs(swing)` descending with factor name as deterministic tie-breaker. No plotting is performed here.

## `update_model_metadata(model, *, title=None, description=None, authors=None, assumptions=None, citations=None, organization=None, prepared_for=None, units=None)`

Return a cloned model with edited metadata while preserving all else.

Only the supplied fields are updated (`None` preserves the existing field). Text fields set to an empty string are removed; list fields set to an empty string/sequence remove the corresponding metadata key. `units` accepts a mapping or newline-separated `node=unit` text lines. Other metadata keys, nodes, correlations, scenarios and report settings are preserved without loss.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `model` | `Model` | Model to clone and edit. | *required* |
| `title` | `str` | Replacement text metadata values. | `None` |
| `description` | `str` | Replacement text metadata values. | `None` |
| `organization` | `str` | Replacement text metadata values. | `None` |
| `prepared_for` | `str` | Replacement text metadata values. | `None` |
| `authors` | `str or sequence of str` | Replacement list metadata. Strings are split into non-empty lines; sequences are normalized into lists of non-empty strings. | `None` |
| `assumptions` | `str or sequence of str` | Replacement list metadata. Strings are split into non-empty lines; sequences are normalized into lists of non-empty strings. | `None` |
| `citations` | `str or sequence of str` | Replacement list metadata. Strings are split into non-empty lines; sequences are normalized into lists of non-empty strings. | `None` |
| `units` | `mapping or str` | Replacement node unit mapping, or `node=unit` lines. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `Model` | Edited clone; the original model is unchanged. |

## `update_model_settings(model, *, seed=None, nsim=None, sampling=None)`

Return a cloned model with updated default execution settings.

`None` preserves each setting. The seed must be a portable integer or string, `nsim` a positive integer and `sampling` a canonical sampler name or configuration accepted by :func:`normalize_sampler`.

## `validate_correlation_matrix(matrix, *, tolerance=1e-08)`

Validate and return a target correlation matrix as float array.

The matrix must be numeric, square (at least two nodes), finite, symmetric, have a unit diagonal, entries within `[-1, 1]` and be positive semidefinite. Singular positive-semidefinite matrices (for example perfect correlation `[[1, 1], [1, 1]]`) are accepted.

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | With an actionable explanation when a constraint is violated. |

## `validate_correlation_matrix_editor(nodes, matrix)`

Validate a correlation matrix independently of a model.

## `validate_formula_expression(model, expression, *, input_mapping=None, node_name=None)`

Validate a safe formula and its variable references without mutation.

## `validate_model_correlation(model, nodes, matrix, *, group_index=None)`

Validate selected correlation nodes and matrix constraints for the editor.

## `validate_model_dict(data)`

Validate a raw model mapping against the schema and model rules.

## `validate_model_file(source)`

Validate a YAML model file and return a collected report.

## `validate_model_object(model)`

Validate an in-memory model graph and portable schema representation.

## `validate_model_path(path)`

Validate a model file using the same loader/schema as the Python API.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `path` | `path - like` | YAML model file to validate. | *required* |

Returns:

| Type | Description |
| --- | --- |
| `ValidationReport` | Collected errors and warnings, including node and document paths. |

## `validate_model_yaml(data)`

Validate YAML model text/bytes without writing any file.

## `validate_seed(seed)`

Validate that `seed` is a supported deterministic seed type.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed value to validate. | *required* |

Raises:

| Type | Description |
| --- | --- |
| `InvalidParameterError` | If the seed type is unsupported. |

## `write_run_manifest(source, path, *, indent=2)`

Write a run manifest as JSON and return the written path.

## Optional local UI workbench

Optional local-first NiceGUI application shell for scikit-risk.

The UI package is an optional presentation layer. Importing :mod:`skrisk.ui` does not require NiceGUI until the application or launcher is used; install the optional dependencies with `uv sync --extra ui`.

## `DEFAULT_UI_HOST = '127.0.0.1'`

## `DEFAULT_UI_PORT = 8080`

## `UI_LOGO_PATH = Path(__file__).with_name('logo.png')`

## ``_NATIVE_GUIDANCE = 'Native window mode requires the optional pywebview dependency. Install it in the project environment with `uv add pywebview` (or `pip install pywebview`) and try again.'``

## ``_NICEGUI_GUIDANCE = "NiceGUI is required for `skrisk ui`. Install the optional UI extra with `uv sync --extra ui` (or `pip install 'scikit-risk[ui]'`) and try again."``

## `__all__ = ['DEFAULT_UI_HOST', 'DEFAULT_UI_PORT', 'UiBindingError', 'UiDependencyError', 'build_ui', 'ensure_available', 'is_available', 'is_loopback_host', 'launch_ui', 'resolve_bind_address']`

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `UiBindingError`

Bases: `InvalidParameterError`

Raised when a UI server host binding is invalid or unsafe.

## `UiDependencyError`

Bases: `RuntimeError`

Raised when the optional NiceGUI UI dependencies are unavailable.

## `_require_nicegui()`

## `build_ui(workspace_root=None, *, service=None, state=None)`

Build and register the NiceGUI application shell pages.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `workspace_root` | `str or Path` | Workspace directory confining model/input/output paths. Defaults to the current working directory. | `None` |
| `service` | `ApplicationService` | Preconfigured application service instance. When omitted a service is created for `workspace_root`. | `None` |
| `state` | `UIState` | Prebuilt shell state object (primarily for tests/embedding). | `None` |

Returns:

| Type | Description |
| --- | --- |
| `UIState` | Shared application shell state. |

## `ensure_available()`

Raise :class:`UiDependencyError` with install guidance if NiceGUI is absent.

## `is_available()`

Return whether the optional NiceGUI dependency is importable.

## `is_loopback_host(host)`

Return whether `host` is a local loopback address or hostname.

## `launch_ui(*, host=None, port=DEFAULT_UI_PORT, allow_remote=False, workspace_root=None, service=None, show=True, reload=False, title='scikit-risk · Monte Carlo workbench', native=False, window_size=None)`

Launch the local NiceGUI application shell.

The server binds to `127.0.0.1` by default. Non-loopback hosts require `allow_remote=True` explicitly.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `host` | `str` | Bind host; defaults to `"127.0.0.1"`. | `None` |
| `port` | `int` | TCP port in the range 1–65535. | `8080` |
| `allow_remote` | `bool` | Explicit opt-in for exposing the app on non-loopback interfaces. | `False` |
| `workspace_root` | `str or Path` | Workspace directory confining UI file operations. | `None` |
| `service` | `ApplicationService` | Optional prebuilt application service instance. | `None` |
| `show` | `bool` | Automatically open the default browser tab. | `True` |
| `reload` | `bool` | Enable NiceGUI auto-reload (normally disabled for the CLI). | `False` |
| `title` | `str` | Browser/page title prefix. | `'scikit-risk · Monte Carlo workbench'` |
| `native` | `bool` | Open the UI in an optional native desktop window using NiceGUI native mode and pywebview. Requires a loopback host and pywebview installed. | `False` |
| `window_size` | `tuple of int` | Native window `(width, height)` in pixels; implies `native=True`. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `UIState` | The shell state after server shutdown (useful for embedding/tests). |

## `resolve_bind_address(host=None, *, allow_remote=False)`

Validate a UI bind host, defaulting to local loopback only.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `host` | `str` | Bind host name or IP address. Defaults to `"127.0.0.1"`. | `None` |
| `allow_remote` | `bool` | Explicit opt-in required for non-loopback bind addresses such as `0.0.0.0` or a LAN interface address. | `False` |

Returns:

| Type | Description |
| --- | --- |
| `str` | Normalized host string suitable for `ui.run(host=...)`. |

Raises:

| Type | Description |
| --- | --- |
| `UiBindingError` | If `host` is malformed or non-loopback without `allow_remote=True`. |

## Exceptions

Exception hierarchy for scikit-risk.

## `__all__ = ['CycleError', 'ExpressionError', 'ExpressionSyntaxError', 'InvalidParameterError', 'ModelSchemaError', 'ModelValidationError', 'ReplayMismatchError', 'SerializationError', 'SimulationCancelled', 'SkriskError', 'UnknownDistributionError', 'UnknownOperationError', 'UnknownVariableError', 'UnsafeExpressionError']`

## `CycleError`

Bases: `ModelValidationError`

Raised when a model dependency graph contains a cycle.

## `ExpressionError`

Bases: `ModelValidationError`

Base class for safe expression DSL errors.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `expression` | `str or None` | Source expression text that caused the error. |
| `position` | `int or None` | 1-based character position of the error in `expression` when known. |

### `expression = expression`

### `position = position`

### `__init__(message, *, expression=None, position=None)`

## `ExpressionSyntaxError`

Bases: `ExpressionError`

Raised when an expression cannot be parsed.

## `InvalidParameterError`

Bases: `ModelValidationError`

Raised when distribution parameters or operation arguments are invalid.

## `ModelSchemaError`

Bases: `SerializationError`

Raised when model file parsing, schema validation or migration fails.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `issues` | `tuple of skrisk.validation.ValidationIssue` | Collected node- and path-level issues, when available. |
| `report` | `ValidationReport or None` | Full validation report attached by loaders, when available. |

### `issues = tuple(issues)`

### `report = report`

### `__init__(message, *, issues=(), report=None)`

## `ModelValidationError`

Bases: `SkriskError`, `ValueError`

Raised when a model definition is invalid.

When raised from :meth:`skrisk.model.Model.run`, the exception may carry the collected :class:`skrisk.validation.ValidationReport` on its `report` attribute.

## `ReplayMismatchError`

Bases: `SerializationError`

Raised when a manifest replay does not reproduce recorded results.

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `verification` | `ReplayVerification or None` | Structured verification report with checksum and environment details. |
| `diagnostics` | `dict or None` | JSON-friendly diagnostics for the failed verification. |

### `diagnostics = verification.to_dict() if verification is not None and hasattr(verification, 'to_dict') else None`

### `verification = verification`

### `__init__(message, *, verification=None)`

## `SerializationError`

Bases: `SkriskError`

Raised when saving or loading a model fails.

## `SimulationCancelled`

Bases: `SkriskError`

Raised when a simulation is cancelled by a progress callback.

## `SkriskError`

Bases: `Exception`

Base class for all public scikit-risk exceptions.

## `UnknownDistributionError`

Bases: `ModelValidationError`

Raised when a model references an unsupported distribution.

## `UnknownOperationError`

Bases: `ModelValidationError`, `AttributeError`

Raised when a model or expression references an unknown operation.

## `UnknownVariableError`

Bases: `ExpressionError`

Raised when an expression references a variable not supplied to it.

### `variable = variable`

### `__init__(message, *, expression=None, position=None, variable=None)`

## `UnsafeExpressionError`

Bases: `ExpressionError`

Raised when an expression uses disallowed syntax or functions.

## Legacy compatibility

Bases: `DiGraph`

Legacy graph-based risk project compatibility shim.

.. deprecated:: `RiskProject` is deprecated and will be removed no earlier than `v1.0.0`. Use :class:`skrisk.model.Model` for new models and see the :doc:`migration guide <migrating-from-riskproject>` for behavior differences and conversion guidance.

The legacy API stores mutable values and statistics directly on graph nodes and draws random observations from one shared `numpy.random.Generator`. The v2 :class:`skrisk.model.Model` API replaces this with immutable node specifications, deterministic per-node streams, a validated DAG and a :class:`skrisk.results.SimulationResult`.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `(int, str, bytes or SeedSequence)` | Seed used for the legacy shared random generator. | `42` |
| `nsim` | `int` | Number of simulated observations. | `1000` |

Attributes:

| Name | Type | Description |
| --- | --- | --- |
| `seed` | `Any` | Current seed value (setting it resets the legacy generator). |
| `nsim` | `int` | Number of simulated observations. |
| `rng` | `Generator` | Legacy shared random generator. |
| `plot_palette` | `list of str` | Legacy plotting palette. |
| `plot_style` | `str` | Legacy plotting style name. |
| `last_generated_graphic` | `str` | Path of the most recently generated legacy plot. |

Examples:

```
>>> project = RiskProject(seed=42, nsim=100)
>>> project.add_input("price", 10.0)
>>> project.add_formula("revenue", "price * 2")
>>> project.eval("revenue")
```

## `_seed = seed`

## `last_generated_graphic = ''`

## `nsim = nsim`

## `plot_palette = DEFAULT_PLOT_PALETTE`

## `plot_style = DEFAULT_PLOT_STYLE`

## `rng = default_rng(seed)`

## `seed`

Legacy random seed; setting it resets the shared generator.

## `__init__(seed=42, nsim=1000)`

## `_legacy_distribution(name)`

## `_legacy_plot_theme()`

## `_legacy_subclass_operation(name)`

Resolve legacy methods defined on user subclasses of RiskProject.

This compatibility path never exposes graph methods from `RiskProject` itself; new code should register operations with :mod:`skrisk.operations` or use :class:`skrisk.model.Model`.

## `add_decision(name, incoming_nodes, condition, parameters, description='')`

Add a legacy decision node (not supported by the v2 engine).

.. deprecated:: Decision nodes remain stored for graph compatibility only and are not evaluated by :meth:`eval` or convertible with :meth:`to_model`. Model branches with safe formula conditionals or separate scenarios.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Name of the decision node. | *required* |
| `incoming_nodes` | `tuple of str` | Names of predecessor nodes. | *required* |
| `condition` | `callable` | Legacy condition callable. | *required* |
| `parameters` | `mapping of str to Any` | Legacy condition parameters. | *required* |
| `description` | `str` | Human-readable summary of the node. | `''` |

## `add_formula(name, expression, incoming_nodes=None, description='', graphtype='histogram')`

Add a safe expression formula node to a legacy `RiskProject`.

Expressions are validated immediately and evaluated safely without Python `eval`. `incoming_nodes` may map expression variable names to node names; by default each variable refers to the node with the same name.

## `add_goal(name, operation, incoming_nodes, description='', graphtype='histogram')`

Creates a goal/output node, which serves as an endpoint for the network.

Parameters: name Name of the node. operation Registered operation name or callable. incoming\_nodes Tuple with names for the input nodes whose value(s) will be taken as parameters for the function. description Comprehensive summary about the node.

## `add_input(name, value, description='')`

Add a fixed-value input node to the legacy graph.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Name of the node. | *required* |
| `value` | `Any` | Value returned when the node is evaluated. | *required* |
| `description` | `str` | Human-readable summary of the node. | `''` |

## `add_operation(name, operation, incoming_nodes, description='', graphtype='histogram')`

Creates a node that performs an operation on incoming nodes when evaluated.

Parameters: name Name of the node. operation Registered operation name (see :mod:`skrisk.operations`) or a callable. Legacy subclass method names remain supported for backwards compatibility. incoming\_nodes Tuple with names for the input nodes whose value(s) will be taken as parameters, or a mapping from operation parameter names to incoming node names. description Comprehensive summary about the node.

## `add_random(name, distribution, parameters, description='', graphtype='histogram')`

Add a legacy random node sampled from a NumPy distribution.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `name` | `str` | Name of the node. | *required* |
| `distribution` | `str` | Name of the NumPy generator distribution method. | *required* |
| `parameters` | `mapping of str to Any` | Keyword parameters passed to the distribution. | *required* |
| `description` | `str` | Human-readable summary of the node. | `''` |
| `graphtype` | `('histogram', 'pie')` | Legacy report chart type for the node. | `"histogram"` |

## `binomial(n, p)`

Returns a RiskProject.nsim-sized array of samples drawn from a binomial distribution.

Parameters: n Number of trials for which success will be evaluated during each simulation. p Probability of success for each trial.

## `eval(node)`

Evaluate a legacy graph node and cache its value.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `node` | `str` | Name of the node to evaluate (usually a goal node). | *required* |

Returns:

| Type | Description |
| --- | --- |
| `Any` | Evaluated value stored on the node. Stochastic nodes return arrays of length `nsim`; input and scalar operations return scalars. |

## `gamma(shape, scale)`

Returns a RiskProject.nsim-sized array of randomly generated numbers using a gamma distribution.

Parameters: shape Lower limit of the distribution. \# TODO: Change this description! scale Most likely value of the distribution.

## `generate_histogram(node, title='', file_path=None, **kwargs)`

Generate a histogram for a node (deprecated legacy API).

.. deprecated:: Use :meth:`skrisk.results.SimulationResult.histogram` or :func:`skrisk.visualization.plot_histogram` for explicit figure handling, themes and output paths. This method delegates to the new visualization backend and writes an incrementally named PNG inside `file_path` (or a fresh temporary directory when omitted). It will be removed no earlier than `v1.0.0`.

## `generate_piechart(node, title='', file_path=None, **kwargs)`

Generate a pie chart for a node (deprecated legacy API).

.. deprecated:: Use :meth:`skrisk.results.SimulationResult.pie` or :func:`skrisk.visualization.plot_pie` instead. This delegate keeps the legacy output naming and temporary-directory fallback and will be removed no earlier than `v1.0.0`.

## `generate_report(file, skip=None, histogram_bins=10, markdown_dir=None)`

Generate a legacy Markdown report for the current graph.

.. deprecated:: The SnakeMD report generator is a legacy API retained for compatibility; it will be removed no earlier than `v1.0.0`. Use `SimulationResult` tables/charts with the future reporting bundle API or export the data directly.

All generated files (report and plots) are written inside the directory of `file`. No artifacts are written to the current working directory unless the report path itself points there.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `file` | `path - like` | Output `.md` path (with or without extension). | *required* |
| `skip` | `str or iterable of str` | Node names to exclude from the report. | `None` |
| `histogram_bins` | `int` | Number of histogram bins. | `10` |
| `markdown_dir` | `path - like` | Directory containing optional `<node>.md` description files. Defaults to the report output directory. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `Any` | The SnakeMD document returned by the legacy reporter. |

## `generate_stats(node, ignore=None, additional=None)`

Compute and store legacy summary statistics for a node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `node` | `str` | Name of the node whose evaluated value will be summarized. | *required* |
| `ignore` | `Any` | Reserved legacy argument (ignored). | `None` |
| `additional` | `Any` | Reserved legacy argument (ignored). | `None` |

Returns:

| Type | Description |
| --- | --- |
| `dict of str to Any` | Basic summary statistics stored on the node. |

## `input_nodes()`

Return node names whose legacy `node_type` is `"input"`.

## `print_stats(node, include=None)`

Print stored legacy statistics for a node.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `node` | `str` | Name of the node whose statistics will be printed. | *required* |
| `include` | `iterable of str` | Optional statistic names to print. All available statistics are printed when omitted. | `None` |

## `random_nodes()`

Return node names whose legacy `node_type` is `"random"`.

## `run()`

Legacy no-op placeholder retained for API compatibility.

## `to_model(*, seed=None, nsim=None, metadata=None)`

Convert this legacy graph into a declarative v2 :class:`Model`.

Inputs, random nodes, formulas, callable/registered operations and goal nodes are translated to equivalent :class:`skrisk.model.Model` nodes. The conversion is structural: results differ from legacy evaluation because v2 uses deterministic per-node RNG streams and vectorized evaluation. Legacy subclass operation methods and decision nodes require manual migration.

Parameters:

| Name | Type | Description | Default |
| --- | --- | --- | --- |
| `seed` | `Any` | Seed override for the returned model (defaults to `self.seed`). | `None` |
| `nsim` | `int` | Simulation size override (defaults to `self.nsim`). | `None` |
| `metadata` | `mapping of str to Any` | Metadata attached to the returned model. | `None` |

Returns:

| Type | Description |
| --- | --- |
| `Model` | Declarative model equivalent of this graph. |

Raises:

| Type | Description |
| --- | --- |
| `ModelValidationError` | If a node type cannot be converted automatically (for example a legacy subclass operation name or a decision node). |

## `triangular(left, mode, right)`

Returns a RiskProject.nsim-sized array of randomly generated numbers using a triangular distribution.

Parameters: left Lower limit of the distribution. mode Most likely value of the distribution. right Upper limit of the distribution.

## `validate_goals()`

Return whether all goal nodes are graph sinks.

## `validate_inputs()`

Return whether input nodes have no incoming graph edges.
