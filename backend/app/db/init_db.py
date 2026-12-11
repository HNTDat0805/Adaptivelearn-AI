"""Database initialization utilities and initial superuser/user bootstrap."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.authorization import (
    ADMIN_PERMISSIONS,
    DEFAULT_USER_PERMISSIONS,
    STUDENT_PERMISSIONS,
    TEACHER_PERMISSIONS,
    SystemPermission,
    SystemRole,
    has_role,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger
from backend.app.core.security import hash_password, verify_password
from backend.app.models.auth import Permission, Role, RolePermission, User

logger = get_logger(__name__)

_SEED_PASSWORD_HASH_CACHE: dict[str, str] = {}


def _deterministic_seed_user_id(normalized_email: str) -> uuid.UUID:
    """Return a deterministic UUIDv5 so seeded users share IDs across instances."""
    return uuid.uuid5(
        uuid.NAMESPACE_DNS,
        f"adaptivelearn.seed.user.{normalized_email}",
    )


def _cached_seed_password_hash(password: str) -> str:
    """Cache Argon2 hashes for seed passwords in memory to speed up cold start."""
    cached = _SEED_PASSWORD_HASH_CACHE.get(password)
    if cached is None:
        cached = hash_password(password)
        _SEED_PASSWORD_HASH_CACHE[password] = cached
    return cached


async def init_initial_superuser(
    db: AsyncSession,
    settings: Settings | None = None,
) -> User | None:
    """Bootstrap initial administrator account if configured in environment (.env).

    If FIRST_SUPERUSER or FIRST_SUPERUSER_PASSWORD is not provided, this is a no-op.
    If the superuser already exists, synchronizes the password if changed.
    Otherwise, creates the superuser with the ADMIN role and active/verified status.
    """
    cfg = settings or get_settings()
    if not cfg.FIRST_SUPERUSER or not cfg.FIRST_SUPERUSER_PASSWORD:
        logger.debug(
            "No FIRST_SUPERUSER configured in environment; skipping superuser init."
        )
        return None

    normalized_email = User.normalize_email(cfg.FIRST_SUPERUSER)
    stmt = (
        select(User)
        .options(selectinload(User.roles))
        .where(User.email == normalized_email)
    )
    result = await db.execute(stmt)
    existing_user = result.scalar_one_or_none()

    # Fetch ADMIN role
    role_stmt = select(Role).where(Role.name == SystemRole.ADMIN.value)
    role_result = await db.execute(role_stmt)
    admin_role = role_result.scalar_one_or_none()

    if existing_user is not None:
        updated = False
        if not verify_password(
            cfg.FIRST_SUPERUSER_PASSWORD, existing_user.password_hash
        ):
            existing_user.password_hash = hash_password(cfg.FIRST_SUPERUSER_PASSWORD)
            updated = True
            logger.info(
                "Updated password for initial superuser '%s'.", normalized_email
            )
        if admin_role is not None and not has_role(existing_user, SystemRole.ADMIN):
            existing_user.roles.append(admin_role)
            updated = True
        if updated:
            db.add(existing_user)
            await db.commit()
            await db.refresh(existing_user)
        else:
            logger.info(
                "Initial superuser '%s' already exists in database.",
                normalized_email,
            )
        return existing_user

    superuser = User(
        id=_deterministic_seed_user_id(normalized_email),
        email=normalized_email,
        password_hash=_cached_seed_password_hash(cfg.FIRST_SUPERUSER_PASSWORD),
        full_name="System Administrator",
        is_active=True,
        is_verified=True,
    )
    if admin_role is not None:
        superuser.roles.append(admin_role)

    db.add(superuser)
    await db.commit()
    await db.refresh(superuser)
    logger.info("Successfully created initial superuser '%s'.", normalized_email)
    return superuser


async def _upsert_standard_user(
    db: AsyncSession,
    *,
    email: str,
    password: str,
    full_name: str,
    target_role: SystemRole = SystemRole.STUDENT,
    legacy_emails: tuple[str, ...] = (),
    legacy_names: tuple[str, ...] = (),
) -> User:
    """Create or synchronize a seeded non-admin user account idempotently."""
    normalized_email = User.normalize_email(email)
    stmt = (
        select(User)
        .options(selectinload(User.roles))
        .where(User.email == normalized_email)
    )
    existing_user = (await db.execute(stmt)).scalar_one_or_none()

    # If upgrading an existing legacy seed account (e.g. user@ -> user1@),
    # rename it in place so existing courses/classes remain attached to its UUID.
    migrated = False
    if existing_user is None and legacy_emails:
        for legacy_email in legacy_emails:
            legacy_norm = User.normalize_email(legacy_email)
            if legacy_norm == normalized_email:
                continue
            legacy_stmt = (
                select(User)
                .options(selectinload(User.roles))
                .where(User.email == legacy_norm)
            )
            legacy_user = (await db.execute(legacy_stmt)).scalar_one_or_none()
            if legacy_user is not None:
                legacy_user.email = normalized_email
                legacy_user.full_name = full_name
                existing_user = legacy_user
                migrated = True
                logger.info(
                    "Migrated initial user '%s' -> '%s' (%s).",
                    legacy_norm,
                    normalized_email,
                    full_name,
                )
                break

    role_stmt = select(Role).where(Role.name == target_role.value)
    assigned_role = (await db.execute(role_stmt)).scalar_one_or_none()

    if existing_user is not None:
        updated = migrated
        if legacy_names and existing_user.full_name in legacy_names:
            existing_user.full_name = full_name
            updated = True
        if not verify_password(password, existing_user.password_hash):
            existing_user.password_hash = hash_password(password)
            updated = True
            logger.info("Updated password for initial user '%s'.", normalized_email)
        if assigned_role is not None:
            non_admin_roles = {
                SystemRole.USER.value,
                SystemRole.STUDENT.value,
                SystemRole.TEACHER.value,
            }
            desired_roles = [
                r for r in existing_user.roles if r.name not in non_admin_roles
            ]
            desired_roles.append(assigned_role)
            if {r.name for r in existing_user.roles} != {r.name for r in desired_roles}:
                existing_user.roles = desired_roles
                updated = True
        if updated:
            db.add(existing_user)
            await db.commit()
            await db.refresh(existing_user)
        else:
            logger.info(
                "Initial user '%s' already exists in database.",
                normalized_email,
            )
        return existing_user

    standard_user = User(
        id=_deterministic_seed_user_id(normalized_email),
        email=normalized_email,
        password_hash=_cached_seed_password_hash(password),
        full_name=full_name,
        is_active=True,
        is_verified=True,
    )
    if assigned_role is not None:
        standard_user.roles.append(assigned_role)

    db.add(standard_user)
    await db.commit()
    await db.refresh(standard_user)
    logger.info(
        "Successfully created initial user '%s' (%s).",
        normalized_email,
        full_name,
    )
    return standard_user


async def init_initial_user(
    db: AsyncSession,
    settings: Settings | None = None,
) -> User | None:
    """Bootstrap initial standard user 1 account if configured in environment (.env).

    Supports FIRST_USER_1 / FIRST_USER_1_PASSWORD and legacy FIRST_USER aliases.
    Renames legacy 'user@adaptivelearn.ai' / 'Standard User' to First User 1 in place.
    """
    cfg = settings or get_settings()
    email = cfg.resolved_first_user_1
    password = cfg.resolved_first_user_1_password
    if not email or not password:
        logger.debug(
            "No FIRST_USER_1/FIRST_USER configured; skipping initial user 1 bootstrap."
        )
        return None

    return await _upsert_standard_user(
        db,
        email=email,
        password=password,
        full_name="First User 1",
        target_role=SystemRole.TEACHER,
        legacy_emails=("user@adaptivelearn.ai",),
        legacy_names=("Standard User", "First User"),
    )


async def init_initial_user_2(
    db: AsyncSession,
    settings: Settings | None = None,
) -> User | None:
    """Bootstrap initial standard user 2 account if configured in environment (.env)."""
    cfg = settings or get_settings()
    if not cfg.FIRST_USER_2 or not cfg.FIRST_USER_2_PASSWORD:
        logger.debug("No FIRST_USER_2 configured; skipping initial user 2 bootstrap.")
        return None

    return await _upsert_standard_user(
        db,
        email=cfg.FIRST_USER_2,
        password=cfg.FIRST_USER_2_PASSWORD,
        full_name="First User 2",
        target_role=SystemRole.STUDENT,
    )


async def init_initial_users(
    db: AsyncSession,
    settings: Settings | None = None,
) -> list[User]:
    """Bootstrap configured initial USER accounts (First User 1 and First User 2)."""
    created: list[User] = []
    u1 = await init_initial_user(db, settings=settings)
    if u1 is not None:
        created.append(u1)
    u2 = await init_initial_user_2(db, settings=settings)
    if u2 is not None:
        created.append(u2)
    return created


async def ensure_serverless_sqlite_seeded(
    db: AsyncSession,
    settings: Settings | None = None,
) -> None:
    """Seed baseline RBAC roles, permissions, and demo users for serverless DBs."""
    cfg = settings or get_settings()
    existing_roles = (await db.execute(select(Role))).scalars().all()
    existing_role_map = {r.name: r for r in existing_roles}
    required_roles = {
        SystemRole.STUDENT.value,
        SystemRole.TEACHER.value,
        SystemRole.ADMIN.value,
    }
    if required_roles.issubset(existing_role_map.keys()):
        return

    role_specs: list[tuple[SystemRole, str, frozenset[SystemPermission]]] = [
        (
            SystemRole.STUDENT,
            "Student Role (Learning & Assessment Taking)",
            STUDENT_PERMISSIONS,
        ),
        (
            SystemRole.TEACHER,
            "Teacher Role (Course, Class, Assessment & Proctoring Management)",
            TEACHER_PERMISSIONS,
        ),
        (
            SystemRole.USER,
            "Legacy Standard User Compatibility Role",
            DEFAULT_USER_PERMISSIONS,
        ),
        (
            SystemRole.ADMIN,
            "Platform Administrator Role",
            ADMIN_PERMISSIONS,
        ),
    ]

    existing_perm_objs = (await db.execute(select(Permission))).scalars().all()
    perm_map: dict[str, Permission] = {p.name: p for p in existing_perm_objs}
    for perm_enum in SystemPermission:
        if perm_enum.value not in perm_map:
            perm_obj = Permission(
                name=perm_enum.value,
                description=f"Permission for {perm_enum.value}",
            )
            db.add(perm_obj)
            perm_map[perm_enum.value] = perm_obj
    await db.flush()

    for role_enum, desc, role_perms in role_specs:
        role_obj = existing_role_map.get(role_enum.value)
        if role_obj is None:
            role_obj = Role(name=role_enum.value, description=desc)
            db.add(role_obj)
            await db.flush()
            existing_role_map[role_enum.value] = role_obj
            for p_enum in role_perms:
                db.add(
                    RolePermission(
                        role_id=role_obj.id,
                        permission_id=perm_map[p_enum.value].id,
                    )
                )
    await db.commit()

    effective_cfg = cfg.model_copy(
        update={
            "FIRST_SUPERUSER": cfg.FIRST_SUPERUSER or "admin@adaptivelearn.ai",
            "FIRST_SUPERUSER_PASSWORD": (cfg.FIRST_SUPERUSER_PASSWORD or "admin123"),
            "FIRST_USER_1": cfg.resolved_first_user_1 or "user1@adaptivelearn.ai",
            "FIRST_USER_1_PASSWORD": (cfg.resolved_first_user_1_password or "user123"),
            "FIRST_USER_2": cfg.FIRST_USER_2 or "user2@adaptivelearn.ai",
            "FIRST_USER_2_PASSWORD": cfg.FIRST_USER_2_PASSWORD or "user123",
        }
    )
    await init_initial_superuser(db, effective_cfg)
    await init_initial_users(db, effective_cfg)


init_initial_admin = init_initial_superuser
