"""Central API Version 1 Router aggregating all v1 sub-routers."""

from fastapi import APIRouter

from backend.app.api.v1.endpoints import health, root

api_v1_router = APIRouter()

# Register system and metadata endpoints
api_v1_router.include_router(root.router)
api_v1_router.include_router(health.router)
