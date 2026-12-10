"""Download the weekly dataset from Figshare and verify its checksum.

Usage (repo root): python -m backend.scripts.download_data [--force]
"""

from __future__ import annotations

import argparse
import urllib.request
from pathlib import Path

from backend.app.domain.dataset import DATASET_CITATION, WEEKLY_FILE
from backend.scripts.load_weekly import DEFAULT_CSV, file_md5


def download(target: Path, force: bool = False) -> Path:
    if target.is_file() and not force and file_md5(target) == WEEKLY_FILE.md5:
        print(f"{target} already present with the expected checksum.")
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(target.name + ".part")
    print(f"Downloading {WEEKLY_FILE.name} ({WEEKLY_FILE.size / 1e6:.1f} MB) ...")
    urllib.request.urlretrieve(WEEKLY_FILE.url, tmp_path)  # noqa: S310 - fixed https URL
    actual = file_md5(tmp_path)
    if actual != WEEKLY_FILE.md5:
        tmp_path.unlink(missing_ok=True)
        raise RuntimeError(f"Checksum mismatch: expected {WEEKLY_FILE.md5}, got {actual}")
    tmp_path.replace(target)
    print(f"Saved {target}\nPlease cite: {DATASET_CITATION}")
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description="Download data/raw/weekly.csv from Figshare.")
    parser.add_argument("--force", action="store_true", help="Download even if the file exists.")
    args = parser.parse_args()
    download(DEFAULT_CSV, force=args.force)


if __name__ == "__main__":
    main()
