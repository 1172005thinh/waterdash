"""Public dataset catalog endpoint for multi-dataset switching."""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.db import DbConnection
from backend.app.schemas.admin import DatasetCatalogOut
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.services import admin as admin_service

router = APIRouter(tags=["datasets"])


@router.get("/datasets", response_model=DatasetCatalogOut, responses={503: ERROR_RESPONSES[503]})
def list_datasets(conn: DbConnection) -> DatasetCatalogOut:
    """List all loaded datasets (base ETL + Admin uploads) and the active default dataset."""
    return admin_service.list_dataset_catalog(conn)
