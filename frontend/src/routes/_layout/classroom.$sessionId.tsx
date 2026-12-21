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
  BellOff,
  Calendar,
  Check,
  CheckCircle2,
  Copy,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  MonitorUp,
  PhoneOff,
  Send,
  ShieldCheck,
  Users,
  Video,
  VideoOff,
} from "lucide-react"
import { type FormEvent, useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { BACK_NAV_CLASSNAME } from "@/components/DesignSystem/AdaptivePrimitives"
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
import {
  type ClassroomAttentionNoticeItem,
  type ClassroomChatMessageItem,
  type ClassroomParticipantItem,
  ClassroomService,
} from "@/services/classroomService"
import { TeacherService } from "@/services/teacherService"
import { getInitials } from "@/utils"
import { setActiveClassroom } from "@/utils/activeClassroom"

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
    const tryPlay = () => {
      void el.play().catch(() => {})
    }
    el.addEventListener("loadedmetadata", tryPlay)
    if (stream) {
      tryPlay()
    }
    return () => {
      el.removeEventListener("loadedmetadata", tryPlay)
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

function MediaStreamAudio({
  stream,
  unlockEpoch = 0,
  onAutoplayBlocked,
}: {
  stream: MediaStream | null
  unlockEpoch?: number
  onAutoplayBlocked?: () => void
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const onBlockedRef = useRef(onAutoplayBlocked)
  onBlockedRef.current = onAutoplayBlocked

  // biome-ignore lint/correctness/useExhaustiveDependencies: unlockEpoch intentionally triggers retry playback after user gesture
  useEffect(() => {
    const el = audioRef.current
    if (!el) return
    if (el.srcObject !== stream) {
      el.srcObject = stream
    }
    if (!stream) return

    const tryPlay = () => {
      const liveAudioTracks = stream
        .getAudioTracks()
        .filter((t) => t.readyState === "live")
      if (liveAudioTracks.length === 0) return
      void el.play().catch((err: unknown) => {
        const name =
          err && typeof err === "object" && "name" in err
            ? String((err as { name: string }).name)
            : ""
        if (name === "NotAllowedError") {
          onBlockedRef.current?.()
        }
      })
    }

    const trackedAudio = new Set<MediaStreamTrack>()
    const bindTrack = (track: MediaStreamTrack) => {
      if (track.kind !== "audio" || trackedAudio.has(track)) return
      trackedAudio.add(track)
      track.addEventListener("unmute", tryPlay)
    }

    for (const t of stream.getAudioTracks()) {
      bindTrack(t)
    }

    const handleAddTrack = (evt: MediaStreamTrackEvent) => {
      if (evt.track.kind === "audio") {
        bindTrack(evt.track)
        tryPlay()
      }
    }

    el.addEventListener("loadedmetadata", tryPlay)
    stream.addEventListener("addtrack", handleAddTrack)
    tryPlay()

    return () => {
      el.removeEventListener("loadedmetadata", tryPlay)
      stream.removeEventListener("addtrack", handleAddTrack)
      for (const t of trackedAudio) {
        t.removeEventListener("unmute", tryPlay)
      }
    }
  }, [stream, unlockEpoch])

  if (!stream || stream.getAudioTracks().length === 0) return null
  return (
    // biome-ignore lint/a11y/useMediaCaption: live WebRTC peer audio stream has no pre-recorded captions
    <audio ref={audioRef} autoPlay playsInline className="sr-only" />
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
  const { user, isUserLoading, isAdmin, isTeacher, isStudent } = useAuth()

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
  const [attentionAlertsMuted, setAttentionAlertsMuted] = useState(() => {
    try {
      return (
        window.sessionStorage.getItem(`classroom_mute_alerts:${sessionId}`) ===
        "1"
      )
    } catch {
      return false
    }
  })
  const [selectedNotice, setSelectedNotice] =
    useState<ClassroomAttentionNoticeItem | null>(null)
  const [audioAutoplayBlocked, setAudioAutoplayBlocked] = useState(false)
  const [audioUnlockEpoch, setAudioUnlockEpoch] = useState(0)
  const lobbyEnteredRef = useRef(false)
  const explicitlyLeftRef = useRef(false)
  const reenterMediaSyncedRef = useRef(false)
  const seenNoticeIdsRef = useRef<Set<string>>(new Set())
  const noticesHydratedRef = useRef(false)
  const attentionAlertsMutedRef = useRef(attentionAlertsMuted)

  useEffect(() => {
    attentionAlertsMutedRef.current = attentionAlertsMuted
    try {
      window.sessionStorage.setItem(
        `classroom_mute_alerts:${sessionId}`,
        attentionAlertsMuted ? "1" : "0",
      )
    } catch {
      // Ignore storage access errors in restricted browsers
    }
  }, [attentionAlertsMuted, sessionId])

  const handleToggleAttentionAlertsMuted = () => {
    const next = !attentionAlertsMuted
    attentionAlertsMutedRef.current = next
    setAttentionAlertsMuted(next)
    if (next) {
      setNoticesPanelOpen(false)
    } else {
      setNoticesPanelOpen(true)
    }
  }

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
      return status === "LIVE" && inMeeting ? 2500 : 12000
    },
  })

  // Synchronize initial server participants, messages & contextual notices when query refreshes
  useEffect(() => {
    if (sessionDetail) {
      setLiveParticipants(sessionDetail.participants)
      setLiveMessages(sessionDetail.messages)
      if (Array.isArray(sessionDetail.attention_notices)) {
        if (!noticesHydratedRef.current) {
          for (const notice of sessionDetail.attention_notices) {
            seenNoticeIdsRef.current.add(notice.alert_id)
          }
          noticesHydratedRef.current = true
          if (
            !attentionAlertsMutedRef.current &&
            sessionDetail.attention_notices.some(
              (n) => n.status === "ACTIVE" && !n.recovered,
            )
          ) {
            setNoticesPanelOpen(true)
          }
        } else {
          for (const notice of sessionDetail.attention_notices) {
            if (
              notice.status === "ACTIVE" &&
              !notice.recovered &&
              !seenNoticeIdsRef.current.has(notice.alert_id)
            ) {
              seenNoticeIdsRef.current.add(notice.alert_id)
              if (!attentionAlertsMutedRef.current) {
                setNoticesPanelOpen(true)
                toast.warning(notice.title, {
                  description: notice.message,
                })
              }
            }
          }
        }
        setAttentionNotices(sessionDetail.attention_notices)
      }
    }
  }, [sessionDetail])

  // Auto-reenter active meeting if user navigated away while still JOINED on the server
  useEffect(() => {
    if (!sessionDetail || !user?.id || explicitlyLeftRef.current) return
    if (sessionDetail.status !== "LIVE") return
    const selfParticipant = sessionDetail.participants.find(
      (p) => p.user_id === user.id,
    )
    if (selfParticipant?.participant_status === "JOINED") {
      if (!inMeeting) {
        setInMeeting(true)
      }
      setActiveClassroom({
        sessionId: sessionDetail.id,
        title: sessionDetail.title,
        className: sessionDetail.class_name,
      })
    }
  }, [sessionDetail, user?.id, inMeeting])

  // Register user in lobby cleanly once room is open (only when not already JOINED)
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
    const selfParticipant = sessionDetail.participants.find(
      (p) => p.user_id === user?.id,
    )
    if (selfParticipant?.participant_status === "JOINED") {
      return
    }
    lobbyEnteredRef.current = true
    void ClassroomService.enterLobby(sessionDetail.id)
      .then((updated) => {
        setLiveParticipants(updated.participants)
      })
      .catch(() => undefined)
  }, [sessionDetail, inMeeting, user?.id])

  // Force exit meeting stage if host ends session remotely
  useEffect(() => {
    if (
      sessionDetail &&
      (sessionDetail.status === "ENDED" || sessionDetail.status === "CANCELLED")
    ) {
      setInMeeting(false)
      setActiveClassroom(null)
    }
  }, [sessionDetail])

  const isCreatorHost = Boolean(
    user?.id && sessionDetail && sessionDetail.host_id === user.id,
  )

  const isStudentInLiveMeeting = Boolean(
    inMeeting &&
      sessionDetail &&
      sessionDetail.status === "LIVE" &&
      !isCreatorHost,
  )

  useEffect(() => {
    if (!audioAutoplayBlocked) return
    const unlock = () => {
      setAudioUnlockEpoch((n) => n + 1)
      setAudioAutoplayBlocked(false)
    }
    window.addEventListener("pointerdown", unlock, { once: true })
    window.addEventListener("keydown", unlock, { once: true })
    return () => {
      window.removeEventListener("pointerdown", unlock)
      window.removeEventListener("keydown", unlock)
    }
  }, [audioAutoplayBlocked])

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
    preferredSignalingTransport:
      sessionDetail?.media_capabilities?.signaling_transport,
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
      if (participant.camera_enabled) {
        setAttentionNotices((prev) =>
          prev.map((item) =>
            item.student_id === participant.user_id &&
            (item.signal_type === "CAMERA_DISABLED" ||
              item.title.endsWith(": tắt cam"))
              ? { ...item, status: "RESOLVED" }
              : item,
          ),
        )
      }
    },
    onChatMessage: (msg) => {
      setLiveMessages((prev) => {
        const list = prev ? [...prev] : []
        if (list.some((m) => m.id === msg.id)) return list
        return [...list, msg]
      })
    },
    onAttentionNotice: (notice) => {
      seenNoticeIdsRef.current.add(notice.alert_id)
      setAttentionNotices((prev) => {
        const filtered = prev.filter(
          (item) => item.alert_id !== notice.alert_id,
        )
        return [notice, ...filtered]
      })
      if (
        notice.status === "ACTIVE" &&
        !notice.recovered &&
        !attentionAlertsMutedRef.current
      ) {
        setNoticesPanelOpen(true)
        toast.warning(notice.title, {
          description: notice.message,
        })
      }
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

  const studentMonitoring = useCameraMonitoring({
    classroomSessionId: sessionDetail?.id,
    enabled: isStudentInLiveMeeting,
    userConsent: true,
    externalCameraEnabled: rtc.cameraEnabled,
    externalMediaStream: rtc.localMediaStream,
  })
  const stopMonitoringRef = useRef(studentMonitoring.stopMonitoring)
  stopMonitoringRef.current = studentMonitoring.stopMonitoring

  // On reload re-entry, reset stale DB media flags if local tracks are not active
  useEffect(() => {
    if (
      !inMeeting ||
      !sessionDetail ||
      sessionDetail.status !== "LIVE" ||
      !user?.id ||
      reenterMediaSyncedRef.current
    ) {
      return
    }
    const selfParticipant = sessionDetail.participants.find(
      (p) => p.user_id === user.id,
    )
    if (
      selfParticipant?.participant_status === "JOINED" &&
      (selfParticipant.camera_enabled ||
        selfParticipant.mic_enabled ||
        selfParticipant.screen_sharing) &&
      !rtc.cameraEnabled &&
      !rtc.micEnabled &&
      !rtc.screenSharing
    ) {
      reenterMediaSyncedRef.current = true
      void ClassroomService.updateMediaState(sessionDetail.id, {
        mic_enabled: false,
        camera_enabled: false,
        screen_sharing: false,
      }).catch(() => undefined)
    } else if (selfParticipant?.participant_status === "JOINED") {
      reenterMediaSyncedRef.current = true
    }
  }, [
    inMeeting,
    sessionDetail,
    user?.id,
    rtc.cameraEnabled,
    rtc.micEnabled,
    rtc.screenSharing,
  ])

  // Periodically ask signaling server for connected peers if any remote tile lacks a PC
  const remoteParticipantsForSync = (
    liveParticipants ??
    sessionDetail?.participants ??
    []
  ).filter((p) => p.participant_status === "JOINED" && p.user_id !== user?.id)
  const missingPeerConnection = remoteParticipantsForSync.some((p) => {
    if (rtc.failedPeers[p.user_id]) return false
    const state = rtc.peerConnectionStates[p.user_id]
    return !state || state === "failed" || state === "closed"
  })
  useEffect(() => {
    if (
      !inMeeting ||
      rtc.signalingStatus !== "connected" ||
      !missingPeerConnection
    ) {
      return
    }
    const initialTimer = setTimeout(() => {
      rtc.syncPeers()
    }, 2500)
    const timer = setInterval(() => {
      rtc.syncPeers()
    }, 3000)
    return () => {
      clearTimeout(initialTimer)
      clearInterval(timer)
    }
  }, [inMeeting, rtc.signalingStatus, missingPeerConnection, rtc.syncPeers])

  const joinMutation = useMutation({
    mutationFn: () =>
      ClassroomService.joinSession(sessionId, {
        mic_enabled: rtc.micEnabled,
        camera_enabled: rtc.cameraEnabled,
        screen_sharing: rtc.screenSharing,
      }),
    onSuccess: (detail) => {
      explicitlyLeftRef.current = false
      setLiveParticipants(detail.participants)
      setLiveMessages(detail.messages)
      setInMeeting(true)
      setActiveClassroom({
        sessionId: detail.id,
        title: detail.title,
        className: detail.class_name,
      })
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
      explicitlyLeftRef.current = true
      setActiveClassroom(null)
      if (!isCreatorHost) {
        await stopMonitoringRef.current()
      }
      return ClassroomService.leaveSession(sessionId)
    },
    onSuccess: () => {
      rtc.stopAllLocalMedia()
      setInMeeting(false)
      setActiveClassroom(null)
      queryClient.invalidateQueries({ queryKey: ["classroomSessions"] })
      if (isCreatorHost) {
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
      setActiveClassroom(null)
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
      void queryClient.invalidateQueries({
        queryKey: ["classroomSession", sessionId],
      })
    },
    onError: (err: unknown, alertId: string) => {
      const httpStatus = (err as { response?: { status?: number } })?.response
        ?.status
      if (httpStatus === 404) {
        setAttentionNotices((prev) =>
          prev.filter((n) => n.alert_id !== alertId),
        )
        toast.info("Thông báo này đã được cập nhật trước đó.")
        void refetch()
        return
      }
      toast.error("Không thể cập nhật trạng thái thông báo.")
    },
  })

  const resolveNoticeMutation = useMutation({
    mutationFn: (alertId: string) =>
      TeacherService.resolveAlert(
        alertId,
        "Đã ghi nhận trong buổi học trực tuyến",
      ),
    onSuccess: (_, alertId) => {
      setAttentionNotices((prev) => prev.filter((n) => n.alert_id !== alertId))
      void queryClient.invalidateQueries({
        queryKey: ["classroomSession", sessionId],
      })
    },
    onError: (err: unknown, alertId: string) => {
      const httpStatus = (err as { response?: { status?: number } })?.response
        ?.status
      if (httpStatus === 404) {
        setAttentionNotices((prev) =>
          prev.filter((n) => n.alert_id !== alertId),
        )
        toast.info("Thông báo này đã được cập nhật trước đó.")
        void refetch()
        return
      }
      toast.error("Không thể đóng thông báo.")
    },
  })

  const endMutation = useMutation({
    mutationFn: () => ClassroomService.endSession(sessionId),
    onSuccess: (detail) => {
      explicitlyLeftRef.current = true
      setActiveClassroom(null)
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
    const errorBackTarget: {
      to: string
      params?: Record<string, string>
      search?: Record<string, string>
      label: string
    } =
      isTeacher && !isStudent
        ? {
            to: "/teacher",
            search: { tab: "classroom" },
            label: "Quay lại Lớp học của tôi",
          }
        : isAdmin && !isStudent
          ? {
              to: "/admin/$section",
              params: { section: "classes" },
              label: "Quay lại Quản lý Lớp học",
            }
          : {
              to: "/courses",
              label: "Quay lại Khóa học & Lớp học",
            }

    return (
      <div className="max-w-lg mx-auto my-10 space-y-4">
        <div>
          <Link
            to={errorBackTarget.to as never}
            params={errorBackTarget.params as never}
            search={errorBackTarget.search as never}
            className={BACK_NAV_CLASSNAME}
          >
            <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
            {errorBackTarget.label}
          </Link>
        </div>
        <Card
          data-testid="classroom-error"
          className="p-6 text-center space-y-4 bg-surface"
        >
          <AlertCircle className="size-10 text-destructive mx-auto" />
          <h1 className="text-xl font-bold text-foreground">
            {status === 403
              ? "Bạn chưa có quyền tham gia phòng học này"
              : "Không tìm thấy phòng học"}
          </h1>
          <p className="text-sm text-muted-foreground">
            {status === 403
              ? "Chỉ giảng viên tạo phòng hoặc học viên của lớp học này mới có thể tham gia buổi học."
              : "Liên kết phòng học không tồn tại hoặc đã bị xóa."}
          </p>
        </Card>
      </div>
    )
  }

  const participants = liveParticipants ?? sessionDetail.participants
  const messages = liveMessages ?? sessionDetail.messages
  const isHost = Boolean(user?.id && sessionDetail.host_id === user.id)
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
        className="max-w-3xl mx-auto space-y-4 py-4"
      >
        <div>
          <Link
            to={isHost ? "/teacher" : "/courses/$courseId"}
            params={isHost ? {} : { courseId: sessionDetail.course_id }}
            className={BACK_NAV_CLASSNAME}
          >
            <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
            {isHost ? "Quay lại Lớp học của tôi" : "Quay lại khóa học"}
          </Link>
        </div>

        <Card className="p-6 space-y-5 bg-surface">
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
            className={BACK_NAV_CLASSNAME}
          >
            <ArrowLeft className="size-3.5 shrink-0" aria-hidden="true" />
            {isHost ? "Quay lại Lớp học của tôi" : "Quay lại khóa học"}
          </Link>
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
                  {rtc.micEnabled ? "Mic đang bật" : "Mở Micro"}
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
                  {rtc.cameraEnabled ? "Camera đang bật" : "Mở Camera"}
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
                        ? "Chưa bắt đầu"
                        : "Phòng chờ"}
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
  const remoteScreenShares = remoteParticipants.filter((p) => p.screen_sharing)
  const totalGridTiles =
    1 +
    remoteParticipants.length +
    (rtc.screenSharing && rtc.screenStream ? 1 : 0) +
    remoteScreenShares.length

  const gridColsClass =
    totalGridTiles <= 1
      ? "grid-cols-1 max-w-3xl mx-auto"
      : totalGridTiles === 2
        ? "grid-cols-1 md:grid-cols-2"
        : "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3"

  const activeNotices = attentionNotices.filter(
    (n) => n.status === "ACTIVE" || n.status === "ACKNOWLEDGED",
  )

  return (
    <div
      data-testid="classroom-active-meeting"
      className="flex flex-col gap-3 min-h-[calc(100vh-11rem)]"
    >
      {!isHost && (
        <video
          ref={studentMonitoring.videoRef}
          autoPlay
          muted
          playsInline
          tabIndex={-1}
          data-testid="student-monitoring-video"
          className="pointer-events-none fixed left-0 top-0 h-px w-px opacity-0"
        />
      )}

      {/* Top Meeting Bar */}
      <div className="flex items-center justify-between gap-3">
        <h1 className="font-semibold text-base sm:text-lg text-foreground truncate">
          {sessionDetail.class_name}
        </h1>

        {isHost && (
          <div className="flex items-center gap-2 shrink-0">
            <Button
              type="button"
              size="sm"
              variant={noticesPanelOpen ? "secondary" : "outline"}
              data-testid="host-open-attention-notices-btn"
              className="h-8 text-xs gap-1.5"
              onClick={() => {
                if (attentionAlertsMuted) {
                  attentionAlertsMutedRef.current = false
                  setAttentionAlertsMuted(false)
                  setNoticesPanelOpen(true)
                } else {
                  setNoticesPanelOpen((prev) => !prev)
                }
              }}
            >
              {attentionAlertsMuted ? (
                <BellOff className="size-3.5" aria-hidden="true" />
              ) : (
                <Bell className="size-3.5" aria-hidden="true" />
              )}
              Thông báo ({activeNotices.length})
            </Button>
            <span className="text-sm text-muted-foreground select-none">
              Tắt thông báo
            </span>
            <button
              type="button"
              role="switch"
              aria-checked={attentionAlertsMuted}
              aria-label="Tắt thông báo"
              data-testid="host-toggle-attention-alerts"
              onClick={handleToggleAttentionAlertsMuted}
              className={`relative inline-flex h-5 w-9 shrink-0 cursor-pointer items-center rounded-full border-2 border-transparent transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 ${
                attentionAlertsMuted ? "bg-primary" : "bg-muted-foreground/30"
              }`}
            >
              <span
                aria-hidden="true"
                className={`pointer-events-none block size-4 rounded-full bg-white shadow-sm transition-transform ${
                  attentionAlertsMuted ? "translate-x-4" : "translate-x-0"
                }`}
              />
            </button>
          </div>
        )}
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
                  className={`flex flex-col sm:flex-row sm:items-center justify-between gap-2 rounded-lg border border-border/80 bg-muted/25 px-3 py-2 text-xs ${notice.recovered ? "opacity-75" : ""}`}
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
                      {notice.recovered && (
                        <Badge
                          variant="secondary"
                          className="text-[10px] bg-success/15 text-success border border-success/30"
                        >
                          Đã trở lại bình thường
                        </Badge>
                      )}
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
                    {(notice.duration_seconds != null ||
                      (notice.occurrence_count != null &&
                        notice.occurrence_count > 1)) && (
                      <div className="flex flex-wrap gap-2 pt-0.5 text-[11px] text-muted-foreground font-mono">
                        {notice.duration_seconds != null && (
                          <span>Thời lượng: {notice.duration_seconds}s</span>
                        )}
                        {notice.occurrence_count != null &&
                          notice.occurrence_count > 1 && (
                            <span>Lặp lại: {notice.occurrence_count} lần</span>
                          )}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    {(notice.evidence_summary ||
                      (notice.source_observation_ids?.length ?? 0) > 0) && (
                      <Button
                        type="button"
                        size="sm"
                        variant="ghost"
                        className="h-7 px-2 text-[11px]"
                        onClick={() => setSelectedNotice(notice)}
                      >
                        Chi tiết
                      </Button>
                    )}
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

      {/* Student Clear Privacy Notice (Mandatory observation during live class; no opt-out) */}
      {!isHost && (
        <div
          data-testid="student-ai-disclosure"
          className="flex flex-wrap items-center gap-2 rounded-lg border border-border bg-surface px-3.5 py-2 text-xs text-muted-foreground"
        >
          <ShieldCheck
            className="size-4 text-primary shrink-0"
            aria-hidden="true"
          />
          <span>
            Hệ thống đang ghi nhận tín hiệu quan sát qua camera ở chế độ nền
            (không đo trực tiếp mức độ chú ý, chỉ lưu tín hiệu tham khảo, không
            lưu video).
          </span>
          {studentMonitoring.imageQualityState === "LOW_VISIBILITY" && (
            <Badge
              variant="outline"
              className="text-[11px] bg-warning/15 text-warning border-warning/30 shrink-0"
            >
              Ánh sáng yếu
            </Badge>
          )}
          {studentMonitoring.configError && (
            <Badge variant="destructive" className="text-[11px] shrink-0">
              Lỗi tải cấu hình
            </Badge>
          )}
          <Badge
            variant="outline"
            data-testid="student-cv-status-badge"
            className="text-[11px] font-normal shrink-0"
          >
            {studentMonitoring.mediaPipeStatus === "active"
              ? "CV hoạt động"
              : studentMonitoring.mediaPipeStatus === "initializing"
                ? "Đang tải mô hình CV..."
                : studentMonitoring.mediaPipeStatus === "paused"
                  ? "Camera đang tắt"
                  : "Chế độ cơ bản"}
          </Badge>
        </div>
      )}

      {audioAutoplayBlocked && (
        <button
          type="button"
          data-testid="classroom-audio-unlock-banner"
          onClick={() => {
            setAudioUnlockEpoch((n) => n + 1)
            setAudioAutoplayBlocked(false)
          }}
          className="rounded-lg border border-warning/40 bg-warning/15 px-4 py-2 text-xs text-foreground flex items-center justify-between gap-2 hover:bg-warning/20 transition-colors cursor-pointer text-left"
        >
          <span className="flex items-center gap-2 font-medium">
            <AlertCircle
              className="size-4 text-warning shrink-0"
              aria-hidden="true"
            />
            Trình duyệt đang chặn âm thanh phòng học — Nhấn để bật loa
          </span>
          <span className="text-[11px] font-semibold text-primary shrink-0">
            Bật loa
          </span>
        </button>
      )}

      {(rtc.signalingStatus === "error" ||
        rtc.signalingStatus === "disconnected") && (
        <div
          data-testid="classroom-signaling-banner"
          className="rounded-lg border border-border bg-muted/40 px-4 py-2 text-xs text-muted-foreground flex items-center gap-2"
        >
          <Loader2
            className="size-3.5 animate-spin shrink-0"
            aria-hidden="true"
          />
          <span>Đang kết nối lại máy chủ tín hiệu...</span>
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

            {/* Dedicated Remote Screen Share Tiles */}
            {remoteScreenShares.map((p) => {
              const remoteScreen = rtc.remoteScreenStreams[p.user_id] ?? null
              const pcState = rtc.peerConnectionStates[p.user_id]
              const isPeerFailed = Boolean(rtc.failedPeers[p.user_id])
              const hasLiveScreen =
                Boolean(remoteScreen) &&
                remoteScreen!
                  .getVideoTracks()
                  .some((t) => t.readyState === "live")
              return (
                <div
                  key={`screen-${p.user_id}`}
                  data-testid={`participant-screen-tile-${p.user_id}`}
                  className="relative aspect-video rounded-xl overflow-hidden bg-black border border-primary/50 flex items-center justify-center"
                >
                  {hasLiveScreen ? (
                    <MediaStreamVideo
                      stream={remoteScreen}
                      muted
                      className="size-full object-contain bg-black"
                    />
                  ) : (
                    <div className="flex flex-col items-center gap-2 px-3 text-center text-white/80">
                      <MonitorUp
                        className="size-8 text-primary"
                        aria-hidden="true"
                      />
                      <span className="text-xs">
                        {isPeerFailed
                          ? "Không thể kết nối trực tiếp (NAT/Firewall)"
                          : pcState === "connected"
                            ? "Đang nhận màn hình chia sẻ..."
                            : "Đang kết nối..."}
                      </span>
                      {isPeerFailed && (
                        <>
                          {!sessionDetail.media_capabilities.has_turn && (
                            <span className="text-[10px] text-white/60">
                              Chưa cấu hình máy chủ TURN
                            </span>
                          )}
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            className="h-7 px-3 text-xs mt-0.5"
                            onClick={() => rtc.retryPeerConnection(p.user_id)}
                          >
                            Thử lại
                          </Button>
                        </>
                      )}
                    </div>
                  )}
                  <div className="absolute bottom-2.5 left-2.5 rounded-md bg-black/70 px-2.5 py-1 text-xs font-medium text-white flex items-center gap-1.5">
                    <MonitorUp className="size-3.5 text-primary" />
                    Màn hình chia sẻ · {p.full_name}
                  </div>
                </div>
              )
            })}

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
              const isPeerFailed = Boolean(rtc.failedPeers[p.user_id])
              const hasLiveVideo =
                Boolean(stream) &&
                stream!.getVideoTracks().some((t) => t.readyState === "live")
              const showRemoteVideo =
                p.camera_enabled &&
                Boolean(stream) &&
                (hasLiveVideo || (stream?.getVideoTracks().length ?? 0) > 0)
              return (
                <div
                  key={p.user_id}
                  data-testid={`participant-tile-${p.user_id}`}
                  className="relative aspect-video rounded-xl overflow-hidden bg-foreground/95 border border-border flex items-center justify-center"
                >
                  {/* Always play remote microphone audio even when camera is off */}
                  <MediaStreamAudio
                    stream={stream}
                    unlockEpoch={audioUnlockEpoch}
                    onAutoplayBlocked={() => setAudioAutoplayBlocked(true)}
                  />
                  {showRemoteVideo ? (
                    <MediaStreamVideo
                      stream={stream}
                      muted
                      className="size-full object-cover"
                    />
                  ) : (
                    <div className="flex flex-col items-center gap-2 px-3 text-center">
                      <div className="flex size-16 items-center justify-center rounded-full bg-secondary text-secondary-foreground text-lg font-bold">
                        {getInitials(p.full_name || p.email || "U")}
                      </div>
                      <span className="text-[11px] text-surface/75">
                        {isPeerFailed
                          ? "Không thể kết nối trực tiếp (NAT/Firewall)"
                          : !p.camera_enabled
                            ? "Đang tắt camera"
                            : pcState === "connected"
                              ? "Đang nhận hình ảnh..."
                              : "Đang kết nối..."}
                      </span>
                      {isPeerFailed && (
                        <div className="flex flex-col items-center gap-1">
                          {!sessionDetail.media_capabilities.has_turn && (
                            <span className="text-[10px] text-surface/60">
                              Chưa cấu hình máy chủ TURN
                            </span>
                          )}
                          <Button
                            type="button"
                            size="sm"
                            variant="secondary"
                            className="h-7 px-3 text-xs"
                            onClick={() => rtc.retryPeerConnection(p.user_id)}
                          >
                            Thử lại
                          </Button>
                        </div>
                      )}
                    </div>
                  )}

                  {p.screen_sharing && (
                    <div className="absolute top-2.5 left-2.5 rounded-md bg-primary/90 px-2 py-0.5 text-[10px] font-semibold text-primary-foreground flex items-center gap-1">
                      <MonitorUp className="size-3" aria-hidden="true" />
                      Đang chia sẻ màn hình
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
                    aria-label="Nhập tin nhắn lớp học"
                    className="h-9 text-xs"
                  />
                  <Button
                    type="submit"
                    size="sm"
                    className="h-9 px-3"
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
      <div className="rounded-xl border border-border bg-surface px-3.5 py-3 flex flex-col gap-2.5 sm:flex-row sm:flex-wrap sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant={rtc.micEnabled ? "default" : "outline"}
            disabled={!canUseMic}
            aria-label={rtc.micEnabled ? "Tắt Micro" : "Bật Micro"}
            className="gap-1.5 h-9"
            onClick={() => void rtc.toggleMicrophone(true)}
            title={
              canUseMic
                ? "Bật hoặc tắt Microphone"
                : "Giảng viên đang tắt micro của lớp"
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
            aria-label={rtc.cameraEnabled ? "Tắt Camera" : "Bật Camera"}
            className="gap-1.5 h-9"
            onClick={() => void rtc.toggleCamera(true)}
            title={
              canUseCam
                ? "Bật hoặc tắt Camera"
                : "Giảng viên đang tắt camera của lớp"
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
              aria-label={
                rtc.screenSharing ? "Dừng chia sẻ màn hình" : "Chia sẻ màn hình"
              }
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

        <div className="flex flex-wrap items-center justify-between sm:justify-end gap-2 border-t border-border/60 pt-2 sm:border-t-0 sm:pt-0">
          <div className="flex items-center gap-1.5">
            <Button
              type="button"
              size="sm"
              variant="outline"
              aria-label="Sao chép lời mời phòng học"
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
              aria-label={`Danh sách người tham gia (${joinedParticipants.length})`}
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
              aria-label="Mở hoặc đóng khung trò chuyện"
              className="gap-1.5 h-9"
              onClick={() =>
                setSidePanel((cur) => (cur === "chat" ? "none" : "chat"))
              }
            >
              <MessageSquare className="size-4" aria-hidden="true" />
              <span className="hidden md:inline">Chat</span>
            </Button>
          </div>

          <div className="flex items-center gap-1.5">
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

      {/* Notice Explainability Detail Dialog (Host Only) */}
      <Dialog
        open={Boolean(selectedNotice)}
        onOpenChange={(open) => {
          if (!open) setSelectedNotice(null)
        }}
      >
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>
              {selectedNotice?.title || "Chi tiết tín hiệu quan sát"}
            </DialogTitle>
            <DialogDescription>
              Tín hiệu chỉ mang tính tham khảo quan sát, hệ thống không đo trực
              tiếp mức độ chú ý và không tự động kết luận vi phạm.
            </DialogDescription>
          </DialogHeader>
          {selectedNotice && (
            <div className="space-y-3 text-xs">
              <div className="rounded-lg border bg-muted/30 p-3 space-y-1.5">
                <p className="font-medium text-foreground">
                  {selectedNotice.message}
                </p>
                {selectedNotice.evidence_summary && (
                  <p className="text-muted-foreground">
                    Bằng chứng: {selectedNotice.evidence_summary}
                  </p>
                )}
              </div>
              <div className="grid grid-cols-2 gap-2 text-muted-foreground">
                <div>
                  Thời lượng:{" "}
                  <span className="font-mono text-foreground">
                    {selectedNotice.duration_seconds != null
                      ? `${selectedNotice.duration_seconds}s`
                      : "Không xác định"}
                  </span>
                </div>
                <div>
                  Số lần ghi nhận:{" "}
                  <span className="font-mono text-foreground">
                    {selectedNotice.occurrence_count ?? 1}
                  </span>
                </div>
                {selectedNotice.window_start && (
                  <div className="col-span-2 font-mono text-[11px]">
                    Khoảng: {selectedNotice.window_start} →{" "}
                    {selectedNotice.window_end || selectedNotice.occurred_at}
                  </div>
                )}
              </div>
              {selectedNotice.source_observation_ids &&
                selectedNotice.source_observation_ids.length > 0 && (
                  <div className="space-y-1">
                    <div className="font-medium text-foreground">
                      Mã quan sát nguồn (
                      {selectedNotice.source_observation_ids.length})
                    </div>
                    <div className="max-h-24 overflow-y-auto rounded border p-2 font-mono text-[11px] text-muted-foreground break-all">
                      {selectedNotice.source_observation_ids.join(", ")}
                    </div>
                  </div>
                )}
            </div>
          )}
          <DialogFooter>
            <Button variant="outline" onClick={() => setSelectedNotice(null)}>
              Đóng
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
