"""Pydantic schemas for Phase 03 / Phase 11 Administrative Governance APIs."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.auth import User


class AdminUserItem(BaseModel):
    """Safe administrative view of a platform user account without credentials."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str | None = None
    roles: list[str] = Field(default_factory=list)
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    @classmethod
    def from_entity(cls, user: User) -> "AdminUserItem":
        """Construct AdminUserItem safely from a SQLAlchemy User entity."""
        role_names = sorted({role.name for role in user.roles}) if user.roles else []
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            roles=role_names,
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


class AdminAiPolicyConfigResponse(BaseModel):
    """Read-only snapshot of active startup AI adaptive and monitoring policies."""

    mutable_at_runtime: bool = False
    engine_mode: str
    gemini_enabled: bool
    gemini_model: str
    mastery_advanced_threshold_percent: float
    mastery_intermediate_threshold_percent: float
    struggle_score_threshold_percent: float
    high_struggle_score_threshold_percent: float
    proficient_mastery_score: float
    developing_mastery_score: float
    struggling_mastery_score: float
    recency_half_life_days: float
    monitoring_retention_days: int
    monitoring_telemetry_throttle_seconds: float
    monitoring_face_absence_threshold_seconds: float
    monitoring_attention_diverted_threshold_seconds: float
    observational_only_invariant: bool = True
