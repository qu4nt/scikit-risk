"""Documentation lint checks for the flagship and appendix tutorials.

These checks complement ``zensical build --strict`` by validating executable
code-fence syntax, relative/GitHub links, image alt text, chapter checklist
markers, expected checkpoint files and committed tutorial asset references.
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import yaml
from support import (
    APPENDIX_CHECKPOINTS,
    APPENDIX_DOCS,
    APPENDIX_ROOT,
    CHAPTER_FILES,
    CHECKPOINTS,
    DAG_ASSETS,
    DOCS_ROOT,
    EXPECTED_APPENDIX_CHECKPOINT_FILES,
    EXPECTED_CHAPTER_CHECKPOINTS,
    EXPECTED_CHECKPOINT_FILES,
    REPO_ROOT,
    TUTORIAL_DOCS,
    TUTORIAL_ROOT,
)

TUTORIAL_DOC_PATH = DOCS_ROOT / "tutorials"
TUTORIAL_DOC_FILES = tuple(sorted(TUTORIAL_DOC_PATH.rglob("*.md")))

_FENCE_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?P<fence>`{3,}|~{3,})[ \t]*(?P<info>.*?)[ \t]*$"
)
_LINK_RE = re.compile(
    r"(?P<image>!)?\[(?P<alt>[^\]]*)\]\((?P<target>[^)\s]+)(?:\s+\"[^\"]*\")?\)"
)
_GITHUB_REPO_LINK_RE = re.compile(
    r"https://github\.com/qu4nt/scikit-risk/(?:blob|tree)/main/([^)\s\"'>#?]+)"
)
_CHECKPOINT_PATH_RE = re.compile(
    r"examples/tutorials/(coffee_cart|appendices)/checkpoints/"
    r"([A-Za-z0-9_.-]+\.(?:py|yaml|yml))"
)
_ASSET_NAME_RE = re.compile(
    r"(?:dag-step-[0-9A-Za-z_-]+\.(?:svg|mmd|txt)"
    r"|workbench-[0-9A-Za-z_-]+\.png"
    r"|chart-step-[0-9A-Za-z_-]+\.png"
    r"|report-preview-step-[0-9]+\.png)"
)

_LANGUAGE_ALIASES = {
    "py": "python",
    "sh": "bash",
    "shell": "bash",
    "yml": "yaml",
}
_ALLOWED_LANGUAGES = {"bash", "css", "json", "python", "text", "yaml"}
_CHAPTER_REQUIRED_HEADINGS = (
    "## What you will build",
    "## Learning goals",
    "## Theory in context",
    "## Change the model, node by node",
    "## Build it in Python",
    "## Build it from YAML and the CLI",
    "## Build it in the Workbench",
    "## Run it and interpret the result",
    "## Checkpoint",
    "## Common pitfalls",
    "## Exercises and further reading",
)


def _iter_code_blocks(path: Path):
    lines = path.read_text(encoding="utf-8").splitlines()
    in_block = False
    fence_char = ""
    fence_len = 0
    language = ""
    start = 0
    buffer: list[str] = []
    for lineno, line in enumerate(lines, 1):
        match = _FENCE_RE.match(line)
        if not in_block:
            if match is None:
                continue
            fence = match.group("fence")
            info = match.group("info").strip()
            in_block = True
            fence_char = fence[0]
            fence_len = len(fence)
            language = info.split()[0].lower() if info else ""
            start = lineno
            buffer = []
            continue
        if (
            match is not None
            and match.group("fence")[0] == fence_char
            and len(match.group("fence")) >= fence_len
            and not match.group("info").strip()
        ):
            yield start, language, textwrap.dedent("\n".join(buffer)), True
            in_block = False
            continue
        buffer.append(line)
    if in_block:
        yield start, language, textwrap.dedent("\n".join(buffer)), False


def _without_markdown_code(path: Path) -> str:
    lines: list[str] = []
    in_block = False
    fence_char = ""
    fence_len = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _FENCE_RE.match(line)
        if not in_block:
            if match is not None:
                fence = match.group("fence")
                in_block = True
                fence_char = fence[0]
                fence_len = len(fence)
                continue
            lines.append(re.sub(r"`+[^`]*`+", "", line))
            continue
        if (
            match is not None
            and match.group("fence")[0] == fence_char
            and len(match.group("fence")) >= fence_len
            and not match.group("info").strip()
        ):
            in_block = False
    return "\n".join(lines)


def _check_code_syntax(language: str, code: str) -> str | None:
    normalized = _LANGUAGE_ALIASES.get(language, language)
    if normalized not in _ALLOWED_LANGUAGES:
        return f"unsupported code-block language {language!r}"
    try:
        if normalized == "python":
            ast.parse(code)
        elif normalized == "json":
            json.loads(code)
        elif normalized == "yaml":
            list(yaml.safe_load_all(code))
        elif normalized == "bash":
            bash = shutil.which("bash")
            if bash is not None:
                completed = subprocess.run(
                    [bash, "-n"],
                    input=code,
                    text=True,
                    capture_output=True,
                    check=False,
                )
                if completed.returncode != 0:
                    return f"bash -n failed: {completed.stderr.strip()}"
        elif normalized == "css":
            depth = 0
            for character in code:
                if character == "{":
                    depth += 1
                elif character == "}":
                    depth -= 1
                    if depth < 0:
                        return "unbalanced CSS closing brace"
            if depth != 0:
                return "unbalanced CSS braces"
    except Exception as exc:  # noqa: BLE001 - report parser errors uniformly
        return f"{type(exc).__name__}: {exc}"
    return None


def test_tutorial_docs_code_blocks_have_languages_and_valid_syntax():
    failures: list[str] = []
    for path in TUTORIAL_DOC_FILES:
        relative = path.relative_to(REPO_ROOT)
        for start, language, code, closed in _iter_code_blocks(path):
            location = f"{relative}:{start}"
            if not closed:
                failures.append(f"{location}: unclosed fenced code block")
                continue
            if not language:
                failures.append(f"{location}: code block is missing a language tag")
                continue
            problem = _check_code_syntax(language, code)
            if problem is not None:
                failures.append(f"{location} ({language}): {problem}")
    assert not failures, "\n".join(failures)


def test_tutorial_docs_links_images_and_alt_text_resolve():
    failures: list[str] = []
    for path in TUTORIAL_DOC_FILES:
        relative = path.relative_to(REPO_ROOT)
        text = _without_markdown_code(path)
        for match in _LINK_RE.finditer(text):
            alt = match.group("alt")
            target = match.group("target")
            is_image = bool(match.group("image"))
            if is_image:
                stripped_alt = alt.strip()
                if len(stripped_alt) < 5 or stripped_alt.lower() in {
                    "image",
                    "img",
                    "picture",
                    "screenshot",
                    "figure",
                    "diagram",
                }:
                    failures.append(
                        f"{relative}: image {target!r} lacks descriptive alt text"
                    )
            if target.startswith(
                ("#", "http://", "https://", "mailto:", "tel:", "data:")
            ):
                continue
            target_path = target.split("#", 1)[0].split("?", 1)[0]
            if not target_path:
                continue
            resolved = (path.parent / target_path).resolve()
            if not resolved.exists():
                failures.append(
                    f"{relative}: relative link/image target does not exist: {target}"
                )
        for match in _GITHUB_REPO_LINK_RE.finditer(text):
            repo_path = REPO_ROOT / match.group(1)
            if not repo_path.exists():
                failures.append(
                    f"{relative}: GitHub repository link target does not exist: "
                    f"{match.group(0)}"
                )
    assert not failures, "\n".join(failures)


def test_tutorial_docs_chapter_checklist_markers_and_expected_checkpoints():
    guide = (TUTORIAL_DOC_PATH / "authoring-guide.md").read_text(encoding="utf-8")
    assert "## Chapter checklist" in guide
    checklist_markers = re.findall(r"^- \[ \]", guide, flags=re.MULTILINE)
    assert len(checklist_markers) >= 10

    for filename in CHAPTER_FILES:
        path = TUTORIAL_DOCS / filename
        assert path.is_file(), filename
        text = path.read_text(encoding="utf-8")
        for heading in _CHAPTER_REQUIRED_HEADINGS:
            assert heading in text, (filename, heading)
        for checkpoint in EXPECTED_CHAPTER_CHECKPOINTS[filename]:
            assert checkpoint in text, (filename, checkpoint)
        assert re.search(r"!\[[^\]]{5,}\]\(", text), filename
        if filename == "00-how-to-use.md":
            assert '!!! example "Checkpoint verification"' in text, filename
        if int(filename[:2]) >= 5:
            assert "### Interpretation checklist" in text, filename
            assert "Common misinterpretations" in text, filename
        if int(filename[:2]) >= 1:
            assert "!!!" in text, filename
            assert "Model hash" in text, filename

    flagships = (TUTORIAL_DOCS / "index.md").read_text(encoding="utf-8")
    for filename in CHAPTER_FILES:
        assert f"({filename})" in flagships, filename

    assert (TUTORIAL_ROOT / "README.md").is_file()
    checkpoint_files = {path.name for path in CHECKPOINTS.iterdir() if path.is_file()}
    assert checkpoint_files == set(EXPECTED_CHECKPOINT_FILES)
    appendix_checkpoint_files = {
        path.name for path in APPENDIX_CHECKPOINTS.iterdir() if path.is_file()
    }
    assert appendix_checkpoint_files == set(EXPECTED_APPENDIX_CHECKPOINT_FILES)

    tutorial_text = "\n".join(
        path.read_text(encoding="utf-8") for path in TUTORIAL_DOC_FILES
    )
    for filename in EXPECTED_CHECKPOINT_FILES:
        assert f"examples/tutorials/coffee_cart/checkpoints/{filename}" in (
            tutorial_text
        ), filename
    for filename in EXPECTED_APPENDIX_CHECKPOINT_FILES:
        assert f"examples/tutorials/appendices/checkpoints/{filename}" in (
            tutorial_text
        ), filename
    for path in TUTORIAL_DOC_FILES:
        relative = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8")
        for match in _CHECKPOINT_PATH_RE.finditer(text):
            tutorial, filename = match.group(1), match.group(2)
            if "NN" in filename:
                continue
            root = CHECKPOINTS if tutorial == "coffee_cart" else APPENDIX_CHECKPOINTS
            if not (root / filename).is_file():
                raise AssertionError(
                    f"{relative}: stale checkpoint reference {match.group(0)}"
                )
    for path in sorted(APPENDIX_DOCS.glob("*.md")):
        assert "## Checkpoint" in path.read_text(encoding="utf-8"), path.name


def test_tutorial_docs_reference_existing_assets_and_no_stale_images():
    failures: list[str] = []
    referenced: set[str] = set()
    for path in TUTORIAL_DOC_FILES:
        if path.name == "authoring-guide.md":
            continue
        relative = path.relative_to(REPO_ROOT)
        text = path.read_text(encoding="utf-8")
        for asset_name in _ASSET_NAME_RE.findall(text):
            referenced.add(asset_name)
            if not (DAG_ASSETS / asset_name).is_file():
                failures.append(
                    f"{relative}: referenced tutorial asset is missing: {asset_name}"
                )
    assert not failures, "\n".join(failures)

    expected_images = {
        path.name
        for path in DAG_ASSETS.iterdir()
        if path.is_file()
        and (
            path.name.startswith("workbench-")
            or path.name.startswith("chart-step-")
            or path.name.startswith("report-preview-step-")
        )
    }
    assert expected_images
    missing_references = sorted(expected_images - referenced)
    assert not missing_references, (
        "Tutorial images are not referenced in docs: " + ", ".join(missing_references)
    )
    assert (APPENDIX_ROOT / "README.md").is_file()
    assert (DAG_ASSETS / "dag-step-01-baseline.svg").is_file()


def test_tutorial_verification_commands_and_ci_gates_are_documented():
    contributing = (DOCS_ROOT / "contributing.md").read_text(encoding="utf-8")
    authoring = (TUTORIAL_DOC_PATH / "authoring-guide.md").read_text(encoding="utf-8")
    tutorials_index = (TUTORIAL_DOC_PATH / "index.md").read_text(encoding="utf-8")
    tutorial_readme = (TUTORIAL_ROOT / "README.md").read_text(encoding="utf-8")
    appendix_readme = (APPENDIX_ROOT / "README.md").read_text(encoding="utf-8")
    for text in (
        contributing,
        authoring,
        tutorials_index,
        tutorial_readme,
        appendix_readme,
    ):
        assert "uv run pytest tests/tutorials" in text

    docs_text = "\n".join((contributing, authoring, tutorials_index, tutorial_readme))
    for token in (
        "SKRISK_REQUIRE_PLOT",
        "SKRISK_REQUIRE_EXCEL",
        "SKRISK_REQUIRE_PARQUET",
        "SKRISK_REQUIRE_EXECUTE",
        "SKRISK_REQUIRE_QUARTO",
        "SKRISK_REQUIRE_TYPST",
        "SKRISK_REQUIRE_UI",
        "tests/ui/test_ui_tutorial_walkthrough.py",
        "tests/e2e/test_riverbend_tutorial_e2e.py",
        "tests/tutorials/test_tutorial_reporting.py",
        "tests/tutorials/test_optional_extras.py",
    ):
        assert token in docs_text, token

    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(
        encoding="utf-8"
    )
    for token in (
        "tests/tutorials",
        "scripts/generate_tutorial_dags.py --check",
        "scripts/generate_tutorial_artifacts.py --check",
        "tests/ui/test_ui_tutorial_walkthrough.py",
        "tests/e2e/test_riverbend_tutorial_e2e.py",
        "tests/tutorials/test_tutorial_reporting.py",
        "tests/tutorials/test_optional_extras.py",
        "SKRISK_REQUIRE_PLOT",
        "SKRISK_REQUIRE_EXCEL",
        "SKRISK_REQUIRE_PARQUET",
        "SKRISK_REQUIRE_EXECUTE",
        "SKRISK_REQUIRE_QUARTO",
        "SKRISK_REQUIRE_TYPST",
        "SKRISK_REQUIRE_UI",
    ):
        assert token in workflow, token
    workflow_config = yaml.safe_load(workflow)
    triggers = workflow_config.get("on") or workflow_config.get(True) or {}
    assert "release" in triggers
    assert "workflow_dispatch" in triggers
    needs = set(workflow_config["jobs"]["ci-success"]["needs"])
    assert {
        "lint",
        "test",
        "tutorials",
        "tutorial-optional",
        "build",
        "docs",
        "report",
        "ui",
        "e2e",
    } <= needs
