import json

from fastapi.testclient import TestClient

from app import main
from app.settings import Settings

ORIGIN = "http://localhost:3000"


def test_runtime_serves_the_checked_in_contract_and_key_free_home(tmp_path):
    app = main.create_app(Settings(database_path=str(tmp_path / "runtime.sqlite3")))
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert "JalRelay" in client.get("/").text
        contract = json.loads(main.OPENAPI_PATH.read_text(encoding="utf-8"))
        assert client.get("/openapi.json").json() == contract


def test_runtime_serves_frontend_assets_when_packaged(tmp_path, monkeypatch):
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<title>JalRelay demo</title>", encoding="utf-8")
    (static / "test.css").write_text("body { color: black; }", encoding="utf-8")
    monkeypatch.setattr(main, "STATIC_DIRECTORY", static)
    app = main.create_app(Settings(database_path=str(tmp_path / "runtime.sqlite3")))
    with TestClient(app, base_url=ORIGIN) as client:
        assert "<title>JalRelay demo</title>" == client.get("/").text
        assert client.get("/static/test.css").headers["content-type"].startswith("text/css")
