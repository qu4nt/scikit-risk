# ADR 0002: Deterministic per-node random number streams

## Status

Accepted — 2026-12-19.

Open questions / maintainer confirmations:

- Confirm the concrete bit-generator strategy for chunk-size invariance
  (e.g. counter-based/advanceable generator such as Philox or per-observation
  substreams derived from the node seed and absolute index) during P1-03/P1-04.
- Confirm whether a node can explicitly declare a persistent `stream_id` so
  renaming a node can preserve its stream, or whether renaming always creates a
  new stream identity.
- Confirm whether seeds may be arbitrary entropy (strings/bytes/SeedSequence)
  in the model file or only integers plus optional named streams.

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
