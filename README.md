![image](https://user-images.githubusercontent.com/221018/189548519-f30dff6c-74f4-4b50-943d-c411084b3a4e.png)

# Scikit Risk

A Python library to perform Monte Carlo probabilistic modeling and risk analysis.

[Documentation](https://qu4nt.github.io/scikit-risk/) ·
[Roadmap](.github/plan/README.md) ·
[Contributing](CONTRIBUTING.md) ·
[Code of Conduct](CODE_OF_CONDUCT.md) ·
[Security](SECURITY.md) ·
[Changelog](CHANGELOG.md) ·
[License](LICENSE)

## Project status

scikit-risk is in **pre-alpha** (`0.1.0`). It is an open-source effort to build
a modeling, simulation and reporting tool suitable for academic research and
consulting, as an alternative to proprietary Monte Carlo add-ins such as
@RISK. The public API is still evolving; the roadmap, milestones and prioritized
work are tracked in the [roadmap guide](.github/plan/README.md) and on the
[GitHub milestones page](https://github.com/qu4nt/scikit-risk/milestones).

## Installation

scikit-risk requires Python 3.11 or newer (development is pinned to Python 3.15).
A virtual environment is recommended. Using [uv](https://docs.astral.sh/uv/):

```bash
uv add scikit-risk

# Optional feature sets:
uv add "scikit-risk[plot]"      # plotting with seaborn
uv add "scikit-risk[report]"    # legacy SnakeMD reporter (deprecated)
uv add "scikit-risk[excel]"     # XLSX reading with openpyxl
uv add "scikit-risk[parquet]"   # Parquet result export with pyarrow
uv add "scikit-risk[jupyter]"   # JupyterLab
uv add "scikit-risk[mcp]"       # MCP server for AI clients (skrisk mcp)
# Quarto reports use the external Quarto CLI (>=1.6, https://quarto.org/docs/get-started/);
# PDF default Typst engine also needs https://github.com/typst/typst/releases.
# Neither Quarto nor Typst is a uv-managed Python package.
```

You can also install a local checkout in editable mode. From the repository root:

```bash
uv sync --locked

# Include all optional feature sets:
uv sync --locked --all-extras
```

## Quickstart

```python
from skrisk import Model

model = Model(seed=42, nsim=10_000)
model.add_input("bid", 10_500)
model.add_distribution(
    "cost",
    "triangular",
    {"left": 9_000, "mode": 10_000, "right": 15_000},
    description="Project cost",
)
model.add_output_formula("profit", "bid - cost")

result = model.run()
profit = result["profit"]
print(f"Expected profit: {profit.mean():,.2f}")
print(f"Probability of profit: {(profit > 0).mean():.1%}")
```

The legacy `RiskProject` graph API remains available during the pre-alpha
series as a deprecated compatibility shim (removal no earlier than `v1.0.0`)
and emits a `DeprecationWarning` with migration guidance. New models and all
current examples use the declarative v2 `Model` API. See the
[public API and versioning guide](https://qu4nt.github.io/scikit-risk/latest/guides/public-api.html)
and the
[RiskProject migration guide](https://qu4nt.github.io/scikit-risk/latest/guides/migrating-from-riskproject.html).

See runnable reference examples in [`examples/`](examples/):

- [`examples/miller_rowwise.py`](examples/miller_rowwise.py) — Miller bidding
  model with row-wise ragged competitor bids and safe formulas.
- [`examples/camera_warranty.py`](examples/camera_warranty.py) — camera
  warranty cost model with gamma/lognormal distributions and formulas.
- [`examples/retirement_planning.py`](examples/retirement_planning.py) —
  Investing for Retirement textbook example (Albright, Winston & Zappe, 4th
  ed., §16.6) with damped historical scenarios, real final cash, risk metrics,
  strategy comparison and an optional histogram.
- [`examples/selling_condos.py`](examples/selling_condos.py) — Selling Condos
  at Blackstone Development textbook example (4th ed., §16.9) with Poisson
  monthly demand, all-or-nothing bonuses, NPV/deterministic comparison, risk
  metrics and an optional summary plot.
- [`examples/march_madness.py`](examples/march_madness.py) — March Madness
  textbook example (4th ed., Example 16.11 / §16.5.2) with the 64-team 2009
  NCAA bracket, Normal game point spreads, deterministic seeds, and champion,
  finalist and semifinalist tallies plus an optional summary plot.
- [`examples/model_quickstart.py`](examples/model_quickstart.py) — minimal
  model quickstart.

See the [examples gallery](https://qu4nt.github.io/scikit-risk/latest/examples.html),
the [Investing for Retirement guide](https://qu4nt.github.io/scikit-risk/latest/guides/retirement-planning.html),
the [Selling Condos guide](https://qu4nt.github.io/scikit-risk/latest/guides/selling-condos.html),
the [March Madness guide](https://qu4nt.github.io/scikit-risk/latest/guides/march-madness.html)
and the [portable model files guide](https://qu4nt.github.io/scikit-risk/latest/guides/model-files.html)
for model assumptions, formulas, citations, YAML schema and expected results.

Portable YAML reference models are available in [`examples/models/`](examples/models/):

- [`examples/models/miller.yaml`](examples/models/miller.yaml) — Miller
  contract-bidding model with row-wise bids and declared scenarios.
- [`examples/models/correlated_scenarios.yaml`](examples/models/correlated_scenarios.yaml)
  — truncated distributions, correlation matrix, scenarios and report settings.
- [`examples/models/riverbend_coffee.yaml`](examples/models/riverbend_coffee.yaml)
  — consolidated Riverbend Coffee flagship tutorial model with fitted demand,
  correlations, declared scenarios, citations and branded report settings.

A complete generated consulting-style report for the Miller reference model
(logo/branding, executive summary, methodology, assumptions, provenance,
convergence, summary, risk metrics/stoplight, sensitivity/tornado, scenarios,
figures, appendices and references) is available at
[`examples/reports/miller/report.html`](examples/reports/miller/report.html),
with its versioned bundle in `report.json` and editable Quarto source in
`quarto-source/`.

Models carry validated provenance metadata and expose a deterministic canonical
hash (`model.model_hash`, `model.canonical_hash()`, or the
`canonical_model_hash`/`model_hash` helpers) that is stable across YAML key and
formatting order changes. Every run can emit a versioned JSON manifest with
model/input/environment provenance and result checksums
(`result.write_manifest("run.json")`), and deterministic replay verification is
available through `replay_manifest()` / `model.replay()` and
`uv run skrisk replay run.json`. See the
[portable model files guide](https://qu4nt.github.io/scikit-risk/latest/guides/model-files.html)
and [run manifests and deterministic replay guide](https://qu4nt.github.io/scikit-risk/latest/guides/reproducibility.html)
for details.

Use the CLI for scaffolding, validation, DAG rendering/diffing, simulation,
schema output and replay verification:

```bash
uv run skrisk --help
uv run skrisk init model.yaml
uv run skrisk validate model.yaml
uv run skrisk graph model.yaml --format svg --output out/graph.svg
uv run skrisk graph model.yaml --diff-from previous.yaml --compact
uv run skrisk run model.yaml --output out/model --seed 42 --nsim 2000
uv run skrisk list-distributions --json
uv run skrisk sensitivity model.yaml --method sobol --nsim 256 --output out/sobol
uv run skrisk fit historical.csv --column value --output out/fit
uv run skrisk scenarios model.yaml --output out/scenarios
uv run skrisk export examples/models/miller.yaml --output dist/miller-reproducibility.zip
uv run skrisk schema --output build/model-v1.schema.json
uv run skrisk replay out/model/manifest.json
```

See the [CLI guide](https://qu4nt.github.io/scikit-risk/latest/guides/cli.html) for
commands, exit codes, Rich progress and JSON automation output. For loading
validated CSV/XLSX inputs with manifest-compatible hashes and exporting tidy
CSV/Parquet results, see the
[data import and result export guide](https://qu4nt.github.io/scikit-risk/latest/guides/data-import-export.html).
For versioned report data bundles, consulting-grade sections/branding and
headless Quarto rendering to HTML, PDF (Typst by default, LaTeX optional) and
DOCX (including a shared Model structure DAG section and `model_dag.svg`/`.png`
assets), see the [reporting guide](https://qu4nt.github.io/scikit-risk/latest/guides/reporting.html).
The documentation site includes [tutorials](https://qu4nt.github.io/scikit-risk/latest/tutorials/index.html),
[theory and methods](https://qu4nt.github.io/scikit-risk/latest/theory/index.html), an
[API reference](https://qu4nt.github.io/scikit-risk/latest/api.html) and an
[examples gallery](https://qu4nt.github.io/scikit-risk/latest/examples.html) with
downloadable rendered Miller, camera warranty and textbook reference reports,
plus an academic manuscript example with cross-referenced tables/figures,
citations/CSL and opt-in executable Jupyter-kernel mode.
For an optional local-first graphical workbench, install the `ui` extra with
`uv sync --extra ui` and launch `uv run skrisk ui`; the NiceGUI shell binds to
`127.0.0.1` by default and uses the same shared service layer as the CLI (see
[ADR 0007](https://qu4nt.github.io/scikit-risk/latest/adr/0007-ui-architecture.html)).

For deterministic manifests, replay verification and one-command academic
reproducibility packages (`skrisk export`), see the
[reproducibility guide](https://qu4nt.github.io/scikit-risk/latest/guides/reproducibility.html).

Render all examples into a self-contained HTML validation report (with stdout,
status and embedded plots) using:

```bash
uv run python scripts/render_examples.py
# opens build/examples-html/index.html
```

## Documentation and roadmap

- **Documentation site (Zensical):** https://qu4nt.github.io/scikit-risk/
- **Roadmap and planning kit:** [.github/plan/README.md](.github/plan/README.md)
- **Milestones:** https://github.com/qu4nt/scikit-risk/milestones
- **Spanish documentation:** [`docs/es/`](docs/es/index.md)

## Setup a development environment

1. [GitHub flow](https://docs.github.com/es/get-started/quickstart/github-flow) is used as the working method.

   Create a fork of https://github.com/qu4nt/scikit-risk, create a branch for your change, and open a Pull Request from that branch.

2. Install [uv](https://docs.astral.sh/uv/) and clone the repository, then run from the repository root:

   ```bash
   uv sync --locked
   uv run python -c "import skrisk"
   ```

   Examples run headless from a clean install; plots are only written when an
   explicit `--output-dir` is provided:

   ```bash
   uv run python examples/miller_rowwise.py
   uv run python examples/camera_warranty.py
   uv run python examples/retirement_planning.py
   uv run python examples/selling_condos.py
   uv run python examples/march_madness.py
   ```

   For examples that use optional plotting/reporting features:

   ```bash
   uv sync --locked --all-extras
   uv run python examples/miller_rowwise.py --output-dir out/miller
   uv run python examples/camera_warranty.py --output-dir out/camera
   uv run python examples/retirement_planning.py --output-dir out/retirement
   uv run python examples/selling_condos.py --output-dir out/condos
   uv run python examples/march_madness.py --output-dir out/march-madness
   ```

   Standard workflow commands:

   ```bash
   uv add <package>                 # add a dependency
   uv run python -c "import skrisk"
   uv build                         # build sdist and wheel in dist/
   ```

   `uv sync` creates the project virtual environment from `.python-version`
   and the committed `uv.lock`, so environments are reproducible.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the contribution workflow and
[REVIEWING.md](REVIEWING.md) for the review checklist.

## License

scikit-risk is distributed under the [BSD 3-Clause License](LICENSE).

## Authors

Team qu4nt

* Francisco Palm, fpalm@qu4nt.com
* Rainer Palm, rpalm@qu4nt.com
* Lino Urdaneta, lurdaneta@qu4nt.com
* Mariangela Petrizzo, mpetrizzo@qu4nt.com
* Adriana Tiso, atiso@qu4nt.com

You?
