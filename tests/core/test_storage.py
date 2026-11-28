import json
import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest

from app.storage.database import Database
from app.storage.seeds import DEFAULT_ACTOR_ID, create_workspace, list_sources

NOW = "2026-11-28T06:00:00Z"
SOURCE_FIXTURE = Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "sources.json"


@pytest.fixture
def database(tmp_path):
    database = Database(tmp_path / "data" / "jalrelay.sqlite3")
    database.initialize()
    return database


def _add_report(connection, workspace_id, owner_id=DEFAULT_ACTOR_ID):
    report_id = str(uuid4())
    connection.execute(
        """
        INSERT INTO reports (workspace_id, report_id, owner_id, version, state,
                             source_id, sample_id, created_at, updated_at)
        VALUES (?, ?, ?, 1, 'draft', 'school-tap-east', '0072', ?, ?)
        """,
        (workspace_id, report_id, owner_id, NOW, NOW),
    )
    return report_id


def test_repeatable_source_seeding_matches_contract_and_includes_ambiguous_alias(database):
    database.initialize()
    expected = json.loads(SOURCE_FIXTURE.read_text(encoding="utf-8"))["data"]

    with database.transaction() as connection:
        sources = list_sources(connection)
        assert len(sources) == 5
        assert {source.source_id: source.model_dump(mode="json") for source in sources} == {
            source["source_id"]: source for source in expected
        }
        assert {source.source_id for source in sources if "school tap" in source.aliases} == {
            "school-tap-east",
            "school-tap-west",
        }


def test_workspaces_have_separate_actors_and_reject_foreign_workspace_owner(database):
    with database.transaction(write=True) as connection:
        first = create_workspace(connection, NOW)
        second = create_workspace(connection, NOW)

    assert first != second
    with database.transaction() as connection:
        for workspace in (first, second):
            actors = connection.execute(
                "SELECT actor_id, role FROM actors WHERE workspace_id = ? ORDER BY actor_id",
                (workspace,),
            )
            assert [tuple(actor) for actor in actors] == [
                ("coordinator", "coordinator"),
                ("volunteer-1", "volunteer"),
                ("volunteer-2", "volunteer"),
            ]

    with database.transaction(write=True) as connection:
        connection.execute(
            "INSERT INTO actors (workspace_id, actor_id, role, display_name) VALUES (?, ?, ?, ?)",
            (first, "other-volunteer", "volunteer", "Synthetic Volunteer"),
        )
    with (
        pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"),
        database.transaction(write=True) as connection,
    ):
        _add_report(connection, second, "other-volunteer")


def test_session_and_report_survive_reinitialization_without_extra_seeds(database):
    with database.transaction(write=True) as connection:
        workspace_id = create_workspace(connection, NOW)
        report_id = _add_report(connection, workspace_id)
        connection.execute(
            """
            INSERT INTO sessions (token_hash, workspace_id, actor_id, csrf_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("session-hash", workspace_id, DEFAULT_ACTOR_ID, "csrf-hash", NOW),
        )

    reopened = Database(database.path)
    reopened.initialize()
    with reopened.transaction() as connection:
        report = connection.execute(
            "SELECT sample_id, test_type FROM reports WHERE workspace_id = ? AND report_id = ?",
            (workspace_id, report_id),
        ).fetchone()
        session = connection.execute(
            "SELECT actor_id, actor_epoch FROM sessions WHERE token_hash = ?", ("session-hash",)
        ).fetchone()
        assert tuple(report) == ("0072", "h2s_observation")
        assert tuple(session) == (DEFAULT_ACTOR_ID, 0)
        assert connection.execute("SELECT count(*) FROM actors").fetchone()[0] == 3
        assert connection.execute("SELECT count(*) FROM sources").fetchone()[0] == 5


def test_write_failure_rolls_back_workspace_actors_and_report(database):
    with (
        pytest.raises(RuntimeError, match="rollback"),
        database.transaction(write=True) as connection,
    ):
        workspace_id = create_workspace(connection, NOW)
        _add_report(connection, workspace_id)
        raise RuntimeError("rollback")

    with database.transaction() as connection:
        assert connection.execute("SELECT count(*) FROM workspaces").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM actors").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM reports").fetchone()[0] == 0


def test_read_transaction_has_foreign_keys_and_is_read_only(database):
    with database.transaction() as connection:
        assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            create_workspace(connection, NOW)
