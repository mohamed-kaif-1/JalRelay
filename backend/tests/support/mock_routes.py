"""Report turn, confirmation, submit, review, and lookup routes for D2 mock_app."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, File, Form, Header, Request, UploadFile
from fastapi.responses import JSONResponse

from tests.support.fixtures import envelope, error_envelope
from tests.support.mock_state import (
    VOICE_AFFIRMATIONS,
    MockStore,
    build_reply,
    compute_missing_fields,
    normalize_affirmation,
    utc_now_iso,
)


def parse_iso(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return None


def err_json(
    status: int,
    code: str,
    message: str,
    request_id: str,
    *,
    field_errors: dict[str, str] | None = None,
    retryable: bool = False,
) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content=error_envelope(
            code, message, request_id, field_errors=field_errors, retryable=retryable
        ),
    )


def build_report_router(store: MockStore) -> APIRouter:
    router = APIRouter(prefix="/api/v1")

    def _csrf(csrf: str | None, req_id: str) -> JSONResponse | None:
        if csrf != store.csrf_token:
            return err_json(403, "CSRF_INVALID", "Missing or invalid CSRF token.", req_id)
        return None

    def _mode(header_mode: str | None) -> str:
        return (header_mode or "").strip().lower()

    @router.post("/reports/{report_id}/turns")
    async def voice_turn(
        report_id: str,
        audio: Annotated[UploadFile, File(...)],
        expected_version: int = Form(...),
        request_id: str = Form(...),
        language: str = Form("en"),
        x_csrf_token: str | None = Header(default=None),
        x_mock_mode: str | None = Header(default=None),
    ) -> JSONResponse:
        if err := _csrf(x_csrf_token, request_id):
            return err
        rep = store.reports.get(report_id)
        if not rep or not store.can_access(rep):
            return err_json(404, "NOT_FOUND", "Report not found.", request_id)
        mode = _mode(x_mock_mode)
        raw_audio = await audio.read()
        if len(raw_audio) > 5 * 1024 * 1024:
            return err_json(413, "AUDIO_TOO_LARGE", "Recording exceeds 5 MiB limit.", request_id)
        if store.no_key or mode == "no_key":
            return err_json(
                503, "KEY_NOT_SET", "Voice provider keys are not configured.", request_id
            )
        if mode == "quota":
            return err_json(429, "USAGE_LIMIT", "Provider usage limit reached.", request_id)
        if mode == "timeout":
            return err_json(
                504, "PROVIDER_TIMEOUT", "Voice provider timed out.", request_id, retryable=True
            )
        if mode == "stale_version" or expected_version != rep["version"]:
            return err_json(
                409, "STALE_VERSION", "Report changed on server; reload latest data.", request_id
            )

        issues: list[dict[str, str]] = []
        tts_fail = mode == "tts_fail"
        if mode == "xss_transcript":
            transcript = "<script>window.__xss=1</script> Sample 0072 blackened"
            rep["fields"]["sample_id"] = "0072"
            rep["fields"]["appearance"] = "blackened"
        elif mode == "ambiguity":
            transcript = (
                "School tap sample 0072 yesterday morning 7 am observed today 8 am blackened"
            )
            rep["fields"]["sample_id"] = "0072"
            rep["fields"]["appearance"] = "blackened"
            rep["fields"]["collected_at"] = "2026-11-27T01:30:00Z"
            rep["fields"]["observed_at"] = "2026-11-28T02:30:00Z"
            issues.append(
                {
                    "field": "source_id",
                    "code": "AMBIGUOUS_SOURCE",
                    "message": "Multiple school taps match: choose School Kitchen Tap or School Entrance Tap.",
                }
            )
        else:
            transcript = (
                "Sample 0072 at School Entrance Tap, collected yesterday 7 am, "
                "observed today 8 am, blackened"
            )
            rep["fields"]["source_id"] = "src_school_entrance"
            rep["fields"]["sample_id"] = "0072"
            rep["fields"]["appearance"] = "blackened"
            rep["fields"]["collected_at"] = "2026-11-27T01:30:00Z"
            rep["fields"]["observed_at"] = "2026-11-28T02:30:00Z"

        rep["missing_fields"] = compute_missing_fields(rep["fields"])
        rep["version"] += 1
        rep["updated_at"] = utc_now_iso()
        reply = build_reply(
            "clarify_source" if issues else "draft_updated",
            language,
            issues[0]["message"]
            if issues
            else "Updated sample 0072. Ready to confirm when complete.",
            tts_fail=tts_fail,
        )
        return JSONResponse(
            content=envelope(
                {
                    "transcript": transcript,
                    "report": store.public_report(rep),
                    "issues": issues,
                    "reply": reply,
                },
                request_id,
            )
        )

    @router.post("/reports/{report_id}/confirmation")
    async def create_confirmation(
        report_id: str,
        body: dict[str, Any],
        x_csrf_token: str | None = Header(default=None),
        x_mock_mode: str | None = Header(default=None),
    ) -> JSONResponse:
        req_id = str(body.get("request_id") or uuid4())
        if err := _csrf(x_csrf_token, req_id):
            return err
        rep = store.reports.get(report_id)
        if not rep or not store.can_access(rep):
            return err_json(404, "NOT_FOUND", "Report not found.", req_id)
        if body.get("expected_version") != rep["version"]:
            return err_json(
                409, "STALE_VERSION", "Report changed; reload before confirming.", req_id
            )
        if rep["missing_fields"]:
            return err_json(
                422, "VALIDATION_ERROR", "Complete all required fields before confirmation.", req_id
            )
        lang = str(body.get("language") or "en")
        tts_fail = _mode(x_mock_mode) == "tts_fail" or store.no_key
        return JSONResponse(
            content=envelope(store.issue_confirmation(rep, lang, tts_fail=tts_fail), req_id)
        )

    @router.post("/reports/{report_id}/submit")
    async def submit_report(
        report_id: str,
        request: Request,
        x_csrf_token: str | None = Header(default=None),
        x_mock_mode: str | None = Header(default=None),
    ) -> JSONResponse:
        ctype = request.headers.get("content-type", "")
        if "multipart/form-data" in ctype:
            form = await request.form()
            req_id = str(form.get("request_id") or uuid4())
            token = str(form.get("token") or "")
            expected_version = int(form.get("expected_version") or 0)
            method = str(form.get("confirmation_method") or "voice")
            spoken_text = str(form.get("mock_spoken_text") or "yes submit")
        else:
            body = await request.json()
            req_id = str(body.get("request_id") or uuid4())
            token = str(body.get("token") or "")
            expected_version = int(body.get("expected_version") or 0)
            method = str(body.get("confirmation_method") or "button")
            spoken_text = ""

        if err := _csrf(x_csrf_token, req_id):
            return err
        idem_payload = {
            "report_id": report_id,
            "token": token,
            "expected_version": expected_version,
            "method": method,
        }
        if hit := store.check_idempotency("submit", req_id, idem_payload):
            status, cached = hit
            if status == 409:
                return err_json(409, cached["code"], cached["message"], req_id)
            return JSONResponse(status_code=status, content=envelope(cached, req_id))

        rep = store.reports.get(report_id)
        if not rep or not store.can_access(rep):
            return err_json(404, "NOT_FOUND", "Report not found.", req_id)
        if (report_id, expected_version) in store.receipts:
            receipt = store.receipts[(report_id, expected_version)]
            store.save_idempotency("submit", req_id, idem_payload, 200, receipt)
            return JSONResponse(content=envelope(receipt, req_id))

        conf = store.confirmations.get(token)
        if (
            not conf
            or conf["report_id"] != report_id
            or conf["report_version"] != rep["version"]
            or expected_version != rep["version"]
        ):
            return err_json(
                409, "CONFIRMATION_INVALID", "Confirmation token is stale or invalid.", req_id
            )
        if method == "voice":
            if store.no_key or _mode(x_mock_mode) == "no_key":
                return err_json(
                    503, "KEY_NOT_SET", "Voice provider keys are not configured.", req_id
                )
            if normalize_affirmation(spoken_text) not in VOICE_AFFIRMATIONS:
                return err_json(
                    409,
                    "CONFIRMATION_INVALID",
                    "Spoken phrase was not an exact confirmation.",
                    req_id,
                )

        prev_state = rep["state"]
        rep["state"] = "submitted"
        rep["coordinator_id"] = "coord_meera"
        rep["submission_round"] += 1
        rep["version"] += 1
        now = utc_now_iso()
        rep["updated_at"] = now
        evt = {
            "event_id": f"evt-{uuid4().hex[:8]}",
            "actor_id": store.active_actor_id,
            "actor_name": store.active_actor()["display_name"],
            "action": "submit",
            "occurred_at": now,
            "previous_state": prev_state,
            "new_state": "submitted",
            "reason": None,
            "submission_round": rep["submission_round"],
        }
        rep["events"].append(evt)
        rep["latest_event"] = evt
        receipt = {
            "report_id": report_id,
            "submission_round": rep["submission_round"],
            "submitted_at": now,
            "state": "submitted",
        }
        store.receipts[(report_id, expected_version)] = receipt
        store.save_idempotency("submit", req_id, idem_payload, 200, receipt)
        return JSONResponse(content=envelope(receipt, req_id))

    @router.post("/reports/{report_id}/review")
    async def review_report(
        report_id: str, body: dict[str, Any], x_csrf_token: str | None = Header(default=None)
    ) -> JSONResponse:
        req_id = str(body.get("request_id") or uuid4())
        if err := _csrf(x_csrf_token, req_id):
            return err
        if store.active_actor()["role"] != "coordinator":
            return err_json(
                403, "ROLE_FORBIDDEN", "Only coordinators can review submitted reports.", req_id
            )
        rep = store.reports.get(report_id)
        if not rep or not store.can_access(rep):
            return err_json(404, "NOT_FOUND", "Report not found.", req_id)
        if body.get("expected_version") != rep["version"]:
            return err_json(
                409, "STALE_VERSION", "Report changed; reload before reviewing.", req_id
            )
        if rep["state"] != "submitted":
            return err_json(409, "INVALID_STATE", "Only submitted reports can be reviewed.", req_id)

        action = body.get("action")
        reason = (body.get("reason") or "").strip() if body.get("reason") is not None else ""
        if action == "request_information" and not reason:
            return err_json(
                422,
                "VALIDATION_ERROR",
                "Reason is required when requesting information.",
                req_id,
                field_errors={"reason": "Provide a clear reason for the volunteer."},
            )
        if action not in ("accept", "request_information"):
            return err_json(422, "VALIDATION_ERROR", "Unsupported review action.", req_id)

        new_state = "accepted" if action == "accept" else "needs_information"
        rep["state"] = new_state
        rep["version"] += 1
        now = utc_now_iso()
        rep["updated_at"] = now
        evt = {
            "event_id": f"evt-{uuid4().hex[:8]}",
            "actor_id": store.active_actor_id,
            "actor_name": store.active_actor()["display_name"],
            "action": action,
            "occurred_at": now,
            "previous_state": "submitted",
            "new_state": new_state,
            "reason": reason or None,
            "submission_round": rep["submission_round"],
        }
        rep["events"].append(evt)
        rep["latest_event"] = evt
        return JSONResponse(content=envelope(store.public_report(rep), req_id))

    @router.post("/lookup")
    async def lookup_reports(
        body: dict[str, Any],
        x_csrf_token: str | None = Header(default=None),
        x_mock_mode: str | None = Header(default=None),
    ) -> JSONResponse:
        req_id = str(body.get("request_id") or uuid4())
        if err := _csrf(x_csrf_token, req_id):
            return err
        sample_id = (body.get("sample_id") or "").strip()
        report_id = (body.get("report_id") or "").strip()
        if not sample_id and not report_id:
            return err_json(422, "VALIDATION_ERROR", "Provide sample_id or report_id.", req_id)
        matches = [
            store.public_report(r)
            for r in store.reports.values()
            if store.can_access(r)
            and (
                (sample_id and r["fields"].get("sample_id") == sample_id)
                or (report_id and r["report_id"] == report_id)
            )
        ]
        kind = "none" if not matches else ("one" if len(matches) == 1 else "multiple")
        lang = str(body.get("language") or "en")
        msgs = {
            "none": f"No matching report found for {sample_id or report_id}.",
            "multiple": f"Found {len(matches)} matching reports.",
        }
        msg = msgs.get(kind) or f"Report {matches[0]['report_id']} is {matches[0]['state']}."
        reply = build_reply(
            f"lookup_{kind}", lang, msg, tts_fail=_mode(x_mock_mode) == "tts_fail" or store.no_key
        )
        return JSONResponse(
            content=envelope({"kind": kind, "matches": matches, "reply": reply}, req_id)
        )

    @router.post("/lookup/turns")
    async def lookup_voice_turn(
        audio: Annotated[UploadFile, File(...)],
        request_id: str = Form(...),
        language: str = Form("en"),
        x_csrf_token: str | None = Header(default=None),
        x_mock_mode: str | None = Header(default=None),
    ) -> JSONResponse:
        if err := _csrf(x_csrf_token, request_id):
            return err
        await audio.read()
        if store.no_key or _mode(x_mock_mode) == "no_key":
            return err_json(
                503, "KEY_NOT_SET", "Voice provider keys are not configured.", request_id
            )
        matches = [
            store.public_report(r)
            for r in store.reports.values()
            if store.can_access(r) and r["fields"].get("sample_id") == "0072"
        ]
        kind = "none" if not matches else ("one" if len(matches) == 1 else "multiple")
        reply = build_reply(
            f"lookup_{kind}", language, f"Sample 0072 lookup returned {len(matches)} match(es)."
        )
        body = {
            "kind": kind,
            "matches": matches,
            "reply": reply,
            "transcript": "What happened to sample 0072?",
        }
        return JSONResponse(content=envelope(body, request_id))

    return router
