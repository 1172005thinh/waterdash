from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domain.classes import ClassLabel

AlertReason = Literal["worse_than_iii", "class_drop"]
AlertSeverity = Literal["warning", "critical"]


class AlertOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    site_id: str
    site_name: str
    date: date
    water_class: ClassLabel = Field(alias="class", serialization_alias="class")
    deciding_indicator: str
    class_estimated: bool
    previous_date: date | None
    previous_class: ClassLabel | None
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
