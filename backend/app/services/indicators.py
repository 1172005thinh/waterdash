from __future__ import annotations

from backend.app.domain.indicators import CLASS_LABELS, GB3838_NAME, GB3838_URL, INDICATORS
from backend.app.schemas.indicators import IndicatorList, IndicatorOut, QualityRules, StandardRef


def list_indicators() -> IndicatorList:
    return IndicatorList(
        data=[
            IndicatorOut(
                code=spec.code,
                name=spec.name,
                unit=spec.unit,
                description=spec.description,
                comparison=spec.comparison,
                class_limits=(
                    dict(zip(CLASS_LABELS, spec.class_limits, strict=True))
                    if spec.class_limits
                    else None
                ),
                allowed_range=spec.allowed_range,
                note=spec.note,
                quality_rules=QualityRules(
                    invalid_min=spec.invalid_min,
                    invalid_max=spec.invalid_max,
                    suspect_min=spec.suspect_min,
                    suspect_max=spec.suspect_max,
                    zero_is_suspect=spec.zero_is_suspect,
                ),
            )
            for spec in INDICATORS.values()
        ],
        standard=StandardRef(
            name=GB3838_NAME,
            url=GB3838_URL,
            evaluation="Single-factor evaluation (clause 5.1): a sample's class is the worst "
            "class among its indicators.",
        ),
    )
