"""Water-quality indicator metadata, GB 3838-2002 limits and data-cleaning rules."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

Indicator = Literal["CODMn", "NH4N", "DO", "pH"]
QualityFlag = Literal["ok", "suspect", "invalid"]
Comparison = Literal["at_most", "at_least", "within_range"]

CLASS_LABELS: tuple[str, ...] = ("I", "II", "III", "IV", "V")

# Verified against the official scan of GB 3838-2002, Table 1 and clause 5.1
# (single-factor evaluation), published by the Ministry of Ecology and Environment.
GB3838_NAME = "GB 3838-2002 Environmental quality standards for surface water, Table 1"
GB3838_URL = (
    "https://www.mee.gov.cn/ywgz/fgbz/bz/bzwb/shjbh/shjzlbz/200206/W020061027509896672057.pdf"
)


@dataclass(frozen=True)
class IndicatorSpec:
    """Static description of one weekly indicator.

    Cleaning thresholds are project choices (physical plausibility + observed
    distribution of the CNEMC weekly data), not part of GB 3838.
    """

    code: Indicator
    name: str
    unit: str
    description: str
    comparison: Comparison
    class_limits: tuple[float, ...] | None = None
    allowed_range: tuple[float, float] | None = None
    note: str | None = None
    invalid_min: float | None = None
    invalid_max: float | None = None
    suspect_min: float | None = None
    suspect_max: float | None = None
    zero_is_suspect: bool = False

    def quality_flag(self, value: float) -> QualityFlag:
        """Classify a raw measurement as ok, suspect (kept) or invalid (dropped)."""
        if math.isnan(value):
            return "invalid"
        if (self.invalid_min is not None and value < self.invalid_min) or (
            self.invalid_max is not None and value > self.invalid_max
        ):
            return "invalid"
        if (
            (self.zero_is_suspect and value == 0)
            or (self.suspect_min is not None and value < self.suspect_min)
            or (self.suspect_max is not None and value > self.suspect_max)
        ):
            return "suspect"
        return "ok"


INDICATORS: dict[str, IndicatorSpec] = {
    "CODMn": IndicatorSpec(
        code="CODMn",
        name="Permanganate index (CODMn)",
        unit="mg/L",
        description="Organic pollution load; lower is better.",
        comparison="at_most",
        class_limits=(2.0, 4.0, 6.0, 10.0, 15.0),
        invalid_min=0.0,
        suspect_max=50.0,
        zero_is_suspect=True,
    ),
    "NH4N": IndicatorSpec(
        code="NH4N",
        name="Ammonia nitrogen (NH3-N)",
        unit="mg/L",
        description="Nutrient / sewage pollution; lower is better.",
        comparison="at_most",
        class_limits=(0.15, 0.5, 1.0, 1.5, 2.0),
        invalid_min=0.0,
        invalid_max=100.0,
        suspect_max=30.0,
    ),
    "DO": IndicatorSpec(
        code="DO",
        name="Dissolved oxygen",
        unit="mg/L",
        description="Oxygen available to aquatic life; higher is better.",
        comparison="at_least",
        class_limits=(7.5, 6.0, 5.0, 3.0, 2.0),
        note="Class I is 90% saturation or 7.5 mg/L; 7.5 mg/L is used here.",
        invalid_min=0.0,
        invalid_max=25.0,
        suspect_max=20.0,
        zero_is_suspect=True,
    ),
    "pH": IndicatorSpec(
        code="pH",
        name="pH",
        unit="",
        description="Acidity; the standard allows 6-9 for every class.",
        comparison="within_range",
        allowed_range=(6.0, 9.0),
        invalid_min=2.0,
        invalid_max=13.0,
        suspect_min=5.0,
        suspect_max=10.0,
    ),
}

INDICATOR_CODES: tuple[str, ...] = tuple(INDICATORS)
