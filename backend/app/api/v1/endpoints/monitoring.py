"""API endpoints for Phase 9 AI Observational Monitoring.

Implements REST lifecycle endpoints (start, pause, resume, batch ingest,
detail, summary, aggregate, Gemini analysis, config, retention purge, stop)
and real-time WebSocket telemetry transport with strict auth and IDOR security.
Invariant Rule: Observational telemetry only. No automated cheating determinations.
"""

import asyncio
import inspect
import json
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from weakref import WeakKeyDictionary

from fastapi import (
    APIRouter,
    Depends,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.deps import (
    get_current_user,
    get_jwt_service,
    get_monitoring_service,
    require_permissions,
    require_role_and_permissions,
)
from backend.app.core.authorization import (
    SystemPermission,
    SystemRole,
    can_manage_class,
    has_any_role,
    has_permission,
    is_admin,
    is_teacher,
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    AppException,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.app.core.security import (
    JWTService,
    TokenType,
    ensure_token_not_revoked,
)
from backend.app.db.blob_sync import (
    is_vercel_blob_sync_enabled,
    maybe_refresh_sqlite_from_vercel_blob,
    sync_sqlite_to_vercel_blob,
)
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.models.auth import User
from backend.app.models.monitoring import MonitoringSessionStatus
from backend.app.schemas.monitoring import (
    MAX_PROCTOR_SIGNAL_PAYLOAD_BYTES,
    GeminiAnalysisRequest,
    GeminiAnalysisResponse,
    MonitoringAggregateResponse,
    MonitoringAuditLogResponse,
    MonitoringConfigurationResponse,
    MonitoringConfigurationUpdate,
    MonitoringEventListResponse,
    MonitoringSessionAnalysesResponse,
    MonitoringSessionCreate,
    MonitoringSessionDetailResponse,
    MonitoringSessionPause,
    MonitoringSessionResponse,
    MonitoringSessionResume,
    MonitoringSessionStop,
    MonitoringSummaryResponse,
    MonitoringVersionInfoResponse,
    ObservationSignalBatchCreate,
    ObservationSignalResponse,
    ProctorSignalItemResponse,
    RetentionPurgeResponse,
    StudentProctorSignalBatchCreate,
    StudentProctorSignalPollResponse,
    StudentProctorSignalSendResponse,
    WatcherProctorSignalBatchCreate,
    WatcherProctorSignalPollResponse,
    WatcherProctorSignalSendResponse,
)
from backend.app.services.exam_proctor_relay import exam_proctor_relay
from backend.app.services.monitoring.service import MonitoringService
from backend.app.services.webrtc_ice import resolve_webrtc_ice_servers

logger = logging.getLogger(__name__)

router = APIRouter()

require_student_submit = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.ADMIN), (SystemPermission.ASSESSMENT_SUBMIT,)
)
require_teacher_analytics = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.ANALYTICS_READ,)
)
require_teacher_inspect = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.STUDENT_READ,)
)
require_admin_system = require_role_and_permissions(
    (SystemRole.ADMIN,), (SystemPermission.SYSTEM_ADMIN,)
)

MAX_WS_MESSAGE_BYTES = 65536
MAX_LIVE_FRAME_WS_BYTES = 131072


@router.post(
    "/sessions",
    response_model=MonitoringSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start monitoring session for assessment attempt or online classroom",
    dependencies=[Depends(require_student_submit)],
)
async def start_monitoring_session(
    payload: MonitoringSessionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MonitoringSessionResponse:
    """Initiates an active monitoring session for an assessment attempt or classroom."""
    session = await monitoring_service.start_session(
        attempt_id=payload.attempt_id,
        classroom_session_id=payload.classroom_session_id,
        student_id=current_user.id,
        camera_state=payload.camera_state,
        client_metadata=payload.client_metadata,
    )
    return MonitoringSessionResponse.model_validate(session).model_copy(
        update={
            "proctoring_transport": settings.preferred_classroom_signaling_transport
        }
    )


@router.post(
    "/sessions/{session_id}/pause",
    response_model=MonitoringSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Pause active monitoring session",
    dependencies=[Depends(require_student_submit)],
)
async def pause_monitoring_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    payload: MonitoringSessionPause | None = None,
) -> MonitoringSessionResponse:
    """Pauses an active monitoring session cleanly."""
    session = await monitoring_service.pause_session(
        session_id=session_id,
        student_id=current_user.id,
        reason=payload.reason if payload else None,
    )
    return MonitoringSessionResponse.model_validate(session)


@router.post(
    "/sessions/{session_id}/resume",
    response_model=MonitoringSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Resume paused monitoring session",
    dependencies=[Depends(require_student_submit)],
)
async def resume_monitoring_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    payload: MonitoringSessionResume | None = None,
) -> MonitoringSessionResponse:
    """Resumes a paused monitoring session and updates paused duration."""
    session = await monitoring_service.resume_session(
        session_id=session_id,
        student_id=current_user.id,
        camera_state=payload.camera_state if payload else None,
    )
    return MonitoringSessionResponse.model_validate(session)


@router.post(
    "/sessions/{session_id}/signals",
    response_model=list[ObservationSignalResponse],
    status_code=status.HTTP_200_OK,
    summary="Batch ingest observation telemetry signals",
    dependencies=[Depends(require_student_submit)],
)
async def ingest_observation_signals(
    session_id: uuid.UUID,
    payload: ObservationSignalBatchCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> list[ObservationSignalResponse]:
    """Ingests a throttled, deduplicated batch of signals and synthesizes anomalies."""
    signals = await monitoring_service.ingest_batch(
        session_id=session_id,
        student_id=current_user.id,
        batch=payload,
    )
    return [ObservationSignalResponse.model_validate(s) for s in signals]


@router.get(
    "/sessions/{session_id}",
    response_model=MonitoringSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get monitoring session detail and recent telemetry",
    dependencies=[Depends(require_permissions(SystemPermission.ASSESSMENT_READ))],
)
async def get_monitoring_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringSessionDetailResponse:
    """Retrieves session state and recent telemetry with IDOR authorization."""
    return await monitoring_service.get_session_detail(
        session_id=session_id,
        user_id=current_user.id,
        is_privileged=is_admin(current_user),
        is_teacher_role=is_teacher(current_user),
    )


@router.get(
    "/sessions/{session_id}/events",
    response_model=MonitoringEventListResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve standardized temporal monitoring events for a session",
    dependencies=[Depends(require_permissions(SystemPermission.ASSESSMENT_READ))],
)
async def list_monitoring_session_events(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> MonitoringEventListResponse:
    """Retrieves standardized Phase 09 temporal monitoring events with lineage."""
    return await monitoring_service.list_session_events(
        session_id=session_id,
        user_id=current_user.id,
        is_privileged=is_admin(current_user),
        is_teacher_role=is_teacher(current_user),
        limit=limit,
        offset=offset,
    )


@router.get(
    "/sessions/{session_id}/summary",
    response_model=MonitoringSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated session telemetry summary",
    dependencies=[Depends(require_permissions(SystemPermission.ASSESSMENT_READ))],
)
async def get_monitoring_summary(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringSummaryResponse:
    """Retrieves signal breakdown, aggregate metrics, and Gemini summary."""
    return await monitoring_service.get_session_summary(
        session_id=session_id,
        user_id=current_user.id,
        is_privileged=is_admin(current_user),
        is_teacher_role=is_teacher(current_user),
    )


@router.get(
    "/sessions/{session_id}/aggregate",
    response_model=MonitoringAggregateResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute and retrieve session observational aggregate",
    dependencies=[Depends(require_permissions(SystemPermission.ASSESSMENT_READ))],
)
async def get_monitoring_aggregate(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringAggregateResponse:
    """Computes aggregated duration, presence, gaze, and quality metrics."""
    return await monitoring_service.compute_and_get_aggregate(
        session_id=session_id,
        user_id=current_user.id,
        is_privileged=is_admin(current_user),
        is_teacher_role=is_teacher(current_user),
    )


@router.post(
    "/sessions/{session_id}/analyze",
    response_model=GeminiAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger Gemini AI observational analysis on session telemetry",
    dependencies=[Depends(require_teacher_analytics)],
)
async def analyze_monitoring_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    payload: GeminiAnalysisRequest | None = None,
) -> GeminiAnalysisResponse:
    """Runs Gemini AI temporal analysis for an authorized instructor or admin."""
    return await monitoring_service.analyze_session_with_gemini(
        session_id=session_id,
        actor_user_id=current_user.id,
        is_privileged=is_admin(current_user),
        is_teacher_role=is_teacher(current_user),
        force=payload.force if payload else False,
    )


@router.get(
    "/sessions/{session_id}/analyses",
    response_model=MonitoringSessionAnalysesResponse,
    status_code=status.HTTP_200_OK,
    summary="List Gemini AI monitoring analyses and aggregate for a session",
    dependencies=[Depends(require_teacher_analytics)],
)
async def list_monitoring_session_analyses(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringSessionAnalysesResponse:
    """Retrieves latest aggregate and Gemini analysis history for teacher review."""
    return await monitoring_service.list_session_analyses(
        session_id=session_id,
        user_id=current_user.id,
        is_privileged=is_admin(current_user),
        is_teacher_role=is_teacher(current_user),
    )


@router.post(
    "/sessions/{session_id}/stop",
    response_model=MonitoringSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Finalize monitoring session",
    dependencies=[Depends(require_student_submit)],
)
async def stop_monitoring_session(
    session_id: uuid.UUID,
    payload: MonitoringSessionStop,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringSessionResponse:
    """Stops an active monitoring session upon attempt submission or window close."""
    session = await monitoring_service.stop_session(
        session_id=session_id,
        student_id=current_user.id,
        reason=payload.reason,
    )
    return MonitoringSessionResponse.model_validate(session)


@router.get(
    "/versions",
    response_model=MonitoringVersionInfoResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve supported monitoring schema and CV model versions",
)
async def get_monitoring_versions(
    _current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringVersionInfoResponse:
    """Returns supported observation schema, CV model, and client versions."""
    return monitoring_service.get_supported_versions()


@router.get(
    "/config",
    response_model=MonitoringConfigurationResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve effective client and backend monitoring thresholds",
    dependencies=[Depends(require_permissions(SystemPermission.COURSE_READ))],
)
async def get_monitoring_configuration(
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    class_id: uuid.UUID | None = Query(default=None),
) -> MonitoringConfigurationResponse:
    """Returns centralized non-secret MediaPipe and monitoring thresholds."""
    if class_id is not None and not is_admin(current_user):
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        from backend.app.models.course import Class, Enrollment, EnrollmentStatus

        target_class = await db.scalar(
            select(Class)
            .options(selectinload(Class.course))
            .where(Class.id == class_id)
        )
        if target_class is None:
            raise NotFoundError(f"Class with ID {class_id} not found")
        if not can_manage_class(current_user, target_class):
            enrollment = await db.scalar(
                select(Enrollment).where(
                    Enrollment.student_id == current_user.id,
                    Enrollment.class_id == class_id,
                    Enrollment.status == EnrollmentStatus.ACTIVE.value,
                )
            )
            if enrollment is None:
                raise ForbiddenError(
                    "You do not have permission to view this class monitoring config",
                    code="CLASS_ACCESS_DENIED",
                )
    return await monitoring_service.get_effective_config(class_id=class_id)


@router.put(
    "/config",
    response_model=MonitoringConfigurationResponse,
    status_code=status.HTTP_200_OK,
    summary="Update centralized monitoring configuration (ADMIN only)",
    dependencies=[Depends(require_admin_system)],
)
async def update_monitoring_configuration(
    payload: MonitoringConfigurationUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringConfigurationResponse:
    """Updates GLOBAL or per-class monitoring thresholds (ADMIN only)."""
    return await monitoring_service.update_config(
        payload=payload,
        actor_user_id=current_user.id,
    )


@router.post(
    "/retention/purge",
    response_model=RetentionPurgeResponse,
    status_code=status.HTTP_200_OK,
    summary="Purge expired non-active monitoring sessions (ADMIN only)",
    dependencies=[Depends(require_admin_system)],
)
async def purge_expired_monitoring_data(
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> RetentionPurgeResponse:
    """Applies data retention policy by removing expired monitoring telemetry."""
    return await monitoring_service.purge_expired_data(actor_user_id=current_user.id)


@router.get(
    "/audit-logs",
    response_model=list[MonitoringAuditLogResponse],
    status_code=status.HTTP_200_OK,
    summary="List monitoring access and governance audit logs (ADMIN only)",
    dependencies=[Depends(require_admin_system)],
)
async def list_monitoring_audit_logs(
    _current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    session_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> list[MonitoringAuditLogResponse]:
    """Retrieves audit trail entries for monitoring data accesses."""
    return await monitoring_service.list_audit_logs(
        session_id=session_id,
        limit=limit,
        offset=offset,
    )


# ==============================================================================
# REALTIME WEBSOCKET TRANSPORT
# ==============================================================================


@asynccontextmanager
async def _open_ws_db_session(websocket: WebSocket) -> AsyncIterator[AsyncSession]:
    """Yield a short-lived scoped AsyncSession for a single WebSocket handshake
    or single message transaction, respecting FastAPI dependency overrides.
    """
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


_WS_HANDSHAKE_SEMAPHORES: WeakKeyDictionary[
    asyncio.AbstractEventLoop, tuple[int, asyncio.Semaphore]
] = WeakKeyDictionary()


def _get_ws_handshake_semaphore(pool_size: int) -> asyncio.Semaphore:
    """Bound concurrent WS handshake DB queries below the base pool size.

    Prevents simultaneous WebSocket connection bursts from saturating ``pool_size``
    + ``max_overflow`` and forcing PG backend connection churn right before ingest.
    """
    limit = max(1, min(pool_size, max(2, pool_size - 2)))
    loop = asyncio.get_running_loop()
    entry = _WS_HANDSHAKE_SEMAPHORES.get(loop)
    if entry is None or entry[0] != limit:
        sem = asyncio.Semaphore(limit)
        _WS_HANDSHAKE_SEMAPHORES[loop] = (limit, sem)
        return sem
    return entry[1]


@router.websocket("/ws/{session_id}")
async def monitoring_websocket_stream(
    websocket: WebSocket,
    session_id: uuid.UUID,
    token: str | None = Query(default=None),
    jwt_svc: JWTService = Depends(get_jwt_service),
    redis_svc: RedisService = Depends(get_redis_service),
    settings: Settings = Depends(get_settings),
) -> None:
    """Realtime bidirectional WebSocket transport for low-latency telemetry.

    Lifecycle Invariant (CRITICAL-01):
    No ORM objects or AsyncSessions are held open across WebSocket idle waits.
    Handshake and every incoming message run inside isolated short-lived
    AsyncSession transactions using only immutable UUID primitives afterward.
    """
    # 1. Authenticate WebSocket handshake via query token or Bearer header
    resolved_token = token
    if not resolved_token:
        auth_header = websocket.headers.get("authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            resolved_token = auth_header[7:].strip()
    if not resolved_token:
        logger.warning("websocket_rejected_no_token")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        claims = jwt_svc.decode_token(resolved_token, expected_type=TokenType.ACCESS)
        await ensure_token_not_revoked(redis_svc, claims.jti)
        user_id = uuid.UUID(claims.sub)
    except Exception as e:
        logger.warning(f"websocket_rejected_token_invalid: {e}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 2. Authorize user role/permission & session ownership inside a short-lived session
    student_uuid: uuid.UUID | None = None
    try:
        from sqlalchemy import select
        from sqlalchemy.orm import selectinload

        from backend.app.models.auth import Role

        if is_vercel_blob_sync_enabled(settings):
            await maybe_refresh_sqlite_from_vercel_blob(settings)
        async with _get_ws_handshake_semaphore(settings.DATABASE_POOL_SIZE):
            async with _open_ws_db_session(websocket) as handshake_db:
                user_obj = await handshake_db.scalar(
                    select(User)
                    .options(selectinload(User.roles).selectinload(Role.permissions))
                    .where(User.id == user_id, User.is_active.is_(True))
                )
                if (
                    user_obj is None
                    or not has_any_role(user_obj, SystemRole.STUDENT, SystemRole.ADMIN)
                    or not has_permission(user_obj, SystemPermission.ASSESSMENT_SUBMIT)
                ):
                    await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                    return

                monitoring_service = MonitoringService(
                    session=handshake_db, settings=settings, redis_svc=redis_svc
                )
                student_uuid = await monitoring_service.validate_ws_handshake(
                    session_id=session_id,
                    user_id=user_id,
                )
                if handshake_db.in_transaction():
                    await handshake_db.rollback()
    except Exception as e:
        logger.warning(
            "websocket_rejected_session_unauthorized",
            extra={
                "session_id": str(session_id),
                "user_id": str(user_id),
                "error": str(e),
            },
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 3. Accept connection only after handshake DB session is cleanly closed
    await websocket.accept()
    student_ice_servers = await resolve_webrtc_ice_servers(
        settings,
        user_id=str(student_uuid),
    )
    await exam_proctor_relay.connect_student(
        session_id,
        websocket,
        ice_servers=student_ice_servers,
    )

    logger.info(
        "monitoring_ws_connected",
        extra={"session_id": str(session_id), "student_id": str(student_uuid)},
    )

    send_lock = asyncio.Lock()

    async def _send_json_safe(msg_payload: dict[str, Any]) -> None:
        async with send_lock:
            await websocket.send_json(msg_payload)

    ingest_queue: asyncio.Queue[tuple[Any, int]] = asyncio.Queue(maxsize=32)

    async def _ingest_worker() -> None:
        while True:
            packet, data_bytes = await ingest_queue.get()
            try:
                if data_bytes > MAX_WS_MESSAGE_BYTES:
                    await _send_json_safe(
                        {
                            "status": "warning",
                            "message": (
                                "Signal packet exceeds maximum allowed "
                                "WebSocket message size."
                            ),
                        }
                    )
                    continue

                if isinstance(packet, dict) and "signals" in packet:
                    batch = ObservationSignalBatchCreate.model_validate(packet)
                elif isinstance(packet, list):
                    batch = ObservationSignalBatchCreate(signals=packet)
                else:
                    batch = ObservationSignalBatchCreate(signals=[packet])

                if len(batch.signals) > settings.MONITORING_MAX_SIGNALS_PER_BATCH:
                    raise ValidationError(
                        message=(
                            f"Batch exceeds maximum allowed size of "
                            f"{settings.MONITORING_MAX_SIGNALS_PER_BATCH} signals."
                        )
                    )

                await MonitoringService.enforce_ingest_rate_limit(
                    session_id=session_id,
                    settings=settings,
                    redis_svc=redis_svc,
                )

                if is_vercel_blob_sync_enabled(settings):
                    await maybe_refresh_sqlite_from_vercel_blob(settings)

                async with _open_ws_db_session(websocket) as msg_db:
                    monitoring_service = MonitoringService(
                        session=msg_db, settings=settings, redis_svc=redis_svc
                    )
                    saved = await monitoring_service.ingest_batch(
                        session_id=session_id,
                        student_id=student_uuid,
                        batch=batch,
                        rate_limit_checked=True,
                    )
                    saved_count = len(saved)
                    if msg_db.in_transaction():
                        await msg_db.commit()

                if saved_count > 0 and is_vercel_blob_sync_enabled(settings):
                    await sync_sqlite_to_vercel_blob(settings)

                await _send_json_safe(
                    {
                        "status": "acknowledged",
                        "ingested_count": saved_count,
                    }
                )
            except AppException as e:
                logger.warning(
                    "monitoring_ws_packet_rejected",
                    extra={
                        "session_id": str(session_id),
                        "code": e.code,
                        "status_code": e.status_code,
                    },
                )
                ws_status = "rate_limited" if e.status_code == 429 else "rejected"
                await _send_json_safe(
                    {
                        "status": ws_status,
                        "code": e.code,
                        "message": e.message,
                    }
                )
            except SQLAlchemyError as e:
                logger.error(
                    "monitoring_ws_db_error",
                    extra={"session_id": str(session_id), "error": str(e)},
                )
                await _send_json_safe(
                    {
                        "status": "warning",
                        "message": (
                            "Database transaction error while storing telemetry."
                        ),
                    }
                )
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(
                    "monitoring_ws_packet_parse_error",
                    extra={"session_id": str(session_id), "error": str(e)},
                )
                try:
                    await _send_json_safe(
                        {
                            "status": "warning",
                            "message": "Malformed signal packet discarded.",
                        }
                    )
                except Exception:
                    pass
            finally:
                ingest_queue.task_done()

    ingest_task = asyncio.create_task(_ingest_worker())

    # 4. Non-blocking message loop: real-time frames & WebRTC signaling never wait on DB
    try:
        while True:
            data = await websocket.receive_text()
            data_bytes = len(data.encode("utf-8"))
            if data_bytes > MAX_LIVE_FRAME_WS_BYTES:
                await _send_json_safe(
                    {
                        "status": "warning",
                        "message": (
                            "Signal packet exceeds maximum allowed "
                            "WebSocket message size."
                        ),
                    }
                )
                continue
            try:
                packet = json.loads(data)
            except Exception:
                await _send_json_safe(
                    {
                        "status": "warning",
                        "message": "Malformed signal packet discarded.",
                    }
                )
                continue

            if isinstance(packet, dict):
                pkt_type = packet.get("type")
                if pkt_type == "ping":
                    await exam_proctor_relay.touch_student_presence(session_id)
                    await _send_json_safe({"type": "pong"})
                    continue
                if pkt_type == "live_frame":
                    await exam_proctor_relay.forward_frame_to_watchers(
                        session_id,
                        {
                            "type": "live_frame",
                            "session_id": str(session_id),
                            "frame_data_url": packet.get("frame_data_url"),
                            "captured_at": packet.get("captured_at"),
                            "telemetry": packet.get("telemetry") or {},
                        },
                    )
                    continue
                if pkt_type in ("proctor_webrtc_offer", "proctor_webrtc_ice"):
                    watcher_id = str(packet.get("watcher_id") or "").strip()
                    if watcher_id:
                        await exam_proctor_relay.send_to_watcher(
                            session_id,
                            watcher_id,
                            {
                                "type": pkt_type,
                                "session_id": str(session_id),
                                "watcher_id": watcher_id,
                                "payload": packet.get("payload"),
                            },
                        )
                    continue

            if ingest_queue.full():
                try:
                    ingest_queue.get_nowait()
                    ingest_queue.task_done()
                except asyncio.QueueEmpty:
                    pass
            ingest_queue.put_nowait((packet, data_bytes))

    except WebSocketDisconnect:
        logger.info(
            "monitoring_ws_disconnected",
            extra={"session_id": str(session_id), "student_id": str(student_uuid)},
        )
    except asyncio.CancelledError:
        logger.info(
            "monitoring_ws_cancelled",
            extra={"session_id": str(session_id), "student_id": str(student_uuid)},
        )
        raise
    finally:
        ingest_task.cancel()
        try:
            await ingest_task
        except asyncio.CancelledError:
            pass
        await exam_proctor_relay.disconnect_student(session_id, websocket)


@router.websocket("/ws/{session_id}/inspect")
async def teacher_proctor_inspect_websocket(
    websocket: WebSocket,
    session_id: uuid.UUID,
    token: str | None = Query(default=None),
    jwt_svc: JWTService = Depends(get_jwt_service),
    redis_svc: RedisService = Depends(get_redis_service),
    settings: Settings = Depends(get_settings),
) -> None:
    """Authorized teacher/admin WebSocket to inspect a live student exam session.

    Streams ephemeral camera frames & live AI telemetry on demand with zero storage.
    """
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from backend.app.models.assessment import Assessment, AssessmentAttempt
    from backend.app.models.classroom import ClassroomSession
    from backend.app.models.course import Class
    from backend.app.models.monitoring import MonitoringSession

    resolved_token = token
    if not resolved_token:
        auth_header = websocket.headers.get("authorization")
        if auth_header and auth_header.lower().startswith("bearer "):
            resolved_token = auth_header[7:].strip()

    if not resolved_token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        claims = jwt_svc.decode_token(resolved_token, expected_type=TokenType.ACCESS)
        await ensure_token_not_revoked(redis_svc, claims.jti)
        user_id = uuid.UUID(claims.sub)
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    session_status_val = MonitoringSessionStatus.ACTIVE.value
    try:
        if is_vercel_blob_sync_enabled(settings):
            await maybe_refresh_sqlite_from_vercel_blob(settings)
        async with _get_ws_handshake_semaphore(settings.DATABASE_POOL_SIZE):
            async with _open_ws_db_session(websocket) as handshake_db:
                from backend.app.models.auth import Role

                user_stmt = (
                    select(User)
                    .options(selectinload(User.roles).selectinload(Role.permissions))
                    .where(User.id == user_id, User.is_active.is_(True))
                )
                user = await handshake_db.scalar(user_stmt)
                if (
                    user is None
                    or not has_any_role(user, SystemRole.TEACHER, SystemRole.ADMIN)
                    or not has_permission(user, SystemPermission.STUDENT_READ)
                ):
                    await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                    return

                sess_stmt = (
                    select(MonitoringSession)
                    .where(MonitoringSession.id == session_id)
                    .options(
                        selectinload(MonitoringSession.attempt)
                        .selectinload(AssessmentAttempt.assessment)
                        .selectinload(Assessment.course),
                        selectinload(MonitoringSession.attempt)
                        .selectinload(AssessmentAttempt.assessment)
                        .selectinload(Assessment.class_),
                        selectinload(MonitoringSession.classroom_session)
                        .selectinload(ClassroomSession.class_)
                        .selectinload(Class.course),
                    )
                )
                mon_session = await handshake_db.scalar(sess_stmt)
                if mon_session is None or not MonitoringService._is_instructor_or_admin(
                    mon_session,
                    user.id,
                    is_admin(user),
                    is_teacher_role=is_teacher(user),
                ):
                    await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                    return
                session_status_val = mon_session.status
                if handshake_db.in_transaction():
                    await handshake_db.rollback()
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    watcher_id = uuid.uuid4().hex
    ice_servers = await resolve_webrtc_ice_servers(
        settings,
        user_id=str(user_id),
    )
    student_online = await exam_proctor_relay.connect_watcher(
        session_id,
        websocket,
        watcher_id=watcher_id,
        ice_servers=ice_servers,
    )

    try:
        await websocket.send_json(
            {
                "type": "inspector_connected",
                "session_id": str(session_id),
                "watcher_id": watcher_id,
                "session_status": session_status_val,
                "student_online": student_online,
                "ice_servers": ice_servers,
                "proctoring_transport": (
                    settings.preferred_classroom_signaling_transport
                ),
            }
        )
        await exam_proctor_relay.replay_latest_frame(session_id, websocket)
        while True:
            raw_msg = await websocket.receive_text()
            try:
                msg = json.loads(raw_msg)
            except Exception:
                continue
            if not isinstance(msg, dict):
                continue
            msg_type = msg.get("type")
            if msg_type == "ping":
                await exam_proctor_relay.touch_watcher_presence(session_id, watcher_id)
                await websocket.send_json({"type": "pong"})
            elif msg_type == "request_snapshot":
                await exam_proctor_relay.send_to_student(
                    session_id,
                    {
                        "type": "request_snapshot",
                        "session_id": str(session_id),
                        "watcher_id": watcher_id,
                    },
                )
            elif msg_type == "proctor_webrtc_request":
                await exam_proctor_relay.send_to_student(
                    session_id,
                    {
                        "type": "proctor_webrtc_request",
                        "session_id": str(session_id),
                        "watcher_id": watcher_id,
                        "ice_servers": ice_servers,
                    },
                )
            elif msg_type in ("proctor_webrtc_answer", "proctor_webrtc_ice"):
                await exam_proctor_relay.send_to_student(
                    session_id,
                    {
                        "type": msg_type,
                        "session_id": str(session_id),
                        "watcher_id": watcher_id,
                        "payload": msg.get("payload"),
                    },
                )
            elif msg_type == "proctor_message":
                text_val = str(msg.get("message") or "").strip()[:300]
                if text_val:
                    delivered = await exam_proctor_relay.send_to_student(
                        session_id,
                        {
                            "type": "proctor_message",
                            "session_id": str(session_id),
                            "message": text_val,
                            "sent_at": datetime.now(UTC).isoformat(),
                        },
                    )
                    await websocket.send_json(
                        {
                            "type": "proctor_message_ack",
                            "delivered": delivered,
                            "message": text_val,
                        }
                    )
    except WebSocketDisconnect:
        logger.info(
            "teacher_proctor_inspect_disconnected",
            extra={"session_id": str(session_id), "user_id": str(user_id)},
        )
    except asyncio.CancelledError:
        raise
    finally:
        await exam_proctor_relay.disconnect_watcher(
            session_id, websocket, watcher_id=watcher_id
        )


_PROCTOR_STUDENT_LIFECYCLE_SIGNALS = frozenset(
    {"student_online", "student_heartbeat", "student_offline"}
)
_PROCTOR_WATCHER_LIFECYCLE_SIGNALS = frozenset(
    {"watcher_online", "watcher_heartbeat", "watcher_offline"}
)


async def _load_student_proctor_session_meta(
    db: AsyncSession,
    session_id: uuid.UUID,
) -> tuple[uuid.UUID, str] | None:
    """Fetch (student_id, status) without loading MonitoringSession relationships."""
    from sqlalchemy import select

    from backend.app.models.monitoring import MonitoringSession

    stmt = select(MonitoringSession.student_id, MonitoringSession.status).where(
        MonitoringSession.id == session_id
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        return None
    return (row[0], str(row[1]))


async def _authorize_inspector_for_proctor_session(
    db: AsyncSession,
    session_id: uuid.UUID,
    user_id: uuid.UUID,
    is_privileged: bool,
) -> bool | None:
    """Verify session existence and teacher/admin access with minimal column loads.

    Returns None if session does not exist, True if authorized, False otherwise.
    """
    from sqlalchemy import select
    from sqlalchemy.orm import load_only, noload, selectinload

    from backend.app.models.assessment import Assessment, AssessmentAttempt
    from backend.app.models.classroom import ClassroomSession
    from backend.app.models.course import Class, Course
    from backend.app.models.monitoring import MonitoringSession

    if is_privileged:
        exists_id = await db.scalar(
            select(MonitoringSession.id).where(MonitoringSession.id == session_id)
        )
        return None if exists_id is None else True

    stmt = (
        select(MonitoringSession)
        .where(MonitoringSession.id == session_id)
        .options(
            noload(MonitoringSession.signals),
            noload(MonitoringSession.aggregates),
            noload(MonitoringSession.gemini_analyses),
            noload(MonitoringSession.student),
            load_only(
                MonitoringSession.id,
                MonitoringSession.attempt_id,
                MonitoringSession.classroom_session_id,
            ),
            selectinload(MonitoringSession.attempt)
            .load_only(AssessmentAttempt.id, AssessmentAttempt.assessment_id)
            .selectinload(AssessmentAttempt.assessment)
            .load_only(
                Assessment.id,
                Assessment.creator_id,
                Assessment.course_id,
                Assessment.class_id,
            )
            .options(
                selectinload(Assessment.course).load_only(Course.id, Course.creator_id),
                selectinload(Assessment.class_).load_only(Class.id, Class.teacher_id),
            ),
            selectinload(MonitoringSession.classroom_session)
            .load_only(
                ClassroomSession.id,
                ClassroomSession.host_id,
                ClassroomSession.class_id,
            )
            .selectinload(ClassroomSession.class_)
            .load_only(Class.id, Class.teacher_id, Class.course_id)
            .selectinload(Class.course)
            .load_only(Course.id, Course.creator_id),
        )
    )
    mon_session = await db.scalar(stmt)
    if mon_session is None:
        return None
    return MonitoringService._is_instructor_or_admin(
        mon_session, user_id, False, is_teacher_role=True
    )


async def _list_active_db_watcher_ids(
    db: AsyncSession,
    session_id: uuid.UUID,
    *,
    since: datetime,
) -> list[str]:
    from sqlalchemy import select

    from backend.app.models.monitoring import ProctorSignalMessage

    stmt = (
        select(
            ProctorSignalMessage.watcher_id,
            ProctorSignalMessage.signal_type,
        )
        .where(
            ProctorSignalMessage.session_id == session_id,
            ProctorSignalMessage.sender_role == "watcher",
            ProctorSignalMessage.watcher_id.is_not(None),
            ProctorSignalMessage.created_at >= since,
        )
        .order_by(ProctorSignalMessage.id.asc())
    )
    rows = (await db.execute(stmt)).all()
    lifecycle: dict[str, str] = {}
    active: set[str] = set()
    for wid, sig_type in rows:
        if not wid:
            continue
        wid_str = str(wid)
        if sig_type in ("watcher_online", "watcher_heartbeat", "watcher_offline"):
            lifecycle[wid_str] = sig_type
        else:
            active.add(wid_str)
    for wid_str, last_state in lifecycle.items():
        if last_state == "watcher_offline":
            active.discard(wid_str)
        else:
            active.add(wid_str)
    return sorted(active)


async def _is_db_student_online(
    db: AsyncSession,
    session_id: uuid.UUID,
    *,
    since: datetime,
) -> bool:
    from sqlalchemy import select

    from backend.app.models.monitoring import ProctorSignalMessage

    stmt = (
        select(ProctorSignalMessage.signal_type)
        .where(
            ProctorSignalMessage.session_id == session_id,
            ProctorSignalMessage.sender_role == "student",
            ProctorSignalMessage.created_at >= since,
        )
        .order_by(ProctorSignalMessage.id.asc())
    )
    rows = list((await db.scalars(stmt)).all())
    if not rows:
        return False
    last_lifecycle: str | None = None
    for sig_type in rows:
        if sig_type in ("student_online", "student_heartbeat", "student_offline"):
            last_lifecycle = sig_type
    return last_lifecycle != "student_offline"


def _serialize_proctor_payload(payload: Any) -> str | None:
    if payload is None:
        return None
    if isinstance(payload, dict) and "frame_data_url" in payload:
        raise ValidationError(
            message=(
                "Raw camera frames (frame_data_url) are forbidden in "
                "HTTP proctoring signaling."
            )
        )
    encoded = json.dumps(payload)
    if len(encoded.encode("utf-8")) > MAX_PROCTOR_SIGNAL_PAYLOAD_BYTES:
        raise ValidationError(
            message="Proctoring signaling payload exceeds 32 KB limit."
        )
    return encoded


def _decode_proctor_payload(raw_json: str | None) -> Any:
    if raw_json is None:
        return None
    try:
        return json.loads(raw_json)
    except json.JSONDecodeError:
        return None


@router.post(
    "/sessions/{session_id}/proctor-signals/student",
    response_model=StudentProctorSignalSendResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit ephemeral student exam proctoring signals over HTTP fallback",
    dependencies=[Depends(require_student_submit)],
)
async def send_student_proctor_signals(
    session_id: uuid.UUID,
    payload: StudentProctorSignalBatchCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    include_ice: bool | None = Query(default=None),
) -> StudentProctorSignalSendResponse:
    """Persist student SDP/ICE/telemetry signals (never raw camera frames)."""
    from sqlalchemy import delete, func, select

    from backend.app.core.errors import ConflictError, ForbiddenError, NotFoundError
    from backend.app.models.monitoring import ProctorSignalMessage

    meta = await _load_student_proctor_session_meta(db, session_id)
    if meta is None:
        raise NotFoundError(f"Monitoring session {session_id} not found")
    session_student_id, session_status = meta
    if session_student_id != current_user.id:
        raise ForbiddenError(
            message="Not authorized to send proctoring signals for this session",
            code="MONITORING_ACCESS_DENIED",
        )
    if session_status in (
        MonitoringSessionStatus.STOPPED.value,
        MonitoringSessionStatus.FAILED.value,
    ):
        raise ConflictError(
            message="Monitoring session is no longer active",
            code="MONITORING_SESSION_CLOSED",
        )

    now = datetime.now(UTC)
    rows: list[ProctorSignalMessage] = []
    for item in payload.signals:
        encoded = _serialize_proctor_payload(item.payload)
        rows.append(
            ProctorSignalMessage(
                session_id=session_id,
                sender_role="student",
                watcher_id=item.watcher_id,
                signal_type=item.signal_type,
                payload_json=encoded,
                created_at=now,
            )
        )
    db.add_all(rows)
    await db.flush()
    should_prune = any(
        item.signal_type in _PROCTOR_STUDENT_LIFECYCLE_SIGNALS
        for item in payload.signals
    )
    if should_prune:
        await db.execute(
            delete(ProctorSignalMessage).where(
                ProctorSignalMessage.session_id == session_id,
                ProctorSignalMessage.created_at < now - timedelta(seconds=180),
            )
        )
    latest_id = int(
        (
            await db.scalar(
                select(func.max(ProctorSignalMessage.id)).where(
                    ProctorSignalMessage.session_id == session_id
                )
            )
        )
        or 0
    )
    db_watchers = await _list_active_db_watcher_ids(
        db, session_id, since=now - timedelta(seconds=45)
    )
    await db.commit()

    # Best-effort bridge to any WS watchers connected on Redis/local worker.
    for item in payload.signals:
        if item.signal_type in ("proctor_webrtc_offer", "proctor_webrtc_ice"):
            if item.watcher_id:
                await exam_proctor_relay.send_to_watcher(
                    session_id,
                    item.watcher_id,
                    {
                        "type": item.signal_type,
                        "session_id": str(session_id),
                        "watcher_id": item.watcher_id,
                        "payload": item.payload,
                    },
                )
        elif item.signal_type == "live_telemetry":
            tel = item.payload if isinstance(item.payload, dict) else {}
            await exam_proctor_relay.forward_frame_to_watchers(
                session_id,
                {
                    "type": "live_frame",
                    "session_id": str(session_id),
                    "frame_data_url": None,
                    "captured_at": now.isoformat(),
                    "telemetry": tel,
                },
            )

    ws_watchers = await exam_proctor_relay.list_watcher_ids(session_id)
    merged_watchers = sorted({*db_watchers, *ws_watchers})
    should_resolve_ice = include_ice is True or (
        include_ice is None
        and any(item.signal_type == "student_online" for item in payload.signals)
    )
    ice_servers = (
        await resolve_webrtc_ice_servers(
            settings,
            user_id=str(current_user.id),
        )
        if should_resolve_ice
        else []
    )
    return StudentProctorSignalSendResponse(
        accepted=len(rows),
        latest_id=latest_id,
        watching=len(merged_watchers) > 0,
        watcher_ids=merged_watchers,
        ice_servers=ice_servers,
    )


@router.get(
    "/sessions/{session_id}/proctor-signals/student",
    response_model=StudentProctorSignalPollResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll ephemeral inspector proctoring signals for student HTTP fallback",
    dependencies=[Depends(require_student_submit)],
)
async def poll_student_proctor_signals(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    after_id: int | None = Query(default=None, ge=0),
    include_ice: bool | None = Query(default=None),
) -> StudentProctorSignalPollResponse:
    """Read-only cursor poll returning watcher signaling events for student."""
    from sqlalchemy import func, select

    from backend.app.core.errors import ForbiddenError, NotFoundError
    from backend.app.models.monitoring import ProctorSignalMessage

    meta = await _load_student_proctor_session_meta(db, session_id)
    if meta is None:
        raise NotFoundError(f"Monitoring session {session_id} not found")
    session_student_id, _ = meta
    if session_student_id != current_user.id:
        raise ForbiddenError(
            message="Not authorized to poll proctoring signals for this session",
            code="MONITORING_ACCESS_DENIED",
        )

    now = datetime.now(UTC)
    db_watchers = await _list_active_db_watcher_ids(
        db, session_id, since=now - timedelta(seconds=45)
    )
    ws_watchers = await exam_proctor_relay.list_watcher_ids(session_id)
    merged_watchers = sorted({*db_watchers, *ws_watchers})
    should_resolve_ice = include_ice is True or (
        include_ice is None and after_id is None
    )
    ice_servers = (
        await resolve_webrtc_ice_servers(
            settings,
            user_id=str(current_user.id),
        )
        if should_resolve_ice
        else []
    )

    if after_id is None:
        latest_id = int(
            (
                await db.scalar(
                    select(func.max(ProctorSignalMessage.id)).where(
                        ProctorSignalMessage.session_id == session_id
                    )
                )
            )
            or 0
        )
        return StudentProctorSignalPollResponse(
            latest_id=latest_id,
            watching=len(merged_watchers) > 0,
            watcher_ids=merged_watchers,
            ice_servers=ice_servers,
            signals=[],
        )

    sig_stmt = (
        select(ProctorSignalMessage)
        .where(
            ProctorSignalMessage.session_id == session_id,
            ProctorSignalMessage.sender_role == "watcher",
            ProctorSignalMessage.signal_type != "watcher_heartbeat",
            ProctorSignalMessage.id > after_id,
            ProctorSignalMessage.created_at >= now - timedelta(seconds=90),
        )
        .order_by(ProctorSignalMessage.id.asc())
        .limit(200)
    )
    rows = list((await db.scalars(sig_stmt)).all())
    next_cursor = rows[-1].id if rows else after_id
    items = [
        ProctorSignalItemResponse(
            id=row.id,
            type=row.signal_type,
            session_id=row.session_id,
            watcher_id=row.watcher_id,
            payload=_decode_proctor_payload(row.payload_json),
            created_at=row.created_at,
        )
        for row in rows
    ]
    return StudentProctorSignalPollResponse(
        latest_id=next_cursor,
        watching=len(merged_watchers) > 0,
        watcher_ids=merged_watchers,
        ice_servers=ice_servers,
        signals=items,
    )


@router.post(
    "/sessions/{session_id}/proctor-signals/inspect",
    response_model=WatcherProctorSignalSendResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit ephemeral teacher inspector proctoring signals over HTTP fallback",
    dependencies=[Depends(require_teacher_inspect)],
)
async def send_inspector_proctor_signals(
    session_id: uuid.UUID,
    payload: WatcherProctorSignalBatchCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    include_ice: bool | None = Query(default=None),
) -> WatcherProctorSignalSendResponse:
    """Persist teacher/admin WebRTC requests, answers, ICE, or reminders."""
    from sqlalchemy import delete, func, select

    from backend.app.core.errors import ForbiddenError, NotFoundError
    from backend.app.models.monitoring import ProctorSignalMessage

    if not has_any_role(current_user, SystemRole.TEACHER, SystemRole.ADMIN):
        raise ForbiddenError(
            message="Only teachers or admins can inspect exam sessions",
            code="MONITORING_INSPECT_DENIED",
        )
    authorized = await _authorize_inspector_for_proctor_session(
        db, session_id, current_user.id, is_admin(current_user)
    )
    if authorized is None:
        raise NotFoundError(f"Monitoring session {session_id} not found")
    if not authorized:
        raise ForbiddenError(
            message="Not authorized to inspect this monitoring session",
            code="MONITORING_INSPECT_DENIED",
        )

    now = datetime.now(UTC)
    rows: list[ProctorSignalMessage] = []
    for item in payload.signals:
        encoded = _serialize_proctor_payload(item.payload)
        rows.append(
            ProctorSignalMessage(
                session_id=session_id,
                sender_role="watcher",
                watcher_id=payload.watcher_id,
                signal_type=item.signal_type,
                payload_json=encoded,
                created_at=now,
            )
        )
    db.add_all(rows)
    await db.flush()
    should_prune = any(
        item.signal_type in _PROCTOR_WATCHER_LIFECYCLE_SIGNALS
        for item in payload.signals
    )
    if should_prune:
        await db.execute(
            delete(ProctorSignalMessage).where(
                ProctorSignalMessage.session_id == session_id,
                ProctorSignalMessage.created_at < now - timedelta(seconds=180),
            )
        )
    latest_id = int(
        (
            await db.scalar(
                select(func.max(ProctorSignalMessage.id)).where(
                    ProctorSignalMessage.session_id == session_id
                )
            )
        )
        or 0
    )
    db_student_online = await _is_db_student_online(
        db, session_id, since=now - timedelta(seconds=45)
    )
    await db.commit()

    should_resolve_ice = include_ice is True or (
        include_ice is None
        and any(
            item.signal_type in ("watcher_online", "proctor_webrtc_request")
            for item in payload.signals
        )
    )
    ice_servers = (
        await resolve_webrtc_ice_servers(
            settings,
            user_id=str(current_user.id),
        )
        if should_resolve_ice
        else []
    )

    # Best-effort bridge to student WebSocket if connected locally / via Redis.
    for item in payload.signals:
        if item.signal_type == "proctor_webrtc_request":
            ws_msg: dict[str, Any] = {
                "type": "proctor_webrtc_request",
                "session_id": str(session_id),
                "watcher_id": payload.watcher_id,
            }
            if ice_servers:
                ws_msg["ice_servers"] = ice_servers
            await exam_proctor_relay.send_to_student(session_id, ws_msg)
        elif item.signal_type in ("proctor_webrtc_answer", "proctor_webrtc_ice"):
            await exam_proctor_relay.send_to_student(
                session_id,
                {
                    "type": item.signal_type,
                    "session_id": str(session_id),
                    "watcher_id": payload.watcher_id,
                    "payload": item.payload,
                },
            )
        elif item.signal_type == "proctor_message":
            msg_text = (
                str(item.payload.get("message") or "").strip()[:300]
                if isinstance(item.payload, dict)
                else str(item.payload or "").strip()[:300]
            )
            if msg_text:
                await exam_proctor_relay.send_to_student(
                    session_id,
                    {
                        "type": "proctor_message",
                        "session_id": str(session_id),
                        "message": msg_text,
                        "sent_at": now.isoformat(),
                    },
                )

    ws_student_online = await exam_proctor_relay.is_student_online_async(session_id)
    student_online = db_student_online or ws_student_online
    return WatcherProctorSignalSendResponse(
        accepted=len(rows),
        latest_id=latest_id,
        student_online=student_online,
        delivered=student_online,
        ice_servers=ice_servers,
    )


@router.get(
    "/sessions/{session_id}/proctor-signals/inspect",
    response_model=WatcherProctorSignalPollResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll ephemeral student proctoring signals for teacher HTTP fallback",
    dependencies=[Depends(require_teacher_inspect)],
)
async def poll_inspector_proctor_signals(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    watcher_id: str = Query(..., min_length=1, max_length=64),
    after_id: int | None = Query(default=None, ge=0),
    include_ice: bool | None = Query(default=None),
) -> WatcherProctorSignalPollResponse:
    """Read-only cursor poll returning student signals & telemetry for inspector."""
    from sqlalchemy import func, or_, select

    from backend.app.core.errors import ForbiddenError, NotFoundError
    from backend.app.models.monitoring import ProctorSignalMessage

    if not has_any_role(current_user, SystemRole.TEACHER, SystemRole.ADMIN):
        raise ForbiddenError(
            message="Only teachers or admins can inspect exam sessions",
            code="MONITORING_INSPECT_DENIED",
        )
    authorized = await _authorize_inspector_for_proctor_session(
        db, session_id, current_user.id, is_admin(current_user)
    )
    if authorized is None:
        raise NotFoundError(f"Monitoring session {session_id} not found")
    if not authorized:
        raise ForbiddenError(
            message="Not authorized to inspect this monitoring session",
            code="MONITORING_INSPECT_DENIED",
        )

    now = datetime.now(UTC)
    db_student_online = await _is_db_student_online(
        db, session_id, since=now - timedelta(seconds=45)
    )
    ws_student_online = await exam_proctor_relay.is_student_online_async(session_id)
    student_online = db_student_online or ws_student_online
    should_resolve_ice = include_ice is True or (
        include_ice is None and after_id is None
    )
    ice_servers = (
        await resolve_webrtc_ice_servers(
            settings,
            user_id=str(current_user.id),
        )
        if should_resolve_ice
        else []
    )

    if after_id is None:
        latest_id = int(
            (
                await db.scalar(
                    select(func.max(ProctorSignalMessage.id)).where(
                        ProctorSignalMessage.session_id == session_id
                    )
                )
            )
            or 0
        )
        return WatcherProctorSignalPollResponse(
            latest_id=latest_id,
            student_online=student_online,
            ice_servers=ice_servers,
            signals=[],
        )

    sig_stmt = (
        select(ProctorSignalMessage)
        .where(
            ProctorSignalMessage.session_id == session_id,
            ProctorSignalMessage.sender_role == "student",
            ProctorSignalMessage.signal_type != "student_heartbeat",
            ProctorSignalMessage.id > after_id,
            ProctorSignalMessage.created_at >= now - timedelta(seconds=90),
            or_(
                ProctorSignalMessage.watcher_id.is_(None),
                ProctorSignalMessage.watcher_id == watcher_id,
            ),
        )
        .order_by(ProctorSignalMessage.id.asc())
        .limit(200)
    )
    rows = list((await db.scalars(sig_stmt)).all())
    next_cursor = rows[-1].id if rows else after_id
    items = [
        ProctorSignalItemResponse(
            id=row.id,
            type=row.signal_type,
            session_id=row.session_id,
            watcher_id=row.watcher_id,
            payload=_decode_proctor_payload(row.payload_json),
            created_at=row.created_at,
        )
        for row in rows
    ]
    return WatcherProctorSignalPollResponse(
        latest_id=next_cursor,
        student_online=student_online,
        ice_servers=ice_servers,
        signals=items,
    )
