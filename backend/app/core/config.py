"""Application settings, loaded from environment variables (never hardcoded)."""

import json
from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        # A blank "NAME=" line means "use the default".
        env_ignore_empty=True,
    )

    # General
    app_name: str = "CampusAid"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    # API documentation; by default on, except in production.
    expose_docs: bool | None = None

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
    rate_limit_ai_per_minute: int = 20
    rate_limit_requests_per_minute: int = 20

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

    # AI providers
    llm_provider: Literal["openai", "fake"] = "openai"
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    openai_api_key: str | None = None
    # Sent only when set: some models reject the parameter.
    llm_temperature: float | None = Field(default=None, ge=0, le=2)
    # json_schema makes the API enforce the answer format. Use json_object for compatible
    # servers without that feature; the reply is validated here either way.
    llm_response_format: Literal["json_schema", "json_object"] = "json_schema"
    llm_timeout_seconds: float = Field(default=25, gt=0)

    # Answering questions
    rag_top_k: int = Field(default=5, ge=1, le=20)
    rag_similarity_threshold: float = Field(default=0.35, ge=0, le=1)
    # Weaker passages are still used as context when within this margin of the threshold.
    rag_context_margin: float = Field(default=0.05, ge=0, le=1)
    rag_min_supporting_chunks: int = Field(default=1, ge=1)
    # Total time for one answer. Keep below proxy_read_timeout in gateway/nginx.conf.
    rag_time_budget_seconds: float = Field(default=55, gt=0)
    max_question_chars: int = Field(default=1000, ge=50)
    # Embeddings default to the LLM provider's settings; override when they differ.
    embedding_provider: Literal["openai", "fake"] | None = None
    embedding_base_url: str | None = None
    embedding_api_key: str | None = None
    embedding_model: str = "text-embedding-3-small"
    # Must match the vector column in the database (changing it needs a migration).
    embedding_dim: int = Field(default=1536, ge=1536, le=1536)
    embedding_timeout_seconds: float = Field(default=10, gt=0)
    embedding_batch_size: int = Field(default=64, ge=1, le=512)

    # Document ingestion
    chunk_size_tokens: int = Field(default=800, ge=50, le=4000)
    chunk_overlap_tokens: int = Field(default=150, ge=0)
    max_upload_mb: int = Field(default=20, ge=1, le=100)
    max_pdf_pages: int = Field(default=500, ge=1)
    extraction_timeout_seconds: int = Field(default=60, ge=5)
    worker_poll_seconds: float = Field(default=2, gt=0)
    worker_max_attempts: int = Field(default=3, ge=1)
    # A job still marked running after this long belongs to a crashed worker.
    worker_lease_seconds: int = Field(default=900, ge=60)

    # Files attached to inquiries
    max_attachment_mb: int = Field(default=5, ge=1, le=20)

    # Storage
    storage_provider: Literal["local", "s3"] = "local"
    storage_path: str = "./storage"
    # S3-compatible storage; credentials come from the standard AWS_* variables.
    s3_bucket: str | None = None
    s3_endpoint_url: str | None = None
    s3_region: str | None = None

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
    def docs_enabled(self) -> bool:
        return not self.is_production if self.expose_docs is None else self.expose_docs

    @property
    def secure_cookies(self) -> bool:
        return self.is_production if self.cookie_secure is None else self.cookie_secure

    @property
    def effective_embedding_provider(self) -> Literal["openai", "fake"]:
        return self.embedding_provider or self.llm_provider

    @model_validator(mode="after")
    def _check_ingestion(self) -> "Settings":
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise ValueError("CHUNK_OVERLAP_TOKENS must be smaller than CHUNK_SIZE_TOKENS.")
        if self.storage_provider == "s3" and not self.s3_bucket:
            raise ValueError("S3_BUCKET is required when STORAGE_PROVIDER=s3.")
        return self

    @model_validator(mode="after")
    def _check_production_safety(self) -> "Settings":
        if self.is_production:
            if "change-me" in self.secret_key:
                raise ValueError("SECRET_KEY is still the example value. Generate a new one.")
            if self.email_backend == "console":
                raise ValueError("EMAIL_BACKEND=console is not allowed in production.")
            if not self.secure_cookies:
                raise ValueError("COOKIE_SECURE must be true in production.")
            if "fake" in (self.llm_provider, self.effective_embedding_provider):
                raise ValueError("The fake AI providers are not allowed in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
