"""ETL for Vietnam Northern HCMC (2013-2024) river-canal dataset (Zenodo 10.5281/zenodo.23800911).

Loads all 47 monitoring stations and 3,648 samples (2013-2024, 7 parameters) into
PostgreSQL (or SQLAlchemy DB) and Hive-partitioned Snappy Apache Parquet, sets it as the
default dataset with VN_WQI (Decision 1460/QD-TCMT), and also writes a merged wide CSV
ready for Admin wizard demos.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import delete, insert

from backend.app.config import get_settings
from backend.app.db import (
    app_settings_table,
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
from backend.app.domain.dataset import (
    VN_HCMC_CITATION,
    VN_HCMC_DATASET_ID,
    VN_HCMC_LICENSE_NOTE,
    VN_HCMC_TITLE,
)
from backend.app.domain.parquet_store import write_dataset_parquet
from backend.scripts.download_vn_hcmc import DEFAULT_DIR, download_vn_hcmc

DEFAULT_DATA_DIR = DEFAULT_DIR / "CWPI_HCMC_2013-2024_data" / "data"
INDICATORS_MAP: dict[str, str] = {
    "pH": "pH",
    "DO": "DO",
    "NO2_N": "NO2N",
    "NH4_N": "NH4N",
    "TSS": "TSS",
    "COD": "COD",
    "coliform": "Coliform",
}
ORDERED_INDICATORS: list[str] = ["pH", "DO", "COD", "NH4N", "NO2N", "TSS", "Coliform"]
_BATCH_SIZE = 2000


def _resolve_url(db_target: Path | str) -> str:
    if isinstance(db_target, str) and "://" in db_target:
        return db_target
    path = Path(db_target)
    path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path.resolve().as_posix()}"


def _file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _clean_flag(indicator: str, value: float, coliform_suspect: int) -> str:
    if indicator == "Coliform" and coliform_suspect == 1:
        return "suspect"
    if indicator == "pH":
        if value < 2.0 or value > 13.0:
            return "invalid"
        if value < 5.0 or value > 10.0:
            return "suspect"
        return "ok"
    if value < 0.0:
        return "invalid"
    if indicator == "DO" and value > 25.0:
        return "invalid"
    return "ok"


def build_hcmc_frames(
    data_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read data_CWPI.csv + stations.csv and return (merged_wide, sites_df, long_meas_df)."""
    meas_csv = data_dir / "data_CWPI.csv"
    stations_csv = data_dir / "stations.csv"
    if not meas_csv.is_file() or not stations_csv.is_file():
        raise FileNotFoundError(
            f"Expected data_CWPI.csv and stations.csv inside {data_dir}; "
            "run `python -m backend.scripts.download_vn_hcmc` first."
        )

    raw = pd.read_csv(meas_csv)
    st = pd.read_csv(stations_csv)

    required_m = {"station", "year", "month", *INDICATORS_MAP}
    missing_m = required_m - set(raw.columns)
    if missing_m:
        raise ValueError(f"data_CWPI.csv missing columns: {sorted(missing_m)}")
    required_s = {"station", "water_body", "latitude_N", "longitude_E", "location"}
    missing_s = required_s - set(st.columns)
    if missing_s:
        raise ValueError(f"stations.csv missing columns: {sorted(missing_s)}")

    raw["date"] = (
        raw["year"].astype(int).astype(str)
        + "-"
        + raw["month"].astype(int).astype(str).str.zfill(2)
        + "-01"
    )
    if "coliform_unit_suspect" not in raw.columns:
        raw["coliform_unit_suspect"] = 0

    merged = raw.merge(st, on="station", how="inner", suffixes=("", "_station"))
    merged["site_name"] = merged.apply(
        lambda r: f"{r['water_body']} — {r['location']}", axis=1
    )

    # Wide export compatible with Admin CSV wizard.
    wide_df = pd.DataFrame(
        {
            "site_id": merged["station"].astype(str),
            "site_name": merged["site_name"].astype(str),
            "date": merged["date"].astype(str),
            "longitude": merged["longitude_E"].astype(float),
            "latitude": merged["latitude_N"].astype(float),
            "source": "BREM / Zenodo 10.5281/zenodo.23800911",
            "pH": merged["pH"].astype(float),
            "DO": merged["DO"].astype(float),
            "COD": merged["COD"].astype(float),
            "NH4N": merged["NH4_N"].astype(float),
            "NO2N": merged["NO2_N"].astype(float),
            "TSS": merged["TSS"].astype(float),
            "Coliform": merged["coliform"].astype(float),
        }
    )

    long_records: list[dict[str, Any]] = []
    for row in merged.itertuples(index=False):
        sid = str(row.station)
        dt = str(row.date)
        col_sus = int(getattr(row, "coliform_unit_suspect", 0) or 0)
        for src_col, canon_ind in INDICATORS_MAP.items():
            val_raw = getattr(row, src_col)
            if pd.isna(val_raw):
                continue
            num = float(val_raw)
            flag = _clean_flag(canon_ind, num, col_sus)
            long_records.append(
                {
                    "site_id": sid,
                    "date": dt,
                    "indicator": canon_ind,
                    "value": None if flag == "invalid" else num,
                    "raw_value": num,
                    "quality_flag": flag,
                }
            )
    long_df = pd.DataFrame.from_records(long_records)
    long_df = long_df.drop_duplicates(subset=["site_id", "date", "indicator"], keep="first")

    site_rows: list[dict[str, Any]] = []
    for sid, grp in merged.groupby("station", sort=True):
        dates = grp["date"]
        site_rows.append(
            {
                "site_id": str(sid),
                "name": str(grp["site_name"].iloc[0]),
                "longitude": float(grp["longitude_E"].iloc[0]),
                "latitude": float(grp["latitude_N"].iloc[0]),
                "source": "BREM — Northern HCMC (Zenodo 10.5281/zenodo.23800911)",
                "first_date": str(dates.min()),
                "last_date": str(dates.max()),
                "n_weeks": int(dates.nunique()),
            }
        )
    sites_df = pd.DataFrame.from_records(site_rows)
    return wide_df, sites_df, long_df


def run_vn_hcmc_etl(
    data_dir: Path,
    db_target: Path | str,
    *,
    parquet_dir: Path | None = None,
    s3_bucket: str | None = None,
    s3_prefix: str = "parquet",
    dataset_id: str = VN_HCMC_DATASET_ID,
    set_as_default: bool = True,
    write_merged_csv: Path | None = None,
) -> dict[str, Any]:
    """Load Northern HCMC 2013-2024 dataset into PostgreSQL/SQLAlchemy + Hive Parquet."""
    wide_df, sites_df, long_df = build_hcmc_frames(data_dir)

    if write_merged_csv is not None:
        write_merged_csv.parent.mkdir(parents=True, exist_ok=True)
        wide_df.to_csv(write_merged_csv, index=False, lineterminator="\n")

    pq_info: dict[str, Any] = {}
    if parquet_dir is not None:
        pq_info = write_dataset_parquet(
            parquet_dir,
            dataset_id,
            long_df,
            None,
            s3_bucket=s3_bucket,
            s3_prefix=s3_prefix,
        )

    counts = long_df["quality_flag"].value_counts().to_dict()
    n_ok = int(counts.get("ok", 0))
    n_suspect = int(counts.get("suspect", 0))
    n_invalid = int(counts.get("invalid", 0))
    data_start = str(long_df["date"].min())
    data_end = str(long_df["date"].max())
    loaded_at = datetime.now(UTC).isoformat(timespec="seconds")
    file_md5 = _file_md5(data_dir / "data_CWPI.csv")

    engine = build_engine(_resolve_url(db_target))
    try:
        init_schema(engine)
        with engine.begin() as conn:
            for table in (
                forecasts_table,
                imputed_values_table,
                imputation_eval_table,
                measurements_table,
                sites_table,
                dataset_meta_table,
                datasets_table,
            ):
                conn.execute(delete(table).where(table.c.dataset_id == dataset_id))

            conn.execute(
                insert(datasets_table).values(
                    dataset_id=dataset_id,
                    name=VN_HCMC_TITLE,
                    description=(
                        "12-year surface water quality monitoring across 47 stations in the "
                        "northern Ho Chi Minh City (Saigon–Dong Nai) industrial river–canal "
                        "network (BREM, 2013–2024)."
                    ),
                    source="Binh Duong Center of Natural Resources and Environment (BREM)",
                    citation=VN_HCMC_CITATION,
                    license_note=VN_HCMC_LICENSE_NOTE,
                    default_standard="vn_wqi",
                    cadence="monthly",
                    data_start=data_start,
                    data_end=data_end,
                    indicators_json=json.dumps(ORDERED_INDICATORS),
                    cleaning_rules_json="{}",
                    parquet_path=pq_info.get("parquet_path", ""),
                    n_sites=len(sites_df),
                    n_measurements=len(long_df),
                    n_ok=n_ok,
                    n_suspect=n_suspect,
                    n_invalid=n_invalid,
                    file_md5=file_md5,
                    loaded_at=loaded_at,
                )
            )

            site_records = [
                {"dataset_id": dataset_id, **rec}
                for rec in sites_df.to_dict(orient="records")
            ]
            if site_records:
                conn.execute(insert(sites_table), site_records)

            meas_records = [
                {
                    "dataset_id": dataset_id,
                    "site_id": str(r.site_id),
                    "date": str(r.date),
                    "indicator": str(r.indicator),
                    "value": None if pd.isna(r.value) else float(r.value),
                    "raw_value": float(r.raw_value),
                    "quality_flag": str(r.quality_flag),
                }
                for r in long_df.itertuples(index=False)
            ]
            for start in range(0, len(meas_records), _BATCH_SIZE):
                conn.execute(
                    insert(measurements_table), meas_records[start : start + _BATCH_SIZE]
                )

            meta_pairs = {
                "data_start": data_start,
                "data_end": data_end,
                "n_sites": str(len(sites_df)),
                "n_measurements": str(len(long_df)),
                "n_ok": str(n_ok),
                "n_suspect": str(n_suspect),
                "n_invalid": str(n_invalid),
                "source_provider": "BREM — Northern Ho Chi Minh City (Zenodo CC-BY-4.0)",
                "file_md5": file_md5,
                "loaded_at": loaded_at,
            }
            conn.execute(
                insert(dataset_meta_table),
                [{"dataset_id": dataset_id, "key": k, "value": v} for k, v in meta_pairs.items()],
            )

            if set_as_default:
                defaults = {
                    "active_dataset_id": dataset_id,
                    "active_standard": "vn_wqi",
                    "vn_wqi_default_temp_c": "27",
                    "vn_wqi_allow_partial": "true",
                }
                for key, val in defaults.items():
                    conn.execute(delete(app_settings_table).where(app_settings_table.c.key == key))
                    conn.execute(insert(app_settings_table).values(key=key, value=val))
    finally:
        engine.dispose()

    return {
        "dataset_id": dataset_id,
        "n_sites": len(sites_df),
        "n_measurements": len(long_df),
        "n_ok": n_ok,
        "n_suspect": n_suspect,
        "n_invalid": n_invalid,
        "data_start": data_start,
        "data_end": data_end,
        "parquet_path": pq_info.get("parquet_path", ""),
        "parquet_files": pq_info.get("n_files", 0),
        "set_as_default": set_as_default,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load Northern HCMC (2013-2024) Vietnam dataset into PostgreSQL + Parquet."
    )
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--download", action="store_true", help="Download from Zenodo if missing.")
    parser.add_argument("--database-url", type=str, default=None)
    parser.add_argument("--db", type=Path, default=None)
    parser.add_argument("--parquet-dir", type=Path, default=None)
    parser.add_argument("--no-parquet", action="store_true")
    parser.add_argument("--no-default", action="store_true")
    parser.add_argument(
        "--merged-csv",
        type=Path,
        default=DEFAULT_DIR / "hcmc_water_quality_2013_2024.csv",
    )
    args = parser.parse_args()

    data_dir = args.data_dir
    if not (data_dir / "data_CWPI.csv").is_file():
        if args.download:
            data_dir = download_vn_hcmc(DEFAULT_DIR)
        else:
            parser.error(
                f"{data_dir / 'data_CWPI.csv'} not found; "
                "run with --download or `python -m backend.scripts.download_vn_hcmc`."
            )

    settings = get_settings()
    if args.database_url:
        db_target: Path | str = args.database_url
    elif args.db:
        db_target = args.db
    else:
        db_target = settings.resolved_database_url()

    parquet_dir = None if args.no_parquet else (args.parquet_dir or settings.parquet_dir)
    summary = run_vn_hcmc_etl(
        data_dir,
        db_target,
        parquet_dir=parquet_dir,
        s3_bucket=None if args.no_parquet else settings.parquet_s3_bucket,
        s3_prefix=settings.parquet_s3_prefix,
        set_as_default=not args.no_default,
        write_merged_csv=args.merged_csv,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
