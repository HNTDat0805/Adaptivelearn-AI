"""Pluggable detector implementations for Phase 9 AI Observational Monitoring.

Implements CameraStateDetector, FacePresenceDetector, GazeAttentionDetector,
BrowserFocusDetector, and AnomalyAggregator.
Strict Invariant: All outputs are observational telemetry.
Automated cheating accusations and penalties are strictly forbidden.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime

from backend.app.core.config import Settings, get_settings
from backend.app.models.monitoring import (
    CameraState,
    MonitoringEventType,
    ObservationSignal,
    SignalType,
)
from backend.app.schemas.monitoring import ObservationSignalCreate
from backend.app.services.monitoring.base import BaseMonitoringDetector


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class CameraStateDetector(BaseMonitoringDetector):
    """Processes, validates, and normalizes webcam hardware lifecycle telemetry."""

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

        if signal.signal_type in (
            SignalType.CAMERA_OCCLUDED.value,
            SignalType.LOW_VISIBILITY.value,
        ):
            signal.signal_value = signal.signal_value or signal.signal_type.lower()
            signal.confidence = max(0.0, min(1.0, float(signal.confidence)))
            signal.source = "camera_state_detector"
            return signal

        if signal.signal_type == SignalType.CAMERA_DISABLED.value:
            signal.signal_value = CameraState.CAMERA_DISABLED.value
            signal.confidence = max(0.0, min(1.0, float(signal.confidence)))
            signal.source = "camera_state_detector"
            return signal

        if signal.signal_type == SignalType.CAMERA_STREAM_INTERRUPTED.value:
            signal.signal_value = CameraState.CAMERA_STREAM_INTERRUPTED.value
            signal.confidence = max(0.0, min(1.0, float(signal.confidence)))
            signal.source = "camera_state_detector"
            return signal

        if signal.signal_type == SignalType.CAMERA_UNAVAILABLE.value:
            raw_state = (signal.signal_value or "").strip().lower()
            signal.signal_value = (
                raw_state
                if raw_state in self.UNAVAILABLE_HARDWARE_STATES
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

        # Confidence boundary validation
        clamped_confidence = max(0.0, min(1.0, float(signal.confidence)))
        signal.confidence = clamped_confidence

        if signal.signal_type in (
            SignalType.LOW_DETECTION_CONFIDENCE.value,
            SignalType.UNKNOWN.value,
        ):
            signal.signal_value = signal.signal_value or signal.signal_type.lower()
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
    observational anomalies and canonical Phase 09 MonitoringEvents.

    Supports both single-batch evaluation and cross-batch historical window
    evaluation while enforcing disconnection gap reset, out-of-order sorting by
    captured_at/timestamp, deterministic episode idempotency keys, and
    source_observation_ids lineage.

    Invariant Rule: Synthesizes observational anomalies for teacher review.
    Does NOT assert guilt or execute disciplinary actions.
    """

    ABSENCE_SIGNALS = {
        SignalType.FACE_ABSENT.value,
        SignalType.NO_FACE_DETECTED.value,
    }
    PRESENT_SIGNALS = {
        SignalType.FACE_PRESENT.value,
        SignalType.HEAD_FORWARD.value,
        SignalType.GAZE_FORWARD.value,
        SignalType.GAZE_TOWARD_SCREEN.value,
    }
    MULTI_FACE_SIGNALS = {
        SignalType.MULTIPLE_FACES.value,
        SignalType.MULTIPLE_FACES_DETECTED.value,
    }
    OFF_SCREEN_SIGNALS = {
        SignalType.ATTENTION_DIVERTED.value,
        SignalType.POSSIBLE_OFF_SCREEN_GAZE.value,
        SignalType.HEAD_AWAY.value,
        SignalType.HEAD_DOWN.value,
        SignalType.GAZE_AWAY_FROM_SCREEN.value,
        SignalType.PROLONGED_EYE_CLOSURE.value,
    }
    EYE_CLOSURE_SIGNALS = {
        SignalType.EYES_CLOSED.value,
        SignalType.PROLONGED_EYE_CLOSURE.value,
    }
    FORWARD_GAZE_SIGNALS = {
        SignalType.GAZE_FORWARD.value,
        SignalType.GAZE_TOWARD_SCREEN.value,
        SignalType.HEAD_FORWARD.value,
    }
    CAMERA_LOSS_SIGNALS = {
        SignalType.CAMERA_UNAVAILABLE.value,
        SignalType.CAMERA_OCCLUDED.value,
        SignalType.LOW_VISIBILITY.value,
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
    ) -> list[tuple[datetime, datetime, str]]:
        """Extract (episode_started_at, trigger_ts, event_id) for existing events."""
        windows: list[tuple[datetime, datetime, str]] = []
        if not existing_temporal_anomalies:
            return windows
        for row in existing_temporal_anomalies:
            if row.signal_type != anomaly_signal_type:
                continue
            trig_ts = _as_utc(row.timestamp)
            ep_start = trig_ts
            meta = row.signal_metadata or {}
            raw_ep_start = meta.get("episode_started_at")
            if isinstance(raw_ep_start, str):
                try:
                    ep_start = _as_utc(
                        datetime.fromisoformat(raw_ep_start.replace("Z", "+00:00"))
                    )
                except ValueError:
                    ep_start = trig_ts
            ev_id = str(row.client_event_id or row.id)
            windows.append((ep_start, trig_ts, ev_id))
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
    def is_absence_target(cls, sig: ObservationSignalCreate) -> bool:
        return sig.signal_type in cls.ABSENCE_SIGNALS

    @classmethod
    def is_absence_break(cls, sig: ObservationSignalCreate) -> bool:
        return sig.signal_type in cls.PRESENT_SIGNALS or cls._is_camera_inactive_signal(
            sig
        )

    @classmethod
    def is_off_screen_target(cls, sig: ObservationSignalCreate) -> bool:
        return sig.signal_type in cls.OFF_SCREEN_SIGNALS or (
            sig.signal_type == SignalType.HEAD_DIRECTION_CHANGED.value
            and (sig.signal_value or "").strip().lower()
            in {"left", "right", "up", "down"}
        )

    @classmethod
    def is_off_screen_break(cls, sig: ObservationSignalCreate) -> bool:
        if sig.signal_type in {
            SignalType.GAZE_FORWARD.value,
            SignalType.GAZE_TOWARD_SCREEN.value,
        }:
            meta = sig.signal_metadata or {}
            head_dir = str(meta.get("head_direction") or "").strip().lower()
            if head_dir in {"left", "right", "up", "down"}:
                return False
        return (
            sig.signal_type in cls.FORWARD_GAZE_SIGNALS
            or sig.signal_type in cls.ABSENCE_SIGNALS
            or cls._is_camera_inactive_signal(sig)
            or (
                sig.signal_type == SignalType.HEAD_DIRECTION_CHANGED.value
                and (sig.signal_value or "").strip().lower() == "forward"
            )
        )

    @classmethod
    def is_eye_closure_target(cls, sig: ObservationSignalCreate) -> bool:
        return sig.signal_type in cls.EYE_CLOSURE_SIGNALS

    @classmethod
    def is_eye_closure_break(cls, sig: ObservationSignalCreate) -> bool:
        meta = sig.signal_metadata or {}
        return (
            sig.signal_type in cls.FORWARD_GAZE_SIGNALS
            or sig.signal_type in cls.ABSENCE_SIGNALS
            or cls._is_camera_inactive_signal(sig)
            or (
                sig.signal_type == SignalType.FACE_PRESENT.value
                and not bool(meta.get("eyes_closed"))
            )
        )

    def _evaluate_sustained_episode_chains(
        self,
        *,
        sorted_signals: list[ObservationSignalCreate],
        target_predicate: Callable[[ObservationSignalCreate], bool],
        break_predicate: Callable[[ObservationSignalCreate], bool],
        threshold_seconds: float,
        max_step: float,
        existing_windows: list[tuple[datetime, datetime, str]],
        build_event_fn: Callable[
            [datetime, datetime, float, list[str]], ObservationSignalCreate
        ],
    ) -> list[ObservationSignalCreate]:
        """Partition chronological signals into maximal unbroken episode chains
        (broken only by recovery signals or disconnect gaps > max_step) and emit
        at most ONE anomaly event per threshold-crossing chain.
        """
        # Sort deterministically by timestamp and break rank so equal-timestamp
        # recovery boundaries evaluate identically regardless of arrival order.
        ordered_signals = sorted(
            sorted_signals,
            key=lambda s: (
                _as_utc(s.timestamp),
                1 if break_predicate(s) else 0,
                s.signal_type,
                str(s.client_event_id or s.observation_id or ""),
            ),
        )

        chains: list[list[tuple[datetime, str]]] = []
        current_chain: list[tuple[datetime, str]] = []

        for idx, sig in enumerate(ordered_signals):
            sig_ts = _as_utc(sig.timestamp)
            obs_id = self._obs_id_of(sig, idx)
            if target_predicate(sig):
                if (
                    current_chain
                    and (sig_ts - current_chain[-1][0]).total_seconds() > max_step
                ):
                    chains.append(current_chain)
                    current_chain = [(sig_ts, obs_id)]
                else:
                    if not current_chain or obs_id not in [x[1] for x in current_chain]:
                        current_chain.append((sig_ts, obs_id))
                    elif sig_ts > current_chain[-1][0]:
                        current_chain.append((sig_ts, obs_id))
            elif break_predicate(sig):
                if current_chain:
                    chains.append(current_chain)
                    current_chain = []

        if current_chain:
            chains.append(current_chain)

        emitted: list[ObservationSignalCreate] = []
        for chain in chains:
            chain_start = chain[0][0]
            chain_end = chain[-1][0]
            total_dur = max(0.0, (chain_end - chain_start).total_seconds())
            if total_dur < threshold_seconds:
                continue

            # If any existing event falls within this maximal unbroken chain,
            # this episode was already emitted (immune to window & late packets).
            already_covered = any(
                (chain_start <= trig_ts <= chain_end)
                or (chain_start <= ep_start <= chain_end)
                for ep_start, trig_ts, _ in existing_windows
            )
            if already_covered:
                continue

            # Identify exact first threshold-crossing timestamp & lineage up to trigger
            trigger_ts = chain_end
            trigger_dur = total_dur
            source_ids: list[str] = []
            for ts_item, oid_item in chain:
                if oid_item not in source_ids:
                    source_ids.append(oid_item)
                elapsed = max(0.0, (ts_item - chain_start).total_seconds())
                if elapsed >= threshold_seconds:
                    trigger_ts = ts_item
                    trigger_dur = elapsed
                    break

            emitted.append(
                build_event_fn(
                    chain_start,
                    trigger_ts,
                    trigger_dur,
                    source_ids[-25:],
                )
            )
            existing_windows.append((chain_start, trigger_ts, ""))

        return emitted

    def evaluate_batch(
        self,
        recent_signals: list[ObservationSignalCreate],
        *,
        face_absence_threshold: float | None = None,
        off_screen_threshold: float | None = None,
        eye_closure_threshold: float | None = None,
        max_gap_seconds: float | None = None,
        new_batch_only_signals: list[ObservationSignalCreate] | None = None,
        existing_temporal_anomalies: Sequence[ObservationSignal] | None = None,
    ) -> list[ObservationSignalCreate]:
        """Examine ordered signal sequence across batches and synthesize anomalies."""
        anomalies: list[ObservationSignalCreate] = []
        if not recent_signals:
            return anomalies

        sorted_signals = sorted(recent_signals, key=lambda s: _as_utc(s.timestamp))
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
        eye_threshold = (
            eye_closure_threshold
            if eye_closure_threshold is not None
            else self._settings.MONITORING_PROLONGED_EYE_CLOSURE_THRESHOLD_SECONDS
        )
        # Disconnection / missing data gap boundary: gaps larger than max_step
        # are treated as disconnects and NEVER accumulated as continuous absence.
        max_step = (
            max_gap_seconds
            if max_gap_seconds is not None
            else max(
                float(self._settings.MONITORING_TELEMETRY_THROTTLE_SECONDS) * 6.0,
                12.0,
            )
        )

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

        # 1. Evaluate Sustained Face Absence across batches with disconnect gap reset
        existing_abs_windows = self._parse_existing_episode_windows(
            existing_temporal_anomalies, SignalType.ANOMALY_SUSTAINED_ABSENCE.value
        )

        def _build_absence_event(
            ep_start: datetime,
            trig_ts: datetime,
            dur: float,
            src_ids: list[str],
        ) -> ObservationSignalCreate:
            ep_key = int(ep_start.timestamp() * 1000)
            det_id = f"evt-absence-{ep_key}"
            summary = (
                f"Không phát hiện khuôn mặt liên tục trong "
                f"{round(dur, 1)}s (từ "
                f"{ep_start.isoformat()} đến {trig_ts.isoformat()})."
            )
            return ObservationSignalCreate(
                signal_type=SignalType.ANOMALY_SUSTAINED_ABSENCE.value,
                signal_value=f"face_absent_duration_{round(dur, 1)}s",
                confidence=0.9,
                timestamp=trig_ts,
                captured_at=trig_ts,
                source="anomaly_aggregator",
                client_event_id=det_id,
                observation_id=det_id,
                schema_version=schema_ver,
                model_version=model_ver,
                signal_metadata={
                    "duration_seconds": round(dur, 2),
                    "canonical_event_type": (
                        MonitoringEventType.PROLONGED_ABSENCE_SIGNAL.value
                    ),
                    "evidence_summary": summary,
                    "source_observation_ids": list(src_ids),
                    "episode_started_at": ep_start.isoformat(),
                    "schema_version": schema_ver,
                    "model_version": model_ver,
                },
            )

        anomalies.extend(
            self._evaluate_sustained_episode_chains(
                sorted_signals=sorted_signals,
                target_predicate=self.is_absence_target,
                break_predicate=self.is_absence_break,
                threshold_seconds=abs_threshold,
                max_step=max_step,
                existing_windows=existing_abs_windows,
                build_event_fn=_build_absence_event,
            )
        )

        # 2. Evaluate Multiple Faces in current incoming batch
        candidate_instant_signals = (
            sorted(new_batch_only_signals, key=lambda s: _as_utc(s.timestamp))
            if new_batch_only_signals is not None
            else sorted_signals
        )
        multiple_faces_signals = [
            (idx, s)
            for idx, s in enumerate(candidate_instant_signals)
            if s.signal_type in self.MULTI_FACE_SIGNALS
            and s.confidence >= self._settings.MONITORING_CONFIDENCE_THRESHOLD
        ]
        if multiple_faces_signals:
            mf_source_ids = [
                self._obs_id_of(s, idx) for idx, s in multiple_faces_signals
            ]
            last_mf = multiple_faces_signals[-1][1]
            last_mf_ts = _as_utc(last_mf.timestamp)
            det_mf_id = f"evt-multiface-{mf_source_ids[-1]}"[:64]
            mf_summary = (
                f"Phát hiện nhiều khuôn mặt trong khung hình "
                f"({len(multiple_faces_signals)} tín hiệu quan sát)."
            )
            anomalies.append(
                ObservationSignalCreate(
                    signal_type=SignalType.ANOMALY_MULTIPLE_PERSONS.value,
                    signal_value=(
                        f"multiple_faces_detected_count_{len(multiple_faces_signals)}"
                    ),
                    confidence=max(s.confidence for _, s in multiple_faces_signals),
                    timestamp=last_mf_ts,
                    captured_at=last_mf_ts,
                    source="anomaly_aggregator",
                    client_event_id=det_mf_id,
                    observation_id=det_mf_id,
                    schema_version=schema_ver,
                    model_version=model_ver,
                    signal_metadata={
                        "instances": len(multiple_faces_signals),
                        "canonical_event_type": (
                            MonitoringEventType.MULTIPLE_PERSON_SIGNAL.value
                        ),
                        "evidence_summary": mf_summary,
                        "source_observation_ids": mf_source_ids[-25:],
                        "schema_version": schema_ver,
                        "model_version": model_ver,
                    },
                )
            )

        # 3. Evaluate Unexpected Camera Dropout / Stream Interruption / Occlusion
        # Note: Intentional CAMERA_DISABLED is NOT an unexpected camera dropout.
        for idx, sig in enumerate(candidate_instant_signals):
            sig_ts = _as_utc(sig.timestamp)
            obs_id = self._obs_id_of(sig, idx)
            det_cam_id = f"evt-camdrop-{obs_id}"[:64]
            det_int_id = f"evt-streamint-{obs_id}"[:64]
            if sig.signal_type in self.CAMERA_LOSS_SIGNALS:
                cam_summary = (
                    f"Cảnh báo chất lượng/trạng thái camera: "
                    f"{sig.signal_type} ({sig.signal_value or 'unavailable'})."
                )
                anomalies.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.ANOMALY_CAMERA_DROPOUT.value,
                        signal_value=f"camera_unavailable_{sig.signal_value or 'lost'}",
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
                            "camera_state": (
                                CameraState.CAMERA_STREAM_INTERRUPTED.value
                            ),
                            "canonical_event_type": (
                                MonitoringEventType.CAMERA_QUALITY_WARNING.value
                            ),
                            "evidence_summary": int_summary,
                            "source_observation_ids": [obs_id],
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
                                "schema_version": schema_ver,
                                "model_version": model_ver,
                            },
                        )
                    )

        # 4. Evaluate Sustained Off-Screen Gaze / Head Away / Eye Closure across batches
        existing_off_windows = self._parse_existing_episode_windows(
            existing_temporal_anomalies, SignalType.ANOMALY_REPEATED_STATE.value
        )

        def _build_off_screen_event(
            ep_start: datetime,
            trig_ts: datetime,
            dur: float,
            src_ids: list[str],
        ) -> ObservationSignalCreate:
            ep_key = int(ep_start.timestamp() * 1000)
            det_att_id = f"evt-attention-{ep_key}"
            att_summary = (
                f"Tín hiệu hướng nhìn/hướng đầu lệch khỏi vùng màn hình "
                f"ước lượng trong {round(dur, 1)}s "
                f"(chỉ mang tính tham khảo quan sát)."
            )
            return ObservationSignalCreate(
                signal_type=SignalType.ANOMALY_REPEATED_STATE.value,
                signal_value=f"off_screen_gaze_estimate_{round(dur, 1)}s",
                confidence=0.8,
                timestamp=trig_ts,
                captured_at=trig_ts,
                source="anomaly_aggregator",
                client_event_id=det_att_id,
                observation_id=det_att_id,
                schema_version=schema_ver,
                model_version=model_ver,
                signal_metadata={
                    "duration_seconds": round(dur, 2),
                    "canonical_event_type": (
                        MonitoringEventType.POSSIBLE_ATTENTION_DROP.value
                    ),
                    "evidence_summary": att_summary,
                    "source_observation_ids": list(src_ids),
                    "episode_started_at": ep_start.isoformat(),
                    "schema_version": schema_ver,
                    "model_version": model_ver,
                },
            )

        anomalies.extend(
            self._evaluate_sustained_episode_chains(
                sorted_signals=sorted_signals,
                target_predicate=self.is_off_screen_target,
                break_predicate=self.is_off_screen_break,
                threshold_seconds=att_threshold,
                max_step=max_step,
                existing_windows=existing_off_windows,
                build_event_fn=_build_off_screen_event,
            )
        )

        # 5. Evaluate Sustained Eye Closure (brief blinks < threshold are ignored)
        has_explicit_prolonged_eye = any(
            s.signal_type == SignalType.PROLONGED_EYE_CLOSURE.value
            for s in candidate_instant_signals
        )
        if not has_explicit_prolonged_eye:
            existing_eye_windows = self._parse_existing_episode_windows(
                existing_temporal_anomalies,
                SignalType.PROLONGED_EYE_CLOSURE.value,
            )

            def _build_eye_closure_event(
                ep_start: datetime,
                trig_ts: datetime,
                dur: float,
                src_ids: list[str],
            ) -> ObservationSignalCreate:
                ep_key = int(ep_start.timestamp() * 1000)
                det_eye_id = f"evt-eyeclosure-{ep_key}"
                eye_summary = (
                    f"Ghi nhận trạng thái nhắm mắt kéo dài khoảng "
                    f"{round(dur, 1)}s (chỉ mang tính tham khảo quan sát)."
                )
                return ObservationSignalCreate(
                    signal_type=SignalType.PROLONGED_EYE_CLOSURE.value,
                    signal_value=f"prolonged_eye_closure_{round(dur, 1)}s",
                    confidence=0.85,
                    timestamp=trig_ts,
                    captured_at=trig_ts,
                    source="anomaly_aggregator",
                    client_event_id=det_eye_id,
                    observation_id=det_eye_id,
                    schema_version=schema_ver,
                    model_version=model_ver,
                    signal_metadata={
                        "duration_seconds": round(dur, 2),
                        "canonical_event_type": (
                            MonitoringEventType.POSSIBLE_ATTENTION_DROP.value
                        ),
                        "evidence_summary": eye_summary,
                        "source_observation_ids": list(src_ids),
                        "episode_started_at": ep_start.isoformat(),
                        "schema_version": schema_ver,
                        "model_version": model_ver,
                    },
                )

            anomalies.extend(
                self._evaluate_sustained_episode_chains(
                    sorted_signals=sorted_signals,
                    target_predicate=self.is_eye_closure_target,
                    break_predicate=self.is_eye_closure_break,
                    threshold_seconds=eye_threshold,
                    max_step=max_step,
                    existing_windows=existing_eye_windows,
                    build_event_fn=_build_eye_closure_event,
                )
            )

        return anomalies
