# Examples gallery

Reference models demonstrate the v2 `Model` API end to end. They run headless by default, write files only to explicit output directories, and are exercised by the test suite. The rendered reference report below is committed as a finished artifact; **the Zensical documentation build never executes Quarto**.

## Download the reference report

A complete consulting-style report generated from the Miller contract-bidding model is available as a rendered HTML artifact:

- **[Download the Miller reference report (HTML)](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/miller-report.html>)** — self-contained HTML with embedded branding, figures, tables and bibliography.
- [Report data contract (JSON)](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/miller/report.json>)
- [Run manifest](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/miller/manifest.json>)
- [Quarto source and bundled figures](<https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/miller/quarto-source>)
- [Portable Miller model YAML](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/miller.yaml>)

Regenerate the report yourself with:

```
uv run skrisk report examples/models/miller.yaml \
  --output out/miller-report --format html,pdf \
  --seed 42 --nsim 2000 --audience consulting
```

See [Render reports](<https://qu4nt.github.io/scikit-risk/dev/how-to/reports.html>) for Quarto/Typst installation and branding options. The rendered artifact is pre-generated because Quarto is an external binary; see the [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>) for details.

## Python examples

| Example | What it demonstrates | Run |
| --- | --- | --- |
| [Model quickstart](<https://github.com/qu4nt/scikit-risk/blob/main/examples/model_quickstart.py>) | Minimal declarative `Model`, one input, one distribution, one output formula. | `uv run python examples/model_quickstart.py` |
| [Miller bidding](<https://github.com/qu4nt/scikit-risk/blob/main/examples/miller_rowwise.py>) | Ragged row-wise competing bids, safe formulas, lower-tail risk metrics and bid-price scenario sweep. | `uv run python examples/miller_rowwise.py` |
| [Contract bidding](<https://github.com/qu4nt/scikit-risk/blob/main/examples/contract_bidding.py>) | Compact Miller contract-bidding compatibility example on the v2 API. | `uv run python examples/contract_bidding.py` |
| [Camera warranty](<https://github.com/qu4nt/scikit-risk/blob/main/examples/camera_warranty.py>) | Gamma lifetime and lognormal replacement-cost distributions with safe formulas and NPV output. | `uv run python examples/camera_warranty.py` |
| [Investing for Retirement](<https://github.com/qu4nt/scikit-risk/blob/main/examples/retirement_planning.py>) | Textbook §16.6 retirement-savings model with damped historical scenarios, real cash outputs, risk metrics and strategy comparison. [Guide](<https://qu4nt.github.io/scikit-risk/dev/guides/retirement-planning.html>). | `uv run python examples/retirement_planning.py --compare-strategies` |
| [Selling Condos at Blackstone Development](<https://github.com/qu4nt/scikit-risk/blob/main/examples/selling_condos.py>) | Textbook §16.9 Poisson monthly sales, all-or-nothing bonuses, NPV and deterministic benchmark. [Guide](<https://qu4nt.github.io/scikit-risk/dev/guides/selling-condos.html>). | `uv run python examples/selling_condos.py` |
| [March Madness](<https://github.com/qu4nt/scikit-risk/blob/main/examples/march_madness.py>) | Textbook Example 16.11 / §16.5.2 64-team 2009 NCAA tournament simulation with Normal point spreads and champion/finalist/semifinalist tallies. [Guide](<https://qu4nt.github.io/scikit-risk/dev/guides/march-madness.html>). | `uv run python examples/march_madness.py` |

## Portable YAML models

Portable models are versioned YAML files described by `skrisk/schemas/model-v1.schema.json`; see the [portable model files guide](<https://qu4nt.github.io/scikit-risk/dev/guides/model-files.html>).

- [Miller bidding model](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/miller.yaml>) — row-wise bids, declared scenarios and report settings.
- [Correlated demand and cost model](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/correlated_scenarios.yaml>) — truncated distributions, correlation matrix, scenarios and report settings.

```
uv run skrisk validate examples/models/miller.yaml
uv run skrisk run examples/models/miller.yaml \
  --output out/miller-run --seed 42 --nsim 2000
uv run skrisk export examples/models/miller.yaml \
  --output out/miller-reproducibility.zip --seed 42 --nsim 2000
```

## Reproducibility package example

The [reproducibility how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reproducibility.html>) shows how `skrisk export` creates a self-contained archive with the model, manifest, environment requirements/lockfile, input hashes, result tables, report source and rendered report, citation metadata and a checksummed package manifest.

## Regenerating all example validation output

`scripts/render_examples.py` runs the runnable examples headlessly and writes a self-contained HTML validation report with captured output and embedded plots:

```
uv run python scripts/render_examples.py
# opens build/examples-html/index.html
```

This script is a local/CI validation tool, not part of the Zensical docs build. For the gallery's downloadable Quarto report, keep the committed artifact under `examples/reports/miller/` and copy it to `docs/assets/reports/miller-report.html` when refreshing the report.
