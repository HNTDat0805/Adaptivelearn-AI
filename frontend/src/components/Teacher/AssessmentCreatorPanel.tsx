import { useMutation, useQuery } from "@tanstack/react-query"
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  Eye,
  FileText,
  FileUp,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react"
import { useRef, useState } from "react"
import { toast } from "sonner"

import {
  type AssessmentResponse,
  AssessmentsService,
  QuestionsService,
  type StudentAssessmentResponse,
} from "@/client"
import { getAssessmentTypeLabel } from "@/components/Student/StudentAssessmentCard"
import { TeacherAttemptReviewDialog } from "@/components/Teacher/TeacherAttemptReviewDialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  type QuestionBulkItemInput,
  type ScannedQuestionItem,
  TeacherService,
} from "@/services/teacherService"
import { getApiErrorMessage } from "@/utils"

interface StagedQuestionOption {
  option_text: string
  is_correct: boolean
}

interface StagedQuestion {
  id: string
  question_text: string
  points: number
  explanation?: string | null
  options: StagedQuestionOption[]
}

interface EditableScannedQuestion extends ScannedQuestionItem {
  selected: boolean
}

interface AssessmentCreatorPanelProps {
  courseId: string
  courseTitle: string
  classId: string
  className: string
  assessments: Array<AssessmentResponse | StudentAssessmentResponse>
  onAssessmentCreated: () => void
  onAssessmentDeleted: () => void
}

const OPTION_LETTERS = ["A", "B", "C", "D"] as const

function deriveQuestionType(
  options: Array<{ option_text: string; is_correct: boolean }>,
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

function formatQuestionTypeLabel(
  qType: "SINGLE_CHOICE" | "MULTIPLE_CHOICE" | "TRUE_FALSE",
): string {
  if (qType === "MULTIPLE_CHOICE") return "Chọn nhiều"
  if (qType === "TRUE_FALSE") return "Đúng / Sai"
  return "Chọn 1"
}

function createInitialManualOptions(): StagedQuestionOption[] {
  return [
    { option_text: "", is_correct: true },
    { option_text: "", is_correct: false },
    { option_text: "", is_correct: false },
    { option_text: "", is_correct: false },
  ]
}

export function AssessmentCreatorPanel({
  courseId,
  classId,
  className,
  assessments,
  onAssessmentCreated,
  onAssessmentDeleted,
}: AssessmentCreatorPanelProps) {
  // Assessment metadata state
  const [title, setTitle] = useState("")
  const [assessmentType, setAssessmentType] = useState<
    "QUIZ" | "ASSIGNMENT" | "EXAM"
  >("QUIZ")
  const [timeLimitMinutes, setTimeLimitMinutes] = useState("30")
  const [passingScore, setPassingScore] = useState("60")
  const [requireCamera, setRequireCamera] = useState(false)
  const [preventTabSwitch, setPreventTabSwitch] = useState(false)
  const [maxViolations, setMaxViolations] = useState("3")

  // Question input mode: ONLY manual input OR import from file
  const [inputMode, setInputMode] = useState<"manual" | "import">("manual")
  const [stagedQuestions, setStagedQuestions] = useState<StagedQuestion[]>([])

  // Manual entry state
  const [manualQuestionText, setManualQuestionText] = useState("")
  const [manualOptions, setManualOptions] = useState<StagedQuestionOption[]>(
    createInitialManualOptions,
  )

  // File import state
  const fileInputRef = useRef<HTMLInputElement | null>(null)
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [scanWarnings, setScanWarnings] = useState<string[]>([])
  const [scannedItems, setScannedItems] = useState<EditableScannedQuestion[]>(
    [],
  )

  // Class assessments preview state
  const [inspectingAssessmentId, setInspectingAssessmentId] = useState("")
  const [reviewAttempt, setReviewAttempt] = useState<{
    attemptId: string
    studentName: string
    assessmentTitle: string
  } | null>(null)

  const { data: submissionsData, isLoading: isSubmissionsLoading } = useQuery({
    queryKey: ["teacherAssessmentSubmissions", inspectingAssessmentId],
    queryFn: () =>
      TeacherService.getAssessmentSubmissions(inspectingAssessmentId),
    enabled: Boolean(inspectingAssessmentId),
  })

  const {
    data: inspectingDetail,
    isLoading: isInspectingLoading,
    refetch: refetchInspectingDetail,
  } = useQuery({
    queryKey: ["teacherInspectAssessment", inspectingAssessmentId],
    queryFn: async (): Promise<AssessmentResponse | null> => {
      if (!inspectingAssessmentId) return null
      const res =
        await AssessmentsService.getAssessmentApiV1AssessmentsAssessmentIdGet({
          path: { assessment_id: inspectingAssessmentId },
        })
      if (!res.data) return null
      if ("assessment_questions" in res.data) {
        return res.data
      }
      return {
        ...res.data,
        assessment_questions: [],
      } as unknown as AssessmentResponse
    },
    enabled: !!inspectingAssessmentId,
  })

  const { data: courseQuestionsForLookup } = useQuery({
    queryKey: ["teacherCourseQuestionsLookup", courseId],
    queryFn: async () => {
      if (!courseId) return null
      const res =
        await QuestionsService.listCourseQuestionsApiV1QuestionsCourseCourseIdGet(
          {
            path: { course_id: courseId },
            query: { page: 1, page_size: 100 },
          },
        )
      return res.data
    },
    enabled: !!courseId && !!inspectingAssessmentId,
  })

  const buildManualDraftQuestion = (): {
    question: StagedQuestion | null
    error: string | null
  } => {
    const trimmedPrompt = manualQuestionText.trim()
    const filledOptions = manualOptions
      .map((opt) => ({
        option_text: opt.option_text.trim(),
        is_correct: opt.is_correct,
      }))
      .filter((opt) => opt.option_text.length > 0)

    if (!trimmedPrompt && filledOptions.length === 0) {
      return { question: null, error: null }
    }
    if (!trimmedPrompt) {
      return { question: null, error: "Vui lòng nhập nội dung câu hỏi." }
    }
    if (filledOptions.length < 2) {
      return {
        question: null,
        error: "Mỗi câu hỏi cần ít nhất 2 phương án trả lời.",
      }
    }
    if (!filledOptions.some((opt) => opt.is_correct)) {
      return {
        question: null,
        error: "Vui lòng đánh dấu ít nhất 1 đáp án đúng cho câu hỏi.",
      }
    }
    return {
      question: {
        id: `manual-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        question_text: trimmedPrompt,
        points: 1.0,
        options: filledOptions,
      },
      error: null,
    }
  }

  const handleAddManualQuestion = () => {
    const { question, error } = buildManualDraftQuestion()
    if (error) {
      toast.error(error)
      return
    }
    if (!question) {
      toast.error("Vui lòng nhập câu hỏi và các đáp án trước khi thêm.")
      return
    }
    setStagedQuestions((prev) => [...prev, question])
    setManualQuestionText("")
    setManualOptions(createInitialManualOptions())
    toast.success("Đã thêm câu hỏi vào bài kiểm tra.")
  }

  const scanFileMutation = useMutation({
    mutationFn: async (fileOverride?: File) => {
      const target = fileOverride ?? selectedFile
      if (!courseId) {
        throw new Error("Chưa xác định khóa học cho lớp hiện tại.")
      }
      if (!target) {
        throw new Error("Vui lòng chọn tệp câu hỏi (.docx, .pdf, .txt, .md).")
      }
      return TeacherService.scanCourseQuestionsFile(courseId, target)
    },
    onSuccess: (res) => {
      setScanWarnings(res.warnings || [])
      const mapped = (res.questions || []).map((q) => ({
        ...q,
        selected: q.options.length >= 2,
      }))
      setScannedItems(mapped)
      if (mapped.length > 0) {
        const autoDetectedCount = mapped.filter((q) =>
          q.options.some((o) => o.is_correct),
        ).length
        toast.success(
          `Đã quét ${mapped.length} câu hỏi (${autoDetectedCount} câu đã tự động nhận diện đáp án đúng).`,
        )
      } else {
        toast.warning("Không tìm thấy câu hỏi theo mẫu chuẩn trong tệp.")
      }
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể quét tệp câu hỏi."))
    },
  })

  const handleAddScannedToStaged = () => {
    const chosen = scannedItems.filter((item) => item.selected)
    if (chosen.length === 0) {
      toast.error("Vui lòng chọn ít nhất 1 câu hỏi để thêm.")
      return
    }
    for (const q of chosen) {
      if (!q.question_text.trim()) {
        toast.error(`Câu #${q.index} chưa có nội dung.`)
        return
      }
      if (q.options.length < 2) {
        toast.error(`Câu #${q.index} cần ít nhất 2 lựa chọn.`)
        return
      }
      if (!q.options.some((o) => o.is_correct)) {
        toast.error(
          `Câu #${q.index} chưa có đáp án đúng. Vui lòng tích chọn trước khi thêm.`,
        )
        return
      }
    }

    const mapped: StagedQuestion[] = chosen.map((q) => ({
      id: `scan-${Date.now()}-${q.index}-${Math.random().toString(36).slice(2, 6)}`,
      question_text: q.question_text.trim(),
      points: q.points || 1.0,
      explanation: q.explanation,
      options: q.options.map((opt) => ({
        option_text: opt.option_text.trim(),
        is_correct: opt.is_correct,
      })),
    }))
    setStagedQuestions((prev) => [...prev, ...mapped])
    setScannedItems([])
    setScanWarnings([])
    setSelectedFile(null)
    if (fileInputRef.current) {
      fileInputRef.current.value = ""
    }
    toast.success(`Đã thêm ${mapped.length} câu hỏi từ file vào bài kiểm tra.`)
  }

  const createAssessmentWorkflowMutation = useMutation({
    mutationFn: async (batchQuestions: StagedQuestion[]) => {
      if (!courseId) {
        throw new Error("Vui lòng tạo hoặc chọn lớp học trước khi tạo bài.")
      }

      // 1. Create assessment
      const createdRes =
        await AssessmentsService.createAssessmentApiV1AssessmentsPost({
          body: {
            course_id: courseId,
            class_id: classId || null,
            title: title.trim(),
            assessment_type: assessmentType,
            time_limit_minutes: timeLimitMinutes
              ? Math.max(1, Number(timeLimitMinutes))
              : null,
            passing_score_percentage: Math.max(
              0,
              Math.min(100, Number(passingScore) || 60),
            ),
            max_attempts: 1,
            require_camera: requireCamera,
            prevent_tab_switch: preventTabSwitch,
            max_violations: Math.max(
              1,
              Math.min(10, Number(maxViolations) || 3),
            ),
          },
        })
      const createdAssessment = createdRes.data

      // 2. Bulk create questions into course question bank
      const bulkPayload: QuestionBulkItemInput[] = batchQuestions.map((q) => ({
        question_text: q.question_text.trim(),
        question_type: deriveQuestionType(q.options),
        difficulty: "MEDIUM",
        explanation: q.explanation ?? null,
        points: q.points || 1.0,
        options: q.options.map((opt, idx) => ({
          option_text: opt.option_text.trim(),
          position: idx + 1,
          is_correct: opt.is_correct,
        })),
      }))
      const bulkRes = await TeacherService.bulkImportCourseQuestions(
        courseId,
        bulkPayload,
      )

      // 3. Bulk-attach created questions in a single DB transaction (preserves position order)
      const createdItems = bulkRes.items || []
      if (createdItems.length > 0) {
        await TeacherService.bulkAddQuestionsToAssessment(
          createdAssessment.id,
          createdItems.map((item, idx) => ({
            question_id: item.id,
            position: idx + 1,
          })),
        )
      }

      // 4. Auto-activate for students silently so there is no manual Draft/Publish toggle
      await AssessmentsService.updateAssessmentApiV1AssessmentsAssessmentIdPatch(
        {
          path: { assessment_id: createdAssessment.id },
          body: { status: "PUBLISHED" },
        },
      )

      return {
        assessment: createdAssessment,
        questionCount: createdItems.length,
      }
    },
    onSuccess: ({ assessment, questionCount }) => {
      toast.success(
        `Đã tạo bài kiểm tra "${assessment.title}" (${questionCount} câu hỏi)`,
      )
      setTitle("")
      setAssessmentType("QUIZ")
      setTimeLimitMinutes("30")
      setPassingScore("60")
      setRequireCamera(false)
      setPreventTabSwitch(false)
      setMaxViolations("3")
      setStagedQuestions([])
      setManualQuestionText("")
      setManualOptions(createInitialManualOptions())
      setScannedItems([])
      setScanWarnings([])
      setSelectedFile(null)
      if (fileInputRef.current) {
        fileInputRef.current.value = ""
      }
      onAssessmentCreated()
    },
    onError: (err: unknown) => {
      toast.error(
        getApiErrorMessage(
          err,
          "Không thể tạo bài kiểm tra. Vui lòng thử lại.",
        ),
      )
    },
  })

  const removeAttachedQuestionMutation = useMutation({
    mutationFn: async (params: {
      assessmentId: string
      questionId: string
    }) => {
      await AssessmentsService.removeQuestionFromAssessmentApiV1AssessmentsAssessmentIdQuestionsQuestionIdDelete(
        {
          path: {
            assessment_id: params.assessmentId,
            question_id: params.questionId,
          },
        },
      )
    },
    onSuccess: () => {
      toast.success("Đã gỡ câu hỏi khỏi bài kiểm tra")
      void refetchInspectingDetail()
      onAssessmentCreated()
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể gỡ câu hỏi"))
    },
  })

  const deleteAssessmentMutation = useMutation({
    mutationFn: async (assessmentId: string) => {
      await AssessmentsService.deleteAssessmentApiV1AssessmentsAssessmentIdDelete(
        {
          path: { assessment_id: assessmentId },
        },
      )
      return assessmentId
    },
    onSuccess: (deletedId) => {
      toast.success("Đã xóa bài kiểm tra")
      if (inspectingAssessmentId === deletedId) {
        setInspectingAssessmentId("")
      }
      onAssessmentDeleted()
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể xóa bài kiểm tra"))
    },
  })

  const handleSubmitAssessment = () => {
    if (!title.trim()) {
      toast.error("Vui lòng nhập tiêu đề bài kiểm tra.")
      return
    }
    if (!courseId) {
      toast.error("Vui lòng chọn lớp học trước khi tạo bài kiểm tra.")
      return
    }

    let finalQuestions = [...stagedQuestions]
    if (inputMode === "manual") {
      const { question: pendingManual, error } = buildManualDraftQuestion()
      if (error) {
        toast.error(error)
        return
      }
      if (pendingManual) {
        finalQuestions = [...finalQuestions, pendingManual]
      }
    }

    if (finalQuestions.length === 0) {
      toast.error(
        "Vui lòng nhập ít nhất 1 câu hỏi hoặc import từ file trước khi tạo bài kiểm tra.",
      )
      return
    }

    for (let i = 0; i < finalQuestions.length; i += 1) {
      const q = finalQuestions[i]
      if (q.options.length < 2 || !q.options.some((o) => o.is_correct)) {
        toast.error(
          `Câu #${i + 1} cần ít nhất 2 phương án và tối thiểu 1 đáp án đúng.`,
        )
        return
      }
    }

    createAssessmentWorkflowMutation.mutate(finalQuestions)
  }

  const selectedScanCount = scannedItems.filter((item) => item.selected).length

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <ClipboardList className="size-5 text-primary" aria-hidden="true" />
            Tạo bài kiểm tra
          </h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Giao bài cho lớp{" "}
            <span className="font-medium text-foreground">
              {className || "chưa chọn"}
            </span>{" "}
            bằng cách nhập câu hỏi trực tiếp hoặc import từ file.
          </p>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-12 items-start">
        {/* Main Creation Workspace */}
        <Card className="lg:col-span-8">
          <CardHeader className="pb-4">
            <CardTitle className="text-base font-semibold">
              Thông tin &amp; Câu hỏi bài kiểm tra
            </CardTitle>
            <CardDescription className="text-xs">
              Điền thông tin cơ bản rồi thêm câu hỏi — bài kiểm tra sẽ sẵn sàng
              cho sinh viên ngay sau khi tạo.
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-5 text-xs">
            {/* 1. Assessment Metadata */}
            <div className="space-y-3">
              <div className="space-y-1.5">
                <Label htmlFor="assessment-title-input" className="text-xs">
                  Tiêu đề bài kiểm tra
                </Label>
                <Input
                  id="assessment-title-input"
                  placeholder="VD: Kiểm tra Giữa kỳ"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="space-y-1.5">
                  <Label htmlFor="assessment-type-select" className="text-xs">
                    Loại hình
                  </Label>
                  <Select
                    value={assessmentType}
                    onValueChange={(val) => {
                      const next = val as "QUIZ" | "ASSIGNMENT" | "EXAM"
                      setAssessmentType(next)
                      const isExam = next === "EXAM"
                      setRequireCamera(isExam)
                      setPreventTabSwitch(isExam)
                    }}
                  >
                    <SelectTrigger
                      id="assessment-type-select"
                      className="h-9 text-xs"
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="EXAM">
                        {getAssessmentTypeLabel("EXAM")}
                      </SelectItem>
                      <SelectItem value="QUIZ">
                        {getAssessmentTypeLabel("QUIZ")}
                      </SelectItem>
                      <SelectItem value="ASSIGNMENT">
                        {getAssessmentTypeLabel("ASSIGNMENT")}
                      </SelectItem>
                    </SelectContent>
                  </Select>
                </div>

                <div className="space-y-1.5">
                  <Label
                    htmlFor="assessment-duration-input"
                    className="text-xs"
                  >
                    Thời lượng (phút)
                  </Label>
                  <Input
                    id="assessment-duration-input"
                    type="number"
                    min={1}
                    value={timeLimitMinutes}
                    onChange={(e) => setTimeLimitMinutes(e.target.value)}
                  />
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="assessment-passing-input" className="text-xs">
                    Điểm đạt (%)
                  </Label>
                  <Input
                    id="assessment-passing-input"
                    type="number"
                    min={0}
                    max={100}
                    value={passingScore}
                    onChange={(e) => setPassingScore(e.target.value)}
                  />
                </div>
              </div>

              <div className="rounded-lg border border-border/80 bg-muted/25 p-3 space-y-2">
                <p className="font-medium text-foreground">
                  Quy chế giám sát phòng thi
                </p>
                <div className="flex flex-wrap gap-x-6 gap-y-2">
                  <label
                    htmlFor="assessment-require-camera"
                    className="flex items-center gap-2 cursor-pointer"
                  >
                    <Checkbox
                      id="assessment-require-camera"
                      checked={requireCamera}
                      onCheckedChange={(checked) =>
                        setRequireCamera(checked === true)
                      }
                    />
                    <span>Bắt buộc mở camera</span>
                  </label>
                  <label
                    htmlFor="assessment-prevent-tab"
                    className="flex items-center gap-2 cursor-pointer"
                  >
                    <Checkbox
                      id="assessment-prevent-tab"
                      checked={preventTabSwitch}
                      onCheckedChange={(checked) =>
                        setPreventTabSwitch(checked === true)
                      }
                    />
                    <span>Chống chuyển tab &amp; tự động nộp bài</span>
                  </label>
                </div>
                {(requireCamera || preventTabSwitch) && (
                  <div className="flex items-center gap-2 pt-1">
                    <Label
                      htmlFor="assessment-max-violations"
                      className="text-xs"
                    >
                      Số lần cảnh báo tối đa:
                    </Label>
                    <Input
                      id="assessment-max-violations"
                      type="number"
                      min={1}
                      max={10}
                      className="h-7 w-20 text-xs"
                      value={maxViolations}
                      onChange={(e) => setMaxViolations(e.target.value)}
                    />
                  </div>
                )}
              </div>
            </div>

            {/* 2. Question Input Modes: ONLY 2 choices */}
            <div className="border-t border-border/70 pt-4 space-y-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <span className="font-semibold text-foreground text-sm">
                  Thêm câu hỏi
                </span>
                <span className="text-[11px] text-muted-foreground">
                  Chọn nhập trực tiếp hoặc import từ file câu hỏi
                </span>
              </div>

              <Tabs
                value={inputMode}
                onValueChange={(v) => setInputMode(v as "manual" | "import")}
                className="space-y-3"
              >
                <TabsList
                  data-testid="question-input-mode-tabs"
                  className="grid w-full grid-cols-2"
                >
                  <TabsTrigger value="manual" className="text-xs gap-1.5">
                    <Plus className="size-3.5" aria-hidden="true" />
                    Nhập câu hỏi &amp; đáp án
                  </TabsTrigger>
                  <TabsTrigger value="import" className="text-xs gap-1.5">
                    <FileUp className="size-3.5" aria-hidden="true" />
                    Import từ file câu hỏi
                  </TabsTrigger>
                </TabsList>

                {/* MODE A: Direct manual question + answer options */}
                <TabsContent value="manual" className="space-y-3 mt-0">
                  <div className="rounded-lg border border-border bg-card p-3.5 space-y-3">
                    <div className="space-y-1.5">
                      <Label
                        htmlFor="manual-question-text"
                        className="text-xs font-medium"
                      >
                        Nội dung câu hỏi
                      </Label>
                      <textarea
                        id="manual-question-text"
                        rows={2}
                        placeholder="Nhập nội dung câu hỏi..."
                        value={manualQuestionText}
                        onChange={(e) => setManualQuestionText(e.target.value)}
                        className="flex min-h-[68px] w-full rounded-md border border-input bg-transparent px-3 py-2 text-xs shadow-xs placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
                      />
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <Label className="text-xs font-medium">
                          Các phương án trả lời
                        </Label>
                        <span className="text-[11px] text-muted-foreground">
                          Tích vào ô bên trái để đánh dấu đáp án đúng (có thể
                          chọn nhiều)
                        </span>
                      </div>

                      <div className="space-y-2">
                        {manualOptions.map((opt, optIdx) => {
                          const letter = OPTION_LETTERS[optIdx]
                          const isRequired = optIdx < 2
                          const checkboxId = `manual-opt-correct-${letter}`
                          return (
                            <div
                              key={letter}
                              className={`flex items-center gap-2 rounded-md border px-2.5 py-1.5 transition-colors ${
                                opt.is_correct
                                  ? "border-primary/40 bg-primary-soft/35"
                                  : "border-border/80 bg-surface"
                              }`}
                            >
                              <Checkbox
                                id={checkboxId}
                                checked={opt.is_correct}
                                aria-label={`Đánh dấu đáp án ${letter} là đúng`}
                                onCheckedChange={(checked) => {
                                  setManualOptions((prev) =>
                                    prev.map((item, idx) =>
                                      idx === optIdx
                                        ? {
                                            ...item,
                                            is_correct: checked === true,
                                          }
                                        : item,
                                    ),
                                  )
                                }}
                              />
                              <label
                                htmlFor={checkboxId}
                                className="text-xs font-semibold w-5 text-center cursor-pointer text-foreground"
                              >
                                {letter}.
                              </label>
                              <Input
                                value={opt.option_text}
                                onChange={(e) => {
                                  const val = e.target.value
                                  setManualOptions((prev) =>
                                    prev.map((item, idx) =>
                                      idx === optIdx
                                        ? { ...item, option_text: val }
                                        : item,
                                    ),
                                  )
                                }}
                                placeholder={
                                  isRequired
                                    ? `Đáp án ${letter} (bắt buộc)`
                                    : `Đáp án ${letter} (tùy chọn)`
                                }
                                className="h-8 text-xs border-0 bg-transparent shadow-none focus-visible:ring-0 px-1"
                              />
                              {opt.is_correct && (
                                <Badge
                                  variant="secondary"
                                  className="text-[10px] shrink-0"
                                >
                                  Đúng
                                </Badge>
                              )}
                            </div>
                          )
                        })}
                      </div>
                    </div>

                    <div className="flex justify-end">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        data-testid="add-manual-question-btn"
                        className="gap-1.5 text-xs"
                        onClick={handleAddManualQuestion}
                      >
                        <Plus className="size-3.5" aria-hidden="true" />
                        Thêm câu hỏi vào danh sách
                      </Button>
                    </div>
                  </div>
                </TabsContent>

                {/* MODE B: Import from question file (.docx, .pdf, .txt, .md) with bold answer recognition */}
                <TabsContent value="import" className="space-y-3 mt-0">
                  <div className="rounded-lg border border-border bg-muted/25 p-3.5 space-y-2.5">
                    <Label
                      htmlFor="question-bank-file"
                      className="text-xs font-medium"
                    >
                      Chọn tệp câu hỏi (.docx, .pdf, .txt, .md)
                    </Label>
                    <p className="text-[11px] text-muted-foreground">
                      Hỗ trợ tự động nhận diện câu trả lời đúng được{" "}
                      <span className="font-semibold text-foreground">
                        in đậm
                      </span>{" "}
                      (trong Word, PDF, Markdown) hoặc ghi{" "}
                      <code>Đáp án: A</code>.
                    </p>
                    <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2">
                      <Input
                        ref={fileInputRef}
                        id="question-bank-file"
                        data-testid="question-import-file-input"
                        type="file"
                        accept=".pdf,.docx,.txt,.md"
                        onChange={(e) => {
                          const picked = e.target.files?.[0] || null
                          setSelectedFile(picked)
                          if (picked && courseId) {
                            scanFileMutation.mutate(picked)
                          }
                        }}
                        className="h-9 text-xs bg-surface"
                      />
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        data-testid="scan-question-file-btn"
                        className="h-9 gap-1.5 shrink-0 text-xs"
                        disabled={
                          !selectedFile ||
                          !courseId ||
                          scanFileMutation.isPending
                        }
                        onClick={() => scanFileMutation.mutate(undefined)}
                      >
                        {scanFileMutation.isPending ? (
                          <>
                            <Loader2 className="size-3.5 animate-spin" />
                            Đang quét...
                          </>
                        ) : (
                          <>
                            <FileText className="size-3.5" aria-hidden="true" />
                            Quét lại file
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
                    <div
                      data-testid="scanned-questions-preview"
                      className="space-y-3 rounded-lg border border-border p-3 bg-card"
                    >
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className="font-semibold text-foreground">
                          Câu hỏi đã quét ({selectedScanCount}/
                          {scannedItems.length} đã chọn)
                        </span>
                        <div className="flex items-center gap-2">
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            className="h-7 text-xs"
                            onClick={() => {
                              const selectAll =
                                selectedScanCount < scannedItems.length
                              setScannedItems((prev) =>
                                prev.map((q) => ({
                                  ...q,
                                  selected: selectAll,
                                })),
                              )
                            }}
                          >
                            {selectedScanCount < scannedItems.length
                              ? "Chọn tất cả"
                              : "Bỏ chọn tất cả"}
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            data-testid="add-scanned-questions-btn"
                            className="h-7 text-xs gap-1"
                            disabled={selectedScanCount === 0}
                            onClick={handleAddScannedToStaged}
                          >
                            <Plus className="size-3.5" aria-hidden="true" />
                            Thêm {selectedScanCount} câu hỏi vào bài kiểm tra
                          </Button>
                        </div>
                      </div>

                      <div className="space-y-2.5 max-h-[340px] overflow-y-auto pr-1">
                        {scannedItems.map((item, qIdx) => {
                          const hasCorrect = item.options.some(
                            (o) => o.is_correct,
                          )
                          return (
                            <div
                              key={item.index}
                              data-testid={`scanned-question-${item.index}`}
                              className="rounded-lg border border-border p-2.5 space-y-2 bg-surface/60"
                            >
                              <div className="flex items-start gap-2">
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
                                  className="mt-1.5"
                                />
                                <div className="flex-1 space-y-1.5 min-w-0">
                                  <div className="flex items-center gap-2 flex-wrap">
                                    <span className="font-semibold text-foreground">
                                      Câu #{item.index}
                                    </span>
                                    <Badge
                                      variant="outline"
                                      className="text-[10px]"
                                    >
                                      {formatQuestionTypeLabel(
                                        deriveQuestionType(item.options),
                                      )}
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
                                                options: q.options.map(
                                                  (o, oIdx) =>
                                                    oIdx === optIdx
                                                      ? {
                                                          ...o,
                                                          is_correct:
                                                            checked === true,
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
                </TabsContent>
              </Tabs>
            </div>

            {/* 3. Staged Questions Summary */}
            {stagedQuestions.length > 0 && (
              <div
                data-testid="staged-questions-list"
                className="border-t border-border/70 pt-4 space-y-2.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-foreground">
                    Danh sách câu hỏi sẽ giao ({stagedQuestions.length} câu)
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-7 text-xs text-muted-foreground"
                    onClick={() => setStagedQuestions([])}
                  >
                    Xóa tất cả
                  </Button>
                </div>
                <div className="space-y-2 max-h-[260px] overflow-y-auto pr-1">
                  {stagedQuestions.map((q, qIdx) => (
                    <div
                      key={q.id}
                      data-testid={`staged-question-${qIdx + 1}`}
                      className="rounded-lg border border-border/80 bg-muted/20 p-2.5 space-y-1.5"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-mono text-[11px] text-muted-foreground">
                              #{qIdx + 1}
                            </span>
                            <Badge variant="outline" className="text-[10px]">
                              {formatQuestionTypeLabel(
                                deriveQuestionType(q.options),
                              )}
                            </Badge>
                          </div>
                          <p className="font-medium text-foreground mt-0.5">
                            {q.question_text}
                          </p>
                        </div>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="h-7 px-2 text-destructive shrink-0"
                          aria-label={`Xóa câu ${qIdx + 1}`}
                          onClick={() =>
                            setStagedQuestions((prev) =>
                              prev.filter((item) => item.id !== q.id),
                            )
                          }
                        >
                          <Trash2 className="size-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {q.options.map((opt, optIdx) => (
                          <button
                            key={`${q.id}-${optIdx}`}
                            type="button"
                            onClick={() =>
                              setStagedQuestions((prev) =>
                                prev.map((item) =>
                                  item.id !== q.id
                                    ? item
                                    : {
                                        ...item,
                                        options: item.options.map((o, oIdx) =>
                                          oIdx === optIdx
                                            ? {
                                                ...o,
                                                is_correct: !o.is_correct,
                                              }
                                            : o,
                                        ),
                                      },
                                ),
                              )
                            }
                            className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] transition-colors ${
                              opt.is_correct
                                ? "border-primary/40 bg-primary-soft/50 text-foreground font-medium"
                                : "border-border bg-surface text-muted-foreground"
                            }`}
                          >
                            {String.fromCharCode(65 + optIdx)}.{" "}
                            {opt.option_text}
                            {opt.is_correct && (
                              <CheckCircle2
                                className="size-3 text-primary"
                                aria-hidden="true"
                              />
                            )}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* 4. Single Save / Create Button (No Draft / Publish toggles) */}
            <div className="flex items-center justify-end gap-2 border-t border-border/70 pt-4">
              <Button
                type="button"
                size="sm"
                data-testid="create-assessment-submit-btn"
                disabled={createAssessmentWorkflowMutation.isPending}
                onClick={handleSubmitAssessment}
                className="gap-1.5"
              >
                {createAssessmentWorkflowMutation.isPending ? (
                  <>
                    <Loader2 className="size-4 animate-spin" />
                    Đang tạo bài kiểm tra...
                  </>
                ) : (
                  <>
                    <Plus className="size-4" aria-hidden="true" />
                    Tạo bài kiểm tra
                  </>
                )}
              </Button>
            </div>
          </CardContent>
        </Card>

        {/* Class Assessments List */}
        <Card className="lg:col-span-4">
          <CardHeader className="pb-3">
            <CardTitle className="text-base font-semibold">
              Bài kiểm tra của lớp ({assessments.length})
            </CardTitle>
            <CardDescription className="text-xs">
              Các bài đã giao cho {className || "lớp học hiện tại"}.
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <div className="divide-y divide-border/50 max-h-[540px] overflow-y-auto">
              {assessments.length > 0 ? (
                assessments.map((a) => {
                  const isInspecting = inspectingAssessmentId === a.id
                  return (
                    <div
                      key={a.id}
                      data-testid={`class-assessment-card-${a.id}`}
                      className="p-3.5 text-xs space-y-2"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-semibold text-foreground">
                          {a.title}
                        </span>
                        <Badge
                          variant="outline"
                          className="text-[10px] shrink-0"
                        >
                          {getAssessmentTypeLabel(a.assessment_type)}
                        </Badge>
                      </div>

                      <div className="flex items-center justify-between text-muted-foreground text-[11px]">
                        <span>
                          {a.time_limit_minutes
                            ? `${a.time_limit_minutes} phút`
                            : "Không giới hạn"}
                        </span>
                        <span>Điểm đạt: {a.passing_score_percentage}%</span>
                      </div>

                      {(a.require_camera || a.prevent_tab_switch) && (
                        <div className="flex flex-wrap gap-1.5">
                          {a.require_camera && (
                            <Badge variant="secondary" className="text-[10px]">
                              Bắt buộc camera
                            </Badge>
                          )}
                          {a.prevent_tab_switch && (
                            <Badge variant="secondary" className="text-[10px]">
                              Chống chuyển tab
                            </Badge>
                          )}
                        </div>
                      )}

                      <div className="flex items-center gap-2 pt-1">
                        <Button
                          type="button"
                          size="sm"
                          variant={isInspecting ? "secondary" : "outline"}
                          className="h-7 text-[11px] gap-1"
                          onClick={() =>
                            setInspectingAssessmentId(isInspecting ? "" : a.id)
                          }
                        >
                          <Eye className="size-3" aria-hidden="true" />
                          {isInspecting
                            ? "Ẩn chi tiết"
                            : "Xem câu hỏi & bài nộp"}
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          className="h-7 text-[11px] text-destructive ml-auto gap-1"
                          disabled={deleteAssessmentMutation.isPending}
                          onClick={() => deleteAssessmentMutation.mutate(a.id)}
                        >
                          <Trash2 className="size-3" aria-hidden="true" />
                          Xóa
                        </Button>
                      </div>

                      {isInspecting && (
                        <div className="mt-2 rounded-md border border-border/70 bg-muted/25 p-2.5 space-y-1.5">
                          {isInspectingLoading ? (
                            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                              <Loader2 className="size-3 animate-spin" />
                              Đang tải câu hỏi...
                            </div>
                          ) : inspectingDetail?.assessment_questions &&
                            inspectingDetail.assessment_questions.length > 0 ? (
                            inspectingDetail.assessment_questions.map(
                              (aq, idx) => {
                                const bankItem =
                                  courseQuestionsForLookup?.items?.find(
                                    (q) => q.id === aq.question_id,
                                  )
                                return (
                                  <div
                                    key={aq.id}
                                    className="flex items-center justify-between gap-2 text-[11px]"
                                  >
                                    <span className="truncate text-foreground">
                                      #{idx + 1}.{" "}
                                      {bankItem?.question_text ||
                                        aq.question_id}
                                    </span>
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="ghost"
                                      className="h-6 px-1.5 text-[10px] text-destructive shrink-0"
                                      disabled={
                                        removeAttachedQuestionMutation.isPending
                                      }
                                      onClick={() =>
                                        removeAttachedQuestionMutation.mutate({
                                          assessmentId: a.id,
                                          questionId: aq.question_id,
                                        })
                                      }
                                    >
                                      Gỡ
                                    </Button>
                                  </div>
                                )
                              },
                            )
                          ) : (
                            <p className="text-[11px] text-muted-foreground">
                              Chưa có câu hỏi trong bài kiểm tra này.
                            </p>
                          )}

                          {/* Student Submissions & Attempt Review */}
                          <div className="pt-2 mt-2 border-t border-border/60 space-y-1.5">
                            <p className="font-semibold text-[11px] text-foreground">
                              Bài nộp của sinh viên (
                              {submissionsData?.items?.length ?? 0})
                            </p>
                            {isSubmissionsLoading ? (
                              <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                                <Loader2 className="size-3 animate-spin" />
                                Đang tải danh sách bài nộp...
                              </div>
                            ) : submissionsData?.items &&
                              submissionsData.items.length > 0 ? (
                              submissionsData.items.map((sub) => (
                                <div
                                  key={sub.attempt_id}
                                  data-testid={`submission-row-${sub.attempt_id}`}
                                  className="flex items-center justify-between gap-2 rounded border border-border/60 bg-background px-2 py-1.5 text-[11px]"
                                >
                                  <div className="min-w-0">
                                    <div className="font-medium text-foreground truncate">
                                      {sub.student_name}
                                    </div>
                                    <div className="text-muted-foreground font-mono">
                                      {sub.total_score ?? 0}/
                                      {sub.max_score ?? 0} điểm (
                                      {Math.round(sub.percentage ?? 0)}%)
                                    </div>
                                  </div>
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="outline"
                                    className="h-6 px-2 text-[10px] gap-1 shrink-0"
                                    onClick={() =>
                                      setReviewAttempt({
                                        attemptId: sub.attempt_id,
                                        studentName: sub.student_name,
                                        assessmentTitle: a.title,
                                      })
                                    }
                                  >
                                    <Eye
                                      className="size-3"
                                      aria-hidden="true"
                                    />
                                    Xem bài làm
                                  </Button>
                                </div>
                              ))
                            ) : (
                              <p className="text-[11px] text-muted-foreground">
                                Chưa có sinh viên nào nộp bài.
                              </p>
                            )}
                          </div>
                        </div>
                      )}
                    </div>
                  )
                })
              ) : (
                <div className="p-8 text-center text-xs text-muted-foreground">
                  Chưa có bài kiểm tra nào cho lớp này. Tạo bài ở khung bên
                  trái.
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      </div>

      <TeacherAttemptReviewDialog
        open={Boolean(reviewAttempt)}
        onOpenChange={(open) => {
          if (!open) setReviewAttempt(null)
        }}
        attemptId={reviewAttempt?.attemptId ?? null}
        studentName={reviewAttempt?.studentName}
        assessmentTitle={reviewAttempt?.assessmentTitle}
      />
    </div>
  )
}
