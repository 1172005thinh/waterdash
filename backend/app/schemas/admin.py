"""Pydantic schemas for Admin CSV cleaning, presets, and multi-dataset catalog."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.app.domain.cleaning import InvalidAction, NonNumericAction, TableFormat
from backend.app.domain.standards.base import StandardId


class ColumnRuleIn(BaseModel):
    column: str = Field(min_length=1, max_length=128)
    invalid_min: float | None = None
    invalid_max: float | None = None
    suspect_min: float | None = None
    suspect_max: float | None = None
    zero_is_suspect: bool = False
    invalid_action: InvalidAction = "null"


class CleaningConfigIn(BaseModel):
    format: TableFormat = "wide"
    site_id_col: str | None = None
    site_name_col: str | None = None
    date_col: str | None = None
    date_format: str = "auto"
    lon_col: str | None = None
    lat_col: str | None = None
    source_col: str | None = None
    indicator_col: str | None = None
    value_col: str | None = None
    value_columns: list[str] = Field(default_factory=list)
    rules: list[ColumnRuleIn] = Field(default_factory=list)
    drop_duplicates: bool = True
    dedup_keys: list[str] = Field(default_factory=list)
    strip_whitespace: bool = True
    coerce_non_numeric: NonNumericAction = "invalid"


class ColumnProfileOut(BaseModel):
    name: str
    inferred_type: Literal["numeric", "text"]
    non_empty: int
    missing: int
    unique: int
    min: float | None = None
    max: float | None = None
    canonical_indicator: str


class InspectOut(BaseModel):
    row_count: int
    column_count: int
    delimiter: str
    detected_format: TableFormat
    columns: list[ColumnProfileOut]
    suggested_mapping: dict[str, Any]
    suggested_rules: list[dict[str, Any]]
    sample_rows: list[dict[str, Any]]


class IssueSampleOut(BaseModel):
    row_number: int
    column: str
    raw_value: str
    flag: str
    reason: str


class CleaningReportOut(BaseModel):
    total_rows_in: int
    total_rows_out: int
    duplicates_removed: int
    invalid_date_rows_dropped: int
    invalid_value_rows_dropped: int
    counts: dict[str, int]
    by_column: dict[str, dict[str, int]]
    issue_samples: list[IssueSampleOut]


class IngestResponseOut(BaseModel):
    dataset_id: str
    name: str
    default_standard: StandardId
    n_sites: int
    n_measurements: int
    n_imputed: int
    data_start: str
    data_end: str
    indicators: list[str]
    parquet_path: str
    parquet_files: int
    report: CleaningReportOut


class RuleSetIn(BaseModel):
    rule_set_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=500)
    config: CleaningConfigIn


class RuleSetOut(BaseModel):
    rule_set_id: str
    name: str
    description: str
    config: CleaningConfigIn
    created_at: str
    updated_at: str


class RuleSetList(BaseModel):
    data: list[RuleSetOut]


class DatasetCatalogItem(BaseModel):
    dataset_id: str
    name: str
    description: str
    source: str
    citation: str
    default_standard: StandardId
    cadence: str
    data_start: str
    data_end: str
    indicators: list[str]
    n_sites: int
    n_measurements: int
    n_ok: int
    n_suspect: int
    n_invalid: int
    parquet_available: bool
    loaded_at: str


class DatasetCatalogOut(BaseModel):
    data: list[DatasetCatalogItem]
    active_dataset_id: str
