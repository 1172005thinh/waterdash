from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas.indicators import IndicatorList
from backend.app.services import indicators as indicator_service

router = APIRouter(tags=["indicators"])


@router.get("/indicators", response_model=IndicatorList)
def list_indicators() -> IndicatorList:
    """Indicator metadata with GB 3838-2002 class limits, for chart bands and legends."""
    return indicator_service.list_indicators()
