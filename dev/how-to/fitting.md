# Fit distributions

Use distribution fitting to estimate candidate parametric distributions from historical data and rank them by information criteria and goodness-of-fit diagnostics. Fitting is available from Python (`skrisk.fit`) and from the CLI (`skrisk fit`).

## Input data

`skrisk.data` loads CSV/TSV and XLSX files with validation and hashing. XLSX requires the optional `excel` extra:

```
uv sync --locked --extra excel
# or: uv add "scikit-risk[excel]"
```

```
from skrisk import load_data

loaded = load_data(
    "data/demand_history.csv",
    column_mapping={"units_sold": "units"},
    required_columns=["units"],
    dtypes={"units": "float64"},
    missing="drop",
)
samples = loaded.column_values("units")
print(loaded.rows, loaded.data_hash, loaded.column_hash("units"))
```

See [Data import and result export](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>) for column mapping, missing-value policies and CSV/XLSX options.

## Fit and compare candidates

```
from skrisk import fit_distribution, fit_distributions

results = fit_distributions(
    samples,
    candidates=["normal", "lognormal", "gamma", "weibull"],
    method="mle",
    n_mc_samples=199,
    seed=42,
)

print(results.best.distribution)
print(results.warnings)
for fit in results:
    print(
        fit.distribution,
        fit.parameters,
        "AIC =",
        fit.aic,
        "BIC =",
        fit.bic,
        "KS p =",
        fit.ks_pvalue,
        "AD p =",
        fit.anderson_darling_pvalue,
    )
```

`FitResults` is sorted by ascending AIC (lower is better). Each `FitResult` contains:

- `distribution`, fitted `parameters` and approximate `standard_errors`;
- `log_likelihood`, `aic` and `bic`;
- KS, Anderson-Darling and Pearson chi-square statistics/p-values where applicable;
- `method` (`"mle"` or `"moments"`), `n_observations`, `seed` and `warnings`.

Fit a single candidate with `fit_distribution(samples, "normal")`. For count data with a known number of trials, pass `fixed_parameters={"n": 10}` to a `binomial` candidate. Fewer than three valid observations, non-finite values or invalid candidates raise `InvalidParameterError`.

## Use the fitted distribution in a model

```
from skrisk import Model, get_distribution

best = results.best
distribution = get_distribution(best.distribution, best.parameters)

model = Model(seed=42, nsim=5_000)
model.add_distribution("demand", distribution)
model.add_output_formula("revenue", "10.0 * demand")
result = model.run()
```

The distribution table in reports and manifests records the fitted parameters and any fitted-node metadata you add.

## CLI workflow

```
# Fit the default candidate set to a CSV column
uv run skrisk fit data/demand_history.csv --column units \
  --candidates normal,lognormal,gamma,weibull \
  --method mle --seed 42 --output out/fit

# Inspect JSON on stdout
uv run skrisk fit data/demand_history.csv --column units --json
```

`--output DIR` writes `fit.json` and `fit.csv` (plus metadata in the JSON payload). `--csv PATH` writes only the ranked comparison table. Other options include `--no-header`, `--delimiter`, `--fixed-parameters JSON`, `--n-mc-samples` and `--distribution/--candidates`.

## Interpreting diagnostics

- **AIC/BIC** compare candidates while penalizing parameters; use them to rank models fitted to the same observations.
- **KS** and **Anderson-Darling** p-values are Monte Carlo diagnostics with deterministic seeds; small p-values suggest lack of fit.
- **Chi-square** is computed for discrete counts and binned continuous data when enough observations exist.
- Fitting results are estimates from a finite sample; combine them with domain knowledge and check tail behaviour before using them in risk metrics.

## Related reference

- [Theory: Monte Carlo](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>)
- [Data import and result export](<https://qu4nt.github.io/scikit-risk/dev/guides/data-import-export.html>)
- [API Reference](<https://qu4nt.github.io/scikit-risk/dev/api.html>): `skrisk.fit`, `skrisk.distributions`
