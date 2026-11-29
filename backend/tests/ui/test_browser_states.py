"""Playwright browser tests against labelled provisional mock_app (D2-2)."""

from __future__ import annotations

import re
import socket
import threading
import time
from collections.abc import Generator

import httpx
import pytest
import uvicorn
from playwright.sync_api import Page, expect, sync_playwright

from tests.support.mock_app import create_mock_app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture()
def mock_server_url() -> Generator[str]:
    port = _free_port()
    app = create_mock_app(no_key=False)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            r = httpx.get(f"{base}/healthz", timeout=0.5)
            if r.status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.1)
    yield base
    server.should_exit = True
    thread.join(timeout=3)


def test_no_key_typed_recovery_leading_zero_and_edit_invalidation(mock_server_url: str) -> None:
    httpx.post(f"{mock_server_url}/api/v1/__mock__/configure", json={"reset": True, "no_key": True})
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page: Page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(mock_server_url, wait_until="networkidle")

        # Voice is disabled in no-key mode; typed recovery completes sample 0072
        expect(page.locator("#btn-record")).to_be_disabled()
        page.locator("#draft-select").select_option("rep-0072-draft")
        expect(page.locator("#field-sample-id")).to_have_value("0072")

        page.locator("#field-source").select_option("src_school_entrance")
        page.locator("#field-observed-date").fill("2026-11-28")
        page.locator("#field-observed-time").fill("08:00")
        page.locator("#btn-save-draft").click()
        page.locator("#btn-open-confirm").wait_for(state="visible")
        expect(page.locator("#btn-open-confirm")).to_be_enabled()

        # Open Screen B summary -> verify 0072 -> edit invalidates confirmation
        page.locator("#btn-open-confirm").click()
        expect(page.locator("#confirm-summary-text")).to_contain_text("0072")
        page.locator("#field-sample-id").fill("0073")
        expect(page.locator("#confirm-panel")).to_be_hidden()

        # Restore 0072, save, confirm, submit via button
        page.locator("#field-sample-id").fill("0072")
        page.locator("#btn-save-draft").click()
        expect(page.locator("#btn-open-confirm")).to_be_enabled()
        page.locator("#btn-open-confirm").click()
        expect(page.locator("#btn-submit-button")).to_be_enabled()
        page.locator("#btn-submit-button").click()
        expect(page.locator("#receipt-banner")).to_contain_text(
            re.compile("submitted", re.IGNORECASE)
        )
        browser.close()


def test_xss_transcript_safety_and_stale_reload_and_role_switch(mock_server_url: str) -> None:
    httpx.post(
        f"{mock_server_url}/api/v1/__mock__/configure", json={"reset": True, "no_key": False}
    )
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page: Page = browser.new_page(viewport={"width": 1440, "height": 900})

        # Intercept voice turn with xss_transcript mock mode header
        def inject_xss(route):
            headers = dict(route.request.headers)
            headers["x-mock-mode"] = "xss_transcript"
            route.continue_(headers=headers)

        page.route("**/api/v1/reports/*/turns", inject_xss)
        page.goto(mock_server_url, wait_until="networkidle")
        page.locator("#draft-select").select_option("rep-0072-draft")
        expect(page.locator("#field-sample-id")).to_have_value("0072")
        # Trigger mock voice upload helper exposed only when MediaRecorder absent or test upload
        page.evaluate("window.__jalrelayTestUploadTurn && window.__jalrelayTestUploadTurn()")
        page.locator("#transcript-text").wait_for(state="visible")
        expect(page.locator("#transcript-text")).to_contain_text("<script>window.__xss=1</script>")
        assert page.evaluate("window.__xss === undefined")

        # Stale version 409 triggers authoritative reload
        page.unroute("**/api/v1/reports/*/turns")
        page.route(
            "**/api/v1/reports/*",
            lambda r: (
                r.continue_(headers={**r.request.headers, "x-mock-mode": "stale_version"})
                if r.request.method == "PATCH"
                else r.continue_()
            ),
        )
        page.locator("#field-sample-id").fill("0088")
        page.locator("#btn-save-draft").click()
        page.locator("#conflict-banner").wait_for(state="visible")
        expect(page.locator("#field-sample-id")).to_have_value("0072")

        # Switch to coordinator -> accepted report is immutable; submitted report requires reason
        page.locator("#actor-select").select_option("coord_meera")
        page.locator("#tab-review").click()
        page.locator("#review-list button", has_text="rep-0105-accepted").click()
        page.locator("#review-detail").wait_for(state="visible")
        expect(page.locator("#btn-request-info")).to_be_disabled()
        page.locator("#review-list button", has_text="rep-0072-submitted").click()
        expect(page.locator("#btn-request-info")).to_be_enabled()
        page.locator("#btn-request-info").click()
        expect(page.locator("#review-reason-error")).not_to_be_empty()
        page.locator("#review-reason").fill("Clarify field reading")
        page.locator("#btn-request-info").click()
        expect(page.locator("#review-status-banner")).to_contain_text(
            re.compile("needs information", re.IGNORECASE)
        )
        browser.close()


def test_delayed_receipt_retry_reuses_request_id_and_responsive_viewports(
    mock_server_url: str,
) -> None:
    httpx.post(f"{mock_server_url}/api/v1/__mock__/configure", json={"reset": True, "no_key": True})
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page: Page = browser.new_page(viewport={"width": 360, "height": 740})
        page.goto(mock_server_url, wait_until="networkidle")

        # Check zero horizontal overflow at 360px, 768px, 1440px
        for width, height in [(360, 740), (768, 1024), (1440, 900)]:
            page.set_viewport_size({"width": width, "height": height})
            overflow = page.evaluate(
                "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
            )
            assert overflow, f"Horizontal overflow detected at {width}x{height}"

        # Complete draft and simulate uncertain first submit failure -> retry reuses exact request_id
        page.locator("#draft-select").select_option("rep-0072-draft")
        expect(page.locator("#field-sample-id")).to_have_value("0072")
        page.locator("#field-source").select_option("src_school_entrance")
        page.locator("#field-observed-date").fill("2026-11-28")
        page.locator("#field-observed-time").fill("08:00")
        page.locator("#btn-save-draft").click()
        expect(page.locator("#btn-open-confirm")).to_be_enabled()
        page.locator("#btn-open-confirm").click()
        expect(page.locator("#btn-submit-button")).to_be_enabled()

        seen_request_ids: list[str] = []

        def fail_first_submit(route):
            body = route.request.post_data_json
            seen_request_ids.append(body["request_id"])
            if len(seen_request_ids) == 1:
                route.abort("failed")
            else:
                route.continue_()

        page.route("**/api/v1/reports/*/submit", fail_first_submit)
        page.locator("#btn-submit-button").click()
        page.locator("#btn-retry-submit").wait_for(state="visible")
        page.locator("#btn-retry-submit").click()
        page.locator("#receipt-banner").wait_for(state="visible")
        assert len(seen_request_ids) == 2
        assert seen_request_ids[0] == seen_request_ids[1]
        browser.close()


def test_ambiguity_tamil_tts_fallback_and_lookup_states(mock_server_url: str) -> None:
    httpx.post(
        f"{mock_server_url}/api/v1/__mock__/configure", json={"reset": True, "no_key": False}
    )
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page: Page = browser.new_page(viewport={"width": 720, "height": 900})
        page.route(
            "**/api/v1/reports/*/turns",
            lambda r: r.continue_(headers={**r.request.headers, "x-mock-mode": "ambiguity"}),
        )
        page.goto(mock_server_url, wait_until="networkidle")
        page.locator("#draft-select").select_option("rep-0072-draft")
        expect(page.locator("#field-sample-id")).to_have_value("0072")
        page.evaluate("window.__jalrelayTestUploadTurn && window.__jalrelayTestUploadTurn()")
        page.locator("#clarification-box").wait_for(state="visible")
        with page.expect_response(
            lambda r: (
                "/api/v1/reports/" in r.url and r.request.method == "PATCH" and r.status == 200
            )
        ):
            page.locator("#clarify-options button", has_text="School Entrance Tap").click()
        expect(page.locator("#field-source")).to_have_value("src_school_entrance")

        # TTS failure keeps visible text and shows fallback note
        page.unroute("**/api/v1/reports/*/turns")
        page.route(
            "**/api/v1/reports/*/turns",
            lambda r: r.continue_(headers={**r.request.headers, "x-mock-mode": "tts_fail"}),
        )
        page.evaluate("window.__jalrelayTestUploadTurn && window.__jalrelayTestUploadTurn()")
        page.locator("#reply-audio-fallback").wait_for(state="visible")
        expect(page.locator("#reply-display-text")).not_to_be_empty()

        # Switch language to Tamil -> verify document lang and zero horizontal overflow
        page.locator("#lang-select").select_option("ta")
        assert page.evaluate("document.documentElement.lang") == "ta"
        assert page.evaluate(
            "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
        )

        # Lookup none and multiple matches
        page.locator("#tab-lookup").click()
        page.locator("#lookup-sample-id").fill("9999")
        page.locator("#btn-lookup").click()
        expect(page.locator("#lookup-reply-text")).to_contain_text(
            re.compile("no matching", re.IGNORECASE)
        )

        page.locator("#lookup-sample-id").fill("0072")
        page.locator("#btn-lookup").click()
        page.locator("#lookup-matches button").first.click()
        expect(page.locator("#lookup-matches")).to_contain_text("0072")
        browser.close()
