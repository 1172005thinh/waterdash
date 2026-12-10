from __future__ import annotations

from fastapi import APIRouter

from backend.app.db import DbConnection
from backend.app.repositories import dataset as dataset_repo
from backend.app.schemas.common import ERROR_RESPONSES, HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut, responses={503: ERROR_RESPONSES[503]})
def health(conn: DbConnection) -> HealthOut:
    """Liveness + database check, used by Docker healthchecks."""
    dataset_repo.ping(conn)
    return HealthOut(status="ok", database="ok")
