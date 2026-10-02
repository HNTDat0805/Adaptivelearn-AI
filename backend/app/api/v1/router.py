"""Central API Version 1 Router aggregating all v1 sub-routers."""

from fastapi import APIRouter

from backend.app.api.v1.endpoints import (
    auth,
    classes,
    content,
    courses,
    health,
    lessons,
    root,
)

api_v1_router = APIRouter()

# Register system and metadata endpoints
api_v1_router.include_router(root.router)
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# Register Course and Learning Management endpoints
api_v1_router.include_router(courses.router, prefix="/courses", tags=["courses"])
api_v1_router.include_router(classes.router, prefix="/classes", tags=["classes"])
api_v1_router.include_router(lessons.router, prefix="/lessons", tags=["lessons"])
api_v1_router.include_router(content.router, tags=["content"])
