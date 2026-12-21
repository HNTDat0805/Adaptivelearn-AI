"""Pydantic V2 schemas for Online Classroom Sessions & WebRTC Signaling."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.classroom import (
    ClassroomParticipantRole,
    ClassroomParticipantStatus,
    ClassroomRoomMode,
    ClassroomSessionStatus,
)


class ClassroomMediaCapabilities(BaseModel):
    """Honest runtime description of server-backed classroom media capabilities."""

    signaling_available: bool = True
    transport_mode: str = ClassroomRoomMode.WEBRTC_P2P_MESH.value
    has_stun_turn: bool = False
    has_turn: bool = False
    has_sfu: bool = False
    signaling_transport: Literal["websocket", "http_polling"] = "websocket"
    recommended_max_participants: int = 6


ClassroomSignalType = Literal[
    "peer_online",
    "peer_offline",
    "peer_heartbeat",
    "webrtc_offer",
    "webrtc_answer",
    "webrtc_ice_candidate",
    "webrtc_request_offer",
]


class ClassroomSignalCreateItem(BaseModel):
    """Single WebRTC signaling event submitted over HTTP fallback transport."""

    model_config = ConfigDict(extra="forbid")

    signal_type: ClassroomSignalType
    target_user_id: uuid.UUID | None = None
    payload: Any = None


class ClassroomSignalBatchCreate(BaseModel):
    """Batch of WebRTC signaling events submitted over HTTP fallback transport."""

    model_config = ConfigDict(extra="forbid")

    signals: list[ClassroomSignalCreateItem] = Field(min_length=1, max_length=50)


class ClassroomSignalItemResponse(BaseModel):
    """Normalized signaling event returned by HTTP polling relay."""

    id: int
    event: str
    session_id: uuid.UUID
    from_user_id: uuid.UUID
    from_user_name: str
    target_user_id: uuid.UUID | None = None
    payload: Any = None
    created_at: datetime


class ClassroomSignalPollResponse(BaseModel):
    """Cursor-based polling response for HTTP signaling relay."""

    latest_id: int
    peer_user_ids: list[uuid.UUID] = Field(default_factory=list)
    signals: list[ClassroomSignalItemResponse] = Field(default_factory=list)


class ClassroomSignalSendResponse(BaseModel):
    """Acknowledgement returned when HTTP signaling events are persisted."""

    accepted: int
    latest_id: int
    peer_user_ids: list[uuid.UUID] = Field(default_factory=list)


class ClassroomIceServer(BaseModel):
    """WebRTC ICE server configuration item (STUN/TURN)."""

    urls: str | list[str]
    username: str | None = None
    credential: str | None = None


class ClassroomSessionCreate(BaseModel):
    """Request payload to create an instant or scheduled classroom session."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    class_id: uuid.UUID
    title: str | None = Field(
        default=None,
        max_length=255,
        description="Optional session title; defaults to class name when omitted",
    )
    description: str | None = Field(default=None, max_length=2000)
    room_mode: ClassroomRoomMode = ClassroomRoomMode.WEBRTC_P2P_MESH
    scheduled_start_at: datetime | None = None
    start_immediately: bool = False
    allow_student_mic: bool = True
    allow_student_camera: bool = True
    allow_screen_share: bool = False


class ClassroomSessionUpdate(BaseModel):
    """Request payload to update a scheduled or waiting classroom session."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=2000)
    scheduled_start_at: datetime | None = None
    allow_student_mic: bool | None = None
    allow_student_camera: bool | None = None
    allow_screen_share: bool | None = None


class ClassroomMediaStateUpdate(BaseModel):
    """Request payload for updating caller's media device state in room."""

    model_config = ConfigDict(extra="forbid")

    mic_enabled: bool = False
    camera_enabled: bool = False
    screen_sharing: bool = False


class ClassroomChatMessageCreate(BaseModel):
    """Request payload to send an in-room classroom chat message."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    message_text: str = Field(min_length=1, max_length=2000)


class ClassroomChatMessageResponse(BaseModel):
    """Serialized in-room chat message."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    sender_id: uuid.UUID
    sender_name: str
    sender_room_role: ClassroomParticipantRole
    message_text: str
    created_at: datetime


class ClassroomParticipantResponse(BaseModel):
    """Participant state in classroom lobby/active meeting."""

    id: uuid.UUID
    session_id: uuid.UUID
    user_id: uuid.UUID
    full_name: str
    email: str
    room_role: ClassroomParticipantRole
    participant_status: ClassroomParticipantStatus
    mic_enabled: bool
    camera_enabled: bool
    screen_sharing: bool
    joined_at: datetime | None = None
    left_at: datetime | None = None


class ClassroomSessionResponse(BaseModel):
    """Summary/standard representation of an online classroom session."""

    id: uuid.UUID
    class_id: uuid.UUID
    class_name: str
    course_id: uuid.UUID
    course_title: str
    host_id: uuid.UUID
    host_name: str
    title: str
    description: str | None = None
    room_code: str
    room_mode: ClassroomRoomMode
    status: ClassroomSessionStatus
    scheduled_start_at: datetime | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    allow_student_mic: bool
    allow_student_camera: bool
    allow_screen_share: bool
    active_participants_count: int = 0
    caller_can_manage: bool = False
    ice_servers: list[dict[str, Any]] = Field(default_factory=list)
    media_capabilities: ClassroomMediaCapabilities
    created_at: datetime
    updated_at: datetime


class ClassroomAttentionNoticeResponse(BaseModel):
    """Compact non-accusatory contextual notice pushed to room host."""

    alert_id: uuid.UUID
    classroom_session_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    alert_type: str
    signal_type: str
    severity: str
    status: str
    title: str
    message: str
    occurred_at: datetime
    recovered: bool = False
    recovered_at: datetime | None = None
    monitoring_session_id: uuid.UUID | None = None
    duration_seconds: float | None = None
    occurrence_count: int | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    evidence_summary: str | None = None
    source_observation_ids: list[str] = Field(default_factory=list)


class ClassroomMonitoringSummaryResponse(BaseModel):
    """Compact neutral background monitoring summary attached to classroom sessions."""

    classroom_session_id: uuid.UUID
    monitored_students_count: int = 0
    active_sessions_count: int = 0
    total_signals: int = 0
    attention_notices_count: int = 0
    observation_status_breakdown: dict[str, int] = Field(default_factory=dict)
    disclaimer: str = (
        "Tín hiệu quan sát qua camera chỉ hỗ trợ giảng viên xem xét, không đo "
        "trực tiếp mức độ chú ý và không phải kết luận vi phạm hay đánh giá điểm số."
    )


class ClassroomSessionDetailResponse(ClassroomSessionResponse):
    """Detailed room payload including participants, chat, and AI state."""

    participants: list[ClassroomParticipantResponse] = Field(default_factory=list)
    messages: list[ClassroomChatMessageResponse] = Field(default_factory=list)
    caller_monitoring_session_id: uuid.UUID | None = None
    attention_notices: list[ClassroomAttentionNoticeResponse] = Field(
        default_factory=list
    )
    monitoring_summary: ClassroomMonitoringSummaryResponse | None = None


class ClassroomSessionListResponse(BaseModel):
    """List wrapper for classroom sessions."""

    items: list[ClassroomSessionResponse]
    total: int
