import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, useNavigate, useParams } from "@tanstack/react-router"
import { AlertTriangle, Clock, Send } from "lucide-react"
import { useCallback, useEffect, useMemo, useRef, useState } from "react"

import {
  AttemptsService,
  type StudentQuestionResponse,
  type SubmitAnswerItem,
} from "@/client"
import { CameraMonitoringBadge } from "@/components/monitoring/CameraMonitoringBadge"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Skeleton } from "@/components/ui/skeleton"
import { useCameraMonitoring } from "@/hooks/useCameraMonitoring"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute(
  "/_layout/assessments/$assessmentId/attempt/$attemptId",
)({
  component: AssessmentRunnerPage,
  head: () => ({
    meta: [
      {
        title: "Đang làm bài kiểm tra - AdaptiveLearn AI",
      },
    ],
  }),
})

function AssessmentRunnerPage() {
  const { assessmentId, attemptId } = useParams({
    from: "/_layout/assessments/$assessmentId/attempt/$attemptId",
  })
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  // State for student answers: question_id -> string[] (selected option ids)
  const [selectedAnswers, setSelectedAnswers] = useState<
    Record<string, string[]>
  >({})
  const [isSubmitConfirmOpen, setIsSubmitConfirmOpen] = useState(false)
  const [monitoringConsent, setMonitoringConsent] = useState(false)
  const [remainingSeconds, setRemainingSeconds] = useState<number | null>(null)
  const autoSubmittedRef = useRef(false)

  // 1. Fetch Attempt & Question Snapshots
  const {
    data: attempt,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["attempt", attemptId],
    queryFn: async () => {
      const res = await AttemptsService.getAttemptApiV1AttemptsAttemptIdGet({
        path: { attempt_id: attemptId },
      })
      return res.data
    },
  })

  // Camera & MediaPipe CV Observational Monitoring (requires explicit consent)
  const {
    sessionStatus,
    cameraState,
    isStreaming,
    isPaused,
    mediaPipeStatus,
    modelInitError,
    faceCount,
    headDirection,
    confidence,
    currentFps,
    offlineQueueSize,
    videoRef,
    signalsCount,
    lastAnomaly,
    errorMessage: cameraErrorMessage,
    configError,
    imageQualityState,
    lensOcclusionState,
    pauseMonitoring,
    resumeMonitoring,
    stopMonitoring,
  } = useCameraMonitoring({
    attemptId: attempt?.id,
    enabled: attempt?.status === "IN_PROGRESS",
    userConsent: monitoringConsent,
  })

  // If already submitted or graded, redirect straight to result
  useEffect(() => {
    if (
      attempt &&
      (attempt.status === "SUBMITTED" || attempt.status === "GRADED")
    ) {
      navigate({
        to: "/assessments/$assessmentId/result/$attemptId",
        params: { assessmentId, attemptId },
      })
    }
  }, [attempt, assessmentId, attemptId, navigate])

  // Server-anchored countdown clock (compensates client clock drift using server_now)
  const serverOffsetMs = useMemo(() => {
    if (!attempt?.server_now) return 0
    const parsedServer = Date.parse(attempt.server_now)
    return Number.isNaN(parsedServer) ? 0 : parsedServer - Date.now()
  }, [attempt?.server_now])

  const formatCountdown = (seconds: number): string => {
    const mins = Math.floor(seconds / 60)
    const secs = seconds % 60
    return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`
  }

  // Submit Attempt Mutation
  const submitMutation = useMutation({
    mutationFn: async () => {
      await stopMonitoring()
      const questions = attempt?.questions || []
      const answersPayload: SubmitAnswerItem[] = questions.map((q) => ({
        question_id: q.id,
        selected_option_ids: selectedAnswers[q.id] || [],
      }))

      const res =
        await AttemptsService.submitAttemptApiV1AttemptsAttemptIdSubmitPost({
          path: { attempt_id: attemptId },
          body: { answers: answersPayload },
        })
      return res.data
    },
    onSuccess: () => {
      setIsSubmitConfirmOpen(false)
      void queryClient.invalidateQueries({ queryKey: ["studentDashboard"] })
      void queryClient.invalidateQueries({ queryKey: ["studentAnalytics"] })
      void queryClient.invalidateQueries({ queryKey: ["studentCourses"] })
      void queryClient.invalidateQueries({ queryKey: ["studentHistory"] })
      navigate({
        to: "/assessments/$assessmentId/result/$attemptId",
        params: { assessmentId, attemptId },
      })
    },
    onError: (err: any) => {
      const errorCode = err?.response?.data?.error?.code
      if (errorCode === "ATTEMPT_EXPIRED") {
        void queryClient.invalidateQueries({ queryKey: ["attempt", attemptId] })
        showErrorToast("Lượt làm bài đã hết thời gian quy định.")
        return
      }
      autoSubmittedRef.current = false
      showErrorToast(
        err?.response?.data?.detail ||
          "Nộp bài thất bại. Vui lòng kiểm tra lại câu trả lời và thử lại.",
      )
    },
  })

  const submitMutateRef = useRef(submitMutation.mutate)
  submitMutateRef.current = submitMutation.mutate

  const triggerSingleSubmit = useCallback(() => {
    if (autoSubmittedRef.current || submitMutation.isPending) {
      return
    }
    autoSubmittedRef.current = true
    submitMutateRef.current()
  }, [submitMutation.isPending])

  useEffect(() => {
    if (!attempt?.expires_at || attempt.status !== "IN_PROGRESS") {
      setRemainingSeconds(null)
      return
    }
    const expiresAtMs = Date.parse(attempt.expires_at)
    if (Number.isNaN(expiresAtMs)) return

    const computeRemaining = () =>
      Math.max(
        0,
        Math.floor((expiresAtMs - (Date.now() + serverOffsetMs)) / 1000),
      )

    const initialRemaining = computeRemaining()
    setRemainingSeconds(initialRemaining)
    if (initialRemaining <= 0 && !autoSubmittedRef.current) {
      autoSubmittedRef.current = true
      submitMutateRef.current()
      return
    }

    const timerId = window.setInterval(() => {
      const next = computeRemaining()
      setRemainingSeconds(next)
      if (next <= 0 && !autoSubmittedRef.current) {
        autoSubmittedRef.current = true
        submitMutateRef.current()
      }
    }, 1000)

    return () => window.clearInterval(timerId)
  }, [attempt?.expires_at, attempt?.status, serverOffsetMs])

  const handleSingleSelect = (questionId: string, optionId: string) => {
    setSelectedAnswers((prev) => ({
      ...prev,
      [questionId]: [optionId],
    }))
  }

  const handleMultiSelect = (questionId: string, optionId: string) => {
    setSelectedAnswers((prev) => {
      const current = prev[questionId] || []
      const updated = current.includes(optionId)
        ? current.filter((id) => id !== optionId)
        : [...current, optionId]
      return {
        ...prev,
        [questionId]: updated,
      }
    })
  }

  if (isLoading) {
    return (
      <div className="max-w-3xl mx-auto space-y-6 animate-pulse">
        <Skeleton className="h-10 w-1/3" />
        <Skeleton className="h-64 w-full rounded-xl" />
        <Skeleton className="h-64 w-full rounded-xl" />
      </div>
    )
  }

  if (isError || !attempt || attempt.status === "EXPIRED") {
    return (
      <div className="text-center py-16 space-y-4 max-w-md mx-auto">
        <div className="rounded-full bg-destructive/10 p-4 inline-block text-destructive">
          <AlertTriangle className="size-8" />
        </div>
        <h2 className="text-xl font-bold">
          {attempt?.status === "EXPIRED"
            ? "Phiên làm bài đã hết hạn"
            : "Lượt làm bài không khả dụng"}
        </h2>
        <p className="text-sm text-muted-foreground">
          {attempt?.status === "EXPIRED"
            ? "Thời gian làm bài đã kết thúc theo đồng hồ máy chủ."
            : "Không tìm thấy lượt làm bài này hoặc phiên làm bài đã hết hạn."}
        </p>
        <Button
          onClick={() =>
            navigate({
              to: "/assessments/$assessmentId",
              params: { assessmentId },
            })
          }
          variant="outline"
        >
          Quay lại Bài kiểm tra
        </Button>
      </div>
    )
  }

  const questions: StudentQuestionResponse[] = attempt.questions || []
  const totalQuestions = questions.length
  const answeredCount = Object.keys(selectedAnswers).filter(
    (k) => (selectedAnswers[k] || []).length > 0,
  ).length

  return (
    <div className="max-w-3xl mx-auto space-y-8 pb-16">
      {/* Sticky Active Attempt Header & Question Navigator */}
      <div className="sticky top-15 z-20 rounded-xl border border-border bg-surface p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-xs font-semibold text-primary uppercase tracking-wider">
                Lần làm bài #{attempt.attempt_number}
              </span>
              {remainingSeconds !== null && (
                <Badge
                  data-testid="attempt-countdown"
                  variant={remainingSeconds <= 60 ? "destructive" : "secondary"}
                  className="text-xs font-mono gap-1 tabular-nums"
                >
                  <Clock className="size-3" aria-hidden="true" />
                  {formatCountdown(remainingSeconds)}
                </Badge>
              )}
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Đã trả lời {answeredCount} / {totalQuestions} câu hỏi
            </p>
          </div>

          <Button
            onClick={() => setIsSubmitConfirmOpen(true)}
            disabled={
              submitMutation.isPending ||
              (remainingSeconds !== null && remainingSeconds <= 0)
            }
            size="sm"
            className="gap-1.5 font-semibold"
          >
            <Send className="size-3.5" aria-hidden="true" />
            Nộp bài kiểm tra
          </Button>
        </div>

        {questions.length > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-border/70">
            <span className="text-[11px] text-muted-foreground mr-1">
              Điều hướng:
            </span>
            {questions.map((q, qIdx) => {
              const answered = (selectedAnswers[q.id] || []).length > 0
              return (
                <button
                  key={q.id}
                  type="button"
                  onClick={() =>
                    document
                      .getElementById(`question-${q.id}`)
                      ?.scrollIntoView({ behavior: "smooth", block: "center" })
                  }
                  className={`size-8 sm:size-7 rounded text-xs font-mono font-semibold border transition-colors ${
                    answered
                      ? "bg-primary text-primary-foreground border-primary"
                      : "bg-muted/60 text-muted-foreground border-border hover:border-primary/40"
                  }`}
                  aria-label={`Đến câu hỏi ${qIdx + 1}`}
                >
                  {qIdx + 1}
                </button>
              )
            })}
          </div>
        )}
      </div>

      {/* Integrity & Observational Telemetry Camera Status */}
      <CameraMonitoringBadge
        cameraState={cameraState}
        isStreaming={isStreaming}
        videoRef={videoRef}
        signalsCount={signalsCount}
        lastAnomaly={lastAnomaly}
        errorMessage={cameraErrorMessage}
        configError={configError}
        imageQualityState={imageQualityState}
        lensOcclusionState={lensOcclusionState}
        sessionStatus={sessionStatus}
        isPaused={isPaused}
        mediaPipeStatus={mediaPipeStatus}
        modelInitError={modelInitError}
        faceCount={faceCount}
        headDirection={headDirection}
        confidence={confidence}
        currentFps={currentFps}
        offlineQueueSize={offlineQueueSize}
        userConsent={monitoringConsent}
        onConsentChange={setMonitoringConsent}
        onPause={() => void pauseMonitoring()}
        onResume={() => void resumeMonitoring()}
        onStop={() => {
          void stopMonitoring()
          setMonitoringConsent(false)
        }}
      />

      {/* Questions List */}
      <div className="space-y-6">
        {questions.length === 0 ? (
          <Card className="border-dashed p-8 text-center text-muted-foreground text-sm">
            Chưa có câu hỏi nào trong lượt làm bài này.
          </Card>
        ) : (
          questions.map((q, qIndex) => {
            const currentSelection = selectedAnswers[q.id] || []
            const isMultiple = q.question_type === "MULTIPLE_CHOICE"

            return (
              <Card
                key={q.id}
                id={`question-${q.id}`}
                className="py-4 gap-3 scroll-mt-40"
              >
                <CardHeader className="pb-3 border-b border-border/30">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-muted-foreground uppercase">
                      Câu hỏi {qIndex + 1}
                    </span>
                    <Badge variant="secondary" className="text-[10px]">
                      {q.points} điểm
                    </Badge>
                  </div>
                  <CardTitle className="text-base font-semibold leading-relaxed pt-1">
                    {q.question_text}
                  </CardTitle>
                  <p className="text-[11px] text-muted-foreground">
                    {isMultiple
                      ? "Chọn tất cả đáp án đúng:"
                      : "Chọn một đáp án đúng:"}
                  </p>
                </CardHeader>

                <CardContent className="p-4 space-y-2.5">
                  {q.options?.map((opt) => {
                    const isSelected = currentSelection.includes(opt.id)

                    return (
                      <label
                        key={opt.id}
                        htmlFor={`opt-${opt.id}`}
                        className={`flex items-center gap-3 p-3 rounded-lg border text-sm transition cursor-pointer ${
                          isSelected
                            ? "border-primary bg-primary/10 font-medium"
                            : "border-border/50 bg-secondary/30 hover:bg-secondary/60"
                        }`}
                      >
                        <Checkbox
                          id={`opt-${opt.id}`}
                          checked={isSelected}
                          onCheckedChange={() =>
                            isMultiple
                              ? handleMultiSelect(q.id, opt.id)
                              : handleSingleSelect(q.id, opt.id)
                          }
                          className="shrink-0"
                        />
                        <span className="flex-1 leading-snug">
                          {opt.option_text}
                        </span>
                      </label>
                    )
                  })}
                </CardContent>
              </Card>
            )
          })
        )}
      </div>

      {/* Bottom Submit Action */}
      <div className="pt-4 flex justify-end">
        <Button
          size="lg"
          onClick={() => setIsSubmitConfirmOpen(true)}
          disabled={
            submitMutation.isPending ||
            (remainingSeconds !== null && remainingSeconds <= 0)
          }
          className="gap-2 font-semibold shadow-sm"
        >
          <Send className="size-4" />
          Hoàn tất &amp; Nộp bài
        </Button>
      </div>

      {/* Confirmation Dialog */}
      <Dialog open={isSubmitConfirmOpen} onOpenChange={setIsSubmitConfirmOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Xác nhận nộp bài kiểm tra?</DialogTitle>
            <DialogDescription asChild>
              <div className="space-y-2 pt-2 text-sm text-muted-foreground">
                <p>
                  Bạn đã trả lời {answeredCount} trên tổng số {totalQuestions}{" "}
                  câu hỏi.
                </p>
                {answeredCount < totalQuestions && (
                  <p className="text-warning font-medium flex items-center gap-1.5">
                    <AlertTriangle
                      className="size-4 shrink-0"
                      aria-hidden="true"
                    />
                    Cảnh báo: Bạn vẫn còn {totalQuestions - answeredCount} câu
                    hỏi chưa trả lời.
                  </p>
                )}
                <p className="text-xs text-muted-foreground">
                  Sau khi nộp bài, đáp án của bạn sẽ được chấm điểm và lưu vào
                  hệ thống.
                </p>
              </div>
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2 sm:gap-0">
            <Button
              variant="outline"
              onClick={() => setIsSubmitConfirmOpen(false)}
            >
              Tiếp tục làm bài
            </Button>
            <Button
              onClick={triggerSingleSubmit}
              disabled={submitMutation.isPending}
              className="gap-2"
            >
              {submitMutation.isPending ? "Đang nộp bài..." : "Xác nhận Nộp"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
export default AssessmentRunnerPage
