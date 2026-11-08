"""Domain orchestration service for Phase 9 AI Observational Monitoring.

Coordinates session lifecycle, signal detection pipelines, anomaly aggregation,
and robust failure containment (Graceful Degradation).
"""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.app.models.assessment import AssessmentAttempt, AttemptStatus
from backend.app.models.monitoring import (
    CameraState,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.repositories.monitoring_repository import MonitoringRepository
from backend.app.schemas.monitoring import (
    MonitoringSessionDetailResponse,
    MonitoringSummaryResponse,
    ObservationSignalBatchCreate,
    ObservationSignalCreate,
    ObservationSignalResponse,
)
from backend.app.services.monitoring.detectors import (
    AnomalyAggregator,
    BrowserFocusDetector,
    CameraStateDetector,
    FacePresenceDetector,
    GazeAttentionDetector,
)

logger = logging.getLogger(__name__)


class MonitoringService:
    """Manages monitoring session lifecycle and processes telemetry signals."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._repo = MonitoringRepository(session)

        # Initialize detector pipeline
        self._camera_detector = CameraStateDetector(self._settings)
        self._face_detector = FacePresenceDetector(self._settings)
        self._gaze_detector = GazeAttentionDetector(self._settings)
        self._focus_detector = BrowserFocusDetector(self._settings)
        self._anomaly_aggregator = AnomalyAggregator(self._settings)

    # ==========================================================================
    # SESSION LIFECYCLE
    # ==========================================================================

    async def start_session(
        self,
        attempt_id: uuid.UUID,
        student_id: uuid.UUID,
        camera_state: str = CameraState.CAMERA_AVAILABLE.value,
        client_metadata: dict[str, Any] | None = None,
    ) -> MonitoringSession:
        """Start or re-attach an active monitoring session for a student's attempt."""
        # 1. Verify Attempt ownership and active status
        attempt_stmt = select(AssessmentAttempt).where(
            AssessmentAttempt.id == attempt_id
        )
        attempt = await self._session.scalar(attempt_stmt)
        if not attempt:
            raise NotFoundError(
                message=f"Assessment attempt {attempt_id} was not found."
            )

        if attempt.student_id != student_id:
            raise ForbiddenError(
                message="Cannot register monitoring for another student's attempt."
            )

        if attempt.status in (
            AttemptStatus.SUBMITTED.value,
            AttemptStatus.GRADED.value,
            AttemptStatus.EXPIRED.value,
        ):
            raise ValidationError(
                message=f"Cannot monitor attempt in status '{attempt.status}'."
            )

        # 2. Deactivate any existing active monitoring session for this attempt
        existing_active = await self._repo.get_active_session_by_attempt(attempt_id)
        if existing_active:
            existing_active.status = MonitoringSessionStatus.STOPPED.value
            existing_active.stopped_at = datetime.now(UTC)
            await self._repo.update_session(existing_active)

        # 3. Create new Monitoring Session
        mon_session = MonitoringSession(
            attempt_id=attempt_id,
            student_id=student_id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=camera_state,
            started_at=datetime.now(UTC),
            client_metadata=client_metadata,
        )
        created_session = await self._repo.create_session(mon_session)

        # 4. Record initial camera state signal
        init_signal = ObservationSignal(
            session_id=created_session.id,
            attempt_id=attempt_id,
            student_id=student_id,
            signal_type=SignalType.CAMERA_STATE_CHANGED.value,
            signal_value=camera_state,
            confidence=1.0,
            timestamp=datetime.now(UTC),
            source="camera_state_detector",
            signal_metadata={"initial_state": True},
        )
        await self._repo.save_signals([init_signal])

        logger.info(
            "monitoring_session_started",
            extra={
                "session_id": str(created_session.id),
                "attempt_id": str(attempt_id),
                "student_id": str(student_id),
                "camera_state": camera_state,
            },
        )

        return created_session

    async def stop_session(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
        reason: str | None = None,
    ) -> MonitoringSession:
        """Finalize an active monitoring session cleanly."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if mon_session.student_id != student_id:
            raise ForbiddenError(
                message="You do not have permission to modify this monitoring session."
            )

        mon_session.status = MonitoringSessionStatus.STOPPED.value
        mon_session.stopped_at = datetime.now(UTC)
        if reason:
            meta = mon_session.client_metadata or {}
            meta["stop_reason"] = reason
            mon_session.client_metadata = meta

        updated = await self._repo.update_session(mon_session)

        logger.info(
            "monitoring_session_stopped",
            extra={
                "session_id": str(session_id),
                "student_id": str(student_id),
                "reason": reason,
            },
        )

        return updated

    async def validate_session_ownership(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
    ) -> MonitoringSession:
        """Validate session existence, ownership, and active state for streaming."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if mon_session.student_id != student_id:
            raise ForbiddenError(
                message="You do not have permission to access this monitoring session."
            )

        if mon_session.status != MonitoringSessionStatus.ACTIVE.value:
            raise ConflictError(
                message=(
                    f"Monitoring session {session_id} is not active "
                    f"(status: {mon_session.status})."
                )
            )

        return mon_session

    # ==========================================================================
    # SIGNAL TELEMETRY INGESTION
    # ==========================================================================

    async def ingest_batch(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
        batch: ObservationSignalBatchCreate,
    ) -> list[ObservationSignal]:
        """Process and persist a batch of observation signals with anomaly synthesis."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if mon_session.student_id != student_id:
            raise ForbiddenError(
                message="No permission to transmit telemetry for this session."
            )

        if mon_session.status != MonitoringSessionStatus.ACTIVE.value:
            # Graceful degradation: silently ignore signals for non-active sessions
            logger.warning(
                "telemetry_ignored_inactive_session",
                extra={
                    "session_id": str(session_id),
                    "status": mon_session.status,
                },
            )
            return []

        processed_signals: list[ObservationSignalCreate] = []

        # 1. Run through detectors for validation and normalization
        for raw_signal in batch.signals:
            try:
                sig: ObservationSignalCreate | None = raw_signal

                if sig is not None:
                    if self._camera_detector.is_supported(sig.signal_type):
                        sig = self._camera_detector.process_signal(sig)
                    elif self._face_detector.is_supported(sig.signal_type):
                        sig = self._face_detector.process_signal(sig)
                    elif self._gaze_detector.is_supported(sig.signal_type):
                        sig = self._gaze_detector.process_signal(sig)
                    elif self._focus_detector.is_supported(sig.signal_type):
                        sig = self._focus_detector.process_signal(sig)

                if sig is not None:
                    processed_signals.append(sig)

            except Exception as e:
                # Graceful degradation: detector failure must NEVER drop entire batch
                logger.error(
                    "detector_signal_processing_error",
                    extra={
                        "session_id": str(session_id),
                        "signal_type": raw_signal.signal_type,
                        "error": str(e),
                    },
                )
                processed_signals.append(raw_signal)

        # 2. Run Anomaly Aggregation
        try:
            anomalies = self._anomaly_aggregator.evaluate_batch(processed_signals)
            processed_signals.extend(anomalies)
        except Exception as e:
            logger.error(
                "anomaly_aggregator_error",
                extra={"session_id": str(session_id), "error": str(e)},
            )

        # 3. Convert to Database Entities
        db_signals: list[ObservationSignal] = []
        latest_camera_state: str | None = None

        for sig in processed_signals:
            if sig.signal_type == SignalType.CAMERA_STATE_CHANGED.value:
                if sig.signal_value:
                    latest_camera_state = sig.signal_value

            db_sig = ObservationSignal(
                session_id=mon_session.id,
                attempt_id=mon_session.attempt_id,
                student_id=mon_session.student_id,
                signal_type=sig.signal_type,
                signal_value=sig.signal_value,
                confidence=sig.confidence,
                timestamp=sig.timestamp,
                source=sig.source,
                signal_metadata=sig.signal_metadata,
            )
            db_signals.append(db_sig)

        # 4. Save batch
        saved_signals = await self._repo.save_signals(db_signals)

        # 5. Update session camera state if changed
        if latest_camera_state and latest_camera_state != mon_session.camera_state:
            mon_session.camera_state = latest_camera_state
            await self._repo.update_session(mon_session)

        return saved_signals

    # ==========================================================================
    # SESSION DETAILS & SUMMARY QUERIES
    # ==========================================================================

    @staticmethod
    def _is_session_owner_or_instructor(
        mon_session: MonitoringSession,
        user_id: uuid.UUID,
        is_privileged: bool,
    ) -> bool:
        """Check whether user_id is the monitored learner, instructor, or admin."""
        if is_privileged or mon_session.student_id == user_id:
            return True
        attempt = mon_session.attempt
        if attempt and attempt.assessment:
            assessment = attempt.assessment
            if assessment.creator_id == user_id:
                return True
            if assessment.course and assessment.course.creator_id == user_id:
                return True
            if assessment.class_ and assessment.class_.teacher_id == user_id:
                return True
        return False

    async def get_session_detail(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        is_privileged: bool = False,
    ) -> MonitoringSessionDetailResponse:
        """Fetch session detail with signal count and recent observations."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if not self._is_session_owner_or_instructor(
            mon_session, user_id, is_privileged
        ):
            raise ForbiddenError(
                message="You do not have permission to view this monitoring session."
            )

        signals_count = await self._repo.count_signals_by_session(session_id)
        anomalies = await self._repo.get_session_anomalies(session_id)
        recent_signals = await self._repo.list_signals_by_session(session_id, limit=20)

        return MonitoringSessionDetailResponse(
            id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            status=mon_session.status,
            camera_state=mon_session.camera_state,
            started_at=mon_session.started_at,
            stopped_at=mon_session.stopped_at,
            client_metadata=mon_session.client_metadata,
            created_at=mon_session.created_at,
            updated_at=mon_session.updated_at,
            signals_count=signals_count,
            anomalies_count=len(anomalies),
            recent_signals=[
                ObservationSignalResponse.model_validate(s) for s in recent_signals
            ],
        )

    async def get_session_summary(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        is_privileged: bool = False,
    ) -> MonitoringSummaryResponse:
        """Aggregate session telemetry counts and observational anomalies."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if not self._is_session_owner_or_instructor(
            mon_session, user_id, is_privileged
        ):
            raise ForbiddenError(
                message="You do not have permission to view this monitoring session."
            )

        total_signals = await self._repo.count_signals_by_session(session_id)
        signal_counts = await self._repo.get_session_signal_counts(session_id)
        anomalies = await self._repo.get_session_anomalies(session_id)

        duration_seconds: float | None = None
        if mon_session.stopped_at:
            duration_seconds = (
                mon_session.stopped_at - mon_session.started_at
            ).total_seconds()

        return MonitoringSummaryResponse(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            status=mon_session.status,
            camera_state=mon_session.camera_state,
            started_at=mon_session.started_at,
            stopped_at=mon_session.stopped_at,
            duration_seconds=duration_seconds,
            total_signals=total_signals,
            signal_counts=signal_counts,
            anomalies=[ObservationSignalResponse.model_validate(a) for a in anomalies],
        )
