"""Targeted tests for Redis logging security and SensitiveDataFilter."""

import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.core.config import Settings
from backend.app.core.logging import SensitiveDataFilter
from backend.app.infrastructure.redis import (
    _sanitize_redis_url,
    close_redis_pool,
    get_redis_pool,
)


def _make_log_record(msg: str, args: tuple | None = None) -> logging.LogRecord:
    return logging.LogRecord(
        name="test_logger",
        level=logging.INFO,
        pathname="test.py",
        lineno=1,
        msg=msg,
        args=args or (),
        exc_info=None,
    )


# ==============================================================================
# 1. REDIS LOGGING SECURITY & URL SANITIZATION TESTS
# ==============================================================================


def test_sanitize_redis_url_with_password_only() -> None:
    """Verify credentials in redis://:password@host are stripped."""
    raw_url = "redis://:secret_password@cache.internal:6379/0"
    sanitized = _sanitize_redis_url(raw_url)
    assert "secret_password" not in sanitized
    assert sanitized == "redis://cache.internal:6379/0"


def test_sanitize_redis_url_with_user_and_password() -> None:
    """Verify credentials in redis://user:password@host are stripped."""
    raw_url = "redis://app_user:ultra_secure_pass@redis.prod:6380/2"
    sanitized = _sanitize_redis_url(raw_url)
    assert "ultra_secure_pass" not in sanitized
    assert "app_user" not in sanitized
    assert sanitized == "redis://redis.prod:6380/2"


def test_sanitize_redis_url_without_credentials() -> None:
    """Verify URLs without credentials remain unchanged."""
    raw_url = "redis://localhost:6379/0"
    sanitized = _sanitize_redis_url(raw_url)
    assert sanitized == "redis://localhost:6379/0"


def test_sanitize_redis_url_ipv6_and_edge_cases() -> None:
    """Verify IPv6 addresses and malformed inputs are handled safely."""
    raw_url = "rediss://:auth_token@[::1]:6379/0"
    sanitized = _sanitize_redis_url(raw_url)
    assert "auth_token" not in sanitized
    assert sanitized == "rediss://[::1]:6379/0"

    # Malformed URL falls back safely without raising
    fallback = _sanitize_redis_url("invalid_url_format")
    assert fallback in ("invalid_url_format", "redis://<redacted>")


@pytest.mark.asyncio
async def test_get_redis_pool_logs_only_sanitized_endpoint() -> None:
    """Verify get_redis_pool never passes raw credentials to logger."""
    await close_redis_pool()

    test_settings = Settings(
        APP_ENV="local",
        REDIS_URL="redis://admin:super_secret_redis_key@redis-host:6379/0",
    )

    with patch("backend.app.infrastructure.redis.logger.info") as mock_logger_info:
        with patch(
            "backend.app.infrastructure.redis.ConnectionPool.from_url"
        ) as mock_from_url:
            mock_pool = MagicMock()
            mock_pool.disconnect = AsyncMock()
            mock_from_url.return_value = mock_pool

            pool = get_redis_pool(settings=test_settings)
            assert pool == mock_pool

            # Connection pool still receives raw URL to connect
            mock_from_url.assert_called_once()
            call_args = mock_from_url.call_args[0]
            assert (
                call_args[0] == "redis://admin:super_secret_redis_key@redis-host:6379/0"
            )

            # Logger must only receive sanitized endpoint without credentials
            mock_logger_info.assert_called_once()
            log_format, logged_url = mock_logger_info.call_args[0]
            assert "super_secret_redis_key" not in str(logged_url)
            assert "admin" not in str(logged_url)
            assert logged_url == "redis://redis-host:6379/0"

    await close_redis_pool()


# ==============================================================================
# 2. SENSITIVE DATA FILTER DEFENSE-IN-DEPTH TESTS
# ==============================================================================


def test_sensitive_data_filter_redacts_redis_password_only_url() -> None:
    """Verify SensitiveDataFilter redacts redis://:password@host in record.msg."""
    filt = SensitiveDataFilter()
    record = _make_log_record("Connecting to redis://:p4ssw0rd!@redis.local:6379/0")
    filt.filter(record)
    assert "p4ssw0rd!" not in record.msg
    assert "redis://[REDACTED]@redis.local:6379/0" in record.msg


def test_sensitive_data_filter_redacts_redis_user_and_password_url() -> None:
    """Verify SensitiveDataFilter redacts redis://user:password@host in record.msg."""
    filt = SensitiveDataFilter()
    record = _make_log_record(
        "Connecting to redis://cache_admin:secret_value@cluster.node:6379/1"
    )
    filt.filter(record)
    assert "secret_value" not in record.msg
    assert "cache_admin" not in record.msg
    assert "redis://[REDACTED]@cluster.node:6379/1" in record.msg


def test_sensitive_data_filter_preserves_url_without_credentials() -> None:
    """Verify SensitiveDataFilter preserves URLs with no userinfo."""
    filt = SensitiveDataFilter()
    record = _make_log_record("Connected to redis://127.0.0.1:6379/0 successfully")
    filt.filter(record)
    assert record.msg == "Connected to redis://127.0.0.1:6379/0 successfully"


def test_sensitive_data_filter_preserves_existing_redactions() -> None:
    """Verify backward compatibility with key=value and JWT redaction."""
    filt = SensitiveDataFilter()
    jwt_sample = (
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
        "eyJzdWIiOiIxMjM0NTY3ODkwIn0."
        "abcdefghij1234567890abcdefghij12"
    )
    record = _make_log_record(
        f"Auth failed: password=my_plain_pass token=secret_token bearer={jwt_sample}"
    )
    filt.filter(record)
    assert "my_plain_pass" not in record.msg
    assert "password=[REDACTED]" in record.msg
    assert "token=[REDACTED]" in record.msg
    assert jwt_sample not in record.msg
    assert "[REDACTED_JWT]" in record.msg


def test_sensitive_data_filter_structured_arguments() -> None:
    """Verify SensitiveDataFilter masks credentials in structured log args."""
    filt = SensitiveDataFilter()

    # Tuple args
    rec_tuple = _make_log_record(
        "Connecting endpoint %s with key %s",
        ("redis://:top_secret@redis:6379/0", "token=sensitive123"),
    )
    filt.filter(rec_tuple)
    assert "top_secret" not in rec_tuple.args[0]
    assert rec_tuple.args[0] == "redis://[REDACTED]@redis:6379/0"
    assert "sensitive123" not in rec_tuple.args[1]
    assert rec_tuple.args[1] == "token=[REDACTED]"

    # Dict mapping inside tuple (standard logger.info(..., {"key": "val"}))
    rec_dict = _make_log_record(
        "Service config: %(target)s",
        ({"target": "postgresql+asyncpg://db_user:db_pass@db:5432/main"},),
    )
    filt.filter(rec_dict)
    assert "db_pass" not in rec_dict.args["target"]
    assert "db_user" not in rec_dict.args["target"]
    assert rec_dict.args["target"] == "postgresql+asyncpg://[REDACTED]@db:5432/main"

    # Direct mapping on record.args
    rec_mapping = _make_log_record("Service config: %(target)s")
    rec_mapping.args = {"target": "redis://app_usr:super_secret@host:6379/0"}
    filt.filter(rec_mapping)
    assert "super_secret" not in rec_mapping.args["target"]
    assert rec_mapping.args["target"] == "redis://[REDACTED]@host:6379/0"


def test_sensitive_data_filter_handles_malformed_and_non_string_args() -> None:
    """Verify filter safely ignores non-string and complex structured arguments."""
    filt = SensitiveDataFilter()
    rec = _make_log_record(
        "Status: %d, items: %s", (200, [1, 2, "redis://:p@h:6379/0"])
    )
    filt.filter(rec)
    assert rec.args[0] == 200
    assert rec.args[1][2] == "redis://[REDACTED]@h:6379/0"
