"""Health and readiness endpoints for orchestrator probes (Kubernetes / Docker)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.app.core.config import Settings, get_settings
from backend.app.schemas.health import (
    HealthResponse,
    ReadyComponentStatus,
    ReadyResponse,
)

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness Probe",
    description="Check whether the application process is running and alive.",
)
async def get_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Liveness probe returning application runtime status."""
    return HealthResponse(
        status="healthy",
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
    )


@router.get(
    "/ready",
    response_model=ReadyResponse,
    status_code=status.HTTP_200_OK,
    summary="Readiness Probe",
    description="Check whether the application is initialized and ready to serve.",
)
async def get_ready(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ReadyResponse:
    """Readiness probe reporting component initialization status."""
    # In Phase 1, core application readiness is validated.
    # Future phases will add database/cache connectivity checks.
    components = {
        "application": ReadyComponentStatus(
            status="ready",
            message="Application core initialized and ready to serve traffic",
        )
    }
    return ReadyResponse(
        status="ready",
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        components=components,
    )
