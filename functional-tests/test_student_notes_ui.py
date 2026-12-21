"""Selenium WebDriver functional tests of the Student Notes application.

Each test drives a real (headless) Chromium browser through the frontend.
Because the frontend calls users-service and notes-service, which use
PostgreSQL, these tests check the whole application working together.
"""
import os
import uuid

import pytest
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait

from conftest import BASE_URL


def unique(prefix):
    return f"{prefix} {uuid.uuid4().hex[:6]}"


def wait_for_page(driver):
    """Wait until the browser has completely loaded the new page."""
    WebDriverWait(driver, 10).until(
        lambda d: d.execute_script("return document.readyState") == "complete")


def add_user(driver, name):
    email = name.lower().replace(" ", ".") + "@example.com"
    driver.get(BASE_URL + "/")
    driver.find_element(By.ID, "user-name").send_keys(name)
    driver.find_element(By.ID, "user-email").send_keys(email)
    driver.find_element(By.ID, "add-user-btn").click()
    WebDriverWait(driver, 10).until(
        EC.text_to_be_present_in_element((By.ID, "users-table"), name))
    wait_for_page(driver)
    return email


def add_note(driver, author, title, body):
    driver.get(BASE_URL + "/")
    Select(driver.find_element(By.ID, "note-user")).select_by_visible_text(author)
    driver.find_element(By.ID, "note-title").send_keys(title)
    driver.find_element(By.ID, "note-body").send_keys(body)
    driver.find_element(By.ID, "add-note-btn").click()
    WebDriverWait(driver, 10).until(
        EC.text_to_be_present_in_element((By.ID, "notes"), title))
    wait_for_page(driver)


def test_tc1_home_page_loads(driver):
    """TC1: home page opens with title, heading, both forms and version."""
    driver.get(BASE_URL + "/")
    assert "Student Notes" in driver.title
    assert driver.find_element(By.ID, "heading").text == "Student Notes"
    assert driver.find_element(By.ID, "user-form").is_displayed()
    assert driver.find_element(By.ID, "note-form").is_displayed()
    assert driver.find_element(By.ID, "app-version").text != ""
    assert driver.find_element(By.ID, "pod-name").text != ""


def test_tc2_add_user(driver):
    """TC2: a new user is saved by users-service and listed on the page."""
    name = unique("Student")
    email = add_user(driver, name)
    assert "added" in driver.find_element(By.ID, "flash-success").text
    emails = [e.text for e in driver.find_elements(By.CLASS_NAME, "user-email")]
    assert email in emails
    # the new user can now be chosen as the author of a note
    options = [o.text for o in Select(driver.find_element(By.ID, "note-user")).options]
    assert name in options


def test_tc3_add_note_workflow(driver):
    """TC3: user -> note workflow across all three services and the database."""
    author = unique("Author")
    title = unique("Selenium note")
    add_user(driver, author)
    add_note(driver, author, title, "Saved through frontend -> notes-service.")
    assert "saved" in driver.find_element(By.ID, "flash-success").text

    driver.refresh()  # data must come back from PostgreSQL after a reload
    note = driver.find_element(By.XPATH, f"//h3[text()='{title}']/..")
    assert note.find_element(By.CLASS_NAME, "note-author").text == author


def test_tc4_delete_note(driver):
    """TC4: a note can be deleted and disappears from the list."""
    author = unique("Deleter")
    title = unique("Delete me")
    add_user(driver, author)
    add_note(driver, author, title, "This note will be deleted.")
    driver.get(BASE_URL + "/")          # fresh copy of the page
    wait_for_page(driver)
    note = driver.find_element(By.XPATH, f"//h3[text()='{title}']/..")
    note.find_element(By.CLASS_NAME, "delete-btn").click()
    WebDriverWait(driver, 10).until(EC.staleness_of(note))
    titles = [e.text for e in driver.find_elements(By.CLASS_NAME, "note-title")]
    assert title not in titles
    assert "deleted" in driver.find_element(By.ID, "flash-success").text


def test_tc5_note_validation_message(driver):
    """TC5: an incomplete note is rejected with an error message."""
    driver.get(BASE_URL + "/")
    # switch off the browser's own 'required' check so the server check is tested
    driver.execute_script("document.getElementById('note-form').noValidate = true;")
    driver.find_element(By.ID, "note-body").send_keys("A note without a title")
    driver.find_element(By.ID, "add-note-btn").click()
    error = driver.find_element(By.ID, "flash-error").text
    assert "Please choose a user" in error


def test_tc6_duplicate_email_rejected(driver):
    """TC6: users-service rejects a second user with the same e-mail."""
    name = unique("Twin")
    add_user(driver, name)
    add_user_again = name + " copy"
    driver.get(BASE_URL + "/")
    driver.find_element(By.ID, "user-name").send_keys(add_user_again)
    driver.find_element(By.ID, "user-email").send_keys(
        name.lower().replace(" ", ".") + "@example.com")
    driver.find_element(By.ID, "add-user-btn").click()
    assert "already exists" in driver.find_element(By.ID, "flash-error").text


def test_tc7_service_status_page(driver):
    """TC7: the status page shows every microservice UP and the database connected."""
    driver.get(BASE_URL + "/status")
    assert driver.find_element(By.ID, "overall").text == "All services are UP"
    for service in ("frontend", "users-service", "notes-service"):
        row = driver.find_element(By.ID, f"status-{service}")
        assert row.find_element(By.CLASS_NAME, "svc-status").text == "UP"
    for service in ("users-service", "notes-service"):
        row = driver.find_element(By.ID, f"status-{service}")
        assert row.find_element(By.CLASS_NAME, "svc-db").text == "connected"


@pytest.mark.skipif(os.environ.get("DEMO_FAILURE", "false").lower() != "true",
                    reason="only runs when DEMO_SELENIUM_FAILURE is ticked in Jenkins")
def test_tc8_demo_failure(driver):
    """TC8 (demo only): fails on purpose to show the failure screenshot."""
    driver.get(BASE_URL + "/")
    assert driver.find_element(By.ID, "heading").text == "This heading does not exist"
