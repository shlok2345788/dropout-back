"""Application settings, read from environment variables (or backend/.env)."""
from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_ROOT / ".env", env_file_encoding="utf-8",
                                      extra="ignore")

    environment: Literal["development", "test", "production"] = "development"

    # MongoDB. MONGODB_URL="memory://" runs an in-process mock database (development/tests
    # only; data is lost on restart).
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_database: str = "student_retention"

    # Auth
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 60
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15

    # CORS: comma-separated exact origins. No wildcards with credentials.
    cors_origins: str = "http://localhost:5173"

    # Development only: seed demo data into the in-memory database at startup.
    seed_demo_on_start: bool = False

    model_registry_dir: Path = BACKEND_ROOT / "model_registry"
    data_dir: Path = BACKEND_ROOT / "data"

    # First-run bootstrap admin (optional; prefer `python -m scripts.create_admin`).
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = Field(default=None, repr=False)

    @field_validator("cors_origins")
    @classmethod
    def no_wildcard(cls, v: str) -> str:
        if "*" in v:
            raise ValueError("CORS_ORIGINS must list exact origins; wildcards are not allowed")
        return v

    @model_validator(mode="after")
    def require_secret(self) -> "Settings":
        if len(self.jwt_secret) < 32:
            if self.environment == "production":
                raise ValueError("JWT_SECRET must be set to at least 32 random characters in production")
            # Dev/test: ephemeral random secret; tokens are invalidated on restart.
            self.jwt_secret = secrets.token_urlsafe(48)
        if self.environment == "production" and (self.mongodb_url.startswith("memory://")
                                                 or self.seed_demo_on_start):
            raise ValueError("The in-memory database and demo seeding cannot be used in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
