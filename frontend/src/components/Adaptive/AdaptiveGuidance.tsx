import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import {
  Activity,
  AlertTriangle,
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
      toast.success("AI Adaptive Profile updated successfully")
    },
    onError: () => {
      toast.error("Failed to re-evaluate adaptive profile. Please try again.")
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
      <Card className="border-border/60 bg-card/40 border-dashed">
        <CardContent className="flex flex-col items-center justify-center py-8 text-center space-y-3">
          <div className="rounded-full bg-amber-500/10 p-3 text-amber-500">
            <AlertTriangle className="size-6" />
          </div>
          <div className="space-y-1">
            <p className="text-sm font-semibold">
              AI Adaptive Guidance temporarily unavailable
            </p>
            <p className="text-xs text-muted-foreground max-w-md">
              Unable to compute adaptive recommendations at this moment. You can
              continue standard curriculum navigation.
            </p>
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => refetch()}
            className="gap-2 text-xs"
          >
            <RefreshCw className="size-3.5" />
            Retry AI Evaluation
          </Button>
        </CardContent>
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

  // Empty state when student has no activity yet
  if (!has_data || status === "NO_DATA") {
    return (
      <Card className="relative overflow-hidden border-border/80 bg-linear-to-br from-card via-card to-primary/5">
        <CardHeader className="pb-3">
          <div className="flex items-center gap-2 text-xs font-semibold text-primary uppercase tracking-wider">
            <Sparkles className="size-4 animate-pulse text-primary" />
            <span>AI Adaptive Learning Engine</span>
          </div>
          <CardTitle className="text-lg">
            Personalized Learning Path Calibration
          </CardTitle>
          <CardDescription className="text-xs">
            Start completing lessons and assessments to unlock real-time
            difficulty adaptation, mastery tracking, and precision next-step
            recommendations.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
            <div className="flex items-center gap-1.5">
              <Brain className="size-4 text-primary" />
              <span>Bayesian Mastery Modeling</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Gauge className="size-4 text-primary" />
              <span>Dynamic Difficulty Steering</span>
            </div>
            <div className="flex items-center gap-1.5">
              <Target className="size-4 text-primary" />
              <span>Smart Remediation Engine</span>
            </div>
          </div>
        </CardContent>
      </Card>
    )
  }

  const topRecommendation = recommendations[0]

  return (
    <div className="space-y-6">
      {/* Engine Status Banner & Actions */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-border/40 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary shadow-xs">
            <Brain className="size-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold tracking-tight">
                AI Adaptive Guidance
              </h2>
              <StatusBadge status={status} />
            </div>
            <p className="text-xs text-muted-foreground">
              Intelligent learning trajectory computed from your recent
              performance, accuracy, and mastery signals.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => evaluateMutation.mutate()}
            disabled={evaluateMutation.isPending || isFetching}
            className="gap-2 text-xs h-8"
          >
            <RefreshCw
              className={`size-3.5 ${
                evaluateMutation.isPending || isFetching ? "animate-spin" : ""
              }`}
            />
            {evaluateMutation.isPending ? "Re-evaluating..." : "Sync AI Engine"}
          </Button>
        </div>
      </div>

      {/* Mastery Summary Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-5">
        <div className="rounded-lg border border-border/50 bg-card/40 p-3 shadow-xs">
          <p className="text-[11px] font-medium text-muted-foreground">
            Average Mastery
          </p>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-xl font-bold">
              {mastery_summary?.average_mastery !== null &&
              mastery_summary?.average_mastery !== undefined
                ? `${Math.round(mastery_summary.average_mastery * 100)}%`
                : "—"}
            </span>
            <span className="text-[10px] text-muted-foreground">
              {mastery_summary?.assessed_topics ?? 0} assessed
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-border/50 bg-card/40 p-3 shadow-xs">
          <p className="text-[11px] font-medium text-muted-foreground">
            Strong Topics
          </p>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-xl font-bold text-emerald-500">
              {mastery_summary?.strong_topic_ids?.length ?? 0}
            </span>
            <span className="text-[10px] text-muted-foreground">
              proficient
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-border/50 bg-card/40 p-3 shadow-xs">
          <p className="text-[11px] font-medium text-muted-foreground">
            Weak Topics
          </p>
          <div className="mt-1 flex items-baseline gap-2">
            <span
              className={`text-xl font-bold ${
                (mastery_summary?.weak_topic_ids?.length ?? 0) > 0
                  ? "text-rose-500"
                  : "text-muted-foreground"
              }`}
            >
              {mastery_summary?.weak_topic_ids?.length ?? 0}
            </span>
            <span className="text-[10px] text-muted-foreground">
              requiring review
            </span>
          </div>
        </div>

        <div className="rounded-lg border border-border/50 bg-card/40 p-3 shadow-xs">
          <p className="text-[11px] font-medium text-muted-foreground">
            Curriculum Scope
          </p>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="text-xl font-bold text-foreground">
              {mastery_summary?.total_topics ?? 0}
            </span>
            <span className="text-[10px] text-muted-foreground">
              total lessons
            </span>
          </div>
        </div>

        <div className="col-span-2 sm:col-span-4 lg:col-span-1 rounded-lg border border-border/50 bg-card/40 p-3 shadow-xs">
          <p className="text-[11px] font-medium text-muted-foreground">
            Pacing Cadence
          </p>
          <div className="mt-1 flex items-center gap-2">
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
            <Card className="h-full flex flex-col justify-center items-center p-8 text-center border-dashed">
              <CheckCircle2 className="size-10 text-emerald-500 mb-2" />
              <CardTitle className="text-base">Curriculum Up-to-Date</CardTitle>
              <CardDescription className="text-xs max-w-sm mt-1">
                You have fulfilled all active recommendations for your current
                enrolled courses. Continue exploring your lessons or take an
                assessment.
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
        <Badge className="bg-linear-to-r from-purple-500/20 to-indigo-500/20 text-purple-400 border-purple-500/30 gap-1 text-[11px]">
          <Sparkles className="size-3" />
          Advancing
        </Badge>
      )
    case "ON_TRACK":
      return (
        <Badge className="bg-emerald-500/10 text-emerald-500 border-emerald-500/20 gap-1 text-[11px]">
          <CheckCircle2 className="size-3" />
          On Track
        </Badge>
      )
    case "IN_PROGRESS":
      return (
        <Badge className="bg-blue-500/10 text-blue-500 border-blue-500/20 gap-1 text-[11px]">
          <Target className="size-3" />
          In Progress
        </Badge>
      )
    case "NEEDS_SUPPORT":
      return (
        <Badge className="bg-rose-500/10 text-rose-500 border-rose-500/20 gap-1 text-[11px]">
          <ShieldAlert className="size-3" />
          Needs Support
        </Badge>
      )
    default:
      return (
        <Badge variant="outline" className="text-muted-foreground text-[11px]">
          Calibrating
        </Badge>
      )
  }
}

function PacingBadge({ level }: { level?: string }) {
  switch (level) {
    case "FASTER":
      return (
        <Badge className="bg-blue-500/10 text-blue-500 border-blue-500/20 text-[11px] gap-1 font-semibold">
          <Zap className="size-3" />
          Accelerated
        </Badge>
      )
    case "SLOWER":
      return (
        <Badge className="bg-amber-500/10 text-amber-500 border-amber-500/20 text-[11px] gap-1 font-semibold">
          <Clock className="size-3" />
          Deliberate
        </Badge>
      )
    default:
      return (
        <Badge className="bg-emerald-500/10 text-emerald-500 border-emerald-500/20 text-[11px] gap-1 font-semibold">
          <Activity className="size-3" />
          Steady & Balanced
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
        <Badge className="bg-rose-500/15 text-rose-400 border-rose-500/30 text-[10px] font-semibold uppercase">
          Hard Difficulty
        </Badge>
      )
    case "EASY":
      return (
        <Badge className="bg-emerald-500/15 text-emerald-400 border-emerald-500/30 text-[10px] font-semibold uppercase">
          Easy Difficulty
        </Badge>
      )
    default:
      return (
        <Badge className="bg-amber-500/15 text-amber-400 border-amber-500/30 text-[10px] font-semibold uppercase">
          Medium Difficulty
        </Badge>
      )
  }
}

function RecommendationTypeBadge({ type }: { type: string }) {
  switch (type) {
    case "REMEDIATION":
      return (
        <Badge className="bg-rose-500/15 text-rose-400 border-rose-500/30 text-[11px] gap-1">
          <ShieldAlert className="size-3" />
          Remediation
        </Badge>
      )
    case "REVIEW":
      return (
        <Badge className="bg-amber-500/15 text-amber-400 border-amber-500/30 text-[11px] gap-1">
          <RotateCcw className="size-3" />
          Review Topic
        </Badge>
      )
    case "PRACTICE":
      return (
        <Badge className="bg-indigo-500/15 text-indigo-400 border-indigo-500/30 text-[11px] gap-1">
          <Target className="size-3" />
          Targeted Practice
        </Badge>
      )
    case "ASSESSMENT":
      return (
        <Badge className="bg-emerald-500/15 text-emerald-400 border-emerald-500/30 text-[11px] gap-1">
          <Sparkles className="size-3" />
          Evaluate Mastery
        </Badge>
      )
    default:
      return (
        <Badge className="bg-primary/15 text-primary border-primary/30 text-[11px] gap-1">
          <BookOpen className="size-3" />
          Next Lesson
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
    <Card className="relative overflow-hidden border-primary/30 bg-linear-to-br from-primary/10 via-card to-card backdrop-blur-sm shadow-md h-full flex flex-col justify-between">
      <div className="absolute right-0 top-0 -mt-6 -mr-6 h-36 w-36 rounded-full bg-primary/10 blur-3xl pointer-events-none" />

      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <RecommendationTypeBadge type={rec.recommendation_type} />
            <DifficultyBadge difficulty={rec.suggested_difficulty} />
          </div>
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Lightbulb className="size-3.5 text-amber-400" />
            Priority #{rec.priority} ({Math.round(rec.confidence * 100)}% match)
          </span>
        </div>

        <CardTitle className="text-xl md:text-2xl font-bold tracking-tight mt-2 text-foreground">
          {rec.title}
        </CardTitle>

        <CardDescription className="text-xs text-muted-foreground mt-1 flex items-start gap-1.5">
          <span className="text-foreground font-medium">Why recommended:</span>
          <span>{rec.reason}</span>
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-3 pb-4">
        {rec.context && Object.keys(rec.context).length > 0 && (
          <div className="flex flex-wrap gap-2 text-[11px] text-muted-foreground">
            {rec.context.accuracy !== undefined &&
              rec.context.accuracy !== null && (
                <div className="rounded bg-secondary/60 px-2 py-0.5">
                  Accuracy: {Math.round(Number(rec.context.accuracy) * 100)}%
                </div>
              )}
            {rec.context.mastery_score !== undefined &&
              rec.context.mastery_score !== null && (
                <div className="rounded bg-secondary/60 px-2 py-0.5">
                  Mastery: {Math.round(Number(rec.context.mastery_score) * 100)}
                  %
                </div>
              )}
            {rec.context.step_index !== undefined && (
              <div className="rounded bg-secondary/60 px-2 py-0.5">
                Step {String(rec.context.step_index)}
              </div>
            )}
          </div>
        )}
      </CardContent>

      <CardFooter className="pt-0">
        <Link {...actionTarget} className="w-full sm:w-auto">
          <Button className="w-full sm:w-auto gap-2 font-medium shadow-sm">
            <span>Start Activity</span>
            <ArrowRight className="size-4" />
          </Button>
        </Link>
      </CardFooter>
    </Card>
  )
}

function PacingCard({ pacing }: { pacing?: PacingRecommendation }) {
  if (!pacing) return null

  return (
    <Card className="border-border/70 bg-card/60 backdrop-blur-xs h-full flex flex-col justify-between">
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between">
          <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
            <Gauge className="size-3.5 text-primary" />
            Pacing Cadence
          </CardTitle>
          <PacingBadge level={pacing.level} />
        </div>
      </CardHeader>

      <CardContent className="space-y-4 py-2">
        <p className="text-xs text-muted-foreground leading-relaxed">
          {pacing.reason}
        </p>

        <div className="space-y-2 pt-2 border-t border-border/40">
          <div className="flex justify-between text-xs">
            <span className="text-muted-foreground">Recent Accuracy</span>
            <span className="font-semibold text-foreground">
              {pacing.recent_accuracy !== null &&
              pacing.recent_accuracy !== undefined
                ? `${Math.round(pacing.recent_accuracy * 100)}%`
                : "Awaiting attempts"}
            </span>
          </div>
          {pacing.recent_accuracy !== null &&
            pacing.recent_accuracy !== undefined && (
              <Progress
                value={pacing.recent_accuracy * 100}
                className="h-1.5"
              />
            )}

          <div className="flex justify-between text-xs pt-1">
            <span className="text-muted-foreground">Mean Mastery</span>
            <span className="font-semibold text-foreground">
              {pacing.mean_mastery !== null && pacing.mean_mastery !== undefined
                ? `${Math.round(pacing.mean_mastery * 100)}%`
                : "—"}
            </span>
          </div>

          <div className="flex justify-between text-xs pt-1">
            <span className="text-muted-foreground">Completion Rate</span>
            <span className="font-semibold text-foreground">
              {pacing.completion_rate !== null &&
              pacing.completion_rate !== undefined
                ? `${Math.round(pacing.completion_rate * 100)}%`
                : "—"}
            </span>
          </div>
        </div>
      </CardContent>

      <CardFooter className="pt-2 text-[11px] text-muted-foreground">
        <span>Confidence: {Math.round((pacing.confidence ?? 0) * 100)}%</span>
      </CardFooter>
    </Card>
  )
}

function WeakTopicsCard({ weakTopics }: { weakTopics: TopicMastery[] }) {
  return (
    <Card className="border-border/70 bg-card/60 backdrop-blur-xs flex flex-col justify-between">
      <CardHeader className="pb-3 border-b border-border/40">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-bold flex items-center gap-2">
            <ShieldAlert className="size-4 text-amber-500" />
            <span>Topics Requiring Attention</span>
          </CardTitle>
          <Badge variant="outline" className="text-[11px]">
            {weakTopics.length} {weakTopics.length === 1 ? "Topic" : "Topics"}
          </Badge>
        </div>
        <CardDescription className="text-xs">
          Identified based on low mastery scores, recent performance trends, or
          repeated errors.
        </CardDescription>
      </CardHeader>

      <CardContent className="p-4 flex-1">
        {weakTopics.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-6 text-center space-y-2">
            <CheckCircle2 className="size-8 text-emerald-500/80" />
            <p className="text-xs font-semibold text-foreground">
              No Critical Knowledge Gaps
            </p>
            <p className="text-[11px] text-muted-foreground max-w-xs">
              All your assessed topics currently meet or exceed expected
              proficiency benchmarks.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {weakTopics.map((topic) => (
              <div
                key={topic.topic_id}
                className="flex items-center justify-between gap-3 p-2.5 rounded-lg border border-border/40 bg-card/80 hover:border-amber-500/30 transition"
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
                      Mastery:{" "}
                      <span className="font-semibold text-foreground">
                        {topic.mastery_score !== null &&
                        topic.mastery_score !== undefined
                          ? `${Math.round(topic.mastery_score * 100)}%`
                          : "0%"}
                      </span>
                    </span>
                    <span>•</span>
                    <span>
                      Suggested:{" "}
                      <span className="font-medium text-amber-500 uppercase">
                        {topic.recommended_difficulty}
                      </span>
                    </span>
                    {topic.consecutive_incorrect > 0 && (
                      <>
                        <span>•</span>
                        <span className="text-rose-400">
                          {topic.consecutive_incorrect} misses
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
                    Review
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
    <Card className="border-border/70 bg-card/60 backdrop-blur-xs flex flex-col justify-between">
      <CardHeader className="pb-3 border-b border-border/40">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-bold flex items-center gap-2">
            <RotateCcw className="size-4 text-primary" />
            <span>Targeted Remediation Plans</span>
          </CardTitle>
          <Badge variant="outline" className="text-[11px]">
            {remediationPlans.length}{" "}
            {remediationPlans.length === 1 ? "Action" : "Actions"}
          </Badge>
        </div>
        <CardDescription className="text-xs">
          Structured recovery pathways generated to systematically resolve
          misconceptions.
        </CardDescription>
      </CardHeader>

      <CardContent className="p-4 flex-1">
        {remediationPlans.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-6 text-center space-y-2">
            <Sparkles className="size-8 text-primary/70" />
            <p className="text-xs font-semibold text-foreground">
              Remediation Clear
            </p>
            <p className="text-[11px] text-muted-foreground max-w-xs">
              No active recovery interventions required. You are ready to
              progress through new concepts.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {remediationPlans.map((plan) => (
              <div
                key={plan.topic_id}
                className="p-3 rounded-lg border border-border/50 bg-secondary/20 space-y-2"
              >
                <div className="flex items-center justify-between">
                  <h4 className="text-xs font-semibold text-foreground">
                    {plan.topic_title}
                  </h4>
                  <Badge
                    variant="outline"
                    className="text-[10px] text-amber-500 border-amber-500/20"
                  >
                    Action Required
                  </Badge>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  {plan.summary}
                </p>

                {plan.steps && plan.steps.length > 0 && (
                  <div className="pt-1 space-y-1.5 border-t border-border/30">
                    {plan.steps.map((step, idx) => (
                      <div
                        key={idx}
                        className="flex items-center justify-between gap-2 text-xs"
                      >
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="size-4 rounded-full bg-primary/10 text-primary text-[10px] flex items-center justify-center font-bold">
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
          Open Lesson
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
          Take Quiz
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
        <span className="text-[10px] text-emerald-500 flex items-center gap-0.5">
          <TrendingUp className="size-3" /> Improving
        </span>
      )
    case "DECLINING":
      return (
        <span className="text-[10px] text-rose-400 flex items-center gap-0.5">
          <TrendingDown className="size-3" /> Declining
        </span>
      )
    case "REGRESSING":
      return (
        <span className="text-[10px] text-rose-500 flex items-center gap-0.5">
          <TrendingDown className="size-3" /> Regressing
        </span>
      )
    default:
      return null
  }
}
