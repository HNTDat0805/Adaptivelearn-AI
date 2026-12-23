import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from backend.app.api.deps import (
    get_analytics_service,
    get_assessment_service,
    get_course_service,
    get_current_user,
    require_role_and_permissions,
)
from backend.app.core.authorization import SystemPermission, SystemRole
from backend.app.models.auth import User
from backend.app.schemas.analytics import (
    StudentAnalyticsOverviewResponse,
    StudentCourseAnalyticsResponse,
    TimeRangeFilter,
)
from backend.app.schemas.student import (
    StudentDashboardResponse,
    StudentEnrolledCourseItem,
    StudentLearningHistoryResponse,
)
from backend.app.services.analytics_service import AnalyticsService
from backend.app.services.assessment_service import AssessmentService
from backend.app.services.course_service import CourseService

router = APIRouter()

require_student_course_read = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.ADMIN), (SystemPermission.COURSE_READ,)
)
require_student_analytics_read = require_role_and_permissions(
    (SystemRole.STUDENT, SystemRole.ADMIN), (SystemPermission.ANALYTICS_READ,)
)


@router.get(
    "/dashboard",
    response_model=StudentDashboardResponse,
    status_code=status.HTTP_200_OK,
    summary="Get personalized student dashboard",
    dependencies=[Depends(require_student_course_read)],
)
async def get_student_dashboard(
    current_user: Annotated[User, Depends(get_current_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
    assessment_service: Annotated[AssessmentService, Depends(get_assessment_service)],
) -> StudentDashboardResponse:
    """Retrieve aggregated learning dashboard metrics, courses, and recent activity."""
    # 1. Fetch enrolled courses with progress
    courses = await course_service.get_student_dashboard_courses(current_user)

    # 2. Fetch recent lesson activity
    recent_lessons = await course_service.get_student_learning_history(
        current_user, limit=5
    )

    # 3. Fetch recent assessment results
    recent_assessments = await assessment_service.get_student_assessment_history(
        current_user, limit=5
    )

    # 4. Compute completed counts directly from database (never bounded by recent limit)
    completed_lessons_count = sum(c.completed_lessons for c in courses)
    completed_assessments_count = (
        await assessment_service.count_student_completed_assessments(current_user)
    )

    # 5. Determine continue learning item
    continue_learning = recent_lessons[0] if recent_lessons else None

    return StudentDashboardResponse(
        enrolled_courses_count=len(courses),
        completed_lessons_count=completed_lessons_count,
        completed_assessments_count=completed_assessments_count,
        courses=courses,
        recent_lessons=recent_lessons,
        recent_assessments=recent_assessments,
        continue_learning=continue_learning,
    )


@router.get(
    "/courses",
    response_model=list[StudentEnrolledCourseItem],
    status_code=status.HTTP_200_OK,
    summary="List enrolled courses with learning progress",
    dependencies=[Depends(require_student_course_read)],
)
async def list_student_courses(
    current_user: Annotated[User, Depends(get_current_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
) -> list[StudentEnrolledCourseItem]:
    """Retrieve student's enrolled courses with progress percentages."""
    return await course_service.get_student_dashboard_courses(current_user)


@router.get(
    "/history",
    response_model=StudentLearningHistoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get comprehensive student learning history",
    dependencies=[Depends(require_student_course_read)],
)
async def get_student_history(
    current_user: Annotated[User, Depends(get_current_user)],
    course_service: Annotated[CourseService, Depends(get_course_service)],
    assessment_service: Annotated[AssessmentService, Depends(get_assessment_service)],
    limit: int = Query(default=50, ge=1, le=100),
) -> StudentLearningHistoryResponse:
    """Retrieve chronological history of accessed lessons and submitted assessments."""
    lessons = await course_service.get_student_learning_history(
        current_user, limit=limit
    )
    assessments = await assessment_service.get_student_assessment_history(
        current_user, limit=limit
    )
    return StudentLearningHistoryResponse(lessons=lessons, assessments=assessments)


@router.get(
    "/analytics",
    response_model=StudentAnalyticsOverviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated student learning analytics",
    dependencies=[Depends(require_student_analytics_read)],
)
async def get_student_analytics(
    current_user: Annotated[User, Depends(get_current_user)],
    analytics_service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    time_range: str = Query(
        default=TimeRangeFilter.ALL.value,
        description="Analytics time window filter (all, 7d, 30d, 90d)",
    ),
) -> StudentAnalyticsOverviewResponse:
    """Retrieve student learning analytics across all core dimensions."""
    return await analytics_service.get_student_overview_analytics(
        current_user=current_user, time_range=time_range
    )


@router.get(
    "/courses/{course_id}/analytics",
    response_model=StudentCourseAnalyticsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get course-specific student learning analytics",
    dependencies=[Depends(require_student_analytics_read)],
)
async def get_student_course_analytics(
    course_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    analytics_service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    time_range: str = Query(
        default=TimeRangeFilter.ALL.value,
        description="Analytics time window filter (all, 7d, 30d, 90d)",
    ),
) -> StudentCourseAnalyticsResponse:
    """Retrieve course-scoped learning analytics for an enrolled course."""
    return await analytics_service.get_student_course_analytics(
        course_id=course_id, current_user=current_user, time_range=time_range
    )
