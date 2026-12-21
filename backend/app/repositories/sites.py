"""SQLAlchemy 2.0 Core queries for monitoring sites (multi-dataset, PostgreSQL-safe)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import BigInteger, Boolean, Connection, and_, case, cast, func, not_, select, text

from backend.app.db import DEFAULT_DATASET_ID, sites_table


@dataclass(frozen=True)
class BBox:
    min_lon: float
    min_lat: float
    max_lon: float
    max_lat: float


def natural_site_id_order(conn: Connection, col_sql: str, col_expr):
    """Order numeric-looking site_ids numerically, followed by alphanumeric ids safely."""
    if conn.dialect.name == "postgresql":
        return (
            text(f"CASE WHEN {col_sql} ~ '^[0-9]+$' THEN 0 ELSE 1 END"),
            text(f"CASE WHEN {col_sql} ~ '^[0-9]+$' THEN CAST({col_sql} AS BIGINT) ELSE 0 END"),
            col_expr,
        )
    # SQLite-safe natural order without crashing on non-numeric strings.
    is_num = not_(col_expr.op("GLOB", return_type=Boolean)("*[^0-9]*")) & (col_expr != "")
    return (
        case((is_num, 0), else_=1),
        case((is_num, cast(col_expr, BigInteger)), else_=0),
        col_expr,
    )


def _site_filters(dataset_id: str, bbox: BBox | None):
    clauses = [sites_table.c.dataset_id == dataset_id]
    if bbox is not None:
        clauses.append(sites_table.c.longitude.between(bbox.min_lon, bbox.max_lon))
        clauses.append(sites_table.c.latitude.between(bbox.min_lat, bbox.max_lat))
    return and_(*clauses)


def count_sites(
    conn: Connection, bbox: BBox | None, dataset_id: str = DEFAULT_DATASET_ID
) -> int:
    stmt = select(func.count()).select_from(sites_table).where(_site_filters(dataset_id, bbox))
    return int(conn.execute(stmt).scalar_one())


def list_sites(
    conn: Connection,
    bbox: BBox | None,
    limit: int,
    offset: int,
    dataset_id: str = DEFAULT_DATASET_ID,
) -> list[dict]:
    stmt = (
        select(
            sites_table.c.site_id,
            sites_table.c.name,
            sites_table.c.longitude,
            sites_table.c.latitude,
            sites_table.c.source,
            sites_table.c.first_date,
            sites_table.c.last_date,
            sites_table.c.n_weeks,
        )
        .where(_site_filters(dataset_id, bbox))
        .order_by(*natural_site_id_order(conn, "sites.site_id", sites_table.c.site_id))
        .limit(limit)
        .offset(offset)
    )
    return [dict(row) for row in conn.execute(stmt).mappings()]


def list_all_sites(
    conn: Connection, bbox: BBox | None, dataset_id: str = DEFAULT_DATASET_ID
) -> list[dict]:
    """Return all sites (optionally inside a bounding box) in deterministic id order."""
    stmt = (
        select(
            sites_table.c.site_id,
            sites_table.c.name,
            sites_table.c.longitude,
            sites_table.c.latitude,
            sites_table.c.source,
            sites_table.c.first_date,
            sites_table.c.last_date,
            sites_table.c.n_weeks,
        )
        .where(_site_filters(dataset_id, bbox))
        .order_by(*natural_site_id_order(conn, "sites.site_id", sites_table.c.site_id))
    )
    return [dict(row) for row in conn.execute(stmt).mappings()]


def get_site(
    conn: Connection, site_id: str, dataset_id: str = DEFAULT_DATASET_ID
) -> dict | None:
    stmt = select(
        sites_table.c.site_id,
        sites_table.c.name,
        sites_table.c.longitude,
        sites_table.c.latitude,
        sites_table.c.source,
        sites_table.c.first_date,
        sites_table.c.last_date,
        sites_table.c.n_weeks,
    ).where(and_(sites_table.c.dataset_id == dataset_id, sites_table.c.site_id == site_id))
    row = conn.execute(stmt).mappings().first()
    return dict(row) if row else None
