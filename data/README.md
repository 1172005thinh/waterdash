# Dataset

The raw dataset files are local inputs and are not committed to Git. The
forecasting pipeline and the backend ETL both use `raw/weekly.csv`.

## Source and license

China water-quality dataset on
[Figshare](https://doi.org/10.6084/m9.figshare.22584742.v2) (version 2).
Citation: Lin, J. et al. (2023). *A water quality dataset in China*. figshare.
Dataset. https://doi.org/10.6084/m9.figshare.22584742.v2

**License:** the Figshare record does not state a license (API checked
2026-12-10 for v2 and v4). Keep the citation everywhere the data is shown, and
confirm the license before making the dashboard public.

## Getting the file

```powershell
.\.venv\Scripts\python.exe -m backend.scripts.download_data
```

Downloads `weekly.csv` into `data/raw/` and verifies md5
`e5359de0f0ba74b9e684b74205b6ad97` (28.6 MB). The v4 file `weekly_land.csv` has
the same checksum, so v2 and v4 weekly data are identical.

## What is inside `weekly.csv`

Long-form data: each row is one indicator measurement for a monitoring site and
date. Columns: `MonitoringLocationIdentifier`, `LongitudeMeasure_WGS84`,
`LatitudeMeasure_WGS84`, `MonitoringYear`, `MonitoringWeek`, `MonitoringDate`
(`d/m/YYYY`, always a Monday), `MonitoringLocationDescriptionText` (site name,
pinyin), `IndicatorsName`, `Value`, `Unit`, `SourceProvider`.

- 149 sites from CNEMC, 217,751 rows, 2007-10-29 → 2018-12-24.
- Indicators: `CODMn`, `NH4N`, `DO` (mg/L) and `pH`. There is no WQI column, so the
  initial model forecasts CODMn, not an overall WQI.
- No province or river-basin column (the separate `Monitoring_sites` shapefile
  only has id, coordinates and source).
- Missing data: 125 of 583 weeks have no data for any site; the longest gaps are
  2016-05-16 → 2016-12-19 (32 weeks) and 2017-02-20 → 2017-07-17 (22 weeks).
  Inside a reported week each indicator is ~99% present.

## Cleaning rules (backend ETL)

Defined in `backend/app/domain/indicators.py`. These are project choices based
on physical plausibility and the observed distribution, not part of GB 3838.

| Indicator | `invalid` (value → NULL, raw kept) | `suspect` (kept, flagged) |
|---|---|---|
| pH | < 2 or > 13 | < 5 or > 10 |
| DO | < 0 or > 25 | = 0 or > 20 |
| CODMn | < 0 | = 0 or > 50 |
| NH4N | < 0 or > 100 | > 30 |

Result on the full file: 13 invalid and 248 suspect values out of 217,751.
Note for model training: `ml/` currently reads the raw values, including these.

## Imputation

Short gaps (≤ 4 weeks, real values on both sides) are filled during the ETL and
stored separately from real data. Method, rules and evaluation results:
[`docs/imputation.md`](../docs/imputation.md).
