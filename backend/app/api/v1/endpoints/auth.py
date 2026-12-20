"""Authentication HTTP endpoints: registration, login, refresh, logout, and me."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.deps import get_current_user, get_jwt_service
from backend.app.core.authorization import STUDENT_PERMISSIONS, TEACHER_PERMISSIONS
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    AuthenticationError,
    ConflictError,
    InvalidTokenError,
    TokenExpiredError,
    TokenTypeMismatchError,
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
    hash_password_async,
    needs_rehash_async,
    revoke_token_jti,
    verify_password_async,
)
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.models.auth import (
    Permission,
    Role,
    RolePermission,
    SystemRole,
    User,
)
from backend.app.schemas.auth import (
    AuthResponse,
    LoginRequest,
    LogoutRequest,
    LogoutResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from backend.app.services.audit_service import record_audit_event

router = APIRouter()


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

    # Securely hash password off the event loop
    hashed = await hash_password_async(payload.password)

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
        await verify_password_async(payload.password, DUMMY_PASSWORD_HASH)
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

    if not await verify_password_async(payload.password, user.password_hash):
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
    if await needs_rehash_async(user.password_hash):
        user.password_hash = await hash_password_async(payload.password)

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
)
async def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    """Return the profile and role assignments of the currently authenticated user."""
    return UserResponse.from_entity(current_user)
