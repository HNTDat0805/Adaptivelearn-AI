import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  Activity,
  AlertCircle,
  Brain,
  Camera,
  Clock,
  Compass,
  Eye,
  Info,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Users,
} from "lucide-react"
import { useEffect, useRef } from "react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import {
  type GeminiAnalysisDTO,
  type MonitoringAggregateDTO,
  MonitoringService,
  type MonitoringSessionDetailDTO,
} from "@/services/monitoringService"

interface MonitoringIntelligencePanelProps {
  sessionId: string
  studentName?: string
  assessmentTitle?: string
}

const OBSERVATION_STATUS_MAP: Record<
  string,
  {
    label: string
    variant: "outline" | "secondary" | "destructive" | "default"
    className: string
  }
> = {
  NORMAL_OBSERVATION: {
    label: "Quan sát bình thường",
    variant: "outline",
    className: "border-success/40 bg-success/10 text-success",
  },
  OBSERVATION_REQUIRES_ATTENTION: {
    label: "Quan sát cần chú ý",
    variant: "outline",
    className: "border-warning/50 bg-warning/15 text-warning",
  },
  INSUFFICIENT_OBSERVATION_DATA: {
    label: "Thiếu dữ liệu quan sát",
    variant: "secondary",
    className: "",
  },
  MONITORING_UNAVAILABLE: {
    label: "Giám sát không khả dụng",
    variant: "destructive",
    className: "",
  },
}

const QUALITY_LABELS: Record<string, string> = {
  HIGH: "Cao",
  MEDIUM: "Trung bình",
  LOW: "Thấp",
  INSUFFICIENT: "Chưa đủ dữ liệu",
}

const SEGMENT_COLORS: Record<string, { bg: string; label: string }> = {
  FACE_PRESENT: { bg: "bg-success/80", label: "Có khuôn mặt" },
  NO_FACE_DETECTED: { bg: "bg-warning/80", label: "Không thấy khuôn mặt" },
  MULTIPLE_FACES_DETECTED: {
    bg: "bg-destructive/80",
    label: "Nhiều khuôn mặt",
  },
  LOW_VISIBILITY: {
    bg: "bg-amber-400/70",
    label: "Ánh sáng yếu / tương phản thấp",
  },
  CAMERA_IMAGE_UNUSABLE: {
    bg: "bg-orange-500/70",
    label: "Hình ảnh camera không dùng được",
  },
  CAMERA_DISABLED: { bg: "bg-muted-foreground/40", label: "Đã tắt camera" },
  CAMERA_STREAM_INTERRUPTED: {
    bg: "bg-warning/60",
    label: "Gián đoạn luồng camera",
  },
  CAMERA_UNAVAILABLE: { bg: "bg-muted-foreground/50", label: "Mất camera" },
}

const DIRECTION_LABELS: Record<string, string> = {
  forward: "Nhìn thẳng",
  left: "Quay trái",
  right: "Quay phải",
  up: "Ngửa đầu",
  down: "Cúi đầu",
}

const EVENT_TYPE_LABELS: Record<string, string> = {
  FACE_PRESENT: "Phát hiện khuôn mặt",
  NO_FACE_DETECTED: "Không phát hiện khuôn mặt",
  FACE_ABSENT: "Vắng mặt trong khung hình",
  MULTIPLE_FACES_DETECTED: "Nhiều khuôn mặt cùng lúc",
  MULTIPLE_FACES: "Nhiều khuôn mặt",
  HEAD_DIRECTION_CHANGED: "Thay đổi hướng đầu",
  HEAD_AWAY: "Quay đầu lệch màn hình",
  HEAD_DOWN: "Cúi đầu xuống",
  HEAD_FORWARD: "Đầu hướng về màn hình",
  POSSIBLE_OFF_SCREEN_GAZE: "Ước lượng hướng nhìn lệch màn hình",
  GAZE_AWAY_FROM_SCREEN: "Hướng nhìn ước lượng ngoài màn hình",
  GAZE_FORWARD: "Hướng nhìn ước lượng về màn hình",
  ATTENTION_DIVERTED: "Tín hiệu đầu/mắt lệch màn hình ước lượng",
  FACIAL_EXPRESSION_DETECTED: "Biểu cảm gương mặt cần chú ý",
  MOUTH_ACTIVITY_DETECTED: "Cử động miệng / trao đổi kéo dài",
  CAMERA_DISABLED: "Người học chủ động tắt camera",
  CAMERA_UNAVAILABLE: "Camera không khả dụng",
  CAMERA_OCCLUDED: "Nghi ngờ che ống kính camera (heuristic)",
  LOW_VISIBILITY: "Ánh sáng yếu / tương phản thấp",
  CAMERA_IMAGE_UNUSABLE: "Hình ảnh camera không sử dụng được",
  CAMERA_STREAM_INTERRUPTED: "Luồng camera bị gián đoạn",
  CAMERA_STATE_CHANGED: "Trạng thái Camera thay đổi",
  EYES_CLOSED: "Nhắm mắt ngắn",
  PROLONGED_EYE_CLOSURE: "Nhắm mắt kéo dài",
  LOW_DETECTION_CONFIDENCE: "Độ tin cậy nhận diện thấp",
  FACE_DETECTION_UNCERTAIN: "Nhận diện khuôn mặt chưa chắc chắn",
  WINDOW_BLUR: "Rời tiêu điểm cửa sổ",
  WINDOW_FOCUS: "Quay lại cửa sổ buổi học",
  TAB_SWITCH: "Chuyển tab trình duyệt",
  EXAM_VIOLATION_WARNING: "Cảnh báo rời màn hình / tắt camera khi thi",
  EXAM_AUTO_SUBMITTED: "Hệ thống tự động nộp bài khi chạm giới hạn cảnh báo",
  ANOMALY_SUSTAINED_ABSENCE: "Tín hiệu tổng hợp: vắng mặt kéo dài",
  ANOMALY_MULTIPLE_PERSONS: "Tín hiệu tổng hợp: nhiều khuôn mặt",
  ANOMALY_CAMERA_DROPOUT: "Tín hiệu tổng hợp: gián đoạn/chất lượng camera",
  ANOMALY_STREAM_INTERRUPTED: "Tín hiệu tổng hợp: ngắt luồng camera",
  ANOMALY_REPEATED_STATE: "Tín hiệu tổng hợp: lặp trạng thái quan sát",
}

function renderStatusBadge(statusKey?: string | null) {
  const cfg = OBSERVATION_STATUS_MAP[statusKey || ""] ?? {
    label: statusKey || "Thiếu dữ liệu quan sát",
    variant: "secondary" as const,
    className: "",
  }
  return (
    <Badge variant={cfg.variant} className={`text-xs ${cfg.className}`}>
      {cfg.label}
    </Badge>
  )
}

function buildRealtimeDeterministicReport(
  aggregate: MonitoringAggregateDTO | null,
  detail: MonitoringSessionDetailDTO | undefined,
): string | null {
  if (!aggregate && !detail) return null
  const anomalyCount = detail?.anomalies_count ?? 0
  const requiresAttention =
    aggregate?.observation_status === "OBSERVATION_REQUIRES_ATTENTION" ||
    anomalyCount > 0
  if (!requiresAttention && (detail?.signals_count ?? 0) === 0) {
    return null
  }
  const parts: string[] = []
  if (requiresAttention) {
    parts.push(
      `Hệ thống phát hiện ${anomalyCount > 0 ? `${anomalyCount} tín hiệu bất thường` : "dấu hiệu cần chú ý"} trong thời gian thực.`,
    )
  } else {
    parts.push("Phiên quan sát đang hoạt động ổn định trong thời gian thực.")
  }
  if (aggregate) {
    if (aggregate.multiple_face_occurrences > 0) {
      parts.push(
        `Ghi nhận ${aggregate.multiple_face_occurrences} lần xuất hiện nhiều khuôn mặt trong khung hình.`,
      )
    }
    if (aggregate.no_face_duration_seconds > 0) {
      parts.push(
        `Tổng thời gian vắng mặt khỏi khung hình: ${aggregate.no_face_duration_seconds}s (hiện diện: ${aggregate.face_presence_duration_seconds}s).`,
      )
    }
    if (aggregate.possible_off_screen_gaze_duration_seconds > 0) {
      parts.push(
        `Thời lượng hướng nhìn/hướng đầu lệch màn hình (ước lượng): ${aggregate.possible_off_screen_gaze_duration_seconds}s.`,
      )
    }
  }
  return parts.join(" ")
}

function GeminiAnalysisCard({
  latest,
  aggregate,
  detail,
  onTrigger,
  isPending,
}: {
  latest: GeminiAnalysisDTO | undefined
  aggregate: MonitoringAggregateDTO | null
  detail: MonitoringSessionDetailDTO | undefined
  onTrigger: (force: boolean) => void
  isPending: boolean
}) {
  const autoReportText = buildRealtimeDeterministicReport(aggregate, detail)
  return (
    <Card className="p-4 space-y-4 border-primary/25 bg-card">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center gap-2 flex-wrap">
          <Sparkles className="size-4 text-primary" aria-hidden="true" />
          <h4 className="font-semibold text-sm text-foreground">
            Tóm tắt Quan sát bằng Trợ lý AI
          </h4>
          <Badge variant="outline" className="text-[10px]">
            Tự động thời gian thực
          </Badge>
        </div>
        <Button
          size="sm"
          variant="outline"
          className="h-8 text-xs gap-1.5"
          disabled={isPending}
          onClick={() => onTrigger(true)}
        >
          <RefreshCw
            className={`size-3.5 ${isPending ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          {isPending ? "Đang phân tích..." : "Làm mới phân tích AI"}
        </Button>
      </div>

      {!latest && autoReportText && (
        <div className="rounded-lg bg-muted/50 border p-3 text-xs leading-relaxed text-foreground space-y-1">
          <div className="font-semibold text-primary flex items-center gap-1.5">
            <Brain className="size-3.5 shrink-0" aria-hidden="true" />
            <span>Báo cáo phân tích thời gian thực tự động</span>
          </div>
          <p>{autoReportText}</p>
        </div>
      )}

      {!latest && !autoReportText && (
        <div className="rounded-lg border border-dashed p-4 text-xs text-muted-foreground flex items-center gap-2">
          <Brain
            className="size-4 shrink-0 text-primary/70"
            aria-hidden="true"
          />
          <span>
            Hệ thống đang theo dõi thời gian thực và sẽ tự động phân tích, báo
            cáo ngay khi ghi nhận dấu hiệu bất thường.
          </span>
        </div>
      )}

      {latest && latest.status !== "COMPLETED" && (
        <div className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-xs space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-foreground flex items-center gap-1.5">
              <AlertCircle
                className="size-3.5 text-warning"
                aria-hidden="true"
              />
              Báo cáo phân tích tự động (Chế độ quy tắc thời gian thực)
            </span>
          </div>
          {autoReportText && (
            <p className="text-foreground leading-relaxed">{autoReportText}</p>
          )}
          <p className="text-muted-foreground text-[11px]">
            {latest.error_message ||
              "Trợ lý Gemini đang tạm tắt hoặc chưa phản hồi; hệ thống đang sử dụng bộ phân tích quy tắc thời gian thực."}
          </p>
        </div>
      )}

      {latest && latest.status === "COMPLETED" && (
        <div className="space-y-4">
          {latest.analyzed_at && (
            <div className="flex flex-wrap items-center justify-end gap-2 text-[11px] text-muted-foreground">
              <span>
                Cập nhật: {new Date(latest.analyzed_at).toLocaleString("vi-VN")}
              </span>
            </div>
          )}

          <div className="rounded-lg bg-muted/50 border p-3 text-xs leading-relaxed text-foreground">
            {latest.structured_output?.analysis_summary ||
              latest.analysis_summary}
          </div>

          {latest.structured_output && (
            <>
              {/* Engagement Signal Breakdown */}
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="rounded-lg border p-2.5 text-xs space-y-1">
                  <div className="font-medium text-muted-foreground">
                    Hiện diện khuôn mặt
                  </div>
                  <div className="text-foreground">
                    {latest.structured_output.engagement_signals.face_presence}
                  </div>
                </div>
                <div className="rounded-lg border p-2.5 text-xs space-y-1">
                  <div className="font-medium text-muted-foreground">
                    Hướng đầu
                  </div>
                  <div className="text-foreground">
                    {latest.structured_output.engagement_signals.head_direction}
                  </div>
                </div>
                <div className="rounded-lg border p-2.5 text-xs space-y-1">
                  <div className="font-medium text-muted-foreground">
                    Hướng nhìn ngoài màn hình (ước lượng)
                  </div>
                  <div className="text-foreground">
                    {
                      latest.structured_output.engagement_signals
                        .possible_off_screen_gaze
                    }
                  </div>
                </div>
                <div className="rounded-lg border p-2.5 text-xs space-y-1">
                  <div className="font-medium text-muted-foreground">
                    Đánh giá chất lượng dữ liệu
                  </div>
                  <div className="text-foreground">
                    {latest.structured_output.engagement_signals.data_quality}
                  </div>
                </div>
              </div>

              {/* Notable Observations */}
              {latest.structured_output.observations.length > 0 && (
                <div className="space-y-2">
                  <h5 className="text-xs font-semibold text-foreground">
                    Chuỗi tín hiệu đáng chú ý (
                    {latest.structured_output.observations.length})
                  </h5>
                  <div className="space-y-1.5">
                    {latest.structured_output.observations.map((obs, idx) => (
                      <div
                        key={`${obs.event_type}-${idx}`}
                        className="rounded border p-2.5 text-xs space-y-1 bg-background"
                      >
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <span className="font-semibold text-foreground">
                            {EVENT_TYPE_LABELS[obs.event_type] ||
                              obs.event_type}{" "}
                            (x
                            {obs.frequency})
                          </span>
                          <Badge
                            variant="outline"
                            className="text-[10px] font-mono"
                          >
                            Tin cậy: {Math.round(obs.confidence * 100)}%
                          </Badge>
                        </div>
                        <p className="text-muted-foreground">
                          {obs.interpretation}
                        </p>
                        <div className="text-[10px] text-muted-foreground font-mono">
                          {obs.time_range.start} → {obs.time_range.end}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Supportive Instructor Recommendations */}
              {latest.structured_output.recommendations.length > 0 && (
                <div className="space-y-2">
                  <h5 className="text-xs font-semibold text-foreground">
                    Đề xuất hỗ trợ cho giảng viên
                  </h5>
                  <div className="space-y-1.5">
                    {latest.structured_output.recommendations.map(
                      (rec, idx) => (
                        <div
                          key={`${rec.priority}-${idx}`}
                          className="rounded border border-primary/20 bg-primary/5 p-2.5 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-foreground">
                              {rec.action}
                            </span>
                            <Badge
                              variant={
                                rec.priority === "high"
                                  ? "destructive"
                                  : rec.priority === "medium"
                                    ? "default"
                                    : "secondary"
                              }
                              className="text-[10px] uppercase"
                            >
                              Ưu tiên: {rec.priority}
                            </Badge>
                          </div>
                          <p className="text-muted-foreground">{rec.reason}</p>
                        </div>
                      ),
                    )}
                  </div>
                </div>
              )}

              {/* Explicit Analysis Limitations */}
              <div className="rounded-lg border bg-muted/40 p-3 text-xs space-y-1">
                <div className="font-semibold text-foreground flex items-center gap-1.5">
                  <Info className="size-3.5 text-primary" aria-hidden="true" />
                  Giới hạn &amp; Lưu ý diễn giải dữ liệu
                </div>
                <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground">
                  {latest.structured_output.limitations.map((lim, idx) => (
                    <li key={`${idx}-${lim.slice(0, 12)}`}>{lim}</li>
                  ))}
                </ul>
              </div>
            </>
          )}
        </div>
      )}
    </Card>
  )
}

export function MonitoringIntelligencePanel({
  sessionId,
  studentName,
  assessmentTitle,
}: MonitoringIntelligencePanelProps) {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const autoTriggeredKeyRef = useRef<string>("")

  const {
    data: detail,
    isLoading: loadingDetail,
    isError: errorDetail,
    error: detailErrObj,
  } = useQuery({
    queryKey: ["monitoringSessionDetail", sessionId],
    queryFn: () => MonitoringService.getSessionDetail(sessionId),
    enabled: Boolean(sessionId),
    refetchInterval: (query) =>
      query.state.data?.status === "ACTIVE" ? 4000 : false,
  })

  const { data: eventsData } = useQuery({
    queryKey: ["monitoringSessionEvents", sessionId],
    queryFn: () => MonitoringService.listSessionEvents(sessionId, 30, 0),
    enabled: Boolean(sessionId),
    refetchInterval: () => (detail?.status === "ACTIVE" ? 5000 : false),
  })

  const {
    data: analysesData,
    isLoading: loadingAnalyses,
    isError: errorAnalyses,
    refetch,
  } = useQuery({
    queryKey: ["monitoringSessionAnalyses", sessionId],
    queryFn: () => MonitoringService.listSessionAnalyses(sessionId),
    enabled: Boolean(sessionId),
    refetchInterval: () => (detail?.status === "ACTIVE" ? 4000 : false),
  })

  const analyzeMutation = useMutation({
    mutationFn: (force: boolean) =>
      MonitoringService.analyzeSessionWithGemini(sessionId, force),
    onSuccess: (res) => {
      if (res.status === "COMPLETED") {
        showSuccessToast("Đã hoàn tất tóm tắt AI cho phiên quan sát.")
      }
      void queryClient.invalidateQueries({
        queryKey: ["monitoringSessionAnalyses", sessionId],
      })
      void refetch()
    },
    onError: (err: unknown) => {
      const msg =
        err instanceof Error ? err.message : "Không thể kích hoạt tóm tắt AI."
      showErrorToast(msg)
    },
  })

  useEffect(() => {
    if (
      !sessionId ||
      loadingDetail ||
      loadingAnalyses ||
      analyzeMutation.isPending
    ) {
      return
    }
    const anomalyCount = detail?.anomalies_count ?? 0
    const requiresAttention =
      analysesData?.aggregate?.observation_status ===
        "OBSERVATION_REQUIRES_ATTENTION" || anomalyCount > 0
    const hasCompletedAnalysis = analysesData?.analyses?.some(
      (a) => a.status === "COMPLETED",
    )
    const triggerKey = `${sessionId}:${anomalyCount}`
    if (
      requiresAttention &&
      !hasCompletedAnalysis &&
      autoTriggeredKeyRef.current !== triggerKey
    ) {
      autoTriggeredKeyRef.current = triggerKey
      analyzeMutation.mutate(false)
    }
  }, [
    sessionId,
    loadingDetail,
    loadingAnalyses,
    detail?.anomalies_count,
    analysesData?.aggregate?.observation_status,
    analysesData?.analyses,
    analyzeMutation,
  ])

  if (loadingDetail || loadingAnalyses) {
    return (
      <div className="space-y-4 py-2">
        <Skeleton className="h-20 w-full rounded-lg" />
        <Skeleton className="h-32 w-full rounded-lg" />
        <Skeleton className="h-48 w-full rounded-lg" />
      </div>
    )
  }

  if (errorDetail || errorAnalyses) {
    const errMsg =
      detailErrObj instanceof Error
        ? detailErrObj.message
        : "Không thể tải dữ liệu quan sát từ máy chủ."
    return (
      <div
        data-testid="monitoring-intelligence-error"
        className="rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-xs text-destructive space-y-1"
      >
        <div className="font-semibold flex items-center gap-1.5">
          <AlertCircle className="size-4 shrink-0" aria-hidden="true" />
          Lỗi tải thông tin quan sát phiên
        </div>
        <p>{errMsg}</p>
      </div>
    )
  }

  const aggregate: MonitoringAggregateDTO | null =
    analysesData?.aggregate ?? null
  const latestGemini = analysesData?.analyses?.[0]
  const totalSegDur = Math.max(
    1,
    (aggregate?.timeline_segments ?? []).reduce(
      (sum, seg) => sum + Math.max(0.5, seg.duration_seconds),
      0,
    ),
  )

  return (
    <div
      data-testid="monitoring-intelligence-panel"
      className="space-y-5 text-sm"
    >
      {/* Ethical Guardrail Reminder */}
      <div className="rounded-lg border border-warning/35 bg-warning/10 p-3 text-xs space-y-1">
        <div className="font-semibold flex items-center gap-1.5 text-foreground">
          <ShieldAlert className="size-4 text-warning" aria-hidden="true" />
          Nguyên tắc Đạo đức Giám sát: Tín hiệu Quan sát ≠ Kết luận Gian lận
        </div>
        <p className="text-[11px] text-muted-foreground leading-relaxed">
          Mọi thông số quan sát qua camera (khuôn mặt, hướng đầu, hướng nhìn) và
          bản tóm tắt AI chỉ phục vụ giảng viên xem xét hỗ trợ người học. Hệ
          thống không tự động trừ điểm hay kết luận vi phạm.
        </p>
      </div>

      {/* Header Status Summary */}
      <Card className="p-4 space-y-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="font-bold text-base text-foreground">
              {studentName || "Người học"}
            </div>
            <div className="text-xs text-muted-foreground">
              {assessmentTitle ? `${assessmentTitle} • ` : ""}
              Phiên:{" "}
              <span className="font-mono">{sessionId.slice(0, 8)}...</span> •
              Trạng thái phiên:{" "}
              <strong className="text-foreground">
                {detail?.status || "N/A"}
              </strong>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {renderStatusBadge(aggregate?.observation_status)}
            <Badge variant="outline" className="text-xs">
              Chất lượng:{" "}
              {QUALITY_LABELS[aggregate?.observation_data_quality || ""] ||
                aggregate?.observation_data_quality ||
                "N/A"}
            </Badge>
          </div>
        </div>

        {/* Core Observational KPIs */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-1 text-xs">
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Clock className="size-3" aria-hidden="true" /> Có / Vắng mặt
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate?.face_presence_duration_seconds ?? 0}s /{" "}
              {aggregate?.no_face_duration_seconds ?? 0}s
            </div>
          </div>
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Users className="size-3" aria-hidden="true" /> Nhiều khuôn mặt
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate?.multiple_face_occurrences ?? 0} lần
            </div>
          </div>
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Eye className="size-3" aria-hidden="true" /> Nhìn lệch (ước
              lượng)
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate?.possible_off_screen_gaze_duration_seconds ?? 0}s
            </div>
          </div>
          <div className="rounded-lg border p-2.5">
            <div className="text-muted-foreground flex items-center gap-1">
              <Camera className="size-3" aria-hidden="true" /> Độ tin cậy TB
            </div>
            <div className="font-bold mt-1 font-mono text-foreground">
              {aggregate
                ? `${Math.round(aggregate.average_detection_confidence * 100)}%`
                : "N/A"}
            </div>
          </div>
        </div>
      </Card>

      {/* Face Presence Timeline */}
      <Card className="p-4 space-y-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <h4 className="font-semibold text-sm flex items-center gap-1.5">
            <Activity className="size-4 text-primary" aria-hidden="true" />
            Dòng thời gian Hiện diện Khuôn mặt &amp; Hướng đầu
          </h4>
          <span className="text-xs text-muted-foreground">
            Đổi hướng đầu: {aggregate?.head_direction_changes ?? 0} lần
          </span>
        </div>

        {aggregate && aggregate.timeline_segments.length > 0 ? (
          <div className="space-y-2">
            <div className="h-4 w-full rounded-full overflow-hidden flex bg-muted border">
              {aggregate.timeline_segments.map((seg, idx) => {
                const style = SEGMENT_COLORS[seg.status] ?? {
                  bg: "bg-secondary",
                  label: seg.status,
                }
                const pct = Math.max(
                  2,
                  (Math.max(0.5, seg.duration_seconds) / totalSegDur) * 100,
                )
                return (
                  <div
                    key={`${seg.status}-${idx}`}
                    className={`${style.bg} h-full transition-all`}
                    style={{ width: `${pct}%` }}
                    title={`${style.label}: ${seg.duration_seconds}s (${seg.events_count} tín hiệu)`}
                  />
                )
              })}
            </div>
            <div className="flex flex-wrap gap-3 text-[11px] text-muted-foreground">
              {Object.entries(SEGMENT_COLORS).map(([key, item]) => (
                <span key={key} className="inline-flex items-center gap-1.5">
                  <span className={`size-2.5 rounded-sm ${item.bg}`} />
                  {item.label}
                </span>
              ))}
            </div>
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            Chưa đủ phân đoạn hiện diện để dựng dòng thời gian.
          </p>
        )}

        {/* Head Direction Distribution */}
        {aggregate &&
          Object.keys(aggregate.head_direction_distribution).length > 0 && (
            <div className="pt-2 border-t flex flex-wrap items-center gap-2 text-xs">
              <span className="text-muted-foreground flex items-center gap-1">
                <Compass className="size-3.5" aria-hidden="true" />
                Phân bố hướng đầu:
              </span>
              {Object.entries(aggregate.head_direction_distribution).map(
                ([dir, cnt]) => (
                  <Badge key={dir} variant="secondary" className="text-[11px]">
                    {DIRECTION_LABELS[dir] || dir}: {cnt}
                  </Badge>
                ),
              )}
            </div>
          )}
      </Card>

      {/* Gemini AI Analysis Card */}
      <GeminiAnalysisCard
        latest={latestGemini}
        aggregate={aggregate}
        detail={detail}
        onTrigger={(force) => analyzeMutation.mutate(force)}
        isPending={analyzeMutation.isPending}
      />

      {/* Chronological Canonical Monitoring Events */}
      {eventsData && eventsData.items.length > 0 && (
        <Card className="p-4 space-y-2.5">
          <div className="flex items-center justify-between gap-2">
            <h4 className="font-semibold text-sm">
              Sự kiện Chuẩn hóa ({eventsData.total})
            </h4>
            <span className="text-[11px] text-muted-foreground">
              Tóm tắt bằng chứng thời gian (chỉ tham khảo)
            </span>
          </div>
          <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
            {eventsData.items.map((ev) => (
              <div
                key={ev.event_id}
                className="rounded border px-2.5 py-2 text-xs space-y-1 bg-muted/20"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-foreground">
                    {EVENT_TYPE_LABELS[ev.legacy_signal_type || ev.type] ||
                      ev.type}
                  </span>
                  <span className="text-[11px] text-muted-foreground font-mono">
                    {Math.round(ev.confidence * 100)}% ·{" "}
                    {new Date(ev.occurred_at).toLocaleTimeString("vi-VN")}
                  </span>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  {ev.evidence_summary}
                </p>
                {ev.source_observation_ids.length > 0 && (
                  <p className="text-[10px] font-mono text-muted-foreground">
                    Bằng chứng ({ev.source_observation_ids.length}):{" "}
                    {ev.source_observation_ids.slice(0, 3).join(", ")}
                  </p>
                )}
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Chronological Observation Events Timeline */}
      <Card className="p-4 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h4 className="font-semibold text-sm">
            Nhật ký Tín hiệu Quan sát Gần đây ({detail?.signals_count ?? 0})
          </h4>
          <span className="text-[11px] text-muted-foreground">
            Không lưu hình ảnh hay dữ liệu sinh trắc học
          </span>
        </div>

        {detail && detail.recent_signals.length > 0 ? (
          <div className="max-h-56 overflow-y-auto space-y-1.5 pr-1">
            {detail.recent_signals.map((sig) => (
              <div
                key={sig.id}
                className="flex items-center justify-between gap-2 rounded border px-2.5 py-1.5 text-xs"
              >
                <div className="min-w-0">
                  <span className="font-medium text-foreground">
                    {EVENT_TYPE_LABELS[sig.signal_type] || sig.signal_type}
                  </span>
                  {sig.signal_value && (
                    <span className="text-muted-foreground ml-1.5 font-mono text-[11px]">
                      ({sig.signal_value})
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2 shrink-0 text-[11px] text-muted-foreground font-mono">
                  <span>{Math.round(sig.confidence * 100)}%</span>
                  <span>
                    {new Date(sig.timestamp).toLocaleTimeString("vi-VN")}
                  </span>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-muted-foreground">
            Chưa có tín hiệu quan sát nào được ghi nhận cho phiên này.
          </p>
        )}
      </Card>
    </div>
  )
}
