"""Runtime configuration, read once from environment variables / .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="WATERDASH_", extra="ignore")

    # Primary PostgreSQL URL (Amazon RDS or Docker Compose postgres service).
    # Example: postgresql+psycopg://waterdash:waterdash@postgres:5432/waterdash
    database_url: str | None = None
    # Legacy/local fallback path used by offline tests when database_url is unset.
    db_path: Path = Path("data/waterdash.sqlite3")
    # Hive-partitioned Apache Parquet data lake directory (local or container volume).
    parquet_dir: Path = Path("data/parquet")
    # Optional AWS S3 bucket/prefix to mirror Hive-partitioned Parquet for Glue/Athena.
    parquet_s3_bucket: str | None = None
    parquet_s3_prefix: str = "parquet"
    # Secret token protecting /api/v1/admin/* endpoints (disabled when unset).
    admin_token: SecretStr | None = None
    # Maximum allowed CSV upload size in megabytes.
    max_upload_mb: int = 25
    # Default water-quality evaluation standard (vn_wqi | awqi | gb3838).
    default_standard: str = "gb3838"
    # Trained ML forecast artifact (optional; forecasts are skipped when missing).
    model_path: Path = Path("ml/artifacts/codmn_weekly.joblib")
    # JSON list in env, e.g. WATERDASH_CORS_ORIGINS='["https://example.org"]'.
    cors_origins: list[str] = ["http://localhost:8080", "http://127.0.0.1:8080"]
    # Serve Swagger UI at /api/docs and the schema at /api/openapi.json.
    enable_docs: bool = True

    def resolved_database_url(self) -> str:
        """Return an explicit SQLAlchemy URL, normalizing postgres:// shorthand."""
        if self.database_url:
            url = self.database_url.strip()
            if url.startswith("postgres://"):
                return "postgresql+psycopg://" + url[len("postgres://") :]
            if url.startswith("postgresql://"):
                return "postgresql+psycopg://" + url[len("postgresql://") :]
            return url
        return f"sqlite:///{self.db_path.resolve().as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
