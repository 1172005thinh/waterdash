from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from backend.app.db import DbConnection
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.dataset import DatasetOut
from backend.app.services import dataset as dataset_service

router = APIRouter(tags=["dataset"])

DatasetIdQuery = Annotated[
    str | None, Query(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
]


@router.get(
    "/dataset",
    response_model=DatasetOut,
    responses={404: ERROR_RESPONSES[404], 503: ERROR_RESPONSES[503]},
)
def get_dataset(conn: DbConnection, dataset_id: DatasetIdQuery = None) -> DatasetOut:
    """Dataset provenance, citation and coverage (data_end is the dashboard's current week)."""
    return dataset_service.get_dataset(conn, dataset_id=dataset_id)
