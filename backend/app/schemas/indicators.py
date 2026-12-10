from __future__ import annotations

from pydantic import BaseModel, Field

from backend.app.domain.indicators import Comparison, Indicator


class QualityRules(BaseModel):
    """Project cleaning thresholds (not part of GB 3838)."""

    invalid_min: float | None
    invalid_max: float | None
    suspect_min: float | None
    suspect_max: float | None
    zero_is_suspect: bool


class IndicatorOut(BaseModel):
    code: Indicator
    name: str
    unit: str
    description: str
    comparison: Comparison = Field(
        description="How class limits apply: value at_most / at_least the limit, or within_range."
    )
    class_limits: dict[str, float] | None = Field(
        description="GB 3838-2002 limit per class I..V (null for pH)."
    )
    allowed_range: tuple[float, float] | None = Field(
        description="Allowed range for every class (pH only)."
    )
    note: str | None
    quality_rules: QualityRules


class StandardRef(BaseModel):
    name: str
    url: str
    evaluation: str


class IndicatorList(BaseModel):
    data: list[IndicatorOut]
    standard: StandardRef
