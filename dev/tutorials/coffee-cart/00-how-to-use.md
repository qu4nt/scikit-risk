# Chapter 0: How to use the Riverbend Coffee tutorial

Welcome to the flagship scikit-risk tutorial. You will build one realistic decision model a node at a time, learning why each piece exists before you build it. By the end of chapter 4 you will have a validated core model that combines uncertain cart demand, capacity constraints, spoilage and a row-wise festival contract.

This chapter does not add model nodes yet. It sets up your environment, explains the conventions used throughout the course and lets you preview the model you are going to build.

## What you will build

The central question comes from [the Riverbend Coffee problem statement](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>):

> **Should Riverbend Coffee open a second cart, and what festival quote gives a defensible risk–return trade-off?**

Chapters 0-4 build the first half of that answer: a monthly profit model that turns assumptions into an explicit, validated directed acyclic graph (DAG). Later chapters will add correlation, fitting, risk analytics, sensitivity, scenarios, reporting and reproducibility.

The core path in this part has four modeling checkpoints:

| Chapter | Checkpoint | What it answers |
| --- | --- | --- |
| [1](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/01-problem-and-baseline.html>) | `step-01-baseline` | What is the deterministic monthly profit? |
| [2](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/02-distributions.html>) | `step-02-distributions` | What happens when demand, weather, cost and spoilage vary? |
| [3](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/03-formulas-and-capacity.html>) | `step-03-capacity` | How do capacity limits, lost sales and safe formulas change the result? |
| [4](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/04-rowwise-festival.html>) | `step-04-festival` | How does the row-wise festival contract change total profit? |

## Learning goals

By the end of this chapter you will be able to:

- install the core or Workbench environment needed for chapters 0-4;
- choose a Python-first, CLI/YAML-first or Workbench-first learning track;
- explain how a scikit-risk `Model` represents inputs, distributions, formulas, operations and outputs as a DAG;
- run a setup check and locate the checkpoints, synthetic data and generated DAG assets used throughout the tutorial; and
- preview the final core DAG and read the visual vocabulary used in every later chapter.

## Theory in context

### A model is a directed acyclic graph

A scikit-risk model is a collection of named **nodes** connected by directed **edges**. An edge says "this node's value is needed to compute that node". The word *acyclic* means following edges can never lead back to the same node; that makes evaluation order deterministic and lets the validator reject cycles before a simulation starts.

Every node belongs to one of five modeling roles:

| Node kind | Purpose | Visual shape | Example in Riverbend Coffee |
| --- | --- | --- | --- |
| **Input** | A fixed decision, assumption or parameter | Rectangle | `price_per_cup` |
| **Distribution** | A random variable drawn by the simulation | Hexagon | `daily_demand_base` |
| **Formula** | A safe vectorized expression | Parallelogram | `served_cups` |
| **Operation** | A registered or row-wise callable | Rounded rectangle | `festival_win` |
| **Output** | A terminal quantity you want to analyze | Stadium | `total_profit` |

An output cannot feed another node. If you need an intermediate quantity later, give it a formula name and create a separate output for the final quantity. The validator enforces this rule and reports an `output_as_input` error with the node and expression position. This may seem strict at first, but it keeps report tables, summaries and your final outputs unambiguous.

The DAG is also a teaching tool. Every chapter includes a full graph and a `--diff-from` view that highlights added, removed, changed and unchanged nodes and edges. The same layout and vocabulary is used by the `skrisk graph` CLI, the Workbench preview and report diagrams.

### Deterministic baseline, then uncertainty

Chapters progress through three questions:

1. **Baseline:** If every input is fixed, what is the business arithmetic?
2. **Uncertainty:** Which quantities are genuinely unknown, what distributions represent them and how do we draw samples?
3. **Rules and constraints:** What safe formulas, capacity limits, conditional logic and row-wise operations turn the sampled inputs into the decision?

This ordering is deliberate. A deterministic baseline is easy to hand-check and becomes a reference for interpreting the more complex Monte Carlo model. Once a random input enters, we must also think in terms of *distributions of outcomes* rather than a single forecast.

### Notation and conventions

Use the same names in code, YAML, equations and DAG labels. All money amounts are in **US dollars (USD)**. A month has `open_days = 26` selling days because Riverbend Coffee is closed on Mondays.

| Convention | Tutorial value |
| --- | --- |
| Currency | USD |
| Time basis | One month = `open_days` selling days |
| Shared teaching seed | `42` |
| Checkpoint simulation count | `nsim = 2,000` |
| Node names | `snake_case` |
| Checkpoints | `examples/tutorials/coffee_cart/checkpoints/step-NN-slug.py` and `.yaml` |
| Synthetic sales data | `examples/tutorials/coffee_cart/data/riverbend_sales.csv` |
| Generated DAG views | `docs/assets/tutorials/coffee-cart/` |
| Cross-platform checksums | Model hashes are portable; compare Python/YAML result checksums within the same platform |

The synthetic sales data are **not real business records**. Their generation model, seed, columns and checksum are documented in [`examples/tutorials/coffee_cart/data/PROVENANCE.md`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/data/PROVENANCE.md>). Chapter 2 uses their descriptive patterns to motivate assumptions; chapter 7 will fit distributions and evaluate calibration on a held-out period.

### Three learning tracks

All tracks reach the same checkpoints:

- **Python-first:** read the theory, type the incremental code, then use the Workbench path as a visual check.
- **CLI/YAML-first:** inspect or edit portable YAML, run `skrisk validate` and `skrisk run`, and use `skrisk graph` to see what changed.
- **Workbench-first:** build the graph with the Model workspace controls, read the validation panel and DAG preview, then compare with the Python/YAML explanation.

Do not copy a checkpoint file as your first step. The narrative explains the modeling decisions; the checkpoint is for comparison after you have built the change yourself.

## Change the model, node by node

There is no model checkpoint in chapter 0: you are preparing the workspace and learning the workflow. The first model is created in [chapter 1](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/01-problem-and-baseline.html>).

### Tour of the final core model

Here is the model you will have after chapter 4. It includes the cart profit formulas, capacity and spoilage outputs, and the row-wise festival contract.

![Full Riverbend Coffee core model DAG after chapter 4 showing 31 nodes and 35 edges](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-04-festival.svg>)

*Figure 0.1 — The chapter 4 checkpoint DAG. Node shapes distinguish inputs, distributions, formulas, operations and outputs; badges mark rowwise operations and terminal outputs.*

You can inspect the same graph in the terminal after your environment is ready:

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml
```

The terminal view prints the model metadata, validation status, layer-by-layer nodes, units, descriptions and edges. It is generated from the same payload as the SVG, the Workbench preview and report diagrams.

## Build it in Python

### 1\. Install the core environment

From the repository root, install the locked core dependencies:

```
uv sync --locked
```

This is enough for Python and CLI chapters that do not create charts, launch the Workbench or render reports. Optional extras are introduced when needed:

| Capability | Install command | Used in |
| --- | --- | --- |
| Core Python/CLI | `uv sync --locked` | Chapters 0-4 Python and CLI paths |
| Workbench | `uv sync --locked --extra ui` | Workbench path in every chapter |
| Headless charts | `uv sync --locked --extra plot` | Later visualization chapters |
| Reports | `uv sync --locked --extra report` + Quarto/Typst | Later reporting chapters |

### 2\. Run the setup checkpoint

The setup script checks that scikit-risk, NumPy and the synthetic tutorial data file are available. It does not create a model or write any files:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-00-setup.py
```

On a working checkout it prints the installed package version, module path, NumPy version, data path and `Riverbend Coffee setup OK`.

### 3\. Understand the `Model` object

Every checkpoint starts with a `Model` instance. The important constructor arguments are:

```
from skrisk import Model

model = Model(seed=42, nsim=2_000)
```

- `seed` controls the deterministic random number stream. Use `42` throughout the core tutorial.
- `nsim` is the number of simulated observations. The checkpoints use `2,000` for fast, reproducible lessons.
- `metadata` carries the human-readable title, description, authors, assumptions, citations and units into reports and manifests.
- `model.validate()` checks the schema, references, cycles, expression safety, distribution parameters and output rules.
- `model.run()` returns a `SimulationResult`; it never writes files until you call an explicit export or report API.

The full setup script is available as the [chapter 0 checkpoint](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-00-setup.py>). There is no YAML model checkpoint for chapter 0 because no model exists yet; the first portable YAML checkpoint is created in chapter 1.

## Build it from YAML and the CLI

Chapter 0 does not need a YAML model. Use the final core checkpoint to see the portable YAML and CLI workflow before you start building:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-03-capacity.yaml
```

The first command prints `Valid model: ...` and exits with status `0`. The second prints the terminal DAG and a summary of the ten nodes added by the festival contract. The portable YAML files and Python checkpoints are paired: each YAML file was generated from the corresponding Python `build_model()` definition and produces the same model hash and result checksum.

A portable model file is plain versioned YAML. You can inspect the top of the chapter 1 checkpoint in your editor or after a later chapter creates it:

```
format_version: 1
seed: 42
nsim: 2000
inputs:
  open_days:
    value: 26
    description: Selling days in a month (closed Mondays)
outputs:
  monthly_profit:
    expression: cart_operating_profit
```

The complete YAML files are small enough to read end to end. The same model can be loaded from Python with `load_model("path/to/model.yaml")`.

## Build it in the Workbench

The Workbench is an optional local-first NiceGUI application. Install the UI extra and launch it from the repository root so the workspace contains the example models and tutorial checkpoints:

```
uv sync --locked --extra ui
uv run skrisk ui --workspace . --no-show
```

Open `http://127.0.0.1:8080` in your browser. The navigation pages are **Home**, **Model**, **Run**, **Results** and **Export**. The tutorial builds models on the **Model** page:

- **Workspace files** contains the **Model path** field, **Open model** and **Validate** buttons, a **Recent models** list and the **Reference templates** gallery.
- **Model structure editor** contains the **DAG preview**, **Add node**, **Clear form**, **Undo**/**Redo**, the **Nodes** list and the **Node editor** with fields such as **Node name**, **Node type**, **Description**, and the kind-specific controls for inputs, distributions, formulas, operations and outputs.
- The **Validation** card and inline validation messages report errors and warnings by severity, code, node and document path.

To preview a checkpoint without rebuilding it manually, enter `examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml` in **Model path** and click **Open model**. The editor title shows the model name, the validation panel reports **Valid model**, and **DAG preview** shows 31 nodes and 35 edges. You can also choose **Download DAG SVG** or **Download DAG PNG** under the preview to export the same graph.

> [!NOTE]
>
> **Workbench path**
>
> In chapters 1-4 you can either build each model by hand from the **Starter model** template or open the chapter's checkpoint YAML to compare. The Workbench never writes files merely by opening a model; use **Save model** only when you want to persist edits inside the workspace. All paths are workspace-relative and confined to the workspace directory.

The screenshot below shows the Workbench after opening the chapter 4 checkpoint:

![Workbench Model page after opening the chapter 4 Riverbend Coffee checkpoint showing a valid 31-node DAG preview and Download DAG controls](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-step-04.png>)

*Figure 0.2 — The Model page with the chapter 4 checkpoint loaded. The DAG preview uses the same node shapes, colors, badges and edges as the CLI and report diagrams.*

See the [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) for the full page and accessibility reference, including keyboard focus behavior, localhost-only binding and native-window options.

## Run it and interpret the result

Run the setup check, then validate the final core checkpoint and inspect its model hash:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-00-setup.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml
```

Expected result:

- the setup line ends with `Riverbend Coffee setup OK`;
- the validation command reports `Valid model`;
- all four model checkpoints have zero validation errors and zero warnings.

In the next chapters you will see how the model grows from 9 nodes in chapter 1 to 31 nodes in chapter 4. Each chapter explains what changed, why the change matters and how to verify it in Python, YAML/CLI and the Workbench.

## Checkpoint

**Chapter 0 setup checkpoint**: [`step-00-setup.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-00-setup.py>)

There is no YAML checkpoint yet because chapter 0 creates no model. The checkpoint passes when the setup script prints `Riverbend Coffee setup OK` and both the repository data file and the portable YAML checkpoints for chapters 1-4 are present.

> [!NOTE]
>
> **Checkpoint verification**
>
> ```
> uv run python examples/tutorials/coffee_cart/checkpoints/step-00-setup.py
> uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
> ```
>
> Compare your output rather than modifying the committed checkpoints.

## Common pitfalls

- **`ModuleNotFoundError: No module named 'skrisk'`** — run commands from the repository root with `uv run`, or install the package into your active environment.
- **`skrisk ui` reports missing NiceGUI** — install the optional UI extra with `uv sync --locked --extra ui` before launching.
- **Using the wrong workspace** — the Workbench **Model path** is relative to `--workspace` (the current directory by default). Use the repository root or copy the checkpoint into your workspace.
- **Running checkpoint scripts from another directory** — the scripts resolve their data paths relative to their own file, but the repository commands in the tutorial assume you are at the repository root.
- **Confusing a deterministic baseline with a forecast** — chapter 1 uses fixed inputs on purpose. It is a hand-checkable reference, not a claim that demand or cost is certain.

## Exercises and further reading

1. Run the `skrisk graph` command above and find every node with a `rowwise` badge. Which two operations are marked row-wise, and why do they need it?
2. Open the final checkpoint in the Workbench and select `total_profit` in the **Nodes** list. Read its description and expression; then select a distribution node to see the live preview controls you will use in chapter 2.
3. Read the [Riverbend Coffee landing page](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>) and choose your learning track before starting chapter 1.

Further reading:

- [Tutorial authoring guide](<https://qu4nt.github.io/scikit-risk/dev/tutorials/authoring-guide.html>) — chapter template and conventions used here.
- [Model DAG representation](<https://qu4nt.github.io/scikit-risk/dev/guides/model-dag.html>) — shared shapes, legends, `skrisk graph` and diff views.
- [Monte Carlo simulation](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) — why repeated random draws estimate a distribution of outcomes.
- [Your first model](<https://qu4nt.github.io/scikit-risk/dev/tutorials/first-model.html>) — a shorter standalone introduction.
