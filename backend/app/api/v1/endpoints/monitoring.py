"""API endpoints for Phase 9 AI Observational Monitoring.

Implements REST lifecycle endpoints (start, pause, resume, batch ingest,
detail, summary, aggregate, Gemini analysis, config, retention purge, stop)
and real-time WebSocket telemetry transport with strict auth and IDOR security.
Invariant Rule: Observational telemetry only. No automated cheating determinations.
"""

import json
import logging
import uuid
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

from backend.app.api.deps import (
    get_current_user,
    get_jwt_service,
    get_monitoring_service,
    require_admin,
)
from backend.app.core.authorization import is_admin
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import AppException
from backend.app.core.security import (
    JWTService,
    TokenType,
    ensure_token_not_revoked,
)
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.models.auth import User
from backend.app.schemas.monitoring import (
    GeminiAnalysisRequest,
    GeminiAnalysisResponse,
    MonitoringAggregateResponse,
    MonitoringAuditLogResponse,
    MonitoringConfigurationResponse,
    MonitoringConfigurationUpdate,
    MonitoringSessionAnalysesResponse,
    MonitoringSessionCreate,
    MonitoringSessionDetailResponse,
    MonitoringSessionPause,
    MonitoringSessionResponse,
    MonitoringSessionResume,
    MonitoringSessionStop,
    MonitoringSummaryResponse,
    ObservationSignalBatchCreate,
    ObservationSignalResponse,
    RetentionPurgeResponse,
)
from backend.app.services.monitoring.service import MonitoringService

logger = logging.getLogger(__name__)

router = APIRouter()

MAX_WS_MESSAGE_BYTES = 65536


@router.post(
    "/sessions",
    response_model=MonitoringSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Start monitoring session for assessment attempt",
)
async def start_monitoring_session(
    payload: MonitoringSessionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
) -> MonitoringSessionResponse:
    """Initiates an active monitoring session for an assessment attempt."""
    session = await monitoring_service.start_session(
        attempt_id=payload.attempt_id,
        student_id=current_user.id,
        camera_state=payload.camera_state,
        client_metadata=payload.client_metadata,
    )
    return MonitoringSessionResponse.model_validate(session)


@router.post(
    "/sessions/{session_id}/pause",
    response_model=MonitoringSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Pause active monitoring session",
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
    )


@router.get(
    "/sessions/{session_id}/summary",
    response_model=MonitoringSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated session telemetry summary",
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
    )


@router.get(
    "/sessions/{session_id}/aggregate",
    response_model=MonitoringAggregateResponse,
    status_code=status.HTTP_200_OK,
    summary="Compute and retrieve session observational aggregate",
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
    )


@router.post(
    "/sessions/{session_id}/analyze",
    response_model=GeminiAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger Gemini AI observational analysis on session telemetry",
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
        force=payload.force if payload else False,
    )


@router.get(
    "/sessions/{session_id}/analyses",
    response_model=MonitoringSessionAnalysesResponse,
    status_code=status.HTTP_200_OK,
    summary="List Gemini AI monitoring analyses and aggregate for a session",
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
    )


@router.post(
    "/sessions/{session_id}/stop",
    response_model=MonitoringSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Finalize monitoring session",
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
    "/config",
    response_model=MonitoringConfigurationResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve effective client and backend monitoring thresholds",
)
async def get_monitoring_configuration(
    _current_user: Annotated[User, Depends(get_current_user)],
    monitoring_service: Annotated[MonitoringService, Depends(get_monitoring_service)],
    class_id: uuid.UUID | None = Query(default=None),
) -> MonitoringConfigurationResponse:
    """Returns centralized non-secret MediaPipe and monitoring thresholds."""
    return await monitoring_service.get_effective_config(class_id=class_id)


@router.put(
    "/config",
    response_model=MonitoringConfigurationResponse,
    status_code=status.HTTP_200_OK,
    summary="Update centralized monitoring configuration (ADMIN only)",
    dependencies=[Depends(require_admin)],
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
    dependencies=[Depends(require_admin)],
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
    dependencies=[Depends(require_admin)],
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


@router.websocket("/ws/{session_id}")
async def monitoring_websocket_stream(
    websocket: WebSocket,
    session_id: uuid.UUID,
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db_session),
    jwt_svc: JWTService = Depends(get_jwt_service),
    redis_svc: RedisService = Depends(get_redis_service),
    settings: Settings = Depends(get_settings),
) -> None:
    """Realtime bidirectional WebSocket transport for low-latency telemetry."""
    # 1. Authenticate WebSocket handshake via query token
    if not token:
        logger.warning("websocket_rejected_no_token")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        claims = jwt_svc.decode_token(token, expected_type=TokenType.ACCESS)
        await ensure_token_not_revoked(redis_svc, claims.jti)
        user_id = uuid.UUID(claims.sub)
    except Exception as e:
        logger.warning(f"websocket_rejected_token_invalid: {e}")
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    user_stmt = select(User).where(User.id == user_id, User.is_active.is_(True))
    student = await db.scalar(user_stmt)
    if not student:
        logger.warning(
            "websocket_rejected_student_not_found",
            extra={"user_id": str(user_id)},
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    monitoring_service = MonitoringService(
        session=db, settings=settings, redis_svc=redis_svc
    )

    # 2. Authorize session ownership and active state BEFORE accepting connection
    try:
        await monitoring_service.validate_session_ownership(
            session_id=session_id,
            student_id=student.id,
        )
    except Exception as e:
        logger.warning(
            "websocket_rejected_session_unauthorized",
            extra={
                "session_id": str(session_id),
                "student_id": str(student.id),
                "error": str(e),
            },
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # 3. Accept connection only after full authentication and authorization
    await websocket.accept()

    logger.info(
        "monitoring_ws_connected",
        extra={"session_id": str(session_id), "student_id": str(student.id)},
    )

    # 4. Message loop
    try:
        while True:
            data = await websocket.receive_text()
            if len(data.encode("utf-8")) > MAX_WS_MESSAGE_BYTES:
                await websocket.send_json(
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
                if isinstance(packet, dict) and "signals" in packet:
                    batch = ObservationSignalBatchCreate.model_validate(packet)
                elif isinstance(packet, list):
                    batch = ObservationSignalBatchCreate(signals=packet)
                else:
                    batch = ObservationSignalBatchCreate(signals=[packet])

                saved = await monitoring_service.ingest_batch(
                    session_id=session_id,
                    student_id=student.id,
                    batch=batch,
                )

                await websocket.send_json(
                    {
                        "status": "acknowledged",
                        "ingested_count": len(saved),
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
                await websocket.send_json(
                    {
                        "status": ws_status,
                        "code": e.code,
                        "message": e.message,
                    }
                )
            except Exception as e:
                logger.warning(
                    "monitoring_ws_packet_parse_error",
                    extra={"session_id": str(session_id), "error": str(e)},
                )
                await websocket.send_json(
                    {
                        "status": "warning",
                        "message": "Malformed signal packet discarded.",
                    }
                )

    except WebSocketDisconnect:
        logger.info(
            "monitoring_ws_disconnected",
            extra={"session_id": str(session_id), "student_id": str(student.id)},
        )
