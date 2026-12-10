"""Weekly time series per site: real values, gap-filled values and explicit missing weeks."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date, timedelta

from backend.app.domain.indicators import INDICATOR_CODES
from backend.app.errors import InvalidRequestError
from backend.app.repositories import imputation as imputation_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.schemas.measurements import SeriesMeta, WeeklySeries, WeekRow
from backend.app.services.sites import require_site
from backend.app.services.values import rows_to_values

WEEK = timedelta(days=7)


def _first_monday_on_or_after(day: date) -> date:
    return day + timedelta(days=(7 - day.weekday()) % 7)


def _last_monday_on_or_before(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _group_by_week(rows: Sequence[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["date"], []).append(row)
    return grouped


def get_weekly_series(
    conn: sqlite3.Connection,
    site_id: str,
    indicators: Sequence[str] | None,
    start: date | None,
    end: date | None,
    include_imputed: bool = True,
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

    has_range = range_start <= range_end
    real_by_week = _group_by_week(
        measurement_repo.list_measurements(conn, site_id, codes, range_start, range_end)
        if has_range
        else []
    )
    filled_by_week = _group_by_week(
        imputation_repo.list_imputed(conn, site_id, codes, range_start, range_end)
        if has_range and include_imputed
        else []
    )

    weeks: list[WeekRow] = []
    week = range_start
    while week <= range_end:
        real = real_by_week.get(week.isoformat(), [])
        filled = filled_by_week.get(week.isoformat(), [])
        status = "observed" if real else "imputed" if filled else "missing"
        weeks.append(WeekRow(date=week, status=status, values=rows_to_values(real, codes, filled)))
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
            n_imputed_values=sum(
                1 for w in weeks for value in w.values.values() if value.is_imputed
            ),
        ),
    )
