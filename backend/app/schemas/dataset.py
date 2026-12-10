from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field


class QualityCounts(BaseModel):
    ok: int
    suspect: int
    invalid: int


class DatasetOut(BaseModel):
    title: str
    doi: str
    url: str
    citation: str
    license_note: str
    source_provider: str
    data_start: date
    data_end: date = Field(description="Latest week in the data; the dashboard's 'current' week.")
    n_sites: int
    n_measurements: int
    quality_counts: QualityCounts
    file_md5: str
    loaded_at: datetime
