import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "render_examples.py"


def test_render_examples_generates_self_contained_html_validation_report(tmp_path):
    output_dir = tmp_path / "rendered"
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    environment = {**os.environ, "MPLBACKEND": "Agg"}
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--seed",
            "7",
            "--nsim",
            "80",
            "--output-dir",
            str(output_dir),
            "camera_warranty.py",
            "miller_rowwise.py",
            "retirement_planning.py",
            "selling_condos.py",
            "march_madness.py",
        ],
        cwd=cwd,
        env=environment,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    assert list(cwd.iterdir()) == []

    report = output_dir / "index.html"
    assert report.is_file()
    content = report.read_text(encoding="utf-8")
    assert "<title>scikit-risk example validation report</title>" in content
    assert "camera_warranty.py" in content
    assert "miller_rowwise.py" in content
    assert "retirement_planning.py" in content
    assert "selling_condos.py" in content
    assert "march_madness.py" in content
    assert "5/5 examples passed" in content
    assert "PASS" in content
    assert '<span class="badge fail">FAIL</span>' not in content
    assert content.count("data:image/png;base64,") == 5
    assert "camera_warranty_summary.png" in content
    assert "miller_profit_histogram.png" in content
    assert "retirement_final_cash_histogram.png" in content
    assert "selling_condos_summary.png" in content
    assert "march_madness_summary.png" in content
    assert (output_dir / "camera_warranty" / "camera_warranty_summary.png").is_file()
    assert (output_dir / "miller_rowwise" / "miller_profit_histogram.png").is_file()
    assert (
        output_dir / "retirement_planning" / "retirement_final_cash_histogram.png"
    ).is_file()
    assert (output_dir / "selling_condos" / "selling_condos_summary.png").is_file()
    assert (output_dir / "march_madness" / "march_madness_summary.png").is_file()


def test_render_examples_reports_failures_and_preserves_stderr(tmp_path):
    failing = tmp_path / "failing_example.py"
    failing.write_text(
        "print('starting example')\n"
        "raise RuntimeError('intentional example failure')\n",
        encoding="utf-8",
    )
    output_dir = tmp_path / "rendered"
    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--output-dir",
            str(output_dir),
            str(failing),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 1
    report = output_dir / "index.html"
    assert report.is_file()
    content = report.read_text(encoding="utf-8")
    assert "0/1 examples passed" in content
    assert "FAIL" in content
    assert "intentional example failure" in content
    assert "starting example" in content
