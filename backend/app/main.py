"""FastAPI application factory for the waterdash API."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api.v1 import api_router
from backend.app.config import Settings, get_settings
from backend.app.db import dispose_engines
from backend.app.errors import register_error_handlers

API_PREFIX = "/api/v1"


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    dispose_engines()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # Docs live under /api so they are reachable through the nginx /api/ proxy.
    app = FastAPI(
        title="waterdash API",
        version="0.2.0",
        description=(
            "Water-quality monitoring, generic CSV cleaning, multi-standard evaluation "
            "(VN_WQI 1460/QD-TCMT, AWQI, GB 3838-2002), and forecasting API backed by "
            "PostgreSQL and Apache Parquet."
        ),
        docs_url="/api/docs" if settings.enable_docs else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.enable_docs else None,
        lifespan=_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["*"],
    )
    register_error_handlers(app)
    app.include_router(api_router, prefix=API_PREFIX)
    return app


app = create_app()
