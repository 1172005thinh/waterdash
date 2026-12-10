---
name: fastapi-backend
description: FastAPI + SQLite backend patterns for the waterdash water-quality dashboard — project layout, settings, DB access, repositories/services/routers, error handling, serving ML forecasts, and Docker readiness. Use when creating or changing anything under backend/.
---

# FastAPI Backend (waterdash)

Patterns for the dashboard API. Read `AGENTS.md` first for domain facts
(CODMn vs WQI, dataset columns) and repo rules.

## When to Activate

- Creating the `backend/` package or a new endpoint
- Adding DB tables, queries, or the data-loading (ETL) script
- Exposing ML forecasts or imputed values through the API
- Preparing the service for Docker / nginx deployment

## Layout

```
backend/
  requirements.txt          # fastapi, uvicorn[standard], pydantic-settings, + ml deps
  app/
    __init__.py
    main.py                 # create_app(), lifespan, router registration, error handlers
    config.py               # Settings (pydantic-settings), read from env
    db.py                   # connection factory, schema init
    errors.py               # AppError hierarchy + handlers
    api/v1/routers/         # sites.py, measurements.py, forecasts.py, health.py
    schemas/                # Pydantic request/response models
    services/               # business logic (aggregation, imputation, forecasting)
    repositories/           # SQL only, returns plain dicts/dataclasses
  scripts/
    load_weekly.py          # ETL: data/raw/weekly.csv -> SQLite
```

Flow: `router -> service -> repository`. Routers parse/validate and map to schemas;
services hold logic; repositories hold SQL. No SQL in routers or services.

## Settings

```python
# backend/app/config.py
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment / .env."""

    model_config = SettingsConfigDict(env_file=".env", env_prefix="WATERDASH_")

    db_path: Path = Path("data/waterdash.sqlite3")
    model_path: Path = Path("ml/artifacts/codmn_weekly.joblib")
    cors_origins: list[str] = ["http://localhost:8080"]
    enable_docs: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
```

Document every new variable in `.env.example`.

## Database access (SQLite)

Use the standard library `sqlite3`; it is enough for a read-heavy demo.
One connection per request via a dependency; `row_factory` for dict-like rows.

```python
# backend/app/db.py
import sqlite3
from collections.abc import Iterator

from fastapi import Depends

from backend.app.config import Settings, get_settings


def get_connection(settings: Settings = Depends(get_settings)) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()
```

Suggested schema (normalize the long-form CSV), applied by an idempotent
`init_schema(conn)` in `db.py` that runs `conn.executescript(SCHEMA_SQL)`; the ETL
script and test fixtures call it too:

```sql
CREATE TABLE IF NOT EXISTS sites (
    site_id   TEXT PRIMARY KEY,
    longitude REAL NOT NULL,
    latitude  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS measurements (
    site_id    TEXT NOT NULL REFERENCES sites(site_id),
    date       TEXT NOT NULL,            -- ISO yyyy-mm-dd
    indicator  TEXT NOT NULL,            -- CODMn | NH4N | DO | pH
    value      REAL,                     -- NULL = missing
    is_imputed INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (site_id, date, indicator)
);
CREATE INDEX IF NOT EXISTS idx_measurements_site_date ON measurements(site_id, date);
CREATE TABLE IF NOT EXISTS forecasts (
    site_id               TEXT NOT NULL REFERENCES sites(site_id),
    indicator             TEXT NOT NULL,
    last_observation_date TEXT NOT NULL,
    forecast_date         TEXT NOT NULL,
    predicted_value       REAL NOT NULL,
    model_name            TEXT NOT NULL,
    created_at            TEXT NOT NULL,
    PRIMARY KEY (site_id, indicator, forecast_date)
);
```

Store dates as ISO strings; convert the CSV's `dd/mm/YYYY` in the ETL script only.

## Repository

```python
# backend/app/repositories/measurements.py
import sqlite3
from datetime import date


def list_measurements(
    conn: sqlite3.Connection,
    site_id: str,
    indicator: str | None,
    start: date | None,
    end: date | None,
) -> list[dict]:
    sql = "SELECT date, indicator, value, is_imputed FROM measurements WHERE site_id = ?"
    params: list[object] = [site_id]
    if indicator is not None:
        sql += " AND indicator = ?"
        params.append(indicator)
    if start is not None:
        sql += " AND date >= ?"
        params.append(start.isoformat())
    if end is not None:
        sql += " AND date <= ?"
        params.append(end.isoformat())
    sql += " ORDER BY date"
    return [dict(row) for row in conn.execute(sql, params)]
```

Only the SQL text is built conditionally; every value goes through `?` parameters.

## Schemas

```python
# backend/app/schemas/measurements.py
from datetime import date
from typing import Literal

from pydantic import BaseModel

Indicator = Literal["CODMn", "NH4N", "DO", "pH"]


class Measurement(BaseModel):
    date: date
    indicator: Indicator
    value: float | None
    is_imputed: bool


class MeasurementList(BaseModel):
    data: list[Measurement]
```

Use `Literal`/`Enum` for indicators so FastAPI rejects unknown values with 422.

## Router

```python
# backend/app/api/v1/routers/measurements.py
import sqlite3
from datetime import date

from fastapi import APIRouter, Depends, Query

from backend.app.db import get_connection
from backend.app.schemas.measurements import Indicator, MeasurementList
from backend.app.services import measurements as service

router = APIRouter(prefix="/sites/{site_id}/measurements", tags=["measurements"])


@router.get("", response_model=MeasurementList)
def get_measurements(
    site_id: str,
    indicator: Indicator | None = None,
    start: date | None = Query(None),
    end: date | None = Query(None),
    conn: sqlite3.Connection = Depends(get_connection),
) -> MeasurementList:
    return service.get_site_measurements(conn, site_id, indicator, start, end)
```

Register in `main.py` with `app.include_router(router, prefix="/api/v1")`.

## Errors

```python
# backend/app/errors.py
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": exc.code, "message": exc.message}},
        )
```

Services raise `NotFoundError("Site not found")`; never return `None` to mean 404.
Also override FastAPI's validation handler so 422 bodies use the same envelope.

## Serving ML forecasts

Two acceptable modes; pick one per feature and document it in `AGENTS.md`:

1. **Precomputed (default, simplest)** — a script runs `ml.predict` logic and writes
   rows into `forecasts`; the API only reads the table. Fast, deterministic, easy to demo.
2. **On-demand** — load the artifact once at startup and predict for one site.

```python
# backend/app/main.py (lifespan excerpt)
from contextlib import asynccontextmanager

import joblib
from fastapi import FastAPI

from backend.app.config import get_settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Honor test overrides of get_settings (see python-testing skill).
    settings = app.dependency_overrides.get(get_settings, get_settings)()
    # Missing artifact is allowed: forecast endpoints return 503 instead of crashing.
    app.state.forecast_artifact = (
        joblib.load(settings.model_path) if settings.model_path.is_file() else None
    )
    yield
```

Rules:
- Reuse `ml.forecasting` (`build_forecast_frame`, `predict_with_strategy`,
  `feature_columns`) — never copy feature logic into the backend.
- Check `artifact["feature_columns"] == feature_columns()` like `ml/predict.py` does.
- Return `indicator`, `last_observation_date`, `forecast_date`, `model_name` with each
  forecast so the UI can show staleness and avoid calling it WQI.
- Only load artifacts produced by our own training; `joblib.load` executes code from
  the file.

## Deployment readiness

- `GET /api/v1/health` returns `{"status": "ok"}` and checks the DB opens.
- Bind `0.0.0.0` inside the container; nginx terminates TLS and proxies `/api/`.
- SQLite file lives on a Docker volume; the ETL script is idempotent
  (`INSERT OR REPLACE`), so re-running it never duplicates rows.
- Disable or protect `/docs` in production via `WATERDASH_ENABLE_DOCS`.
- Set CORS from settings; never `allow_origins=["*"]` with credentials.

## Checklist

- [ ] Router thin, logic in service, SQL in repository
- [ ] Parameterized SQL only
- [ ] Pydantic response model on every route
- [ ] Errors use the shared envelope and correct status codes
- [ ] New env vars added to `.env.example`
- [ ] `TestClient` tests with a temp DB (see `python-testing` skill)
- [ ] Commands/endpoints documented in `AGENTS.md` / README
