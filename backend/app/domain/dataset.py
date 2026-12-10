"""Provenance of the weekly dataset used by the dashboard."""

from __future__ import annotations

from dataclasses import dataclass

DATASET_TITLE = "A water quality dataset in China (weekly CNEMC subset)"
DATASET_DOI = "10.6084/m9.figshare.22584742.v2"
DATASET_URL = "https://doi.org/10.6084/m9.figshare.22584742.v2"
DATASET_CITATION = (
    "Lin, J. et al. (2023). A water quality dataset in China. figshare. "
    "Dataset. https://doi.org/10.6084/m9.figshare.22584742.v2"
)
# Checked 2026-12-10: the Figshare API reports no license for v2 or v4.
DATASET_LICENSE_NOTE = (
    "License not stated on the Figshare record; confirm before public release. "
    "Always keep the citation."
)


@dataclass(frozen=True)
class RemoteFile:
    name: str
    url: str
    md5: str
    size: int


# weekly.csv (v2) is byte-identical to weekly_land.csv (v4): same md5.
WEEKLY_FILE = RemoteFile(
    name="weekly.csv",
    url="https://ndownloader.figshare.com/files/42986038",
    md5="e5359de0f0ba74b9e684b74205b6ad97",
    size=28_632_561,
)
