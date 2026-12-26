"""Health and readiness endpoints for orchestrator probes (Kubernetes / Docker)."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from backend.app.core.config import Settings, get_settings
from backend.app.db.session import check_database_health
from backend.app.infrastructure.redis import RedisService, get_redis_service
from backend.app.infrastructure.storage import StorageService, get_storage_service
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
    description=(
        "Check whether the application and all required subsystems are ready to serve."
    ),
    responses={
        200: {"description": "Application ready or operating in degraded mode"},
        503: {"description": "Primary database or critical dependency unavailable"},
    },
)
async def get_ready(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    redis_service: Annotated[RedisService, Depends(get_redis_service)],
    storage_service: Annotated[StorageService, Depends(get_storage_service)],
) -> ReadyResponse:
    """Readiness probe reporting component initialization and connectivity status."""
    # Execute subsystem connectivity probes concurrently
    db_task = check_database_health(timeout_seconds=3.0, settings=settings)
    redis_task = redis_service.health_check(timeout_seconds=3.0)
    storage_task = storage_service.health_check(timeout_seconds=3.0)

    db_res, redis_res, storage_res = await asyncio.gather(
        db_task, redis_task, storage_task
    )

    db_ok, db_lat, db_msg = db_res
    redis_ok, redis_lat, redis_msg = redis_res
    storage_ok, storage_lat, storage_msg = storage_res

    components: dict[str, ReadyComponentStatus] = {
        "application": ReadyComponentStatus(
            status="ready",
            message="Application core initialized",
        ),
        "database": ReadyComponentStatus(
            status="ready" if db_ok else "unhealthy",
            latency_ms=db_lat,
            message=db_msg,
        ),
        "redis": ReadyComponentStatus(
            status="ready" if redis_ok else "unavailable",
            latency_ms=redis_lat,
            message=redis_msg,
        ),
        "storage": ReadyComponentStatus(
            status="ready" if storage_ok else "unavailable",
            latency_ms=storage_lat,
            message=storage_msg,
        ),
    }

    # Primary dependency policy: PostgreSQL outage triggers HTTP 503
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        overall_status = "not_ready"
    elif not redis_ok or not storage_ok:
        overall_status = "degraded"
    else:
        overall_status = "ready"

    return ReadyResponse(
        status=overall_status,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        components=components,
    )
