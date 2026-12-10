"""Imputation step of the ETL: weekly grids -> evaluation -> method choice -> filled values."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
import pandas as pd

from backend.app.domain.imputation import (
    MAX_GAP_WEEKS,
    METHODS,
    ImputeMethod,
    annual_angles,
    impute_series,
)
from backend.app.domain.imputation_eval import EvalRow, Series, choose_methods, evaluate
from backend.app.domain.indicators import INDICATOR_CODES, INDICATORS

IMPUTED_COLUMNS = ["site_id", "date", "indicator", "value", "method", "gap_weeks"]


@dataclass(frozen=True)
class SiteGrid:
    site_id: str
    dates: np.ndarray  # datetime64[D], every Monday from first to last report
    angles: np.ndarray
    values: dict[str, np.ndarray]  # indicator -> cleaned values, NaN = no usable value


@dataclass(frozen=True)
class ImputationResult:
    imputed: pd.DataFrame  # IMPUTED_COLUMNS
    evaluation: list[EvalRow]
    methods: dict[str, ImputeMethod]
    max_gap_weeks: int


def build_site_grids(frame: pd.DataFrame) -> Iterator[SiteGrid]:
    """Complete weekly grid per site from cleaned long-form rows (invalid -> NaN)."""
    wide = frame.pivot_table(
        index=["site_id", "date"], columns="indicator", values="value", aggfunc="first"
    ).reindex(columns=list(INDICATOR_CODES))
    for site_id, site_rows in wide.groupby(level="site_id", sort=True):
        site_rows = site_rows.droplevel("site_id")
        site_rows.index = pd.to_datetime(site_rows.index)
        weeks = pd.date_range(site_rows.index.min(), site_rows.index.max(), freq="7D")
        grid = site_rows.reindex(weeks)
        dates = weeks.to_numpy().astype("datetime64[D]")
        yield SiteGrid(
            site_id=str(site_id),
            dates=dates,
            angles=annual_angles(dates),
            values={code: grid[code].to_numpy(dtype=float) for code in INDICATOR_CODES},
        )


def _clip(indicator: str, values: np.ndarray) -> np.ndarray:
    """Keep filled values inside the physically valid range of the indicator."""
    spec = INDICATORS[indicator]
    lower = spec.invalid_min if spec.invalid_min is not None else -np.inf
    upper = spec.invalid_max if spec.invalid_max is not None else np.inf
    return np.clip(values, lower, upper)


def run_imputation(
    frame: pd.DataFrame,
    method: ImputeMethod | None = None,
    max_gap: int = MAX_GAP_WEEKS,
) -> ImputationResult:
    """Evaluate all methods, pick one per indicator (unless forced) and fill short gaps."""
    if method is not None and method not in METHODS:
        raise ValueError(f"Unknown imputation method {method!r}; choose from {METHODS}")
    grids = list(build_site_grids(frame))
    evaluation = evaluate(
        Series(code, grid.values[code], grid.angles) for grid in grids for code in INDICATOR_CODES
    )
    methods = (
        {code: method for code in INDICATOR_CODES}
        if method is not None
        else choose_methods(evaluation, INDICATOR_CODES, max_gap)
    )

    records: list[tuple] = []
    for grid in grids:
        iso_dates = np.datetime_as_string(grid.dates, unit="D")
        for code in INDICATOR_CODES:
            imputed, gap_weeks = impute_series(
                grid.values[code], grid.angles, methods[code], max_gap
            )
            filled = np.flatnonzero(~np.isnan(imputed))
            clipped = _clip(code, imputed[filled])
            records.extend(
                (grid.site_id, iso_dates[i], code, float(v), methods[code], int(gap_weeks[i]))
                for i, v in zip(filled, clipped, strict=True)
            )
    return ImputationResult(
        imputed=pd.DataFrame.from_records(records, columns=IMPUTED_COLUMNS),
        evaluation=evaluation,
        methods=methods,
        max_gap_weeks=max_gap,
    )
