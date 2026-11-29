from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings

ORIGIN = "http://localhost:3000"
FIELDS = {
    "source_id": "school-tap-east",
    "sample_id": "0072",
    "collected_at": "2026-01-01T12:00:00Z",
    "observed_at": "2026-01-01T13:00:00Z",
    "appearance": "unclear",
}


def mutate(client, path, csrf=None, *, method="POST", request_id=None, **body):
    headers = {"Origin": ORIGIN}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    return client.request(
        method,
        f"/api/v1{path}",
        json={"request_id": request_id or str(uuid4()), **body},
        headers=headers,
    )


def data(response):
    assert response.status_code == 200, response.text
    assert response.json()["contract_version"] == "1.0.0"
    return response.json()["data"]


def test_key_free_typed_submit_review_correct_and_lookup(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "data.sqlite3")))
    with TestClient(app, base_url=ORIGIN) as client:
        csrf = data(mutate(client, "/sessions"))["csrf_token"]
        draft = data(mutate(client, "/reports", csrf, language="en"))
        path = f"/reports/{draft['report_id']}"
        assert draft["state"] == "draft"
        blocked = mutate(client, f"{path}/confirmation", csrf, expected_version=1, language="en")
        assert blocked.status_code in {409, 422}
        patched = data(
            mutate(client, path, csrf, method="PATCH", expected_version=1, fields=FIELDS)
        )
        assert patched["fields"]["sample_id"] == "0072"
        confirm_body = {"expected_version": patched["version"], "language": "ta"}
        confirmed = data(mutate(client, f"{path}/confirmation", csrf, **confirm_body))
        assert "0072" in confirmed["summary"]["display_text"]
        assert confirmed["summary"]["speech_status"] == "not_requested"
        submit_body = {
            "token": confirmed["token"],
            "expected_version": confirmed["report_version"],
            "confirmation_method": "button",
        }
        submit_request = str(uuid4())
        first = data(
            mutate(client, f"{path}/submit", csrf, request_id=submit_request, **submit_body)
        )
        for _ in range(20):
            replay = mutate(
                client, f"{path}/submit", csrf, request_id=submit_request, **submit_body
            )
            assert data(replay) == first
        changed_payload = {**submit_body, "token": "different"}
        reused = mutate(
            client, f"{path}/submit", csrf, request_id=submit_request, **changed_payload
        )
        assert reused.json()["error"]["code"] == "REQUEST_ID_REUSED"

        current = data(client.get(f"/api/v1{path}"))["report"]
        forbidden = mutate(
            client, f"{path}/review", csrf, expected_version=current["version"], action="accept"
        )
        assert forbidden.status_code == 403
        data(mutate(client, "/sessions/actor", csrf, actor_id="coordinator"))
        details = data(
            mutate(
                client,
                f"{path}/review",
                csrf,
                expected_version=current["version"],
                action="request_information",
                reason="Please check the sample ID.",
            )
        )
        assert details["state"] == "needs_information"
        data(mutate(client, "/sessions/actor", csrf, actor_id="volunteer-1"))
        lookup = data(mutate(client, "/lookup", csrf, sample_id="0072", language="en"))
        assert lookup["kind"] == "one"
        assert "Please check the sample ID." in lookup["reply"]["display_text"]
        revised = data(
            mutate(
                client,
                path,
                csrf,
                method="PATCH",
                expected_version=details["version"],
                fields={"sample_id": "0073"},
            )
        )
        fresh = data(
            mutate(
                client,
                f"{path}/confirmation",
                csrf,
                expected_version=revised["version"],
                language="en",
            )
        )
        second = data(
            mutate(
                client,
                f"{path}/submit",
                csrf,
                expected_version=fresh["report_version"],
                token=fresh["token"],
                confirmation_method="button",
            )
        )
        assert second["report_id"] == first["report_id"]
        assert second["submission_round"] == first["submission_round"] + 1


def test_visibility_and_validation_do_not_reveal_other_reports(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "data.sqlite3")))
    with TestClient(app, base_url=ORIGIN) as client, TestClient(app, base_url=ORIGIN) as other:
        csrf = data(mutate(client, "/sessions"))["csrf_token"]
        data(mutate(other, "/sessions"))
        report = data(mutate(client, "/reports", csrf, language="en"))
        path = f"/api/v1/reports/{report['report_id']}"
        assert other.get(path).status_code == 404
        bad = mutate(
            client,
            f"/reports/{report['report_id']}",
            csrf,
            method="PATCH",
            expected_version=1,
            fields={"sample_id": "0072", "coordinator_id": "coordinator"},
        )
        assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
        assert data(client.get(path))["report"]["fields"]["sample_id"] is None
        data(mutate(client, "/sessions/actor", csrf, actor_id="volunteer-2"))
        assert client.get(path).status_code == 404
        assert data(client.get("/api/v1/reports")) == []
        data(mutate(client, "/sessions/actor", csrf, actor_id="coordinator"))
        assert client.get(path).status_code == 404
