# Reviewing pull requests

This checklist helps reviewers verify that a pull request is correct, tested,
documented and consistent with scikit-risk's goals for academic research and
consulting use. It is a practical guide, not an exhaustive checklist.

## Correctness and numerical rigor

- Does the change do what the linked issue describes, with no unrelated scope?
- Are stochastic paths deterministic for a fixed seed and independent of
  evaluation order where required?
- For statistical/numerical methods, are formulas, conventions (e.g. VaR/CVaR
  sign/tail direction) and assumptions documented and tested against analytic
  or reference values?
- Are edge cases handled (empty/constant inputs, invalid parameters, discrete
  ties, missing data, cycles/invalid DAGs)?
- Are errors actionable and typed instead of silent wrong results or generic
  crashes?

## Tests and CI

- Are tests added or updated for the new behavior and bug fixes?
- Do tests cover both happy paths and failure modes, and run headless where
  plotting/reporting is involved?
- Is CI green on supported Python versions/platforms?
- Are performance-sensitive changes benchmarked or measured when relevant?

## Public API and compatibility

- Are public imports, signatures and names consistent with existing patterns?
- Are breaking changes documented, deprecated with warnings where feasible,
  and reflected in `CHANGELOG.md`?
- Are internal helpers kept private and no new dynamic `getattr`-style APIs
  introduced without justification?
- Does a model serialized with an existing format stay loadable (or have a
  documented migration)?

## Documentation and changelog

- Are public-facing changes listed under `## [Unreleased]` in
  [CHANGELOG.md](CHANGELOG.md)?
- Are docstrings (NumPy style) updated for public APIs, and are tutorials /
  how-to guides updated when workflows change?
- Do examples still run with documented commands and optional extras?
- Are links and claims accurate (no copied documentation from other projects)?

## Licensing, security and attribution

- Is external code/documentation compatible with BSD-3-Clause, attributed in
  code and disclosed in the PR?
- Are untrusted inputs handled safely (safe YAML parsing, expression
  evaluation, file paths, report/output staging, archive extraction)?
- No secrets, credentials, environment files or generated artifacts are
  included; `.gitignore` covers new generated outputs.
- Reporting requirements follow [SECURITY.md](SECURITY.md).

## Maintainability

- Is logic in the appropriate layer (engine/results vs CLI/UI/reporting)
  rather than duplicated across interfaces?
- Are dependencies justified, declared in the right place (`dependencies`,
  extras or dependency groups) and locked via `uv.lock`?
- Could the change be simplified or split for easier review?
