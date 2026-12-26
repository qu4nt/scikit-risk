# Chapter 5: Correlated inputs

Chapters 2-4 assumed that `daily_demand_base`, `rainy_days` and `spoilage_rate` move independently. In reality, a stretch of rainy weather can coincide with lower baseline demand and higher spoilage, or a busy season can coincide with longer supplier lead times and cost pressure. Treating every random input as independent can make joint bad months look rarer than they really are.

In this chapter you will declare a **target Spearman rank-correlation matrix** without changing the marginal distributions, then inspect how closely the simulation achieved that target.

## What you will build

The model keeps the same 31 nodes and 35 edges from chapter 4, including the row-wise festival contract. What changes is how the stochastic inputs are drawn:

- correlate `daily_demand_base`, `rainy_days` and `spoilage_rate`;
- target Spearman rank correlations of `-0.35` between daily demand and rainy days, `0.15` between daily demand and spoilage, and `0.20` between rainy days and spoilage;
- keep the marginal distributions, truncation bounds and row-wise festival operations unchanged; and
- validate the target matrix for symmetry, bounds and positive semidefiniteness before running.

The target matrix in display order `["daily_demand_base", "rainy_days", "spoilage_rate"]` is:

|  | `daily_demand_base` | `rainy_days` | `spoilage_rate` |
| --- | ---: | ---: | ---: |
| `daily_demand_base` | 1.00 | \-0.35 | 0.15 |
| `rainy_days` | \-0.35 | 1.00 | 0.20 |
| `spoilage_rate` | 0.15 | 0.20 | 1.00 |

The chapter checkpoint model hash is `03305ae5033a943bd8b76549b57ab7d32af37046664f94cac3f5dbc2bf72e9f5`.

## Learning goals

By the end of this chapter you will be able to:

- distinguish Pearson linear correlation from Spearman rank correlation;
- explain how a Gaussian copula couples continuous marginals while preserving each marginal distribution;
- explain why discrete marginals use Iman-Conover-style rank adjustment and why ties can attenuate achieved correlation;
- add, validate and inspect correlations in Python and portable YAML;
- use the Workbench **Correlation matrix editor**, heatmap and validation warnings; and
- read target-versus-achieved diagnostics instead of assuming the target is reproduced exactly in a finite sample.

## Theory in context

### Spearman rank correlation

For two random variables \\(X\\) and \\(Y\\), **Pearson correlation** measures linear association. **Spearman rank correlation** measures monotone association by replacing each value with its rank and computing the Pearson correlation of the ranks:

\\\[ \\rho\_S(X, Y) = \\operatorname{corr}\\bigl(\\operatorname{rank}(X), \\operatorname{rank}(Y)\\bigr) \\\]

Spearman is often a better target for simulation inputs because it is invariant to monotone transformations of the marginals. A triangular cost distribution and a truncated normal demand distribution do not need to be linearly related for their ranks to move together.

The target matrix must have:

- the same number of rows and columns as the selected nodes (at least 2);
- finite entries between `-1` and `1`;
- a unit diagonal (\\(\\rho\_{ii} = 1\\));
- symmetry (\\(\\rho\_{ij} = \\rho\_{ji}\\)); and
- positive semidefinite eigenvalues (no impossible combination of pairwise correlations).

If you try a non-PSD matrix such as `rho_12=0.9`, `rho_13=-0.9`, `rho_23=0.9`, validation reports:

```
correlation[0]: correlation matrix must be positive semidefinite (minimum eigenvalue ...)
```

The Workbench correlation editor shows the same error inline and disables **Apply correlation group** until the matrix becomes valid.

### Gaussian copula for continuous marginals

For continuous distributions, scikit-risk samples correlated latent normal scores \\(Z \\sim \\mathcal{N}(0, R\_{\\text{latent}})\\) and maps them through the standard normal CDF and each marginal inverse CDF:

\\\[ U\_j = \\Phi(Z\_j), \\qquad X\_j = F\_j^{-1}(U\_j) \\\]

The target Spearman matrix is converted to the latent correlation matrix using the relation:

\\\[ \\rho\_{\\text{latent}} = 2 \\sin\\left(\\frac{\\pi}{6}\\rho\_S\\right) \\\]

Because each \\(X\_j\\) is transformed through its own inverse CDF \\(F\_j^{-1}\\), its marginal distribution, truncation and moments remain exactly those of the independent model. Only the dependence changes. See [Correlations and copulas](<https://qu4nt.github.io/scikit-risk/dev/theory/copulas-correlation.html>) and [Nelsen (2006)](<https://qu4nt.github.io/scikit-risk/dev/theory/references.html>) for the formal construction.

### Iman-Conover for discrete marginal types

`rainy_days` is a discrete Binomial count, so its values have ties and a discrete inverse CDF. A Gaussian copula transformation can alter the discrete marginal probabilities. scikit-risk instead keeps independent marginal samples and reorders them according to the ranks of the correlated latent normal scores (an **Iman-Conover-style rank adjustment**). The sampled marginal values stay exact, but tied ranks can limit how closely the achieved Spearman correlation approaches the target. The model diagnostics identify the mixed method as `gaussian_copula+iman_conover` for this group.

### Finite-sample diagnostics and assumptions

The simulation reports both the target matrix and the achieved rank correlation matrix computed from the simulated sample. For `nsim=2000` and seed `42`, the chapter checkpoint achieved:

| Pair | Target | Achieved | Absolute error |
| --- | ---: | ---: | ---: |
| demand vs rainy days | \-0.35 | \-0.338 | 0.012 |
| demand vs spoilage | 0.15 | 0.157 | 0.007 |
| rainy days vs spoilage | 0.20 | 0.174 | 0.026 |

The maximum absolute error is about 0.026. Finite-sample errors around a few hundredths are expected; with a larger `nsim` the errors typically shrink. The chapter model assumes:

- correlations are **unconditional** and pairwise in one group; partial correlations and overlapping groups are not supported;
- each distribution node belongs to at most one correlation group;
- the correlation is between the modeled inputs, not proof of causation;
- the discrete `rainy_days` marginal may show more attenuation than continuous marginals because of ties; and
- standard variance-based Sobol decomposition assumes independent factors; it is therefore conditional on ignoring correlation (chapter 9 shows the warning explicitly).

These limits matter for interpretation. Correlated inputs change the joint distribution and tail risk even when each marginal mean and variance is unchanged.

## Change the model, node by node

No nodes or edges are added or removed in this chapter. The DAG structure stays at 31 nodes and 35 edges; the change is in the model's `correlations` section and in the descriptions of the three correlated stochastic nodes. The `--diff-from` view therefore shows changed node descriptions rather than new nodes, which is a useful reminder that not every modeling change is a new box on the diagram.

### Full DAG

![Riverbend Coffee chapter 5 DAG with the same 31 nodes after adding correlations among demand, rainy days and spoilage](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-05-correlations.svg>)

*Figure 5.1 — The chapter 5 graph keeps the full cart and festival DAG. The three correlated distribution nodes feed the same formulas and outputs as chapter 4; the dependence structure is recorded separately in the model contract.*

### Diff from chapter 4

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml --compact
```

![Diff-highlighted DAG from chapter 4 to chapter 5 showing changed descriptions on correlated demand, rainy days and spoilage nodes](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-05-correlations-diff.svg>)

*Figure 5.2 — The diff view shows two changed node descriptions and no added or removed nodes or edges. The correlation configuration appears in the model metadata and YAML `correlations` section.*

The compact terminal header reports:

```
Model DAG: Riverbend Coffee: second cart and festival contract
31 nodes · 35 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (0): (none)
  Removed nodes (0): (none)
  Changed nodes (2): daily_demand_base (description), spoilage_rate (description)
  Unchanged nodes (29): ...
```

The complete diff is in [`dag-step-05-correlations-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-05-correlations-diff.txt>), and the full graph is in [`dag-step-05-correlations.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-05-correlations.txt>).

### Correlation configuration

In portable YAML the group is a top-level `correlations` sequence:

```
correlations:
  - nodes:
      - daily_demand_base
      - rainy_days
      - spoilage_rate
    matrix:
      - [1.0, -0.35, 0.15]
      - [-0.35, 1.0, 0.20]
      - [0.15, 0.20, 1.0]
```

The correlation block is independent of the node declarations: the distributions keep their own parameters and truncation bounds. That separation is what lets the target dependence change without silently changing marginal moments.

## Build it in Python

Start from the chapter 4 checkpoint and add the correlation constants after the nodes are declared:

```
CORRELATION_NODES = ("daily_demand_base", "rainy_days", "spoilage_rate")
CORRELATION_TARGET = (
    (1.0, -0.35, 0.15),
    (-0.35, 1.0, 0.20),
    (0.15, 0.20, 1.0),
)

model.set_correlations(CORRELATION_NODES, CORRELATION_TARGET)
```

`set_correlations` stores the ordered node tuple and matrix on the model. It does not mutate the distributions. Validation runs when you call `model.validate()` or `model.run()`, and accepts multiple disjoint groups while rejecting overlapping groups, unknown nodes, non-distribution nodes and invalid matrices.

Validate and run:

```
report = model.validate()
assert report.is_valid, [str(issue) for issue in report.errors]
result = model.run()

groups = result.correlation_diagnostics["groups"]
group = groups[0]
print(group["method"])          # gaussian_copula+iman_conover
print(group["target"])          # target Spearman matrix
print(group["achieved"])        # achieved sample rank matrix
print(group["max_abs_error"])   # finite-sample diagnostic
```

You can also compute rank correlations directly from any simulated arrays with the public helper:

```
from skrisk import spearman_correlation_matrix

matrix = spearman_correlation_matrix(
    {
        "daily_demand_base": result["daily_demand_base"],
        "rainy_days": result["rainy_days"],
        "spoilage_rate": result["spoilage_rate"],
    }
)
print(matrix)
```

The helper uses average ranks for ties and matches the achieved matrix reported in `correlation_diagnostics` for the same sample.

### Validate an impossible matrix

A correlation matrix must be positive semidefinite. For example, these three pairwise targets cannot all hold simultaneously:

```
from skrisk import Model, Normal

broken = Model(seed=42, nsim=100)
for name in ("a", "b", "c"):
    broken.add_distribution(name, Normal(mu=0.0, sigma=1.0))
broken.set_correlations(
    ("a", "b", "c"),
    ((1.0, 0.9, -0.9), (0.9, 1.0, 0.9), (-0.9, 0.9, 1.0)),
)
report = broken.validate()
print(report.is_valid)
for issue in report.errors:
    print(issue.code, issue)
```

`report.is_valid` is `False` and the message reports a non-positive-semidefinite minimum eigenvalue. In the Workbench the same edit shows **Invalid correlation matrix** and disables **Apply correlation group**.

Run the complete checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-05-correlations.py
```

Expected output:

```
Nodes: 31
Correlation method: gaussian_copula+iman_conover
Target Spearman matrix: ((1.0, -0.35, 0.15), (-0.35, 1.0, 0.2), (0.15, 0.2, 1.0))
Achieved Spearman matrix: [[1.0, -0.338, 0.157], [-0.338, 1.0, 0.174], [0.157, 0.174, 1.0]]
Max absolute correlation error: 0.0258
Expected total profit: 2,206.02
P(total profit > 0): 95.0%
Model hash: 03305ae5033a943bd8b76549b57ab7d32af37046664f94cac3f5dbc2bf72e9f5
```

The script is [`step-05-correlations.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-05-correlations.py>).

## Build it from YAML and the CLI

The YAML checkpoint adds the `correlations` block shown above and keeps the same node sections. Validate, inspect the diff and run:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml \
  --output /tmp/riverbend-step-05 --seed 42 --nsim 2000
```

The run manifest and `results.json` record the correlation diagnostics. The CLI summary table reports the same outputs as the Python program, while the YAML and Python checkpoints have the same model hash. If you edit the target matrix to an invalid one, `skrisk validate` exits with status `1` and reports the node/path error; no simulation runs.

## Build it in the Workbench

The Workbench exposes correlation editing directly on the **Model** page in the **Correlation matrix editor** card below the fitting wizard.

### Open the prepared correlation group

1. In **Model path**, enter `examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml` and click **Open model**.
2. Scroll down to **Correlation matrix editor**. Under **Existing correlation groups**, the model's group appears as `correlation[0]: daily_demand_base, rainy_days, spoilage_rate ...`.
3. The editor loads the existing group into the **Distribution nodes** selector and displays:
4. editable upper-triangle cells for `daily_demand_base`/`rainy_days` = `-0.35`, `daily_demand_base`/`spoilage_rate` = `0.15`, and `rainy_days`/`spoilage_rate` = `0.20`;
5. fixed `1.00` diagonal entries;
6. the green validation line `Valid correlation matrix · min eigenvalue ...`;
7. the amber warning that `rainy_days` is discrete and uses Iman-Conover rank adjustment, so achieved Spearman correlations may differ because of ties; and
8. the **Target Spearman correlation heatmap** ECharts view.

![Workbench Model page correlation matrix editor showing the chapter 5 target matrix, validation message and target Spearman heatmap](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-correlation-step-05.png>)

*Figure 5.3 — The Workbench correlation matrix editor after opening the chapter 5 checkpoint. The target matrix, PSD validation, discrete-marginal warning and live heatmap are all synchronized.*

### Build or edit a group by hand

1. **New correlation group** clears the editor. Select at least two distribution nodes from the **Distribution nodes** dropdown.
2. Edit the upper-triangle numbers in the matrix grid. The mirror cells below the diagonal update symmetrically, and the diagonal stays fixed at `1.00`.
3. Watch the validation area:
4. a valid group shows **Valid correlation matrix** with the minimum eigenvalue;
5. an impossible matrix shows **Invalid correlation matrix** with error messages and disables **Apply correlation group**;
6. discrete/empirical/categorical selections show a ties warning.
7. Click **Apply correlation group** to save the group into the current draft as an undoable structural edit. Select an existing group and click **Edit** to change it, or **Remove correlation group** to delete it.

Use **Apply correlation group** before saving; it updates the YAML `correlations` section. Then click **Validate model** and **Save model** to persist your own version in `projects/`.

> [!NOTE]
>
> **Workbench path**
>
> The Workbench can view, edit, validate and save correlation groups and shows the target matrix heatmap. It does not display the achieved sample diagnostics after a run; run the model and inspect `result.correlation_diagnostics`, `results.json`, or the Python checkpoint output to compare target versus achieved correlation.

## Run it and interpret the result

The chapter 5 checkpoint uses the same marginal distributions as chapter 4, but the joint draw changes. For `seed=42` and `nsim=2000`:

| Metric | Chapter 4 | Chapter 5 | Interpretation |
| --- | ---: | ---: | --- |
| Model nodes / edges | 31 / 35 | 31 / 35 | Same graph; dependence lives in model configuration |
| Expected total profit | 2,198.09 USD | 2,206.02 USD | Difference is small here; correlation affects the joint tail structure more than the mean in this sample |
| Probability total profit \> 0 | 95.1% | 95.0% | Similar marginal risk probability in this run |
| Correlation method | none | `gaussian_copula+iman_conover` | Continuous marginals plus discrete Iman-Conover |
| Maximum absolute target error | n/a | 0.0258 | Finite-sample achieved error |
| Demand/rainy achieved | n/a | \-0.338 | Target -0.35 |
| Demand/spoilage achieved | n/a | 0.157 | Target 0.15 |
| Rainy/spoilage achieved | n/a | 0.174 | Target 0.20 |

Do not overinterpret the small mean change as “correlation has no effect.” The marginal means and variances are preserved by design, and the festival competition plus capacity mechanics dominate this particular output’s mean. Correlation changes which months are jointly bad, which becomes important when you examine lower-tail probabilities, scenario mixes and joint drivers. The diagnostic table is the right first check: it tells you whether the sampler actually produced the dependence you requested.

The chapter 5 correlation heatmap compares target and achieved matrices directly:

![Target and achieved Spearman correlation heatmaps for chapter 5 showing close agreement with finite-sample error](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-05-correlation-heatmap.png>)

*Figure 5.4 — Target (left) and achieved (right) Spearman matrices from the `seed=42`, `nsim=2000` checkpoint. The discrete `rainy_days` row shows slightly more attenuation than the continuous pairs.*

### Interpretation checklist

- Confirm validation says valid and the group method matches the marginals (`gaussian_copula+iman_conover` for this mixed continuous/discrete group).
- Compare target and achieved matrices plus `max_abs_error` (`0.0258` here); do not expect an exact finite-sample match.
- Check whether discrete ties explain attenuation, especially on `rainy_days`.
- Keep marginals and truncation unchanged when judging the effect of correlation; check joint tails/scenarios rather than only the mean.
- Treat correlation as an assumed joint distribution, not a causal claim, and remember chapter 9's Sobol independence caveat.

> [!WARNING]
>
> **Pitfall**
>
> A target matrix is a desired **population** rank correlation, not a promise that a finite sample will show the exact same number. Always inspect `max_abs_error` and the achieved matrix. Also remember that a correlation matrix is not a causal claim; it encodes an assumed joint distribution for the model.

## Checkpoint

**Python checkpoint**: [`step-05-correlations.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-05-correlations.py>)  
**Portable YAML checkpoint**: [`step-05-correlations.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-05-correlations.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-05-correlations-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-05-correlations-diff.txt>)  
**Chart / Workbench**: [correlation heatmap](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-05-correlation-heatmap.png>) · [Workbench editor screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-correlation-step-05.png>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 31 / 35 |
| Correlation method | `gaussian_copula+iman_conover` |
| Max absolute target error | `0.0258` |
| Expected total profit | 2,206.02 USD |
| Probability total profit \> 0 | 95.0% |
| Model hash | `03305ae5033a943bd8b76549b57ab7d32af37046664f94cac3f5dbc2bf72e9f5` |
| Result checksum | Linux reference `f38e96c897fddd40539222057f9d44ac3892021e556ba71c418fe771e17c2e10` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. The result checksum shown here was recorded on the Linux reference environment; vectorized floating-point results can differ in the last bits across operating systems or math libraries. On your own machine compare Python and YAML checkpoints with each other and use the model hash for exact model identity.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-05-correlations.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-04-festival.yaml --compact
```

## Common pitfalls

Common misinterpretations and recovery:

- **Confusing Pearson and Spearman.** The declared matrix targets rank correlation. Pearson correlations can differ for non-normal or discrete marginals even when the rank target is met.
- **Non-PSD matrix.** A symmetric matrix with entries in `[-1, 1]` can still be impossible (for example pairwise correlations that contradict the triangle inequality). Validation rejects it before sampling; the Workbench visible error is `Invalid correlation matrix` and the Apply button is disabled.
- **Ties attenuate discrete rank correlation.** `rainy_days` is discrete and has tied counts. Iman-Conover preserves its exact marginal distribution but may not hit the target rank correlation as closely as a continuous marginal. Do not “fix” it by changing the marginal just to make the number match.
- **Overlapping groups or partial correlations.** Each node may participate in at most one correlation group. Split analysis into disjoint groups or model the dependence explicitly.
- **Forgetting the Sobol caveat.** Standard variance-based Sobol indices assume independent inputs. Chapter 9 demonstrates the warning recorded for this model and why correlated sensitivity must be interpreted jointly.
- **Evaluating only the mean.** Correlation is about joint movement. Look at lower-tail risk and joint scenarios as well as average profit.

## Exercises and further reading

1. **Increase the sample size.** Run the checkpoint model with `nsim=8,000` (keeping seed 42) and inspect `max_abs_error` and the achieved matrix. Does the error shrink? Which pair remains hardest to match?
2. **Change one target correlation.** Set the demand/rainy target to `-0.60` and validate/run the model. Does the achieved correlation track the new target? How does total profit's lower tail change relative to chapter 4?
3. **Test an invalid matrix.** In the Workbench correlation editor, enter `0.90`, `-0.90`, `0.90` in the upper triangle. Observe the error and disabled button, then click **New correlation group** and reload the valid checkpoint group.
4. **Compare local correlation with Pearson.** In Python call `result.sensitivity("total_profit")` or compute Pearson and Spearman matrices with `spearman_correlation_matrix`; explain why one pair can rank high on Spearman but lower on Pearson.

Further reading:

- [Correlated inputs tutorial](<https://qu4nt.github.io/scikit-risk/dev/tutorials/correlations.html>)
- [Correlated inputs guide](<https://qu4nt.github.io/scikit-risk/dev/guides/correlated-inputs.html>)
- [Theory: correlations and copulas](<https://qu4nt.github.io/scikit-risk/dev/theory/copulas-correlation.html>)
- [Next chapter: Sampling, convergence and performance](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/06-sampling.html>)
