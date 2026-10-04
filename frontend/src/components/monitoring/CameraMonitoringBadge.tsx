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
            className="bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/30 gap-1.5 text-xs"
          >
            <span className="size-2 rounded-full bg-emerald-500 animate-pulse" />
            Camera Active ({signalsCount} signals)
          </Badge>
        )
      case "camera_permission_denied":
        return (
          <Badge variant="destructive" className="gap-1.5 text-xs">
            <CameraOff className="size-3.5" />
            Camera Permission Denied
          </Badge>
        )
      case "camera_unavailable":
        return (
          <Badge variant="secondary" className="gap-1.5 text-xs">
            <CameraOff className="size-3.5" />
            Camera Unavailable
          </Badge>
        )
      case "camera_error":
        return (
          <Badge variant="destructive" className="gap-1.5 text-xs">
            <AlertCircle className="size-3.5" />
            Sensor Error
          </Badge>
        )
      default:
        return (
          <Badge variant="outline" className="gap-1.5 text-xs">
            <Camera className="size-3.5" />
            Initializing Sensor...
          </Badge>
        )
    }
  }

  return (
    <div className="rounded-xl border border-border/70 bg-card/60 backdrop-blur-sm p-4 space-y-3 shadow-xs">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="size-4 text-primary" />
          <span className="text-xs font-semibold uppercase tracking-wider text-foreground">
            Integrity Monitoring
          </span>
        </div>
        {getStatusBadge()}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 items-center">
        {/* Local Camera Self-View Video Preview */}
        <div className="relative aspect-video sm:aspect-square sm:size-24 rounded-lg overflow-hidden bg-muted/60 border border-border/50 flex items-center justify-center">
          <video
            ref={videoRef}
            playsInline
            muted
            autoPlay
            className={`w-full h-full object-cover ${!isStreaming ? "hidden" : ""}`}
          />
          {!isStreaming && (
            <div className="flex flex-col items-center justify-center p-2 text-center text-muted-foreground">
              <CameraOff className="size-6 mb-1 opacity-50" />
              <span className="text-[10px]">No Feed</span>
            </div>
          )}
          {isStreaming && (
            <div className="absolute top-1 left-1 bg-black/60 backdrop-blur-xs text-white text-[9px] px-1.5 py-0.5 rounded font-mono flex items-center gap-1">
              <Eye className="size-2.5 text-emerald-400" />
              LIVE
            </div>
          )}
        </div>

        {/* Transparent Privacy Information & Guidance */}
        <div className="sm:col-span-2 space-y-1">
          <p className="text-xs font-medium text-foreground">
            Observational Signal Telemetry
          </p>
          <p className="text-[11px] leading-relaxed text-muted-foreground">
            Only non-biometric observational signals (e.g. camera availability,
            window focus) are recorded. Raw video streams are processed locally
            and never stored on servers.
          </p>
          {errorMessage && (
            <p className="text-[11px] text-destructive font-medium">
              Notice: {errorMessage}
            </p>
          )}
          {lastAnomaly && (
            <div className="mt-1 flex items-center gap-1.5 text-[11px] text-amber-500 font-medium">
              <AlertCircle className="size-3" />
              <span>
                Observed event:{" "}
                {lastAnomaly.replace("ANOMALY_", "").toLowerCase()}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
