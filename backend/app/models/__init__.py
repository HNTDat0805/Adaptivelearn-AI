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

__all__ = [
    "User",
    "Role",
    "Permission",
    "UserRole",
    "RolePermission",
    "SystemRole",
    "SystemPermission",
]
