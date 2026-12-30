# Chapter 15: Full Workbench walkthrough

The Python, YAML/CLI and Workbench paths in this tutorial share one service layer, so the same Riverbend Coffee model can be opened, inspected, simulated, analyzed, reported and packaged without leaving the browser. This chapter is the graphical counterpart to chapters 1–14: you will walk through every Workbench page with the final model, check what the interface does (and does not) author directly, compare its model hash and result checksum with the code path, and verify the accessibility, native-window and local-first security boundaries that make the graphical workflow trustworthy.

The Workbench is designed for a local, trusted user on a single workstation or classroom laptop. It binds to `127.0.0.1` by default, has no authentication, confines every path to the chosen workspace and delegates all simulation and analysis work to `skrisk.services`. This chapter uses the final 31-node Riverbend Coffee model without changing its graph:

- model hash: `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7`;
- reference result checksum for `seed=42`, `nsim=4096`, Latin Hypercube: `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb`.

## What you will build

Using the consolidated Riverbend Coffee model (no graph changes), you will:

- launch the Workbench with explicit localhost, port, workspace and optional native-window options;
- tour **Home** and **Model workspace**: template gallery and starter flow, recent workspace models, upload/import behavior, metadata and model-settings editors, declared-scenario editor, node/distribution/formula/operation editor, validation feedback, variable picker, undo/redo and the read-only DAG preview;
- use the fitting wizard with the Riverbend demand fixture and inspect the correlation matrix editor and heatmap;
- save, duplicate, export and reopen YAML models, and reproduce workspace confinement errors for unsafe paths;
- run the final model with live progress, cancellation and parallel workers, then compare the Workbench manifest's model hash and result checksum with the Python and CLI paths on the same platform;
- reopen a saved run and explore convergence, exceedance/distribution charts, risk/stoplight tables, sensitivity/tornado views, scenario comparison and CSV/PNG dashboard exports;
- render HTML/PDF/DOCX reports from the **Export Quarto report** dialog with template, audience, branding, progress, error and generated-link states;
- export a reproducibility package from the **Export** page and verify, extract and replay it with the documented CLI/Python hybrid steps; and
- complete a manual UI checklist covering every page, control, error state, keyboard/accessibility check, native-window note and security expectation.

## Learning goals

By the end of this chapter you will be able to:

- navigate the Workbench's page model (Home, Model, Run, Results, Export) and predict which actions write files and which stay in memory;
- author metadata, model defaults, scenarios, nodes, distributions, formulas, operations and correlations in the Workbench, and recognize the validation messages that prevent invalid edits;
- run, cancel and reopen simulations while distinguishing portable model identity from same-platform result checksums;
- interpret every Results dashboard panel and export the tables/charts you need for a report or handover;
- render and inspect a branded report and a reproducibility package from the Workbench, then verify both with the shared service/CLI/Python layer; and
- verify local-first security, workspace confinement, accessibility and the optional native-window launch contract without mistaking the browser UI for a multi-user authenticated service.

## Theory in context

### The Workbench is a local-first service client

The NiceGUI application is a presentation layer over the same APIs used by Python and the CLI. Buttons call `ApplicationService` methods; model parsing, validation, simulation, analytics, chart/CSV generation, report rendering and package export all happen in `skrisk.services`, not in JavaScript. This is why the Workbench's **Model hash** card, **Result checksum** card, report bundle and reproducibility manifest agree with the code path.

The page model mirrors the workflow:

| Page | Main purpose | Typical direct actions | Read/write boundary |
| --- | --- | --- | --- |
| **Home** | Workspace and session status | Open workflow shortcuts, preview current model and latest run checksum | Read-only summary |
| **Model** | Model workspace and authoring | Open/validate models, use templates, edit metadata/settings/scenarios/nodes/distributions/formulas/operations/correlations, fit data, save/duplicate/export YAML | Only explicit **Save model**, **Duplicate model** and template **Open project** write files |
| **Run** | Execute a simulation | Set seed/`nsim`/sampler/chunk/workers/outputs, validate and run, watch progress, cancel, open dashboard | Writes run artifacts only after a completed run |
| **Results** | Reopen and analyze saved runs | Open saved run, switch output/chart/thresholds, inspect tables/charts, compare scenarios, download CSV/PNG, export report | Reopening does not rerun or modify the manifest; exports write only inside the workspace |
| **Export** | Package and report handover | Export reproducibility archive, open the report dialog | Paths confined to the workspace; existing archive protected unless overwrite is checked |

The interface deliberately documents hybrid boundaries. Direct controls cover model settings, core report metadata, declared scenarios, run workers, normal reports, dashboard charts/exports and basic packaging. Advanced capabilities stay Python/YAML/CLI workflows and are reloaded/verified in the Workbench: parameter sweeps (`G3`), custom callables (`G5`), global Sobol (`G6`), calibration/backtesting (`G7`), extended visualization types/themes (`G8`), Excel/Parquet and result formats (`G9`), package extraction/verification/replay (`G10`), executable academic mode/CSL/custom sections (`G11`), schema/migration helpers (`G14`), and external input/lockfile/advanced package options (`G15`).

### Accessibility and keyboard expectations

Accessibility is not an afterthought in a desktop-style workbench:

- a **Skip to main content** link is the first keyboard focus target;
- every visible control has a label or accessible name (including uploads and the dark-mode toggle);
- **Tab** moves through native focusable controls, while **Enter/Space** activates focused buttons and DAG graph nodes;
- structural editing supports **Ctrl+Z**, **Ctrl+Shift+Z** and **Ctrl+Y** undo/redo;
- progress, saved-run, dashboard and report status labels use polite live regions, and warnings/errors combine icon/colour with text;
- focus-visible outlines, WCAG AA contrast and `prefers-reduced-motion` support are covered by the stylesheet and browser checks.

### Security and workspace confinement

The threat model is a single trusted local user, not a hosted multi-tenant web app. The server binds to `127.0.0.1` by default and has **no authentication**. Non-loopback hosts are refused unless `--allow-remote` is passed explicitly, and the CLI prints a warning when it is. Every model, upload, run, report, dashboard-export and archive path must resolve inside the workspace root; URLs, control characters, `..` traversal, escaping symlinks, unexpected model suffixes and oversized files are rejected before I/O. Uploads are read and validated in memory and written only by an explicit save/duplicate/open-project action. The UI has no telemetry or cloud storage; local Quarto/Typst CLIs are invoked only for report rendering, and generated report links are single-use routes.

### Deterministic comparison model

There are three distinct identities to keep separate:

1. **model hash** — canonical portable model content (graph, metadata, settings, scenarios, report settings); unchanged by simulation settings applied at run time;
2. **result checksum** — deterministic simulation identity for a given model, seed, `nsim`, sampler and random-stream scheme; chunk size and worker count do not change it, but floating-point differences across platforms/BLAS can;
3. **artifact checksum** — SHA-256 of a particular archive/report file, which is environment/artifact specific.

Compare the Workbench manifest to a Python/CLI run on the same machine for the exact result checksum, and use the model hash for portable identity. This is the same cross-platform-safe rule used by the tutorial checkpoints and tests.

## Change the model, node by node

No nodes, edges, parameters, correlations, scenarios or settings change in chapter 15. The model is the consolidated final reference model from chapter 11. The DAG is unchanged:

```
Model DAG: Riverbend Coffee: second cart and festival contract
31 nodes · 35 edges · valid (0 errors · 0 warnings)
Diff against previous model: unchanged from chapter 14 (0 added, 0 removed, 0 changed nodes or edges).
```

See [`dag-step-11-yaml-cli.svg`](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg>). Chapter 15 adds verification, reporting and packaging practice around the same graph rather than new model nodes. In the Workbench the DAG preview must show `31 nodes · 35 edges · 0 error(s) · 0 warning(s)` and the model details card must show the model hash `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7`.

## Build it in Python

### Compare the Workbench run with the code path

After you run the model in the Workbench to `runs/final` (section 8 below), compare the saved manifest with a Python run. The model hash is portable; the result checksum assertion is same-platform safe because both runs use the same machine/math libraries:

```
import json
from pathlib import Path

from skrisk import load_model, replay_manifest, verify_result_against_manifest

model = load_model("examples/models/riverbend_coffee.yaml")
workbench_manifest = json.loads(
    Path("runs/final/manifest.json").read_text(encoding="utf-8")
)
python_result = model.run(
    seed=42,
    nsim=4_096,
    sampling="latin_hypercube",
    chunk_size=256,
    workers=2,
)

assert model.model_hash == (
    "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7"
)
assert workbench_manifest["model_hash"] == model.model_hash
assert workbench_manifest["seed"] == 42
assert workbench_manifest["nsim"] == 4_096
assert workbench_manifest["sampling_method"] == "latin_hypercube"
assert workbench_manifest["chunking"]["workers"] == 2

# Same-platform result identity: Workbench, Python, chunked and parallel runs
# all use the same arithmetic on this machine.
assert workbench_manifest["result_checksum"] == python_result.result_checksum
assert (
    model.run(
        seed=42, nsim=4_096, sampling="latin_hypercube", chunk_size=64, workers=1
    ).result_checksum
    == python_result.result_checksum
)

verification = verify_result_against_manifest(
    workbench_manifest, python_result, model=model
)
assert verification.verified is True

replayed = replay_manifest(
    "runs/final/manifest.json",
    model_path="examples/models/riverbend_coffee.yaml",
)
assert replayed.replay_verification.verified is True
```

On the Linux reference environment the result checksum is `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb`. On another OS/BLAS stack the last bits of vectorized results can differ, so run the comparison on your own machine instead of hard-coding that value across platforms; the model hash remains portable.

### Verify the Workbench package without the UI

```
from pathlib import Path

from skrisk import (
    extract_reproducibility_package,
    replay_manifest,
    verify_reproducibility_package,
)

archive = Path("exports/riverbend-step-15.zip")
verification = verify_reproducibility_package(archive)
assert verification["valid"] is True
assert verification["errors"] == []

extracted = extract_reproducibility_package(
    archive,
    "/tmp/riverbend-workbench-package",
)
replayed = replay_manifest(
    extracted / "manifest" / "run-manifest.json",
    strict_environment=False,
)
assert replayed.replay_verification.verified is True
assert replayed.replay_verification.model_hash_matches is True
```

A fast package exported from the Workbench **without** **Include Quarto report** contains 31 members (model, manifest, environment, results, citations and handover README). Checking the report option adds rendered report members and takes longer; strict-environment replay requires a matching recorded environment and is explained in chapter 14.

## Build it from YAML and the CLI

### Launch options and local-first security

```
# Core UI extra and the default localhost-only launch
uv sync --locked --extra ui
uv run skrisk ui --workspace .

# Explicit localhost/port or headless browser tab
uv run skrisk ui --host 127.0.0.1 --port 9123 --no-show

# Refused: non-loopback binding requires explicit opt-in
uv run skrisk ui --host 0.0.0.0

# Explicit remote opt-in prints a no-authentication warning; trusted networks only
uv run skrisk ui --host 0.0.0.0 --allow-remote --port 9123

# Optional native desktop window (requires pywebview and a loopback host)
uv add pywebview
uv run skrisk ui --native --window-size 1280x800
```

The Python entry point is `skrisk.ui.launch_ui(native=True, window_size=(1280, 800), workspace_root=".")`. `--window-size WIDTHxHEIGHT` implies `--native`. If `pywebview` is missing the launch fails with actionable install guidance rather than an opaque import error, and native mode refuses non-loopback hosts.

### Validate, run and verify from the CLI

```
uv run skrisk validate examples/models/riverbend_coffee.yaml --json

uv run skrisk run examples/models/riverbend_coffee.yaml \
  --output /tmp/riverbend-cli --seed 42 --nsim 4096 \
  --sampler latin_hypercube --chunk-size 256 --workers 2 --json

uv run skrisk replay /tmp/riverbend-cli/manifest.json \
  --model examples/models/riverbend_coffee.yaml --json

# Package exported from the Workbench Export page (fast, no report)
unzip -l exports/riverbend-step-15.zip
rm -rf /tmp/riverbend-workbench-package
unzip exports/riverbend-step-15.zip -d /tmp/riverbend-workbench-package
(cd /tmp/riverbend-workbench-package && sha256sum -c checksums.sha256)
uv run skrisk replay \
  /tmp/riverbend-workbench-package/manifest/run-manifest.json \
  --strict-environment --json
```

`skrisk validate --json` reports `valid: true` and the same model hash. `skrisk run` and `skrisk replay` compare the same-platform result checksum and return `verified: true`. On Windows replace the `unzip`/`sha256sum` commands with the Python `verify_reproducibility_package`/`extract_reproducibility_package` snippet above or use `tar`/PowerShell equivalents. `--no-report` packaging, archive formats, lockfile/input-file options, and strict replay remain CLI/Python hybrid workflows (`G10`/`G15`); the Workbench directly exports the basic workspace-confined archive and reopens saved runs.

## Build it in the Workbench

The screenshots below were captured from the running NiceGUI Workbench in a light-theme desktop viewport. Every control name matches the label shown on screen; captions point out the state to expect.

### 1\. Launch the Workbench and choose the workspace

1. From the repository root run `uv sync --locked --extra ui`, then `uv run skrisk ui --workspace .`. The CLI prints `Starting scikit-risk UI at http://127.0.0.1:8080 (workspace: <resolved path>)` and opens your default browser tab. Use `--no-show` in a headless session or use `--port 9123` if port 8080 is busy. Stop the server with `Ctrl+C`.
2. Confirm the browser title/header reads **scikit-risk** / **Monte Carlo workbench**, the footer says **Local-first workbench · data stays in your workspace · server binds to 127.0.0.1 by default**, and the page shows the **Monte Carlo workbench** heading.
3. The page shows stat cards **Workspace**, **Current model** and **Latest run**, followed by **Workflow** shortcut cards **Model**, **Run**, **Results** and **Export** with **Open model**, **Open run**, **Open results** and **Open export** buttons. Initially the current model is **No model opened** and the latest run is **No run yet**.
4. For the optional native desktop window, install `pywebview` (`uv add pywebview`) and run `uv run skrisk ui --native --window-size 1280x800` (or `skrisk ui --window-size 1280x800`). It still starts the localhost server, requires a loopback host, and uses the same workspace/security rules as browser mode. If `pywebview` is absent, the CLI explains how to install it.

![Workbench Home page showing workspace current model latest run cards and workflow shortcuts](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-home-step-15.png>)

*Figure 15.1 — The Workbench Home page immediately after launch with a clean workspace. The left navigation reaches Home, Model, Run, Results and Export; the header has the brand logo and accessible dark-mode toggle; the footer states the local-first default.*

### 2\. Home, navigation and shell checks

- Click each left-navigation button to confirm the active page highlight and the matching page heading (**Home**, **Model workspace**, **Run simulation**, **Results dashboard**, **Export reproducibility package**).
- The **Toggle dark mode** button has an accessible name and switches the theme; the logo keeps its aspect ratio and alternative text. Press **Tab** from the browser chrome or reload the page: **Skip to main content** becomes the first visible focus target and jumps to `#main-content`.
- The **Workspace** card always shows the resolved workspace root; the **Current model** card shows the opened model title or filename; the **Latest run** card shows the result checksum after a run. The after-run Home state is shown in Figure 15.32.

### 3\. Model workspace, template gallery and starter flow

1. Click **Model** in the left navigation. The **Workspace files** card has **Model path**, **Open model**, **Validate** and a **Recent models** list. The **Reference templates** gallery appears below it; each card displays the title, category, description, tags, output names, node count and default `nsim`, plus **Open project** and **Use template** actions.
2. Inspect the gallery. The Riverbend Coffee card is titled **Riverbend Coffee: second cart and festival contract**, category **Flagship tutorial**, key `riverbend_coffee`, with tags `tutorial`, `coffee`, `correlations`, `calibration`, `scenarios`, `31 nodes`, `5 output(s)` and `nsim 4096`. **Open project** writes `projects/riverbend_coffee.yaml` inside the workspace, opens it in the editor and prefills the Run page; **Use template** loads the model as an unsaved draft. Try the **Starter model** card's **Use template** action to see **Created starter draft (unsaved)** with three nodes and one `revenue` output; do not save over the reference model.
3. The **Import from upload** control accepts `.yaml`/`.yml` files up to 10 MiB, validates them in memory and loads valid files as unsaved drafts. Invalid YAML/models show a **Validation error** or issue list and are never written until you explicitly save.
4. For exact hash comparison, enter `examples/models/riverbend_coffee.yaml` in **Model path** and click **Open model** (use **Open project** on the template card if you prefer a workspace copy under `projects/`). The page reports **Opened riverbend\_coffee.yaml**, the details card shows **Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7**, five outputs and `31 nodes`, and the validation panel shows **Valid model**, `0 error(s) · 0 warning(s)`, **No validation errors or warnings.**

![Workbench template gallery with Riverbend Coffee flagship card and Open project action](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-template-gallery-step-15.png>)

*Figure 15.2 — The template gallery lists the starter and reference models. The Riverbend Coffee card exposes **Open project** (workspace copy) and **Use template** (unsaved draft).*

![Workbench Model workspace with final Riverbend Coffee model showing model hash and Valid model panel](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-workspace-step-15.png>)

*Figure 15.3 — Opening `examples/models/riverbend_coffee.yaml` shows the canonical model hash, five outputs, 31 nodes and a clean validation panel.*

### 4\. Metadata editor, model settings and scenario editor

1. Scroll to **Metadata editor**. It exposes **Title**, **Description**, **Authors (one per line)**, **Assumptions (one per line)**, **Citations (one per line)**, **Organization**, **Prepared for** and **Units (one node=unit per line)**. Riverbend's organization is `scikit-risk tutorials`, its units map every output to a unit such as `total_profit=USD`, and its assumptions/citations explain the model.
2. Edit a field such as **Prepared for** to `Lending committee`. The header badge switches to **Unsaved changes** and navigation away asks **Unsaved changes** / **Discard changes** confirmation. Edits stay in memory until you click **Validate model** and **Save model**; **Discard changes** reverts the draft, **Export YAML** downloads the edited YAML without writing a file, and **Duplicate model** copies the model to **Duplicate to path**. Use **Save path (workspace-relative)** and **Overwrite existing target file** to control explicit saves; only these explicit actions and template **Open project** write model files.
3. Inspect **Model settings**: **Default seed (integer or quoted string)** is `42`, **Default simulations** is `4096`, and **Default sampler** is **Latin Hypercube**. Invalid settings (empty seed, non-positive simulations, unknown sampler) are rejected with validation errors before save. These defaults are saved in YAML and prefill the Run page; the Run page can still override them per run.
4. Scroll to **Scenario editor**. **Declared scenarios** lists `base` (weight 2), `second_cart`, `festival_low_quote`, `festival_premium_quote` and `rainy_season` with their descriptions and override counts. Click **Edit** on `festival_low_quote`; the form shows **Scenario name**, **Scenario description**, **Scenario weight**, **Input overrides (JSON/YAML mapping)** (`{"festival_quote": 3800.0}`), **Distribution overrides (JSON/YAML mapping)** and **Settings overrides (JSON/YAML mapping)**. **New scenario**, **Save scenario** and **Delete scenario** edit scenarios with validation and undo/redo support; malformed or invalid overrides produce inline errors and **Scenario validation failed**. Saved scenarios are compared on the Results dashboard; parameter sweeps remain a Python/CLI hybrid (`G3`).

![Workbench Metadata editor showing Riverbend title description authors assumptions and citations](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-metadata-editor-step-15.png>)

*Figure 15.4 — The metadata editor preserves Riverbend's title, description, authors, assumptions and citations while exposing report fields and explicit save/discard/export/duplicate actions.*

![Workbench report metadata fields Organization Prepared for Units and Model settings defaults](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-report-metadata-step-15.png>)

*Figure 15.5 — Core report metadata **Organization**, **Prepared for** and **Units** plus the **Model settings** defaults (`seed=42`, `nsim=4096`, **Latin Hypercube**) that prefill Run and report bundles.*

![Workbench Model settings and save duplicate export controls with structural toolbar](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-settings-step-15.png>)

*Figure 15.6 — **Model settings**, **Validate model**, **Save model**, **Discard changes**, **Export YAML**, **Duplicate model** and the structural **Undo**/**Redo** toolbar. Only explicit actions write workspace files.*

![Workbench Scenario editor with festival\_low\_quote overrides loaded](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-scenario-editor-step-15.png>)

*Figure 15.7 — The **Scenario editor** lists the five declared Riverbend scenarios and edits name, weight, description and override mappings; the selected `festival_low_quote` scenario overrides `festival_quote` to 3800.*

### 5\. Model structure editor, distribution preview, validation, undo/redo and DAG preview

1. Scroll to **Model structure editor**. The toolbar has **Undo**, **Redo**, a history status (**No structural edits yet**), **Add node**, **Clear form** and the keyboard-shortcut hint `Keyboard shortcuts: Ctrl+Z undo · Ctrl+Shift+Z / Ctrl+Y redo · Tab moves    between controls · Enter/Space activates focused buttons and graph nodes.` Every structural edit snapshots the model in a bounded undo history; **Ctrl+Z**/**Ctrl+Shift+Z**/**Ctrl+Y** work while focus is outside a text input. **Clear form** clears the node editor without deleting a node.
2. Scroll to **DAG preview**. Its summary reads `31 nodes · 35 edges · 0 error(s) · 0 warning(s)`. The legend shows **Input**, **Distribution**, **Formula**, **Operation**, **Output** and **Missing** shapes/colours; clicking a node (or focusing it with **Tab** and pressing **Enter/Space**) selects it into **Node editor**. **Download DAG SVG** and **Download DAG PNG** export the same shared layered layout, shapes, badges and validation styling used by the CLI and reports. The edge list beneath the graph lists all 35 edges in `source → target` form.
3. Under **Nodes**, click `total_profit · output`. In **Node editor** confirm **Node name** = `total_profit`, **Node type** = **Output**, **Description** = Combined monthly cart and festival profit (USD), **Output definition** = **Expression formula**, and **Expression** = `cart_operating_profit + festival_profit`. The **Variable picker (click to insert)** lists clickable non-output node names (`open_days`, `price_per_cup`, `cart_operating_profit`, `festival_profit`, ...); clicking a variable appends it to the expression. The inline preview reads **Formula valid · variables: cart\_operating\_profit, festival\_profit**. Edit the expression temporarily to add `+ missing_node`: the preview immediately reports **Formula error \[unknown\_variable\]: Formula variable 'missing\_node' at position 43 references unknown node 'missing\_node'.** and **Save node** would mark the model invalid; **Discard changes** (or reload) restores the final model. Other errors include `expression_syntax_error`, `unsafe_expression` and dependency cycles.
4. Click `daily_demand_base · distribution`. **Node type** = **Distribution**, **Distribution type** = `normal`, parameters `mu=58.389156731192166`, `sigma=9.753544706881303`, **Lower truncation (optional)** = `25.0`, **Upper truncation (optional)** = `95.0`. The **Distribution picker preview (PDF / PMF and CDF)** shows **Valid normal distribution · mean=58.4 · std=9.728 · truncated** with live PDF/PMF and CDF curves; invalid parameters or truncation bounds show `Distribution error: ...` and withhold the chart. Every built-in distribution family is available from **Distribution type**; discrete/categorical families use integer support or label categories and hide unsupported numeric truncation controls.
5. Inspect an operation node such as `festival_competing_bids`: choose **Node type** = **Operation (registered)**, inspect **Operation** and the mapped input node fields and **Rowwise (evaluate once per observation)** checkbox. To author from scratch use **Add node**, choose a node type, complete the type-specific fields (input values accept JSON/YAML scalars/lists/mappings; formulas use the variable picker/mapping; operations map inputs) and click **Save node**. **Delete node** removes the selected node, intentionally leaving dependent references invalid so the validation panel and graph can show actionable errors. Use **Undo** to restore a deleted node.

![Workbench Node editor for total\_profit with expression variable picker and Formula valid feedback](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-node-editor-step-15.png>)

*Figure 15.8 — The **Node editor** for output `total_profit`: expression `cart_operating_profit + festival_profit`, clickable variable picker, optional variable mapping, rowwise checkbox and inline **Formula valid** feedback.*

![Workbench Distribution picker and live PDF/CDF preview for truncated normal demand](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-distribution-preview-step-15.png>)

*Figure 15.9 — Selecting `daily_demand_base` shows registry-fed parameters, truncation bounds `[25, 95]`, **Valid normal distribution** summary and live PDF/CDF preview without writing any files.*

![Workbench Node editor showing Formula error unknown\_variable for missing\_node](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-formula-error-step-15.png>)

*Figure 15.10 — Inline formula validation rejects an unknown variable before saving, naming the issue code, variable, position and node.*

![Workbench DAG preview with 31 nodes 35 edges legend and Download DAG SVG/PNG actions](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-dag-preview-step-15.png>)

*Figure 15.11 — The shared read-only DAG preview validates 31 nodes and 35 edges, highlights node kinds and errors with shapes/badges as well as colour, and offers **Download DAG SVG**/**Download DAG PNG**.*

### 6\. Fitting wizard and correlation matrix editor

1. Scroll to **Fitting wizard**. Under **Upload sample data (.csv/.tsv/.xlsx)** upload `examples/tutorials/coffee_cart/data/riverbend_demand_train_2024.csv`. The summary reads `Uploaded riverbend_demand_train_2024.csv · 313 rows ·    columns: date, normalized_cups`. The upload stays in memory and does not create a workspace file. Keep the default candidates `normal`, `lognormal`, `gamma`, `weibull`, `exponential`, **Fitting method** = **Maximum likelihood (MLE)**, **Seed** = `42` (or the model's record), **AD Monte Carlo samples** = `99` (or `0` for a faster fit), **Column (optional)** = `normalized_cups` and **New distribution node name** = `fitted_normal`. Click **Run fit**.
2. The ranked table shows **Fitted 5 candidate(s) to 313 observations · best: normal**, **Best fit: normal · AIC 2318.052 · BIC 2325.545**, and rows with parameters, AIC/BIC, KS/AD p-values and warnings. Click **Use normal fit** to create a distribution node in the current draft; it is saved only if you explicitly **Save model**. Invalid datasets, missing columns and failed candidates show notifications and inline status errors.
3. Scroll to **Correlation matrix editor**. **Existing correlation groups** shows `correlation[0]: daily_demand_base, rainy_days, spoilage_rate` with target correlations `-0.35`, `0.15`, `0.20`; click **Edit** to load it. The **Distribution nodes** selector, symmetric matrix (diagonal fixed at 1), **Apply correlation group**, **Remove correlation group** and **New correlation group** controls validate at least two distinct nodes, symmetry, unit diagonal, entries in `[-1, 1]` and positive semidefiniteness. The page reports **Valid correlation matrix · min eigenvalue 0.5216**, together with the warning that discrete `rainy_days` uses Iman-Conover rank adjustment and achieved Spearman correlations may differ due to ties. The live **Target Spearman correlation heatmap** mirrors the matrix. Invalid edits show `Error: ...` and disable apply; **Apply correlation group** records an undoable structural edit.

![Workbench Fitting wizard with Riverbend demand CSV ranked candidates and best normal fit](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-fitting-wizard-step-15.png>)

*Figure 15.12 — The fitting wizard reads the 313-row Riverbend training fixture in memory, ranks five candidates and chooses `normal` as best by AIC/BIC; **Use normal fit** creates the distribution node.*

![Workbench Correlation matrix editor with Riverbend group validation warning and heatmap](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-correlation-editor-step-15.png>)

*Figure 15.13 — The correlation editor validates the three-node Riverbend group (minimum eigenvalue 0.5216), explains the discrete-marginal Iman-Conover warning and draws the target Spearman heatmap.*

### 7\. Save, open, duplicate, export YAML and path confinement errors

1. Use **Save path (workspace-relative)** + **Save model** to write an explicit workspace copy, or **Duplicate to path** + **Duplicate model** to copy it (for example `riverbend_coffee-copy.yaml`). **Export YAML** downloads the current draft in canonical YAML without writing a file. If a file exists, **Overwrite existing target file** must be checked; otherwise the save/duplicate action is refused.
2. Open an existing workspace model with **Model path** + **Open model** (or click a **Recent models** entry). A missing/invalid YAML shows a **Validation error**/issue list; an invalid model still displays the DAG and validation errors but the Run page blocks execution.
3. Test workspace confinement: enter `../outside.yaml` in **Model path** and click **Open model**. Nothing outside the workspace is read or written; a red notification appears: `Error: Unsafe path '../outside.yaml': '..' traversal components are not allowed.` The same confinement applies to absolute paths, `file://`/`http://` URLs, control characters, escaping symlinks and unexpected model suffixes. Keep paths workspace-relative.

![Workbench path confinement error for ../outside.yaml model path](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-path-confinement-error-step-15.png>)

*Figure 15.14 — Opening `../outside.yaml` is rejected before I/O with an explicit workspace-confinement error; the model editor remains unchanged.*

### 8\. Run page: model defaults, workers, progress and cancellation

1. With the final model open, click **Run** in the left navigation. Because the model is open/saved, the controls prefill from its settings: **Model path** = `examples/models/riverbend_coffee.yaml`, **Seed** = `42`, **Simulations** = `4096`, **Sampler** = **Latin Hypercube** (the UI label maps to `latin_hypercube`), **Chunk size** = `100` default and **Workers** = `1` default. Set **Output directory** = `runs/final`, **Chunk size** = `256` and **Workers** = `2`; leave **Outputs (optional)** empty to summarize all five outputs. The helper text explains that smaller chunks give more frequent progress updates and that workers run independent chunks while preserving the deterministic result checksum.
2. First observe progress/cancellation safely: set **Output directory** = `runs/cancelled-progress`, **Simulations** = `20000`, **Chunk size** = `100` and click **Run simulation**. The button disables, **Cancel simulation** enables, and the live status (polite `aria-live`) reports stage, completed/ total observations, percentage and chunk message (for example `Running · 2000/20000 observations · 10% · Running 2000/20000 observations...`). Click **Cancel simulation**; the next chunk boundary stops the engine with `Simulation cancelled · Simulation cancelled after ... observations.`, a warning notification appears, no manifest is written for the cancelled run, and **Run simulation** is re-enabled.
3. Restore the final settings (**Output directory** = `runs/final`, **Seed** = `42`, **Simulations** = `4096`, **Sampler** = **Latin Hypercube**, **Chunk size** = `256`, **Workers** = `2`) and click **Run simulation**. Wait for `Completed · 4096/4096 observations · 100% · Simulation completed.` The result cards show **Result checksum** = `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` (Linux reference; compare same-platform), **Simulations** = `4096`, **Sampling** = `latin_hypercube`, output directory `runs/final`, model hash `1aa852e4...ba7`, `seed 42 · workers 2`, and a **Summary** table. The saved directory contains `manifest.json`, `results.json`, `summary.csv`, `samples.csv` and `all_samples.csv` inside the workspace.
4. Invalid models are blocked before the worker starts: the validation panel shows errors and a notification says **Cannot run an invalid model. Fix the validation errors first.** Invalid `workers`/chunk/simulations values show errors instead of launching. Click **Open results dashboard** to continue.

![Workbench Run page prefilled with Riverbend model seed 42 nsim 4096 Latin Hypercube chunk 256 workers 2](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-run-controls-step-15.png>)

*Figure 15.15 — The Run page prefills model defaults; set `runs/final`, chunk `256` and **Workers** `2` for the final deterministic run.*

![Workbench Run simulation in progress showing 2000 of 20000 observations with Cancel simulation enabled](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-run-progress-step-15.png>)

*Figure 15.16 — A running simulation shows chunk-level progress and enables **Cancel simulation**; the event loop remains responsive while the worker runs.*

![Workbench Run simulation cancelled at a chunk boundary with warning status](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-run-cancelled-step-15.png>)

*Figure 15.17 — Cancelling stops at the next chunk boundary, reports the completed/total observations and writes no run manifest.*

![Workbench Run page completed result checksum model hash workers and summary table](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-run-result-step-15.png>)

*Figure 15.18 — The completed Riverbend run displays the exact result checksum, `4096` simulations, `latin_hypercube`, model hash, `seed 42 · workers 2` and summary table; these values match the Python/CLI run on the same platform.*

### 9\. Results dashboard: saved-run reopen, analysis and CSV/PNG exports

1. On **Results** the **Saved runs** card lists workspace manifests discovered under `runs/`, `exports/` and similar workspace directories. Enter `runs/final` in **Run directory (workspace-relative)** and click **Open saved run** (or click the `runs/final` entry in the list). The status reads **Opened saved run: runs/final**, the dashboard restores the summary, model hash and result checksum without re-running or rewriting the manifest, and the **Model version**/path line confirms `examples/models/riverbend_coffee.yaml`.
2. In **Dashboard controls**, select **Output** = `total_profit`, **Distribution chart** = `Exceedance (CCDF)`, enter **Exceedance threshold (optional)** = `2000`, and **Stoplight thresholds (comma-separated, optional)** = `0, 2000`. The status changes to **Dashboard ready.** and the view updates off the event loop. Confirm:
3. **Summary statistics with uncertainty diagnostics**: `total_profit` mean `2060.409...`, P05 `-156.916...`, P95 `3887.059...`, **Converged** `true`;
4. **Convergence view**: `Convergence for total_profit: converged=Yes ·      ESS=3832 · relative CI half-width=0.03246 · tolerance=0.1` with the running-mean and batch-means chart;
5. **Distribution charts**: caption `exceedance chart for total_profit      (threshold 2000)` and chart annotation `P(X > 2000) = 0.5325`;
6. **Risk metrics and stoplight**: the dashboard uses `risk_tail="upper"` by default, so `total_profit` shows upper-tail VaR `3887.059...`; with thresholds `0, 2000` the stoplight table shows `Green` below 0 (`0.06665`), `Yellow` from 0 to 2000 (`0.40088`) and `Red` above 2000 (`0.53247`). Lower-tail VaR/CVaR and stoplight bands from chapter 8 are available through the Python/CLI `tail="lower"` hybrid path (`G6`/CLI);
7. **Sensitivity drivers and tornado**: `daily_demand_base` leads with Spearman `0.472`, `festival_num_competitors` `-0.270`, `rainy_days` `-0.248`, `variable_cost_per_cup` `-0.157`, `festival_delivery_cost` `-0.094`, `spoilage_rate` `-0.023`; the tornado rows show low/high outputs and swings (for example `daily_demand_base` low `717.99`, high `2722.10`, swing `2004.11`). Global Sobol indices remain a CLI/Python hybrid (`G6`) because they require extra model evaluations.
8. **Download summary CSV** downloads `dashboard-summary.csv`; **Download chart PNG** downloads `exceedance-total_profit.png` (the chart filename pattern is `<kind>-<node>.png`). Enter **Dashboard export directory** (default `runs/final/dashboard-export`) and click **Export dashboard CSV/PNG**; the status reports `Exported 6 dashboard files to runs/final/dashboard-export` and lists `dashboard-summary.csv`, `dashboard-risk-metrics.csv`, `dashboard-stoplight.csv`, `dashboard-sensitivity.csv`, `dashboard-tornado.csv` and `dashboard-exceedance-total_profit.png` with sizes. All paths stay inside the workspace.
9. Scroll to **Scenario comparison**. The **Scenario model path** defaults to the model linked to the saved run (`examples/models/riverbend_coffee.yaml` when you opened that path). Click **Run scenario comparison**; it uses the run's seed/`nsim`/sampler and, after a few seconds, reports **Compared 5 scenario(s).** with a table covering `base`, `second_cart`, `festival_low_quote`, `festival_premium_quote` and `rainy_season` across the five outputs, plus **Scenario comparison — mean output** bars. The base `total_profit` mean agrees with `2060.41`, `second_cart` with `-411.13` and `festival_low_quote` with `2472.10` from chapter 10. Parameter sweeps stay a Python/CLI hybrid (`G3`); the linked model must exist in the workspace and match the saved run's model hash.

![Workbench Results page with saved run reopened dashboard controls and model hash/result checksum](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-saved-run-reopen-step-15.png>)

*Figure 15.19 — Opening `runs/final` from **Saved runs** restores the saved run and dashboard without re-running the simulation; the status and model version/checksum remain visible.*

![Workbench Results dashboard summary table convergence chart and exceedance distribution chart](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-results-dashboard-step-15.png>)

*Figure 15.20 — With **Output** = `total_profit`, **Distribution chart** = **Exceedance (CCDF)** and threshold `2000`, the dashboard shows summary statistics, convergence diagnostics and the exceedance chart annotated `P(X > 2000) = 0.5325`.*

![Workbench convergence view for total\_profit showing converged Yes ESS 3832 and running-mean chart](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-convergence-step-15.png>)

*Figure 15.21 — The convergence view reports `converged=Yes`, ESS `3832` and relative CI half-width `0.03246`, with running-mean and batch-means series.*

![Workbench exceedance chart for total\_profit with threshold 2000 and risk metrics panel](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-distribution-chart-step-15.png>)

*Figure 15.22 — The selected distribution chart matches the chapter 12 exceedance curve and sits above the risk/stoplight tables.*

![Workbench risk metrics and stoplight tables for thresholds 0 and 2000](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-risk-stoplight-step-15.png>)

*Figure 15.23 — The risk/stoplight section shows upper-tail metrics and Green/Yellow/Red bands for thresholds `0` and `2000`; the `total_profit` sensitivity table follows below.*

![Workbench sensitivity drivers and tornado tables showing daily\_demand\_base leading driver](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-sensitivity-tornado-step-15.png>)

*Figure 15.24 — Local sensitivity drivers and tornado rows for `total_profit`, led by demand, competitor count and rainy days.*

![Workbench tornado chart for total\_profit with scenario comparison panel below](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-tornado-step-15.png>)

*Figure 15.25 — The tornado chart plots low/high quantile outputs for each factor; the Scenario comparison card is immediately below it.*

![Workbench dashboard export result listing six CSV/PNG files in runs/final/dashboard-export](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-dashboard-export-step-15.png>)

*Figure 15.26 — **Export dashboard CSV/PNG** writes six files inside the workspace export directory and lists them with sizes; individual CSV/PNG download buttons remain available.*

![Workbench scenario comparison showing five declared scenarios table and mean output chart](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-scenario-comparison-step-15.png>)

*Figure 15.27 — **Run scenario comparison** reports **Compared 5 scenario(s).** with the declared-scenario table and mean-output chart.*

### 10\. Report export dialog: HTML/PDF/DOCX, branding, template, audience, progress, errors and links

1. From **Dashboard controls** (or the **Export** page after opening a run), click **Export report**. The **Export Quarto report** dialog shows the source line `Source model: examples/models/riverbend_coffee.yaml · seed 42 ·    nsim 4096 · latin_hypercube` and the controls **Report output directory**, **Report template** (**Consulting report** or **Academic manuscript**), **Report audience** (**Consulting**, **Technical** or **Academic**), **Branding preset** (**Model metadata and report settings**, **Consulting (red and slate)**, **Corporate (blue and teal)**, **Academic (slate and violet)**), **Brand YAML file (optional, workspace-relative)**, **Quarto executable (optional)**, formats **HTML**, **PDF**, **DOCX**, **Overwrite existing report directory**, **Keep Quarto source files**, **Render report** and **Close**.
2. Set **Report output directory** = `exports/ui-report`, keep **Consulting report**/**Consulting**, keep the default branding preset (or use the Riverbend brand file `examples/tutorials/coffee_cart/branding/riverbend-brand.yml`), check **PDF** and **DOCX** in addition to **HTML**, and optionally check **Keep Quarto source files**. Click **Render report**. The progress bar and polite status label report stages such as preparing/building the bundle, rendering each format and publishing; the button disables while rendering.
3. Test the error state first: set **Quarto executable (optional)** to `missing-quarto-cli` and click **Render report**. The dialog reports **Report export failed: The 'quarto' CLI was not found (missing-quarto-cli).** with installation guidance and writes no partial report directory. Clear the field and render again with Quarto (and Typst for PDF) installed. On success the status reads `Report ready · docx, html, pdf · exports/ui-report`, the dialog lists **Generated report files** links for `report.docx`, `report.html` and `report.pdf` with sizes and workspace-relative paths, and shows `Report bundle: exports/ui-report/report.json`. The bundle records the run manifest/model hash/result checksum and Model structure DAG assets. Report links are single-use; re-render to regenerate links after opening them. Executable academic mode, CSL, custom section lists and custom template directories remain CLI/Python hybrid options (`G11`).

![Workbench Export Quarto report dialog with consulting template branding file HTML PDF DOCX and progress controls](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-report-dialog-step-15.png>)

*Figure 15.28 — The report dialog is populated for a branded Riverbend consulting report with HTML, PDF and DOCX formats and Quarto source kept.*

![Workbench report export missing Quarto error with actionable installation guidance](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-report-error-step-15.png>)

*Figure 15.29 — A missing Quarto executable produces an actionable error and writes no partial report.*

![Workbench report ready state with HTML PDF DOCX generated file links and report bundle path](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-report-ready-step-15.png>)

*Figure 15.30 — After a successful render the dialog lists all three generated files with sizes, workspace-relative paths and the report bundle `report.json`.*

### 11\. Reproducibility package export, access and replay checks

1. Click **Export** in the left navigation. The **Export reproducibility package** page has **Model path**, **Archive path**, **Include Quarto report**, **Overwrite existing archive**, **Export package** and a result card. Enter **Model path** = `examples/models/riverbend_coffee.yaml`, **Archive path** = `exports/riverbend-step-15.zip`, leave **Include Quarto report** unchecked for a fast package (check it when Quarto/Typst are available and you want the report embedded), and click **Export package**. The card shows the archive path, `31 files · format zip` and any warnings (for example skipped secret-looking or oversized input copies). Existing archives are protected unless **Overwrite existing archive** is checked.
2. The archive is written only inside the workspace. Access its contents as a normal ZIP file (`unzip -l exports/riverbend-step-15.zip` or Python `zipfile`), extract it to a fresh directory, inspect `README.md`, `package-manifest.json`, `checksums.sha256`, `CITATION.cff`, `CITATION.bib`, `citations.json`, `model/model.yaml`, `manifest/run-manifest.json` and `results/`, and run the checksum/replay commands from the CLI section: `sha256sum -c checksums.sha256` and `skrisk replay .../manifest/run-manifest.json`. The package report is not rendered when **Include Quarto report** is unchecked; the committed full package in chapter 14 shows the report-included layout. The Workbench does not embed extract/verify/replay buttons; those verification steps are the documented CLI/Python hybrid (`G10`/`G15`).

![Workbench Export page after packaging Riverbend Coffee model showing archive path 31 files format zip](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-export-package-step-15.png>)

*Figure 15.31 — The fast Workbench package contains `31 files` in `zip` format; the Export page also exposes the shared **Export report** dialog.*

### 12\. Accessibility, keyboard navigation and native-window verification

- Reload any page, press **Tab** once and confirm **Skip to main content** appears and receives focus; press **Enter** to jump to the main region. Continue tabbing: navigation, buttons, inputs, selects, checkboxes, dark-mode toggle, DAG nodes and DAG download actions are reachable, and the focused control shows a visible focus outline.
- On **Model**, focus a DAG node and press **Enter/Space** to select it; perform a structural edit (for example delete then undo a node) to confirm **Undo**/**Redo**, **Ctrl+Z** and **Ctrl+Shift+Z** restore the model and graph state. Navigate with an unsaved edit to confirm the **Unsaved changes** dialog has **Cancel** and **Discard changes** actions.
- On **Run**, start a short run and observe the progress label live-region announcement; on **Results** and the report dialog confirm status labels and error messages combine text/icon with colour. The stylesheet includes focus-visible outlines, `prefers-reduced-motion` support and WCAG AA contrast; the logo keeps its aspect ratio and `scikit-risk logo` alt text.
- Native-window check on a workstation with `pywebview` installed: run `uv run skrisk ui --native --window-size 1280x800`; confirm the desktop window opens the same localhost UI, all controls/workspace confinement work, and closing the window shuts down the server. Without `pywebview`, confirm the actionable install guidance; with `--host 0.0.0.0`, confirm native mode is refused because it requires a loopback host. In headless CI these launch paths are verified by CLI/service tests (parameter parsing, pywebview guidance, loopback/remote binding guards) rather than opening a desktop window.

### 13\. Local-first security model

- **Bind policy:** default `127.0.0.1`; non-loopback hosts require explicit `--allow-remote` and print a warning; native mode requires loopback. There is **no authentication**; treat the port as a local trusted-user service and never expose it on a public interface.
- **Workspace confinement:** every model path, upload target, saved run, report directory, dashboard export directory, brand file and archive path is resolved by the shared service layer inside `--workspace`. Traversal (`..`), URLs, control characters, escaping symlinks, wrong suffixes and oversized files are rejected before I/O.
- **Explicit writes:** opening, importing, validating, exporting YAML (download) and template **Use template** do not write model files; only explicit **Save model**, **Duplicate model**, template **Open project**, completed runs, report render, dashboard export and package export write inside the workspace. Uploads stay in memory until saved.
- **Local data and links:** no telemetry, cloud storage or external service calls; only local Quarto/Typst CLIs for reports. Report download links are unguessable single-use routes, NiceGUI state lives under `.nicegui/`, and generated `runs/`, `exports/`, `out/` and local scenario copies are ignored by git.
- **Secrets:** keep credentials, tokens and personal data out of metadata, seeds, brand files, filenames and uploaded YAML; manifests/packages sanitize commands and skip secret-looking input copies, but they are not encryption.

### 14\. Manual UI checklist

Use this checklist after any UI or service change; automated NiceGUI user and browser E2E tests cover the same paths where possible (unit/CLI tests cover native option parsing, binding guards and pywebview guidance).

| Area | Action | Expected result / pass criterion |
| --- | --- | --- |
| Launch | `uv run skrisk ui --no-show --port <free>` | Server starts on `127.0.0.1`, index title contains `scikit-risk`/`Monte Carlo workbench`; Ctrl+C exits cleanly. |
| Launch | `skrisk ui --host 0.0.0.0` | Refused with exit/usage error and guidance to add `--allow-remote`; no server binds. |
| Launch | `skrisk ui --host 0.0.0.0 --allow-remote` | Starts only with explicit opt-in and prints a no-authentication warning. |
| Launch | `skrisk ui --workspace DIR` | Workspace card shows resolved `DIR`; all relative paths resolve inside it. |
| Native | `skrisk ui --native --window-size 1280x800` without/with pywebview | Missing pywebview shows actionable guidance; with pywebview opens same UI in a loopback native window; bad size rejected; remote host refused. |
| Shell | Tab from page start | **Skip to main content** is first focus target; Enter moves to main content. |
| Shell | Focus controls/buttons | Visible focus outline; labels/accessible names on inputs, uploads and **Toggle dark mode**; logo alt/aspect ratio retained. |
| Shell | Toggle dark mode and navigate all pages | Theme switches; each nav button highlights active page and shows matching heading; footer states local-first default. |
| Home | Clean workspace | Shows **Workspace**, **No model opened**, **No run yet**, workflow shortcuts. |
| Home | After a run | Shows current model title and latest result checksum; shortcuts navigate to Model/Run/Results/Export. |
| Model files | Open valid `examples/models/riverbend_coffee.yaml` | **Valid model**, model hash `1aa852...ba7`, 31 nodes/35 edges, five outputs, recent entry added. |
| Model files | Open invalid YAML / invalid parameter model | Validation error panel with issue code/node/path; notification; Run blocked. |
| Model files | Open `../outside.yaml` | Red error: unsafe path traversal not allowed; no external file read/write. |
| Model files | Validate button | Refreshes validation panel for current path/draft; safe path errors shown. |
| Model files | Template **Open project** / **Use template** | Open project writes `projects/<key>.yaml` and opens/prefills Run; Use template creates unsaved draft, no write. |
| Model files | Upload valid/invalid `.yaml` | Valid imported as unsaved draft (no file written); invalid shows error/validation; wrong suffix/oversize rejected. |
| Metadata | Edit fields then navigate away | **Unsaved changes** badge and confirmation dialog; Cancel keeps edits, Discard reverts/leaves. |
| Metadata | Edit title/organization/prepared-for/units + **Save model** | Fields persist in YAML/report bundle; units table shown in reports; explicit save honors overwrite checkbox. |
| Metadata | **Duplicate model** / **Export YAML** / **Discard changes** | Duplicate writes workspace copy; Export YAML downloads without writing; Discard restores persisted draft. |
| Model settings | Inspect/edit seed/nsim/sampler | Riverbend shows `42`/`4096`/Latin Hypercube; empty/non-positive/unknown validation errors; saved defaults prefill Run. |
| Scenarios | Select Edit on `festival_low_quote`; New/Save/Delete | Five declared scenarios listed; override mappings display; invalid name/JSON/unknown node produces inline errors/notification; valid changes mark dirty and undoable. |
| Structure | Select `total_profit` output node | Node form shows expression, variable picker, mapping, rowwise checkbox, **Formula valid**; clicking variable inserts name. |
| Structure | Enter unknown variable / syntax / unsafe formula / cycle | Inline **Formula error \[code\]** appears before save; Save marks model **Invalid model** and DAG node/edge error; fixing recovers. |
| Structure | Select `daily_demand_base` distribution | Type normal, mu/sigma, truncation `[25, 95]`, valid preview PDF/CDF; invalid params/truncation show **Distribution error** and hide chart. |
| Structure | Add/rename/delete input/distribution/formula/operation/output nodes | Forms validate required fields/dependencies/operation mappings; Delete leaves dependents visibly invalid; Save node updates DAG/validation. |
| Structure | Undo/Redo buttons and Ctrl+Z/Ctrl+Shift+Z/Ctrl+Y | Structural snapshots restore model/DAG/validation; history status updates; shortcuts ignored while typing in inputs. |
| DAG preview | Click/focus node, inspect legend/edges | Node selects into editor; 31 nodes/35 edges summary; badges/shapes use text/shape not colour alone; **Download DAG SVG/PNG** downloads assets. |
| Fitting | Upload Riverbend training CSV; Run fit | Summary 313 rows/columns; 5 ranked candidates, best normal AIC 2318.052/BIC 2325.545; **Use normal fit** creates node; no upload file written; invalid upload shows error. |
| Correlations | Edit existing group; invalid matrix; Apply/Remove/New | Existing group loads with matrix/heatmap; invalid membership/duplicate/asymmetry/range/PSD shows errors and disables apply; valid shows min eigenvalue and Iman-Conover warning; save/remove undoable. |
| Run | Open saved model then navigate Run | Model path/seed/nsim/sampler prefilled from model; overrides possible; output/chunk/workers fields labelled. |
| Run | Run invalid model or bad workers/chunk/nsim | Validation panel + notification **Cannot run an invalid model**; bad positive-integer/numeric input errors; no worker launch. |
| Run | Start slow run and Cancel simulation | Live progress text/bar/aria-live updates, Cancel enables; cancellation stops at next chunk, warning status/notification, no manifest, Run re-enables. |
| Run | Run final model `runs/final`, seed 42, 4096 LHS, chunk 256, workers 2 | Completed 4096/4096; checksum/model hash/workers/summary match Python/CLI same-platform; manifest/results/summary/samples/all\_samples files exist. |
| Results | Open saved run `runs/final` | Status **Opened saved run: runs/final**; summary/model hash/checksum restored without rerun or manifest modification. |
| Results | Set `total_profit`, Exceedance (CCDF), threshold 2000, stoplights `0, 2000` | Caption `exceedance chart for total_profit (threshold 2000)`; annotation `P(X > 2000) = 0.5325`; convergence converged Yes ESS 3832; risk/stoplight thresholds `0, 2000` bands shown. |
| Results | Inspect sensitivity/tornado/scenario comparison | Daily demand leads local/tornado rankings; **Run scenario comparison** reports **Compared 5 scenario(s).** with table/chart; bad linked model path/hash shows an error notification. |
| Results | Download summary CSV/chart PNG; Export dashboard CSV/PNG | Downloads produce valid CSV/PNG; export writes six named files inside chosen workspace directory and lists sizes/status. |
| Report dialog | Open from Results with no run (Export page) | Error notification asks to run/open a saved run first; dialog does not open without a run. |
| Report dialog | Clear all formats / render | Error **Select at least one report format**; status/error shown; no partial output. |
| Report dialog | Missing Quarto path / valid Quarto + Typst | Missing executable shows actionable **Report export failed** guidance, no partial directory; valid render shows progress stages and **Report ready** links for HTML/PDF/DOCX + `report.json`; overwrite/keep-source/paths respected. |
| Export page | Export fast package `exports/riverbend-step-15.zip` | Card shows archive path, 31 files, format zip; overwrite unchecked protects existing archive; unsafe archive model path rejected; include-report missing Quarto shows error. |
| Export page | Extract/verify/replay archive via CLI/Python | `verify_reproducibility_package` valid, checksums pass, extracted manifest replays verified with matching model hash/result checksum same-platform. |
| Security | Try URLs/control chars/traversal/escaping symlink in model/save/duplicate/report/dashboard/export/brand paths | Every entry rejects with error notification; nothing created outside workspace; reports/archives stay inside workspace. |
| Security | Inspect app/network | Default localhost bind; no auth; no telemetry/external calls; local Quarto/Typst only when rendering reports; single-use report link routes. |

### 15\. Home after the workflow

Return to **Home** after the run: the current model card shows **Riverbend Coffee: second cart and festival contract** and the latest run card shows the result checksum, confirming that state is shared across pages inside the local session.

![Workbench Home page after the Riverbend run showing current model and latest result checksum](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-home-after-run-step-15.png>)

*Figure 15.32 — Home after opening the model, running it and reopening the saved run: current model title and latest result checksum are visible above the workflow shortcuts.*

## Run it and interpret the result

Apply the final `seed=42`, `nsim=4096`, Latin Hypercube configuration and compare every path:

| Path | Model identity / graph | Result identity | Notes |
| --- | --- | --- | --- |
| Python `reference_model.py` | 31 nodes, 35 edges, valid; hash `1aa852e4...ba7` | `ea12d60f...27fb` on Linux reference | Canonical model hash is portable; compare checksum same-platform |
| YAML `examples/models/riverbend_coffee.yaml` / `step-11-yaml-cli.yaml` | Byte-identical YAML, same hash | Same as Python on same platform | `validate`, `run`, `replay` agree |
| CLI `skrisk run ... --seed 42 --nsim 4096 --sampler latin_hypercube --chunk-size 256 --workers 2 --json` | Same hash | Same checksum on same platform | Manifest records chunk/workers; workers/chunk do not change checksum |
| Workbench **Run** page with same settings | Model hash card `1aa852e4...ba7`, `workers 2` | Result checksum card `ea12d60f...27fb` (Linux reference) | `runs/final/manifest.json` matches Python `verify_result_against_manifest` |
| Workbench **Export** package + CLI/Python replay | Package model `model/model.yaml` same hash | Extracted manifest replay matches recorded/same-platform checksum | Fast package 31 members; strict environment depends on recorded environment |

Key Riverbend results to expect in the Workbench and reports:

| Metric | Expected value | Where to see it |
| --- | --- | --- |
| Nodes / edges / validation | 31 / 35 / valid, 0 errors, 0 warnings | Model details, validation panel, DAG preview |
| Model hash | `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7` | Model details, Run result, Results dashboard, report/package |
| Result checksum (seed 42, LHS, `nsim=4096`, Linux reference) | `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` | Run result, Results dashboard, manifest, package |
| Total profit mean / P05 / P95 | `2060.41` / `-156.92` / `3887.06` | Results summary, Python/CLI |
| Probability of profit / target \> 2000 | `0.9333` / `0.5325` | Summary/risk/stoplight, exceedance annotation |
| Convergence for `total_profit` | converged Yes, ESS `3832`, relative CI half-width `0.03246` | Results convergence view |
| Upper-tail VaR/CVaR at 95% | `3887.06` / `4077.57` | Results risk table (`risk_tail="upper"` default) |
| Stoplight thresholds `0, 2000` (upper tail) | Green `6.665%`, Yellow `40.088%`, Red `53.247%` | Results stoplight table; lower-tail bands are chapter 8/CLI `tail="lower"` |
| Fast package | 31 files, format zip, `valid=True` | Export card, CLI/Python verification, extracted replay |
| Report outputs | `report.html`, `report.pdf`, `report.docx`, `report.json` + source | Report dialog links, `exports/ui-report/`, CLI/Python report bundle |

### Interpretation checklist

- Verify the model hash in the Workbench details card matches the canonical YAML/Python hash before trusting any run result; the metadata/report/settings fields affect the model hash even though they do not change the graph.
- Compare the Workbench result checksum with a same-platform Python/CLI run and replay; do not expect a hard-coded Linux checksum to match across different operating systems/BLAS stacks. Chunk/worker changes must preserve the checksum; seed/`nsim`/sampler/model changes must not.
- Check the saved run directory contains `manifest.json`, `results.json`, `summary.csv`, `samples.csv` and `all_samples.csv`, and that reopening it on Results does not modify the manifest or rerun the simulation.
- Read the dashboard's default upper-tail risk/stoplight tables carefully and distinguish them from the lower-tail VaR/CVaR/stoplight numbers in chapter 8; use the CLI/Python `tail="lower"` path when your decision question is about the left tail.
- Confirm CSV/PNG downloads and dashboard export files match the selected output/chart/thresholds and that all paths remain inside the workspace.
- Inspect the report dialog's generated links, report bundle and model structure assets; rerender to refresh single-use links instead of bookmarking them.
- Verify the exported package with `verify_reproducibility_package`, extract it to a fresh directory, run `sha256sum -c checksums.sha256` and replay the manifest; treat advanced package options/strict-environment audits as CLI/Python handoffs (`G10`/`G15`).
- Complete keyboard, focus, live-region, contrast and workspace-confinement checks from the manual UI checklist; do not expose the no-auth server beyond localhost without explicit `--allow-remote` on a trusted network.

## Checkpoint

**Python checkpoint**: [`step-14-reproducibility.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-14-reproducibility.py>) (reuses chapter 11 model; verifies manifest/replay and package workflow)  
**Portable model YAML**: [`step-11-yaml-cli.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-11-yaml-cli.yaml>)  
**Reference definition and gallery copy**: [`reference_model.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reference_model.py>) · [`examples/models/riverbend_coffee.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/models/riverbend_coffee.yaml>)  
**Report / package artifacts**: [reports](<https://github.com/qu4nt/scikit-risk/tree/main/examples/tutorials/coffee_cart/reports>) · [committed reproducibility package](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/reproducibility/riverbend-coffee-reproducibility.zip>)  
**Workbench**: [Home](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-home-step-15.png>) · [template gallery](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-template-gallery-step-15.png>) · [final model](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-model-workspace-step-15.png>) · [DAG preview](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-dag-preview-step-15.png>) · [run result](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-run-result-step-15.png>) · [dashboard](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-results-dashboard-step-15.png>) · [report ready](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-report-ready-step-15.png>) · [package export](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-export-package-step-15.png>)  
**DAG assets**: [final SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli-diff.svg>)

| Check | Expected value |
| --- | --- |
| Model DAG / validation | 31 nodes · 35 edges · 0 errors · 0 warnings |
| Model hash | `1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7` |
| Result checksum (seed 42, LHS, `nsim=4096`, Linux reference) | `ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb` |
| Workbench manifest vs Python | Same model hash; same result checksum on same platform; `verify_result_against_manifest` verified |
| Workbench report | HTML/PDF/DOCX + `report.json`, generated links, progress/error states, branding/template/audience |
| Workbench package | 31 files fast zip (no report), path-confined, `verify_reproducibility_package` valid, extracted replay verified |
| Accessibility / native / security | Skip link/focus/labels/live regions/contrast checked; native options/pywebview guidance/loopback verified; traversal/URLs/control chars/escaping paths rejected; localhost/no-auth documented |
| Manual checklist | Every page/control/error state checked |

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/reference_model.py --check
uv run python examples/tutorials/coffee_cart/checkpoints/step-14-reproducibility.py
uv run python scripts/generate_tutorial_artifacts.py --check
uv run pytest tests/tutorials -q
uv run pytest tests/ui/test_ui_tutorial_walkthrough.py -q
uv run pytest tests/e2e/test_riverbend_tutorial_e2e.py -q
```

```
Model hash: 1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7
Result checksum: ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb
Workbench package: 31 files · format zip · valid=True · replay verified=True
Manual UI checklist: complete
```

> [!NOTE]
>
> **Checksums and platforms**
>
> The model hash is canonical and portable. The result checksum shown for Workbench/Python/CLI is the Linux reference value; on another platform compare the Workbench manifest, CLI replay and Python run on that platform and record any environment/checksum difference rather than editing a manifest. Archive file hashes and report sizes are artifact-specific.

## Common pitfalls

Common misinterpretations and recovery:

- **Browser tab does not open or port 8080 is busy.** Use `--no-show` headless and `--port <free>`; open the printed localhost URL manually. Stop the server with `Ctrl+C`; an old server on the port explains a stale page.
- **Native window launch fails.** `--native`/`--window-size` requires `pywebview` and a loopback host. Run `uv add pywebview`; do not combine native mode with `--host 0.0.0.0`. Closing the native window shuts down the local server.
- **`--host 0.0.0.0` is refused or warns about authentication.** That is the local-first guard: remote binding needs explicit `--allow-remote` and is only for trusted networks; the app has no login/authentication.
- **A model path fails with an unsafe-path error.** Enter a workspace-relative path (`examples/models/riverbend_coffee.yaml`), not `../`, an absolute path, URL, control-character path or symlink escaping the workspace. Paths are confined to `--workspace`.
- **Edits appear lost or a navigation dialog appears.** Metadata, settings, scenarios, node edits and uploads stay in memory until explicit **Save model**/**Duplicate model**/**Open project**; use **Discard changes** or **Cancel** deliberately. Reopening the persisted model reverts unsaved drafts.
- **Run uses a different model than the editor draft.** The Run page executes the persisted workspace path shown in **Model path**; save your edits first and check the model hash on the result card/manifest.
- **Changing chunk size or workers changes the checksum.** It should not: both are execution-design settings and preserve the deterministic checksum. Changing model/seed/`nsim`/sampler does change it; cross-platform last-bit differences can also change it—compare same-platform runs/model hash.
- **Scenario comparison errors about the linked model.** **Scenario model path** must point to a workspace model with the same model hash as the saved run; open the saved run and matching model (for example `examples/models/riverbend_coffee.yaml` or `projects/riverbend_coffee.yaml`). Advanced parameter sweeps are not a Workbench control (`G3`).
- **Running `Run simulation` on an invalid draft.** The validation gate blocks the run and shows errors in the panel; fix the formula/node/correlation and save before running. Cancelling a run stops at the chunk boundary and writes no manifest; run again for a saved artifact.
- **Report export fails or links stop working.** Install Quarto (and Typst or LaTeX for PDF) or set **Quarto executable**; missing tools write no partial directory and show install guidance. Report links are single-use—rerender to regenerate links. Advanced executable/CSL/custom templates remain CLI/Python (`G11`).
- **Package has fewer files than expected or replay reports a mismatch.** **Include Quarto report** is opt-in; a fast package has 31 members. Advanced archive formats/`--no-report`/lockfile/input options are CLI/Python (`G15`); Workbench has no verify/extract/replay button (`G10`). Verify with `verify_reproducibility_package`, extract and replay; never edit a manifest checksum. Strict-environment replay may fail on a different OS/lockfile; model hashes remain portable.
- **Dashboard risk shows positive VaR/upper-tail bands.** The dashboard defaults to `risk_tail="upper"` (Green below the lower threshold, Red above the upper threshold). For lower-tail VaR/CVaR and chapter 8 stoplight bands, use the Python/CLI `tail="lower"` path; global Sobol and calibration remain hybrid (`G6`/`G7`).
- **Results lists a report directory under Saved runs.** Saved-run discovery scans workspace `manifest.json` files, including report/package source copies; choose the intended run entry (`runs/final`) or type the run directory explicitly. Report/package paths remain confined to the workspace.
- **Secrets or external files in the workspace.** Never store credentials in metadata, seeds, brand files or filenames; secret-looking input files are skipped from packages, not encrypted. The Workbench is a local trusted-user tool, not a sandbox or multiuser server.

## Exercises and further reading

1. **Rebuild a small model through forms.** Click **Model → Starter model → Use template**, inspect the three nodes, add/rename a formula and an output with the variable picker, exercise a validation error and undo/redo, then save it as `projects/my-workbench-model.yaml` and run it. Confirm the checksum repeats with `chunk_size=32` and `workers=2`.
2. **Break and repair a correlation matrix.** In the correlation editor change one target correlation to an invalid/impossible combination, observe the error and disabled apply, then restore the Riverbend values and confirm the minimum eigenvalue/heatmap. Save the model and verify the hash is back to `1aa852...ba7` without saving accidental changes.
3. **Cancel, rerun and reopen.** Run Riverbend with a large `nsim` and small chunk, cancel mid-run, confirm no manifest appears, then run the final configuration to `runs/final`, reopen it on Results, export the dashboard CSV/PNG and compare the summary CSV with Python `result_dashboard_csv`.
4. **Report and package handover.** Render HTML/PDF/DOCX from the dialog with the Riverbend brand file, inspect the generated links and `report.json`, export the package without a report, then extract/verify/replay it with the CLI/Python commands and explain which steps were direct UI and which were hybrid.
5. **Accessibility and security audit.** Complete the manual UI checklist with keyboard only (Tab/Enter/Space, Undo/Redo shortcuts, skip link, focus outlines, live-region status), then test traversal/URL/symlink/oversize path errors and confirm nothing is written outside the workspace. If `pywebview` is available, repeat the workflow in `--native --window-size    1280x800` and verify loopback-only behavior.

Further reading:

- [Launch the local UI workbench](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>)
- [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>)
- [Tutorial capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>)
- [Reports, branding and academic mode](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/13-reporting.html>)
- [Reproducibility and package verification](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/14-reproducibility.html>)
- [ADR 0007: UI architecture](<https://qu4nt.github.io/scikit-risk/dev/adr/0007-ui-architecture.html>)
- [ADR 0008: DAG canvas spike](<https://qu4nt.github.io/scikit-risk/dev/adr/0008-dag-canvas-spike.html>)
- [Return to the tutorial overview](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/index.html>)
