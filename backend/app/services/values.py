"""Shared mapping from measurement rows to API value objects."""

from __future__ import annotations

from collections.abc import Sequence

from backend.app.schemas.sites import IndicatorValue


def rows_to_values(rows: Sequence[dict], indicators: Sequence[str]) -> dict[str, IndicatorValue]:
    """Map measurement rows of one week to {indicator: value}; absent ones become 'missing'."""
    found = {
        row["indicator"]: IndicatorValue(
            value=row["value"],
            quality_flag=row["quality_flag"],
            is_imputed=bool(row["is_imputed"]),
        )
        for row in rows
    }
    return {
        code: found.get(code, IndicatorValue(value=None, quality_flag="missing", is_imputed=False))
        for code in indicators
    }
