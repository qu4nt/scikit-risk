# Riverbend Coffee: should we open a second cart?

This is the flagship progressive tutorial for scikit-risk. Instead of copying a finished model, you will start with a real decision, explain the theory at each step, and build the model one node at a time through Python, YAML/CLI and the NiceGUI Workbench.

> [!NOTE]
>
> **Curriculum status**
>
> Chapters 0-15 and the appendix labs are now available: start with [Chapter 0: How to use this tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/00-how-to-use.html>), then build the deterministic baseline, distributions, capacity formulas, row-wise festival contract, correlated inputs, sampling/convergence workflow, fitted and calibrated demand distribution, lower-tail risk/stoplight analysis, sensitivity analysis, declared scenario/sweep comparison, portable YAML/CLI workflow, headless visualizations and exports, branded Quarto reports, a verified reproducibility package and the complete local-first Workbench walkthrough using the links in the roadmap below. The linked [appendices and labs](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/index.html>) complete coverage of every distribution, safe expression and operation, custom extensions, the CLI cookbook and legacy `RiskProject` migration. Each chapter links its standalone Python/YAML checkpoints, DAG diagrams, charts, reports or package artifacts and Workbench screenshots plus verification commands. All chapters and appendix labs link their checkpoints, DAG assets, charts, reports, packages and verification commands.

## The problem statement

Riverbend Coffee operates one successful coffee cart near the riverwalk. Maya, the owner, is evaluating two linked opportunities:

1. **Open a second cart** near the new transit stop. A second cart requires a significant upfront investment, additional daily fixed costs and enough capacity to serve demand without long queues.
2. **Bid for a seasonal festival catering contract.** The contract would add revenue and visibility, but the guild chooses the lowest valid quote among several competing vendors. Preparing a quote has a cost, and winning changes staffing and ingredient demand.

Maya has 24 months of daily sales records (a synthetic teaching dataset included with the tutorial) containing weekday/weekend demand, weather, temperature, cups sold and catering requests. She does not need a single "most likely" profit forecast: she needs to understand the range of outcomes, the chance of losing money, what drives the downside and whether the second cart is worth the risk.

The central question is:

> **Should Riverbend Coffee open a second cart, and what festival quote gives a defensible risk–return trade-off?**

### What the model will answer

- What are expected monthly profit, median profit and the probability of a loss for the current cart and the proposed second cart?
- How much do demand variability, weather, ingredient costs, spoilage and festival competition affect the result?
- Which uncertainties matter most for profit, both locally and globally?
- Are the demand/cost assumptions consistent with historical sales data, and how well does the model backtest?
- How do named pricing, capacity and bidding strategies compare, including tail risk and stoplight bands?
- How can the final analysis be reported to a lender/investor and reproduced exactly?

### Scope and boundaries

The model deliberately focuses on monthly operating profit and the festival contract. It does not include taxes, external equity financing, detailed staff scheduling or long-term brand effects; those are listed as explicit limitations in reports. Every model assumption is stated in prose and carried into metadata so the report and manifest can explain it later.

## Audience and prerequisites

This tutorial is designed for:

- analysts, students, researchers and consultants who are new to Monte Carlo but comfortable with basic algebra and spreadsheets;
- Python learners who know variables, functions/expressions and running a script (the tutorial explains every modeling API it uses);
- readers who prefer to build visually in the Workbench—each chapter includes a graphical path as well as a code path.

No prior probability, simulation, Quarto or NiceGUI experience is assumed. Optional extras are introduced only when the chapter needs them.

| Need | Command |
| --- | --- |
| Core Python/CLI tutorials | `uv sync --locked` |
| Headless plots | `uv sync --locked --extra plot` |
| Workbench chapters | `uv sync --locked --extra ui` |
| Quarto reports | `uv sync --locked --extra report` plus Quarto/Typst on `PATH` |
| Executable academic mode (optional) | `uv sync --locked --extra report --extra execute` |
| Excel/Parquet data paths (optional) | `uv sync --locked --extra excel --extra parquet` |

## Learning outcomes

By the end of the full tutorial you will be able to:

- turn a business decision into an explicit DAG of inputs, distributions, formulas, operations and outputs;
- choose appropriate continuous, discrete, empirical or data-driven distributions, including truncation and validation;
- write safe expressions and use built-in/row-wise operations correctly;
- model dependence with a target Spearman correlation matrix and inspect achieved diagnostics;
- choose a sampling strategy, reason about Monte Carlo error and convergence, and verify chunk/parallel reproducibility;
- fit distributions to observed data and evaluate calibration/backtesting on held-out observations;
- quantify tail risk with VaR/CVaR, expected shortfall, exceedance probabilities and stoplight bands;
- rank drivers with local sensitivity, tornado views and global Sobol indices;
- compare named scenarios, weighted mixtures and parameter sweeps using common random numbers;
- persist, validate and run portable YAML models and the full CLI workflow;
- create headless visualizations, CSV/Parquet exports, professional reports with DAG diagrams and reproducibility packages;
- rebuild and verify the model through the local-first NiceGUI Workbench, including accessibility, native launch and workspace security boundaries;
- extend scikit-risk with custom operations/distributions and migrate a legacy `RiskProject` model.

## Notation and working conventions

| Convention | Value in this tutorial |
| --- | --- |
| Currency | US dollars (`USD`), reported with appropriate precision |
| Time basis | One month of operations = `open_days` selling days |
| Shared teaching seed | `42` unless a chapter compares seeds/samplers |
| Teaching simulation count | `nsim = 1_000`–`2_000` for quick checkpoints; final/report examples state their own `nsim` |
| Model graph names | `snake_case` node names matching Python, YAML and DAG labels |
| DAG previews | Full graph plus a diff highlighted against the previous checkpoint |
| Checkpoints | Standalone `.py` and portable `.yaml` files under `examples/tutorials/coffee_cart/checkpoints/` |
| Result claims | Fixed-seed deterministic checksums/invariants plus explained interpretation |

## Learning paths

Choose the route that matches how you like to learn; all routes reach the same model checkpoints.

- **Python-first:** read the theory, code the node changes, then use the Workbench path as a visual check.
- **Workbench-first:** build the graph and inspect the DAG/validation in the Workbench, then read the Python/YAML step to see what the interface is doing.
- **CLI/YAML-first:** edit portable YAML, use `skrisk validate/run/report/...` and inspect the DAG from the terminal; use Python for advanced extension analyses.
- **Classroom / self-study:** work part by part with the checkpoint verification commands and exercises; estimate about 6–7 hours for the full tutorial or roughly 3 hours for the core modeling path (chapters 0–8 plus the final report chapter).

## Chapter roadmap

Each chapter follows the shared [tutorial authoring guide](<https://qu4nt.github.io/scikit-risk/dev/tutorials/authoring-guide.html>) and adds one focused capability. Times are hands-on estimates for a reader typing and running the examples.

| Chapter | Title | Theory / focus | What you add / verify | Estimated time |
| ---: | --- | --- | --- | ---: |
| 0 | [How to use this tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/00-how-to-use.html>) | Model boundaries, assumptions, notation, reproducibility conventions | Setup, two tracks, checkpoint workflow, expected outputs; understand the final DAG | 10 min |
| 1 | [The problem and the deterministic baseline](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/01-problem-and-baseline.html>) | Fixed/variable cost, contribution margin, DAGs, units | Inputs and formulas for deterministic monthly profit; build in Python and Workbench; first DAG | 20 min |
| 2 | [First uncertainty: distributions](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/02-distributions.html>) | Random variables, distribution parameters, moments, truncation, independence, Monte Carlo standard error | Replace fixed demand/cost/spoilage/weather with distributions; distribution picker and live preview | 25 min |
| 3 | [Safe formulas and capacity decisions](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/03-formulas-and-capacity.html>) | Vectorized expressions, safe AST, conditional logic, `min`/`max`, indicators, event probabilities | Capacity, served cups, lost sales, spoilage and profitable indicator; formula validation | 25 min |
| 4 | [A festival contract with row-wise operations](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/04-rowwise-festival.html>) | Ragged arrays, per-observation RNG, competition/order statistics, row-wise cost trade-offs | Built-in competitor-bid operations, win indicator, festival profit and total profit; row-wise controls | 25 min |
| 5 | [Correlated inputs](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/05-correlations.html>) | Spearman vs Pearson, Gaussian copula, Iman-Conover, PSD validation, target vs achieved | Correlated demand/rainy days/spoilage; correlation matrix editor, target/achieved diagnostics and heatmap | 20 min |
| 6 | [Sampling, convergence and performance](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/06-sampling.html>) | LLN, CLT, batch means, ESS, convergence tolerance, LHS/Halton/Sobol sampling, deterministic streams | Compare samplers/`nsim`, chunk invariance, parallel workers, progress/cancellation; Workbench model defaults/workers and convergence dashboard | 25 min |
| 7 | [Data, fitting and calibration](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/07-fitting-calibration.html>) | Empirical/histogram distributions, MLE vs moments, AIC/BIC, KS/AD, PIT, calibration, CRPS | Normalized 2024/2025 fixtures, fit candidates, frozen Normal node, holdout calibration/backtesting; fitting wizard | 30 min |
| 8 | [Risk and stoplight analysis](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/08-risk-stoplight.html>) | Quantiles, VaR, CVaR/expected shortfall, probability of profit/target, exceedance, stoplight bands | Lower-tail 90/95% VaR/CVaR, profit/target probabilities, exceedance and 0/2,000 stoplight bands; dashboard table boundary | 20 min |
| 9 | [Sensitivity analysis](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/09-sensitivity.html>) | Spearman/Pearson, SRC, variance contributions, tornado, Sobol `S1`/`ST`, interactions, correlation caveats | Local/tornado/global Sobol driver ranking and warnings; correlation/row-wise RNG caveats; hybrid dashboard/CLI path | 30 min |
| 10 | [Scenarios, weights and sweeps](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/10-scenarios-sweeps.html>) | Common random numbers, scenario overrides, weighted mixtures, dominance, CDF comparison, selection bias | Second cart/quote/rainy strategies, weighted mixture, dominance and quote sweep CDFs; Workbench scenario editor/comparison and hybrid sweeps | 30 min |
| 11 | [YAML, CLI and data formats](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/11-yaml-cli.html>) | Model-as-data, versioned schema, hashing, JSON automation, exit codes, CSV/Excel/Parquet | Consolidated final reference model, CLI commands/exit codes, JSON automation, data exports; template gallery and Workbench parity | 25 min |
| 12 | [Visualization and result exports](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/12-visualization.html>) | Chart selection, uncertainty communication, tail/ECDF plots, headless figures, themes, chart specs | Ten chart kinds, Riverbend theme/config, chart spec round-trip, CSV/Parquet/dashboard exports; Workbench dashboard chart/export boundary | 25 min |
| 13 | [Reports, branding and academic mode](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/13-reporting.html>) | Report-bundle contract, audiences, provenance, citations, Quarto HTML/PDF/DOCX, branding/logo aspect ratio, executable cautions | Committed Riverbend HTML/PDF/DOCX report, brand YAML, DAG section, bibliography, academic/executable mode; Workbench export dialog | 35 min |
| 14 | [Reproducibility and package verification](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/14-reproducibility.html>) | Manifests, model/result checksums, environment snapshots, strict replay, archive safety/citations | Manifest/replay, tamper rejection, committed reproducibility package export/extract/verify and citation metadata; Workbench export path | 25 min |
| 15 | [Full Workbench walkthrough](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/15-workbench-walkthrough.html>) | Local-first security, workspace confinement, accessibility, native window, UI mental model | Rebuild final model in Workbench, run/analyze, compare scenarios, export report/package, compare results with code path | 35 min |
| 16 | [Extending and migrating](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/index.html>) | Registry hooks, custom operations/distributions, safe-expression limits, vectorization trade-offs, `RiskProject` migration | [Distribution zoo](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/distribution-lab.html>), [expressions/operations](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/expressions-operations-lab.html>), [custom rowwise extension lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/extensions-lab.html>), [CLI cookbook](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/cli-cookbook.html>), [migration lab](<https://qu4nt.github.io/scikit-risk/dev/tutorials/appendices/riskproject-migration-lab.html>) and pre-1.0 extension limits | 25 min |

> [!TIP]
>
> **DAG-first learning**
>
> Starting with chapter 1, every step is shown as a model DAG. The shared diagram renderer (CLI `skrisk graph`, report diagrams and Workbench preview) highlights which nodes and edges are new, so you always see how the model grew rather than only the final file.
>
> Inspect each checkpoint from the terminal and generate docs assets with:
>
> ```
> uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-02-distributions.yaml \
>   --diff-from examples/tutorials/coffee_cart/checkpoints/step-01-baseline.yaml
> uv run python scripts/generate_tutorial_dags.py --check
> ```
>
> The default terminal view includes the legend, node parameters/formulas, rowwise/output/validation badges and edges. `--diff-from` prints the exact added, removed, changed and unchanged nodes/edges summary for that step; `--json` emits the same structured graph/diff metadata for automation. Published reports carry the same diagram as a **Model structure** section with `model_dag.svg`/`model_dag.png` assets, and the Workbench preview offers **Download DAG SVG** / **Download DAG PNG** actions.

## Planned companion capstones

After or alongside the flagship, shorter complete tutorials reuse the same authoring guide with different domains:

| Capstone | Domain and theory focus | Key scikit-risk features |
| --- | --- | --- |
| Miller contract bidding | Competition and order statistics; bid cost, win probability, downside | Row-wise ragged bids, scenarios/sweeps, consulting report |
| Camera warranty and reliability | Lifetime distributions, conditional claims, discounting, calibration | Gamma/lognormal, fitting/backtesting, academic manuscript |
| Retirement planning | Historical scenario sampling, compounding, inflation, sequence risk | Empirical/weighted scenarios, lower-tail risk, report |

Selling Condos and March Madness remain reference verification examples with short educational notes and DAG diagrams covering Poisson monthly demand and large discrete tournament simulations.

## Verification and authoring references

Run the complete flagship and appendix acceptance suite (checkpoints, YAML parity, DAG snapshots, CLI examples, report/DAG checks and docs lint) locally:

```
uv sync --locked --group dev
uv run pytest tests/tutorials
```

Optional extras and their explicit `SKRISK_REQUIRE_*` CI gates are documented in the [authoring guide](<https://qu4nt.github.io/scikit-risk/dev/tutorials/authoring-guide.html#optional-extras-in-tests-and-ci>).

- [Tutorial authoring guide and chapter checklist](<https://qu4nt.github.io/scikit-risk/dev/tutorials/authoring-guide.html>) — voice, chapter template, code/checkpoint/screenshot/DAG/equation/callout conventions and the chapter checklist.
- [Draft capability matrix](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/feature-matrix.html>) — every public Python API, CLI command and Workbench feature mapped to theory, tutorials, tests and dispositions.
- [Workbench parity audit](<https://qu4nt.github.io/scikit-risk/dev/tutorials/verification/workbench-parity-audit.html>) — what the Workbench can author now, which gaps will be implemented for tutorials, and which workflows are documented hybrid Python/CLI bridges.
- [UI workbench guide](<https://qu4nt.github.io/scikit-risk/dev/how-to/ui.html>) — current graphical interface reference, screenshots, accessibility, native launch and local-first security notes.
- [CLI guide](<https://qu4nt.github.io/scikit-risk/dev/guides/cli.html>) and [reporting guide](<https://qu4nt.github.io/scikit-risk/dev/guides/reporting.html>) — command and report details used by later chapters.

## What you will have at the end

By the final chapter you will have:

- a validated portable Riverbend Coffee model YAML;
- Python and CLI checkpoints for deterministic and Monte Carlo analysis;
- a calibrated, correlated model with risk/sensitivity/scenario results;
- DAG diagrams for every build step and the final report;
- HTML/PDF/DOCX consulting report artifacts and an academic manuscript option;
- a verified reproducibility package and replay;
- a complete Workbench walkthrough with accessibility/security checks; and
- the confidence to adapt the same workflow to your own decision problem.
