"""
Application settings, loaded once from environment variables (or a `.env` file).

Why a Settings class instead of `os.getenv(...)` everywhere?
- Every setting lives in ONE place, with a type and a default.
- Pydantic validates the values at startup. A typo like `QDRANT_URL=localhost`
  (no scheme) or a missing `DATABASE_URL` crashes immediately with a clear
  message, instead of failing much later inside some request.
- Tests can build a Settings object directly with whatever values they need.

Precedence (highest first): real environment variables > `.env` file > defaults.
"""

from functools import lru_cache
from typing import Literal

from pydantic import AnyHttpUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",  # ignore unrelated variables in .env (e.g. POSTGRES_*)
    )

    # --- Application ---
    app_name: str = "GenAI Research Agent"
    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # Comma-separated list of browser origins allowed to call the API (CORS).
    cors_origins: str = "http://localhost:5173"

    # --- PostgreSQL ---
    # Required: no default, because it contains a password. Example:
    # postgresql+psycopg://agent:<password>@localhost:5432/research_agent
    database_url: str = Field(..., description="SQLAlchemy URL for PostgreSQL")

    # --- Qdrant ---
    qdrant_url: AnyHttpUrl = AnyHttpUrl("http://localhost:6333")
    qdrant_api_key: str | None = None  # only needed for Qdrant Cloud

    # --- Timeouts for dependency checks (seconds) ---
    dependency_timeout_seconds: int = 3

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Parse settings once per process and reuse them (cached)."""
    return Settings()
