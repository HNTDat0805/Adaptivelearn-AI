"""Tests for database initialization and initial superuser bootstrapping."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.core.config import Settings
from backend.app.core.security import verify_password
from backend.app.db.base import Base
from backend.app.db.init_db import init_initial_superuser, init_initial_user
from backend.app.models.auth import Role, SystemRole


@pytest.mark.asyncio
async def test_init_initial_superuser_skipped_when_not_configured() -> None:
    """Verify init_initial_superuser is a no-op when credentials are None."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = Settings(
        APP_ENV="local",
        FIRST_SUPERUSER=None,
        FIRST_SUPERUSER_PASSWORD=None,
    )

    async with AsyncSession(engine) as session:
        result = await init_initial_superuser(session, settings=settings)
        assert result is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_init_initial_superuser_creates_admin_and_idempotent() -> None:
    """Verify init_initial_superuser creates superuser and is idempotent."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = Settings(
        APP_ENV="local",
        FIRST_SUPERUSER="bootstrap.admin@adaptivelearn.ai",
        FIRST_SUPERUSER_PASSWORD="SuperSecretPassword123!",
    )

    async with AsyncSession(engine) as session:
        # Pre-seed the admin role in SQLite memory DB
        admin_role = Role(
            name=SystemRole.ADMIN.value,
            description="System Administrator",
        )
        session.add(admin_role)
        await session.commit()

        # First run: should create new admin
        admin_user = await init_initial_superuser(session, settings=settings)
        assert admin_user is not None
        assert admin_user.email == "bootstrap.admin@adaptivelearn.ai"
        assert admin_user.is_active is True
        assert admin_user.is_verified is True
        assert verify_password("SuperSecretPassword123!", admin_user.password_hash)
        assert any(r.name == SystemRole.ADMIN.value for r in admin_user.roles)

        # Second run: idempotent, returns existing user
        repeat_admin = await init_initial_superuser(session, settings=settings)
        assert repeat_admin is not None
        assert repeat_admin.id == admin_user.id
        assert repeat_admin.email == admin_user.email

    await engine.dispose()


@pytest.mark.asyncio
async def test_init_initial_user_skipped_when_not_configured() -> None:
    """Verify init_initial_user is a no-op when credentials are None."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = Settings(
        APP_ENV="local",
        FIRST_USER=None,
        FIRST_USER_PASSWORD=None,
    )

    async with AsyncSession(engine) as session:
        result = await init_initial_user(session, settings=settings)
        assert result is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_init_initial_user_creates_standard_user_and_idempotent() -> None:
    """Verify init_initial_user creates USER role user and is idempotent."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = Settings(
        APP_ENV="local",
        FIRST_USER="bootstrap.user@adaptivelearn.ai",
        FIRST_USER_PASSWORD="UserSecretPassword123!",
    )

    async with AsyncSession(engine) as session:
        # Pre-seed the user role in SQLite memory DB
        user_role = Role(
            name=SystemRole.USER.value,
            description="Standard User",
        )
        session.add(user_role)
        await session.commit()

        # First run: should create new user
        user = await init_initial_user(session, settings=settings)
        assert user is not None
        assert user.email == "bootstrap.user@adaptivelearn.ai"
        assert user.is_active is True
        assert user.is_verified is True
        assert verify_password("UserSecretPassword123!", user.password_hash)
        assert any(r.name == SystemRole.USER.value for r in user.roles)

        # Second run: idempotent, returns existing user
        repeat_user = await init_initial_user(session, settings=settings)
        assert repeat_user is not None
        assert repeat_user.id == user.id
        assert repeat_user.email == user.email

    await engine.dispose()
