"""Browser end-to-end test for the chapter 15 Riverbend Workbench walkthrough."""

from __future__ import annotations

import json
import os
import shutil
import time
import zipfile
from pathlib import Path

import pytest
from skrisk import load_model, verify_reproducibility_package

pytest.importorskip("nicegui")
pytest.importorskip("selenium")

from selenium.common.exceptions import ElementClickInterceptedException  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.keys import Keys  # noqa: E402

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.nicegui_main_file("tests/ui/main.py"),
]

REPO_ROOT = Path(__file__).resolve().parents[2]
TUTORIAL_ROOT = REPO_ROOT / "examples" / "tutorials" / "coffee_cart"
FINAL_MODEL = REPO_ROOT / "examples" / "models" / "riverbend_coffee.yaml"
BRAND_FILE = TUTORIAL_ROOT / "branding" / "riverbend-brand.yml"
DEMAND_FIXTURE = TUTORIAL_ROOT / "data" / "riverbend_demand_train_2024.csv"
MODEL_HASH = "1aa852e4b760c674c6320c34560553edf9b9faa8a3eff9cda6c2e804ead91ba7"


def _wait_until(screen, predicate, *, timeout: float = 60.0, label: str = "") -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if predicate():
                return
        except Exception:  # noqa: BLE001 - retry stale DOM during live updates
            pass
        time.sleep(0.1)
    raise AssertionError(f"Timed out waiting for UI condition: {label}")


def _click(screen, element) -> None:
    screen.selenium.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
        element,
    )
    screen.wait(0.15)
    try:
        element.click()
    except ElementClickInterceptedException:
        screen.selenium.execute_script("arguments[0].click();", element)


def _button(screen, text: str, *, exact: bool = False):
    if exact:
        xpath = f".//button[normalize-space(.)={text!r}]"
    else:
        xpath = f".//button[contains(normalize-space(.), {text!r})]"
    return screen.selenium.find_element(By.XPATH, xpath)


def _button_with_all(screen, *parts: str):
    xpath = (
        ".//button["
        + " and ".join(f"contains(normalize-space(.), {part!r})" for part in parts)
        + "]"
    )
    return screen.selenium.find_element(By.XPATH, xpath)


def _button_in_card(screen, heading: str, button_text: str):
    heading_xpath = (
        f"normalize-space(.)={heading!r} and not(.//*[normalize-space(.)={heading!r}])"
    )
    heading_element = screen.selenium.find_element(By.XPATH, f"//*[{heading_xpath}]")
    card = heading_element.find_element(
        By.XPATH,
        "./ancestor::div[contains(concat(' ', normalize-space(@class), ' '), "
        "' skrisk-card ')][1]",
    )
    return card.find_element(
        By.XPATH,
        f".//button[contains(normalize-space(.), {button_text!r})]",
    )


def _nav(screen, label: str) -> None:
    element = screen.selenium.find_element(
        By.XPATH,
        "//div[contains(@class,'q-drawer')]//button["
        f"contains(normalize-space(.), {label!r})]",
    )
    _click(screen, element)


def _input_by_label(screen, label: str):
    for element in screen.selenium.find_elements(By.CSS_SELECTOR, "input, textarea"):
        try:
            classes = element.get_attribute("class") or ""
            if "q-select__focus-target" in classes:
                continue
            field = element.find_element(
                By.XPATH,
                "./ancestor::div[contains(@class, 'q-field')][1]",
            )
            labels = field.find_elements(By.CSS_SELECTOR, ".q-field__label")
            label_text = " ".join((item.text or "") for item in labels).strip()
            if label in label_text or (not labels and label in (field.text or "")):
                return element
        except Exception:  # noqa: BLE001
            continue
    raise AssertionError(f"Field labelled {label!r} not found")


def _fill(screen, label: str, value: str, *, blur: bool = True) -> None:
    element = _input_by_label(screen, label)
    _click(screen, element)
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.BACKSPACE)
    if value:
        element.send_keys(value)
    if blur:
        element.send_keys(Keys.TAB)
    screen.wait(0.2)


def _select_option(screen, label: str, option_text: str) -> None:
    for select in screen.selenium.find_elements(By.CSS_SELECTOR, ".q-select"):
        try:
            if label not in (select.text or ""):
                continue
            _click(screen, select)
            screen.wait(0.3)
            for option in screen.selenium.find_elements(
                By.CSS_SELECTOR, ".q-menu .q-item"
            ):
                if option.is_displayed() and option_text in (option.text or ""):
                    _click(screen, option)
                    screen.wait(0.4)
                    return
            screen.selenium.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        except Exception:  # noqa: BLE001
            continue
    raise AssertionError(f"Select {label!r} -> {option_text!r} not found")


def _scenario_chart_ready(screen) -> bool:
    return bool(
        screen.selenium.execute_script(
            """
            const heading = Array.from(document.querySelectorAll('*')).find(
                (el) => el.children.length === 0
                    && (el.textContent || '').trim() === 'Scenario comparison'
            );
            if (!heading) return false;
            const card = heading.closest('.skrisk-card') || heading.closest('.q-card');
            if (!card) return false;
            return Array.from(card.querySelectorAll('.nicegui-echart')).some((chart) => {
                const rendered = chart.querySelector('canvas, svg');
                const bounds = chart.getBoundingClientRect();
                return Boolean(rendered) && bounds.width > 0 && bounds.height > 0;
            });
            """
        )
    )


def _scroll_to(screen, text: str, offset: int = -40) -> None:
    ok = screen.selenium.execute_script(
        """
        const wanted = arguments[0];
        const nodes = [...document.querySelectorAll('*')].filter(
            el => el.children.length === 0
                && (el.textContent || '').trim() === wanted
        );
        if (!nodes.length) return false;
        const top = window.scrollY
            + nodes[0].getBoundingClientRect().top + arguments[1];
        window.scrollTo(0, Math.max(0, top));
        return true;
        """,
        text,
        offset,
    )
    assert ok, text
    screen.wait(0.5)


def _click_id(screen, element_id: str) -> None:
    _click(screen, screen.selenium.find_element(By.ID, element_id))


def _missing_control_names(screen) -> list[str]:
    return screen.selenium.execute_script(
        """
        const controls = Array.from(
            document.querySelectorAll('input, select, textarea')
        ).filter((el) => el.type !== 'hidden' && el.offsetParent !== null);
        return controls.filter((el) => {
            const aria = el.getAttribute('aria-label')
                || el.getAttribute('aria-labelledby');
            const id = el.getAttribute('id');
            const associated = id && document.querySelector(`label[for="${id}"]`);
            const field = el.closest('.q-field, .q-checkbox, .q-select');
            const fieldText = field ? (field.innerText || '').trim() : '';
            const placeholder = (el.getAttribute('placeholder') || '').trim();
            return !aria && !associated && !fieldText && !placeholder;
        }).map((el) => el.outerHTML.slice(0, 160));
        """
    )


@pytest.mark.e2e
def test_riverbend_tutorial_workbench_e2e(screen, tmp_path, monkeypatch):
    workspace = tmp_path / "workspace"
    (workspace / "examples" / "models").mkdir(parents=True)
    (workspace / "examples" / "tutorials" / "coffee_cart" / "branding").mkdir(
        parents=True
    )
    (workspace / "examples" / "tutorials" / "coffee_cart" / "data").mkdir(parents=True)
    shutil.copyfile(
        FINAL_MODEL,
        workspace / "examples" / "models" / "riverbend_coffee.yaml",
    )
    shutil.copyfile(
        BRAND_FILE,
        workspace
        / "examples"
        / "tutorials"
        / "coffee_cart"
        / "branding"
        / "riverbend-brand.yml",
    )
    shutil.copyfile(
        DEMAND_FIXTURE,
        workspace
        / "examples"
        / "tutorials"
        / "coffee_cart"
        / "data"
        / "riverbend_demand_train_2024.csv",
    )
    monkeypatch.setenv("SKRISK_UI_WORKSPACE", str(workspace))
    screen.selenium.set_window_size(1600, 1100)

    # Home, shell accessibility and local-first security footer.
    screen.open("/")
    _wait_until(screen, lambda: screen._shows("Monte Carlo workbench"), label="home")
    assert screen._shows("Open model") and screen._shows("Open export")
    assert screen._shows("server binds to 127.0.0.1 by default")
    assert screen.selenium.execute_script(
        """
        const link = document.querySelector('.skrisk-skip-link');
        const main = document.getElementById('main-content');
        if (!link || !main) return false;
        if (link.getAttribute('href') !== '#main-content') return false;
        const styleText = Array.from(document.querySelectorAll('style'))
            .map((node) => node.textContent || '').join('\\n');
        if (!styleText.includes(':focus-visible')
            || !styleText.includes('prefers-reduced-motion')) return false;
        link.focus();
        return document.activeElement === link
            && Boolean(document.querySelector(
                'button[aria-label="Toggle dark mode"]'
            ));
        """
    )

    # Model workspace, template gallery, metadata/settings/scenarios.
    screen.open("/model")
    _wait_until(screen, lambda: screen._shows("Model workspace"), label="model page")
    for expected in (
        "Reference templates",
        "Starter model",
        "Riverbend Coffee: second cart and festival contract",
        "Upload sample data (.csv/.tsv/.xlsx)",
        "Correlation matrix editor",
    ):
        assert screen._shows(expected), expected
    assert _missing_control_names(screen) == []
    _click(
        screen,
        _button_in_card(
            screen,
            "Riverbend Coffee: second cart and festival contract",
            "Open project",
        ),
    )
    _wait_until(
        screen,
        lambda: (
            (workspace / "projects" / "riverbend_coffee.yaml").is_file()
            and screen._shows("Opened template project projects/riverbend_coffee.yaml")
        ),
        label="template project open",
    )
    _wait_until(screen, lambda: screen._shows("Valid model"), label="valid model")
    assert screen._shows(f"Model hash: {MODEL_HASH}")
    assert screen._shows("31 nodes")
    assert screen._shows(
        "Outputs: lost_sales_cups, spoilage_cups, is_profitable, monthly_profit, total_profit"
    )
    project_rel = "projects/riverbend_coffee.yaml"
    project_path = workspace / project_rel
    assert (
        _input_by_label(screen, "Organization").get_attribute("value")
        == "scikit-risk tutorials"
    )
    assert "total_profit=USD" in _input_by_label(
        screen, "Units (one node=unit per line)"
    ).get_attribute("value")
    assert (
        _input_by_label(
            screen, "Default seed (integer or quoted string)"
        ).get_attribute("value")
        == "42"
    )
    assert (
        _input_by_label(screen, "Default simulations").get_attribute("value") == "4096"
    )
    _wait_until(
        screen,
        lambda: screen._shows(
            "festival_low_quote · weight 1 — Aggressive low festival quote"
        ),
        label="scenario list",
    )
    label = screen.selenium.find_element(
        By.XPATH,
        "//*[contains(normalize-space(.), 'festival_low_quote · weight') "
        "and not(.//*[contains(normalize-space(.), 'festival_low_quote · weight')])]",
    )
    edit_button = label.find_element(
        By.XPATH,
        "./ancestor::div[.//button[contains(normalize-space(.), 'Edit')]][1]"
        "//button[contains(normalize-space(.), 'Edit')]",
    )
    _click(screen, edit_button)
    _wait_until(
        screen,
        lambda: screen._shows("Editing scenario: festival_low_quote"),
        label="scenario edit",
    )
    assert (
        _input_by_label(screen, "Scenario name").get_attribute("value")
        == "festival_low_quote"
    )
    assert "3800" in _input_by_label(
        screen, "Input overrides (JSON/YAML mapping)"
    ).get_attribute("value")

    # DAG preview, formula variable picker/error, distribution preview.
    _wait_until(
        screen,
        lambda: screen._shows("31 nodes · 35 edges · 0 error(s) · 0 warning(s)"),
        label="DAG summary",
    )
    assert screen.selenium.execute_script(
        """
        const nodes = document.querySelectorAll(
            '.skrisk-dag-node[role="button"][tabindex="0"]'
        );
        return nodes.length >= 31
            && Array.from(nodes).some((node) =>
                (node.getAttribute('aria-label') || '').includes('total_profit')
            );
        """
    )
    _click(screen, _button_with_all(screen, "total_profit", "output"))
    _wait_until(
        screen,
        lambda: screen._shows("Editing node: total_profit"),
        label="select total_profit",
    )
    assert (
        _input_by_label(screen, "Expression").get_attribute("value")
        == "cart_operating_profit + festival_profit"
    )
    assert screen._shows("Variable picker (click to insert)")
    assert screen.selenium.find_elements(
        By.XPATH, "//button[normalize-space(.)='open_days']"
    )
    _fill(
        screen,
        "Expression",
        "cart_operating_profit + festival_profit + missing_node",
        blur=False,
    )
    heading = screen.selenium.find_element(
        By.XPATH, "//*[normalize-space(.)='Node editor']"
    )
    _click(screen, heading)
    _wait_until(
        screen,
        lambda: screen._shows("Formula error [unknown_variable]"),
        label="formula error",
    )
    _click(screen, _button(screen, "Discard changes"))
    _wait_until(screen, lambda: screen._shows("Changes discarded"), label="discard")
    _wait_until(screen, lambda: screen._shows("Valid model"), label="valid again")
    assert project_path.is_file()

    _click(screen, _button_with_all(screen, "daily_demand_base", "distribution"))
    _wait_until(
        screen,
        lambda: screen._shows("Editing node: daily_demand_base"),
        label="select distribution",
    )
    _wait_until(
        screen,
        lambda: screen._shows("Valid normal distribution"),
        label="distribution preview",
    )
    assert screen._shows("Distribution picker preview (PDF / PMF and CDF)")
    assert (
        _input_by_label(screen, "Lower truncation (optional)").get_attribute("value")
        == "25.0"
    )
    assert (
        _input_by_label(screen, "Upper truncation (optional)").get_attribute("value")
        == "95.0"
    )

    # Fitting wizard upload/ranking and correlation editor heatmap.
    _scroll_to(screen, "Fitting wizard", -30)
    upload_input = screen.selenium.find_element(
        By.CSS_SELECTOR, "input[type='file'][accept*='.csv']"
    )
    upload_input.send_keys(
        str(
            workspace
            / "examples"
            / "tutorials"
            / "coffee_cart"
            / "data"
            / "riverbend_demand_train_2024.csv"
        )
    )
    _wait_until(
        screen,
        lambda: screen._shows("Uploaded riverbend_demand_train_2024.csv"),
        timeout=60,
        label="fit upload",
    )
    assert screen._shows("313 rows")
    _fill(screen, "Column (optional)", "normalized_cups")
    _click(screen, _button(screen, "Run fit"))
    _wait_until(
        screen,
        lambda: screen._shows("Best fit: normal"),
        timeout=90,
        label="fit result",
    )
    assert screen._shows("Fitted 5 candidate(s) to 313 observations")
    assert screen._shows("Use normal fit")
    _scroll_to(screen, "Correlation matrix editor", -30)
    _wait_until(
        screen,
        lambda: screen._shows("Valid correlation matrix · min eigenvalue"),
        label="correlation validation",
    )
    assert screen._shows("Iman-Conover")
    assert screen._shows("Target Spearman correlation matrix")

    # Workspace confinement error on model path.
    _fill(screen, "Model path", "../outside.yaml")
    _click(screen, _button(screen, "Open model"))
    _wait_until(
        screen,
        lambda: screen._shows("'..' traversal components are not allowed"),
        label="path confinement",
    )
    assert not (workspace.parent / "outside.yaml").exists()

    # Run page: prefill, workers/chunk, checksum parity with Python.
    _nav(screen, "Run")
    _wait_until(screen, lambda: screen._shows("Run simulation"), label="run page")
    assert _input_by_label(screen, "Model path").get_attribute("value") == project_rel
    assert _input_by_label(screen, "Seed").get_attribute("value") in {"42", "42.0"}
    assert _input_by_label(screen, "Simulations").get_attribute("value") in {
        "4096",
        "4096.0",
    }
    assert screen.selenium.execute_script(
        "return Boolean(document.querySelector('[aria-live=\"polite\"]'));"
    )
    run_rel = "runs/ui-tutorial-final"
    _fill(screen, "Output directory", run_rel)
    _fill(screen, "Simulations", "128")
    _fill(screen, "Chunk size", "32")
    _fill(screen, "Workers", "2")
    _click(screen, _button(screen, "Run simulation"))
    _wait_until(
        screen,
        lambda: (
            (workspace / run_rel / "manifest.json").is_file()
            and screen._shows("Result checksum")
        ),
        timeout=120,
        label="run complete",
    )
    model = load_model(project_path)
    assert model.model_hash == MODEL_HASH
    expected_checksum = model.run(
        seed=42,
        nsim=128,
        sampling="latin_hypercube",
        chunk_size=32,
        workers=2,
    ).result_checksum
    _wait_until(
        screen,
        lambda: screen._shows(expected_checksum),
        timeout=60,
        label="run checksum",
    )
    manifest = json.loads(
        (workspace / run_rel / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["model_hash"] == MODEL_HASH
    assert manifest["seed"] == 42
    assert manifest["nsim"] == 128
    assert manifest["sampling_method"] == "latin_hypercube"
    assert manifest["chunking"]["workers"] == 2
    assert manifest["chunking"]["effective_workers"] == 2
    assert manifest["result_checksum"] == expected_checksum
    for filename in (
        "manifest.json",
        "results.json",
        "summary.csv",
        "samples.csv",
        "all_samples.csv",
    ):
        assert (workspace / run_rel / filename).is_file(), filename

    # Results dashboard: controls, charts/tables, downloads/export, scenarios.
    _click(screen, _button(screen, "Open results dashboard"))
    _wait_until(
        screen,
        lambda: screen._shows("Results dashboard"),
        timeout=60,
        label="results page",
    )
    _wait_until(
        screen,
        lambda: screen._shows("Summary statistics with uncertainty diagnostics"),
        timeout=120,
        label="dashboard load",
    )
    assert _missing_control_names(screen) == []
    assert screen.selenium.execute_script(
        "return Array.from(document.querySelectorAll('[aria-live=\"polite\"]'))"
        ".some((el) => (el.textContent || '').includes('Dashboard'));"
    )
    _select_option(screen, "Output", "total_profit")
    _select_option(screen, "Distribution chart", "Exceedance (CCDF)")
    _fill(screen, "Exceedance threshold (optional)", "2000")
    _wait_until(
        screen,
        lambda: screen._shows("exceedance chart for total_profit"),
        timeout=120,
        label="exceedance chart",
    )
    _fill(screen, "Stoplight thresholds (comma-separated, optional)", "0, 2000")
    _wait_until(
        screen,
        lambda: screen._shows("Stoplight thresholds: 0, 2000"),
        timeout=120,
        label="stoplight thresholds",
    )
    _scroll_to(screen, "Dashboard controls", -60)
    _click(screen, _button(screen, "Export dashboard CSV/PNG"))
    _wait_until(
        screen,
        lambda: screen._shows("Exported 6 dashboard files"),
        timeout=120,
        label="dashboard export",
    )
    exported_files = {
        path.name for path in (workspace / run_rel / "dashboard-export").iterdir()
    }
    assert {
        "dashboard-summary.csv",
        "dashboard-risk-metrics.csv",
        "dashboard-stoplight.csv",
        "dashboard-sensitivity.csv",
        "dashboard-tornado.csv",
        "dashboard-exceedance-total_profit.png",
    } <= exported_files
    _scroll_to(screen, "Scenario comparison", -70)
    _click(screen, _button(screen, "Run scenario comparison"))
    _wait_until(
        screen,
        lambda: screen._shows("Compared 5 scenario(s)."),
        timeout=120,
        label="scenario comparison",
    )
    _wait_until(
        screen,
        lambda: _scenario_chart_ready(screen),
        timeout=120,
        label="scenario comparison chart",
    )

    # Report export dialog: branded fields, missing-Quarto error, links/ready.
    _scroll_to(screen, "Dashboard controls", -60)
    _click(screen, _button(screen, "Export report"))
    _wait_until(
        screen,
        lambda: screen._shows("Export Quarto report"),
        timeout=60,
        label="report dialog",
    )
    assert screen._shows("Source model:")
    assert screen._shows("nsim 128")
    assert screen.selenium.execute_script(
        "return Boolean(document.querySelector("
        "'#report-progress-status[aria-live=\"polite\"]'));"
    )
    report_rel = "exports/e2e-tutorial-report"
    _fill(screen, "Report output directory", report_rel)
    _fill(
        screen,
        "Brand YAML file (optional, workspace-relative)",
        "examples/tutorials/coffee_cart/branding/riverbend-brand.yml",
    )
    _fill(screen, "Quarto executable (optional)", "missing-quarto-cli")
    _click_id(screen, "report-render")
    _wait_until(
        screen,
        lambda: screen._shows("Report export failed"),
        timeout=90,
        label="report error",
    )
    assert screen._shows("quarto") or screen._shows("Quarto")
    assert not (workspace / report_rel).exists()
    if shutil.which("quarto") is None:
        if os.environ.get("SKRISK_REQUIRE_QUARTO") == "1":
            pytest.fail("Quarto CLI is required for the report export E2E flow.")
        pytest.skip(
            "Quarto CLI is not installed; report success/links phase runs in "
            "the CI e2e job that installs Quarto and Typst."
        )
    _fill(screen, "Quarto executable (optional)", "")
    _click_id(screen, "report-render")
    _wait_until(
        screen,
        lambda: (
            (workspace / report_rel / "report.html").is_file()
            and (workspace / report_rel / "report.json").is_file()
            and screen._shows("Report ready")
        ),
        timeout=240,
        label="report ready",
    )
    assert (
        (workspace / report_rel / "report.html")
        .read_text(encoding="utf-8")
        .lstrip()
        .lower()
        .startswith("<!doctype html")
    )
    assert screen._shows("report.html")
    assert screen._shows("report.json")
    close_buttons = screen.selenium.find_elements(
        By.XPATH, "//button[contains(normalize-space(.), 'Close')]"
    )
    for close in close_buttons:
        if close.is_displayed():
            _click(screen, close)
            break
    screen.wait(0.4)

    # Export page: reproducibility package + workspace confinement.
    _nav(screen, "Export")
    _wait_until(
        screen,
        lambda: screen._shows("Export reproducibility package"),
        label="export page",
    )
    assert _missing_control_names(screen) == []
    _fill(screen, "Model path", "examples/models/riverbend_coffee.yaml")
    archive_rel = "exports/e2e-tutorial-package.zip"
    _fill(screen, "Archive path", archive_rel)
    _click(screen, _button(screen, "Export package"))
    _wait_until(
        screen,
        lambda: (
            (workspace / archive_rel).is_file()
            and screen._shows("Exported e2e-tutorial-package.zip")
        ),
        timeout=120,
        label="package export",
    )
    assert screen._shows("31 files · format zip")
    archive = workspace / archive_rel
    verification = verify_reproducibility_package(archive)
    assert verification["valid"] is True
    assert verification["errors"] == []
    with zipfile.ZipFile(archive) as package:
        package_manifest = json.loads(
            package.read("package-manifest.json").decode("utf-8")
        )
    assert package_manifest["model"]["hash"] == MODEL_HASH

    _fill(screen, "Archive path", "../outside-e2e.zip")
    _click(screen, _button(screen, "Export package"))
    _wait_until(
        screen,
        lambda: screen._shows("'..' traversal components are not allowed"),
        label="export path confinement",
    )
    assert not (workspace.parent / "outside-e2e.zip").exists()

    # Saved-run reopen without rerun and Home session summary.
    _nav(screen, "Results")
    _wait_until(
        screen,
        lambda: screen._shows("Results dashboard"),
        timeout=60,
        label="results again",
    )
    manifest_mtime = (workspace / run_rel / "manifest.json").stat().st_mtime_ns
    _fill(screen, "Run directory (workspace-relative)", run_rel)
    _click(screen, _button(screen, "Open saved run"))
    _wait_until(
        screen,
        lambda: screen._shows(f"Opened saved run: {run_rel}"),
        timeout=60,
        label="saved run reopen",
    )
    _wait_until(
        screen,
        lambda: screen._shows("Summary statistics with uncertainty diagnostics"),
        timeout=120,
        label="reopened dashboard",
    )
    assert (workspace / run_rel / "manifest.json").stat().st_mtime_ns == manifest_mtime
    _wait_until(
        screen,
        lambda: screen._shows(expected_checksum),
        timeout=60,
        label="reopened checksum",
    )
    _nav(screen, "Home")
    _wait_until(
        screen,
        lambda: screen._shows("Monte Carlo workbench"),
        timeout=60,
        label="home after run",
    )
    assert screen._shows("Riverbend Coffee: second cart and festival contract")
    assert screen._shows(expected_checksum)
