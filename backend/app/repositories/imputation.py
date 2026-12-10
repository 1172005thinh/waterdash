from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date


def list_imputed(
    conn: sqlite3.Connection,
    site_id: str,
    indicators: Sequence[str],
    start: date,
    end: date,
) -> list[dict]:
    """Gap-filled cells for one site between start and end (inclusive)."""
    placeholders = ", ".join("?" for _ in indicators)
    sql = (
        "SELECT date, indicator, value, method, gap_weeks FROM imputed_values "
        f"WHERE site_id = ? AND indicator IN ({placeholders}) AND date BETWEEN ? AND ? "
        "ORDER BY date, indicator"
    )
    params = [site_id, *indicators, start.isoformat(), end.isoformat()]
    return [dict(row) for row in conn.execute(sql, params)]


def count_by_indicator(conn: sqlite3.Connection) -> dict[str, int]:
    sql = "SELECT indicator, COUNT(*) AS n FROM imputed_values GROUP BY indicator"
    return {row["indicator"]: row["n"] for row in conn.execute(sql)}


def list_evaluation(conn: sqlite3.Connection) -> list[dict]:
    sql = (
        "SELECT indicator, method, gap_weeks, n, mae, rmse, nmae FROM imputation_eval "
        "ORDER BY indicator, gap_weeks, method"
    )
    return [dict(row) for row in conn.execute(sql)]
