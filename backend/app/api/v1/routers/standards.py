"""Public endpoints for water-quality evaluation standards catalog and system configuration."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.config import Settings, get_settings
from backend.app.db import DbConnection
from backend.app.domain.standards import list_standards_catalog
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.standards import AppConfigOut, StandardList
from backend.app.services import config as config_service

router = APIRouter(tags=["standards"])


@router.get("/standards", response_model=StandardList)
def get_standards() -> StandardList:
    """List supported water-quality evaluation standards (VN_WQI, AWQI, GB 3838-2002)."""
    return StandardList(data=list_standards_catalog())


@router.get("/config", response_model=AppConfigOut, responses={503: ERROR_RESPONSES[503]})
def get_config(
    conn: DbConnection,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AppConfigOut:
    """Active default dataset, evaluation standard, VN_WQI parameters, and storage engine."""
    return config_service.get_app_config(conn, settings)
