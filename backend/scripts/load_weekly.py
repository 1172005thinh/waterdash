"""ETL: weekly.csv (long form) -> PostgreSQL / SQLAlchemy DB + Apache Parquet Data Lake.

Usage (repo root):
    python -m backend.scripts.load_weekly [--csv PATH] [--database-url URL | --db PATH]
                                          [--parquet-dir DIR] [--no-parquet]
                                          [--no-impute] [--impute-method METHOD]

Steps: read + validate + clean the CSV, evaluate and run gap filling
(backend/scripts/impute.py), write everything in an atomic transaction to the
configured SQLAlchemy database (PostgreSQL in production/Docker), and export
Hive-partitioned Snappy Parquet files for Big Data / AWS Athena analytics.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sqlalchemy import delete, insert

from backend.app.config import get_settings
from backend.app.db import (
    DEFAULT_DATASET_ID,
    build_engine,
    dataset_meta_table,
    datasets_table,
    forecasts_table,
    imputation_eval_table,
    imputed_values_table,
    init_schema,
    measurements_table,
    sites_table,
)
from backend.app.domain import dataset as provenance
from backend.app.domain.imputation import METHODS
from backend.app.domain.indicators import INDICATOR_CODES, INDICATORS
from backend.app.domain.parquet_store import write_dataset_parquet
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

_INSERT_CHUNK = 5000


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
    return None if pd.isna(value) else float(value)


def compute_forecasts(
    csv_path: Path, model_path: Path, valid_site_ids: set[str]
) -> tuple[list[dict[str, Any]], str]:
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
    rows: list[dict[str, Any]] = []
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
            {
                "site_id": site_id,
                "indicator": indicator,
                "last_observation_date": pd.Timestamp(source_date).strftime("%Y-%m-%d"),
                "forecast_date": pd.Timestamp(forecast_date).strftime("%Y-%m-%d"),
                "last_value": last_value,
                "predicted_value": float(predicted),
                "model_name": model_name,
                "created_at": created_at,
            }
        )
    return rows, model_name


def _normalize_target_url(target: Path | str) -> str:
    if isinstance(target, Path):
        target.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{target.resolve().as_posix()}"
    raw = target.strip()
    if raw.startswith("postgres://"):
        return "postgresql+psycopg://" + raw[len("postgres://") :]
    if raw.startswith("postgresql://"):
        return "postgresql+psycopg://" + raw[len("postgresql://") :]
    if "://" not in raw:
        p = Path(raw)
        p.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{p.resolve().as_posix()}"
    return raw


def _chunked_insert(conn, table, rows: list[dict[str, Any]]) -> None:
    for start in range(0, len(rows), _INSERT_CHUNK):
        conn.execute(insert(table), rows[start : start + _INSERT_CHUNK])


def write_database(
    frame: pd.DataFrame,
    sites: pd.DataFrame,
    meta: dict[str, Any],
    db_target: Path | str,
    imputation: ImputationResult | None = None,
    forecasts: Sequence[dict[str, Any]] | None = None,
    dataset_id: str = DEFAULT_DATASET_ID,
    parquet_path: str = "",
) -> None:
    """Replace one dataset atomically inside a single SQLAlchemy transaction."""
    url = _normalize_target_url(db_target)
    engine = build_engine(url)
    try:
        init_schema(engine)
        with engine.begin() as conn:
            for tbl in (
                forecasts_table,
                imputed_values_table,
                imputation_eval_table,
                measurements_table,
                sites_table,
                dataset_meta_table,
                datasets_table,
            ):
                conn.execute(delete(tbl).where(tbl.c.dataset_id == dataset_id))

            conn.execute(
                insert(datasets_table),
                {
                    "dataset_id": dataset_id,
                    "name": provenance.DATASET_TITLE,
                    "description": "Weekly CNEMC river & lake monitoring data (China, 2007–2018).",
                    "source": str(meta["source_provider"]),
                    "citation": provenance.DATASET_CITATION,
                    "license_note": provenance.DATASET_LICENSE_NOTE,
                    "default_standard": "gb3838",
                    "cadence": "weekly",
                    "data_start": str(meta["data_start"]),
                    "data_end": str(meta["data_end"]),
                    "indicators_json": json.dumps(list(INDICATOR_CODES)),
                    "cleaning_rules_json": json.dumps(
                        {
                            code: {
                                "invalid_min": spec.invalid_min,
                                "invalid_max": spec.invalid_max,
                                "suspect_min": spec.suspect_min,
                                "suspect_max": spec.suspect_max,
                                "zero_is_suspect": spec.zero_is_suspect,
                            }
                            for code, spec in INDICATORS.items()
                        }
                    ),
                    "parquet_path": parquet_path,
                    "n_sites": int(meta["n_sites"]),
                    "n_measurements": int(meta["n_measurements"]),
                    "n_ok": int(meta["n_ok"]),
                    "n_suspect": int(meta["n_suspect"]),
                    "n_invalid": int(meta["n_invalid"]),
                    "file_md5": str(meta["file_md5"]),
                    "loaded_at": str(meta["loaded_at"]),
                },
            )

            site_rows = [
                {
                    "dataset_id": dataset_id,
                    "site_id": str(r.site_id),
                    "name": str(r.name),
                    "longitude": float(r.longitude),
                    "latitude": float(r.latitude),
                    "source": str(r.source),
                    "first_date": str(r.first_date),
                    "last_date": str(r.last_date),
                    "n_weeks": int(r.n_weeks),
                }
                for r in sites.itertuples(index=False)
            ]
            if site_rows:
                _chunked_insert(conn, sites_table, site_rows)

            meas_rows = [
                {
                    "dataset_id": dataset_id,
                    "site_id": str(r.site_id),
                    "date": str(r.date),
                    "indicator": str(r.indicator),
                    "value": _nullable(r.value),
                    "raw_value": float(r.raw_value),
                    "quality_flag": str(r.quality_flag),
                }
                for r in frame[
                    ["site_id", "date", "indicator", "value", "raw_value", "quality_flag"]
                ].itertuples(index=False)
            ]
            if meas_rows:
                _chunked_insert(conn, measurements_table, meas_rows)

            if imputation is not None:
                imp_rows = [
                    {
                        "dataset_id": dataset_id,
                        "site_id": str(r.site_id),
                        "date": str(r.date),
                        "indicator": str(r.indicator),
                        "value": float(r.value),
                        "method": str(r.method),
                        "gap_weeks": int(r.gap_weeks),
                    }
                    for r in imputation.imputed.itertuples(index=False)
                ]
                if imp_rows:
                    _chunked_insert(conn, imputed_values_table, imp_rows)

                eval_rows = [
                    {
                        "dataset_id": dataset_id,
                        "indicator": r.indicator,
                        "method": r.method,
                        "gap_weeks": int(r.gap_weeks),
                        "n": int(r.n),
                        "mae": float(r.mae),
                        "rmse": float(r.rmse),
                        "nmae": float(r.nmae),
                    }
                    for r in imputation.evaluation
                ]
                if eval_rows:
                    _chunked_insert(conn, imputation_eval_table, eval_rows)

            if forecasts:
                fc_rows = [{"dataset_id": dataset_id, **dict(row)} for row in forecasts]
                _chunked_insert(conn, forecasts_table, fc_rows)

            meta_rows = [
                {"dataset_id": dataset_id, "key": key, "value": str(value)}
                for key, value in meta.items()
            ]
            if meta_rows:
                _chunked_insert(conn, dataset_meta_table, meta_rows)
    finally:
        engine.dispose()


def run_etl(
    csv_path: Path,
    db_target: Path | str,
    impute: bool = True,
    method: str | None = None,
    model_path: Path | None = None,
    run_forecasts: bool = True,
    parquet_dir: Path | None = None,
    s3_bucket: str | None = None,
    s3_prefix: str = "parquet",
    dataset_id: str = DEFAULT_DATASET_ID,
) -> dict[str, Any]:
    frame = read_weekly_csv(csv_path)
    sites = build_sites(frame)
    imputation = run_imputation(frame, method) if impute else None
    valid_site_ids = set(sites["site_id"])
    forecast_rows: list[dict[str, Any]] = []
    forecast_model = ""
    if run_forecasts and model_path is not None and model_path.is_file():
        forecast_rows, forecast_model = compute_forecasts(csv_path, model_path, valid_site_ids)
    counts = frame["quality_flag"].value_counts()

    parquet_info: dict[str, Any] = {}
    if parquet_dir is not None:
        parquet_info = write_dataset_parquet(
            parquet_dir,
            dataset_id,
            frame,
            imputation.imputed if imputation is not None else None,
            s3_bucket=s3_bucket,
            s3_prefix=s3_prefix,
        )

    meta: dict[str, Any] = {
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
    if parquet_info:
        meta["parquet_path"] = parquet_info["parquet_path"]
        meta["parquet_files"] = parquet_info["n_files"]
    if imputation is not None:
        meta |= {
            "impute_max_gap_weeks": imputation.max_gap_weeks,
            "impute_methods": json.dumps(imputation.methods, sort_keys=True),
            "n_imputed": len(imputation.imputed),
        }

    write_database(
        frame,
        sites,
        meta,
        db_target,
        imputation,
        forecast_rows,
        dataset_id=dataset_id,
        parquet_path=parquet_info.get("parquet_path", ""),
    )
    by_indicator = (
        frame.groupby(["indicator", "quality_flag"]).size().unstack(fill_value=0).to_dict("index")
    )
    summary: dict[str, Any] = {
        **meta,
        "dataset_id": dataset_id,
        "db_target": str(db_target),
        "flags_by_indicator": by_indicator,
    }
    if imputation is not None:
        summary["imputed_by_indicator"] = (
            imputation.imputed.groupby("indicator").size().to_dict()
            if not imputation.imputed.empty
            else {}
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load weekly.csv into PostgreSQL (or SQLAlchemy DB) and Apache Parquet."
    )
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument(
        "--database-url",
        type=str,
        default=None,
        help="Target SQLAlchemy URL (default: WATERDASH_DATABASE_URL or --db).",
    )
    parser.add_argument("--db", type=Path, default=None, help="Legacy local DB file path.")
    parser.add_argument(
        "--parquet-dir",
        type=Path,
        default=None,
        help="Output dir for Hive-partitioned Parquet (default: WATERDASH_PARQUET_DIR).",
    )
    parser.add_argument("--no-parquet", action="store_true", help="Skip Parquet export.")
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
    if args.database_url:
        db_target: Path | str = args.database_url
    elif args.db:
        db_target = args.db
    else:
        db_target = settings.resolved_database_url()

    parquet_dir = None if args.no_parquet else (args.parquet_dir or settings.parquet_dir)
    model_path = args.model or settings.model_path
    summary = run_etl(
        args.csv,
        db_target,
        impute=not args.no_impute,
        method=args.impute_method,
        model_path=model_path,
        run_forecasts=not args.no_forecast,
        parquet_dir=parquet_dir,
        s3_bucket=None if args.no_parquet else settings.parquet_s3_bucket,
        s3_prefix=settings.parquet_s3_prefix,
    )
    print(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
