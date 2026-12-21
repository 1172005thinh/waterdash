"""Integration tests for Admin CSV cleaning, multi-dataset ingestion, Parquet, and VN_WQI."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.app.config import Settings, get_settings
from backend.app.main import create_app

API = "/api/v1"
ADMIN_TOKEN = "test-secret-admin-token-42"
SAMPLE_VN_CSV = Path(__file__).resolve().parents[2] / "data" / "samples" / "vn_rivers_sample.csv"


@pytest.fixture
def admin_client(db_path: Path, tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        db_path=db_path,
        parquet_dir=tmp_path / "parquet",
        admin_token=SecretStr(ADMIN_TOKEN),
        max_upload_mb=1,
        enable_docs=True,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as client:
        yield client


def _headers(token: str = ADMIN_TOKEN) -> dict[str, str]:
    return {"X-Admin-Token": token}


def test_admin_auth_fail_closed_and_token_checks(
    client: TestClient, admin_client: TestClient
) -> None:
    # Default test client has no admin_token -> fail closed 503.
    r_disabled = client.get(f"{API}/admin/ping")
    assert r_disabled.status_code == 503
    assert r_disabled.json()["error"]["code"] == "service_unavailable"

    # Missing header -> 401.
    r_missing = admin_client.get(f"{API}/admin/ping")
    assert r_missing.status_code == 401
    assert r_missing.json()["error"]["code"] == "unauthorized"

    # Wrong token -> 403.
    r_wrong = admin_client.get(f"{API}/admin/ping", headers=_headers("wrong-token"))
    assert r_wrong.status_code == 403
    assert r_wrong.json()["error"]["code"] == "forbidden"

    # Valid X-Admin-Token and Bearer header -> 200.
    assert admin_client.get(f"{API}/admin/ping", headers=_headers()).status_code == 200
    assert (
        admin_client.get(
            f"{API}/admin/ping", headers={"Authorization": f"Bearer {ADMIN_TOKEN}"}
        ).status_code
        == 200
    )


def test_admin_rejects_non_csv_and_oversized_upload(admin_client: TestClient) -> None:
    r_ext = admin_client.post(
        f"{API}/admin/cleaning/inspect",
        headers=_headers(),
        files={"file": ("notes.txt", b"a,b\n1,2\n", "text/plain")},
    )
    assert r_ext.status_code == 422

    big_payload = b"a,b\n" + (b"1,2\n" * 300_000)  # > 1 MB limit in fixture
    r_big = admin_client.post(
        f"{API}/admin/cleaning/inspect",
        headers=_headers(),
        files={"file": ("huge.csv", big_payload, "text/csv")},
    )
    assert r_big.status_code == 413
    assert r_big.json()["error"]["code"] == "payload_too_large"


def test_full_admin_cleaning_parquet_ingest_and_vn_wqi_flow(admin_client: TestClient) -> None:
    assert SAMPLE_VN_CSV.is_file()
    raw_bytes = SAMPLE_VN_CSV.read_bytes()

    # 1. Inspect VN rivers sample CSV.
    r_inspect = admin_client.post(
        f"{API}/admin/cleaning/inspect",
        headers=_headers(),
        files={"file": ("vn_rivers_sample.csv", raw_bytes, "text/csv")},
    )
    assert r_inspect.status_code == 200
    inspected = r_inspect.json()
    assert inspected["detected_format"] == "wide"
    assert inspected["row_count"] >= 40
    mapping = inspected["suggested_mapping"]
    config_payload = {
        **mapping,
        "rules": inspected["suggested_rules"],
        "drop_duplicates": True,
        "strip_whitespace": True,
    }

    # 2. Dry-run preview detects intentional anomalies (invalid pH/DO/NH4N + 1 duplicate).
    r_preview = admin_client.post(
        f"{API}/admin/cleaning/preview",
        headers=_headers(),
        files={"file": ("vn_rivers_sample.csv", raw_bytes, "text/csv")},
        data={"config_json": json.dumps(config_payload)},
    )
    assert r_preview.status_code == 200
    report = r_preview.json()
    assert report["duplicates_removed"] == 1
    assert report["counts"]["invalid"] >= 3
    assert report["counts"]["missing"] >= 1
    assert len(report["issue_samples"]) >= 3

    # 3. Export cleaned CSV & Snappy Parquet.
    r_csv = admin_client.post(
        f"{API}/admin/cleaning/export",
        headers=_headers(),
        files={"file": ("vn_rivers_sample.csv", raw_bytes, "text/csv")},
        data={"config_json": json.dumps(config_payload), "format": "csv"},
    )
    assert r_csv.status_code == 200
    assert r_csv.headers["content-type"].startswith("text/csv")

    r_pq = admin_client.post(
        f"{API}/admin/cleaning/export",
        headers=_headers(),
        files={"file": ("vn_rivers_sample.csv", raw_bytes, "text/csv")},
        data={"config_json": json.dumps(config_payload), "format": "parquet"},
    )
    assert r_pq.status_code == 200
    pq_table = pq.read_table(io.BytesIO(r_pq.content))
    assert pq_table.num_rows == report["total_rows_out"]

    # 4. Ingest into DB + Hive-partitioned Parquet.
    r_ingest = admin_client.post(
        f"{API}/admin/datasets/ingest",
        headers=_headers(),
        files={"file": ("vn_rivers_sample.csv", raw_bytes, "text/csv")},
        data={
            "dataset_id": "vn-rivers-demo",
            "name": "Vietnam Rivers Demo",
            "source": "MONRE Sample",
            "default_standard": "vn_wqi",
            "config_json": json.dumps(config_payload),
            "run_impute": "true",
        },
    )
    assert r_ingest.status_code == 201
    ingested = r_ingest.json()
    assert ingested["dataset_id"] == "vn-rivers-demo"
    assert ingested["n_sites"] == 10
    assert ingested["parquet_files"] >= 1
    assert Path(ingested["parquet_path"]).exists()

    # 5. Verify public catalog, standards, overview, sites, alerts, and site Parquet download.
    r_ds = admin_client.get(f"{API}/datasets")
    assert r_ds.status_code == 200
    ds_ids = {d["dataset_id"] for d in r_ds.json()["data"]}
    assert {"cnemc-weekly", "vn-rivers-demo"} <= ds_ids

    r_std = admin_client.get(f"{API}/standards")
    assert r_std.status_code == 200
    assert [s["id"] for s in r_std.json()["data"]] == ["vn_wqi", "awqi", "gb3838"]

    r_ov = admin_client.get(
        f"{API}/overview", params={"dataset_id": "vn-rivers-demo", "standard": "vn_wqi"}
    )
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["total_sites"] == 10
    assert ov["standard"] == "vn_wqi"
    assert sum(ov["level_counts"].values()) == 10
    assert ov["pct_acceptable"] is not None

    r_sites = admin_client.get(
        f"{API}/sites", params={"dataset_id": "vn-rivers-demo", "standard": "vn_wqi"}
    )
    assert r_sites.status_code == 200
    sites = {s["site_id"]: s for s in r_sites.json()["data"]}
    assert "VN-HN-01" in sites
    assert sites["VN-HN-01"]["latest_evaluation"]["standard"] == "vn_wqi"
    assert sites["VN-HN-01"]["latest_evaluation"]["partial"] is False
    assert sites["VN-HN-01"]["latest_evaluation"]["score"] is not None
    # To Lich river should be poor/critical under VN_WQI.
    assert sites["VN-HN-02"]["latest_evaluation"]["is_poor"] is True

    r_alerts = admin_client.get(
        f"{API}/alerts", params={"dataset_id": "vn-rivers-demo", "standard": "vn_wqi"}
    )
    assert r_alerts.status_code == 200
    alert_ids = {a["site_id"] for a in r_alerts.json()["data"]}
    assert "VN-HN-02" in alert_ids
    to_lich = next(a for a in r_alerts.json()["data"] if a["site_id"] == "VN-HN-02")
    assert "poor_quality" in to_lich["reasons"]

    r_site_pq = admin_client.get(
        f"{API}/sites/VN-HN-01/measurements.parquet",
        params={"dataset_id": "vn-rivers-demo", "standard": "vn_wqi"},
    )
    assert r_site_pq.status_code == 200
    site_pq_tbl = pq.read_table(io.BytesIO(r_site_pq.content))
    assert site_pq_tbl.num_rows > 0
    assert "score" in site_pq_tbl.column_names

    r_site_csv = admin_client.get(
        f"{API}/sites/VN-HN-01/measurements.csv",
        params={"dataset_id": "vn-rivers-demo", "standard": "vn_wqi"},
    )
    assert r_site_csv.status_code == 200
    assert "standard,score,level_code" in r_site_csv.text

    # 6. Rule-set preset CRUD & system config persistence.
    r_rs_create = admin_client.post(
        f"{API}/admin/rule-sets",
        headers=_headers(),
        json={
            "rule_set_id": "vn-qcvn08",
            "name": "VN QCVN 08 Cleaning",
            "description": "Standard bounds",
            "config": config_payload,
        },
    )
    assert r_rs_create.status_code == 201
    assert len(admin_client.get(f"{API}/admin/rule-sets", headers=_headers()).json()["data"]) == 1
    assert (
        admin_client.delete(f"{API}/admin/rule-sets/vn-qcvn08", headers=_headers()).status_code
        == 204
    )

    r_cfg = admin_client.put(
        f"{API}/admin/config",
        headers=_headers(),
        json={"active_dataset_id": "vn-rivers-demo", "active_standard": "vn_wqi"},
    )
    assert r_cfg.status_code == 200
    assert r_cfg.json()["active_dataset_id"] == "vn-rivers-demo"
    assert r_cfg.json()["active_standard"] == "vn_wqi"

    # 7. Delete custom dataset (cascades DB + Parquet); base dataset protected with 409.
    assert (
        admin_client.delete(f"{API}/admin/datasets/cnemc-weekly", headers=_headers()).status_code
        == 409
    )
    assert (
        admin_client.delete(f"{API}/admin/datasets/vn-rivers-demo", headers=_headers()).status_code
        == 204
    )
    assert not Path(ingested["parquet_path"]).exists()
    assert admin_client.get(f"{API}/config").json()["active_dataset_id"] == "cnemc-weekly"
