# Chapter 6: Sampling, convergence and performance

The chapter 5 model has the right structure and correlation assumptions, but a simulation answer is still an estimate. How many observations are enough? Does the sampling method matter? What happens if the run is split across chunks or worker processes, or cancelled halfway through?

This chapter treats Monte Carlo simulation as a numerical measurement problem. You will compare sampling strategies, read uncertainty and convergence diagnostics, verify deterministic streams across execution settings and test progress cancellation.

## What you will build

The model structure remains the 31-node correlated cart-and-festival DAG from chapter 5. The chapter changes the **default execution configuration** to:

- `sampling="latin_hypercube"`; and
- `nsim=2_048` with seed `42`.

The checkpoint then compares `monte_carlo`, `latin_hypercube`, `sobol` and `halton` at a common seed and smaller sample size, verifies that chunk sizes and `workers=2` produce identical arrays, and confirms that a progress callback can cancel a run before any manifest is written.

## Learning goals

By the end of this chapter you will be able to:

- explain the Law of Large Numbers and Monte Carlo standard error;
- distinguish plain Monte Carlo, Latin Hypercube sampling and scrambled low-discrepancy Sobol/Halton sequences;
- read batch-means confidence intervals, effective sample size (ESS) and convergence status from `result.summary()`;
- understand why deterministic RNG streams make chunking and parallel workers reproducible;
- use progress callbacks for cancellation and observe that cancelled runs write no manifest; and
- compare sampling strategies without confusing simulation noise with model uncertainty.

## Theory in context

### Law of Large Numbers and Monte Carlo error

For a scalar output \\(Y\\) with finite mean \\(\\mu\\) and variance \\(\\sigma^2\\), plain Monte Carlo uses independent draws \\(Y\_1,\\ldots,Y\_N\\) and estimates the mean by:

\\\[ \\hat{\\mu}\_N = \\frac{1}{N}\\sum\_{i=1}^{N} Y\_i \\\]

The **Law of Large Numbers** says \\(\\hat{\\mu}\_N \\to \\mu\\) as \\(N\\) grows. The **Central Limit Theorem** adds a practical error scale:

\\\[ \\operatorname{SE}(\\hat{\\mu}\_N) \\approx \\frac{\\sigma}{\\sqrt{N}} \\\]

Doubling the sample size reduces the standard error by only a factor of \\(\\sqrt{2}\\). The estimate of a 5% or 95% quantile is noisier than the mean because it uses fewer tail observations. With `nsim=2048` and a total-profit standard deviation around 1,300 USD, the mean standard error is roughly \\(1300/\\sqrt{2048} \\approx 29\\) USD. For a 5% tail, the effective number of extreme observations is much smaller; larger runs or repeated seeds are needed to pin down tail metrics.

### Sampling strategies

- **Monte Carlo (`monte_carlo` / `mc`)** draws independent uniform values per stochastic node from deterministic node-specific RNG streams. It is simple, unbiased and prefix-stable: increasing `nsim` preserves earlier observations.
- **Latin Hypercube Sampling (`latin_hypercube` / `lhs`)** divides each marginal’s probability range into \\(N\\) strata and draws one jittered value per stratum, with random permutations per node. It reduces Monte Carlo error for smooth monotone integrands while keeping per-node deterministic streams.
- **Scrambled Sobol (`sobol` / `qmc`)** generates a joint deterministic low-discrepancy sequence in the stochastic dimensions and randomizes it (scrambles it) to retain statistical validity. Powers of two are recommended for Sobol; scikit-risk generates at the next power of two and slices when needed.
- **Scrambled Halton (`halton`)** is another low-discrepancy sequence with good coverage and usually lower cost in moderate dimensions.

LHS and QMC change the sampling design, so exact reproducibility is tied to the requested `nsim`, model nodes and sampler. With correlated inputs the joint copula/Iman-Conover construction still runs on the selected uniform design and reports achieved correlations. Row-wise operations continue to use their deterministic per-observation `rng` streams.

See the [sampling guide](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>) and [Monte Carlo theory](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) for the full algorithms and references.

### Batch means, ESS and convergence

Treating all observations as independent ignores serial structure in a finite sample. `result.summary()` uses **batch means** by default:

1. split the sample into contiguous batches;
2. compute a mean for each batch;
3. estimate the variance of the overall mean from the batch means; and
4. form a Student-\\(t\\) confidence interval.

The **effective sample size** compares the i.i.d. variance estimate with the batch-means variance; values below the actual `nsim` indicate positive serial dependence or unstable batches. The summary reports:

- `mean`, `std`, median and configured percentiles;
- `mean_std_error`, `mean_ci_lower` and `mean_ci_upper`;
- `effective_sample_size`; and
- `converged`, true when the mean CI half-width is at most `convergence_tolerance` times the node standard deviation (default tolerance `0.10`).

The chapter 6 checkpoint uses `n_batches=8` and prints the CI, ESS and relative half-width. A converged flag is a useful diagnostic, not proof that the model is correct or that rare tails are fully resolved. See [summary and convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/guides/summary-statistics.html>) and [convergence theory](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>).

### Deterministic streams, chunks and workers

Each distribution node and each correlation group derives deterministic seeds from the model seed, node/group identity and a versioned RNG scheme. For plain Monte Carlo, observations are generated by prefix-stable streams; for LHS/QMC, the complete design for the requested `nsim` is generated once and sliced into chunks. Consequently:

- changing `chunk_size` changes scheduling, not values;
- process-based workers with `workers=2` compute independent chunks and recombine them in observation order;
- a progress callback receives chunk events and returning `False` raises `SimulationCancelled`; and
- cancellation leaves no result manifest because the run did not complete.

These guarantees are what make parallel execution and interactive dashboards trustworthy. They do not make different math libraries bit-identical across operating systems; cross-platform result checksums may differ in last bits even though model hashes are identical.

## Change the model, node by node

No nodes, edges, correlations or formulas change in chapter 6. The model configuration changes from the chapter 5 defaults to Latin Hypercube sampling and `nsim=2_048`:

```
seed: 42
nsim: 2048
sampling: latin_hypercube
```

The DAG diff therefore reports all 31 nodes and 35 edges unchanged, while the metadata description and checkpoint settings record the execution lesson.

### Full DAG and diff

![Riverbend Coffee chapter 6 DAG unchanged from chapter 5 with Latin Hypercube sampling configuration](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-06-sampling.svg>)

*Figure 6.1 — The chapter 6 model graph is unchanged. The checkpoint changes the default sampler and simulation count; sampling affects how the same DAG is evaluated, not its arithmetic.*

```
uv run skrisk graph examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml \
  --diff-from examples/tutorials/coffee_cart/checkpoints/step-05-correlations.yaml --compact
```

![Diff-highlighted DAG from chapter 5 to chapter 6 showing no node or edge changes](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/dag-step-06-sampling-diff.svg>)

*Figure 6.2 — No nodes or edges changed between chapters 5 and 6. Configuration changes are visible in the model settings and run manifest.*

Terminal header and diff summary:

```
Model DAG: Riverbend Coffee: second cart and festival contract
31 nodes · 35 edges · valid (0 errors · 0 warnings)
Legend: ▭ Input · ⬡ Distribution · ▱ Formula · ▢ Operation · ◉ Output · ⊠ Missing
Badges: [rowwise] [output] [error] [warning] · Edges: ──▶ valid, ╌╌▶ invalid/cycle

Diff against previous model: Riverbend Coffee: second cart and festival contract -> Riverbend Coffee: second cart and festival contract
  Added nodes (0): (none)
  Removed nodes (0): (none)
  Changed nodes (0): (none)
  Unchanged nodes (31): ...
```

See the full generated files: [`dag-step-06-sampling.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-06-sampling.txt>) and [`dag-step-06-sampling-diff.txt`](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-06-sampling-diff.txt>).

## Build it in Python

Set the sampler on the model constructor (or run override):

```
from skrisk import Beta, Binomial, Model, Normal, Triangular

model = Model(
    seed=42,
    nsim=2_048,
    sampling="latin_hypercube",
    metadata={...},
)
# add the chapter 5 nodes and correlation group as before
model.set_correlations(CORRELATION_NODES, CORRELATION_TARGET)
```

The model’s `sampler` and `sampling` attributes record the default. You can override per run without mutating the model:

```
lhs = model.run()  # uses Latin Hypercube
mc = model.run(sampling="monte_carlo", nsim=1_024, seed=42)
sob = model.run(sampling="sobol", nsim=1_024, seed=42)
hal = model.run(sampling="halton", nsim=1_024, seed=42)
```

Each result records `result.sampling_method` and its sampling configuration in `result.run_config` and the run manifest. Call `result.summary()` to inspect convergence:

```
summary = model.run().summary(nodes=["total_profit"], n_batches=8)
node = summary["total_profit"]
print(node.mean, node.mean_ci_lower, node.mean_ci_upper)
print(node.effective_sample_size, node.relative_ci_half_width, node.converged)
assert node.converged is True
assert node.effective_sample_size is not None and node.effective_sample_size > 256
```

For chunk and parallel checks:

```
a = model.run(nsim=512, seed=42, chunk_size=128)
b = model.run(nsim=512, seed=42, chunk_size=512)
assert a.result_checksum == b.result_checksum
assert list(a["total_profit"]) == list(b["total_profit"])

parallel = model.run(nsim=512, seed=42, chunk_size=256, workers=2)
assert parallel.result_checksum == a.result_checksum
```

For cancellation:

```
from skrisk.exceptions import SimulationCancelled

events = []


def stop_after_first(event):
    events.append(event)
    return False


try:
    model.run(nsim=512, chunk_size=128, progress=stop_after_first)
except SimulationCancelled:
    assert len(events) == 1
```

The callback returns `False` at the first chunk boundary. The engine raises `SimulationCancelled`; no manifest is written by that cancelled run.

Run the complete chapter checkpoint:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-06-sampling.py
```

Expected output:

```
Nodes: 31
Default sampling: latin_hypercube (nsim=2048)
Sampler comparison (nsim=1024, seed=42):
  monte_carlo: mean=2,171.78 std=1,284.52
  latin_hypercube: mean=2,168.27 std=1,269.60
  sobol: mean=2,206.71 std=1,394.85
  halton: mean=2,189.07 std=1,280.19
Convergence: mean=2,158.56 95% CI=[2,097.13, 2,219.99] ESS=2048.0 relative_half_width=0.0473
Chunk invariance: True
Parallel workers=2: True
Cancellation: stopped after 1 progress event
Model hash: e0d9589bde40b6bcb3771a2fa4bf6c12b6671c5994b5a2399bfbcdd79eb537b2
```

The complete script is [`step-06-sampling.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-06-sampling.py>).

## Build it from YAML and the CLI

The portable checkpoint contains the sampling setting:

```
sampling: latin_hypercube
seed: 42
nsim: 2048
```

The CLI can override the model default with `--sampler` and `--nsim`:

```
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml \
  --output /tmp/riverbend-step-06 --seed 42 --nsim 2048 --sampler latin_hypercube
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml \
  --output /tmp/riverbend-step-06-sobol --seed 42 --nsim 1024 --sampler sobol
uv run skrisk run examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml \
  --output /tmp/riverbend-step-06-workers --seed 42 --nsim 512 --chunk-size 256 --workers 2
```

The manifest records `sampling_method`, seed, `nsim`, chunk/worker configuration and result checksums. Chunk-size and worker-count changes preserve the result checksum for the same seed/sampler/nsim; changing sampler or `nsim` changes the design and therefore the sample checksum.

## Build it in the Workbench

### Run with explicit sampler, seed, nsim and chunking

1. On the **Model** page, open the chapter 6 checkpoint by entering `examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml` in **Model path** and clicking **Open model**. The editor shows the valid 31-node model.
2. Select **Run** in the left navigation.
3. Set:
4. **Model path**: the checkpoint path;
5. **Output directory**: `runs/step-06` (workspace-relative);
6. **Seed**: `42`;
7. **Simulations**: `2048`;
8. **Sampler**: `Latin Hypercube`;
9. **Chunk size**: `256`;
10. **Outputs (optional)**: leave empty or select `total_profit` to summarize only the combined output.
11. Click **Run simulation**. The button starts a background worker and the page shows live progress, completed/total observations, chunk count and the **Cancel simulation** control. The cancel button is enabled while running; on a fast model it may complete before you click it, which is expected.
12. When complete, the summary table shows the result checksum, model hash and output statistics. Click **Open results dashboard** to inspect uncertainty and convergence.

### Inspect convergence on the Results dashboard

1. On **Results**, open the saved run `runs/step-06` (or use the run just created).
2. Select `total_profit` in the **Output** dropdown.
3. Scroll to **Convergence view**. The dashboard shows:
4. `Convergence for total_profit: converged=Yes · ESS=... · relative CI      half-width=... · tolerance=0.1`;
5. an ECharts running-mean line with batch means and a confidence band.
6. Compare the running mean with the final mean and inspect whether the confidence band settles. The dashboard screenshot below shows the actual chapter 6 run. Note that the dashboard uses its default summary batch settings and reports ESS `1938` and relative CI half-width `0.0458` in this capture, whereas the checkpoint script explicitly requests `n_batches=8` and prints ESS `2048.0` and `0.0473`. Both satisfy the convergence tolerance `0.10`; exact ESS depends on the batch configuration.

![Workbench Results dashboard convergence view for the chapter 6 Latin Hypercube run with total\_profit selected](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-convergence-step-06.png>)

*Figure 6.3 — The Workbench convergence view after opening the chapter 6 checkpoint run. The `total_profit` summary is converged with ESS near 2048 (1938 with the dashboard's default batch settings) and relative CI half-width below 0.05.*

> [!NOTE]
>
> **Workbench path**
>
> The Workbench exposes seed, simulation count, sampler, chunk size, parallel **Workers** and cancellation directly on the Run page, and the Model workspace **Model settings** section edits the model's default seed, `nsim` and sampler that prefill the Run page. Entering `Workers = 2` with a chunk size smaller than `nsim` runs parallel chunks and records the workers in the manifest while preserving the same result checksum as a single-process run; non-positive values produce a validation error before a run starts. Custom progress callbacks remain a Python execution feature (written explanation in the checkpoint script). The dashboard convergence view is a visual companion to `result.summary()`; it does not replace the diagnostic table when you need exact ESS/CI values.

Because a fast local run may finish before you can click **Cancel**, the chapter script verifies cancellation deterministically with a callback. In the Workbench, increase `nsim` or reduce **Chunk size** if you want to observe the `Cancelling ... waiting for the current chunk...` state and verify that a cancelled run leaves no `manifest.json` in the workspace output directory.

## Run it and interpret the result

For the chapter 6 defaults (`seed=42`, `nsim=2048`, Latin Hypercube), the checkpoint reports:

| Metric | Value | Interpretation |
| --- | ---: | --- |
| Expected total profit | 2,158.56 USD | Depends slightly on sampler/seed/finite sample |
| Mean 95% CI | \[2,097.13, 2,219.99\] USD | About ±61 USD around the mean |
| Mean standard error | about 30 USD | Consistent with \\(\\sigma/\\sqrt{N}\\) |
| ESS | 2048.0 | No loss in this run; capped at sample size |
| Relative CI half-width | 0.0473 | Target tolerance is 0.10 |
| Converged | Yes | Reported mean precision meets tolerance |
| Chunk-size invariance | True | `chunk_size=128` vs `512` checksum match |
| Workers=2 invariance | True | Parallel checksum matches single-process |
| Cancellation | 1 event then stopped | Callback raises `SimulationCancelled` |

At `nsim=1024`, the four sampler means are all within roughly 40 USD of one another in this run, while their sample standard deviations differ modestly. That is expected: sampling strategies change error efficiency, not the model’s true mean. QMC/LHS benefit smooth integrands most; a model with rowwise competition and nonlinearities may see smaller gains, and a fixed seed makes a single comparison partly luck. Use multiple seeds or a larger benchmark when choosing a production sampler.

The convergence chart from the checkpoint visualizes the running mean and batch means:

![Convergence of total monthly profit over 2048 Latin Hypercube observations with batch means and 95% confidence band](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-06-convergence.png>)

*Figure 6.4 — Running mean, batch means and 95% mean confidence interval for the chapter 6 checkpoint (`total_profit`, Latin Hypercube, `nsim=2048`).*

### Interpretation checklist

- Verify the recorded sampler, seed, `nsim` and chunk/worker settings; changing chunk size or workers with the same seed/sampler/nsim must preserve the checksum and arrays.
- Read the mean confidence interval and relative half-width against tolerance (`0.0473 <= 0.10` here), not just the converged flag.
- Move from the checkpoint's `n_batches=8` ESS (`2048.0`) to the dashboard's default-batch ESS (`1938`, relative half-width `0.0458`); both still pass.
- Treat the four-sampler comparison at `nsim=1024` as one fixed-seed experiment; do not crown a production sampler from a single seed.
- Inspect tail metrics and sample counts separately from mean convergence.
- Confirm cancellation stops cleanly and leaves no completed-run manifest.

> [!WARNING]
>
> **Pitfall**
>
> Convergence diagnostics check the precision of the mean, not every tail quantile or every model assumption. A `converged=True` mean with only 2,048 observations can still have noisy 99% VaR/CVaR estimates. Check tail sample counts and use a larger `nsim` when decisions depend on extreme tails.

## Checkpoint

**Python checkpoint**: [`step-06-sampling.py`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-06-sampling.py>)  
**Portable YAML checkpoint**: [`step-06-sampling.yaml`](<https://github.com/qu4nt/scikit-risk/blob/main/examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml>)  
**DAG assets**: [full SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-06-sampling.svg>) · [diff SVG](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-06-sampling-diff.svg>) · [terminal diff](<https://github.com/qu4nt/scikit-risk/blob/main/docs/assets/tutorials/coffee-cart/dag-step-06-sampling-diff.txt>)  
**Chart / Workbench**: [convergence chart](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/chart-step-06-convergence.png>) · [Workbench convergence screenshot](<https://qu4nt.github.io/scikit-risk/dev/assets/tutorials/coffee-cart/workbench-convergence-step-06.png>)

| Check | Expected value |
| --- | --- |
| Validation | valid, 0 errors, 0 warnings |
| Nodes / edges | 31 / 35 |
| Default sampler / nsim | `latin_hypercube` / `2048` |
| Expected total profit | 2,158.56 USD |
| 95% mean CI | \[2,097.13, 2,219.99\] USD |
| ESS | 2048.0 |
| Relative CI half-width | 0.0473 |
| Chunk / workers invariant | True |
| Model hash | `e0d9589bde40b6bcb3771a2fa4bf6c12b6671c5994b5a2399bfbcdd79eb537b2` |
| Result checksum | Linux reference `6370339f6e5b97ee487b00ebe60aa0006cbd1ab90089d3788e5814d3e6b31dd9` |

> [!NOTE]
>
> **Checksums and platforms**
>
> Model hashes are canonical and portable. Result checksums were recorded on the Linux reference environment; compare Python and YAML checkpoints on the same platform because vectorized floating-point results can differ in last bits across operating systems and math libraries.

Verify from the repository root:

```
uv run python examples/tutorials/coffee_cart/checkpoints/step-06-sampling.py
uv run skrisk validate examples/tutorials/coffee_cart/checkpoints/step-06-sampling.yaml
uv run python scripts/generate_tutorial_dags.py --check
```

## Common pitfalls

Common misinterpretations and recovery:

- **Assuming more samples always fixes the model.** More simulations reduce Monte Carlo error for a fixed model; they do not fix biased equations, missing drivers, wrong correlations or untrustworthy input data.
- **Changing sampler and comparing checksums.** The result checksum includes sampling configuration and values; two valid runs with different samplers or `nsim` are expected to have different checksums. Compare chunk and worker configuration with the same seed/sampler/nsim when checking determinism.
- **Using Sobol with arbitrary `nsim`.** Powers of two are recommended for Sobol; scikit-risk pads to the next power of two and slices without warnings, but interpreting low-discrepancy balance is cleanest with power-of-two budgets.
- **Expecting QMC to dominate for every model.** Low-discrepancy sequences help smooth low-effective-dimension integrals most; discontinuity, row-wise random noise and competition order statistics can reduce the benefit.
- **Treating `converged=True` as a certificate.** It only checks the configured mean precision tolerance. Inspect tail metrics separately in chapter 8.
- **Cancelling and expecting partial files.** A cancelled run does not write a result manifest; rerun to completion before opening results or exporting.

## Exercises and further reading

1. **Compare sampler stability across seeds.** Run each sampler at `nsim=512` for seeds `40`, `41`, `42`, `43` and compare the range of estimated means. Which sampler has the narrowest spread on this model?
2. **Stress convergence.** Run with `nsim=64`, `256` and `2048` and print the mean CI, ESS and `converged` flag. At what sample size does the relative half-width fall below `0.10`?
3. **Test chunking.** Run the same model with `chunk_size=1`, `17`, `256` and `2048`. Verify all checksums are identical and record the runtime trade-off.
4. **Probe cancellation in the Workbench.** Increase `nsim` to a large value and reduce **Chunk size** so progress appears; click **Cancel simulation** and verify the status becomes cancelled and no manifest is written.

Further reading:

- [Sampling and global Sobol sensitivity](<https://qu4nt.github.io/scikit-risk/dev/guides/sampling-and-global-sensitivity.html>)
- [Summary statistics and convergence diagnostics](<https://qu4nt.github.io/scikit-risk/dev/guides/summary-statistics.html>)
- [Parallel and chunked execution](<https://qu4nt.github.io/scikit-risk/dev/guides/parallel-execution.html>)
- [Theory: Monte Carlo](<https://qu4nt.github.io/scikit-risk/dev/theory/monte-carlo.html>) · [Theory: deterministic RNG](<https://qu4nt.github.io/scikit-risk/dev/theory/rng-streams.html>) · [Theory: convergence](<https://qu4nt.github.io/scikit-risk/dev/theory/convergence.html>)
- [Next chapter: Data, fitting and calibration](<https://qu4nt.github.io/scikit-risk/dev/tutorials/coffee-cart/07-fitting-calibration.html>)
