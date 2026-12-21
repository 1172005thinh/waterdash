from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domain.classes import ClassLabel
from backend.app.schemas.standards import EvaluationOut

AlertReason = Literal["worse_than_iii", "class_drop", "poor_quality", "quality_drop"]
AlertSeverity = Literal["warning", "critical"]


class AlertOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    site_id: str
    site_name: str
    date: date
    water_class: ClassLabel | None = Field(
        default=None, alias="class", serialization_alias="class"
    )
    deciding_indicator: str | None = None
    class_estimated: bool = False
    previous_date: date | None = None
    previous_class: ClassLabel | None = None
    evaluation: EvaluationOut | None = None
    previous_level: str | None = None
    previous_score: float | None = None
    reasons: list[AlertReason]
    severity: AlertSeverity
    is_active: bool


class AlertMeta(BaseModel):
    total: int
    critical: int
    warning: int
    as_of: date | None


class AlertList(BaseModel):
    data: list[AlertOut]
    meta: AlertMeta
