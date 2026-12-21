from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.v1.routers.sites import DatasetIdQuery
from backend.app.db import DbConnection
from backend.app.schemas.common import ERROR_RESPONSES
from backend.app.schemas.imputation import ImputationSummary
from backend.app.services import imputation as imputation_service

router = APIRouter(tags=["imputation"])


@router.get(
    "/imputation",
    response_model=ImputationSummary,
    responses={404: ERROR_RESPONSES[404], 503: ERROR_RESPONSES[503]},
)
def get_imputation(conn: DbConnection, dataset_id: DatasetIdQuery = None) -> ImputationSummary:
    """How gaps are filled, how many values were filled, and the masked evaluation results."""
    return imputation_service.get_summary(conn, dataset_id=dataset_id)
