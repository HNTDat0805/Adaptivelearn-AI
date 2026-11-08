"""Central API Version 1 Router aggregating all v1 sub-routers."""

from fastapi import APIRouter

from backend.app.api.v1.endpoints import (
    adaptive,
    admin,
    assessments,
    auth,
    classes,
    content,
    courses,
    health,
    lessons,
    monitoring,
    questions,
    root,
    student,
    teacher,
)

api_v1_router = APIRouter()

# Register system and metadata endpoints
api_v1_router.include_router(root.router)
api_v1_router.include_router(health.router)
api_v1_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_v1_router.include_router(admin.router, prefix="/admin", tags=["admin"])

# Register Course and Learning Management endpoints
api_v1_router.include_router(courses.router, prefix="/courses", tags=["courses"])
api_v1_router.include_router(classes.router, prefix="/classes", tags=["classes"])
api_v1_router.include_router(lessons.router, prefix="/lessons", tags=["lessons"])
api_v1_router.include_router(content.router, tags=["content"])

# Register Assessment System endpoints
api_v1_router.include_router(questions.router, prefix="/questions", tags=["questions"])
api_v1_router.include_router(
    assessments.router, prefix="/assessments", tags=["assessments"]
)
api_v1_router.include_router(assessments.attempts_router, tags=["attempts"])

# Register Student Learning Experience endpoints
api_v1_router.include_router(student.router, prefix="/student", tags=["student"])

# Register Adaptive Learning Engine endpoints
api_v1_router.include_router(adaptive.router, prefix="/adaptive", tags=["adaptive"])

# Register Phase 9 AI Observational Monitoring endpoints
api_v1_router.include_router(
    monitoring.router, prefix="/monitoring", tags=["monitoring"]
)

# Register Phase 10 Teacher Intelligence endpoints
api_v1_router.include_router(teacher.router, prefix="/teacher", tags=["teacher"])
