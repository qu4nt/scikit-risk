# Appendices and labs

The [Riverbend Coffee flagship tutorial](../coffee-cart/index.md) follows one
decision from problem statement to reproducibility. These appendices are
focused, standalone labs that complete the capability coverage without
stretching the flagship story: every built-in distribution, every safe
expression and registered operation, custom Python extensions, the full CLI
cookbook and the deprecated `RiskProject` migration path.

You can work through them in any order, or use them as reference labs after a
chapter. Each lab states its own prerequisites, includes runnable Python
examples and links a deterministic checkpoint under
[`examples/tutorials/appendices/checkpoints/`](https://github.com/qu4nt/scikit-risk/tree/main/examples/tutorials/appendices/checkpoints).

| Lab | What you will practice | Checkpoint | Estimated time |
| --- | --- | --- | ---: |
| [A. Distribution zoo](distribution-lab.md) | All 17 built-in distributions: parameters, moments, truncation, plots, serialization and suitable use cases. | [`lab-01-distribution-zoo.py`](https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py) | 25 min |
| [B. Expressions and operations](expressions-operations-lab.md) | All 25 registered operations, every safe operator/function, mapped inputs, row-wise formulas/operations and common errors. | [`lab-02-expressions-operations.py`](https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-02-expressions-operations.py) | 30 min |
| [C. Extensions](extensions-lab.md) | `register_distribution`, `register_operation`/`OperationSpec`, custom row-wise callables with deterministic `rng`, YAML registration caveats and pre-1.0 limits. | [`lab-03-extensions.py`](https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-03-extensions.py) | 30 min |
| [D. CLI cookbook](cli-cookbook.md) | Every `skrisk` command, JSON automation, exit codes, explicit artifacts, replay and bounded report/export workflows. | [`lab-04-cli-cookbook.py`](https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-04-cli-cookbook.py) | 25 min |
| [E. RiskProject migration](riskproject-migration-lab.md) | Deprecation warnings, behavior differences, `to_model()`, before/after bidding exercise and unsupported conversions. | [`lab-05-riskproject-migration.py`](https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/appendices/checkpoints/lab-05-riskproject-migration.py) | 20 min |

## Coverage map

| Capability | Where it is covered in the appendices |
| --- | --- |
| 17 built-in distributions and registry metadata | [Distribution zoo](distribution-lab.md), `skrisk list-distributions --json` |
| Continuous truncation, moments, PDF/PMF, CDF, PPF and plots | [Distribution zoo](distribution-lab.md) and [distributions tutorial](../distributions.md) |
| 25 built-in operations | [Expressions and operations](expressions-operations-lab.md) and [operations reference](../../api.md) |
| Safe expression operators, constants, functions and errors | [Expressions and operations](expressions-operations-lab.md) |
| Mapped inputs and vectorized vs `rowwise=True` semantics | [Expressions and operations](expressions-operations-lab.md) and [row-wise guide](../../guides/rowwise-operations.md) |
| Custom distributions, operations and injected `rng` | [Extensions](extensions-lab.md) |
| Portable YAML custom-name registration caveats | [Extensions](extensions-lab.md) and [portable model files](../../guides/model-files.md) |
| All CLI commands, options, JSON behavior and artifacts | [CLI cookbook](cli-cookbook.md) and [CLI guide](../../guides/cli.md) |
| Legacy `RiskProject` warnings and migration | [RiskProject migration](riskproject-migration-lab.md) and [migration guide](../../guides/migrating-from-riskproject.md) |

## Checkpoint

Each appendix links its standalone checkpoint under
`examples/tutorials/appendices/checkpoints/`. After finishing a lab, compare
your work with the checkpoint rather than copying it first, then run it from
the repository root and inspect the summary tokens:

```bash
uv run python examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py
uv run python examples/tutorials/appendices/checkpoints/lab-02-expressions-operations.py
uv run python examples/tutorials/appendices/checkpoints/lab-03-extensions.py
uv run python examples/tutorials/appendices/checkpoints/lab-04-cli-cookbook.py
uv run python examples/tutorials/appendices/checkpoints/lab-05-riskproject-migration.py
```

All five checkpoints are deterministic, use temporary output paths and leave
the current working directory unchanged.

## How to work through a lab

Install the core environment first. The labs use the public `skrisk` API and
Matplotlib, which is a core dependency; the optional `plot` extra only adds
Seaborn styling and is not required to run the checkpoints.

```bash
uv sync --locked
```

=== "Python"

    Run a checkpoint directly from the repository root (or from any directory;
    scripts use explicit temporary output paths and never write to the current
    working directory):

    ```bash
    uv run python examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py
    ```

=== "Pytest"

    The appendix lab tests execute every checkpoint in a temporary working
    directory and assert its expected output, coverage and determinism:

    ```bash
    uv run pytest tests/tutorials/test_appendices.py -q
    uv run pytest tests/tutorials
    ```

The appendices follow the same voice and checkpoint conventions as the flagship
tutorial in the [tutorial authoring guide](../authoring-guide.md). The
[capability matrix](../verification/feature-matrix.md) and [Workbench parity
audit](../verification/workbench-parity-audit.md) link each lab to the
documented verification evidence; the external extension lab is the main
hybrid Python/Workbench handoff.

!!! info "Optional extras"

    The extension lab registers Python code in the current process. No extra
    package is needed, but the YAML registration caveat is important for CLI
    and Workbench sessions. The CLI cookbook renders an HTML report only when
    the external Quarto CLI is available and otherwise prints explicit skip
    guidance; its export step uses the Quarto-free reproducibility package
    path. The UI extra (`uv sync --locked --extra ui`) is only needed to launch
    the Workbench after migrating or extending a model.

!!! tip "Where to go next"

    Start with the [distribution zoo](distribution-lab.md) if you want to
    choose distributions confidently, the [expressions and operations
    lab](expressions-operations-lab.md) if you are writing formulas, the
    [extensions lab](extensions-lab.md) if you need custom Python logic, the
    [CLI cookbook](cli-cookbook.md) for automation, or the [RiskProject
    migration lab](riskproject-migration-lab.md) if you maintain legacy code.
    For reference material, see the [API Reference](../../api.md), [theory and
    methods](../../theory/index.md) and [guides](../../guides/public-api.md).
