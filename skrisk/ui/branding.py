"""Shared brand palette, logo asset and chart colors for the NiceGUI shell."""

from __future__ import annotations

import base64
from pathlib import Path

__all__ = [
    "UI_BRAND_ACCENT",
    "UI_BRAND_MUTED",
    "UI_BRAND_PRIMARY",
    "UI_BRAND_SECONDARY",
    "UI_CHART_PALETTE",
    "UI_LOGO_ALT",
    "UI_LOGO_DATA_URI",
    "UI_LOGO_PATH",
]

UI_BRAND_PRIMARY = "#ef3332"
UI_BRAND_SECONDARY = "#fe9506"
UI_BRAND_ACCENT = "#05071e"
UI_BRAND_MUTED = "#6c757d"

UI_CHART_PALETTE: tuple[str, ...] = (
    UI_BRAND_PRIMARY,
    UI_BRAND_SECONDARY,
    UI_BRAND_ACCENT,
    UI_BRAND_MUTED,
)

UI_LOGO_ALT = "scikit-risk logo"
UI_LOGO_PATH = Path(__file__).with_name("logo.png")
UI_LOGO_DATA_URI = "data:image/png;base64," + base64.b64encode(
    UI_LOGO_PATH.read_bytes()
).decode("ascii")
