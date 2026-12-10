"""ETL: weekly.csv (long form) -> SQLite database used by the API.

Usage (repo root): python -m backend.scripts.load_weekly [--csv PATH] [--db PATH]

The database is rebuilt from scratch into a temp file and swapped in atomically,
so re-running is safe and never duplicates rows.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from backend.app.config import get_settings
from backend.app.db import init_schema
from backend.app.domain.indicators import INDICATORS
from ml.forecasting import (
    DATE_COLUMN,
    INDICATOR_COLUMN,
    LATITUDE_COLUMN,
    LONGITUDE_COLUMN,
    SITE_COLUMN,
    TARGET_COLUMN,
    WEEKLY_INDICATORS,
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


def write_database(frame: pd.DataFrame, sites: pd.DataFrame, meta: dict, db_path: Path) -> None:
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
            "INSERT INTO measurements (site_id, date, indicator, value, raw_value, quality_flag, "
            "is_imputed) VALUES (?, ?, ?, ?, ?, ?, 0)",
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
        conn.executemany(
            "INSERT INTO dataset_meta (key, value) VALUES (?, ?)",
            [(key, str(value)) for key, value in meta.items()],
        )
        conn.commit()
    finally:
        conn.close()
    # Atomic swap; on Windows this fails only while a request holds the old file open.
    os.replace(tmp_path, db_path)


def run_etl(csv_path: Path, db_path: Path) -> dict:
    frame = read_weekly_csv(csv_path)
    sites = build_sites(frame)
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
    }
    write_database(frame, sites, meta, db_path)
    by_indicator = (
        frame.groupby(["indicator", "quality_flag"]).size().unstack(fill_value=0).to_dict("index")
    )
    return {**meta, "db_path": str(db_path), "flags_by_indicator": by_indicator}


def main() -> None:
    parser = argparse.ArgumentParser(description="Load weekly.csv into the API SQLite database.")
    parser.add_argument("--csv", type=Path, default=DEFAULT_CSV)
    parser.add_argument("--db", type=Path, default=None, help="Default: WATERDASH_DB_PATH")
    args = parser.parse_args()
    if not args.csv.is_file():
        parser.error(f"{args.csv} not found; run `python -m backend.scripts.download_data` first.")
    db_path = args.db or get_settings().db_path
    print(json.dumps(run_etl(args.csv, db_path), indent=2, default=str))


if __name__ == "__main__":
    main()
