"""Database initialization utilities and initial superuser/user bootstrap."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.authorization import SystemRole, has_role
from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger
from backend.app.core.security import hash_password, verify_password
from backend.app.models.auth import Role, User

logger = get_logger(__name__)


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
        email=normalized_email,
        password_hash=hash_password(cfg.FIRST_SUPERUSER_PASSWORD),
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


async def init_initial_user(
    db: AsyncSession,
    settings: Settings | None = None,
) -> User | None:
    """Bootstrap initial standard user account if configured in environment (.env).

    If FIRST_USER or FIRST_USER_PASSWORD is not provided, this is a no-op.
    If the user already exists, synchronizes the password if changed.
    Otherwise, creates the user with the USER role and active/verified status.
    """
    cfg = settings or get_settings()
    if not cfg.FIRST_USER or not cfg.FIRST_USER_PASSWORD:
        logger.debug(
            "No FIRST_USER configured in environment; skipping initial user bootstrap."
        )
        return None

    normalized_email = User.normalize_email(cfg.FIRST_USER)
    stmt = (
        select(User)
        .options(selectinload(User.roles))
        .where(User.email == normalized_email)
    )
    result = await db.execute(stmt)
    existing_user = result.scalar_one_or_none()

    # Fetch USER role
    role_stmt = select(Role).where(Role.name == SystemRole.USER.value)
    role_result = await db.execute(role_stmt)
    user_role = role_result.scalar_one_or_none()

    if existing_user is not None:
        updated = False
        if not verify_password(cfg.FIRST_USER_PASSWORD, existing_user.password_hash):
            existing_user.password_hash = hash_password(cfg.FIRST_USER_PASSWORD)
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
        email=normalized_email,
        password_hash=hash_password(cfg.FIRST_USER_PASSWORD),
        full_name="Standard User",
        is_active=True,
        is_verified=True,
    )
    if user_role is not None:
        standard_user.roles.append(user_role)

    db.add(standard_user)
    await db.commit()
    await db.refresh(standard_user)
    logger.info("Successfully created initial user '%s'.", normalized_email)
    return standard_user


init_initial_admin = init_initial_superuser
