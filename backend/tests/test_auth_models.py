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
from sqlalchemy.orm import selectinload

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
        name=SystemRole.USER,
        description="Standard platform user with course and assessment access",
    )
    async_db.add(role1)
    await async_db.commit()
    await async_db.refresh(role1)

    assert isinstance(role1.id, uuid.UUID)
    assert role1.name == "USER"
    assert role1.created_at is not None
    assert role1.updated_at is not None

    role_dup = Role(name=SystemRole.USER, description="Duplicate user role")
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
    role_user = Role(name=SystemRole.USER, description="Standard platform user")
    role_admin = Role(name=SystemRole.ADMIN, description="System administrator")

    user.roles.extend([role_user, role_admin])
    async_db.add_all([user, role_user, role_admin])
    await async_db.commit()

    # Query back
    stmt = select(User).where(User.email == "educator@adaptivelearn.ai")
    res = await async_db.execute(stmt)
    fetched_user = res.scalar_one()

    role_names = {r.name for r in fetched_user.roles}
    assert SystemRole.USER in role_names
    assert SystemRole.ADMIN in role_names

    # Verify reverse relationship from Role to Users
    role_stmt = select(Role).where(Role.name == SystemRole.USER)
    role_res = await async_db.execute(role_stmt)
    fetched_role = role_res.scalar_one()
    assert len(fetched_role.users) == 1
    assert fetched_role.users[0].email == "educator@adaptivelearn.ai"


@pytest.mark.asyncio
async def test_role_permission_association_and_relationships(
    async_db: AsyncSession,
) -> None:
    """Verify M:N mapping between Role and Permission via RolePermission association."""
    role = Role(name=SystemRole.USER, description="User Role")
    perm1 = Permission(name=SystemPermission.COURSE_READ, description="Read courses")
    perm2 = Permission(
        name=SystemPermission.ASSESSMENT_SUBMIT,
        description="Submit assessments",
    )

    role.permissions.extend([perm1, perm2])
    async_db.add_all([role, perm1, perm2])
    await async_db.commit()

    stmt = select(Role).where(Role.name == SystemRole.USER)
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
    assert fetched_perm.roles[0].name == SystemRole.USER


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
    """Verify Alembic migration stack upgrades cleanly to head (0013) and downgrades."""
    db_file = tmp_path / "test_migration_cycle.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # 0. Verify all migration revision IDs fit PostgreSQL alembic_version VARCHAR(32)
    from alembic.script import ScriptDirectory

    scripts = ScriptDirectory.from_config(alembic_cfg)
    for rev in scripts.walk_revisions():
        assert len(rev.revision) <= 32, f"Revision ID exceeds 32 chars: {rev.revision}"

    # 1. Upgrade to head (0013_split_teacher_student)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    # Connect to the migrated SQLite database and verify seed roles
    engine = create_async_engine(db_url, echo=False)
    async with AsyncSession(engine) as session:
        roles_res = await session.execute(
            select(Role).options(selectinload(Role.permissions))
        )
        roles = roles_res.scalars().all()
        role_map = {r.name: r for r in roles}
        assert {"STUDENT", "TEACHER", "ADMIN"}.issubset(role_map.keys())

        # Check Permissions
        perms_res = await session.execute(select(Permission))
        perms = perms_res.scalars().all()
        assert len(perms) == 21

        # Check STUDENT permissions (7) and zero authoring/admin perms
        student_perms = {p.name for p in role_map["STUDENT"].permissions}
        assert "profile:read" in student_perms
        assert "course:read" in student_perms
        assert "assessment:read" in student_perms
        assert "assessment:submit" in student_perms
        assert "analytics:read" in student_perms
        assert "course:create" not in student_perms
        assert "system:admin" not in student_perms

        # Check TEACHER permissions (17) and zero exam-taking/admin perms
        teacher_perms = {p.name for p in role_map["TEACHER"].permissions}
        assert "course:create" in teacher_perms
        assert "assessment:create" in teacher_perms
        assert "assessment:grade" in teacher_perms
        assert "student:read" in teacher_perms
        assert "system:admin" not in teacher_perms
        assert "user:manage" not in teacher_perms

        # Check ADMIN role permissions (all 21)
        admin_perms = {p.name for p in role_map["ADMIN"].permissions}
        assert len(admin_perms) == 21
        assert "system:admin" in admin_perms
        assert "user:manage" in admin_perms
        assert "user:read" in admin_perms

    await engine.dispose()

    # 2. Downgrade by 1 revision (revert 0013 -> 0012)
    await asyncio.to_thread(command.downgrade, alembic_cfg, "-1")

    # 3. Re-upgrade cleanly to head
    await asyncio.to_thread(command.upgrade, alembic_cfg, "head")

    engine2 = create_async_engine(db_url, echo=False)
    async with AsyncSession(engine2) as session:
        roles_res2 = await session.execute(select(Role))
        role_names = {r.name for r in roles_res2.scalars().all()}
        assert {"STUDENT", "TEACHER", "ADMIN"}.issubset(role_names)
    await engine2.dispose()


@pytest.mark.asyncio
async def test_migration_0008_data_migration_deduplication_and_preservation(
    tmp_path: Path,
) -> None:
    """Verify 0008 migrates STUDENT/TEACHER to USER (deduped) and keeps ADMIN."""
    db_file = tmp_path / "test_migration_0008_data.db"
    db_url = f"sqlite+aiosqlite:///{db_file}"

    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    # Upgrade to 0007 (pre-RBAC refactor state)
    await asyncio.to_thread(command.upgrade, alembic_cfg, "0007_teacher_intelligence")

    engine = create_async_engine(db_url, echo=False)
    async with AsyncSession(engine) as session:
        roles = (await session.execute(select(Role))).scalars().all()
        role_map = {r.name: r for r in roles}
        assert set(role_map.keys()) == {"STUDENT", "TEACHER", "ADMIN"}

        u_student = User(email="s@test.com", password_hash="h", full_name="S")
        u_teacher = User(email="t@test.com", password_hash="h", full_name="T")
        u_both = User(email="both@test.com", password_hash="h", full_name="Both")
        u_admin = User(email="admin@test.com", password_hash="h", full_name="Admin")
        session.add_all([u_student, u_teacher, u_both, u_admin])
        await session.flush()

        session.add_all(
            [
                UserRole(user_id=u_student.id, role_id=role_map["STUDENT"].id),
                UserRole(user_id=u_teacher.id, role_id=role_map["TEACHER"].id),
                UserRole(user_id=u_both.id, role_id=role_map["STUDENT"].id),
                UserRole(user_id=u_both.id, role_id=role_map["TEACHER"].id),
                UserRole(user_id=u_admin.id, role_id=role_map["ADMIN"].id),
            ]
        )
        await session.commit()
    await engine.dispose()

    # Run migration 0008 explicitly (pinned revision)
    await asyncio.to_thread(
        command.upgrade, alembic_cfg, "0008_refactor_rbac_two_roles"
    )

    engine2 = create_async_engine(db_url, echo=False)
    async with AsyncSession(engine2) as session:
        users = (
            (await session.execute(select(User).options(selectinload(User.roles))))
            .scalars()
            .all()
        )
        user_roles_by_email = {u.email: [r.name for r in u.roles] for u in users}
        assert user_roles_by_email["s@test.com"] == ["USER"]
        assert user_roles_by_email["t@test.com"] == ["USER"]
        assert user_roles_by_email["both@test.com"] == ["USER"]
        assert user_roles_by_email["admin@test.com"] == ["ADMIN"]
    await engine2.dispose()
