import {
  AlertCircle,
  Camera,
  CameraOff,
  Cpu,
  Eye,
  Pause,
  Play,
  ShieldCheck,
  Square,
  Users,
  WifiOff,
} from "lucide-react"
import type React from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import type {
  CameraMonitoringState,
  MediaPipeRuntimeStatus,
  MonitoringLifecycleStatus,
} from "@/hooks/useCameraMonitoring"
import type { HeadDirection } from "@/lib/monitoring/mediapipeEngine"

interface CameraMonitoringBadgeProps {
  cameraState: CameraMonitoringState
  isStreaming: boolean
  videoRef: React.RefObject<HTMLVideoElement | null>
  signalsCount: number
  lastAnomaly?: string | null
  errorMessage?: string | null
  sessionStatus?: MonitoringLifecycleStatus
  isPaused?: boolean
  mediaPipeStatus?: MediaPipeRuntimeStatus
  modelInitError?: string | null
  faceCount?: number
  headDirection?: HeadDirection
  confidence?: number
  currentFps?: number
  offlineQueueSize?: number
  userConsent?: boolean
  onConsentChange?: (accepted: boolean) => void
  onPause?: () => void
  onResume?: () => void
  onStop?: () => void
}

const HEAD_DIRECTION_LABELS: Record<HeadDirection, string> = {
  forward: "Nhìn thẳng",
  left: "Quay trái",
  right: "Quay phải",
  up: "Ngửa đầu",
  down: "Cúi đầu",
}

export function CameraMonitoringBadge({
  cameraState,
  isStreaming,
  videoRef,
  signalsCount,
  lastAnomaly,
  errorMessage,
  sessionStatus = "ACTIVE",
  isPaused = false,
  mediaPipeStatus = "idle",
  modelInitError,
  faceCount = 0,
  headDirection = "forward",
  confidence = 0,
  currentFps = 2,
  offlineQueueSize = 0,
  userConsent = true,
  onConsentChange,
  onPause,
  onResume,
  onStop,
}: CameraMonitoringBadgeProps) {
  const getStatusBadge = () => {
    if (!userConsent || sessionStatus === "STOPPED") {
      return (
        <Badge variant="secondary" className="gap-1.5 text-xs">
          <CameraOff className="size-3.5" aria-hidden="true" />
          Đã dừng giám sát
        </Badge>
      )
    }
    if (isPaused || sessionStatus === "PAUSED") {
      return (
        <Badge
          variant="outline"
          className="gap-1.5 text-xs border-warning/40 text-warning"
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
            className="bg-success/10 text-success border-success/30 gap-1.5 text-xs"
          >
            <span className="size-2 rounded-full bg-success animate-pulse" />
            Camera đang bật ({signalsCount} tín hiệu)
          </Badge>
        )
      case "camera_permission_denied":
        return (
          <Badge variant="destructive" className="gap-1.5 text-xs">
            <CameraOff className="size-3.5" aria-hidden="true" />
            Từ chối quyền Camera
          </Badge>
        )
      case "camera_unavailable":
        return (
          <Badge variant="secondary" className="gap-1.5 text-xs">
            <CameraOff className="size-3.5" aria-hidden="true" />
            Camera không khả dụng
          </Badge>
        )
      case "camera_error":
        return (
          <Badge variant="destructive" className="gap-1.5 text-xs">
            <AlertCircle className="size-3.5" aria-hidden="true" />
            Lỗi cảm biến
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
        return `MediaPipe cục bộ (${currentFps} FPS)`
      case "initializing":
        return "Đang tải mô hình MediaPipe..."
      case "fallback_unavailable":
        return "Chế độ cơ bản (Không có phân tích CV)"
      case "paused":
        return "CV tạm dừng"
      case "stopped":
        return "CV đã dừng"
      default:
        return "Chờ kích hoạt CV"
    }
  }

  return (
    <div
      data-testid="camera-monitoring-badge"
      className="rounded-xl border border-border bg-card p-4 space-y-3 shadow-none"
    >
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 flex-wrap">
          <ShieldCheck className="size-4 text-primary" aria-hidden="true" />
          <span className="text-xs font-semibold uppercase tracking-wider text-foreground">
            Giám sát Quan sát (MediaPipe + Telemetry)
          </span>
          <Badge variant="outline" className="text-[10px] font-mono gap-1">
            <Cpu className="size-3" aria-hidden="true" />
            {getMediaPipeStatusLabel()}
          </Badge>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {offlineQueueSize > 0 && (
            <Badge variant="outline" className="text-[10px] gap-1 text-warning">
              <WifiOff className="size-3" aria-hidden="true" />
              Chờ đồng bộ: {offlineQueueSize}
            </Badge>
          )}
          {getStatusBadge()}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-center">
        <div className="relative aspect-video sm:aspect-square sm:size-24 rounded-lg overflow-hidden bg-muted border border-border flex items-center justify-center">
          <video
            ref={videoRef}
            playsInline
            muted
            autoPlay
            className={`w-full h-full object-cover ${!isStreaming ? "hidden" : ""}`}
          />
          {!isStreaming && (
            <div className="flex flex-col items-center justify-center p-2 text-center text-muted-foreground">
              <CameraOff
                className="size-6 mb-1 opacity-50"
                aria-hidden="true"
              />
              <span className="text-[10px]">Không có hình</span>
            </div>
          )}
          {isStreaming && (
            <div className="absolute top-1 left-1 bg-brand-deep-teal/85 text-white text-[9px] px-1.5 py-0.5 rounded font-mono flex items-center gap-1">
              <Eye className="size-2.5 text-brand-mint" aria-hidden="true" />
              CỤC BỘ
            </div>
          )}
        </div>

        <div className="sm:col-span-3 space-y-2">
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            {mediaPipeStatus === "active" && (
              <>
                <Badge variant="secondary" className="text-[10px] gap-1">
                  <Users className="size-3" aria-hidden="true" />
                  Khuôn mặt: {faceCount}
                </Badge>
                {faceCount === 1 && (
                  <>
                    <Badge variant="outline" className="text-[10px]">
                      Hướng đầu: {HEAD_DIRECTION_LABELS[headDirection]}
                    </Badge>
                    <Badge variant="outline" className="text-[10px] font-mono">
                      Độ tin cậy: {Math.round(confidence * 100)}%
                    </Badge>
                  </>
                )}
              </>
            )}
          </div>

          <p className="text-[11px] leading-relaxed text-muted-foreground">
            Hình ảnh camera chỉ được MediaPipe xử lý cục bộ ngay trên trình
            duyệt của bạn để tạo tín hiệu quan sát ẩn danh (sự hiện diện khuôn
            mặt, hướng đầu ước lượng, chuyển cửa sổ). Không ghi hình, không nhận
            diện danh tính hay cảm xúc, và tuyệt đối không tự động kết luận gian
            lận.
          </p>

          {errorMessage && (
            <p className="text-[11px] text-destructive font-medium">
              Camera: {errorMessage}
            </p>
          )}
          {modelInitError && (
            <p className="text-[11px] text-warning font-medium">
              CV cục bộ: {modelInitError}
            </p>
          )}
          {lastAnomaly && (
            <div className="flex items-center gap-1.5 text-[11px] text-warning font-medium">
              <AlertCircle className="size-3" aria-hidden="true" />
              <span>Tín hiệu gần nhất: {lastAnomaly}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2 pt-1">
            {onConsentChange && !userConsent && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="h-7 text-xs gap-1"
                onClick={() => onConsentChange(true)}
              >
                <Camera className="size-3" aria-hidden="true" />
                Cho phép bật giám sát camera
              </Button>
            )}
            {userConsent && sessionStatus !== "STOPPED" && (
              <>
                {!isPaused && onPause && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs gap-1"
                    onClick={onPause}
                  >
                    <Pause className="size-3" aria-hidden="true" />
                    Tạm dừng giám sát
                  </Button>
                )}
                {isPaused && onResume && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-7 text-xs gap-1"
                    onClick={onResume}
                  >
                    <Play className="size-3" aria-hidden="true" />
                    Tiếp tục giám sát
                  </Button>
                )}
                {onStop && (
                  <Button
                    type="button"
                    size="sm"
                    variant="ghost"
                    className="h-7 text-xs gap-1 text-destructive hover:text-destructive"
                    onClick={onStop}
                  >
                    <Square className="size-3" aria-hidden="true" />
                    Dừng giám sát
                  </Button>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
