"""Atomic request-ID reservation and replay for scoped mutations."""

import hashlib
import json
import sqlite3

from pydantic import BaseModel

from app.api.errors import ApiError
from app.contracts import ErrorCode
from app.core.security import SessionActor


def fingerprint(payload: object) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def get_operation(
    connection: sqlite3.Connection,
    actor: SessionActor,
    request_id: str,
    operation: str,
    payload_hash: str,
) -> sqlite3.Row | None:
    row = connection.execute(
        """
        SELECT operation, payload_hash, response_json FROM request_operations
        WHERE workspace_id = ? AND actor_id = ? AND request_id = ?
        """,
        (actor.workspace_id, actor.actor.actor_id, request_id.lower()),
    ).fetchone()
    if row is not None and (row["operation"] != operation or row["payload_hash"] != payload_hash):
        raise ApiError(ErrorCode.REQUEST_ID_REUSED, "This request ID has already been used.")
    return row


def save_operation(
    connection: sqlite3.Connection,
    actor: SessionActor,
    request_id: str,
    operation: str,
    payload_hash: str,
    response: BaseModel | None = None,
) -> None:
    connection.execute(
        """
        INSERT INTO request_operations
            (workspace_id, actor_id, request_id, operation, payload_hash, response_json)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (workspace_id, actor_id, request_id) DO UPDATE
        SET response_json = excluded.response_json
        WHERE request_operations.operation = excluded.operation
            AND request_operations.payload_hash = excluded.payload_hash
            AND request_operations.response_json = 'null'
        """,
        (
            actor.workspace_id,
            actor.actor.actor_id,
            request_id.lower(),
            operation,
            payload_hash,
            response.model_dump_json() if response is not None else "null",
        ),
    )
