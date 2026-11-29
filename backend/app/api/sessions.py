"""Synthetic workspaces, active actor selection, and the source catalog."""

import sqlite3
from datetime import UTC, datetime
from secrets import token_urlsafe

from fastapi import APIRouter, Request, Response

from app.api.errors import ApiError, request_id_for
from app.contract_requests import SessionRequest, SwitchActorRequest
from app.contracts import Actor, ErrorCode, SessionResult, Source, SuccessEnvelope
from app.core.operations import fingerprint, get_operation, save_operation
from app.core.security import SESSION_COOKIE, csrf_token, find_session, require_actor, token_hash
from app.storage.seeds import DEFAULT_ACTOR_ID, create_workspace, list_sources

router = APIRouter()


def session_result(
    connection: sqlite3.Connection, request: Request, session_token: str
) -> SessionResult:
    session = find_session(connection, session_token)
    if session is None:
        raise ApiError(ErrorCode.ROLE_FORBIDDEN, "Start a demo session.")
    rows = connection.execute(
        """
        SELECT actor_id, role, display_name FROM actors WHERE workspace_id = ?
        ORDER BY role = 'coordinator', actor_id
        """,
        (session.workspace_id,),
    )
    return SessionResult(
        actors=[Actor(**dict(row)) for row in rows],
        active_actor=session.actor,
        csrf_token=csrf_token(session_token),
        provider_capabilities=request.app.state.provider_capabilities,
    )


def set_cookie(response: Response, request: Request, session_token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        session_token,
        secure=request.app.state.settings.origin.startswith("https://"),
        httponly=True,
        samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"


@router.post("/sessions")
def create_session(
    body: SessionRequest, request: Request, response: Response
) -> SuccessEnvelope[SessionResult]:
    request.state.request_id = body.request_id
    session_token = request.cookies.get(SESSION_COOKIE)
    with request.app.state.database.transaction(write=True) as connection:
        if find_session(connection, session_token) is None:
            session_token = token_urlsafe(32)
            now = datetime.now(UTC).isoformat()
            workspace_id = create_workspace(connection, now)
            connection.execute(
                """
                INSERT INTO sessions (token_hash, workspace_id, actor_id, csrf_hash, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    token_hash(session_token),
                    workspace_id,
                    DEFAULT_ACTOR_ID,
                    token_hash(csrf_token(session_token)),
                    now,
                ),
            )
        data = session_result(connection, request, session_token)
    set_cookie(response, request, session_token)
    return SuccessEnvelope(data=data, request_id=body.request_id)


@router.post("/sessions/actor")
def switch_actor(
    body: SwitchActorRequest, request: Request, response: Response
) -> SuccessEnvelope[SessionResult]:
    request.state.request_id = body.request_id
    payload_hash = fingerprint({"actor_id": body.actor_id})
    with request.app.state.database.transaction(write=True) as connection:
        session = require_actor(connection, request, verify_csrf=True)
        replay = get_operation(connection, session, body.request_id, "switch_actor", payload_hash)
        if replay is None:
            target = connection.execute(
                "SELECT 1 FROM actors WHERE workspace_id = ? AND actor_id = ?",
                (session.workspace_id, body.actor_id),
            ).fetchone()
            if target is None:
                raise ApiError(ErrorCode.NOT_FOUND, "Actor not found.")
            if session.actor.actor_id != body.actor_id:
                connection.execute(
                    "UPDATE sessions SET actor_id = ?, actor_epoch = actor_epoch + 1 WHERE token_hash = ?",
                    (body.actor_id, session.token_hash),
                )
            save_operation(connection, session, body.request_id, "switch_actor", payload_hash)
        session_token = request.cookies[SESSION_COOKIE]
        data = session_result(connection, request, session_token)
    set_cookie(response, request, session_token)
    return SuccessEnvelope(data=data, request_id=body.request_id)


@router.get("/sources")
def sources(request: Request) -> SuccessEnvelope[list[Source]]:
    with request.app.state.database.transaction() as connection:
        require_actor(connection, request)
        data = list_sources(connection)
    return SuccessEnvelope(data=data, request_id=request_id_for(request))
