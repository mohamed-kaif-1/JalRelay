"""Typed lookup of authoritative report state."""

from fastapi import APIRouter, Request

from app.contract_requests import LookupRequest
from app.contracts import LookupResult, SuccessEnvelope
from app.core import lookup
from app.core.security import require_actor

router = APIRouter()


@router.post("/lookup")
def lookup_report(body: LookupRequest, request: Request) -> SuccessEnvelope[LookupResult]:
    request.state.request_id = body.request_id
    with request.app.state.database.transaction() as connection:
        actor = require_actor(connection, request, verify_csrf=True)
        matches = lookup.find_reports(connection, actor, body, request.app.state.timezone)
        outstanding = (
            lookup.outstanding_request(connection, actor, matches[0]) if len(matches) == 1 else None
        )
    reply = lookup.lookup_reply(
        matches, body.language, request.app.state.presenter, outstanding=outstanding
    )
    data = LookupResult(
        kind=lookup.lookup_kind(matches),
        matches=matches,
        reply=reply,
    )
    return SuccessEnvelope(data=data, request_id=body.request_id)
