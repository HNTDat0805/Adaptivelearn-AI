import { useCallback, useEffect, useRef, useState } from "react"
import { client } from "@/client/client.gen"
import {
  getDefaultMediaPipeConfig,
  type MediaPipeMonitoringConfig,
  mergeServerMonitoringConfig,
} from "@/lib/monitoring/config"
import {
  type ClientCapabilityReport,
  detectClientCapabilities,
  type FacialExpressionLabel,
  type GazeDirection,
  generateClientEventId,
  type HeadDirection,
  type ImageQualityStateAxis,
  type LensOcclusionStateAxis,
  MediaPipeFaceMonitor,
} from "@/lib/monitoring/mediapipeEngine"
import {
  MonitoringService,
  type StudentProctorSignalPayloadItem,
} from "@/services/monitoringService"
import { enqueueKeyedAsyncOp, safeCloseWebSocket } from "@/utils"

export type CameraMonitoringState =
  | "camera_available"
  | "camera_unavailable"
  | "camera_permission_denied"
  | "camera_disabled"
  | "camera_stream_started"
  | "camera_stream_stopped"
  | "camera_stream_interrupted"
  | "camera_error"

export type MediaPipeRuntimeStatus =
  | "idle"
  | "initializing"
  | "active"
  | "fallback_unavailable"
  | "paused"
  | "stopped"

export type MonitoringLifecycleStatus = "IDLE" | "ACTIVE" | "PAUSED" | "STOPPED"

export interface ObservationSignalPayload {
  signal_type: string
  signal_value?: string
  confidence?: number
  quality?: "HIGH" | "MEDIUM" | "LOW" | "INSUFFICIENT" | "UNKNOWN"
  timestamp?: string
  captured_at?: string
  source?: string
  client_event_id?: string
  observation_id?: string
  schema_version?: string
  model_version?: string
  client_processing_version?: string
  signal_metadata?: Record<string, unknown>
}

interface UseCameraMonitoringOptions {
  attemptId?: string
  classroomSessionId?: string
  enabled?: boolean
  userConsent?: boolean
  throttleIntervalMs?: number
  externalCameraEnabled?: boolean
  externalMediaStream?: MediaStream | null
  onCameraViolation?: (
    reason:
      | "CAMERA_OFF"
      | "CAMERA_INTERRUPTED"
      | "CAMERA_PERMISSION_DENIED"
      | "CAMERA_OCCLUDED",
    detail: string,
  ) => void
  getLiveTelemetryMeta?: () => Record<string, unknown>
}

const MAX_OFFLINE_BUFFER_SIZE = 500
const WS_RECONNECT_DELAYS_MS = [1000, 2000, 4000, 8000]
const WS_INITIAL_HANDSHAKE_TIMEOUT_MS = 5000
const WS_MAX_INITIAL_FAILURES_BEFORE_HTTP_FALLBACK = 2
const HTTP_ICE_FLUSH_DELAY_MS = 100
const HTTP_ICE_MAX_BATCH = 20
const MAX_HTTP_ICE_QUEUE = 60
const HTTP_POLL_FAST_MS = 500
const HTTP_POLL_STEADY_MS = 1800
const HTTP_POLL_IDLE_MS = 1500
const HTTP_HEARTBEAT_INTERVAL_MS = 20000
const PROCTOR_OFFER_DEDUP_MS = 10000
const MAX_PROCTOR_WS_BUFFERED_BYTES = 128_000

function buildMonitoringWsUrl(sessionId: string, token: string): string {
  const apiBase =
    (client.instance.defaults.baseURL || "").trim() || window.location.origin
  const normalizedBase = apiBase.startsWith("http")
    ? apiBase.replace(/^http/, "ws")
    : window.location.origin.replace(/^http/, "ws")
  return `${normalizedBase.replace(/\/$/, "")}/api/v1/monitoring/ws/${sessionId}?token=${encodeURIComponent(token)}`
}

export function useCameraMonitoring({
  attemptId,
  classroomSessionId,
  enabled = true,
  userConsent = true,
  throttleIntervalMs = 1500,
  externalCameraEnabled,
  externalMediaStream,
  onCameraViolation,
  getLiveTelemetryMeta,
}: UseCameraMonitoringOptions) {
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [sessionStatus, setSessionStatus] =
    useState<MonitoringLifecycleStatus>("IDLE")
  const [wsStatus, setWsStatus] = useState<
    "disconnected" | "connecting" | "connected" | "error"
  >("disconnected")
  const [cameraState, setCameraState] =
    useState<CameraMonitoringState>("camera_available")
  const [isStreaming, setIsStreaming] = useState<boolean>(false)
  const [isPaused, setIsPaused] = useState<boolean>(false)
  const [signalsCount, setSignalsCount] = useState<number>(0)
  const [lastAnomaly, setLastAnomaly] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [configError, setConfigError] = useState<string | null>(null)
  const [configDegraded, setConfigDegraded] = useState<boolean>(false)
  const [imageQualityState, setImageQualityState] =
    useState<ImageQualityStateAxis>("NOT_EVALUATED")
  const [lensOcclusionState, setLensOcclusionState] =
    useState<LensOcclusionStateAxis>("NOT_EVALUATED")
  const [mediaPipeStatus, setMediaPipeStatus] =
    useState<MediaPipeRuntimeStatus>("idle")
  const [modelInitError, setModelInitError] = useState<string | null>(null)
  const [faceCount, setFaceCount] = useState<number>(0)
  const [headDirection, setHeadDirection] = useState<HeadDirection>("forward")
  const [gazeDirection, setGazeDirection] = useState<GazeDirection | null>(null)
  const [gazeOffScreen, setGazeOffScreen] = useState<boolean>(false)
  const [facialExpression, setFacialExpression] =
    useState<FacialExpressionLabel>("neutral_focused")
  const [mouthMoving, setMouthMoving] = useState<boolean>(false)
  const [isTeacherWatching, setIsTeacherWatching] = useState<boolean>(false)
  const [lastProctorMessage, setLastProctorMessage] = useState<{
    message: string
    sentAt: string
  } | null>(null)
  const [cameraRetryNonce, setCameraRetryNonce] = useState<number>(0)
  const [confidence, setConfidence] = useState<number>(0)
  const [currentFps, setCurrentFps] = useState<number>(
    getDefaultMediaPipeConfig().processingFps,
  )
  const [offlineQueueSize, setOfflineQueueSize] = useState<number>(0)
  const [capabilities, setCapabilities] =
    useState<ClientCapabilityReport | null>(null)

  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const sessionIdRef = useRef<string | null>(null)
  const signalBufferRef = useRef<ObservationSignalPayload[]>([])
  const flushTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const monitorRef = useRef<MediaPipeFaceMonitor | null>(null)
  const configRef = useRef<MediaPipeMonitoringConfig>(
    getDefaultMediaPipeConfig(),
  )
  const wsRef = useRef<WebSocket | null>(null)
  const wsPingTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const wsReconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const wsHandshakeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const httpPollTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const httpHeartbeatTimerRef = useRef<ReturnType<typeof setInterval> | null>(
    null,
  )
  const httpIceFlushTimerRef = useRef<ReturnType<typeof setTimeout> | null>(
    null,
  )
  const usingHttpProctorRef = useRef<boolean>(false)
  const proctorChannelReadyRef = useRef<boolean>(false)
  const sendProctorSignalRef = useRef<
    (item: StudentProctorSignalPayloadItem) => void
  >(() => {})
  const sendHttpTelemetryRef = useRef<
    (payload: Record<string, unknown>) => void
  >(() => {})
  const wsManuallyClosedRef = useRef<boolean>(false)
  const proctorPcsRef = useRef<Map<string, RTCPeerConnection>>(new Map())
  const proctorOfferIdsRef = useRef<Map<string, string>>(new Map())
  const proctorPcCreatedAtRef = useRef<Map<string, number>>(new Map())
  const proctorQueuesRef = useRef<Map<string, Promise<void>>>(new Map())
  const proctorPendingIceRef = useRef<Map<string, RTCIceCandidateInit[]>>(
    new Map(),
  )
  const activeWatcherIdsRef = useRef<Set<string>>(new Set())
  const proctorIceServersRef = useRef<RTCIceServer[]>([])
  const isEncodingSnapshotRef = useRef<boolean>(false)
  const isPausedRef = useRef<boolean>(false)
  const isAcquiringMediaRef = useRef<boolean>(false)
  const cvEpochRef = useRef<number>(0)
  const frameCanvasRef = useRef<HTMLCanvasElement | null>(null)
  const onCameraViolationRef = useRef(onCameraViolation)
  onCameraViolationRef.current = onCameraViolation
  const getLiveTelemetryMetaRef = useRef(getLiveTelemetryMeta)
  getLiveTelemetryMetaRef.current = getLiveTelemetryMeta
  const liveTelemetryRef = useRef<Record<string, unknown>>({})
  liveTelemetryRef.current = {
    face_count: faceCount,
    head_direction: headDirection,
    gaze_direction: gazeDirection,
    gaze_off_screen: gazeOffScreen,
    expression: facialExpression,
    mouth_moving: mouthMoving,
    confidence,
    camera_state: cameraState,
    image_quality_state: imageQualityState,
    lens_occlusion_state: lensOcclusionState,
  }
  const usesExternalCamera = externalCameraEnabled !== undefined
  const externalCameraEnabledRef = useRef<boolean | undefined>(
    externalCameraEnabled,
  )
  const externalMediaStreamRef = useRef<MediaStream | null | undefined>(
    externalMediaStream,
  )
  const prevExternalCameraEnabledRef = useRef<boolean | undefined>(
    externalCameraEnabled,
  )

  externalCameraEnabledRef.current = externalCameraEnabled
  externalMediaStreamRef.current = externalMediaStream

  useEffect(() => {
    sessionIdRef.current = sessionId
  }, [sessionId])

  useEffect(() => {
    isPausedRef.current = isPaused
  }, [isPaused])

  const releaseMediaAndCv = useCallback(() => {
    cvEpochRef.current += 1
    if (monitorRef.current) {
      monitorRef.current.dispose()
      monitorRef.current = null
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.onended = null
        track.onmute = null
        track.stop()
      }
      streamRef.current = null
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
    setIsStreaming(false)
  }, [])

  const stopCvOnly = useCallback((purgeBufferedOpticalSignals = false) => {
    cvEpochRef.current += 1
    if (monitorRef.current) {
      monitorRef.current.dispose()
      monitorRef.current = null
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null
    }
    if (purgeBufferedOpticalSignals && signalBufferRef.current.length > 0) {
      signalBufferRef.current = signalBufferRef.current.filter(
        (sig) => sig.source !== "mediapipe_face_landmarker",
      )
      setOfflineQueueSize(signalBufferRef.current.length)
    }
    setIsStreaming(false)
    setFaceCount(0)
    setHeadDirection("forward")
    setConfidence(0)
  }, [])

  const closeProctorPeer = useCallback((watcherId: string) => {
    const pc = proctorPcsRef.current.get(watcherId)
    if (pc) {
      pc.onicecandidate = null
      pc.onconnectionstatechange = null
      pc.oniceconnectionstatechange = null
      try {
        pc.close()
      } catch {
        // Ignore close errors
      }
      proctorPcsRef.current.delete(watcherId)
    }
    proctorOfferIdsRef.current.delete(watcherId)
    proctorPcCreatedAtRef.current.delete(watcherId)
    proctorPendingIceRef.current.delete(watcherId)
  }, [])

  const closeAllProctorPeers = useCallback(() => {
    for (const watcherId of Array.from(proctorPcsRef.current.keys())) {
      closeProctorPeer(watcherId)
    }
    proctorQueuesRef.current.clear()
    proctorOfferIdsRef.current.clear()
    proctorPcCreatedAtRef.current.clear()
    activeWatcherIdsRef.current.clear()
  }, [closeProctorPeer])

  const hasConnectedProctorWebRTC = useCallback((): boolean => {
    for (const pc of proctorPcsRef.current.values()) {
      if (
        pc.connectionState === "connected" ||
        pc.iceConnectionState === "connected" ||
        pc.iceConnectionState === "completed"
      ) {
        return true
      }
    }
    return false
  }, [])

  const startProctorWebRTCOffer = useCallback(
    async (
      watcherId: string,
      iceServers?: RTCIceServer[],
      options?: { force?: boolean; expectedSessionId?: string },
    ) => {
      if (!watcherId || typeof RTCPeerConnection === "undefined") {
        return
      }
      await enqueueKeyedAsyncOp(
        proctorQueuesRef.current,
        watcherId,
        async () => {
          if (!proctorChannelReadyRef.current) return
          if (
            options?.expectedSessionId &&
            sessionIdRef.current !== options.expectedSessionId
          ) {
            return
          }
          if (Array.isArray(iceServers) && iceServers.length > 0) {
            proctorIceServersRef.current = iceServers
          }
          const activeStream =
            streamRef.current ?? externalMediaStreamRef.current
          const videoTrack = activeStream
            ?.getVideoTracks?.()
            .find((t) => t.readyState === "live")
          if (!activeStream || !videoTrack) {
            return
          }

          const existingPc = proctorPcsRef.current.get(watcherId)
          if (!options?.force && existingPc) {
            const isHealthy =
              existingPc.connectionState === "connected" ||
              existingPc.iceConnectionState === "connected" ||
              existingPc.iceConnectionState === "completed"
            if (isHealthy) return

            const ageMs =
              Date.now() - (proctorPcCreatedAtRef.current.get(watcherId) ?? 0)
            const isNegotiating =
              existingPc.connectionState === "new" ||
              existingPc.connectionState === "connecting" ||
              existingPc.signalingState === "have-local-offer"
            if (isNegotiating && ageMs < PROCTOR_OFFER_DEDUP_MS) {
              return
            }
          }

          closeProctorPeer(watcherId)
          try {
            const offerId =
              typeof crypto !== "undefined" &&
              typeof crypto.randomUUID === "function"
                ? crypto.randomUUID().slice(0, 12)
                : `${Date.now()}-${Math.random().toString(16).slice(2, 8)}`
            const pc = new RTCPeerConnection({
              iceServers: proctorIceServersRef.current,
            })
            proctorPcsRef.current.set(watcherId, pc)
            proctorOfferIdsRef.current.set(watcherId, offerId)
            proctorPcCreatedAtRef.current.set(watcherId, Date.now())

            let sender: RTCRtpSender | null = null
            if (typeof pc.addTransceiver === "function") {
              const transceiver = pc.addTransceiver(videoTrack, {
                direction: "sendonly",
                streams: [activeStream],
              })
              sender = transceiver.sender
            } else if (typeof pc.addTrack === "function") {
              sender = pc.addTrack(videoTrack, activeStream)
            }

            if (sender && typeof sender.getParameters === "function") {
              try {
                const params = sender.getParameters()
                if (params.encodings && params.encodings.length > 0) {
                  params.encodings[0].maxBitrate = 450_000
                  params.encodings[0].maxFramerate = 20
                  void sender.setParameters(params).catch(() => undefined)
                }
              } catch {
                // Non-fatal bitrate cap hint
              }
            }

            pc.onicecandidate = (evt) => {
              if (
                proctorPcsRef.current.get(watcherId) !== pc ||
                proctorOfferIdsRef.current.get(watcherId) !== offerId
              ) {
                return
              }
              if (evt.candidate && proctorChannelReadyRef.current) {
                sendProctorSignalRef.current({
                  signal_type: "proctor_webrtc_ice",
                  watcher_id: watcherId,
                  payload: { ...evt.candidate.toJSON(), offer_id: offerId },
                })
              }
            }

            const handleStateChange = () => {
              if (proctorPcsRef.current.get(watcherId) !== pc) return
              if (
                pc.connectionState === "failed" ||
                pc.connectionState === "closed" ||
                pc.iceConnectionState === "failed" ||
                pc.iceConnectionState === "closed"
              ) {
                closeProctorPeer(watcherId)
              }
            }

            pc.onconnectionstatechange = handleStateChange
            pc.oniceconnectionstatechange = handleStateChange

            const offer = await pc.createOffer()
            if (proctorPcsRef.current.get(watcherId) !== pc) return
            await pc.setLocalDescription(offer)
            if (
              proctorPcsRef.current.get(watcherId) === pc &&
              proctorOfferIdsRef.current.get(watcherId) === offerId &&
              proctorChannelReadyRef.current
            ) {
              sendProctorSignalRef.current({
                signal_type: "proctor_webrtc_offer",
                watcher_id: watcherId,
                payload: {
                  type: offer.type,
                  sdp: offer.sdp,
                  offer_id: offerId,
                },
              })
            }
          } catch {
            closeProctorPeer(watcherId)
          }
        },
      )
    },
    [closeProctorPeer],
  )

  const closeWebSocket = useCallback(() => {
    wsManuallyClosedRef.current = true
    proctorChannelReadyRef.current = false
    if (wsPingTimerRef.current) {
      clearInterval(wsPingTimerRef.current)
      wsPingTimerRef.current = null
    }
    if (wsReconnectTimerRef.current) {
      clearTimeout(wsReconnectTimerRef.current)
      wsReconnectTimerRef.current = null
    }
    if (wsHandshakeTimerRef.current) {
      clearTimeout(wsHandshakeTimerRef.current)
      wsHandshakeTimerRef.current = null
    }
    if (httpPollTimerRef.current) {
      clearTimeout(httpPollTimerRef.current)
      httpPollTimerRef.current = null
    }
    if (httpHeartbeatTimerRef.current) {
      clearInterval(httpHeartbeatTimerRef.current)
      httpHeartbeatTimerRef.current = null
    }
    if (httpIceFlushTimerRef.current) {
      clearTimeout(httpIceFlushTimerRef.current)
      httpIceFlushTimerRef.current = null
    }
    if (usingHttpProctorRef.current && sessionIdRef.current) {
      const sid = sessionIdRef.current
      usingHttpProctorRef.current = false
      void MonitoringService.sendStudentProctorSignals(
        sid,
        [{ signal_type: "student_offline" }],
        { includeIce: false },
      ).catch(() => undefined)
    }
    sendProctorSignalRef.current = () => {}
    sendHttpTelemetryRef.current = () => {}
    closeAllProctorPeers()
    if (wsRef.current) {
      safeCloseWebSocket(wsRef.current)
      wsRef.current = null
    }
    setWsStatus("disconnected")
    setIsTeacherWatching(false)
  }, [closeAllProctorPeers])

  const sendLiveFrameSnapshot = useCallback(
    (options?: { forceFrame?: boolean }) => {
      if (!proctorChannelReadyRef.current) return
      const telemetryPayload = {
        ...liveTelemetryRef.current,
        ...(getLiveTelemetryMetaRef.current?.() ?? {}),
      }

      // Privacy invariant: in HTTP DB-relay mode, send lightweight telemetry JSON only
      // on a separate coalesced channel so it never blocks critical WebRTC SDP/ICE signaling.
      if (usingHttpProctorRef.current) {
        sendHttpTelemetryRef.current(telemetryPayload)
        return
      }

      const ws = wsRef.current
      if (!ws || ws.readyState !== WebSocket.OPEN) return

      const forceFrame = Boolean(options?.forceFrame)
      if (!forceFrame && ws.bufferedAmount > MAX_PROCTOR_WS_BUFFERED_BYTES) {
        return
      }

      const sendPayload = (frameDataUrl: string | null) => {
        const socket = wsRef.current
        if (!socket || socket.readyState !== WebSocket.OPEN) return
        try {
          socket.send(
            JSON.stringify({
              type: "live_frame",
              frame_data_url: frameDataUrl,
              captured_at: new Date().toISOString(),
              telemetry: telemetryPayload,
            }),
          )
        } catch {
          // Non-fatal ephemeral frame send failure
        }
      }

      // Skip canvas JPEG encoding entirely while smooth WebRTC video is live
      if (!forceFrame && hasConnectedProctorWebRTC()) {
        sendPayload(null)
        return
      }

      const video = videoRef.current
      if (
        !video ||
        video.readyState < 2 ||
        video.videoWidth <= 0 ||
        typeof document === "undefined"
      ) {
        sendPayload(null)
        return
      }

      if (isEncodingSnapshotRef.current) return

      if (!frameCanvasRef.current) {
        frameCanvasRef.current = document.createElement("canvas")
      }
      const canvas = frameCanvasRef.current
      canvas.width = 360
      canvas.height = 202
      const ctx = canvas.getContext("2d")
      if (!ctx) {
        sendPayload(null)
        return
      }

      try {
        ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
      } catch {
        sendPayload(null)
        return
      }

      if (
        typeof canvas.toBlob === "function" &&
        typeof FileReader !== "undefined"
      ) {
        isEncodingSnapshotRef.current = true
        try {
          canvas.toBlob(
            (blob) => {
              if (!blob) {
                isEncodingSnapshotRef.current = false
                sendPayload(null)
                return
              }
              const reader = new FileReader()
              reader.onloadend = () => {
                isEncodingSnapshotRef.current = false
                const result =
                  typeof reader.result === "string" ? reader.result : null
                sendPayload(result)
              }
              reader.onerror = () => {
                isEncodingSnapshotRef.current = false
                sendPayload(null)
              }
              reader.readAsDataURL(blob)
            },
            "image/jpeg",
            0.55,
          )
        } catch {
          isEncodingSnapshotRef.current = false
          sendPayload(null)
        }
        return
      }

      try {
        sendPayload(canvas.toDataURL("image/jpeg", 0.55))
      } catch {
        sendPayload(null)
      }
    },
    [hasConnectedProctorWebRTC],
  )

  useEffect(() => {
    if (!isTeacherWatching || wsStatus !== "connected") return
    if (!usingHttpProctorRef.current) {
      sendLiveFrameSnapshot({ forceFrame: true })
    }
    let tick = 0
    const timer = setInterval(() => {
      tick += 1
      if (usingHttpProctorRef.current) {
        // Calm telemetry cadence (~2.0s) decoupled from SDP/ICE signaling
        if (tick % 5 === 0) {
          sendLiveFrameSnapshot()
        }
      } else if (hasConnectedProctorWebRTC()) {
        // Lightweight telemetry heartbeat (~1.2s) while WebRTC streams video
        if (tick % 3 === 0) {
          sendLiveFrameSnapshot()
        }
      } else {
        // Smooth async JPEG fallback (~2.5 FPS) with backpressure guard (WS only)
        sendLiveFrameSnapshot()
      }
    }, 400)
    return () => clearInterval(timer)
  }, [
    isTeacherWatching,
    wsStatus,
    sendLiveFrameSnapshot,
    hasConnectedProctorWebRTC,
  ])

  const retryCamera = useCallback(() => {
    setCameraRetryNonce((n) => n + 1)
  }, [])

  const queueSignal = useCallback((signal: ObservationSignalPayload) => {
    if (signalBufferRef.current.length >= MAX_OFFLINE_BUFFER_SIZE) {
      signalBufferRef.current.shift()
    }
    const ts =
      signal.captured_at || signal.timestamp || new Date().toISOString()
    const evtId =
      signal.client_event_id || signal.observation_id || generateClientEventId()
    const cfg = configRef.current
    signalBufferRef.current.push({
      ...signal,
      confidence: signal.confidence ?? 1.0,
      quality: signal.quality ?? "HIGH",
      timestamp: ts,
      captured_at: ts,
      source: signal.source || "client_dom_detector",
      client_event_id: evtId,
      observation_id: evtId,
      schema_version: signal.schema_version || cfg.schemaVersion,
      model_version: signal.model_version || cfg.modelVersion,
      client_processing_version:
        signal.client_processing_version || cfg.clientProcessingVersion,
    })
    setOfflineQueueSize(signalBufferRef.current.length)
  }, [])

  const queueSignals = useCallback((signals: ObservationSignalPayload[]) => {
    const cfg = configRef.current
    for (const s of signals) {
      if (signalBufferRef.current.length >= MAX_OFFLINE_BUFFER_SIZE) {
        signalBufferRef.current.shift()
      }
      const ts = s.captured_at || s.timestamp || new Date().toISOString()
      const evtId =
        s.client_event_id || s.observation_id || generateClientEventId()
      signalBufferRef.current.push({
        ...s,
        confidence: s.confidence ?? 1.0,
        quality: s.quality ?? "HIGH",
        timestamp: ts,
        captured_at: ts,
        source: s.source || "mediapipe_face_landmarker",
        client_event_id: evtId,
        observation_id: evtId,
        schema_version: s.schema_version || cfg.schemaVersion,
        model_version: s.model_version || cfg.modelVersion,
        client_processing_version:
          s.client_processing_version || cfg.clientProcessingVersion,
      })
    }
    setOfflineQueueSize(signalBufferRef.current.length)
  }, [])

  const flushSignals = useCallback(async () => {
    const currentSessionId = sessionIdRef.current
    if (!currentSessionId || isPausedRef.current) return
    if (typeof navigator !== "undefined" && navigator.onLine === false) return

    const pendingSignals = [...signalBufferRef.current]
    if (pendingSignals.length === 0) return
    signalBufferRef.current = []
    setOfflineQueueSize(0)

    const ws = wsRef.current
    if (ws && ws.readyState === WebSocket.OPEN) {
      try {
        ws.send(JSON.stringify({ signals: pendingSignals }))
        setSignalsCount((prev) => prev + pendingSignals.length)
        return
      } catch {
        // Fall through to REST fallback seamlessly
      }
    }

    try {
      const response = await client.instance.post(
        `/api/v1/monitoring/sessions/${currentSessionId}/signals`,
        { signals: pendingSignals },
      )

      if (response.data && Array.isArray(response.data)) {
        setSignalsCount((prev) => prev + response.data.length)
        const anomalies = response.data.filter((s: { signal_type: string }) =>
          s.signal_type.startsWith("ANOMALY_"),
        )
        if (anomalies.length > 0) {
          setLastAnomaly(anomalies[anomalies.length - 1].signal_type)
        }
      }
    } catch (err: unknown) {
      // Preserve unsent signals cleanly for next flush after transient network failure
      const combined = [...pendingSignals, ...signalBufferRef.current].slice(
        -MAX_OFFLINE_BUFFER_SIZE,
      )
      signalBufferRef.current = combined
      setOfflineQueueSize(combined.length)
      console.warn("monitoring_signal_flush_failed", err)
    }
  }, [])

  const startLocalCvPipeline = useCallback(
    async (
      videoEl: HTMLVideoElement,
      cfg: MediaPipeMonitoringConfig,
      isStillActive: () => boolean,
    ) => {
      const capReport = detectClientCapabilities(cfg)
      setCapabilities(capReport)

      if (!cfg.enabled || !capReport.canRunCvInference) {
        setMediaPipeStatus("fallback_unavailable")
        setModelInitError(
          !cfg.enabled
            ? "Phân tích MediaPipe cục bộ đang tắt theo cấu hình."
            : "Thiết bị hoặc trình duyệt không hỗ trợ WebAssembly CV, đã chuyển sang chế độ cơ bản.",
        )
        queueSignal({
          signal_type: "LOW_VISIBILITY",
          signal_value: capReport.fallbackReason || "cv_capability_unsupported",
          confidence: 1.0,
          quality: "INSUFFICIENT",
          source: "client_capability_detector",
        })
        return
      }

      const effectiveCfg: MediaPipeMonitoringConfig = {
        ...(capReport.performanceTier === "constrained"
          ? { ...cfg, processingFps: capReport.recommendedFps }
          : cfg),
        monitoringContext: classroomSessionId
          ? "ONLINE_CLASSROOM"
          : "ASSESSMENT_ATTEMPT",
      }

      if (capReport.performanceTier === "constrained") {
        queueSignal({
          signal_type: "LOW_VISIBILITY",
          signal_value: "resource_constrained_device_throttled",
          confidence: 0.9,
          quality: "LOW",
          source: "client_capability_detector",
        })
      }

      setMediaPipeStatus("initializing")
      setModelInitError(null)
      const monitor = new MediaPipeFaceMonitor(effectiveCfg)
      try {
        await monitor.init()
        if (!isStillActive()) {
          monitor.dispose()
          return
        }
        monitorRef.current = monitor
        setMediaPipeStatus("active")
        setCurrentFps(monitor.getActiveFps())
        monitor.start(
          videoEl,
          (events) => {
            if (!isStillActive()) return
            queueSignals(events)
            const occludedEvt = events.find(
              (ev) => ev.signal_type === "CAMERA_OCCLUDED",
            )
            if (occludedEvt) {
              onCameraViolationRef.current?.(
                "CAMERA_OCCLUDED",
                "Camera có dấu hiệu bị che khuất hoặc mất hình ảnh trong lúc thi.",
              )
            }
          },
          (snapshot, fps) => {
            if (!isStillActive()) return
            setFaceCount(snapshot.faceCount)
            setHeadDirection(snapshot.headDirection)
            setGazeDirection(snapshot.gazeEstimate?.direction ?? null)
            setGazeOffScreen(Boolean(snapshot.gazeEstimate?.offScreenLikely))
            setFacialExpression(
              snapshot.facialExpression?.label ?? "neutral_focused",
            )
            setMouthMoving(Boolean(snapshot.facialExpression?.mouthMoving))
            setConfidence(snapshot.confidence)
            setCurrentFps(fps)
            setImageQualityState(snapshot.imageQualityState)
            setLensOcclusionState(snapshot.lensOcclusionState)
          },
          (err) => {
            if (!isStillActive()) return
            setCapabilities(
              detectClientCapabilities(effectiveCfg, {
                modelInitFailed: true,
                failureReason: "runtime_inference_failure",
              }),
            )
            setMediaPipeStatus("fallback_unavailable")
            setModelInitError(
              err instanceof Error
                ? err.message
                : "Phân tích hình ảnh cục bộ gặp sự cố, đã chuyển về chế độ cơ bản.",
            )
          },
        )
      } catch (err: unknown) {
        monitor.dispose()
        if (!isStillActive()) return
        const msg =
          err instanceof Error
            ? err.message
            : "Không thể khởi tạo mô hình nhận diện khuôn mặt cục bộ."
        console.warn("mediapipe_cv_init_failed", msg)
        setCapabilities(
          detectClientCapabilities(effectiveCfg, {
            modelInitFailed: true,
            failureReason: msg,
          }),
        )
        setMediaPipeStatus("fallback_unavailable")
        setModelInitError(msg)
      }
    },
    [classroomSessionId, queueSignal, queueSignals],
  )

  const acquireCameraStream = useCallback(async (): Promise<{
    stream: MediaStream | null
    state: CameraMonitoringState
  }> => {
    try {
      if (!navigator.mediaDevices?.getUserMedia) {
        setErrorMessage(
          "Trình duyệt không hỗ trợ hoặc không tìm thấy thiết bị camera.",
        )
        return { stream: null, state: "camera_unavailable" }
      }
      isAcquiringMediaRef.current = true
      const mediaStream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 640 },
          height: { ideal: 360 },
          frameRate: { ideal: 20, max: 24 },
          facingMode: "user",
        },
        audio: false,
      })
      setTimeout(() => {
        isAcquiringMediaRef.current = false
      }, 250)
      setErrorMessage(null)

      const videoTrack = mediaStream.getVideoTracks()[0]
      if (videoTrack) {
        videoTrack.onended = () => {
          if (monitorRef.current) {
            monitorRef.current.dispose()
            monitorRef.current = null
          }
          streamRef.current = null
          if (videoRef.current) {
            try {
              videoRef.current.srcObject = null
            } catch {
              // Ignore teardown cleanup error on detached video element
            }
          }
          setCameraState("camera_stream_interrupted")
          setMediaPipeStatus("fallback_unavailable")
          setIsStreaming(false)
          setErrorMessage(
            "Kết nối luồng camera bị gián đoạn trong quá trình học.",
          )
          queueSignal({
            signal_type: "CAMERA_STREAM_INTERRUPTED",
            signal_value: "camera_stream_interrupted",
            confidence: 1.0,
            source: "client_camera_sensor",
          })
          onCameraViolationRef.current?.(
            "CAMERA_INTERRUPTED",
            "Luồng camera bị ngắt hoặc tắt trong quá trình làm bài thi.",
          )
        }
        videoTrack.onmute = () => {
          queueSignal({
            signal_type: "CAMERA_STREAM_INTERRUPTED",
            signal_value: "camera_stream_interrupted",
            confidence: 0.9,
            source: "client_camera_sensor",
          })
        }
      }
      return { stream: mediaStream, state: "camera_stream_started" }
    } catch (err: unknown) {
      isAcquiringMediaRef.current = false
      const error = err as { name?: string; message?: string }
      if (
        error.name === "NotAllowedError" ||
        error.name === "PermissionDeniedError"
      ) {
        setErrorMessage(
          "Quyền truy cập camera bị từ chối. Chức năng quan sát hình ảnh đang tắt.",
        )
        return { stream: null, state: "camera_permission_denied" }
      }
      if (
        error.name === "NotFoundError" ||
        error.name === "DevicesNotFoundError"
      ) {
        setErrorMessage("Không phát hiện phần cứng camera trên thiết bị này.")
        return { stream: null, state: "camera_unavailable" }
      }
      if (
        error.name === "NotReadableError" ||
        error.name === "TrackStartError"
      ) {
        setErrorMessage(
          "Thiết bị camera đang được sử dụng bởi ứng dụng khác hoặc không thể đọc dữ liệu.",
        )
        return { stream: null, state: "camera_unavailable" }
      }
      setErrorMessage(error.message || "Không thể khởi tạo cảm biến camera.")
      return { stream: null, state: "camera_error" }
    }
  }, [queueSignal])

  useEffect(() => {
    const hasTarget = Boolean(attemptId || classroomSessionId)
    if (!enabled || !hasTarget || !userConsent) {
      if (!userConsent || !enabled) {
        setCameraState("camera_disabled")
        setMediaPipeStatus("stopped")
        setSessionStatus("IDLE")
        releaseMediaAndCv()
        closeWebSocket()
      }
      return
    }

    let isSubscribed = true
    void cameraRetryNonce

    async function initMonitoring() {
      // Fail-closed config resolution: never run silent unverified defaults if server config fails
      try {
        const serverCfg = await MonitoringService.getConfig()
        configRef.current = mergeServerMonitoringConfig(
          getDefaultMediaPipeConfig(),
          serverCfg,
        )
        setConfigError(null)
        setConfigDegraded(false)
        setCurrentFps(configRef.current.processingFps)
      } catch (err: unknown) {
        if (!isSubscribed) return
        const msg =
          err instanceof Error
            ? `Không thể tải cấu hình giám sát từ máy chủ (${err.message}). Đã tạm dừng kích hoạt CV cục bộ theo chế độ an toàn.`
            : "Không thể tải cấu hình giám sát từ máy chủ. Đã tạm dừng kích hoạt CV cục bộ."
        setConfigError(msg)
        setConfigDegraded(true)
        setErrorMessage(msg)
        setMediaPipeStatus("fallback_unavailable")
        return
      }

      const preCapabilities = detectClientCapabilities(configRef.current)
      setCapabilities(preCapabilities)
      setCurrentFps(
        preCapabilities.recommendedFps > 0
          ? preCapabilities.recommendedFps
          : configRef.current.processingFps,
      )

      let mediaStream: MediaStream | null = null
      let resolvedCameraState: CameraMonitoringState = "camera_disabled"

      if (usesExternalCamera) {
        const extCamOn = Boolean(externalCameraEnabledRef.current)
        const extStream = externalMediaStreamRef.current ?? null
        const liveTrack = extStream
          ?.getVideoTracks()
          .find((t) => t.readyState === "live" && t.enabled)
        if (extCamOn && extStream && liveTrack) {
          mediaStream = extStream
          resolvedCameraState = "camera_stream_started"
        } else if (extCamOn) {
          resolvedCameraState = "camera_available"
        } else {
          resolvedCameraState = "camera_disabled"
        }
      } else {
        const acquired = await acquireCameraStream()
        mediaStream = acquired.stream
        resolvedCameraState = acquired.state
      }

      if (!isSubscribed) {
        if (mediaStream && !usesExternalCamera) {
          for (const track of mediaStream.getTracks()) {
            track.stop()
          }
        }
        return
      }

      setCameraState(resolvedCameraState)
      if (mediaStream) {
        if (!usesExternalCamera) {
          streamRef.current = mediaStream
        }
        setIsStreaming(true)
        if (videoRef.current) {
          try {
            videoRef.current.srcObject = mediaStream
            await videoRef.current.play()
          } catch {
            // Autoplay or video attachment fallback
          }
        }
      } else if (resolvedCameraState === "camera_disabled") {
        setMediaPipeStatus("paused")
      } else {
        setMediaPipeStatus("fallback_unavailable")
      }

      try {
        const sessionRes = await client.instance.post(
          "/api/v1/monitoring/sessions",
          {
            ...(attemptId ? { attempt_id: attemptId } : {}),
            ...(classroomSessionId
              ? { classroom_session_id: classroomSessionId }
              : {}),
            camera_state: resolvedCameraState,
            client_metadata: {
              language: navigator.language,
              screen: `${window.screen.width}x${window.screen.height}`,
              context_type: classroomSessionId
                ? "ONLINE_CLASSROOM"
                : "ASSESSMENT_ATTEMPT",
              schema_version: configRef.current.schemaVersion,
              mediapipe_model_version: configRef.current.modelVersion,
              client_processing_version:
                configRef.current.clientProcessingVersion,
              capability_tier: preCapabilities.performanceTier,
              wasm_status: preCapabilities.wasm,
              camera_api_status: preCapabilities.cameraApi,
              recommended_fps: preCapabilities.recommendedFps,
            },
          },
        )

        if (isSubscribed && sessionRes.data?.id) {
          const newSessionId = String(sessionRes.data.id)
          setSessionId(newSessionId)
          setSessionStatus("ACTIVE")
          sessionIdRef.current = newSessionId

          const token =
            typeof window !== "undefined"
              ? window.localStorage.getItem("access_token")
              : null
          const preferredTransport =
            (
              sessionRes.data as {
                proctoring_transport?: "websocket" | "http_polling"
              }
            )?.proctoring_transport ?? "websocket"

          if (token) {
            wsManuallyClosedRef.current = false
            usingHttpProctorRef.current = false
            proctorChannelReadyRef.current = false
            let reconnectAttempt = 0
            let everOpenedWs = false
            let initialWsFailures = 0
            let httpCursorId: number | undefined
            const httpIceQueue: StudentProctorSignalPayloadItem[] = []
            let httpSendInFlight: Promise<void> = Promise.resolve()

            const clearWsHandshakeTimer = () => {
              if (wsHandshakeTimerRef.current) {
                clearTimeout(wsHandshakeTimerRef.current)
                wsHandshakeTimerRef.current = null
              }
            }

            const queueHttpBatch = (
              items: StudentProctorSignalPayloadItem[],
              options?: { includeIce?: boolean },
            ) => {
              if (!isSubscribed || wsManuallyClosedRef.current || !items.length)
                return
              const includeIce =
                options?.includeIce ?? proctorIceServersRef.current.length === 0
              httpSendInFlight = httpSendInFlight
                .then(async () => {
                  if (!isSubscribed || wsManuallyClosedRef.current) return
                  const res = await MonitoringService.sendStudentProctorSignals(
                    newSessionId,
                    items,
                    { includeIce },
                  )
                  if (
                    Array.isArray(res.ice_servers) &&
                    res.ice_servers.length > 0
                  ) {
                    proctorIceServersRef.current = res.ice_servers
                  }
                })
                .catch(() => undefined)
            }

            const flushHttpIce = (extra?: StudentProctorSignalPayloadItem) => {
              if (httpIceFlushTimerRef.current) {
                clearTimeout(httpIceFlushTimerRef.current)
                httpIceFlushTimerRef.current = null
              }
              const queued = httpIceQueue.splice(0, httpIceQueue.length)
              // Ensure an offer is always persisted before its ICE candidates
              const batch =
                extra?.signal_type === "proctor_webrtc_offer"
                  ? [extra, ...queued]
                  : extra
                    ? [...queued, extra]
                    : queued
              if (batch.length > 0) {
                queueHttpBatch(batch, {
                  includeIce: proctorIceServersRef.current.length === 0,
                })
              }
            }

            const handleProctorMessage = (msg: {
              type?: string
              watching?: boolean
              watcher_ids?: string[]
              watcher_id?: string
              ice_servers?: RTCIceServer[]
              payload?: unknown
              message?: string
              sent_at?: string
            }) => {
              if (msg.type === "proctor_watch_state") {
                const watching = Boolean(msg.watching)
                const hadWatchers = activeWatcherIdsRef.current.size > 0
                setIsTeacherWatching(watching)
                if (
                  Array.isArray(msg.ice_servers) &&
                  msg.ice_servers.length > 0
                ) {
                  proctorIceServersRef.current = msg.ice_servers
                }
                if (Array.isArray(msg.watcher_ids)) {
                  const nextSet = new Set(msg.watcher_ids)
                  for (const existingId of Array.from(
                    activeWatcherIdsRef.current,
                  )) {
                    if (!nextSet.has(existingId)) {
                      activeWatcherIdsRef.current.delete(existingId)
                      void enqueueKeyedAsyncOp(
                        proctorQueuesRef.current,
                        existingId,
                        async () => {
                          closeProctorPeer(existingId)
                        },
                      )
                    }
                  }
                  for (const wid of nextSet) {
                    activeWatcherIdsRef.current.add(wid)
                    void startProctorWebRTCOffer(wid, msg.ice_servers, {
                      expectedSessionId: newSessionId,
                    })
                  }
                } else if (!watching) {
                  closeAllProctorPeers()
                }
                if (watching && !usingHttpProctorRef.current && !hadWatchers) {
                  sendLiveFrameSnapshot({ forceFrame: true })
                }
              } else if (msg.type === "watcher_online" && msg.watcher_id) {
                activeWatcherIdsRef.current.add(msg.watcher_id)
                setIsTeacherWatching(true)
                void startProctorWebRTCOffer(msg.watcher_id, msg.ice_servers, {
                  expectedSessionId: newSessionId,
                })
              } else if (msg.type === "watcher_offline" && msg.watcher_id) {
                const wid = msg.watcher_id
                activeWatcherIdsRef.current.delete(wid)
                void enqueueKeyedAsyncOp(
                  proctorQueuesRef.current,
                  wid,
                  async () => {
                    closeProctorPeer(wid)
                  },
                )
                if (activeWatcherIdsRef.current.size === 0) {
                  setIsTeacherWatching(false)
                }
              } else if (
                msg.type === "proctor_webrtc_request" &&
                msg.watcher_id
              ) {
                activeWatcherIdsRef.current.add(msg.watcher_id)
                setIsTeacherWatching(true)
                void startProctorWebRTCOffer(msg.watcher_id, msg.ice_servers, {
                  expectedSessionId: newSessionId,
                })
              } else if (
                msg.type === "proctor_webrtc_answer" &&
                msg.watcher_id &&
                msg.payload
              ) {
                const wid = msg.watcher_id
                const rawAnswer = msg.payload as RTCSessionDescriptionInit & {
                  offer_id?: unknown
                }
                const incomingOfferId =
                  typeof rawAnswer.offer_id === "string"
                    ? rawAnswer.offer_id
                    : undefined
                const { offer_id: _ignoredOfferId, ...cleanAnswer } = rawAnswer
                void enqueueKeyedAsyncOp(
                  proctorQueuesRef.current,
                  wid,
                  async () => {
                    if (sessionIdRef.current !== newSessionId) return
                    const currentOfferId = proctorOfferIdsRef.current.get(wid)
                    if (
                      currentOfferId &&
                      incomingOfferId &&
                      currentOfferId !== incomingOfferId
                    ) {
                      return
                    }
                    const pc = proctorPcsRef.current.get(wid)
                    if (pc?.signalingState !== "have-local-offer") return
                    await pc.setRemoteDescription(
                      new RTCSessionDescription(cleanAnswer),
                    )
                    const queued = proctorPendingIceRef.current.get(wid) ?? []
                    proctorPendingIceRef.current.delete(wid)
                    for (const cand of queued) {
                      await pc
                        .addIceCandidate(new RTCIceCandidate(cand))
                        .catch(() => undefined)
                    }
                  },
                )
              } else if (
                msg.type === "proctor_webrtc_ice" &&
                msg.watcher_id &&
                msg.payload
              ) {
                const wid = msg.watcher_id
                const rawCand = msg.payload as RTCIceCandidateInit & {
                  offer_id?: unknown
                }
                const incomingOfferId =
                  typeof rawCand.offer_id === "string"
                    ? rawCand.offer_id
                    : undefined
                const { offer_id: _ignoredIceOfferId, ...cleanCand } = rawCand
                void enqueueKeyedAsyncOp(
                  proctorQueuesRef.current,
                  wid,
                  async () => {
                    if (sessionIdRef.current !== newSessionId) return
                    const currentOfferId = proctorOfferIdsRef.current.get(wid)
                    if (
                      currentOfferId &&
                      incomingOfferId &&
                      currentOfferId !== incomingOfferId
                    ) {
                      return
                    }
                    const pc = proctorPcsRef.current.get(wid)
                    if (pc?.remoteDescription) {
                      await pc
                        .addIceCandidate(new RTCIceCandidate(cleanCand))
                        .catch(() => undefined)
                    } else {
                      const list = proctorPendingIceRef.current.get(wid) ?? []
                      list.push(cleanCand)
                      proctorPendingIceRef.current.set(wid, list)
                    }
                  },
                )
              } else if (msg.type === "request_snapshot") {
                sendLiveFrameSnapshot({ forceFrame: true })
              } else if (msg.type === "proctor_message") {
                const msgText =
                  typeof msg.message === "string"
                    ? msg.message
                    : msg.payload &&
                        typeof msg.payload === "object" &&
                        "message" in msg.payload
                      ? String(
                          (msg.payload as { message?: unknown }).message ?? "",
                        )
                      : ""
                if (msgText) {
                  setLastProctorMessage({
                    message: msgText,
                    sentAt: String(msg.sent_at || new Date().toISOString()),
                  })
                }
              }
            }

            const startHttpProctorPolling = () => {
              if (
                !isSubscribed ||
                wsManuallyClosedRef.current ||
                usingHttpProctorRef.current
              ) {
                return
              }
              usingHttpProctorRef.current = true
              clearWsHandshakeTimer()
              if (wsPingTimerRef.current) {
                clearInterval(wsPingTimerRef.current)
                wsPingTimerRef.current = null
              }
              if (wsReconnectTimerRef.current) {
                clearTimeout(wsReconnectTimerRef.current)
                wsReconnectTimerRef.current = null
              }
              if (wsRef.current) {
                safeCloseWebSocket(wsRef.current)
                wsRef.current = null
              }
              let httpTelemetryInFlight = false
              let pendingHttpTelemetry: Record<string, unknown> | null = null
              const flushHttpTelemetry = () => {
                if (
                  !isSubscribed ||
                  wsManuallyClosedRef.current ||
                  httpTelemetryInFlight ||
                  !pendingHttpTelemetry
                ) {
                  return
                }
                const nextPayload = pendingHttpTelemetry
                pendingHttpTelemetry = null
                httpTelemetryInFlight = true
                void MonitoringService.sendStudentProctorSignals(
                  newSessionId,
                  [{ signal_type: "live_telemetry", payload: nextPayload }],
                  { includeIce: proctorIceServersRef.current.length === 0 },
                )
                  .catch(() => undefined)
                  .finally(() => {
                    httpTelemetryInFlight = false
                    if (
                      pendingHttpTelemetry &&
                      isSubscribed &&
                      !wsManuallyClosedRef.current
                    ) {
                      flushHttpTelemetry()
                    }
                  })
              }
              sendHttpTelemetryRef.current = (telemetryPayload) => {
                if (!isSubscribed || wsManuallyClosedRef.current) return
                pendingHttpTelemetry = telemetryPayload
                flushHttpTelemetry()
              }

              sendProctorSignalRef.current = (
                item: StudentProctorSignalPayloadItem,
              ) => {
                if (item.signal_type === "live_telemetry") {
                  const telPayload =
                    item.payload && typeof item.payload === "object"
                      ? (item.payload as Record<string, unknown>)
                      : {}
                  sendHttpTelemetryRef.current(telPayload)
                  return
                }
                if (item.signal_type === "proctor_webrtc_ice") {
                  if (httpIceQueue.length >= MAX_HTTP_ICE_QUEUE) {
                    httpIceQueue.shift()
                  }
                  httpIceQueue.push(item)
                  if (httpIceQueue.length >= HTTP_ICE_MAX_BATCH) {
                    flushHttpIce()
                  } else if (!httpIceFlushTimerRef.current) {
                    httpIceFlushTimerRef.current = setTimeout(() => {
                      flushHttpIce()
                    }, HTTP_ICE_FLUSH_DELAY_MS)
                  }
                  return
                }
                flushHttpIce(item)
              }
              proctorChannelReadyRef.current = true
              setWsStatus("connected")

              let httpBootstrapped = false
              let pollInFlight = false
              const computeDelay = () => {
                if (activeWatcherIdsRef.current.size === 0) {
                  return HTTP_POLL_IDLE_MS
                }
                for (const wid of activeWatcherIdsRef.current) {
                  const pc = proctorPcsRef.current.get(wid)
                  if (
                    !pc ||
                    (pc.connectionState !== "connected" &&
                      pc.iceConnectionState !== "connected" &&
                      pc.iceConnectionState !== "completed")
                  ) {
                    return HTTP_POLL_FAST_MS
                  }
                }
                return HTTP_POLL_STEADY_MS
              }

              const runPoll = async () => {
                if (
                  !isSubscribed ||
                  wsManuallyClosedRef.current ||
                  pollInFlight
                )
                  return
                pollInFlight = true
                try {
                  if (!httpBootstrapped) {
                    const bootRes =
                      await MonitoringService.sendStudentProctorSignals(
                        newSessionId,
                        [{ signal_type: "student_online" }],
                        { includeIce: true },
                      )
                    if (!isSubscribed || wsManuallyClosedRef.current) return
                    httpBootstrapped = true
                    httpCursorId = bootRes.latest_id
                    if (
                      Array.isArray(bootRes.ice_servers) &&
                      bootRes.ice_servers.length > 0
                    ) {
                      proctorIceServersRef.current = bootRes.ice_servers
                    }
                    setWsStatus("connected")
                    proctorChannelReadyRef.current = true
                    handleProctorMessage({
                      type: "proctor_watch_state",
                      watching: bootRes.watching,
                      watcher_ids: bootRes.watcher_ids,
                      ice_servers: bootRes.ice_servers,
                    })
                    return
                  }
                  const pollRes =
                    await MonitoringService.pollStudentProctorSignals(
                      newSessionId,
                      httpCursorId,
                      { includeIce: proctorIceServersRef.current.length === 0 },
                    )
                  if (!isSubscribed || wsManuallyClosedRef.current) return
                  if (typeof pollRes.latest_id === "number") {
                    httpCursorId = Math.max(
                      httpCursorId ?? 0,
                      pollRes.latest_id,
                    )
                  }
                  if (
                    Array.isArray(pollRes.ice_servers) &&
                    pollRes.ice_servers.length > 0
                  ) {
                    proctorIceServersRef.current = pollRes.ice_servers
                  }
                  setWsStatus("connected")
                  proctorChannelReadyRef.current = true
                  handleProctorMessage({
                    type: "proctor_watch_state",
                    watching: pollRes.watching,
                    watcher_ids: pollRes.watcher_ids,
                    ice_servers: pollRes.ice_servers,
                  })
                  for (const sig of pollRes.signals ?? []) {
                    handleProctorMessage({
                      type: sig.type,
                      watcher_id: sig.watcher_id ?? undefined,
                      payload: sig.payload,
                      ice_servers: pollRes.ice_servers,
                      sent_at: sig.created_at,
                    })
                  }
                } catch {
                  if (isSubscribed && !wsManuallyClosedRef.current) {
                    setWsStatus("error")
                  }
                } finally {
                  pollInFlight = false
                  if (isSubscribed && !wsManuallyClosedRef.current) {
                    httpPollTimerRef.current = setTimeout(() => {
                      void runPoll()
                    }, computeDelay())
                  }
                }
              }

              const bootstrap = async () => {
                try {
                  const res = await MonitoringService.sendStudentProctorSignals(
                    newSessionId,
                    [{ signal_type: "student_online" }],
                    { includeIce: true },
                  )
                  if (!isSubscribed || wsManuallyClosedRef.current) return
                  httpBootstrapped = true
                  httpCursorId = res.latest_id
                  if (
                    Array.isArray(res.ice_servers) &&
                    res.ice_servers.length > 0
                  ) {
                    proctorIceServersRef.current = res.ice_servers
                  }
                  handleProctorMessage({
                    type: "proctor_watch_state",
                    watching: res.watching,
                    watcher_ids: res.watcher_ids,
                    ice_servers: res.ice_servers,
                  })
                } catch {
                  if (!isSubscribed || wsManuallyClosedRef.current) return
                  setWsStatus("error")
                }
                if (!isSubscribed || wsManuallyClosedRef.current) return
                httpHeartbeatTimerRef.current = setInterval(() => {
                  if (!isSubscribed || wsManuallyClosedRef.current) return
                  void MonitoringService.sendStudentProctorSignals(
                    newSessionId,
                    [{ signal_type: "student_heartbeat" }],
                    { includeIce: proctorIceServersRef.current.length === 0 },
                  ).catch(() => undefined)
                }, HTTP_HEARTBEAT_INTERVAL_MS)
                httpPollTimerRef.current = setTimeout(() => {
                  void runPoll()
                }, computeDelay())
              }

              void bootstrap()
            }

            const connectMonitoringWs = () => {
              if (
                !isSubscribed ||
                wsManuallyClosedRef.current ||
                usingHttpProctorRef.current
              ) {
                return
              }
              try {
                setWsStatus("connecting")
                const ws = new WebSocket(
                  buildMonitoringWsUrl(newSessionId, token),
                )
                wsRef.current = ws
                sendProctorSignalRef.current = (
                  item: StudentProctorSignalPayloadItem,
                ) => {
                  if (wsRef.current?.readyState === WebSocket.OPEN) {
                    try {
                      wsRef.current.send(
                        JSON.stringify({
                          type: item.signal_type,
                          watcher_id: item.watcher_id,
                          payload: item.payload,
                        }),
                      )
                    } catch {
                      // Ignore send race
                    }
                  }
                }
                clearWsHandshakeTimer()
                wsHandshakeTimerRef.current = setTimeout(() => {
                  if (
                    !isSubscribed ||
                    wsManuallyClosedRef.current ||
                    usingHttpProctorRef.current ||
                    wsRef.current !== ws ||
                    everOpenedWs
                  ) {
                    return
                  }
                  if (ws.readyState !== WebSocket.OPEN) {
                    startHttpProctorPolling()
                  }
                }, WS_INITIAL_HANDSHAKE_TIMEOUT_MS)

                ws.onopen = () => {
                  if (
                    !isSubscribed ||
                    usingHttpProctorRef.current ||
                    wsRef.current !== ws
                  ) {
                    return
                  }
                  clearWsHandshakeTimer()
                  everOpenedWs = true
                  initialWsFailures = 0
                  reconnectAttempt = 0
                  proctorChannelReadyRef.current = true
                  setWsStatus("connected")
                  if (wsPingTimerRef.current) {
                    clearInterval(wsPingTimerRef.current)
                  }
                  wsPingTimerRef.current = setInterval(() => {
                    if (ws.readyState === WebSocket.OPEN) {
                      try {
                        ws.send(JSON.stringify({ type: "ping" }))
                      } catch {
                        // Ignore ping send race
                      }
                    }
                  }, 25000)
                }
                ws.onmessage = (evt) => {
                  if (!isSubscribed || usingHttpProctorRef.current) return
                  try {
                    const parsed = JSON.parse(evt.data) as {
                      type?: string
                      watching?: boolean
                      watcher_ids?: string[]
                      watcher_id?: string
                      ice_servers?: RTCIceServer[]
                      payload?: unknown
                      message?: string
                      sent_at?: string
                    }
                    handleProctorMessage(parsed)
                  } catch {
                    // Ignore non-JSON or malformed WS frames
                  }
                }
                ws.onclose = () => {
                  clearWsHandshakeTimer()
                  if (wsRef.current === ws) {
                    wsRef.current = null
                    proctorChannelReadyRef.current = false
                  }
                  if (wsPingTimerRef.current) {
                    clearInterval(wsPingTimerRef.current)
                    wsPingTimerRef.current = null
                  }
                  if (usingHttpProctorRef.current) return
                  setWsStatus("disconnected")
                  setIsTeacherWatching(false)
                  closeAllProctorPeers()
                  if (
                    !everOpenedWs &&
                    isSubscribed &&
                    !wsManuallyClosedRef.current
                  ) {
                    initialWsFailures += 1
                    if (
                      initialWsFailures >=
                      WS_MAX_INITIAL_FAILURES_BEFORE_HTTP_FALLBACK
                    ) {
                      startHttpProctorPolling()
                      return
                    }
                  }
                  if (isSubscribed && !wsManuallyClosedRef.current) {
                    const delay =
                      WS_RECONNECT_DELAYS_MS[
                        Math.min(
                          reconnectAttempt,
                          WS_RECONNECT_DELAYS_MS.length - 1,
                        )
                      ]
                    reconnectAttempt += 1
                    wsReconnectTimerRef.current = setTimeout(
                      connectMonitoringWs,
                      delay,
                    )
                  }
                }
                ws.onerror = () => {
                  if (usingHttpProctorRef.current) return
                  setWsStatus("error")
                  setIsTeacherWatching(false)
                }
              } catch {
                startHttpProctorPolling()
              }
            }

            if (
              preferredTransport === "http_polling" ||
              typeof WebSocket === "undefined"
            ) {
              startHttpProctorPolling()
            } else {
              connectMonitoringWs()
            }
          }

          queueSignal({
            signal_type:
              resolvedCameraState === "camera_disabled"
                ? "CAMERA_DISABLED"
                : resolvedCameraState === "camera_unavailable" ||
                    resolvedCameraState === "camera_permission_denied" ||
                    resolvedCameraState === "camera_error"
                  ? "CAMERA_UNAVAILABLE"
                  : "CAMERA_STATE_CHANGED",
            signal_value: resolvedCameraState,
            confidence: 1.0,
            source: "client_camera_sensor",
          })

          if (mediaStream && videoRef.current) {
            for (const wid of Array.from(activeWatcherIdsRef.current)) {
              void startProctorWebRTCOffer(wid)
            }
            const startEpoch = ++cvEpochRef.current
            void startLocalCvPipeline(
              videoRef.current,
              configRef.current,
              () =>
                isSubscribed &&
                cvEpochRef.current === startEpoch &&
                (!usesExternalCamera ||
                  Boolean(externalCameraEnabledRef.current)),
            )
          }
        }
      } catch (err: unknown) {
        console.warn("monitoring_session_init_failed", err)
      }
    }

    void initMonitoring()

    const handleVisibilityChange = () => {
      if (isPausedRef.current) return
      if (document.hidden) {
        queueSignal({
          signal_type: "TAB_SWITCH",
          signal_value: "tab_hidden",
          confidence: 1.0,
          source: "browser_focus_detector",
        })
      } else {
        queueSignal({
          signal_type: "WINDOW_FOCUS",
          signal_value: "tab_visible",
          confidence: 1.0,
          source: "browser_focus_detector",
        })
      }
    }

    const handleBlur = () => {
      if (isPausedRef.current || isAcquiringMediaRef.current) return
      if (typeof document !== "undefined" && document.hidden) return
      queueSignal({
        signal_type: "WINDOW_BLUR",
        signal_value: "window_blurred",
        confidence: 1.0,
        source: "browser_focus_detector",
      })
    }

    const handleFocus = () => {
      if (isPausedRef.current || isAcquiringMediaRef.current) return
      queueSignal({
        signal_type: "WINDOW_FOCUS",
        signal_value: "window_focused",
        confidence: 1.0,
        source: "browser_focus_detector",
      })
    }

    const handleOnline = () => {
      void flushSignals()
    }

    const handlePageHide = () => {
      releaseMediaAndCv()
      closeWebSocket()
    }

    document.addEventListener("visibilitychange", handleVisibilityChange)
    window.addEventListener("blur", handleBlur)
    window.addEventListener("focus", handleFocus)
    window.addEventListener("online", handleOnline)
    window.addEventListener("pagehide", handlePageHide)

    flushTimerRef.current = setInterval(flushSignals, throttleIntervalMs)

    return () => {
      isSubscribed = false

      document.removeEventListener("visibilitychange", handleVisibilityChange)
      window.removeEventListener("blur", handleBlur)
      window.removeEventListener("focus", handleFocus)
      window.removeEventListener("online", handleOnline)
      window.removeEventListener("pagehide", handlePageHide)

      if (flushTimerRef.current) {
        clearInterval(flushTimerRef.current)
        flushTimerRef.current = null
      }

      releaseMediaAndCv()
      closeWebSocket()
      setCameraState("camera_stream_stopped")
      setMediaPipeStatus("stopped")

      const endingSessionId = sessionIdRef.current
      if (endingSessionId) {
        setSessionStatus("STOPPED")
        client.instance
          .post(`/api/v1/monitoring/sessions/${endingSessionId}/signals`, {
            signals: [
              {
                signal_type: "CAMERA_STATE_CHANGED",
                signal_value: "camera_stream_stopped",
                confidence: 1.0,
                source: "client_camera_sensor",
                client_event_id: generateClientEventId(),
              },
            ],
          })
          .catch(() => {})
        client.instance
          .post(`/api/v1/monitoring/sessions/${endingSessionId}/stop`, {
            reason: classroomSessionId
              ? "classroom_unmounted"
              : "attempt_unmounted",
          })
          .catch(() => {})
      }
    }
  }, [
    attemptId,
    classroomSessionId,
    enabled,
    userConsent,
    usesExternalCamera,
    throttleIntervalMs,
    queueSignal,
    flushSignals,
    acquireCameraStream,
    startLocalCvPipeline,
    releaseMediaAndCv,
    closeWebSocket,
    closeAllProctorPeers,
    closeProctorPeer,
    startProctorWebRTCOffer,
    sendLiveFrameSnapshot,
    cameraRetryNonce,
  ])

  // Synchronize classroom external camera toggle (ON <-> OFF) without ending
  // or duplicating MonitoringSession and without leaking stale CV frames.
  useEffect(() => {
    if (!usesExternalCamera) return
    const prevEnabled = prevExternalCameraEnabledRef.current
    prevExternalCameraEnabledRef.current = externalCameraEnabled

    if (!sessionId || isPausedRef.current) {
      if (!externalCameraEnabled) {
        stopCvOnly(true)
        setCameraState("camera_disabled")
        setMediaPipeStatus("paused")
      }
      return
    }

    if (!externalCameraEnabled) {
      stopCvOnly(true)
      setCameraState("camera_disabled")
      setMediaPipeStatus("paused")
      setErrorMessage(null)
      if (prevEnabled === true) {
        queueSignal({
          signal_type: "CAMERA_DISABLED",
          signal_value: "camera_disabled",
          confidence: 1.0,
          source: "client_camera_sensor",
        })
        void flushSignals()
      }
      return
    }

    const liveTrack = externalMediaStream
      ?.getVideoTracks()
      .find((t) => t.readyState === "live" && t.enabled)

    if (!externalMediaStream || !liveTrack) {
      return
    }

    const handleUnexpectedEnded = () => {
      if (!externalCameraEnabledRef.current) return
      stopCvOnly(true)
      setCameraState("camera_stream_interrupted")
      setMediaPipeStatus("fallback_unavailable")
      setErrorMessage("Kết nối luồng camera bị gián đoạn trong buổi học.")
      queueSignal({
        signal_type: "CAMERA_STREAM_INTERRUPTED",
        signal_value: "camera_stream_interrupted",
        confidence: 1.0,
        source: "client_camera_sensor",
      })
      void flushSignals()
    }
    liveTrack.addEventListener("ended", handleUnexpectedEnded)

    const shouldRestartCv =
      prevEnabled === false || !monitorRef.current || !isStreaming
    if (shouldRestartCv && videoRef.current) {
      stopCvOnly(false)
      setCameraState("camera_stream_started")
      setIsStreaming(true)
      setErrorMessage(null)
      try {
        videoRef.current.srcObject = externalMediaStream
        void videoRef.current.play().catch(() => {})
      } catch {
        // Ignore detached playback error
      }
      if (prevEnabled === false) {
        queueSignal({
          signal_type: "CAMERA_STATE_CHANGED",
          signal_value: "camera_stream_started",
          confidence: 1.0,
          source: "client_camera_sensor",
        })
        void flushSignals()
      }
      const nextEpoch = ++cvEpochRef.current
      void startLocalCvPipeline(
        videoRef.current,
        configRef.current,
        () =>
          Boolean(sessionIdRef.current) &&
          !isPausedRef.current &&
          cvEpochRef.current === nextEpoch &&
          Boolean(externalCameraEnabledRef.current),
      )
      for (const watcherId of Array.from(activeWatcherIdsRef.current)) {
        void startProctorWebRTCOffer(watcherId, undefined, {
          expectedSessionId: sessionId,
        })
      }
    }

    return () => {
      liveTrack.removeEventListener("ended", handleUnexpectedEnded)
    }
  }, [
    usesExternalCamera,
    externalCameraEnabled,
    externalMediaStream,
    sessionId,
    isStreaming,
    stopCvOnly,
    queueSignal,
    flushSignals,
    startLocalCvPipeline,
    startProctorWebRTCOffer,
  ])

  const pauseMonitoring = useCallback(async () => {
    if (!sessionIdRef.current || isPausedRef.current) return
    stopCvOnly(true)
    queueSignal({
      signal_type: "CAMERA_DISABLED",
      signal_value: "camera_disabled",
      confidence: 1.0,
      source: "client_camera_sensor",
    })
    await flushSignals()
    releaseMediaAndCv()
    setIsPaused(true)
    setSessionStatus("PAUSED")
    setMediaPipeStatus("paused")
    setCameraState("camera_disabled")
    try {
      await client.instance.post(
        `/api/v1/monitoring/sessions/${sessionIdRef.current}/pause`,
        { reason: "student_manual_pause" },
      )
    } catch (err) {
      console.warn("monitoring_pause_request_failed", err)
    }
  }, [flushSignals, queueSignal, releaseMediaAndCv, stopCvOnly])

  const resumeMonitoring = useCallback(async () => {
    if (!sessionIdRef.current || !isPausedRef.current) return
    const { stream: mediaStream, state: resolvedCameraState } =
      await acquireCameraStream()
    setCameraState(resolvedCameraState)
    if (mediaStream) {
      streamRef.current = mediaStream
      setIsStreaming(true)
      if (videoRef.current) {
        try {
          videoRef.current.srcObject = mediaStream
          await videoRef.current.play().catch(() => {})
        } catch {
          // Video attachment fallback
        }
        await startLocalCvPipeline(videoRef.current, configRef.current, () =>
          Boolean(sessionIdRef.current),
        )
      }
    }
    setIsPaused(false)
    setSessionStatus("ACTIVE")
    try {
      await client.instance.post(
        `/api/v1/monitoring/sessions/${sessionIdRef.current}/resume`,
        { camera_state: resolvedCameraState },
      )
    } catch (err) {
      console.warn("monitoring_resume_request_failed", err)
    }
  }, [acquireCameraStream, startLocalCvPipeline])

  const stopMonitoring = useCallback(
    async (options?: { skipRemoteRequests?: boolean }) => {
      if (flushTimerRef.current) {
        clearInterval(flushTimerRef.current)
        flushTimerRef.current = null
      }

      const skipRemote = Boolean(options?.skipRemoteRequests)
      if (!skipRemote) {
        await flushSignals()
      } else {
        signalBufferRef.current = []
        setOfflineQueueSize(0)
      }
      releaseMediaAndCv()
      closeWebSocket()

      setIsPaused(false)
      setSessionStatus("STOPPED")
      setMediaPipeStatus("stopped")
      setCameraState("camera_stream_stopped")

      const stoppingId = sessionIdRef.current
      if (stoppingId) {
        sessionIdRef.current = null
        if (!skipRemote) {
          try {
            await client.instance.post(
              `/api/v1/monitoring/sessions/${stoppingId}/signals`,
              {
                signals: [
                  {
                    signal_type: "CAMERA_STATE_CHANGED",
                    signal_value: "camera_stream_stopped",
                    confidence: 1.0,
                    source: "client_camera_sensor",
                    client_event_id: generateClientEventId(),
                  },
                ],
              },
            )
            await client.instance.post(
              `/api/v1/monitoring/sessions/${stoppingId}/stop`,
              {
                reason: "student_manual_stop",
              },
            )
          } catch (err) {
            console.warn("monitoring_stop_request_failed", err)
          }
        }
      }
    },
    [flushSignals, releaseMediaAndCv, closeWebSocket],
  )

  return {
    sessionId,
    sessionStatus,
    wsStatus,
    cameraState,
    isStreaming,
    isPaused,
    mediaPipeStatus,
    modelInitError,
    faceCount,
    headDirection,
    gazeDirection,
    gazeOffScreen,
    facialExpression,
    mouthMoving,
    isTeacherWatching,
    lastProctorMessage,
    confidence,
    currentFps,
    capabilities,
    offlineQueueSize,
    signalsCount,
    lastAnomaly,
    errorMessage,
    configError,
    configDegraded,
    imageQualityState,
    lensOcclusionState,
    videoRef,
    isAcquiringMediaRef,
    queueSignal,
    pauseMonitoring,
    resumeMonitoring,
    stopMonitoring,
    retryCamera,
  }
}
