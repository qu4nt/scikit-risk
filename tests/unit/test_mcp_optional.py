"""The MCP extra is optional: the CLI must explain how to install it."""

from skrisk import mcp_server
from skrisk.cli import app
from typer.testing import CliRunner


def test_mcp_command_without_extra_explains_installation(monkeypatch, tmp_path):
    monkeypatch.setattr(mcp_server, "is_available", lambda: False)
    result = CliRunner().invoke(app, ["mcp", "--workspace", str(tmp_path)])
    assert result.exit_code == 1
    assert "scikit-risk[mcp]" in result.output.replace("\n", "")


def test_help_lists_mcp_command():
    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "mcp" in result.output
