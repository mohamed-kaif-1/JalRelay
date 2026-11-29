"""Read status from the same scoped report view used by the report endpoints."""

import sqlite3
from typing import Literal
from zoneinfo import ZoneInfo

from app.contracts import Event, Language, LookupFields, Presenter, Reply, Report
from app.core.reports import read_event, read_report, visible_row, visible_rows
from app.core.security import SessionActor


def find_reports(
    connection: sqlite3.Connection, actor: SessionActor, fields: LookupFields, timezone: ZoneInfo
) -> list[Report]:
    if fields.report_id is None and fields.sample_id is None:
        return []
    rows = visible_rows(
        connection,
        actor,
        report_id=fields.report_id,
        sample_id=fields.sample_id,
        source_id=fields.source_id,
    )
    reports = [read_report(connection, row) for row in rows]
    if fields.collected_date is None:
        return reports
    return [
        report
        for report in reports
        if report.fields.collected_at is not None
        and report.fields.collected_at.astimezone(timezone).date() == fields.collected_date
    ]


def lookup_kind(matches: list[Report]) -> Literal["none", "one", "multiple"]:
    if not matches:
        return "none"
    return "one" if len(matches) == 1 else "multiple"


def outstanding_request(
    connection: sqlite3.Connection, actor: SessionActor, report: Report
) -> Event | None:
    if report.state != "needs_information":
        return None
    visible = visible_row(connection, actor, report.report_id)
    if visible["state"] != "needs_information":
        return None
    row = connection.execute(
        """
        SELECT * FROM events WHERE workspace_id = ? AND report_id = ? AND submission_round = ?
            AND action = 'request_information'
        ORDER BY report_version DESC LIMIT 1
        """,
        (actor.workspace_id, report.report_id, visible["submission_round"]),
    ).fetchone()
    return read_event(row) if row is not None else None


def lookup_reply(
    matches: list[Report],
    language: Language,
    presenter: Presenter,
    *,
    outstanding: Event | None = None,
) -> Reply:
    kind = lookup_kind(matches)
    return presenter.render_reply(
        f"lookup_{kind}",
        {
            "reports": matches,
            "report": matches[0] if kind == "one" else None,
            "outstanding": outstanding,
        },
        language,
    )
