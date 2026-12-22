import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  ChevronRight,
  ClipboardCheck,
  PlayCircle,
  UserPlus,
  Video,
} from "lucide-react"

import { AssessmentsService, StudentService } from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  ErrorStateCard,
  KpiMetricCard,
  MasteryIndicator,
  PageHeader,
  SectionHeader,
  StatusBadge,
} from "@/components/DesignSystem/AdaptivePrimitives"
import {
  filterAssessmentsForEnrolledCourses,
  getAssessmentTypeLabel,
  indexAttemptsByAssessmentId,
  StudentAssessmentCard,
} from "@/components/Student/StudentAssessmentCard"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"
import { ClassroomService } from "@/services/classroomService"

export const Route = createFileRoute("/_layout/")({
  component: LearningDashboardPage,
  head: () => ({
    meta: [
      {
        title: "Bảng điều khiển học tập - eduFocus",
      },
    ],
  }),
})

function LearningDashboardPageContent() {
  const { user } = useAuth()

  const {
    data: dashboard,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["studentDashboard"],
    queryFn: async () => {
      const res =
        await StudentService.getStudentDashboardApiV1StudentDashboardGet()
      return res.data
    },
  })

  const { data: studentClassroomsData } = useQuery({
    queryKey: ["classroomSessions", "student"],
    queryFn: () => ClassroomService.listSessions({ scope: "student" }),
    enabled: Boolean(dashboard?.courses && dashboard.courses.length > 0),
  })

  const { data: availableAssessmentsData } = useQuery({
    queryKey: ["studentAvailableAssessments", "dashboard"],
    enabled: Boolean(dashboard?.courses && dashboard.courses.length > 0),
    retry: false,
    queryFn: async () => {
      try {
        const res = await AssessmentsService.listAssessmentsApiV1AssessmentsGet(
          {
            query: { page_size: 50 },
          },
        )
        return res.data
      } catch {
        return {
          items: [],
          pagination: { page: 1, page_size: 50, total: 0, pages: 0 },
        }
      }
    },
  })

  const liveOrUpcomingRoom = (studentClassroomsData?.items ?? []).find(
    (s) =>
      s.status === "LIVE" || s.status === "LOBBY" || s.status === "SCHEDULED",
  )

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="space-y-2 border-b border-border pb-4">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-4 w-80" />
        </div>
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-56 rounded-xl" />
      </div>
    )
  }

  if (isError || !dashboard) {
    return (
      <Card>
        <ErrorStateCard
          title="Không thể tải bảng điều khiển"
          message="Đã xảy ra lỗi khi kết nối tới dữ liệu học tập của bạn. Vui lòng kiểm tra kết nối và thử lại."
          onRetry={() => refetch()}
          retryLabel="Thử lại"
        />
      </Card>
    )
  }

  const courses = dashboard.courses ?? []
  const recentLessons = dashboard.recent_lessons ?? []
  const allRecentAssessments = dashboard.recent_assessments ?? []
  const recentAssessments = allRecentAssessments.slice(0, 3)
  const learnerName =
    user?.full_name || user?.email?.split("@")[0] || "Người học"

  const courseById = new Map(courses.map((c) => [c.course_id, c]))
  const attemptsByAssessment = indexAttemptsByAssessmentId(allRecentAssessments)

  const enrolledAssessments = filterAssessmentsForEnrolledCourses(
    (availableAssessmentsData?.items ?? []).filter(
      (item) => item.status === "PUBLISHED",
    ),
    courses,
  )

  const assessmentCountByCourse = new Map<string, number>()
  for (const item of enrolledAssessments) {
    assessmentCountByCourse.set(
      item.course_id,
      (assessmentCountByCourse.get(item.course_id) ?? 0) + 1,
    )
  }

  const prioritizedAssessments = [...enrolledAssessments]
    .sort((a, b) => {
      const aState = attemptsByAssessment.get(a.id)
      const bState = attemptsByAssessment.get(b.id)
      const aScore = aState?.inProgressAttempt
        ? 0
        : (aState?.usedAttempts ?? 0) < (a.max_attempts ?? 1)
          ? 1
          : 2
      const bScore = bState?.inProgressAttempt
        ? 0
        : (bState?.usedAttempts ?? 0) < (b.max_attempts ?? 1)
          ? 1
          : 2
      return aScore - bScore
    })
    .slice(0, 4)

  const continueCandidate =
    courses.find(
      (c) =>
        (c.next_lesson_id || c.last_accessed_lesson_id) &&
        (c.progress_percentage ?? 0) < 100,
    ) ||
    courses.find((c) => (c.progress_percentage ?? 0) < 100) ||
    courses[0]

  const resumeLessonId =
    continueCandidate?.next_lesson_id ||
    continueCandidate?.last_accessed_lesson_id

  const continueLessonTitle = continueCandidate?.last_accessed_lesson_id
    ? recentLessons.find(
        (l) => l.lesson_id === continueCandidate.last_accessed_lesson_id,
      )?.lesson_title
    : undefined

  const totalLessonsCount = courses.reduce(
    (sum, c) => sum + (c.total_lessons ?? 0),
    0,
  )
  const completedLessonsCount = courses.reduce(
    (sum, c) => sum + (c.completed_lessons ?? 0),
    0,
  )
  const avgProgressPercent =
    courses.length > 0
      ? Math.round(
          courses.reduce((sum, c) => sum + (c.progress_percentage ?? 0), 0) /
            courses.length,
        )
      : 0
  const pendingAssessmentsCount = enrolledAssessments.filter((item) => {
    const state = attemptsByAssessment.get(item.id)
    return (
      Boolean(state?.inProgressAttempt) ||
      (state?.usedAttempts ?? 0) < (item.max_attempts ?? 1)
    )
  }).length

  return (
    <div className="mx-auto max-w-5xl space-y-7">
      <PageHeader
        title={`Chào mừng trở lại, ${learnerName}!`}
        description={
          courses.length > 0
            ? "Mọi bài học, bài kiểm tra và lớp học của bạn được gom gọn ngay bên dưới."
            : "Tham gia một lớp học để mở bài giảng và bài kiểm tra trực tuyến."
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {courses.length > 0 && (
              <Link to="/user/assessments">
                <Button size="sm" variant="outline" className="gap-1.5">
                  <ClipboardCheck className="size-4" aria-hidden="true" />
                  Tất cả bài kiểm tra
                  {enrolledAssessments.length > 0 && (
                    <Badge
                      variant="secondary"
                      className="ml-0.5 px-1.5 py-0 text-[10px] font-semibold"
                    >
                      {enrolledAssessments.length}
                    </Badge>
                  )}
                </Button>
              </Link>
            )}
            <Link to="/user/courses" search={{ join: "1" } as never}>
              <Button
                size="sm"
                variant={courses.length > 0 ? "outline" : "default"}
                className="gap-1.5"
              >
                <UserPlus className="size-4" aria-hidden="true" />
                Tham gia lớp học
              </Button>
            </Link>
          </div>
        }
      />

      {/* Compact Learning Pulse */}
      {courses.length > 0 && (
        <div
          data-testid="student-learning-pulse"
          className="grid grid-cols-1 gap-3 sm:grid-cols-3"
        >
          <KpiMetricCard
            label="Lớp đang học"
            value={courses.length}
            subtext={`${completedLessonsCount}/${totalLessonsCount} bài đã hoàn thành`}
          />
          <KpiMetricCard
            label="Tiến độ trung bình"
            value={`${avgProgressPercent}%`}
            subtext="Trên toàn bộ lớp đã tham gia"
            tone={avgProgressPercent >= 80 ? "success" : "learning"}
          />
          <KpiMetricCard
            label="Bài kiểm tra cần làm"
            value={pendingAssessmentsCount}
            subtext={`${enrolledAssessments.length} bài đang mở`}
          />
        </div>
      )}

      {/* Group 1: Immediate Actionable Tasks (Live classroom, Continue lesson, Available assessments) */}
      <div className="space-y-4">
        {liveOrUpcomingRoom && (
          <Card className="p-4 border-primary/35 bg-primary-soft/60 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0 space-y-0.5">
              <p className="text-xs font-medium text-primary flex items-center gap-1.5">
                <Video className="size-3.5" aria-hidden="true" />
                {liveOrUpcomingRoom.status === "LIVE"
                  ? "Buổi học trực tuyến đang diễn ra"
                  : "Buổi học trực tuyến sắp diễn ra"}{" "}
                · {liveOrUpcomingRoom.class_name}
              </p>
              <p className="truncate text-sm font-semibold text-foreground">
                {liveOrUpcomingRoom.title}
              </p>
            </div>
            <Link
              to="/classroom/$sessionId"
              params={{ sessionId: liveOrUpcomingRoom.id }}
              className="shrink-0"
            >
              <Button size="sm" className="gap-1.5">
                <Video className="size-4" aria-hidden="true" />
                Vào phòng học
              </Button>
            </Link>
          </Card>
        )}

        {continueCandidate && (
          <Card className="relative gap-4 overflow-hidden border-primary/25 bg-card p-5 pl-6 before:absolute before:inset-y-0 before:left-0 before:w-1 before:bg-primary">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0 space-y-1">
                <p className="text-xs font-medium text-primary">
                  Tiếp tục học · {continueCandidate.class_name}
                </p>
                <h2 className="truncate text-lg font-semibold tracking-tight text-foreground">
                  {continueCandidate.course_title}
                </h2>
                {continueLessonTitle && (
                  <p className="truncate text-sm text-muted-foreground">
                    Bài gần nhất: {continueLessonTitle}
                  </p>
                )}
              </div>
              {resumeLessonId ? (
                <Link
                  to="/courses/$courseId/lessons/$lessonId"
                  params={{
                    courseId: continueCandidate.course_id,
                    lessonId: resumeLessonId,
                  }}
                  className="shrink-0"
                >
                  <Button className="w-full gap-2 sm:w-auto">
                    <PlayCircle className="size-4" aria-hidden="true" />
                    Học tiếp
                  </Button>
                </Link>
              ) : (
                <Link
                  to="/courses/$courseId"
                  params={{ courseId: continueCandidate.course_id }}
                  className="shrink-0"
                >
                  <Button className="w-full gap-2 sm:w-auto">
                    <PlayCircle className="size-4" aria-hidden="true" />
                    Mở lớp học
                  </Button>
                </Link>
              )}
            </div>
            <MasteryIndicator
              label="Tiến độ lớp học"
              value={continueCandidate.progress_percentage ?? 0}
              tone={
                (continueCandidate.progress_percentage ?? 0) === 100
                  ? "success"
                  : "learning"
              }
              meta={`${continueCandidate.completed_lessons}/${continueCandidate.total_lessons} bài`}
            />
          </Card>
        )}

        {courses.length > 0 && (
          <section
            data-testid="student-available-assessments"
            className="space-y-3"
            aria-label="Bài kiểm tra & Kỳ thi hiện có"
          >
            <SectionHeader
              title={
                enrolledAssessments.length > 0
                  ? `Bài kiểm tra & Kỳ thi hiện có (${enrolledAssessments.length})`
                  : "Bài kiểm tra & Kỳ thi hiện có"
              }
              description="Chọn bài kiểm tra bên dưới để xem quy chế và bấm Bắt đầu làm bài."
              action={
                <Link
                  to="/user/assessments"
                  className="inline-flex items-center gap-1 text-xs font-medium text-primary hover:underline"
                >
                  Xem trung tâm kiểm tra
                  <ArrowRight className="size-3.5" aria-hidden="true" />
                </Link>
              }
            />

            {prioritizedAssessments.length > 0 ? (
              <div className="grid gap-3 md:grid-cols-2">
                {prioritizedAssessments.map((item) => {
                  const enrolled = courseById.get(item.course_id)
                  const stats = attemptsByAssessment.get(item.id)
                  return (
                    <StudentAssessmentCard
                      key={item.id}
                      assessment={item}
                      courseTitle={enrolled?.course_title}
                      cohortName={enrolled?.class_name}
                      latestAttempt={stats?.latestAttempt}
                      inProgressAttempt={stats?.inProgressAttempt}
                      usedAttempts={stats?.usedAttempts}
                      compact
                    />
                  )
                })}
              </div>
            ) : (
              <Card className="border-dashed p-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div className="space-y-0.5">
                  <p className="text-sm font-medium text-foreground">
                    Hiện chưa có bài kiểm tra nào được giảng viên mở cho lớp của
                    bạn
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Khi giảng viên giao bài kiểm tra hoặc bài tập cho lớp của
                    bạn, bài sẽ xuất hiện trực tiếp tại đây và trong mục Đánh
                    giá → Bài kiểm tra.
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  asChild
                  className="shrink-0"
                >
                  <Link to="/user/assessments">Mở trang Bài kiểm tra</Link>
                </Button>
              </Card>
            )}
          </section>
        )}
      </div>

      {/* Group 2: Enrolled Classes */}
      <section className="space-y-3" aria-label="Lớp đang học">
        <SectionHeader
          title="Lớp đang học"
          description="Mở lớp học để xem đề cương bài giảng và tất cả bài kiểm tra của lớp."
          action={
            courses.length > 0 ? (
              <Link
                to="/courses"
                className="text-xs font-medium text-primary hover:underline"
              >
                Tất cả lớp học
              </Link>
            ) : undefined
          }
        />

        {courses.length === 0 ? (
          <Card className="border-dashed">
            <EmptyStateCard
              icon={BookOpen}
              title="Chưa tham gia lớp học nào"
              description="Nhấn Tham gia lớp học và nhập mã lớp do giảng viên cung cấp để bắt đầu."
            />
          </Card>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {courses.map((course) => {
              const courseAssessmentCount =
                assessmentCountByCourse.get(course.course_id) ?? 0
              return (
                <Card
                  key={`${course.course_id}-${course.class_id}`}
                  className="p-0 overflow-hidden hover:border-primary/40 transition-colors duration-150"
                >
                  <Link
                    to="/courses/$courseId"
                    params={{ courseId: course.course_id }}
                    className="group flex flex-col gap-3 p-4 focus-visible:bg-primary-soft/60 focus-visible:outline-none"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-foreground group-hover:text-primary transition-colors">
                          {course.course_title}
                        </p>
                        <p className="truncate text-xs text-muted-foreground">
                          {course.class_name}
                        </p>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        {courseAssessmentCount > 0 && (
                          <Badge
                            variant="secondary"
                            className="text-[10px] font-medium"
                          >
                            {courseAssessmentCount} bài kiểm tra
                          </Badge>
                        )}
                        <ChevronRight
                          className="size-4 text-subtle transition-transform group-hover:translate-x-0.5"
                          aria-hidden="true"
                        />
                      </div>
                    </div>
                    <MasteryIndicator
                      label="Tiến độ"
                      value={course.progress_percentage ?? 0}
                      tone={
                        (course.progress_percentage ?? 0) === 100
                          ? "success"
                          : "learning"
                      }
                      meta={`${course.completed_lessons}/${course.total_lessons} bài`}
                    />
                  </Link>
                </Card>
              )
            })}
          </div>
        )}

        {courses.length > 0 && (
          <p className="text-xs text-muted-foreground">
            Xem lại bài đã học tại{" "}
            <Link
              to="/history"
              className="font-medium text-primary hover:underline"
            >
              Lịch sử học tập
            </Link>{" "}
            hoặc{" "}
            <Link
              to="/user/analytics"
              className="font-medium text-primary hover:underline"
            >
              Phân tích học tập
            </Link>
            .
          </p>
        )}
      </section>

      {/* Group 3: Recent Assessment Results */}
      {recentAssessments.length > 0 && (
        <section className="space-y-3" aria-label="Kết quả gần đây">
          <SectionHeader
            title="Kết quả gần đây"
            action={
              <Link
                to="/history"
                className="text-xs font-medium text-primary hover:underline"
              >
                Tất cả kết quả
              </Link>
            }
          />
          <Card className="gap-0 divide-y divide-border overflow-hidden py-0">
            {recentAssessments.map((item) => {
              const targetTo =
                item.status === "IN_PROGRESS"
                  ? "/assessments/$assessmentId/attempt/$attemptId"
                  : "/assessments/$assessmentId/result/$attemptId"
              return (
                <Link
                  key={item.attempt_id}
                  to={targetTo}
                  params={{
                    assessmentId: item.assessment_id,
                    attemptId: item.attempt_id,
                  }}
                  className="group flex items-center justify-between gap-4 px-4 py-3 transition-colors hover:bg-primary-soft/60"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <p className="truncate text-sm font-medium text-foreground">
                        {item.assessment_title}
                      </p>
                      <Badge variant="outline" className="text-[10px]">
                        {getAssessmentTypeLabel(item.assessment_type)}
                      </Badge>
                      {item.status === "IN_PROGRESS" ? (
                        <StatusBadge
                          status="IN_PROGRESS"
                          className="text-[10px]"
                        />
                      ) : item.passed ? (
                        <StatusBadge status="PASSED" className="text-[10px]" />
                      ) : (
                        <Badge
                          variant="outline"
                          className="bg-surface-secondary text-foreground border-border text-[10px]"
                        >
                          Đã chấm
                        </Badge>
                      )}
                    </div>
                    <p className="truncate text-xs text-muted-foreground">
                      {item.course_title} · Lần {item.attempt_number}
                      {typeof item.percentage === "number"
                        ? ` · ${Math.round(item.percentage)}%`
                        : ""}
                    </p>
                  </div>
                  <span className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-primary">
                    {item.status === "IN_PROGRESS"
                      ? "Tiếp tục làm"
                      : "Xem kết quả"}
                    <ChevronRight
                      className="size-4 transition-transform group-hover:translate-x-0.5"
                      aria-hidden="true"
                    />
                  </span>
                </Link>
              )
            })}
          </Card>
        </section>
      )}
    </div>
  )
}

function LearningDashboardPage() {
  return (
    <StudentRouteGuard>
      <LearningDashboardPageContent />
    </StudentRouteGuard>
  )
}

export default LearningDashboardPage
