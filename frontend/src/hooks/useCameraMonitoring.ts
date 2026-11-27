import { useCallback, useEffect, useRef, useState } from "react"
import { client } from "@/client/client.gen"
import { MonitoringService } from "@/client/monitoringService"
import {
  getDefaultMediaPipeConfig,
  type MediaPipeMonitoringConfig,
  mergeServerMonitoringConfig,
} from "@/lib/monitoring/config"
import {
  type ClientCapabilityReport,
  detectClientCapabilities,
  generateClientEventId,
  type HeadDirection,
  MediaPipeFaceMonitor,
} from "@/lib/monitoring/mediapipeEngine"

export type CameraMonitoringState =
  | "camera_available"
  | "camera_unavailable"
  | "camera_permission_denied"
  | "camera_disabled"
  | "camera_stream_started"
  | "camera_stream_stopped"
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
}

const MAX_OFFLINE_BUFFER_SIZE = 500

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
  throttleIntervalMs = 2000,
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
  const [mediaPipeStatus, setMediaPipeStatus] =
    useState<MediaPipeRuntimeStatus>("idle")
  const [modelInitError, setModelInitError] = useState<string | null>(null)
  const [faceCount, setFaceCount] = useState<number>(0)
  const [headDirection, setHeadDirection] = useState<HeadDirection>("forward")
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
  const isPausedRef = useRef<boolean>(false)

  useEffect(() => {
    sessionIdRef.current = sessionId
  }, [sessionId])

  useEffect(() => {
    isPausedRef.current = isPaused
  }, [isPaused])

  const releaseMediaAndCv = useCallback(() => {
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

  const closeWebSocket = useCallback(() => {
    if (wsRef.current) {
      try {
        wsRef.current.close()
      } catch {
        // Ignore socket teardown errors
      }
      wsRef.current = null
    }
    setWsStatus("disconnected")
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

      const effectiveCfg: MediaPipeMonitoringConfig =
        capReport.performanceTier === "constrained"
          ? { ...cfg, processingFps: capReport.recommendedFps }
          : cfg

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
          },
          (snapshot, fps) => {
            if (!isStillActive()) return
            setFaceCount(snapshot.faceCount)
            setHeadDirection(snapshot.headDirection)
            setConfidence(snapshot.confidence)
            setCurrentFps(fps)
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
    [queueSignal, queueSignals],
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
      const mediaStream = await navigator.mediaDevices.getUserMedia({
        video: {
          width: { ideal: 320 },
          height: { ideal: 240 },
          facingMode: "user",
        },
        audio: false,
      })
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
          setCameraState("camera_unavailable")
          setMediaPipeStatus("fallback_unavailable")
          setIsStreaming(false)
          setErrorMessage("Kết nối camera đã bị ngắt trong quá trình học.")
          queueSignal({
            signal_type: "CAMERA_UNAVAILABLE",
            signal_value: "camera_disconnected",
            confidence: 1.0,
            source: "client_camera_sensor",
          })
        }
        videoTrack.onmute = () => {
          queueSignal({
            signal_type: "CAMERA_UNAVAILABLE",
            signal_value: "camera_track_muted",
            confidence: 0.9,
            source: "client_camera_sensor",
          })
        }
      }
      return { stream: mediaStream, state: "camera_stream_started" }
    } catch (err: unknown) {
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

    async function initMonitoring() {
      // Fetch central monitoring thresholds without blocking on transient error
      try {
        const serverCfg = await MonitoringService.getConfig()
        configRef.current = mergeServerMonitoringConfig(
          getDefaultMediaPipeConfig(),
          serverCfg,
        )
        setCurrentFps(configRef.current.processingFps)
      } catch {
        configRef.current = getDefaultMediaPipeConfig()
      }

      const preCapabilities = detectClientCapabilities(configRef.current)
      setCapabilities(preCapabilities)
      setCurrentFps(
        preCapabilities.recommendedFps > 0
          ? preCapabilities.recommendedFps
          : configRef.current.processingFps,
      )

      const { stream: mediaStream, state: resolvedCameraState } =
        await acquireCameraStream()

      if (!isSubscribed) {
        if (mediaStream) {
          for (const track of mediaStream.getTracks()) {
            track.stop()
          }
        }
        return
      }

      setCameraState(resolvedCameraState)
      if (mediaStream) {
        streamRef.current = mediaStream
        setIsStreaming(true)
        if (videoRef.current) {
          try {
            videoRef.current.srcObject = mediaStream
            await videoRef.current.play()
          } catch {
            // Autoplay or video attachment fallback
          }
        }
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
          if (token && typeof WebSocket !== "undefined") {
            try {
              setWsStatus("connecting")
              const ws = new WebSocket(
                buildMonitoringWsUrl(newSessionId, token),
              )
              wsRef.current = ws
              ws.onopen = () => {
                setWsStatus("connected")
              }
              ws.onclose = () => {
                setWsStatus("disconnected")
                wsRef.current = null
              }
              ws.onerror = () => {
                // Silent fallback to REST batch transport
                setWsStatus("error")
                wsRef.current = null
              }
            } catch {
              setWsStatus("error")
              wsRef.current = null
            }
          }

          queueSignal({
            signal_type:
              resolvedCameraState === "camera_unavailable" ||
              resolvedCameraState === "camera_permission_denied" ||
              resolvedCameraState === "camera_error"
                ? "CAMERA_UNAVAILABLE"
                : "CAMERA_STATE_CHANGED",
            signal_value: resolvedCameraState,
            confidence: 1.0,
            source: "client_camera_sensor",
          })

          if (mediaStream && videoRef.current) {
            void startLocalCvPipeline(
              videoRef.current,
              configRef.current,
              () => isSubscribed,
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
      if (isPausedRef.current) return
      queueSignal({
        signal_type: "WINDOW_BLUR",
        signal_value: "window_blurred",
        confidence: 1.0,
        source: "browser_focus_detector",
      })
    }

    const handleFocus = () => {
      if (isPausedRef.current) return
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
    throttleIntervalMs,
    queueSignal,
    flushSignals,
    acquireCameraStream,
    startLocalCvPipeline,
    releaseMediaAndCv,
    closeWebSocket,
  ])

  const pauseMonitoring = useCallback(async () => {
    if (!sessionIdRef.current || isPausedRef.current) return
    queueSignal({
      signal_type: "CAMERA_STATE_CHANGED",
      signal_value: "camera_disabled",
      confidence: 1.0,
      source: "client_camera_sensor",
    })
    await flushSignals()
    monitorRef.current?.pause()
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
  }, [flushSignals, queueSignal, releaseMediaAndCv])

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

  const stopMonitoring = useCallback(async () => {
    if (flushTimerRef.current) {
      clearInterval(flushTimerRef.current)
      flushTimerRef.current = null
    }

    await flushSignals()
    releaseMediaAndCv()
    closeWebSocket()

    setIsPaused(false)
    setSessionStatus("STOPPED")
    setMediaPipeStatus("stopped")
    setCameraState("camera_stream_stopped")

    const stoppingId = sessionIdRef.current
    if (stoppingId) {
      sessionIdRef.current = null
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
  }, [flushSignals, releaseMediaAndCv, closeWebSocket])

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
    confidence,
    currentFps,
    capabilities,
    offlineQueueSize,
    signalsCount,
    lastAnomaly,
    errorMessage,
    videoRef,
    queueSignal,
    pauseMonitoring,
    resumeMonitoring,
    stopMonitoring,
  }
}
