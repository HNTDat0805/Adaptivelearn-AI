import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link, useNavigate } from "@tanstack/react-router"
import {
  ArrowLeft,
  BookOpen,
  Calendar,
  CalendarClock,
  Check,
  Clock,
  Copy,
  Edit3,
  ExternalLink,
  History,
  Info,
  Play,
  Plus,
  Settings2,
  Trash2,
  Users,
  Video,
  XCircle,
} from "lucide-react"
import { useEffect, useState } from "react"
import { toast } from "sonner"
import type { CourseResponse } from "@/client"
import {
  ClassroomService,
  type ClassroomSessionItem,
} from "@/client/classroomService"
import { type TeacherClassItem, TeacherService } from "@/client/teacherService"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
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
import { Skeleton } from "@/components/ui/skeleton"
import { getApiErrorMessage } from "@/utils"

interface OnlineClassroomHubProps {
  classList: TeacherClassItem[]
  courses?: CourseResponse[]
  selectedClassId: string
  detailClassId: string | null
  onChangeDetailClassId: (classId: string | null) => void
  onSelectClass: (classId: string) => void
  onManageClass: (classId: string, targetTab: "courses" | "roster") => void
  onCreateClassForCourse?: (courseId: string) => void
  onOpenCourseDetail?: (courseId: string) => void
  onToggleClassPublish: (params: {
    classId: string
    status: "PUBLISHED" | "DRAFT"
  }) => void
  isTogglingClassPublish: boolean
  onDeleteClass?: (classId: string) => Promise<void>
  isDeletingClass?: boolean
  createDialogTriggerMode: {
    mode: "instant" | "schedule" | null
    classId?: string
    nonce: number
  } | null
}

function getInviteLink(sessionId: string): string {
  if (typeof window !== "undefined") {
    return `${window.location.origin}/classroom/${sessionId}`
  }
  return `/classroom/${sessionId}`
}

function formatSessionDateTime(iso?: string | null): string {
  if (!iso) return "—"
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return "—"
  return dt.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  })
}

function toDatetimeLocalValue(iso?: string | null): string {
  if (!iso) return ""
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) return ""
  const pad = (n: number) => String(n).padStart(2, "0")
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`
}

function getSessionStatusBadge(status: string) {
  switch (status) {
    case "LIVE":
      return (
        <Badge className="bg-primary text-primary-foreground text-[11px]">
          Đang diễn ra
        </Badge>
      )
    case "LOBBY":
      return (
        <Badge
          variant="outline"
          className="border-primary/40 bg-primary-soft text-primary text-[11px]"
        >
          Phòng chờ đang mở
        </Badge>
      )
    case "SCHEDULED":
      return (
        <Badge variant="secondary" className="text-[11px]">
          Đã lên lịch
        </Badge>
      )
    case "ENDED":
      return (
        <Badge variant="outline" className="text-muted-foreground text-[11px]">
          Đã kết thúc
        </Badge>
      )
    case "CANCELLED":
      return (
        <Badge variant="outline" className="text-destructive text-[11px]">
          Đã hủy
        </Badge>
      )
    default:
      return (
        <Badge variant="outline" className="text-[11px]">
          {status}
        </Badge>
      )
  }
}

export function OnlineClassroomHub({
  classList,
  courses = [],
  selectedClassId,
  detailClassId,
  onChangeDetailClassId,
  onSelectClass,
  onManageClass,
  onCreateClassForCourse,
  onOpenCourseDetail,
  onToggleClassPublish,
  isTogglingClassPublish,
  onDeleteClass,
  isDeletingClass = false,
  createDialogTriggerMode,
}: OnlineClassroomHubProps) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  const detailClass = detailClassId
    ? (classList.find((c) => c.id === detailClassId) ?? null)
    : null

  const { data: detailRosterData, isLoading: isDetailRosterLoading } = useQuery(
    {
      queryKey: ["teacherClassDetailRoster", detailClass?.id],
      queryFn: () => TeacherService.getClassStudents(detailClass!.id, 1, 6, ""),
      enabled: Boolean(detailClass?.id),
    },
  )

  // Session list query
  const {
    data: sessionsResponse,
    isLoading: isSessionsLoading,
    isError: isSessionsError,
    refetch: refetchSessions,
  } = useQuery({
    queryKey: ["classroomSessions", "teacher"],
    queryFn: () => ClassroomService.listSessions({ scope: "teacher" }),
  })

  const allSessions = sessionsResponse?.items ?? []
  const liveSessions = allSessions.filter(
    (s) => s.status === "LIVE" || s.status === "LOBBY",
  )
  const upcomingSessions = allSessions.filter((s) => s.status === "SCHEDULED")
  const historySessions = allSessions.filter(
    (s) => s.status === "ENDED" || s.status === "CANCELLED",
  )

  // Modal state
  const [createModalOpen, setCreateModalOpen] = useState(false)
  const [createMode, setCreateMode] = useState<"instant" | "schedule">(
    "instant",
  )
  const [formClassId, setFormClassId] = useState("")
  const [formTitle, setFormTitle] = useState("")
  const [formDesc, setFormDesc] = useState("")
  const [formScheduledAt, setFormScheduledAt] = useState("")
  const [formAllowMic, setFormAllowMic] = useState(true)
  const [formAllowCamera, setFormAllowCamera] = useState(true)
  const [formAllowScreenShare, setFormAllowScreenShare] = useState(false)

  const [detailSession, setDetailSession] =
    useState<ClassroomSessionItem | null>(null)
  const [editingSession, setEditingSession] =
    useState<ClassroomSessionItem | null>(null)
  const [editTitle, setEditTitle] = useState("")
  const [editDesc, setEditDesc] = useState("")
  const [editScheduledAt, setEditScheduledAt] = useState("")
  const [editAllowMic, setEditAllowMic] = useState(true)
  const [editAllowCamera, setEditAllowCamera] = useState(true)
  const [editAllowScreenShare, setEditAllowScreenShare] = useState(false)
  const [showHistory, setShowHistory] = useState(false)
  const [lastTriggeredNonce, setLastTriggeredNonce] = useState(0)
  const [courseFilterId, setCourseFilterId] = useState<string>("ALL")
  const [deletingSession, setDeletingSession] =
    useState<ClassroomSessionItem | null>(null)
  const [deletingClass, setDeletingClass] = useState<TeacherClassItem | null>(
    null,
  )

  const openCreateModal = (
    mode: "instant" | "schedule",
    explicitClassId?: string,
  ) => {
    setCreateMode(mode)
    setFormClassId(explicitClassId || selectedClassId || classList[0]?.id || "")
    setFormTitle("")
    setFormDesc("")
    if (mode === "schedule") {
      const nextHour = new Date(Date.now() + 60 * 60 * 1000)
      nextHour.setMinutes(0, 0, 0)
      setFormScheduledAt(toDatetimeLocalValue(nextHour.toISOString()))
    } else {
      setFormScheduledAt("")
    }
    setFormAllowMic(true)
    setFormAllowCamera(true)
    setFormAllowScreenShare(false)
    setCreateModalOpen(true)
  }

  useEffect(() => {
    if (
      createDialogTriggerMode?.mode &&
      createDialogTriggerMode.nonce > lastTriggeredNonce
    ) {
      setLastTriggeredNonce(createDialogTriggerMode.nonce)
      setCreateMode(createDialogTriggerMode.mode)
      setFormClassId(
        createDialogTriggerMode.classId ||
          selectedClassId ||
          classList[0]?.id ||
          "",
      )
      setFormTitle("")
      setFormDesc("")
      if (createDialogTriggerMode.mode === "schedule") {
        const nextHour = new Date(Date.now() + 60 * 60 * 1000)
        nextHour.setMinutes(0, 0, 0)
        setFormScheduledAt(toDatetimeLocalValue(nextHour.toISOString()))
      } else {
        setFormScheduledAt("")
      }
      setFormAllowMic(true)
      setFormAllowCamera(true)
      setFormAllowScreenShare(false)
      setCreateModalOpen(true)
    }
  }, [createDialogTriggerMode, lastTriggeredNonce, selectedClassId, classList])

  const copyInvite = async (session: ClassroomSessionItem) => {
    const link = getInviteLink(session.id)
    try {
      await navigator.clipboard?.writeText(link)
      toast.success(
        `Đã sao chép liên kết mời phòng "${session.title}" (Mã: ${session.room_code})`,
      )
    } catch {
      toast.info(`Liên kết phòng: ${link}`)
    }
  }

  const createSessionMutation = useMutation({
    mutationFn: async () => {
      const targetClassId = formClassId || selectedClassId || classList[0]?.id
      if (!targetClassId) {
        throw new Error("Vui lòng chọn lớp học trước khi tạo phòng.")
      }
      const scheduledIso =
        createMode === "schedule" && formScheduledAt
          ? new Date(formScheduledAt).toISOString()
          : null
      return ClassroomService.createSession({
        class_id: targetClassId,
        title: formTitle.trim() || null,
        description: formDesc.trim() || null,
        room_mode: "WEBRTC_P2P_MESH",
        scheduled_start_at: scheduledIso,
        start_immediately: createMode === "instant",
        allow_student_mic: formAllowMic,
        allow_student_camera: formAllowCamera,
        allow_screen_share: formAllowScreenShare,
      })
    },
    onSuccess: (created) => {
      setCreateModalOpen(false)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
      if (created.status === "LIVE" || created.status === "LOBBY") {
        toast.success(`Đã mở phòng học "${created.title}"`)
        void navigate({
          to: "/classroom/$sessionId",
          params: { sessionId: created.id },
        })
      } else {
        toast.success(`Đã lên lịch buổi học "${created.title}"`)
      }
    },
    onError: (err: unknown) => {
      toast.error(getApiErrorMessage(err, "Không thể tạo buổi học trực tuyến."))
    },
  })

  const quickStartClassMutation = useMutation({
    mutationFn: async (cls: TeacherClassItem) => {
      const existing = cls.next_or_active_session
      if (
        existing &&
        (existing.status === "LIVE" ||
          existing.status === "LOBBY" ||
          existing.status === "SCHEDULED")
      ) {
        if (existing.status === "SCHEDULED") {
          return ClassroomService.startSession(existing.id)
        }
        return ClassroomService.getSessionDetail(existing.id)
      }
      return ClassroomService.createSession({
        class_id: cls.id,
        title: `Buổi học trực tuyến — ${cls.name}`,
        room_mode: "WEBRTC_P2P_MESH",
        start_immediately: true,
        allow_student_mic: true,
        allow_student_camera: true,
        allow_screen_share: false,
      })
    },
    onSuccess: (session) => {
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
      void navigate({
        to: "/classroom/$sessionId",
        params: { sessionId: session.id },
      })
    },
    onError: (err: unknown) =>
      toast.error(
        getApiErrorMessage(err, "Không thể bắt đầu buổi học cho lớp này."),
      ),
  })

  const startSessionMutation = useMutation({
    mutationFn: (sessionId: string) => ClassroomService.startSession(sessionId),
    onSuccess: (started) => {
      toast.success(`Đã bắt đầu buổi học "${started.title}"`)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
      void navigate({
        to: "/classroom/$sessionId",
        params: { sessionId: started.id },
      })
    },
    onError: (err: unknown) =>
      toast.error(getApiErrorMessage(err, "Không thể bắt đầu buổi học.")),
  })

  const updateSessionMutation = useMutation({
    mutationFn: async () => {
      if (!editingSession) return null
      return ClassroomService.updateSession(editingSession.id, {
        title: editTitle.trim() || undefined,
        description: editDesc.trim() || null,
        scheduled_start_at: editScheduledAt
          ? new Date(editScheduledAt).toISOString()
          : undefined,
        allow_student_mic: editAllowMic,
        allow_student_camera: editAllowCamera,
        allow_screen_share: editAllowScreenShare,
      })
    },
    onSuccess: () => {
      toast.success("Đã cập nhật lịch buổi học")
      setEditingSession(null)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
    },
    onError: (err: unknown) =>
      toast.error(getApiErrorMessage(err, "Không thể cập nhật buổi học.")),
  })

  const cancelSessionMutation = useMutation({
    mutationFn: (sessionId: string) =>
      ClassroomService.cancelSession(sessionId),
    onSuccess: () => {
      toast.success("Đã hủy buổi học")
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
    },
    onError: (err: unknown) =>
      toast.error(getApiErrorMessage(err, "Không thể hủy buổi học.")),
  })

  const endSessionMutation = useMutation({
    mutationFn: (sessionId: string) => ClassroomService.endSession(sessionId),
    onSuccess: () => {
      toast.success("Đã kết thúc buổi học")
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
    },
    onError: (err: unknown) =>
      toast.error(getApiErrorMessage(err, "Không thể kết thúc buổi học.")),
  })

  const deleteSessionMutation = useMutation({
    mutationFn: (sessionId: string) =>
      ClassroomService.deleteSession(sessionId),
    onSuccess: () => {
      toast.success("Đã xóa phòng học trực tuyến")
      setDeletingSession(null)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      queryClient.invalidateQueries({ queryKey: ["teacherClasses"] })
    },
    onError: (err: unknown) =>
      toast.error(
        getApiErrorMessage(err, "Không thể xóa phòng học trực tuyến."),
      ),
  })

  const mergedCoursesMap = new Map<
    string,
    {
      courseId: string
      courseTitle: string
      courseStatus?: string
      classes: TeacherClassItem[]
    }
  >()
  for (const course of courses) {
    mergedCoursesMap.set(course.id, {
      courseId: course.id,
      courseTitle: course.title,
      courseStatus: course.status,
      classes: [],
    })
  }
  for (const cls of classList) {
    const existing = mergedCoursesMap.get(cls.course_id)
    if (existing) {
      existing.classes.push(cls)
    } else {
      mergedCoursesMap.set(cls.course_id, {
        courseId: cls.course_id,
        courseTitle: cls.course_title,
        classes: [cls],
      })
    }
  }

  const allCourseGroups = Array.from(mergedCoursesMap.values())
  const distinctCourses = allCourseGroups.map((g) => ({
    courseId: g.courseId,
    courseTitle: g.courseTitle,
  }))

  useEffect(() => {
    if (
      courseFilterId !== "ALL" &&
      !allCourseGroups.some((g) => g.courseId === courseFilterId)
    ) {
      setCourseFilterId("ALL")
    }
  }, [allCourseGroups, courseFilterId])

  const filteredClassList =
    courseFilterId === "ALL"
      ? classList
      : classList.filter((cls) => cls.course_id === courseFilterId)
  const groupedClasses =
    courseFilterId === "ALL"
      ? allCourseGroups
      : allCourseGroups.filter((g) => g.courseId === courseFilterId)

  const detailClassSessions = detailClass
    ? allSessions.filter((s) => s.class_id === detailClass.id)
    : []
  const detailLiveSession = detailClassSessions.find(
    (s) => s.status === "LIVE" || s.status === "LOBBY",
  )

  return (
    <div className="space-y-8 min-w-0">
      {detailClass ? (
        <section
          aria-label="Chi tiết lớp học"
          data-testid="teacher-class-detail"
          className="space-y-6"
        >
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between border-b border-border pb-4">
            <div className="space-y-1.5 min-w-0">
              <Button
                variant="ghost"
                size="sm"
                className="h-7 px-2 -ml-2 gap-1 text-xs text-muted-foreground hover:text-foreground"
                onClick={() => onChangeDetailClassId(null)}
              >
                <ArrowLeft className="size-3.5" aria-hidden="true" />
                Quay lại
              </Button>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-xl font-bold tracking-tight text-foreground truncate">
                  {detailClass.name}
                </h2>
                <Badge
                  variant={
                    detailClass.status === "PUBLISHED" ? "outline" : "secondary"
                  }
                  className={
                    detailClass.status === "PUBLISHED"
                      ? "text-[11px] border-primary/35 text-primary bg-primary-soft"
                      : "text-[11px]"
                  }
                >
                  {detailClass.status === "PUBLISHED" ? "Đang mở" : "Bản nháp"}
                </Badge>
              </div>
              {detailClass.description && (
                <p className="text-xs text-muted-foreground">
                  {detailClass.description}
                </p>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {detailLiveSession && (
                <Link
                  to="/classroom/$sessionId"
                  params={{ sessionId: detailLiveSession.id }}
                >
                  <Button size="sm" className="gap-1.5 text-xs">
                    <Video className="size-3.5" aria-hidden="true" />
                    Tham gia phòng học
                  </Button>
                </Link>
              )}
              <Button
                size="sm"
                variant={detailLiveSession ? "outline" : "default"}
                className="gap-1.5 text-xs"
                onClick={() => openCreateModal("instant", detailClass.id)}
              >
                <Plus className="size-3.5" aria-hidden="true" />
                Tạo buổi học
              </Button>
              {onDeleteClass && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="gap-1.5 text-xs text-destructive hover:text-destructive border-destructive/30 hover:bg-destructive/10"
                  aria-label={`Xóa lớp ${detailClass.name}`}
                  onClick={() => setDeletingClass(detailClass)}
                >
                  <Trash2 className="size-3.5" aria-hidden="true" />
                  Xóa lớp
                </Button>
              )}
            </div>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card className="p-4 space-y-3 bg-surface shadow-none">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-foreground">
                  Thông tin lớp &amp; Khóa học liên kết
                </h3>
                {detailClass.status === "DRAFT" && (
                  <Button
                    size="sm"
                    variant="secondary"
                    className="h-7 text-xs gap-1"
                    disabled={isTogglingClassPublish}
                    onClick={() =>
                      onToggleClassPublish({
                        classId: detailClass.id,
                        status: "PUBLISHED",
                      })
                    }
                  >
                    <Check className="size-3" aria-hidden="true" />
                    Mở ghi danh
                  </Button>
                )}
              </div>
              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2 rounded-lg bg-muted/50 px-3 py-2">
                  <span className="text-muted-foreground">Mã lớp học:</span>
                  <button
                    type="button"
                    className="inline-flex items-center gap-1.5 font-mono text-foreground hover:text-primary transition-colors"
                    onClick={() => {
                      navigator.clipboard?.writeText(detailClass.id)
                      toast.success(`Đã sao chép mã lớp ${detailClass.name}`)
                    }}
                  >
                    <span>{detailClass.id}</span>
                    <Copy className="size-3.5" aria-hidden="true" />
                  </button>
                </div>
                <div className="flex items-center justify-between gap-2 rounded-lg border border-border/70 px-3 py-2">
                  <span className="text-muted-foreground flex items-center gap-1.5">
                    <BookOpen className="size-3.5 text-primary" />
                    Khóa học:
                  </span>
                  <span className="font-medium text-foreground text-right truncate">
                    {detailClass.course_title}
                  </span>
                </div>
              </div>
              <div className="pt-1 flex flex-wrap items-center gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  className="text-xs h-8 gap-1.5"
                  onClick={() => onManageClass(detailClass.id, "courses")}
                >
                  <BookOpen className="size-3.5" aria-hidden="true" />
                  Quản lý khóa học &amp; bài học
                </Button>
              </div>
            </Card>

            <Card className="p-4 space-y-3 bg-surface shadow-none">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-foreground">
                  Danh sách học viên ({detailClass.student_count})
                </h3>
                <Button
                  size="sm"
                  variant="ghost"
                  className="h-7 text-xs text-primary"
                  onClick={() => onManageClass(detailClass.id, "roster")}
                >
                  Xem toàn bộ
                </Button>
              </div>
              {isDetailRosterLoading ? (
                <Skeleton className="h-24 w-full" />
              ) : (detailRosterData?.items?.length ?? 0) === 0 ? (
                <p className="text-xs text-muted-foreground py-4">
                  Chưa có học viên nào ghi danh. Chia sẻ mã lớp để học viên tự
                  tham gia.
                </p>
              ) : (
                <div className="divide-y divide-border/70">
                  {detailRosterData?.items.map((stu) => (
                    <div
                      key={stu.student_id}
                      className="flex items-center justify-between gap-2 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="font-medium text-foreground truncate">
                          {stu.student_name}
                        </p>
                        <p className="text-[11px] text-muted-foreground truncate">
                          {stu.student_email}
                        </p>
                      </div>
                      <span className="font-mono text-[11px] text-muted-foreground shrink-0">
                        {Math.round(stu.progress_percent)}%
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>

          <Card className="p-4 space-y-3 bg-surface shadow-none">
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-foreground">
                Buổi học trực tuyến của lớp ({detailClassSessions.length})
              </h3>
              <Button
                size="sm"
                variant="outline"
                className="h-8 text-xs gap-1.5"
                onClick={() => openCreateModal("schedule", detailClass.id)}
              >
                <CalendarClock className="size-3.5" aria-hidden="true" />
                Lên lịch buổi học
              </Button>
            </div>
            {detailClassSessions.length === 0 ? (
              <p className="text-xs text-muted-foreground py-4">
                Lớp này chưa có buổi học trực tuyến nào. Nhấn &ldquo;Tạo buổi
                học&rdquo; hoặc &ldquo;Lên lịch buổi học&rdquo; để bắt đầu.
              </p>
            ) : (
              <div className="divide-y divide-border/70">
                {detailClassSessions.map((session) => (
                  <div
                    key={session.id}
                    className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                  >
                    <div className="space-y-0.5 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        {getSessionStatusBadge(session.status)}
                        <span className="font-mono text-[11px] text-muted-foreground">
                          {session.room_code}
                        </span>
                      </div>
                      <p className="text-sm font-medium text-foreground truncate">
                        {session.title}
                      </p>
                      <p className="text-[11px] text-muted-foreground">
                        {formatSessionDateTime(
                          session.scheduled_start_at ||
                            session.started_at ||
                            session.created_at,
                        )}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 shrink-0">
                      {(session.status === "LIVE" ||
                        session.status === "LOBBY") && (
                        <Link
                          to="/classroom/$sessionId"
                          params={{ sessionId: session.id }}
                        >
                          <Button size="sm" className="h-8 text-xs gap-1">
                            <ExternalLink
                              className="size-3"
                              aria-hidden="true"
                            />
                            Tham gia phòng học
                          </Button>
                        </Link>
                      )}
                      {session.status === "SCHEDULED" && (
                        <Button
                          size="sm"
                          className="h-8 text-xs gap-1"
                          disabled={startSessionMutation.isPending}
                          onClick={() =>
                            startSessionMutation.mutate(session.id)
                          }
                        >
                          <Play className="size-3" aria-hidden="true" />
                          Bắt đầu ngay
                        </Button>
                      )}
                      {session.caller_can_manage && (
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-8 text-xs gap-1 text-destructive hover:text-destructive"
                          aria-label={`Xóa phòng ${session.title}`}
                          onClick={() => setDeletingSession(session)}
                        >
                          <Trash2 className="size-3.5" aria-hidden="true" />
                          Xóa
                        </Button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </section>
      ) : (
        <>
          {/* ================================================================== */}
          {/* B. LIVE / LOBBY ONLINE CLASSROOMS (SHOWN ONLY WHEN OPEN)           */}
          {/* ================================================================== */}
          {(isSessionsLoading ||
            isSessionsError ||
            liveSessions.length > 0) && (
            <section aria-label="Phòng học trực tuyến" className="space-y-3">
              {isSessionsLoading ? (
                <Skeleton className="h-20 w-full rounded-xl" />
              ) : isSessionsError ? (
                <Card className="p-4 flex items-center justify-between gap-3 text-xs text-destructive bg-surface">
                  <span>Không thể tải danh sách phòng học trực tuyến.</span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => refetchSessions()}
                  >
                    Thử lại
                  </Button>
                </Card>
              ) : (
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h2 className="text-base sm:text-lg font-semibold tracking-tight text-foreground">
                      Phòng học đang mở ({liveSessions.length})
                    </h2>
                  </div>
                  <div className="grid gap-3 md:grid-cols-2">
                    {liveSessions.map((session) => (
                      <div
                        key={session.id}
                        data-testid={`live-room-${session.id}`}
                        className="flex flex-col justify-between gap-3 rounded-xl border border-primary/30 bg-primary-soft/35 p-4"
                      >
                        <div className="space-y-1">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            {getSessionStatusBadge(session.status)}
                            <span className="font-mono text-[11px] text-muted-foreground">
                              {session.room_code}
                            </span>
                          </div>
                          <p className="font-semibold text-sm text-foreground">
                            {session.title}
                          </p>
                          <p className="text-xs text-muted-foreground">
                            {session.class_name} · {session.course_title}
                          </p>
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                          <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                            <Users className="size-3.5" aria-hidden="true" />
                            {session.active_participants_count} đang tham gia
                          </span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Button
                              size="sm"
                              variant="outline"
                              className="h-8 text-xs gap-1 bg-surface"
                              onClick={() => copyInvite(session)}
                            >
                              <Copy className="size-3" aria-hidden="true" />
                              Sao chép mời
                            </Button>
                            {session.caller_can_manage && (
                              <>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  className="h-8 text-xs text-destructive hover:text-destructive"
                                  disabled={endSessionMutation.isPending}
                                  onClick={() =>
                                    endSessionMutation.mutate(session.id)
                                  }
                                >
                                  Kết thúc
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  className="h-8 px-2 text-xs text-destructive hover:text-destructive"
                                  aria-label={`Xóa phòng ${session.title}`}
                                  onClick={() => setDeletingSession(session)}
                                >
                                  <Trash2
                                    className="size-3.5"
                                    aria-hidden="true"
                                  />
                                </Button>
                              </>
                            )}
                            <Link
                              to="/classroom/$sessionId"
                              params={{ sessionId: session.id }}
                            >
                              <Button size="sm" className="h-8 text-xs gap-1">
                                <ExternalLink
                                  className="size-3"
                                  aria-hidden="true"
                                />
                                Tham gia phòng
                              </Button>
                            </Link>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          )}

          {/* ================================================================== */}
          {/* C. MY COURSES & CLASSES (GROUPED BY COURSE / SUBJECT)              */}
          {/* ================================================================== */}
          <section aria-label="Danh sách lớp học của tôi" className="space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-base sm:text-lg font-semibold tracking-tight text-foreground">
                  {allCourseGroups.length > 0 && classList.length === 0
                    ? `Khóa học & Lớp học của bạn (${allCourseGroups.length} khóa · 0 lớp)`
                    : `Lớp học của bạn (${filteredClassList.length})`}
                </h2>
              </div>
              <div className="flex flex-wrap items-center gap-2 self-start sm:self-auto">
                {distinctCourses.length > 1 && (
                  <Select
                    value={courseFilterId}
                    onValueChange={setCourseFilterId}
                  >
                    <SelectTrigger
                      aria-label="Lọc lớp theo khóa học"
                      className="h-9 w-[210px] bg-surface text-xs"
                    >
                      <SelectValue placeholder="Tất cả khóa/môn học" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="ALL">
                        Tất cả khóa/môn học ({distinctCourses.length})
                      </SelectItem>
                      {distinctCourses.map((c) => (
                        <SelectItem key={c.courseId} value={c.courseId}>
                          {c.courseTitle}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              </div>
            </div>

            <div className="space-y-6">
              {groupedClasses.map((group) => (
                <div
                  key={group.courseId}
                  data-testid={`course-class-group-${group.courseId}`}
                  className="space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-2">
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <BookOpen
                        className="size-4 text-primary shrink-0"
                        aria-hidden="true"
                      />
                      <h3 className="text-sm font-semibold text-foreground truncate">
                        Khóa/Môn: {group.courseTitle}
                      </h3>
                      {group.courseStatus && (
                        <Badge
                          variant={
                            group.courseStatus === "PUBLISHED"
                              ? "outline"
                              : "secondary"
                          }
                          className={
                            group.courseStatus === "PUBLISHED"
                              ? "text-[11px] border-primary/35 text-primary bg-primary-soft"
                              : "text-[11px]"
                          }
                        >
                          {group.courseStatus === "PUBLISHED"
                            ? "Đã xuất bản"
                            : "Bản nháp"}
                        </Badge>
                      )}
                      <Badge variant="secondary" className="text-[11px]">
                        {group.classes.length} lớp
                      </Badge>
                    </div>

                    {onOpenCourseDetail && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="h-8 px-2.5 text-xs gap-1.5 text-muted-foreground hover:text-foreground"
                        onClick={() => onOpenCourseDetail(group.courseId)}
                      >
                        <BookOpen className="size-3.5" aria-hidden="true" />
                        Biên soạn nội dung
                      </Button>
                    )}
                  </div>

                  {group.classes.length === 0 ? (
                    <div
                      data-testid={`course-empty-classes-${group.courseId}`}
                      className="flex flex-col gap-3 rounded-xl border border-dashed border-border bg-surface/60 p-4 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="space-y-0.5">
                        <p className="text-sm font-medium text-foreground">
                          Chưa có lớp học nào thuộc khóa {group.courseTitle}
                        </p>
                        <p className="text-xs text-muted-foreground">
                          {allCourseGroups.length > 1
                            ? "Mở lớp học thuộc khóa này để cấp mã ghi danh cho học viên và tổ chức buổi học trực tuyến."
                            : 'Nhấn nút "Tạo lớp học" ở góc trên để mở lớp đầu tiên cho khóa học này.'}
                        </p>
                      </div>
                      {onCreateClassForCourse && allCourseGroups.length > 1 && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-8 gap-1.5 text-xs bg-surface shrink-0 self-start sm:self-auto"
                          onClick={() => onCreateClassForCourse(group.courseId)}
                        >
                          <Plus className="size-3.5" aria-hidden="true" />
                          Mở lớp cho khóa này
                        </Button>
                      )}
                    </div>
                  ) : (
                    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                      {group.classes.map((cls) => {
                        const nextSession = cls.next_or_active_session
                        const isSelected = cls.id === selectedClassId
                        return (
                          <Card
                            key={cls.id}
                            data-testid={`teacher-class-card-${cls.id}`}
                            className={`min-w-0 flex flex-col justify-between gap-4 p-4 bg-surface transition-colors ${
                              isSelected ? "border-primary/45" : "border-border"
                            }`}
                          >
                            <div className="space-y-3">
                              <div className="flex items-start justify-between gap-2">
                                <div className="min-w-0 space-y-0.5">
                                  <h4 className="font-semibold text-base text-foreground truncate">
                                    {cls.name}
                                  </h4>
                                  <p className="text-xs text-muted-foreground flex items-center gap-1.5 truncate">
                                    <BookOpen
                                      className="size-3 shrink-0"
                                      aria-hidden="true"
                                    />
                                    {cls.course_title}
                                  </p>
                                </div>
                                <Badge
                                  variant={
                                    cls.status === "PUBLISHED"
                                      ? "outline"
                                      : "secondary"
                                  }
                                  className={
                                    cls.status === "PUBLISHED"
                                      ? "text-[11px] border-primary/35 text-primary bg-primary-soft shrink-0"
                                      : "text-[11px] shrink-0"
                                  }
                                >
                                  {cls.status === "PUBLISHED"
                                    ? "Đang mở"
                                    : "Bản nháp"}
                                </Badge>
                              </div>

                              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground rounded-lg bg-muted/50 px-3 py-2">
                                <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
                                  <Users
                                    className="size-3.5 text-primary"
                                    aria-hidden="true"
                                  />
                                  {cls.student_count} học viên
                                </span>
                                <button
                                  type="button"
                                  className="inline-flex min-h-8 items-center gap-1 rounded-md px-2 py-1 font-mono text-[11px] text-muted-foreground hover:bg-background/80 hover:text-foreground transition-colors"
                                  title="Sao chép mã lớp để học viên tự ghi danh"
                                  onClick={() => {
                                    navigator.clipboard?.writeText(cls.id)
                                    toast.success(
                                      `Đã sao chép mã lớp ${cls.name}`,
                                    )
                                  }}
                                >
                                  <span>Mã: {cls.id.slice(0, 8)}…</span>
                                  <Copy className="size-3" aria-hidden="true" />
                                </button>
                              </div>

                              {nextSession && (
                                <div className="rounded-lg border border-border/80 px-3 py-2 text-xs space-y-1">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-medium text-muted-foreground">
                                      {nextSession.status === "LIVE"
                                        ? "Buổi học hiện tại"
                                        : nextSession.status === "ENDED"
                                          ? "Buổi học gần nhất"
                                          : "Buổi học sắp tới"}
                                    </span>
                                    {getSessionStatusBadge(nextSession.status)}
                                  </div>
                                  <p className="font-medium text-foreground truncate">
                                    {nextSession.title}
                                  </p>
                                  {(nextSession.scheduled_start_at ||
                                    nextSession.started_at ||
                                    nextSession.ended_at) && (
                                    <p className="text-[11px] text-muted-foreground">
                                      {formatSessionDateTime(
                                        nextSession.scheduled_start_at ||
                                          nextSession.started_at ||
                                          nextSession.ended_at,
                                      )}
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>

                            <div className="flex flex-col gap-2 pt-2.5 border-t border-border/60">
                              <Button
                                size="sm"
                                className="w-full gap-1.5 text-xs h-9"
                                disabled={quickStartClassMutation.isPending}
                                onClick={() => {
                                  onSelectClass(cls.id)
                                  quickStartClassMutation.mutate(cls)
                                }}
                              >
                                <Play className="size-3.5" aria-hidden="true" />
                                {nextSession?.status === "LIVE" ||
                                nextSession?.status === "LOBBY"
                                  ? "Vào buổi học"
                                  : "Bắt đầu buổi học"}
                              </Button>
                              <div className="flex flex-wrap items-center gap-1.5">
                                <Button
                                  size="sm"
                                  variant="outline"
                                  className="flex-1 gap-1.5 text-xs h-8 bg-surface"
                                  onClick={() =>
                                    onManageClass(cls.id, "roster")
                                  }
                                >
                                  <Users
                                    className="size-3.5"
                                    aria-hidden="true"
                                  />
                                  Học viên
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline"
                                  className="flex-1 gap-1.5 text-xs h-8 bg-surface"
                                  onClick={() => {
                                    onSelectClass(cls.id)
                                    onChangeDetailClassId(cls.id)
                                  }}
                                >
                                  <Settings2
                                    className="size-3.5"
                                    aria-hidden="true"
                                  />
                                  Quản lý lớp
                                </Button>
                                {onDeleteClass && (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="ghost"
                                    className="gap-1 text-xs h-8 px-2.5 text-destructive hover:text-destructive hover:bg-destructive/10 shrink-0"
                                    aria-label={`Xóa lớp ${cls.name}`}
                                    onClick={() => setDeletingClass(cls)}
                                  >
                                    <Trash2
                                      className="size-3.5"
                                      aria-hidden="true"
                                    />
                                    Xóa lớp
                                  </Button>
                                )}
                              </div>
                              {cls.status === "DRAFT" && (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  className="w-full text-xs h-8 gap-1"
                                  disabled={isTogglingClassPublish}
                                  onClick={() =>
                                    onToggleClassPublish({
                                      classId: cls.id,
                                      status: "PUBLISHED",
                                    })
                                  }
                                >
                                  <Check
                                    className="size-3.5"
                                    aria-hidden="true"
                                  />
                                  Mở ghi danh lớp
                                </Button>
                              )}
                            </div>
                          </Card>
                        )
                      })}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* ================================================================== */}
          {/* D. UPCOMING SESSIONS & MEETING HISTORY                             */}
          {/* ================================================================== */}
          {(classList.length > 0 ||
            upcomingSessions.length > 0 ||
            historySessions.length > 0) && (
            <section aria-label="Buổi học sắp tới" className="space-y-4">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-base sm:text-lg font-semibold tracking-tight text-foreground">
                    Buổi học sắp tới ({upcomingSessions.length})
                  </h2>
                </div>
                {historySessions.length > 0 && (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="gap-1.5 text-xs self-start sm:self-auto"
                    onClick={() => setShowHistory((v) => !v)}
                  >
                    <History className="size-3.5" aria-hidden="true" />
                    {showHistory
                      ? "Ẩn lịch sử buổi học"
                      : `Lịch sử buổi học (${historySessions.length})`}
                  </Button>
                )}
              </div>

              {upcomingSessions.length === 0 ? (
                <Card className="p-4 bg-surface flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <div className="flex items-center gap-3 text-sm text-muted-foreground">
                    <Calendar
                      className="size-4 text-primary shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      Chưa có buổi học nào được lên lịch. Bạn có thể tạo lịch
                      cho lớp học bất kỳ lúc nào.
                    </span>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    className="gap-1.5 shrink-0 bg-surface"
                    onClick={() => openCreateModal("schedule")}
                  >
                    <CalendarClock className="size-3.5" aria-hidden="true" />
                    Lên lịch buổi học
                  </Button>
                </Card>
              ) : (
                <Card className="divide-y divide-border overflow-hidden bg-surface">
                  {upcomingSessions.map((session) => (
                    <div
                      key={session.id}
                      data-testid={`upcoming-session-${session.id}`}
                      className="flex flex-col gap-3 p-4 lg:flex-row lg:items-center lg:justify-between"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          {getSessionStatusBadge(session.status)}
                          <span className="text-xs font-medium text-primary">
                            {session.class_name}
                          </span>
                          <span className="font-mono text-[11px] text-muted-foreground">
                            {session.room_code}
                          </span>
                        </div>
                        <p className="font-semibold text-sm text-foreground truncate">
                          {session.title}
                        </p>
                        <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
                          <span className="inline-flex items-center gap-1">
                            <Clock className="size-3.5" aria-hidden="true" />
                            {formatSessionDateTime(session.scheduled_start_at)}
                          </span>
                          {session.description && (
                            <span className="truncate max-w-md">
                              · {session.description}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                        <Button
                          size="sm"
                          variant="ghost"
                          className="h-8 text-xs gap-1"
                          onClick={() => setDetailSession(session)}
                        >
                          <Info className="size-3.5" aria-hidden="true" />
                          Chi tiết
                        </Button>
                        {session.caller_can_manage && (
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-8 text-xs gap-1 bg-surface"
                            onClick={() => {
                              setEditingSession(session)
                              setEditTitle(session.title)
                              setEditDesc(session.description ?? "")
                              setEditScheduledAt(
                                toDatetimeLocalValue(
                                  session.scheduled_start_at,
                                ),
                              )
                              setEditAllowMic(session.allow_student_mic)
                              setEditAllowCamera(session.allow_student_camera)
                              setEditAllowScreenShare(
                                session.allow_screen_share,
                              )
                            }}
                          >
                            <Edit3 className="size-3.5" aria-hidden="true" />
                            Chỉnh sửa
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="outline"
                          className="h-8 text-xs gap-1 bg-surface"
                          onClick={() => copyInvite(session)}
                        >
                          <Copy className="size-3.5" aria-hidden="true" />
                          Link mời
                        </Button>
                        {session.caller_can_manage && (
                          <>
                            <Button
                              size="sm"
                              className="h-8 text-xs gap-1"
                              disabled={startSessionMutation.isPending}
                              onClick={() =>
                                startSessionMutation.mutate(session.id)
                              }
                            >
                              <Play className="size-3.5" aria-hidden="true" />
                              Bắt đầu
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-8 text-xs gap-1 text-destructive hover:text-destructive"
                              disabled={cancelSessionMutation.isPending}
                              onClick={() =>
                                cancelSessionMutation.mutate(session.id)
                              }
                            >
                              <XCircle
                                className="size-3.5"
                                aria-hidden="true"
                              />
                              Hủy
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              className="h-8 px-2 text-xs text-destructive hover:text-destructive"
                              aria-label={`Xóa phòng ${session.title}`}
                              onClick={() => setDeletingSession(session)}
                            >
                              <Trash2 className="size-3.5" aria-hidden="true" />
                            </Button>
                          </>
                        )}
                      </div>
                    </div>
                  ))}
                </Card>
              )}

              {/* Meeting History drawer/list */}
              {showHistory && historySessions.length > 0 && (
                <Card className="divide-y divide-border overflow-hidden bg-surface">
                  <div className="px-4 py-2.5 bg-muted/40 text-xs font-medium text-muted-foreground">
                    Lịch sử buổi học ({historySessions.length})
                  </div>
                  {historySessions.map((session) => (
                    <div
                      key={session.id}
                      className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 space-y-0.5">
                        <div className="flex flex-wrap items-center gap-2">
                          {getSessionStatusBadge(session.status)}
                          <span className="text-xs font-medium text-foreground">
                            {session.title}
                          </span>
                          <span className="text-xs text-muted-foreground">
                            · {session.class_name}
                          </span>
                        </div>
                        <p className="text-xs text-muted-foreground">
                          Bắt đầu: {formatSessionDateTime(session.started_at)} ·
                          Kết thúc: {formatSessionDateTime(session.ended_at)}
                        </p>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        {session.caller_can_manage && (
                          <Button
                            size="sm"
                            variant="ghost"
                            className="h-8 text-xs gap-1 text-destructive hover:text-destructive"
                            aria-label={`Xóa phòng ${session.title}`}
                            onClick={() => setDeletingSession(session)}
                          >
                            <Trash2 className="size-3.5" aria-hidden="true" />
                            Xóa
                          </Button>
                        )}
                        <Link
                          to="/classroom/$sessionId"
                          params={{ sessionId: session.id }}
                        >
                          <Button
                            size="sm"
                            variant="outline"
                            className="h-8 text-xs"
                          >
                            Xem lại phòng
                          </Button>
                        </Link>
                      </div>
                    </div>
                  ))}
                </Card>
              )}
            </section>
          )}
        </>
      )}

      {/* ================================================================== */}
      {/* CREATE / SCHEDULE CLASSROOM MODAL                                  */}
      {/* ================================================================== */}
      <Dialog open={createModalOpen} onOpenChange={setCreateModalOpen}>
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              {createMode === "instant" ? (
                <Video className="size-5 text-primary" aria-hidden="true" />
              ) : (
                <CalendarClock
                  className="size-5 text-primary"
                  aria-hidden="true"
                />
              )}
              {createMode === "instant"
                ? "Tạo phòng học trực tuyến"
                : "Lên lịch buổi học trực tuyến"}
            </DialogTitle>
            <DialogDescription>
              Chỉ cần chọn lớp học; tên buổi học sẽ được tự động gợi ý nếu bạn
              để trống.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-4 py-1">
            <div className="grid grid-cols-2 gap-2 rounded-lg bg-muted p-1">
              <Button
                type="button"
                size="sm"
                variant={createMode === "instant" ? "default" : "ghost"}
                className="h-8 text-xs gap-1.5"
                onClick={() => {
                  setCreateMode("instant")
                  setFormScheduledAt("")
                }}
              >
                <Video className="size-3.5" aria-hidden="true" />
                Mở phòng ngay
              </Button>
              <Button
                type="button"
                size="sm"
                variant={createMode === "schedule" ? "default" : "ghost"}
                className="h-8 text-xs gap-1.5"
                onClick={() => {
                  setCreateMode("schedule")
                  if (!formScheduledAt) {
                    const nextHour = new Date(Date.now() + 60 * 60 * 1000)
                    nextHour.setMinutes(0, 0, 0)
                    setFormScheduledAt(
                      toDatetimeLocalValue(nextHour.toISOString()),
                    )
                  }
                }}
              >
                <CalendarClock className="size-3.5" aria-hidden="true" />
                Lên lịch buổi học
              </Button>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="classroom-class">Lớp học *</Label>
              <Select value={formClassId} onValueChange={setFormClassId}>
                <SelectTrigger id="classroom-class" className="bg-surface">
                  <SelectValue placeholder="Chọn lớp học" />
                </SelectTrigger>
                <SelectContent>
                  {classList.map((cls) => (
                    <SelectItem key={cls.id} value={cls.id}>
                      {cls.name} — {cls.course_title} ({cls.student_count} học
                      viên)
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="classroom-title">Tên buổi học (tùy chọn)</Label>
              <Input
                id="classroom-title"
                placeholder="VD: Ôn tập Chương 2 & Giải đáp thắc mắc"
                value={formTitle}
                onChange={(e) => setFormTitle(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="classroom-desc">Mô tả (tùy chọn)</Label>
              <textarea
                id="classroom-desc"
                rows={2}
                placeholder="Nội dung trọng tâm hoặc tài liệu cần chuẩn bị..."
                className="flex min-h-[72px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                value={formDesc}
                onChange={(e) => setFormDesc(e.target.value)}
              />
            </div>

            {createMode === "schedule" && (
              <div className="space-y-1.5">
                <Label htmlFor="classroom-start">Thời gian bắt đầu *</Label>
                <Input
                  id="classroom-start"
                  type="datetime-local"
                  value={formScheduledAt}
                  onChange={(e) => setFormScheduledAt(e.target.value)}
                />
              </div>
            )}

            <div className="space-y-2 pt-1">
              <p className="text-xs font-medium text-foreground">
                Tùy chọn cho học viên trong phòng
              </p>
              <div className="flex items-center gap-2">
                <Checkbox
                  id="create-allow-mic"
                  checked={formAllowMic}
                  onCheckedChange={(v) => setFormAllowMic(v === true)}
                />
                <Label
                  htmlFor="create-allow-mic"
                  className="text-xs font-normal cursor-pointer"
                >
                  Cho phép học viên bật Micro
                </Label>
              </div>
              <div className="flex items-center gap-2">
                <Checkbox
                  id="create-allow-camera"
                  checked={formAllowCamera}
                  onCheckedChange={(v) => setFormAllowCamera(v === true)}
                />
                <Label
                  htmlFor="create-allow-camera"
                  className="text-xs font-normal cursor-pointer"
                >
                  Cho phép học viên bật Camera
                </Label>
              </div>
              <div className="flex items-center gap-2">
                <Checkbox
                  id="create-allow-screen"
                  checked={formAllowScreenShare}
                  onCheckedChange={(v) => setFormAllowScreenShare(v === true)}
                />
                <Label
                  htmlFor="create-allow-screen"
                  className="text-xs font-normal cursor-pointer"
                >
                  Cho phép học viên chia sẻ màn hình
                </Label>
              </div>
            </div>
          </div>

          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setCreateModalOpen(false)}
              disabled={createSessionMutation.isPending}
            >
              Hủy
            </Button>
            <Button
              disabled={
                (!formClassId && classList.length === 0) ||
                (createMode === "schedule" && !formScheduledAt) ||
                createSessionMutation.isPending
              }
              onClick={() => createSessionMutation.mutate()}
            >
              {createSessionMutation.isPending
                ? "Đang xử lý..."
                : createMode === "instant"
                  ? "Mở phòng ngay"
                  : "Lưu lịch buổi học"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ================================================================== */}
      {/* EDIT SCHEDULE DIALOG                                               */}
      {/* ================================================================== */}
      <Dialog
        open={!!editingSession}
        onOpenChange={(open) => {
          if (!open) setEditingSession(null)
        }}
      >
        <DialogContent className="sm:max-w-md" aria-describedby={undefined}>
          <DialogHeader>
            <DialogTitle>Chỉnh sửa buổi học</DialogTitle>
          </DialogHeader>
          <div className="space-y-3 py-1">
            <div className="space-y-1">
              <Label htmlFor="edit-session-title">Tên buổi học</Label>
              <Input
                id="edit-session-title"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="edit-session-desc">Mô tả</Label>
              <textarea
                id="edit-session-desc"
                rows={2}
                className="flex min-h-[72px] w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                value={editDesc}
                onChange={(e) => setEditDesc(e.target.value)}
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="edit-session-time">Thời gian bắt đầu</Label>
              <Input
                id="edit-session-time"
                type="datetime-local"
                value={editScheduledAt}
                onChange={(e) => setEditScheduledAt(e.target.value)}
              />
            </div>
            <div className="space-y-1.5 pt-1">
              <div className="flex items-center gap-2">
                <Checkbox
                  id="edit-allow-mic"
                  checked={editAllowMic}
                  onCheckedChange={(v) => setEditAllowMic(v === true)}
                />
                <Label
                  htmlFor="edit-allow-mic"
                  className="text-xs font-normal cursor-pointer"
                >
                  Cho phép học viên bật Micro
                </Label>
              </div>
              <div className="flex items-center gap-2">
                <Checkbox
                  id="edit-allow-camera"
                  checked={editAllowCamera}
                  onCheckedChange={(v) => setEditAllowCamera(v === true)}
                />
                <Label
                  htmlFor="edit-allow-camera"
                  className="text-xs font-normal cursor-pointer"
                >
                  Cho phép học viên bật Camera
                </Label>
              </div>
              <div className="flex items-center gap-2">
                <Checkbox
                  id="edit-allow-screen"
                  checked={editAllowScreenShare}
                  onCheckedChange={(v) => setEditAllowScreenShare(v === true)}
                />
                <Label
                  htmlFor="edit-allow-screen"
                  className="text-xs font-normal cursor-pointer"
                >
                  Cho phép học viên chia sẻ màn hình
                </Label>
              </div>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setEditingSession(null)}>
              Hủy
            </Button>
            <Button
              disabled={updateSessionMutation.isPending}
              onClick={() => updateSessionMutation.mutate()}
            >
              {updateSessionMutation.isPending ? "Đang lưu..." : "Lưu thay đổi"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ================================================================== */}
      {/* SESSION DETAIL DIALOG                                              */}
      {/* ================================================================== */}
      <Dialog
        open={!!detailSession}
        onOpenChange={(open) => {
          if (!open) setDetailSession(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>{detailSession?.title}</DialogTitle>
            <DialogDescription>
              {detailSession?.class_name} · {detailSession?.course_title}
            </DialogDescription>
          </DialogHeader>
          {detailSession && (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Trạng thái:</span>
                {getSessionStatusBadge(detailSession.status)}
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Mã phòng:</span>
                <span className="font-mono font-semibold">
                  {detailSession.room_code}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Lịch bắt đầu:</span>
                <span>
                  {formatSessionDateTime(detailSession.scheduled_start_at)}
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-muted-foreground">Hình thức:</span>
                <span>{detailSession.room_mode}</span>
              </div>
              {detailSession.description && (
                <div className="rounded-md bg-muted/50 p-2.5 text-muted-foreground">
                  {detailSession.description}
                </div>
              )}
            </div>
          )}
          <DialogFooter>
            {detailSession && (
              <Button
                variant="outline"
                className="gap-1.5"
                onClick={() => copyInvite(detailSession)}
              >
                <Copy className="size-3.5" aria-hidden="true" />
                Sao chép link mời
              </Button>
            )}
            {detailSession && (
              <Link
                to="/classroom/$sessionId"
                params={{ sessionId: detailSession.id }}
              >
                <Button className="gap-1.5">
                  <ExternalLink className="size-3.5" aria-hidden="true" />
                  Mở phòng học
                </Button>
              </Link>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ================================================================== */}
      {/* DELETE SESSION CONFIRMATION DIALOG                                 */}
      {/* ================================================================== */}
      <Dialog
        open={!!deletingSession}
        onOpenChange={(open) => {
          if (!open) setDeletingSession(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xác nhận xóa phòng học trực tuyến</DialogTitle>
            <DialogDescription className="text-xs leading-relaxed">
              Bạn có chắc muốn xóa phòng học{" "}
              <span className="font-semibold text-foreground">
                {deletingSession?.title}
              </span>{" "}
              ({deletingSession?.room_code})? Toàn bộ lịch sử trò chuyện và
              phiên phòng học này sẽ bị xóa vĩnh viễn.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setDeletingSession(null)}
              disabled={deleteSessionMutation.isPending}
            >
              Hủy
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              disabled={deleteSessionMutation.isPending}
              onClick={() => {
                if (deletingSession) {
                  deleteSessionMutation.mutate(deletingSession.id)
                }
              }}
            >
              {deleteSessionMutation.isPending
                ? "Đang xóa..."
                : "Xác nhận xóa phòng"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* ================================================================== */}
      {/* DELETE CLASS CONFIRMATION DIALOG                                   */}
      {/* ================================================================== */}
      <Dialog
        open={!!deletingClass}
        onOpenChange={(open) => {
          if (!open) setDeletingClass(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Xác nhận xóa lớp học</DialogTitle>
            <DialogDescription className="text-xs leading-relaxed">
              Bạn có chắc muốn xóa lớp học{" "}
              <span className="font-semibold text-foreground">
                {deletingClass?.name}
              </span>{" "}
              ({deletingClass?.course_title})? Toàn bộ ghi danh học viên và các
              buổi học trực tuyến của lớp này sẽ bị xóa vĩnh viễn.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setDeletingClass(null)}
              disabled={isDeletingClass}
            >
              Hủy
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              disabled={isDeletingClass}
              onClick={async () => {
                if (deletingClass && onDeleteClass) {
                  try {
                    await onDeleteClass(deletingClass.id)
                    setDeletingClass(null)
                  } catch {
                    // error toast is handled by mutation
                  }
                }
              }}
            >
              {isDeletingClass ? "Đang xóa..." : "Xác nhận xóa lớp"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
