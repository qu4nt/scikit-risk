#!/usr/bin/env python3
"""Appendix D: CLI cookbook exercising the core skrisk commands in a temp workspace."""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from skrisk import (
    Model,
    Normal,
    Scenario,
    Triangular,
    available_distributions,
    dump_model,
    find_quarto,
    load_model,
    model_schema,
    verify_reproducibility_package,
)
from skrisk.cli import main as cli_main

SEED = 42
NSIM = 200
CANDIDATE_DISTRIBUTIONS = {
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


def _run_cli(*args: str, cwd: Path) -> SimpleNamespace:
    """Invoke the real CLI parser/dispatch while capturing output and exit code."""
    stdout = io.StringIO()
    stderr = io.StringIO()
    with (
        contextlib.chdir(cwd),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        returncode = cli_main(list(args))
    return SimpleNamespace(
        returncode=returncode,
        stdout=stdout.getvalue(),
        stderr=stderr.getvalue(),
        args=args,
    )


def _json_output(result: SimpleNamespace) -> Any:
    assert result.stdout.strip(), (result.args, result.stderr)
    return json.loads(result.stdout)


def _build_model(include_bonus: bool) -> Model:
    model = Model(
        seed=SEED,
        nsim=NSIM,
        metadata={
            "title": "CLI cookbook model",
            "description": "Deterministic teaching model for the CLI cookbook",
            "units": {"profit": "USD"},
        },
    )
    model.add_input("price", 12.0, "Price per unit")
    model.add_input("unit_cost", 7.0, "Variable cost per unit")
    model.add_input("fixed_cost", 200.0, "Fixed operating cost")
    if include_bonus:
        model.add_input("bonus", 50.0, "Quality or service bonus")
    model.add_distribution(
        "demand",
        Normal(mu=100.0, sigma=15.0, lower=50.0),
        description="Monthly demand",
    )
    model.add_distribution(
        "cost_shock",
        Triangular(left=0.8, mode=1.0, right=1.3),
        description="Unit-cost multiplier",
    )
    model.add_formula("revenue", "price * demand", "Revenue")
    model.add_formula(
        "variable_cost",
        "unit_cost * demand * cost_shock",
        "Variable cost with shock",
    )
    expression = "revenue - variable_cost - fixed_cost"
    if include_bonus:
        expression += " + bonus"
    model.add_output_formula("profit", expression, description="Monthly profit")
    model.declared_scenarios = {
        "base": Scenario(name="base", description="Base plan"),
        "price_cut": Scenario(
            name="price_cut",
            inputs={"price": 10.0},
            description="Lower price scenario",
        ),
        "high_cost": Scenario(
            name="high_cost",
            distributions={"cost_shock": {"mode": 1.15, "right": 1.4}},
            weight=2.0,
            description="Higher cost-shock scenario",
        ),
    }
    return model


def main() -> int:
    model = _build_model(include_bonus=True)
    previous_model = _build_model(include_bonus=False)
    assert model.model_hash != previous_model.model_hash

    with tempfile.TemporaryDirectory(prefix="skrisk-cli-cookbook-") as raw:
        work = Path(raw)
        cwd = work / "cwd"
        cwd.mkdir()
        current_path = work / "model.yaml"
        previous_path = work / "previous.yaml"
        dump_model(model, current_path)
        dump_model(previous_model, previous_path)

        # list-distributions
        listed = _run_cli("list-distributions", "--json", cwd=cwd)
        assert listed.returncode == 0, listed.stdout + listed.stderr
        listed_payload = _json_output(listed)
        assert listed_payload["status"] == "ok"
        listed_names = {item["name"] for item in listed_payload["distributions"]}
        assert listed_names == CANDIDATE_DISTRIBUTIONS
        assert listed_payload["count"] == len(listed_names) == 17
        assert listed_names == set(available_distributions())

        # init (create, refuse overwrite, force overwrite)
        starter_path = work / "starter.yaml"
        initialized = _run_cli(
            "init",
            str(starter_path),
            "--name",
            "cli-cookbook-starter",
            "--title",
            "CLI cookbook starter",
            "--json",
            cwd=cwd,
        )
        assert initialized.returncode == 0, initialized.stdout + initialized.stderr
        init_payload = _json_output(initialized)
        assert init_payload["status"] == "ok"
        assert init_payload["created"] is True
        assert init_payload["format_version"] == 1
        assert starter_path.is_file()
        assert init_payload["path"] == str(starter_path)
        duplicate = _run_cli("init", str(starter_path), "--json", cwd=cwd)
        assert duplicate.returncode == 1
        duplicate_payload = _json_output(duplicate)
        assert duplicate_payload["status"] == "error"
        assert "overwrite" in duplicate_payload["error"].lower()
        forced = _run_cli(
            "init",
            "--output",
            str(starter_path),
            "--force",
            "--title",
            "Replaced starter",
            "--json",
            cwd=cwd,
        )
        assert forced.returncode == 0, forced.stdout + forced.stderr
        assert "Replaced starter" in starter_path.read_text(encoding="utf-8")

        # validate (valid, invalid, schema/usage validation codes)
        validated = _run_cli("validate", str(current_path), "--json", cwd=cwd)
        assert validated.returncode == 0, validated.stdout + validated.stderr
        validated_payload = _json_output(validated)
        assert validated_payload["status"] == "ok"
        assert validated_payload["valid"] is True
        assert validated_payload["error_count"] == 0
        assert validated_payload["errors"] == []

        invalid_path = work / "invalid.yaml"
        invalid_path.write_text(
            """
format_version: 1
distributions:
  cost:
    type: normal
    parameters:
      mu: 0
      sigma: -1
outputs:
  profit:
    expression: cost * 2
""".lstrip(),
            encoding="utf-8",
        )
        invalid = _run_cli("validate", str(invalid_path), "--json", cwd=cwd)
        assert invalid.returncode == 1
        invalid_payload = _json_output(invalid)
        assert invalid_payload["status"] == "invalid"
        assert invalid_payload["valid"] is False
        assert invalid_payload["error_count"] >= 1
        issue_codes = {issue["code"] for issue in invalid_payload["errors"]}
        assert "invalid_parameter" in issue_codes

        # usage errors exit 2
        missing_output = _run_cli("run", str(current_path), cwd=cwd)
        assert missing_output.returncode == 2
        assert "output" in (missing_output.stdout + missing_output.stderr).lower()
        unknown_command = _run_cli("not-a-command", cwd=cwd)
        assert unknown_command.returncode == 2
        png_without_output = _run_cli(
            "graph", str(current_path), "--format", "png", cwd=cwd
        )
        assert png_without_output.returncode == 2
        report_missing_output = _run_cli("report", str(current_path), "--json", cwd=cwd)
        assert report_missing_output.returncode == 2
        assert "output" in _json_output(report_missing_output)["error"].lower()

        # run and compare checksum with the Python API
        run_dir = work / "run"
        run_result = _run_cli(
            "run",
            str(current_path),
            "--output",
            str(run_dir),
            "--seed",
            str(SEED),
            "--nsim",
            str(NSIM),
            "--sampler",
            "latin_hypercube",
            "--chunk-size",
            "50",
            "--json",
            cwd=cwd,
        )
        assert run_result.returncode == 0, run_result.stdout + run_result.stderr
        run_payload = _json_output(run_result)
        assert run_payload["status"] == "ok"
        assert run_payload["seed"] == SEED
        assert run_payload["nsim"] == NSIM
        assert run_payload["sampling_method"] == "latin_hypercube"
        assert run_payload["outputs"] == ["profit"]
        assert run_payload["model_hash"] == model.model_hash
        expected_result = load_model(current_path).run(
            seed=SEED,
            nsim=NSIM,
            sampling="latin_hypercube",
            chunk_size=50,
        )
        assert run_payload["result_checksum"] == expected_result.result_checksum
        assert {
            "manifest.json",
            "results.json",
            "summary.csv",
            "samples.csv",
            "all_samples.csv",
        } <= {path.name for path in run_dir.iterdir()}
        manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["seed"] == SEED
        assert manifest["nsim"] == NSIM
        assert manifest["model_hash"] == model.model_hash

        # replay verification
        replayed = _run_cli("replay", str(run_dir / "manifest.json"), "--json", cwd=cwd)
        assert replayed.returncode == 0, replayed.stdout + replayed.stderr
        replay_payload = _json_output(replayed)
        assert replay_payload["verified"] is True
        assert replay_payload["model_hash_matches"] is True
        assert replay_payload["result_checksum_matches"] is True

        # graph (JSON, diff, Mermaid, SVG, PNG)
        graph_result = _run_cli("graph", str(current_path), "--json", cwd=cwd)
        assert graph_result.returncode == 0, graph_result.stderr
        graph_payload = _json_output(graph_result)
        assert graph_payload["status"] == "ok"
        assert graph_payload["node_count"] == len(model.node_names)
        assert graph_payload["edge_count"] > 0
        assert graph_payload["valid"] is True
        assert graph_payload["outputs"] == ["profit"]

        diff_result = _run_cli(
            "graph",
            str(current_path),
            "--diff-from",
            str(previous_path),
            "--json",
            cwd=cwd,
        )
        assert diff_result.returncode == 0, diff_result.stderr
        diff_payload = _json_output(diff_result)
        diff = diff_payload["diff"]
        assert diff["enabled"] is True
        assert diff["added_nodes"] == ["bonus"]
        assert "profit" in diff["changed_nodes"]
        assert any(
            edge["source"] == "bonus" and edge["target"] == "profit"
            for edge in diff["added_edges"]
        )

        mermaid_path = work / "graph.mmd"
        mermaid_result = _run_cli(
            "graph",
            str(current_path),
            "--format",
            "mermaid",
            "--output",
            str(mermaid_path),
            cwd=cwd,
        )
        assert mermaid_result.returncode == 0, mermaid_result.stderr
        assert "flowchart" in mermaid_path.read_text(encoding="utf-8")

        svg_path = work / "graph.svg"
        svg_result = _run_cli(
            "graph",
            str(current_path),
            "--format",
            "svg",
            "--output",
            str(svg_path),
            "--theme",
            "brand",
            "--no-params",
            "--compact",
            cwd=cwd,
        )
        assert svg_result.returncode == 0, svg_result.stderr
        assert "<svg" in svg_path.read_text(encoding="utf-8")

        png_path = work / "graph.png"
        png_result = _run_cli(
            "graph",
            str(current_path),
            "--format",
            "png",
            "--output",
            str(png_path),
            cwd=cwd,
        )
        assert png_result.returncode == 0, png_result.stderr
        assert png_path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"

        # sensitivity (local with artifact directory)
        sensitivity_dir = work / "sensitivity"
        sensitivity_result = _run_cli(
            "sensitivity",
            str(current_path),
            "--method",
            "local",
            "--output",
            str(sensitivity_dir),
            "--seed",
            str(SEED),
            "--nsim",
            str(NSIM),
            "--json",
            cwd=cwd,
        )
        assert sensitivity_result.returncode == 0, (
            sensitivity_result.stdout + sensitivity_result.stderr
        )
        sensitivity_payload = _json_output(sensitivity_result)
        assert sensitivity_payload["status"] == "ok"
        assert sensitivity_payload["method"] == "local"
        assert sensitivity_payload["output"] == "profit"
        assert sensitivity_payload["ranking"]
        assert sensitivity_payload["factors"] == ["demand", "cost_shock"]
        assert {
            "sensitivity.json",
            "sensitivity.csv",
        } <= {path.name for path in sensitivity_dir.iterdir()}

        # fit
        data_path = work / "samples.csv"
        values = [50.0 + (index % 11) * 0.5 for index in range(80)]
        data_path.write_text(
            "value\n" + "\n".join(str(value) for value in values) + "\n",
            encoding="utf-8",
        )
        fit_dir = work / "fit"
        fit_result = _run_cli(
            "fit",
            str(data_path),
            "--column",
            "value",
            "--candidates",
            "normal,uniform",
            "--method",
            "mle",
            "--seed",
            str(SEED),
            "--n-mc-samples",
            "19",
            "--output",
            str(fit_dir),
            "--json",
            cwd=cwd,
        )
        assert fit_result.returncode == 0, fit_result.stdout + fit_result.stderr
        fit_payload = _json_output(fit_result)
        assert fit_payload["status"] == "ok"
        assert fit_payload["n_observations"] == 80
        assert fit_payload["column"] == "value"
        assert fit_payload["best"]["distribution"] in {"normal", "uniform"}
        assert len(fit_payload["results"]) == 2
        assert {"fit.json", "fit.csv"} <= {path.name for path in fit_dir.iterdir()}

        # scenarios and hidden compare alias
        scenarios_dir = work / "scenarios"
        scenarios_result = _run_cli(
            "scenarios",
            str(current_path),
            "--output",
            str(scenarios_dir),
            "--seed",
            str(SEED),
            "--nsim",
            "100",
            "--json",
            cwd=cwd,
        )
        assert scenarios_result.returncode == 0, (
            scenarios_result.stdout + scenarios_result.stderr
        )
        scenarios_payload = _json_output(scenarios_result)
        assert scenarios_payload["status"] == "ok"
        assert scenarios_payload["scenario_names"] == [
            "base",
            "price_cut",
            "high_cost",
        ]
        assert scenarios_payload["outputs"] == ["profit"]
        assert sum(scenarios_payload["normalized_weights"].values()) == 1.0
        assert scenarios_payload["normalized_weights"]["high_cost"] == 0.5
        assert {
            "scenarios.json",
            "scenarios.csv",
            "manifest.json",
        } <= {path.name for path in scenarios_dir.iterdir()}

        compare_result = _run_cli(
            "compare",
            str(current_path),
            "--seed",
            str(SEED),
            "--nsim",
            "50",
            "--json",
            cwd=cwd,
        )
        assert compare_result.returncode == 0, (
            compare_result.stdout + compare_result.stderr
        )
        assert _json_output(compare_result)["status"] == "ok"

        # schema
        schema_result = _run_cli("schema", "--json", cwd=cwd)
        assert schema_result.returncode == 0, schema_result.stderr
        schema_payload = _json_output(schema_result)
        assert schema_payload == model_schema()
        schema_path = work / "schema.json"
        schema_file_result = _run_cli(
            "schema", "--compact", "--output", str(schema_path), cwd=cwd
        )
        assert schema_file_result.returncode == 0, schema_file_result.stderr
        assert json.loads(schema_path.read_text(encoding="utf-8")) == schema_payload

        # export (quarto-free reproducibility package) and verify archive
        archive_path = work / "package.zip"
        export_result = _run_cli(
            "export",
            str(current_path),
            "--output",
            str(archive_path),
            "--seed",
            str(SEED),
            "--nsim",
            "100",
            "--no-report",
            "--no-figures",
            "--no-sensitivity",
            "--json",
            cwd=cwd,
        )
        assert export_result.returncode == 0, (
            export_result.stdout + export_result.stderr
        )
        export_payload = _json_output(export_result)
        assert export_payload["status"] == "ok"
        assert export_payload["archive"] == str(archive_path)
        assert archive_path.is_file() and archive_path.stat().st_size > 0
        assert "model/model.yaml" in export_payload["files"]
        assert "README.md" in export_payload["files"]
        verification = verify_reproducibility_package(archive_path)
        assert verification["valid"] is True, verification["errors"]
        assert verification["errors"] == []

        # report (bounded HTML render only when Quarto is available)
        report_token = "skrisk report HTML: skipped (Quarto unavailable)"
        try:
            find_quarto()
        except FileNotFoundError:
            pass
        else:
            report_dir = work / "report"
            report_result = _run_cli(
                "report",
                str(current_path),
                "--output",
                str(report_dir),
                "--format",
                "html",
                "--seed",
                str(SEED),
                "--nsim",
                "50",
                "--no-figures",
                "--no-sensitivity",
                "--no-model-dag",
                "--sections",
                "cover,summary",
                "--json",
                cwd=cwd,
            )
            assert report_result.returncode == 0, (
                report_result.stdout + report_result.stderr
            )
            report_payload = _json_output(report_result)
            assert report_payload["status"] == "ok"
            rendered = report_payload["rendered"]
            assert "html" in rendered
            assert Path(rendered["html"]).is_file()
            report_token = "skrisk report HTML: rendered"

        # The temporary cwd must stay empty.
        assert list(cwd.iterdir()) == []
        # Temp workspace artifacts were created only under the temporary root.
        assert starter_path.is_file()
        assert current_path.is_file()

        print("CLI list-distributions: 17 built-ins")
        print("CLI init/validate/exit-code checks: True")
        print("CLI run checksum matches Python: True")
        print("CLI replay verified: True")
        print("CLI graph Mermaid/SVG/PNG and diff: True")
        print("CLI sensitivity artifacts: True")
        print("CLI fit ranking artifacts: True")
        print("CLI scenarios and compare alias: True")
        print("CLI schema JSON match: True")
        print("CLI export package verified: True")
        print(report_token)
        print("CLI cookbook lab OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
