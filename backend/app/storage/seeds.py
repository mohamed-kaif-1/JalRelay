"""The shared synthetic source catalog and per-workspace demo actors."""

import json
import sqlite3
from uuid import uuid4

from app.contracts import Source, SourceNames

DEFAULT_ACTOR_ID = "volunteer-1"
ACTORS = (
    (DEFAULT_ACTOR_ID, "volunteer", "Arun"),
    ("volunteer-2", "volunteer", "Kavya"),
    ("coordinator", "coordinator", "Meena"),
)
SOURCES = (
    (
        "school-tap-east",
        "கிழக்கு பள்ளிக் குழாய்",
        "East school tap",
        "East school tap",
        ("school tap", "east school tap"),
    ),
    (
        "school-tap-west",
        "மேற்கு பள்ளிக் குழாய்",
        "West school tap",
        "West school tap",
        ("school tap", "west school tap"),
    ),
    (
        "community-tap",
        "சமூகக் குழாய்",
        "Community tap",
        "Community tap",
        ("community tap",),
    ),
    ("market-tap", "சந்தைக் குழாய்", "Market tap", "Market tap", ("market tap",)),
    ("library-tap", "நூலகக் குழாய்", "Library tap", "Library tap", ("library tap",)),
)


def seed_sources(connection: sqlite3.Connection) -> None:
    connection.executemany(
        """
        INSERT INTO sources (source_id, display_name_ta, display_name_en,
                             display_name_tanglish, aliases_json)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (source_id) DO NOTHING
        """,
        (
            (source_id, ta, en, tanglish, json.dumps(aliases))
            for source_id, ta, en, tanglish, aliases in SOURCES
        ),
    )


def create_workspace(connection: sqlite3.Connection, now_iso: str) -> str:
    workspace_id = str(uuid4())
    connection.execute(
        "INSERT INTO workspaces (workspace_id, created_at) VALUES (?, ?)",
        (workspace_id, now_iso),
    )
    connection.executemany(
        "INSERT INTO actors (workspace_id, actor_id, role, display_name) VALUES (?, ?, ?, ?)",
        ((workspace_id, actor_id, role, name) for actor_id, role, name in ACTORS),
    )
    return workspace_id


def list_sources(connection: sqlite3.Connection) -> list[Source]:
    rows = connection.execute("SELECT * FROM sources ORDER BY source_id")
    return [
        Source(
            source_id=row["source_id"],
            display_names=SourceNames(
                ta=row["display_name_ta"],
                en=row["display_name_en"],
                tanglish=row["display_name_tanglish"],
            ),
            aliases=json.loads(row["aliases_json"]),
        )
        for row in rows
    ]
