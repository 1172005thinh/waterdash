from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.schemas.sites import IndicatorValue


class WeekRow(BaseModel):
    date: date
    status: Literal["observed", "missing"] = Field(
        description="missing = no measurement at all for this site in this week."
    )
    values: dict[str, IndicatorValue]


class SeriesMeta(BaseModel):
    site_id: str
    start: date | None = Field(description="First week returned; null when the range is empty.")
    end: date | None
    indicators: list[str]
    n_weeks: int
    n_missing_weeks: int


class WeeklySeries(BaseModel):
    data: list[WeekRow]
    meta: SeriesMeta
