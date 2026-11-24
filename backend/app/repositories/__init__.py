"""Data persistence and repository layer module boundary."""

from backend.app.repositories.analytics_repository import AnalyticsRepository
from backend.app.repositories.assessment_repository import AssessmentRepository
from backend.app.repositories.classroom_repository import ClassroomRepository
from backend.app.repositories.course_repository import CourseRepository
from backend.app.repositories.monitoring_repository import MonitoringRepository
from backend.app.repositories.teacher_repository import TeacherRepository

__all__ = [
    "AnalyticsRepository",
    "AssessmentRepository",
    "ClassroomRepository",
    "CourseRepository",
    "MonitoringRepository",
    "TeacherRepository",
]
