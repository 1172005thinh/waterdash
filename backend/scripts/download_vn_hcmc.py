"""Download and extract the official Vietnam HCMC (2013-2024) dataset from Zenodo."""

from __future__ import annotations

import argparse
import hashlib
import urllib.request
import zipfile
from pathlib import Path

from backend.app.domain.dataset import VN_HCMC_ZIP_FILE

DEFAULT_DIR = Path("data/raw/vn_hcmc_2013_2024")


def _md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_vn_hcmc(out_dir: Path = DEFAULT_DIR) -> Path:
    """Fetch Zenodo record 23800911 ZIP (md5 verified) and extract into out_dir."""
    out_dir.mkdir(parents=True, exist_ok=True)
    zip_path = out_dir / VN_HCMC_ZIP_FILE.name

    if not zip_path.is_file() or _md5(zip_path) != VN_HCMC_ZIP_FILE.md5:
        req = urllib.request.Request(
            VN_HCMC_ZIP_FILE.url,
            headers={"User-Agent": "waterdash-downloader/1.0"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        tmp = zip_path.with_suffix(".zip.tmp")
        tmp.write_bytes(data)
        actual = _md5(tmp)
        if actual != VN_HCMC_ZIP_FILE.md5:
            tmp.unlink(missing_ok=True)
            raise ValueError(
                f"Checksum mismatch for {VN_HCMC_ZIP_FILE.name}: "
                f"expected {VN_HCMC_ZIP_FILE.md5}, got {actual}"
            )
        tmp.replace(zip_path)

    with zipfile.ZipFile(zip_path) as zf:
        # Guard against ZipSlip path traversal.
        root = out_dir.resolve()
        for member in zf.infolist():
            dest = (root / member.filename).resolve()
            if not dest.is_relative_to(root):
                raise ValueError(f"Unsafe archive member path: {member.filename!r}")
        zf.extractall(out_dir)

    return out_dir / "CWPI_HCMC_2013-2024_data" / "data"


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Zenodo HCMC 2013-2024 water dataset.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_DIR)
    args = parser.parse_args()
    data_dir = download_vn_hcmc(args.out_dir)
    print(f"Ready: {data_dir}")


if __name__ == "__main__":
    main()
