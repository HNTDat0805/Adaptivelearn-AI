import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import {
  Activity,
  ArrowRight,
  BookOpen,
  Brain,
  CheckCircle2,
  Clock,
  Gauge,
  Lightbulb,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Target,
  TrendingDown,
  TrendingUp,
  Zap,
} from "lucide-react"
import { toast } from "sonner"

import {
  AdaptiveService,
  type LearningRecommendation,
  type PacingRecommendation,
  type RemediationPlan,
  type TopicMastery,
} from "@/client"
import {
  AiBadge,
  AiInsightCard,
  ErrorStateCard,
  MasteryIndicator,
} from "@/components/DesignSystem/AdaptivePrimitives"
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
import { Skeleton } from "@/components/ui/skeleton"

export function AdaptiveGuidance() {
  const queryClient = useQueryClient()

  const {
    data: adaptiveData,
    isLoading,
    isError,
    refetch,
    isFetching,
  } = useQuery({
    queryKey: ["adaptiveState", "me"],
    queryFn: async () => {
      const res =
        await AdaptiveService.getMyAdaptiveStateApiV1AdaptiveMeStateGet()
      return res.data
    },
    staleTime: 60 * 1000,
  })

  const evaluateMutation = useMutation({
    mutationFn: async () => {
      const res =
        await AdaptiveService.evaluateMyAdaptiveStateApiV1AdaptiveMeEvaluatePost(
          {
            body: {},
          },
        )
      return res.data
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["adaptiveState", "me"], data)
      toast.success("Đã cập nhật hồ sơ học tập thích ứng AI")
    },
    onError: () => {
      toast.error("Không thể đánh giá lại hồ sơ thích ứng. Vui lòng thử lại.")
    },
  })

  if (isLoading) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div className="space-y-2">
            <Skeleton className="h-6 w-48" />
            <Skeleton className="h-4 w-72" />
          </div>
          <Skeleton className="h-9 w-28" />
        </div>
        <div className="grid gap-4 md:grid-cols-3">
          <Skeleton className="h-44 rounded-xl md:col-span-2" />
          <Skeleton className="h-44 rounded-xl" />
        </div>
      </div>
    )
  }

  if (isError || !adaptiveData) {
    return (
      <Card className="border-border bg-card border-dashed shadow-none">
        <ErrorStateCard
          title="Hướng dẫn Thích ứng AI tạm thời không khả dụng"
          message="Chưa thể tính toán gợi ý thích ứng tại thời điểm này. Bạn vẫn có thể học tiếp theo danh sách bài học thông thường."
          onRetry={() => refetch()}
          retryLabel="Thử phân tích lại"
        />
      </Card>
    )
  }

  const {
    status,
    has_data,
    mastery_summary,
    recommendations = [],
    weak_topics = [],
    pacing,
    remediation_plans = [],
  } = adaptiveData

  // Empty state when user has no learning activity yet
  if (!has_data || status === "NO_DATA") {
    return (
      <AiInsightCard
        title="Hiệu chuẩn Lộ trình Học tập Cá nhân hóa"
        subtitle="Hoàn thành các bài học và bài kiểm tra để kích hoạt điều chỉnh độ khó thời gian thực, theo dõi mức độ thành thạo và nhận gợi ý bước tiếp theo chính xác."
        badgeLabel="Động cơ AI Thích ứng"
        icon={Sparkles}
      >
        <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
          <div className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-1.5">
            <Brain
              className="size-3.5 text-ai-accent shrink-0"
              aria-hidden="true"
            />
            <span className="font-medium text-foreground">
              Mô hình Thành thạo Bayes
            </span>
          </div>
          <div className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-1.5">
            <Gauge
              className="size-3.5 text-primary shrink-0"
              aria-hidden="true"
            />
            <span className="font-medium text-foreground">
              Điều chỉnh Độ khó Động
            </span>
          </div>
          <div className="inline-flex items-center gap-2 rounded-lg border border-border bg-surface px-3 py-1.5">
            <Target
              className="size-3.5 text-brand-amber shrink-0"
              aria-hidden="true"
            />
            <span className="font-medium text-foreground">
              Công cụ Ôn tập Thông minh
            </span>
          </div>
        </div>
      </AiInsightCard>
    )
  }

  const topRecommendation = recommendations[0]

  return (
    <div className="space-y-6">
      {/* Engine Status Banner & Actions */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-border pb-4">
        <div className="flex items-center gap-3">
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-ai-soft text-ai-accent border border-ai-accent/25">
            <Brain className="size-5" aria-hidden="true" />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-xl font-bold tracking-tight text-foreground">
                Hướng dẫn Thích ứng AI
              </h2>
              <StatusBadge status={status} />
            </div>
            <p className="text-xs text-muted-foreground">
              Quỹ đạo học tập thông minh được tính toán từ kết quả gần đây, độ
              chính xác và mức độ thành thạo của bạn.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <Button
            size="sm"
            variant="outline"
            onClick={() => evaluateMutation.mutate()}
            disabled={evaluateMutation.isPending || isFetching}
            className="gap-2 text-xs h-8 bg-surface"
          >
            <RefreshCw
              className={`size-3.5 ${
                evaluateMutation.isPending || isFetching ? "animate-spin" : ""
              }`}
              aria-hidden="true"
            />
            {evaluateMutation.isPending ? "Đang đánh giá lại..." : "Đồng bộ AI"}
          </Button>
        </div>
      </div>

      {/* Mastery Summary Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-5">
        <div className="rounded-lg border border-border bg-card p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Thành thạo Trung bình
          </p>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className="text-xl font-bold font-mono tabular-nums text-foreground">
              {mastery_summary?.average_mastery !== null &&
              mastery_summary?.average_mastery !== undefined
                ? `${Math.round(mastery_summary.average_mastery * 100)}%`
                : "—"}
            </span>
            <span className="text-[11px] text-muted-foreground">
              {mastery_summary?.assessed_topics ?? 0} đã đánh giá
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Chủ đề Mạnh
          </p>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className="text-xl font-bold font-mono tabular-nums text-success">
              {mastery_summary?.strong_topic_ids?.length ?? 0}
            </span>
            <span className="text-[11px] text-muted-foreground">
              thành thạo
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Chủ đề Yếu
          </p>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span
              className={`text-xl font-bold font-mono tabular-nums ${
                (mastery_summary?.weak_topic_ids?.length ?? 0) > 0
                  ? "text-danger"
                  : "text-muted-foreground"
              }`}
            >
              {mastery_summary?.weak_topic_ids?.length ?? 0}
            </span>
            <span className="text-[11px] text-muted-foreground">
              cần ôn tập
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-border bg-card p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Phạm vi Chương trình
          </p>
          <div className="mt-1.5 flex items-baseline gap-2">
            <span className="text-xl font-bold font-mono tabular-nums text-foreground">
              {mastery_summary?.total_topics ?? 0}
            </span>
            <span className="text-[11px] text-muted-foreground">
              tổng bài học
            </span>
          </div>
        </div>

        <div className="col-span-2 sm:col-span-4 lg:col-span-1 rounded-lg border border-border bg-card p-3.5">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Nhịp độ Học tập
          </p>
          <div className="mt-1.5 flex items-center gap-2">
            <PacingBadge level={pacing?.level} />
          </div>
        </div>
      </div>

      {/* Main Core Widgets: Top Recommendation & Pacing */}
      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left 2 Cols: Primary Recommendation Spotlight */}
        <div className="lg:col-span-2">
          {topRecommendation ? (
            <RecommendationSpotlightCard rec={topRecommendation} />
          ) : (
            <Card className="h-full flex flex-col justify-center items-center p-8 text-center border-dashed shadow-none bg-card">
              <CheckCircle2
                className="size-9 text-success mb-2.5"
                aria-hidden="true"
              />
              <CardTitle className="text-base">
                Đã hoàn thành các đề xuất
              </CardTitle>
              <CardDescription className="text-xs max-w-sm mt-1">
                Bạn đã hoàn tất tất cả các gợi ý hiện tại cho khóa học đã đăng
                ký. Hãy tiếp tục khám phá bài giảng hoặc làm bài kiểm tra.
              </CardDescription>
            </Card>
          )}
        </div>

        {/* Right 1 Col: Pacing Suggestion Card */}
        <div>
          <PacingCard pacing={pacing} />
        </div>
      </div>

      {/* Remediation & Weak Topics Section */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Weak Topics Attention List */}
        <WeakTopicsCard weakTopics={weak_topics} />

        {/* Suggested Review / Remediation Action Card */}
        <RemediationCard remediationPlans={remediation_plans} />
      </div>
    </div>
  )
}

function StatusBadge({ status }: { status?: string }) {
  switch (status) {
    case "ADVANCING":
      return (
        <Badge
          variant="outline"
          className="bg-ai-soft text-ai-accent border-ai-accent/30 gap-1 text-[11px]"
        >
          <Sparkles className="size-3" aria-hidden="true" />
          Tiến bộ tốt
        </Badge>
      )
    case "ON_TRACK":
      return (
        <Badge
          variant="outline"
          className="bg-success/10 text-success border-success/25 gap-1 text-[11px]"
        >
          <CheckCircle2 className="size-3" aria-hidden="true" />
          Đúng tiến độ
        </Badge>
      )
    case "IN_PROGRESS":
      return (
        <Badge
          variant="outline"
          className="bg-info/10 text-info border-info/25 gap-1 text-[11px]"
        >
          <Target className="size-3" aria-hidden="true" />
          Đang thực hiện
        </Badge>
      )
    case "NEEDS_SUPPORT":
      return (
        <Badge
          variant="outline"
          className="bg-danger/10 text-danger border-danger/25 gap-1 text-[11px]"
        >
          <ShieldAlert className="size-3" aria-hidden="true" />
          Cần hỗ trợ
        </Badge>
      )
    default:
      return (
        <Badge variant="outline" className="text-muted-foreground text-[11px]">
          Đang hiệu chuẩn
        </Badge>
      )
  }
}

function PacingBadge({ level }: { level?: string }) {
  switch (level) {
    case "FASTER":
      return (
        <Badge
          variant="outline"
          className="bg-info/10 text-info border-info/25 text-[11px] gap-1 font-semibold"
        >
          <Zap className="size-3" aria-hidden="true" />
          Tăng tốc
        </Badge>
      )
    case "SLOWER":
      return (
        <Badge
          variant="outline"
          className="bg-warning/12 text-warning border-warning/30 text-[11px] gap-1 font-semibold"
        >
          <Clock className="size-3" aria-hidden="true" />
          Chậm lại để củng cố
        </Badge>
      )
    default:
      return (
        <Badge
          variant="outline"
          className="bg-success/10 text-success border-success/25 text-[11px] gap-1 font-semibold"
        >
          <Activity className="size-3" aria-hidden="true" />
          Ổn định &amp; Cân bằng
        </Badge>
      )
  }
}

function DifficultyBadge({ difficulty }: { difficulty?: string | null }) {
  if (!difficulty) return null
  const diff = difficulty.toUpperCase()
  switch (diff) {
    case "HARD":
      return (
        <Badge
          variant="outline"
          className="bg-danger/10 text-danger border-danger/25 text-[10px] font-semibold uppercase"
        >
          Độ khó: Cao
        </Badge>
      )
    case "EASY":
      return (
        <Badge
          variant="outline"
          className="bg-success/10 text-success border-success/25 text-[10px] font-semibold uppercase"
        >
          Độ khó: Cơ bản
        </Badge>
      )
    default:
      return (
        <Badge
          variant="outline"
          className="bg-warning/12 text-warning border-warning/30 text-[10px] font-semibold uppercase"
        >
          Độ khó: Trung bình
        </Badge>
      )
  }
}

function RecommendationTypeBadge({ type }: { type: string }) {
  switch (type) {
    case "REMEDIATION":
      return (
        <Badge
          variant="outline"
          className="bg-danger/10 text-danger border-danger/25 text-[11px] gap-1"
        >
          <ShieldAlert className="size-3" aria-hidden="true" />
          Ôn tập củng cố
        </Badge>
      )
    case "REVIEW":
      return (
        <Badge
          variant="outline"
          className="bg-warning/12 text-warning border-warning/30 text-[11px] gap-1"
        >
          <RotateCcw className="size-3" aria-hidden="true" />
          Xem lại chủ đề
        </Badge>
      )
    case "PRACTICE":
      return (
        <Badge
          variant="outline"
          className="bg-ai-soft text-ai-accent border-ai-accent/30 text-[11px] gap-1"
        >
          <Target className="size-3" aria-hidden="true" />
          Luyện tập trọng tâm
        </Badge>
      )
    case "ASSESSMENT":
      return (
        <Badge
          variant="outline"
          className="bg-success/10 text-success border-success/25 text-[11px] gap-1"
        >
          <Sparkles className="size-3" aria-hidden="true" />
          Đánh giá thành thạo
        </Badge>
      )
    default:
      return (
        <Badge
          variant="outline"
          className="bg-primary/10 text-primary border-primary/25 text-[11px] gap-1"
        >
          <BookOpen className="size-3" aria-hidden="true" />
          Bài học tiếp theo
        </Badge>
      )
  }
}

function RecommendationSpotlightCard({ rec }: { rec: LearningRecommendation }) {
  const getActionTarget = () => {
    if (rec.target_type === "LESSON") {
      return {
        to: "/courses/$courseId/lessons/$lessonId" as const,
        params: {
          courseId: rec.course_id,
          lessonId: rec.target_id,
        },
      }
    }
    if (rec.target_type === "ASSESSMENT") {
      return {
        to: "/assessments/$assessmentId" as const,
        params: {
          assessmentId: rec.target_id,
        },
      }
    }
    return {
      to: "/courses/$courseId" as const,
      params: {
        courseId: rec.course_id,
      },
    }
  }

  const actionTarget = getActionTarget()

  return (
    <Card className="overflow-hidden border-ai-accent/25 bg-card shadow-none h-full flex flex-col justify-between">
      <CardHeader className="bg-ai-soft/50 border-b border-ai-accent/15 pb-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 flex-wrap">
            <AiBadge label="AI Đề xuất" />
            <RecommendationTypeBadge type={rec.recommendation_type} />
            <DifficultyBadge difficulty={rec.suggested_difficulty} />
          </div>
          <span className="text-[11px] font-mono text-muted-foreground flex items-center gap-1">
            <Lightbulb
              className="size-3.5 text-brand-amber"
              aria-hidden="true"
            />
            Ưu tiên #{rec.priority} ({Math.round(rec.confidence * 100)}% phù
            hợp)
          </span>
        </div>

        <CardTitle className="text-xl md:text-2xl font-bold tracking-tight mt-2 text-foreground">
          {rec.title}
        </CardTitle>

        <CardDescription className="text-xs text-muted-foreground mt-1 flex items-start gap-1.5">
          <span className="text-foreground font-medium shrink-0">
            Lý do đề xuất:
          </span>
          <span>{rec.reason}</span>
        </CardDescription>
      </CardHeader>

      <CardContent className="pt-4 pb-4 space-y-3">
        {rec.context && Object.keys(rec.context).length > 0 && (
          <div className="flex flex-wrap gap-2 text-[11px] font-mono text-muted-foreground">
            {rec.context.accuracy !== undefined &&
              rec.context.accuracy !== null && (
                <div className="rounded-md bg-muted border border-border/60 px-2.5 py-0.5">
                  Độ chính xác: {Math.round(Number(rec.context.accuracy) * 100)}
                  %
                </div>
              )}
            {rec.context.mastery_score !== undefined &&
              rec.context.mastery_score !== null && (
                <div className="rounded-md bg-muted border border-border/60 px-2.5 py-0.5">
                  Thành thạo:{" "}
                  {Math.round(Number(rec.context.mastery_score) * 100)}%
                </div>
              )}
            {rec.context.step_index !== undefined && (
              <div className="rounded-md bg-muted border border-border/60 px-2.5 py-0.5">
                Bước {String(rec.context.step_index)}
              </div>
            )}
          </div>
        )}
      </CardContent>

      <CardFooter className="pt-0">
        <Link {...actionTarget} className="w-full sm:w-auto">
          <Button className="w-full sm:w-auto gap-2 font-medium shadow-none">
            <span>Bắt đầu hoạt động</span>
            <ArrowRight className="size-4" aria-hidden="true" />
          </Button>
        </Link>
      </CardFooter>
    </Card>
  )
}

function PacingCard({ pacing }: { pacing?: PacingRecommendation }) {
  if (!pacing) return null

  return (
    <Card className="border-border bg-card shadow-none h-full flex flex-col justify-between">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
            <Gauge className="size-3.5 text-primary" aria-hidden="true" />
            Nhịp độ học tập
          </CardTitle>
          <PacingBadge level={pacing.level} />
        </div>
      </CardHeader>

      <CardContent className="space-y-4 py-2">
        <p className="text-xs text-muted-foreground leading-relaxed">
          {pacing.reason}
        </p>

        <div className="space-y-2.5 pt-2 border-t border-border">
          {pacing.recent_accuracy !== null &&
          pacing.recent_accuracy !== undefined ? (
            <MasteryIndicator
              label="Độ chính xác gần đây"
              value={pacing.recent_accuracy * 100}
              tone="ai"
            />
          ) : (
            <div className="flex justify-between text-xs">
              <span className="text-muted-foreground">
                Độ chính xác gần đây
              </span>
              <span className="font-semibold text-foreground">Chờ bài làm</span>
            </div>
          )}

          <div className="flex justify-between text-xs pt-1">
            <span className="text-muted-foreground">Thành thạo trung bình</span>
            <span className="font-mono font-semibold text-foreground tabular-nums">
              {pacing.mean_mastery !== null && pacing.mean_mastery !== undefined
                ? `${Math.round(pacing.mean_mastery * 100)}%`
                : "—"}
            </span>
          </div>

          <div className="flex justify-between text-xs pt-1">
            <span className="text-muted-foreground">Tỷ lệ hoàn thành</span>
            <span className="font-mono font-semibold text-foreground tabular-nums">
              {pacing.completion_rate !== null &&
              pacing.completion_rate !== undefined
                ? `${Math.round(pacing.completion_rate * 100)}%`
                : "—"}
            </span>
          </div>
        </div>
      </CardContent>

      <CardFooter className="pt-2 text-[11px] font-mono text-muted-foreground">
        <span>Độ tin cậy: {Math.round((pacing.confidence ?? 0) * 100)}%</span>
      </CardFooter>
    </Card>
  )
}

function WeakTopicsCard({ weakTopics }: { weakTopics: TopicMastery[] }) {
  return (
    <Card className="border-border bg-card shadow-none flex flex-col justify-between">
      <CardHeader className="pb-3 border-b border-border">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="text-sm font-bold flex items-center gap-2">
            <ShieldAlert className="size-4 text-warning" aria-hidden="true" />
            <span>Chủ đề cần chú ý</span>
          </CardTitle>
          <Badge variant="outline" className="text-[11px] font-mono">
            {weakTopics.length} chủ đề
          </Badge>
        </div>
        <CardDescription className="text-xs">
          Được xác định dựa trên điểm thành thạo thấp, xu hướng gần đây hoặc lỗi
          lặp lại.
        </CardDescription>
      </CardHeader>

      <CardContent className="p-4 flex-1">
        {weakTopics.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-6 text-center space-y-2">
            <CheckCircle2
              className="size-8 text-success/85"
              aria-hidden="true"
            />
            <p className="text-xs font-semibold text-foreground">
              Không có lỗ hổng kiến thức nghiêm trọng
            </p>
            <p className="text-[11px] text-muted-foreground max-w-xs">
              Mọi chủ đề đã đánh giá của bạn hiện đều đạt hoặc vượt chuẩn thành
              thạo kỳ vọng.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {weakTopics.map((topic) => (
              <div
                key={topic.topic_id}
                className="flex items-center justify-between gap-3 p-2.5 rounded-lg border border-border bg-surface hover:border-warning/50 transition-colors"
              >
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium truncate text-foreground">
                      {topic.topic_title}
                    </span>
                    <TrendIndicator trend={topic.trend} />
                  </div>
                  <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
                    <span>
                      Thành thạo:{" "}
                      <span className="font-mono font-semibold text-foreground">
                        {topic.mastery_score !== null &&
                        topic.mastery_score !== undefined
                          ? `${Math.round(topic.mastery_score * 100)}%`
                          : "0%"}
                      </span>
                    </span>
                    <span>•</span>
                    <span>
                      Đề xuất:{" "}
                      <span className="font-medium text-warning uppercase">
                        {topic.recommended_difficulty}
                      </span>
                    </span>
                    {topic.consecutive_incorrect > 0 && (
                      <>
                        <span>•</span>
                        <span className="text-danger">
                          sai liên tiếp {topic.consecutive_incorrect} câu
                        </span>
                      </>
                    )}
                  </div>
                </div>

                <Link
                  to="/courses/$courseId/lessons/$lessonId"
                  params={{
                    courseId: topic.course_id,
                    lessonId: topic.topic_id,
                  }}
                >
                  <Button size="sm" variant="secondary" className="h-7 text-xs">
                    Ôn tập
                  </Button>
                </Link>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function RemediationCard({
  remediationPlans,
}: {
  remediationPlans: RemediationPlan[]
}) {
  return (
    <Card className="border-border bg-card shadow-none flex flex-col justify-between">
      <CardHeader className="pb-3 border-b border-border">
        <div className="flex items-center justify-between gap-2">
          <CardTitle className="text-sm font-bold flex items-center gap-2">
            <RotateCcw className="size-4 text-ai-accent" aria-hidden="true" />
            <span>Kế hoạch Củng cố Trọng tâm</span>
          </CardTitle>
          <Badge variant="outline" className="text-[11px] font-mono">
            {remediationPlans.length} hành động
          </Badge>
        </div>
        <CardDescription className="text-xs">
          Lộ trình ôn tập có hệ thống giúp khắc phục các hiểu nhầm kiến thức.
        </CardDescription>
      </CardHeader>

      <CardContent className="p-4 flex-1">
        {remediationPlans.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-6 text-center space-y-2">
            <Sparkles className="size-8 text-ai-accent/70" aria-hidden="true" />
            <p className="text-xs font-semibold text-foreground">
              Không cần ôn tập bổ sung
            </p>
            <p className="text-[11px] text-muted-foreground max-w-xs">
              Không có can thiệp củng cố nào đang chờ xử lý. Bạn đã sẵn sàng học
              các khái niệm mới.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {remediationPlans.map((plan) => (
              <div
                key={plan.topic_id}
                className="p-3 rounded-lg border border-border bg-muted/35 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <h4 className="text-xs font-semibold text-foreground">
                    {plan.topic_title}
                  </h4>
                  <Badge
                    variant="outline"
                    className="text-[10px] text-warning border-warning/30 bg-warning/10"
                  >
                    Cần thực hiện
                  </Badge>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  {plan.summary}
                </p>

                {plan.steps && plan.steps.length > 0 && (
                  <div className="pt-1.5 space-y-1.5 border-t border-border/60">
                    {plan.steps.map((step, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between gap-2 text-xs"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="size-4 shrink-0 rounded-full bg-ai-soft text-ai-accent border border-ai-accent/25 text-[10px] flex items-center justify-center font-bold font-mono">
                            {idx + 1}
                          </span>
                          <span className="truncate text-foreground font-medium">
                            {step.title}
                          </span>
                        </div>
                        <RemediationStepAction
                          step={step}
                          courseId={plan.course_id}
                        />
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function RemediationStepAction({
  step,
  courseId,
}: {
  step: RemediationPlan["steps"][number]
  courseId: string
}) {
  if (step.target_type === "LESSON") {
    return (
      <Link
        to="/courses/$courseId/lessons/$lessonId"
        params={{
          courseId,
          lessonId: step.target_id,
        }}
      >
        <Button size="sm" variant="ghost" className="h-6 text-[11px] px-2">
          Mở bài học
        </Button>
      </Link>
    )
  }
  if (step.target_type === "ASSESSMENT") {
    return (
      <Link
        to="/assessments/$assessmentId"
        params={{
          assessmentId: step.target_id,
        }}
      >
        <Button size="sm" variant="ghost" className="h-6 text-[11px] px-2">
          Làm bài kiểm tra
        </Button>
      </Link>
    )
  }
  return null
}

function TrendIndicator({ trend }: { trend?: string }) {
  if (!trend) return null
  switch (trend) {
    case "IMPROVING":
      return (
        <span className="text-[10px] text-success flex items-center gap-0.5">
          <TrendingUp className="size-3" aria-hidden="true" /> Đang tiến bộ
        </span>
      )
    case "DECLINING":
      return (
        <span className="text-[10px] text-warning flex items-center gap-0.5">
          <TrendingDown className="size-3" aria-hidden="true" /> Giảm nhẹ
        </span>
      )
    case "REGRESSING":
      return (
        <span className="text-[10px] text-danger flex items-center gap-0.5">
          <TrendingDown className="size-3" aria-hidden="true" /> Đang suy giảm
        </span>
      )
    default:
      return null
  }
}
