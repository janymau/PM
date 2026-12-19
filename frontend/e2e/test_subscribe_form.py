"""Browser tests for the price-drop form (ISS-01), run against a live site and API.

E2E_BASE_URL - the site, E2E_API_URL - the API, E2E_SERVICE_ID - an existing service.
E2E_CHANNEL  - optional installed browser, for example msedge.
"""
import os
import uuid

import pytest
import requests
from playwright.sync_api import expect, sync_playwright

BASE, API, SERVICE = (os.environ[k] for k in ("E2E_BASE_URL", "E2E_API_URL", "E2E_SERVICE_ID"))
SUBSCRIBED = "You're subscribed to price drops."


def saved(email):
    """True if the API already has this e-mail for the service."""
    r = requests.post(f"{API}/api/subscriptions", json={"email": email, "service_id": SERVICE}, timeout=10)
    r.raise_for_status()
    return r.json()["already_subscribed"]


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(channel=os.getenv("E2E_CHANNEL"))
        yield b
        b.close()


@pytest.fixture
def page(browser):
    ctx = browser.new_context()
    ctx.add_init_script("localStorage.setItem('msp.lang', 'en')")
    pg = ctx.new_page()
    pg.calls = []
    pg.on("request", lambda r: pg.calls.append(r) if r.method == "POST" and "/api/subscriptions" in r.url else None)
    pg.goto(f"{BASE}/service/{SERVICE}")
    pg.get_by_label("Email for price drop alerts").wait_for(timeout=15000)
    yield pg
    ctx.close()


def submit(page, email):
    page.get_by_label("Email for price drop alerts").fill(email)
    page.get_by_role("button", name="Notify me").click()


def test_form_saves_subscription(page):
    email = f"{uuid.uuid4().hex}@example.com"
    submit(page, email)
    expect(page.get_by_text(SUBSCRIBED)).to_be_visible()
    assert len(page.calls) == 1 and saved(email)


def test_repeated_email_is_reported(page):
    email = f"{uuid.uuid4().hex}@example.com"
    saved(email)  # create it first
    submit(page, email)
    expect(page.get_by_text("This email is already tracking this price.")).to_be_visible()


def test_api_failure_shows_error_not_success(page):
    page.route("**/api/subscriptions", lambda r: r.fulfill(status=500, body="{}"))
    submit(page, f"{uuid.uuid4().hex}@example.com")
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page.get_by_text(SUBSCRIBED)).to_have_count(0)


def test_invalid_email_is_not_sent(page):
    submit(page, "nope")
    page.wait_for_timeout(500)
    assert page.calls == []
    expect(page.get_by_text(SUBSCRIBED)).to_have_count(0)
