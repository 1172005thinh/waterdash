from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response

from backend.app.api.v1.routers.sites import DatasetIdQuery, SiteId
from backend.app.db import DbConnection
from backend.app.domain.standards.base import StandardId
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.measurements import WeeklySeries
from backend.app.services import measurements as measurement_service

router = APIRouter(prefix="/sites/{site_id}/measurements", tags=["measurements"])


@router.get("", response_model=WeeklySeries, responses=ERROR_RESPONSES)
def get_measurements(
    conn: DbConnection,
    site_id: SiteId,
    indicator: Annotated[list[str] | None, Query()] = None,
    start: date | None = None,
    end: date | None = None,
    include_imputed: bool = True,
    dataset_id: DatasetIdQuery = None,
    standard: StandardId | None = None,
    default_temp_c: Annotated[float | None, Query(ge=0.0, le=45.0)] = None,
    allow_partial: bool | None = None,
) -> WeeklySeries:
    """Measurement series (ascending) with real, gap-filled, and active-standard evaluations."""
    return measurement_service.get_weekly_series(
        conn,
        site_id,
        indicator,
        start,
        end,
        include_imputed,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )


@router.get(
    ".csv",
    response_class=Response,
    responses={
        404: ERROR_RESPONSES[404],
        422: ERROR_RESPONSES[422],
        503: ERROR_RESPONSES[503],
    },
)
def export_measurements_csv(
    conn: DbConnection,
    site_id: SiteId,
    indicator: Annotated[list[str] | None, Query()] = None,
    start: date | None = None,
    end: date | None = None,
    include_imputed: bool = True,
    dataset_id: DatasetIdQuery = None,
    standard: StandardId | None = None,
    default_temp_c: Annotated[float | None, Query(ge=0.0, le=45.0)] = None,
    allow_partial: bool | None = None,
) -> Response:
    """Export one site's measurement series as CSV with dataset citation headers."""
    csv_text, filename = measurement_service.render_weekly_csv(
        conn,
        site_id,
        indicator,
        start,
        end,
        include_imputed,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get(
    ".parquet",
    response_class=Response,
    responses={
        404: ERROR_RESPONSES[404],
        422: ERROR_RESPONSES[422],
        503: ERROR_RESPONSES[503],
    },
)
def export_measurements_parquet(
    conn: DbConnection,
    site_id: SiteId,
    indicator: Annotated[list[str] | None, Query()] = None,
    start: date | None = None,
    end: date | None = None,
    include_imputed: bool = True,
    dataset_id: DatasetIdQuery = None,
    standard: StandardId | None = None,
    default_temp_c: Annotated[float | None, Query(ge=0.0, le=45.0)] = None,
    allow_partial: bool | None = None,
) -> Response:
    """Export one site's measurement series as Snappy-compressed Apache Parquet."""
    parquet_bytes, filename = measurement_service.render_weekly_parquet(
        conn,
        site_id,
        indicator,
        start,
        end,
        include_imputed,
        dataset_id=dataset_id,
        standard=standard,
        default_temp_c=default_temp_c,
        allow_partial=allow_partial,
    )
    return Response(
        content=parquet_bytes,
        media_type="application/vnd.apache.parquet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
