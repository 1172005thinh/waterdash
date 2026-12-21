from fastapi import APIRouter

from backend.app.api.v1.routers import (
    admin,
    alerts,
    dataset,
    datasets,
    forecasts,
    health,
    imputation,
    indicators,
    measurements,
    overview,
    sites,
    standards,
)

api_router = APIRouter()
for module in (
    health,
    dataset,
    datasets,
    standards,
    indicators,
    sites,
    measurements,
    imputation,
    overview,
    alerts,
    forecasts,
    admin,
):
    api_router.include_router(module.router)
