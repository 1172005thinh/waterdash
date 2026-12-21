from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.db import DbConnection
from backend.app.domain.standards.base import StandardId
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.overview import OverviewOut
from backend.app.services import overview as overview_service
from backend.app.services import sites as site_service

router = APIRouter(tags=["overview"])

DatasetIdQuery = Annotated[
    str | None, Query(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
]


@router.get(
    "/overview",
    response_model=OverviewOut,
    responses={404: ERROR_RESPONSES[404], 422: ERROR_RESPONSES[422], 503: ERROR_RESPONSES[503]},
)
def get_overview(
    conn: DbConnection,
    min_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    min_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    max_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    max_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    dataset_id: DatasetIdQuery = None,
    standard: StandardId | None = None,
    default_temp_c: Annotated[float | None, Query(ge=0.0, le=45.0)] = None,
    allow_partial: bool | None = None,
) -> OverviewOut:
    """Overview quality counts and compliance summary, optionally inside a bounding box."""
    bbox = site_service.make_bbox(min_lon, min_lat, max_lon, max_lat)
    return overview_service.get_overview(
        conn,
        bbox,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )
