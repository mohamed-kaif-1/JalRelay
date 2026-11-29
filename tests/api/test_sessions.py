from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.security import CSRF_HEADER, SESSION_COOKIE, token_hash
from app.main import create_app
from app.settings import Settings

ORIGIN = "http://localhost:3000"


def session(client, *, origin=ORIGIN):
    return client.post(
        "/api/v1/sessions", json={"request_id": str(uuid4())}, headers={"Origin": origin}
    )


def switch(client, actor_id, csrf=None, *, request_id=None):
    headers = {"Origin": ORIGIN}
    if csrf is not None:
        headers[CSRF_HEADER] = csrf
    return client.post(
        "/api/v1/sessions/actor",
        headers=headers,
        json={"request_id": request_id or str(uuid4()), "actor_id": actor_id},
    )


def test_session_cookie_and_source_catalog_reuse_a_workspace(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "data.sqlite3")))
    with TestClient(app, base_url=ORIGIN) as client:
        first = session(client)
        assert first.status_code == 200, first.text
        data = first.json()["data"]
        assert [actor["role"] for actor in data["actors"]] == [
            "volunteer",
            "volunteer",
            "coordinator",
        ]
        assert data["active_actor"]["actor_id"] == "volunteer-1"
        assert data["provider_capabilities"] == dict.fromkeys(
            ("transcription", "extraction", "synthesis"), False
        )
        assert "httponly" in first.headers["set-cookie"].lower()
        assert "samesite=strict" in first.headers["set-cookie"].lower()
        assert "no-store" == first.headers["cache-control"]
        assert session(client).json()["data"] == data
        sources = client.get("/api/v1/sources").json()["data"]
        assert len(sources) == 5
        assert sum("school tap" in item["aliases"] for item in sources) == 2
        with app.state.database.transaction() as connection:
            stored = connection.execute("SELECT token_hash, csrf_hash FROM sessions").fetchone()
            assert stored["token_hash"] == token_hash(client.cookies[SESSION_COOKIE])
            assert stored["csrf_hash"] == token_hash(data["csrf_token"])
            assert connection.execute("SELECT count(*) FROM workspaces").fetchone()[0] == 1


def test_mutations_require_the_exact_origin_and_a_session_csrf_token(tmp_path):
    app = create_app(Settings(database_path=str(tmp_path / "data.sqlite3")))
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/api/v1/sources").status_code == 403
        assert (
            session(client, origin="https://example.com").json()["error"]["code"]
            == "ORIGIN_FORBIDDEN"
        )
        assert client.get("/healthz", headers={"Host": "example.com"}).status_code == 403
        assert client.post("/api/v1/sessions", json={"request_id": str(uuid4())}).status_code == 403
        csrf = session(client).json()["data"]["csrf_token"]
        assert switch(client, "coordinator").json()["error"]["code"] == "CSRF_INVALID"
        assert switch(client, "coordinator", "invalid").status_code == 403
        assert switch(client, "other-workspace-actor", csrf).status_code == 404
        changed = switch(client, "coordinator", csrf)
        assert changed.status_code == 200, changed.text
        assert changed.json()["data"]["active_actor"]["role"] == "coordinator"


def test_sessions_isolated_and_persist_across_app_restart(tmp_path):
    settings = Settings(database_path=str(tmp_path / "data.sqlite3"))
    app = create_app(settings)
    with TestClient(app, base_url=ORIGIN) as first, TestClient(app, base_url=ORIGIN) as second:
        first_csrf = session(first).json()["data"]["csrf_token"]
        second_csrf = session(second).json()["data"]["csrf_token"]
        assert first_csrf != second_csrf
        assert switch(first, "coordinator", second_csrf).status_code == 403
        assert switch(first, "coordinator", first_csrf).status_code == 200
        assert session(second).json()["data"]["active_actor"]["actor_id"] == "volunteer-1"
        cookie = first.cookies[SESSION_COOKIE]
        with app.state.database.transaction() as connection:
            assert connection.execute("SELECT count(*) FROM workspaces").fetchone()[0] == 2
    with TestClient(
        create_app(settings), base_url=ORIGIN, cookies={SESSION_COOKIE: cookie}
    ) as restarted:
        data = session(restarted).json()["data"]
        assert data["active_actor"]["actor_id"] == "coordinator"
        assert data["csrf_token"] == first_csrf
