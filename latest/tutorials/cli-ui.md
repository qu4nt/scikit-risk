# CLI and output

scikit-risk provides a `skrisk` command-line interface with Rich tables and progress in a terminal and strict JSON output for scripts and CI. In this tutorial you will initialize a model, validate and run it, produce analytics, render a report and export a reproducibility package.

## Install and inspect commands

```
uv add scikit-risk
uv run skrisk --help
uv run skrisk --version
```

The main commands are `ui`, `init`, `validate`, `graph`, `run`, `list-distributions`, `sensitivity`, `fit`, `scenarios`, `report`, `export`, `schema` and `replay`. Every command supports `--json` where meaningful; human mode prints Rich tables and progress to stderr. For a task-by-task command cookbook with checkpoint assertions, see [Appendix D: CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>).

## 1\. Create and validate a model

```
uv run skrisk init out/pricing/model.yaml --name pricing \
  --title "Pricing model"
uv run skrisk validate out/pricing/model.yaml
```

`validate` uses the same safe YAML loader and JSON Schema as `load_model` and reports issues with node names and schema paths.

## 1b. Inspect and diff the model DAG

```
uv run skrisk graph out/pricing/model.yaml
uv run skrisk graph out/pricing/model.yaml --format svg \
  --output out/pricing/dag.svg --theme brand
uv run skrisk graph checkpoints/step-02.yaml --diff-from checkpoints/step-01.yaml
```

The default terminal renderer shows node kinds, compact parameter/formula summaries, rowwise/output/validation badges and edges. `--format` also accepts `ascii`, `mermaid` and `png` (PNG requires an explicit `--output` path), while `--diff-from` highlights added, removed, changed and unchanged nodes/edges and prints a readable change summary. See the [model DAG guide](<https://qu4nt.github.io/scikit-risk/dev/guides/model-dag.html>).

## 2\. Run with explicit output

```
uv run skrisk run examples/models/miller.yaml \
  --output out/miller --seed 42 --nsim 2000
```

The run writes only inside the explicit output directory:

| File | Contents |
| --- | --- |
| `manifest.json` | Versioned run manifest with model hash, environment, input hashes, sampling settings and result checksums. |
| `results.json` | JSON-safe metadata, outputs and checksums. |
| `summary.csv` | Summary statistics table. |
| `samples.csv` | Per-observation samples for every result node. |

Use `--chunk-size` for chunked evaluation, `--workers` for process parallelism on independent chunks, and `--json` for machine-readable metadata.

## 3\. Run analytics and reports

```
uv run skrisk sensitivity examples/models/miller.yaml \
  --method local --output out/sensitivity --seed 42 --nsim 2000

uv run skrisk scenarios examples/models/miller.yaml \
  --output out/scenarios --seed 42 --nsim 1000

uv run skrisk report examples/models/miller.yaml \
  --output out/report --format html --seed 42 --nsim 2000 \
  --audience consulting

uv run skrisk export examples/models/miller.yaml \
  --output out/miller-reproducibility.zip --seed 42 --nsim 2000 \
  --format html
```

Reports require the external Quarto CLI (and Typst for PDF); scikit-risk checks for missing tools and returns actionable errors instead of silently falling back. `--format all` renders HTML, PDF and DOCX from one staged project. See the [reporting how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reports.html>).

## 4\. Verify reproducibility

```
uv run skrisk replay out/miller/manifest.json --strict-environment
uv run skrisk replay out/miller/manifest.json --json
```

`replay` re-executes the recorded seed, simulation count, sampler and chunking settings, then compares model hash and per-node/result checksums. See the [reproducibility how-to](<https://qu4nt.github.io/scikit-risk/dev/how-to/reproducibility.html>).

## 5\. Use the same workflows from Python

The CLI delegates to `skrisk.services`, so scripts can call the same services without printing Rich output:

```
from skrisk.services import (
    render_model_graph_file,
    run_model_file,
    run_report,
    run_sensitivity_analysis,
)

graph = render_model_graph_file(
    "examples/models/miller.yaml",
    format="svg",
    output_path="out/miller-graph.svg",
)
print(graph.to_dict()["node_count"])

run = run_model_file(
    "examples/models/miller.yaml",
    output_dir="out/miller",
    seed=42,
    nsim=2000,
)
print(run.manifest["result_checksum"])

sensitivity = run_sensitivity_analysis(
    "examples/models/miller.yaml",
    output_node="profit",
    seed=42,
    nsim=2000,
)
print(sensitivity.table)
```

`skrisk` exits `0` on success, `1` on model/validation/run/I/O errors and `2` for command-line usage errors. With `--json`, errors are emitted as structured objects containing `status`, `error` and optional issue details.

## Graphical and interactive output

The CLI, Python/notebook APIs and optional local-first **NiceGUI Workbench** share the same model format and service layer. Rich tables and progress cover interactive terminal use; the visualization API produces headless Matplotlib figures with explicit output paths; and the Workbench provides a browser-based local workspace for building/editing models, previewing distributions and correlations, running simulations, exploring results dashboards, comparing scenarios and exporting reports/packages.

Install the optional UI extra and launch it on localhost:

```
uv sync --extra ui
uv run skrisk ui
```

The Workbench binds to `127.0.0.1` by default, confines paths to the workspace and has no authentication; see the [Workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) for its pages, screenshots, accessibility notes, local-first security model and optional native-window launch (`--native`, `--window-size`). The progressive [Riverbend Coffee tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>) shows the same workflow through both Python/CLI and the Workbench. See also [Visualization guide](<https://qu4nt.github.io/scikit-risk/dev/guides/visualization.html>) and the full [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>).
