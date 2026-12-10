"""Runtime configuration, read once from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="WATERDASH_", extra="ignore")

    # SQLite file produced by `python -m backend.scripts.load_weekly`.
    db_path: Path = Path("data/waterdash.sqlite3")
    # JSON list in env, e.g. WATERDASH_CORS_ORIGINS='["https://example.org"]'.
    cors_origins: list[str] = ["http://localhost:8080", "http://127.0.0.1:8080"]
    # Serve Swagger UI at /api/docs and the schema at /api/openapi.json.
    enable_docs: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
