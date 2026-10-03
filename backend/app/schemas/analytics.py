"""Pydantic schemas for Phase 7: Learning Analytics."""

import uuid
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class TimeRangeFilter(StrEnum):
    """Supported analytics evaluation time windows."""

    ALL = "all"
    DAYS_7 = "7d"
    DAYS_30 = "30d"
    DAYS_90 = "90d"


# ==============================================================================
# 1. SCORE METRICS
# ==============================================================================


class ScoreTrendItem(BaseModel):
    """Chronological assessment score evaluation item."""

    model_config = ConfigDict(from_attributes=True)

    assessment_id: uuid.UUID = Field(..., description="Target assessment ID")
    assessment_title: str = Field(..., description="Title of the evaluated assessment")
    course_id: uuid.UUID | None = Field(
        None, description="Course ID associated with assessment"
    )
    score_percentage: float = Field(
        ..., description="Percentage score achieved (0 - 100)"
    )
    passed: bool = Field(..., description="Whether attempt met passing threshold")
    graded_at: datetime = Field(
        ..., description="Timestamp when evaluation was finalized"
    )


class ScoreAnalytics(BaseModel):
    """Aggregated assessment evaluation performance metrics."""

    average_score: float | None = Field(
        None,
        description="Mean score percentage across graded assessments",
    )
    total_assessments_taken: int = Field(
        ..., description="Total count of completed assessment attempts"
    )
    assessments_passed: int = Field(
        ..., description="Count of passed assessment attempts"
    )
    pass_rate: float | None = Field(
        None,
        description="Percentage of assessments passed, or null if none",
    )
    highest_score: float | None = Field(
        None, description="Maximum score percentage achieved"
    )
    lowest_score: float | None = Field(
        None, description="Minimum score percentage achieved"
    )
    score_trend: list[ScoreTrendItem] = Field(
        default_factory=list,
        description="Chronological score evaluation progression",
    )


# ==============================================================================
# 2. ACCURACY METRICS
# ==============================================================================


class AssessmentAccuracyItem(BaseModel):
    """Itemized question-level accuracy record for an assessment attempt."""

    model_config = ConfigDict(from_attributes=True)

    assessment_id: uuid.UUID = Field(..., description="Assessment identifier")
    assessment_title: str = Field(..., description="Assessment title")
    correct_count: int = Field(..., description="Number of correct questions")
    incorrect_count: int = Field(..., description="Number of incorrect questions")
    accuracy_percentage: float | None = Field(
        None,
        description="Percentage of questions answered correctly (0 - 100)",
    )
    graded_at: datetime = Field(..., description="Timestamp of evaluation")


class AccuracyAnalytics(BaseModel):
    """Aggregated question response accuracy statistics."""

    overall_accuracy: float | None = Field(
        None,
        description="Overall percentage of correct questions, or null if none",
    )
    total_questions_evaluated: int = Field(
        ..., description="Total questions graded across all attempts"
    )
    total_correct_answers: int = Field(
        ..., description="Total correct questions submitted"
    )
    total_incorrect_answers: int = Field(
        ..., description="Total incorrect questions submitted"
    )
    accuracy_by_assessment: list[AssessmentAccuracyItem] = Field(
        default_factory=list,
        description="Per-assessment accuracy breakdown",
    )


# ==============================================================================
# 3. RESPONSE TIME METRICS
# ==============================================================================


class AssessmentResponseTimeItem(BaseModel):
    """Response duration record for a submitted assessment attempt."""

    model_config = ConfigDict(from_attributes=True)

    assessment_id: uuid.UUID = Field(..., description="Assessment identifier")
    assessment_title: str = Field(..., description="Assessment title")
    duration_seconds: float = Field(
        ...,
        description="Elapsed attempt duration in seconds",
    )
    time_limit_minutes: int | None = Field(
        None, description="Allowed time limit in minutes if configured"
    )
    submitted_at: datetime = Field(..., description="Timestamp of attempt submission")


class ResponseTimeAnalytics(BaseModel):
    """Assessment completion duration and speed statistics."""

    average_response_time_seconds: float | None = Field(
        None,
        description="Mean elapsed attempt duration in seconds",
    )
    median_response_time_seconds: float | None = Field(
        None,
        description="Median elapsed attempt duration in seconds",
    )
    fastest_response_time_seconds: float | None = Field(
        None,
        description="Fastest completed attempt duration in seconds",
    )
    slowest_response_time_seconds: float | None = Field(
        None,
        description="Slowest completed attempt duration in seconds",
    )
    response_time_by_assessment: list[AssessmentResponseTimeItem] = Field(
        default_factory=list,
        description="Itemized attempt durations ordered chronologically",
    )


# ==============================================================================
# 4. MASTERY METRICS
# ==============================================================================


class CourseMasteryItem(BaseModel):
    """Course-level learning mastery progress and proficiency indicator."""

    model_config = ConfigDict(from_attributes=True)

    course_id: uuid.UUID = Field(..., description="Course identifier")
    course_title: str = Field(..., description="Course title")
    total_lessons: int = Field(
        ..., description="Total published lessons in course syllabus"
    )
    completed_lessons: int = Field(
        ..., description="Count of lessons completed by student"
    )
    lesson_completion_rate: float = Field(
        ..., description="Percentage of lessons completed (0 - 100)"
    )
    total_assessments: int = Field(
        ..., description="Total published assessments in course"
    )
    passed_assessments: int = Field(
        ..., description="Count of distinct assessments passed by student"
    )
    assessment_pass_rate: float | None = Field(
        None,
        description="Percentage of assessments passed, or null if none",
    )
    mastery_percentage: float = Field(
        ...,
        description="Mastery percentage based on curriculum and evaluations",
    )
    mastery_level: str = Field(
        ...,
        description="Proficiency stage: NOT_STARTED, BEGINNER, etc.",
    )


class MasteryAnalytics(BaseModel):
    """Curriculum mastery and competency progression."""

    average_mastery_percentage: float | None = Field(
        None,
        description="Mean mastery percentage across all enrolled courses",
    )
    courses_mastered_count: int = Field(
        ...,
        description="Count of courses reaching MASTERED level (>= 90%)",
    )
    courses_in_progress_count: int = Field(
        ...,
        description="Count of courses actively in progress (1% - 89%)",
    )
    course_breakdown: list[CourseMasteryItem] = Field(
        default_factory=list,
        description="Course-by-course mastery breakdown",
    )


# ==============================================================================
# 5. ENGAGEMENT METRICS
# ==============================================================================


class DailyActivityItem(BaseModel):
    """Daily learning activity interaction summary."""

    date: str = Field(..., description="Calendar date in YYYY-MM-DD format (UTC)")
    lessons_accessed: int = Field(
        ..., description="Number of lesson accesses on this date"
    )
    assessments_attempted: int = Field(
        ..., description="Number of assessment attempts on this date"
    )
    total_interactions: int = Field(
        ..., description="Total combined learning interactions on this date"
    )


class CourseEngagementItem(BaseModel):
    """Course-specific interaction and completion progress."""

    course_id: uuid.UUID = Field(..., description="Course identifier")
    course_title: str = Field(..., description="Course title")
    lessons_completed: int = Field(
        ..., description="Count of lessons completed in this course"
    )
    total_lessons: int = Field(
        ..., description="Total published lessons in this course"
    )
    last_activity_at: datetime | None = Field(
        None,
        description="Timestamp of most recent interaction in this course",
    )


class EngagementAnalytics(BaseModel):
    """Learning engagement, activity frequency, and streak signals."""

    total_lessons_completed: int = Field(
        ..., description="Total distinct lessons marked completed by student"
    )
    total_lessons_accessed: int = Field(
        ..., description="Total distinct lessons accessed by student"
    )
    total_assessment_attempts: int = Field(
        ..., description="Total assessment attempts started by student"
    )
    active_learning_days_count: int = Field(
        ...,
        description="Count of distinct calendar days with learning activity",
    )
    current_streak_days: int = Field(
        ...,
        description="Consecutive calendar days of learning activity",
    )
    recent_activity_count_7d: int = Field(
        ..., description="Total learning interactions within the past 7 days"
    )
    recent_activity_count_30d: int = Field(
        ..., description="Total learning interactions within the past 30 days"
    )
    daily_activity_trend: list[DailyActivityItem] = Field(
        default_factory=list,
        description="Daily activity interactions across the requested window",
    )


# ==============================================================================
# 6. COMPREHENSIVE ANALYTICS RESPONSES
# ==============================================================================


class StudentAnalyticsOverviewResponse(BaseModel):
    """Student learning analytics overview across all 5 core dimensions."""

    student_id: uuid.UUID = Field(..., description="Authenticated student identifier")
    time_range: str = Field(
        ..., description="Applied time window filter (all, 7d, 30d, 90d)"
    )
    has_data: bool = Field(
        ...,
        description="Whether the student has recorded any learning activity",
    )
    score: ScoreAnalytics = Field(
        ..., description="Evaluation and grading score performance"
    )
    accuracy: AccuracyAnalytics = Field(
        ..., description="Question response accuracy metrics"
    )
    response_time: ResponseTimeAnalytics = Field(
        ..., description="Assessment completion speed and duration statistics"
    )
    mastery: MasteryAnalytics = Field(
        ..., description="Curriculum mastery and proficiency levels"
    )
    engagement: EngagementAnalytics = Field(
        ..., description="Learning activity, active days, and streak engagement"
    )


class StudentCourseAnalyticsResponse(BaseModel):
    """Course-scoped learning analytics for an enrolled student."""

    course_id: uuid.UUID = Field(..., description="Target course identifier")
    course_title: str = Field(..., description="Target course title")
    time_range: str = Field(
        ..., description="Applied time window filter (all, 7d, 30d, 90d)"
    )
    has_data: bool = Field(
        ...,
        description="Whether student has recorded activity in this course",
    )
    score: ScoreAnalytics = Field(
        ..., description="Evaluation score performance in this course"
    )
    accuracy: AccuracyAnalytics = Field(
        ..., description="Question response accuracy in this course"
    )
    response_time: ResponseTimeAnalytics = Field(
        ..., description="Assessment completion speed in this course"
    )
    mastery: CourseMasteryItem = Field(
        ..., description="Mastery and completion progression for this course"
    )
    engagement: CourseEngagementItem = Field(
        ..., description="Engagement details for this course"
    )
