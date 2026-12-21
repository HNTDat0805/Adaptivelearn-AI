"""Pydantic V2 schemas for Phase 10 Teacher Intelligence.

Defines request and response data contracts for:
- Teacher dashboard summary and class overview
- Paginated student status list and filtering
- Comprehensive student detail profile for teachers
- Real-time alerts and alert lifecycle management
- Structured educational interventions
- Class-level performance and mastery analytics
- Live monitoring session status
"""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.teacher import (
    InterventionType,
)

# ==============================================================================
# CLASS & DASHBOARD SCHEMAS
# ==============================================================================


class TeacherClassSessionBrief(BaseModel):
    """Brief summary of an active, upcoming, or recent session for a class."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    room_code: str
    status: str
    scheduled_start_at: datetime | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None


class TeacherClassItem(BaseModel):
    """Summary of a class taught by the authenticated teacher."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    description: str | None = None
    course_id: uuid.UUID
    course_title: str
    status: str
    student_count: int = 0
    next_or_active_session: TeacherClassSessionBrief | None = None


class TeacherDashboardSummary(BaseModel):
    """High-level class operational metrics for the Teacher Intelligence dashboard."""

    class_id: uuid.UUID
    class_name: str
    course_id: uuid.UUID
    course_title: str
    total_students: int
    active_students: int = Field(description="Students active within the last 7 days")
    currently_learning_students: int = Field(
        description="Students active within the last 24 hours"
    )
    inactive_students: int = Field(description="Students inactive for more than 7 days")
    students_requiring_attention: int = Field(
        description="Students with active alerts or risk signals"
    )
    average_progress_percent: float = Field(ge=0.0, le=100.0)
    average_assessment_score: float = Field(ge=0.0)
    average_accuracy_percent: float = Field(ge=0.0, le=100.0)
    active_alerts_count: int
    critical_alerts_count: int
    mastery_distribution: dict[str, int] = Field(
        default_factory=dict,
        description="Counts per difficulty/mastery tier (e.g. Beginner, Advanced)",
    )


# ==============================================================================
# STUDENT STATUS OVERVIEW SCHEMAS
# ==============================================================================


class StudentStatusItem(BaseModel):
    """Summary row in the teacher's student roster view."""

    student_id: uuid.UUID
    student_name: str
    student_email: str
    learning_status: str = Field(
        description="'LEARNING' (last 24h), 'IDLE' (2-7d), 'INACTIVE' (>7d)"
    )
    progress_percent: float = Field(ge=0.0, le=100.0)
    completed_lessons_count: int
    total_lessons_count: int
    average_score: float | None = None
    accuracy_percent: float | None = None
    last_activity_at: datetime | None = None
    monitoring_signal_summary: str | None = Field(
        default=None,
        description="Status: 'Normal', 'Camera Inactive', 'Review Suggested', or None",
    )
    active_alerts_count: int = 0
    has_critical_alert: bool = False


class StudentStatusListResponse(BaseModel):
    """Paginated list of student status items."""

    items: list[StudentStatusItem]
    total: int
    page: int
    page_size: int
    total_pages: int


# ==============================================================================
# ALERTS & INTERVENTIONS SCHEMAS
# ==============================================================================


class TeacherAlertResponse(BaseModel):
    """Authoritative actionable teacher alert."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    class_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str | None = None
    student_email: str | None = None
    alert_type: str
    severity: str
    status: str
    title: str
    message: str
    signal_data: dict[str, Any] | None = None
    acknowledged_at: datetime | None = None
    acknowledged_by: uuid.UUID | None = None
    resolved_at: datetime | None = None
    resolved_by: uuid.UUID | None = None
    resolution_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class AlertAcknowledgeRequest(BaseModel):
    """Payload to acknowledge an active alert."""

    notes: str | None = Field(default=None, max_length=500)


class AlertResolveRequest(BaseModel):
    """Payload to mark an alert resolved."""

    resolution_notes: str | None = Field(default=None, max_length=1000)


class TeacherAlertsListResponse(BaseModel):
    """Paginated list of alerts for the teacher."""

    items: list[TeacherAlertResponse]
    total: int
    page: int
    page_size: int


class TeacherInterventionCreate(BaseModel):
    """Payload to record a teacher intervention for a student."""

    student_id: uuid.UUID
    class_id: uuid.UUID
    alert_id: uuid.UUID | None = None
    intervention_type: str = Field(
        default=InterventionType.CONTACTED_STUDENT.value,
        description="Type of intervention performed",
    )
    notes: str = Field(min_length=3, max_length=2000)
    action_taken: str | None = Field(default=None, max_length=255)


class TeacherInterventionResponse(BaseModel):
    """Recorded teacher intervention audit entry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    teacher_id: uuid.UUID
    teacher_name: str | None = None
    student_id: uuid.UUID
    student_name: str | None = None
    class_id: uuid.UUID
    alert_id: uuid.UUID | None = None
    intervention_type: str
    notes: str
    action_taken: str | None = None
    created_at: datetime
    updated_at: datetime


# ==============================================================================
# STUDENT DETAIL VIEW SCHEMAS
# ==============================================================================


class TeacherStudentDetailResponse(BaseModel):
    """Academic and observational profile of a student for an authorized teacher."""

    student_id: uuid.UUID
    student_name: str
    student_email: str
    class_id: uuid.UUID
    class_name: str
    course_id: uuid.UUID
    course_title: str
    progress_percent: float
    completed_lessons: int
    total_lessons: int
    average_score: float | None = None
    accuracy_percent: float | None = None
    average_response_time_seconds: float | None = None
    mastery_topics: list[dict[str, Any]] = Field(default_factory=list)
    weak_topics: list[str] = Field(default_factory=list)
    strong_topics: list[str] = Field(default_factory=list)
    attempts: list[dict[str, Any]] = Field(default_factory=list)
    recent_monitoring_sessions: list[dict[str, Any]] = Field(default_factory=list)
    active_alerts: list[TeacherAlertResponse] = Field(default_factory=list)
    interventions: list[TeacherInterventionResponse] = Field(default_factory=list)


# ==============================================================================
# CLASS ANALYTICS SCHEMAS
# ==============================================================================


class PerformanceAnalyticsSection(BaseModel):
    average_score: float
    average_accuracy_percent: float
    total_attempts: int
    pass_rate_percent: float
    score_distribution: dict[str, int] = Field(
        default_factory=dict,
        description="Bucket breakdown, e.g. 0-59, 60-69, 70-79, 80-89, 90-100",
    )


class TopicMasteryOverview(BaseModel):
    topic_id: uuid.UUID | str
    title: str
    average_mastery: float
    struggling_students_count: int


class MasteryAnalyticsSection(BaseModel):
    average_mastery: float
    strong_topics: list[TopicMasteryOverview] = Field(default_factory=list)
    weak_topics: list[TopicMasteryOverview] = Field(default_factory=list)
    all_topics: list[TopicMasteryOverview] = Field(default_factory=list)
    students_below_threshold: int = Field(
        description="Students with avg mastery < 0.60"
    )


class EngagementAnalyticsSection(BaseModel):
    active_learning_days_avg: float
    lesson_completion_rate: float
    average_response_time_seconds: float | None = None
    inactivity_distribution: dict[str, int] = Field(
        default_factory=dict,
        description="Breakdown of active_today, active_this_week, inactive_7d_plus",
    )


class StrugglingStudentIndicator(BaseModel):
    student_id: uuid.UUID
    name: str
    progress_percent: float
    accuracy_percent: float | None
    primary_struggle: str


class ProgressionAnalyticsSection(BaseModel):
    progress_distribution: dict[str, int] = Field(
        default_factory=dict,
        description="Buckets: 0-25%, 26-50%, 51-75%, 76-100%",
    )
    struggling_students: list[StrugglingStudentIndicator] = Field(default_factory=list)
    advanced_students: list[dict[str, Any]] = Field(default_factory=list)


class ClassAnalyticsResponse(BaseModel):
    """Comprehensive class-level aggregated analytics for the teaching cohort."""

    class_id: uuid.UUID
    class_name: str
    course_id: uuid.UUID
    course_title: str
    total_enrolled: int
    performance: PerformanceAnalyticsSection
    mastery: MasteryAnalyticsSection
    engagement: EngagementAnalyticsSection
    progression: ProgressionAnalyticsSection


# ==============================================================================
# LIVE MONITORING OVERVIEW SCHEMAS
# ==============================================================================


class LiveSessionMonitoringItem(BaseModel):
    """Realtime monitoring telemetry status for a student actively taking an exam."""

    attempt_id: uuid.UUID
    session_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    assessment_id: uuid.UUID
    assessment_title: str
    status: str
    camera_state: str
    started_at: datetime
    recent_anomalies_count: int
    latest_signal_type: str | None = None
    attention_status: str = Field(
        default="NORMAL",
        description="Objective indicator: 'NORMAL' or 'REVIEW_SUGGESTED'",
    )
    observation_status: str = Field(
        default="NORMAL_OBSERVATION",
        description=(
            "Objective tier: 'NORMAL_OBSERVATION', 'OBSERVATION_REQUIRES_ATTENTION', "
            "'INSUFFICIENT_OBSERVATION_DATA', or 'MONITORING_UNAVAILABLE'"
        ),
    )
    average_confidence: float | None = None
    multiple_faces_count: int = 0
    head_direction_changes: int = 0
    off_screen_gaze_seconds: float = 0.0
    latest_gemini_status: str | None = None
    latest_gemini_summary: str | None = None
    violation_count: int = 0
    max_violations: int = 3
    violation_events: list[dict[str, Any]] = Field(default_factory=list)
    auto_submitted_reason: str | None = None
    require_camera: bool = False
    prevent_tab_switch: bool = False
    expires_at: datetime | None = None
    latest_expression: str | None = None
    latest_gaze_direction: str | None = None
    latest_head_direction: str | None = None
    is_student_connected: bool = False
    proctoring_transport: Literal["websocket", "http_polling"] = "websocket"


class ClassMonitoringSessionItem(BaseModel):
    """Monitoring session summary (live or historical) within a class cohort."""

    session_id: uuid.UUID
    attempt_id: uuid.UUID
    student_id: uuid.UUID
    student_name: str
    student_email: str
    assessment_id: uuid.UUID
    assessment_title: str
    status: str
    camera_state: str
    started_at: datetime
    stopped_at: datetime | None = None
    total_signals: int = 0
    anomalies_count: int = 0
    observation_status: str = "INSUFFICIENT_OBSERVATION_DATA"
    observation_data_quality: str = "INSUFFICIENT"
    average_confidence: float | None = None
    multiple_faces_count: int = 0
    head_direction_changes: int = 0
    off_screen_gaze_seconds: float = 0.0
    latest_gemini_status: str | None = None
    latest_gemini_summary: str | None = None
    latest_gemini_analyzed_at: datetime | None = None
    violation_count: int = 0
    max_violations: int = 3
    auto_submitted_reason: str | None = None


class LiveMonitoringResponse(BaseModel):
    """List of active assessment attempts currently under observational monitoring."""

    class_id: uuid.UUID
    active_sessions: list[LiveSessionMonitoringItem]
    total_active: int
