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
