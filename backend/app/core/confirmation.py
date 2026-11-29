"""Version-bound confirmations and idempotent, atomic submission receipts."""

import hmac
import sqlite3
from datetime import datetime, timedelta
from unicodedata import normalize

from app.api.errors import ApiError
from app.contracts import Confirmation, ErrorCode, Language, Presenter, Receipt, Report
from app.core.operations import fingerprint, get_operation, save_operation
from app.core.reports import change_report, check_editable, owned_report, utc_stamp
from app.core.security import SessionActor, token_hash
from app.storage.seeds import list_sources

AFFIRMATIONS = {
    "en": ("yes submit", "submit report"),
    "ta": ("ஆம் சமர்ப்பிக்கவும்", "சமர்ப்பிக்கவும்"),
    "tanglish": ("aama submit pannu", "submit pannunga"),
}
TOKEN_LIFETIME = timedelta(minutes=5)


def is_affirmation(transcript: str, language: Language) -> bool:
    text = " ".join(normalize("NFC", transcript).casefold().split())
    while text and text[-1] in ".?!…।॥":
        text = text[:-1].rstrip()
    return text in AFFIRMATIONS[language]


def create_confirmation(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report_id: str,
    expected_version: int,
    language: Language,
    presenter: Presenter,
    now: datetime,
    *,
    request_id: str,
    session_secret: str,
) -> Confirmation:
    report = owned_report(connection, actor, report_id)
    payload_hash = fingerprint(
        {"report_id": report.report_id, "version": expected_version, "language": language}
    )
    operation = get_operation(connection, actor, request_id, "confirm_report", payload_hash)
    check_editable(report, expected_version)
    _require_complete(report)
    token = _request_token(session_secret, actor, report.report_id, request_id)
    digest = token_hash(token)
    if operation is None:
        expires_at = now + TOKEN_LIFETIME
        connection.execute(
            """
            INSERT INTO confirmations (workspace_id, token_hash, actor_id, report_id, report_version, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                actor.workspace_id,
                digest,
                actor.actor.actor_id,
                report.report_id,
                report.version,
                utc_stamp(expires_at),
            ),
        )
        save_operation(connection, actor, request_id, "confirm_report", payload_hash)
    else:
        row = _confirmation(connection, actor, report.report_id, expected_version, digest)
        if row is None or datetime.fromisoformat(row["expires_at"]) <= now:
            raise _invalid_confirmation()
        expires_at = datetime.fromisoformat(row["expires_at"])

    source = next(
        source for source in list_sources(connection) if source.source_id == report.fields.source_id
    )
    summary = presenter.render_reply(
        "confirmation_summary",
        {
            "report": report,
            "source_name": getattr(source.display_names, language),
            "affirmations": AFFIRMATIONS[language],
            "local_timezone": now.tzinfo,
        },
        language,
    )
    return Confirmation(
        token=token, report_version=report.version, expires_at=expires_at, summary=summary
    )


def submit_report(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report_id: str,
    expected_version: int,
    token: str,
    request_id: str,
    now: datetime,
    *,
    payload_hash: str | None = None,
) -> Receipt:
    report = owned_report(connection, actor, report_id)
    digest = token_hash(token)
    request_hash = payload_hash or _button_fingerprint(report, expected_version, digest)
    operation = get_operation(connection, actor, request_id, "submit_report", request_hash)
    if operation is not None and operation["response_json"] != "null":
        return Receipt.model_validate_json(operation["response_json"])
    prior = _check_confirmation(connection, actor, report, expected_version, digest, now)
    if prior is not None:
        _consume_confirmation(connection, actor, digest, prior.submission_round)
        save_operation(connection, actor, request_id, "submit_report", request_hash, prior)
        return prior

    coordinator = connection.execute(
        "SELECT actor_id FROM actors WHERE workspace_id = ? AND role = 'coordinator'",
        (actor.workspace_id,),
    ).fetchone()
    coordinator_id = report.coordinator_id or coordinator["actor_id"]
    round_number = report.submission_round + 1
    connection.execute(
        """
        INSERT INTO submissions (workspace_id, report_id, report_version, submission_round, submitted_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (actor.workspace_id, report.report_id, expected_version, round_number, utc_stamp(now)),
    )
    change_report(
        connection,
        actor,
        report,
        "submitted",
        now,
        state="submitted",
        coordinator_id=coordinator_id,
        submission_round=round_number,
    )
    _consume_confirmation(connection, actor, digest, round_number)
    receipt = Receipt(
        report_id=report.report_id,
        submission_round=round_number,
        submitted_at=now,
        state="submitted",
    )
    save_operation(connection, actor, request_id, "submit_report", request_hash, receipt)
    return receipt


def existing_receipt(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report_id: str,
    expected_version: int,
    token: str,
    request_id: str,
    now: datetime,
    *,
    payload_hash: str,
) -> Receipt | None:
    report = owned_report(connection, actor, report_id)
    operation = get_operation(connection, actor, request_id, "submit_report", payload_hash)
    if operation is not None and operation["response_json"] != "null":
        return Receipt.model_validate_json(operation["response_json"])
    return _check_confirmation(connection, actor, report, expected_version, token_hash(token), now)


def _check_confirmation(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report: Report,
    expected_version: int,
    digest: str,
    now: datetime,
) -> Receipt | None:
    binding = _confirmation(connection, actor, report.report_id, expected_version, digest)
    valid_binding = binding is not None and datetime.fromisoformat(binding["expires_at"]) > now
    if binding is not None and (valid_binding or binding["consumed_round"] is not None):
        receipt = _version_receipt(connection, actor, report.report_id, expected_version)
        if receipt is not None:
            return receipt
    check_editable(report, expected_version)
    if not valid_binding:
        raise _invalid_confirmation()
    _require_complete(report)
    return None


def _button_fingerprint(report: Report, expected_version: int, digest: str) -> str:
    return fingerprint(
        {
            "report_id": report.report_id,
            "version": expected_version,
            "token_hash": digest,
            "confirmation_method": "button",
        }
    )


def _require_complete(report: Report) -> None:
    if report.missing_fields:
        raise ApiError(
            ErrorCode.VALIDATION_ERROR,
            "Complete the report before confirming submission.",
            field_errors={
                f"fields.{name}": ["This value is required."] for name in report.missing_fields
            },
        )


def _request_token(
    session_secret: str, actor: SessionActor, report_id: str, request_id: str
) -> str:
    # A retry can return the same capability without persisting its plaintext value.
    message = f"jalrelay-confirmation-v1:{actor.actor.actor_id}:{report_id}:{request_id.lower()}"
    return hmac.digest(session_secret.encode(), message.encode(), "sha256").hex()


def _confirmation(
    connection: sqlite3.Connection, actor: SessionActor, report_id: str, version: int, digest: str
) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT expires_at, consumed_round FROM confirmations
        WHERE workspace_id = ? AND token_hash = ? AND actor_id = ? AND report_id = ? AND report_version = ?
        """,
        (actor.workspace_id, digest, actor.actor.actor_id, report_id, version),
    ).fetchone()


def _version_receipt(
    connection: sqlite3.Connection, actor: SessionActor, report_id: str, version: int
) -> Receipt | None:
    row = connection.execute(
        """
        SELECT submission_round, submitted_at FROM submissions
        WHERE workspace_id = ? AND report_id = ? AND report_version = ?
        """,
        (actor.workspace_id, report_id, version),
    ).fetchone()
    if row is None:
        return None
    return Receipt(
        report_id=report_id,
        submission_round=row["submission_round"],
        submitted_at=row["submitted_at"],
        state="submitted",
    )


def _consume_confirmation(
    connection: sqlite3.Connection, actor: SessionActor, digest: str, round_number: int
) -> None:
    connection.execute(
        "UPDATE confirmations SET consumed_round = ? WHERE workspace_id = ? AND token_hash = ?",
        (round_number, actor.workspace_id, digest),
    )


def _invalid_confirmation() -> ApiError:
    return ApiError(ErrorCode.CONFIRMATION_INVALID, "Request a new confirmation for this version.")
