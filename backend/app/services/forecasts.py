"""Business logic for serving precomputed indicator forecasts."""

from __future__ import annotations

from datetime import date

from sqlalchemy import Connection

from backend.app.domain.classes import classify_indicator
from backend.app.domain.indicators import Indicator
from backend.app.repositories import dataset as dataset_repo
from backend.app.repositories import forecasts as forecast_repo
from backend.app.repositories.sites import BBox
from backend.app.schemas.forecasts import ForecastList, ForecastMeta, ForecastOut
from backend.app.services.config import resolve_dataset_id


def to_forecast_out(row: dict, data_end: str) -> ForecastOut:
    """Map a joined forecast row into the API schema with staleness and class metadata."""
    last_obs = row["last_observation_date"]
    predicted_class = classify_indicator(row["indicator"], row["predicted_value"])
    is_stale = bool(data_end and last_obs < data_end)
    weeks_behind = (
        max(0, (date.fromisoformat(data_end) - date.fromisoformat(last_obs)).days // 7)
        if data_end
        else 0
    )
    return ForecastOut(
        site_id=row["site_id"],
        site_name=row["site_name"],
        indicator=row["indicator"],
        last_observation_date=date.fromisoformat(last_obs),
        forecast_date=date.fromisoformat(row["forecast_date"]),
        last_value=row["last_value"],
        predicted_value=row["predicted_value"],
        predicted_class=predicted_class,
        model_name=row["model_name"],
        created_at=row["created_at"],
        is_stale=is_stale,
        weeks_behind_dataset=weeks_behind,
    )


def list_forecasts(
    conn: Connection,
    indicator: Indicator = "CODMn",
    site_id: str | None = None,
    bbox: BBox | None = None,
    *,
    dataset_id: str | None = None,
) -> ForecastList:
    """Return precomputed forecasts matching the requested filters."""
    ds_id = resolve_dataset_id(conn, dataset_id)
    meta = dataset_repo.get_meta(conn, ds_id)
    data_end = meta.get("data_end", "")
    data_end_date = date.fromisoformat(data_end) if data_end else None

    rows = forecast_repo.list_forecasts(conn, indicator, site_id, bbox, dataset_id=ds_id)
    if rows:
        available = True
        model_name: str | None = rows[0]["model_name"]
    elif site_id is not None or bbox is not None:
        unfiltered = forecast_repo.list_forecasts(conn, indicator, None, None, dataset_id=ds_id)
        available = bool(unfiltered)
        model_name = unfiltered[0]["model_name"] if unfiltered else None
    else:
        available = False
        model_name = None

    items = [to_forecast_out(row, data_end) for row in rows]
    return ForecastList(
        data=items,
        meta=ForecastMeta(
            total=len(items),
            indicator=indicator,
            model_name=model_name,
            data_end=data_end_date,
            available=available,
        ),
    )
