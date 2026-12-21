"""Shared Selenium set-up: browser fixture, wait-for-app, failure screenshots."""
import base64
import os
import re
import time
import urllib.request

import pytest
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service

BASE_URL = os.environ.get("BASE_URL", "http://frontend:5000").rstrip("/")
REPORT_DIR = os.environ.get("REPORT_DIR", "/tests/reports")
SCREENSHOT_DIR = os.path.join(REPORT_DIR, "screenshots")
CHROMEDRIVER = os.environ.get("CHROMEDRIVER", "/usr/bin/chromedriver")


@pytest.fixture(scope="session", autouse=True)
def wait_for_application():
    """Wait (max 120 s) until the frontend says all services are UP."""
    deadline = time.time() + 120
    last_error = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(BASE_URL + "/api/status", timeout=3) as r:
                if r.status == 200:
                    print("Application is ready:", r.read().decode())
                    return
        except Exception as error:  # noqa: BLE001 - keep waiting on any error
            last_error = error
        time.sleep(3)
    pytest.exit(f"Application at {BASE_URL} did not become ready: {last_error}",
                returncode=1)


@pytest.fixture
def driver():
    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1280,1000")
    # inside the Docker image ChromeDriver is at /usr/bin/chromedriver;
    # elsewhere Selenium finds a matching driver by itself
    service = Service(CHROMEDRIVER) if os.path.exists(CHROMEDRIVER) else Service()
    browser = webdriver.Chrome(service=service, options=options)
    browser.implicitly_wait(5)
    yield browser
    browser.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """When a test fails, save a screenshot of the browser for debugging."""
    outcome = yield
    report = outcome.get_result()
    if report.when != "call" or not report.failed:
        return
    browser = item.funcargs.get("driver")
    if browser is None:
        return
    os.makedirs(SCREENSHOT_DIR, exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9_.-]", "_", item.name)
    path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
    browser.save_screenshot(path)
    print(f"Screenshot of the failed test saved to {path}")
    # also embed the screenshot in the pytest-html report
    html_plugin = item.config.pluginmanager.getplugin("html")
    if html_plugin is not None:
        with open(path, "rb") as image:
            encoded = base64.b64encode(image.read()).decode()
        extras = getattr(report, "extras", [])
        extras.append(html_plugin.extras.png(encoded, name="Failure screenshot"))
        report.extras = extras
