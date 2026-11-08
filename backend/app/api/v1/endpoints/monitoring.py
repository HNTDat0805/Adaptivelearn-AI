"""API endpoints for Phase 9 AI Observational Monitoring.

Implements REST lifecycle endpoints (start, batch ingest, detail, summary, stop)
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
)
from backend.app.core.config import Settings, get_settings
from backend.app.core.security import (
    JWTService,
    TokenType,
    ensure_token_not_revoked,
)
from backend.app.db.session import get_db_session
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.models.auth import SystemRole, User
from backend.app.schemas.monitoring import (
    MonitoringSessionCreate,
    MonitoringSessionDetailResponse,
    MonitoringSessionResponse,
    MonitoringSessionStop,
    MonitoringSummaryResponse,
    ObservationSignalBatchCreate,
    ObservationSignalResponse,
)
from backend.app.services.monitoring.service import MonitoringService

logger = logging.getLogger(__name__)

router = APIRouter()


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
    """Ingests a throttled batch of signals and synthesizes anomalies."""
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
    is_privileged = any(
        role.name == SystemRole.ADMIN.value for role in current_user.roles
    )
    return await monitoring_service.get_session_detail(
        session_id=session_id,
        user_id=current_user.id,
        is_privileged=is_privileged,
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
    """Retrieves signal breakdown and observational anomalies for human review."""
    is_privileged = any(
        role.name == SystemRole.ADMIN.value for role in current_user.roles
    )
    return await monitoring_service.get_session_summary(
        session_id=session_id,
        user_id=current_user.id,
        is_privileged=is_privileged,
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

    # Verify student exists and is active
    user_stmt = select(User).where(User.id == user_id, User.is_active.is_(True))
    student = await db.scalar(user_stmt)
    if not student:
        logger.warning(
            "websocket_rejected_student_not_found",
            extra={"user_id": str(user_id)},
        )
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    monitoring_service = MonitoringService(session=db, settings=settings)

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
            try:
                packet = json.loads(data)
                # Packet can be a single signal or a batch of signals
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
            except Exception as e:
                # Graceful degradation: discard malformed packet without disconnect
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
