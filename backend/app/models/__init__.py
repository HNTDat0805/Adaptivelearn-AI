"""Domain persistence entities module boundary."""

from backend.app.models.auth import (
    Permission,
    Role,
    RolePermission,
    SystemPermission,
    SystemRole,
    User,
    UserRole,
)
from backend.app.models.course import (
    Class,
    ClassStatus,
    ContentStatus,
    Course,
    CourseStatus,
    Document,
    Enrollment,
    EnrollmentStatus,
    Lesson,
    LessonStatus,
    Video,
)

__all__ = [
    # Auth & RBAC
    "User",
    "Role",
    "Permission",
    "UserRole",
    "RolePermission",
    "SystemRole",
    "SystemPermission",
    # Course & Learning Management
    "Course",
    "CourseStatus",
    "Class",
    "ClassStatus",
    "Enrollment",
    "EnrollmentStatus",
    "Lesson",
    "LessonStatus",
    "Video",
    "Document",
    "ContentStatus",
]
