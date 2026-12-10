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
- Missing data is common (≈125 of 583 weeks have no data at any site, e.g. 2016-05 → 2016-12).
  Week `status`: `observed` (has real values), `imputed` (only gap-filled values),
  `missing` (nothing) — draw `missing` weeks as gaps.
- Short gaps (≤ 4 weeks) are gap-filled: `is_imputed: true` + `impute_method`. Draw them
  differently from real data (e.g. dashed line / hollow marker). Use
  `include_imputed=false` for real data only. See [../imputation.md](../imputation.md).
- Each value carries `quality_flag`: `ok`, `suspect` (kept, show a warning marker),
  `invalid` (real value removed), `missing` (not measured). For a filled value it says
  *why* filling was needed (`missing` or `invalid`).
- There is no province/basin field. "Area" = map bounding box (`min_lon`…`max_lat`).

## Endpoints

| Method & path | Purpose |
|---|---|
| `GET /health` | `{status, database}`; 503 if the DB is not loaded |
| `GET /dataset` | Citation, DOI, license note, `data_start`, `data_end`, counts |
| `GET /indicators` | Name, unit, GB 3838 class limits I–V, cleaning rules |
| `GET /sites` | All sites (`per_page` ≤ 500, default 200 → one call is enough); optional bbox |
| `GET /sites/{site_id}` | Site + `latest` week values |
| `GET /sites/{site_id}/measurements` | Weekly series; `indicator` (repeatable), `start`, `end`, `include_imputed` (default `true`) |
| `GET /imputation` | Gap-filling rule, method per indicator, counts, masked-evaluation table (for an "imputation quality" panel) |

Errors always look like:

```json
{"error": {"code": "not_found", "message": "Site 'abc' not found"}}
{"error": {"code": "validation_error", "message": "Request validation failed",
           "details": [{"field": "per_page", "message": "...", "type": "less_than_equal"}]}}
```

## Example responses (real data, shortened)

`GET /api/v1/sites?per_page=1`

```json
{
  "data": [{
    "site_id": "1", "name": "xinjiang 63tuan yilihe daqiao",
    "longitude": 80.6666489, "latitude": 43.838487,
    "source": "China National Environmental Monitoring Centre (CNEMC)",
    "first_date": "2012-05-28", "last_date": "2018-12-24", "n_weeks": 235, "is_active": true
  }],
  "meta": {"total": 149, "page": 1, "per_page": 1}
}
```

`GET /api/v1/sites/2/measurements?indicator=CODMn&start=2018-01-29&end=2018-02-19`
(a 2-week gap that is filled)

```json
{
  "data": [
    {"date": "2018-01-29", "status": "observed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "ok", "is_imputed": false, "impute_method": null}}},
    {"date": "2018-02-05", "status": "imputed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "missing", "is_imputed": true, "impute_method": "linear"}}},
    {"date": "2018-02-12", "status": "imputed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "missing", "is_imputed": true, "impute_method": "linear"}}},
    {"date": "2018-02-19", "status": "observed",
     "values": {"CODMn": {"value": 2.2, "quality_flag": "ok", "is_imputed": false, "impute_method": null}}}
  ],
  "meta": {"site_id": "2", "start": "2018-01-29", "end": "2018-02-19", "indicators": ["CODMn"],
           "n_weeks": 4, "n_missing_weeks": 0, "n_imputed_values": 2}
}
```

A long outage stays missing, e.g. `?indicator=CODMn&start=2016-05-01&end=2016-05-25` returns
`2016-05-02` and `2016-05-09` as `observed`, then `2016-05-16` and `2016-05-23` as `missing`
(`value: null`, `is_imputed: false`).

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
| `WATERDASH_CORS_ORIGINS` | `["http://localhost:8080","http://127.0.0.1:8080"]` | JSON list of allowed origins |
| `WATERDASH_ENABLE_DOCS` | `true` | Serve `/api/docs` and `/api/openapi.json` |

## Coming next

Water-quality class per week, alerts, CODMn forecasts, CSV export — see the task list in
[../ROADMAP.md](../ROADMAP.md). New fields will be added without breaking existing ones.
