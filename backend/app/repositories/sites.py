from __future__ import annotations

import sqlite3
from dataclasses import dataclass

_COLUMNS = "site_id, name, longitude, latitude, source, first_date, last_date, n_weeks"


@dataclass(frozen=True)
class BBox:
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float


def _bbox_clause(bbox: BBox | None) -> tuple[str, list[object]]:
    if bbox is None:
        return "", []
    return (
        " WHERE longitude BETWEEN ? AND ? AND latitude BETWEEN ? AND ?",
        [bbox.min_lon, bbox.max_lon, bbox.min_lat, bbox.max_lat],
    )


def count_sites(conn: sqlite3.Connection, bbox: BBox | None) -> int:
    where, params = _bbox_clause(bbox)
    return conn.execute(f"SELECT COUNT(*) FROM sites{where}", params).fetchone()[0]


def list_sites(conn: sqlite3.Connection, bbox: BBox | None, limit: int, offset: int) -> list[dict]:
    where, params = _bbox_clause(bbox)
    # Numeric-looking ids sort numerically ("2" before "10").
    sql = (
        f"SELECT {_COLUMNS} FROM sites{where} "
        "ORDER BY CAST(site_id AS INTEGER), site_id LIMIT ? OFFSET ?"
    )
    return [dict(row) for row in conn.execute(sql, [*params, limit, offset])]


def list_all_sites(conn: sqlite3.Connection, bbox: BBox | None) -> list[dict]:
    """Return all sites (optionally inside a bounding box) in deterministic id order."""
    where, params = _bbox_clause(bbox)
    sql = (
        f"SELECT {_COLUMNS} FROM sites{where} "
        "ORDER BY CAST(site_id AS INTEGER), site_id"
    )
    return [dict(row) for row in conn.execute(sql, params)]


def get_site(conn: sqlite3.Connection, site_id: str) -> dict | None:
    row = conn.execute(f"SELECT {_COLUMNS} FROM sites WHERE site_id = ?", (site_id,)).fetchone()
    return dict(row) if row else None
