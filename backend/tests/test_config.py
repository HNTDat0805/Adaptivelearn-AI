"""Tests for centralized configuration and environment validation."""

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings


def test_default_settings_instantiation() -> None:
    """Verify that default settings can be instantiated without errors."""
    settings = Settings(APP_ENV="local")
    assert settings.APP_NAME == "AdaptiveLearn AI"
    assert settings.APP_ENV == "local"
    assert settings.API_PREFIX == "/api/v1"
    assert settings.PORT == 8000
    assert "http://localhost:3000" in settings.ALLOWED_ORIGINS


def test_settings_allowed_origins_parsing() -> None:
    """Verify parsing of comma-separated string for ALLOWED_ORIGINS."""
    settings = Settings(
        APP_ENV="local",
        ALLOWED_ORIGINS="http://example.com, https://app.example.com",  # type: ignore[arg-type]
    )
    assert settings.ALLOWED_ORIGINS == [
        "http://example.com",
        "https://app.example.com",
    ]


def test_settings_allowed_origins_json_parsing() -> None:
    """Verify parsing of JSON array string for ALLOWED_ORIGINS."""
    settings = Settings(
        APP_ENV="local",
        ALLOWED_ORIGINS='["http://alpha.com", "https://beta.com"]',  # type: ignore[arg-type]
    )
    assert settings.ALLOWED_ORIGINS == [
        "http://alpha.com",
        "https://beta.com",
    ]


def test_production_rejects_insecure_secret_key() -> None:
    """Verify that production environment rejects default/insecure SECRET_KEY."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            APP_ENV="production",
            SECRET_KEY="local-dev-insecure-secret-key-replace-in-production-min32chars",
        )
    assert "Insecure SECRET_KEY detected" in str(exc_info.value)


def test_production_rejects_short_secret_key() -> None:
    """Verify that production environment rejects SECRET_KEY shorter than 32 chars."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            APP_ENV="production",
            SECRET_KEY="short-secret-key-prod",
        )
    assert "Insecure SECRET_KEY detected" in str(exc_info.value)


def test_production_accepts_strong_secret_key() -> None:
    """Verify that production environment accepts a secure high-entropy SECRET_KEY."""
    strong_key = "f8a7e3c9b1d54a2e8c7b6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a"
    settings = Settings(
        APP_ENV="production",
        SECRET_KEY=strong_key,
    )
    assert settings.SECRET_KEY == strong_key
    assert settings.APP_ENV == "production"
