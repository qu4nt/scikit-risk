import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

pytest.importorskip("nicegui")

REPO_ROOT = Path(__file__).resolve().parents[2]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.mark.skipif(os.name == "nt", reason="SIGINT subprocess test is POSIX-specific")
def test_skrisk_ui_launches_on_localhost_and_shuts_down_cleanly():
    port = _free_port()
    env = os.environ.copy()
    env.pop("PYTEST_CURRENT_TEST", None)
    env.pop("NICEGUI_USER_SIMULATION", None)
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "skrisk",
            "ui",
            "--no-show",
            "--port",
            str(port),
        ],
        cwd=REPO_ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    try:
        deadline = time.time() + 30
        response_body: str | None = None
        while time.time() < deadline:
            if process.poll() is not None:
                break
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{port}/", timeout=1
                ) as response:
                    response_body = response.read().decode("utf-8", errors="replace")
                    assert response.status == 200
                    break
            except OSError:
                time.sleep(0.25)
        assert response_body is not None, "UI server did not start in time"
        assert "scikit-risk" in response_body
        assert "Monte Carlo workbench" in response_body
        if process.poll() is None:
            process.send_signal(signal.SIGINT)
        stdout, stderr = process.communicate(timeout=20)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=10)
    assert process.returncode == 0, stdout + stderr
    assert f"http://127.0.0.1:{port}" in stdout
    assert "Traceback" not in stderr
