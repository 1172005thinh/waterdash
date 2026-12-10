from __future__ import annotations

from fastapi import APIRouter

from backend.app.db import DbConnection
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.dataset import DatasetOut
from backend.app.services import dataset as dataset_service

router = APIRouter(tags=["dataset"])


@router.get("/dataset", response_model=DatasetOut, responses={503: ERROR_RESPONSES[503]})
def get_dataset(conn: DbConnection) -> DatasetOut:
    """Dataset provenance, citation and coverage (data_end is the dashboard's current week)."""
    return dataset_service.get_dataset(conn)
