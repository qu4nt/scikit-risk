import shutil
from pathlib import Path

import pytest
from skrisk import RiskProject

pytest.importorskip("seaborn")
pytest.importorskip("snakemd")


class ReportingModel(RiskProject):
    def revenue(self, price, volume):
        return price * volume


def build_reporting_model(seed=2, nsim=30):
    model = ReportingModel(seed=seed, nsim=nsim)
    model.add_input("price", 10.0)
    model.add_random(
        "volume",
        "triangular",
        {"left": 80.0, "mode": 100.0, "right": 140.0},
    )
    model.add_operation(
        "revenue",
        "revenue",
        ("price", "volume"),
        "Total revenue",
    )
    model.eval("revenue")
    return model


def test_plots_use_explicit_output_and_leave_cwd_empty(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    model = build_reporting_model()
    output_dir = tmp_path / "plots"

    model.generate_histogram("revenue", title="Revenue", file_path=output_dir)
    hist_path = Path(model.last_generated_graphic)
    model.generate_piechart("volume", title="Volume", file_path=output_dir)
    pie_path = Path(model.last_generated_graphic)

    assert hist_path.is_file()
    assert pie_path.is_file()
    assert hist_path.parent == output_dir
    assert pie_path.parent == output_dir
    assert list(cwd.iterdir()) == []


def test_plot_default_uses_temporary_directory_not_cwd(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    model = RiskProject(seed=1, nsim=10)
    model.add_random("x", "triangular", {"left": 0, "mode": 1, "right": 2})
    model.eval("x")

    model.generate_histogram("x")
    plot_path = Path(model.last_generated_graphic)
    try:
        assert plot_path.is_file()
        assert plot_path.parent != cwd
        assert list(cwd.iterdir()) == []
    finally:
        shutil.rmtree(plot_path.parent, ignore_errors=True)


def test_report_writes_only_to_output_dir_and_handles_skip_and_missing_stats(
    tmp_path, monkeypatch
):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    output_dir = tmp_path / "report_out"
    output_dir.mkdir()
    (output_dir / "revenue.md").write_text(
        "Revenue analysis notes.",
        encoding="utf-8",
    )
    model = build_reporting_model()

    model.generate_report(output_dir / "skipped.md", skip="revenue")
    skipped_content = (output_dir / "skipped.md").read_text(encoding="utf-8")
    assert "# Revenue" not in skipped_content
    assert "Revenue analysis notes." not in skipped_content

    model.generate_report(output_dir / "report.md")
    content = (output_dir / "report.md").read_text(encoding="utf-8")
    assert "# Revenue" in content
    assert "Revenue analysis notes." in content
    assert "Total revenue" in content
    assert "revenue_histogram_1.png" in content
    assert "Stats" not in content
    assert list(cwd.iterdir()) == []

    model.generate_stats("revenue")
    model.generate_report(output_dir / "stats_report")
    stats_content = (output_dir / "stats_report.md").read_text(encoding="utf-8")
    assert "Stats" in stats_content
    assert "mean" in stats_content
    assert list(cwd.iterdir()) == []
