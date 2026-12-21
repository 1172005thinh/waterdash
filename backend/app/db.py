"""SQLAlchemy 2.0 Core schema, PostgreSQL range partitioning, and connection helpers.

Production and Docker Compose target PostgreSQL 16 (Amazon RDS compatible) with
native yearly RANGE partitioning on `measurements(date)`. Offline tests can run
against any SQLAlchemy 2.0 URL without duplicating repository code.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from sqlalchemy import (
    CheckConstraint,
    Column,
    Connection,
    Engine,
    Float,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    create_engine,
    text,
)
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.pool import NullPool

from backend.app.config import Settings, get_settings
from backend.app.errors import ServiceUnavailableError

DEFAULT_DATASET_ID = "cnemc-weekly"

metadata = MetaData()

datasets_table = Table(
    "datasets",
    metadata,
    Column("dataset_id", String(64), primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False, server_default=""),
    Column("source", Text, nullable=False, server_default=""),
    Column("citation", Text, nullable=False, server_default=""),
    Column("license_note", Text, nullable=False, server_default=""),
    Column("default_standard", String(32), nullable=False, server_default="gb3838"),
    Column("cadence", String(16), nullable=False, server_default="weekly"),
    Column("data_start", String(32), nullable=False, server_default=""),
    Column("data_end", String(32), nullable=False, server_default=""),
    Column("indicators_json", Text, nullable=False, server_default="[]"),
    Column("cleaning_rules_json", Text, nullable=False, server_default="{}"),
    Column("parquet_path", Text, nullable=False, server_default=""),
    Column("n_sites", Integer, nullable=False, server_default="0"),
    Column("n_measurements", Integer, nullable=False, server_default="0"),
    Column("n_ok", Integer, nullable=False, server_default="0"),
    Column("n_suspect", Integer, nullable=False, server_default="0"),
    Column("n_invalid", Integer, nullable=False, server_default="0"),
    Column("file_md5", String(64), nullable=False, server_default=""),
    Column("loaded_at", String(64), nullable=False, server_default=""),
)

sites_table = Table(
    "sites",
    metadata,
    Column("dataset_id", String(64), nullable=False, server_default=DEFAULT_DATASET_ID),
    Column("site_id", String(64), nullable=False),
    Column("name", Text, nullable=False),
    Column("longitude", Float, nullable=False),
    Column("latitude", Float, nullable=False),
    Column("source", Text, nullable=False),
    Column("first_date", String(32), nullable=False),
    Column("last_date", String(32), nullable=False),
    Column("n_weeks", Integer, nullable=False),
    PrimaryKeyConstraint("dataset_id", "site_id", name="pk_sites"),
)

measurements_table = Table(
    "measurements",
    metadata,
    Column("dataset_id", String(64), nullable=False, server_default=DEFAULT_DATASET_ID),
    Column("site_id", String(64), nullable=False),
    Column("date", String(32), nullable=False),
    Column("indicator", String(64), nullable=False),
    Column("value", Float, nullable=True),
    Column("raw_value", Float, nullable=False),
    Column("quality_flag", String(16), nullable=False),
    PrimaryKeyConstraint("dataset_id", "site_id", "date", "indicator", name="pk_measurements"),
    CheckConstraint("quality_flag IN ('ok', 'suspect', 'invalid')", name="ck_meas_flag"),
)
Index(
    "idx_measurements_ds_site_date",
    measurements_table.c.dataset_id,
    measurements_table.c.site_id,
    measurements_table.c.date,
)

imputed_values_table = Table(
    "imputed_values",
    metadata,
    Column("dataset_id", String(64), nullable=False, server_default=DEFAULT_DATASET_ID),
    Column("site_id", String(64), nullable=False),
    Column("date", String(32), nullable=False),
    Column("indicator", String(64), nullable=False),
    Column("value", Float, nullable=False),
    Column("method", String(32), nullable=False),
    Column("gap_weeks", Integer, nullable=False),
    PrimaryKeyConstraint("dataset_id", "site_id", "date", "indicator", name="pk_imputed"),
)

imputation_eval_table = Table(
    "imputation_eval",
    metadata,
    Column("dataset_id", String(64), nullable=False, server_default=DEFAULT_DATASET_ID),
    Column("indicator", String(64), nullable=False),
    Column("method", String(32), nullable=False),
    Column("gap_weeks", Integer, nullable=False),
    Column("n", Integer, nullable=False),
    Column("mae", Float, nullable=False),
    Column("rmse", Float, nullable=False),
    Column("nmae", Float, nullable=False),
    PrimaryKeyConstraint("dataset_id", "indicator", "method", "gap_weeks", name="pk_imp_eval"),
)

dataset_meta_table = Table(
    "dataset_meta",
    metadata,
    Column("dataset_id", String(64), nullable=False, server_default=DEFAULT_DATASET_ID),
    Column("key", String(128), nullable=False),
    Column("value", Text, nullable=False),
    PrimaryKeyConstraint("dataset_id", "key", name="pk_dataset_meta"),
)

forecasts_table = Table(
    "forecasts",
    metadata,
    Column("dataset_id", String(64), nullable=False, server_default=DEFAULT_DATASET_ID),
    Column("site_id", String(64), nullable=False),
    Column("indicator", String(64), nullable=False),
    Column("last_observation_date", String(32), nullable=False),
    Column("forecast_date", String(32), nullable=False),
    Column("last_value", Float, nullable=True),
    Column("predicted_value", Float, nullable=False),
    Column("model_name", Text, nullable=False),
    Column("created_at", String(64), nullable=False),
    PrimaryKeyConstraint(
        "dataset_id", "site_id", "indicator", "forecast_date", name="pk_forecasts"
    ),
)

cleaning_rule_sets_table = Table(
    "cleaning_rule_sets",
    metadata,
    Column("rule_set_id", String(64), primary_key=True),
    Column("name", Text, nullable=False),
    Column("description", Text, nullable=False, server_default=""),
    Column("rules_json", Text, nullable=False),
    Column("created_at", String(64), nullable=False),
    Column("updated_at", String(64), nullable=False),
)

app_settings_table = Table(
    "app_settings",
    metadata,
    Column("key", String(128), primary_key=True),
    Column("value", Text, nullable=False),
)

_PG_PARTITION_START_YEAR = 2007
_PG_PARTITION_END_YEAR = 2027


def _init_postgres_partitioned_measurements(conn: Connection) -> None:
    """Create range-partitioned measurements table on PostgreSQL for time-series scalability."""
    conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS measurements (
                dataset_id   VARCHAR(64) NOT NULL DEFAULT 'cnemc-weekly',
                site_id      VARCHAR(64) NOT NULL,
                date         VARCHAR(32) NOT NULL,
                indicator    VARCHAR(64) NOT NULL,
                value        DOUBLE PRECISION,
                raw_value    DOUBLE PRECISION NOT NULL,
                quality_flag VARCHAR(16) NOT NULL
                    CHECK (quality_flag IN ('ok', 'suspect', 'invalid')),
                PRIMARY KEY (dataset_id, site_id, date, indicator)
            ) PARTITION BY RANGE (date)
            """
        )
    )
    for year in range(_PG_PARTITION_START_YEAR, _PG_PARTITION_END_YEAR + 1):
        conn.execute(
            text(
                f"CREATE TABLE IF NOT EXISTS measurements_y{year} "
                f"PARTITION OF measurements "
                f"FOR VALUES FROM ('{year}-01-01') TO ('{year + 1}-01-01')"
            )
        )
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS measurements_default "
            "PARTITION OF measurements DEFAULT"
        )
    )
    conn.execute(
        text(
            "CREATE INDEX IF NOT EXISTS idx_measurements_ds_site_date "
            "ON measurements (dataset_id, site_id, date)"
        )
    )


def init_schema(engine: Engine) -> None:
    """Create all tables (with PostgreSQL yearly range partitioning on measurements)."""
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            _init_postgres_partitioned_measurements(conn)
        non_meas_tables = [t for t in metadata.sorted_tables if t.name != "measurements"]
        metadata.create_all(engine, tables=non_meas_tables)
    else:
        metadata.create_all(engine)


_ENGINE_LOCK = threading.Lock()
_ENGINES: dict[str, Engine] = {}


def build_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy 2.0 Engine for PostgreSQL or local test DB."""
    if database_url.startswith("postgresql"):
        return create_engine(
            database_url,
            pool_size=5,
            max_overflow=10,
            pool_pre_ping=True,
            pool_recycle=1800,
            future=True,
        )
    # Use NullPool for local file URLs so test temp files are closed promptly on Windows.
    return create_engine(
        database_url,
        poolclass=NullPool,
        connect_args={"check_same_thread": False},
        future=True,
    )


def get_engine(settings: Settings) -> Engine:
    url = settings.resolved_database_url()
    with _ENGINE_LOCK:
        engine = _ENGINES.get(url)
        if engine is None:
            engine = build_engine(url)
            _ENGINES[url] = engine
        return engine


def dispose_engines() -> None:
    with _ENGINE_LOCK:
        for engine in _ENGINES.values():
            engine.dispose()
        _ENGINES.clear()


def _ensure_local_file_exists(settings: Settings) -> None:
    if not settings.database_url:
        db_file = Path(settings.db_path)
        if not db_file.is_file():
            raise ServiceUnavailableError(
                "Database is not loaded yet; run `python -m backend.scripts.load_weekly`."
            )


def get_connection(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[Connection]:
    """Yield a read connection; raise 503 if the database is unreachable or uninitialized."""
    _ensure_local_file_exists(settings)
    engine = get_engine(settings)
    try:
        conn = engine.connect()
    except (OperationalError, SQLAlchemyError) as exc:
        raise ServiceUnavailableError("Database connection failed.") from exc
    try:
        yield conn
    finally:
        conn.close()


def get_write_connection(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[Connection]:
    """Yield a transactional read-write connection for Admin endpoints."""
    if not settings.database_url:
        Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    engine = get_engine(settings)
    try:
        init_schema(engine)
        with engine.begin() as conn:
            yield conn
    except (OperationalError, SQLAlchemyError) as exc:
        raise ServiceUnavailableError("Database write transaction failed.") from exc


DbConnection = Annotated[Connection, Depends(get_connection)]
DbWriteConnection = Annotated[Connection, Depends(get_write_connection)]
