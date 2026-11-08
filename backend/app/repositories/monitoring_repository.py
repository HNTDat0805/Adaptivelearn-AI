"""Async SQLAlchemy 2.0 repository for Phase 9 AI Observational Monitoring domain."""

import uuid
from collections.abc import Sequence
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models.assessment import Assessment, AssessmentAttempt
from backend.app.models.monitoring import (
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
)


class MonitoringRepository:
    """Encapsulates async persistence queries and mutations for monitoring
    sessions & signals.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ==========================================================================
    # MONITORING SESSION OPERATIONS
    # ==========================================================================

    async def create_session(
        self, monitoring_session: MonitoringSession
    ) -> MonitoringSession:
        """Persist a new monitoring session."""
        self._session.add(monitoring_session)
        await self._session.commit()
        await self._session.refresh(monitoring_session)
        return monitoring_session

    async def get_session_by_id(
        self, session_id: uuid.UUID, *, load_signals: bool = False
    ) -> MonitoringSession | None:
        """Retrieve monitoring session by ID with eager loading."""
        stmt = (
            select(MonitoringSession)
            .where(MonitoringSession.id == session_id)
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.student),
            )
        )
        if load_signals:
            stmt = stmt.options(selectinload(MonitoringSession.signals))

        return cast(MonitoringSession | None, await self._session.scalar(stmt))

    async def get_active_session_by_attempt(
        self, attempt_id: uuid.UUID
    ) -> MonitoringSession | None:
        """Retrieve currently active monitoring session for an attempt."""
        stmt = (
            select(MonitoringSession)
            .where(
                MonitoringSession.attempt_id == attempt_id,
                MonitoringSession.status == MonitoringSessionStatus.ACTIVE.value,
            )
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.student),
            )
            .order_by(MonitoringSession.started_at.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_sessions_by_attempt(
        self, attempt_id: uuid.UUID
    ) -> Sequence[MonitoringSession]:
        """List all monitoring sessions for a given assessment attempt."""
        stmt = (
            select(MonitoringSession)
            .where(MonitoringSession.attempt_id == attempt_id)
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.student),
            )
            .order_by(MonitoringSession.started_at.asc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def list_sessions_by_student(
        self, student_id: uuid.UUID
    ) -> Sequence[MonitoringSession]:
        """List all monitoring sessions belonging to a student."""
        stmt = (
            select(MonitoringSession)
            .where(MonitoringSession.student_id == student_id)
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.student),
            )
            .order_by(MonitoringSession.started_at.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def update_session(
        self, monitoring_session: MonitoringSession
    ) -> MonitoringSession:
        """Commit mutations made to a monitoring session entity."""
        await self._session.commit()
        await self._session.refresh(monitoring_session)
        return monitoring_session

    # ==========================================================================
    # OBSERVATION SIGNAL OPERATIONS
    # ==========================================================================

    async def save_signals(
        self, signals: list[ObservationSignal]
    ) -> list[ObservationSignal]:
        """Batch persist telemetry observation signals."""
        if not signals:
            return []

        self._session.add_all(signals)
        await self._session.commit()
        for sig in signals:
            await self._session.refresh(sig)
        return signals

    async def list_signals_by_session(
        self,
        session_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
        signal_type: str | None = None,
    ) -> Sequence[ObservationSignal]:
        """Retrieve paginated observation signals for a monitoring session."""
        stmt = (
            select(ObservationSignal)
            .where(ObservationSignal.session_id == session_id)
            .order_by(ObservationSignal.timestamp.desc())
            .limit(limit)
            .offset(offset)
        )
        if signal_type:
            stmt = stmt.where(ObservationSignal.signal_type == signal_type)

        result = await self._session.execute(stmt)
        return result.scalars().all()

    async def count_signals_by_session(self, session_id: uuid.UUID) -> int:
        """Count total recorded signals for a session."""
        stmt = select(func.count(ObservationSignal.id)).where(
            ObservationSignal.session_id == session_id
        )
        count = await self._session.scalar(stmt)
        return count or 0

    async def get_session_signal_counts(self, session_id: uuid.UUID) -> dict[str, int]:
        """Return breakdown of signal counts grouped by signal_type."""
        stmt = (
            select(ObservationSignal.signal_type, func.count(ObservationSignal.id))
            .where(ObservationSignal.session_id == session_id)
            .group_by(ObservationSignal.signal_type)
        )
        result = await self._session.execute(stmt)
        return {str(row[0]): int(row[1]) for row in result.all()}

    async def get_session_anomalies(
        self, session_id: uuid.UUID
    ) -> Sequence[ObservationSignal]:
        """Retrieve aggregated anomaly observation signals for a session."""
        stmt = (
            select(ObservationSignal)
            .where(
                ObservationSignal.session_id == session_id,
                ObservationSignal.signal_type.like("ANOMALY_%"),
            )
            .order_by(ObservationSignal.timestamp.desc())
        )
        result = await self._session.execute(stmt)
        return result.scalars().all()
