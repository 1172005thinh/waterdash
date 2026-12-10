"""Temporal gap filling for weekly water-quality series.

A series is one site x one indicator on a complete Monday grid; NaN marks a cell
without a usable measurement (week not reported, indicator not measured, or value
flagged invalid). Only short gaps bounded by real measurements on both sides are
filled; leading/trailing gaps and long outages stay empty on purpose.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np

ImputeMethod = Literal["locf", "linear", "seasonal"]
METHODS: tuple[ImputeMethod, ...] = ("locf", "linear", "seasonal")
DEFAULT_METHOD: ImputeMethod = "linear"

# Longest gap (weeks) that is filled; justified by the masked evaluation.
MAX_GAP_WEEKS = 4
# A yearly cycle needs at least about one year of points to be fitted reliably.
MIN_POINTS_FOR_SEASONAL = 52
DAYS_PER_YEAR = 365.25


@dataclass(frozen=True)
class Gap:
    start: int  # first missing index
    end: int  # one past the last missing index

    @property
    def length(self) -> int:
        return self.end - self.start


def annual_angles(dates: np.ndarray) -> np.ndarray:
    """Position of each date in the year as an angle in radians."""
    days = dates.astype("datetime64[D]")
    year_start = days.astype("datetime64[Y]").astype("datetime64[D]")
    day_of_year = (days - year_start).astype(int)
    return 2.0 * np.pi * day_of_year / DAYS_PER_YEAR


def find_gaps(values: np.ndarray, max_gap: int = MAX_GAP_WEEKS) -> list[Gap]:
    """Runs of NaN of length <= max_gap with a real value on both sides."""
    missing = np.isnan(values)
    gaps: list[Gap] = []
    i, n = 0, len(values)
    while i < n:
        if not missing[i]:
            i += 1
            continue
        j = i
        while j < n and missing[j]:
            j += 1
        if i > 0 and j < n and j - i <= max_gap:
            gaps.append(Gap(i, j))
        i = j
    return gaps


def fit_seasonal(values: np.ndarray, angles: np.ndarray) -> np.ndarray | None:
    """Least-squares yearly cycle a + b*sin + c*cos; None if too few points."""
    observed = ~np.isnan(values)
    if observed.sum() < MIN_POINTS_FOR_SEASONAL:
        return None
    design = np.column_stack([np.ones_like(angles), np.sin(angles), np.cos(angles)])
    coef, *_ = np.linalg.lstsq(design[observed], values[observed], rcond=None)
    return design @ coef


def impute_series(
    values: np.ndarray,
    angles: np.ndarray,
    method: ImputeMethod,
    max_gap: int = MAX_GAP_WEEKS,
    baseline: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Fill short gaps of one series.

    Returns (imputed, gap_weeks): imputed[i] is the filled value for gap cells and
    NaN elsewhere; gap_weeks[i] is the length of the gap cell i belongs to (0 if none).
    `baseline` lets callers reuse a seasonal fit; it is computed when omitted.
    """
    if method not in METHODS:
        raise ValueError(f"Unknown imputation method {method!r}; choose from {METHODS}")
    imputed = np.full(len(values), np.nan)
    gap_weeks = np.zeros(len(values), dtype=int)
    gaps = find_gaps(values, max_gap)
    if not gaps:
        return imputed, gap_weeks

    if method == "seasonal":
        baseline = baseline if baseline is not None else fit_seasonal(values, angles)
    # linear == seasonal with a zero baseline; seasonal falls back to it when unfit.
    reference = baseline if method == "seasonal" and baseline is not None else None

    for gap in gaps:
        left, right = values[gap.start - 1], values[gap.end]
        if method == "locf":
            fill = np.full(gap.length, left)
        else:
            if reference is not None:
                left -= reference[gap.start - 1]
                right -= reference[gap.end]
            fraction = np.arange(1, gap.length + 1) / (gap.length + 1)
            fill = left + (right - left) * fraction
            if reference is not None:
                fill = fill + reference[gap.start : gap.end]
        imputed[gap.start : gap.end] = fill
        gap_weeks[gap.start : gap.end] = gap.length
    return imputed, gap_weeks
