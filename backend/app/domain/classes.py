"""GB 3838-2002 single-factor water-quality class evaluation."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, Protocol, cast

from backend.app.domain.indicators import CLASS_LABELS, INDICATOR_CODES, INDICATORS

ClassLabel = Literal["I", "II", "III", "IV", "V", "worse_than_V"]
CLASS_ORDER: tuple[ClassLabel, ...] = ("I", "II", "III", "IV", "V", "worse_than_V")
CLASS_RANK: dict[ClassLabel, int] = {label: idx for idx, label in enumerate(CLASS_ORDER)}


class _IndicatorReading(Protocol):
    @property
    def value(self) -> float | None: ...

    @property
    def is_imputed(self) -> bool: ...


@dataclass(frozen=True)
class IndicatorValue:
    """Minimal indicator value for single-factor water-quality class evaluation."""

    value: float | None
    is_imputed: bool = False


@dataclass(frozen=True)
class WeekClass:
    """Single-factor water-quality class evaluated across a week's indicators."""

    water_class: ClassLabel | None
    deciding_indicator: str | None
    class_estimated: bool


def classify_indicator(code: str, value: float) -> ClassLabel:
    """Classify one measurement against GB 3838-2002 Table 1 limits."""
    spec = INDICATORS.get(code)
    if spec is None:
        raise ValueError(f"Unknown indicator {code!r}")
    if not math.isfinite(value):
        raise ValueError(f"Cannot classify non-finite value for indicator {code!r}")

    if spec.comparison == "within_range":
        assert spec.allowed_range is not None
        lo, hi = spec.allowed_range
        return "I" if lo <= value <= hi else "worse_than_V"

    assert spec.class_limits is not None
    if spec.comparison == "at_most":
        for label, limit in zip(CLASS_LABELS, spec.class_limits, strict=True):
            if value <= limit:
                return cast(ClassLabel, label)
        return "worse_than_V"

    if spec.comparison == "at_least":
        for label, limit in zip(CLASS_LABELS, spec.class_limits, strict=True):
            if value >= limit:
                return cast(ClassLabel, label)
        return "worse_than_V"

    raise ValueError(f"Unsupported comparison {spec.comparison!r} for indicator {code!r}")


def evaluate_week_class(values: Mapping[str, _IndicatorReading]) -> WeekClass:
    """Evaluate the worst GB 3838-2002 class among available indicators (single-factor rule)."""
    worst_class: ClassLabel | None = None
    worst_rank = -1
    deciding_indicator: str | None = None
    evaluated: list[_IndicatorReading] = []

    for code in INDICATOR_CODES:
        iv = values.get(code)
        if iv is None or iv.value is None:
            continue
        evaluated.append(iv)
        cls = classify_indicator(code, iv.value)
        rank = CLASS_RANK[cls]
        if rank > worst_rank:
            worst_rank = rank
            worst_class = cls
            deciding_indicator = code

    if worst_class is None:
        return WeekClass(water_class=None, deciding_indicator=None, class_estimated=False)

    return WeekClass(
        water_class=worst_class,
        deciding_indicator=deciding_indicator,
        class_estimated=any(iv.is_imputed for iv in evaluated),
    )
