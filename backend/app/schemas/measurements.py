from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from backend.app.schemas.sites import IndicatorValue


class WeekRow(BaseModel):
    date: date
    status: Literal["observed", "imputed", "missing"] = Field(
        description="observed = at least one real value; imputed = only gap-filled values; "
        "missing = nothing for this site in this week."
    )
    values: dict[str, IndicatorValue]


class SeriesMeta(BaseModel):
    site_id: str
    start: date | None = Field(description="First week returned; null when the range is empty.")
    end: date | None
    indicators: list[str]
    n_weeks: int
    n_missing_weeks: int
    n_imputed_values: int


class WeeklySeries(BaseModel):
    data: list[WeekRow]
    meta: SeriesMeta
