"""Tiny weekly CSV used by backend tests (mirrors the real column layout)."""

from __future__ import annotations

import csv
from pathlib import Path

HEADER = [
    "MonitoringLocationIdentifier",
    "LongitudeMeasure_WGS84",
    "LatitudeMeasure_WGS84",
    "MonitoringYear",
    "MonitoringWeek",
    "MonitoringDate",
    "MonitoringLocationDescriptionText",
    "IndicatorsName",
    "Value",
    "Unit",
    "SourceProvider",
]
SOURCE = "China National Environmental Monitoring Centre (CNEMC)"
NORMAL = {"CODMn": "2.5", "NH4N": "0.3", "DO": "8.1", "pH": "7.6"}


def _rows(site: str, lon: str, lat: str, name: str, day: str, values: dict[str, str]) -> list:
    return [
        [site, lon, lat, "2020", "1", day, name, ind, val, "pH" if ind == "pH" else "mg/l", SOURCE]
        for ind, val in values.items()
    ]


def build_rows() -> list[list[str]]:
    """Site 1 (active): weekly 2020-01-06..2020-02-03 with gap on 01-20.

    - 01-13: NH4N row absent (indicator missing in an observed week)
    - 01-27: pH = 0 -> invalid
    - 02-03: DO = 0 -> suspect
    Site 2 (inactive): two weeks ending 2020-01-13, far away for bbox tests.
    """
    s1 = ("1", "100.0", "30.0", "Alpha River Bridge")
    s2 = ("2", "120.0", "40.0", "Beta Lake")
    without_nh4n = {k: v for k, v in NORMAL.items() if k != "NH4N"}
    return [
        *_rows(*s1, "6/1/2020", NORMAL),
        *_rows(*s1, "13/1/2020", without_nh4n),
        *_rows(*s1, "27/1/2020", {**NORMAL, "pH": "0"}),
        *_rows(*s1, "3/2/2020", {**NORMAL, "DO": "0", "CODMn": "3.5"}),
        *_rows(*s2, "6/1/2020", NORMAL),
        *_rows(*s2, "13/1/2020", NORMAL),
    ]


def write_csv(path: Path, rows: list[list[str]], header: list[str] = HEADER) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)
    return path
