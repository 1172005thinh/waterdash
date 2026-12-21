"""SQLAlchemy 2.0 Core queries for dataset metadata, catalog, and health checks."""

from __future__ import annotations

from sqlalchemy import Connection, delete, insert, select, text

from backend.app.db import (
    DEFAULT_DATASET_ID,
    dataset_meta_table,
    datasets_table,
    forecasts_table,
    imputation_eval_table,
    imputed_values_table,
    measurements_table,
    sites_table,
)


def get_meta(conn: Connection, dataset_id: str = DEFAULT_DATASET_ID) -> dict[str, str]:
    dm = dataset_meta_table
    stmt = select(dm.c.key, dm.c.value).where(dm.c.dataset_id == dataset_id)
    return {row["key"]: row["value"] for row in conn.execute(stmt).mappings()}


def ping(conn: Connection) -> None:
    conn.execute(text("SELECT 1")).scalar_one()


def list_datasets(conn: Connection) -> list[dict]:
    ds = datasets_table
    stmt = select(ds).order_by(ds.c.loaded_at.desc(), ds.c.dataset_id)
    return [dict(row) for row in conn.execute(stmt).mappings()]


def get_dataset_record(conn: Connection, dataset_id: str) -> dict | None:
    ds = datasets_table
    row = conn.execute(select(ds).where(ds.c.dataset_id == dataset_id)).mappings().first()
    return dict(row) if row else None


def upsert_dataset_record(conn: Connection, record: dict) -> None:
    ds = datasets_table
    conn.execute(delete(ds).where(ds.c.dataset_id == record["dataset_id"]))
    conn.execute(insert(ds).values(**record))


def delete_dataset_cascade(conn: Connection, dataset_id: str) -> bool:
    """Remove a dataset and all its associated sites, measurements, imputation, and forecasts."""
    existing = get_dataset_record(conn, dataset_id)
    if existing is None:
        return False
    for table in (
        forecasts_table,
        imputed_values_table,
        imputation_eval_table,
        measurements_table,
        sites_table,
        dataset_meta_table,
        datasets_table,
    ):
        conn.execute(delete(table).where(table.c.dataset_id == dataset_id))
    return True
