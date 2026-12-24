import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from skrisk.cli import EXIT_ERROR, EXIT_OK, EXIT_USAGE, app
from skrisk.reproducibility import write_run_manifest
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parents[2]


def _runner() -> CliRunner:
    return CliRunner()


def _write_sensitivity_model(path: Path) -> None:
    path.write_text(
        """
format_version: 1
metadata:
  name: sensitivity-cli
seed: 11
nsim: 120
sampling: monte_carlo
inputs:
  unit_price:
    value: 10.0
distributions:
  demand:
    type: normal
    parameters:
      mu: 100.0
      sigma: 10.0
  cost:
    type: normal
    parameters:
      mu: 5.0
      sigma: 1.0
outputs:
  profit:
    expression: unit_price * demand - cost * demand
    description: Profit output
scenarios:
  base:
    description: Base case
    weight: 1.0
  high_price:
    description: Higher unit price
    inputs:
      unit_price: 12.0
    weight: 2.0
  expensive_cost:
    description: Higher cost mean
    distributions:
      cost:
        mu: 6.0
    settings:
      seed: 21
      nsim: 80
    weight: 1.0
""".lstrip(),
        encoding="utf-8",
    )


def _write_fit_data(path: Path, *, headerless: bool = False) -> None:
    rng = np.random.default_rng(42)
    samples = rng.normal(loc=10.0, scale=2.0, size=3000)
    frame = pd.DataFrame({"value": samples})
    frame.to_csv(path, index=False, header=not headerless)


def test_cli_sensitivity_local_sobol_tornado_exports_and_flags(tmp_path):
    model_path = tmp_path / "model.yaml"
    _write_sensitivity_model(model_path)
    runner = _runner()

    local = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--seed",
            "7",
            "--nsim",
            "90",
            "--sampler",
            "lhs",
            "--json",
        ],
    )
    assert local.exit_code == EXIT_OK, local.stderr
    local_payload = json.loads(local.stdout)
    assert local_payload["status"] == "ok"
    assert local_payload["method"] == "local"
    assert local_payload["output"] == "profit"
    assert local_payload["seed"] == 7
    assert local_payload["nsim"] == 90
    assert local_payload["sampling_method"] == "latin_hypercube"
    assert set(local_payload["factors"]) == {"demand", "cost"}
    assert "demand" in local_payload["results"]
    assert "spearman" in local_payload["results"]["demand"]
    assert local_payload["r_squared"] is not None
    assert local_payload["result_checksum"]
    assert local_payload["model_hash"]

    output_dir = tmp_path / "sensitivity-out"
    sobol = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--method",
            "sobol",
            "--nsim",
            "32",
            "--seed",
            "5",
            "--sampler",
            "sobol",
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert sobol.exit_code == EXIT_OK, sobol.stderr
    sobol_payload = json.loads(sobol.stdout)
    assert sobol_payload["method"] == "sobol"
    assert sobol_payload["output"] == "profit"
    assert sobol_payload["nsim"] == 32
    assert sobol_payload["sampling_method"] == "sobol"
    assert sobol_payload["seed"] == 5
    assert sobol_payload["n_evaluations"] == 32 * (2 + 2)
    assert set(sobol_payload["factors"]) == {"demand", "cost"}
    assert set(sobol_payload["results"]) == {"demand", "cost"}
    assert "first_order" in sobol_payload["results"]["demand"]
    assert "total_effect" in sobol_payload["results"]["demand"]
    assert sobol_payload["manifest"]["sampling_method"] == "sobol"
    assert (output_dir / "sensitivity.json").is_file()
    assert (output_dir / "sensitivity.csv").is_file()
    assert set(sobol_payload["files"]) == {"json", "csv"}
    written = json.loads((output_dir / "sensitivity.json").read_text(encoding="utf-8"))
    assert written["method"] == "sobol"
    assert written["nsim"] == 32
    table = pd.read_csv(output_dir / "sensitivity.csv")
    assert set(table["factor"]) == {"demand", "cost"}
    assert "first_order" in table.columns

    tornado = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--method",
            "tornado",
            "--nsim",
            "30",
            "--seed",
            "9",
        ],
    )
    assert tornado.exit_code == EXIT_OK, tornado.stderr
    assert "Tornado sensitivity" in tornado.stdout
    assert "Factor" in tornado.stdout
    assert "Swing" in tornado.stdout

    human = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--seed",
            "3",
            "--nsim",
            "40",
        ],
    )
    assert human.exit_code == EXIT_OK, human.stderr
    assert "Local sensitivity" in human.stdout
    assert "Spearman" in human.stdout
    assert "Regression R^2" in human.stdout

    csv_path = tmp_path / "custom-sensitivity.csv"
    explicit_csv = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--nsim",
            "30",
            "--csv",
            str(csv_path),
            "--json",
        ],
    )
    assert explicit_csv.exit_code == EXIT_OK
    assert csv_path.is_file()
    assert json.loads(explicit_csv.stdout)["files"] == {"csv": str(csv_path)}


def test_cli_sensitivity_errors_and_filters(tmp_path):
    model_path = tmp_path / "model.yaml"
    _write_sensitivity_model(model_path)
    runner = _runner()

    factors = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--factors",
            "demand,cost",
            "--nsim",
            "25",
            "--json",
        ],
    )
    assert factors.exit_code == EXIT_OK
    payload = json.loads(factors.stdout)
    assert set(payload["factors"]) == {"demand", "cost"}
    assert "unit_price" not in payload["results"]

    unknown_method = runner.invoke(
        app,
        ["sensitivity", str(model_path), "--method", "bogus", "--json"],
    )
    assert unknown_method.exit_code == EXIT_ERROR
    assert "Unknown sensitivity method" in json.loads(unknown_method.stdout)["error"]

    unknown_factor = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--factors",
            "not_a_factor",
            "--nsim",
            "10",
            "--json",
        ],
    )
    assert unknown_factor.exit_code == EXIT_ERROR
    assert json.loads(unknown_factor.stdout)["status"] == "error"

    unknown_node = runner.invoke(
        app,
        [
            "sensitivity",
            str(model_path),
            "--node",
            "missing",
            "--nsim",
            "10",
            "--json",
        ],
    )
    assert unknown_node.exit_code == EXIT_ERROR
    assert "Unknown output node" in json.loads(unknown_node.stdout)["error"]

    missing_model = runner.invoke(
        app,
        ["sensitivity", str(tmp_path / "missing.yaml"), "--json"],
    )
    assert missing_model.exit_code == EXIT_ERROR
    assert "not found" in json.loads(missing_model.stdout)["error"]

    missing_argument = runner.invoke(app, ["sensitivity", "--json"])
    assert missing_argument.exit_code == EXIT_USAGE
    assert json.loads(missing_argument.stdout)["status"] == "error"


def test_cli_fit_success_exports_and_human_table(tmp_path):
    data_path = tmp_path / "samples.csv"
    _write_fit_data(data_path)
    runner = _runner()
    output_dir = tmp_path / "fit-out"
    result = runner.invoke(
        app,
        [
            "fit",
            str(data_path),
            "--column",
            "value",
            "--candidates",
            "normal,gamma",
            "--seed",
            "7",
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["n_observations"] == 3000
    assert payload["column"] == "value"
    assert payload["best"]["distribution"] == "normal"
    assert {item["distribution"] for item in payload["results"]} == {"normal", "gamma"}
    assert payload["results"][0]["distribution"] == "normal"
    assert payload["best"]["parameters"]["mu"] == pytest.approx(10.0, abs=0.15)
    assert payload["best"]["parameters"]["sigma"] == pytest.approx(2.0, abs=0.12)
    assert payload["best"]["aic"] < payload["results"][1]["aic"]
    assert set(payload["files"]) == {"json", "csv"}
    assert (output_dir / "fit.json").is_file()
    assert (output_dir / "fit.csv").is_file()
    written = json.loads((output_dir / "fit.json").read_text(encoding="utf-8"))
    assert written["best"]["distribution"] == "normal"
    table = pd.read_csv(output_dir / "fit.csv")
    assert list(table.columns)[:5] == [
        "distribution",
        "method",
        "n_observations",
        "log_likelihood",
        "aic",
    ]
    assert set(table["distribution"]) == {"normal", "gamma"}

    human = runner.invoke(
        app,
        [
            "fit",
            str(data_path),
            "--column",
            "value",
            "--candidates",
            "normal,exponential",
            "--n-mc-samples",
            "19",
        ],
    )
    assert human.exit_code == EXIT_OK, human.stderr
    assert "Distribution fitting results" in human.stdout
    assert "normal" in human.stdout
    assert "Best fit by AIC" in human.stdout

    csv_path = tmp_path / "custom-fit.csv"
    explicit_csv = runner.invoke(
        app,
        [
            "fit",
            str(data_path),
            "--column",
            "value",
            "--candidates",
            "normal",
            "--csv",
            str(csv_path),
            "--json",
        ],
    )
    assert explicit_csv.exit_code == EXIT_OK
    assert csv_path.is_file()
    assert json.loads(explicit_csv.stdout)["files"] == {"csv": str(csv_path)}


def test_cli_fit_data_inputs_and_error_paths(tmp_path):
    data_path = tmp_path / "samples.csv"
    _write_fit_data(data_path)
    runner = _runner()

    headerless_path = tmp_path / "headerless.csv"
    _write_fit_data(headerless_path, headerless=True)
    headerless = runner.invoke(
        app,
        [
            "fit",
            str(headerless_path),
            "--candidates",
            "normal",
            "--n-mc-samples",
            "0",
            "--json",
        ],
    )
    assert headerless.exit_code == EXIT_OK, headerless.stderr
    headerless_payload = json.loads(headerless.stdout)
    assert headerless_payload["n_observations"] == 3000
    assert headerless_payload["best"]["distribution"] == "normal"

    json_data = tmp_path / "samples.json"
    json_data.write_text(json.dumps({"value": list(range(1, 101))}), encoding="utf-8")
    json_result = runner.invoke(
        app,
        ["fit", str(json_data), "--candidates", "uniform", "--json"],
    )
    assert json_result.exit_code == EXIT_OK, json_result.stderr
    assert json.loads(json_result.stdout)["n_observations"] == 100

    multi = tmp_path / "multi.csv"
    pd.DataFrame({"a": [1, 2, 3, 4], "b": [4, 5, 6, 7]}).to_csv(multi, index=False)
    missing_column = runner.invoke(
        app,
        ["fit", str(multi), "--candidates", "normal", "--json"],
    )
    assert missing_column.exit_code == EXIT_ERROR
    assert "multiple columns" in json.loads(missing_column.stdout)["error"]
    unknown_column = runner.invoke(
        app,
        ["fit", str(multi), "--column", "nope", "--json"],
    )
    assert unknown_column.exit_code == EXIT_ERROR
    assert "not found" in json.loads(unknown_column.stdout)["error"]

    constant = tmp_path / "constant.csv"
    pd.DataFrame({"value": [3.0, 3.0, 3.0, 3.0]}).to_csv(constant, index=False)
    constant_result = runner.invoke(
        app,
        ["fit", str(constant), "--candidates", "normal", "--json"],
    )
    assert constant_result.exit_code == EXIT_ERROR
    assert "constant" in json.loads(constant_result.stdout)["error"].lower()

    bad_candidate = runner.invoke(
        app,
        ["fit", str(data_path), "--candidates", "not-a-dist", "--json"],
    )
    assert bad_candidate.exit_code == EXIT_ERROR
    assert "No candidate distribution" in json.loads(bad_candidate.stdout)["error"]

    bad_method = runner.invoke(
        app,
        ["fit", str(data_path), "--method", "bogus", "--json"],
    )
    assert bad_method.exit_code == EXIT_ERROR
    assert "Unsupported fitting method" in json.loads(bad_method.stdout)["error"]

    missing_file = runner.invoke(
        app,
        ["fit", str(tmp_path / "missing.csv"), "--json"],
    )
    assert missing_file.exit_code == EXIT_ERROR
    assert "not found" in json.loads(missing_file.stdout)["error"]

    bad_fixed = runner.invoke(
        app,
        ["fit", str(data_path), "--fixed-parameters", "{not json}", "--json"],
    )
    assert bad_fixed.exit_code == EXIT_ERROR
    assert "must be a JSON object" in json.loads(bad_fixed.stdout)["error"]

    missing_argument = runner.invoke(app, ["fit", "--json"])
    assert missing_argument.exit_code == EXIT_USAGE


def test_cli_fit_reads_xlsx_fixture_when_extra_installed(tmp_path):
    pytest.importorskip("openpyxl")
    fixture = (
        (repo_root := Path(__file__).resolve().parents[1])
        / "fixtures"
        / "data"
        / "sales_multi_sheet.xlsx"
    )
    assert repo_root.name == "tests"
    result = _runner().invoke(
        app,
        [
            "fit",
            str(fixture),
            "--column",
            "demand",
            "--candidates",
            "normal",
            "--n-mc-samples",
            "0",
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["data_path"] == str(fixture)
    assert payload["column"] == "demand"
    assert payload["n_observations"] == 4
    assert payload["best"]["distribution"] == "normal"


def test_cli_scenarios_success_exports_manifest_and_human_output(tmp_path):
    model_path = tmp_path / "model.yaml"
    _write_sensitivity_model(model_path)
    runner = _runner()
    output_dir = tmp_path / "scenario-out"
    result = runner.invoke(
        app,
        [
            "scenarios",
            str(model_path),
            "--seed",
            "13",
            "--nsim",
            "25",
            "--sampler",
            "lhs",
            "--output",
            str(output_dir),
            "--json",
        ],
    )
    assert result.exit_code == EXIT_OK, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["scenario_names"] == ["base", "high_price", "expensive_cost"]
    assert set(payload["scenarios"]) == {"base", "high_price", "expensive_cost"}
    assert payload["weights"]["high_price"] == pytest.approx(2.0)
    assert payload["normalized_weights"]["high_price"] == pytest.approx(0.5)
    assert payload["outputs"] == ["profit"]
    assert set(payload["runs"]) == {"base", "high_price", "expensive_cost"}
    assert payload["runs"]["base"]["seed"] == 13
    assert payload["runs"]["base"]["nsim"] == 25
    assert payload["runs"]["base"]["sampling_method"] == "latin_hypercube"
    assert payload["runs"]["expensive_cost"]["seed"] == 21
    assert payload["runs"]["expensive_cost"]["nsim"] == 80
    assert payload["runs"]["base"]["result_checksum"]
    assert (
        payload["runs"]["base"]["result_checksum"]
        == payload["runs"]["base"]["manifest"]["result_checksum"]
    )
    assert set(payload["files"]) == {"json", "csv", "manifest"}
    assert len(payload["summary"]) == 3
    assert all(
        record["scenario"] in payload["scenario_names"] for record in payload["summary"]
    )

    assert (output_dir / "scenarios.json").is_file()
    assert (output_dir / "scenarios.csv").is_file()
    manifest_path = output_dir / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["kind"] == "skrisk.scenario-manifest"
    assert manifest["scenario_names"] == ["base", "high_price", "expensive_cost"]
    assert set(manifest["runs"]) == {"base", "high_price", "expensive_cost"}
    assert payload["result_checksum"] == manifest["result_checksum"]
    assert payload["result_checksum"] == manifest["result"]["checksums"]["overall"]
    table = pd.read_csv(output_dir / "scenarios.csv")
    assert set(table["scenario"]) == {"base", "high_price", "expensive_cost"}
    assert "mean" in table.columns

    # Individual scenario manifests are replay-verifiable via the replay CLI.
    for name, run_manifest in manifest["runs"].items():
        path = output_dir / f"{name}-run.json"
        write_run_manifest(run_manifest, path)
        replay = runner.invoke(app, ["replay", str(path)])
        assert replay.exit_code == EXIT_OK, replay.stderr
        assert replay.stdout.startswith("Replay verified")

    human = runner.invoke(
        app,
        [
            "scenarios",
            str(model_path),
            "--nsim",
            "20",
            "--seed",
            "3",
        ],
    )
    assert human.exit_code == EXIT_OK, human.stderr
    assert "Scenario comparison" in human.stdout
    assert "high_price" in human.stdout
    assert "Normalized" in human.stdout or "Norm. weight" in human.stdout

    # Custom scenario definitions from a YAML file.
    scenarios_file = tmp_path / "scenarios.yaml"
    scenarios_file.write_text(
        """
low:
  inputs:
    unit_price: 9.0
  weight: 1.0
high:
  inputs:
    unit_price: 11.0
  weight: 3.0
""".lstrip(),
        encoding="utf-8",
    )
    custom = runner.invoke(
        app,
        [
            "scenarios",
            str(model_path),
            "--scenarios",
            str(scenarios_file),
            "--nsim",
            "20",
            "--json",
        ],
    )
    assert custom.exit_code == EXIT_OK, custom.stderr
    custom_payload = json.loads(custom.stdout)
    assert custom_payload["scenario_names"] == ["low", "high"]
    assert custom_payload["normalized_weights"]["high"] == pytest.approx(0.75)


def test_cli_scenarios_error_paths(tmp_path):
    model_path = tmp_path / "model.yaml"
    _write_sensitivity_model(model_path)
    runner = _runner()

    # A valid model without declared scenarios and no --scenarios file.
    no_scenario_model = tmp_path / "no-scenarios.yaml"
    no_scenario_model.write_text(
        """
format_version: 1
inputs:
  x:
    value: 2.0
outputs:
  y:
    expression: x * 3
""".lstrip(),
        encoding="utf-8",
    )
    missing = runner.invoke(
        app,
        ["scenarios", str(no_scenario_model), "--nsim", "5", "--json"],
    )
    assert missing.exit_code == EXIT_ERROR
    assert "no declared scenarios" in json.loads(missing.stdout)["error"].lower()

    bad_scenarios = tmp_path / "bad-scenarios.json"
    bad_scenarios.write_text(
        json.dumps({"bad": {"inputs": {"unknown_input": 1.0}}}),
        encoding="utf-8",
    )
    invalid = runner.invoke(
        app,
        [
            "scenarios",
            str(model_path),
            "--scenarios",
            str(bad_scenarios),
            "--nsim",
            "5",
            "--json",
        ],
    )
    assert invalid.exit_code == EXIT_ERROR
    assert json.loads(invalid.stdout)["status"] == "error"
    assert "unknown input" in json.loads(invalid.stdout)["error"].lower()

    missing_file = runner.invoke(
        app,
        ["scenarios", str(tmp_path / "missing.yaml"), "--json"],
    )
    assert missing_file.exit_code == EXIT_ERROR
    assert "not found" in json.loads(missing_file.stdout)["error"]

    bad_sampler = runner.invoke(
        app,
        [
            "scenarios",
            str(model_path),
            "--sampler",
            "bogus",
            "--nsim",
            "5",
            "--json",
        ],
    )
    assert bad_sampler.exit_code == EXIT_ERROR
    assert "Unknown sampling method" in json.loads(bad_sampler.stdout)["error"]

    missing_argument = runner.invoke(app, ["scenarios", "--json"])
    assert missing_argument.exit_code == EXIT_USAGE
