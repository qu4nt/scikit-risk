import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from skrisk import available_distributions, available_operations
from support import APPENDIX_CHECKPOINTS as APPENDIX_CHECKPOINT_DIR
from support import APPENDIX_DOCS as DOCS_APPENDICES
from support import APPENDIX_ROOT

APPENDIX_CHECKPOINTS = {
    "lab-01-distribution-zoo.py": (
        "distribution-lab.md",
        (
            "Built-in distributions covered: 17/17",
            "Moment checks passed: 17",
            "Deterministic sampling: True",
            "Sample checks passed: 17",
            "Continuous truncation checks passed: 9",
            "Non-truncatable families rejected: 8",
            "Headless plots written: 17",
            "Categorical string-label support: True",
            "Distribution zoo lab OK",
        ),
    ),
    "lab-02-expressions-operations.py": (
        "expressions-operations-lab.md",
        (
            "Registered operations covered: 25/25",
            "Safe expression functions covered: 47/47",
            "Safe expression operators covered: True",
            "Expression constants covered: 8/8",
            "Expression error cases checked:",
            "Mapped formula inputs: True",
            "Rowwise formula matches vectorized: True",
            "Rowwise built-in rng determinism: True",
            "Expressions and operations lab OK",
        ),
    ),
    "lab-03-extensions.py": (
        "extensions-lab.md",
        (
            "Custom distribution registered: gumbel_max",
            "Custom operations registered: margin_ratio, weighted_average",
            "Custom row-wise rng operation: draw_claim_amounts",
            "Rowwise rng matches observation_rng: True",
            "Repeated and chunked runs identical: True",
            "YAML round-trip with registrations: True",
            "Fresh-process YAML validation failed as documented: True",
            "Unregistered callable serialization rejected: True",
            "Plugin discovery: manual in-process registration only (pre-1.0)",
            "Extensions lab OK",
        ),
    ),
    "lab-04-cli-cookbook.py": (
        "cli-cookbook.md",
        (
            "CLI list-distributions: 17 built-ins",
            "CLI init/validate/exit-code checks: True",
            "CLI run checksum matches Python: True",
            "CLI replay verified: True",
            "CLI graph Mermaid/SVG/PNG and diff: True",
            "CLI sensitivity artifacts: True",
            "CLI fit ranking artifacts: True",
            "CLI scenarios and compare alias: True",
            "CLI schema JSON match: True",
            "CLI export package verified: True",
            "CLI cookbook lab OK",
        ),
    ),
    "lab-05-riskproject-migration.py": (
        "riskproject-migration-lab.md",
        (
            "RiskProject warnings captured: 3",
            "Legacy shared RNG order dependence: True",
            "Legacy eval resamples random nodes: True",
            "Model declaration-order independence: True",
            "Structural conversion: True",
            "Migration YAML round-trip: True",
            "Unsupported decision conversion: ModelValidationError",
            "Unsupported subclass conversion: ModelValidationError",
            "Unsupported positional parameters: ModelValidationError",
            "Deprecated add_decision warning: True",
            "Migration lab OK",
        ),
    ),
}

EXPECTED_DISTRIBUTIONS = {
    "normal",
    "uniform",
    "triangular",
    "pert",
    "lognormal",
    "beta",
    "gamma",
    "weibull",
    "exponential",
    "binomial",
    "poisson",
    "negative_binomial",
    "geometric",
    "discrete",
    "categorical",
    "empirical",
    "histogram",
}

EXPECTED_OPERATIONS = {
    "competing_bids",
    "beats_competing_bids",
    "add",
    "subtract",
    "multiply",
    "divide",
    "power",
    "abs",
    "sqrt",
    "exp",
    "log",
    "floor",
    "minimum",
    "maximum",
    "min",
    "max",
    "sum",
    "mean",
    "clip",
    "where",
    "negate",
    "ceil",
    "round",
    "npv",
    "irr",
}


def _run_checkpoint(script: Path, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def test_appendices_checkpoints_are_standalone_deterministic_and_clean(tmp_path):
    assert EXPECTED_DISTRIBUTIONS <= set(available_distributions())
    assert EXPECTED_OPERATIONS <= set(available_operations())
    assert (APPENDIX_ROOT / "README.md").is_file()

    if (
        os.environ.get("SKRISK_REQUIRE_QUARTO") == "1"
        and shutil.which("quarto") is None
    ):
        pytest.fail(
            "SKRISK_REQUIRE_QUARTO=1 but the Quarto CLI is not installed.",
            pytrace=False,
        )
    for script_name, (doc_name, tokens) in APPENDIX_CHECKPOINTS.items():
        script = APPENDIX_CHECKPOINT_DIR / script_name
        assert script.is_file(), script_name
        doc_path = DOCS_APPENDICES / doc_name
        assert doc_path.is_file(), doc_name
        doc_text = doc_path.read_text(encoding="utf-8")
        assert f"{script_name}" in doc_text, (doc_name, script_name)

        cwd = tmp_path / script_name.removesuffix(".py")
        cwd.mkdir()
        first = _run_checkpoint(script, cwd)
        assert first.returncode == 0, first.stdout + first.stderr
        for token in tokens:
            assert token in first.stdout, (script_name, token, first.stdout)
        if script_name == "lab-04-cli-cookbook.py":
            report_rendered = "skrisk report HTML: rendered" in first.stdout
            report_skipped = (
                "skrisk report HTML: skipped (Quarto unavailable)" in first.stdout
            )
            if shutil.which("quarto") is None:
                assert report_skipped, first.stdout
            else:
                assert report_rendered, first.stdout
            assert report_rendered is not report_skipped, first.stdout
        assert list(cwd.iterdir()) == [], script_name

        second = _run_checkpoint(script, cwd)
        assert second.returncode == 0, second.stdout + second.stderr
        assert second.stdout == first.stdout, script_name
        assert list(cwd.iterdir()) == [], script_name


def test_appendices_docs_cover_every_registered_builtin_and_operation():
    distribution_lab = (DOCS_APPENDICES / "distribution-lab.md").read_text(
        encoding="utf-8"
    )
    expressions_lab = (DOCS_APPENDICES / "expressions-operations-lab.md").read_text(
        encoding="utf-8"
    )
    index = (DOCS_APPENDICES / "index.md").read_text(encoding="utf-8")

    for name in EXPECTED_DISTRIBUTIONS:
        assert name in distribution_lab, name
    for name in EXPECTED_OPERATIONS:
        assert f"`{name}`" in expressions_lab, name

    for script_name in APPENDIX_CHECKPOINTS:
        assert script_name in index, script_name
        assert (APPENDIX_CHECKPOINT_DIR / script_name).is_file(), script_name


def test_lab03_extension_registration_and_yaml_caveats_are_documented():
    text = (DOCS_APPENDICES / "extensions-lab.md").read_text(encoding="utf-8")
    for token in (
        "register_distribution",
        "register_operation",
        "OperationSpec",
        "inverse_cdf_sampling",
        "observation_rng",
        "unknown_distribution",
        "unknown_operation",
        "SerializationError",
        "replace=True",
        "pre-1.0",
    ):
        assert token in text, token


def test_lab05_migration_lab_documents_warning_and_before_after_exercise():
    text = (DOCS_APPENDICES / "riskproject-migration-lab.md").read_text(
        encoding="utf-8"
    )
    for token in (
        "RiskProject is deprecated",
        "v1.0.0",
        "DeprecationWarning",
        "to_model()",
        "Before and after exercise",
        "ModelValidationError",
    ):
        assert token in text, token
