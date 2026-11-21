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
    SUPPORTED_SIGNALS = {
        SignalType.CAMERA_STATE_CHANGED.value,
        SignalType.CAMERA_UNAVAILABLE.value,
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

        if signal.signal_type == SignalType.CAMERA_UNAVAILABLE.value:
            raw_state = (signal.signal_value or "").strip().lower()
            signal.signal_value = (
                raw_state
                if raw_state in self.VALID_CAMERA_STATES
                else CameraState.CAMERA_UNAVAILABLE.value
            )
            signal.confidence = max(0.0, min(1.0, float(signal.confidence)))
            signal.source = "camera_state_detector"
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
        SignalType.NO_FACE_DETECTED.value,
        SignalType.MULTIPLE_FACES.value,
        SignalType.MULTIPLE_FACES_DETECTED.value,
        SignalType.FACE_DETECTION_UNCERTAIN.value,
        SignalType.LOW_DETECTION_CONFIDENCE.value,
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

        if signal.signal_type == SignalType.LOW_DETECTION_CONFIDENCE.value:
            signal.signal_value = signal.signal_value or "low_detection_confidence"
            signal.source = "face_presence_detector"
            return signal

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
    """Processes approximate head pose and uncalibrated gaze telemetry.

    Ethical Contract: Normalizes directional pose/gaze signals (e.g. forward,
    looking_left, off_screen_estimate) without asserting cheating intent or
    claiming calibrated precision eye-tracking.
    """

    SUPPORTED_SIGNALS = {
        SignalType.GAZE_FORWARD.value,
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.ATTENTION_UNCERTAIN.value,
        SignalType.HEAD_DIRECTION_CHANGED.value,
        SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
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

    ABSENCE_SIGNALS = {
        SignalType.FACE_ABSENT.value,
        SignalType.NO_FACE_DETECTED.value,
    }
    MULTI_FACE_SIGNALS = {
        SignalType.MULTIPLE_FACES.value,
        SignalType.MULTIPLE_FACES_DETECTED.value,
    }
    OFF_SCREEN_SIGNALS = {
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
    }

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

        sorted_signals = sorted(recent_signals, key=lambda s: s.timestamp)

        # 1. Evaluate Sustained Face Absence
        absence_duration = 0.0
        last_absence_start: datetime | None = None

        for sig in sorted_signals:
            if sig.signal_type in self.ABSENCE_SIGNALS:
                if last_absence_start is None:
                    last_absence_start = sig.timestamp
                else:
                    absence_duration += max(
                        0.0,
                        (sig.timestamp - last_absence_start).total_seconds(),
                    )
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
            if s.signal_type in self.MULTI_FACE_SIGNALS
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

        # 3. Evaluate Unexpected Camera Dropout / Unavailable Camera
        for sig in sorted_signals:
            if sig.signal_type == SignalType.CAMERA_UNAVAILABLE.value:
                anomalies.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.ANOMALY_CAMERA_DROPOUT.value,
                        signal_value=f"camera_unavailable_{sig.signal_value or 'lost'}",
                        confidence=sig.confidence,
                        timestamp=sig.timestamp,
                        source="anomaly_aggregator",
                        signal_metadata={
                            "camera_state": sig.signal_value or "unavailable"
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

        # 4. Evaluate Sustained Off-Screen Gaze Estimate (Observational only)
        off_screen_duration = 0.0
        last_off_screen: datetime | None = None
        for sig in sorted_signals:
            if sig.signal_type in self.OFF_SCREEN_SIGNALS:
                if last_off_screen is None:
                    last_off_screen = sig.timestamp
                else:
                    off_screen_duration += max(
                        0.0,
                        (sig.timestamp - last_off_screen).total_seconds(),
                    )
                    last_off_screen = sig.timestamp
            elif sig.signal_type == SignalType.GAZE_FORWARD.value:
                last_off_screen = None

        if (
            off_screen_duration
            >= self._settings.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS
        ):
            anomalies.append(
                ObservationSignalCreate(
                    signal_type=SignalType.ANOMALY_REPEATED_STATE.value,
                    signal_value=(
                        f"off_screen_gaze_estimate_{round(off_screen_duration, 1)}s"
                    ),
                    confidence=0.8,
                    timestamp=sorted_signals[-1].timestamp,
                    source="anomaly_aggregator",
                    signal_metadata={"duration_seconds": off_screen_duration},
                )
            )

        return anomalies
