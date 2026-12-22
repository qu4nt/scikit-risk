import json
import shutil
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.figure import Figure
from skrisk import (
    InvalidParameterError,
    Model,
    PlotConfig,
    PlotTheme,
    RiskProject,
    VisualizationConfig,
    build_chart_spec,
    close_figure,
    plot_bar,
    plot_box,
    plot_ccdf,
    plot_cdf,
    plot_density,
    plot_exceedance,
    plot_histogram,
    plot_pie,
    plot_result,
    plot_scatter,
    plot_tornado,
    plot_violin,
    render_chart_spec,
    save_figure,
    tornado_chart,
)


def _model_result(seed=42, nsim=240):
    model = Model(seed=seed, nsim=nsim)
    model.add_distribution("x", "normal", {"loc": 10.0, "scale": 2.0})
    model.add_distribution("c", "binomial", {"n": 5, "p": 0.4})
    model.add_distribution("flag", "binomial", {"n": 1, "p": 0.5})
    model.add_distribution("choice", "categorical", {"labels": ["red", "blue"]})
    model.add_output_formula("y", "x + 2 * c + 3 * flag")
    model.add_output_formula("flag_bool", "flag > 0")
    model.add_output_formula("label", "choice")
    return model.run()


def _assert_figure(figure, axes_count=1):
    assert isinstance(figure, Figure)
    assert len(figure.axes) == axes_count
    return figure.axes[0]


def test_result_histogram_density_cdf_and_exceedance_charts():
    result = _model_result()
    rc_before = dict(matplotlib.rcParams)

    histogram = result.histogram("x")
    axes = _assert_figure(histogram)
    assert len(axes.patches) == 30
    assert axes.get_title() == "x"
    assert "Frequency" in axes.get_ylabel()

    density = result.density(
        "x",
        config=PlotConfig(title="Density plot", figsize=(6.4, 3.2), color="#123456"),
        theme=PlotTheme(name="custom", axes_facecolor="#f4f4f4", grid=False),
    )
    axes = _assert_figure(density)
    assert axes.get_title() == "Density plot"
    assert density.get_size_inches() == pytest.approx((6.4, 3.2))
    assert axes.get_facecolor() == matplotlib.colors.to_rgba("#f4f4f4")
    assert axes.get_ylabel() == "Density"
    assert len(axes.lines) >= 1
    assert not any(line.get_visible() for line in axes.get_xgridlines())

    configured = VisualizationConfig(
        theme=PlotTheme(name="report", palette=("#111111", "#222222")),
        default=PlotConfig(figsize=(5.0, 3.0), legend=False),
    ).with_node("x", title="Configured X", bins=12)
    hist2 = result.histogram("x", config=configured)
    axes = _assert_figure(hist2)
    assert axes.get_title() == "Configured X"
    assert len(axes.patches) == 12
    assert hist2.get_size_inches() == pytest.approx((5.0, 3.0))
    assert configured.for_node("x").legend is False
    assert configured.to_dict()["nodes"]["x"]["title"] == "Configured X"
    assert VisualizationConfig.from_dict(configured.to_dict()).for_node("x") == (
        configured.for_node("x")
    )
    assert PlotConfig.from_dict(PlotConfig(title="C", bins=7).to_dict()) == PlotConfig(
        title="C", bins=7
    )
    assert PlotTheme.from_dict(PlotTheme(name="t", palette=("#a", "#b")).to_dict()) == (
        PlotTheme(name="t", palette=("#a", "#b"))
    )

    hist_kwargs = result.plot("x", kind="histogram", bins=8, density=True, kde=True)
    axes = _assert_figure(hist_kwargs)
    assert len(axes.patches) == 8
    assert axes.get_ylabel() == "Density"
    assert len(axes.lines) >= 1

    cdf = result.plot_cdf("x", show_median=True, show_mean=True)
    axes = _assert_figure(cdf)
    assert len(axes.lines) >= 3
    assert axes.get_ylim()[1] == pytest.approx(1.05)
    step_line = axes.lines[0]
    assert float(np.asarray(step_line.get_ydata())[-1]) == pytest.approx(1.0)

    exceedance = result.plot_exceedance("x", threshold=10.0)
    axes = _assert_figure(exceedance)
    assert len(axes.lines) >= 3
    curve_values = np.asarray(axes.lines[0].get_ydata(), dtype=float)
    assert np.all((curve_values >= 0.0) & (curve_values <= 1.0))
    assert "Exceedance probability" in axes.get_ylabel()

    ccdf = result.plot_ccdf("x")
    _assert_figure(ccdf)
    assert result.cdf_plot.__func__ is result.plot_cdf.__func__
    assert result.exceedance_plot.__func__ is result.plot_exceedance.__func__

    # No global rcParams mutation and no implicit file creation.
    assert dict(matplotlib.rcParams) == rc_before
    assert plt.get_fignums() == []

    close_figure(histogram)
    assert histogram.axes == []


def test_discrete_boolean_and_categorical_charts_are_rendered():
    result = _model_result()

    flag_hist = result.histogram("flag_bool")
    axes = _assert_figure(flag_hist)
    assert len(axes.patches) == 2
    assert [label.get_text() for label in axes.get_xticklabels()] == ["False", "True"]

    count_bar = result.bar("c")
    axes = _assert_figure(count_bar)
    assert len(axes.patches) == 6
    assert [label.get_text() for label in axes.get_xticklabels()] == [
        "0",
        "1",
        "2",
        "3",
        "4",
        "5",
    ]

    flag_bar = result.plot("flag_bool", kind="bar")
    axes = _assert_figure(flag_bar)
    assert [label.get_text() for label in axes.get_xticklabels()] == ["False", "True"]

    pie = result.pie("choice")
    axes = _assert_figure(pie)
    assert len(axes.patches) == 2
    assert sorted(label.get_text() for label in axes.texts) == [
        "blue",
        "red",
    ] or {text.get_text() for text in axes.texts} >= {"red", "blue"}

    flag_pie = result.pie("flag_bool")
    axes = _assert_figure(flag_pie)
    assert len(axes.patches) == 2
    assert {text.get_text() for text in axes.texts} >= {"False", "True"}

    cdf_flag = result.plot_cdf("flag_bool")
    axes = _assert_figure(cdf_flag)
    assert [label.get_text() for label in axes.get_xticklabels()] == ["False", "True"]

    exceedance_flag = result.plot_exceedance("flag_bool", threshold=0, inclusive=False)
    axes = _assert_figure(exceedance_flag)
    assert len(axes.lines) >= 3

    box_flag = result.box("flag_bool")
    axes = _assert_figure(box_flag)
    assert [label.get_text() for label in axes.get_yticklabels()] == ["False", "True"]

    violin_flag = result.violin("flag_bool")
    axes = _assert_figure(violin_flag)
    assert len(axes.collections) >= 1

    with pytest.raises(InvalidParameterError, match="numeric or boolean"):
        result.histogram("choice")
    with pytest.raises(InvalidParameterError, match="numeric or boolean"):
        result.plot_cdf("choice")
    with pytest.raises(InvalidParameterError, match="numeric or boolean"):
        result.box("choice")


def test_box_violin_scatter_and_module_level_apis():
    result = _model_result()
    box = result.box(["x", "y"])
    axes = _assert_figure(box)
    assert len(axes.patches) == 2
    assert [label.get_text() for label in axes.get_xticklabels()] == ["x", "y"]

    violin = result.violin(["x", "y"])
    axes = _assert_figure(violin)
    assert len(axes.collections) >= 2
    assert [label.get_text() for label in axes.get_xticklabels()] == ["x", "y"]

    scatter = result.scatter("x", "y")
    axes = _assert_figure(scatter)
    assert len(axes.collections) == 1
    assert axes.get_xlabel() == "x"
    assert axes.get_ylabel() == "y"
    assert axes.get_title() == "y vs x"

    direct_scatter = plot_scatter(
        [1.0, 2.0, np.nan, 4.0],
        [10.0, 20.0, 30.0, 40.0],
        x_name="input",
        y_name="output",
    )
    axes = _assert_figure(direct_scatter)
    offsets = axes.collections[0].get_offsets()
    assert offsets.shape[0] == 3

    with pytest.raises(InvalidParameterError, match="equal sample lengths"):
        plot_scatter([1.0, 2.0], [1.0])
    with pytest.raises(InvalidParameterError, match="paired finite"):
        plot_scatter([np.nan], [1.0])
    with pytest.raises(InvalidParameterError, match="numeric or boolean"):
        plot_scatter(["a", "b"], [1.0, 2.0])
    with pytest.raises(KeyError, match="Unknown node"):
        result.scatter("missing", "y")

    direct_hist = plot_histogram([1.0, 2.0, 2.0, 3.0], name="sample")
    _assert_figure(direct_hist)
    direct_density = plot_density([1.0, 1.5, 2.0, 2.5, 3.0])
    _assert_figure(direct_density)
    direct_cdf = plot_cdf([0, 1, 2, 2])
    _assert_figure(direct_cdf)
    direct_exc = plot_exceedance([0, 1, 2, 2], threshold=1)
    _assert_figure(direct_exc)
    direct_ccdf = plot_ccdf([0, 1, 2, 2])
    _assert_figure(direct_ccdf)
    direct_box = plot_box({"a": [1, 2, 3], "b": [2, 3, 4]}, names=["a", "b"])
    _assert_figure(direct_box)
    direct_violin = plot_violin({"a": [1, 2, 3], "b": [2, 3, 4]}, names=["a", "b"])
    _assert_figure(direct_violin)
    direct_bar = plot_bar(["a", "b", "a"])
    _assert_figure(direct_bar)
    direct_pie = plot_pie(["a", "b", "a"])
    _assert_figure(direct_pie)


def test_tornado_chart_from_sensitivity_mappings_objects_and_fallback():
    result = _model_result()

    class FakeRow:
        def __init__(self, factor, low, high, label=None):
            self.factor = factor
            self.label = label or factor
            self.output_low = low
            self.output_high = high
            self.swing = high - low
            self.absolute_swing = abs(high - low)
            self.baseline = 10.0

    class FakeTornadoResult:
        rows = (
            FakeRow("small", 9.0, 11.0),
            FakeRow("big", 5.0, 17.0, label="Big driver"),
        )

    figure = plot_tornado(FakeTornadoResult(), output="profit")
    axes = _assert_figure(figure)
    assert len(axes.patches) == 2
    assert [label.get_text() for label in axes.get_yticklabels()] == [
        "Big driver",
        "small",
    ]
    assert axes.get_title() == "Tornado chart: profit"
    assert len(axes.lines) >= 1

    mapping_data = {
        "b": {"output_low": 8.0, "output_high": 12.0, "baseline": 10.0},
        "a": {
            "label": "Driver A",
            "output_low": 4.0,
            "output_high": 16.0,
            "baseline": 10.0,
        },
    }
    mapping_chart = result.tornado_chart("y", data=mapping_data)
    axes = _assert_figure(mapping_chart)
    assert len(axes.patches) == 2
    assert [label.get_text() for label in axes.get_yticklabels()] == [
        "Driver A",
        "b",
    ]

    unsorted = result.tornado_chart(
        "y",
        data=mapping_data,
        sort=False,
        show_values=False,
        config=PlotConfig(title="Custom tornado"),
    )
    axes = _assert_figure(unsorted)
    assert axes.get_title() == "Custom tornado"
    assert [label.get_text() for label in axes.get_yticklabels()] == [
        "b",
        "Driver A",
    ]
    assert len(axes.texts) == 0

    positional = result.tornado_chart(mapping_data)
    _assert_figure(positional)
    fallback = result.tornado_chart("y")
    axes = _assert_figure(fallback)
    assert len(axes.patches) >= 2
    assert {label.get_text() for label in axes.get_yticklabels()} == {"c", "flag", "x"}
    assert result.plot(kind="tornado", node="y") is not None

    spec = result.chart_spec("y", kind="tornado", data=mapping_data)
    assert spec["kind"] == "tornado"
    assert result.render_chart_spec(spec).axes
    assert spec["output"] == "y"
    assert len(spec["rows"]) == 2
    json.dumps(spec, allow_nan=False)
    rendered = render_chart_spec(result, spec)
    _assert_figure(rendered)

    with pytest.raises(InvalidParameterError, match="sensitivity data"):
        plot_tornado(None)
    with pytest.raises(InvalidParameterError, match="no rows with output swing"):
        plot_tornado([{"factor": "x"}])
    with pytest.raises(KeyError, match="Unknown node"):
        result.tornado_chart("missing", data=mapping_data)


@pytest.mark.parametrize(
    ("kind", "kwargs"),
    [
        ("histogram", {}),
        ("density", {}),
        ("cdf", {}),
        ("exceedance", {"threshold": 10.0}),
        ("box", {}),
        ("violin", {}),
        ("pie", {}),
        ("bar", {}),
        ("scatter", {"input_node": "x", "output_node": "y", "node": None}),
        ("tornado", {}),
    ],
)
def test_generic_plot_dispatch_and_chart_spec_roundtrip(kind, kwargs):
    result = _model_result(nsim=120)
    node = "choice" if kind in {"pie", "bar"} else "y"
    if kind in {"box", "violin"}:
        node = ["x", "y"]
    if kind == "scatter":
        plot_kwargs = dict(kwargs)
        figure = result.plot(kind=kind, **plot_kwargs)
    else:
        figure = result.plot(node, kind=kind, **kwargs)
    _assert_figure(figure)

    spec = result.chart_spec(
        "y" if kind not in {"pie", "bar"} else "choice",
        kind=kind,
        **({} if kind != "exceedance" else {"threshold": 10.0}),
        **({"input_node": "x", "output_node": "y"} if kind == "scatter" else {}),
    )
    assert spec["kind"] == kind
    json.dumps(spec, allow_nan=False)
    rendered = render_chart_spec(result, spec)
    _assert_figure(rendered)

    if kind == "pie":
        figure = result.plot(kind="pie", node="choice")
        _assert_figure(figure)

    with pytest.raises(InvalidParameterError, match="Unknown chart kind"):
        result.plot("y", kind="unknown")


def test_save_paths_are_explicit_and_headless_figures_close(tmp_path, monkeypatch):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    result = _model_result(nsim=80)

    figure = result.histogram("x")
    _assert_figure(figure)
    assert list(cwd.iterdir()) == []
    assert plt.get_fignums() == []

    explicit = tmp_path / "nested" / "explicit.png"
    saved = result.histogram("x", save_path=explicit, save_kwargs={"dpi": 72})
    _assert_figure(saved)
    assert explicit.is_file()
    assert list(cwd.iterdir()) == []
    assert list(explicit.parent.iterdir()) == [explicit]

    no_suffix = tmp_path / "no_extension"
    result.plot_cdf("x", save_path=no_suffix)
    assert no_suffix.is_file()
    assert not (tmp_path / "no_extension.png").exists()

    alias_path = tmp_path / "alias_output.png"
    result.histogram("x", output_path=alias_path)
    assert alias_path.is_file()

    rejected = tmp_path / "directory"
    rejected.mkdir()
    with pytest.raises(InvalidParameterError, match="directory"):
        result.histogram("x", save_path=rejected)
    with pytest.raises(InvalidParameterError, match="must not be empty"):
        result.histogram("x", save_path="")
    with pytest.raises(InvalidParameterError, match="filesystem path"):
        result.histogram("x", save_path=object())
    with pytest.raises(InvalidParameterError, match="Matplotlib Figure"):
        save_figure(object(), tmp_path / "bad.png")

    closed = result.bar("c", save_path=tmp_path / "closed.png", close=True)
    assert (tmp_path / "closed.png").is_file()
    assert closed.axes == []
    assert plt.get_fignums() == []
    assert list(cwd.iterdir()) == []


def test_chart_spec_is_side_effect_free_and_plot_result_helper():
    result = _model_result(nsim=80)
    spec = build_chart_spec(result, "y", kind="histogram", bins=9)
    assert spec["kind"] == "histogram"
    assert spec["node"] == "y"
    assert spec["options"]["bins"] == 9
    assert spec["save_path"] is None
    json.dumps(spec, allow_nan=False)

    figure = plot_result(result, "y", kind="histogram", config=spec["config"])
    _assert_figure(figure)
    rendered = render_chart_spec(result, spec)
    axes = _assert_figure(rendered)
    assert len(axes.patches) == 9
    assert tornado_chart is plot_tornado


def test_legacy_generate_histogram_and_piechart_delegate_and_warn(
    tmp_path, monkeypatch, capsys
):
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    project = RiskProject(seed=7, nsim=25)
    project.add_random("volume", "triangular", {"left": 0.0, "mode": 1.0, "right": 2.0})
    project.eval("volume")
    output_dir = tmp_path / "legacy"

    with pytest.warns(DeprecationWarning, match="generate_histogram"):
        project.generate_histogram(
            "volume",
            title="Volume",
            file_path=output_dir,
            bins=6,
            legend=True,
        )
    histogram_path = Path(project.last_generated_graphic)
    assert histogram_path.is_file()
    assert histogram_path.parent == output_dir
    assert histogram_path.name == "volume_histogram_1.png"

    with pytest.warns(DeprecationWarning, match="generate_piechart"):
        project.generate_piechart("volume", title="Volume", file_path=output_dir)
    pie_path = Path(project.last_generated_graphic)
    assert pie_path.is_file()
    assert pie_path.parent == output_dir
    assert pie_path.name == "volume_histogram_2.png"
    assert "Plot saved in file:" in capsys.readouterr().out
    assert list(cwd.iterdir()) == []

    fallback_project = RiskProject(seed=1, nsim=10)
    fallback_project.add_random("x", "triangular", {"left": 0, "mode": 1, "right": 2})
    fallback_project.eval("x")
    with pytest.warns(DeprecationWarning):
        fallback_project.generate_histogram("x")
    temporary_path = Path(fallback_project.last_generated_graphic)
    try:
        assert temporary_path.is_file()
        assert temporary_path.parent != cwd
        assert list(cwd.iterdir()) == []
    finally:
        shutil.rmtree(temporary_path.parent, ignore_errors=True)
