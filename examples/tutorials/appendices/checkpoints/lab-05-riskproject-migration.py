#!/usr/bin/env python3
"""Appendix E: legacy RiskProject warnings, behavior differences and migration."""

from __future__ import annotations

import contextlib
import io
import tempfile
import warnings
from pathlib import Path
from typing import Any

import numpy as np
from skrisk import (
    Model,
    ModelValidationError,
    RiskProject,
    Triangular,
    dump_model,
    load_model,
    loads_model,
)

SEED = 42
NSIM = 2_000
ANALYTIC_MEAN = (
    10_500.0 - (9_000.0 + 10_000.0 + 15_000.0) / 3.0 - (300.0 + 350.0 + 500.0) / 3.0
)


def _build_legacy_project() -> RiskProject:
    project = RiskProject(seed=SEED, nsim=NSIM)
    project.add_input("my_bid", 10_500.0, "Miller's bid")
    project.add_random(
        "project_cost",
        "triangular",
        {"left": 9_000.0, "mode": 10_000.0, "right": 15_000.0},
    )
    project.add_random(
        "bid_cost",
        "triangular",
        {"left": 300.0, "mode": 350.0, "right": 500.0},
    )
    project.add_formula("gross_margin", "my_bid - project_cost")
    project.add_goal("profit", "subtract", ("gross_margin", "bid_cost"))
    return project


def _build_v2_model(*, reverse_declaration: bool = False) -> Model:
    model = Model(seed=SEED, nsim=100)
    if reverse_declaration:
        model.add_output_formula("profit", "gross_margin - bid_cost")
        model.add_formula("gross_margin", "my_bid - project_cost")
        model.add_distribution(
            "bid_cost",
            Triangular(left=300.0, mode=350.0, right=500.0),
        )
        model.add_distribution(
            "project_cost",
            Triangular(left=9_000.0, mode=10_000.0, right=15_000.0),
        )
        model.add_input("my_bid", 10_500.0)
    else:
        model.add_input("my_bid", 10_500.0)
        model.add_distribution(
            "project_cost",
            Triangular(left=9_000.0, mode=10_000.0, right=15_000.0),
        )
        model.add_distribution(
            "bid_cost",
            Triangular(left=300.0, mode=350.0, right=500.0),
        )
        model.add_formula("gross_margin", "my_bid - project_cost")
        model.add_output_formula("profit", "gross_margin - bid_cost")
    return model


def _legacy_draws_in_order(order: tuple[str, ...]) -> dict[str, Any]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        project = RiskProject(seed=SEED, nsim=100)
        project.add_random(
            "project_cost",
            "triangular",
            {"left": 9_000.0, "mode": 10_000.0, "right": 15_000.0},
        )
        project.add_random(
            "bid_cost",
            "triangular",
            {"left": 300.0, "mode": 350.0, "right": 500.0},
        )
        return {name: project.eval(name) for name in order}


def main() -> int:
    # Capture construction, run and legacy plotting deprecation warnings.
    with tempfile.TemporaryDirectory(prefix="skrisk-migration-lab-") as raw:
        work = Path(raw)
        plot_dir = work / "legacy-plots"
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            legacy = _build_legacy_project()
            legacy_run_result = legacy.run()
            legacy_profit = legacy.eval("profit")
            cached_profit = legacy.eval("profit")
            with contextlib.redirect_stdout(io.StringIO()):
                legacy.generate_histogram("profit", file_path=plot_dir)

        assert legacy_run_result is None
        # Legacy eval traverses nodes again and resamples shared random nodes.
        assert not np.array_equal(legacy_profit, cached_profit)
        np.testing.assert_array_equal(legacy.nodes["profit"]["value"], cached_profit)
        assert legacy_profit.shape == (NSIM,)
        assert np.isfinite(legacy_profit).all()
        assert Path(legacy.last_generated_graphic).is_file()

        deprecations = [
            warning
            for warning in caught
            if issubclass(warning.category, DeprecationWarning)
        ]
        messages = [str(warning.message) for warning in deprecations]
        construction_message = next(
            message for message in messages if "RiskProject is deprecated" in message
        )
        assert "skrisk.Model" in construction_message
        assert "v1.0.0" in construction_message
        assert "migrating-from-riskproject" in construction_message
        assert any(
            "RiskProject.run" in message and "Model.run()" in message
            for message in messages
        )
        assert any("RiskProject.generate_histogram" in message for message in messages)
        assert len(deprecations) >= 3
        assert legacy.seed == SEED
        assert legacy.nsim == NSIM

        # Legacy shared RNG depends on evaluation order.
        forward = _legacy_draws_in_order(("project_cost", "bid_cost"))
        backward = _legacy_draws_in_order(("bid_cost", "project_cost"))
        assert not np.array_equal(forward["project_cost"], backward["project_cost"])
        assert not np.array_equal(forward["bid_cost"], backward["bid_cost"])

        # v2 per-node streams are independent of declaration order.
        forward_model = _build_v2_model()
        reverse_model = _build_v2_model(reverse_declaration=True)
        forward_result = forward_model.run()
        reverse_result = reverse_model.run()
        np.testing.assert_array_equal(
            forward_result["profit"], reverse_result["profit"]
        )
        np.testing.assert_array_equal(
            forward_result["project_cost"], reverse_result["project_cost"]
        )

        # Structural conversion to a declarative v2 Model.
        migrated = legacy.to_model(
            metadata={
                "title": "Migrated bidding model",
                "provenance": {"migrated_from": "RiskProject.to_model()"},
            }
        )
        assert isinstance(migrated, Model)
        assert migrated.seed == SEED
        assert migrated.nsim == NSIM
        assert migrated.metadata == {
            "title": "Migrated bidding model",
            "provenance": {"migrated_from": "RiskProject.to_model()"},
        }
        report = migrated.validate()
        assert report.is_valid, [str(issue) for issue in report.errors]
        assert migrated.output_names == ("profit",)
        assert set(legacy.nodes) == set(migrated.node_names)

        migrated_result = migrated.run()
        migrated_profit = migrated_result["profit"]
        assert migrated_profit.shape == (NSIM,)
        assert np.isfinite(migrated_profit).all()
        legacy_mean = float(np.mean(legacy_profit))
        migrated_mean = float(np.mean(migrated_profit))
        assert abs(legacy_mean - ANALYTIC_MEAN) < 150.0
        assert abs(migrated_mean - ANALYTIC_MEAN) < 150.0
        assert abs(legacy_mean - migrated_mean) < 150.0
        assert not np.array_equal(legacy_profit, migrated_profit)

        # Converted model is portable YAML and deterministic across reload.
        yaml_text = migrated.to_yaml()
        assert "type: triangular" in yaml_text
        restored = loads_model(yaml_text)
        assert restored.model_hash == migrated.model_hash
        restored_result = restored.run()
        np.testing.assert_allclose(
            restored_result["profit"], migrated_profit, rtol=1e-9, atol=1e-9
        )
        model_path = work / "migrated.yaml"
        dump_model(migrated, model_path)
        loaded = load_model(model_path)
        assert loaded.model_hash == migrated.model_hash

        # Unsupported conversion cases fail with actionable errors and warnings.
        with warnings.catch_warnings(record=True) as decision_warnings:
            warnings.simplefilter("always")
            decision_project = RiskProject(seed=1, nsim=10)
            decision_project.add_input("x", 2.0)
            decision_project.add_decision("choose", ("x",), lambda x: x > 0, {})
        assert any(
            "RiskProject.add_decision" in str(item.message)
            for item in decision_warnings
        )
        try:
            decision_project.to_model()
        except ModelValidationError as exc:
            assert "decision node" in str(exc)
            assert "where(" in str(exc)
        else:  # pragma: no cover - defensive
            raise AssertionError("decision node conversion must fail")

        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)

            class LegacyOperationProject(RiskProject):
                def scale(self, value: Any) -> Any:
                    return value * 3.0

            subclass_project = LegacyOperationProject(seed=1, nsim=10)
            subclass_project.add_input("x", 2.0)
            subclass_project.add_goal("y", "scale", ("x",))
            positional_project = RiskProject(seed=1, nsim=5)
            positional_project.add_random(
                "cost",
                "triangular",
                [9_000.0, 10_000.0, 15_000.0],  # type: ignore[arg-type]
            )

        try:
            subclass_project.to_model()
        except ModelValidationError as exc:
            assert "subclass method" in str(exc)
            assert "@skrisk.operation" in str(exc)
        else:  # pragma: no cover - defensive
            raise AssertionError("subclass operation conversion must fail")

        try:
            positional_project.to_model()
        except ModelValidationError as exc:
            assert "positional distribution parameters" in str(exc)
        else:  # pragma: no cover - defensive
            raise AssertionError("positional parameters conversion must fail")

        assert list(work.iterdir())  # temp artifacts live only inside work
    print(f"RiskProject warnings captured: {len(deprecations)}")
    print(f"Legacy profit mean: {legacy_mean:.1f}")
    print(f"Migrated Model profit mean: {migrated_mean:.1f}")
    print("Legacy shared RNG order dependence: True")
    print("Legacy eval resamples random nodes: True")
    print("Model declaration-order independence: True")
    print("Structural conversion: True")
    print("Migration YAML round-trip: True")
    print("Unsupported decision conversion: ModelValidationError")
    print("Unsupported subclass conversion: ModelValidationError")
    print("Unsupported positional parameters: ModelValidationError")
    print("Deprecated add_decision warning: True")
    print("Migration lab OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
