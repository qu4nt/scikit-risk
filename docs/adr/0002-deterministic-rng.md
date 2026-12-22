# ADR 0002: Deterministic per-node random number streams

## Status

Accepted — 2026-12-19. Implementation details recorded 2026-12-20 (P1-03).

Open questions / maintainer confirmations:

- Resolved for P1-03: deterministic chunk/prefix invariance is implemented with
  fixed-size stream blocks (1024 observations); each block has its own
  generator derived from the node stream and absolute block index (see
  Implementation below). P1-04 implements the chunked vectorized runner,
  progress events and cancellation using the same stream blocks.
- Resolved for the Python API: seeds may be integers, strings, bytes or
  `numpy.random.SeedSequence`; the serialized model-file representation is
  still to be fixed in P3-01.
- Still open: whether a node can explicitly declare a persistent `stream_id` so
  renaming a node preserves its stream; currently renaming changes the stream
  identity.

## Context

The legacy `RiskProject` shares one `numpy.random.Generator` seeded once per
model. Draws are consumed in evaluation order, so:

- adding, removing or editing one node changes the random draws of unrelated
  nodes;
- shared predecessors can be resampled when `eval` is called recursively;
- chunking or parallelizing a run would change results unless the RNG design
  explicitly accounts for it;
- users cannot reliably replay or compare model versions.

Academic replication and consulting auditability require reproducible,
well-defined randomness with stable streams and recorded seeds.

## Decision

Randomness is organized as explicit, deterministic streams:

1. **Model seed and root entropy:** a model has an explicit seed (integer by
   default; serialized in models/manifests). The root `SeedSequence` is created
   from this seed.
2. **Per-node streams:** each stochastic node gets an independent stream derived
   deterministically from the root seed and the node's stable identity (its
   name/identifier in the model), using domain separation (e.g. hashing a
   versioned domain prefix plus the node identifier to derive child entropy for
   a `numpy.random.SeedSequence`). Derivation must not depend on node creation
   order, graph traversal order or unrelated nodes.
   - Editing/adding/removing unrelated nodes must not change a node's draws.
   - Renaming a node defines a new identity/stream unless an explicit stable
     stream identifier is supported.
3. **Chunk and parallel invariance:** simulation results must be identical for a
   fixed model, seed and environment regardless of `chunk_size`, worker count
   or scheduling. Draws for an observation must be a function of the node stream
   and the absolute simulation index (using an advanceable/counter-based
   generator and/or per-chunk offsets), not of shared sequential RNG state.
4. **No global random state:** the engine never uses NumPy's global `np.random`
   functions or module-level generators. Row-wise callables receive an explicit
   engine-provided RNG/substream stable across runs.
5. **Correlated inputs:** dependence sampling (e.g. Gaussian copula or
   Iman–Conover rank adjustment) uses a documented joint stream and preserves
   each node's marginal distribution. Correlated sampling must be deterministic
   and recorded in the result metadata; implementation details are fixed in
   P1-10 with tests for achieved rank correlation.
6. **Metadata and versioning:** models, results and run manifests record the
   seed, sampler, and an RNG scheme version identifier. Changing the derivation
   or sampling algorithm is a reproducibility-breaking change that requires a
   new scheme version and migration/replay notes.
7. **Reproducibility contract scope:** identical arrays are guaranteed for the
   same model, seed and locked environment (recorded via `uv.lock` and package
   versions). Analytic/statistical validation uses tolerances across SciPy/
   platform versions; exact golden arrays are tested in the same environment.

## Implementation (P1-03, scheme version 1)

- `skrisk.rng.RNG_SCHEME_VERSION` currently equals `"1"`; it is recorded in
  `SimulationResult.rng_scheme_version` and exported RNG info.
- Node seed derivation (`node_seed_words`) uses BLAKE2b-256 over a
  domain-separated message containing the RNG scheme version, canonical seed
  material and the node name, producing eight 32-bit words used to build a
  `numpy.random.SeedSequence`. It never depends on node order or other nodes.
  Supported seed types are integers, strings, bytes and `SeedSequence`.
- Observation sampling uses fixed-size stream blocks (`STREAM_BLOCK_SIZE =
  1024`). For block index `k`, `node_rng(seed, node_name, block_index=k)`
  derives a block-specific generator via BLAKE2b over the node seed words and
  `k`, then draws a full block before slicing to the requested length. Results
  are therefore prefix-stable and identical regardless of requested `chunk_size`
  or `nsim` boundaries, and independent of declaration/topological order.
- `seed_fingerprint(seed)` provides a stable short identifier for the model
  seed. `Model.export_rng_info()` exports the scheme version, seed, fingerprint,
  `nsim` and per-distribution-node seed words/hex; `Model.replay(info_or_result)`
  re-runs the model from that exported description or a previous result.
- Row-wise callables (`rowwise=True`) that declare an `rng` parameter receive a
  deterministic per-observation generator (`RowRNGStream` / `observation_rng`)
  derived from the node seed words and the absolute observation index. This
  keeps row-wise stochastic calls reproducible across chunk sizes, cancellation
  and increasing `nsim` prefixes without sharing mutable RNG state.
- Renaming a node changes its stream identity; editing an unrelated node does
  not. `Model.run(chunk_size=..., progress=..., memory_limit_bytes=...)` uses
  `SimulationRunner` to evaluate chunks with identical values to an unchunked
  run; `DistributionStream` slices the fixed blocks for any chunk boundaries,
  and progress events/cancellation never affect numerical results.

## Implementation (P1-10, correlated inputs)

- Correlated nodes in a group share a separate joint stream derived by
  `correlation_rng` / `correlation_seed_words` from the model seed and the
  ordered group node names; it is domain-separated from independent node,
  block and row-wise streams and therefore unaffected by unrelated nodes or
  other correlation groups.
- The joint stream uses the same fixed-size block layout (1024 observations)
  and yields latent standard normal scores block by block. Continuous nodes use
  a Gaussian copula (latent normal scores transformed through the normal CDF
  and the marginal inverse CDF); discrete or non-invertible nodes use
  Iman-Conover rank reordering of their independent marginal samples per fixed
  block, preserving each node's marginal sample distribution exactly.
- Target matrices are interpreted as Spearman rank correlations and converted
  to latent Gaussian correlations with `rho = 2 sin(pi * target / 6)`.
  Validation rejects non-square, non-finite, asymmetric, non-unit-diagonal,
  out-of-range, non-positive-semidefinite and overlapping-group matrices.
- Correlated sampling is deterministic, prefix-stable and independent of engine
  `chunk_size`; achieved Spearman correlations are compared with targets in
  `SimulationResult.correlation_diagnostics` (and
  `run_config["correlation_diagnostics"]`). Ties in discrete marginals attenuate
  discrete rank correlations relative to the target.

## Implementation (P2-04, sampling strategies)

- Optional sampling methods (`latin_hypercube`, `sobol`, `halton`) are recorded
  in `SimulationResult.sampling_method`, `run_config["sampling_method"]`,
  `run_config["sampling"]`, `Model.export_rng_info()` and `run_manifest()`.
  The default `monte_carlo` path keeps the original RNG scheme and exact
  results unchanged.
- Sampling-strategy streams are domain-separated from node, block, row and
  correlation streams through `sampling_seed_words` / `sampling_rng`. LHS
  derives independent per-node streams; QMC derives one deterministic joint
  sequence with node-name coordinate ordering. Uniform matrices are generated
  once and sliced by engine chunks, preserving chunk-size invariance.
- Correlated groups combine the configured LHS/QMC draws with the existing
  Gaussian-copula/Iman-Conover joint construction, and correlation diagnostics
  record the sampling method. Explicit distribution samples can bypass random
  sampling for internal model evaluations (global Sobol design) and are marked
  as `explicit_samples` (not replayable as random runs).
- Global Sobol sensitivity uses Saltelli A/B/AB matrices, a domain-separated
  sampling stream for the scrambled QMC design, and deterministic bootstrap
  streams for uncertainty diagnostics.

## Implementation (P2-08, parallel chunk execution)

- Independent absolute-index chunks are evaluated either in-process or in a
  process pool (`workers > 1`). Stream slices, correlation groups, LHS/QMC
  pre-samples, explicit distribution samples and row-wise per-observation RNGs
  remain functions of absolute observation indices only, so worker count,
  scheduling and start method do not change results.
- Worker processes build per-worker stream/correlation/row-RNG state from the
  pickled evaluator setup; progress events are emitted in deterministic chunk
  order and cancellation/errors terminate and join the pool.
- Worker environments cap BLAS/OpenMP thread variables to 1 during parallel
  execution and restore the parent environment afterwards; spawn/forkserver
  models without picklable callables fall back to sequential execution with a
  recorded `parallel_fallback` diagnostic.

## Consequences

Positive:

- Stable per-node streams make model changes comparable and avoid accidental
  sensitivity to graph traversal.
- Enables chunked/parallel execution and future CLI/UI runs with identical
  results.
- Explicit RNG plumbing supports statistical testing and replay manifests.

Negative / trade-offs:

- Stream derivation adds implementation complexity (especially chunk/offset
  handling and row-wise operations).
- Correlated sampling cannot simply consume shared sequential draws; it needs
  careful design and testing.
- Changing the RNG scheme later requires versioned migration/acknowledgement.

## Alternatives considered

- **One shared `default_rng(seed)` consumed sequentially:** simple, but fails
  stream independence and chunk/parallel determinism.
- **Seeding each node from the same seed plus creation order:** order-dependent;
  inserting an unrelated node changes later streams.
- **Seeding from `hash(node_name)` via Python's `hash()`:** unstable across
  processes because of hash randomization; rejected in favor of a stable hash
  (e.g. cryptographic hash with domain separation).
- **Global `np.random` state:** implicit, unsafe for library use and parallel
  execution.

## References

- Roadmap plan items P1-03, P1-04, P1-05, P1-10, P3-02, P3-03.
- `.github/plan/issues/P1-03.md`, `P1-04.md`.
- NumPy `Generator`, `SeedSequence` and bit-generator documentation.
