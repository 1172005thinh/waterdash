# waterdash API v1 — contract for the frontend

Base path: `/api/v1`. JSON, `snake_case`, dates `YYYY-MM-DD` (weeks start on Monday).
Full schema: [`openapi.json`](openapi.json) (regenerate with
`python -m backend.scripts.export_openapi`). Interactive docs when the server runs:
`http://127.0.0.1:8000/api/docs`.

## Run locally

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m backend.scripts.download_data   # data/raw/weekly.csv (md5 checked)
.\.venv\Scripts\python.exe -m backend.scripts.load_weekly     # -> data/waterdash.sqlite3 (~30 s)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
```

## Things the UI must know

- **The data is historical: 2007-10-29 → 2018-12-24.** Treat `GET /dataset` →
  `data_end` as "this week"; don't use the browser's current date.
- Only 4 weekly indicators exist: `CODMn`, `NH4N`, `DO`, `pH`. **There is no WQI**;
  quality classes I–V come from GB 3838-2002 limits in `GET /indicators`.
- **GB 3838-2002 single-factor class evaluation:** A week's water-quality `class`
  (`"I"`, `"II"`, `"III"`, `"IV"`, `"V"`, `"worse_than_V"`, or `null` when no
  indicator has a value) is decided by the worst available indicator among
  `CODMn`, `NH4N`, `DO`, and `pH`.
  - `pH` rule: `pH` within `[6, 9]` evaluates to `"I"`; `pH` outside `[6, 9]`
    evaluates to `"worse_than_V"`.
  - `deciding_indicator`: the indicator code that caused the worst class (on ties,
    the first in `CODMn`, `NH4N`, `DO`, `pH` order).
  - `class_estimated`: `true` when at least one evaluated indicator for that week
    is gap-filled (`is_imputed: true`).
  - `/sites` and `/sites/{site_id}` expose `latest_class`,
    `latest_deciding_indicator`, and `latest_class_estimated`; `/sites/{site_id}`
    (`latest`) and `/sites/{site_id}/measurements` expose `class`,
    `deciding_indicator`, and `class_estimated`.
- **Forecasts are `CODMn`-only (never WQI):** Precomputed 1-week-ahead forecasts
  predict `CODMn` only (`GET /forecasts` and `forecast` on `GET /sites/{site_id}`).
  Never label a `CODMn` forecast as "WQI" in UI text. Because a site's latest
  observation may lag behind `data_end`, check `is_stale`
  (`last_observation_date < data_end`), `weeks_behind_dataset`,
  `last_observation_date`, and `forecast_date` so the UI can flag outdated
  forecasts.
- Missing data is common (≈125 of 583 weeks have no data at any site, e.g. 2016-05 → 2016-12).
  Week `status`: `observed` (has real values), `imputed` (only gap-filled values),
  `missing` (nothing) — draw `missing` weeks as gaps.
- Short gaps (≤ 4 weeks) are gap-filled: `is_imputed: true` + `impute_method`. Draw them
  differently from real data (e.g. dashed line / hollow marker). Use
  `include_imputed=false` for real data only. See [../imputation.md](../imputation.md).
- Each value carries `quality_flag`: `ok`, `suspect` (kept, show a warning marker),
  `invalid` (real value removed), `missing` (not measured). For a filled value it says
  *why* filling was needed (`missing` or `invalid`).
- There is no province/basin field. "Area" = map bounding box (`min_lon`…`max_lat`,
  all four bounds required when filtering).

## Endpoints

| Method & path | Purpose |
|---|---|
| `GET /health` | `{status, database}`; 503 if the DB is not loaded |
| `GET /dataset` | Citation, DOI, license note, `data_start`, `data_end`, counts |
| `GET /indicators` | Name, unit, GB 3838 class limits I–V, cleaning rules |
| `GET /overview` | Active/inactive site counts, GB 3838 class breakdown, `%` class III or better; optional bbox |
| `GET /alerts` | Sites with latest class worse than III (`worse_than_iii`) or deteriorated vs previous reported week (`class_drop`); optional bbox, `limit` (1–500, default 200) |
| `GET /sites` | All sites (`per_page` ≤ 500, default 200 → one call is enough) with `latest_class*`; optional bbox |
| `GET /sites/{site_id}` | Site metadata + `latest` week (`values`, `class`, `deciding_indicator`, `class_estimated`) + `forecast` (`CODMn`) |
| `GET /sites/{site_id}/measurements` | Weekly series with `class`, `deciding_indicator`, `class_estimated`; `indicator` (repeatable), `start`, `end`, `include_imputed` (default `true`) |
| `GET /sites/{site_id}/measurements.csv` | CSV download of the weekly series (`text/csv; charset=utf-8`, `# Citation:` / `# License:` / `# Site:` headers); same query params as `/measurements` |
| `GET /forecasts` | Precomputed 1-week-ahead forecasts (`indicator` default `CODMn`, `site_id`, optional bbox) with staleness metadata |
| `GET /imputation` | Gap-filling rule, method per indicator, counts, masked-evaluation table (for an "imputation quality" panel) |

Errors always look like:

```json
{"error": {"code": "not_found", "message": "Site 'abc' not found"}}
{"error": {"code": "validation_error", "message": "Request validation failed",
           "details": [{"field": "per_page", "message": "...", "type": "less_than_equal"}]}}
```

## Example responses and schemas

`GET /api/v1/sites?per_page=1` (schema example; `latest_class*` reflect the site's latest week)

```json
{
  "data": [{
    "site_id": "1", "name": "xinjiang 63tuan yilihe daqiao",
    "longitude": 80.6666489, "latitude": 43.838487,
    "source": "China National Environmental Monitoring Centre (CNEMC)",
    "first_date": "2012-05-28", "last_date": "2018-12-24", "n_weeks": 235, "is_active": true,
    "latest_class": "II", "latest_deciding_indicator": "CODMn", "latest_class_estimated": false
  }],
  "meta": {"total": 149, "page": 1, "per_page": 1}
}
```

`GET /api/v1/sites/{site_id}` extends `SiteOut` with:
- `latest`: `{date, values, class, deciding_indicator, class_estimated}` (or `null` when empty)
- `forecast`: `ForecastOut` for `CODMn` (or `null` when no forecast is stored for the site)

`GET /api/v1/sites/2/measurements?indicator=CODMn&start=2018-01-29&end=2018-02-19`
(a 2-week gap that is filled)

```json
{
  "data": [
    {"date": "2018-01-29", "status": "observed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "ok", "is_imputed": false, "impute_method": null}},
     "class": "II", "deciding_indicator": "CODMn", "class_estimated": false},
    {"date": "2018-02-05", "status": "imputed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "missing", "is_imputed": true, "impute_method": "linear"}},
     "class": "II", "deciding_indicator": "CODMn", "class_estimated": true},
    {"date": "2018-02-12", "status": "imputed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "missing", "is_imputed": true, "impute_method": "linear"}},
     "class": "II", "deciding_indicator": "CODMn", "class_estimated": true},
    {"date": "2018-02-19", "status": "observed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "ok", "is_imputed": false, "impute_method": null}},
     "class": "II", "deciding_indicator": "CODMn", "class_estimated": false}
  ],
  "meta": {"site_id": "2", "start": "2018-01-29", "end": "2018-02-19", "indicators": ["CODMn"],
           "n_weeks": 4, "n_missing_weeks": 0, "n_imputed_values": 2}
}
```

A long outage stays missing, e.g. `?indicator=CODMn&start=2016-05-01&end=2016-05-25` returns
`2016-05-02` and `2016-05-09` as `observed`, then `2016-05-16` and `2016-05-23` as `missing`
(`value: null`, `is_imputed: false`, `class: null`, `deciding_indicator: null`, `class_estimated: false`).

`GET /api/v1/sites/{site_id}/measurements.csv`

Returns `Content-Type: text/csv; charset=utf-8` and `Content-Disposition: attachment; filename="site-{site_id}-measurements.csv"` with three comment header lines followed by long-form rows (one row per week × selected indicator):

```csv
# Citation: Lin, J. et al. (2023). A water quality dataset in China. figshare. Dataset. https://doi.org/10.6084/m9.figshare.22584742.v2
# License: License not stated on the Figshare record; confirm before public release. Always keep the citation.
# Site: 2 (...)
date,status,class,deciding_indicator,class_estimated,indicator,value,quality_flag,is_imputed,impute_method
2018-01-29,observed,II,CODMn,false,CODMn,2.2,ok,false,
2018-02-05,imputed,II,CODMn,true,CODMn,2.2,missing,true,linear
```

`GET /api/v1/overview` (optional `min_lon`, `min_lat`, `max_lon`, `max_lat`)

- `class_counts`: counts by `"I"`, `"II"`, `"III"`, `"IV"`, `"V"`, `"worse_than_V"`, `"unknown"` for active sites (`last_date == data_end`).
- `all_sites_class_counts`: counts by each site's latest class across all sites in the bounding box.
- `pct_class_iii_or_better`: percentage of active sites with a known class that are Class `I`, `II`, or `III` (`null` when no active sites have a known class).

```json
{
  "as_of": "2018-12-24",
  "total_sites": 149,
  "active_sites": 140,
  "inactive_sites": 9,
  "class_counts": {"I": 10, "II": 60, "III": 40, "IV": 18, "V": 7, "worse_than_V": 5, "unknown": 0},
  "all_sites_class_counts": {"I": 11, "II": 64, "III": 43, "IV": 19, "V": 7, "worse_than_V": 5, "unknown": 0},
  "pct_class_iii_or_better": 78.6
}
```

`GET /api/v1/alerts` (optional `min_lon`, `min_lat`, `max_lon`, `max_lat`, `limit` 1–500 default 200)

- Triggered when a site's latest reported week has `class` in `IV`, `V`, `worse_than_V` (`reasons` includes `"worse_than_iii"`) or worsened vs its previous reported week (`reasons` includes `"class_drop"`).
- `severity`: `"critical"` for `V` or `worse_than_V`, `"warning"` otherwise.
- Sorted by `severity` (`critical` first), `is_active` (`true` first), worst `class`, then `site_id`. `meta.total`, `meta.critical`, and `meta.warning` count all matching alerts before `limit` truncation.

```json
{
  "data": [{
    "site_id": "12", "site_name": "...", "date": "2018-12-24",
    "class": "V", "deciding_indicator": "NH4N", "class_estimated": false,
    "previous_date": "2018-12-17", "previous_class": "III",
    "reasons": ["worse_than_iii", "class_drop"],
    "severity": "critical", "is_active": true
  }],
  "meta": {"total": 1, "critical": 1, "warning": 0, "as_of": "2018-12-24"}
}
```

`GET /api/v1/forecasts` (query params: `indicator` default `"CODMn"`, `site_id`, optional bbox `min_lon`…`max_lat`)

- Serves precomputed next-week `CODMn` forecasts (never WQI).
- `meta.available` is `false` when no forecasts exist for the requested indicator (e.g. if `WATERDASH_MODEL_PATH` was missing during ETL).
- `is_stale` is `true` when `last_observation_date < data_end`; `weeks_behind_dataset` is the number of whole weeks behind `data_end`.

```json
{
  "data": [{
    "site_id": "1", "site_name": "xinjiang 63tuan yilihe daqiao",
    "indicator": "CODMn",
    "last_observation_date": "2018-12-24", "forecast_date": "2018-12-31",
    "last_value": 2.4, "predicted_value": 2.5, "predicted_class": "II",
    "model_name": "ridge", "created_at": "2026-12-10T00:00:00Z",
    "is_stale": false, "weeks_behind_dataset": 0
  }],
  "meta": {
    "total": 149, "indicator": "CODMn", "model_name": "ridge",
    "data_end": "2018-12-24", "available": true
  }
}
```

`GET /api/v1/imputation` (shortened)

```json
{"max_gap_weeks": 4,
 "methods": {"CODMn": "linear", "DO": "linear", "NH4N": "linear", "pH": "linear"},
 "n_imputed_values": 28065,
 "imputed_by_indicator": {"CODMn": 7006, "DO": 7048, "NH4N": 7046, "pH": 6965},
 "evaluation": [{"indicator": "CODMn", "method": "linear", "gap_weeks": 1, "n": 2951,
                 "mae": 0.642, "rmse": 2.010, "nmae": 0.104}],
 "description": "Temporal gap filling per site and indicator. ..."}
```

`GET /api/v1/indicators` (one item)

```json
{"code": "CODMn", "name": "Permanganate index (CODMn)", "unit": "mg/L",
 "comparison": "at_most", "class_limits": {"I": 2.0, "II": 4.0, "III": 6.0, "IV": 10.0, "V": 15.0},
 "allowed_range": null, "note": null, "quality_rules": {"...": "..."}}
```

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `WATERDASH_DB_PATH` | `data/waterdash.sqlite3` | SQLite file built by the ETL |
| `WATERDASH_MODEL_PATH` | `ml/artifacts/codmn_weekly.joblib` | Trained ML forecast artifact used by the ETL (optional; forecasts are skipped when missing) |
| `WATERDASH_CORS_ORIGINS` | `["http://localhost:8080","http://127.0.0.1:8080"]` | JSON list of allowed origins |
| `WATERDASH_ENABLE_DOCS` | `true` | Serve `/api/docs` and `/api/openapi.json` |

## Roadmap

See [../ROADMAP.md](../ROADMAP.md) for project status and remaining milestones. New fields will be added without breaking existing ones.
