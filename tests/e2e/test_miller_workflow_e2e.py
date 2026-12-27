"""Browser end-to-end tests for the complete Miller UI workflow and accessibility."""

from __future__ import annotations

import os
import shutil
import time

import pytest

pytest.importorskip("nicegui")
pytest.importorskip("selenium")

from nicegui.testing import Screen  # noqa: E402
from selenium.common.exceptions import ElementClickInterceptedException  # noqa: E402
from selenium.webdriver.common.by import By  # noqa: E402
from selenium.webdriver.common.keys import Keys  # noqa: E402

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.nicegui_main_file("tests/ui/main.py"),
]


def _wait_until(screen: Screen, predicate, *, timeout: float = 30.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if predicate():
                return
        except Exception:  # noqa: BLE001 - retry stale DOM during live updates
            pass
        time.sleep(0.1)
    raise AssertionError("Timed out waiting for UI condition")


def _button(screen: Screen, text: str, *, root=None):
    scope = root or screen.selenium
    return scope.find_element(
        By.XPATH,
        f".//button[contains(normalize-space(.), {text!r})]",
    )


def _button_in_card(screen: Screen, heading: str, button_text: str):
    heading_xpath = (
        f"normalize-space(.)={heading!r} and not(.//*[normalize-space(.)={heading!r}])"
    )
    heading_element = screen.selenium.find_element(
        By.XPATH,
        f"//*[{heading_xpath}]",
    )
    card = heading_element.find_element(
        By.XPATH,
        "./ancestor::div[contains(concat(' ', normalize-space(@class), ' '), "
        "' skrisk-card ')][1]",
    )
    return _button(screen, button_text, root=card)


def _input_by_label(screen: Screen, label_text: str):
    for element in screen.selenium.find_elements(By.CSS_SELECTOR, "input, textarea"):
        try:
            field = element.find_element(
                By.XPATH,
                "./ancestor::div[contains(@class, 'q-field')][1]",
            )
            if label_text in (field.text or ""):
                return element
        except Exception:  # noqa: BLE001
            continue
    raise AssertionError(f"Field labelled {label_text!r} not found")


def _click_element(screen: Screen, element) -> None:
    screen.selenium.execute_script(
        "arguments[0].scrollIntoView({block: 'center', inline: 'center'});",
        element,
    )
    screen.wait(0.15)
    try:
        element.click()
    except ElementClickInterceptedException:
        screen.selenium.execute_script("arguments[0].click();", element)


def _fill_input(screen: Screen, label_text: str, value: str) -> None:
    element = _input_by_label(screen, label_text)
    _click_element(screen, element)
    element.send_keys(Keys.CONTROL, "a")
    element.send_keys(Keys.BACKSPACE)
    element.send_keys(value)


def _click_id(screen: Screen, element_id: str) -> None:
    _click_element(screen, screen.selenium.find_element(By.ID, element_id))


def test_complete_miller_workflow_and_report_export(
    screen: Screen, tmp_path, monkeypatch
):
    workspace = tmp_path / "workspace"
    monkeypatch.setenv("SKRISK_UI_WORKSPACE", str(workspace))
    screen.open("/model")
    _wait_until(screen, lambda: screen._shows("Template gallery"))
    _click_element(
        screen,
        _button_in_card(screen, "Miller Contract Bidding Model", "Open project"),
    )
    _wait_until(
        screen,
        lambda: (
            (workspace / "projects" / "miller.yaml").is_file()
            and screen._shows("Opened template project projects/miller.yaml")
        ),
    )

    screen.open("/run")
    _wait_until(screen, lambda: screen._shows("Run simulation"))
    screen.should_contain_input("projects/miller.yaml")
    _click_element(screen, _button(screen, "Run simulation"))
    _wait_until(
        screen,
        lambda: (
            (workspace / "runs" / "ui-run" / "manifest.json").is_file()
            and screen._shows("Result checksum")
        ),
        timeout=60.0,
    )
    _click_element(screen, _button(screen, "Open results dashboard"))
    _wait_until(
        screen,
        lambda: (
            screen._shows("Summary statistics with uncertainty diagnostics")
            and screen._shows("Risk metrics and stoplight")
        ),
        timeout=60.0,
    )

    _click_element(screen, _button(screen, "Export report"))
    _wait_until(screen, lambda: screen._shows("Export Quarto report"))
    report_dir = "exports/e2e-miller-report"
    _fill_input(screen, "Report output directory", report_dir)
    _fill_input(screen, "Quarto executable (optional)", "missing-quarto-cli")
    _click_id(screen, "report-render")
    _wait_until(screen, lambda: screen._shows("Report export failed"))
    assert screen._shows("quarto") or screen._shows("Quarto")
    assert not (workspace / report_dir).exists()

    if shutil.which("quarto") is None:
        if os.environ.get("SKRISK_REQUIRE_QUARTO") == "1":
            pytest.fail("Quarto CLI is required for the report export E2E flow.")
        pytest.skip(
            "Quarto CLI is not installed; the export success phase runs in the "
            "CI e2e job that installs Quarto and Typst."
        )
    _fill_input(screen, "Quarto executable (optional)", "")
    _click_id(screen, "report-format-pdf")
    _click_id(screen, "report-format-docx")
    _click_id(screen, "report-render")
    _wait_until(
        screen,
        lambda: (
            (workspace / report_dir / "report.html").is_file()
            and (workspace / report_dir / "report.pdf").is_file()
            and (workspace / report_dir / "report.docx").is_file()
            and screen._shows("Report ready")
        ),
        timeout=180.0,
    )
    report_path = workspace / report_dir
    assert (
        (report_path / "report.html")
        .read_text(encoding="utf-8")
        .lstrip()
        .lower()
        .startswith("<!doctype html")
    )
    assert (report_path / "report.pdf").read_bytes().startswith(b"%PDF")
    assert (report_path / "report.docx").read_bytes().startswith(b"PK")
    assert screen._shows("report.html")
    assert screen._shows("report.pdf")
    assert screen._shows("report.docx")
    assert screen._shows("report.json")


def test_accessibility_labels_keyboard_focus_and_contrast(
    screen: Screen, tmp_path, monkeypatch
):
    workspace = tmp_path / "workspace"
    monkeypatch.setenv("SKRISK_UI_WORKSPACE", str(workspace))
    screen.open("/model")
    _wait_until(screen, lambda: screen._shows("Model workspace"))
    for expected in (
        "Model settings",
        "Default seed (integer or quoted string)",
        "Default simulations",
        "Default sampler",
        "Scenario editor",
        "Organization",
        "Prepared for",
        "Units (one node=unit per line)",
    ):
        assert screen._shows(expected), expected

    assert screen.selenium.execute_script(
        """
        const link = document.querySelector('.skrisk-skip-link');
        const main = document.getElementById('main-content');
        if (!link || !main) return false;
        if (link.getAttribute('href') !== '#main-content') return false;
        link.focus();
        return document.activeElement === link;
        """
    )
    assert screen.selenium.execute_script(
        """
        const styleText = Array.from(document.querySelectorAll('style'))
            .map((node) => node.textContent || '').join('\\n');
        return styleText.includes(':focus-visible') &&
            styleText.includes('prefers-reduced-motion') &&
            styleText.includes('skrisk-skip-link');
        """
    )
    assert screen.selenium.execute_script(
        """
        const toggle = document.querySelector('button[aria-label="Toggle dark mode"]');
        return Boolean(toggle);
        """
    )
    brand_ok = screen.selenium.execute_script(
        """
        const rootStyle = getComputedStyle(document.documentElement);
        const header = document.querySelector('.skrisk-header');
        const logo = document.querySelector('.skrisk-logo img');
        if (!header || !logo) return false;
        const headerStyle = getComputedStyle(header);
        const logoStyle = getComputedStyle(logo);
        const rect = logo.getBoundingClientRect();
        const naturalRatio = logo.naturalWidth / logo.naturalHeight;
        const renderedRatio = rect.width / rect.height;
        return rootStyle.getPropertyValue('--skrisk-primary').trim().toLowerCase()
                === '#ef3332'
            && rootStyle.getPropertyValue('--skrisk-secondary').trim().toLowerCase()
                === '#fe9506'
            && rootStyle.getPropertyValue('--skrisk-accent').trim().toLowerCase()
                === '#05071e'
            && headerStyle.backgroundColor === 'rgb(5, 7, 30)'
            && logo.alt === 'scikit-risk logo'
            && logo.naturalWidth > 0
            && logoStyle.objectFit === 'contain'
            && Math.abs(renderedRatio - naturalRatio) < 0.05;
        """
    )
    assert brand_ok
    contrast_ok = screen.selenium.execute_script(
        """
        function channels(color) {
            const canvas = document.createElement('canvas');
            canvas.width = 1;
            canvas.height = 1;
            const context = canvas.getContext('2d');
            context.fillStyle = '#000000';
            context.fillRect(0, 0, 1, 1);
            context.fillStyle = color;
            context.fillRect(0, 0, 1, 1);
            return Array.from(context.getImageData(0, 0, 1, 1).data.slice(0, 3));
        }
        function luminance(color) {
            const values = channels(color).map((v) => {
                const c = Number(v) / 255;
                return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
            });
            return 0.2126 * values[0] + 0.7152 * values[1] + 0.0722 * values[2];
        }
        function contrast(foreground, background) {
            const a = luminance(foreground);
            const b = luminance(background);
            return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
        }
        const footer = document.querySelector('.q-footer');
        const footerLabel = Array.from(document.querySelectorAll('.q-footer *'))
            .find((el) => el.children.length === 0
                && (el.textContent || '').includes('Local-first workbench'));
        const footerRatio = footer && footerLabel
            ? contrast(getComputedStyle(footerLabel).color,
                       getComputedStyle(footer).backgroundColor)
            : 0;
        const card = document.querySelector('.skrisk-card');
        const muted = card && card.querySelector('.text-slate-500');
        const cardRatio = muted
            ? contrast(getComputedStyle(muted).color,
                       getComputedStyle(card).backgroundColor)
            : 0;
        return footerRatio >= 4.5 && cardRatio >= 4.5;
        """
    )
    assert contrast_ok

    screen.selenium.execute_script(
        "if (document.activeElement) document.activeElement.blur();"
    )
    body = screen.selenium.find_element(By.TAG_NAME, "body")
    body.send_keys(Keys.TAB)
    first_focus = screen.selenium.execute_script(
        "return {tag: document.activeElement.tagName, "
        "text: (document.activeElement.innerText || '').trim(), "
        "aria: document.activeElement.getAttribute('aria-label') || ''};"
    )
    assert first_focus["tag"] != "BODY"
    assert first_focus["text"] or first_focus["aria"]
    body.send_keys(Keys.TAB)
    second_focus = screen.selenium.execute_script(
        "return {tag: document.activeElement.tagName, "
        "text: (document.activeElement.innerText || '').trim(), "
        "aria: document.activeElement.getAttribute('aria-label') || ''};"
    )
    assert second_focus["tag"] != "BODY"
    assert second_focus["text"] or second_focus["aria"]
    assert screen.selenium.execute_script(
        "return Boolean(document.activeElement && document.activeElement.matches("
        "'button, a, input, select, textarea, [tabindex]'));"
    )

    missing_names = screen.selenium.execute_script(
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
    assert missing_names == []


def test_authoring_parity_controls_e2e(screen: Screen, tmp_path, monkeypatch):
    from skrisk import load_model

    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("SKRISK_UI_WORKSPACE", str(workspace))
    model_rel = "parity-model.yaml"
    (workspace / model_rel).write_text(
        """format_version: 1
metadata:
  title: Parity E2E Model
seed: 17
nsim: 60
sampling: latin_hypercube
inputs:
  price:
    value: 10.0
distributions:
  demand:
    type: normal
    parameters:
      mu: 100.0
      sigma: 10.0
outputs:
  profit:
    expression: price * demand
""",
        encoding="utf-8",
    )
    screen.open("/model")
    _wait_until(screen, lambda: screen._shows("Model workspace"))
    _fill_input(screen, "Model path", model_rel)
    _click_element(screen, _button(screen, "Open model"))
    _wait_until(screen, lambda: screen._shows("Opened parity-model.yaml"))
    assert screen._shows("Valid model")
    screen.should_contain_input("17")
    _fill_input(screen, "Organization", "Riverbend Partner Group")
    _fill_input(screen, "Prepared for", "Lending committee")
    _fill_input(screen, "Units (one node=unit per line)", "profit=USD")
    _fill_input(screen, "Default seed (integer or quoted string)", "19")
    _fill_input(screen, "Default simulations", "75")

    _click_element(screen, _button(screen, "New scenario"))
    _wait_until(screen, lambda: screen._shows("New scenario (unsaved)"))
    _fill_input(screen, "Scenario name", "higher_price")
    _fill_input(screen, "Scenario description", "Higher price scenario")
    _fill_input(screen, "Input overrides (JSON/YAML mapping)", '{"price": 12.5}')
    _fill_input(
        screen,
        "Distribution overrides (JSON/YAML mapping)",
        '{"demand": {"mu": 110.0}}',
    )
    _fill_input(
        screen,
        "Settings overrides (JSON/YAML mapping)",
        '{"seed": 9, "nsim": 80}',
    )
    _click_element(screen, _button(screen, "Save scenario"))
    _wait_until(screen, lambda: screen._shows("Saved scenario 'higher_price'"))
    _click_element(screen, _button(screen, "Save model"))
    _wait_until(screen, lambda: screen._shows(f"Saved {model_rel}"))

    saved = load_model(workspace / model_rel)
    assert saved.metadata["organization"] == "Riverbend Partner Group"
    assert saved.metadata["prepared_for"] == "Lending committee"
    assert saved.metadata["units"] == {"profit": "USD"}
    assert saved.seed == 19
    assert saved.nsim == 75
    assert saved.sampling == "latin_hypercube"
    scenario = saved.declared_scenarios["higher_price"]
    assert scenario.description == "Higher price scenario"
    assert scenario.inputs == {"price": 12.5}
    assert scenario.distributions == {"demand": {"mu": 110.0}}
    assert scenario.settings == {"seed": 9, "nsim": 80}

    screen.open("/run")
    _wait_until(screen, lambda: screen._shows("Run simulation"))
    screen.should_contain_input("parity-model.yaml")
    screen.should_contain_input("19")
    screen.should_contain_input("75")
    _fill_input(screen, "Output directory", "runs/parity-e2e")
    _fill_input(screen, "Simulations", "20")
    _fill_input(screen, "Chunk size", "5")
    _fill_input(screen, "Workers", "2")
    _click_element(screen, _button(screen, "Run simulation"))
    _wait_until(
        screen,
        lambda: (
            (workspace / "runs" / "parity-e2e" / "manifest.json").is_file()
            and screen._shows("Result checksum")
        ),
        timeout=60.0,
    )
    import json

    manifest = json.loads(
        (workspace / "runs" / "parity-e2e" / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["chunking"]["workers"] == 2
    assert manifest["chunking"]["effective_workers"] == 2

    screen.open("/model")
    _wait_until(screen, lambda: screen._shows("Model workspace"))
    _fill_input(screen, "Model path", model_rel)
    _click_element(screen, _button(screen, "Open model"))
    _wait_until(screen, lambda: screen._shows("Opened parity-model.yaml"))
    _click_element(screen, _button(screen, "New scenario"))
    _click_element(screen, _button(screen, "Save scenario"))
    _wait_until(screen, lambda: screen._shows("Scenario validation failed"))
    assert screen._shows("non-empty string")
