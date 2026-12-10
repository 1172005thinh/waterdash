from __future__ import annotations

import numpy as np
import pytest

from backend.app.domain.imputation import (
    Gap,
    annual_angles,
    find_gaps,
    fit_seasonal,
    impute_series,
)
from backend.app.domain.imputation_eval import (
    EvalRow,
    Series,
    choose_methods,
    evaluate,
    sample_windows,
)

NAN = np.nan


def weekly_dates(n: int) -> np.ndarray:
    return np.datetime64("2010-01-04") + np.arange(n) * np.timedelta64(7, "D")


def seasonal_series(n: int = 260) -> tuple[np.ndarray, np.ndarray]:
    """Five years of a pure yearly cycle, aligned with annual_angles."""
    angles = annual_angles(weekly_dates(n))
    return 5.0 + 2.0 * np.sin(angles) + 1.0 * np.cos(angles), angles


def test_find_gaps_returns_only_bounded_short_runs():
    values = np.array([NAN, 1, NAN, NAN, 4, NAN, NAN, NAN, NAN, NAN, 10, NAN])

    gaps = find_gaps(values, max_gap=4)

    # leading NaN, the 5-week run and the trailing NaN are not fillable
    assert gaps == [Gap(2, 4)]


def test_linear_interpolates_between_bounding_values():
    values = np.array([1.0, NAN, NAN, 4.0])

    imputed, gap_weeks = impute_series(values, np.zeros(4), "linear")

    np.testing.assert_allclose(imputed[1:3], [2.0, 3.0])
    assert np.isnan(imputed[[0, 3]]).all()
    assert gap_weeks.tolist() == [0, 2, 2, 0]


def test_locf_repeats_last_real_value():
    imputed, _ = impute_series(np.array([1.0, NAN, NAN, 4.0]), np.zeros(4), "locf")

    np.testing.assert_allclose(imputed[1:3], [1.0, 1.0])


def test_long_gap_is_left_empty():
    values = np.array([1.0, *[NAN] * 5, 7.0])

    imputed, _ = impute_series(values, np.zeros(7), "linear", max_gap=4)

    assert np.isnan(imputed).all()


def test_seasonal_recovers_a_yearly_cycle_better_than_linear_and_locf():
    truth, angles = seasonal_series()
    values = truth.copy()
    values[100:104] = NAN

    errors = {
        method: np.abs(impute_series(values, angles, method)[0][100:104] - truth[100:104]).mean()
        for method in ("locf", "linear", "seasonal")
    }

    assert errors["seasonal"] < 1e-9
    assert errors["seasonal"] < errors["linear"] < errors["locf"]


def test_seasonal_falls_back_to_linear_on_short_series():
    values = np.array([1.0, NAN, 3.0, 4.0, 5.0])
    angles = annual_angles(weekly_dates(5))

    assert fit_seasonal(values, angles) is None
    np.testing.assert_allclose(
        impute_series(values, angles, "seasonal")[0], impute_series(values, angles, "linear")[0]
    )


def test_unknown_method_is_rejected():
    with pytest.raises(ValueError, match="Unknown"):
        impute_series(np.array([1.0, NAN, 2.0]), np.zeros(3), "spline")  # type: ignore[arg-type]


def test_sample_windows_are_bounded_and_disjoint():
    values = np.array([1.0, 2, 3, 4, NAN, 6, 7, 8, 9, 10, 11, 12])

    starts = sample_windows(values, length=2, max_windows=10, rng=np.random.default_rng(0))

    blocks = [set(range(s - 1, s + 3)) for s in starts]  # anchors + window
    assert starts
    assert all(not np.isnan(values[sorted(b)]).any() for b in blocks)
    assert all(a.isdisjoint(b) for i, a in enumerate(blocks) for b in blocks[i + 1 :])


def test_evaluation_ranks_methods_on_a_seasonal_signal():
    truth, angles = seasonal_series()

    rows = evaluate([Series("DO", truth, angles)], gap_lengths=[4], windows_per_series=10)

    mae = {row.method: row.mae for row in rows}
    assert mae["seasonal"] < mae["linear"] < mae["locf"]
    assert all(row.n == 40 for row in rows)


def _row(method: str, mae: float) -> EvalRow:
    return EvalRow("X", method, 1, 10, mae, mae, mae)


def test_choose_methods_prefers_simpler_method_on_near_tie():
    rows = [_row("locf", 1.0), _row("linear", 0.700), _row("seasonal", 0.6995)]

    assert choose_methods(rows, ["X"]) == {"X": "linear"}


def test_choose_methods_takes_complex_method_when_clearly_better():
    rows = [_row("locf", 1.0), _row("linear", 0.7), _row("seasonal", 0.5)]

    assert choose_methods(rows, ["X"]) == {"X": "seasonal"}


def test_choose_methods_defaults_to_linear_without_evaluation():
    assert choose_methods([], ["X"]) == {"X": "linear"}
