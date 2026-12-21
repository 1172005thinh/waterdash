from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.v1.routers.sites import DatasetIdQuery
from backend.app.db import DbConnection
from backend.app.domain.standards.base import StandardId
from backend.app.schemas.alerts import AlertList
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.services import alerts as alert_service
from backend.app.services import sites as site_service

router = APIRouter(tags=["alerts"])


@router.get(
    "/alerts",
    response_model=AlertList,
    responses={404: ERROR_RESPONSES[404], 422: ERROR_RESPONSES[422], 503: ERROR_RESPONSES[503]},
)
def list_alerts(
    conn: DbConnection,
    min_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    min_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    max_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    max_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    dataset_id: DatasetIdQuery = None,
    standard: StandardId | None = None,
    default_temp_c: Annotated[float | None, Query(ge=0.0, le=45.0)] = None,
    allow_partial: bool | None = None,
) -> AlertList:
    """Sites with poor water quality or deterioration vs previous reported date."""
    bbox = site_service.make_bbox(min_lon, min_lat, max_lon, max_lat)
    return alert_service.list_alerts(
        conn,
        bbox,
        limit,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )
