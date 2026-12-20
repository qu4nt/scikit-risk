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
uv add "scikit-risk[report]"    # Markdown reports with SnakeMD
uv add "scikit-risk[jupyter]"   # JupyterLab
```

You can also install a local checkout in editable mode. From the repository root:

```bash
uv sync --locked

# Include all optional feature sets:
uv sync --locked --all-extras
```

## Quickstart

```python
from skrisk import RiskProject


class BidModel(RiskProject):
    def profit(self, bid, cost):
        return bid - cost


model = BidModel(seed=42, nsim=10_000)
model.add_input("bid", 10_500)
model.add_random(
    "cost",
    "triangular",
    {"left": 9_000, "mode": 10_000, "right": 15_000},
)
model.add_goal("profit", "profit", ("bid", "cost"))

profit = model.eval("profit")
print(f"Expected profit: {profit.mean():,.2f}")
print(f"Probability of profit: {(profit > 0).mean():.1%}")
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

   For examples that use optional features:

   ```bash
   uv sync --locked --all-extras
   uv run python examples/contract_bidding.py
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
