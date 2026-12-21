"""Strategy dispatcher for multi-standard water quality evaluation (VN_WQI, AWQI, GB 3838)."""

from __future__ import annotations

from collections.abc import Mapping

from backend.app.domain.standards.awqi import (
    AWQI_LEVELS,
    AWQI_NAME,
    AWQI_URL,
    evaluate_awqi,
)
from backend.app.domain.standards.base import (
    STANDARD_IDS,
    EvaluationConfig,
    IndicatorReading,
    LevelSpec,
    StandardEvaluation,
    StandardId,
    canonical_indicator,
)
from backend.app.domain.standards.gb3838 import (
    GB3838_LEVELS,
    GB3838_NAME,
    GB3838_URL,
    evaluate_gb3838,
)
from backend.app.domain.standards.vn_wqi import (
    VN_WQI_LEVELS,
    VN_WQI_NAME,
    VN_WQI_URL,
    evaluate_vn_wqi,
)

_EVALUATORS = {
    "vn_wqi": evaluate_vn_wqi,
    "awqi": evaluate_awqi,
    "gb3838": evaluate_gb3838,
}

_LEVELS_MAP: dict[StandardId, tuple[LevelSpec, ...]] = {
    "vn_wqi": VN_WQI_LEVELS,
    "awqi": AWQI_LEVELS,
    "gb3838": GB3838_LEVELS,
}


def evaluate_water_quality(
    values: Mapping[str, IndicatorReading],
    config: EvaluationConfig,
) -> StandardEvaluation:
    """Dispatch water-quality evaluation to the configured standard strategy."""
    fn = _EVALUATORS.get(config.standard)
    if fn is None:
        raise ValueError(f"Unsupported standard {config.standard!r}; choose from {STANDARD_IDS}")
    return fn(values, config)


def levels_for_standard(standard: StandardId) -> tuple[LevelSpec, ...]:
    return _LEVELS_MAP[standard]


def list_standards_catalog() -> list[dict]:
    """Metadata + color scales for all supported evaluation standards."""
    catalog = [
        {
            "id": "vn_wqi",
            "name": VN_WQI_NAME,
            "short_name": "VN_WQI (1460/QĐ-TCMT)",
            "country": "Vietnam",
            "url": VN_WQI_URL,
            "score_direction": "higher_is_better",
            "score_range": "0 – 100",
            "description": (
                "Official Vietnam surface water quality index (Decision 1460/QD-TCMT, 2019). "
                "Requires >= 3 of 5 parameter groups including Group IV (>= 3 parameters) and "
                "water temperature for DO% saturation; supports transparent partial mode when "
                "applied to smaller datasets."
            ),
            "levels": [
                {
                    "code": lvl.code,
                    "rank": lvl.rank,
                    "label_en": lvl.label_en,
                    "label_vi": lvl.label_vi,
                    "color_hex": lvl.color_hex,
                    "range_text": lvl.range_text,
                    "usage_en": lvl.usage_en,
                    "usage_vi": lvl.usage_vi,
                    "is_poor": lvl.is_poor,
                    "is_critical": lvl.is_critical,
                }
                for lvl in VN_WQI_LEVELS
            ],
        },
        {
            "id": "awqi",
            "name": AWQI_NAME,
            "short_name": "AWQI (QCVN 08)",
            "country": "Vietnam / International",
            "url": AWQI_URL,
            "score_direction": "lower_is_better",
            "score_range": "0 – 100+",
            "description": (
                "Weighted Arithmetic Water Quality Index calibrated to QCVN 08:2023/BTNMT "
                "permissible limits. Works on any non-empty subset of supported indicators "
                "(including 4-indicator datasets)."
            ),
            "levels": [
                {
                    "code": lvl.code,
                    "rank": lvl.rank,
                    "label_en": lvl.label_en,
                    "label_vi": lvl.label_vi,
                    "color_hex": lvl.color_hex,
                    "range_text": lvl.range_text,
                    "usage_en": lvl.usage_en,
                    "usage_vi": lvl.usage_vi,
                    "is_poor": lvl.is_poor,
                    "is_critical": lvl.is_critical,
                }
                for lvl in AWQI_LEVELS
            ],
        },
        {
            "id": "gb3838",
            "name": GB3838_NAME,
            "short_name": "GB 3838-2002",
            "country": "China",
            "url": GB3838_URL,
            "score_direction": "class_only",
            "score_range": "Class I – > V",
            "description": (
                "China surface water quality standard (GB 3838-2002 Table 1) with single-factor "
                "evaluation: the worst measured indicator decides the station class."
            ),
            "levels": [
                {
                    "code": lvl.code,
                    "rank": lvl.rank,
                    "label_en": lvl.label_en,
                    "label_vi": lvl.label_vi,
                    "color_hex": lvl.color_hex,
                    "range_text": lvl.range_text,
                    "usage_en": lvl.usage_en,
                    "usage_vi": lvl.usage_vi,
                    "is_poor": lvl.is_poor,
                    "is_critical": lvl.is_critical,
                }
                for lvl in GB3838_LEVELS
            ],
        },
    ]
    return catalog


__all__ = [
    "STANDARD_IDS",
    "EvaluationConfig",
    "IndicatorReading",
    "LevelSpec",
    "StandardEvaluation",
    "StandardId",
    "canonical_indicator",
    "evaluate_water_quality",
    "levels_for_standard",
    "list_standards_catalog",
]
