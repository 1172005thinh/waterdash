from fastapi import APIRouter

from backend.app.api.v1.routers import (
    alerts,
    dataset,
    forecasts,
    health,
    imputation,
    indicators,
    measurements,
    overview,
    sites,
)

api_router = APIRouter()
for module in (
    health,
    dataset,
    indicators,
    sites,
    measurements,
    imputation,
    overview,
    alerts,
    forecasts,
):
    api_router.include_router(module.router)
