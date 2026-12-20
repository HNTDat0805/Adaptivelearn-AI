import {
  AlertCircle,
  Camera,
  CameraOff,
  ChevronDown,
  Eye,
  Pause,
  Play,
  RefreshCw,
  ShieldCheck,
  Smile,
  Square,
  WifiOff,
} from "lucide-react"
import type React from "react"
import { useState } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import type {
  CameraMonitoringState,
  MediaPipeRuntimeStatus,
  MonitoringLifecycleStatus,
  MonitoringTransportMode,
} from "@/hooks/useCameraMonitoring"
import type {
  HeadDirection,
  ImageQualityStateAxis,
  LensOcclusionStateAxis,
} from "@/lib/monitoring/mediapipeEngine"

interface CameraMonitoringBadgeProps {
  cameraState: CameraMonitoringState
  isStreaming: boolean
  videoRef: React.RefObject<HTMLVideoElement | null>
  signalsCount: number
  lastAnomaly?: string | null
  errorMessage?: string | null
  configError?: string | null
  imageQualityState?: ImageQualityStateAxis
  lensOcclusionState?: LensOcclusionStateAxis
  sessionStatus?: MonitoringLifecycleStatus
  isPaused?: boolean
  mediaPipeStatus?: MediaPipeRuntimeStatus
  modelInitError?: string | null
  faceCount?: number
  headDirection?: HeadDirection
  confidence?: number
  currentFps?: number
  offlineQueueSize?: number
  wsStatus?: "disconnected" | "connecting" | "connected" | "error"
  transportMode?: MonitoringTransportMode
  userConsent?: boolean
  mandatoryCamera?: boolean
  gazeDirection?: string | null
  gazeOffScreen?: boolean
  facialExpression?: string
  mouthMoving?: boolean
  isTeacherWatching?: boolean
  onConsentChange?: (accepted: boolean) => void
  onPause?: () => void
  onResume?: () => void
  onStop?: () => void
  onRetryCamera?: () => void
}

const HEAD_DIRECTION_LABELS: Record<HeadDirection, string> = {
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

/**
 * Calm assessment-mode monitoring strip (progressive disclosure):
 * keeps primary exam questions dominant, while allowing the learner to inspect
 * camera preview, local MediaPipe status, and pause/stop controls on demand.
 */
export function CameraMonitoringBadge({
  cameraState,
  isStreaming,
  videoRef,
  signalsCount,
  lastAnomaly,
  errorMessage,
  configError,
  imageQualityState,
  lensOcclusionState,
  sessionStatus = "ACTIVE",
  isPaused = false,
  mediaPipeStatus = "idle",
  modelInitError,
  faceCount = 0,
  headDirection = "forward",
  confidence = 0,
  currentFps: _currentFps = 2,
  offlineQueueSize = 0,
  wsStatus,
  transportMode,
  userConsent = true,
  mandatoryCamera = false,
  gazeDirection = null,
  gazeOffScreen = false,
  facialExpression = "neutral_focused",
  mouthMoving = false,
  isTeacherWatching = false,
  onConsentChange,
  onPause,
  onResume,
  onStop,
  onRetryCamera,
}: CameraMonitoringBadgeProps) {
  const [expanded, setExpanded] = useState(false)

  const getStatusBadge = () => {
    if (!userConsent || sessionStatus === "STOPPED") {
      return (
        <Badge
          variant="outline"
          className="gap-1.5 text-xs border-transparent bg-surface-secondary text-muted-foreground"
        >
          <CameraOff className="size-3.5" aria-hidden="true" />
          Đã dừng giám sát
        </Badge>
      )
    }
    if (isPaused || sessionStatus === "PAUSED") {
      return (
        <Badge
          variant="outline"
          className="gap-1.5 text-xs border-transparent bg-warning-soft text-warning"
        >
          <Pause className="size-3.5" aria-hidden="true" />
          Đang tạm dừng
        </Badge>
      )
    }
    switch (cameraState) {
      case "camera_stream_started":
        return (
          <Badge
            variant="outline"
            className="gap-1.5 text-xs border-transparent bg-success-soft text-success"
          >
            <span className="size-1.5 rounded-full bg-success" />
            Camera đang bật · {signalsCount} tín hiệu
          </Badge>
        )
      case "camera_permission_denied":
        return (
          <Badge
            variant="outline"
            className="gap-1.5 text-xs border-transparent bg-danger-soft text-danger"
          >
            <CameraOff className="size-3.5" aria-hidden="true" />
            Từ chối quyền camera
          </Badge>
        )
      case "camera_unavailable":
        return (
          <Badge
            variant="outline"
            className="gap-1.5 text-xs border-transparent bg-surface-secondary text-muted-foreground"
          >
            <CameraOff className="size-3.5" aria-hidden="true" />
            Camera không khả dụng
          </Badge>
        )
      case "camera_error":
        return (
          <Badge
            variant="outline"
            className="gap-1.5 text-xs border-transparent bg-danger-soft text-danger"
          >
            <AlertCircle className="size-3.5" aria-hidden="true" />
            Không mở được camera
          </Badge>
        )
      default:
        return (
          <Badge variant="outline" className="gap-1.5 text-xs">
            <Camera className="size-3.5" aria-hidden="true" />
            Đang khởi tạo...
          </Badge>
        )
    }
  }

  const getMediaPipeStatusLabel = () => {
    switch (mediaPipeStatus) {
      case "active":
        return "Camera hoạt động ổn định"
      case "initializing":
        return "Đang chuẩn bị camera..."
      case "fallback_unavailable":
        return "Chế độ cơ bản"
      case "paused":
        return "Đang tạm dừng"
      case "stopped":
        return "Đã dừng"
      default:
        return "Chờ kích hoạt"
    }
  }

  return (
    <div
      data-testid="camera-monitoring-badge"
      className="rounded-xl border border-border bg-surface px-4 py-3 space-y-3"
    >
      {/* Always-mounted video element kept discreetly inside expanded view or off-canvas */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 min-w-0">
          <ShieldCheck
            className="size-4 text-primary shrink-0"
            aria-hidden="true"
          />
          <span className="text-xs font-medium text-foreground">
            Quan sát bài thi
          </span>
          {getStatusBadge()}
          {imageQualityState === "LOW_VISIBILITY" && (
            <Badge
              variant="outline"
              className="text-[11px] border-transparent bg-warning-soft text-warning"
            >
              Ánh sáng yếu / tương phản thấp
            </Badge>
          )}
          {imageQualityState === "CAMERA_IMAGE_UNUSABLE" && (
            <Badge
              variant="outline"
              className="text-[11px] border-transparent bg-danger-soft text-danger"
            >
              {lensOcclusionState === "SUSPECTED_LENS_OCCLUSION"
                ? "Nghi ngờ che ống kính (heuristic)"
                : "Hình ảnh camera chưa dùng được"}
            </Badge>
          )}
          {offlineQueueSize > 0 && (
            <Badge
              variant="outline"
              className="text-[11px] gap-1 border-transparent bg-warning-soft text-warning"
            >
              <WifiOff className="size-3" aria-hidden="true" />
              Chờ đồng bộ: {offlineQueueSize}
            </Badge>
          )}
          {userConsent && sessionStatus === "ACTIVE" && transportMode && (
            <>
              {transportMode === "offline" && (
                <Badge
                  data-testid="monitoring-transport-badge"
                  variant="outline"
                  className="text-[11px] gap-1 border-transparent bg-warning-soft text-warning"
                >
                  <WifiOff className="size-3" aria-hidden="true" />
                  Ngoại tuyến · lưu tạm cục bộ
                </Badge>
              )}
              {transportMode !== "offline" && wsStatus === "connecting" && (
                <Badge
                  data-testid="monitoring-transport-badge"
                  variant="outline"
                  className="text-[11px] gap-1 border-transparent bg-surface-secondary text-muted-foreground"
                >
                  Đang kết nối realtime...
                </Badge>
              )}
              {transportMode === "delayed_rest" &&
                wsStatus !== "connecting" && (
                  <Badge
                    data-testid="monitoring-transport-badge"
                    variant="outline"
                    className="text-[11px] gap-1 border-transparent bg-warning-soft text-warning"
                  >
                    <WifiOff className="size-3" aria-hidden="true" />
                    Đồng bộ trễ (REST)
                  </Badge>
                )}
            </>
          )}
          {isTeacherWatching && (
            <Badge
              data-testid="teacher-watching-badge"
              variant="outline"
              className="text-[11px] gap-1 border-primary/40 bg-primary/10 text-primary"
            >
              <Eye className="size-3" aria-hidden="true" />
              Giảng viên đang kiểm tra trực tiếp
            </Badge>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {mandatoryCamera &&
            cameraState !== "camera_stream_started" &&
            onRetryCamera && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 text-xs gap-1"
                onClick={onRetryCamera}
              >
                <RefreshCw className="size-3" aria-hidden="true" />
                Mở lại camera
              </Button>
            )}
          {onConsentChange && !userConsent && !mandatoryCamera && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="h-7 text-xs gap-1"
              onClick={() => onConsentChange(true)}
            >
              <Camera className="size-3" aria-hidden="true" />
              Bật camera
            </Button>
          )}
          {!mandatoryCamera && userConsent && sessionStatus !== "STOPPED" && (
            <>
              {!isPaused && onPause && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="h-7 px-2 text-xs gap-1"
                  onClick={onPause}
                >
                  <Pause className="size-3" aria-hidden="true" />
                  Tạm dừng
                </Button>
              )}
              {isPaused && onResume && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="h-7 px-2 text-xs gap-1"
                  onClick={onResume}
                >
                  <Play className="size-3" aria-hidden="true" />
                  Tiếp tục
                </Button>
              )}
              {onStop && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  className="h-7 px-2 text-xs gap-1 text-danger hover:text-danger"
                  onClick={onStop}
                >
                  <Square className="size-3" aria-hidden="true" />
                  Dừng
                </Button>
              )}
            </>
          )}
          <Button
            type="button"
            size="sm"
            variant="ghost"
            className="h-7 px-2 text-xs gap-1 text-muted-foreground"
            aria-expanded={expanded}
            onClick={() => setExpanded((prev) => !prev)}
          >
            <span>Chi tiết</span>
            <ChevronDown
              className={`size-3.5 transition-transform ${
                expanded ? "rotate-180" : ""
              }`}
              aria-hidden="true"
            />
          </Button>
        </div>
      </div>

      {(errorMessage || modelInitError || configError) && (
        <div className="text-xs text-danger space-y-0.5">
          {configError && <p>Cấu hình: {configError}</p>}
          {errorMessage && !configError && <p>Camera: {errorMessage}</p>}
          {modelInitError && <p>CV cục bộ: {modelInitError}</p>}
        </div>
      )}

      {/* Keep video ref mounted cleanly while collapsing details visually */}
      <div
        className={
          expanded
            ? "grid grid-cols-1 sm:grid-cols-[88px_1fr] gap-3 pt-2 border-t border-border/70 items-center"
            : "sr-only"
        }
      >
        <div className="relative size-22 rounded-lg overflow-hidden bg-surface-muted border border-border flex items-center justify-center shrink-0">
          <video
            ref={videoRef}
            playsInline
            muted
            autoPlay
            className={`w-full h-full object-cover ${!isStreaming ? "hidden" : ""}`}
          />
          {!isStreaming && (
            <CameraOff className="size-5 text-subtle" aria-hidden="true" />
          )}
        </div>

        <div className="space-y-1.5 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[11px] text-muted-foreground">
              {getMediaPipeStatusLabel()}
            </span>
            {mediaPipeStatus === "active" && (
              <>
                <span className="text-border">•</span>
                <span className="text-foreground">Khuôn mặt: {faceCount}</span>
                {faceCount === 1 && (
                  <>
                    <span className="text-border">•</span>
                    <span className="text-muted-foreground">
                      {HEAD_DIRECTION_LABELS[headDirection]} (
                      {Math.round(confidence * 100)}%)
                    </span>
                    <span className="text-border">•</span>
                    <span
                      className={`inline-flex items-center gap-1 ${
                        gazeOffScreen
                          ? "text-warning font-medium"
                          : "text-muted-foreground"
                      }`}
                    >
                      <Eye className="size-3" aria-hidden="true" />
                      Ánh mắt:{" "}
                      {gazeOffScreen
                        ? `Lệch (${gazeDirection || "ngoài màn hình"})`
                        : "Hướng màn hình"}
                    </span>
                    <span className="text-border">•</span>
                    <span
                      className={`inline-flex items-center gap-1 ${
                        mouthMoving || facialExpression !== "neutral_focused"
                          ? "text-warning font-medium"
                          : "text-muted-foreground"
                      }`}
                    >
                      <Smile className="size-3" aria-hidden="true" />
                      {EXPRESSION_LABELS[facialExpression] || facialExpression}
                    </span>
                  </>
                )}
              </>
            )}
          </div>
          <p className="text-[11px] text-muted-foreground leading-relaxed">
            Hình ảnh chỉ được xử lý ngay trên thiết bị của bạn để ghi nhận tín
            hiệu quan sát; hệ thống không lưu video và không tự động kết luận vi
            phạm.
          </p>
          {lastAnomaly && (
            <p className="text-[11px] text-warning font-medium">
              Tín hiệu gần nhất: {lastAnomaly}
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
