import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  redirect,
  useNavigate,
  useRouterState,
} from "@tanstack/react-router"
import {
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Copy,
  Edit3,
  ExternalLink,
  Eye,
  FileCheck2,
  FileText,
  FileUp,
  GraduationCap,
  Layers,
  Loader2,
  Plus,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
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
  type LessonListResponse,
  type LessonResponse,
  LessonsService,
  type QuestionResponse,
  QuestionsService,
} from "@/client"
import { client } from "@/client/client.gen"
import {
  type TeacherAlertItem,
  TeacherService,
  type TeacherStudentDetailResponse,
} from "@/client/teacherService"
import { MonitoringIntelligencePanel } from "@/components/monitoring/MonitoringIntelligencePanel"
import { LiveExamProctoringTab } from "@/components/Teacher/LiveExamProctoringTab"
import { OnlineClassroomHub } from "@/components/Teacher/OnlineClassroomHub"
import { QuestionImportDialog } from "@/components/Teacher/QuestionImportDialog"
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
import { Skeleton } from "@/components/ui/skeleton"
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
import { useMediaBelow } from "@/hooks/useMobile"
import { getApiErrorMessage, safeCloseWebSocket } from "@/utils"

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
  const { user: currentUser, isUserLoading, isAdmin, isTeacher } = useAuth()
  const canTeach = Boolean(currentUser && (isTeacher || isAdmin))
  const isCompactRoster = useMediaBelow(768)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const routerSearch = useRouterState({
    select: (s) =>
      s.location.search as
        | { tab?: string; view?: string; courseId?: string }
        | undefined,
  })
  const searchTab = routerSearch?.tab
  const searchView = routerSearch?.view
  const searchCourseId = routerSearch?.courseId

  // State
  const [selectedClassId, setSelectedClassId] = useState<string>("")
  const [activeTab, setActiveTab] = useState<string>(() => {
    const valid = [
      "classroom",
      "roster",
      "proctoring",
      "courses",
      "assessments",
    ]
    return searchTab && valid.includes(searchTab) ? searchTab : "classroom"
  })
  const [classroomDialogTrigger, setClassroomDialogTrigger] = useState<{
    mode: "instant" | "schedule" | null
    classId?: string
    nonce: number
  } | null>(null)
  const [detailClassId, setDetailClassId] = useState<string | null>(null)

  useEffect(() => {
    const valid = [
      "classroom",
      "roster",
      "proctoring",
      "courses",
      "assessments",
    ]
    const nextTab =
      searchTab && valid.includes(searchTab) ? searchTab : "classroom"
    setActiveTab(nextTab)
    if (nextTab === "courses") {
      if (
        searchView === "create" ||
        searchView === "detail" ||
        searchView === "edit"
      ) {
        setCourseView(searchView)
        if (
          (searchView === "detail" || searchView === "edit") &&
          searchCourseId
        ) {
          setAuthorCourseId(searchCourseId)
          if (searchView === "edit") {
            setEditingCourseId(searchCourseId)
          }
        }
      } else {
        setCourseView("list")
      }
    }
  }, [searchTab, searchView, searchCourseId])
  const [studentSearch, setStudentSearch] = useState("")
  const [studentPage, setStudentPage] = useState(1)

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
  const [realtimeMonitoringAlerts, setRealtimeMonitoringAlerts] = useState<
    TeacherAlertItem[]
  >([])

  // Course & Class Creation / Management State
  const [courseView, setCourseView] = useState<
    "list" | "create" | "detail" | "edit"
  >(() => {
    if (
      searchTab === "courses" &&
      (searchView === "create" ||
        searchView === "detail" ||
        searchView === "edit")
    ) {
      return searchView
    }
    return "list"
  })
  const [courseSearch, setCourseSearch] = useState("")
  const [courseStatusFilter, setCourseStatusFilter] = useState<
    "ALL" | "PUBLISHED" | "DRAFT"
  >("ALL")
  const [coursePage, setCoursePage] = useState(1)
  const coursePageSize = 6
  const [createdCourseForActions, setCreatedCourseForActions] =
    useState<CourseResponse | null>(null)
  const [newCourseTitle, setNewCourseTitle] = useState("")
  const [newCourseDesc, setNewCourseDesc] = useState("")
  const [newCoursePublish, setNewCoursePublish] = useState(true)
  const [editingCourseId, setEditingCourseId] = useState(() =>
    searchTab === "courses" && searchView === "edit" && searchCourseId
      ? searchCourseId
      : "",
  )
  const [editCourseTitle, setEditCourseTitle] = useState("")
  const [editCourseDesc, setEditCourseDesc] = useState("")
  const [editCourseStatus, setEditCourseStatus] = useState<
    "PUBLISHED" | "DRAFT"
  >("DRAFT")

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
  const [authorCourseId, setAuthorCourseId] = useState(() =>
    searchTab === "courses" &&
    (searchView === "detail" || searchView === "edit") &&
    searchCourseId
      ? searchCourseId
      : "",
  )
  const [selectedAuthorLessonId, setSelectedAuthorLessonId] = useState("")
  const [newLessonTitle, setNewLessonTitle] = useState("")
  const [newLessonDesc, setNewLessonDesc] = useState("")
  const [newVideoTitle, setNewVideoTitle] = useState("")
  const [newVideoPath, setNewVideoPath] = useState("")
  const [uploadDocTitle, setUploadDocTitle] = useState("")
  const [uploadDocFile, setUploadDocFile] = useState<File | null>(null)
  const uploadDocInputRef = useRef<HTMLInputElement | null>(null)

  // Assessment Question Attachment State (Phase 05)
  const [managingAssessmentId, setManagingAssessmentId] = useState("")
  const [questionBankCourseId, setQuestionBankCourseId] = useState("")
  const [importQuestionsDialogOpen, setImportQuestionsDialogOpen] =
    useState(false)
  const [deletingCourse, setDeletingCourse] = useState<CourseResponse | null>(
    null,
  )

  // Assessment Creation State
  const [newAssessmentDialogOpen, setNewAssessmentDialogOpen] = useState(false)
  const [newAssessmentTitle, setNewAssessmentTitle] = useState("")
  const [newAssessmentType, setNewAssessmentType] = useState("QUIZ")
  const [newAssessmentMinutes, setNewAssessmentMinutes] = useState("30")
  const [newAssessmentPassingScore, setNewAssessmentPassingScore] =
    useState("60")
  const [newAssessmentRequireCamera, setNewAssessmentRequireCamera] =
    useState(false)
  const [newAssessmentPreventTabSwitch, setNewAssessmentPreventTabSwitch] =
    useState(false)
  const [newAssessmentMaxViolations, setNewAssessmentMaxViolations] =
    useState("3")

  // 1. Fetch Teacher Classes
  const {
    data: classesRaw,
    isLoading: isClassesLoading,
    isError: isClassesError,
    refetch: refetchClasses,
  } = useQuery({
    queryKey: ["teacherClasses"],
    queryFn: TeacherService.getClasses,
    enabled: canTeach,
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

  // Real-time WebSocket subscription for automatic anomaly analysis & alerts
  useEffect(() => {
    if (!selectedClassId || !canTeach || typeof WebSocket === "undefined") {
      return
    }
    const token = localStorage.getItem("access_token")
    if (!token) return

    let ws: WebSocket | null = null
    let disposed = false
    try {
      ws = new WebSocket(TeacherService.getWebSocketUrl(selectedClassId))
      ws.onmessage = (evt) => {
        if (disposed) return
        try {
          const payload = JSON.parse(evt.data) as {
            event?: string
            session_id?: string | null
            alert?: TeacherAlertItem
          }
          if (
            (payload.event === "monitoring_alert" ||
              payload.event === "exam_violation" ||
              payload.event === "exam_auto_submitted") &&
            payload.alert
          ) {
            const incoming = payload.alert
            setRealtimeMonitoringAlerts((prev) => {
              const filtered = prev.filter((a) => a.id !== incoming.id)
              return [incoming, ...filtered].slice(0, 10)
            })
            if (payload.event === "exam_auto_submitted") {
              toast.error(incoming.title, {
                description: incoming.message,
              })
            } else if (incoming.status === "ACTIVE") {
              toast.warning(incoming.title, {
                description: incoming.message,
              })
            }
            void queryClient.invalidateQueries({
              queryKey: ["teacherStudents", selectedClassId],
            })
            void queryClient.invalidateQueries({
              queryKey: ["teacherLiveMonitoring", selectedClassId],
            })
            void queryClient.invalidateQueries({
              queryKey: ["teacherClassMonitoringSessions", selectedClassId],
            })
            void queryClient.invalidateQueries({
              queryKey: ["teacherProctoringAlerts", selectedClassId],
            })
          } else if (payload.event === "alert_resolved" && payload.alert) {
            const resolvedId = payload.alert.id
            setRealtimeMonitoringAlerts((prev) =>
              prev.filter((a) => a.id !== resolvedId),
            )
            void queryClient.invalidateQueries({
              queryKey: ["teacherStudents", selectedClassId],
            })
            void queryClient.invalidateQueries({
              queryKey: ["teacherLiveMonitoring", selectedClassId],
            })
            void queryClient.invalidateQueries({
              queryKey: ["teacherProctoringAlerts", selectedClassId],
            })
          } else if (payload.event === "alert_acknowledged" && payload.alert) {
            const ackAlert = payload.alert
            setRealtimeMonitoringAlerts((prev) =>
              prev.map((a) =>
                a.id === ackAlert.id ? { ...a, status: ackAlert.status } : a,
              ),
            )
          }
        } catch {
          // Ignore malformed WS frames
        }
      }
    } catch {
      // Fallback silently when WS endpoint is unreachable in mocked environments
    }

    return () => {
      disposed = true
      safeCloseWebSocket(ws)
    }
  }, [selectedClassId, canTeach, queryClient])

  // 2. Fetch Student Roster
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

  // Selected class & course helpers
  const selectedClass = classList.find((c) => c.id === selectedClassId)
  const currentCourseId = selectedClass?.course_id || ""

  // 8. Fetch Teacher Courses (mine_only for USER; all courses for ADMIN, fetching all pages)
  const {
    data: teacherCoursesData,
    isLoading: isCoursesLoading,
    isError: isCoursesError,
    refetch: refetchCourses,
  } = useQuery({
    queryKey: ["teacherCoursesList", currentUser?.id, isAdmin],
    queryFn: async () => {
      const map = new Map<string, CourseResponse>()
      let pageIdx = 1
      let totalPages = 1
      do {
        const res = await client.instance.get<{
          items?: CourseResponse[]
          pagination?: { pages?: number }
        }>("/api/v1/courses", {
          params: isAdmin
            ? { page: pageIdx, page_size: 100 }
            : { page: pageIdx, page_size: 100, mine_only: true },
        })
        for (const c of res.data?.items || []) {
          map.set(c.id, c)
        }
        totalPages = res.data?.pagination?.pages ?? 1
        pageIdx += 1
      } while (pageIdx <= totalPages && pageIdx <= 10)
      return { items: Array.from(map.values()) }
    },
    enabled: canTeach && !!currentUser?.id,
  })

  const availableCourses = teacherCoursesData?.items || []
  const manageableCourses = availableCourses.filter(
    (c) => isAdmin || c.creator_id === currentUser?.id,
  )
  const editingCourse =
    manageableCourses.find((c) => c.id === editingCourseId) ?? null
  const activeQuestionCourseId =
    questionBankCourseId || currentCourseId || manageableCourses[0]?.id || ""
  const activeQuestionCourse =
    manageableCourses.find((c) => c.id === activeQuestionCourseId) ??
    availableCourses.find((c) => c.id === activeQuestionCourseId) ??
    null

  useEffect(() => {
    if (courseView === "edit" && editingCourse) {
      setEditCourseTitle((prev) => prev || editingCourse.title)
      setEditCourseDesc((prev) => prev || editingCourse.description || "")
      setEditCourseStatus(
        editingCourse.status === "PUBLISHED" ? "PUBLISHED" : "DRAFT",
      )
    }
  }, [courseView, editingCourse])

  // 9. Fetch Question Bank for Selected Subject/Course
  const { data: questionsData, refetch: refetchQuestions } = useQuery({
    queryKey: ["teacherCourseQuestions", activeQuestionCourseId],
    queryFn: async () => {
      if (!activeQuestionCourseId) return null
      const res =
        await QuestionsService.listCourseQuestionsApiV1QuestionsCourseCourseIdGet(
          {
            path: { course_id: activeQuestionCourseId },
            query: { page: 1, page_size: 100 },
          },
        )
      return res.data
    },
    enabled: !!activeQuestionCourseId && activeTab === "assessments",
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

  useEffect(() => {
    if (!authorLessonsData) return
    const items = authorLessonsData.items || []
    if (items.length === 0) {
      if (selectedAuthorLessonId) {
        setSelectedAuthorLessonId("")
      }
      return
    }
    if (
      !selectedAuthorLessonId ||
      !items.some((l) => l.id === selectedAuthorLessonId)
    ) {
      const sorted = [...items].sort((a, b) => a.position - b.position)
      setSelectedAuthorLessonId(sorted[0].id)
    }
  }, [authorLessonsData, selectedAuthorLessonId])

  const effectiveAuthorLessonId = (authorLessonsData?.items || []).some(
    (l) => l.id === selectedAuthorLessonId,
  )
    ? selectedAuthorLessonId
    : ""

  // 12. Fetch Selected Lesson Details (Videos & Documents)
  const { data: authorLessonDetail, refetch: refetchAuthorLessonDetail } =
    useQuery({
      queryKey: ["teacherAuthorLessonDetail", effectiveAuthorLessonId],
      queryFn: async () => {
        if (!effectiveAuthorLessonId) return null
        const res = await LessonsService.getLessonApiV1LessonsLessonIdGet({
          path: { lesson_id: effectiveAuthorLessonId },
        })
        return res.data
      },
      enabled: !!effectiveAuthorLessonId && activeTab === "courses",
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

  const selectWorkspaceTab = (nextTab: string) => {
    setActiveTab(nextTab)
    if (nextTab !== "courses") {
      setCreatedCourseForActions(null)
      if (courseView !== "list") {
        setCourseView("list")
      }
      void navigate({
        to: "/teacher",
        search: (nextTab === "classroom" ? {} : { tab: nextTab }) as never,
        replace: true,
      })
      return
    }
    if (createdCourseForActions) {
      setCreatedCourseForActions(null)
      setCourseView("list")
    }
    void navigate({
      to: "/teacher",
      search: { tab: "courses" } as never,
      replace: true,
    })
  }

  const openCourseListView = () => {
    setCreatedCourseForActions(null)
    setCourseView("list")
    setActiveTab("courses")
    void navigate({
      to: "/teacher",
      search: { tab: "courses" } as never,
      replace: true,
    })
  }

  const openCreateCourseView = () => {
    setCreatedCourseForActions(null)
    setNewCourseTitle("")
    setNewCourseDesc("")
    setNewCoursePublish(true)
    setActiveTab("courses")
    setCourseView("create")
    void navigate({
      to: "/teacher",
      search: { tab: "courses", view: "create" } as never,
      replace: true,
    })
  }

  const openCourseDetailView = (courseId: string) => {
    setCreatedCourseForActions(null)
    setAuthorCourseId(courseId)
    setSelectedAuthorLessonId("")
    setActiveTab("courses")
    setCourseView("detail")
    void navigate({
      to: "/teacher",
      search: { tab: "courses", view: "detail", courseId } as never,
      replace: true,
    })
  }

  const openEditCourseView = (course: CourseResponse) => {
    setCreatedCourseForActions(null)
    setEditingCourseId(course.id)
    setEditCourseTitle(course.title)
    setEditCourseDesc(course.description || "")
    setEditCourseStatus(course.status === "PUBLISHED" ? "PUBLISHED" : "DRAFT")
    setAuthorCourseId(course.id)
    setActiveTab("courses")
    setCourseView("edit")
    void navigate({
      to: "/teacher",
      search: { tab: "courses", view: "edit", courseId: course.id } as never,
      replace: true,
    })
  }

  // Mutations for Course, Class, Question, and Assessment Creation
  const createCourseMutation = useMutation({
    mutationFn: async () => {
      const res = await CoursesService.createCourseApiV1CoursesPost({
        body: {
          title: newCourseTitle.trim(),
          description: newCourseDesc.trim() || null,
        },
      })
      let finalCourse = res.data
      if (newCoursePublish && finalCourse?.id) {
        const patchRes =
          await CoursesService.updateCourseApiV1CoursesCourseIdPatch({
            path: { course_id: finalCourse.id },
            body: { status: "PUBLISHED" },
          })
        finalCourse = patchRes.data ?? { ...finalCourse, status: "PUBLISHED" }
      }
      return finalCourse
    },
    onSuccess: (created) => {
      toast.success(
        created?.status === "PUBLISHED"
          ? `Đã tạo và xuất bản khóa học "${created.title}"`
          : `Đã tạo bản nháp khóa học "${created?.title || newCourseTitle}"`,
      )
      setNewCourseTitle("")
      setNewCourseDesc("")
      setNewCoursePublish(true)
      if (created?.id) {
        setNewClassCourseId(created.id)
        setCreatedCourseForActions(created)
        queryClient.setQueryData<{ items: CourseResponse[] }>(
          ["teacherCoursesList", currentUser?.id, isAdmin],
          (prev) => {
            const existing = prev?.items ?? []
            return {
              items: [
                created,
                ...existing.filter((item) => item.id !== created.id),
              ],
            }
          },
        )
      }
      void refetchCourses()
      void queryClient.invalidateQueries({ queryKey: ["courseCatalog"] })
    },
    onError: () => {
      toast.error("Không thể tạo khóa học")
    },
  })

  const updateCourseMetadataMutation = useMutation({
    mutationFn: async () => {
      if (!editingCourseId) throw new Error("Thiếu thông tin khóa học")
      const res = await CoursesService.updateCourseApiV1CoursesCourseIdPatch({
        path: { course_id: editingCourseId },
        body: {
          title: editCourseTitle.trim(),
          description: editCourseDesc.trim() || null,
          status: editCourseStatus,
        },
      })
      return res.data
    },
    onSuccess: (updated) => {
      toast.success(`Đã cập nhật khóa học "${updated.title}"`)
      queryClient.setQueryData<{ items: CourseResponse[] }>(
        ["teacherCoursesList", currentUser?.id, isAdmin],
        (prev) => {
          const existing = prev?.items ?? []
          return {
            items: existing.map((item) =>
              item.id === updated.id ? updated : item,
            ),
          }
        },
      )
      void refetchCourses()
      void queryClient.invalidateQueries({ queryKey: ["courseCatalog"] })
      openCourseDetailView(updated.id)
    },
    onError: () => {
      toast.error("Không thể cập nhật thông tin khóa học")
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
      queryClient.setQueryData<{ items: CourseResponse[] }>(
        ["teacherCoursesList", currentUser?.id, isAdmin],
        (prev) => {
          const existing = prev?.items ?? []
          return {
            items: existing.map((item) =>
              item.id === updated.id ? updated : item,
            ),
          }
        },
      )
      void refetchCourses()
      void queryClient.invalidateQueries({ queryKey: ["courseCatalog"] })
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
      setActiveTab("classroom")
      setDetailClassId(created.id)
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
    onError: (err: unknown) => {
      toast.error(
        getApiErrorMessage(err, "Không thể cập nhật trạng thái lớp học"),
      )
    },
  })

  const deleteClassMutation = useMutation({
    mutationFn: async (classId: string) => {
      await ClassesService.deleteClassApiV1ClassesClassIdDelete({
        path: { class_id: classId },
      })
      return classId
    },
    onSuccess: (deletedClassId) => {
      toast.success("Đã xóa lớp học")
      if (detailClassId === deletedClassId) {
        setDetailClassId(null)
      }
      if (selectedClassId === deletedClassId) {
        setSelectedClassId("")
      }
      void refetchClasses()
      void queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      void queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      void queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể xóa lớp học"))
    },
  })

  const deleteCourseMutation = useMutation({
    mutationFn: async (courseId: string) => {
      await CoursesService.deleteCourseApiV1CoursesCourseIdDelete({
        path: { course_id: courseId },
      })
      return courseId
    },
    onSuccess: (deletedCourseId) => {
      toast.success("Đã xóa khóa học")
      setDeletingCourse(null)
      if (authorCourseId === deletedCourseId) {
        setAuthorCourseId("")
      }
      if (editingCourseId === deletedCourseId) {
        setEditingCourseId("")
      }
      if (questionBankCourseId === deletedCourseId) {
        setQuestionBankCourseId("")
      }
      if (createdCourseForActions?.id === deletedCourseId) {
        setCreatedCourseForActions(null)
      }
      if (courseView !== "list") {
        openCourseListView()
      }
      void refetchCourses()
      void refetchClasses()
      void queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      void queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      void queryClient.invalidateQueries({ queryKey: ["adminCoursesList"] })
      void queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
      void queryClient.invalidateQueries({ queryKey: ["courseCatalog"] })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể xóa khóa học"))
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
      if (!activeQuestionCourseId) throw new Error("Chưa chọn khóa/môn học")
      return await QuestionsService.createQuestionApiV1QuestionsPost({
        body: {
          course_id: activeQuestionCourseId,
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

  const registerCreatedAuthorLesson = (createdLesson: LessonResponse) => {
    queryClient.setQueryData<LessonListResponse | null>(
      ["teacherAuthorLessons", authorCourseId],
      (prev) => {
        const existing = prev?.items ?? []
        if (existing.some((item) => item.id === createdLesson.id)) {
          return prev
        }
        const items = [...existing, createdLesson]
        return {
          items,
          pagination: prev?.pagination
            ? { ...prev.pagination, total: items.length }
            : { total: items.length, page: 1, page_size: 20, pages: 1 },
        }
      },
    )
    setSelectedAuthorLessonId(createdLesson.id)
  }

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
      const createdLesson = res.data
      let videoAttached = false
      let documentAttached = false
      if (createdLesson?.id && uploadDocFile) {
        const docTitle = uploadDocTitle.trim() || uploadDocFile.name
        await LessonsService.uploadDocumentApiV1LessonsLessonIdDocumentsUploadPost(
          {
            path: { lesson_id: createdLesson.id },
            body: {
              file: uploadDocFile,
              title: docTitle,
            },
          },
        )
        documentAttached = true
      }
      if (createdLesson?.id && newVideoPath.trim()) {
        await LessonsService.createVideoApiV1LessonsLessonIdVideosPost({
          path: { lesson_id: createdLesson.id },
          body: {
            title: newVideoTitle.trim() || createdLesson.title,
            storage_path: newVideoPath.trim(),
          },
        })
        videoAttached = true
      }
      return { lesson: createdLesson, videoAttached, documentAttached }
    },
    onSuccess: ({ lesson: created, videoAttached, documentAttached }) => {
      const attachedParts: string[] = []
      if (documentAttached) attachedParts.push("tài liệu")
      if (videoAttached) attachedParts.push("video")
      const suffix =
        attachedParts.length > 0 ? ` kèm ${attachedParts.join(" và ")}` : ""
      toast.success(
        `Đã tạo bài học "${created?.title || newLessonTitle}"${suffix}`,
      )
      setNewLessonTitle("")
      setNewLessonDesc("")
      if (documentAttached) {
        setUploadDocTitle("")
        setUploadDocFile(null)
        if (uploadDocInputRef.current) {
          uploadDocInputRef.current.value = ""
        }
      }
      if (videoAttached) {
        setNewVideoTitle("")
        setNewVideoPath("")
      }
      if (created?.id) registerCreatedAuthorLesson(created)
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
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
      queryClient.setQueryData<LessonListResponse | null>(
        ["teacherAuthorLessons", authorCourseId],
        (prev) => {
          if (!prev) return prev
          const items = (prev.items ?? []).filter(
            (item) => item.id !== deletedId,
          )
          return {
            ...prev,
            items,
            pagination: prev.pagination
              ? { ...prev.pagination, total: items.length }
              : prev.pagination,
          }
        },
      )
      queryClient.removeQueries({
        queryKey: ["teacherAuthorLessonDetail", deletedId],
      })
      if (selectedAuthorLessonId === deletedId) {
        setSelectedAuthorLessonId("")
      }
      void refetchAuthorLessons()
    },
    onError: () => toast.error("Không thể xóa bài học"),
  })

  const attachVideoMutation = useMutation({
    mutationFn: async () => {
      if (!newVideoTitle.trim() || !newVideoPath.trim()) {
        throw new Error("Vui lòng nhập đầy đủ tên và đường dẫn video")
      }
      let targetLessonId =
        effectiveAuthorLessonId || authorLessonsData?.items?.[0]?.id || ""
      if (!targetLessonId) {
        if (!authorCourseId) {
          throw new Error("Chưa chọn khóa học để đính kèm video")
        }
        const autoLessonTitle =
          newLessonTitle.trim() || newVideoTitle.trim() || "Bài học 1"
        const createdLessonRes =
          await CoursesService.createLessonApiV1CoursesCourseIdLessonsPost({
            path: { course_id: authorCourseId },
            body: {
              title: autoLessonTitle,
              description: newLessonDesc.trim() || null,
            },
          })
        targetLessonId = createdLessonRes.data.id
        registerCreatedAuthorLesson(createdLessonRes.data)
        setNewLessonTitle("")
        setNewLessonDesc("")
        void refetchAuthorLessons()
      }
      const res =
        await LessonsService.createVideoApiV1LessonsLessonIdVideosPost({
          path: { lesson_id: targetLessonId },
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
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
    },
    onError: () => toast.error("Không thể đính kèm video"),
  })

  const uploadDocumentMutation = useMutation({
    mutationFn: async (fileOverride?: File) => {
      const targetFile = fileOverride ?? uploadDocFile
      if (!targetFile) {
        throw new Error("Vui lòng chọn tệp tài liệu để tải lên")
      }
      const draftedTitle = newLessonTitle.trim()
      const existingLessons = authorLessonsData?.items || []
      const matchingDraftLesson = draftedTitle
        ? existingLessons.find(
            (l) => l.title.trim().toLowerCase() === draftedTitle.toLowerCase(),
          )
        : undefined
      let targetLessonId = draftedTitle
        ? matchingDraftLesson?.id || ""
        : effectiveAuthorLessonId || existingLessons[0]?.id || ""
      let createdLesson: LessonResponse | null = null
      let videoAttached = false
      if (!targetLessonId) {
        if (!authorCourseId) {
          throw new Error("Chưa chọn khóa học để tải lên tài liệu")
        }
        const baseFileName =
          targetFile.name.replace(/\.[^/.]+$/, "").trim() || "Bài học 1"
        const autoLessonTitle =
          draftedTitle || uploadDocTitle.trim() || baseFileName
        const createdLessonRes =
          await CoursesService.createLessonApiV1CoursesCourseIdLessonsPost({
            path: { course_id: authorCourseId },
            body: {
              title: autoLessonTitle,
              description: newLessonDesc.trim() || null,
            },
          })
        createdLesson = createdLessonRes.data
        targetLessonId = createdLesson.id
        if (newVideoPath.trim()) {
          await LessonsService.createVideoApiV1LessonsLessonIdVideosPost({
            path: { lesson_id: targetLessonId },
            body: {
              title: newVideoTitle.trim() || createdLesson.title,
              storage_path: newVideoPath.trim(),
            },
          })
          videoAttached = true
        }
      }
      const title = uploadDocTitle.trim() || targetFile.name
      const res =
        await LessonsService.uploadDocumentApiV1LessonsLessonIdDocumentsUploadPost(
          {
            path: { lesson_id: targetLessonId },
            body: {
              file: targetFile,
              title,
            },
          },
        )
      return {
        document: res.data,
        createdLesson,
        selectedLessonId: targetLessonId,
        videoAttached,
      }
    },
    onSuccess: ({ createdLesson, selectedLessonId, videoAttached }) => {
      toast.success(
        createdLesson
          ? `Đã tạo bài học "${createdLesson.title}" kèm tài liệu`
          : "Đã tải lên tài liệu cho bài học",
      )
      setUploadDocTitle("")
      setUploadDocFile(null)
      if (uploadDocInputRef.current) {
        uploadDocInputRef.current.value = ""
      }
      if (createdLesson) {
        setNewLessonTitle("")
        setNewLessonDesc("")
        if (videoAttached) {
          setNewVideoTitle("")
          setNewVideoPath("")
        }
        registerCreatedAuthorLesson(createdLesson)
      } else if (selectedLessonId) {
        setSelectedAuthorLessonId(selectedLessonId)
      }
      void refetchAuthorLessons()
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
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
    },
    onError: () => {
      toast.error("Không thể xóa tài liệu")
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
    },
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
          require_camera: newAssessmentRequireCamera,
          prevent_tab_switch: newAssessmentPreventTabSwitch,
          max_violations: Math.max(
            1,
            Math.min(10, Number(newAssessmentMaxViolations) || 3),
          ),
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

  if (!currentUser || !canTeach) {
    return (
      <div
        data-testid="teacher-access-denied"
        className="flex flex-col items-center justify-center min-h-[400px] gap-4 text-center px-4"
      >
        <GraduationCap className="h-12 w-12 text-muted-foreground" />
        <h1 className="text-2xl font-bold">Truy cập bị từ chối</h1>
        <p className="text-muted-foreground max-w-md text-sm">
          Không gian Giảng dạy chỉ dành cho tài khoản Giảng viên hoặc Quản trị
          viên hệ thống.
        </p>
        <Button asChild size="sm">
          <Link to="/user/dashboard">Về không gian Học tập</Link>
        </Button>
      </div>
    )
  }

  if (isClassesLoading || (classList.length === 0 && isCoursesLoading)) {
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
      {/* CREATE CLASS DIALOG                                            */}
      {/* ============================================================== */}
      <Dialog open={newClassDialogOpen} onOpenChange={setNewClassDialogOpen}>
        <DialogContent className="sm:max-w-md" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <GraduationCap className="size-5 text-primary" /> Tạo Lớp học mới
            </DialogTitle>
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
                    openCreateCourseView()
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
                        Mở ghi danh ngay
                      </SelectItem>
                      <SelectItem value="DRAFT">Lưu bản nháp</SelectItem>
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

  const filteredCourses = manageableCourses.filter((c) => {
    const matchesStatus =
      courseStatusFilter === "ALL" || c.status === courseStatusFilter
    const q = courseSearch.trim().toLowerCase()
    const matchesSearch =
      !q ||
      c.title.toLowerCase().includes(q) ||
      (c.description || "").toLowerCase().includes(q)
    return matchesStatus && matchesSearch
  })
  const courseTotalPages = Math.max(
    1,
    Math.ceil(filteredCourses.length / coursePageSize),
  )
  const safeCoursePage = Math.min(coursePage, courseTotalPages)
  const pagedCourses = filteredCourses.slice(
    (safeCoursePage - 1) * coursePageSize,
    safeCoursePage * coursePageSize,
  )
  const selectedAuthorCourse =
    manageableCourses.find((c) => c.id === authorCourseId) ??
    availableCourses.find((c) => c.id === authorCourseId) ??
    null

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
      {/* A. Header — Classroom-first, Minimal 2-Action Layout */}
      <header className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="space-y-1">
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-foreground">
            Lớp học của tôi
          </h1>
        </div>

        {(classList.length > 0 ||
          manageableCourses.length > 0 ||
          activeTab !== "classroom") && (
          <div className="flex flex-wrap items-center gap-2">
            {classList.length > 0 && (
              <Button
                size="sm"
                className="gap-1.5 h-9"
                onClick={() => {
                  setActiveTab("classroom")
                  setClassroomDialogTrigger((prev) => ({
                    mode: "instant",
                    classId: selectedClassId || undefined,
                    nonce: (prev?.nonce ?? 0) + 1,
                  }))
                }}
              >
                <Video className="size-4" aria-hidden="true" />
                Tạo phòng học
              </Button>
            )}

            <Button
              size="sm"
              variant={classList.length > 0 ? "outline" : "default"}
              className={`gap-1.5 h-9 ${classList.length > 0 ? "bg-surface" : ""}`}
              onClick={() => {
                void refetchCourses()
                if (!newClassCourseId && manageableCourses.length > 0) {
                  setNewClassCourseId(manageableCourses[0].id)
                }
                setNewClassDialogOpen(true)
              }}
            >
              <Plus className="size-4" aria-hidden="true" />
              Tạo lớp học
            </Button>
          </div>
        )}
      </header>

      {/* Real-time Automatic Anomaly Analysis & Alert Strip */}
      {realtimeMonitoringAlerts.length > 0 && (
        <Card
          data-testid="teacher-realtime-anomaly-strip"
          className="border-warning/50 bg-warning/10 p-3.5 space-y-2.5"
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
              <AlertTriangle
                className="size-4 text-warning shrink-0"
                aria-hidden="true"
              />
              <span>
                Phát hiện &amp; Báo cáo Bất thường Thời gian thực (
                {realtimeMonitoringAlerts.length})
              </span>
            </div>
            <Button
              size="sm"
              variant="ghost"
              className="h-6 px-2 text-xs"
              onClick={() => setRealtimeMonitoringAlerts([])}
            >
              Ẩn thông báo
            </Button>
          </div>
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {realtimeMonitoringAlerts.map((alert) => {
              const monSessId =
                alert.signal_data?.monitoring_session_id ||
                alert.signal_data?.session_id
              return (
                <div
                  key={alert.id}
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-lg border border-border/80 bg-surface px-3 py-2 text-xs"
                >
                  <div className="space-y-0.5 min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge
                        variant={
                          alert.severity === "HIGH" ? "destructive" : "outline"
                        }
                        className="text-[10px]"
                      >
                        {labelStatus(alert.severity)}
                      </Badge>
                      <span className="font-semibold text-foreground">
                        {alert.title}
                      </span>
                    </div>
                    <p className="text-muted-foreground">{alert.message}</p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {monSessId && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-xs gap-1"
                        onClick={() => {
                          setMonitoringDetailSession({
                            sessionId: String(monSessId),
                            studentName:
                              alert.student_name ||
                              alert.signal_data?.student_name ||
                              "Học viên",
                            assessmentTitle:
                              alert.signal_data?.assessment_title ||
                              selectedClass?.name ||
                              "Phiên quan sát",
                          })
                          setMonitoringDetailOpen(true)
                        }}
                      >
                        <Sparkles className="size-3" /> Xem báo cáo
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 px-2 text-xs"
                      onClick={() =>
                        setRealtimeMonitoringAlerts((prev) =>
                          prev.filter((a) => a.id !== alert.id),
                        )
                      }
                    >
                      Đóng
                    </Button>
                  </div>
                </div>
              )
            })}
          </div>
        </Card>
      )}

      {/* Main Navigation Tabs */}
      <Tabs
        value={activeTab}
        onValueChange={selectWorkspaceTab}
        className="w-full min-w-0"
      >
        <TabsList variant="underline">
          <TabsTrigger value="classroom">
            <Video aria-hidden="true" /> Phòng học &amp; Lớp học
          </TabsTrigger>
          <TabsTrigger value="roster">
            <Users aria-hidden="true" /> Danh sách học viên
          </TabsTrigger>
          <TabsTrigger value="proctoring">
            <ShieldAlert aria-hidden="true" /> Giám sát thi
          </TabsTrigger>
          <TabsTrigger value="courses">
            <BookOpen aria-hidden="true" /> Khóa học &amp; Nội dung
          </TabsTrigger>
          <TabsTrigger value="assessments">
            <ClipboardList aria-hidden="true" /> Ngân hàng Câu hỏi
          </TabsTrigger>
        </TabsList>

        {/* Contextual class toolbar for class-scoped Roster, Proctoring & Assessments tabs */}
        {(activeTab === "roster" ||
          activeTab === "proctoring" ||
          activeTab === "assessments") && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/80 bg-surface px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-muted-foreground">
                Lớp đang xem:
              </span>
              <div className="w-full sm:w-[240px]">
                <Select
                  value={selectedClassId}
                  onValueChange={(val) => {
                    setSelectedClassId(val)
                    setStudentPage(1)
                  }}
                >
                  <SelectTrigger className="h-8 bg-surface text-xs">
                    <SelectValue placeholder="Chọn Lớp học" />
                  </SelectTrigger>
                  <SelectContent>
                    {classList.map((cls) => (
                      <SelectItem key={cls.id} value={cls.id}>
                        {cls.name} ({cls.student_count} học viên)
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              {selectedClass && (
                <Button
                  variant="outline"
                  size="sm"
                  className="gap-1.5 text-xs h-8 bg-surface"
                  onClick={() => {
                    navigator.clipboard?.writeText(selectedClass.id)
                    toast.success("Đã sao chép mã lớp học để chia sẻ")
                  }}
                >
                  <Copy className="size-3" aria-hidden="true" />
                  Mã lớp
                </Button>
              )}
              {selectedClass?.status === "DRAFT" && (
                <Button
                  size="sm"
                  variant="secondary"
                  className="text-xs h-8"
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
            </div>
          </div>
        )}

        {/* ============================================================== */}
        {/* TAB 0 (PRIMARY): ONLINE CLASSROOM & MY CLASSES                 */}
        {/* ============================================================== */}
        <TabsContent value="classroom" className="mt-6">
          {classList.length === 0 && manageableCourses.length === 0 ? (
            <div
              data-testid="teacher-empty-classes"
              className="p-8 border rounded-lg text-center flex flex-col items-center justify-center gap-3 my-4 bg-surface"
            >
              <GraduationCap className="h-10 w-10 text-muted-foreground" />
              <h2 className="text-xl font-semibold">
                Chưa có Lớp học được phân công
              </h2>
              <p className="text-sm text-muted-foreground max-w-md">
                Hiện bạn chưa được phân công lớp học nào đang hoạt động. Bạn có
                thể tạo khóa học và mở lớp học mới ngay tại đây để bắt đầu quản
                lý.
              </p>
              <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
                <Button
                  size="sm"
                  className="gap-1.5"
                  onClick={() => {
                    void refetchCourses()
                    setNewClassDialogOpen(true)
                  }}
                >
                  <Plus className="size-4" /> Tạo Lớp học mới
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  className="gap-1.5"
                  onClick={openCreateCourseView}
                >
                  <BookOpen className="size-4" /> Tạo Khóa học mới
                </Button>
              </div>
            </div>
          ) : (
            <OnlineClassroomHub
              classList={classList}
              courses={manageableCourses}
              selectedClassId={selectedClassId}
              detailClassId={detailClassId}
              onChangeDetailClassId={setDetailClassId}
              onSelectClass={(id) => {
                setSelectedClassId(id)
                setStudentPage(1)
              }}
              onManageClass={(id, targetTab) => {
                setSelectedClassId(id)
                setStudentPage(1)
                if (targetTab === "courses") {
                  const targetCls = classList.find((c) => c.id === id)
                  if (targetCls?.course_id) {
                    openCourseDetailView(targetCls.course_id)
                  } else {
                    openCourseListView()
                  }
                  return
                }
                selectWorkspaceTab(targetTab)
              }}
              onCreateClassForCourse={(courseId) => {
                setNewClassCourseId(courseId)
                setNewClassDialogOpen(true)
              }}
              onOpenCourseDetail={(courseId) => {
                openCourseDetailView(courseId)
              }}
              onToggleClassPublish={(params) =>
                toggleClassPublishMutation.mutate(params)
              }
              isTogglingClassPublish={toggleClassPublishMutation.isPending}
              onDeleteClass={async (id) => {
                await deleteClassMutation.mutateAsync(id)
              }}
              isDeletingClass={deleteClassMutation.isPending}
              createDialogTriggerMode={classroomDialogTrigger}
            />
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB: LIVE EXAM PROCTORING & INDIVIDUAL STUDENT INSPECTOR       */}
        {/* ============================================================== */}
        <TabsContent value="proctoring" className="mt-6">
          {!selectedClassId ? (
            <Card className="border-dashed p-8 text-center space-y-2">
              <ShieldAlert className="size-8 mx-auto text-muted-foreground" />
              <h3 className="text-sm font-semibold text-foreground">
                Chưa có lớp học nào để giám sát thi
              </h3>
              <p className="text-xs text-muted-foreground">
                Hãy tạo hoặc chọn một lớp học để theo dõi sinh viên đang làm bài
                thi trực tiếp.
              </p>
            </Card>
          ) : (
            <LiveExamProctoringTab
              classId={selectedClassId}
              realtimeAlerts={realtimeMonitoringAlerts}
              onAcknowledgeAlert={async (alertId) => {
                try {
                  await TeacherService.acknowledgeAlert(alertId)
                  void queryClient.invalidateQueries({
                    queryKey: ["teacherProctoringAlerts", selectedClassId],
                  })
                  toast.success("Đã xác nhận cảnh báo")
                } catch {
                  toast.error("Không thể cập nhật cảnh báo")
                }
              }}
              onResolveAlert={async (alertId) => {
                try {
                  await TeacherService.resolveAlert(
                    alertId,
                    "Giảng viên đã kiểm tra trực tiếp",
                  )
                  setRealtimeMonitoringAlerts((prev) =>
                    prev.filter((a) => a.id !== alertId),
                  )
                  void queryClient.invalidateQueries({
                    queryKey: ["teacherProctoringAlerts", selectedClassId],
                  })
                  toast.success("Đã đóng cảnh báo")
                } catch {
                  toast.error("Không thể đóng cảnh báo")
                }
              }}
              onOpenMonitoringReport={(
                sessionId,
                studentName,
                assessmentTitle,
              ) => {
                setMonitoringDetailSession({
                  sessionId,
                  studentName,
                  assessmentTitle,
                })
                setMonitoringDetailOpen(true)
              }}
            />
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 2: STUDENT STATUS ROSTER (PER-CLASS, PAGINATED)            */}
        {/* ============================================================== */}
        <TabsContent value="roster" className="flex flex-col gap-4 mt-6">
          {classList.length === 0 ? (
            <Card className="border-dashed p-8 text-center space-y-2">
              <Users className="size-8 mx-auto text-muted-foreground" />
              <h3 className="text-sm font-semibold text-foreground">
                Chưa có lớp học nào để xem danh sách học viên
              </h3>
              <p className="text-xs text-muted-foreground">
                Hãy tạo lớp học thuộc một khóa học để theo dõi danh sách và tiến
                độ học viên theo từng lớp.
              </p>
            </Card>
          ) : (
            <>
              <div className="rounded-xl border border-border/80 bg-surface p-4 space-y-3">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold text-foreground">
                      Học viên lớp: {selectedClass?.name || "Chưa chọn lớp"}
                    </h2>
                    {selectedClass && (
                      <p className="text-xs text-muted-foreground">
                        Khóa/Môn: {selectedClass.course_title} ·{" "}
                        {selectedClass.student_count} học viên đã ghi danh
                      </p>
                    )}
                  </div>
                  <div className="text-sm text-muted-foreground">
                    Tổng số người học: {studentsData?.total || 0}
                  </div>
                </div>

                {classList.length > 1 && (
                  <fieldset
                    className="flex flex-wrap items-center gap-1.5 border-0 p-0 m-0"
                    aria-label="Chuyển nhanh theo lớp"
                  >
                    {classList.map((cls) => (
                      <Button
                        key={cls.id}
                        type="button"
                        size="sm"
                        variant={
                          cls.id === selectedClassId ? "default" : "outline"
                        }
                        className="h-7 text-xs"
                        onClick={() => {
                          setSelectedClassId(cls.id)
                          setStudentPage(1)
                        }}
                      >
                        {cls.name} ({cls.student_count})
                      </Button>
                    ))}
                  </fieldset>
                )}
              </div>

              <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
                <div className="relative w-full sm:w-80">
                  <Search
                    className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <Input
                    aria-label="Tìm người học theo tên hoặc email"
                    placeholder="Tìm người học theo tên hoặc email..."
                    value={studentSearch}
                    onChange={(e) => {
                      setStudentSearch(e.target.value)
                      setStudentPage(1)
                    }}
                    className="pl-8"
                  />
                </div>
              </div>

              {isCompactRoster ? (
                <div className="space-y-2.5">
                  {studentsData && studentsData.items.length > 0 ? (
                    studentsData.items.map((student) => (
                      <div
                        key={student.student_id}
                        className="rounded-lg border border-border bg-surface p-3.5 space-y-2.5"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="font-semibold text-sm text-foreground truncate">
                              {student.student_name}
                            </div>
                            <div className="text-xs text-muted-foreground truncate">
                              {student.student_email}
                            </div>
                          </div>
                          <Badge
                            variant={
                              student.learning_status === "LEARNING"
                                ? "default"
                                : student.learning_status === "IDLE"
                                  ? "secondary"
                                  : "destructive"
                            }
                            className="shrink-0"
                          >
                            {labelStatus(student.learning_status)}
                          </Badge>
                        </div>
                        <div className="grid grid-cols-2 gap-2 text-xs">
                          <div className="space-y-1">
                            <span className="text-muted-foreground">
                              Tiến độ
                            </span>
                            <div className="flex items-center gap-2">
                              <Progress
                                value={student.progress_percent}
                                className="flex-1 h-2"
                              />
                              <span className="font-mono font-medium">
                                {student.progress_percent}%
                              </span>
                            </div>
                          </div>
                          <div className="space-y-0.5 text-right">
                            <span className="text-muted-foreground block">
                              Độ chính xác
                            </span>
                            <span className="font-semibold">
                              {student.accuracy_percent !== null
                                ? `${student.accuracy_percent}%`
                                : "Chưa có lượt làm"}
                            </span>
                          </div>
                        </div>
                        {student.monitoring_signal_summary && (
                          <div className="text-xs">
                            <Badge variant="secondary" className="text-xs">
                              {student.monitoring_signal_summary}
                            </Badge>
                          </div>
                        )}
                        <Button
                          variant="outline"
                          size="sm"
                          className="w-full h-9 text-xs gap-1.5"
                          onClick={() =>
                            handleOpenStudentDetail(student.student_id)
                          }
                        >
                          <Eye className="h-4 w-4" aria-hidden="true" /> Chi
                          tiết
                        </Button>
                      </div>
                    ))
                  ) : (
                    <div className="rounded-lg border border-dashed p-6 text-center text-xs text-muted-foreground">
                      Không tìm thấy người học nào khớp với tiêu chí lọc.
                    </div>
                  )}
                </div>
              ) : (
                <div className="border rounded-lg overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Người học</TableHead>
                        <TableHead>Trạng thái</TableHead>
                        <TableHead>Tiến độ</TableHead>
                        <TableHead>Độ chính xác</TableHead>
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
                            </TableCell>
                          </TableRow>
                        ))
                      ) : (
                        <TableRow>
                          <TableCell
                            colSpan={6}
                            className="text-center py-6 text-muted-foreground"
                          >
                            Không tìm thấy người học nào khớp với tiêu chí lọc.
                          </TableCell>
                        </TableRow>
                      )}
                    </TableBody>
                  </Table>
                </div>
              )}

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
            </>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 5: COURSE & CURRICULUM MANAGEMENT                          */}
        {/* ============================================================== */}
        <TabsContent value="courses" className="flex flex-col gap-6 mt-6">
          {courseView === "create" && (
            <div data-testid="teacher-course-create" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-3">
                <div className="space-y-1">
                  <div className="text-xs text-muted-foreground">
                    Teacher Workspace / Khóa học &amp; Nội dung / Tạo khóa học
                    mới
                  </div>
                  <h2 className="text-lg font-semibold flex items-center gap-2">
                    <BookOpen className="size-5 text-primary" /> Tạo Khóa học
                    mới
                  </h2>
                </div>
                {!createdCourseForActions && (
                  <Button
                    variant="outline"
                    size="sm"
                    className="gap-1.5 text-xs bg-surface"
                    onClick={openCourseListView}
                  >
                    <ArrowLeft className="size-3.5" aria-hidden="true" />
                    Quay lại danh sách khóa học
                  </Button>
                )}
              </div>

              {createdCourseForActions ? (
                <Card
                  data-testid="course-create-success"
                  className="border-primary/35 bg-primary-soft/25 p-6 space-y-4"
                >
                  <div className="flex items-start gap-3">
                    <CheckCircle2
                      className="size-5 text-primary shrink-0 mt-0.5"
                      aria-hidden="true"
                    />
                    <div className="space-y-1">
                      <h3 className="text-base font-semibold text-foreground">
                        Đã tạo khóa học &ldquo;{createdCourseForActions.title}
                        &rdquo;
                      </h3>
                      <p className="text-xs text-muted-foreground">
                        Trạng thái hiện tại:{" "}
                        <span className="font-medium text-foreground">
                          {labelStatus(createdCourseForActions.status)}
                        </span>
                        . Chọn bước tiếp theo phù hợp với môn học của bạn.
                      </p>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      className="text-xs gap-1.5"
                      onClick={() =>
                        openCourseDetailView(createdCourseForActions.id)
                      }
                    >
                      <Layers className="size-3.5" aria-hidden="true" />
                      Tiếp tục quản lý khóa học
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="text-xs gap-1.5 bg-surface"
                      onClick={openCreateCourseView}
                    >
                      <Plus className="size-3.5" aria-hidden="true" />
                      Tạo khóa học khác
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-xs gap-1.5"
                      onClick={openCourseListView}
                    >
                      <ArrowLeft className="size-3.5" aria-hidden="true" />
                      Quay lại danh sách khóa học
                    </Button>
                  </div>
                </Card>
              ) : (
                <Card className="bg-card max-w-2xl">
                  <CardHeader className="pb-3">
                    <CardTitle className="text-base font-semibold">
                      Thông tin Khóa học mới
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-4 text-xs">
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
                      <Label htmlFor="courseDesc">
                        Mô tả / Tổng quan Đề cương
                      </Label>
                      <Input
                        id="courseDesc"
                        placeholder="Tóm tắt mục tiêu học tập của khóa học..."
                        value={newCourseDesc}
                        onChange={(e) => setNewCourseDesc(e.target.value)}
                      />
                    </div>
                    <div className="space-y-1.5">
                      <Label htmlFor="coursePublishStatus">
                        Trạng thái xuất bản
                      </Label>
                      <Select
                        value={newCoursePublish ? "PUBLISHED" : "DRAFT"}
                        onValueChange={(v) =>
                          setNewCoursePublish(v === "PUBLISHED")
                        }
                      >
                        <SelectTrigger
                          id="coursePublishStatus"
                          className="h-8 text-xs"
                        >
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="PUBLISHED">
                            Xuất bản ngay
                          </SelectItem>
                          <SelectItem value="DRAFT">Lưu bản nháp</SelectItem>
                        </SelectContent>
                      </Select>
                    </div>
                  </CardContent>
                  <CardFooter className="flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-4">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={openCourseListView}
                      disabled={createCourseMutation.isPending}
                    >
                      Hủy
                    </Button>
                    <Button
                      size="sm"
                      disabled={createCourseMutation.isPending}
                      onClick={() => {
                        if (!newCourseTitle.trim()) {
                          toast.error("Vui lòng nhập tiêu đề khóa học")
                          return
                        }
                        createCourseMutation.mutate()
                      }}
                    >
                      {createCourseMutation.isPending
                        ? "Đang lưu..."
                        : "Lưu khóa học"}
                    </Button>
                  </CardFooter>
                </Card>
              )}
            </div>
          )}

          {courseView === "edit" && !isCoursesLoading && !editingCourse && (
            <Card
              data-testid="teacher-course-edit-unavailable"
              className="border-dashed p-8 text-center space-y-3"
            >
              <AlertTriangle className="size-8 mx-auto text-muted-foreground" />
              <div className="space-y-1">
                <h3 className="text-sm font-semibold text-foreground">
                  Không tìm thấy khóa học hoặc bạn không có quyền chỉnh sửa
                </h3>
                <p className="text-xs text-muted-foreground">
                  Khóa học không tồn tại hoặc thuộc quyền sở hữu của người dùng
                  khác.
                </p>
              </div>
              <Button
                size="sm"
                variant="outline"
                className="text-xs gap-1.5"
                onClick={openCourseListView}
              >
                <ArrowLeft className="size-3.5" aria-hidden="true" />
                Quay lại danh sách khóa học
              </Button>
            </Card>
          )}

          {courseView === "edit" && editingCourse && (
            <div data-testid="teacher-course-edit" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-3">
                <div className="space-y-1">
                  <div className="text-xs text-muted-foreground">
                    Khóa học &amp; Nội dung / {editingCourse.title} / Chỉnh sửa
                  </div>
                  <h2 className="text-lg font-semibold flex items-center gap-2">
                    <Edit3 className="size-5 text-primary" /> Chỉnh sửa Khóa học
                  </h2>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="gap-1.5 text-xs bg-surface"
                    onClick={() => openCourseDetailView(editingCourse.id)}
                  >
                    <ArrowLeft className="size-3.5" aria-hidden="true" />
                    Quay lại chi tiết khóa học
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    className="text-xs"
                    onClick={openCourseListView}
                  >
                    Quay lại danh sách khóa học
                  </Button>
                </div>
              </div>

              <Card className="bg-card max-w-2xl">
                <CardContent className="space-y-4 pt-6 text-xs">
                  <div className="space-y-1.5">
                    <Label htmlFor="editCourseTitle">Tiêu đề Khóa học</Label>
                    <Input
                      id="editCourseTitle"
                      value={editCourseTitle}
                      onChange={(e) => setEditCourseTitle(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="editCourseDesc">
                      Mô tả / Tổng quan Đề cương
                    </Label>
                    <Input
                      id="editCourseDesc"
                      value={editCourseDesc}
                      onChange={(e) => setEditCourseDesc(e.target.value)}
                    />
                  </div>
                  <div className="space-y-1.5">
                    <Label htmlFor="editCourseStatus">Trạng thái</Label>
                    <Select
                      value={editCourseStatus}
                      onValueChange={(v) =>
                        setEditCourseStatus(
                          v === "PUBLISHED" ? "PUBLISHED" : "DRAFT",
                        )
                      }
                    >
                      <SelectTrigger
                        id="editCourseStatus"
                        className="h-8 text-xs"
                      >
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="PUBLISHED">Đã xuất bản</SelectItem>
                        <SelectItem value="DRAFT">Bản nháp</SelectItem>
                      </SelectContent>
                    </Select>
                  </div>
                </CardContent>
                <CardFooter className="flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-4">
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => openCourseDetailView(editingCourse.id)}
                      disabled={updateCourseMetadataMutation.isPending}
                    >
                      Hủy
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="gap-1.5 text-destructive hover:text-destructive border-destructive/30 hover:bg-destructive/10"
                      aria-label={`Xóa khóa học ${editingCourse.title}`}
                      disabled={
                        updateCourseMetadataMutation.isPending ||
                        deleteCourseMutation.isPending
                      }
                      onClick={() => setDeletingCourse(editingCourse)}
                    >
                      <Trash2 className="size-3.5" aria-hidden="true" />
                      Xóa khóa học
                    </Button>
                  </div>
                  <Button
                    size="sm"
                    disabled={updateCourseMetadataMutation.isPending}
                    onClick={() => {
                      if (!editCourseTitle.trim()) {
                        toast.error("Tiêu đề khóa học không được để trống")
                        return
                      }
                      updateCourseMetadataMutation.mutate()
                    }}
                  >
                    {updateCourseMetadataMutation.isPending
                      ? "Đang lưu..."
                      : "Lưu thay đổi"}
                  </Button>
                </CardFooter>
              </Card>
            </div>
          )}

          {courseView === "list" && (
            <div data-testid="teacher-course-list" className="space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div className="space-y-1">
                  <Button
                    variant="ghost"
                    size="sm"
                    className="h-8 px-2.5 -ml-2.5 gap-1 text-xs text-muted-foreground hover:text-foreground"
                    onClick={() => selectWorkspaceTab("classroom")}
                  >
                    <ArrowLeft className="size-3.5" aria-hidden="true" />
                    Quay lại Teacher Workspace
                  </Button>
                  <h2 className="text-lg font-semibold flex items-center gap-2">
                    <BookOpen className="size-5 text-primary" /> Quản lý Khóa
                    học &amp; Nội dung ({manageableCourses.length})
                  </h2>
                </div>
                <Button
                  onClick={openCreateCourseView}
                  className="gap-1.5 text-xs shrink-0"
                >
                  <Plus className="size-4" aria-hidden="true" /> Tạo khóa học
                </Button>
              </div>

              <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
                <div className="relative w-full sm:w-80">
                  <Search
                    className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <Input
                    aria-label="Tìm kiếm khóa học"
                    placeholder="Tìm khóa học theo tên hoặc mô tả..."
                    value={courseSearch}
                    onChange={(e) => {
                      setCourseSearch(e.target.value)
                      setCoursePage(1)
                    }}
                    className="pl-8 h-9 text-xs"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <Select
                    value={courseStatusFilter}
                    onValueChange={(v) => {
                      setCourseStatusFilter(v as "ALL" | "PUBLISHED" | "DRAFT")
                      setCoursePage(1)
                    }}
                  >
                    <SelectTrigger
                      aria-label="Lọc theo trạng thái khóa học"
                      className="w-[170px] h-9 text-xs"
                    >
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="ALL">Tất cả trạng thái</SelectItem>
                      <SelectItem value="PUBLISHED">Đã xuất bản</SelectItem>
                      <SelectItem value="DRAFT">Bản nháp</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
              </div>

              {isCoursesLoading ? (
                <div
                  data-testid="teacher-course-list-loading"
                  className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
                >
                  {[1, 2, 3].map((idx) => (
                    <Card key={idx} className="p-5 space-y-3 bg-card">
                      <Skeleton className="h-4 w-24" />
                      <Skeleton className="h-5 w-3/4" />
                      <Skeleton className="h-3.5 w-full" />
                      <Skeleton className="h-8 w-full mt-2" />
                    </Card>
                  ))}
                </div>
              ) : isCoursesError ? (
                <Card className="border-dashed p-8 text-center space-y-3">
                  <AlertTriangle className="size-8 mx-auto text-destructive" />
                  <div className="space-y-1">
                    <h3 className="text-sm font-semibold text-foreground">
                      Không thể tải danh sách khóa học
                    </h3>
                    <p className="text-xs text-muted-foreground">
                      Đã xảy ra lỗi khi tải khóa học của bạn. Vui lòng thử lại.
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    className="text-xs"
                    onClick={() => void refetchCourses()}
                  >
                    Thử lại
                  </Button>
                </Card>
              ) : pagedCourses.length === 0 ? (
                <Card className="border-dashed p-8 text-center space-y-3">
                  <BookOpen className="size-8 mx-auto text-muted-foreground" />
                  <div className="space-y-1">
                    <h3 className="text-sm font-semibold text-foreground">
                      {manageableCourses.length === 0
                        ? "Bạn chưa có khóa học nào"
                        : "Không tìm thấy khóa học phù hợp"}
                    </h3>
                    <p className="text-xs text-muted-foreground">
                      {manageableCourses.length === 0
                        ? "Tạo khóa học đầu tiên để bắt đầu biên soạn nội dung cho môn học của bạn."
                        : "Thử thay đổi từ khóa tìm kiếm hoặc bộ lọc trạng thái."}
                    </p>
                  </div>
                  <div className="flex items-center justify-center gap-2">
                    {manageableCourses.length > 0 && (
                      <Button
                        size="sm"
                        variant="outline"
                        className="text-xs"
                        onClick={() => {
                          setCourseSearch("")
                          setCourseStatusFilter("ALL")
                          setCoursePage(1)
                        }}
                      >
                        Xóa bộ lọc
                      </Button>
                    )}
                    <Button
                      size="sm"
                      className="text-xs gap-1"
                      onClick={openCreateCourseView}
                    >
                      <Plus className="size-3.5" aria-hidden="true" />
                      Tạo khóa học
                    </Button>
                  </div>
                </Card>
              ) : (
                <>
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                    {pagedCourses.map((c: CourseResponse) => (
                      <Card
                        key={c.id}
                        data-testid={`teacher-course-card-${c.id}`}
                        className="flex flex-col justify-between bg-card"
                      >
                        <CardHeader className="pb-3">
                          <div className="flex items-center justify-between gap-2">
                            <Badge
                              variant={
                                c.status === "PUBLISHED"
                                  ? "default"
                                  : "secondary"
                              }
                              className="text-[10px]"
                            >
                              {labelStatus(c.status)}
                            </Badge>
                            <span className="text-xs text-muted-foreground font-mono">
                              {new Date(c.created_at).toLocaleDateString(
                                "vi-VN",
                              )}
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
                                variant={
                                  c.status === "PUBLISHED" ? "ghost" : "default"
                                }
                                size="sm"
                                className="text-xs shrink-0"
                                disabled={toggleCoursePublishMutation.isPending}
                                onClick={() =>
                                  toggleCoursePublishMutation.mutate({
                                    courseId: c.id,
                                    status:
                                      c.status === "PUBLISHED"
                                        ? "DRAFT"
                                        : "PUBLISHED",
                                  })
                                }
                              >
                                {c.status === "PUBLISHED"
                                  ? "Chuyển nháp"
                                  : "Xuất bản"}
                              </Button>
                              <Button
                                variant="outline"
                                size="sm"
                                className="text-xs shrink-0 gap-1"
                                onClick={() => openEditCourseView(c)}
                              >
                                <Edit3 className="size-3" aria-hidden="true" />
                                Chỉnh sửa
                              </Button>
                              <Button
                                variant={
                                  authorCourseId === c.id
                                    ? "secondary"
                                    : "outline"
                                }
                                size="sm"
                                className="text-xs shrink-0 gap-1"
                                onClick={() => openCourseDetailView(c.id)}
                              >
                                <Layers className="size-3" /> Biên soạn Bài học
                              </Button>
                              <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                className="text-xs shrink-0 gap-1 text-destructive hover:text-destructive hover:bg-destructive/10"
                                aria-label={`Xóa khóa học ${c.title}`}
                                onClick={() => setDeletingCourse(c)}
                              >
                                <Trash2
                                  className="size-3.5"
                                  aria-hidden="true"
                                />
                                Xóa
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

                  {courseTotalPages > 1 && (
                    <div className="flex items-center justify-between text-xs pt-2">
                      <span className="text-muted-foreground">
                        Trang {safeCoursePage} / {courseTotalPages} (
                        {filteredCourses.length} khóa học)
                      </span>
                      <div className="flex items-center gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={safeCoursePage <= 1}
                          onClick={() =>
                            setCoursePage((p) => Math.max(1, p - 1))
                          }
                        >
                          Trước
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={safeCoursePage >= courseTotalPages}
                          onClick={() =>
                            setCoursePage((p) =>
                              Math.min(courseTotalPages, p + 1),
                            )
                          }
                        >
                          Sau
                        </Button>
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          )}

          {courseView === "detail" && authorCourseId && (
            <div data-testid="teacher-course-detail" className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-3">
                <div className="space-y-1 min-w-0">
                  <div className="text-xs text-muted-foreground">
                    Teacher Workspace / Khóa học &amp; Nội dung /{" "}
                    {selectedAuthorCourse?.title || "Chi tiết khóa học"}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-lg font-semibold truncate">
                      {selectedAuthorCourse?.title || "Chi tiết Khóa học"}
                    </h2>
                    {selectedAuthorCourse && (
                      <Badge
                        variant={
                          selectedAuthorCourse.status === "PUBLISHED"
                            ? "default"
                            : "secondary"
                        }
                        className="text-[10px]"
                      >
                        {labelStatus(selectedAuthorCourse.status)}
                      </Badge>
                    )}
                  </div>
                  {selectedAuthorCourse?.description && (
                    <p className="text-xs text-muted-foreground">
                      {selectedAuthorCourse.description}
                    </p>
                  )}
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    className="gap-1.5 text-xs bg-surface"
                    onClick={openCourseListView}
                  >
                    <ArrowLeft className="size-3.5" aria-hidden="true" />
                    Quay lại danh sách khóa học
                  </Button>
                  {selectedAuthorCourse &&
                    (isAdmin ||
                      selectedAuthorCourse.creator_id === currentUser?.id) && (
                      <>
                        <Button
                          variant="outline"
                          size="sm"
                          className="gap-1.5 text-xs bg-surface"
                          onClick={() =>
                            openEditCourseView(selectedAuthorCourse)
                          }
                        >
                          <Edit3 className="size-3.5" aria-hidden="true" />
                          Chỉnh sửa khóa học
                        </Button>
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          className="gap-1.5 text-xs text-destructive hover:text-destructive border-destructive/30 hover:bg-destructive/10"
                          aria-label={`Xóa khóa học ${selectedAuthorCourse.title}`}
                          onClick={() =>
                            setDeletingCourse(selectedAuthorCourse)
                          }
                        >
                          <Trash2 className="size-3.5" aria-hidden="true" />
                          Xóa khóa học
                        </Button>
                      </>
                    )}
                  <Link
                    to="/courses/$courseId"
                    params={{ courseId: authorCourseId }}
                  >
                    <Button size="sm" variant="ghost" className="text-xs gap-1">
                      Xem Đề cương <ExternalLink className="size-3" />
                    </Button>
                  </Link>
                </div>
              </div>

              <Card className="border-primary/30 bg-card">
                <CardHeader className="pb-3 border-b border-border/50">
                  <CardTitle className="text-base font-semibold flex items-center gap-2">
                    <Layers className="size-4 text-primary" />
                    Biên soạn Đề cương &amp; Tài nguyên:{" "}
                    {selectedAuthorCourse?.title || ""}
                  </CardTitle>
                </CardHeader>
                <CardContent className="p-4 grid gap-6 lg:grid-cols-2">
                  {/* Left: Unified Lesson & Resource Authoring Form */}
                  <div className="space-y-4">
                    <div className="rounded-lg border p-3.5 space-y-3 bg-background/60">
                      <div className="space-y-2">
                        <Label className="text-xs font-semibold">
                          Thêm Bài học mới
                        </Label>
                        <Input
                          aria-label="Tiêu đề bài học"
                          placeholder="Tiêu đề bài học (VD: Chương 1 - Hàm số)"
                          value={newLessonTitle}
                          onChange={(e) => setNewLessonTitle(e.target.value)}
                          className="h-9 text-xs"
                        />
                        <Input
                          aria-label="Mô tả ngắn bài học"
                          placeholder="Mô tả ngắn (tùy chọn)"
                          value={newLessonDesc}
                          onChange={(e) => setNewLessonDesc(e.target.value)}
                          className="h-9 text-xs"
                        />
                      </div>

                      {/* Document metadata above action buttons */}
                      <div className="space-y-2 border-t border-border/70 pt-3">
                        <Label className="text-xs font-medium flex items-center gap-1.5">
                          <FileText
                            className="size-3.5 text-primary"
                            aria-hidden="true"
                          />
                          Tài liệu đính kèm (PDF / DOCX / TXT)
                        </Label>
                        <Input
                          aria-label="Tên hiển thị tài liệu"
                          placeholder="Tên hiển thị tài liệu (tùy chọn)"
                          value={uploadDocTitle}
                          onChange={(e) => setUploadDocTitle(e.target.value)}
                          className="h-9 text-xs"
                        />
                        <input
                          ref={uploadDocInputRef}
                          type="file"
                          accept=".pdf,.doc,.docx,.txt,.md"
                          aria-label="Chọn tệp tài liệu để tải lên"
                          onChange={(e) => {
                            const file = e.target.files?.[0] || null
                            setUploadDocFile(file)
                            if (!file) return
                            const hasExistingLessons =
                              (authorLessonsData?.items?.length ?? 0) > 0
                            if (!newLessonTitle.trim() && hasExistingLessons) {
                              uploadDocumentMutation.mutate(file)
                            }
                          }}
                          className="hidden"
                        />
                        {uploadDocFile && (
                          <div className="flex items-center justify-between gap-2 rounded-md border border-primary/30 bg-primary/5 px-2.5 py-1.5 text-xs">
                            <span className="truncate font-medium">
                              Tệp đã chọn: {uploadDocFile.name}
                            </span>
                            <Button
                              type="button"
                              size="sm"
                              variant="ghost"
                              className="h-6 px-1.5 text-[11px] shrink-0"
                              onClick={() => {
                                setUploadDocFile(null)
                                if (uploadDocInputRef.current) {
                                  uploadDocInputRef.current.value = ""
                                }
                              }}
                            >
                              Bỏ chọn
                            </Button>
                          </div>
                        )}
                      </div>

                      {/* Video URL inputs above Create Lesson & Upload buttons */}
                      <div className="space-y-2 border-t border-border/70 pt-3">
                        <Label className="text-xs font-medium flex items-center gap-1.5">
                          <Video
                            className="size-3.5 text-primary"
                            aria-hidden="true"
                          />
                          Đính kèm Video Bài giảng (tùy chọn)
                        </Label>
                        <Input
                          aria-label="Tiêu đề video"
                          placeholder="Tiêu đề video"
                          value={newVideoTitle}
                          onChange={(e) => setNewVideoTitle(e.target.value)}
                          className="h-9 text-xs"
                        />
                        <div className="flex flex-col sm:flex-row sm:items-center gap-2">
                          <Input
                            aria-label="Đường dẫn lưu trữ hoặc URL video"
                            placeholder="Đường dẫn lưu trữ / URL video"
                            value={newVideoPath}
                            onChange={(e) => setNewVideoPath(e.target.value)}
                            className="h-9 text-xs"
                          />
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            className="h-9 text-xs shrink-0 gap-1 w-full sm:w-auto"
                            disabled={
                              !newVideoTitle.trim() ||
                              !newVideoPath.trim() ||
                              attachVideoMutation.isPending
                            }
                            onClick={() => attachVideoMutation.mutate()}
                          >
                            <Video className="size-3.5" aria-hidden="true" />
                            Đính kèm
                          </Button>
                        </div>
                      </div>

                      {/* Primary Action Row: Tạo Bài học + Tải tài liệu lên */}
                      <div className="flex flex-wrap items-center gap-2 border-t border-border/70 pt-3">
                        <Button
                          size="sm"
                          className="h-9 text-xs gap-1.5"
                          disabled={
                            !newLessonTitle.trim() ||
                            createLessonMutation.isPending ||
                            uploadDocumentMutation.isPending
                          }
                          onClick={() => createLessonMutation.mutate()}
                        >
                          {createLessonMutation.isPending ? (
                            <>
                              <Loader2
                                className="size-3.5 animate-spin"
                                aria-hidden="true"
                              />
                              Đang tạo...
                            </>
                          ) : (
                            <>
                              <Plus className="size-3.5" aria-hidden="true" />{" "}
                              Tạo Bài học
                            </>
                          )}
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-9 text-xs gap-1.5"
                          disabled={
                            createLessonMutation.isPending ||
                            uploadDocumentMutation.isPending
                          }
                          onClick={() => {
                            if (uploadDocFile) {
                              uploadDocumentMutation.mutate(uploadDocFile)
                            } else {
                              uploadDocInputRef.current?.click()
                            }
                          }}
                        >
                          {uploadDocumentMutation.isPending ? (
                            <>
                              <Loader2
                                className="size-3.5 animate-spin"
                                aria-hidden="true"
                              />
                              Đang tải lên...
                            </>
                          ) : (
                            <>
                              <Upload className="size-3.5" aria-hidden="true" />{" "}
                              Tải tài liệu lên
                            </>
                          )}
                        </Button>
                      </div>

                      {uploadDocFile ? (
                        <p className="text-[11px] text-muted-foreground leading-relaxed">
                          {newLessonTitle.trim()
                            ? `Bấm "Tạo Bài học" để tạo bài học "${newLessonTitle.trim()}" kèm tệp "${uploadDocFile.name}".`
                            : `Nhập tiêu đề rồi bấm "Tạo Bài học", hoặc bấm "Tải tài liệu lên" lần nữa để tạo nhanh bài học từ tệp "${uploadDocFile.name}".`}
                        </p>
                      ) : (
                        (!effectiveAuthorLessonId || !authorLessonDetail) && (
                          <p className="text-[11px] text-muted-foreground leading-relaxed">
                            {(authorLessonsData?.items?.length ?? 0) === 0
                              ? "Nhập tiêu đề bài học và chọn tệp (nếu có), sau đó bấm Tạo Bài học để tạo bài học kèm tài liệu."
                              : "Chọn một bài học bên phải hoặc bấm Tải tài liệu lên cho bài học đang chọn."}
                          </p>
                        )
                      )}
                    </div>
                  </div>

                  {/* Right: Lesson List + Selected Lesson Attached Resources */}
                  <div className="space-y-4">
                    <div className="space-y-2">
                      <div className="text-xs font-semibold text-muted-foreground">
                        Danh sách Bài học (
                        {authorLessonsData?.items?.length ?? 0})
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
                                    effectiveAuthorLessonId === lsn.id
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
                                      className="size-8 sm:size-7"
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
                                      className="size-8 sm:size-7"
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
                                      className="h-8 text-xs"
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
                                      className="size-8 sm:size-7 text-destructive"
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

                    {effectiveAuthorLessonId && authorLessonDetail && (
                      <div className="space-y-3 rounded-lg border p-3.5 bg-background/60">
                        <div className="font-semibold text-xs flex items-center gap-1.5">
                          <FileText
                            className="size-4 text-primary shrink-0"
                            aria-hidden="true"
                          />
                          <span className="truncate">
                            Tài nguyên cho: {authorLessonDetail.title}
                          </span>
                        </div>

                        {authorLessonDetail.documents &&
                        authorLessonDetail.documents.length > 0 ? (
                          <div className="space-y-1.5">
                            <div className="text-[11px] font-medium text-muted-foreground">
                              Tài liệu ({authorLessonDetail.documents.length})
                            </div>
                            {authorLessonDetail.documents.map((doc) => (
                              <div
                                key={doc.id}
                                className="flex items-center justify-between gap-2 text-xs bg-secondary/40 rounded px-2.5 py-1.5"
                              >
                                <span className="truncate">
                                  {doc.title} ({doc.file_name})
                                </span>
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  aria-label={`Xóa tài liệu ${doc.title}`}
                                  className="size-7 text-destructive shrink-0"
                                  disabled={deleteDocumentMutation.isPending}
                                  onClick={() =>
                                    deleteDocumentMutation.mutate(doc.id)
                                  }
                                >
                                  <Trash2 className="size-3.5" />
                                </Button>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <p className="text-[11px] text-muted-foreground">
                            Chưa có tài liệu đính kèm cho bài học này.
                          </p>
                        )}

                        {authorLessonDetail.videos &&
                          authorLessonDetail.videos.length > 0 && (
                            <div className="space-y-1.5 pt-1 border-t border-border/60">
                              <div className="text-[11px] font-medium text-muted-foreground">
                                Video bài giảng (
                                {authorLessonDetail.videos.length})
                              </div>
                              {authorLessonDetail.videos.map((vid) => (
                                <div
                                  key={vid.id}
                                  className="text-xs text-muted-foreground bg-secondary/40 rounded px-2.5 py-1.5 truncate"
                                >
                                  {vid.title} — {vid.storage_path}
                                </div>
                              ))}
                            </div>
                          )}
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>
            </div>
          )}
        </TabsContent>

        {/* ============================================================== */}
        {/* TAB 6: QUESTION BANK & ASSESSMENTS                             */}
        {/* ============================================================== */}
        <TabsContent value="assessments" className="flex flex-col gap-6 mt-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <ClipboardList
                  className="size-5 text-primary"
                  aria-hidden="true"
                />{" "}
                Ngân hàng Câu hỏi &amp; Đánh giá
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setImportQuestionsDialogOpen(true)}
                disabled={!activeQuestionCourseId}
                className="gap-1.5 text-xs"
              >
                <FileUp className="size-3.5" aria-hidden="true" /> Nhập từ PDF /
                Word
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setNewQuestionDialogOpen(true)}
                disabled={!activeQuestionCourseId}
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
              <CardHeader className="pb-3 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base font-semibold flex items-center gap-2">
                    <Layers className="size-4 text-primary" /> Ngân hàng Câu hỏi
                  </CardTitle>
                  <div className="flex flex-wrap items-center gap-2">
                    {manageableCourses.length > 0 && (
                      <Select
                        value={activeQuestionCourseId}
                        onValueChange={setQuestionBankCourseId}
                      >
                        <SelectTrigger
                          aria-label="Chọn khóa học cho ngân hàng câu hỏi"
                          className="w-[180px] h-8 text-xs"
                        >
                          <SelectValue placeholder="Chọn khóa/môn học" />
                        </SelectTrigger>
                        <SelectContent>
                          {manageableCourses.map((c) => (
                            <SelectItem key={c.id} value={c.id}>
                              {c.title}
                            </SelectItem>
                          ))}
                        </SelectContent>
                      </Select>
                    )}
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
                </div>
                <CardDescription className="text-xs">
                  Bộ câu hỏi của môn{" "}
                  <span className="font-medium text-foreground">
                    {activeQuestionCourse?.title || "chưa chọn"}
                  </span>{" "}
                  ({questionsData?.items?.length ?? 0} câu hỏi)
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
                        <div className="flex flex-wrap items-center gap-2 pt-1">
                          <Button
                            size="sm"
                            variant={
                              managingAssessmentId === a.id
                                ? "secondary"
                                : "outline"
                            }
                            className="h-8 text-xs"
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
                            className="h-8 text-xs"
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
            <Card className="border-primary/30 bg-card">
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
                {(selectedStudentDetail.attempts ?? []).length > 0 ? (
                  <div className="flex flex-col gap-2">
                    {(selectedStudentDetail.attempts ?? [])
                      .slice(0, 5)
                      .map((att) => (
                        <div
                          key={att.attempt_id}
                          className="p-3 border rounded text-xs flex justify-between items-center"
                        >
                          <div>
                            <div className="font-medium">
                              {att.assessment_title}
                            </div>
                            <div className="text-muted-foreground">
                              {att.score} / {att.max_score} điểm (
                              {att.percentage}
                              %)
                            </div>
                          </div>
                          <Badge
                            variant={att.passed ? "default" : "destructive"}
                          >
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
                {(selectedStudentDetail.recent_monitoring_sessions ?? [])
                  .length > 0 ? (
                  <div className="flex flex-col gap-2">
                    {(selectedStudentDetail.recent_monitoring_sessions ?? [])
                      .slice(0, 3)
                      .map((sess) => (
                        <div
                          key={sess.session_id}
                          className="p-3 border rounded text-xs space-y-2"
                        >
                          <div className="flex justify-between items-center gap-2">
                            <div>
                              <div>Camera: {sess.camera_state}</div>
                              <div className="text-muted-foreground">
                                Tín hiệu: {sess.total_signals}
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <Badge variant="outline">
                                {sess.anomalies_detected.length} dấu hiệu quan
                                sát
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
                                <Sparkles className="size-3" /> Xem báo cáo
                              </Button>
                            </div>
                          </div>
                          {sess.latest_gemini_summary && (
                            <div className="rounded bg-muted/50 border px-2.5 py-1.5 text-[11px] text-foreground leading-relaxed">
                              <span className="font-semibold text-primary">
                                Báo cáo AI tự động:{" "}
                              </span>
                              {sess.latest_gemini_summary}
                            </div>
                          )}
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
              Chi tiết Phiên quan sát &amp; Tóm tắt hỗ trợ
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

      {sharedCourseAndClassDialogs}

      {/* ============================================================== */}
      {/* CREATE QUESTION BANK ITEM DIALOG                               */}
      {/* ============================================================== */}
      <Dialog
        open={newQuestionDialogOpen}
        onOpenChange={setNewQuestionDialogOpen}
      >
        <DialogContent
          className="sm:max-w-lg max-h-[90vh] overflow-y-auto"
          aria-describedby={undefined}
        >
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <ClipboardList
                className="size-5 text-primary"
                aria-hidden="true"
              />{" "}
              Thêm Câu hỏi vào Ngân hàng
            </DialogTitle>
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
                  onValueChange={(val) => {
                    setNewAssessmentType(val)
                    const isExam = val === "EXAM"
                    setNewAssessmentRequireCamera(isExam)
                    setNewAssessmentPreventTabSwitch(isExam)
                  }}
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

            <div className="rounded-lg border p-3 space-y-2.5 bg-muted/30">
              <p className="font-semibold text-foreground">
                Quy chế Giám sát Phòng thi
              </p>
              <label
                htmlFor="assRequireCamera"
                className="flex items-center gap-2 cursor-pointer"
              >
                <Checkbox
                  id="assRequireCamera"
                  checked={newAssessmentRequireCamera}
                  onCheckedChange={(checked) =>
                    setNewAssessmentRequireCamera(Boolean(checked))
                  }
                />
                <span>Bắt buộc mở camera trong suốt bài thi</span>
              </label>
              <label
                htmlFor="assPreventTabSwitch"
                className="flex items-center gap-2 cursor-pointer"
              >
                <Checkbox
                  id="assPreventTabSwitch"
                  checked={newAssessmentPreventTabSwitch}
                  onCheckedChange={(checked) =>
                    setNewAssessmentPreventTabSwitch(Boolean(checked))
                  }
                />
                <span>
                  Cảnh báo chuyển tab / rời màn hình &amp; tự động nộp bài
                </span>
              </label>
              {(newAssessmentRequireCamera ||
                newAssessmentPreventTabSwitch) && (
                <div className="flex items-center justify-between gap-2 pt-1">
                  <Label htmlFor="assMaxViolations">
                    Số lần cảnh báo tối đa
                  </Label>
                  <Input
                    id="assMaxViolations"
                    type="number"
                    min={1}
                    max={10}
                    className="h-7 w-20 text-xs"
                    value={newAssessmentMaxViolations}
                    onChange={(e) =>
                      setNewAssessmentMaxViolations(e.target.value)
                    }
                  />
                </div>
              )}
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

      <QuestionImportDialog
        open={importQuestionsDialogOpen}
        onOpenChange={setImportQuestionsDialogOpen}
        courseId={activeQuestionCourseId}
        courseTitle={activeQuestionCourse?.title || ""}
        onImported={() => {
          void refetchQuestions()
        }}
      />

      {/* ============================================================== */}
      {/* DELETE COURSE CONFIRMATION DIALOG                              */}
      {/* ============================================================== */}
      <Dialog
        open={!!deletingCourse}
        onOpenChange={(open) => {
          if (!open) setDeletingCourse(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xác nhận xóa khóa học</DialogTitle>
            <DialogDescription className="text-xs leading-relaxed">
              Bạn có chắc muốn xóa khóa học{" "}
              <span className="font-semibold text-foreground">
                {deletingCourse?.title}
              </span>
              ? Toàn bộ bài học, lớp học, ngân hàng câu hỏi và bài kiểm tra
              thuộc khóa học này sẽ bị xóa vĩnh viễn.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setDeletingCourse(null)}
              disabled={deleteCourseMutation.isPending}
            >
              Hủy
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              disabled={deleteCourseMutation.isPending}
              onClick={() => {
                if (deletingCourse) {
                  deleteCourseMutation.mutate(deletingCourse.id)
                }
              }}
            >
              {deleteCourseMutation.isPending
                ? "Đang xóa..."
                : "Xác nhận xóa khóa học"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
export default TeacherDashboardPage
