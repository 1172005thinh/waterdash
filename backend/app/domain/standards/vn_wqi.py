"""Vietnam Water Quality Index (VN_WQI) per Decision 1460/QD-TCMT (12/11/2019)."""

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

VN_WQI_NAME = "VN_WQI — Decision 1460/QD-TCMT (Vietnam Environment Administration, 2019)"
VN_WQI_URL = "https://thuvienphapluat.vn/van-ban/Tai-nguyen-Moi-truong/Quyet-dinh-1460-QD-TCMT-2019-Huong-dan-ky-thuat-tinh-toan-va-cong-bo-chi-so-chat-luong-nuoc-431545.aspx"

VN_WQI_LEVELS: tuple[LevelSpec, ...] = (
    LevelSpec(
        code="very_good",
        rank=0,
        label_en="Very Good",
        label_vi="Rất tốt",
        color_hex="#0077cc",
        range_text="91 – 100",
        usage_en="Good for domestic water supply",
        usage_vi="Sử dụng tốt cho mục đích cấp nước sinh hoạt",
    ),
    LevelSpec(
        code="good",
        rank=1,
        label_en="Good",
        label_vi="Tốt",
        color_hex="#22c55e",
        range_text="76 – 90",
        usage_en="Domestic water supply with appropriate treatment",
        usage_vi="Cấp nước sinh hoạt nhưng cần biện pháp xử lý phù hợp",
    ),
    LevelSpec(
        code="medium",
        rank=2,
        label_en="Medium",
        label_vi="Trung bình",
        color_hex="#eab308",
        range_text="51 – 75",
        usage_en="Irrigation and equivalent uses",
        usage_vi="Sử dụng cho mục đích tưới tiêu và tương đương",
    ),
    LevelSpec(
        code="poor",
        rank=3,
        label_en="Poor",
        label_vi="Xấu",
        color_hex="#f97316",
        range_text="26 – 50",
        usage_en="Waterway transport and equivalent uses",
        usage_vi="Sử dụng cho giao thông thủy và tương đương",
        is_poor=True,
    ),
    LevelSpec(
        code="very_poor",
        rank=4,
        label_en="Heavy Pollution",
        label_vi="Kém (Ô nhiễm nặng)",
        color_hex="#ef4444",
        range_text="10 – 25",
        usage_en="Heavily polluted; requires future remediation",
        usage_vi="Nước ô nhiễm nặng, cần biện pháp xử lý",
        is_poor=True,
        is_critical=True,
    ),
    LevelSpec(
        code="hazardous",
        rank=5,
        label_en="Very Heavy Pollution",
        label_vi="Ô nhiễm rất nặng",
        color_hex="#78350f",
        range_text="< 10",
        usage_en="Unsuitable; severe pollution",
        usage_vi="Nước ô nhiễm rất nặng, không sử dụng được",
        is_poor=True,
        is_critical=True,
    ),
)

# Table 1 of Decision 1460/QD-TCMT: decreasing quality (higher concentration -> lower q_i).
# Each entry is a list of (BP_i, q_i) breakpoints sorted by ascending BP_i.
_DECREASING_TABLES: dict[str, tuple[tuple[float, float], ...]] = {
    "BOD5": ((4.0, 100.0), (6.0, 75.0), (15.0, 50.0), (25.0, 25.0), (50.0, 10.0)),
    "COD": ((10.0, 100.0), (15.0, 75.0), (30.0, 50.0), (50.0, 25.0), (150.0, 10.0)),
    "TOC": ((4.0, 100.0), (6.0, 75.0), (15.0, 50.0), (25.0, 25.0), (50.0, 10.0)),
    "NH4N": ((0.3, 75.0), (0.9, 50.0), (5.0, 25.0)),
    "NO3N": ((2.0, 100.0), (5.0, 75.0), (10.0, 50.0), (15.0, 25.0)),
    "PO4P": ((0.1, 100.0), (0.2, 75.0), (0.3, 50.0), (0.5, 25.0), (4.0, 10.0)),
    "Coliform": ((2500.0, 100.0), (5000.0, 75.0), (7500.0, 50.0), (10000.0, 25.0)),
    "Ecoli": ((20.0, 100.0), (50.0, 75.0), (100.0, 50.0), (200.0, 25.0)),
}

_GROUP_IV_CODES = frozenset(("DO", "BOD5", "COD", "TOC", "NH4N", "NO3N", "NO2N", "PO4P"))
_GROUP_V_CODES = frozenset(("Coliform", "Ecoli"))


def do_saturation_mg_l(temp_c: float) -> float:
    """Saturated dissolved oxygen (mg/L) at water temperature T (°C) per Decision 1460."""
    return 14.652 - 0.41022 * temp_c + 0.0079910 * (temp_c**2) - 0.000077774 * (temp_c**3)


def wqi_ph(ph: float) -> float:
    """Table 4 of Decision 1460/QD-TCMT for Group I (pH)."""
    if 6.0 <= ph <= 8.5:
        return 100.0
    if 5.5 < ph < 6.0:
        return ((100.0 - 50.0) / (6.0 - 5.5)) * (ph - 5.5) + 50.0
    if 8.5 < ph < 9.0:
        return ((100.0 - 50.0) / (9.0 - 8.5)) * (9.0 - ph) + 50.0
    if ph == 5.5 or ph == 9.0:
        return 50.0
    return 10.0


def wqi_do_percent(do_pct: float) -> float:
    """Table 3 of Decision 1460/QD-TCMT for DO (% saturation)."""
    if do_pct < 20.0 or do_pct > 200.0:
        return 10.0
    if 88.0 <= do_pct <= 112.0:
        return 100.0
    if do_pct < 88.0:
        # Ascending branch: (20->25, 50->50, 75->75, 88->100)
        pts = ((20.0, 25.0), (50.0, 50.0), (75.0, 75.0), (88.0, 100.0))
        for (x0, y0), (x1, y1) in zip(pts, pts[1:], strict=False):
            if x0 <= do_pct <= x1:
                return ((y1 - y0) / (x1 - x0)) * (do_pct - x0) + y0
        return 10.0
    # Descending branch: (112->100, 125->75, 150->50, 200->25)
    pts_hi = ((112.0, 100.0), (125.0, 75.0), (150.0, 50.0), (200.0, 25.0))
    for (x0, y0), (x1, y1) in zip(pts_hi, pts_hi[1:], strict=False):
        if x0 <= do_pct <= x1:
            return ((y0 - y1) / (x1 - x0)) * (x1 - do_pct) + y1
    return 10.0


def _interp_decreasing(code: str, value: float) -> float:
    """Formula 1 of Decision 1460/QD-TCMT for indicators where higher concentration is worse."""
    if code == "NO2N":
        return 100.0 if value <= 0.05 else 10.0
    if code == "NH4N":
        if value < 0.3:
            return 100.0
        if value == 0.3:
            return 75.0
        if value > 5.0:
            return 10.0
    table = _DECREASING_TABLES[code]
    first_bp, first_q = table[0]
    last_bp, last_q = table[-1]
    if value <= first_bp:
        return first_q
    if value > last_bp:
        return 10.0
    if value == last_bp:
        return last_q
    for (bp0, q0), (bp1, q1) in zip(table, table[1:], strict=False):
        if bp0 <= value <= bp1:
            if bp1 == bp0:
                return q1
            return ((q0 - q1) / (bp1 - bp0)) * (bp1 - value) + q1
    return 10.0


def rating_for_vn_wqi(score: float) -> LevelSpec:
    rounded = round(score, 1)
    if rounded >= 91.0:
        return VN_WQI_LEVELS[0]
    if rounded >= 76.0:
        return VN_WQI_LEVELS[1]
    if rounded >= 51.0:
        return VN_WQI_LEVELS[2]
    if rounded >= 26.0:
        return VN_WQI_LEVELS[3]
    if rounded >= 10.0:
        return VN_WQI_LEVELS[4]
    return VN_WQI_LEVELS[5]


def evaluate_vn_wqi(
    values: Mapping[str, IndicatorReading],
    config: EvaluationConfig,
) -> StandardEvaluation:
    """Evaluate VN_WQI per Decision 1460/QD-TCMT with explicit strict vs partial transparency."""
    norm = normalize_readings(values)
    notes: list[str] = []
    partial = False
    estimated = False

    # Group I: pH
    group_i: float | None = None
    sub_indices: dict[str, tuple[float, str]] = {}  # canon -> (sub_wqi, original_code)
    if "pH" in norm:
        val, imp, orig = norm["pH"]
        if math.isfinite(val):
            group_i = wqi_ph(val)
            sub_indices["pH"] = (group_i, orig)
            estimated = estimated or imp

    # Temperature for DO % saturation
    if "Temp" in norm and math.isfinite(norm["Temp"][0]):
        temp_c = norm["Temp"][0]
        estimated = estimated or norm["Temp"][1]
        temp_assumed = False
    else:
        temp_c = config.default_temp_c
        temp_assumed = True

    # Group IV: organic & nutrient indicators (explicitly exclude CODMn; QD 1460 uses COD)
    group_iv: dict[str, float] = {}
    if "DO" in norm and math.isfinite(norm["DO"][0]):
        do_val, imp, orig = norm["DO"]
        do_sat = do_saturation_mg_l(temp_c)
        if do_sat > 0:
            pct = (do_val / do_sat) * 100.0
            si = wqi_do_percent(pct)
            group_iv["DO"] = si
            sub_indices["DO"] = (si, orig)
            estimated = estimated or imp
            if temp_assumed:
                partial = True
                notes.append(f"Temp missing (assumed {temp_c:g}°C for DO%)")

    for code in _GROUP_IV_CODES - {"DO"}:
        if code in norm and math.isfinite(norm[code][0]):
            val, imp, orig = norm[code]
            si = _interp_decreasing(code, val)
            group_iv[code] = si
            sub_indices[code] = (si, orig)
            estimated = estimated or imp

    if "CODMn" in norm and "COD" not in norm:
        notes.append("CODMn excluded (QD 1460 requires COD, not CODMn)")

    # Group V: microbiological indicators
    group_v: dict[str, float] = {}
    for code in _GROUP_V_CODES:
        if code in norm and math.isfinite(norm[code][0]):
            val, imp, orig = norm[code]
            si = _interp_decreasing(code, val)
            group_v[code] = si
            sub_indices[code] = (si, orig)
            estimated = estimated or imp

    present_groups: list[str] = []
    if group_i is not None:
        present_groups.append("I")
    if group_iv:
        present_groups.append("IV")
    if group_v:
        present_groups.append("V")

    # Official QD 1460 minimum requirements check: >= 3 groups AND Group IV >= 3 params.
    if len(present_groups) < 3:
        partial = True
        notes.append(f"Only {len(present_groups)}/5 groups present (QD 1460 requires >= 3)")
    if len(group_iv) < 3:
        partial = True
        notes.append(f"Group IV has {len(group_iv)} params (QD 1460 requires >= 3)")

    if not sub_indices or (partial and not config.allow_partial):
        return StandardEvaluation(
            standard="vn_wqi",
            score=None,
            level_code=None,
            level_rank=None,
            level_label_en=None,
            level_label_vi=None,
            color_hex=None,
            deciding_indicator=None,
            estimated=estimated,
            partial=True,
            note="; ".join(notes) if notes else "Insufficient indicators for VN_WQI",
        )

    factor_i = (group_i / 100.0) if group_i is not None else 1.0
    if group_iv and group_v:
        avg_iv = sum(group_iv.values()) / len(group_iv)
        avg_v = sum(group_v.values()) / len(group_v)
        raw_score = factor_i * (((avg_iv**2) * avg_v) ** (1.0 / 3.0))
    elif group_iv:
        avg_iv = sum(group_iv.values()) / len(group_iv)
        raw_score = factor_i * avg_iv
    elif group_v:
        avg_v = sum(group_v.values()) / len(group_v)
        raw_score = factor_i * avg_v
    else:
        raw_score = group_i if group_i is not None else 0.0

    score = round(max(0.0, min(100.0, raw_score)), 1)
    level = rating_for_vn_wqi(score)
    # Indicator with lowest sub-index pulls VN_WQI down the most.
    worst_canon = min(sub_indices, key=lambda k: sub_indices[k][0])
    deciding = sub_indices[worst_canon][1]

    return StandardEvaluation(
        standard="vn_wqi",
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
        partial=partial,
        note="; ".join(notes) if notes else None,
    )
