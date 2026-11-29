from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.contract_requests import PatchFields
from app.contracts import Actor, Reply
from app.core.reports import create_report, patch_report
from app.core.security import SessionActor
from app.storage.database import Database
from app.storage.seeds import create_workspace


@pytest.fixture
def now():
    return datetime(2026, 11, 28, 18, tzinfo=ZoneInfo("Asia/Kolkata"))


@pytest.fixture
def database(tmp_path):
    database = Database(tmp_path / "jalrelay.sqlite3")
    database.initialize()
    return database


@pytest.fixture
def actors(database, now):
    with database.transaction(write=True) as connection:
        first = create_workspace(connection, now.isoformat())
        second = create_workspace(connection, now.isoformat())
        rows = connection.execute("SELECT * FROM actors").fetchall()
    sessions = {
        (row["workspace_id"], row["actor_id"]): SessionActor(
            token_hash=f"test-{row['workspace_id']}",
            workspace_id=row["workspace_id"],
            actor=Actor(
                actor_id=row["actor_id"], display_name=row["display_name"], role=row["role"]
            ),
            csrf_hash="test-csrf",
            actor_epoch=0,
        )
        for row in rows
    }
    return {
        "volunteer": sessions[first, "volunteer-1"],
        "second_volunteer": sessions[first, "volunteer-2"],
        "coordinator": sessions[first, "coordinator"],
        "foreign_volunteer": sessions[second, "volunteer-1"],
        "foreign_coordinator": sessions[second, "coordinator"],
    }


@pytest.fixture
def report_factory(database, actors, now):
    def build(sample_id="0072", *, actor="volunteer", source_id="school-tap-east"):
        with database.transaction(write=True) as connection:
            report = create_report(connection, actors[actor], now)
            return patch_report(
                connection,
                actors[actor],
                report.report_id,
                report.version,
                PatchFields(
                    sample_id=sample_id,
                    source_id=source_id,
                    collected_at="2026-11-27T23:30:00Z",
                    observed_at="2026-11-28T06:30:00Z",
                    appearance="unclear",
                ),
                now,
            )

    return build


@pytest.fixture
def presenter():
    class Presenter:
        def __init__(self):
            self.calls = []

        def render_reply(self, message_key, values, language):
            self.calls.append((message_key, values, language))
            return Reply(
                message_key=message_key,
                display_text="Test summary",
                speech_text="Test summary",
                language=language,
                audio_base64=None,
                audio_mime=None,
                speech_status="not_requested",
            )

    return Presenter()
