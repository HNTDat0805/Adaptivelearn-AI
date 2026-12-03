"""Deterministic event aggregation service for Phase 9 AI Monitoring.

Synthesizes non-accusatory session summaries, bounded duration metrics, data
quality assessments, and timeline segments strictly from observed telemetry.
Missing telemetry gaps are never fabricated into abnormal behavior durations.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.app.core.config import Settings, get_settings
from backend.app.models.monitoring import (
    CameraState,
    MonitoringAggregate,
    MonitoringSession,
    ObservationDataQuality,
    ObservationSignal,
    ObservationStatus,
    SignalType,
)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class EventAggregationService:
    """Computes aggregated observational metrics over a monitoring session."""

    FACE_PRESENT_TYPES = {
        SignalType.FACE_PRESENT.value,
        SignalType.HEAD_FORWARD.value,
        SignalType.GAZE_TOWARD_SCREEN.value,
    }
    NO_FACE_TYPES = {
        SignalType.FACE_ABSENT.value,
        SignalType.NO_FACE_DETECTED.value,
    }
    MULTI_FACE_TYPES = {
        SignalType.MULTIPLE_FACES.value,
        SignalType.MULTIPLE_FACES_DETECTED.value,
    }
    OFF_SCREEN_TYPES = {
        SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.HEAD_AWAY.value,
        SignalType.HEAD_DOWN.value,
        SignalType.GAZE_AWAY_FROM_SCREEN.value,
        SignalType.PROLONGED_EYE_CLOSURE.value,
    }
    HEAD_CHANGE_TYPES = {
        SignalType.HEAD_DIRECTION_CHANGED.value,
        SignalType.HEAD_AWAY.value,
        SignalType.HEAD_DOWN.value,
    }
    LOW_CONFIDENCE_TYPES = {
        SignalType.LOW_DETECTION_CONFIDENCE.value,
        SignalType.FACE_DETECTION_UNCERTAIN.value,
        SignalType.ATTENTION_UNCERTAIN.value,
        SignalType.LOW_VISIBILITY.value,
        SignalType.UNKNOWN.value,
    }
    UNAVAILABLE_CAMERA_STATES = {
        CameraState.CAMERA_UNAVAILABLE.value,
        CameraState.CAMERA_PERMISSION_DENIED.value,
        CameraState.CAMERA_ERROR.value,
        CameraState.CAMERA_DISABLED.value,
        CameraState.CAMERA_STREAM_INTERRUPTED.value,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def build_aggregate(
        self,
        mon_session: MonitoringSession,
        signals: list[ObservationSignal],
        *,
        face_absence_threshold: float | None = None,
        off_screen_threshold: float | None = None,
    ) -> MonitoringAggregate:
        """Compute a MonitoringAggregate entity from session and ordered signals."""
        ordered = sorted(signals, key=lambda s: _as_utc(s.timestamp))
        window_start = _as_utc(mon_session.started_at)
        raw_end = (
            _as_utc(mon_session.stopped_at)
            if mon_session.stopped_at is not None
            else (_as_utc(ordered[-1].timestamp) if ordered else window_start)
        )
        window_end = max(window_start, raw_end)

        elapsed_wall_seconds = max(0.0, (window_end - window_start).total_seconds())
        paused_seconds = max(0.0, float(mon_session.total_paused_seconds or 0.0))
        total_monitoring_duration = max(0.0, elapsed_wall_seconds - paused_seconds)

        # Cap single-interval delta so missing data gaps are never fabricated as absence
        max_step_seconds = max(
            float(self._settings.MONITORING_TELEMETRY_THROTTLE_SECONDS) * 4.0,
            10.0,
        )

        event_counts = Counter(sig.signal_type for sig in ordered)
        head_direction_dist: Counter[str] = Counter()
        confidences: list[float] = []
        low_confidence_count = 0

        face_presence_dur = 0.0
        no_face_dur = 0.0
        off_screen_gaze_dur = 0.0
        multiple_face_occurrences = 0
        head_direction_changes = 0
        camera_available_samples = 0
        camera_total_samples = 0

        # Track presence/gaze timelines from observed signals only
        current_presence: str | None = None
        current_presence_start: datetime | None = None
        last_presence_ts: datetime | None = None
        timeline_segments: list[dict[str, Any]] = []
        current_segment_events = 0

        last_gaze_ts: datetime | None = None
        last_gaze_off_screen = False

        def _flush_segment(end_ts: datetime) -> None:
            nonlocal current_presence, current_presence_start, current_segment_events
            if current_presence is not None and current_presence_start is not None:
                dur = max(0.0, (end_ts - current_presence_start).total_seconds())
                timeline_segments.append(
                    {
                        "status": current_presence,
                        "start": current_presence_start.isoformat(),
                        "end": end_ts.isoformat(),
                        "duration_seconds": round(dur, 2),
                        "events_count": current_segment_events,
                    }
                )
            current_presence = None
            current_presence_start = None
            current_segment_events = 0

        for sig in ordered:
            ts = _as_utc(sig.timestamp)
            sig_type = sig.signal_type
            sig_val = (sig.signal_value or "").strip().lower()
            meta = sig.signal_metadata or {}

            if (
                sig_type != SignalType.CAMERA_STATE_CHANGED.value
                and not sig_type.startswith("ANOMALY_")
            ):
                confidences.append(float(sig.confidence))

            low_conf_thresh = self._settings.MONITORING_CONFIDENCE_THRESHOLD
            if (
                sig_type in self.LOW_CONFIDENCE_TYPES
                or float(sig.confidence) < low_conf_thresh
            ):
                low_confidence_count += 1

            # Head direction extraction
            direction = str(meta.get("head_direction") or "").strip().lower()
            if not direction and sig_type in self.HEAD_CHANGE_TYPES and sig_val:
                direction = sig_val
            if direction in {"forward", "left", "right", "up", "down"}:
                head_direction_dist[direction] += 1

            if sig_type in self.HEAD_CHANGE_TYPES:
                head_direction_changes += 1

            if sig_type in self.MULTI_FACE_TYPES:
                multiple_face_occurrences += 1

            # Camera availability tracking
            if sig_type == SignalType.CAMERA_STATE_CHANGED.value:
                camera_total_samples += 1
                if sig_val not in self.UNAVAILABLE_CAMERA_STATES:
                    camera_available_samples += 1
            elif sig_type in (
                SignalType.CAMERA_UNAVAILABLE.value,
                SignalType.CAMERA_DISABLED.value,
                SignalType.CAMERA_STREAM_INTERRUPTED.value,
            ):
                camera_total_samples += 1
            elif sig_type in (
                self.FACE_PRESENT_TYPES | self.NO_FACE_TYPES | self.MULTI_FACE_TYPES
            ):
                camera_total_samples += 1
                camera_available_samples += 1

            # Bounded interval duration accumulation for face state
            new_presence: str | None = None
            if sig_type in self.FACE_PRESENT_TYPES:
                new_presence = "FACE_PRESENT"
            elif sig_type in self.NO_FACE_TYPES:
                new_presence = "NO_FACE_DETECTED"
            elif sig_type in self.MULTI_FACE_TYPES:
                new_presence = "MULTIPLE_FACES_DETECTED"
            elif sig_type == SignalType.CAMERA_DISABLED.value or (
                sig_type == SignalType.CAMERA_STATE_CHANGED.value
                and sig_val == CameraState.CAMERA_DISABLED.value
            ):
                new_presence = "CAMERA_DISABLED"
            elif sig_type == SignalType.CAMERA_STREAM_INTERRUPTED.value or (
                sig_type == SignalType.CAMERA_STATE_CHANGED.value
                and sig_val == CameraState.CAMERA_STREAM_INTERRUPTED.value
            ):
                new_presence = "CAMERA_STREAM_INTERRUPTED"
            elif sig_type == SignalType.CAMERA_UNAVAILABLE.value or (
                sig_type == SignalType.CAMERA_STATE_CHANGED.value
                and sig_val in self.UNAVAILABLE_CAMERA_STATES
            ):
                new_presence = "CAMERA_UNAVAILABLE"

            if new_presence is not None:
                if last_presence_ts is not None and current_presence is not None:
                    delta = min(
                        max(0.0, (ts - last_presence_ts).total_seconds()),
                        max_step_seconds,
                    )
                    if current_presence in ("FACE_PRESENT", "MULTIPLE_FACES_DETECTED"):
                        face_presence_dur += delta
                    elif current_presence == "NO_FACE_DETECTED":
                        no_face_dur += delta

                if current_presence != new_presence:
                    bounded_end = (
                        min(ts, last_presence_ts + timedelta(seconds=max_step_seconds))
                        if last_presence_ts is not None
                        else ts
                    )
                    _flush_segment(bounded_end)
                    current_presence = new_presence
                    current_presence_start = ts
                current_segment_events += 1
                last_presence_ts = ts

            # Approximate off-screen gaze interval accumulation
            if (
                sig_type in self.OFF_SCREEN_TYPES
                or sig_type == SignalType.GAZE_FORWARD.value
            ):
                is_off = sig_type in self.OFF_SCREEN_TYPES
                if last_gaze_ts is not None and last_gaze_off_screen:
                    gaze_delta = min(
                        max(0.0, (ts - last_gaze_ts).total_seconds()),
                        max_step_seconds,
                    )
                    off_screen_gaze_dur += gaze_delta
                last_gaze_off_screen = is_off
                last_gaze_ts = ts
            elif (
                last_gaze_off_screen
                and last_gaze_ts is not None
                and sig_type
                in (
                    self.FACE_PRESENT_TYPES | self.NO_FACE_TYPES | self.MULTI_FACE_TYPES
                )
            ):
                gaze_delta = min(
                    max(0.0, (ts - last_gaze_ts).total_seconds()),
                    max_step_seconds,
                )
                off_screen_gaze_dur += gaze_delta
                last_gaze_off_screen = False
                last_gaze_ts = ts

        if current_presence is not None and last_presence_ts is not None:
            end_seg = max(last_presence_ts, min(window_end, last_presence_ts))
            if (
                window_end > last_presence_ts
                and (window_end - last_presence_ts).total_seconds() <= max_step_seconds
            ):
                tail_delta = (window_end - last_presence_ts).total_seconds()
                if current_presence in ("FACE_PRESENT", "MULTIPLE_FACES_DETECTED"):
                    face_presence_dur += tail_delta
                elif current_presence == "NO_FACE_DETECTED":
                    no_face_dur += tail_delta
                end_seg = window_end
            _flush_segment(end_seg)

        # Invariant: presence/absence/gaze durations cannot exceed active duration
        face_presence_dur = min(face_presence_dur, total_monitoring_duration)
        no_face_dur = min(
            no_face_dur,
            max(0.0, total_monitoring_duration - face_presence_dur),
        )
        off_screen_gaze_dur = min(off_screen_gaze_dur, total_monitoring_duration)

        avg_conf = round(sum(confidences) / len(confidences), 4) if confidences else 1.0
        cam_ratio = (
            round(camera_available_samples / camera_total_samples, 4)
            if camera_total_samples > 0
            else (
                0.0
                if mon_session.camera_state in self.UNAVAILABLE_CAMERA_STATES
                else 1.0
            )
        )

        # Data quality & neutral status classification
        optical_count = sum(
            event_counts.get(t, 0)
            for t in (
                self.FACE_PRESENT_TYPES
                | self.NO_FACE_TYPES
                | self.MULTI_FACE_TYPES
                | self.HEAD_CHANGE_TYPES
                | self.OFF_SCREEN_TYPES
                | self.LOW_CONFIDENCE_TYPES
            )
        )
        total_events_count = len(ordered)
        low_conf_ratio = (
            (low_confidence_count / optical_count) if optical_count > 0 else 1.0
        )

        if (cam_ratio < 0.25 and optical_count == 0) or (
            mon_session.camera_state in self.UNAVAILABLE_CAMERA_STATES
            and optical_count == 0
        ):
            data_quality = ObservationDataQuality.INSUFFICIENT.value
        elif (
            optical_count < self._settings.MONITORING_MIN_SIGNALS_FOR_SUFFICIENT_DATA
            or total_monitoring_duration < 5.0
        ):
            data_quality = ObservationDataQuality.INSUFFICIENT.value
        elif (
            low_conf_ratio > self._settings.MONITORING_LOW_CONFIDENCE_RATIO_THRESHOLD
            or avg_conf < self._settings.MONITORING_CONFIDENCE_THRESHOLD
        ):
            data_quality = ObservationDataQuality.LOW.value
        elif avg_conf >= 0.8 and cam_ratio >= 0.9:
            data_quality = ObservationDataQuality.HIGH.value
        else:
            data_quality = ObservationDataQuality.MEDIUM.value

        abs_thresh = (
            face_absence_threshold
            if face_absence_threshold is not None
            else self._settings.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS
        )
        off_thresh = (
            off_screen_threshold
            if off_screen_threshold is not None
            else self._settings.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS
        )
        anomaly_count = sum(
            count for key, count in event_counts.items() if key.startswith("ANOMALY_")
        )

        cam_unavailable_events = sum(
            event_counts.get(t, 0)
            for t in (
                SignalType.CAMERA_UNAVAILABLE.value,
                SignalType.CAMERA_DISABLED.value,
                SignalType.CAMERA_STREAM_INTERRUPTED.value,
            )
        )
        if (
            mon_session.camera_state in self.UNAVAILABLE_CAMERA_STATES
            and cam_ratio < 0.25
        ) or (cam_unavailable_events > 0 and optical_count == 0):
            obs_status = ObservationStatus.MONITORING_UNAVAILABLE.value
        elif data_quality == ObservationDataQuality.INSUFFICIENT.value:
            obs_status = ObservationStatus.INSUFFICIENT_OBSERVATION_DATA.value
        elif (
            multiple_face_occurrences > 0
            or no_face_dur >= abs_thresh
            or off_screen_gaze_dur >= off_thresh
            or anomaly_count >= self._settings.TEACHER_MONITORING_ANOMALY_THRESHOLD
        ):
            obs_status = ObservationStatus.OBSERVATION_REQUIRES_ATTENTION.value
        else:
            obs_status = ObservationStatus.NORMAL_OBSERVATION.value

        return MonitoringAggregate(
            session_id=mon_session.id,
            attempt_id=mon_session.attempt_id,
            student_id=mon_session.student_id,
            window_start=window_start,
            window_end=window_end,
            total_monitoring_duration_seconds=round(total_monitoring_duration, 2),
            face_presence_duration_seconds=round(face_presence_dur, 2),
            no_face_duration_seconds=round(no_face_dur, 2),
            multiple_face_occurrences=multiple_face_occurrences,
            head_direction_changes=head_direction_changes,
            possible_off_screen_gaze_duration_seconds=round(off_screen_gaze_dur, 2),
            average_detection_confidence=avg_conf,
            camera_availability_ratio=cam_ratio,
            low_confidence_count=low_confidence_count,
            total_events_count=total_events_count,
            observation_data_quality=data_quality,
            observation_status=obs_status,
            event_counts=dict(event_counts),
            head_direction_distribution=dict(head_direction_dist),
            timeline_segments=timeline_segments[:100],
        )
