#!/usr/bin/env python3
"""Render runnable examples into a self-contained HTML validation report.

The script executes every Python example in ``examples/`` headlessly in an
isolated temporary working directory, captures its stdout/stderr and embeds
any generated plot images into a single HTML report. It never writes into the
current working directory: generated plots and the HTML report go to the
explicit output directory (``build/examples-html`` by default).

Examples that expose ``--seed``, ``--nsim`` and ``--output-dir`` argparse
options are rendered with the requested settings and their plots collected.
Other examples (for example ``examples/model_quickstart.py``) are run without
arguments.

Run with::

    uv run python scripts/render_examples.py

Open ``build/examples-html/index.html`` in a browser to review the rendered
examples. The process exits with status 1 if any example fails.
"""

from __future__ import annotations

import argparse
import ast
import base64
import html
import mimetypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLES_DIR = REPO_ROOT / "examples"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "build" / "examples-html"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".svg", ".gif"}


@dataclass
class ExampleResult:
    """Captured execution result for one rendered example."""

    name: str
    path: Path
    title: str
    description: str
    command: list[str]
    returncode: int
    stdout: str
    stderr: str
    duration: float
    artifacts: list[Path]
    unexpected_cwd_files: list[str]
    timed_out: bool = False

    @property
    def passed(self) -> bool:
        return self.returncode == 0 and not self.timed_out


def _example_documentation(path: Path) -> tuple[str, str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return path.stem.replace("_", " ").title(), ""
    docstring = ast.get_docstring(tree) or ""
    paragraphs = [
        paragraph.strip() for paragraph in docstring.split("\n\n") if paragraph.strip()
    ]
    if not paragraphs:
        return path.stem.replace("_", " ").title(), ""
    lines = [line.strip() for line in paragraphs[0].splitlines() if line.strip()]
    title = lines[0] if lines else path.stem.replace("_", " ").title()
    description = "\n\n".join(paragraphs[1:]) if len(paragraphs) > 1 else ""
    return title, description


def discover_examples(selected: Sequence[str]) -> list[Path]:
    """Resolve selected example names/paths or discover all examples."""
    if selected:
        paths: list[Path] = []
        for value in selected:
            candidate = Path(value)
            if not candidate.is_absolute():
                if candidate.exists():
                    candidate = candidate.resolve()
                else:
                    candidate = (EXAMPLES_DIR / value).resolve()
            if not candidate.is_file():
                raise FileNotFoundError(f"Example not found: {value}")
            paths.append(candidate)
        return paths
    return sorted(
        path for path in EXAMPLES_DIR.glob("*.py") if not path.name.startswith("_")
    )


def _build_command(
    path: Path,
    artifact_dir: Path,
    *,
    seed: int,
    nsim: int,
) -> list[str]:
    command = [sys.executable, str(path)]
    source = path.read_text(encoding="utf-8", errors="replace")
    if "argparse" in source and "--output-dir" in source:
        command.extend(
            [
                "--seed",
                str(seed),
                "--nsim",
                str(nsim),
                "--output-dir",
                str(artifact_dir),
            ]
        )
    return command


def run_example(
    path: Path,
    artifact_dir: Path,
    *,
    seed: int,
    nsim: int,
    timeout: float,
) -> ExampleResult:
    """Execute one example in an isolated cwd and collect its artifacts."""
    title, description = _example_documentation(path)
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    artifact_dir.mkdir(parents=True, exist_ok=True)
    command = _build_command(path, artifact_dir, seed=seed, nsim=nsim)
    environment = os.environ.copy()
    environment["MPLBACKEND"] = "Agg"
    existing_pythonpath = environment.get("PYTHONPATH")
    environment["PYTHONPATH"] = (
        str(REPO_ROOT)
        if not existing_pythonpath
        else f"{REPO_ROOT}{os.pathsep}{existing_pythonpath}"
    )
    timed_out = False
    with tempfile.TemporaryDirectory(prefix=f"skrisk-example-{path.stem}-") as work:
        work_path = Path(work)
        started = time.perf_counter()
        try:
            completed = subprocess.run(
                command,
                cwd=work_path,
                env=environment,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            returncode = completed.returncode
            stdout = completed.stdout
            stderr = completed.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            returncode = 124
            stdout_raw = exc.stdout or ""
            stderr_raw = exc.stderr or ""
            stdout = (
                stdout_raw.decode("utf-8", errors="replace")
                if isinstance(stdout_raw, bytes)
                else str(stdout_raw)
            )
            stderr = (
                stderr_raw.decode("utf-8", errors="replace")
                if isinstance(stderr_raw, bytes)
                else str(stderr_raw)
            )
            stderr = f"{stderr}\nTimed out after {timeout} seconds.".lstrip()
        duration = time.perf_counter() - started
        unexpected_cwd_files = sorted(item.name for item in work_path.iterdir())
    artifacts = (
        sorted(item for item in artifact_dir.rglob("*") if item.is_file())
        if artifact_dir.exists()
        else []
    )
    return ExampleResult(
        name=path.name,
        path=path,
        title=title,
        description=description,
        command=command,
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
        duration=duration,
        artifacts=artifacts,
        unexpected_cwd_files=unexpected_cwd_files,
        timed_out=timed_out,
    )


def _image_data_uri(path: Path) -> str:
    mime_type = mimetypes.guess_type(path.name)[0] or "image/png"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _render_source(path: Path) -> str:
    source = path.read_text(encoding="utf-8", errors="replace")
    return html.escape(source)


def _render_result(
    result: ExampleResult,
    output_dir: Path,
) -> str:
    status_class = "pass" if result.passed else "fail"
    status_label = "PASS" if result.passed else "FAIL"
    anchor = f"example-{result.path.stem}"
    images = []
    other_artifacts = []
    relative_artifacts = []
    for artifact in result.artifacts:
        relative = artifact.relative_to(output_dir)
        relative_artifacts.append(str(relative))
        if artifact.suffix.lower() in IMAGE_SUFFIXES:
            data_uri = _image_data_uri(artifact)
            images.append(
                "<figure>"
                f'<img src="{data_uri}" alt="{html.escape(artifact.name)}">'
                f"<figcaption>{html.escape(str(relative))}</figcaption>"
                "</figure>"
            )
        else:
            other_artifacts.append(
                f"<li><code>{html.escape(str(relative))}</code></li>"
            )
    description_html = (
        f'<p class="description">{html.escape(result.description)}</p>'
        if result.description
        else ""
    )
    stdout_html = html.escape(result.stdout) if result.stdout else "(no output)"
    stderr_section = ""
    if result.stderr:
        stderr_section = (
            "<h3>Standard error</h3>"
            f'<pre class="stderr">{html.escape(result.stderr)}</pre>'
        )
    cwd_warning = ""
    if result.unexpected_cwd_files:
        cwd_warning = (
            '<div class="warning"><strong>Working-directory writes detected:</strong> '
            + html.escape(", ".join(result.unexpected_cwd_files))
            + "</div>"
        )
    artifact_html = ""
    if images or other_artifacts:
        artifact_bits = []
        if images:
            artifact_bits.append('<div class="figures">' + "".join(images) + "</div>")
        if other_artifacts:
            artifact_bits.append(
                "<h3>Artifacts</h3><ul>" + "".join(other_artifacts) + "</ul>"
            )
        artifact_html = "".join(artifact_bits)
    elif result.passed:
        artifact_html = '<p class="muted">No plot artifacts were generated.</p>'
    artifact_list_html = (
        '<p class="artifacts-list"><strong>Files:</strong> '
        + ", ".join(f"<code>{html.escape(item)}</code>" for item in relative_artifacts)
        + "</p>"
        if relative_artifacts
        else ""
    )
    command_text = " ".join(
        subprocess.list2cmdline([part]) if os.name == "nt" else part
        for part in result.command
    )
    return f"""
    <section class="example {status_class}" id="{anchor}">
      <div class="example-header">
        <h2>{html.escape(result.title)}</h2>
        <span class="badge {status_class}">{status_label}</span>
      </div>
      <p class="filename"><code>{html.escape(result.name)}</code> ·
        exit code {result.returncode} ·
        {result.duration:.2f} s</p>
      {description_html}
      <h3>Command</h3>
      <pre class="command">{html.escape(command_text)}</pre>
      {cwd_warning}
      <h3>Standard output</h3>
      <pre>{stdout_html}</pre>
      {stderr_section}
      {artifact_list_html}
      {artifact_html}
      <details>
        <summary>Example source</summary>
        <pre class="source"><code>{_render_source(result.path)}</code></pre>
      </details>
    </section>
    """


def render_report(
    results: Sequence[ExampleResult],
    output_dir: Path,
    *,
    seed: int,
    nsim: int,
) -> Path:
    """Write a self-contained HTML report and return its path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    passed = sum(1 for result in results if result.passed)
    total = len(results)
    rows = []
    for result in results:
        status_class = "pass" if result.passed else "fail"
        status_label = "PASS" if result.passed else "FAIL"
        anchor = f"example-{result.path.stem}"
        rows.append(
            "<tr>"
            f'<td><a href="#{anchor}"><code>{html.escape(result.name)}</code></a></td>'
            f"<td>{html.escape(result.title)}</td>"
            f'<td><span class="badge {status_class}">{status_label}</span></td>'
            f"<td>{result.duration:.2f} s</td>"
            f"<td><code>{result.returncode}</code></td>"
            "</tr>"
        )
    summary_class = "pass" if passed == total else "fail"
    body = "\n".join(_render_result(result, output_dir) for result in results)
    document = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>scikit-risk example validation report</title>
  <style>
    :root {{
      color-scheme: light dark;
      --bg: #f7f8fa;
      --panel: #ffffff;
      --text: #1d232b;
      --muted: #5d6874;
      --border: #d7dde4;
      --pass: #177245;
      --pass-bg: #e6f4ec;
      --fail: #b42318;
      --fail-bg: #fde8e7;
      --code-bg: #f0f2f5;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg: #11151b;
        --panel: #181e26;
        --text: #e8eef5;
        --muted: #9aa8b6;
        --border: #303a46;
        --pass: #6ee7a0;
        --pass-bg: #123322;
        --fail: #ff938a;
        --fail-bg: #3b1b18;
        --code-bg: #0d1118;
      }}
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 2rem;
      background: var(--bg);
      color: var(--text);
      font: 15px/1.55 system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    }}
    main {{ max-width: 1080px; margin: 0 auto; }}
    h1, h2, h3 {{ line-height: 1.25; }}
    h1 {{ margin-top: 0; }}
    h2 {{ margin: 0; font-size: 1.25rem; }}
    h3 {{ margin: 1rem 0 0.35rem; font-size: 0.95rem; color: var(--muted); }}
    a {{ color: inherit; }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; }}
    pre {{
      overflow: auto;
      padding: 0.8rem;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: var(--code-bg);
      color: var(--text);
      white-space: pre-wrap;
      word-break: break-word;
    }}
    pre.source {{ max-height: 32rem; white-space: pre; }}
    .banner {{
      display: inline-block;
      padding: 0.3rem 0.7rem;
      border-radius: 999px;
      font-weight: 700;
      margin-bottom: 1rem;
    }}
    .banner.pass {{ color: var(--pass); background: var(--pass-bg); }}
    .banner.fail {{ color: var(--fail); background: var(--fail-bg); }}
    .meta {{ color: var(--muted); }}
    .overview {{
      width: 100%;
      border-collapse: collapse;
      margin: 1rem 0 1.5rem;
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
    }}
    .overview th, .overview td {{
      padding: 0.55rem 0.75rem;
      border-bottom: 1px solid var(--border);
      text-align: left;
    }}
    .overview tr:last-child td {{ border-bottom: none; }}
    .example {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-left: 5px solid var(--pass);
      border-radius: 8px;
      padding: 1rem 1.25rem 1.25rem;
      margin: 1rem 0;
    }}
    .example.fail {{ border-left-color: var(--fail); }}
    .example-header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
    }}
    .badge {{
      display: inline-block;
      padding: 0.15rem 0.55rem;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 700;
      letter-spacing: 0.03em;
    }}
    .badge.pass {{ color: var(--pass); background: var(--pass-bg); }}
    .badge.fail {{ color: var(--fail); background: var(--fail-bg); }}
    .filename {{ margin: 0.35rem 0 0.75rem; color: var(--muted); }}
    .description {{ white-space: pre-wrap; }}
    .warning {{
      margin: 0.75rem 0;
      padding: 0.65rem 0.8rem;
      border: 1px solid var(--fail);
      border-radius: 6px;
      color: var(--fail);
      background: var(--fail-bg);
    }}
    .figures {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 1rem;
      margin: 1rem 0;
    }}
    figure {{ margin: 0; }}
    figure img {{
      max-width: 100%;
      height: auto;
      border: 1px solid var(--border);
      border-radius: 6px;
      background: #ffffff;
    }}
    figcaption {{ margin-top: 0.35rem; color: var(--muted); font-size: 0.85rem; }}
    .muted {{ color: var(--muted); }}
    details {{ margin-top: 1rem; }}
    summary {{ cursor: pointer; color: var(--muted); }}
  </style>
</head>
<body>
  <main>
    <h1>scikit-risk example validation report</h1>
    <p class="meta">Executed with seed <code>{seed}</code> and
      <code>{nsim}</code> simulations per example. Rendered plots are embedded
      below and saved in <code>{html.escape(str(output_dir))}</code>.</p>
    <div class="banner {summary_class}">{passed}/{total} examples passed</div>
    <table class="overview">
      <thead>
        <tr><th>Example</th><th>Title</th><th>Status</th><th>Duration</th><th>Exit</th></tr>
      </thead>
      <tbody>
        {"".join(rows)}
      </tbody>
    </table>
    {body}
  </main>
</body>
</html>
"""
    report_path = output_dir / "index.html"
    report_path.write_text(document, encoding="utf-8")
    return report_path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "examples",
        nargs="*",
        help="Specific example files or names under examples/ (default: all examples/*.py).",
    )
    parser.add_argument(
        "--examples",
        dest="selected_examples",
        nargs="*",
        default=[],
        help="Optional alternative to positional example names.",
    )
    parser.add_argument(
        "--output-dir",
        "--output",
        dest="output_dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory for the HTML report and generated artifacts.",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--nsim", type=int, default=1_000)
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Timeout in seconds for each example.",
    )
    args = parser.parse_args(argv)
    selected = [*args.examples, *args.selected_examples]
    try:
        paths = discover_examples(selected)
    except FileNotFoundError as exc:
        parser.error(str(exc))
    if not paths:
        parser.error("No examples found to render.")
    output_dir = args.output_dir.expanduser().resolve()
    results: list[ExampleResult] = []
    for path in paths:
        artifact_dir = output_dir / path.stem
        result = run_example(
            path,
            artifact_dir,
            seed=args.seed,
            nsim=args.nsim,
            timeout=args.timeout,
        )
        results.append(result)
        status = "PASS" if result.passed else "FAIL"
        print(f"{status} {path.name} ({result.duration:.2f}s)")
        if not result.passed and result.stderr:
            print(result.stderr.rstrip(), file=sys.stderr)
    report_path = render_report(
        results,
        output_dir,
        seed=args.seed,
        nsim=args.nsim,
    )
    passed = sum(1 for result in results if result.passed)
    print(f"Rendered {passed}/{len(results)} examples to {report_path}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
