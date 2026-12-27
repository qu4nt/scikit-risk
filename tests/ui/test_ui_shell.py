import pytest

pytest.importorskip("nicegui")

from nicegui.testing import User  # noqa: E402

pytestmark = pytest.mark.nicegui_main_file("tests/ui/main.py")


async def test_home_shell_renders_theme_layout_and_navigation(user: User):
    await user.open("/")
    for expected in (
        "scikit-risk",
        "Monte Carlo workbench",
        "Home",
        "Model",
        "Run",
        "Results",
        "Export",
        "Workspace",
        "Current model",
        "Latest run",
        "Open model",
        "Open run",
        "Open results",
        "Open export",
        "127.0.0.1",
    ):
        await user.should_see(expected)


async def test_model_page_renders_and_opens_model_with_service_layer(user: User):
    await user.open("/model")
    for expected in (
        "Model workspace",
        "Model path",
        "Open model",
        "Validate",
        "Enter a model path",
    ):
        await user.should_see(expected)

    user.find("open-model").click()
    await user.should_see("Opened miller.yaml")
    await user.should_see("Miller Contract Bidding Model")
    await user.should_see("Model hash")
    await user.should_see("profit")

    user.find("validate-model").click()
    await user.should_see("Model is valid")
    await user.should_see("Valid model")


async def test_model_page_error_notification_for_unsafe_path(user: User):
    await user.open("/model")
    user.find("model-path").clear().type("../outside-model.yaml")
    user.find("open-model").click()
    assert user.notify.contains("Error:")
    assert user.notify.contains("Unsafe path")
    await user.should_see("Unsafe path")
    user.find("model-path").clear().type("file:///etc/passwd")
    user.find("open-model").click()
    assert user.notify.contains("URLs are not allowed")


async def test_run_results_and_export_pages_render_in_shell(user: User):
    await user.open("/run")
    for expected in (
        "Run simulation",
        "Model path",
        "Output directory",
        "Seed",
        "Simulations",
        "Sampler",
        "Chunk size",
        "Workers",
        "Outputs (optional)",
        "Cancel simulation",
        "Run simulation",
    ):
        await user.should_see(expected)

    await user.open("/results")
    for expected in ("Results dashboard", "No run yet", "Go to Run"):
        await user.should_see(expected)

    await user.open("/export")
    for expected in (
        "Export reproducibility package",
        "Model path",
        "Archive path",
        "Include Quarto report",
        "Overwrite existing archive",
        "Export package",
        "Export Quarto report",
        "Export report",
    ):
        await user.should_see(expected)


async def test_navigation_buttons_switch_sub_pages(user: User):
    await user.open("/")
    await user.should_see("Monte Carlo workbench")
    user.find("nav-model").click()
    await user.should_see("Model workspace")
    user.find("nav-run").click()
    await user.should_see("Run simulation")
    user.find("nav-results").click()
    await user.should_see("Results dashboard")
    user.find("nav-export").click()
    await user.should_see("Export reproducibility package")
    user.find("nav-home").click()
    await user.should_see("Monte Carlo workbench")


async def test_accessibility_shell_affordances(user: User):
    await user.open("/")
    await user.should_see("Monte Carlo workbench")
    skip_links = user.find("skip-to-content").elements
    assert skip_links
    skip = next(iter(skip_links))
    assert skip.props.get("href") == "#main-content"
    assert "Skip to main content" in str(skip.text)
    assert user.find("nav-model").elements
    logos = user.find("brand-logo").elements
    assert logos
    logo = next(iter(logos))
    assert logo.props.get("fit") == "contain"
    assert logo.props.get("alt") == "scikit-risk logo"
    assert str(logo.props.get("src", "")).startswith("data:image/png;base64,")
    assert "skrisk-logo" in logo.classes


def test_ui_brand_css_and_chart_palette_match_logo_colors():
    from skrisk.ui.app import _APP_CSS
    from skrisk.ui.branding import (
        UI_BRAND_ACCENT,
        UI_BRAND_PRIMARY,
        UI_BRAND_SECONDARY,
        UI_CHART_PALETTE,
    )
    from skrisk.ui.dashboard import (
        _convergence_chart_options,
        _scenario_chart_options,
        _tornado_chart_options,
    )

    for color in (UI_BRAND_PRIMARY, UI_BRAND_SECONDARY, UI_BRAND_ACCENT):
        assert color in _APP_CSS
    for token in (
        ".skrisk-header",
        ".skrisk-footer",
        ".skrisk-logo",
        "width: 2.75rem;",
        "height: 2.75rem;",
        "object-fit: contain;",
        ".skrisk-nav-active",
        ".skrisk-icon-primary",
        ".skrisk-icon-secondary",
    ):
        assert token in _APP_CSS, token

    convergence = _convergence_chart_options(
        "profit",
        {
            "running_mean": [1.0, 2.0],
            "batch_means": [1.0],
        },
    )
    tornado = _tornado_chart_options(
        [
            {
                "factor": "demand",
                "label": "Demand",
                "output_low": 1.0,
                "output_high": 4.0,
                "absolute_swing": 3.0,
            }
        ]
    )
    scenarios = _scenario_chart_options(
        [
            {"scenario": "base", "node": "profit", "mean": 10.0},
            {"scenario": "high", "node": "profit", "mean": 20.0},
        ]
    )
    assert convergence["color"] == list(UI_CHART_PALETTE)
    assert tornado is not None and tornado["color"] == list(UI_CHART_PALETTE)
    assert scenarios is not None and scenarios["color"] == list(UI_CHART_PALETTE)
