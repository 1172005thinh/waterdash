"""Weekly time series per site: real values, gap-filled values and explicit missing weeks."""

from __future__ import annotations

import csv
import io
import sqlite3
from collections.abc import Sequence
from datetime import date, timedelta

from backend.app.domain.classes import evaluate_week_class
from backend.app.domain.dataset import DATASET_CITATION, DATASET_LICENSE_NOTE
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
        values = rows_to_values(real, codes, filled)
        wc = evaluate_week_class(values)
        weeks.append(
            WeekRow(
                date=week,
                status=status,
                values=values,
                water_class=wc.water_class,
                deciding_indicator=wc.deciding_indicator,
                class_estimated=wc.class_estimated,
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
            n_imputed_values=sum(
                1 for w in weeks for value in w.values.values() if value.is_imputed
            ),
        ),
    )


def render_weekly_csv(
    conn: sqlite3.Connection,
    site_id: str,
    indicators: Sequence[str] | None,
    start: date | None,
    end: date | None,
    include_imputed: bool = True,
) -> tuple[str, str]:
    """Render a site's weekly time series as CSV with provenance comment headers."""
    series = get_weekly_series(conn, site_id, indicators, start, end, include_imputed)
    site = require_site(conn, site_id)
    site_name = str(site["name"]).replace("\r", " ").replace("\n", " ")

    buf = io.StringIO()
    buf.write(f"# Citation: {DATASET_CITATION}\n")
    buf.write(f"# License: {DATASET_LICENSE_NOTE}\n")
    buf.write(f"# Site: {site_id} ({site_name})\n")

    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "date",
            "status",
            "class",
            "deciding_indicator",
            "class_estimated",
            "indicator",
            "value",
            "quality_flag",
            "is_imputed",
            "impute_method",
        ]
    )
    for week_row in series.data:
        for code in series.meta.indicators:
            iv = week_row.values[code]
            writer.writerow(
                [
                    week_row.date.isoformat(),
                    week_row.status,
                    week_row.water_class or "",
                    week_row.deciding_indicator or "",
                    "true" if week_row.class_estimated else "false",
                    code,
                    "" if iv.value is None else iv.value,
                    iv.quality_flag,
                    "true" if iv.is_imputed else "false",
                    iv.impute_method or "",
                ]
            )

    safe_id = "".join(c if c.isalnum() or c in "._-" else "_" for c in site_id)
    return buf.getvalue(), f"site-{safe_id}-measurements.csv"
