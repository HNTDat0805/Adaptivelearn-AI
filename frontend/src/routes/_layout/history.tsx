import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  Award,
  BookOpen,
  Calendar,
  CheckCircle2,
  Clock,
  ExternalLink,
  FileCheck2,
  Search,
  X,
} from "lucide-react"
import { useState } from "react"

import { StudentService } from "@/client"
import { StudentRouteGuard } from "@/components/Common/RoleGuard"
import {
  EmptyStateCard,
  ErrorStateCard,
  PageHeader,
  StatusBadge,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { getAssessmentTypeLabel } from "@/components/Student/StudentAssessmentCard"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/_layout/history")({
  component: LearningHistoryPage,
  head: () => ({
    meta: [
      {
        title: "Lịch sử Học tập - eduFocus",
      },
    ],
  }),
})

function LearningHistoryPageContent() {
  const [searchTerm, setSearchTerm] = useState("")

  const {
    data: history,
    isLoading,
    isError,
    refetch,
  } = useQuery({
    queryKey: ["studentHistory"],
    queryFn: async () => {
      const res = await StudentService.getStudentHistoryApiV1StudentHistoryGet()
      return res.data
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-12 w-56" />
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    )
  }

  if (isError) {
    return (
      <Card>
        <ErrorStateCard
          title="Không thể tải lịch sử học tập"
          message="Đã xảy ra lỗi khi tải lịch sử bài học và bài kiểm tra. Vui lòng thử lại."
          onRetry={() => refetch()}
          testId="student-history-error"
        />
      </Card>
    )
  }

  const lessons = history?.lessons || []
  const assessments = history?.assessments || []
  const query = searchTerm.toLowerCase()

  const filteredLessons = lessons.filter(
    (l) =>
      l.lesson_title.toLowerCase().includes(query) ||
      l.course_title.toLowerCase().includes(query),
  )

  const filteredAssessments = assessments.filter(
    (a) =>
      a.assessment_title.toLowerCase().includes(query) ||
      a.assessment_type.toLowerCase().includes(query),
  )

  return (
    <div className="mx-auto max-w-5xl space-y-6 pb-8">
      <PageHeader
        title="Lịch sử học tập"
        description="Xem lại các bài học đã truy cập và kết quả bài kiểm tra đã nộp."
        hideBorder
        actions={
          <div className="relative w-full sm:w-64">
            <Search
              className="absolute left-2.5 top-2.5 size-4 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              placeholder="Tìm kiếm lịch sử..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              className="pl-9 pr-8 h-9 bg-surface text-xs"
              aria-label="Tìm kiếm lịch sử học tập"
            />
            {searchTerm && (
              <button
                type="button"
                onClick={() => setSearchTerm("")}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-sm p-0.5 text-muted-foreground hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                aria-label="Xóa từ khóa tìm kiếm"
              >
                <X className="size-3.5" aria-hidden="true" />
              </button>
            )}
          </div>
        }
      />

      <Tabs defaultValue="lessons" className="space-y-5">
        <TabsList
          variant="underline"
          className="max-w-full overflow-x-auto flex-nowrap"
        >
          <TabsTrigger value="lessons">
            <BookOpen aria-hidden="true" />
            <span>Bài học đã mở</span>
            <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-surface-secondary px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-muted-foreground transition-colors group-data-[state=active]:bg-primary-soft group-data-[state=active]:text-primary">
              {lessons.length}
            </span>
          </TabsTrigger>
          <TabsTrigger value="assessments">
            <Award aria-hidden="true" />
            <span>Bài kiểm tra đã nộp</span>
            <span className="inline-flex min-w-5 items-center justify-center rounded-full bg-surface-secondary px-1.5 py-0.5 text-[11px] font-semibold tabular-nums text-muted-foreground transition-colors group-data-[state=active]:bg-primary-soft group-data-[state=active]:text-primary">
              {assessments.length}
            </span>
          </TabsTrigger>
        </TabsList>

        <TabsContent value="lessons">
          {filteredLessons.length === 0 ? (
            <Card className="border-dashed">
              <EmptyStateCard
                icon={Clock}
                title="Chưa có hoạt động bài học"
                description={
                  searchTerm
                    ? "Không có kết quả nào khớp với tiêu chí lọc."
                    : "Bạn chưa mở bài học nào. Hãy vào một lớp học để bắt đầu."
                }
                action={
                  <Link to="/courses">
                    <Button size="sm">Xem Lớp học của tôi</Button>
                  </Link>
                }
              />
            </Card>
          ) : (
            <Card className="py-0 divide-y divide-border overflow-hidden">
              {filteredLessons.map((item) => (
                <div
                  key={item.lesson_id}
                  className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Link
                        to="/courses/$courseId/lessons/$lessonId"
                        params={{
                          courseId: item.course_id,
                          lessonId: item.lesson_id,
                        }}
                        className="text-sm font-semibold hover:text-primary transition-colors text-foreground truncate"
                      >
                        {item.lesson_title}
                      </Link>
                      {item.is_completed ? (
                        <StatusBadge
                          status="COMPLETED"
                          className="text-[10px]"
                        />
                      ) : (
                        <Badge
                          variant="outline"
                          className="text-[10px] text-muted-foreground"
                        >
                          Đang học
                        </Badge>
                      )}
                    </div>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                      <span className="font-medium text-foreground/80">
                        {item.course_title}
                      </span>
                      {item.last_accessed_at && (
                        <span className="inline-flex items-center gap-1 text-[11px]">
                          <Calendar className="size-3" aria-hidden="true" />
                          Truy cập:{" "}
                          {new Date(item.last_accessed_at).toLocaleDateString(
                            "vi-VN",
                          )}
                        </span>
                      )}
                      {item.completed_at && (
                        <span className="inline-flex items-center gap-1 text-[11px] text-success">
                          <CheckCircle2 className="size-3" aria-hidden="true" />
                          Hoàn thành:{" "}
                          {new Date(item.completed_at).toLocaleDateString(
                            "vi-VN",
                          )}
                        </span>
                      )}
                    </div>
                  </div>

                  <Link
                    to="/courses/$courseId/lessons/$lessonId"
                    params={{
                      courseId: item.course_id,
                      lessonId: item.lesson_id,
                    }}
                    className="shrink-0"
                  >
                    <Button
                      variant="outline"
                      size="sm"
                      className="gap-1.5 text-xs bg-surface"
                    >
                      Mở bài học
                      <ExternalLink className="size-3" aria-hidden="true" />
                    </Button>
                  </Link>
                </div>
              ))}
            </Card>
          )}
        </TabsContent>

        <TabsContent value="assessments">
          {filteredAssessments.length === 0 ? (
            <Card className="border-dashed">
              <EmptyStateCard
                icon={FileCheck2}
                title="Chưa có bài kiểm tra nào"
                description={
                  searchTerm
                    ? "Không có kết quả kiểm tra nào phù hợp với bộ lọc."
                    : "Bạn chưa nộp bài trắc nghiệm hay bài thi nào."
                }
              />
            </Card>
          ) : (
            <Card className="py-0 divide-y divide-border overflow-hidden">
              {filteredAssessments.map((att) => {
                const isInProgress = att.status === "IN_PROGRESS"
                return (
                  <div
                    key={att.attempt_id}
                    className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        {isInProgress ? (
                          <Link
                            to="/assessments/$assessmentId/attempt/$attemptId"
                            params={{
                              assessmentId: att.assessment_id,
                              attemptId: att.attempt_id,
                            }}
                            className="text-sm font-semibold hover:text-primary transition-colors text-foreground truncate"
                          >
                            {att.assessment_title}
                          </Link>
                        ) : (
                          <Link
                            to="/assessments/$assessmentId/result/$attemptId"
                            params={{
                              assessmentId: att.assessment_id,
                              attemptId: att.attempt_id,
                            }}
                            className="text-sm font-semibold hover:text-primary transition-colors text-foreground truncate"
                          >
                            {att.assessment_title}
                          </Link>
                        )}
                        <Badge variant="outline" className="text-[10px]">
                          {getAssessmentTypeLabel(att.assessment_type)}
                        </Badge>
                        {isInProgress ? (
                          <Badge
                            variant="outline"
                            className="text-[10px] border-primary/35 bg-primary-soft text-foreground"
                          >
                            Đang thực hiện
                          </Badge>
                        ) : att.passed ? (
                          <StatusBadge
                            status="PASSED"
                            className="text-[10px]"
                          />
                        ) : (
                          <Badge
                            variant="outline"
                            className="text-[10px] border-warning/35 bg-warning/10 text-warning"
                          >
                            Đã chấm
                          </Badge>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                        <span>
                          Lần #{att.attempt_number}
                          {!isInProgress && (
                            <>
                              {" "}
                              •{" "}
                              <span className="font-mono font-semibold text-foreground">
                                {att.total_score ?? 0} điểm
                              </span>{" "}
                              ({att.percentage ?? 0}%)
                            </>
                          )}
                        </span>
                        {att.submitted_at && (
                          <span className="text-[11px]">
                            Nộp lúc{" "}
                            {new Date(att.submitted_at).toLocaleString("vi-VN")}
                          </span>
                        )}
                      </div>
                    </div>

                    {isInProgress ? (
                      <Link
                        to="/assessments/$assessmentId/attempt/$attemptId"
                        params={{
                          assessmentId: att.assessment_id,
                          attemptId: att.attempt_id,
                        }}
                        className="shrink-0"
                      >
                        <Button size="sm" className="gap-1.5 text-xs">
                          Làm tiếp bài
                          <ExternalLink className="size-3" aria-hidden="true" />
                        </Button>
                      </Link>
                    ) : (
                      <Link
                        to="/assessments/$assessmentId/result/$attemptId"
                        params={{
                          assessmentId: att.assessment_id,
                          attemptId: att.attempt_id,
                        }}
                        className="shrink-0"
                      >
                        <Button
                          variant="outline"
                          size="sm"
                          className="gap-1.5 text-xs bg-surface"
                        >
                          Xem kết quả
                          <ExternalLink className="size-3" aria-hidden="true" />
                        </Button>
                      </Link>
                    )}
                  </div>
                )
              })}
            </Card>
          )}
        </TabsContent>
      </Tabs>
    </div>
  )
}

function LearningHistoryPage() {
  return (
    <StudentRouteGuard>
      <LearningHistoryPageContent />
    </StudentRouteGuard>
  )
}
export default LearningHistoryPage
