import { useCallback, useEffect, useRef, useState } from "react"
import { client } from "@/client/client.gen"

export type CameraMonitoringState =
  | "camera_available"
  | "camera_unavailable"
  | "camera_permission_denied"
  | "camera_disabled"
  | "camera_stream_started"
  | "camera_stream_stopped"
  | "camera_error"

export interface ObservationSignalPayload {
  signal_type: string
  signal_value?: string
  confidence?: number
  timestamp?: string
  source?: string
  signal_metadata?: Record<string, unknown>
}

interface UseCameraMonitoringOptions {
  attemptId: string | undefined
  enabled?: boolean
  throttleIntervalMs?: number
}

export function useCameraMonitoring({
  attemptId,
  enabled = true,
  throttleIntervalMs = 2000,
}: UseCameraMonitoringOptions) {
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [cameraState, setCameraState] =
    useState<CameraMonitoringState>("camera_available")
  const [isStreaming, setIsStreaming] = useState<boolean>(false)
  const [signalsCount, setSignalsCount] = useState<number>(0)
  const [lastAnomaly, setLastAnomaly] = useState<string | null>(null)
  const [errorMessage, setErrorMessage] = useState<string | null>(null)

  const videoRef = useRef<HTMLVideoElement | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const sessionIdRef = useRef<string | null>(null)
  const signalBufferRef = useRef<ObservationSignalPayload[]>([])
  const flushTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // Keep sessionIdRef in sync with state for callbacks and cleanup
  useEffect(() => {
    sessionIdRef.current = sessionId
  }, [sessionId])

  const queueSignal = useCallback((signal: ObservationSignalPayload) => {
    signalBufferRef.current.push({
      ...signal,
      confidence: signal.confidence ?? 1.0,
      timestamp: signal.timestamp || new Date().toISOString(),
      source: signal.source || "client_dom_detector",
    })
  }, [])

  // 1. Flush buffered signals to backend
  const flushSignals = useCallback(async () => {
    const currentSessionId = sessionIdRef.current
    if (!currentSessionId) return

    const pendingSignals = [...signalBufferRef.current]
    signalBufferRef.current = []

    // Observational signals are event-driven (e.g. camera state changes, tab switches, window blur).
    // Note: No optical face inference is synthesized from camera stream activity.
    if (pendingSignals.length === 0) return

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
      // Graceful degradation: never crash learning flow on monitoring network glitch
      console.warn("monitoring_signal_flush_failed", err)
    }
  }, [])

  // 2. Initialize camera and monitoring session
  useEffect(() => {
    if (!enabled || !attemptId) return

    let isSubscribed = true

    async function initMonitoring() {
      let resolvedCameraState: CameraMonitoringState = "camera_available"
      let mediaStream: MediaStream | null = null

      try {
        if (!navigator.mediaDevices?.getUserMedia) {
          resolvedCameraState = "camera_unavailable"
        } else {
          mediaStream = await navigator.mediaDevices.getUserMedia({
            video: {
              width: { ideal: 320 },
              height: { ideal: 240 },
              facingMode: "user",
            },
            audio: false,
          })
          resolvedCameraState = "camera_stream_started"
        }
      } catch (err: unknown) {
        const error = err as { name?: string; message?: string }
        if (
          error.name === "NotAllowedError" ||
          error.name === "PermissionDeniedError"
        ) {
          resolvedCameraState = "camera_permission_denied"
          setErrorMessage(
            "Quyền truy cập camera bị từ chối. Chức năng quan sát đang tắt.",
          )
        } else if (
          error.name === "NotFoundError" ||
          error.name === "DevicesNotFoundError"
        ) {
          resolvedCameraState = "camera_unavailable"
          setErrorMessage("Không phát hiện phần cứng camera trên thiết bị này.")
        } else {
          resolvedCameraState = "camera_error"
          setErrorMessage(
            error.message || "Không thể khởi tạo cảm biến camera.",
          )
        }
      }

      if (!isSubscribed) {
        if (mediaStream) {
          mediaStream.getTracks().forEach((track) => {
            track.stop()
          })
        }
        return
      }

      setCameraState(resolvedCameraState)
      if (mediaStream) {
        streamRef.current = mediaStream
        setIsStreaming(true)
        if (videoRef.current) {
          videoRef.current.srcObject = mediaStream
          videoRef.current.play().catch(() => {})
        }
      }

      // Start backend monitoring session
      try {
        const sessionRes = await client.instance.post(
          "/api/v1/monitoring/sessions",
          {
            attempt_id: attemptId,
            camera_state: resolvedCameraState,
            client_metadata: {
              userAgent: navigator.userAgent,
              language: navigator.language,
              screen: `${window.screen.width}x${window.screen.height}`,
            },
          },
        )

        if (isSubscribed && sessionRes.data?.id) {
          setSessionId(sessionRes.data.id)
          sessionIdRef.current = sessionRes.data.id

          // Queue explicit initial camera state observation signal
          queueSignal({
            signal_type: "CAMERA_STATE_CHANGED",
            signal_value: resolvedCameraState,
            confidence: 1.0,
            source: "client_camera_sensor",
          })
        }
      } catch (err: unknown) {
        // Graceful degradation: log session init failure, allow assessment to proceed
        console.warn("monitoring_session_init_failed", err)
      }
    }

    initMonitoring()

    // 3. Register visibility & window focus detection listeners
    const handleVisibilityChange = () => {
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
      queueSignal({
        signal_type: "WINDOW_BLUR",
        signal_value: "window_blurred",
        confidence: 1.0,
        source: "browser_focus_detector",
      })
    }

    const handleFocus = () => {
      queueSignal({
        signal_type: "WINDOW_FOCUS",
        signal_value: "window_focused",
        confidence: 1.0,
        source: "browser_focus_detector",
      })
    }

    document.addEventListener("visibilitychange", handleVisibilityChange)
    window.addEventListener("blur", handleBlur)
    window.addEventListener("focus", handleFocus)

    // 4. Setup periodic telemetry flush
    flushTimerRef.current = setInterval(flushSignals, throttleIntervalMs)

    // 5. Cleanup on unmount or disable
    return () => {
      isSubscribed = false

      document.removeEventListener("visibilitychange", handleVisibilityChange)
      window.removeEventListener("blur", handleBlur)
      window.removeEventListener("focus", handleFocus)

      if (flushTimerRef.current) {
        clearInterval(flushTimerRef.current)
        flushTimerRef.current = null
      }

      if (streamRef.current) {
        streamRef.current.getTracks().forEach((track) => {
          track.stop()
        })
        streamRef.current = null
      }

      if (videoRef.current) {
        videoRef.current.srcObject = null
      }

      setIsStreaming(false)
      setCameraState("camera_stream_stopped")

      // Terminate backend session cleanly and emit camera stream stop
      const endingSessionId = sessionIdRef.current
      if (endingSessionId) {
        client.instance
          .post(`/api/v1/monitoring/sessions/${endingSessionId}/signals`, {
            signals: [
              {
                signal_type: "CAMERA_STATE_CHANGED",
                signal_value: "camera_stream_stopped",
                confidence: 1.0,
                source: "client_camera_sensor",
              },
            ],
          })
          .catch(() => {})
        client.instance
          .post(`/api/v1/monitoring/sessions/${endingSessionId}/stop`, {
            reason: "attempt_unmounted",
          })
          .catch(() => {})
      }
    }
  }, [attemptId, enabled, throttleIntervalMs, queueSignal, flushSignals])

  const stopMonitoring = useCallback(async () => {
    if (flushTimerRef.current) {
      clearInterval(flushTimerRef.current)
      flushTimerRef.current = null
    }

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => {
        track.stop()
      })
      streamRef.current = null
    }

    if (videoRef.current) {
      videoRef.current.srcObject = null
    }

    setIsStreaming(false)
    setCameraState("camera_stream_stopped")

    if (sessionIdRef.current) {
      try {
        await client.instance.post(
          `/api/v1/monitoring/sessions/${sessionIdRef.current}/signals`,
          {
            signals: [
              {
                signal_type: "CAMERA_STATE_CHANGED",
                signal_value: "camera_stream_stopped",
                confidence: 1.0,
                source: "client_camera_sensor",
              },
            ],
          },
        )
        await client.instance.post(
          `/api/v1/monitoring/sessions/${sessionIdRef.current}/stop`,
          {
            reason: "student_manual_stop",
          },
        )
      } catch (err) {
        console.warn("monitoring_stop_request_failed", err)
      }
    }
  }, [])

  return {
    sessionId,
    cameraState,
    isStreaming,
    signalsCount,
    lastAnomaly,
    errorMessage,
    videoRef,
    queueSignal,
    stopMonitoring,
  }
}
