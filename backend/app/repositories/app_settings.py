"""SQLAlchemy 2.0 Core repository for persisted system-wide application settings."""

from __future__ import annotations

from sqlalchemy import Connection, delete, insert, select

from backend.app.db import app_settings_table


def get_all_settings(conn: Connection) -> dict[str, str]:
    t = app_settings_table
    return {row["key"]: row["value"] for row in conn.execute(select(t.c.key, t.c.value)).mappings()}


def set_settings(conn: Connection, patch: dict[str, str]) -> None:
    t = app_settings_table
    for key, value in patch.items():
        conn.execute(delete(t).where(t.c.key == key))
        conn.execute(insert(t).values(key=key, value=value))
