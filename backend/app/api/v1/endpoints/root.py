"""API Root information and metadata endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, status

from backend.app.core.config import Settings, get_settings
from backend.app.schemas.health import RootResponse

router = APIRouter(tags=["API Root"])


@router.get(
    "/",
    response_model=RootResponse,
    status_code=status.HTTP_200_OK,
    summary="API v1 Metadata",
    description="Retrieve API version, status, and environment metadata.",
)
async def get_api_root(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RootResponse:
    """Return API version and operational status metadata."""
    return RootResponse(
        name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        status="operational",
        docs_url="/docs",
    )
