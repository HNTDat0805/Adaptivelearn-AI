"""Domain orchestration service for Phase 9 AI Observational Monitoring.

Coordinates session lifecycle (start/pause/resume/stop), validated telemetry
ingestion with deduplication & rate limiting, deterministic event aggregation,
Gemini temporal analysis, configuration resolution, retention purge, and audit logging.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    AppException,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.app.infrastructure.redis import RedisService
from backend.app.models.assessment import AssessmentAttempt, AttemptStatus
from backend.app.models.monitoring import (
    CameraState,
    GeminiAnalysis,
    GeminiAnalysisStatus,
    MonitoringAggregate,
    MonitoringAuditLog,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.repositories.monitoring_repository import MonitoringRepository
from backend.app.schemas.monitoring import (
    GeminiAnalysisResponse,
    GeminiStructuredAnalysisOutput,
    MonitoringAggregateResponse,
    MonitoringAuditLogResponse,
    MonitoringConfigurationResponse,
    MonitoringConfigurationUpdate,
    MonitoringSessionAnalysesResponse,
    MonitoringSessionDetailResponse,
    MonitoringSummaryResponse,
    ObservationSignalBatchCreate,
    ObservationSignalCreate,
    ObservationSignalResponse,
    RetentionPurgeResponse,
)
from backend.app.services.monitoring.aggregator import EventAggregationService
from backend.app.services.monitoring.detectors import (
    AnomalyAggregator,
    BrowserFocusDetector,
    CameraStateDetector,
    FacePresenceDetector,
    GazeAttentionDetector,
)
from backend.app.services.monitoring.gemini_client import GeminiMonitoringAnalyzer

logger = logging.getLogger(__name__)

VALID_SIGNAL_TYPES: frozenset[str] = frozenset(sig.value for sig in SignalType)

_PROCESS_LOCAL_RATE_BUCKETS: dict[str, int] = {}


def reset_local_rate_buckets() -> None:
    """Clear in-process fallback ingest rate buckets (for test isolation)."""
    _PROCESS_LOCAL_RATE_BUCKETS.clear()


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class MonitoringService:
    """Manages monitoring lifecycle, telemetry ingestion, and Gemini analysis."""

    def __init__(
        self,
        session: AsyncSession,
        settings: Settings | None = None,
        *,
        redis_svc: RedisService | None = None,
        gemini_analyzer: GeminiMonitoringAnalyzer | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._repo = MonitoringRepository(session)
        self._redis = redis_svc
        self._local_rate_buckets: dict[str, int] = _PROCESS_LOCAL_RATE_BUCKETS

        # Initialize detector, aggregator, and Gemini analysis pipelines
        self._camera_detector = CameraStateDetector(self._settings)
        self._face_detector = FacePresenceDetector(self._settings)
        self._gaze_detector = GazeAttentionDetector(self._settings)
        self._focus_detector = BrowserFocusDetector(self._settings)
        self._anomaly_aggregator = AnomalyAggregator(self._settings)
        self._event_aggregator = EventAggregationService(self._settings)
        self._gemini_analyzer = gemini_analyzer or GeminiMonitoringAnalyzer(
            settings=self._settings
        )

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

        existing_active = await self._repo.get_active_session_by_attempt(attempt_id)
        if existing_active:
            existing_active.status = MonitoringSessionStatus.STOPPED.value
            existing_active.stopped_at = datetime.now(UTC)
            await self._repo.update_session(existing_active)

        now = datetime.now(UTC)
        retention_days = self._settings.MONITORING_RETENTION_DAYS
        mon_session = MonitoringSession(
            attempt_id=attempt_id,
            student_id=student_id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=camera_state,
            started_at=now,
            retention_expires_at=now + timedelta(days=retention_days),
            client_metadata=client_metadata,
        )
        created_session = await self._repo.create_session(mon_session)

        init_signal = ObservationSignal(
            session_id=created_session.id,
            attempt_id=attempt_id,
            student_id=student_id,
            signal_type=SignalType.CAMERA_STATE_CHANGED.value,
            signal_value=camera_state,
            confidence=1.0,
            timestamp=now,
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

    async def pause_session(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
        reason: str | None = None,
    ) -> MonitoringSession:
        """Pause an active monitoring session cleanly."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if mon_session.student_id != student_id:
            raise ForbiddenError(
                message="You do not have permission to pause this monitoring session."
            )

        if mon_session.status != MonitoringSessionStatus.ACTIVE.value:
            raise ConflictError(
                message=(
                    "Only ACTIVE sessions can be paused "
                    f"(current: {mon_session.status})."
                )
            )

        now = datetime.now(UTC)
        mon_session.status = MonitoringSessionStatus.PAUSED.value
        mon_session.paused_at = now
        if reason:
            meta = dict(mon_session.client_metadata or {})
            meta["pause_reason"] = reason
            mon_session.client_metadata = meta

        updated = await self._repo.update_session(mon_session)
        await self._record_audit(
            actor_user_id=student_id,
            session_id=session_id,
            action="PAUSE_SESSION",
            resource_type="MonitoringSession",
            resource_id=str(session_id),
            metadata={"reason": reason} if reason else None,
        )
        return updated

    async def resume_session(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
        camera_state: str | None = None,
    ) -> MonitoringSession:
        """Resume a previously paused monitoring session."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if mon_session.student_id != student_id:
            raise ForbiddenError(
                message="You do not have permission to resume this monitoring session."
            )

        if mon_session.status != MonitoringSessionStatus.PAUSED.value:
            raise ConflictError(
                message=(
                    "Only PAUSED sessions can be resumed "
                    f"(current: {mon_session.status})."
                )
            )

        now = datetime.now(UTC)
        if mon_session.paused_at is not None:
            paused_delta = max(
                0.0, (now - _as_utc(mon_session.paused_at)).total_seconds()
            )
            mon_session.total_paused_seconds = round(
                float(mon_session.total_paused_seconds or 0.0) + paused_delta, 2
            )

        mon_session.status = MonitoringSessionStatus.ACTIVE.value
        mon_session.resumed_at = now
        mon_session.paused_at = None
        if camera_state:
            mon_session.camera_state = camera_state

        updated = await self._repo.update_session(mon_session)
        await self._record_audit(
            actor_user_id=student_id,
            session_id=session_id,
            action="RESUME_SESSION",
            resource_type="MonitoringSession",
            resource_id=str(session_id),
        )
        return updated

    async def stop_session(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
        reason: str | None = None,
    ) -> MonitoringSession:
        """Finalize an active or paused session cleanly and persist aggregate."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if mon_session.student_id != student_id:
            raise ForbiddenError(
                message="You do not have permission to modify this monitoring session."
            )

        now = datetime.now(UTC)
        if (
            mon_session.status == MonitoringSessionStatus.PAUSED.value
            and mon_session.paused_at is not None
        ):
            paused_delta = max(
                0.0, (now - _as_utc(mon_session.paused_at)).total_seconds()
            )
            mon_session.total_paused_seconds = round(
                float(mon_session.total_paused_seconds or 0.0) + paused_delta, 2
            )
            mon_session.paused_at = None

        mon_session.status = MonitoringSessionStatus.STOPPED.value
        mon_session.stopped_at = now
        if reason:
            meta = dict(mon_session.client_metadata or {})
            meta["stop_reason"] = reason
            mon_session.client_metadata = meta

        updated = await self._repo.update_session(mon_session)

        # Persist final aggregate snapshot gracefully
        try:
            signals = await self._repo.list_all_signals_by_session_ordered(session_id)
            agg = self._event_aggregator.build_aggregate(updated, signals)
            await self._repo.save_aggregate(agg)
        except Exception as exc:
            logger.warning(
                "monitoring_stop_aggregate_failed session_id=%s error=%s",
                session_id,
                exc,
            )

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

    async def _enforce_ingest_rate_limit(self, session_id: uuid.UUID) -> None:
        limit = self._settings.MONITORING_INGEST_RATE_LIMIT_PER_MINUTE
        minute_bucket = int(datetime.now(UTC).timestamp() // 60)
        key = f"monitoring:ingest_rate:{session_id}:{minute_bucket}"
        count: int | None = None
        if self._redis is not None:
            count = await self._redis.incr(key)
            if count == 1:
                await self._redis.expire(key, 120)
        if count is None:
            if len(self._local_rate_buckets) > 512:
                min_keep = minute_bucket - 1
                stale_keys = [
                    k
                    for k in self._local_rate_buckets
                    if int(k.rsplit(":", 1)[-1]) < min_keep
                ]
                for stale_key in stale_keys:
                    self._local_rate_buckets.pop(stale_key, None)
            count = self._local_rate_buckets.get(key, 0) + 1
            self._local_rate_buckets[key] = count
        if count > limit:
            raise AppException(
                code="TOO_MANY_REQUESTS",
                message="Monitoring telemetry rate limit exceeded for this session.",
                status_code=429,
            )

    def _validate_signal_packet(
        self,
        signal: ObservationSignalCreate,
        mon_session: MonitoringSession,
        now_utc: datetime,
    ) -> None:
        if signal.signal_type not in VALID_SIGNAL_TYPES:
            raise ValidationError(
                message=f"Invalid monitoring signal_type '{signal.signal_type}'."
            )

        drift = timedelta(seconds=self._settings.MONITORING_MAX_TIMESTAMP_DRIFT_SECONDS)
        sig_ts = _as_utc(signal.timestamp)
        session_start = _as_utc(mon_session.started_at)
        if sig_ts < (session_start - drift) or sig_ts > (now_utc + drift):
            raise ValidationError(
                message=(
                    "Observation signal timestamp falls outside the allowed "
                    "session window."
                )
            )

    async def ingest_batch(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
        batch: ObservationSignalBatchCreate,
    ) -> list[ObservationSignal]:
        """Validate, deduplicate, normalize, and persist observation signals."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if mon_session.student_id != student_id:
            raise ForbiddenError(
                message="No permission to transmit telemetry for this session."
            )

        if len(batch.signals) > self._settings.MONITORING_MAX_SIGNALS_PER_BATCH:
            raise ValidationError(
                message=(
                    f"Batch exceeds maximum allowed size of "
                    f"{self._settings.MONITORING_MAX_SIGNALS_PER_BATCH} signals."
                )
            )

        await self._enforce_ingest_rate_limit(session_id)

        if mon_session.status != MonitoringSessionStatus.ACTIVE.value:
            # Graceful degradation: safely ignore signals for paused/stopped sessions
            logger.warning(
                "telemetry_ignored_inactive_session",
                extra={
                    "session_id": str(session_id),
                    "status": mon_session.status,
                },
            )
            return []

        now_utc = datetime.now(UTC)
        incoming_event_ids = [
            s.client_event_id for s in batch.signals if s.client_event_id
        ]
        existing_event_ids = await self._repo.get_existing_client_event_ids(
            session_id, incoming_event_ids
        )
        seen_in_batch: set[str] = set()
        deduped_signals: list[ObservationSignalCreate] = []

        for raw_signal in batch.signals:
            self._validate_signal_packet(raw_signal, mon_session, now_utc)
            if raw_signal.client_event_id:
                if (
                    raw_signal.client_event_id in existing_event_ids
                    or raw_signal.client_event_id in seen_in_batch
                ):
                    continue
                seen_in_batch.add(raw_signal.client_event_id)
            deduped_signals.append(raw_signal)

        if not deduped_signals:
            return []

        processed_signals: list[ObservationSignalCreate] = []

        # 1. Run through detectors for validation and normalization
        for raw_signal in deduped_signals:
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
            elif sig.signal_type == SignalType.CAMERA_UNAVAILABLE.value:
                latest_camera_state = (
                    sig.signal_value or CameraState.CAMERA_UNAVAILABLE.value
                )

            db_sig = ObservationSignal(
                session_id=mon_session.id,
                attempt_id=mon_session.attempt_id,
                student_id=mon_session.student_id,
                signal_type=sig.signal_type,
                signal_value=sig.signal_value,
                confidence=sig.confidence,
                timestamp=_as_utc(sig.timestamp),
                source=sig.source,
                client_event_id=sig.client_event_id,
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
    # SESSION AUTHORIZATION & AUDIT HELPERS
    # ==========================================================================

    @staticmethod
    def _is_instructor_or_admin(
        mon_session: MonitoringSession,
        user_id: uuid.UUID,
        is_privileged: bool,
    ) -> bool:
        """Check whether user_id is the authorized instructor or admin."""
        if is_privileged:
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

    @staticmethod
    def _is_session_owner_or_instructor(
        mon_session: MonitoringSession,
        user_id: uuid.UUID,
        is_privileged: bool,
    ) -> bool:
        """Check whether user_id is the monitored learner, instructor, or admin."""
        if mon_session.student_id == user_id:
            return True
        return MonitoringService._is_instructor_or_admin(
            mon_session, user_id, is_privileged
        )

    async def _record_audit(
        self,
        *,
        actor_user_id: uuid.UUID | None,
        session_id: uuid.UUID | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        try:
            await self._repo.create_audit_log(
                MonitoringAuditLog(
                    actor_user_id=actor_user_id,
                    session_id=session_id,
                    action=action,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    audit_metadata=metadata,
                )
            )
        except Exception as exc:
            logger.warning(
                "monitoring_audit_log_failed action=%s error=%s", action, exc
            )

    # ==========================================================================
    # SESSION DETAILS, AGGREGATION & GEMINI ANALYSIS
    # ==========================================================================

    @staticmethod
    def _map_gemini_analysis(entry: GeminiAnalysis) -> GeminiAnalysisResponse:
        parsed_struct: GeminiStructuredAnalysisOutput | None = None
        if entry.structured_output is not None:
            try:
                parsed_struct = GeminiStructuredAnalysisOutput.model_validate(
                    entry.structured_output
                )
            except Exception:
                parsed_struct = None
        return GeminiAnalysisResponse(
            id=entry.id,
            session_id=entry.session_id,
            aggregate_id=entry.aggregate_id,
            student_id=entry.student_id,
            requested_by_user_id=entry.requested_by_user_id,
            status=entry.status,
            model_name=entry.model_name,
            prompt_version=entry.prompt_version,
            input_payload_bytes=entry.input_payload_bytes,
            analysis_summary=entry.analysis_summary,
            structured_output=parsed_struct,
            observation_status=entry.observation_status,
            error_code=entry.error_code,
            error_message=entry.error_message,
            retry_count=entry.retry_count,
            latency_ms=entry.latency_ms,
            analyzed_at=entry.analyzed_at,
            created_at=entry.created_at,
            updated_at=entry.updated_at,
        )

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

        if mon_session.student_id != user_id:
            await self._record_audit(
                actor_user_id=user_id,
                session_id=session_id,
                action="VIEW_SESSION_DETAIL",
                resource_type="MonitoringSession",
                resource_id=str(session_id),
            )

        signals_count = await self._repo.count_signals_by_session(session_id)
        anomalies = await self._repo.get_session_anomalies(session_id)
        recent_signals = await self._repo.list_signals_by_session(session_id, limit=50)

        return MonitoringSessionDetailResponse(
            id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            status=mon_session.status,
            camera_state=mon_session.camera_state,
            started_at=mon_session.started_at,
            stopped_at=mon_session.stopped_at,
            paused_at=mon_session.paused_at,
            resumed_at=mon_session.resumed_at,
            total_paused_seconds=mon_session.total_paused_seconds,
            retention_expires_at=mon_session.retention_expires_at,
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
        """Aggregate session telemetry counts, anomalies, and Gemini summary."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if not self._is_session_owner_or_instructor(
            mon_session, user_id, is_privileged
        ):
            raise ForbiddenError(
                message="You do not have permission to view this monitoring session."
            )

        if mon_session.student_id != user_id:
            await self._record_audit(
                actor_user_id=user_id,
                session_id=session_id,
                action="VIEW_SESSION_SUMMARY",
                resource_type="MonitoringSession",
                resource_id=str(session_id),
            )

        total_signals = await self._repo.count_signals_by_session(session_id)
        signal_counts = await self._repo.get_session_signal_counts(session_id)
        anomalies = await self._repo.get_session_anomalies(session_id)
        latest_agg = await self._repo.get_latest_aggregate(session_id)
        latest_gemini = await self._repo.get_latest_gemini_analysis(session_id)

        duration_seconds: float | None = None
        if mon_session.stopped_at:
            duration_seconds = (
                _as_utc(mon_session.stopped_at) - _as_utc(mon_session.started_at)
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
            aggregate=(
                MonitoringAggregateResponse.model_validate(latest_agg)
                if latest_agg is not None
                else None
            ),
            latest_gemini_analysis=(
                self._map_gemini_analysis(latest_gemini)
                if latest_gemini is not None
                else None
            ),
        )

    async def compute_and_get_aggregate(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        is_privileged: bool = False,
        *,
        persist: bool = True,
    ) -> MonitoringAggregateResponse:
        """Compute time-windowed observational metrics for a monitoring session."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if not self._is_session_owner_or_instructor(
            mon_session, user_id, is_privileged
        ):
            raise ForbiddenError(
                message=(
                    "You do not have permission to access this monitoring aggregate."
                )
            )

        if mon_session.student_id != user_id:
            await self._record_audit(
                actor_user_id=user_id,
                session_id=session_id,
                action="VIEW_SESSION_AGGREGATE",
                resource_type="MonitoringAggregate",
                resource_id=str(session_id),
            )

        class_id = (
            mon_session.attempt.assessment.class_id
            if mon_session.attempt and mon_session.attempt.assessment
            else None
        )
        cfg = await self.get_effective_config(class_id=class_id)
        signals = await self._repo.list_all_signals_by_session_ordered(session_id)
        agg = self._event_aggregator.build_aggregate(
            mon_session,
            signals,
            face_absence_threshold=cfg.face_absence_threshold_seconds,
            off_screen_threshold=cfg.off_screen_gaze_threshold_seconds,
        )
        if persist:
            agg = await self._repo.save_aggregate(agg)
        return MonitoringAggregateResponse.model_validate(agg)

    async def analyze_session_with_gemini(
        self,
        session_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        is_privileged: bool = False,
        *,
        force: bool = False,
    ) -> GeminiAnalysisResponse:
        """Run Google Gemini analysis on aggregated non-PII session telemetry."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if not self._is_instructor_or_admin(mon_session, actor_user_id, is_privileged):
            raise ForbiddenError(
                message=(
                    "Only authorized class instructors or admins may run "
                    "Gemini monitoring analysis."
                )
            )

        class_id = (
            mon_session.attempt.assessment.class_id
            if mon_session.attempt and mon_session.attempt.assessment
            else None
        )
        cfg = await self.get_effective_config(class_id=class_id)

        if not force:
            latest = await self._repo.get_latest_gemini_analysis(session_id)
            if (
                latest is not None
                and latest.status == GeminiAnalysisStatus.COMPLETED.value
            ):
                elapsed = (
                    datetime.now(UTC) - _as_utc(latest.created_at)
                ).total_seconds()
                if elapsed < cfg.gemini_analysis_interval_seconds:
                    return self._map_gemini_analysis(latest)

        signals = await self._repo.list_all_signals_by_session_ordered(session_id)
        agg = self._event_aggregator.build_aggregate(
            mon_session,
            signals,
            face_absence_threshold=cfg.face_absence_threshold_seconds,
            off_screen_threshold=cfg.off_screen_gaze_threshold_seconds,
        )
        saved_agg: MonitoringAggregate = await self._repo.save_aggregate(agg)

        outcome = await self._gemini_analyzer.analyze_session(
            mon_session,
            saved_agg,
            signals,
            enabled_override=cfg.gemini_analysis_enabled,
        )

        record = GeminiAnalysis(
            session_id=session_id,
            aggregate_id=saved_agg.id,
            student_id=mon_session.student_id,
            requested_by_user_id=actor_user_id,
            status=outcome.status,
            model_name=outcome.model_name,
            prompt_version=outcome.prompt_version,
            input_payload_bytes=outcome.input_payload_bytes,
            input_snapshot=outcome.input_snapshot,
            analysis_summary=outcome.analysis_summary,
            structured_output=(
                outcome.structured_output.model_dump(mode="json")
                if outcome.structured_output is not None
                else None
            ),
            observation_status=saved_agg.observation_status,
            error_code=outcome.error_code,
            error_message=outcome.error_message,
            retry_count=outcome.retry_count,
            latency_ms=outcome.latency_ms,
            analyzed_at=(
                datetime.now(UTC)
                if outcome.status == GeminiAnalysisStatus.COMPLETED.value
                else None
            ),
        )
        saved_analysis = await self._repo.save_gemini_analysis(record)

        await self._record_audit(
            actor_user_id=actor_user_id,
            session_id=session_id,
            action="TRIGGER_GEMINI_ANALYSIS",
            resource_type="GeminiAnalysis",
            resource_id=str(saved_analysis.id),
            metadata={"status": saved_analysis.status, "force": force},
        )

        return self._map_gemini_analysis(saved_analysis)

    async def list_session_analyses(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        is_privileged: bool = False,
    ) -> MonitoringSessionAnalysesResponse:
        """Retrieve aggregate and Gemini analysis history for teacher/admin."""
        mon_session = await self._repo.get_session_by_id(session_id)
        if not mon_session:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")

        if not self._is_instructor_or_admin(mon_session, user_id, is_privileged):
            raise ForbiddenError(
                message=(
                    "Only authorized class instructors or admins may inspect "
                    "AI analysis reports."
                )
            )

        await self._record_audit(
            actor_user_id=user_id,
            session_id=session_id,
            action="VIEW_GEMINI_ANALYSES",
            resource_type="GeminiAnalysis",
            resource_id=str(session_id),
        )

        agg = await self._repo.get_latest_aggregate(session_id)
        if agg is None:
            signals = await self._repo.list_all_signals_by_session_ordered(session_id)
            if signals:
                computed = self._event_aggregator.build_aggregate(mon_session, signals)
                agg = await self._repo.save_aggregate(computed)

        analyses = await self._repo.list_gemini_analyses(session_id)
        return MonitoringSessionAnalysesResponse(
            session_id=session_id,
            aggregate=(
                MonitoringAggregateResponse.model_validate(agg)
                if agg is not None
                else None
            ),
            analyses=[self._map_gemini_analysis(a) for a in analyses],
        )

    # ==========================================================================
    # CONFIGURATION, RETENTION & AUDIT QUERIES
    # ==========================================================================

    async def get_effective_config(
        self,
        class_id: uuid.UUID | None = None,
    ) -> MonitoringConfigurationResponse:
        """Resolve effective monitoring thresholds from DB overrides or Settings."""
        db_cfg = await self._repo.get_configuration(class_id=class_id)
        if db_cfg is not None:
            return MonitoringConfigurationResponse(
                scope_type=db_cfg.scope_type,
                class_id=db_cfg.class_id,
                mediapipe_enabled=db_cfg.mediapipe_enabled,
                processing_fps=db_cfg.processing_fps,
                face_absence_threshold_seconds=db_cfg.face_absence_threshold_seconds,
                off_screen_gaze_threshold_seconds=db_cfg.off_screen_gaze_threshold_seconds,
                head_yaw_threshold_degrees=db_cfg.head_yaw_threshold_degrees,
                head_pitch_threshold_degrees=db_cfg.head_pitch_threshold_degrees,
                confidence_threshold=db_cfg.confidence_threshold,
                gemini_analysis_enabled=(
                    db_cfg.gemini_analysis_enabled
                    and self._settings.is_gemini_monitoring_enabled
                ),
                gemini_analysis_interval_seconds=db_cfg.gemini_analysis_interval_seconds,
                retention_days=db_cfg.retention_days,
            )

        return MonitoringConfigurationResponse(
            scope_type="GLOBAL",
            class_id=None,
            mediapipe_enabled=self._settings.MONITORING_MEDIAPIPE_ENABLED,
            processing_fps=self._settings.MONITORING_MEDIAPIPE_FPS,
            face_absence_threshold_seconds=self._settings.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS,
            off_screen_gaze_threshold_seconds=(
                self._settings.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS
            ),
            head_yaw_threshold_degrees=self._settings.MONITORING_HEAD_YAW_THRESHOLD_DEGREES,
            head_pitch_threshold_degrees=self._settings.MONITORING_HEAD_PITCH_THRESHOLD_DEGREES,
            confidence_threshold=self._settings.MONITORING_CONFIDENCE_THRESHOLD,
            gemini_analysis_enabled=self._settings.is_gemini_monitoring_enabled,
            gemini_analysis_interval_seconds=self._settings.GEMINI_ANALYSIS_INTERVAL,
            retention_days=self._settings.MONITORING_RETENTION_DAYS,
        )

    async def update_config(
        self,
        payload: MonitoringConfigurationUpdate,
        actor_user_id: uuid.UUID,
    ) -> MonitoringConfigurationResponse:
        """Persist updated GLOBAL or CLASS monitoring thresholds (ADMIN only)."""
        scope = "CLASS" if payload.class_id is not None else "GLOBAL"
        current = await self.get_effective_config(class_id=payload.class_id)
        values = {
            "mediapipe_enabled": (
                payload.mediapipe_enabled
                if payload.mediapipe_enabled is not None
                else current.mediapipe_enabled
            ),
            "processing_fps": (
                payload.processing_fps
                if payload.processing_fps is not None
                else current.processing_fps
            ),
            "face_absence_threshold_seconds": (
                payload.face_absence_threshold_seconds
                if payload.face_absence_threshold_seconds is not None
                else current.face_absence_threshold_seconds
            ),
            "off_screen_gaze_threshold_seconds": (
                payload.off_screen_gaze_threshold_seconds
                if payload.off_screen_gaze_threshold_seconds is not None
                else current.off_screen_gaze_threshold_seconds
            ),
            "head_yaw_threshold_degrees": (
                payload.head_yaw_threshold_degrees
                if payload.head_yaw_threshold_degrees is not None
                else current.head_yaw_threshold_degrees
            ),
            "head_pitch_threshold_degrees": (
                payload.head_pitch_threshold_degrees
                if payload.head_pitch_threshold_degrees is not None
                else current.head_pitch_threshold_degrees
            ),
            "confidence_threshold": (
                payload.confidence_threshold
                if payload.confidence_threshold is not None
                else current.confidence_threshold
            ),
            "gemini_analysis_enabled": (
                payload.gemini_analysis_enabled
                if payload.gemini_analysis_enabled is not None
                else self._settings.is_gemini_monitoring_enabled
            ),
            "gemini_analysis_interval_seconds": (
                payload.gemini_analysis_interval_seconds
                if payload.gemini_analysis_interval_seconds is not None
                else current.gemini_analysis_interval_seconds
            ),
            "retention_days": (
                payload.retention_days
                if payload.retention_days is not None
                else current.retention_days
            ),
        }
        updated = await self._repo.upsert_configuration(
            scope_type=scope,
            class_id=payload.class_id,
            values=values,
            updated_by=actor_user_id,
        )
        await self._record_audit(
            actor_user_id=actor_user_id,
            session_id=None,
            action="UPDATE_MONITORING_CONFIG",
            resource_type="MonitoringConfiguration",
            resource_id=str(updated.id),
            metadata={
                "scope": scope,
                "class_id": str(payload.class_id) if payload.class_id else None,
            },
        )
        return MonitoringConfigurationResponse.model_validate(updated)

    async def purge_expired_data(
        self, actor_user_id: uuid.UUID
    ) -> RetentionPurgeResponse:
        """Delete expired non-active monitoring sessions under retention policy."""
        now = datetime.now(UTC)
        purged_count = await self._repo.purge_expired_sessions(now)
        await self._record_audit(
            actor_user_id=actor_user_id,
            session_id=None,
            action="PURGE_EXPIRED_MONITORING",
            resource_type="MonitoringSession",
            metadata={"purged_count": purged_count},
        )
        return RetentionPurgeResponse(
            purged_sessions_count=purged_count,
            executed_at=now,
        )

    async def list_audit_logs(
        self,
        *,
        session_id: uuid.UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[MonitoringAuditLogResponse]:
        """List immutable monitoring access and governance audit records."""
        rows = await self._repo.list_audit_logs(
            session_id=session_id, limit=limit, offset=offset
        )
        return [MonitoringAuditLogResponse.model_validate(r) for r in rows]
