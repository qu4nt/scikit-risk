import json

import numpy as np
import pandas as pd
import pytest
from skrisk import (
    ExportArtifacts,
    InvalidParameterError,
    Model,
    Normal,
    SimulationResult,
    export_csv,
    export_parquet,
    export_results,
    export_risk_metrics,
    export_samples,
    export_summary,
    metadata_payload,
    risk_metrics_dataframe,
    samples_dataframe,
    summary_dataframe,
    write_risk_metrics,
    write_samples,
    write_summary,
)


def _model_result(seed=7, nsim=40):
    model = Model(
        seed=seed,
        nsim=nsim,
        metadata={"name": "export-demo", "title": "Export Demo"},
    )
    model.add_input("threshold", 0.0, "Threshold")
    model.add_distribution("x", Normal(mu=0.0, sigma=1.0))
    model.add_operation(
        "above",
        lambda x, threshold: x > threshold,
        ("x", "threshold"),
        description="Above threshold",
    )
    model.add_output_formula("profit", "x * 10 + 2", description="Profit")
    return model.run()


def test_samples_summary_and_risk_metric_dataframes_preserve_nodes_and_dtypes():
    result = _model_result()
    samples = samples_dataframe(result)
    assert list(samples.columns) == ["threshold", "x", "above", "profit"]
    assert samples.index.tolist() == list(range(40))
    assert samples["threshold"].dtype == np.dtype("float64")
    assert samples["x"].dtype == np.dtype("float64")
    assert samples["above"].dtype == np.dtype("bool")
    assert samples["profit"].dtype == np.dtype("float64")
    np.testing.assert_array_equal(samples["x"].to_numpy(), result["x"])
    np.testing.assert_array_equal(samples["above"].to_numpy(), result["above"])
    assert result.to_dataframe().equals(samples)
    selected = samples_dataframe(result, nodes=["profit"])
    assert list(selected.columns) == ["profit"]
    assert samples_dataframe(result, nodes="profit").equals(selected)

    summary = summary_dataframe(result)
    assert list(summary.index) == ["profit"]
    assert summary.loc["profit", "mean"] == pytest.approx(
        float(result["profit"].mean())
    )
    assert "mean_ci_lower" in summary.columns
    assert summary_dataframe(result, nodes=["x"]).loc["x", "valid_count"] == 40

    risk = risk_metrics_dataframe(result, confidence_levels=(0.90, 0.95))
    assert list(risk.index) == ["profit"]
    assert risk.loc["profit", "var_95"] == pytest.approx(
        result.risk_metrics(nodes=["profit"])["profit"].var_at(0.95)
    )
    assert "cvar_90" in risk.columns
    assert "label" in risk.columns

    payload = metadata_payload(result)
    assert payload["metadata"]["name"] == "export-demo"
    assert payload["node_metadata"]["x"]["distribution"] == "normal"
    assert payload["node_metadata"]["profit"]["node_type"] == "output"
    assert payload["seed"] == 7
    assert payload["nsim"] == 40
    assert payload["result_checksum"] == result.result_checksum
    assert payload["result_checksums"] == result.result_checksums
    assert payload["outputs"] == ["profit"]
    json.dumps(payload, allow_nan=False)

    with pytest.raises(InvalidParameterError, match="Unknown node"):
        samples_dataframe(result, nodes=["missing"])
    with pytest.raises(InvalidParameterError, match="At least one node"):
        samples_dataframe(result, nodes=[])


def test_object_and_scalar_nodes_export_deterministically_and_preserve_names():
    result = SimulationResult(
        {
            "points": np.array(
                [np.array([1, 2]), np.array([3]), np.array([])],
                dtype=object,
            ),
            "flag": np.array([True, False, True]),
            "constant": 5,
        },
        metadata={"title": "Ragged export"},
        node_metadata={"points": {"node_type": "operation"}},
        outputs=("points", "flag"),
        nsim=3,
        seed=2,
    )
    samples = samples_dataframe(result)
    assert list(samples.columns) == ["points", "flag", "constant"]
    assert samples["flag"].dtype == np.dtype("bool")
    assert samples["constant"].tolist() == [5, 5, 5]
    assert json.loads(samples["points"].iloc[0]) == [1, 2]
    assert json.loads(samples["points"].iloc[1]) == [3]
    assert json.loads(samples["points"].iloc[2]) == []

    with pytest.raises(InvalidParameterError, match="expected a 1-D"):
        bad = SimulationResult(
            {"bad": np.ones((2, 2))},
            nsim=2,
        )
        samples_dataframe(bad)
    with pytest.raises(InvalidParameterError, match="does not match nsim"):
        mismatch = SimulationResult(
            {"bad": np.ones(5)},
            nsim=2,
        )
        samples_dataframe(mismatch)


def test_export_results_writes_explicit_csv_bundle_with_metadata_and_manifest(
    tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    result = _model_result()
    output_dir = tmp_path / "exports-csv"
    artifacts = export_results(
        result,
        output_dir,
        include_risk_metrics=True,
        include_manifest=True,
        confidence_levels=(0.95,),
    )
    assert isinstance(artifacts, ExportArtifacts)
    assert artifacts.output_dir == output_dir
    assert artifacts.formats == ("csv",)
    expected_names = {
        "samples.csv",
        "summary.csv",
        "risk_metrics.csv",
        "metadata.json",
        "manifest.json",
    }
    assert set(artifacts.files) == expected_names
    for name in expected_names:
        assert artifacts.files[name].is_file()
    assert artifacts.to_dict()["files"]["samples.csv"] == str(
        output_dir / "samples.csv"
    )
    assert list(tmp_path.iterdir()) == [output_dir]

    samples = pd.read_csv(output_dir / "samples.csv")
    assert list(samples.columns) == ["threshold", "x", "above", "profit"]
    assert len(samples) == 40
    assert samples["above"].dtype == bool
    assert samples["profit"].iloc[0] == pytest.approx(float(result["profit"][0]))

    summary = pd.read_csv(output_dir / "summary.csv")
    assert list(summary["node"]) == ["profit"]
    assert summary.loc[0, "mean"] == pytest.approx(float(result["profit"].mean()))

    risk = pd.read_csv(output_dir / "risk_metrics.csv")
    assert risk.loc[0, "node"] == "profit"
    assert "var_95" in risk.columns
    assert risk.loc[0, "var_95"] == pytest.approx(
        result.risk_metrics(nodes=["profit"])["profit"].var_at(0.95)
    )

    metadata = json.loads((output_dir / "metadata.json").read_text(encoding="utf-8"))
    assert metadata["metadata"]["title"] == "Export Demo"
    assert metadata["node_metadata"]["profit"]["node_type"] == "output"
    assert metadata["result_checksum"] == result.result_checksum
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["model_hash"] == result.model_hash
    assert manifest["result_checksum"] == result.result_checksum
    assert manifest["model"]["hash"] == result.model_hash


def test_export_results_selection_formats_methods_and_file_conflicts(tmp_path):
    result = _model_result()
    selected_dir = tmp_path / "selected"
    selected = result.export_results(
        selected_dir,
        nodes=["profit"],
        include_summary=False,
        include_metadata=False,
    )
    assert set(selected.files) == {"samples.csv"}
    assert list(pd.read_csv(selected.files["samples.csv"]).columns) == ["profit"]

    summary_only = export_results(
        result,
        tmp_path / "summary-only",
        formats="csv",
        include_samples=False,
        include_metadata=False,
        summary_kwargs={"percentiles": (0.25, 0.75)},
    )
    assert set(summary_only.files) == {"summary.csv"}
    summary_frame = pd.read_csv(summary_only.files["summary.csv"])
    assert "p25" in summary_frame.columns
    assert "p75" in summary_frame.columns

    with pytest.raises(InvalidParameterError, match="No export artifacts selected"):
        export_results(
            result,
            tmp_path / "nothing",
            include_samples=False,
            include_summary=False,
            include_metadata=False,
        )
    with pytest.raises(InvalidParameterError, match="Unsupported export format"):
        export_results(result, tmp_path / "bad", formats="xml")

    existing_dir = tmp_path / "existing"
    first = export_results(result, existing_dir)
    assert first.files["samples.csv"].is_file()
    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        export_results(result, existing_dir, overwrite=False)
    assert export_results(result, existing_dir, overwrite=True).files

    file_path = tmp_path / "not-a-directory"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(NotADirectoryError, match="not a directory"):
        export_results(result, file_path)

    # Explicit single-table file helpers and aliases.
    assert write_samples(result, tmp_path / "one-samples.csv") == (
        tmp_path / "one-samples.csv"
    )
    assert export_samples(result, tmp_path / "two-samples.csv").is_file()
    assert write_summary(result, tmp_path / "one-summary.csv").is_file()
    assert export_summary(result, tmp_path / "two-summary.csv").is_file()
    assert write_risk_metrics(result, tmp_path / "one-risk.csv").is_file()
    assert export_risk_metrics(result, tmp_path / "two-risk.csv").is_file()
    assert result.export_samples(tmp_path / "method-samples.csv").is_file()
    assert result.export_summary(tmp_path / "method-summary.csv").is_file()
    assert result.export_risk_metrics(tmp_path / "method-risk.csv").is_file()
    assert isinstance(result.export_csv(tmp_path / "method-csv").files, dict)
    with pytest.raises(InvalidParameterError, match="Cannot infer export format"):
        write_samples(result, tmp_path / "samples.unknown")
    with pytest.raises(InvalidParameterError, match="accepts one format"):
        write_samples(result, tmp_path / "samples-both", format="both")
    with pytest.raises(InvalidParameterError, match="does not match format"):
        write_samples(result, tmp_path / "samples.parquet", format="csv")
    assert write_samples(result, tmp_path / "explicit-format", format="csv") == (
        tmp_path / "explicit-format.csv"
    )
    samples_dir = tmp_path / "samples-dir"
    samples_dir.mkdir()
    assert write_samples(result, samples_dir) == samples_dir / "samples.csv"


def test_export_parquet_preserves_dtypes_and_optional_dependency_errors(
    tmp_path, monkeypatch
):
    result = _model_result(seed=11, nsim=25)
    pytest.importorskip("pyarrow")
    output_dir = tmp_path / "exports-parquet"
    artifacts = export_parquet(
        result,
        output_dir,
        include_risk_metrics=True,
        include_metadata=True,
        confidence_levels=(0.95,),
    )
    assert artifacts.formats == ("parquet",)
    assert set(artifacts.files) == {
        "samples.parquet",
        "summary.parquet",
        "risk_metrics.parquet",
        "metadata.json",
    }
    samples = pd.read_parquet(output_dir / "samples.parquet")
    assert list(samples.columns) == ["threshold", "x", "above", "profit"]
    assert samples["threshold"].dtype == np.dtype("float64")
    assert samples["x"].dtype == np.dtype("float64")
    assert samples["above"].dtype == np.dtype("bool")
    assert samples["profit"].dtype == np.dtype("float64")
    np.testing.assert_array_equal(samples["profit"].to_numpy(), result["profit"])
    summary = pd.read_parquet(output_dir / "summary.parquet")
    assert list(summary["node"]) == ["profit"]
    assert summary.loc[0, "mean"] == pytest.approx(float(result["profit"].mean()))
    risk = pd.read_parquet(output_dir / "risk_metrics.parquet")
    assert "var_95" in risk.columns

    combined_dir = tmp_path / "combined"
    combined = export_csv(result, combined_dir)
    assert combined.formats == ("csv",)
    assert export_results(result, tmp_path / "both", formats="both").formats == (
        "csv",
        "parquet",
    )
    assert (tmp_path / "both" / "samples.csv").is_file()
    assert (tmp_path / "both" / "samples.parquet").is_file()
    assert result.export_parquet(tmp_path / "method-parquet").files

    import skrisk.export as export_module

    def no_pyarrow():
        raise ImportError(
            "Writing Parquet files requires the optional 'pyarrow' dependency. "
            'Install it with: uv add "scikit-risk[parquet]".'
        )

    monkeypatch.setattr(export_module, "_require_parquet", no_pyarrow)
    with pytest.raises(ImportError, match=r"pyarrow.*scikit-risk\[parquet\]"):
        export_parquet(result, tmp_path / "missing-dep")
    with pytest.raises(ImportError, match=r"pyarrow"):
        export_results(result, tmp_path / "missing-both", formats="both")
    with pytest.raises(ImportError, match=r"pyarrow"):
        write_samples(result, tmp_path / "samples.parquet")
    assert not (tmp_path / "missing-dep").exists()


def test_metadata_and_csv_exports_are_deterministic(tmp_path):
    first_result = _model_result(seed=9, nsim=20)
    second_result = _model_result(seed=9, nsim=20)
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first = export_results(
        first_result,
        first_dir,
        include_risk_metrics=True,
        confidence_levels=(0.90, 0.95),
    )
    second = export_results(
        second_result,
        second_dir,
        include_risk_metrics=True,
        confidence_levels=(0.90, 0.95),
    )
    assert first.files.keys() == second.files.keys()
    for name in (
        "samples.csv",
        "summary.csv",
        "risk_metrics.csv",
        "metadata.json",
    ):
        assert (first_dir / name).read_bytes() == (second_dir / name).read_bytes()
    payload = metadata_payload(first_result)
    assert "timestamps" not in payload["provenance"]
    with_timestamps = metadata_payload(first_result, include_timestamps=True)
    assert "timestamps" in with_timestamps["provenance"]
    assert "timestamps" not in metadata_payload(second_result)["provenance"]
