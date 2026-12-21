import {
  AlertTriangle,
  Camera,
  CameraOff,
  Compass,
  Eye,
  RefreshCw,
  Send,
  ShieldAlert,
  Smile,
  Sparkles,
  UserCheck,
  Wifi,
  WifiOff,
} from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet"
import {
  MonitoringService,
  type WatcherProctorSignalPayloadItem,
} from "@/services/monitoringService"
import type { LiveSessionMonitoringItem } from "@/services/teacherService"
import { safeCloseWebSocket } from "@/utils"

interface LiveStudentInspectorSheetProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  session: LiveSessionMonitoringItem | null
  onOpenFullReport?: (
    sessionId: string,
    studentName: string,
    assessmentTitle: string,
  ) => void
}

interface LiveTelemetrySnapshot {
  face_count?: number
  head_direction?: string
  gaze_direction?: string | null
  gaze_off_screen?: boolean
  expression?: string
  mouth_moving?: boolean
  confidence?: number
  camera_state?: string
  violation_count?: number
  max_violations?: number
  answered_count?: number
  total_questions?: number
}

const HEAD_LABELS: Record<string, string> = {
  forward: "Nhìn thẳng",
  left: "Quay trái",
  right: "Quay phải",
  up: "Ngửa đầu",
  down: "Cúi đầu",
}

const EXPRESSION_LABELS: Record<string, string> = {
  neutral_focused: "Tập trung bình thường",
  talking_or_whispering: "Cử động miệng / nói chuyện",
  anxious_tense: "Căng thẳng / lo âu",
  smiling_distracted: "Biểu cảm phân tâm",
}

const VIOLATION_TYPE_LABELS: Record<string, string> = {
  TAB_SWITCH: "Chuyển tab trình duyệt",
  WINDOW_BLUR: "Rời khỏi cửa sổ bài thi",
  CAMERA_OFF: "Tắt camera",
  CAMERA_INTERRUPTED: "Gián đoạn luồng camera",
  CAMERA_PERMISSION_DENIED: "Từ chối quyền camera",
  CAMERA_OCCLUDED: "Che khuất ống kính camera",
}

const WS_RECONNECT_DELAYS_MS = [1000, 2000, 4000, 8000]
const WS_INITIAL_HANDSHAKE_TIMEOUT_MS = 5000
const WS_MAX_INITIAL_FAILURES_BEFORE_HTTP_FALLBACK = 2
const HTTP_ICE_FLUSH_DELAY_MS = 100
const HTTP_ICE_MAX_BATCH = 20
const HTTP_POLL_FAST_MS = 500
const HTTP_POLL_STEADY_MS = 1800
const HTTP_HEARTBEAT_INTERVAL_MS = 20000
const MAX_WEBRTC_RETRIES = 2

export function LiveStudentInspectorSheet({
  open,
  onOpenChange,
  session,
  onOpenFullReport,
}: LiveStudentInspectorSheetProps) {
  const [wsConnected, setWsConnected] = useState(false)
  const [studentOnline, setStudentOnline] = useState(false)
  const [liveFrameUrl, setLiveFrameUrl] = useState<string | null>(null)
  const [remoteVideoStream, setRemoteVideoStream] =
    useState<MediaStream | null>(null)
  const [webrtcConnected, setWebrtcConnected] = useState(false)
  const [lastFrameAt, setLastFrameAt] = useState<string | null>(null)
  const [telemetry, setTelemetry] = useState<LiveTelemetrySnapshot>({})
  const [reminderText, setReminderText] = useState("")
  const [extraViolations, setExtraViolations] = useState<
    Array<{
      violation_number: number
      violation_type: string
      detail?: string
      occurred_at: string
    }>
  >([])
  const [liveAutoSubmitted, setLiveAutoSubmitted] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const sendInspectorSignalRef = useRef<
    (item: WatcherProctorSignalPayloadItem) => void
  >(() => {})
  const inspectorChannelReadyRef = useRef<boolean>(false)
  const pcRef = useRef<RTCPeerConnection | null>(null)
  const pendingIceRef = useRef<RTCIceCandidateInit[]>([])
  const iceServersRef = useRef<RTCIceServer[]>([])
  const liveVideoRef = useRef<HTMLVideoElement | null>(null)
  const webrtcRetryCountRef = useRef<number>(0)
  const studentNameRef = useRef(session?.student_name ?? "Sinh viên")
  studentNameRef.current = session?.student_name ?? "Sinh viên"
  const initialOnlineRef = useRef(Boolean(session?.is_student_connected))
  initialOnlineRef.current = Boolean(session?.is_student_connected)
  const preferredTransportRef = useRef<"websocket" | "http_polling">(
    session?.proctoring_transport ?? "websocket",
  )
  preferredTransportRef.current = session?.proctoring_transport ?? "websocket"
  const activeSessionId = session?.session_id ?? null

  useEffect(() => {
    if (!webrtcConnected) return
    const el = liveVideoRef.current
    if (!el) return
    if (el.srcObject !== remoteVideoStream) {
      el.srcObject = remoteVideoStream
    }
    const tryPlay = () => {
      void el.play().catch(() => {})
    }
    el.addEventListener("loadedmetadata", tryPlay)
    if (remoteVideoStream) {
      tryPlay()
    }
    return () => {
      el.removeEventListener("loadedmetadata", tryPlay)
    }
  }, [remoteVideoStream, webrtcConnected])

  useEffect(() => {
    setLiveFrameUrl(null)
    setRemoteVideoStream(null)
    setWebrtcConnected(false)
    setLastFrameAt(null)
    setTelemetry({})
    setExtraViolations([])
    setLiveAutoSubmitted(false)
    setStudentOnline(initialOnlineRef.current)
    webrtcRetryCountRef.current = 0
    pendingIceRef.current = []

    if (!open || !activeSessionId) {
      return
    }
    const token =
      typeof localStorage !== "undefined"
        ? localStorage.getItem("access_token")
        : null
    if (!token) return

    let disposed = false
    let activeWs: WebSocket | null = null
    let pingTimer: ReturnType<typeof setInterval> | null = null
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null
    let wsHandshakeTimer: ReturnType<typeof setTimeout> | null = null
    let httpPollTimer: ReturnType<typeof setTimeout> | null = null
    let httpHeartbeatTimer: ReturnType<typeof setInterval> | null = null
    let httpIceFlushTimer: ReturnType<typeof setTimeout> | null = null
    let usingHttpFallback = false
    let everOpenedWs = false
    let initialWsFailures = 0
    let reconnectAttempt = 0
    let httpCursorId: number | undefined
    const httpIceQueue: WatcherProctorSignalPayloadItem[] = []
    let httpSendInFlight: Promise<void> = Promise.resolve()
    const watcherId =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? crypto.randomUUID().replace(/-/g, "")
        : `${Date.now()}${Math.random().toString(16).slice(2)}`

    const clearWsHandshakeTimer = () => {
      if (wsHandshakeTimer) {
        clearTimeout(wsHandshakeTimer)
        wsHandshakeTimer = null
      }
    }

    const clearHttpTimers = () => {
      if (httpPollTimer) {
        clearTimeout(httpPollTimer)
        httpPollTimer = null
      }
      if (httpHeartbeatTimer) {
        clearInterval(httpHeartbeatTimer)
        httpHeartbeatTimer = null
      }
      if (httpIceFlushTimer) {
        clearTimeout(httpIceFlushTimer)
        httpIceFlushTimer = null
      }
    }

    const closePc = () => {
      if (pcRef.current) {
        const old = pcRef.current
        pcRef.current = null
        old.onicecandidate = null
        old.ontrack = null
        old.onconnectionstatechange = null
        try {
          old.close()
        } catch {
          // Ignore close errors
        }
      }
      pendingIceRef.current = []
      setRemoteVideoStream(null)
      setWebrtcConnected(false)
    }

    const queueHttpBatch = (items: WatcherProctorSignalPayloadItem[]) => {
      if (disposed || items.length === 0) return
      httpSendInFlight = httpSendInFlight
        .then(async () => {
          if (disposed) return
          const res = await MonitoringService.sendInspectorProctorSignals(
            activeSessionId,
            watcherId,
            items,
          )
          if (Array.isArray(res.ice_servers)) {
            iceServersRef.current = res.ice_servers
          }
          setStudentOnline(Boolean(res.student_online))
          if (items.some((i) => i.signal_type === "proctor_message")) {
            if (res.delivered) {
              toast.success("Đã gửi nhắc nhở trực tiếp tới sinh viên.")
            } else {
              toast.warning(
                "Sinh viên hiện không trực tuyến trên kênh giám sát.",
              )
            }
          }
        })
        .catch(() => undefined)
    }

    const flushHttpIce = (extra?: WatcherProctorSignalPayloadItem) => {
      if (httpIceFlushTimer) {
        clearTimeout(httpIceFlushTimer)
        httpIceFlushTimer = null
      }
      const batch = httpIceQueue.splice(0, httpIceQueue.length)
      if (extra) batch.push(extra)
      if (batch.length > 0) queueHttpBatch(batch)
    }

    const requestLiveStream = () => {
      if (!inspectorChannelReadyRef.current) return
      if (!usingHttpFallback) {
        const ws = wsRef.current
        if (ws?.readyState === WebSocket.OPEN) {
          try {
            ws.send(JSON.stringify({ type: "request_snapshot" }))
          } catch {
            // Ignore send race
          }
        }
      }
      sendInspectorSignalRef.current({
        signal_type: "proctor_webrtc_request",
      })
    }

    const handleInspectorMessage = (msg: {
      type?: string
      student_online?: boolean
      online?: boolean
      ice_servers?: RTCIceServer[]
      payload?: unknown
      frame_data_url?: string | null
      captured_at?: string
      telemetry?: LiveTelemetrySnapshot
      violation?: {
        violation_number: number
        violation_type: string
        detail?: string
        occurred_at: string
      }
      auto_submitted?: boolean
      delivered?: boolean
    }) => {
      if (msg.type === "inspector_connected") {
        if (Array.isArray(msg.ice_servers)) {
          iceServersRef.current = msg.ice_servers
        }
        const online = Boolean(msg.student_online)
        setStudentOnline(online)
        if (online) {
          requestLiveStream()
        }
      } else if (msg.type === "student_connection_state") {
        const online = Boolean(msg.online)
        setStudentOnline(online)
        if (online) {
          webrtcRetryCountRef.current = 0
          requestLiveStream()
        } else {
          closePc()
        }
      } else if (
        msg.type === "proctor_webrtc_offer" &&
        msg.payload &&
        typeof RTCPeerConnection !== "undefined"
      ) {
        closePc()
        const pc = new RTCPeerConnection({
          iceServers: iceServersRef.current,
        })
        pcRef.current = pc

        pc.ontrack = (trackEvt) => {
          if (pcRef.current !== pc) return
          const stream =
            trackEvt.streams?.[0] ?? new MediaStream([trackEvt.track])
          setRemoteVideoStream(new MediaStream(stream.getTracks()))
        }

        pc.onicecandidate = (iceEvt) => {
          if (pcRef.current !== pc) return
          if (iceEvt.candidate && inspectorChannelReadyRef.current) {
            sendInspectorSignalRef.current({
              signal_type: "proctor_webrtc_ice",
              payload: iceEvt.candidate.toJSON(),
            })
          }
        }

        pc.onconnectionstatechange = () => {
          if (pcRef.current !== pc) return
          if (pc.connectionState === "connected") {
            setWebrtcConnected(true)
            webrtcRetryCountRef.current = 0
          } else if (pc.connectionState === "disconnected") {
            setWebrtcConnected(false)
          } else if (
            pc.connectionState === "failed" ||
            pc.connectionState === "closed"
          ) {
            setWebrtcConnected(false)
            if (
              pc.connectionState === "failed" &&
              webrtcRetryCountRef.current < MAX_WEBRTC_RETRIES &&
              inspectorChannelReadyRef.current
            ) {
              webrtcRetryCountRef.current += 1
              closePc()
              sendInspectorSignalRef.current({
                signal_type: "proctor_webrtc_request",
              })
            }
          }
        }

        void pc
          .setRemoteDescription(
            new RTCSessionDescription(msg.payload as RTCSessionDescriptionInit),
          )
          .then(async () => {
            if (pcRef.current !== pc) return
            const queued = [...pendingIceRef.current]
            pendingIceRef.current = []
            for (const cand of queued) {
              await pc
                .addIceCandidate(new RTCIceCandidate(cand))
                .catch(() => undefined)
            }
            const answer = await pc.createAnswer()
            await pc.setLocalDescription(answer)
            if (pcRef.current === pc && inspectorChannelReadyRef.current) {
              sendInspectorSignalRef.current({
                signal_type: "proctor_webrtc_answer",
                payload: answer,
              })
            }
          })
          .catch(() => {
            if (pcRef.current === pc) {
              closePc()
            }
          })
      } else if (msg.type === "proctor_webrtc_ice" && msg.payload) {
        const cand = msg.payload as RTCIceCandidateInit
        const pc = pcRef.current
        if (pc?.remoteDescription) {
          void pc
            .addIceCandidate(new RTCIceCandidate(cand))
            .catch(() => undefined)
        } else {
          pendingIceRef.current.push(cand)
        }
      } else if (msg.type === "live_frame") {
        setStudentOnline(true)
        if (msg.frame_data_url) {
          setLiveFrameUrl(msg.frame_data_url)
        }
        if (msg.captured_at) {
          setLastFrameAt(msg.captured_at)
        }
        if (msg.telemetry) {
          setTelemetry(msg.telemetry)
        }
      } else if (msg.type === "live_telemetry") {
        setStudentOnline(true)
        if (msg.captured_at) {
          setLastFrameAt(msg.captured_at)
        }
        const tel =
          msg.telemetry ??
          (msg.payload && typeof msg.payload === "object"
            ? (msg.payload as LiveTelemetrySnapshot)
            : null)
        if (tel) {
          setTelemetry(tel)
        }
      } else if (msg.type === "student_offline") {
        setStudentOnline(false)
        closePc()
      } else if (msg.type === "student_online") {
        setStudentOnline(true)
        webrtcRetryCountRef.current = 0
        requestLiveStream()
      } else if (
        msg.type === "exam_violation" ||
        msg.type === "exam_auto_submitted"
      ) {
        if (msg.violation) {
          setExtraViolations((prev) => {
            if (
              prev.some(
                (v) => v.violation_number === msg.violation?.violation_number,
              )
            ) {
              return prev
            }
            return [...prev, msg.violation!]
          })
        }
        if (msg.auto_submitted || msg.type === "exam_auto_submitted") {
          setLiveAutoSubmitted(true)
          toast.error(
            `${studentNameRef.current} vừa chạm giới hạn cảnh báo và đã tự động nộp bài.`,
          )
        }
      } else if (msg.type === "proctor_message_ack") {
        if (msg.delivered) {
          toast.success("Đã gửi nhắc nhở trực tiếp tới sinh viên.")
        } else {
          toast.warning("Sinh viên hiện không trực tuyến trên kênh giám sát.")
        }
      }
    }

    const startHttpInspector = () => {
      if (disposed || usingHttpFallback) return
      usingHttpFallback = true
      clearWsHandshakeTimer()
      if (pingTimer) {
        clearInterval(pingTimer)
        pingTimer = null
      }
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
      if (activeWs) {
        const closing = activeWs
        activeWs = null
        wsRef.current = null
        safeCloseWebSocket(closing)
      }
      sendInspectorSignalRef.current = (
        item: WatcherProctorSignalPayloadItem,
      ) => {
        if (item.signal_type === "proctor_webrtc_ice") {
          httpIceQueue.push(item)
          if (httpIceQueue.length >= HTTP_ICE_MAX_BATCH) {
            flushHttpIce()
          } else if (!httpIceFlushTimer) {
            httpIceFlushTimer = setTimeout(() => {
              flushHttpIce()
            }, HTTP_ICE_FLUSH_DELAY_MS)
          }
          return
        }
        flushHttpIce(item)
      }
      inspectorChannelReadyRef.current = true
      setWsConnected(true)

      let pollInFlight = false
      const computeDelay = () => {
        if (pcRef.current?.connectionState === "connected") {
          return HTTP_POLL_STEADY_MS
        }
        return HTTP_POLL_FAST_MS
      }

      const runPoll = async () => {
        if (disposed || pollInFlight) return
        pollInFlight = true
        try {
          const pollRes = await MonitoringService.pollInspectorProctorSignals(
            activeSessionId,
            watcherId,
            httpCursorId,
          )
          if (disposed) return
          if (typeof pollRes.latest_id === "number") {
            httpCursorId = Math.max(httpCursorId ?? 0, pollRes.latest_id)
          }
          if (Array.isArray(pollRes.ice_servers)) {
            iceServersRef.current = pollRes.ice_servers
          }
          setStudentOnline(Boolean(pollRes.student_online))
          setWsConnected(true)
          for (const sig of pollRes.signals ?? []) {
            handleInspectorMessage({
              type: sig.type,
              payload: sig.payload,
              captured_at: sig.created_at,
            })
          }
        } catch {
          if (!disposed) {
            setWsConnected(false)
          }
        } finally {
          pollInFlight = false
          if (!disposed) {
            httpPollTimer = setTimeout(() => {
              void runPoll()
            }, computeDelay())
          }
        }
      }

      const bootstrap = async () => {
        try {
          const res = await MonitoringService.sendInspectorProctorSignals(
            activeSessionId,
            watcherId,
            [
              { signal_type: "watcher_online" },
              { signal_type: "proctor_webrtc_request" },
            ],
          )
          if (disposed) return
          httpCursorId = res.latest_id
          if (Array.isArray(res.ice_servers)) {
            iceServersRef.current = res.ice_servers
          }
          setStudentOnline(Boolean(res.student_online))
          setWsConnected(true)
        } catch {
          if (!disposed) {
            setWsConnected(false)
          }
        }
        if (disposed) return
        httpHeartbeatTimer = setInterval(() => {
          if (disposed) return
          void MonitoringService.sendInspectorProctorSignals(
            activeSessionId,
            watcherId,
            [{ signal_type: "watcher_heartbeat" }],
          ).catch(() => undefined)
        }, HTTP_HEARTBEAT_INTERVAL_MS)
        httpPollTimer = setTimeout(() => {
          void runPoll()
        }, computeDelay())
      }

      void bootstrap()
    }

    const connectWs = () => {
      if (disposed || usingHttpFallback) return
      const ws = new WebSocket(
        MonitoringService.getProctorInspectWsUrl(activeSessionId),
      )
      activeWs = ws
      wsRef.current = ws
      sendInspectorSignalRef.current = (
        item: WatcherProctorSignalPayloadItem,
      ) => {
        if (wsRef.current?.readyState === WebSocket.OPEN) {
          try {
            if (item.signal_type === "proctor_message") {
              const message =
                item.payload &&
                typeof item.payload === "object" &&
                "message" in item.payload
                  ? String(
                      (item.payload as { message?: unknown }).message ?? "",
                    )
                  : String(item.payload ?? "")
              wsRef.current.send(
                JSON.stringify({ type: "proctor_message", message }),
              )
            } else {
              wsRef.current.send(
                JSON.stringify({
                  type: item.signal_type,
                  payload: item.payload,
                }),
              )
            }
          } catch {
            // Ignore send race
          }
        }
      }
      sendInspectorSignalRef.current = (
        item: WatcherProctorSignalPayloadItem,
      ) => {
        if (wsRef.current?.readyState === WebSocket.OPEN) {
          try {
            if (item.signal_type === "proctor_message") {
              const message =
                item.payload &&
                typeof item.payload === "object" &&
                "message" in item.payload
                  ? String(
                      (item.payload as { message?: unknown }).message ?? "",
                    )
                  : String(item.payload ?? "")
              wsRef.current.send(
                JSON.stringify({ type: "proctor_message", message }),
              )
            } else {
              wsRef.current.send(
                JSON.stringify({
                  type: item.signal_type,
                  payload: item.payload,
                }),
              )
            }
          } catch {
            // Ignore send race
          }
        }
      }

      clearWsHandshakeTimer()
      wsHandshakeTimer = setTimeout(() => {
        if (
          disposed ||
          usingHttpFallback ||
          wsRef.current !== ws ||
          everOpenedWs
        ) {
          return
        }
        if (ws.readyState !== WebSocket.OPEN) {
          startHttpInspector()
        }
      }, WS_INITIAL_HANDSHAKE_TIMEOUT_MS)

      ws.onopen = () => {
        if (disposed || usingHttpFallback || wsRef.current !== ws) return
        clearWsHandshakeTimer()
        everOpenedWs = true
        initialWsFailures = 0
        reconnectAttempt = 0
        inspectorChannelReadyRef.current = true
        setWsConnected(true)
        if (pingTimer) clearInterval(pingTimer)
        pingTimer = setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            try {
              ws.send(JSON.stringify({ type: "ping" }))
            } catch {
              // Ignore ping race
            }
          }
        }, 25000)
        requestLiveStream()
      }
      ws.onmessage = (evt) => {
        if (disposed || usingHttpFallback) return
        try {
          const parsed = JSON.parse(evt.data)
          handleInspectorMessage(parsed)
        } catch {
          // Ignore malformed WS payloads
        }
      }
      ws.onclose = () => {
        clearWsHandshakeTimer()
        if (wsRef.current === ws) {
          wsRef.current = null
          inspectorChannelReadyRef.current = false
        }
        if (pingTimer) {
          clearInterval(pingTimer)
          pingTimer = null
        }
        if (usingHttpFallback) return
        setWsConnected(false)
        if (!everOpenedWs && !disposed) {
          initialWsFailures += 1
          if (
            initialWsFailures >= WS_MAX_INITIAL_FAILURES_BEFORE_HTTP_FALLBACK
          ) {
            startHttpInspector()
            return
          }
        }
        if (!disposed) {
          const delay =
            WS_RECONNECT_DELAYS_MS[
              Math.min(reconnectAttempt, WS_RECONNECT_DELAYS_MS.length - 1)
            ]
          reconnectAttempt += 1
          reconnectTimer = setTimeout(connectWs, delay)
        }
      }
      ws.onerror = () => {
        if (!disposed && !usingHttpFallback && wsRef.current === ws) {
          setWsConnected(false)
        }
      }
    }

    if (
      preferredTransportRef.current === "http_polling" ||
      typeof WebSocket === "undefined"
    ) {
      startHttpInspector()
    } else {
      connectWs()
    }

    return () => {
      disposed = true
      inspectorChannelReadyRef.current = false
      clearWsHandshakeTimer()
      if (pingTimer) {
        clearInterval(pingTimer)
        pingTimer = null
      }
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
      if (usingHttpFallback) {
        clearHttpTimers()
        void MonitoringService.sendInspectorProctorSignals(
          activeSessionId,
          watcherId,
          [{ signal_type: "watcher_offline" }],
        ).catch(() => undefined)
      }
      sendInspectorSignalRef.current = () => {}
      closePc()
      setWsConnected(false)
      safeCloseWebSocket(activeWs)
      if (wsRef.current === activeWs) {
        wsRef.current = null
      }
    }
  }, [open, activeSessionId])

  if (!session) return null

  const baseViolations = session.violation_events || []
  const mergedViolations = [...baseViolations]
  for (const ev of extraViolations) {
    if (
      !mergedViolations.some((v) => v.violation_number === ev.violation_number)
    ) {
      mergedViolations.push(ev)
    }
  }
  const effectiveViolationCount = Math.max(
    session.violation_count ?? 0,
    telemetry.violation_count ?? 0,
    mergedViolations.length,
  )
  const maxViolations = telemetry.max_violations ?? session.max_violations ?? 3
  const effectiveExpression =
    telemetry.expression || session.latest_expression || "neutral_focused"
  const effectiveHead =
    telemetry.head_direction || session.latest_head_direction || "forward"
  const effectiveGaze =
    telemetry.gaze_direction ?? session.latest_gaze_direction ?? "forward"
  const effectiveGazeOff =
    telemetry.gaze_off_screen ??
    (Boolean(session.latest_gaze_direction) &&
      session.latest_gaze_direction !== "forward")

  const handleRequestSnapshot = () => {
    if (!inspectorChannelReadyRef.current) return
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "request_snapshot" }))
    }
    if (!webrtcConnected) {
      sendInspectorSignalRef.current({
        signal_type: "proctor_webrtc_request",
      })
    }
  }

  const handleSendReminder = () => {
    const trimmed = reminderText.trim()
    if (!trimmed) return
    if (!inspectorChannelReadyRef.current) {
      toast.error("Kết nối kiểm tra trực tiếp chưa sẵn sàng.")
      return
    }
    sendInspectorSignalRef.current({
      signal_type: "proctor_message",
      payload: { message: trimmed },
    })
    setReminderText("")
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent
        data-testid="live-student-inspector-sheet"
        className="w-full sm:max-w-2xl overflow-y-auto"
      >
        <SheetHeader className="pb-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pr-6">
            <SheetTitle className="flex items-center gap-2">
              <Camera className="size-5 text-primary" aria-hidden="true" />
              Kiểm tra Trực tiếp: {session.student_name}
            </SheetTitle>
            <div className="flex items-center gap-1.5">
              <Badge
                variant={studentOnline ? "outline" : "secondary"}
                className={
                  studentOnline
                    ? "border-success/40 bg-success/10 text-success text-xs gap-1"
                    : "text-xs gap-1"
                }
              >
                {studentOnline ? (
                  <Wifi className="size-3" aria-hidden="true" />
                ) : (
                  <WifiOff className="size-3" aria-hidden="true" />
                )}
                {studentOnline ? "Đang kết nối" : "Chờ kết nối"}
              </Badge>
              <Badge
                variant={
                  effectiveViolationCount > 0 ? "destructive" : "outline"
                }
                className="text-xs font-mono"
              >
                Vi phạm: {effectiveViolationCount}/{maxViolations}
              </Badge>
            </div>
          </div>
          <SheetDescription>
            {session.assessment_title} • Hình ảnh truyền trực tiếp tức thời
            (không lưu trữ video trên máy chủ).
          </SheetDescription>
        </SheetHeader>

        <div className="space-y-4 pb-6">
          {liveAutoSubmitted && (
            <div className="rounded-lg border border-destructive/50 bg-destructive/10 p-3 text-xs font-medium text-destructive flex items-center gap-2">
              <ShieldAlert className="size-4 shrink-0" aria-hidden="true" />
              Bài thi của sinh viên này vừa được hệ thống tự động nộp do chạm
              giới hạn cảnh báo.
            </div>
          )}

          {/* Live Camera Viewport */}
          <Card className="p-3 space-y-2.5">
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-2">
                <span className="font-semibold text-foreground">
                  Camera sinh viên theo thời gian thực
                </span>
                {remoteVideoStream && webrtcConnected ? (
                  <Badge className="bg-destructive text-destructive-foreground text-[10px] px-1.5 py-0">
                    LIVE · HD
                  </Badge>
                ) : liveFrameUrl ? (
                  <Badge className="bg-destructive text-destructive-foreground text-[10px] px-1.5 py-0">
                    LIVE
                  </Badge>
                ) : null}
              </div>
              <div className="flex items-center gap-2">
                {lastFrameAt && (
                  <span className="text-[11px] font-mono text-muted-foreground">
                    {new Date(lastFrameAt).toLocaleTimeString("vi-VN")}
                  </span>
                )}
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs gap-1"
                  onClick={handleRequestSnapshot}
                  disabled={!wsConnected}
                >
                  <RefreshCw className="size-3" aria-hidden="true" />
                  Làm mới ảnh
                </Button>
              </div>
            </div>

            <div className="relative aspect-video w-full rounded-lg overflow-hidden bg-muted border flex items-center justify-center">
              {remoteVideoStream && webrtcConnected ? (
                <video
                  ref={liveVideoRef}
                  autoPlay
                  playsInline
                  muted
                  data-testid="proctor-live-video"
                  className="w-full h-full object-contain bg-black"
                />
              ) : liveFrameUrl ? (
                <img
                  src={liveFrameUrl}
                  alt={`Camera trực tiếp của ${session.student_name}`}
                  className="w-full h-full object-contain bg-black"
                />
              ) : (
                <div className="text-center space-y-2 p-6 text-muted-foreground">
                  <CameraOff className="size-8 mx-auto opacity-60" />
                  <p className="text-xs">
                    {studentOnline
                      ? "Đang chờ khung hình trực tiếp từ thiết bị sinh viên..."
                      : "Sinh viên chưa mở luồng camera trực tiếp hoặc đã rời phòng thi."}
                  </p>
                </div>
              )}
            </div>

            {typeof telemetry.answered_count === "number" && (
              <div className="text-[11px] text-muted-foreground flex items-center justify-between pt-1">
                <span>
                  Tiến độ làm bài: {telemetry.answered_count} /{" "}
                  {telemetry.total_questions ?? "?"} câu đã chọn
                </span>
                <span>
                  Độ tin cậy AI:{" "}
                  {Math.round(
                    (telemetry.confidence ?? session.average_confidence ?? 0) *
                      100,
                  )}
                  %
                </span>
              </div>
            )}
          </Card>

          {/* Real-time AI Gaze / Expression / Head Telemetry */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
            <Card className="p-2.5 space-y-1">
              <div className="text-muted-foreground flex items-center gap-1">
                <UserCheck className="size-3" aria-hidden="true" /> Khuôn mặt
              </div>
              <div className="font-semibold text-foreground">
                {telemetry.face_count ?? 1} khuôn mặt
              </div>
            </Card>

            <Card className="p-2.5 space-y-1">
              <div className="text-muted-foreground flex items-center gap-1">
                <Eye className="size-3" aria-hidden="true" /> Ánh mắt
              </div>
              <div
                className={`font-semibold ${
                  effectiveGazeOff ? "text-warning" : "text-foreground"
                }`}
              >
                {effectiveGazeOff
                  ? `Liếc lệch (${effectiveGaze})`
                  : "Hướng màn hình"}
              </div>
            </Card>

            <Card className="p-2.5 space-y-1">
              <div className="text-muted-foreground flex items-center gap-1">
                <Smile className="size-3" aria-hidden="true" /> Biểu cảm
              </div>
              <div
                className={`font-semibold ${
                  telemetry.mouth_moving ||
                  effectiveExpression !== "neutral_focused"
                    ? "text-warning"
                    : "text-foreground"
                }`}
              >
                {EXPRESSION_LABELS[effectiveExpression] || effectiveExpression}
              </div>
            </Card>

            <Card className="p-2.5 space-y-1">
              <div className="text-muted-foreground flex items-center gap-1">
                <Compass className="size-3" aria-hidden="true" /> Hướng đầu
              </div>
              <div className="font-semibold text-foreground">
                {HEAD_LABELS[effectiveHead] || effectiveHead}
              </div>
            </Card>
          </div>

          {/* Direct Reminder Message to Student */}
          <Card className="p-3 space-y-2">
            <div className="text-xs font-semibold text-foreground">
              Gửi nhắc nhở trực tiếp tới sinh viên
            </div>
            <div className="flex gap-2">
              <Input
                value={reminderText}
                onChange={(e) => setReminderText(e.target.value)}
                placeholder="VD: Vui lòng nhìn thẳng vào màn hình và không chuyển tab..."
                className="h-8 text-xs"
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault()
                    handleSendReminder()
                  }
                }}
              />
              <Button
                type="button"
                size="sm"
                className="h-8 text-xs gap-1 shrink-0"
                disabled={!reminderText.trim() || !wsConnected}
                onClick={handleSendReminder}
              >
                <Send className="size-3" aria-hidden="true" />
                Gửi nhắc nhở
              </Button>
            </div>
          </Card>

          {/* Recorded Violations List */}
          <Card className="p-3 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                <AlertTriangle
                  className="size-3.5 text-warning"
                  aria-hidden="true"
                />
                Lịch sử Cảnh báo / Vi phạm ({mergedViolations.length}/
                {maxViolations})
              </span>
              {onOpenFullReport && (
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="h-7 text-xs gap-1"
                  onClick={() =>
                    onOpenFullReport(
                      session.session_id,
                      session.student_name,
                      session.assessment_title,
                    )
                  }
                >
                  <Sparkles className="size-3" aria-hidden="true" />
                  Báo cáo AI đầy đủ
                </Button>
              )}
            </div>

            {mergedViolations.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                Chưa ghi nhận lần vi phạm rời tab hay tắt camera nào.
              </p>
            ) : (
              <div className="space-y-1.5 max-h-44 overflow-y-auto">
                {mergedViolations.map((v) => (
                  <div
                    key={`${v.violation_number}-${v.occurred_at}`}
                    className="rounded border px-2.5 py-1.5 text-xs flex items-center justify-between gap-2"
                  >
                    <div>
                      <span className="font-semibold text-destructive">
                        Lần {v.violation_number}:{" "}
                        {VIOLATION_TYPE_LABELS[v.violation_type] ||
                          v.violation_type}
                      </span>
                      {v.detail && (
                        <p className="text-[11px] text-muted-foreground">
                          {v.detail}
                        </p>
                      )}
                    </div>
                    <span className="text-[11px] font-mono text-muted-foreground shrink-0">
                      {new Date(v.occurred_at).toLocaleTimeString("vi-VN")}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      </SheetContent>
    </Sheet>
  )
}
