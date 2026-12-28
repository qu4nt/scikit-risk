import re
import tomllib
from pathlib import Path

import skrisk

REPO_ROOT = Path(__file__).resolve().parents[2]
DOCS = REPO_ROOT / "docs"


def _docs_text() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(DOCS.rglob("*.md"))
    )


def _nav_entries(nav):
    for item in nav:
        if isinstance(item, str):
            yield item
        elif isinstance(item, dict):
            for value in item.values():
                if isinstance(value, str):
                    yield value
                elif isinstance(value, list):
                    yield from _nav_entries(value)


def test_zensical_nav_covers_diataxis_and_spanish_pages():
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))
    nav = config["project"]["nav"]
    labels = [next(iter(item)) for item in nav if isinstance(item, dict)]
    assert "Tutorials" in labels
    assert "How-to guides" in labels
    assert "Theory and methods" in labels
    assert "API Reference" in labels
    assert "Examples" in labels
    assert "Español" in labels

    local_sources = [
        entry
        for entry in _nav_entries(nav)
        if not entry.startswith(("http://", "https://"))
    ]
    assert local_sources
    for source in local_sources:
        assert (DOCS / source).is_file(), source


def test_docs_cover_every_public_api_name_and_major_workflows():
    docs_text = _docs_text()
    missing = [name for name in skrisk.__all__ if name not in docs_text]
    assert missing == []

    for expected in (
        "tutorials/first-model.md",
        "tutorials/distributions.md",
        "tutorials/correlations.md",
        "tutorials/sensitivity.md",
        "tutorials/scenarios.md",
        "tutorials/cli-ui.md",
        "how-to/fitting.md",
        "how-to/reports.md",
        "how-to/ui.md",
        "how-to/reproducibility.md",
        "how-to/migrating-from-riskproject.md",
        "theory/monte-carlo.md",
        "theory/rng-streams.md",
        "theory/copulas-correlation.md",
        "theory/var-cvar.md",
        "theory/sobol.md",
        "theory/convergence.md",
    ):
        assert (DOCS / expected).is_file(), expected


def test_theory_pages_have_formulas_and_references():
    theory_pages = {
        "monte-carlo": ("\\hat{\\mu}_N", "Metropolis"),
        "rng-streams": ("BLAKE2b", "SeedSequence"),
        "copulas-correlation": ("\\rho_S", "Nelsen"),
        "var-cvar": ("\\operatorname{CVaR}", "Acerbi"),
        "sobol": ("S_{T,i}", "Jansen"),
        "convergence": ("\\operatorname{SE}", "Gelman"),
    }
    for stem, (formula, citation) in theory_pages.items():
        text = (DOCS / "theory" / f"{stem}.md").read_text(encoding="utf-8")
        assert "$$" in text
        assert formula in text
        assert citation in text
    references = (DOCS / "theory" / "references.md").read_text(encoding="utf-8")
    for citation in ("Metropolis", "Sobol", "Rockafellar", "Gelman"):
        assert citation in references


def test_example_gallery_links_reports_and_does_not_execute_quarto_in_docs():
    examples = (DOCS / "examples.md").read_text(encoding="utf-8")
    assert "model_quickstart.py" in examples
    assert "miller_rowwise.py" in examples
    assert "assets/reports/miller-report.html" in examples
    assert (DOCS / "assets" / "reports" / "miller-report.html").is_file()
    assert "never executes Quarto" in examples


def test_zensical_search_offline_llmstxt_math_and_local_serve_are_configured():
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))
    project = config["project"]
    plugins = project["plugins"]
    assert plugins["search"]["enabled"] is True
    assert plugins["offline"]["enabled"] is True
    assert plugins["llmstxt"]["enabled"] is True
    assert plugins["llmstxt"]["full_output"] == "llms-full.txt"
    assert plugins["llmstxt"]["sections"]
    assert plugins["mike"]["version_selector"] is True
    assert project["markdown_extensions"]["pymdownx"]["arithmatex"]["generic"] is True
    assert "javascripts/mathjax.js" in project["extra_javascript"]
    assert (DOCS / "javascripts" / "mathjax.js").is_file()
    assert "navigation.instant" not in project["theme"]["features"]

    contributing = (DOCS / "contributing.md").read_text(encoding="utf-8")
    assert "uv run zensical serve" in contributing
    assert "uv run zensical build --strict" in contributing
    assert "llms.txt" in contributing
    assert "mike" in contributing


def test_pages_workflow_enforces_strict_build_and_versioned_deployment():
    docs_workflow = (REPO_ROOT / ".github" / "workflows" / "docs.yml").read_text(
        encoding="utf-8"
    )
    for expected in (
        "branches: [main]",
        'tags: ["v*"]',
        "release:",
        "actions/upload-pages-artifact@v5",
        "actions/deploy-pages@v5",
        "environment:",
        "name: github-pages",
        "uv run zensical build --strict",
        "mike deploy",
        "set-default",
        "docs-versions",
    ):
        assert expected in docs_workflow
    ci_workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    assert "uv run zensical build --strict" in ci_workflow
    assert re.search(r"uv sync --locked --group docs", ci_workflow)


def test_academic_manuscript_docs_cover_variables_executable_mode_and_pdf_engines():
    reporting = (DOCS / "guides" / "reporting.md").read_text(encoding="utf-8")
    howto = (DOCS / "how-to" / "reports.md").read_text(encoding="utf-8")
    cli = (DOCS / "guides" / "cli.md").read_text(encoding="utf-8")
    examples = (DOCS / "examples.md").read_text(encoding="utf-8")
    spanish = (DOCS / "es" / "ejemplos.md").read_text(encoding="utf-8")
    for token in (
        "%%SKRISK_TITLE%%",
        "%%SKRISK_SUBTITLE%%",
        "%%SKRISK_AUTHORS_YAML%%",
        "%%SKRISK_DATE%%",
        "%%SKRISK_ABSTRACT%%",
        "%%SKRISK_KEYWORDS%%",
        "%%SKRISK_LANG%%",
        "%%SKRISK_SECTIONS_START%%",
        "%%SKRISK_SECTIONS_END%%",
    ):
        assert token in reporting, token
    for expected in (
        "Academic manuscripts",
        "Executable academic mode",
        "uv sync --extra execute",
        "QUARTO_PYTHON",
        "freeze",
        "Typst vs LaTeX",
        "Limitations",
        "citation-style.csl",
        "executable=True",
    ):
        assert expected in reporting, expected
    for expected in (
        "Render an academic manuscript",
        "--audience academic",
        "--execute",
        "--csl",
        "--report-template",
        "Typst vs LaTeX",
        "miller-manuscript.html",
    ):
        assert expected in howto, expected
    for expected in (
        "--report-template",
        "--csl",
        "--execute/--no-execute",
        "academic",
    ):
        assert expected in cli, expected
    assert "Academic manuscript example" in examples
    assert "Manuscrito académico de ejemplo" in spanish


def test_tutorial_architecture_flagship_outline_and_authoring_guide():
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))
    nav_sources = set(_nav_entries(config["project"]["nav"]))
    for source in (
        "tutorials/coffee-cart/index.md",
        "tutorials/authoring-guide.md",
        "tutorials/verification/feature-matrix.md",
        "tutorials/verification/workbench-parity-audit.md",
    ):
        assert source in nav_sources, source
        assert (DOCS / source).is_file(), source

    llm_sections = config["project"]["plugins"]["llmstxt"]["sections"]["Tutorials"]
    assert "tutorials/coffee-cart/*.md" in llm_sections
    assert "tutorials/verification/*.md" in llm_sections
    assert "tutorials/appendices/*.md" in llm_sections

    flagship = (DOCS / "tutorials" / "coffee-cart" / "index.md").read_text(
        encoding="utf-8"
    )
    for expected in (
        "Riverbend Coffee",
        "Should Riverbend Coffee open a second cart",
        "Audience and prerequisites",
        "Learning outcomes",
        "Chapter roadmap",
        "Learning paths",
        "Estimated time",
        "Python-first",
        "Workbench-first",
        "CLI/YAML-first",
        "DAG-first",
        "Checkpoint",
        "companion capstones",
        "workbench-parity-audit.md",
        "feature-matrix.md",
    ):
        assert expected in flagship, expected
    chapter_numbers = [f"| {index} |" for index in range(17)]
    for marker in chapter_numbers:
        assert marker in flagship, marker

    guide = (DOCS / "tutorials" / "authoring-guide.md").read_text(encoding="utf-8")
    for expected in (
        "Django Girls",
        "Problem / question",
        "Learning goals",
        "Theory in context",
        "Node-by-node model change",
        "Python path",
        "CLI/YAML path",
        "Workbench path",
        "Run and interpret",
        "Checkpoint",
        "Common pitfalls",
        "Exercises and going deeper",
        "Code snippet conventions",
        "Checkpoint conventions",
        "DAG diagram conventions",
        "Screenshot conventions",
        "Equation and notation conventions",
        "Callout conventions",
        "Accessibility and link conventions",
        "Chapter checklist",
        "Documentation test plan",
        "MathJax",
        "alt text",
        "skrisk graph",
    ):
        assert expected in guide, expected

    index = (DOCS / "tutorials" / "index.md").read_text(encoding="utf-8")
    for expected in (
        "coffee-cart/index.md",
        "authoring-guide.md",
        "feature-matrix.md",
        "workbench-parity-audit.md",
        "Estimated time",
        "Progressive learning paths",
    ):
        assert expected in index, expected

    cli_tutorial = (DOCS / "tutorials" / "cli-ui.md").read_text(encoding="utf-8")
    assert "there is no separate web or desktop GUI" not in cli_tutorial
    for expected in (
        "uv sync --extra ui",
        "uv run skrisk ui",
        "how-to/ui.md",
        "coffee-cart/index.md",
        "native-window launch",
    ):
        assert expected in cli_tutorial, expected
    assert "`ui`" in cli_tutorial or "`ui`," in cli_tutorial

    contributing = (DOCS / "contributing.md").read_text(encoding="utf-8")
    assert "tutorials/authoring-guide.md" in contributing
    assert "tutorials/verification/feature-matrix.md" in contributing


def test_tutorial_capability_matrix_covers_public_api_cli_and_ui_features():
    import skrisk.services as services
    import skrisk.ui as ui_module
    from skrisk.cli import app as cli_app

    matrix = (DOCS / "tutorials" / "verification" / "feature-matrix.md").read_text(
        encoding="utf-8"
    )
    for name in skrisk.__all__:
        assert f"`{name}`" in matrix, f"missing public API: {name}"
    for name in services.__all__:
        assert f"`{name}`" in matrix, f"missing service API: {name}"
    for name in ui_module.__all__:
        assert f"`{name}`" in matrix, f"missing UI API: {name}"

    cli_commands = {
        command.name
        for command in cli_app.registered_commands
        if command.name is not None
    }
    assert {
        "ui",
        "init",
        "validate",
        "list-distributions",
        "run",
        "report",
        "export",
        "sensitivity",
        "fit",
        "scenarios",
        "compare",
        "schema",
        "replay",
    } <= cli_commands
    for command in sorted(cli_commands):
        assert f"`{command}`" in matrix, f"missing CLI command: {command}"

    for expected in (
        "Top-level public Python API",
        "Shared service-layer public API",
        "Optional UI package public API",
        "CLI command matrix",
        "Workbench page and control matrix",
        "Hybrid",
        "Planned Ch",
        "Model — structure editor",
        "Report export dialog",
        "DAG preview",
        "fitting wizard",
        "correlation matrix editor",
        "scenario comparison",
        "reproducibility package",
        "Accessibility / native / security",
        "Optional extras and external-tool matrix",
        "`plot`",
        "`report`",
        "`jupyter`",
        "`execute`",
        "`excel` / `xlsx`",
        "`parquet` / `arrow`",
        "`ui`",
        "`e2e`",
        "Quarto/Typst",
    ):
        assert expected in matrix, expected


def test_workbench_parity_audit_classifies_gaps():
    audit = (
        DOCS / "tutorials" / "verification" / "workbench-parity-audit.md"
    ).read_text(encoding="utf-8")
    for expected in (
        "Workbench parity audit",
        "Authorable or directly supported in Workbench now",
        "Authoring gaps and dispositions",
        "Implement",
        "Hybrid bridge",
        "Planned separately",
        "G1",
        "G2",
        "G3",
        "G4",
        "G5",
        "G6",
        "G7",
        "G12",
        "G13",
        "model settings",
        "declared scenario",
        "parameter sweep",
        "report metadata",
        "Custom Python operations",
        "Global Sobol",
        "Calibration/backtesting",
        "Advanced report options",
        "workers",
        "DAG export",
        "schema",
        "P7-08",
        "P7-02",
        "P7-04",
        "Workbench path",
    ):
        assert expected in audit, expected
    for required_hybrid in (
        "G3",
        "G5",
        "G6",
        "G7",
        "G8",
        "G9",
        "G10",
        "G11",
        "G14",
        "G15",
    ):
        assert f"| {required_hybrid} |" in audit, required_hybrid
    for delivered in ("G1", "G2", "G4", "G12"):
        row = next(line for line in audit.splitlines() if f"| {delivered} |" in line)
        assert "**Delivered in P7-08" in row, row


def test_ui_architecture_adr_and_workbench_docs():
    adr = (DOCS / "adr" / "0007-ui-architecture.md").read_text(encoding="utf-8")
    adr_index = (DOCS / "adr" / "README.md").read_text(encoding="utf-8")
    decisions = (REPO_ROOT / ".github" / "plan" / "tooling-decisions.md").read_text(
        encoding="utf-8"
    )
    workbench = (DOCS / "how-to" / "ui.md").read_text(encoding="utf-8")
    cli = (DOCS / "guides" / "cli.md").read_text(encoding="utf-8")
    contributing = (DOCS / "contributing.md").read_text(encoding="utf-8")
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))
    nav_sources = set(_nav_entries(config["project"]["nav"]))

    assert "0007-ui-architecture.md" in adr_index
    assert "docs/adr/0007-ui-architecture.md" in decisions
    assert "how-to/ui.md" in nav_sources
    assert "adr/0007-ui-architecture.md" in nav_sources
    for alternative in (
        "Reflex",
        "Flet",
        "Panel",
        "Streamlit",
        "Dash",
        "Solara",
        "Taipy",
    ):
        assert alternative in adr, alternative
    for expected in (
        "NiceGUI",
        "127.0.0.1",
        "service layer",
        "Vue",
        "ApplicationService",
    ):
        assert expected in adr, expected
    for expected in (
        "uv sync --extra ui",
        "uv run skrisk ui",
        "127.0.0.1",
        "--allow-remote",
        "--workspace",
        "tests/ui",
        "tests/unit/test_ui_services.py",
    ):
        assert expected in workbench, expected
    assert "skrisk ui" in cli
    assert "--allow-remote" in cli
    assert "tests/ui" in contributing
    for expected in (
        "Metadata editor",
        "Reference templates",
        "Import from upload",
        "Unsaved changes",
        "Duplicate model",
        "Export YAML",
        "validation panel",
        "Invalid YAML",
        "Model structure editor",
        "Model settings",
        "Scenario editor",
        "organization",
        "prepared-for",
        "Default sampler",
        "Save scenario",
        "variable picker",
        "Undo/redo",
        "DAG preview",
        "ADR 0008",
        "Distribution picker and live preview",
        "Fitting wizard",
        "Correlation matrix editor",
        "PDF/PMF",
        "positive semidefinite",
        "run.io_bound",
        "RunProgressTracker",
        "Cancel simulation",
        "Saved runs",
        "build_result_dashboard",
        "build_result_chart",
        "open_run_artifacts",
        "export_result_dashboard",
        "all_samples.csv",
        "Exceedance",
        "Tornado",
        "Scenario comparison",
        "Workers",
        "Template gallery",
        "Open project",
        "Camera Warranty Cost Model",
        "Riverbend Coffee: second cart and festival contract",
        "Branding and logo",
        "#ef3332",
        "aspect ratio",
        "Export Quarto report",
        "Report output directory",
        "DOCX",
        "Progress/error feedback",
        "missing",
        "Typst",
        "pywebview",
        "--native",
        "--window-size",
        "local-first security",
        "no authentication",
        "Accessibility",
        "Skip to main content",
        "focus",
        "prefers-reduced-motion",
        "tests/e2e",
        "screen",
        "assets/ui/template-gallery.png",
        "assets/ui/run-progress.png",
        "assets/ui/results-dashboard.png",
        "assets/ui/report-export-dialog.png",
        "assets/ui/model-settings.png",
        "assets/ui/scenario-editor.png",
    ):
        assert expected in workbench or expected in contributing, expected
    for asset in (
        "template-gallery.png",
        "run-progress.png",
        "results-dashboard.png",
        "report-export-dialog.png",
        "model-settings.png",
        "scenario-editor.png",
    ):
        assert (DOCS / "assets" / "ui" / asset).is_file(), asset
    dag_adr = (DOCS / "adr" / "0008-dag-canvas-spike.md").read_text(encoding="utf-8")
    assert "0008-dag-canvas-spike.md" in adr_index
    assert "adr/0008-dag-canvas-spike.md" in nav_sources
    for expected in (
        "Vue Flow",
        "Cytoscape.js",
        "read-only",
        "selectNode",
        "build_model_graph",
    ):
        assert expected in dag_adr, expected
    ci_workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    assert "uv sync --locked --extra ui" in ci_workflow
    assert "tests/ui" in ci_workflow
    assert "tests/e2e" in ci_workflow
    assert "--extra e2e" in ci_workflow
    assert "e2e:" in ci_workflow


def test_coffee_cart_chapters_0_to_15_assets_links_and_checkpoints():
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))
    nav_sources = set(_nav_entries(config["project"]["nav"]))
    chapter_dir = DOCS / "tutorials" / "coffee-cart"
    chapters = (
        "00-how-to-use.md",
        "01-problem-and-baseline.md",
        "02-distributions.md",
        "03-formulas-and-capacity.md",
        "04-rowwise-festival.md",
        "05-correlations.md",
        "06-sampling.md",
        "07-fitting-calibration.md",
        "08-risk-stoplight.md",
        "09-sensitivity.md",
        "10-scenarios-sweeps.md",
        "11-yaml-cli.md",
        "12-visualization.md",
        "13-reporting.md",
        "14-reproducibility.md",
        "15-workbench-walkthrough.md",
    )
    chapter_assets = {
        "01-problem-and-baseline.md": (
            "workbench-model-step-01.png",
            "step-01-baseline",
        ),
        "02-distributions.md": (
            "workbench-model-step-02.png",
            "step-02-distributions",
        ),
        "03-formulas-and-capacity.md": (
            "workbench-model-step-03.png",
            "step-03-capacity",
        ),
        "04-rowwise-festival.md": (
            "workbench-model-step-04.png",
            "step-04-festival",
        ),
        "05-correlations.md": (
            "workbench-correlation-step-05.png",
            "step-05-correlations",
        ),
        "06-sampling.md": (
            "workbench-convergence-step-06.png",
            "step-06-sampling",
        ),
        "07-fitting-calibration.md": (
            "workbench-fitting-step-07.png",
            "step-07-fitting-calibration",
        ),
        "08-risk-stoplight.md": (
            "workbench-risk-step-08.png",
            "step-08-risk",
        ),
        "09-sensitivity.md": (
            "workbench-sensitivity-step-09.png",
            "step-09-sensitivity",
        ),
        "10-scenarios-sweeps.md": (
            "workbench-scenarios-step-10.png",
            "step-10-scenarios",
        ),
        "11-yaml-cli.md": (
            "workbench-final-model-step-11.png",
            "step-11-yaml-cli",
        ),
        "12-visualization.md": (
            "workbench-dashboard-step-12.png",
            "step-11-yaml-cli",
        ),
        "13-reporting.md": (
            "workbench-report-export-step-13.png",
            "step-11-yaml-cli",
        ),
        "14-reproducibility.md": (
            "workbench-export-package-step-14.png",
            "step-11-yaml-cli",
        ),
        "15-workbench-walkthrough.md": (
            "workbench-home-step-15.png",
            "step-11-yaml-cli",
        ),
    }
    for filename in chapters:
        source = f"tutorials/coffee-cart/{filename}"
        assert source in nav_sources, source
        assert (chapter_dir / filename).is_file(), source

    required_headings = (
        "## What you will build",
        "## Learning goals",
        "## Theory in context",
        "## Change the model, node by node",
        "## Build it in Python",
        "## Build it from YAML and the CLI",
        "## Build it in the Workbench",
        "## Run it and interpret the result",
        "## Checkpoint",
        "## Common pitfalls",
        "## Exercises and further reading",
    )
    image_pattern = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
    for index, filename in enumerate(chapters):
        text = (chapter_dir / filename).read_text(encoding="utf-8")
        for heading in required_headings:
            assert heading in text, (filename, heading)
        images = image_pattern.findall(text)
        assert images, f"{filename} must include at least one image"
        for alt, target in images:
            assert alt.strip(), (filename, target)
            if target.startswith(("http://", "https://", "data:")):
                continue
            path = (chapter_dir / target).resolve()
            assert path.is_file(), (filename, target)
        if index > 0:
            assert "Model DAG:" in text, filename
            assert "Diff against previous model" in text or index == 1, filename
            screenshot, slug = chapter_assets[filename]
            assert screenshot in text, filename
            assert f"dag-{slug}" in text, filename
            assert "```text" in text, filename
        if index >= 5:
            assert "### Interpretation checklist" in text, filename
            assert "Common misinterpretations" in text, filename

    chapter_tokens = {
        "05-correlations.md": (
            "correlation matrix editor",
            "spearman",
            "max_abs_error",
        ),
        "06-sampling.md": (
            "latin_hypercube",
            "SimulationCancelled",
            "converged",
        ),
        "07-fitting-calibration.md": (
            "PIT",
            "CRPS",
            "fitting wizard",
            "hybrid",
        ),
        "08-risk-stoplight.md": (
            "VaR",
            "CVaR",
            "stoplight",
            'tail="lower"',
        ),
        "09-sensitivity.md": (
            "Sobol",
            "correlated",
            "row-wise",
            "hybrid",
        ),
        "10-scenarios-sweeps.md": (
            "common random numbers",
            "dominance",
            "festival_quote=3800",
            "hybrid",
        ),
        "11-yaml-cli.md": (
            "JSON Schema",
            "skrisk schema",
            "byte-identical",
            "riverbend_coffee",
            "hybrid",
        ),
        "12-visualization.md": (
            "chart_spec",
            "exceedance",
            "Parquet",
            "Workbench",
        ),
        "13-reporting.md": (
            "report-bundle",
            "branding",
            "Quarto",
            "academic",
        ),
        "14-reproducibility.md": (
            "manifest",
            "replay",
            "reproducibility package",
            "CITATION.cff",
        ),
        "15-workbench-walkthrough.md": (
            "localhost",
            "no authentication",
            "native window",
            "Model settings",
            "Scenario editor",
            "DAG preview",
            "variable picker",
            "Undo",
            "fitting wizard",
            "correlation matrix editor",
            "path confinement",
            "Workers",
            "Cancel simulation",
            "Saved runs",
            "Risk metrics and stoplight",
            "Sensitivity drivers and tornado",
            "Scenario comparison",
            "Export Quarto report",
            "Report ready",
            "Export package",
            "Skip to main content",
            "manual UI checklist",
            "Model hash",
            "Result checksum",
            "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7",
            "ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb",
        ),
    }
    for filename, tokens in chapter_tokens.items():
        text = (chapter_dir / filename).read_text(encoding="utf-8")
        for token in tokens:
            assert token in text, (filename, token)

    flagship = (chapter_dir / "index.md").read_text(encoding="utf-8")
    for filename in chapters:
        assert f"({filename})" in flagship, filename
    assert "Chapters 0-15 and the appendix labs are now available" in flagship
    tutorials_index = (DOCS / "tutorials" / "index.md").read_text(encoding="utf-8")
    assert "Chapters 0–15 and the appendix labs are available now." in tutorials_index

    checkpoint_dir = (
        REPO_ROOT / "examples" / "tutorials" / "coffee_cart" / "checkpoints"
    )
    data_dir = REPO_ROOT / "examples" / "tutorials" / "coffee_cart" / "data"
    assert (checkpoint_dir / "step-00-setup.py").is_file()
    for slug in (
        "step-01-baseline",
        "step-02-distributions",
        "step-03-capacity",
        "step-04-festival",
        "step-05-correlations",
        "step-06-sampling",
        "step-07-fitting-calibration",
        "step-08-risk",
        "step-09-sensitivity",
        "step-10-scenarios",
        "step-11-yaml-cli",
    ):
        assert (checkpoint_dir / f"{slug}.py").is_file(), slug
        assert (checkpoint_dir / f"{slug}.yaml").is_file(), slug
    for slug in (
        "step-12-visualization",
        "step-13-reporting",
        "step-14-reproducibility",
    ):
        assert (checkpoint_dir / f"{slug}.py").is_file(), slug
    tutorial_root = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
    for relative in (
        "reference_model.py",
        "references.bib",
        "reference-metadata.json",
        "branding/riverbend-brand.yml",
        "branding/logo.png",
        "reports/report.html",
        "reports/report.pdf",
        "reports/report.docx",
        "reports/report.json",
        "reports/model_dag.svg",
        "reports/model_dag.png",
        "reproducibility/riverbend-coffee-reproducibility.zip",
        "artifacts/visualization/chart-specs.json",
        "artifacts/visualization/csv/summary.csv",
        "artifacts/visualization/dashboard/dashboard-summary.csv",
    ):
        assert (tutorial_root / relative).is_file(), relative
    assert (REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml").is_file()
    for asset in (
        "docs/assets/tutorials/coffee-cart/dag-step-11-yaml-cli.svg",
        "docs/assets/tutorials/coffee-cart/workbench-template-gallery-step-11.png",
        "docs/assets/tutorials/coffee-cart/workbench-final-model-step-11.png",
        "docs/assets/tutorials/coffee-cart/workbench-dashboard-step-12.png",
        "docs/assets/tutorials/coffee-cart/workbench-report-export-step-13.png",
        "docs/assets/tutorials/coffee-cart/workbench-export-package-step-14.png",
        "docs/assets/tutorials/coffee-cart/report-preview-step-13.png",
    ):
        assert (REPO_ROOT / asset).is_file(), asset
    for filename in (
        "generate_riverbend_sales.py",
        "riverbend_sales.csv",
        "generate_demand_fixtures.py",
        "riverbend_demand_train_2024.csv",
        "riverbend_demand_holdout_2025.csv",
        "PROVENANCE.md",
    ):
        assert (data_dir / filename).is_file(), filename
    assert (
        REPO_ROOT / "examples" / "tutorials" / "coffee_cart" / "README.md"
    ).is_file()


def test_coffee_cart_chapter_15_workbench_walkthrough_coverage():
    chapter = (
        DOCS / "tutorials" / "coffee-cart" / "15-workbench-walkthrough.md"
    ).read_text(encoding="utf-8")
    screenshots = (
        "workbench-home-step-15.png",
        "workbench-template-gallery-step-15.png",
        "workbench-model-workspace-step-15.png",
        "workbench-metadata-editor-step-15.png",
        "workbench-report-metadata-step-15.png",
        "workbench-model-settings-step-15.png",
        "workbench-scenario-editor-step-15.png",
        "workbench-node-editor-step-15.png",
        "workbench-distribution-preview-step-15.png",
        "workbench-formula-error-step-15.png",
        "workbench-dag-preview-step-15.png",
        "workbench-fitting-wizard-step-15.png",
        "workbench-correlation-editor-step-15.png",
        "workbench-path-confinement-error-step-15.png",
        "workbench-run-controls-step-15.png",
        "workbench-run-progress-step-15.png",
        "workbench-run-cancelled-step-15.png",
        "workbench-run-result-step-15.png",
        "workbench-saved-run-reopen-step-15.png",
        "workbench-results-dashboard-step-15.png",
        "workbench-convergence-step-15.png",
        "workbench-distribution-chart-step-15.png",
        "workbench-risk-stoplight-step-15.png",
        "workbench-sensitivity-tornado-step-15.png",
        "workbench-tornado-step-15.png",
        "workbench-dashboard-export-step-15.png",
        "workbench-scenario-comparison-step-15.png",
        "workbench-report-dialog-step-15.png",
        "workbench-report-error-step-15.png",
        "workbench-report-ready-step-15.png",
        "workbench-export-package-step-15.png",
        "workbench-home-after-run-step-15.png",
    )
    for name in screenshots:
        assert name in chapter, name
        assert (DOCS / "assets" / "tutorials" / "coffee-cart" / name).is_file(), name
    for expected in (
        "uv sync --locked --extra ui",
        "uv run skrisk ui --workspace .",
        "--allow-remote",
        "--native",
        "--window-size",
        "pywebview",
        "127.0.0.1",
        "Unsafe path '../outside.yaml'",
        "31 nodes",
        "35 edges",
        "ea12d60f1b58d319023bc6186a2bed810af62e22a19f073e0c9e8e112f7927fb",
        "P(X > 2000) = 0.5325",
        "Compared 5 scenario(s).",
        "Report export failed",
        "31 files · format zip",
        "sha256sum -c checksums.sha256",
        "manual UI checklist",
        "cross-platform",
    ):
        assert expected in chapter, expected


def test_appendices_and_labs_document_every_builtin_and_link_references():
    config = tomllib.loads((REPO_ROOT / "zensical.toml").read_text(encoding="utf-8"))
    nav_sources = set(_nav_entries(config["project"]["nav"]))
    appendix_dir = DOCS / "tutorials" / "appendices"
    pages = {
        "index.md": "Appendices and labs",
        "distribution-lab.md": "Appendix A: Distribution zoo lab",
        "expressions-operations-lab.md": "Appendix B: Safe expressions and operations lab",
        "extensions-lab.md": "Appendix C: Extensions lab",
        "cli-cookbook.md": "Appendix D: CLI cookbook",
        "riskproject-migration-lab.md": "Appendix E: RiskProject migration lab",
    }
    for filename, title in pages.items():
        source = f"tutorials/appendices/{filename}"
        assert source in nav_sources, source
        path = appendix_dir / filename
        assert path.is_file(), source
        text = path.read_text(encoding="utf-8")
        assert text.startswith(f"# {title}\n"), filename
        assert "## Checkpoint" in text, filename
        if filename != "index.md":
            assert "## What you will build" in text, filename
            assert "## Learning goals" in text, filename
            assert "## Theory in context" in text, filename
            assert "## Common pitfalls" in text, filename
            assert "## Exercises and further reading" in text, filename
        assert "../../api.md" in text, filename
        assert "../../theory/" in text, filename
        assert "../../guides/" in text, filename
        assert "examples/tutorials/appendices/checkpoints/lab-" in text, filename

    index = (appendix_dir / "index.md").read_text(encoding="utf-8")
    for filename in pages:
        if filename != "index.md":
            assert f"({filename})" in index, filename

    distribution_lab = (appendix_dir / "distribution-lab.md").read_text(
        encoding="utf-8"
    )
    registry_names = {
        "normal": "Normal",
        "uniform": "Uniform",
        "triangular": "Triangular",
        "pert": "PERT",
        "lognormal": "Lognormal",
        "beta": "Beta",
        "gamma": "Gamma",
        "weibull": "Weibull",
        "exponential": "Exponential",
        "binomial": "Binomial",
        "poisson": "Poisson",
        "negative_binomial": "NegativeBinomial",
        "geometric": "Geometric",
        "discrete": "DiscreteValues",
        "categorical": "Categorical",
        "empirical": "Empirical",
        "histogram": "Histogram",
    }
    for registry_name, class_name in registry_names.items():
        assert registry_name in distribution_lab, registry_name
        assert f"`{class_name}`" in distribution_lab, class_name
    for token in (
        "parameters",
        "moments",
        "truncation",
        "plot_histogram",
        "plot_pie",
        "InvalidParameterError",
        "inverse_cdf_sampling",
        "use case",
        "distribution_from_dict",
        "list-distributions",
    ):
        assert token.lower() in distribution_lab.lower(), token

    expressions_lab = (appendix_dir / "expressions-operations-lab.md").read_text(
        encoding="utf-8"
    )
    operations = {
        "competing_bids",
        "beats_competing_bids",
        "add",
        "subtract",
        "multiply",
        "divide",
        "power",
        "abs",
        "sqrt",
        "exp",
        "log",
        "floor",
        "minimum",
        "maximum",
        "min",
        "max",
        "sum",
        "mean",
        "clip",
        "where",
        "negate",
        "ceil",
        "round",
        "npv",
        "irr",
    }
    for operation_name in operations:
        assert f"`{operation_name}`" in expressions_lab, operation_name
    safe_functions = (
        "abs",
        "sqrt",
        "exp",
        "expm1",
        "log",
        "log1p",
        "log10",
        "log2",
        "sin",
        "cos",
        "tan",
        "arcsin",
        "arccos",
        "arctan",
        "asin",
        "acos",
        "atan",
        "arctan2",
        "atan2",
        "sinh",
        "cosh",
        "tanh",
        "floor",
        "ceil",
        "trunc",
        "round",
        "minimum",
        "maximum",
        "min",
        "max",
        "clip",
        "clamp",
        "where",
        "ifelse",
        "select",
        "isnan",
        "isfinite",
        "isinf",
        "sign",
        "power",
        "pow",
        "mod",
        "logical_and",
        "logical_or",
        "logical_not",
        "npv",
        "irr",
    )
    for function_name in safe_functions:
        assert f"`{function_name}`" in expressions_lab, function_name
    for token in (
        "//",
        "%",
        "**",
        "==",
        "!=",
        "<=",
        ">=",
        "`and`",
        "`or`",
        "`not`",
        "`pi`",
        "`e`",
        "`tau`",
        "`inf`",
        "`nan`",
        "`true`",
        "`false`",
        "`none`",
        "ExpressionSyntaxError",
        "UnsafeExpressionError",
        "UnknownVariableError",
        "ExpressionError",
        "rowwise=True",
        "observation_rng",
        "mapped inputs",
    ):
        assert token.lower() in expressions_lab.lower(), token

    extensions_lab = (appendix_dir / "extensions-lab.md").read_text(encoding="utf-8")
    for token in (
        "register_distribution",
        "register_operation",
        "@operation",
        "OperationSpec",
        "inverse_cdf_sampling",
        "replace=True",
        "SerializationError",
        "unknown_distribution",
        "unknown_operation",
        "observation_rng",
        "rowwise=True",
        "pre-1.0",
        "entry points",
        "Workbench",
        "hybrid",
        "YAML",
    ):
        assert token.lower() in extensions_lab.lower(), token

    cli_cookbook = (appendix_dir / "cli-cookbook.md").read_text(encoding="utf-8")
    commands = (
        "ui",
        "init",
        "validate",
        "graph",
        "list-distributions",
        "run",
        "report",
        "export",
        "sensitivity",
        "fit",
        "scenarios",
        "compare",
        "schema",
        "replay",
    )
    for command in commands:
        assert f"`{command}`" in cli_cookbook, command
    for token in (
        "--json",
        "exit code `2`",
        "exit code `1`",
        "manifest.json",
        "results.json",
        "summary.csv",
        "samples.csv",
        "all_samples.csv",
        "sensitivity.json",
        "sensitivity.csv",
        "fit.json",
        "fit.csv",
        "scenarios.json",
        "scenarios.csv",
        "report.json",
        "Quarto",
        "verify_reproducibility_package",
        "skrisk.cli.main",
        "skrisk.services",
    ):
        assert token in cli_cookbook, token

    migration_lab = (appendix_dir / "riskproject-migration-lab.md").read_text(
        encoding="utf-8"
    )
    for token in (
        "RiskProject",
        "DeprecationWarning",
        "to_model",
        "ModelValidationError",
        "v1.0.0",
        "add_decision",
        "generate_histogram",
        "generate_piechart",
        "generate_report",
        "decision node",
        "subclass method",
        "positional distribution parameters",
        "observation_rng",
        "Workbench",
        "hybrid",
    ):
        assert token.lower() in migration_lab.lower(), token
