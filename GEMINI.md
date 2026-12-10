# GEMINI.md

All project rules live in `AGENTS.md` (shared by every agent tool):

@AGENTS.md

Task playbooks are in `.agents/skills/<name>/SKILL.md`; read the relevant one
before starting a matching task (backend, API design, testing, security, ML).

## Current Project State & Gemini's Role

- **Role:** Orchestrator & Backend/Frontend Lead implementing `B1`–`B6` (GB 3838 classes, overview, alerts, CODMn forecast serving, CSV export, Docker + nginx) and `F1`–`F6` (static HTML/CSS/ES-module SPA in `web/`).
- **UI/UX Direction:** Blue-teal WQIndex palette + calm glassmorphism cards inspired by `miotGarden` — **less text, more icons** (scannable icon-first labels, compact tooltips, English default with EN/VI toggle, light/dark/auto theme).
- **6-Subagent Team:**
  1. `backend-dev` (+ `fastapi-reviewer`, `security-reviewer`) — FastAPI endpoints, SQLite queries, ETL forecasts.
  2. `frontend-dev` (+ `a11y-architect`) — `web/` SPA with Leaflet + ECharts.
  3. `qa-tester` / `tdd-guide` — pytest unit/integration suites (≥ 80% backend coverage) + `ruff`.
  4. `browser` — Chrome DevTools live UI & network verification on `http://localhost:8080`.
  5. `doc-updater` — OpenAPI export, `docs/api/README.md`, `docs/ROADMAP.md`, `AGENTS.md`, walkthrough.
  6. Orchestrator & DevOps — `CHECKLIST.md`, `deploy/` Docker & nginx, git workflow.
- **Python 3.11 Docker Workflow:** Local verification runs inside the `python:3.11-slim` Docker image (`deploy/docker-compose.yml` `--profile test` / `--profile etl`) to prevent host Python version drift and ensure `joblib` compatibility with `ml/` and `api`.
