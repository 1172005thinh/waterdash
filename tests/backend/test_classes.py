from __future__ import annotations

import pytest

from backend.app.domain.classes import (
    CLASS_ORDER,
    CLASS_RANK,
    IndicatorValue,
    WeekClass,
    classify_indicator,
    evaluate_week_class,
)

EPS = 1e-6


def test_class_order_and_rank_define_strict_severity_ordering():
    expected_order = ("I", "II", "III", "IV", "V", "worse_than_V")

    assert CLASS_ORDER == expected_order
    assert CLASS_RANK == {label: rank for rank, label in enumerate(expected_order)}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, "I"),
        (2.0 - EPS, "I"),
        (2.0, "I"),
        (2.0 + EPS, "II"),
        (4.0 - EPS, "II"),
        (4.0, "II"),
        (4.0 + EPS, "III"),
        (6.0 - EPS, "III"),
        (6.0, "III"),
        (6.0 + EPS, "IV"),
        (10.0 - EPS, "IV"),
        (10.0, "IV"),
        (10.0 + EPS, "V"),
        (15.0 - EPS, "V"),
        (15.0, "V"),
        (15.0 + EPS, "worse_than_V"),
        (50.0, "worse_than_V"),
    ],
)
def test_classify_codmn_boundaries(value: float, expected: str):
    actual = classify_indicator("CODMn", value)

    assert actual == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, "I"),
        (0.15 - EPS, "I"),
        (0.15, "I"),
        (0.15 + EPS, "II"),
        (0.5 - EPS, "II"),
        (0.5, "II"),
        (0.5 + EPS, "III"),
        (1.0 - EPS, "III"),
        (1.0, "III"),
        (1.0 + EPS, "IV"),
        (1.5 - EPS, "IV"),
        (1.5, "IV"),
        (1.5 + EPS, "V"),
        (2.0 - EPS, "V"),
        (2.0, "V"),
        (2.0 + EPS, "worse_than_V"),
        (10.0, "worse_than_V"),
    ],
)
def test_classify_nh4n_boundaries(value: float, expected: str):
    actual = classify_indicator("NH4N", value)

    assert actual == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (12.0, "I"),
        (7.5 + EPS, "I"),
        (7.5, "I"),
        (7.5 - EPS, "II"),
        (6.0 + EPS, "II"),
        (6.0, "II"),
        (6.0 - EPS, "III"),
        (5.0 + EPS, "III"),
        (5.0, "III"),
        (5.0 - EPS, "IV"),
        (3.0 + EPS, "IV"),
        (3.0, "IV"),
        (3.0 - EPS, "V"),
        (2.0 + EPS, "V"),
        (2.0, "V"),
        (2.0 - EPS, "worse_than_V"),
        (0.0, "worse_than_V"),
    ],
)
def test_classify_do_boundaries(value: float, expected: str):
    actual = classify_indicator("DO", value)

    assert actual == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0.0, "worse_than_V"),
        (6.0 - EPS, "worse_than_V"),
        (6.0, "I"),
        (6.0 + EPS, "I"),
        (7.5, "I"),
        (9.0 - EPS, "I"),
        (9.0, "I"),
        (9.0 + EPS, "worse_than_V"),
        (14.0, "worse_than_V"),
    ],
)
def test_classify_ph_boundaries(value: float, expected: str):
    actual = classify_indicator("pH", value)

    assert actual == expected


@pytest.mark.parametrize("code", ["WQI", "", "codmn", "PH"])
def test_classify_indicator_rejects_unknown_code(code: str):
    with pytest.raises(ValueError):
        classify_indicator(code, 1.0)


@pytest.mark.parametrize("code", ["CODMn", "NH4N", "DO", "pH"])
def test_classify_indicator_rejects_nan(code: str):
    with pytest.raises(ValueError):
        classify_indicator(code, float("nan"))


def test_evaluate_week_class_returns_empty_result_for_empty_mapping():
    result = evaluate_week_class({})

    assert result == WeekClass(None, None, False)


def test_evaluate_week_class_returns_empty_result_when_all_values_are_none():
    values = {
        "CODMn": IndicatorValue(value=None, is_imputed=False),
        "NH4N": IndicatorValue(value=None, is_imputed=True),
        "DO": IndicatorValue(value=None, is_imputed=False),
        "pH": IndicatorValue(value=None, is_imputed=False),
    }

    result = evaluate_week_class(values)

    assert result == WeekClass(None, None, False)


def test_evaluate_week_class_selects_worst_indicator_by_single_factor():
    values = {
        "CODMn": IndicatorValue(value=2.0, is_imputed=False),  # I
        "NH4N": IndicatorValue(value=1.2, is_imputed=False),  # IV
        "DO": IndicatorValue(value=6.5, is_imputed=False),  # II
        "pH": IndicatorValue(value=7.2, is_imputed=False),  # I
    }

    result = evaluate_week_class(values)

    assert result == WeekClass("IV", "NH4N", False)


@pytest.mark.parametrize(
    ("values", "expected_decider"),
    [
        (
            {
                "CODMn": IndicatorValue(value=1.0, is_imputed=False),
                "NH4N": IndicatorValue(value=0.1, is_imputed=False),
                "DO": IndicatorValue(value=9.0, is_imputed=False),
                "pH": IndicatorValue(value=5.9, is_imputed=False),
            },
            "pH",
        ),
        (
            {
                "CODMn": IndicatorValue(value=1.0, is_imputed=False),
                "NH4N": IndicatorValue(value=0.1, is_imputed=False),
                "DO": IndicatorValue(value=9.0, is_imputed=False),
                "pH": IndicatorValue(value=9.1, is_imputed=False),
            },
            "pH",
        ),
        (
            {
                "CODMn": IndicatorValue(value=1.0, is_imputed=False),
                "NH4N": IndicatorValue(value=0.1, is_imputed=False),
                "DO": IndicatorValue(value=1.9, is_imputed=False),
                "pH": IndicatorValue(value=7.0, is_imputed=False),
            },
            "DO",
        ),
    ],
)
def test_evaluate_week_class_flags_worse_than_v_from_ph_or_do(
    values: dict[str, IndicatorValue],
    expected_decider: str,
):
    result = evaluate_week_class(values)

    assert result == WeekClass("worse_than_V", expected_decider, False)


def test_evaluate_week_class_handles_partial_indicators_and_ignores_none():
    values = {
        "CODMn": IndicatorValue(value=None, is_imputed=False),
        "DO": IndicatorValue(value=5.5, is_imputed=False),  # III
        "pH": IndicatorValue(value=7.0, is_imputed=False),  # I
    }

    result = evaluate_week_class(values)

    assert result == WeekClass("III", "DO", False)


@pytest.mark.parametrize(
    ("values", "expected_class", "expected_decider"),
    [
        (
            # Reverse insertion order; all Class I -> CODMn wins tie
            {
                "pH": IndicatorValue(value=7.0, is_imputed=False),
                "DO": IndicatorValue(value=8.0, is_imputed=False),
                "NH4N": IndicatorValue(value=0.1, is_imputed=False),
                "CODMn": IndicatorValue(value=1.5, is_imputed=False),
            },
            "I",
            "CODMn",
        ),
        (
            # NH4N and DO tied at IV -> NH4N precedes DO in INDICATOR_CODES
            {
                "pH": IndicatorValue(value=7.0, is_imputed=False),
                "DO": IndicatorValue(value=4.0, is_imputed=False),  # IV
                "NH4N": IndicatorValue(value=1.2, is_imputed=False),  # IV
                "CODMn": IndicatorValue(value=2.0, is_imputed=False),  # I
            },
            "IV",
            "NH4N",
        ),
        (
            # DO and pH tied at worse_than_V -> DO precedes pH in INDICATOR_CODES
            {
                "pH": IndicatorValue(value=9.5, is_imputed=False),  # worse_than_V
                "DO": IndicatorValue(value=1.5, is_imputed=False),  # worse_than_V
                "NH4N": IndicatorValue(value=0.8, is_imputed=False),  # III
                "CODMn": IndicatorValue(value=3.0, is_imputed=False),  # II
            },
            "worse_than_V",
            "DO",
        ),
        (
            # CODMn and pH tied at worse_than_V -> CODMn precedes pH
            {
                "pH": IndicatorValue(value=5.5, is_imputed=False),  # worse_than_V
                "CODMn": IndicatorValue(value=16.0, is_imputed=False),  # worse_than_V
            },
            "worse_than_V",
            "CODMn",
        ),
    ],
)
def test_evaluate_week_class_tie_breaks_in_indicator_codes_order(
    values: dict[str, IndicatorValue],
    expected_class: str,
    expected_decider: str,
):
    result = evaluate_week_class(values)

    assert result == WeekClass(expected_class, expected_decider, False)


def test_evaluate_week_class_marks_estimated_when_non_deciding_indicator_is_imputed():
    values = {
        "CODMn": IndicatorValue(value=1.5, is_imputed=True),  # I (imputed, non-deciding)
        "NH4N": IndicatorValue(value=1.2, is_imputed=False),  # IV (observed, deciding)
        "DO": IndicatorValue(value=8.0, is_imputed=False),  # I
        "pH": IndicatorValue(value=7.0, is_imputed=False),  # I
    }

    result = evaluate_week_class(values)

    assert result == WeekClass("IV", "NH4N", True)


def test_evaluate_week_class_marks_estimated_when_deciding_indicator_is_imputed():
    values = {
        "CODMn": IndicatorValue(value=1.5, is_imputed=False),  # I
        "NH4N": IndicatorValue(value=1.8, is_imputed=True),  # V (imputed, deciding)
    }

    result = evaluate_week_class(values)

    assert result == WeekClass("V", "NH4N", True)


def test_evaluate_week_class_ignores_imputed_flag_on_unused_none_entry():
    values = {
        "CODMn": IndicatorValue(value=1.5, is_imputed=False),  # I
        "NH4N": IndicatorValue(value=None, is_imputed=True),  # unused None
        "DO": IndicatorValue(value=8.0, is_imputed=False),  # I
        "pH": IndicatorValue(value=7.0, is_imputed=False),  # I
    }

    result = evaluate_week_class(values)

    assert result == WeekClass("I", "CODMn", False)
