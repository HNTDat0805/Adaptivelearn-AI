import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  createFileRoute,
  Link,
  redirect,
  useNavigate,
  useParams,
} from "@tanstack/react-router"
import {
  AlertCircle,
  ArrowLeft,
  Bell,
  Calendar,
  Check,
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  Info,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  MonitorUp,
  PhoneOff,
  Radio,
  Send,
  ShieldCheck,
  Users,
  Video,
  VideoOff,
} from "lucide-react"
import { type FormEvent, useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import {
  type ClassroomAttentionNoticeItem,
  type ClassroomChatMessageItem,
  type ClassroomParticipantItem,
  ClassroomService,
} from "@/client/classroomService"
import { TeacherService } from "@/client/teacherService"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import useAuth from "@/hooks/useAuth"
import { useCameraMonitoring } from "@/hooks/useCameraMonitoring"
import { useClassroomWebRTC } from "@/hooks/useClassroomWebRTC"
import { getInitials } from "@/utils"

export const Route = createFileRoute("/_layout/classroom/$sessionId")({
  component: ClassroomRoomPage,
  beforeLoad: async () => {
    const token = localStorage.getItem("access_token")
    if (!token) {
      throw redirect({ to: "/login" })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Phòng học Trực tuyến - AdaptiveLearn AI",
      },
    ],
  }),
})

function MediaStreamVideo({
  stream,
  muted = false,
  className = "",
}: {
  stream: MediaStream | null
  muted?: boolean
  className?: string
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null)

  useEffect(() => {
    const el = videoRef.current
    if (!el) return
    if (el.srcObject !== stream) {
      el.srcObject = stream
    }
  }, [stream])

  if (!stream) return null
  return (
    <video
      ref={videoRef}
      autoPlay
      playsInline
      muted={muted}
      className={className}
    />
  )
}

function formatDateTime(iso?: string | null): string {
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

function ClassroomRoomPage() {
  const { sessionId = "" } = useParams({ strict: false }) as {
    sessionId?: string
  }
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { user, isUserLoading } = useAuth()

  const [inMeeting, setInMeeting] = useState(false)
  const [sidePanel, setSidePanel] = useState<"none" | "participants" | "chat">(
    "chat",
  )
  const [chatInput, setChatInput] = useState("")
  const [confirmEndOpen, setConfirmEndOpen] = useState(false)
  const [liveParticipants, setLiveParticipants] = useState<
    ClassroomParticipantItem[] | null
  >(null)
  const [liveMessages, setLiveMessages] = useState<
    ClassroomChatMessageItem[] | null
  >(null)
  const [attentionNotices, setAttentionNotices] = useState<
    ClassroomAttentionNoticeItem[]
  >([])
  const [noticesPanelOpen, setNoticesPanelOpen] = useState(false)
  const [studentAiConsent, setStudentAiConsent] = useState(true)
  const lobbyEnteredRef = useRef(false)

  const {
    data: sessionDetail,
    isLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["classroomSession", sessionId],
    queryFn: () => ClassroomService.getSessionDetail(sessionId),
    enabled: Boolean(sessionId && user?.id),
    retry: false,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      if (status === "ENDED" || status === "CANCELLED") return false
      return 12000
    },
  })

  // Synchronize initial server participants, messages & contextual notices when query refreshes
  useEffect(() => {
    if (sessionDetail) {
      setLiveParticipants(sessionDetail.participants)
      setLiveMessages(sessionDetail.messages)
      if (Array.isArray(sessionDetail.attention_notices)) {
        setAttentionNotices(sessionDetail.attention_notices)
      }
    }
  }, [sessionDetail])

  // Register user in lobby cleanly once room is open
  useEffect(() => {
    if (
      !sessionDetail ||
      lobbyEnteredRef.current ||
      inMeeting ||
      sessionDetail.status === "ENDED" ||
      sessionDetail.status === "CANCELLED"
    ) {
      return
    }
    lobbyEnteredRef.current = true
    void ClassroomService.enterLobby(sessionDetail.id)
      .then((updated) => {
        setLiveParticipants(updated.participants)
      })
      .catch(() => undefined)
  }, [sessionDetail, inMeeting])

  // Force exit meeting stage if host ends session remotely
  useEffect(() => {
    if (
      sessionDetail &&
      (sessionDetail.status === "ENDED" || sessionDetail.status === "CANCELLED")
    ) {
      setInMeeting(false)
    }
  }, [sessionDetail])

  const isStudentInLiveMeeting = Boolean(
    inMeeting &&
      sessionDetail &&
      sessionDetail.status === "LIVE" &&
      !sessionDetail.caller_can_manage,
  )

  const studentMonitoring = useCameraMonitoring({
    classroomSessionId: sessionDetail?.id,
    enabled: isStudentInLiveMeeting,
    userConsent: studentAiConsent,
  })
  const stopMonitoringRef = useRef(studentMonitoring.stopMonitoring)
  stopMonitoringRef.current = studentMonitoring.stopMonitoring

  const rtc = useClassroomWebRTC({
    sessionId,
    selfUserId: user?.id ?? "",
    enabled: Boolean(
      sessionDetail &&
        sessionDetail.status !== "ENDED" &&
        sessionDetail.status !== "CANCELLED" &&
        user?.id,
    ),
    iceServers: sessionDetail?.ice_servers ?? [],
    onParticipantUpdate: (participant) => {
      setLiveParticipants((prev) => {
        const list = prev ? [...prev] : []
        const idx = list.findIndex((p) => p.user_id === participant.user_id)
        if (idx >= 0) {
          list[idx] = participant
        } else {
          list.push(participant)
        }
        return list
      })
    },
    onChatMessage: (msg) => {
      setLiveMessages((prev) => {
        const list = prev ? [...prev] : []
        if (list.some((m) => m.id === msg.id)) return list
        return [...list, msg]
      })
    },
    onAttentionNotice: (notice) => {
      setAttentionNotices((prev) => {
        const filtered = prev.filter(
          (item) => item.alert_id !== notice.alert_id,
        )
        return [notice, ...filtered]
      })
      toast.info(notice.title, {
        description: `${notice.student_name} · ${notice.message}`,
      })
    },
    onSessionStateChange: (evt) => {
      if (evt === "session_started") {
        toast.info("Giảng viên đã bắt đầu buổi học trực tuyến.")
      } else if (evt === "session_ended") {
        toast.info("Buổi học trực tuyến đã kết thúc.")
        setInMeeting(false)
        rtc.stopAllLocalMedia()
        void stopMonitoringRef.current()
      } else if (evt === "session_cancelled") {
        toast.info("Buổi học đã bị hủy.")
        setInMeeting(false)
        rtc.stopAllLocalMedia()
        void stopMonitoringRef.current()
      }
      void refetch()
      void queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
    },
  })

  const joinMutation = useMutation({
    mutationFn: () =>
      ClassroomService.joinSession(sessionId, {
        mic_enabled: rtc.micEnabled,
        camera_enabled: rtc.cameraEnabled,
        screen_sharing: rtc.screenSharing,
      }),
    onSuccess: (detail) => {
      setLiveParticipants(detail.participants)
      setLiveMessages(detail.messages)
      setInMeeting(true)
      queryClient.setQueryData(["classroomSession", sessionId], detail)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
    },
    onError: (err: unknown) => {
      const apiMsg = (
        err as { response?: { data?: { error?: { message?: string } } } }
      )?.response?.data?.error?.message
      toast.error(apiMsg || "Không thể vào phòng học lúc này.")
    },
  })

  const leaveMutation = useMutation({
    mutationFn: async () => {
      if (!sessionDetail?.caller_can_manage) {
        await stopMonitoringRef.current()
      }
      return ClassroomService.leaveSession(sessionId)
    },
    onSuccess: () => {
      rtc.stopAllLocalMedia()
      setInMeeting(false)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      if (sessionDetail?.caller_can_manage) {
        void navigate({ to: "/teacher" })
      } else if (sessionDetail?.course_id) {
        void navigate({
          to: "/courses/$courseId",
          params: { courseId: sessionDetail.course_id },
        })
      } else {
        void navigate({ to: "/courses" })
      }
    },
    onError: () => {
      rtc.stopAllLocalMedia()
      setInMeeting(false)
    },
  })

  const acknowledgeNoticeMutation = useMutation({
    mutationFn: (alertId: string) => TeacherService.acknowledgeAlert(alertId),
    onSuccess: (_, alertId) => {
      setAttentionNotices((prev) =>
        prev.map((n) =>
          n.alert_id === alertId ? { ...n, status: "ACKNOWLEDGED" } : n,
        ),
      )
    },
    onError: () => toast.error("Không thể cập nhật trạng thái thông báo."),
  })

  const resolveNoticeMutation = useMutation({
    mutationFn: (alertId: string) =>
      TeacherService.resolveAlert(
        alertId,
        "Đã ghi nhận trong buổi học trực tuyến",
      ),
    onSuccess: (_, alertId) => {
      setAttentionNotices((prev) => prev.filter((n) => n.alert_id !== alertId))
    },
    onError: () => toast.error("Không thể đóng thông báo."),
  })

  const endMutation = useMutation({
    mutationFn: () => ClassroomService.endSession(sessionId),
    onSuccess: (detail) => {
      rtc.stopAllLocalMedia()
      setInMeeting(false)
      setConfirmEndOpen(false)
      queryClient.setQueryData(["classroomSession", sessionId], detail)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      toast.success("Đã kết thúc buổi học trực tuyến")
    },
    onError: () => toast.error("Không thể kết thúc buổi học."),
  })

  const sendMessageMutation = useMutation({
    mutationFn: (text: string) => ClassroomService.sendMessage(sessionId, text),
    onSuccess: (saved) => {
      setChatInput("")
      setLiveMessages((prev) => {
        const list = prev ? [...prev] : []
        if (list.some((m) => m.id === saved.id)) return list
        return [...list, saved]
      })
    },
    onError: () => toast.error("Không thể gửi tin nhắn."),
  })

  const handleCopyInvite = async () => {
    if (!sessionDetail) return
    const url =
      typeof window !== "undefined"
        ? `${window.location.origin}/classroom/${sessionDetail.id}`
        : `/classroom/${sessionDetail.id}`
    try {
      await navigator.clipboard?.writeText(url)
      toast.success(
        `Đã sao chép liên kết phòng học (Mã: ${sessionDetail.room_code})`,
      )
    } catch {
      toast.info(`Liên kết: ${url}`)
    }
  }

  const handleChatSubmit = (e: FormEvent) => {
    e.preventDefault()
    const trimmed = chatInput.trim()
    if (!trimmed || sendMessageMutation.isPending) return
    sendMessageMutation.mutate(trimmed)
  }

  if (isUserLoading || isLoading) {
    return (
      <div
        data-testid="classroom-loading"
        className="flex flex-col items-center justify-center min-h-[420px] gap-3 text-muted-foreground"
      >
        <Loader2 className="size-8 animate-spin text-primary" />
        <p className="text-sm">Đang kết nối tới phòng học trực tuyến...</p>
      </div>
    )
  }

  if (isError || !sessionDetail) {
    const status = (error as { response?: { status?: number } })?.response
      ?.status
    return (
      <Card
        data-testid="classroom-error"
        className="max-w-lg mx-auto my-10 p-6 text-center space-y-4 bg-surface"
      >
        <AlertCircle className="size-10 text-destructive mx-auto" />
        <h1 className="text-xl font-bold text-foreground">
          {status === 403
            ? "Bạn chưa có quyền tham gia phòng học này"
            : "Không tìm thấy phòng học"}
        </h1>
        <p className="text-sm text-muted-foreground">
          {status === 403
            ? "Chỉ giảng viên phụ trách lớp hoặc học viên đã ghi danh vào lớp học mới có thể truy cập phòng."
            : "Liên kết phòng học không tồn tại hoặc đã bị xóa."}
        </p>
        <div className="flex justify-center gap-2 pt-2">
          <Link to="/courses">
            <Button variant="outline" size="sm" className="gap-1.5">
              <ArrowLeft className="size-4" aria-hidden="true" />
              Về Khóa học &amp; Lớp học
            </Button>
          </Link>
        </div>
      </Card>
    )
  }

  const participants = liveParticipants ?? sessionDetail.participants
  const messages = liveMessages ?? sessionDetail.messages
  const isHost = sessionDetail.caller_can_manage
  const joinedParticipants = participants.filter(
    (p) => p.participant_status === "JOINED",
  )
  const remoteParticipants = joinedParticipants.filter(
    (p) => p.user_id !== user?.id,
  )

  const canUseMic = isHost || sessionDetail.allow_student_mic
  const canUseCam = isHost || sessionDetail.allow_student_camera
  const canUseScreen = isHost || sessionDetail.allow_screen_share

  // =========================================================================
  // STAGE 3: ENDED / CANCELLED SUMMARY VIEW
  // =========================================================================
  if (
    sessionDetail.status === "ENDED" ||
    sessionDetail.status === "CANCELLED"
  ) {
    return (
      <div
        data-testid="classroom-ended-view"
        className="max-w-3xl mx-auto space-y-6 py-4"
      >
        <Card className="p-6 space-y-5 bg-surface">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1">
              <Badge
                variant={
                  sessionDetail.status === "ENDED" ? "outline" : "destructive"
                }
              >
                {sessionDetail.status === "ENDED"
                  ? "Buổi học đã kết thúc"
                  : "Buổi học đã bị hủy"}
              </Badge>
              <h1 className="text-2xl font-bold text-foreground">
                {sessionDetail.title}
              </h1>
              <p className="text-sm text-muted-foreground">
                {sessionDetail.class_name} · {sessionDetail.course_title}
              </p>
            </div>
            <Link
              to={isHost ? "/teacher" : "/courses/$courseId"}
              params={isHost ? {} : { courseId: sessionDetail.course_id }}
            >
              <Button variant="outline" className="gap-1.5">
                <ArrowLeft className="size-4" aria-hidden="true" />
                {isHost ? "Quay lại Lớp học của tôi" : "Quay lại khóa học"}
              </Button>
            </Link>
          </div>

          <div className="grid gap-3 sm:grid-cols-3 rounded-xl border border-border/80 bg-muted/35 p-4 text-xs">
            <div>
              <p className="text-muted-foreground">Giảng viên</p>
              <p className="font-semibold text-foreground mt-0.5">
                {sessionDetail.host_name}
              </p>
            </div>
            <div>
              <p className="text-muted-foreground">Thời gian bắt đầu</p>
              <p className="font-semibold text-foreground mt-0.5">
                {formatDateTime(
                  sessionDetail.started_at || sessionDetail.scheduled_start_at,
                )}
              </p>
            </div>
            <div>
              <p className="text-muted-foreground">Thời gian kết thúc</p>
              <p className="font-semibold text-foreground mt-0.5">
                {formatDateTime(sessionDetail.ended_at)}
              </p>
            </div>
          </div>

          {isHost && sessionDetail.monitoring_summary && (
            <div
              data-testid="classroom-ended-monitoring-summary"
              className="rounded-xl border border-border bg-muted/25 p-4 space-y-2.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-xs font-semibold uppercase tracking-wide text-foreground">
                  Tóm tắt quan sát AI nền
                </h2>
                <span className="text-[11px] text-muted-foreground">
                  Chỉ mang tính tham khảo
                </span>
              </div>
              <div className="grid grid-cols-3 gap-3 text-xs">
                <div>
                  <p className="text-muted-foreground">Học viên quan sát</p>
                  <p className="font-semibold text-foreground mt-0.5 tabular-nums">
                    {sessionDetail.monitoring_summary.monitored_students_count}
                  </p>
                </div>
                <div>
                  <p className="text-muted-foreground">Tín hiệu đã ghi nhận</p>
                  <p className="font-semibold text-foreground mt-0.5 tabular-nums">
                    {sessionDetail.monitoring_summary.total_signals}
                  </p>
                </div>
                <div>
                  <p className="text-muted-foreground">Thông báo chú ý</p>
                  <p className="font-semibold text-foreground mt-0.5 tabular-nums">
                    {sessionDetail.monitoring_summary.attention_notices_count}
                  </p>
                </div>
              </div>
              <p className="text-[11px] text-muted-foreground">
                {sessionDetail.monitoring_summary.disclaimer}
              </p>
            </div>
          )}

          {messages.length > 0 && (
            <div className="space-y-2 pt-2 border-t border-border/70">
              <h2 className="text-sm font-semibold">
                Lịch sử trò chuyện ({messages.length})
              </h2>
              <div className="max-h-64 overflow-y-auto space-y-2 rounded-lg border border-border p-3 bg-muted/20">
                {messages.map((m) => (
                  <div key={m.id} className="text-xs space-y-0.5">
                    <span className="font-semibold text-foreground">
                      {m.sender_name}:{" "}
                    </span>
                    <span className="text-muted-foreground">
                      {m.message_text}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>
    )
  }

  // =========================================================================
  // STAGE 1: LOBBY / WAITING ROOM BEFORE JOINING
  // =========================================================================
  if (!inMeeting || sessionDetail.status !== "LIVE") {
    return (
      <div
        data-testid="classroom-lobby"
        className="max-w-5xl mx-auto space-y-6 py-2"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            to={isHost ? "/teacher" : "/courses/$courseId"}
            params={isHost ? {} : { courseId: sessionDetail.course_id }}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" aria-hidden="true" />
            {isHost ? "Quay lại Lớp học của tôi" : "Quay lại khóa học"}
          </Link>

          <Badge
            variant="outline"
            className="bg-surface text-xs flex items-center gap-1.5"
          >
            <Radio
              className={`size-3 ${
                rtc.signalingStatus === "connected"
                  ? "text-success"
                  : "text-warning"
              }`}
              aria-hidden="true"
            />
            {rtc.signalingStatus === "connected"
              ? "Kết nối phòng chờ sẵn sàng"
              : "Đang kết nối tín hiệu..."}
          </Badge>
        </div>

        <div className="grid gap-6 lg:grid-cols-5">
          {/* Hardware preview */}
          <Card className="lg:col-span-3 p-5 space-y-4 bg-surface">
            <div className="relative aspect-video w-full overflow-hidden rounded-xl bg-foreground/95 flex items-center justify-center">
              {rtc.cameraEnabled && rtc.localMediaStream ? (
                <MediaStreamVideo
                  stream={rtc.localMediaStream}
                  muted
                  className="size-full object-cover"
                />
              ) : (
                <div className="flex flex-col items-center gap-2 text-surface">
                  <div className="flex size-16 items-center justify-center rounded-full bg-primary text-primary-foreground text-xl font-bold">
                    {getInitials(user?.full_name || user?.email || "U")}
                  </div>
                  <span className="text-xs text-surface/80">
                    Camera đang tắt
                  </span>
                </div>
              )}

              <div className="absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant={rtc.micEnabled ? "default" : "secondary"}
                  disabled={!canUseMic}
                  className="gap-1.5 rounded-full"
                  onClick={() => void rtc.toggleMicrophone(false)}
                >
                  {rtc.micEnabled ? (
                    <Mic className="size-4" aria-hidden="true" />
                  ) : (
                    <MicOff className="size-4" aria-hidden="true" />
                  )}
                  {rtc.micEnabled ? "Mic đang bật" : "Thử Micro"}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant={rtc.cameraEnabled ? "default" : "secondary"}
                  disabled={!canUseCam}
                  className="gap-1.5 rounded-full"
                  onClick={() => void rtc.toggleCamera(false)}
                >
                  {rtc.cameraEnabled ? (
                    <Video className="size-4" aria-hidden="true" />
                  ) : (
                    <VideoOff className="size-4" aria-hidden="true" />
                  )}
                  {rtc.cameraEnabled ? "Camera đang bật" : "Thử Camera"}
                </Button>
              </div>
            </div>

            {rtc.mediaError && (
              <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive flex items-start gap-2">
                <AlertCircle
                  className="size-4 shrink-0 mt-0.5"
                  aria-hidden="true"
                />
                <span>{rtc.mediaError}</span>
              </div>
            )}

            <div className="rounded-lg border border-border/80 bg-muted/35 p-3 text-xs text-muted-foreground space-y-1">
              <div className="flex items-center gap-1.5 font-medium text-foreground">
                <Info className="size-3.5 text-primary" aria-hidden="true" />
                Khả năng kết nối thực tế của phòng học
              </div>
              <p>
                Chế độ truyền tải:{" "}
                <strong className="text-foreground">
                  {sessionDetail.media_capabilities.transport_mode}
                </strong>{" "}
                (Signaling qua WebSocket riêng; không có SFU server, khuyến nghị
                ≤{" "}
                {sessionDetail.media_capabilities.recommended_max_participants}{" "}
                người tham gia).
                {!sessionDetail.media_capabilities.has_stun_turn &&
                  " Chưa cấu hình STUN/TURN ngoài — hỗ trợ tốt nhất trên mạng cục bộ/localhost."}
              </p>
            </div>
          </Card>

          {/* Session details & Join action */}
          <Card className="lg:col-span-2 p-5 flex flex-col justify-between gap-5 bg-surface">
            <div className="space-y-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge
                    className={
                      sessionDetail.status === "LIVE"
                        ? "bg-primary text-primary-foreground"
                        : ""
                    }
                    variant={
                      sessionDetail.status === "LIVE" ? "default" : "secondary"
                    }
                  >
                    {sessionDetail.status === "LIVE"
                      ? "Đang diễn ra"
                      : sessionDetail.status === "SCHEDULED"
                        ? "Chưa bắt đầu (Lịch hẹn)"
                        : "Phòng chờ"}
                  </Badge>
                  <Badge variant="outline" className="text-[11px]">
                    {isHost ? "Quyền Giảng viên (Host)" : "Quyền Học viên"}
                  </Badge>
                </div>
                <h1 className="text-xl font-bold tracking-tight text-foreground pt-1">
                  {sessionDetail.title}
                </h1>
                <p className="text-xs text-muted-foreground">
                  {sessionDetail.class_name} · {sessionDetail.course_title}
                </p>
              </div>

              {sessionDetail.description && (
                <p className="text-xs text-muted-foreground rounded-lg bg-muted/40 p-3">
                  {sessionDetail.description}
                </p>
              )}

              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Giảng viên:</span>
                  <span className="font-medium text-foreground">
                    {sessionDetail.host_name}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Mã phòng:</span>
                  <span className="font-mono font-semibold text-foreground">
                    {sessionDetail.room_code}
                  </span>
                </div>
                {sessionDetail.scheduled_start_at && (
                  <div className="flex items-center justify-between">
                    <span className="text-muted-foreground flex items-center gap-1">
                      <Calendar className="size-3.5" aria-hidden="true" />
                      Lịch bắt đầu:
                    </span>
                    <span className="font-medium">
                      {formatDateTime(sessionDetail.scheduled_start_at)}
                    </span>
                  </div>
                )}
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">
                    Đang ở trong phòng:
                  </span>
                  <span className="font-medium">
                    {joinedParticipants.length} thành viên
                  </span>
                </div>
              </div>

              <div className="space-y-1.5 pt-2 border-t border-border/70 text-xs">
                <p className="font-medium text-foreground flex items-center gap-1.5">
                  <ShieldCheck
                    className="size-3.5 text-primary"
                    aria-hidden="true"
                  />
                  Quyền phòng học
                </p>
                <p className="text-muted-foreground">
                  Micro học viên:{" "}
                  {sessionDetail.allow_student_mic ? "Cho phép" : "Tắt"} ·
                  Camera học viên:{" "}
                  {sessionDetail.allow_student_camera ? "Cho phép" : "Tắt"} ·
                  Chia sẻ màn hình:{" "}
                  {sessionDetail.allow_screen_share
                    ? "Cả lớp"
                    : "Chỉ giảng viên"}
                </p>
              </div>
            </div>

            <div className="space-y-2.5 pt-2 border-t border-border/70">
              {isHost ? (
                <Button
                  className="w-full gap-2"
                  disabled={joinMutation.isPending}
                  onClick={() => joinMutation.mutate()}
                >
                  <Video className="size-4" aria-hidden="true" />
                  {sessionDetail.status === "LIVE"
                    ? "Vào phòng học ngay"
                    : "Bắt đầu & Vào phòng học"}
                </Button>
              ) : sessionDetail.status === "LIVE" ? (
                <Button
                  className="w-full gap-2"
                  disabled={joinMutation.isPending}
                  onClick={() => joinMutation.mutate()}
                >
                  <Video className="size-4" aria-hidden="true" />
                  Tham gia buổi học
                </Button>
              ) : (
                <div
                  data-testid="student-waiting-host"
                  className="rounded-lg border border-primary/25 bg-primary-soft/50 p-3 text-center text-xs text-foreground space-y-1"
                >
                  <p className="font-semibold text-primary">Đang ở phòng chờ</p>
                  <p className="text-muted-foreground">
                    Buổi học sẽ tự động sẵn sàng ngay khi giảng viên bắt đầu
                    phòng.
                  </p>
                </div>
              )}

              <Button
                type="button"
                variant="outline"
                className="w-full gap-1.5 bg-surface text-xs"
                onClick={() => void handleCopyInvite()}
              >
                <Copy className="size-3.5" aria-hidden="true" />
                Sao chép lời mời
              </Button>
            </div>
          </Card>
        </div>
      </div>
    )
  }

  // =========================================================================
  // STAGE 2: ACTIVE MEETING INTERFACE (ZOOM / GOOGLE MEET INSPIRED)
  // =========================================================================
  const totalGridTiles =
    1 +
    remoteParticipants.length +
    (rtc.screenSharing && rtc.screenStream ? 1 : 0)

  const gridColsClass =
    totalGridTiles <= 1
      ? "grid-cols-1 max-w-3xl mx-auto"
      : totalGridTiles === 2
        ? "grid-cols-1 md:grid-cols-2"
        : "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3"

  const activeNotices = attentionNotices.filter(
    (n) => n.status === "ACTIVE" || n.status === "ACKNOWLEDGED",
  )
  const unacknowledgedCount = attentionNotices.filter(
    (n) => n.status === "ACTIVE",
  ).length

  const aiStatusMeta: {
    tone: "active" | "interrupted" | "unavailable"
    label: string
  } = (() => {
    if (isHost) {
      if (sessionDetail.status !== "LIVE") {
        return { tone: "unavailable", label: "AI không khả dụng" }
      }
      if (rtc.signalingStatus === "connected") {
        return { tone: "active", label: "AI đang hoạt động" }
      }
      return { tone: "interrupted", label: "AI tạm gián đoạn" }
    }

    if (
      !studentAiConsent ||
      studentMonitoring.cameraState === "camera_permission_denied" ||
      studentMonitoring.cameraState === "camera_unavailable" ||
      studentMonitoring.cameraState === "camera_error" ||
      studentMonitoring.mediaPipeStatus === "fallback_unavailable"
    ) {
      return { tone: "unavailable", label: "AI không khả dụng" }
    }
    if (
      studentMonitoring.sessionStatus === "ACTIVE" &&
      studentMonitoring.mediaPipeStatus === "active" &&
      (studentMonitoring.wsStatus === "connected" ||
        studentMonitoring.wsStatus === "connecting")
    ) {
      return { tone: "active", label: "AI đang hoạt động" }
    }
    return { tone: "interrupted", label: "AI tạm gián đoạn" }
  })()

  return (
    <div
      data-testid="classroom-active-meeting"
      className="flex flex-col gap-3 min-h-[calc(100vh-11rem)]"
    >
      {!isHost && (
        <video
          ref={studentMonitoring.videoRef}
          muted
          playsInline
          className="hidden"
        />
      )}

      {/* Top Meeting Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-surface px-4 py-2.5">
        <div className="min-w-0 flex items-center gap-3">
          <span className="inline-flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground shrink-0">
            <Video className="size-4" aria-hidden="true" />
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-semibold text-sm sm:text-base text-foreground truncate">
                {sessionDetail.title}
              </h1>
              <Badge variant="outline" className="text-[11px] font-mono">
                {sessionDetail.room_code}
              </Badge>
            </div>
            <p className="text-xs text-muted-foreground truncate">
              {sessionDetail.class_name} · {sessionDetail.course_title}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Badge
            variant="outline"
            data-testid="classroom-ai-status"
            className="flex items-center gap-1.5 text-[11px] bg-surface"
          >
            <span
              className={`inline-block size-2 rounded-full ${
                aiStatusMeta.tone === "active"
                  ? "bg-success"
                  : aiStatusMeta.tone === "interrupted"
                    ? "bg-warning"
                    : "bg-destructive"
              }`}
              aria-hidden="true"
            />
            {aiStatusMeta.label}
          </Badge>

          {isHost && (
            <Button
              type="button"
              size="sm"
              variant={unacknowledgedCount > 0 ? "default" : "outline"}
              data-testid="host-attention-notices-trigger"
              className="h-7 px-2.5 text-[11px] gap-1.5"
              onClick={() => setNoticesPanelOpen((v) => !v)}
            >
              <Bell className="size-3.5" aria-hidden="true" />
              <span>Thông báo chú ý ({activeNotices.length})</span>
            </Button>
          )}

          <Badge
            variant="outline"
            data-testid="classroom-connection-status"
            className="flex items-center gap-1.5 text-[11px] bg-surface"
          >
            <Radio
              className={`size-3 ${
                rtc.signalingStatus === "connected"
                  ? "text-success"
                  : rtc.signalingStatus === "connecting"
                    ? "text-warning"
                    : "text-destructive"
              }`}
              aria-hidden="true"
            />
            {rtc.signalingStatus === "connected"
              ? "Signaling đã kết nối"
              : rtc.signalingStatus === "connecting"
                ? "Đang kết nối..."
                : "Mất kết nối signaling"}
          </Badge>

          <Badge variant="secondary" className="text-[11px]">
            {isHost ? "Giảng viên (Host)" : "Học viên"}
          </Badge>
        </div>
      </div>

      {/* Host Contextual Attention Notices Popover Strip (Non-intrusive) */}
      {isHost && noticesPanelOpen && (
        <Card
          data-testid="host-attention-notices-panel"
          className="p-3 bg-surface border-border space-y-2"
        >
          <div className="flex items-center justify-between gap-2">
            <p className="text-xs font-semibold text-foreground">
              Thông báo quan sát theo ngữ cảnh ({activeNotices.length})
            </p>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              className="h-6 px-2 text-xs"
              onClick={() => setNoticesPanelOpen(false)}
            >
              Thu gọn
            </Button>
          </div>
          {activeNotices.length === 0 ? (
            <p className="text-xs text-muted-foreground">
              Chưa có tín hiệu bất thường nào vượt ngưỡng trong buổi học này.
            </p>
          ) : (
            <div className="max-h-48 overflow-y-auto space-y-2">
              {activeNotices.map((notice) => (
                <div
                  key={notice.alert_id}
                  data-testid={`attention-notice-${notice.alert_id}`}
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-lg border border-border/80 bg-muted/25 px-3 py-2 text-xs"
                >
                  <div className="min-w-0 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge
                        variant={
                          notice.severity === "HIGH" ? "destructive" : "outline"
                        }
                        className="text-[10px]"
                      >
                        {notice.severity}
                      </Badge>
                      <span className="font-semibold text-foreground">
                        {notice.student_name}
                      </span>
                      <span className="text-muted-foreground">
                        ·{" "}
                        {new Date(notice.occurred_at).toLocaleTimeString(
                          "vi-VN",
                          {
                            hour: "2-digit",
                            minute: "2-digit",
                          },
                        )}
                      </span>
                    </div>
                    <p className="font-medium text-foreground">
                      {notice.title}
                    </p>
                    <p className="text-muted-foreground">{notice.message}</p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {notice.status === "ACTIVE" && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-7 px-2 text-[11px] gap-1"
                        disabled={acknowledgeNoticeMutation.isPending}
                        onClick={() =>
                          acknowledgeNoticeMutation.mutate(notice.alert_id)
                        }
                      >
                        <Check className="size-3" aria-hidden="true" />
                        Đã xem
                      </Button>
                    )}
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      className="h-7 px-2 text-[11px]"
                      disabled={resolveNoticeMutation.isPending}
                      onClick={() =>
                        resolveNoticeMutation.mutate(notice.alert_id)
                      }
                    >
                      Đóng
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      {/* Student Clear Privacy Notice (Non-intrusive) */}
      {!isHost && (
        <div
          data-testid="student-ai-disclosure"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface px-3.5 py-2 text-xs text-muted-foreground"
        >
          <div className="flex items-center gap-2 min-w-0">
            <ShieldCheck
              className="size-4 text-primary shrink-0"
              aria-hidden="true"
            />
            <span>
              Hệ thống đang theo dõi mức độ chú ý qua camera ở chế độ nền (chỉ
              lưu tín hiệu quan sát, không lưu video).
            </span>
          </div>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            className="h-7 px-2 text-xs gap-1 shrink-0"
            onClick={() => setStudentAiConsent((v) => !v)}
          >
            {studentAiConsent ? (
              <>
                <EyeOff className="size-3.5" aria-hidden="true" />
                Tạm tắt quan sát
              </>
            ) : (
              <>
                <Eye className="size-3.5" aria-hidden="true" />
                Bật lại quan sát
              </>
            )}
          </Button>
        </div>
      )}

      {rtc.mediaError && (
        <div className="rounded-lg border border-destructive/30 bg-destructive/10 px-4 py-2 text-xs text-destructive flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertCircle className="size-4 shrink-0" aria-hidden="true" />
            <span>{rtc.mediaError}</span>
          </div>
          <Button
            size="sm"
            variant="ghost"
            className="h-6 text-xs"
            onClick={rtc.clearMediaError}
          >
            Đóng
          </Button>
        </div>
      )}

      {/* Stage + Optional Side Drawer */}
      <div className="flex-1 grid gap-4 lg:grid-cols-12 min-h-0">
        <div
          className={
            sidePanel === "none"
              ? "lg:col-span-12"
              : "lg:col-span-8 xl:col-span-9"
          }
        >
          <div className={`grid gap-3 h-full ${gridColsClass}`}>
            {/* Local Screen Share Tile */}
            {rtc.screenSharing && rtc.screenStream && (
              <div className="relative aspect-video rounded-xl overflow-hidden bg-foreground border border-primary/50">
                <MediaStreamVideo
                  stream={rtc.screenStream}
                  muted
                  className="size-full object-contain bg-black"
                />
                <div className="absolute bottom-2.5 left-2.5 rounded-md bg-black/70 px-2.5 py-1 text-xs font-medium text-white flex items-center gap-1.5">
                  <MonitorUp className="size-3.5 text-primary" />
                  Màn hình chia sẻ của bạn
                </div>
              </div>
            )}

            {/* Local Self Tile */}
            <div className="relative aspect-video rounded-xl overflow-hidden bg-foreground/95 border border-border flex items-center justify-center">
              {rtc.cameraEnabled && rtc.localMediaStream ? (
                <MediaStreamVideo
                  stream={rtc.localMediaStream}
                  muted
                  className="size-full object-cover"
                />
              ) : (
                <div className="flex flex-col items-center gap-2">
                  <div className="flex size-16 items-center justify-center rounded-full bg-primary text-primary-foreground text-lg font-bold">
                    {getInitials(user?.full_name || user?.email || "B")}
                  </div>
                  <span className="text-xs text-surface/80">
                    Camera đang tắt
                  </span>
                </div>
              )}

              <div className="absolute bottom-2.5 left-2.5 right-2.5 flex items-center justify-between gap-2">
                <span className="rounded-md bg-black/70 px-2.5 py-1 text-xs font-medium text-white truncate">
                  Bạn ({isHost ? "Giảng viên" : "Học viên"})
                </span>
                <span className="rounded-md bg-black/70 p-1.5 text-white">
                  {rtc.micEnabled ? (
                    <Mic className="size-3.5 text-success" />
                  ) : (
                    <MicOff className="size-3.5 text-destructive" />
                  )}
                </span>
              </div>
            </div>

            {/* Remote Joined Participants */}
            {remoteParticipants.map((p) => {
              const stream = rtc.remoteStreams[p.user_id] ?? null
              const pcState = rtc.peerConnectionStates[p.user_id]
              return (
                <div
                  key={p.user_id}
                  data-testid={`participant-tile-${p.user_id}`}
                  className="relative aspect-video rounded-xl overflow-hidden bg-foreground/95 border border-border flex items-center justify-center"
                >
                  {stream ? (
                    <MediaStreamVideo
                      stream={stream}
                      className="size-full object-cover"
                    />
                  ) : (
                    <div className="flex flex-col items-center gap-2 px-3 text-center">
                      <div className="flex size-16 items-center justify-center rounded-full bg-secondary text-secondary-foreground text-lg font-bold">
                        {getInitials(p.full_name || p.email || "U")}
                      </div>
                      <span className="text-[11px] text-surface/75">
                        {pcState === "connected"
                          ? "Đã kết nối WebRTC (chưa bật camera)"
                          : pcState
                            ? `WebRTC: ${pcState}`
                            : "Đang chờ thiết lập luồng media"}
                      </span>
                    </div>
                  )}

                  <div className="absolute bottom-2.5 left-2.5 right-2.5 flex items-center justify-between gap-2">
                    <span className="rounded-md bg-black/70 px-2.5 py-1 text-xs font-medium text-white truncate">
                      {p.full_name}{" "}
                      {p.room_role === "HOST" ? "· Giảng viên" : ""}
                    </span>
                    <div className="flex items-center gap-1 rounded-md bg-black/70 p-1.5 text-white">
                      {p.screen_sharing && (
                        <MonitorUp className="size-3.5 text-primary" />
                      )}
                      {p.mic_enabled ? (
                        <Mic className="size-3.5 text-success" />
                      ) : (
                        <MicOff className="size-3.5 text-destructive" />
                      )}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Collapsible Side Panel: Participants or Chat */}
        {sidePanel !== "none" && (
          <Card className="lg:col-span-4 xl:col-span-3 flex flex-col bg-surface overflow-hidden max-h-[540px]">
            <div className="flex border-b border-border">
              <button
                type="button"
                className={`flex-1 py-2.5 text-xs font-semibold border-b-2 transition-colors ${
                  sidePanel === "participants"
                    ? "border-primary text-primary bg-primary-soft/30"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                }`}
                onClick={() => setSidePanel("participants")}
              >
                Người tham gia ({joinedParticipants.length})
              </button>
              <button
                type="button"
                className={`flex-1 py-2.5 text-xs font-semibold border-b-2 transition-colors ${
                  sidePanel === "chat"
                    ? "border-primary text-primary bg-primary-soft/30"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                }`}
                onClick={() => setSidePanel("chat")}
              >
                Trò chuyện ({messages.length})
              </button>
            </div>

            {sidePanel === "participants" ? (
              <div className="flex-1 overflow-y-auto divide-y divide-border/70 p-3 space-y-2">
                {participants.map((p) => (
                  <div
                    key={p.user_id}
                    className="flex items-center justify-between gap-2 pt-2 first:pt-0"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-foreground truncate">
                        {p.full_name}
                        {p.user_id === user?.id ? " (Bạn)" : ""}
                      </p>
                      <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
                        <span>
                          {p.room_role === "HOST" ? "Giảng viên" : "Học viên"}
                        </span>
                        <span>·</span>
                        <span>
                          {p.participant_status === "JOINED"
                            ? "Trong phòng"
                            : p.participant_status === "LOBBY"
                              ? "Phòng chờ"
                              : "Đã rời"}
                        </span>
                      </div>
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0">
                      {p.mic_enabled ? (
                        <Mic className="size-3.5 text-success" />
                      ) : (
                        <MicOff className="size-3.5 text-muted-foreground" />
                      )}
                      {p.camera_enabled ? (
                        <Video className="size-3.5 text-primary" />
                      ) : (
                        <VideoOff className="size-3.5 text-muted-foreground" />
                      )}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="flex-1 flex flex-col min-h-0">
                <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
                  {messages.length === 0 ? (
                    <p className="text-xs text-muted-foreground text-center py-6">
                      Chưa có tin nhắn nào trong buổi học này.
                    </p>
                  ) : (
                    messages.map((m) => (
                      <div key={m.id} className="space-y-0.5 text-xs">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-foreground">
                            {m.sender_name}
                            {m.sender_room_role === "HOST" && (
                              <span className="ml-1 text-[10px] font-medium text-primary">
                                · Giảng viên
                              </span>
                            )}
                          </span>
                          <span className="text-[10px] text-muted-foreground">
                            {new Date(m.created_at).toLocaleTimeString(
                              "vi-VN",
                              {
                                hour: "2-digit",
                                minute: "2-digit",
                              },
                            )}
                          </span>
                        </div>
                        <p className="text-foreground/90 rounded-lg bg-muted/50 px-2.5 py-1.5">
                          {m.message_text}
                        </p>
                      </div>
                    ))
                  )}
                </div>
                <form
                  onSubmit={handleChatSubmit}
                  className="p-2.5 border-t border-border flex items-center gap-2"
                >
                  <Input
                    value={chatInput}
                    onChange={(e) => setChatInput(e.target.value)}
                    placeholder="Nhập tin nhắn lớp học..."
                    className="h-8 text-xs"
                  />
                  <Button
                    type="submit"
                    size="sm"
                    className="h-8 px-2.5"
                    disabled={
                      !chatInput.trim() || sendMessageMutation.isPending
                    }
                    aria-label="Gửi tin nhắn"
                  >
                    <Send className="size-3.5" aria-hidden="true" />
                  </Button>
                </form>
              </div>
            )}
          </Card>
        )}
      </div>

      {/* Bottom Meeting Controls */}
      <div className="rounded-xl border border-border bg-surface px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant={rtc.micEnabled ? "default" : "outline"}
            disabled={!canUseMic}
            className="gap-1.5 h-9"
            onClick={() => void rtc.toggleMicrophone(true)}
            title={
              canUseMic
                ? "Bật hoặc tắt Microphone"
                : "Giảng viên đã tắt quyền Microphone của học viên"
            }
          >
            {rtc.micEnabled ? (
              <Mic className="size-4" aria-hidden="true" />
            ) : (
              <MicOff className="size-4" aria-hidden="true" />
            )}
            <span className="hidden sm:inline">
              {rtc.micEnabled ? "Tắt Mic" : "Bật Mic"}
            </span>
          </Button>

          <Button
            type="button"
            size="sm"
            variant={rtc.cameraEnabled ? "default" : "outline"}
            disabled={!canUseCam}
            className="gap-1.5 h-9"
            onClick={() => void rtc.toggleCamera(true)}
            title={
              canUseCam
                ? "Bật hoặc tắt Camera"
                : "Giảng viên đã tắt quyền Camera của học viên"
            }
          >
            {rtc.cameraEnabled ? (
              <Video className="size-4" aria-hidden="true" />
            ) : (
              <VideoOff className="size-4" aria-hidden="true" />
            )}
            <span className="hidden sm:inline">
              {rtc.cameraEnabled ? "Tắt Cam" : "Bật Cam"}
            </span>
          </Button>

          {canUseScreen && (
            <Button
              type="button"
              size="sm"
              variant={rtc.screenSharing ? "default" : "outline"}
              className="gap-1.5 h-9"
              onClick={() => void rtc.toggleScreenShare()}
            >
              <MonitorUp className="size-4" aria-hidden="true" />
              <span className="hidden sm:inline">
                {rtc.screenSharing ? "Dừng chia sẻ" : "Chia sẻ màn hình"}
              </span>
            </Button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant="outline"
            className="gap-1.5 h-9"
            onClick={() => void handleCopyInvite()}
          >
            <Copy className="size-4" aria-hidden="true" />
            <span className="hidden md:inline">Sao chép lời mời</span>
          </Button>

          <Button
            type="button"
            size="sm"
            variant={sidePanel === "participants" ? "secondary" : "outline"}
            className="gap-1.5 h-9"
            onClick={() =>
              setSidePanel((cur) =>
                cur === "participants" ? "none" : "participants",
              )
            }
          >
            <Users className="size-4" aria-hidden="true" />
            <span>{joinedParticipants.length}</span>
          </Button>

          <Button
            type="button"
            size="sm"
            variant={sidePanel === "chat" ? "secondary" : "outline"}
            className="gap-1.5 h-9"
            onClick={() =>
              setSidePanel((cur) => (cur === "chat" ? "none" : "chat"))
            }
          >
            <MessageSquare className="size-4" aria-hidden="true" />
            <span className="hidden md:inline">Chat</span>
          </Button>

          <Button
            type="button"
            size="sm"
            variant="outline"
            className="gap-1.5 h-9 text-destructive border-destructive/30 hover:bg-destructive/10"
            disabled={leaveMutation.isPending}
            onClick={() => leaveMutation.mutate()}
          >
            <PhoneOff className="size-4" aria-hidden="true" />
            Rời phòng
          </Button>

          {isHost && (
            <Button
              type="button"
              size="sm"
              variant="destructive"
              className="gap-1.5 h-9"
              onClick={() => setConfirmEndOpen(true)}
            >
              <CheckCircle2 className="size-4" aria-hidden="true" />
              Kết thúc buổi học
            </Button>
          )}
        </div>
      </div>

      {/* Confirm End Meeting Dialog (Host Only) */}
      <Dialog open={confirmEndOpen} onOpenChange={setConfirmEndOpen}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Kết thúc buổi học cho cả lớp?</DialogTitle>
            <DialogDescription>
              Phòng học sẽ chuyển sang trạng thái đã kết thúc và ngắt kết nối
              của tất cả học viên đang tham gia.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setConfirmEndOpen(false)}>
              Tiếp tục dạy
            </Button>
            <Button
              variant="destructive"
              disabled={endMutation.isPending}
              onClick={() => endMutation.mutate()}
            >
              {endMutation.isPending ? "Đang kết thúc..." : "Xác nhận kết thúc"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
