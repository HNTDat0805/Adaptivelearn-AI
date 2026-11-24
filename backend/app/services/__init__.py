"""Business domain services module boundary."""

from backend.app.services.analytics_service import AnalyticsService
from backend.app.services.assessment_service import AssessmentService
from backend.app.services.classroom_realtime import (
    ClassroomRealtimeManager,
    classroom_realtime_manager,
)
from backend.app.services.classroom_service import ClassroomService
from backend.app.services.course_service import CourseService
from backend.app.services.grading_service import GradingService
from backend.app.services.monitoring import (
    AnomalyAggregator,
    BaseMonitoringDetector,
    BrowserFocusDetector,
    CameraStateDetector,
    FacePresenceDetector,
    GazeAttentionDetector,
    MonitoringService,
)
from backend.app.services.teacher_realtime import (
    TeacherRealtimeManager,
    teacher_realtime_manager,
)
from backend.app.services.teacher_service import TeacherService

__all__ = [
    "AnalyticsService",
    "AssessmentService",
    "ClassroomRealtimeManager",
    "ClassroomService",
    "CourseService",
    "classroom_realtime_manager",
    "GradingService",
    "MonitoringService",
    "TeacherRealtimeManager",
    "TeacherService",
    "teacher_realtime_manager",
    "BaseMonitoringDetector",
    "CameraStateDetector",
    "FacePresenceDetector",
    "GazeAttentionDetector",
    "BrowserFocusDetector",
    "AnomalyAggregator",
]
