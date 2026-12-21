"""SQLAlchemy 2.0 Core repository for persisted Admin cleaning rule presets."""

from __future__ import annotations

from sqlalchemy import Connection, delete, insert, select

from backend.app.db import cleaning_rule_sets_table


def list_rule_sets(conn: Connection) -> list[dict]:
    t = cleaning_rule_sets_table
    stmt = select(t).order_by(t.c.updated_at.desc(), t.c.rule_set_id)
    return [dict(row) for row in conn.execute(stmt).mappings()]


def get_rule_set(conn: Connection, rule_set_id: str) -> dict | None:
    t = cleaning_rule_sets_table
    row = conn.execute(select(t).where(t.c.rule_set_id == rule_set_id)).mappings().first()
    return dict(row) if row else None


def upsert_rule_set(conn: Connection, record: dict) -> None:
    t = cleaning_rule_sets_table
    conn.execute(delete(t).where(t.c.rule_set_id == record["rule_set_id"]))
    conn.execute(insert(t).values(**record))


def delete_rule_set(conn: Connection, rule_set_id: str) -> bool:
    t = cleaning_rule_sets_table
    res = conn.execute(delete(t).where(t.c.rule_set_id == rule_set_id))
    return (res.rowcount or 0) > 0
