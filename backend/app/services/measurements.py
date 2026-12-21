"""Time series per site: real values, gap-filled values, CSV and Parquet exports."""

from __future__ import annotations

import csv
import io
from collections.abc import Sequence
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import Connection

from backend.app.db import DEFAULT_DATASET_ID
from backend.app.domain.classes import evaluate_week_class
from backend.app.domain.dataset import DATASET_CITATION, DATASET_LICENSE_NOTE
from backend.app.domain.parquet_store import dataframe_to_parquet_bytes
from backend.app.domain.standards import StandardId, evaluate_water_quality
from backend.app.errors import InvalidRequestError
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import imputation as imputation_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.schemas.measurements import SeriesMeta, WeeklySeries, WeekRow
from backend.app.services.config import (
    get_dataset_cadence,
    get_dataset_indicators,
    resolve_dataset_id,
    resolve_eval_config,
    to_evaluation_out,
)
from backend.app.services.sites import require_site
from backend.app.services.values import rows_to_values

WEEK = timedelta(days=7)


def _first_monday_on_or_after(day: date) -> date:
    return day + timedelta(days=(7 - day.weekday()) % 7)


def _last_monday_on_or_before(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _group_by_date(rows: Sequence[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["date"], []).append(row)
    return grouped


def get_weekly_series(
    conn: Connection,
    site_id: str,
    indicators: Sequence[str] | None,
    start: date | None,
    end: date | None,
    include_imputed: bool = True,
    *,
    dataset_id: str | None = None,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
) -> WeeklySeries:
    if start is not None and end is not None and start > end:
        raise InvalidRequestError(
            "start must be on or before end",
            [{"field": "start", "message": "start is after end", "type": "value_error"}],
        )
    ds_id = resolve_dataset_id(conn, dataset_id)
    eval_cfg = resolve_eval_config(conn, ds_id, standard, default_temp_c, allow_partial)
    site = require_site(conn, site_id, ds_id)

    known_indicators = get_dataset_indicators(conn, ds_id)
    if indicators is not None:
        unknown = [ind for ind in indicators if ind not in known_indicators]
        if unknown:
            raise InvalidRequestError(
                f"Unknown indicator(s) for dataset {ds_id!r}: {', '.join(unknown)}",
                [
                    {
                        "field": "indicator",
                        "message": f"unknown indicator(s): {', '.join(unknown)}",
                        "type": "value_error",
                    }
                ],
            )
        codes = [code for code in known_indicators if code in indicators]
    else:
        codes = list(known_indicators)

    first = date.fromisoformat(site["first_date"])
    last = date.fromisoformat(site["last_date"])
    cadence = get_dataset_cadence(conn, ds_id)
    use_weekly_grid = cadence == "weekly" and first.weekday() == 0 and last.weekday() == 0

    if use_weekly_grid:
        range_start = _first_monday_on_or_after(max(start or first, first))
        range_end = _last_monday_on_or_before(min(end or last, last))
    else:
        range_start = max(start or first, first)
        range_end = min(end or last, last)

    has_range = range_start <= range_end
    real_by_date = _group_by_date(
        measurement_repo.list_measurements(
            conn, site_id, codes, range_start, range_end, dataset_id=ds_id
        )
        if has_range
        else []
    )
    filled_by_date = _group_by_date(
        imputation_repo.list_imputed(
            conn, site_id, codes, range_start, range_end, dataset_id=ds_id
        )
        if has_range and include_imputed
        else []
    )

    if not has_range:
        date_points: list[date] = []
    elif use_weekly_grid:
        date_points = []
        cursor = range_start
        while cursor <= range_end:
            date_points.append(cursor)
            cursor += WEEK
    else:
        all_date_strs = sorted(set(real_by_date) | set(filled_by_date))
        date_points = [date.fromisoformat(d) for d in all_date_strs]

    weeks: list[WeekRow] = []
    for dt in date_points:
        key = dt.isoformat()
        real = real_by_date.get(key, [])
        filled = filled_by_date.get(key, [])
        status = "observed" if real else "imputed" if filled else "missing"
        values = rows_to_values(real, codes, filled)
        wc = evaluate_week_class(values)
        ev = evaluate_water_quality(values, eval_cfg)
        weeks.append(
            WeekRow(
                date=dt,
                status=status,
                values=values,
                water_class=wc.water_class,
                deciding_indicator=wc.deciding_indicator,
                class_estimated=wc.class_estimated,
                evaluation=to_evaluation_out(ev),
            )
        )

    return WeeklySeries(
        data=weeks,
        meta=SeriesMeta(
            dataset_id=ds_id,
            standard=eval_cfg.standard,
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
    conn: Connection,
    site_id: str,
    indicators: Sequence[str] | None,
    start: date | None,
    end: date | None,
    include_imputed: bool = True,
    *,
    dataset_id: str | None = None,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
) -> tuple[str, str]:
    """Render a site's time series as CSV with dataset citation comment headers."""
    series = get_weekly_series(
        conn,
        site_id,
        indicators,
        start,
        end,
        include_imputed,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )
    ds_id = series.meta.dataset_id
    site = require_site(conn, site_id, ds_id)
    site_name = str(site["name"]).replace("\r", " ").replace("\n", " ")

    record = dataset_repo.get_dataset_record(conn, ds_id)
    if ds_id == DEFAULT_DATASET_ID or record is None:
        citation = DATASET_CITATION
        license_note = DATASET_LICENSE_NOTE
    else:
        citation = record.get("citation") or record["name"]
        license_note = record.get("license_note") or "User-provided dataset."

    buf = io.StringIO()
    buf.write(f"# Citation: {citation}\n")
    buf.write(f"# License: {license_note}\n")
    buf.write(f"# Site: {site_id} ({site_name})\n")

    writer = csv.writer(buf, lineterminator="\n")
    include_eval_cols = series.meta.standard != "gb3838"
    header = [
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
    if include_eval_cols:
        header.extend(["standard", "score", "level_code"])
    writer.writerow(header)

    for week_row in series.data:
        ev = week_row.evaluation
        for code in series.meta.indicators:
            iv = week_row.values[code]
            row_vals = [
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
            if include_eval_cols:
                row_vals.extend(
                    [
                        series.meta.standard,
                        "" if (ev is None or ev.score is None) else ev.score,
                        "" if (ev is None or ev.level_code is None) else ev.level_code,
                    ]
                )
            writer.writerow(row_vals)

    safe_id = "".join(c if c.isalnum() or c in "._-" else "_" for c in site_id)
    return buf.getvalue(), f"site-{safe_id}-measurements.csv"


def render_weekly_parquet(
    conn: Connection,
    site_id: str,
    indicators: Sequence[str] | None,
    start: date | None,
    end: date | None,
    include_imputed: bool = True,
    *,
    dataset_id: str | None = None,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
) -> tuple[bytes, str]:
    """Render a site's time series as Snappy-compressed Apache Parquet."""
    series = get_weekly_series(
        conn,
        site_id,
        indicators,
        start,
        end,
        include_imputed,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )
    records: list[dict] = []
    for week_row in series.data:
        ev = week_row.evaluation
        for code in series.meta.indicators:
            iv = week_row.values[code]
            records.append(
                {
                    "dataset_id": series.meta.dataset_id,
                    "site_id": site_id,
                    "date": week_row.date.isoformat(),
                    "status": week_row.status,
                    "standard": series.meta.standard,
                    "score": ev.score if ev else None,
                    "level_code": ev.level_code if ev else None,
                    "class": week_row.water_class,
                    "deciding_indicator": week_row.deciding_indicator,
                    "class_estimated": week_row.class_estimated,
                    "indicator": code,
                    "value": iv.value,
                    "quality_flag": iv.quality_flag,
                    "is_imputed": iv.is_imputed,
                    "impute_method": iv.impute_method,
                }
            )
    columns = [
        "dataset_id",
        "site_id",
        "date",
        "status",
        "standard",
        "score",
        "level_code",
        "class",
        "deciding_indicator",
        "class_estimated",
        "indicator",
        "value",
        "quality_flag",
        "is_imputed",
        "impute_method",
    ]
    df = pd.DataFrame.from_records(records, columns=columns)
    safe_id = "".join(c if c.isalnum() or c in "._-" else "_" for c in site_id)
    return dataframe_to_parquet_bytes(df), f"site-{safe_id}-measurements.parquet"
