"""Application settings, loaded from environment variables (never hardcoded)."""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # General
    app_name: str = "CampusAid"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    expose_docs: bool = True

    # Security
    secret_key: str = Field(min_length=32)
    # NoDecode: accept a plain comma-separated string instead of requiring JSON.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # Public URL of the frontend, used to build links in emails (e.g. password reset).
    frontend_url: str = "http://localhost:3000"

    # Sessions (ARCHITECTURE.md D2)
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=120)
    refresh_token_ttl_days: int = Field(default=7, ge=1, le=60)
    password_reset_ttl_minutes: int = Field(default=30, ge=5, le=240)
    # Secure cookies need HTTPS; defaults to on in production.
    cookie_secure: bool | None = None

    # Rate limiting (requests per minute)
    rate_limit_enabled: bool = True
    rate_limit_login_per_minute: int = 10
    rate_limit_register_per_minute: int = 5
    rate_limit_password_reset_per_minute: int = 5

    # Email (password recovery). "console" writes emails to the backend log (development only).
    email_backend: Literal["console", "smtp"] = "console"
    email_from: str = "CampusAid <no-reply@campusaid.local>"
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True

    # Database
    database_url: str

    # AI providers (used from Phase 4 onward)
    llm_provider: Literal["openai", "fake"] = "openai"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    openai_api_key: str | None = None
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    # Storage (used from Phase 4 onward)
    storage_provider: Literal["local", "s3"] = "local"
    storage_path: str = "./storage"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            if value.strip().startswith("["):
                return json.loads(value)
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def secure_cookies(self) -> bool:
        return self.is_production if self.cookie_secure is None else self.cookie_secure

    @model_validator(mode="after")
    def _check_production_safety(self) -> "Settings":
        if self.is_production:
            if self.email_backend == "console":
                raise ValueError("EMAIL_BACKEND=console is not allowed in production.")
            if not self.secure_cookies:
                raise ValueError("COOKIE_SECURE must be true in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
