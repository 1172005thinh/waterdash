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

# Official Vietnam surface water quality dataset (Northern HCMC / Binh Duong, 2013-2024).
VN_HCMC_DATASET_ID = "vn-hcmc-2013-2024"
VN_HCMC_TITLE = (
    "Northern Ho Chi Minh City Industrial River–Canal Network Water Quality (2013–2024)"
)
VN_HCMC_DOI = "10.5281/zenodo.23800911"
VN_HCMC_URL = "https://zenodo.org/records/23800911"
VN_HCMC_CITATION = (
    "Pham, T. L., Ngo, Q. X., Pham, H. N., Le, T. H., Dang, B. T., Nguyen, A. N., "
    "Ha, H. H., & Tran, T. T. (2026). Water quality monitoring data (2013–2024) for the "
    "industrial river–canal network of northern Ho Chi Minh City, Vietnam (BREM). "
    "Zenodo. https://doi.org/10.5281/zenodo.23800911"
)
VN_HCMC_LICENSE_NOTE = (
    "Creative Commons Attribution 4.0 International (CC-BY-4.0). "
    "Acknowledge authors and Binh Duong Center of Natural Resources and Environment "
    "Technical-Monitoring (BREM)."
)
VN_HCMC_ZIP_FILE = RemoteFile(
    name="CWPI_HCMC_2013-2024_data.zip",
    url="https://zenodo.org/api/records/23800911/files/CWPI_HCMC_2013-2024_data.zip/content",
    md5="86b9b2659d579707ceeb73ba2ff6381d",
    size=365_014,
)
