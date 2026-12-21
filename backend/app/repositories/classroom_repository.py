"""Repository layer for Online Classroom Sessions, Participants, and Chat."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import delete, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.classroom import (
    ClassroomChatMessage,
    ClassroomParticipant,
    ClassroomParticipantStatus,
    ClassroomSession,
    ClassroomSignalMessage,
)
from backend.app.models.course import Class, Enrollment, EnrollmentStatus


class ClassroomRepository:
    """Data access operations for online classroom rooms and sessions."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_class_with_relations(self, class_id: uuid.UUID) -> Class | None:
        """Fetch class with its parent course and instructor."""
        stmt = (
            select(Class)
            .where(Class.id == class_id)
            .options(selectinload(Class.course), selectinload(Class.teacher))
        )
        return cast(Class | None, await self._session.scalar(stmt))

    async def is_student_enrolled(
        self,
        *,
        class_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> bool:
        """Return True if user holds an ACTIVE enrollment in class_id."""
        stmt = select(Enrollment.id).where(
            Enrollment.class_id == class_id,
            Enrollment.student_id == user_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        return (await self._session.scalar(stmt)) is not None

    async def get_enrolled_class_ids(self, user_id: uuid.UUID) -> list[uuid.UUID]:
        """Return all class IDs where user has an ACTIVE enrollment."""
        stmt = select(Enrollment.class_id).where(
            Enrollment.student_id == user_id,
            Enrollment.status == EnrollmentStatus.ACTIVE.value,
        )
        return list((await self._session.scalars(stmt)).all())

    async def create_session(
        self,
        classroom_session: ClassroomSession,
    ) -> ClassroomSession:
        """Persist a new classroom session."""
        self._session.add(classroom_session)
        await self._session.flush()
        return await self.get_session_by_id(classroom_session.id) or classroom_session

    async def get_session_by_id(
        self,
        session_id: uuid.UUID,
    ) -> ClassroomSession | None:
        """Fetch classroom session with class, course, host, participants, and chat."""
        stmt = (
            select(ClassroomSession)
            .where(ClassroomSession.id == session_id)
            .options(
                selectinload(ClassroomSession.class_).selectinload(Class.course),
                selectinload(ClassroomSession.host),
                selectinload(ClassroomSession.participants).selectinload(
                    ClassroomParticipant.user
                ),
                selectinload(ClassroomSession.chat_messages),
            )
            .execution_options(populate_existing=True)
        )
        return cast(ClassroomSession | None, await self._session.scalar(stmt))

    async def get_session_by_code(
        self,
        room_code: str,
    ) -> ClassroomSession | None:
        """Fetch classroom session by its invite room_code."""
        stmt = (
            select(ClassroomSession)
            .where(ClassroomSession.room_code == room_code.strip().upper())
            .options(
                selectinload(ClassroomSession.class_).selectinload(Class.course),
                selectinload(ClassroomSession.host),
                selectinload(ClassroomSession.participants).selectinload(
                    ClassroomParticipant.user
                ),
                selectinload(ClassroomSession.chat_messages),
            )
            .execution_options(populate_existing=True)
        )
        return cast(ClassroomSession | None, await self._session.scalar(stmt))

    async def list_sessions(
        self,
        *,
        class_ids: list[uuid.UUID] | None = None,
        class_id: uuid.UUID | None = None,
        status_filter: str | None = None,
        limit: int = 100,
    ) -> list[ClassroomSession]:
        """List classroom sessions ordered by recency/schedule."""
        stmt = select(ClassroomSession).options(
            selectinload(ClassroomSession.class_).selectinload(Class.course),
            selectinload(ClassroomSession.host),
            selectinload(ClassroomSession.participants).selectinload(
                ClassroomParticipant.user
            ),
        )
        if class_ids is not None:
            if not class_ids:
                return []
            stmt = stmt.where(ClassroomSession.class_id.in_(class_ids))
        if class_id is not None:
            stmt = stmt.where(ClassroomSession.class_id == class_id)
        if status_filter is not None:
            stmt = stmt.where(ClassroomSession.status == status_filter)

        stmt = stmt.order_by(
            desc(ClassroomSession.scheduled_start_at),
            desc(ClassroomSession.created_at),
        ).limit(limit)
        return list((await self._session.scalars(stmt)).all())

    async def list_accessible_class_ids_for_user(
        self,
        *,
        user_id: uuid.UUID,
        include_managed: bool = True,
        include_enrolled: bool = True,
    ) -> list[uuid.UUID]:
        """Return deduplicated class IDs user can view for classroom sessions."""
        found: set[uuid.UUID] = set()
        if include_managed:
            managed_stmt = select(Class.id).where(Class.teacher_id == user_id)
            found.update((await self._session.scalars(managed_stmt)).all())
        if include_enrolled:
            found.update(await self.get_enrolled_class_ids(user_id))
        return list(found)

    async def save_session(
        self,
        classroom_session: ClassroomSession,
    ) -> ClassroomSession:
        """Flush updates to classroom session and refresh loaded relations."""
        self._session.add(classroom_session)
        await self._session.flush()
        return await self.get_session_by_id(classroom_session.id) or classroom_session

    async def delete_session(self, classroom_session: ClassroomSession) -> None:
        """Delete a classroom session and cascade-remove child records."""
        await self._session.delete(classroom_session)
        await self._session.flush()

    async def get_participant(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ClassroomParticipant | None:
        """Fetch participant record for (session_id, user_id)."""
        stmt = (
            select(ClassroomParticipant)
            .where(
                ClassroomParticipant.session_id == session_id,
                ClassroomParticipant.user_id == user_id,
            )
            .options(selectinload(ClassroomParticipant.user))
        )
        return cast(ClassroomParticipant | None, await self._session.scalar(stmt))

    async def upsert_participant(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        room_role: str,
        participant_status: str,
        mic_enabled: bool | None = None,
        camera_enabled: bool | None = None,
        screen_sharing: bool | None = None,
        joined_at: datetime | None = None,
        left_at: datetime | None = None,
    ) -> ClassroomParticipant:
        """Create or update a participant record."""
        existing = await self.get_participant(session_id=session_id, user_id=user_id)
        if existing is None:
            participant = ClassroomParticipant(
                session_id=session_id,
                user_id=user_id,
                room_role=room_role,
                participant_status=participant_status,
                mic_enabled=bool(mic_enabled) if mic_enabled is not None else False,
                camera_enabled=(
                    bool(camera_enabled) if camera_enabled is not None else False
                ),
                screen_sharing=(
                    bool(screen_sharing) if screen_sharing is not None else False
                ),
                joined_at=joined_at,
                left_at=left_at,
            )
            self._session.add(participant)
            await self._session.flush()
            loaded = await self.get_participant(session_id=session_id, user_id=user_id)
            return loaded or participant

        existing.room_role = room_role
        existing.participant_status = participant_status
        if mic_enabled is not None:
            existing.mic_enabled = mic_enabled
        if camera_enabled is not None:
            existing.camera_enabled = camera_enabled
        if screen_sharing is not None:
            existing.screen_sharing = screen_sharing
        if joined_at is not None:
            existing.joined_at = joined_at
        if left_at is not None:
            existing.left_at = left_at
        elif participant_status != ClassroomParticipantStatus.LEFT.value:
            existing.left_at = None
        await self._session.flush()
        loaded = await self.get_participant(session_id=session_id, user_id=user_id)
        return loaded or existing

    async def mark_all_participants_left(
        self,
        *,
        session_id: uuid.UUID,
        ended_at: datetime,
    ) -> None:
        """Mark all joined or waiting participants as LEFT when session ends."""
        stmt = select(ClassroomParticipant).where(
            ClassroomParticipant.session_id == session_id,
            ClassroomParticipant.participant_status.in_(
                [
                    ClassroomParticipantStatus.JOINED.value,
                    ClassroomParticipantStatus.LOBBY.value,
                ]
            ),
        )
        for participant in (await self._session.scalars(stmt)).all():
            participant.participant_status = ClassroomParticipantStatus.LEFT.value
            participant.mic_enabled = False
            participant.camera_enabled = False
            participant.screen_sharing = False
            participant.left_at = ended_at
        await self._session.flush()

    async def add_chat_message(
        self,
        message: ClassroomChatMessage,
    ) -> ClassroomChatMessage:
        """Persist a new classroom chat message."""
        self._session.add(message)
        await self._session.flush()
        await self._session.refresh(message)
        return message

    async def list_chat_messages(
        self,
        session_id: uuid.UUID,
        *,
        limit: int = 200,
    ) -> list[ClassroomChatMessage]:
        """List persisted chat messages in chronological order."""
        stmt = (
            select(ClassroomChatMessage)
            .where(ClassroomChatMessage.session_id == session_id)
            .order_by(ClassroomChatMessage.created_at.asc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    async def count_active_participants(self, session_id: uuid.UUID) -> int:
        """Return count of currently JOINED participants in session_id."""
        stmt = select(func.count(ClassroomParticipant.id)).where(
            ClassroomParticipant.session_id == session_id,
            ClassroomParticipant.participant_status
            == ClassroomParticipantStatus.JOINED.value,
        )
        return int((await self._session.scalar(stmt)) or 0)

    async def create_signals(
        self,
        session_id: uuid.UUID,
        sender_id: uuid.UUID,
        items: list[tuple[str, uuid.UUID | None, str | None]],
    ) -> list[ClassroomSignalMessage]:
        """Persist a batch of short-lived WebRTC signaling relay rows."""
        now = datetime.now(UTC)
        rows = [
            ClassroomSignalMessage(
                session_id=session_id,
                sender_id=sender_id,
                target_user_id=target_user_id,
                signal_type=signal_type,
                payload_json=payload_json,
                created_at=now,
            )
            for signal_type, target_user_id, payload_json in items
        ]
        if not rows:
            return []
        self._session.add_all(rows)
        await self._session.flush()
        return rows

    async def prune_expired_signals(
        self,
        session_id: uuid.UUID,
        *,
        older_than: datetime,
    ) -> int:
        """Delete expired signaling relay rows for a classroom session."""
        stmt = delete(ClassroomSignalMessage).where(
            ClassroomSignalMessage.session_id == session_id,
            ClassroomSignalMessage.created_at < older_than,
        )
        result = await self._session.execute(stmt)
        return int(getattr(result, "rowcount", 0) or 0)

    async def get_latest_signal_id(self, session_id: uuid.UUID) -> int:
        """Return highest persisted signal ID for a classroom session (or 0)."""
        stmt = select(func.max(ClassroomSignalMessage.id)).where(
            ClassroomSignalMessage.session_id == session_id
        )
        return int((await self._session.scalar(stmt)) or 0)

    async def list_signals_for_user(
        self,
        session_id: uuid.UUID,
        *,
        recipient_id: uuid.UUID,
        after_id: int,
        since: datetime,
        limit: int = 200,
    ) -> list[ClassroomSignalMessage]:
        """List signaling events delivered to recipient_id after cursor id."""
        stmt = (
            select(ClassroomSignalMessage)
            .where(
                ClassroomSignalMessage.session_id == session_id,
                ClassroomSignalMessage.id > after_id,
                ClassroomSignalMessage.created_at >= since,
                ClassroomSignalMessage.sender_id != recipient_id,
                ClassroomSignalMessage.signal_type != "peer_heartbeat",
                or_(
                    ClassroomSignalMessage.target_user_id.is_(None),
                    ClassroomSignalMessage.target_user_id == recipient_id,
                ),
            )
            .order_by(ClassroomSignalMessage.id.asc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    async def list_active_signal_peer_ids(
        self,
        session_id: uuid.UUID,
        *,
        exclude_user_id: uuid.UUID,
        since: datetime,
    ) -> list[uuid.UUID]:
        """Return active peer IDs combining recent signals and JOINED roster."""
        sig_stmt = (
            select(
                ClassroomSignalMessage.sender_id,
                ClassroomSignalMessage.signal_type,
            )
            .where(
                ClassroomSignalMessage.session_id == session_id,
                ClassroomSignalMessage.created_at >= since,
            )
            .order_by(ClassroomSignalMessage.id.asc())
        )
        sig_rows = (await self._session.execute(sig_stmt)).all()
        lifecycle_state: dict[uuid.UUID, str] = {}
        active_set: set[uuid.UUID] = set()
        for sender_id, signal_type in sig_rows:
            if signal_type in ("peer_online", "peer_heartbeat", "peer_offline"):
                lifecycle_state[sender_id] = signal_type
            else:
                active_set.add(sender_id)

        for uid, last_state in lifecycle_state.items():
            if last_state == "peer_offline":
                active_set.discard(uid)
            else:
                active_set.add(uid)

        joined_stmt = select(ClassroomParticipant.user_id).where(
            ClassroomParticipant.session_id == session_id,
            ClassroomParticipant.participant_status
            == ClassroomParticipantStatus.JOINED.value,
        )
        for joined_uid in (await self._session.scalars(joined_stmt)).all():
            if lifecycle_state.get(joined_uid) != "peer_offline":
                active_set.add(joined_uid)

        active_set.discard(exclude_user_id)
        return sorted(active_set, key=str)

    @staticmethod
    def ensure_utc(dt: datetime | None) -> datetime | None:
        """Normalize naive/tz-aware datetime to UTC."""
        if dt is None:
            return None
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            return dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
