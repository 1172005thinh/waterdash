"""Monitoring sites listing, detail, and batch latest evaluation (multi-dataset, multi-standard)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from sqlalchemy import Connection

from backend.app.domain.classes import WeekClass, evaluate_week_class
from backend.app.domain.standards import (
    EvaluationConfig,
    StandardEvaluation,
    StandardId,
    evaluate_water_quality,
)
from backend.app.errors import InvalidRequestError, NotFoundError
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import forecasts as forecast_repo
from backend.app.repositories import imputation as imputation_repo
from backend.app.repositories import measurements as measurement_repo
from backend.app.repositories import sites as site_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.common import PageMeta
from backend.app.schemas.sites import LatestWeek, SiteDetail, SiteList, SiteOut
from backend.app.services.config import (
    get_dataset_indicators,
    resolve_dataset_id,
    resolve_eval_config,
    to_evaluation_out,
)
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


def _data_end(conn: Connection, dataset_id: str) -> str:
    return dataset_repo.get_meta(conn, dataset_id).get("data_end", "")


def _to_site(row: dict, data_end: str, wc: WeekClass, ev: StandardEvaluation) -> SiteOut:
    return SiteOut(
        **row,
        is_active=row["last_date"] == data_end,
        latest_class=wc.water_class,
        latest_deciding_indicator=wc.deciding_indicator,
        latest_class_estimated=wc.class_estimated,
        latest_evaluation=to_evaluation_out(ev),
    )


def evaluate_latest(
    conn: Connection,
    site_ids: Sequence[str],
    dataset_id: str,
    eval_cfg: EvaluationConfig,
) -> dict[str, tuple[WeekClass, StandardEvaluation]]:
    """Batch-evaluate each site's latest date under GB 3838 and the active standard (zero N+1)."""
    if not site_ids:
        return {}
    indicators = get_dataset_indicators(conn, dataset_id)
    real_by_site = measurement_repo.list_latest_measurements_for_sites(
        conn, site_ids, dataset_id=dataset_id
    )
    filled_by_site = imputation_repo.list_latest_imputed_for_sites(
        conn, site_ids, dataset_id=dataset_id
    )
    result: dict[str, tuple[WeekClass, StandardEvaluation]] = {}
    for sid in site_ids:
        values = rows_to_values(
            real_by_site.get(sid, ()),
            indicators,
            filled_by_site.get(sid, ()),
        )
        wc = evaluate_week_class(values)
        ev = evaluate_water_quality(values, eval_cfg)
        result[sid] = (wc, ev)
    return result


def evaluate_latest_classes(
    conn: Connection, site_ids: Sequence[str], dataset_id: str | None = None
) -> dict[str, WeekClass]:
    """Backward-compatible helper returning GB 3838 classes for each site's latest week."""
    ds_id = resolve_dataset_id(conn, dataset_id)
    evaluated = evaluate_latest(conn, site_ids, ds_id, EvaluationConfig(standard="gb3838"))
    return {sid: pair[0] for sid, pair in evaluated.items()}


def require_site(conn: Connection, site_id: str, dataset_id: str) -> dict:
    site = site_repo.get_site(conn, site_id, dataset_id=dataset_id)
    if site is None:
        raise NotFoundError(f"Site {site_id!r} not found")
    return site


def list_sites(
    conn: Connection,
    bbox: BBox | None,
    page: int,
    per_page: int,
    *,
    dataset_id: str | None = None,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
) -> SiteList:
    ds_id = resolve_dataset_id(conn, dataset_id)
    eval_cfg = resolve_eval_config(conn, ds_id, standard, default_temp_c, allow_partial)
    data_end = _data_end(conn, ds_id)
    rows = site_repo.list_sites(
        conn, bbox, limit=per_page, offset=(page - 1) * per_page, dataset_id=ds_id
    )
    evaluated = evaluate_latest(conn, [row["site_id"] for row in rows], ds_id, eval_cfg)
    return SiteList(
        data=[
            _to_site(row, data_end, *evaluated[row["site_id"]])
            for row in rows
        ],
        meta=PageMeta(
            total=site_repo.count_sites(conn, bbox, dataset_id=ds_id),
            page=page,
            per_page=per_page,
        ),
    )


def get_site_detail(
    conn: Connection,
    site_id: str,
    *,
    dataset_id: str | None = None,
    standard: StandardId | None = None,
    default_temp_c: float | None = None,
    allow_partial: bool | None = None,
) -> SiteDetail:
    ds_id = resolve_dataset_id(conn, dataset_id)
    eval_cfg = resolve_eval_config(conn, ds_id, standard, default_temp_c, allow_partial)
    indicators = get_dataset_indicators(conn, ds_id)
    site = require_site(conn, site_id, ds_id)
    last = date.fromisoformat(site["last_date"])
    rows = measurement_repo.list_measurements(
        conn, site_id, indicators, last, last, dataset_id=ds_id
    )
    filled = imputation_repo.list_imputed(conn, site_id, indicators, last, last, dataset_id=ds_id)
    if rows or filled:
        values = rows_to_values(rows, indicators, filled)
        wc = evaluate_week_class(values)
        ev = evaluate_water_quality(values, eval_cfg)
        latest: LatestWeek | None = LatestWeek(
            date=last,
            values=values,
            water_class=wc.water_class,
            deciding_indicator=wc.deciding_indicator,
            class_estimated=wc.class_estimated,
            evaluation=to_evaluation_out(ev),
        )
    else:
        wc = WeekClass(water_class=None, deciding_indicator=None, class_estimated=False)
        ev = evaluate_water_quality({}, eval_cfg)
        latest = None
    data_end = _data_end(conn, ds_id)
    forecast_row = forecast_repo.get_site_forecast(conn, site_id, dataset_id=ds_id)
    forecast = to_forecast_out(forecast_row, data_end) if forecast_row is not None else None
    return SiteDetail(
        **_to_site(site, data_end, wc, ev).model_dump(),
        latest=latest,
        forecast=forecast,
    )
