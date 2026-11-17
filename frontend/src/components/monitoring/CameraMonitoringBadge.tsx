import { AlertCircle, Camera, CameraOff, Eye, ShieldCheck } from "lucide-react"
import type React from "react"
import { Badge } from "@/components/ui/badge"
import type { CameraMonitoringState } from "@/hooks/useCameraMonitoring"

interface CameraMonitoringBadgeProps {
  cameraState: CameraMonitoringState
  isStreaming: boolean
  videoRef: React.RefObject<HTMLVideoElement | null>
  signalsCount: number
  lastAnomaly?: string | null
  errorMessage?: string | null
}

export function CameraMonitoringBadge({
  cameraState,
  isStreaming,
  videoRef,
  signalsCount,
  lastAnomaly,
  errorMessage,
}: CameraMonitoringBadgeProps) {
  const getStatusBadge = () => {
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

  return (
    <div className="rounded-xl border border-border bg-card p-4 space-y-3 shadow-none">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2">
          <ShieldCheck className="size-4 text-primary" aria-hidden="true" />
          <span className="text-xs font-semibold uppercase tracking-wider text-foreground">
            Giám sát Quan sát
          </span>
        </div>
        {getStatusBadge()}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-center">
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
              TRỰC TIẾP
            </div>
          )}
        </div>

        <div className="sm:col-span-2 space-y-1">
          <p className="text-xs font-medium text-foreground">
            Tín hiệu Giám sát Quan sát
          </p>
          <p className="text-[11px] leading-relaxed text-muted-foreground">
            Hệ thống chỉ ghi nhận tín hiệu phi sinh trắc học (trạng thái camera,
            tiêu điểm cửa sổ). Video trực tiếp xử lý cục bộ và không lưu trữ
            trên máy chủ.
          </p>
          {errorMessage && (
            <p className="text-[11px] text-danger font-medium">
              Thông báo: {errorMessage}
            </p>
          )}
          {lastAnomaly && (
            <div className="mt-1 flex items-center gap-1.5 text-[11px] text-warning font-medium">
              <AlertCircle className="size-3" aria-hidden="true" />
              <span>Tín hiệu ghi nhận: {lastAnomaly}</span>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
