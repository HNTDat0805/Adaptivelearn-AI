"""Unit tests for Phase 9 AI Observational Monitoring detectors."""

from datetime import UTC, datetime, timedelta

import pytest

from backend.app.core.config import Settings
from backend.app.models.monitoring import CameraState, SignalType
from backend.app.schemas.monitoring import ObservationSignalCreate
from backend.app.services.monitoring.detectors import (
    AnomalyAggregator,
    BrowserFocusDetector,
    CameraStateDetector,
    FacePresenceDetector,
    GazeAttentionDetector,
)


@pytest.fixture
def mock_settings() -> Settings:
    return Settings(
        APP_ENV="local",
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=5.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=8.0,
        MONITORING_CONFIDENCE_THRESHOLD=0.6,
    )


# ==============================================================================
# CAMERA STATE DETECTOR TESTS
# ==============================================================================


def test_camera_state_detector_valid_states(mock_settings: Settings) -> None:
    detector = CameraStateDetector(mock_settings)

    for state in (
        CameraState.CAMERA_AVAILABLE.value,
        CameraState.CAMERA_UNAVAILABLE.value,
        CameraState.CAMERA_PERMISSION_DENIED.value,
        CameraState.CAMERA_DISABLED.value,
        CameraState.CAMERA_STREAM_STARTED.value,
        CameraState.CAMERA_STREAM_STOPPED.value,
        CameraState.CAMERA_ERROR.value,
    ):
        sig = ObservationSignalCreate(
            signal_type=SignalType.CAMERA_STATE_CHANGED.value,
            signal_value=state,
            confidence=1.0,
        )
        res = detector.process_signal(sig)
        assert res is not None
        assert res.signal_value == state
        assert res.source == "camera_state_detector"


def test_camera_state_detector_invalid_fallback(mock_settings: Settings) -> None:
    detector = CameraStateDetector(mock_settings)
    sig = ObservationSignalCreate(
        signal_type=SignalType.CAMERA_STATE_CHANGED.value,
        signal_value="some_random_device_glitch",
        confidence=1.0,
    )
    res = detector.process_signal(sig)
    assert res is not None
    assert res.signal_value == CameraState.CAMERA_ERROR.value
    assert res.confidence == 0.5


# ==============================================================================
# FACE PRESENCE DETECTOR TESTS
# ==============================================================================


def test_face_presence_detector_confident(mock_settings: Settings) -> None:
    detector = FacePresenceDetector(mock_settings)
    sig = ObservationSignalCreate(
        signal_type=SignalType.FACE_PRESENT.value,
        signal_value="face_detected",
        confidence=0.95,
    )
    res = detector.process_signal(sig)
    assert res is not None
    assert res.signal_type == SignalType.FACE_PRESENT.value
    assert res.confidence == 0.95
    assert res.source == "face_presence_detector"


def test_face_presence_detector_below_confidence_flags_uncertain(
    mock_settings: Settings,
) -> None:
    detector = FacePresenceDetector(mock_settings)
    sig = ObservationSignalCreate(
        signal_type=SignalType.FACE_PRESENT.value,
        signal_value="blurry_silhouette",
        confidence=0.4,  # Below threshold 0.6
    )
    res = detector.process_signal(sig)
    assert res is not None
    assert res.signal_type == SignalType.FACE_DETECTION_UNCERTAIN.value
    assert res.signal_value == "low_detection_confidence"


def test_face_presence_detector_clamps_confidence() -> None:
    from pydantic import ValidationError as PydanticValidationError

    with pytest.raises(PydanticValidationError):
        ObservationSignalCreate(
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=1.5,
        )

    with pytest.raises(PydanticValidationError):
        ObservationSignalCreate(
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=-0.1,
        )


# ==============================================================================
# GAZE ATTENTION DETECTOR TESTS
# ==============================================================================


def test_gaze_attention_detector_normalizes_signals(
    mock_settings: Settings,
) -> None:
    detector = GazeAttentionDetector(mock_settings)
    sig = ObservationSignalCreate(
        signal_type=SignalType.ATTENTION_DIVERTED.value,
        signal_value="yaw_plus_45_deg",
        confidence=0.88,
    )
    res = detector.process_signal(sig)
    assert res is not None
    assert res.signal_type == SignalType.ATTENTION_DIVERTED.value
    assert res.signal_value == "yaw_plus_45_deg"
    assert res.source == "gaze_attention_detector"


def test_gaze_attention_detector_uncertain_on_low_confidence(
    mock_settings: Settings,
) -> None:
    detector = GazeAttentionDetector(mock_settings)
    sig = ObservationSignalCreate(
        signal_type=SignalType.GAZE_FORWARD.value,
        confidence=0.3,
    )
    res = detector.process_signal(sig)
    assert res is not None
    assert res.signal_type == SignalType.ATTENTION_UNCERTAIN.value


# ==============================================================================
# BROWSER FOCUS DETECTOR TESTS
# ==============================================================================


def test_browser_focus_detector(mock_settings: Settings) -> None:
    detector = BrowserFocusDetector(mock_settings)
    for sig_type in (
        SignalType.WINDOW_BLUR.value,
        SignalType.WINDOW_FOCUS.value,
        SignalType.TAB_SWITCH.value,
    ):
        sig = ObservationSignalCreate(
            signal_type=sig_type,
            signal_value="visibilitychange_hidden",
        )
        res = detector.process_signal(sig)
        assert res is not None
        assert res.signal_type == sig_type
        assert res.confidence == 1.0
        assert res.source == "browser_focus_detector"


# ==============================================================================
# ANOMALY AGGREGATOR TESTS
# ==============================================================================


def _usable_axes(face_state: str = "NO_FACE") -> dict[str, str]:
    return {
        "camera_device_state": "CAMERA_ACTIVE",
        "image_quality_state": "USABLE",
        "lens_occlusion_state": "NONE",
        "face_detection_state": face_state,
    }


def test_anomaly_aggregator_sustained_absence(mock_settings: Settings) -> None:
    aggregator = AnomalyAggregator(mock_settings)
    now = datetime.now(UTC)

    # Absence sequence lasting 6 seconds (threshold is 5.0s)
    signals = [
        ObservationSignalCreate(
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=0.9,
            timestamp=now - timedelta(seconds=6),
            signal_metadata=_usable_axes("NO_FACE"),
        ),
        ObservationSignalCreate(
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=0.9,
            timestamp=now - timedelta(seconds=3),
            signal_metadata=_usable_axes("NO_FACE"),
        ),
        ObservationSignalCreate(
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=0.9,
            timestamp=now,
            signal_metadata=_usable_axes("NO_FACE"),
        ),
    ]

    anomalies = aggregator.evaluate_batch(signals)
    assert len(anomalies) == 1
    assert anomalies[0].signal_type == SignalType.ANOMALY_SUSTAINED_ABSENCE.value
    assert anomalies[0].source == "anomaly_aggregator"


def test_anomaly_aggregator_multiple_faces(mock_settings: Settings) -> None:
    aggregator = AnomalyAggregator(mock_settings)
    now = datetime.now(UTC)

    # Single MULTIPLE_FACES observation alone must NOT synthesize an anomaly
    single_sig = [
        ObservationSignalCreate(
            signal_type=SignalType.MULTIPLE_FACES.value,
            confidence=0.85,
            timestamp=now - timedelta(seconds=2),
            signal_metadata=_usable_axes("MULTIPLE_FACES"),
        )
    ]
    assert aggregator.evaluate_batch(single_sig) == []

    # 2 spaced observations (>= 1.5s apart) synthesize ANOMALY_MULTIPLE_PERSONS
    signals = [
        ObservationSignalCreate(
            signal_type=SignalType.MULTIPLE_FACES.value,
            confidence=0.85,
            timestamp=now - timedelta(seconds=2),
            signal_metadata=_usable_axes("MULTIPLE_FACES"),
        ),
        ObservationSignalCreate(
            signal_type=SignalType.MULTIPLE_FACES.value,
            confidence=0.85,
            timestamp=now,
            signal_metadata=_usable_axes("MULTIPLE_FACES"),
        ),
    ]

    anomalies = aggregator.evaluate_batch(signals)
    assert len(anomalies) == 1
    assert anomalies[0].signal_type == SignalType.ANOMALY_MULTIPLE_PERSONS.value


def test_anomaly_aggregator_camera_dropout(mock_settings: Settings) -> None:
    aggregator = AnomalyAggregator(mock_settings)
    now = datetime.now(UTC)

    signals = [
        ObservationSignalCreate(
            signal_type=SignalType.CAMERA_STATE_CHANGED.value,
            signal_value=CameraState.CAMERA_UNAVAILABLE.value,
            confidence=1.0,
            timestamp=now,
        )
    ]

    anomalies = aggregator.evaluate_batch(signals)
    assert len(anomalies) == 1
    assert anomalies[0].signal_type == SignalType.ANOMALY_CAMERA_DROPOUT.value


# ==============================================================================
# REMEDIATION INVARIANT TESTS (P09-F02: NO FAKE AI / TELEMETRY DECOUPLING)
# ==============================================================================


def test_camera_stream_active_does_not_infer_face_presence(
    mock_settings: Settings,
) -> None:
    """Remediation Invariant: Camera stream activity must NOT synthesize FACE_PRESENT.

    Camera telemetry represents hardware sensor lifecycle only. Optical inference
    requires an actual model and must never be conflated with stream state.
    """
    camera_detector = CameraStateDetector(mock_settings)
    face_detector = FacePresenceDetector(mock_settings)
    gaze_detector = GazeAttentionDetector(mock_settings)

    stream_signal = ObservationSignalCreate(
        signal_type=SignalType.CAMERA_STATE_CHANGED.value,
        signal_value=CameraState.CAMERA_STREAM_STARTED.value,
        confidence=1.0,
    )

    # 1. Camera detector processes hardware lifecycle only
    res = camera_detector.process_signal(stream_signal)
    assert res is not None
    assert res.signal_type == SignalType.CAMERA_STATE_CHANGED.value
    assert res.signal_value == CameraState.CAMERA_STREAM_STARTED.value
    assert res.signal_type != SignalType.FACE_PRESENT.value

    # 2. Face and Gaze detectors do not support or process camera state telemetry
    assert not face_detector.is_supported(SignalType.CAMERA_STATE_CHANGED.value)
    assert not gaze_detector.is_supported(SignalType.CAMERA_STATE_CHANGED.value)

    # 3. Running through face/gaze detectors preserves signal without mutation
    face_res = face_detector.process_signal(stream_signal)
    assert face_res.signal_type == SignalType.CAMERA_STATE_CHANGED.value
    assert face_res.signal_type != SignalType.FACE_PRESENT.value
