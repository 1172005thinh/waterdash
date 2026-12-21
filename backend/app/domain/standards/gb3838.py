"""GB 3838-2002 adapter wrapping backend.app.domain.classes into StandardEvaluation."""

from __future__ import annotations

from collections.abc import Mapping

from backend.app.domain.classes import CLASS_RANK, evaluate_week_class
from backend.app.domain.indicators import GB3838_NAME, GB3838_URL
from backend.app.domain.standards.base import (
    EvaluationConfig,
    IndicatorReading,
    LevelSpec,
    StandardEvaluation,
)

GB3838_LEVELS: tuple[LevelSpec, ...] = (
    LevelSpec(
        code="I",
        rank=0,
        label_en="Class I",
        label_vi="Loại I",
        color_hex="#1d4ed8",
        range_text="Class I",
        usage_en="Headwaters, national nature reserves",
        usage_vi="Nguồn đầu nguồn, khu bảo tồn thiên nhiên",
    ),
    LevelSpec(
        code="II",
        rank=1,
        label_en="Class II",
        label_vi="Loại II",
        color_hex="#0ea5e9",
        range_text="Class II",
        usage_en="Primary drinking water protection zones",
        usage_vi="Vùng bảo vệ cấp nước sinh hoạt loại I",
    ),
    LevelSpec(
        code="III",
        rank=2,
        label_en="Class III",
        label_vi="Loại III",
        color_hex="#16a34a",
        range_text="Class III",
        usage_en="Secondary drinking supply, fisheries, swimming",
        usage_vi="Sinh hoạt (sau xử lý), nuôi trồng thủy sản, bơi lội",
    ),
    LevelSpec(
        code="IV",
        rank=3,
        label_en="Class IV",
        label_vi="Loại IV",
        color_hex="#eab308",
        range_text="Class IV",
        usage_en="General industrial water use",
        usage_vi="Nước phục vụ công nghiệp",
        is_poor=True,
    ),
    LevelSpec(
        code="V",
        rank=4,
        label_en="Class V",
        label_vi="Loại V",
        color_hex="#f97316",
        range_text="Class V",
        usage_en="Agricultural irrigation and landscape",
        usage_vi="Nông nghiệp và cảnh quan",
        is_poor=True,
        is_critical=True,
    ),
    LevelSpec(
        code="worse_than_V",
        rank=5,
        label_en="Worse than V",
        label_vi="Kém hơn V",
        color_hex="#dc2626",
        range_text="> V",
        usage_en="Exceeds Class V limits (heavily polluted)",
        usage_vi="Vượt ngưỡng loại V (ô nhiễm nặng)",
        is_poor=True,
        is_critical=True,
    ),
)

_LEVEL_BY_CODE = {lvl.code: lvl for lvl in GB3838_LEVELS}


def evaluate_gb3838(
    values: Mapping[str, IndicatorReading],
    _config: EvaluationConfig,
) -> StandardEvaluation:
    wc = evaluate_week_class(values)
    if wc.water_class is None:
        return StandardEvaluation(
            standard="gb3838",
            score=None,
            level_code=None,
            level_rank=None,
            level_label_en=None,
            level_label_vi=None,
            color_hex=None,
            deciding_indicator=None,
            estimated=wc.class_estimated,
            partial=False,
            note=None,
        )
    level = _LEVEL_BY_CODE[wc.water_class]
    return StandardEvaluation(
        standard="gb3838",
        score=None,
        level_code=level.code,
        level_rank=CLASS_RANK[wc.water_class],
        level_label_en=level.label_en,
        level_label_vi=level.label_vi,
        color_hex=level.color_hex,
        deciding_indicator=wc.deciding_indicator,
        is_poor=level.is_poor,
        is_critical=level.is_critical,
        estimated=wc.class_estimated,
        partial=False,
        note=None,
    )


__all__ = ["GB3838_LEVELS", "GB3838_NAME", "GB3838_URL", "evaluate_gb3838"]
