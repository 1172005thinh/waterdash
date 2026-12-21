"""API routes for precomputed single-indicator forecasts."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.v1.routers.sites import DatasetIdQuery
from backend.app.db import DbConnection
from backend.app.domain.indicators import Indicator
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.forecasts import ForecastList
from backend.app.services import forecasts as forecast_service
from backend.app.services import sites as site_service

router = APIRouter(prefix="/forecasts", tags=["forecasts"])


@router.get(
    "",
    response_model=ForecastList,
    responses={404: ERROR_RESPONSES[404], 422: ERROR_RESPONSES[422], 503: ERROR_RESPONSES[503]},
)
def list_forecasts(
    conn: DbConnection,
    site_id: Annotated[
        str | None, Query(min_length=1, max_length=64, pattern=r"^[\w.\-]+$")
    ] = None,
    indicator: Indicator = "CODMn",
    min_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    min_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    max_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    max_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    dataset_id: DatasetIdQuery = None,
) -> ForecastList:
    """One-week-ahead forecasts for one indicator per monitoring site."""
    bbox = site_service.make_bbox(min_lon, min_lat, max_lon, max_lat)
    return forecast_service.list_forecasts(
        conn, indicator, site_id, bbox, dataset_id=dataset_id
    )
