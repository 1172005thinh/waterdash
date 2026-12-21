from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.domain.classes import ClassLabel
from backend.app.schemas.common import PageMeta
from backend.app.schemas.forecasts import ForecastOut
from backend.app.schemas.standards import EvaluationOut

ValueFlag = Literal["ok", "suspect", "invalid", "missing"]


class IndicatorValue(BaseModel):
    value: float | None = Field(
        description="Real (cleaned) or gap-filled value; null when nothing usable exists."
    )
    quality_flag: ValueFlag = Field(
        description="Quality of the real measurement; for filled values, why filling was needed."
    )
    is_imputed: bool
    impute_method: str | None = Field(
        default=None, description="Gap-filling method when is_imputed is true."
    )


class SiteOut(BaseModel):
    site_id: str
    name: str
    longitude: float
    latitude: float
    source: str
    first_date: date
    last_date: date
    n_weeks: int = Field(description="Weeks with at least one measurement.")
    is_active: bool = Field(description="True when the site reports in the dataset's last week.")
    latest_class: ClassLabel | None = None
    latest_deciding_indicator: str | None = None
    latest_class_estimated: bool = False
    latest_evaluation: EvaluationOut | None = None


class SiteList(BaseModel):
    data: list[SiteOut]
    meta: PageMeta


class LatestWeek(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    date: date
    values: dict[str, IndicatorValue]
    water_class: ClassLabel | None = Field(
        default=None, alias="class", serialization_alias="class"
    )
    deciding_indicator: str | None = None
    class_estimated: bool = False
    evaluation: EvaluationOut | None = None


class SiteDetail(SiteOut):
    latest: LatestWeek | None
    forecast: ForecastOut | None = None
