import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useParams } from "@tanstack/react-router"
import {
  AlertCircle,
  ArrowLeft,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Home,
  RotateCcw,
  ShieldAlert,
  XCircle,
} from "lucide-react"
import { useEffect } from "react"

import { AssessmentsService, AttemptsService } from "@/client"
import { BACK_NAV_CLASSNAME } from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { formatAutoSubmittedReason } from "@/utils/violationLabels"

export const Route = createFileRoute(
  "/_layout/assessments/$assessmentId/result/$attemptId",
)({
  component: AssessmentResultPage,
  head: () => ({
    meta: [
      {
        title: "Kết quả Đánh giá - eduFocus",
      },
    ],
  }),
})

function AssessmentResultPage() {
  const { assessmentId, attemptId } = useParams({
    from: "/_layout/assessments/$assessmentId/result/$attemptId",
  })
  const queryClient = useQueryClient()

  // 1. Fetch Graded Results
  const {
    data: result,
    isLoading: isLoadingResult,
    isError: isResultError,
  } = useQuery({
    queryKey: ["assessmentResult", attemptId],
    queryFn: async () => {
      const res =
        await AttemptsService.getAssessmentResultApiV1AttemptsAttemptIdResultGet(
          {
            path: { attempt_id: attemptId },
          },
        )
      return res.data
    },
  })

  useEffect(() => {
    if (result) {
      void queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
      void queryClient.invalidateQueries({ queryKey: ["studentAnalytics"] })
      void queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
    }
  }, [result, queryClient])

  // 2. Fetch Assessment Details for navigation and metadata
  const { data: assessment } = useQuery({
    queryKey: ["assessment", assessmentId],
    queryFn: async () => {
      const res =
        await AssessmentsService.getAssessmentApiV1AssessmentsAssessmentIdGet({
          path: { assessment_id: assessmentId },
        })
      return res.data
    },
  })

  if (isLoadingResult) {
    return (
      <div className="max-w-3xl mx-auto space-y-6 animate-pulse">
        <Skeleton className="h-6 w-32" />
        <Skeleton className="h-48 w-full rounded-2xl" />
        <Skeleton className="h-32 w-full rounded-xl" />
        <Skeleton className="h-32 w-full rounded-xl" />
      </div>
    )
  }

  if (isResultError || !result) {
    return (
      <div className="max-w-md mx-auto space-y-4 py-8">
        <div>
          <Link
            to="/assessments/$assessmentId"
            params={{ assessmentId }}
            className={BACK_NAV_CLASSNAME}
          >
            <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
            Quay lại Tổng quan Bài kiểm tra
          </Link>
        </div>
        <div className="text-center py-10 space-y-4">
          <div className="rounded-full bg-destructive/10 p-4 inline-block text-destructive">
            <AlertCircle className="size-8" />
          </div>
          <h2 className="text-xl font-bold">Không thể tải kết quả</h2>
          <p className="text-sm text-muted-foreground">
            Không thể tải kết quả chấm điểm cho lượt làm bài này.
          </p>
        </div>
      </div>
    )
  }

  const isPassed = result.passed
  const percentage = Math.round(result.percentage)

  return (
    <div className="max-w-3xl mx-auto space-y-8 pb-16">
      {/* Navigation Breadcrumb */}
      <div>
        <Link
          to="/assessments/$assessmentId"
          params={{ assessmentId }}
          className={BACK_NAV_CLASSNAME}
        >
          <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
          Quay lại Tổng quan Bài kiểm tra
        </Link>
      </div>

      {/* Hero Result Banner */}
      {result.auto_submitted_reason && (
        <div
          data-testid="auto-submitted-banner"
          className="rounded-xl border border-destructive/50 bg-destructive/10 p-4 text-xs flex items-start gap-3"
        >
          <ShieldAlert
            className="size-5 text-destructive shrink-0 mt-0.5"
            aria-hidden="true"
          />
          <div className="space-y-1">
            <p className="font-bold text-destructive text-sm">
              Bài thi đã được hệ thống tự động nộp
            </p>
            <p className="text-foreground/90">
              Hệ thống đã tự động nộp bài sau khi ghi nhận{" "}
              <strong>{result.violation_count ?? 3} lần cảnh báo</strong> (lý
              do: {formatAutoSubmittedReason(result.auto_submitted_reason)}
              ).
            </p>
          </div>
        </div>
      )}
      <Card
        className={`overflow-hidden border bg-card shadow-none ${
          isPassed ? "border-success/40" : "border-warning/40"
        }`}
      >
        <CardHeader className="text-center pb-2">
          <div className="mx-auto mb-2 flex size-14 items-center justify-center rounded-full bg-muted border border-border">
            {isPassed ? (
              <CheckCircle2
                className="size-8 text-success"
                aria-hidden="true"
              />
            ) : (
              <XCircle className="size-8 text-warning" aria-hidden="true" />
            )}
          </div>
          <Badge
            variant="outline"
            className={`mx-auto text-xs px-3 py-1 font-bold ${
              isPassed
                ? "bg-success/12 text-success border-success/30"
                : "bg-warning/12 text-warning border-warning/30"
            }`}
          >
            {isPassed ? "Đạt yêu cầu" : "Cần ôn tập"}
          </Badge>
          <CardTitle className="text-2xl md:text-3xl font-extrabold tracking-tight mt-2">
            Hoàn thành Bài kiểm tra
          </CardTitle>
          <CardDescription className="text-sm">
            Chấm điểm lúc{" "}
            <span className="font-semibold text-foreground">
              {new Date(result.graded_at).toLocaleString("vi-VN")}
            </span>
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-6 pt-4">
          {/* Score breakdown metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 rounded-xl border border-border bg-surface-secondary p-4 text-center">
            <div>
              <p className="text-xs text-muted-foreground">Điểm số</p>
              <p className="text-2xl font-mono font-bold text-foreground tabular-nums">
                {result.total_score} / {result.max_score}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Tỷ lệ</p>
              <p className="text-2xl font-mono font-bold text-foreground tabular-nums">
                {percentage}%
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Câu đúng</p>
              <p className="text-2xl font-mono font-bold text-success tabular-nums">
                {result.correct_count}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Câu sai</p>
              <p className="text-2xl font-mono font-bold text-danger tabular-nums">
                {result.incorrect_count}
              </p>
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Hiệu suất làm bài</span>
              <span className="font-mono font-bold text-foreground tabular-nums">
                {percentage}%
              </span>
            </div>
            <Progress
              value={percentage}
              className="h-2.5"
              indicatorClassName={isPassed ? "bg-success" : "bg-warning"}
            />
          </div>
        </CardContent>

        <CardFooter className="pt-2 pb-6 flex flex-wrap items-center justify-center gap-3">
          {assessment?.course_id && (
            <Link
              to="/courses/$courseId"
              params={{ courseId: assessment.course_id }}
            >
              <Button className="gap-2 font-medium">
                <BookOpen className="size-4" />
                Quay lại lớp học
              </Button>
            </Link>
          )}
          <Link to="/analytics">
            <Button variant="secondary" className="gap-2">
              <BarChart3 className="size-4" />
              Xem Thống kê Kết quả
            </Button>
          </Link>
          <Link to="/assessments/$assessmentId" params={{ assessmentId }}>
            <Button variant="outline" className="gap-2">
              <RotateCcw className="size-4" />
              Làm lại / Xem các lượt làm
            </Button>
          </Link>
          <Link to="/user/dashboard">
            <Button variant="ghost" className="gap-2 text-xs">
              <Home className="size-3.5" />
              Bảng điều khiển
            </Button>
          </Link>
        </CardFooter>
      </Card>
    </div>
  )
}
export default AssessmentResultPage
