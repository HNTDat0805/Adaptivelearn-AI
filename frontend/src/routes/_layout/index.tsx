import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { BookOpen, ChevronRight, PlayCircle, UserPlus } from "lucide-react"

import { StudentService } from "@/client"
import {
  EmptyStateCard,
  ErrorStateCard,
  MasteryIndicator,
  PageHeader,
  SectionHeader,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/")({
  component: LearningDashboardPage,
  head: () => ({
    meta: [
      {
        title: "Bảng điều khiển học tập - AdaptiveLearn AI",
      },
    ],
  }),
})

/**
 * Design intent: a learner opens this page to answer one question — "what do I
 * study next?". So: one primary next step, one quiet advisory suggestion, and
 * a plain list of current classes. Statistics live in Analytics; history lives
 * in History. Nothing here is decorative.
 */
function LearningDashboardPage() {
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
  const learnerName =
    user?.full_name || user?.email?.split("@")[0] || "Người học"

  const continueCandidate =
    courses.find(
      (c) => c.last_accessed_lesson_id && (c.progress_percentage ?? 0) < 100,
    ) ||
    courses.find((c) => (c.progress_percentage ?? 0) < 100) ||
    courses[0]

  const continueLessonTitle = continueCandidate?.last_accessed_lesson_id
    ? recentLessons.find(
        (l) => l.lesson_id === continueCandidate.last_accessed_lesson_id,
      )?.lesson_title
    : undefined

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title={`Chào mừng trở lại, ${learnerName}!`}
        description={
          courses.length > 0
            ? "Đây là việc nên làm tiếp theo của bạn."
            : "Tham gia một lớp học để bắt đầu lộ trình học tập."
        }
        actions={
          <Link to="/user/courses" search={{ tab: "classes" } as never}>
            <Button
              size="sm"
              variant={courses.length > 0 ? "outline" : "default"}
              className="gap-1.5"
            >
              <UserPlus className="size-4" aria-hidden="true" />
              Tham gia lớp học
            </Button>
          </Link>
        }
      />

      {continueCandidate && (
        <Card className="gap-4 p-5">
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
            {continueCandidate.last_accessed_lesson_id ? (
              <Link
                to="/courses/$courseId/lessons/$lessonId"
                params={{
                  courseId: continueCandidate.course_id,
                  lessonId: continueCandidate.last_accessed_lesson_id,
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
                  Mở khóa học
                </Button>
              </Link>
            )}
          </div>
          <MasteryIndicator
            label="Tiến độ khóa học"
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

      <section className="space-y-3" aria-label="Lớp đang học">
        <SectionHeader
          title="Lớp đang học"
          action={
            courses.length > 0 ? (
              <Link
                to="/courses"
                className="text-xs font-medium text-primary hover:underline"
              >
                Tất cả khóa học
              </Link>
            ) : undefined
          }
        />

        {courses.length === 0 ? (
          <Card className="border-dashed">
            <EmptyStateCard
              icon={BookOpen}
              title="Chưa tham gia lớp học nào"
              description="Duyệt các lớp đang mở hoặc nhập mã lớp để bắt đầu."
            />
          </Card>
        ) : (
          <Card className="gap-0 divide-y divide-border overflow-hidden py-0">
            {courses.map((course) => (
              <Link
                key={`${course.course_id}-${course.class_id}`}
                to="/courses/$courseId"
                params={{ courseId: course.course_id }}
                className="group flex items-center gap-4 px-4 py-3.5 transition-colors hover:bg-primary-soft/60 focus-visible:bg-primary-soft/60 focus-visible:outline-none"
              >
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-foreground">
                      {course.course_title}
                    </p>
                    <p className="truncate text-xs text-muted-foreground">
                      {course.class_name}
                    </p>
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
                </div>
                <ChevronRight
                  className="size-4 shrink-0 text-subtle transition-transform group-hover:translate-x-0.5"
                  aria-hidden="true"
                />
              </Link>
            ))}
          </Card>
        )}

        {courses.length > 0 && (
          <p className="text-xs text-muted-foreground">
            Xem lại bài đã học tại{" "}
            <Link
              to="/history"
              className="font-medium text-primary hover:underline"
            >
              Lịch sử học tập
            </Link>
            .
          </p>
        )}
      </section>
    </div>
  )
}
export default LearningDashboardPage
