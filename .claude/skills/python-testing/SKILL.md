---
name: python-testing
description: Test-first workflow and pytest patterns for waterdash — unit tests for data/feature helpers, FastAPI TestClient integration tests with a temporary SQLite database, fixtures that avoid real datasets and model artifacts, and coverage. Use when writing features, fixing bugs, or adding endpoints.
---

# Python Testing (pytest + FastAPI)

## When to Activate

- New endpoint, service, repository, or ETL step
- Bug fix (write the failing regression test first)
- Refactoring (tests must stay green)

## TDD Cycle

1. **RED** — write a test for the behavior; run it; it must fail for the right reason.
2. **GREEN** — minimal implementation; run it; it passes.
3. **IMPROVE** — refactor; keep the suite green.

## Layout

```
tests/
  conftest.py                         # shared fixtures (temp DB, client, sample rows)
  test_water_quality_forecasting.py   # existing ML tests (unittest style, keep working)
  backend/
    test_sites_api.py
    test_measurements_repository.py
```

pytest runs `unittest.TestCase` classes too, so the existing ML tests keep working.
Add `pytest` and `pytest-cov` to `backend/requirements.txt` (or a dev requirements file).

## Rules

- Tests never read `data/raw/` or `ml/artifacts/`; build tiny data in code
  (see `make_panel()` in `tests/test_water_quality_forecasting.py`).
- One behavior per test; name it after the behavior:
  `test_measurements_returns_404_for_unknown_site`.
- Use a real temp SQLite file instead of mocking the database.
- Arrange / Act / Assert, with blank lines between them.

## Fixtures

```python
# tests/conftest.py
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings, get_settings
from backend.app.db import init_schema
from backend.app.main import create_app


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test.sqlite3"
    with sqlite3.connect(path) as conn:
        init_schema(conn)
        conn.execute("INSERT INTO sites VALUES (?, ?, ?)", ("site-1", 100.0, 30.0))
        conn.executemany(
            "INSERT INTO measurements (site_id, date, indicator, value) VALUES (?, ?, ?, ?)",
            [
                ("site-1", "2020-01-06", "CODMn", 2.0),
                ("site-1", "2020-01-13", "CODMn", None),   # missing value
                ("site-1", "2020-01-20", "CODMn", 3.0),
            ],
        )
    return path


@pytest.fixture
def client(db_path: Path, tmp_path: Path) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(
        db_path=db_path,
        model_path=tmp_path / "missing.joblib",   # forecasting disabled in tests
    )
    with TestClient(app) as test_client:
        yield test_client
```

## API Integration Tests

```python
def test_measurements_returns_rows_in_date_order(client):
    response = client.get("/api/v1/sites/site-1/measurements", params={"indicator": "CODMn"})

    assert response.status_code == 200
    dates = [row["date"] for row in response.json()["data"]]
    assert dates == sorted(dates)


def test_measurements_returns_404_for_unknown_site(client):
    response = client.get("/api/v1/sites/nope/measurements")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_measurements_rejects_unknown_indicator(client):
    response = client.get("/api/v1/sites/site-1/measurements", params={"indicator": "WQI"})

    assert response.status_code == 422


def test_health_is_ok(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
```

## Unit Tests (pure logic)

```python
def test_parse_weekly_date_converts_ddmmyyyy_to_iso():
    assert parse_weekly_date("06/01/2020") == date(2020, 1, 6)


@pytest.mark.parametrize("raw", ["", "abc", "32/01/2020"])
def test_parse_weekly_date_rejects_invalid_input(raw):
    with pytest.raises(ValueError):
        parse_weekly_date(raw)
```

## Mocking

- Prefer dependency overrides (`app.dependency_overrides`) over `unittest.mock.patch`.
- For forecasting, inject a stub artifact with a `predict()` method (like the
  `ConstantModel` in the existing ML tests) instead of loading joblib files.
- Never call the network in tests.

## Commands

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/backend -q -k measurements
.\.venv\Scripts\python.exe -m pytest --cov=backend --cov-report=term-missing
```

Coverage target: aim for ~80% on `backend/`; cover every error path of each endpoint.

## Checklist

- [ ] Failing test written before the fix/feature
- [ ] Happy path, not-found, validation (422), and empty-result cases covered
- [ ] Missing-value rows (`value IS NULL`) covered where data is returned
- [ ] No dependency on real data or artifacts; no network
- [ ] Full suite passes (`pytest -q`) and the result is reported honestly
