from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query

from backend.app.db import DbConnection
from backend.app.domain.standards.base import StandardId
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.sites import SiteDetail, SiteList
from backend.app.services import sites as site_service

router = APIRouter(prefix="/sites", tags=["sites"])

SiteId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[\w.\-]+$")]
DatasetIdQuery = Annotated[
    str | None, Query(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
]


@router.get(
    "",
    response_model=SiteList,
    responses={404: ERROR_RESPONSES[404], 422: ERROR_RESPONSES[422], 503: ERROR_RESPONSES[503]},
)
def list_sites(
    conn: DbConnection,
    min_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    min_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    max_lon: Annotated[float | None, Query(ge=-180, le=180)] = None,
    max_lat: Annotated[float | None, Query(ge=-90, le=90)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=500)] = 200,
    dataset_id: DatasetIdQuery = None,
    standard: StandardId | None = None,
    default_temp_c: Annotated[float | None, Query(ge=0.0, le=45.0)] = None,
    allow_partial: bool | None = None,
) -> SiteList:
    """Monitoring sites, optionally inside a map bounding box (all four bounds required)."""
    bbox = site_service.make_bbox(min_lon, min_lat, max_lon, max_lat)
    return site_service.list_sites(
        conn,
        bbox,
        page,
        per_page,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )


@router.get("/{site_id}", response_model=SiteDetail, responses=ERROR_RESPONSES)
def get_site(
    conn: DbConnection,
    site_id: SiteId,
    dataset_id: DatasetIdQuery = None,
    standard: StandardId | None = None,
    default_temp_c: Annotated[float | None, Query(ge=0.0, le=45.0)] = None,
    allow_partial: bool | None = None,
) -> SiteDetail:
    """One site with its latest values, active-standard evaluation, and optional forecast."""
    return site_service.get_site_detail(
        conn,
        site_id,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )
