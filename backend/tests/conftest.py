"""Pytest configuration and shared test fixtures."""

from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from backend.app.core.authorization import (
    ADMIN_PERMISSIONS,
    DEFAULT_USER_PERMISSIONS,
    STUDENT_PERMISSIONS,
    TEACHER_PERMISSIONS,
    SystemPermission,
    SystemRole,
)
from backend.app.core.config import Settings, get_settings
from backend.app.infrastructure.redis import reset_in_memory_redis
from backend.app.main import create_app


async def ensure_default_rbac_permissions(db: object) -> None:
    """Idempotently attach baseline RolePermission rows to existing seeded Roles.

    Only populates roles that currently have zero RolePermission entries so
    tests explicitly configuring custom/revoked permissions keep full control.
    """
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession

    from backend.app.models.auth import Permission, Role, RolePermission

    assert isinstance(db, AsyncSession)
    perm_map: dict[str, Permission] = {
        p.name: p for p in (await db.scalars(select(Permission))).all()
    }
    role_defaults = {
        SystemRole.ADMIN.value: ADMIN_PERMISSIONS,
        SystemRole.TEACHER.value: TEACHER_PERMISSIONS,
        SystemRole.STUDENT.value: STUDENT_PERMISSIONS,
        SystemRole.USER.value: DEFAULT_USER_PERMISSIONS,
    }
    roles = list((await db.scalars(select(Role))).all())
    existing_links = set(
        (
            await db.execute(
                select(RolePermission.role_id, RolePermission.permission_id)
            )
        ).all()
    )
    roles_with_links = {role_id for role_id, _ in existing_links}
    for role in roles:
        if role.id in roles_with_links:
            continue
        default_perms: frozenset[SystemPermission] | None = role_defaults.get(role.name)
        if not default_perms:
            continue
        for perm_enum in default_perms:
            perm_obj = perm_map.get(perm_enum.value)
            if perm_obj is None:
                perm_obj = Permission(
                    name=perm_enum.value,
                    description=f"Permission for {perm_enum.value}",
                )
                db.add(perm_obj)
                await db.flush()
                perm_map[perm_enum.value] = perm_obj
            db.add(RolePermission(role_id=role.id, permission_id=perm_obj.id))
    await db.commit()


@pytest.fixture(autouse=True)
def isolate_test_environment(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Isolate tests from local .env files, ambient env vars, and Redis state."""
    reset_in_memory_redis()
    get_settings.cache_clear()
    for env_var in (
        "GEMINI_ENABLED",
        "GEMINI_API_KEY",
        "GEMINI_MODEL",
        "GEMINI_TIMEOUT_SECONDS",
        "GEMINI_MAX_RETRIES",
        "GEMINI_REQUEST_TIMEOUT",
        "GEMINI_ANALYSIS_ENABLED",
        "GEMINI_ANALYSIS_INTERVAL",
        "GEMINI_MAX_INPUT_SIZE",
        "GEMINI_API_BASE_URL",
        "GEMINI_MAX_OUTPUT_TOKENS",
    ):
        monkeypatch.delenv(env_var, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    yield
    reset_in_memory_redis()
    get_settings.cache_clear()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    """Fixture providing isolated test settings."""
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        APP_NAME="AdaptiveLearn AI (Test)",
        APP_ENV="test",
        APP_VERSION="0.1.0-test",
        DEBUG=True,
        API_PREFIX="/api/v1",
        SECRET_KEY="test-secret-key-used-strictly-for-unit-testing",
        ALLOWED_ORIGINS=["http://localhost:3000"],
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        REDIS_URL="redis://localhost:6379/0",
        STORAGE_BACKEND="local",
        STORAGE_LOCAL_ROOT=str(tmp_path),
        LOG_LEVEL="DEBUG",
    )


@pytest.fixture
def app(test_settings: Settings) -> FastAPI:
    """Fixture providing a configured FastAPI application instance for testing."""
    return create_app(custom_settings=test_settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """Fixture providing an asynchronous HTTP test client."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", follow_redirects=True
    ) as ac:
        yield ac
