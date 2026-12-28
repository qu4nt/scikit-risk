"""Conditional NiceGUI Screen support and browser availability guard."""

from __future__ import annotations

import os
import shutil

import pytest


def _browser_available() -> bool:
    if os.environ.get("CHROME_BINARY_LOCATION"):
        return True
    for name in (
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
    ):
        found = shutil.which(name)
        if found:
            os.environ.setdefault("CHROME_BINARY_LOCATION", found)
            return True
    for path in (
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/opt/google/chrome/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ):
        if os.path.isfile(path):
            os.environ.setdefault("CHROME_BINARY_LOCATION", path)
            return True
    return False


@pytest.fixture(autouse=True)
def desktop_viewport(screen):
    """Use a desktop viewport so the permanent Workbench drawer does not cover the page."""
    screen.selenium.set_window_size(1280, 1000)


def pytest_collection_modifyitems(config, items):  # noqa: ARG001
    if _browser_available():
        return
    if os.environ.get("SKRISK_REQUIRE_E2E") == "1":
        pytest.exit(
            "SKRISK_REQUIRE_E2E=1 but Chrome/Chromium is not installed; "
            "install a browser for the CI e2e job.",
            returncode=1,
        )
    skip = pytest.mark.skip(
        reason=(
            "Chrome/Chromium is not installed; E2E browser tests run in the "
            "CI e2e job or a workstation with a browser."
        )
    )
    for item in items:
        if "e2e" in item.keywords:
            item.add_marker(skip)
