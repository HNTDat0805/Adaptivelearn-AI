import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  ChevronRight,
  ClipboardCheck,
  History,
  PlayCircle,
  UserPlus,
  Video,
} from "lucide-react"

import { AssessmentsService, StudentService } from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  ErrorStateCard,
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

export const Route = createFileRoute("/_layout/user/dashboard")({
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
    <div className="space-y-6">
      <PageHeader
        title={`Không gian học tập · ${learnerName}`}
        description={
          courses.length > 0
            ? "Bài học đang dở, bài kiểm tra cần làm và tiến độ từng lớp học"
            : "Tham gia một lớp học để mở bài giảng và bài kiểm tra trực tuyến"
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
                      className="ml-0.5 px-1.5 py-0 text-[10px] font-mono font-semibold tabular-nums"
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

      {/* Asymmetric 2-column workspace: main focus stage + sticky summary rail */}
      <div
        className={
          courses.length > 0
            ? "grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px] xl:grid-cols-[minmax(0,1fr)_360px] lg:items-start"
            : "grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px] lg:items-start"
        }
      >
        {/* Left Main Column */}
        <div className="min-w-0 space-y-6">
          {liveOrUpcomingRoom && (
            <Card className="p-4 border-border bg-card flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0 space-y-0.5">
                <p className="text-xs font-medium text-foreground flex items-center gap-2">
                  <span
                    className="size-1.5 shrink-0 rounded-full bg-brand-amber"
                    aria-hidden="true"
                  />
                  <span>
                    {liveOrUpcomingRoom.status === "LIVE"
                      ? "Buổi học trực tuyến đang diễn ra"
                      : "Buổi học trực tuyến sắp diễn ra"}{" "}
                    · {liveOrUpcomingRoom.class_name}
                  </span>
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
            <Card className="relative gap-4 overflow-hidden border-border border-l-[3px] border-l-brand-amber bg-card p-5 sm:p-6">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0 space-y-1">
                  <p className="text-xs font-medium text-muted-foreground">
                    Tiếp tục học · {continueCandidate.class_name}
                  </p>
                  <h2 className="truncate text-lg sm:text-xl font-semibold tracking-tight text-foreground">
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
                description="Chọn bài kiểm tra để xem quy chế và bắt đầu làm bài"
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
                      Chưa có bài kiểm tra nào đang mở cho lớp của bạn
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Bài kiểm tra mới do giảng viên giao sẽ hiển thị tại đây và
                      trong mục Đánh giá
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

          {/* Enrolled Classes */}
          <section className="space-y-3" aria-label="Lớp đang học">
            <SectionHeader
              title="Lớp đang học"
              description="Mở lớp học để xem đề cương bài giảng và tất cả bài kiểm tra của lớp"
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
                  description="Nhấn Tham gia lớp học và nhập mã lớp do giảng viên cung cấp để bắt đầu"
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
                      className="p-0 overflow-hidden hover:border-border-strong transition-colors duration-150"
                    >
                      <Link
                        to="/courses/$courseId"
                        params={{ courseId: course.course_id }}
                        className="group flex flex-col gap-3 p-4 focus-visible:bg-surface-secondary focus-visible:outline-none"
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
                                className="text-[10px] font-mono font-medium tabular-nums"
                              >
                                {courseAssessmentCount} bài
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
          </section>
        </div>

        {/* Right Sticky Summary Rail */}
        <aside className="min-w-0 space-y-5 lg:sticky lg:top-20">
          {courses.length > 0 ? (
            <>
              {/* Compact hairline-divided Learning Pulse */}
              <div
                data-testid="student-learning-pulse"
                className="rounded-xl border border-border bg-card divide-y divide-border overflow-hidden"
              >
                <div className="px-4 py-3 bg-surface-secondary/50">
                  <p className="text-xs font-medium text-muted-foreground">
                    Tổng quan tiến độ
                  </p>
                </div>

                <div className="flex items-center justify-between gap-3 px-4 py-3.5">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-foreground">
                      Lớp đang học
                    </p>
                    <p className="text-xs text-muted-foreground tabular-nums">
                      {completedLessonsCount}/{totalLessonsCount} bài hoàn thành
                    </p>
                  </div>
                  <span className="font-mono text-lg font-semibold text-foreground tabular-nums shrink-0">
                    {courses.length}
                  </span>
                </div>

                <div className="px-4 py-3.5 space-y-2">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-medium text-foreground">
                      Tiến độ trung bình
                    </p>
                    <span className="font-mono text-lg font-semibold text-foreground tabular-nums shrink-0">
                      {avgProgressPercent}%
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className={`h-full rounded-full transition-[width] duration-300 ease-[cubic-bezier(0.22,1,0.36,1)] ${
                        avgProgressPercent >= 80 ? "bg-success" : "bg-primary"
                      }`}
                      style={{ width: `${avgProgressPercent}%` }}
                    />
                  </div>
                </div>

                <div className="flex items-center justify-between gap-3 px-4 py-3.5">
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-foreground">
                      Bài kiểm tra cần làm
                    </p>
                    <p className="text-xs text-muted-foreground tabular-nums">
                      {enrolledAssessments.length} bài đang mở
                    </p>
                  </div>
                  <span className="font-mono text-lg font-semibold text-foreground tabular-nums shrink-0">
                    {pendingAssessmentsCount}
                  </span>
                </div>
              </div>

              {/* Recent Assessment Results */}
              {recentAssessments.length > 0 && (
                <section
                  aria-label="Kết quả gần đây"
                  className="rounded-xl border border-border bg-card overflow-hidden"
                >
                  <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3 bg-surface-secondary/50">
                    <h2 className="text-xs font-medium text-muted-foreground">
                      Kết quả gần đây
                    </h2>
                    <Link
                      to="/history"
                      className="text-xs font-medium text-primary hover:underline"
                    >
                      Tất cả
                    </Link>
                  </div>
                  <div className="divide-y divide-border">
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
                          className="group flex items-start justify-between gap-3 px-4 py-3 transition-colors hover:bg-surface-secondary/60"
                        >
                          <div className="min-w-0 space-y-1">
                            <p className="truncate text-sm font-medium text-foreground group-hover:text-primary transition-colors">
                              {item.assessment_title}
                            </p>
                            <div className="flex flex-wrap items-center gap-1.5">
                              {item.status === "IN_PROGRESS" ? (
                                <StatusBadge
                                  status="IN_PROGRESS"
                                  className="text-[10px]"
                                />
                              ) : item.passed ? (
                                <StatusBadge
                                  status="PASSED"
                                  className="text-[10px]"
                                />
                              ) : (
                                <Badge
                                  variant="outline"
                                  className="bg-surface-secondary text-foreground border-border text-[10px]"
                                >
                                  Đã chấm
                                </Badge>
                              )}
                              <span className="text-[11px] text-muted-foreground">
                                {getAssessmentTypeLabel(item.assessment_type)}
                              </span>
                            </div>
                          </div>
                          <div className="flex flex-col items-end shrink-0 gap-0.5">
                            <span className="font-mono text-sm font-semibold text-foreground tabular-nums">
                              {typeof item.percentage === "number"
                                ? `${Math.round(item.percentage)}%`
                                : "—"}
                            </span>
                            <span className="text-[11px] text-muted-foreground">
                              Lần {item.attempt_number}
                            </span>
                          </div>
                        </Link>
                      )
                    })}
                  </div>
                </section>
              )}

              {/* Quick Workspace Links */}
              <div className="rounded-xl border border-border bg-card divide-y divide-border overflow-hidden">
                <Link
                  to="/history"
                  className="group flex items-center justify-between gap-3 px-4 py-3 text-sm text-foreground transition-colors hover:bg-surface-secondary/60"
                >
                  <span className="flex items-center gap-2.5">
                    <History
                      className="size-4 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <span className="font-medium">Lịch sử học tập</span>
                  </span>
                  <ChevronRight
                    className="size-4 text-subtle transition-transform group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </Link>
                <Link
                  to="/user/analytics"
                  className="group flex items-center justify-between gap-3 px-4 py-3 text-sm text-foreground transition-colors hover:bg-surface-secondary/60"
                >
                  <span className="flex items-center gap-2.5">
                    <BarChart3
                      className="size-4 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <span className="font-medium">Phân tích học tập</span>
                  </span>
                  <ChevronRight
                    className="size-4 text-subtle transition-transform group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </Link>
              </div>
            </>
          ) : (
            <div className="rounded-xl border border-border bg-card p-5 space-y-4">
              <p className="text-sm font-semibold text-foreground">
                Bắt đầu trong 3 bước
              </p>
              <ol className="space-y-3 text-xs text-muted-foreground">
                <li className="flex items-start gap-3">
                  <span className="font-mono text-xs font-medium text-foreground tabular-nums mt-0.5">
                    01
                  </span>
                  <span>Nhận mã lớp học (UUID) từ giảng viên phụ trách</span>
                </li>
                <li className="flex items-start gap-3">
                  <span className="font-mono text-xs font-medium text-foreground tabular-nums mt-0.5">
                    02
                  </span>
                  <span>
                    Bấm{" "}
                    <strong className="text-foreground">
                      Tham gia lớp học
                    </strong>{" "}
                    và dán mã vào ô đăng ký
                  </span>
                </li>
                <li className="flex items-start gap-3">
                  <span className="font-mono text-xs font-medium text-foreground tabular-nums mt-0.5">
                    03
                  </span>
                  <span>
                    Mở đề cương, vào phòng học trực tuyến và làm bài kiểm tra
                  </span>
                </li>
              </ol>
            </div>
          )}
        </aside>
      </div>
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
