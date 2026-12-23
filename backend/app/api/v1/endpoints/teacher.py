"""Teacher Intelligence API endpoints.

Provides class dashboards, student status rosters, diagnostic student details,
class-level learning analytics, real-time alert triage, teacher intervention audits,
and authorized WebSocket feeds.
"""

from __future__ import annotations

import inspect
import json
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.deps import (
    get_current_user,
    get_jwt_service,
    get_teacher_service,
    require_role_and_permissions,
)
from backend.app.core.authorization import (
    SystemPermission,
    SystemRole,
    has_permission,
    is_admin,
    is_teacher,
)
from backend.app.core.config import get_settings
from backend.app.core.errors import ForbiddenError, NotFoundError
from backend.app.core.security import (
    JWTService,
    TokenType,
    ensure_token_not_revoked,
)
from backend.app.db.blob_sync import (
    is_vercel_blob_sync_enabled,
    maybe_refresh_sqlite_from_vercel_blob,
)
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.models.auth import Role, User
from backend.app.schemas.teacher import (
    AlertAcknowledgeRequest,
    AlertResolveRequest,
    ClassAnalyticsResponse,
    ClassMonitoringSessionItem,
    LiveSessionMonitoringItem,
    StudentStatusListResponse,
    TeacherAlertResponse,
    TeacherAlertsListResponse,
    TeacherClassItem,
    TeacherDashboardSummary,
    TeacherInterventionCreate,
    TeacherInterventionResponse,
    TeacherStudentDetailResponse,
)
from backend.app.services.teacher_realtime import teacher_realtime_manager
from backend.app.services.teacher_service import TeacherService

logger = logging.getLogger(__name__)

router = APIRouter()

require_teacher_student_read = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.STUDENT_READ,)
)
require_teacher_analytics_read = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ANALYTICS_READ,)
)


@router.get(
    "/classes",
    response_model=list[TeacherClassItem],
    status_code=status.HTTP_200_OK,
    summary="List classes accessible to the teacher",
    dependencies=[Depends(require_teacher_student_read)],
)
async def list_teacher_classes(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> list[TeacherClassItem]:
    """Retrieve cohorts assigned to teacher, or all active for admins."""
    return await service.get_teacher_classes(user=current_user)


@router.get(
    "/classes/{class_id}/dashboard",
    response_model=TeacherDashboardSummary,
    status_code=status.HTTP_200_OK,
    summary="Get teacher class overview dashboard metrics",
    dependencies=[Depends(require_teacher_analytics_read)],
)
async def get_class_dashboard(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> TeacherDashboardSummary:
    """Fetch class KPIs: counts, average scores, alerts, and live sessions."""
    return await service.get_class_dashboard(
        user=current_user,
        class_id=class_id,
    )


@router.get(
    "/classes/{class_id}/students",
    response_model=StudentStatusListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get paginated student roster with intelligence signals",
    dependencies=[Depends(require_teacher_student_read)],
)
async def get_class_students(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
    page: int = Query(default=1, ge=1, description="Page index"),
    page_size: int = Query(default=20, ge=1, le=100, description="Items per page"),
    search: str | None = Query(default=None, description="Search by name or email"),
) -> StudentStatusListResponse:
    """Fetch paginated student list with progress, mastery, and risk status."""
    return await service.get_students_overview(
        user=current_user,
        class_id=class_id,
        page=page,
        page_size=page_size,
        search=search,
    )


@router.get(
    "/classes/{class_id}/students/{student_id}",
    response_model=TeacherStudentDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get comprehensive diagnostic details for a specific student",
    dependencies=[Depends(require_teacher_student_read)],
)
async def get_student_detail(
    class_id: uuid.UUID,
    student_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> TeacherStudentDetailResponse:
    """Fetch student detail including attempt history, topics, and alerts."""
    return await service.get_student_detail(
        user=current_user,
        class_id=class_id,
        student_id=student_id,
    )


@router.get(
    "/classes/{class_id}/analytics",
    response_model=ClassAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated class-level analytics",
    dependencies=[Depends(require_teacher_analytics_read)],
)
async def get_class_analytics(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> ClassAnalyticsResponse:
    """Compute aggregated performance distributions, mastery, and engagement."""
    return await service.get_class_analytics(
        user=current_user,
        class_id=class_id,
    )


@router.get(
    "/classes/{class_id}/live",
    response_model=list[LiveSessionMonitoringItem],
    status_code=status.HTTP_200_OK,
    summary="Get live exam monitoring telemetry for the class",
    dependencies=[Depends(require_teacher_student_read)],
)
async def get_live_monitoring(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> list[LiveSessionMonitoringItem]:
    """Retrieve active exam sessions with observational telemetry indicators."""
    return await service.get_live_monitoring(
        user=current_user,
        class_id=class_id,
    )


@router.get(
    "/classes/{class_id}/monitoring-sessions",
    response_model=list[ClassMonitoringSessionItem],
    status_code=status.HTTP_200_OK,
    summary="List live and historical monitoring sessions for a class",
    dependencies=[Depends(require_teacher_student_read)],
)
async def list_class_monitoring_sessions(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
    limit: int = Query(default=50, ge=1, le=200),
) -> list[ClassMonitoringSessionItem]:
    """List monitoring sessions with aggregated metrics and Gemini summaries."""
    return await service.get_class_monitoring_sessions(
        user=current_user,
        class_id=class_id,
        limit=limit,
    )


@router.get(
    "/alerts",
    response_model=TeacherAlertsListResponse,
    status_code=status.HTTP_200_OK,
    summary="List teacher alerts with optional status/severity filters",
    dependencies=[Depends(require_teacher_student_read)],
)
async def list_alerts(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
    class_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> TeacherAlertsListResponse:
    """List operational alerts scoped to the requesting teacher's classes."""
    return await service.list_alerts(
        user=current_user,
        class_id=class_id,
        status=status_filter,
        severity=severity,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/classes/{class_id}/alerts/evaluate",
    response_model=list[TeacherAlertResponse],
    status_code=status.HTTP_200_OK,
    summary="Trigger rule-based alert evaluation and deduplication",
    dependencies=[Depends(require_teacher_student_read)],
)
async def evaluate_class_alerts(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> list[TeacherAlertResponse]:
    """Scan class telemetry for inactivity, struggle, or monitoring signals."""
    return await service.evaluate_and_generate_alerts(
        user=current_user,
        class_id=class_id,
    )


@router.post(
    "/alerts/{alert_id}/acknowledge",
    response_model=TeacherAlertResponse,
    status_code=status.HTTP_200_OK,
    summary="Acknowledge an active alert",
    dependencies=[Depends(require_teacher_student_read)],
)
async def acknowledge_alert(
    alert_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
    payload: AlertAcknowledgeRequest | None = None,
) -> TeacherAlertResponse:
    """Mark an alert as acknowledged by the teacher."""
    notes = payload.notes if payload else None
    return await service.acknowledge_alert(
        user=current_user,
        alert_id=alert_id,
        notes=notes,
    )


@router.post(
    "/alerts/{alert_id}/resolve",
    response_model=TeacherAlertResponse,
    status_code=status.HTTP_200_OK,
    summary="Resolve an alert with resolution notes",
    dependencies=[Depends(require_teacher_student_read)],
)
async def resolve_alert(
    alert_id: uuid.UUID,
    payload: AlertResolveRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> TeacherAlertResponse:
    """Mark an alert as resolved and document audit resolution notes."""
    return await service.resolve_alert(
        user=current_user,
        alert_id=alert_id,
        resolution_notes=payload.resolution_notes,
    )


@router.post(
    "/interventions",
    response_model=TeacherInterventionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Record a teacher pedagogical intervention",
    dependencies=[Depends(require_teacher_student_read)],
)
async def create_intervention(
    payload: TeacherInterventionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
) -> TeacherInterventionResponse:
    """Record a structured teacher intervention (remediation, contact)."""
    return await service.create_intervention(
        user=current_user,
        payload=payload,
    )


@router.get(
    "/classes/{class_id}/interventions",
    response_model=list[TeacherInterventionResponse],
    status_code=status.HTTP_200_OK,
    summary="List intervention audit history for a class or student",
    dependencies=[Depends(require_teacher_student_read)],
)
async def list_interventions(
    class_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[TeacherService, Depends(get_teacher_service)],
    student_id: uuid.UUID | None = Query(default=None),
) -> list[TeacherInterventionResponse]:
    """Retrieve historical teacher interventions."""
    return await service.list_interventions(
        user=current_user,
        class_id=class_id,
        student_id=student_id,
    )


@asynccontextmanager
async def _open_ws_db_session(websocket: WebSocket) -> AsyncIterator[AsyncSession]:
    """Yield a short-lived AsyncSession for WebSocket handshake authorization."""
    provider = websocket.app.dependency_overrides.get(get_db_session, get_db_session)
    raw = provider()
    if inspect.isasyncgen(raw):
        try:
            session = await anext(raw)
        except Exception:
            await raw.aclose()
            raise
        try:
            yield session
        except BaseException:
            if session.in_transaction():
                await session.rollback()
            await raw.aclose()
            raise
        else:
            try:
                await anext(raw)
            except StopAsyncIteration:
                pass
            finally:
                await raw.aclose()
    else:
        session = await raw
        try:
            yield session
        except BaseException:
            if session.in_transaction():
                await session.rollback()
            raise
        finally:
            await session.close()


@router.websocket("/ws/classes/{class_id}")
async def teacher_realtime_websocket(
    websocket: WebSocket,
    class_id: uuid.UUID,
    token: str | None = Query(default=None),
    jwt_svc: JWTService = Depends(get_jwt_service),
    redis_svc: RedisService = Depends(get_redis_service),
) -> None:
    """Authorized WebSocket stream for class alerts and live monitoring telemetry."""
    # 1. Pre-handshake authentication
    # Supports query parameter and Authorization header fallback
    resolved_token = token
    if not resolved_token:
        auth_header = websocket.headers.get("authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            resolved_token = auth_header[7:].strip()

    if not resolved_token:
        logger.warning(
            "teacher_ws_rejected_missing_token", extra={"class_id": str(class_id)}
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        claims = jwt_svc.decode_token(resolved_token, expected_type=TokenType.ACCESS)
        await ensure_token_not_revoked(redis_svc, claims.jti)
        user_id = uuid.UUID(claims.sub)
    except Exception:
        logger.warning(
            "teacher_ws_rejected_invalid_token",
            extra={"class_id": str(class_id)},
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 2. Authorize user & class access in a short-lived handshake DB session
    try:
        ws_settings = getattr(websocket.app.state, "settings", None) or get_settings()
        if is_vercel_blob_sync_enabled(ws_settings):
            await maybe_refresh_sqlite_from_vercel_blob(ws_settings)
        async with _open_ws_db_session(websocket) as handshake_db:
            user_stmt = (
                select(User)
                .options(selectinload(User.roles).selectinload(Role.permissions))
                .where(User.id == user_id, User.is_active.is_(True))
            )
            user = await handshake_db.scalar(user_stmt)
            if not user:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            if not (is_teacher(user) or is_admin(user)) or not has_permission(
                user, SystemPermission.STUDENT_READ
            ):
                logger.warning(
                    "teacher_ws_rejected_forbidden_role_or_perm",
                    extra={"user_id": str(user_id)},
                )
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            service = TeacherService(session=handshake_db)
            await service.verify_class_access(user=user, class_id=class_id)
            if handshake_db.in_transaction():
                await handshake_db.rollback()
    except (ForbiddenError, NotFoundError) as exc:
        logger.warning(
            "teacher_ws_rejected_unauthorized_class",
            extra={
                "user_id": str(user_id),
                "class_id": str(class_id),
                "error": str(exc),
            },
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 3. Accept connection after handshake DB session is cleanly released
    await websocket.accept()
    await teacher_realtime_manager.connect(class_id, websocket)

    try:
        # Send initial confirmation event
        await websocket.send_json(
            {
                "event": "connected",
                "class_id": str(class_id),
                "message": "Subscribed to class real-time intelligence feed.",
            }
        )

        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                # Handle heartbeat / ping
                if isinstance(msg, dict) and msg.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
            except Exception:
                # Silently ignore unparseable client messages
                pass

    except WebSocketDisconnect:
        logger.info(
            "teacher_ws_disconnected",
            extra={"class_id": str(class_id), "user_id": str(user_id)},
        )
    finally:
        await teacher_realtime_manager.disconnect(class_id, websocket)
