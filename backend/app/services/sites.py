from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import date

from backend.app.domain.classes import WeekClass, evaluate_week_class
from backend.app.domain.indicators import INDICATOR_CODES
from backend.app.errors import InvalidRequestError, NotFoundError
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import forecasts as forecast_repo
from backend.app.repositories import imputation as imputation_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.repositories import sites as site_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.common import PageMeta
from backend.app.schemas.sites import LatestWeek, SiteDetail, SiteList, SiteOut
from backend.app.services.forecasts import to_forecast_out
from backend.app.services.values import rows_to_values


def make_bbox(
    min_lon: float | None, min_lat: float | None, max_lon: float | None, max_lat: float | None
) -> BBox | None:
    """Build a bounding box; all four bounds or none must be given."""
    bounds = (min_lon, min_lat, max_lon, max_lat)
    if all(b is None for b in bounds):
        return None
    if any(b is None for b in bounds):
        raise InvalidRequestError(
            "Bounding box needs all of min_lon, min_lat, max_lon, max_lat",
            [{"field": "bbox", "message": "incomplete bounding box", "type": "value_error"}],
        )
    if min_lon > max_lon or min_lat > max_lat:  # type: ignore[operator]
        raise InvalidRequestError(
            "Bounding box minimum must not exceed maximum",
            [{"field": "bbox", "message": "min greater than max", "type": "value_error"}],
        )
    return BBox(min_lon, min_lat, max_lon, max_lat)  # type: ignore[arg-type]


def _data_end(conn: sqlite3.Connection) -> str:
    return dataset_repo.get_meta(conn).get("data_end", "")


def _to_site(row: dict, data_end: str, wc: WeekClass) -> SiteOut:
    return SiteOut(
        **row,
        is_active=row["last_date"] == data_end,
        latest_class=wc.water_class,
        latest_deciding_indicator=wc.deciding_indicator,
        latest_class_estimated=wc.class_estimated,
    )


def evaluate_latest_classes(
    conn: sqlite3.Connection, site_ids: Sequence[str]
) -> dict[str, WeekClass]:
    """Batch-evaluate each site's latest week class (real + imputed values, zero N+1)."""
    if not site_ids:
        return {}
    real_by_site = measurement_repo.list_latest_measurements_for_sites(conn, site_ids)
    filled_by_site = imputation_repo.list_latest_imputed_for_sites(conn, site_ids)
    result: dict[str, WeekClass] = {}
    for sid in site_ids:
        values = rows_to_values(
            real_by_site.get(sid, ()),
            INDICATOR_CODES,
            filled_by_site.get(sid, ()),
        )
        result[sid] = evaluate_week_class(values)
    return result


def require_site(conn: sqlite3.Connection, site_id: str) -> dict:
    site = site_repo.get_site(conn, site_id)
    if site is None:
        raise NotFoundError(f"Site {site_id!r} not found")
    return site


def list_sites(conn: sqlite3.Connection, bbox: BBox | None, page: int, per_page: int) -> SiteList:
    data_end = _data_end(conn)
    rows = site_repo.list_sites(conn, bbox, limit=per_page, offset=(page - 1) * per_page)
    classes_by_site = evaluate_latest_classes(conn, [row["site_id"] for row in rows])
    return SiteList(
        data=[_to_site(row, data_end, classes_by_site[row["site_id"]]) for row in rows],
        meta=PageMeta(total=site_repo.count_sites(conn, bbox), page=page, per_page=per_page),
    )


def get_site_detail(conn: sqlite3.Connection, site_id: str) -> SiteDetail:
    site = require_site(conn, site_id)
    last = date.fromisoformat(site["last_date"])
    rows = measurement_repo.list_measurements(conn, site_id, INDICATOR_CODES, last, last)
    filled = imputation_repo.list_imputed(conn, site_id, INDICATOR_CODES, last, last)
    if rows or filled:
        values = rows_to_values(rows, INDICATOR_CODES, filled)
        wc = evaluate_week_class(values)
        latest: LatestWeek | None = LatestWeek(
            date=last,
            values=values,
            water_class=wc.water_class,
            deciding_indicator=wc.deciding_indicator,
            class_estimated=wc.class_estimated,
        )
    else:
        wc = WeekClass(water_class=None, deciding_indicator=None, class_estimated=False)
        latest = None
    data_end = _data_end(conn)
    forecast_row = forecast_repo.get_site_forecast(conn, site_id)
    forecast = to_forecast_out(forecast_row, data_end) if forecast_row is not None else None
    return SiteDetail(
        **_to_site(site, data_end, wc).model_dump(),
        latest=latest,
        forecast=forecast,
    )
