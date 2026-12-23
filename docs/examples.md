# Examples gallery

Runnable reference models live in
[`examples/`](https://github.com/qu4nt/scikit-risk/tree/main/examples) and use
the v2 `Model` API. They run headless by default and write plots only when an
explicit output directory is requested.

| Example | Description | Run |
| --- | --- | --- |
| [Miller bidding](https://github.com/qu4nt/scikit-risk/blob/main/examples/miller_rowwise.py) | Row-wise ragged competitor bids, safe formulas, lower-tail risk metrics, and bid-price scenario sweep. | `uv run python examples/miller_rowwise.py` |
| [Camera warranty](https://github.com/qu4nt/scikit-risk/blob/main/examples/camera_warranty.py) | Gamma lifetime and lognormal replacement-cost distributions with safe formulas and NPV output. | `uv run python examples/camera_warranty.py` |
| [Contract bidding](https://github.com/qu4nt/scikit-risk/blob/main/examples/contract_bidding.py) | Compact Miller contract-bidding compatibility example on the v2 API. | `uv run python examples/contract_bidding.py` |
| [Investing for Retirement](https://github.com/qu4nt/scikit-risk/blob/main/examples/retirement_planning.py) | Textbook §16.6 retirement-savings model with damped historical scenarios, real cash outputs, risk metrics and strategy comparison. See the [guide](guides/retirement-planning.md). | `uv run python examples/retirement_planning.py --compare-strategies` |
| [Selling Condos at Blackstone Development](https://github.com/qu4nt/scikit-risk/blob/main/examples/selling_condos.py) | Textbook §16.9 Poisson monthly sales, all-or-nothing bonuses, NPV and deterministic benchmark. See the [guide](guides/selling-condos.md). | `uv run python examples/selling_condos.py` |
| [March Madness](https://github.com/qu4nt/scikit-risk/blob/main/examples/march_madness.py) | Textbook Example 16.11 / §16.5.2 64-team 2009 NCAA tournament simulation with Normal point spreads and champion, finalist and semifinalist tallies. See the [guide](guides/march-madness.md). | `uv run python examples/march_madness.py` |
| [Model quickstart](https://github.com/qu4nt/scikit-risk/blob/main/examples/model_quickstart.py) | Minimal declarative `Model` example. | `uv run python examples/model_quickstart.py` |

Portable YAML versions of reference models live in
[`examples/models/`](https://github.com/qu4nt/scikit-risk/tree/main/examples/models):

- [Miller bidding model](https://github.com/qu4nt/scikit-risk/blob/main/examples/models/miller.yaml)
- [Correlated demand and cost model](https://github.com/qu4nt/scikit-risk/blob/main/examples/models/correlated_scenarios.yaml)

See the [portable model files guide](guides/model-files.md) for the schema,
validation API, safe loading rules and `uv run skrisk schema` output.

To render all examples into a self-contained HTML validation report with
captured output and embedded plots:

```bash
uv run python scripts/render_examples.py
```
