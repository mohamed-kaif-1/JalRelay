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


def test_settings_from_env_handles_empty_optional_values(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    loaded = Settings.from_env(
        {
            "SARVAM_API_KEY": "",
            "GEMINI_API_KEY": "",
            "JALRELAY_DATABASE_PATH": "",
            "JALRELAY_TIMEZONE": "",
            "GEMINI_MODEL": "",
            "PROVIDER_TIMEOUT_SECONDS": "",
            "LOG_LEVEL": "",
        }
    )
    assert loaded.database_path == "/data/jalrelay.sqlite3"
    assert loaded.timezone == "Asia/Kolkata"
    assert loaded.gemini_model == "gemini-3.5-flash-lite"
    assert loaded.provider_timeout_seconds == 30
    assert loaded.log_level == "INFO"
    app = main.create_app(Settings(database_path=str(tmp_path / "empty-env.sqlite3")))
    assert app.state.voice_gateway is None
    assert not app.state.provider_capabilities.transcription
    assert not app.state.provider_capabilities.extraction
    assert not app.state.provider_capabilities.synthesis
