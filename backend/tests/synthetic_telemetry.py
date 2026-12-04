"""Dataset-driven Synthetic Telemetry Generator for Phase 9 AI Attention Monitoring.

Reads real CSV files from `docs/Students Attention Detection Dataset/` using
repository-relative paths, validates schema & numeric invariants, normalizes
confidence from 0..100 to 0.0..1.0, synthesizes deterministic timestamps from
`Settings.MONITORING_MEDIAPIPE_FPS`, and executes the 10 canonical scenario
ground-truth suites without touching production code or relying on the dataset
`label` column as ground truth.

Strict Governance Invariants:
- Test/tooling utility only: never imported by production `backend/app/` code.
- Zero reliance on phone, hand, or bounding-box features as behavioral signals.
- Zero reliance on binary `label` as ground truth (`Observed Signal != Verdict`).
- Deterministic output for any fixed `seed`.
"""

from __future__ import annotations

import csv
import hashlib
import math
import random
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import ValidationError
from backend.app.models.monitoring import (
    CameraState,
    MonitoringEventType,
    ObservationStatus,
    SignalType,
)
from backend.app.models.teacher import AlertStatus, AlertType, TeacherAlert
from backend.app.schemas.monitoring import (
    ObservationSignalBatchCreate,
    ObservationSignalCreate,
)
from backend.app.services.monitoring.service import MonitoringService

SCHEMA_V1_V2_17: tuple[str, ...] = (
    "no_of_face",
    "face_x",
    "face_y",
    "face_w",
    "face_h",
    "face_con",
    "no_of_hand",
    "pose",
    "pose_x",
    "pose_y",
    "phone",
    "phone_x",
    "phone_y",
    "phone_w",
    "phone_h",
    "phone_con",
    "label",
)

SCHEMA_V3_38: tuple[str, ...] = (
    "face_present",
    "no_of_face",
    "face_x",
    "face_y",
    "face_w",
    "face_h",
    "left_eye_x",
    "left_eye_y",
    "right_eye_x",
    "right_eye_y",
    "nose_tip_x",
    "nose_tip_y",
    "mouth_x",
    "mouth_y",
    "face_conf",
    "hand_count",
    "left_hand_x",
    "left_hand_y",
    "right_hand_x",
    "right_hand_y",
    "hand_obj_interaction",
    "head_pose",
    "head_pitch",
    "head_yaw",
    "head_roll",
    "phone_present",
    "phone_loc_x",
    "phone_loc_y",
    "phone_conf",
    "gaze_on_screen",
    "gaze_direction",
    "gazePoint_x",
    "gazePoint_y",
    "pupil_left_x",
    "pupil_left_y",
    "pupil_right_x",
    "pupil_right_y",
    "label",
)

SUPPORTED_HEAD_POSES: frozenset[str] = frozenset(
    {"forward", "down", "left", "right", "up"}
)


class DatasetSchemaError(ValueError):
    """Raised when a CSV file does not match any supported dataset schema."""


def get_repo_root() -> Path:
    """Resolve repository root purely via relative path from this module."""
    return Path(__file__).resolve().parents[2]


def get_dataset_directory() -> Path:
    """Return repo-relative path to `docs/Students Attention Detection Dataset`."""
    return get_repo_root() / "docs" / "Students Attention Detection Dataset"


@dataclass(frozen=True)
class DatasetFileMetadata:
    """Observed metadata for a CSV file in the dataset folder."""

    filename: str
    relative_path: str
    size_bytes: int
    total_data_rows: int
    schema_variant: str
    columns: tuple[str, ...]


@dataclass(frozen=True)
class ValidatedDatasetRow:
    """Validated, normalized representation of a single compatible CSV row."""

    source_file: str
    row_number: int
    schema_variant: str
    no_of_face: int
    raw_confidence: float
    normalized_confidence: float
    pose: str | None  # None when v3 explicitly reports 'None' (insufficient pose)
    pose_x: float | None
    pose_y: float | None
    pose_roll: float | None = None
    reference_metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class DatasetParseSummary:
    """Quantitative audit counters for CSV parsing and validation."""

    files_inspected: list[DatasetFileMetadata] = field(default_factory=list)
    rows_read: int = 0
    valid_rows: list[ValidatedDatasetRow] = field(default_factory=list)
    rejected_rows_count: int = 0
    rejection_reasons: Counter[str] = field(default_factory=Counter)

    @property
    def valid_rows_count(self) -> int:
        return len(self.valid_rows)


@dataclass
class ScenarioExecutionResult:
    """Outcome of running a single timestamped synthetic telemetry scenario."""

    scenario_id: str
    passed: bool
    signals_generated: int
    signals_persisted: int
    synthesized_anomalies: list[str]
    canonical_event_types: list[str]
    aggregate_status: str | None
    camera_state: str | None
    active_alert_categories: list[str]
    details: dict[str, Any] = field(default_factory=dict)
    failure_reason: str | None = None


@dataclass
class SyntheticSuiteReport:
    """End-to-end report required by Section 7 (never reports label-based F1/Acc)."""

    seed: int
    rows_read: int
    valid_rows_count: int
    rejected_rows_count: int
    rejection_reasons: dict[str, int]
    total_signals_generated: int
    scenarios_passed: int
    scenarios_failed: int
    scenario_results: list[ScenarioExecutionResult]


def normalize_dataset_confidence(
    raw_value: Any,
) -> tuple[float | None, str | None]:
    """Validate and normalize raw 0..100 dataset confidence into 0.0..1.0.

    Never fabricates high confidence from invalid, null, NaN, Inf, negative,
    or >100 inputs.
    """
    if raw_value is None:
        return None, "confidence_null"
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped or stripped.lower() in {"null", "none", "n/a"}:
            return None, "confidence_null"
        try:
            parsed = float(stripped)
        except ValueError:
            return None, "confidence_non_numeric"
    elif isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool):
        parsed = float(raw_value)
    else:
        return None, "confidence_non_numeric"

    if math.isnan(parsed) or math.isinf(parsed):
        return None, "confidence_nan_or_infinity"
    if parsed < 0.0:
        return None, "confidence_negative"
    if parsed > 100.0:
        return None, "confidence_above_100"

    normalized = round(parsed / 100.0, 6)
    return normalized, None


def _parse_finite_float(raw_value: Any) -> tuple[float | None, bool]:
    if raw_value is None:
        return None, False
    text = str(raw_value).strip()
    if not text:
        return None, False
    try:
        val = float(text)
    except ValueError:
        return None, False
    if math.isnan(val) or math.isinf(val):
        return None, False
    return val, True


def detect_schema_variant(header: list[str] | None) -> str:
    """Classify CSV header into a supported variant or raise DatasetSchemaError."""
    if not header:
        raise DatasetSchemaError("CSV file has an empty or missing header.")
    cleaned = tuple(col.strip() for col in header)
    if cleaned == SCHEMA_V1_V2_17:
        return "v1_v2_17col"
    if cleaned == SCHEMA_V3_38:
        return "v3_38col"
    raise DatasetSchemaError(
        f"Unsupported CSV header with {len(cleaned)} columns: {cleaned[:6]}..."
    )


def validate_raw_csv_row(
    row: dict[str, Any],
    *,
    schema_variant: str,
    source_file: str,
    row_number: int,
) -> tuple[ValidatedDatasetRow | None, str | None]:
    """Validate a single raw dictionary row and convert to ValidatedDatasetRow."""
    if not isinstance(row, dict):
        return None, "malformed_row"

    raw_faces = row.get("no_of_face")
    if raw_faces is None or str(raw_faces).strip() == "":
        return None, "missing_no_of_face"
    try:
        face_float = float(str(raw_faces).strip())
        if (
            math.isnan(face_float)
            or math.isinf(face_float)
            or not face_float.is_integer()
        ):
            return None, "invalid_face_count"
        no_of_face = int(face_float)
    except ValueError:
        return None, "invalid_face_count"

    if no_of_face < 0:
        return None, "negative_face_count"

    if schema_variant == "v3_38col":
        raw_fp = str(row.get("face_present") or "").strip()
        if raw_fp not in {"0", "1"}:
            return None, "invalid_face_present_flag"
        if (raw_fp == "0" and no_of_face > 0) or (raw_fp == "1" and no_of_face == 0):
            return None, "inconsistent_face_presence"

    conf_key = "face_con" if schema_variant == "v1_v2_17col" else "face_conf"
    raw_conf_val = row.get(conf_key)
    normalized_conf, conf_err = normalize_dataset_confidence(raw_conf_val)
    if conf_err is not None or normalized_conf is None:
        return None, conf_err or "invalid_confidence"

    raw_conf_float = float(str(raw_conf_val).strip())

    pose_key = "pose" if schema_variant == "v1_v2_17col" else "head_pose"
    raw_pose_val = row.get(pose_key)
    if raw_pose_val is None or str(raw_pose_val).strip() == "":
        return None, "missing_pose"
    pose_str = str(raw_pose_val).strip().lower()

    resolved_pose: str | None
    if pose_str in SUPPORTED_HEAD_POSES:
        resolved_pose = pose_str
    elif schema_variant == "v3_38col" and pose_str == "none":
        # v3 explicitly records 'None' when head pose could not be estimated
        resolved_pose = None
    else:
        return None, "invalid_pose"

    if schema_variant == "v1_v2_17col":
        px, ok_x = _parse_finite_float(row.get("pose_x"))
        py, ok_y = _parse_finite_float(row.get("pose_y"))
        if not ok_x or not ok_y:
            return None, "invalid_pose_angles"
        proll: float | None = None
        ref_meta: dict[str, Any] = {
            "dataset_file": source_file,
            "dataset_row": row_number,
            "schema_variant": schema_variant,
            "raw_face_confidence_pct": round(raw_conf_float, 4),
            "normalized_face_confidence": normalized_conf,
        }
    else:
        py_pitch, ok_p = _parse_finite_float(row.get("head_pitch"))
        px_yaw, ok_y = _parse_finite_float(row.get("head_yaw"))
        proll, ok_r = _parse_finite_float(row.get("head_roll"))
        if not ok_p or not ok_y or not ok_r:
            return None, "invalid_pose_angles"
        px = px_yaw
        py = py_pitch
        ref_meta = {
            "dataset_file": source_file,
            "dataset_row": row_number,
            "schema_variant": schema_variant,
            "raw_face_confidence_pct": round(raw_conf_float, 4),
            "normalized_face_confidence": normalized_conf,
        }

    return (
        ValidatedDatasetRow(
            source_file=source_file,
            row_number=row_number,
            schema_variant=schema_variant,
            no_of_face=no_of_face,
            raw_confidence=raw_conf_float,
            normalized_confidence=normalized_conf,
            pose=resolved_pose,
            pose_x=px,
            pose_y=py,
            pose_roll=proll,
            reference_metadata=ref_meta,
        ),
        None,
    )


def load_and_validate_dataset_files(
    dataset_dir: Path | None = None,
    filenames: list[str] | None = None,
) -> DatasetParseSummary:
    """Inspect and validate all CSV files in the attention dataset directory."""
    target_dir = dataset_dir or get_dataset_directory()
    if not target_dir.exists():
        raise FileNotFoundError(f"Dataset directory not found: {target_dir}")

    csv_paths = (
        [target_dir / name for name in filenames]
        if filenames is not None
        else sorted(target_dir.glob("*.csv"))
    )
    if not csv_paths:
        raise FileNotFoundError(f"No CSV files found in {target_dir}")

    repo_root = get_repo_root()
    summary = DatasetParseSummary()

    for csv_path in csv_paths:
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            variant = detect_schema_variant(
                list(reader.fieldnames) if reader.fieldnames else None
            )
            columns = tuple(c.strip() for c in (reader.fieldnames or []))
            file_row_count = 0
            for idx, raw_row in enumerate(reader, start=2):
                file_row_count += 1
                summary.rows_read += 1
                if None in raw_row or any(v is None for k, v in raw_row.items() if k):
                    summary.rejected_rows_count += 1
                    summary.rejection_reasons["missing_columns_in_row"] += 1
                    continue
                validated, err = validate_raw_csv_row(
                    raw_row,
                    schema_variant=variant,
                    source_file=csv_path.name,
                    row_number=idx,
                )
                if err is not None or validated is None:
                    summary.rejected_rows_count += 1
                    summary.rejection_reasons[err or "validation_failed"] += 1
                else:
                    summary.valid_rows.append(validated)

        try:
            rel_path = csv_path.resolve().relative_to(repo_root).as_posix()
        except ValueError:
            rel_path = csv_path.name

        summary.files_inspected.append(
            DatasetFileMetadata(
                filename=csv_path.name,
                relative_path=rel_path,
                size_bytes=csv_path.stat().st_size,
                total_data_rows=file_row_count,
                schema_variant=variant,
                columns=columns,
            )
        )

    return summary


class SyntheticTelemetryGenerator:
    """Seeded, deterministic generator converting dataset rows into timed telemetry."""

    def __init__(
        self,
        *,
        seed: int = 20261202,
        settings: Settings | None = None,
        parse_summary: DatasetParseSummary | None = None,
    ) -> None:
        self.seed = seed
        self.settings = settings or get_settings()
        self._rng = random.Random(seed)
        self.summary = parse_summary or load_and_validate_dataset_files()

    @property
    def frame_interval_seconds(self) -> float:
        """Compute synthetic frame spacing from `Settings.MONITORING_MEDIAPIPE_FPS`."""
        fps = max(0.2, float(self.settings.MONITORING_MEDIAPIPE_FPS))
        return round(1.0 / fps, 4)

    def _deterministic_event_id(
        self,
        scenario_id: str,
        seq_index: int,
        signal_type: str,
    ) -> str:
        digest = hashlib.sha256(
            f"{self.seed}:{scenario_id}:{seq_index}:{signal_type}".encode()
        ).hexdigest()[:20]
        return f"syn-{scenario_id.lower()[:12]}-{seq_index:04d}-{digest}"[:64]

    def sample_rows(
        self,
        predicate: Any,
        count: int,
        *,
        scenario_salt: str = "",
    ) -> list[ValidatedDatasetRow]:
        """Deterministically sample `count` matching rows using the fixed seed."""
        pool = [r for r in self.summary.valid_rows if predicate(r)]
        if not pool:
            raise ValueError(f"No dataset rows matched predicate for '{scenario_salt}'")
        local_rng = random.Random(f"{self.seed}:{scenario_salt}")
        if len(pool) >= count:
            return local_rng.sample(pool, count)
        return [local_rng.choice(pool) for _ in range(count)]

    def rows_to_signals(
        self,
        rows: list[ValidatedDatasetRow],
        *,
        scenario_id: str,
        start_time: datetime,
    ) -> list[ObservationSignalCreate]:
        """Convert ordered dataset rows into timed ObservationSignalCreate items."""
        dt_step = self.frame_interval_seconds
        signals: list[ObservationSignalCreate] = []
        prev_pose: str | None = None
        prev_presence: str | None = None
        seq = 0

        for frame_idx, row in enumerate(rows):
            ts = start_time + timedelta(seconds=round(frame_idx * dt_step, 4))
            base_meta: dict[str, Any] = {
                **row.reference_metadata,
                "synthetic_scenario": scenario_id,
                "synthetic_timestamp": True,
                "frame_index": frame_idx,
            }
            if row.pose_x is not None:
                base_meta["pose_x"] = round(row.pose_x, 4)
            if row.pose_y is not None:
                base_meta["pose_y"] = round(row.pose_y, 4)
            if row.pose_roll is not None:
                base_meta["pose_roll"] = round(row.pose_roll, 4)

            if row.no_of_face == 0:
                # Dataset raw bbox confidence is 0.0 when 0 boxes exist; observation
                # confidence matches MediaPipe NO_FACE_DETECTED (0.9) while preserving
                # normalized_face_confidence=0.0 in metadata.
                seq += 1
                evt_id = self._deterministic_event_id(
                    scenario_id, seq, SignalType.FACE_ABSENT.value
                )
                signals.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.FACE_ABSENT.value,
                        signal_value="no_face_in_frame",
                        confidence=0.9,
                        timestamp=ts,
                        captured_at=ts,
                        source="mediapipe_face_landmarker",
                        client_event_id=evt_id,
                        observation_id=evt_id,
                        signal_metadata={
                            **base_meta,
                            "face_count": 0,
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "NO_FACE",
                        },
                    )
                )
                prev_presence = "ABSENT"
                prev_pose = None
                continue

            if row.no_of_face >= 2:
                seq += 1
                evt_id = self._deterministic_event_id(
                    scenario_id, seq, SignalType.MULTIPLE_FACES_DETECTED.value
                )
                signals.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.MULTIPLE_FACES_DETECTED.value,
                        signal_value=f"face_count_{row.no_of_face}",
                        confidence=row.normalized_confidence,
                        timestamp=ts,
                        captured_at=ts,
                        source="mediapipe_face_landmarker",
                        client_event_id=evt_id,
                        observation_id=evt_id,
                        signal_metadata={
                            **base_meta,
                            "face_count": row.no_of_face,
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "MULTIPLE_FACES",
                        },
                    )
                )
                prev_presence = "MULTIPLE"
                prev_pose = None
                continue

            # Exactly 1 face: emit FACE_PRESENT on entry/recovery or periodic heartbeat
            emit_present = prev_presence != "SINGLE" or (frame_idx % 4 == 0)
            if emit_present:
                seq += 1
                evt_id = self._deterministic_event_id(
                    scenario_id, seq, SignalType.FACE_PRESENT.value
                )
                signals.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.FACE_PRESENT.value,
                        signal_value="face_detected",
                        confidence=row.normalized_confidence,
                        timestamp=ts,
                        captured_at=ts,
                        source="mediapipe_face_landmarker",
                        client_event_id=evt_id,
                        observation_id=evt_id,
                        signal_metadata={
                            **base_meta,
                            "face_count": 1,
                            "head_direction": row.pose or "unknown",
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    )
                )
            prev_presence = "SINGLE"

            # Do not infer head pose if row.pose is None (insufficient data in v3)
            # or if face confidence is below threshold
            if (
                row.pose is None
                or row.normalized_confidence
                < self.settings.MONITORING_CONFIDENCE_THRESHOLD
            ):
                continue

            if prev_pose is not None and prev_pose != row.pose:
                seq += 1
                chg_id = self._deterministic_event_id(
                    scenario_id, seq, SignalType.HEAD_DIRECTION_CHANGED.value
                )
                signals.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.HEAD_DIRECTION_CHANGED.value,
                        signal_value=row.pose,
                        confidence=row.normalized_confidence,
                        timestamp=ts,
                        captured_at=ts,
                        source="mediapipe_face_landmarker",
                        client_event_id=chg_id,
                        observation_id=chg_id,
                        signal_metadata={
                            **base_meta,
                            "previous_direction": prev_pose,
                            "head_direction": row.pose,
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    )
                )

            if row.pose == "forward":
                if prev_pose is None or prev_pose != "forward" or (frame_idx % 6 == 0):
                    seq += 1
                    fwd_id = self._deterministic_event_id(
                        scenario_id, seq, SignalType.HEAD_FORWARD.value
                    )
                    signals.append(
                        ObservationSignalCreate(
                            signal_type=SignalType.HEAD_FORWARD.value,
                            signal_value="forward",
                            confidence=row.normalized_confidence,
                            timestamp=ts,
                            captured_at=ts,
                            source="mediapipe_face_landmarker",
                            client_event_id=fwd_id,
                            observation_id=fwd_id,
                            signal_metadata={
                                **base_meta,
                                "head_direction": "forward",
                                "camera_device_state": "CAMERA_ACTIVE",
                                "image_quality_state": "USABLE",
                                "lens_occlusion_state": "NONE",
                                "face_detection_state": "FACE_PRESENT",
                            },
                        )
                    )
            elif row.pose == "down":
                seq += 1
                down_id = self._deterministic_event_id(
                    scenario_id, seq, SignalType.HEAD_DOWN.value
                )
                signals.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.HEAD_DOWN.value,
                        signal_value="down",
                        confidence=row.normalized_confidence,
                        timestamp=ts,
                        captured_at=ts,
                        source="mediapipe_face_landmarker",
                        client_event_id=down_id,
                        observation_id=down_id,
                        signal_metadata={
                            **base_meta,
                            "head_direction": "down",
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    )
                )
            elif row.pose in {"left", "right", "up"}:
                seq += 1
                away_id = self._deterministic_event_id(
                    scenario_id, seq, SignalType.HEAD_AWAY.value
                )
                signals.append(
                    ObservationSignalCreate(
                        signal_type=SignalType.HEAD_AWAY.value,
                        signal_value=row.pose,
                        confidence=row.normalized_confidence,
                        timestamp=ts,
                        captured_at=ts,
                        source="mediapipe_face_landmarker",
                        client_event_id=away_id,
                        observation_id=away_id,
                        signal_metadata={
                            **base_meta,
                            "head_direction": row.pose,
                            "camera_device_state": "CAMERA_ACTIVE",
                            "image_quality_state": "USABLE",
                            "lens_occlusion_state": "NONE",
                            "face_detection_state": "FACE_PRESENT",
                        },
                    )
                )

            prev_pose = row.pose

        return signals

    def chunk_batches(
        self,
        signals: list[ObservationSignalCreate],
    ) -> list[ObservationSignalBatchCreate]:
        """Partition signals into batches up to `MONITORING_MAX_SIGNALS_PER_BATCH`."""
        limit = max(1, int(self.settings.MONITORING_MAX_SIGNALS_PER_BATCH))
        return [
            ObservationSignalBatchCreate(signals=signals[idx : idx + limit])
            for idx in range(0, len(signals), limit)
        ]

    async def ingest_via_service(
        self,
        *,
        db_session: AsyncSession,
        student_id: uuid.UUID,
        signals: list[ObservationSignalCreate],
        classroom_session_id: uuid.UUID | None = None,
        attempt_id: uuid.UUID | None = None,
        initial_camera_state: str = CameraState.CAMERA_STREAM_STARTED.value,
    ) -> tuple[uuid.UUID, list[Any], Any, Any]:
        """Create MonitoringSession and ingest chunked batches via MonitoringService."""
        svc = MonitoringService(db_session, settings=self.settings)
        mon_session = await svc.start_session(
            attempt_id=attempt_id,
            classroom_session_id=classroom_session_id,
            student_id=student_id,
            camera_state=initial_camera_state,
        )
        persisted: list[Any] = []
        for batch in self.chunk_batches(signals):
            saved = await svc.ingest_batch(
                session_id=mon_session.id,
                student_id=student_id,
                batch=batch,
                rate_limit_checked=True,
            )
            persisted.extend(saved)

        agg = await svc.compute_and_get_aggregate(
            session_id=mon_session.id,
            user_id=student_id,
            persist=True,
        )
        events = await svc.list_session_events(
            session_id=mon_session.id,
            user_id=student_id,
            limit=100,
        )
        return mon_session.id, persisted, agg, events

    async def ingest_via_http(
        self,
        *,
        client: AsyncClient,
        student_token: str,
        signals: list[ObservationSignalCreate],
        classroom_session_id: uuid.UUID | None = None,
        attempt_id: uuid.UUID | None = None,
        initial_camera_state: str = CameraState.CAMERA_STREAM_STARTED.value,
    ) -> tuple[uuid.UUID, list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
        """Create MonitoringSession and ingest chunked batches through HTTP API."""
        headers = {"Authorization": f"Bearer {student_token}"}
        create_body: dict[str, Any] = {"camera_state": initial_camera_state}
        if classroom_session_id is not None:
            create_body["classroom_session_id"] = str(classroom_session_id)
        if attempt_id is not None:
            create_body["attempt_id"] = str(attempt_id)

        start_res = await client.post(
            "/api/v1/monitoring/sessions",
            headers=headers,
            json=create_body,
        )
        start_res.raise_for_status()
        session_id = uuid.UUID(start_res.json()["id"])

        persisted: list[dict[str, Any]] = []
        for batch in self.chunk_batches(signals):
            sig_res = await client.post(
                f"/api/v1/monitoring/sessions/{session_id}/signals",
                headers=headers,
                json=batch.model_dump(mode="json"),
            )
            sig_res.raise_for_status()
            persisted.extend(sig_res.json())

        agg_res = await client.get(
            f"/api/v1/monitoring/sessions/{session_id}/aggregate",
            headers=headers,
        )
        agg_res.raise_for_status()
        evt_res = await client.get(
            f"/api/v1/monitoring/sessions/{session_id}/events",
            headers=headers,
        )
        evt_res.raise_for_status()
        return session_id, persisted, agg_res.json(), evt_res.json()

    def _frames_for_duration(self, duration_seconds: float) -> int:
        """Compute minimum frame count so `(N - 1) * dt >= duration_seconds`."""
        dt = self.frame_interval_seconds
        return max(2, math.ceil(duration_seconds / dt) + 2)

    async def run_all_scenarios(
        self,
        *,
        db_session: AsyncSession,
        class_id: uuid.UUID,
        student_id: uuid.UUID,
        create_attempt_fn: Any,
        create_live_classroom_fn: Any,
    ) -> SyntheticSuiteReport:
        """Execute all 10 timestamped scenarios with explicit scenario ground truth."""
        results: list[ScenarioExecutionResult] = []
        total_generated = 0
        conf_min = self.settings.MONITORING_CONFIDENCE_THRESHOLD
        abs_sec = self.settings.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS
        att_sec = self.settings.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS
        now_base = datetime.now(UTC) + timedelta(seconds=15)

        async def _collect_alert_categories(
            *,
            mon_session_id: uuid.UUID | None = None,
            classroom_id: uuid.UUID | None = None,
        ) -> list[str]:
            stmt = select(TeacherAlert).where(
                TeacherAlert.class_id == class_id,
                TeacherAlert.student_id == student_id,
                TeacherAlert.alert_type == AlertType.MONITORING_ANOMALY.value,
                TeacherAlert.status.in_(
                    [AlertStatus.ACTIVE.value, AlertStatus.ACKNOWLEDGED.value]
                ),
            )
            alerts = list((await db_session.scalars(stmt)).all())
            cats: list[str] = []
            for a in alerts:
                meta = a.signal_data or {}
                if classroom_id is not None:
                    if meta.get("classroom_session_id") != str(classroom_id):
                        continue
                elif mon_session_id is not None:
                    if meta.get("monitoring_session_id") != str(
                        mon_session_id
                    ) and meta.get("session_id") != str(mon_session_id):
                        continue
                cat = meta.get("notice_category")
                if isinstance(cat, str):
                    cats.append(cat)
            return cats

        # SCENARIO 01 — NORMAL
        att_01 = await create_attempt_fn("SC01")
        normal_rows = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose == "forward"
                and r.normalized_confidence >= conf_min
            ),
            16,
            scenario_salt="SC01_NORMAL",
        )
        sc01_signals = self.rows_to_signals(
            normal_rows, scenario_id="SC01", start_time=now_base
        )
        total_generated += len(sc01_signals)
        sid01, saved01, agg01, evts01 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            attempt_id=att_01,
            signals=sc01_signals,
        )
        anom01 = [
            s.signal_type for s in saved01 if s.signal_type.startswith("ANOMALY_")
        ]
        canon01 = [e.event_type for e in evts01.items]
        cats01 = await _collect_alert_categories(mon_session_id=sid01)
        sc01_ok = (
            any(s.signal_type == SignalType.FACE_PRESENT.value for s in saved01)
            and len(anom01) == 0
            and agg01.observation_status == ObservationStatus.NORMAL_OBSERVATION.value
            and len(cats01) == 0
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_01_NORMAL",
                passed=sc01_ok,
                signals_generated=len(sc01_signals),
                signals_persisted=len(saved01),
                synthesized_anomalies=anom01,
                canonical_event_types=canon01,
                aggregate_status=agg01.observation_status,
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
                active_alert_categories=cats01,
            )
        )

        # SCENARIO 02 — FACE ABSENCE (single frame no alert; sustained alerts)
        att_02_short = await create_attempt_fn("SC02_SHORT")
        absent_rows = self.sample_rows(
            lambda r: r.no_of_face == 0,
            self._frames_for_duration(abs_sec),
            scenario_salt="SC02_ABSENCE",
        )
        single_abs_sig = self.rows_to_signals(
            absent_rows[:1], scenario_id="SC02S", start_time=now_base
        )
        _, saved02_short, _, _ = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            attempt_id=att_02_short,
            signals=single_abs_sig,
        )
        short_anoms = [
            s.signal_type for s in saved02_short if s.signal_type.startswith("ANOMALY_")
        ]

        att_02 = await create_attempt_fn("SC02_FULL")
        sc02_signals = self.rows_to_signals(
            absent_rows, scenario_id="SC02", start_time=now_base
        )
        total_generated += len(single_abs_sig) + len(sc02_signals)
        sid02, saved02, agg02, evts02 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            attempt_id=att_02,
            signals=sc02_signals,
        )
        anom02 = [
            s.signal_type for s in saved02 if s.signal_type.startswith("ANOMALY_")
        ]
        canon02 = [e.event_type for e in evts02.items]
        cats02 = await _collect_alert_categories(mon_session_id=sid02)
        sc02_ok = (
            len(short_anoms) == 0
            and any(s.signal_type == SignalType.FACE_ABSENT.value for s in saved02)
            and SignalType.ANOMALY_SUSTAINED_ABSENCE.value in anom02
            and MonitoringEventType.PROLONGED_ABSENCE_SIGNAL.value in canon02
            and "absence" in cats02
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_02_FACE_ABSENCE",
                passed=sc02_ok,
                signals_generated=len(single_abs_sig) + len(sc02_signals),
                signals_persisted=len(saved02),
                synthesized_anomalies=anom02,
                canonical_event_types=canon02,
                aggregate_status=agg02.observation_status,
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
                active_alert_categories=cats02,
                details={"single_frame_anomalies": len(short_anoms)},
            )
        )

        # SCENARIO 03 — MULTIPLE FACES
        att_03 = await create_attempt_fn("SC03")
        pre_norm = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose == "forward"
                and r.normalized_confidence >= conf_min
            ),
            4,
            scenario_salt="SC03_PRE",
        )
        multi_rows = self.sample_rows(
            lambda r: r.no_of_face >= 2 and r.normalized_confidence >= conf_min,
            4,
            scenario_salt="SC03_MULTI",
        )
        sc03_signals = self.rows_to_signals(
            pre_norm + multi_rows, scenario_id="SC03", start_time=now_base
        )
        total_generated += len(sc03_signals)
        sid03, saved03, agg03, evts03 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            attempt_id=att_03,
            signals=sc03_signals,
        )
        anom03 = [
            s.signal_type for s in saved03 if s.signal_type.startswith("ANOMALY_")
        ]
        canon03 = [e.event_type for e in evts03.items]
        cats03 = await _collect_alert_categories(mon_session_id=sid03)
        sc03_ok = (
            any(
                s.signal_type == SignalType.MULTIPLE_FACES_DETECTED.value
                for s in saved03
            )
            and SignalType.ANOMALY_MULTIPLE_PERSONS.value in anom03
            and SignalType.FACE_ABSENT.value not in [s.signal_type for s in saved03]
            and SignalType.ANOMALY_SUSTAINED_ABSENCE.value not in anom03
            and "multi_face" in cats03
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_03_MULTIPLE_FACES",
                passed=sc03_ok,
                signals_generated=len(sc03_signals),
                signals_persisted=len(saved03),
                synthesized_anomalies=anom03,
                canonical_event_types=canon03,
                aggregate_status=agg03.observation_status,
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
                active_alert_categories=cats03,
            )
        )

        # SCENARIO 04 — HEAD AWAY
        att_04 = await create_attempt_fn("SC04")
        fwd_start = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose == "forward"
                and r.normalized_confidence >= conf_min
            ),
            3,
            scenario_salt="SC04_FWD",
        )
        away_rows = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose in {"left", "right"}
                and r.normalized_confidence >= conf_min
            ),
            self._frames_for_duration(att_sec),
            scenario_salt="SC04_AWAY",
        )
        sc04_signals = self.rows_to_signals(
            fwd_start + away_rows, scenario_id="SC04", start_time=now_base
        )
        total_generated += len(sc04_signals)
        sid04, saved04, agg04, evts04 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            attempt_id=att_04,
            signals=sc04_signals,
        )
        anom04 = [
            s.signal_type for s in saved04 if s.signal_type.startswith("ANOMALY_")
        ]
        canon04 = [e.event_type for e in evts04.items]
        cats04 = await _collect_alert_categories(mon_session_id=sid04)
        sc04_ok = (
            any(
                s.signal_type == SignalType.HEAD_DIRECTION_CHANGED.value
                for s in saved04
            )
            and SignalType.ANOMALY_REPEATED_STATE.value in anom04
            and MonitoringEventType.POSSIBLE_ATTENTION_DROP.value in canon04
            and "distracted" in cats04
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_04_HEAD_AWAY",
                passed=sc04_ok,
                signals_generated=len(sc04_signals),
                signals_persisted=len(saved04),
                synthesized_anomalies=anom04,
                canonical_event_types=canon04,
                aggregate_status=agg04.observation_status,
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
                active_alert_categories=cats04,
            )
        )

        # SCENARIO 05 — HEAD DOWN
        att_05 = await create_attempt_fn("SC05")
        down_rows = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose == "down"
                and r.pose_x is not None
                and r.pose_y is not None
                and r.normalized_confidence >= conf_min
            ),
            self._frames_for_duration(att_sec),
            scenario_salt="SC05_DOWN",
        )
        sc05_signals = self.rows_to_signals(
            fwd_start[:2] + down_rows, scenario_id="SC05", start_time=now_base
        )
        total_generated += len(sc05_signals)
        sid05, saved05, agg05, evts05 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            attempt_id=att_05,
            signals=sc05_signals,
        )
        head_down_sigs = [
            s for s in saved05 if s.signal_type == SignalType.HEAD_DOWN.value
        ]
        anom05 = [
            s.signal_type for s in saved05 if s.signal_type.startswith("ANOMALY_")
        ]
        canon05 = [e.event_type for e in evts05.items]
        cats05 = await _collect_alert_categories(mon_session_id=sid05)
        has_pose_meta = bool(
            head_down_sigs
            and "pose_x" in (head_down_sigs[0].signal_metadata or {})
            and "pose_y" in (head_down_sigs[0].signal_metadata or {})
        )
        no_accusatory_text = all(
            "gian lận" not in (e.evidence_summary or "").lower()
            and "cheat" not in (e.evidence_summary or "").lower()
            for e in evts05.items
        )
        sc05_ok = bool(head_down_sigs) and has_pose_meta and no_accusatory_text
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_05_HEAD_DOWN",
                passed=sc05_ok,
                signals_generated=len(sc05_signals),
                signals_persisted=len(saved05),
                synthesized_anomalies=anom05,
                canonical_event_types=canon05,
                aggregate_status=agg05.observation_status,
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
                active_alert_categories=cats05,
            )
        )

        # SCENARIO 06 — RECOVERY (FACE_ABSENT sustained -> FACE_PRESENT recovery)
        att_06 = await create_attempt_fn("SC06")
        rec_absent = self.sample_rows(
            lambda r: r.no_of_face == 0,
            self._frames_for_duration(abs_sec),
            scenario_salt="SC06_ABS",
        )
        rec_present = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose == "forward"
                and r.normalized_confidence >= conf_min
            ),
            6,
            scenario_salt="SC06_REC",
        )
        part1 = self.rows_to_signals(
            rec_absent, scenario_id="SC06A", start_time=now_base
        )
        part2_start = now_base + timedelta(
            seconds=round((len(rec_absent) + 1) * self.frame_interval_seconds, 4)
        )
        part2 = self.rows_to_signals(
            rec_present, scenario_id="SC06B", start_time=part2_start
        )
        total_generated += len(part1) + len(part2)

        svc06 = MonitoringService(db_session, settings=self.settings)
        sess06 = await svc06.start_session(
            attempt_id=att_06,
            student_id=student_id,
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        saved06_a: list[Any] = []
        for b in self.chunk_batches(part1):
            saved06_a.extend(
                await svc06.ingest_batch(
                    session_id=sess06.id,
                    student_id=student_id,
                    batch=b,
                    rate_limit_checked=True,
                )
            )
        saved06_b: list[Any] = []
        for b in self.chunk_batches(part2):
            saved06_b.extend(
                await svc06.ingest_batch(
                    session_id=sess06.id,
                    student_id=student_id,
                    batch=b,
                    rate_limit_checked=True,
                )
            )
        agg06 = await svc06.compute_and_get_aggregate(
            session_id=sess06.id, user_id=student_id, persist=True
        )
        alert06 = await db_session.scalar(
            select(TeacherAlert)
            .where(
                TeacherAlert.class_id == class_id,
                TeacherAlert.student_id == student_id,
                TeacherAlert.alert_type == AlertType.MONITORING_ANOMALY.value,
            )
            .order_by(TeacherAlert.created_at.desc())
        )
        seg_statuses = [
            seg.status if hasattr(seg, "status") else seg.get("status")
            for seg in (agg06.timeline_segments or [])
        ]
        sc06_ok = (
            any(
                s.signal_type == SignalType.ANOMALY_SUSTAINED_ABSENCE.value
                for s in saved06_a
            )
            and any(s.signal_type == SignalType.FACE_PRESENT.value for s in saved06_b)
            and seg_statuses[-1:] == ["FACE_PRESENT"]
            and alert06 is not None
            and bool((alert06.signal_data or {}).get("recovered"))
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_06_RECOVERY",
                passed=sc06_ok,
                signals_generated=len(part1) + len(part2),
                signals_persisted=len(saved06_a) + len(saved06_b),
                synthesized_anomalies=[
                    s.signal_type
                    for s in (saved06_a + saved06_b)
                    if s.signal_type.startswith("ANOMALY_")
                ],
                canonical_event_types=[],
                aggregate_status=agg06.observation_status,
                camera_state=sess06.camera_state,
                active_alert_categories=await _collect_alert_categories(
                    mon_session_id=sess06.id
                ),
                details={"timeline_segments": seg_statuses},
            )
        )

        # SCENARIO 07 — CAMERA DISABLED (pure scenario fixture, no dataset camera fake)
        cls_room_07 = await create_live_classroom_fn("SC07")
        cam_dis_id = self._deterministic_event_id(
            "SC07", 1, SignalType.CAMERA_DISABLED.value
        )
        sc07_signals = [
            ObservationSignalCreate(
                signal_type=SignalType.CAMERA_DISABLED.value,
                signal_value=CameraState.CAMERA_DISABLED.value,
                confidence=1.0,
                timestamp=now_base + timedelta(seconds=1),
                captured_at=now_base + timedelta(seconds=1),
                source="client_camera_sensor",
                client_event_id=cam_dis_id,
                observation_id=cam_dis_id,
                signal_metadata={"synthetic_scenario": "SC07"},
            )
        ]
        total_generated += len(sc07_signals)
        sid07, saved07, agg07, evts07 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            classroom_session_id=cls_room_07,
            signals=sc07_signals,
            initial_camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        refreshed_sess07 = await MonitoringService(
            db_session, settings=self.settings
        )._repo.get_session_by_id(sid07)
        saved07_types = {s.signal_type for s in saved07}
        cats07 = await _collect_alert_categories(classroom_id=cls_room_07)
        sc07_ok = (
            SignalType.CAMERA_DISABLED.value in saved07_types
            and SignalType.FACE_ABSENT.value not in saved07_types
            and SignalType.NO_FACE_DETECTED.value not in saved07_types
            and SignalType.TAB_SWITCH.value not in saved07_types
            and SignalType.WINDOW_BLUR.value not in saved07_types
            and SignalType.ANOMALY_SUSTAINED_ABSENCE.value not in saved07_types
            and SignalType.ANOMALY_REPEATED_STATE.value not in saved07_types
            and refreshed_sess07 is not None
            and refreshed_sess07.camera_state == CameraState.CAMERA_DISABLED.value
            and cats07 == ["camera_off"]
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_07_CAMERA_DISABLED",
                passed=sc07_ok,
                signals_generated=len(sc07_signals),
                signals_persisted=len(saved07),
                synthesized_anomalies=[
                    s.signal_type
                    for s in saved07
                    if s.signal_type.startswith("ANOMALY_")
                ],
                canonical_event_types=[e.event_type for e in evts07.items],
                aggregate_status=agg07.observation_status,
                camera_state=(
                    refreshed_sess07.camera_state if refreshed_sess07 else None
                ),
                active_alert_categories=cats07,
            )
        )

        # SCENARIO 08 — TAB SWITCH (browser focus fixture, never merged as camera-off)
        cls_room_08 = await create_live_classroom_fn("SC08")
        tab_id = self._deterministic_event_id("SC08", 1, SignalType.TAB_SWITCH.value)
        blur_id = self._deterministic_event_id("SC08", 2, SignalType.WINDOW_BLUR.value)
        sc08_signals = [
            ObservationSignalCreate(
                signal_type=SignalType.TAB_SWITCH.value,
                signal_value="tab_hidden",
                confidence=1.0,
                timestamp=now_base + timedelta(seconds=1),
                captured_at=now_base + timedelta(seconds=1),
                source="browser_focus_detector",
                client_event_id=tab_id,
                observation_id=tab_id,
            ),
            ObservationSignalCreate(
                signal_type=SignalType.WINDOW_BLUR.value,
                signal_value="window_blurred",
                confidence=1.0,
                timestamp=now_base + timedelta(seconds=2),
                captured_at=now_base + timedelta(seconds=2),
                source="browser_focus_detector",
                client_event_id=blur_id,
                observation_id=blur_id,
            ),
        ]
        total_generated += len(sc08_signals)
        sid08, saved08, agg08, evts08 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            classroom_session_id=cls_room_08,
            signals=sc08_signals,
            initial_camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        refreshed_sess08 = await MonitoringService(
            db_session, settings=self.settings
        )._repo.get_session_by_id(sid08)
        saved08_types = {s.signal_type for s in saved08}
        cats08 = await _collect_alert_categories(classroom_id=cls_room_08)
        sc08_ok = (
            SignalType.TAB_SWITCH.value in saved08_types
            and SignalType.WINDOW_BLUR.value in saved08_types
            and SignalType.CAMERA_DISABLED.value not in saved08_types
            and refreshed_sess08 is not None
            and refreshed_sess08.camera_state == CameraState.CAMERA_STREAM_STARTED.value
            and cats08 == ["tab_switch"]
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_08_TAB_SWITCH",
                passed=sc08_ok,
                signals_generated=len(sc08_signals),
                signals_persisted=len(saved08),
                synthesized_anomalies=[],
                canonical_event_types=[e.event_type for e in evts08.items],
                aggregate_status=agg08.observation_status,
                camera_state=(
                    refreshed_sess08.camera_state if refreshed_sess08 else None
                ),
                active_alert_categories=cats08,
            )
        )

        # SCENARIO 09 — MIXED SIGNALS (coexistence without overwriting)
        cls_room_09 = await create_live_classroom_fn("SC09")
        mix_norm = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose == "forward"
                and r.normalized_confidence >= conf_min
            ),
            2,
            scenario_salt="SC09_NORM",
        )
        mix_away = self.sample_rows(
            lambda r: (
                r.no_of_face == 1
                and r.pose in {"left", "right"}
                and r.normalized_confidence >= conf_min
            ),
            self._frames_for_duration(att_sec),
            scenario_salt="SC09_AWAY",
        )
        mix_multi = self.sample_rows(
            lambda r: r.no_of_face >= 2 and r.normalized_confidence >= conf_min,
            4,
            scenario_salt="SC09_MULTI",
        )
        sc09_signals: list[ObservationSignalCreate] = [
            ObservationSignalCreate(
                signal_type=SignalType.CAMERA_STATE_CHANGED.value,
                signal_value=CameraState.CAMERA_STREAM_STARTED.value,
                confidence=1.0,
                timestamp=now_base,
                captured_at=now_base,
                source="client_camera_sensor",
                client_event_id=self._deterministic_event_id(
                    "SC09", 0, SignalType.CAMERA_STATE_CHANGED.value
                ),
            )
        ]
        sc09_signals.extend(
            self.rows_to_signals(
                mix_norm + mix_away + mix_multi,
                scenario_id="SC09",
                start_time=now_base + timedelta(seconds=0.5),
            )
        )
        tail_ts = sc09_signals[-1].timestamp + timedelta(seconds=1)
        sc09_signals.append(
            ObservationSignalCreate(
                signal_type=SignalType.TAB_SWITCH.value,
                signal_value="tab_hidden",
                confidence=1.0,
                timestamp=tail_ts,
                captured_at=tail_ts,
                source="browser_focus_detector",
                client_event_id=self._deterministic_event_id(
                    "SC09", 999, SignalType.TAB_SWITCH.value
                ),
            )
        )
        total_generated += len(sc09_signals)
        sid09, saved09, agg09, evts09 = await self.ingest_via_service(
            db_session=db_session,
            student_id=student_id,
            classroom_session_id=cls_room_09,
            signals=sc09_signals,
            initial_camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        anom09 = [
            s.signal_type for s in saved09 if s.signal_type.startswith("ANOMALY_")
        ]
        cats09 = set(await _collect_alert_categories(classroom_id=cls_room_09))
        sc09_ok = (
            SignalType.ANOMALY_REPEATED_STATE.value in anom09
            and SignalType.ANOMALY_MULTIPLE_PERSONS.value in anom09
            and {"distracted", "multi_face", "tab_switch"}.issubset(cats09)
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_09_MIXED_SIGNALS",
                passed=sc09_ok,
                signals_generated=len(sc09_signals),
                signals_persisted=len(saved09),
                synthesized_anomalies=anom09,
                canonical_event_types=[e.event_type for e in evts09.items],
                aggregate_status=agg09.observation_status,
                camera_state=CameraState.CAMERA_STREAM_STARTED.value,
                active_alert_categories=sorted(cats09),
                details={"session_id": str(sid09)},
            )
        )

        # SCENARIO 10 — INVALID DATA (CSV rows + drifted ts + missing required field)
        invalid_csv_cases = [
            (
                {
                    "no_of_face": "1",
                    "face_con": None,
                    "pose": "forward",
                    "pose_x": "0",
                    "pose_y": "0",
                },
                "confidence_null",
            ),
            (
                {
                    "no_of_face": "1",
                    "face_con": "-12.5",
                    "pose": "forward",
                    "pose_x": "0",
                    "pose_y": "0",
                },
                "confidence_negative",
            ),
            (
                {
                    "no_of_face": "1",
                    "face_con": "145.0",
                    "pose": "forward",
                    "pose_x": "0",
                    "pose_y": "0",
                },
                "confidence_above_100",
            ),
            (
                {
                    "no_of_face": "1",
                    "face_con": "NaN",
                    "pose": "forward",
                    "pose_x": "0",
                    "pose_y": "0",
                },
                "confidence_nan_or_infinity",
            ),
            (
                {
                    "no_of_face": "1",
                    "face_con": "85.0",
                    "pose": "upside_down",
                    "pose_x": "0",
                    "pose_y": "0",
                },
                "invalid_pose",
            ),
            (
                {
                    "no_of_face": "-2",
                    "face_con": "85.0",
                    "pose": "forward",
                    "pose_x": "0",
                    "pose_y": "0",
                },
                "negative_face_count",
            ),
        ]
        invalid_reasons_matched = True
        for bad_row, expected_err in invalid_csv_cases:
            val_row, actual_err = validate_raw_csv_row(
                bad_row,
                schema_variant="v1_v2_17col",
                source_file="synthetic_invalid.csv",
                row_number=1,
            )
            if val_row is not None or actual_err != expected_err:
                invalid_reasons_matched = False

        cls_room_10 = await create_live_classroom_fn("SC10")
        svc10 = MonitoringService(db_session, settings=self.settings)
        sess10 = await svc10.start_session(
            classroom_session_id=cls_room_10,
            student_id=student_id,
            camera_state=CameraState.CAMERA_STREAM_STARTED.value,
        )
        drifted_rejected = False
        try:
            far_past = datetime.now(UTC) - timedelta(
                seconds=self.settings.MONITORING_MAX_TIMESTAMP_DRIFT_SECONDS + 3600
            )
            await svc10.ingest_batch(
                session_id=sess10.id,
                student_id=student_id,
                batch=ObservationSignalBatchCreate(
                    signals=[
                        ObservationSignalCreate(
                            signal_type=SignalType.FACE_ABSENT.value,
                            confidence=0.9,
                            timestamp=far_past,
                        )
                    ]
                ),
                rate_limit_checked=True,
            )
        except ValidationError:
            drifted_rejected = True

        missing_field_rejected = False
        try:
            ObservationSignalCreate.model_validate({"confidence": 0.9})
        except Exception:
            missing_field_rejected = True

        cats10 = await _collect_alert_categories(classroom_id=cls_room_10)
        sc10_ok = (
            invalid_reasons_matched
            and drifted_rejected
            and missing_field_rejected
            and len(cats10) == 0
        )
        results.append(
            ScenarioExecutionResult(
                scenario_id="SCENARIO_10_INVALID_DATA",
                passed=sc10_ok,
                signals_generated=0,
                signals_persisted=0,
                synthesized_anomalies=[],
                canonical_event_types=[],
                aggregate_status=None,
                camera_state=sess10.camera_state,
                active_alert_categories=cats10,
                details={
                    "invalid_csv_cases_rejected": invalid_reasons_matched,
                    "drifted_timestamp_rejected": drifted_rejected,
                    "missing_required_field_rejected": missing_field_rejected,
                },
            )
        )

        passed_count = sum(1 for r in results if r.passed)
        failed_count = len(results) - passed_count
        combined_rejections = dict(self.summary.rejection_reasons)
        for _, expected_err in invalid_csv_cases:
            combined_rejections[f"scenario10_{expected_err}"] = (
                combined_rejections.get(f"scenario10_{expected_err}", 0) + 1
            )

        return SyntheticSuiteReport(
            seed=self.seed,
            rows_read=self.summary.rows_read + len(invalid_csv_cases),
            valid_rows_count=self.summary.valid_rows_count,
            rejected_rows_count=self.summary.rejected_rows_count
            + len(invalid_csv_cases),
            rejection_reasons=combined_rejections,
            total_signals_generated=total_generated,
            scenarios_passed=passed_count,
            scenarios_failed=failed_count,
            scenario_results=results,
        )
