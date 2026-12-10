import unittest

import pandas as pd

from ml.forecasting import (
    WEEKLY_INDICATORS,
    build_forecast_frame,
    build_supervised_frame,
    feature_columns,
    predict_with_strategy,
)


def make_panel(weeks=5):
    start = pd.Timestamp("2020-01-06")
    rows = []
    for week in range(weeks):
        date = start + pd.Timedelta(days=week * 7)
        values = {
            "CODMn": 2.0 + week,
            "NH4N": 0.1 + week / 10,
            "DO": 8.0 - week / 10,
            "pH": 7.0 + week / 20,
        }
        for indicator in WEEKLY_INDICATORS:
            rows.append(("site-1", date, indicator, values[indicator]))

    data = pd.DataFrame(
        rows,
        columns=["site_id", "date", "indicator", "value"],
    )
    panel = data.pivot(
        index=["site_id", "date"],
        columns="indicator",
        values="value",
    ).reindex(columns=WEEKLY_INDICATORS)
    panel.columns.name = None
    panel.index = panel.index.set_names(["site_id", "date"])
    sites = pd.DataFrame(
        {"longitude": [100.0], "latitude": [30.0]},
        index=pd.Index(["site-1"], name="site_id"),
    )
    return panel, sites


class ForecastingFeatureTests(unittest.TestCase):
    def test_training_rows_use_previous_week_indicators_only(self):
        panel, sites = make_panel()

        supervised = build_supervised_frame(panel, sites)
        final_row = supervised.loc[
            supervised["forecast_date"] == pd.Timestamp("2020-02-03")
        ].iloc[0]

        self.assertEqual(final_row["target"], 6.0)
        self.assertEqual(final_row["CODMn_lag_1"], 5.0)
        self.assertEqual(final_row["CODMn_lag_2"], 4.0)
        self.assertEqual(final_row["NH4N_lag_1"], 0.4)
        self.assertEqual(final_row["source_date"], pd.Timestamp("2020-01-27"))
        self.assertEqual(
            len([column for column in feature_columns() if "_lag_" in column]),
            len(WEEKLY_INDICATORS) * 4,
        )

    def test_missing_source_week_is_not_labeled_as_one_week_forecast(self):
        panel, sites = make_panel()
        missing_date = pd.Timestamp("2020-01-27")
        panel = panel.drop(index=("site-1", missing_date))

        supervised = build_supervised_frame(panel, sites)

        self.assertNotIn(
            pd.Timestamp("2020-02-03"),
            set(supervised["forecast_date"]),
        )

    def test_latest_forecast_is_seven_days_after_latest_observation(self):
        panel, sites = make_panel()

        forecasts = build_forecast_frame(panel, sites)
        row = forecasts.iloc[0]

        self.assertEqual(row["source_date"], pd.Timestamp("2020-02-03"))
        self.assertEqual(row["forecast_date"], pd.Timestamp("2020-02-10"))
        self.assertEqual(row["CODMn_lag_1"], 6.0)

    def test_residual_model_uses_fallback_when_target_lag_is_missing(self):
        class ConstantModel:
            def __init__(self, value):
                self.value = value

            def predict(self, features):
                return [self.value] * len(features)

        features = pd.DataFrame({"CODMn_lag_1": [6.0, float("nan")]})
        predictions = predict_with_strategy(
            ConstantModel(0.5),
            ConstantModel(9.0),
            "persistence_residual",
            features,
            "CODMn",
        )

        self.assertEqual(predictions.tolist(), [6.5, 9.0])


if __name__ == "__main__":
    unittest.main()
