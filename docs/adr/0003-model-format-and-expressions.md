# ADR 0003: Versioned model format and safe expressions

## Status

Accepted — 2026-12-19.

Open questions / maintainer confirmations:

- Confirm the exact top-level schema shape and field names (e.g. `nodes` vs
  grouped `inputs`/`distributions`/`formulas`/`outputs`) during P3-01.
- Confirm the whitelist of expression functions/operators and whether helper
  functions can be defined inline in a model.
- Confirm whether JSON is officially supported as an alternate syntax to YAML
  (same data model/schema) or only YAML is documented.
- Confirm how scenarios and report settings are nested in the model file.

## Context

Today models exist only as Python subclasses of `RiskProject` with operation
methods and distribution parameters passed in code. That is not portable or
reviewable for consulting/academic teams, cannot be validated before running,
and requires executing Python to inspect or share a model.

The v2 platform needs a human-readable, versioned representation with strict
validation and a safe way to express calculations without arbitrary code
execution.

## Decision

1. **Canonical model format:** YAML 1.2 is the canonical interchange format,
   validated by a generated JSON Schema. The file contains:
   - format version (`format_version`);
   - metadata (title, description, authors, license, version, assumptions,
     citations, provenance);
   - inputs/constants, stochastic nodes (distribution, parameters, truncation,
     optional stream identity), formulas/operations with dependency mappings;
   - correlations, scenarios and outputs;
   - optional report settings (kept separable from simulation semantics).
2. **Strict, safe loading:** load YAML with safe loading (no arbitrary object
   constructors). Unknown fields and unsupported schema versions fail with
   actionable, node-level errors. Generated JSON Schema is part of the public
   contract and checked in CI.
3. **Versioning and migrations:** every schema change increments the model
   format version. Loaders expose explicit migrations for supported older
   versions or fail clearly; canonical serialization and model hashing are
   deterministic (stable key/node ordering) for reproducibility.
4. **Expressions:** calculations can be expressed in a safe AST-based
   expression DSL supporting arithmetic, comparisons, boolean logic,
   conditionals, node references and a whitelisted set of math/aggregation
   functions. Expressions are parsed and validated without Python `eval`/`exec`;
   attribute access, imports, lambdas and arbitrary function calls are rejected.
   Expressions evaluate vectorized over simulation arrays by default and
   compose with row-wise operations. Errors include location context.
5. **Custom callables/plugins:** Python operations and distributions are
   registered by name (decorator/registry, later entry-point plugins).
   Serialized models reference only stable registered names/namespaces, never
   inline Python source. Loading a model whose required callable/plugin is not
   installed fails validation with a clear message.
6. **Relationships:** model format versioning is a public contract governed by
   ADR-0004; generated manifests record schema version and model hash.

## Consequences

Positive:

- Models are reviewable, diffable, shareable and usable from CLI/UI/notebooks
  without importing the author's Python code.
- Validation catches structural and parameter errors before sampling.
- Safe expressions prevent model files from becoming a code-execution vector.
- Deterministic serialization/hashing enables provenance and replay.

Negative / trade-offs:

- Maintaining schema versions/migrations and a safe expression language adds
  work; not every Python expression can be represented.
- Users needing custom numerical logic must package/register callables via
  Python or the future plugin API.
- Strict validation may require explicit `x-`/extension conventions for
  experimental fields.

## Alternatives considered

- **Pickle or serialized Python callables:** unsafe, not portable across
  versions, opaque to review; rejected.
- **JSON only:** easy for machines but less pleasant for hand-written models;
  YAML plus JSON Schema is proposed. JSON support can be added trivially if
  needed.
- **Arbitrary Python expressions with `eval` and restricted globals:** fragile
  sandbox and hard to validate statically; rejected.
- **Only Python-defined models:** insufficient for consulting handover and
  academic replication packages.

## References

- Roadmap plan items P1-02, P1-06, P1-09, P3-01, P3-02, P3-03, P6-01.
- `.github/plan/issues/P3-01.md`, `P3-02.md`.
- ADR-0002 (RNG metadata in models), ADR-0004 (versioning policy).
