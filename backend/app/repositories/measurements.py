"""SQLAlchemy 2.0 Core queries for real water-quality measurements."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from sqlalchemy import Connection, and_, func, select

from backend.app.db import DEFAULT_DATASET_ID, measurements_table, sites_table

_SITE_BATCH_SIZE = 400


def list_measurements(
    conn: Connection,
    site_id: str,
    indicators: Sequence[str],
    start: date,
    end: date,
    dataset_id: str = DEFAULT_DATASET_ID,
) -> list[dict]:
    """Rows for one site between start and end (inclusive), ordered by date."""
    if not indicators:
        return []
    m = measurements_table
    stmt = (
        select(m.c.date, m.c.indicator, m.c.value, m.c.quality_flag)
        .where(
            and_(
                m.c.dataset_id == dataset_id,
                m.c.site_id == site_id,
                m.c.indicator.in_(list(indicators)),
                m.c.date.between(start.isoformat(), end.isoformat()),
            )
        )
        .order_by(m.c.date, m.c.indicator)
    )
    return [dict(row) for row in conn.execute(stmt).mappings()]


def list_distinct_indicators(
    conn: Connection, dataset_id: str = DEFAULT_DATASET_ID
) -> list[str]:
    """Return distinct indicator codes present in a dataset."""
    m = measurements_table
    stmt = (
        select(m.c.indicator)
        .where(m.c.dataset_id == dataset_id)
        .distinct()
        .order_by(m.c.indicator)
    )
    return [str(r[0]) for r in conn.execute(stmt).all()]


def list_latest_measurements_for_sites(
    conn: Connection,
    site_ids: Sequence[str],
    dataset_id: str = DEFAULT_DATASET_ID,
) -> dict[str, list[dict]]:
    """Latest week's measurements (matching sites.last_date) grouped by site_id."""
    unique_ids = list(dict.fromkeys(site_ids))
    if not unique_ids:
        return {}
    m, s = measurements_table, sites_table
    grouped: dict[str, list[dict]] = {}
    for start in range(0, len(unique_ids), _SITE_BATCH_SIZE):
        batch = unique_ids[start : start + _SITE_BATCH_SIZE]
        stmt = (
            select(m.c.site_id, m.c.date, m.c.indicator, m.c.value, m.c.quality_flag)
            .select_from(
                m.join(
                    s,
                    and_(
                        m.c.dataset_id == s.c.dataset_id,
                        m.c.site_id == s.c.site_id,
                        m.c.date == s.c.last_date,
                    ),
                )
            )
            .where(and_(m.c.dataset_id == dataset_id, m.c.site_id.in_(batch)))
            .order_by(m.c.site_id, m.c.indicator)
        )
        for row in conn.execute(stmt).mappings():
            grouped.setdefault(row["site_id"], []).append(dict(row))
    return grouped


def list_recent_two_reported_weeks(
    conn: Connection,
    site_ids: Sequence[str],
    dataset_id: str = DEFAULT_DATASET_ID,
) -> list[dict]:
    """Latest and previous reported measurement dates per site, ordered newest first."""
    unique_ids = list(dict.fromkeys(site_ids))
    if not unique_ids:
        return []
    m = measurements_table
    rows: list[dict] = []
    for start in range(0, len(unique_ids), _SITE_BATCH_SIZE):
        batch = unique_ids[start : start + _SITE_BATCH_SIZE]
        ranked = (
            select(
                m.c.site_id,
                m.c.date,
                m.c.indicator,
                m.c.value,
                m.c.quality_flag,
                func.dense_rank()
                .over(partition_by=m.c.site_id, order_by=m.c.date.desc())
                .label("rk"),
            )
            .where(and_(m.c.dataset_id == dataset_id, m.c.site_id.in_(batch)))
            .cte("ranked")
        )
        stmt = (
            select(
                ranked.c.site_id,
                ranked.c.date,
                ranked.c.indicator,
                ranked.c.value,
                ranked.c.quality_flag,
            )
            .where(ranked.c.rk <= 2)
            .order_by(ranked.c.site_id, ranked.c.date.desc(), ranked.c.indicator)
        )
        rows.extend(dict(row) for row in conn.execute(stmt).mappings())
    return rows
