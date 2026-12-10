from __future__ import annotations

import sqlite3


def get_meta(conn: sqlite3.Connection) -> dict[str, str]:
    return {row["key"]: row["value"] for row in conn.execute("SELECT key, value FROM dataset_meta")}


def ping(conn: sqlite3.Connection) -> None:
    conn.execute("SELECT 1 FROM sites LIMIT 1").fetchall()
