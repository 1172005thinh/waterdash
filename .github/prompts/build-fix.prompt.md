---
agent: agent
description: Systematically diagnose and fix failing tests, import errors, or CI failures
---

# Build / Test Error Resolution

Fix root causes — do not suppress warnings or skip checks.

1. **Capture the full error** — complete traceback, command that failed, Python version.
2. **Categorize**

| Category | Signals |
|----------|---------|
| Import/module | `ModuleNotFoundError`, `ImportError`, running from wrong directory |
| Environment | wrong venv, missing env var, missing `data/raw/` or artifact file |
| Dependency | version conflict, missing package in requirements |
| Test failure | `AssertionError`, unexpected status code |
| Lint | `ruff` rule codes |
| Data | parse errors, date format, non-numeric values |

3. **Fix strategy**
   - Imports: run modules from repo root (`python -m ml.train`), check package `__init__.py`.
   - Dependencies: add bounded versions to the right `requirements.txt`; don't pin blindly.
   - Tests: fix the implementation when behavior is wrong; fix the test only if it is wrong.
   - Lint: fix the code; use `# noqa: <code>` only with a reason.
4. **Verify** — rerun the exact failing command, then the full suite.
5. **Look for siblings** — one root cause often appears in several places.

Never use `--no-verify`, never delete lock/requirements files to "fix" conflicts.
