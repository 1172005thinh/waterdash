"""SQLAlchemy 2.0 Core queries for precomputed weekly indicator forecasts."""

from __future__ import annotations

from sqlalchemy import Connection, and_, select

from backend.app.db import DEFAULT_DATASET_ID, forecasts_table, sites_table
from backend.app.repositories.sites import BBox, natural_site_id_order


def _base_query():
    f, s = forecasts_table, sites_table
    return select(
        f.c.site_id,
        s.c.name.label("site_name"),
        s.c.last_date,
        f.c.indicator,
        f.c.last_observation_date,
        f.c.forecast_date,
        f.c.last_value,
        f.c.predicted_value,
        f.c.model_name,
        f.c.created_at,
    ).select_from(f.join(s, and_(s.c.dataset_id == f.c.dataset_id, s.c.site_id == f.c.site_id)))


def list_forecasts(
    conn: Connection,
    indicator: str | None,
    site_id: str | None,
    bbox: BBox | None,
    dataset_id: str = DEFAULT_DATASET_ID,
) -> list[dict]:
    """Return precomputed forecasts filtered by dataset, indicator, site_id, and bbox."""
    f, s = forecasts_table, sites_table
    clauses = [f.c.dataset_id == dataset_id]
    if indicator is not None:
        clauses.append(f.c.indicator == indicator)
    if site_id is not None:
        clauses.append(f.c.site_id == site_id)
    if bbox is not None:
        clauses.append(s.c.longitude.between(bbox.min_lon, bbox.max_lon))
        clauses.append(s.c.latitude.between(bbox.min_lat, bbox.max_lat))

    stmt = (
        _base_query()
        .where(and_(*clauses))
        .order_by(*natural_site_id_order(conn, "forecasts.site_id", f.c.site_id), f.c.forecast_date)
    )
    return [dict(row) for row in conn.execute(stmt).mappings()]


def get_site_forecast(
    conn: Connection,
    site_id: str,
    indicator: str = "CODMn",
    dataset_id: str = DEFAULT_DATASET_ID,
) -> dict | None:
    """Return the precomputed forecast for one site and indicator, or None when absent."""
    f = forecasts_table
    stmt = (
        _base_query()
        .where(
            and_(
                f.c.dataset_id == dataset_id,
                f.c.site_id == site_id,
                f.c.indicator == indicator,
            )
        )
        .order_by(f.c.forecast_date.desc())
        .limit(1)
    )
    row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None
