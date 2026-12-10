"""Tests for B4: precomputed CODMn forecasts ETL, schema validation, and API endpoints."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings, get_settings
from backend.app.main import create_app
from backend.scripts.load_weekly import compute_forecasts, run_etl
from ml.forecasting import feature_columns

API = "/api/v1"


class _StubConstantRegressor:
    """Top-level picklable regressor returning a constant forecast for any feature frame."""

    def __init__(self, value: float = 4.2) -> None:
        self.value = value

    def predict(self, frame: object) -> np.ndarray:
        return np.full(len(frame), self.value, dtype=float)


def _write_stub_artifact(
    path: Path,
    *,
    value: float = 4.2,
    columns: list[str] | None = None,
    model_name: str = "StubCODMnRegressor",
    indicator: str = "CODMn",
    strategy: str = "direct",
) -> Path:
    artifact = {
        "model": _StubConstantRegressor(value),
        "indicator": indicator,
        "feature_columns": feature_columns() if columns is None else columns,
        "model_name": model_name,
        "prediction_strategy": strategy,
    }
    joblib.dump(artifact, path)
    return path


@contextmanager
def _forecast_client(
    weekly_csv: Path,
    tmp_path: Path,
    *,
    model_path: Path | None,
    run_forecasts: bool = True,
) -> Iterator[TestClient]:
    db_file = tmp_path / "forecast_test.sqlite3"
    run_etl(weekly_csv, db_file, model_path=model_path, run_forecasts=run_forecasts)
    settings = Settings(db_path=db_file, enable_docs=True)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client


def test_forecasts_endpoint_returns_precomputed_codmn_predictions(
    weekly_csv: Path, tmp_path: Path
) -> None:
    stub_path = _write_stub_artifact(tmp_path / "stub_model.joblib")

    with _forecast_client(weekly_csv, tmp_path, model_path=stub_path) as test_client:
        response = test_client.get(f"{API}/forecasts")

    assert response.status_code == 200
    assert "wqi" not in response.text.lower()
    body = response.json()
    assert body["meta"] == {
        "total": 2,
        "indicator": "CODMn",
        "model_name": "StubCODMnRegressor",
        "data_end": "2020-02-03",
        "available": True,
    }

    by_site = {item["site_id"]: item for item in body["data"]}
    assert set(by_site) == {"1", "2"}

    site_1 = by_site["1"]
    assert site_1["site_name"] == "Alpha River Bridge"
    assert site_1["indicator"] == "CODMn"
    assert site_1["last_observation_date"] == "2020-02-03"
    assert site_1["forecast_date"] == "2020-02-10"
    assert site_1["last_value"] == 3.5
    assert site_1["predicted_value"] == 4.2
    assert site_1["predicted_class"] == "III"
    assert site_1["model_name"] == "StubCODMnRegressor"
    assert site_1["created_at"]
    assert site_1["is_stale"] is False
    assert site_1["weeks_behind_dataset"] == 0

    site_2 = by_site["2"]
    assert site_2["site_name"] == "Beta Lake"
    assert site_2["indicator"] == "CODMn"
    assert site_2["last_observation_date"] == "2020-01-13"
    assert site_2["forecast_date"] == "2020-01-20"
    assert site_2["last_value"] == 2.5
    assert site_2["predicted_value"] == 4.2
    assert site_2["predicted_class"] == "III"
    assert site_2["is_stale"] is True
    assert site_2["weeks_behind_dataset"] == 3


def test_forecasts_filters_by_site_id_and_bbox(weekly_csv: Path, tmp_path: Path) -> None:
    stub_path = _write_stub_artifact(tmp_path / "stub_model.joblib")

    with _forecast_client(weekly_csv, tmp_path, model_path=stub_path) as test_client:
        by_site = test_client.get(f"{API}/forecasts", params={"site_id": "1"})
        missing_site = test_client.get(f"{API}/forecasts", params={"site_id": "999"})
        by_bbox = test_client.get(
            f"{API}/forecasts",
            params={"min_lon": 95, "min_lat": 25, "max_lon": 105, "max_lat": 35},
        )
        empty_bbox = test_client.get(
            f"{API}/forecasts",
            params={"min_lon": 10, "min_lat": 10, "max_lon": 20, "max_lat": 20},
        )
        incomplete_bbox = test_client.get(f"{API}/forecasts", params={"min_lon": 95})

    assert by_site.status_code == 200
    assert [item["site_id"] for item in by_site.json()["data"]] == ["1"]
    assert by_site.json()["meta"]["total"] == 1
    assert by_site.json()["meta"]["available"] is True

    assert missing_site.status_code == 200
    assert missing_site.json()["data"] == []
    assert missing_site.json()["meta"]["total"] == 0
    assert missing_site.json()["meta"]["available"] is True
    assert missing_site.json()["meta"]["model_name"] == "StubCODMnRegressor"

    assert by_bbox.status_code == 200
    assert [item["site_id"] for item in by_bbox.json()["data"]] == ["1"]
    assert by_bbox.json()["meta"]["total"] == 1

    assert empty_bbox.status_code == 200
    assert empty_bbox.json()["data"] == []
    assert empty_bbox.json()["meta"]["total"] == 0
    assert empty_bbox.json()["meta"]["available"] is True

    assert incomplete_bbox.status_code == 422
    assert incomplete_bbox.json()["error"]["code"] == "validation_error"


def test_forecasts_indicator_filtering_and_validation(
    weekly_csv: Path, tmp_path: Path
) -> None:
    stub_path = _write_stub_artifact(tmp_path / "stub_model.joblib")

    with _forecast_client(weekly_csv, tmp_path, model_path=stub_path) as test_client:
        nh4n = test_client.get(f"{API}/forecasts", params={"indicator": "NH4N"})
        wqi = test_client.get(f"{API}/forecasts", params={"indicator": "WQI"})

    assert nh4n.status_code == 200
    assert nh4n.json() == {
        "data": [],
        "meta": {
            "total": 0,
            "indicator": "NH4N",
            "model_name": None,
            "data_end": "2020-02-03",
            "available": False,
        },
    }

    assert wqi.status_code == 422
    assert wqi.json()["error"]["code"] == "validation_error"


def test_site_detail_includes_populated_forecast(weekly_csv: Path, tmp_path: Path) -> None:
    stub_path = _write_stub_artifact(tmp_path / "stub_model.joblib")

    with _forecast_client(weekly_csv, tmp_path, model_path=stub_path) as test_client:
        site_1_resp = test_client.get(f"{API}/sites/1")
        site_2_resp = test_client.get(f"{API}/sites/2")

    assert site_1_resp.status_code == 200
    assert "wqi" not in site_1_resp.text.lower()
    f1 = site_1_resp.json()["forecast"]
    assert f1 is not None
    assert f1["site_id"] == "1"
    assert f1["indicator"] == "CODMn"
    assert f1["last_observation_date"] == "2020-02-03"
    assert f1["forecast_date"] == "2020-02-10"
    assert f1["predicted_value"] == 4.2
    assert f1["predicted_class"] == "III"
    assert f1["is_stale"] is False
    assert f1["weeks_behind_dataset"] == 0

    assert site_2_resp.status_code == 200
    f2 = site_2_resp.json()["forecast"]
    assert f2 is not None
    assert f2["site_id"] == "2"
    assert f2["last_observation_date"] == "2020-01-13"
    assert f2["forecast_date"] == "2020-01-20"
    assert f2["is_stale"] is True
    assert f2["weeks_behind_dataset"] == 3


def test_forecasts_clean_skip_when_model_path_missing(
    weekly_csv: Path, tmp_path: Path
) -> None:
    missing_model = tmp_path / "missing.joblib"

    with _forecast_client(weekly_csv, tmp_path, model_path=missing_model) as test_client:
        forecasts_resp = test_client.get(f"{API}/forecasts")
        site_resp = test_client.get(f"{API}/sites/1")

    assert forecasts_resp.status_code == 200
    assert forecasts_resp.json() == {
        "data": [],
        "meta": {
            "total": 0,
            "indicator": "CODMn",
            "model_name": None,
            "data_end": "2020-02-03",
            "available": False,
        },
    }
    assert site_resp.status_code == 200
    assert site_resp.json()["forecast"] is None


def test_etl_skips_forecasts_when_run_forecasts_is_false(
    weekly_csv: Path, tmp_path: Path
) -> None:
    stub_path = _write_stub_artifact(tmp_path / "stub_model.joblib")
    db_file = tmp_path / "no_forecast.sqlite3"

    summary = run_etl(weekly_csv, db_file, model_path=stub_path, run_forecasts=False)

    assert summary["n_forecasts"] == 0
    assert summary["forecast_model"] == ""


def test_compute_forecasts_raises_on_feature_schema_mismatch(
    weekly_csv: Path, tmp_path: Path
) -> None:
    bad_path = _write_stub_artifact(tmp_path / "bad_schema.joblib", columns=["unexpected_col"])

    with pytest.raises(ValueError, match="feature schema"):
        compute_forecasts(weekly_csv, bad_path, {"1", "2"})


def test_forecasts_returns_503_without_database(client_without_db: TestClient) -> None:
    response = client_without_db.get(f"{API}/forecasts")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
