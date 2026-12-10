"""SQLite schema and connection helpers.

The database is derived data: the ETL script rebuilds it from the raw CSV, so
schema changes need no migrations — re-run the ETL instead.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends

from backend.app.config import Settings, get_settings
from backend.app.errors import ServiceUnavailableError

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sites (
    site_id    TEXT PRIMARY KEY,
    name       TEXT NOT NULL,
    longitude  REAL NOT NULL,
    latitude   REAL NOT NULL,
    source     TEXT NOT NULL,
    first_date TEXT NOT NULL,          -- ISO yyyy-mm-dd (Monday)
    last_date  TEXT NOT NULL,
    n_weeks    INTEGER NOT NULL        -- weeks with at least one measurement
);

CREATE TABLE IF NOT EXISTS measurements (    -- real measurements only
    site_id      TEXT NOT NULL REFERENCES sites(site_id),
    date         TEXT NOT NULL,        -- ISO yyyy-mm-dd (Monday)
    indicator    TEXT NOT NULL,        -- CODMn | NH4N | DO | pH
    value        REAL,                 -- cleaned value; NULL when invalid
    raw_value    REAL NOT NULL,        -- value as published
    quality_flag TEXT NOT NULL CHECK (quality_flag IN ('ok', 'suspect', 'invalid')),
    PRIMARY KEY (site_id, date, indicator)
);
CREATE INDEX IF NOT EXISTS idx_measurements_site_date ON measurements(site_id, date);

CREATE TABLE IF NOT EXISTS imputed_values (    -- gap-filled cells, kept apart from real data
    site_id   TEXT NOT NULL REFERENCES sites(site_id),
    date      TEXT NOT NULL,
    indicator TEXT NOT NULL,
    value     REAL NOT NULL,
    method    TEXT NOT NULL,                     -- locf | linear | seasonal
    gap_weeks INTEGER NOT NULL,                  -- length of the gap this cell belongs to
    PRIMARY KEY (site_id, date, indicator)
);

CREATE TABLE IF NOT EXISTS imputation_eval (   -- masked evaluation results
    indicator TEXT NOT NULL,
    method    TEXT NOT NULL,
    gap_weeks INTEGER NOT NULL,
    n         INTEGER NOT NULL,
    mae       REAL NOT NULL,
    rmse      REAL NOT NULL,
    nmae      REAL NOT NULL,
    PRIMARY KEY (indicator, method, gap_weeks)
);

CREATE TABLE IF NOT EXISTS dataset_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS forecasts (
    site_id               TEXT NOT NULL REFERENCES sites(site_id),
    indicator             TEXT NOT NULL,
    last_observation_date TEXT NOT NULL,
    forecast_date         TEXT NOT NULL,
    last_value            REAL,
    predicted_value       REAL NOT NULL,
    model_name            TEXT NOT NULL,
    created_at            TEXT NOT NULL,
    PRIMARY KEY (site_id, indicator, forecast_date)
);
"""


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)


def connect_readonly(path: Path) -> sqlite3.Connection:
    """Open the database read-only; the API never writes."""
    if not path.is_file():
        raise ServiceUnavailableError(
            "Database is not loaded yet; run `python -m backend.scripts.load_weekly`."
        )
    uri = f"{path.resolve().as_uri()}?mode=ro"
    # FastAPI may run a dependency and its endpoint on different worker threads.
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def get_connection(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[sqlite3.Connection]:
    conn = connect_readonly(settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


DbConnection = Annotated[sqlite3.Connection, Depends(get_connection)]
