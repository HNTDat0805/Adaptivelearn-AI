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
  ArrowUp,
  BookOpen,
  Copy,
  Eye,
  FileText,
  GraduationCap,
  Layers,
  Loader2,
  Plus,
  Search,
  ShieldAlert,
  Trash2,
  Upload,
  Users,
  Video,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import {
  AssessmentsService,
  ClassesService,
  ContentService,
  CoursesService,
  type LessonListResponse,
  type LessonResponse,
  LessonsService,
} from "@/client"
import { client } from "@/client/client.gen"
import {
  BackNavButton,
  ErrorStateCard,
} from "@/components/DesignSystem/AdaptivePrimitives"
import { MonitoringIntelligencePanel } from "@/components/Monitoring/MonitoringIntelligencePanel"
import { AssessmentCreatorPanel } from "@/components/Teacher/AssessmentCreatorPanel"
import { LiveExamProctoringTab } from "@/components/Teacher/LiveExamProctoringTab"
import { OnlineClassroomHub } from "@/components/Teacher/OnlineClassroomHub"
import { TeacherAttemptReviewDialog } from "@/components/Teacher/TeacherAttemptReviewDialog"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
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
import { Tabs, TabsContent } from "@/components/ui/tabs"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { useMediaBelow } from "@/hooks/useMobile"
import {
  type TeacherAlertItem,
  TeacherService,
  type TeacherStudentDetailResponse,
} from "@/services/teacherService"
import { getApiErrorMessage, safeCloseWebSocket } from "@/utils"

export const Route = createFileRoute("/_layout/teacher")({
  component: TeacherDashboardPage,
  beforeLoad: async () => {
    if (!isLoggedIn()) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Quản lý Lớp học - eduFocus",
      },
    ],
  }),
})

function resolveTeacherTab(rawTab?: string): string {
  if (rawTab === "courses") return "syllabus"
  const valid = ["classroom", "syllabus", "roster", "proctoring", "assessments"]
  return rawTab && valid.includes(rawTab) ? rawTab : "classroom"
}

function normalizeExternalUrlInput(raw: string): string {
  const trimmed = raw.trim()
  if (!trimmed) return ""
  if (
    !/^[a-z][a-z0-9+.-]*:/i.test(trimmed) &&
    /^(?:www\.|youtu\.be\/|youtube\.com\/|m\.youtube\.com\/|drive\.google\.com\/|docs\.google\.com\/|vimeo\.com\/|loom\.com\/)/i.test(
      trimmed,
    )
  ) {
    return `https://${trimmed}`
  }
  return trimmed
}

function deriveLinkTitle(rawUrl: string, fallback: string): string {
  const normalized = normalizeExternalUrlInput(rawUrl)
  try {
    return new URL(normalized).hostname.replace(/^www\./, "") || fallback
  } catch {
    return fallback
  }
}

function TeacherDashboardPage() {
  const {
    user: currentUser,
    isUserLoading,
    isAdmin,
    isTeacher,
    isStudent,
    hasPermission,
  } = useAuth()
  const isPureTeacher = isTeacher && !isAdmin && !isStudent
  const canTeach = Boolean(currentUser && (isTeacher || isAdmin))
  const isCompactRoster = useMediaBelow(768)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const routerSearch = useRouterState({
    select: (s) =>
      s.location.search as { tab?: string; action?: string } | undefined,
  })
  const searchTab = routerSearch?.tab
  const searchAction = routerSearch?.action

  // State
  const [selectedClassId, setSelectedClassId] = useState<string>("")
  const [activeTab, setActiveTab] = useState<string>(() =>
    resolveTeacherTab(searchTab),
  )
  const [classroomDialogTrigger, setClassroomDialogTrigger] = useState<{
    mode: "instant" | "schedule" | null
    classId?: string
    nonce: number
  } | null>(null)
  const [detailClassId, setDetailClassId] = useState<string | null>(null)

  useEffect(() => {
    setActiveTab(resolveTeacherTab(searchTab))
  }, [searchTab])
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
  const [reviewAttempt, setReviewAttempt] = useState<{
    attemptId: string
    studentName: string
    assessmentTitle: string
  } | null>(null)
  const [realtimeMonitoringAlerts, setRealtimeMonitoringAlerts] = useState<
    TeacherAlertItem[]
  >([])

  // Class Creation State
  const [newClassDialogOpen, setNewClassDialogOpen] = useState(false)
  const [newClassName, setNewClassName] = useState("")
  const [newClassDesc, setNewClassDesc] = useState("")
  const [newClassPublish, setNewClassPublish] = useState(true)

  // Class-Scoped Syllabus & Media Authoring State
  const [selectedAuthorLessonId, setSelectedAuthorLessonId] = useState("")
  const [newLessonTitle, setNewLessonTitle] = useState("")
  const [newLessonDesc, setNewLessonDesc] = useState("")
  const [newVideoTitle, setNewVideoTitle] = useState("")
  const [newVideoPath, setNewVideoPath] = useState("")
  const [uploadVideoFile, setUploadVideoFile] = useState<File | null>(null)
  const uploadVideoInputRef = useRef<HTMLInputElement | null>(null)
  const [uploadDocTitle, setUploadDocTitle] = useState("")
  const [uploadDocFile, setUploadDocFile] = useState<File | null>(null)
  const uploadDocInputRef = useRef<HTMLInputElement | null>(null)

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

  // Handle quick-action triggers initiated from TopNavbar ("Tạo phòng học" / "Tạo lớp")
  useEffect(() => {
    if (!searchAction) return
    if (searchAction === "create-class") {
      setNewClassDialogOpen(true)
      void navigate({
        to: "/teacher",
        search: (searchTab && searchTab !== "classroom"
          ? { tab: searchTab }
          : {}) as never,
        replace: true,
      })
      return
    }
    if (searchAction === "create-room") {
      if (isClassesLoading) return
      if (classList.length > 0) {
        setActiveTab("classroom")
        setClassroomDialogTrigger((prev) => ({
          mode: "instant",
          classId: selectedClassId || undefined,
          nonce: (prev?.nonce ?? 0) + 1,
        }))
      } else {
        toast.info("Hãy tạo lớp học trước khi tạo phòng học trực tuyến")
      }
      void navigate({
        to: "/teacher",
        search: {} as never,
        replace: true,
      })
    }
  }, [
    searchAction,
    searchTab,
    isClassesLoading,
    classList.length,
    selectedClassId,
    navigate,
  ])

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
  const {
    data: studentsData,
    isError: isStudentsError,
    refetch: refetchStudents,
  } = useQuery({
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

  // Selected class helpers (backing course_id stays internal)
  const selectedClass = classList.find((c) => c.id === selectedClassId)
  const currentCourseId = selectedClass?.course_id || ""
  const authorCourseId = currentCourseId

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

  // 11. Fetch Lessons for Current Class Syllabus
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
    enabled: !!authorCourseId && activeTab === "syllabus",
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
      enabled: !!effectiveAuthorLessonId && activeTab === "syllabus",
    })

  const selectWorkspaceTab = (nextTab: string) => {
    if (nextTab !== "classroom") {
      setClassroomDialogTrigger(null)
    }
    setActiveTab(nextTab)
    void navigate({
      to: "/teacher",
      search: (nextTab === "classroom" ? {} : { tab: nextTab }) as never,
      replace: true,
    })
  }

  // Class Creation (silently provisions a 1:1 backing Course container for syllabus/assessments)
  const createClassMutation = useMutation({
    mutationFn: async () => {
      const trimmedName = newClassName.trim()
      const trimmedDesc = newClassDesc.trim() || null
      const courseRes = await CoursesService.createCourseApiV1CoursesPost({
        body: {
          title: trimmedName,
          description: trimmedDesc,
        },
      })
      const backingCourseId = courseRes.data?.id
      if (!backingCourseId) {
        throw new Error("Không thể khởi tạo dữ liệu lớp học")
      }
      await CoursesService.updateCourseApiV1CoursesCourseIdPatch({
        path: { course_id: backingCourseId },
        body: { status: "PUBLISHED" },
      })

      const res =
        await CoursesService.createClassApiV1CoursesCourseIdClassesPost({
          path: { course_id: backingCourseId },
          body: {
            name: trimmedName,
            description: trimmedDesc,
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
      selectWorkspaceTab("classroom")
      setDetailClassId(created.id)
      refetchClasses()
      queryClient.invalidateQueries({ queryKey: ["adminAllClasses"] })
      queryClient.invalidateQueries({ queryKey: ["availableClasses"] })
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể tạo lớp học"))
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
      const normalizedVideoPath = normalizeExternalUrlInput(newVideoPath)
      if (createdLesson?.id && normalizedVideoPath) {
        await LessonsService.createVideoApiV1LessonsLessonIdVideosPost({
          path: { lesson_id: createdLesson.id },
          body: {
            title:
              newVideoTitle.trim() ||
              deriveLinkTitle(normalizedVideoPath, createdLesson.title),
            storage_path: normalizedVideoPath,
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
      void queryClient.invalidateQueries({
        queryKey: ["courseLessons", authorCourseId],
      })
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
      const normalizedVideoPath = normalizeExternalUrlInput(newVideoPath)
      if (!normalizedVideoPath) {
        throw new Error("Vui lòng nhập đường dẫn video hoặc liên kết")
      }
      let targetLessonId =
        effectiveAuthorLessonId || authorLessonsData?.items?.[0]?.id || ""
      let targetLessonTitle =
        authorLessonDetail?.title ||
        authorLessonsData?.items?.find((l) => l.id === targetLessonId)?.title ||
        "Liên kết bài học"
      if (!targetLessonId) {
        if (!authorCourseId) {
          throw new Error("Chưa chọn khóa học để đính kèm video")
        }
        const autoLessonTitle =
          newLessonTitle.trim() ||
          newVideoTitle.trim() ||
          deriveLinkTitle(normalizedVideoPath, "Bài học 1")
        const createdLessonRes =
          await CoursesService.createLessonApiV1CoursesCourseIdLessonsPost({
            path: { course_id: authorCourseId },
            body: {
              title: autoLessonTitle,
              description: newLessonDesc.trim() || null,
            },
          })
        targetLessonId = createdLessonRes.data.id
        targetLessonTitle = createdLessonRes.data.title
        registerCreatedAuthorLesson(createdLessonRes.data)
        setNewLessonTitle("")
        setNewLessonDesc("")
        void refetchAuthorLessons()
      }
      const res =
        await LessonsService.createVideoApiV1LessonsLessonIdVideosPost({
          path: { lesson_id: targetLessonId },
          body: {
            title:
              newVideoTitle.trim() ||
              deriveLinkTitle(normalizedVideoPath, targetLessonTitle),
            storage_path: normalizedVideoPath,
          },
        })
      return res.data
    },
    onSuccess: () => {
      toast.success("Đã đính kèm video / liên kết vào bài học")
      setNewVideoTitle("")
      setNewVideoPath("")
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
      void queryClient.invalidateQueries({
        queryKey: ["courseLessons", authorCourseId],
      })
    },
    onError: () => toast.error("Không thể đính kèm video / liên kết"),
  })

  const uploadVideoMutation = useMutation({
    mutationFn: async (fileOverride?: File) => {
      const targetFile = fileOverride ?? uploadVideoFile
      if (!targetFile) {
        throw new Error("Vui lòng chọn tệp video để tải lên")
      }
      let targetLessonId =
        effectiveAuthorLessonId || authorLessonsData?.items?.[0]?.id || ""
      if (!targetLessonId) {
        if (!authorCourseId) {
          throw new Error("Chưa chọn khóa học để tải video lên")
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
      const formData = new FormData()
      formData.append("file", targetFile)
      formData.append("title", newVideoTitle.trim() || targetFile.name)
      const res = await client.instance.post(
        `/api/v1/lessons/${targetLessonId}/videos/upload`,
        formData,
        { headers: { "Content-Type": "multipart/form-data" } },
      )
      return res.data
    },
    onSuccess: () => {
      toast.success("Đã tải lên video bài giảng")
      setNewVideoTitle("")
      setNewVideoPath("")
      setUploadVideoFile(null)
      if (uploadVideoInputRef.current) {
        uploadVideoInputRef.current.value = ""
      }
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
    },
    onError: () => toast.error("Không thể tải lên video bài giảng"),
  })

  const deleteVideoMutation = useMutation({
    mutationFn: async (videoId: string) => {
      await ContentService.deleteVideoApiV1VideosVideoIdDelete({
        path: { video_id: videoId },
      })
    },
    onSuccess: () => {
      toast.success("Đã xóa video bài giảng")
      void refetchAuthorLessons()
      void refetchAuthorLessonDetail()
    },
    onError: () => toast.error("Không thể xóa video"),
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
        const normalizedVideoPath = normalizeExternalUrlInput(newVideoPath)
        if (normalizedVideoPath) {
          await LessonsService.createVideoApiV1LessonsLessonIdVideosPost({
            path: { lesson_id: targetLessonId },
            body: {
              title:
                newVideoTitle.trim() ||
                deriveLinkTitle(normalizedVideoPath, createdLesson.title),
              storage_path: normalizedVideoPath,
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
      void queryClient.invalidateQueries({
        queryKey: ["courseLessons", authorCourseId],
      })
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
      {/* CREATE CLASS DIALOG (DIRECT CLASS-ONLY WORKFLOW)               */}
      {/* ============================================================== */}
      <Dialog open={newClassDialogOpen} onOpenChange={setNewClassDialogOpen}>
        <DialogContent className="sm:max-w-md" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <GraduationCap className="size-5 text-primary" /> Tạo Lớp học mới
            </DialogTitle>
          </DialogHeader>
          <div className="space-y-4 py-3 text-xs">
            <div className="space-y-1.5">
              <Label htmlFor="newClassName">Tên Lớp học</Label>
              <Input
                id="newClassName"
                placeholder="VD: Giải tích - Lớp 23DTHD1"
                value={newClassName}
                onChange={(e) => setNewClassName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="newClassDesc">Mô tả (Tùy chọn)</Label>
              <Input
                id="newClassDesc"
                placeholder="Lịch học hoặc ghi chú dành cho học viên..."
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
                  <SelectItem value="PUBLISHED">Mở ghi danh ngay</SelectItem>
                  <SelectItem value="DRAFT">Lưu bản nháp</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setNewClassDialogOpen(false)}
            >
              Hủy
            </Button>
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
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )

  const labelStatus = (code?: string | null) => {
    const map: Record<string, string> = {
      ACTIVE: "ĐANG MỞ",
      ACKNOWLEDGED: "ĐÃ XÁC NHẬN",
      RESOLVED: "ĐÃ XỬ LÝ",
      CRITICAL: "KHẨN CẤP",
      HIGH: "CAO",
      MEDIUM: "TRUNG BÌNH",
      LOW: "THẤP",
      LEARNING: "Đang học",
      IDLE: "Tạm nghỉ",
      INACTIVE: "Chưa hoạt động",
      NORMAL: "Ổn định",
      REVIEW_SUGGESTED: "Cần xem xét",
      AT_RISK: "Cần hỗ trợ",
      STRUGGLING: "Cần hỗ trợ",
      COMPLETED: "Hoàn thành",
      BEGINNER: "Cơ bản",
      INTERMEDIATE: "Trung bình",
      ADVANCED: "Nâng cao",
      EASY: "Dễ",
      HARD: "Khó",
      QUIZ: "Bài kiểm tra",
      EXAM: "Bài thi",
      PUBLISHED: "ĐÃ XUẤT BẢN",
      DRAFT: "BẢN NHÁP",
    }
    if (!code) return "—"
    return map[code.toUpperCase()] || code
  }

  const formatMonitoringSummary = (summary?: string | null) => {
    if (!summary) return null
    const normalized = summary.trim().toLowerCase()
    const summaryMap: Record<string, string> = {
      "review suggested": "Cần giáo viên xem xét",
      review_suggested: "Cần giáo viên xem xét",
      normal: "Ổn định",
      "no signals": "Chưa có tín hiệu",
      no_signals: "Chưa có tín hiệu",
      insufficient: "Chưa đủ dữ liệu",
    }
    return summaryMap[normalized] || summary
  }

  const renderClassContextBar = () => {
    if (classList.length === 0) return null
    return (
      <div
        data-testid="teacher-class-context-bar"
        className="flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 rounded-xl border border-border/80 bg-surface px-4 py-3"
      >
        <div className="min-w-0 space-y-0.5">
          <p className="text-[11px] font-medium text-muted-foreground">
            Lớp đang làm việc
          </p>
          <p className="text-sm font-semibold text-foreground truncate">
            {selectedClass?.name || "Chưa chọn lớp"}
            {selectedClass?.course_title
              ? ` · ${selectedClass.course_title}`
              : ""}
            {selectedClass ? ` · ${selectedClass.student_count} HV` : ""}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0 lg:hidden">
          {classList.length > 1 && (
            <Select
              value={selectedClassId}
              onValueChange={(id) => {
                setSelectedClassId(id)
                setStudentPage(1)
              }}
            >
              <SelectTrigger
                aria-label="Chọn lớp học đang làm việc"
                className="h-8 w-full sm:w-52 text-xs"
              >
                <SelectValue placeholder="Chọn lớp học" />
              </SelectTrigger>
              <SelectContent>
                {classList.map((cls) => (
                  <SelectItem key={cls.id} value={cls.id}>
                    {cls.name} ({cls.student_count} HV)
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          )}
          {selectedClass?.id && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-8 gap-1.5 text-xs"
              onClick={() => {
                void navigator.clipboard
                  .writeText(selectedClass.id)
                  .then(() => {
                    toast.success("Đã sao chép mã lớp học")
                  })
                  .catch(() => {
                    toast.error("Không thể sao chép mã lớp")
                  })
              }}
            >
              <Copy className="size-3.5" aria-hidden="true" />
              Sao chép mã lớp
            </Button>
          )}
        </div>
      </div>
    )
  }

  const activeTabHeading: Record<string, string> = {
    classroom: "Lớp học của tôi",
    proctoring: "Giám sát thi",
    assessments: "Đánh giá",
    roster: "Học viên",
    syllabus: "Đề cương & Tài liệu",
  }

  return (
    <div className="flex flex-col gap-6">
      {/* A. Header — Classroom-first, Minimal 2-Action Layout */}
      <header className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between border-b border-border/75 pb-5">
        <div className="space-y-1">
          <h1 className="text-2xl sm:text-[28px] font-semibold tracking-tight text-foreground">
            {activeTabHeading[activeTab] || "Lớp học của tôi"}
          </h1>
        </div>

        {(!isTeacher || isAdmin) &&
          (classList.length > 0 || activeTab !== "classroom") && (
            <div className="flex flex-wrap items-center gap-2">
              {classList.length > 0 && hasPermission("course:update") && (
                <Button
                  size="sm"
                  className="gap-1.5 h-9"
                  onClick={() => {
                    selectWorkspaceTab("classroom")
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

              {hasPermission("course:create") && (
                <Button
                  size="sm"
                  variant={classList.length > 0 ? "outline" : "default"}
                  className={`gap-1.5 h-9 ${classList.length > 0 ? "bg-surface" : ""}`}
                  onClick={() => setNewClassDialogOpen(true)}
                >
                  <Plus className="size-4" aria-hidden="true" />
                  Tạo lớp học
                </Button>
              )}
            </div>
          )}
      </header>

      {/* In-page workspace tab switcher for multi-role (ADMIN / dual TEACHER+STUDENT) users */}
      {!isPureTeacher && (
        <nav
          aria-label="Chuyển mục không gian giảng dạy"
          data-testid="teacher-inpage-tabs"
          className="flex items-center gap-1 overflow-x-auto border-b border-border/75 pb-2"
        >
          {[
            { id: "classroom", label: "Phòng học", icon: Video },
            { id: "syllabus", label: "Nội dung & Bài học", icon: BookOpen },
            { id: "roster", label: "Học viên & Điểm số", icon: Users },
            { id: "proctoring", label: "Giám sát Thi", icon: ShieldAlert },
            { id: "assessments", label: "Đánh giá & Bài tập", icon: FileText },
          ].map((item) => {
            const Icon = item.icon
            const active = activeTab === item.id
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => selectWorkspaceTab(item.id)}
                aria-current={active ? "page" : undefined}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? "bg-primary-soft text-foreground ring-1 ring-primary/35"
                    : "text-muted-foreground hover:bg-surface-secondary hover:text-foreground"
                }`}
              >
                <Icon className="size-3.5 shrink-0" aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            )
          })}
        </nav>
      )}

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
                        <FileText className="size-3" /> Xem báo cáo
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

      {/* Asymmetric Workspace: Persistent Left Class Rail (desktop) + Right Stage */}
      <div
        className={
          classList.length > 0
            ? "grid grid-cols-1 gap-6 lg:grid-cols-[264px_minmax(0,1fr)] lg:items-start"
            : "w-full min-w-0"
        }
      >
        {classList.length > 0 && (
          <aside
            aria-label="Danh sách lớp học"
            className="hidden lg:flex flex-col rounded-xl border border-border bg-card overflow-hidden lg:sticky lg:top-20"
          >
            <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3 bg-surface-secondary/50">
              <div className="flex items-center gap-2 min-w-0">
                <span className="text-xs font-medium text-foreground truncate">
                  Danh sách lớp
                </span>
                <span className="font-mono text-xs text-muted-foreground tabular-nums">
                  {classList.length}
                </span>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                className="size-7 text-muted-foreground hover:text-foreground"
                aria-label="Tạo lớp học mới"
                onClick={() => setNewClassDialogOpen(true)}
              >
                <Plus className="size-4" aria-hidden="true" />
              </Button>
            </div>

            <div className="divide-y divide-border/70 max-h-[calc(100vh-16rem)] overflow-y-auto">
              {classList.map((cls) => {
                const isSelected = cls.id === selectedClassId
                return (
                  <button
                    key={cls.id}
                    type="button"
                    aria-current={isSelected ? "true" : undefined}
                    onClick={() => {
                      setSelectedClassId(cls.id)
                      setStudentPage(1)
                    }}
                    className={`w-full text-left px-4 py-3 transition-colors border-l-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset cursor-pointer ${
                      isSelected
                        ? "bg-surface-secondary border-l-brand-amber text-foreground"
                        : "border-l-transparent text-muted-foreground hover:bg-surface-secondary/50 hover:text-foreground"
                    }`}
                  >
                    <p
                      className={`truncate text-sm ${
                        isSelected ? "font-semibold" : "font-medium"
                      }`}
                    >
                      {cls.name}
                    </p>
                    <div className="mt-1 flex items-center gap-2 text-xs text-muted-foreground">
                      <span
                        className={`size-1.5 shrink-0 rounded-full ${
                          cls.status === "PUBLISHED"
                            ? "bg-success"
                            : "bg-warning"
                        }`}
                        aria-hidden="true"
                      />
                      <span className="font-mono tabular-nums">
                        {cls.student_count} HV
                      </span>
                    </div>
                  </button>
                )
              })}
            </div>

            {selectedClass && (
              <div className="border-t border-border bg-surface-secondary/40 p-3 space-y-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  className="w-full h-8 gap-1.5 text-xs bg-card"
                  onClick={() => {
                    void navigator.clipboard
                      .writeText(selectedClass.id)
                      .then(() => {
                        toast.success("Đã sao chép mã lớp học")
                      })
                      .catch(() => {
                        toast.error("Không thể sao chép mã lớp")
                      })
                  }}
                >
                  <Copy className="size-3.5" aria-hidden="true" />
                  Sao chép mã lớp
                </Button>
                {selectedClass.status === "DRAFT" && (
                  <Button
                    type="button"
                    size="sm"
                    variant="secondary"
                    className="w-full h-8 text-xs"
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
            )}
          </aside>
        )}

        {/* Workspace Sections (driven by single TopNavbar route search tab) */}
        <Tabs
          value={activeTab}
          onValueChange={selectWorkspaceTab}
          className="w-full min-w-0"
        >
          {/* Contextual class toolbar for mobile/tablet Roster, Proctoring & Assessments tabs */}
          {(activeTab === "roster" ||
            activeTab === "proctoring" ||
            activeTab === "assessments") && (
            <div className="mt-4 lg:hidden flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border/80 bg-surface px-4 py-2.5">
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
            {classList.length === 0 ? (
              <div
                data-testid="teacher-empty-classes"
                className="p-8 border rounded-lg text-center flex flex-col items-center justify-center gap-3 my-4 bg-surface"
              >
                <GraduationCap className="h-10 w-10 text-muted-foreground" />
                <h2 className="text-xl font-semibold">
                  Chưa có Lớp học được phân công
                </h2>
                <p className="text-sm text-muted-foreground max-w-md">
                  Hiện bạn chưa có lớp học nào đang hoạt động. Tạo lớp học mới
                  để giao đề cương, bài kiểm tra và chia sẻ mã lớp cho học viên.
                </p>
                <div className="flex flex-wrap items-center justify-center gap-2 pt-2">
                  <Button
                    size="sm"
                    className="gap-1.5"
                    onClick={() => setNewClassDialogOpen(true)}
                  >
                    <Plus className="size-4" /> Tạo lớp học
                  </Button>
                </div>
              </div>
            ) : (
              <OnlineClassroomHub
                classList={classList}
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
                  setSelectedAuthorLessonId("")
                  selectWorkspaceTab(targetTab)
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
                onConsumeCreateDialogTrigger={() =>
                  setClassroomDialogTrigger(null)
                }
              />
            )}
          </TabsContent>

          {/* ============================================================== */}
          {/* TAB: LIVE EXAM PROCTORING & INDIVIDUAL STUDENT INSPECTOR       */}
          {/* ============================================================== */}
          <TabsContent value="proctoring" className="mt-6 space-y-4">
            {renderClassContextBar()}
            {!selectedClassId ? (
              <Card className="border-dashed p-8 text-center space-y-2">
                <ShieldAlert className="size-8 mx-auto text-muted-foreground" />
                <h3 className="text-sm font-semibold text-foreground">
                  Chưa có lớp học nào để giám sát thi
                </h3>
                <p className="text-xs text-muted-foreground">
                  Hãy tạo hoặc chọn một lớp học để theo dõi sinh viên đang làm
                  bài thi trực tiếp.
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
            <div>
              <BackNavButton
                label="Quay lại lớp học của tôi"
                onClick={() => selectWorkspaceTab("classroom")}
              />
            </div>
            {classList.length === 0 ? (
              <Card className="border-dashed p-8 text-center space-y-2">
                <Users className="size-8 mx-auto text-muted-foreground" />
                <h3 className="text-sm font-semibold text-foreground">
                  Chưa có lớp học nào để xem danh sách học viên
                </h3>
                <p className="text-xs text-muted-foreground">
                  Hãy tạo lớp học mới để theo dõi danh sách và tiến độ học viên
                  theo từng lớp.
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
                      className="flex lg:hidden flex-wrap items-center gap-1.5 border-0 p-0 m-0"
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

                {isStudentsError ? (
                  <Card className="border-border">
                    <ErrorStateCard
                      title="Không thể tải danh sách học viên"
                      message="Đã xảy ra lỗi khi tải tiến độ và kết quả của lớp học này."
                      onRetry={() => void refetchStudents()}
                      testId="teacher-roster-error"
                    />
                  </Card>
                ) : isCompactRoster ? (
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
                          {formatMonitoringSummary(
                            student.monitoring_signal_summary,
                          ) && (
                            <div className="text-xs">
                              <Badge variant="secondary" className="text-xs">
                                {formatMonitoringSummary(
                                  student.monitoring_signal_summary,
                                )}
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
                                {formatMonitoringSummary(
                                  student.monitoring_signal_summary,
                                ) ? (
                                  <Badge
                                    variant="secondary"
                                    className="text-xs"
                                  >
                                    {formatMonitoringSummary(
                                      student.monitoring_signal_summary,
                                    )}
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
                              Không tìm thấy người học nào khớp với tiêu chí
                              lọc.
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
                        onClick={() =>
                          setStudentPage((p) => Math.max(1, p - 1))
                        }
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
          {/* TAB 5: CLASS-SCOPED SYLLABUS & MATERIALS AUTHORING             */}
          {/* ============================================================== */}
          <TabsContent
            value="syllabus"
            data-testid="teacher-class-syllabus"
            className="flex flex-col gap-5 mt-6"
          >
            <div>
              <BackNavButton
                label="Quay lại lớp học của tôi"
                onClick={() => selectWorkspaceTab("classroom")}
              />
            </div>
            {renderClassContextBar()}
            {!selectedClass || !authorCourseId ? (
              <Card className="border-dashed p-8 text-center space-y-2">
                <BookOpen className="size-8 mx-auto text-muted-foreground" />
                <h3 className="text-sm font-semibold text-foreground">
                  Chưa có lớp học nào để biên soạn đề cương
                </h3>
                <p className="text-xs text-muted-foreground">
                  Hãy tạo một lớp học mới để thêm bài học, tài liệu và video cho
                  lớp.
                </p>
              </Card>
            ) : (
              <div className="space-y-4">
                <Card className="border-primary/30 bg-card">
                  <CardHeader className="pb-3 border-b border-border/50">
                    <CardTitle className="text-base font-semibold flex items-center gap-2">
                      <Layers className="size-4 text-primary" />
                      Biên soạn Đề cương &amp; Tài liệu:{" "}
                      {selectedClass?.name || ""}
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
                              if (
                                !newLessonTitle.trim() &&
                                hasExistingLessons
                              ) {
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

                        {/* Video URL / external link inputs above Create Lesson & Upload buttons */}
                        <div className="space-y-2 border-t border-border/70 pt-3">
                          <Label className="text-xs font-medium flex items-center gap-1.5">
                            <Video
                              className="size-3.5 text-primary"
                              aria-hidden="true"
                            />
                            Đính kèm Video / Liên kết bên ngoài (tùy chọn)
                          </Label>
                          <Input
                            aria-label="Tiêu đề video"
                            placeholder="Tiêu đề video hoặc liên kết (tùy chọn)"
                            value={newVideoTitle}
                            onChange={(e) => setNewVideoTitle(e.target.value)}
                            className="h-9 text-xs"
                          />
                          <div className="flex flex-col sm:flex-row sm:items-center gap-2">
                            <Input
                              aria-label="Đường dẫn lưu trữ hoặc URL video"
                              placeholder="URL YouTube, Google Drive, MP4 hoặc liên kết bên ngoài"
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
                                !newVideoPath.trim() ||
                                attachVideoMutation.isPending
                              }
                              onClick={() => attachVideoMutation.mutate()}
                            >
                              <Video className="size-3.5" aria-hidden="true" />
                              Đính kèm
                            </Button>
                          </div>
                          <input
                            ref={uploadVideoInputRef}
                            type="file"
                            accept=".mp4,.webm,.mov,.ogg"
                            aria-label="Chọn tệp video để tải lên"
                            onChange={(e) => {
                              const file = e.target.files?.[0] || null
                              setUploadVideoFile(file)
                              if (file) {
                                uploadVideoMutation.mutate(file)
                              }
                            }}
                            className="hidden"
                          />
                          <div className="flex items-center gap-2">
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="h-8 text-xs gap-1.5"
                              disabled={uploadVideoMutation.isPending}
                              onClick={() =>
                                uploadVideoInputRef.current?.click()
                              }
                            >
                              {uploadVideoMutation.isPending ? (
                                <>
                                  <Loader2
                                    className="size-3.5 animate-spin"
                                    aria-hidden="true"
                                  />
                                  Đang tải video...
                                </>
                              ) : (
                                <>
                                  <Upload
                                    className="size-3.5"
                                    aria-hidden="true"
                                  />
                                  Tải tệp video (MP4/WEBM/MOV/OGG)
                                </>
                              )}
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
                                <Upload
                                  className="size-3.5"
                                  aria-hidden="true"
                                />{" "}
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
                                Lớp học này chưa có bài học nào.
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
                                        disabled={
                                          deleteLessonMutation.isPending
                                        }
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
                                    className="flex items-center justify-between gap-2 text-xs text-muted-foreground bg-secondary/40 rounded px-2.5 py-1.5"
                                  >
                                    <span className="truncate">
                                      {vid.title} — {vid.storage_path}
                                    </span>
                                    <Button
                                      variant="ghost"
                                      size="icon"
                                      aria-label={`Xóa video ${vid.title}`}
                                      className="size-7 text-destructive shrink-0"
                                      disabled={deleteVideoMutation.isPending}
                                      onClick={() =>
                                        deleteVideoMutation.mutate(vid.id)
                                      }
                                    >
                                      <Trash2 className="size-3.5" />
                                    </Button>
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
          {/* TAB 6: SIMPLIFIED ASSESSMENT CREATOR                           */}
          {/* ============================================================== */}
          <TabsContent value="assessments" className="flex flex-col gap-6 mt-6">
            {renderClassContextBar()}
            <AssessmentCreatorPanel
              courseId={currentCourseId}
              courseTitle={selectedClass?.name || ""}
              classId={selectedClassId}
              className={selectedClass?.name || ""}
              assessments={classAssessmentsData?.items ?? []}
              onAssessmentCreated={() => {
                void refetchAssessments()
              }}
              onAssessmentDeleted={() => {
                void refetchAssessments()
              }}
            />
          </TabsContent>
        </Tabs>
      </div>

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
                          <div className="flex items-center gap-2 shrink-0">
                            <Badge
                              variant={att.passed ? "default" : "destructive"}
                            >
                              {att.passed ? "Đạt" : "Chưa đạt"}
                            </Badge>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              className="h-7 px-2 text-[11px] gap-1"
                              onClick={() =>
                                setReviewAttempt({
                                  attemptId: att.attempt_id,
                                  studentName:
                                    selectedStudentDetail.student_name ||
                                    selectedStudentDetail.student_email,
                                  assessmentTitle: att.assessment_title,
                                })
                              }
                            >
                              <Eye className="size-3" aria-hidden="true" />
                              Xem bài làm
                            </Button>
                          </div>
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
                                <FileText className="size-3" /> Xem báo cáo
                              </Button>
                            </div>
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
              <Eye className="size-5 text-primary" aria-hidden="true" />
              Chi tiết Phiên quan sát &amp; Tóm tắt hỗ trợ
            </SheetTitle>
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

      <TeacherAttemptReviewDialog
        open={Boolean(reviewAttempt)}
        onOpenChange={(open) => {
          if (!open) setReviewAttempt(null)
        }}
        attemptId={reviewAttempt?.attemptId ?? null}
        studentName={reviewAttempt?.studentName}
        assessmentTitle={reviewAttempt?.assessmentTitle}
      />

      {sharedCourseAndClassDialogs}
    </div>
  )
}
export default TeacherDashboardPage
