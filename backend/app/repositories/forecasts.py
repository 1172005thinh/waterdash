"""SQLite queries for precomputed weekly indicator forecasts."""

from __future__ import annotations

import sqlite3

from backend.app.repositories.sites import BBox

_SELECT = (
    "SELECT f.site_id, s.name AS site_name, s.last_date, f.indicator, "
    "f.last_observation_date, f.forecast_date, f.last_value, "
    "f.predicted_value, f.model_name, f.created_at "
    "FROM forecasts f "
    "JOIN sites s ON s.site_id = f.site_id"
)


def list_forecasts(
    conn: sqlite3.Connection,
    indicator: str | None,
    site_id: str | None,
    bbox: BBox | None,
) -> list[dict]:
    """Return precomputed forecasts filtered by indicator, site_id, and optional bounding box."""
    conditions: list[str] = []
    params: list[object] = []
    if indicator is not None:
        conditions.append("f.indicator = ?")
        params.append(indicator)
    if site_id is not None:
        conditions.append("f.site_id = ?")
        params.append(site_id)
    if bbox is not None:
        conditions.append("s.longitude BETWEEN ? AND ? AND s.latitude BETWEEN ? AND ?")
        params.extend([bbox.min_lon, bbox.max_lon, bbox.min_lat, bbox.max_lat])

    where = f" WHERE {' AND '.join(conditions)}" if conditions else ""
    sql = f"{_SELECT}{where} ORDER BY CAST(f.site_id AS INTEGER), f.site_id, f.forecast_date"
    return [dict(row) for row in conn.execute(sql, params)]


def get_site_forecast(
    conn: sqlite3.Connection,
    site_id: str,
    indicator: str = "CODMn",
) -> dict | None:
    """Return the precomputed forecast for one site and indicator, or None when absent."""
    sql = (
        f"{_SELECT} "
        "WHERE f.site_id = ? AND f.indicator = ? "
        "ORDER BY f.forecast_date DESC LIMIT 1"
    )
    row = conn.execute(sql, (site_id, indicator)).fetchone()
    return dict(row) if row else None
