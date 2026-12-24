"""NiceGUI test harness entry point for the scikit-risk UI shell."""

import atexit
import os
import shutil
import tempfile
from pathlib import Path

from nicegui import ui
from skrisk.ui.app import build_ui

REPO_ROOT = Path(__file__).resolve().parents[2]
workspace_value = os.environ.get("SKRISK_UI_WORKSPACE")
if workspace_value:
    workspace = Path(workspace_value)
    workspace.mkdir(parents=True, exist_ok=True)
else:
    workspace = Path(tempfile.mkdtemp(prefix="skrisk-ui-test-"))
    atexit.register(shutil.rmtree, workspace, ignore_errors=True)

reference_model = REPO_ROOT / "examples" / "models" / "miller.yaml"
reference_target = workspace / "examples" / "models" / "miller.yaml"
if reference_model.is_file() and not reference_target.exists():
    reference_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(reference_model, reference_target)
os.environ["SKRISK_UI_WORKSPACE"] = str(workspace)

state = build_ui(workspace_root=workspace)
ui.run(
    root=state.root_page,
    reload=False,
    show=False,
    dark=False,
    show_welcome_message=False,
)
