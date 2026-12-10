---
agent: agent
description: Test-driven development cycle — write the test first, then implement
---

# TDD Workflow

Follow RED → GREEN → IMPROVE. Do not write implementation before a failing test exists.
See `.agents/skills/python-testing/SKILL.md` for fixtures and patterns.

## Cycle

1. **RED** — write a test describing the behavior (Arrange-Act-Assert, descriptive
   name such as `test_list_sites_returns_404_for_unknown_site`). Run it; it must fail.
2. **GREEN** — write the minimum code to pass. Run it; it must pass.
3. **IMPROVE** — refactor names and structure; keep the suite green.

## Layers

- [ ] Unit — pure functions (parsing, feature building, WQI/indicator helpers)
- [ ] Integration — FastAPI endpoints via `TestClient` with a temp SQLite DB
- [ ] Smoke — app starts and `GET /api/v1/health` returns 200

## Quality gates

- [ ] `python -m pytest -q` passes, no skipped tests without a reason
- [ ] Edge cases: unknown site, empty date range, missing values, invalid query params
- [ ] Tests don't depend on `data/raw/` or `ml/artifacts/`

## Anti-patterns

- Testing implementation details instead of behavior
- Mocking the database when a temp SQLite file is cheap and realistic
- Assertions that always pass
