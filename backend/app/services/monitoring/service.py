"""Domain orchestration service for Phase 9 AI Observational Monitoring.

Coordinates session lifecycle (start/pause/resume/stop), validated telemetry
ingestion with deduplication & rate limiting, deterministic event aggregation,
Gemini temporal analysis, configuration resolution, retention purge, and audit logging.
"""

import asyncio
import hashlib
import logging
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import (
    AppException,
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from backend.app.infrastructure.redis import RedisService
from backend.app.models.assessment import AssessmentAttempt, AttemptStatus
from backend.app.models.classroom import ClassroomSessionStatus
from backend.app.models.course import Enrollment, EnrollmentStatus
from backend.app.models.monitoring import (
    CameraState,
    GeminiAnalysis,
    GeminiAnalysisStatus,
    MonitoringAggregate,
    MonitoringAuditLog,
    MonitoringEventType,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.models.teacher import (
    AlertSeverity,
    AlertStatus,
    AlertType,
    TeacherAlert,
)
from backend.app.repositories.monitoring_repository import MonitoringRepository
from backend.app.schemas.classroom import (
    ClassroomAttentionNoticeResponse,
    ClassroomMonitoringSummaryResponse,
)
from backend.app.schemas.monitoring import (
    SUPPORTED_OBSERVATION_QUALITIES,
    GeminiAnalysisResponse,
    GeminiStructuredAnalysisOutput,
    MonitoringAggregateResponse,
    MonitoringAuditLogResponse,
    MonitoringConfigurationResponse,
    MonitoringConfigurationUpdate,
    MonitoringEventListResponse,
    MonitoringEventResponse,
    MonitoringSessionAnalysesResponse,
    MonitoringSessionDetailResponse,
    MonitoringSummaryResponse,
    MonitoringVersionInfoResponse,
    ObservationSignalBatchCreate,
    ObservationSignalCreate,
    ObservationSignalResponse,
    RetentionPurgeResponse,
)
from backend.app.services.classroom_realtime import classroom_realtime_manager
from backend.app.services.monitoring.aggregator import EventAggregationService
from backend.app.services.monitoring.detectors import (
    AnomalyAggregator,
    BrowserFocusDetector,
    CameraStateDetector,
    FacePresenceDetector,
    GazeAttentionDetector,
    compute_finalization_watermark,
    compute_max_step_target,
    evaluate_signal_eligibility,
    find_finalizable_anomalies,
    is_recovery_confirmed,
)
from backend.app.services.monitoring.gemini_client import (
    GeminiMonitoringAnalyzer,
    UrllibGeminiTransport,
)
from backend.app.services.teacher_realtime import teacher_realtime_manager

logger = logging.getLogger(__name__)

VALID_SIGNAL_TYPES: frozenset[str] = frozenset(sig.value for sig in SignalType)

_PROCESS_LOCAL_RATE_BUCKETS: dict[str, int] = {}
_SESSION_INGEST_LOCKS: dict[uuid.UUID, asyncio.Lock] = {}
_SESSION_SEEN_EVENT_IDS: dict[uuid.UUID, set[str]] = {}


def reset_local_rate_buckets() -> None:
    """Clear in-process fallback ingest rate buckets (for test isolation)."""
    _PROCESS_LOCAL_RATE_BUCKETS.clear()
    _SESSION_INGEST_LOCKS.clear()
    _SESSION_SEEN_EVENT_IDS.clear()


def _get_session_ingest_lock(session_id: uuid.UUID) -> asyncio.Lock:
    """Return a per-session asyncio lock so concurrent packets for the same
    session serialize temporal window analysis without blocking other sessions.
    """
    lock = _SESSION_INGEST_LOCKS.get(session_id)
    if lock is None:
        if len(_SESSION_INGEST_LOCKS) > 2048:
            # Prune unlocked entries to bound memory
            unlocked = [k for k, v in _SESSION_INGEST_LOCKS.items() if not v.locked()]
            for k in unlocked[:1024]:
                _SESSION_INGEST_LOCKS.pop(k, None)
        lock = asyncio.Lock()
        _SESSION_INGEST_LOCKS[session_id] = lock
    return lock


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_optional_iso_utc(raw: Any) -> datetime | None:
    if isinstance(raw, str) and raw.strip():
        try:
            return _as_utc(datetime.fromisoformat(raw.strip().replace("Z", "+00:00")))
        except ValueError:
            pass
    return None


def _parse_iso_utc(raw: Any, fallback: datetime) -> datetime:
    parsed = _parse_optional_iso_utc(raw)
    return parsed if parsed is not None else _as_utc(fallback)


def _parse_optional_uuid(raw: Any) -> uuid.UUID | None:
    if isinstance(raw, uuid.UUID):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return uuid.UUID(raw.strip())
        except ValueError:
            return None
    return None


def _build_config_snapshot(
    cfg: MonitoringConfigurationResponse,
    captured_at: datetime,
) -> dict[str, Any]:
    return {
        "captured_at": _as_utc(captured_at).isoformat(),
        "scope_type": cfg.scope_type,
        "class_id": str(cfg.class_id) if cfg.class_id else None,
        "mediapipe_enabled": cfg.mediapipe_enabled,
        "processing_fps": cfg.processing_fps,
        "face_absence_threshold_seconds": cfg.face_absence_threshold_seconds,
        "off_screen_gaze_threshold_seconds": cfg.off_screen_gaze_threshold_seconds,
        "head_yaw_threshold_degrees": cfg.head_yaw_threshold_degrees,
        "head_pitch_threshold_degrees": cfg.head_pitch_threshold_degrees,
        "confidence_threshold": cfg.confidence_threshold,
    }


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
            settings=self._settings,
            redis_svc=self._redis,
        )

    # ==========================================================================
    # SESSION LIFECYCLE
    # ==========================================================================

    async def start_session(
        self,
        attempt_id: uuid.UUID | None = None,
        student_id: uuid.UUID | None = None,
        camera_state: str = CameraState.CAMERA_AVAILABLE.value,
        client_metadata: dict[str, Any] | None = None,
        *,
        classroom_session_id: uuid.UUID | None = None,
    ) -> MonitoringSession:
        """Start or attach an active session for an attempt or classroom."""
        if student_id is None or (attempt_id is None and classroom_session_id is None):
            raise ValidationError(
                message=(
                    "Monitoring session requires either attempt_id "
                    "or classroom_session_id."
                )
            )

        if classroom_session_id is not None:
            return await self._start_or_attach_classroom_session(
                classroom_session_id=classroom_session_id,
                student_id=student_id,
                camera_state=camera_state,
                client_metadata=client_metadata,
            )

        assert attempt_id is not None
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
        from backend.app.models.assessment import Assessment

        attempt_class_id = await self._session.scalar(
            select(Assessment.class_id).where(Assessment.id == attempt.assessment_id)
        )
        eff_cfg = await self.get_effective_config(class_id=attempt_class_id)
        session_client_meta = {
            **(client_metadata or {}),
            "config_snapshot": _build_config_snapshot(eff_cfg, now),
        }
        mon_session = MonitoringSession(
            attempt_id=attempt_id,
            classroom_session_id=None,
            student_id=student_id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=camera_state,
            started_at=now,
            retention_expires_at=now + timedelta(days=retention_days),
            client_metadata=session_client_meta,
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

    async def _start_or_attach_classroom_session(
        self,
        *,
        classroom_session_id: uuid.UUID,
        student_id: uuid.UUID,
        camera_state: str,
        client_metadata: dict[str, Any] | None = None,
    ) -> MonitoringSession:
        """Idempotently start/attach one active session per (room, student)."""
        cs, caller = await self._repo.get_classroom_context_for_ingest(
            classroom_session_id,
            student_id,
        )
        if cs is None:
            raise NotFoundError(
                message=f"Classroom session {classroom_session_id} was not found."
            )
        if cs.status != ClassroomSessionStatus.LIVE.value:
            raise ConflictError(
                message=(
                    "Background AI monitoring requires an active LIVE classroom "
                    f"(current: {cs.status})."
                )
            )
        if caller is None:
            raise NotFoundError(message="Authenticated user not found.")
        if cs.host_id == student_id:
            raise ForbiddenError(
                message="Classroom host does not initiate student monitoring sessions."
            )

        enrolled = await self._session.scalar(
            select(Enrollment.id).where(
                Enrollment.class_id == cs.class_id,
                Enrollment.student_id == student_id,
                Enrollment.status == EnrollmentStatus.ACTIVE.value,
            )
        )
        if enrolled is None:
            raise ForbiddenError(
                message=(
                    "You must be actively enrolled in this class "
                    "to join classroom monitoring."
                )
            )

        existing = await self._repo.get_active_session_by_classroom_student(
            classroom_session_id,
            student_id,
        )
        if existing is not None:
            now = datetime.now(UTC)
            if existing.status == MonitoringSessionStatus.PAUSED.value:
                if existing.paused_at is not None:
                    paused_delta = max(
                        0.0, (now - _as_utc(existing.paused_at)).total_seconds()
                    )
                    existing.total_paused_seconds = round(
                        float(existing.total_paused_seconds or 0.0) + paused_delta, 2
                    )
                existing.status = MonitoringSessionStatus.ACTIVE.value
                existing.resumed_at = now
                existing.paused_at = None
            existing.camera_state = camera_state
            if client_metadata:
                merged_meta = dict(existing.client_metadata or {})
                merged_meta.update(client_metadata)
                existing.client_metadata = merged_meta
            return await self._repo.update_session(existing)

        now = datetime.now(UTC)
        retention_days = self._settings.MONITORING_RETENTION_DAYS
        eff_cfg = await self.get_effective_config(class_id=cs.class_id)
        mon_session = MonitoringSession(
            attempt_id=None,
            classroom_session_id=classroom_session_id,
            student_id=student_id,
            status=MonitoringSessionStatus.ACTIVE.value,
            camera_state=camera_state,
            started_at=now,
            retention_expires_at=now + timedelta(days=retention_days),
            client_metadata={
                **(client_metadata or {}),
                "context_type": "ONLINE_CLASSROOM",
                "classroom_session_id": str(classroom_session_id),
                "config_snapshot": _build_config_snapshot(eff_cfg, now),
            },
        )
        created_session = await self._repo.create_session(mon_session)

        init_sig_type = (
            SignalType.CAMERA_DISABLED.value
            if camera_state == CameraState.CAMERA_DISABLED.value
            else SignalType.CAMERA_STATE_CHANGED.value
        )
        init_signal = ObservationSignal(
            session_id=created_session.id,
            attempt_id=None,
            student_id=student_id,
            signal_type=init_sig_type,
            signal_value=camera_state,
            confidence=1.0,
            timestamp=now,
            source="classroom_background_monitor",
            signal_metadata={"initial_state": True},
        )
        await self._repo.save_signals([init_signal])

        logger.info(
            "classroom_monitoring_session_started",
            extra={
                "session_id": str(created_session.id),
                "classroom_session_id": str(classroom_session_id),
                "student_id": str(student_id),
                "camera_state": camera_state,
            },
        )
        return created_session

    async def stop_classroom_student_session(
        self,
        *,
        classroom_session_id: uuid.UUID,
        student_id: uuid.UUID,
        reason: str = "student_left_classroom",
    ) -> MonitoringSession | None:
        """Finalize active/paused background monitoring when student leaves room."""
        existing = await self._repo.get_active_session_by_classroom_student(
            classroom_session_id,
            student_id,
        )
        if existing is None:
            return None
        return await self.stop_session(
            session_id=existing.id,
            student_id=student_id,
            reason=reason,
        )

    async def stop_all_classroom_sessions(
        self,
        *,
        classroom_session_id: uuid.UUID,
        reason: str = "classroom_session_ended",
    ) -> int:
        """Close all open monitoring sessions and finalize aggregates when room ends."""
        active_sessions = await self._repo.list_sessions_by_classroom(
            classroom_session_id,
            active_only=True,
        )
        stopped_count = 0
        for mon_session in active_sessions:
            await self.stop_session(
                session_id=mon_session.id,
                student_id=mon_session.student_id,
                reason=reason,
            )
            stopped_count += 1
        return stopped_count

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

        # Finalize any OPEN temporal anomalies and persist final aggregate gracefully
        try:
            existing_anomalies = await self._repo.get_session_temporal_anomalies(
                session_id
            )
            fin_updates = find_finalizable_anomalies(
                existing_anomalies,
                finalization_watermark=now,
                session_stopped=True,
            )
            if fin_updates:
                await self._repo.persist_ingestion_atomic(
                    session_id=session_id,
                    signals=[],
                    update_signal_metadata=fin_updates,
                    commit=True,
                )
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

    async def validate_ws_handshake(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> uuid.UUID:
        """Verify active user, session ownership, and ACTIVE status in one DB call."""
        (
            active_user_id,
            session_student_id,
            session_status,
        ) = await self._repo.get_ws_handshake_state(session_id, user_id)
        if active_user_id is None:
            raise AuthenticationError(
                message="Authenticated user account is missing or inactive."
            )
        if session_student_id is None:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")
        if session_student_id != active_user_id:
            raise ForbiddenError(
                message="You do not have permission to access this monitoring session."
            )
        if session_status != MonitoringSessionStatus.ACTIVE.value:
            raise ConflictError(
                message=(
                    f"Monitoring session {session_id} is not active "
                    f"(status: {session_status})."
                )
            )
        return active_user_id

    async def validate_session_ownership(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
    ) -> MonitoringSession:
        """Validate session existence, ownership, and active state for streaming."""
        mon_session = await self._repo.get_session_for_ingest(session_id)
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

    @staticmethod
    async def enforce_ingest_rate_limit(
        session_id: uuid.UUID,
        settings: Settings,
        redis_svc: RedisService | None = None,
        local_buckets: dict[str, int] | None = None,
    ) -> None:
        """Enforce per-session ingest rate limit via Redis with local fallback.

        Executed before acquiring database pool connections or row locks so rate
        checks and Redis network round-trips never extend PostgreSQL lock hold time.
        """
        limit = settings.MONITORING_INGEST_RATE_LIMIT_PER_MINUTE
        minute_bucket = int(datetime.now(UTC).timestamp() // 60)
        key = f"monitoring:ingest_rate:{session_id}:{minute_bucket}"
        count: int | None = None
        if redis_svc is not None:
            count = await redis_svc.incr_with_expiry(key, 120)
        if count is None:
            buckets = (
                local_buckets
                if local_buckets is not None
                else _PROCESS_LOCAL_RATE_BUCKETS
            )
            if len(buckets) > 512:
                min_keep = minute_bucket - 1
                stale_keys = [
                    k for k in buckets if int(k.rsplit(":", 1)[-1]) < min_keep
                ]
                for stale_key in stale_keys:
                    buckets.pop(stale_key, None)
            count = buckets.get(key, 0) + 1
            buckets[key] = count
        if count > limit:
            raise AppException(
                code="TOO_MANY_REQUESTS",
                message="Monitoring telemetry rate limit exceeded for this session.",
                status_code=429,
            )

    async def _enforce_ingest_rate_limit(self, session_id: uuid.UUID) -> None:
        await self.enforce_ingest_rate_limit(
            session_id=session_id,
            settings=self._settings,
            redis_svc=self._redis,
            local_buckets=self._local_rate_buckets,
        )

    def _validate_signal_packet(
        self,
        signal: ObservationSignalCreate,
        mon_session: MonitoringSession,
        now_utc: datetime,
        *,
        batch_schema_version: str | None = None,
        batch_model_version: str | None = None,
        batch_client_processing_version: str | None = None,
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

        meta = dict(signal.signal_metadata or {})
        session_meta = mon_session.client_metadata or {}

        schema_ver = str(
            signal.schema_version
            or batch_schema_version
            or meta.get("schema_version")
            or session_meta.get("schema_version")
            or self._settings.MONITORING_DEFAULT_SCHEMA_VERSION
        ).strip()
        if schema_ver not in self._settings.MONITORING_SUPPORTED_SCHEMA_VERSIONS:
            raise ValidationError(
                message=(
                    f"Unsupported observation schema_version '{schema_ver}'. "
                    f"Supported: {self._settings.MONITORING_SUPPORTED_SCHEMA_VERSIONS}."
                )
            )

        model_ver = str(
            signal.model_version
            or batch_model_version
            or meta.get("model_version")
            or session_meta.get("mediapipe_model_version")
            or session_meta.get("model_version")
            or self._settings.MONITORING_DEFAULT_MODEL_VERSION
        ).strip()
        if model_ver not in self._settings.MONITORING_SUPPORTED_MODEL_VERSIONS:
            raise ValidationError(
                message=(
                    f"Unsupported observation model_version '{model_ver}'. "
                    f"Supported: {self._settings.MONITORING_SUPPORTED_MODEL_VERSIONS}."
                )
            )

        proc_ver = str(
            signal.client_processing_version
            or batch_client_processing_version
            or meta.get("client_processing_version")
            or session_meta.get("client_processing_version")
            or self._settings.MONITORING_DEFAULT_CLIENT_PROCESSING_VERSION
        ).strip()
        if (
            proc_ver
            not in self._settings.MONITORING_SUPPORTED_CLIENT_PROCESSING_VERSIONS
        ):
            raise ValidationError(
                message=(
                    f"Unsupported client_processing_version '{proc_ver}'. Supported: "
                    f"{self._settings.MONITORING_SUPPORTED_CLIENT_PROCESSING_VERSIONS}."
                )
            )

        raw_quality = signal.quality or meta.get("quality")
        if raw_quality is not None:
            quality_str = str(raw_quality).strip().upper()
            if quality_str not in SUPPORTED_OBSERVATION_QUALITIES:
                raise ValidationError(
                    message=f"Unsupported observation quality '{raw_quality}'."
                )
        else:
            if signal.signal_type in (
                SignalType.UNKNOWN.value,
                SignalType.INSUFFICIENT_EVIDENCE.value,
            ):
                quality_str = "UNKNOWN"
            elif signal.signal_type in (
                SignalType.CAMERA_UNAVAILABLE.value,
                SignalType.CAMERA_DISABLED.value,
                SignalType.CAMERA_STREAM_INTERRUPTED.value,
                SignalType.CAMERA_OCCLUDED.value,
            ):
                quality_str = "INSUFFICIENT"
            elif signal.confidence >= 0.8:
                quality_str = "HIGH"
            elif signal.confidence >= self._settings.MONITORING_CONFIDENCE_THRESHOLD:
                quality_str = "MEDIUM"
            else:
                quality_str = "LOW"

        meta["schema_version"] = schema_ver
        meta["model_version"] = model_ver
        meta["client_processing_version"] = proc_ver
        meta["quality"] = quality_str
        meta["captured_at"] = sig_ts.isoformat()
        meta["received_at"] = now_utc.isoformat()
        signal.schema_version = schema_ver
        signal.model_version = model_ver
        signal.client_processing_version = proc_ver
        signal.quality = quality_str
        signal.captured_at = sig_ts
        signal.signal_metadata = meta

    async def ingest_batch(
        self,
        session_id: uuid.UUID,
        student_id: uuid.UUID,
        batch: ObservationSignalBatchCreate,
        *,
        preloaded_session: MonitoringSession | None = None,
        rate_limit_checked: bool = False,
    ) -> list[ObservationSignal]:
        """Validate, deduplicate, normalize, and persist observation signals."""
        if len(batch.signals) > self._settings.MONITORING_MAX_SIGNALS_PER_BATCH:
            raise ValidationError(
                message=(
                    f"Batch exceeds maximum allowed size of "
                    f"{self._settings.MONITORING_MAX_SIGNALS_PER_BATCH} signals."
                )
            )

        if not rate_limit_checked:
            await self._enforce_ingest_rate_limit(session_id)

        session_lock = _get_session_ingest_lock(session_id)
        async with session_lock:
            mon_session = (
                preloaded_session
                or await self._repo.acquire_session_for_ingest(session_id)
            )
            if not mon_session:
                raise NotFoundError(
                    message=f"Monitoring session {session_id} not found."
                )

            if mon_session.student_id != student_id:
                raise ForbiddenError(
                    message="No permission to transmit telemetry for this session."
                )

            if mon_session.status != MonitoringSessionStatus.ACTIVE.value:
                # Graceful degradation: ignore signals for paused/stopped sessions
                logger.warning(
                    "telemetry_ignored_inactive_session",
                    extra={
                        "session_id": str(session_id),
                        "status": mon_session.status,
                    },
                )
                return []

            now_utc = datetime.now(UTC)
            cached_seen = _SESSION_SEEN_EVENT_IDS.get(session_id)
            if cached_seen is None:
                if len(_SESSION_SEEN_EVENT_IDS) > 2048:
                    _SESSION_SEEN_EVENT_IDS.clear()
                cached_seen = set()
                _SESSION_SEEN_EVENT_IDS[session_id] = cached_seen

            seen_in_batch: set[str] = set()
            deduped_signals: list[ObservationSignalCreate] = []
            anon_tuple_counts: Counter[tuple[str, str, str]] = Counter()

            for raw_signal in batch.signals:
                self._validate_signal_packet(
                    raw_signal,
                    mon_session,
                    now_utc,
                    batch_schema_version=batch.schema_version,
                    batch_model_version=batch.model_version,
                    batch_client_processing_version=batch.client_processing_version,
                )
                if not raw_signal.client_event_id:
                    sig_ts_iso = _as_utc(raw_signal.timestamp).isoformat()
                    tkey = (
                        raw_signal.signal_type,
                        str(raw_signal.signal_value or ""),
                        sig_ts_iso,
                    )
                    occ_i = anon_tuple_counts[tkey]
                    anon_tuple_counts[tkey] += 1
                    raw_str = f"{session_id}|{tkey[0]}|{tkey[1]}|{tkey[2]}|{occ_i}"
                    digest = hashlib.sha256(raw_str.encode("utf-8")).hexdigest()[:36]
                    raw_signal.client_event_id = f"auto-{digest}"
                if (
                    raw_signal.client_event_id in cached_seen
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
                    logger.error(
                        "detector_signal_processing_error",
                        extra={
                            "session_id": str(session_id),
                            "signal_type": raw_signal.signal_type,
                            "error": str(e),
                        },
                    )
                    processed_signals.append(raw_signal)

            # 1b. Enforce camera-disabled lifecycle boundary
            optical_frame_types = (
                self._face_detector.SUPPORTED_SIGNALS
                | self._gaze_detector.SUPPORTED_SIGNALS
            ) - {SignalType.UNKNOWN.value}
            active_camera_values = {
                CameraState.CAMERA_STREAM_STARTED.value,
                CameraState.CAMERA_AVAILABLE.value,
            }
            ordered_for_gate = sorted(
                enumerate(processed_signals),
                key=lambda item: (_as_utc(item[1].timestamp), item[0]),
            )
            camera_currently_disabled = (
                mon_session.camera_state == CameraState.CAMERA_DISABLED.value
            )
            gated_signals: list[ObservationSignalCreate] = []
            for _, cand_sig in ordered_for_gate:
                c_type = cand_sig.signal_type
                c_val = (cand_sig.signal_value or "").strip().lower()
                if c_type == SignalType.CAMERA_DISABLED.value or (
                    c_type == SignalType.CAMERA_STATE_CHANGED.value
                    and c_val == CameraState.CAMERA_DISABLED.value
                ):
                    camera_currently_disabled = True
                    gated_signals.append(cand_sig)
                elif (
                    c_type == SignalType.CAMERA_STATE_CHANGED.value
                    and c_val in active_camera_values
                ):
                    camera_currently_disabled = False
                    gated_signals.append(cand_sig)
                elif camera_currently_disabled and c_type in optical_frame_types:
                    logger.debug(
                        "dropped_stale_optical_signal_while_camera_disabled",
                        extra={
                            "session_id": str(session_id),
                            "signal_type": c_type,
                        },
                    )
                    continue
                else:
                    gated_signals.append(cand_sig)

            processed_signals = gated_signals
            if not processed_signals:
                return []

            # 1c. Resolve class context, effective config provenance, and watermark
            alert_ctx = await self._resolve_alert_context(mon_session)
            target_class_ids: list[uuid.UUID] = alert_ctx["class_ids"]
            primary_class_id = target_class_ids[0] if target_class_ids else None
            (
                cfg,
                config_effective_at,
                _,
            ) = await self.get_effective_config_with_provenance(
                class_id=primary_class_id
            )
            session_meta = dict(mon_session.client_metadata or {})
            raw_snap = session_meta.get("config_snapshot")
            has_pre_change_snapshot = False
            pre_change_cfg_dict: dict[str, Any] | None = None
            if config_effective_at is not None and isinstance(raw_snap, dict):
                snap_at = _parse_optional_iso_utc(raw_snap.get("captured_at"))
                if snap_at is not None and snap_at < config_effective_at:
                    has_pre_change_snapshot = True
                    pre_change_cfg_dict = raw_snap

            prev_watermark = _parse_optional_iso_utc(
                session_meta.get("finalization_watermark_iso")
            )
            for cand_sig in processed_signals:
                evaluate_signal_eligibility(
                    cand_sig,
                    settings=self._settings,
                    received_at=now_utc,
                    config_effective_at=config_effective_at,
                    has_pre_change_snapshot=has_pre_change_snapshot,
                    finalization_watermark=prev_watermark,
                )

            coalescing_keys: list[tuple[uuid.UUID, uuid.UUID, str]] = [
                (cid, mon_session.student_id, cat)
                for cid in target_class_ids
                for cat in (
                    "absence",
                    "camera_off",
                    "camera_unavailable",
                    "distracted",
                    "eye_closure",
                    "head_down",
                    "multi_face",
                    "stream_interrupted",
                    "tab_switch",
                )
            ]

            ws_classroom_events: list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]] = []
            ws_teacher_events: list[tuple[uuid.UUID, dict[str, Any]]] = []
            saved_signals: list[ObservationSignal] = []
            selected_specs: list[
                tuple[ObservationSignal, tuple[str, str, str, str]]
            ] = []
            pending_event_ids: list[str] = []

            # Single Atomic DB Transaction:
            # Locks -> DB dedup -> History/Temporal Eval -> Signals/Watermark/Finalize
            # -> Alert Coalesce/Recovery -> COMMIT
            try:
                await self._repo.acquire_ingestion_locks(
                    session_id=mon_session.id,
                    coalescing_keys=coalescing_keys,
                )

                unchecked_ids = [
                    s.client_event_id
                    for s in processed_signals
                    if s.client_event_id and s.client_event_id not in cached_seen
                ]
                if unchecked_ids:
                    db_seen = await self._repo.get_existing_client_event_ids(
                        session_id, unchecked_ids
                    )
                    if db_seen:
                        cached_seen.update(db_seen)
                        processed_signals = [
                            s
                            for s in processed_signals
                            if not s.client_event_id or s.client_event_id not in db_seen
                        ]
                        if not processed_signals:
                            if self._session.in_transaction():
                                await self._session.rollback()
                            return []

                new_watermark = compute_finalization_watermark(
                    prev_watermark, processed_signals, self._settings
                )

                history_signals: list[ObservationSignalCreate] = []
                existing_temporal_anomalies = (
                    await self._repo.get_session_temporal_anomalies(session_id)
                )
                has_persistence_candidates = any(
                    (s.signal_metadata or {}).get("persistence_eligible") is True
                    for s in processed_signals
                )

                if has_persistence_candidates:
                    max_step = compute_max_step_target(self._settings)
                    min_lookback = max(
                        float(self._settings.MONITORING_MEDIUM_WINDOW_SECONDS) + 15.0,
                        75.0,
                    )
                    earliest_ts = min(_as_utc(s.timestamp) for s in processed_signals)
                    latest_ts = max(_as_utc(s.timestamp) for s in processed_signals)
                    history_rows = await self._repo.get_temporal_raw_signals_context(
                        session_id,
                        batch_min_ts=earliest_ts,
                        batch_max_ts=latest_ts,
                        max_step_seconds=max_step,
                        min_lookback_seconds=min_lookback,
                    )
                    default_schema = self._settings.MONITORING_DEFAULT_SCHEMA_VERSION
                    default_model = self._settings.MONITORING_DEFAULT_MODEL_VERSION
                    default_proc = (
                        self._settings.MONITORING_DEFAULT_CLIENT_PROCESSING_VERSION
                    )
                    for h_row in history_rows:
                        h_meta = dict(h_row.signal_metadata or {})
                        if h_meta.get("initial_state"):
                            continue
                        h_meta["db_signal_id"] = str(h_row.id)
                        history_signals.append(
                            ObservationSignalCreate(
                                signal_type=h_row.signal_type,
                                signal_value=h_row.signal_value,
                                confidence=h_row.confidence,
                                timestamp=_as_utc(h_row.timestamp),
                                captured_at=_as_utc(h_row.timestamp),
                                source=h_row.source,
                                client_event_id=h_row.client_event_id,
                                observation_id=h_row.client_event_id or str(h_row.id),
                                schema_version=str(
                                    h_meta.get("schema_version") or default_schema
                                ),
                                model_version=str(
                                    h_meta.get("model_version") or default_model
                                ),
                                client_processing_version=str(
                                    h_meta.get("client_processing_version")
                                    or default_proc
                                ),
                                signal_metadata=h_meta,
                            )
                        )

                combined_window = history_signals + processed_signals
                # Partition by config_effective_at for pre-change vs post-change cfg
                candidate_anomalies: list[ObservationSignalCreate] = []
                open_updates_map: dict[uuid.UUID, dict[str, Any]] = {}

                try:
                    if (
                        config_effective_at is not None
                        and has_pre_change_snapshot
                        and pre_change_cfg_dict is not None
                    ):
                        pre_combined = [
                            s
                            for s in combined_window
                            if _as_utc(s.timestamp) < config_effective_at
                        ]
                        pre_batch = [
                            s
                            for s in processed_signals
                            if _as_utc(s.timestamp) < config_effective_at
                        ]
                        post_combined = [
                            s
                            for s in combined_window
                            if _as_utc(s.timestamp) >= config_effective_at
                        ]
                        post_batch = [
                            s
                            for s in processed_signals
                            if _as_utc(s.timestamp) >= config_effective_at
                        ]
                        if pre_batch:
                            candidate_anomalies.extend(
                                self._anomaly_aggregator.evaluate_batch(
                                    pre_combined,
                                    face_absence_threshold=float(
                                        pre_change_cfg_dict.get(
                                            "face_absence_threshold_seconds",
                                            cfg.face_absence_threshold_seconds,
                                        )
                                    ),
                                    off_screen_threshold=float(
                                        pre_change_cfg_dict.get(
                                            "off_screen_gaze_threshold_seconds",
                                            cfg.off_screen_gaze_threshold_seconds,
                                        )
                                    ),
                                    new_batch_only_signals=pre_batch,
                                    existing_temporal_anomalies=(
                                        existing_temporal_anomalies
                                    ),
                                    session_id=mon_session.id,
                                    finalization_watermark=new_watermark,
                                )
                            )
                            for (
                                uid,
                                umeta,
                            ) in self._anomaly_aggregator.last_open_episode_updates:
                                open_updates_map[uid] = umeta
                        if post_batch:
                            candidate_anomalies.extend(
                                self._anomaly_aggregator.evaluate_batch(
                                    post_combined,
                                    face_absence_threshold=(
                                        cfg.face_absence_threshold_seconds
                                    ),
                                    off_screen_threshold=(
                                        cfg.off_screen_gaze_threshold_seconds
                                    ),
                                    new_batch_only_signals=post_batch,
                                    existing_temporal_anomalies=(
                                        existing_temporal_anomalies
                                    ),
                                    session_id=mon_session.id,
                                    finalization_watermark=new_watermark,
                                )
                            )
                            for (
                                uid,
                                umeta,
                            ) in self._anomaly_aggregator.last_open_episode_updates:
                                open_updates_map[uid] = umeta
                    else:
                        candidate_anomalies = self._anomaly_aggregator.evaluate_batch(
                            combined_window,
                            face_absence_threshold=cfg.face_absence_threshold_seconds,
                            off_screen_threshold=cfg.off_screen_gaze_threshold_seconds,
                            new_batch_only_signals=processed_signals,
                            existing_temporal_anomalies=existing_temporal_anomalies,
                            session_id=mon_session.id,
                            finalization_watermark=new_watermark,
                        )
                        for (
                            uid,
                            umeta,
                        ) in self._anomaly_aggregator.last_open_episode_updates:
                            open_updates_map[uid] = umeta
                except Exception as exc:
                    logger.error(
                        "anomaly_aggregator_error",
                        extra={"session_id": str(session_id), "error": str(exc)},
                    )
                    candidate_anomalies = []
                    open_updates_map = {}

                fin_updates = find_finalizable_anomalies(
                    existing_temporal_anomalies,
                    finalization_watermark=new_watermark,
                    session_stopped=False,
                )
                for uid, fmeta in fin_updates:
                    if uid in open_updates_map:
                        merged = dict(open_updates_map[uid])
                        merged.update(fmeta)
                        open_updates_map[uid] = merged
                    else:
                        open_updates_map[uid] = fmeta

                if candidate_anomalies:
                    known_temporal_ids = {
                        str(a.client_event_id)
                        for a in existing_temporal_anomalies
                        if a.client_event_id
                    }
                    non_temporal_ids = [
                        a.client_event_id
                        for a in candidate_anomalies
                        if a.client_event_id
                        and a.client_event_id not in known_temporal_ids
                        and a.signal_type
                        not in (
                            SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
                            SignalType.ANOMALY_REPEATED_STATE.value,
                            SignalType.PROLONGED_EYE_CLOSURE.value,
                            SignalType.ANOMALY_MULTIPLE_PERSONS.value,
                        )
                    ]
                    existing_anomaly_ids = (
                        await self._repo.get_existing_client_event_ids(
                            session_id, non_temporal_ids
                        )
                        if non_temporal_ids
                        else set()
                    )
                    existing_anomaly_ids.update(known_temporal_ids)
                    seen_anomalies: set[str] = set()
                    for anom in candidate_anomalies:
                        if anom.client_event_id:
                            if (
                                anom.client_event_id in existing_anomaly_ids
                                or anom.client_event_id in cached_seen
                                or anom.client_event_id in seen_in_batch
                                or anom.client_event_id in seen_anomalies
                            ):
                                continue
                            seen_anomalies.add(anom.client_event_id)
                        processed_signals.append(anom)

                # Build DB rows
                db_signals: list[ObservationSignal] = []
                latest_camera_state: str | None = None
                for sig in processed_signals:
                    if sig.signal_type == SignalType.CAMERA_STATE_CHANGED.value:
                        if sig.signal_value:
                            latest_camera_state = sig.signal_value
                    elif sig.signal_type == SignalType.CAMERA_DISABLED.value:
                        latest_camera_state = CameraState.CAMERA_DISABLED.value
                    elif sig.signal_type == SignalType.CAMERA_STREAM_INTERRUPTED.value:
                        latest_camera_state = (
                            CameraState.CAMERA_STREAM_INTERRUPTED.value
                        )
                    elif sig.signal_type == SignalType.CAMERA_UNAVAILABLE.value:
                        latest_camera_state = (
                            sig.signal_value or CameraState.CAMERA_UNAVAILABLE.value
                        )
                    elif sig.signal_type in (
                        SignalType.FACE_PRESENT.value,
                        SignalType.MULTIPLE_FACES.value,
                        SignalType.MULTIPLE_FACES_DETECTED.value,
                    ) and (
                        (latest_camera_state or mon_session.camera_state)
                        in {
                            CameraState.CAMERA_UNAVAILABLE.value,
                            CameraState.CAMERA_STREAM_INTERRUPTED.value,
                            CameraState.CAMERA_STREAM_STOPPED.value,
                        }
                    ):
                        latest_camera_state = CameraState.CAMERA_STREAM_STARTED.value

                    if sig.client_event_id:
                        pending_event_ids.append(sig.client_event_id)

                    db_signals.append(
                        ObservationSignal(
                            id=uuid.uuid4(),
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
                    )

                target_camera_state = (
                    latest_camera_state
                    if latest_camera_state
                    and latest_camera_state != mon_session.camera_state
                    else None
                )
                updated_client_meta: dict[str, Any] | None = None
                if new_watermark is not None and (
                    prev_watermark is None or new_watermark > prev_watermark
                ):
                    updated_client_meta = dict(session_meta)
                    updated_client_meta["finalization_watermark_iso"] = (
                        new_watermark.isoformat()
                    )

                saved_signals = await self._repo.persist_ingestion_atomic(
                    session_id=mon_session.id,
                    signals=db_signals,
                    new_camera_state=target_camera_state,
                    new_client_metadata=updated_client_meta,
                    update_signal_metadata=list(open_updates_map.items()),
                    commit=False,
                )
                if target_camera_state is not None:
                    mon_session.camera_state = target_camera_state
                if updated_client_meta is not None:
                    mon_session.client_metadata = updated_client_meta

                if saved_signals:
                    selected_specs = self._select_realtime_anomaly_specs(saved_signals)
                    (
                        ws_classroom_events,
                        ws_teacher_events,
                    ) = await self._execute_in_tx_alerts_and_recovery(
                        mon_session=mon_session,
                        saved_signals=saved_signals,
                        history_signals=history_signals,
                        selected_specs=selected_specs,
                        alert_ctx=alert_ctx,
                    )

                await self._session.commit()
                for eid in pending_event_ids:
                    cached_seen.add(eid)
            except IntegrityError:
                await self._session.rollback()
                _SESSION_SEEN_EVENT_IDS.pop(session_id, None)
                return []
            except Exception:
                if self._session.in_transaction():
                    await self._session.rollback()
                _SESSION_SEEN_EVENT_IDS.pop(session_id, None)
                raise

            # Post-commit WebSocket delivery (non-fatal)
            for room_id, uid, payload_msg in ws_classroom_events:
                try:
                    await classroom_realtime_manager.send_to_user(
                        room_id, uid, payload_msg
                    )
                except Exception as exc:
                    logger.warning(
                        "post_commit_ws_classroom_push_failed session_id=%s error=%s",
                        mon_session.id,
                        exc,
                    )
            for cid, payload_msg in ws_teacher_events:
                try:
                    await teacher_realtime_manager.broadcast_to_class(cid, payload_msg)
                except Exception as exc:
                    logger.warning(
                        "post_commit_ws_teacher_push_failed session_id=%s error=%s",
                        mon_session.id,
                        exc,
                    )

            # Post-commit aggregate snapshot + optional Gemini summary
            if saved_signals and selected_specs:
                primary_sig = selected_specs[0][0]
                for sel_sig, _ in selected_specs:
                    if sel_sig.signal_type in self._SYNTHESIZED_ANOMALY_TYPES:
                        primary_sig = sel_sig
                        break
                await self._run_realtime_anomaly_analysis(
                    mon_session=mon_session,
                    class_id=primary_class_id,
                    trigger_signal=primary_sig,
                )

            return saved_signals

    _CAMERA_DISABLED_SIGNAL_VALUES: frozenset[str] = frozenset(
        {
            "camera_disabled",
            "camera_stream_paused",
            "camera_off_on_join",
            "camera_turned_off",
        }
    )

    _CAMERA_UNAVAILABLE_SIGNAL_VALUES: frozenset[str] = frozenset(
        {
            "camera_unavailable",
            "camera_permission_denied",
            "camera_error",
        }
    )

    _CAMERA_INTERRUPTED_SIGNAL_VALUES: frozenset[str] = frozenset(
        {
            "camera_stream_interrupted",
        }
    )

    _SYNTHESIZED_ANOMALY_TYPES: frozenset[str] = frozenset(
        {
            SignalType.ANOMALY_MULTIPLE_PERSONS.value,
            SignalType.MULTIPLE_PERSON_SIGNAL.value,
            SignalType.ANOMALY_CAMERA_DROPOUT.value,
            SignalType.ANOMALY_STREAM_INTERRUPTED.value,
            SignalType.CAMERA_QUALITY_WARNING.value,
            SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
            SignalType.PROLONGED_ABSENCE_SIGNAL.value,
            SignalType.ANOMALY_REPEATED_STATE.value,
            SignalType.POSSIBLE_ATTENTION_DROP.value,
            SignalType.PROLONGED_EYE_CLOSURE.value,
        }
    )

    async def _resolve_alert_context(
        self, mon_session: MonitoringSession
    ) -> dict[str, Any]:
        """Resolve class IDs, student display name, classroom or assessment context."""
        from backend.app.models.assessment import Assessment
        from backend.app.models.auth import User
        from backend.app.models.course import Class

        target_class_ids: list[uuid.UUID] = []
        cs = None
        assessment = None
        student = None

        if mon_session.classroom_session_id is not None:
            cs, student = await self._repo.get_classroom_context_for_ingest(
                mon_session.classroom_session_id,
                mon_session.student_id,
            )
            if (
                cs is not None
                and cs.status == ClassroomSessionStatus.LIVE.value
                and cs.host_id != mon_session.student_id
            ):
                target_class_ids.append(cs.class_id)
        elif mon_session.attempt_id is not None:
            attempt_stmt = (
                select(AssessmentAttempt, Assessment, User)
                .join(
                    Assessment,
                    AssessmentAttempt.assessment_id == Assessment.id,
                )
                .join(User, AssessmentAttempt.student_id == User.id)
                .where(AssessmentAttempt.id == mon_session.attempt_id)
            )
            row = (await self._session.execute(attempt_stmt)).first()
            if row is not None:
                _attempt, assessment, student = row[0], row[1], row[2]
                if assessment.class_id is not None:
                    target_class_ids.append(assessment.class_id)
                else:
                    enrolled_stmt = (
                        select(Enrollment.class_id)
                        .join(Class, Enrollment.class_id == Class.id)
                        .where(
                            Enrollment.student_id == mon_session.student_id,
                            Enrollment.status == EnrollmentStatus.ACTIVE.value,
                            Class.course_id == assessment.course_id,
                        )
                    )
                    target_class_ids = list(
                        (await self._session.scalars(enrolled_stmt)).all()
                    )

        student_name = (
            (student.full_name or student.email) if student is not None else "Học viên"
        )
        return {
            "class_ids": target_class_ids,
            "classroom_session": cs,
            "assessment": assessment,
            "student": student,
            "student_name": student_name,
        }

    @staticmethod
    def _build_classroom_attention_notice(
        alert: TeacherAlert,
        *,
        classroom_session_id: uuid.UUID,
        student_name: str,
        occurred_at: datetime | None = None,
        recovered: bool | None = None,
        recovered_at: datetime | None = None,
    ) -> ClassroomAttentionNoticeResponse:
        """Build ClassroomAttentionNoticeResponse with full explainability fields."""
        meta = alert.signal_data if isinstance(alert.signal_data, dict) else {}
        occ_ts = (
            occurred_at
            if occurred_at is not None
            else _parse_iso_utc(meta.get("last_detected_at"), alert.created_at)
        )
        is_recovered = bool(meta.get("recovered")) if recovered is None else recovered
        rec_ts = (
            recovered_at
            if recovered_at is not None
            else _parse_optional_iso_utc(meta.get("recovered_at"))
        )
        raw_dur = meta.get("duration_seconds")
        duration_seconds = float(raw_dur) if isinstance(raw_dur, int | float) else None
        raw_count = meta.get("occurrence_count")
        occurrence_count = int(raw_count) if isinstance(raw_count, int | float) else 1
        win_start = _parse_optional_iso_utc(
            meta.get("window_start") or meta.get("episode_started_at")
        )
        win_end = (
            _parse_optional_iso_utc(
                meta.get("window_end") or meta.get("last_detected_at")
            )
            or occ_ts
        )
        raw_src = meta.get("source_observation_ids")
        src_ids = (
            [str(item) for item in raw_src[:25]]
            if isinstance(raw_src, list) and raw_src
            else []
        )
        evidence_summary = (
            str(meta["evidence_summary"])
            if isinstance(meta.get("evidence_summary"), str)
            and meta["evidence_summary"].strip()
            else None
        )
        return ClassroomAttentionNoticeResponse(
            alert_id=alert.id,
            classroom_session_id=classroom_session_id,
            student_id=alert.student_id,
            student_name=student_name,
            alert_type=alert.alert_type,
            signal_type=str(meta.get("signal_type") or alert.alert_type),
            severity=alert.severity,
            status=alert.status,
            title=alert.title,
            message=alert.message,
            occurred_at=occ_ts,
            recovered=is_recovered,
            recovered_at=rec_ts,
            monitoring_session_id=_parse_optional_uuid(
                meta.get("monitoring_session_id") or meta.get("session_id")
            ),
            duration_seconds=duration_seconds,
            occurrence_count=occurrence_count,
            window_start=win_start,
            window_end=win_end,
            evidence_summary=evidence_summary,
            source_observation_ids=src_ids,
        )

    def _select_realtime_anomaly_specs(
        self,
        saved_signals: list[ObservationSignal],
    ) -> list[tuple[ObservationSignal, tuple[str, str, str, str]]]:
        """Collect at most one representative neutral alert spec per category."""
        multi_face_spec = (
            "multi_face",
            AlertSeverity.HIGH.value,
            "{name}: phát hiện nhiều người trong khung hình",
            "Hệ thống ghi nhận nhiều hơn một khuôn mặt trong khung hình của {name} "
            "(chỉ mang tính tham khảo quan sát).",
        )
        camera_off_spec = (
            "camera_off",
            AlertSeverity.HIGH.value,
            "{name}: tắt cam",
            "{name} đang tắt camera hoặc camera chưa được bật trong buổi học.",
        )
        camera_unavailable_spec = (
            "camera_unavailable",
            AlertSeverity.HIGH.value,
            "{name}: không thể truy cập camera",
            (
                "Thiết bị camera của {name} không khả dụng, "
                "bị từ chối quyền hoặc có dấu hiệu nghi ngờ che ống kính."
            ),
        )
        stream_interrupted_spec = (
            "stream_interrupted",
            AlertSeverity.HIGH.value,
            "{name}: gián đoạn luồng camera",
            "Luồng hình ảnh camera của {name} bị gián đoạn bất ngờ.",
        )
        absence_spec = (
            "absence",
            AlertSeverity.MEDIUM.value,
            "{name}: không phát hiện khuôn mặt liên tục",
            "Hệ thống không phát hiện khuôn mặt của {name} trong khung hình liên tục "
            "(chỉ mang tính tham khảo quan sát).",
        )
        attention_spec = (
            "distracted",
            AlertSeverity.MEDIUM.value,
            "{name}: tín hiệu quay đầu / nhìn ra ngoài màn hình",
            "Hệ thống ghi nhận tín hiệu hướng đầu hoặc hướng nhìn ước lượng ra ngoài "
            "vùng màn hình đối với {name} (chỉ mang tính tham khảo quan sát).",
        )
        head_down_spec = (
            "head_down",
            AlertSeverity.MEDIUM.value,
            "{name}: tín hiệu cúi đầu xuống kéo dài",
            "Hệ thống ghi nhận tín hiệu cúi đầu xuống kéo dài của {name} "
            "(có thể đang ghi chép; chỉ mang tính tham khảo quan sát).",
        )
        eye_closure_spec = (
            "eye_closure",
            AlertSeverity.MEDIUM.value,
            "{name}: tín hiệu nhắm mắt kéo dài",
            "Hệ thống ghi nhận tín hiệu nhắm mắt kéo dài của {name} "
            "(2 FPS không đo chớp mắt hay PERCLOS; chỉ mang tính tham khảo quan sát).",
        )
        tab_switch_spec = (
            "tab_switch",
            AlertSeverity.MEDIUM.value,
            "{name}: chuyển cửa sổ / tab trình duyệt",
            "{name} vừa rời cửa sổ buổi học hoặc chuyển sang tab khác.",
        )
        mouth_activity_spec = (
            "mouth_activity",
            AlertSeverity.MEDIUM.value,
            "{name}: tín hiệu cử động miệng / trao đổi kéo dài",
            "Hệ thống ghi nhận cử động miệng lặp lại hoặc kéo dài của {name} "
            "trong lúc làm bài (đề nghị giảng viên kiểm tra trực tiếp).",
        )
        facial_expression_spec = (
            "facial_expression",
            AlertSeverity.MEDIUM.value,
            "{name}: tín hiệu biểu cảm gương mặt bất thường",
            "Hệ thống ghi nhận dấu hiệu biểu cảm gương mặt bất thường của {name} "
            "trong lúc làm bài (đề nghị giảng viên kiểm tra trực tiếp).",
        )
        gaze_glance_spec = (
            "gaze_glance",
            AlertSeverity.MEDIUM.value,
            "{name}: ánh mắt liếc lệch màn hình nhiều lần",
            "Hệ thống ghi nhận ánh mắt của {name} liếc lệch khỏi màn hình nhiều lần "
            "trong thời gian ngắn (đề nghị giảng viên kiểm tra trực tiếp).",
        )
        exam_violation_spec = (
            "exam_violation",
            AlertSeverity.HIGH.value,
            "{name}: cảnh báo rời màn hình / tắt camera khi thi",
            "Hệ thống ghi nhận cảnh báo giám sát thi đối với {name}.",
        )
        exam_auto_submit_spec = (
            "exam_auto_submit",
            AlertSeverity.CRITICAL.value,
            "{name}: hệ thống đã tự động nộp bài thi",
            "Bài thi của {name} đã được tự động nộp sau khi chạm giới hạn cảnh báo.",
        )

        alert_specs: dict[str, tuple[str, str, str, str]] = {
            SignalType.ANOMALY_MULTIPLE_PERSONS.value: multi_face_spec,
            SignalType.MULTIPLE_PERSON_SIGNAL.value: multi_face_spec,
            SignalType.CAMERA_DISABLED.value: camera_off_spec,
            SignalType.CAMERA_UNAVAILABLE.value: camera_unavailable_spec,
            SignalType.CAMERA_OCCLUDED.value: camera_unavailable_spec,
            SignalType.ANOMALY_CAMERA_DROPOUT.value: camera_unavailable_spec,
            SignalType.CAMERA_QUALITY_WARNING.value: camera_unavailable_spec,
            SignalType.CAMERA_STREAM_INTERRUPTED.value: stream_interrupted_spec,
            SignalType.ANOMALY_STREAM_INTERRUPTED.value: stream_interrupted_spec,
            SignalType.ANOMALY_SUSTAINED_ABSENCE.value: absence_spec,
            SignalType.PROLONGED_ABSENCE_SIGNAL.value: absence_spec,
            SignalType.ANOMALY_REPEATED_STATE.value: attention_spec,
            SignalType.POSSIBLE_ATTENTION_DROP.value: attention_spec,
            SignalType.PROLONGED_EYE_CLOSURE.value: eye_closure_spec,
            SignalType.TAB_SWITCH.value: tab_switch_spec,
            SignalType.WINDOW_BLUR.value: tab_switch_spec,
            SignalType.MOUTH_ACTIVITY_DETECTED.value: mouth_activity_spec,
            SignalType.EXAM_VIOLATION_WARNING.value: exam_violation_spec,
            SignalType.EXAM_AUTO_SUBMITTED.value: exam_auto_submit_spec,
        }

        ordered = sorted(saved_signals, key=lambda s: _as_utc(s.timestamp))
        by_category: dict[str, tuple[ObservationSignal, tuple[str, str, str, str]]] = {}
        for sig in ordered:
            meta = sig.signal_metadata or {}
            spec: tuple[str, str, str, str] | None = None
            if sig.signal_type == SignalType.CAMERA_STATE_CHANGED.value:
                val = (sig.signal_value or "").strip().lower()
                if val in self._CAMERA_DISABLED_SIGNAL_VALUES:
                    spec = camera_off_spec
                elif val in self._CAMERA_UNAVAILABLE_SIGNAL_VALUES:
                    spec = camera_unavailable_spec
                elif val in self._CAMERA_INTERRUPTED_SIGNAL_VALUES:
                    spec = stream_interrupted_spec
            elif (
                sig.signal_type == SignalType.ANOMALY_REPEATED_STATE.value
                and meta.get("sub_category") == "head_down"
            ):
                spec = head_down_spec
            elif sig.signal_type == SignalType.FACIAL_EXPRESSION_DETECTED.value:
                expr_val = (sig.signal_value or "").strip().lower()
                if expr_val not in {"", "neutral", "neutral_focused"}:
                    spec = facial_expression_spec
            elif (
                sig.signal_type == SignalType.POSSIBLE_OFF_SCREEN_GAZE.value
                and (sig.signal_value or "").strip().lower() == "repeated_side_glances"
            ):
                spec = gaze_glance_spec
            else:
                spec = alert_specs.get(sig.signal_type)
            if spec is None:
                continue
            cat = spec[0]
            prev_entry = by_category.get(cat)
            if prev_entry is None or (
                sig.signal_type in self._SYNTHESIZED_ANOMALY_TYPES
                and prev_entry[0].signal_type not in self._SYNTHESIZED_ANOMALY_TYPES
            ):
                by_category[cat] = (sig, spec)

        return list(by_category.values())

    def _select_realtime_anomaly_spec(
        self,
        saved_signals: list[ObservationSignal],
    ) -> tuple[ObservationSignal, tuple[str, str, str, str]] | None:
        """Pick the highest-severity anomaly or attention signal in a saved batch."""
        specs = self._select_realtime_anomaly_specs(saved_signals)
        if not specs:
            return None
        priority_rank = {
            AlertSeverity.LOW.value: 1,
            AlertSeverity.MEDIUM.value: 2,
            AlertSeverity.HIGH.value: 3,
        }
        return max(specs, key=lambda item: priority_rank.get(item[1][1], 0))

    def _can_auto_invoke_gemini_realtime(self) -> bool:
        """Return True if automatic real-time Gemini calls can execute safely."""
        if (
            not self._settings.MONITORING_AUTO_ANALYZE_ON_ANOMALY
            or not self._settings.is_gemini_monitoring_enabled
        ):
            return False
        transport = getattr(self._gemini_analyzer, "_transport", None)
        api_key = (self._settings.gemini_api_key_unmasked or "").strip()
        if isinstance(transport, UrllibGeminiTransport) and (
            not api_key or "fakeunitkey" in api_key.lower()
        ):
            return False
        return True

    async def _run_realtime_anomaly_analysis(
        self,
        *,
        mon_session: MonitoringSession,
        class_id: uuid.UUID | None,
        trigger_signal: ObservationSignal,
    ) -> tuple[MonitoringAggregate | None, str | None]:
        """Automatically update session aggregate and run Gemini analysis in real time
        when an anomaly signal is detected, without waiting for manual teacher click.
        """
        saved_agg: MonitoringAggregate | None = None
        analysis_summary: str | None = None
        try:
            cfg = await self.get_effective_config(class_id=class_id)
            all_signals = await self._repo.list_all_signals_by_session_ordered(
                mon_session.id
            )
            agg = self._event_aggregator.build_aggregate(
                mon_session,
                all_signals,
                face_absence_threshold=cfg.face_absence_threshold_seconds,
                off_screen_threshold=cfg.off_screen_gaze_threshold_seconds,
            )
            saved_agg = await self._repo.save_aggregate(agg)

            if (
                trigger_signal.signal_type in self._SYNTHESIZED_ANOMALY_TYPES
                and self._can_auto_invoke_gemini_realtime()
                and cfg.gemini_analysis_enabled
            ):
                latest = await self._repo.get_latest_gemini_analysis(mon_session.id)
                if (
                    latest is not None
                    and latest.status == GeminiAnalysisStatus.COMPLETED.value
                ):
                    elapsed = (
                        datetime.now(UTC) - _as_utc(latest.created_at)
                    ).total_seconds()
                    if elapsed < cfg.gemini_analysis_interval_seconds:
                        analysis_summary = latest.analysis_summary
                        return saved_agg, analysis_summary

                outcome = await self._gemini_analyzer.analyze_session(
                    mon_session,
                    saved_agg,
                    all_signals,
                    enabled_override=cfg.gemini_analysis_enabled,
                )
                if outcome.status == GeminiAnalysisStatus.COMPLETED.value:
                    record = GeminiAnalysis(
                        session_id=mon_session.id,
                        aggregate_id=saved_agg.id,
                        student_id=mon_session.student_id,
                        requested_by_user_id=None,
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
                        analyzed_at=datetime.now(UTC),
                    )
                    saved_analysis = await self._repo.save_gemini_analysis(record)
                    analysis_summary = saved_analysis.analysis_summary
                    await self._record_audit(
                        actor_user_id=None,
                        session_id=mon_session.id,
                        action="AUTO_GEMINI_ANALYSIS_ON_ANOMALY",
                        resource_type="GeminiAnalysis",
                        resource_id=str(saved_analysis.id),
                        metadata={
                            "status": saved_analysis.status,
                            "trigger_signal": trigger_signal.signal_type,
                        },
                    )
        except Exception as exc:
            logger.warning(
                "realtime_anomaly_auto_analysis_failed session_id=%s error=%s",
                mon_session.id,
                exc,
            )
        return saved_agg, analysis_summary

    @staticmethod
    def _to_signal_create_view(
        sig: ObservationSignal | ObservationSignalCreate,
    ) -> ObservationSignalCreate:
        if isinstance(sig, ObservationSignalCreate):
            return sig
        return ObservationSignalCreate(
            signal_type=sig.signal_type,
            signal_value=sig.signal_value,
            confidence=sig.confidence,
            timestamp=_as_utc(sig.timestamp),
            source=sig.source,
            client_event_id=sig.client_event_id,
            signal_metadata=sig.signal_metadata,
        )

    async def _apply_recovery_transitions(
        self,
        *,
        mon_session: MonitoringSession,
        saved_signals: list[ObservationSignal],
        class_ids: list[uuid.UUID],
        history_signals: list[ObservationSignalCreate] | None = None,
        classroom_session_id: uuid.UUID | None = None,
        classroom_host_id: uuid.UUID | None = None,
        commit: bool = True,
    ) -> tuple[
        list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]],
        list[tuple[uuid.UUID, dict[str, Any]]],
    ]:
        """Process hardware recovery & hysteresis-confirmed optical recovery."""
        ws_classroom_events: list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]] = []
        ws_teacher_events: list[tuple[uuid.UUID, dict[str, Any]]] = []
        if not class_ids or not saved_signals:
            return ws_classroom_events, ws_teacher_events

        camera_restored_sig: ObservationSignal | None = None
        focus_recovered_sig: ObservationSignal | None = None
        for sig in sorted(saved_signals, key=lambda s: _as_utc(s.timestamp)):
            s_type = sig.signal_type
            s_val = (sig.signal_value or "").strip().lower()
            s_meta = sig.signal_metadata or {}
            if s_type == SignalType.CAMERA_STATE_CHANGED.value and s_val in {
                CameraState.CAMERA_STREAM_STARTED.value,
                CameraState.CAMERA_AVAILABLE.value,
            }:
                camera_restored_sig = sig
            elif s_type == SignalType.FACE_PRESENT.value:
                if (
                    s_meta.get("face_stable") is not False
                    and s_meta.get("persistence_eligible") is not False
                    and mon_session.camera_state != CameraState.CAMERA_DISABLED.value
                ):
                    camera_restored_sig = camera_restored_sig or sig
            elif s_type == SignalType.WINDOW_FOCUS.value:
                focus_recovered_sig = sig

        open_alerts_stmt = select(TeacherAlert).where(
            TeacherAlert.class_id.in_(class_ids),
            TeacherAlert.student_id == mon_session.student_id,
            TeacherAlert.alert_type == AlertType.MONITORING_ANOMALY.value,
            TeacherAlert.status.in_(
                [AlertStatus.ACTIVE.value, AlertStatus.ACKNOWLEDGED.value]
            ),
        )
        open_alerts = list((await self._session.scalars(open_alerts_stmt)).all())
        if not open_alerts:
            return ws_classroom_events, ws_teacher_events

        combined_views = [
            self._to_signal_create_view(s)
            for s in ([*(history_signals or [])] + list(saved_signals))
        ]
        # Ensure eligibility evaluated on any raw view without explicit metadata flags
        recv_now = datetime.now(UTC)
        for view in combined_views:
            if "persistence_eligible" not in (view.signal_metadata or {}):
                evaluate_signal_eligibility(
                    view, settings=self._settings, received_at=recv_now
                )

        now_utc = datetime.now(UTC)
        changed_alerts: list[TeacherAlert] = []
        resolved_camera_alerts: list[TeacherAlert] = []
        recovered_non_camera_alerts: list[TeacherAlert] = []

        optical_predicates = {
            "multi_face": (
                self._anomaly_aggregator.is_healthy_multi_face_recovery,
                SignalType.FACE_PRESENT.value,
            ),
            "absence": (
                self._anomaly_aggregator.is_healthy_absence_recovery,
                SignalType.FACE_PRESENT.value,
            ),
            "distracted": (
                self._anomaly_aggregator.is_healthy_head_away_recovery,
                SignalType.HEAD_FORWARD.value,
            ),
            "head_down": (
                self._anomaly_aggregator.is_healthy_head_down_recovery,
                SignalType.HEAD_FORWARD.value,
            ),
            "eye_closure": (
                self._anomaly_aggregator.is_healthy_eye_recovery,
                SignalType.FACE_PRESENT.value,
            ),
        }

        for alert in open_alerts:
            meta = dict(alert.signal_data or {})
            if classroom_session_id is not None:
                if meta.get("classroom_session_id") != str(classroom_session_id):
                    continue
            else:
                alert_sess = meta.get("monitoring_session_id") or meta.get("session_id")
                if alert_sess and alert_sess != str(mon_session.id):
                    continue

            cat = meta.get("notice_category")
            if (
                cat in {"camera_off", "camera_unavailable", "stream_interrupted"}
                and camera_restored_sig is not None
                and _as_utc(camera_restored_sig.timestamp)
                >= _as_utc(alert.updated_at or alert.created_at)
            ):
                rec_ts = _as_utc(camera_restored_sig.timestamp)
                meta["recovered"] = True
                meta["recovered_at"] = rec_ts.isoformat()
                meta["recovery_signal_type"] = camera_restored_sig.signal_type
                alert.signal_data = meta
                alert.status = AlertStatus.RESOLVED.value
                alert.resolved_at = now_utc
                alert.resolution_notes = "Camera đã khôi phục hoạt động."
                alert.updated_at = now_utc
                changed_alerts.append(alert)
                resolved_camera_alerts.append(alert)
            elif cat in optical_predicates and not meta.get("recovered"):
                pred_fn, default_sig_type = optical_predicates[str(cat)]
                anchor_ts = _parse_iso_utc(
                    meta.get("last_detected_at"), alert.created_at
                )
                confirmed, rec_info = is_recovery_confirmed(
                    last_anomaly_ts=anchor_ts,
                    candidate_signals=combined_views,
                    channel_predicate=pred_fn,
                    settings=self._settings,
                )
                if confirmed:
                    meta["recovered"] = True
                    meta["recovered_at"] = rec_info.get(
                        "confirmed_at", now_utc.isoformat()
                    )
                    meta["recovery_signal_type"] = default_sig_type
                    meta["recovery_details"] = rec_info
                    alert.signal_data = meta
                    alert.updated_at = now_utc
                    changed_alerts.append(alert)
                    recovered_non_camera_alerts.append(alert)
            elif (
                cat == "tab_switch"
                and focus_recovered_sig is not None
                and _as_utc(focus_recovered_sig.timestamp) >= _as_utc(alert.created_at)
                and not meta.get("recovered")
            ):
                rec_ts = _as_utc(focus_recovered_sig.timestamp)
                meta["recovered"] = True
                meta["recovered_at"] = rec_ts.isoformat()
                meta["recovery_signal_type"] = focus_recovered_sig.signal_type
                alert.signal_data = meta
                alert.updated_at = now_utc
                changed_alerts.append(alert)
                recovered_non_camera_alerts.append(alert)

        if changed_alerts:
            if commit:
                await self._session.commit()
            else:
                await self._session.flush()

            for alert in resolved_camera_alerts:
                meta = alert.signal_data or {}
                student_name = str(meta.get("student_name") or "Học viên")
                if classroom_session_id is not None and classroom_host_id is not None:
                    notice = self._build_classroom_attention_notice(
                        alert,
                        classroom_session_id=classroom_session_id,
                        student_name=student_name,
                        recovered=True,
                        recovered_at=_parse_optional_iso_utc(meta.get("recovered_at"))
                        or now_utc,
                    )
                    ws_classroom_events.append(
                        (
                            classroom_session_id,
                            classroom_host_id,
                            {
                                "event": "classroom_attention_notice",
                                "session_id": str(classroom_session_id),
                                "notice": notice.model_dump(mode="json"),
                            },
                        )
                    )
                ws_teacher_events.append(
                    (
                        alert.class_id,
                        {
                            "event": "alert_resolved",
                            "class_id": str(alert.class_id),
                            "alert": {
                                "id": str(alert.id),
                                "class_id": str(alert.class_id),
                                "student_id": str(alert.student_id),
                                "status": alert.status,
                                "signal_data": alert.signal_data,
                            },
                        },
                    )
                )
            for alert in recovered_non_camera_alerts:
                if classroom_session_id is None or classroom_host_id is None:
                    continue
                meta = alert.signal_data or {}
                student_name = str(meta.get("student_name") or "Học viên")
                notice = self._build_classroom_attention_notice(
                    alert,
                    classroom_session_id=classroom_session_id,
                    student_name=student_name,
                    recovered=True,
                    recovered_at=_parse_optional_iso_utc(meta.get("recovered_at"))
                    or now_utc,
                )
                ws_classroom_events.append(
                    (
                        classroom_session_id,
                        classroom_host_id,
                        {
                            "event": "classroom_attention_notice",
                            "session_id": str(classroom_session_id),
                            "notice": notice.model_dump(mode="json"),
                        },
                    )
                )

            if commit:
                for room_id, uid, payload_msg in ws_classroom_events:
                    await classroom_realtime_manager.send_to_user(
                        room_id, uid, payload_msg
                    )
                for cid, payload_msg in ws_teacher_events:
                    await teacher_realtime_manager.broadcast_to_class(cid, payload_msg)

        return ws_classroom_events, ws_teacher_events

    async def _execute_in_tx_alerts_and_recovery(
        self,
        *,
        mon_session: MonitoringSession,
        saved_signals: list[ObservationSignal],
        history_signals: list[ObservationSignalCreate],
        selected_specs: list[tuple[ObservationSignal, tuple[str, str, str, str]]],
        alert_ctx: dict[str, Any],
    ) -> tuple[
        list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]],
        list[tuple[uuid.UUID, dict[str, Any]]],
    ]:
        """Run recovery updates and idempotent alert creation/coalescing in TX."""
        from backend.app.repositories.teacher_repository import TeacherRepository

        ws_classroom_events: list[tuple[uuid.UUID, uuid.UUID, dict[str, Any]]] = []
        ws_teacher_events: list[tuple[uuid.UUID, dict[str, Any]]] = []
        target_class_ids: list[uuid.UUID] = alert_ctx["class_ids"]
        if not target_class_ids:
            return ws_classroom_events, ws_teacher_events

        cs = alert_ctx["classroom_session"]
        assessment = alert_ctx["assessment"]
        student_name: str = alert_ctx["student_name"]
        host_id = cs.host_id if cs is not None else None

        rec_cls_evts, rec_t_evts = await self._apply_recovery_transitions(
            mon_session=mon_session,
            saved_signals=saved_signals,
            history_signals=history_signals,
            class_ids=target_class_ids,
            classroom_session_id=mon_session.classroom_session_id,
            classroom_host_id=host_id,
            commit=False,
        )
        ws_classroom_events.extend(rec_cls_evts)
        ws_teacher_events.extend(rec_t_evts)

        if not selected_specs:
            return ws_classroom_events, ws_teacher_events

        teacher_repo = TeacherRepository(self._session, settings=self._settings)
        for chosen_sig, chosen_spec in selected_specs:
            category, severity, title_tpl, msg_tpl = chosen_spec
            formatted_title = title_tpl.format(name=student_name)
            base_msg = msg_tpl.format(name=student_name)
            formatted_message = (
                f"[{assessment.title}] {base_msg}"
                if assessment is not None
                else base_msg
            )
            sig_meta = chosen_sig.signal_metadata or {}
            event_time = _as_utc(chosen_sig.timestamp)
            anomaly_event_id = str(chosen_sig.client_event_id or chosen_sig.id)

            signal_payload: dict[str, Any] = {
                "session_id": str(mon_session.id),
                "monitoring_session_id": str(mon_session.id),
                "signal_type": chosen_sig.signal_type,
                "notice_category": category,
                "student_name": student_name,
                "confidence": float(chosen_sig.confidence),
                "camera_state": mon_session.camera_state,
                "last_detected_at": event_time.isoformat(),
                "window_end": event_time.isoformat(),
                "threshold_status": sig_meta.get(
                    "threshold_status", "experimental_configurable"
                ),
            }
            if mon_session.classroom_session_id is not None:
                signal_payload["classroom_session_id"] = str(
                    mon_session.classroom_session_id
                )
            if mon_session.attempt_id is not None and assessment is not None:
                signal_payload["attempt_id"] = str(mon_session.attempt_id)
                signal_payload["assessment_id"] = str(assessment.id)
                signal_payload["assessment_title"] = assessment.title
            if chosen_sig.signal_value is not None:
                signal_payload["signal_value"] = chosen_sig.signal_value
            if isinstance(sig_meta.get("duration_seconds"), int | float):
                signal_payload["duration_seconds"] = float(sig_meta["duration_seconds"])
            if isinstance(sig_meta.get("episode_started_at"), str):
                signal_payload["window_start"] = sig_meta["episode_started_at"]
            if isinstance(sig_meta.get("evidence_summary"), str):
                signal_payload["evidence_summary"] = sig_meta["evidence_summary"]
            if isinstance(sig_meta.get("source_observation_ids"), list):
                signal_payload["source_observation_ids"] = list(
                    sig_meta["source_observation_ids"]
                )
            elif chosen_sig.client_event_id:
                signal_payload["source_observation_ids"] = [chosen_sig.client_event_id]

            for cid in target_class_ids:
                alert_obj, _is_new = await teacher_repo.create_or_coalesce_alert(
                    class_id=cid,
                    student_id=mon_session.student_id,
                    alert_type=AlertType.MONITORING_ANOMALY.value,
                    title=formatted_title,
                    message=formatted_message,
                    severity=severity,
                    signal_data=signal_payload,
                    anomaly_event_id=anomaly_event_id,
                    commit=False,
                )
                if (
                    mon_session.classroom_session_id is not None
                    and cs is not None
                    and cs.host_id is not None
                ):
                    notice = self._build_classroom_attention_notice(
                        alert_obj,
                        classroom_session_id=cs.id,
                        student_name=student_name,
                        occurred_at=event_time,
                        recovered=False,
                        recovered_at=None,
                    )
                    ws_classroom_events.append(
                        (
                            cs.id,
                            cs.host_id,
                            {
                                "event": "classroom_attention_notice",
                                "session_id": str(cs.id),
                                "notice": notice.model_dump(mode="json"),
                            },
                        )
                    )
                ws_teacher_events.append(
                    (
                        cid,
                        {
                            "event": "monitoring_alert",
                            "class_id": str(cid),
                            "session_id": str(mon_session.id),
                            "alert": {
                                "id": str(alert_obj.id),
                                "class_id": str(cid),
                                "student_id": str(mon_session.student_id),
                                "student_name": student_name,
                                "alert_type": alert_obj.alert_type,
                                "severity": alert_obj.severity,
                                "status": alert_obj.status,
                                "title": alert_obj.title,
                                "message": alert_obj.message,
                                "signal_data": alert_obj.signal_data,
                                "created_at": _as_utc(alert_obj.created_at).isoformat(),
                                "updated_at": event_time.isoformat(),
                            },
                        },
                    )
                )

        return ws_classroom_events, ws_teacher_events

    async def record_classroom_camera_state_change(
        self,
        *,
        classroom_session_id: uuid.UUID,
        student_id: uuid.UUID,
        camera_enabled: bool,
    ) -> None:
        """Synchronize classroom camera ON/OFF toggle with MonitoringSession."""
        mon_session = await self._repo.get_active_session_by_classroom_student(
            classroom_session_id,
            student_id,
        )
        now_utc = datetime.now(UTC)

        if not camera_enabled:
            mon_id: uuid.UUID | None = None
            if mon_session is not None:
                mon_id = mon_session.id
                sig = ObservationSignal(
                    id=uuid.uuid4(),
                    session_id=mon_session.id,
                    attempt_id=None,
                    student_id=student_id,
                    signal_type=SignalType.CAMERA_DISABLED.value,
                    signal_value=CameraState.CAMERA_DISABLED.value,
                    confidence=1.0,
                    timestamp=now_utc,
                    source="camera_state_detector",
                    client_event_id=(
                        f"cls-camoff-{int(now_utc.timestamp() * 1000)}-"
                        f"{uuid.uuid4().hex[:6]}"
                    ),
                    signal_metadata={
                        "camera_state": CameraState.CAMERA_DISABLED.value,
                        "classroom_session_id": str(classroom_session_id),
                        "trigger": "student_camera_toggle_off",
                    },
                )
                await self._repo.persist_ingestion_atomic(
                    session_id=mon_session.id,
                    signals=[sig],
                    new_camera_state=CameraState.CAMERA_DISABLED.value,
                )
            await self.emit_classroom_camera_off_notice(
                classroom_session_id=classroom_session_id,
                student_id=student_id,
                signal_type=SignalType.CAMERA_DISABLED.value,
                signal_value=CameraState.CAMERA_DISABLED.value,
                monitoring_session_id=mon_id,
            )
            return

        if mon_session is not None:
            sig_on = ObservationSignal(
                id=uuid.uuid4(),
                session_id=mon_session.id,
                attempt_id=None,
                student_id=student_id,
                signal_type=SignalType.CAMERA_STATE_CHANGED.value,
                signal_value=CameraState.CAMERA_STREAM_STARTED.value,
                confidence=1.0,
                timestamp=now_utc,
                source="camera_state_detector",
                client_event_id=(
                    f"cls-camon-{int(now_utc.timestamp() * 1000)}-"
                    f"{uuid.uuid4().hex[:6]}"
                ),
                signal_metadata={
                    "camera_state": CameraState.CAMERA_STREAM_STARTED.value,
                    "classroom_session_id": str(classroom_session_id),
                    "trigger": "student_camera_toggle_on",
                },
            )
            await self._repo.persist_ingestion_atomic(
                session_id=mon_session.id,
                signals=[sig_on],
                new_camera_state=CameraState.CAMERA_STREAM_STARTED.value,
            )
            cs, _ = await self._repo.get_classroom_context_for_ingest(
                classroom_session_id,
                student_id,
            )
            if cs is not None:
                await self._apply_recovery_transitions(
                    mon_session=mon_session,
                    saved_signals=[sig_on],
                    class_ids=[cs.class_id],
                    classroom_session_id=classroom_session_id,
                    classroom_host_id=cs.host_id,
                )

    async def emit_classroom_camera_off_notice(
        self,
        *,
        classroom_session_id: uuid.UUID,
        student_id: uuid.UUID,
        signal_value: str = "camera_disabled",
        signal_type: str = SignalType.CAMERA_DISABLED.value,
        monitoring_session_id: uuid.UUID | None = None,
    ) -> None:
        """Emit an immediate camera-off notice to the classroom session creator."""
        await self.emit_classroom_attention_event(
            classroom_session_id=classroom_session_id,
            student_id=student_id,
            signal_type=signal_type,
            category="camera_off",
            severity=AlertSeverity.HIGH.value,
            title="{name}: tắt cam",
            message="{name} đang tắt camera hoặc camera chưa được bật trong buổi học.",
            confidence=1.0,
            signal_value=signal_value,
            monitoring_session_id=monitoring_session_id,
        )

    async def emit_classroom_attention_event(
        self,
        *,
        classroom_session_id: uuid.UUID,
        student_id: uuid.UUID,
        signal_type: str,
        category: str,
        severity: str,
        title: str,
        message: str,
        confidence: float = 1.0,
        occurred_at: datetime | None = None,
        monitoring_session_id: uuid.UUID | None = None,
        signal_value: str | None = None,
        analysis_summary: str | None = None,
    ) -> None:
        """Persist or coalesce classroom notice and push live WS alert to room host."""
        try:
            cs, student = await self._repo.get_classroom_context_for_ingest(
                classroom_session_id,
                student_id,
            )
            if (
                cs is None
                or cs.status != ClassroomSessionStatus.LIVE.value
                or cs.host_id == student_id
            ):
                return

            student_name = (
                (student.full_name or student.email)
                if student is not None
                else "Học viên"
            )
            formatted_title = title.format(name=student_name)
            formatted_message = message.format(name=student_name)
            if analysis_summary:
                formatted_message = (
                    f"{formatted_message} Phân tích AI: {analysis_summary}"
                )

            from backend.app.repositories.teacher_repository import (
                TeacherRepository,
            )

            open_candidates = list(
                (
                    await self._session.scalars(
                        select(TeacherAlert)
                        .where(
                            TeacherAlert.class_id == cs.class_id,
                            TeacherAlert.student_id == student_id,
                            TeacherAlert.alert_type
                            == AlertType.MONITORING_ANOMALY.value,
                            TeacherAlert.status.in_(
                                [
                                    AlertStatus.ACTIVE.value,
                                    AlertStatus.ACKNOWLEDGED.value,
                                ]
                            ),
                        )
                        .order_by(TeacherAlert.created_at.desc())
                    )
                ).all()
            )
            prev_alert: TeacherAlert | None = None
            for cand in open_candidates:
                cand_meta = (
                    cand.signal_data if isinstance(cand.signal_data, dict) else {}
                )
                if cand_meta.get("notice_category") == category and cand_meta.get(
                    "classroom_session_id"
                ) == str(cs.id):
                    prev_alert = cand
                    break

            prev_status = prev_alert.status if prev_alert is not None else None
            prev_updated_at = (
                _as_utc(prev_alert.updated_at) if prev_alert is not None else None
            )

            event_time = _as_utc(occurred_at) if occurred_at else datetime.now(UTC)
            teacher_repo = TeacherRepository(self._session, settings=self._settings)
            signal_payload: dict[str, Any] = {
                "classroom_session_id": str(cs.id),
                "signal_type": signal_type,
                "notice_category": category,
                "student_name": student_name,
                "confidence": confidence,
                "last_detected_at": event_time.isoformat(),
            }
            if monitoring_session_id is not None:
                signal_payload["monitoring_session_id"] = str(monitoring_session_id)
                signal_payload["session_id"] = str(monitoring_session_id)
            if signal_value is not None:
                signal_payload["signal_value"] = signal_value
            if analysis_summary is not None:
                signal_payload["analysis_summary"] = analysis_summary

            alert_obj, is_new = await teacher_repo.create_or_coalesce_alert(
                class_id=cs.class_id,
                student_id=student_id,
                alert_type=AlertType.MONITORING_ANOMALY.value,
                title=formatted_title,
                message=formatted_message,
                severity=severity,
                signal_data=signal_payload,
            )

            should_notify = (
                is_new
                or (
                    prev_status == AlertStatus.ACKNOWLEDGED.value
                    and alert_obj.status == AlertStatus.ACTIVE.value
                )
                or (
                    alert_obj.status == AlertStatus.ACTIVE.value
                    and (
                        prev_updated_at is None
                        or (event_time - prev_updated_at).total_seconds() >= 20
                    )
                )
            )
            if should_notify:
                notice = self._build_classroom_attention_notice(
                    alert_obj,
                    classroom_session_id=cs.id,
                    student_name=student_name,
                    occurred_at=event_time,
                    recovered=False,
                    recovered_at=None,
                )
                await classroom_realtime_manager.send_to_user(
                    cs.id,
                    cs.host_id,
                    {
                        "event": "classroom_attention_notice",
                        "session_id": str(cs.id),
                        "notice": notice.model_dump(mode="json"),
                    },
                )
                await teacher_realtime_manager.broadcast_to_class(
                    cs.class_id,
                    {
                        "event": "monitoring_alert",
                        "class_id": str(cs.class_id),
                        "session_id": (
                            str(monitoring_session_id)
                            if monitoring_session_id is not None
                            else None
                        ),
                        "alert": {
                            "id": str(alert_obj.id),
                            "class_id": str(cs.class_id),
                            "student_id": str(student_id),
                            "student_name": student_name,
                            "alert_type": alert_obj.alert_type,
                            "severity": alert_obj.severity,
                            "status": alert_obj.status,
                            "title": alert_obj.title,
                            "message": alert_obj.message,
                            "signal_data": alert_obj.signal_data,
                            "created_at": _as_utc(alert_obj.created_at).isoformat(),
                            "updated_at": event_time.isoformat(),
                        },
                    },
                )
        except Exception as exc:
            logger.warning(
                "classroom_attention_notice_dispatch_failed "
                "classroom_session_id=%s student_id=%s error=%s",
                classroom_session_id,
                student_id,
                exc,
            )

    async def _dispatch_classroom_attention_notices(
        self,
        *,
        mon_session: MonitoringSession,
        saved_signals: list[ObservationSignal],
    ) -> None:
        """Evaluate classroom anomalies, auto-analyze, and push notices to host."""
        if mon_session.classroom_session_id is None:
            return

        cs, _ = await self._repo.get_classroom_context_for_ingest(
            mon_session.classroom_session_id,
            mon_session.student_id,
        )
        class_id = cs.class_id if cs is not None else None
        host_id = cs.host_id if cs is not None else None

        if class_id is not None:
            await self._apply_recovery_transitions(
                mon_session=mon_session,
                saved_signals=saved_signals,
                class_ids=[class_id],
                classroom_session_id=mon_session.classroom_session_id,
                classroom_host_id=host_id,
            )

        selected_specs = self._select_realtime_anomaly_specs(saved_signals)
        if not selected_specs:
            return

        primary_sig = selected_specs[0][0]
        for cand_sig, _ in selected_specs:
            if cand_sig.signal_type in self._SYNTHESIZED_ANOMALY_TYPES:
                primary_sig = cand_sig
                break

        _, analysis_summary = await self._run_realtime_anomaly_analysis(
            mon_session=mon_session,
            class_id=class_id,
            trigger_signal=primary_sig,
        )

        for chosen_sig, chosen_spec in selected_specs:
            category, severity, title_tpl, msg_tpl = chosen_spec
            await self.emit_classroom_attention_event(
                classroom_session_id=mon_session.classroom_session_id,
                student_id=mon_session.student_id,
                signal_type=chosen_sig.signal_type,
                category=category,
                severity=severity,
                title=title_tpl,
                message=msg_tpl,
                confidence=float(chosen_sig.confidence),
                occurred_at=_as_utc(chosen_sig.timestamp),
                monitoring_session_id=mon_session.id,
                signal_value=chosen_sig.signal_value,
                analysis_summary=(
                    analysis_summary
                    if chosen_sig.signal_type in self._SYNTHESIZED_ANOMALY_TYPES
                    else None
                ),
            )

    async def _dispatch_attempt_attention_notices(
        self,
        *,
        mon_session: MonitoringSession,
        saved_signals: list[ObservationSignal],
    ) -> None:
        """Automatically analyze assessment attempt anomalies in real time, create
        or coalesce TeacherAlert records, and push live WebSocket alerts to teachers.
        """
        if mon_session.attempt_id is None:
            return

        selected_specs = self._select_realtime_anomaly_specs(saved_signals)

        try:
            from backend.app.models.assessment import Assessment
            from backend.app.models.auth import User
            from backend.app.models.course import Class
            from backend.app.repositories.teacher_repository import TeacherRepository

            attempt_stmt = (
                select(AssessmentAttempt, Assessment, User)
                .join(
                    Assessment,
                    AssessmentAttempt.assessment_id == Assessment.id,
                )
                .join(User, AssessmentAttempt.student_id == User.id)
                .where(AssessmentAttempt.id == mon_session.attempt_id)
            )
            row = (await self._session.execute(attempt_stmt)).first()
            if row is None:
                return
            _attempt, assessment, student = row[0], row[1], row[2]

            target_class_ids: list[uuid.UUID] = []
            if assessment.class_id is not None:
                target_class_ids.append(assessment.class_id)
            else:
                enrolled_stmt = (
                    select(Enrollment.class_id)
                    .join(Class, Enrollment.class_id == Class.id)
                    .where(
                        Enrollment.student_id == mon_session.student_id,
                        Enrollment.status == EnrollmentStatus.ACTIVE.value,
                        Class.course_id == assessment.course_id,
                    )
                )
                target_class_ids = list(
                    (await self._session.scalars(enrolled_stmt)).all()
                )

            if target_class_ids:
                await self._apply_recovery_transitions(
                    mon_session=mon_session,
                    saved_signals=saved_signals,
                    class_ids=target_class_ids,
                )

            if not selected_specs:
                return

            primary_sig = selected_specs[0][0]
            for cand_sig, _ in selected_specs:
                if cand_sig.signal_type in self._SYNTHESIZED_ANOMALY_TYPES:
                    primary_sig = cand_sig
                    break

            primary_class_id = target_class_ids[0] if target_class_ids else None
            saved_agg, analysis_summary = await self._run_realtime_anomaly_analysis(
                mon_session=mon_session,
                class_id=primary_class_id,
                trigger_signal=primary_sig,
            )

            if not target_class_ids:
                return

            student_name = student.full_name or student.email or "Học viên"
            teacher_repo = TeacherRepository(self._session, settings=self._settings)

            for chosen_sig, chosen_spec in selected_specs:
                category, severity, title_tpl, msg_tpl = chosen_spec
                formatted_title = title_tpl.format(name=student_name)
                formatted_message = (
                    f"[{assessment.title}] {msg_tpl.format(name=student_name)}"
                )
                if (
                    analysis_summary
                    and chosen_sig.signal_type in self._SYNTHESIZED_ANOMALY_TYPES
                ):
                    formatted_message = (
                        f"{formatted_message} Phân tích AI: {analysis_summary}"
                    )

                event_time = _as_utc(chosen_sig.timestamp)
                signal_payload: dict[str, Any] = {
                    "session_id": str(mon_session.id),
                    "monitoring_session_id": str(mon_session.id),
                    "attempt_id": str(mon_session.attempt_id),
                    "assessment_id": str(assessment.id),
                    "assessment_title": assessment.title,
                    "signal_type": chosen_sig.signal_type,
                    "notice_category": category,
                    "student_name": student_name,
                    "confidence": float(chosen_sig.confidence),
                    "camera_state": mon_session.camera_state,
                }
                if chosen_sig.signal_value is not None:
                    signal_payload["signal_value"] = chosen_sig.signal_value
                if (
                    analysis_summary is not None
                    and chosen_sig.signal_type in self._SYNTHESIZED_ANOMALY_TYPES
                ):
                    signal_payload["analysis_summary"] = analysis_summary
                if saved_agg is not None:
                    signal_payload["observation_status"] = saved_agg.observation_status

                for cid in target_class_ids:
                    alert_obj, _is_new = await teacher_repo.create_or_coalesce_alert(
                        class_id=cid,
                        student_id=mon_session.student_id,
                        alert_type=AlertType.MONITORING_ANOMALY.value,
                        title=formatted_title,
                        message=formatted_message,
                        severity=severity,
                        signal_data=signal_payload,
                    )
                    await teacher_realtime_manager.broadcast_to_class(
                        cid,
                        {
                            "event": "monitoring_alert",
                            "class_id": str(cid),
                            "session_id": str(mon_session.id),
                            "alert": {
                                "id": str(alert_obj.id),
                                "class_id": str(cid),
                                "student_id": str(mon_session.student_id),
                                "student_name": student_name,
                                "alert_type": alert_obj.alert_type,
                                "severity": alert_obj.severity,
                                "status": alert_obj.status,
                                "title": alert_obj.title,
                                "message": alert_obj.message,
                                "signal_data": alert_obj.signal_data,
                                "created_at": _as_utc(alert_obj.created_at).isoformat(),
                                "updated_at": event_time.isoformat(),
                            },
                        },
                    )
        except Exception as exc:
            logger.warning(
                "attempt_attention_notice_dispatch_failed "
                "session_id=%s attempt_id=%s error=%s",
                mon_session.id,
                mon_session.attempt_id,
                exc,
            )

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
        cs = mon_session.classroom_session
        if cs is not None:
            if cs.host_id == user_id:
                return True
            if cs.class_:
                if cs.class_.teacher_id == user_id:
                    return True
                if cs.class_.course and cs.class_.course.creator_id == user_id:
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

    @staticmethod
    def _map_signal_to_canonical_event(
        sig: ObservationSignal,
        default_schema_version: str,
        default_model_version: str,
    ) -> MonitoringEventResponse:
        meta = sig.signal_metadata or {}
        canonical_map = {
            SignalType.ANOMALY_SUSTAINED_ABSENCE.value: (
                MonitoringEventType.PROLONGED_ABSENCE_SIGNAL.value
            ),
            SignalType.PROLONGED_ABSENCE_SIGNAL.value: (
                MonitoringEventType.PROLONGED_ABSENCE_SIGNAL.value
            ),
            SignalType.ANOMALY_REPEATED_STATE.value: (
                MonitoringEventType.POSSIBLE_ATTENTION_DROP.value
            ),
            SignalType.POSSIBLE_ATTENTION_DROP.value: (
                MonitoringEventType.POSSIBLE_ATTENTION_DROP.value
            ),
            SignalType.PROLONGED_EYE_CLOSURE.value: (
                MonitoringEventType.POSSIBLE_ATTENTION_DROP.value
            ),
            SignalType.ANOMALY_MULTIPLE_PERSONS.value: (
                MonitoringEventType.MULTIPLE_PERSON_SIGNAL.value
            ),
            SignalType.MULTIPLE_PERSON_SIGNAL.value: (
                MonitoringEventType.MULTIPLE_PERSON_SIGNAL.value
            ),
            SignalType.ANOMALY_CAMERA_DROPOUT.value: (
                MonitoringEventType.CAMERA_QUALITY_WARNING.value
            ),
            SignalType.ANOMALY_STREAM_INTERRUPTED.value: (
                MonitoringEventType.CAMERA_QUALITY_WARNING.value
            ),
            SignalType.CAMERA_STREAM_INTERRUPTED.value: (
                MonitoringEventType.CAMERA_QUALITY_WARNING.value
            ),
            SignalType.CAMERA_DISABLED.value: (
                MonitoringEventType.CAMERA_QUALITY_WARNING.value
            ),
            SignalType.CAMERA_QUALITY_WARNING.value: (
                MonitoringEventType.CAMERA_QUALITY_WARNING.value
            ),
            SignalType.CAMERA_OCCLUDED.value: (
                MonitoringEventType.CAMERA_QUALITY_WARNING.value
            ),
            SignalType.LOW_VISIBILITY.value: (
                MonitoringEventType.CAMERA_QUALITY_WARNING.value
            ),
            SignalType.FACE_DETECTION_UNCERTAIN.value: (
                MonitoringEventType.INSUFFICIENT_EVIDENCE.value
            ),
            SignalType.ATTENTION_UNCERTAIN.value: (
                MonitoringEventType.INSUFFICIENT_EVIDENCE.value
            ),
            SignalType.LOW_DETECTION_CONFIDENCE.value: (
                MonitoringEventType.INSUFFICIENT_EVIDENCE.value
            ),
            SignalType.UNKNOWN.value: (MonitoringEventType.INSUFFICIENT_EVIDENCE.value),
            SignalType.INSUFFICIENT_EVIDENCE.value: (
                MonitoringEventType.INSUFFICIENT_EVIDENCE.value
            ),
            SignalType.NORMAL_OBSERVATION.value: (
                MonitoringEventType.NORMAL_OBSERVATION.value
            ),
        }
        canonical_type = str(
            meta.get("canonical_event_type")
            or canonical_map.get(
                sig.signal_type, MonitoringEventType.NORMAL_OBSERVATION.value
            )
        )
        raw_sources = meta.get("source_observation_ids")
        if isinstance(raw_sources, list) and raw_sources:
            source_ids = [str(item) for item in raw_sources]
        else:
            source_ids = [str(sig.client_event_id or sig.id)]

        sig_label = sig.signal_value or sig.signal_type
        summary = str(
            meta.get("evidence_summary")
            or f"Tín hiệu quan sát {canonical_type} ({sig_label})."
        )
        schema_ver = str(meta.get("schema_version") or default_schema_version)
        model_ver = str(meta.get("model_version") or default_model_version)

        return MonitoringEventResponse(
            event_id=sig.id,
            session_id=sig.session_id,
            type=canonical_type,
            event_type=canonical_type,
            legacy_signal_type=sig.signal_type,
            occurred_at=_as_utc(sig.timestamp),
            confidence=float(sig.confidence),
            evidence_summary=summary,
            source_observation_ids=source_ids,
            schema_version=schema_ver,
            model_version=model_ver,
        )

    async def list_session_events(
        self,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        is_privileged: bool = False,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> MonitoringEventListResponse:
        """Retrieve standardized Phase 09 MonitoringEvents for a session with
        RBAC, ownership checks, and pagination.
        """
        session_meta = await self._repo.get_session_access_meta(session_id)
        if session_meta is None:
            raise NotFoundError(message=f"Monitoring session {session_id} not found.")
        session_owner_id, session_started_at = session_meta

        if session_owner_id != user_id:
            if not is_privileged:
                full_session = await self._repo.get_session_by_id(session_id)
                if not full_session or not self._is_session_owner_or_instructor(
                    full_session, user_id, is_privileged
                ):
                    raise ForbiddenError(
                        message=(
                            "You do not have permission to view events "
                            "for this session."
                        )
                    )
            await self._record_audit(
                actor_user_id=user_id,
                session_id=session_id,
                action="VIEW_SESSION_EVENTS",
                resource_type="MonitoringSession",
                resource_id=str(session_id),
            )

        all_signals = await self._repo.list_all_signals_by_session_ordered(session_id)
        event_signal_types = {
            SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
            SignalType.ANOMALY_REPEATED_STATE.value,
            SignalType.ANOMALY_MULTIPLE_PERSONS.value,
            SignalType.ANOMALY_CAMERA_DROPOUT.value,
            SignalType.ANOMALY_STREAM_INTERRUPTED.value,
            SignalType.ANOMALY_INCONSISTENT_TELEMETRY.value,
            SignalType.PROLONGED_ABSENCE_SIGNAL.value,
            SignalType.POSSIBLE_ATTENTION_DROP.value,
            SignalType.PROLONGED_EYE_CLOSURE.value,
            SignalType.MULTIPLE_PERSON_SIGNAL.value,
            SignalType.CAMERA_QUALITY_WARNING.value,
            SignalType.CAMERA_DISABLED.value,
            SignalType.CAMERA_STREAM_INTERRUPTED.value,
            SignalType.INSUFFICIENT_EVIDENCE.value,
            SignalType.FACE_DETECTION_UNCERTAIN.value,
            SignalType.ATTENTION_UNCERTAIN.value,
            SignalType.LOW_DETECTION_CONFIDENCE.value,
            SignalType.CAMERA_OCCLUDED.value,
            SignalType.LOW_VISIBILITY.value,
            SignalType.UNKNOWN.value,
        }
        default_schema = self._settings.MONITORING_DEFAULT_SCHEMA_VERSION
        default_model = self._settings.MONITORING_DEFAULT_MODEL_VERSION

        event_signals = [s for s in all_signals if s.signal_type in event_signal_types]
        # Order newest first for API consumption
        event_signals.sort(key=lambda s: _as_utc(s.timestamp), reverse=True)

        mapped_events = [
            self._map_signal_to_canonical_event(s, default_schema, default_model)
            for s in event_signals
        ]

        if not mapped_events:
            non_init_signals = [
                s
                for s in all_signals
                if not (s.signal_metadata or {}).get("initial_state")
            ]
            source_ids = [
                str(s.client_event_id or s.id) for s in non_init_signals[-25:]
            ]
            if (
                len(non_init_signals)
                >= self._settings.MONITORING_MIN_SIGNALS_FOR_SUFFICIENT_DATA
            ):
                synth_type = MonitoringEventType.NORMAL_OBSERVATION.value
                synth_summary = (
                    "Quan sát phiên học bình thường, không phát hiện chuỗi "
                    "tín hiệu bất thường kéo dài."
                )
            else:
                synth_type = MonitoringEventType.INSUFFICIENT_EVIDENCE.value
                synth_summary = (
                    "Chưa đủ số lượng tín hiệu quan sát để kết luận xu hướng "
                    "theo thời gian."
                )
            ref_sig = non_init_signals[-1] if non_init_signals else None
            ref_meta = (ref_sig.signal_metadata or {}) if ref_sig else {}
            mapped_events.append(
                MonitoringEventResponse(
                    event_id=ref_sig.id if ref_sig else session_id,
                    session_id=session_id,
                    type=synth_type,
                    event_type=synth_type,
                    legacy_signal_type=synth_type,
                    occurred_at=_as_utc(
                        ref_sig.timestamp if ref_sig else session_started_at
                    ),
                    confidence=(
                        round(
                            sum(float(s.confidence) for s in non_init_signals)
                            / len(non_init_signals),
                            3,
                        )
                        if non_init_signals
                        else 0.5
                    ),
                    evidence_summary=synth_summary,
                    source_observation_ids=source_ids,
                    schema_version=str(
                        ref_meta.get("schema_version") or default_schema
                    ),
                    model_version=str(ref_meta.get("model_version") or default_model),
                )
            )

        total = len(mapped_events)
        paginated = mapped_events[offset : offset + limit]
        return MonitoringEventListResponse(
            session_id=session_id,
            items=paginated,
            total=total,
            limit=limit,
            offset=offset,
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
            classroom_session_id=mon_session.classroom_session_id,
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
            classroom_session_id=mon_session.classroom_session_id,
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
            else (
                mon_session.classroom_session.class_id
                if mon_session.classroom_session is not None
                else None
            )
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
        interval_acc, long_trends = self._event_aggregator.compute_window_diagnostics(
            mon_session, signals
        )
        return MonitoringAggregateResponse.model_validate(agg).model_copy(
            update={
                "interval_accounting": interval_acc,
                "long_window_trends": long_trends,
            }
        )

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
            else (
                mon_session.classroom_session.class_id
                if mon_session.classroom_session is not None
                else None
            )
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
        if agg is None or mon_session.status == MonitoringSessionStatus.ACTIVE.value:
            signals = await self._repo.list_all_signals_by_session_ordered(session_id)
            if signals:
                computed = self._event_aggregator.build_aggregate(mon_session, signals)
                agg = await self._repo.save_aggregate(computed)

        analyses = await self._repo.list_gemini_analyses(session_id)
        if (
            not analyses
            and agg is not None
            and agg.observation_status == "OBSERVATION_REQUIRES_ATTENTION"
        ):
            cfg = await self.get_effective_config(
                class_id=(
                    mon_session.attempt.assessment.class_id
                    if mon_session.attempt and mon_session.attempt.assessment
                    else (
                        mon_session.classroom_session.class_id
                        if mon_session.classroom_session is not None
                        else None
                    )
                )
            )
            if cfg.gemini_analysis_enabled and self._can_auto_invoke_gemini_realtime():
                try:
                    await self.analyze_session_with_gemini(
                        session_id=session_id,
                        actor_user_id=user_id,
                        is_privileged=is_privileged,
                        force=False,
                    )
                    analyses = await self._repo.list_gemini_analyses(session_id)
                except Exception as exc:
                    logger.warning(
                        "auto_analyze_on_list_analyses_failed session_id=%s error=%s",
                        session_id,
                        exc,
                    )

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

    def get_supported_versions(self) -> MonitoringVersionInfoResponse:
        """Return centralized supported schema, model, and client versions."""
        return MonitoringVersionInfoResponse(
            default_schema_version=self._settings.MONITORING_DEFAULT_SCHEMA_VERSION,
            supported_schema_versions=list(
                self._settings.MONITORING_SUPPORTED_SCHEMA_VERSIONS
            ),
            default_model_version=self._settings.MONITORING_DEFAULT_MODEL_VERSION,
            supported_model_versions=list(
                self._settings.MONITORING_SUPPORTED_MODEL_VERSIONS
            ),
            default_client_processing_version=(
                self._settings.MONITORING_DEFAULT_CLIENT_PROCESSING_VERSION
            ),
            supported_client_processing_versions=list(
                self._settings.MONITORING_SUPPORTED_CLIENT_PROCESSING_VERSIONS
            ),
        )

    _CONFIG_CACHE_VERSION_KEY = "cache:monitoring:config:ver"

    async def _get_config_cache_version(self) -> str:
        if self._redis is None:
            return "1"
        raw = await self._redis.get(self._CONFIG_CACHE_VERSION_KEY)
        if raw and raw.strip():
            return raw.strip()
        return "1"

    def _config_cache_key(self, version: str, class_id: uuid.UUID | None) -> str:
        suffix = str(class_id) if class_id is not None else "global"
        return f"cache:monitoring:config:v{version}:{suffix}"

    async def _invalidate_config_cache(self, class_id: uuid.UUID | None) -> None:
        if self._redis is None:
            return
        ver = await self._get_config_cache_version()
        if class_id is None:
            # Bumping the version invalidates all GLOBAL and inherited CLASS entries
            # in O(1) without scanning Redis keys.
            await self._redis.incr(self._CONFIG_CACHE_VERSION_KEY)
            await self._redis.delete(self._config_cache_key(ver, None))
        else:
            await self._redis.delete(self._config_cache_key(ver, class_id))

    async def get_effective_config_with_provenance(
        self,
        class_id: uuid.UUID | None = None,
    ) -> tuple[MonitoringConfigurationResponse, datetime | None, dict[str, str]]:
        """Resolve effective monitoring thresholds, effective timestamp, and provenance.

        Uses versioned Redis read caching (TTL = MONITORING_CONFIG_CACHE_TTL_SECONDS)
        with explicit invalidation on updates and safe fallback to PostgreSQL.
        """
        cache_ttl = int(self._settings.MONITORING_CONFIG_CACHE_TTL_SECONDS)
        cache_key: str | None = None
        if self._redis is not None and cache_ttl > 0:
            ver = await self._get_config_cache_version()
            cache_key = self._config_cache_key(ver, class_id)
            cached = await self._redis.get_json(cache_key)
            if isinstance(cached, dict) and isinstance(cached.get("config"), dict):
                try:
                    cached_resp = MonitoringConfigurationResponse.model_validate(
                        cached["config"]
                    )
                    # Re-apply runtime Gemini gate dynamically in case env changed.
                    effective_gemini = bool(
                        cached_resp.gemini_analysis_enabled
                        and self._settings.is_gemini_monitoring_enabled
                    )
                    cached_resp = cached_resp.model_copy(
                        update={"gemini_analysis_enabled": effective_gemini}
                    )
                    cached_eff_raw = cached.get("effective_at")
                    cached_eff = (
                        _parse_optional_iso_utc(cached_eff_raw)
                        if cached_eff_raw
                        else None
                    )
                    cached_prov = (
                        dict(cached["provenance"])
                        if isinstance(cached.get("provenance"), dict)
                        else {}
                    )
                    return cached_resp, cached_eff, cached_prov
                except Exception as exc:
                    logger.debug("monitoring_config_cache_decode_skip: %s", exc)

        versions = self.get_supported_versions()
        class_cfg, global_cfg = await self._repo.get_configuration_layers(
            class_id=class_id
        )
        db_cfg = class_cfg if class_cfg is not None else global_cfg
        layer = (
            "CLASS"
            if class_cfg is not None
            else ("GLOBAL" if global_cfg is not None else "SETTINGS_DEFAULT")
        )
        if db_cfg is not None:
            effective_at: datetime | None = _as_utc(
                db_cfg.updated_at or db_cfg.created_at
            )
            assert effective_at is not None
            resp = MonitoringConfigurationResponse(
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
                **versions.model_dump(),
            )
            prov = dict.fromkeys(_build_config_snapshot(resp, effective_at), layer)
            if self._redis is not None and cache_key is not None and cache_ttl > 0:
                await self._redis.set_json(
                    cache_key,
                    {
                        "config": resp.model_copy(
                            update={
                                "gemini_analysis_enabled": (
                                    db_cfg.gemini_analysis_enabled
                                )
                            }
                        ).model_dump(mode="json"),
                        "effective_at": effective_at.isoformat(),
                        "provenance": prov,
                    },
                    ex=cache_ttl,
                )
            return resp, effective_at, prov

        resp = MonitoringConfigurationResponse(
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
            **versions.model_dump(),
        )
        prov = dict.fromkeys(
            _build_config_snapshot(resp, datetime.now(UTC)), "SETTINGS_DEFAULT"
        )
        if self._redis is not None and cache_key is not None and cache_ttl > 0:
            await self._redis.set_json(
                cache_key,
                {
                    "config": resp.model_copy(
                        update={"gemini_analysis_enabled": True}
                    ).model_dump(mode="json"),
                    "effective_at": None,
                    "provenance": prov,
                },
                ex=cache_ttl,
            )
        return resp, None, prov

    async def get_effective_config(
        self,
        class_id: uuid.UUID | None = None,
    ) -> MonitoringConfigurationResponse:
        """Resolve effective monitoring thresholds from DB overrides or Settings."""
        cfg, _, _ = await self.get_effective_config_with_provenance(class_id=class_id)
        return cfg

    async def update_config(
        self,
        payload: MonitoringConfigurationUpdate,
        actor_user_id: uuid.UUID,
    ) -> MonitoringConfigurationResponse:
        """Persist updated GLOBAL or CLASS monitoring thresholds (ADMIN only)."""
        scope = "CLASS" if payload.class_id is not None else "GLOBAL"
        current = await self.get_effective_config(class_id=payload.class_id)
        before_snapshot = current.model_dump(mode="json")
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
                else current.gemini_analysis_enabled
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
        await self._invalidate_config_cache(payload.class_id)
        await self._record_audit(
            actor_user_id=actor_user_id,
            session_id=None,
            action="UPDATE_MONITORING_CONFIG",
            resource_type="MonitoringConfiguration",
            resource_id=str(updated.id),
            metadata={
                "scope": scope,
                "class_id": str(payload.class_id) if payload.class_id else None,
                "effective_at": _as_utc(
                    updated.updated_at or updated.created_at
                ).isoformat(),
                "old_values": before_snapshot,
                "new_values": values,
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

    async def get_classroom_monitoring_insights(
        self,
        *,
        classroom_session_id: uuid.UUID,
        class_id: uuid.UUID,
        include_notices: bool = True,
        include_summary: bool = True,
    ) -> tuple[
        list[ClassroomAttentionNoticeResponse],
        ClassroomMonitoringSummaryResponse | None,
    ]:
        """Return contextual notices and neutral summary for a classroom."""
        notices: list[ClassroomAttentionNoticeResponse] = []
        if include_notices:
            alert_stmt = (
                select(TeacherAlert)
                .where(
                    TeacherAlert.class_id == class_id,
                    TeacherAlert.alert_type == AlertType.MONITORING_ANOMALY.value,
                    TeacherAlert.status.in_(
                        [AlertStatus.ACTIVE.value, AlertStatus.ACKNOWLEDGED.value]
                    ),
                )
                .order_by(TeacherAlert.updated_at.desc())
                .limit(50)
            )
            alerts = list((await self._session.scalars(alert_stmt)).all())
            for alert in alerts:
                meta = alert.signal_data or {}
                if meta.get("classroom_session_id") != str(classroom_session_id):
                    continue
                student_name = str(
                    meta.get("student_name")
                    or (
                        (alert.student.full_name or alert.student.email)
                        if alert.student
                        else "Học viên"
                    )
                )
                notices.append(
                    self._build_classroom_attention_notice(
                        alert,
                        classroom_session_id=classroom_session_id,
                        student_name=student_name,
                    )
                )

        summary: ClassroomMonitoringSummaryResponse | None = None
        if include_summary:
            mon_sessions = await self._repo.list_sessions_by_classroom(
                classroom_session_id
            )
            if mon_sessions or notices:
                student_ids = {s.student_id for s in mon_sessions}
                active_count = sum(
                    1
                    for s in mon_sessions
                    if s.status
                    in (
                        MonitoringSessionStatus.ACTIVE.value,
                        MonitoringSessionStatus.PAUSED.value,
                    )
                )
                total_signals = await self._repo.count_signals_for_classroom(
                    classroom_session_id
                )
                breakdown: dict[str, int] = {}
                for sess in mon_sessions:
                    latest_agg = sess.aggregates[-1] if sess.aggregates else None
                    key = (
                        latest_agg.observation_status
                        if latest_agg is not None
                        else "MONITORED"
                    )
                    breakdown[key] = breakdown.get(key, 0) + 1
                summary = ClassroomMonitoringSummaryResponse(
                    classroom_session_id=classroom_session_id,
                    monitored_students_count=len(student_ids),
                    active_sessions_count=active_count,
                    total_signals=total_signals,
                    attention_notices_count=len(notices),
                    observation_status_breakdown=breakdown,
                )

        return notices, summary
