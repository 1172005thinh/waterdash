"""SQLAlchemy 2.0 Core queries for gap-filled values and masked evaluation metrics."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from sqlalchemy import Connection, and_, func, select, tuple_

from backend.app.db import (
    DEFAULT_DATASET_ID,
    imputation_eval_table,
    imputed_values_table,
    sites_table,
)

_PAIR_BATCH_SIZE = 400


def list_imputed(
    conn: Connection,
    site_id: str,
    indicators: Sequence[str],
    start: date,
    end: date,
    dataset_id: str = DEFAULT_DATASET_ID,
) -> list[dict]:
    """Gap-filled cells for one site between start and end (inclusive)."""
    if not indicators:
        return []
    iv = imputed_values_table
    stmt = (
        select(iv.c.date, iv.c.indicator, iv.c.value, iv.c.method, iv.c.gap_weeks)
        .where(
            and_(
                iv.c.dataset_id == dataset_id,
                iv.c.site_id == site_id,
                iv.c.indicator.in_(list(indicators)),
                iv.c.date.between(start.isoformat(), end.isoformat()),
            )
        )
        .order_by(iv.c.date, iv.c.indicator)
    )
    return [dict(row) for row in conn.execute(stmt).mappings()]


def count_by_indicator(
    conn: Connection, dataset_id: str = DEFAULT_DATASET_ID
) -> dict[str, int]:
    iv = imputed_values_table
    stmt = (
        select(iv.c.indicator, func.count().label("n"))
        .where(iv.c.dataset_id == dataset_id)
        .group_by(iv.c.indicator)
    )
    return {row["indicator"]: int(row["n"]) for row in conn.execute(stmt).mappings()}


def list_evaluation(
    conn: Connection, dataset_id: str = DEFAULT_DATASET_ID
) -> list[dict]:
    ev = imputation_eval_table
    stmt = (
        select(ev.c.indicator, ev.c.method, ev.c.gap_weeks, ev.c.n, ev.c.mae, ev.c.rmse, ev.c.nmae)
        .where(ev.c.dataset_id == dataset_id)
        .order_by(ev.c.indicator, ev.c.gap_weeks, ev.c.method)
    )
    return [dict(row) for row in conn.execute(stmt).mappings()]


def list_latest_imputed_for_sites(
    conn: Connection,
    site_ids: Sequence[str],
    dataset_id: str = DEFAULT_DATASET_ID,
) -> dict[str, list[dict]]:
    """Latest week's gap-filled cells (matching sites.last_date) grouped by site_id."""
    unique_ids = list(dict.fromkeys(site_ids))
    if not unique_ids:
        return {}
    iv, s = imputed_values_table, sites_table
    grouped: dict[str, list[dict]] = {}
    for start in range(0, len(unique_ids), _PAIR_BATCH_SIZE):
        batch = unique_ids[start : start + _PAIR_BATCH_SIZE]
        stmt = (
            select(iv.c.site_id, iv.c.date, iv.c.indicator, iv.c.value, iv.c.method, iv.c.gap_weeks)
            .select_from(
                iv.join(
                    s,
                    and_(
                        iv.c.dataset_id == s.c.dataset_id,
                        iv.c.site_id == s.c.site_id,
                        iv.c.date == s.c.last_date,
                    ),
                )
            )
            .where(and_(iv.c.dataset_id == dataset_id, iv.c.site_id.in_(batch)))
            .order_by(iv.c.site_id, iv.c.indicator)
        )
        for row in conn.execute(stmt).mappings():
            grouped.setdefault(row["site_id"], []).append(dict(row))
    return grouped


def list_imputed_for_site_dates(
    conn: Connection,
    pairs: Sequence[tuple[str, str]],
    dataset_id: str = DEFAULT_DATASET_ID,
) -> dict[tuple[str, str], list[dict]]:
    """Gap-filled cells matching the requested (site_id, date) pairs."""
    unique_pairs = list(dict.fromkeys(pairs))
    if not unique_pairs:
        return {}
    iv = imputed_values_table
    grouped: dict[tuple[str, str], list[dict]] = {}
    for start in range(0, len(unique_pairs), _PAIR_BATCH_SIZE):
        batch = unique_pairs[start : start + _PAIR_BATCH_SIZE]
        stmt = (
            select(iv.c.site_id, iv.c.date, iv.c.indicator, iv.c.value, iv.c.method, iv.c.gap_weeks)
            .where(
                and_(
                    iv.c.dataset_id == dataset_id,
                    tuple_(iv.c.site_id, iv.c.date).in_(batch),
                )
            )
            .order_by(iv.c.site_id, iv.c.date, iv.c.indicator)
        )
        for row in conn.execute(stmt).mappings():
            key = (row["site_id"], row["date"])
            grouped.setdefault(key, []).append(dict(row))
    return grouped
