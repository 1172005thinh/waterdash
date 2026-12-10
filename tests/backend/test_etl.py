from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sample_data import HEADER, build_rows, write_csv

from backend.app.domain.indicators import INDICATORS
from backend.scripts.load_weekly import run_etl


def _query(db: Path, sql: str, params: tuple = ()) -> list[tuple]:
    with sqlite3.connect(db) as conn:
        return conn.execute(sql, params).fetchall()


def test_etl_stores_iso_dates_and_all_rows(weekly_csv, tmp_path):
    db = tmp_path / "out.sqlite3"

    summary = run_etl(weekly_csv, db)

    assert summary["n_measurements"] == len(build_rows())
    assert summary["data_start"] == "2020-01-06"
    assert summary["data_end"] == "2020-02-03"
    dates = {row[0] for row in _query(db, "SELECT DISTINCT date FROM measurements")}
    assert dates == {"2020-01-06", "2020-01-13", "2020-01-27", "2020-02-03"}


def test_etl_nulls_invalid_values_but_keeps_raw_value(db_path):
    rows = _query(
        db_path,
        "SELECT value, raw_value, quality_flag FROM measurements "
        "WHERE site_id = '1' AND date = '2020-01-27' AND indicator = 'pH'",
    )

    assert rows == [(None, 0.0, "invalid")]


def test_etl_keeps_suspect_values_with_flag(db_path):
    rows = _query(
        db_path,
        "SELECT value, quality_flag FROM measurements "
        "WHERE site_id = '1' AND date = '2020-02-03' AND indicator = 'DO'",
    )

    assert rows == [(0.0, "suspect")]


def test_etl_builds_site_summary(db_path):
    rows = _query(
        db_path,
        "SELECT site_id, name, first_date, last_date, n_weeks FROM sites ORDER BY site_id",
    )

    assert rows == [
        ("1", "Alpha River Bridge", "2020-01-06", "2020-02-03", 4),
        ("2", "Beta Lake", "2020-01-06", "2020-01-13", 2),
    ]


def test_etl_is_idempotent(weekly_csv, tmp_path):
    db = tmp_path / "out.sqlite3"

    run_etl(weekly_csv, db)
    run_etl(weekly_csv, db)

    assert _query(db, "SELECT COUNT(*) FROM measurements") == [(len(build_rows()),)]
    assert _query(db, "SELECT COUNT(*) FROM imputed_values") == [(6,)]
    assert not (tmp_path / "out.sqlite3.tmp").exists()


def test_etl_stores_imputed_values_apart_from_real_data(db_path):
    imputed = _query(
        db_path,
        "SELECT date, indicator, value, method, gap_weeks FROM imputed_values "
        "WHERE site_id = '1' ORDER BY date, indicator",
    )

    assert imputed == [
        ("2020-01-13", "NH4N", 0.3, "linear", 2),
        ("2020-01-20", "CODMn", 2.5, "linear", 1),
        ("2020-01-20", "DO", 8.1, "linear", 1),
        ("2020-01-20", "NH4N", 0.3, "linear", 2),
        ("2020-01-20", "pH", 7.6, "linear", 2),
        ("2020-01-27", "pH", 7.6, "linear", 2),
    ]
    # the invalid pH row itself is untouched
    assert _query(
        db_path,
        "SELECT value, quality_flag FROM measurements "
        "WHERE site_id = '1' AND date = '2020-01-27' AND indicator = 'pH'",
    ) == [(None, "invalid")]


def test_etl_can_skip_imputation(weekly_csv, tmp_path):
    db = tmp_path / "out.sqlite3"

    summary = run_etl(weekly_csv, db, impute=False)

    assert "n_imputed" not in summary
    assert _query(db, "SELECT COUNT(*) FROM imputed_values") == [(0,)]


def test_etl_rejects_unknown_impute_method(weekly_csv, tmp_path):
    with pytest.raises(ValueError, match="Unknown imputation method"):
        run_etl(weekly_csv, tmp_path / "out.sqlite3", method="spline")


def test_etl_rejects_missing_columns(tmp_path):
    header = [c for c in HEADER if c != "SourceProvider"]
    rows = [row[:-1] for row in build_rows()]
    csv_path = write_csv(tmp_path / "bad.csv", rows, header)

    with pytest.raises(ValueError, match="SourceProvider"):
        run_etl(csv_path, tmp_path / "out.sqlite3")


def test_etl_rejects_duplicate_keys(tmp_path):
    rows = build_rows()
    csv_path = write_csv(tmp_path / "dup.csv", [*rows, rows[0]])

    with pytest.raises(ValueError, match="duplicate"):
        run_etl(csv_path, tmp_path / "out.sqlite3")


def test_etl_rejects_non_monday_dates(tmp_path):
    rows = build_rows()
    rows[0][5] = "7/1/2020"  # Tuesday
    csv_path = write_csv(tmp_path / "tuesday.csv", rows)

    with pytest.raises(ValueError, match="Mondays"):
        run_etl(csv_path, tmp_path / "out.sqlite3")


@pytest.mark.parametrize(
    ("indicator", "value", "expected"),
    [
        ("pH", 7.5, "ok"),
        ("pH", 4.5, "suspect"),
        ("pH", 0.0, "invalid"),
        ("DO", 0.0, "suspect"),
        ("DO", 93.2, "invalid"),
        ("CODMn", 60.0, "suspect"),
        ("CODMn", -1.0, "invalid"),
        ("NH4N", 0.0, "ok"),
        ("NH4N", 1000.0, "invalid"),
    ],
)
def test_quality_flag_rules(indicator, value, expected):
    assert INDICATORS[indicator].quality_flag(value) == expected
