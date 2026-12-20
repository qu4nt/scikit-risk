# ADR 0006: Development tooling and CI

## Status

Accepted — 2026-12-19.

Open questions / maintainer confirmations:

- Confirm the coverage threshold (`fail_under`) and when to enforce it in CI.
- Confirm whether GitHub Actions should be pinned by commit SHA and whether to
  add Dependabot/Renovate plus `actionlint`/`zizmor` checks.
- Confirm the OS matrix expansion (currently Ubuntu + Windows smoke; decide on
  macOS runner cadence) and Python 3.16 support timeline.
- Confirm release automation details (Trusted Publishing setup, versioning
  tool, changelog automation) in the release milestone.

## Context

The repository previously used `setup.py`, a 2022-pinned `requirements.txt`,
no lockfile, no automated tests/CI and copied placeholder community docs. The
project needs a fast, reproducible and modern Python workflow for a small team
that also supports academic reproducibility and future release automation.

The rationale and alternatives analysis are in
`.github/plan/tooling-decisions.md`.

## Decision

1. **uv is the single Python project tool:** PEP 621 metadata in
   `pyproject.toml`, committed `uv.lock`, committed `.python-version`
   (development pinned to Python 3.15; supported floor `>=3.11`), and standard
   commands `uv sync --locked`, `uv add`, `uv run ...`, `uv build` and later
   `uv publish`. No parallel `requirements.txt` workflow. Runtime dependencies
   are minimal; user features live in optional extras (`plot`, `report`,
   `jupyter`, `ui`); maintainer tooling in PEP 735 dependency groups (`dev`,
   `docs`).
2. **Linting and formatting:** Ruff with configuration in `pyproject.toml`
   (target `py311`, line length 88, rules `E4/E7/E9/F/I`; notebooks excluded
   for now). Both `uv run ruff check .` and `uv run ruff format --check .` must
   pass.
3. **Testing and coverage:** pytest with `pytest-cov` configured in
   `pyproject.toml`; test layout `tests/unit`, `tests/integration`,
   `tests/regression` with shared fixtures; known legacy bugs marked strict
   `xfail` until fixed; coverage reported to terminal. Tests for optional
   features are skipped when extras are absent locally and executed in CI.
4. **Pre-commit:** local `.pre-commit-config.yaml` hooks invoke the uv-managed
   tools (`uv run ruff check`, `uv run ruff format --check`, `uv run pytest -q
   tests/unit tests/regression`). Developers install with
   `uv run pre-commit install`.
5. **CI:** `.github/workflows/ci.yml` runs on pushes to `main`, pull requests
   and manual dispatch with concurrency cancellation and `contents: read`
   permissions. It pins uv (`0.13.15`, via `astral-sh/setup-uv@v10.4.2` — note
   setup-uv does not publish a floating `v10` tag), uses `uv sync --locked`,
   and provides jobs: lint/format + lock check; tests on Python 3.11–3.15 on
   Ubuntu plus Windows smoke with `plot`/`report` extras; build sdist/wheel with
   clean wheel install/import check; guarded Zensical docs build (activates when
   `zensical.toml`/`mkdocs.yml` exists); and a `CI success` aggregation check.
   No secrets are required for the main workflow. Branch protection should
   require `CI success` (or the individual jobs) for `main`.
6. **Informational automation:** the Telegram notification workflow remains
   separate and is not a required PR check.
7. **Reproducibility:** CI and local workflows use locked installs; run
   manifests record package versions/lockfile hash for simulation reproducibility
   (P3-03); releases are built with `uv build` and published with PyPI Trusted
   Publishing (P6-05).

## Consequences

Positive:

- Fast, reproducible local/CI environments with one toolchain and one lockfile.
- Clear required checks and consistent formatting/linting/tests.
- Foundation for automated docs builds, release publishing and plugin
  packaging.

Negative / trade-offs:

- Contributors must install uv and use it consistently.
- Pinning uv/actions versions requires periodic updates; optional-feature tests
  need extras installed in CI.
- Pre-commit hooks using `language: system` assume uv is available in the
  developer environment.

## Alternatives considered

- **pip + requirements files / pip-tools / Poetry / PDM:** viable tools, but uv
  provides faster resolution/install, universal lockfile, Python management and
  build/publish in one; aligned with Zensical's recommended workflow.
- **flake8 + black + isort separately:** replaced by Ruff for speed and single
  configuration.
- **Remote pre-commit hook repositories:** would require network/extra
  environments; local hooks reuse the uv-managed tools and exact versions.
- **No lockfile in CI:** faster in theory but non-reproducible and risks
  solving different dependencies in CI than locally.

## References

- `.github/plan/tooling-decisions.md`
- Roadmap plan items P0-01, P0-03, P0-04, P6-03 to P6-05.
- uv documentation (<https://docs.astral.sh/uv/>).
