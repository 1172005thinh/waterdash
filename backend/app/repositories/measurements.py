from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date


def list_measurements(
    conn: sqlite3.Connection,
    site_id: str,
    indicators: Sequence[str],
    start: date,
    end: date,
) -> list[dict]:
    """Rows for one site between start and end (inclusive), ordered by date."""
    placeholders = ", ".join("?" for _ in indicators)
    sql = (
        "SELECT date, indicator, value, quality_flag FROM measurements "
        f"WHERE site_id = ? AND indicator IN ({placeholders}) AND date BETWEEN ? AND ? "
        "ORDER BY date, indicator"
    )
    params = [site_id, *indicators, start.isoformat(), end.isoformat()]
    return [dict(row) for row in conn.execute(sql, params)]


_SITE_BATCH_SIZE = 400


def list_latest_measurements_for_sites(
    conn: sqlite3.Connection,
    site_ids: Sequence[str],
) -> dict[str, list[dict]]:
    """Latest week's measurements (matching sites.last_date) grouped by site_id."""
    unique_ids = list(dict.fromkeys(site_ids))
    if not unique_ids:
        return {}
    grouped: dict[str, list[dict]] = {}
    for start in range(0, len(unique_ids), _SITE_BATCH_SIZE):
        batch = unique_ids[start : start + _SITE_BATCH_SIZE]
        placeholders = ", ".join("?" for _ in batch)
        sql = (
            "SELECT m.site_id, m.date, m.indicator, m.value, m.quality_flag "
            "FROM measurements m "
            "JOIN sites s ON m.site_id = s.site_id AND m.date = s.last_date "
            f"WHERE m.site_id IN ({placeholders}) "
            "ORDER BY m.site_id, m.indicator"
        )
        for row in conn.execute(sql, batch):
            grouped.setdefault(row["site_id"], []).append(dict(row))
    return grouped


def list_recent_two_reported_weeks(
    conn: sqlite3.Connection,
    site_ids: Sequence[str],
) -> list[dict]:
    """Latest and previous reported measurement weeks per site, ordered newest first."""
    unique_ids = list(dict.fromkeys(site_ids))
    if not unique_ids:
        return []
    rows: list[dict] = []
    for start in range(0, len(unique_ids), _SITE_BATCH_SIZE):
        batch = unique_ids[start : start + _SITE_BATCH_SIZE]
        placeholders = ", ".join("?" for _ in batch)
        sql = (
            "WITH ranked AS ("
            "    SELECT m.site_id, m.date, m.indicator, m.value, m.quality_flag, "
            "           DENSE_RANK() OVER (PARTITION BY m.site_id ORDER BY m.date DESC) AS rk "
            "    FROM measurements m "
            f"    WHERE m.site_id IN ({placeholders})"
            ") "
            "SELECT site_id, date, indicator, value, quality_flag "
            "FROM ranked WHERE rk <= 2 "
            "ORDER BY site_id, date DESC, indicator"
        )
        rows.extend(dict(row) for row in conn.execute(sql, batch))
    return rows
