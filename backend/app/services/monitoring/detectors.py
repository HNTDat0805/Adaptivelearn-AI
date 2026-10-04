"""Pluggable detector implementations for Phase 9 AI Observational Monitoring.

Implements CameraStateDetector, FacePresenceDetector, GazeAttentionDetector,
BrowserFocusDetector, and AnomalyAggregator.
Strict Invariant: All outputs are observational telemetry.
Automated cheating accusations and penalties are strictly forbidden.
"""

from datetime import datetime

from backend.app.core.config import Settings, get_settings
from backend.app.models.monitoring import CameraState, SignalType
from backend.app.schemas.monitoring import ObservationSignalCreate
from backend.app.services.monitoring.base import BaseMonitoringDetector


class CameraStateDetector(BaseMonitoringDetector):
    """Processes, validates, and normalizes webcam hardware lifecycle telemetry."""

    VALID_CAMERA_STATES = {state.value for state in CameraState}

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @property
    def detector_name(self) -> str:
        return "CameraStateDetector"

    def is_supported(self, signal_type: str) -> bool:
        return signal_type == SignalType.CAMERA_STATE_CHANGED.value

    def process_signal(
        self, signal: ObservationSignalCreate
    ) -> ObservationSignalCreate | None:
        if not self.is_supported(signal.signal_type):
            return signal

        raw_state = (signal.signal_value or "").strip().lower()
        if raw_state not in self.VALID_CAMERA_STATES:
            # Fallback to camera_error for unrecognized hardware states
            signal.signal_value = CameraState.CAMERA_ERROR.value
            signal.confidence = 0.5
        else:
            signal.signal_value = raw_state

        signal.source = "camera_state_detector"
        return signal


class FacePresenceDetector(BaseMonitoringDetector):
    """Processes face detection telemetry, validates confidence, and flags
    uncertain readings.
    """

    SUPPORTED_SIGNALS = {
        SignalType.FACE_PRESENT.value,
        SignalType.FACE_ABSENT.value,
        SignalType.MULTIPLE_FACES.value,
        SignalType.FACE_DETECTION_UNCERTAIN.value,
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

        # Confidence boundary validation
        clamped_confidence = max(0.0, min(1.0, float(signal.confidence)))
        signal.confidence = clamped_confidence

        # If detection confidence is below the configured threshold, flag as uncertain
        if (
            clamped_confidence < self._settings.MONITORING_CONFIDENCE_THRESHOLD
            and signal.signal_type != SignalType.FACE_DETECTION_UNCERTAIN.value
        ):
            signal.signal_type = SignalType.FACE_DETECTION_UNCERTAIN.value
            signal.signal_value = "low_detection_confidence"

        signal.source = "face_presence_detector"
        return signal


class GazeAttentionDetector(BaseMonitoringDetector):
    """Processes approximate gaze and facial orientation telemetry.

    Ethical Contract: Normalizes directional gaze signals (e.g. forward, looking away)
    without asserting psychological distraction or cheating intent.
    """

    SUPPORTED_SIGNALS = {
        SignalType.GAZE_FORWARD.value,
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.ATTENTION_UNCERTAIN.value,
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

        if clamped_confidence < self._settings.MONITORING_CONFIDENCE_THRESHOLD:
            signal.signal_type = SignalType.ATTENTION_UNCERTAIN.value
            signal.signal_value = "uncertain_gaze_orientation"

        signal.source = "gaze_attention_detector"
        return signal


class BrowserFocusDetector(BaseMonitoringDetector):
    """Processes browser page visibility and focus state telemetry."""

    SUPPORTED_SIGNALS = {
        SignalType.WINDOW_BLUR.value,
        SignalType.WINDOW_FOCUS.value,
        SignalType.TAB_SWITCH.value,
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

        signal.confidence = 1.0  # Browser DOM events are deterministic
        signal.source = "browser_focus_detector"
        return signal


class AnomalyAggregator:
    """Analyzes telemetry streams across configurable windows to synthesize
    observational anomalies.

    Invariant Rule: Synthesizes observational anomalies for teacher review.
    Does NOT assert guilt or execute disciplinary actions.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def evaluate_batch(
        self,
        recent_signals: list[ObservationSignalCreate],
    ) -> list[ObservationSignalCreate]:
        """Examine signal sequence and synthesize anomaly signals."""
        anomalies: list[ObservationSignalCreate] = []
        if not recent_signals:
            return anomalies

        # Sort incoming signals by timestamp
        sorted_signals = sorted(recent_signals, key=lambda s: s.timestamp)

        # 1. Evaluate Sustained Face Absence
        absence_duration = 0.0
        last_absence_start: datetime | None = None

        for sig in sorted_signals:
            if sig.signal_type == SignalType.FACE_ABSENT.value:
                if last_absence_start is None:
                    last_absence_start = sig.timestamp
                else:
                    absence_duration += (
                        sig.timestamp - last_absence_start
                    ).total_seconds()
                    last_absence_start = sig.timestamp
            else:
                last_absence_start = None

        if absence_duration >= self._settings.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS:
            anomalies.append(
                ObservationSignalCreate(
                    signal_type=SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
                    signal_value=f"face_absent_duration_{round(absence_duration, 1)}s",
                    confidence=0.9,
                    timestamp=sorted_signals[-1].timestamp,
                    source="anomaly_aggregator",
                    signal_metadata={"duration_seconds": absence_duration},
                )
            )

        # 2. Evaluate Multiple Faces in frame
        multiple_faces_signals = [
            s
            for s in sorted_signals
            if s.signal_type == SignalType.MULTIPLE_FACES.value
            and s.confidence >= self._settings.MONITORING_CONFIDENCE_THRESHOLD
        ]
        if multiple_faces_signals:
            anomalies.append(
                ObservationSignalCreate(
                    signal_type=SignalType.ANOMALY_MULTIPLE_PERSONS.value,
                    signal_value=f"multiple_faces_detected_count_{len(multiple_faces_signals)}",
                    confidence=max(s.confidence for s in multiple_faces_signals),
                    timestamp=multiple_faces_signals[-1].timestamp,
                    source="anomaly_aggregator",
                    signal_metadata={"instances": len(multiple_faces_signals)},
                )
            )

        # 3. Evaluate Unexpected Camera Dropout
        for sig in sorted_signals:
            if sig.signal_type == SignalType.CAMERA_STATE_CHANGED.value:
                val = (sig.signal_value or "").lower()
                if val in (
                    CameraState.CAMERA_UNAVAILABLE.value,
                    CameraState.CAMERA_ERROR.value,
                    CameraState.CAMERA_PERMISSION_DENIED.value,
                ):
                    anomalies.append(
                        ObservationSignalCreate(
                            signal_type=SignalType.ANOMALY_CAMERA_DROPOUT.value,
                            signal_value=f"camera_dropped_to_{val}",
                            confidence=1.0,
                            timestamp=sig.timestamp,
                            source="anomaly_aggregator",
                            signal_metadata={"camera_state": val},
                        )
                    )

        return anomalies
