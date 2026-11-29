"""SQLite connections and atomic schema setup for the JalRelay store."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from app.storage.seeds import seed_sources

SCHEMA_VERSION = 1
INITIAL_SCHEMA = Path(__file__).with_name("migrations") / "001_initial.sql"


class Database:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode = WAL").fetchone()

        with self.transaction(write=True) as connection:
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                for statement in _schema_statements():
                    connection.execute(statement)
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            elif version != SCHEMA_VERSION:
                raise RuntimeError(f"Unsupported JalRelay database schema version: {version}")
            seed_sources(connection)

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(self._connect()) as connection:
            if not write:
                connection.execute("PRAGMA query_only = ON")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                yield connection
                connection.commit()
            except BaseException:
                connection.rollback()
                raise


def _schema_statements() -> Iterator[str]:
    # executescript() would commit the open transaction before applying the schema.
    statement = ""
    with INITIAL_SCHEMA.open(encoding="utf-8") as schema:
        for line in schema:
            statement += line
            if sqlite3.complete_statement(statement):
                yield statement
                statement = ""
    if statement.strip():
        raise RuntimeError("Incomplete statement in the initial database schema")
