"""Dataset metadata and provenance service (multi-dataset)."""

from __future__ import annotations

import json

from sqlalchemy import Connection

from backend.app.config import get_settings
from backend.app.db import DEFAULT_DATASET_ID
from backend.app.domain import dataset as provenance
from backend.app.domain.indicators import INDICATOR_CODES
from backend.app.domain.parquet_store import is_parquet_available
from backend.app.errors import ServiceUnavailableError
from backend.app.repositories import dataset as dataset_repo
from backend.app.schemas.dataset import DatasetOut, QualityCounts
from backend.app.services.config import get_dataset_indicators, resolve_dataset_id


def get_dataset(conn: Connection, dataset_id: str | None = None) -> DatasetOut:
    ds_id = resolve_dataset_id(conn, dataset_id)
    meta = dataset_repo.get_meta(conn, ds_id)
    record = dataset_repo.get_dataset_record(conn, ds_id)

    if "data_end" not in meta and record is None:
        raise ServiceUnavailableError("Dataset metadata missing; re-run the ETL script.")

    is_default = ds_id == DEFAULT_DATASET_ID
    is_vn_hcmc = ds_id == provenance.VN_HCMC_DATASET_ID
    indicators = get_dataset_indicators(conn, ds_id) if record or meta else list(INDICATOR_CODES)

    if record is not None:
        pq_path = record.get("parquet_path") or ""
        parquet_ok = is_parquet_available(pq_path, get_settings().parquet_dir, ds_id)
        default_std = record.get("default_standard") or "gb3838"
        title = (
            provenance.DATASET_TITLE
            if is_default
            else provenance.VN_HCMC_TITLE
            if is_vn_hcmc
            else record["name"]
        )
        doi = (
            provenance.DATASET_DOI
            if is_default
            else provenance.VN_HCMC_DOI
            if is_vn_hcmc
            else ""
        )
        url = (
            provenance.DATASET_URL
            if is_default
            else provenance.VN_HCMC_URL
            if is_vn_hcmc
            else ""
        )
        citation = (
            provenance.DATASET_CITATION
            if is_default
            else provenance.VN_HCMC_CITATION
            if is_vn_hcmc
            else (record.get("citation") or record["name"])
        )
        license_note = (
            provenance.DATASET_LICENSE_NOTE
            if is_default
            else provenance.VN_HCMC_LICENSE_NOTE
            if is_vn_hcmc
            else (record.get("license_note") or "User-provided dataset.")
        )
        data_start = meta.get("data_start") or record["data_start"]
        data_end = meta.get("data_end") or record["data_end"]
        source_provider = meta.get("source_provider") or record.get("source") or "Admin Upload"
        n_sites = int(meta.get("n_sites", record["n_sites"]))
        n_measurements = int(meta.get("n_measurements", record["n_measurements"]))
        n_ok = int(meta.get("n_ok", record["n_ok"]))
        n_suspect = int(meta.get("n_suspect", record["n_suspect"]))
        n_invalid = int(meta.get("n_invalid", record["n_invalid"]))
        file_md5 = meta.get("file_md5", record.get("file_md5", ""))
        loaded_at = meta.get("loaded_at", record["loaded_at"])
        if record.get("indicators_json"):
            try:
                parsed = json.loads(record["indicators_json"])
                if isinstance(parsed, list) and parsed:
                    indicators = parsed
            except json.JSONDecodeError:
                pass
    else:
        parquet_ok = False
        default_std = "gb3838"
        title = provenance.DATASET_TITLE
        doi = provenance.DATASET_DOI
        url = provenance.DATASET_URL
        citation = provenance.DATASET_CITATION
        license_note = provenance.DATASET_LICENSE_NOTE
        data_start = meta["data_start"]
        data_end = meta["data_end"]
        source_provider = meta["source_provider"]
        n_sites = int(meta["n_sites"])
        n_measurements = int(meta["n_measurements"])
        n_ok = int(meta["n_ok"])
        n_suspect = int(meta["n_suspect"])
        n_invalid = int(meta["n_invalid"])
        file_md5 = meta["file_md5"]
        loaded_at = meta["loaded_at"]

    return DatasetOut(
        dataset_id=ds_id,
        default_standard=default_std,
        indicators=indicators,
        parquet_available=parquet_ok,
        title=title,
        doi=doi,
        url=url,
        citation=citation,
        license_note=license_note,
        source_provider=source_provider,
        data_start=data_start,
        data_end=data_end,
        n_sites=n_sites,
        n_measurements=n_measurements,
        quality_counts=QualityCounts(ok=n_ok, suspect=n_suspect, invalid=n_invalid),
        file_md5=file_md5,
        loaded_at=loaded_at,
    )
