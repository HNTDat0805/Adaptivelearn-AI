"""Online Classroom REST and WebRTC Signaling WebSocket endpoints."""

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
    get_classroom_service,
    get_current_user,
    get_jwt_service,
    require_role_and_permissions,
)
from backend.app.core.authorization import (
    SystemPermission,
    SystemRole,
    has_authenticated_role,
    has_permission,
)
from backend.app.core.config import get_settings
from backend.app.core.errors import AppException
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
from backend.app.models.classroom import ClassroomSessionStatus
from backend.app.schemas.classroom import (
    ClassroomChatMessageCreate,
    ClassroomChatMessageResponse,
    ClassroomMediaStateUpdate,
    ClassroomParticipantResponse,
    ClassroomSessionCreate,
    ClassroomSessionDetailResponse,
    ClassroomSessionListResponse,
    ClassroomSessionResponse,
    ClassroomSessionUpdate,
    ClassroomSignalBatchCreate,
    ClassroomSignalPollResponse,
    ClassroomSignalSendResponse,
)
from backend.app.services.classroom_realtime import classroom_realtime_manager
from backend.app.services.classroom_service import ClassroomService

logger = logging.getLogger(__name__)

router = APIRouter()

require_teacher_course_update = require_role_and_permissions(
    (SystemRole.TEACHER, SystemRole.ADMIN), (SystemPermission.COURSE_UPDATE,)
)
require_auth_course_read = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.TEACHER, SystemRole.USER, SystemRole.ADMIN),
    (SystemPermission.COURSE_READ,),
)

_SIGNALING_EVENTS = frozenset(
    {
        "webrtc_offer",
        "webrtc_answer",
        "webrtc_ice_candidate",
        "webrtc_request_offer",
    }
)


@router.post(
    "/sessions",
    response_model=ClassroomSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create or schedule an online classroom session",
    dependencies=[Depends(require_teacher_course_update)],
)
async def create_classroom_session(
    payload: ClassroomSessionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionResponse:
    """Create an instant room or scheduled upcoming classroom session."""
    return await service.create_session(user=current_user, payload=payload)


@router.get(
    "/sessions",
    response_model=ClassroomSessionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List online classroom sessions accessible to the caller",
    dependencies=[Depends(require_auth_course_read)],
)
async def list_classroom_sessions(
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
    class_id: uuid.UUID | None = Query(default=None),
    status_filter: ClassroomSessionStatus | None = Query(default=None, alias="status"),
    scope: str = Query(default="all", pattern="^(all|teacher|student)$"),
) -> ClassroomSessionListResponse:
    """List live, upcoming, and historical classroom sessions for caller."""
    return await service.list_sessions(
        user=current_user,
        class_id=class_id,
        status_filter=status_filter,
        scope=scope,
    )


@router.get(
    "/sessions/by-code/{room_code}",
    response_model=ClassroomSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Look up an online classroom session by invite code",
    dependencies=[Depends(require_auth_course_read)],
)
async def get_classroom_session_by_code(
    room_code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionDetailResponse:
    """Resolve room invite code and verify class membership before returning details."""
    return await service.get_session_by_code(
        user=current_user,
        room_code=room_code,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=ClassroomSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get classroom session details, participants, and chat history",
    dependencies=[Depends(require_auth_course_read)],
)
async def get_classroom_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionDetailResponse:
    """Retrieve classroom room metadata, participants, chat, and ICE settings."""
    return await service.get_session_detail(
        user=current_user,
        session_id=session_id,
    )


@router.patch(
    "/sessions/{session_id}",
    response_model=ClassroomSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Update scheduled/waiting classroom session",
    dependencies=[Depends(require_teacher_course_update)],
)
async def update_classroom_session(
    session_id: uuid.UUID,
    payload: ClassroomSessionUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionResponse:
    """Edit title, schedule, or participant media permissions for a room."""
    return await service.update_session(
        user=current_user,
        session_id=session_id,
        payload=payload,
    )


@router.post(
    "/sessions/{session_id}/lobby",
    response_model=ClassroomSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Enter waiting lobby of an online classroom session",
    dependencies=[Depends(require_auth_course_read)],
)
async def enter_classroom_lobby(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionDetailResponse:
    """Mark caller as waiting in the pre-join classroom lobby."""
    return await service.enter_lobby(user=current_user, session_id=session_id)


@router.post(
    "/sessions/{session_id}/start",
    response_model=ClassroomSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Start a scheduled or lobby classroom session",
    dependencies=[Depends(require_teacher_course_update)],
)
async def start_classroom_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionDetailResponse:
    """Transition a classroom session to LIVE state (host/admin only)."""
    return await service.start_session(user=current_user, session_id=session_id)


@router.post(
    "/sessions/{session_id}/join",
    response_model=ClassroomSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Join an online classroom session",
    dependencies=[Depends(require_auth_course_read)],
)
async def join_classroom_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
    payload: ClassroomMediaStateUpdate | None = None,
) -> ClassroomSessionDetailResponse:
    """Join an active classroom room as host or enrolled participant."""
    return await service.join_session(
        user=current_user,
        session_id=session_id,
        media_state=payload,
    )


@router.patch(
    "/sessions/{session_id}/media-state",
    response_model=ClassroomParticipantResponse,
    status_code=status.HTTP_200_OK,
    summary="Update caller microphone, camera, and screen share status",
    dependencies=[Depends(require_auth_course_read)],
)
async def update_classroom_media_state(
    session_id: uuid.UUID,
    payload: ClassroomMediaStateUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomParticipantResponse:
    """Synchronize caller's active media flags with room policy validation."""
    return await service.update_media_state(
        user=current_user,
        session_id=session_id,
        payload=payload,
    )


@router.post(
    "/sessions/{session_id}/leave",
    response_model=ClassroomSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Leave an online classroom session",
    dependencies=[Depends(require_auth_course_read)],
)
async def leave_classroom_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionDetailResponse:
    """Mark caller as LEFT and clear active media flags."""
    return await service.leave_session(user=current_user, session_id=session_id)


@router.post(
    "/sessions/{session_id}/end",
    response_model=ClassroomSessionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="End an online classroom session for all participants",
    dependencies=[Depends(require_teacher_course_update)],
)
async def end_classroom_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionDetailResponse:
    """Host terminates a classroom session and disconnects all active participants."""
    return await service.end_session(user=current_user, session_id=session_id)


@router.post(
    "/sessions/{session_id}/cancel",
    response_model=ClassroomSessionResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel an upcoming or lobby classroom session",
    dependencies=[Depends(require_teacher_course_update)],
)
async def cancel_classroom_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSessionResponse:
    """Cancel a scheduled/lobby session before it finishes."""
    return await service.cancel_session(user=current_user, session_id=session_id)


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an online classroom session",
    dependencies=[Depends(require_teacher_course_update)],
)
async def delete_classroom_session(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> None:
    """Permanently delete a classroom session managed by the caller or admin."""
    await service.delete_session(user=current_user, session_id=session_id)


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[ClassroomChatMessageResponse],
    status_code=status.HTTP_200_OK,
    summary="List chat history for a classroom session",
    dependencies=[Depends(require_auth_course_read)],
)
async def list_classroom_messages(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> list[ClassroomChatMessageResponse]:
    """List persisted classroom chat messages."""
    return await service.list_messages(user=current_user, session_id=session_id)


@router.post(
    "/sessions/{session_id}/messages",
    response_model=ClassroomChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Post a message to classroom chat",
    dependencies=[Depends(require_auth_course_read)],
)
async def send_classroom_message(
    session_id: uuid.UUID,
    payload: ClassroomChatMessageCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomChatMessageResponse:
    """Persist and broadcast an in-room chat message."""
    return await service.send_message(
        user=current_user,
        session_id=session_id,
        payload=payload,
    )


@router.post(
    "/sessions/{session_id}/signals",
    response_model=ClassroomSignalSendResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit classroom WebRTC signaling events over HTTP fallback",
    dependencies=[Depends(require_auth_course_read)],
)
async def send_classroom_signals(
    session_id: uuid.UUID,
    payload: ClassroomSignalBatchCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
) -> ClassroomSignalSendResponse:
    """Persist and relay WebRTC signaling events for serverless fallback."""
    return await service.send_signals(
        user=current_user,
        session_id=session_id,
        payload=payload,
    )


@router.get(
    "/sessions/{session_id}/signals",
    response_model=ClassroomSignalPollResponse,
    status_code=status.HTTP_200_OK,
    summary="Poll classroom WebRTC signaling events over HTTP fallback",
    dependencies=[Depends(require_auth_course_read)],
)
async def poll_classroom_signals(
    session_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[ClassroomService, Depends(get_classroom_service)],
    after_id: int | None = Query(default=None, ge=0),
) -> ClassroomSignalPollResponse:
    """Fetch pending WebRTC signaling events and active peer IDs."""
    return await service.poll_signals(
        user=current_user,
        session_id=session_id,
        after_id=after_id,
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


@router.websocket("/ws/{session_id}")
async def classroom_signaling_websocket(
    websocket: WebSocket,
    session_id: uuid.UUID,
    token: str | None = Query(default=None),
    jwt_svc: JWTService = Depends(get_jwt_service),
    redis_svc: RedisService = Depends(get_redis_service),
) -> None:
    """Dedicated classroom WebRTC signaling & room events WebSocket.

    Maintains short-lived DB transaction during handshake only, releasing DB pool
    connections before `websocket.accept()`.
    """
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

    is_manager = False
    user_name = ""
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
            if (
                not user
                or not has_authenticated_role(user)
                or not has_permission(user, SystemPermission.COURSE_READ)
            ):
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return

            user_name = user.full_name or user.email
            service = ClassroomService(session=handshake_db)
            _, is_manager = await service.verify_ws_access(
                user=user,
                session_id=session_id,
            )
            if handshake_db.in_transaction():
                await handshake_db.rollback()
    except AppException:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    except Exception:
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return

    await websocket.accept()
    existing_peers = await classroom_realtime_manager.connect(
        session_id=session_id,
        user_id=user_id,
        websocket=websocket,
    )

    try:
        # Notify existing peers BEFORE sending `connected` so they process
        # peer_online before a newly reloaded offerer sends its first offer.
        await classroom_realtime_manager.broadcast_to_room(
            session_id,
            {
                "event": "peer_online",
                "session_id": str(session_id),
                "user_id": str(user_id),
                "user_name": user_name,
                "room_role": "HOST" if is_manager else "PARTICIPANT",
            },
            exclude_user_id=user_id,
        )
        await websocket.send_json(
            {
                "event": "connected",
                "session_id": str(session_id),
                "user_id": str(user_id),
                "room_role": "HOST" if is_manager else "PARTICIPANT",
                "peer_user_ids": [str(pid) for pid in existing_peers],
                "signaling_transport": (
                    ws_settings.preferred_classroom_signaling_transport
                ),
            }
        )

        while True:
            raw_msg = await websocket.receive_text()
            try:
                data = json.loads(raw_msg)
            except json.JSONDecodeError:
                continue

            if not isinstance(data, dict):
                continue

            msg_type = str(data.get("type") or data.get("event") or "")
            if msg_type == "ping":
                await classroom_realtime_manager.touch_presence(session_id, user_id)
                await websocket.send_json({"event": "pong"})
                continue

            if msg_type == "sync_peers":
                peers = await classroom_realtime_manager.list_connected_user_ids(
                    session_id
                )
                await websocket.send_json(
                    {
                        "event": "peers_synced",
                        "session_id": str(session_id),
                        "peer_user_ids": [str(pid) for pid in peers if pid != user_id],
                    }
                )
                continue

            if msg_type in _SIGNALING_EVENTS:
                target_raw = data.get("target_user_id")
                try:
                    target_uid = uuid.UUID(str(target_raw))
                except (ValueError, TypeError):
                    continue
                if target_uid == user_id:
                    continue
                await classroom_realtime_manager.send_to_user(
                    session_id=session_id,
                    target_user_id=target_uid,
                    payload={
                        "event": msg_type,
                        "session_id": str(session_id),
                        "from_user_id": str(user_id),
                        "from_user_name": user_name,
                        "payload": data.get("payload"),
                    },
                )
    except WebSocketDisconnect:
        pass
    finally:
        became_empty = await classroom_realtime_manager.disconnect(
            session_id=session_id,
            user_id=user_id,
            websocket=websocket,
        )
        if became_empty:
            await classroom_realtime_manager.broadcast_to_room(
                session_id,
                {
                    "event": "peer_offline",
                    "session_id": str(session_id),
                    "user_id": str(user_id),
                },
                exclude_user_id=user_id,
            )
