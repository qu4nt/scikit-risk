#!/usr/bin/env python3
"""Appendix C: custom distribution, operations, row-wise rng and YAML caveats."""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import numpy as np
from scipy import stats
from skrisk import (
    Distribution,
    InvalidParameterError,
    Model,
    OperationSpec,
    Poisson,
    SerializationError,
    available_operations,
    distribution_from_dict,
    dumps_model,
    evaluate_expression,
    get_distribution,
    get_operation,
    load_model,
    loads_model,
    observation_rng,
    operation,
    operation_from_dict,
    operation_name,
    operation_to_dict,
    register_distribution,
    register_operation,
    validate_model_file,
)

SEED = 42
NSIM = 120
EULER_GAMMA = 0.5772156649015329


@register_distribution("gumbel_max")
@dataclass(frozen=True)
class GumbelMax(Distribution):
    """Custom Gumbel maximum distribution with location and scale."""

    kind: ClassVar[str] = "gumbel_max"
    location: float = 0.0
    scale: float = 1.0
    lower: float | None = None
    upper: float | None = None

    def _validate_parameters(self) -> None:
        for name in ("location", "scale"):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float, np.number))
                or not math.isfinite(float(value))
            ):
                raise InvalidParameterError(
                    f"{self.kind}: parameter {name!r} must be a finite real number."
                )
        if float(self.scale) <= 0.0:
            raise InvalidParameterError(f"{self.kind}: parameter 'scale' must be > 0.")

    def _make_scipy_dist(self):
        return stats.gumbel_r(loc=float(self.location), scale=float(self.scale))

    def _base_support(self) -> tuple[float, float]:
        return (-math.inf, math.inf)


@operation(
    "margin_ratio",
    parameters=("margin", "revenue"),
    description="Vectorized margin divided by revenue with zero-revenue guard.",
)
def margin_ratio(margin: Any, revenue: Any) -> Any:
    margin_array = np.asarray(margin, dtype=float)
    revenue_array = np.asarray(revenue, dtype=float)
    safe_revenue = np.where(revenue_array == 0.0, 1.0, revenue_array)
    result = np.where(revenue_array == 0.0, np.nan, margin_array / safe_revenue)
    if result.ndim == 0:
        return float(result)
    return result


def weighted_average(values: Any, weights: Any) -> Any:
    return np.average(values, weights=weights, axis=-1)


register_operation(
    "weighted_average",
    weighted_average,
    parameters=("values", "weights"),
    description="Weighted average along the final axis.",
)


@operation(
    "draw_claim_amounts",
    parameters=("count", "severity_scale"),
    description="Draw one ragged claim array per observation with injected rng.",
)
def draw_claim_amounts(
    count: Any,
    severity_scale: Any,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    if rng is None:
        raise InvalidParameterError(
            "draw_claim_amounts requires a deterministic rng; use rowwise=True."
        )
    size = int(count)
    if size <= 0:
        return np.array([], dtype=float)
    return rng.gamma(shape=2.0, scale=float(severity_scale), size=size)


@operation(
    "claim_total",
    parameters=("claims",),
    description="Sum one ragged claim array per observation.",
)
def claim_total(claims: Any) -> float:
    values = np.asarray(claims, dtype=float)
    return float(values.sum()) if values.size else 0.0


def build_model() -> Model:
    model = Model(
        seed=SEED,
        nsim=NSIM,
        metadata={
            "title": "Extension lab",
            "description": "Custom distribution and operations with deterministic rng",
        },
    )
    model.add_input("price", 120.0, "Price per unit")
    model.add_input("unit_cost", 70.0, "Unit cost")
    model.add_input("severity_scale", 50.0, "Gamma claim severity scale")
    model.add_distribution(
        "demand",
        GumbelMax(location=80.0, scale=12.0, lower=40.0, upper=140.0),
        description="Custom truncated Gumbel demand",
    )
    model.add_distribution(
        "claim_count",
        Poisson(lam=2.0),
        description="Number of claims per observation",
    )
    model.add_formula("revenue", "price * demand", "Revenue")
    model.add_formula("margin", "revenue - unit_cost * demand", "Gross margin")
    model.add_operation(
        "margin_ratio",
        "margin_ratio",
        {"margin": "margin", "revenue": "revenue"},
        "Margin divided by revenue via custom operation",
    )
    model.add_operation(
        "claims",
        "draw_claim_amounts",
        {"count": "claim_count", "severity_scale": "severity_scale"},
        "Ragged claim arrays drawn with deterministic per-observation rng",
        rowwise=True,
    )
    model.add_operation(
        "total_claims",
        "claim_total",
        {"claims": "claims"},
        "Total claims for one observation",
        rowwise=True,
    )
    model.add_output_formula(
        "net_profit",
        "margin - total_claims",
        description="Profit after claim costs",
    )
    return model


def main() -> int:
    # Custom distribution registration and contract.
    assert isinstance(distribution_from_dict(GumbelMax(1.0, 2.0).to_dict()), GumbelMax)
    gumbel = GumbelMax(location=10.0, scale=2.0)
    assert math.isclose(
        gumbel.mean(),
        10.0 + 2.0 * EULER_GAMMA,
        rel_tol=1e-9,
        abs_tol=1e-12,
    )
    assert math.isclose(
        gumbel.variance(),
        math.pi**2 / 6.0 * 4.0,
        rel_tol=1e-9,
        abs_tol=1e-12,
    )
    truncated = GumbelMax(location=10.0, scale=2.0, lower=8.0, upper=15.0)
    truncated_samples = truncated.sample(np.random.default_rng(SEED), 2_000)
    assert np.all((truncated_samples >= 8.0) & (truncated_samples <= 15.0))
    assert 8.0 <= truncated.mean() <= 15.0
    assert (
        get_distribution(
            "gumbel_max", {"location": 10.0, "scale": 2.0}, lower=8.0, upper=15.0
        )
        == truncated
    )
    try:
        register_distribution("gumbel_max", GumbelMax)
    except InvalidParameterError as exc:
        assert "already registered" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("duplicate distribution registration must fail")
    register_distribution("gumbel_max", GumbelMax, replace=True)
    try:
        register_distribution("not_a_distribution", object)  # type: ignore[arg-type]
    except InvalidParameterError as exc:
        assert "Distribution subclasses" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("non-Distribution subclass must be rejected")

    # Custom operations and OperationSpec registry metadata.
    assert "margin_ratio" in available_operations()
    assert "weighted_average" in available_operations()
    assert "draw_claim_amounts" in available_operations()
    ratio_spec = get_operation("margin_ratio")
    assert isinstance(ratio_spec, OperationSpec)
    assert ratio_spec.name == "margin_ratio"
    assert ratio_spec.parameters == ("margin", "revenue")
    assert "zero-revenue guard" in ratio_spec.description
    assert operation_name(margin_ratio) == "margin_ratio"
    assert operation_to_dict(ratio_spec) == {"name": "margin_ratio"}
    assert operation_from_dict({"name": "margin_ratio"}) is ratio_spec
    assert OperationSpec.from_dict("margin_ratio") is ratio_spec
    assert ratio_spec.to_reference() == "margin_ratio"
    assert ratio_spec(25.0, 100.0) == 0.25
    assert math.isnan(ratio_spec(25.0, 0.0))
    assert weighted_average([10.0, 20.0], [1.0, 3.0]) == 17.5
    assert get_operation("weighted_average").parameters == ("values", "weights")
    try:
        register_operation("weighted_average", weighted_average)
    except InvalidParameterError as exc:
        assert "already registered" in str(exc)
    else:  # pragma: no cover - defensive
        raise AssertionError("duplicate operation registration must fail")
    register_operation(
        "weighted_average",
        weighted_average,
        replace=True,
        parameters=("values", "weights"),
    )
    assert math.isclose(
        evaluate_expression(
            "weighted_average(values, weights)",
            {"values": [10.0, 20.0], "weights": [1.0, 3.0]},
        ),
        17.5,
    )

    # Custom row-wise callable with deterministic injected rng.
    model = build_model()
    report = model.validate()
    assert report.is_valid, [str(issue) for issue in report.errors]
    first = model.run(chunk_size=17)
    second = model.run()
    chunked = model.run(chunk_size=5)
    np.testing.assert_array_equal(first["net_profit"], second["net_profit"])
    np.testing.assert_array_equal(first["net_profit"], chunked["net_profit"])
    np.testing.assert_array_equal(first["claims"].shape, (NSIM,))
    assert first["claims"].dtype == object
    lengths = np.array([len(item) for item in first["claims"]])
    np.testing.assert_array_equal(lengths, first["claim_count"])
    for index in range(NSIM):
        expected_claims = observation_rng(SEED, "claims", index).gamma(
            shape=2.0,
            scale=50.0,
            size=int(first["claim_count"][index]),
        )
        np.testing.assert_allclose(first["claims"][index], expected_claims)
        np.testing.assert_allclose(first["total_claims"][index], expected_claims.sum())
        np.testing.assert_allclose(first["claims"][index], chunked["claims"][index])
    np.testing.assert_allclose(
        first["net_profit"],
        first["margin"] - first["total_claims"],
    )

    # Python registration makes YAML serialization and same-process loading work.
    yaml_text = dumps_model(model)
    for token in (
        "type: gumbel_max",
        "operation: margin_ratio",
        "operation: draw_claim_amounts",
        "operation: claim_total",
    ):
        assert token in yaml_text, token
    assert "def draw_claim_amounts" not in yaml_text
    reloaded = loads_model(yaml_text)
    assert reloaded.model_hash == model.model_hash
    reloaded_result = reloaded.run(chunk_size=11)
    np.testing.assert_array_equal(reloaded_result["net_profit"], first["net_profit"])
    np.testing.assert_array_equal(reloaded_result["claim_count"], first["claim_count"])

    # Loading/validating in a fresh process without registrations fails clearly.
    with tempfile.TemporaryDirectory(prefix="skrisk-extension-lab-") as raw:
        work = Path(raw)
        cwd = work / "cwd"
        cwd.mkdir()
        model_path = work / "custom-model.yaml"
        model_path.write_text(yaml_text, encoding="utf-8")
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "skrisk",
                "validate",
                str(model_path),
                "--json",
            ],
            cwd=cwd,
            capture_output=True,
            text=True,
            check=False,
        )
        assert completed.returncode == 1, completed.stdout + completed.stderr
        payload = json.loads(completed.stdout)
        assert payload["valid"] is False
        codes = {issue["code"] for issue in payload["errors"]}
        assert {"unknown_distribution", "unknown_operation"} <= codes, codes
        assert list(cwd.iterdir()) == []
        # Same process, registrations already present: validation and load pass.
        assert validate_model_file(model_path).is_valid
        assert load_model(model_path).model_hash == model.model_hash

    # An unregistered Python callable cannot be serialized by name.
    def unregistered_bonus(value: Any) -> Any:
        return value + 5.0

    unsaved = Model(seed=1, nsim=10)
    unsaved.add_input("x", 1.0)
    unsaved.add_output("bonus", unregistered_bonus, ("x",))
    try:
        dumps_model(unsaved)
    except SerializationError as exc:
        message = str(exc)
        assert "unregistered Python callable" in message
        assert "@operation" in message
    else:  # pragma: no cover - defensive
        raise AssertionError("unregistered callable must fail serialization")

    print("Custom distribution registered: gumbel_max")
    print("Custom operations registered: margin_ratio, weighted_average")
    print("Custom row-wise rng operation: draw_claim_amounts")
    print("Rowwise rng matches observation_rng: True")
    print("Repeated and chunked runs identical: True")
    print("YAML round-trip with registrations: True")
    print("Fresh-process YAML validation failed as documented: True")
    print("Unregistered callable serialization rejected: True")
    print("Plugin discovery: manual in-process registration only (pre-1.0)")
    print("Extensions lab OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
