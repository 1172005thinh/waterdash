"""Weighted Arithmetic Water Quality Index (AWQI) calibrated to QCVN 08:2023/BTNMT."""

from __future__ import annotations

import math
from collections.abc import Mapping

from backend.app.domain.standards.base import (
    EvaluationConfig,
    IndicatorReading,
    LevelSpec,
    StandardEvaluation,
    normalize_readings,
)

AWQI_NAME = "AWQI — Weighted Arithmetic Water Quality Index (QCVN 08:2023/BTNMT thresholds)"
AWQI_URL = "https://monre.gov.vn/"

AWQI_LEVELS: tuple[LevelSpec, ...] = (
    LevelSpec(
        code="excellent",
        rank=0,
        label_en="Excellent",
        label_vi="Rất tốt",
        color_hex="#0077cc",
        range_text="0 – 25",
        usage_en="Clean water suitable for drinking supply and conservation",
        usage_vi="Nước rất sạch, phù hợp cấp nước sinh hoạt và bảo tồn",
    ),
    LevelSpec(
        code="good",
        rank=1,
        label_en="Good",
        label_vi="Tốt",
        color_hex="#22c55e",
        range_text="26 – 50",
        usage_en="Good quality for domestic supply (with treatment) and aquaculture",
        usage_vi="Chất lượng tốt, cấp sinh hoạt (sau xử lý) và nuôi trồng thủy sản",
    ),
    LevelSpec(
        code="poor",
        rank=2,
        label_en="Poor",
        label_vi="Kém",
        color_hex="#eab308",
        range_text="51 – 75",
        usage_en="Irrigation and industrial use; needs treatment",
        usage_vi="Tưới tiêu, công nghiệp; cần xử lý",
        is_poor=True,
    ),
    LevelSpec(
        code="very_poor",
        rank=3,
        label_en="Very Poor",
        label_vi="Rất kém",
        color_hex="#f97316",
        range_text="76 – 100",
        usage_en="Restricted to irrigation / waterway transport after treatment",
        usage_vi="Hạn chế sử dụng, ô nhiễm rõ rệt",
        is_poor=True,
        is_critical=True,
    ),
    LevelSpec(
        code="unsuitable",
        rank=4,
        label_en="Unsuitable",
        label_vi="Không phù hợp",
        color_hex="#ef4444",
        range_text="> 100",
        usage_en="Unsuitable for domestic use; proper treatment required",
        usage_vi="Không đạt yêu cầu sử dụng, ô nhiễm nặng",
        is_poor=True,
        is_critical=True,
    ),
)

# Permissible standard limits S_i (QCVN 08:2023/BTNMT surface water level B reference)
# and ideal values V_i0.
AWQI_LIMITS: dict[str, tuple[float, float]] = {
    # canonical_code: (S_i, V_i0)
    "pH": (8.5, 7.0),
    "DO": (5.0, 14.6),
    "CODMn": (6.0, 0.0),
    "COD": (15.0, 0.0),
    "BOD5": (6.0, 0.0),
    "TOC": (6.0, 0.0),
    "NH4N": (0.3, 0.0),
    "NO3N": (5.0, 0.0),
    "NO2N": (0.05, 0.0),
    "PO4P": (0.2, 0.0),
    "TSS": (50.0, 0.0),
    "Coliform": (5000.0, 0.0),
    "Ecoli": (50.0, 0.0),
}


def rating_for_awqi(score: float) -> LevelSpec:
    if score <= 25.0:
        return AWQI_LEVELS[0]
    if score <= 50.0:
        return AWQI_LEVELS[1]
    if score <= 75.0:
        return AWQI_LEVELS[2]
    if score <= 100.0:
        return AWQI_LEVELS[3]
    return AWQI_LEVELS[4]


def _quality_rating_qi(code: str, value: float, std_limit: float, ideal: float) -> float:
    if code == "pH":
        # Symmetric permissible band [6.0, 8.5] around neutral ideal 7.0.
        bound = 6.0 if value < 7.0 else 8.5
        return 100.0 * abs(value - 7.0) / abs(bound - 7.0)
    if code == "DO":
        if value >= ideal:
            return 0.0
        return 100.0 * abs(value - ideal) / abs(std_limit - ideal)
    if value <= ideal:
        return 0.0
    return 100.0 * (value - ideal) / (std_limit - ideal)


def evaluate_awqi(
    values: Mapping[str, IndicatorReading],
    _config: EvaluationConfig,
) -> StandardEvaluation:
    """Compute Weighted Arithmetic WQI on any non-empty subset of supported indicators."""
    norm = normalize_readings(values)
    usable: list[tuple[str, float, float, float, str]] = []
    estimated = False

    for canon, (val, imp, orig) in norm.items():
        if canon not in AWQI_LIMITS or not math.isfinite(val):
            continue
        std_limit, ideal = AWQI_LIMITS[canon]
        usable.append((canon, val, std_limit, ideal, orig))
        estimated = estimated or imp

    if not usable:
        return StandardEvaluation(
            standard="awqi",
            score=None,
            level_code=None,
            level_rank=None,
            level_label_en=None,
            level_label_vi=None,
            color_hex=None,
            deciding_indicator=None,
            estimated=estimated,
            partial=True,
            note="No AWQI-supported indicators available",
        )

    inv_sum = sum(1.0 / s_i for _, _, s_i, _, _ in usable)
    k_const = 1.0 / inv_sum

    contributions: list[tuple[float, str]] = []
    total = 0.0
    for canon, val, std_limit, ideal, orig in usable:
        w_i = k_const / std_limit
        q_i = _quality_rating_qi(canon, val, std_limit, ideal)
        contrib = w_i * q_i
        total += contrib
        contributions.append((contrib, orig))

    score = round(total, 1)
    level = rating_for_awqi(score)
    deciding = max(contributions, key=lambda item: item[0])[1]

    return StandardEvaluation(
        standard="awqi",
        score=score,
        level_code=level.code,
        level_rank=level.rank,
        level_label_en=level.label_en,
        level_label_vi=level.label_vi,
        color_hex=level.color_hex,
        deciding_indicator=deciding,
        is_poor=level.is_poor,
        is_critical=level.is_critical,
        estimated=estimated,
        partial=False,
        note=None,
    )
