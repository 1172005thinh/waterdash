"""Tests for the official Vietnam Northern HCMC (2013-2024) ETL and VN_WQI/AWQI serving."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.config import Settings, get_settings
from backend.app.domain.dataset import VN_HCMC_DATASET_ID, VN_HCMC_DOI
from backend.app.main import create_app
from backend.scripts.load_vn_hcmc import run_vn_hcmc_etl


def _write_hcmc_fixture(data_dir: Path) -> Path:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "stations.csv").write_text(
        "station,river_system,water_body,position,group,latitude_N,longitude_E,"
        "location,monitoring_objective,years_monitored\n"
        "SG1,Saigon River,Saigon River,Main stem,Reference,11.2881,106.3542,"
        "Dau Tieng Dam,Upstream background,2013-2024\n"
        "RSG1,Saigon River,Rach Ba Bo,Tributary,Impacted,10.8920,106.7250,"
        "Industrial canal,Industrial wastewater impact,2013-2024\n",
        encoding="utf-8",
    )
    (data_dir / "data_CWPI.csv").write_text(
        "station,year,month,season,group,position,pH,DO,NO2_N,NH4_N,TSS,COD,"
        "coliform,CWPI,CWPI_class,coliform_unit_suspect\n"
        "SG1,2024,11,dry,Reference,Main stem,7.1,7.5,0.01,0.15,12.0,8.0,800.0,0.3,sub-clean,0\n"
        "SG1,2024,12,dry,Reference,Main stem,7.2,7.6,0.01,0.12,10.0,7.5,5.0,0.2,clean,1\n"
        "RSG1,2024,11,dry,Impacted,Tributary,6.5,2.2,0.25,8.5,140.0,65.0,32000.0,3.2,severely,0\n"
        "RSG1,2024,12,dry,Impacted,Tributary,6.4,1.8,0.35,12.0,180.0,95.0,48000.0,4.1,severely,0\n",
        encoding="utf-8",
    )
    return data_dir


def test_vn_hcmc_etl_loads_sets_default_and_serves_vn_wqi_and_awqi(tmp_path: Path) -> None:
    data_dir = _write_hcmc_fixture(tmp_path / "raw_hcmc")
    db_file = tmp_path / "hcmc.sqlite3"
    pq_dir = tmp_path / "parquet"
    merged_csv = tmp_path / "hcmc_merged.csv"

    summary = run_vn_hcmc_etl(
        data_dir,
        db_file,
        parquet_dir=pq_dir,
        set_as_default=True,
        write_merged_csv=merged_csv,
    )

    assert summary["dataset_id"] == VN_HCMC_DATASET_ID
    assert summary["n_sites"] == 2
    assert summary["n_measurements"] == 28  # 4 samples x 7 indicators
    assert summary["n_suspect"] == 1  # coliform_unit_suspect == 1
    assert summary["parquet_files"] == 1
    assert merged_csv.is_file()

    settings = Settings(db_path=db_file, parquet_dir=pq_dir, enable_docs=True)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings

    with TestClient(app) as client:
        cfg = client.get("/api/v1/config").json()
        assert cfg["active_dataset_id"] == VN_HCMC_DATASET_ID
        assert cfg["active_standard"] == "vn_wqi"
        assert cfg["vn_wqi_default_temp_c"] == 27.0

        ds = client.get("/api/v1/dataset").json()
        assert ds["dataset_id"] == VN_HCMC_DATASET_ID
        assert ds["doi"] == VN_HCMC_DOI
        assert "CC-BY-4.0" in ds["license_note"]
        assert ds["parquet_available"] is True

        ov = client.get("/api/v1/overview").json()
        assert ov["dataset_id"] == VN_HCMC_DATASET_ID
        assert ov["standard"] == "vn_wqi"
        assert ov["total_sites"] == 2
        assert ov["active_sites"] == 2

        # Both VN_WQI and AWQI evaluate all 7 parameters cleanly.
        sites_vn = {s["site_id"]: s for s in client.get("/api/v1/sites").json()["data"]}
        assert sites_vn["SG1"]["latest_evaluation"]["is_poor"] is False
        assert sites_vn["RSG1"]["latest_evaluation"]["is_poor"] is True

        sites_awqi = {
            s["site_id"]: s
            for s in client.get("/api/v1/sites", params={"standard": "awqi"}).json()["data"]
        }
        assert sites_awqi["SG1"]["latest_evaluation"]["standard"] == "awqi"
        assert sites_awqi["RSG1"]["latest_evaluation"]["is_poor"] is True

        # Monthly series preserves suspect flag on SG1 coliform (2024-12-01).
        series = client.get("/api/v1/sites/SG1/measurements").json()
        assert [r["date"] for r in series["data"]] == ["2024-11-01", "2024-12-01"]
        assert series["data"][1]["values"]["Coliform"]["quality_flag"] == "suspect"
