import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  Award,
  BookOpen,
  ClipboardCheck,
  ExternalLink,
  FileCheck2,
  PlayCircle,
  Search,
  X,
} from "lucide-react"
import { useState } from "react"

import { AssessmentsService, StudentService } from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  ErrorStateCard,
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
import { Input } from "@/components/ui/input"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/_layout/user/assessments/")({
  component: UserAssessmentsPage,
  head: () => ({
    meta: [
      {
        title: "Kiểm tra & Thi trực tuyến - eduFocus",
      },
    ],
  }),
})

function UserAssessmentsPageContent() {
  const [searchTerm, setSearchTerm] = useState("")
  const [typeFilter, setTypeFilter] = useState<
    "ALL" | "EXAM" | "QUIZ" | "ASSIGNMENT"
  >("ALL")
  const [courseFilter, setCourseFilter] = useState<string>("ALL")

  const {
    data: history,
    isLoading: isLoadingHistory,
    isError: isErrorHistory,
    refetch: refetchHistory,
  } = useQuery({
    queryKey: ["studentHistory"],
    queryFn: async () => {
      const res = await StudentService.getStudentHistoryApiV1StudentHistoryGet()
      return res.data
    },
  })

  const {
    data: enrolledCoursesData,
    isLoading: isLoadingCourses,
    isError: isErrorCourses,
    refetch: refetchCourses,
  } = useQuery({
    queryKey: ["studentCourses"],
    queryFn: async () => {
      const res =
        await StudentService.listStudentCoursesApiV1StudentCoursesGet()
      return res.data
    },
  })

  const { data: assessmentsData } = useQuery({
    queryKey: ["studentAvailableAssessments", "hub"],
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

  if (isLoadingHistory || isLoadingCourses) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-12 w-64" />
        <div className="grid gap-3 sm:grid-cols-4">
          <Skeleton className="h-20 rounded-xl" />
          <Skeleton className="h-20 rounded-xl" />
          <Skeleton className="h-20 rounded-xl" />
          <Skeleton className="h-20 rounded-xl" />
        </div>
        <Skeleton className="h-44 w-full rounded-xl" />
      </div>
    )
  }

  if (isErrorHistory || isErrorCourses) {
    return (
      <Card>
        <ErrorStateCard
          title="Không thể tải danh sách bài kiểm tra"
          message="Đã xảy ra lỗi khi kết nối máy chủ. Vui lòng thử lại."
          onRetry={() => {
            void refetchHistory()
            void refetchCourses()
          }}
          testId="student-assessments-error"
        />
      </Card>
    )
  }

  const attempts = history?.assessments ?? []
  const enrolledCourses = Array.isArray(enrolledCoursesData)
    ? enrolledCoursesData
    : []
  const courseById = new Map(enrolledCourses.map((c) => [c.course_id, c]))
  const attemptsByAssessment = indexAttemptsByAssessmentId(attempts)

  const publishedForEnrolled = filterAssessmentsForEnrolledCourses(
    (assessmentsData?.items ?? []).filter(
      (item) => item.status === "PUBLISHED",
    ),
    enrolledCourses,
  )

  const normalizedQuery = searchTerm.trim().toLowerCase()

  const filteredAssessments = publishedForEnrolled.filter((item) => {
    if (
      typeFilter !== "ALL" &&
      item.assessment_type.toUpperCase() !== typeFilter
    ) {
      return false
    }
    if (courseFilter !== "ALL" && item.course_id !== courseFilter) {
      return false
    }
    if (!normalizedQuery) return true
    const enrolled = courseById.get(item.course_id)
    return (
      item.title.toLowerCase().includes(normalizedQuery) ||
      (item.description ?? "").toLowerCase().includes(normalizedQuery) ||
      (enrolled?.course_title ?? "").toLowerCase().includes(normalizedQuery) ||
      getAssessmentTypeLabel(item.assessment_type)
        .toLowerCase()
        .includes(normalizedQuery)
    )
  })

  const filteredAttempts = attempts.filter(
    (a) =>
      a.assessment_title.toLowerCase().includes(normalizedQuery) ||
      a.assessment_type.toLowerCase().includes(normalizedQuery) ||
      a.course_title.toLowerCase().includes(normalizedQuery),
  )

  const inProgressCount = publishedForEnrolled.filter((item) =>
    Boolean(attemptsByAssessment.get(item.id)?.inProgressAttempt),
  ).length
  const readyCount = publishedForEnrolled.filter((item) => {
    const info = attemptsByAssessment.get(item.id)
    return !info?.inProgressAttempt && (info?.usedAttempts ?? 0) === 0
  }).length
  const completedAttemptsCount = attempts.filter(
    (a) => a.status !== "IN_PROGRESS",
  ).length

  return (
    <div className="space-y-6 pb-8">
      <PageHeader
        title="Trung tâm Kiểm tra & Đánh giá"
        description="Kỳ thi, bài kiểm tra trắc nghiệm và lịch sử bảng điểm trong một không gian"
        actions={
          <div className="relative w-full sm:w-64">
            <Search
              className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              placeholder="Tìm tên bài thi, lớp học..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-9 pr-8 h-9 text-xs bg-surface"
              aria-label="Lọc bài kiểm tra"
            />
            {searchTerm && (
              <button
                type="button"
                onClick={() => setSearchTerm("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-sm p-0.5 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                aria-label="Xóa từ khóa lọc"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        }
      />

      {/* Asymmetric 2-column layout: sticky summary + filters rail | main content */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[260px_minmax(0,1fr)] lg:items-start">
        <aside
          aria-label="Tổng quan và bộ lọc"
          className="space-y-4 lg:sticky lg:top-20"
        >
          {/* Hairline-divided summary panel */}
          <div className="rounded-xl border border-border bg-card divide-y divide-border overflow-hidden">
            <div className="flex items-center justify-between gap-3 px-4 py-3">
              <span className="text-xs font-medium text-muted-foreground">
                Đề thi đang mở
              </span>
              <span className="font-mono text-base font-semibold tabular-nums text-foreground">
                {publishedForEnrolled.length}
              </span>
            </div>
            <div className="flex items-center justify-between gap-3 px-4 py-3">
              <span className="text-xs font-medium text-muted-foreground">
                Chưa làm
              </span>
              <span className="font-mono text-base font-semibold tabular-nums text-foreground">
                {readyCount}
              </span>
            </div>
            <div className="flex items-center justify-between gap-3 px-4 py-3">
              <span className="text-xs font-medium text-muted-foreground">
                Đang làm dở
              </span>
              <span className="font-mono text-base font-semibold tabular-nums text-warning">
                {inProgressCount}
              </span>
            </div>
            <div className="flex items-center justify-between gap-3 px-4 py-3">
              <span className="text-xs font-medium text-muted-foreground">
                Lượt đã nộp
              </span>
              <span className="font-mono text-base font-semibold tabular-nums text-success">
                {completedAttemptsCount}
              </span>
            </div>
          </div>

          {/* Filters panel */}
          <div className="rounded-xl border border-border bg-card p-4 space-y-4">
            <fieldset className="space-y-1.5 border-0 p-0 m-0">
              <legend className="mb-2 text-xs font-medium text-muted-foreground">
                Loại bài kiểm tra
              </legend>
              <div className="flex flex-wrap gap-1.5 lg:flex-col lg:gap-1">
                {(
                  [
                    { value: "ALL", label: "Tất cả" },
                    { value: "EXAM", label: "Kỳ thi" },
                    { value: "QUIZ", label: "Trắc nghiệm" },
                    { value: "ASSIGNMENT", label: "Bài tập" },
                  ] as const
                ).map((opt) => {
                  const active = typeFilter === opt.value
                  return (
                    <button
                      key={opt.value}
                      type="button"
                      aria-pressed={active}
                      onClick={() => setTypeFilter(opt.value)}
                      className={`rounded-lg px-3 py-1.5 text-left text-xs transition-colors cursor-pointer lg:w-full ${
                        active
                          ? "bg-primary text-primary-foreground font-medium"
                          : "bg-surface-secondary/60 text-foreground hover:bg-surface-secondary lg:bg-transparent lg:text-muted-foreground lg:hover:text-foreground"
                      }`}
                    >
                      {opt.label}
                    </button>
                  )
                })}
              </div>
            </fieldset>

            {enrolledCourses.length > 1 && (
              <div className="space-y-1.5 border-t border-border pt-3.5">
                <p className="text-xs font-medium text-muted-foreground">
                  Lớp học
                </p>
                <Select value={courseFilter} onValueChange={setCourseFilter}>
                  <SelectTrigger
                    aria-label="Lọc theo lớp học"
                    className="h-8 w-full text-xs bg-surface"
                  >
                    <SelectValue placeholder="Tất cả lớp học" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="ALL">
                      Tất cả lớp học đã tham gia
                    </SelectItem>
                    {enrolledCourses.map((c) => (
                      <SelectItem key={c.course_id} value={c.course_id}>
                        {c.class_name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
            )}
          </div>
        </aside>

        <Tabs defaultValue="available" className="min-w-0 space-y-5">
          <TabsList
            variant="underline"
            className="max-w-full overflow-x-auto flex-nowrap"
          >
            <TabsTrigger value="available">
              <ClipboardCheck aria-hidden="true" />
              <span>Bài kiểm tra &amp; Đề thi</span>
              <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-surface-secondary px-1.5 py-0.5 text-[11px] font-mono font-semibold tabular-nums text-muted-foreground transition-colors group-data-[state=active]:bg-primary-soft group-data-[state=active]:text-primary">
                {publishedForEnrolled.length}
              </span>
            </TabsTrigger>
            <TabsTrigger value="history">
              <Award aria-hidden="true" />
              <span>Lịch sử &amp; Bảng điểm</span>
              <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-surface-secondary px-1.5 py-0.5 text-[11px] font-mono font-semibold tabular-nums text-muted-foreground transition-colors group-data-[state=active]:bg-primary-soft group-data-[state=active]:text-primary">
                {attempts.length}
              </span>
            </TabsTrigger>
          </TabsList>

          <TabsContent value="available" className="space-y-4">
            {enrolledCourses.length === 0 ? (
              <Card className="border-dashed">
                <EmptyStateCard
                  icon={BookOpen}
                  title="Bạn chưa tham gia lớp học nào"
                  description="Hãy ghi danh vào một lớp học để nhận đề thi và bài kiểm tra từ giảng viên."
                  action={
                    <Button size="sm" asChild>
                      <Link to="/user/courses" search={{ join: "1" } as never}>
                        Tham gia lớp học
                      </Link>
                    </Button>
                  }
                />
              </Card>
            ) : publishedForEnrolled.length === 0 ? (
              <Card className="border-dashed">
                <EmptyStateCard
                  icon={FileCheck2}
                  title="Chưa có bài kiểm tra nào đang mở"
                  description="Giảng viên chưa giao bài kiểm tra nào cho các lớp bạn đang học. Bài kiểm tra mới sẽ tự động hiển thị ngay tại đây."
                  action={
                    <Button variant="outline" size="sm" asChild>
                      <Link to="/user/courses">Xem các lớp học của tôi</Link>
                    </Button>
                  }
                />
              </Card>
            ) : filteredAssessments.length === 0 ? (
              <Card className="border-dashed">
                <EmptyStateCard
                  icon={Search}
                  title="Không có bài kiểm tra phù hợp"
                  description="Thử xóa bộ lọc hoặc đổi từ khóa tìm kiếm."
                  action={
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setSearchTerm("")
                        setTypeFilter("ALL")
                        setCourseFilter("ALL")
                      }}
                    >
                      Xóa bộ lọc
                    </Button>
                  }
                />
              </Card>
            ) : (
              <div className="grid gap-4 md:grid-cols-2">
                {filteredAssessments.map((item) => {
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
            )}
          </TabsContent>

          <TabsContent value="history" className="space-y-3">
            <SectionHeader
              title={`Lịch sử làm bài & bảng điểm (${filteredAttempts.length})`}
            />

            {filteredAttempts.length === 0 ? (
              <Card className="border-dashed">
                <EmptyStateCard
                  icon={FileCheck2}
                  title="Chưa có lượt làm bài nào"
                  description="Chọn một đề thi ở tab Bài kiểm tra & Đề thi và nhấn Bắt đầu làm bài."
                />
              </Card>
            ) : (
              <Card className="py-0 divide-y divide-border overflow-hidden">
                {filteredAttempts.map((att) => (
                  <div
                    key={att.attempt_id}
                    className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-sm font-semibold text-foreground">
                          {att.assessment_title}
                        </span>
                        <Badge variant="outline" className="text-[10px]">
                          {getAssessmentTypeLabel(att.assessment_type)}
                        </Badge>
                        {att.status === "IN_PROGRESS" ? (
                          <Badge
                            variant="outline"
                            className="bg-warning/10 text-warning border-warning/30 text-[10px]"
                          >
                            Đang làm dở
                          </Badge>
                        ) : att.passed ? (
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
                      </div>
                      <p className="text-xs text-muted-foreground">
                        {att.course_title} • Lần #{att.attempt_number} • Điểm:{" "}
                        <span className="font-mono font-semibold text-foreground">
                          {att.total_score ?? "—"}
                        </span>{" "}
                        ({att.percentage ?? 0}%)
                        {att.submitted_at &&
                          ` • Nộp lúc ${new Date(att.submitted_at).toLocaleString("vi-VN")}`}
                      </p>
                    </div>

                    <div className="shrink-0 flex items-center gap-2">
                      {att.status === "IN_PROGRESS" ? (
                        <Button size="sm" asChild className="text-xs gap-1.5">
                          <Link
                            to="/assessments/$assessmentId/attempt/$attemptId"
                            params={{
                              assessmentId: att.assessment_id,
                              attemptId: att.attempt_id,
                            }}
                          >
                            <PlayCircle
                              className="size-3.5"
                              aria-hidden="true"
                            />
                            Làm tiếp
                          </Link>
                        </Button>
                      ) : (
                        <>
                          <Button
                            variant="outline"
                            size="sm"
                            asChild
                            className="text-xs gap-1.5 bg-surface"
                          >
                            <Link
                              to="/assessments/$assessmentId"
                              params={{ assessmentId: att.assessment_id }}
                            >
                              <PlayCircle
                                className="size-3.5"
                                aria-hidden="true"
                              />
                              Vào thi lại
                            </Link>
                          </Button>
                          <Button
                            variant="secondary"
                            size="sm"
                            asChild
                            className="text-xs gap-1.5"
                          >
                            <Link
                              to="/assessments/$assessmentId/result/$attemptId"
                              params={{
                                assessmentId: att.assessment_id,
                                attemptId: att.attempt_id,
                              }}
                            >
                              Bảng điểm
                              <ExternalLink
                                className="size-3"
                                aria-hidden="true"
                              />
                            </Link>
                          </Button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </Card>
            )}
          </TabsContent>
        </Tabs>
      </div>
    </div>
  )
}

export function UserAssessmentsPage() {
  return (
    <StudentRouteGuard>
      <UserAssessmentsPageContent />
    </StudentRouteGuard>
  )
}
