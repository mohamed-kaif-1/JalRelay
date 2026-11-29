"""Session lookup, cookie-derived CSRF tokens, and browser request policy."""

import base64
import hashlib
import hmac
import sqlite3
from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import Request
from starlette.types import ASGIApp, Receive, Scope, Send

from app.api.errors import ApiError, error_response
from app.contracts import Actor, ErrorCode

SESSION_COOKIE = "jalrelay_session"
CSRF_HEADER = "X-CSRF-Token"
READ_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True)
class SessionActor:
    token_hash: str
    workspace_id: str
    actor: Actor
    csrf_hash: str
    actor_epoch: int


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(session_token: str) -> str:
    digest = hmac.digest(session_token.encode(), b"jalrelay-csrf-v1", "sha256")
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def find_session(connection: sqlite3.Connection, session_token: str | None) -> SessionActor | None:
    if not session_token or len(session_token) > 100:
        return None
    row = connection.execute(
        """
        SELECT s.*, a.role, a.display_name
        FROM sessions AS s
        JOIN actors AS a USING (workspace_id, actor_id)
        WHERE s.token_hash = ?
        """,
        (token_hash(session_token),),
    ).fetchone()
    if row is None:
        return None
    return SessionActor(
        token_hash=row["token_hash"],
        workspace_id=row["workspace_id"],
        actor=Actor(actor_id=row["actor_id"], role=row["role"], display_name=row["display_name"]),
        csrf_hash=row["csrf_hash"],
        actor_epoch=row["actor_epoch"],
    )


def require_actor(
    connection: sqlite3.Connection, request: Request, *, verify_csrf: bool = False
) -> SessionActor:
    session = find_session(connection, request.cookies.get(SESSION_COOKIE))
    if session is None:
        raise ApiError(ErrorCode.ROLE_FORBIDDEN, "Start a demo session.")
    if verify_csrf:
        received = request.headers.getlist(CSRF_HEADER)
        if (
            len(received) != 1
            or len(received[0]) > 100
            or not hmac.compare_digest(token_hash(received[0]), session.csrf_hash)
        ):
            raise ApiError(
                ErrorCode.CSRF_INVALID, "The browser session token is missing or invalid."
            )
    return session


class BrowserBoundary:
    def __init__(self, app: ASGIApp, *, origin: str):
        parsed = urlsplit(origin)
        if (
            parsed.scheme not in {"http", "https"}
            or parsed.hostname is None
            or parsed.username is not None
            or origin != f"{parsed.scheme}://{parsed.netloc}"
        ):
            raise ValueError("JALRELAY_ORIGIN must be an HTTP(S) origin without a path.")
        self.app = app
        self.origin = origin
        self.host = parsed.netloc.lower()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            request = Request(scope)
            hosts = [host.lower() for host in request.headers.getlist("host")]
            origins = request.headers.getlist("origin")
            api_write = (
                request.url.path.startswith("/api/v1/") and request.method not in READ_METHODS
            )
            if hosts != [self.host] or (api_write and origins != [self.origin]):
                response = error_response(
                    request,
                    ApiError(ErrorCode.ORIGIN_FORBIDDEN, "This browser origin is not allowed."),
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
