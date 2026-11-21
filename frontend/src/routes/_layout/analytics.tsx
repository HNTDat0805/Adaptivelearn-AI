import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  AlertCircle,
  Award,
  Calendar,
  Clock,
  ExternalLink,
  Flame,
  GraduationCap,
  Target,
  TrendingUp,
} from "lucide-react"
import { useState } from "react"

import {
  type AssessmentAccuracyItem,
  type AssessmentResponseTimeItem,
  type CourseMasteryItem,
  type DailyActivityItem,
  type ScoreTrendItem,
  StudentService,
} from "@/client"
import {
  EmptyStateCard,
  KpiMetricCard,
  PageHeader,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Progress } from "@/components/ui/progress"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/_layout/analytics")({
  component: LearningAnalyticsPage,
  head: () => ({
    meta: [
      {
        title: "Phân tích Học tập - AdaptiveLearn AI",
      },
    ],
  }),
})

type TimeRangeOption = "all" | "7d" | "30d" | "90d"

function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) {
    return "Chưa có"
  }
  const totalSecs = Math.round(seconds)
  if (totalSecs < 60) {
    return `${totalSecs} giây`
  }
  const mins = Math.floor(totalSecs / 60)
  const remainingSecs = totalSecs % 60
  if (remainingSecs === 0) {
    return `${mins} phút`
  }
  return `${mins} phút ${remainingSecs} giây`
}

function getMasteryBadge(level: string) {
  switch (level.toUpperCase()) {
    case "MASTERED":
      return (
        <Badge
          variant="outline"
          className="bg-success/10 text-success border-success/25"
        >
          Thành thạo
        </Badge>
      )
    case "PROFICIENT":
      return (
        <Badge
          variant="outline"
          className="bg-ai-soft text-ai-accent border-ai-accent/25"
        >
          Vững kiến thức
        </Badge>
      )
    case "COMPETENT":
      return (
        <Badge
          variant="outline"
          className="bg-info/10 text-info border-info/25"
        >
          Đạt chuẩn
        </Badge>
      )
    case "BEGINNER":
      return (
        <Badge
          variant="outline"
          className="bg-warning/12 text-warning border-warning/30"
        >
          Mới bắt đầu
        </Badge>
      )
    default:
      return (
        <Badge variant="outline" className="text-muted-foreground">
          Chưa học
        </Badge>
      )
  }
}

function LearningAnalyticsPage() {
  const [timeRange, setTimeRange] = useState<TimeRangeOption>("all")

  const { data: analytics, isLoading } = useQuery({
    queryKey: ["studentAnalytics", timeRange],
    queryFn: async () => {
      const res =
        await StudentService.getStudentAnalyticsApiV1StudentAnalyticsGet({
          query: { time_range: timeRange },
        })
      return res.data
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-6">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-border pb-5">
          <div className="space-y-2">
            <Skeleton className="h-8 w-60" />
            <Skeleton className="h-4 w-96" />
          </div>
          <Skeleton className="h-10 w-64 rounded-lg" />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
          {["sk1", "sk2", "sk3", "sk4", "sk5"].map((skKey) => (
            <Skeleton key={skKey} className="h-32 rounded-xl" />
          ))}
        </div>
        <Skeleton className="h-96 w-full rounded-xl" />
      </div>
    )
  }

  if (!analytics) {
    return (
      <Card className="border-border bg-card shadow-none">
        <EmptyStateCard
          icon={AlertCircle}
          title="Chưa có dữ liệu phân tích"
          description="Hoàn thành khóa học, bài học và bài kiểm tra để tạo báo cáo phân tích học tập chi tiết."
        />
      </Card>
    )
  }

  const { score, accuracy, response_time, mastery, engagement } = analytics

  const scoreTrendList: ScoreTrendItem[] = score.score_trend ?? []
  const accuracyByAssList: AssessmentAccuracyItem[] =
    accuracy.accuracy_by_assessment ?? []
  const responseTimeByAssList: AssessmentResponseTimeItem[] =
    response_time.response_time_by_assessment ?? []
  const courseBreakdownList: CourseMasteryItem[] =
    mastery.course_breakdown ?? []
  const dailyActivityList: DailyActivityItem[] =
    engagement.daily_activity_trend ?? []

  const hasScoreData = score.total_assessments_taken > 0
  const hasAccuracyData = accuracy.total_questions_evaluated > 0
  const hasResponseTimeData =
    response_time.average_response_time_seconds !== null &&
    response_time.average_response_time_seconds !== undefined
  const hasMasteryData = courseBreakdownList.length > 0
  const hasEngagementData =
    engagement.total_lessons_accessed > 0 ||
    engagement.total_assessment_attempts > 0

  return (
    <div className="space-y-8">
      {/* Header */}
      <PageHeader
        title="Phân tích Học tập"
        description="Thống kê chi tiết về điểm số, tốc độ làm bài, mức độ thành thạo giáo trình và mức độ chuyên cần."
        actions={
          <div className="flex items-center gap-1 bg-muted p-1 rounded-lg border border-border/60">
            {(
              [
                { label: "Tất cả", value: "all" },
                { label: "7 ngày", value: "7d" },
                { label: "30 ngày", value: "30d" },
                { label: "90 ngày", value: "90d" },
              ] as const
            ).map((opt) => (
              <Button
                key={opt.value}
                variant={timeRange === opt.value ? "default" : "ghost"}
                size="sm"
                className="text-xs h-8 px-3"
                onClick={() => setTimeRange(opt.value)}
              >
                {opt.label}
              </Button>
            ))}
          </div>
        }
      />

      {/* Top Level Metric Dimension Cards (5 Dimensions) */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <KpiMetricCard
          label="Điểm Trung bình"
          value={
            score.average_score !== null && score.average_score !== undefined
              ? `${score.average_score}%`
              : "N/A"
          }
          subtext={
            score.total_assessments_taken > 0
              ? `Tỷ lệ đạt ${score.pass_rate ?? 0}% (${score.assessments_passed}/${score.total_assessments_taken})`
              : "Chưa có bài chấm điểm"
          }
          icon={TrendingUp}
          tone="default"
        />

        <KpiMetricCard
          label="Độ chính xác"
          value={
            accuracy.overall_accuracy !== null &&
            accuracy.overall_accuracy !== undefined
              ? `${accuracy.overall_accuracy}%`
              : "N/A"
          }
          subtext={
            accuracy.total_questions_evaluated > 0
              ? `Đúng ${accuracy.total_correct_answers} / ${accuracy.total_questions_evaluated} câu`
              : "Chưa có câu trả lời"
          }
          icon={Target}
          tone="success"
        />

        <KpiMetricCard
          label="Thời lượng TB"
          value={formatDuration(response_time.average_response_time_seconds)}
          subtext={
            response_time.median_response_time_seconds !== null &&
            response_time.median_response_time_seconds !== undefined
              ? `Trung vị: ${formatDuration(response_time.median_response_time_seconds)}`
              : "Chưa có dữ liệu thời gian"
          }
          icon={Clock}
          tone="ai"
        />

        <KpiMetricCard
          label="Thành thạo"
          value={
            mastery.average_mastery_percentage !== null &&
            mastery.average_mastery_percentage !== undefined
              ? `${mastery.average_mastery_percentage}%`
              : "N/A"
          }
          subtext={
            courseBreakdownList.length > 0
              ? `${courseBreakdownList.length} khóa học đã tham gia`
              : "Chưa đủ dữ liệu"
          }
          icon={GraduationCap}
          tone="learning"
        />

        <KpiMetricCard
          label="Chuỗi & Chuyên cần"
          value={`${engagement.current_streak_days} ngày`}
          subtext={`${engagement.active_learning_days_count} ngày tích cực học tập`}
          icon={Flame}
          tone="learning"
        />
      </div>

      {/* Main Tabs for Detailed Analytics Views */}
      <Tabs defaultValue="overview" className="space-y-6">
        <TabsList className="grid grid-cols-2 md:grid-cols-4 w-full md:w-auto h-auto p-1 bg-muted/60">
          <TabsTrigger value="overview" className="text-xs md:text-sm py-2">
            Điểm số &amp; Hiệu suất
          </TabsTrigger>
          <TabsTrigger
            value="accuracy-speed"
            className="text-xs md:text-sm py-2"
          >
            Độ chính xác &amp; Tốc độ
          </TabsTrigger>
          <TabsTrigger value="mastery" className="text-xs md:text-sm py-2">
            Thành thạo Giáo trình
          </TabsTrigger>
          <TabsTrigger value="engagement" className="text-xs md:text-sm py-2">
            Hoạt động &amp; Chuyên cần
          </TabsTrigger>
        </TabsList>

        {/* TAB 1: Score & Performance */}
        <TabsContent value="overview" className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Score Trend Visualizer */}
            <Card className="lg:col-span-2 shadow-none">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <TrendingUp
                    className="w-5 h-5 text-primary"
                    aria-hidden="true"
                  />
                  Tiến triển Điểm số
                </CardTitle>
                <CardDescription>
                  Diễn biến theo thời gian của điểm số các bài kiểm tra đã chấm.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!hasScoreData ? (
                  <div className="py-12 text-center space-y-2">
                    <p className="text-muted-foreground text-sm">
                      Chưa ghi nhận dữ liệu bài kiểm tra nào.
                    </p>
                    <p className="text-xs text-muted-foreground">
                      Hoàn thành bài trắc nghiệm và bài tập để theo dõi diễn
                      biến điểm số.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="p-4 rounded-xl border border-border bg-muted/25 space-y-3">
                      <div className="flex items-center justify-between text-xs text-muted-foreground">
                        <span>Lịch sử bài kiểm tra</span>
                        <span>Điểm %</span>
                      </div>
                      <div className="space-y-2">
                        {scoreTrendList
                          .slice(-8)
                          .map((item: ScoreTrendItem) => (
                            <div
                              key={`${item.assessment_id}-${item.graded_at}`}
                              className="flex items-center gap-3 text-sm py-1.5 border-b border-border/50 last:border-0"
                            >
                              <span className="text-xs font-mono text-muted-foreground w-20 shrink-0">
                                {item.graded_at
                                  ? new Date(
                                      item.graded_at,
                                    ).toLocaleDateString()
                                  : "-"}
                              </span>
                              <span className="font-medium truncate flex-1 text-xs md:text-sm">
                                {item.assessment_title}
                              </span>
                              <div className="w-24 md:w-36">
                                <Progress
                                  value={item.score_percentage}
                                  className="h-2"
                                  indicatorClassName={
                                    item.passed ? "bg-success" : "bg-danger"
                                  }
                                />
                              </div>
                              <span
                                className={`text-xs font-mono font-semibold w-12 text-right tabular-nums ${
                                  item.passed ? "text-success" : "text-danger"
                                }`}
                              >
                                {item.score_percentage}%
                              </span>
                            </div>
                          ))}
                      </div>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Score Summary Metrics */}
            <Card className="shadow-none">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Award
                    className="w-5 h-5 text-brand-amber"
                    aria-hidden="true"
                  />
                  Tổng hợp Kết quả
                </CardTitle>
                <CardDescription>Tổng hợp các lần chấm điểm.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Tổng bài đã chấm
                  </span>
                  <span className="font-mono font-semibold text-sm tabular-nums">
                    {score.total_assessments_taken}
                  </span>
                </div>
                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Số bài Đạt
                  </span>
                  <span className="font-mono font-semibold text-sm text-success tabular-nums">
                    {score.assessments_passed}
                  </span>
                </div>
                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Tỷ lệ Đạt chung
                  </span>
                  <span className="font-mono font-semibold text-sm tabular-nums">
                    {score.pass_rate !== null && score.pass_rate !== undefined
                      ? `${score.pass_rate}%`
                      : "N/A"}
                  </span>
                </div>
                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">
                    Điểm Trung bình
                  </span>
                  <span className="font-mono font-semibold text-sm tabular-nums">
                    {score.average_score !== null &&
                    score.average_score !== undefined
                      ? `${score.average_score}%`
                      : "N/A"}
                  </span>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* TAB 2: Accuracy & Speed */}
        <TabsContent value="accuracy-speed" className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Accuracy Breakdown Card */}
            <Card className="shadow-none">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Target className="w-5 h-5 text-success" aria-hidden="true" />
                  Độ chính xác Câu trả lời
                </CardTitle>
                <CardDescription>
                  Tỷ lệ câu trả lời đúng trên tổng số câu đã chấm qua các lượt
                  làm bài.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                {!hasAccuracyData ? (
                  <div className="py-12 text-center text-muted-foreground text-sm">
                    Chưa có câu trả lời nào được chấm.
                  </div>
                ) : (
                  <>
                    <div className="space-y-2">
                      <div className="flex justify-between text-sm">
                        <span className="text-muted-foreground">
                          Độ chính xác Tổng thể
                        </span>
                        <span className="font-mono font-bold text-success tabular-nums">
                          {accuracy.overall_accuracy}%
                        </span>
                      </div>
                      <Progress
                        value={accuracy.overall_accuracy ?? 0}
                        className="h-2.5"
                        indicatorClassName="bg-success"
                      />
                    </div>

                    <div className="grid grid-cols-3 gap-3 text-center">
                      <div className="p-3 rounded-lg border border-border bg-muted/25">
                        <div className="text-lg font-mono font-bold text-foreground tabular-nums">
                          {accuracy.total_questions_evaluated}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Tổng đã chấm
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border border-success/25 bg-success/10">
                        <div className="text-lg font-mono font-bold text-success tabular-nums">
                          {accuracy.total_correct_answers}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Trả lời đúng
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border border-danger/25 bg-danger/10">
                        <div className="text-lg font-mono font-bold text-danger tabular-nums">
                          {accuracy.total_incorrect_answers}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Chưa đúng
                        </div>
                      </div>
                    </div>

                    {accuracyByAssList.length > 0 && (
                      <div className="space-y-3 pt-2">
                        <h4 className="text-xs font-semibold uppercase text-muted-foreground tracking-wider">
                          Chi tiết theo Bài kiểm tra
                        </h4>
                        <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                          {accuracyByAssList.map(
                            (item: AssessmentAccuracyItem) => (
                              <div
                                key={`${item.assessment_id}-${item.graded_at}`}
                                className="p-3 rounded-lg border border-border bg-card flex items-center justify-between text-sm"
                              >
                                <div className="truncate mr-2">
                                  <p className="font-medium truncate">
                                    {item.assessment_title}
                                  </p>
                                  <p className="text-xs text-muted-foreground">
                                    Đúng {item.correct_count} /{" "}
                                    {item.correct_count + item.incorrect_count}{" "}
                                    câu
                                  </p>
                                </div>
                                <Badge
                                  variant="outline"
                                  className={
                                    (item.accuracy_percentage ?? 0) >= 70
                                      ? "font-mono border-success/30 bg-success/10 text-success"
                                      : "font-mono border-border text-foreground"
                                  }
                                >
                                  {item.accuracy_percentage}%
                                </Badge>
                              </div>
                            ),
                          )}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </CardContent>
            </Card>

            {/* Response Time Breakdown Card */}
            <Card className="shadow-none">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Clock
                    className="w-5 h-5 text-ai-accent"
                    aria-hidden="true"
                  />
                  Thời gian Phản hồi
                </CardTitle>
                <CardDescription>
                  Thời gian tính từ lúc bắt đầu làm bài đến khi nộp bài chính
                  thức.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-6">
                {!hasResponseTimeData ? (
                  <div className="py-12 text-center text-muted-foreground text-sm">
                    Chưa có dữ liệu thời gian phản hồi. Chưa có lượt làm bài có
                    giờ hoàn tất.
                  </div>
                ) : (
                  <>
                    <div className="grid grid-cols-2 gap-3 text-center">
                      <div className="p-3 rounded-lg border border-border bg-muted/25">
                        <div className="text-lg font-mono font-bold tabular-nums">
                          {formatDuration(
                            response_time.fastest_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Nhanh nhất
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border border-border bg-muted/25">
                        <div className="text-lg font-mono font-bold tabular-nums">
                          {formatDuration(
                            response_time.slowest_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Chậm nhất
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 text-center">
                      <div className="p-3 rounded-lg border border-ai-accent/25 bg-ai-soft/65">
                        <div className="text-lg font-mono font-bold text-ai-accent tabular-nums">
                          {formatDuration(
                            response_time.average_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Thời gian Trung bình
                        </div>
                      </div>
                      <div className="p-3 rounded-lg border border-ai-accent/25 bg-ai-soft/65">
                        <div className="text-lg font-mono font-bold text-ai-accent tabular-nums">
                          {formatDuration(
                            response_time.median_response_time_seconds,
                          )}
                        </div>
                        <div className="text-xs text-muted-foreground mt-0.5">
                          Trung vị Thời gian
                        </div>
                      </div>
                    </div>

                    {responseTimeByAssList.length > 0 && (
                      <div className="space-y-3 pt-2">
                        <h4 className="text-xs font-semibold uppercase text-muted-foreground tracking-wider">
                          Thời lượng các lượt làm bài gần đây
                        </h4>
                        <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                          {responseTimeByAssList.map(
                            (item: AssessmentResponseTimeItem) => (
                              <div
                                key={`${item.assessment_id}-${item.submitted_at}`}
                                className="p-3 rounded-lg border bg-card flex items-center justify-between text-sm"
                              >
                                <div className="truncate mr-2">
                                  <p className="font-medium truncate">
                                    {item.assessment_title}
                                  </p>
                                  <p className="text-xs text-muted-foreground">
                                    {item.submitted_at
                                      ? new Date(
                                          item.submitted_at,
                                        ).toLocaleString()
                                      : "Đã hoàn thành"}
                                  </p>
                                </div>
                                <span className="font-mono text-xs font-semibold px-2.5 py-1 rounded-md bg-muted">
                                  {formatDuration(item.duration_seconds)}
                                </span>
                              </div>
                            ),
                          )}
                        </div>
                      </div>
                    )}
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* TAB 3: Curriculum Mastery */}
        <TabsContent value="mastery" className="space-y-6">
          <Card className="shadow-none">
            <CardHeader>
              <CardTitle className="text-lg flex items-center gap-2">
                <GraduationCap
                  className="w-5 h-5 text-ai-accent"
                  aria-hidden="true"
                />
                Tổng quan Thành thạo Khóa học
              </CardTitle>
              <CardDescription>
                Điểm thành thạo kết hợp tỷ lệ hoàn thành bài học (50%) và tỷ lệ
                đạt bài kiểm tra (50%) trên toàn giáo trình đã tham gia.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {!hasMasteryData ? (
                <div className="py-12 text-center space-y-2">
                  <p className="text-muted-foreground text-sm">
                    Chưa đủ dữ liệu đánh giá thành thạo.
                  </p>
                  <p className="text-xs text-muted-foreground">
                    Hãy đăng ký khóa học và bắt đầu hoàn thành bài học để theo
                    dõi mức độ thành thạo giáo trình.
                  </p>
                </div>
              ) : (
                <div className="space-y-4">
                  {courseBreakdownList.map((item: CourseMasteryItem) => (
                    <div
                      key={item.course_id}
                      className="p-4 md:p-5 rounded-xl border border-border bg-card hover:border-primary/40 transition-colors space-y-4"
                    >
                      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                        <div className="space-y-1">
                          <div className="flex items-center gap-2">
                            <h3 className="font-semibold text-base">
                              {item.course_title}
                            </h3>
                            {getMasteryBadge(item.mastery_level)}
                          </div>
                          <p className="text-xs text-muted-foreground">
                            Hoàn thành {item.completed_lessons} /{" "}
                            {item.total_lessons} bài học • Đạt{" "}
                            {item.passed_assessments} / {item.total_assessments}{" "}
                            bài kiểm tra
                          </p>
                        </div>
                        <div className="text-right">
                          <span className="text-xl font-mono font-bold text-primary tabular-nums">
                            {item.mastery_percentage}%
                          </span>
                          <span className="text-xs text-muted-foreground block">
                            Điểm Thành thạo
                          </span>
                        </div>
                      </div>

                      {/* Dual Progress Bars: Lessons and Assessments */}
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-border/60 text-xs">
                        <div className="space-y-1.5">
                          <div className="flex justify-between text-muted-foreground">
                            <span>Hoàn thành Giáo trình</span>
                            <span className="font-mono font-semibold text-foreground tabular-nums">
                              {item.lesson_completion_rate}%
                            </span>
                          </div>
                          <Progress
                            value={item.lesson_completion_rate}
                            className="h-2"
                            indicatorClassName="bg-brand-amber"
                          />
                        </div>
                        <div className="space-y-1.5">
                          <div className="flex justify-between text-muted-foreground">
                            <span>Tỷ lệ Đạt Bài kiểm tra</span>
                            <span className="font-mono font-semibold text-foreground tabular-nums">
                              {item.assessment_pass_rate ?? 0}%
                            </span>
                          </div>
                          <Progress
                            value={item.assessment_pass_rate ?? 0}
                            className="h-2"
                            indicatorClassName="bg-brand-mint"
                          />
                        </div>
                      </div>

                      <div className="flex justify-end pt-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          asChild
                          className="text-xs gap-1"
                        >
                          <Link
                            to="/courses/$courseId"
                            params={{ courseId: item.course_id }}
                          >
                            Đi tới Khóa học{" "}
                            <ExternalLink
                              className="w-3 h-3"
                              aria-hidden="true"
                            />
                          </Link>
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* TAB 4: Activity & Engagement */}
        <TabsContent value="engagement" className="space-y-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Daily Activity Frequency Chart */}
            <Card className="lg:col-span-2 shadow-none">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Calendar
                    className="w-5 h-5 text-primary"
                    aria-hidden="true"
                  />
                  Tần suất Hoạt động 14 ngày
                </CardTitle>
                <CardDescription>
                  Số tương tác hằng ngày kết hợp giữa việc xem bài học và lượt
                  làm bài kiểm tra.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {!hasEngagementData ? (
                  <div className="py-12 text-center text-muted-foreground text-sm">
                    Chưa có hoạt động học tập nào.
                  </div>
                ) : (
                  <div className="space-y-6">
                    {/* CSS/SVG Bar Chart */}
                    <div className="h-44 flex items-end gap-1.5 md:gap-2 pt-6 pb-2 px-2 border-b border-border">
                      {dailyActivityList.map((day: DailyActivityItem) => {
                        const maxVal = Math.max(
                          ...dailyActivityList.map(
                            (d: DailyActivityItem) => d.total_interactions,
                          ),
                          1,
                        )
                        const heightPct = Math.round(
                          (day.total_interactions / maxVal) * 100,
                        )
                        const dateLabel = day.date.slice(5) // MM-DD

                        return (
                          <div
                            key={day.date}
                            className="flex-1 flex flex-col items-center gap-1 group relative h-full justify-end"
                          >
                            {/* Hover tooltip */}
                            <div className="absolute -top-10 hidden group-hover:flex flex-col items-center bg-popover text-popover-foreground text-[10px] px-2 py-1 rounded shadow-md z-10 whitespace-nowrap border border-border">
                              <span className="font-semibold">{day.date}</span>
                              <span>{day.total_interactions} tương tác</span>
                            </div>

                            <div
                              style={{ height: `${Math.max(heightPct, 6)}%` }}
                              className={`w-full max-w-[28px] rounded-t-sm transition-all duration-300 ${
                                day.total_interactions > 0
                                  ? "bg-primary hover:bg-primary/85"
                                  : "bg-muted hover:bg-muted/80"
                              }`}
                            />
                            <span className="text-[10px] text-muted-foreground font-mono truncate w-full text-center">
                              {dateLabel}
                            </span>
                          </div>
                        )
                      })}
                    </div>

                    <div className="flex items-center justify-between text-xs text-muted-foreground px-2">
                      <div className="flex items-center gap-2">
                        <div className="w-3 h-3 rounded-xs bg-primary" />
                        <span>Ngày có học tập</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="w-3 h-3 rounded-xs bg-muted" />
                        <span>Không có hoạt động</span>
                      </div>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Engagement Metrics Summary */}
            <Card className="shadow-none">
              <CardHeader>
                <CardTitle className="text-lg flex items-center gap-2">
                  <Flame
                    className="w-5 h-5 text-brand-amber"
                    aria-hidden="true"
                  />
                  Kỷ luật Học tập
                </CardTitle>
                <CardDescription>
                  Nhịp độ học tập và tính liên tục.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="p-3.5 rounded-lg border border-brand-amber/35 bg-brand-amber/15 flex items-center justify-between">
                  <div>
                    <div className="text-xs text-muted-foreground">
                      Chuỗi hiện tại
                    </div>
                    <div className="text-xl font-mono font-bold text-foreground tabular-nums">
                      {engagement.current_streak_days} Ngày
                    </div>
                  </div>
                  <Flame
                    className="w-7 h-7 text-brand-amber"
                    aria-hidden="true"
                  />
                </div>

                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Tổng số ngày học tích cực
                  </span>
                  <span className="font-mono font-semibold tabular-nums">
                    {engagement.active_learning_days_count}
                  </span>
                </div>

                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Tương tác gần đây (7 ngày)
                  </span>
                  <span className="font-mono font-semibold tabular-nums">
                    {engagement.recent_activity_count_7d}
                  </span>
                </div>

                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Tương tác gần đây (30 ngày)
                  </span>
                  <span className="font-mono font-semibold tabular-nums">
                    {engagement.recent_activity_count_30d}
                  </span>
                </div>

                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Bài học đã hoàn thành
                  </span>
                  <span className="font-mono font-semibold text-success tabular-nums">
                    {engagement.total_lessons_completed}
                  </span>
                </div>

                <div className="p-3 rounded-lg border border-border bg-muted/25 flex justify-between items-center text-sm">
                  <span className="text-muted-foreground">
                    Lượt làm bài kiểm tra
                  </span>
                  <span className="font-mono font-semibold text-primary tabular-nums">
                    {engagement.total_assessment_attempts}
                  </span>
                </div>
              </CardContent>
            </Card>
          </div>
        </TabsContent>
      </Tabs>
    </div>
  )
}
export default LearningAnalyticsPage
