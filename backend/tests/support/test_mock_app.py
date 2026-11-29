"""Tests for the labelled provisional mock server (D2-0 gate)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.support.mock_app import create_mock_app


def _bootstrap(client: TestClient) -> str:
    res = client.post("/api/v1/sessions", json={"request_id": "req-init"})
    assert res.status_code == 200
    assert res.headers.get("X-JalRelay-Mock") == "true"
    body = res.json()
    assert body["contract_version"] == "1.0.0"
    return body["data"]["csrf_token"]


def test_healthz_and_static_shell_work_without_keys() -> None:
    app = create_mock_app(no_key=True)
    client = TestClient(app)
    h = client.get("/healthz")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"
    assert h.headers.get("X-JalRelay-Mock") == "true"

    root = client.get("/")
    assert root.status_code == 200
    assert "JalRelay" in root.text

    sess = client.post("/api/v1/sessions", json={"request_id": "req-s1"}).json()["data"]
    assert sess["provider_capabilities"] == {"stt": False, "extraction": False, "tts": False}


def test_no_key_ambiguity_stale_quota_timeout_and_tts_failure() -> None:
    client = TestClient(create_mock_app(no_key=False))
    csrf = _bootstrap(client)
    headers = {"X-CSRF-Token": csrf}

    # Ambiguous school tap retains leading-zero sample_id 0072 and marks source_id issue
    amb = client.post(
        "/api/v1/reports/rep-0072-draft/turns",
        data={"language": "en", "expected_version": "1", "request_id": "req-amb"},
        files={"audio": ("clip.webm", b"fake-audio", "audio/webm")},
        headers={**headers, "X-Mock-Mode": "ambiguity"},
    )
    assert amb.status_code == 200
    amb_data = amb.json()["data"]
    assert amb_data["report"]["fields"]["sample_id"] == "0072"
    assert amb_data["report"]["version"] == 2
    assert any(issue["field"] == "source_id" for issue in amb_data["issues"])

    # Stale version 409
    stale = client.patch(
        "/api/v1/reports/rep-0072-draft",
        json={
            "expected_version": 1,
            "fields": {"source_id": "src_school_entrance"},
            "request_id": "req-stale",
        },
        headers=headers,
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "STALE_VERSION"

    # Quota 429
    quota = client.post(
        "/api/v1/reports/rep-0072-draft/turns",
        data={"language": "en", "expected_version": "2", "request_id": "req-q"},
        files={"audio": ("clip.webm", b"fake-audio", "audio/webm")},
        headers={**headers, "X-Mock-Mode": "quota"},
    )
    assert quota.status_code == 429
    assert quota.json()["error"]["code"] == "USAGE_LIMIT"

    # Timeout 504
    tout = client.post(
        "/api/v1/reports/rep-0072-draft/turns",
        data={"language": "en", "expected_version": "2", "request_id": "req-to"},
        files={"audio": ("clip.webm", b"fake-audio", "audio/webm")},
        headers={**headers, "X-Mock-Mode": "timeout"},
    )
    assert tout.status_code == 504
    assert tout.json()["error"]["code"] == "PROVIDER_TIMEOUT"

    # No-key 503
    nokey = client.post(
        "/api/v1/reports/rep-0072-draft/turns",
        data={"language": "en", "expected_version": "2", "request_id": "req-nk"},
        files={"audio": ("clip.webm", b"fake-audio", "audio/webm")},
        headers={**headers, "X-Mock-Mode": "no_key"},
    )
    assert nokey.status_code == 503
    assert nokey.json()["error"]["code"] == "KEY_NOT_SET"

    # TTS failure keeps 200 and speech_status=unavailable
    tts_fail = client.post(
        "/api/v1/reports/rep-0072-draft/turns",
        data={"language": "en", "expected_version": "2", "request_id": "req-ttsf"},
        files={"audio": ("clip.webm", b"fake-audio", "audio/webm")},
        headers={**headers, "X-Mock-Mode": "tts_fail"},
    )
    assert tts_fail.status_code == 200
    assert tts_fail.json()["data"]["reply"]["speech_status"] == "unavailable"


def test_confirmation_replay_review_and_lookup() -> None:
    client = TestClient(create_mock_app(no_key=True))
    csrf = _bootstrap(client)
    headers = {"X-CSRF-Token": csrf}

    # Typed recovery completes rep-0072-draft
    patched = client.patch(
        "/api/v1/reports/rep-0072-draft",
        json={
            "expected_version": 1,
            "fields": {"source_id": "src_school_entrance", "observed_at": "2026-11-28T02:30:00Z"},
            "request_id": "req-patch",
        },
        headers=headers,
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["missing_fields"] == []

    # Confirmation & idempotent submit replay
    conf = client.post(
        "/api/v1/reports/rep-0072-draft/confirmation",
        json={"expected_version": 2, "language": "en", "request_id": "req-conf"},
        headers=headers,
    )
    assert conf.status_code == 200
    token = conf.json()["data"]["token"]

    sub1 = client.post(
        "/api/v1/reports/rep-0072-draft/submit",
        json={
            "token": token,
            "expected_version": 2,
            "request_id": "req-sub-1",
            "confirmation_method": "button",
        },
        headers=headers,
    )
    sub2 = client.post(
        "/api/v1/reports/rep-0072-draft/submit",
        json={
            "token": token,
            "expected_version": 2,
            "request_id": "req-sub-1",
            "confirmation_method": "button",
        },
        headers=headers,
    )
    assert sub1.status_code == 200
    assert sub1.json()["data"] == sub2.json()["data"]

    # Changed payload with same request_id -> 409 REQUEST_ID_REUSED
    reused = client.post(
        "/api/v1/reports/rep-0072-draft/submit",
        json={
            "token": token,
            "expected_version": 99,
            "request_id": "req-sub-1",
            "confirmation_method": "button",
        },
        headers=headers,
    )
    assert reused.status_code == 409
    assert reused.json()["error"]["code"] == "REQUEST_ID_REUSED"

    # Lookup none / one / multiple
    none_res = client.post(
        "/api/v1/lookup",
        json={"sample_id": "9999", "language": "en", "request_id": "req-l0"},
        headers=headers,
    )
    assert none_res.json()["data"]["kind"] == "none"
    mult_res = client.post(
        "/api/v1/lookup",
        json={"sample_id": "0072", "language": "en", "request_id": "req-lm"},
        headers=headers,
    )
    assert mult_res.json()["data"]["kind"] == "multiple"

    # Switch to coordinator & test mandatory reason on request_information
    client.post(
        "/api/v1/sessions/actor",
        json={"actor_id": "coord_meera", "request_id": "req-act"},
        headers=headers,
    )
    bad_rev = client.post(
        "/api/v1/reports/rep-0072-draft/review",
        json={
            "action": "request_information",
            "reason": "  ",
            "expected_version": 3,
            "request_id": "req-rev0",
        },
        headers=headers,
    )
    assert bad_rev.status_code == 422
    ok_rev = client.post(
        "/api/v1/reports/rep-0072-draft/review",
        json={"action": "accept", "reason": None, "expected_version": 3, "request_id": "req-rev1"},
        headers=headers,
    )
    assert ok_rev.status_code == 200
    assert ok_rev.json()["data"]["state"] == "accepted"
