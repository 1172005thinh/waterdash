from __future__ import annotations

API = "/api/v1"


def test_health_is_ok(client):
    response = client.get(f"{API}/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_returns_503_envelope_without_database(client_without_db):
    response = client_without_db.get(f"{API}/health")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_dataset_reports_coverage_and_quality_counts(client):
    body = client.get(f"{API}/dataset").json()

    assert body["data_start"] == "2020-01-06"
    assert body["data_end"] == "2020-02-03"
    assert body["n_sites"] == 2
    assert body["quality_counts"] == {"ok": 21, "suspect": 1, "invalid": 1}
    assert "figshare" in body["citation"]


def test_indicators_expose_gb3838_limits(client):
    body = client.get(f"{API}/indicators").json()

    by_code = {item["code"]: item for item in body["data"]}
    assert set(by_code) == {"CODMn", "NH4N", "DO", "pH"}
    assert by_code["CODMn"]["class_limits"] == {"I": 2, "II": 4, "III": 6, "IV": 10, "V": 15}
    assert by_code["DO"]["comparison"] == "at_least"
    assert by_code["pH"]["allowed_range"] == [6, 9]
    assert "GB 3838-2002" in body["standard"]["name"]


def test_sites_list_marks_active_sites(client):
    body = client.get(f"{API}/sites").json()

    assert body["meta"] == {"total": 2, "page": 1, "per_page": 200}
    active = {site["site_id"]: site["is_active"] for site in body["data"]}
    assert active == {"1": True, "2": False}


def test_sites_bbox_filters_by_map_area(client):
    params = {"min_lon": 95, "min_lat": 25, "max_lon": 105, "max_lat": 35}

    body = client.get(f"{API}/sites", params=params).json()

    assert [site["site_id"] for site in body["data"]] == ["1"]
    assert body["meta"]["total"] == 1


def test_sites_rejects_incomplete_bbox(client):
    response = client.get(f"{API}/sites", params={"min_lon": 95})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_sites_rejects_oversized_page(client):
    response = client.get(f"{API}/sites", params={"per_page": 1000})

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "per_page"


def test_site_detail_includes_latest_week(client):
    body = client.get(f"{API}/sites/1").json()

    assert body["name"] == "Alpha River Bridge"
    assert body["latest"]["date"] == "2020-02-03"
    assert body["latest"]["values"]["DO"] == {
        "value": 0.0,
        "quality_flag": "suspect",
        "is_imputed": False,
        "impute_method": None,
    }


def test_site_detail_unknown_site_returns_404_envelope(client):
    response = client.get(f"{API}/sites/999")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_measurements_fill_short_gap_weeks(client):
    body = client.get(f"{API}/sites/1/measurements").json()

    statuses = [(row["date"], row["status"]) for row in body["data"]]
    assert statuses == [
        ("2020-01-06", "observed"),
        ("2020-01-13", "observed"),
        ("2020-01-20", "imputed"),
        ("2020-01-27", "observed"),
        ("2020-02-03", "observed"),
    ]
    assert body["meta"]["n_weeks"] == 5
    assert body["meta"]["n_missing_weeks"] == 0
    # 01-20 x4 indicators, NH4N on 01-13, pH (invalid) on 01-27
    assert body["meta"]["n_imputed_values"] == 6


def test_measurements_without_imputation_show_missing_weeks(client):
    params = {"include_imputed": "false"}

    body = client.get(f"{API}/sites/1/measurements", params=params).json()

    statuses = {row["date"]: row["status"] for row in body["data"]}
    assert statuses["2020-01-20"] == "missing"
    assert body["meta"]["n_missing_weeks"] == 1
    assert body["meta"]["n_imputed_values"] == 0
    assert body["data"][2]["values"]["CODMn"] == {
        "value": None,
        "quality_flag": "missing",
        "is_imputed": False,
        "impute_method": None,
    }


def test_imputed_values_keep_the_reason_they_were_needed(client):
    rows = {row["date"]: row for row in client.get(f"{API}/sites/1/measurements").json()["data"]}

    assert rows["2020-01-13"]["values"]["NH4N"] == {
        "value": 0.3,
        "quality_flag": "missing",
        "is_imputed": True,
        "impute_method": "linear",
    }
    assert rows["2020-01-20"]["values"]["CODMn"]["value"] == 2.5
    assert rows["2020-01-27"]["values"]["pH"] == {
        "value": 7.6,
        "quality_flag": "invalid",
        "is_imputed": True,
        "impute_method": "linear",
    }


def test_real_values_are_never_replaced(client):
    rows = {row["date"]: row for row in client.get(f"{API}/sites/1/measurements").json()["data"]}

    assert rows["2020-02-03"]["values"]["DO"] == {
        "value": 0.0,
        "quality_flag": "suspect",
        "is_imputed": False,
        "impute_method": None,
    }


def test_imputation_summary(client):
    body = client.get(f"{API}/imputation").json()

    assert body["max_gap_weeks"] == 4
    assert body["methods"] == {"CODMn": "linear", "DO": "linear", "NH4N": "linear", "pH": "linear"}
    assert body["n_imputed_values"] == 6
    assert body["imputed_by_indicator"] == {"CODMn": 1, "DO": 1, "NH4N": 2, "pH": 2}
    assert body["evaluation"] == []  # fixture too small for masked windows


def test_measurements_filter_indicators_and_range(client):
    params = {"indicator": ["CODMn", "DO"], "start": "2020-01-10", "end": "2020-01-31"}

    body = client.get(f"{API}/sites/1/measurements", params=params).json()

    assert [row["date"] for row in body["data"]] == ["2020-01-13", "2020-01-20", "2020-01-27"]
    assert all(set(row["values"]) == {"CODMn", "DO"} for row in body["data"])
    assert body["meta"]["indicators"] == ["CODMn", "DO"]


def test_measurements_range_outside_site_span_is_empty(client):
    params = {"start": "2021-01-01", "end": "2021-12-31"}

    body = client.get(f"{API}/sites/1/measurements", params=params).json()

    assert body["data"] == []
    assert body["meta"]["start"] is None


def test_measurements_rejects_start_after_end(client):
    params = {"start": "2020-02-01", "end": "2020-01-01"}

    response = client.get(f"{API}/sites/1/measurements", params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_measurements_rejects_unknown_indicator(client):
    response = client.get(f"{API}/sites/1/measurements", params={"indicator": "WQI"})

    assert response.status_code == 422


def test_unknown_route_uses_error_envelope(client):
    response = client.get(f"{API}/nope")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_imputation_summary_503_when_not_run(client_without_imputation):
    response = client_without_imputation.get(f"{API}/imputation")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"


def test_measurements_work_without_imputation_tables_filled(client_without_imputation):
    body = client_without_imputation.get(f"{API}/sites/1/measurements").json()

    assert body["meta"]["n_imputed_values"] == 0
    assert body["meta"]["n_missing_weeks"] == 1
