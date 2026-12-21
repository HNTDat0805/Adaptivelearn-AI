"""Business logic service for Online Classroom Sessions & WebRTC Signaling."""

from __future__ import annotations

import json
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.authorization import can_manage_class, is_admin
from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.app.models.auth import User
from backend.app.models.classroom import (
    ClassroomChatMessage,
    ClassroomParticipant,
    ClassroomParticipantRole,
    ClassroomParticipantStatus,
    ClassroomRoomMode,
    ClassroomSession,
    ClassroomSessionStatus,
)
from backend.app.models.course import Class
from backend.app.models.monitoring import CameraState
from backend.app.repositories.classroom_repository import ClassroomRepository
from backend.app.repositories.monitoring_repository import MonitoringRepository
from backend.app.schemas.classroom import (
    ClassroomAttentionNoticeResponse,
    ClassroomChatMessageCreate,
    ClassroomChatMessageResponse,
    ClassroomMediaCapabilities,
    ClassroomMediaStateUpdate,
    ClassroomMonitoringSummaryResponse,
    ClassroomParticipantResponse,
    ClassroomSessionCreate,
    ClassroomSessionDetailResponse,
    ClassroomSessionListResponse,
    ClassroomSessionResponse,
    ClassroomSessionUpdate,
    ClassroomSignalBatchCreate,
    ClassroomSignalItemResponse,
    ClassroomSignalPollResponse,
    ClassroomSignalSendResponse,
)
from backend.app.services.classroom_realtime import (
    ClassroomRealtimeManager,
    classroom_realtime_manager,
)
from backend.app.services.monitoring.service import MonitoringService
from backend.app.services.webrtc_ice import (
    ice_servers_have_turn,
    resolve_webrtc_ice_servers,
)


def _generate_room_code() -> str:
    """Generate a concise uppercase invite code (e.g. RM-4A9F2C10)."""
    return f"RM-{secrets.token_hex(4).upper()}"


def _map_participant(p: ClassroomParticipant) -> ClassroomParticipantResponse:
    return ClassroomParticipantResponse(
        id=p.id,
        session_id=p.session_id,
        user_id=p.user_id,
        full_name=(
            (p.user.full_name or p.user.email) if p.user else "Thành viên lớp học"
        ),
        email=p.user.email if p.user else "",
        room_role=ClassroomParticipantRole(p.room_role),
        participant_status=ClassroomParticipantStatus(p.participant_status),
        mic_enabled=p.mic_enabled,
        camera_enabled=p.camera_enabled,
        screen_sharing=p.screen_sharing,
        joined_at=p.joined_at,
        left_at=p.left_at,
    )


class ClassroomService:
    """Domain orchestrator for virtual classroom lifecycle, chat, and signaling."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        settings: Settings | None = None,
        realtime: ClassroomRealtimeManager = classroom_realtime_manager,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._repo = ClassroomRepository(session)
        self._realtime = realtime

    def _build_media_capabilities(
        self,
        *,
        ice_servers: list[dict[str, Any]] | None = None,
    ) -> ClassroomMediaCapabilities:
        resolved = (
            ice_servers
            if ice_servers is not None
            else self._settings.webrtc_ice_servers_parsed
        )
        return ClassroomMediaCapabilities(
            signaling_available=True,
            transport_mode=ClassroomRoomMode.WEBRTC_P2P_MESH.value,
            has_stun_turn=len(resolved) > 0,
            has_turn=(
                ice_servers_have_turn(resolved)
                if ice_servers is not None
                else self._settings.webrtc_has_turn
            ),
            has_sfu=False,
            signaling_transport=self._settings.preferred_classroom_signaling_transport,
            recommended_max_participants=6,
        )

    def _serialize_session(
        self,
        session_obj: ClassroomSession,
        *,
        caller: User,
        ice_servers: list[dict[str, Any]] | None = None,
    ) -> ClassroomSessionResponse:
        cls = session_obj.class_
        course = cls.course if cls else None
        active_count = sum(
            1
            for p in (session_obj.participants or [])
            if p.participant_status == ClassroomParticipantStatus.JOINED.value
        )
        can_manage = session_obj.host_id == caller.id
        resolved_ice = (
            ice_servers
            if ice_servers is not None
            else self._settings.webrtc_ice_servers_parsed
        )
        return ClassroomSessionResponse(
            id=session_obj.id,
            class_id=session_obj.class_id,
            class_name=cls.name if cls else "",
            course_id=cls.course_id if cls else session_obj.class_id,
            course_title=course.title if course else "",
            host_id=session_obj.host_id,
            host_name=(
                (session_obj.host.full_name or session_obj.host.email)
                if session_obj.host
                else "Giảng viên"
            ),
            title=session_obj.title,
            description=session_obj.description,
            room_code=session_obj.room_code,
            room_mode=ClassroomRoomMode(session_obj.room_mode),
            status=ClassroomSessionStatus(session_obj.status),
            scheduled_start_at=session_obj.scheduled_start_at,
            started_at=session_obj.started_at,
            ended_at=session_obj.ended_at,
            allow_student_mic=session_obj.allow_student_mic,
            allow_student_camera=session_obj.allow_student_camera,
            allow_screen_share=session_obj.allow_screen_share,
            active_participants_count=active_count,
            caller_can_manage=can_manage,
            ice_servers=resolved_ice,
            media_capabilities=self._build_media_capabilities(ice_servers=resolved_ice),
            created_at=session_obj.created_at,
            updated_at=session_obj.updated_at,
        )

    def _serialize_detail(
        self,
        session_obj: ClassroomSession,
        *,
        caller: User,
        caller_monitoring_session_id: uuid.UUID | None = None,
        attention_notices: list[ClassroomAttentionNoticeResponse] | None = None,
        monitoring_summary: ClassroomMonitoringSummaryResponse | None = None,
        ice_servers: list[dict[str, Any]] | None = None,
    ) -> ClassroomSessionDetailResponse:
        base = self._serialize_session(
            session_obj,
            caller=caller,
            ice_servers=ice_servers,
        )
        return ClassroomSessionDetailResponse(
            **base.model_dump(),
            participants=[
                _map_participant(p) for p in (session_obj.participants or [])
            ],
            messages=[
                ClassroomChatMessageResponse.model_validate(m)
                for m in (session_obj.chat_messages or [])
            ],
            caller_monitoring_session_id=caller_monitoring_session_id,
            attention_notices=attention_notices or [],
            monitoring_summary=monitoring_summary,
        )

    async def _enrich_detail(
        self,
        session_obj: ClassroomSession,
        *,
        caller: User,
        is_manager: bool,
        monitoring_session_id: uuid.UUID | None = None,
    ) -> ClassroomSessionDetailResponse:
        """Attach role-appropriate background monitoring state cleanly."""
        mon_id = monitoring_session_id
        notices: list[ClassroomAttentionNoticeResponse] = []
        summary: ClassroomMonitoringSummaryResponse | None = None

        if (
            not is_manager
            and mon_id is None
            and session_obj.status == ClassroomSessionStatus.LIVE.value
        ):
            active_mon = await MonitoringRepository(
                self._session
            ).get_active_session_by_classroom_student(session_obj.id, caller.id)
            if active_mon is not None:
                mon_id = active_mon.id

        if is_manager:
            mon_svc = MonitoringService(self._session, settings=self._settings)
            notices, summary = await mon_svc.get_classroom_monitoring_insights(
                classroom_session_id=session_obj.id,
                class_id=session_obj.class_id,
                include_notices=True,
                include_summary=(
                    session_obj.status == ClassroomSessionStatus.ENDED.value
                ),
            )

        ice_servers = await resolve_webrtc_ice_servers(
            self._settings, user_id=str(caller.id)
        )
        return self._serialize_detail(
            session_obj,
            caller=caller,
            caller_monitoring_session_id=mon_id,
            attention_notices=notices,
            monitoring_summary=summary,
            ice_servers=ice_servers,
        )

    async def _require_class_management(
        self,
        *,
        user: User,
        class_id: uuid.UUID,
    ) -> Class:
        cls = await self._repo.get_class_with_relations(class_id)
        if cls is None:
            raise NotFoundError(f"Class {class_id} not found")
        if not can_manage_class(user, cls):
            raise ForbiddenError(
                message="You are not authorized to manage classrooms for this class",
                code="CLASSROOM_MANAGE_DENIED",
            )
        return cls

    async def _require_session_access(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
        require_manager: bool = False,
        allow_admin_or_class_manager: bool = False,
    ) -> tuple[ClassroomSession, bool]:
        session_obj = await self._repo.get_session_by_id(session_id)
        if session_obj is None:
            raise NotFoundError(f"Classroom session {session_id} not found")
        cls = session_obj.class_
        if cls is None:
            raise NotFoundError(f"Class {session_obj.class_id} not found")

        is_room_host = session_obj.host_id == user.id
        has_management_override = is_room_host or can_manage_class(user, cls)
        if require_manager:
            allowed = (
                has_management_override
                if allow_admin_or_class_manager
                else is_room_host
            )
            if not allowed:
                raise ForbiddenError(
                    message=(
                        "Only the room creator can host or control this session"
                        if not allow_admin_or_class_manager
                        else (
                            "Only the class teacher or administrator "
                            "can manage this room"
                        )
                    ),
                    code="CLASSROOM_MANAGE_DENIED",
                )
            if allow_admin_or_class_manager:
                return session_obj, is_room_host
        if not is_room_host:
            enrolled = await self._repo.is_student_enrolled(
                class_id=session_obj.class_id,
                user_id=user.id,
            )
            if not enrolled:
                raise ForbiddenError(
                    message=(
                        "Chỉ học viên của lớp học này mới được "
                        "tham gia buổi học trực tuyến."
                    ),
                    code="CLASSROOM_ACCESS_DENIED",
                )
        return session_obj, is_room_host

    async def verify_ws_access(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> tuple[ClassroomSession, bool]:
        """Authorize WebSocket signaling access before accepting the socket."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
            require_manager=False,
        )
        if session_obj.status in (
            ClassroomSessionStatus.ENDED.value,
            ClassroomSessionStatus.CANCELLED.value,
        ):
            raise ConflictError(
                message="Classroom session has already ended or been cancelled",
                code="CLASSROOM_SESSION_CLOSED",
            )
        return session_obj, is_manager

    async def create_session(
        self,
        *,
        user: User,
        payload: ClassroomSessionCreate,
    ) -> ClassroomSessionResponse:
        """Create an instant room (LOBBY/LIVE) or a scheduled future session."""
        cls = await self._require_class_management(user=user, class_id=payload.class_id)

        now = datetime.now(UTC)
        scheduled_at = self._repo.ensure_utc(payload.scheduled_start_at)
        if payload.start_immediately:
            initial_status = ClassroomSessionStatus.LIVE.value
            started_at: datetime | None = now
        elif scheduled_at is not None:
            initial_status = ClassroomSessionStatus.SCHEDULED.value
            started_at = None
        else:
            initial_status = ClassroomSessionStatus.LOBBY.value
            started_at = None

        resolved_title = (
            payload.title.strip()
            if payload.title and payload.title.strip()
            else f"Buổi học trực tuyến — {cls.name}"
        )

        created = await self._repo.create_session(
            ClassroomSession(
                class_id=cls.id,
                host_id=user.id,
                title=resolved_title,
                description=payload.description,
                room_code=_generate_room_code(),
                room_mode=payload.room_mode.value,
                status=initial_status,
                scheduled_start_at=scheduled_at,
                started_at=started_at,
                allow_student_mic=payload.allow_student_mic,
                allow_student_camera=payload.allow_student_camera,
                allow_screen_share=payload.allow_screen_share,
            )
        )
        await self._session.commit()
        ice_servers = await resolve_webrtc_ice_servers(
            self._settings, user_id=str(user.id)
        )
        return self._serialize_session(created, caller=user, ice_servers=ice_servers)

    async def list_sessions(
        self,
        *,
        user: User,
        class_id: uuid.UUID | None = None,
        status_filter: ClassroomSessionStatus | None = None,
        scope: str = "all",
    ) -> ClassroomSessionListResponse:
        """List classroom sessions visible to the authenticated user."""
        if class_id is not None:
            cls = await self._repo.get_class_with_relations(class_id)
            if cls is None:
                raise NotFoundError(f"Class {class_id} not found")
            if not can_manage_class(user, cls):
                enrolled = await self._repo.is_student_enrolled(
                    class_id=class_id,
                    user_id=user.id,
                )
                if not enrolled:
                    raise ForbiddenError(
                        message="Not authorized to list sessions for this class",
                        code="CLASSROOM_ACCESS_DENIED",
                    )
            sessions = await self._repo.list_sessions(
                class_id=class_id,
                status_filter=status_filter.value if status_filter else None,
            )
        elif is_admin(user):
            sessions = await self._repo.list_sessions(
                status_filter=status_filter.value if status_filter else None,
            )
        else:
            include_managed = scope in ("all", "teacher")
            include_enrolled = scope in ("all", "student")
            accessible_class_ids = await self._repo.list_accessible_class_ids_for_user(
                user_id=user.id,
                include_managed=include_managed,
                include_enrolled=include_enrolled,
            )
            sessions = await self._repo.list_sessions(
                class_ids=accessible_class_ids,
                status_filter=status_filter.value if status_filter else None,
            )

        ice_servers = await resolve_webrtc_ice_servers(
            self._settings, user_id=str(user.id)
        )
        items = [
            self._serialize_session(s, caller=user, ice_servers=ice_servers)
            for s in sessions
        ]
        return ClassroomSessionListResponse(items=items, total=len(items))

    async def get_session_detail(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> ClassroomSessionDetailResponse:
        """Get full room metadata, participants, chat messages, and monitoring state."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
        )
        return await self._enrich_detail(
            session_obj,
            caller=user,
            is_manager=is_manager,
        )

    async def get_session_by_code(
        self,
        *,
        user: User,
        room_code: str,
    ) -> ClassroomSessionDetailResponse:
        """Resolve a classroom session by invite room_code with RBAC check."""
        session_obj = await self._repo.get_session_by_code(room_code)
        if session_obj is None:
            raise NotFoundError(f"Classroom with code '{room_code}' not found")
        verified, is_manager = await self._require_session_access(
            user=user,
            session_id=session_obj.id,
        )
        return await self._enrich_detail(
            verified,
            caller=user,
            is_manager=is_manager,
        )

    async def update_session(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
        payload: ClassroomSessionUpdate,
    ) -> ClassroomSessionResponse:
        """Update schedule, title, or media permissions for an open/scheduled room."""
        session_obj, _ = await self._require_session_access(
            user=user,
            session_id=session_id,
            require_manager=True,
        )
        if session_obj.status in (
            ClassroomSessionStatus.ENDED.value,
            ClassroomSessionStatus.CANCELLED.value,
        ):
            raise ConflictError(
                message="Cannot edit an ended or cancelled classroom session",
                code="CLASSROOM_SESSION_CLOSED",
            )

        if payload.title is not None:
            session_obj.title = payload.title
        if payload.description is not None:
            session_obj.description = payload.description
        if payload.scheduled_start_at is not None:
            session_obj.scheduled_start_at = self._repo.ensure_utc(
                payload.scheduled_start_at
            )
        if payload.allow_student_mic is not None:
            session_obj.allow_student_mic = payload.allow_student_mic
        if payload.allow_student_camera is not None:
            session_obj.allow_student_camera = payload.allow_student_camera
        if payload.allow_screen_share is not None:
            session_obj.allow_screen_share = payload.allow_screen_share

        updated = await self._repo.save_session(session_obj)
        await self._session.commit()
        ice_servers = await resolve_webrtc_ice_servers(
            self._settings, user_id=str(user.id)
        )
        return self._serialize_session(updated, caller=user, ice_servers=ice_servers)

    async def enter_lobby(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> ClassroomSessionDetailResponse:
        """Register caller in the room waiting lobby."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
        )
        if session_obj.status in (
            ClassroomSessionStatus.ENDED.value,
            ClassroomSessionStatus.CANCELLED.value,
        ):
            raise ConflictError(
                message="Classroom session has ended or been cancelled",
                code="CLASSROOM_SESSION_CLOSED",
            )

        role = (
            ClassroomParticipantRole.HOST.value
            if is_manager
            else ClassroomParticipantRole.PARTICIPANT.value
        )
        await self._repo.upsert_participant(
            session_id=session_id,
            user_id=user.id,
            room_role=role,
            participant_status=ClassroomParticipantStatus.LOBBY.value,
        )
        refreshed = await self._repo.get_session_by_id(session_id) or session_obj
        await self._session.commit()
        ice_servers = await resolve_webrtc_ice_servers(
            self._settings, user_id=str(user.id)
        )
        return self._serialize_detail(refreshed, caller=user, ice_servers=ice_servers)

    async def start_session(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> ClassroomSessionDetailResponse:
        """Host starts a scheduled or lobby session, moving it to LIVE."""
        session_obj, _ = await self._require_session_access(
            user=user,
            session_id=session_id,
            require_manager=True,
        )
        if session_obj.status in (
            ClassroomSessionStatus.ENDED.value,
            ClassroomSessionStatus.CANCELLED.value,
        ):
            raise ConflictError(
                message="Cannot start an ended or cancelled classroom session",
                code="CLASSROOM_SESSION_CLOSED",
            )

        if session_obj.status != ClassroomSessionStatus.LIVE.value:
            session_obj.status = ClassroomSessionStatus.LIVE.value
            if session_obj.started_at is None:
                session_obj.started_at = datetime.now(UTC)
            session_obj = await self._repo.save_session(session_obj)

        await self._session.commit()
        await self._realtime.broadcast_to_room(
            session_id,
            {
                "event": "session_started",
                "session_id": str(session_id),
                "status": ClassroomSessionStatus.LIVE.value,
            },
        )
        ice_servers = await resolve_webrtc_ice_servers(
            self._settings, user_id=str(user.id)
        )
        return self._serialize_detail(session_obj, caller=user, ice_servers=ice_servers)

    async def join_session(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
        media_state: ClassroomMediaStateUpdate | None = None,
    ) -> ClassroomSessionDetailResponse:
        """Join an active classroom room as teacher/host or enrolled student."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
        )
        if session_obj.status in (
            ClassroomSessionStatus.ENDED.value,
            ClassroomSessionStatus.CANCELLED.value,
        ):
            raise ConflictError(
                message="Classroom session has ended or been cancelled",
                code="CLASSROOM_SESSION_CLOSED",
            )

        now = datetime.now(UTC)
        if session_obj.status != ClassroomSessionStatus.LIVE.value:
            if is_manager:
                session_obj.status = ClassroomSessionStatus.LIVE.value
                if session_obj.started_at is None:
                    session_obj.started_at = now
                session_obj = await self._repo.save_session(session_obj)
            else:
                raise ConflictError(
                    message=(
                        "Phòng học chưa bắt đầu. Vui lòng chờ giảng viên mở phòng."
                    ),
                    code="CLASSROOM_WAITING_FOR_HOST",
                )

        role = (
            ClassroomParticipantRole.HOST.value
            if is_manager
            else ClassroomParticipantRole.PARTICIPANT.value
        )
        mic = bool(media_state.mic_enabled) if media_state else False
        cam = bool(media_state.camera_enabled) if media_state else False
        screen = bool(media_state.screen_sharing) if media_state else False
        if not is_manager:
            if not session_obj.allow_student_mic:
                mic = False
            if not session_obj.allow_student_camera:
                cam = False
            if not session_obj.allow_screen_share:
                screen = False

        participant = await self._repo.upsert_participant(
            session_id=session_id,
            user_id=user.id,
            room_role=role,
            participant_status=ClassroomParticipantStatus.JOINED.value,
            mic_enabled=mic,
            camera_enabled=cam,
            screen_sharing=screen,
            joined_at=now,
        )
        refreshed = await self._repo.get_session_by_id(session_id) or session_obj
        await self._session.commit()

        mon_session_id: uuid.UUID | None = None
        if not is_manager:
            mon_svc = MonitoringService(self._session, settings=self._settings)
            mon_session = await mon_svc.start_session(
                classroom_session_id=session_id,
                student_id=user.id,
                camera_state=(
                    CameraState.CAMERA_STREAM_STARTED.value
                    if cam
                    else CameraState.CAMERA_DISABLED.value
                ),
            )
            mon_session_id = mon_session.id
            if not cam:
                await mon_svc.emit_classroom_camera_off_notice(
                    classroom_session_id=session_id,
                    student_id=user.id,
                    signal_value="camera_off_on_join",
                    monitoring_session_id=mon_session_id,
                )
            refreshed = await self._repo.get_session_by_id(session_id) or refreshed

        await self._realtime.broadcast_to_room(
            session_id,
            {
                "event": "participant_joined",
                "session_id": str(session_id),
                "participant": _map_participant(participant).model_dump(mode="json"),
            },
            exclude_user_id=user.id,
        )
        return await self._enrich_detail(
            refreshed,
            caller=user,
            is_manager=is_manager,
            monitoring_session_id=mon_session_id,
        )

    async def update_media_state(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
        payload: ClassroomMediaStateUpdate,
    ) -> ClassroomParticipantResponse:
        """Update caller's mic/camera/screen_sharing state with policy enforcement."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
        )
        if session_obj.status in (
            ClassroomSessionStatus.ENDED.value,
            ClassroomSessionStatus.CANCELLED.value,
        ):
            raise ConflictError(
                message="Classroom session has ended or been cancelled",
                code="CLASSROOM_SESSION_CLOSED",
            )

        if not is_manager:
            if payload.mic_enabled and not session_obj.allow_student_mic:
                raise ForbiddenError(
                    message="Teacher has disabled student microphones in this room",
                    code="CLASSROOM_MIC_DISABLED",
                )
            if payload.camera_enabled and not session_obj.allow_student_camera:
                raise ForbiddenError(
                    message="Teacher has disabled student cameras in this room",
                    code="CLASSROOM_CAMERA_DISABLED",
                )
            if payload.screen_sharing and not session_obj.allow_screen_share:
                raise ForbiddenError(
                    message="Screen sharing is restricted to the teacher in this room",
                    code="CLASSROOM_SCREEN_SHARE_DISABLED",
                )

        existing = await self._repo.get_participant(
            session_id=session_id,
            user_id=user.id,
        )
        current_status = (
            existing.participant_status
            if existing is not None
            else ClassroomParticipantStatus.LOBBY.value
        )
        role = (
            ClassroomParticipantRole.HOST.value
            if is_manager
            else ClassroomParticipantRole.PARTICIPANT.value
        )
        prev_camera_enabled = existing.camera_enabled if existing is not None else None
        updated = await self._repo.upsert_participant(
            session_id=session_id,
            user_id=user.id,
            room_role=role,
            participant_status=current_status,
            mic_enabled=payload.mic_enabled,
            camera_enabled=payload.camera_enabled,
            screen_sharing=payload.screen_sharing,
        )
        await self._session.commit()

        if not is_manager and session_obj.status == ClassroomSessionStatus.LIVE.value:
            if not payload.camera_enabled and (
                prev_camera_enabled is None or prev_camera_enabled
            ):
                await MonitoringService(
                    self._session, settings=self._settings
                ).record_classroom_camera_state_change(
                    classroom_session_id=session_id,
                    student_id=user.id,
                    camera_enabled=False,
                )
            elif payload.camera_enabled and (
                prev_camera_enabled is None or not prev_camera_enabled
            ):
                await MonitoringService(
                    self._session, settings=self._settings
                ).record_classroom_camera_state_change(
                    classroom_session_id=session_id,
                    student_id=user.id,
                    camera_enabled=True,
                )

        mapped = _map_participant(updated)
        await self._realtime.broadcast_to_room(
            session_id,
            {
                "event": "participant_media_updated",
                "session_id": str(session_id),
                "participant": mapped.model_dump(mode="json"),
            },
        )
        return mapped

    async def leave_session(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> ClassroomSessionDetailResponse:
        """Mark caller as LEFT from the classroom session."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
        )
        role = (
            ClassroomParticipantRole.HOST.value
            if is_manager
            else ClassroomParticipantRole.PARTICIPANT.value
        )
        now = datetime.now(UTC)
        participant = await self._repo.upsert_participant(
            session_id=session_id,
            user_id=user.id,
            room_role=role,
            participant_status=ClassroomParticipantStatus.LEFT.value,
            mic_enabled=False,
            camera_enabled=False,
            screen_sharing=False,
            left_at=now,
        )
        refreshed = await self._repo.get_session_by_id(session_id) or session_obj
        await self._session.commit()

        if not is_manager:
            await MonitoringService(
                self._session, settings=self._settings
            ).stop_classroom_student_session(
                classroom_session_id=session_id,
                student_id=user.id,
                reason="student_left_classroom",
            )
            refreshed = await self._repo.get_session_by_id(session_id) or refreshed

        await self._realtime.broadcast_to_room(
            session_id,
            {
                "event": "participant_left",
                "session_id": str(session_id),
                "participant": _map_participant(participant).model_dump(mode="json"),
            },
            exclude_user_id=user.id,
        )
        return await self._enrich_detail(
            refreshed,
            caller=user,
            is_manager=is_manager,
        )

    async def end_session(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> ClassroomSessionDetailResponse:
        """Host ends an active or waiting classroom session and stops monitoring."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
            require_manager=True,
        )
        if session_obj.status == ClassroomSessionStatus.CANCELLED.value:
            raise ConflictError(
                message="Cannot end a cancelled session",
                code="CLASSROOM_SESSION_CANCELLED",
            )

        now = datetime.now(UTC)
        session_obj.status = ClassroomSessionStatus.ENDED.value
        if session_obj.ended_at is None:
            session_obj.ended_at = now
        await self._repo.mark_all_participants_left(
            session_id=session_id,
            ended_at=now,
        )
        updated = await self._repo.save_session(session_obj)
        await self._session.commit()

        await MonitoringService(
            self._session, settings=self._settings
        ).stop_all_classroom_sessions(
            classroom_session_id=session_id,
            reason="classroom_session_ended",
        )
        updated = await self._repo.get_session_by_id(session_id) or updated

        await self._realtime.broadcast_to_room(
            session_id,
            {
                "event": "session_ended",
                "session_id": str(session_id),
                "ended_at": now.isoformat(),
            },
        )
        return await self._enrich_detail(
            updated,
            caller=user,
            is_manager=is_manager,
        )

    async def cancel_session(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> ClassroomSessionResponse:
        """Host cancels a scheduled/lobby session before it runs or completes."""
        session_obj, _ = await self._require_session_access(
            user=user,
            session_id=session_id,
            require_manager=True,
        )
        if session_obj.status in (
            ClassroomSessionStatus.LIVE.value,
            ClassroomSessionStatus.ENDED.value,
        ):
            raise ConflictError(
                message="Use end session for a LIVE or ENDED classroom session",
                code="CLASSROOM_CANNOT_CANCEL_ACTIVE",
            )
        if session_obj.status == ClassroomSessionStatus.CANCELLED.value:
            ice_servers = await resolve_webrtc_ice_servers(
                self._settings, user_id=str(user.id)
            )
            return self._serialize_session(
                session_obj, caller=user, ice_servers=ice_servers
            )

        session_obj.status = ClassroomSessionStatus.CANCELLED.value
        updated = await self._repo.save_session(session_obj)
        await self._session.commit()

        await MonitoringService(
            self._session, settings=self._settings
        ).stop_all_classroom_sessions(
            classroom_session_id=session_id,
            reason="classroom_session_cancelled",
        )
        updated = await self._repo.get_session_by_id(session_id) or updated

        await self._realtime.broadcast_to_room(
            session_id,
            {
                "event": "session_cancelled",
                "session_id": str(session_id),
            },
        )
        ice_servers = await resolve_webrtc_ice_servers(
            self._settings, user_id=str(user.id)
        )
        return self._serialize_session(updated, caller=user, ice_servers=ice_servers)

    async def delete_session(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> None:
        """Delete an online classroom session owned/managed by caller or admin."""
        session_obj, _ = await self._require_session_access(
            user=user,
            session_id=session_id,
            require_manager=True,
            allow_admin_or_class_manager=True,
        )
        if session_obj.status in (
            ClassroomSessionStatus.LIVE.value,
            ClassroomSessionStatus.LOBBY.value,
        ):
            await MonitoringService(
                self._session, settings=self._settings
            ).stop_all_classroom_sessions(
                classroom_session_id=session_id,
                reason="classroom_session_deleted",
            )
            await self._realtime.broadcast_to_room(
                session_id,
                {
                    "event": "session_ended",
                    "session_id": str(session_id),
                    "reason": "session_deleted",
                },
            )

        await self._repo.delete_session(session_obj)
        await self._session.commit()

    async def list_messages(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
    ) -> list[ClassroomChatMessageResponse]:
        """List persisted in-room chat messages for an authorized participant."""
        await self._require_session_access(user=user, session_id=session_id)
        msgs = await self._repo.list_chat_messages(session_id)
        return [ClassroomChatMessageResponse.model_validate(m) for m in msgs]

    async def send_message(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
        payload: ClassroomChatMessageCreate,
    ) -> ClassroomChatMessageResponse:
        """Persist and broadcast an in-room chat message."""
        session_obj, is_manager = await self._require_session_access(
            user=user,
            session_id=session_id,
        )
        if session_obj.status in (
            ClassroomSessionStatus.ENDED.value,
            ClassroomSessionStatus.CANCELLED.value,
        ):
            raise ValidationError(
                message="Cannot send chat messages in an ended or cancelled room"
            )

        role = (
            ClassroomParticipantRole.HOST.value
            if is_manager
            else ClassroomParticipantRole.PARTICIPANT.value
        )
        created = await self._repo.add_chat_message(
            ClassroomChatMessage(
                session_id=session_id,
                sender_id=user.id,
                sender_name=user.full_name or user.email,
                sender_room_role=role,
                message_text=payload.message_text,
            )
        )
        await self._session.commit()

        serialized = ClassroomChatMessageResponse.model_validate(created)
        await self._realtime.broadcast_to_room(
            session_id,
            {
                "event": "chat_message",
                "session_id": str(session_id),
                "message": serialized.model_dump(mode="json"),
            },
        )
        return serialized

    async def send_signals(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
        payload: ClassroomSignalBatchCreate,
    ) -> ClassroomSignalSendResponse:
        """Persist HTTP signaling events and bridge them to connected WS peers."""
        _, is_manager = await self.verify_ws_access(
            user=user,
            session_id=session_id,
        )
        user_name = user.full_name or user.email
        room_role = "HOST" if is_manager else "PARTICIPANT"

        filtered_items = [
            item for item in payload.signals if item.target_user_id != user.id
        ]
        persist_items: list[tuple[str, uuid.UUID | None, str | None]] = [
            (
                item.signal_type,
                item.target_user_id,
                json.dumps(item.payload) if item.payload is not None else None,
            )
            for item in filtered_items
        ]

        now = datetime.now(UTC)
        created_rows = await self._repo.create_signals(
            session_id=session_id,
            sender_id=user.id,
            items=persist_items,
        )
        await self._repo.prune_expired_signals(
            session_id=session_id,
            older_than=now - timedelta(seconds=180),
        )
        latest_id = await self._repo.get_latest_signal_id(session_id)
        db_peers = await self._repo.list_active_signal_peer_ids(
            session_id=session_id,
            exclude_user_id=user.id,
            since=now - timedelta(seconds=60),
        )
        await self._session.commit()

        # Best-effort bridge to any peers connected over WebSocket.
        for item in filtered_items:
            if item.signal_type == "peer_online":
                await self._realtime.broadcast_to_room(
                    session_id,
                    {
                        "event": "peer_online",
                        "session_id": str(session_id),
                        "user_id": str(user.id),
                        "user_name": user_name,
                        "room_role": room_role,
                    },
                    exclude_user_id=user.id,
                )
            elif item.signal_type == "peer_offline":
                await self._realtime.broadcast_to_room(
                    session_id,
                    {
                        "event": "peer_offline",
                        "session_id": str(session_id),
                        "user_id": str(user.id),
                    },
                    exclude_user_id=user.id,
                )
            elif (
                item.signal_type
                in (
                    "webrtc_offer",
                    "webrtc_answer",
                    "webrtc_ice_candidate",
                    "webrtc_request_offer",
                )
                and item.target_user_id is not None
            ):
                await self._realtime.send_to_user(
                    session_id=session_id,
                    target_user_id=item.target_user_id,
                    payload={
                        "event": item.signal_type,
                        "session_id": str(session_id),
                        "from_user_id": str(user.id),
                        "from_user_name": user_name,
                        "payload": item.payload,
                    },
                )

        ws_peers = await self._realtime.list_connected_user_ids(session_id)
        merged_peers = sorted(
            {pid for pid in (*db_peers, *ws_peers) if pid != user.id},
            key=str,
        )
        return ClassroomSignalSendResponse(
            accepted=len(created_rows),
            latest_id=latest_id,
            peer_user_ids=merged_peers,
        )

    async def poll_signals(
        self,
        *,
        user: User,
        session_id: uuid.UUID,
        after_id: int | None = None,
    ) -> ClassroomSignalPollResponse:
        """Poll pending HTTP signaling events and active peer IDs."""
        session_obj, _ = await self.verify_ws_access(
            user=user,
            session_id=session_id,
        )
        now = datetime.now(UTC)
        db_peers = await self._repo.list_active_signal_peer_ids(
            session_id=session_id,
            exclude_user_id=user.id,
            since=now - timedelta(seconds=60),
        )
        ws_peers = await self._realtime.list_connected_user_ids(session_id)
        merged_peers = sorted(
            {pid for pid in (*db_peers, *ws_peers) if pid != user.id},
            key=str,
        )

        if after_id is None:
            latest_id = await self._repo.get_latest_signal_id(session_id)
            return ClassroomSignalPollResponse(
                latest_id=latest_id,
                peer_user_ids=merged_peers,
                signals=[],
            )

        rows = await self._repo.list_signals_for_user(
            session_id=session_id,
            recipient_id=user.id,
            after_id=after_id,
            since=now - timedelta(seconds=90),
        )
        name_map: dict[uuid.UUID, str] = {}
        if session_obj.host:
            name_map[session_obj.host_id] = (
                session_obj.host.full_name or session_obj.host.email
            )
        for p in session_obj.participants or []:
            if p.user:
                name_map[p.user_id] = p.user.full_name or p.user.email

        items: list[ClassroomSignalItemResponse] = []
        for row in rows:
            parsed_payload: Any = None
            if row.payload_json is not None:
                try:
                    parsed_payload = json.loads(row.payload_json)
                except json.JSONDecodeError:
                    parsed_payload = None
            items.append(
                ClassroomSignalItemResponse(
                    id=row.id,
                    event=row.signal_type,
                    session_id=row.session_id,
                    from_user_id=row.sender_id,
                    from_user_name=name_map.get(row.sender_id, "Thành viên lớp học"),
                    target_user_id=row.target_user_id,
                    payload=parsed_payload,
                    created_at=row.created_at,
                )
            )

        next_cursor = rows[-1].id if rows else after_id

        return ClassroomSignalPollResponse(
            latest_id=next_cursor,
            peer_user_ids=merged_peers,
            signals=items,
        )
