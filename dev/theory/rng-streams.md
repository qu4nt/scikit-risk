# Deterministic RNG streams

scikit-risk does not use one shared random-number generator whose state depends on evaluation order. Instead, every stochastic node, correlation group, sampling design and row-wise observation has a deterministic stream derived from the model seed and stable identifiers. The stream layout is versioned by `RNG_SCHEME_VERSION = "1"`.

## Seed material

A seed may be an integer, string, bytes/bytearray or `numpy.random.SeedSequence`. `skrisk.rng` encodes the seed with a type tag so that distinct types cannot collide:

| Seed type | Material |
| --- | --- |
| integer | `int:<decimal>` |
| string | `str:<UTF-8 bytes>` |
| bytes | `bytes:<raw bytes>` |
| `SeedSequence` | `seedsequence:<8 generated uint32 state words>` |

`seed_fingerprint(seed)` is a 16-byte BLAKE2b digest over a domain prefix and the encoded seed material.

## Node streams

For each stochastic node with stable name `node`, eight 32-bit seed words are derived with BLAKE2b (32-byte digest):

\\\[ \\text{digest} = \\operatorname{BLAKE2b}\_{256}\\big( \\text{"scikit-risk/rng"} \\,\\|\\, \\text{scheme} \\,\\|\\, \\text{seed material} \\,\\|\\, \\text{"node"} \\,\\|\\, \\text{UTF-8(node)} \\big). \\\]

The digest is split into 8 little-endian unsigned 32-bit words and passed to `numpy.random.SeedSequence` to construct the node generator. Because the derivation depends only on the seed, scheme version and node name:

- declaration order does not matter;
- adding or editing unrelated nodes does not change existing node streams;
- the same node name and seed produce the same stream across platforms (subject to NumPy `Generator` reproducibility guarantees).

## Fixed-size blocks and chunk invariance

Observations are generated in blocks of `STREAM_BLOCK_SIZE = 1024`. The generator for block \\(b \\ge 0\\) is derived by hashing the scheme version, node name, node seed words and the decimal block index with domain prefix `block`. A request for observations `[start, stop)` consumes only the blocks intersecting that range in absolute block coordinates, so:

- sequential, chunked and parallel runs produce identical samples;
- increasing `nsim` is prefix-stable: the first \\(N\\) samples do not change when \\(N\\) grows;
- workers never share mutable generator state.

## Independent stream domains

Different roles use distinct prefixes to prevent accidental collisions:

| Role | Function(s) | Domain prefix |
| --- | --- | --- |
| Read node seed words | `node_seed_words`, `node_seed_sequence` | `node` |
| Node block | `node_rng`, `DistributionStream` | `block` |
| Row-wise observation | `observation_rng`, `RowRNGStream` | `row` |
| Correlation group | `correlation_seed_words`, `correlation_rng` | `correlation` |
| Sampling design / Sobol bootstrap | `sampling_seed_words`, `sampling_rng` | `sampling` |

A correlation group's stream identity includes the ordered tuple of node names with length prefixes, independent of unrelated nodes. Sampling designs and Sobol bootstrap resampling use their own domain-separated streams so that changing a bootstrap count does not alter simulation draws.

## Versioning and replay

`RNG_SCHEME_VERSION` is recorded in results, manifests and model provenance. Changing the derivation algorithm requires a new scheme version and migration notes; existing manifests remain verifiable under the scheme version they record. Replay workflows (`replay_manifest`, `skrisk replay`) reconstruct the recorded seed encoding, sampling method and chunking settings and compare deterministic result checksums.

## References and further reading

- Aumasson, J.-P., Neves, S., Wilcox-O'Hearn, Z., & Winnerlein, C. (2013). BLAKE2: simpler, smaller, fast as MD5. *Applied Cryptography and Network Security (ACNS 2013)*.
- NumPy developers. *NumPy random `SeedSequence` and `Generator` documentation*: [https://numpy.org/doc/stable/reference/random/bit\_generators/generated/numpy.random.SeedSequence.html](<https://numpy.org/doc/stable/reference/random/bit_generators/generated/numpy.random.SeedSequence.html>).
- O'Neill, M. E. (2014). PCG: A family of simple fast space-efficient statistically good algorithms for random number generation. Harvey Mudd College Technical Report HMC-CS-2014-0905.
