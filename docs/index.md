# scikit-risk

**scikit-risk** is an open-source Python library for Monte Carlo probabilistic
modeling, simulation and risk analysis, designed for academic research and
consulting workflows.

!!! warning "Pre-alpha"

    scikit-risk is in pre-alpha (`0.1.0`). The public API and model format are
    still evolving. See the [roadmap](https://github.com/qu4nt/scikit-risk/blob/main/.github/plan/README.md)
    and [architecture decisions](adr/README.md) for the planned direction.

## Documentation

- [API Reference](api.md) — Python API rendered from source docstrings.
- [Guides: row-wise operations and ragged values](guides/rowwise-operations.md)
  — when and how to use per-observation callables and deterministic row RNGs.
- [Guides: correlated inputs](guides/correlated-inputs.md) — target Spearman
  correlation matrices, Gaussian copula and Iman-Conover sampling, and
  achieved-correlation diagnostics.
- [Architecture decisions](adr/README.md) — ADRs covering architecture, RNG,
  model format, API policy, documentation/reporting and development tooling.
- [Español](es/index.md) — documentación para usuarios en español.
- [Contributing](https://github.com/qu4nt/scikit-risk/blob/main/CONTRIBUTING.md)
  — development workflow, tests, linting and documentation commands.
- [Roadmap and milestones](https://github.com/qu4nt/scikit-risk/milestones) —
  planned work toward academic and consulting readiness.

## Quickstart

Install with [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer:

```bash
uv add scikit-risk
```

A minimal model with the current legacy API:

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

The v2 `Model` API, distributions, risk analytics, CLI and reporting
workflows are being implemented through the [roadmap](https://github.com/qu4nt/scikit-risk/blob/main/.github/plan/README.md).
