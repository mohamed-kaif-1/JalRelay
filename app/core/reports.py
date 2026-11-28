"""Workspace-scoped report state, edits, review, and event history."""

import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

from app.api.errors import ApiError
from app.contract_requests import PatchFields
from app.contracts import (
    ErrorCode,
    Event,
    Extraction,
    FieldIssue,
    Report,
    ReportDetail,
    ReportFields,
    ReportState,
    ReviewAction,
)
from app.core.security import SessionActor
from app.core.validation import missing_fields, validate_patch, validate_voice_patch
from app.storage.seeds import list_sources

EDITABLE_STATES = {"draft", "needs_information"}


def create_report(connection: sqlite3.Connection, actor: SessionActor, now: datetime) -> Report:
    if actor.actor.role != "volunteer":
        raise ApiError(ErrorCode.ROLE_FORBIDDEN, "Only a volunteer can create a report.")
    report_id = str(uuid4())
    connection.execute(
        """
        INSERT INTO reports
            (workspace_id, report_id, owner_id, version, state, created_at, updated_at)
        VALUES (?, ?, ?, 1, 'draft', ?, ?)
        """,
        (actor.workspace_id, report_id, actor.actor.actor_id, utc_stamp(now), utc_stamp(now)),
    )
    report = read_report(connection, visible_row(connection, actor, report_id))
    event = _record_event(connection, actor, report, "created", None)
    return report.model_copy(update={"latest_event": event})


def list_reports(
    connection: sqlite3.Connection, actor: SessionActor, state: ReportState | None = None
) -> list[Report]:
    return [read_report(connection, row) for row in visible_rows(connection, actor, state=state)]


def report_detail(
    connection: sqlite3.Connection, actor: SessionActor, report_id: str
) -> ReportDetail:
    row = visible_row(connection, actor, report_id)
    events = connection.execute(
        """
        SELECT * FROM events WHERE workspace_id = ? AND report_id = ? ORDER BY report_version
        """,
        (actor.workspace_id, row["report_id"]),
    )
    return ReportDetail(
        report=read_report(connection, row), events=[read_event(event) for event in events]
    )


def patch_report(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report_id: str,
    expected_version: int,
    fields: PatchFields,
    now: datetime,
) -> Report:
    report = editable_report(connection, actor, report_id, expected_version)
    result = validate_patch(report.fields, fields, now, list_sources(connection))
    if result.issues:
        errors: dict[str, list[str]] = {}
        for issue in result.issues:
            errors.setdefault(f"fields.{issue.field}", []).append(issue.message)
        raise ApiError(ErrorCode.VALIDATION_ERROR, "Check the report fields.", field_errors=errors)
    if result.fields == report.fields:
        return report
    return change_report(connection, actor, report, "updated", now, fields=result.fields)


def apply_voice_patch(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report_id: str,
    expected_version: int,
    extraction: Extraction,
    local_now: datetime,
) -> tuple[Report, list[FieldIssue]]:
    report = editable_report(connection, actor, report_id, expected_version)
    result = validate_voice_patch(report.fields, extraction, local_now, list_sources(connection))
    if result.fields != report.fields:
        report = change_report(
            connection, actor, report, "updated", local_now, fields=result.fields
        )
    return report, result.issues


def review_report(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report_id: str,
    expected_version: int,
    action: ReviewAction,
    reason: str | None,
    now: datetime,
) -> Report:
    row = visible_row(connection, actor, report_id)
    if actor.actor.role != "coordinator" or row["coordinator_id"] != actor.actor.actor_id:
        raise ApiError(
            ErrorCode.ROLE_FORBIDDEN, "Only the assigned coordinator can review this report."
        )
    check_version(row["version"], expected_version)
    report = read_report(connection, row)
    if action == "accept" and report.state == "accepted":
        return report
    if report.state != "submitted":
        raise ApiError(ErrorCode.INVALID_STATE, "Only a submitted report can be reviewed.")
    reason = (reason or "").strip() or None
    if action == "request_information" and reason is None:
        raise ApiError(
            ErrorCode.VALIDATION_ERROR,
            "Include a reason when requesting information.",
            field_errors={"reason": ["This value is required."]},
        )
    state = "accepted" if action == "accept" else "needs_information"
    return change_report(connection, actor, report, action, now, state=state, reason=reason)


def visible_rows(
    connection: sqlite3.Connection,
    actor: SessionActor,
    *,
    state: ReportState | None = None,
    report_id: str | None = None,
    sample_id: str | None = None,
    source_id: str | None = None,
) -> list[sqlite3.Row]:
    clauses = ["workspace_id = ?"]
    parameters = [actor.workspace_id]
    if actor.actor.role == "volunteer":
        clauses.append("owner_id = ?")
        parameters.append(actor.actor.actor_id)
    else:
        clauses.append("state != 'draft'")
    for column, value in (
        ("state", state),
        ("report_id", report_id.lower() if report_id is not None else None),
        ("sample_id", sample_id),
        ("source_id", source_id),
    ):
        if value is not None:
            clauses.append(f"{column} = ?")
            parameters.append(value)
    where = " AND ".join(clauses)
    return connection.execute(
        f"SELECT * FROM reports WHERE {where} ORDER BY updated_at DESC, report_id",
        parameters,
    ).fetchall()


def visible_row(connection: sqlite3.Connection, actor: SessionActor, report_id: str) -> sqlite3.Row:
    rows = visible_rows(connection, actor, report_id=report_id)
    if not rows:
        raise ApiError(ErrorCode.NOT_FOUND, "Report not found.")
    return rows[0]


def owned_report(connection: sqlite3.Connection, actor: SessionActor, report_id: str) -> Report:
    row = visible_row(connection, actor, report_id)
    if actor.actor.role != "volunteer" or row["owner_id"] != actor.actor.actor_id:
        raise ApiError(ErrorCode.ROLE_FORBIDDEN, "Only the report owner can make this change.")
    return read_report(connection, row)


def editable_report(
    connection: sqlite3.Connection, actor: SessionActor, report_id: str, expected_version: int
) -> Report:
    report = owned_report(connection, actor, report_id)
    check_editable(report, expected_version)
    return report


def check_editable(report: Report, expected_version: int) -> None:
    check_version(report.version, expected_version)
    if report.state not in EDITABLE_STATES:
        raise ApiError(
            ErrorCode.INVALID_STATE, "This report cannot be edited in its current state."
        )


def check_version(current: int, expected: int) -> None:
    if current != expected:
        raise ApiError(ErrorCode.STALE_VERSION, "The report changed. Reload it before retrying.")


def read_report(connection: sqlite3.Connection, row: sqlite3.Row) -> Report:
    event = connection.execute(
        """
        SELECT * FROM events WHERE workspace_id = ? AND report_id = ? AND report_version = ?
        """,
        (row["workspace_id"], row["report_id"], row["version"]),
    ).fetchone()
    fields = ReportFields.model_validate({key: row[key] for key in ReportFields.model_fields})
    return Report(
        report_id=row["report_id"],
        owner_id=row["owner_id"],
        coordinator_id=row["coordinator_id"],
        version=row["version"],
        state=row["state"],
        fields=fields,
        missing_fields=missing_fields(fields),
        submission_round=row["submission_round"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        latest_event=read_event(event) if event is not None else None,
    )


def change_report(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report: Report,
    action: str,
    now: datetime,
    *,
    fields: ReportFields | None = None,
    state: ReportState | None = None,
    coordinator_id: str | None = None,
    submission_round: int | None = None,
    reason: str | None = None,
) -> Report:
    fields = fields if fields is not None else report.fields
    changed = report.model_copy(
        update={
            "fields": fields,
            "missing_fields": missing_fields(fields),
            "version": report.version + 1,
            "updated_at": now.astimezone(UTC),
            "state": state if state is not None else report.state,
            "coordinator_id": coordinator_id
            if coordinator_id is not None
            else report.coordinator_id,
            "submission_round": submission_round
            if submission_round is not None
            else report.submission_round,
        }
    )
    result = connection.execute(
        """
        UPDATE reports SET version = ?, state = ?, coordinator_id = ?, submission_round = ?,
            source_id = ?, sample_id = ?, collected_at = ?, observed_at = ?, appearance = ?, updated_at = ?
        WHERE workspace_id = ? AND report_id = ? AND version = ?
        """,
        (
            changed.version,
            changed.state,
            changed.coordinator_id,
            changed.submission_round,
            fields.source_id,
            fields.sample_id,
            utc_stamp(fields.collected_at) if fields.collected_at is not None else None,
            utc_stamp(fields.observed_at) if fields.observed_at is not None else None,
            fields.appearance,
            utc_stamp(now),
            actor.workspace_id,
            report.report_id,
            report.version,
        ),
    )
    if result.rowcount != 1:
        raise ApiError(ErrorCode.STALE_VERSION, "The report changed. Reload it before retrying.")
    event = _record_event(connection, actor, changed, action, report.state, reason)
    return changed.model_copy(update={"latest_event": event})


def utc_stamp(now: datetime) -> str:
    return now.astimezone(UTC).isoformat(timespec="microseconds")


def read_event(row: sqlite3.Row) -> Event:
    return Event.model_validate({key: row[key] for key in Event.model_fields})


def _record_event(
    connection: sqlite3.Connection,
    actor: SessionActor,
    report: Report,
    action: str,
    previous_state: ReportState | None,
    reason: str | None = None,
) -> Event:
    event = Event(
        event_id=str(uuid4()),
        actor_id=actor.actor.actor_id,
        actor_name=actor.actor.display_name,
        action=action,
        occurred_at=report.updated_at,
        previous_state=previous_state,
        new_state=report.state,
        reason=reason,
        submission_round=report.submission_round,
    )
    connection.execute(
        """
        INSERT INTO events (workspace_id, event_id, report_id, actor_id, actor_name, action,
            occurred_at, previous_state, new_state, reason, submission_round, report_version)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            actor.workspace_id,
            event.event_id,
            report.report_id,
            event.actor_id,
            event.actor_name,
            event.action,
            utc_stamp(event.occurred_at),
            event.previous_state,
            event.new_state,
            event.reason,
            event.submission_round,
            report.version,
        ),
    )
    return event
