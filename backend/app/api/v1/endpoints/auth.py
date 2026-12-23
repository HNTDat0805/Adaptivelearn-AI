"""Authentication HTTP endpoints: registration, login, refresh, logout, and me."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.deps import get_current_user, get_jwt_service, require_permissions
from backend.app.core.authorization import (
    STUDENT_PERMISSIONS,
    TEACHER_PERMISSIONS,
    SystemPermission,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    InvalidTokenError,
    ServiceUnavailableError,
    TokenExpiredError,
    TokenRevokedError,
    TokenTypeMismatchError,
    ValidationError,
)
from backend.app.core.rate_limit import (
    build_ip_rate_limit_dependency,
    enforce_redis_rate_limit,
    resolve_client_ip,
)
from backend.app.core.security import (
    DUMMY_PASSWORD_HASH,
    JWTService,
    TokenType,
    consume_token_jti,
    hash_password,
    needs_rehash,
    revoke_token_jti,
    verify_password,
)
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.models.assessment import Assessment, Question
from backend.app.models.auth import (
    Permission,
    Role,
    RolePermission,
    SystemRole,
    User,
)
from backend.app.models.classroom import ClassroomSession
from backend.app.models.course import Class, Course
from backend.app.models.teacher import TeacherIntervention
from backend.app.schemas.auth import (
    ActionMessageResponse,
    AuthResponse,
    ChangePasswordRequest,
    DeleteAccountRequest,
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    PasswordRecoveryRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserResponse,
)
from backend.app.services.audit_service import record_audit_event
from backend.app.services.email_service import (
    send_password_changed_email,
    send_password_reset_email,
)

router = APIRouter()

# Process-local fallback store for consumed password reset token JTIs when
# Redis is unavailable (e.g. unit tests or serverless without Redis).
_consumed_reset_jtis: dict[str, float] = {}


def _prune_consumed_reset_jtis(now_ts: float) -> None:
    """Remove expired entries from the in-memory reset JTI cache."""
    expired = [jti for jti, exp_ts in _consumed_reset_jtis.items() if exp_ts <= now_ts]
    for jti in expired:
        _consumed_reset_jtis.pop(jti, None)


async def check_user_deletion_blockers(
    db: AsyncSession,
    target_user: User,
    *,
    check_last_admin: bool = True,
) -> None:
    """Ensure deleting target_user will not orphan RESTRICT FKs or lock out admins."""
    role_names = {r.name for r in (target_user.roles or [])}
    if check_last_admin and SystemRole.ADMIN.value in role_names:
        other_active_admins = int(
            (
                await db.scalar(
                    select(func.count(func.distinct(User.id)))
                    .join(User.roles)
                    .where(
                        Role.name == SystemRole.ADMIN.value,
                        User.is_active.is_(True),
                        User.id != target_user.id,
                    )
                )
            )
            or 0
        )
        if other_active_admins == 0:
            raise ForbiddenError(
                message="Không thể xóa tài khoản quản trị viên hoạt động cuối cùng",
                code="LAST_ADMIN_DELETE_FORBIDDEN",
            )

    ownership_checks = [
        (Course, Course.creator_id),
        (Class, Class.teacher_id),
        (Question, Question.creator_id),
        (Assessment, Assessment.creator_id),
        (ClassroomSession, ClassroomSession.host_id),
        (TeacherIntervention, TeacherIntervention.teacher_id),
    ]
    for model, owner_col in ownership_checks:
        stmt = (
            select(func.count()).select_from(model).where(owner_col == target_user.id)
        )
        count = int((await db.scalar(stmt)) or 0)
        if count > 0:
            raise ConflictError(
                message=(
                    "Không thể xóa tài khoản đang sở hữu khóa học, lớp học, "
                    "câu hỏi, bài kiểm tra, phiên lớp học hoặc lịch sử can thiệp. "
                    "Vui lòng chuyển giao hoặc xóa các nội dung liên quan trước."
                ),
                code="ACCOUNT_HAS_OWNED_RESOURCES",
            )


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
    dependencies=[
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_register",
                max_requests_attr="RATE_LIMIT_REGISTER_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_REGISTER_WINDOW_SECONDS",
            )
        )
    ],
)
async def register(
    payload: RegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserResponse:
    """Register a new platform user.

    Validates inputs, normalizes email, checks uniqueness, hashes password,
    assigns USER role, and persists user record.
    """
    normalized_email = User.normalize_email(str(payload.email))

    # Check for existing email duplicate
    stmt = select(User).where(User.email == normalized_email)
    existing_user = await db.scalar(stmt)
    if existing_user is not None:
        raise ConflictError(
            message="A user with this email address already exists",
            code="USER_ALREADY_EXISTS",
        )

    # Securely hash password
    hashed = hash_password(payload.password)

    # Fetch requested self-registration role (STUDENT or TEACHER)
    requested_role_name = (
        SystemRole.TEACHER.value
        if payload.role == SystemRole.TEACHER.value
        else SystemRole.STUDENT.value
    )
    role_stmt = (
        select(Role)
        .options(selectinload(Role.permissions))
        .where(Role.name == requested_role_name)
    )
    assigned_role = await db.scalar(role_stmt)
    if assigned_role is None:
        # Fallback creation if baseline migration has not run in test environment
        is_teacher_role = requested_role_name == SystemRole.TEACHER.value
        assigned_role = Role(
            name=requested_role_name,
            description=(
                "Instructor role with course, class, assessment, and "
                "student analytics management permissions"
                if is_teacher_role
                else "Student role for learning and assessment taking"
            ),
        )
        db.add(assigned_role)
        await db.flush()
        target_perms = TEACHER_PERMISSIONS if is_teacher_role else STUDENT_PERMISSIONS
        existing_perms = {
            p.name: p
            for p in (
                await db.scalars(
                    select(Permission).where(
                        Permission.name.in_([perm.value for perm in target_perms])
                    )
                )
            ).all()
        }
        for perm_enum in target_perms:
            perm_obj = existing_perms.get(perm_enum.value)
            if perm_obj is None:
                perm_obj = Permission(
                    name=perm_enum.value,
                    description=f"Permission for {perm_enum.value}",
                )
                db.add(perm_obj)
                await db.flush()
            db.add(
                RolePermission(
                    role_id=assigned_role.id,
                    permission_id=perm_obj.id,
                )
            )
        await db.flush()

    new_user = User(
        email=normalized_email,
        password_hash=hashed,
        full_name=payload.full_name,
        is_active=True,
        is_verified=False,
    )
    new_user.roles.append(assigned_role)
    db.add(new_user)

    try:
        await db.commit()
        reloaded = await db.scalar(
            select(User)
            .options(selectinload(User.roles).selectinload(Role.permissions))
            .where(User.id == new_user.id)
        )
        if reloaded is not None:
            new_user = reloaded
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            message="A user with this email address already exists",
            code="USER_ALREADY_EXISTS",
        ) from exc

    await record_audit_event(
        db,
        actor_user_id=new_user.id,
        action="AUTH_REGISTER",
        resource_type="User",
        resource_id=str(new_user.id),
        metadata={"email": normalized_email},
    )

    return UserResponse.from_entity(new_user)


@router.post(
    "/login",
    response_model=AuthResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user and issue JWT token pair",
)
async def login(
    request: Request,
    payload: LoginRequest,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
) -> AuthResponse:
    """Authenticate credentials and issue JWT access and refresh token pair."""
    normalized_email = User.normalize_email(str(payload.email))
    client_ip = resolve_client_ip(request, settings)
    await enforce_redis_rate_limit(
        redis_svc=redis_svc,
        settings=settings,
        scope="auth_login_ip",
        identifier=f"ip:{client_ip}",
        max_requests=settings.RATE_LIMIT_LOGIN_MAX_REQUESTS,
        window_seconds=settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
        fail_closed=settings.RATE_LIMIT_FAIL_CLOSED_ON_AUTH,
    )
    await enforce_redis_rate_limit(
        redis_svc=redis_svc,
        settings=settings,
        scope="auth_login_account",
        identifier=f"ip:{client_ip}:acct:{normalized_email}",
        max_requests=settings.RATE_LIMIT_LOGIN_MAX_REQUESTS,
        window_seconds=settings.RATE_LIMIT_LOGIN_WINDOW_SECONDS,
        fail_closed=settings.RATE_LIMIT_FAIL_CLOSED_ON_AUTH,
    )

    # Query user with eager-loaded roles and permissions
    stmt = (
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.email == normalized_email)
    )
    user = await db.scalar(stmt)

    if user is None:
        # Constant-time check to mitigate timing-based account enumeration
        verify_password(payload.password, DUMMY_PASSWORD_HASH)
        await record_audit_event(
            db,
            actor_user_id=None,
            action="AUTH_LOGIN_FAILED",
            resource_type="AuthSession",
            metadata={"email": normalized_email, "reason": "unknown_user"},
        )
        raise AuthenticationError(
            message="Invalid email or password",
            code="INVALID_CREDENTIALS",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not verify_password(payload.password, user.password_hash):
        await record_audit_event(
            db,
            actor_user_id=user.id,
            action="AUTH_LOGIN_FAILED",
            resource_type="AuthSession",
            resource_id=str(user.id),
            metadata={"email": normalized_email, "reason": "invalid_password"},
        )
        raise AuthenticationError(
            message="Invalid email or password",
            code="INVALID_CREDENTIALS",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        await record_audit_event(
            db,
            actor_user_id=user.id,
            action="AUTH_LOGIN_FAILED",
            resource_type="AuthSession",
            resource_id=str(user.id),
            metadata={"email": normalized_email, "reason": "inactive"},
        )
        raise AuthenticationError(
            message="User account is deactivated",
            code="USER_INACTIVE",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Check for Argon2 parameter upgrade
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    user.last_login_at = datetime.now(UTC)
    await db.commit()

    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="AUTH_LOGIN_SUCCESS",
        resource_type="AuthSession",
        resource_id=str(user.id),
        metadata={"email": normalized_email, "client_ip": client_ip},
    )

    role_names = [role.name for role in user.roles]
    access_token = jwt_svc.create_access_token(
        subject=user.id,
        email=user.email,
        roles=role_names,
    )
    refresh_token = jwt_svc.create_refresh_token(
        subject=user.id,
        email=user.email,
        roles=role_names,
    )

    expires_in_seconds = settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60

    return AuthResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=expires_in_seconds,
        user=UserResponse.from_entity(user),
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Exchange refresh token for a newly issued access token",
    dependencies=[
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_refresh",
                max_requests_attr="RATE_LIMIT_REFRESH_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_REFRESH_WINDOW_SECONDS",
            )
        )
    ],
)
async def refresh(
    payload: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
) -> TokenResponse:
    """Validate and rotate refresh token, then issue a fresh token pair."""
    token_payload = jwt_svc.decode_token(
        payload.refresh_token,
        expected_type=TokenType.REFRESH,
    )

    try:
        user_uuid = uuid.UUID(token_payload.sub)
    except (ValueError, TypeError) as exc:
        raise InvalidTokenError(
            message="Invalid subject identifier in refresh token",
        ) from exc

    stmt = select(User).options(selectinload(User.roles)).where(User.id == user_uuid)
    user = await db.scalar(stmt)
    if user is None and token_payload.email and settings.is_vercel_serverless:
        norm_email = User.normalize_email(token_payload.email)
        email_stmt = (
            select(User)
            .options(selectinload(User.roles))
            .where(User.email == norm_email)
        )
        user = await db.scalar(email_stmt)
        if user is None and settings.uses_vercel_sqlite_fallback:
            from backend.app.db.init_db import _cached_seed_password_hash

            role_names_claim = token_payload.roles or [SystemRole.STUDENT.value]
            roles_stmt = select(Role).where(Role.name.in_(role_names_claim))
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
            message="User account not found",
            code="USER_NOT_FOUND",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        raise AuthenticationError(
            message="User account is deactivated",
            code="USER_INACTIVE",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Atomically claim the single-use refresh token jti (SET NX) before issuing
    # a rotated token pair, preventing concurrent double-spend races and failing
    # closed (503) if Redis is unavailable.
    await consume_token_jti(
        redis_svc,
        token_payload.jti,
        token_payload.exp,
        message="Refresh token has been revoked",
    )

    role_names = [role.name for role in user.roles]
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="AUTH_REFRESH",
        resource_type="AuthSession",
        resource_id=str(user.id),
    )
    new_access_token = jwt_svc.create_access_token(
        subject=user.id,
        email=user.email,
        roles=role_names,
    )
    new_refresh_token = jwt_svc.create_refresh_token(
        subject=user.id,
        email=user.email,
        roles=role_names,
    )
    expires_in_seconds = settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        expires_in=expires_in_seconds,
    )


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Logout user session and revoke active tokens",
    dependencies=[
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_logout",
                max_requests_attr="RATE_LIMIT_AUTH_LOGOUT_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_AUTH_LOGOUT_WINDOW_SECONDS",
            )
        )
    ],
)
async def logout(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
    payload: Annotated[LogoutRequest | None, Body()] = None,
) -> LogoutResponse:
    """Revoke caller tokens in Redis with bounded TTL matching expiration."""
    actor_uid: uuid.UUID | None = None
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.strip():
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
            token_payload = jwt_svc.decode_token(token_str)
            try:
                actor_uid = uuid.UUID(token_payload.sub)
            except (ValueError, TypeError):
                actor_uid = None
            await revoke_token_jti(
                redis_svc,
                token_payload.jti,
                token_payload.exp,
            )
        except TokenExpiredError:
            # Expired tokens are already invalid; preserve idempotent logout
            pass

    if payload is not None and payload.refresh_token:
        try:
            refresh_payload = jwt_svc.decode_token(
                payload.refresh_token,
                expected_type=TokenType.REFRESH,
            )
            await revoke_token_jti(
                redis_svc,
                refresh_payload.jti,
                refresh_payload.exp,
            )
        except TokenExpiredError:
            pass
        except TokenTypeMismatchError as exc:
            raise InvalidTokenError(
                message="Invalid token type in logout payload: refresh token required",
            ) from exc

    await record_audit_event(
        db,
        actor_user_id=actor_uid,
        action="AUTH_LOGOUT",
        resource_type="AuthSession",
        resource_id=str(actor_uid) if actor_uid else None,
    )

    return LogoutResponse(message="Successfully logged out")


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user profile",
    dependencies=[Depends(require_permissions(SystemPermission.PROFILE_READ))],
)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """Return the profile and role assignments of the currently authenticated user."""
    return UserResponse.from_entity(current_user)


@router.patch(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated user profile",
    dependencies=[
        Depends(require_permissions(SystemPermission.PROFILE_UPDATE)),
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_profile_update",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def update_me(
    payload: UpdateProfileRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
) -> UserResponse:
    """Allow an authenticated user to update their own display name or email."""
    changed_fields: list[str] = []

    if "full_name" in payload.model_fields_set:
        clean_name = payload.full_name.strip() if payload.full_name else None
        current_user.full_name = clean_name or None
        changed_fields.append("full_name")

    if payload.email is not None:
        normalized_email = User.normalize_email(str(payload.email))
        if normalized_email != current_user.email:
            existing = await db.scalar(
                select(User).where(
                    User.email == normalized_email,
                    User.id != current_user.id,
                )
            )
            if existing is not None:
                raise ConflictError(
                    message="Email này đã được sử dụng bởi một tài khoản khác",
                    code="USER_ALREADY_EXISTS",
                )
            current_user.email = normalized_email
            changed_fields.append("email")

    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise ConflictError(
            message="Email này đã được sử dụng bởi một tài khoản khác",
            code="USER_ALREADY_EXISTS",
        ) from exc

    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="AUTH_PROFILE_UPDATED",
        resource_type="User",
        resource_id=str(current_user.id),
        metadata={"changed_fields": changed_fields},
    )

    reloaded = await db.scalar(
        select(User)
        .options(selectinload(User.roles).selectinload(Role.permissions))
        .where(User.id == current_user.id)
    )
    return UserResponse.from_entity(reloaded or current_user)


@router.post(
    "/change-password",
    response_model=ActionMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Change authenticated user's password",
    dependencies=[
        Depends(require_permissions(SystemPermission.PROFILE_UPDATE)),
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_change_password",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def change_password(
    payload: ChangePasswordRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ActionMessageResponse:
    """Verify current password and update the user's Argon2id password hash."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise AuthenticationError(
            message="Mật khẩu hiện tại không chính xác",
            code="INVALID_CURRENT_PASSWORD",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if payload.new_password == payload.current_password:
        raise ValidationError(
            message="Mật khẩu mới phải khác mật khẩu hiện tại",
        )

    current_user.password_hash = hash_password(payload.new_password)
    await db.commit()
    await send_password_changed_email(
        to_email=current_user.email,
        settings=settings,
    )
    await record_audit_event(
        db,
        actor_user_id=current_user.id,
        action="AUTH_PASSWORD_CHANGED",
        resource_type="User",
        resource_id=str(current_user.id),
    )
    return ActionMessageResponse(message="Đổi mật khẩu thành công")


@router.delete(
    "/me",
    response_model=ActionMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete authenticated user's own account",
    dependencies=[
        Depends(require_permissions(SystemPermission.PROFILE_UPDATE)),
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_delete_account",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        ),
    ],
)
async def delete_me(
    request: Request,
    payload: Annotated[DeleteAccountRequest, Body(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
) -> ActionMessageResponse:
    """Permanently delete the caller's own account after password confirmation."""
    if not verify_password(payload.password, current_user.password_hash):
        raise AuthenticationError(
            message="Mật khẩu xác nhận không chính xác",
            code="INVALID_CURRENT_PASSWORD",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    await check_user_deletion_blockers(db, current_user, check_last_admin=True)

    deleted_id = current_user.id
    auth_header = request.headers.get("authorization")
    if auth_header and auth_header.strip().lower().startswith("bearer "):
        token_str = auth_header.strip().split(" ", 1)[1].strip()
        if token_str:
            try:
                token_payload = jwt_svc.decode_token(token_str)
                await revoke_token_jti(
                    redis_svc,
                    token_payload.jti,
                    token_payload.exp,
                )
            except Exception:
                pass

    await db.delete(current_user)
    await db.commit()
    await record_audit_event(
        db,
        actor_user_id=None,
        action="AUTH_ACCOUNT_DELETED",
        resource_type="User",
        resource_id=str(deleted_id),
    )
    return ActionMessageResponse(message="Tài khoản đã được xóa vĩnh viễn")


@router.post(
    "/password-recovery",
    response_model=ActionMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Request a password reset link by email",
    dependencies=[
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_password_recovery",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        )
    ],
)
async def request_password_recovery(
    payload: PasswordRecoveryRequest,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ActionMessageResponse:
    """Issue a password reset token and attempt SMTP delivery (non-enumerating)."""
    normalized_email = User.normalize_email(str(payload.email))
    user = await db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(User.email == normalized_email, User.is_active.is_(True))
    )
    if user is not None:
        role_names = [role.name for role in user.roles] if user.roles else []
        reset_token = jwt_svc.create_password_reset_token(
            subject=user.id,
            email=user.email,
            roles=role_names,
        )
        base_url = settings.FRONTEND_BASE_URL.rstrip("/")
        reset_url = f"{base_url}/reset-password?token={reset_token}"
        email_sent = await send_password_reset_email(
            to_email=user.email,
            reset_url=reset_url,
            settings=settings,
        )
        await record_audit_event(
            db,
            actor_user_id=user.id,
            action="AUTH_PASSWORD_RECOVERY_REQUESTED",
            resource_type="User",
            resource_id=str(user.id),
            metadata={"email_sent": email_sent},
        )

    return ActionMessageResponse(
        message=(
            "Nếu email tồn tại trong hệ thống, liên kết đặt lại mật khẩu đã được "
            "gửi tới hộp thư của bạn."
        )
    )


@router.post(
    "/reset-password",
    response_model=ActionMessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Reset password using a single-use password reset token",
    dependencies=[
        Depends(
            build_ip_rate_limit_dependency(
                scope="auth_reset_password",
                max_requests_attr="RATE_LIMIT_SENSITIVE_MAX_REQUESTS",
                window_seconds_attr="RATE_LIMIT_SENSITIVE_WINDOW_SECONDS",
                fail_closed=False,
            )
        )
    ],
)
async def reset_password(
    payload: ResetPasswordRequest,
    db: Annotated[AsyncSession, Depends(get_db_session)],
    jwt_svc: Annotated[JWTService, Depends(get_jwt_service)],
    redis_svc: Annotated[RedisService, Depends(get_redis_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ActionMessageResponse:
    """Validate single-use reset token and update the account password."""
    try:
        token_payload = jwt_svc.decode_token(
            payload.token,
            expected_type=TokenType.PASSWORD_RESET,
        )
    except TokenExpiredError as exc:
        raise TokenExpiredError(message="Liên kết đặt lại mật khẩu đã hết hạn") from exc
    except (TokenTypeMismatchError, InvalidTokenError) as exc:
        raise InvalidTokenError(
            message="Liên kết đặt lại mật khẩu không hợp lệ"
        ) from exc

    now_ts = datetime.now(UTC).timestamp()
    _prune_consumed_reset_jtis(now_ts)
    if token_payload.jti in _consumed_reset_jtis:
        raise InvalidTokenError(message="Liên kết đặt lại mật khẩu đã được sử dụng")

    try:
        await consume_token_jti(
            redis_svc,
            token_payload.jti,
            token_payload.exp,
            message="Liên kết đặt lại mật khẩu đã được sử dụng",
        )
    except TokenRevokedError as exc:
        raise InvalidTokenError(
            message="Liên kết đặt lại mật khẩu đã được sử dụng"
        ) from exc
    except ServiceUnavailableError:
        # Fallback to process-local JTI tracking when Redis is unavailable
        pass

    try:
        user_uuid = uuid.UUID(token_payload.sub)
    except (ValueError, TypeError) as exc:
        raise InvalidTokenError(
            message="Liên kết đặt lại mật khẩu không hợp lệ"
        ) from exc

    user = await db.scalar(
        select(User).where(User.id == user_uuid, User.is_active.is_(True))
    )
    if user is None:
        raise InvalidTokenError(
            message="Tài khoản không tồn tại hoặc đã bị vô hiệu hóa"
        )

    _consumed_reset_jtis[token_payload.jti] = token_payload.exp.timestamp()
    user.password_hash = hash_password(payload.new_password)
    await db.commit()
    await send_password_changed_email(
        to_email=user.email,
        settings=settings,
    )
    await record_audit_event(
        db,
        actor_user_id=user.id,
        action="AUTH_PASSWORD_RESET",
        resource_type="User",
        resource_id=str(user.id),
    )
    return ActionMessageResponse(
        message="Đặt lại mật khẩu thành công. Bạn có thể đăng nhập bằng mật khẩu mới."
    )
