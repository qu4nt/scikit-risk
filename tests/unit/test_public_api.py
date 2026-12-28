import importlib
import importlib.metadata
import importlib.util
import inspect
import types
import warnings
from pathlib import Path

import numpy as np
import pytest
from skrisk import (
    MANIFEST_FORMAT_VERSION,
    Model,
    ReplayVerification,
    RiskProject,
    SimulationResult,
    SummaryResult,
    load_model,
    replay_manifest,
)
from skrisk.exceptions import ModelValidationError

PUBLIC_MODULES = (
    "analytics",
    "backtesting",
    "base",
    "benchmarks",
    "calibration",
    "cli",
    "correlations",
    "dag",
    "distributions",
    "engine",
    "exceptions",
    "expressions",
    "fit",
    "mcp_server",
    "model",
    "operations",
    "reporting",
    "reproducibility",
    "results",
    "risk",
    "rng",
    "sampling",
    "scenarios",
    "schema",
    "sensitivity",
    "services",
    "sobol",
    "ui",
    "utils",
    "validation",
    "visualization",
)
REPO_ROOT = Path(__file__).resolve().parents[2]


def test_top_level_public_api_all_is_sorted_unique_and_complete():
    import skrisk

    exported = list(skrisk.__all__)
    assert exported == sorted(exported)
    assert len(exported) == len(set(exported))
    assert all(isinstance(name, str) and not name.startswith("_") for name in exported)
    assert not any(
        isinstance(getattr(skrisk, name), types.ModuleType) for name in exported
    )
    assert not any(name in exported for name in ("callables", "report", "_frames"))

    missing = [name for name in exported if not hasattr(skrisk, name)]
    assert missing == []
    assert "Model" in exported
    assert "SimulationResult" in exported
    assert "RiskProject" in exported
    assert "load_model" in exported
    assert "replay_manifest" in exported

    namespace: dict[str, object] = {}
    exec("from skrisk import *", namespace)
    imported = {name for name in namespace if name != "__builtins__"}
    assert imported == set(exported)

    assert hasattr(skrisk, "__version__")
    try:
        installed_version = importlib.metadata.version("scikit-risk")
    except importlib.metadata.PackageNotFoundError:  # pragma: no cover
        installed_version = skrisk.__version__
    assert skrisk.__version__ == installed_version

    py_typed = Path(skrisk.__file__).with_name("py.typed")
    assert py_typed.is_file()

    # Implementation-only submodules are not leaked as top-level attributes.
    assert not hasattr(skrisk, "callables")
    assert not hasattr(skrisk, "report")


def test_public_modules_define_clean_all_and_have_no_dynamic_getattr():
    for module_name in PUBLIC_MODULES:
        module = importlib.import_module(f"skrisk.{module_name}")
        assert "__all__" in vars(module), module_name
        names = list(module.__all__)
        assert len(names) == len(set(names)), module_name
        for name in names:
            assert isinstance(name, str) and not name.startswith("_")
            assert hasattr(module, name), f"{module_name}.{name}"
            assert not isinstance(getattr(module, name), types.ModuleType)
        assert "__getattr__" not in vars(module), module_name

        for value in vars(module).values():
            if inspect.isclass(value) and value.__module__ == module.__name__:
                assert "__getattr__" not in vars(value), (
                    f"{module_name}.{value.__name__}"
                )


def test_public_callables_have_typed_signatures_and_docstrings():
    import skrisk

    missing_docstrings: list[str] = []
    missing_annotations: list[str] = []
    for name in skrisk.__all__:
        obj = getattr(skrisk, name)
        if inspect.isfunction(obj):
            if not inspect.getdoc(obj):
                missing_docstrings.append(name)
            signature = inspect.signature(obj)
            if signature.return_annotation is inspect.Signature.empty:
                missing_annotations.append(f"{name}:return")
            for parameter in signature.parameters.values():
                if parameter.annotation is inspect.Parameter.empty:
                    missing_annotations.append(f"{name}:{parameter.name}")
        elif inspect.isclass(obj):
            if not inspect.getdoc(obj):
                missing_docstrings.append(name)
            try:
                signature = inspect.signature(obj)
            except (TypeError, ValueError):  # pragma: no cover - builtins
                continue
            for parameter in signature.parameters.values():
                if (
                    parameter.annotation is inspect.Parameter.empty
                    and parameter.name not in {"self", "cls"}
                ):
                    missing_annotations.append(f"{name}:{parameter.name}")
    assert missing_docstrings == []
    assert missing_annotations == []


def test_key_public_signatures_and_convenience_helper_aliases():
    import skrisk

    assert str(inspect.signature(load_model)) == "(source: 'Any') -> 'Model'"
    assert (
        str(inspect.signature(skrisk.dump_model))
        == "(model: 'Model', target: 'Any') -> 'Any'"
    )
    assert list(inspect.signature(Model.run).parameters)[:6] == [
        "self",
        "nsim",
        "seed",
        "chunk_size",
        "progress",
        "memory_limit_bytes",
    ]
    assert "manifest_path" in inspect.signature(Model.run).parameters
    assert "strict_environment" in inspect.signature(Model.replay).parameters
    assert "verify" in inspect.signature(replay_manifest).parameters
    assert inspect.signature(replay_manifest).parameters["verify"].default is True
    assert (
        inspect.signature(replay_manifest).parameters["strict_environment"].default
        is False
    )
    assert str(inspect.signature(SimulationResult.run_manifest)) == (
        "(self, *, base_directory: 'Any' = None) -> 'dict[str, Any]'"
    )

    assert skrisk.load_model is importlib.import_module("skrisk.schema").load_model
    assert (
        skrisk.replay_manifest
        is importlib.import_module("skrisk.reproducibility").replay_manifest
    )
    assert skrisk.compare_scenarios is skrisk.run_scenarios
    assert skrisk.canonical_model_hash is skrisk.model_hash
    assert (
        skrisk.plot_result
        is importlib.import_module("skrisk.visualization").plot_result
    )
    assert skrisk.sobol is skrisk.sobol_indices
    assert skrisk.global_sensitivity is skrisk.sobol_indices
    assert MANIFEST_FORMAT_VERSION == 1
    assert isinstance(ReplayVerification, type)


def test_explicit_dataframe_accessors_replace_dynamic_forwarding():
    model = Model(seed=5, nsim=100)
    model.add_distribution("x", "normal", {"loc": 0.0, "scale": 1.0})
    model.add_output_formula("y", "x * 2")
    result = model.run()
    summary = result.summary()
    assert isinstance(summary, SummaryResult)
    assert "__getattr__" not in vars(SummaryResult)
    assert summary.loc["y", "mean"] == pytest.approx(
        summary.to_dataframe().loc["y", "mean"]
    )
    assert summary.iloc[0]["mean"] == pytest.approx(
        summary.to_dataframe().iloc[0]["mean"]
    )
    assert list(summary.columns) == list(summary.to_dataframe().columns)
    assert list(summary.index) == list(summary.to_dataframe().index)
    assert summary.shape == summary.to_dataframe().shape
    assert summary.empty is False
    assert summary.size == summary.to_dataframe().size
    assert summary.ndim == 2
    assert len(summary.head(1)) == 1
    assert len(summary.tail(1)) == 1
    assert not summary.describe().empty
    with pytest.raises(AttributeError):
        getattr(summary, "not_a_dataframe_method")

    risk = result.risk_metrics(nodes=["y"], confidence_levels=(0.95,))
    assert risk.loc["y", "var_95"] == pytest.approx(risk["y"].var["0.95"])
    assert risk.iloc[0]["cvar_95"] == pytest.approx(risk["y"].cvar["0.95"])
    assert not hasattr(risk["y"], "var_95")

    comparison = model.run_scenarios({"base": {}, "high": {"inputs": {}}})
    assert comparison.loc[("base", "y"), "mean"] == pytest.approx(
        comparison.to_dataframe().loc[("base", "y"), "mean"]
    )
    assert "__getattr__" not in vars(type(comparison))


def test_riskproject_deprecation_warnings_point_to_caller(tmp_path):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        project = RiskProject(seed=3, nsim=10)

    deprecations = [
        item for item in caught if issubclass(item.category, DeprecationWarning)
    ]
    assert len(deprecations) == 1
    warning = deprecations[0]
    message = str(warning.message)
    assert "RiskProject is deprecated" in message
    assert "skrisk.Model" in message
    assert "v1.0.0" in message
    assert "migrating-from-riskproject" in message
    assert warning.filename == __file__
    assert warning.lineno > 0

    class SubProject(RiskProject):
        pass

    with pytest.warns(
        DeprecationWarning, match=r"RiskProject is deprecated.*skrisk\.Model"
    ):
        subclass_project = SubProject(seed=1, nsim=4)
    assert subclass_project.seed == 1

    project.add_random("x", "triangular", {"left": 0, "mode": 1, "right": 2})
    project.eval("x")
    with pytest.warns(
        DeprecationWarning, match=r"generate_histogram.*v1\.0\.0.*migration guide"
    ):
        project.generate_histogram("x", file_path=tmp_path)
    with pytest.warns(
        DeprecationWarning, match=r"generate_piechart.*v1\.0\.0.*migration guide"
    ):
        project.generate_piechart("x", file_path=tmp_path)

    with pytest.warns(DeprecationWarning, match=r"add_decision.*v1\.0\.0"):
        project.add_decision("decision", ("x",), lambda x: x, {})
    with pytest.warns(DeprecationWarning, match=r"RiskProject\.run.*Model\.run"):
        assert project.run() is None

    with pytest.raises(ValueError, match="generate_stats"):
        project.print_stats("x")


def test_riskproject_to_model_adapter_and_conversion_errors():
    def double(price):
        return price * 2

    def add(a, b):
        return a + b

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        legacy = RiskProject(seed=7, nsim=12)
        legacy.add_input("price", 10.0)
        legacy.add_formula("double", "price * 2")
        legacy.add_goal("revenue", double, ("price",))
        legacy.add_operation("sum", add, {"a": "price", "b": "price"})
        legacy.add_goal("total", "add", ("price", "price"))

    model = legacy.to_model(metadata={"converted": True})
    assert isinstance(model, Model)
    assert model.seed == 7
    assert model.nsim == 12
    assert model.metadata == {"converted": True}
    result = model.run()
    assert result["revenue"] == 20.0
    assert result["double"] == 20.0
    assert result["total"] == 20.0
    assert result["sum"] == 20.0
    assert result["price"] == 10.0

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)

        class LegacyOp(RiskProject):
            def multiply(self, x):
                return x * 3

        subclass = LegacyOp(seed=1, nsim=4)
        subclass.add_input("x", 2)
        subclass.add_goal("y", "multiply", ("x",))
        decision_project = RiskProject(seed=1, nsim=4)
        decision_project.add_input("x", 2)
        decision_project.add_decision("choice", ("x",), lambda x: x > 0, {})
        unknown_project = RiskProject(seed=1, nsim=4)
        unknown_project.add_node("mystery", node_type="mystery")

    with pytest.raises(ModelValidationError, match="subclass method"):
        subclass.to_model()
    with pytest.raises(ModelValidationError, match="decision node"):
        decision_project.to_model()
    with pytest.raises(ModelValidationError, match="mystery"):
        unknown_project.to_model()


def test_miller_migration_guide_equivalent_v2_model_preserves_functionality():
    path = REPO_ROOT / "examples" / "miller_rowwise.py"
    spec = importlib.util.spec_from_file_location("miller_rowwise_for_api_test", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    result = module.run_example(seed=42, nsim=200)
    module.validate_result(result)
    assert result.output_names == ("profit",)
    assert result["profit"].shape == (200,)
    assert np.isfinite(result["profit"]).all()
    assert result["win_contract"].dtype == np.dtype(bool)
    assert result["competing_bids"].dtype == object
    assert np.array_equal(
        np.array([len(item) for item in result["competing_bids"]]),
        result["num_competitors"],
    )
    assert result.summary().loc["profit", "mean"] == pytest.approx(
        float(result["profit"].mean())
    )
    assert result.risk_metrics(nodes=["profit"], tail="lower")["profit"].var_at(
        0.95
    ) <= float(np.quantile(result["profit"], 0.95))

    # The guide documents the legacy subclassing form and the v2 replacement.
    guide = (REPO_ROOT / "docs" / "guides" / "migrating-from-riskproject.md").read_text(
        encoding="utf-8"
    )
    assert "class ContractBidding(RiskProject)" in guide
    assert (
        "def competing_bids(param_competitors, num_competitors, base_bid, rng)" in guide
    )
    assert "model.add_output_formula(" in guide
    assert "examples/miller_rowwise.py" in guide
    assert "RiskProject.to_model()" in guide

    public_api_guide = (REPO_ROOT / "docs" / "guides" / "public-api.md").read_text(
        encoding="utf-8"
    )
    assert "`Model`" in public_api_guide
    assert "__all__" in public_api_guide
    assert "ADR-0004" in public_api_guide
    assert "py.typed" in public_api_guide
