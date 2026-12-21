"""Unit tests for AWQI (Weighted Arithmetic WQI calibrated to QCVN 08:2023/BTNMT)."""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.domain.standards import (
    EvaluationConfig,
    evaluate_water_quality,
    list_standards_catalog,
)


@dataclass(frozen=True)
class _Reading:
    value: float | None
    is_imputed: bool = False


def _r(val: float | None, is_imputed: bool = False) -> _Reading:
    return _Reading(value=val, is_imputed=is_imputed)


def test_awqi_rates_clean_4_indicator_water_as_excellent() -> None:
    values = {
        "CODMn": _r(1.8),
        "NH4N": _r(0.05),
        "DO": _r(8.5),
        "pH": _r(7.1),
    }
    ev = evaluate_water_quality(values, EvaluationConfig(standard="awqi"))

    assert ev.standard == "awqi"
    assert ev.partial is False
    assert ev.score is not None and ev.score < 25.0
    assert ev.level_code == "excellent"
    assert ev.is_poor is False
    assert ev.is_critical is False


def test_awqi_rates_heavily_polluted_water_as_unsuitable() -> None:
    values = {
        "CODMn": _r(25.0),
        "NH4N": _r(6.0),
        "DO": _r(1.5),
        "pH": _r(9.2),
    }
    ev = evaluate_water_quality(values, EvaluationConfig(standard="awqi"))

    assert ev.score is not None and ev.score > 100.0
    assert ev.level_code == "unsuitable"
    assert ev.is_poor is True
    assert ev.is_critical is True
    assert ev.deciding_indicator is not None


def test_awqi_returns_empty_evaluation_when_no_supported_values() -> None:
    ev = evaluate_water_quality({"UnknownCol": _r(12.3)}, EvaluationConfig(standard="awqi"))

    assert ev.score is None
    assert ev.level_code is None
    assert ev.note is not None


def test_standards_catalog_exposes_all_three_standards() -> None:
    catalog = list_standards_catalog()
    ids = [item["id"] for item in catalog]

    assert ids == ["vn_wqi", "awqi", "gb3838"]
    for item in catalog:
        assert len(item["levels"]) >= 5
