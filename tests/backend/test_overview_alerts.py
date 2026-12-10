from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient
from sample_data import SOURCE, write_csv

from backend.app.config import Settings, get_settings
from backend.app.main import create_app
from backend.scripts.load_weekly import run_etl

API = "/api/v1"


def _make_rows(
    site_id: str,
    lon: str,
    lat: str,
    name: str,
    day: str,
    values: dict[str, str],
) -> list[list[str]]:
    return [
        [
            site_id,
            lon,
            lat,
            "2020",
            "1",
            day,
            name,
            ind,
            val,
            "pH" if ind == "pH" else "mg/l",
            SOURCE,
        ]
        for ind, val in values.items()
    ]


@contextmanager
def _client_from_rows(tmp_path: Path, rows: list[list[str]]) -> Iterator[TestClient]:
    csv_path = write_csv(tmp_path / "custom_weekly.csv", rows)
    db_file = tmp_path / "custom.sqlite3"
    run_etl(csv_path, db_file)
    settings = Settings(db_path=db_file, enable_docs=True)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# B1: GB 3838-2002 classes on /sites, /sites/{site_id}, /sites/{site_id}/measurements
# ---------------------------------------------------------------------------


def test_sites_list_includes_latest_class_fields(client):
    response = client.get(f"{API}/sites")

    assert response.status_code == 200
    by_id = {site["site_id"]: site for site in response.json()["data"]}
    assert by_id["1"]["latest_class"] == "worse_than_V"
    assert by_id["1"]["latest_deciding_indicator"] == "DO"
    assert by_id["1"]["latest_class_estimated"] is False
    assert by_id["2"]["latest_class"] == "II"
    assert by_id["2"]["latest_deciding_indicator"] == "CODMn"
    assert by_id["2"]["latest_class_estimated"] is False


def test_site_detail_includes_latest_class_fields(client):
    response = client.get(f"{API}/sites/1")

    assert response.status_code == 200
    body = response.json()
    assert body["latest_class"] == "worse_than_V"
    assert body["latest_deciding_indicator"] == "DO"
    assert body["latest_class_estimated"] is False
    assert body["latest"]["class"] == "worse_than_V"
    assert body["latest"]["deciding_indicator"] == "DO"
    assert body["latest"]["class_estimated"] is False


def test_measurements_include_gb3838_classes_with_imputation(client):
    response = client.get(f"{API}/sites/1/measurements", params={"include_imputed": "true"})

    assert response.status_code == 200
    rows = {row["date"]: row for row in response.json()["data"]}
    assert (
        rows["2020-01-06"]["class"],
        rows["2020-01-06"]["deciding_indicator"],
        rows["2020-01-06"]["class_estimated"],
    ) == ("II", "CODMn", False)
    assert (
        rows["2020-01-13"]["class"],
        rows["2020-01-13"]["deciding_indicator"],
        rows["2020-01-13"]["class_estimated"],
    ) == ("II", "CODMn", True)
    assert (
        rows["2020-01-20"]["class"],
        rows["2020-01-20"]["deciding_indicator"],
        rows["2020-01-20"]["class_estimated"],
    ) == ("II", "CODMn", True)
    assert (
        rows["2020-01-27"]["class"],
        rows["2020-01-27"]["deciding_indicator"],
        rows["2020-01-27"]["class_estimated"],
    ) == ("II", "CODMn", True)
    assert (
        rows["2020-02-03"]["class"],
        rows["2020-02-03"]["deciding_indicator"],
        rows["2020-02-03"]["class_estimated"],
    ) == ("worse_than_V", "DO", False)


def test_measurements_classes_without_imputation(client):
    response = client.get(f"{API}/sites/1/measurements", params={"include_imputed": "false"})

    assert response.status_code == 200
    rows = {row["date"]: row for row in response.json()["data"]}
    assert (
        rows["2020-01-13"]["class"],
        rows["2020-01-13"]["deciding_indicator"],
        rows["2020-01-13"]["class_estimated"],
    ) == ("II", "CODMn", False)
    assert (
        rows["2020-01-20"]["class"],
        rows["2020-01-20"]["deciding_indicator"],
        rows["2020-01-20"]["class_estimated"],
    ) == (None, None, False)
    assert (
        rows["2020-01-27"]["class"],
        rows["2020-01-27"]["deciding_indicator"],
        rows["2020-01-27"]["class_estimated"],
    ) == ("II", "CODMn", False)


# ---------------------------------------------------------------------------
# B2: /api/v1/overview
# ---------------------------------------------------------------------------


def test_overview_full_dataset(client):
    response = client.get(f"{API}/overview")

    assert response.status_code == 200
    body = response.json()
    assert body["as_of"] == "2020-02-03"
    assert body["total_sites"] == 2
    assert body["active_sites"] == 1
    assert body["inactive_sites"] == 1
    assert body["class_counts"] == {
        "I": 0,
        "II": 0,
        "III": 0,
        "IV": 0,
        "V": 0,
        "worse_than_V": 1,
        "unknown": 0,
    }
    assert body["all_sites_class_counts"] == {
        "I": 0,
        "II": 1,
        "III": 0,
        "IV": 0,
        "V": 0,
        "worse_than_V": 1,
        "unknown": 0,
    }
    assert body["pct_class_iii_or_better"] == 0.0


def test_overview_bbox_with_only_inactive_site(client):
    params = {"min_lon": 115, "min_lat": 35, "max_lon": 125, "max_lat": 45}

    response = client.get(f"{API}/overview", params=params)

    assert response.status_code == 200
    body = response.json()
    assert body["as_of"] == "2020-02-03"
    assert body["total_sites"] == 1
    assert body["active_sites"] == 0
    assert body["inactive_sites"] == 1
    assert body["class_counts"] == {
        "I": 0,
        "II": 0,
        "III": 0,
        "IV": 0,
        "V": 0,
        "worse_than_V": 0,
        "unknown": 0,
    }
    assert body["all_sites_class_counts"]["II"] == 1
    assert body["pct_class_iii_or_better"] is None


def test_overview_empty_bbox_returns_zeros(client):
    params = {"min_lon": 10, "min_lat": 10, "max_lon": 20, "max_lat": 20}

    response = client.get(f"{API}/overview", params=params)

    assert response.status_code == 200
    body = response.json()
    assert body["total_sites"] == 0
    assert body["active_sites"] == 0
    assert body["inactive_sites"] == 0
    assert all(count == 0 for count in body["class_counts"].values())
    assert all(count == 0 for count in body["all_sites_class_counts"].values())
    assert body["pct_class_iii_or_better"] is None


def test_overview_rejects_incomplete_bbox(client):
    response = client.get(f"{API}/overview", params={"min_lon": 95})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_overview_returns_503_without_database(client_without_db):
    response = client_without_db.get(f"{API}/overview")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


# ---------------------------------------------------------------------------
# B3: /api/v1/alerts
# ---------------------------------------------------------------------------


def test_alerts_flags_deteriorated_site_and_excludes_steady_good_site(client):
    response = client.get(f"{API}/alerts")

    assert response.status_code == 200
    body = response.json()
    assert body["meta"] == {
        "total": 1,
        "critical": 1,
        "warning": 0,
        "as_of": "2020-02-03",
    }
    assert len(body["data"]) == 1
    alert = body["data"][0]
    assert alert["site_id"] == "1"
    assert alert["site_name"] == "Alpha River Bridge"
    assert alert["date"] == "2020-02-03"
    assert alert["class"] == "worse_than_V"
    assert alert["deciding_indicator"] == "DO"
    assert alert["class_estimated"] is False
    assert alert["previous_date"] == "2020-01-27"
    assert alert["previous_class"] == "II"
    assert set(alert["reasons"]) == {"worse_than_iii", "class_drop"}
    assert alert["severity"] == "critical"
    assert alert["is_active"] is True


def test_alerts_bbox_around_healthy_site_is_empty(client):
    params = {"min_lon": 115, "min_lat": 35, "max_lon": 125, "max_lat": 45}

    response = client.get(f"{API}/alerts", params=params)

    assert response.status_code == 200
    body = response.json()
    assert body["data"] == []
    assert body["meta"]["total"] == 0
    assert body["meta"]["critical"] == 0
    assert body["meta"]["warning"] == 0


def test_alerts_rejects_incomplete_bbox(client):
    response = client.get(f"{API}/alerts", params={"min_lon": 95})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_alerts_rejects_invalid_limit(client):
    response = client.get(f"{API}/alerts", params={"limit": 0})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_alerts_returns_503_without_database(client_without_db):
    response = client_without_db.get(f"{API}/alerts")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_alerts_distinguishes_reasons_sorts_and_limits_results(tmp_path: Path):
    base = {"CODMn": "1.5", "NH4N": "0.1", "DO": "8.0", "pH": "7.0"}  # Class I
    rows = [
        # Site 1 (active): I -> III => class_drop ONLY, warning
        *_make_rows("1", "100.0", "30.0", "Drop Only", "6/1/2020", base),
        *_make_rows("1", "100.0", "30.0", "Drop Only", "13/1/2020", {**base, "CODMn": "5.0"}),
        # Site 2 (active): IV -> IV => worse_than_iii ONLY, warning
        *_make_rows("2", "101.0", "30.0", "Poor Only", "6/1/2020", {**base, "CODMn": "8.0"}),
        *_make_rows("2", "101.0", "30.0", "Poor Only", "13/1/2020", {**base, "CODMn": "8.0"}),
        # Site 3 (inactive): II -> V => critical, inactive
        *_make_rows(
            "3", "102.0", "30.0", "Inactive Critical", "30/12/2019", {**base, "CODMn": "3.0"}
        ),
        *_make_rows(
            "3", "102.0", "30.0", "Inactive Critical", "6/1/2020", {**base, "CODMn": "12.0"}
        ),
        # Site 4 (active): III -> V => critical, active
        *_make_rows("4", "103.0", "30.0", "Active Critical", "6/1/2020", {**base, "CODMn": "5.0"}),
        *_make_rows(
            "4", "103.0", "30.0", "Active Critical", "13/1/2020", {**base, "CODMn": "12.0"}
        ),
        # Site 5 (active): II -> II => healthy steady site, excluded from alerts
        *_make_rows("5", "104.0", "30.0", "Healthy Steady", "6/1/2020", {**base, "CODMn": "3.0"}),
        *_make_rows("5", "104.0", "30.0", "Healthy Steady", "13/1/2020", {**base, "CODMn": "3.0"}),
    ]

    with _client_from_rows(tmp_path, rows) as custom_client:
        full_response = custom_client.get(f"{API}/alerts")
        limited_response = custom_client.get(f"{API}/alerts", params={"limit": 2})
        overview_response = custom_client.get(f"{API}/overview")

    assert full_response.status_code == 200
    full_body = full_response.json()
    assert full_body["meta"] == {
        "total": 4,
        "critical": 2,
        "warning": 2,
        "as_of": "2020-01-13",
    }
    assert [item["site_id"] for item in full_body["data"]] == ["4", "3", "2", "1"]

    by_id = {item["site_id"]: item for item in full_body["data"]}
    assert by_id["1"]["reasons"] == ["class_drop"]
    assert by_id["1"]["severity"] == "warning"
    assert by_id["1"]["previous_class"] == "I"
    assert by_id["1"]["class"] == "III"
    assert by_id["1"]["is_active"] is True

    assert by_id["2"]["reasons"] == ["worse_than_iii"]
    assert by_id["2"]["severity"] == "warning"
    assert by_id["2"]["previous_class"] == "IV"
    assert by_id["2"]["class"] == "IV"
    assert by_id["2"]["is_active"] is True

    assert by_id["3"]["severity"] == "critical"
    assert by_id["3"]["is_active"] is False
    assert by_id["4"]["severity"] == "critical"
    assert by_id["4"]["is_active"] is True

    assert limited_response.status_code == 200
    limited_body = limited_response.json()
    assert [item["site_id"] for item in limited_body["data"]] == ["4", "3"]
    assert limited_body["meta"]["total"] == 4

    assert overview_response.status_code == 200
    assert overview_response.json()["pct_class_iii_or_better"] == 50.0
