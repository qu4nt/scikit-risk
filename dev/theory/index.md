# Theory and methods

This section documents the mathematical conventions behind scikit-risk's simulation, sampling, analytics and diagnostics. Each page states the implemented formulas, assumptions, limitations and primary references so that results can be cited and audited in academic work and consulting deliverables.

| Topic | Page | Main implementation |
| --- | --- | --- |
| Monte Carlo estimation | [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) | `Model.run`, simulation engine |
| Deterministic random streams | [Deterministic RNG streams](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>) | `skrisk.rng`, `RNG_SCHEME_VERSION` |
| Correlation and copulas | [Correlations and copulas](<https://qu4nt.github.io/scikit-risk/dev/theory/copulas-correlation.html>) | `Model.set_correlations`, `skrisk.correlations` |
| Tail risk | [VaR and CVaR](<https://qu4nt.github.io/scikit-risk/dev/theory/var-cvar.html>) | `SimulationResult.risk_metrics`, `skrisk.analytics` |
| Variance-based sensitivity | [Global Sobol sensitivity](<https://qu4nt.github.io/scikit-risk/dev/theory/sobol.html>) | `Model.sobol_indices`, `skrisk.sobol` |
| Uncertainty and convergence | [Convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>) | `SimulationResult.summary`, batch means |
| Bibliography | [References](<https://qu4nt.github.io/scikit-risk/dev/theory/references.html>) | All theory and guide citations |

## Conventions

- Simulated samples are stored per node as NumPy arrays with shape `(nsim,)` (or object arrays for ragged row-wise values).
- Empirical quantiles use linear interpolation (`numpy.quantile(..., method="linear")`).
- Upper-tail risk treats large values as adverse (costs/losses); lower-tail risk treats small values as adverse (profits). Values are never sign-flipped.
- Unless stated otherwise, confidence levels may be supplied as fractions in `(0, 1)` or percentages in `(0, 100)`.
- All formulas describe the current implementation; exact numerical results also depend on finite-sample Monte Carlo error and platform floating-point arithmetic.

## Reproducibility guarantee

The deterministic stream layout, model serialization and result checksums are versioned independently:

- `RNG_SCHEME_VERSION = "1"`
- model `format_version = 1`
- run manifest `manifest_version = 1`
- report bundle `format_version = 1`
- reproducibility package `format_version = 1`

See [Run manifests and deterministic replay](<https://qu4nt.github.io/scikit-risk/dev/guides/reproducibility.html>) for the manifest/checksum contract.
