"""Tests for B5: per-site weekly measurements CSV export endpoint."""

from __future__ import annotations

import csv
import io

from fastapi.testclient import TestClient

API = "/api/v1"


def _parse_csv_response(text: str) -> tuple[list[str], list[str], list[dict[str, str]]]:
    lines = text.splitlines()
    comments = [line for line in lines if line.startswith("#")]
    csv_lines = [line for line in lines if not line.startswith("#")]
    reader = csv.DictReader(io.StringIO("\n".join(csv_lines)))
    assert reader.fieldnames is not None
    return comments, list(reader.fieldnames), list(reader)


def test_csv_export_includes_citation_headers_classes_and_flags(client: TestClient) -> None:
    response = client.get(f"{API}/sites/1/measurements.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert (
        response.headers["content-disposition"] == 'attachment; filename="site-1-measurements.csv"'
    )

    comments, fieldnames, rows = _parse_csv_response(response.text)

    assert len(comments) == 3
    assert comments[0].startswith("# Citation:")
    assert "figshare" in comments[0]
    assert comments[1].startswith("# License:")
    assert comments[2] == "# Site: 1 (Alpha River Bridge)"

    assert fieldnames == [
        "date",
        "status",
        "class",
        "deciding_indicator",
        "class_estimated",
        "indicator",
        "value",
        "quality_flag",
        "is_imputed",
        "impute_method",
    ]
    assert len(rows) == 20  # 5 weeks x 4 indicators

    imputed_rows = [row for row in rows if row["is_imputed"] == "true"]
    assert len(imputed_rows) == 6
    assert all(row["impute_method"] == "linear" for row in imputed_rows)

    by_key = {(row["date"], row["indicator"]): row for row in rows}
    suspect_do = by_key[("2020-02-03", "DO")]
    assert suspect_do["status"] == "observed"
    assert suspect_do["value"] == "0.0"
    assert suspect_do["quality_flag"] == "suspect"
    assert suspect_do["is_imputed"] == "false"
    assert suspect_do["class"] == "worse_than_V"
    assert suspect_do["deciding_indicator"] == "DO"
    assert suspect_do["class_estimated"] == "false"

    imputed_gap_codmn = by_key[("2020-01-20", "CODMn")]
    assert imputed_gap_codmn["status"] == "imputed"
    assert imputed_gap_codmn["class"] == "II"
    assert imputed_gap_codmn["deciding_indicator"] == "CODMn"
    assert imputed_gap_codmn["class_estimated"] == "true"
    assert imputed_gap_codmn["value"] == "2.5"
    assert imputed_gap_codmn["quality_flag"] == "missing"


def test_csv_export_filters_indicators_and_date_range(client: TestClient) -> None:
    params = {"indicator": ["CODMn", "DO"], "start": "2020-01-10", "end": "2020-01-31"}

    response = client.get(f"{API}/sites/1/measurements.csv", params=params)

    assert response.status_code == 200
    _, _, rows = _parse_csv_response(response.text)
    assert len(rows) == 6  # 3 weeks x 2 indicators
    assert {row["date"] for row in rows} == {"2020-01-13", "2020-01-20", "2020-01-27"}
    assert {row["indicator"] for row in rows} == {"CODMn", "DO"}


def test_csv_export_without_imputation_leaves_missing_weeks_empty(client: TestClient) -> None:
    response = client.get(
        f"{API}/sites/1/measurements.csv",
        params={"include_imputed": "false"},
    )

    assert response.status_code == 200
    _, _, rows = _parse_csv_response(response.text)
    assert not any(row["is_imputed"] == "true" for row in rows)

    missing_week_rows = [row for row in rows if row["date"] == "2020-01-20"]
    assert len(missing_week_rows) == 4
    for row in missing_week_rows:
        assert row["status"] == "missing"
        assert row["class"] == ""
        assert row["deciding_indicator"] == ""
        assert row["class_estimated"] == "false"
        assert row["value"] == ""
        assert row["quality_flag"] == "missing"
        assert row["is_imputed"] == "false"
        assert row["impute_method"] == ""

    invalid_ph = next(
        row for row in rows if row["date"] == "2020-01-27" and row["indicator"] == "pH"
    )
    assert invalid_ph["value"] == ""
    assert invalid_ph["quality_flag"] == "invalid"
    assert invalid_ph["is_imputed"] == "false"


def test_csv_export_unknown_site_returns_404_json_envelope(client: TestClient) -> None:
    response = client.get(f"{API}/sites/999/measurements.csv")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "not_found"


def test_csv_export_rejects_start_after_end_with_422_envelope(client: TestClient) -> None:
    response = client.get(
        f"{API}/sites/1/measurements.csv",
        params={"start": "2020-02-01", "end": "2020-01-01"},
    )

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "validation_error"


def test_csv_export_rejects_unknown_indicator_with_422(client: TestClient) -> None:
    response = client.get(
        f"{API}/sites/1/measurements.csv",
        params={"indicator": "WQI"},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_csv_export_returns_503_without_database(client_without_db: TestClient) -> None:
    response = client_without_db.get(f"{API}/sites/1/measurements.csv")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
