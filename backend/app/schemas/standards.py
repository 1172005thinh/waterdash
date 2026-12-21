"""Pydantic schemas for multi-standard water quality evaluation & system config."""

from __future__ import annotations

from pydantic import BaseModel, Field

from backend.app.domain.standards.base import StandardId


class EvaluationOut(BaseModel):
    standard: StandardId
    score: float | None = None
    level_code: str | None = None
    level_rank: int | None = None
    level_label_en: str | None = None
    level_label_vi: str | None = None
    color_hex: str | None = None
    deciding_indicator: str | None = None
    is_poor: bool = False
    is_critical: bool = False
    estimated: bool = False
    partial: bool = False
    note: str | None = None


class LevelSpecOut(BaseModel):
    code: str
    rank: int
    label_en: str
    label_vi: str
    color_hex: str
    range_text: str
    usage_en: str
    usage_vi: str
    is_poor: bool = False
    is_critical: bool = False


class StandardOut(BaseModel):
    id: StandardId
    name: str
    short_name: str
    country: str
    url: str
    score_direction: str
    score_range: str
    description: str
    levels: list[LevelSpecOut]


class StandardList(BaseModel):
    data: list[StandardOut]


class AppConfigOut(BaseModel):
    active_dataset_id: str
    active_standard: StandardId
    vn_wqi_default_temp_c: float = Field(ge=0.0, le=45.0)
    vn_wqi_allow_partial: bool = True
    database_backend: str = Field(description="Active SQLAlchemy dialect (e.g. postgresql).")
    parquet_enabled: bool = True


class AppConfigUpdate(BaseModel):
    active_dataset_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    active_standard: StandardId | None = None
    vn_wqi_default_temp_c: float | None = Field(default=None, ge=0.0, le=45.0)
    vn_wqi_allow_partial: bool | None = None
