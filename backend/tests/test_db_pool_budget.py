"""Unit tests for P3 PostgreSQL connection budget, worker sync, and timeouts."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from backend.app.core.config import Settings
from backend.app.db.session import get_db_pool_stats

STRONG_SECRET = "f8a7e3c9b1d54a2e8c7b6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1a0b9c8d7e6f5a"


def _prod_kwargs(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "APP_ENV": "production",
        "SECRET_KEY": STRONG_SECRET,
        "DATABASE_URL": "postgresql+asyncpg://app:s3cret@postgres:5432/adaptivelearn",
        "REDIS_URL": "redis://:s3cret@redis:6379/0",
        "ALLOWED_ORIGINS": ["https://learn.example.org"],
    }
    base.update(overrides)
    return base


def test_web_concurrency_aligns_expected_workers_unless_explicit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """WEB_CONCURRENCY updates APP_EXPECTED_WORKERS automatically when unset."""
    monkeypatch.delenv("VERCEL", raising=False)
    auto_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(  # type: ignore[arg-type]
            WEB_CONCURRENCY=3,
            DATABASE_POOL_SIZE=8,
            DATABASE_MAX_OVERFLOW=12,
        ),
    )
    assert auto_cfg.APP_EXPECTED_WORKERS == 3

    explicit_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(  # type: ignore[arg-type]
            WEB_CONCURRENCY=3,
            APP_EXPECTED_WORKERS=2,
            DATABASE_POOL_SIZE=8,
            DATABASE_MAX_OVERFLOW=12,
        ),
    )
    assert explicit_cfg.APP_EXPECTED_WORKERS == 2


def test_direct_vs_pooled_asyncpg_connect_args(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Direct PG gets server_settings timeouts; PgBouncer/Neon poolers omit them."""
    monkeypatch.delenv("VERCEL", raising=False)
    direct = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql+asyncpg://u:p@db.internal:5432/app",
        DATABASE_COMMAND_TIMEOUT_SECONDS=25.0,
        DATABASE_STATEMENT_TIMEOUT_MS=15000,
        DATABASE_IDLE_IN_TRANSACTION_TIMEOUT_MS=45000,
    )
    assert direct.is_pooled_database_url is False
    direct_args = direct.build_asyncpg_connect_args()
    assert direct_args["command_timeout"] == 25.0
    assert direct_args["server_settings"] == {
        "application_name": "adaptivelearn-api",
        "statement_timeout": "15000",
        "idle_in_transaction_session_timeout": "45000",
    }

    neon_pooler = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL=(
            "postgresql://u:p@ep-cool-pooler.ap-southeast-1.aws.neon.tech/"
            "neondb?sslmode=require"
        ),
        DATABASE_COMMAND_TIMEOUT_SECONDS=20.0,
    )
    assert neon_pooler.is_pooled_database_url is True
    pooler_args = neon_pooler.build_asyncpg_connect_args()
    assert pooler_args["command_timeout"] == 20.0
    assert pooler_args["ssl"] == "require"
    assert pooler_args["statement_cache_size"] == 0
    assert "server_settings" not in pooler_args

    pgbouncer = Settings(
        _env_file=None,  # type: ignore[call-arg]
        DATABASE_URL="postgresql://u:p@pgbouncer:6432/app?pgbouncer=true",
    )
    assert pgbouncer.is_pooled_database_url is True
    bouncer_args = pgbouncer.build_asyncpg_connect_args()
    assert bouncer_args["statement_cache_size"] == 0
    assert "server_settings" not in bouncer_args


def test_production_budget_validation_enforced_for_direct_postgres(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Staging/production fail fast when direct PG pool budget exceeds limit."""
    monkeypatch.delenv("VERCEL", raising=False)
    with pytest.raises(ValidationError, match="PostgreSQL connection budget exceeded"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            **_prod_kwargs(  # type: ignore[arg-type]
                APP_EXPECTED_INSTANCES=2,
                APP_EXPECTED_WORKERS=2,
                DATABASE_POOL_SIZE=15,
                DATABASE_MAX_OVERFLOW=15,
                POSTGRES_RESERVED_CONNECTIONS=15,
                POSTGRES_MAX_CONNECTIONS_BUDGET=100,
            ),
        )

    ok_cfg = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(  # type: ignore[arg-type]
            APP_EXPECTED_INSTANCES=2,
            APP_EXPECTED_WORKERS=2,
            DATABASE_POOL_SIZE=8,
            DATABASE_MAX_OVERFLOW=12,
            POSTGRES_RESERVED_CONNECTIONS=15,
            POSTGRES_MAX_CONNECTIONS_BUDGET=100,
        ),
    )
    assert ok_cfg.db_capacity_budget()["pg_headroom"] == 5

    # Pooled URLs (Neon/PgBouncer) are exempt from direct PG max_connections ceiling
    pooled_ok = Settings(
        _env_file=None,  # type: ignore[call-arg]
        **_prod_kwargs(  # type: ignore[arg-type]
            DATABASE_URL="postgresql://u:p@pgbouncer:6432/app?pgbouncer=true",
            APP_EXPECTED_INSTANCES=3,
            APP_EXPECTED_WORKERS=2,
            DATABASE_POOL_SIZE=10,
            DATABASE_MAX_OVERFLOW=10,
            POSTGRES_MAX_CONNECTIONS_BUDGET=100,
        ),
    )
    assert pooled_ok.is_pooled_database_url is True


@pytest.mark.asyncio
async def test_get_db_pool_stats_reports_uninitialized_and_null_pool() -> None:
    """get_db_pool_stats handles NullPool cleanly without raising."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=NullPool)
    try:
        stats = get_db_pool_stats(engine)
        assert stats["initialized"] is True
        assert stats["pool_class"] == "NullPool"
        assert stats["capacity"] == 0
        assert stats["utilization_percent"] == 0.0
    finally:
        await engine.dispose()
