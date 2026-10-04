"""Centralized, typed application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _parse_allowed_origins(v: object) -> list[str]:
    if isinstance(v, str):
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            import json

            try:
                parsed = json.loads(v)
                if isinstance(parsed, list):
                    return [str(item).strip() for item in parsed if str(item).strip()]
            except json.JSONDecodeError:
                pass
        return [origin.strip() for origin in v.split(",") if origin.strip()]
    if isinstance(v, (list, tuple, set)):
        return [str(item).strip() for item in v if str(item).strip()]
    return ["http://localhost:3000", "http://localhost:5173"]


AllowedOriginsType = Annotated[list[str], BeforeValidator(_parse_allowed_origins)]


class Settings(BaseSettings):
    """Application settings with environment variable support and validation."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    APP_NAME: str = "AdaptiveLearn AI"
    APP_ENV: Literal["local", "development", "staging", "production", "test"] = "local"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_PREFIX: str = "/api/v1"

    HOST: str = "0.0.0.0"
    PORT: int = 8000

    SECRET_KEY: str = "local-dev-insecure-secret-key-replace-in-production-min32chars"

    ALLOWED_ORIGINS: AllowedOriginsType = [
        "http://localhost:3000",
        "http://localhost:5173",
    ]

    # Database Configuration
    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivelearn"
    )
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    DATABASE_POOL_TIMEOUT: float = 30.0
    DATABASE_POOL_RECYCLE: int = 1800
    DATABASE_ECHO: bool = False

    # Redis Configuration
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_SOCKET_TIMEOUT: float = 5.0
    REDIS_SOCKET_CONNECT_TIMEOUT: float = 5.0
    REDIS_MAX_CONNECTIONS: int = 50

    # Object Storage Configuration
    STORAGE_BACKEND: Literal["local", "s3"] = "local"
    STORAGE_LOCAL_ROOT: str = "./storage_data"
    STORAGE_S3_BUCKET: str | None = None
    STORAGE_S3_ENDPOINT_URL: str | None = None
    STORAGE_S3_ACCESS_KEY: str | None = None
    STORAGE_S3_SECRET_KEY: str | None = None
    STORAGE_S3_REGION: str = "us-east-1"

    # JWT Security Configuration
    JWT_SECRET_KEY: str | None = None
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ISSUER: str = "adaptivelearn-backend"
    JWT_AUDIENCE: str = "adaptivelearn-api"

    # Initial Administrator Account (from .env, never hardcoded in code)
    FIRST_SUPERUSER: str | None = None
    FIRST_SUPERUSER_PASSWORD: str | None = None

    @property
    def has_first_superuser(self) -> bool:
        """Check whether initial superuser credentials are configured."""
        return bool(self.FIRST_SUPERUSER and self.FIRST_SUPERUSER_PASSWORD)

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Course & Learning Content Upload Configuration
    MAX_DOCUMENT_UPLOAD_SIZE_BYTES: int = 50 * 1024 * 1024  # 50 MB
    ALLOWED_DOCUMENT_MIME_TYPES: list[str] = Field(
        default_factory=lambda: [
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/msword",
            "text/plain",
        ]
    )
    ALLOWED_DOCUMENT_EXTENSIONS: list[str] = Field(
        default_factory=lambda: [".pdf", ".docx", ".doc", ".txt"]
    )

    # Phase 9: AI Observational Monitoring Configuration
    MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS: float = 10.0
    MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS: float = 15.0
    MONITORING_TELEMETRY_THROTTLE_SECONDS: float = 2.0
    MONITORING_CONFIDENCE_THRESHOLD: float = 0.5
    MONITORING_RETENTION_DAYS: int = 90
    MONITORING_MAX_SIGNALS_PER_BATCH: int = 100
    MONITORING_STREAM_HEARTBEAT_TIMEOUT_SECONDS: float = 30.0

    @property
    def async_database_url(self) -> str:
        """Ensure database URL uses async driver scheme (postgresql+asyncpg)."""
        url = self.DATABASE_URL
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if url.startswith("postgresql+psycopg://"):
            return url.replace("postgresql+psycopg://", "postgresql+asyncpg://", 1)
        return url

    @property
    def jwt_secret_key_resolved(self) -> str:
        """Resolve effective JWT signing secret key, falling back to SECRET_KEY."""
        return (
            self.JWT_SECRET_KEY if self.JWT_SECRET_KEY is not None else self.SECRET_KEY
        )

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Enforce strict security requirements for production and staging."""
        if self.APP_ENV in ("production", "staging"):
            if (
                "insecure" in self.SECRET_KEY.lower()
                or "replace" in self.SECRET_KEY.lower()
                or "changethis" in self.SECRET_KEY.lower()
                or len(self.SECRET_KEY) < 32
            ):
                raise ValueError(
                    f"Insecure SECRET_KEY detected for APP_ENV='{self.APP_ENV}'. "
                    "Production requires a strong SECRET_KEY (>= 32 chars)."
                )

            effective_jwt_key = self.jwt_secret_key_resolved
            if (
                "insecure" in effective_jwt_key.lower()
                or "replace" in effective_jwt_key.lower()
                or "changethis" in effective_jwt_key.lower()
                or len(effective_jwt_key) < 32
            ):
                raise ValueError(
                    f"Insecure JWT secret key detected for APP_ENV='{self.APP_ENV}'. "
                    "Production requires a strong JWT secret key (>= 32 chars)."
                )

            if self.STORAGE_BACKEND == "s3" and not self.STORAGE_S3_BUCKET:
                raise ValueError(
                    f"STORAGE_S3_BUCKET is required when STORAGE_BACKEND='s3' "
                    f"in '{self.APP_ENV}'."
                )

        if self.STORAGE_BACKEND == "s3" and not self.STORAGE_S3_BUCKET:
            raise ValueError(
                "STORAGE_S3_BUCKET is required when STORAGE_BACKEND is set to 's3'."
            )

        if self.JWT_ACCESS_TOKEN_EXPIRE_MINUTES <= 0:
            raise ValueError("JWT_ACCESS_TOKEN_EXPIRE_MINUTES must be greater than 0.")

        if self.JWT_REFRESH_TOKEN_EXPIRE_DAYS <= 0:
            raise ValueError("JWT_REFRESH_TOKEN_EXPIRE_DAYS must be greater than 0.")

        if self.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS <= 0:
            raise ValueError(
                "MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS must be greater than 0."
            )

        if self.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS <= 0:
            raise ValueError(
                "MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS "
                "must be greater than 0."
            )

        if not (0.0 <= self.MONITORING_CONFIDENCE_THRESHOLD <= 1.0):
            raise ValueError(
                "MONITORING_CONFIDENCE_THRESHOLD must be between 0.0 and 1.0."
            )

        if self.MONITORING_TELEMETRY_THROTTLE_SECONDS <= 0:
            raise ValueError(
                "MONITORING_TELEMETRY_THROTTLE_SECONDS must be greater than 0."
            )

        if self.MONITORING_RETENTION_DAYS <= 0:
            raise ValueError("MONITORING_RETENTION_DAYS must be greater than 0.")

        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
