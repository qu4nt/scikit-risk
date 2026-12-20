![image](https://user-images.githubusercontent.com/221018/189548519-f30dff6c-74f4-4b50-943d-c411084b3a4e.png)

# Scikit Risk

A Python library to perform Monte Carlo probabilistic modeling and risk analysis.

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

## Setup a development environment

1. [Github flow](https://docs.github.com/es/get-started/quickstart/github-flow) is used as the working method.

   Create a fork of https://github.com/qu4nt/scikit-risk, create a branch for your change, and open a Pull Request from that branch.

2. Install [uv](https://docs.astral.sh/uv/) and clone the repository, then run from the repository root:

   ```bash
   uv sync --locked
   uv run python -c "import skrisk"
   ```

   Standard workflow commands:

   ```bash
   uv add <package>                 # add a dependency
   uv run python examples/contract_bidding.py
   uv build                         # build sdist and wheel in dist/
   ```

   `uv sync` creates the project virtual environment from `.python-version`
   and the committed `uv.lock`, so environments are reproducible.

## Authors

Team qu4nt

* Francisco Palm, fpalm@qu4nt.com
* Rainer Palm, rpalm@qu4nt.com
* Lino Urdaneta, lurdaneta@qu4nt.com
* Mariangela Petrizzo, mpetrizzo@qu4nt.com
* Adriana Tiso, atiso@qu4nt.com

You?
