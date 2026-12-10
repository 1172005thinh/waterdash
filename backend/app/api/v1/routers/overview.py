from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.db import DbConnection
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.overview import OverviewOut
from backend.app.services import overview as overview_service
from backend.app.services import sites as site_service

router = APIRouter(tags=["overview"])


@router.get(
    "/overview",
    response_model=OverviewOut,
    responses={422: ERROR_RESPONSES[422], 503: ERROR_RESPONSES[503]},
)
def get_overview(
    conn: DbConnection,
    min_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    min_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    max_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    max_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
) -> OverviewOut:
    """Overview class counts and compliance summary, optionally inside a bounding box."""
    bbox = site_service.make_bbox(min_lon, min_lat, max_lon, max_lat)
    return overview_service.get_overview(conn, bbox)
