"""Application configuration loaded from environment variables."""
from __future__ import annotations

import secrets
from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Pydantic settings for NoteVault."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///notevault.db"
    redis_url: str = ""
    secret_key: str = secrets.token_hex(32)
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    login_rate_limit: int = 5
    register_rate_limit: int = 10
    refresh_rate_limit: int = 20
    global_rate_limit: int = 100
    rate_window_seconds: int = 60
    lockout_threshold: int = 5
    max_body_bytes: int = 1_048_576
    enable_ai: bool = True
    cors_origins: list[str] = ["http://localhost:8501", "http://127.0.0.1:8501"]

    @field_validator("database_url", mode="before")
    @classmethod
    def fix_postgres_url(cls, v: str) -> str:
        """Railway (and many platforms) inject DATABASE_URL as 'postgresql://' or
        'postgres://' which routes to psycopg2.  Rewrite it to the psycopg3
        dialect so SQLAlchemy uses the driver we actually install."""
        if isinstance(v, str):
            if v.startswith("postgres://"):
                v = v.replace("postgres://", "postgresql+psycopg://", 1)
            elif v.startswith("postgresql://"):
                v = v.replace("postgresql://", "postgresql+psycopg://", 1)
        return v


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()

