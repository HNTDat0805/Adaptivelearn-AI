import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FileText,
  PlayCircle,
} from "lucide-react"

import {
  AssessmentsService,
  type StudentEnrolledCourseItem,
  StudentService,
} from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  ErrorStateCard,
  MasteryIndicator,
  PageHeader,
  SectionHeader,
} from "@/components/DesignSystem/AdaptivePrimitives"
import {
  filterAssessmentsForEnrolledCourses,
  indexAttemptsByAssessmentId,
  StudentAssessmentCard,
} from "@/components/Student/StudentAssessmentCard"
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

  const { data: assessmentsData } = useQuery({
    queryKey: ["studentAvailableAssessments", "assignments"],
    enabled: Boolean(dashboard?.courses && dashboard.courses.length > 0),
    retry: false,
    queryFn: async () => {
      try {
        const res = await AssessmentsService.listAssessmentsApiV1AssessmentsGet(
          {
            query: { page_size: 100 },
          },
        )
        return res.data
      } catch {
        return {
          items: [],
          pagination: { page: 1, page_size: 100, total: 0, pages: 0 },
        }
      }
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
  const courseById = new Map(enrolledCourses.map((c) => [c.course_id, c]))
  const attemptsByAssessment = indexAttemptsByAssessmentId(
    dashboard.recent_assessments ?? [],
  )
  const assignmentAssessments = filterAssessmentsForEnrolledCourses(
    (assessmentsData?.items ?? []).filter(
      (item) =>
        item.status === "PUBLISHED" && item.assessment_type === "ASSIGNMENT",
    ),
    enrolledCourses,
  )

  const continueCandidate =
    enrolledCourses.find(
      (c) => c.last_accessed_lesson_id && (c.progress_percentage ?? 0) < 100,
    ) || enrolledCourses.find((c) => c.last_accessed_lesson_id)

  return (
    <div className="mx-auto max-w-5xl space-y-7">
      <PageHeader
        title="Bài tập & Nhiệm vụ học tập"
        description="Theo dõi bài tập được giao và tiếp tục lộ trình bài giảng trong từng lớp học."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" size="sm" asChild className="bg-surface">
              <Link to="/user/assessments" className="gap-1.5">
                <ClipboardCheck className="size-4" aria-hidden="true" />
                Trung tâm Kiểm tra
              </Link>
            </Button>
            <Button variant="outline" size="sm" asChild className="bg-surface">
              <Link to="/user/courses" className="gap-1.5">
                <BookOpen className="size-4" aria-hidden="true" />
                Xem Lớp học của tôi
              </Link>
            </Button>
          </div>
        }
      />

      {enrolledCourses.length > 0 && (
        <section className="space-y-3" aria-label="Bài tập được giao">
          <SectionHeader
            title={`Bài tập được giao (${assignmentAssessments.length})`}
            action={
              <Link
                to="/user/assessments"
                className="text-xs font-medium text-primary hover:underline"
              >
                Xem cả Trắc nghiệm &amp; Kỳ thi
              </Link>
            }
          />
          {assignmentAssessments.length > 0 ? (
            <div className="grid gap-3 md:grid-cols-2">
              {assignmentAssessments.map((item) => {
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
                  />
                )
              })}
            </div>
          ) : (
            <Card className="border-dashed p-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="text-xs text-muted-foreground">
                Hiện chưa có bài tập nào được giao cho các lớp bạn đang học. Bạn
                có thể kiểm tra các bài Trắc nghiệm và Kỳ thi tại Trung tâm Kiểm
                tra.
              </p>
              <Button variant="outline" size="sm" asChild className="shrink-0">
                <Link to="/user/assessments">Mở Bài kiểm tra</Link>
              </Button>
            </Card>
          )}
        </section>
      )}

      <section className="space-y-3" aria-label="Lộ trình bài học theo lớp">
        <SectionHeader title="Lộ trình bài học theo lớp" />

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
                  <Link to="/user/courses">Mở danh sách Lớp học</Link>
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
      </section>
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
