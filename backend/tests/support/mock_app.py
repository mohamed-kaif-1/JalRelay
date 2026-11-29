"""Labelled provisional mock FastAPI server (port 3001) for Developer 2 UI development.

Run: uvicorn tests.support.mock_app:app --host 0.0.0.0 --port 3001
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from tests.support.fixtures import MOCK_SESSION_COOKIE, envelope
from tests.support.mock_routes import build_report_router, err_json, parse_iso
from tests.support.mock_state import MockStore, compute_missing_fields, utc_now_iso

STATIC_DIR = Path(__file__).resolve().parents[2] / "app" / "static"


def create_mock_app(*, no_key: bool | None = None) -> FastAPI:
    initial_no_key = no_key if no_key is not None else os.getenv("JALRELAY_MOCK_NO_KEY") == "1"
    store = MockStore(no_key=initial_no_key)
    app = FastAPI(title="JalRelay Mock Server (PROVISIONAL)", version="1.0.0-mock")
    app.state.store = store

    @app.middleware("http")
    async def label_mock_responses(request: Request, call_next: Any) -> Any:
        response = await call_next(request)
        response.headers["X-JalRelay-Mock"] = "true"
        return response

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def _require_csrf(csrf: str | None, request_id: str) -> JSONResponse | None:
        if csrf != store.csrf_token:
            return err_json(403, "CSRF_INVALID", "Missing or invalid CSRF token.", request_id)
        return None

    @app.get("/")
    async def root() -> FileResponse:
        return FileResponse(str(STATIC_DIR / "index.html"))

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "mode": "mock"}

    @app.post("/api/v1/__mock__/configure")
    async def mock_configure(body: dict[str, Any]) -> dict[str, Any]:
        if body.get("reset"):
            store.reset(no_key=bool(body.get("no_key", False)))
        elif "no_key" in body:
            store.no_key = bool(body["no_key"])
        return {"ok": True, "no_key": store.no_key}

    @app.post("/api/v1/sessions")
    async def create_session(body: dict[str, Any]) -> JSONResponse:
        req_id = str(body.get("request_id") or uuid4())
        res = JSONResponse(content=envelope(store.session_payload(), req_id))
        res.set_cookie(MOCK_SESSION_COOKIE, "mock-session", httponly=True, samesite="lax")
        return res

    @app.post("/api/v1/sessions/actor")
    async def switch_actor(
        body: dict[str, Any], x_csrf_token: str | None = Header(default=None)
    ) -> JSONResponse:
        req_id = str(body.get("request_id") or uuid4())
        if err := _require_csrf(x_csrf_token, req_id):
            return err
        actor_id = body.get("actor_id")
        if actor_id not in {a["actor_id"] for a in store.actors}:
            return err_json(404, "NOT_FOUND", "Actor not found in workspace.", req_id)
        store.active_actor_id = str(actor_id)
        return JSONResponse(content=envelope(store.session_payload(), req_id))

    @app.get("/api/v1/sources")
    async def list_sources() -> JSONResponse:
        return JSONResponse(content=envelope(store.sources, str(uuid4())))

    @app.get("/api/v1/reports")
    async def list_reports(state: str | None = None) -> JSONResponse:
        return JSONResponse(content=envelope(store.visible_reports(state), str(uuid4())))

    @app.post("/api/v1/reports")
    async def create_report(
        body: dict[str, Any], x_csrf_token: str | None = Header(default=None)
    ) -> JSONResponse:
        req_id = str(body.get("request_id") or uuid4())
        if err := _require_csrf(x_csrf_token, req_id):
            return err
        if store.active_actor()["role"] != "volunteer":
            return err_json(403, "ROLE_FORBIDDEN", "Only volunteers can create reports.", req_id)
        rep_id = f"rep-{uuid4().hex[:8]}"
        now = utc_now_iso()
        rep = {
            "report_id": rep_id,
            "owner_id": store.active_actor_id,
            "coordinator_id": None,
            "version": 1,
            "state": "draft",
            "fields": {
                "source_id": None,
                "sample_id": None,
                "test_type": "h2s_observation",
                "collected_at": None,
                "observed_at": None,
                "appearance": None,
            },
            "missing_fields": [
                "source_id",
                "sample_id",
                "collected_at",
                "observed_at",
                "appearance",
            ],
            "submission_round": 0,
            "created_at": now,
            "updated_at": now,
            "latest_event": None,
            "events": [],
        }
        store.reports[rep_id] = rep
        return JSONResponse(content=envelope(store.public_report(rep), req_id))

    @app.get("/api/v1/reports/{report_id}")
    async def get_report(report_id: str) -> JSONResponse:
        req_id = str(uuid4())
        rep = store.reports.get(report_id)
        if not rep or not store.can_access(rep):
            return err_json(404, "NOT_FOUND", "Report not found.", req_id)
        return JSONResponse(
            content=envelope({"report": store.public_report(rep), "events": rep["events"]}, req_id)
        )

    @app.patch("/api/v1/reports/{report_id}")
    async def patch_report(
        report_id: str,
        body: dict[str, Any],
        x_csrf_token: str | None = Header(default=None),
        x_mock_mode: str | None = Header(default=None),
    ) -> JSONResponse:
        req_id = str(body.get("request_id") or uuid4())
        if err := _require_csrf(x_csrf_token, req_id):
            return err
        rep = store.reports.get(report_id)
        if not rep or not store.can_access(rep):
            return err_json(404, "NOT_FOUND", "Report not found.", req_id)
        if store.active_actor()["role"] != "volunteer":
            return err_json(403, "ROLE_FORBIDDEN", "Only volunteers can edit drafts.", req_id)
        if rep["state"] not in ("draft", "needs_information"):
            return err_json(
                409, "INVALID_STATE", "Report is not editable in its current state.", req_id
            )
        if (x_mock_mode or "").lower() == "stale_version" or body.get("expected_version") != rep[
            "version"
        ]:
            return err_json(
                409, "STALE_VERSION", "Report changed on server; reload latest data.", req_id
            )

        patch = body.get("fields") or {}
        candidate = dict(rep["fields"])
        field_errors: dict[str, str] = {}
        valid_sources = {s["source_id"] for s in store.sources}
        if "source_id" in patch and patch["source_id"] is not None:
            if patch["source_id"] not in valid_sources:
                field_errors["source_id"] = "Select a valid seeded water source."
            else:
                candidate["source_id"] = patch["source_id"]
        if "sample_id" in patch:
            raw_sid = patch["sample_id"]
            trimmed = raw_sid.strip() if isinstance(raw_sid, str) else ""
            if raw_sid is not None and not (1 <= len(trimmed) <= 40):
                field_errors["sample_id"] = "Sample ID must be 1 to 40 characters."
            else:
                candidate["sample_id"] = trimmed if raw_sid is not None else None
        if "appearance" in patch and patch["appearance"] is not None:
            if patch["appearance"] not in ("blackened", "unchanged", "unclear"):
                field_errors["appearance"] = "Choose blackened, unchanged, or unclear."
            else:
                candidate["appearance"] = patch["appearance"]
        for ts_key in ("collected_at", "observed_at"):
            if ts_key in patch:
                val = patch[ts_key]
                if val is not None and parse_iso(str(val)) is None:
                    field_errors[ts_key] = "Provide a valid ISO-8601 timestamp."
                else:
                    candidate[ts_key] = val
        if candidate.get("collected_at") and candidate.get("observed_at"):
            c_dt = parse_iso(candidate["collected_at"])
            o_dt = parse_iso(candidate["observed_at"])
            if c_dt and o_dt and o_dt < c_dt:
                field_errors["observed_at"] = "Observation time cannot be before collection time."
        if field_errors:
            return err_json(
                422, "VALIDATION_ERROR", "Validation failed.", req_id, field_errors=field_errors
            )

        rep["fields"] = candidate
        rep["missing_fields"] = compute_missing_fields(candidate)
        rep["version"] += 1
        rep["updated_at"] = utc_now_iso()
        return JSONResponse(content=envelope(store.public_report(rep), req_id))

    app.include_router(build_report_router(store))
    return app


app = create_mock_app()
