# Examples gallery

Reference models demonstrate the v2 `Model` API end to end. They run headless by default, write files only to explicit output directories, and are exercised by the test suite. The reference reports below are committed rendered Quarto artifacts; **the Zensical documentation build never executes Quarto**. Sources, report data contracts, manifests and downloadable PDF/HTML files are included for every report. All entries are indexed in the [reference report catalog](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/index.json>).

## Published reference reports

### Miller Contract Bidding Model

[![Miller reference report cover preview](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/miller-report-preview.png>)](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/miller-report.html>)

A complete consulting-style report for the row-wise Miller contract-bidding model: ragged competing bids, win/loss probability, profit summary statistics, tail-risk metrics, stoplight bands, local sensitivity and tornado chart, declared scenarios, figures, provenance and textbook citation.

- **Download:** [HTML report](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/miller-report.html>) · [PDF report](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/miller-report.pdf>)
- **Source bundle:** [model YAML](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/miller/source/model.yaml>) · [Quarto source](<https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/miller/quarto-source>)
- **Data/provenance:** [report.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/miller/report.json>) · [manifest.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/miller/manifest.json>) · [reference-metadata.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/miller/reference-metadata.json>)
- **Reference configuration:** seed `42`, `nsim=2000`, Monte Carlo sampling, scenarios at `nsim=1000`, stoplight thresholds `(-500, 1000)`; result checksum `50d1825f9c40c5afdaca9be652d7df9c19ad68f9b88b585a5f60a1a484465a77`.

**Interpretation.** At the fixed bid of 10,500, simulated profit is negative on average (mean approximately -1,152, median -814) with a wide range from roughly -3,639 (5th percentile) to +526 (95th percentile). The report makes the downside and the scenario trade-off explicit: the aggressive bid can improve profit when it wins, while costlier projects widen the loss tail. Compare the three declared scenarios (`base`, `high_bid`, `costlier_project`) before choosing a bid.

**Citation and license.** Example code and generated report assets are BSD-3-Clause. Model source: Albright, Winston & Zappe (2010), *Data Analysis and Decision Making with Microsoft Excel*, 4th ed., Miller bidding example.

### Camera Warranty Cost Model

[![Camera warranty reference report cover preview](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/camera-warranty-report-preview.png>)](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/camera-warranty-report.pdf>)

A consulting warranty-claims report with Gamma camera lifetime, lognormal replacement cost, failure within the warranty period and discounted company profit.

- **Download:** [PDF report](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/camera-warranty-report.pdf>)
- **Source bundle:** [Python model](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/camera-warranty/source/camera_warranty.py>) · [Quarto source](<https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/camera-warranty/quarto-source>)
- **Data/provenance:** [report.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/camera-warranty/report.json>) · [reference-metadata.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/camera-warranty/reference-metadata.json>)
- **Reference configuration:** seed `42`, `nsim=5000`, analytical output `npv_of_profit`; result checksum `35829371ae7ec84da161c77a4909498a44f2d5f891a85eb39b4fbbdbe7ab294d`.

**Interpretation.** The Gamma lifetime has mean 6 years, so a substantial fraction of cameras fail inside the 3-year warranty. Expected NPV is about 369 per warranty (median 399); the lower tail is capped by the company’s replacement cost, with 5th percentile around 219 and 95% lower-tail CVaR around 190. Use the report to compare warranty price, coverage period and discount-rate assumptions.

**Citation and license.** Model and report are scikit-risk example assets under BSD-3-Clause; cite scikit-risk maintainers (2026), *Camera warranty cost model example*.

### Investing for Retirement (Textbook §16.6)

[![Investing for Retirement report cover preview](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/retirement-planning-report-preview.png>)](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/retirement-planning-report.pdf>)

A report for the textbook retirement-savings model using damped historical scenario years (1946–2007), real final cash and lower-tail risk metrics.

- **Download:** [PDF report](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/retirement-planning-report.pdf>)
- **Source bundle:** [Python model](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/retirement-planning/source/retirement_planning.py>) · [Quarto source](<https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/retirement-planning/quarto-source>)
- **Data/provenance:** [report.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/retirement-planning/report.json>) · [reference-metadata.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/retirement-planning/reference-metadata.json>)
- **Reference configuration:** seed `42`, `nsim=5000`, lower-tail risk metrics; result checksum `bfeda2a4299dc65faac9ee80c6349aad0bb160fc4ea5388c813170c19d4427ff`.

**Interpretation.** The stock-heavy portfolio produces high expected real wealth (mean approximately 157,336 and median 122,470 in today’s dollars), but downside outcomes remain material: the 5th percentile is approximately 40,012 and the 95% lower-tail CVaR is around 30,849. The textbook comparison and discussion in [Investing for Retirement](<https://qu4nt.github.io/scikit-risk/dev/guides/retirement-planning.html>) explain the risk–return trade-off and strategy weights.

**Citation and license.** Source exercise and data: Albright, S. C., Winston, W. L., & Zappe, C. J. (2010), *Data Analysis and Decision Making with Microsoft Excel* (4th ed.), Example 16.6, §16.3.3, p. 1014. Implementation and generated assets are BSD-3-Clause.

### Selling Condos at Blackstone Development (Textbook §16.9)

[![Selling Condos report cover preview](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/selling-condos-report-preview.png>)](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/selling-condos-report.pdf>)

A report for the textbook condo-sales model with independent Poisson monthly demand, sell-out time, commission/bonus cash flows and discounted NPV.

- **Download:** [PDF report](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/selling-condos-report.pdf>)
- **Source bundle:** [Python model](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/selling-condos/source/selling_condos.py>) · [Quarto source](<https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/selling-condos/quarto-source>)
- **Data/provenance:** [report.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/selling-condos/report.json>) · [reference-metadata.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/selling-condos/reference-metadata.json>)
- **Reference configuration:** seed `42`, `nsim=5000`; result checksum `8cae21c0bcf56b7e8310a3c767547d5b5552c609104d32253225d0d63c7457d9`.

**Interpretation.** With mean monthly demand of 5 condos, the expected sell-out time is about 24.5 months (median 24) and expected NPV is about 2.40 million (median 2.44 million). The 5th percentile NPV is approximately 1.98 million; the report also summarizes the all-or-nothing year-1 and year-2 bonus totals. See [Selling Condos](<https://qu4nt.github.io/scikit-risk/dev/guides/selling-condos.html>) for the deterministic benchmark and discussion.

**Citation and license.** Source exercise: Albright, S. C., Winston, W. L., & Zappe, C. J. (2010), *Data Analysis and Decision Making with Microsoft Excel* (4th ed.), Example 16.9, §16.4.2, p. 1030. Implementation and generated assets are BSD-3-Clause.

### March Madness (Textbook §16.11)

[![March Madness report cover preview](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/march-madness-report-preview.png>)](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/march-madness-report.pdf>)

A report for the textbook 64-team 2009 NCAA tournament model with Normal point spreads, champion/finalist/semifinalist tallies and champion rating advantage.

- **Download:** [PDF report](<https://qu4nt.github.io/scikit-risk/dev/assets/reports/march-madness-report.pdf>)
- **Source bundle:** [Python model](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/march-madness/source/march_madness.py>) · [Quarto source](<https://github.com/qu4nt/scikit-risk/tree/main/examples/reports/march-madness/quarto-source>)
- **Data/provenance:** [report.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/march-madness/report.json>) · [reference-metadata.json](<https://github.com/qu4nt/scikit-risk/blob/main/examples/reports/march-madness/reference-metadata.json>)
- **Reference configuration:** seed `42`, `nsim=5000`; result checksum `b2b9a8687c2a3a401f55b5b0a5f04c2b2ddee87eca594017ced5d130a27b45ed`.

**Interpretation.** The model simulates 63 single-elimination games per tournament from fixed pre-tournament ratings. The example script converts champion/finalist/semifinalist indices into team-level probabilities; the committed report records the full result summary, risk/provenance sections and source bundle. See [March Madness](<https://qu4nt.github.io/scikit-risk/dev/guides/march-madness.html>) for the textbook benchmark counts and the documented rating reconstruction note.

**Citation and license.** Source exercise: Albright, S. C., Winston, W. L., & Zappe, C. J. (2010), *Data Analysis and Decision Making with Microsoft Excel* (4th ed.), Example 16.11, §16.5.2, p. 1039. Implementation and generated assets are BSD-3-Clause.

## Academic manuscript example

[![Miller academic manuscript cover preview](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript-preview.png>)](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript.html>)

A citable scholarly manuscript generated from the Miller reference model with the packaged academic Quarto template. It demonstrates a title/abstract block, Introduction, Methods with model provenance, Results with numbered cross-references to tables and figures, Discussion, Conclusions, Appendix A–D provenance/environment/model inventory/reproduction notes, and a citeproc-rendered bibliography with structured `.bib` entries and citation keys.

- **Downloads:** [HTML manuscript](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript.html>) · [PDF manuscript](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript.pdf>) · [DOCX manuscript](<https://qu4nt.github.io/scikit-risk/dev/assets/manuscripts/miller-manuscript.docx>)
- **Source:** [sample generator](<https://github.com/qu4nt/scikit-risk/blob/main/examples/manuscripts/generate_miller_manuscript.py>) · [committed manuscript bundle](<https://github.com/qu4nt/scikit-risk/tree/main/examples/manuscripts/miller>) · [Quarto source](<https://github.com/qu4nt/scikit-risk/tree/main/examples/manuscripts/miller/quarto-source>)
- **Metadata:** `manuscript-metadata.json` records seed `42`, `nsim=2000`, model hash `39007e8e776a1f65b26082cd071a041e4dc492c9f5a8a6ae7da127717206eea3` and result checksum `50d1825f9c40c5afdaca9be652d7df9c19ad68f9b88b585a5f60a1a484465a77`.

The sample renders in default precomputed mode (no model code executes during Quarto rendering). For opt-in executable mode with a Jupyter kernel in the project uv environment:

```
uv sync --extra execute
uv run python examples/manuscripts/generate_miller_manuscript.py \
  --output-dir out/miller-manuscript-executable \
  --executable --format html
```

See the [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html#academic-manuscripts>) for the academic template variables, CSL support, executable mode freeze/caching guidance and PDF engine limitations.

## Licensing and source material

- scikit-risk example code and generated report assets are released under the project’s BSD-3-Clause license.
- The Miller, Investing for Retirement, Selling Condos and March Madness examples are educational reproductions inspired by Albright, Winston & Zappe (2010), *Data Analysis and Decision Making with Microsoft Excel* (4th ed.). Each report includes the full source citation; textbook prose, figures and original workbooks are not redistributed. Problem parameters and derived simulation outputs are included for reproducibility.
- Camera warranty is an original scikit-risk example model.
- Every report bundle embeds its citation metadata, model hash, seed, `nsim`, result checksum, manifest and full Quarto source so readers can audit and regenerate results.

## Regenerating reference reports

The committed artifacts are regenerated deterministically by:

```
# Regenerate every report, docs download and preview
uv run python scripts/generate_reference_reports.py --write

# Regenerate selected reports only
uv run python scripts/generate_reference_reports.py --write --only miller,camera-warranty

# CI drift check (no repository writes)
uv run python scripts/generate_reference_reports.py --check

# List registered reports
uv run python scripts/generate_reference_reports.py --list
```

The script fixes reference timestamps (`2026-12-23T00:00:00Z`), seed and simulation sizes, writes `report.json`, manifests, Quarto source bundles, `reference-metadata.json` checksums, `examples/reports/index.json`, documentation downloads and preview images, and fails with detailed drift locations if report metadata, tables or generated Quarto source sections differ from current reference results (environment-specific platform/package fields and platform-sensitive result checksum hashes are normalized for portability while preserving checksum structure and numeric-table tolerances). PDF rendering requires Quarto ≥ 1.6 and Typst; preview refresh uses `pdftoppm` (Poppler) when available. The CI report job runs `--check`.

See [Contributing to the documentation](<https://qu4nt.github.io/scikit-risk/dev/contributing.html>) for the local docs workflow. The pre-generated artifacts mean `uv run zensical build --strict` remains fast and never invokes Quarto.

## Runnable Python examples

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
- [Riverbend Coffee flagship model](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/riverbend_coffee.yaml>) — consolidated 31-node tutorial model with fitted demand, correlations, scenarios, citations and branded report settings. See the [Riverbend Coffee tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>), committed [consulting report](<https://github.com/qu4nt/scikit-risk/tree/main/examples/tutorials/coffee_cart/reports>) and [reproducibility package](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reproducibility/riverbend-coffee-reproducibility.zip>).

```
uv run skrisk validate examples/models/miller.yaml
uv run skrisk run examples/models/miller.yaml \
  --output out/miller-run --seed 42 --nsim 2000
uv run skrisk export examples/models/miller.yaml \
  --output out/miller-reproducibility.zip --seed 42 --nsim 2000
```

## Reproducibility packages and validation output

The [reproducibility how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reproducibility.html>) shows how `skrisk export` creates a self-contained archive with the model, manifest, environment requirements/lockfile, input hashes, result tables, report source and rendered report, citation metadata and a checksummed package manifest.

`scripts/render_examples.py` runs the Python examples headlessly and writes a self-contained HTML validation report with captured output and embedded plots:

```
uv run python scripts/render_examples.py
# opens build/examples-html/index.html
```

`scripts/render_examples.py` is a local/CI validation tool; the downloadable Quarto reports above are maintained by `scripts/generate_reference_reports.py`, and the sample academic manuscript is generated by `examples/manuscripts/generate_miller_manuscript.py`.
