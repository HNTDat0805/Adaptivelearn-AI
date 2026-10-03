"""Database initialization utilities and initial superuser bootstrap."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger
from backend.app.core.security import hash_password
from backend.app.models.auth import Role, SystemRole, User

logger = get_logger(__name__)


async def init_initial_superuser(
    db: AsyncSession,
    settings: Settings | None = None,
) -> User | None:
    """Bootstrap initial administrator account if configured in environment (.env).

    If FIRST_SUPERUSER or FIRST_SUPERUSER_PASSWORD is not provided, this is a no-op.
    If the superuser already exists, returns the existing record.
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
    if existing_user is not None:
        logger.info(
            "Initial superuser '%s' already exists in database.", normalized_email
        )
        return existing_user

    # Fetch ADMIN role
    role_stmt = select(Role).where(Role.name == SystemRole.ADMIN.value)
    role_result = await db.execute(role_stmt)
    admin_role = role_result.scalar_one_or_none()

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
