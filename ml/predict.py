from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import joblib
import pandas as pd

from ml.forecasting import (
    DEFAULT_INDICATOR,
    build_forecast_frame,
    feature_columns,
    load_weekly_panel,
    predict_with_strategy,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def predict_latest(
    data_path: Path,
    model_path: Path,
    output_path: Path,
) -> pd.DataFrame:
    artifact: dict[str, Any] = joblib.load(model_path)
    indicator = artifact.get("indicator", DEFAULT_INDICATOR)
    expected_columns = artifact.get("feature_columns")
    if expected_columns != feature_columns():
        raise ValueError(
            "Model feature schema does not match this version of the forecasting code."
        )

    panel, sites = load_weekly_panel(data_path)
    forecasts = build_forecast_frame(panel, sites, indicator)
    forecasts["predicted_value"] = predict_with_strategy(
        artifact["model"],
        artifact.get("fallback_model"),
        artifact.get("prediction_strategy", "direct"),
        forecasts[expected_columns],
        indicator,
    )
    forecasts["indicator"] = indicator
    output = forecasts[
        [
            "site_id",
            "source_date",
            "forecast_date",
            "indicator",
            "last_target_value",
            "predicted_value",
        ]
    ].rename(
        columns={
            "site_id": "monitoring_location_id",
            "source_date": "last_observation_date",
        }
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output.to_csv(output_path, index=False, date_format="%Y-%m-%d")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate one-week-ahead forecasts for each monitoring site."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=PROJECT_ROOT / "data" / "raw" / "weekly.csv",
    )
    parser.add_argument(
        "--model",
        type=Path,
        default=PROJECT_ROOT / "ml" / "artifacts" / "codmn_weekly.joblib",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "ml" / "artifacts" / "forecasts.csv",
    )
    args = parser.parse_args()

    if not args.data.is_file():
        parser.error(f"Input dataset does not exist: {args.data}")
    if not args.model.is_file():
        parser.error(f"Trained model does not exist: {args.model}")
    result = predict_latest(args.data, args.model, args.output)
    print(f"Wrote {len(result)} forecasts to {args.output}")


if __name__ == "__main__":
    main()
