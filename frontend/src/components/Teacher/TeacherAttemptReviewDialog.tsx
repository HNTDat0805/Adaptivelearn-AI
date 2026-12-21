import { useQuery } from "@tanstack/react-query"
import { CheckCircle2, Loader2, ShieldAlert, XCircle } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { TeacherService } from "@/services/teacherService"
import { formatAutoSubmittedReason } from "@/utils/violationLabels"

interface TeacherAttemptReviewDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  attemptId: string | null
  studentName?: string
  assessmentTitle?: string
}

export function TeacherAttemptReviewDialog({
  open,
  onOpenChange,
  attemptId,
  studentName,
  assessmentTitle,
}: TeacherAttemptReviewDialogProps) {
  const {
    data: review,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["attemptReview", attemptId],
    queryFn: () => TeacherService.getAttemptReview(attemptId!),
    enabled: open && Boolean(attemptId),
    retry: false,
  })

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        data-testid="teacher-attempt-review-dialog"
        className="sm:max-w-3xl max-h-[85vh] overflow-y-auto"
      >
        <DialogHeader>
          <DialogTitle>
            Chi tiết bài làm:{" "}
            {review?.student_name || studentName || "Sinh viên"}
          </DialogTitle>
          <DialogDescription>
            {review?.assessment_title || assessmentTitle || "Bài kiểm tra"}
            {review?.student_email ? ` · ${review.student_email}` : ""}
          </DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <div className="flex items-center justify-center py-10 gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-5 animate-spin text-primary" />
            Đang tải bài làm của sinh viên...
          </div>
        ) : isError || !review ? (
          <div className="rounded-lg border border-destructive/30 bg-destructive/10 p-4 text-xs text-destructive">
            Không thể tải chi tiết bài làm này. Vui lòng thử lại sau.
          </div>
        ) : (
          <div className="space-y-4">
            {review.auto_submitted_reason && (
              <div className="rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-xs flex items-start gap-2">
                <ShieldAlert
                  className="size-4 text-destructive shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <span>
                  Bài thi được hệ thống tự động nộp sau{" "}
                  <strong>{review.violation_count} lần cảnh báo</strong> (lý do:{" "}
                  {formatAutoSubmittedReason(review.auto_submitted_reason)}).
                </span>
              </div>
            )}

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 rounded-xl border border-border bg-muted/30 p-3 text-center text-xs">
              <div>
                <p className="text-muted-foreground">Điểm số</p>
                <p className="text-lg font-bold font-mono text-foreground">
                  {review.total_score} / {review.max_score}
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">Tỷ lệ</p>
                <p className="text-lg font-bold font-mono text-foreground">
                  {Math.round(review.percentage)}%
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">Đúng / Sai</p>
                <p className="text-lg font-bold font-mono">
                  <span className="text-success">{review.correct_count}</span> /{" "}
                  <span className="text-destructive">
                    {review.incorrect_count}
                  </span>
                </p>
              </div>
              <div className="flex flex-col items-center justify-center gap-1">
                <p className="text-muted-foreground">Kết quả</p>
                <Badge
                  variant={review.passed ? "default" : "destructive"}
                  className="text-xs"
                >
                  {review.passed ? "Đạt" : "Chưa đạt"}
                </Badge>
              </div>
            </div>

            <div className="space-y-3">
              {review.questions.map((q, idx) => (
                <div
                  key={q.question_id}
                  data-testid={`review-question-${idx + 1}`}
                  className={`rounded-xl border p-3.5 space-y-2.5 text-xs ${
                    q.is_correct
                      ? "border-success/40 bg-success/5"
                      : "border-destructive/30 bg-destructive/5"
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold text-foreground leading-relaxed">
                      Câu {q.position || idx + 1}: {q.question_text}
                    </p>
                    <div className="flex items-center gap-1.5 shrink-0">
                      <Badge
                        variant="outline"
                        className={`text-[10px] font-mono ${
                          q.is_correct
                            ? "border-success/50 text-success"
                            : "border-destructive/50 text-destructive"
                        }`}
                      >
                        {q.score_awarded}/{q.points} điểm
                      </Badge>
                      {q.is_correct ? (
                        <CheckCircle2
                          className="size-4 text-success"
                          aria-hidden="true"
                        />
                      ) : (
                        <XCircle
                          className="size-4 text-destructive"
                          aria-hidden="true"
                        />
                      )}
                    </div>
                  </div>

                  <div className="grid gap-1.5">
                    {q.options.map((opt, optIdx) => {
                      const letter = String.fromCharCode(65 + optIdx)
                      const isRightSelected = opt.is_correct && opt.is_selected
                      const isWrongSelected = !opt.is_correct && opt.is_selected
                      return (
                        <div
                          key={opt.id}
                          className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 ${
                            isRightSelected
                              ? "border-success bg-success/15 text-foreground font-medium"
                              : isWrongSelected
                                ? "border-destructive bg-destructive/15 text-foreground font-medium"
                                : opt.is_correct
                                  ? "border-success/60 bg-background text-foreground"
                                  : "border-border/70 bg-background text-muted-foreground"
                          }`}
                        >
                          <span>
                            <strong>{letter}.</strong> {opt.option_text}
                          </span>
                          <div className="flex items-center gap-1.5 shrink-0 text-[10px]">
                            {opt.is_selected && (
                              <Badge
                                variant={
                                  opt.is_correct ? "default" : "destructive"
                                }
                                className="text-[10px] px-1.5 py-0"
                              >
                                SV chọn
                              </Badge>
                            )}
                            {opt.is_correct && (
                              <Badge
                                variant="outline"
                                className="text-[10px] px-1.5 py-0 border-success text-success"
                              >
                                Đáp án đúng
                              </Badge>
                            )}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
