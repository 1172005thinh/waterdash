from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.api.v1.routers.sites import SiteId
from backend.app.db import DbConnection
from backend.app.domain.indicators import Indicator
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.measurements import WeeklySeries
from backend.app.services import measurements as measurement_service

router = APIRouter(prefix="/sites/{site_id}/measurements", tags=["measurements"])


@router.get("", response_model=WeeklySeries, responses=ERROR_RESPONSES)
def get_measurements(
    conn: DbConnection,
    site_id: SiteId,
    indicator: Annotated[list[Indicator] | None, Query()] = None,
    start: date | None = None,
    end: date | None = None,
    include_imputed: bool = True,
) -> WeeklySeries:
    """One row per week (ascending), including weeks with no real data.

    Short gaps are gap-filled (`is_imputed: true`, week `status: imputed` when no real
    value exists); set `include_imputed=false` to get real data only. The range is
    clamped to the site's reporting span. Repeat `indicator` to select several, e.g.
    `?indicator=CODMn&indicator=DO`; default is all four.
    """
    return measurement_service.get_weekly_series(
        conn, site_id, indicator, start, end, include_imputed
    )
