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
  Measurements return explicit `status: "missing"` weeks — draw them as gaps.
- Each value carries `quality_flag`: `ok`, `suspect` (kept, show a warning marker),
  `invalid` (value removed → `null`), `missing` (not measured). `is_imputed` will become
  `true` for gap-filled values in a later release; draw those differently (e.g. dashed).
- There is no province/basin field. "Area" = map bounding box (`min_lon`…`max_lat`).

## Endpoints

| Method & path | Purpose |
|---|---|
| `GET /health` | `{status, database}`; 503 if the DB is not loaded |
| `GET /dataset` | Citation, DOI, license note, `data_start`, `data_end`, counts |
| `GET /indicators` | Name, unit, GB 3838 class limits I–V, cleaning rules |
| `GET /sites` | All sites (`per_page` ≤ 500, default 200 → one call is enough); optional bbox |
| `GET /sites/{site_id}` | Site + `latest` week values |
| `GET /sites/{site_id}/measurements` | Weekly series; `indicator` (repeatable), `start`, `end` |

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

`GET /api/v1/sites/2/measurements?indicator=CODMn&start=2016-05-01&end=2016-05-25`

```json
{
  "data": [
    {"date": "2016-05-02", "status": "observed",
     "values": {"CODMn": {"value": 1.4, "quality_flag": "ok", "is_imputed": false}}},
    {"date": "2016-05-09", "status": "observed",
     "values": {"CODMn": {"value": 2.4, "quality_flag": "ok", "is_imputed": false}}},
    {"date": "2016-05-16", "status": "missing",
     "values": {"CODMn": {"value": null, "quality_flag": "missing", "is_imputed": false}}},
    {"date": "2016-05-23", "status": "missing",
     "values": {"CODMn": {"value": null, "quality_flag": "missing", "is_imputed": false}}}
  ],
  "meta": {"site_id": "2", "start": "2016-05-02", "end": "2016-05-23",
           "indicators": ["CODMn"], "n_weeks": 4, "n_missing_weeks": 2}
}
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

Imputation (`is_imputed` values), water-quality class per week, alerts, CODMn forecasts,
CSV export. New fields will be added without breaking existing ones.
