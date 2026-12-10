"""Shared mapping from measurement rows to API value objects."""

from __future__ import annotations

from collections.abc import Sequence

from backend.app.schemas.sites import IndicatorValue


def rows_to_values(
    rows: Sequence[dict],
    indicators: Sequence[str],
    imputed_rows: Sequence[dict] = (),
) -> dict[str, IndicatorValue]:
    """Merge one week's real and gap-filled rows into {indicator: value}.

    A real value always wins. A filled value keeps the reason it was needed in
    `quality_flag` ('missing' or 'invalid').
    """
    observed = {row["indicator"]: row for row in rows}
    filled = {row["indicator"]: row for row in imputed_rows}
    values: dict[str, IndicatorValue] = {}
    for code in indicators:
        real, gap = observed.get(code), filled.get(code)
        if real is not None and real["value"] is not None:
            values[code] = IndicatorValue(
                value=real["value"], quality_flag=real["quality_flag"], is_imputed=False
            )
        elif gap is not None:
            values[code] = IndicatorValue(
                value=gap["value"],
                quality_flag=real["quality_flag"] if real is not None else "missing",
                is_imputed=True,
                impute_method=gap["method"],
            )
        elif real is not None:
            values[code] = IndicatorValue(
                value=None, quality_flag=real["quality_flag"], is_imputed=False
            )
        else:
            values[code] = IndicatorValue(value=None, quality_flag="missing", is_imputed=False)
    return values
