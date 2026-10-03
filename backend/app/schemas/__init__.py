"""Pydantic schemas and response contracts."""

from backend.app.schemas.common import ErrorDetail, ErrorEnvelope, ErrorResponse
from backend.app.schemas.health import (
    HealthResponse,
    ReadyComponentStatus,
    ReadyResponse,
    RootResponse,
)
from backend.app.schemas.student import (
    CourseProgressResponse,
    LessonProgressResponse,
    LessonProgressUpdate,
    StudentAssessmentHistoryItem,
    StudentDashboardResponse,
    StudentEnrolledCourseItem,
    StudentLearningHistoryResponse,
    StudentLessonHistoryItem,
)

__all__ = [
    "ErrorDetail",
    "ErrorEnvelope",
    "ErrorResponse",
    "HealthResponse",
    "ReadyComponentStatus",
    "ReadyResponse",
    "RootResponse",
    "LessonProgressUpdate",
    "LessonProgressResponse",
    "CourseProgressResponse",
    "StudentLessonHistoryItem",
    "StudentAssessmentHistoryItem",
    "StudentLearningHistoryResponse",
    "StudentEnrolledCourseItem",
    "StudentDashboardResponse",
]
