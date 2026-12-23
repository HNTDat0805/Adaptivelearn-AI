"""Centralized authorization and resource ownership policy module.

This module is the single authoritative source for:
- Canonical RBAC roles (STUDENT, TEACHER, ADMIN, plus legacy USER compatibility)
- Fine-grained SystemPermission definitions and default role mappings
- Role and permission normalization/validation helpers
- Subject role/permission inspection helpers
- Resource ownership policy checks for courses, classes, and assessments

Implicit administrative flags such as ``is_superuser`` are never honored.
"""

from enum import StrEnum
from typing import Any, Final

from sqlalchemy import inspect as sa_inspect

from backend.app.core.errors import ForbiddenError


class SystemRole(StrEnum):
    """Standard system role identifiers."""

    STUDENT = "STUDENT"
    TEACHER = "TEACHER"
    USER = "USER"
    ADMIN = "ADMIN"


class SystemPermission(StrEnum):
    """Baseline permission catalog for fine-grained authorization."""

    # Profile
    PROFILE_READ = "profile:read"
    PROFILE_UPDATE = "profile:update"

    # Course management
    COURSE_READ = "course:read"
    COURSE_CREATE = "course:create"
    COURSE_UPDATE = "course:update"
    COURSE_DELETE = "course:delete"

    # Lesson management
    LESSON_READ = "lesson:read"
    LESSON_CREATE = "lesson:create"
    LESSON_UPDATE = "lesson:update"
    LESSON_DELETE = "lesson:delete"

    # Assessment management
    ASSESSMENT_READ = "assessment:read"
    ASSESSMENT_SUBMIT = "assessment:submit"
    ASSESSMENT_CREATE = "assessment:create"
    ASSESSMENT_UPDATE = "assessment:update"
    ASSESSMENT_GRADE = "assessment:grade"

    # Analytics & Educator view
    STUDENT_READ = "student:read"
    ANALYTICS_READ = "analytics:read"
    ANALYTICS_EXPORT = "analytics:export"

    # Administration
    USER_READ = "user:read"
    USER_MANAGE = "user:manage"
    SYSTEM_ADMIN = "system:admin"


ALLOWED_SYSTEM_ROLES: Final[frozenset[str]] = frozenset(
    role.value for role in SystemRole
)
ALLOWED_SYSTEM_PERMISSIONS: Final[frozenset[str]] = frozenset(
    perm.value for perm in SystemPermission
)
ADMIN_PERMISSIONS: Final[frozenset[SystemPermission]] = frozenset(SystemPermission)
STUDENT_PERMISSIONS: Final[frozenset[SystemPermission]] = frozenset(
    {
        SystemPermission.PROFILE_READ,
        SystemPermission.PROFILE_UPDATE,
        SystemPermission.COURSE_READ,
        SystemPermission.LESSON_READ,
        SystemPermission.ASSESSMENT_READ,
        SystemPermission.ASSESSMENT_SUBMIT,
        SystemPermission.ANALYTICS_READ,
    }
)
TEACHER_PERMISSIONS: Final[frozenset[SystemPermission]] = frozenset(
    {
        SystemPermission.PROFILE_READ,
        SystemPermission.PROFILE_UPDATE,
        SystemPermission.COURSE_READ,
        SystemPermission.COURSE_CREATE,
        SystemPermission.COURSE_UPDATE,
        SystemPermission.COURSE_DELETE,
        SystemPermission.LESSON_READ,
        SystemPermission.LESSON_CREATE,
        SystemPermission.LESSON_UPDATE,
        SystemPermission.LESSON_DELETE,
        SystemPermission.ASSESSMENT_READ,
        SystemPermission.ASSESSMENT_CREATE,
        SystemPermission.ASSESSMENT_UPDATE,
        SystemPermission.ASSESSMENT_GRADE,
        SystemPermission.STUDENT_READ,
        SystemPermission.ANALYTICS_READ,
        SystemPermission.ANALYTICS_EXPORT,
    }
)
DEFAULT_USER_PERMISSIONS: Final[frozenset[SystemPermission]] = frozenset(
    {
        SystemPermission.PROFILE_READ,
        SystemPermission.PROFILE_UPDATE,
        SystemPermission.COURSE_READ,
        SystemPermission.COURSE_CREATE,
        SystemPermission.COURSE_UPDATE,
        SystemPermission.COURSE_DELETE,
        SystemPermission.LESSON_READ,
        SystemPermission.LESSON_CREATE,
        SystemPermission.LESSON_UPDATE,
        SystemPermission.LESSON_DELETE,
        SystemPermission.ASSESSMENT_READ,
        SystemPermission.ASSESSMENT_SUBMIT,
        SystemPermission.ASSESSMENT_CREATE,
        SystemPermission.ASSESSMENT_UPDATE,
        SystemPermission.ASSESSMENT_GRADE,
        SystemPermission.STUDENT_READ,
        SystemPermission.ANALYTICS_READ,
        SystemPermission.ANALYTICS_EXPORT,
    }
)


def normalize_role_name(role: SystemRole | str) -> str:
    """Normalize a role identifier to uppercase trimmed form."""
    if isinstance(role, SystemRole):
        return role.value
    if not isinstance(role, str):
        return ""
    return role.strip().upper()


def is_valid_role(role: SystemRole | str) -> bool:
    """Return True if role resolves to a supported SystemRole."""
    return normalize_role_name(role) in ALLOWED_SYSTEM_ROLES


def validate_role_name(role: SystemRole | str) -> str:
    """Normalize a role identifier or raise ValueError for unsupported/legacy roles."""
    normalized = normalize_role_name(role)
    if normalized not in ALLOWED_SYSTEM_ROLES:
        raise ValueError(f"Unsupported or legacy RBAC role: {role}")
    return normalized


def normalize_permission_name(permission: SystemPermission | str) -> str:
    """Normalize a permission identifier to lowercase trimmed form."""
    if isinstance(permission, SystemPermission):
        return permission.value
    if not isinstance(permission, str):
        return ""
    return permission.strip().lower()


def is_valid_permission(permission: SystemPermission | str) -> bool:
    """Return True if permission resolves to a defined SystemPermission."""
    return normalize_permission_name(permission) in ALLOWED_SYSTEM_PERMISSIONS


def validate_permission_name(permission: SystemPermission | str) -> str:
    """Normalize a permission identifier or raise ValueError if unknown."""
    normalized = normalize_permission_name(permission)
    if normalized not in ALLOWED_SYSTEM_PERMISSIONS:
        raise ValueError(f"Unknown RBAC permission: {permission}")
    return normalized


def get_user_role_names(user: Any) -> set[str]:
    """Safely extract canonical system role names from a user entity or subject."""
    if user is None:
        return set()
    state = sa_inspect(user, raiseerr=False)
    if state is not None and "roles" in state.unloaded:
        return set()
    roles = getattr(user, "roles", None)
    if not roles:
        return set()

    role_names: set[str] = set()
    for role in roles:
        raw_name = getattr(role, "name", role)
        normalized = normalize_role_name(raw_name)
        if normalized in ALLOWED_SYSTEM_ROLES:
            role_names.add(normalized)
    return role_names


def get_user_permission_names(user: Any) -> set[str]:
    """Safely extract canonical permission names granted across loaded user roles."""
    if user is None:
        return set()
    state = sa_inspect(user, raiseerr=False)
    if state is not None and "roles" in state.unloaded:
        return set()
    roles = getattr(user, "roles", None)
    if not roles:
        return set()

    permission_names: set[str] = set()
    for role in roles:
        role_state = sa_inspect(role, raiseerr=False)
        if role_state is not None and "permissions" in role_state.unloaded:
            continue
        permissions = getattr(role, "permissions", None) or ()
        for perm in permissions:
            raw_name = getattr(perm, "name", perm)
            normalized = normalize_permission_name(raw_name)
            if normalized in ALLOWED_SYSTEM_PERMISSIONS:
                permission_names.add(normalized)
    return permission_names


def has_role(user: Any, role: SystemRole | str) -> bool:
    """Return True if the user holds the specified canonical system role."""
    normalized_target = normalize_role_name(role)
    if normalized_target not in ALLOWED_SYSTEM_ROLES:
        return False
    return normalized_target in get_user_role_names(user)


def has_any_role(user: Any, *roles: SystemRole | str) -> bool:
    """Return True if the user holds at least one valid specified system role."""
    allowed_targets = {
        normalized
        for role in roles
        if (normalized := normalize_role_name(role)) in ALLOWED_SYSTEM_ROLES
    }
    if not allowed_targets:
        return False
    return bool(allowed_targets.intersection(get_user_role_names(user)))


def is_admin(user: Any) -> bool:
    """Return True strictly when user holds the ADMIN role."""
    return has_role(user, SystemRole.ADMIN)


def is_student(user: Any) -> bool:
    """Return True when user holds the STUDENT role."""
    return has_role(user, SystemRole.STUDENT)


def is_teacher(user: Any) -> bool:
    """Return True when user holds the TEACHER role."""
    return has_role(user, SystemRole.TEACHER)


def is_standard_user(user: Any) -> bool:
    """Return True when user holds STUDENT, TEACHER, or legacy USER role."""
    return has_any_role(
        user,
        SystemRole.STUDENT,
        SystemRole.TEACHER,
        SystemRole.USER,
    )


def has_authenticated_role(user: Any) -> bool:
    """Return True when user holds any valid platform role."""
    return has_any_role(
        user,
        SystemRole.STUDENT,
        SystemRole.TEACHER,
        SystemRole.USER,
        SystemRole.ADMIN,
    )


def has_permission(user: Any, permission: SystemPermission | str) -> bool:
    """Return True if user holds the specified permission via assigned roles."""
    normalized_target = normalize_permission_name(permission)
    if normalized_target not in ALLOWED_SYSTEM_PERMISSIONS:
        return False
    return normalized_target in get_user_permission_names(user)


def has_all_permissions(user: Any, *permissions: SystemPermission | str) -> bool:
    """Return True if user holds every specified valid permission."""
    if not permissions:
        return False
    required_targets: set[str] = set()
    for permission in permissions:
        normalized = normalize_permission_name(permission)
        if normalized not in ALLOWED_SYSTEM_PERMISSIONS:
            return False
        required_targets.add(normalized)
    return required_targets.issubset(get_user_permission_names(user))


def can_manage_course(user: Any, course: Any) -> bool:
    """Return True if user is ADMIN or TEACHER creator/owner of the course."""
    if is_admin(user):
        return True
    if not is_teacher(user) or user is None or course is None:
        return False
    user_id = getattr(user, "id", None)
    return user_id is not None and getattr(course, "creator_id", None) == user_id


def can_manage_class(user: Any, class_: Any) -> bool:
    """Return True if user is ADMIN, or TEACHER who is instructor/course owner."""
    if is_admin(user):
        return True
    if not is_teacher(user) or user is None or class_ is None:
        return False
    user_id = getattr(user, "id", None)
    if user_id is None:
        return False
    if getattr(class_, "teacher_id", None) == user_id:
        return True
    course = getattr(class_, "course", None)
    return course is not None and getattr(course, "creator_id", None) == user_id


def can_manage_assessment(user: Any, assessment: Any) -> bool:
    """Return True if user is ADMIN or TEACHER creator/course owner/instructor."""
    if is_admin(user):
        return True
    if not is_teacher(user) or user is None or assessment is None:
        return False
    user_id = getattr(user, "id", None)
    if user_id is None:
        return False
    if getattr(assessment, "creator_id", None) == user_id:
        return True
    course = getattr(assessment, "course", None)
    if course is not None and getattr(course, "creator_id", None) == user_id:
        return True
    class_ = getattr(assessment, "class_", None)
    return class_ is not None and getattr(class_, "teacher_id", None) == user_id


def assert_course_ownership(
    course: Any,
    user: Any,
    *,
    message: str = "You do not have permission to modify this course",
    code: str = "COURSE_ACCESS_DENIED",
) -> None:
    """Raise ForbiddenError unless user is course creator or system ADMIN."""
    if not can_manage_course(user, course):
        raise ForbiddenError(message=message, code=code)


def assert_class_ownership(
    class_: Any,
    user: Any,
    *,
    message: str = "You do not have permission to manage this class",
    code: str = "CLASS_ACCESS_DENIED",
) -> None:
    """Raise ForbiddenError unless user is instructor, course owner, or ADMIN."""
    if not can_manage_class(user, class_):
        raise ForbiddenError(message=message, code=code)


__all__ = [
    "ADMIN_PERMISSIONS",
    "ALLOWED_SYSTEM_PERMISSIONS",
    "ALLOWED_SYSTEM_ROLES",
    "DEFAULT_USER_PERMISSIONS",
    "STUDENT_PERMISSIONS",
    "TEACHER_PERMISSIONS",
    "SystemPermission",
    "SystemRole",
    "assert_class_ownership",
    "assert_course_ownership",
    "can_manage_assessment",
    "can_manage_class",
    "can_manage_course",
    "get_user_permission_names",
    "get_user_role_names",
    "has_all_permissions",
    "has_any_role",
    "has_authenticated_role",
    "has_permission",
    "has_role",
    "is_admin",
    "is_standard_user",
    "is_student",
    "is_teacher",
    "is_valid_permission",
    "is_valid_role",
    "normalize_permission_name",
    "normalize_role_name",
    "validate_permission_name",
    "validate_role_name",
]
