# Roadmap — what is done, what comes next

For anyone picking up backend (BE) or frontend (FE) work. Read this first, then
[`AGENTS.md`](../AGENTS.md) (rules and commands) and
[`docs/api/README.md`](api/README.md) (API contract).

Last updated: 2026-12-11.

## Start in 10 minutes

```powershell
git clone https://github.com/1172005thinh/waterdash.git; cd waterdash
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m backend.scripts.download_data   # data/raw/weekly.csv, md5-checked
.\.venv\Scripts\python.exe -m backend.scripts.load_weekly     # ETL + imputation -> SQLite (~15 s)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
# open http://127.0.0.1:8000/api/docs  — try every endpoint there
.\.venv\Scripts\python.exe -m pytest -q                       # all tests must pass
```

Linux/macOS: use `.venv/bin/python` instead of `.\.venv\Scripts\python.exe`.

## Done

| Area | What exists | Docs |
|---|---|---|
| Data | Download script (v2 `weekly.csv`, md5), cleaning rules (`ok` / `suspect` / `invalid`) | [data/README.md](../data/README.md) |
| BE: ETL | CSV → SQLite (`data/waterdash.sqlite3`), rebuilt atomically, ~15 s | [AGENTS.md](../AGENTS.md) |
| BE: read API | `/health`, `/dataset`, `/indicators` (GB 3838 limits), `/overview`, `/alerts`, `/sites` (+ map bbox & `latest_class`), `/sites/{id}` (+ `forecast`), `/sites/{id}/measurements` (+ `class`), `/sites/{id}/measurements.csv`, `/forecasts` | [api/README.md](api/README.md), [api/openapi.json](api/openapi.json) |
| BE: imputation | Gaps ≤ 4 weeks filled (linear, chosen by masked evaluation), stored apart from real data, `/imputation` endpoint | [imputation.md](imputation.md) |
| ML | CODMn 1-week forecast pipeline (`ml/train.py`, `ml/predict.py`), precomputed in ETL and served via `/forecasts` and `/sites/{id}` | [README.md](../README.md) |
| FE: dashboard | Static HTML/CSS/ES-modules SPA in `web/` (Leaflet + ECharts, EN/VI, light/dark/auto theme, overview/sites/imputation/settings, alerts drawer, CSV export) | [web/index.html](../web/index.html) |
| Deploy | Multi-target `deploy/docker/Dockerfile` (`base`/`test`/`api`/`ml`), `deploy/docker-compose.yml`, nginx reverse proxy (`:8080`) | [docker-compose.yml](../deploy/docker-compose.yml) |
| Tooling | Shared AI-agent instructions, pytest + ruff config, PR template | [AGENTS.md](../AGENTS.md) |

Not started: `B7` CI (GitHub Actions), optional `B8` provinces, ML tasks `M1`–`M4`, and AWS `A2`–`A18`.

## Facts every task must respect

- Data is historical: **2007-10-29 → 2018-12-24**. "This week" = `data_end` from
  `GET /api/v1/dataset`, never the real current date.
- There is **no WQI column**. Quality is shown as GB 3838-2002 classes I–V (worst
  indicator decides). The ML model forecasts **CODMn** only — never label it WQI.
- Missing weeks are common; long outages stay `missing`. Gap-filled values have
  `is_imputed: true` and must look different from real data.
- No province/basin data: "area" = map bounding box.
- Always show the dataset citation (license not stated on Figshare).

## Next tasks

Status: `todo` / `doing (name)` / `review (PR #)` / `done`. To claim a task, put
your name in **Status** in your first PR (or tell the group), one branch per task,
PR into `main`. IDs are stable; reference them in branch names (e.g. `feat/b1-classes`).

### Backend

| ID | Task | Depends on | Done when | Status |
|---|---|---|---|---|
| B1 | **Water-quality class per week.** Compute class I–V or "worse than V" per site-week with the single-factor rule from `backend/app/domain/indicators.py`; return `class`, the indicator that decided it, and `class_estimated: true` if any value was imputed. Add the latest class to `/sites` and `/sites/{id}` (map colouring). Decide and document how pH outside 6–9 counts (proposal: "worse than V"). | — | Pure-function tests for every limit edge; API fields documented; `openapi.json` regenerated | done (feat/waterdash-be-fe) |
| B2 | **Overview endpoint** `GET /overview?min_lon…max_lat`: for `data_end`, count of sites per class, % of sites class III or better, active vs inactive sites. | B1 | Tests with fixture data; example in api/README | done (feat/waterdash-be-fe) |
| B3 | **Alerts** `GET /alerts`: sites whose latest class is worse than III, or dropped a class vs the previous reported week. Backs the "notifications" feature. | B1 | Tests; example in api/README | done (feat/waterdash-be-fe) |
| B4 | **Serve forecasts.** ETL step running `ml.predict` logic into a `forecasts` table; `GET /forecasts` and forecast in `/sites/{id}`. Include `last_observation_date`, `forecast_date`, `model_name`; skip cleanly when no artifact. | ML artifact (see open decisions) | Tests with a stub model (no joblib file in tests) | done (feat/waterdash-be-fe) |
| B5 | **CSV export** `GET /sites/{id}/measurements.csv` (same filters as JSON, imputed flag column, citation line). | — | Test for headers/content | done (feat/waterdash-be-fe) |
| B6 | **Docker.** `Dockerfile` for the API (non-root, healthcheck on `/api/v1/health`), ETL on start or as a one-shot service, `deploy/docker-compose.yml` with nginx serving `web/` and proxying `/api/`, SQLite on a volume. | Lead: server details | `docker compose up` works on the server | done (feat/waterdash-be-fe) |
| B7 | **CI.** GitHub Actions running `ruff check` + `pytest`. `.gitignore` currently ignores `.github/*` except a few files — un-ignore `.github/workflows/` (Lead decides). | Lead | Workflow green on a PR | todo |
| B8 | *(optional)* Province per site from coordinates (public-domain Natural Earth admin-1 boundaries, point-in-polygon in ETL) + `province` filter. | — | Every site has a province; tests | todo |

### Frontend

| ID | Task | Depends on | Done when | Status |
|---|---|---|---|---|
| F1 | **Skeleton.** Static site in `web/` (served by nginx later), one API client module for `/api/v1` with the error envelope, page header "data as of `data_end`", footer with citation. Local dev on port 8080 (already allowed by backend CORS). Pick the FE stack with the FE owner. | — | Pages load and call `/health` and `/dataset` | done (feat/waterdash-be-fe) |
| F2 | **Overview page.** Map of `/sites` (e.g. Leaflet + OpenStreetMap, keep tile attribution), area selection → bbox query, KPI cards. Colour by class once B1 lands; until then by active/inactive. | F1 (B1, B2 for full version) | Works against the real API | done (feat/waterdash-be-fe) |
| F3 | **Detail page.** Per-site charts for the 4 indicators with GB 3838 bands from `/indicators`; missing weeks as gaps; imputed points dashed/hollow; `suspect` markers; date range; "real data only" toggle (`include_imputed=false`); data table with flags. | F1 | Checked on site 2 around 2016 (long gap) and early 2018 (filled gap) | done (feat/waterdash-be-fe) |
| F4 | **Imputation quality panel** from `/imputation` (method, max gap, MAE table or chart by gap length). | F1 | Panel renders real numbers | done (feat/waterdash-be-fe) |
| F5 | **Config page.** Theme light/dark/auto (localStorage), default indicator; notification list from `/alerts`. | F1 (B3 for alerts) | Settings persist across reloads | done (feat/waterdash-be-fe) |
| F6 | **Forecast display.** "CODMn forecast for week X", stale-site warning when `last_observation_date` is old. | F1, B4 | Never labelled WQI | done (feat/waterdash-be-fe) |

### ML (owner: ML teammate)

| ID | Task | Status |
|---|---|---|
| M1 | Share `metrics.json` results (does the model beat the persistence baseline?) | todo |
| M2 | Decide whether training uses cleaned and/or imputed data (currently raw values incl. `invalid` ones) | todo |
| M3 | Optional: models for NH4N, DO, pH (`--indicator`) so an overall class can be forecast | todo |
| M4 | Replace deprecated pandas `dt.dayofweek` in `ml/forecasting.py` (warning under pandas 3) | todo |

### Cloud (AWS) — optional second deployment target

Design (Vietnamese): [`docs/aws/`](aws/README.md). Step-by-step plan with files, interfaces and
checks: [`docs/aws/deployment-plan.md`](aws/deployment-plan.md) (task numbers below = plan tasks).
Uses the same Docker image as the self-hosted deployment.

| ID | Task | Depends on | Status |
|---|---|---|---|
| A0 | Architecture, SageMaker, backup/DR and cost design docs | — | done |
| A1 | Multi-target Dockerfile (`api`, `ml`) — also covers the Dockerfile part of B6 | — | done (feat/waterdash-be-fe) |
| A2 | Terraform foundation: state, VPC, S3 + KMS, ECR | AWS login, Lead (`.gitignore` for Terraform files) | todo |
| A3 | ECS Fargate + internal ALB + autoscaling; SQLite pulled from S3 at task start | A1, A2 | todo |
| A4 | CloudFront, S3 web, API Gateway JWT auth, Cognito, WAF | A3, F1 | todo |
| A5–A8 | SageMaker adapters in `ml/sagemaker/` (train entry, serving, batch I/O, evaluation gate) | ML teammate review | todo |
| A9 | `backend/scripts/publish.py` (ETL + forecasts + alerts, integrity check) | B3, B4 | todo |
| A10 | SageMaker Pipeline `waterdash-weekly` + Model Registry | A5–A9 | todo |
| A11 | Step Functions + EventBridge Scheduler + Lambda + SNS weekly refresh | A10 | todo |
| A12 | CloudWatch dashboard/alarms, X-Ray, CloudTrail, Budgets | A3 | todo |
| A13 | GuardDuty, Access Analyzer, security checklist | A2 | todo |
| A14 | GitHub Actions CI + OIDC deploy — also covers B7 | Lead (B7 decision) | todo |
| A15 | AWS Backup, S3 CRR, ECR replication, restore drill | A2, A11 | todo |
| A16 | Replayed IoT streaming: IoT Core → Kinesis → Lambda → DynamoDB/Firehose | A4 | todo |
| A17 | Glue Data Catalog + Athena over the data lake | A2 | todo |
| A18 | Load tests and scaling evidence | A4 (A16 for streaming) | todo |

## Open decisions (Lead)

1. How the trained model file (`ml/artifacts/*.joblib`, git-ignored) reaches `hungthinhcloud`: trained there, or copied (ETL skips forecasts cleanly when absent).
2. Production server details for `hungthinhcloud`: OS, Docker/Compose versions, domain, TLS/HTTPS setup (local Docker Compose stack runs on `:8080`).
3. Un-ignoring `.github/workflows/` for CI (`B7`).
4. Dataset license: confirm before the dashboard is public.
5. Frontend stack: **settled** — static HTML/CSS/ES-modules in `web/` with Leaflet + ECharts, served by nginx (no Node build step).
6. Whether to deploy on AWS (`A2`–`A18`) in addition to `hungthinhcloud`. If yes, decision 1 is answered
   by the SageMaker Model Registry (model artifacts in S3), see [`docs/aws/ml-sagemaker.md`](aws/ml-sagemaker.md).

## Suggested order

`B1`–`B6`, `F1`–`F6`, and `A1` are complete on `feat/waterdash-be-fe`. Next: `B7` (CI with the Lead before the demo), optional `B8` (provinces), ML `M1`–`M4`, and optional AWS `A2`–`A18`.
