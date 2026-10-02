"""Tests for Phase 2 configuration, DB, Redis, and storage settings."""

import pytest
from pydantic import ValidationError

from backend.app.core.config import Settings


def test_phase2_default_settings() -> None:
    """Verify default values for Database, Redis, and Storage settings."""
    settings = Settings()
    assert "postgresql+asyncpg" in settings.DATABASE_URL
    assert settings.DATABASE_POOL_SIZE == 10
    assert settings.DATABASE_MAX_OVERFLOW == 20
    assert settings.DATABASE_POOL_TIMEOUT == 30.0
    assert settings.DATABASE_POOL_RECYCLE == 1800
    assert settings.DATABASE_ECHO is False

    assert settings.REDIS_URL == "redis://localhost:6379/0"
    assert settings.REDIS_SOCKET_TIMEOUT == 5.0
    assert settings.REDIS_MAX_CONNECTIONS == 50

    assert settings.STORAGE_BACKEND == "local"
    assert settings.STORAGE_LOCAL_ROOT == "./storage_data"
    assert settings.STORAGE_S3_REGION == "us-east-1"


def test_async_database_url_normalization() -> None:
    """Verify async_database_url correctly injects asyncpg driver scheme."""
    s1 = Settings(DATABASE_URL="postgresql://user:pass@localhost:5432/db")
    assert s1.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/db"

    s2 = Settings(DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/db")
    assert s2.async_database_url == "postgresql+asyncpg://user:pass@localhost:5432/db"

    s3 = Settings(DATABASE_URL="sqlite+aiosqlite:///:memory:")
    assert s3.async_database_url == "sqlite+aiosqlite:///:memory:"


def test_s3_storage_requires_bucket() -> None:
    """Verify that STORAGE_BACKEND='s3' requires a non-empty STORAGE_S3_BUCKET."""
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            STORAGE_BACKEND="s3",
            STORAGE_S3_BUCKET=None,
        )
    assert "STORAGE_S3_BUCKET is required" in str(exc_info.value)


def test_valid_s3_configuration() -> None:
    """Verify valid S3 storage settings instantiation."""
    settings = Settings(
        STORAGE_BACKEND="s3",
        STORAGE_S3_BUCKET="my-adaptive-bucket",
        STORAGE_S3_ENDPOINT_URL="https://s3.us-west-2.amazonaws.com",
        STORAGE_S3_ACCESS_KEY="AKIAIOSFODNN7EXAMPLE",
        STORAGE_S3_SECRET_KEY="wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY",
        STORAGE_S3_REGION="us-west-2",
    )
    assert settings.STORAGE_BACKEND == "s3"
    assert settings.STORAGE_S3_BUCKET == "my-adaptive-bucket"
    assert settings.STORAGE_S3_REGION == "us-west-2"


def test_production_rejects_s3_without_bucket() -> None:
    """Verify production strictly requires STORAGE_S3_BUCKET when using s3."""
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            SECRET_KEY="super-strong-production-key-at-least-32-chars-long",
            STORAGE_BACKEND="s3",
            STORAGE_S3_BUCKET="",
        )
