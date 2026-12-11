"""Pluggable detector implementations for Phase 9 AI Observational Monitoring.

Implements CameraStateDetector, FacePresenceDetector, GazeAttentionDetector,
BrowserFocusDetector, and AnomalyAggregator plus server-side metadata consistency,
event-time watermark lifecycle helpers, recovery confirmation, and parameter
monotonicity classification.

Strict Invariant: All outputs are observational telemetry. Automated cheating
accusations, attention scoring claims, and automated penalties are strictly forbidden.
"""

from __future__ import annotations

import math
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from backend.app.core.config import Settings, get_settings
from backend.app.models.monitoring import (
    CameraState,
    MonitoringEventType,
    ObservationSignal,
    SignalType,
)
from backend.app.schemas.monitoring import (
    HEURISTIC_CONFIDENCE_BASES,
    ObservationSignalCreate,
)
from backend.app.services.monitoring.base import BaseMonitoringDetector

ParameterDirectionality = Literal[
    "HIGHER_VALUE_MORE_STRICT",
    "LOWER_VALUE_MORE_STRICT",
    "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
]

TEMPORAL_PARAMETER_DIRECTIONALITY: dict[str, ParameterDirectionality] = {
    "face_absence_threshold_seconds": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS": "HIGHER_VALUE_MORE_STRICT",
    "off_screen_gaze_threshold_seconds": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS": "HIGHER_VALUE_MORE_STRICT",
    "head_down_threshold_seconds": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_HEAD_DOWN_THRESHOLD_SECONDS": "HIGHER_VALUE_MORE_STRICT",
    "eye_closure_threshold_seconds": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS": "HIGHER_VALUE_MORE_STRICT",
    "head_yaw_threshold_degrees": "HIGHER_VALUE_MORE_STRICT",
    "head_pitch_threshold_degrees": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_MEDIUM_WINDOW_MIN_EPISODES": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_MEDIUM_WINDOW_MIN_RATIO": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_MEDIUM_WINDOW_COOLDOWN_SECONDS": "HIGHER_VALUE_MORE_STRICT",
    "MONITORING_RECOVERY_CONFIRMATION_SECONDS": "LOWER_VALUE_MORE_STRICT",
    "MONITORING_RECOVERY_CONFIRMATION_SAMPLES": "LOWER_VALUE_MORE_STRICT",
    "confidence_threshold": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
    "MONITORING_CONFIDENCE_THRESHOLD": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
    "processing_fps": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
    "MONITORING_MEDIUM_WINDOW_SECONDS": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
    "MONITORING_FLICKER_BRIDGE_SECONDS": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
    "MONITORING_MAX_STEP_CAP_SECONDS": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
    "MONITORING_STEP_DURATION_CREDIT_CAP_SECONDS": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
    "MONITORING_PRESENCE_CREDIT_CAP_SECONDS": "NON_MONOTONIC_OR_CONTEXT_DEPENDENT",
}

CAMERA_DEVICE_STATES = frozenset(
    {
        "CAMERA_ACTIVE",
        "CAMERA_DISABLED",
        "CAMERA_UNAVAILABLE",
        "CAMERA_PERMISSION_DENIED",
        "CAMERA_ERROR",
        "CAMERA_STREAM_INTERRUPTED",
        "PAUSED",
    }
)
INACTIVE_DEVICE_STATES = frozenset(
    {
        "CAMERA_DISABLED",
        "CAMERA_UNAVAILABLE",
        "CAMERA_PERMISSION_DENIED",
        "CAMERA_ERROR",
        "CAMERA_STREAM_INTERRUPTED",
        "PAUSED",
    }
)
IMAGE_QUALITY_STATES = frozenset(
    {
        "USABLE",
        "LOW_VISIBILITY",
        "CAMERA_IMAGE_UNUSABLE",
        "NOT_EVALUATED",
        "UNKNOWN",
    }
)
LENS_OCCLUSION_STATES = frozenset(
    {
        "NONE",
        "SUSPECTED_LENS_OCCLUSION",
        "NOT_EVALUATED",
        "UNKNOWN",
    }
)
FACE_DETECTION_STATES = frozenset(
    {
        "FACE_PRESENT",
        "NO_FACE",
        "MULTIPLE_FACES",
        "FACE_DETECTION_UNCERTAIN",
        "NOT_EVALUATED",
    }
)

ABSENCE_SIGNAL_TYPES = frozenset(
    {
        SignalType.FACE_ABSENT.value,
        SignalType.NO_FACE_DETECTED.value,
    }
)
MULTI_FACE_SIGNAL_TYPES = frozenset(
    {
        SignalType.MULTIPLE_FACES.value,
        SignalType.MULTIPLE_FACES_DETECTED.value,
    }
)
HEAD_DOWN_SIGNAL_TYPES = frozenset({SignalType.HEAD_DOWN.value})
EYE_CLOSURE_SIGNAL_TYPES = frozenset(
    {
        SignalType.EYES_CLOSED.value,
        SignalType.PROLONGED_EYE_CLOSURE.value,
    }
)
HEAD_AWAY_OR_GAZE_SIGNAL_TYPES = frozenset(
    {
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
        SignalType.HEAD_AWAY.value,
        SignalType.GAZE_AWAY_FROM_SCREEN.value,
    }
)
UNCERTAIN_OPTICAL_SIGNAL_TYPES = frozenset(
    {
        SignalType.FACE_DETECTION_UNCERTAIN.value,
        SignalType.LOW_DETECTION_CONFIDENCE.value,
        SignalType.ATTENTION_UNCERTAIN.value,
    }
)
OPTICAL_LEARNER_SIGNAL_TYPES = frozenset(
    ABSENCE_SIGNAL_TYPES
    | MULTI_FACE_SIGNAL_TYPES
    | HEAD_DOWN_SIGNAL_TYPES
    | EYE_CLOSURE_SIGNAL_TYPES
    | HEAD_AWAY_OR_GAZE_SIGNAL_TYPES
    | UNCERTAIN_OPTICAL_SIGNAL_TYPES
    | {
        SignalType.FACE_PRESENT.value,
        SignalType.HEAD_FORWARD.value,
        SignalType.HEAD_DIRECTION_CHANGED.value,
        SignalType.GAZE_FORWARD.value,
        SignalType.GAZE_TOWARD_SCREEN.value,
        SignalType.FACIAL_EXPRESSION_DETECTED.value,
        SignalType.MOUTH_ACTIVITY_DETECTED.value,
    }
)
CAMERA_HARDWARE_OR_QUALITY_SIGNAL_TYPES = frozenset(
    {
        SignalType.CAMERA_STATE_CHANGED.value,
        SignalType.CAMERA_DISABLED.value,
        SignalType.CAMERA_UNAVAILABLE.value,
        SignalType.CAMERA_STREAM_INTERRUPTED.value,
        SignalType.CAMERA_OCCLUDED.value,
        SignalType.LOW_VISIBILITY.value,
    }
)
BROWSER_SIGNAL_TYPES = frozenset(
    {
        SignalType.WINDOW_BLUR.value,
        SignalType.WINDOW_FOCUS.value,
        SignalType.TAB_SWITCH.value,
        SignalType.EXAM_VIOLATION_WARNING.value,
        SignalType.EXAM_AUTO_SUBMITTED.value,
    }
)

HEAD_AWAY_DIRECTIONS = frozenset({"left", "right", "up"})


def as_utc(dt: datetime) -> datetime:
    """Normalize naive or aware datetime into UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _as_utc(dt: datetime) -> datetime:
    return as_utc(dt)


def compute_max_step_target(settings: Settings) -> float:
    """Compute hard disconnect step bound from telemetry cadence and jitter."""
    cadence = max(0.25, float(settings.MONITORING_TELEMETRY_THROTTLE_SECONDS))
    jitter = max(0.0, float(settings.MONITORING_TELEMETRY_JITTER_SECONDS))
    cap = max(1.0, float(settings.MONITORING_MAX_STEP_CAP_SECONDS))
    return min(2.0 * cadence + jitter, cap)


def compute_credit_cap_target(settings: Settings, max_step_target: float) -> float:
    """Cap credited per-step duration for target anomaly channels."""
    return min(
        max(0.5, float(settings.MONITORING_STEP_DURATION_CREDIT_CAP_SECONDS)),
        max_step_target,
    )


def compute_max_step_presence(settings: Settings) -> float:
    """Hard disconnect step bound for FACE_PRESENT optical heartbeats (4s cadence)."""
    return max(1.0, float(settings.MONITORING_MAX_STEP_CAP_SECONDS) - 0.5)


def compute_credit_cap_presence(settings: Settings, max_step_presence: float) -> float:
    """Cap credited duration per step for healthy FACE_PRESENT heartbeats."""
    return min(
        max(0.5, float(settings.MONITORING_PRESENCE_CREDIT_CAP_SECONDS)),
        max_step_presence,
    )


def get_signal_confidence_basis(signal: ObservationSignalCreate) -> str:
    """Resolve normalized confidence_basis string from signal_metadata."""
    meta = signal.signal_metadata or {}
    raw = meta.get("confidence_basis") or "legacy_untyped_proxy"
    return str(raw).strip()


def validate_camera_metadata_consistency(
    signal: ObservationSignalCreate,
) -> tuple[bool, str | None, str]:
    """Validate 4-axis camera/image/occlusion/face metadata and cross-axis consistency.

    Returns (is_consistent, exclusion_reason, metadata_status).
    """
    sig_type = signal.signal_type
    meta = signal.signal_metadata or {}

    if sig_type in BROWSER_SIGNAL_TYPES:
        return True, None, "valid_non_optical"

    device_raw = meta.get("camera_device_state")
    quality_raw = meta.get("image_quality_state")
    occlusion_raw = meta.get("lens_occlusion_state")
    face_raw = meta.get("face_detection_state")

    device = (
        str(device_raw).strip()
        if isinstance(device_raw, str) and device_raw.strip()
        else None
    )
    quality = (
        str(quality_raw).strip()
        if isinstance(quality_raw, str) and quality_raw.strip()
        else None
    )
    occlusion = (
        str(occlusion_raw).strip()
        if isinstance(occlusion_raw, str) and occlusion_raw.strip()
        else None
    )
    face = (
        str(face_raw).strip()
        if isinstance(face_raw, str) and face_raw.strip()
        else None
    )

    if sig_type in OPTICAL_LEARNER_SIGNAL_TYPES:
        # Strict Section 5.1 check: optical signals MUST carry all 4 valid axes
        if not (device and quality and occlusion and face):
            return False, "legacy_insufficient_metadata", "legacy_insufficient_metadata"
        if (
            device not in CAMERA_DEVICE_STATES
            or quality not in IMAGE_QUALITY_STATES
            or occlusion not in LENS_OCCLUSION_STATES
            or face not in FACE_DETECTION_STATES
        ):
            return False, "legacy_insufficient_metadata", "legacy_insufficient_metadata"

        # Device inactive cannot emit usable image or evaluated faces
        if device in INACTIVE_DEVICE_STATES:
            if quality in {"USABLE", "LOW_VISIBILITY"} or face != "NOT_EVALUATED":
                return (
                    False,
                    "inconsistent_camera_metadata",
                    "inconsistent_camera_metadata",
                )
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"

        # Unusable / occluded / unevaluated frames require NOT_EVALUATED face state
        if (
            quality in {"CAMERA_IMAGE_UNUSABLE", "NOT_EVALUATED", "UNKNOWN"}
            or occlusion == "SUSPECTED_LENS_OCCLUSION"
        ):
            if face != "NOT_EVALUATED":
                return (
                    False,
                    "inconsistent_camera_metadata",
                    "inconsistent_camera_metadata",
                )
            # Optical learner signal while detector did not/could not evaluate frame
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"

        if face == "NOT_EVALUATED":
            return False, "legacy_insufficient_metadata", "legacy_insufficient_metadata"

        # Cross-check optical signal_type vs face_detection_state
        if sig_type in ABSENCE_SIGNAL_TYPES and face != "NO_FACE":
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"
        if sig_type in MULTI_FACE_SIGNAL_TYPES and face != "MULTIPLE_FACES":
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"
        if sig_type in UNCERTAIN_OPTICAL_SIGNAL_TYPES:
            if face not in {"FACE_DETECTION_UNCERTAIN", "FACE_PRESENT"}:
                return (
                    False,
                    "inconsistent_camera_metadata",
                    "inconsistent_camera_metadata",
                )
        elif (
            sig_type not in ABSENCE_SIGNAL_TYPES
            and sig_type not in MULTI_FACE_SIGNAL_TYPES
        ):
            if face != "FACE_PRESENT":
                return (
                    False,
                    "inconsistent_camera_metadata",
                    "inconsistent_camera_metadata",
                )

        return True, None, "valid_4_axis"

    # Hardware or image quality signals
    if sig_type == SignalType.CAMERA_OCCLUDED.value:
        if face is not None and face != "NOT_EVALUATED":
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"
        if quality == "USABLE":
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"
        if occlusion is not None and occlusion != "SUSPECTED_LENS_OCCLUSION":
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"
        return True, None, "valid_camera_lifecycle"

    if sig_type == SignalType.LOW_VISIBILITY.value:
        if quality is not None and quality != "LOW_VISIBILITY":
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"
        return True, None, "valid_camera_lifecycle"

    if sig_type in CAMERA_HARDWARE_OR_QUALITY_SIGNAL_TYPES:
        if device in INACTIVE_DEVICE_STATES and (
            quality in {"USABLE", "LOW_VISIBILITY"}
            or (face is not None and face != "NOT_EVALUATED")
        ):
            return False, "inconsistent_camera_metadata", "inconsistent_camera_metadata"
        return True, None, "valid_camera_lifecycle"

    return True, None, "valid_non_optical"


def evaluate_signal_eligibility(
    signal: ObservationSignalCreate,
    *,
    settings: Settings,
    received_at: datetime,
    config_effective_at: datetime | None = None,
    has_pre_change_snapshot: bool = False,
    finalization_watermark: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate 3-flag audit/timeline/persistence eligibility for an incoming signal.

    Stamps metadata fields directly on `signal.signal_metadata` (without altering ORM).
    """
    meta = dict(signal.signal_metadata or {})
    ts = as_utc(signal.timestamp)
    recv_utc = as_utc(received_at)
    basis = get_signal_confidence_basis(signal)
    meta.setdefault("confidence_basis", basis)
    meta["confidence_is_calibrated"] = False
    meta["received_at"] = recv_utc.isoformat()
    meta["audit_recorded"] = True

    future_bound = recv_utc + timedelta(
        seconds=max(0.0, float(settings.MONITORING_FUTURE_TIMESTAMP_TOLERANCE_SECONDS))
    )
    stale_bound = recv_utc - timedelta(
        seconds=max(1.0, float(settings.MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS))
    )

    is_consistent, meta_reason, meta_status = validate_camera_metadata_consistency(
        signal
    )
    meta["metadata_status"] = meta_status

    config_resolution_mode = (
        "effective_current_config"
        if config_effective_at is not None
        else "default_settings_config"
    )
    timeline_eligible = True
    persistence_eligible = True
    exclusion_reason: str | None = None

    if ts > future_bound:
        timeline_eligible = False
        persistence_eligible = False
        exclusion_reason = "future_timestamp_skew"
    elif ts < stale_bound:
        timeline_eligible = False
        persistence_eligible = False
        exclusion_reason = "stale_timestamp"
    elif not is_consistent:
        timeline_eligible = False
        persistence_eligible = False
        exclusion_reason = meta_reason or "inconsistent_camera_metadata"
    elif (
        meta.get("image_quality_state") == "LOW_VISIBILITY"
        or signal.signal_type == SignalType.LOW_VISIBILITY.value
    ):
        # LOW_VISIBILITY stays on timeline for quality breakdown only
        timeline_eligible = True
        persistence_eligible = False
        exclusion_reason = "low_visibility_unreliable"
    elif config_effective_at is not None and ts < as_utc(config_effective_at):
        if has_pre_change_snapshot:
            config_resolution_mode = "session_pre_change_snapshot"
        else:
            config_resolution_mode = "excluded_pre_change_no_snapshot"
            persistence_eligible = False
            exclusion_reason = "pre_config_change_no_snapshot"
    elif finalization_watermark is not None and ts < as_utc(finalization_watermark):
        persistence_eligible = False
        exclusion_reason = "beyond_finalization_watermark"

    meta["config_resolution_mode"] = config_resolution_mode
    meta["timeline_eligible"] = timeline_eligible
    meta["persistence_eligible"] = persistence_eligible
    meta["persistence_exclusion_reason"] = exclusion_reason
    signal.signal_metadata = meta
    return meta


def compute_finalization_watermark(
    prev_watermark: datetime | None,
    signals: Sequence[ObservationSignalCreate],
    settings: Settings,
) -> datetime | None:
    """Advance monotonic event-time watermark using ingestion-eligible observations."""
    lateness = timedelta(
        seconds=max(0.0, float(settings.MONITORING_BOUNDED_LATENESS_SECONDS))
    )
    candidate_times: list[datetime] = []
    for sig in signals:
        meta = sig.signal_metadata or {}
        reason = meta.get("persistence_exclusion_reason")
        if reason in {
            "future_timestamp_skew",
            "stale_timestamp",
            "legacy_insufficient_metadata",
            "inconsistent_camera_metadata",
            "pre_config_change_no_snapshot",
        }:
            continue
        candidate_times.append(as_utc(sig.timestamp))

    if not candidate_times:
        return as_utc(prev_watermark) if prev_watermark is not None else None

    newest_event = max(candidate_times)
    computed = newest_event - lateness
    if prev_watermark is not None:
        return max(as_utc(prev_watermark), computed)
    return computed


def is_recovery_confirmed(
    *,
    last_anomaly_ts: datetime,
    candidate_signals: Sequence[ObservationSignalCreate],
    channel_predicate: Callable[[ObservationSignalCreate], bool],
    settings: Settings,
) -> tuple[bool, dict[str, Any]]:
    """Confirm recovery only when N_rec spaced healthy usable samples span >= T_rec."""
    t_rec = max(0.0, float(settings.MONITORING_RECOVERY_CONFIRMATION_SECONDS))
    n_rec = max(1, int(settings.MONITORING_RECOVERY_CONFIRMATION_SAMPLES))
    min_spacing = max(
        0.0, float(settings.MONITORING_RECOVERY_MIN_SAMPLE_SPACING_SECONDS)
    )
    max_recovery_step = compute_max_step_presence(settings)
    anchor_ts = as_utc(last_anomaly_ts)

    qualifying: list[datetime] = []
    for sig in sorted(candidate_signals, key=lambda item: as_utc(item.timestamp)):
        sig_ts = as_utc(sig.timestamp)
        if sig_ts <= anchor_ts:
            continue
        meta = sig.signal_metadata or {}
        if meta.get("persistence_eligible") is False:
            continue
        if not channel_predicate(sig):
            continue
        qualifying.append(sig_ts)

    if not qualifying:
        return False, {
            "confirmed": False,
            "effective_samples": 0,
            "span_seconds": 0.0,
        }

    # Evaluate maximal contiguous runs of healthy usable samples (reset on disconnect)
    run: list[datetime] = []
    for ts in qualifying:
        if not run or (ts - run[-1]).total_seconds() > max_recovery_step:
            run = [ts]
        elif (ts - run[-1]).total_seconds() >= min_spacing:
            run.append(ts)

        if len(run) >= n_rec:
            span = (run[-1] - run[0]).total_seconds()
            if span >= t_rec:
                return True, {
                    "confirmed": True,
                    "effective_samples": len(run),
                    "span_seconds": round(span, 3),
                    "confirmed_at": run[-1].isoformat(),
                }

    span_last = (run[-1] - run[0]).total_seconds() if len(run) >= 2 else 0.0
    return False, {
        "confirmed": False,
        "effective_samples": len(run),
        "span_seconds": round(span_last, 3),
    }


def _build_anomaly_event_id(
    *,
    tier: Literal["s", "m"],
    channel: Literal["abs", "away", "hdown", "eye", "mface"],
    session_id: uuid.UUID | None,
    start_ms: int,
) -> str:
    session_short8 = (
        session_id.hex[:8].lower() if session_id is not None else "00000000"
    )
    return f"evt-{tier}-{channel}-{session_short8}-{start_ms}"[:64]


def _infer_legacy_channel(row: ObservationSignal) -> tuple[str, str]:
    meta = row.signal_metadata or {}
    tier = str(meta.get("window_tier") or "short")
    channel = meta.get("channel")
    if isinstance(channel, str) and channel in {"abs", "away", "hdown", "eye", "mface"}:
        return tier, channel
    if row.signal_type == SignalType.ANOMALY_SUSTAINED_ABSENCE.value:
        return tier, "abs"
    if row.signal_type == SignalType.PROLONGED_EYE_CLOSURE.value:
        return tier, "eye"
    if row.signal_type == SignalType.ANOMALY_MULTIPLE_PERSONS.value:
        return tier, "mface"
    sub = str(meta.get("sub_category") or "")
    if sub == "head_down":
        return tier, "hdown"
    return tier, "away"


class CameraStateDetector(BaseMonitoringDetector):
    """Processes and validates webcam hardware & image quality telemetry."""

    VALID_CAMERA_STATES = {state.value for state in CameraState}
    UNAVAILABLE_HARDWARE_STATES = {
        CameraState.CAMERA_UNAVAILABLE.value,
        CameraState.CAMERA_PERMISSION_DENIED.value,
        CameraState.CAMERA_ERROR.value,
    }
    SUPPORTED_SIGNALS = {
        SignalType.CAMERA_STATE_CHANGED.value,
        SignalType.CAMERA_DISABLED.value,
        SignalType.CAMERA_UNAVAILABLE.value,
        SignalType.CAMERA_STREAM_INTERRUPTED.value,
        SignalType.CAMERA_OCCLUDED.value,
        SignalType.LOW_VISIBILITY.value,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @property
    def detector_name(self) -> str:
        return "CameraStateDetector"

    def is_supported(self, signal_type: str) -> bool:
        return signal_type in self.SUPPORTED_SIGNALS

    def process_signal(
        self, signal: ObservationSignalCreate
    ) -> ObservationSignalCreate | None:
        if not self.is_supported(signal.signal_type):
            return signal

        clamped_confidence = max(0.0, min(1.0, float(signal.confidence)))
        signal.confidence = clamped_confidence

        if signal.signal_type in (
            SignalType.CAMERA_OCCLUDED.value,
            SignalType.LOW_VISIBILITY.value,
        ):
            signal.signal_value = signal.signal_value or signal.signal_type.lower()
            signal.source = "camera_state_detector"
            return signal

        if signal.signal_type == SignalType.CAMERA_DISABLED.value:
            signal.signal_value = CameraState.CAMERA_DISABLED.value
            signal.source = "camera_state_detector"
            return signal

        if signal.signal_type == SignalType.CAMERA_STREAM_INTERRUPTED.value:
            signal.signal_value = CameraState.CAMERA_STREAM_INTERRUPTED.value
            signal.source = "camera_state_detector"
            return signal

        if signal.signal_type == SignalType.CAMERA_UNAVAILABLE.value:
            raw_state = (signal.signal_value or "").strip().lower()
            signal.signal_value = (
                raw_state
                if raw_state in self.UNAVAILABLE_HARDWARE_STATES
                else CameraState.CAMERA_UNAVAILABLE.value
            )
            signal.source = "camera_state_detector"
            return signal

        raw_state = (signal.signal_value or "").strip().lower()
        if raw_state not in self.VALID_CAMERA_STATES:
            signal.signal_value = CameraState.CAMERA_ERROR.value
            signal.confidence = 0.5
        else:
            signal.signal_value = raw_state

        signal.source = "camera_state_detector"
        return signal


class FacePresenceDetector(BaseMonitoringDetector):
    """Processes face detection telemetry and tracks confidence_basis provenance."""

    SUPPORTED_SIGNALS = {
        SignalType.FACE_PRESENT.value,
        SignalType.FACE_ABSENT.value,
        SignalType.NO_FACE_DETECTED.value,
        SignalType.MULTIPLE_FACES.value,
        SignalType.MULTIPLE_FACES_DETECTED.value,
        SignalType.FACE_DETECTION_UNCERTAIN.value,
        SignalType.LOW_DETECTION_CONFIDENCE.value,
        SignalType.UNKNOWN.value,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @property
    def detector_name(self) -> str:
        return "FacePresenceDetector"

    def is_supported(self, signal_type: str) -> bool:
        return signal_type in self.SUPPORTED_SIGNALS

    def process_signal(
        self, signal: ObservationSignalCreate
    ) -> ObservationSignalCreate | None:
        if not self.is_supported(signal.signal_type):
            return signal

        clamped_confidence = max(0.0, min(1.0, float(signal.confidence)))
        signal.confidence = clamped_confidence
        basis = get_signal_confidence_basis(signal)
        meta = dict(signal.signal_metadata or {})
        meta.setdefault("confidence_basis", basis)
        meta["confidence_is_calibrated"] = False

        if signal.signal_type in (
            SignalType.LOW_DETECTION_CONFIDENCE.value,
            SignalType.UNKNOWN.value,
        ):
            signal.signal_value = signal.signal_value or signal.signal_type.lower()
            signal.source = "face_presence_detector"
            signal.signal_metadata = meta
            return signal

        # Only apply detection-score downgrade for detector model or legacy untyped
        if (
            basis in {"model_blendshape_score", "legacy_untyped_proxy"}
            and clamped_confidence < self._settings.MONITORING_CONFIDENCE_THRESHOLD
            and signal.signal_type != SignalType.FACE_DETECTION_UNCERTAIN.value
        ):
            signal.signal_type = SignalType.FACE_DETECTION_UNCERTAIN.value
            signal.signal_value = "low_detection_confidence"
            if "face_detection_state" in meta:
                meta["face_detection_state"] = "FACE_DETECTION_UNCERTAIN"

        signal.signal_metadata = meta
        signal.source = "face_presence_detector"
        return signal


class GazeAttentionDetector(BaseMonitoringDetector):
    """Processes approximate head pose, EAR, and uncalibrated gaze telemetry.

    Heuristic confidences are preserved with confidence_basis and never coerced into
    calibrated probabilities.
    """

    SUPPORTED_SIGNALS = {
        SignalType.HEAD_FORWARD.value,
        SignalType.HEAD_AWAY.value,
        SignalType.HEAD_DOWN.value,
        SignalType.EYES_CLOSED.value,
        SignalType.PROLONGED_EYE_CLOSURE.value,
        SignalType.GAZE_FORWARD.value,
        SignalType.GAZE_TOWARD_SCREEN.value,
        SignalType.GAZE_AWAY_FROM_SCREEN.value,
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.ATTENTION_UNCERTAIN.value,
        SignalType.HEAD_DIRECTION_CHANGED.value,
        SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
        SignalType.FACIAL_EXPRESSION_DETECTED.value,
        SignalType.MOUTH_ACTIVITY_DETECTED.value,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @property
    def detector_name(self) -> str:
        return "GazeAttentionDetector"

    def is_supported(self, signal_type: str) -> bool:
        return signal_type in self.SUPPORTED_SIGNALS

    def process_signal(
        self, signal: ObservationSignalCreate
    ) -> ObservationSignalCreate | None:
        if not self.is_supported(signal.signal_type):
            return signal

        clamped_confidence = max(0.0, min(1.0, float(signal.confidence)))
        signal.confidence = clamped_confidence
        basis = get_signal_confidence_basis(signal)
        meta = dict(signal.signal_metadata or {})
        meta.setdefault("confidence_basis", basis)
        meta["confidence_is_calibrated"] = False

        # Do NOT auto-downgrade heuristic pose/gaze/EAR confidences; preserve type
        if (
            basis in {"model_blendshape_score", "legacy_untyped_proxy"}
            and clamped_confidence < self._settings.MONITORING_CONFIDENCE_THRESHOLD
        ):
            signal.signal_type = SignalType.ATTENTION_UNCERTAIN.value
            signal.signal_value = "uncertain_gaze_orientation"

        signal.signal_metadata = meta
        signal.source = "gaze_attention_detector"
        return signal


class BrowserFocusDetector(BaseMonitoringDetector):
    """Processes browser page visibility and focus state telemetry."""

    SUPPORTED_SIGNALS = {
        SignalType.WINDOW_BLUR.value,
        SignalType.WINDOW_FOCUS.value,
        SignalType.TAB_SWITCH.value,
        SignalType.EXAM_VIOLATION_WARNING.value,
        SignalType.EXAM_AUTO_SUBMITTED.value,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @property
    def detector_name(self) -> str:
        return "BrowserFocusDetector"

    def is_supported(self, signal_type: str) -> bool:
        return signal_type in self.SUPPORTED_SIGNALS

    def process_signal(
        self, signal: ObservationSignalCreate
    ) -> ObservationSignalCreate | None:
        if not self.is_supported(signal.signal_type):
            return signal

        signal.confidence = 1.0
        meta = dict(signal.signal_metadata or {})
        meta.setdefault("confidence_basis", "hardware_state")
        meta["confidence_is_calibrated"] = True
        signal.signal_metadata = meta
        signal.source = "browser_focus_detector"
        return signal


class AnomalyAggregator:
    """Analyzes telemetry streams across short (per-channel) and medium windows.

    Enforces:
    - Bounded missing-data cuts (max_step_target + T_credit_cap_target, 0s beyond gap)
    - Hard breaks on LOW_VISIBILITY, CAMERA_IMAGE_UNUSABLE, PAUSED, inactive camera
    - Channel-isolated soft-break BRIDGE_GAP (< T_bridge, 0s credited to num or denom)
    - Server-side MULTIPLE_FACES persistence across history (no client counters trusted)
    - Event-time watermark OPEN -> FINALIZABLE -> FINALIZED stability
    - Per-channel DB-backed Medium Window (W_med=60s, E_med=3, R_med=0.40)
    """

    ABSENCE_SIGNALS = set(ABSENCE_SIGNAL_TYPES)
    PRESENT_SIGNALS = {
        SignalType.FACE_PRESENT.value,
        SignalType.HEAD_FORWARD.value,
        SignalType.GAZE_FORWARD.value,
        SignalType.GAZE_TOWARD_SCREEN.value,
    }
    MULTI_FACE_SIGNALS = set(MULTI_FACE_SIGNAL_TYPES)
    HEAD_AWAY_OR_GAZE_SIGNALS = set(HEAD_AWAY_OR_GAZE_SIGNAL_TYPES)
    HEAD_DOWN_SIGNALS = set(HEAD_DOWN_SIGNAL_TYPES)
    # Keep alias for backwards callers expecting OFF_SCREEN_SIGNALS constant
    OFF_SCREEN_SIGNALS = set(HEAD_AWAY_OR_GAZE_SIGNAL_TYPES | HEAD_DOWN_SIGNAL_TYPES)
    EYE_CLOSURE_SIGNALS = set(EYE_CLOSURE_SIGNAL_TYPES)
    FORWARD_GAZE_SIGNALS = {
        SignalType.GAZE_FORWARD.value,
        SignalType.GAZE_TOWARD_SCREEN.value,
        SignalType.HEAD_FORWARD.value,
    }
    # LOW_VISIBILITY intentionally excluded from CAMERA_LOSS_SIGNALS
    CAMERA_LOSS_SIGNALS = {
        SignalType.CAMERA_UNAVAILABLE.value,
        SignalType.CAMERA_OCCLUDED.value,
    }
    CAMERA_DISABLED_SIGNALS = {
        SignalType.CAMERA_DISABLED.value,
    }
    CAMERA_INTERRUPTED_SIGNALS = {
        SignalType.CAMERA_STREAM_INTERRUPTED.value,
    }
    NON_STREAMING_CAMERA_VALUES = {
        CameraState.CAMERA_UNAVAILABLE.value,
        CameraState.CAMERA_DISABLED.value,
        CameraState.CAMERA_STREAM_STOPPED.value,
        CameraState.CAMERA_STREAM_INTERRUPTED.value,
        CameraState.CAMERA_PERMISSION_DENIED.value,
        CameraState.CAMERA_ERROR.value,
    }

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self.last_open_episode_updates: list[tuple[uuid.UUID, dict[str, Any]]] = []
        self.last_channel_diagnostics: dict[str, dict[str, float]] = {}

    @staticmethod
    def _obs_id_of(sig: ObservationSignalCreate, idx: int) -> str:
        meta = sig.signal_metadata or {}
        return str(
            sig.observation_id
            or sig.client_event_id
            or meta.get("db_signal_id")
            or f"obs-{int(_as_utc(sig.timestamp).timestamp() * 1000)}-{idx}"
        )

    @staticmethod
    def _parse_existing_episode_windows(
        existing_temporal_anomalies: Sequence[ObservationSignal] | None,
        anomaly_signal_type: str,
        *,
        channel: str | None = None,
        window_tier: str = "short",
    ) -> list[dict[str, Any]]:
        """Extract structured metadata of existing anomalies for a channel/tier."""
        windows: list[dict[str, Any]] = []
        if not existing_temporal_anomalies:
            return windows
        for row in existing_temporal_anomalies:
            if row.signal_type != anomaly_signal_type:
                continue
            row_tier, row_channel = _infer_legacy_channel(row)
            if row_tier != window_tier:
                continue
            if channel is not None and row_channel != channel:
                continue
            trig_ts = _as_utc(row.timestamp)
            ep_start = trig_ts
            meta = dict(row.signal_metadata or {})
            raw_ep_start = meta.get("observed_earliest_ts") or meta.get(
                "episode_started_at"
            )
            if isinstance(raw_ep_start, str):
                try:
                    ep_start = _as_utc(
                        datetime.fromisoformat(raw_ep_start.replace("Z", "+00:00"))
                    )
                except ValueError:
                    ep_start = trig_ts
            ev_id = str(row.client_event_id or row.id)
            windows.append(
                {
                    "row_id": getattr(row, "id", None),
                    "ep_start": ep_start,
                    "trig_ts": trig_ts,
                    "event_id": ev_id,
                    "episode_state": str(meta.get("episode_state") or "OPEN"),
                    "meta": meta,
                }
            )
        return windows

    @classmethod
    def _is_camera_inactive_signal(cls, sig: ObservationSignalCreate) -> bool:
        return (
            sig.signal_type in cls.CAMERA_LOSS_SIGNALS
            or sig.signal_type in cls.CAMERA_DISABLED_SIGNALS
            or sig.signal_type in cls.CAMERA_INTERRUPTED_SIGNALS
            or (
                sig.signal_type == SignalType.CAMERA_STATE_CHANGED.value
                and (sig.signal_value or "").strip().lower()
                in cls.NON_STREAMING_CAMERA_VALUES
            )
        )

    @classmethod
    def _is_hard_break_signal(cls, sig: ObservationSignalCreate) -> bool:
        meta = sig.signal_metadata or {}
        if cls._is_camera_inactive_signal(sig):
            return True
        if sig.signal_type == SignalType.LOW_VISIBILITY.value:
            return True
        if meta.get("image_quality_state") in {
            "LOW_VISIBILITY",
            "CAMERA_IMAGE_UNUSABLE",
            "NOT_EVALUATED",
            "UNKNOWN",
        }:
            return True
        if meta.get("lens_occlusion_state") == "SUSPECTED_LENS_OCCLUSION":
            return True
        if meta.get("camera_device_state") in INACTIVE_DEVICE_STATES:
            return True
        if meta.get("persistence_eligible") is False:
            return True
        return False

    @classmethod
    def is_absence_target(cls, sig: ObservationSignalCreate) -> bool:
        return sig.signal_type in cls.ABSENCE_SIGNALS

    @classmethod
    def is_absence_break(cls, sig: ObservationSignalCreate) -> bool:
        return (
            sig.signal_type in cls.PRESENT_SIGNALS
            or cls._is_hard_break_signal(sig)
            or (
                sig.signal_type in OPTICAL_LEARNER_SIGNAL_TYPES
                and not cls.is_absence_target(sig)
            )
        )

    @classmethod
    def is_head_away_or_gaze_target(cls, sig: ObservationSignalCreate) -> bool:
        if sig.signal_type in cls.HEAD_AWAY_OR_GAZE_SIGNALS:
            return True
        if sig.signal_type == SignalType.HEAD_DIRECTION_CHANGED.value:
            return (sig.signal_value or "").strip().lower() in HEAD_AWAY_DIRECTIONS
        if sig.signal_type in {
            SignalType.GAZE_FORWARD.value,
            SignalType.GAZE_TOWARD_SCREEN.value,
        }:
            meta = sig.signal_metadata or {}
            head_dir = str(meta.get("head_direction") or "").strip().lower()
            if head_dir in HEAD_AWAY_DIRECTIONS:
                return True
        return False

    @classmethod
    def is_head_away_or_gaze_break(cls, sig: ObservationSignalCreate) -> bool:
        if cls.is_head_away_or_gaze_target(sig):
            return False
        if cls._is_hard_break_signal(sig):
            return True
        if sig.signal_type in {
            SignalType.FACE_PRESENT.value,
            SignalType.EYES_CLOSED.value,
        }:
            return False
        return sig.signal_type in OPTICAL_LEARNER_SIGNAL_TYPES

    @classmethod
    def is_head_down_target(cls, sig: ObservationSignalCreate) -> bool:
        if sig.signal_type in cls.HEAD_DOWN_SIGNALS:
            return True
        if sig.signal_type == SignalType.HEAD_DIRECTION_CHANGED.value:
            return (sig.signal_value or "").strip().lower() == "down"
        if sig.signal_type in {
            SignalType.GAZE_FORWARD.value,
            SignalType.GAZE_TOWARD_SCREEN.value,
        }:
            meta = sig.signal_metadata or {}
            head_dir = str(meta.get("head_direction") or "").strip().lower()
            if head_dir == "down":
                return True
        return False

    @classmethod
    def is_head_down_break(cls, sig: ObservationSignalCreate) -> bool:
        if cls.is_head_down_target(sig):
            return False
        if cls._is_hard_break_signal(sig):
            return True
        if sig.signal_type in {
            SignalType.FACE_PRESENT.value,
            SignalType.EYES_CLOSED.value,
        }:
            return False
        return sig.signal_type in OPTICAL_LEARNER_SIGNAL_TYPES

    @classmethod
    def is_off_screen_target(cls, sig: ObservationSignalCreate) -> bool:
        """Legacy helper alias covering head-away, gaze-away, or head-down."""
        return cls.is_head_away_or_gaze_target(sig) or cls.is_head_down_target(sig)

    @classmethod
    def is_off_screen_break(cls, sig: ObservationSignalCreate) -> bool:
        if cls.is_off_screen_target(sig):
            return False
        if cls._is_hard_break_signal(sig):
            return True
        return sig.signal_type in OPTICAL_LEARNER_SIGNAL_TYPES

    @classmethod
    def is_eye_closure_target(cls, sig: ObservationSignalCreate) -> bool:
        return sig.signal_type in cls.EYE_CLOSURE_SIGNALS

    @classmethod
    def is_eye_closure_break(cls, sig: ObservationSignalCreate) -> bool:
        if cls.is_eye_closure_target(sig):
            return False
        if cls._is_hard_break_signal(sig):
            return True
        if sig.signal_type == SignalType.FACE_PRESENT.value:
            meta = sig.signal_metadata or {}
            return meta.get("eyes_closed") is False
        if sig.signal_type in {
            SignalType.HEAD_FORWARD.value,
            SignalType.HEAD_AWAY.value,
            SignalType.HEAD_DOWN.value,
            SignalType.HEAD_DIRECTION_CHANGED.value,
        }:
            return False
        return sig.signal_type in OPTICAL_LEARNER_SIGNAL_TYPES

    @staticmethod
    def is_healthy_absence_recovery(sig: ObservationSignalCreate) -> bool:
        meta = sig.signal_metadata or {}
        if meta.get("face_stable") is False:
            return False
        return sig.signal_type in {
            SignalType.FACE_PRESENT.value,
            SignalType.HEAD_FORWARD.value,
            SignalType.GAZE_FORWARD.value,
            SignalType.GAZE_TOWARD_SCREEN.value,
        } and not AnomalyAggregator._is_hard_break_signal(sig)

    @staticmethod
    def is_healthy_head_away_recovery(sig: ObservationSignalCreate) -> bool:
        if AnomalyAggregator._is_hard_break_signal(sig):
            return False
        meta = sig.signal_metadata or {}
        if meta.get("face_stable") is False:
            return False
        head_dir = str(meta.get("head_direction") or "").strip().lower()
        if head_dir in HEAD_AWAY_DIRECTIONS or head_dir == "down":
            return False
        if sig.signal_type == SignalType.HEAD_DIRECTION_CHANGED.value:
            return (sig.signal_value or "").strip().lower() == "forward"
        return sig.signal_type in {
            SignalType.HEAD_FORWARD.value,
            SignalType.GAZE_FORWARD.value,
            SignalType.GAZE_TOWARD_SCREEN.value,
            SignalType.FACE_PRESENT.value,
        }

    @staticmethod
    def is_healthy_head_down_recovery(sig: ObservationSignalCreate) -> bool:
        return AnomalyAggregator.is_healthy_head_away_recovery(sig)

    @staticmethod
    def is_healthy_eye_recovery(sig: ObservationSignalCreate) -> bool:
        if AnomalyAggregator._is_hard_break_signal(sig):
            return False
        meta = sig.signal_metadata or {}
        if meta.get("eyes_closed") is True or meta.get("face_stable") is False:
            return False
        return sig.signal_type in {
            SignalType.FACE_PRESENT.value,
            SignalType.HEAD_FORWARD.value,
            SignalType.GAZE_FORWARD.value,
            SignalType.GAZE_TOWARD_SCREEN.value,
        }

    @staticmethod
    def is_healthy_multi_face_recovery(sig: ObservationSignalCreate) -> bool:
        if AnomalyAggregator._is_hard_break_signal(sig):
            return False
        meta = sig.signal_metadata or {}
        if meta.get("face_stable") is False:
            return False
        return sig.signal_type in {
            SignalType.FACE_PRESENT.value,
            SignalType.HEAD_FORWARD.value,
            SignalType.GAZE_FORWARD.value,
            SignalType.GAZE_TOWARD_SCREEN.value,
        }

    def _ensure_signals_evaluated(self, signals: list[ObservationSignalCreate]) -> None:
        """Evaluate eligibility flags when called directly without MonitoringService."""
        now_utc = datetime.now(UTC)
        for sig in signals:
            meta = sig.signal_metadata or {}
            if "persistence_eligible" not in meta:
                evaluate_signal_eligibility(
                    sig,
                    settings=self._settings,
                    received_at=now_utc,
                )

    def _segment_channel_intervals(
        self,
        *,
        ordered_signals: list[ObservationSignalCreate],
        target_predicate: Callable[[ObservationSignalCreate], bool],
        break_predicate: Callable[[ObservationSignalCreate], bool] | None = None,
        max_step: float,
        credit_cap: float,
        bridge_seconds: float,
        allow_bridge: bool = True,
        min_micro_duration: float = 0.0,
    ) -> dict[str, Any]:
        """Partition deterministic signal stream for one channel `c`.

        Implements:
        - hard breaks on ineligible/LOW_VISIBILITY/inactive/unusable/gap>max_step
        - soft breaks bridged ONLY if strictly < bridge_seconds (never credited!)
        - step credit capped at credit_cap
        """
        chains: list[dict[str, Any]] = []
        observed_intervals: list[tuple[datetime, datetime, bool]] = []
        credit_cap_trimmed = 0.0
        missing_gap_seconds = 0.0
        bridge_gap_seconds = 0.0
        low_visibility_excluded_seconds = 0.0

        current_chain: dict[str, Any] | None = None
        pending_soft_break = False

        # Track overall USABLE optical timeline for channel denominator observed_sec
        last_usable_ts: datetime | None = None
        last_usable_is_target = False

        def _close_chain() -> None:
            nonlocal current_chain, pending_soft_break
            if current_chain is not None:
                chains.append(current_chain)
                current_chain = None
                pending_soft_break = False

        for idx, sig in enumerate(ordered_signals):
            sig_ts = _as_utc(sig.timestamp)
            obs_id = self._obs_id_of(sig, idx)
            meta = sig.signal_metadata or {}

            # From here check hard break first; non-hard hardware/browser events
            # (e.g. CAMERA_STREAM_STARTED, TAB_SWITCH) do not act as optical breaks.
            is_hard = self._is_hard_break_signal(sig)
            if is_hard:
                if last_usable_ts is not None and (
                    meta.get("image_quality_state") == "LOW_VISIBILITY"
                    or sig.signal_type == SignalType.LOW_VISIBILITY.value
                ):
                    gap = max(0.0, (sig_ts - last_usable_ts).total_seconds())
                    if gap <= max_step:
                        low_visibility_excluded_seconds += gap
                _close_chain()
                last_usable_ts = None
                last_usable_is_target = False
                continue

            if sig.signal_type not in OPTICAL_LEARNER_SIGNAL_TYPES:
                continue

            # From here signal is optical, consistent, usable, persistence_eligible
            is_target = target_predicate(sig)

            # Denominator observed_seconds(c) accounting & missing-gap tracking
            if last_usable_ts is not None:
                dt_obs = max(0.0, (sig_ts - last_usable_ts).total_seconds())
                if dt_obs > max_step:
                    missing_gap_seconds += dt_obs
                elif (
                    is_target
                    and not last_usable_is_target
                    and not (
                        pending_soft_break and allow_bridge and dt_obs < bridge_seconds
                    )
                ):
                    observed_intervals.append((last_usable_ts, sig_ts, False))

            if is_target:
                if current_chain is None:
                    current_chain = {
                        "start": sig_ts,
                        "end": sig_ts,
                        "duration": 0.0,
                        "samples": [(sig_ts, obs_id, 0.0, sig.confidence)],
                        "source_ids": [obs_id],
                    }
                    pending_soft_break = False
                else:
                    last_t_ts: datetime = current_chain["end"]
                    dt = max(0.0, (sig_ts - last_t_ts).total_seconds())
                    if dt > max_step:
                        missing_gap_seconds += dt
                        _close_chain()
                        current_chain = {
                            "start": sig_ts,
                            "end": sig_ts,
                            "duration": 0.0,
                            "samples": [(sig_ts, obs_id, 0.0, sig.confidence)],
                            "source_ids": [obs_id],
                        }
                        pending_soft_break = False
                    elif pending_soft_break:
                        if allow_bridge and dt < bridge_seconds:
                            # Soft break bridged! 0s added to numerator OR denominator.
                            bridge_gap_seconds += dt
                            current_chain["end"] = sig_ts
                            current_chain["samples"].append(
                                (
                                    sig_ts,
                                    obs_id,
                                    current_chain["duration"],
                                    sig.confidence,
                                )
                            )
                            if obs_id not in current_chain["source_ids"]:
                                current_chain["source_ids"].append(obs_id)
                            pending_soft_break = False
                        else:
                            _close_chain()
                            current_chain = {
                                "start": sig_ts,
                                "end": sig_ts,
                                "duration": 0.0,
                                "samples": [(sig_ts, obs_id, 0.0, sig.confidence)],
                                "source_ids": [obs_id],
                            }
                            pending_soft_break = False
                    else:
                        if dt > credit_cap:
                            credit_cap_trimmed += dt - credit_cap
                        credited = min(dt, credit_cap)
                        current_chain["duration"] += credited
                        current_chain["end"] = sig_ts
                        current_chain["samples"].append(
                            (sig_ts, obs_id, current_chain["duration"], sig.confidence)
                        )
                        if obs_id not in current_chain["source_ids"]:
                            current_chain["source_ids"].append(obs_id)

                # Numerator & denominator observed interval (exclude bridged gap)
                if (
                    last_usable_ts is not None
                    and last_usable_is_target
                    and 0.0 <= (sig_ts - last_usable_ts).total_seconds() <= max_step
                ):
                    observed_intervals.append((last_usable_ts, sig_ts, True))

            else:
                # Orthogonal signals on another axis are NOT breaks for this channel
                is_break = break_predicate(sig) if break_predicate is not None else True
                if not is_break:
                    if current_chain is None:
                        if last_usable_ts is not None:
                            dt_usable = max(
                                0.0, (sig_ts - last_usable_ts).total_seconds()
                            )
                            if dt_usable <= max_step:
                                observed_intervals.append(
                                    (last_usable_ts, sig_ts, False)
                                )
                        last_usable_ts = sig_ts
                        last_usable_is_target = False
                    continue

                # Non-target break optical signal -> soft break for this channel
                if last_usable_ts is not None:
                    dt_usable = max(0.0, (sig_ts - last_usable_ts).total_seconds())
                    if dt_usable <= max_step:
                        observed_intervals.append((last_usable_ts, sig_ts, False))
                if current_chain is not None:
                    dt_from_target = max(
                        0.0, (sig_ts - current_chain["end"]).total_seconds()
                    )
                    if not allow_bridge or dt_from_target >= bridge_seconds:
                        _close_chain()
                    else:
                        pending_soft_break = True

            last_usable_ts = sig_ts
            last_usable_is_target = is_target

        _close_chain()

        return {
            "chains": chains,
            "observed_intervals": observed_intervals,
            "credit_cap_trimmed_seconds": round(credit_cap_trimmed, 3),
            "missing_gap_seconds": round(missing_gap_seconds, 3),
            "bridge_gap_seconds": round(bridge_gap_seconds, 3),
            "low_visibility_excluded_seconds": round(
                low_visibility_excluded_seconds, 3
            ),
            "micro_episodes": [
                c for c in chains if c["duration"] >= min_micro_duration
            ],
        }

    def _evaluate_channel_short_and_medium(
        self,
        *,
        channel: Literal["abs", "away", "hdown", "eye"],
        anomaly_signal_type: str,
        canonical_event_type: str,
        sub_category: str,
        ordered_signals: list[ObservationSignalCreate],
        target_predicate: Callable[[ObservationSignalCreate], bool],
        break_predicate: Callable[[ObservationSignalCreate], bool] | None = None,
        threshold_seconds: float,
        max_step: float,
        credit_cap: float,
        bridge_seconds: float,
        session_id: uuid.UUID | None,
        watermark: datetime | None,
        schema_ver: str,
        model_ver: str,
        existing_temporal_anomalies: Sequence[ObservationSignal] | None,
        confidence_val: float,
        summary_builder: Callable[[datetime, datetime, float], str],
        signal_value_prefix: str,
    ) -> list[ObservationSignalCreate]:
        emitted: list[ObservationSignalCreate] = []
        seg = self._segment_channel_intervals(
            ordered_signals=ordered_signals,
            target_predicate=target_predicate,
            break_predicate=break_predicate,
            max_step=max_step,
            credit_cap=credit_cap,
            bridge_seconds=bridge_seconds,
            allow_bridge=True,
            min_micro_duration=1.0,
        )
        chains = seg["chains"]
        self.last_channel_diagnostics[channel] = {
            "credit_cap_trimmed_seconds": seg["credit_cap_trimmed_seconds"],
            "missing_gap_seconds": seg["missing_gap_seconds"],
            "bridge_gap_seconds": seg["bridge_gap_seconds"],
            "low_visibility_excluded_seconds": seg["low_visibility_excluded_seconds"],
        }

        existing_short = self._parse_existing_episode_windows(
            existing_temporal_anomalies,
            anomaly_signal_type,
            channel=channel,
            window_tier="short",
        )

        for chain in chains:
            chain_start: datetime = chain["start"]
            chain_end: datetime = chain["end"]
            total_dur: float = chain["duration"]
            if total_dur < threshold_seconds:
                continue

            # Overlap check against existing episodes in the same (channel, short)
            matched_existing = None
            for win in existing_short:
                if chain_start <= win["trig_ts"] and win["ep_start"] <= chain_end:
                    matched_existing = win
                    break

            if matched_existing is not None:
                # Keep original ID when OPEN episode receives earlier late event
                # and emit in-place metadata update without creating a second anomaly.
                if (
                    matched_existing["episode_state"] == "OPEN"
                    and matched_existing["row_id"] is not None
                    and chain_start < matched_existing["ep_start"]
                ):
                    existing_src = list(
                        matched_existing["meta"].get("source_observation_ids") or []
                    )
                    merged_src = list(
                        dict.fromkeys(existing_src + chain["source_ids"])
                    )[-25:]
                    updated_meta = dict(matched_existing["meta"])
                    updated_meta["observed_earliest_ts"] = chain_start.isoformat()
                    updated_meta["source_observation_ids"] = merged_src
                    updated_meta["duration_seconds"] = round(total_dur, 2)
                    self.last_open_episode_updates.append(
                        (matched_existing["row_id"], updated_meta)
                    )
                continue

            trigger_ts = chain_end
            trigger_dur = total_dur
            source_ids: list[str] = []
            for ts_item, oid_item, acc_dur, _ in chain["samples"]:
                if oid_item not in source_ids:
                    source_ids.append(oid_item)
                if acc_dur >= threshold_seconds:
                    trigger_ts = ts_item
                    trigger_dur = acc_dur
                    break

            ep_start_ms = int(chain_start.timestamp() * 1000)
            det_id = _build_anomaly_event_id(
                tier="s",
                channel=channel,
                session_id=session_id,
                start_ms=ep_start_ms,
            )
            ep_state = (
                "FINALIZABLE"
                if (watermark is not None and trigger_ts < _as_utc(watermark))
                else "OPEN"
            )
            emitted.append(
                ObservationSignalCreate(
                    signal_type=anomaly_signal_type,
                    signal_value=f"{signal_value_prefix}_{round(trigger_dur, 1)}s",
                    confidence=confidence_val,
                    timestamp=trigger_ts,
                    captured_at=trigger_ts,
                    source="anomaly_aggregator",
                    client_event_id=det_id,
                    observation_id=det_id,
                    schema_version=schema_ver,
                    model_version=model_ver,
                    signal_metadata={
                        "window_tier": "short",
                        "channel": channel,
                        "sub_category": sub_category,
                        "duration_seconds": round(trigger_dur, 2),
                        "canonical_event_type": canonical_event_type,
                        "evidence_summary": summary_builder(
                            chain_start, trigger_ts, trigger_dur
                        ),
                        "source_observation_ids": source_ids[-25:],
                        "episode_started_at": chain_start.isoformat(),
                        "observed_earliest_ts": chain_start.isoformat(),
                        "episode_state": ep_state,
                        "is_provisional": ep_state == "OPEN",
                        "threshold_status": "experimental_configurable",
                        "threshold_seconds_used": round(threshold_seconds, 2),
                        "confidence_basis": "temporal_rule_ratio",
                        "confidence_is_calibrated": False,
                        "schema_version": schema_ver,
                        "model_version": model_ver,
                    },
                )
            )
            existing_short.append(
                {
                    "row_id": None,
                    "ep_start": chain_start,
                    "trig_ts": trigger_ts,
                    "event_id": det_id,
                    "episode_state": ep_state,
                    "meta": {},
                }
            )

        # Evaluate per-channel Medium Window (W_med=60s) backed by DB anomaly history
        emitted.extend(
            self._evaluate_medium_window_for_channel(
                channel=channel,
                anomaly_signal_type=anomaly_signal_type,
                canonical_event_type=canonical_event_type,
                sub_category=sub_category,
                seg=seg,
                credit_cap=credit_cap,
                session_id=session_id,
                watermark=watermark,
                schema_ver=schema_ver,
                model_ver=model_ver,
                existing_temporal_anomalies=existing_temporal_anomalies,
            )
        )
        return emitted

    def _evaluate_medium_window_for_channel(
        self,
        *,
        channel: Literal["abs", "away", "hdown", "eye", "mface"],
        anomaly_signal_type: str,
        canonical_event_type: str,
        sub_category: str,
        seg: dict[str, Any],
        credit_cap: float,
        session_id: uuid.UUID | None,
        watermark: datetime | None,
        schema_ver: str,
        model_ver: str,
        existing_temporal_anomalies: Sequence[ObservationSignal] | None,
    ) -> list[ObservationSignalCreate]:
        w_med = max(10.0, float(self._settings.MONITORING_MEDIUM_WINDOW_SECONDS))
        e_med = max(1, int(self._settings.MONITORING_MEDIUM_WINDOW_MIN_EPISODES))
        r_med = max(0.05, float(self._settings.MONITORING_MEDIUM_WINDOW_MIN_RATIO))
        c_med = max(
            1.0, float(self._settings.MONITORING_MEDIUM_WINDOW_COOLDOWN_SECONDS)
        )
        d_med_min = 30.0

        intervals: list[tuple[datetime, datetime, bool]] = seg["observed_intervals"]
        micro_episodes: list[dict[str, Any]] = seg["micro_episodes"]
        if not intervals or not micro_episodes:
            return []

        win_end = max(end for _, end, _ in intervals)
        win_start = win_end - timedelta(seconds=w_med)

        existing_medium = self._parse_existing_episode_windows(
            existing_temporal_anomalies,
            anomaly_signal_type,
            channel=channel,
            window_tier="medium",
        )
        last_med_trig: datetime | None = None
        if existing_medium:
            last_med_trig = max(w["trig_ts"] for w in existing_medium)
            if (win_end - last_med_trig).total_seconds() < c_med:
                return []

        observed_sec = 0.0
        target_sec = 0.0
        for s_ts, e_ts, is_tgt in intervals:
            if e_ts <= win_start or s_ts >= win_end:
                continue
            cs = max(s_ts, win_start)
            ce = min(e_ts, win_end)
            dur = min(max(0.0, (ce - cs).total_seconds()), credit_cap)
            observed_sec += dur
            if is_tgt:
                target_sec += dur

        if observed_sec < d_med_min:
            return []

        new_eps = [
            ep
            for ep in micro_episodes
            if ep["end"] >= win_start
            and ep["start"] <= win_end
            and (last_med_trig is None or ep["end"] > last_med_trig)
        ]
        if not new_eps:
            return []

        ratio = target_sec / observed_sec if observed_sec > 0 else 0.0
        if len(new_eps) < e_med and ratio < r_med:
            return []

        win_start_ms = int(win_start.timestamp() * 1000)
        det_id = _build_anomaly_event_id(
            tier="m",
            channel=channel,
            session_id=session_id,
            start_ms=win_start_ms,
        )
        if any(w["event_id"] == det_id for w in existing_medium):
            return []

        src_ids: list[str] = []
        for ep in new_eps:
            for oid in ep["source_ids"]:
                if oid not in src_ids:
                    src_ids.append(oid)

        ep_state = (
            "FINALIZABLE"
            if (watermark is not None and win_end < _as_utc(watermark))
            else "OPEN"
        )
        summary = (
            f"Chu kỳ trung bình {int(w_med)}s kênh {channel}: "
            f"{len(new_eps)} đợt >=1s, tỉ lệ {round(ratio * 100, 1)}% "
            f"({round(target_sec, 1)}s / {round(observed_sec, 1)}s quan sát hợp lệ; "
            f"chỉ mang tính tham khảo quan sát)."
        )
        return [
            ObservationSignalCreate(
                signal_type=anomaly_signal_type,
                signal_value=(
                    f"medium_window_{channel}_{len(new_eps)}ep_{round(ratio * 100)}pct"
                ),
                confidence=0.8,
                timestamp=win_end,
                captured_at=win_end,
                source="anomaly_aggregator",
                client_event_id=det_id,
                observation_id=det_id,
                schema_version=schema_ver,
                model_version=model_ver,
                signal_metadata={
                    "window_tier": "medium",
                    "channel": channel,
                    "sub_category": sub_category,
                    "episode_count_in_window": len(new_eps),
                    "target_seconds": round(target_sec, 2),
                    "observed_seconds": round(observed_sec, 2),
                    "window_ratio": round(ratio, 4),
                    "canonical_event_type": canonical_event_type,
                    "evidence_summary": summary,
                    "source_observation_ids": src_ids[-25:],
                    "episode_started_at": win_start.isoformat(),
                    "observed_earliest_ts": win_start.isoformat(),
                    "episode_state": ep_state,
                    "is_provisional": ep_state == "OPEN",
                    "threshold_status": "experimental_configurable",
                    "confidence_basis": "temporal_rule_ratio",
                    "confidence_is_calibrated": False,
                    "schema_version": schema_ver,
                    "model_version": model_ver,
                },
            )
        ]

    def _evaluate_multi_face_persistence(
        self,
        *,
        ordered_signals: list[ObservationSignalCreate],
        session_id: uuid.UUID | None,
        watermark: datetime | None,
        schema_ver: str,
        model_ver: str,
        existing_temporal_anomalies: Sequence[ObservationSignal] | None,
    ) -> list[ObservationSignalCreate]:
        """Server-side persistent evaluation of MULTIPLE_FACES (ignores client)."""
        n_mf = max(1, int(self._settings.MONITORING_MULTI_FACE_MIN_OBSERVATIONS))
        t_mf = max(
            0.0, float(self._settings.MONITORING_MULTI_FACE_MIN_DURATION_SECONDS)
        )
        max_step_mf = max(
            0.5, float(self._settings.MONITORING_MULTI_FACE_MAX_STEP_SECONDS)
        )
        min_spacing = 0.4
        conf_thresh = float(self._settings.MONITORING_CONFIDENCE_THRESHOLD)

        def _is_eligible_mf(sig: ObservationSignalCreate) -> bool:
            if sig.signal_type not in self.MULTI_FACE_SIGNALS:
                return False
            basis = get_signal_confidence_basis(sig)
            if basis not in HEURISTIC_CONFIDENCE_BASES and sig.confidence < conf_thresh:
                return False
            return sig.confidence >= conf_thresh

        seg = self._segment_channel_intervals(
            ordered_signals=ordered_signals,
            target_predicate=_is_eligible_mf,
            max_step=max_step_mf,
            credit_cap=max_step_mf,
            bridge_seconds=0.0,
            allow_bridge=False,  # multi_face never bridges!
            min_micro_duration=1.0,
        )
        self.last_channel_diagnostics["mface"] = {
            "credit_cap_trimmed_seconds": seg["credit_cap_trimmed_seconds"],
            "missing_gap_seconds": seg["missing_gap_seconds"],
            "bridge_gap_seconds": 0.0,
            "low_visibility_excluded_seconds": seg["low_visibility_excluded_seconds"],
        }

        existing_mf = self._parse_existing_episode_windows(
            existing_temporal_anomalies,
            SignalType.ANOMALY_MULTIPLE_PERSONS.value,
            channel="mface",
            window_tier="short",
        )
        emitted: list[ObservationSignalCreate] = []

        for chain in seg["chains"]:
            samples = chain["samples"]  # (ts, obs_id, acc_dur, conf)
            accepted: list[datetime] = []
            trigger_ts: datetime | None = None
            trigger_dur = 0.0
            max_conf = 0.0
            src_ids: list[str] = []

            for ts_item, oid_item, acc_dur, conf_item in samples:
                max_conf = max(max_conf, conf_item)
                if oid_item not in src_ids:
                    src_ids.append(oid_item)
                if (
                    not accepted
                    or (ts_item - accepted[-1]).total_seconds() >= min_spacing
                ):
                    accepted.append(ts_item)
                if trigger_ts is None and len(accepted) >= n_mf and acc_dur >= t_mf:
                    trigger_ts = ts_item
                    trigger_dur = acc_dur
                    break

            if trigger_ts is None:
                continue

            chain_start: datetime = chain["start"]
            chain_end: datetime = chain["end"]
            matched = next(
                (
                    w
                    for w in existing_mf
                    if chain_start <= w["trig_ts"] and w["ep_start"] <= chain_end
                ),
                None,
            )
            if matched is not None:
                if (
                    matched["episode_state"] == "OPEN"
                    and matched["row_id"] is not None
                    and chain_start < matched["ep_start"]
                ):
                    merged_src = list(
                        dict.fromkeys(
                            list(matched["meta"].get("source_observation_ids") or [])
                            + src_ids
                        )
                    )[-25:]
                    updated_meta = dict(matched["meta"])
                    updated_meta["observed_earliest_ts"] = chain_start.isoformat()
                    updated_meta["source_observation_ids"] = merged_src
                    self.last_open_episode_updates.append(
                        (matched["row_id"], updated_meta)
                    )
                continue

            ep_start_ms = int(chain_start.timestamp() * 1000)
            det_id = _build_anomaly_event_id(
                tier="s",
                channel="mface",
                session_id=session_id,
                start_ms=ep_start_ms,
            )
            ep_state = (
                "FINALIZABLE"
                if (watermark is not None and trigger_ts < _as_utc(watermark))
                else "OPEN"
            )
            summary = (
                f"Phát hiện nhiều khuôn mặt liên tục trong {round(trigger_dur, 1)}s "
                f"({len(accepted)} mẫu hợp lệ cách nhau >= {min_spacing}s)."
            )
            emitted.append(
                ObservationSignalCreate(
                    signal_type=SignalType.ANOMALY_MULTIPLE_PERSONS.value,
                    signal_value=(
                        f"multiple_faces_persisted_{len(accepted)}obs_"
                        f"{round(trigger_dur, 1)}s"
                    ),
                    confidence=max_conf,
                    timestamp=trigger_ts,
                    captured_at=trigger_ts,
                    source="anomaly_aggregator",
                    client_event_id=det_id,
                    observation_id=det_id,
                    schema_version=schema_ver,
                    model_version=model_ver,
                    signal_metadata={
                        "window_tier": "short",
                        "channel": "mface",
                        "sub_category": "multi_face",
                        "instances": len(accepted),
                        "duration_seconds": round(trigger_dur, 2),
                        "canonical_event_type": (
                            MonitoringEventType.MULTIPLE_PERSON_SIGNAL.value
                        ),
                        "evidence_summary": summary,
                        "source_observation_ids": src_ids[-25:],
                        "episode_started_at": chain_start.isoformat(),
                        "observed_earliest_ts": chain_start.isoformat(),
                        "episode_state": ep_state,
                        "is_provisional": ep_state == "OPEN",
                        "threshold_status": "experimental_configurable",
                        "confidence_basis": "temporal_rule_ratio",
                        "confidence_is_calibrated": False,
                        "schema_version": schema_ver,
                        "model_version": model_ver,
                    },
                )
            )
            existing_mf.append(
                {
                    "row_id": None,
                    "ep_start": chain_start,
                    "trig_ts": trigger_ts,
                    "event_id": det_id,
                    "episode_state": ep_state,
                    "meta": {},
                }
            )

        return emitted

    def evaluate_batch(
        self,
        recent_signals: list[ObservationSignalCreate],
        *,
        face_absence_threshold: float | None = None,
        off_screen_threshold: float | None = None,
        head_down_threshold: float | None = None,
        eye_closure_threshold: float | None = None,
        max_gap_seconds: float | None = None,
        new_batch_only_signals: list[ObservationSignalCreate] | None = None,
        existing_temporal_anomalies: Sequence[ObservationSignal] | None = None,
        session_id: uuid.UUID | None = None,
        finalization_watermark: datetime | None = None,
    ) -> list[ObservationSignalCreate]:
        """Examine ordered signal sequence across batches and synthesize anomalies."""
        self.last_open_episode_updates = []
        self.last_channel_diagnostics = {}
        anomalies: list[ObservationSignalCreate] = []
        if not recent_signals:
            return anomalies

        self._ensure_signals_evaluated(recent_signals)
        if new_batch_only_signals is not None:
            self._ensure_signals_evaluated(new_batch_only_signals)

        # Deduplicate signals by client_event_id if retries appear in input
        dedup_map: dict[str, ObservationSignalCreate] = {}
        passthrough: list[ObservationSignalCreate] = []
        for _idx, sig in enumerate(recent_signals):
            cid = sig.client_event_id
            if cid:
                dedup_map[cid] = sig
            else:
                passthrough.append(sig)
        unique_signals = list(dedup_map.values()) + passthrough

        # Filter to signals with valid timeline/audit timestamps & consistent metadata,
        # sorted deterministically even when timestamps are identical.
        sorted_signals = sorted(
            [
                s
                for s in unique_signals
                if (s.signal_metadata or {}).get("persistence_exclusion_reason")
                not in {
                    "future_timestamp_skew",
                    "stale_timestamp",
                    "legacy_insufficient_metadata",
                    "inconsistent_camera_metadata",
                    "pre_config_change_no_snapshot",
                    "beyond_finalization_watermark",
                }
            ],
            key=lambda s: (
                _as_utc(s.timestamp),
                1 if self._is_hard_break_signal(s) else 0,
                s.signal_type,
                str(s.client_event_id or s.observation_id or ""),
            ),
        )
        if not sorted_signals:
            return anomalies

        abs_threshold = (
            face_absence_threshold
            if face_absence_threshold is not None
            else self._settings.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS
        )
        att_threshold = (
            off_screen_threshold
            if off_screen_threshold is not None
            else self._settings.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS
        )
        hdown_threshold = (
            head_down_threshold
            if head_down_threshold is not None
            else self._settings.MONITORING_HEAD_DOWN_THRESHOLD_SECONDS
        )
        eye_threshold = (
            eye_closure_threshold
            if eye_closure_threshold is not None
            else self._settings.MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS
        )

        max_step = (
            max_gap_seconds
            if max_gap_seconds is not None
            else compute_max_step_target(self._settings)
        )
        credit_cap = compute_credit_cap_target(self._settings, max_step)
        bridge_sec = max(0.0, float(self._settings.MONITORING_FLICKER_BRIDGE_SECONDS))

        last_sig = sorted_signals[-1]
        last_meta = last_sig.signal_metadata or {}
        schema_ver = str(
            last_sig.schema_version
            or last_meta.get("schema_version")
            or self._settings.MONITORING_DEFAULT_SCHEMA_VERSION
        )
        model_ver = str(
            last_sig.model_version
            or last_meta.get("model_version")
            or self._settings.MONITORING_DEFAULT_MODEL_VERSION
        )

        # 1. Sustained Face Absence (channel='abs')
        anomalies.extend(
            self._evaluate_channel_short_and_medium(
                channel="abs",
                anomaly_signal_type=SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
                canonical_event_type=MonitoringEventType.PROLONGED_ABSENCE_SIGNAL.value,
                sub_category="absence",
                ordered_signals=sorted_signals,
                target_predicate=self.is_absence_target,
                break_predicate=self.is_absence_break,
                threshold_seconds=abs_threshold,
                max_step=max_step,
                credit_cap=credit_cap,
                bridge_seconds=bridge_sec,
                session_id=session_id,
                watermark=finalization_watermark,
                schema_ver=schema_ver,
                model_ver=model_ver,
                existing_temporal_anomalies=existing_temporal_anomalies,
                confidence_val=0.9,
                summary_builder=lambda s, e, d: (
                    f"Không phát hiện khuôn mặt liên tục trong {round(d, 1)}s "
                    f"(từ {s.isoformat()} đến {e.isoformat()})."
                ),
                signal_value_prefix="face_absent_duration",
            )
        )

        # 2. Persistent Multiple Faces across valid history (channel='mface')
        anomalies.extend(
            self._evaluate_multi_face_persistence(
                ordered_signals=sorted_signals,
                session_id=session_id,
                watermark=finalization_watermark,
                schema_ver=schema_ver,
                model_ver=model_ver,
                existing_temporal_anomalies=existing_temporal_anomalies,
            )
        )

        # 3. Hardware Camera Dropout / Stream Interruption / Heuristic Lens Occlusion
        # Note: LOW_VISIBILITY and intentional CAMERA_DISABLED do NOT emit dropouts.
        candidate_instant_signals = (
            sorted(new_batch_only_signals, key=lambda s: _as_utc(s.timestamp))
            if new_batch_only_signals is not None
            else sorted_signals
        )
        for idx, sig in enumerate(candidate_instant_signals):
            meta = sig.signal_metadata or {}
            if meta.get("persistence_exclusion_reason") in {
                "future_timestamp_skew",
                "stale_timestamp",
                "inconsistent_camera_metadata",
            }:
                continue
            sig_ts = _as_utc(sig.timestamp)
            obs_id = self._obs_id_of(sig, idx)
            det_cam_id = f"evt-camdrop-{obs_id}"[:64]
            det_int_id = f"evt-streamint-{obs_id}"[:64]
            if sig.signal_type in self.CAMERA_LOSS_SIGNALS:
                is_occl = sig.signal_type == SignalType.CAMERA_OCCLUDED.value
                cam_summary = (
                    "Nghi ngờ che ống kính camera dựa trên heuristic suy giảm kết cấu "
                    "phẳng đồng nhất (chỉ mang tính tham khảo quan sát)."
                    if is_occl
                    else (
                        f"Cảnh báo chất lượng/trạng thái camera: "
                        f"{sig.signal_type} ({sig.signal_value or 'unavailable'})."
                    )
                )
                anomalies.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.ANOMALY_CAMERA_DROPOUT.value,
                        signal_value=(
                            "suspected_lens_occlusion_heuristic"
                            if is_occl
                            else f"camera_unavailable_{sig.signal_value or 'lost'}"
                        ),
                        confidence=sig.confidence,
                        timestamp=sig_ts,
                        captured_at=sig_ts,
                        source="anomaly_aggregator",
                        client_event_id=det_cam_id,
                        observation_id=det_cam_id,
                        schema_version=schema_ver,
                        model_version=model_ver,
                        signal_metadata={
                            "camera_state": sig.signal_value or "unavailable",
                            "canonical_event_type": (
                                MonitoringEventType.CAMERA_QUALITY_WARNING.value
                            ),
                            "evidence_summary": cam_summary,
                            "source_observation_ids": [obs_id],
                            "is_heuristic_only": is_occl,
                            "confidence_basis": (
                                "landmark_geometry_proxy"
                                if is_occl
                                else "hardware_state"
                            ),
                            "threshold_status": "experimental_configurable",
                            "schema_version": schema_ver,
                            "model_version": model_ver,
                        },
                    )
                )
            elif sig.signal_type in self.CAMERA_INTERRUPTED_SIGNALS:
                int_summary = (
                    "Luồng video từ camera bị gián đoạn bất ngờ trong phiên quan sát."
                )
                anomalies.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.ANOMALY_STREAM_INTERRUPTED.value,
                        signal_value=CameraState.CAMERA_STREAM_INTERRUPTED.value,
                        confidence=sig.confidence,
                        timestamp=sig_ts,
                        captured_at=sig_ts,
                        source="anomaly_aggregator",
                        client_event_id=det_int_id,
                        observation_id=det_int_id,
                        schema_version=schema_ver,
                        model_version=model_ver,
                        signal_metadata={
                            "camera_state": CameraState.CAMERA_STREAM_INTERRUPTED.value,
                            "canonical_event_type": (
                                MonitoringEventType.CAMERA_QUALITY_WARNING.value
                            ),
                            "evidence_summary": int_summary,
                            "source_observation_ids": [obs_id],
                            "confidence_basis": "hardware_state",
                            "threshold_status": "experimental_configurable",
                            "schema_version": schema_ver,
                            "model_version": model_ver,
                        },
                    )
                )
            elif sig.signal_type == SignalType.CAMERA_STATE_CHANGED.value:
                val = (sig.signal_value or "").lower()
                if val in (
                    CameraState.CAMERA_UNAVAILABLE.value,
                    CameraState.CAMERA_ERROR.value,
                    CameraState.CAMERA_PERMISSION_DENIED.value,
                ):
                    cam_summary = f"Trạng thái camera chuyển sang {val}."
                    anomalies.append(
                        ObservationSignalCreate(
                            signal_type=SignalType.ANOMALY_CAMERA_DROPOUT.value,
                            signal_value=f"camera_dropped_to_{val}",
                            confidence=1.0,
                            timestamp=sig_ts,
                            captured_at=sig_ts,
                            source="anomaly_aggregator",
                            client_event_id=det_cam_id,
                            observation_id=det_cam_id,
                            schema_version=schema_ver,
                            model_version=model_ver,
                            signal_metadata={
                                "camera_state": val,
                                "canonical_event_type": (
                                    MonitoringEventType.CAMERA_QUALITY_WARNING.value
                                ),
                                "evidence_summary": cam_summary,
                                "source_observation_ids": [obs_id],
                                "confidence_basis": "hardware_state",
                                "threshold_status": "experimental_configurable",
                                "schema_version": schema_ver,
                                "model_version": model_ver,
                            },
                        )
                    )
                elif val == CameraState.CAMERA_STREAM_INTERRUPTED.value:
                    int_summary = f"Trạng thái luồng camera bị gián đoạn ({val})."
                    anomalies.append(
                        ObservationSignalCreate(
                            signal_type=SignalType.ANOMALY_STREAM_INTERRUPTED.value,
                            signal_value=CameraState.CAMERA_STREAM_INTERRUPTED.value,
                            confidence=1.0,
                            timestamp=sig_ts,
                            captured_at=sig_ts,
                            source="anomaly_aggregator",
                            client_event_id=det_int_id,
                            observation_id=det_int_id,
                            schema_version=schema_ver,
                            model_version=model_ver,
                            signal_metadata={
                                "camera_state": val,
                                "canonical_event_type": (
                                    MonitoringEventType.CAMERA_QUALITY_WARNING.value
                                ),
                                "evidence_summary": int_summary,
                                "source_observation_ids": [obs_id],
                                "confidence_basis": "hardware_state",
                                "threshold_status": "experimental_configurable",
                                "schema_version": schema_ver,
                                "model_version": model_ver,
                            },
                        )
                    )

        # 4. Sustained Head Away / Off-Screen Gaze (channel='away', independent)
        anomalies.extend(
            self._evaluate_channel_short_and_medium(
                channel="away",
                anomaly_signal_type=SignalType.ANOMALY_REPEATED_STATE.value,
                canonical_event_type=MonitoringEventType.POSSIBLE_ATTENTION_DROP.value,
                sub_category="head_away_or_gaze",
                ordered_signals=sorted_signals,
                target_predicate=self.is_head_away_or_gaze_target,
                break_predicate=self.is_head_away_or_gaze_break,
                threshold_seconds=att_threshold,
                max_step=max_step,
                credit_cap=credit_cap,
                bridge_seconds=bridge_sec,
                session_id=session_id,
                watermark=finalization_watermark,
                schema_ver=schema_ver,
                model_ver=model_ver,
                existing_temporal_anomalies=existing_temporal_anomalies,
                confidence_val=0.8,
                summary_builder=lambda _s, _e, d: (
                    f"Tín hiệu quay đầu/hướng nhìn lệch khỏi màn hình ước lượng trong "
                    f"{round(d, 1)}s (chỉ mang tính tham khảo quan sát)."
                ),
                signal_value_prefix="off_screen_gaze_estimate",
            )
        )

        # 5. Sustained Head Down (channel='hdown', independent T_head_down=12.0s)
        anomalies.extend(
            self._evaluate_channel_short_and_medium(
                channel="hdown",
                anomaly_signal_type=SignalType.ANOMALY_REPEATED_STATE.value,
                canonical_event_type=MonitoringEventType.POSSIBLE_ATTENTION_DROP.value,
                sub_category="head_down",
                ordered_signals=sorted_signals,
                target_predicate=self.is_head_down_target,
                break_predicate=self.is_head_down_break,
                threshold_seconds=hdown_threshold,
                max_step=max_step,
                credit_cap=credit_cap,
                bridge_seconds=bridge_sec,
                session_id=session_id,
                watermark=finalization_watermark,
                schema_ver=schema_ver,
                model_ver=model_ver,
                existing_temporal_anomalies=existing_temporal_anomalies,
                confidence_val=0.75,
                summary_builder=lambda _s, _e, d: (
                    f"Tín hiệu cúi đầu xuống kéo dài khoảng {round(d, 1)}s "
                    f"(cảnh báo nhạy hơn mức mặc định; có thể đang ghi chép; "
                    f"chỉ mang tính tham khảo quan sát)."
                ),
                signal_value_prefix="head_down_estimate",
            )
        )

        # 6. Sustained Eye Closure (channel='eye', independent T_eye=3.0s)
        has_explicit_prolonged_eye = any(
            s.signal_type == SignalType.PROLONGED_EYE_CLOSURE.value
            and (s.signal_metadata or {}).get("persistence_eligible") is not False
            for s in candidate_instant_signals
        )
        if not has_explicit_prolonged_eye:
            anomalies.extend(
                self._evaluate_channel_short_and_medium(
                    channel="eye",
                    anomaly_signal_type=SignalType.PROLONGED_EYE_CLOSURE.value,
                    canonical_event_type=MonitoringEventType.POSSIBLE_ATTENTION_DROP.value,
                    sub_category="eye_closure",
                    ordered_signals=sorted_signals,
                    target_predicate=self.is_eye_closure_target,
                    break_predicate=self.is_eye_closure_break,
                    threshold_seconds=eye_threshold,
                    max_step=max_step,
                    credit_cap=credit_cap,
                    bridge_seconds=bridge_sec,
                    session_id=session_id,
                    watermark=finalization_watermark,
                    schema_ver=schema_ver,
                    model_ver=model_ver,
                    existing_temporal_anomalies=existing_temporal_anomalies,
                    confidence_val=0.85,
                    summary_builder=lambda _s, _e, d: (
                        f"Ghi nhận trạng thái nhắm mắt kéo dài khoảng {round(d, 1)}s "
                        f"(2 FPS không đo chớp mắt hay PERCLOS; "
                        f"chỉ mang tính tham khảo quan sát)."
                    ),
                    signal_value_prefix="prolonged_eye_closure",
                )
            )

        return anomalies


def find_finalizable_anomalies(
    existing_temporal_anomalies: Sequence[ObservationSignal] | None,
    *,
    finalization_watermark: datetime | None,
    session_stopped: bool = False,
) -> list[tuple[uuid.UUID, dict[str, Any]]]:
    """Identify OPEN temporal anomalies eligible to transition to FINALIZED."""
    if not existing_temporal_anomalies:
        return []
    wm_utc = (
        as_utc(finalization_watermark) if finalization_watermark is not None else None
    )
    updates: list[tuple[uuid.UUID, dict[str, Any]]] = []
    for row in existing_temporal_anomalies:
        meta = dict(row.signal_metadata or {})
        state = str(meta.get("episode_state") or "OPEN")
        if state == "FINALIZED":
            continue
        trig_ts = as_utc(row.timestamp)
        should_finalize = session_stopped or (wm_utc is not None and trig_ts < wm_utc)
        if not should_finalize:
            continue
        meta["episode_state"] = "FINALIZED"
        meta["is_provisional"] = False
        if wm_utc is not None:
            meta["finalized_at_watermark"] = wm_utc.isoformat()
        elif math.isfinite(trig_ts.timestamp()):
            meta["finalized_at_watermark"] = trig_ts.isoformat()
        updates.append((row.id, meta))
    return updates
