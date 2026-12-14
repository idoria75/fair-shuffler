"""Deletes everything the app has recorded."""

from __future__ import annotations

import sqlite3

from fair_shuffler.db.database import transaction

# Every table except schema_migrations, referencing tables before the ones they reference.
TABLES = (
    "shuffle_picks",
    "shuffle_sessions",
    "plays",
    "context_tracks",
    "contexts",
    "episode_listens",
    "episodes",
    "shows",
    "tracks",
    "settings",
)


def delete_all(conn: sqlite3.Connection) -> None:
    with transaction(conn):
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
    # Deleted rows stay in the file until it is rebuilt and the write-ahead log emptied.
    conn.execute("VACUUM")
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
