"""Deterministic event aggregation service for Phase 9 AI Monitoring.

Synthesizes non-accusatory session summaries, bounded duration metrics, data
quality assessments, timeline segments, explicit interval accounting, and
300s trend-only diagnostics strictly from observed telemetry.
Missing telemetry gaps and low-visibility intervals are NEVER fabricated into
abnormal behavior durations.
"""

from __future__ import annotations

from collections import Counter, defaultdict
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
from backend.app.services.monitoring.detectors import (
    HEAD_AWAY_DIRECTIONS,
    INACTIVE_DEVICE_STATES,
    compute_credit_cap_presence,
    compute_credit_cap_target,
    compute_max_step_presence,
    compute_max_step_target,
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
    # PROLONGED_EYE_CLOSURE is tracked independently from OFF_SCREEN_TYPES.
    OFF_SCREEN_TYPES = {
        SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.HEAD_AWAY.value,
        SignalType.GAZE_AWAY_FROM_SCREEN.value,
    }
    HEAD_DOWN_TYPES = {
        SignalType.HEAD_DOWN.value,
    }
    EYE_CLOSURE_TYPES = {
        SignalType.EYES_CLOSED.value,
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
    EXCLUDED_PERSISTENCE_REASONS = frozenset(
        {
            "future_timestamp_skew",
            "stale_timestamp",
            "legacy_insufficient_metadata",
            "inconsistent_camera_metadata",
            "low_visibility_unreliable",
            "pre_config_change_no_snapshot",
            "beyond_finalization_watermark",
        }
    )

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @classmethod
    def _is_signal_excluded_from_metrics(cls, sig: ObservationSignal) -> bool:
        meta = sig.signal_metadata or {}
        if meta.get("persistence_exclusion_reason") in cls.EXCLUDED_PERSISTENCE_REASONS:
            return True
        if meta.get("persistence_eligible") is False:
            return True
        if meta.get("image_quality_state") in {
            "LOW_VISIBILITY",
            "CAMERA_IMAGE_UNUSABLE",
            "NOT_EVALUATED",
            "UNKNOWN",
        }:
            return True
        if meta.get("camera_device_state") in INACTIVE_DEVICE_STATES:
            return True
        return False

    def compute_window_diagnostics(
        self,
        mon_session: MonitoringSession,
        signals: list[ObservationSignal],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Compute interval_accounting & 300s long_window_trends (0 alerts)."""
        ordered = sorted(signals, key=lambda s: _as_utc(s.timestamp))
        max_step_target = compute_max_step_target(self._settings)
        credit_cap_target = compute_credit_cap_target(self._settings, max_step_target)
        max_step_presence = compute_max_step_presence(self._settings)
        credit_cap_presence = compute_credit_cap_presence(
            self._settings, max_step_presence
        )

        face_presence_seconds = 0.0
        no_face_seconds = 0.0
        off_screen_seconds = 0.0
        head_down_seconds = 0.0
        eye_closure_seconds = 0.0
        low_visibility_seconds = 0.0
        camera_inactive_seconds = 0.0
        missing_gap_seconds = 0.0
        credit_cap_trimmed_seconds = 0.0
        excluded_signal_count = 0

        last_ts: datetime | None = None
        last_kind: str | None = None  # presence/absence/low_vis/inactive
        last_away_ts: datetime | None = None
        last_away_active = False
        last_hdown_ts: datetime | None = None
        last_hdown_active = False
        last_eye_ts: datetime | None = None
        last_eye_active = False

        intervals_for_long: list[tuple[datetime, str, float]] = []

        for sig in ordered:
            ts = _as_utc(sig.timestamp)
            sig_type = sig.signal_type
            sig_val = (sig.signal_value or "").strip().lower()
            meta = sig.signal_metadata or {}

            reason = meta.get("persistence_exclusion_reason")
            if reason in {
                "future_timestamp_skew",
                "stale_timestamp",
                "legacy_insufficient_metadata",
                "inconsistent_camera_metadata",
                "pre_config_change_no_snapshot",
                "beyond_finalization_watermark",
            }:
                excluded_signal_count += 1
                continue

            # Identify LOW_VISIBILITY or CAMERA_INACTIVE explicitly
            if (
                sig_type == SignalType.LOW_VISIBILITY.value
                or meta.get("image_quality_state") == "LOW_VISIBILITY"
            ):
                if last_ts is not None:
                    gap = max(0.0, (ts - last_ts).total_seconds())
                    if gap <= max_step_presence:
                        low_visibility_seconds += gap
                    else:
                        missing_gap_seconds += gap
                last_ts = ts
                last_kind = "low_vis"
                last_away_active = False
                last_hdown_active = False
                last_eye_active = False
                excluded_signal_count += 1
                continue

            if (
                sig_type
                in {
                    SignalType.CAMERA_DISABLED.value,
                    SignalType.CAMERA_UNAVAILABLE.value,
                    SignalType.CAMERA_STREAM_INTERRUPTED.value,
                    SignalType.CAMERA_OCCLUDED.value,
                }
                or (
                    sig_type == SignalType.CAMERA_STATE_CHANGED.value
                    and sig_val in self.UNAVAILABLE_CAMERA_STATES
                )
                or meta.get("camera_device_state") in INACTIVE_DEVICE_STATES
                or meta.get("image_quality_state") == "CAMERA_IMAGE_UNUSABLE"
            ):
                if last_ts is not None:
                    gap = max(0.0, (ts - last_ts).total_seconds())
                    if gap <= max_step_presence:
                        camera_inactive_seconds += gap
                    else:
                        missing_gap_seconds += gap
                last_ts = ts
                last_kind = "inactive"
                last_away_active = False
                last_hdown_active = False
                last_eye_active = False
                continue

            # Optical signal handling
            kind: str | None = None
            if sig_type in self.FACE_PRESENT_TYPES | self.MULTI_FACE_TYPES:
                kind = "presence"
            elif sig_type in self.NO_FACE_TYPES:
                kind = "absence"
            elif (
                sig_type
                in self.OFF_SCREEN_TYPES
                | self.HEAD_DOWN_TYPES
                | self.EYE_CLOSURE_TYPES
                | {
                    SignalType.HEAD_DIRECTION_CHANGED.value,
                    SignalType.GAZE_FORWARD.value,
                }
            ):
                kind = "presence"

            if kind is not None:
                if last_ts is not None and last_kind in {"presence", "absence"}:
                    gap = max(0.0, (ts - last_ts).total_seconds())
                    step_bound = (
                        max_step_presence
                        if last_kind == "presence"
                        else max_step_target
                    )
                    cap_bound = (
                        credit_cap_presence
                        if last_kind == "presence"
                        else credit_cap_target
                    )
                    if gap > step_bound:
                        missing_gap_seconds += gap
                    else:
                        if gap > cap_bound:
                            credit_cap_trimmed_seconds += gap - cap_bound
                        credit = min(gap, cap_bound)
                        if last_kind == "presence":
                            face_presence_seconds += credit
                            intervals_for_long.append((ts, "presence", credit))
                        elif last_kind == "absence":
                            no_face_seconds += credit
                            intervals_for_long.append((ts, "abs", credit))
                last_ts = ts
                last_kind = kind

            # Channel-independent away accounting
            head_dir = str(meta.get("head_direction") or "").strip().lower()
            is_away_sig = (
                sig_type in self.OFF_SCREEN_TYPES
                or (
                    sig_type == SignalType.HEAD_DIRECTION_CHANGED.value
                    and sig_val in HEAD_AWAY_DIRECTIONS
                )
                or (
                    sig_type
                    in {
                        SignalType.GAZE_FORWARD.value,
                        SignalType.GAZE_TOWARD_SCREEN.value,
                    }
                    and head_dir in HEAD_AWAY_DIRECTIONS
                )
            )
            if (
                is_away_sig
                or sig_type
                in {
                    SignalType.HEAD_FORWARD.value,
                    SignalType.GAZE_FORWARD.value,
                    SignalType.GAZE_TOWARD_SCREEN.value,
                }
                | self.NO_FACE_TYPES
            ):
                if last_away_ts is not None and last_away_active:
                    gap = max(0.0, (ts - last_away_ts).total_seconds())
                    if gap <= max_step_target:
                        credit = min(gap, credit_cap_target)
                        off_screen_seconds += credit
                        intervals_for_long.append((ts, "away", credit))
                last_away_active = is_away_sig
                last_away_ts = ts

            # Head-down accounting
            is_hdown_sig = (
                sig_type in self.HEAD_DOWN_TYPES
                or (
                    sig_type == SignalType.HEAD_DIRECTION_CHANGED.value
                    and sig_val == "down"
                )
                or (
                    sig_type
                    in {
                        SignalType.GAZE_FORWARD.value,
                        SignalType.GAZE_TOWARD_SCREEN.value,
                    }
                    and head_dir == "down"
                )
            )
            if (
                is_hdown_sig
                or sig_type
                in {
                    SignalType.HEAD_FORWARD.value,
                    SignalType.GAZE_FORWARD.value,
                    SignalType.GAZE_TOWARD_SCREEN.value,
                }
                | self.NO_FACE_TYPES
            ):
                if last_hdown_ts is not None and last_hdown_active:
                    gap = max(0.0, (ts - last_hdown_ts).total_seconds())
                    if gap <= max_step_target:
                        credit = min(gap, credit_cap_target)
                        head_down_seconds += credit
                        intervals_for_long.append((ts, "hdown", credit))
                last_hdown_active = is_hdown_sig
                last_hdown_ts = ts

            # Eye closure accounting
            is_eye_sig = sig_type in self.EYE_CLOSURE_TYPES
            if is_eye_sig or sig_type in self.FACE_PRESENT_TYPES | self.NO_FACE_TYPES:
                if last_eye_ts is not None and last_eye_active:
                    gap = max(0.0, (ts - last_eye_ts).total_seconds())
                    if gap <= max_step_target:
                        credit = min(gap, credit_cap_target)
                        eye_closure_seconds += credit
                        intervals_for_long.append((ts, "eye", credit))
                last_eye_active = is_eye_sig
                last_eye_ts = ts

        active_observed = face_presence_seconds + no_face_seconds
        interval_accounting = {
            "active_observed_seconds": round(active_observed, 2),
            "face_presence_seconds": round(face_presence_seconds, 2),
            "no_face_seconds": round(no_face_seconds, 2),
            "off_screen_gaze_seconds": round(off_screen_seconds, 2),
            "head_down_seconds": round(head_down_seconds, 2),
            "eye_closure_seconds": round(eye_closure_seconds, 2),
            "low_visibility_seconds": round(low_visibility_seconds, 2),
            "camera_inactive_seconds": round(camera_inactive_seconds, 2),
            "missing_gap_seconds": round(missing_gap_seconds, 2),
            "credit_cap_trimmed_seconds": round(credit_cap_trimmed_seconds, 2),
            "excluded_signal_count": excluded_signal_count,
        }

        # 300s Long-Window Trend Summary (Trend ONLY — strictly 0 alerts!)
        w_long = max(60.0, float(self._settings.MONITORING_LONG_WINDOW_SECONDS))
        anchor_end = (
            _as_utc(ordered[-1].timestamp)
            if ordered
            else _as_utc(mon_session.stopped_at or mon_session.started_at)
        )
        long_start = anchor_end - timedelta(seconds=w_long)
        long_totals: dict[str, float] = defaultdict(float)
        for ts_i, ch_i, dur_i in intervals_for_long:
            if ts_i >= long_start:
                long_totals[ch_i] += dur_i
        long_observed = long_totals["presence"] + long_totals["abs"]
        channel_ratios = {
            "abs": round(long_totals["abs"] / long_observed, 4)
            if long_observed > 0
            else 0.0,
            "away": round(long_totals["away"] / long_observed, 4)
            if long_observed > 0
            else 0.0,
            "hdown": round(long_totals["hdown"] / long_observed, 4)
            if long_observed > 0
            else 0.0,
            "eye": round(long_totals["eye"] / long_observed, 4)
            if long_observed > 0
            else 0.0,
        }
        long_window_trends = {
            "window_seconds": w_long,
            "window_start": long_start.isoformat(),
            "window_end": anchor_end.isoformat(),
            "alerts_generated": 0,  # Hard invariant: long window is trend-only
            "observed_seconds": round(long_observed, 2),
            "channel_seconds": {k: round(v, 2) for k, v in long_totals.items()},
            "channel_ratios": channel_ratios,
            "disclaimer": (
                "Tổng hợp xu hướng cửa sổ dài (300s) chỉ phục vụ quan sát bối cảnh, "
                "không tự động sinh cảnh báo và không đánh giá mức độ tập trung."
            ),
        }
        return interval_accounting, long_window_trends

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

        # Bounded missing-data cutoff and per-step credit caps:
        # Beyond max_step -> credit 0.0s (never fabricate missing time as state).
        max_step_target = compute_max_step_target(self._settings)
        credit_cap_target = compute_credit_cap_target(self._settings, max_step_target)
        max_step_presence = compute_max_step_presence(self._settings)
        credit_cap_presence = compute_credit_cap_presence(
            self._settings, max_step_presence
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

            reason = meta.get("persistence_exclusion_reason")
            if reason in {
                "future_timestamp_skew",
                "stale_timestamp",
                "legacy_insufficient_metadata",
                "inconsistent_camera_metadata",
                "pre_config_change_no_snapshot",
                "beyond_finalization_watermark",
            }:
                continue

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

            if (
                sig_type in self.MULTI_FACE_TYPES
                and not self._is_signal_excluded_from_metrics(sig)
            ):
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

            # Bounded interval duration accumulation for presence & quality states
            new_presence: str | None = None
            is_low_vis = (
                sig_type == SignalType.LOW_VISIBILITY.value
                or meta.get("image_quality_state") == "LOW_VISIBILITY"
            )
            if is_low_vis:
                new_presence = "LOW_VISIBILITY"
            elif (
                meta.get("image_quality_state") == "CAMERA_IMAGE_UNUSABLE"
                or sig_type == SignalType.CAMERA_OCCLUDED.value
            ):
                new_presence = "CAMERA_IMAGE_UNUSABLE"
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
            elif sig_type in self.FACE_PRESENT_TYPES:
                new_presence = "FACE_PRESENT"
            elif sig_type in self.NO_FACE_TYPES:
                new_presence = "NO_FACE_DETECTED"
            elif sig_type in self.MULTI_FACE_TYPES:
                new_presence = "MULTIPLE_FACES_DETECTED"

            if new_presence is not None:
                if last_presence_ts is not None and current_presence is not None:
                    gap = max(0.0, (ts - last_presence_ts).total_seconds())
                    if current_presence in ("FACE_PRESENT", "MULTIPLE_FACES_DETECTED"):
                        if gap <= max_step_presence:
                            face_presence_dur += min(gap, credit_cap_presence)
                    elif current_presence == "NO_FACE_DETECTED":
                        if gap <= max_step_target:
                            no_face_dur += min(gap, credit_cap_target)
                    # LOW_VISIBILITY and inactive camera never accumulate duration

                if current_presence != new_presence:
                    step_for_cur = (
                        max_step_presence
                        if current_presence
                        in ("FACE_PRESENT", "MULTIPLE_FACES_DETECTED")
                        else max_step_target
                    )
                    if last_presence_ts is not None:
                        gap_end = (ts - last_presence_ts).total_seconds()
                        bounded_end = (
                            ts if gap_end <= step_for_cur else last_presence_ts
                        )
                    else:
                        bounded_end = ts
                    _flush_segment(bounded_end)
                    current_presence = new_presence
                    current_presence_start = ts
                current_segment_events += 1
                last_presence_ts = ts

            # Off-screen gaze interval accounting (separated from EYE_CLOSURE)
            if is_low_vis or new_presence in {
                "CAMERA_IMAGE_UNUSABLE",
                "CAMERA_DISABLED",
                "CAMERA_STREAM_INTERRUPTED",
                "CAMERA_UNAVAILABLE",
            }:
                last_gaze_off_screen = False
                last_gaze_ts = ts
            else:
                head_dir_now = str(meta.get("head_direction") or "").strip().lower()
                is_off = (
                    sig_type in self.OFF_SCREEN_TYPES
                    or (
                        sig_type == SignalType.HEAD_DIRECTION_CHANGED.value
                        and sig_val in HEAD_AWAY_DIRECTIONS
                    )
                    or (
                        sig_type
                        in {
                            SignalType.GAZE_FORWARD.value,
                            SignalType.GAZE_TOWARD_SCREEN.value,
                        }
                        and head_dir_now in HEAD_AWAY_DIRECTIONS
                    )
                )
                is_explicit_recovery = sig_type in (
                    {
                        SignalType.HEAD_FORWARD.value,
                        SignalType.GAZE_FORWARD.value,
                        SignalType.GAZE_TOWARD_SCREEN.value,
                    }
                    | self.NO_FACE_TYPES
                    | self.MULTI_FACE_TYPES
                ) or (
                    sig_type == SignalType.FACE_PRESENT.value
                    and head_dir_now == "forward"
                )
                if is_off:
                    if last_gaze_ts is not None and last_gaze_off_screen:
                        gaze_gap = max(0.0, (ts - last_gaze_ts).total_seconds())
                        if gaze_gap <= max_step_target:
                            off_screen_gaze_dur += min(gaze_gap, credit_cap_target)
                    last_gaze_off_screen = True
                    last_gaze_ts = ts
                elif is_explicit_recovery and last_gaze_off_screen:
                    if last_gaze_ts is not None:
                        gaze_gap = max(0.0, (ts - last_gaze_ts).total_seconds())
                        if gaze_gap <= max_step_target:
                            off_screen_gaze_dur += min(gaze_gap, credit_cap_target)
                    last_gaze_off_screen = False
                    last_gaze_ts = ts

        if current_presence is not None and last_presence_ts is not None:
            step_for_tail = (
                max_step_presence
                if current_presence in ("FACE_PRESENT", "MULTIPLE_FACES_DETECTED")
                else max_step_target
            )
            cap_for_tail = (
                credit_cap_presence
                if current_presence in ("FACE_PRESENT", "MULTIPLE_FACES_DETECTED")
                else credit_cap_target
            )
            end_seg = last_presence_ts
            tail_gap = max(0.0, (window_end - last_presence_ts).total_seconds())
            if window_end > last_presence_ts and tail_gap <= step_for_tail:
                credited_tail = min(tail_gap, cap_for_tail)
                if current_presence in ("FACE_PRESENT", "MULTIPLE_FACES_DETECTED"):
                    face_presence_dur += credited_tail
                elif current_presence == "NO_FACE_DETECTED":
                    no_face_dur += credited_tail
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
                | self.EYE_CLOSURE_TYPES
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
