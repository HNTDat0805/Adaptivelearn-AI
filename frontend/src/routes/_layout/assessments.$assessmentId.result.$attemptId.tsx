import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link, useParams } from "@tanstack/react-router"
import {
  AlertCircle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  FileCheck2,
  Home,
  RotateCcw,
  XCircle,
} from "lucide-react"

import { AssessmentsService, AttemptsService } from "@/client"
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

export const Route = createFileRoute(
  "/_layout/assessments/$assessmentId/result/$attemptId",
)({
  component: AssessmentResultPage,
  head: () => ({
    meta: [
      {
        title: "Assessment Results - AdaptiveLearn AI",
      },
    ],
  }),
})

function AssessmentResultPage() {
  const { assessmentId, attemptId } = useParams({
    from: "/_layout/assessments/$assessmentId/result/$attemptId",
  })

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
      <div className="text-center py-16 space-y-4 max-w-md mx-auto">
        <div className="rounded-full bg-destructive/10 p-4 inline-block text-destructive">
          <AlertCircle className="size-8" />
        </div>
        <h2 className="text-xl font-bold">Results Unavailable</h2>
        <p className="text-sm text-muted-foreground">
          The evaluation results for this attempt could not be loaded.
        </p>
        <Link to="/assessments/$assessmentId" params={{ assessmentId }}>
          <Button variant="outline">Back to Assessment</Button>
        </Link>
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
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft className="size-3.5" />
          Back to Assessment Overview
        </Link>
      </div>

      {/* Hero Result Banner */}
      <Card
        className={`relative overflow-hidden border ${
          isPassed
            ? "border-emerald-500/30 bg-linear-to-b from-emerald-500/10 via-card to-card"
            : "border-amber-500/30 bg-linear-to-b from-amber-500/10 via-card to-card"
        } backdrop-blur-sm shadow-md`}
      >
        <CardHeader className="text-center pb-2">
          <div className="mx-auto mb-2 flex size-14 items-center justify-center rounded-full bg-background shadow-xs">
            {isPassed ? (
              <CheckCircle2 className="size-8 text-emerald-500" />
            ) : (
              <XCircle className="size-8 text-amber-500" />
            )}
          </div>
          <Badge
            className={`mx-auto text-xs px-3 py-1 font-bold ${
              isPassed
                ? "bg-emerald-500/15 text-emerald-500 border-emerald-500/30"
                : "bg-amber-500/15 text-amber-500 border-amber-500/30"
            }`}
          >
            {isPassed ? "Assessment Passed" : "Needs Review"}
          </Badge>
          <CardTitle className="text-2xl md:text-3xl font-extrabold tracking-tight mt-2">
            Assessment Completed
          </CardTitle>
          <CardDescription className="text-sm">
            Graded on{" "}
            <span className="font-semibold text-foreground">
              {new Date(result.graded_at).toLocaleString()}
            </span>
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-6 pt-4">
          {/* Score breakdown metrics */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 rounded-xl border border-border/50 bg-secondary/30 p-4 text-center">
            <div>
              <p className="text-xs text-muted-foreground">Score</p>
              <p className="text-2xl font-black text-foreground">
                {result.total_score} / {result.max_score}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Percentage</p>
              <p className="text-2xl font-black text-foreground">
                {percentage}%
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Correct</p>
              <p className="text-2xl font-black text-emerald-500">
                {result.correct_count}
              </p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">Incorrect</p>
              <p className="text-2xl font-black text-rose-500">
                {result.incorrect_count}
              </p>
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex justify-between text-xs text-muted-foreground">
              <span>Performance</span>
              <span className="font-bold text-foreground">{percentage}%</span>
            </div>
            <Progress
              value={percentage}
              className="h-3"
              indicatorClassName={isPassed ? "bg-emerald-500" : "bg-amber-500"}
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
                Return to Course Syllabus
              </Button>
            </Link>
          )}
          <Link to="/assessments/$assessmentId" params={{ assessmentId }}>
            <Button variant="outline" className="gap-2">
              <RotateCcw className="size-4" />
              Retake / View Attempts
            </Button>
          </Link>
          <Link to="/">
            <Button variant="ghost" className="gap-2 text-xs">
              <Home className="size-3.5" />
              Dashboard
            </Button>
          </Link>
        </CardFooter>
      </Card>

      {/* Summary note */}
      <Card className="border-border/60 bg-card/60 backdrop-blur-xs p-6 text-center space-y-2">
        <FileCheck2 className="size-6 text-primary mx-auto" />
        <h4 className="font-semibold text-sm">Grading Completed</h4>
        <p className="text-xs text-muted-foreground max-w-md mx-auto">
          Your attempt answers have been evaluated and recorded by the
          assessment system. You can return to your course syllabus to continue
          learning.
        </p>
      </Card>
    </div>
  )
}
export default AssessmentResultPage
