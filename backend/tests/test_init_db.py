"""Tests for database initialization and initial superuser bootstrapping."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.core.config import Settings
from backend.app.core.security import hash_password, verify_password
from backend.app.db.base import Base
from backend.app.db.init_db import (
    init_initial_superuser,
    init_initial_user,
    init_initial_users,
)
from backend.app.models.auth import Role, SystemRole, User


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

    async with AsyncSession(engine, expire_on_commit=False) as session:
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

    async with AsyncSession(engine, expire_on_commit=False) as session:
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
        _env_file=None,
        APP_ENV="local",
        FIRST_USER=None,
        FIRST_USER_PASSWORD=None,
        FIRST_USER_1=None,
        FIRST_USER_1_PASSWORD=None,
        FIRST_USER_2=None,
        FIRST_USER_2_PASSWORD=None,
    )

    async with AsyncSession(engine, expire_on_commit=False) as session:
        result = await init_initial_user(session, settings=settings)
        assert result is None

    await engine.dispose()


@pytest.mark.asyncio
async def test_init_initial_user_creates_standard_user_and_idempotent() -> None:
    """Verify init_initial_users creates First User 1 & 2 and migrates legacy user."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    settings = Settings(
        _env_file=None,
        APP_ENV="local",
        FIRST_USER_1="user1@adaptivelearn.ai",
        FIRST_USER_1_PASSWORD="UserSecretPassword123!",
        FIRST_USER_2="user2@adaptivelearn.ai",
        FIRST_USER_2_PASSWORD="User2SecretPassword123!",
    )

    async with AsyncSession(engine, expire_on_commit=False) as session:
        user_role = Role(
            name=SystemRole.USER.value,
            description="Standard User",
        )
        teacher_role = Role(
            name=SystemRole.TEACHER.value,
            description="Teacher Role",
        )
        student_role = Role(
            name=SystemRole.STUDENT.value,
            description="Student Role",
        )
        session.add_all([user_role, teacher_role, student_role])
        await session.flush()

        # Pre-seed legacy user@adaptivelearn.ai to verify in-place migration
        legacy_user = User(
            email="user@adaptivelearn.ai",
            password_hash=hash_password("OldPassword123!"),
            full_name="Standard User",
            is_active=True,
            is_verified=True,
        )
        legacy_user.roles.append(user_role)
        session.add(legacy_user)
        await session.commit()
        legacy_id = legacy_user.id

        # First run: migrates user@ -> user1@ (TEACHER) and creates user2@ (STUDENT)
        users = await init_initial_users(session, settings=settings)
        assert len(users) == 2
        u1, u2 = users
        assert u1.id == legacy_id
        assert u1.email == "user1@adaptivelearn.ai"
        assert u1.full_name == "First User 1"
        assert verify_password("UserSecretPassword123!", u1.password_hash)
        assert any(r.name == SystemRole.TEACHER.value for r in u1.roles)

        assert u2.id != legacy_id
        assert u2.email == "user2@adaptivelearn.ai"
        assert u2.full_name == "First User 2"
        assert u2.is_active is True
        assert u2.is_verified is True
        assert verify_password("User2SecretPassword123!", u2.password_hash)
        assert any(r.name == SystemRole.STUDENT.value for r in u2.roles)

        # Second run: idempotent, returns same users
        repeat_u1 = await init_initial_user(session, settings=settings)
        assert repeat_u1 is not None
        assert repeat_u1.id == u1.id
        assert repeat_u1.email == "user1@adaptivelearn.ai"

        # Drifted roles reset strictly back to user1=TEACHER, user2=STUDENT
        u1.roles = [student_role, teacher_role]
        u2.roles = [teacher_role]
        session.add_all([u1, u2])
        await session.commit()

        fixed_users = await init_initial_users(session, settings=settings)
        assert len(fixed_users) == 2
        assert [r.name for r in fixed_users[0].roles] == [SystemRole.TEACHER.value]
        assert [r.name for r in fixed_users[1].roles] == [SystemRole.STUDENT.value]

    await engine.dispose()
