---
name: verification-loop
description: Pre-PR verification for waterdash — import/startup check, ruff lint, tests with coverage, dependency audit, secret scan, and diff review, ending with a pass/fail report. Use after finishing a feature or refactor and before opening a PR.
---

# Verification Loop

Run these phases in order. Stop and fix on a hard failure; report honestly.
Commands are PowerShell from the repo root; on Linux/macOS use `.venv/bin/python`.

## Phase 1: Import / Startup

```powershell
.\.venv\Scripts\python.exe -c "import ml.forecasting"
.\.venv\Scripts\python.exe -c "from backend.app.main import create_app; create_app()"
```

If the app cannot be imported or created, STOP and fix.

## Phase 2: Lint

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
```

Install with `pip install ruff` if missing. Fix errors; don't blanket-ignore rules.

## Phase 3: Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q --cov=backend --cov-report=term-missing
# Fallback before pytest is installed:
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Report total / passed / failed and coverage. Target ~80% on `backend/`.

## Phase 4: Security

```powershell
.\.venv\Scripts\python.exe -m pip_audit -r ml\requirements.txt
.\.venv\Scripts\python.exe -m pip_audit -r backend\requirements.txt
git grep -nIiE "(password|secret|api[_-]?key|token)\s*=\s*['\"][^'\"]+" -- ':!*.md'
git grep -nE "f\"(SELECT|INSERT|UPDATE|DELETE)" -- "*.py"
```

Also confirm nothing from `data/raw/`, `ml/artifacts/`, `.env` is staged:
`git status --short`.

## Phase 5: Diff Review

```powershell
git diff --stat main...HEAD
git diff main...HEAD
```

Check each changed file for unintended edits, missing error handling, edge cases
(missing values, unknown site, stale forecasts), and docs that need updating
(`AGENTS.md` commands, README, `.env.example`).

## Report

```
VERIFICATION REPORT
===================
Startup:   [PASS/FAIL]
Lint:      [PASS/FAIL] (N issues)
Tests:     [PASS/FAIL] (X/Y passed, Z% coverage)
Security:  [PASS/FAIL] (N findings)
Diff:      N files changed, reviewed

Overall:   [READY / NOT READY] for PR

Issues to fix:
1. ...
```

Skipped a phase (e.g. tool not installed)? Say so in the report instead of marking PASS.
