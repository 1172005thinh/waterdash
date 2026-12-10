---
agent: agent
description: Security review of FastAPI endpoints, config, Docker and dependencies
---

# Security Review

Review the selected code or the current branch diff. Use
`.agents/skills/security-review/SKILL.md` for detailed patterns.

## Checklist

### Secrets & configuration
- [ ] No hardcoded keys, passwords or tokens; values come from env vars
- [ ] Required env vars validated at startup; `.env` not committed

### Input validation & injection
- [ ] Path/query params validated with Pydantic/FastAPI types and bounds
- [ ] All SQL parameterized (`?` placeholders), no f-string SQL
- [ ] File paths from user input never reach `open()` / `Path()` unchecked
- [ ] No `subprocess` with user input; no `pickle`/`joblib.load` of user-supplied files

### Exposure
- [ ] Error responses contain no stack traces, SQL or filesystem paths
- [ ] CORS limited to the dashboard origin, not `*` in production
- [ ] Docs endpoints (`/docs`) intentionally exposed or disabled
- [ ] Logs contain no secrets

### Infrastructure
- [ ] Container runs as non-root; SQLite file on a volume with correct permissions
- [ ] nginx enforces HTTPS and sets security headers; rate limiting on public routes
- [ ] Only required ports exposed

### Dependencies
- [ ] `pip-audit -r <requirements file>` clean or findings explained
- [ ] Versions bounded in requirements files

## Output format

```
**[CRITICAL|HIGH|MEDIUM|LOW]** — [category]
Location: file:line
Issue: what is wrong and why it matters
Fix: concrete remediation

Summary: Critical N / High N / Medium N — Safe to merge: yes/no
```
