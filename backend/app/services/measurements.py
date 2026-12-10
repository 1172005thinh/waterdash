"""Weekly time series per site, with explicit rows for missing weeks."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date, timedelta

from backend.app.domain.indicators import INDICATOR_CODES
from backend.app.errors import InvalidRequestError
from backend.app.repositories import measurements as measurement_repo
from backend.app.schemas.measurements import SeriesMeta, WeeklySeries, WeekRow
from backend.app.services.sites import require_site
from backend.app.services.values import rows_to_values

WEEK = timedelta(days=7)


def _first_monday_on_or_after(day: date) -> date:
    return day + timedelta(days=(7 - day.weekday()) % 7)


def _last_monday_on_or_before(day: date) -> date:
    return day - timedelta(days=day.weekday())


def get_weekly_series(
    conn: sqlite3.Connection,
    site_id: str,
    indicators: Sequence[str] | None,
    start: date | None,
    end: date | None,
) -> WeeklySeries:
    if start is not None and end is not None and start > end:
        raise InvalidRequestError(
            "start must be on or before end",
            [{"field": "start", "message": "start is after end", "type": "value_error"}],
        )
    site = require_site(conn, site_id)
    codes = [code for code in INDICATOR_CODES if indicators is None or code in indicators]

    # Clamp to the site's reporting span: weeks outside it are not "missing".
    first = date.fromisoformat(site["first_date"])
    last = date.fromisoformat(site["last_date"])
    range_start = _first_monday_on_or_after(max(start or first, first))
    range_end = _last_monday_on_or_before(min(end or last, last))

    rows = (
        measurement_repo.list_measurements(conn, site_id, codes, range_start, range_end)
        if range_start <= range_end
        else []
    )
    by_week: dict[str, list[dict]] = {}
    for row in rows:
        by_week.setdefault(row["date"], []).append(row)

    weeks: list[WeekRow] = []
    week = range_start
    while week <= range_end:
        week_rows = by_week.get(week.isoformat())
        weeks.append(
            WeekRow(
                date=week,
                status="observed" if week_rows else "missing",
                values=rows_to_values(week_rows or [], codes),
            )
        )
        week += WEEK

    return WeeklySeries(
        data=weeks,
        meta=SeriesMeta(
            site_id=site_id,
            start=weeks[0].date if weeks else None,
            end=weeks[-1].date if weeks else None,
            indicators=codes,
            n_weeks=len(weeks),
            n_missing_weeks=sum(1 for w in weeks if w.status == "missing"),
        ),
    )
