"""Tests for Auth & RBAC models, relationships, and migrations."""

import asyncio
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from backend.app.db.base import Base
from backend.app.models.auth import (
    Permission,
    Role,
    RolePermission,
    SystemPermission,
    SystemRole,
    User,
    UserRole,
)


@pytest.fixture
async def async_db():
    """Fixture providing an isolated in-memory SQLite database session."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSession(engine, expire_on_commit=False) as session:
        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_user_table_and_attributes(async_db: AsyncSession) -> None:
    """Verify User table exists, fields map correctly, and UUID PK is generated."""
    user = User(
        email="student@adaptivelearn.ai",
        password_hash="argon2_hashed_secret",
        full_name="Jane Student",
        is_active=True,
        is_verified=False,
    )
    async_db.add(user)
    await async_db.commit()
    await async_db.refresh(user)

    assert isinstance(user.id, uuid.UUID)
    assert user.email == "student@adaptivelearn.ai"
    assert user.password_hash == "argon2_hashed_secret"
    assert user.full_name == "Jane Student"
    assert user.is_active is True
    assert user.is_verified is False
    assert user.last_login_at is None
    assert user.created_at is not None
    assert user.updated_at is not None


def test_user_email_normalization() -> None:
    """Verify email normalization strips surrounding whitespace and lowercases."""
    raw_email = "  Student.One@AdaptiveLearn.AI  "
    normalized = User.normalize_email(raw_email)
    assert normalized == "student.one@adaptivelearn.ai"


@pytest.mark.asyncio
async def test_user_email_uniqueness_enforced(async_db: AsyncSession) -> None:
    """Verify that duplicate user emails violate unique database constraint."""
    user1 = User(
        email="duplicate@adaptivelearn.ai",
        password_hash="hash1",
        full_name="User 1",
    )
    async_db.add(user1)
    await async_db.commit()

    user2 = User(
        email="duplicate@adaptivelearn.ai",
        password_hash="hash2",
        full_name="User 2",
    )
    async_db.add(user2)
    with pytest.raises(IntegrityError):
        await async_db.commit()
    await async_db.rollback()


@pytest.mark.asyncio
async def test_role_table_and_uniqueness(async_db: AsyncSession) -> None:
    """Verify Role table exists and name uniqueness is strictly enforced."""
    role1 = Role(
        name=SystemRole.STUDENT,
        description="Learner with course and assessment access",
    )
    async_db.add(role1)
    await async_db.commit()
    await async_db.refresh(role1)

    assert isinstance(role1.id, uuid.UUID)
    assert role1.name == "STUDENT"
    assert role1.created_at is not None
    assert role1.updated_at is not None

    role_dup = Role(name=SystemRole.STUDENT, description="Duplicate student role")
    async_db.add(role_dup)
    with pytest.raises(IntegrityError):
        await async_db.commit()
    await async_db.rollback()


@pytest.mark.asyncio
async def test_permission_table_and_uniqueness(async_db: AsyncSession) -> None:
    """Verify Permission table exists and name uniqueness is strictly enforced."""
    perm1 = Permission(
        name=SystemPermission.COURSE_READ,
        description="View published course catalog",
    )
    async_db.add(perm1)
    await async_db.commit()
    await async_db.refresh(perm1)

    assert isinstance(perm1.id, uuid.UUID)
    assert perm1.name == "course:read"
    assert perm1.created_at is not None
    assert perm1.updated_at is not None

    perm_dup = Permission(
        name=SystemPermission.COURSE_READ, description="Duplicate permission"
    )
    async_db.add(perm_dup)
    with pytest.raises(IntegrityError):
        await async_db.commit()
    await async_db.rollback()


@pytest.mark.asyncio
async def test_user_role_association_and_relationships(
    async_db: AsyncSession,
) -> None:
    """Verify M:N mapping between User and Role via UserRole association."""
    user = User(
        email="educator@adaptivelearn.ai",
        password_hash="hash_pw",
        full_name="Prof. Educator",
    )
    role_teacher = Role(
        name=SystemRole.TEACHER, description="Educator authoring courses"
    )
    role_admin = Role(name=SystemRole.ADMIN, description="System administrator")

    user.roles.extend([role_teacher, role_admin])
    async_db.add_all([user, role_teacher, role_admin])
    await async_db.commit()

    # Query back
    stmt = select(User).where(User.email == "educator@adaptivelearn.ai")
    res = await async_db.execute(stmt)
    fetched_user = res.scalar_one()

    role_names = {r.name for r in fetched_user.roles}
    assert SystemRole.TEACHER in role_names
    assert SystemRole.ADMIN in role_names

    # Verify reverse relationship from Role to Users
    role_stmt = select(Role).where(Role.name == SystemRole.TEACHER)
    role_res = await async_db.execute(role_stmt)
    fetched_role = role_res.scalar_one()
    assert len(fetched_role.users) == 1
    assert fetched_role.users[0].email == "educator@adaptivelearn.ai"


@pytest.mark.asyncio
async def test_role_permission_association_and_relationships(
    async_db: AsyncSession,
) -> None:
    """Verify M:N mapping between Role and Permission via RolePermission association."""
    role = Role(name=SystemRole.STUDENT, description="Student Role")
    perm1 = Permission(name=SystemPermission.COURSE_READ, description="Read courses")
    perm2 = Permission(
        name=SystemPermission.ASSESSMENT_SUBMIT,
        description="Submit assessments",
    )

    role.permissions.extend([perm1, perm2])
    async_db.add_all([role, perm1, perm2])
    await async_db.commit()

    stmt = select(Role).where(Role.name == SystemRole.STUDENT)
    res = await async_db.execute(stmt)
    fetched_role = res.scalar_one()

    perm_names = {p.name for p in fetched_role.permissions}
    assert SystemPermission.COURSE_READ in perm_names
    assert SystemPermission.ASSESSMENT_SUBMIT in perm_names

    # Reverse relationship from Permission to Roles
    perm_stmt = select(Permission).where(
        Permission.name == SystemPermission.ASSESSMENT_SUBMIT
    )
    perm_res = await async_db.execute(perm_stmt)
    fetched_perm = perm_res.scalar_one()
    assert len(fetched_perm.roles) == 1
    assert fetched_perm.roles[0].name == SystemRole.STUDENT


@pytest.mark.asyncio
async def test_cascade_delete_integrity(async_db: AsyncSession) -> None:
    """Verify cascade deletion on user_roles and role_permissions associations."""
    user = User(
        email="delete_target@adaptivelearn.ai",
        password_hash="hash_pw",
        full_name="Delete Target",
    )
    role = Role(name=SystemRole.ADMIN, description="Administrator for delete test")
    perm = Permission(
        name=SystemPermission.SYSTEM_ADMIN, description="Admin permission"
    )

    role.permissions.append(perm)
    user.roles.append(role)

    async_db.add_all([user, role, perm])
    await async_db.commit()

    # 1. Delete User -> UserRole association must be deleted, Role must persist
    await async_db.delete(user)
    await async_db.commit()

    role_check = await async_db.execute(
        select(Role).where(Role.name == SystemRole.ADMIN)
    )
    assert role_check.scalar_one_or_none() is not None

    user_role_check = await async_db.execute(select(UserRole))
    assert user_role_check.scalars().all() == []

    # 2. Delete Role -> RolePermission association must be deleted; Permission persists
    await async_db.delete(role)
    await async_db.commit()

    perm_check = await async_db.execute(
        select(Permission).where(Permission.name == SystemPermission.SYSTEM_ADMIN)
    )
    assert perm_check.scalar_one_or_none() is not None

    role_perm_check = await async_db.execute(select(RolePermission))
    assert role_perm_check.scalars().all() == []


@pytest.mark.asyncio
async def test_alembic_migration_upgrade_downgrade_cycle(tmp_path: Path) -> None:
    """Verify migration 0002_auth_rbac_schema cleanly upgrades and downgrades."""
    db_file = tmp_path / "test_migration_cycle.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # 1. Upgrade to head
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    # Connect to the migrated SQLite database and verify seed records
    engine = create_async_engine(db_url, echo=False)
    async with AsyncSession(engine) as session:
        # Check Roles
        roles_res = await session.execute(select(Role))
        roles = roles_res.scalars().all()
        role_map = {r.name: r for r in roles}
        assert "STUDENT" in role_map
        assert "TEACHER" in role_map
        assert "ADMIN" in role_map
        assert len(roles) == 3

        # Check Permissions
        perms_res = await session.execute(select(Permission))
        perms = perms_res.scalars().all()
        assert len(perms) == 21

        # Check STUDENT role permissions (exact 6)
        student_perms = {p.name for p in role_map["STUDENT"].permissions}
        assert len(student_perms) == 6
        assert "profile:read" in student_perms
        assert "profile:update" in student_perms
        assert "course:read" in student_perms
        assert "lesson:read" in student_perms
        assert "assessment:read" in student_perms
        assert "assessment:submit" in student_perms
        assert "course:create" not in student_perms

        # Check TEACHER role permissions (exact 16)
        teacher_perms = {p.name for p in role_map["TEACHER"].permissions}
        assert len(teacher_perms) == 16
        assert "course:create" in teacher_perms
        assert "course:update" in teacher_perms
        assert "assessment:create" in teacher_perms
        assert "assessment:grade" in teacher_perms
        assert "analytics:read" in teacher_perms
        assert "system:admin" not in teacher_perms

        # Check ADMIN role permissions (all 21)
        admin_perms = {p.name for p in role_map["ADMIN"].permissions}
        assert len(admin_perms) == 21
        assert "system:admin" in admin_perms
        assert "user:manage" in admin_perms
        assert "user:read" in admin_perms

    await engine.dispose()

    # 2. Downgrade by 1 revision (revert 0002)
    await asyncio.to_thread(command.downgrade, alembic_cfg, "-1")

    # 3. Re-upgrade cleanly
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    engine2 = create_async_engine(db_url, echo=False)
    async with AsyncSession(engine2) as session:
        roles_res2 = await session.execute(select(Role))
        assert len(roles_res2.scalars().all()) == 3
    await engine2.dispose()
