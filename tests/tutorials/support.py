"""Shared paths and explicit optional-dependency gates for tutorial tests."""

from __future__ import annotations

import importlib.util
import os
import shutil
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
APPENDIX_ROOT = REPO_ROOT / "examples" / "tutorials" / "appendices"
CHECKPOINTS = TUTORIAL_ROOT / "checkpoints"
APPENDIX_CHECKPOINTS = APPENDIX_ROOT / "checkpoints"
DATA = TUTORIAL_ROOT / "data"
DAG_ASSETS = REPO_ROOT / "docs" / "assets" / "tutorials" / "coffee-cart"
DOCS_ROOT = REPO_ROOT / "docs"
TUTORIAL_DOCS = DOCS_ROOT / "tutorials" / "coffee-cart"
APPENDIX_DOCS = DOCS_ROOT / "tutorials" / "appendices"
FINAL_MODEL = REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"

MODEL_HASH = "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7"
MODEL_RESULT_CHECKSUM = (
    "ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb"
)

CHECKPOINT_YAML_SLUGS = (
    "step-01-baseline",
    "step-02-distributions",
    "step-03-capacity",
    "step-04-festival",
    "step-05-correlations",
    "step-06-sampling",
    "step-07-fitting-calibration",
    "step-08-risk",
    "step-09-sensitivity",
    "step-10-scenarios",
    "step-11-yaml-cli",
)

CHECKPOINT_SCRIPT_SLUGS = (
    "step-00-setup",
    *CHECKPOINT_YAML_SLUGS,
    "step-12-visualization",
    "step-13-reporting",
    "step-14-reproducibility",
)

EXPECTED_CHECKPOINT_FILES = frozenset(
    {
        *(f"{slug}.py" for slug in CHECKPOINT_SCRIPT_SLUGS),
        *(f"{slug}.yaml" for slug in CHECKPOINT_YAML_SLUGS),
    }
)

EXPECTED_APPENDIX_CHECKPOINT_FILES = frozenset(
    {
        "lab-01-distribution-zoo.py",
        "lab-02-expressions-operations.py",
        "lab-03-extensions.py",
        "lab-04-cli-cookbook.py",
        "lab-05-riskproject-migration.py",
    }
)

CHAPTER_FILES = (
    "00-how-to-use.md",
    "01-problem-and-baseline.md",
    "02-distributions.md",
    "03-formulas-and-capacity.md",
    "04-rowwise-festival.md",
    "05-correlations.md",
    "06-sampling.md",
    "07-fitting-calibration.md",
    "08-risk-stoplight.md",
    "09-sensitivity.md",
    "10-scenarios-sweeps.md",
    "11-yaml-cli.md",
    "12-visualization.md",
    "13-reporting.md",
    "14-reproducibility.md",
    "15-workbench-walkthrough.md",
)

EXPECTED_CHAPTER_CHECKPOINTS = {
    "00-how-to-use.md": ("step-00-setup.py",),
    "01-problem-and-baseline.md": ("step-01-baseline.py", "step-01-baseline.yaml"),
    "02-distributions.md": ("step-02-distributions.py", "step-02-distributions.yaml"),
    "03-formulas-and-capacity.md": ("step-03-capacity.py", "step-03-capacity.yaml"),
    "04-rowwise-festival.md": ("step-04-festival.py", "step-04-festival.yaml"),
    "05-correlations.md": ("step-05-correlations.py", "step-05-correlations.yaml"),
    "06-sampling.md": ("step-06-sampling.py", "step-06-sampling.yaml"),
    "07-fitting-calibration.md": (
        "step-07-fitting-calibration.py",
        "step-07-fitting-calibration.yaml",
    ),
    "08-risk-stoplight.md": ("step-08-risk.py", "step-08-risk.yaml"),
    "09-sensitivity.md": ("step-09-sensitivity.py", "step-09-sensitivity.yaml"),
    "10-scenarios-sweeps.md": ("step-10-scenarios.py", "step-10-scenarios.yaml"),
    "11-yaml-cli.md": ("step-11-yaml-cli.py", "step-11-yaml-cli.yaml"),
    "12-visualization.md": ("step-12-visualization.py",),
    "13-reporting.md": ("step-13-reporting.py",),
    "14-reproducibility.md": ("step-14-reproducibility.py",),
    "15-workbench-walkthrough.md": (),
}


def require_module(
    module: str,
    *,
    env_var: str,
    extra: str,
    description: str,
) -> None:
    """Require an optional Python module or skip with explicit guidance.

    When ``env_var=1`` is set (for example in CI/tutorial-optional jobs), a
    missing dependency fails instead of silently skipping.
    """
    if importlib.util.find_spec(module) is not None:
        return
    hint = f"install it with `uv sync --locked --extra {extra}`."
    if os.environ.get(env_var) == "1":
        pytest.fail(
            f"{env_var}=1 requires {description} ({module}); {hint}",
            pytrace=False,
        )
    pytest.skip(
        f"{description} ({module}) is not installed; {hint} "
        f"Set {env_var}=1 to require it."
    )


def require_executable(
    executable: str,
    *,
    env_var: str,
    description: str,
    install_hint: str,
) -> str:
    """Require an external executable or skip with explicit guidance."""
    resolved = shutil.which(executable)
    if resolved is not None:
        return resolved
    if os.environ.get(env_var) == "1":
        pytest.fail(
            f"{env_var}=1 requires {description} ({executable}); {install_hint}",
            pytrace=False,
        )
    pytest.skip(
        f"{description} ({executable}) is not installed; {install_hint} "
        f"Set {env_var}=1 to require it."
    )


def require_quarto() -> str:
    return require_executable(
        "quarto",
        env_var="SKRISK_REQUIRE_QUARTO",
        description="Quarto CLI",
        install_hint="install Quarto >= 1.6 from https://quarto.org/docs/get-started/.",
    )


def require_typst() -> str:
    return require_executable(
        "typst",
        env_var="SKRISK_REQUIRE_TYPST",
        description="Typst CLI",
        install_hint="install Typst from https://github.com/typst/typst/releases.",
    )


def require_plot_extra() -> None:
    require_module(
        "seaborn",
        env_var="SKRISK_REQUIRE_PLOT",
        extra="plot",
        description="plot extra (Seaborn styling)",
    )


def require_excel_extra() -> None:
    require_module(
        "openpyxl",
        env_var="SKRISK_REQUIRE_EXCEL",
        extra="excel",
        description="Excel extra (openpyxl)",
    )


def require_parquet_extra() -> None:
    require_module(
        "pyarrow",
        env_var="SKRISK_REQUIRE_PARQUET",
        extra="parquet",
        description="Parquet extra (pyarrow)",
    )


def require_ui_extra() -> None:
    require_module(
        "nicegui",
        env_var="SKRISK_REQUIRE_UI",
        extra="ui",
        description="UI extra (NiceGUI)",
    )


def require_execute_extra() -> None:
    require_module(
        "ipykernel",
        env_var="SKRISK_REQUIRE_EXECUTE",
        extra="execute",
        description="execute extra (ipykernel)",
    )
    # Executable academic mode launches the project Jupyter kernel through
    # the `jupyter` command, so both the Python package and CLI must exist.
    if shutil.which("jupyter") is not None:
        return
    if os.environ.get("SKRISK_REQUIRE_EXECUTE") == "1":
        pytest.fail(
            "SKRISK_REQUIRE_EXECUTE=1 requires the `jupyter` CLI; "
            "run `uv sync --locked --extra execute`.",
            pytrace=False,
        )
    pytest.skip(
        "Executable academic mode requires the `jupyter` CLI; "
        "run `uv sync --locked --extra execute`. "
        "Set SKRISK_REQUIRE_EXECUTE=1 to require it."
    )
