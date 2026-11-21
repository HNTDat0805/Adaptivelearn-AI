"""Async SQLAlchemy 2.0 repository for Phase 9 AI Observational Monitoring domain."""

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload, selectinload

from backend.app.models.assessment import Assessment, AssessmentAttempt
from backend.app.models.monitoring import (
    GeminiAnalysis,
    MonitoringAggregate,
    MonitoringAuditLog,
    MonitoringConfiguration,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
)


class MonitoringRepository:
    """Encapsulates async persistence queries and mutations for monitoring
    sessions, signals, aggregates, Gemini analyses, configs, and audit logs.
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
                noload(MonitoringSession.aggregates),
                noload(MonitoringSession.gemini_analyses),
            )
        )
        if load_signals:
            stmt = stmt.options(selectinload(MonitoringSession.signals))
        else:
            stmt = stmt.options(noload(MonitoringSession.signals))

        return cast(MonitoringSession | None, await self._session.scalar(stmt))

    async def get_active_session_by_attempt(
        self, attempt_id: uuid.UUID
    ) -> MonitoringSession | None:
        """Retrieve currently active monitoring session for an attempt."""
        stmt = (
            select(MonitoringSession)
            .where(
                MonitoringSession.attempt_id == attempt_id,
                MonitoringSession.status.in_(
                    [
                        MonitoringSessionStatus.ACTIVE.value,
                        MonitoringSessionStatus.PAUSED.value,
                    ]
                ),
            )
            .options(
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.course),
                selectinload(MonitoringSession.attempt)
                .selectinload(AssessmentAttempt.assessment)
                .selectinload(Assessment.class_),
                selectinload(MonitoringSession.student),
                noload(MonitoringSession.signals),
                noload(MonitoringSession.aggregates),
                noload(MonitoringSession.gemini_analyses),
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

    async def purge_expired_sessions(self, cutoff_now: datetime) -> int:
        """Delete non-active sessions whose retention deadline has passed."""
        stmt = select(MonitoringSession).where(
            MonitoringSession.retention_expires_at.is_not(None),
            MonitoringSession.retention_expires_at <= cutoff_now,
            MonitoringSession.status != MonitoringSessionStatus.ACTIVE.value,
        )
        expired = list((await self._session.scalars(stmt)).all())
        for session_obj in expired:
            await self._session.delete(session_obj)
        if expired:
            await self._session.commit()
        return len(expired)

    # ==========================================================================
    # OBSERVATION SIGNAL OPERATIONS
    # ==========================================================================

    async def get_existing_client_event_ids(
        self,
        session_id: uuid.UUID,
        client_event_ids: Sequence[str],
    ) -> set[str]:
        """Return subset of client_event_ids already persisted for session_id."""
        if not client_event_ids:
            return set()
        stmt = select(ObservationSignal.client_event_id).where(
            ObservationSignal.session_id == session_id,
            ObservationSignal.client_event_id.in_(list(client_event_ids)),
        )
        rows = (await self._session.scalars(stmt)).all()
        return {str(r) for r in rows if r is not None}

    async def save_signals(
        self, signals: list[ObservationSignal]
    ) -> list[ObservationSignal]:
        """Batch persist telemetry observation signals."""
        if not signals:
            return []

        self._session.add_all(signals)
        await self._session.commit()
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

    async def list_all_signals_by_session_ordered(
        self,
        session_id: uuid.UUID,
        *,
        limit: int = 2000,
    ) -> list[ObservationSignal]:
        """Retrieve chronologically ordered signals for aggregation and AI analysis."""
        stmt = (
            select(ObservationSignal)
            .where(ObservationSignal.session_id == session_id)
            .order_by(ObservationSignal.timestamp.asc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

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

    # ==========================================================================
    # AGGREGATION & GEMINI ANALYSIS OPERATIONS
    # ==========================================================================

    async def save_aggregate(
        self, aggregate: MonitoringAggregate
    ) -> MonitoringAggregate:
        """Persist a computed session MonitoringAggregate snapshot."""
        self._session.add(aggregate)
        await self._session.commit()
        await self._session.refresh(aggregate)
        return aggregate

    async def get_latest_aggregate(
        self, session_id: uuid.UUID
    ) -> MonitoringAggregate | None:
        """Fetch the most recent MonitoringAggregate for session_id."""
        stmt = (
            select(MonitoringAggregate)
            .where(MonitoringAggregate.session_id == session_id)
            .order_by(MonitoringAggregate.created_at.desc())
            .limit(1)
        )
        return cast(MonitoringAggregate | None, await self._session.scalar(stmt))

    async def save_gemini_analysis(self, analysis: GeminiAnalysis) -> GeminiAnalysis:
        """Persist a GeminiAnalysis record."""
        self._session.add(analysis)
        await self._session.commit()
        await self._session.refresh(analysis)
        return analysis

    async def list_gemini_analyses(
        self, session_id: uuid.UUID, *, limit: int = 20
    ) -> list[GeminiAnalysis]:
        """List GeminiAnalysis records for a session newest-first."""
        stmt = (
            select(GeminiAnalysis)
            .where(GeminiAnalysis.session_id == session_id)
            .order_by(GeminiAnalysis.created_at.desc())
            .limit(limit)
        )
        return list((await self._session.scalars(stmt)).all())

    async def get_latest_gemini_analysis(
        self, session_id: uuid.UUID
    ) -> GeminiAnalysis | None:
        """Fetch latest GeminiAnalysis record for session_id."""
        stmt = (
            select(GeminiAnalysis)
            .where(GeminiAnalysis.session_id == session_id)
            .order_by(GeminiAnalysis.created_at.desc())
            .limit(1)
        )
        return cast(GeminiAnalysis | None, await self._session.scalar(stmt))

    # ==========================================================================
    # CONFIGURATION & AUDIT LOG OPERATIONS
    # ==========================================================================

    async def get_configuration(
        self, class_id: uuid.UUID | None = None
    ) -> MonitoringConfiguration | None:
        """Fetch MonitoringConfiguration by class_id or GLOBAL scope."""
        if class_id is not None:
            stmt = select(MonitoringConfiguration).where(
                MonitoringConfiguration.scope_type == "CLASS",
                MonitoringConfiguration.class_id == class_id,
            )
            cfg = await self._session.scalar(stmt)
            if cfg is not None:
                return cfg

        global_stmt = select(MonitoringConfiguration).where(
            MonitoringConfiguration.scope_type == "GLOBAL",
            MonitoringConfiguration.class_id.is_(None),
        )
        return cast(
            MonitoringConfiguration | None,
            await self._session.scalar(global_stmt),
        )

    async def upsert_configuration(
        self,
        *,
        scope_type: str,
        class_id: uuid.UUID | None,
        values: dict[str, Any],
        updated_by: uuid.UUID | None,
    ) -> MonitoringConfiguration:
        """Insert or update centralized monitoring threshold configuration."""
        if scope_type == "CLASS" and class_id is not None:
            stmt = select(MonitoringConfiguration).where(
                MonitoringConfiguration.scope_type == "CLASS",
                MonitoringConfiguration.class_id == class_id,
            )
        else:
            stmt = select(MonitoringConfiguration).where(
                MonitoringConfiguration.scope_type == "GLOBAL",
                MonitoringConfiguration.class_id.is_(None),
            )
        existing = await self._session.scalar(stmt)
        if existing is None:
            existing = MonitoringConfiguration(
                scope_type=scope_type,
                class_id=class_id,
                updated_by=updated_by,
                **values,
            )
            self._session.add(existing)
        else:
            for field_name, field_val in values.items():
                setattr(existing, field_name, field_val)
            existing.updated_by = updated_by
        await self._session.commit()
        await self._session.refresh(existing)
        return existing

    async def create_audit_log(self, entry: MonitoringAuditLog) -> MonitoringAuditLog:
        """Persist an immutable monitoring audit log entry."""
        self._session.add(entry)
        await self._session.commit()
        await self._session.refresh(entry)
        return entry

    async def list_audit_logs(
        self,
        *,
        session_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MonitoringAuditLog]:
        """List audit log entries newest-first."""
        stmt = (
            select(MonitoringAuditLog)
            .order_by(MonitoringAuditLog.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        if session_id is not None:
            stmt = stmt.where(MonitoringAuditLog.session_id == session_id)
        return list((await self._session.scalars(stmt)).all())
