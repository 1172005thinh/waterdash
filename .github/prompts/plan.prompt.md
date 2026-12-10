---
agent: agent
description: Create a phased implementation plan before writing any code
---

# Implementation Planner

Before writing code for this task, read `AGENTS.md` and produce a structured plan.

## Steps

1. **Clarify the goal** — restate the requirement in one sentence; flag ambiguities.
2. **Research first** — find existing code to reuse (e.g. `ml/forecasting.py` helpers,
   existing routers/services). Do not reinvent what already exists.
3. **Identify dependencies** — new packages, environment variables, DB tables, ML artifacts.
4. **Break into phases**, each independently reviewable:
   - Phase 1: Schema / data access (SQLite tables, repositories)
   - Phase 2: Service logic + unit tests
   - Phase 3: API routes + `TestClient` integration tests
   - Phase 4: Frontend consumer / deployment config
5. **Identify risks** — data gaps, CODMn-vs-WQI confusion, stale sites, Docker volumes.
6. **Define done** — acceptance criteria (tests pass, ruff clean, docs updated).

## Output Format

```
## Goal
## Reuse Opportunities
## Dependencies
## Phases
### Phase 1 — [Name]
- [ ] Task
## Risks
## Definition of Done
- [ ] Tests pass (`python -m pytest -q`)
- [ ] `ruff check .` clean
- [ ] AGENTS.md / README updated if commands or API changed
```
