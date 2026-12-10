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


_PAIR_BATCH_SIZE = 400


def list_latest_imputed_for_sites(
    conn: sqlite3.Connection,
    site_ids: Sequence[str],
) -> dict[str, list[dict]]:
    """Latest week's gap-filled cells (matching sites.last_date) grouped by site_id."""
    unique_ids = list(dict.fromkeys(site_ids))
    if not unique_ids:
        return {}
    grouped: dict[str, list[dict]] = {}
    for start in range(0, len(unique_ids), _PAIR_BATCH_SIZE):
        batch = unique_ids[start : start + _PAIR_BATCH_SIZE]
        placeholders = ", ".join("?" for _ in batch)
        sql = (
            "SELECT i.site_id, i.date, i.indicator, i.value, i.method, i.gap_weeks "
            "FROM imputed_values i "
            "JOIN sites s ON i.site_id = s.site_id AND i.date = s.last_date "
            f"WHERE i.site_id IN ({placeholders}) "
            "ORDER BY i.site_id, i.indicator"
        )
        for row in conn.execute(sql, batch):
            grouped.setdefault(row["site_id"], []).append(dict(row))
    return grouped


def list_imputed_for_site_dates(
    conn: sqlite3.Connection,
    pairs: Sequence[tuple[str, str]],
) -> dict[tuple[str, str], list[dict]]:
    """Gap-filled cells matching the requested (site_id, date) pairs."""
    unique_pairs = list(dict.fromkeys(pairs))
    if not unique_pairs:
        return {}
    grouped: dict[tuple[str, str], list[dict]] = {}
    for start in range(0, len(unique_pairs), _PAIR_BATCH_SIZE):
        batch = unique_pairs[start : start + _PAIR_BATCH_SIZE]
        values_clause = ", ".join("(?, ?)" for _ in batch)
        sql = (
            f"WITH target(site_id, date) AS (VALUES {values_clause}) "
            "SELECT i.site_id, i.date, i.indicator, i.value, i.method, i.gap_weeks "
            "FROM imputed_values i "
            "JOIN target t ON i.site_id = t.site_id AND i.date = t.date "
            "ORDER BY i.site_id, i.date, i.indicator"
        )
        params: list[object] = [item for pair in batch for item in pair]
        for row in conn.execute(sql, params):
            key = (row["site_id"], row["date"])
            grouped.setdefault(key, []).append(dict(row))
    return grouped
