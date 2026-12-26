# Public API and versioning

The stable public Python API is the set of names re-exported from the
top-level `skrisk` package and listed in `skrisk.__all__`. Import public
objects from `skrisk`; implementation modules and names starting with an
underscore are private and may change without notice.

```python
from skrisk import Model, Normal, SimulationResult, load_model

model = Model(seed=42, nsim=1_000)
model.add_distribution("x", Normal(mu=0.0, sigma=1.0))
model.add_output_formula("y", "2 * x + 1")
result: SimulationResult = model.run()
```

`skrisk.__all__` is sorted, unique and contains only public objects (never
modules or private helpers). All public callables have inspectable signatures,
PEP 484/604 annotations and NumPy-style docstrings; the package ships a
`py.typed` marker so type checkers use the annotations.

## Public import surface

The top-level package is organized into these functional groups:

| Area | Public names |
| --- | --- |
| Core model and results | `Model`, `SimulationResult`, `SimulationRunner`, `ProgressEvent` |
| Distributions | `Distribution`, `DiscreteDistribution`, `Normal`, `Uniform`, `Triangular`, `PERT`, `Lognormal`, `Beta`, `Gamma`, `Weibull`, `Exponential`, `Binomial`, `Poisson`, `NegativeBinomial`, `Geometric`, `DiscreteValues`, `Categorical`, `Empirical`, `Histogram`, `DISTRIBUTION_REGISTRY`, `available_distributions`, `get_distribution`, `distribution_from_dict`, `register_distribution` |
| Sampling and RNG | `Sampler`, `SAMPLING_METHODS`, `get_sampler`, `create_sampler`, `normalize_sampler`, `normalize_sampling_method`, `list_sampling_methods`, `inverse_cdf_transform`, `RNG_SCHEME_VERSION`, `RowRNGStream`, `correlation_rng`, `correlation_seed_words`, `node_rng`, `node_seed_hex`, `node_seed_sequence`, `node_seed_words`, `observation_rng`, `sampling_rng`, `sampling_seed_words`, `seed_fingerprint` |
| Operations and expressions | `OperationSpec`, `OPERATION_REGISTRY`, `available_operations`, `get_operation`, `operation_name`, `operation`, `register_operation`, `operation_to_dict`, `operation_from_dict`, `npv`, `irr`, `Expression`, `compile_expression`, `parse_expression`, `validate_expression`, `evaluate_expression`, `expression_from_dict` |
| Correlations | `CorrelationGroupSampler`, `validate_correlation_matrix`, `latent_correlation_from_spearman`, `spearman_correlation_matrix`, `correlation_diagnostics` |
| Model files and hashing | `load_model`, `loads_model`, `dump_model`, `dumps_model`, `model_from_dict`, `model_to_dict`, `validate_model_file`, `validate_model_dict`, `validate_model_data`, `model_schema`, `model_schema_json`, `MODEL_FORMAT_VERSION`, `FORMAT_VERSION`, `MODEL_HASH_ALGORITHM`, `SCHEMA_PATH`, `MIGRATIONS`, `MIGRATION_REGISTRY`, `register_migration`, `unregister_migration`, `migrate_model_data`, `canonical_model_dict`, `canonical_model_json`, `canonical_model_hash`, `model_hash` |
| Model DAG representation | `ModelDAG`, `ModelDAGEdge`, `ModelDAGNode`, `build_model_dag`, `diff_model_dags`, `render_model_dag` |
| Reproducibility and replay | `ReplayVerification`, `ReplayMismatchError`, `replay_manifest`, `verify_replay`, `verify_result_against_manifest`, `build_run_manifest`, `write_run_manifest`, `load_run_manifest`, `manifest_json`, `environment_snapshot`, `model_provenance`, `result_checksum`, `result_checksum_details`, `node_checksums`, `sanitize_command`, `sanitize_manifest_data`, `scenario_result_checksum`, `ReproducibilityPackageArtifacts`, `export_reproducibility_package`, `build_reproducibility_package`, `verify_reproducibility_package`, `extract_reproducibility_package`, `REPRODUCIBILITY_PACKAGE_KIND`, `REPRODUCIBILITY_PACKAGE_VERSION`, `REPRODUCIBILITY_PACKAGE_FORMATS`, `MANIFEST_FORMAT_VERSION`, `MANIFEST_KIND`, `SCENARIO_MANIFEST_KIND`, `RESULT_CHECKSUM_FORMAT`, `RESULT_CHECKSUM_ALGORITHM`, `ENVIRONMENT_SNAPSHOT_FORMAT` |
| Scenarios and sweeps | `Scenario`, `ScenarioRun`, `ScenarioComparison`, `ScenarioStudy`, `ScenarioSweepResult`, `run_scenarios`, `compare_scenarios`, `run_scenario_sweep`, `scenario_sweep` |
| Summary and risk analytics | `SummaryResult`, `NodeSummary`, `ConvergenceDiagnostics`, `QuantileUncertainty`, `DEFAULT_PERCENTILES`, `summarize_result`, `RiskMetricsResult`, `NodeRiskMetrics`, `StoplightResult`, `StoplightBand`, `risk_metrics`, `stoplight_table`, `value_at_risk`, `conditional_value_at_risk`, `expected_shortfall`, `probability_of_profit`, `probability_of_target`, `empirical_cdf`, `empirical_percentile`, `exceedance_probability` |
| Sensitivity and global Sobol | `SensitivityResult`, `FactorSensitivity`, `TornadoResult`, `TornadoRow`, `sensitivity_analysis`, `tornado_data`, `SobolResult`, `SobolIndex`, `SobolConvergence`, `sobol_indices`, `sobol_sensitivity`, `global_sensitivity`, `sobol` |
| Calibration and backtesting | `ComparisonResult`, `CalibrationResult`, `BacktestResult`, `compare_simulated_observed`, `compare_simulation_to_observed`, `compare_to_observed`, `compare_samples`, `simulated_vs_observed`, `backtest`, `calibration_table`, `pit_table`, `pit_values`, `probability_integral_transform`, `empirical_crps`, `crps_score` |
| Fitting | `FitResult`, `FitResults`, `fit_distribution`, `fit_distributions` |
| Data import and result export | `LoadedData`, `DataLoadResult`, `load_data`, `load_csv`, `load_excel`, `hash_dataframe`, `hash_data`, `ExportArtifacts`, `export_results`, `export_csv`, `export_parquet`, `export_samples`, `export_summary`, `export_risk_metrics`, `write_samples`, `write_summary`, `write_risk_metrics`, `samples_dataframe`, `summary_dataframe`, `risk_metrics_dataframe`, `metadata_payload` |
| Reports and Quarto | `ReportBundle`, `ReportArtifacts`, `REPORT_BUNDLE_KIND`, `REPORT_BUNDLE_VERSION`, `REPORT_BUNDLE_FILENAME`, `MIN_QUARTO_VERSION`, `SUPPORTED_REPORT_FORMATS`, `REPORT_SECTION_IDS`, `ACADEMIC_REPORT_SECTION_IDS`, `REPORT_AUDIENCE_PRESETS`, `REPORT_TEMPLATE_NAMES`, `build_report_bundle`, `write_report_bundle`, `load_report_bundle`, `render_report`, `render_report_bundle`, `copy_report_template`, `find_quarto`, `quarto_version` | Report bundles include an optional additive `model_dag` descriptor (version 1 remains backward compatible) and section ID `model_dag`; `ReportArtifacts` exposes `model_dag_svg`, `model_dag_png` and `model_dag_assets`. |
| Visualization | `PlotTheme`, `PlotConfig`, `VisualizationConfig`, `DEFAULT_PALETTE`, `DEFAULT_THEME`, `plot_histogram`, `plot_density`, `plot_cdf`, `plot_exceedance`, `plot_ccdf`, `plot_box`, `plot_violin`, `plot_pie`, `plot_bar`, `plot_scatter`, `plot_tornado`, `tornado_chart`, `plot_result`, `build_chart_spec`, `chart_spec`, `render_chart_spec`, `save_figure`, `close_figure` |
| Benchmarks | `benchmark_parallel_execution`, `benchmark_parallel_suite`, `build_benchmark_models`, `estimate_result_memory_bytes` |
| Validation and exceptions | `ValidationIssue`, `ValidationReport`, `SkriskError`, `ModelValidationError`, `CycleError`, `InvalidParameterError`, `UnknownDistributionError`, `UnknownOperationError`, `ExpressionError`, `ExpressionSyntaxError`, `UnsafeExpressionError`, `UnknownVariableError`, `SerializationError`, `ModelSchemaError`, `ReplayMismatchError`, `SimulationCancelled` |
| Legacy compatibility | `RiskProject` (deprecated compatibility shim; see the [migration guide](migrating-from-riskproject.md)) |

The reference documentation also documents the public modules that implement
these exports: `skrisk.model`, `skrisk.results`, `skrisk.schema`,
`skrisk.distributions`, `skrisk.sampling`, `skrisk.rng`, `skrisk.operations`,
`skrisk.expressions`, `skrisk.correlations`, `skrisk.analytics`,
`skrisk.sensitivity`, `skrisk.sobol`, `skrisk.calibration`,
`skrisk.scenarios`, `skrisk.visualization`, `skrisk.validation`,
`skrisk.exceptions`, `skrisk.engine`, `skrisk.reproducibility`,
`skrisk.data`, `skrisk.export`, `skrisk.reporting`, `skrisk.dag`,
`skrisk.benchmarks`,
`skrisk.base`, `skrisk.services` (shared CLI/Python service functions,
including `ApplicationService`, `open_model_file`, `resolve_safe_path` and
`summarize_result`), optional `skrisk.ui` (NiceGUI presentation layer) and
`skrisk.utils`
(legacy helpers). Compatibility modules
`skrisk.risk` (risk metric re-exports) and `skrisk.backtesting` (calibration
re-exports) remain available as stable aliases. CLI usage is available through
`python -m skrisk` / the `skrisk` console script (`ui`, `init`, `validate`, `graph`,
`run`,
`list-distributions`, `sensitivity`, `fit`, `scenarios`, `report`, `export`,
`schema` and `replay` commands); see the [CLI guide](cli.md).

### Convenience helpers

The top-level package re-exports the convenience helpers used by the v2
workflow so common tasks need one import:

- model I/O and validation: `load_model`, `loads_model`, `dump_model`,
  `dumps_model`, `model_to_dict`, `model_from_dict`, `validate_model_file`,
  `validate_model_dict`, `model_schema`, `model_schema_json`;
- identity and provenance: `model_hash`, `canonical_model_hash`,
  `canonical_model_dict`, `canonical_model_json`, `replay_manifest`,
  `write_run_manifest`, `load_run_manifest`, `environment_snapshot`,
  `export_reproducibility_package`, `build_reproducibility_package`,
  `verify_reproducibility_package`, `extract_reproducibility_package`;
- data and exports: `load_data`, `load_csv`, `load_excel`, `hash_dataframe`,
  `export_results`, `export_csv`, `export_parquet`, `samples_dataframe`,
  `summary_dataframe`, `risk_metrics_dataframe`, `metadata_payload`;
- model DAGs: `build_model_dag`, `diff_model_dags`, `render_model_dag` (plus `ModelDAG`, `ModelDAGNode` and `ModelDAGEdge` payload types);
- reports: `build_report_bundle`, `write_report_bundle`, `load_report_bundle`,
  `render_report`, `render_report_bundle`, `copy_report_template`,
  `find_quarto`, `quarto_version`;
- registries: `available_distributions`, `get_distribution`,
  `register_distribution`, `available_operations`, `get_operation`,
  `register_operation`, `operation`;
- analysis shortcuts: `summarize_result`, `risk_metrics`, `stoplight_table`,
  `sensitivity_analysis`, `tornado_data`, `sobol_indices`,
  `compare_simulated_observed`, `fit_distribution`,
  `benchmark_parallel_execution`;
- visualization: `plot_histogram`, `plot_cdf`, `plot_exceedance`,
  `plot_result`, `render_chart_spec`.

The package version is exposed as `skrisk.__version__` (matching installed
package metadata).

## Typing and docstrings

- Public functions, methods and constructors use standard Python annotations
  (PEP 484 with `|` unions) and return annotations; `skrisk/py.typed` is
  included in the wheel for static type checkers.
- Public objects have NumPy-style docstrings with parameters, returns and
  exceptions where relevant. The generated API reference is built from these
  docstrings.
- Public signatures are covered by tests; positional/keyword-only conventions
  and documented aliases are part of the compatibility contract.

## Compatibility, versioning and deprecation

scikit-risk follows [Semantic Versioning 2.0.0](https://semver.org/) and the
rules in [ADR-0004](../adr/0004-api-and-deprecation-policy.md):

- `MAJOR` may break public contracts; `MINOR` adds backward-compatible
  functionality; `PATCH` fixes bugs without breaking contracts.
- Before `1.0.0`, breaking changes may occur in minor releases but are
  documented in the changelog with migration notes and, where feasible, a
  deprecation warning period.
- Public APIs scheduled for removal emit `DeprecationWarning` with a
  `stacklevel` pointing to the caller, name the replacement and removal
  target (no earlier than `v1.0.0`), and are documented in the migration guide.
- Model files (`format_version`), RNG scheme (`rng_scheme_version`), run
  manifests (`manifest_version`) and report bundles (`format_version`) are
  versioned independently of the package version; loaders reject unsupported
  future versions clearly and provide explicit migrations for supported older
  formats.
- Leading-underscore modules/objects, including `skrisk._frames`, and
  implementation-only submodules (`skrisk.callables`, `skrisk.report`) are
  private. The package does not use module- or class-level dynamic
  `__getattr__` exports; result wrappers expose explicit typed DataFrame
  accessors (`loc`, `iloc`, `columns`, `index`, `shape`, `dtypes`, `empty`,
  `head`, `tail`, `describe`) instead.
- Supported Python versions are Python 3.11–3.15 as declared in
  `pyproject.toml` and CI.

See [Migrating from RiskProject](migrating-from-riskproject.md) for the
legacy compatibility shim, removal timeline, behavior differences and a
complete Miller bidding migration walkthrough.
