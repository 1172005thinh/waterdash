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
) -> WeeklySeries:
    """One row per week (ascending), including weeks with no data (`status: missing`).

    The range is clamped to the site's reporting span. Repeat `indicator` to select
    several, e.g. `?indicator=CODMn&indicator=DO`; default is all four.
    """
    return measurement_service.get_weekly_series(conn, site_id, indicator, start, end)
