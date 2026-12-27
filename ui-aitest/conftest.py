from __future__ import annotations

import pytest
from playwright.sync_api import sync_playwright

from config import BROWSER_CHANNEL, HEADLESS
from utils.logger import setup_logger

setup_logger()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        launch_kwargs: dict = {"headless": HEADLESS}
        if BROWSER_CHANNEL in {"chrome", "msedge", "chrome-beta", "msedge-beta"}:
            launch_kwargs["channel"] = BROWSER_CHANNEL
        browser = p.chromium.launch(**launch_kwargs)
        yield browser
        browser.close()


@pytest.fixture
def page(browser):
    context = browser.new_context()
    page = context.new_page()
    yield page
    context.close()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    page = item.funcargs.get("page")
    if page is None:
        return
    from utils.report_artifacts import new_run_dir

    run_dir = new_run_dir("pytest_fail")
    path = run_dir / "pytest_fail.png"
    try:
        page.screenshot(path=str(path), full_page=True)
        report.sections.append(("screenshot", str(path)))
    except Exception:  # noqa: BLE001
        pass
