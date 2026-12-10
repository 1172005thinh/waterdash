from __future__ import annotations

import argparse
import json
from pathlib import Path

from ml.forecasting import (
    DEFAULT_INDICATOR,
    WEEKLY_INDICATORS,
    train_and_evaluate,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and evaluate a one-week water-quality forecast model."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=PROJECT_ROOT / "data" / "raw" / "weekly.csv",
        help="Path to weekly.csv (default: data/raw/weekly.csv).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "ml" / "artifacts",
        help="Directory for the model and metrics output.",
    )
    parser.add_argument(
        "--indicator",
        choices=WEEKLY_INDICATORS,
        default=DEFAULT_INDICATOR,
        help=f"Weekly indicator to forecast (default: {DEFAULT_INDICATOR}).",
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if not args.data.is_file():
        parser.error(f"Input dataset does not exist: {args.data}")
    result = train_and_evaluate(
        data_path=args.data,
        output_dir=args.output_dir,
        indicator=args.indicator,
        random_state=args.seed,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
