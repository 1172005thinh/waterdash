"""Common interfaces and normalized evaluation results for water-quality standards."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, Protocol

StandardId = Literal["vn_wqi", "awqi", "gb3838"]
STANDARD_IDS: tuple[StandardId, ...] = ("vn_wqi", "awqi", "gb3838")


class IndicatorReading(Protocol):
    @property
    def value(self) -> float | None: ...

    @property
    def is_imputed(self) -> bool: ...


@dataclass(frozen=True)
class EvaluationConfig:
    """User- or dataset-level parameters controlling water-quality evaluation."""

    standard: StandardId = "gb3838"
    default_temp_c: float = 25.0
    allow_partial: bool = True


@dataclass(frozen=True)
class LevelSpec:
    """One discrete rating band of a water-quality standard."""

    code: str
    rank: int
    label_en: str
    label_vi: str
    color_hex: str
    range_text: str
    usage_en: str
    usage_vi: str
    is_poor: bool = False
    is_critical: bool = False


@dataclass(frozen=True)
class StandardEvaluation:
    """Normalized water-quality evaluation across VN_WQI, AWQI, and GB 3838-2002."""

    standard: StandardId
    score: float | None
    level_code: str | None
    level_rank: int | None
    level_label_en: str | None
    level_label_vi: str | None
    color_hex: str | None
    deciding_indicator: str | None
    is_poor: bool = False
    is_critical: bool = False
    estimated: bool = False
    partial: bool = False
    note: str | None = None


# Canonical alias mapping so datasets with varied naming (e.g. N-NH4, NH3-N, Temperature)
# match standard indicators cleanly.
INDICATOR_ALIASES: dict[str, str] = {
    "ph": "pH",
    "do": "DO",
    "do_mg_l": "DO",
    "dissolved_oxygen": "DO",
    "codmn": "CODMn",
    "cod_mn": "CODMn",
    "cod": "COD",
    "bod5": "BOD5",
    "bod": "BOD5",
    "toc": "TOC",
    "nh4n": "NH4N",
    "nh4_n": "NH4N",
    "nh4-n": "NH4N",
    "n-nh4": "NH4N",
    "n_nh4": "NH4N",
    "nh3-n": "NH4N",
    "nh3_n": "NH4N",
    "ammonia": "NH4N",
    "no3n": "NO3N",
    "no3_n": "NO3N",
    "no3-n": "NO3N",
    "n-no3": "NO3N",
    "n_no3": "NO3N",
    "no2n": "NO2N",
    "no2_n": "NO2N",
    "no2-n": "NO2N",
    "n-no2": "NO2N",
    "n_no2": "NO2N",
    "po4p": "PO4P",
    "p-po4": "PO4P",
    "p_po4": "PO4P",
    "tss": "TSS",
    "total_suspended_solids": "TSS",
    "coliform": "Coliform",
    "total_coliform": "Coliform",
    "ecoli": "Ecoli",
    "e.coli": "Ecoli",
    "e_coli": "Ecoli",
    "temp": "Temp",
    "temperature": "Temp",
    "water_temp": "Temp",
    "t": "Temp",
}


def canonical_indicator(name: str) -> str:
    """Map common indicator spelling variants to canonical codes while preserving unknowns."""
    key = name.strip().lower().replace(" ", "_")
    return INDICATOR_ALIASES.get(key, name.strip())


def normalize_readings(
    values: Mapping[str, IndicatorReading],
) -> dict[str, tuple[float, bool, str]]:
    """Return {canonical_code: (value, is_imputed, original_code)} for finite readings."""
    out: dict[str, tuple[float, bool, str]] = {}
    for raw_code, reading in values.items():
        if reading is None or reading.value is None:
            continue
        canon = canonical_indicator(raw_code)
        # Keep the first non-null entry if aliases collide.
        if canon not in out:
            out[canon] = (float(reading.value), bool(reading.is_imputed), raw_code)
    return out
