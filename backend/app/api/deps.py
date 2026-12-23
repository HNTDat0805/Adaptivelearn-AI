"""FastAPI dependencies for authentication, user resolution, and RBAC authorization."""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Request, status
from fastapi.security import HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.core.authorization import (
    SystemPermission,
    SystemRole,
    has_all_permissions,
    has_any_role,
    validate_permission_name,
    validate_role_name,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    AuthenticationError,
    ForbiddenError,
    InvalidTokenError,
    TokenExpiredError,
    TokenTypeMismatchError,
)
from backend.app.core.security import (
    JWTService,
    TokenType,
    ensure_token_not_revoked,
)
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.infrastructure.storage import get_storage_service
from backend.app.models.auth import Role, User
from backend.app.services.analytics_service import AnalyticsService
from backend.app.services.assessment_service import AssessmentService
from backend.app.services.classroom_service import ClassroomService
from backend.app.services.course_service import CourseService
from backend.app.services.monitoring.service import MonitoringService
from backend.app.services.teacher_service import TeacherService

# Bearer token scheme with auto_error=False for OpenAPI docs
bearer_scheme = HTTPBearer(auto_error=False)


def get_jwt_service(
    settings: Annotated[Settings, Depends(get_settings)],
) -> JWTService:
    """FastAPI dependency providing JWTService with active settings."""
    return JWTService(settings=settings)


async def get_current_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
) -> User:
    """Validate Bearer access token and load active user from database.

    Args:
        request: Raw incoming HTTP request to inspect headers.
        db: Scoped database AsyncSession.
        jwt_svc: Active JWTService configured with application settings.
        redis_svc: Active RedisService for checking token revocation blacklist.

    Returns:
        The verified, active User domain model with loaded roles and permissions.

    Raises:
        AuthenticationError: If header is missing, user not found, or user deactivated.
        InvalidTokenError: If token signature, structure, or type is invalid.
        TokenExpiredError: If token expiration has elapsed.
        TokenRevokedError: If token jti has been revoked via logout.
    """
    auth_header = request.headers.get("authorization")
    if not auth_header or not auth_header.strip():
        raise AuthenticationError(
            message="Authentication credentials were not provided",
            code="NOT_AUTHENTICATED",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    parts = auth_header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise AuthenticationError(
            message="Invalid authentication scheme; Bearer token required",
            code="INVALID_SCHEME",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token_str = parts[1].strip()
    if not token_str:
        raise InvalidTokenError(
            message="Bearer token string cannot be empty",
        )

    try:
        payload = jwt_svc.decode_token(
            token_str,
            expected_type=TokenType.ACCESS,
        )
    except TokenExpiredError:
        raise
    except TokenTypeMismatchError as exc:
        raise InvalidTokenError(
            message="Invalid token type: access token required",
        ) from exc
    except InvalidTokenError:
        raise

    try:
        user_uuid = uuid.UUID(payload.sub)
    except (ValueError, TypeError) as exc:
        raise InvalidTokenError(
            message="Invalid subject identifier in authentication token",
        ) from exc

    # Verify token has not been revoked in Redis blacklist (fail-closed on Redis outage)
    await ensure_token_not_revoked(redis_svc, payload.jti)

    # Load user with both roles and their associated permissions eagerly
    stmt = (
        select(User)
        .options(
            selectinload(User.roles).selectinload(Role.permissions),
        )
        .where(User.id == user_uuid)
    )
    user = await db.scalar(stmt)

    if user is None and payload.email and get_settings().is_vercel_serverless:
        norm_email = User.normalize_email(payload.email)
        email_stmt = (
            select(User)
            .options(
                selectinload(User.roles).selectinload(Role.permissions),
            )
            .where(User.email == norm_email)
        )
        user = await db.scalar(email_stmt)
        if user is None and get_settings().uses_vercel_sqlite_fallback:
            from backend.app.db.init_db import _cached_seed_password_hash

            role_names = payload.roles or [SystemRole.STUDENT.value]
            roles_stmt = (
                select(Role)
                .options(selectinload(Role.permissions))
                .where(Role.name.in_(role_names))
            )
            matched_roles = list((await db.scalars(roles_stmt)).all())
            user = User(
                id=user_uuid,
                email=norm_email,
                password_hash=_cached_seed_password_hash("serverless-token-sync"),
                full_name=norm_email.split("@")[0],
                is_active=True,
                is_verified=True,
            )
            for r_obj in matched_roles:
                user.roles.append(r_obj)
            db.add(user)
            await db.commit()
            user = await db.scalar(email_stmt)

    if user is None:
        raise AuthenticationError(
            message="User account associated with this token does not exist",
            code="USER_NOT_FOUND",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        raise AuthenticationError(
            message="User account is deactivated",
            code="USER_INACTIVE",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    return user


def require_roles(
    *roles: SystemRole | str,
) -> Callable[[User], User]:
    """Factory creating an authorization dependency enforcing required roles.

    Args:
        roles: One or more roles. User must possess AT LEAST ONE if multiple given.

    Returns:
        A dependency callable resolving to the authorized User.
    """
    if not roles:
        raise ValueError("At least one valid system role must be specified")
    validated_roles = tuple(validate_role_name(role) for role in roles)

    def role_dependency(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if not has_any_role(current_user, *validated_roles):
            raise ForbiddenError(
                message="User does not possess the required role for this action",
                code="FORBIDDEN_ROLE",
            )
        return current_user

    return role_dependency


def require_permissions(
    *permissions: SystemPermission | str,
) -> Callable[[User], User]:
    """Factory creating an authorization dependency enforcing permissions.

    Args:
        permissions: One or more permissions. User must possess ALL specified.

    Returns:
        A dependency callable resolving to the authorized User.
    """
    if not permissions:
        raise ValueError("At least one valid system permission must be specified")
    validated_permissions = tuple(
        validate_permission_name(permission) for permission in permissions
    )

    def permission_dependency(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if not has_all_permissions(current_user, *validated_permissions):
            raise ForbiddenError(
                message="User lacks required permissions to perform this action",
                code="FORBIDDEN_PERMISSION",
            )
        return current_user

    return permission_dependency


def require_role_and_permissions(
    roles: tuple[SystemRole | str, ...],
    permissions: tuple[SystemPermission | str, ...],
) -> Callable[[User], User]:
    """Enforce BOTH role membership (ANY of roles) and ALL specified permissions.

    Raises 403 FORBIDDEN_ROLE if the user lacks a required role, or
    403 FORBIDDEN_PERMISSION if the role's current DB permission set omits a
    required SystemPermission (enabling live permission revocation).
    """
    if not roles:
        raise ValueError("At least one valid system role must be specified")
    if not permissions:
        raise ValueError("At least one valid system permission must be specified")
    validated_roles = tuple(validate_role_name(role) for role in roles)
    validated_permissions = tuple(
        validate_permission_name(permission) for permission in permissions
    )

    def combined_dependency(
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if not has_any_role(current_user, *validated_roles):
            raise ForbiddenError(
                message="User does not possess the required role for this action",
                code="FORBIDDEN_ROLE",
            )
        if not has_all_permissions(current_user, *validated_permissions):
            raise ForbiddenError(
                message="User lacks required permissions to perform this action",
                code="FORBIDDEN_PERMISSION",
            )
        return current_user

    return combined_dependency


require_admin = require_roles(SystemRole.ADMIN)
require_teacher = require_roles(SystemRole.TEACHER, SystemRole.ADMIN)
require_student = require_roles(SystemRole.STUDENT, SystemRole.ADMIN)
require_authenticated_role = require_roles(
    SystemRole.STUDENT, SystemRole.TEACHER, SystemRole.USER, SystemRole.ADMIN
)


def get_course_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CourseService:
    """FastAPI dependency providing CourseService with active DB session and storage."""
    storage = get_storage_service(settings=settings)
    return CourseService(session=db, storage=storage, settings=settings)


def get_assessment_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AssessmentService:
    """FastAPI dependency providing AssessmentService with active DB session."""
    return AssessmentService(session=db)


def get_analytics_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AnalyticsService:
    """FastAPI dependency providing AnalyticsService with active DB session."""
    return AnalyticsService(session=db)


def get_monitoring_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
) -> MonitoringService:
    """FastAPI dependency providing MonitoringService with DB, settings, and Redis."""
    return MonitoringService(session=db, settings=settings, redis_svc=redis_svc)


def get_teacher_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> TeacherService:
    """FastAPI dependency providing TeacherService with session and settings."""
    return TeacherService(session=db, settings=settings)


def get_classroom_service(
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ClassroomService:
    """FastAPI dependency providing ClassroomService with DB session and settings."""
    return ClassroomService(session=db, settings=settings)
