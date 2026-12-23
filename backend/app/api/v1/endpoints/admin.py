"""Administrative API endpoints for user governance, roles, and AI policy."""

import math
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.deps import get_current_user, require_role_and_permissions
from backend.app.api.v1.endpoints.auth import check_user_deletion_blockers
from backend.app.core.authorization import (
    ADMIN_PERMISSIONS,
    ALLOWED_SYSTEM_ROLES,
    DEFAULT_USER_PERMISSIONS,
    STUDENT_PERMISSIONS,
    TEACHER_PERMISSIONS,
    SystemPermission,
    SystemRole,
    is_valid_role,
    normalize_role_name,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.app.core.rate_limit import build_ip_rate_limit_dependency
from backend.app.core.security import hash_password
from backend.app.db.session import get_db_session
from backend.app.models.auth import Permission, Role, RolePermission, User
from backend.app.schemas.admin import (
    AdminAiPolicyConfigResponse,
    AdminAuditLogItem,
    AdminAuditLogsListResponse,
    AdminRetentionPurgeResponse,
    AdminRoleItem,
    AdminRolePermissionsUpdateRequest,
    AdminRolesListResponse,
    AdminUserCreateRequest,
    AdminUserItem,
    AdminUserListResponse,
    AdminUserUpdateRequest,
)
from backend.app.services import audit_service

router = APIRouter()


require_admin_user_read = require_role_and_permissions(
    (SystemRole.ADMIN,), (SystemPermission.USER_READ,)
)
require_admin_user_manage = require_role_and_permissions(
    (SystemRole.ADMIN,), (SystemPermission.USER_MANAGE,)
)
require_admin_system = require_role_and_permissions(
    (SystemRole.ADMIN,), (SystemPermission.SYSTEM_ADMIN,)
)


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List platform users with search, role filtering, and pagination",
    dependencies=[Depends(require_admin_user_read)],
)
async def list_admin_users(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    page: int = Query(default=1, ge=1, description="1-indexed page number"),
    page_size: int = Query(
        default=20, ge=1, le=100, description="Maximum items per page"
    ),
    search: str | None = Query(
        default=None, description="Case-insensitive filter on email or full_name"
    ),
    role: str | None = Query(
        default=None,
        description="Optional system role filter (STUDENT, TEACHER, ADMIN, USER)",
    ),
) -> AdminUserListResponse:
    """Return paginated directory of registered platform accounts for administrators."""
    stmt = select(User).options(selectinload(User.roles).selectinload(Role.permissions))

    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                User.email.ilike(term),
                User.full_name.ilike(term),
            )
        )

    if role and role.strip() and role.strip().upper() != "ALL":
        normalized_role = normalize_role_name(role)
        if not is_valid_role(normalized_role):
            raise ValidationError(
                message=(
                    f"Invalid role filter '{role}'. "
                    "Allowed roles: STUDENT, TEACHER, ADMIN (or legacy USER)."
                ),
            )
        stmt = stmt.join(User.roles).where(Role.name == normalized_role).distinct()

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int((await db.scalar(count_stmt)) or 0)

    offset = (page - 1) * page_size
    users = list(
        (
            await db.scalars(
                stmt.order_by(User.created_at.desc(), User.email.asc())
                .offset(offset)
                .limit(page_size)
            )
        ).all()
    )

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    return AdminUserListResponse(
        items=[AdminUserItem.from_entity(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def _resolve_or_create_role(db: AsyncSession, role_name: str) -> Role:
    """Fetch a system Role with permissions, creating it with defaults if missing."""
    r_obj = await db.scalar(
        select(Role)
        .options(selectinload(Role.permissions))
        .where(Role.name == role_name)
    )
    if r_obj is not None:
        return r_obj

    r_obj = Role(name=role_name, description=f"System role {role_name}")
    db.add(r_obj)
    await db.flush()

    if role_name == SystemRole.ADMIN.value:
        default_perms = ADMIN_PERMISSIONS
    elif role_name == SystemRole.TEACHER.value:
        default_perms = TEACHER_PERMISSIONS
    elif role_name == SystemRole.USER.value:
        default_perms = DEFAULT_USER_PERMISSIONS
    else:
        default_perms = STUDENT_PERMISSIONS

    existing_perms = {
        p.name: p
        for p in (
            await db.scalars(
                select(Permission).where(
                    Permission.name.in_([perm.value for perm in default_perms])
                )
            )
        ).all()
    }
    for perm_enum in default_perms:
        p_obj = existing_perms.get(perm_enum.value)
        if p_obj is None:
            p_obj = Permission(
                name=perm_enum.value,
                description=f"Permission for {perm_enum.value}",
            )
            db.add(p_obj)
            await db.flush()
        db.add(RolePermission(role_id=r_obj.id, permission_id=p_obj.id))
    await db.flush()
    reloaded = await db.scalar(
        select(Role).options(selectinload(Role.permissions)).where(Role.id == r_obj.id)
    )
    return reloaded or r_obj


@router.post(
    "/users",
    response_model=AdminUserItem,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user account as administrator",
    dependencies=[
        Depends(require_admin_user_manage),
        Depends(
            build_ip_rate_limit_dependency(
                scope="admin_user_create",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def create_admin_user(
    payload: AdminUserCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminUserItem:
    """Allow an administrator to provision a new user account directly."""
    normalized_email = User.normalize_email(str(payload.email))
    existing = await db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise ConflictError(
            message="Email này đã được sử dụng bởi một tài khoản khác",
            code="USER_ALREADY_EXISTS",
        )

    role_objs = [await _resolve_or_create_role(db, r_name) for r_name in payload.roles]
    new_user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip() if payload.full_name else None,
        is_active=payload.is_active,
        is_verified=True,
    )
    new_user.roles = role_objs
    db.add(new_user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            message="Email này đã được sử dụng bởi một tài khoản khác",
            code="USER_ALREADY_EXISTS",
        ) from exc

    await audit_service.record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ADMIN_USER_CREATED",
        resource_type="User",
        resource_id=str(new_user.id),
        metadata={"roles": payload.roles, "is_active": payload.is_active},
    )
    reloaded = await db.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == new_user.id)
    )
    return AdminUserItem.from_entity(reloaded or new_user)


@router.patch(
    "/users/{user_id}",
    response_model=AdminUserItem,
    status_code=status.HTTP_200_OK,
    summary="Update a user's profile, password, assigned roles, or active status",
    dependencies=[
        Depends(require_admin_user_manage),
        Depends(
            build_ip_rate_limit_dependency(
                scope="admin_user_update",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def update_admin_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminUserItem:
    """Allow an administrator to update user profile, password, roles, or status."""
    stmt = (
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == user_id)
    )
    target_user = await db.scalar(stmt)
    if target_user is None:
        raise NotFoundError(message="Target user account not found")

    # Prevent self-lockout
    if target_user.id == current_user.id:
        if payload.is_active is False:
            raise ForbiddenError(
                message="Administrators cannot deactivate their own active account",
                code="SELF_DEACTIVATION_FORBIDDEN",
            )
        if payload.roles is not None and SystemRole.ADMIN.value not in payload.roles:
            raise ForbiddenError(
                message="Administrators cannot remove their own ADMIN role",
                code="SELF_DEMOTION_FORBIDDEN",
            )

    if "full_name" in payload.model_fields_set:
        target_user.full_name = (
            payload.full_name.strip() or None if payload.full_name is not None else None
        )

    if payload.email is not None:
        normalized_email = User.normalize_email(str(payload.email))
        if normalized_email != target_user.email:
            duplicate = await db.scalar(
                select(User).where(
                    User.email == normalized_email,
                    User.id != target_user.id,
                )
            )
            if duplicate is not None:
                raise ConflictError(
                    message="Email này đã được sử dụng bởi một tài khoản khác",
                    code="USER_ALREADY_EXISTS",
                )
            target_user.email = normalized_email

    if payload.new_password is not None:
        target_user.password_hash = hash_password(payload.new_password)

    if payload.roles is not None:
        target_user.roles = [
            await _resolve_or_create_role(db, r_name) for r_name in payload.roles
        ]

    if payload.is_active is not None:
        target_user.is_active = payload.is_active

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            message="Email này đã được sử dụng bởi một tài khoản khác",
            code="USER_ALREADY_EXISTS",
        ) from exc

    await audit_service.record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ADMIN_USER_UPDATED",
        resource_type="User",
        resource_id=str(target_user.id),
        metadata={
            "roles": payload.roles,
            "is_active": payload.is_active,
            "full_name_updated": "full_name" in payload.model_fields_set,
            "email_updated": payload.email is not None,
            "password_reset": payload.new_password is not None,
        },
    )
    reloaded = await db.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == target_user.id)
    )
    return AdminUserItem.from_entity(reloaded or target_user)


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Permanently delete a user account",
    dependencies=[
        Depends(require_admin_user_manage),
        Depends(
            build_ip_rate_limit_dependency(
                scope="admin_user_delete",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def delete_admin_user(
    user_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> None:
    """Allow an administrator to permanently remove a non-owning user account."""
    if user_id == current_user.id:
        raise ForbiddenError(
            message="Administrators cannot delete their own active account",
            code="SELF_DELETION_FORBIDDEN",
        )

    stmt = select(User).options(selectinload(User.roles)).where(User.id == user_id)
    target_user = await db.scalar(stmt)
    if target_user is None:
        raise NotFoundError(message="Target user account not found")

    try:
        await check_user_deletion_blockers(db, target_user, check_last_admin=True)
    except ConflictError as exc:
        raise ConflictError(
            message=exc.message,
            code="USER_HAS_OWNED_RESOURCES",
        ) from exc

    deleted_id = str(target_user.id)
    await db.delete(target_user)
    await db.commit()
    await audit_service.record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ADMIN_USER_DELETED",
        resource_type="User",
        resource_id=deleted_id,
    )


@router.get(
    "/roles",
    response_model=AdminRolesListResponse,
    status_code=status.HTTP_200_OK,
    summary="List system roles and their permission mappings",
    dependencies=[Depends(require_admin_system)],
)
async def list_admin_roles(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminRolesListResponse:
    """Return all active system roles with assigned permissions."""
    roles = list(
        (
            await db.scalars(
                select(Role)
                .options(selectinload(Role.permissions))
                .where(Role.name.in_(sorted(ALLOWED_SYSTEM_ROLES)))
                .order_by(Role.name.asc())
            )
        ).all()
    )
    return AdminRolesListResponse(
        roles=[AdminRoleItem.from_entity(r) for r in roles],
        available_permissions=sorted([p.value for p in SystemPermission]),
    )


@router.put(
    "/roles/{role_name}/permissions",
    response_model=AdminRoleItem,
    status_code=status.HTTP_200_OK,
    summary="Update backend permissions assigned to a system role",
    dependencies=[
        Depends(require_admin_system),
        Depends(
            build_ip_rate_limit_dependency(
                scope="admin_role_permissions_update",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def update_admin_role_permissions(
    role_name: str,
    payload: AdminRolePermissionsUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> AdminRoleItem:
    """Update the set of permissions granted to a system role."""
    normalized_name = normalize_role_name(role_name)
    if not is_valid_role(normalized_name):
        raise ValidationError(
            message="Allowed roles: STUDENT, TEACHER, ADMIN (or legacy USER)",
        )

    if normalized_name == SystemRole.ADMIN.value:
        required_admin_perms = (
            SystemPermission.SYSTEM_ADMIN.value,
            SystemPermission.USER_READ.value,
            SystemPermission.USER_MANAGE.value,
        )
        missing_admin_perms = [
            p for p in required_admin_perms if p not in payload.permissions
        ]
        if missing_admin_perms:
            raise ForbiddenError(
                message=(
                    "The ADMIN role must retain critical governance permissions: "
                    + ", ".join(missing_admin_perms)
                ),
                code="ADMIN_PERMISSION_LOCKOUT_FORBIDDEN",
            )

    role = await db.scalar(
        select(Role)
        .options(selectinload(Role.permissions))
        .where(Role.name == normalized_name)
    )
    if role is None:
        raise NotFoundError(
            message=f"Role '{normalized_name}' not found",
        )

    perm_objs: list[Permission] = []
    for perm_name in payload.permissions:
        p_obj = await db.scalar(select(Permission).where(Permission.name == perm_name))
        if p_obj is None:
            p_obj = Permission(
                name=perm_name, description=f"Permission for {perm_name}"
            )
            db.add(p_obj)
            await db.flush()
        perm_objs.append(p_obj)

    role.permissions = perm_objs
    await db.commit()
    await audit_service.record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="ADMIN_ROLE_PERMISSIONS_UPDATED",
        resource_type="Role",
        resource_id=normalized_name,
        metadata={"permissions": payload.permissions},
    )

    reloaded = await db.scalar(
        select(Role).options(selectinload(Role.permissions)).where(Role.id == role.id)
    )
    return AdminRoleItem.from_entity(reloaded or role)


@router.get(
    "/ai/config",
    response_model=AdminAiPolicyConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect active startup-configured AI attention monitoring policies",
    dependencies=[Depends(require_admin_system)],
)
async def get_admin_ai_config(
    _current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminAiPolicyConfigResponse:
    """Return read-only active AI attention monitoring policy thresholds."""
    engine_mode = (
        f"MediaPipe + Gemini Attention Monitoring ({settings.GEMINI_MODEL})"
        if settings.is_gemini_monitoring_enabled
        else "MediaPipe Observational Attention Monitoring"
    )
    return AdminAiPolicyConfigResponse(
        mutable_at_runtime=False,
        engine_mode=engine_mode,
        gemini_enabled=settings.GEMINI_ENABLED,
        gemini_model=settings.GEMINI_MODEL,
        gemini_analysis_enabled=settings.is_gemini_monitoring_enabled,
        gemini_request_timeout_seconds=settings.gemini_request_timeout_resolved,
        gemini_analysis_interval_seconds=settings.GEMINI_ANALYSIS_INTERVAL,
        gemini_max_input_size_bytes=settings.GEMINI_MAX_INPUT_SIZE,
        mediapipe_enabled=settings.MONITORING_MEDIAPIPE_ENABLED,
        mediapipe_processing_fps=settings.MONITORING_MEDIAPIPE_FPS,
        monitoring_retention_days=settings.MONITORING_RETENTION_DAYS,
        monitoring_telemetry_throttle_seconds=settings.MONITORING_TELEMETRY_THROTTLE_SECONDS,
        monitoring_face_absence_threshold_seconds=settings.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS,
        monitoring_attention_diverted_threshold_seconds=settings.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS,
        observational_only_invariant=True,
    )


@router.get(
    "/audit-logs",
    response_model=AdminAuditLogsListResponse,
    status_code=status.HTTP_200_OK,
    summary="List sanitized platform audit logs",
    dependencies=[Depends(require_admin_system)],
)
async def list_admin_audit_logs(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    actor_user_id: uuid.UUID | None = Query(default=None),
    action: str | None = Query(default=None, max_length=64),
    resource_type: str | None = Query(default=None, max_length=64),
    since: datetime | None = Query(default=None),
) -> AdminAuditLogsListResponse:
    """Return newest-first paginated audit log entries for system governance."""
    rows, total = await audit_service.list_audit_logs(
        db,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        since=since,
        page=page,
        page_size=page_size,
    )
    return AdminAuditLogsListResponse(
        items=[
            AdminAuditLogItem(
                id=entry.id,
                actor_user_id=entry.actor_user_id,
                actor_email=actor_email,
                session_id=entry.session_id,
                action=entry.action,
                resource_type=entry.resource_type,
                resource_id=entry.resource_id,
                audit_metadata=entry.audit_metadata,
                created_at=entry.created_at,
            )
            for entry, actor_email in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/retention/purge",
    response_model=AdminRetentionPurgeResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute DATA_RETENTION_* policy cleanup",
    dependencies=[
        Depends(require_admin_system),
        Depends(
            build_ip_rate_limit_dependency(
                scope="admin_retention_purge",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def run_admin_retention_purge(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminRetentionPurgeResponse:
    """Purge expired historical logs/attempts/dropped records per retention settings."""
    summary = await audit_service.execute_data_retention_purge(
        db,
        settings,
        actor_user_id=current_user.id,
    )
    return AdminRetentionPurgeResponse(**summary)
