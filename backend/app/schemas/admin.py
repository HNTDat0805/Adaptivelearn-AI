"""Pydantic schemas for Phase 03 / Phase 11 Administrative Governance APIs."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from backend.app.core.authorization import (
    ALLOWED_SYSTEM_PERMISSIONS,
    ALLOWED_SYSTEM_ROLES,
    get_user_permission_names,
    get_user_role_names,
)
from backend.app.core.security import MAX_PASSWORD_BYTES
from backend.app.models.auth import Role, User

ALLOWED_ROLE_VALUES = ALLOWED_SYSTEM_ROLES
ALLOWED_PERMISSION_VALUES = ALLOWED_SYSTEM_PERMISSIONS


class AdminUserItem(BaseModel):
    """Safe administrative view of a platform user account without credentials."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None = None
    roles: list[str] = Field(default_factory=list)
    permissions: list[str] = Field(default_factory=list)
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, user: User) -> "AdminUserItem":
        """Construct AdminUserItem safely from a SQLAlchemy User entity."""
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            roles=sorted(get_user_role_names(user)),
            permissions=sorted(get_user_permission_names(user)),
            is_active=user.is_active,
            is_verified=user.is_verified,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )


class AdminUserListResponse(BaseModel):
    """Paginated response for administrative user directory queries."""

    items: list[AdminUserItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class AdminUserCreateRequest(BaseModel):
    """Payload schema for administrative user account creation."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(
        ...,
        min_length=8,
        max_length=MAX_PASSWORD_BYTES,
        description="Initial password meeting minimum 8 characters requirement.",
    )
    full_name: str | None = Field(default=None, max_length=255)
    roles: list[str] = Field(default_factory=lambda: ["STUDENT"])
    is_active: bool = True

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: list[str]) -> list[str]:
        """Ensure only valid system roles are assigned."""
        if not v:
            raise ValueError("At least one valid role must be assigned")
        normalized: list[str] = []
        for role_str in v:
            upper_role = role_str.strip().upper()
            if upper_role not in ALLOWED_ROLE_VALUES:
                raise ValueError(f"Invalid system role '{role_str}'.")
            if upper_role not in normalized:
                normalized.append(upper_role)
        return normalized


class AdminUserUpdateRequest(BaseModel):
    """Payload schema for administrative updates to user accounts."""

    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=255)
    email: EmailStr | None = None
    new_password: str | None = Field(
        default=None,
        min_length=8,
        max_length=MAX_PASSWORD_BYTES,
    )
    roles: list[str] | None = None
    is_active: bool | None = None

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, v: list[str] | None) -> list[str] | None:
        """Ensure only valid system roles (USER, ADMIN) are accepted."""
        if v is None:
            return None
        if not v:
            raise ValueError("At least one valid role (USER or ADMIN) must be assigned")
        normalized: list[str] = []
        for role_str in v:
            upper_role = role_str.strip().upper()
            if upper_role not in ALLOWED_ROLE_VALUES:
                raise ValueError(
                    f"Invalid system role '{role_str}'. "
                    "Only USER and ADMIN are permitted."
                )
            if upper_role not in normalized:
                normalized.append(upper_role)
        return normalized


class AdminRoleItem(BaseModel):
    """Representation of a system role and its granted permissions."""

    name: str
    description: str | None = None
    permissions: list[str] = Field(default_factory=list)

    @classmethod
    def from_entity(cls, role: Role) -> "AdminRoleItem":
        """Construct AdminRoleItem from a Role ORM entity."""
        perms = sorted({p.name for p in role.permissions}) if role.permissions else []
        return cls(
            name=role.name,
            description=role.description,
            permissions=perms,
        )


class AdminRolesListResponse(BaseModel):
    """Response listing system roles and the full permission catalog."""

    roles: list[AdminRoleItem]
    available_permissions: list[str]


class AdminRolePermissionsUpdateRequest(BaseModel):
    """Request payload to update permissions assigned to a system role."""

    model_config = ConfigDict(extra="forbid")

    permissions: list[str]

    @field_validator("permissions")
    @classmethod
    def validate_permissions(cls, v: list[str]) -> list[str]:
        """Validate all requested permissions against SystemPermission."""
        normalized: list[str] = []
        for perm_str in v:
            clean = perm_str.strip()
            if clean not in ALLOWED_PERMISSION_VALUES:
                raise ValueError(f"Unknown permission '{perm_str}'")
            if clean not in normalized:
                normalized.append(clean)
        return sorted(normalized)


class AdminAiPolicyConfigResponse(BaseModel):
    """Read-only snapshot of active startup AI attention monitoring policies."""

    mutable_at_runtime: bool = False
    engine_mode: str
    gemini_enabled: bool
    gemini_model: str
    gemini_analysis_enabled: bool = False
    gemini_request_timeout_seconds: float = 10.0
    gemini_analysis_interval_seconds: float = 60.0
    gemini_max_input_size_bytes: int = 32768
    mediapipe_enabled: bool = True
    mediapipe_processing_fps: float = 2.0
    monitoring_retention_days: int
    monitoring_telemetry_throttle_seconds: float
    monitoring_face_absence_threshold_seconds: float
    monitoring_attention_diverted_threshold_seconds: float
    observational_only_invariant: bool = True


class AdminAuditLogItem(BaseModel):
    """Structured platform security and governance audit log entry."""

    id: uuid.UUID
    actor_user_id: uuid.UUID | None = None
    actor_email: str | None = None
    session_id: uuid.UUID | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    audit_metadata: dict[str, Any] | None = None
    created_at: datetime


class AdminAuditLogsListResponse(BaseModel):
    """Paginated response of platform audit logs."""

    items: list[AdminAuditLogItem]
    total: int
    page: int
    page_size: int


class AdminRetentionPurgeResponse(BaseModel):
    """Summary of records purged under DATA_RETENTION_* policies."""

    audit_logs_purged: int
    expired_attempts_purged: int
    dropped_enrollments_purged: int
    monitoring_sessions_purged: int
    executed_at: datetime
