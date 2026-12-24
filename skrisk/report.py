"""Internal legacy SnakeMD report implementation used by RiskProject."""

__all__: list[str] = []

from pathlib import Path

from .utils import node_title

DEFAULT_PLOT_PALETTE = [
    "#30a2da",
    "#fc4f30",
    "#e5ae38",
    "#6d904f",
    "#8b8b8b",
]

DEFAULT_PLOT_STYLE = "darkgrid"


def _normalize_skip(skip) -> set[str]:
    if skip is None:
        return set()
    if isinstance(skip, str):
        return {skip} if skip else set()
    return set(skip)


def skrisk_report(
    risk_project,
    file,
    skip=None,
    histogram_bins: int = 10,
    markdown_dir=None,
):
    try:
        import snakemd
    except ImportError as exc:
        raise ImportError(
            "SnakeMD is required for report generation; install scikit-risk "
            "with the 'report' extra (e.g. `pip install \"scikit-risk[report]\"`)."
        ) from exc

    report_path = Path(file).expanduser()
    output_dir = report_path.parent
    report_name = (
        report_path.stem if report_path.suffix.lower() == ".md" else report_path.name
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    markdown_root = (
        Path(markdown_dir).expanduser() if markdown_dir is not None else output_dir
    )
    skipped = _normalize_skip(skip)

    report = snakemd.new_doc()
    for node in risk_project.nodes():
        node_data = risk_project.nodes[node]
        if node in skipped or node_data.get("node_type") == "input":
            continue

        title = node_title(node)
        report.add_heading(title, level=1)

        info_file = markdown_root / f"{node}.md"
        if info_file.is_file():
            with info_file.open(encoding="utf-8") as node_info:
                report.add_paragraph(node_info.read())

        graph_type = node_data.get("graphtype")
        if graph_type == "histogram":
            risk_project.generate_histogram(
                node,
                title=title,
                file_path=output_dir,
                bins=histogram_bins,
                legend=True,
            )
            image_name = Path(risk_project.last_generated_graphic).name
            report.add_raw(f"![{title}]({image_name})")
        elif graph_type == "pie":
            risk_project.generate_piechart(
                node,
                title=title,
                file_path=output_dir,
            )
            image_name = Path(risk_project.last_generated_graphic).name
            report.add_raw(f"![{title}]({image_name})")

        stats = node_data.get("stats")
        if stats:
            report.add_table(
                ["Stats", "Values"],
                [[str(name), str(value)] for name, value in stats.items()],
            )

        description = node_data.get("description", "")
        if description:
            report.add_paragraph(description)

    report.dump(report_name, directory=output_dir)
    return report
