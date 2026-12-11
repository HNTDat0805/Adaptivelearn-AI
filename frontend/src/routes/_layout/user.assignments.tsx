import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Clock,
  FileText,
  PlayCircle,
} from "lucide-react"

import { type StudentEnrolledCourseItem, StudentService } from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  ErrorStateCard,
  MasteryIndicator,
  PageHeader,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/user/assignments")({
  component: UserAssignmentsPage,
  head: () => ({
    meta: [
      {
        title: "Bài tập & Nhiệm vụ học tập - AdaptiveLearn AI",
      },
    ],
  }),
})

function UserAssignmentsPageContent() {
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
        <Skeleton className="h-12 w-64" />
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-44 rounded-xl" />
          <Skeleton className="h-44 rounded-xl" />
        </div>
      </div>
    )
  }

  if (isError || !dashboard) {
    return (
      <Card>
        <ErrorStateCard
          title="Không thể tải danh sách bài tập"
          message="Không thể truy xuất dữ liệu bài tập từ máy chủ. Vui lòng thử lại."
          onRetry={() => refetch()}
        />
      </Card>
    )
  }

  const enrolledCourses: StudentEnrolledCourseItem[] = dashboard.courses ?? []
  const continueCandidate =
    enrolledCourses.find(
      (c) => c.last_accessed_lesson_id && (c.progress_percentage ?? 0) < 100,
    ) || enrolledCourses.find((c) => c.last_accessed_lesson_id)

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Bài tập & Nhiệm vụ học tập"
        actions={
          <Button variant="outline" size="sm" asChild className="bg-surface">
            <Link to="/user/courses" className="gap-1.5">
              <BookOpen className="size-4" aria-hidden="true" />
              Khám phá Khóa học
            </Link>
          </Button>
        }
      />

      {continueCandidate?.last_accessed_lesson_id && (
        <Card className="border-border bg-surface p-4 sm:p-5">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0 space-y-1">
              <span className="inline-flex items-center rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary">
                Nhiệm vụ ưu tiên · {continueCandidate.class_name}
              </span>
              <h2 className="truncate text-base font-semibold text-foreground pt-0.5">
                {continueCandidate.course_title}
              </h2>
              <p className="text-xs text-muted-foreground">
                Mở lại bài học gần nhất để giữ mạch tiến độ.
              </p>
            </div>
            <Button size="sm" asChild className="shrink-0">
              <Link
                to="/user/learn/$lessonId"
                params={{
                  lessonId: continueCandidate.last_accessed_lesson_id,
                }}
                className="gap-1.5"
              >
                <PlayCircle className="size-4" aria-hidden="true" />
                Tiếp tục bài học
              </Link>
            </Button>
          </div>
        </Card>
      )}

      {enrolledCourses.length === 0 ? (
        <Card className="border-dashed">
          <EmptyStateCard
            icon={FileText}
            title="Chưa có nhiệm vụ học tập nào"
            description="Hãy tham gia một lớp học để nhận danh sách bài học và nhiệm vụ theo lộ trình."
            action={
              <Button size="sm" asChild>
                <Link to="/user/courses">Mở Danh mục Khóa học</Link>
              </Button>
            }
          />
        </Card>
      ) : (
        <Card className="py-0 gap-0 divide-y divide-border overflow-hidden">
          {enrolledCourses.map((course) => {
            const pct = course.progress_percentage ?? 0
            const isDone =
              course.total_lessons > 0 &&
              course.completed_lessons >= course.total_lessons
            return (
              <div
                key={`${course.course_id}-${course.class_id}`}
                className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="truncate text-sm font-semibold text-foreground">
                      {course.course_title}
                    </span>
                    <span className="text-xs text-muted-foreground truncate">
                      · {course.class_name}
                    </span>
                    {isDone ? (
                      <Badge
                        variant="outline"
                        className="border-success/25 bg-success-soft text-success text-[11px] font-medium gap-1"
                      >
                        <CheckCircle2 className="size-3" aria-hidden="true" />
                        Đã hoàn thành
                      </Badge>
                    ) : (
                      <Badge
                        variant="outline"
                        className="border-warning/25 bg-warning-soft text-warning text-[11px] font-medium gap-1"
                      >
                        <Clock className="size-3" aria-hidden="true" />
                        Đang thực hiện
                      </Badge>
                    )}
                  </div>
                  <MasteryIndicator
                    label="Mức độ hoàn thành"
                    value={pct}
                    tone={isDone ? "success" : "learning"}
                    meta={`${course.completed_lessons}/${course.total_lessons} bài`}
                  />
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  asChild
                  className="shrink-0 bg-surface"
                >
                  <Link
                    to="/user/courses/$courseId"
                    params={{ courseId: course.course_id }}
                    className="gap-1.5"
                  >
                    Mở học phần
                    <ArrowRight className="size-3.5" aria-hidden="true" />
                  </Link>
                </Button>
              </div>
            )
          })}
        </Card>
      )}
    </div>
  )
}

export function UserAssignmentsPage() {
  return (
    <StudentRouteGuard>
      <UserAssignmentsPageContent />
    </StudentRouteGuard>
  )
}

export default UserAssignmentsPage
