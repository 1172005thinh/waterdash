"""Unit tests for Vietnam VN_WQI (Decision 1460/QD-TCMT, 12/11/2019)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import pytest

from backend.app.domain.standards import EvaluationConfig, evaluate_water_quality
from backend.app.domain.standards.vn_wqi import do_saturation_mg_l, wqi_do_percent, wqi_ph


@dataclass(frozen=True)
class _Reading:
    value: float | None
    is_imputed: bool = False


def _r(val: float | None, is_imputed: bool = False) -> _Reading:
    return _Reading(value=val, is_imputed=is_imputed)


def test_do_saturation_matches_standard_reference_values() -> None:
    assert math.isclose(do_saturation_mg_l(20.0), 9.09, abs_tol=0.15)
    assert math.isclose(do_saturation_mg_l(25.0), 8.26, abs_tol=0.15)


@pytest.mark.parametrize(
    ("ph", "expected"),
    [
        (4.5, 10.0),
        (5.5, 50.0),
        (6.0, 100.0),
        (7.4, 100.0),
        (8.5, 100.0),
        (9.0, 50.0),
        (9.5, 10.0),
    ],
)
def test_wqi_ph_breakpoints(ph: float, expected: float) -> None:
    assert wqi_ph(ph) == pytest.approx(expected, abs=0.01)


@pytest.mark.parametrize(
    ("do_pct", "expected"),
    [
        (15.0, 10.0),
        (20.0, 25.0),
        (88.0, 100.0),
        (100.0, 100.0),
        (112.0, 100.0),
        (150.0, 50.0),
        (210.0, 10.0),
    ],
)
def test_wqi_do_percent_curve(do_pct: float, expected: float) -> None:
    assert wqi_do_percent(do_pct) == pytest.approx(expected, abs=0.01)


def test_vn_wqi_full_compliance_clean_water_is_very_good() -> None:
    values = {
        "Temp": _r(25.0),
        "pH": _r(7.2),
        "DO": _r(8.0),  # ~97% saturation -> WQI_DO = 100
        "BOD5": _r(3.0),  # <= 4 -> 100
        "COD": _r(8.0),  # <= 10 -> 100
        "NH4N": _r(0.2),  # <= 0.3 -> 100
        "Coliform": _r(1000.0),  # <= 2500 -> 100
    }
    ev = evaluate_water_quality(values, EvaluationConfig(standard="vn_wqi", allow_partial=False))

    assert ev.standard == "vn_wqi"
    assert ev.partial is False
    assert ev.score == pytest.approx(100.0, abs=0.5)
    assert ev.level_code == "very_good"
    assert ev.color_hex == "#0077cc"
    assert ev.is_poor is False
    assert ev.is_critical is False


def test_vn_wqi_heavily_polluted_river_is_critical() -> None:
    values = {
        "Temp": _r(28.0),
        "pH": _r(6.6),
        "DO": _r(1.2),
        "BOD5": _r(45.0),
        "COD": _r(135.0),
        "NH4N": _r(12.0),
        "Coliform": _r(45000.0),
    }
    ev = evaluate_water_quality(values, EvaluationConfig(standard="vn_wqi", allow_partial=False))

    assert ev.partial is False
    assert ev.score is not None and ev.score < 26.0
    assert ev.level_code in ("very_poor", "hazardous")
    assert ev.is_poor is True
    assert ev.is_critical is True


def test_vn_wqi_never_equates_codmn_with_cod_and_handles_strict_vs_partial() -> None:
    cnemc_like = {
        "CODMn": _r(3.5),
        "NH4N": _r(0.4),
        "DO": _r(7.8),
        "pH": _r(7.3),
    }
    strict_ev = evaluate_water_quality(
        cnemc_like, EvaluationConfig(standard="vn_wqi", default_temp_c=25.0, allow_partial=False)
    )
    assert strict_ev.score is None
    assert strict_ev.level_code is None
    assert strict_ev.note is not None
    assert "CODMn" in strict_ev.note

    partial_ev = evaluate_water_quality(
        cnemc_like, EvaluationConfig(standard="vn_wqi", default_temp_c=25.0, allow_partial=True)
    )
    assert partial_ev.partial is True
    assert partial_ev.score is not None and 70.0 <= partial_ev.score <= 100.0
    assert partial_ev.note is not None
    assert "CODMn" in partial_ev.note


def test_vn_wqi_marks_estimated_when_imputed_input_used() -> None:
    values = {
        "Temp": _r(25.0),
        "pH": _r(7.2),
        "DO": _r(7.5, is_imputed=True),
        "BOD5": _r(5.0),
        "COD": _r(12.0),
        "NH4N": _r(0.3),
        "Coliform": _r(2000.0),
    }
    ev = evaluate_water_quality(values, EvaluationConfig(standard="vn_wqi"))

    assert ev.estimated is True
