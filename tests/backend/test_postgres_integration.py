"""Real PostgreSQL 16 integration tests (activated when WATERDASH_TEST_DATABASE_URL is set).

Run automatically inside Docker Compose (`--profile test`) or against any PostgreSQL 16
instance by exporting:
    WATERDASH_TEST_DATABASE_URL=postgresql+psycopg://waterdash:waterdash_test@localhost:5432/waterdash_test
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text

from backend.app.config import Settings, get_settings
from backend.app.db import build_engine, dispose_engines
from backend.app.main import create_app
from backend.scripts.load_weekly import run_etl

PG_URL = os.environ.get("WATERDASH_TEST_DATABASE_URL", "").strip()
SAMPLE_VN_CSV = Path(__file__).resolve().parents[2] / "data" / "samples" / "vn_rivers_sample.csv"

pytestmark = pytest.mark.skipif(
    not PG_URL.startswith("postgresql"),
    reason="WATERDASH_TEST_DATABASE_URL not set to a PostgreSQL URL",
)


def test_postgres_partitioned_etl_and_admin_vn_wqi_roundtrip(
    weekly_csv: Path, tmp_path: Path
) -> None:
    dispose_engines()
    parquet_dir = tmp_path / "pg_parquet"
    summary = run_etl(weekly_csv, PG_URL, parquet_dir=parquet_dir)
    assert summary["n_sites"] == 2

    # Verify native PostgreSQL yearly range partitioning on measurements.
    engine = build_engine(PG_URL)
    try:
        with engine.connect() as conn:
            part_count = conn.execute(
                text(
                    "SELECT COUNT(*) FROM pg_inherits "
                    "WHERE inhparent = 'measurements'::regclass"
                )
            ).scalar_one()
        assert int(part_count) >= 20
    finally:
        engine.dispose()

    settings = Settings(
        database_url=PG_URL,
        parquet_dir=parquet_dir,
        admin_token=SecretStr("pg-admin-token"),
        enable_docs=True,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        assert client.get("/api/v1/health").json() == {"status": "ok", "database": "ok"}
        assert client.get("/api/v1/config").json()["database_backend"] == "postgresql"

        raw_bytes = SAMPLE_VN_CSV.read_bytes()
        headers = {"X-Admin-Token": "pg-admin-token"}
        inspected = client.post(
            "/api/v1/admin/cleaning/inspect",
            headers=headers,
            files={"file": ("vn_rivers_sample.csv", raw_bytes, "text/csv")},
        ).json()
        cfg = {**inspected["suggested_mapping"], "rules": inspected["suggested_rules"]}
        r_ingest = client.post(
            "/api/v1/admin/datasets/ingest",
            headers=headers,
            files={"file": ("vn_rivers_sample.csv", raw_bytes, "text/csv")},
            data={
                "dataset_id": "pg-vn-demo",
                "name": "PG VN Demo",
                "default_standard": "vn_wqi",
                "config_json": json.dumps(cfg),
            },
        )
        assert r_ingest.status_code == 201

        # Verify alphanumeric site_id ordering does not crash on PostgreSQL.
        r_sites = client.get(
            "/api/v1/sites", params={"dataset_id": "pg-vn-demo", "standard": "vn_wqi"}
        )
        assert r_sites.status_code == 200
        assert len(r_sites.json()["data"]) == 10
        assert (
            client.delete("/api/v1/admin/datasets/pg-vn-demo", headers=headers).status_code == 204
        )
