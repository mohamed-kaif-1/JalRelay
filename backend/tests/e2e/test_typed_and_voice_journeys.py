"""Real-API Playwright E2E acceptance suite for I1 / D2-3 integration candidate.

Targets JALRELAY_TEST_BASE_URL (default http://localhost:3000) and requires D1 real API.
Excluded from offline unit runs via `-m "not e2e"`.
"""

from __future__ import annotations

import os
import re

import httpx
import pytest
from playwright.sync_api import Page, expect, sync_playwright

pytestmark = pytest.mark.e2e


def _base_url() -> str:
    return os.getenv("JALRELAY_TEST_BASE_URL", "http://localhost:3000").rstrip("/")


def test_real_api_typed_no_key_full_handoff_journey() -> None:
    base = _base_url()
    try:
        health = httpx.get(f"{base}/healthz", timeout=2.0)
    except httpx.HTTPError as exc:
        pytest.skip(f"Target server unreachable at {base}: {exc}")
    assert health.status_code == 200
    assert health.headers.get("X-JalRelay-Mock") != "true"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page: Page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(base, wait_until="networkidle")

        expect(page.locator("#btn-record")).to_be_disabled()
        expect(page.locator("#voice-capability-msg")).to_contain_text(
            re.compile("not configured|unavailable", re.IGNORECASE)
        )

        cur_actor = page.locator("#actor-select").input_value()
        if "coord" in cur_actor:
            vol_opt = page.locator("#actor-select option", has_text="volunteer").first
            vol_val = vol_opt.get_attribute("value")
            with page.expect_response(lambda r: "/sessions/actor" in r.url and r.status == 200):
                page.locator("#actor-select").select_option(vol_val)

        with page.expect_response(
            lambda r: "/reports" in r.url and r.status == 200 and r.request.method == "POST"
        ):
            page.locator("#btn-new-report").click()

        expect(page.locator("#field-sample-id")).to_have_value("")
        page.locator("#field-source option").nth(1).wait_for(state="attached")
        first_src = page.locator("#field-source option").nth(1).get_attribute("value")
        assert first_src
        page.locator("#field-source").select_option(first_src)
        page.locator("#field-sample-id").fill("0072")
        page.locator("#field-collected-date").fill("2026-11-27")
        page.locator("#field-collected-time").fill("07:00")
        page.locator("#field-observed-date").fill("2026-11-28")
        page.locator("#field-observed-time").fill("08:00")
        page.locator("#field-appearance").select_option("blackened")

        with page.expect_response(
            lambda r: "/reports/" in r.url and r.status == 200 and r.request.method == "PATCH"
        ):
            page.locator("#btn-save-draft").click()

        expect(page.locator("#btn-open-confirm")).to_be_enabled()
        page.locator("#btn-open-confirm").click()
        expect(page.locator("#confirm-summary-text")).to_contain_text("0072", timeout=20000)
        expect(page.locator("#btn-submit-button")).to_be_enabled()
        page.locator("#btn-submit-button").click()
        page.locator("#receipt-banner").wait_for(state="visible")

        # Coordinator review & accept
        coord_val = page.locator(
            "#actor-select option", has_text="coordinator"
        ).first.get_attribute("value")
        assert coord_val
        page.locator("#actor-select").select_option(coord_val)
        page.locator("#tab-review").click()
        page.locator("#review-list button", has_text="0072").first.click()
        expect(page.locator("#btn-accept-report")).to_be_enabled()
        page.locator("#btn-accept-report").click()
        page.locator("#review-status-banner").wait_for(state="visible")

        # Status lookup check
        page.locator("#tab-lookup").click()
        page.locator("#lookup-sample-id").fill("0072")
        page.locator("#btn-lookup").click()
        expect(page.locator("#lookup-matches")).to_contain_text(
            re.compile("accepted", re.IGNORECASE)
        )
        browser.close()
