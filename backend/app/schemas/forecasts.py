"""Response schemas for precomputed single-indicator forecasts."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from backend.app.domain.classes import ClassLabel
from backend.app.domain.indicators import Indicator


class ForecastOut(BaseModel):
    """One-week-ahead forecast for a single indicator at one monitoring site."""

    site_id: str
    site_name: str
    indicator: Indicator
    last_observation_date: date
    forecast_date: date
    last_value: float | None
    predicted_value: float
    predicted_class: ClassLabel
    model_name: str
    created_at: str
    is_stale: bool
    weeks_behind_dataset: int


class ForecastMeta(BaseModel):
    """Metadata describing the returned forecast collection."""

    total: int
    indicator: Indicator
    model_name: str | None
    data_end: date | None
    available: bool


class ForecastList(BaseModel):
    """Forecast list response envelope."""

    data: list[ForecastOut]
    meta: ForecastMeta
