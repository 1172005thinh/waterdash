---
name: security-review
description: Security checklist and Python/FastAPI patterns for secrets, input validation, SQL injection, file paths, unsafe deserialization, CORS, error exposure, Docker/nginx hardening, and dependency audits. Use when adding endpoints, handling user input or config, or before merging/deploying.
---

# Security Review (Python / FastAPI)

Adapted for waterdash: a public, read-mostly dashboard API on a self-hosted server.
The main risks are injection, leaking internals, unsafe file/artifact handling, and
misconfigured deployment — not payments or user accounts.

## When to Activate

- Adding or changing an endpoint, query parameter, or upload
- Touching config, env vars, Docker, nginx, or CORS
- Loading files (CSV, SQLite, joblib artifacts)
- Before a PR into `main` and before each deployment

## 1. Secrets Management

```python
# BAD
DB_PASSWORD = "hunter2"

# GOOD: settings from environment, validated at startup
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="WATERDASH_")
    admin_token: SecretStr | None = None
```

- [ ] No keys, passwords, tokens, or server IPs/credentials in code or docs
- [ ] `.env` git-ignored; `.env.example` lists names with dummy values
- [ ] `SecretStr` for secret settings so they don't print in logs/reprs

## 2. Input Validation

Let FastAPI/Pydantic validate types and bounds at the boundary:

```python
@router.get("/sites/{site_id}/measurements")
def get_measurements(
    site_id: str = Path(..., min_length=1, max_length=64, pattern=r"^[\w\-.]+$"),
    indicator: Indicator | None = None,                  # Literal enum -> 422 on unknown
    start: date | None = None,
    end: date | None = None,
    limit: int = Query(500, ge=1, le=5000),
): ...
```

- [ ] Every path/query/body field has a type and sensible bounds
- [ ] Enums (`Literal`) for fixed sets such as indicators
- [ ] Date ranges validated (`start <= end`) in the service with a 422

## 3. SQL Injection

```python
# BAD: string formatting
conn.execute(f"SELECT * FROM measurements WHERE site_id = '{site_id}'")

# GOOD: parameters
conn.execute("SELECT * FROM measurements WHERE site_id = ?", (site_id,))
```

- [ ] All values passed as parameters; only fixed SQL fragments are concatenated
- [ ] Sort/column names chosen from an allow-list, never taken raw from the request

## 4. Files and Paths

```python
# BAD: user controls the path
open(Path("data") / request_filename)

# GOOD: fixed, server-side paths from settings only
artifact = joblib.load(settings.model_path)
```

- [ ] No user input reaches `open()`, `Path()`, `send_file`, or `subprocess`
- [ ] `joblib.load` / `pickle.load` only on artifacts produced by our own training —
      they execute code when loaded. Never accept uploaded model files.
- [ ] If CSV upload is ever added: size limit, extension + content check, parse with
      pandas into validated columns, never write to user-chosen paths

## 5. Error and Data Exposure

- [ ] Global handler returns `{"error": {"code", "message"}}` without tracebacks,
      SQL, or filesystem paths; details go to server logs only
- [ ] `debug=False` / no `--reload` in production
- [ ] `/docs` and `/openapi.json` disabled or intentionally public in production
- [ ] Logs contain no secrets or full request bodies with sensitive data

## 6. CORS and Browser Security

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,   # e.g. ["https://waterdash.example.org"]
    allow_methods=["GET"],
    allow_headers=["*"],
)
```

- [ ] No `allow_origins=["*"]` together with `allow_credentials=True`
- [ ] Frontend renders API values with `textContent`, not `innerHTML` (XSS)
- [ ] nginx sets `X-Content-Type-Options`, `X-Frame-Options`/CSP, HSTS on HTTPS

## 7. Authentication (only if admin features are added)

- [ ] Admin/write endpoints (ETL trigger, retrain) protected by a token from env
- [ ] Compare tokens with `secrets.compare_digest`
- [ ] Public dashboard endpoints stay read-only (GET)

## 8. Deployment Hardening

- [ ] Container runs as a non-root user; minimal base image (`python:3.11-slim`)
- [ ] Only nginx publishes ports 80/443; API port is internal to the compose network
- [ ] HTTPS via Let's Encrypt; HTTP redirects to HTTPS
- [ ] nginx `limit_req` rate limiting on `/api/`
- [ ] SQLite volume permissions restricted to the app user
- [ ] Server firewall allows only 22/80/443; SSH key auth only

## 9. Dependency Security

```bash
python -m pip install pip-audit
python -m pip_audit -r ml/requirements.txt
python -m pip_audit -r backend/requirements.txt
```

- [ ] Versions bounded in requirements files (as in `ml/requirements.txt`)
- [ ] No unused dependencies
- [ ] Audit findings fixed or explained in the PR

## Pre-Deployment Checklist

- [ ] Secrets only in server env / `.env`, not in the image or repo
- [ ] All inputs validated; SQL parameterized
- [ ] Error responses scrubbed; docs exposure decided
- [ ] CORS restricted; HTTPS + security headers on nginx
- [ ] Rate limiting enabled
- [ ] Non-root container; only required ports exposed
- [ ] `pip-audit` clean
- [ ] Backup of the SQLite file before migrations

## Resources

- OWASP Top 10: https://owasp.org/www-project-top-ten/
- FastAPI security docs: https://fastapi.tiangolo.com/tutorial/security/
