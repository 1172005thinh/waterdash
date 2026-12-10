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
        "SELECT date, indicator, value, quality_flag, is_imputed FROM measurements "
        f"WHERE site_id = ? AND indicator IN ({placeholders}) AND date BETWEEN ? AND ? "
        "ORDER BY date, indicator"
    )
    params = [site_id, *indicators, start.isoformat(), end.isoformat()]
    return [dict(row) for row in conn.execute(sql, params)]
