"""Pydantic schemas for Phase 8: AI Adaptive Learning Engine.

All adaptive values are *computed* from authoritative learning data. None of these
schemas is accepted from clients as input except the intentionally minimal
:class:`AdaptiveEvaluateRequest`, which forbids unknown fields so that clients can
never submit mastery, difficulty, or recommendation values.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

ENGINE_VERSION = "adaptive-rules-v1"


class MasteryLevel(StrEnum):
    """Qualitative mastery bands derived from the numeric mastery score."""

    NOT_ASSESSED = "NOT_ASSESSED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    STRUGGLING = "STRUGGLING"
    DEVELOPING = "DEVELOPING"
    PROFICIENT = "PROFICIENT"
    MASTERED = "MASTERED"


class PerformanceTrend(StrEnum):
    """Direction of recent performance relative to earlier performance."""

    IMPROVING = "IMPROVING"
    STABLE = "STABLE"
    DECLINING = "DECLINING"
    UNKNOWN = "UNKNOWN"


class PacingLevel(StrEnum):
    """Suggested learning pace; the UI/application layer decides how to apply it."""

    SLOWER = "SLOWER"
    NORMAL = "NORMAL"
    FASTER = "FASTER"


class RecommendationType(StrEnum):
    """Kinds of next-step learning recommendations."""

    LESSON = "LESSON"
    REVIEW = "REVIEW"
    PRACTICE = "PRACTICE"
    ASSESSMENT = "ASSESSMENT"
    REMEDIATION = "REMEDIATION"


class TargetType(StrEnum):
    """Kinds of content a recommendation or remediation step points to."""

    LESSON = "LESSON"
    ASSESSMENT = "ASSESSMENT"


class ReasonCode(StrEnum):
    """Machine-readable explanation codes attached to adaptive decisions."""

    NOT_STARTED = "NOT_STARTED"
    NEXT_IN_SEQUENCE = "NEXT_IN_SEQUENCE"
    LESSON_COMPLETED_UNASSESSED = "LESSON_COMPLETED_UNASSESSED"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"
    LOW_MASTERY = "LOW_MASTERY"
    DEVELOPING_MASTERY = "DEVELOPING_MASTERY"
    HIGH_MASTERY = "HIGH_MASTERY"
    REPEATED_INCORRECT = "REPEATED_INCORRECT"
    REPEATED_FAILURE = "REPEATED_FAILURE"
    PREREQUISITE_WEAKNESS = "PREREQUISITE_WEAKNESS"
    PREREQUISITE_INCOMPLETE = "PREREQUISITE_INCOMPLETE"
    RECENT_IMPROVEMENT = "RECENT_IMPROVEMENT"
    RECENT_DECLINE = "RECENT_DECLINE"
    SLOW_RESPONSE = "SLOW_RESPONSE"
    FAST_RESPONSE = "FAST_RESPONSE"


class RemediationAction(StrEnum):
    """Actionable remediation step types."""

    REVIEW_PREREQUISITE = "REVIEW_PREREQUISITE"
    REVIEW_LESSON = "REVIEW_LESSON"
    TARGETED_PRACTICE = "TARGETED_PRACTICE"


class AdaptiveLearningStatus(StrEnum):
    """Overall learning status summarising the adaptive evaluation."""

    NO_DATA = "NO_DATA"
    NEEDS_SUPPORT = "NEEDS_SUPPORT"
    IN_PROGRESS = "IN_PROGRESS"
    ON_TRACK = "ON_TRACK"
    ADVANCING = "ADVANCING"


class ContentGapType(StrEnum):
    """Content metadata gaps that prevent a fully actionable recommendation."""

    NO_PRACTICE_ASSESSMENT = "NO_PRACTICE_ASSESSMENT"


class TopicMastery(BaseModel):
    """Computed mastery, difficulty adaptation and evidence for one topic (lesson)."""

    model_config = ConfigDict(from_attributes=True)

    topic_id: uuid.UUID = Field(..., description="Topic identifier (the lesson ID)")
    course_id: uuid.UUID = Field(..., description="Owning course ID")
    topic_title: str = Field(..., description="Lesson title used as topic name")
    position: int = Field(..., description="Lesson order within the course")
    prerequisite_topic_id: uuid.UUID | None = Field(
        None, description="Preceding lesson treated as the prerequisite, if any"
    )
    mastery_score: float | None = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Evidence-weighted mastery in [0, 1]; null when not assessed",
    )
    mastery_level: MasteryLevel = Field(..., description="Qualitative mastery band")
    confidence: float = Field(
        ..., ge=0.0, le=1.0, description="Reliability of the mastery estimate"
    )
    evidence_count: int = Field(..., ge=0, description="Graded answers used")
    correct_count: int = Field(..., ge=0, description="Correct graded answers used")
    raw_accuracy: float | None = Field(
        None, description="Unweighted correct/answered ratio, or null if no answers"
    )
    recent_accuracy: float | None = Field(
        None, description="Accuracy over the most recent answers, or null"
    )
    trend: PerformanceTrend = Field(..., description="Recent performance direction")
    consecutive_incorrect: int = Field(
        ..., ge=0, description="Incorrect answers in a row, most recent first"
    )
    failed_attempts: int = Field(
        ..., ge=0, description="Graded assessment attempts not passed for this topic"
    )
    is_lesson_completed: bool = Field(..., description="Whether the lesson is done")
    recommended_difficulty: str = Field(
        ..., description="Next question difficulty (EASY, MEDIUM or HARD)"
    )
    difficulty_reasons: list[ReasonCode] = Field(
        default_factory=list, description="Why this difficulty was chosen"
    )
    last_assessed_at: datetime | None = Field(
        None, description="Timestamp of the most recent graded evidence"
    )
    source: str = Field(
        default="graded_attempt_answers",
        description="Authoritative data source used for the estimate",
    )


class RemediationStep(BaseModel):
    """One concrete, actionable remediation step."""

    action: RemediationAction
    target_type: TargetType
    target_id: uuid.UUID
    title: str
    description: str
    suggested_difficulty: str | None = None


class RemediationPlan(BaseModel):
    """Remediation plan for a weak topic."""

    topic_id: uuid.UUID
    course_id: uuid.UUID
    topic_title: str
    triggers: list[ReasonCode]
    summary: str
    steps: list[RemediationStep]


class PacingRecommendation(BaseModel):
    """Structured pacing suggestion derived from performance and speed signals."""

    level: PacingLevel
    has_sufficient_data: bool
    confidence: float = Field(..., ge=0.0, le=1.0)
    reason: str
    reason_codes: list[ReasonCode] = Field(default_factory=list)
    mean_mastery: float | None = None
    recent_accuracy: float | None = None
    completion_rate: float | None = None
    average_time_ratio: float | None = Field(
        None,
        description="Mean attempt duration divided by the assessment time limit",
    )


class LearningRecommendation(BaseModel):
    """Explainable next-step recommendation grounded in learner data."""

    recommendation_type: RecommendationType
    target_type: TargetType
    target_id: uuid.UUID
    course_id: uuid.UUID
    topic_id: uuid.UUID | None = None
    title: str
    reason: str
    reason_codes: list[ReasonCode]
    priority: int = Field(..., ge=1, description="1 is the highest priority")
    confidence: float = Field(..., ge=0.0, le=1.0)
    suggested_difficulty: str | None = None
    generated_at: datetime
    context: dict[str, float | int | str | None] = Field(default_factory=dict)


class ContentGap(BaseModel):
    """Missing content metadata that limits how actionable guidance can be."""

    topic_id: uuid.UUID
    topic_title: str
    gap_type: ContentGapType
    message: str


class MasterySummary(BaseModel):
    """Aggregate view over per-topic mastery."""

    average_mastery: float | None = None
    assessed_topics: int
    total_topics: int
    weak_topic_ids: list[uuid.UUID] = Field(default_factory=list)
    strong_topic_ids: list[uuid.UUID] = Field(default_factory=list)


class AdaptiveDecision(BaseModel):
    """Complete structured adaptive decision for one student."""

    student_id: uuid.UUID
    generated_at: datetime
    engine_version: str = ENGINE_VERSION
    status: AdaptiveLearningStatus
    has_data: bool
    mastery_summary: MasterySummary
    topics: list[TopicMastery]
    weak_topics: list[TopicMastery]
    pacing: PacingRecommendation
    remediation_plans: list[RemediationPlan]
    recommendations: list[LearningRecommendation]
    content_gaps: list[ContentGap] = Field(default_factory=list)


class AdaptiveRecommendationsResponse(BaseModel):
    """Recommendation-focused view of the adaptive decision."""

    student_id: uuid.UUID
    generated_at: datetime
    engine_version: str = ENGINE_VERSION
    status: AdaptiveLearningStatus
    pacing: PacingRecommendation
    recommendations: list[LearningRecommendation]
    remediation_plans: list[RemediationPlan]


class TopicAdaptiveStatus(BaseModel):
    """Adaptive status for a single topic, including remediation and guidance."""

    student_id: uuid.UUID
    generated_at: datetime
    topic: TopicMastery
    remediation_plan: RemediationPlan | None = None
    recommendations: list[LearningRecommendation]


class AdaptiveEvaluateRequest(BaseModel):
    """Optional scope for an adaptive re-evaluation trigger.

    Unknown fields are rejected so clients cannot inject mastery or difficulty.
    """

    model_config = ConfigDict(extra="forbid")

    course_id: uuid.UUID | None = Field(
        None, description="Restrict evaluation to a single enrolled course"
    )
