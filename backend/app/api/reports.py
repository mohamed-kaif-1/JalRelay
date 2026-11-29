"""HTTP routes for typed report creation, correction, confirmation, and review."""

import sqlite3
from collections.abc import Callable
from datetime import datetime
from json import JSONDecodeError
from typing import TypeVar

from fastapi import APIRouter, Request
from pydantic import BaseModel, ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.audio import request_media_type
from app.api.errors import ApiError, body_validation, request_id_for
from app.api.voice import speech, voice_submit
from app.contract_requests import (
    ButtonSubmitRequest,
    ConfirmationRequest,
    CreateReportRequest,
    PatchReportRequest,
    ReviewRequest,
    SessionRequest,
)
from app.contracts import (
    Confirmation,
    ErrorCode,
    Receipt,
    Report,
    ReportDetail,
    ReportState,
    SuccessEnvelope,
    UUIDString,
)
from app.core import confirmation, reports
from app.core.operations import fingerprint, get_operation, save_operation
from app.core.security import SESSION_COOKIE, SessionActor, require_actor

router = APIRouter()
Result = TypeVar("Result", bound=BaseModel)


def report_mutation(  # noqa: UP047
    request: Request,
    body: SessionRequest,
    operation: str,
    model: type[Result],
    apply: Callable[[sqlite3.Connection, SessionActor, datetime], Result],
    report_id: str | None = None,
) -> SuccessEnvelope[Result]:
    request.state.request_id = body.request_id
    payload_hash = fingerprint(
        {
            "report_id": report_id,
            **body.model_dump(mode="json", exclude={"request_id"}, exclude_unset=True),
        }
    )
    with request.app.state.database.transaction(write=True) as connection:
        actor = require_actor(connection, request, verify_csrf=True)
        replay = get_operation(connection, actor, body.request_id, operation, payload_hash)
        if replay is not None:
            data = model.model_validate_json(replay["response_json"])
        else:
            data = apply(connection, actor, datetime.now(request.app.state.timezone))
            save_operation(connection, actor, body.request_id, operation, payload_hash, data)
    return SuccessEnvelope(data=data, request_id=body.request_id)


@router.post("/reports")
def create_report(body: CreateReportRequest, request: Request) -> SuccessEnvelope[Report]:
    return report_mutation(request, body, "create_report", Report, reports.create_report)


@router.get("/reports")
def list_reports(
    request: Request, state: ReportState | None = None
) -> SuccessEnvelope[list[Report]]:
    with request.app.state.database.transaction() as connection:
        actor = require_actor(connection, request)
        data = reports.list_reports(connection, actor, state)
    return SuccessEnvelope(data=data, request_id=request_id_for(request))


@router.get("/reports/{id}")
def report_detail(id: UUIDString, request: Request) -> SuccessEnvelope[ReportDetail]:
    with request.app.state.database.transaction() as connection:
        actor = require_actor(connection, request)
        data = reports.report_detail(connection, actor, id)
    return SuccessEnvelope(data=data, request_id=request_id_for(request))


@router.patch("/reports/{id}")
def patch_report(
    id: UUIDString, body: PatchReportRequest, request: Request
) -> SuccessEnvelope[Report]:
    def apply(connection: sqlite3.Connection, actor: SessionActor, now: datetime) -> Report:
        return reports.patch_report(connection, actor, id, body.expected_version, body.fields, now)

    return report_mutation(request, body, "patch_report", Report, apply, id)


@router.post("/reports/{id}/confirmation")
async def confirm_report(
    id: UUIDString, body: ConfirmationRequest, request: Request
) -> SuccessEnvelope[Confirmation]:
    request.state.request_id = body.request_id
    data, actor = await run_in_threadpool(store_confirmation, id, body, request)
    if request.app.state.voice_gateway is not None:
        try:
            with request.app.state.voice_limits.one_turn(actor):
                reply = await speech(request, actor, data.summary)
        except ApiError:
            reply = data.summary.model_copy(update={"speech_status": "unavailable"})
        data = data.model_copy(update={"summary": reply})
    return SuccessEnvelope(data=data, request_id=body.request_id)


def store_confirmation(
    report_id: str, body: ConfirmationRequest, request: Request
) -> tuple[Confirmation, SessionActor]:
    with request.app.state.database.transaction(write=True) as connection:
        actor = require_actor(connection, request, verify_csrf=True)
        data = confirmation.create_confirmation(
            connection,
            actor,
            report_id,
            body.expected_version,
            body.language,
            request.app.state.presenter,
            datetime.now(request.app.state.timezone),
            request_id=body.request_id,
            session_secret=request.cookies[SESSION_COOKIE],
        )
    return data, actor


@router.post("/reports/{id}/submit")
async def submit_report(id: UUIDString, request: Request) -> SuccessEnvelope[Receipt]:
    media_type = request_media_type(request)
    if media_type == "multipart/form-data":
        return await voice_submit(id, request)
    if media_type != "application/json":
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Submit with JSON or a WAV recording.")
    try:
        raw = await request.json()
    except (JSONDecodeError, UnicodeDecodeError) as error:
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Send valid JSON.") from error
    try:
        body = ButtonSubmitRequest.model_validate(raw)
    except ValidationError as error:
        raise body_validation(error, raw) from error
    request.state.request_id = body.request_id
    data = await run_in_threadpool(store_button_submission, id, body, request)
    return SuccessEnvelope(data=data, request_id=body.request_id)


def store_button_submission(report_id: str, body: ButtonSubmitRequest, request: Request) -> Receipt:
    with request.app.state.database.transaction(write=True) as connection:
        actor = require_actor(connection, request, verify_csrf=True)
        return confirmation.submit_report(
            connection,
            actor,
            report_id,
            body.expected_version,
            body.token,
            body.request_id,
            datetime.now(request.app.state.timezone),
        )


@router.post("/reports/{id}/review")
def review_report(id: UUIDString, body: ReviewRequest, request: Request) -> SuccessEnvelope[Report]:
    def apply(connection: sqlite3.Connection, actor: SessionActor, now: datetime) -> Report:
        return reports.review_report(
            connection, actor, id, body.expected_version, body.action, body.reason, now
        )

    return report_mutation(request, body, "review_report", Report, apply, id)
