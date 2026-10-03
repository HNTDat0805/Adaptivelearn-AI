"""Pydantic V2 schemas for Student Learning Experience.

Defines schemas for Lesson Progress, Course Progress, Student Learning History,
Enrolled Course Overview, and Student Dashboard aggregations.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class LessonProgressUpdate(BaseModel):
    """Payload to update student lesson completion status."""

    model_config = ConfigDict(extra="forbid")

    is_completed: bool = Field(description="Lesson completion flag")


class LessonProgressResponse(BaseModel):
    """Student progress record for an instructional lesson."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    student_id: uuid.UUID
    lesson_id: uuid.UUID
    course_id: uuid.UUID
    is_completed: bool
    completed_at: datetime | None
    last_accessed_at: datetime
    created_at: datetime
    updated_at: datetime


class CourseProgressResponse(BaseModel):
    """Aggregated progress metrics for a student in a course."""

    model_config = ConfigDict(extra="forbid")

    course_id: uuid.UUID
    total_lessons: int = Field(ge=0, description="Total published lessons in course")
    completed_lessons: int = Field(ge=0, description="Count of completed lessons")
    progress_percentage: float = Field(
        ge=0.0, le=100.0, description="Progress percentage"
    )
    completed_lesson_ids: list[uuid.UUID] = Field(default_factory=list)
    last_accessed_lesson_id: uuid.UUID | None = None
    next_lesson_id: uuid.UUID | None = None


class StudentLessonHistoryItem(BaseModel):
    """Historical record of an accessed or completed lesson."""

    model_config = ConfigDict(extra="forbid")

    lesson_id: uuid.UUID
    lesson_title: str
    course_id: uuid.UUID
    course_title: str
    is_completed: bool
    last_accessed_at: datetime
    completed_at: datetime | None = None


class StudentAssessmentHistoryItem(BaseModel):
    """Historical record of an assessment attempt and result."""

    model_config = ConfigDict(extra="forbid")

    attempt_id: uuid.UUID
    assessment_id: uuid.UUID
    assessment_title: str
    assessment_type: str
    course_id: uuid.UUID
    course_title: str
    attempt_number: int
    status: str
    started_at: datetime
    submitted_at: datetime | None = None
    total_score: float | None = None
    max_score: float | None = None
    percentage: float | None = None
    passed: bool | None = None


class StudentLearningHistoryResponse(BaseModel):
    """Aggregated learning history containing lessons and assessment attempts."""

    model_config = ConfigDict(extra="forbid")

    lessons: list[StudentLessonHistoryItem] = Field(default_factory=list)
    assessments: list[StudentAssessmentHistoryItem] = Field(default_factory=list)


class StudentEnrolledCourseItem(BaseModel):
    """Enrolled course card with progress and cohort information."""

    model_config = ConfigDict(extra="forbid")

    course_id: uuid.UUID
    class_id: uuid.UUID
    course_title: str
    course_slug: str
    course_description: str | None = None
    class_name: str
    teacher_name: str | None = None
    enrolled_at: datetime
    total_lessons: int
    completed_lessons: int
    progress_percentage: float
    last_accessed_lesson_id: uuid.UUID | None = None
    next_lesson_id: uuid.UUID | None = None


class StudentDashboardResponse(BaseModel):
    """Student dashboard overview aggregating courses, recent items, and CTAs."""

    model_config = ConfigDict(extra="forbid")

    enrolled_courses_count: int
    completed_lessons_count: int
    completed_assessments_count: int
    courses: list[StudentEnrolledCourseItem] = Field(default_factory=list)
    recent_lessons: list[StudentLessonHistoryItem] = Field(default_factory=list)
    recent_assessments: list[StudentAssessmentHistoryItem] = Field(default_factory=list)
    continue_learning: StudentLessonHistoryItem | None = None
