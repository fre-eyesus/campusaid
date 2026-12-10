"""Application settings, loaded from environment variables (never hardcoded)."""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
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


@lru_cache
def get_settings() -> Settings:
    return Settings()
