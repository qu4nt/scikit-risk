# Appendix lab checkpoints

This directory holds the standalone deterministic checkpoints for the
[curriculum appendices](../../../docs/tutorials/appendices/index.md):

```text
examples/tutorials/appendices/
  checkpoints/
    lab-01-distribution-zoo.py
    lab-02-expressions-operations.py
    lab-03-extensions.py
    lab-04-cli-cookbook.py
    lab-05-riskproject-migration.py
```

Each checkpoint runs from any directory, uses explicit temporary output paths,
leaves the current working directory empty, and prints concise summary tokens
asserted by `tests/tutorials/test_appendices.py`. There are no companion
YAML checkpoints for the extension lab because custom Python distributions and
operations cannot round-trip through YAML without the corresponding
registration module; the lab checkpoint demonstrates both the same-process
round trip and the fresh-process validation failure. The CLI cookbook
checkpoint writes its temporary YAML models and artifacts inside a temporary
workspace.

## Run the checkpoints

```bash
uv run python examples/tutorials/appendices/checkpoints/lab-01-distribution-zoo.py
uv run python examples/tutorials/appendices/checkpoints/lab-02-expressions-operations.py
uv run python examples/tutorials/appendices/checkpoints/lab-03-extensions.py
uv run python examples/tutorials/appendices/checkpoints/lab-04-cli-cookbook.py
uv run python examples/tutorials/appendices/checkpoints/lab-05-riskproject-migration.py
uv run pytest tests/tutorials/test_appendices.py -q
uv run pytest tests/tutorials
```

All labs run with the core dependencies (`uv sync --locked`). The distribution
plots use Matplotlib from the core dependency set; the `plot` extra only adds
optional Seaborn styling. The CLI cookbook renders an HTML report only when the
external Quarto CLI is available on `PATH` and prints explicit skip guidance
otherwise; its Quarto-free export step verifies a reproducibility package with
`verify_reproducibility_package`. Set `SKRISK_REQUIRE_QUARTO=1` (CI report job)
to make a missing Quarto CLI fail instead of skip. `uv run pytest tests/tutorials`
runs all appendix labs plus the flagship checkpoint/YAML, DAG snapshot, CLI,
report/DAG and docs-lint checks. See the [appendices index](../../../docs/tutorials/appendices/index.md)
for the learning goals, recipes, exercises and further reading for each lab.
