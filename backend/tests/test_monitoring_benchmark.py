"""Phase 09 12-Scenario Synthetic Observational Telemetry Benchmark Suite.

Strictly enforces the 3-tier benchmark separation invariant:
- detector_accuracy = "NOT VERIFIED" (synthetic frames; no labeled video corpus)
- temporal_aggregation_correctness = "TESTED" (deterministic rule verification)
- attention_inference = "NOT MEASURED" (proxy telemetry only; zero accusations)
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from backend.app.core.config import Settings
from backend.app.models.monitoring import (
    CameraState,
    MonitoringEventType,
    MonitoringSession,
    MonitoringSessionStatus,
    ObservationSignal,
    SignalType,
)
from backend.app.schemas.monitoring import ObservationSignalCreate
from backend.app.services.monitoring.aggregator import EventAggregationService
from backend.app.services.monitoring.detectors import AnomalyAggregator

FORBIDDEN_LABELS = frozenset(
    {
        "INATTENTIVE",
        "DISTRACTED",
        "CHEATING",
        "CHEATING_DETECTED",
        "DISHONEST",
        "MISCONDUCT",
    }
)

_ABS_META = {
    "camera_device_state": "CAMERA_ACTIVE",
    "image_quality_state": "USABLE",
    "lens_occlusion_state": "NONE",
    "face_detection_state": "NO_FACE",
}
_FP_META = {
    "camera_device_state": "CAMERA_ACTIVE",
    "image_quality_state": "USABLE",
    "lens_occlusion_state": "NONE",
    "face_detection_state": "FACE_PRESENT",
}
_MF_META = {
    "camera_device_state": "CAMERA_ACTIVE",
    "image_quality_state": "USABLE",
    "lens_occlusion_state": "NONE",
    "face_detection_state": "MULTIPLE_FACES",
}


def _sig(
    sig_type: str,
    ts: datetime,
    eid: str,
    *,
    val: str | None = None,
    conf: float = 0.92,
    meta: dict[str, Any] | None = None,
) -> ObservationSignalCreate:
    return ObservationSignalCreate(
        signal_type=sig_type,
        signal_value=val,
        confidence=conf,
        timestamp=ts,
        captured_at=ts,
        source="mediapipe_face_landmarker",
        client_event_id=eid,
        observation_id=eid,
        signal_metadata=dict(meta if meta is not None else _FP_META),
    )


def _assert_non_accusatory_outputs(anomalies: list[ObservationSignalCreate]) -> None:
    for a in anomalies:
        upper_type = str(a.signal_type).upper()
        upper_val = str(a.signal_value or "").upper()
        canonical = str(
            (a.signal_metadata or {}).get("canonical_event_type") or ""
        ).upper()
        for bad in FORBIDDEN_LABELS:
            assert bad not in upper_type
            assert bad not in upper_val
            assert bad not in canonical


def run_benchmark_suite() -> dict[str, Any]:
    """Run all 12 benchmark scenarios and return separated 3-tier verification JSON."""
    settings = Settings(
        APP_ENV="test",
        MONITORING_MEDIAPIPE_FPS=2.0,
        MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS=10.0,
        MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS=15.0,
        MONITORING_HEAD_DOWN_THRESHOLD_SECONDS=12.0,
        MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS=3.0,
        MONITORING_FLICKER_BRIDGE_SECONDS=1.5,
        MONITORING_STALE_TIMESTAMP_MAX_AGE_SECONDS=240.0,
        MONITORING_MEDIUM_WINDOW_SECONDS=60.0,
        MONITORING_MEDIUM_WINDOW_MIN_EPISODES=3,
        MONITORING_MEDIUM_WINDOW_MIN_RATIO=0.40,
    )
    t0 = datetime.now(UTC) - timedelta(seconds=90)
    scenarios: list[dict[str, Any]] = []

    def _record(
        scenario_id: str,
        label: str,
        sigs: list[ObservationSignalCreate],
        check_fn: Any,
    ) -> None:
        det = AnomalyAggregator(settings)
        anoms = det.evaluate_batch(sigs, session_id=uuid.uuid4())
        _assert_non_accusatory_outputs(anoms)
        passed = bool(check_fn(anoms, det))
        scenarios.append(
            {
                "scenario_id": scenario_id,
                "observable_label": label,
                "signal_count": len(sigs),
                "anomaly_count": len(anoms),
                "passed": passed,
            }
        )

    # BM01: Normal forward study
    _record(
        "BM01_NORMAL_FORWARD",
        "FACE_PRESENT / HEAD_FORWARD",
        [
            _sig(
                SignalType.HEAD_FORWARD.value,
                t0 + timedelta(seconds=i * 2.0),
                f"bm01-{i}",
                val="forward",
            )
            for i in range(10)
        ],
        lambda anoms, _d: anoms == [],
    )

    # BM02: Sustained face absence (>= 10s)
    _record(
        "BM02_SUSTAINED_ABSENCE",
        MonitoringEventType.PROLONGED_ABSENCE_SIGNAL.value,
        [
            _sig(
                SignalType.FACE_ABSENT.value,
                t0 + timedelta(seconds=i * 3.0),
                f"bm02-{i}",
                meta=_ABS_META,
            )
            for i in range(5)
        ],
        lambda anoms, _d: (
            [a.signal_type for a in anoms]
            == [SignalType.ANOMALY_SUSTAINED_ABSENCE.value]
        ),
    )

    # BM03: Brief absence (< 10s) does not trigger anomaly
    _record(
        "BM03_BRIEF_ABSENCE_BELOW_THRESHOLD",
        "NO_ANOMALY_BELOW_THRESHOLD",
        [
            _sig(
                SignalType.FACE_ABSENT.value,
                t0 + timedelta(seconds=i * 3.0),
                f"bm03-{i}",
                meta=_ABS_META,
            )
            for i in range(3)
        ],
        lambda anoms, _d: anoms == [],
    )

    # BM04: Sustained head away (>= 15s)
    _record(
        "BM04_SUSTAINED_HEAD_AWAY",
        MonitoringEventType.POSSIBLE_ATTENTION_DROP.value,
        [
            _sig(
                SignalType.HEAD_AWAY.value,
                t0 + timedelta(seconds=i * 3.0),
                f"bm04-{i}",
                val="left",
            )
            for i in range(6)
        ],
        lambda anoms, _d: any(
            a.signal_type == SignalType.ANOMALY_REPEATED_STATE.value
            and (a.signal_metadata or {}).get("sub_category") == "head_away_or_gaze"
            for a in anoms
        ),
    )

    # BM05: Sustained head down (note-taking sensitivity: 12s)
    _record(
        "BM05_SUSTAINED_HEAD_DOWN",
        MonitoringEventType.POSSIBLE_ATTENTION_DROP.value,
        [
            _sig(
                SignalType.HEAD_DOWN.value,
                t0 + timedelta(seconds=i * 3.0),
                f"bm05-{i}",
                val="down",
            )
            for i in range(5)
        ],
        lambda anoms, _d: any(
            a.signal_type == SignalType.ANOMALY_REPEATED_STATE.value
            and (a.signal_metadata or {}).get("sub_category") == "head_down"
            for a in anoms
        ),
    )

    # BM06: Prolonged eye closure (>= 3.0s) separated from off-screen gaze
    _record(
        "BM06_PROLONGED_EYE_CLOSURE",
        SignalType.PROLONGED_EYE_CLOSURE.value,
        [
            _sig(
                SignalType.EYES_CLOSED.value,
                t0 + timedelta(seconds=i * 1.5),
                f"bm06-{i}",
            )
            for i in range(4)
        ],
        lambda anoms, _d: any(
            a.signal_type == SignalType.PROLONGED_EYE_CLOSURE.value for a in anoms
        ),
    )

    # BM07: Sustained multi-face (>=2 obs, >=1.5s) vs transient singleton (BM08)
    _record(
        "BM07_PERSISTENT_MULTI_FACE",
        MonitoringEventType.MULTIPLE_PERSON_SIGNAL.value,
        [
            _sig(
                SignalType.MULTIPLE_FACES_DETECTED.value,
                t0,
                "bm07-1",
                val="face_count_2",
                meta=_MF_META,
            ),
            _sig(
                SignalType.MULTIPLE_FACES_DETECTED.value,
                t0 + timedelta(seconds=2.0),
                "bm07-2",
                val="face_count_2",
                meta=_MF_META,
            ),
        ],
        lambda anoms, _d: (
            [a.signal_type for a in anoms]
            == [SignalType.ANOMALY_MULTIPLE_PERSONS.value]
        ),
    )

    # BM08: Transient single-frame multi-face suppressed
    _record(
        "BM08_TRANSIENT_SINGLE_MULTI_FACE",
        "TRANSIENT_MULTI_FACE_IGNORED",
        [
            _sig(
                SignalType.MULTIPLE_FACES_DETECTED.value,
                t0,
                "bm08-1",
                val="face_count_2",
                meta=_MF_META,
            ),
            _sig(SignalType.FACE_PRESENT.value, t0 + timedelta(seconds=0.5), "bm08-2"),
        ],
        lambda anoms, _d: anoms == [],
    )

    # BM09: LOW_VISIBILITY dim light emits 0 camera dropout anomalies & excludes gap
    _record(
        "BM09_LOW_VISIBILITY_EXCLUSION",
        "LOW_VISIBILITY_EXCLUDED",
        [
            _sig(
                SignalType.LOW_VISIBILITY.value,
                t0 + timedelta(seconds=i * 2.0),
                f"bm09-{i}",
                val="low_luma",
                conf=1.0,
                meta={
                    "camera_device_state": "CAMERA_ACTIVE",
                    "image_quality_state": "LOW_VISIBILITY",
                    "lens_occlusion_state": "NONE",
                    "face_detection_state": "NOT_EVALUATED",
                },
            )
            for i in range(4)
        ],
        lambda anoms, _d: anoms == [],
    )

    # BM10: CAMERA_OCCLUDED / unusable flagged separately as heuristic camera warning
    _record(
        "BM10_CAMERA_OCCLUDED_HEURISTIC",
        MonitoringEventType.CAMERA_QUALITY_WARNING.value,
        [
            _sig(
                SignalType.CAMERA_OCCLUDED.value,
                t0,
                "bm10-1",
                val="suspected_lens_occlusion_heuristic",
                conf=1.0,
                meta={
                    "camera_device_state": "CAMERA_ACTIVE",
                    "image_quality_state": "CAMERA_IMAGE_UNUSABLE",
                    "lens_occlusion_state": "SUSPECTED_LENS_OCCLUSION",
                    "face_detection_state": "NOT_EVALUATED",
                },
            )
        ],
        lambda anoms, _d: (
            len(anoms) == 1
            and anoms[0].signal_type == SignalType.ANOMALY_CAMERA_DROPOUT.value
            and (anoms[0].signal_metadata or {}).get("is_heuristic_only") is True
        ),
    )

    # BM11: Missing-data gap > max_step (12s) credits 0s and splits sequence
    agg_svc = EventAggregationService(settings)
    mon = MonitoringSession(
        id=uuid.uuid4(),
        attempt_id=uuid.uuid4(),
        student_id=uuid.uuid4(),
        status=MonitoringSessionStatus.STOPPED.value,
        camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        started_at=t0,
        stopped_at=t0 + timedelta(seconds=12.0),
    )
    gap_sigs = [
        ObservationSignal(
            session_id=mon.id,
            attempt_id=mon.attempt_id,
            student_id=mon.student_id,
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=0.9,
            timestamp=t0,
            client_event_id="bm11-1",
            signal_metadata=_ABS_META,
        ),
        ObservationSignal(
            session_id=mon.id,
            attempt_id=mon.attempt_id,
            student_id=mon.student_id,
            signal_type=SignalType.FACE_ABSENT.value,
            confidence=0.9,
            timestamp=t0 + timedelta(seconds=12.0),
            client_event_id="bm11-2",
            signal_metadata=_ABS_META,
        ),
    ]
    bm11_acct, _ = agg_svc.compute_window_diagnostics(mon, gap_sigs)
    scenarios.append(
        {
            "scenario_id": "BM11_MISSING_DATA_GAP_CUT",
            "observable_label": "MISSING_GAP_ZERO_CREDIT",
            "signal_count": 2,
            "anomaly_count": 0,
            "passed": bm11_acct["no_face_seconds"] == 0.0
            and bm11_acct["missing_gap_seconds"] == 12.0,
        }
    )

    # BM12: Medium Window (60s) repeated <15s away episodes
    bm12_sigs: list[ObservationSignalCreate] = []
    for base_s in (0.0, 12.0, 26.0):
        bm12_sigs.append(
            _sig(
                SignalType.HEAD_AWAY.value,
                t0 + timedelta(seconds=base_s),
                f"bm12-a1-{base_s}",
                val="left",
            )
        )
        bm12_sigs.append(
            _sig(
                SignalType.HEAD_AWAY.value,
                t0 + timedelta(seconds=base_s + 2.0),
                f"bm12-a2-{base_s}",
                val="left",
            )
        )
    for norm_s in (5.0, 8.0, 10.0, 16.0, 20.0, 24.0, 30.0, 33.0, 36.0):
        bm12_sigs.append(
            _sig(
                SignalType.HEAD_FORWARD.value,
                t0 + timedelta(seconds=norm_s),
                f"bm12-f-{norm_s}",
                val="forward",
            )
        )
    _record(
        "BM12_MEDIUM_WINDOW_REPEATED",
        MonitoringEventType.POSSIBLE_ATTENTION_DROP.value,
        bm12_sigs,
        lambda anoms, _d: any(
            (a.signal_metadata or {}).get("window_tier") == "medium"
            and (a.signal_metadata or {}).get("episode_count_in_window") == 3
            for a in anoms
        ),
    )

    all_passed = all(s["passed"] for s in scenarios)
    return {
        "protocol_version": "phase09_v1",
        "detector_accuracy": "NOT VERIFIED",
        "temporal_aggregation_correctness": "TESTED" if all_passed else "FAILED",
        "attention_inference": "NOT MEASURED",
        "forbidden_labels": sorted(FORBIDDEN_LABELS),
        "scenario_count": len(scenarios),
        "passed_count": sum(1 for s in scenarios if s["passed"]),
        "scenarios": scenarios,
    }


def test_twelve_scenario_observational_benchmark() -> None:
    """Verify 12 scenarios pass without accusatory or attention inference claims."""
    report = run_benchmark_suite()
    assert report["scenario_count"] == 12
    assert report["passed_count"] == 12
    assert report["detector_accuracy"] == "NOT VERIFIED"
    assert report["temporal_aggregation_correctness"] == "TESTED"
    assert report["attention_inference"] == "NOT MEASURED"
