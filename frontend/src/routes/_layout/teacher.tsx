import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, redirect } from "@tanstack/react-router"
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  Bell,
  BookOpen,
  CheckCircle,
  Copy,
  ExternalLink,
  Eye,
  FileCheck2,
  FileText,
  GraduationCap,
  History,
  Layers,
  Loader2,
  Plus,
  Radio,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  TrendingUp,
  Upload,
  Users,
  Video,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import {
  type AssessmentResponse,
  AssessmentsService,
  ClassesService,
  ContentService,
  type CourseResponse,
  CoursesService,
  type LessonResponse,
  LessonsService,
  type QuestionResponse,
  QuestionsService,
} from "@/client"
import {
  TeacherService,
  type TeacherStudentDetailResponse,
} from "@/client/teacherService"
import { MonitoringIntelligencePanel } from "@/components/monitoring/MonitoringIntelligencePanel"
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
import { Progress } from "@/components/ui/progress"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"

export const Route = createFileRoute("/_layout/teacher")({
  component: TeacherDashboardPage,
  beforeLoad: async () => {
    const token = localStorage.getItem("access_token")
    if (!token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Quản lý Lớp học - AdaptiveLearn AI",
      },
    ],
  }),
})

function TeacherDashboardPage() {
  const { user: currentUser, isUserLoading, isAdmin, hasValidRole } = useAuth()
  const queryClient = useQueryClient()

  // State
  const [selectedClassId, setSelectedClassId] = useState<string>("")
  const [activeTab, setActiveTab] = useState("overview")
  const [studentSearch, setStudentSearch] = useState("")
  const [studentPage, setStudentPage] = useState(1)
  const [wsStatus, setWsStatus] = useState<
    "connected" | "connecting" | "disconnected"
  >("disconnected")

  // Modals & Sheets
  const [selectedStudentDetail, setSelectedStudentDetail] =
    useState<TeacherStudentDetailResponse | null>(null)
  const [detailSheetOpen, setDetailSheetOpen] = useState(false)
  const [monitoringDetailSession, setMonitoringDetailSession] = useState<{
    sessionId: string
    studentName: string
    assessmentTitle: string
  } | null>(null)
  const [monitoringDetailOpen, setMonitoringDetailOpen] = useState(false)
  const [resolveAlertId, setResolveAlertId] = useState<string | null>(null)
  const [resolveNotes, setResolveNotes] = useState("")
  const [resolveDialogOpen, setResolveDialogOpen] = useState(false)

  // Intervention Modal
  const [interventionDialogOpen, setInterventionDialogOpen] = useState(false)
  const [interventionStudentId, setInterventionStudentId] = useState("")
  const [interventionAlertId, setInterventionAlertId] = useState<string | null>(
    null,
  )
  const [interventionType, setInterventionType] = useState("CONTACTED_STUDENT")
  const [interventionNotes, setInterventionNotes] = useState("")
  const [interventionAction, setInterventionAction] = useState("")

  // Course & Class Creation State
  const [newCourseDialogOpen, setNewCourseDialogOpen] = useState(false)
  const [newCourseTitle, setNewCourseTitle] = useState("")
  const [newCourseDesc, setNewCourseDesc] = useState("")
  const [newCoursePublish, setNewCoursePublish] = useState(true)

  const [newClassDialogOpen, setNewClassDialogOpen] = useState(false)
  const [newClassCourseId, setNewClassCourseId] = useState("")
  const [newClassName, setNewClassName] = useState("")
  const [newClassDesc, setNewClassDesc] = useState("")
  const [newClassPublish, setNewClassPublish] = useState(true)

  // Question Bank State
  const [newQuestionDialogOpen, setNewQuestionDialogOpen] = useState(false)
  const [newQuestionText, setNewQuestionText] = useState("")
  const [newQuestionDifficulty, setNewQuestionDifficulty] = useState("MEDIUM")
  const [newQuestionType, setNewQuestionType] = useState("SINGLE_CHOICE")
  const [opt1, setOpt1] = useState("")
  const [opt2, setOpt2] = useState("")
  const [opt3, setOpt3] = useState("")
  const [opt4, setOpt4] = useState("")
  const [correctOpts, setCorrectOpts] = useState<number[]>([1])
  const [questionDifficultyFilter, setQuestionDifficultyFilter] =
    useState("ALL")

  // Lesson & Media Authoring State (Phase 04)
  const [authorCourseId, setAuthorCourseId] = useState("")
  const [selectedAuthorLessonId, setSelectedAuthorLessonId] = useState("")
  const [newLessonTitle, setNewLessonTitle] = useState("")
  const [newLessonDesc, setNewLessonDesc] = useState("")
  const [newVideoTitle, setNewVideoTitle] = useState("")
  const [newVideoPath, setNewVideoPath] = useState("")
  const [uploadDocTitle, setUploadDocTitle] = useState("")
  const [uploadDocFile, setUploadDocFile] = useState<File | null>(null)

  // Assessment Question Attachment State (Phase 05)
  const [managingAssessmentId, setManagingAssessmentId] = useState("")

  // Assessment Creation State
  const [newAssessmentDialogOpen, setNewAssessmentDialogOpen] = useState(false)
  const [newAssessmentTitle, setNewAssessmentTitle] = useState("")
  const [newAssessmentType, setNewAssessmentType] = useState("QUIZ")
  const [newAssessmentMinutes, setNewAssessmentMinutes] = useState("30")
  const [newAssessmentPassingScore, setNewAssessmentPassingScore] =
    useState("60")

  // WebSocket Ref
  const wsRef = useRef<WebSocket | null>(null)

  // 1. Fetch Teacher Classes
  const {
    data: classesRaw,
    isLoading: isClassesLoading,
    isError: isClassesError,
    refetch: refetchClasses,
  } = useQuery({
    queryKey: ["teacherClasses"],
    queryFn: TeacherService.getClasses,
    enabled: !!hasValidRole,
  })
  const classList = Array.isArray(classesRaw) ? classesRaw : []

  // Set default selected class once loaded
  useEffect(() => {
    if (
      classList.length > 0 &&
      (!selectedClassId || !classList.some((c) => c.id === selectedClassId))
    ) {
      setSelectedClassId(classList[0].id)
    }
  }, [classList, selectedClassId])

  // 2. Fetch Class Overview KPIs
  const { data: dashboard, refetch: refetchDashboard } = useQuery({
    queryKey: ["teacherDashboard", selectedClassId],
    queryFn: () => TeacherService.getClassDashboard(selectedClassId),
    enabled: !!selectedClassId,
  })

  // 3. Fetch Student Roster
  const { data: studentsData } = useQuery({
    queryKey: ["teacherStudents", selectedClassId, studentPage, studentSearch],
    queryFn: () =>
      TeacherService.getClassStudents(
        selectedClassId,
        studentPage,
        10,
        studentSearch,
      ),
    enabled: !!selectedClassId,
  })

  // 4. Fetch Alerts
  const { data: alertsData, refetch: refetchAlerts } = useQuery({
    queryKey: ["teacherAlerts", selectedClassId],
    queryFn: () => TeacherService.getAlerts(selectedClassId),
    enabled: !!selectedClassId,
  })

  // 5. Fetch Live Monitoring Telemetry
  const { data: liveSessions = [] } = useQuery({
    queryKey: ["teacherLiveMonitoring", selectedClassId],
    queryFn: () => TeacherService.getLiveMonitoring(selectedClassId),
    enabled: !!selectedClassId,
    refetchInterval: 15000, // Background polling fallback
  })

  // 5b. Fetch All Class Monitoring Sessions (live + completed + Gemini summaries)
  const { data: classMonitoringSessions = [] } = useQuery({
    queryKey: ["teacherClassMonitoringSessions", selectedClassId],
    queryFn: () => TeacherService.getClassMonitoringSessions(selectedClassId),
    enabled: !!selectedClassId && activeTab === "monitoring",
  })

  // 6. Fetch Class Analytics
  const { data: analytics } = useQuery({
    queryKey: ["teacherAnalytics", selectedClassId],
    queryFn: () => TeacherService.getClassAnalytics(selectedClassId),
    enabled: !!selectedClassId && activeTab === "analytics",
  })

  // 7. Fetch Interventions
  const { data: interventions = [], refetch: refetchInterventions } = useQuery({
    queryKey: ["teacherInterventions", selectedClassId],
    queryFn: () => TeacherService.getInterventions(selectedClassId),
    enabled: !!selectedClassId && activeTab === "interventions",
  })

  // Selected class & course helpers
  const selectedClass = classList.find((c) => c.id === selectedClassId)
  const currentCourseId = selectedClass?.course_id || ""

  // 8. Fetch Teacher Courses (both published & user's own drafts)
  const { data: teacherCoursesData, refetch: refetchCourses } = useQuery({
    queryKey: ["teacherCoursesList"],
    queryFn: async () => {
      const [pubRes, draftRes] = await Promise.all([
        CoursesService.listCoursesApiV1CoursesGet({
          query: { page: 1, page_size: 50, status: "PUBLISHED" },
        }),
        CoursesService.listCoursesApiV1CoursesGet({
          query: { page: 1, page_size: 50, status: "DRAFT" },
        }),
      ])
      const map = new Map<string, CourseResponse>()
      for (const c of [
        ...(draftRes.data?.items || []),
        ...(pubRes.data?.items || []),
      ]) {
        map.set(c.id, c)
      }
      return { items: Array.from(map.values()) }
    },
    enabled: !!hasValidRole,
  })

  const availableCourses = teacherCoursesData?.items || []
  const manageableCourses = availableCourses.filter(
    (c) => isAdmin || c.creator_id === currentUser?.id,
  )

  // 9. Fetch Question Bank for Current Course
  const { data: questionsData, refetch: refetchQuestions } = useQuery({
    queryKey: ["teacherCourseQuestions", currentCourseId],
    queryFn: async () => {
      if (!currentCourseId) return null
      const res =
        await QuestionsService.listCourseQuestionsApiV1QuestionsCourseCourseIdGet(
          {
            path: { course_id: currentCourseId },
          },
        )
      return res.data
    },
    enabled: !!currentCourseId && activeTab === "assessments",
  })

  // 10. Fetch Assessments for Current Class Cohort
  const { data: classAssessmentsData, refetch: refetchAssessments } = useQuery({
    queryKey: ["teacherClassAssessments", selectedClassId],
    queryFn: async () => {
      if (!selectedClassId) return null
      const res = await AssessmentsService.listAssessmentsApiV1AssessmentsGet({
        query: { class_id: selectedClassId, page: 1, page_size: 50 },
      })
      return res.data
    },
    enabled: !!selectedClassId && activeTab === "assessments",
  })

  // 11. Fetch Lessons for Selected Authoring Course
  const { data: authorLessonsData, refetch: refetchAuthorLessons } = useQuery({
    queryKey: ["teacherAuthorLessons", authorCourseId],
    queryFn: async () => {
      if (!authorCourseId) return null
      const res =
        await CoursesService.listCourseLessonsApiV1CoursesCourseIdLessonsGet({
          path: { course_id: authorCourseId },
        })
      return res.data
    },
    enabled: !!authorCourseId && activeTab === "courses",
  })

  // 12. Fetch Selected Lesson Details (Videos & Documents)
  const { data: authorLessonDetail, refetch: refetchAuthorLessonDetail } =
    useQuery({
      queryKey: ["teacherAuthorLessonDetail", selectedAuthorLessonId],
      queryFn: async () => {
        if (!selectedAuthorLessonId) return null
        const res = await LessonsService.getLessonApiV1LessonsLessonIdGet({
          path: { lesson_id: selectedAuthorLessonId },
        })
        return res.data
      },
      enabled: !!selectedAuthorLessonId && activeTab === "courses",
    })

  // 13. Fetch Selected Assessment Details (Attached Questions)
  const {
    data: managingAssessmentDetail,
    refetch: refetchManagingAssessmentDetail,
  } = useQuery({
    queryKey: ["teacherManagingAssessment", managingAssessmentId],
    queryFn: async (): Promise<AssessmentResponse | null> => {
      if (!managingAssessmentId) return null
      const res =
        await AssessmentsService.getAssessmentApiV1AssessmentsAssessmentIdGet({
          path: { assessment_id: managingAssessmentId },
        })
      if (res.data && "assessment_questions" in res.data) {
        return res.data
      }
      return res.data
        ? ({
            ...res.data,
            assessment_questions: [],
          } as unknown as AssessmentResponse)
        : null
    },
    enabled: !!managingAssessmentId && activeTab === "assessments",
  })

  // Mutations for Course, Class, Question, and Assessment Creation
  const createCourseMutation = useMutation({
    mutationFn: async () => {
      const res = await CoursesService.createCourseApiV1CoursesPost({
        body: {
          title: newCourseTitle.trim(),
          description: newCourseDesc.trim() || null,
        },
      })
      const created = res.data
      if (newCoursePublish && created?.id) {
        await CoursesService.updateCourseApiV1CoursesCourseIdPatch({
          path: { course_id: created.id },
          body: { status: "PUBLISHED" },
        })
      }
      return created
    },
    onSuccess: (created) => {
      toast.success(
        newCoursePublish
          ? `Đã tạo và xuất bản khóa học "${created?.title || newCourseTitle}"`
          : "Đã tạo bản nháp khóa học mới",
      )
      setNewCourseDialogOpen(false)
      setNewCourseTitle("")
      setNewCourseDesc("")
      if (created?.id) {
        setNewClassCourseId(created.id)
      }
      refetchCourses()
      queryClient.invalidateQueries({ queryKey: ["courseCatalog"] })
    },
    onError: () => {
      toast.error("Không thể tạo khóa học")
    },
  })

  const toggleCoursePublishMutation = useMutation({
    mutationFn: async (params: {
      courseId: string
      status: "PUBLISHED" | "DRAFT"
    }) => {
      const res = await CoursesService.updateCourseApiV1CoursesCourseIdPatch({
        path: { course_id: params.courseId },
        body: { status: params.status },
      })
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(
        updated.status === "PUBLISHED"
          ? `Đã xuất bản khóa học "${updated.title}"`
          : `Đã chuyển khóa học "${updated.title}" về bản nháp`,
      )
      refetchCourses()
      queryClient.invalidateQueries({ queryKey: ["courseCatalog"] })
    },
    onError: () => {
      toast.error("Không thể cập nhật trạng thái khóa học")
    },
  })

  const createClassMutation = useMutation({
    mutationFn: async () => {
      const targetCourseId = newClassCourseId || manageableCourses[0]?.id
      if (!targetCourseId) {
        throw new Error("Vui lòng chọn hoặc tạo một khóa học trước")
      }
      const res =
        await CoursesService.createClassApiV1CoursesCourseIdClassesPost({
          path: { course_id: targetCourseId },
          body: {
            name: newClassName.trim(),
            description: newClassDesc.trim() || null,
          },
        })
      const created = res.data
      if (newClassPublish && created?.id) {
        await ClassesService.updateClassApiV1ClassesClassIdPatch({
          path: { class_id: created.id },
          body: { status: "PUBLISHED" },
        })
      }
      return created
    },
    onSuccess: (created) => {
      toast.success(`Đã tạo lớp học "${created.name}" thành công`)
      setNewClassDialogOpen(false)
      setNewClassName("")
      setNewClassDesc("")
      setSelectedClassId(created.id)
      refetchClasses()
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
    },
    onError: (err: unknown) => {
      const msg = err instanceof Error ? err.message : "Không thể tạo lớp học"
      toast.error(msg)
    },
  })

  const toggleClassPublishMutation = useMutation({
    mutationFn: async (params: {
      classId: string
      status: "PUBLISHED" | "DRAFT"
    }) => {
      const res = await ClassesService.updateClassApiV1ClassesClassIdPatch({
        path: { class_id: params.classId },
        body: { status: params.status },
      })
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(
        updated.status === "PUBLISHED"
          ? `Đã mở ghi danh cho lớp "${updated.name}"`
          : `Đã chuyển lớp "${updated.name}" sang bản nháp`,
      )
      refetchClasses()
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
    },
    onError: () => {
      toast.error("Không thể cập nhật trạng thái lớp học")
    },
  })

  const toggleCorrectOpt = (optNum: number) => {
    if (newQuestionType === "MULTIPLE_CHOICE") {
      setCorrectOpts((prev) => {
        if (prev.includes(optNum)) {
          return prev.length > 1 ? prev.filter((item) => item !== optNum) : prev
        }
        return [...prev, optNum]
      })
    } else {
      setCorrectOpts([optNum])
    }
  }

  const createQuestionMutation = useMutation({
    mutationFn: async () => {
      if (!currentCourseId) throw new Error("Chưa liên kết khóa học")
      return await QuestionsService.createQuestionApiV1QuestionsPost({
        body: {
          course_id: currentCourseId,
          question_text: newQuestionText,
          difficulty: newQuestionDifficulty as any,
          question_type: newQuestionType as any,
          points: 1.0,
          options: [
            {
              option_text: opt1,
              position: 1,
              is_correct: correctOpts.includes(1),
            },
            {
              option_text: opt2,
              position: 2,
              is_correct: correctOpts.includes(2),
            },
            ...(opt3
              ? [
                  {
                    option_text: opt3,
                    position: 3,
                    is_correct: correctOpts.includes(3),
                  },
                ]
              : []),
            ...(opt4
              ? [
                  {
                    option_text: opt4,
                    position: 4,
                    is_correct: correctOpts.includes(4),
                  },
                ]
              : []),
          ],
        },
      })
    },
    onSuccess: () => {
      toast.success("Đã thêm câu hỏi vào Ngân hàng Câu hỏi")
      setNewQuestionDialogOpen(false)
      setNewQuestionText("")
      setOpt1("")
      setOpt2("")
      setOpt3("")
      setOpt4("")
      setCorrectOpts([1])
      refetchQuestions()
    },
    onError: () => {
      toast.error("Không thể thêm câu hỏi vào ngân hàng")
    },
  })

  const createLessonMutation = useMutation({
    mutationFn: async () => {
      if (!authorCourseId || !newLessonTitle.trim()) {
        throw new Error("Vui lòng nhập tiêu đề bài học")
      }
      const res =
        await CoursesService.createLessonApiV1CoursesCourseIdLessonsPost({
          path: { course_id: authorCourseId },
          body: {
            title: newLessonTitle.trim(),
            description: newLessonDesc.trim() || null,
          },
        })
      return res.data
    },
    onSuccess: (created) => {
      toast.success(`Đã tạo bài học "${created?.title || newLessonTitle}"`)
      setNewLessonTitle("")
      setNewLessonDesc("")
      if (created?.id) setSelectedAuthorLessonId(created.id)
      void refetchAuthorLessons()
    },
    onError: () => toast.error("Không thể tạo bài học mới"),
  })

  const toggleLessonStatusMutation = useMutation({
    mutationFn: async (params: {
      lessonId: string
      status: "PUBLISHED" | "DRAFT"
    }) => {
      const res = await LessonsService.updateLessonApiV1LessonsLessonIdPatch({
        path: { lesson_id: params.lessonId },
        body: { status: params.status },
      })
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(
        updated.status === "PUBLISHED"
          ? `Đã xuất bản bài học "${updated.title}"`
          : `Đã chuyển "${updated.title}" về bản nháp`,
      )
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
    },
    onError: () => toast.error("Không thể cập nhật trạng thái bài học"),
  })

  const reorderLessonsMutation = useMutation({
    mutationFn: async (
      orders: Array<{ lesson_id: string; position: number }>,
    ) => {
      if (!authorCourseId) return
      await CoursesService.reorderLessonsApiV1CoursesCourseIdLessonsReorderPost(
        {
          path: { course_id: authorCourseId },
          body: { orders },
        },
      )
    },
    onSuccess: () => {
      toast.success("Đã cập nhật thứ tự bài học")
      void refetchAuthorLessons()
    },
    onError: () => toast.error("Không thể sắp xếp lại thứ tự bài học"),
  })

  const deleteLessonMutation = useMutation({
    mutationFn: async (lessonId: string) => {
      await LessonsService.deleteLessonApiV1LessonsLessonIdDelete({
        path: { lesson_id: lessonId },
      })
      return lessonId
    },
    onSuccess: (deletedId) => {
      toast.success("Đã xóa bài học")
      if (selectedAuthorLessonId === deletedId) {
        setSelectedAuthorLessonId("")
      }
      void refetchAuthorLessons()
    },
    onError: () => toast.error("Không thể xóa bài học"),
  })

  const attachVideoMutation = useMutation({
    mutationFn: async () => {
      if (
        !selectedAuthorLessonId ||
        !newVideoTitle.trim() ||
        !newVideoPath.trim()
      ) {
        throw new Error("Vui lòng nhập đầy đủ tên và đường dẫn video")
      }
      const res =
        await LessonsService.createVideoApiV1LessonsLessonIdVideosPost({
          path: { lesson_id: selectedAuthorLessonId },
          body: {
            title: newVideoTitle.trim(),
            storage_path: newVideoPath.trim(),
          },
        })
      return res.data
    },
    onSuccess: () => {
      toast.success("Đã đính kèm video vào bài học")
      setNewVideoTitle("")
      setNewVideoPath("")
      void refetchAuthorLessonDetail()
    },
    onError: () => toast.error("Không thể đính kèm video"),
  })

  const uploadDocumentMutation = useMutation({
    mutationFn: async () => {
      if (!selectedAuthorLessonId || !uploadDocFile) {
        throw new Error("Vui lòng chọn tệp tài liệu để tải lên")
      }
      const title = uploadDocTitle.trim() || uploadDocFile.name
      const res =
        await LessonsService.uploadDocumentApiV1LessonsLessonIdDocumentsUploadPost(
          {
            path: { lesson_id: selectedAuthorLessonId },
            body: {
              file: uploadDocFile,
              title,
            },
          },
        )
      return res.data
    },
    onSuccess: () => {
      toast.success("Đã tải lên tài liệu cho bài học")
      setUploadDocTitle("")
      setUploadDocFile(null)
      void refetchAuthorLessonDetail()
    },
    onError: () => toast.error("Không thể tải lên tài liệu"),
  })

  const deleteDocumentMutation = useMutation({
    mutationFn: async (documentId: string) => {
      await ContentService.deleteDocumentApiV1DocumentsDocumentIdDelete({
        path: { document_id: documentId },
      })
    },
    onSuccess: () => {
      toast.success("Đã xóa tài liệu")
      void refetchAuthorLessonDetail()
    },
    onError: () => toast.error("Không thể xóa tài liệu"),
  })

  const addQuestionToAssessmentMutation = useMutation({
    mutationFn: async (params: {
      assessmentId: string
      questionId: string
      position: number
    }) => {
      const res =
        await AssessmentsService.addQuestionToAssessmentApiV1AssessmentsAssessmentIdQuestionsPost(
          {
            path: { assessment_id: params.assessmentId },
            body: {
              question_id: params.questionId,
              position: params.position,
            },
          },
        )
      return res.data
    },
    onSuccess: () => {
      toast.success("Đã gắn câu hỏi vào bài kiểm tra")
      void refetchManagingAssessmentDetail()
    },
    onError: () => toast.error("Không thể gắn câu hỏi (có thể đã tồn tại)"),
  })

  const removeQuestionFromAssessmentMutation = useMutation({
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
      void refetchManagingAssessmentDetail()
    },
    onError: () => toast.error("Không thể gỡ câu hỏi"),
  })

  const toggleAssessmentStatusMutation = useMutation({
    mutationFn: async (params: {
      assessmentId: string
      status: "PUBLISHED" | "DRAFT"
    }) => {
      const res =
        await AssessmentsService.updateAssessmentApiV1AssessmentsAssessmentIdPatch(
          {
            path: { assessment_id: params.assessmentId },
            body: { status: params.status },
          },
        )
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(
        updated.status === "PUBLISHED"
          ? `Đã mở bài kiểm tra "${updated.title}"`
          : `Đã chuyển bài kiểm tra "${updated.title}" về bản nháp`,
      )
      void refetchAssessments()
      void refetchManagingAssessmentDetail()
    },
    onError: () => toast.error("Không thể cập nhật trạng thái bài kiểm tra"),
  })

  const createAssessmentMutation = useMutation({
    mutationFn: async () => {
      if (!currentCourseId) throw new Error("Chưa liên kết khóa học")
      return await AssessmentsService.createAssessmentApiV1AssessmentsPost({
        body: {
          course_id: currentCourseId,
          class_id: selectedClassId || null,
          title: newAssessmentTitle,
          assessment_type: newAssessmentType as any,
          time_limit_minutes: newAssessmentMinutes
            ? Number(newAssessmentMinutes)
            : null,
          passing_score_percentage: Number(newAssessmentPassingScore) || 60,
          max_attempts: 1,
        },
      })
    },
    onSuccess: () => {
      toast.success("Đã xuất bản bài kiểm tra cho lớp học")
      setNewAssessmentDialogOpen(false)
      setNewAssessmentTitle("")
      refetchAssessments()
    },
    onError: () => {
      toast.error("Không thể tạo bài kiểm tra")
    },
  })

  // Realtime WebSocket Connection Lifecycle
  useEffect(() => {
    if (!selectedClassId) return

    setWsStatus("connecting")
    const wsUrl = TeacherService.getWebSocketUrl(selectedClassId)
    const ws = new WebSocket(wsUrl)
    wsRef.current = ws

    let pingTimer: any = null

    ws.onopen = () => {
      setWsStatus("connected")
      // Send heartbeat ping every 25s
      pingTimer = setInterval(() => {
        if (ws.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: "ping" }))
        }
      }, 25000)
    }

    ws.onmessage = (event) => {
      try {
        const payload = JSON.parse(event.data)
        if (
          payload.event === "alert_acknowledged" ||
          payload.event === "alert_resolved" ||
          payload.event === "alerts_evaluated"
        ) {
          queryClient.invalidateQueries({
            queryKey: ["teacherAlerts", selectedClassId],
          })
          queryClient.invalidateQueries({
            queryKey: ["teacherDashboard", selectedClassId],
          })
          toast.info(`Cảnh báo đã cập nhật: ${payload.event.replace("_", " ")}`)
        } else if (payload.event === "intervention_created") {
          queryClient.invalidateQueries({
            queryKey: ["teacherInterventions", selectedClassId],
          })
          queryClient.invalidateQueries({
            queryKey: ["teacherAlerts", selectedClassId],
          })
          toast.success("Đã ghi nhận can thiệp hỗ trợ mới")
        }
      } catch {
        // Silently ignore ping/pong or unparseable packets
      }
    }

    ws.onerror = () => {
      setWsStatus("disconnected")
    }

    ws.onclose = () => {
      setWsStatus("disconnected")
      if (pingTimer) clearInterval(pingTimer)
    }

    return () => {
      if (pingTimer) clearInterval(pingTimer)
      ws.close()
    }
  }, [selectedClassId, queryClient])

  // Mutations
  const evaluateMutation = useMutation({
    mutationFn: () => TeacherService.evaluateAlerts(selectedClassId),
    onSuccess: (data) => {
      toast.success(
        `Đã đánh giá tín hiệu. Đã tạo/cập nhật ${data.length} cảnh báo.`,
      )
      refetchAlerts()
      refetchDashboard()
    },
    onError: () => toast.error("Không thể đánh giá tín hiệu lớp học"),
  })

  const ackMutation = useMutation({
    mutationFn: (alertId: string) => TeacherService.acknowledgeAlert(alertId),
    onSuccess: () => {
      toast.success("Đã xác nhận cảnh báo")
      refetchAlerts()
      refetchDashboard()
    },
    onError: () => toast.error("Không thể xác nhận cảnh báo"),
  })

  const resolveMutation = useMutation({
    mutationFn: ({ id, notes }: { id: string; notes: string }) =>
      TeacherService.resolveAlert(id, notes),
    onSuccess: () => {
      toast.success("Đã đánh dấu cảnh báo là đã xử lý")
      setResolveDialogOpen(false)
      setResolveNotes("")
      setResolveAlertId(null)
      refetchAlerts()
      refetchDashboard()
    },
    onError: () => toast.error("Không thể xử lý cảnh báo"),
  })

  const interventionMutation = useMutation({
    mutationFn: (payload: {
      student_id: string
      class_id: string
      intervention_type: string
      notes: string
      alert_id?: string | null
      action_taken?: string | null
    }) => TeacherService.createIntervention(payload),
    onSuccess: () => {
      toast.success("Đã ghi nhận can thiệp hỗ trợ thành công")
      setInterventionDialogOpen(false)
      setInterventionNotes("")
      setInterventionAction("")
      setInterventionAlertId(null)
      refetchInterventions()
      refetchAlerts()
    },
    onError: () => toast.error("Không thể ghi nhận can thiệp hỗ trợ"),
  })

  const handleOpenStudentDetail = async (studentId: string) => {
    try {
      const detail = await TeacherService.getStudentDetail(
        selectedClassId,
        studentId,
      )
      setSelectedStudentDetail(detail)
      setDetailSheetOpen(true)
    } catch {
      toast.error("Không thể tải dữ liệu chẩn đoán người học")
    }
  }

  if (isUserLoading) {
    return (
      <div
        data-testid="teacher-loading"
        className="flex flex-col items-center justify-center min-h-[400px] gap-3 text-muted-foreground"
      >
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <p className="text-sm">Đang tải Trung tâm Quản lý Lớp học...</p>
      </div>
    )
  }

  if (!currentUser || !hasValidRole) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-4">
        <GraduationCap className="h-12 w-12 text-muted-foreground" />
        <h1 className="text-2xl font-bold">Truy cập bị từ chối</h1>
        <p className="text-muted-foreground">
          Trung tâm Quản lý Lớp học yêu cầu tài khoản đã xác thực trên nền tảng.
        </p>
      </div>
    )
  }

  if (isClassesLoading) {
    return (
      <div
        data-testid="teacher-loading"
        className="flex flex-col items-center justify-center min-h-[400px] gap-3 text-muted-foreground"
      >
        <Loader2 className="h-8 w-8 animate-spin text-primary" />
        <p className="text-sm">Đang tải Trung tâm Quản lý Lớp học...</p>
      </div>
    )
  }

  if (isClassesError) {
    return (
      <div
        data-testid="teacher-error"
        className="p-8 border border-destructive/30 rounded-lg text-center flex flex-col items-center justify-center gap-3 my-8"
      >
        <AlertTriangle className="h-10 w-10 text-destructive" />
        <h2 className="text-xl font-semibold">Không thể tải Dữ liệu Lớp học</h2>
        <p className="text-sm text-muted-foreground max-w-md">
          Đã xảy ra lỗi khi kết nối tới máy chủ. Vui lòng kiểm tra lại kết nối
          mạng hoặc thử lại.
        </p>
        <Button variant="outline" onClick={() => refetchClasses()}>
          Thử lại
        </Button>
      </div>
    )
  }

  const sharedCourseAndClassDialogs = (
    <>
      {/* ============================================================== */}
      {/* CREATE COURSE DIALOG                                           */}
      {/* ============================================================== */}
      <Dialog open={newCourseDialogOpen} onOpenChange={setNewCourseDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <BookOpen className="size-5 text-primary" /> Tạo Khóa học mới
            </DialogTitle>
            <DialogDescription>
              Tạo mới đề cương giáo trình để mở lớp học và thêm bài giảng.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-3 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="courseTitle">Tiêu đề Khóa học</Label>
              <Input
                id="courseTitle"
                placeholder="VD: Giải tích Nâng cao & Phương trình Vi phân"
                value={newCourseTitle}
                onChange={(e) => setNewCourseTitle(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="courseDesc">Mô tả / Tổng quan Đề cương</Label>
              <Input
                id="courseDesc"
                placeholder="Tóm tắt mục tiêu học tập của khóa học..."
                value={newCourseDesc}
                onChange={(e) => setNewCourseDesc(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label>Trạng thái xuất bản</Label>
              <Select
                value={newCoursePublish ? "PUBLISHED" : "DRAFT"}
                onValueChange={(v) => setNewCoursePublish(v === "PUBLISHED")}
              >
                <SelectTrigger className="h-8 text-xs">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="PUBLISHED">
                    Xuất bản ngay (PUBLISHED)
                  </SelectItem>
                  <SelectItem value="DRAFT">Lưu bản nháp (DRAFT)</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewCourseDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              onClick={() => {
                if (!newCourseTitle.trim()) {
                  toast.error("Vui lòng nhập tiêu đề khóa học")
                  return
                }
                createCourseMutation.mutate()
              }}
              disabled={createCourseMutation.isPending}
            >
              {createCourseMutation.isPending ? "Đang tạo..." : "Tạo Khóa học"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ============================================================== */}
      {/* CREATE CLASS DIALOG                                            */}
      {/* ============================================================== */}
      <Dialog open={newClassDialogOpen} onOpenChange={setNewClassDialogOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <GraduationCap className="size-5 text-primary" /> Tạo Lớp học mới
            </DialogTitle>
            <DialogDescription>
              Mở một lớp học thuộc khóa học của bạn để người học có thể tham gia
              và theo dõi tiến độ.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 py-3 text-xs">
            {manageableCourses.length === 0 ? (
              <div className="rounded-lg border border-dashed p-4 text-center space-y-2">
                <p className="text-muted-foreground">
                  Bạn chưa sở hữu khóa học nào để mở lớp. Hãy tạo một khóa học
                  trước.
                </p>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setNewClassDialogOpen(false)
                    setNewCourseDialogOpen(true)
                  }}
                >
                  <Plus className="size-3.5 mr-1" /> Tạo Khóa học ngay
                </Button>
              </div>
            ) : (
              <>
                <div className="space-y-1.5">
                  <Label htmlFor="newClassCourse">Khóa học Liên kết</Label>
                  <Select
                    value={newClassCourseId || manageableCourses[0]?.id || ""}
                    onValueChange={setNewClassCourseId}
                  >
                    <SelectTrigger id="newClassCourse" className="h-8 text-xs">
                      <SelectValue placeholder="Chọn khóa học..." />
                    </SelectTrigger>
                    <SelectContent>
                      {manageableCourses.map((c) => (
                        <SelectItem key={c.id} value={c.id}>
                          {c.title}{" "}
                          {c.status === "DRAFT"
                            ? "(Bản nháp)"
                            : "(Đã xuất bản)"}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="newClassName">Tên Lớp học</Label>
                  <Input
                    id="newClassName"
                    placeholder="VD: Python Cơ bản - Lớp tối K12"
                    value={newClassName}
                    onChange={(e) => setNewClassName(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="newClassDesc">Mô tả (Tùy chọn)</Label>
                  <Input
                    id="newClassDesc"
                    placeholder="Lịch học hoặc ghi chú dành cho người học..."
                    value={newClassDesc}
                    onChange={(e) => setNewClassDesc(e.target.value)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label>Trạng thái lớp học</Label>
                  <Select
                    value={newClassPublish ? "PUBLISHED" : "DRAFT"}
                    onValueChange={(v) => setNewClassPublish(v === "PUBLISHED")}
                  >
                    <SelectTrigger className="h-8 text-xs">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="PUBLISHED">
                        Mở ghi danh ngay (PUBLISHED)
                      </SelectItem>
                      <SelectItem value="DRAFT">
                        Lưu bản nháp (DRAFT)
                      </SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </>
            )}
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewClassDialogOpen(false)}
            >
              Hủy
            </Button>
            {manageableCourses.length > 0 && (
              <Button
                onClick={() => {
                  if (!newClassName.trim()) {
                    toast.error("Vui lòng nhập tên lớp học")
                    return
                  }
                  createClassMutation.mutate()
                }}
                disabled={createClassMutation.isPending}
              >
                {createClassMutation.isPending ? "Đang tạo..." : "Tạo Lớp học"}
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )

  if (classList.length === 0) {
    return (
      <>
        <div
          data-testid="teacher-empty-classes"
          className="p-8 border rounded-lg text-center flex flex-col items-center justify-center gap-3 my-8"
        >
          <GraduationCap className="h-10 w-10 text-muted-foreground" />
          <h2 className="text-xl font-semibold">
            Chưa có Lớp học được phân công
          </h2>
          <p className="text-sm text-muted-foreground max-w-md">
            Hiện bạn chưa được phân công lớp học nào đang hoạt động. Bạn có thể
            tạo khóa học và mở lớp học mới ngay tại đây để bắt đầu quản lý.
          </p>
          <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
            <Button
              size="sm"
              className="gap-1.5"
              onClick={() => {
                if (!newClassCourseId && manageableCourses.length > 0) {
                  setNewClassCourseId(manageableCourses[0].id)
                }
                setNewClassDialogOpen(true)
              }}
            >
              <Plus className="size-4" /> Tạo Lớp học mới
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="gap-1.5"
              onClick={() => setNewCourseDialogOpen(true)}
            >
              <BookOpen className="size-4" /> Tạo Khóa học mới
            </Button>
          </div>
        </div>
        {sharedCourseAndClassDialogs}
      </>
    )
  }

  const labelStatus = (code?: string | null) => {
    const map: Record<string, string> = {
      ACTIVE: "ĐANG MỞ",
      ACKNOWLEDGED: "ĐÃ XÁC NHẬN",
      RESOLVED: "ĐÃ XỬ LÝ",
      CRITICAL: "KHẨN CẤP",
      HIGH: "CAO",
      MEDIUM: "TRUNG BÌNH",
      LOW: "THẤP",
      LEARNING: "ĐANG HỌC",
      IDLE: "TẠM NGHỈ",
      AT_RISK: "CÓ NGUY CƠ",
      STRUGGLING: "GẶP KHÓ KHĂN",
      COMPLETED: "HOÀN THÀNH",
      BEGINNER: "CƠ BẢN",
      INTERMEDIATE: "TRUNG BÌNH",
      ADVANCED: "NÂNG CAO",
      EASY: "DỄ",
      HARD: "KHÓ",
      QUIZ: "BÀI KIỂM TRA",
      EXAM: "BÀI THI",
      PUBLISHED: "ĐÃ XUẤT BẢN",
      DRAFT: "BẢN NHÁP",
    }
    if (!code) return "—"
    return map[code.toUpperCase()] || code
  }

  return (
    <div className="flex flex-col gap-6">
      {/* Top Header & Cohort Selection */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight flex items-center gap-2">
            <GraduationCap className="h-8 w-8 text-primary" /> Trung tâm Quản lý
            Lớp học
          </h1>
          <p className="text-muted-foreground">
            Phân tích lớp học thời gian thực, dữ liệu quan sát và hỗ trợ can
            thiệp học tập.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {/* Realtime Stream Status */}
          <Badge
            variant={wsStatus === "connected" ? "default" : "secondary"}
            className="flex items-center gap-1.5 py-1 px-2.5 font-medium"
          >
            <Radio
              className={`h-3.5 w-3.5 ${
                wsStatus === "connected" ? "text-brand-mint" : "text-warning"
              }`}
              aria-hidden="true"
            />
            {wsStatus === "connected"
              ? "Luồng trực tiếp Hoạt động"
              : "Chế độ Cập nhật định kỳ"}
          </Badge>

          {/* Class Cohort Picker */}
          <div className="w-[220px]">
            <Select
              value={selectedClassId}
              onValueChange={(val) => {
                setSelectedClassId(val)
                setStudentPage(1)
              }}
            >
              <SelectTrigger>
                <SelectValue placeholder="Chọn Lớp học" />
              </SelectTrigger>
              <SelectContent>
                {classList.map((cls) => (
                  <SelectItem key={cls.id} value={cls.id}>
                    {cls.name} ({cls.student_count} người học)
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          {selectedClass && (
            <Button
              variant="outline"
              size="sm"
              className="gap-1.5 text-xs"
              onClick={() => {
                navigator.clipboard?.writeText(selectedClass.id)
                toast.success("Đã sao chép mã lớp học để chia sẻ")
              }}
              title="Sao chép mã lớp học"
            >
              <Copy className="size-3.5" aria-hidden="true" />
              Mã lớp
            </Button>
          )}

          {selectedClass?.status === "DRAFT" && (
            <Button
              size="sm"
              variant="secondary"
              className="text-xs"
              disabled={toggleClassPublishMutation.isPending}
              onClick={() =>
                toggleClassPublishMutation.mutate({
                  classId: selectedClass.id,
                  status: "PUBLISHED",
                })
              }
            >
              Mở ghi danh
            </Button>
          )}

          <Button
            size="sm"
            onClick={() => {
              if (!newClassCourseId && manageableCourses.length > 0) {
                setNewClassCourseId(manageableCourses[0].id)
              }
              setNewClassDialogOpen(true)
            }}
            className="gap-1.5 text-xs"
          >
            <Plus className="size-3.5" aria-hidden="true" />
            Tạo lớp
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={() => evaluateMutation.mutate()}
            disabled={evaluateMutation.isPending || !selectedClassId}
            className="gap-2"
          >
            <Sparkles className="h-4 w-4 text-ai-accent" aria-hidden="true" />
            Quét tín hiệu
          </Button>
        </div>
      </div>

      {/* High-Level Class KPIs */}
      {dashboard && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Người học đã ghi danh</CardDescription>
              <CardTitle className="text-2xl font-bold flex items-center justify-between">
                {dashboard.total_students}
                <Users className="h-4 w-4 text-muted-foreground" />
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                {dashboard.active_students} hoạt động tuần này
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Đang học Hôm nay</CardDescription>
              <CardTitle className="text-2xl font-bold text-success">
                {dashboard.currently_learning_students}
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                Hoạt động trong 24 giờ qua
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Cần chú ý</CardDescription>
              <CardTitle className="text-2xl font-bold text-warning">
                {dashboard.students_requiring_attention}
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                {dashboard.inactive_students} không hoạt động &gt; 7 ngày
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Tiến độ Trung bình</CardDescription>
              <CardTitle className="text-2xl font-bold">
                {dashboard.average_progress_percent}%
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <Progress
                value={dashboard.average_progress_percent}
                className="h-1.5"
              />
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="p-4 pb-2">
              <CardDescription>Độ chính xác Lớp học</CardDescription>
              <CardTitle className="text-2xl font-bold">
                {dashboard.average_accuracy_percent}%
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                Điểm TB: {dashboard.average_assessment_score} điểm
              </p>
            </CardContent>
          </Card>

          <Card
            className={
              dashboard.active_alerts_count > 0 ? "border-warning/60" : ""
            }
          >
            <CardHeader className="p-4 pb-2">
              <CardDescription>Cảnh báo Đang mở</CardDescription>
              <CardTitle className="text-2xl font-bold text-danger flex items-center justify-between">
                {dashboard.active_alerts_count}
                <Bell className="h-4 w-4" aria-hidden="true" />
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 pt-0">
              <p className="text-xs text-muted-foreground">
                {dashboard.critical_alerts_count} mức độ khẩn cấp
              </p>
            </CardContent>
          </Card>
        </div>
      )}

      {/* Main Tabs Navigation */}
      <Tabs value={activeTab} onValueChange={setActiveTab} className="w-full">
        <div className="overflow-x-auto pb-1">
          <TabsList className="grid grid-cols-4 sm:grid-cols-7 w-full min-w-[720px]">
            <TabsTrigger value="overview" className="gap-1.5 text-xs">
              <Bell className="size-3.5" /> Tổng quan &amp; Cảnh báo
            </TabsTrigger>
            <TabsTrigger value="roster" className="gap-1.5 text-xs">
              <Users className="size-3.5" /> Danh sách Người học
            </TabsTrigger>
            <TabsTrigger value="courses" className="gap-1.5 text-xs">
              <BookOpen className="size-3.5" /> Khóa học &amp; Nội dung
            </TabsTrigger>
            <TabsTrigger value="assessments" className="gap-1.5 text-xs">
              <Sparkles className="size-3.5" /> Ngân hàng Câu hỏi
            </TabsTrigger>
            <TabsTrigger value="analytics" className="gap-1.5 text-xs">
              <TrendingUp className="size-3.5" /> Phân tích
            </TabsTrigger>
            <TabsTrigger value="monitoring" className="gap-1.5 text-xs">
              <Video className="size-3.5" /> Giám sát Trực tiếp
            </TabsTrigger>
            <TabsTrigger value="interventions" className="gap-1.5 text-xs">
              <History className="size-3.5" /> Can thiệp Hỗ trợ
            </TabsTrigger>
          </TabsList>
        </div>

        {/* ============================================================== */}
        {/* TAB 1: ALERTS & LIVE OBSERVATIONAL MONITORING                  */}
        {/* ============================================================== */}
        <TabsContent value="overview" className="flex flex-col gap-6 mt-6">
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Live Alerts Stream */}
            <div className="lg:col-span-2 flex flex-col gap-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-lg font-semibold">
                    Cảnh báo Vận hành Lớp học
                  </h2>
                  <p className="text-sm text-muted-foreground">
                    Tín hiệu học tập cần hành động, gián đoạn học kéo dài và
                    thông báo giám sát.
                  </p>
                </div>
                <Badge variant="outline">
                  {alertsData?.items.filter((a) => a.status === "ACTIVE")
                    .length || 0}{" "}
                  Đang mở
                </Badge>
              </div>

              {alertsData && alertsData.items.length > 0 ? (
                <div className="flex flex-col gap-3">
                  {alertsData.items.map((alert) => (
                    <Card
                      key={alert.id}
                      className={`transition-all ${
                        alert.severity === "CRITICAL"
                          ? "border-danger bg-danger/5"
                          : alert.severity === "HIGH"
                            ? "border-warning bg-warning/5"
                            : ""
                      }`}
                    >
                      <CardHeader className="p-4 pb-2">
                        <div className="flex items-start justify-between gap-4">
                          <div className="flex items-center gap-2">
                            <Badge
                              variant={
                                alert.severity === "CRITICAL" ||
                                alert.severity === "HIGH"
                                  ? "destructive"
                                  : "secondary"
                              }
                            >
                              {labelStatus(alert.severity)}
                            </Badge>
                            <Badge variant="outline">{alert.alert_type}</Badge>
                            <span className="text-xs text-muted-foreground">
                              {new Date(alert.created_at).toLocaleTimeString(
                                "vi-VN",
                                {
                                  hour: "2-digit",
                                  minute: "2-digit",
                                },
                              )}
                            </span>
                          </div>

                          <Badge
                            variant={
                              alert.status === "ACTIVE"
                                ? "default"
                                : alert.status === "ACKNOWLEDGED"
                                  ? "secondary"
                                  : "outline"
                            }
                          >
                            {labelStatus(alert.status)}
                          </Badge>
                        </div>
                        <CardTitle className="text-base font-semibold mt-2">
                          {alert.title}
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="p-4 pt-0">
                        <p className="text-sm text-muted-foreground">
                          {alert.message}
                        </p>
                        {alert.student_name && (
                          <p className="text-xs font-medium text-foreground mt-2">
                            Người học: {alert.student_name}
                          </p>
                        )}
                        {alert.resolution_notes && (
                          <div className="mt-2 p-2 bg-muted rounded text-xs">
                            <span className="font-semibold">
                              Ghi chú Xử lý:
                            </span>{" "}
                            {alert.resolution_notes}
                          </div>
                        )}
                      </CardContent>
                      <CardFooter className="p-4 pt-0 flex justify-end gap-2">
                        {alert.status === "ACTIVE" && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => ackMutation.mutate(alert.id)}
                            disabled={ackMutation.isPending}
                          >
                            <CheckCircle className="h-3.5 w-3.5 mr-1" /> Xác
                            nhận
                          </Button>
                        )}
                        {alert.status !== "RESOLVED" && (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => {
                              setResolveAlertId(alert.id)
                              setResolveDialogOpen(true)
                            }}
                          >
                            Đánh dấu đã xử lý
                          </Button>
                        )}
                        <Button
                          size="sm"
                          onClick={() => {
                            setInterventionStudentId(alert.student_id)
                            setInterventionAlertId(alert.id)
                            setInterventionDialogOpen(true)
                          }}
                        >
                          Can thiệp
                        </Button>
                      </CardFooter>
                    </Card>
                  ))}
                </div>
              ) : (
                <div className="p-8 border rounded-lg flex flex-col items-center justify-center text-center gap-2">
                  <CheckCircle
                    className="h-8 w-8 text-success"
                    aria-hidden="true"
                  />
                  <p className="font-medium">Không có Cảnh báo Đang mở</p>
                  <p className="text-xs text-muted-foreground">
                    Tất cả người học đều đang tham gia và tiến bộ ổn định trong
                    ngưỡng bình thường.
                  </p>
                </div>
              )}
            </div>

            {/* Live Observational Monitoring Section */}
            <div className="flex flex-col gap-4">
              <div>
                <h2 className="text-lg font-semibold flex items-center gap-2">
                  <Video className="h-5 w-5 text-primary" /> Quan sát Phiên thi
                  Trực tiếp
                </h2>
                <p className="text-sm text-muted-foreground">
                  Thông số quan sát trung tính cho các bài kiểm tra đang diễn
                  ra.
                </p>
              </div>

              {liveSessions.length > 0 ? (
                <div className="flex flex-col gap-3">
                  {liveSessions.map((session) => (
                    <Card key={session.session_id} className="p-4">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-sm">
                          {session.student_name}
                        </span>
                        <Badge
                          variant={
                            session.attention_status === "REVIEW_SUGGESTED"
                              ? "destructive"
                              : "outline"
                          }
                          className="text-xs"
                        >
                          {session.attention_status === "REVIEW_SUGGESTED"
                            ? "Đề xuất Xem lại"
                            : "Bình thường"}
                        </Badge>
                      </div>
                      <p className="text-xs text-muted-foreground mt-1">
                        Bài thi: {session.assessment_title}
                      </p>
                      <div className="flex items-center justify-between text-xs text-muted-foreground mt-2">
                        <span>
                          Camera: {session.camera_state.replace("camera_", "")}
                        </span>
                        <span>
                          Bất thường: {session.recent_anomalies_count}
                        </span>
                      </div>
                      <Button
                        size="sm"
                        variant="outline"
                        className="w-full mt-2 h-7 text-xs gap-1.5"
                        onClick={() => {
                          setMonitoringDetailSession({
                            sessionId: session.session_id,
                            studentName: session.student_name,
                            assessmentTitle: session.assessment_title,
                          })
                          setMonitoringDetailOpen(true)
                        }}
                      >
                        <Sparkles className="size-3" /> Xem phân tích AI &amp;
                        Timeline
                      </Button>
                    </Card>
                  ))}
                </div>
              ) : (
                <Card className="p-6 text-center text-muted-foreground text-sm">
                  Hiện chưa có người học nào đang làm bài kiểm tra có giám sát.
                </Card>
              )}
            </div>
          </div>
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 2: STUDENT STATUS ROSTER (PAGINATED & SEARCHABLE)          */}
        {/* ============================================================== */}
        <TabsContent value="roster" className="flex flex-col gap-4 mt-6">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="relative w-full sm:w-80">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="Tìm người học theo tên hoặc email..."
                value={studentSearch}
                onChange={(e) => {
                  setStudentSearch(e.target.value)
                  setStudentPage(1)
                }}
                className="pl-8"
              />
            </div>
            <div className="text-sm text-muted-foreground">
              Tổng số người học: {studentsData?.total || 0}
            </div>
          </div>

          <div className="border rounded-lg overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Người học</TableHead>
                  <TableHead>Trạng thái</TableHead>
                  <TableHead>Tiến độ</TableHead>
                  <TableHead>Độ chính xác</TableHead>
                  <TableHead>Cấp độ Khó</TableHead>
                  <TableHead>Dấu hiệu Giám sát</TableHead>
                  <TableHead className="text-right">Thao tác</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {studentsData && studentsData.items.length > 0 ? (
                  studentsData.items.map((student) => (
                    <TableRow key={student.student_id}>
                      <TableCell>
                        <div className="font-medium">
                          {student.student_name}
                        </div>
                        <div className="text-xs text-muted-foreground">
                          {student.student_email}
                        </div>
                      </TableCell>
                      <TableCell>
                        <Badge
                          variant={
                            student.learning_status === "LEARNING"
                              ? "default"
                              : student.learning_status === "IDLE"
                                ? "secondary"
                                : "destructive"
                          }
                        >
                          {labelStatus(student.learning_status)}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        <div className="flex items-center gap-2">
                          <Progress
                            value={student.progress_percent}
                            className="w-16 h-2"
                          />
                          <span className="text-xs">
                            {student.progress_percent}%
                          </span>
                        </div>
                      </TableCell>
                      <TableCell>
                        {student.accuracy_percent !== null ? (
                          <span className="font-semibold">
                            {student.accuracy_percent}%
                          </span>
                        ) : (
                          <span className="text-muted-foreground text-xs">
                            Chưa có lượt làm
                          </span>
                        )}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">
                          {labelStatus(student.difficulty_tier)}
                        </Badge>
                      </TableCell>
                      <TableCell>
                        {student.monitoring_signal_summary ? (
                          <Badge variant="secondary" className="text-xs">
                            {student.monitoring_signal_summary}
                          </Badge>
                        ) : (
                          <span className="text-muted-foreground text-xs">
                            —
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-right space-x-2">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() =>
                            handleOpenStudentDetail(student.student_id)
                          }
                        >
                          <Eye className="h-4 w-4 mr-1" /> Chi tiết
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => {
                            setInterventionStudentId(student.student_id)
                            setInterventionAlertId(null)
                            setInterventionDialogOpen(true)
                          }}
                        >
                          Can thiệp
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))
                ) : (
                  <TableRow>
                    <TableCell
                      colSpan={7}
                      className="text-center py-6 text-muted-foreground"
                    >
                      Không tìm thấy người học nào khớp với tiêu chí lọc.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>

          {/* Pagination Controls */}
          {studentsData && studentsData.total_pages > 1 && (
            <div className="flex justify-between items-center mt-2">
              <span className="text-xs text-muted-foreground">
                Trang {studentsData.page} / {studentsData.total_pages}
              </span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setStudentPage((p) => Math.max(1, p - 1))}
                  disabled={studentPage <= 1}
                >
                  Trước
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() =>
                    setStudentPage((p) =>
                      Math.min(studentsData.total_pages, p + 1),
                    )
                  }
                  disabled={studentPage >= studentsData.total_pages}
                >
                  Sau
                </Button>
              </div>
            </div>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 3: CLASS ANALYTICS                                         */}
        {/* ============================================================== */}
        <TabsContent value="analytics" className="flex flex-col gap-6 mt-6">
          {analytics ? (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Mastery Overview */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg">
                    Phân bố Mức độ Thành thạo Lớp học
                  </CardTitle>
                  <CardDescription>
                    Mức thành thạo chủ đề trung bình:{" "}
                    {Math.round(analytics.mastery.average_mastery * 100)}%
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  <div>
                    <h4 className="text-sm font-semibold text-success mb-2 flex items-center gap-1">
                      <CheckCircle className="h-4 w-4" aria-hidden="true" /> Chủ
                      đề Thế mạnh
                    </h4>
                    {analytics.mastery.strong_topics.length > 0 ? (
                      <div className="flex flex-wrap gap-2">
                        {analytics.mastery.strong_topics.map((t) => (
                          <Badge key={t.topic_id} variant="secondary">
                            {t.title} ({Math.round(t.average_mastery * 100)}%)
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        Chưa ghi nhận chủ đề nổi bật nào.
                      </p>
                    )}
                  </div>

                  <div>
                    <h4 className="text-sm font-semibold text-warning mb-2 flex items-center gap-1">
                      <AlertTriangle className="h-4 w-4" aria-hidden="true" />{" "}
                      Chủ đề Cần Bổ trợ (Còn yếu)
                    </h4>
                    {analytics.mastery.weak_topics.length > 0 ? (
                      <div className="flex flex-wrap gap-2">
                        {analytics.mastery.weak_topics.map((t) => (
                          <Badge key={t.topic_id} variant="destructive">
                            {t.title} ({Math.round(t.average_mastery * 100)}%)
                          </Badge>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-muted-foreground">
                        Không phát hiện chủ đề nào còn yếu.
                      </p>
                    )}
                  </div>
                </CardContent>
              </Card>

              {/* Performance Section */}
              <Card>
                <CardHeader>
                  <CardTitle className="text-lg">
                    Hiệu suất Bài kiểm tra
                  </CardTitle>
                  <CardDescription>
                    Tổng lượt làm: {analytics.performance.total_attempts} | Tỷ
                    lệ đạt: {analytics.performance.pass_rate ?? 0}%
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex justify-between items-center">
                    <span className="text-sm">Độ chính xác Trung bình</span>
                    <span className="font-bold text-lg">
                      {analytics.performance.average_accuracy ?? 0}%
                    </span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-sm">
                      Số ngày học tích cực (TB Lớp)
                    </span>
                    <span className="font-bold text-lg">
                      {analytics.engagement.active_learning_days_avg} ngày
                    </span>
                  </div>
                </CardContent>
              </Card>
            </div>
          ) : (
            <div className="p-8 text-center text-muted-foreground">
              Đang tải dữ liệu phân tích...
            </div>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 4: INTERVENTION HISTORY                                    */}
        {/* ============================================================== */}
        <TabsContent value="interventions" className="flex flex-col gap-4 mt-6">
          <div className="flex justify-between items-center">
            <div>
              <h2 className="text-lg font-semibold">
                Nhật ký Can thiệp Hỗ trợ Lớp học
              </h2>
              <p className="text-sm text-muted-foreground">
                Lịch sử các hành động hỗ trợ học tập dành cho người học gặp khó
                khăn hoặc gián đoạn.
              </p>
            </div>
            <Button
              onClick={() => {
                setInterventionStudentId("")
                setInterventionAlertId(null)
                setInterventionDialogOpen(true)
              }}
            >
              + Ghi nhận Can thiệp
            </Button>
          </div>

          <div className="border rounded-lg overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Ngày</TableHead>
                  <TableHead>Người học</TableHead>
                  <TableHead>Loại hình</TableHead>
                  <TableHead>Hành động thực hiện</TableHead>
                  <TableHead>Ghi chú</TableHead>
                  <TableHead>Người thực hiện</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {interventions.length > 0 ? (
                  interventions.map((item) => (
                    <TableRow key={item.id}>
                      <TableCell className="text-xs text-muted-foreground whitespace-nowrap">
                        {new Date(item.created_at).toLocaleDateString("vi-VN")}
                      </TableCell>
                      <TableCell className="font-medium">
                        {item.student_name || item.student_id}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline">
                          {item.intervention_type}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-sm">
                        {item.action_taken || "Theo dõi tiêu chuẩn"}
                      </TableCell>
                      <TableCell className="text-sm max-w-xs truncate">
                        {item.notes}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {item.teacher_name || "Người quản lý"}
                      </TableCell>
                    </TableRow>
                  ))
                ) : (
                  <TableRow>
                    <TableCell
                      colSpan={6}
                      className="text-center py-6 text-muted-foreground"
                    >
                      Chưa có lượt can thiệp nào được ghi nhận cho lớp học này.
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 5: COURSE & CURRICULUM MANAGEMENT                          */}
        {/* ============================================================== */}
        <TabsContent value="courses" className="flex flex-col gap-6 mt-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <BookOpen className="size-5 text-primary" /> Quản lý Khóa học
                &amp; Nội dung
              </h2>
              <p className="text-sm text-muted-foreground">
                Quản lý giáo trình, đính kèm bài học đa phương tiện và xuất bản
                tới các lớp học.
              </p>
            </div>
            <Button
              onClick={() => setNewCourseDialogOpen(true)}
              className="gap-1.5 text-xs"
            >
              <Plus className="size-4" /> Tạo Bản nháp Khóa học
            </Button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {teacherCoursesData?.items?.map((c: CourseResponse) => (
              <Card
                key={c.id}
                className="flex flex-col justify-between border-border/70 bg-card/60"
              >
                <CardHeader className="pb-3">
                  <div className="flex items-center justify-between gap-2">
                    <Badge
                      variant={
                        c.status === "PUBLISHED" ? "default" : "secondary"
                      }
                      className="text-[10px]"
                    >
                      {labelStatus(c.status)}
                    </Badge>
                    <span className="text-xs text-muted-foreground font-mono">
                      {new Date(c.created_at).toLocaleDateString("vi-VN")}
                    </span>
                  </div>
                  <CardTitle className="text-base font-bold line-clamp-1 mt-1">
                    {c.title}
                  </CardTitle>
                  <CardDescription className="text-xs line-clamp-2">
                    {c.description || "Chưa có mô tả"}
                  </CardDescription>
                </CardHeader>
                <CardFooter className="pt-0 flex flex-wrap gap-2">
                  {(isAdmin || c.creator_id === currentUser?.id) && (
                    <>
                      <Button
                        variant={c.status === "PUBLISHED" ? "ghost" : "default"}
                        size="sm"
                        className="text-xs shrink-0"
                        disabled={toggleCoursePublishMutation.isPending}
                        onClick={() =>
                          toggleCoursePublishMutation.mutate({
                            courseId: c.id,
                            status:
                              c.status === "PUBLISHED" ? "DRAFT" : "PUBLISHED",
                          })
                        }
                      >
                        {c.status === "PUBLISHED" ? "Chuyển nháp" : "Xuất bản"}
                      </Button>
                      <Button
                        variant={
                          authorCourseId === c.id ? "secondary" : "outline"
                        }
                        size="sm"
                        className="text-xs shrink-0 gap-1"
                        onClick={() => {
                          setAuthorCourseId(c.id)
                          setSelectedAuthorLessonId("")
                        }}
                      >
                        <Layers className="size-3" /> Biên soạn Bài học
                      </Button>
                    </>
                  )}
                  <Link
                    to="/courses/$courseId"
                    params={{ courseId: c.id }}
                    className="flex-1 min-w-[140px]"
                  >
                    <Button
                      variant="outline"
                      size="sm"
                      className="w-full text-xs gap-1"
                    >
                      Xem Đề cương <ExternalLink className="size-3" />
                    </Button>
                  </Link>
                </CardFooter>
              </Card>
            ))}
          </div>

          {authorCourseId && (
            <Card className="border-primary/30 bg-card/80">
              <CardHeader className="pb-3 border-b border-border/50">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-base font-semibold flex items-center gap-2">
                      <Layers className="size-4 text-primary" />
                      Biên soạn Đề cương &amp; Tài nguyên:{" "}
                      {availableCourses.find((c) => c.id === authorCourseId)
                        ?.title || ""}
                    </CardTitle>
                    <CardDescription className="text-xs">
                      Tạo bài học mới, sắp xếp thứ tự, xuất bản và tải lên tài
                      liệu/video học tập.
                    </CardDescription>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="text-xs"
                    onClick={() => {
                      setAuthorCourseId("")
                      setSelectedAuthorLessonId("")
                    }}
                  >
                    Đóng
                  </Button>
                </div>
              </CardHeader>
              <CardContent className="p-4 grid gap-6 lg:grid-cols-2">
                {/* Left: Lesson CRUD + Ordering */}
                <div className="space-y-4">
                  <div className="rounded-lg border p-3 space-y-2.5 bg-background/60">
                    <Label className="text-xs font-semibold">
                      Thêm Bài học mới
                    </Label>
                    <Input
                      placeholder="Tiêu đề bài học (VD: Chương 1 - Hàm số)"
                      value={newLessonTitle}
                      onChange={(e) => setNewLessonTitle(e.target.value)}
                      className="h-8 text-xs"
                    />
                    <Input
                      placeholder="Mô tả ngắn (tùy chọn)"
                      value={newLessonDesc}
                      onChange={(e) => setNewLessonDesc(e.target.value)}
                      className="h-8 text-xs"
                    />
                    <Button
                      size="sm"
                      className="text-xs gap-1"
                      disabled={
                        !newLessonTitle.trim() || createLessonMutation.isPending
                      }
                      onClick={() => createLessonMutation.mutate()}
                    >
                      <Plus className="size-3.5" /> Tạo Bài học
                    </Button>
                  </div>

                  <div className="space-y-2">
                    <div className="text-xs font-semibold text-muted-foreground">
                      Danh sách Bài học ({authorLessonsData?.items?.length ?? 0}
                      )
                    </div>
                    {(() => {
                      const sortedLessons = [
                        ...(authorLessonsData?.items || []),
                      ].sort((a, b) => a.position - b.position)
                      if (sortedLessons.length === 0) {
                        return (
                          <div className="rounded-lg border border-dashed p-6 text-center text-xs text-muted-foreground">
                            Khóa học này chưa có bài học nào.
                          </div>
                        )
                      }
                      const moveLesson = (index: number, delta: -1 | 1) => {
                        const targetIndex = index + delta
                        if (
                          targetIndex < 0 ||
                          targetIndex >= sortedLessons.length
                        ) {
                          return
                        }
                        const copy = [...sortedLessons]
                        const [moved] = copy.splice(index, 1)
                        copy.splice(targetIndex, 0, moved)
                        reorderLessonsMutation.mutate(
                          copy.map((lsn, pos) => ({
                            lesson_id: lsn.id,
                            position: pos + 1,
                          })),
                        )
                      }
                      return (
                        <div className="divide-y rounded-lg border">
                          {sortedLessons.map(
                            (lsn: LessonResponse, idx: number) => (
                              <div
                                key={lsn.id}
                                className={`p-2.5 flex items-center justify-between gap-2 text-xs ${
                                  selectedAuthorLessonId === lsn.id
                                    ? "bg-primary/5"
                                    : ""
                                }`}
                              >
                                <button
                                  type="button"
                                  onClick={() =>
                                    setSelectedAuthorLessonId(lsn.id)
                                  }
                                  className="text-left flex-1 min-w-0"
                                >
                                  <div className="font-medium truncate">
                                    #{idx + 1}. {lsn.title}
                                  </div>
                                  <Badge
                                    variant={
                                      lsn.status === "PUBLISHED"
                                        ? "default"
                                        : "secondary"
                                    }
                                    className="text-[10px] mt-1"
                                  >
                                    {labelStatus(lsn.status)}
                                  </Badge>
                                </button>
                                <div className="flex items-center gap-1 shrink-0">
                                  <Button
                                    variant="ghost"
                                    size="icon"
                                    className="size-7"
                                    aria-label="Lên trên"
                                    disabled={
                                      idx === 0 ||
                                      reorderLessonsMutation.isPending
                                    }
                                    onClick={() => moveLesson(idx, -1)}
                                  >
                                    <ArrowUp className="size-3.5" />
                                  </Button>
                                  <Button
                                    variant="ghost"
                                    size="icon"
                                    className="size-7"
                                    aria-label="Xuống dưới"
                                    disabled={
                                      idx === sortedLessons.length - 1 ||
                                      reorderLessonsMutation.isPending
                                    }
                                    onClick={() => moveLesson(idx, 1)}
                                  >
                                    <ArrowDown className="size-3.5" />
                                  </Button>
                                  <Button
                                    variant="outline"
                                    size="sm"
                                    className="h-7 text-[11px]"
                                    disabled={
                                      toggleLessonStatusMutation.isPending
                                    }
                                    onClick={() =>
                                      toggleLessonStatusMutation.mutate({
                                        lessonId: lsn.id,
                                        status:
                                          lsn.status === "PUBLISHED"
                                            ? "DRAFT"
                                            : "PUBLISHED",
                                      })
                                    }
                                  >
                                    {lsn.status === "PUBLISHED"
                                      ? "Nháp"
                                      : "Xuất bản"}
                                  </Button>
                                  <Button
                                    variant="ghost"
                                    size="icon"
                                    className="size-7 text-destructive"
                                    aria-label="Xóa bài học"
                                    disabled={deleteLessonMutation.isPending}
                                    onClick={() =>
                                      deleteLessonMutation.mutate(lsn.id)
                                    }
                                  >
                                    <Trash2 className="size-3.5" />
                                  </Button>
                                </div>
                              </div>
                            ),
                          )}
                        </div>
                      )
                    })()}
                  </div>
                </div>

                {/* Right: Selected Lesson Media & Documents */}
                <div className="space-y-4">
                  {!selectedAuthorLessonId || !authorLessonDetail ? (
                    <div className="h-full rounded-lg border border-dashed p-8 flex items-center justify-center text-center text-xs text-muted-foreground">
                      Chọn một bài học bên trái để tải lên tài liệu (PDF/DOCX)
                      hoặc đính kèm video bài giảng.
                    </div>
                  ) : (
                    <div className="space-y-4 rounded-lg border p-3 bg-background/60">
                      <div className="font-semibold text-xs flex items-center gap-1.5">
                        <FileText className="size-4 text-primary" />
                        Tài nguyên cho: {authorLessonDetail.title}
                      </div>

                      {/* Upload Document */}
                      <div className="space-y-2 border-t pt-3">
                        <Label className="text-xs font-medium">
                          Tải lên Tài liệu (PDF / DOCX / TXT)
                        </Label>
                        <Input
                          placeholder="Tên hiển thị tài liệu (tùy chọn)"
                          value={uploadDocTitle}
                          onChange={(e) => setUploadDocTitle(e.target.value)}
                          className="h-8 text-xs"
                        />
                        <div className="flex items-center gap-2">
                          <Input
                            type="file"
                            accept=".pdf,.doc,.docx,.txt,.md"
                            onChange={(e) =>
                              setUploadDocFile(e.target.files?.[0] || null)
                            }
                            className="h-8 text-xs"
                          />
                          <Button
                            size="sm"
                            className="h-8 text-xs gap-1 shrink-0"
                            disabled={
                              !uploadDocFile || uploadDocumentMutation.isPending
                            }
                            onClick={() => uploadDocumentMutation.mutate()}
                          >
                            <Upload className="size-3.5" /> Tải lên
                          </Button>
                        </div>
                        {authorLessonDetail.documents &&
                          authorLessonDetail.documents.length > 0 && (
                            <div className="space-y-1 pt-1">
                              {authorLessonDetail.documents.map((doc) => (
                                <div
                                  key={doc.id}
                                  className="flex items-center justify-between text-[11px] bg-secondary/40 rounded px-2 py-1"
                                >
                                  <span className="truncate">
                                    {doc.title} ({doc.file_name})
                                  </span>
                                  <Button
                                    variant="ghost"
                                    size="icon"
                                    className="size-6 text-destructive"
                                    onClick={() =>
                                      deleteDocumentMutation.mutate(doc.id)
                                    }
                                  >
                                    <Trash2 className="size-3" />
                                  </Button>
                                </div>
                              ))}
                            </div>
                          )}
                      </div>

                      {/* Attach Video */}
                      <div className="space-y-2 border-t pt-3">
                        <Label className="text-xs font-medium">
                          Đính kèm Video Bài giảng
                        </Label>
                        <Input
                          placeholder="Tiêu đề video"
                          value={newVideoTitle}
                          onChange={(e) => setNewVideoTitle(e.target.value)}
                          className="h-8 text-xs"
                        />
                        <div className="flex items-center gap-2">
                          <Input
                            placeholder="Đường dẫn lưu trữ / URL video"
                            value={newVideoPath}
                            onChange={(e) => setNewVideoPath(e.target.value)}
                            className="h-8 text-xs"
                          />
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-8 text-xs shrink-0 gap-1"
                            disabled={
                              !newVideoTitle.trim() ||
                              !newVideoPath.trim() ||
                              attachVideoMutation.isPending
                            }
                            onClick={() => attachVideoMutation.mutate()}
                          >
                            <Video className="size-3.5" /> Đính kèm
                          </Button>
                        </div>
                        {authorLessonDetail.videos &&
                          authorLessonDetail.videos.length > 0 && (
                            <div className="space-y-1 pt-1 text-[11px] text-muted-foreground">
                              {authorLessonDetail.videos.map((vid) => (
                                <div
                                  key={vid.id}
                                  className="bg-secondary/40 rounded px-2 py-1 truncate"
                                >
                                  {vid.title} — {vid.storage_path}
                                </div>
                              ))}
                            </div>
                          )}
                      </div>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 6: QUESTION BANK & ASSESSMENTS                             */}
        {/* ============================================================== */}
        <TabsContent value="assessments" className="flex flex-col gap-6 mt-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <Sparkles className="size-5 text-primary" /> Ngân hàng Câu hỏi
                &amp; Đánh giá
              </h2>
              <p className="text-sm text-muted-foreground">
                Biên soạn câu hỏi chuẩn hóa, cấu hình bài kiểm tra giới hạn thời
                gian và quản lý lượt làm bài.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setNewQuestionDialogOpen(true)}
                disabled={!currentCourseId}
                className="gap-1.5 text-xs"
              >
                <Plus className="size-3.5" /> Câu hỏi mới
              </Button>
              <Button
                size="sm"
                onClick={() => setNewAssessmentDialogOpen(true)}
                disabled={!currentCourseId}
                className="gap-1.5 text-xs"
              >
                <Plus className="size-3.5" /> Xuất bản Bài kiểm tra
              </Button>
            </div>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            {/* Question Bank Items */}
            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-base font-semibold flex items-center gap-2">
                    <Layers className="size-4 text-primary" /> Ngân hàng Câu hỏi
                    Khóa học
                  </CardTitle>
                  <Select
                    value={questionDifficultyFilter}
                    onValueChange={setQuestionDifficultyFilter}
                  >
                    <SelectTrigger className="w-[120px] h-8 text-xs">
                      <SelectValue placeholder="Độ khó" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="ALL">Tất cả Mức</SelectItem>
                      <SelectItem value="EASY">Dễ</SelectItem>
                      <SelectItem value="MEDIUM">Trung bình</SelectItem>
                      <SelectItem value="HARD">Khó</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <CardDescription className="text-xs">
                  Câu hỏi đã chuẩn hóa sẵn sàng cho việc sinh đề thích ứng động
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-border/40 max-h-[400px] overflow-y-auto">
                  {questionsData?.items && questionsData.items.length > 0 ? (
                    questionsData.items
                      .filter(
                        (q: QuestionResponse) =>
                          questionDifficultyFilter === "ALL" ||
                          q.difficulty === questionDifficultyFilter,
                      )
                      .map((q: QuestionResponse) => (
                        <div key={q.id} className="p-3 text-xs space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-foreground line-clamp-1">
                              {q.question_text}
                            </span>
                            <Badge
                              variant={
                                q.difficulty === "HARD"
                                  ? "destructive"
                                  : q.difficulty === "MEDIUM"
                                    ? "secondary"
                                    : "outline"
                              }
                              className="text-[10px]"
                            >
                              {labelStatus(q.difficulty)}
                            </Badge>
                          </div>
                          <div className="flex items-center justify-between text-muted-foreground text-[11px]">
                            <span>Loại: {q.question_type}</span>
                            <div className="flex items-center gap-2">
                              <span>
                                {q.options?.length || 0} lựa chọn • {q.points}{" "}
                                điểm
                              </span>
                              {managingAssessmentId && (
                                <Button
                                  size="sm"
                                  variant="outline"
                                  className="h-6 px-2 text-[10px]"
                                  disabled={
                                    addQuestionToAssessmentMutation.isPending ||
                                    managingAssessmentDetail?.assessment_questions?.some(
                                      (aq) => aq.question_id === q.id,
                                    )
                                  }
                                  onClick={() =>
                                    addQuestionToAssessmentMutation.mutate({
                                      assessmentId: managingAssessmentId,
                                      questionId: q.id,
                                      position:
                                        (managingAssessmentDetail
                                          ?.assessment_questions?.length ?? 0) +
                                        1,
                                    })
                                  }
                                >
                                  {managingAssessmentDetail?.assessment_questions?.some(
                                    (aq) => aq.question_id === q.id,
                                  )
                                    ? "Đã gắn"
                                    : "+ Gắn vào Đề"}
                                </Button>
                              )}
                            </div>
                          </div>
                        </div>
                      ))
                  ) : (
                    <div className="p-8 text-center text-xs text-muted-foreground">
                      Chưa có câu hỏi nào cho khóa học này. Nhấn &quot;Câu hỏi
                      mới&quot; để tạo.
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* Class Published Assessments */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base font-semibold flex items-center gap-2">
                  <FileCheck2
                    className="size-4 text-success"
                    aria-hidden="true"
                  />{" "}
                  Bài kiểm tra &amp; Đề thi Đang mở
                </CardTitle>
                <CardDescription className="text-xs">
                  Bài tập và kỳ thi được giao cho{" "}
                  {selectedClass?.name || "lớp học hiện tại"}
                </CardDescription>
              </CardHeader>
              <CardContent className="p-0">
                <div className="divide-y divide-border/40 max-h-[400px] overflow-y-auto">
                  {classAssessmentsData?.items &&
                  classAssessmentsData.items.length > 0 ? (
                    classAssessmentsData.items.map((a) => (
                      <div key={a.id} className="p-3 text-xs space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">
                            {a.title}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <Badge variant="outline" className="text-[10px]">
                              {labelStatus(a.assessment_type)}
                            </Badge>
                            <Badge
                              variant={
                                a.status === "PUBLISHED"
                                  ? "default"
                                  : "secondary"
                              }
                              className="text-[10px]"
                            >
                              {labelStatus(a.status)}
                            </Badge>
                          </div>
                        </div>
                        <div className="flex items-center justify-between text-muted-foreground text-[11px]">
                          <span>
                            Thời lượng:{" "}
                            {a.time_limit_minutes
                              ? `${a.time_limit_minutes} phút`
                              : "Không giới hạn"}
                          </span>
                          <span>Điểm đạt: {a.passing_score_percentage}%</span>
                        </div>
                        <div className="flex items-center gap-2 pt-1">
                          <Button
                            size="sm"
                            variant={
                              managingAssessmentId === a.id
                                ? "secondary"
                                : "outline"
                            }
                            className="h-7 text-[11px]"
                            onClick={() =>
                              setManagingAssessmentId(
                                managingAssessmentId === a.id ? "" : a.id,
                              )
                            }
                          >
                            Gắn Câu hỏi
                          </Button>
                          <Button
                            size="sm"
                            variant={
                              a.status === "PUBLISHED" ? "ghost" : "default"
                            }
                            className="h-7 text-[11px]"
                            disabled={toggleAssessmentStatusMutation.isPending}
                            onClick={() =>
                              toggleAssessmentStatusMutation.mutate({
                                assessmentId: a.id,
                                status:
                                  a.status === "PUBLISHED"
                                    ? "DRAFT"
                                    : "PUBLISHED",
                              })
                            }
                          >
                            {a.status === "PUBLISHED"
                              ? "Chuyển nháp"
                              : "Xuất bản"}
                          </Button>
                        </div>
                      </div>
                    ))
                  ) : (
                    <div className="p-8 text-center text-xs text-muted-foreground">
                      Chưa có bài kiểm tra nào cho lớp này. Nhấn &quot;Xuất bản
                      Bài kiểm tra&quot; để giao bài.
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>
          </div>

          {managingAssessmentId && managingAssessmentDetail && (
            <Card className="border-primary/30 bg-card/80">
              <CardHeader className="pb-2">
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm font-semibold">
                    Câu hỏi đã gắn vào: {managingAssessmentDetail.title} (
                    {managingAssessmentDetail.assessment_questions?.length ?? 0}
                    )
                  </CardTitle>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="text-xs"
                    onClick={() => setManagingAssessmentId("")}
                  >
                    Đóng
                  </Button>
                </div>
                <CardDescription className="text-xs">
                  Nhấn &quot;+ Gắn vào Đề&quot; ở Ngân hàng Câu hỏi bên trên để
                  thêm câu hỏi vào bài kiểm tra này.
                </CardDescription>
              </CardHeader>
              <CardContent className="p-4 space-y-2">
                {managingAssessmentDetail.assessment_questions &&
                managingAssessmentDetail.assessment_questions.length > 0 ? (
                  managingAssessmentDetail.assessment_questions.map(
                    (aq, idx) => {
                      const bankItem = questionsData?.items?.find(
                        (q) => q.id === aq.question_id,
                      )
                      return (
                        <div
                          key={aq.id}
                          className="flex items-center justify-between gap-2 rounded border p-2.5 text-xs"
                        >
                          <div className="min-w-0">
                            <span className="font-mono text-muted-foreground mr-2">
                              #{idx + 1}
                            </span>
                            <span className="font-medium">
                              {bankItem?.question_text || aq.question_id}
                            </span>
                          </div>
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-7 text-destructive text-[11px] shrink-0"
                            disabled={
                              removeQuestionFromAssessmentMutation.isPending
                            }
                            onClick={() =>
                              removeQuestionFromAssessmentMutation.mutate({
                                assessmentId: managingAssessmentId,
                                questionId: aq.question_id,
                              })
                            }
                          >
                            <Trash2 className="size-3.5 mr-1" /> Gỡ
                          </Button>
                        </div>
                      )
                    },
                  )
                ) : (
                  <p className="text-xs text-muted-foreground text-center py-4">
                    Chưa có câu hỏi nào được gắn vào đề này.
                  </p>
                )}
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 7: LIVE OBSERVATIONAL EXAM PROCTORING                       */}
        {/* ============================================================== */}
        <TabsContent value="monitoring" className="flex flex-col gap-6 mt-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <Video className="size-5 text-primary" aria-hidden="true" />{" "}
                Giám sát Quan sát Phiên thi Trực tiếp
              </h2>
              <p className="text-sm text-muted-foreground">
                Thông số quan sát thời gian thực và theo dõi trạng thái tập
                trung cho các bài thi đang diễn ra.
              </p>
            </div>
            <Badge
              variant={wsStatus === "connected" ? "default" : "secondary"}
              className="flex items-center gap-1.5 py-1 px-3 text-xs"
            >
              <Radio
                className={`size-3.5 ${
                  wsStatus === "connected" ? "text-brand-mint" : "text-warning"
                }`}
                aria-hidden="true"
              />
              {wsStatus === "connected"
                ? "WebSocket Hoạt động"
                : "Luồng Cập nhật định kỳ"}
            </Badge>
          </div>

          {/* Ethics Banner */}
          <div className="rounded-lg border border-warning/35 bg-warning/12 p-4 text-xs text-foreground space-y-1.5">
            <div className="font-bold flex items-center gap-1.5 text-sm">
              <ShieldAlert className="size-4" /> Nguyên tắc Quản trị Giám sát
              Quan sát
            </div>
            <p className="text-[11px] leading-relaxed">
              Tín hiệu Quan sát ≠ Kết luận Gian lận. Dữ liệu giám sát (trạng
              thái camera, sự hiện diện khuôn mặt, hướng nhìn) chỉ cung cấp
              thông tin tham khảo khách quan để người quản lý xem xét. Hệ thống
              nghiêm cấm các quy kết tự động, xử phạt hoặc trừ điểm tự động.
            </p>
          </div>

          {/* Active Sessions Grid */}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {liveSessions.length > 0 ? (
              liveSessions.map((session) => (
                <Card
                  key={session.session_id}
                  className="p-4 space-y-3 border-border/80"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h4 className="font-semibold text-sm text-foreground">
                        {session.student_name}
                      </h4>
                      <p className="text-xs text-muted-foreground">
                        Bài thi: {session.assessment_title}
                      </p>
                    </div>
                    <Badge
                      variant={
                        session.attention_status === "REVIEW_SUGGESTED"
                          ? "destructive"
                          : "outline"
                      }
                      className="text-[10px]"
                    >
                      {session.attention_status === "REVIEW_SUGGESTED"
                        ? "Đề xuất Xem lại"
                        : "Luồng Bình thường"}
                    </Badge>
                  </div>

                  <div className="rounded bg-muted/60 p-2.5 space-y-1.5 text-xs">
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        Trạng thái Camera:
                      </span>
                      <span className="font-mono font-medium text-foreground">
                        {session.camera_state.replace("camera_", "")}
                      </span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">
                        Tín hiệu bất thường gần đây:
                      </span>
                      <span className="font-mono font-bold text-foreground">
                        {session.recent_anomalies_count}
                      </span>
                    </div>
                    {session.latest_signal_type && (
                      <div className="flex justify-between">
                        <span className="text-muted-foreground">
                          Dấu hiệu mới nhất:
                        </span>
                        <span className="font-mono text-primary text-[11px]">
                          {session.latest_signal_type}
                        </span>
                      </div>
                    )}
                  </div>

                  <div className="flex flex-col sm:flex-row gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      className="flex-1 text-xs"
                      onClick={() =>
                        handleOpenStudentDetail(session.student_id)
                      }
                    >
                      <Eye className="size-3.5 mr-1.5" /> Hồ sơ Người học
                    </Button>
                    <Button
                      size="sm"
                      className="flex-1 text-xs gap-1.5"
                      onClick={() => {
                        setMonitoringDetailSession({
                          sessionId: session.session_id,
                          studentName: session.student_name,
                          assessmentTitle: session.assessment_title,
                        })
                        setMonitoringDetailOpen(true)
                      }}
                    >
                      <Sparkles className="size-3.5" /> Phân tích AI &amp;
                      Timeline
                    </Button>
                  </div>
                </Card>
              ))
            ) : (
              <Card className="col-span-full p-8 text-center text-muted-foreground space-y-2">
                <Video className="size-8 mx-auto text-muted-foreground/60" />
                <p className="text-sm font-medium">
                  Không có Bài thi Giám sát Đang diễn ra
                </p>
                <p className="text-xs text-muted-foreground">
                  Khi có người học bắt đầu làm bài thi giám sát tính giờ, luồng
                  camera trực tiếp và thông số quan sát sẽ hiển thị theo thời
                  gian thực tại đây.
                </p>
              </Card>
            )}
          </div>

          {/* Historical & Completed Monitoring Sessions + Gemini Intelligence */}
          <div className="space-y-3 pt-2">
            <div>
              <h3 className="text-base font-semibold flex items-center gap-2">
                <Sparkles className="size-4 text-primary" aria-hidden="true" />
                Lịch sử Phiên Giám sát &amp; Phân tích Gemini AI (
                {classMonitoringSessions.length})
              </h3>
              <p className="text-xs text-muted-foreground">
                Tổng hợp tín hiệu MediaPipe theo phiên thi, phân loại quan sát
                khách quan và khuyến nghị hỗ trợ từ Gemini AI.
              </p>
            </div>

            {classMonitoringSessions.length > 0 ? (
              <div className="grid gap-3 md:grid-cols-2">
                {classMonitoringSessions.map((sess) => (
                  <Card
                    key={sess.session_id}
                    className="p-4 space-y-2.5 border-border/80"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-sm text-foreground">
                          {sess.student_name}
                        </div>
                        <div className="text-xs text-muted-foreground">
                          {sess.assessment_title} •{" "}
                          {new Date(sess.started_at).toLocaleString("vi-VN")}
                        </div>
                      </div>
                      <Badge
                        variant={
                          sess.observation_status ===
                          "OBSERVATION_REQUIRES_ATTENTION"
                            ? "outline"
                            : sess.observation_status ===
                                "MONITORING_UNAVAILABLE"
                              ? "destructive"
                              : "secondary"
                        }
                        className="text-[10px]"
                      >
                        {sess.observation_status === "NORMAL_OBSERVATION"
                          ? "Quan sát bình thường"
                          : sess.observation_status ===
                              "OBSERVATION_REQUIRES_ATTENTION"
                            ? "Quan sát cần chú ý"
                            : sess.observation_status ===
                                "MONITORING_UNAVAILABLE"
                              ? "Giám sát không khả dụng"
                              : "Thiếu dữ liệu quan sát"}
                      </Badge>
                    </div>

                    <div className="grid grid-cols-3 gap-2 rounded bg-muted/50 p-2 text-[11px]">
                      <div>
                        <span className="text-muted-foreground">Tín hiệu:</span>{" "}
                        <strong className="font-mono">
                          {sess.total_signals}
                        </strong>
                      </div>
                      <div>
                        <span className="text-muted-foreground">
                          Nhiều mặt:
                        </span>{" "}
                        <strong className="font-mono">
                          {sess.multiple_faces_count}
                        </strong>
                      </div>
                      <div>
                        <span className="text-muted-foreground">Gemini:</span>{" "}
                        <strong className="font-mono">
                          {sess.latest_gemini_status || "Chưa chạy"}
                        </strong>
                      </div>
                    </div>

                    {sess.latest_gemini_summary && (
                      <p className="text-xs text-muted-foreground line-clamp-2">
                        {sess.latest_gemini_summary}
                      </p>
                    )}

                    <Button
                      size="sm"
                      variant="outline"
                      className="w-full h-8 text-xs gap-1.5"
                      onClick={() => {
                        setMonitoringDetailSession({
                          sessionId: sess.session_id,
                          studentName: sess.student_name,
                          assessmentTitle: sess.assessment_title,
                        })
                        setMonitoringDetailOpen(true)
                      }}
                    >
                      <Sparkles className="size-3.5 text-primary" />
                      Mở Chi tiết Timeline &amp; Gemini AI
                    </Button>
                  </Card>
                ))}
              </div>
            ) : (
              <Card className="p-6 text-center text-xs text-muted-foreground">
                Chưa có phiên giám sát nào được ghi nhận cho lớp học này.
              </Card>
            )}
          </div>
        </TabsContent>
      </Tabs>

      {/* ============================================================== */}
      {/* STUDENT DIAGNOSTIC INTELLIGENCE SHEET                          */}
      {/* ============================================================== */}
      <Sheet open={detailSheetOpen} onOpenChange={setDetailSheetOpen}>
        <SheetContent className="w-full sm:max-w-xl overflow-y-auto">
          {selectedStudentDetail && (
            <div className="flex flex-col gap-6 py-4">
              <SheetHeader>
                <SheetTitle className="text-2xl font-bold flex items-center justify-between">
                  {selectedStudentDetail.student_name}
                  <Badge variant="outline">
                    {labelStatus(selectedStudentDetail.current_difficulty_tier)}
                  </Badge>
                </SheetTitle>
                <SheetDescription>
                  {selectedStudentDetail.student_email} • Lớp:{" "}
                  {selectedStudentDetail.class_name}
                </SheetDescription>
              </SheetHeader>

              {/* Progress & Scores */}
              <div className="grid grid-cols-2 gap-4">
                <Card className="p-4">
                  <div className="text-xs text-muted-foreground">
                    Tiến độ Tổng thể
                  </div>
                  <div className="text-xl font-bold mt-1">
                    {selectedStudentDetail.progress_percent}%
                  </div>
                  <div className="text-xs text-muted-foreground mt-1">
                    {selectedStudentDetail.completed_lessons} /{" "}
                    {selectedStudentDetail.total_lessons} bài học
                  </div>
                </Card>

                <Card className="p-4">
                  <div className="text-xs text-muted-foreground">
                    Độ chính xác Đánh giá
                  </div>
                  <div className="text-xl font-bold mt-1">
                    {selectedStudentDetail.accuracy_percent ?? 0}%
                  </div>
                  <div className="text-xs text-muted-foreground mt-1">
                    Nhịp độ: {selectedStudentDetail.adaptive_pacing_state}
                  </div>
                </Card>
              </div>

              {/* Topic Mastery */}
              <div>
                <h3 className="font-semibold text-sm mb-2">
                  Trạng thái Chẩn đoán Chủ đề
                </h3>
                <div className="flex flex-wrap gap-2">
                  {selectedStudentDetail.strong_topics.map((t) => (
                    <Badge
                      key={t}
                      variant="secondary"
                      className="bg-success/12 text-success border-success/25"
                    >
                      Đã thành thạo: {t}
                    </Badge>
                  ))}
                  {selectedStudentDetail.weak_topics.map((t) => (
                    <Badge key={t} variant="destructive">
                      Cần ôn tập: {t}
                    </Badge>
                  ))}
                </div>
              </div>

              {/* Recent Attempts */}
              <div>
                <h3 className="font-semibold text-sm mb-2">
                  Các lượt Kiểm tra Gần đây
                </h3>
                {selectedStudentDetail.attempts.length > 0 ? (
                  <div className="flex flex-col gap-2">
                    {selectedStudentDetail.attempts.slice(0, 5).map((att) => (
                      <div
                        key={att.attempt_id}
                        className="p-3 border rounded text-xs flex justify-between items-center"
                      >
                        <div>
                          <div className="font-medium">
                            {att.assessment_title}
                          </div>
                          <div className="text-muted-foreground">
                            {att.score} / {att.max_score} điểm ({att.percentage}
                            %)
                          </div>
                        </div>
                        <Badge variant={att.passed ? "default" : "destructive"}>
                          {att.passed ? "Đạt" : "Chưa đạt"}
                        </Badge>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Chưa có lượt làm bài nào.
                  </p>
                )}
              </div>

              {/* Observational Telemetry Sessions */}
              <div>
                <h3 className="font-semibold text-sm mb-2">
                  Lịch sử Thông số Giám sát
                </h3>
                {selectedStudentDetail.monitoring_sessions.length > 0 ? (
                  <div className="flex flex-col gap-2">
                    {selectedStudentDetail.monitoring_sessions
                      .slice(0, 3)
                      .map((sess) => (
                        <div
                          key={sess.session_id}
                          className="p-3 border rounded text-xs flex justify-between items-center"
                        >
                          <div>
                            <div>Camera: {sess.camera_state}</div>
                            <div className="text-muted-foreground">
                              Tín hiệu: {sess.total_signals}
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <Badge variant="outline">
                              {sess.anomalies_detected.length} dấu hiệu quan sát
                            </Badge>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-7 text-xs gap-1"
                              onClick={() => {
                                setMonitoringDetailSession({
                                  sessionId: sess.session_id,
                                  studentName:
                                    selectedStudentDetail.student_name,
                                  assessmentTitle:
                                    selectedStudentDetail.class_name,
                                })
                                setMonitoringDetailOpen(true)
                              }}
                            >
                              <Sparkles className="size-3" /> Phân tích
                            </Button>
                          </div>
                        </div>
                      ))}
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    Chưa có phiên giám sát nào.
                  </p>
                )}
              </div>
            </div>
          )}
        </SheetContent>
      </Sheet>

      {/* ============================================================== */}
      {/* AI MONITORING SESSION INTELLIGENCE SHEET                       */}
      {/* ============================================================== */}
      <Sheet open={monitoringDetailOpen} onOpenChange={setMonitoringDetailOpen}>
        <SheetContent className="w-full sm:max-w-2xl overflow-y-auto">
          <SheetHeader className="pb-4">
            <SheetTitle className="flex items-center gap-2">
              <Sparkles className="size-5 text-primary" aria-hidden="true" />
              Chi tiết Giám sát Quan sát &amp; Phân tích Gemini AI
            </SheetTitle>
            <SheetDescription>
              Dữ liệu quan sát chỉ dùng để hỗ trợ đánh giá khách quan, không kết
              luận gian lận tự động.
            </SheetDescription>
          </SheetHeader>
          {monitoringDetailSession && (
            <MonitoringIntelligencePanel
              sessionId={monitoringDetailSession.sessionId}
              studentName={monitoringDetailSession.studentName}
              assessmentTitle={monitoringDetailSession.assessmentTitle}
            />
          )}
        </SheetContent>
      </Sheet>

      {/* ============================================================== */}
      {/* RESOLVE ALERT DIALOG                                           */}
      {/* ============================================================== */}
      <Dialog open={resolveDialogOpen} onOpenChange={setResolveDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Xử lý Cảnh báo</DialogTitle>
            <DialogDescription>
              Ghi lại phương án xử lý hỗ trợ để lưu vết kiểm tra.
            </DialogDescription>
          </DialogHeader>
          <div className="py-4">
            <Label htmlFor="resolveNotes">Ghi chú Xử lý</Label>
            <Input
              id="resolveNotes"
              placeholder="VD: Đã trao đổi trực tiếp chương 3 với người học."
              value={resolveNotes}
              onChange={(e) => setResolveNotes(e.target.value)}
              className="mt-2"
            />
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setResolveDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              onClick={() => {
                if (resolveAlertId) {
                  resolveMutation.mutate({
                    id: resolveAlertId,
                    notes: resolveNotes || "Đã được người quản lý xử lý",
                  })
                }
              }}
              disabled={resolveMutation.isPending}
            >
              Xác nhận Xử lý
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ============================================================== */}
      {/* CREATE INTERVENTION DIALOG                                     */}
      {/* ============================================================== */}
      <Dialog
        open={interventionDialogOpen}
        onOpenChange={setInterventionDialogOpen}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Ghi nhận Can thiệp Hỗ trợ</DialogTitle>
            <DialogDescription>
              Lưu lại hành động hỗ trợ dành cho người học này để theo dõi kết
              quả học tập.
            </DialogDescription>
          </DialogHeader>
          <div className="flex flex-col gap-4 py-4">
            <div>
              <Label>Loại Can thiệp</Label>
              <Select
                value={interventionType}
                onValueChange={setInterventionType}
              >
                <SelectTrigger className="mt-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="CONTACTED_STUDENT">
                    Liên hệ Trực tiếp Người học
                  </SelectItem>
                  <SelectItem value="RECOMMENDED_REMEDIATION">
                    Đề xuất Ôn tập Bổ trợ
                  </SelectItem>
                  <SelectItem value="ADJUSTED_DIFFICULTY">
                    Điều chỉnh Độ khó Học tập
                  </SelectItem>
                  <SelectItem value="REVIEWED_ALERT">
                    Đã xem xét Cảnh báo Giám sát
                  </SelectItem>
                </SelectContent>
              </Select>
            </div>

            <div>
              <Label htmlFor="actionTaken">Hành động đã thực hiện</Label>
              <Input
                id="actionTaken"
                placeholder="VD: Đã gửi tài liệu ôn tập công thức nghiệm."
                value={interventionAction}
                onChange={(e) => setInterventionAction(e.target.value)}
                className="mt-1"
              />
            </div>

            <div>
              <Label htmlFor="notes">Ghi chú Hỗ trợ (Bắt buộc lưu vết)</Label>
              <Input
                id="notes"
                placeholder="Lý do chi tiết và nhận xét quan sát..."
                value={interventionNotes}
                onChange={(e) => setInterventionNotes(e.target.value)}
                className="mt-1"
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setInterventionDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              onClick={() => {
                if (!interventionStudentId) {
                  toast.error("Cần có mã người học")
                  return
                }
                if (!interventionNotes || interventionNotes.length < 3) {
                  toast.error("Vui lòng nhập ghi chú mô tả chi tiết")
                  return
                }
                interventionMutation.mutate({
                  student_id: interventionStudentId,
                  class_id: selectedClassId,
                  alert_id: interventionAlertId,
                  intervention_type: interventionType,
                  notes: interventionNotes,
                  action_taken: interventionAction || null,
                })
              }}
              disabled={interventionMutation.isPending}
            >
              Lưu Can thiệp
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {sharedCourseAndClassDialogs}

      {/* ============================================================== */}
      {/* CREATE QUESTION BANK ITEM DIALOG                               */}
      {/* ============================================================== */}
      <Dialog
        open={newQuestionDialogOpen}
        onOpenChange={setNewQuestionDialogOpen}
      >
        <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Sparkles className="size-5 text-primary" /> Thêm Câu hỏi vào Ngân
              hàng
            </DialogTitle>
            <DialogDescription>
              Biên soạn câu hỏi đánh giá chuẩn hóa với các đáp án trắc nghiệm.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 py-3 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="qText">Nội dung Câu hỏi</Label>
              <Input
                id="qText"
                placeholder="Đạo hàm của sin(x) theo x là gì?"
                value={newQuestionText}
                onChange={(e) => setNewQuestionText(e.target.value)}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Mức độ Khó</Label>
                <Select
                  value={newQuestionDifficulty}
                  onValueChange={setNewQuestionDifficulty}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="EASY">Dễ</SelectItem>
                    <SelectItem value="MEDIUM">Trung bình</SelectItem>
                    <SelectItem value="HARD">Khó</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label>Loại Câu hỏi</Label>
                <Select
                  value={newQuestionType}
                  onValueChange={(val) => {
                    setNewQuestionType(val)
                    if (val !== "MULTIPLE_CHOICE") {
                      setCorrectOpts((prev) => [prev[0] ?? 1])
                    }
                  }}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="SINGLE_CHOICE">
                      Chọn một đáp án
                    </SelectItem>
                    <SelectItem value="MULTIPLE_CHOICE">
                      Chọn nhiều đáp án
                    </SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-2 pt-2 border-t">
              <Label className="font-semibold text-foreground">
                Các phương án Trả lời{" "}
                {newQuestionType === "MULTIPLE_CHOICE" &&
                  "(Có thể chọn nhiều đáp án đúng)"}
              </Label>
              <div className="space-y-2">
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Phương án 1 (VD: cos(x))"
                    value={opt1}
                    onChange={(e) => setOpt1(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpts.includes(1) ? "default" : "outline"}
                    size="sm"
                    onClick={() => toggleCorrectOpt(1)}
                    className="text-xs shrink-0"
                  >
                    {correctOpts.includes(1) ? "Đáp án đúng" : "Đánh dấu đúng"}
                  </Button>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Phương án 2 (VD: -cos(x))"
                    value={opt2}
                    onChange={(e) => setOpt2(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpts.includes(2) ? "default" : "outline"}
                    size="sm"
                    onClick={() => toggleCorrectOpt(2)}
                    className="text-xs shrink-0"
                  >
                    {correctOpts.includes(2) ? "Đáp án đúng" : "Đánh dấu đúng"}
                  </Button>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Phương án 3 (tùy chọn)"
                    value={opt3}
                    onChange={(e) => setOpt3(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpts.includes(3) ? "default" : "outline"}
                    size="sm"
                    onClick={() => toggleCorrectOpt(3)}
                    className="text-xs shrink-0"
                  >
                    {correctOpts.includes(3) ? "Đáp án đúng" : "Đánh dấu đúng"}
                  </Button>
                </div>
                <div className="flex items-center gap-2">
                  <Input
                    placeholder="Phương án 4 (tùy chọn)"
                    value={opt4}
                    onChange={(e) => setOpt4(e.target.value)}
                    className="text-xs"
                  />
                  <Button
                    type="button"
                    variant={correctOpts.includes(4) ? "default" : "outline"}
                    size="sm"
                    onClick={() => toggleCorrectOpt(4)}
                    className="text-xs shrink-0"
                  >
                    {correctOpts.includes(4) ? "Đáp án đúng" : "Đánh dấu đúng"}
                  </Button>
                </div>
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewQuestionDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              onClick={() => {
                if (!newQuestionText.trim() || !opt1.trim() || !opt2.trim()) {
                  toast.error(
                    "Vui lòng nhập nội dung câu hỏi và ít nhất 2 lựa chọn",
                  )
                  return
                }
                createQuestionMutation.mutate()
              }}
              disabled={createQuestionMutation.isPending}
            >
              Lưu Câu hỏi
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ============================================================== */}
      {/* PUBLISH ASSESSMENT DIALOG                                      */}
      {/* ============================================================== */}
      <Dialog
        open={newAssessmentDialogOpen}
        onOpenChange={setNewAssessmentDialogOpen}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <FileCheck2 className="size-5 text-primary" /> Xuất bản Bài kiểm
              tra
            </DialogTitle>
            <DialogDescription>
              Giao bài kiểm tra hoặc kỳ thi cho{" "}
              {selectedClass?.name || "lớp học hiện tại"}.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 py-3 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="assTitle">Tiêu đề Bài kiểm tra</Label>
              <Input
                id="assTitle"
                placeholder="VD: Kiểm tra Tổng hợp Giữa kỳ"
                value={newAssessmentTitle}
                onChange={(e) => setNewAssessmentTitle(e.target.value)}
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1.5">
                <Label>Loại hình</Label>
                <Select
                  value={newAssessmentType}
                  onValueChange={setNewAssessmentType}
                >
                  <SelectTrigger className="h-8 text-xs">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="QUIZ">Bài kiểm tra ngắn</SelectItem>
                    <SelectItem value="ASSIGNMENT">Bài tập</SelectItem>
                    <SelectItem value="EXAM">Bài thi có giám sát</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-1.5">
                <Label htmlFor="assDuration">Thời lượng (phút)</Label>
                <Input
                  id="assDuration"
                  type="number"
                  placeholder="30"
                  value={newAssessmentMinutes}
                  onChange={(e) => setNewAssessmentMinutes(e.target.value)}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="assPassing">Điểm đạt (%)</Label>
              <Input
                id="assPassing"
                type="number"
                placeholder="60"
                value={newAssessmentPassingScore}
                onChange={(e) => setNewAssessmentPassingScore(e.target.value)}
              />
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewAssessmentDialogOpen(false)}
            >
              Hủy
            </Button>
            <Button
              onClick={() => {
                if (!newAssessmentTitle.trim()) {
                  toast.error("Vui lòng nhập tiêu đề bài kiểm tra")
                  return
                }
                createAssessmentMutation.mutate()
              }}
              disabled={createAssessmentMutation.isPending}
            >
              Xuất bản tới Lớp học
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
export default TeacherDashboardPage
