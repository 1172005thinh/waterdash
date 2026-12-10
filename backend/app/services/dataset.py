from __future__ import annotations

import sqlite3

from backend.app.domain import dataset as provenance
from backend.app.errors import ServiceUnavailableError
from backend.app.repositories import dataset as dataset_repo
from backend.app.schemas.dataset import DatasetOut, QualityCounts


def get_dataset(conn: sqlite3.Connection) -> DatasetOut:
    meta = dataset_repo.get_meta(conn)
    if "data_end" not in meta:
        raise ServiceUnavailableError("Dataset metadata missing; re-run the ETL script.")
    return DatasetOut(
        title=provenance.DATASET_TITLE,
        doi=provenance.DATASET_DOI,
        url=provenance.DATASET_URL,
        citation=provenance.DATASET_CITATION,
        license_note=provenance.DATASET_LICENSE_NOTE,
        source_provider=meta["source_provider"],
        data_start=meta["data_start"],
        data_end=meta["data_end"],
        n_sites=int(meta["n_sites"]),
        n_measurements=int(meta["n_measurements"]),
        quality_counts=QualityCounts(
            ok=int(meta["n_ok"]), suspect=int(meta["n_suspect"]), invalid=int(meta["n_invalid"])
        ),
        file_md5=meta["file_md5"],
        loaded_at=meta["loaded_at"],
    )
