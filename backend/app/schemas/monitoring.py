"""Pydantic V2 schemas for Phase 9 AI Observational Monitoring.

Defines request/response contracts for monitoring sessions, signal telemetry ingestion,
batch packets, and telemetry summaries.
Strict Invariant: All schemas represent purely observational telemetry.
Cheating or disciplinary fields are prohibited.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class MonitoringSessionCreate(BaseModel):
    """Payload to initiate an active monitoring session for an assessment attempt."""

    model_config = ConfigDict(from_attributes=True)

    attempt_id: uuid.UUID = Field(
        ...,
        description="Assessment attempt UUID this session monitors.",
    )
    camera_state: str = Field(
        default="camera_available",
        description="Initial camera state observed on client device.",
    )
    client_metadata: dict[str, Any] | None = Field(
        default=None,
        description="Client device environment (browser name, OS, screen dimensions).",
    )


class MonitoringSessionStop(BaseModel):
    """Payload to finalize an active monitoring session."""

    reason: str | None = Field(
        default=None,
        description="Optional termination reason (e.g., attempt_submitted).",
    )


class ObservationSignalCreate(BaseModel):
    """Telemetry observation signal emitted by client sensors or detectors."""

    model_config = ConfigDict(from_attributes=True)

    signal_type: str = Field(
        ...,
        description="Telemetry signal identifier (e.g. FACE_PRESENT).",
    )
    signal_value: str | None = Field(
        default=None,
        description="Contextual string value (e.g. looking_left, camera_disabled).",
    )
    confidence: float = Field(
        default=1.0,
        ge=0.0,
        le=1.0,
        description="Detection confidence score between 0.0 and 1.0.",
    )
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(UTC),
        description="Time the observation was recorded in UTC.",
    )
    source: str = Field(
        default="client_detector",
        description="Originating subsystem (e.g. client_detector, aggregator).",
    )
    signal_metadata: dict[str, Any] | None = Field(
        default=None,
        description="Minimal non-sensitive telemetry attributes (e.g. duration_ms).",
    )


class ObservationSignalBatchCreate(BaseModel):
    """Batch packet of observational telemetry signals to optimize throughput."""

    signals: list[ObservationSignalCreate] = Field(
        ...,
        min_length=1,
        max_length=200,
        description="List of observation signals to ingest.",
    )


class ObservationSignalResponse(BaseModel):
    """Response representation of an ingested observation signal."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    signal_type: str
    signal_value: str | None
    confidence: float
    timestamp: datetime
    source: str
    signal_metadata: dict[str, Any] | None


class MonitoringSessionResponse(BaseModel):
    """Response model for a monitoring session."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    status: str
    camera_state: str
    started_at: datetime
    stopped_at: datetime | None
    client_metadata: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class MonitoringSessionDetailResponse(MonitoringSessionResponse):
    """Detailed monitoring session view with signal count and recent telemetry."""

    signals_count: int = 0
    anomalies_count: int = 0
    recent_signals: list[ObservationSignalResponse] = Field(default_factory=list)


class MonitoringSummaryResponse(BaseModel):
    """Aggregated telemetry metrics and observational signals for human review."""

    session_id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    status: str
    camera_state: str
    started_at: datetime
    stopped_at: datetime | None
    duration_seconds: float | None
    total_signals: int
    signal_counts: dict[str, int]
    anomalies: list[ObservationSignalResponse]
