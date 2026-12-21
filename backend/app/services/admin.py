"""Admin services: CSV validation, generic cleaning, Parquet export, and ingestion."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from fastapi import UploadFile
from sqlalchemy import Connection, delete, insert

from backend.app.config import Settings, get_settings
from backend.app.db import (
    DEFAULT_DATASET_ID,
    dataset_meta_table,
    datasets_table,
    forecasts_table,
    imputation_eval_table,
    imputed_values_table,
    measurements_table,
    sites_table,
)
from backend.app.domain.cleaning import (
    CleaningConfig,
    CleaningReport,
    ColumnRule,
    clean_csv_dataframe,
    dataframe_to_safe_csv_bytes,
    inspect_csv_bytes,
    read_raw_csv,
)
from backend.app.domain.imputation import MAX_GAP_WEEKS, annual_angles, impute_series
from backend.app.domain.parquet_store import (
    DATASET_ID_RE,
    dataframe_to_parquet_bytes,
    delete_dataset_parquet,
    is_parquet_available,
    write_dataset_parquet,
)
from backend.app.domain.standards.base import StandardId
from backend.app.errors import (
    ConflictError,
    InvalidRequestError,
    NotFoundError,
    PayloadTooLargeError,
)
from backend.app.repositories import app_settings as app_settings_repo
from backend.app.repositories import cleaning_rules as rules_repo
from backend.app.repositories import dataset as dataset_repo
from backend.app.schemas.admin import (
    CleaningConfigIn,
    CleaningReportOut,
    DatasetCatalogItem,
    DatasetCatalogOut,
    IngestResponseOut,
    InspectOut,
    IssueSampleOut,
    RuleSetIn,
    RuleSetList,
    RuleSetOut,
)
from backend.app.services.config import resolve_dataset_id

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_CHUNK_BYTES = 1024 * 256
_BATCH_SIZE = 2000


async def read_upload_bytes(upload: UploadFile, max_mb: int) -> bytes:
    """Stream-read an uploaded CSV file with strict extension and size enforcement."""
    filename = (upload.filename or "").strip()
    if filename and not filename.lower().endswith(".csv"):
        raise InvalidRequestError(
            "Only .csv files are supported.",
            [{"field": "file", "message": "expected a .csv file", "type": "value_error"}],
        )
    limit = max_mb * 1024 * 1024
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(_CHUNK_BYTES)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise PayloadTooLargeError(f"Uploaded file exceeds the {max_mb} MB limit.")
        chunks.append(chunk)
    raw = b"".join(chunks)
    if not raw.strip():
        raise InvalidRequestError(
            "Uploaded CSV file is empty.",
            [{"field": "file", "message": "file is empty", "type": "value_error"}],
        )
    return raw


def _to_domain_config(cfg: CleaningConfigIn) -> CleaningConfig:
    return CleaningConfig(
        format=cfg.format,
        site_id_col=cfg.site_id_col,
        site_name_col=cfg.site_name_col,
        date_col=cfg.date_col,
        date_format=cfg.date_format,
        lon_col=cfg.lon_col,
        lat_col=cfg.lat_col,
        source_col=cfg.source_col,
        indicator_col=cfg.indicator_col,
        value_col=cfg.value_col,
        value_columns=tuple(cfg.value_columns),
        rules=tuple(
            ColumnRule(
                column=r.column,
                invalid_min=r.invalid_min,
                invalid_max=r.invalid_max,
                suspect_min=r.suspect_min,
                suspect_max=r.suspect_max,
                zero_is_suspect=r.zero_is_suspect,
                invalid_action=r.invalid_action,
            )
            for r in cfg.rules
        ),
        drop_duplicates=cfg.drop_duplicates,
        dedup_keys=tuple(cfg.dedup_keys),
        strip_whitespace=cfg.strip_whitespace,
        coerce_non_numeric=cfg.coerce_non_numeric,
    )


def _to_report_out(report: CleaningReport) -> CleaningReportOut:
    return CleaningReportOut(
        total_rows_in=report.total_rows_in,
        total_rows_out=report.total_rows_out,
        duplicates_removed=report.duplicates_removed,
        invalid_date_rows_dropped=report.invalid_date_rows_dropped,
        invalid_value_rows_dropped=report.invalid_value_rows_dropped,
        counts=report.counts,
        by_column=report.by_column,
        issue_samples=[IssueSampleOut(**sample) for sample in report.issue_samples],
    )


def inspect_upload(raw_bytes: bytes) -> InspectOut:
    try:
        info = inspect_csv_bytes(raw_bytes)
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
    return InspectOut(**info)


def preview_cleaning(raw_bytes: bytes, config_in: CleaningConfigIn) -> CleaningReportOut:
    try:
        raw_df, _ = read_raw_csv(raw_bytes)
        result = clean_csv_dataframe(raw_df, _to_domain_config(config_in))
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
    return _to_report_out(result.report)


def export_cleaned(
    raw_bytes: bytes,
    config_in: CleaningConfigIn,
    fmt: Literal["csv", "parquet"] = "csv",
    original_filename: str = "dataset.csv",
) -> tuple[bytes, str, str]:
    """Run cleaning rules on uploaded CSV and return (bytes, media_type, download_filename)."""
    try:
        raw_df, _ = read_raw_csv(raw_bytes)
        result = clean_csv_dataframe(raw_df, _to_domain_config(config_in))
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc

    stem = Path(original_filename or "dataset").stem
    safe_stem = _SAFE_FILENAME_RE.sub("_", stem).strip("_") or "dataset"
    if fmt == "parquet":
        return (
            dataframe_to_parquet_bytes(result.cleaned_df),
            "application/vnd.apache.parquet",
            f"{safe_stem}-cleaned.parquet",
        )
    return (
        dataframe_to_safe_csv_bytes(result.cleaned_df),
        "text/csv; charset=utf-8",
        f"{safe_stem}-cleaned.csv",
    )


def _compute_linear_imputation(long_df: pd.DataFrame) -> pd.DataFrame:
    """Fill short bounded weekly gaps (<= 4 weeks) per site x indicator using linear method."""
    if long_df.empty:
        return pd.DataFrame(
            columns=["site_id", "date", "indicator", "value", "method", "gap_weeks"]
        )
    records: list[dict] = []
    for (site_id, indicator), grp in long_df.groupby(["site_id", "indicator"], sort=False):
        dates = sorted({date.fromisoformat(d) for d in grp["date"]})
        if len(dates) < 2:
            continue
        grid = pd.date_range(dates[0], dates[-1], freq="7D")
        if len(grid) < 3 or len(grid) > 2000:
            continue
        val_map = dict(zip(grp["date"], grp["value"], strict=True))
        arr = np.array(
            [
                np.nan
                if pd.isna(val_map.get(ts.strftime("%Y-%m-%d")))
                else float(val_map[ts.strftime("%Y-%m-%d")])
                for ts in grid
            ],
            dtype=float,
        )
        angles = annual_angles(grid.to_numpy(dtype="datetime64[D]"))
        filled, gap_lengths = impute_series(arr, angles, "linear", max_gap=MAX_GAP_WEEKS)
        for idx in np.flatnonzero(~np.isnan(filled)):
            records.append(
                {
                    "site_id": str(site_id),
                    "date": grid[idx].strftime("%Y-%m-%d"),
                    "indicator": str(indicator),
                    "value": round(float(filled[idx]), 4),
                    "method": "linear",
                    "gap_weeks": int(gap_lengths[idx]),
                }
            )
    return pd.DataFrame.from_records(
        records, columns=["site_id", "date", "indicator", "value", "method", "gap_weeks"]
    )


def ingest_dataset(
    conn: Connection,
    settings: Settings,
    raw_bytes: bytes,
    *,
    dataset_id: str,
    name: str,
    description: str,
    source: str,
    citation: str,
    default_standard: StandardId,
    config_in: CleaningConfigIn,
    run_impute: bool = True,
) -> IngestResponseOut:
    """Clean uploaded CSV, store in SQL database (PostgreSQL) and Hive-partitioned Parquet."""
    if not DATASET_ID_RE.match(dataset_id):
        raise InvalidRequestError(
            "dataset_id must match ^[a-z0-9][a-z0-9_-]{0,62}$",
            [
                {
                    "field": "dataset_id",
                    "message": "invalid dataset_id format",
                    "type": "value_error",
                }
            ],
        )
    if dataset_id == DEFAULT_DATASET_ID:
        raise ConflictError(
            f"Dataset {DEFAULT_DATASET_ID!r} is reserved for base ETL; pick a custom dataset_id."
        )

    try:
        raw_df, _ = read_raw_csv(raw_bytes)
        result = clean_csv_dataframe(raw_df, _to_domain_config(config_in))
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc

    long_df = result.long_df
    if long_df is None or long_df.empty:
        raise InvalidRequestError(
            "Ingestion requires site_id_col, date_col, and at least one surviving measurement row."
        )

    # Deduplicate (site_id, date, indicator) defensively before primary-key insert.
    long_df = long_df.drop_duplicates(subset=["site_id", "date", "indicator"], keep="first").copy()

    # Validate coordinates for map rendering.
    missing_coords = long_df["longitude"].isna() | long_df["latitude"].isna()
    if missing_coords.all():
        raise InvalidRequestError(
            "Ingestion requires valid longitude and latitude columns for map display.",
            [{"field": "lon_col", "message": "missing valid coordinates", "type": "value_error"}],
        )
    long_df = long_df.loc[~missing_coords].copy()
    if long_df.empty:
        raise InvalidRequestError("No rows with valid coordinates remain after cleaning.")

    unique_dates = sorted({date.fromisoformat(d) for d in long_df["date"]})
    is_weekly = all(d.weekday() == 0 for d in unique_dates)
    cadence = "weekly" if is_weekly else "custom"
    indicators = sorted(str(i) for i in long_df["indicator"].unique())

    imputed_df = (
        _compute_linear_imputation(long_df)
        if run_impute and is_weekly
        else pd.DataFrame(columns=["site_id", "date", "indicator", "value", "method", "gap_weeks"])
    )

    # Build site summary rows.
    site_rows: list[dict] = []
    for sid, grp in long_df.groupby("site_id", sort=True):
        dates = grp["date"]
        site_rows.append(
            {
                "dataset_id": dataset_id,
                "site_id": str(sid),
                "name": str(grp["site_name"].iloc[0]),
                "longitude": float(grp["longitude"].iloc[0]),
                "latitude": float(grp["latitude"].iloc[0]),
                "source": str(grp["source"].iloc[0] or source or "Admin Upload"),
                "first_date": str(dates.min()),
                "last_date": str(dates.max()),
                "n_weeks": int(dates.nunique()),
            }
        )

    data_start = str(long_df["date"].min())
    data_end = str(long_df["date"].max())
    flag_counts = long_df["quality_flag"].value_counts().to_dict()
    n_ok = int(flag_counts.get("ok", 0))
    n_suspect = int(flag_counts.get("suspect", 0))
    n_invalid = int(flag_counts.get("invalid", 0))
    loaded_at = datetime.now(UTC).isoformat(timespec="seconds")
    file_md5 = hashlib.md5(raw_bytes).hexdigest()

    # Write Hive-partitioned Apache Parquet (and mirror to S3 if configured) before committing DB.
    pq_info = write_dataset_parquet(
        settings.parquet_dir,
        dataset_id,
        long_df[["site_id", "date", "indicator", "value", "raw_value", "quality_flag"]],
        imputed_df if not imputed_df.empty else None,
        s3_bucket=settings.parquet_s3_bucket,
        s3_prefix=settings.parquet_s3_prefix,
    )

    # Replace existing rows for this custom dataset_id inside the active transaction.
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
            name=name,
            description=description,
            source=source or "Admin Upload",
            citation=citation or f"Uploaded via Admin ({name})",
            license_note="User-provided dataset; verify license before redistribution.",
            default_standard=default_standard,
            cadence=cadence,
            data_start=data_start,
            data_end=data_end,
            indicators_json=json.dumps(indicators),
            cleaning_rules_json=config_in.model_dump_json(),
            parquet_path=pq_info["parquet_path"],
            n_sites=len(site_rows),
            n_measurements=len(long_df),
            n_ok=n_ok,
            n_suspect=n_suspect,
            n_invalid=n_invalid,
            file_md5=file_md5,
            loaded_at=loaded_at,
        )
    )

    if site_rows:
        conn.execute(insert(sites_table), site_rows)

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
        conn.execute(insert(measurements_table), meas_records[start : start + _BATCH_SIZE])

    if not imputed_df.empty:
        imp_records = [
            {
                "dataset_id": dataset_id,
                "site_id": str(r.site_id),
                "date": str(r.date),
                "indicator": str(r.indicator),
                "value": float(r.value),
                "method": str(r.method),
                "gap_weeks": int(r.gap_weeks),
            }
            for r in imputed_df.itertuples(index=False)
        ]
        for start in range(0, len(imp_records), _BATCH_SIZE):
            conn.execute(insert(imputed_values_table), imp_records[start : start + _BATCH_SIZE])

    meta_pairs = {
        "data_start": data_start,
        "data_end": data_end,
        "n_sites": str(len(site_rows)),
        "n_measurements": str(len(long_df)),
        "n_ok": str(n_ok),
        "n_suspect": str(n_suspect),
        "n_invalid": str(n_invalid),
        "source_provider": source or "Admin Upload",
        "file_md5": file_md5,
        "loaded_at": loaded_at,
    }
    if run_impute and is_weekly:
        meta_pairs["impute_max_gap_weeks"] = str(MAX_GAP_WEEKS)
        meta_pairs["impute_methods"] = json.dumps({ind: "linear" for ind in indicators})
    conn.execute(
        insert(dataset_meta_table),
        [{"dataset_id": dataset_id, "key": k, "value": v} for k, v in meta_pairs.items()],
    )

    return IngestResponseOut(
        dataset_id=dataset_id,
        name=name,
        default_standard=default_standard,
        n_sites=len(site_rows),
        n_measurements=len(long_df),
        n_imputed=len(imputed_df),
        data_start=data_start,
        data_end=data_end,
        indicators=indicators,
        parquet_path=pq_info["parquet_path"],
        parquet_files=pq_info["n_files"],
        report=_to_report_out(result.report),
    )


def list_dataset_catalog(conn: Connection) -> DatasetCatalogOut:
    active_ds = resolve_dataset_id(conn)
    rows = dataset_repo.list_datasets(conn)
    items: list[DatasetCatalogItem] = []
    for r in rows:
        try:
            inds = json.loads(r.get("indicators_json") or "[]")
        except json.JSONDecodeError:
            inds = []
        pq_path = r.get("parquet_path") or ""
        ds_id_val = r["dataset_id"]
        parquet_ok = is_parquet_available(pq_path, get_settings().parquet_dir, ds_id_val)
        items.append(
            DatasetCatalogItem(
                dataset_id=ds_id_val,
                name=r["name"],
                description=r.get("description", ""),
                source=r.get("source", ""),
                citation=r.get("citation", ""),
                default_standard=r.get("default_standard", "gb3838"),
                cadence=r.get("cadence", "weekly"),
                data_start=r.get("data_start", ""),
                data_end=r.get("data_end", ""),
                indicators=inds,
                n_sites=int(r.get("n_sites", 0)),
                n_measurements=int(r.get("n_measurements", 0)),
                n_ok=int(r.get("n_ok", 0)),
                n_suspect=int(r.get("n_suspect", 0)),
                n_invalid=int(r.get("n_invalid", 0)),
                parquet_available=parquet_ok,
                loaded_at=r.get("loaded_at", ""),
            )
        )
    return DatasetCatalogOut(data=items, active_dataset_id=active_ds)


def delete_dataset(conn: Connection, settings: Settings, dataset_id: str) -> None:
    if dataset_id == DEFAULT_DATASET_ID:
        raise ConflictError(f"Cannot delete base dataset {DEFAULT_DATASET_ID!r}.")
    deleted = dataset_repo.delete_dataset_cascade(conn, dataset_id)
    if not deleted:
        raise NotFoundError(f"Dataset {dataset_id!r} not found")
    # Reset active_dataset_id if the deleted dataset was active.
    stored = app_settings_repo.get_all_settings(conn)
    if stored.get("active_dataset_id") == dataset_id:
        app_settings_repo.set_settings(conn, {"active_dataset_id": DEFAULT_DATASET_ID})
    delete_dataset_parquet(
        settings.parquet_dir,
        dataset_id,
        s3_bucket=settings.parquet_s3_bucket,
        s3_prefix=settings.parquet_s3_prefix,
    )


def list_rule_sets(conn: Connection) -> RuleSetList:
    rows = rules_repo.list_rule_sets(conn)
    return RuleSetList(
        data=[
            RuleSetOut(
                rule_set_id=r["rule_set_id"],
                name=r["name"],
                description=r.get("description", ""),
                config=CleaningConfigIn.model_validate_json(r["rules_json"]),
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]
    )


def upsert_rule_set(conn: Connection, payload: RuleSetIn) -> RuleSetOut:
    existing = rules_repo.get_rule_set(conn, payload.rule_set_id)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    created_at = existing["created_at"] if existing else now
    record = {
        "rule_set_id": payload.rule_set_id,
        "name": payload.name,
        "description": payload.description,
        "rules_json": payload.config.model_dump_json(),
        "created_at": created_at,
        "updated_at": now,
    }
    rules_repo.upsert_rule_set(conn, record)
    return RuleSetOut(
        rule_set_id=payload.rule_set_id,
        name=payload.name,
        description=payload.description,
        config=payload.config,
        created_at=created_at,
        updated_at=now,
    )


def delete_rule_set(conn: Connection, rule_set_id: str) -> None:
    if not rules_repo.delete_rule_set(conn, rule_set_id):
        raise NotFoundError(f"Rule set {rule_set_id!r} not found")
