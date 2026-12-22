"""Headless-first Matplotlib visualization for simulation results.

The visualization layer returns :class:`matplotlib.figure.Figure` objects and
writes files only when an explicit ``save_path`` is supplied.  It avoids
mutating global Matplotlib/Seaborn state by constructing object-oriented
figures with explicit :class:`matplotlib.backends.backend_agg.FigureCanvasAgg`
canvases and applying a deterministic :class:`PlotTheme` directly to each axis.

Charts are available through :class:`skrisk.results.SimulationResult` methods
(``histogram``, ``density``, ``plot_cdf``, ``plot_exceedance``, ``box``,
``violin``, ``pie``, ``bar``, ``scatter`` and ``tornado_chart``) and through
the module-level functions in this module for raw arrays.
"""

from __future__ import annotations

import math
import numbers
import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from scipy import stats as scipy_stats

from .analytics import _infer_kind
from .exceptions import InvalidParameterError

__all__ = [
    "DEFAULT_PALETTE",
    "DEFAULT_THEME",
    "PlotConfig",
    "PlotTheme",
    "VisualizationConfig",
    "build_chart_spec",
    "chart_spec",
    "close_figure",
    "plot_bar",
    "plot_box",
    "plot_ccdf",
    "plot_cdf",
    "plot_density",
    "plot_exceedance",
    "plot_histogram",
    "plot_pie",
    "plot_result",
    "plot_scatter",
    "plot_tornado",
    "plot_violin",
    "render_chart_spec",
    "save_figure",
    "tornado_chart",
]

DEFAULT_PALETTE: tuple[str, ...] = (
    "#30a2da",
    "#fc4f30",
    "#e5ae38",
    "#6d904f",
    "#8b8b8b",
    "#7b6cf6",
    "#e56b6f",
    "#2d6a4f",
)

_KIND_ALIASES = {
    "hist": "histogram",
    "histogram": "histogram",
    "density": "density",
    "kde": "density",
    "density_plot": "density",
    "cdf": "cdf",
    "ecdf": "cdf",
    "cumulative": "cdf",
    "exceedance": "exceedance",
    "ccdf": "exceedance",
    "survival": "exceedance",
    "exceedance_ccdf": "exceedance",
    "box": "box",
    "boxplot": "box",
    "violin": "violin",
    "violinplot": "violin",
    "pie": "pie",
    "piechart": "pie",
    "pie_chart": "pie",
    "bar": "bar",
    "barchart": "bar",
    "bar_chart": "bar",
    "scatter": "scatter",
    "scatterplot": "scatter",
    "scatter_plot": "scatter",
    "tornado": "tornado",
    "tornado_chart": "tornado",
    "tornado_plot": "tornado",
}


def _json_safe(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [_json_safe(item) for item in value.tolist()]
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _finite_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


@dataclass(frozen=True)
class PlotTheme:
    """Deterministic visual theme applied explicitly to figures and axes."""

    name: str = "skrisk"
    palette: tuple[str, ...] = DEFAULT_PALETTE
    figure_facecolor: str = "#ffffff"
    axes_facecolor: str = "#ffffff"
    text_color: str = "#1f2933"
    grid_color: str = "#d9e2ec"
    spine_color: str = "#b6c2cf"
    grid: bool = True
    grid_alpha: float = 0.35
    title_size: float = 12.0
    label_size: float = 10.0
    tick_size: float = 9.0
    line_width: float = 1.8
    legend_frameon: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise InvalidParameterError("PlotTheme name must be a non-empty string.")
        palette = tuple(str(color) for color in self.palette)
        if not palette:
            raise InvalidParameterError("PlotTheme palette must not be empty.")
        object.__setattr__(self, "palette", palette)
        for name in (
            "grid_alpha",
            "title_size",
            "label_size",
            "tick_size",
            "line_width",
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, numbers.Real)
                or not math.isfinite(float(value))
                or float(value) <= 0
            ):
                raise InvalidParameterError(
                    f"PlotTheme {name} must be a positive finite number."
                )

    def color(self, index: int) -> str:
        """Return the deterministic palette color at ``index``."""
        return self.palette[int(index) % len(self.palette)]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the theme to a JSON-friendly dictionary."""
        return {
            "name": self.name,
            "palette": list(self.palette),
            "figure_facecolor": self.figure_facecolor,
            "axes_facecolor": self.axes_facecolor,
            "text_color": self.text_color,
            "grid_color": self.grid_color,
            "spine_color": self.spine_color,
            "grid": self.grid,
            "grid_alpha": self.grid_alpha,
            "title_size": self.title_size,
            "label_size": self.label_size,
            "tick_size": self.tick_size,
            "line_width": self.line_width,
            "legend_frameon": self.legend_frameon,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | PlotTheme) -> PlotTheme:
        """Construct a theme from :meth:`to_dict` data."""
        if isinstance(data, PlotTheme):
            return data
        if not isinstance(data, Mapping):
            raise InvalidParameterError("Plot theme must be a PlotTheme or mapping.")
        allowed = {item.name for item in fields(cls)}
        unknown = set(data) - allowed
        if unknown:
            raise InvalidParameterError(f"Unknown PlotTheme fields: {sorted(unknown)}.")
        values = dict(data)
        if "palette" in values:
            values["palette"] = tuple(values["palette"])
        return cls(**values)


DEFAULT_THEME = PlotTheme()


@dataclass(frozen=True)
class PlotConfig:
    """Per-chart configuration with deterministic defaults."""

    title: str | None = None
    xlabel: str | None = None
    ylabel: str | None = None
    figsize: tuple[float, float] = (7.0, 4.5)
    dpi: int = 100
    bins: int | str | Sequence[float] = 30
    density: bool = False
    kde: bool = False
    alpha: float = 0.75
    color: str | None = None
    grid: bool | None = None
    legend: bool = True
    show_mean: bool = False
    show_median: bool = False
    quantiles: tuple[float, ...] = ()
    marker_size: float = 18.0
    line_width: float | None = None
    rotate_xticks: float | None = None
    autopct: str | None = "%.1f%%"
    sort: bool | None = None
    show_values: bool = True
    theme: PlotTheme = DEFAULT_THEME

    def __post_init__(self) -> None:
        figsize = tuple(self.figsize)
        if len(figsize) != 2:
            raise InvalidParameterError("PlotConfig figsize must have two values.")
        for value in figsize:
            if (
                isinstance(value, bool)
                or not isinstance(value, numbers.Real)
                or not math.isfinite(float(value))
                or float(value) <= 0
            ):
                raise InvalidParameterError(
                    "PlotConfig figsize values must be positive finite numbers."
                )
        object.__setattr__(self, "figsize", (float(figsize[0]), float(figsize[1])))
        if (
            isinstance(self.dpi, bool)
            or not isinstance(self.dpi, numbers.Integral)
            or int(self.dpi) <= 0
        ):
            raise InvalidParameterError("PlotConfig dpi must be a positive integer.")
        object.__setattr__(self, "dpi", int(self.dpi))
        quantiles = tuple(float(item) for item in (self.quantiles or ()))
        for value in quantiles:
            if not math.isfinite(value) or not 0.0 <= value <= 1.0:
                raise InvalidParameterError(
                    "PlotConfig quantiles must be fractions in [0, 1]."
                )
        object.__setattr__(self, "quantiles", quantiles)
        if isinstance(self.alpha, bool) or not 0.0 <= float(self.alpha) <= 1.0:
            raise InvalidParameterError("PlotConfig alpha must be between 0 and 1.")
        if isinstance(self.marker_size, bool) or float(self.marker_size) <= 0:
            raise InvalidParameterError(
                "PlotConfig marker_size must be a positive number."
            )
        object.__setattr__(self, "theme", _coerce_theme(self.theme))

    def with_options(self, **options: Any) -> PlotConfig:
        """Return a copy with selected field overrides applied."""
        return replace(self, **options)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the configuration to a JSON-friendly dictionary."""
        return {
            "title": self.title,
            "xlabel": self.xlabel,
            "ylabel": self.ylabel,
            "figsize": list(self.figsize),
            "dpi": self.dpi,
            "bins": _json_safe(self.bins),
            "density": self.density,
            "kde": self.kde,
            "alpha": self.alpha,
            "color": self.color,
            "grid": self.grid,
            "legend": self.legend,
            "show_mean": self.show_mean,
            "show_median": self.show_median,
            "quantiles": list(self.quantiles),
            "marker_size": self.marker_size,
            "line_width": self.line_width,
            "rotate_xticks": self.rotate_xticks,
            "autopct": self.autopct,
            "sort": self.sort,
            "show_values": self.show_values,
            "theme": self.theme.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | PlotConfig) -> PlotConfig:
        """Construct a configuration from :meth:`to_dict` data."""
        if isinstance(data, PlotConfig):
            return data
        if not isinstance(data, Mapping):
            raise InvalidParameterError("PlotConfig must be provided as a mapping.")
        allowed = {item.name for item in fields(cls)}
        unknown = set(data) - allowed
        if unknown:
            raise InvalidParameterError(
                f"Unknown PlotConfig fields: {sorted(unknown)}."
            )
        values = dict(data)
        if "figsize" in values:
            values["figsize"] = tuple(values["figsize"])
        if "quantiles" in values:
            values["quantiles"] = tuple(values["quantiles"])
        if "theme" in values:
            values["theme"] = _coerce_theme(values["theme"])
        return cls(**values)


def _coerce_theme(value: Any) -> PlotTheme:
    if value is None:
        return DEFAULT_THEME
    if isinstance(value, PlotTheme):
        return value
    if isinstance(value, Mapping):
        return PlotTheme.from_dict(value)
    raise InvalidParameterError("theme must be a PlotTheme or mapping.")


@dataclass(frozen=True)
class VisualizationConfig:
    """Theme plus default and per-node :class:`PlotConfig` overrides."""

    theme: PlotTheme = DEFAULT_THEME
    default: PlotConfig | None = None
    nodes: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        theme = _coerce_theme(self.theme) if self.theme is not None else DEFAULT_THEME
        if self.default is None:
            base = PlotConfig(theme=theme)
        else:
            base = PlotConfig.from_dict(self.default)
            if base.theme == DEFAULT_THEME and theme != DEFAULT_THEME:
                base = replace(base, theme=theme)
            elif self.theme is not DEFAULT_THEME:
                base = replace(base, theme=theme)
        default_plot = PlotConfig()
        normalized: dict[str, PlotConfig] = {}
        for name, entry in dict(self.nodes or {}).items():
            if not isinstance(name, str) or not name:
                raise InvalidParameterError(
                    "VisualizationConfig node keys must be non-empty strings."
                )
            if isinstance(entry, PlotConfig):
                overrides = {
                    item.name: getattr(entry, item.name)
                    for item in fields(PlotConfig)
                    if getattr(entry, item.name) != getattr(default_plot, item.name)
                }
                normalized[name] = replace(base, **overrides)
            elif isinstance(entry, Mapping):
                normalized[name] = replace(base, **dict(entry))
            else:
                raise InvalidParameterError(
                    f"VisualizationConfig entry for node {name!r} must be a "
                    "PlotConfig or mapping."
                )
        object.__setattr__(self, "theme", theme)
        object.__setattr__(self, "default", base)
        object.__setattr__(self, "nodes", normalized)

    def for_node(self, node: str | None) -> PlotConfig:
        """Return the resolved configuration for ``node``."""
        assert self.default is not None
        if node is not None and node in self.nodes:
            return self.nodes[node]
        return self.default

    def with_theme(self, theme: PlotTheme | Mapping[str, Any]) -> VisualizationConfig:
        """Return a new config with a different theme applied consistently."""
        new_theme = _coerce_theme(theme)
        assert self.default is not None
        new_default = replace(self.default, theme=new_theme)
        new_nodes = {
            name: replace(config, theme=new_theme)
            for name, config in self.nodes.items()
        }
        return VisualizationConfig(
            theme=new_theme,
            default=new_default,
            nodes=new_nodes,
        )

    def with_node(
        self,
        node: str,
        config: PlotConfig | Mapping[str, Any] | None = None,
        **overrides: Any,
    ) -> VisualizationConfig:
        """Return a new config with an override for one node/output."""
        if not isinstance(node, str) or not node:
            raise InvalidParameterError("node name must be a non-empty string.")
        assert self.default is not None
        base = self.nodes.get(node, self.default)
        if isinstance(config, PlotConfig):
            base = config
        elif isinstance(config, Mapping):
            base = replace(base, **dict(config))
        elif config is not None:
            raise InvalidParameterError(
                "node config must be a PlotConfig, mapping or None."
            )
        if "theme" in overrides:
            overrides["theme"] = _coerce_theme(overrides["theme"])
        new_nodes = dict(self.nodes)
        new_nodes[node] = replace(base, **overrides)
        return VisualizationConfig(
            theme=self.theme,
            default=self.default,
            nodes=new_nodes,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize the config to a JSON-friendly dictionary."""
        assert self.default is not None
        return {
            "theme": self.theme.to_dict(),
            "default": self.default.to_dict(),
            "nodes": {name: config.to_dict() for name, config in self.nodes.items()},
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any] | VisualizationConfig):
        """Construct a configuration from :meth:`to_dict` data."""
        if isinstance(data, VisualizationConfig):
            return data
        if not isinstance(data, Mapping):
            raise InvalidParameterError(
                "VisualizationConfig must be provided as a mapping."
            )
        allowed = {"theme", "default", "nodes"}
        unknown = set(data) - allowed
        if unknown:
            raise InvalidParameterError(
                f"Unknown VisualizationConfig fields: {sorted(unknown)}."
            )
        return cls(
            theme=data.get("theme", DEFAULT_THEME),
            default=data.get("default"),
            nodes=data.get("nodes", {}),
        )


def _resolve_config(
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None,
    theme: PlotTheme | Mapping[str, Any] | None,
    node: str | None,
    options: dict[str, Any],
) -> PlotConfig:
    if config is None:
        base = PlotConfig()
    elif isinstance(config, VisualizationConfig):
        base = config.for_node(node)
    elif isinstance(config, PlotConfig):
        base = config
    elif isinstance(config, Mapping):
        if set(config).intersection({"default", "nodes"}):
            base = VisualizationConfig.from_dict(config).for_node(node)
        else:
            base = PlotConfig.from_dict(config)
    else:
        raise InvalidParameterError(
            "config must be a PlotConfig, VisualizationConfig, mapping or None."
        )
    if theme is not None:
        base = replace(base, theme=_coerce_theme(theme))
    updates: dict[str, Any] = {}
    for item in fields(PlotConfig):
        if item.name in options:
            updates[item.name] = options.pop(item.name)
    if "theme" in updates:
        updates["theme"] = _coerce_theme(updates["theme"])
    if updates:
        base = replace(base, **updates)
    return base


def _normalize_kind(kind: Any) -> str:
    if not isinstance(kind, str) or not kind.strip():
        raise InvalidParameterError("kind must be a non-empty chart kind string.")
    key = kind.strip().lower().replace(" ", "_").replace("-", "_")
    canonical = _KIND_ALIASES.get(key)
    if canonical is None:
        raise InvalidParameterError(
            f"Unknown chart kind {kind!r}; available kinds: "
            + ", ".join(sorted(set(_KIND_ALIASES.values())))
            + "."
        )
    return canonical


def _as_1d_array(values: Any, *, context: str = "values") -> np.ndarray:
    try:
        array = np.asarray(values)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"{context} must be a one-dimensional array-like: {exc}"
        ) from exc
    if array.ndim == 0:
        array = array.reshape(1)
    elif array.ndim != 1:
        array = array.reshape(-1)
    return array


def _numeric_array(
    values: Any,
    *,
    context: str,
    allow_bool: bool = True,
) -> tuple[np.ndarray, str]:
    array = _as_1d_array(values, context=context)
    kind = _infer_kind(array)
    if kind in {"categorical", "object"}:
        raise InvalidParameterError(
            f"{context} requires numeric or boolean observations (got {kind})."
        )
    if kind == "boolean":
        if not allow_bool:
            raise InvalidParameterError(f"{context} requires numeric observations.")
        numeric = array.astype(float)
        if not np.all(np.isfinite(numeric)):
            raise InvalidParameterError(f"{context} contains non-finite observations.")
        if numeric.size == 0:
            raise InvalidParameterError(f"{context} contains no observations.")
        return numeric, "boolean"
    try:
        numeric = array.astype(float)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"{context} requires numeric observations: {exc}"
        ) from exc
    finite = np.isfinite(numeric)
    if not np.any(finite):
        raise InvalidParameterError(f"{context} contains no finite observations.")
    return numeric[finite], kind


def _category_counts(
    values: Any, *, context: str = "values"
) -> tuple[list[str], np.ndarray]:
    array = _as_1d_array(values, context=context)
    if array.size == 0:
        raise InvalidParameterError(f"{context} contains no observations.")
    try:
        unique, counts = np.unique(array, return_counts=True)
    except TypeError:
        counts_map: dict[str, int] = {}
        for item in array:
            key = str(item.item() if isinstance(item, np.generic) else item)
            counts_map[key] = counts_map.get(key, 0) + 1
        labels = sorted(counts_map)
        counts = np.asarray([counts_map[label] for label in labels], dtype=float)
        return labels, counts
    labels = [
        str(item.item() if isinstance(item, np.generic) else item) for item in unique
    ]
    return labels, counts.astype(float)


def _palette_for(count: int, config: PlotConfig) -> list[str]:
    theme = config.theme
    if count <= 0:
        return []
    colors = [theme.color(index) for index in range(count)]
    if config.color:
        colors[0] = config.color
    return colors


def _new_figure_and_axes(config: PlotConfig, ax: Any = None):
    if ax is not None:
        figure = getattr(ax, "figure", None)
        if not isinstance(figure, Figure):
            raise InvalidParameterError("ax must be a Matplotlib Axes with a Figure.")
        _style_axes(ax, config)
        return figure, ax
    figure = Figure(figsize=config.figsize, dpi=config.dpi)
    FigureCanvasAgg(figure)
    axes = figure.add_subplot(111)
    _style_axes(axes, config)
    return figure, axes


def _style_axes(axes: Any, config: PlotConfig) -> None:
    theme = config.theme
    figure = axes.figure
    if figure is not None:
        figure.patch.set_facecolor(theme.figure_facecolor)
    axes.set_facecolor(theme.axes_facecolor)
    for spine in axes.spines.values():
        spine.set_color(theme.spine_color)
        spine.set_linewidth(0.8)
    axes.tick_params(axis="both", colors=theme.text_color, labelsize=theme.tick_size)
    use_grid = theme.grid if config.grid is None else bool(config.grid)
    if use_grid:
        axes.grid(
            True,
            color=theme.grid_color,
            alpha=theme.grid_alpha,
            linewidth=0.8,
        )
    else:
        axes.grid(False)
    axes.set_axisbelow(True)


def _apply_titles(
    axes: Any,
    config: PlotConfig,
    *,
    default_title: str = "",
    default_xlabel: str = "",
    default_ylabel: str = "",
) -> None:
    theme = config.theme
    title = config.title if config.title is not None else default_title
    xlabel = config.xlabel if config.xlabel is not None else default_xlabel
    ylabel = config.ylabel if config.ylabel is not None else default_ylabel
    if title is not None:
        axes.set_title(title, color=theme.text_color, fontsize=theme.title_size)
    if xlabel is not None:
        axes.set_xlabel(
            xlabel,
            color=theme.text_color,
            fontsize=theme.label_size,
        )
    if ylabel is not None:
        axes.set_ylabel(
            ylabel,
            color=theme.text_color,
            fontsize=theme.label_size,
        )
    if config.rotate_xticks is not None:
        for label in axes.get_xticklabels():
            label.set_rotation(config.rotate_xticks)
            label.set_ha("right")
            label.set_color(theme.text_color)


def _add_legend(axes: Any, config: PlotConfig) -> None:
    if not config.legend:
        return
    handles, labels = axes.get_legend_handles_labels()
    if not handles:
        return
    legend = axes.legend(
        handles,
        labels,
        frameon=config.theme.legend_frameon,
        fontsize=config.theme.tick_size,
    )
    for text in legend.get_texts():
        text.set_color(config.theme.text_color)


def _resolve_save_path(save_path: Any) -> Path | None:
    if save_path is None:
        return None
    try:
        raw = os.fspath(save_path)
    except TypeError as exc:
        raise InvalidParameterError(
            "save_path must be a filesystem path or None."
        ) from exc
    if not raw:
        raise InvalidParameterError("save_path must not be empty.")
    path = Path(raw).expanduser()
    if path.exists() and path.is_dir():
        raise InvalidParameterError(
            f"save_path {str(path)!r} is a directory; provide an explicit file path."
        )
    return path


def _consume_save_alias(
    save_path: str | os.PathLike[str] | None,
    options: dict[str, Any],
) -> str | os.PathLike[str] | None:
    alias = options.pop("output_path", None)
    if save_path is None and alias is not None:
        return alias
    return save_path


def save_figure(
    figure: Figure,
    save_path: str | os.PathLike[str],
    *,
    close: bool = False,
    **save_kwargs: Any,
) -> Path:
    """Save ``figure`` to exactly ``save_path`` without extra side files."""
    if not isinstance(figure, Figure):
        raise InvalidParameterError("save_figure expects a Matplotlib Figure.")
    path = _resolve_save_path(save_path)
    assert path is not None
    path.parent.mkdir(parents=True, exist_ok=True)
    kwargs = dict(save_kwargs)
    if not path.suffix and "format" not in kwargs:
        kwargs["format"] = "png"
    figure.savefig(path, **kwargs)
    if close:
        close_figure(figure)
    return path


def close_figure(figure: Figure) -> None:
    """Release axes/artists from a figure after optional saving."""
    if isinstance(figure, Figure):
        figure.clear()


def _finalize_figure(
    figure: Figure,
    *,
    save_path: Any,
    save_kwargs: Mapping[str, Any] | None,
    close: bool,
) -> Figure:
    if save_path is not None:
        save_figure(
            figure,
            save_path,
            close=False,
            **dict(save_kwargs or {}),
        )
    if close:
        close_figure(figure)
    return figure


def _display_name(name: str | None, default: str) -> str:
    if name is not None and str(name):
        return str(name)
    return default


def _format_number(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return f"{float(value):g}"


def _draw_kde(
    axes: Any,
    values: np.ndarray,
    *,
    color: str,
    line_width: float,
    label: str,
) -> bool:
    if values.size < 2 or float(np.ptp(values)) <= 0.0:
        return False
    try:
        density = scipy_stats.gaussian_kde(values)
    except (ValueError, np.linalg.LinAlgError):
        return False
    grid = np.linspace(float(values.min()), float(values.max()), 200)
    try:
        curve = density(grid)
    except (ValueError, np.linalg.LinAlgError):
        return False
    axes.plot(grid, curve, color=color, linewidth=line_width, label=label)
    return True


def _plot_histogram_values(
    values: Any,
    *,
    name: str | None,
    config: PlotConfig,
    ax: Any = None,
    force_kde: bool = False,
    save_path: Any = None,
    save_kwargs: Mapping[str, Any] | None = None,
    close: bool = False,
    artist_kwargs: Mapping[str, Any] | None = None,
) -> Figure:
    numeric, kind = _numeric_array(
        values,
        context=f"histogram for node {name!r}" if name else "histogram",
    )
    theme = config.theme
    color = config.color or theme.color(0)
    figure, axes = _new_figure_and_axes(config, ax)
    artist_kwargs = dict(artist_kwargs or {})
    artist_kwargs.pop("kde", None)

    unique_count = int(np.unique(numeric).size)
    discrete_bar = kind == "boolean" or (kind == "discrete" and unique_count <= 20)
    if force_kde and config.density is False:
        config = replace(config, density=True)

    if discrete_bar:
        unique, counts = np.unique(numeric, return_counts=True)
        heights = counts / counts.sum() if config.density else counts
        positions = np.arange(unique.size)
        bar_opts: dict[str, Any] = {
            "color": color,
            "alpha": config.alpha,
            "edgecolor": theme.axes_facecolor,
            "linewidth": 0.6,
        }
        bar_opts.update(artist_kwargs)
        axes.bar(positions, heights, **bar_opts)
        labels = [
            ("False" if value == 0 else "True")
            if kind == "boolean"
            else _format_number(value)
            for value in unique
        ]
        axes.set_xticks(positions, labels)
        axes.set_xlim(-0.6, max(0.6, positions[-1] + 0.6))
        ylabel = "Probability" if config.density else "Frequency"
        _apply_titles(
            axes,
            config,
            default_title=_display_name(name, "Distribution"),
            default_xlabel=_display_name(name, "Value"),
            default_ylabel=ylabel,
        )
    else:
        if config.kde and not config.density:
            config = replace(config, density=True)
        hist_opts: dict[str, Any] = {
            "bins": config.bins,
            "density": config.density,
            "color": color,
            "alpha": config.alpha,
            "edgecolor": theme.axes_facecolor,
            "linewidth": 0.6,
        }
        hist_opts.update(artist_kwargs)
        axes.hist(numeric, **hist_opts)
        if config.kde or force_kde:
            _draw_kde(
                axes,
                numeric,
                color=theme.color(1),
                line_width=config.line_width or theme.line_width,
                label="Density",
            )
        if config.show_mean:
            mean = float(np.mean(numeric))
            axes.axvline(
                mean,
                color=theme.color(2),
                linestyle="--",
                linewidth=1.2,
                label=f"Mean {mean:.4g}",
            )
        if config.show_median:
            median = float(np.median(numeric))
            axes.axvline(
                median,
                color=theme.color(3),
                linestyle=":",
                linewidth=1.2,
                label=f"Median {median:.4g}",
            )
        for quantile in config.quantiles:
            value = float(np.quantile(numeric, quantile))
            axes.axvline(
                value,
                color=theme.color(4),
                linestyle="-.",
                linewidth=1.0,
                label=f"q{quantile:g} {value:.4g}",
            )
        ylabel = "Density" if config.density else "Frequency"
        _apply_titles(
            axes,
            config,
            default_title=_display_name(name, "Distribution"),
            default_xlabel=_display_name(name, "Value"),
            default_ylabel=ylabel,
        )

    _add_legend(axes, config)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def plot_histogram(
    values: Any,
    *,
    name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot a histogram or aligned discrete frequency bars for ``values``."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, name, options)
    return _plot_histogram_values(
        values,
        name=name,
        config=resolved,
        ax=ax,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
        artist_kwargs=options,
    )


def plot_density(
    values: Any,
    *,
    name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot a density histogram with an empirical Gaussian KDE overlay."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, name, options)
    resolved = replace(resolved, density=True)
    return _plot_histogram_values(
        values,
        name=name,
        config=resolved,
        ax=ax,
        force_kde=True,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
        artist_kwargs=options,
    )


def plot_cdf(
    values: Any,
    *,
    name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot the empirical cumulative distribution function (ECDF)."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, name, options)
    numeric, kind = _numeric_array(
        values,
        context=f"CDF for node {name!r}" if name else "CDF",
    )
    figure, axes = _new_figure_and_axes(resolved, ax)
    theme_obj = resolved.theme
    color = resolved.color or theme_obj.color(0)
    line_width = resolved.line_width or theme_obj.line_width
    artist_kwargs = dict(options)
    artist_kwargs.setdefault("color", color)
    artist_kwargs.setdefault("linewidth", line_width)
    artist_kwargs.setdefault("where", "post")
    if kind in {"boolean", "discrete"}:
        unique, counts = np.unique(numeric, return_counts=True)
        cumulative = np.cumsum(counts) / counts.sum()
        axes.step(unique, cumulative, **artist_kwargs)
        if kind == "boolean":
            axes.set_xticks([0.0, 1.0], ["False", "True"])
    else:
        sorted_values = np.sort(numeric)
        cumulative = np.arange(1, sorted_values.size + 1) / sorted_values.size
        axes.step(sorted_values, cumulative, **artist_kwargs)
    axes.set_ylim(0.0, 1.05)
    if resolved.show_mean:
        mean = float(np.mean(numeric))
        axes.axvline(
            mean,
            color=theme_obj.color(2),
            linestyle="--",
            linewidth=1.2,
            label=f"Mean {mean:.4g}",
        )
    if resolved.show_median:
        median = float(np.median(numeric))
        axes.axvline(
            median,
            color=theme_obj.color(3),
            linestyle=":",
            linewidth=1.2,
            label=f"Median {median:.4g}",
        )
    for quantile in resolved.quantiles:
        value = float(np.quantile(numeric, quantile))
        axes.axvline(
            value,
            color=theme_obj.color(4),
            linestyle="-.",
            linewidth=1.0,
            label=f"q{quantile:g} {value:.4g}",
        )
    _apply_titles(
        axes,
        resolved,
        default_title=_display_name(name, "CDF"),
        default_xlabel=_display_name(name, "Value"),
        default_ylabel="Cumulative probability",
    )
    _add_legend(axes, resolved)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def plot_exceedance(
    values: Any,
    *,
    name: str | None = None,
    threshold: float | None = None,
    inclusive: bool = False,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot an exceedance/CCDF curve ``P(X > x)`` (or ``P(X >= x)``)."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, name, options)
    numeric, kind = _numeric_array(
        values,
        context=f"exceedance curve for node {name!r}" if name else "exceedance curve",
    )
    unique, counts = np.unique(numeric, return_counts=True)
    total = float(counts.sum())
    cumulative = np.cumsum(counts)
    if inclusive:
        survival = (total - cumulative + counts) / total
    else:
        survival = (total - cumulative) / total
    figure, axes = _new_figure_and_axes(resolved, ax)
    theme_obj = resolved.theme
    color = resolved.color or theme_obj.color(0)
    line_width = resolved.line_width or theme_obj.line_width
    artist_kwargs = dict(options)
    artist_kwargs.setdefault("color", color)
    artist_kwargs.setdefault("linewidth", line_width)
    artist_kwargs.setdefault("where", "post")
    axes.step(unique, survival, **artist_kwargs)
    if kind == "boolean":
        axes.set_xticks([0.0, 1.0], ["False", "True"])
    if threshold is not None:
        if isinstance(threshold, bool) or not isinstance(threshold, numbers.Real):
            raise InvalidParameterError("threshold must be a finite real number.")
        threshold_value = float(threshold)
        if not math.isfinite(threshold_value):
            raise InvalidParameterError("threshold must be a finite real number.")
        probability = float(
            np.mean(numeric >= threshold_value)
            if inclusive
            else np.mean(numeric > threshold_value)
        )
        operator = ">=" if inclusive else ">"
        axes.axvline(
            threshold_value,
            color=theme_obj.color(2),
            linestyle="--",
            linewidth=1.3,
            label=f"Threshold {threshold_value:.4g}",
        )
        axes.axhline(
            probability,
            color=theme_obj.color(2),
            linestyle=":",
            linewidth=1.2,
            label=f"P(X {operator} {threshold_value:.4g}) = {probability:.4g}",
        )
    axes.set_ylim(0.0, 1.05)
    _apply_titles(
        axes,
        resolved,
        default_title=_display_name(name, "Exceedance curve"),
        default_xlabel=_display_name(name, "Value"),
        default_ylabel="Exceedance probability",
    )
    _add_legend(axes, resolved)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def plot_ccdf(values: Any, **kwargs: Any) -> Figure:
    """Alias for :func:`plot_exceedance`."""
    return plot_exceedance(values, **kwargs)


def _series_mapping(
    data: Any,
    *,
    names: Sequence[str] | None = None,
    name: str | None = None,
) -> tuple[list[str], list[np.ndarray], list[str]]:
    if isinstance(data, Mapping):
        items = list(data.items())
    elif (
        isinstance(data, (list, tuple))
        and data
        and all(isinstance(item, (list, tuple, np.ndarray)) for item in data)
    ):
        labels = list(names) if names is not None else []
        items = [
            (labels[index] if index < len(labels) else f"series_{index + 1}", item)
            for index, item in enumerate(data)
        ]
    else:
        items = [(name or "value", data)]
    if names is not None and not isinstance(data, Mapping):
        labels = list(names)
    else:
        labels = [str(label) for label, _ in items]
    arrays: list[np.ndarray] = []
    kinds: list[str] = []
    for label, item in items:
        numeric, kind = _numeric_array(item, context=f"series {label!r}")
        arrays.append(numeric)
        kinds.append(kind)
    if not arrays:
        raise InvalidParameterError("At least one data series is required.")
    return labels, arrays, kinds


def plot_box(
    data: Any,
    *,
    names: Sequence[str] | None = None,
    name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot box-and-whisker summaries for one or more numeric series."""
    options = dict(kwargs)
    config_node = name if name is not None else (names[0] if names else None)
    resolved = _resolve_config(config, theme, config_node, options)
    labels, arrays, kinds = _series_mapping(data, names=names, name=name)
    figure, axes = _new_figure_and_axes(resolved, ax)
    theme_obj = resolved.theme
    box_opts: dict[str, Any] = {
        "patch_artist": True,
        "widths": 0.6,
        "showmeans": resolved.show_mean,
        "manage_ticks": False,
    }
    box_opts.update(options)
    result = axes.boxplot(arrays, **box_opts)
    for index, patch in enumerate(result.get("boxes", [])):
        patch.set_facecolor(theme_obj.color(index))
        patch.set_alpha(resolved.alpha)
        patch.set_edgecolor(theme_obj.text_color)
        patch.set_linewidth(1.0)
    for key in ("whiskers", "caps"):
        for index, line in enumerate(result.get(key, [])):
            line.set_color(theme_obj.color(index // 2))
            line.set_linewidth(1.0)
    for index, line in enumerate(result.get("medians", [])):
        line.set_color(theme_obj.text_color)
        line.set_linewidth(1.6)
    for index, line in enumerate(result.get("means", [])):
        line.set_marker("o")
        line.set_markerfacecolor(theme_obj.color(index))
        line.set_markeredgecolor(theme_obj.text_color)
    positions = np.arange(1, len(labels) + 1)
    axes.set_xticks(positions, labels)
    if all(kind == "boolean" for kind in kinds):
        axes.set_yticks([0.0, 1.0], ["False", "True"])
    ylabel = resolved.ylabel if resolved.ylabel is not None else "Value"
    _apply_titles(
        axes,
        resolved,
        default_title=", ".join(labels),
        default_xlabel=resolved.xlabel if resolved.xlabel is not None else "",
        default_ylabel=ylabel,
    )
    _add_legend(axes, resolved)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def plot_violin(
    data: Any,
    *,
    names: Sequence[str] | None = None,
    name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot violin density summaries for one or more numeric series."""
    options = dict(kwargs)
    config_node = name if name is not None else (names[0] if names else None)
    resolved = _resolve_config(config, theme, config_node, options)
    labels, arrays, kinds = _series_mapping(data, names=names, name=name)
    figure, axes = _new_figure_and_axes(resolved, ax)
    theme_obj = resolved.theme
    violin_opts: dict[str, Any] = {
        "showmeans": resolved.show_mean,
        "showmedians": resolved.show_median,
        "showextrema": True,
    }
    violin_opts.update(options)
    result = axes.violinplot(arrays, **violin_opts)
    for index, body in enumerate(result.get("bodies", [])):
        body.set_facecolor(theme_obj.color(index))
        body.set_edgecolor(theme_obj.text_color)
        body.set_alpha(resolved.alpha)
    for key in ("cmeans", "cmedians", "cmins", "cmaxes", "cbars"):
        collection = result.get(key)
        if collection is not None:
            collection.set_color(theme_obj.text_color)
            collection.set_linewidth(1.0)
    positions = np.arange(1, len(labels) + 1)
    axes.set_xticks(positions, labels)
    if all(kind == "boolean" for kind in kinds):
        axes.set_yticks([0.0, 1.0], ["False", "True"])
    ylabel = resolved.ylabel if resolved.ylabel is not None else "Value"
    _apply_titles(
        axes,
        resolved,
        default_title=", ".join(labels),
        default_xlabel=resolved.xlabel if resolved.xlabel is not None else "",
        default_ylabel=ylabel,
    )
    _add_legend(axes, resolved)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def plot_pie(
    values: Any,
    *,
    name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot a deterministic pie chart of discrete/boolean/categorical counts."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, name, options)
    labels, counts = _category_counts(
        values,
        context=f"pie chart for node {name!r}" if name else "pie chart",
    )
    figure, axes = _new_figure_and_axes(resolved, ax)
    colors = _palette_for(len(labels), resolved)
    pie_opts: dict[str, Any] = {
        "labels": labels,
        "colors": colors,
        "autopct": resolved.autopct,
        "startangle": 90,
        "textprops": {
            "color": resolved.theme.text_color,
            "fontsize": resolved.theme.label_size,
        },
    }
    pie_opts.update(options)
    axes.pie(counts, **pie_opts)
    axes.set_aspect("equal")
    _apply_titles(
        axes,
        resolved,
        default_title=_display_name(name, "Composition"),
        default_xlabel="",
        default_ylabel="",
    )
    axes.set_xticks([])
    axes.set_yticks([])
    for spine in axes.spines.values():
        spine.set_visible(False)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def plot_bar(
    values: Any,
    *,
    name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot a deterministic vertical bar chart of discrete/categorical counts."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, name, options)
    labels, counts = _category_counts(
        values,
        context=f"bar chart for node {name!r}" if name else "bar chart",
    )
    figure, axes = _new_figure_and_axes(resolved, ax)
    colors = _palette_for(len(labels), resolved)
    heights = counts / counts.sum() if resolved.density else counts
    positions = np.arange(len(labels))
    bar_opts: dict[str, Any] = {
        "color": colors,
        "alpha": resolved.alpha,
        "edgecolor": resolved.theme.axes_facecolor,
        "linewidth": 0.6,
    }
    bar_opts.update(options)
    axes.bar(positions, heights, **bar_opts)
    axes.set_xticks(positions, labels)
    axes.set_xlim(-0.6, max(0.6, positions[-1] + 0.6))
    ylabel = "Probability" if resolved.density else "Frequency"
    _apply_titles(
        axes,
        resolved,
        default_title=_display_name(name, "Distribution"),
        default_xlabel=_display_name(name, "Value"),
        default_ylabel=ylabel,
    )
    _add_legend(axes, resolved)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def plot_scatter(
    x_values: Any,
    y_values: Any,
    *,
    x_name: str | None = None,
    y_name: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot a scatter chart between two numeric or boolean node samples."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, y_name or x_name, options)
    x_array = _as_1d_array(x_values, context="scatter x values")
    y_array = _as_1d_array(y_values, context="scatter y values")
    if x_array.size != y_array.size:
        raise InvalidParameterError("scatter inputs must have equal sample lengths.")
    x_kind = _infer_kind(x_array)
    y_kind = _infer_kind(y_array)
    if x_kind in {"categorical", "object"} or y_kind in {"categorical", "object"}:
        raise InvalidParameterError(
            "scatter inputs must be numeric or boolean observations."
        )
    try:
        x_full = x_array.astype(float)
        y_full = y_array.astype(float)
    except (TypeError, ValueError) as exc:
        raise InvalidParameterError(
            f"scatter inputs must be numeric or boolean: {exc}"
        ) from exc
    mask = np.isfinite(x_full) & np.isfinite(y_full)
    if not np.any(mask):
        raise InvalidParameterError(
            "scatter inputs contain no paired finite observations."
        )
    x = x_full[mask]
    y = y_full[mask]
    figure, axes = _new_figure_and_axes(resolved, ax)
    theme_obj = resolved.theme
    color = resolved.color or theme_obj.color(0)
    scatter_opts: dict[str, Any] = {
        "s": resolved.marker_size,
        "alpha": resolved.alpha,
        "color": color,
        "edgecolors": "none",
    }
    scatter_opts.update(options)
    axes.scatter(x, y, **scatter_opts)
    if x_kind == "boolean":
        axes.set_xticks([0.0, 1.0], ["False", "True"])
    if y_kind == "boolean":
        axes.set_yticks([0.0, 1.0], ["False", "True"])
    default_title = f"{_display_name(y_name, 'Y')} vs {_display_name(x_name, 'X')}"
    _apply_titles(
        axes,
        resolved,
        default_title=default_title,
        default_xlabel=_display_name(x_name, "X"),
        default_ylabel=_display_name(y_name, "Y"),
    )
    _add_legend(axes, resolved)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


def _row_get(row: Any, names: Sequence[str], default: Any = None) -> Any:
    if isinstance(row, Mapping):
        for name in names:
            if name in row and row[name] is not None:
                return row[name]
    else:
        for name in names:
            if hasattr(row, name):
                value = getattr(row, name)
                if value is not None:
                    return value
    return default


def _normalize_tornado_rows(data: Any) -> list[dict[str, Any]]:
    if data is None:
        raise InvalidParameterError(
            "Tornado chart requires sensitivity data (TornadoResult, mapping, "
            "DataFrame or row sequence)."
        )
    items: Sequence[Any]
    if hasattr(data, "rows") and not isinstance(data, Mapping):
        items = tuple(getattr(data, "rows"))
    elif hasattr(data, "to_dataframe") and callable(data.to_dataframe):
        frame = data.to_dataframe()
        if hasattr(frame, "to_dict"):
            items = frame.to_dict(orient="records")
        else:
            items = list(frame)
    elif (
        hasattr(data, "to_dict")
        and callable(data.to_dict)
        and not isinstance(data, (Mapping, list, tuple))
    ):
        mapping = data.to_dict()
        if isinstance(mapping, Mapping):
            items = [
                (
                    {"factor": key, **dict(value)}
                    if isinstance(value, Mapping)
                    else value
                )
                for key, value in mapping.items()
            ]
        else:
            items = list(mapping)
    elif isinstance(data, Mapping):
        if (
            "rows" in data
            and isinstance(data["rows"], Sequence)
            and not isinstance(data["rows"], (str, bytes))
        ):
            items = tuple(data["rows"])
        elif any(
            key in data
            for key in (
                "factor",
                "swing",
                "absolute_swing",
                "output_low",
                "output_high",
            )
        ):
            items = (data,)
        else:
            items = tuple(data.items())
    elif isinstance(data, Sequence) and not isinstance(data, (str, bytes)):
        items = tuple(data)
    else:
        raise InvalidParameterError(
            "Tornado chart data must be a sensitivity result, DataFrame, "
            "mapping or sequence of rows."
        )

    rows: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        factor: Any = None
        row_value: Any = item
        if (
            isinstance(data, Mapping)
            and not any(
                key in data
                for key in ("factor", "swing", "absolute_swing", "output_low")
            )
            and isinstance(item, tuple)
            and len(item) == 2
        ):
            factor, row_value = item
        if isinstance(row_value, Mapping):
            factor_value = row_value.get("factor", factor)
            label = row_value.get("label", factor_value)
        else:
            factor_value = _row_get(row_value, ("factor", "name", "node"), factor)
            label = _row_get(row_value, ("label", "display_name"), factor_value)
        factor_name = str(factor_value if factor_value is not None else index)
        label_name = str(label if label is not None else factor_name)
        output_low = _finite_float(
            _row_get(
                row_value,
                (
                    "output_low",
                    "conditional_expectation_low",
                    "low_output",
                ),
            )
        )
        output_high = _finite_float(
            _row_get(
                row_value,
                (
                    "output_high",
                    "conditional_expectation_high",
                    "high_output",
                ),
            )
        )
        if output_low is None:
            output_low = _finite_float(_row_get(row_value, ("low",)))
        if output_high is None:
            output_high = _finite_float(_row_get(row_value, ("high",)))
        swing = _finite_float(
            _row_get(
                row_value,
                ("swing", "conditional_expectation_swing"),
            )
        )
        if swing is None and output_low is not None and output_high is not None:
            swing = output_high - output_low
        absolute_swing = _finite_float(
            _row_get(row_value, ("absolute_swing", "abs_swing"))
        )
        if absolute_swing is None and swing is not None:
            absolute_swing = abs(swing)
        baseline = _finite_float(
            _row_get(row_value, ("baseline", "output_mean", "base"))
        )
        factor_low = _finite_float(
            _row_get(row_value, ("factor_low", "low_factor_value"))
        )
        factor_high = _finite_float(
            _row_get(row_value, ("factor_high", "high_factor_value"))
        )
        rows.append(
            {
                "factor": factor_name,
                "label": label_name,
                "output_low": output_low,
                "output_high": output_high,
                "swing": swing,
                "absolute_swing": absolute_swing,
                "baseline": baseline,
                "factor_low": factor_low,
                "factor_high": factor_high,
            }
        )
    if not rows:
        raise InvalidParameterError("Tornado chart contains no factor rows.")
    return rows


def _fallback_tornado_rows(result: Any, output: str) -> list[dict[str, Any]]:
    if output not in result:
        raise KeyError(f"Unknown output node {output!r}.")
    output_array = _numeric_array(
        result[output],
        context=f"tornado output {output!r}",
    )[0]
    metadata = getattr(result, "node_metadata", None)
    metadata = dict(metadata) if isinstance(metadata, Mapping) else {}
    incoming_map: dict[str, tuple[str, ...]] = {}
    for name, entry in metadata.items():
        if not isinstance(entry, Mapping):
            continue
        incoming = entry.get("incoming_nodes")
        if isinstance(incoming, Mapping):
            deps = tuple(str(value) for value in incoming.values())
        elif isinstance(incoming, Sequence) and not isinstance(incoming, (str, bytes)):
            deps = tuple(str(value) for value in incoming)
        elif isinstance(incoming, str):
            deps = (incoming,)
        else:
            deps = ()
        incoming_map[name] = deps
    ancestors: set[str] = set()
    stack = [output]
    while stack:
        name = stack.pop()
        if name in ancestors:
            continue
        ancestors.add(name)
        for dependency in incoming_map.get(name, ()):
            if dependency in metadata:
                stack.append(dependency)
    candidates = [
        name
        for name, entry in metadata.items()
        if name != output
        and name in ancestors
        and isinstance(entry, Mapping)
        and entry.get("node_type") in {"distribution", "input"}
    ]
    rows: list[dict[str, Any]] = []
    baseline = float(np.mean(output_array))
    for name in candidates:
        try:
            factor_numeric, _ = _numeric_array(
                result[name],
                context=f"tornado factor {name!r}",
            )
        except (KeyError, InvalidParameterError):
            continue
        if factor_numeric.size != output_array.size:
            continue
        finite = np.isfinite(factor_numeric) & np.isfinite(output_array)
        if not np.any(finite):
            continue
        factor_values = factor_numeric[finite]
        output_values = output_array[finite]
        q_low, q_high = np.quantile(factor_values, [0.10, 0.90])
        low_group = output_values[factor_values <= q_low]
        high_group = output_values[factor_values >= q_high]
        if low_group.size == 0 or high_group.size == 0:
            continue
        output_low = float(np.mean(low_group))
        output_high = float(np.mean(high_group))
        swing = output_high - output_low
        entry = metadata.get(name, {})
        rows.append(
            {
                "factor": name,
                "label": str(
                    entry.get("label", name) if isinstance(entry, Mapping) else name
                ),
                "output_low": output_low,
                "output_high": output_high,
                "swing": swing,
                "absolute_swing": abs(swing),
                "baseline": baseline,
                "factor_low": float(q_low),
                "factor_high": float(q_high),
            }
        )
    if not rows:
        raise InvalidParameterError(
            f"Could not derive tornado rows for output {output!r}; provide "
            "explicit tornado data via data=..."
        )
    return rows


def plot_tornado(
    data: Any = None,
    *,
    sensitivity: Any = None,
    output: str | None = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Plot a tornado chart from sensitivity/tornado rows."""
    options = dict(kwargs)
    save_path = _consume_save_alias(save_path, options)
    resolved = _resolve_config(config, theme, output, options)
    if data is None and sensitivity is not None:
        data = sensitivity
    rows = _normalize_tornado_rows(data)
    if resolved.sort is not False:
        rows.sort(
            key=lambda row: (
                -(
                    row["absolute_swing"]
                    if row["absolute_swing"] is not None
                    else -math.inf
                ),
                row["factor"],
            )
        )
    drawable = [
        row
        for row in rows
        if row["output_low"] is not None
        or row["output_high"] is not None
        or row["swing"] is not None
        or row["absolute_swing"] is not None
    ]
    if not drawable:
        raise InvalidParameterError(
            "Tornado data contains no rows with output swing values."
        )
    figure, axes = _new_figure_and_axes(resolved, ax)
    theme_obj = resolved.theme
    positions = np.arange(len(drawable))
    lefts: list[float] = []
    widths: list[float] = []
    labels: list[str] = []
    colors: list[str] = []
    baselines: list[float] = []
    for index, row in enumerate(drawable):
        low = row["output_low"]
        high = row["output_high"]
        swing = row["swing"]
        baseline = row["baseline"]
        if low is not None and high is not None:
            left = min(low, high)
            width = abs(high - low)
        elif swing is not None:
            base = baseline if baseline is not None else 0.0
            left = min(base, base + swing)
            width = abs(swing)
        else:
            width = abs(row["absolute_swing"] or 0.0)
            left = 0.0
        lefts.append(left)
        widths.append(width)
        labels.append(row["label"] or row["factor"])
        colors.append(
            theme_obj.color(1)
            if swing is not None and swing < 0
            else theme_obj.color(0)
        )
        if baseline is not None:
            baselines.append(baseline)
    bar_opts: dict[str, Any] = {
        "height": 0.6,
        "color": colors,
        "alpha": resolved.alpha,
        "edgecolor": theme_obj.axes_facecolor,
        "linewidth": 0.6,
    }
    bar_opts.update(options)
    axes.barh(positions, widths, left=lefts, **bar_opts)
    axes.set_yticks(positions, labels)
    axes.invert_yaxis()
    if baselines:
        baseline_value = baselines[0]
        axes.axvline(
            baseline_value,
            color=theme_obj.text_color,
            linestyle="--",
            linewidth=1.2,
            label=f"Baseline {baseline_value:.4g}",
        )
    if resolved.show_values:
        for position, row, left, width in zip(
            positions,
            drawable,
            lefts,
            widths,
            strict=True,
        ):
            value = row["swing"]
            if value is None:
                continue
            text = f"{value:+.4g}"
            if width > 0 and (left + width) >= left:
                x_position = left + width
                horizontal_alignment = "left"
            else:
                x_position = left
                horizontal_alignment = "right"
            axes.text(
                x_position,
                position,
                text,
                va="center",
                ha=horizontal_alignment,
                color=theme_obj.text_color,
                fontsize=theme_obj.tick_size,
            )
    default_title = f"Tornado chart: {output}" if output else "Tornado chart"
    _apply_titles(
        axes,
        resolved,
        default_title=default_title,
        default_xlabel=_display_name(output, "Output"),
        default_ylabel="Factor",
    )
    _add_legend(axes, resolved)
    return _finalize_figure(
        figure,
        save_path=save_path,
        save_kwargs=save_kwargs,
        close=close,
    )


tornado_chart = plot_tornado


def _resolve_result_node(result: Any, node: str | None) -> str:
    if node is None:
        outputs = tuple(getattr(result, "output_names", ()) or ())
        if len(outputs) == 1:
            return outputs[0]
        raise InvalidParameterError(
            "A node/output name is required when the result does not have "
            "exactly one output."
        )
    if not isinstance(node, str) or node not in result:
        raise KeyError(f"Unknown node {node!r}.")
    return node


def _resolve_result_nodes(result: Any, node: Any) -> list[str]:
    if isinstance(node, str):
        names = [node]
    elif isinstance(node, Sequence) and not isinstance(node, (bytes, bytearray)):
        names = [str(item) for item in node]
    else:
        raise InvalidParameterError(
            "node must be a node name or a sequence of node names."
        )
    if not names:
        raise InvalidParameterError("At least one node name is required.")
    for name in names:
        if name not in result:
            raise KeyError(f"Unknown node {name!r}.")
    return names


def _result_tornado_data(
    result: Any,
    output: str,
    *,
    factors: Sequence[str] | None,
    low_quantile: float,
    high_quantile: float,
) -> Any:
    provider = getattr(result, "tornado_data", None)
    if callable(provider):
        try:
            return provider(
                output,
                factors=factors,
                low_quantile=low_quantile,
                high_quantile=high_quantile,
            )
        except TypeError:
            try:
                return provider(output)
            except TypeError:
                pass
    if factors is not None:
        all_rows = _fallback_tornado_rows(result, output)
        wanted = {str(item) for item in factors}
        available = {row["factor"] for row in all_rows}
        unknown = wanted - available
        if unknown:
            raise KeyError(f"Unknown tornado factor(s): {', '.join(sorted(unknown))}.")
        selected = [row for row in all_rows if row["factor"] in wanted]
        if selected:
            return selected
    return _fallback_tornado_rows(result, output)


def _plot_spec_internal(
    result: Any,
    *,
    kind: str,
    node: str | None = None,
    output: str | None = None,
    input_node: str | None = None,
    output_node: str | None = None,
    data: Any = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    save_path: str | os.PathLike[str] | None = None,
    factors: Sequence[str] | None = None,
    low_quantile: float = 0.10,
    high_quantile: float = 0.90,
    options: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    canonical = _normalize_kind(kind)
    raw_options = dict(options or {})
    if canonical == "tornado":
        output_name = output or node
        if output_name is None:
            outputs = tuple(getattr(result, "output_names", ()) or ())
            if len(outputs) == 1:
                output_name = outputs[0]
            elif data is not None:
                candidate = getattr(data, "output", None)
                output_name = candidate if isinstance(candidate, str) else None
            else:
                raise InvalidParameterError(
                    "Tornado chart requires an output node name."
                )
        if output_name is not None and output_name not in result:
            raise KeyError(f"Unknown node {output_name!r}.")
        resolved = _resolve_config(config, theme, output_name, dict(raw_options))
        tornado_data = (
            data
            if data is not None
            else _result_tornado_data(
                result,
                output_name,
                factors=factors,
                low_quantile=low_quantile,
                high_quantile=high_quantile,
            )
        )
        rows = _normalize_tornado_rows(tornado_data)
        return {
            "kind": "tornado",
            "node": output_name,
            "output": output_name,
            "nodes": [row["factor"] for row in rows],
            "title": resolved.title,
            "xlabel": resolved.xlabel,
            "ylabel": resolved.ylabel,
            "config": resolved.to_dict(),
            "theme": resolved.theme.to_dict(),
            "save_path": str(save_path) if save_path is not None else None,
            "rows": rows,
            "options": _json_safe(raw_options),
        }
    if canonical == "scatter":
        x_node = input_node
        y_node = output_node or output
        if (
            x_node is None
            and isinstance(node, Sequence)
            and not isinstance(node, (str, bytes))
        ):
            values = list(node)
            if len(values) != 2:
                raise InvalidParameterError(
                    "Scatter chart requires input_node and output_node."
                )
            x_node, y_node = str(values[0]), str(values[1])
        elif x_node is None and node is not None:
            x_node = node
        if x_node is None or y_node is None:
            raise InvalidParameterError(
                "Scatter chart requires input_node and output_node names."
            )
        if x_node not in result:
            raise KeyError(f"Unknown node {x_node!r}.")
        if y_node not in result:
            raise KeyError(f"Unknown node {y_node!r}.")
        resolved = _resolve_config(config, theme, y_node, dict(raw_options))
        return {
            "kind": "scatter",
            "node": y_node,
            "input_node": x_node,
            "output_node": y_node,
            "nodes": [x_node, y_node],
            "title": resolved.title,
            "xlabel": resolved.xlabel,
            "ylabel": resolved.ylabel,
            "config": resolved.to_dict(),
            "theme": resolved.theme.to_dict(),
            "save_path": str(save_path) if save_path is not None else None,
            "options": _json_safe(raw_options),
        }
    if canonical in {"box", "violin"}:
        names = _resolve_result_nodes(result, node)
        config_node = names[0] if names else None
        resolved = _resolve_config(config, theme, config_node, dict(raw_options))
        return {
            "kind": canonical,
            "node": names[0] if len(names) == 1 else None,
            "nodes": names,
            "title": resolved.title,
            "xlabel": resolved.xlabel,
            "ylabel": resolved.ylabel,
            "config": resolved.to_dict(),
            "theme": resolved.theme.to_dict(),
            "save_path": str(save_path) if save_path is not None else None,
            "options": _json_safe(raw_options),
        }
    node_name = _resolve_result_node(result, node)
    resolved = _resolve_config(config, theme, node_name, dict(raw_options))
    return {
        "kind": canonical,
        "node": node_name,
        "nodes": [node_name],
        "title": resolved.title,
        "xlabel": resolved.xlabel,
        "ylabel": resolved.ylabel,
        "config": resolved.to_dict(),
        "theme": resolved.theme.to_dict(),
        "save_path": str(save_path) if save_path is not None else None,
        "options": _json_safe(raw_options),
    }


def build_chart_spec(
    result: Any,
    node: str | Sequence[str] | None = None,
    kind: str = "histogram",
    *,
    output: str | None = None,
    input_node: str | None = None,
    output_node: str | None = None,
    data: Any = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    save_path: str | os.PathLike[str] | None = None,
    factors: Sequence[str] | None = None,
    low_quantile: float = 0.10,
    high_quantile: float = 0.90,
    **kwargs: Any,
) -> dict[str, Any]:
    """Build a JSON-friendly chart specification without rendering or writing."""
    node, kind = _maybe_swap_node_kind(node, kind)
    options = dict(kwargs.pop("options", {}) or {})
    for key in ("save_kwargs", "ax", "close"):
        kwargs.pop(key, None)
    output_path = kwargs.pop("output_path", None)
    if save_path is None and output_path is not None:
        save_path = output_path
    sensitivity = kwargs.pop("sensitivity", None)
    if data is None and sensitivity is not None:
        data = sensitivity
    options.update(kwargs)
    return _plot_spec_internal(
        result,
        kind=kind,
        node=node,
        output=output,
        input_node=input_node,
        output_node=output_node,
        data=data,
        config=config,
        theme=theme,
        save_path=save_path,
        factors=factors,
        low_quantile=low_quantile,
        high_quantile=high_quantile,
        options=options,
    )


chart_spec = build_chart_spec


def _maybe_swap_node_kind(node: Any, kind: Any) -> tuple[Any, Any]:
    if (
        isinstance(node, str)
        and node.strip().lower().replace("-", "_").replace(" ", "_") in _KIND_ALIASES
    ):
        if (
            not isinstance(kind, str)
            or kind.strip().lower().replace("-", "_").replace(" ", "_")
            not in _KIND_ALIASES
        ):
            return kind, node
    return node, kind


def render_chart_spec(
    result: Any,
    spec: Mapping[str, Any],
    *,
    save_path: str | os.PathLike[str] | None = None,
    close: bool = False,
) -> Figure:
    """Render a previously built chart specification for ``result``."""
    if not isinstance(spec, Mapping):
        raise InvalidParameterError("spec must be a mapping produced by chart_spec.")
    kind = spec.get("kind")
    if not isinstance(kind, str):
        raise InvalidParameterError("spec requires a string 'kind' entry.")
    config_data = spec.get("config")
    config = (
        PlotConfig.from_dict(config_data) if isinstance(config_data, Mapping) else None
    )
    theme_data = spec.get("theme")
    theme = PlotTheme.from_dict(theme_data) if isinstance(theme_data, Mapping) else None
    effective_save = save_path if save_path is not None else spec.get("save_path")
    node = spec.get("node")
    if kind == "scatter":
        return plot_result(
            result,
            node=None,
            kind="scatter",
            input_node=spec.get("input_node"),
            output_node=spec.get("output_node"),
            config=config,
            theme=theme,
            save_path=effective_save,
            close=close,
            **dict(spec.get("options") or {}),
        )
    if kind == "tornado":
        return plot_result(
            result,
            node=spec.get("output") or node,
            kind="tornado",
            data=spec.get("rows"),
            config=config,
            theme=theme,
            save_path=effective_save,
            close=close,
            **dict(spec.get("options") or {}),
        )
    if kind in {"box", "violin"}:
        nodes = spec.get("nodes")
        target: Any = nodes if isinstance(nodes, list) and len(nodes) > 1 else node
        return plot_result(
            result,
            node=target,
            kind=kind,
            config=config,
            theme=theme,
            save_path=effective_save,
            close=close,
            **dict(spec.get("options") or {}),
        )
    return plot_result(
        result,
        node=node,
        kind=kind,
        config=config,
        theme=theme,
        save_path=effective_save,
        close=close,
        **dict(spec.get("options") or {}),
    )


def plot_result(
    result: Any,
    node: str | Sequence[str] | None = None,
    kind: str = "histogram",
    *,
    output: str | None = None,
    input_node: str | None = None,
    output_node: str | None = None,
    data: Any = None,
    save_path: str | os.PathLike[str] | None = None,
    config: PlotConfig | VisualizationConfig | Mapping[str, Any] | None = None,
    theme: PlotTheme | Mapping[str, Any] | None = None,
    ax: Any = None,
    close: bool = False,
    save_kwargs: Mapping[str, Any] | None = None,
    **kwargs: Any,
) -> Figure:
    """Render any supported chart kind from a :class:`SimulationResult`-like result."""
    node, kind = _maybe_swap_node_kind(node, kind)
    canonical = _normalize_kind(kind)
    if canonical == "tornado":
        if data is None and "sensitivity" in kwargs:
            data = kwargs.pop("sensitivity")
        else:
            kwargs.pop("sensitivity", None)
        output_name = output or output_node or (node if isinstance(node, str) else None)
        if output_name is None:
            outputs = tuple(getattr(result, "output_names", ()) or ())
            if len(outputs) == 1:
                output_name = outputs[0]
            elif data is not None:
                candidate = getattr(data, "output", None)
                output_name = candidate if isinstance(candidate, str) else None
            else:
                raise InvalidParameterError("Tornado chart requires an output node.")
        if output_name is not None and output_name not in result:
            raise KeyError(f"Unknown node {output_name!r}.")
        tornado_data = (
            data
            if data is not None
            else _result_tornado_data(
                result,
                output_name,
                factors=kwargs.get("factors"),
                low_quantile=kwargs.get("low_quantile", 0.10),
                high_quantile=kwargs.get("high_quantile", 0.90),
            )
        )
        kwargs.pop("factors", None)
        kwargs.pop("low_quantile", None)
        kwargs.pop("high_quantile", None)
        return plot_tornado(
            tornado_data,
            output=output_name,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    if canonical == "scatter":
        x_node = input_node
        y_node = output_node or output
        if (
            x_node is None
            and isinstance(node, Sequence)
            and not isinstance(node, (str, bytes))
        ):
            values = list(node)
            if len(values) != 2:
                raise InvalidParameterError(
                    "Scatter chart requires input_node and output_node."
                )
            x_node, y_node = str(values[0]), str(values[1])
        elif x_node is None and node is not None:
            x_node = str(node)
        if x_node is None or y_node is None:
            raise InvalidParameterError(
                "Scatter chart requires input_node and output_node."
            )
        if x_node not in result:
            raise KeyError(f"Unknown node {x_node!r}.")
        if y_node not in result:
            raise KeyError(f"Unknown node {y_node!r}.")
        return plot_scatter(
            result[x_node],
            result[y_node],
            x_name=x_node,
            y_name=y_node,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    if canonical in {"box", "violin"}:
        names = _resolve_result_nodes(result, node)
        series = {name: result[name] for name in names}
        plot_function = plot_box if canonical == "box" else plot_violin
        return plot_function(
            series,
            names=names,
            name=names[0] if len(names) == 1 else None,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    node_name = _resolve_result_node(result, node)
    values = result[node_name]
    if canonical == "histogram":
        return plot_histogram(
            values,
            name=node_name,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    if canonical == "density":
        return plot_density(
            values,
            name=node_name,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    if canonical == "cdf":
        return plot_cdf(
            values,
            name=node_name,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    if canonical == "exceedance":
        return plot_exceedance(
            values,
            name=node_name,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    if canonical == "pie":
        return plot_pie(
            values,
            name=node_name,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    if canonical == "bar":
        return plot_bar(
            values,
            name=node_name,
            save_path=save_path,
            config=config,
            theme=theme,
            ax=ax,
            close=close,
            save_kwargs=save_kwargs,
            **kwargs,
        )
    raise InvalidParameterError(f"Unsupported chart kind {kind!r}.")
