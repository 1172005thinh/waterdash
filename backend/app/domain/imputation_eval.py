"""Masked evaluation of gap-filling methods.

For every series and gap length L, real measurements are hidden in windows of L
weeks (each bounded by real values, windows never overlapping), every method
re-fills them, and the error against the hidden truth is measured. The seasonal
baseline is refitted on the masked series so hidden values never leak.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

import numpy as np

from backend.app.domain.imputation import (
    DEFAULT_METHOD,
    MAX_GAP_WEEKS,
    METHODS,
    ImputeMethod,
    fit_seasonal,
    impute_series,
)

EVAL_GAP_LENGTHS = tuple(range(1, 9))
WINDOWS_PER_SERIES = 20
EVAL_SEED = 42
# A more complex method must beat a simpler one by more than 1% MAE to be chosen.
SIMPLICITY_TOLERANCE = 0.01


@dataclass(frozen=True)
class Series:
    indicator: str
    values: np.ndarray
    angles: np.ndarray


@dataclass(frozen=True)
class EvalRow:
    indicator: str
    method: str
    gap_weeks: int
    n: int
    mae: float
    rmse: float
    nmae: float  # MAE divided by the indicator's standard deviation


def sample_windows(
    values: np.ndarray, length: int, max_windows: int, rng: np.random.Generator
) -> list[int]:
    """Start indices of non-overlapping windows with real values at both ends."""
    observed = (~np.isnan(values)).astype(int)
    span = length + 2  # left anchor + window + right anchor
    if len(values) < span:
        return []
    fully_observed = np.convolve(observed, np.ones(span, dtype=int), mode="valid") == span
    candidates = np.flatnonzero(fully_observed) + 1
    rng.shuffle(candidates)
    taken = np.zeros(len(values), dtype=bool)
    starts: list[int] = []
    for start in candidates:
        if len(starts) == max_windows:
            break
        block = slice(start - 1, start + length + 1)
        if not taken[block].any():
            taken[block] = True
            starts.append(int(start))
    return sorted(starts)


def evaluate(
    series: Iterable[Series],
    gap_lengths: Iterable[int] = EVAL_GAP_LENGTHS,
    windows_per_series: int = WINDOWS_PER_SERIES,
    seed: int = EVAL_SEED,
) -> list[EvalRow]:
    rng = np.random.default_rng(seed)
    errors: dict[tuple[str, str, int], list[np.ndarray]] = defaultdict(list)
    observed_values: dict[str, list[np.ndarray]] = defaultdict(list)
    lengths = tuple(gap_lengths)

    for item in series:
        observed_values[item.indicator].append(item.values[~np.isnan(item.values)])
        for length in lengths:
            starts = sample_windows(item.values, length, windows_per_series, rng)
            if not starts:
                continue
            hidden = np.concatenate([np.arange(s, s + length) for s in starts])
            masked = item.values.copy()
            masked[hidden] = np.nan
            baseline = fit_seasonal(masked, item.angles)
            for method in METHODS:
                imputed, _ = impute_series(masked, item.angles, method, length, baseline)
                errors[(item.indicator, method, length)].append(
                    imputed[hidden] - item.values[hidden]
                )

    scale = {
        indicator: float(np.std(np.concatenate(chunks))) or 1.0
        for indicator, chunks in observed_values.items()
    }
    rows = []
    for (indicator, method, length), chunks in sorted(errors.items()):
        diff = np.concatenate(chunks)
        mae = float(np.mean(np.abs(diff)))
        rows.append(
            EvalRow(
                indicator=indicator,
                method=method,
                gap_weeks=length,
                n=int(diff.size),
                mae=mae,
                rmse=float(np.sqrt(np.mean(diff**2))),
                nmae=mae / scale[indicator],
            )
        )
    return rows


def choose_methods(
    rows: Iterable[EvalRow],
    indicators: Iterable[str],
    max_gap: int = MAX_GAP_WEEKS,
    tolerance: float = SIMPLICITY_TOLERANCE,
) -> dict[str, ImputeMethod]:
    """Per indicator, the simplest method whose mean MAE (gaps 1..max_gap) is within
    `tolerance` (relative) of the best one; a negligible gain never buys complexity."""
    scores: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        if row.gap_weeks <= max_gap:
            scores[row.indicator][row.method].append(row.mae)
    chosen: dict[str, ImputeMethod] = {}
    for indicator in indicators:
        by_method: Mapping[str, list[float]] = scores.get(indicator, {})
        if not by_method:
            chosen[indicator] = DEFAULT_METHOD  # nothing to evaluate (tiny data)
            continue
        mean_mae = {method: float(np.mean(maes)) for method, maes in by_method.items()}
        best = min(mean_mae.values())
        # METHODS is ordered from simplest to most complex.
        chosen[indicator] = next(
            method
            for method in METHODS
            if method in mean_mae and mean_mae[method] <= best * (1 + tolerance)
        )
    return chosen
