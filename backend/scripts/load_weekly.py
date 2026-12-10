"""ETL: weekly.csv (long form) -> SQLite database used by the API.

Usage (repo root):
    python -m backend.scripts.load_weekly [--csv PATH] [--db PATH]
                                          [--no-impute] [--impute-method METHOD]

Steps: read + validate + clean the CSV, evaluate and run gap filling
(backend/scripts/impute.py), then write everything to a temp database that is
swapped in atomically, so re-running is safe and never duplicates rows.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from backend.app.config import get_settings
from backend.app.db import init_schema
from backend.app.domain.imputation import METHODS
from backend.app.domain.indicators import INDICATORS
from backend.scripts.impute import ImputationResult, run_imputation
from ml.forecasting import (
    DATE_COLUMN,
    DEFAULT_INDICATOR,
    INDICATOR_COLUMN,
    LATITUDE_COLUMN,
    LONGITUDE_COLUMN,
    SITE_COLUMN,
    TARGET_COLUMN,
    WEEKLY_INDICATORS,
    build_forecast_frame,
    feature_columns,
    load_weekly_panel,
    predict_with_strategy,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CSV = PROJECT_ROOT / "data" / "raw" / "weekly.csv"
NAME_COLUMN = "MonitoringLocationDescriptionText"
SOURCE_COLUMN = "SourceProvider"
CSV_DATE_FORMAT = "%d/%m/%Y"  # same format ml.forecasting parses

REQUIRED_COLUMNS = {
    SITE_COLUMN,
    LONGITUDE_COLUMN,
    LATITUDE_COLUMN,
    DATE_COLUMN,
    NAME_COLUMN,
    INDICATOR_COLUMN,
    TARGET_COLUMN,
    SOURCE_COLUMN,
}

if set(WEEKLY_INDICATORS) != set(INDICATORS):
    raise RuntimeError("Backend indicator specs are out of sync with ml.forecasting")


def file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_weekly_csv(path: Path) -> pd.DataFrame:
    """Read and validate the raw CSV; return one cleaned row per site/date/indicator."""
    raw = pd.read_csv(path, encoding="utf-8-sig", dtype=str)
    missing = REQUIRED_COLUMNS.difference(raw.columns)
    if missing:
        raise ValueError(f"Weekly CSV is missing required columns: {', '.join(sorted(missing))}")

    frame = raw.loc[raw[INDICATOR_COLUMN].isin(WEEKLY_INDICATORS)].copy()
    if frame.empty:
        raise ValueError("No rows for the expected indicators: " + ", ".join(WEEKLY_INDICATORS))

    dates = pd.to_datetime(frame[DATE_COLUMN], format=CSV_DATE_FORMAT, errors="coerce")
    if dates.isna().any():
        raise ValueError("Weekly CSV contains invalid or missing dates.")
    if not dates.dt.day_of_week.eq(0).all():
        raise ValueError("Expected weekly observations dated on Mondays.")
    frame["date"] = dates.dt.strftime("%Y-%m-%d")

    values = pd.to_numeric(frame[TARGET_COLUMN], errors="coerce")
    present = frame[TARGET_COLUMN].notna() & frame[TARGET_COLUMN].str.strip().ne("")
    if (present & values.isna()).any():
        raise ValueError("Weekly CSV contains non-numeric water-quality values.")
    frame["raw_value"] = values
    frame = frame.loc[present]  # an empty cell is simply "not measured"

    for column in (LONGITUDE_COLUMN, LATITUDE_COLUMN):
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
        if frame[column].isna().any():
            raise ValueError(f"Weekly CSV contains missing or invalid {column} values.")

    key = [SITE_COLUMN, "date", INDICATOR_COLUMN]
    duplicates = int(frame.duplicated(key).sum())
    if duplicates:
        raise ValueError(f"Weekly CSV contains {duplicates} duplicate site/date/indicator rows.")
    if frame.groupby(SITE_COLUMN)[[LONGITUDE_COLUMN, LATITUDE_COLUMN]].nunique().gt(1).any().any():
        raise ValueError("A monitoring site has inconsistent coordinates.")

    flags = [
        INDICATORS[indicator].quality_flag(value)
        for indicator, value in zip(frame[INDICATOR_COLUMN], frame["raw_value"], strict=True)
    ]
    frame["quality_flag"] = flags
    frame["value"] = frame["raw_value"].where(frame["quality_flag"].ne("invalid"))
    return frame.rename(columns={SITE_COLUMN: "site_id", INDICATOR_COLUMN: "indicator"})


def build_sites(frame: pd.DataFrame) -> pd.DataFrame:
    grouped = frame.groupby("site_id")
    sites = grouped.agg(
        name=(NAME_COLUMN, "first"),
        longitude=(LONGITUDE_COLUMN, "first"),
        latitude=(LATITUDE_COLUMN, "first"),
        source=(SOURCE_COLUMN, "first"),
        first_date=("date", "min"),
        last_date=("date", "max"),
        n_weeks=("date", "nunique"),
    )
    return sites.reset_index()


def _nullable(value: Any) -> Any:
    return None if pd.isna(value) else value


def compute_forecasts(
    csv_path: Path, model_path: Path, valid_site_ids: set[str]
) -> tuple[list[tuple], str]:
    """Compute one-week-ahead forecasts from a trained joblib artifact."""
    artifact: dict[str, Any] = joblib.load(model_path)
    expected_columns = artifact.get("feature_columns")
    if expected_columns != feature_columns():
        raise ValueError(
            "Model feature schema does not match this version of the forecasting code."
        )

    indicator = str(artifact.get("indicator") or DEFAULT_INDICATOR)
    model_name = str(artifact.get("model_name") or type(artifact["model"]).__name__)

    panel, sites = load_weekly_panel(csv_path)
    forecast_frame = build_forecast_frame(panel, sites, indicator)
    predictions = predict_with_strategy(
        artifact["model"],
        artifact.get("fallback_model"),
        artifact.get("prediction_strategy") or "direct",
        forecast_frame[expected_columns],
        indicator,
    )

    created_at = datetime.now(UTC).isoformat(timespec="seconds")
    rows: list[tuple] = []
    for row_site_id, source_date, forecast_date, last_target_value, predicted in zip(
        forecast_frame["site_id"],
        forecast_frame["source_date"],
        forecast_frame["forecast_date"],
        forecast_frame["last_target_value"],
        predictions,
        strict=True,
    ):
        site_id = str(row_site_id)
        if site_id not in valid_site_ids:
            continue
        last_value = _nullable(last_target_value)
        rows.append(
            (
                site_id,
                indicator,
                pd.Timestamp(source_date).strftime("%Y-%m-%d"),
                pd.Timestamp(forecast_date).strftime("%Y-%m-%d"),
                float(last_value) if last_value is not None else None,
                float(predicted),
                model_name,
                created_at,
            )
        )
    return rows, model_name


def write_database(
    frame: pd.DataFrame,
    sites: pd.DataFrame,
    meta: dict,
    db_path: Path,
    imputation: ImputationResult | None = None,
    forecasts: Sequence[tuple] | None = None,
) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_name(db_path.name + ".tmp")
    tmp_path.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp_path)
    try:
        init_schema(conn)
        conn.executemany(
            "INSERT INTO sites (site_id, name, longitude, latitude, source, first_date, "
            "last_date, n_weeks) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    r.site_id,
                    r.name,
                    float(r.longitude),
                    float(r.latitude),
                    r.source,
                    r.first_date,
                    r.last_date,
                    int(r.n_weeks),
                )
                for r in sites.itertuples(index=False)
            ],
        )
        conn.executemany(
            "INSERT INTO measurements (site_id, date, indicator, value, raw_value, quality_flag) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    r.site_id,
                    r.date,
                    r.indicator,
                    _nullable(r.value),
                    float(r.raw_value),
                    r.quality_flag,
                )
                for r in frame[
                    ["site_id", "date", "indicator", "value", "raw_value", "quality_flag"]
                ].itertuples(index=False)
            ],
        )
        if imputation is not None:
            _write_imputation(conn, imputation)
        if forecasts:
            conn.executemany(
                "INSERT INTO forecasts (site_id, indicator, last_observation_date, "
                "forecast_date, last_value, predicted_value, model_name, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                forecasts,
            )
        conn.executemany(
            "INSERT INTO dataset_meta (key, value) VALUES (?, ?)",
            [(key, str(value)) for key, value in meta.items()],
        )
        conn.commit()
    finally:
        conn.close()
    # Atomic swap; on Windows this fails only while a request holds the old file open.
    os.replace(tmp_path, db_path)


def _write_imputation(conn: sqlite3.Connection, result: ImputationResult) -> None:
    conn.executemany(
        "INSERT INTO imputed_values (site_id, date, indicator, value, method, gap_weeks) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        result.imputed.itertuples(index=False, name=None),
    )
    conn.executemany(
        "INSERT INTO imputation_eval (indicator, method, gap_weeks, n, mae, rmse, nmae) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (r.indicator, r.method, r.gap_weeks, r.n, r.mae, r.rmse, r.nmae)
            for r in result.evaluation
        ],
    )


def run_etl(
    csv_path: Path,
    db_path: Path,
    impute: bool = True,
    method: str | None = None,
    model_path: Path | None = None,
    run_forecasts: bool = True,
) -> dict:
    frame = read_weekly_csv(csv_path)
    sites = build_sites(frame)
    imputation = run_imputation(frame, method) if impute else None
    valid_site_ids = set(sites["site_id"])
    forecast_rows: list[tuple] = []
    forecast_model = ""
    if run_forecasts and model_path is not None and model_path.is_file():
        forecast_rows, forecast_model = compute_forecasts(csv_path, model_path, valid_site_ids)
    counts = frame["quality_flag"].value_counts()
    meta = {
        "file_name": csv_path.name,
        "file_md5": file_md5(csv_path),
        "loaded_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "source_provider": "; ".join(sorted(frame[SOURCE_COLUMN].dropna().unique())),
        "data_start": frame["date"].min(),
        "data_end": frame["date"].max(),
        "n_sites": len(sites),
        "n_measurements": len(frame),
        "n_ok": int(counts.get("ok", 0)),
        "n_suspect": int(counts.get("suspect", 0)),
        "n_invalid": int(counts.get("invalid", 0)),
        "n_forecasts": len(forecast_rows),
        "forecast_model": forecast_model,
    }
    if imputation is not None:
        meta |= {
            "impute_max_gap_weeks": imputation.max_gap_weeks,
            "impute_methods": json.dumps(imputation.methods, sort_keys=True),
            "n_imputed": len(imputation.imputed),
        }
    write_database(frame, sites, meta, db_path, imputation, forecast_rows)
    by_indicator = (
        frame.groupby(["indicator", "quality_flag"]).size().unstack(fill_value=0).to_dict("index")
    )
    summary = {**meta, "db_path": str(db_path), "flags_by_indicator": by_indicator}
    if imputation is not None:
        summary["imputed_by_indicator"] = (
            imputation.imputed.groupby("indicator").size().to_dict()
            if not imputation.imputed.empty
            else {}
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Load weekly.csv into the API SQLite database.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--db", type=Path, default=None, help="Default: WATERDASH_DB_PATH")
    parser.add_argument("--no-impute", action="store_true", help="Skip gap filling.")
    parser.add_argument(
        "--impute-method",
        choices=METHODS,
        default=None,
        help="Force one method for all indicators (default: best per indicator by evaluation).",
    )
    parser.add_argument("--model", type=Path, default=None, help="Default: WATERDASH_MODEL_PATH")
    parser.add_argument("--no-forecast", action="store_true", help="Skip precomputing forecasts.")
    args = parser.parse_args()
    if not args.csv.is_file():
        parser.error(f"{args.csv} not found; run `python -m backend.scripts.download_data` first.")
    settings = get_settings()
    db_path = args.db or settings.db_path
    model_path = args.model or settings.model_path
    summary = run_etl(
        args.csv,
        db_path,
        impute=not args.no_impute,
        method=args.impute_method,
        model_path=model_path,
        run_forecasts=not args.no_forecast,
    )
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
