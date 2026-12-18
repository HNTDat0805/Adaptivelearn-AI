import { useMutation } from "@tanstack/react-query"
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  FileUp,
  Loader2,
} from "lucide-react"
import { useState } from "react"
import { toast } from "sonner"

import {
  type QuestionBulkItemInput,
  type ScannedQuestionItem,
  TeacherService,
} from "@/client/teacherService"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { getApiErrorMessage } from "@/utils"

interface EditableScannedQuestion extends ScannedQuestionItem {
  selected: boolean
}

interface QuestionImportDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  courseId: string
  courseTitle: string
  onImported: () => void
}

function deriveQuestionType(
  options: EditableScannedQuestion["options"],
): "SINGLE_CHOICE" | "MULTIPLE_CHOICE" | "TRUE_FALSE" {
  const normalized = new Set(
    options.map((o) => o.option_text.trim().toLowerCase()),
  )
  if (
    options.length === 2 &&
    Array.from(normalized).every((t) =>
      ["đúng", "sai", "true", "false"].includes(t),
    )
  ) {
    return "TRUE_FALSE"
  }
  const correctCount = options.filter((o) => o.is_correct).length
  return correctCount > 1 ? "MULTIPLE_CHOICE" : "SINGLE_CHOICE"
}

export function QuestionImportDialog({
  open,
  onOpenChange,
  courseId,
  courseTitle,
  onImported,
}: QuestionImportDialogProps) {
  const [file, setFile] = useState<File | null>(null)
  const [scanWarnings, setScanWarnings] = useState<string[]>([])
  const [scannedItems, setScannedItems] = useState<EditableScannedQuestion[]>(
    [],
  )

  const resetDialogState = () => {
    setFile(null)
    setScanWarnings([])
    setScannedItems([])
  }

  const scanMutation = useMutation({
    mutationFn: async () => {
      if (!courseId || !file) {
        throw new Error("Vui lòng chọn tệp PDF hoặc Word (.docx).")
      }
      return TeacherService.scanCourseQuestionsFile(courseId, file)
    },
    onSuccess: (res) => {
      setScanWarnings(res.warnings || [])
      setScannedItems(
        (res.questions || []).map((q) => ({
          ...q,
          selected: q.options.length >= 2,
        })),
      )
      if ((res.questions || []).length > 0) {
        toast.success(
          `Đã quét được ${res.questions.length} câu hỏi từ "${res.filename}"`,
        )
      } else {
        toast.warning("Không tìm thấy câu hỏi theo mẫu chuẩn trong tệp.")
      }
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể quét câu hỏi từ tệp."))
    },
  })

  const bulkSaveMutation = useMutation({
    mutationFn: async () => {
      const chosen = scannedItems.filter((item) => item.selected)
      if (chosen.length === 0) {
        throw new Error("Vui lòng chọn ít nhất 1 câu hỏi để lưu.")
      }
      for (const q of chosen) {
        if (!q.question_text.trim()) {
          throw new Error(`Câu #${q.index} chưa có nội dung.`)
        }
        if (q.options.length < 2) {
          throw new Error(`Câu #${q.index} cần ít nhất 2 lựa chọn.`)
        }
        if (!q.options.some((o) => o.is_correct)) {
          throw new Error(
            `Câu #${q.index} chưa được chọn đáp án đúng. Vui lòng đánh dấu trước khi lưu.`,
          )
        }
      }
      const payload: QuestionBulkItemInput[] = chosen.map((q) => ({
        question_text: q.question_text.trim(),
        question_type: deriveQuestionType(q.options),
        difficulty: q.difficulty,
        explanation: q.explanation,
        points: q.points,
        options: q.options.map((opt, idx) => ({
          option_text: opt.option_text.trim(),
          position: idx + 1,
          is_correct: opt.is_correct,
        })),
      }))
      return TeacherService.bulkImportCourseQuestions(courseId, payload)
    },
    onSuccess: (res) => {
      toast.success(
        `Đã lưu ${res.created_count} câu hỏi vào ngân hàng "${courseTitle}"`,
      )
      resetDialogState()
      onOpenChange(false)
      onImported()
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể lưu danh sách câu hỏi."))
    },
  })

  const selectedCount = scannedItems.filter((item) => item.selected).length

  return (
    <Dialog
      open={open}
      onOpenChange={(nextOpen) => {
        if (!nextOpen) {
          resetDialogState()
        }
        onOpenChange(nextOpen)
      }}
    >
      <DialogContent className="sm:max-w-3xl max-h-[90vh] flex flex-col">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <FileUp className="size-5 text-primary" aria-hidden="true" />
            Quét câu hỏi từ PDF / Word (.docx)
          </DialogTitle>
          <DialogDescription className="text-xs">
            Tải lên tệp đề/câu hỏi thuộc môn{" "}
            <span className="font-semibold text-foreground">
              {courseTitle || "đã chọn"}
            </span>
            . Hệ thống quét tự động theo mẫu chuẩn (<code>Câu 1: ...</code>,{" "}
            <code>A. ...</code>, đáp án <strong>in đậm</strong> hoặc{" "}
            <code>Đáp án: A</code>) để bạn rà soát trước khi lưu.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4 overflow-y-auto pr-1 text-xs">
          <div className="rounded-lg border border-border bg-muted/30 p-3 space-y-2.5">
            <Label htmlFor="question-bank-file" className="font-medium">
              Chọn tệp câu hỏi (.pdf, .docx, .txt)
            </Label>
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
              <Input
                id="question-bank-file"
                data-testid="question-import-file-input"
                type="file"
                accept=".pdf,.docx,.txt,.md"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="h-9 text-xs bg-surface"
              />
              <Button
                type="button"
                size="sm"
                className="h-9 gap-1.5 shrink-0"
                disabled={!file || !courseId || scanMutation.isPending}
                onClick={() => scanMutation.mutate()}
              >
                {scanMutation.isPending ? (
                  <>
                    <Loader2 className="size-3.5 animate-spin" />
                    Đang quét...
                  </>
                ) : (
                  <>
                    <FileText className="size-3.5" aria-hidden="true" />
                    Quét câu hỏi
                  </>
                )}
              </Button>
            </div>
          </div>

          {scanWarnings.length > 0 && (
            <div className="rounded-lg border border-warning/40 bg-warning-soft p-3 space-y-1">
              {scanWarnings.map((w) => (
                <p
                  key={w}
                  className="flex items-center gap-1.5 text-xs text-foreground"
                >
                  <AlertTriangle
                    className="size-3.5 text-warning shrink-0"
                    aria-hidden="true"
                  />
                  {w}
                </p>
              ))}
            </div>
          )}

          {scannedItems.length > 0 && (
            <div data-testid="scanned-questions-preview" className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-foreground">
                  Xem trước câu hỏi đã quét ({selectedCount}/
                  {scannedItems.length} đã chọn)
                </span>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="h-7 text-xs"
                  onClick={() => {
                    const selectAll = selectedCount < scannedItems.length
                    setScannedItems((prev) =>
                      prev.map((q) => ({ ...q, selected: selectAll })),
                    )
                  }}
                >
                  {selectedCount < scannedItems.length
                    ? "Chọn tất cả"
                    : "Bỏ chọn tất cả"}
                </Button>
              </div>

              <div className="space-y-3">
                {scannedItems.map((item, qIdx) => {
                  const hasCorrect = item.options.some((o) => o.is_correct)
                  return (
                    <div
                      key={item.index}
                      data-testid={`scanned-question-${item.index}`}
                      className="rounded-lg border border-border bg-card p-3 space-y-2.5"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-start gap-2 flex-1 min-w-0">
                          <Checkbox
                            checked={item.selected}
                            onCheckedChange={(checked) => {
                              setScannedItems((prev) =>
                                prev.map((q, idx) =>
                                  idx === qIdx
                                    ? { ...q, selected: checked === true }
                                    : q,
                                ),
                              )
                            }}
                            aria-label={`Chọn câu hỏi ${item.index}`}
                            className="mt-1"
                          />
                          <div className="flex-1 space-y-1.5">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="font-semibold text-foreground">
                                Câu #{item.index}
                              </span>
                              <Badge variant="outline" className="text-[10px]">
                                {deriveQuestionType(item.options)}
                              </Badge>
                              {!hasCorrect && (
                                <Badge
                                  variant="destructive"
                                  className="text-[10px]"
                                >
                                  Chưa chọn đáp án đúng
                                </Badge>
                              )}
                            </div>
                            <Input
                              value={item.question_text}
                              onChange={(e) => {
                                const val = e.target.value
                                setScannedItems((prev) =>
                                  prev.map((q, idx) =>
                                    idx === qIdx
                                      ? { ...q, question_text: val }
                                      : q,
                                  ),
                                )
                              }}
                              className="h-8 text-xs"
                            />
                          </div>
                        </div>

                        <Select
                          value={item.difficulty}
                          onValueChange={(val) => {
                            setScannedItems((prev) =>
                              prev.map((q, idx) =>
                                idx === qIdx
                                  ? {
                                      ...q,
                                      difficulty: val as
                                        | "EASY"
                                        | "MEDIUM"
                                        | "HARD",
                                    }
                                  : q,
                              ),
                            )
                          }}
                        >
                          <SelectTrigger className="w-28 h-8 text-[11px] shrink-0">
                            <SelectValue />
                          </SelectTrigger>
                          <SelectContent>
                            <SelectItem value="EASY">Dễ</SelectItem>
                            <SelectItem value="MEDIUM">Trung bình</SelectItem>
                            <SelectItem value="HARD">Khó</SelectItem>
                          </SelectContent>
                        </Select>
                      </div>

                      <div className="grid gap-1.5 pl-6 sm:grid-cols-2">
                        {item.options.map((opt, optIdx) => {
                          const optId = `scanned-opt-${item.index}-${optIdx}`
                          return (
                            <div
                              key={optId}
                              className={`flex items-center gap-2 rounded border px-2.5 py-1.5 transition-colors ${
                                opt.is_correct
                                  ? "border-primary/40 bg-primary-soft/40 text-foreground"
                                  : "border-border/70 bg-surface text-muted-foreground"
                              }`}
                            >
                              <Checkbox
                                id={optId}
                                checked={opt.is_correct}
                                onCheckedChange={(checked) => {
                                  setScannedItems((prev) =>
                                    prev.map((q, idx) => {
                                      if (idx !== qIdx) return q
                                      return {
                                        ...q,
                                        options: q.options.map((o, oIdx) =>
                                          oIdx === optIdx
                                            ? {
                                                ...o,
                                                is_correct: checked === true,
                                              }
                                            : o,
                                        ),
                                      }
                                    }),
                                  )
                                }}
                              />
                              <label
                                htmlFor={optId}
                                className="truncate text-xs cursor-pointer flex-1"
                              >
                                {String.fromCharCode(65 + optIdx)}.{" "}
                                {opt.option_text}
                              </label>
                              {opt.is_correct && (
                                <CheckCircle2
                                  className="size-3.5 text-primary ml-auto shrink-0"
                                  aria-hidden="true"
                                />
                              )}
                            </div>
                          )
                        })}
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          )}
        </div>

        <DialogFooter className="border-t border-border/60 pt-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onOpenChange(false)}
          >
            Đóng
          </Button>
          <Button
            type="button"
            size="sm"
            disabled={selectedCount === 0 || bulkSaveMutation.isPending}
            onClick={() => bulkSaveMutation.mutate()}
          >
            {bulkSaveMutation.isPending
              ? "Đang lưu..."
              : `Lưu ${selectedCount} câu hỏi vào ngân hàng`}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
