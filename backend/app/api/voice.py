"""Voice routes. Provider results remain proposals until an authorized write."""

import base64
import sqlite3
from datetime import datetime

from fastapi import APIRouter, Request

from app.api.audio import Recording, read_recording
from app.api.errors import ApiError
from app.contract_requests import LookupTurnRequest, ReportTurnRequest, VoiceSubmitRequest
from app.contracts import (
    AudioOutput,
    ErrorCode,
    Extraction,
    FieldIssue,
    Language,
    LookupTurnResult,
    Receipt,
    Reply,
    SuccessEnvelope,
    Transcript,
    TurnContext,
    TurnResult,
    UUIDString,
    VoiceGateway,
)
from app.core import confirmation, lookup, reports
from app.core.operations import fingerprint, get_operation, save_operation
from app.core.security import SessionActor, require_actor
from app.storage.seeds import list_sources

router = APIRouter()


def snapshot(request: Request) -> SessionActor:
    with request.app.state.database.transaction() as connection:
        return require_actor(connection, request, verify_csrf=True)


def require_snapshot(
    connection: sqlite3.Connection, request: Request, previous: SessionActor
) -> SessionActor:
    current = require_actor(connection, request, verify_csrf=True)
    if current != previous:
        raise ApiError(
            ErrorCode.STALE_VERSION, "The active actor changed during the voice request."
        )
    return current


def require_gateway(request: Request) -> VoiceGateway:
    gateway = request.app.state.voice_gateway
    if gateway is None:
        raise ApiError(ErrorCode.KEY_NOT_SET, "Voice is unavailable. Use the typed form.")
    return gateway


def voice_hash(
    body: ReportTurnRequest | LookupTurnRequest | VoiceSubmitRequest,
    recording: Recording,
    report_id: str | None = None,
) -> str:
    return fingerprint(
        {
            "report_id": report_id,
            "audio_sha256": recording.payload_hash,
            **body.model_dump(mode="json", exclude={"audio", "request_id"}),
        }
    )


async def transcribe(
    request: Request, actor: SessionActor, recording: Recording, language: Language
) -> str:
    gateway = require_gateway(request)

    async def call() -> Transcript:
        return Transcript.model_validate(await gateway.transcribe(recording.audio, language))

    result = await request.app.state.voice_limits.invoke(actor, "sarvam", "transcribe", call)
    return result.text


async def extract(
    request: Request, actor: SessionActor, transcript: str, context: TurnContext
) -> Extraction:
    gateway = require_gateway(request)

    async def call() -> Extraction:
        return Extraction.model_validate(await gateway.extract(transcript, context))

    return await request.app.state.voice_limits.invoke(actor, "gemini", "extract", call)


async def speech(request: Request, actor: SessionActor, reply: Reply) -> Reply:
    try:
        gateway = require_gateway(request)

        async def call() -> AudioOutput:
            return AudioOutput.model_validate(
                await gateway.synthesize(reply.speech_text, reply.language)
            )

        audio = await request.app.state.voice_limits.invoke(actor, "sarvam", "synthesize", call)
    except ApiError:
        return reply.model_copy(update={"speech_status": "unavailable"})
    return reply.model_copy(
        update={
            "speech_status": "ready",
            "audio_base64": base64.b64encode(audio.content).decode("ascii"),
            "audio_mime": audio.mime,
        }
    )


@router.post("/reports/{id}/turns")
async def report_turn(id: UUIDString, request: Request) -> SuccessEnvelope[TurnResult]:
    actor = snapshot(request)
    services = request.app.state
    operation = "report_turn"
    with services.voice_limits.one_turn(actor):
        body, recording = await read_recording(request, ReportTurnRequest)
        payload_hash = voice_hash(body, recording, id)
        now = datetime.now(services.timezone)
        with services.database.transaction(write=True) as connection:
            require_snapshot(connection, request, actor)
            replay = get_operation(connection, actor, body.request_id, operation, payload_hash)
            if replay is not None and replay["response_json"] != "null":
                cached = TurnResult.model_validate_json(replay["response_json"])
                return SuccessEnvelope(data=cached, request_id=body.request_id)
            report = reports.editable_report(connection, actor, id, body.expected_version)
            context = TurnContext(
                language=body.language,
                local_date=now.date(),
                sources=list_sources(connection),
                current_fields=report.fields,
            )
            require_gateway(request)
            if replay is None:
                save_operation(connection, actor, body.request_id, operation, payload_hash)

        transcript = await transcribe(request, actor, recording, body.language)
        with services.database.transaction() as connection:
            require_snapshot(connection, request, actor)
            reports.editable_report(connection, actor, id, body.expected_version)
        proposal = await extract(request, actor, transcript, context)
        with services.database.transaction(write=True) as connection:
            require_snapshot(connection, request, actor)
            report, issues = reports.apply_voice_patch(
                connection, actor, id, body.expected_version, proposal, now
            )
            if proposal.intent not in {"update", "cancel"}:
                issues.append(
                    FieldIssue(
                        field="speech", code="UNCLEAR", message="Clarify the report details."
                    )
                )
            fields = list(dict.fromkeys([issue.field for issue in issues] + report.missing_fields))
            if proposal.intent == "cancel":
                message_key = "turn_cancelled"
            else:
                message_key = "turn_clarify" if fields else "turn_applied"
            values = {
                "report": report,
                "issues": issues,
                "fields": fields,
            }
            reply = services.presenter.render_reply(message_key, values, body.language)
            cached = TurnResult(transcript="", report=report, issues=issues, reply=reply)
            save_operation(connection, actor, body.request_id, operation, payload_hash, cached)
        data = cached.model_copy(
            update={"transcript": transcript, "reply": await speech(request, actor, reply)}
        )
    return SuccessEnvelope(data=data, request_id=body.request_id)


@router.post("/lookup/turns")
async def lookup_turn(request: Request) -> SuccessEnvelope[LookupTurnResult]:
    actor = snapshot(request)
    services = request.app.state
    operation = "lookup_turn"
    with services.voice_limits.one_turn(actor):
        body, recording = await read_recording(request, LookupTurnRequest)
        payload_hash = voice_hash(body, recording)
        now = datetime.now(services.timezone)
        with services.database.transaction(write=True) as connection:
            require_snapshot(connection, request, actor)
            replay = get_operation(connection, actor, body.request_id, operation, payload_hash)
            if replay is not None and replay["response_json"] != "null":
                cached = LookupTurnResult.model_validate_json(replay["response_json"])
                return SuccessEnvelope(data=cached, request_id=body.request_id)
            context = TurnContext(
                language=body.language, local_date=now.date(), sources=list_sources(connection)
            )
            require_gateway(request)
            if replay is None:
                save_operation(connection, actor, body.request_id, operation, payload_hash)
        transcript = await transcribe(request, actor, recording, body.language)
        with services.database.transaction() as connection:
            require_snapshot(connection, request, actor)
        proposal = await extract(request, actor, transcript, context)
        with services.database.transaction(write=True) as connection:
            require_snapshot(connection, request, actor)
            selectors = proposal.lookup
            if (
                proposal.intent != "lookup"
                or selectors is None
                or proposal.ambiguous_fields
                or (selectors.report_id is None and selectors.sample_id is None)
            ):
                raise ApiError(
                    ErrorCode.VALIDATION_ERROR, "Say the report ID or sample ID to look up."
                )
            matches = lookup.find_reports(connection, actor, selectors, services.timezone)
            outstanding = (
                lookup.outstanding_request(connection, actor, matches[0])
                if len(matches) == 1
                else None
            )
            reply = lookup.lookup_reply(
                matches, body.language, services.presenter, outstanding=outstanding
            )
            cached = LookupTurnResult(
                transcript="", kind=lookup.lookup_kind(matches), matches=matches, reply=reply
            )
            save_operation(connection, actor, body.request_id, operation, payload_hash, cached)
        data = cached.model_copy(
            update={"transcript": transcript, "reply": await speech(request, actor, reply)}
        )
    return SuccessEnvelope(data=data, request_id=body.request_id)


async def voice_submit(id: str, request: Request) -> SuccessEnvelope[Receipt]:
    actor = snapshot(request)
    services = request.app.state
    with services.voice_limits.one_turn(actor):
        body, recording = await read_recording(request, VoiceSubmitRequest)
        payload_hash = voice_hash(body, recording, id)
        now = datetime.now(services.timezone)
        with services.database.transaction(write=True) as connection:
            require_snapshot(connection, request, actor)
            receipt = confirmation.existing_receipt(
                connection,
                actor,
                id,
                body.expected_version,
                body.token,
                body.request_id,
                now,
                payload_hash=payload_hash,
            )
            if receipt is None:
                require_gateway(request)
                save_operation(connection, actor, body.request_id, "submit_report", payload_hash)
        if receipt is None:
            transcript = await transcribe(request, actor, recording, body.language)
            if not confirmation.is_affirmation(transcript, body.language):
                raise ApiError(
                    ErrorCode.CONFIRMATION_INVALID,
                    "Use one of the displayed approval phrases without corrections.",
                )
        with services.database.transaction(write=True) as connection:
            require_snapshot(connection, request, actor)
            result = confirmation.submit_report(
                connection,
                actor,
                id,
                body.expected_version,
                body.token,
                body.request_id,
                datetime.now(services.timezone),
                payload_hash=payload_hash,
            )
    return SuccessEnvelope(data=result, request_id=body.request_id)
