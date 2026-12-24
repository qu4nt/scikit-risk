"""NiceGUI test harness entry point for the scikit-risk UI shell."""

import os
from pathlib import Path

from nicegui import ui
from skrisk.ui.app import build_ui

state = build_ui(workspace_root=Path(os.environ.get("SKRISK_UI_WORKSPACE", Path.cwd())))
ui.run(
    root=state.root_page,
    reload=False,
    show=False,
    dark=False,
    show_welcome_message=False,
)
