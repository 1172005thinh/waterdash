from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    GradientBoostingRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import make_pipeline

DATE_COLUMN = "MonitoringDate"
SITE_COLUMN = "MonitoringLocationIdentifier"
TARGET_COLUMN = "Value"
INDICATOR_COLUMN = "IndicatorsName"
LONGITUDE_COLUMN = "LongitudeMeasure_WGS84"
LATITUDE_COLUMN = "LatitudeMeasure_WGS84"
WEEKLY_INDICATORS = ("CODMn", "NH4N", "DO", "pH")
DEFAULT_INDICATOR = "CODMn"
HORIZON_DAYS = 7
LAGS = (1, 2, 3, 4)


def feature_columns() -> list[str]:
    columns = [
        f"{indicator}_lag_{lag}"
        for lag in LAGS
        for indicator in WEEKLY_INDICATORS
    ]
    return columns + [
        "longitude",
        "latitude",
        "week_sin",
        "week_cos",
    ]


def load_weekly_panel(path: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load the long-form weekly CSV into a site/date/indicator panel."""
    data = pd.read_csv(
        path,
        encoding="utf-8-sig",
        dtype={
            SITE_COLUMN: "string",
            INDICATOR_COLUMN: "string",
        },
    )
    required = {
        SITE_COLUMN,
        LONGITUDE_COLUMN,
        LATITUDE_COLUMN,
        DATE_COLUMN,
        INDICATOR_COLUMN,
        TARGET_COLUMN,
    }
    missing_columns = required.difference(data.columns)
    if missing_columns:
        raise ValueError(
            "Weekly CSV is missing required columns: "
            + ", ".join(sorted(missing_columns))
        )

    data = data.loc[data[INDICATOR_COLUMN].isin(WEEKLY_INDICATORS)].copy()
    if data.empty:
        raise ValueError(
            "No weekly records found for the expected indicators: "
            + ", ".join(WEEKLY_INDICATORS)
        )

    data[DATE_COLUMN] = pd.to_datetime(
        data[DATE_COLUMN],
        format="%d/%m/%Y",
        errors="coerce",
    )
    if data[DATE_COLUMN].isna().any():
        raise ValueError("Weekly CSV contains invalid or missing dates.")
    if not data[DATE_COLUMN].dt.dayofweek.eq(0).all():
        raise ValueError(
            "Expected weekly observations dated on Mondays; check the input file."
        )

    raw_values = data[TARGET_COLUMN].astype("string").str.strip()
    data[TARGET_COLUMN] = pd.to_numeric(data[TARGET_COLUMN], errors="coerce")
    invalid_values = raw_values.notna() & raw_values.ne("") & data[TARGET_COLUMN].isna()
    if invalid_values.any():
        raise ValueError("Weekly CSV contains non-numeric water-quality values.")

    for column in (LONGITUDE_COLUMN, LATITUDE_COLUMN):
        data[column] = pd.to_numeric(data[column], errors="coerce")
        if data[column].isna().any():
            raise ValueError(f"Weekly CSV contains missing or invalid {column} values.")

    key_columns = [SITE_COLUMN, DATE_COLUMN, INDICATOR_COLUMN]
    duplicate_count = int(data.duplicated(key_columns).sum())
    if duplicate_count:
        raise ValueError(
            f"Weekly CSV contains {duplicate_count} duplicate site/date/indicator "
            "records; resolve duplicates before training."
        )

    coordinate_counts = data.groupby(SITE_COLUMN)[
        [LONGITUDE_COLUMN, LATITUDE_COLUMN]
    ].nunique()
    if coordinate_counts.gt(1).any().any():
        raise ValueError("A monitoring site has inconsistent coordinates.")
    sites = data.groupby(SITE_COLUMN)[[LONGITUDE_COLUMN, LATITUDE_COLUMN]].first()
    sites = sites.rename(
        columns={
            LONGITUDE_COLUMN: "longitude",
            LATITUDE_COLUMN: "latitude",
        }
    )

    panel = data.pivot(
        index=[SITE_COLUMN, DATE_COLUMN],
        columns=INDICATOR_COLUMN,
        values=TARGET_COLUMN,
    )
    panel.columns.name = None
    panel = panel.reindex(columns=WEEKLY_INDICATORS).sort_index()
    panel.index = panel.index.set_names(["site_id", "date"])
    return panel, sites


def _week_features(forecast_date: pd.Timestamp) -> dict[str, float]:
    week = int(forecast_date.isocalendar().week)
    angle = 2.0 * np.pi * week / 52.0
    return {
        "week_sin": float(np.sin(angle)),
        "week_cos": float(np.cos(angle)),
    }


def _features_for_site_week(
    site_series: pd.DataFrame,
    site_coordinates: pd.Series,
    source_date: pd.Timestamp,
    forecast_date: pd.Timestamp,
) -> dict[str, float]:
    features: dict[str, float] = {}
    for lag in LAGS:
        observed_date = source_date - pd.Timedelta(
            days=HORIZON_DAYS * (lag - 1)
        )
        for indicator in WEEKLY_INDICATORS:
            column = f"{indicator}_lag_{lag}"
            if observed_date in site_series.index:
                value = site_series.at[observed_date, indicator]
                features[column] = float(value) if pd.notna(value) else np.nan
            else:
                features[column] = np.nan

    features["longitude"] = float(site_coordinates["longitude"])
    features["latitude"] = float(site_coordinates["latitude"])
    features.update(_week_features(forecast_date))
    return features


def build_supervised_frame(
    panel: pd.DataFrame,
    sites: pd.DataFrame,
    indicator: str = DEFAULT_INDICATOR,
) -> pd.DataFrame:
    """Build next-week targets using only exact preceding weekly observations."""
    if indicator not in WEEKLY_INDICATORS:
        raise ValueError(
            f"Unsupported indicator {indicator!r}; choose from "
            + ", ".join(WEEKLY_INDICATORS)
        )

    records: list[dict[str, Any]] = []
    for site_id, site_series in panel.groupby(level="site_id", sort=False):
        site_series = site_series.droplevel("site_id").sort_index()
        coordinates = sites.loc[site_id]
        target_values = site_series[indicator].dropna()

        for forecast_date, target_value in target_values.items():
            source_date = forecast_date - pd.Timedelta(days=HORIZON_DAYS)
            if source_date not in site_series.index:
                continue

            features = _features_for_site_week(
                site_series,
                coordinates,
                source_date,
                forecast_date,
            )
            latest_week_features = [
                features[f"{name}_lag_1"] for name in WEEKLY_INDICATORS
            ]
            if all(pd.isna(value) for value in latest_week_features):
                continue

            features.update(
                {
                    "site_id": str(site_id),
                    "source_date": source_date,
                    "forecast_date": forecast_date,
                    "last_target_value": features[f"{indicator}_lag_1"],
                    "target": float(target_value),
                }
            )
            records.append(features)

    if not records:
        raise ValueError(
            "No one-week training examples could be built. "
            "Check the selected indicator and weekly date coverage."
        )
    return pd.DataFrame.from_records(records)


def build_forecast_frame(
    panel: pd.DataFrame,
    sites: pd.DataFrame,
    indicator: str = DEFAULT_INDICATOR,
) -> pd.DataFrame:
    """Create one forecast row per site with recent weekly observations."""
    if indicator not in WEEKLY_INDICATORS:
        raise ValueError(
            f"Unsupported indicator {indicator!r}; choose from "
            + ", ".join(WEEKLY_INDICATORS)
        )

    records: list[dict[str, Any]] = []
    for site_id, site_series in panel.groupby(level="site_id", sort=False):
        site_series = site_series.droplevel("site_id").sort_index()
        source_date = site_series.index.max()
        forecast_date = source_date + pd.Timedelta(days=HORIZON_DAYS)
        features = _features_for_site_week(
            site_series,
            sites.loc[site_id],
            source_date,
            forecast_date,
        )
        features.update(
            {
                "site_id": str(site_id),
                "source_date": source_date,
                "forecast_date": forecast_date,
                "last_target_value": (
                    float(site_series.at[source_date, indicator])
                    if pd.notna(site_series.at[source_date, indicator])
                    else np.nan
                ),
            }
        )
        records.append(features)

    if not records:
        raise ValueError("No monitoring sites were found for forecasting.")
    return pd.DataFrame.from_records(records)


def make_models(random_state: int = 42) -> dict[str, Any]:
    return {
        "random_forest": make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            RandomForestRegressor(
                n_estimators=250,
                min_samples_leaf=2,
                max_features=0.8,
                random_state=random_state,
                n_jobs=-1,
            ),
        ),
        "hist_gradient_boosting": make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            HistGradientBoostingRegressor(
                max_iter=200,
                learning_rate=0.05,
                max_leaf_nodes=31,
                l2_regularization=1.0,
                random_state=random_state,
            ),
        ),
    }


def make_residual_model(random_state: int = 42) -> Any:
    return make_pipeline(
        SimpleImputer(strategy="median", add_indicator=True),
        GradientBoostingRegressor(
            n_estimators=150,
            learning_rate=0.05,
            max_depth=2,
            min_samples_leaf=5,
            loss="huber",
            random_state=random_state,
        ),
    )


def predict_with_strategy(
    model: Any,
    fallback_model: Any,
    strategy: str,
    features: pd.DataFrame,
    indicator: str,
) -> np.ndarray:
    if strategy == "direct":
        return model.predict(features)
    if strategy != "persistence_residual" or fallback_model is None:
        raise ValueError(f"Unsupported or incomplete prediction strategy: {strategy}")

    lag_column = f"{indicator}_lag_1"
    previous_value = features[lag_column].to_numpy(dtype=float)
    has_previous_value = np.isfinite(previous_value)
    predictions = np.asarray(fallback_model.predict(features), dtype=float)
    if has_previous_value.any():
        residual = model.predict(features.loc[has_previous_value])
        predictions[has_previous_value] = (
            previous_value[has_previous_value] + residual
        )
    return predictions


def regression_metrics(actual: pd.Series, predicted: np.ndarray) -> dict[str, float]:
    return {
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2": float(r2_score(actual, predicted)),
    }


def split_chronologically(
    frame: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, str]]:
    dates = sorted(pd.Timestamp(date) for date in frame["forecast_date"].unique())
    if len(dates) < 10:
        raise ValueError(
            "At least 10 distinct forecast dates are required for chronological "
            "train/validation/test evaluation."
        )

    train_end = dates[max(1, int(len(dates) * 0.70)) - 1]
    validation_end = dates[max(2, int(len(dates) * 0.85)) - 1]
    if validation_end <= train_end or validation_end >= dates[-1]:
        raise ValueError("Could not create non-empty chronological data splits.")

    train = frame.loc[frame["forecast_date"] <= train_end].copy()
    validation = frame.loc[
        (frame["forecast_date"] > train_end)
        & (frame["forecast_date"] <= validation_end)
    ].copy()
    test = frame.loc[frame["forecast_date"] > validation_end].copy()
    if train.empty or validation.empty or test.empty:
        raise ValueError("Chronological train/validation/test split is empty.")
    return train, validation, test, {
        "train_end": train_end.date().isoformat(),
        "validation_end": validation_end.date().isoformat(),
        "test_end": dates[-1].date().isoformat(),
    }


def train_and_evaluate(
    data_path: Path,
    output_dir: Path,
    indicator: str = DEFAULT_INDICATOR,
    random_state: int = 42,
) -> dict[str, Any]:
    panel, sites = load_weekly_panel(data_path)
    supervised = build_supervised_frame(panel, sites, indicator)
    train, validation, test, split_dates = split_chronologically(supervised)
    columns = feature_columns()
    lag_column = f"{indicator}_lag_1"
    validation_comparable = validation.loc[validation[lag_column].notna()]
    if validation_comparable.empty:
        raise ValueError(
            "The validation period has no records with the previous week's "
            f"{indicator} value."
        )

    models = make_models(random_state)
    validation_scores: dict[str, dict[str, float]] = {}

    for name, model in models.items():
        model.fit(train[columns], train["target"])
        validation_scores[name] = regression_metrics(
            validation_comparable["target"],
            model.predict(validation_comparable[columns]),
        )

    residual_training = train.loc[train[lag_column].notna()]
    if residual_training.empty:
        raise ValueError(
            f"The training period has no usable previous-week {indicator} values."
        )
    residual_model = make_residual_model(random_state)
    residual_model.fit(
        residual_training[columns],
        residual_training["target"] - residual_training[lag_column],
    )
    validation_residual = validation_comparable[lag_column].to_numpy() + (
        residual_model.predict(validation_comparable[columns])
    )
    validation_scores["gradient_boosting_residual"] = regression_metrics(
        validation_comparable["target"],
        validation_residual,
    )

    for scores in validation_scores.values():
        scores["n"] = int(len(validation_comparable))
    validation_scores["persistence_baseline"] = regression_metrics(
        validation_comparable["target"],
        validation_comparable[lag_column].to_numpy(),
    )
    validation_scores["persistence_baseline"]["n"] = int(
        len(validation_comparable)
    )

    selected_name = min(
        ("random_forest", "hist_gradient_boosting", "gradient_boosting_residual"),
        key=lambda name: validation_scores[name]["mae"],
    )
    train_and_validation = pd.concat([train, validation], ignore_index=True)
    if selected_name == "gradient_boosting_residual":
        evaluation_model = make_residual_model(random_state)
        residual_train_validation = train_and_validation.loc[
            train_and_validation[lag_column].notna()
        ]
        evaluation_model.fit(
            residual_train_validation[columns],
            residual_train_validation["target"]
            - residual_train_validation[lag_column],
        )
        fallback_name = min(
            ("random_forest", "hist_gradient_boosting"),
            key=lambda name: validation_scores[name]["mae"],
        )
        evaluation_fallback = make_models(random_state)[fallback_name]
        evaluation_fallback.fit(
            train_and_validation[columns],
            train_and_validation["target"],
        )
        strategy = "persistence_residual"
    else:
        evaluation_model = make_models(random_state)[selected_name]
        evaluation_model.fit(
            train_and_validation[columns],
            train_and_validation["target"],
        )
        evaluation_fallback = None
        strategy = "direct"

    test_predictions = predict_with_strategy(
        evaluation_model,
        evaluation_fallback,
        strategy,
        test[columns],
        indicator,
    )
    test_scores = regression_metrics(test["target"], test_predictions)
    test_scores["n"] = int(len(test))

    persistence_mask = test[f"{indicator}_lag_1"].notna()
    common_model_scores = regression_metrics(
        test.loc[persistence_mask, "target"],
        test_predictions[persistence_mask.to_numpy()],
    )
    common_model_scores["n"] = int(persistence_mask.sum())
    persistence_scores = regression_metrics(
        test.loc[persistence_mask, "target"],
        test.loc[persistence_mask, f"{indicator}_lag_1"].to_numpy(),
    )
    persistence_scores["n"] = int(persistence_mask.sum())

    if strategy == "persistence_residual":
        deployment_model = make_residual_model(random_state)
        deployment_training = supervised.loc[supervised[lag_column].notna()]
        deployment_model.fit(
            deployment_training[columns],
            deployment_training["target"] - deployment_training[lag_column],
        )
        deployment_fallback = make_models(random_state)[fallback_name]
        deployment_fallback.fit(supervised[columns], supervised["target"])
    else:
        deployment_model = make_models(random_state)[selected_name]
        deployment_model.fit(supervised[columns], supervised["target"])
        deployment_fallback = None

    output_dir.mkdir(parents=True, exist_ok=True)
    model_path = output_dir / f"{indicator.lower()}_weekly.joblib"
    metrics_path = output_dir / "metrics.json"

    joblib.dump(
        {
            "model": deployment_model,
            "fallback_model": deployment_fallback,
            "indicator": indicator,
            "feature_columns": columns,
            "horizon_days": HORIZON_DAYS,
            "model_name": selected_name,
            "prediction_strategy": strategy,
            "splits": split_dates,
            "trained_through": split_dates["test_end"],
        },
        model_path,
    )

    result: dict[str, Any] = {
        "target_indicator": indicator,
        "forecast_horizon_days": HORIZON_DAYS,
        "weekly_input_rows": int(len(panel)),
        "monitoring_sites": int(len(sites)),
        "supervised_examples": int(len(supervised)),
        "split_dates": split_dates,
        "selected_model": selected_name,
        "prediction_strategy": strategy,
        "artifact_trained_through": split_dates["test_end"],
        "validation": validation_scores,
        "test": {
            "selected_model": test_scores,
            "selected_model_where_persistence_available": common_model_scores,
            "persistence_baseline": persistence_scores,
        },
        "model_path": str(model_path),
    }
    metrics_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
