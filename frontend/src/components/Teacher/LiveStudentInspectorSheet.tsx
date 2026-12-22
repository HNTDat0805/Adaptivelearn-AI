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
import {
  enqueueKeyedAsyncOp,
  iceServersHaveTurn,
  safeCloseWebSocket,
} from "@/utils"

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
const MAX_HTTP_ICE_QUEUE = 60
const HTTP_POLL_FAST_MS = 500
const HTTP_POLL_STEADY_MS = 1800
const HTTP_HEARTBEAT_INTERVAL_MS = 20000
const OFFER_WATCHDOG_MS = 8500
const CONNECTING_TIMEOUT_MS = 12000
const DISCONNECT_GRACE_MS = 5000
const MAX_WEBRTC_RETRIES = 2

type ProctorSignalingStage = "waiting_offer" | "negotiating_ice" | "streaming"

type ProctorWebRTCState =
  | "idle"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "disconnected"
  | "failed"

const WEBRTC_STATUS_LABELS: Record<ProctorWebRTCState, string> = {
  idle: "Chờ kết nối",
  connecting: "Đang kết nối video",
  connected: "Video ổn định",
  reconnecting: "Đang kết nối lại",
  disconnected: "Mất kết nối video",
  failed: "Kết nối video thất bại",
}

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
  const [webrtcState, setWebrtcState] = useState<ProctorWebRTCState>("idle")
  const [signalingStage, setSignalingStage] =
    useState<ProctorSignalingStage>("waiting_offer")
  const [hasLiveVideoTrack, setHasLiveVideoTrack] = useState(false)
  const [hasTurnConfig, setHasTurnConfig] = useState<boolean | null>(null)
  const [webrtcErrorDetail, setWebrtcErrorDetail] = useState<string | null>(
    null,
  )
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
  const pcQueueRef = useRef<Map<string, Promise<void>>>(new Map())
  const lastRemoteOfferSdpRef = useRef<string | null>(null)
  const activeOfferIdRef = useRef<string | null>(null)
  const activeTrackRef = useRef<MediaStreamTrack | null>(null)
  const pendingIceRef = useRef<
    Array<{ cand: RTCIceCandidateInit; offerId?: string }>
  >([])
  const iceServersRef = useRef<RTCIceServer[]>([])
  const liveVideoRef = useRef<HTMLVideoElement | null>(null)
  const webrtcRetryCountRef = useRef<number>(0)
  const resetRecoveryRef = useRef<() => void>(() => {})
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
  }, [remoteVideoStream])

  useEffect(() => {
    setLiveFrameUrl(null)
    setRemoteVideoStream(null)
    setWebrtcConnected(false)
    setWebrtcState("idle")
    setSignalingStage("waiting_offer")
    setHasLiveVideoTrack(false)
    setHasTurnConfig(null)
    setWebrtcErrorDetail(null)
    setLastFrameAt(null)
    setTelemetry({})
    setExtraViolations([])
    setLiveAutoSubmitted(false)
    setStudentOnline(initialOnlineRef.current)
    webrtcRetryCountRef.current = 0
    lastRemoteOfferSdpRef.current = null
    activeOfferIdRef.current = null
    pendingIceRef.current = []
    iceServersRef.current = []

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
    let offerWatchdogTimer: ReturnType<typeof setTimeout> | null = null
    let connectingTimeoutTimer: ReturnType<typeof setTimeout> | null = null
    let disconnectGraceTimer: ReturnType<typeof setTimeout> | null = null
    let usingHttpFallback = false
    let everOpenedWs = false
    let initialWsFailures = 0
    let reconnectAttempt = 0
    let httpCursorId: number | undefined
    let httpBootstrapped = false
    let studentOnlineLatest = initialOnlineRef.current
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

    const clearOfferWatchdog = () => {
      if (offerWatchdogTimer) {
        clearTimeout(offerWatchdogTimer)
        offerWatchdogTimer = null
      }
    }

    const clearConnectingTimeout = () => {
      if (connectingTimeoutTimer) {
        clearTimeout(connectingTimeoutTimer)
        connectingTimeoutTimer = null
      }
    }

    const clearDisconnectGrace = () => {
      if (disconnectGraceTimer) {
        clearTimeout(disconnectGraceTimer)
        disconnectGraceTimer = null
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

    const applyIceServers = (
      servers: RTCIceServer[] | undefined,
      isBootstrap = false,
    ) => {
      if (!Array.isArray(servers)) return
      if (servers.length > 0) {
        iceServersRef.current = servers
        setHasTurnConfig(iceServersHaveTurn(servers))
      } else if (isBootstrap && iceServersRef.current.length === 0) {
        setHasTurnConfig(false)
      }
    }

    const updateStudentOnline = (online: boolean) => {
      studentOnlineLatest = online
      setStudentOnline(online)
    }

    const detachActiveTrack = () => {
      const track = activeTrackRef.current
      if (track) {
        track.onunmute = null
        track.onmute = null
        track.onended = null
        activeTrackRef.current = null
      }
    }

    const closePcSync = (options?: {
      keepStream?: boolean
      preservePendingIceForOfferId?: string
    }) => {
      clearDisconnectGrace()
      clearConnectingTimeout()
      detachActiveTrack()
      if (pcRef.current) {
        const old = pcRef.current
        pcRef.current = null
        old.onicecandidate = null
        old.ontrack = null
        old.onconnectionstatechange = null
        old.oniceconnectionstatechange = null
        try {
          old.close()
        } catch {
          // Ignore close errors
        }
      }
      lastRemoteOfferSdpRef.current = null
      activeOfferIdRef.current = null
      if (options?.preservePendingIceForOfferId) {
        const targetOfferId = options.preservePendingIceForOfferId
        pendingIceRef.current = pendingIceRef.current.filter(
          (entry) => !entry.offerId || entry.offerId === targetOfferId,
        )
      } else {
        pendingIceRef.current = []
      }
      setWebrtcConnected(false)
      if (!options?.keepStream) {
        setRemoteVideoStream(null)
        setHasLiveVideoTrack(false)
      }
    }

    const scheduleOfferWatchdog = () => {
      clearOfferWatchdog()
      offerWatchdogTimer = setTimeout(() => {
        if (disposed || !inspectorChannelReadyRef.current) return
        if (!studentOnlineLatest) return
        const pc = pcRef.current
        if (
          pc &&
          (pc.connectionState === "connected" ||
            pc.iceConnectionState === "connected" ||
            pc.iceConnectionState === "completed")
        ) {
          return
        }
        if (pc && pc.signalingState !== "closed") {
          return
        }
        setSignalingStage("waiting_offer")
        setWebrtcState("connecting")
        sendInspectorSignalRef.current({
          signal_type: "proctor_webrtc_request",
        })
      }, OFFER_WATCHDOG_MS)
    }

    const startConnectingTimeout = (pc: RTCPeerConnection) => {
      clearConnectingTimeout()
      connectingTimeoutTimer = setTimeout(() => {
        connectingTimeoutTimer = null
        if (
          disposed ||
          pcRef.current !== pc ||
          !inspectorChannelReadyRef.current
        ) {
          return
        }
        const isLive =
          pc.connectionState === "connected" ||
          pc.iceConnectionState === "connected" ||
          pc.iceConnectionState === "completed"
        if (isLive) return

        if (webrtcRetryCountRef.current < MAX_WEBRTC_RETRIES) {
          webrtcRetryCountRef.current += 1
          setWebrtcState("reconnecting")
          setSignalingStage("waiting_offer")
          void enqueueKeyedAsyncOp(
            pcQueueRef.current,
            activeSessionId,
            async () => {
              if (disposed || pcRef.current !== pc) return
              closePcSync({ keepStream: true })
              sendInspectorSignalRef.current({
                signal_type: "proctor_webrtc_request",
              })
              scheduleOfferWatchdog()
            },
          )
        } else {
          setWebrtcConnected(false)
          setWebrtcState("failed")
          const hasTurn = iceServersHaveTurn(iceServersRef.current)
          setWebrtcErrorDetail(
            iceServersRef.current.length === 0 || !hasTurn
              ? "Hết thời gian thiết lập kết nối video (NAT/Firewall). Máy chủ chưa cấu hình TURN hoặc chưa nhận được cấu hình ICE."
              : "Hết thời gian thiết lập kết nối video WebRTC. Nhấn 'Kết nối lại' để thử lại.",
          )
        }
      }, CONNECTING_TIMEOUT_MS)
    }

    resetRecoveryRef.current = () => {
      if (disposed || !inspectorChannelReadyRef.current) return
      webrtcRetryCountRef.current = 0
      setWebrtcErrorDetail(null)
      if (!usingHttpFallback && wsRef.current?.readyState === WebSocket.OPEN) {
        try {
          wsRef.current.send(JSON.stringify({ type: "request_snapshot" }))
        } catch {
          // Ignore send race
        }
      }
      const pc = pcRef.current
      const isConnected =
        pc &&
        (pc.connectionState === "connected" ||
          pc.iceConnectionState === "connected" ||
          pc.iceConnectionState === "completed")
      if (!isConnected) {
        setSignalingStage("waiting_offer")
        setWebrtcState("connecting")
        void enqueueKeyedAsyncOp(
          pcQueueRef.current,
          activeSessionId,
          async () => {
            if (disposed) return
            closePcSync()
            sendInspectorSignalRef.current({
              signal_type: "proctor_webrtc_request",
            })
            scheduleOfferWatchdog()
          },
        )
      }
    }

    const queueHttpBatch = (
      items: WatcherProctorSignalPayloadItem[],
      options?: { includeIce?: boolean },
    ) => {
      if (disposed || items.length === 0) return
      const includeIce =
        options?.includeIce ?? iceServersRef.current.length === 0
      httpSendInFlight = httpSendInFlight
        .then(async () => {
          if (disposed) return
          const res = await MonitoringService.sendInspectorProctorSignals(
            activeSessionId,
            watcherId,
            items,
            { includeIce },
          )
          if (disposed) return
          applyIceServers(res.ice_servers, includeIce)
          updateStudentOnline(Boolean(res.student_online))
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

    const requestSnapshotOnly = () => {
      if (!inspectorChannelReadyRef.current || usingHttpFallback) return
      const ws = wsRef.current
      if (ws?.readyState === WebSocket.OPEN) {
        try {
          ws.send(JSON.stringify({ type: "request_snapshot" }))
        } catch {
          // Ignore send race
        }
      }
    }

    const handleInspectorMessage = async (msg: {
      type?: string
      session_id?: string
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
      if (disposed) return
      // Discard stale or cross-session signaling events
      if (msg.session_id && msg.session_id !== activeSessionId) {
        return
      }

      if (msg.type === "inspector_connected") {
        applyIceServers(msg.ice_servers, true)
        const online = Boolean(msg.student_online)
        updateStudentOnline(online)
        if (online) {
          setSignalingStage("waiting_offer")
          setWebrtcState("connecting")
          requestSnapshotOnly()
          // Backend connect_watcher already broadcasts proctor_watch_state;
          // watchdog only fires a request if no offer arrives in time.
          scheduleOfferWatchdog()
        }
      } else if (msg.type === "student_connection_state") {
        const online = Boolean(msg.online)
        updateStudentOnline(online)
        if (online) {
          webrtcRetryCountRef.current = 0
          setWebrtcErrorDetail(null)
          setSignalingStage("waiting_offer")
          setWebrtcState("connecting")
          requestSnapshotOnly()
          scheduleOfferWatchdog()
        } else {
          clearOfferWatchdog()
          setWebrtcState("disconnected")
          await enqueueKeyedAsyncOp(
            pcQueueRef.current,
            activeSessionId,
            async () => {
              if (disposed) return
              closePcSync()
            },
          )
        }
      } else if (
        msg.type === "proctor_webrtc_offer" &&
        msg.payload &&
        typeof RTCPeerConnection !== "undefined"
      ) {
        const rawOffer = msg.payload as RTCSessionDescriptionInit & {
          offer_id?: unknown
        }
        const incomingOfferId =
          typeof rawOffer.offer_id === "string" ? rawOffer.offer_id : undefined
        const { offer_id: _ignoredOfferId, ...cleanOffer } = rawOffer
        await enqueueKeyedAsyncOp(
          pcQueueRef.current,
          activeSessionId,
          async () => {
            if (disposed) return
            const existingPc = pcRef.current
            if (
              existingPc &&
              cleanOffer.sdp &&
              lastRemoteOfferSdpRef.current === cleanOffer.sdp &&
              existingPc.connectionState !== "failed" &&
              existingPc.connectionState !== "closed"
            ) {
              return
            }

            clearOfferWatchdog()
            setWebrtcErrorDetail(null)
            setSignalingStage("negotiating_ice")
            setWebrtcState(
              webrtcRetryCountRef.current > 0 ? "reconnecting" : "connecting",
            )
            closePcSync({ preservePendingIceForOfferId: incomingOfferId })

            const pc = new RTCPeerConnection({
              iceServers: iceServersRef.current,
            })
            pcRef.current = pc
            lastRemoteOfferSdpRef.current = cleanOffer.sdp ?? null
            activeOfferIdRef.current = incomingOfferId ?? null

            pc.ontrack = (trackEvt) => {
              if (pcRef.current !== pc || disposed) return
              const incomingTrack = trackEvt.track
              const stream =
                trackEvt.streams?.[0] ?? new MediaStream([incomingTrack])

              detachActiveTrack()
              activeTrackRef.current = incomingTrack
              incomingTrack.onunmute = () => {
                if (pcRef.current !== pc || disposed) return
                setHasLiveVideoTrack(true)
                void liveVideoRef.current?.play().catch(() => {})
                if (
                  pc.iceConnectionState === "connected" ||
                  pc.iceConnectionState === "completed" ||
                  pc.connectionState === "connected"
                ) {
                  clearConnectingTimeout()
                  setWebrtcConnected(true)
                  setSignalingStage("streaming")
                  setWebrtcState("connected")
                  setWebrtcErrorDetail(null)
                }
              }
              incomingTrack.onmute = () => {
                if (pcRef.current !== pc || disposed) return
                setHasLiveVideoTrack(false)
              }
              incomingTrack.onended = () => {
                if (pcRef.current !== pc || disposed) return
                const stillHasLive = stream
                  .getVideoTracks()
                  .some((t) => t.readyState === "live")
                if (!stillHasLive) {
                  setHasLiveVideoTrack(false)
                  setRemoteVideoStream(null)
                }
              }

              setRemoteVideoStream(new MediaStream(stream.getTracks()))
              setHasLiveVideoTrack(
                incomingTrack.readyState === "live" && !incomingTrack.muted,
              )
            }

            pc.onicecandidate = (iceEvt) => {
              if (pcRef.current !== pc || disposed) return
              if (iceEvt.candidate && inspectorChannelReadyRef.current) {
                sendInspectorSignalRef.current({
                  signal_type: "proctor_webrtc_ice",
                  payload: {
                    ...iceEvt.candidate.toJSON(),
                    ...(incomingOfferId ? { offer_id: incomingOfferId } : {}),
                  },
                })
              }
            }

            const handlePcStateChange = () => {
              if (pcRef.current !== pc || disposed) return
              const connState = pc.connectionState
              const iceState = pc.iceConnectionState

              if (
                connState === "connected" ||
                iceState === "connected" ||
                iceState === "completed"
              ) {
                clearDisconnectGrace()
                clearOfferWatchdog()
                clearConnectingTimeout()
                setWebrtcConnected(true)
                setSignalingStage("streaming")
                setWebrtcState("connected")
                setWebrtcErrorDetail(null)
                webrtcRetryCountRef.current = 0
                return
              }

              if (connState === "disconnected" || iceState === "disconnected") {
                // Keep <video> mounted during transient network drops
                setWebrtcState("reconnecting")
                if (!disconnectGraceTimer) {
                  disconnectGraceTimer = setTimeout(() => {
                    disconnectGraceTimer = null
                    if (
                      disposed ||
                      pcRef.current !== pc ||
                      !inspectorChannelReadyRef.current
                    ) {
                      return
                    }
                    const stillNotLive =
                      pc.connectionState !== "connected" &&
                      pc.iceConnectionState !== "connected" &&
                      pc.iceConnectionState !== "completed"
                    if (stillNotLive) {
                      if (webrtcRetryCountRef.current < MAX_WEBRTC_RETRIES) {
                        webrtcRetryCountRef.current += 1
                        setSignalingStage("waiting_offer")
                        sendInspectorSignalRef.current({
                          signal_type: "proctor_webrtc_request",
                        })
                        scheduleOfferWatchdog()
                      } else {
                        setWebrtcConnected(false)
                        setWebrtcState("disconnected")
                        const hasTurn = iceServersHaveTurn(
                          iceServersRef.current,
                        )
                        setWebrtcErrorDetail(
                          iceServersRef.current.length === 0 || !hasTurn
                            ? "Mất kết nối video (NAT/Firewall). Máy chủ chưa cấu hình TURN hoặc chưa nhận được cấu hình ICE."
                            : "Mất kết nối video tạm thời. Nhấn 'Kết nối lại' để thử lại.",
                        )
                      }
                    }
                  }, DISCONNECT_GRACE_MS)
                }
                return
              }

              if (connState === "failed" || iceState === "failed") {
                clearDisconnectGrace()
                clearConnectingTimeout()
                setWebrtcConnected(false)
                if (
                  webrtcRetryCountRef.current < MAX_WEBRTC_RETRIES &&
                  inspectorChannelReadyRef.current
                ) {
                  webrtcRetryCountRef.current += 1
                  setSignalingStage("waiting_offer")
                  setWebrtcState("reconnecting")
                  void enqueueKeyedAsyncOp(
                    pcQueueRef.current,
                    activeSessionId,
                    async () => {
                      if (disposed || pcRef.current !== pc) return
                      closePcSync({ keepStream: true })
                      sendInspectorSignalRef.current({
                        signal_type: "proctor_webrtc_request",
                      })
                      scheduleOfferWatchdog()
                    },
                  )
                } else {
                  setWebrtcState("failed")
                  const hasTurn = iceServersHaveTurn(iceServersRef.current)
                  setWebrtcErrorDetail(
                    iceServersRef.current.length === 0 || !hasTurn
                      ? "Không thể kết nối luồng video (NAT/Firewall). Máy chủ chưa cấu hình TURN hoặc chưa nhận được cấu hình ICE."
                      : "Kết nối video WebRTC thất bại. Nhấn 'Kết nối lại' để thử lại.",
                  )
                }
                return
              }

              if (connState === "closed") {
                clearDisconnectGrace()
                clearConnectingTimeout()
                setWebrtcConnected(false)
                if (pcRef.current === pc) {
                  setRemoteVideoStream(null)
                  setHasLiveVideoTrack(false)
                }
              }
            }

            pc.onconnectionstatechange = handlePcStateChange
            pc.oniceconnectionstatechange = handlePcStateChange

            try {
              await pc.setRemoteDescription(
                new RTCSessionDescription(cleanOffer),
              )
              if (pcRef.current !== pc || disposed) return
              const queued = [...pendingIceRef.current]
              pendingIceRef.current = []
              for (const entry of queued) {
                if (
                  incomingOfferId &&
                  entry.offerId &&
                  entry.offerId !== incomingOfferId
                ) {
                  continue
                }
                await pc
                  .addIceCandidate(new RTCIceCandidate(entry.cand))
                  .catch(() => undefined)
              }
              const answer = await pc.createAnswer()
              if (pcRef.current !== pc || disposed) return
              await pc.setLocalDescription(answer)
              if (
                pcRef.current === pc &&
                !disposed &&
                inspectorChannelReadyRef.current
              ) {
                sendInspectorSignalRef.current({
                  signal_type: "proctor_webrtc_answer",
                  payload: {
                    type: answer.type,
                    sdp: answer.sdp,
                    ...(incomingOfferId ? { offer_id: incomingOfferId } : {}),
                  },
                })
                startConnectingTimeout(pc)
              }
            } catch {
              if (pcRef.current === pc) {
                closePcSync()
                setWebrtcState("failed")
                setWebrtcErrorDetail(
                  "Không thể hoàn tất bắt tay WebRTC. Nhấn 'Kết nối lại' để thử lại.",
                )
              }
            }
          },
        )
      } else if (msg.type === "proctor_webrtc_ice" && msg.payload) {
        const rawCand = msg.payload as RTCIceCandidateInit & {
          offer_id?: unknown
        }
        const candOfferId =
          typeof rawCand.offer_id === "string" ? rawCand.offer_id : undefined
        const { offer_id: _ignoredCandOfferId, ...cleanCand } = rawCand
        await enqueueKeyedAsyncOp(
          pcQueueRef.current,
          activeSessionId,
          async () => {
            if (disposed) return
            if (
              activeOfferIdRef.current &&
              candOfferId &&
              candOfferId !== activeOfferIdRef.current
            ) {
              return
            }
            const pc = pcRef.current
            if (pc?.remoteDescription) {
              await pc
                .addIceCandidate(new RTCIceCandidate(cleanCand))
                .catch(() => undefined)
            } else {
              pendingIceRef.current.push({
                cand: cleanCand,
                offerId: candOfferId,
              })
            }
          },
        )
      } else if (msg.type === "live_frame") {
        updateStudentOnline(true)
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
        updateStudentOnline(true)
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
        updateStudentOnline(false)
        clearOfferWatchdog()
        setWebrtcState("disconnected")
        await enqueueKeyedAsyncOp(
          pcQueueRef.current,
          activeSessionId,
          async () => {
            if (disposed) return
            closePcSync()
          },
        )
      } else if (msg.type === "student_online") {
        updateStudentOnline(true)
        webrtcRetryCountRef.current = 0
        setWebrtcErrorDetail(null)
        setSignalingStage("waiting_offer")
        setWebrtcState("connecting")
        requestSnapshotOnly()
        scheduleOfferWatchdog()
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
      clearOfferWatchdog()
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
          if (httpIceQueue.length >= MAX_HTTP_ICE_QUEUE) {
            httpIceQueue.shift()
          }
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
        const pc = pcRef.current
        if (
          pc &&
          (pc.connectionState === "connected" ||
            pc.iceConnectionState === "connected" ||
            pc.iceConnectionState === "completed")
        ) {
          return HTTP_POLL_STEADY_MS
        }
        return HTTP_POLL_FAST_MS
      }

      const runBootstrapAttempt = async (): Promise<boolean> => {
        try {
          // Send watcher_online only; Student poll sees watcher_ids and initiates 1 clean Offer.
          // Watchdog fires proctor_webrtc_request only if no Offer arrives within OFFER_WATCHDOG_MS.
          const res = await MonitoringService.sendInspectorProctorSignals(
            activeSessionId,
            watcherId,
            [{ signal_type: "watcher_online" }],
            { includeIce: true },
          )
          if (disposed) return false
          httpBootstrapped = true
          httpCursorId = res.latest_id
          applyIceServers(res.ice_servers, true)
          const online = Boolean(res.student_online)
          updateStudentOnline(online)
          setWsConnected(true)
          if (online) {
            setSignalingStage("waiting_offer")
            setWebrtcState("connecting")
            scheduleOfferWatchdog()
          }
          return true
        } catch {
          if (!disposed) {
            setWsConnected(false)
          }
          return false
        }
      }

      const runPoll = async () => {
        if (disposed || pollInFlight) return
        pollInFlight = true
        try {
          if (!httpBootstrapped) {
            await runBootstrapAttempt()
            return
          }
          const needIce = iceServersRef.current.length === 0
          const pollRes = await MonitoringService.pollInspectorProctorSignals(
            activeSessionId,
            watcherId,
            httpCursorId,
            { includeIce: needIce },
          )
          if (disposed) return
          if (typeof pollRes.latest_id === "number") {
            httpCursorId = Math.max(httpCursorId ?? 0, pollRes.latest_id)
          }
          applyIceServers(pollRes.ice_servers, needIce)
          updateStudentOnline(Boolean(pollRes.student_online))
          setWsConnected(true)
          for (const sig of pollRes.signals ?? []) {
            await handleInspectorMessage({
              type: sig.type,
              session_id: sig.session_id,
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
        await runBootstrapAttempt()
        if (disposed) return
        httpHeartbeatTimer = setInterval(() => {
          if (disposed || !httpBootstrapped) return
          void MonitoringService.sendInspectorProctorSignals(
            activeSessionId,
            watcherId,
            [{ signal_type: "watcher_heartbeat" }],
            { includeIce: iceServersRef.current.length === 0 },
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
        // Wait for inspector_connected so ice_servers are populated before requesting stream
      }
      ws.onmessage = (evt) => {
        if (disposed || usingHttpFallback) return
        try {
          const parsed = JSON.parse(evt.data)
          void handleInspectorMessage(parsed)
        } catch {
          // Ignore malformed WS payloads
        }
      }
      ws.onclose = () => {
        clearWsHandshakeTimer()
        clearOfferWatchdog()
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
      resetRecoveryRef.current = () => {}
      clearWsHandshakeTimer()
      clearOfferWatchdog()
      clearConnectingTimeout()
      clearDisconnectGrace()
      if (pingTimer) {
        clearInterval(pingTimer)
        pingTimer = null
      }
      if (reconnectTimer) {
        clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
      if (usingHttpFallback && httpBootstrapped) {
        clearHttpTimers()
        void MonitoringService.sendInspectorProctorSignals(
          activeSessionId,
          watcherId,
          [{ signal_type: "watcher_offline" }],
          { includeIce: false },
        ).catch(() => undefined)
      } else if (usingHttpFallback) {
        clearHttpTimers()
      }
      sendInspectorSignalRef.current = () => {}
      closePcSync()
      pcQueueRef.current.clear()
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
    resetRecoveryRef.current()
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
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-foreground">
                  Camera sinh viên theo thời gian thực
                </span>
                {remoteVideoStream && (webrtcConnected || hasLiveVideoTrack) ? (
                  <Badge className="bg-destructive text-destructive-foreground text-[10px] px-1.5 py-0">
                    LIVE · HD
                  </Badge>
                ) : liveFrameUrl ? (
                  <Badge className="bg-destructive text-destructive-foreground text-[10px] px-1.5 py-0">
                    LIVE
                  </Badge>
                ) : null}
                {webrtcState !== "idle" && (
                  <Badge
                    data-testid="proctor-webrtc-status"
                    variant={
                      webrtcState === "failed" || webrtcState === "disconnected"
                        ? "destructive"
                        : webrtcState === "reconnecting"
                          ? "outline"
                          : "secondary"
                    }
                    className={`text-[10px] px-1.5 py-0 ${
                      webrtcState === "reconnecting"
                        ? "border-warning/50 bg-warning/10 text-warning"
                        : ""
                    }`}
                  >
                    {WEBRTC_STATUS_LABELS[webrtcState]}
                  </Badge>
                )}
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
                  {webrtcState === "failed" || webrtcState === "disconnected"
                    ? "Kết nối lại"
                    : "Làm mới ảnh"}
                </Button>
              </div>
            </div>

            <div className="relative aspect-video w-full rounded-lg overflow-hidden bg-muted border flex items-center justify-center">
              {remoteVideoStream ? (
                <>
                  <video
                    ref={liveVideoRef}
                    autoPlay
                    playsInline
                    muted
                    data-testid="proctor-live-video"
                    className="w-full h-full object-contain bg-black"
                  />
                  {webrtcState === "reconnecting" && (
                    <div
                      data-testid="proctor-reconnecting-overlay"
                      className="absolute inset-x-3 top-3 flex justify-center pointer-events-none"
                    >
                      <span className="rounded-full bg-black/75 border border-warning/40 px-3 py-1 text-[11px] font-medium text-warning">
                        Đang kết nối lại video...
                      </span>
                    </div>
                  )}
                </>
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
                    {webrtcErrorDetail
                      ? webrtcErrorDetail
                      : studentOnline
                        ? signalingStage === "negotiating_ice"
                          ? "Đã nhận tín hiệu từ sinh viên, đang thiết lập luồng video (ICE/TURN)..."
                          : "Đang chờ tín hiệu camera từ thiết bị sinh viên..."
                        : "Sinh viên chưa mở luồng camera trực tiếp hoặc đã rời phòng thi."}
                  </p>
                  {hasTurnConfig === false &&
                    (webrtcState === "failed" ||
                      webrtcState === "disconnected") && (
                      <p className="text-[11px] text-warning">
                        Chưa cấu hình máy chủ TURN cho kết nối khác mạng.
                      </p>
                    )}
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
