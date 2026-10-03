import { useMutation, useQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  useNavigate,
  useParams,
} from "@tanstack/react-router"
import {
  AlertCircle,
  ArrowLeft,
  Award,
  CheckCircle2,
  Clock,
  PlayCircle,
  RotateCcw,
} from "lucide-react"

import { AssessmentsService } from "@/client"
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
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute("/_layout/assessments/$assessmentId")({
  component: AssessmentLaunchPage,
  head: () => ({
    meta: [
      {
        title: "Assessment - AdaptiveLearn AI",
      },
    ],
  }),
})

function AssessmentLaunchPage() {
  const { assessmentId } = useParams({
    from: "/_layout/assessments/$assessmentId",
  })
  const navigate = useNavigate()
  const { showErrorToast } = useCustomToast()

  // 1. Fetch Assessment Details
  const {
    data: assessment,
    isLoading: isLoadingAssessment,
    isError: isAssessmentError,
  } = useQuery({
    queryKey: ["assessment", assessmentId],
    queryFn: async () => {
      const res =
        await AssessmentsService.getAssessmentApiV1AssessmentsAssessmentIdGet({
          path: { assessment_id: assessmentId },
        })
      return res.data
    },
  })

  // 2. Fetch Prior Student Attempts
  const { data: attemptsData, isLoading: isLoadingAttempts } = useQuery({
    queryKey: ["assessmentAttempts", assessmentId],
    queryFn: async () => {
      const res =
        await AssessmentsService.listAssessmentAttemptsApiV1AssessmentsAssessmentIdAttemptsGet(
          {
            path: { assessment_id: assessmentId },
          },
        )
      return res.data
    },
  })

  // Start Attempt Mutation
  const startAttemptMutation = useMutation({
    mutationFn: async () => {
      const res =
        await AssessmentsService.startAttemptApiV1AssessmentsAssessmentIdAttemptsPost(
          {
            path: { assessment_id: assessmentId },
          },
        )
      return res.data
    },
    onSuccess: (data) => {
      navigate({
        to: "/assessments/$assessmentId/attempt/$attemptId",
        params: {
          assessmentId,
          attemptId: data.id,
        },
      })
    },
    onError: (err: any) => {
      showErrorToast(
        err?.response?.data?.detail ||
          "Could not start assessment attempt. Attempt limit may be reached.",
      )
    },
  })

  if (isLoadingAssessment || isLoadingAttempts) {
    return (
      <div className="space-y-6 max-w-3xl mx-auto animate-pulse">
        <Skeleton className="h-6 w-36" />
        <Skeleton className="h-48 w-full rounded-xl" />
        <Skeleton className="h-40 w-full rounded-xl" />
      </div>
    )
  }

  if (isAssessmentError || !assessment) {
    return (
      <div className="text-center py-16 space-y-4 max-w-md mx-auto">
        <div className="rounded-full bg-destructive/10 p-4 inline-block text-destructive">
          <AlertCircle className="size-8" />
        </div>
        <h2 className="text-xl font-bold">Assessment Not Found</h2>
        <p className="text-sm text-muted-foreground">
          This assessment is unavailable or you do not have permission to view
          it.
        </p>
        <Link to="/courses">
          <Button variant="outline" className="gap-2">
            <ArrowLeft className="size-4" />
            Back to Courses
          </Button>
        </Link>
      </div>
    )
  }

  const attempts = attemptsData?.items || []
  const maxAttempts = assessment.max_attempts ?? 1
  const usedAttempts = attempts.length
  const canAttempt = usedAttempts < maxAttempts

  // Check if there is an in-progress attempt to resume
  const inProgressAttempt = attempts.find((a) => a.status === "IN_PROGRESS")

  return (
    <div className="max-w-3xl mx-auto space-y-8">
      {/* Navigation Breadcrumb */}
      <div>
        <Link
          to="/courses/$courseId"
          params={{ courseId: assessment.course_id }}
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          <ArrowLeft className="size-3.5" />
          Back to Course
        </Link>
      </div>

      {/* Assessment Header Card */}
      <Card className="border-border/70 bg-card/60 backdrop-blur-sm shadow-xs">
        <CardHeader className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline" className="text-xs font-semibold">
              {assessment.assessment_type}
            </Badge>
            <Badge variant="secondary" className="text-xs">
              {assessment.status}
            </Badge>
          </div>
          <CardTitle className="text-2xl md:text-3xl font-extrabold tracking-tight">
            {assessment.title}
          </CardTitle>
          {assessment.description && (
            <CardDescription className="text-sm leading-relaxed">
              {assessment.description}
            </CardDescription>
          )}
        </CardHeader>

        <CardContent className="grid gap-4 sm:grid-cols-3 border-y border-border/40 py-4 my-2">
          <div className="flex items-center gap-3">
            <Clock className="size-5 text-primary" />
            <div>
              <p className="text-xs text-muted-foreground">Time Limit</p>
              <p className="text-sm font-bold">
                {assessment.time_limit_minutes
                  ? `${assessment.time_limit_minutes} Minutes`
                  : "No limit"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <RotateCcw className="size-5 text-amber-500" />
            <div>
              <p className="text-xs text-muted-foreground">Attempts Allowed</p>
              <p className="text-sm font-bold">
                {usedAttempts} of {maxAttempts} used
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Award className="size-5 text-emerald-500" />
            <div>
              <p className="text-xs text-muted-foreground">Passing Score</p>
              <p className="text-sm font-bold">
                {assessment.passing_score_percentage
                  ? `${assessment.passing_score_percentage}%`
                  : "None"}
              </p>
            </div>
          </div>
        </CardContent>

        <CardFooter className="pt-4 flex flex-col sm:flex-row items-center justify-between gap-3">
          <p className="text-xs text-muted-foreground">
            {inProgressAttempt
              ? "You have an unfinished attempt in progress."
              : canAttempt
                ? "Ensure you have a stable connection before starting."
                : "You have reached the maximum number of attempts."}
          </p>

          {inProgressAttempt ? (
            <Link
              to="/assessments/$assessmentId/attempt/$attemptId"
              params={{
                assessmentId: assessment.id,
                attemptId: inProgressAttempt.id,
              }}
              className="w-full sm:w-auto"
            >
              <Button className="w-full sm:w-auto gap-2 font-semibold">
                <PlayCircle className="size-4" />
                Resume In-Progress Attempt
              </Button>
            </Link>
          ) : (
            <Button
              onClick={() => startAttemptMutation.mutate()}
              disabled={!canAttempt || startAttemptMutation.isPending}
              className="w-full sm:w-auto gap-2 font-semibold"
            >
              <PlayCircle className="size-4" />
              {startAttemptMutation.isPending
                ? "Starting..."
                : "Start Attempt Now"}
            </Button>
          )}
        </CardFooter>
      </Card>

      {/* Prior Attempts List */}
      <div className="space-y-4">
        <h2 className="text-lg font-bold tracking-tight">
          Your Previous Attempts
        </h2>

        {attempts.length === 0 ? (
          <Card className="border-dashed p-6 text-center text-muted-foreground text-xs">
            No attempts recorded yet for this assessment.
          </Card>
        ) : (
          <div className="space-y-3">
            {attempts.map((att) => (
              <Card
                key={att.id}
                className="border-border/60 bg-card/50 backdrop-blur-xs flex items-center justify-between p-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold">
                      Attempt #{att.attempt_number}
                    </span>
                    <Badge
                      variant="secondary"
                      className={
                        att.status === "GRADED"
                          ? "text-[10px] text-emerald-500 bg-emerald-500/10"
                          : "text-[10px]"
                      }
                    >
                      {att.status}
                    </Badge>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Started: {new Date(att.started_at).toLocaleString()}
                    {att.result?.total_score !== null &&
                      att.result?.total_score !== undefined && (
                        <>
                          {" "}
                          • Score:{" "}
                          <span className="font-bold text-foreground">
                            {att.result.total_score} pts
                          </span>
                        </>
                      )}
                  </p>
                </div>

                <div className="shrink-0">
                  {att.status === "GRADED" || att.status === "SUBMITTED" ? (
                    <Link
                      to="/assessments/$assessmentId/result/$attemptId"
                      params={{
                        assessmentId: assessment.id,
                        attemptId: att.id,
                      }}
                    >
                      <Button
                        variant="outline"
                        size="sm"
                        className="text-xs gap-1.5"
                      >
                        <CheckCircle2 className="size-3.5 text-emerald-500" />
                        View Results
                      </Button>
                    </Link>
                  ) : (
                    <Link
                      to="/assessments/$assessmentId/attempt/$attemptId"
                      params={{
                        assessmentId: assessment.id,
                        attemptId: att.id,
                      }}
                    >
                      <Button size="sm" className="text-xs gap-1.5">
                        <PlayCircle className="size-3.5" />
                        Continue
                      </Button>
                    </Link>
                  )}
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}
export default AssessmentLaunchPage
