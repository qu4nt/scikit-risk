#!/usr/bin/env python3
"""Riverbend Coffee chapter 12: visualization themes, specs and result exports."""

from __future__ import annotations

import importlib.util
import json
import tempfile
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
from skrisk import (
    PlotConfig,
    PlotTheme,
    VisualizationConfig,
    export_results,
    load_model,
)
from skrisk.services import export_result_dashboard

REPO_ROOT = Path(__file__).resolve().parents[4]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
CHECKPOINT_YAML_PATH = TUTORIAL_ROOT / "checkpoints" / "step-11-yaml-cli.yaml"
TARGET = 2_000.0

THEME = PlotTheme(
    name="riverbend",
    palette=("#6f4e37", "#c58b4e", "#2f4f3a", "#b45309", "#8b5e3c"),
    grid=True,
    grid_alpha=0.22,
    figure_facecolor="#ffffff",
    axes_facecolor="#fffdf9",
    text_color="#1f2937",
    title_size=13,
    label_size=10,
    tick_size=9,
)

CHART_KINDS = (
    "histogram",
    "density",
    "cdf",
    "exceedance",
    "box",
    "violin",
    "pie",
    "bar",
    "scatter",
    "tornado",
)


def main() -> int:
    model = load_model(CHECKPOINT_YAML_PATH)
    result = model.run()
    rc_before = dict(matplotlib.rcParams)
    with tempfile.TemporaryDirectory(prefix="riverbend-step-12-") as raw:
        work = Path(raw)
        chart_dir = work / "charts"
        chart_dir.mkdir()
        config = VisualizationConfig(
            theme=THEME,
            default=PlotConfig(figsize=(8.8, 4.4), dpi=150, grid=True),
        ).with_node(
            "total_profit",
            title="Total monthly profit",
            xlabel="Total monthly profit (USD)",
        )
        save_kwargs = {"bbox_inches": "tight", "pad_inches": 0.12}
        charts = {
            "histogram": result.histogram(
                "total_profit",
                bins=40,
                show_mean=True,
                show_median=True,
                quantiles=(0.05, 0.50, 0.95),
                config=config,
                title="Total monthly profit distribution",
                save_path=chart_dir / "histogram.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "density": result.density(
                "total_profit",
                config=config,
                title="Total monthly profit density",
                save_path=chart_dir / "density.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "cdf": result.plot_cdf(
                "total_profit",
                show_mean=True,
                show_median=True,
                config=config,
                title="Total monthly profit empirical CDF",
                save_path=chart_dir / "cdf.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "exceedance": result.plot_exceedance(
                "total_profit",
                threshold=TARGET,
                config=config,
                title="Exceedance probability for total monthly profit",
                save_path=chart_dir / "exceedance.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "box": result.box(
                ["monthly_profit", "total_profit"],
                config=config,
                title="Monthly profit comparison",
                save_path=chart_dir / "box.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "violin": result.violin(
                ["monthly_profit", "total_profit"],
                config=config,
                title="Monthly profit comparison",
                save_path=chart_dir / "violin.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "pie": result.pie(
                "is_profitable",
                config=config,
                title="Share of profitable months",
                save_path=chart_dir / "pie.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "bar": result.bar(
                "festival_num_competitors",
                config=config,
                title="Festival competitor count",
                save_path=chart_dir / "bar.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "scatter": result.scatter(
                "daily_demand_base",
                "total_profit",
                config=PlotConfig(
                    title="Total monthly profit vs daily demand",
                    xlabel="Daily base demand (cups/day)",
                    ylabel="Total monthly profit (USD)",
                    figsize=(8.8, 4.6),
                    dpi=150,
                    grid=True,
                ),
                theme=THEME,
                save_path=chart_dir / "scatter.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
            "tornado": result.tornado_chart(
                "total_profit",
                config=config.with_node(
                    "total_profit",
                    title="Total monthly profit tornado",
                    xlabel="Total monthly profit (USD)",
                    figsize=(10.8, 4.6),
                ),
                save_path=chart_dir / "tornado.png",
                save_kwargs=save_kwargs,
                close=True,
            ),
        }
        assert plt.get_fignums() == []
        for name, figure in charts.items():
            figure.clear()
            path = chart_dir / f"{name}.png"
            data = path.read_bytes()
            assert data[:8] == b"\x89PNG\r\n\x1a\n", name
            assert len(data) > 5_000, name
        assert dict(matplotlib.rcParams) == rc_before

        spec = result.chart_spec(
            "total_profit",
            kind="histogram",
            bins=40,
            show_mean=True,
            show_median=True,
            quantiles=(0.05, 0.50, 0.95),
            config=config,
        )
        spec_text = json.dumps(spec, sort_keys=True, allow_nan=False)
        assert "histogram" in spec_text
        assert spec["node"] == "total_profit"
        spec_png = chart_dir / "rendered-spec.png"
        spec_figure = result.render_chart_spec(spec, save_path=spec_png, close=True)
        spec_figure.clear()
        assert spec_png.is_file() and spec_png.stat().st_size > 5_000
        specified_dir = chart_dir / "specs"
        specified_dir.mkdir()
        (specified_dir / "chart-spec.json").write_text(
            json.dumps(spec, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )

        csv_artifacts = export_results(
            result,
            work / "csv",
            formats=("csv",),
            nodes=["total_profit"],
            include_samples=True,
            include_summary=True,
            include_risk_metrics=True,
            include_metadata=True,
            include_manifest=False,
            confidence_levels=(0.90, 0.95),
            tail="lower",
            overwrite=True,
        )
        assert {
            "samples.csv",
            "summary.csv",
            "risk_metrics.csv",
            "metadata.json",
        } <= set(csv_artifacts.files)

        has_parquet = importlib.util.find_spec("pyarrow") is not None
        if has_parquet:
            parquet_artifacts = export_results(
                result,
                work / "parquet",
                formats=("parquet",),
                nodes=["total_profit"],
                include_samples=True,
                include_summary=True,
                include_risk_metrics=True,
                include_metadata=True,
                include_manifest=False,
                confidence_levels=(0.90, 0.95),
                tail="lower",
                overwrite=True,
            )
            assert "samples.parquet" in parquet_artifacts.files
            assert "summary.parquet" in parquet_artifacts.files
            assert "risk_metrics.parquet" in parquet_artifacts.files
            parquet_status = f"Parquet export: {len(parquet_artifacts.files)} files"
        else:
            parquet_status = (
                "Parquet export: skipped (install 'uv sync --extra parquet' or "
                "'uv add \"scikit-risk[parquet]\"')"
            )

        dashboard_artifacts = export_result_dashboard(
            result,
            work / "dashboard",
            workspace_root=work,
            outputs=["total_profit"],
            selected_output="total_profit",
            chart_kind="cdf",
            threshold=TARGET,
            confidence_levels=(0.90, 0.95),
            risk_tail="lower",
            stoplight_thresholds=(0.0, TARGET),
            theme=THEME,
        )
        assert {
            "dashboard-summary.csv",
            "dashboard-risk-metrics.csv",
            "dashboard-stoplight.csv",
            "dashboard-sensitivity.csv",
            "dashboard-tornado.csv",
        } <= set(dashboard_artifacts.files)
        assert any(name.endswith(".png") for name in dashboard_artifacts.files)
        chart_count = len(CHART_KINDS)

    print(f"Nodes: {len(model.node_names)}")
    print(f"Model hash: {model.model_hash}")
    print(f"Chart kinds: {', '.join(CHART_KINDS)}")
    print(f"Chart files: {chart_count} rendered + 1 chart spec")
    print(f"Chart spec node: {spec['node']}")
    print("CSV export: " + ", ".join(sorted(csv_artifacts.files)))
    print(parquet_status)
    print("Dashboard export: " + ", ".join(sorted(dashboard_artifacts.files)))
    print(f"Expected total profit: {result['total_profit'].mean():,.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
