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
        _env_file=None,
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY=strong_key,
        DATABASE_URL="postgresql+asyncpg://app:s3cret@postgres:5432/adaptivelearn",
        REDIS_URL="redis://redis:6379/0",
        ALLOWED_ORIGINS=["https://learn.example.org"],
    )
    assert settings.SECRET_KEY == strong_key
    assert settings.APP_ENV == "production"
    assert settings.jwt_secret_key_resolved == strong_key


def test_jwt_settings_defaults_and_resolution() -> None:
    """Verify default JWT configuration and fallback resolution."""
    settings = Settings()
    assert settings.JWT_ALGORITHM == "HS256"
    assert settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES == 30
    assert settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS == 7
    assert settings.JWT_ISSUER == "adaptivelearn-backend"
    assert settings.JWT_AUDIENCE == "adaptivelearn-api"
    assert settings.jwt_secret_key_resolved == settings.SECRET_KEY

    # Explicit JWT_SECRET_KEY takes precedence
    custom_key = "custom-jwt-secret-key-at-least-32-chars-long"
    custom_settings = Settings(JWT_SECRET_KEY=custom_key)
    assert custom_settings.jwt_secret_key_resolved == custom_key


def test_jwt_rejects_negative_or_zero_expiration() -> None:
    """Verify that zero or negative token expiration values are rejected."""
    with pytest.raises(ValidationError, match="JWT_ACCESS_TOKEN_EXPIRE_MINUTES"):
        Settings(JWT_ACCESS_TOKEN_EXPIRE_MINUTES=0)

    with pytest.raises(ValidationError, match="JWT_ACCESS_TOKEN_EXPIRE_MINUTES"):
        Settings(JWT_ACCESS_TOKEN_EXPIRE_MINUTES=-5)

    with pytest.raises(ValidationError, match="JWT_REFRESH_TOKEN_EXPIRE_DAYS"):
        Settings(JWT_REFRESH_TOKEN_EXPIRE_DAYS=0)

    with pytest.raises(ValidationError, match="JWT_REFRESH_TOKEN_EXPIRE_DAYS"):
        Settings(JWT_REFRESH_TOKEN_EXPIRE_DAYS=-1)


def test_production_rejects_insecure_jwt_secret_key() -> None:
    """Verify that production rejects insecure explicit JWT_SECRET_KEY."""
    strong_secret = "a" * 32
    with pytest.raises(ValidationError, match="Insecure JWT secret key"):
        Settings(
            APP_ENV="production",
            SECRET_KEY=strong_secret,
            JWT_SECRET_KEY="insecure-jwt-key",
        )


def test_first_superuser_configuration_and_property() -> None:
    """Verify that FIRST_SUPERUSER defaults to None and detects presence correctly."""
    default_settings = Settings(
        APP_ENV="local",
        FIRST_SUPERUSER=None,
        FIRST_SUPERUSER_PASSWORD=None,
    )
    assert default_settings.FIRST_SUPERUSER is None
    assert default_settings.FIRST_SUPERUSER_PASSWORD is None
    assert default_settings.has_first_superuser is False

    custom_settings = Settings(
        APP_ENV="local",
        FIRST_SUPERUSER="admin@test.com",
        FIRST_SUPERUSER_PASSWORD="CustomPassword123!",
    )
    assert custom_settings.FIRST_SUPERUSER == "admin@test.com"
    assert custom_settings.FIRST_SUPERUSER_PASSWORD == "CustomPassword123!"
    assert custom_settings.has_first_superuser is True


def test_first_user_configuration_and_property() -> None:
    """Verify FIRST_USER_1 / FIRST_USER_2 and legacy FIRST_USER resolution."""
    default_settings = Settings(
        _env_file=None,
        APP_ENV="local",
        FIRST_USER=None,
        FIRST_USER_PASSWORD=None,
        FIRST_USER_1=None,
        FIRST_USER_1_PASSWORD=None,
        FIRST_USER_2=None,
        FIRST_USER_2_PASSWORD=None,
    )
    assert default_settings.FIRST_USER is None
    assert default_settings.FIRST_USER_1 is None
    assert default_settings.FIRST_USER_2 is None
    assert default_settings.has_first_user is False
    assert default_settings.has_first_user_1 is False
    assert default_settings.has_first_user_2 is False

    legacy_settings = Settings(
        _env_file=None,
        APP_ENV="local",
        FIRST_USER="user@test.com",
        FIRST_USER_PASSWORD="UserPassword123!",
    )
    assert legacy_settings.resolved_first_user_1 == "user@test.com"
    assert legacy_settings.resolved_first_user_1_password == "UserPassword123!"
    assert legacy_settings.has_first_user is True

    numbered_settings = Settings(
        _env_file=None,
        APP_ENV="local",
        FIRST_USER_1="user1@test.com",
        FIRST_USER_1_PASSWORD="User1Password123!",
        FIRST_USER_2="user2@test.com",
        FIRST_USER_2_PASSWORD="User2Password123!",
    )
    assert numbered_settings.resolved_first_user_1 == "user1@test.com"
    assert numbered_settings.has_first_user_1 is True
    assert numbered_settings.has_first_user_2 is True


def test_capacity_budget_calculations() -> None:
    """Verify PostgreSQL and Redis capacity budgets scale dynamically from settings."""
    default_settings = Settings(_env_file=None, APP_ENV="local")
    db_budget = default_settings.db_capacity_budget()
    assert db_budget == {
        "per_worker_max": 30,
        "workers": 2,
        "instances": 1,
        "app_connections": 60,
        "reserved_connections": 15,
        "total_pg_budget": 75,
        "pg_max_connections": 100,
        "pg_headroom": 25,
    }
    redis_budget = default_settings.redis_capacity_budget()
    assert redis_budget == {
        "per_worker_max": 50,
        "workers": 2,
        "instances": 1,
        "app_connections": 100,
        "server_maxclients": 10000,
        "redis_headroom": 9900,
    }

    scaled = Settings(
        _env_file=None,
        APP_ENV="local",
        DATABASE_POOL_SIZE=15,
        DATABASE_MAX_OVERFLOW=10,
        APP_EXPECTED_WORKERS=4,
        APP_EXPECTED_INSTANCES=2,
        POSTGRES_MAX_CONNECTIONS_BUDGET=250,
        POSTGRES_RESERVED_CONNECTIONS=20,
        REDIS_MAX_CONNECTIONS=40,
        REDIS_SERVER_MAXCLIENTS=5000,
    )
    assert scaled.db_capacity_budget() == {
        "per_worker_max": 25,
        "workers": 4,
        "instances": 2,
        "app_connections": 200,
        "reserved_connections": 20,
        "total_pg_budget": 220,
        "pg_max_connections": 250,
        "pg_headroom": 30,
    }
    assert scaled.redis_capacity_budget()["app_connections"] == 320
    assert scaled.redis_capacity_budget()["redis_headroom"] == 4680
