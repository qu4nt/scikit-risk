# Contributing to scikit-risk

Thanks for your interest in scikit-risk! We welcome bug reports, feature
proposals, documentation improvements, examples and code contributions.

By participating in this project you agree to follow our
[Code of Conduct](CODE_OF_CONDUCT.md). Please report security vulnerabilities
privately as described in [SECURITY.md](SECURITY.md), not in public issues.

## Ways to contribute

- **Bug reports:** open a bug report issue with a minimal reproducible example,
  expected vs. actual behavior and environment details.
- **Feature proposals:** open a feature request describing the problem,
  proposed API/behavior and alternatives considered. For larger changes, discuss
  the design in an issue before starting implementation.
- **Documentation and examples:** fixes, tutorials and reference models are
  valuable contributions, especially in consulting and academic workflows.
- **Code and reviews:** pick an issue (look for `good first issue` or
  `help wanted`) or propose a focused change; see [REVIEWING.md](REVIEWING.md)
  for what reviewers check.

The project roadmap, milestones and prioritized issues are tracked in
[.github/plan](.github/plan/README.md) and on the GitHub milestones page.

## Architecture decisions

Significant architectural and cross-cutting decisions are recorded as
Architecture Decision Records (ADRs) in [docs/adr/](docs/adr/README.md). Read
the relevant ADRs before changing public APIs, the model file format, RNG or
reproducibility guarantees, the documentation/reporting toolchain, development
tooling, or the boundaries between core, analytics, CLI, UI and reporting.

When a change introduces or changes one of those decisions, open an issue or
discussion first, add a new ADR in `docs/adr/` using the next number (starting
as **Proposed** and listing any open questions that need maintainer decisions),
update the ADR index, and link the ADR from the pull request.

## Development setup

The project uses [uv](https://docs.astral.sh/uv/) for Python version
management, environments, locking, tooling and builds. Python `>= 3.11` is
supported and development is pinned to Python 3.15 via `.python-version`.

1. Fork https://github.com/qu4nt/scikit-risk and clone your fork.
2. From the repository root, create/update the environment from the committed
   lockfile:

   ```bash
   uv sync --locked
   # Or include optional extras (plot, report, jupyter) for examples:
   uv sync --locked --all-extras
   ```

3. Verify the import:

   ```bash
   uv run python -c "import skrisk"
   ```

The `dev` dependency group provides pytest, pytest-cov, ruff and pre-commit.
The `docs` dependency group provides Zensical and mkdocstrings-python for the
documentation site under `docs/`. The standard commands are:

```bash
# Tests (with coverage report)
uv run pytest

# One-command tutorial acceptance suite (checkpoints, YAML parity, DAGs, docs lint)
uv run pytest tests/tutorials

# Lint and formatting checks
uv run ruff check .
uv run ruff format --check .

# Install and run pre-commit hooks
uv run pre-commit install
uv run pre-commit run --all-files

# Documentation preview and strict build (Zensical)
uv sync --locked --group docs
uv run zensical serve
uv run zensical build --strict

# Packaging
uv build
```

## Continuous integration

`.github/workflows/ci.yml` runs on every push to `main`, pull requests,
published releases and manual dispatches. It uses the committed `uv.lock` with
`--locked` installs and provides required checks for:

- **Lint and format:** `uv lock --check`, `ruff check` and `ruff format --check`.
- **Tests:** pytest on Python 3.11–3.15 (Ubuntu) plus a Windows smoke job.
- **Tutorial checkpoints and docs lint:** base/plot/UI/CLI tutorial profiles
  run `tests/tutorials`, Workbench user and browser E2E tutorial flows, and the
  Quarto/Typst report job runs tutorial report/DAG/artifact checks.
- **Optional extras:** an explicit-gate matrix covers `execute`, Excel and
  Parquet extras; missing optional tools skip locally with install guidance and
  fail in CI when the matching `SKRISK_REQUIRE_*` gate is set.
- **Build package:** builds sdist/wheel and verifies installing and importing the
  wheel in a clean environment.
- **Documentation (Zensical):** syncs the `docs` group and runs
  `uv run zensical build --strict` against `zensical.toml`.
- **CI success:** aggregates the required jobs; require this check (or the
  individual jobs) in GitHub branch protection for `main`.

The Telegram notification workflow is separate and informational; it is not a
required pull request check.

Add dependencies with `uv add <package>` (runtime), `uv add --optional <extra>
<package>` or `uv add --group dev <package>` (maintainer tooling), and commit
the updated `uv.lock`. Do not add a parallel `requirements.txt`.

## Development workflow

1. **Open or reference an issue** for non-trivial changes so scope and design
   can be agreed before implementation.
2. **Create a focused branch** from `main` following GitHub flow.
3. **Implement the change** with tests and documentation. Keep changes focused
   and consistent with existing code style and structure.
4. **Update the changelog** under `## [Unreleased]` in
   [CHANGELOG.md](CHANGELOG.md) for user-facing changes.
5. **Open a pull request** using the pull request template, link the related
   issue(s), and make sure CI passes.
6. **Address review feedback**. Maintainers review according to
   [REVIEWING.md](REVIEWING.md).

## Coding guidelines

- Target Python `>= 3.11`; avoid syntax newer than the minimum supported
  version unless the support policy changes.
- Follow the existing structure and naming; keep simulation/analytics logic
  separate from CLI, UI and reporting layers.
- Write NumPy-style docstrings for public modules, classes and functions, and
  add type hints where practical.
- Use the project's seeded RNG facilities; avoid global random state so
  simulations remain reproducible.
- Add tests for bug fixes and new behavior. Where numerical methods are
  involved, include deterministic fixed-seed tests and reference/analytic
  checks when possible.
- Do not commit secrets, local virtual environments, caches or generated
  build/documentation artifacts (see `.gitignore`).

## Licensing and attribution

scikit-risk is distributed under the [BSD 3-Clause License](LICENSE). By
contributing, you agree that your contributions are licensed under the same
terms.

If your contribution includes code, documentation or other content derived
from an external source, ensure its license is compatible with BSD-3-Clause,
include the attribution and license notice in the pull request and in the
appropriate source files, and disclose this in the pull request template.

## Questions

Use GitHub issues/discussions for project questions, or contact the team at
[hola@qu4nt.com](mailto:hola@qu4nt.com).
