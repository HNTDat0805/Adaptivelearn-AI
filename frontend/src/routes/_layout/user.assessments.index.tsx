import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowRight,
  ExternalLink,
  FileCheck2,
  PlayCircle,
  Search,
} from "lucide-react"
import { useState } from "react"

import { StudentService } from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  PageHeader,
  SectionHeader,
  StatusBadge,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/_layout/user/assessments/")({
  component: UserAssessmentsPage,
  head: () => ({
    meta: [
      {
        title: "Kiểm tra & Thi trực tuyến - AdaptiveLearn AI",
      },
    ],
  }),
})

function UserAssessmentsPageContent() {
  const [searchTerm, setSearchTerm] = useState("")

  const { data: history, isLoading: isLoadingHistory } = useQuery({
    queryKey: ["studentHistory"],
    queryFn: async () => {
      const res = await StudentService.getStudentHistoryApiV1StudentHistoryGet()
      return res.data
    },
  })

  const { data: enrolledCoursesData, isLoading: isLoadingCourses } = useQuery({
    queryKey: ["studentCourses"],
    queryFn: async () => {
      const res =
        await StudentService.listStudentCoursesApiV1StudentCoursesGet()
      return res.data
    },
  })

  if (isLoadingHistory || isLoadingCourses) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-12 w-64" />
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-32 w-full rounded-xl" />
      </div>
    )
  }

  const attempts = history?.assessments ?? []
  const enrolledCourses = Array.isArray(enrolledCoursesData)
    ? enrolledCoursesData
    : []

  const filteredAttempts = attempts.filter(
    (a) =>
      a.assessment_title.toLowerCase().includes(searchTerm.toLowerCase()) ||
      a.assessment_type.toLowerCase().includes(searchTerm.toLowerCase()),
  )

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Kiểm tra & Đánh giá"
        actions={
          <div className="relative w-full sm:w-64">
            <Search
              className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              placeholder="Lọc bài kiểm tra..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-9 h-9 text-xs bg-surface"
              aria-label="Lọc bài kiểm tra"
            />
          </div>
        }
      />

      {/* Course Assessment Portals */}
      {enrolledCourses.length > 0 && (
        <section
          className="space-y-2.5"
          aria-label="Cổng kiểm tra theo khóa học"
        >
          <SectionHeader title="Cổng kiểm tra theo khóa học" />
          <Card className="py-0 gap-0 divide-y divide-border overflow-hidden">
            {enrolledCourses.map((c) => (
              <Link
                key={`${c.course_id}-${c.class_id}`}
                to="/user/courses/$courseId"
                params={{ courseId: c.course_id }}
                className="group flex items-center justify-between gap-3 px-4 py-3 transition-colors hover:bg-primary-soft/60 focus-visible:bg-primary-soft/60 focus-visible:outline-none"
              >
                <div className="min-w-0">
                  <p className="text-sm font-medium truncate text-foreground">
                    {c.course_title}
                  </p>
                  <p className="text-xs text-muted-foreground truncate">
                    {c.class_name}
                  </p>
                </div>
                <span className="inline-flex items-center gap-1 text-xs font-medium text-primary shrink-0">
                  Mở đề thi
                  <ArrowRight
                    className="size-3.5 transition-transform group-hover:translate-x-0.5"
                    aria-hidden="true"
                  />
                </span>
              </Link>
            ))}
          </Card>
        </section>
      )}

      {/* Assessment Attempts */}
      <div className="space-y-3">
        <SectionHeader
          title={`Lịch sử làm bài & bảng điểm (${filteredAttempts.length})`}
        />

        {filteredAttempts.length === 0 ? (
          <Card className="border-dashed">
            <EmptyStateCard
              icon={FileCheck2}
              title="Chưa có lượt làm bài nào"
              description="Mở một khóa học đã đăng ký để bắt đầu bài kiểm tra trắc nghiệm hoặc kỳ thi tính giờ."
              action={
                <Button variant="outline" size="sm" asChild>
                  <Link to="/user/courses">Đến Khóa học của tôi</Link>
                </Button>
              }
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
                      {att.assessment_type}
                    </Badge>
                    {att.passed ? (
                      <StatusBadge status="PASSED" className="text-[10px]" />
                    ) : (
                      <Badge
                        variant="outline"
                        className="bg-warning/10 text-warning border-warning/30 text-[10px]"
                      >
                        Đã chấm
                      </Badge>
                    )}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Lần thi #{att.attempt_number} • Điểm:{" "}
                    <span className="font-mono font-semibold text-foreground">
                      {att.total_score}
                    </span>{" "}
                    ({att.percentage ?? 0}%)
                    {att.submitted_at &&
                      ` • Nộp lúc ${new Date(att.submitted_at).toLocaleString("vi-VN")}`}
                  </p>
                </div>

                <div className="shrink-0 flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    asChild
                    className="text-xs gap-1.5 bg-surface"
                  >
                    <Link
                      to="/user/assessments/$assessmentId"
                      params={{ assessmentId: att.assessment_id }}
                    >
                      <PlayCircle className="size-3.5" aria-hidden="true" />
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
                      <ExternalLink className="size-3" aria-hidden="true" />
                    </Link>
                  </Button>
                </div>
              </div>
            ))}
          </Card>
        )}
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

export default UserAssessmentsPage
