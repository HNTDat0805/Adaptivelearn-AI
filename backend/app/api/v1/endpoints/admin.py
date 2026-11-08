"""Administrative API endpoints for user governance and AI policy inspection."""

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.api.deps import get_current_user, require_roles
from backend.app.core.config import Settings, get_settings
from backend.app.db.session import get_db_session
from backend.app.models.auth import Role, SystemRole, User
from backend.app.schemas.admin import (
    AdminAiPolicyConfigResponse,
    AdminUserItem,
    AdminUserListResponse,
)
from backend.app.services.adaptive_policy import AdaptivePolicy

router = APIRouter()


@router.get(
    "/users",
    response_model=AdminUserListResponse,
    status_code=status.HTTP_200_OK,
    summary="List platform users with search, role filtering, and pagination",
    dependencies=[Depends(require_roles(SystemRole.ADMIN))],
)
async def list_admin_users(
    _current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db_session)],
    page: int = Query(default=1, ge=1, description="1-indexed page number"),
    page_size: int = Query(
        default=20, ge=1, le=100, description="Maximum items per page"
    ),
    search: str | None = Query(
        default=None, description="Case-insensitive filter on email or full_name"
    ),
    role: str | None = Query(
        default=None,
        description="Optional system role filter (USER, ADMIN)",
    ),
) -> AdminUserListResponse:
    """Return paginated directory of registered platform accounts for administrators."""
    stmt = select(User).options(selectinload(User.roles))

    if search and search.strip():
        term = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                User.email.ilike(term),
                User.full_name.ilike(term),
            )
        )

    if role and role.strip() and role.strip().upper() != "ALL":
        normalized_role = role.strip().upper()
        stmt = stmt.join(User.roles).where(Role.name == normalized_role).distinct()

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = int((await db.scalar(count_stmt)) or 0)

    offset = (page - 1) * page_size
    users = list(
        (
            await db.scalars(
                stmt.order_by(User.created_at.desc(), User.email.asc())
                .offset(offset)
                .limit(page_size)
            )
        ).all()
    )

    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1

    return AdminUserListResponse(
        items=[AdminUserItem.from_entity(u) for u in users],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/ai/config",
    response_model=AdminAiPolicyConfigResponse,
    status_code=status.HTTP_200_OK,
    summary="Inspect active startup-configured AI adaptive and monitoring policies",
    dependencies=[Depends(require_roles(SystemRole.ADMIN))],
)
async def get_admin_ai_config(
    _current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminAiPolicyConfigResponse:
    """Return read-only active AI adaptive and monitoring policy thresholds."""
    policy = AdaptivePolicy()
    engine_mode = (
        f"Hybrid Deterministic + Gemini ({settings.GEMINI_MODEL})"
        if settings.GEMINI_ENABLED
        else "Deterministic Rule & Bayesian Heuristic Engine"
    )
    return AdminAiPolicyConfigResponse(
        mutable_at_runtime=False,
        engine_mode=engine_mode,
        gemini_enabled=settings.GEMINI_ENABLED,
        gemini_model=settings.GEMINI_MODEL,
        mastery_advanced_threshold_percent=settings.TEACHER_MASTERY_ADVANCED_THRESHOLD,
        mastery_intermediate_threshold_percent=settings.TEACHER_MASTERY_INTERMEDIATE_THRESHOLD,
        struggle_score_threshold_percent=settings.TEACHER_STRUGGLE_SCORE_THRESHOLD,
        high_struggle_score_threshold_percent=settings.TEACHER_HIGH_STRUGGLE_SCORE_THRESHOLD,
        proficient_mastery_score=policy.proficient_below,
        developing_mastery_score=policy.developing_below,
        struggling_mastery_score=policy.struggling_below,
        recency_half_life_days=policy.recency_half_life_days,
        monitoring_retention_days=settings.MONITORING_RETENTION_DAYS,
        monitoring_telemetry_throttle_seconds=settings.MONITORING_TELEMETRY_THROTTLE_SECONDS,
        monitoring_face_absence_threshold_seconds=settings.MONITORING_FACE_ABSENCE_THRESHOLD_SECONDS,
        monitoring_attention_diverted_threshold_seconds=settings.MONITORING_ATTENTION_DIVERTED_THRESHOLD_SECONDS,
        observational_only_invariant=True,
    )
