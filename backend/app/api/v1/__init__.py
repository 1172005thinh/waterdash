from fastapi import APIRouter

from backend.app.api.v1.routers import (
    dataset,
    health,
    imputation,
    indicators,
    measurements,
    sites,
)

api_router = APIRouter()
for module in (health, dataset, indicators, sites, measurements, imputation):
    api_router.include_router(module.router)
