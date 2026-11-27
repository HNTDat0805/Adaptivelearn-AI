"""Database initialization utilities and initial superuser/user bootstrap."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.authorization import (
    ADMIN_PERMISSIONS,
    DEFAULT_USER_PERMISSIONS,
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
    legacy_emails: tuple[str, ...] = (),
    legacy_names: tuple[str, ...] = (),
) -> User:
    """Create or synchronize a seeded USER-role account idempotently."""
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

    role_stmt = select(Role).where(Role.name == SystemRole.USER.value)
    user_role = (await db.execute(role_stmt)).scalar_one_or_none()

    if existing_user is not None:
        updated = migrated
        if legacy_names and existing_user.full_name in legacy_names:
            existing_user.full_name = full_name
            updated = True
        if not verify_password(password, existing_user.password_hash):
            existing_user.password_hash = hash_password(password)
            updated = True
            logger.info("Updated password for initial user '%s'.", normalized_email)
        if user_role is not None and not has_role(existing_user, SystemRole.USER):
            existing_user.roles.append(user_role)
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
    if user_role is not None:
        standard_user.roles.append(user_role)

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
    """Seed baseline RBAC roles, permissions, and demo users for serverless SQLite."""
    cfg = settings or get_settings()
    existing_roles = (await db.execute(select(Role))).scalars().all()
    if existing_roles:
        return
    if not existing_roles:
        role_user = Role(
            name=SystemRole.USER.value,
            description="Standard Learner and Instructor Role",
        )
        role_admin = Role(
            name=SystemRole.ADMIN.value,
            description="Platform Administrator Role",
        )
        db.add_all([role_user, role_admin])
        await db.flush()

        perm_map: dict[SystemPermission, Permission] = {}
        for perm_enum in SystemPermission:
            perm_obj = Permission(
                name=perm_enum.value,
                description=f"Permission for {perm_enum.value}",
            )
            db.add(perm_obj)
            perm_map[perm_enum] = perm_obj
        await db.flush()

        for p_enum in DEFAULT_USER_PERMISSIONS:
            db.add(
                RolePermission(
                    role_id=role_user.id,
                    permission_id=perm_map[p_enum].id,
                )
            )
        for p_enum in ADMIN_PERMISSIONS:
            db.add(
                RolePermission(
                    role_id=role_admin.id,
                    permission_id=perm_map[p_enum].id,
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
