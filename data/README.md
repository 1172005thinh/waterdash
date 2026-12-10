# Dataset

The raw dataset files are local inputs and are not committed to Git. The
forecasting pipeline uses `raw/weekly.csv`.

The supplied dataset is the China water-quality dataset published on
[Figshare](https://doi.org/10.6084/m9.figshare.22584742.v2), licensed under
CC BY 4.0. Retain the source attribution when reusing or distributing it.

`weekly.csv` is long-form data: each row contains one indicator measurement
for a monitoring site and date. The forecasting code uses the weekly CODMn,
NH4N, DO, and pH measurements. The file does not contain a calculated WQI
column; the initial model therefore forecasts CODMn, not the overall WQI.