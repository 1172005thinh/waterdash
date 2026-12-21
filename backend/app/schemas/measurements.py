from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domain.classes import ClassLabel
from backend.app.domain.standards.base import StandardId
from backend.app.schemas.sites import IndicatorValue
from backend.app.schemas.standards import EvaluationOut


class WeekRow(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    date: date
    status: Literal["observed", "imputed", "missing"] = Field(
        description="observed = at least one real value; imputed = only gap-filled values; "
        "missing = nothing for this site in this week."
    )
    values: dict[str, IndicatorValue]
    water_class: ClassLabel | None = Field(
        default=None, alias="class", serialization_alias="class"
    )
    deciding_indicator: str | None = None
    class_estimated: bool = False
    evaluation: EvaluationOut | None = None


class SeriesMeta(BaseModel):
    dataset_id: str = "cnemc-weekly"
    standard: StandardId = "gb3838"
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
