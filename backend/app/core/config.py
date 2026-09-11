"""Centralized, typed application configuration using Pydantic Settings."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import BeforeValidator, model_validator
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

    # Infrastructure placeholders for future milestone phases
    DATABASE_URL: str | None = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/adaptivelearn"
    )
    REDIS_URL: str | None = "redis://localhost:6379/0"

    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Enforce strict security requirements when running in production/staging."""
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
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
