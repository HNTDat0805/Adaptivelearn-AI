"""Unit tests for Neon / Vercel PostgreSQL URL normalization and fallback."""

import ssl

import pytest

from backend.app.core.config import Settings, parse_asyncpg_url_and_connect_args


def test_parse_neon_pooled_url_strips_libpq_params_and_disables_stmt_cache() -> None:
    """Neon pooled URLs strip sslmode/channel_binding and disable statement caching."""
    raw = (
        "postgresql://user:pass@ep-cool-123-pooler.us-east-2.aws.neon.tech/"
        "neondb?sslmode=require&channel_binding=require"
    )
    url, connect_args = parse_asyncpg_url_and_connect_args(raw)

    assert (
        url
        == "postgresql+asyncpg://user:pass@ep-cool-123-pooler.us-east-2.aws.neon.tech/neondb"
    )
    assert connect_args == {"ssl": "require", "statement_cache_size": 0}


def test_parse_postgres_scheme_and_sslmode_variants() -> None:
    """Verify postgres:// rewriting and verify-full/verify-ca/disable SSL mappings."""
    url_full, args_full = parse_asyncpg_url_and_connect_args(
        "postgres://u:p@db.example.com:5432/app?sslmode=verify-full&application_name=web"
    )
    assert (
        url_full
        == "postgresql+asyncpg://u:p@db.example.com:5432/app?application_name=web"
    )
    ctx_full = args_full["ssl"]
    assert isinstance(ctx_full, ssl.SSLContext)
    assert ctx_full.check_hostname is True
    assert "statement_cache_size" not in args_full

    _, args_ca = parse_asyncpg_url_and_connect_args(
        "postgresql+psycopg://u:p@db.example.com:5432/app?sslmode=verify-ca"
    )
    ctx_ca = args_ca["ssl"]
    assert isinstance(ctx_ca, ssl.SSLContext)
    assert ctx_ca.check_hostname is False

    _, args_disable = parse_asyncpg_url_and_connect_args(
        "postgresql://u:p@db.example.com:5432/app?sslmode=disable&pgbouncer=true"
    )
    assert args_disable == {"ssl": False, "statement_cache_size": 0}


def test_vercel_prefers_remote_postgres_url_over_localhost_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When VERCEL=1 and DATABASE_URL is localhost, remote POSTGRES_URL wins."""
    monkeypatch.setenv("VERCEL", "1")
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivelearn",
        POSTGRES_URL=(
            "postgres://neondb_owner:secret@ep-frosty-999-pooler.us-east-1.aws.neon.tech/"
            "neondb?sslmode=require&channel_binding=require"
        ),
    )

    assert settings.is_vercel_serverless is True
    assert settings.uses_vercel_sqlite_fallback is False
    assert (
        settings.async_database_url
        == "postgresql+asyncpg://neondb_owner:secret@ep-frosty-999-pooler.us-east-1.aws.neon.tech/neondb"
    )
    assert settings.async_database_connect_args == {
        "ssl": "require",
        "statement_cache_size": 0,
    }


def test_vercel_falls_back_to_sqlite_when_no_remote_postgres_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When VERCEL=1 and only localhost URLs exist, SQLite fallback stays active."""
    monkeypatch.setenv("VERCEL", "1")
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivelearn",
        POSTGRES_URL=None,
        DATABASE_URL_POOLED=None,
        POSTGRES_PRISMA_URL=None,
    )

    assert settings.uses_vercel_sqlite_fallback is True
    assert settings.async_database_url.startswith("sqlite+aiosqlite:///")
    assert settings.async_database_connect_args == {}


def test_production_security_accepts_postgres_url_without_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Production validation succeeds when POSTGRES_URL is configured explicitly."""
    monkeypatch.delenv("VERCEL", raising=False)
    settings = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="a-very-strong-production-secret-key-at-least-32-chars",
        POSTGRES_URL="postgresql://u:p@db.neon.tech/neondb?sslmode=require",
        REDIS_URL="rediss://default:token@upstash.io:6379",
        ALLOWED_ORIGINS=["https://adaptivelearn-ai-azure.vercel.app"],
    )

    assert settings.async_database_url == "postgresql+asyncpg://u:p@db.neon.tech/neondb"
    assert settings.async_database_connect_args == {"ssl": "require"}


def test_local_postgres_url_remains_unchanged_outside_vercel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local PostgreSQL URL on non-Vercel host keeps scheme and empty connect_args."""
    monkeypatch.delenv("VERCEL", raising=False)
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivelearn",
    )

    assert settings.is_vercel_serverless is False
    assert (
        settings.async_database_url
        == "postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivelearn"
    )
    assert settings.async_database_connect_args == {}


def test_vercel_prefers_neon_database_url_over_localhost_database_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When VERCEL=1 and Neon uses NEON_ prefix, remote NEON_DATABASE_URL wins."""
    monkeypatch.setenv("VERCEL", "1")
    settings = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+asyncpg://postgres:postgres@localhost:5432/adaptivelearn",
        NEON_DATABASE_URL=(
            "postgresql://neondb_owner:secret@ep-icy-leaf-pooler.ap-southeast-1.aws.neon.tech/"
            "neondb?sslmode=require&channel_binding=require"
        ),
    )

    assert settings.uses_vercel_sqlite_fallback is False
    assert (
        settings.async_database_url
        == "postgresql+asyncpg://neondb_owner:secret@ep-icy-leaf-pooler.ap-southeast-1.aws.neon.tech/neondb"
    )
    assert settings.async_database_connect_args == {
        "ssl": "require",
        "statement_cache_size": 0,
    }
